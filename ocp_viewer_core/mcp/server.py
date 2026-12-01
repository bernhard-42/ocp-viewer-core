"""The MCP server: the viewer tools of `tools.py`, registered with the SDK.

The descriptions are where the collaboration contract lives: Claude Code cuts
server instructions at 4,096 characters and Antigravity CLI reads them only on
demand, so every rule an agent must follow is repeated in the description of
the tool it applies to, and the `guide` tool (`guide.py`) gives the step-by-step
patterns on request.

The SDK keeps the protocol stream clean itself: while serving, `stdio_server`
points descriptor 1 at stderr and descriptor 0 at the null device and speaks
over private copies (mcp 2.3, `mcp/server/stdio.py`). So the core's own prints
- discovery's "Using port ...", a capture's "Screenshot saved to ..." - never
reach the protocol during a session; measured: they stay in Python's stdout
buffer and are flushed after the session, when the SDK has given descriptor 1
back. Nothing here moves a descriptor.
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

import json
from collections.abc import Callable, Sequence
from typing import Any

try:
    from mcp.server.mcpserver import Image, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError as exc:
    # The `mcp` extra, not a dependency: see pyproject.toml. Named in the
    # message, as `choose_port` names the `cli` extra.
    raise ImportError(
        "The agent's MCP server needs the MCP SDK: pip install 'ocp-viewer-core[mcp]'"
    ) from exc

from .errors import AgentError
from .guide import TOPICS
from .guide import guide as guide_text
from .tools import CURRENT, DEFAULT_RENDER_SIZE, MAX_RENDER_SIZE, VIEWS, ViewerTools

__all__ = ["INSTRUCTIONS", "build_server", "serve"]

INSTRUCTIONS = """\
Tools for the CAD viewer the user is looking at (OCP CAD Viewer in VS Code, or the standalone OCP Viewer). The viewer is the shared pointing surface between you and the user. Call guide() before your first change to the user's code: it has the rules and the step-by-step patterns (guide("point"), "ask", "measure", "view", "models").

Rules:
1. "This", "these", "here" mean what the user selected or double-clicked in the viewer. Read it with get_selection; never guess.
2. Show before you change: highlight what you are about to change, in your own colour, and let the user confirm or correct it, before editing code.
3. When it is ambiguous, let the user answer by selecting: highlight the candidates, switch the select tool on with set_view(analysis_tool="select", shape_filter=...), ask the user to select the one(s) meant and type "ok", and end your turn. After the "ok", call get_selection, then restore_view.
4. Everything you change in the viewer can be put back: keep the token set_view returns and call restore_view; highlight([]) removes your marks.
5. Prefer numbers to images: render only when a picture helps you or the user.

Face, edge and vertex ids are per object: "/Group/box/edges/edges_3" is edge 3 of the object "/Group/box". In the user's code, select_edges(box, [3]) (and select_faces, select_vertices) from their viewer package selects the same shapes, and edge_ids(box, shapes) (face_ids, vertex_ids) from ocp_viewer_core.selectors gives the ids of shapes, e.g. of what a selector selects, to highlight them. Write readable selectors in the final code (e.g. box.edges().group_by(Axis.Z)[-1]) and check that they select exactly the picked ids.

Camera conventions: front looks from -Y (X right, Z up), rear from +Y, left from -X, right from +X, top from +Z (X right, Y up), bottom from -Z, iso from (+X, -Y, +Z).

If several viewers are open, a tool says so; ask the user which one and pass its port.
"""

_PORT = "port: the viewer's port, only when several viewers are open (see list_viewers)."


def _report(call: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a tool, turning its own errors into the SDK's, whose text reaches the agent."""
    try:
        return call(*args, **kwargs)
    except AgentError as exc:
        raise ToolError(str(exc)) from exc


