# Changelog

Since 1.0.2 the Python and JavaScript halves version separately on the patch level and agree on major.minor - see `Development.md`. Entries say which half they belong to.

## Python v1.3.0 (2026-12-01)

**An MCP server for agents**

- **`python -m ocp_viewer_core.mcp`**: an MCP server an agent CLI starts over stdio (e.g. `claude mcp add ocp-viewer -- <python> -m ocp_viewer_core.mcp`), with tools for the viewer the user is looking at, in VS Code or the standalone viewer: `get_selection` (what the user selected and last double-clicked), `highlight` (marks in the agent's own colour), `select`, `clear_selection`, `get_view` (the user's camera and its screen directions, for "the top left edge"), `set_view` / `restore_view` (camera by preset or by position, target and zoom, analysis tool, shape filter, visibility, clipping, tab), `render` (exactly the user's view without the hover highlight, or a camera of its own that does not move the user's: a preset view or any direction, optionally framing given faces, edges or objects (`fit`) and zoomed; on a white background, at most 1280 px on the long side by default and 2576 on request), `scene` (the objects, their visibility and their face and edge counts), `measure` (properties of faces, edges and objects and the distance between two, from the viewer's mesh: exact types, values exact for planes and lines and within the tessellation tolerance otherwise) and `list_viewers`. It finds the viewer for every call, and with several viewers open it says so instead of asking. Exact B-rep measurements stay with the agent's own code.
- **`guide()` and `guide(topic)`**: the rules and step-by-step patterns for working with the user through the viewer (acting on what the user marked, letting the user answer by selecting, exact versus mesh measurement, the user's view, models and indices), as a tool, because not every client puts server instructions in front of the model.
- **`edge_ids`, `face_ids`, `vertex_ids`** in `ocp_viewer_core.selectors`: the viewer's indices of given build123d or CadQuery shapes, the inverse of `select_edges`, `select_faces` and `select_vertices`. They follow the viewer's numbering also where build123d's `edges()` differs (degenerated edges of cones and spheres). An agent uses them to highlight what a selector selects.
- **Install with the `mcp` extra**: `pip install 'ocp-viewer-core[mcp]'` (`mcp>=2.3,<3`). Nothing else in the core imports the server.
- **For hosts**: `ocp_viewer_core.mcp.server.serve(viewer, tools)` serves a `Viewer` whose transport offers `connect(port)` and `viewers()`, as `ocp_viewer_core.mcp.comms.AgentComms` does, plus tools of the host's own.
- **The agent's capture takes `direction`, `fit`, `zoom` and the view `"current"`** (`_agent_capture`, used by the MCP server only), and `_agent_measure` asks the viewer for measurements; they need JavaScript 1.3.0 and three-cad-viewer 5.2.2. The key `agent_measure` joins the agent's keys in `keys.py`.
- **A minor release, because the MCP server is a feature**: major.minor is the contract between the halves (`Development.md`), so Python 1.3 goes with JavaScript 1.3, and a viewer takes it with a release that requires 1.3. For a viewer nothing else changes: the new methods are the agent's private ones and the inverse helpers.

## JavaScript v1.3.0 (2026-12-01)

- **Requires three-cad-viewer 5.2.2**: the peer range is `>=5.2.2 <5.3.0` (was `>=5.2.0 <5.3.0`). The minor follows the Python half, because major.minor is the contract between the halves (`Development.md`).
- **The agent's capture passes `direction`, `fit` and `zoom` to three-cad-viewer 5.2.2**, and a capture with only a `direction` is a capture, not a plain screenshot. With three-cad-viewer 5.2.2 a capture also aims at the model's centre, not at a camera target a kept camera carried over from the previous model, and `view: "current"` captures the user's view.
- **The action `agentMeasure`** measures from three-cad-viewer's mesh backend: `properties` of paths, the `distance` between two, the face and edge `counts` of objects. The answer is in the status under `last_action.values.agentMeasure`, beside `unknown_paths`.
- **`model_seq` in the status** counts the models the page has shown, so an agent can tell that a selection, a pick or a view it saved belongs to an earlier model, also after a re-run that keeps every name.
- Nothing else on the page changes: the capture options and `agentMeasure` are reached only by the agent's messages; `model_seq` is one more key in every status, which hosts pass on as they pass the others.

## JavaScript v1.2.0 (2026-11-20)

**three-cad-viewer 5.2**

- **Requires three-cad-viewer 5.2**: the peer range is `>=5.2.0 <5.3.0` (was `>=5.1.0 <5.2.0`).
- **Rotate around and zoom towards the cursor**: the settings `cursorPivot` and `zoomToCursor` reach the viewer when a model is shown, and can be changed on a live viewer.
- **Shape filter as a setting**: `shapeFilter` (`none`, `vertex`, `edge`, `face`, `solid`) can be set on a live viewer; its current value is reported as `shape_filter`.

**Copying a selection**

- **Clipboard text for the new selection format**: three-cad-viewer 5.2 groups the select tool's selection by object and kind. For one object and one kind the clipboard holds the indices as before, e.g. `6,16,7,17`. For several objects or kinds it holds one labelled line per object and kind, `# <object path> <kind>` followed by its indices, where it used to mix them into one list that selected the wrong shapes. An empty selection leaves the clipboard as it is.
- **For hosts**: the text arrives beside `selected` as `selectedText`; a host with its own notification handler calls `selectionText(selected)`. `selected.join(",")` no longer works with three-cad-viewer 5.2.

**Selection and last pick in the status**

- **`status()` reports the current selection and the last double-click pick** (`selected`, `lastPick`), each with a counter (`selection_seq`, `pick_seq`) that moves with every new one. A new model clears the last pick. This holds where the viewer runs the core's page: VS Code, the standalone viewer and build123d Studio; Jupyter's widget reports `lastPick` through its own trait.

**Changed settings reach an open viewer**

- **A `settings` message to the page**: a host sends the viewer settings its settings dialog changed, under their Python names (`{type: "settings", config: {pan_speed: 2, cursor_pivot: false}}`), and the page applies them to the open viewer at once. Before, a changed setting waited for the viewer to be reopened, because the viewer's reported state wins over the stored settings once a model is shown. Only the settings the viewer reports in its status are applied, since only their old values win; the others (`reset_camera`, `ticks`, `deviation`, the default colors, ...) apply with the next model, as before - `reset_camera` applied now would move the camera.
- **For hosts**: `settingsToConfig(settings)` does the translation, from `RENDERER_NAMES`, `LIVE_SETTINGS` and `VALUE_NAMES`, which are generated from the Python half (`make keys-js`). Send only the settings that changed; sending all of them would undo what the user changed at the viewer's toolbar.

**Restarting the viewer**

- **`dispose()` on the page**: a host can tear the viewer down and build a new one in the same container, e.g. for build123d Studio's "Restart viewer". It frees the WebGL context and removes the viewer's listeners. Dispose the old page before creating the new one.

**For future agent tools**

- **Marks, selection and capture**: the settings `agentHighlight`, `selection` and `clearSelection`, and a screenshot request with `view` (plus `ortho`, `clip`) that renders a preset view without moving the user's camera. Their outcome is reported in the status as `last_action` and `last_capture`; a capture's reply also carries the camera and whether parts are displaced. `applyConfig` takes `onResult` and `onError` for them, and a refused one no longer stops the rest of the settings.

**Packaging**

- **The npm package contains the LICENSE file** (Apache-2.0). The package is packed from `js/`, and the LICENSE at the repository's root never made it in.

## Python v1.2.0 (2026-11-20)

**Objects of other CAD kernels**

- **Show objects of other kernels**: `show`, `show_object`, `show_objects`, `show_all` and visual debugging take objects of kernels other than OCCT, alone or mixed with build123d, CadQuery and OCCT objects, when the kernel's plugin is installed. The first plugin is [ocp-viewer-smlibpy](https://github.com/bernhard-42/ocp-viewer-smlibpy) for SMLib.
- **Measure objects of other kernels**: the distance and properties tools answer from the kernel's own geometry, through a plugin of the measurement backend ([the backend protocol](https://bernhard-42.github.io/ocp_viewer_docs/plugins/backend/)). A distance between shapes of two kernels is one row saying so.
- **Requires ocp-tessellate 3.7** (`>=3.7.0,<3.8.0`, was `>=3.6.2,<3.7.0`), which brings the plugin system. Nothing changes for OCCT objects.

**New viewer settings**

- **`cursor_pivot` and `zoom_to_cursor`**: rotate around and zoom towards the point under the cursor, on by default. Arguments of `show`, `show_object`, `show_objects`, `set_defaults` and `set_viewer_config`; they carry over from show to show, and each viewer stores them in its settings.
- **`set_viewer_config(shape_filter=...)`**: which kind a pick and a select-tool click take, `"none"` (all), `"vertex"`, `"edge"`, `"face"` or `"solid"`, as the viewer's dropdown and the keys a/v/e/f/s set it. Only on a live viewer: every new model resets it to `"none"`.

**Changes**

- **Objects `show` cannot draw are named**: an object nothing can draw - e.g. an object of another kernel whose plugin is not installed - is left out, passed directly or inside a list, and the others are drawn; ocp-tessellate 3.7 names each such type once per show, e.g. `show: skipped smlibpy.shapes.Part (no kernel plugin installed?)`. Builtin types such as `None` stay silent, and `show_all` names none of the variables in a scope it leaves out.
- **A `show` with nothing it can draw says so**: when nothing is left to draw, `show` prints `show: No CAD objects to show`, as a `show()` without objects does, and sends nothing, so the viewer keeps what it shows.

**Fixes**

- **The center of a cylinder or cone face is the axis point at its middle**: the Properties tool and the Distance tool's center-to-center used the origin of the surface's own coordinate system, a point anywhere on the infinite axis - for a hole made with `Hole`, its top end. They now use the face's center of mass projected onto the axis: for a full face the axis point at mid-height, for a partial one (a fillet) the center of curvature at mid-height, whatever the placement. Spheres and tori keep their center, which their geometry fixes.
- **The center of a planar face is its center of mass** in the Properties tool, as in the Distance tool. It showed the origin of the face's plane, for a box's face one of its corners.
- **The vertex of a hyperbola is its vertex**: the Properties tool showed the hyperbola's center under "vertex". It now shows the point one major radius from the center along the major axis, on the branch the edge is on.
- **`progress=None` shows no progress**, as documented, in `show`, `show_object`, `show_objects` and `show_all`. The None was dropped with the keywords not given, so the default progress was printed; only `progress=""` was silent.
- **`modes=Render.FACES`** (one mode, not a list) applies to every object, as the docstring's advice for `render_edges` says. It failed with "object of type 'Render' has no len()".

**For future agent tools**

- **Private methods** `Viewer._agent_highlight`, `_agent_select`, `_agent_clear_selection` and `_agent_capture`, not meant for users: they send the agent's marks, selection and captures, so that the agent tools can follow as patch releases. `save_screenshot` is unchanged.

## Python v1.1.2 (2026-10-13)

- Requires `ocp-tessellate>=3.6.2,<3.7.0` (was `>=3.6.0`). 3.6.2 fixes `show(assembly, render_mates=True)` for CadQuery assemblies where nanocct is installed (`TypeError: locations of two bindings`): the mates' coordinate systems were built in nanocct under the assembly's OCP location. A floor rather than a hope, since pip's default `only-if-needed` upgrade strategy keeps an installed 3.6.0 when the core is upgraded
- `pbr_to_vis_material(pbr_properties, like=None)`: the material is built in the binding of `like`, an OCCT object of the binding it is meant for, e.g. `cq_obj.wrapped` for CadQuery on OCP where nanocct is installed. Without it, nanocct where installed, else OCP, as before; that gave CadQuery-on-OCP users a nanocct `XCAFDoc_VisMaterial`. Passed to ocp-tessellate 3.6.2's `make_vis_material(..., like=)`. `tests/test_materials.py` covers both bindings

## Python v1.1.1 (2026-10-13)

- `python_enumeration` defaults to `True` (was `False` in 1.1.0): repeated names are numbered from 0 like Python indices, `Solid(0)`, `Solid(1)`, `Solid(2)` instead of `Solid`, `Solid(2)`, `Solid(3)` (vscode-ocp-cad-viewer issue 242). The built-in default changes, and the four viewers store `True` from their next release. The names are the tree paths that animation tracks, saved states and selections address, so `python_enumeration=False` - as a stored setting, through `set_defaults` or as a show keyword - restores the former names. ocp-tessellate's own default stays `False`; the core passes the value explicitly. `tests/test_python_enumeration.py` covers it

## JavaScript v1.1.0 (2026-10-10)

- Requires three-cad-viewer 5.1: the peer range is `>=5.1.0 <5.2.0` (was `>=5.0.3 <5.1.0`). The minor also follows the Python half, because major.minor is the contract between the halves (`Development.md`)
- `copiedPoint`, three-cad-viewer 5.1's notification for the point Ctrl/Cmd-C copied, is an event key: it reaches the host with the change that carried it and is not kept in the status snapshot
- A page sized from the window leaves the container's own offset free above and below it: the standalone page keeps the browser's 8px body margin, and the canvas ended 8px under the window edge, cutting the status line at its bottom (hover readout, copied point). Hosts whose page has no body margin (VS Code) or that pass `getSize` (build123d Studio) are unchanged

## Python v1.1.0 (2026-10-10)

- Requires `ocp-tessellate>=3.6.0,<3.7.0` (was `>=3.5.0,<3.6.0`)
- ocp-viewer-core imports no OCCT binding any more: the OCCT parts of `measure.py` and `materials.py` moved to ocp-tessellate (`face_normal`, `closest_directions`, `angle_between`, `vis_material_values`, `make_vis_material`), which handles OCP and nanocct objects alike. Measurements and material conversions are unchanged on OCP (identical results), work with nanocct shapes, and on nanocct the emissive term of a material now survives the round trip (OCP 8 still does not bind it; its 2 emissive tests skip there instead of failing). Needs ocp-tessellate 3.6.0
- Breaking: `measure.get_center` returns the center as `(x, y, z)` instead of a vertex, and `calc_distance(..., center=True)` computes the distance of the two centers from their coordinates. A vertex built from a center of mass (a tuple) would be in the default binding, not in the shape's, and the distance of two nanocct centers failed with mixed bindings. `get_center` is used only by `calc_distance`
- `get_center` handles wires, shells, compsolids and compounds (it raised `UnboundLocalError` for them, so a center distance between two build123d parts failed), and `get_shape_type` / `get_geom_type` know wires and shells ("Wire", "Shell", geom type "Other") instead of reporting them as unknown. `get_properties` reports the length of a wire and the area of a shell, with their center of mass as reference point. Centers of mass come from ocp-tessellate's `center_of_mass`, which now measures compounds of faces or edges correctly
- The native-tessellator toggles are removed: `NATIVE_TESSELLATOR_AVAILABLE`, `enable_native_tessellator()`, `disable_native_tessellator()`, `is_native_tessellator_enabled()`, `init_native_tessellator()` and the `NATIVE_TESSELLATOR` environment variable. ocp-tessellate drops its native tessellator and `ocp_addons` (ocp-tessellate 3.6.0), so there is nothing left to toggle; `ocp_viewer_core.tessellator` re-exports `ImageFace` only. The `progress` default of `show`, `show_object`, `remove_object` and `show_objects` is `"-+c"`, since the `"*"` mark for natively tessellated objects is never emitted any more; a string that still contains `"*"` keeps working.
- `python_enumeration` (vscode-ocp-cad-viewer issue 242): a new keyword of `show`, `show_object`, `show_objects` and `set_defaults`, and a key of every viewer's stored settings, passed to ocp-tessellate 3.6.0's converter. `True` numbers repeated names from 0 like Python indices - `Solid(0)`, `Solid(1)`, `Solid(2)` instead of `Solid`, `Solid(2)`, `Solid(3)`; a name that occurs once keeps no suffix. The names are the tree paths that animation tracks, saved states and selections address, so the default is `False` (the former names): the built-in default, and the value every viewer stores. Precedence as for any key - stored setting, `set_defaults`, show keyword. `tests/test_python_enumeration.py` covers it
- `save_screenshot(..., timeout_s=2)`: how long polling waits for the file, in seconds, fractions allowed. The default keeps the former 2 seconds, and the warning names the actual wait. Added as the last parameter, so a call passing `progress_only` positionally is unchanged. `tests/test_save_screenshot.py` covers it
- Measured angles show their supplement as well, `"60.000 (120.000)"`: the measured angle and 180 minus it, as one string the panel prints as it is (vscode-ocp-cad-viewer issue 236). That is the distance tool's `angle` and the properties tool's `angle to XY` (faces) and `angle@0 to XY` / `angle@1 to XY` (edges); `measure.with_supplement` formats them. `calc_angle` still returns a number, and a cone's `half angle`, a parameter of the cone, stays a number. `tests/test_measure_angle.py` covers it
- `ColorMap.golden_ratio(..., hue_offset=0.0)` (and `GoldenRatioColormap`): shifts where the golden-ratio walk starts, and every later color with it, as a fraction of the colormap from 0 to 1 - the hue for `"hsv"`, the position along a matplotlib colormap. 0 gives the former colors; the offset is applied before `reverse` (vscode-ocp-cad-viewer issue 222). `tests/test_golden_ratio.py` covers it
- A matplotlib colormap name that matplotlib does not know (`ColorMap.golden_ratio("mpl:nonexistent")` or `ColorMap.seeded(colormap="mpl:nonexistent")`) reports "No colormap named '...' in matplotlib" instead of "... is not a linear segmented colormap": `matplotlib_mapper` checked its argument for None instead of the lookup's result

## Python v1.0.13 (2026-09-15)

- `push_object(obj, name, update=True)` for a name that was never pushed adds it instead of raising `ValueError` from `list.index`. Ported from vscode-ocp-cad-viewer PR #238 (Arbel Arad), which landed on that repository's `main` in the old `ocp_vscode/show.py` after the function had moved here, so the adoption dropped it. `tests/test_push_object.py` covers the registry.

## Python v1.0.12 (2026-09-15)

- `Animation` constructed with something that is not a viewer says so. A script that translates `from ocp_vscode.animation import Animation` into `from ocp_viewer_core.animation import Animation` gets the raw class, whose first parameter is the viewer a host's binding supplies; `Animation(assembly)` then failed inside the assembly with `get_last_paths is not an attribute of MAssembly(...)` (or `'AnimationGroup' object has no attribute 'get_last_paths'`), naming neither the cause nor the cure. The constructor now raises a `TypeError` that names the bound import - the viewer package's own `Animation`, or `from ocp_viewer_core.viewer import Animation` - and what it got instead. The host bindings are unchanged.

## Python v1.0.11 (2026-09-15)

- Imports under cadquery-ocp 8. `materials.py` imported `gp_Vec3f` at module level, and OCP 8.0.1 binds neither it nor `XCAFDoc_VisMaterialPBR.EmissiveFactor` - so every host that imports the core failed to import there, and Jupyter CadQuery's server extension with it. The import is guarded now and the emissive term of a material is skipped under OCP 8, in both directions; colour, metalness, roughness, IOR, opacity, alpha mode and double-sided cross as before. OCP 7.9 is unchanged.

## Python v1.0.10 (2026-09-13)

- `Animation.add_track` refuses what the viewer would drop silently: an action that is not one of `t`, `q`, `tx`, `ty`, `tz`, `rx`, `ry`, `rz`, non-numeric times, and values that are not numbers (scalar actions) or 3- resp. 4-vectors (`t`, `q`) - numpy rows and numpy numbers count. Only the path and the lengths were checked before; the action and value checks lived in cad-viewer-widget alone, on the far side of its transport and against the tree the browser reports after rendering - which under "Run All Cells" has not arrived when the animation cell runs, so every path was refused there while the same notebook run cell by cell passed. The checks are here now, once, for every host; cad-viewer-widget 4.1.2 checks nothing.

## Python v1.0.9 (2026-09-11)

- `show(orbit_control=True)` and `show(up="Y")` set the control and the up vector for that call alone, in every host. Neither is reported by three-cad-viewer, so a page host's status never carried them and the next show fell back to the workspace setting; Jupyter CadQuery's status echoes its own traits, `config_filter` kept the echo, and there both stuck to every following show. Both are `NOT_CONFIG` now - construction-time choices, not viewer state that survives a show.
- `reset_defaults(port=...)` and `reset_defaults(viewer=...)` reset the viewer they name. `Config.reset_defaults` sent through `set_viewer_config`, which opens a scope of its own from its `port`/`viewer` keywords - empty here - over the one the host wrapper had opened, and cleared it in its `finally`, so a named reset went to whichever viewer discovery found (with two viewers listening, the which-port prompt appeared in the middle of `reset_defaults`) and a named sidecar's reset landed on the default one. The validate-translate-send part is `_send_viewer_config` now, and sends from inside whatever scope is open; `set_viewer_config` opens its own around it. Scopes wrap, they never nest - `Comms.begin` overwrites.

## Python v1.0.8 (2026-09-10)

- `questionary` is the `cli` extra instead of a dependency of every host. Its one use is the prompt in `websocket.py`'s `choose_port`, reached only when several viewers are listening *and* the shell is not a Jupyter kernel - a host running in ipykernel takes the `input()` branch and can never get past it, and build123d Studio does not import `websocket` at all, so two of the four hosts were installing a package they cannot execute. The two whose client runs in a plain shell - ocp_viewer and ocp_vscode - ask for `ocp-viewer-core[cli]`; the import is guarded and names the extra, because the alternative is a bare ImportError at the one moment the user is being asked a question.

## JavaScript v1.0.4 (2026-09-10)

- A runtime `glass` or `tools` change re-derives the page's geometry. `applyConfig` turns `glass` into `viewer.glassMode(...)`, and three-cad-viewer re-lays out with the `cadWidth` it was given: leaving glass mode puts the tree beside the canvas without taking its width off the canvas, so the viewer grew by `treeWidth` and overflowed the pane until something else happened to resize it - measured in the widget host as 1056px of viewer inside an 810px panel, the canvas shifted right and clipped. The page now re-derives all three dimensions the way a window resize does, and `tools`, which reserves the tree the same way, takes the same path.

## Python v1.0.7 (2026-09-09)

- New `tessellator.py`: `ImageFace` and the three native-tessellator toggles, so a host reaches past the core into ocp_tessellate for neither. That import was the only reason a viewer named `ocp-tessellate` among its own dependencies - the pipeline that tessellates is here, and it carries the dependency for everyone. `ocp_tessellate` defines `enable_native_tessellator`, `disable_native_tessellator` and `is_native_tessellator_enabled` only when `ocp_addons` is installed, which is why each host wrapped the import in `try`/`except` and kept the names out of its `__all__`; they are unconditional here, `is_native_tessellator_enabled()` answers False when the accelerator is absent and `enable_native_tessellator()` says why it cannot. `init_native_tessellator()` applies `NATIVE_TESSELLATOR` from the environment and returns what it achieved rather than printing - stdout belongs to the host, as build123d Studio's sidecar learned. The module loads the tessellator and with it the kernel, so the package root does not import it.
- `websockets` and `questionary` are declared. `websocket.py` imports websockets at module level and questionary in the which-viewer prompt, and both were declared only by the hosts that happened to reach the module first: a plain `pip install jupyter-cadquery` installed neither and failed at import.

## Python v1.0.6 (2026-09-09)

- The built-in defaults (`DEFAULT_DEFAULTS`: `timeit`, `debug`, `show_locals`, `render_normals`, ...) are fallbacks under the workspace config, not an overlay on top of it. `Config.defaults` was seeded from that table at construction and `combined_config` applied it last, so a host's stored setting sharing a key with the table could never take effect - ocp-viewer's `--timeit` answered `timeit: True` from its workspace config and every client's `show()` saw `False`; the same for `--debug`. `collapse` had been carved out of the seed for the same reason (`NOT_RESTORED_ON_RESET`, gone now), one key of a general defect. `Config.defaults` now holds only what `set_defaults` was told; `reset_defaults()` empties it.

## JavaScript v1.0.3 (2026-09-03)

- `set_viewer_config` values survive a resize: the page's `ui` path applied a runtime config change to the viewer but never updated `_config`, so the next resize — a window resize, a splitter drag, build123d Studio's pane observer on every Run — re-derived the geometry from the value just replaced and snapped it back. Observed as `set_viewer_config(glass=False)` reverting to glass mode; the same held for `tools`, `treeWidth` and `theme`. The applied keys now merge into `_config`, so the viewer and its configuration agree.

## Python v1.0.5 (2026-09-02)

- Importing the package is kernel-free again: 1.0.4's package root imported `config` and `animation`, whose top-level `ocp_tessellate.utils` imports ran ocp_tessellate's package `__init__` and with it the OCP kernel — which put OCP into build123d Studio's sidecar, whose design keeps the kernel in the measurement process only. Each module now defers its single ocp_tessellate use (`Color` into `set_viewer_config`, `numpy_to_json` into `animate()`) to the call that needs it. The root keeps the full 1.0.4 surface — all seven submodules, attribute access included — and `import ocp_viewer_core` drops from ~0.6 s with the kernel to ~0.14 s without it.

## Python v1.0.4 (2026-08-31)

- `commands.py` is renamed to `viewer.py`: `from ocp_viewer_core.viewer import *` (or any named subset) is the portable spelling for multi-viewer scripts - it resolves the host from the environment and offers its complete flat surface, star-identical to `from <host> import *`.
- The package root imports the light submodules - `animation`, `colors`, `comms`, `config`, `keys`, `state`, `utils` - so `dir(ocp_viewer_core)` and tab completion show the package structure. `utils` defers its build123d import to the `create_shader_ball` call, so no CAD library is required to import the package.
- The camera warnings (`ignore_camera_warnings`, `camera_keep_warning` and their classes) moved from `show.py` to `utils.py`, matching where ocp_vscode kept them; `ocp_viewer_core.show` still re-exports them, so hosts are untouched.
- `selectors.py` imports its CAD library at the call through `_ensure_build123d`/`_ensure_cadquery` - a missing library is an honest ImportError at the selection instead of a silent no-op, and importing the module no longer pays for whichever CAD libraries happen to be installed.
- Every root submodule now has a complete `__all__`; `config`'s was empty, so `from ocp_viewer_core.config import *` yielded nothing where the nine enums were meant.

## Python v1.0.3 (2026-08-31)

- New `materials.py`: `vis_material_to_pbr` and `pbr_to_vis_material` translate between OCCT's `XCAFDoc_VisMaterial` and threejs-materials' `PbrProperties` - scalar PBR values, with color spaces converted at the boundary (base color sRGB, emissive linear); texture maps and the fields `XCAFDoc_VisMaterialPBR` cannot hold are dropped.
- `show` accepts a cadquery `Material` and renders its vis material when it holds visual properties. Today it never does - cadquery's constructor stores only the physical half and its STEP importer reads only `XCAFDoc_Material` - so it is reported and ignored until cadquery populates `wrapped_vis`, or the user does via `pbr_to_vis_material`.
- A material `show` cannot translate is reported and ignored instead of crashing: the unknown-material branch printed a misspelt message and then raised `UnboundLocalError` on the next line.

## v1.0.2 (2026-08-27, Python and JavaScript)

- Animation ported from ocp_vscode: `animation.py` speaks the core session (`send_data` for tracks, `send_command` for the clock, `save_screenshot` for frames), and `Viewer` carries an `animation()` factory each host binds as `Animation`. `save_as_gif` brings pillow in as a core dependency. Two latent bugs fixed on the way: the loops `ValueError` read an unassigned name, and `animate()`'s error named a method that does not exist.
- Versioning contract: the two halves agree on major.minor, patch is each half's own. Enforced at runtime - `Session.send_data` sends `_core_version` with every model, `page.js` strips it before `applyConfig` and warns once per page when major.minor differ. The bump tooling split into `.bumpversion-py.toml` / `.bumpversion-js.toml` with `make bump-py` / `bump-js` / `bump`.
- `utils.create_shader_ball` and the `select_*` helpers (`selectors.py`) move into the core from ocp_vscode.
- `commands.py`: opt-in `from ocp_viewer_core.commands import *` picks the host from the environment and says which one it chose - one import line for running the same script against several hosts. The default story is unchanged: import from your viewer's own package.
- `colors.__all__` carries the whole public colormap vocabulary, so a host's `from ocp_viewer_core.colors import *` re-export is complete (`ListedColorMap` and friends).
- `is_drawable`: a container is drawable when anything in it is - `show_all` no longer silently drops a dict or list holding shapes beside a stray int or string.

## v1.0.1 (2026-08-19, Python and JavaScript)

First release of both halves - PyPI and npm.

- The universal-import machinery from 1.0.0 is deleted: users import from their viewer's own package, and the four packages offer the same show family because they all bind it from the core.
- `show_clear` works in every host again: the page's `clear` branch is restored (`show_clear` and `show_all` on an empty namespace send `{"type": "clear"}`), a cleared model cannot be re-rendered, and the page guards `resize` and config frames against the emptied-viewer state `clear` makes reachable.
- `get_properties` dispatches on the TypeIs predicates instead of comparing a type string, ending 47 ty diagnostics.

## v1.0.0 (2026-08-19, Python; yanked)

First PyPI release, yanked the same day: it shipped the universal-import machinery that was deleted before 1.0.1.

## v0.1.0

Initial development version. Not released.
