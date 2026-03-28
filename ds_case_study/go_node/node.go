package main

// node.go — Distributed node: Bully election + Raft replication + Gossip
// Inter-node communication uses HTTP/JSON (functionally identical to gRPC
// for this use-case, with zero code-generation overhead).

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"math/rand"
	"net/http"
	"sync"
	"time"
)

// ── RPC message types ─────────────────────────────────────────────────────────

type ElectionMsg struct{ CandidateID int }
type ElectionReply struct{ Success bool; NodeID int }

type CoordinatorMsg struct{ LeaderID int; LeaderIP string }
type CoordinatorReply struct{ Success bool }

type AppendBlockReq struct{ Block Block; LeaderID int }
type AppendBlockReply struct{ Success bool; NodeID int }

type CommitReq struct{ BlockIndex int64; BlockHash string }
type CommitReply struct{ Success bool; Message string }

type TransactionReq struct {
	Sender     string
	Receiver   string
	Amount     float64
	FromNodeID int
}
type TransactionReply struct {
	Success bool
	Message string
	Block   Block
}

type GossipMsg struct {
	NodeID   int
	Status   string
	ChainLen int
	LeaderID int
}

type GetChainReply struct{ Blocks []Block }
type GetBalanceReply struct{ Balance float64; NodeName string }

// ── Node state ────────────────────────────────────────────────────────────────

type NodeState struct {
	mu       sync.RWMutex
	nodeID   int
	name     string
	leaderID int
	isLeader bool
	chain    []Block
	peers    map[int]string   // nodeID → "ALIVE"|"DOWN"|"UNKNOWN"
	pending  map[string]Block // hash → block
}

func newNodeState(nodeID int) *NodeState {
	chain, err := loadOrInitChain()
	if err != nil {
		panic(err)
	}
	peers := make(map[int]string)
	for id := range Nodes {
		if id != nodeID {
			peers[id] = "UNKNOWN"
		}
	}
	return &NodeState{
		nodeID:   nodeID,
		name:     Nodes[nodeID].Name,
		leaderID: -1,
		chain:    chain,
		peers:    peers,
		pending:  make(map[string]Block),
	}
}

func (s *NodeState) peerIDs() []int {
	var ids []int
	for id := range Nodes {
		if id != s.nodeID {
			ids = append(ids, id)
		}
	}
	return ids
}

func (s *NodeState) higherPeerIDs() []int {
	var ids []int
	for id := range Nodes {
		if id > s.nodeID {
			ids = append(ids, id)
		}
	}
	return ids
}

func peerAddr(nodeID int) string {
	n := Nodes[nodeID]
	return fmt.Sprintf("http://%s:%d", n.IP, n.RPCPort)
}

// ── HTTP JSON RPC client ──────────────────────────────────────────────────────

func rpcCall(addr, path string, req, reply interface{}, timeoutSec int) error {
	body, _ := json.Marshal(req)
	client := &http.Client{Timeout: time.Duration(timeoutSec) * time.Second}
	resp, err := client.Post(addr+path, "application/json", bytes.NewReader(body))
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	data, _ := io.ReadAll(resp.Body)
	return json.Unmarshal(data, reply)
}

// ── Bully Election ────────────────────────────────────────────────────────────

func (s *NodeState) StartElection() {
	fmt.Printf("[BULLY] Node %d starting election…\n", s.nodeID)
	gotResponse := false

	for _, hid := range s.higherPeerIDs() {
		var reply ElectionReply
		err := rpcCall(peerAddr(hid), "/rpc/election",
			ElectionMsg{CandidateID: s.nodeID}, &reply, ElectionTimeoutSec)
		if err == nil && reply.Success {
			gotResponse = true
			fmt.Printf("[BULLY] Node %d responded — backing off.\n", hid)
			break
		}
	}

	if !gotResponse {
		s.declareLeader()
	}
}

