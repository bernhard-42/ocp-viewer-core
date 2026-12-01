"""The agent's viewer tools, as plain Python on a `Viewer`.

Each tool is a method that calls what a user's script would call - the
viewer's `status()` and `set_viewer_config()` and its private `_agent_*`
methods - and returns plain data. `server.py` turns them into MCP tools; this
module knows nothing of MCP, so it is tested without the SDK
(`tests/test_mcp_tools.py`).

Every tool starts with `comms.connect(port)`, which finds the viewer for this
call (`comms.py`), so all sends and reads of one call go to one viewer.

What the viewer reports, and where (ocp-viewer-core's page, JavaScript 1.2):

- `selected`, `selection_seq`, `lastPick`, `pick_seq`: the user's selection
  and last double-click pick, kept in the status (`js/src/notify.js`);
- `last_action`: the outcome of each agent action, numbered (`js/src/page.js`),
  with `values` for an action that computes something (the measurement, 1.3.0).
  It is recorded after the action arrives, so a status read straight after
  the send still shows the previous one: actions wait for the number to move;
- `last_capture`: the camera of the last capture, or its error;
- `model_seq` (1.3.0): the number of the model shown, to tell a stale selection
  or view token from a current one.
"""

#
# Copyright 2026 Bernhard Walter
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

import io
import os
import re
import tempfile
import time
import uuid
from typing import Any

from PIL import Image

from ..config import Camera
from .errors import AgentError

__all__ = ["CURRENT", "MAX_RENDER_SIZE", "VIEWS", "AgentError", "ViewerTools"]

# The preset views, as `reset_camera` (the `Camera` values) and a capture
# (`show._CAPTURE_VIEWS`) take them.
VIEWS = ("iso", "front", "rear", "left", "right", "top", "bottom")

# `render`'s name for the user's own camera, as they see it.
CURRENT = "current"

# The longest image edge any Claude model takes natively (4.7 and later; older
# models 1568). Larger captures are scaled down by the client anyway, so a
# bigger one only costs transfer.
MAX_RENDER_SIZE = 2576
DEFAULT_RENDER_SIZE = 1280

# three-cad-viewer's names for the active tool (`ToolTypes`, reported as the
# event key `activeTool`), and the `analysis_tool` values that switch them.
_TOOL_NAMES = {
    "DistanceMeasurement": "distance",
    "PropertiesMeasurement": "properties",
    "SelectObjects": "select",
    "None": "off",
}

# The tree states of three-cad-viewer (`States` in rendering/tree-model.ts),
# per leaf as [faces, edges].
_VISIBILITY = {0: "hidden", 1: "shown", 2: "mixed", 3: "none"}

# The camera as the status reports it and `set_viewer_config` takes it back.
_CAMERA_KEYS = ("position", "quaternion", "target", "zoom", "ortho")

_COMPONENT = re.compile(r"^(.*)/(faces|edges|vertices)/\2_\d+$")


def _component_paths(selected: dict) -> list[str]:
    """`{"/box/edges": [3]}` as the paths `highlight` takes: `/box/edges/edges_3`.

    The inverse of three-cad-viewer's `selectionEntry` (rendering/picked.ts):
    a whole solid is `{"/box/solids": [0]}`, and its path is `/box`.
    """
    paths = []
    for key, indices in selected.items():
        obj, _, kind = key.rpartition("/")
        if kind == "solids":
            paths.append(obj)
        else:
            paths.extend(f"{key}/{kind}_{i}" for i in indices)
    return paths


def _object_of(component: str) -> str:
    """The object a component path belongs to: `/box/faces/faces_3` -> `/box`."""
    match = _COMPONENT.match(component)
    return component if match is None else match.group(1)


def _active_tool(status: dict) -> str | None:
    """The analysis tool that is on, as far as the status tells, or None.

    The status keeps `activeTool` only where a viewer merges the page's reports
    (the standalone server); VS Code keeps the page's last snapshot, which
    leaves it out (an event key, `js/src/notify.js`). A selection, though,
    exists only while the select tool is on: switching a tool off clears it
    (three-cad-viewer `display.ts`, `setTool`).
    """
    reported = status.get("activeTool")
    if reported is not None:
        return _TOOL_NAMES.get(reported)
    if len(status.get("selected") or {}) > 0:
        return "select"
    return None


