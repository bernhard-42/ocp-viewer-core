"""The agent's viewer tools, on a scripted transport: no SDK, no viewer.

`ScriptedComms` plays a viewer the way the page answers: it keeps a status,
records what is sent, and answers an agent action one status read late, as a
real page does (the outcome is recorded after the config arrives, so the read
right after the send is stale - review finding 7).
"""

import io
import os
import re
from typing import Any

import pytest
from PIL import Image

from ocp_viewer_core import websocket
from ocp_viewer_core.comms import Comms, Session
from ocp_viewer_core.config import Config
from ocp_viewer_core.mcp import comms as agent_comms
from ocp_viewer_core.mcp.tools import AgentError, ViewerTools
from ocp_viewer_core.show import Viewer

EXCLUDE_KEYS = ("cad_width", "height", "viewer", "anchor", "pinning")

TWO_BOXES = {
    "/Group/red_box": [1, 1],
    "/Group/blue_box": [1, 1],
}


class ScriptedComms(Comms[None]):
    def __init__(self, status=None, capture_size=(800, 600), live=(3939,)):
        super().__init__()
        self.state: dict[str, Any] = {"states": dict(TWO_BOXES), **(status or {})}
        self.sent = []
        self.commands = []
        self.connected = []
        self.capture_size = capture_size
        # what the page's canvas gives: RGB here, RGBA with a transparent
        # background in a viewer that clears with alpha 0 (three-cad-viewer)
        self.capture_image = None
        self.live = list(live)
        self.answer = None  # what the next agent action records, or "silent"
        self._pending = None

    # what ViewerTools needs beyond Comms
    def connect(self, port=None):
        port = port if port is not None else self.live[0]
        self.connected.append(port)
        return port

    def viewers(self):
        return [{"port": p, "live": True} for p in self.live]

    # Comms
    def workspace_config(self):
        return {"_splash": False}

    def status(self):
        answer = dict(self.state)
        if self._pending is not None:
            self.state.update(self._pending)
            self._pending = None
        return answer

    def send_config(self, config, timeit=False):
        self.sent.append(config["config"])
        actions = [
            k
            for k in config["config"]
            if k in ("agentHighlight", "selection", "clearSelection", "agentMeasure")
        ]
        if len(actions) > 0 and self.answer != "silent":
            last = self.state.get("last_action")
            seq = 1 if last is None else last["seq"] + 1
            outcome = {"seq": seq, "unknown_paths": {}, "error": None}
            if self.answer is not None:
                outcome.update(self.answer)
            self._pending = {"last_action": outcome}

    def send_command(self, data, timeit=False):
        self.commands.append(data)
        if data.get("type") == "screenshot" and self.capture_size is not None:
            image = self.capture_image or Image.new("RGB", self.capture_size, (255, 0, 0))
            image.save(data["filename"])
            self.state["last_capture"] = {
                "filename": data["filename"],
                "camera": {"view": data.get("view"), "ortho": True},
                # three-cad-viewer's Displacement: null, "explode" or "animation".
                "displaced": None,
            }
        return {}


@pytest.fixture(name="comms")
def _comms():
    return ScriptedComms()


def make_tools(comms):
    viewer = Viewer[None](Config(Session(comms), EXCLUDE_KEYS))
    return ViewerTools(viewer, comms, action_timeout_s=0.5)


@pytest.fixture(name="tools")
def _tools(comms):
    return make_tools(comms)


# --- get_selection ----------------------------------------------------------


def test_the_selection_comes_grouped_and_as_paths(comms, tools):
    comms.state.update(
        selected={"/Group/red_box/edges": [9, 5], "/Group/blue_box/faces": [2], "/Group/blue_box/solids": [0]},
        selection_seq=5,
    )
    result = tools.get_selection()
    assert result["selected"] == {
        "/Group/red_box/edges": [9, 5],
        "/Group/blue_box/faces": [2],
        "/Group/blue_box/solids": [0],
    }
    assert result["paths"] == [
        "/Group/red_box/edges/edges_9",
        "/Group/red_box/edges/edges_5",
        "/Group/blue_box/faces/faces_2",
        "/Group/blue_box",
    ]
    assert result["selection_seq"] == 5


