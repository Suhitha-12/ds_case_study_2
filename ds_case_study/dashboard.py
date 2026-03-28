"""
dashboard.py — Flask HTTP dashboard on port 8080
Endpoints:
  GET  /              → status page (HTML)
  GET  /chain         → full chain JSON
  GET  /balance/<name>→ balance JSON
  POST /tx            → submit transaction
  GET  /nodes         → peer status JSON
"""

import threading
from flask import Flask, request, jsonify, render_template_string
import grpc
import blockchain_pb2 as pb
import blockchain_pb2_grpc as pb_grpc
from config import NODES

app = Flask(__name__)

# Will be injected from run_node.py
_state = None


def set_state(s):
    global _state
    _state = s


def _self_stub():
    cfg = NODES[_state.node_id]
    addr = f"127.0.0.1:{cfg['grpc_port']}"
    ch = grpc.insecure_channel(addr)
    return pb_grpc.BlockchainServiceStub(ch)


# ──────────────────────────────────────────────────────────────────────────────
# HTML Dashboard
# ──────────────────────────────────────────────────────────────────────────────

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>BlockChain Node — {{ node_name }}</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;900&family=JetBrains+Mono:wght@400;700&display=swap" rel="stylesheet"/>
<style>
  :root {
    --bg:       #0a0e1a;
    --surface:  #111827;
    --card:     #1a2235;
    --accent:   #6366f1;
    --accent2:  #22d3ee;
    --green:    #10b981;
    --red:      #ef4444;
    --yellow:   #f59e0b;
    --text:     #e2e8f0;
    --muted:    #64748b;
    --border:   rgba(255,255,255,0.06);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'Inter', sans-serif;
    min-height: 100vh;
  }

  /* ── Header ── */
  header {
    background: linear-gradient(135deg, #1e1b4b 0%, #0f172a 100%);
    border-bottom: 1px solid var(--border);
    padding: 1.2rem 2rem;
    display: flex;
    align-items: center;
    gap: 1rem;
    position: sticky; top: 0; z-index: 100;
  }
  .logo { font-size: 1.8rem; }
  header h1 { font-size: 1.4rem; font-weight: 700; }
  header h1 span { color: var(--accent); }
  .badge {
    margin-left: auto;
    padding: .3rem .9rem;
    border-radius: 999px;
    font-size: .75rem;
    font-weight: 700;
    letter-spacing: .05em;
    text-transform: uppercase;
  }
  .badge.leader { background: rgba(99,102,241,.25); color: var(--accent); border: 1px solid var(--accent); }
  .badge.follower { background: rgba(34,211,238,.15); color: var(--accent2); border: 1px solid var(--accent2); }

  /* ── Main grid ── */
  main { max-width: 1300px; margin: 0 auto; padding: 2rem; }
  .grid-3 { display: grid; grid-template-columns: repeat(3,1fr); gap: 1.2rem; margin-bottom: 2rem; }
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr;     gap: 1.5rem; margin-bottom: 2rem; }

  /* ── Cards ── */
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 1rem;
    padding: 1.5rem;
    transition: transform .2s, box-shadow .2s;
  }
  .card:hover { transform: translateY(-2px); box-shadow: 0 8px 30px rgba(0,0,0,.4); }
  .card-label {
    font-size: .7rem;
    font-weight: 600;
    letter-spacing: .08em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: .5rem;
  }
  .card-value { font-size: 2rem; font-weight: 700; }
  .val-purple { color: var(--accent); }
  .val-cyan   { color: var(--accent2); }
  .val-green  { color: var(--green); }

  /* ── Peer Status ── */
  .peer-list { display: flex; flex-direction: column; gap: .6rem; }
  .peer-item {
    display: flex; align-items: center; gap: .75rem;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: .6rem;
    padding: .6rem 1rem;
    font-size: .85rem;
  }
  .dot { width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }
  .dot.alive { background: var(--green); box-shadow: 0 0 8px var(--green); }
  .dot.down  { background: var(--red);   box-shadow: 0 0 8px var(--red); }
  .dot.unknown { background: var(--muted); }
  .peer-name { font-weight: 600; }
  .peer-status { margin-left: auto; font-size: .7rem; font-weight: 700; text-transform: uppercase; color: var(--muted); }

  /* ── Transaction form ── */
  .tx-form { display: flex; flex-direction: column; gap: 1rem; }
  select, input[type=number] {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: .5rem;
    color: var(--text);
    padding: .7rem 1rem;
    font-family: inherit;
    font-size: .9rem;
    outline: none;
    transition: border-color .2s;
    width: 100%;
  }
  select:focus, input:focus { border-color: var(--accent); }
  .btn {
    padding: .8rem 1.5rem;
    border: none;
    border-radius: .6rem;
    font-family: inherit;
    font-size: .9rem;
    font-weight: 700;
    cursor: pointer;
    transition: opacity .2s, transform .1s;
  }
  .btn:hover { opacity: .9; }
  .btn:active { transform: scale(.98); }
  .btn-primary {
    background: linear-gradient(135deg, var(--accent), #818cf8);
    color: #fff;
  }
  .tx-result {
    background: var(--surface);
    border-radius: .5rem;
    padding: .8rem 1rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: .8rem;
    color: var(--green);
    white-space: pre-wrap;
    min-height: 2.5rem;
  }

  /* ── Blockchain table ── */
  .section-title {
    font-size: 1.1rem;
    font-weight: 700;
    margin-bottom: 1rem;
    display: flex;
    align-items: center;
    gap: .5rem;
  }
  .chain-wrap {
    overflow-x: auto;
    border-radius: .8rem;
    border: 1px solid var(--border);
  }
  table { width: 100%; border-collapse: collapse; font-size: .82rem; }
  thead tr { background: var(--surface); }
  th {
    padding: .8rem 1rem;
    text-align: left;
    font-size: .7rem;
    font-weight: 700;
    letter-spacing: .06em;
    text-transform: uppercase;
    color: var(--muted);
    border-bottom: 1px solid var(--border);
  }
  tbody tr { border-bottom: 1px solid var(--border); transition: background .15s; }
  tbody tr:hover { background: rgba(255,255,255,.03); }
  td { padding: .7rem 1rem; }
  .mono { font-family: 'JetBrains Mono', monospace; font-size: .75rem; }
  .hash-cell { max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .chip {
    display: inline-block;
    padding: .2rem .6rem;
    border-radius: 999px;
    font-size: .65rem;
    font-weight: 700;
    text-transform: uppercase;
  }
  .chip.committed { background: rgba(16,185,129,.2); color: var(--green); }
  .chip.pending   { background: rgba(245,158,11,.2);  color: var(--yellow); }
  .chip.failed    { background: rgba(239,68,68,.2);   color: var(--red); }

  /* ── Footer ── */
  footer {
    text-align: center;
    padding: 1.5rem;
    color: var(--muted);
    font-size: .75rem;
    border-top: 1px solid var(--border);
    margin-top: 2rem;
  }

  /* ── Refresh ── */
  .auto-refresh { font-size: .75rem; color: var(--muted); margin-left: auto; }

  @media(max-width:900px) { .grid-3,.grid-2 { grid-template-columns: 1fr; } }
</style>
</head>
<body>

<header>
  <div class="logo">⛓️</div>
  <h1>BlockChain Node — <span>{{ node_name }}</span></h1>
  <span class="badge {{ 'leader' if is_leader else 'follower' }}">
    {{ '👑 Leader' if is_leader else '🔵 Follower' }}
  </span>
</header>

<main>

  <!-- Stats row -->
  <div class="grid-3">
    <div class="card">
      <div class="card-label">Node ID</div>
      <div class="card-value val-purple">#{{ node_id }}</div>
    </div>
    <div class="card">
      <div class="card-label">Chain Length</div>
      <div class="card-value val-cyan">{{ chain_len }}</div>
    </div>
    <div class="card">
      <div class="card-label">My Balance</div>
      <div class="card-value val-green">${{ balance }}</div>
    </div>
  </div>

  <div class="grid-2">

    <!-- Peer Status -->
    <div class="card">
      <div class="section-title">🌐 Peer Network</div>
      <div class="peer-list">
        {% for pid, pinfo in all_nodes.items() %}
        {% if pid != node_id %}
        <div class="peer-item">
          <div class="dot {{ peer_status.get(pid, 'unknown')|lower }}"></div>
          <span class="peer-name">{{ pinfo.name }} (Node {{ pid }})</span>
          {% if pid == leader_id %}<span style="color:var(--yellow);font-size:.7rem">👑 Leader</span>{% endif %}
          <span class="peer-status">{{ peer_status.get(pid, 'Unknown') }}</span>
        </div>
        {% endif %}
        {% endfor %}
      </div>
    </div>

    <!-- Send Transaction -->
    <div class="card">
      <div class="section-title">💸 Send Transaction</div>
      <form class="tx-form" id="txForm">
        <div>
          <div class="card-label" style="margin-bottom:.4rem">From</div>
          <select id="sender" disabled>
            <option value="{{ node_name }}" selected>{{ node_name }}</option>
          </select>
        </div>
        <div>
          <div class="card-label" style="margin-bottom:.4rem">To</div>
          <select id="receiver">
            {% for pid, pinfo in all_nodes.items() %}
            {% if pid != node_id %}
            <option value="{{ pinfo.name }}">{{ pinfo.name }} ({{ 'Connected' if peer_status.get(pid) == 'ALIVE' else 'Disconnected' }})</option>
            {% endif %}
            {% endfor %}
          </select>
        </div>
        <div>
          <div class="card-label" style="margin-bottom:.4rem">Amount ($)</div>
          <input type="number" id="amount" min="0.01" step="0.01" value="50" placeholder="Amount"/>
        </div>
        <button type="submit" class="btn btn-primary">Submit Transaction ⚡</button>
        <div class="tx-result" id="txResult">Ready…</div>
      </form>
    </div>

  </div>

  <!-- Blockchain Ledger -->
  <div class="card">
    <div class="section-title">
      📜 Immutable Blockchain Ledger
      <span class="auto-refresh">Auto-refreshes every 5 s</span>
    </div>
    <div class="chain-wrap">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Timestamp</th>
            <th>Sender</th>
            <th>Receiver</th>
            <th>Amount</th>
            <th>Status</th>
            <th>Reason</th>
            <th>Hash</th>
            <th>Prev Hash</th>
          </tr>
        </thead>
        <tbody id="chainBody">
          {% for block in chain %}
          <tr {% if block.status == 'FAILED' %}style="opacity:0.75;background:rgba(239,68,68,0.04)"{% endif %}>
            <td><b>{{ block.index }}</b></td>
            <td class="mono">{{ block.timestamp }}</td>
            <td>{{ block.sender }}</td>
            <td>{{ block.receiver }}</td>
            <td>${{ "%.2f"|format(block.amount) }}</td>
            <td><span class="chip {{ block.status|lower }}">{{ block.status }}</span></td>
            <td style="max-width:200px;font-size:.75rem;color:var(--muted);white-space:normal">{{ block.get('reason','') }}</td>
            <td class="mono hash-cell" title="{{ block.hash }}">{{ block.hash[:16] }}…</td>
            <td class="mono hash-cell" title="{{ block.prev_hash }}">{{ block.prev_hash[:16] }}…</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>

</main>

<footer>
  Decentralized P2P Blockchain • Bully + Raft • SHA-256 • Node {{ node_id }} ({{ node_name }}) •
  Leader: Node {{ leader_id }} • {{ chain_len }} blocks
</footer>

<script>
// ── Transaction submission ─────────────────────────────────────────────────
document.getElementById('txForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const sender   = document.getElementById('sender').value;
  const receiver = document.getElementById('receiver').value;
  const amount   = parseFloat(document.getElementById('amount').value);
  const result   = document.getElementById('txResult');
  result.style.color = '#94a3b8';
  result.textContent = '⏳ Submitting…';
  try {
    const res = await fetch('/tx', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({sender, receiver, amount})
    });
    const data = await res.json();
    result.style.color = data.success ? '#10b981' : '#ef4444';
    result.textContent = data.message;
    if (data.success) setTimeout(() => location.reload(), 1500);
  } catch(err) {
    result.style.color = '#ef4444';
    result.textContent = 'Error: ' + err.message;
  }
});

