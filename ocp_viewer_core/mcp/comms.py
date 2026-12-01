"""The agent's transport: the core's websocket client, minus prompt and memory.

`WebSocketComms` is built for a user's script: it finds the viewer once and
keeps the port for the life of the process, asks the user when several
viewers are open, and answers a viewer that is not there with a stand-in
config and one warning. An MCP server lives longer than a script and has no
user at its terminal - its stdin is the protocol - so three things differ, and
they are the whole of this subclass:

- the viewer is found again for every tool call (`connect`), so a server
  started before the viewer, or a viewer restarted on another port, is found;
- several open viewers are an error naming their ports instead of a prompt,
  so the agent asks the user or passes `port`;
- a viewer that does not answer is an error before anything is sent, instead
  of a stand-in answer from `_send`.

Sending is `WebSocketComms._send`, unchanged.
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

from ..state import get_ports
from ..websocket import DEFAULT_HOST, DEFAULT_PORT, WebSocketComms, port_check
from .errors import AgentError

__all__ = ["AgentComms"]


class AgentComms(WebSocketComms):
    """A viewer at the other end of a websocket, found anew for every call.

    `port` pins one viewer for the life of the server, like `--port`;
    otherwise each `connect` runs the core's discovery: `OCP_PORT`, the
    registry `~/.ocpvscode`, then 3939.
    """

    def __init__(self, host: str = DEFAULT_HOST, port: int | None = None):
        super().__init__(host=host, port=None)
        self.pinned = port

    def choose_port(self, ports):
        """Several viewers are open: say which, rather than ask on stdin."""
        listed = ", ".join(str(int(p)) for p in ports)
        raise AgentError(
            f"Several viewers are open, on ports {listed}. Ask the user which one "
            "is meant and pass its port."
        )

    def connect(self, port: int | None = None) -> int:
        """Address the viewer for one tool call and return its port.

        `port` wins over the pinned port, which wins over discovery.
        """
        if port is None:
            port = self.pinned
        if port is None:
            self.find_and_set_port()
            port = self._port
        if port is None:
            raise AgentError(
                f"No viewer found: none in the registry answers, and nothing "
                f"listens on {DEFAULT_PORT}. Ask the user to open a viewer."
            )
        port = int(port)
        if not port_check(port, self.host):
            raise AgentError(
                f"No viewer answers on port {port}. Ask the user to open the "
                "viewer, or call list_viewers."
            )
        self.set_port(port, self.host)
        return port

    def viewers(self) -> list[dict]:
        """The viewers in the registry, and whether each answers."""
        ports = sorted({int(p) for p in get_ports()} | {DEFAULT_PORT})
        found = [{"port": p, "live": port_check(p, self.host)} for p in ports]
        # 3939 is listed only when something answers there: it is the
        # standalone viewer's default, not a registry entry.
        return [v for v in found if v["port"] != DEFAULT_PORT or v["live"]]