def test_an_empty_selection(comms, tools):
    result = tools.get_selection()
    assert result["selected"] == {}
    assert result["paths"] == []
    assert result["selection_seq"] is None


def test_the_last_pick_on_the_shown_model(comms, tools):
    pick = {"path": "/Group", "name": "red_box", "component": "/Group/red_box/faces/faces_3", "point": [1, 2, 3]}
    comms.state.update(lastPick=pick, pick_seq=2)
    result = tools.get_selection()
    assert result["last_pick"] == pick
    assert result["pick_seq"] == 2


def test_a_pick_on_a_model_no_longer_shown_is_reported_stale(comms, tools):
    pick = {"path": "/Group", "name": "gone", "component": "/Group/gone/edges/edges_1", "point": None}
    comms.state.update(lastPick=pick, pick_seq=2)
    result = tools.get_selection()
    assert result["last_pick"] is None
    assert result["stale_pick"] == "/Group/gone/edges/edges_1"


# --- highlight, select, clear_selection --------------------------------------


def test_highlight_waits_for_the_viewers_answer(comms, tools):
    result = tools.highlight(["/Group/red_box/faces/faces_0", "/Group/nope"])
    assert comms.sent == [{"agentHighlight": ["/Group/red_box/faces/faces_0", "/Group/nope"]}]
    assert result == {"unknown_paths": [], "error": None}


def test_highlight_reports_paths_the_viewer_did_not_find(comms, tools):
    comms.answer = {"unknown_paths": {"agentHighlight": ["/Group/nope"]}}
    result = tools.highlight(["/Group/red_box", "/Group/nope"])
    assert result["unknown_paths"] == ["/Group/nope"]


def test_select_passes_the_viewers_refusal_on(comms, tools):
    comms.answer = {"error": {"key": "selection", "message": "the select tool is not active"}}
    result = tools.select(["/Group/red_box/edges/edges_1"])
    assert comms.sent == [{"selection": ["/Group/red_box/edges/edges_1"]}]
    assert result["error"] == "the select tool is not active"


def test_clear_selection(comms, tools):
    tools.clear_selection()
    assert comms.sent == [{"clearSelection": True}]


def test_an_action_without_an_answer_is_an_error(comms, tools):
    comms.answer = "silent"
    with pytest.raises(AgentError, match="did not answer"):
        tools.highlight(["/Group/red_box"])


# --- set_view, restore_view --------------------------------------------------

USER_VIEW = {
    "position": [10, -10, 10],
    "quaternion": [0.1, 0.2, 0.3, 0.9],
    "target": [0, 0, 0],
    "zoom": 1.5,
    "ortho": True,
    "shape_filter": "none",
    "tab": "tree",
    "clip_planes": False,
    "clip_intersection": False,
    "clip_slider_0": 4,
    "clip_slider_1": 4,
    "clip_slider_2": 4,
    "clip_normal_0": [-1, 0, 0],
    "clip_normal_1": [0, -1, 0],
    "clip_normal_2": [0, 0, -1],
}


def test_set_view_sends_only_what_it_was_given(comms, tools):
    comms.state.update(USER_VIEW)
    tools.set_view(view="front", analysis_tool="select", shape_filter="edge")
    assert comms.sent == [{"resetCamera": "front", "analysisTool": "select", "shapeFilter": "edge"}]


