"""The agent's viewer tools, served over MCP.

An add-on: nothing else in the core imports this package. An agent CLI starts
it as a process of its own (`python -m ocp_viewer_core.mcp`), and its tools
reach the viewer the way a user's script does - the same `Viewer`, built on a
`WebSocketComms` of this package's own (`comms.py`), calling the viewer's
`status()`, `set_viewer_config()` and private `_agent_*` methods.

- `tools.py`: the tools as plain Python on a `Viewer`, testable without the SDK.
- `comms.py`: the transport, which finds the viewer anew for every call and
  never prompts.
- `guide.py`: the `guide` tool's rules and patterns.
- `errors.py`: `AgentError`, the error whose text is meant for the agent.
- `server.py`: registers the tools with the MCP SDK and runs it; `serve` is
  the entry a viewer with tools of its own (build123d Studio) plugs into.
- `__main__.py`: `python -m ocp_viewer_core.mcp`, for VS Code and the
  standalone viewer.

Only `server.py` imports the SDK (`__main__.py` through it), which comes from
the `mcp` extra: `pip install 'ocp-viewer-core[mcp]'`. This file imports
nothing, so the tools and the transport are importable without it.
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
