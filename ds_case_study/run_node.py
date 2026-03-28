"""
run_node.py — Entry point
Usage:
    python run_node.py <node_id>
    e.g.: python run_node.py 1
"""

import sys
import time

def main():
    if len(sys.argv) < 2:
        print("Usage: python run_node.py <node_id>")
        print("  node_id must be 1, 2, 3, or 4")
        sys.exit(1)

    node_id = int(sys.argv[1])
    if node_id not in (1, 2, 3, 4):
        print("node_id must be 1, 2, 3, or 4")
        sys.exit(1)

    from config import NODES
    from node import run_node
    from dashboard import run_dashboard

    state, server = run_node(node_id)
    run_dashboard(state, port=NODES[node_id]["http_port"])

    print(f"\n[INFO] Node {node_id} ({NODES[node_id]['name']}) is fully running.")
    print(f"[INFO] Dashboard → http://0.0.0.0:{NODES[node_id]['http_port']}")
    print(f"[INFO] gRPC      → 0.0.0.0:{NODES[node_id]['grpc_port']}")
    print("[INFO] Press Ctrl+C to stop.\n")

    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        print("\n[INFO] Shutting down…")
        server.stop(grace=3)


if __name__ == "__main__":
    main()