def test_restore_view_puts_back_what_set_view_changed(comms, tools):
    comms.state.update(USER_VIEW)
    token = tools.set_view(view="top", shape_filter="face", visible={"/Group/blue_box": [0, 0]})["token"]
    comms.sent.clear()
    tools.restore_view(token)
    assert comms.sent == [
        # First: three-cad-viewer's setCameraTarget pans, moving the camera
        # with the target, so a target sent after a position shifts it.
        {"target": [0, 0, 0]},
        {
            "position": [10, -10, 10],
            "quaternion": [0.1, 0.2, 0.3, 0.9],
            "ortho": True,
            "shapeFilter": "none",
            "states": TWO_BOXES,
        },
        # Last: with a perspective camera the zoom is its distance, which a
        # position sent after it would undo (three-cad-viewer camera.ts).
        {"zoom": 1.5},
    ]


def test_restore_view_switches_the_agents_tool_off(comms, tools):
    comms.state.update(USER_VIEW)
    token = tools.set_view(analysis_tool="select")["token"]
    comms.sent.clear()
    tools.restore_view(token)
    assert comms.sent == [{"analysisTool": "off"}]


def test_restore_view_puts_back_a_tool_the_status_reports(comms, tools):
    comms.state.update(USER_VIEW, activeTool="DistanceMeasurement")
    token = tools.set_view(analysis_tool="select")["token"]
    comms.sent.clear()
    tools.restore_view(token)
    assert comms.sent == [{"analysisTool": "distance"}]


def test_the_select_tool_a_selection_shows_is_on_is_left_alone(comms, tools):
    # VS Code's status has no activeTool. A selection exists only while the
    # select tool is on (switching a tool off clears it, display.ts), so it
    # tells. Sending the tool again would clear the selection: the core's
    # analysisTool switches the active tool off before switching one on
    # (js/src/apply.js), also when it is the same tool.
    comms.state.update(USER_VIEW, selected={"/Group/red_box/edges": [9, 5]})
    token = tools.set_view(analysis_tool="select", shape_filter="edge")["token"]
    assert comms.sent == [{"shapeFilter": "edge"}]
    comms.sent.clear()
    tools.restore_view(token)
    assert comms.sent == [{"shapeFilter": "none"}]


def test_clipping_opens_the_clip_tab_and_restore_view_closes_it(comms, tools):
    # three-cad-viewer clips only while the clip tab is open (display.ts).
    comms.state.update(USER_VIEW)
    token = tools.set_view(clip_planes=True, clip_sliders=[1, 2, 3])["token"]
    assert comms.sent == [
        {"tab": "clip", "clipPlaneHelpers": True, "clipSlider0": 1, "clipSlider1": 2, "clipSlider2": 3}
    ]
    comms.sent.clear()
    tools.restore_view(token)
    assert comms.sent == [
        {"tab": "tree", "clipPlaneHelpers": False, "clipSlider0": 4, "clipSlider1": 4, "clipSlider2": 4}
    ]


def test_a_token_is_used_once(comms, tools):
    comms.state.update(USER_VIEW)
    token = tools.set_view(view="top")["token"]
    tools.restore_view(token)
    with pytest.raises(AgentError, match="unknown"):
        tools.restore_view(token)


def test_a_token_for_a_rerun_with_the_same_names_is_refused(comms, tools):
    # model_seq (JavaScript 1.2.1) counts the models shown, so a re-run that
    # keeps every object name still counts as another model.
    comms.state.update(USER_VIEW, model_seq=4)
    token = tools.set_view(view="top")["token"]
    comms.state["model_seq"] = 5
    comms.sent.clear()
    with pytest.raises(AgentError, match="another model"):
        tools.restore_view(token)
    assert comms.sent == []


def test_a_token_for_a_replaced_model_is_refused(comms, tools):
    comms.state.update(USER_VIEW)
    token = tools.set_view(view="top")["token"]
    comms.state["states"] = {"/Group/other": [1, 1]}
    comms.sent.clear()
    with pytest.raises(AgentError, match="another model"):
        tools.restore_view(token)
    assert comms.sent == []


def test_set_view_refuses_an_unknown_view(comms, tools):
    with pytest.raises(AgentError, match="sideways"):
        tools.set_view(view="sideways")
    assert comms.sent == []


