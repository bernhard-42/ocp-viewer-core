"""The `guide` tool: how to work with the user through the viewer, on request.

Server instructions are not reliably in front of the model: Claude Code cuts
them at 4,096 characters, Antigravity CLI stores them and reads them only on
demand (requirements N6, measured 2026-10-26). A tool is in every client's tool
list, so the collaboration patterns live here, one topic at a time, and the
tool descriptions point to them. The patterns are vision.md §2.2's, with what
the work of 2026-12-01 added (exact measurement outside the viewer, viewer ids
from shapes, model_seq, the user's screen directions).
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

from .errors import AgentError

__all__ = ["TOPICS", "guide"]

RULES = """\
Rules for working with the user through the viewer:

1. The viewer is the shared pointing surface. "This", "these", "here" mean what the user selected or double-clicked. Read it with get_selection; never guess.
2. Show before you change. highlight what you are about to change and let the user confirm or correct it before you edit their code.
3. When it is ambiguous, let the user answer by selecting (topic "ask"), not by describing.
4. Put back what you changed in the viewer: restore_view with the token set_view gave you, highlight([]) for your marks.
5. Numbers before images. measure and the user's own code answer most questions; render when a picture helps you or the user.
6. Indices belong to one model. After the code changed and ran again, recompute them (topic "models").
"""

TOPICS = {
    "point": """\
The user points, you act ("fillet the edges I marked", "make this thicker").

1. get_selection. `selected` is grouped by object and kind, e.g. {"/Group/Solid(0)/edges": [25, 27]}; `paths` are the same as component paths.
2. Find the shapes in the user's code: run it in a separate interpreter (topic "models") and take select_edges(part, [25, 27]) (or select_faces, select_vertices) from ocp_viewer_core.selectors. The object path's last part is the name show gave it; scene lists the objects.
3. Write a readable selector that states what is meant, e.g. part.edges().filter_by(GeomType.CIRCLE).group_by(Axis.X)[-1], never part.edges()[25]: indices change when the code before them changes.
4. Check it selects exactly the user's shapes: edge_ids(part, <selector result>) gives the viewer ids (also face_ids, vertex_ids). highlight those paths: /Group/Solid(0)/edges/edges_<id>. Where your marks and the user's selection meet, the viewer shows an "agreed" colour.
5. If it selects more or less, refine the selector and highlight again. When it matches, say so and ask the user to confirm.
6. Only then edit the user's file, run it, and explain the selector in one sentence. highlight([]) at the end.

Exception: when no readable selector reproduces the picks, say so plainly and use a position-based filter.
""",
    "ask": """\
Which one do you mean? Let the user answer by selecting.

1. highlight the candidates (your colour, not the user's selection).
2. set_view(analysis_tool="select", shape_filter="edge") (or "face", "vertex", "solid"); keep the token. If the user already has a selection, the select tool is on and stays on.
3. Ask: "Select the one(s) you mean in the viewer, then type ok." End your turn.
4. After the user's "ok": get_selection. Reading it before the "ok" returns the old selection. selection_seq tells you whether it changed.
5. restore_view(token) - this switches a tool you switched on off again, which clears the user's selection, so read it first. highlight([]).
""",
    "measure": """\
Measuring.

- Exact values: compute them from the B-rep in the user's code, in a separate interpreter (topic "models"): edge.radius, face.area, part.volume, a.distance_to(b), face.normal_at(), edge.length. Take the shapes the user picked with select_edges / select_faces.
- Quick values without code: measure(paths=[...]) and measure(between=[a, b]) in the viewer. Types (Plane, Cylinder, Circle, Line ...) are exact; numbers come from the tessellation: exact for planes and straight edges, approximate for curved geometry. Good to identify what the user picked ("which hole is this, how big?"), not to verify a tolerance.
- scene gives each object's face_count and edge_count, so its face paths are faces_0 to faces_<face_count - 1>.
- Say which kind of number you report: exact (from code) or from the viewer's mesh.

Showing a measurement in the viewer (lines, points, text) needs a show, with its side effects (topic "models").
""",
    "view": """\
The user's view and your images.

- get_view: the user's camera, and screen_right, screen_up, toward_viewer as world vectors. For "the top left edge", "the front face": take the candidates' centres c, rank by dot(c - target, screen_up) (higher is up) and dot(c - target, screen_right) (lower is left), dot(c - target, toward_viewer) for front/back. Then highlight your choice and let the user confirm.
- set_view changes what the user sees: a preset view, or position / quaternion / target / zoom (target alone pans), visibility per object, clipping, the active tool. Keep the token and restore_view when done; tell the user what you changed.
- render(view="current") is exactly the user's view. render with a preset, a direction, fit (paths to frame) and zoom uses a camera of its own and never moves the user's view: use it to look closer at something yourself.
- Prefer numbers to images; an image costs about (width/28)*(height/28) tokens.
""",
    "models": """\
Models, runs and indices.

- The viewer shows the last model a show sent. Indices (edges_25) and selections belong to that model. get_selection reports model_seq, which counts the models shown: when it moved, recompute ids from your selector (edge_ids) instead of reusing old ones.
- To compute without touching the viewer, run the user's code in a separate interpreter of the user's environment with show stubbed out, e.g. import their viewer package (ocp_vscode or ocp_viewer) first and replace its show and show_object by a function that does nothing, then execute the script with runpy. The user's selection, marks and camera stay as they are.
- A show from your own script replaces the model: the user's selection and your marks are cleared, model_seq moves, view tokens are refused, the camera stays. Read the selection first, and tell the user that their next run brings their model back. This is also how to draw helper geometry (lines between points with Edge.make_line, small spheres, 3D text) beside the model.
- Edit the user's file only after they agreed (topic "point"); run it the way they do, so the viewer shows their result.
""",
}


def guide(topic: str | None = None) -> str:
    """The rules and the list of topics, or one topic's text."""
    if topic is None:
        listing = "\n".join(f"- {name}: {text.splitlines()[0]}" for name, text in TOPICS.items())
        return f"{RULES}\nTopics, read with guide(topic):\n{listing}\n"
    if topic not in TOPICS:
        raise AgentError(f"No topic {topic!r}. Topics: {', '.join(TOPICS)}.")
    return TOPICS[topic]
