"""
node.py — gRPC server implementing:
  • Bully leader election
  • Raft-style append + commit (quorum = 3/4)
  • Gossip health check
  • Transaction submission (client-facing)
  • Chain sync
"""

import sys
import time
import threading
import random
import grpc
from concurrent import futures

import blockchain_pb2 as pb
import blockchain_pb2_grpc as pb_grpc
import blockchain_core as bc
from config import NODES, GOSSIP_INTERVAL, ELECTION_TIMEOUT, QUORUM, HEARTBEAT_INTERVAL


# ──────────────────────────────────────────────────────────────────────────────
# Global state (protected by state_lock)
# ──────────────────────────────────────────────────────────────────────────────

class NodeState:
    def __init__(self, node_id: int):
        self.node_id     = node_id
        self.name        = NODES[node_id]["name"]
        self.leader_id   = -1          # unknown at start
        self.is_leader   = False
        self.chain       = bc.load_or_init_chain()
        self.peer_status = {nid: "UNKNOWN" for nid in NODES if nid != node_id}
        self.pending_blocks: dict[str, dict] = {}   # hash → block (await quorum)
        self.ack_counts:  dict[str, int]     = {}   # hash → #acks
        self.lock        = threading.RLock()

    # ── helpers ──────────────────────────────────────────────────────────────

    def peer_ids(self) -> list:
        return [nid for nid in NODES if nid != self.node_id]

    def higher_peers(self) -> list:
        return [nid for nid in NODES if nid > self.node_id]

    def node_addr(self, nid: int) -> str:
        n = NODES[nid]
        return f"{n['ip']}:{n['grpc_port']}"

    def my_name(self) -> str:
        return self.name


# ──────────────────────────────────────────────────────────────────────────────
# gRPC channel / stub helpers
# ──────────────────────────────────────────────────────────────────────────────

def _stub(addr: str):
    channel = grpc.insecure_channel(
        addr,
        options=[
            ("grpc.connect_timeout_ms", 2000),
            ("grpc.keepalive_timeout_ms", 5000),
        ],
    )
    return pb_grpc.BlockchainServiceStub(channel)


def _call(stub, method: str, req, timeout=3):
    try:
        return getattr(stub, method)(req, timeout=timeout)
    except grpc.RpcError:
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Bully Election
# ──────────────────────────────────────────────────────────────────────────────

def start_election(state: NodeState):
    """Initiate Bully election from this node."""
    print(f"[BULLY] Node {state.node_id} starting election…")
    got_response = False

    for hid in state.higher_peers():
        stub = _stub(state.node_addr(hid))
        resp = _call(stub, "Election", pb.ElectionMsg(candidate_id=state.node_id), timeout=ELECTION_TIMEOUT)
        if resp and resp.success:
            got_response = True
            print(f"[BULLY] Node {hid} responded — backing off.")
            break

    if not got_response:
        # No higher node responded → declare self as leader
        _declare_leader(state)


def _declare_leader(state: NodeState):
    with state.lock:
        state.leader_id = state.node_id
        state.is_leader  = True
    print(f"[BULLY] 👑  Node {state.node_id} ({state.name}) is now LEADER")
    for pid in state.peer_ids():
        stub = _stub(state.node_addr(pid))
        _call(stub, "Coordinator", pb.CoordinatorMsg(
            leader_id=state.node_id,
            leader_ip=NODES[state.node_id]["ip"],
        ))


# ──────────────────────────────────────────────────────────────────────────────
# Raft-style replication helpers
# ──────────────────────────────────────────────────────────────────────────────

def _broadcast_append(state: NodeState, block: dict) -> int:
    """Send AppendBlock RPC to all peers, return ack count (including self)."""
    acks = 1   # leader counts itself
    def send_to(pid):
        nonlocal acks
        stub = _stub(state.node_addr(pid))
        resp = _call(stub, "AppendBlock", pb.AppendBlockRequest(
            block=_block_to_pb(block),
            leader_id=state.node_id,
        ))
        if resp and resp.success:
            with state.lock:
                acks += 1

    threads = [threading.Thread(target=send_to, args=(pid,), daemon=True) for pid in state.peer_ids()]
    for t in threads: t.start()
    for t in threads: t.join(timeout=3)
    return acks