def test_set_view_takes_the_camera_fields(comms, tools):
    comms.state.update(USER_VIEW)
    tools.set_view(position=[5, -5, 5], quaternion=[0, 0, 0, 1], target=[1, 2, 3], zoom=4)
    assert comms.sent == [
        {"target": [1, 2, 3]},
        {"position": [5, -5, 5], "quaternion": [0, 0, 0, 1]},
        {"zoom": 4},
    ]


def test_a_target_alone_pans_and_keeps_the_viewing_direction(comms, tools):
    comms.state.update(USER_VIEW)  # position (10, -10, 10), target (0, 0, 0)
    tools.set_view(target=[1, 2, 3], zoom=3)
    # three-cad-viewer's setCameraTarget keeps the offset of the camera itself
    assert comms.sent == [{"target": [1, 2, 3]}, {"zoom": 3}]


def test_restore_view_puts_back_a_camera_set_by_fields(comms, tools):
    comms.state.update(USER_VIEW)
    token = tools.set_view(target=[1, 2, 3], zoom=3)["token"]
    comms.sent.clear()
    tools.restore_view(token)
    assert comms.sent == [
        {"target": [0, 0, 0]},
        {"position": [10, -10, 10], "quaternion": [0.1, 0.2, 0.3, 0.9], "ortho": True},
        {"zoom": 1.5},
    ]


def test_a_preset_view_and_a_camera_position_do_not_mix(comms, tools):
    with pytest.raises(AgentError, match="either"):
        tools.set_view(view="top", target=[0, 0, 0])
    assert comms.sent == []


# --- get_view -----------------------------------------------------------------

# The iso view of the two boxes, as OCP CAD Viewer for VS Code reported it on
# 2026-12-01: quaternion [x, y, z, w], camera at (+X, -Y, +Z) from the target.
ISO_CAMERA = {
    "position": [7.623724356957945, -6.123724356957945, 6.123724356957945],
    "quaternion": [0.4247082002778669, 0.17591989660616117, 0.33985114297998736, 0.8204732385702832],
    "target": [1.5, 0, 0],
    "zoom": 1,
    "ortho": True,
}


def close(a, b):
    return all(abs(x - y) < 1e-3 for x, y in zip(a, b, strict=True))


def test_get_view_gives_the_users_camera_and_its_screen_directions(comms, tools):
    comms.state.update(ISO_CAMERA)
    view = tools.get_view()
    assert view["position"] == ISO_CAMERA["position"]
    assert view["target"] == [1.5, 0, 0]
    assert (view["zoom"], view["ortho"]) == (1, True)
    assert close(view["screen_right"], [0.7071, 0.7071, 0])
    assert close(view["screen_up"], [-0.4082, 0.4082, 0.8165])
    # equal to the direction from the target to the camera
    assert close(view["toward_viewer"], [0.5774, -0.5774, 0.5774])


def test_get_view_without_a_camera_is_an_error(comms, tools):
    with pytest.raises(AgentError, match="camera"):
        tools.get_view()


# --- render -----------------------------------------------------------------


def png_size(data):
    return Image.open(io.BytesIO(data)).size


def test_render_returns_the_image_and_the_camera(comms, tools):
    result = tools.render("front")
    assert png_size(result["png"]) == (800, 600)
    assert result["camera"] == {"view": "front", "ortho": True}
    assert result["displaced"] is None
    command = comms.commands[0]
    assert (command["type"], command["view"], command["clip"]) == ("screenshot", "front", False)


def test_render_scales_down_to_max_size(comms, tools):
    comms.capture_size = (3200, 2000)
    result = tools.render("iso", max_size=1280)
    assert png_size(result["png"]) == (1280, 800)
    assert result["original_size"] == [3200, 2000]