def build_server(
    viewer, tools: Sequence[Callable[..., Any]] = (), name: str = "ocp-viewer"
) -> MCPServer:
    """The MCP server for `viewer`, with the viewer tools and any extra `tools`.

    `viewer`'s transport must offer `connect(port)` and `viewers()`, as
    `AgentComms` does. A viewer with tools of its own - build123d Studio's
    editor and running-code tools - passes them as `tools`; each is registered
    with `@server.tool()`, its docstring as its description.
    """
    impl = ViewerTools(viewer, viewer.config.session.comms)
    server = MCPServer(name, instructions=INSTRUCTIONS)

    @server.tool(description="List the open viewers, by port, and whether each answers.")
    def list_viewers() -> dict:
        return _report(impl.list_viewers)

    @server.tool(
        description=(
            "How to work with the user through the viewer. Without a topic: the rules and the "
            "list of topics. Read it before your first change to the user's code. Topics: "
            f"{', '.join(TOPICS)} - e.g. guide(\"point\") for acting on what the user marked "
            "(fillet these edges), guide(\"ask\") for letting the user answer by selecting, "
            'guide("measure") for exact versus mesh numbers.'
        )
    )
    def guide(topic: str | None = None) -> str:
        return _report(guide_text, topic)

    @server.tool(
        description=(
            "Read what the user selected in the viewer and what they last double-clicked. "
            "Returns `selected` grouped by object and kind, e.g. "
            '{"/Group/box/edges": [3, 5]} (indices as select_edges(box, [3, 5]) takes them), '
            "the same as component `paths` for highlight/select, `selection_seq` (moves with "
            "every change, also for your own select and when the select tool goes off), and "
            "`last_pick` (component, world point, bounding box) with `pick_seq`, and "
            "`model_seq`, which counts the models shown: indices belong to that model, and "
            "after a re-run of changed code they may name other shapes. "
            'When you asked the user to select and type "ok", call this after the "ok": '
            "earlier it returns the old selection. Then confirm with highlight before editing. "
            + _PORT
        )
    )
    def get_selection(port: int | None = None) -> dict:
        return _report(impl.get_selection, port)

    @server.tool(
        description=(
            "Mark faces, edges, vertices or whole objects in the viewer in the agent's own "
            "colour, separate from the user's selection (where both meet the viewer shows an "
            '"agreed" colour). Paths: "/Group/box/faces/faces_2", "/Group/box/edges/edges_3", '
            '"/Group/box/vertices/vertices_0", or "/Group/box" for the whole object. '
            "Replaces your previous marks; [] removes them. Use it to show what you are about "
            "to change before you change it. Returns `unknown_paths` the viewer did not find. "
            + _PORT
        )
    )
    def highlight(paths: list[str], port: int | None = None) -> dict:
        return _report(impl.highlight, paths, port)

    @server.tool(
        description=(
            "Make the given paths the user's selection, e.g. to put back a selection. Needs the "
            'select tool on (set_view(analysis_tool="select")), else the viewer refuses it and '
            "`error` says so. To point at something, use highlight instead. " + _PORT
        )
    )
    def select(paths: list[str], port: int | None = None) -> dict:
        return _report(impl.select, paths, port)

    @server.tool(
        description=(
            "Clear the user's selection, e.g. after you used it. Your highlight marks stay. "
            + _PORT
        )
    )
    def clear_selection(port: int | None = None) -> dict:
        return _report(impl.clear_selection, port)

    @server.tool(
        description=(
            "The user's camera as they see it now: position, quaternion [x, y, z, w], target, "
            "zoom, ortho, and the screen directions in world coordinates: screen_right, "
            "screen_up, toward_viewer (unit vectors). Use them for words relative to the "
            'user\'s view, e.g. "the top left edge": take the candidates\' centres c, rank by '
            "dot(c - target, screen_up) (higher is further up) and dot(c - target, screen_right) "
            "(lower is further left), dot(c - target, toward_viewer) for front/back; then "
            "highlight the result and let the user confirm. " + _PORT
        )
    )
    def get_view(port: int | None = None) -> dict:
        return _report(impl.get_view, port)

    @server.tool(
        description=(
            "Change what the user sees and get a token to put it back with restore_view. "
            f"view: one of {', '.join(VIEWS)} (front looks from -Y, rear from +Y, left from -X, "
            "right from +X, top from +Z, bottom from -Z, iso from (+X, -Y, +Z)), aimed at the "
            "model's centre. Or place the camera yourself: position, quaternion [x, y, z, w], "
            "target (the point looked at); target alone pans, keeping direction and distance, "
            "e.g. to centre a hole. Not together with view. zoom: 1 frames the model, 4 shows a "
            "quarter of it. get_view tells the current values. "
            "ortho: orthographic (true) or perspective (false). "
            'analysis_tool: "select" lets the user select by clicking (the way to let the user '
            'answer "which one?"), also "distance", "properties", "off". '
            'shape_filter: what a click takes, "none" (anything), "face", "edge", "vertex", "solid". '
            'visible: per object path [faces, edges], 1 shown, 0 hidden, e.g. {"/Group/box": [0, 0]}. '
            "clip_sliders (3 numbers), clip_normals (3 vectors), clip_intersection, clip_planes "
            "(show the plane helpers): any of them opens the viewer's clip tab, which is where "
            'clipping applies. tab: "tree", "clip", "material", "zebra", "studio". '
            "Only what is given changes. Switching the select tool off later clears the user's "
            "selection, so read get_selection before restore_view. " + _PORT
        )
    )
    def set_view(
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
        return _report(
            impl.set_view,
            view=view,
            ortho=ortho,
            position=position,
            quaternion=quaternion,
            target=target,
            zoom=zoom,
            analysis_tool=analysis_tool,
            shape_filter=shape_filter,
            visible=visible,
            clip_sliders=clip_sliders,
            clip_normals=clip_normals,
            clip_intersection=clip_intersection,
            clip_planes=clip_planes,
            tab=tab,
            port=port,
        )

    @server.tool(
        description=(
            "Put back what one set_view changed: camera, tool, shape filter, visibility, clip "
            "settings, tab. A token works once, and not after the model was replaced. A tool "
            "you switched on is switched off again (that clears the user's selection)."
        )
    )
    def restore_view(token: str, port: int | None = None) -> dict:
        return _report(impl.restore_view, token, port)

    @server.tool(
        description=(
            "Render the model and return the image. "
            f'view "{CURRENT}": exactly what the user sees, their camera, zoom and clipping, '
            "without the hover highlight (the camera comes back as get_view gives it). "
            "Otherwise a camera of its own renders, and the "
            f"user's view does not move: view one of {', '.join(VIEWS)} (front looks from -Y, X "
            "right, Z up; rear from +Y; left from -X; right from +X; top from +Z, X right, Y up; "
            "bottom from -Z; iso from (+X, -Y, +Z)), or direction: any vector from the model "
            "towards the camera, e.g. [1, -1, 0.5], instead of view. It aims at the model's "
            "centre; fit: paths of faces, edges, vertices or objects (as highlight takes them) "
            "to aim at and zoom in on until they fill the image, e.g. to look closely at one "
            "hole; zoom: a factor on top (2 = twice as close). ortho null keeps the user's "
            "projection, clip applies the user's clip planes. direction, fit and zoom need a "
            "viewer with three-cad-viewer 5.2.2. The image is on a white background and shows "
            "the user's selection, your "
            "marks and the visibility the user set. max_size: the longest edge in pixels, default "
            f"{DEFAULT_RENDER_SIZE}, at most {MAX_RENDER_SIZE}; ask for more only when you need "
            "detail. An image costs about (width/28)*(height/28) tokens. A hidden or minimised "
            'viewer gives a clipped image. `displaced` is null, or "explode" or "animation" '
            "when parts are not where the model puts them. Prefer numbers (get_selection, scene, code) "
            "when they answer the question. " + _PORT
        ),
        structured_output=False,
    )
    def render(
        view: str = "iso",
        ortho: bool | None = None,
        clip: bool = False,
        max_size: int = DEFAULT_RENDER_SIZE,
        port: int | None = None,
        direction: list[float] | None = None,
        fit: list[str] | None = None,
        zoom: float | None = None,
    ) -> list:
        result = _report(
            impl.render, view, ortho, clip, max_size, port, direction=direction, fit=fit, zoom=zoom
        )
        meta = {key: result[key] for key in ("size", "original_size", "camera", "displaced")}
        return [Image(data=result["png"], format="png"), json.dumps(meta)]

    @server.tool(
        description=(
            "List the objects of the shown model by path, with whether their faces and edges "
            'are "shown", "hidden" or "none" (the object has no faces, or no edges), and with '
            "counts: face_count and edge_count, so face paths are /<object>/faces/faces_0 to "
            "faces_<face_count - 1>. Paths are what highlight, measure, set_view(visible=...) "
            "and get_selection use. " + _PORT
        )
    )
    def scene(counts: bool = True, port: int | None = None) -> dict:
        return _report(impl.scene, counts, port)

    @server.tool(
        description=(
            "Measure in the viewer, from its mesh. paths: for each face, edge, vertex or object "
            "path its properties: shape_type, geom_type (exact, e.g. Plane, Cylinder, Circle, "
            "Line), refpoint, and result (center, area or length, for a circle center and "
            "radius, angle to XY, bounding box; volume for an object). between: two paths, "
            "their minimum and centre-to-centre distance, with the angle where it applies. "
            "Numbers come from the tessellation: exact for planes and straight edges, within "
            "the tessellation tolerance for curved geometry (mesh_based: true); for exact "
            "values compute them in the user's code. Use it to identify what the user picked "
            '("which hole is this, how big?") and to check before you change. ' + _PORT
        )
    )
    def measure(
        paths: list[str] | None = None,
        between: list[str] | None = None,
        port: int | None = None,
    ) -> dict:
        return _report(impl.measure, paths, between, port)

    for extra in tools:
        server.tool()(extra)

    return server


def serve(viewer, tools: Sequence[Callable[..., Any]] = (), name: str = "ocp-viewer") -> None:
    """Run the MCP server for `viewer` over stdio until the client disconnects."""
    build_server(viewer, tools, name).run("stdio")