def _broadcast_commit(state: NodeState, block_index: int, block_hash: str):
    for pid in state.peer_ids():
        stub = _stub(state.node_addr(pid))
        _call(stub, "CommitBlock", pb.CommitRequest(
            block_index=block_index,
            block_hash=block_hash,
        ))


# ──────────────────────────────────────────────────────────────────────────────
# Gossip
# ──────────────────────────────────────────────────────────────────────────────

def gossip_loop(state: NodeState):
    while True:
        time.sleep(GOSSIP_INTERVAL)
        peers = state.peer_ids()
        if not peers:
            continue
        target = random.choice(peers)
        targets_to_ping = {target}

        with state.lock:
            leader_id = state.leader_id
        if leader_id > 0 and leader_id != state.node_id:
            targets_to_ping.add(leader_id)

        for pid in targets_to_ping:
            stub = _stub(state.node_addr(pid))
            with state.lock:
                my_msg = pb.GossipMsg(
                    node_id=state.node_id,
                    status="ALIVE",
                    chain_len=len(state.chain),
                    leader_id=state.leader_id,
                )
            resp = _call(stub, "Gossip", my_msg, timeout=3)
            with state.lock:
                if resp:
                    state.peer_status[pid] = resp.status
                else:
                    prev = state.peer_status.get(pid, "UNKNOWN")
                    if prev == "ALIVE":
                        print(f"[GOSSIP] ⚠️  Node {pid} appears DOWN")
                    state.peer_status[pid] = "DOWN"
            
            # If leader went down, trigger re-election
            if not resp and pid == leader_id:
                print(f"[GOSSIP] Leader {pid} DOWN — starting election")
                threading.Thread(target=start_election, args=(state,), daemon=True).start()


# ──────────────────────────────────────────────────────────────────────────────
# Proto ↔ dict converters
# ──────────────────────────────────────────────────────────────────────────────

def _block_to_pb(b: dict) -> pb.Block:
    # For FAILED blocks, encode reason into the status field so it survives
    # proto transport (proto Block has no separate reason field).
    # Receiver's _pb_to_block() will split it back out.
    status = b.get("status", "PENDING")
    if status == "FAILED" and b.get("reason"):
        status = f"FAILED:{b['reason']}"
    return pb.Block(
        index=b["index"],
        timestamp=b["timestamp"],
        sender=b["sender"],
        receiver=b["receiver"],
        amount=b["amount"],
        prev_hash=b["prev_hash"],
        hash=b["hash"],
        nonce=b["nonce"],
        status=status,
    )


def _pb_to_block(p: pb.Block) -> dict:
    block = {
        "index":     p.index,
        "timestamp": p.timestamp,
        "sender":    p.sender,
        "receiver":  p.receiver,
        "amount":    p.amount,
        "prev_hash": p.prev_hash,
        "hash":      p.hash,
        "nonce":     p.nonce,
        "status":    p.status,
        "reason":    "",
    }
    # Decode embedded reason from status if present (e.g. "FAILED:Insufficient funds")
    if p.status.startswith("FAILED:"):
        parts = p.status.split(":", 1)
        block["status"] = "FAILED"
        block["reason"] = parts[1] if len(parts) > 1 else ""
    return block


# ──────────────────────────────────────────────────────────────────────────────
# gRPC Service Implementation
# ──────────────────────────────────────────────────────────────────────────────