def _on_white(image: Image.Image) -> Image.Image:
    """The image on a white background, without an alpha channel.

    three-cad-viewer clears with alpha 0 (`viewer.ts`, `setClearColor`), so
    outside the Studio render tab a capture's background is transparent, and how
    a client shows transparency to a model is the client's choice: on black,
    dark edges and dark parts disappear. White is the viewer's light theme;
    with a dark theme the user sees the model on dark, the agent still on white.
    """
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        white = Image.new("RGB", rgba.size, (255, 255, 255))
        white.paste(rgba, mask=rgba.getchannel("A"))
        return white
    return image.convert("RGB")


def _rotate(q: list[float], v: tuple[float, float, float]) -> list[float]:
    """`v` rotated by the quaternion `q` = [x, y, z, w] (three.js order)."""
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return [
        vx + w * tx + (y * tz - z * ty),
        vy + w * ty + (z * tx - x * tz),
        vz + w * tz + (x * ty - y * tx),
    ]


def _camera(status: dict) -> dict:
    """The user's camera from the status, with its screen directions in world space.

    three.js cameras look along their local -Z with +Y up, so the quaternion
    turns local +X, +Y and +Z into screen-right, screen-up and the direction
    from the target towards the viewer.
    """
    position, quaternion, target = (status.get(k) for k in ("position", "quaternion", "target"))
    if position is None or quaternion is None or target is None:
        raise AgentError("The viewer reports no camera. Is a model shown?")
    axes = {
        name: [round(c, 4) for c in _rotate(quaternion, axis)]
        for name, axis in (
            ("screen_right", (1, 0, 0)),
            ("screen_up", (0, 1, 0)),
            ("toward_viewer", (0, 0, 1)),
        )
    }
    return {
        "position": position,
        "quaternion": quaternion,
        "target": target,
        "zoom": status.get("zoom"),
        "ortho": status.get("ortho"),
        **axes,
    }


def _without_values(outcome: dict) -> dict:
    """An action's outcome as the marking tools report it: paths and error."""
    return {key: value for key, value in outcome.items() if key != "values"}


def _model_of(status: dict) -> tuple:
    """What identifies the shown model: its number and its leaf paths.

    `model_seq` counts the models a page has shown (JavaScript 1.3.0), so it
    also tells a re-run that keeps every name. Older pages report none; the
    leaf paths are what is left then.
    """
    return (status.get("model_seq"), tuple(sorted((status.get("states") or {}).keys())))


def _same_model(a: tuple, b: tuple) -> bool:
    """Whether two `_model_of` answers name one model.

    The numbers count only where both are known: the very first model of a page
    reports its number from the page's next message on.
    """
    if a[0] is not None and b[0] is not None and a[0] != b[0]:
        return False
    return a[1] == b[1]


