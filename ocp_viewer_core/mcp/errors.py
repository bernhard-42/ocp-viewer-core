"""The one error the agent's tools raise on purpose.

Its text is written for the agent: what went wrong and what to do next.
`server.py` hands it to the SDK as a `ToolError`, the only kind whose text
reaches the client; anything else arrives as "Error executing tool <name>".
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

__all__ = ["AgentError"]


class AgentError(Exception):
    """A tool call that cannot be done, with a message for the agent."""