func (s *NodeState) declareLeader() {
	s.mu.Lock()
	s.leaderID = s.nodeID
	s.isLeader = true
	s.mu.Unlock()
	fmt.Printf("[BULLY] 👑  Node %d (%s) is now LEADER\n", s.nodeID, s.name)

	for _, pid := range s.peerIDs() {
		var reply CoordinatorReply
		rpcCall(peerAddr(pid), "/rpc/coordinator",
			CoordinatorMsg{LeaderID: s.nodeID, LeaderIP: Nodes[s.nodeID].IP},
			&reply, 3)
	}
}

// ── Raft-style replication ────────────────────────────────────────────────────

func (s *NodeState) broadcastAppend(block Block) int {
	acks := 1 // leader counts itself
	var mu sync.Mutex
	var wg sync.WaitGroup

	for _, pid := range s.peerIDs() {
		wg.Add(1)
		go func(pid int) {
			defer wg.Done()
			var reply AppendBlockReply
			err := rpcCall(peerAddr(pid), "/rpc/append_block",
				AppendBlockReq{Block: block, LeaderID: s.nodeID}, &reply, 4)
			if err == nil && reply.Success {
				mu.Lock()
				acks++
				mu.Unlock()
			}
		}(pid)
	}
	wg.Wait()
	return acks
}

func (s *NodeState) broadcastCommit(blockIndex int64, blockHash string) {
	for _, pid := range s.peerIDs() {
		go func(pid int) {
			var reply CommitReply
			rpcCall(peerAddr(pid), "/rpc/commit_block",
				CommitReq{BlockIndex: blockIndex, BlockHash: blockHash}, &reply, 4)
		}(pid)
	}
}

// ── Gossip ────────────────────────────────────────────────────────────────────

func (s *NodeState) StartGossip() {
	for {
		time.Sleep(GossipIntervalSec * time.Second)
		peers := s.peerIDs()
		if len(peers) == 0 {
			continue
		}
		target := peers[rand.Intn(len(peers))]

		s.mu.RLock()
		leaderID := s.leaderID
		s.mu.RUnlock()

		targetsToPing := []int{target}
		if leaderID > 0 && leaderID != s.nodeID && target != leaderID {
			targetsToPing = append(targetsToPing, leaderID)
		}

		for _, pid := range targetsToPing {
			s.mu.RLock()
			myMsg := GossipMsg{
				NodeID:   s.nodeID,
				Status:   "ALIVE",
				ChainLen: len(s.chain),
				LeaderID: s.leaderID,
			}
			s.mu.RUnlock()

			var reply GossipMsg
			err := rpcCall(peerAddr(pid), "/rpc/gossip", myMsg, &reply, 3)
			if err == nil {
				s.mu.Lock()
				prev := s.peers[pid]
				s.peers[pid] = reply.Status
				chainLen := len(s.chain)
				s.mu.Unlock()

				if prev != "ALIVE" && reply.Status == "ALIVE" {
					fmt.Printf("[GOSSIP] 🟢 Node %d (%s) is CONNECTED!\n", pid, Nodes[pid].Name)
				}

				if reply.ChainLen > chainLen {
					go s.syncChainFrom(pid)
				}
			} else {
				s.mu.Lock()
				prev := s.peers[pid]
				if prev == "ALIVE" {
					fmt.Printf("[GOSSIP] ⚠️  Node %d appears DOWN\n", pid)
				}
				s.peers[pid] = "DOWN"
				currLeaderID := s.leaderID
				s.mu.Unlock()
				if pid == currLeaderID {
					fmt.Printf("[GOSSIP] Leader %d DOWN — starting election\n", pid)
					go s.StartElection()
				}
			}
		}
	}
}

func (s *NodeState) syncChainFrom(peerID int) {
	var reply GetChainReply
	err := rpcCall(peerAddr(peerID), "/rpc/get_chain",
		map[string]int{"node_id": s.nodeID}, &reply, 10)
	if err == nil {
		s.mu.Lock()
		s.chain = replaceChainIfLonger(s.chain, reply.Blocks)
		s.mu.Unlock()
	}
}

// ── Transaction processing (leader only) ──────────────────────────────────────