class ViewerTools:
    """The tools of one MCP server, on one `Viewer` and its `AgentComms`."""

    def __init__(self, viewer, comms, action_timeout_s: float = 2.0, capture_timeout_s: float = 5.0):
        self.viewer = viewer
        self.comms = comms
        self.action_timeout_s = action_timeout_s
        self.capture_timeout_s = capture_timeout_s
        # restore_view tokens: id -> (port, model, previous values). They live
        # as long as the server, which is as long as the agent's session.
        self._tokens: dict[str, tuple[int, tuple, dict]] = {}
        # Captures land here for the moment it takes to read them back.
        self._capture_dir = tempfile.TemporaryDirectory(prefix="ocp-viewer-mcp-")

    # ------------------------------------------------------------------ reads

    def _status(self) -> dict:
        return self.viewer.config.status()

    def list_viewers(self) -> dict:
        return {"viewers": self.comms.viewers()}

    def get_selection(self, port: int | None = None) -> dict:
        self.comms.connect(port)
        status = self._status()
        selected = status.get("selected") or {}
        result: dict[str, Any] = {
            "selected": selected,
            "paths": _component_paths(selected),
            "selection_seq": status.get("selection_seq"),
            "last_pick": None,
            "pick_seq": status.get("pick_seq"),
            "model_seq": status.get("model_seq"),
        }
        pick = status.get("lastPick")
        if pick is not None:
            states = status.get("states") or {}
            obj = _object_of(pick.get("component", ""))
            if obj in states or any(path.startswith(obj + "/") for path in states):
                result["last_pick"] = pick
            else:
                # A pick on a model that is no longer shown (an older
                # standalone server kept it across models).
                result["stale_pick"] = pick.get("component")
        return result

    def scene(self, counts: bool = True, port: int | None = None) -> dict:
        self.comms.connect(port)
        states = self._status().get("states") or {}
        objects = [
            {
                "path": path,
                "faces": _VISIBILITY.get(state[0], str(state[0])),
                "edges": _VISIBILITY.get(state[1], str(state[1])),
            }
            for path, state in states.items()
        ]
        if counts and len(objects) > 0:
            paths = [o["path"] for o in objects]
            outcome = self._act(lambda: self.viewer._agent_measure(counts=paths))
            # A page older than JavaScript 1.3.0 answers without values.
            found = ((outcome["values"] or {}).get("agentMeasure") or {}).get("counts") or {}
            for o in objects:
                if o["path"] in found:
                    o["face_count"] = found[o["path"]]["faces"]
                    o["edge_count"] = found[o["path"]]["edges"]
        return {"objects": objects}

    def measure(
        self,
        paths: list[str] | None = None,
        between: list[str] | None = None,
        port: int | None = None,
    ) -> dict:
        if (paths is None or len(paths) == 0) and between is None:
            raise AgentError("Give paths to measure, or two paths in between.")
        if between is not None and len(between) != 2:
            raise AgentError(f"between takes two paths, got {len(between)}.")
        self.comms.connect(port)
        outcome = self._act(
            lambda: self.viewer._agent_measure(
                properties=None if paths is None or len(paths) == 0 else paths, distance=between
            )
        )
        values = (outcome["values"] or {}).get("agentMeasure")
        if values is None:
            if outcome["error"] is not None:
                raise AgentError(f"The viewer could not measure: {outcome['error']}")
            raise AgentError(
                "This viewer cannot measure: it needs ocp-viewer-core JavaScript 1.3.0 "
                "with three-cad-viewer 5.2.2."
            )
        result: dict[str, Any] = {key: values[key] for key in ("properties", "distance") if key in values}
        result["unknown_paths"] = outcome["unknown_paths"]
        result["mesh_based"] = True
        return result

    # ---------------------------------------------------------------- actions

    def _act(self, send) -> dict:
        """Send one agent action and wait for the viewer's numbered answer."""
        before = (self._status().get("last_action") or {}).get("seq")
        send()
        deadline = time.monotonic() + self.action_timeout_s
        while True:
            outcome = self._status().get("last_action")
            if outcome is not None and outcome.get("seq") != before:
                break
            if time.monotonic() >= deadline:
                raise AgentError(
                    f"The viewer did not answer within {self.action_timeout_s:g} s. "
                    "Is a model shown, and is the viewer page open?"
                )
            time.sleep(0.05)

        unknown = [p for paths in (outcome.get("unknown_paths") or {}).values() for p in paths]
        error = outcome.get("error")
        return {
            "unknown_paths": unknown,
            "error": None if error is None else error.get("message", str(error)),
            "values": outcome.get("values"),
        }

    def highlight(self, paths: list[str], port: int | None = None) -> dict:
        self.comms.connect(port)
        return _without_values(self._act(lambda: self.viewer._agent_highlight(paths)))

    def select(self, paths: list[str], port: int | None = None) -> dict:
        self.comms.connect(port)
        return _without_values(self._act(lambda: self.viewer._agent_select(paths)))

    def clear_selection(self, port: int | None = None) -> dict:
        self.comms.connect(port)
        return _without_values(self._act(lambda: self.viewer._agent_clear_selection()))

    # ------------------------------------------------------------------- view

    def get_view(self, port: int | None = None) -> dict:
        self.comms.connect(port)
        return _camera(self._status())

    def set_view(
        self,
        view: str | None = None,
        ortho: bool | None = None,
        position: list[float] | None = None,
        quaternion: list[float] | None = None,
        target: list[float] | None = None,
        zoom: float | None = None,
        analysis_tool: str | None = None,
        shape_filter: str | None = None,
        visible: dict[str, list[int]] | None = None,
        clip_sliders: list[float] | None = None,
        clip_normals: list[list[float]] | None = None,
        clip_intersection: bool | None = None,
        clip_planes: bool | None = None,
        tab: str | None = None,
        port: int | None = None,
    ) -> dict:
        if view is not None and view not in VIEWS:
            raise AgentError(f"view={view!r} is not a view. Use one of {', '.join(VIEWS)}.")
        placed = [position, quaternion, target]
        if view is not None and any(value is not None for value in placed):
            raise AgentError(
                "Give either a preset view or a camera position/quaternion/target, not both."
            )
        port = self.comms.connect(port)
        status = self._status()

        change: dict[str, Any] = {}
        previous: dict[str, Any] = {}

        if view is not None or ortho is not None or zoom is not None or any(v is not None for v in placed):
            if view is not None:
                change["reset_camera"] = Camera(view)
            if ortho is not None:
                change["ortho"] = ortho
            # A target alone pans: three-cad-viewer's setCameraTarget moves the
            # camera with it, keeping direction and distance.
            if position is not None:
                change["position"] = position
            if quaternion is not None:
                change["quaternion"] = quaternion
            if target is not None:
                change["target"] = target
            previous.update({key: status.get(key) for key in _CAMERA_KEYS})

        if analysis_tool is not None:
            active = _active_tool(status)
            # Not sent when it is on already: the core's analysisTool switches
            # the active tool off before switching one on (js/src/apply.js),
            # also the same one, and switching off clears the user's selection.
            if analysis_tool != active:
                change["analysis_tool"] = analysis_tool
                previous["analysis_tool"] = "off" if active is None else active

        if shape_filter is not None:
            change["shape_filter"] = shape_filter
            previous["shape_filter"] = status.get("shape_filter")

        if visible is not None:
            change["states"] = visible
            previous["states"] = status.get("states")

        clipping = {}
        if clip_sliders is not None:
            clipping.update({f"clip_slider_{i}": v for i, v in enumerate(clip_sliders)})
        if clip_normals is not None:
            clipping.update({f"clip_normal_{i}": v for i, v in enumerate(clip_normals)})
        if clip_intersection is not None:
            clipping["clip_intersection"] = clip_intersection
        if clip_planes is not None:
            clipping["clip_planes"] = clip_planes
        if len(clipping) > 0 and tab is None:
            # three-cad-viewer clips only while its clip tab is open.
            tab = "clip"
        if tab is not None:
            change["tab"] = tab
            previous["tab"] = status.get("tab")
        change.update(clipping)
        previous.update({key: status.get(key) for key in clipping})

        self._configure(change, zoom)

        token = uuid.uuid4().hex[:12]
        self._tokens[token] = (port, _model_of(status), previous)
        return {"token": token}

    def restore_view(self, token: str, port: int | None = None) -> dict:
        if token not in self._tokens:
            raise AgentError(f"The token {token!r} is unknown or was used already.")
        token_port, model, previous = self._tokens[token]
        self.comms.connect(token_port if port is None else port)
        if not _same_model(_model_of(self._status()), model):
            del self._tokens[token]
            raise AgentError(
                "The viewer shows another model than when the token was made; "
                "its view was not restored."
            )
        del self._tokens[token]
        values = {key: value for key, value in previous.items() if value is not None}
        zoom = values.pop("zoom", None)
        self._configure(values, zoom)
        return {"restored": sorted([*values, *([] if zoom is None else ["zoom"])])}

    def _configure(self, change: dict, zoom: float | None) -> None:
        """Send a view change: the target first, then the rest, the zoom last.

        `set_viewer_config` sends its keys in signature order - zoom, position,
        quaternion, target - and the viewer applies them in that order
        (`js/src/apply.js`). Two of three-cad-viewer's setters depend on what
        came before, so they go in messages of their own:

        - `setCameraTarget` pans: it moves the camera with the target. Sent
          after a position, it shifts that position again.
        - With a perspective camera the zoom is the camera's distance from the
          target (`Camera.setZoom`), which a position sent after it undoes.
        """
        change = dict(change)
        target = change.pop("target", None)
        if target is not None:
            self.viewer.config.set_viewer_config(target=target)
        if len(change) > 0:
            self.viewer.config.set_viewer_config(**change)
        if zoom is not None:
            self.viewer.config.set_viewer_config(zoom=zoom)

    # ----------------------------------------------------------------- render

    def render(
        self,
        view: str = "iso",
        ortho: bool | None = None,
        clip: bool = False,
        max_size: int = DEFAULT_RENDER_SIZE,
        port: int | None = None,
        direction: list[float] | None = None,
        fit: list[str] | None = None,
        zoom: float | None = None,
    ) -> dict:
        if view != CURRENT and view not in VIEWS:
            raise AgentError(
                f"view={view!r} is not a view. Use {CURRENT!r} or one of {', '.join(VIEWS)}."
            )
        if view == CURRENT and (direction is not None or fit is not None or zoom is not None):
            raise AgentError(
                f'view "{CURRENT}" is the user\'s camera as it is; direction, fit and zoom '
                "are for the capture's own camera. To look closer in the user's view, use "
                "set_view(target, zoom)."
            )
        if direction is not None and len(direction) != 3:
            raise AgentError(f"direction must be 3 numbers, got {direction!r}.")
        if zoom is not None and not zoom > 0:
            raise AgentError(f"zoom must be greater than 0, got {zoom!r}.")
        if not 1 <= max_size <= MAX_RENDER_SIZE:
            raise AgentError(f"max_size must be between 1 and {MAX_RENDER_SIZE}, got {max_size}.")
        self.comms.connect(port)

        # A fresh file per capture: the core waits for a modification time
        # newer than the file had before (show.py, `_screenshot`).
        filename = os.path.join(self._capture_dir.name, f"capture-{uuid.uuid4().hex}.png")
        if view == CURRENT:
            # A copy of the user's camera (three-cad-viewer 5.2.2), so the
            # image is what they see without the hover highlight; clipping as
            # they see it. An older viewer does not know the view, and the plain
            # screenshot (`getImage`) is the next best thing.
            self.viewer._agent_capture(filename, CURRENT, clip=True, timeout_s=self.capture_timeout_s)
            capture = self._status().get("last_capture") or {}
            if not os.path.exists(filename) and "Unknown view" in str(capture.get("error")):
                self.viewer.save_screenshot(filename, timeout_s=self.capture_timeout_s)
                capture = {"filename": filename, "displaced": None}
            capture = {**capture, "camera": _camera(self._status())}
        else:
            self.viewer._agent_capture(
                filename,
                view if direction is None else None,
                ortho=ortho,
                clip=clip,
                timeout_s=self.capture_timeout_s,
                direction=direction,
                fit=fit,
                zoom=zoom,
            )
            capture = self._status().get("last_capture") or {}

        if not os.path.exists(filename):
            if capture.get("filename") == filename and capture.get("error") is not None:
                raise AgentError(f"The viewer could not capture: {capture['error']}")
            raise AgentError(
                f"No image arrived within {self.capture_timeout_s:g} s. Is a model shown, "
                "and is the viewer page open?"
            )
        try:
            with Image.open(filename) as image:
                original = list(image.size)
                # Never scales up; keeps the aspect ratio.
                image.thumbnail((max_size, max_size))
                size = list(image.size)
                buffer = io.BytesIO()
                _on_white(image).save(buffer, format="PNG")
        finally:
            os.remove(filename)

        own = capture.get("filename") == filename
        return {
            "png": buffer.getvalue(),
            "size": size,
            "original_size": original,
            "camera": capture.get("camera") if own else None,
            "displaced": capture.get("displaced") if own else None,
        }
