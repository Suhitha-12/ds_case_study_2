package main

// main.go — Entry point
// Usage:
//   LAN mode (4 laptops):   node.exe <node_id>
//   Local mode (1 machine): node.exe -local <node_id>

import (
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"
)

func main() {
	localMode := flag.Bool("local", false, "Run all 4 nodes on one machine (unique ports per node)")
	flag.Parse()

	args := flag.Args()
	if len(args) < 1 {
		fmt.Println("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
		fmt.Println("  ⛓️  Decentralized P2P Blockchain — Node Launcher")
		fmt.Println("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
		fmt.Println()
		fmt.Println("  LAN mode  (one node per laptop):")
		fmt.Println("    blockchain_node.exe 1     ← Snigdha's laptop")
		fmt.Println("    blockchain_node.exe 2     ← Suhitha's laptop")
		fmt.Println("    blockchain_node.exe 3     ← Shivani's laptop")
		fmt.Println("    blockchain_node.exe 4     ← Druthi's laptop")
		fmt.Println()
		fmt.Println("  Local mode (all 4 on one machine, 4 terminals):")
		fmt.Println("    blockchain_node.exe -local 1")
		fmt.Println("    blockchain_node.exe -local 2")
		fmt.Println("    blockchain_node.exe -local 3")
		fmt.Println("    blockchain_node.exe -local 4")
		fmt.Println()
		os.Exit(1)
	}

	nodeID, err := strconv.Atoi(args[0])
	if err != nil || nodeID < 1 || nodeID > 4 {
		log.Fatal("node_id must be 1, 2, 3, or 4")
	}

	if *localMode {
		enableLocalMode(nodeID)
	}

	cfg := Nodes[nodeID]

	// ── Start node ────────────────────────────────────────────────────────────
	state := newNodeState(nodeID)

	// RPC server (inter-node communication)
	rpcMux := http.NewServeMux()
	state.RegisterRPCHandlers(rpcMux)
	rpcSrv := &http.Server{Addr: fmt.Sprintf("0.0.0.0:%d", cfg.RPCPort), Handler: rpcMux}
	go func() {
		if err := rpcSrv.ListenAndServe(); err != nil {
			log.Fatalf("RPC server error: %v", err)
		}
	}()

	// Dashboard server
	dashMux := http.NewServeMux()
	state.RegisterDashHandlers(dashMux)
	dashSrv := &http.Server{Addr: fmt.Sprintf("0.0.0.0:%d", cfg.HTTPPort), Handler: dashMux}
	go func() {
		if err := dashSrv.ListenAndServe(); err != nil {
			log.Fatalf("Dashboard server error: %v", err)
		}
	}()

	fmt.Printf("\n%s\n", "════════════════════════════════════════════════════════════")
	fmt.Printf("  🚀  Node %d (%s) started\n", nodeID, cfg.Name)
	fmt.Printf("  📡  RPC       → 0.0.0.0:%d\n", cfg.RPCPort)
	fmt.Printf("  🌐  Dashboard → http://0.0.0.0:%d\n", cfg.HTTPPort)
	fmt.Printf("%s\n\n", "════════════════════════════════════════════════════════════")

	// Wait for peers to start, then run Bully election
	time.Sleep(3 * time.Second)
	go state.StartElection()

	// Start gossip background loop
	go state.StartGossip()

	fmt.Printf("[INFO] Node %d (%s) fully operational.\n", nodeID, cfg.Name)
	fmt.Printf("[INFO] Dashboard → http://localhost:%d\n", cfg.HTTPPort)
	fmt.Println("[INFO] Press Ctrl+C to stop.")

	// Wait for interrupt
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, os.Interrupt, syscall.SIGTERM)
	<-quit
	fmt.Println("\n[INFO] Shutting down…")
}
