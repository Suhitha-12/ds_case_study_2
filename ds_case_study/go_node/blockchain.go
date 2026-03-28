package main

// blockchain.go — Immutable SHA-256 blockchain
// Rules:
//   - Ledger is written atomically (tmp + rename).
//   - Chain is validated on every load and before every append.
//   - Only COMMITTED blocks affect balances.
//   - FAILED blocks are hash-chained but excluded from balances.

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/rand"
	"os"
	"sync"
	"time"
)

// ── Block ─────────────────────────────────────────────────────────────────────

type Block struct {
	Index     int64   `json:"index"`
	Timestamp string  `json:"timestamp"`
	Sender    string  `json:"sender"`
	Receiver  string  `json:"receiver"`
	Amount    float64 `json:"amount"`
	PrevHash  string  `json:"prev_hash"`
	Hash      string  `json:"hash"`
	Nonce     string  `json:"nonce"`
	Status    string  `json:"status"` // "PENDING" | "COMMITTED" | "FAILED"
	Reason    string  `json:"reason"` // set for FAILED blocks
}

// ── Hash computation ──────────────────────────────────────────────────────────

func blockContent(b Block) string {
	return fmt.Sprintf("%d%s%s%s%f%s%s%s",
		b.Index, b.Timestamp, b.Sender, b.Receiver,
		b.Amount, b.PrevHash, b.Nonce, b.Reason)
}

func computeHash(b Block) string {
	h := sha256.Sum256([]byte(blockContent(b)))
	return hex.EncodeToString(h[:])
}

func randomNonce() string {
	buf := make([]byte, 8)
	rand.Read(buf)
	return hex.EncodeToString(buf)
}

// ── Genesis ───────────────────────────────────────────────────────────────────

func makeGenesisBlock() Block {
	g := Block{
		Index:     0,
		Timestamp: "2024-01-01T00:00:00Z",
		Sender:    "GENESIS",
		Receiver:  "GENESIS",
		Amount:    0,
		PrevHash:  fmt.Sprintf("%064d", 0),
		Nonce:     "genesis",
		Status:    "COMMITTED",
		Reason:    "",
	}
	g.Hash = computeHash(g)
	return g
}

// ── File I/O ──────────────────────────────────────────────────────────────────

var fileMu sync.Mutex

func readChain() ([]Block, error) {
	data, err := os.ReadFile(LedgerFile)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, nil
		}
		return nil, err
	}
	var chain []Block
	if err := json.Unmarshal(data, &chain); err != nil {
		return nil, err
	}
	return chain, nil
}

func writeChain(chain []Block) error {
	fileMu.Lock()
	defer fileMu.Unlock()
	data, err := json.MarshalIndent(chain, "", "  ")
	if err != nil {
		return err
	}
	tmp := LedgerFile + ".tmp"
	if err := os.WriteFile(tmp, data, 0644); err != nil {
		return err
	}
	return os.Rename(tmp, LedgerFile)
}

// ── Validation ────────────────────────────────────────────────────────────────

func validateChain(chain []Block) bool {
	for i := 1; i < len(chain); i++ {
		cur := chain[i]
		prev := chain[i-1]
		if cur.PrevHash != prev.Hash {
			fmt.Printf("[VALIDATE] prev_hash mismatch at block %d\n", i)
			return false
		}
		if cur.Hash != computeHash(cur) {
			fmt.Printf("[VALIDATE] hash mismatch at block %d\n", i)
			return false
		}
	}
	return true
}

// ── Load or initialise ────────────────────────────────────────────────────────

func loadOrInitChain() ([]Block, error) {
	chain, err := readChain()
	if err != nil {
		return nil, fmt.Errorf("read chain: %w", err)
	}
	if len(chain) == 0 {
		genesis := makeGenesisBlock()
		chain = []Block{genesis}
		if err := writeChain(chain); err != nil {
			return nil, err
		}
		fmt.Println("[BLOCKCHAIN] Genesis block created.")
		return chain, nil
	}
	if !validateChain(chain) {
		return nil, fmt.Errorf("⛔ BLOCKCHAIN INTEGRITY VIOLATION — ledger tampered")
	}
	fmt.Printf("[BLOCKCHAIN] Loaded %d blocks — chain valid ✓\n", len(chain))
	return chain, nil
}

// ── Balance ───────────────────────────────────────────────────────────────────

func getBalance(chain []Block, name string) float64 {
	bal := InitialBalance
	for _, b := range chain[1:] {
		if b.Status != "COMMITTED" {
			continue
		}
		if b.Sender == name {
			bal -= b.Amount
		}
		if b.Receiver == name {
			bal += b.Amount
		}
	}
	return bal
}

// ── Create blocks ─────────────────────────────────────────────────────────────

func createPendingBlock(chain []Block, sender, receiver string, amount float64) Block {
	last := chain[len(chain)-1]
	b := Block{
		Index:     last.Index + 1,
		Timestamp: time.Now().UTC().Format("2006-01-02T15:04:05Z"),
		Sender:    sender,
		Receiver:  receiver,
		Amount:    amount,
		PrevHash:  last.Hash,
		Nonce:     randomNonce(),
		Status:    "PENDING",
		Reason:    "",
	}
	b.Hash = computeHash(b)
	return b
}

func createFailedBlock(chain []Block, sender, receiver string, amount float64, reason string) Block {
	last := chain[len(chain)-1]
	b := Block{
		Index:     last.Index + 1,
		Timestamp: time.Now().UTC().Format("2006-01-02T15:04:05Z"),
		Sender:    sender,
		Receiver:  receiver,
		Amount:    amount,
		PrevHash:  last.Hash,
		Nonce:     randomNonce(),
		Status:    "FAILED",
		Reason:    reason,
	}
	b.Hash = computeHash(b)
	return b
}

// ── Append ────────────────────────────────────────────────────────────────────

func appendCommittedBlock(chain []Block, b Block) ([]Block, error) {
	if !validateChain(chain) {
		return nil, fmt.Errorf("chain invalid before append — refusing")
	}
	// idempotency
	for _, existing := range chain {
		if existing.Hash == b.Hash {
			fmt.Printf("[BLOCKCHAIN] Block #%d already committed (idempotent).\n", b.Index)
			return chain, nil
		}
	}
	b.Status = "COMMITTED"
	chain = append(chain, b)
	if err := writeChain(chain); err != nil {
		return nil, err
	}
	fmt.Printf("[BLOCKCHAIN] ✅  Block #%d committed — %s → %s $%.2f\n",
		b.Index, b.Sender, b.Receiver, b.Amount)
	return chain, nil
}

func appendFailedBlock(chain []Block, b Block) ([]Block, error) {
	if !validateChain(chain) {
		return nil, fmt.Errorf("chain invalid before append — refusing")
	}
	for _, existing := range chain {
		if existing.Hash == b.Hash {
			return chain, nil
		}
	}
	chain = append(chain, b)
	if err := writeChain(chain); err != nil {
		return nil, err
	}
	fmt.Printf("[BLOCKCHAIN] ❌  Block #%d FAILED — %s → %s $%.2f | %s\n",
		b.Index, b.Sender, b.Receiver, b.Amount, b.Reason)
	return chain, nil
}

func replaceChainIfLonger(local, remote []Block) []Block {
	if len(remote) > len(local) && validateChain(remote) {
		if err := writeChain(remote); err == nil {
			fmt.Printf("[BLOCKCHAIN] Chain replaced — %d blocks from peer.\n", len(remote))
			return remote
		}
	}
	return local
}