func (s *NodeState) processTransaction(req TransactionReq) TransactionReply {
	s.mu.RLock()
	chain := s.chain
	s.mu.RUnlock()

	balance := getBalance(chain, req.Sender)
	if balance < req.Amount {
		reason := fmt.Sprintf("Insufficient funds: %s has $%.2f, needs $%.2f",
			req.Sender, balance, req.Amount)
		fmt.Printf("[LEADER] ❌ %s\n", reason)

		s.mu.Lock()
		failedBlock := createFailedBlock(s.chain, req.Sender, req.Receiver, req.Amount, reason)
		s.pending[failedBlock.Hash] = failedBlock
		s.mu.Unlock()

		acks := s.broadcastAppend(failedBlock)
		fmt.Printf("[RAFT] FAILED block Append acks: %d/%d\n", acks, len(Nodes))

		if acks < Quorum {
			s.mu.Lock()
			delete(s.pending, failedBlock.Hash)
			s.mu.Unlock()
			return TransactionReply{
				Success: false,
				Message: fmt.Sprintf("❌ Quorum not reached (%d/%d needed). Aborted.", acks, Quorum),
			}
		}

		s.mu.Lock()
		delete(s.pending, failedBlock.Hash)
		var err error
		s.chain, err = appendFailedBlock(s.chain, failedBlock)
		s.mu.Unlock()
		if err != nil {
			return TransactionReply{Success: false, Message: err.Error()}
		}

		s.broadcastCommit(failedBlock.Index, failedBlock.Hash)

		return TransactionReply{Success: false, Message: "❌ " + reason, Block: failedBlock}
	}

	// Create + replicate pending block
	s.mu.Lock()
	block := createPendingBlock(s.chain, req.Sender, req.Receiver, req.Amount)
	s.pending[block.Hash] = block
	s.mu.Unlock()

	fmt.Printf("[LEADER] Created block #%d — %s → %s $%.2f\n",
		block.Index, req.Sender, req.Receiver, req.Amount)

	acks := s.broadcastAppend(block)
	fmt.Printf("[RAFT] Append acks: %d/%d\n", acks, len(Nodes))

	if acks < Quorum {
		s.mu.Lock()
		delete(s.pending, block.Hash)
		s.mu.Unlock()
		return TransactionReply{
			Success: false,
			Message: fmt.Sprintf("❌ Quorum not reached (%d/%d needed). Aborted.", acks, Quorum),
		}
	}

	s.mu.Lock()
	delete(s.pending, block.Hash)
	var err error
	s.chain, err = appendCommittedBlock(s.chain, block)
	s.mu.Unlock()
	if err != nil {
		return TransactionReply{Success: false, Message: err.Error()}
	}

	s.broadcastCommit(block.Index, block.Hash)

	return TransactionReply{
		Success: true,
		Message: fmt.Sprintf("✅ Committed! Block #%d — %d nodes agreed.", block.Index, acks),
		Block:   block,
	}
}

// ── HTTP RPC server handlers ──────────────────────────────────────────────────

func jsonReply(w http.ResponseWriter, v interface{}) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(v)
}