// ── Auto-refresh chain every 5 s ──────────────────────────────────────────
async function refreshChain() {
  try {
    const res = await fetch('/chain');
    const chain = await res.json();
    const tbody = document.getElementById('chainBody');
    tbody.innerHTML = chain.map(b => {
      const isFailed = b.status === 'FAILED';
      return `
      <tr ${isFailed ? 'style="opacity:0.75;background:rgba(239,68,68,0.04)"' : ''}>
        <td><b>${b.index}</b></td>
        <td class="mono">${b.timestamp}</td>
        <td>${b.sender}</td>
        <td>${b.receiver}</td>
        <td>$${parseFloat(b.amount).toFixed(2)}</td>
        <td><span class="chip ${b.status.toLowerCase()}">${b.status}</span></td>
        <td style="max-width:200px;font-size:.75rem;color:var(--muted);white-space:normal">${b.reason || ''}</td>
        <td class="mono hash-cell" title="${b.hash}">${b.hash.substring(0,16)}…</td>
        <td class="mono hash-cell" title="${b.prev_hash}">${b.prev_hash.substring(0,16)}…</td>
      </tr>`;
    }).join('');
  } catch(e) {}
}
setInterval(refreshChain, 5000);
</script>
</body>
</html>
"""


# ──────────────────────────────────────────────────────────────────────────────
# Routes
# ──────────────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    s = _state
    with s.lock:
        chain      = list(s.chain)
        peer_stat  = dict(s.peer_status)
        leader_id  = s.leader_id
        is_leader  = s.is_leader
        balance    = round(bc_get_balance(chain, s.name), 2)

    return render_template_string(
        DASHBOARD_HTML,
        node_id    = s.node_id,
        node_name  = s.name,
        chain_len  = len(chain),
        chain      = chain,
        balance    = balance,
        peer_status= {int(k): v for k, v in peer_stat.items()},
        all_nodes  = {int(k): type("N", (), {"name": v["name"]})() for k, v in NODES.items()},
        leader_id  = leader_id,
        is_leader  = is_leader,
    )


@app.route("/chain")
def get_chain():
    s = _state
    with s.lock:
        return jsonify(s.chain)


@app.route("/balance/<node_name>")
def get_balance_route(node_name):
    s = _state
    with s.lock:
        bal = bc_get_balance(s.chain, node_name)
    return jsonify({"node_name": node_name, "balance": round(bal, 4)})


@app.route("/nodes")
def get_nodes():
    s = _state
    with s.lock:
        data = {
            "self": {"id": s.node_id, "name": s.name, "is_leader": s.is_leader},
            "leader_id": s.leader_id,
            "peers": {str(k): v for k, v in s.peer_status.items()},
        }
    return jsonify(data)


@app.route("/tx", methods=["POST"])
def submit_tx():
    s    = _state
    data = request.get_json(force=True)
    sender   = data.get("sender",   "")
    receiver = data.get("receiver", "")
    amount   = float(data.get("amount", 0))

    if not sender or not receiver or amount <= 0:
        return jsonify({"success": False, "message": "Invalid request"}), 400

    stub = _self_stub()
    try:
        resp = stub.SubmitTransaction(
            pb.TransactionRequest(
                sender=sender, receiver=receiver,
                amount=amount, from_node_id=s.node_id,
            ),
            timeout=15,
        )
        result = {"success": resp.success, "message": resp.message}
        if resp.success and resp.block.hash:
            b = resp.block
            result["block"] = {
                "index": b.index, "hash": b.hash,
                "sender": b.sender, "receiver": b.receiver,
                "amount": b.amount,
            }
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


# ──────────────────────────────────────────────────────────────────────────────
# Lazy import to avoid circular deps
# ──────────────────────────────────────────────────────────────────────────────

def bc_get_balance(chain, name):
    import blockchain_core
    return blockchain_core.get_balance(chain, name)


def run_dashboard(state, port=8080):
    set_state(state)
    threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False),
        daemon=True,
    ).start()
    print(f"[HTTP] Dashboard: http://0.0.0.0:{port}")