class BlockchainServicer(pb_grpc.BlockchainServiceServicer):

    def __init__(self, state: NodeState):
        self.state = state

    # ── Bully ─────────────────────────────────────────────────────────────────

    def Election(self, request, context):
        s = self.state
        if request.candidate_id < s.node_id:
            # We're higher — start our own election in background
            threading.Thread(target=start_election, args=(s,), daemon=True).start()
            return pb.Ack(success=True, message="OK", node_id=s.node_id)
        return pb.Ack(success=False, message="Higher node wins", node_id=s.node_id)

    def Coordinator(self, request, context):
        s = self.state
        with s.lock:
            s.leader_id  = request.leader_id
            s.is_leader  = (s.node_id == request.leader_id)
        print(f"[BULLY] 👑  Leader is Node {request.leader_id} ({NODES[request.leader_id]['name']})")
        return pb.Ack(success=True, message="Acknowledged", node_id=s.node_id)

    # ── Raft AppendBlock (follower receives from leader) ──────────────────────

    def AppendBlock(self, request, context):
        s = self.state
        block = _pb_to_block(request.block)
        # Basic hash integrity check — use block dict AFTER reason is decoded
        check_block = dict(block)
        if bc.compute_hash(check_block) != check_block["hash"]:
            return pb.AppendBlockResponse(success=False, node_id=s.node_id)
        with s.lock:
            s.pending_blocks[block["hash"]] = block
        status_label = block.get("status", "PENDING")
        print(f"[RAFT] Node {s.node_id} accepted {status_label} block #{block['index']}")
        return pb.AppendBlockResponse(success=True, node_id=s.node_id)

    # ── Raft CommitBlock ──────────────────────────────────────────────────────

    def CommitBlock(self, request, context):
        s = self.state
        bh = request.block_hash
        with s.lock:
            block = s.pending_blocks.pop(bh, None)
        if block is None:
            return pb.Ack(success=False, message="Pending block not found", node_id=s.node_id)
        with s.lock:
            if block.get("status") == "FAILED":
                # Record as FAILED — does NOT affect balances
                s.chain = bc.append_failed_block(s.chain, block)
            else:
                s.chain = bc.append_committed_block(s.chain, block)
        return pb.Ack(success=True, message="Committed", node_id=s.node_id)

    # ── SubmitTransaction ─────────────────────────────────────────────────────

    def SubmitTransaction(self, request, context):
        s = self.state
        sender_name   = request.sender
        receiver_name = request.receiver
        amount        = request.amount

        # Forward to leader if we are not
        with s.lock:
            is_leader = s.is_leader
            leader_id = s.leader_id

        if not is_leader:
            if leader_id <= 0:
                return pb.TransactionResponse(success=False, message="No leader elected yet")
            stub = _stub(s.node_addr(leader_id))
            resp = _call(stub, "SubmitTransaction", request, timeout=10)
            if resp:
                return resp
            return pb.TransactionResponse(success=False, message="Leader unreachable")

        # We are leader ──────────────────────────────────────────────────────
        with s.lock:
            chain = s.chain

        # ── Balance check ────────────────────────────────────────────────────
        balance = bc.get_balance(chain, sender_name)
        if balance < amount:
            reason = f"Insufficient funds: {sender_name} has ${balance:.2f}, needs ${amount:.2f}"
            print(f"[LEADER] ❌ {reason}")

            # Process FAILED block through Raft consensus for consistency
            block = bc.create_failed_block(chain, sender_name, receiver_name, amount, reason)
            print(f"[LEADER] Created FAILED block #{block['index']} — {sender_name} → {receiver_name} ${amount}")

            with s.lock:
                s.pending_blocks[block["hash"]] = block

            acks = _broadcast_append(s, block)
            print(f"[RAFT] FAILED block Append acks: {acks}/{len(NODES)}")

            if acks < QUORUM:
                with s.lock:
                    s.pending_blocks.pop(block["hash"], None)
                return pb.TransactionResponse(
                    success=False,
                    message=f"❌ Quorum not reached ({acks}/{QUORUM} needed). Transaction aborted.",
                )

            # Commit phase
            with s.lock:
                s.pending_blocks.pop(block["hash"], None)
                s.chain = bc.append_failed_block(s.chain, block)

            _broadcast_commit(s, block["index"], block["hash"])

            return pb.TransactionResponse(
                success=False,
                message=f"❌ {reason}",
                block=_block_to_pb(block),
            )

        # ── Create pending block ─────────────────────────────────────────────
        block = bc.create_pending_block(chain, sender_name, receiver_name, amount)
        print(f"[LEADER] Created block #{block['index']} — {sender_name} → {receiver_name} ${amount}")

        # Append phase (Raft)
        with s.lock:
            s.pending_blocks[block["hash"]] = block

        acks = _broadcast_append(s, block)
        print(f"[RAFT] Append acks: {acks}/{len(NODES)}")

        if acks < QUORUM:
            with s.lock:
                s.pending_blocks.pop(block["hash"], None)
            return pb.TransactionResponse(
                success=False,
                message=f"❌ Quorum not reached ({acks}/{QUORUM} needed). Transaction aborted.",
            )

        # Commit phase
        with s.lock:
            s.pending_blocks.pop(block["hash"], None)
            s.chain = bc.append_committed_block(s.chain, block)

        _broadcast_commit(s, block["index"], block["hash"])

        return pb.TransactionResponse(
            success=True,
            message=f"✅ Transaction committed! Block #{block['index']} — {acks} nodes agreed.",
            block=_block_to_pb(block),
        )

    # ── Gossip ────────────────────────────────────────────────────────────────

    def Gossip(self, request, context):
        s = self.state
        with s.lock:
            s.peer_status[request.node_id] = request.status
            # Chain sync: if peers have longer chain, pull it
            if request.chain_len > len(s.chain):
                threading.Thread(
                    target=_sync_chain_from, args=(s, request.node_id), daemon=True
                ).start()
            reply = pb.GossipMsg(
                node_id=s.node_id,
                status="ALIVE",
                chain_len=len(s.chain),
                leader_id=s.leader_id,
            )
        return reply

    # ── GetChain ──────────────────────────────────────────────────────────────

    def GetChain(self, request, context):
        s = self.state
        with s.lock:
            blocks = [_block_to_pb(b) for b in s.chain]
        return pb.ChainResponse(blocks=blocks)

    # ── GetBalance ────────────────────────────────────────────────────────────

    def GetBalance(self, request, context):
        s = self.state
        with s.lock:
            bal = bc.get_balance(s.chain, request.node_name)
        return pb.BalanceResponse(balance=bal, node_name=request.node_name)