def test_render_puts_a_transparent_capture_on_white(comms, tools):
    # three-cad-viewer clears with alpha 0, so the background of a capture is
    # transparent; how a client shows that to a model is the client's choice
    image = Image.new("RGBA", (100, 80), (0, 0, 0, 0))
    image.paste((200, 0, 0, 255), (40, 30, 60, 50))
    comms.capture_image = image
    result = Image.open(io.BytesIO(tools.render("iso")["png"]))
    assert result.mode == "RGB"
    assert result.getpixel((0, 0)) == (255, 255, 255)
    assert result.getpixel((50, 40)) == (200, 0, 0)


def test_render_never_scales_up(comms, tools):
    comms.capture_size = (400, 300)
    assert png_size(tools.render("iso", max_size=2576)["png"]) == (400, 300)


@pytest.mark.parametrize("max_size", [0, 2577])
def test_render_refuses_a_max_size_out_of_range(tools, max_size):
    with pytest.raises(AgentError, match="max_size"):
        tools.render("iso", max_size=max_size)


def test_render_uses_a_fresh_file_and_removes_it(comms, tools):
    tools.render("iso")
    tools.render("iso")
    first, second = (c["filename"] for c in comms.commands)
    assert first != second
    assert not (os.path.exists(first) or os.path.exists(second))


def test_render_reports_a_failed_capture(comms, tools):
    comms.capture_size = None
    comms.state["last_capture"] = {"filename": "whatever", "error": "no model"}
    tools.capture_timeout_s = 0.2

    def failing(data, timeit=False):
        comms.commands.append(data)
        comms.state["last_capture"] = {"filename": data["filename"], "error": "Viewer.render() must be called"}
        return {}

    comms.send_command = failing
    with pytest.raises(AgentError, match="must be called"):
        tools.render("iso")


def test_render_refuses_an_unknown_view(comms, tools):
    with pytest.raises(AgentError, match="sideways"):
        tools.render("sideways")
    assert comms.commands == []


def test_render_current_is_the_users_view(comms, tools):
    comms.state.update(ISO_CAMERA)
    comms.capture_size = (1600, 1000)
    result = tools.render("current", max_size=800)
    command = comms.commands[0]
    # three-cad-viewer 5.2.2: a copy of the user's camera, without hover
    assert (command["type"], command["view"]) == ("screenshot", "current")
    assert png_size(result["png"]) == (800, 500)
    assert result["camera"]["target"] == [1.5, 0, 0]
    assert close(result["camera"]["toward_viewer"], [0.5774, -0.5774, 0.5774])


def test_render_current_falls_back_to_a_screenshot_on_an_older_viewer(comms, tools):
    comms.state.update(ISO_CAMERA)
    tools.capture_timeout_s = 0.2
    real = comms.send_command

    def older(data, timeit=False):
        if data.get("view") == "current":
            comms.commands.append(data)
            comms.state["last_capture"] = {"filename": data["filename"], "error": 'Error: Unknown view "current"'}
            return {}
        return real(data, timeit)

    comms.send_command = older
    result = tools.render("current")
    assert [set(c) for c in comms.commands] == [{"type", "filename", "view", "clip"}, {"type", "filename"}]
    assert png_size(result["png"]) == (800, 600)


def test_render_from_a_direction_fitting_paths(comms, tools):
    tools.render(direction=[1, -1, 0.5], fit=["/Group/red_box/faces/faces_2"], zoom=1.5)
    command = comms.commands[0]
    assert command["direction"] == [1, -1, 0.5]
    assert command["fit"] == ["/Group/red_box/faces/faces_2"]
    assert command["zoom"] == 1.5
    assert "view" not in command


def test_render_a_preset_fitting_paths(comms, tools):
    tools.render("top", fit=["/Group/red_box"])
    command = comms.commands[0]
    assert (command["view"], command["fit"]) == ("top", ["/Group/red_box"])


@pytest.mark.parametrize(
    "args",
    [
        {"view": "current", "fit": ["/Group/red_box"]},
        {"view": "current", "direction": [1, 0, 0]},
        {"direction": [1, 0]},
        {"view": "iso", "zoom": 0},
    ],
)
def test_render_refuses_what_cannot_be_rendered(comms, tools, args):
    with pytest.raises(AgentError):
        tools.render(**args)
    assert comms.commands == []


