"""
local_test.py
─────────────
Launches 4 nodes on localhost with different ports (for single-machine testing).
Nodes listen on:
  Node 1 (Snigdha) → grpc :50051  http :8081
  Node 2 (Suhitha) → grpc :50052  http :8082
  Node 3 (Shivani) → grpc :50053  http :8083
  Node 4 (Druthi)  → grpc :50054  http :8084

Run: python local_test.py
Then open http://localhost:8081 … :8084 in your browser.
"""

import subprocess
import sys
import os
import time

def main():
    scripts = []
    for nid in range(1, 5):
        env = os.environ.copy()
        env["BLOCKCHAIN_LOCAL_TEST"] = "1"
        env["BLOCKCHAIN_NODE_ID"]    = str(nid)
        p = subprocess.Popen(
            [sys.executable, "run_node_local.py", str(nid)],
            env=env,
        )
        scripts.append(p)
        print(f"[LOCAL] Node {nid} started (PID {p.pid})")
        time.sleep(1)

    print("\n[LOCAL] All 4 nodes running.")
    print("  Node 1 (Snigdha): http://localhost:8081")
    print("  Node 2 (Suhitha): http://localhost:8082")
    print("  Node 3 (Shivani): http://localhost:8083")
    print("  Node 4 (Druthi):  http://localhost:8084")
    print("\nPress Ctrl+C to stop all.\n")

    try:
        for p in scripts:
            p.wait()
    except KeyboardInterrupt:
        for p in scripts:
            p.terminate()
        print("\nAll nodes stopped.")

if __name__ == "__main__":
    main()
