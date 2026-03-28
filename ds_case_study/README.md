# Decentralized P2P Money Transfer System
### Distributed Consensus (Bully + Raft) + Blockchain Ledger

---

## 🏗 Architecture Overview

```
┌──────────────────────────────────────────────────────────┐
│  Node 1 – Snigdha       Node 2 – Suhitha                │
│  gRPC :50051            gRPC :50051                      │
│  HTTP :8080             HTTP :8080                       │
│                                                          │
│  Node 3 – Shivani       Node 4 – Druthi (Initial Leader)│
│  gRPC :50051            gRPC :50051                      │
│  HTTP :8080             HTTP :8080                       │
└──────────────────────────────────────────────────────────┘
        All nodes communicate via gRPC over LAN
```

## 📁 Project Files

| File | Purpose |
|------|---------|
| `blockchain.proto` | gRPC service + message definitions |
| `blockchain_pb2.py` | Auto-generated proto stubs |
| `blockchain_pb2_grpc.py` | Auto-generated gRPC stubs |
| `config.py` | **Node IPs, ports, timing** (edit before running!) |
| `blockchain_core.py` | SHA-256 chain, immutable ledger, balance scanning |
| `node.py` | Bully election + Raft replication + Gossip health check |
| `dashboard.py` | Flask web dashboard (port 8080) |
| `run_node.py` | **Production** entry point (LAN mode) |
| `run_node_local.py` | **Local testing** entry point (single machine) |

---

## 🌐 STEP 1 — Find Your IP Addresses

On **each laptop**, open a terminal and run:
```
ipconfig
```
Note the **IPv4 Address** (e.g. `192.168.1.10`).

---

## ⚙️ STEP 2 — Edit `config.py`

Open `config.py` and fill in the real IP addresses:

```python
NODES = {
    1: {"name": "Snigdha", "ip": "192.168.1.10", "grpc_port": 50051, "http_port": 8080},
    2: {"name": "Suhitha",  "ip": "192.168.1.11", "grpc_port": 50051, "http_port": 8080},
    3: {"name": "Shivani",  "ip": "192.168.1.12", "grpc_port": 50051, "http_port": 8080},
    4: {"name": "Druthi",   "ip": "192.168.1.13", "grpc_port": 50051, "http_port": 8080},
}
```

Copy the **exact same `config.py`** to every laptop.

---

## 🔧 STEP 3 — Install Dependencies (each laptop)

```bash
pip install grpcio grpcio-tools flask protobuf
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. blockchain.proto
```

---

## 🚀 STEP 4 — Run on Each Laptop

| Laptop   | Command                     |
|----------|-----------------------------|
| Snigdha  | `python run_node.py 1`      |
| Suhitha  | `python run_node.py 2`      |
| Shivani  | `python run_node.py 3`      |
| Druthi   | `python run_node.py 4`      |

Start all nodes **within 5 seconds** of each other for best results.

---

## 🖥 STEP 5 — Open Web Dashboard

On any laptop's browser:
```
http://<your-laptop-ip>:8080
```

The dashboard shows:
- 👑 **Who is the current leader** (Bully result)
- 🌐 **Peer health** (live/down via Gossip)
- 📜 **Full blockchain ledger** (auto-refreshes every 5s)
- 💸 **Send Transaction** form

---

## 💸 How to Send a Transaction

**Via Web Dashboard (easiest):**
1. Open `http://localhost:8080` on any node
2. Select Sender → Receiver → Amount
3. Click **Submit Transaction**
4. Watch the block appear on ALL 4 dashboards within seconds!

**Via curl (terminal):**
```bash
curl -X POST http://localhost:8080/tx \
  -H "Content-Type: application/json" \
  -d '{"sender":"Snigdha","receiver":"Druthi","amount":100}'
```

---

## 🧪 LOCAL TESTING (single machine — 4 terminals)

Open **4 separate terminals** in `d:\ds_case_study\` and run:

```
Terminal 1: python run_node_local.py 1    → http://localhost:8081
Terminal 2: python run_node_local.py 2    → http://localhost:8082
Terminal 3: python run_node_local.py 3    → http://localhost:8083
Terminal 4: python run_node_local.py 4    → http://localhost:8084
```

---

## 🔒 Blockchain Security Features

| Feature | Implementation |
|---------|---------------|
| **Immutability** | `blockchain.json` is append-only via atomic `os.replace()` |
| **Tamper Detection** | Hash-chain validated on every startup & before append |
| **Double-Spend Prevention** | Full chain scan for balance before each transaction |
| **Cryptographic Linking** | SHA-256(prev_hash + tx data + timestamp + nonce) |
| **Distributed Consensus** | Transaction only commits when ≥3/4 nodes ACK |

---

## 🗳 Consensus Algorithms

### Bully Election
1. Any node can start an election by sending `Election` RPCs to all **higher-ID** nodes
2. If a higher node responds → it takes over and starts its own election
3. If no higher node responds → current node **declares itself leader**
4. Leader broadcasts `Coordinator` to all peers
5. Node 4 (Druthi) wins initially since it has the highest ID

### Raft-Style Replication
1. Only the **leader** accepts transaction proposals
2. Leader creates pending block, broadcasts `AppendBlock` to all peers
3. Peers validate hash & store in memory as **PENDING**
4. Once **≥3 ACKs** received → leader commits locally & broadcasts `CommitBlock`
5. All peers move block from PENDING → **COMMITTED** on disk

### Gossip Protocol
- Every **5 seconds** each node pings a **random peer**
- If a peer doesn't respond → marked DOWN
- If the **leader** goes DOWN → automatic re-election triggered

---

## 🌐 REST API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Web dashboard |
| `GET` | `/chain` | Full blockchain JSON |
| `GET` | `/balance/<name>` | Get balance for node name |
| `POST` | `/tx` | Submit transaction |
| `GET` | `/nodes` | Peer status JSON |

---

## 🔥 Fault Tolerance

- **1 node down**: System continues, majority (3/4) still achieves quorum ✅
- **2+ nodes down**: No quorum possible, transactions blocked until nodes recover ⚠️
- **Leader crash**: Gossip detects it, new election starts automatically ✅
- **Chain sync**: When a node rejoins, longest-valid-chain rule syncs it ✅

---

## 💡 Initial Balances

Each node starts with **$1,000**. Balances are computed by scanning the entire chain:
```
Balance = $1000 + (all incoming) - (all outgoing)
```