# --- measure ------------------------------------------------------------------

FACE_PROPERTIES = {
    "meshBased": True,
    "shape_type": "Face",
    "geom_type": "Plane",
    "refpoint": [0.5, 0, 0],
    "result": [{"center": [0.5, 0, 0]}, {"area": 6.0}],
}


def test_measure_gives_properties_from_the_viewers_mesh(comms, tools):
    comms.answer = {"values": {"agentMeasure": {"properties": {"/Group/red_box/faces/faces_0": FACE_PROPERTIES}}}}
    result = tools.measure(paths=["/Group/red_box/faces/faces_0"])
    assert comms.sent == [{"agentMeasure": {"properties": ["/Group/red_box/faces/faces_0"]}}]
    assert result["properties"]["/Group/red_box/faces/faces_0"]["geom_type"] == "Plane"
    assert result["mesh_based"] is True


def test_measure_between_two_paths(comms, tools):
    distance = {"min": {"result": [{"distance": 2.0}]}, "center": {"result": [{"distance": 3.0}]}}
    comms.answer = {"values": {"agentMeasure": {"distance": distance}}}
    result = tools.measure(between=["/Group/red_box/faces/faces_0", "/Group/blue_box/faces/faces_1"])
    assert comms.sent == [
        {"agentMeasure": {"distance": ["/Group/red_box/faces/faces_0", "/Group/blue_box/faces/faces_1"]}}
    ]
    assert result["distance"] == distance


def test_measure_reports_paths_the_viewer_did_not_find(comms, tools):
    comms.answer = {"values": {"agentMeasure": {"properties": {}}}, "unknown_paths": {"agentMeasure": ["/nope"]}}
    assert tools.measure(paths=["/nope"])["unknown_paths"] == ["/nope"]


def test_measure_needs_something_to_measure(comms, tools):
    with pytest.raises(AgentError, match="paths"):
        tools.measure()
    with pytest.raises(AgentError, match="two"):
        tools.measure(between=["/a"])
    assert comms.sent == []


def test_measure_from_a_viewer_too_old_for_it_says_so(comms, tools):
    # JavaScript 1.2.0 answers the block without values
    with pytest.raises(AgentError, match="1.2.1"):
        tools.measure(paths=["/Group/red_box"])


def test_scene_adds_face_and_edge_counts(comms, tools):
    counts = {"/Group/red_box": {"faces": 6, "edges": 12}, "/Group/blue_box": {"faces": 6, "edges": 12}}
    comms.answer = {"values": {"agentMeasure": {"counts": counts}}}
    objects = tools.scene()["objects"]
    assert comms.sent == [{"agentMeasure": {"counts": ["/Group/red_box", "/Group/blue_box"]}}]
    assert objects[0] == {"path": "/Group/red_box", "faces": "shown", "edges": "shown", "face_count": 6, "edge_count": 12}


def test_get_selection_names_the_model(comms, tools):
    comms.state["model_seq"] = 7
    assert tools.get_selection()["model_seq"] == 7


# --- scene, list_viewers, the port -------------------------------------------


def test_scene_lists_the_objects_and_their_visibility(comms, tools):
    comms.state["states"] = {"/Group/red_box": [1, 1], "/Group/wire": [3, 1], "/Group/hidden": [0, 0]}
    assert tools.scene(counts=False)["objects"] == [
        {"path": "/Group/red_box", "faces": "shown", "edges": "shown"},
        {"path": "/Group/wire", "faces": "none", "edges": "shown"},
        {"path": "/Group/hidden", "faces": "hidden", "edges": "hidden"},
    ]


def test_list_viewers(comms, tools):
    assert tools.list_viewers() == {"viewers": [{"port": 3939, "live": True}]}


