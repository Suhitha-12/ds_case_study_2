package main

// dashboard.go — Web dashboard served on the HTTP port
// Routes:
//   GET  /          → HTML dashboard (live ledger + send form)
//   GET  /chain     → JSON chain
//   GET  /balance   → JSON balance (?name=Snigdha)
//   GET  /nodes     → JSON peer status
//   POST /tx        → submit transaction

import (
	"encoding/json"
	"fmt"
	"html/template"
	"net/http"
	"strings"
)

// ── Dashboard template ────────────────────────────────────────────────────────

const dashHTML = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>⛓️ BlockChain — {{.NodeName}}</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;900&family=JetBrains+Mono:wght@400;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0a0e1a;--surface:#111827;--card:#1a2235;--accent:#6366f1;--accent2:#22d3ee;--green:#10b981;--red:#ef4444;--yellow:#f59e0b;--text:#e2e8f0;--muted:#64748b;--border:rgba(255,255,255,0.06)}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:'Inter',sans-serif;min-height:100vh}
header{background:linear-gradient(135deg,#1e1b4b,#0f172a);border-bottom:1px solid var(--border);padding:1.2rem 2rem;display:flex;align-items:center;gap:1rem;position:sticky;top:0;z-index:100}
.logo{font-size:1.8rem}
header h1{font-size:1.4rem;font-weight:700}
header h1 span{color:var(--accent)}
.badge{margin-left:auto;padding:.3rem .9rem;border-radius:999px;font-size:.75rem;font-weight:700;letter-spacing:.05em;text-transform:uppercase}
.badge.leader{background:rgba(99,102,241,.25);color:var(--accent);border:1px solid var(--accent)}
.badge.follower{background:rgba(34,211,238,.15);color:var(--accent2);border:1px solid var(--accent2)}
main{max-width:1400px;margin:0 auto;padding:2rem}
.grid-3{display:grid;grid-template-columns:repeat(3,1fr);gap:1.2rem;margin-bottom:2rem}
.grid-2{display:grid;grid-template-columns:1fr 1fr;gap:1.5rem;margin-bottom:2rem}
.card{background:var(--card);border:1px solid var(--border);border-radius:1rem;padding:1.5rem;transition:transform .2s,box-shadow .2s}
.card:hover{transform:translateY(-2px);box-shadow:0 8px 30px rgba(0,0,0,.4)}
.card-label{font-size:.7rem;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:.5rem}
.card-value{font-size:2rem;font-weight:700}
.val-purple{color:var(--accent)}.val-cyan{color:var(--accent2)}.val-green{color:var(--green)}
.peer-list{display:flex;flex-direction:column;gap:.6rem}
.peer-item{display:flex;align-items:center;gap:.75rem;background:var(--surface);border:1px solid var(--border);border-radius:.6rem;padding:.6rem 1rem;font-size:.85rem}
.dot{width:9px;height:9px;border-radius:50%;flex-shrink:0}
.dot.alive{background:var(--green);box-shadow:0 0 8px var(--green)}
.dot.down{background:var(--red);box-shadow:0 0 8px var(--red)}
.dot.unknown{background:var(--muted)}
.peer-name{font-weight:600}
.peer-status{margin-left:auto;font-size:.7rem;font-weight:700;text-transform:uppercase;color:var(--muted)}
.tx-form{display:flex;flex-direction:column;gap:1rem}
select,input[type=number]{background:var(--surface);border:1px solid var(--border);border-radius:.5rem;color:var(--text);padding:.7rem 1rem;font-family:inherit;font-size:.9rem;outline:none;transition:border-color .2s;width:100%}
select:focus,input:focus{border-color:var(--accent)}
.btn{padding:.8rem 1.5rem;border:none;border-radius:.6rem;font-family:inherit;font-size:.9rem;font-weight:700;cursor:pointer;transition:opacity .2s,transform .1s}
.btn:hover{opacity:.9}.btn:active{transform:scale(.98)}
.btn-primary{background:linear-gradient(135deg,var(--accent),#818cf8);color:#fff}
.tx-result{background:var(--surface);border-radius:.5rem;padding:.8rem 1rem;font-family:'JetBrains Mono',monospace;font-size:.8rem;color:var(--green);white-space:pre-wrap;min-height:2.5rem}
.section-title{font-size:1.1rem;font-weight:700;margin-bottom:1rem;display:flex;align-items:center;gap:.5rem}
.chain-wrap{overflow-x:auto;border-radius:.8rem;border:1px solid var(--border)}
table{width:100%;border-collapse:collapse;font-size:.82rem}
thead tr{background:var(--surface)}
th{padding:.8rem 1rem;text-align:left;font-size:.7rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);border-bottom:1px solid var(--border)}
tbody tr{border-bottom:1px solid var(--border);transition:background .15s}
tbody tr:hover{background:rgba(255,255,255,.03)}
td{padding:.7rem 1rem}
.mono{font-family:'JetBrains Mono',monospace;font-size:.75rem}
.hash-cell{max-width:140px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip{display:inline-block;padding:.2rem .6rem;border-radius:999px;font-size:.65rem;font-weight:700;text-transform:uppercase}
.chip.committed{background:rgba(16,185,129,.2);color:var(--green)}
.chip.pending{background:rgba(245,158,11,.2);color:var(--yellow)}
.chip.failed{background:rgba(239,68,68,.2);color:var(--red)}
footer{text-align:center;padding:1.5rem;color:var(--muted);font-size:.75rem;border-top:1px solid var(--border);margin-top:2rem}
.auto-refresh{font-size:.75rem;color:var(--muted);margin-left:auto}
@media(max-width:900px){.grid-3,.grid-2{grid-template-columns:1fr}}
</style>
</head>
<body>
<header>
  <div class="logo">⛓️</div>
  <h1>BlockChain Node — <span>{{.NodeName}}</span></h1>
  <span class="badge {{if .IsLeader}}leader{{else}}follower{{end}}">
    {{if .IsLeader}}👑 Leader{{else}}🔵 Follower{{end}}
  </span>
</header>
<main>
  <div class="grid-3">
    <div class="card"><div class="card-label">Node ID</div><div class="card-value val-purple">#{{.NodeID}}</div></div>
    <div class="card"><div class="card-label">Chain Length</div><div class="card-value val-cyan">{{.ChainLen}}</div></div>
    <div class="card"><div class="card-label">My Balance</div><div class="card-value val-green">${{printf "%.2f" .Balance}}</div></div>
  </div>
  <div class="grid-2">
    <div class="card">
      <div class="section-title">🌐 Peer Network</div>
      <div class="peer-list">
        {{range .Peers}}
        <div class="peer-item">
          <div class="dot {{.StatusClass}}"></div>
          <span class="peer-name">{{.Name}} (Node {{.ID}})</span>
          {{if .IsLeader}}<span style="color:var(--yellow);font-size:.7rem">👑 Leader</span>{{end}}
          <span class="peer-status">{{.Status}}</span>
        </div>
        {{end}}
      </div>
    </div>
    <div class="card">
      <div class="section-title">💸 Send Transaction</div>
      <form class="tx-form" id="txForm">
        <div><div class="card-label" style="margin-bottom:.4rem">From</div>
          <select id="sender" disabled><option value="{{.NodeName}}" selected>{{.NodeName}}</option></select>
        </div>
        <div><div class="card-label" style="margin-bottom:.4rem">To</div>
          <select id="receiver">{{range .Peers}}<option value="{{.Name}}">{{.Name}} ({{if eq .Status "ALIVE"}}Connected{{else}}Disconnected{{end}})</option>{{end}}</select>
        </div>
        <div><div class="card-label" style="margin-bottom:.4rem">Amount ($)</div>
          <input type="number" id="amount" min="0.01" step="0.01" value="50"/>
        </div>
        <button type="submit" class="btn btn-primary">Submit Transaction ⚡</button>
        <div class="tx-result" id="txResult">Ready…</div>
      </form>
    </div>
  </div>
  <div class="card">
    <div class="section-title">📜 Immutable Blockchain Ledger<span class="auto-refresh">Auto-refreshes every 5s</span></div>
    <div class="chain-wrap">
      <table>
        <thead><tr><th>#</th><th>Timestamp</th><th>Sender</th><th>Receiver</th><th>Amount</th><th>Status</th><th>Reason</th><th>Hash</th><th>Prev Hash</th></tr></thead>
        <tbody id="chainBody">
          {{range .Chain}}
          <tr {{if eq .Status "FAILED"}}style="opacity:0.75;background:rgba(239,68,68,0.04)"{{end}}>
            <td><b>{{.Index}}</b></td>
            <td class="mono">{{.Timestamp}}</td>
            <td>{{.Sender}}</td><td>{{.Receiver}}</td>
            <td>${{printf "%.2f" .Amount}}</td>
            <td><span class="chip {{statusClass .Status}}">{{.Status}}</span></td>
            <td style="max-width:200px;font-size:.75rem;color:var(--muted);white-space:normal">{{.Reason}}</td>
            <td class="mono hash-cell" title="{{.Hash}}">{{shortHash .Hash}}</td>
            <td class="mono hash-cell" title="{{.PrevHash}}">{{shortHash .PrevHash}}</td>
          </tr>
          {{end}}
        </tbody>
      </table>
    </div>
  </div>
</main>
<footer>Decentralized P2P Blockchain • Bully + Raft • SHA-256 • Node {{.NodeID}} ({{.NodeName}}) • Leader: Node {{.LeaderID}} • {{.ChainLen}} blocks</footer>
<script>
document.getElementById('txForm').addEventListener('submit',async(e)=>{
  e.preventDefault();
  const sender=document.getElementById('sender').value;
  const receiver=document.getElementById('receiver').value;
  const amount=parseFloat(document.getElementById('amount').value);
  const result=document.getElementById('txResult');
  result.style.color='#94a3b8';result.textContent='⏳ Submitting…';
  try{
    const res=await fetch('/tx',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sender,receiver,amount})});
    const data=await res.json();
    result.style.color=data.success?'#10b981':'#ef4444';
    result.textContent=data.message;
    if(data.success)setTimeout(()=>location.reload(),1500);
  }catch(err){result.style.color='#ef4444';result.textContent='Error: '+err.message}
});
async function refreshChain(){
  try{
    const res=await fetch('/chain');const chain=await res.json();
    const tbody=document.getElementById('chainBody');
    tbody.innerHTML=chain.map(b=>{
      const f=b.status==='FAILED';
      const sc=b.status.toLowerCase();
      return '<tr'+(f?' style="opacity:0.75;background:rgba(239,68,68,0.04)"':'')+'>'+
        '<td><b>'+b.index+'</b></td>'+
        '<td class="mono">'+b.timestamp+'</td>'+
        '<td>'+b.sender+'</td><td>'+b.receiver+'</td>'+
        '<td>$'+parseFloat(b.amount).toFixed(2)+'</td>'+
        '<td><span class="chip '+sc+'">'+b.status+'</span></td>'+
        '<td style="max-width:200px;font-size:.75rem;color:var(--muted);white-space:normal">'+(b.reason||'')+'</td>'+
        '<td class="mono hash-cell" title="'+b.hash+'">'+b.hash.substring(0,16)+'…</td>'+
        '<td class="mono hash-cell" title="'+b.prev_hash+'">'+b.prev_hash.substring(0,16)+'…</td>'+
        '</tr>';
    }).join('');
  }catch(e){}
}
setInterval(refreshChain,5000);
</script>
</body>
</html>`

// ── Template helpers ──────────────────────────────────────────────────────────

var funcMap = template.FuncMap{
	"statusClass": func(s string) string { return strings.ToLower(s) },
	"shortHash":   func(s string) string {
		if len(s) > 16 { return s[:16] + "…" }
		return s
	},
	"not": func(b bool) bool { return !b },
}

var tmpl = template.Must(template.New("dash").Funcs(funcMap).Parse(dashHTML))

// ── Dashboard data types ──────────────────────────────────────────────────────

type PeerInfo struct {
	ID          int
	Name        string
	Status      string
	StatusClass string
	IsLeader    bool
}

type NodeInfo struct {
	ID     int
	Name   string
	IsSelf bool
}

type DashData struct {
	NodeID   int
	NodeName string
	IsLeader bool
	ChainLen int
	Balance  float64
	LeaderID int
	Chain    []Block
	Peers    []PeerInfo
	AllNodes []NodeInfo
}

// ── Dashboard HTTP handlers ───────────────────────────────────────────────────

func (s *NodeState) RegisterDashHandlers(mux *http.ServeMux) {

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/" {
			http.NotFound(w, r)
			return
		}
		s.mu.RLock()
		chain := s.chain
		peers := make(map[int]string)
		for k, v := range s.peers { peers[k] = v }
		leaderID := s.leaderID
		isLeader := s.isLeader
		s.mu.RUnlock()

		bal := getBalance(chain, s.name)

		var peerInfos []PeerInfo
		for id, cfg := range Nodes {
			if id == s.nodeID { continue }
			status := peers[id]
			if status == "" { status = "UNKNOWN" }
			sc := strings.ToLower(status)
			peerInfos = append(peerInfos, PeerInfo{
				ID: id, Name: cfg.Name, Status: status,
				StatusClass: sc, IsLeader: id == leaderID,
			})
		}

		var allNodes []NodeInfo
		for id, cfg := range Nodes {
			allNodes = append(allNodes, NodeInfo{ID: id, Name: cfg.Name, IsSelf: id == s.nodeID})
		}

		data := DashData{
			NodeID: s.nodeID, NodeName: s.name,
			IsLeader: isLeader, ChainLen: len(chain),
			Balance: bal, LeaderID: leaderID,
			Chain: chain, Peers: peerInfos, AllNodes: allNodes,
		}
		w.Header().Set("Content-Type", "text/html")
		if err := tmpl.Execute(w, data); err != nil {
			http.Error(w, err.Error(), 500)
		}
	})

	mux.HandleFunc("/chain", func(w http.ResponseWriter, r *http.Request) {
		s.mu.RLock()
		chain := s.chain
		s.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(chain)
	})

	mux.HandleFunc("/balance", func(w http.ResponseWriter, r *http.Request) {
		name := r.URL.Query().Get("name")
		s.mu.RLock()
		bal := getBalance(s.chain, name)
		s.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]interface{}{"node_name": name, "balance": bal})
	})

	mux.HandleFunc("/nodes", func(w http.ResponseWriter, r *http.Request) {
		s.mu.RLock()
		data := map[string]interface{}{
			"self":      map[string]interface{}{"id": s.nodeID, "name": s.name, "is_leader": s.isLeader},
			"leader_id": s.leaderID,
			"peers":     s.peers,
		}
		s.mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(data)
	})

	mux.HandleFunc("/tx", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "POST only", 405)
			return
		}
		var body struct {
			Sender   string  `json:"sender"`
			Receiver string  `json:"receiver"`
			Amount   float64 `json:"amount"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.Amount <= 0 {
			w.Header().Set("Content-Type", "application/json")
			json.NewEncoder(w).Encode(map[string]interface{}{"success": false, "message": "invalid request"})
			return
		}

		// Submit to self (which forwards to leader if needed)
		var reply TransactionReply
		err := rpcCall(
			fmt.Sprintf("http://127.0.0.1:%d", Nodes[s.nodeID].RPCPort),
			"/rpc/submit_tx",
			TransactionReq{Sender: body.Sender, Receiver: body.Receiver, Amount: body.Amount, FromNodeID: s.nodeID},
			&reply, 20,
		)
		if err != nil {
			reply = TransactionReply{Success: false, Message: "RPC error: " + err.Error()}
		}
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(reply)
	})
}
