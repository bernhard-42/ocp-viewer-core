"""`python -m ocp_viewer_core.mcp`: the agent's MCP server for VS Code and the standalone viewer.

Started by the agent CLI, e.g.

    claude mcp add ocp-viewer -- <python> -m ocp_viewer_core.mcp

with the Python that has `ocp-viewer-core[mcp]` installed. It builds the
`Viewer` both viewers build - `Session`, `Config` with their `EXCLUDE_KEYS`,
`Viewer[None]` (ocp_vscode/config.py, ocp_viewer/config.py) - on an
`AgentComms`, and serves it over stdio.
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

import argparse

from ..comms import Session
from ..config import Config
from ..show import Viewer
from .comms import AgentComms
from .server import serve

# The keys both viewers leave to their own layout (ocp_vscode/config.py and
# ocp_viewer/config.py spell the same five).
EXCLUDE_KEYS = ("cad_width", "height", "viewer", "anchor", "pinning")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m ocp_viewer_core.mcp",
        description="MCP server with tools for the open OCP viewer (VS Code or standalone).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Always talk to the viewer on this port. Default: find it for every "
        "call (OCP_PORT, the viewer registry, then 3939).",
    )
    args = parser.parse_args(argv)

    viewer = Viewer[None](Config(Session(AgentComms(port=args.port)), EXCLUDE_KEYS))
    serve(viewer)


if __name__ == "__main__":
    main()
