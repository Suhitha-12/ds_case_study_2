"""
config.py — Node configuration
Edit the IP addresses to match your actual LAN addresses before running.
Each laptop runs the same code; only NODE_ID differs per machine.
"""

# ── Node registry ─────────────────────────────────────────────────────────────
# node_id → (name, ip, grpc_port, http_port)
#
# ❗ BEFORE RUNNING ON 4 LAPTOPS:
#    Run  `ipconfig`  on each laptop and paste the IPv4 address below.
#    All laptops must be on the SAME WiFi network.
#    The same config.py (with all 4 IPs) must be on ALL 4 laptops.
#
NODES = {
    1: {"name": "Snigdha", "ip": "192.168.233.196", "grpc_port": 50051, "http_port": 8080},
    2: {"name": "Suhitha",  "ip": "192.168.233.195", "grpc_port": 50051, "http_port": 8080},
    3: {"name": "Shivani",  "ip": "192.168.233.194", "grpc_port": 50051, "http_port": 8080},
    4: {"name": "Druthi",   "ip": "192.168.233.193", "grpc_port": 50051, "http_port": 8080},
}

# ── Timing ────────────────────────────────────────────────────────────────────
GOSSIP_INTERVAL      = 5    # seconds between gossip rounds
ELECTION_TIMEOUT     = 3    # seconds to wait for Election reply
HEARTBEAT_INTERVAL   = 4    # leader heartbeat / gossip probing

# ── Blockchain ────────────────────────────────────────────────────────────────
LEDGER_FILE          = "blockchain.json"
INITIAL_BALANCE      = 1000.0   # each node starts with $1000

# ── Raft-style quorum ─────────────────────────────────────────────────────────
QUORUM               = 3        # out of 4 nodes (majority)