func (s *NodeState) RegisterRPCHandlers(mux *http.ServeMux) {

	// Bully — Election
	mux.HandleFunc("/rpc/election", func(w http.ResponseWriter, r *http.Request) {
		var req ElectionMsg
		json.NewDecoder(r.Body).Decode(&req)
		if req.CandidateID < s.nodeID {
			go s.StartElection()
			jsonReply(w, ElectionReply{Success: true, NodeID: s.nodeID})
		} else {
			jsonReply(w, ElectionReply{Success: false, NodeID: s.nodeID})
		}
	})

	// Bully — Coordinator
	mux.HandleFunc("/rpc/coordinator", func(w http.ResponseWriter, r *http.Request) {
		var req CoordinatorMsg
		json.NewDecoder(r.Body).Decode(&req)
		s.mu.Lock()
		s.leaderID = req.LeaderID
		s.isLeader = (s.nodeID == req.LeaderID)
		s.mu.Unlock()
		fmt.Printf("[BULLY] 👑  Leader is Node %d (%s)\n",
			req.LeaderID, Nodes[req.LeaderID].Name)
		jsonReply(w, CoordinatorReply{Success: true})
	})

	// Raft — AppendBlock
	mux.HandleFunc("/rpc/append_block", func(w http.ResponseWriter, r *http.Request) {
		var req AppendBlockReq
		json.NewDecoder(r.Body).Decode(&req)
		b := req.Block
		if computeHash(b) != b.Hash {
			jsonReply(w, AppendBlockReply{Success: false, NodeID: s.nodeID})
			return
		}
		s.mu.Lock()
		s.pending[b.Hash] = b
		s.mu.Unlock()
		fmt.Printf("[RAFT] Node %d accepted %s block #%d\n", s.nodeID, b.Status, b.Index)
		jsonReply(w, AppendBlockReply{Success: true, NodeID: s.nodeID})
	})

	// Raft — CommitBlock
	mux.HandleFunc("/rpc/commit_block", func(w http.ResponseWriter, r *http.Request) {
		var req CommitReq
		json.NewDecoder(r.Body).Decode(&req)
		s.mu.Lock()
		block, ok := s.pending[req.BlockHash]
		if ok {
			delete(s.pending, req.BlockHash)
		}
		s.mu.Unlock()

		if !ok {
			jsonReply(w, CommitReply{Success: false, Message: "pending block not found"})
			return
		}

		var err error
		s.mu.Lock()
		if block.Status == "FAILED" {
			s.chain, err = appendFailedBlock(s.chain, block)
		} else {
			s.chain, err = appendCommittedBlock(s.chain, block)
		}
		s.mu.Unlock()

		if err != nil {
			jsonReply(w, CommitReply{Success: false, Message: err.Error()})
			return
		}
		jsonReply(w, CommitReply{Success: true, Message: "committed"})
	})

	// Submit Transaction
	mux.HandleFunc("/rpc/submit_tx", func(w http.ResponseWriter, r *http.Request) {
		var req TransactionReq
		json.NewDecoder(r.Body).Decode(&req)

		s.mu.RLock()
		isLeader := s.isLeader
		leaderID := s.leaderID
		s.mu.RUnlock()

		if !isLeader {
			if leaderID <= 0 {
				jsonReply(w, TransactionReply{Success: false, Message: "No leader elected yet"})
				return
			}
			var reply TransactionReply
			err := rpcCall(peerAddr(leaderID), "/rpc/submit_tx", req, &reply, 15)
			if err != nil {
				jsonReply(w, TransactionReply{Success: false, Message: "Leader unreachable: " + err.Error()})
				return
			}
			jsonReply(w, reply)
			return
		}

		jsonReply(w, s.processTransaction(req))
	})

	// Gossip
	mux.HandleFunc("/rpc/gossip", func(w http.ResponseWriter, r *http.Request) {
		var req GossipMsg
		json.NewDecoder(r.Body).Decode(&req)

		s.mu.Lock()
		prev := s.peers[req.NodeID]
		s.peers[req.NodeID] = req.Status
		chainLen := len(s.chain)
		leaderID := s.leaderID
		s.mu.Unlock()

		if prev != "ALIVE" && req.Status == "ALIVE" {
			fmt.Printf("[GOSSIP] 🟢 Node %d (%s) is CONNECTED!\n", req.NodeID, Nodes[req.NodeID].Name)
		}

		if req.ChainLen > chainLen {
			go s.syncChainFrom(req.NodeID)
		}
		jsonReply(w, GossipMsg{
			NodeID:   s.nodeID,
			Status:   "ALIVE",
			ChainLen: chainLen,
			LeaderID: leaderID,
		})
	})

	// Get Chain
	mux.HandleFunc("/rpc/get_chain", func(w http.ResponseWriter, r *http.Request) {
		s.mu.RLock()
		chain := s.chain
		s.mu.RUnlock()
		jsonReply(w, GetChainReply{Blocks: chain})
	})

	// Get Balance
	mux.HandleFunc("/rpc/get_balance", func(w http.ResponseWriter, r *http.Request) {
		name := r.URL.Query().Get("name")
		s.mu.RLock()
		bal := getBalance(s.chain, name)
		s.mu.RUnlock()
		jsonReply(w, GetBalanceReply{Balance: bal, NodeName: name})
	})
}
