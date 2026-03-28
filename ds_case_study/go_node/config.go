package main

import "fmt"


// NodeConfig holds the address info for one node.
type NodeConfig struct {
	Name     string
	IP       string
	RPCPort  int
	HTTPPort int
}

// Nodes is the cluster registry — same on ALL laptops.
var Nodes = map[int]NodeConfig{
	1: {Name: "Snigdha", IP: "10.77.135.115", RPCPort: 50051, HTTPPort: 8080},
	2: {Name: "Suhitha", IP: "10.77.135.151", RPCPort: 50051, HTTPPort: 8080}, // Placeholder
	3: {Name: "Shivani", IP: "10.77.135.137", RPCPort: 50051, HTTPPort: 8080},
	4: {Name: "Druthi",  IP: "10.77.135.188", RPCPort: 50051, HTTPPort: 8080}, // Placeholder
}

// ── Tuning knobs ─────────────────────────────────────────────────────────────

const (
	GossipIntervalSec  = 5     // seconds between gossip rounds
	ElectionTimeoutSec = 3     // seconds to wait for election reply
	Quorum             = 3     // minimum ACKs to commit (out of 4) 
	InitialBalance     = 1000.0 // starting balance for each node
)


// LedgerFile is set at startup (local mode uses per-node filename).
var LedgerFile = "blockchain.json"

// ── Local test mode ───────────────────────────────────────────────────────────
// When running all 4 nodes on one machine, each node gets a unique port.
// Enabled via  -local  flag.

func enableLocalMode(nodeID int) {
	Nodes = map[int]NodeConfig{
		1: {Name: "Snigdha", IP: "127.0.0.1", RPCPort: 50051, HTTPPort: 8081},
		2: {Name: "Suhitha", IP: "127.0.0.1", RPCPort: 50052, HTTPPort: 8082},
		3: {Name: "Shivani", IP: "127.0.0.1", RPCPort: 50053, HTTPPort: 8083},
		4: {Name: "Druthi",  IP: "127.0.0.1", RPCPort: 50054, HTTPPort: 8084},
	}
	LedgerFile = fmt.Sprintf("blockchain_node%d.json", nodeID)
}