def test_every_tool_connects_with_the_port_it_was_given(comms, tools):
    tools.get_selection(port=3940)
    tools.scene()
    assert comms.connected == [3940, 3939]


# --- AgentComms --------------------------------------------------------------


def test_several_viewers_are_an_error_naming_them_not_a_prompt(monkeypatch):
    monkeypatch.delenv("OCP_PORT", raising=False)
    monkeypatch.setattr(websocket, "get_ports", lambda: ["3939", "3940"])
    monkeypatch.setattr(websocket, "port_check", lambda port, host="127.0.0.1": True)
    with pytest.raises(AgentError, match=r"3939.*3940"):
        agent_comms.AgentComms().connect()


def test_no_viewer_is_an_error(monkeypatch):
    monkeypatch.delenv("OCP_PORT", raising=False)
    monkeypatch.setattr(websocket, "get_ports", list)
    monkeypatch.setattr(websocket, "port_check", lambda port, host="127.0.0.1": False)
    monkeypatch.setattr(agent_comms, "port_check", lambda port, host="127.0.0.1": False)
    with pytest.raises(AgentError, match="No viewer"):
        agent_comms.AgentComms().connect()


def test_a_given_port_that_does_not_answer_is_an_error(monkeypatch):
    monkeypatch.setattr(agent_comms, "port_check", lambda port, host="127.0.0.1": False)
    with pytest.raises(AgentError, match="3941"):
        agent_comms.AgentComms().connect(3941)


def test_the_port_is_found_again_on_every_call(monkeypatch):
    monkeypatch.delenv("OCP_PORT", raising=False)
    ports = [["3939"], ["3940"]]
    monkeypatch.setattr(websocket, "get_ports", lambda: ports.pop(0))
    monkeypatch.setattr(websocket, "port_check", lambda port, host="127.0.0.1": True)
    monkeypatch.setattr(agent_comms, "port_check", lambda port, host="127.0.0.1": True)
    comms = agent_comms.AgentComms()
    assert comms.connect() == 3939
    assert comms.connect() == 3940
    assert comms.port == 3940


def test_a_pinned_port_skips_discovery(monkeypatch):
    monkeypatch.setattr(websocket, "get_ports", lambda: pytest.fail("no discovery"))
    monkeypatch.setattr(agent_comms, "port_check", lambda port, host="127.0.0.1": True)
    assert agent_comms.AgentComms(port=3945).connect() == 3945


# --- guide ----------------------------------------------------------------------


def test_guide_without_a_topic_lists_the_topics_and_the_rules():
    from ocp_viewer_core.mcp.guide import TOPICS, guide

    text = guide()
    for topic in TOPICS:
        assert topic in text
    assert "Show before you change" in text


def test_every_topic_has_text_and_names_only_existing_tools():
    from ocp_viewer_core.mcp.guide import TOPICS, guide

    tools = {
        "list_viewers", "get_view", "get_selection", "highlight", "select", "clear_selection",
        "set_view", "restore_view", "render", "scene", "measure", "guide",
    }
    # what the texts may call that is not a tool: the core's selector helpers
    # and build123d / Python names
    others = {
        "select_edges", "select_faces", "select_vertices", "edge_ids", "face_ids",
        "vertex_ids", "show", "filter_by", "group_by", "sort_by", "edges", "faces",
        "vertices", "distance_to", "make_line", "fillet", "chamfer", "dot",
    }
    for topic in TOPICS:
        text = guide(topic)
        assert len(text) > 200, topic
        # bare calls only, not methods: `name(` not preceded by a dot or a letter
        called = set(re.findall(r"(?<![\w.])([a-z][a-z_]*)\((?!s\))", text))
        assert called - tools - others == set(), (topic, called - tools - others)


def test_an_unknown_topic_names_the_topics():
    from ocp_viewer_core.mcp.guide import TOPICS, guide

    with pytest.raises(AgentError) as error:
        guide("nonsense")
    for topic in TOPICS:
        assert topic in str(error.value)
