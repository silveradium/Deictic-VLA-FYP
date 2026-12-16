"""Live demo, workstation: serve the trained StreamVLN adapter to the venue laptop over Tailscale.

  python scripts/streamvln_server.py <policy_server_fp16.py> [its arguments]      (`make demo-gpu POLICY=streamvln`)

Runs the training branch's policy server (feat/streamvln-real-train, training/streamvln/policy_server_fp16.py)
unchanged, except that it listens on STREAMVLN_HOST (default 0.0.0.0, like the NaVILA server in the live demo)
instead of 127.0.0.1 only. There is no authentication: keep the port closed except on tailscale0
(docs/runbooks/live-demo.md). navila_node with policy:=streamvln is its robot-side client.
"""

import http.server
import os
import runpy
import sys
from pathlib import Path

if len(sys.argv) < 2 or not Path(sys.argv[1]).is_file():
    sys.exit(__doc__)

HOST = os.environ.get("STREAMVLN_HOST", "0.0.0.0")


class Server(http.server.HTTPServer):
    def __init__(self, address, handler, *args, **kwargs):
        print(f"[streamvln_server] listening on {HOST}:{address[1]}", flush=True)
        super().__init__((HOST, address[1]), handler, *args, **kwargs)


http.server.HTTPServer = Server  # the server imports it by name when it is loaded below
server = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(server.parent))  # its own imports (eval_openloop, ...), as `python <server>` would
sys.argv = [str(server)] + sys.argv[2:]
runpy.run_path(str(server), run_name="__main__")