# ──────────────────────────────────────────────────────────────────────────────
# Chain sync helper
# ──────────────────────────────────────────────────────────────────────────────

def _sync_chain_from(state: NodeState, peer_id: int):
    stub = _stub(state.node_addr(peer_id))
    resp = _call(stub, "GetChain", pb.ChainRequest(node_id=state.node_id), timeout=10)
    if resp:
        remote_chain = [_pb_to_block(b) for b in resp.blocks]
        with state.lock:
            state.chain = bc.replace_chain_if_longer(state.chain, remote_chain)


# ──────────────────────────────────────────────────────────────────────────────
# Server startup
# ──────────────────────────────────────────────────────────────────────────────

def run_node(node_id: int):
    state = NodeState(node_id)
    cfg   = NODES[node_id]

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=16))
    pb_grpc.add_BlockchainServiceServicer_to_server(BlockchainServicer(state), server)
    listen_addr = f"0.0.0.0:{cfg['grpc_port']}"
    server.add_insecure_port(listen_addr)
    server.start()
    print(f"\n{'='*60}")
    print(f"  🚀  Node {node_id} ({cfg['name']}) started on {listen_addr}")
    print(f"{'='*60}\n")

    # Give peers time to start, then elect
    time.sleep(3)
    threading.Thread(target=start_election, args=(state,), daemon=True).start()

    # Gossip heartbeat
    threading.Thread(target=gossip_loop, args=(state,), daemon=True).start()

    # Expose state globally so dashboard can read it
    return state, server
