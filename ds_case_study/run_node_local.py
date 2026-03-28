"""
run_node_local.py
─────────────────
Like run_node.py but uses localhost with offset ports for single-machine testing.
Node N uses:
  gRPC port: 50050 + N   (1→50051, 2→50052, 3→50053, 4→50054)
  HTTP port: 8080 + N    (1→8081,  2→8082,  3→8083,  4→8084)

IMPORTANT: Config is patched BEFORE any other local imports.
"""

import sys

if len(sys.argv) < 2:
    print("Usage: python run_node_local.py <node_id>")
    sys.exit(1)

node_id = int(sys.argv[1])
if node_id not in (1, 2, 3, 4):
    print("node_id must be 1, 2, 3, or 4")
    sys.exit(1)

# ── Patch config FIRST, before any local module is imported ──────────────────
LOCAL_NODES = {
    1: {"name": "Snigdha", "ip": "127.0.0.1", "grpc_port": 50051, "http_port": 8081},
    2: {"name": "Suhitha",  "ip": "127.0.0.1", "grpc_port": 50052, "http_port": 8082},
    3: {"name": "Shivani",  "ip": "127.0.0.1", "grpc_port": 50053, "http_port": 8083},
    4: {"name": "Druthi",   "ip": "127.0.0.1", "grpc_port": 50054, "http_port": 8084},
}

import config
config.NODES        = LOCAL_NODES
config.LEDGER_FILE  = f"blockchain_node{node_id}.json"

# ── Now import local modules (they will see the patched config) ──────────────
from node import run_node
from dashboard import run_dashboard

cfg    = LOCAL_NODES[node_id]
state, server = run_node(node_id)
run_dashboard(state, port=cfg["http_port"])

print(f"\n[INFO] Node {node_id} ({cfg['name']}) running.")
print(f"[INFO] Dashboard → http://localhost:{cfg['http_port']}")
print(f"[INFO] gRPC      → 0.0.0.0:{cfg['grpc_port']}")
print("[INFO] Press Ctrl+C to stop.\n")

try:
    server.wait_for_termination()
except KeyboardInterrupt:
    server.stop(3)
