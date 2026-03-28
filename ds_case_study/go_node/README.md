# Decentralized P2P Blockchain (Go Version)
### Bully + Raft + SHA-256 — Single Binary, Zero Setup

---

## ✅ Tested & Working

| Feature | Status |
|---------|--------|
| Bully leader election | ✅ |
| Raft quorum replication (3/4) | ✅ |
| SHA-256 hash-chained ledger | ✅ |
| COMMITTED transactions | ✅ |
| FAILED / insufficient funds recorded | ✅ |
| Gossip health check + re-election | ✅ |
| Chain sync on rejoin | ✅ |
| Web dashboard (dark UI) | ✅ |

---

## 🚀 Quick Start

### Option A — 4 Terminals on 1 Machine (testing)
```cmd
node.exe -local 1    →  http://localhost:8081
node.exe -local 2    →  http://localhost:8082
node.exe -local 3    →  http://localhost:8083
node.exe -local 4    →  http://localhost:8084
```

### Option B — 4 Real Laptops (LAN)
1. Edit `config.go` — put each laptop's real IP
2. Run `build.bat` once (on any laptop with Go)
3. Copy `node.exe` to all 4 laptops (no Go needed on others!)
4. Run:
```cmd
node.exe 1   ← Snigdha
node.exe 2   ← Suhitha
node.exe 3   ← Shivani
node.exe 4   ← Druthi
```

---

## 📁 Files

| File | Purpose |
|------|---------|
| `config.go` | **Edit IPs here** for LAN deployment |
| `blockchain.go` | SHA-256 immutable ledger |
| `node.go` | Bully + Raft + Gossip + RPC server |
| `dashboard.go` | Web dashboard + REST API |
| `main.go` | Entry point |
| `build.bat` | One-click build script |
| `node.exe` | **Pre-built binary** — just copy & run |

---

## 🌐 API Endpoints (port 8080 or 808X in local mode)

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/` | Web dashboard |
| GET | `/chain` | Full blockchain JSON |
| GET | `/balance?name=Snigdha` | Balance query |
| GET | `/nodes` | Peer status |
| POST | `/tx` | Submit transaction |

### Submit transaction via curl:
```bash
curl -X POST http://localhost:8081/tx \
  -H "Content-Type: application/json" \
  -d '{"sender":"Snigdha","receiver":"Druthi","amount":100}'
```

---

## 🔒 Blockchain Rules

- Every block is **SHA-256 hash-chained** — tampering is detected on startup
- **FAILED** blocks (insufficient funds) are recorded immutably with the reason
- Only **COMMITTED** blocks affect balances  
- A transaction needs **≥3/4 nodes to ACK** before it commits (Raft quorum)

---

## 🔁 vs Python Version

| | Python | **Go** |
|-|--------|--------|
| Setup | pip install + protoc | **Copy node.exe — done!** |
| Speed | Moderate | 🚀 Very fast |
| Memory | ~80 MB | ~8 MB |
| Binary | No (needs Python) | **Yes — single .exe** |
| LAN deploy | Copy 8 files | **Copy 1 file** |
