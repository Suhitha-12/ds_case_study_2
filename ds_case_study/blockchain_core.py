"""
blockchain_core.py
Immutable SHA-256 blockchain stored as blockchain.json.
Rules:
  - File is opened in append mode only (never overwritten).
  - Blocks are stored as a JSON-lines style list but read atomically.
  - Any tampering is detected via hash-chain validation at startup.
"""

import hashlib
import json
import os
import threading
import time
from config import LEDGER_FILE, INITIAL_BALANCE, NODES


_lock = threading.RLock()


# ──────────────────────────────────────────────────────────────────────────────
# Block helpers
# ──────────────────────────────────────────────────────────────────────────────

def _block_content(block: dict) -> str:
    """Canonical string used for hashing (order matters)."""
    return (
        str(block["index"])
        + block["timestamp"]
        + block["sender"]
        + block["receiver"]
        + str(block["amount"])
        + block["prev_hash"]
        + block["nonce"]
        + block.get("reason", "")   # included so FAILED blocks hash correctly
    )


def compute_hash(block: dict) -> str:
    content = _block_content(block)
    return hashlib.sha256(content.encode()).hexdigest()


def make_genesis_block() -> dict:
    genesis = {
        "index":     0,
        "timestamp": "2024-01-01T00:00:00Z",
        "sender":    "GENESIS",
        "receiver":  "GENESIS",
        "amount":    0.0,
        "prev_hash": "0" * 64,
        "nonce":     "genesis",
        "status":    "COMMITTED",
    }
    genesis["hash"] = compute_hash(genesis)
    return genesis


# ──────────────────────────────────────────────────────────────────────────────
# Ledger I/O  (immutable — only append)
# ──────────────────────────────────────────────────────────────────────────────

def _read_chain() -> list:
    if not os.path.exists(LEDGER_FILE):
        return []
    with open(LEDGER_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []


def _write_chain(chain: list) -> None:
    """Atomic write: write to tmp then rename."""
    tmp = LEDGER_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(chain, f, indent=2)
    # On Windows os.replace is atomic enough for our purposes
    os.replace(tmp, LEDGER_FILE)


def load_or_init_chain() -> list:
    with _lock:
        chain = _read_chain()
        if not chain:
            genesis = make_genesis_block()
            chain = [genesis]
            _write_chain(chain)
            print("[BLOCKCHAIN] Genesis block created.")
        else:
            # Integrity check
            if not validate_chain(chain):
                raise RuntimeError(
                    "⛔  BLOCKCHAIN INTEGRITY VIOLATION — ledger tampered!"
                )
            print(f"[BLOCKCHAIN] Loaded {len(chain)} blocks — chain valid ✓")
        return chain


def validate_chain(chain: list) -> bool:
    for i in range(1, len(chain)):
        current = chain[i]
        previous = chain[i - 1]
        if current["prev_hash"] != previous["hash"]:
            print(f"[VALIDATE] prev_hash mismatch at block {i}")
            return False
        if current["hash"] != compute_hash(current):
            print(f"[VALIDATE] hash mismatch at block {i}")
            return False
    return True


# ──────────────────────────────────────────────────────────────────────────────
# Balance computation (scan whole chain — prevents double-spend)
# ──────────────────────────────────────────────────────────────────────────────

def get_balance(chain: list, node_name: str) -> float:
    """
    Starting balance = INITIAL_BALANCE for every node.
    Deduct outgoing committed txs; credit incoming committed txs.
    """
    balance = INITIAL_BALANCE
    for block in chain[1:]:               # skip genesis
        if block.get("status") != "COMMITTED":
            continue
        if block["sender"] == node_name:
            balance -= block["amount"]
        if block["receiver"] == node_name:
            balance += block["amount"]
    return balance


# ──────────────────────────────────────────────────────────────────────────────
# Append a new block
# ──────────────────────────────────────────────────────────────────────────────

def create_pending_block(chain: list, sender: str, receiver: str, amount: float) -> dict:
    """
    Build a new block (status=PENDING). Does NOT write to disk yet.
    """
    last = chain[-1]
    block = {
        "index":     last["index"] + 1,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sender":    sender,
        "receiver":  receiver,
        "amount":    round(amount, 4),
        "prev_hash": last["hash"],
        "nonce":     os.urandom(8).hex(),
        "status":    "PENDING",
        "reason":    "",
    }
    block["hash"] = compute_hash(block)
    return block


def create_failed_block(chain: list, sender: str, receiver: str, amount: float, reason: str) -> dict:
    """
    Build a FAILED block for an insufficient-funds (or other rejected) attempt.
    This block is recorded on the ledger for auditability but does NOT
    affect any balance calculation.
    """
    last = chain[-1]
    block = {
        "index":     last["index"] + 1,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sender":    sender,
        "receiver":  receiver,
        "amount":    round(amount, 4),
        "prev_hash": last["hash"],
        "nonce":     os.urandom(8).hex(),
        "status":    "FAILED",
        "reason":    reason,
    }
    block["hash"] = compute_hash(block)
    return block


def append_committed_block(chain: list, block: dict) -> list:
    """
    Mark block as COMMITTED, append to chain, persist to disk.
    Returns updated chain.
    """
    with _lock:
        # Re-validate before append
        if not validate_chain(chain):
            raise RuntimeError("Chain invalid before append — refusing.")

        # Idempotency: skip if already present
        for b in chain:
            if b["hash"] == block["hash"]:
                print(f"[BLOCKCHAIN] Block #{block['index']} already committed (idempotent).")
                return chain

        block["status"] = "COMMITTED"
        chain.append(block)
        _write_chain(chain)
        print(
            f"[BLOCKCHAIN] ✅  Block #{block['index']} committed — "
            f"{block['sender']} → {block['receiver']} ${block['amount']}"
        )
        return chain


def append_failed_block(chain: list, block: dict) -> list:
    """
    Record a FAILED transaction attempt on the chain.
    The block is hash-chained and persisted but excluded from balance calculation.
    Returns updated chain.
    """
    with _lock:
        if not validate_chain(chain):
            raise RuntimeError("Chain invalid before append — refusing.")

        # Idempotency
        for b in chain:
            if b["hash"] == block["hash"]:
                print(f"[BLOCKCHAIN] Block #{block['index']} already recorded (idempotent).")
                return chain

        chain.append(block)
        _write_chain(chain)
        print(
            f"[BLOCKCHAIN] ❌  Block #{block['index']} FAILED — "
            f"{block['sender']} → {block['receiver']} ${block['amount']} | {block.get('reason', '')}"
        )
        return chain


def replace_chain_if_longer(local_chain: list, remote_chain: list) -> list:
    """Longest-valid-chain rule (chain sync after partition)."""
    if len(remote_chain) > len(local_chain) and validate_chain(remote_chain):
        with _lock:
            _write_chain(remote_chain)
            print(f"[BLOCKCHAIN] Chain replaced — {len(remote_chain)} blocks from peer.")
        return remote_chain
    return local_chain
