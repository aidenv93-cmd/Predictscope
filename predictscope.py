#!/usr/bin/env python3
"""
PredictScope - Prediction Market Aggregator
Pulls live odds from Polymarket, Kalshi, and Manifold Markets.

Requirements:
    pip install flask requests

Usage:
    python predictscope.py
    Then open http://localhost:5000 in your browser.
"""

import json
import threading
import time
from datetime import datetime, timezone
from flask import Flask, jsonify, render_template_string, request
import requests

app = Flask(__name__)

# ─────────────────────────────────────────────
# API FETCHERS
# ─────────────────────────────────────────────

def fetch_polymarket(query=""):
    try:
        url = "https://gamma-api.polymarket.com/markets"
        params = {"limit": 20, "active": "true", "closed": "false"}
        if query:
            params["search"] = query
        r = requests.get(url, params=params, timeout=8)
        r.raise_for_status()
        data = r.json()
        results = []
        for m in data[:20]:
            try:
                prices = json.loads(m.get("outcomePrices", "[]"))
                yes_price = float(prices[0]) if prices else None
                no_price = float(prices[1]) if len(prices) > 1 else None
            except Exception:
                yes_price, no_price = None, None
            results.append({
                "id": f"poly_{m.get('id', '')}",
                "platform": "polymarket",
                "question": m.get("question", ""),
                "yes_price": yes_price,
                "no_price": no_price,
                "volume": m.get("volumeNum", 0) or 0,
                "liquidity": m.get("liquidityNum", 0) or 0,
                "end_date": m.get("endDate", ""),
                "url": f"https://polymarket.com/event/{m.get('slug', '')}",
            })
        return results, None
    except Exception as e:
        return [], str(e)


def fetch_manifold(query=""):
    try:
        url = "https://api.manifold.markets/v0/search-markets"
        params = {"limit": 20, "sort": "liquidity", "filter": "open"}
        if query:
            params["term"] = query
        r = requests.get(url, params=params, timeout=8)
        r.raise_for_status()
        data = r.json()
        results = []
        for m in data:
            if m.get("outcomeType") != "BINARY":
                continue
            prob = m.get("probability")
            close_ts = m.get("closeTime")
            end_date = ""
            if close_ts:
                try:
                    end_date = datetime.fromtimestamp(close_ts / 1000, tz=timezone.utc).isoformat()
                except Exception:
                    pass
            results.append({
                "id": f"mani_{m.get('id', '')}",
                "platform": "manifold",
                "question": m.get("question", ""),
                "yes_price": prob,
                "no_price": (1 - prob) if prob is not None else None,
                "volume": m.get("volume", 0) or 0,
                "liquidity": m.get("totalLiquidity", 0) or 0,
                "end_date": end_date,
                "url": m.get("url", ""),
                "note": "Play money",
            })
        return results[:20], None
    except Exception as e:
        return [], str(e)


def fetch_kalshi(query=""):
    try:
        url = "https://api.elections.kalshi.com/trade-api/v2/markets"
        params = {"limit": 20, "status": "open"}
        if query:
            params["search"] = query
        r = requests.get(url, params=params, timeout=8)
        r.raise_for_status()
        data = r.json()
        markets = data.get("markets", [])
        results = []
        for m in markets[:20]:
            yes_ask = m.get("yes_ask")
            no_ask = m.get("no_ask")
            results.append({
                "id": f"kal_{m.get('ticker', '')}",
                "platform": "kalshi",
                "question": m.get("title", ""),
                "yes_price": yes_ask / 100 if yes_ask is not None else None,
                "no_price": no_ask / 100 if no_ask is not None else None,
                "volume": m.get("volume", 0) or 0,
                "liquidity": m.get("open_interest", 0) or 0,
                "end_date": m.get("close_time", ""),
                "url": f"https://kalshi.com/markets/{m.get('ticker', '')}",
            })
        return results, None
    except Exception as e:
        return [], str(e)


# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/markets")
def api_markets():
    query = request.args.get("q", "")
    poly, poly_err = fetch_polymarket(query)
    mani, mani_err = fetch_manifold(query)
    kal, kal_err = fetch_kalshi(query)

    return jsonify({
        "markets": poly + mani + kal,
        "counts": {
            "polymarket": len(poly),
            "manifold": len(mani),
            "kalshi": len(kal),
        },
        "errors": {
            "polymarket": poly_err,
            "manifold": mani_err,
            "kalshi": kal_err,
        },
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    })


# ─────────────────────────────────────────────
# HTML DASHBOARD
# ─────────────────────────────────────────────

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>PredictScope</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=Syne:wght@400;600;800&display=swap" rel="stylesheet">
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  :root {
    --bg: #060608;
    --surface: #0c0c10;
    --border: #18181f;
    --border2: #222230;
    --text: #e8e8f0;
    --muted: #46465a;
    --poly: #00e676;
    --mani: #ffb300;
    --kal: #29b6f6;
    --arb: #ff6d00;
    --mono: 'IBM Plex Mono', monospace;
    --sans: 'Syne', sans-serif;
  }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    min-height: 100vh;
  }

  /* ── HEADER ── */
  header {
    position: sticky; top: 0; z-index: 100;
    background: rgba(6,6,8,0.92);
    backdrop-filter: blur(16px);
    border-bottom: 1px solid var(--border);
    padding: 16px 28px;
  }

  .header-top {
    display: flex; align-items: center; justify-content: space-between;
    flex-wrap: wrap; gap: 12px; margin-bottom: 14px;
  }

  .logo {
    display: flex; align-items: center; gap: 10px;
  }
  .logo-dot {
    width: 9px; height: 9px; border-radius: 50%;
    background: var(--poly);
    box-shadow: 0 0 12px var(--poly);
    animation: breathe 2.5s ease-in-out infinite;
  }
  @keyframes breathe {
    0%,100% { box-shadow: 0 0 8px var(--poly); }
    50% { box-shadow: 0 0 20px var(--poly), 0 0 40px var(--poly)44; }
  }
  .logo-name { font-size: 20px; font-weight: 800; letter-spacing: -0.5px; }
  .logo-tag { font-family: var(--mono); font-size: 10px; color: var(--muted); margin-left: 4px; }

  .platform-pills { display: flex; gap: 8px; flex-wrap: wrap; }
  .pill {
    display: flex; align-items: center; gap: 6px;
    padding: 5px 11px; border-radius: 4px;
    font-family: var(--mono); font-size: 11px;
    border: 1px solid transparent; cursor: default;
    transition: all 0.2s;
  }
  .pill-dot { width: 5px; height: 5px; border-radius: 50%; }
  .pill.ok { border-color: color-mix(in srgb, var(--c) 30%, transparent); background: color-mix(in srgb, var(--c) 8%, transparent); color: var(--c); }
  .pill.err { border-color: #ff444422; background: #ff44440a; color: #ff4444; }
  .pill.loading { border-color: var(--border2); color: var(--muted); }

  .search-row {
    display: flex; gap: 10px; flex-wrap: wrap; align-items: center;
  }
  .search-wrap { position: relative; flex: 1; min-width: 240px; }
  .search-icon { position: absolute; left: 11px; top: 50%; transform: translateY(-50%); color: var(--muted); font-size: 14px; pointer-events: none; }
  input[type=text] {
    width: 100%; padding: 9px 12px 9px 32px;
    background: var(--surface); border: 1px solid var(--border2);
    border-radius: 6px; color: var(--text); font-family: var(--mono);
    font-size: 12px; outline: none; transition: border-color 0.2s;
  }
  input[type=text]:focus { border-color: #333345; }

  .btn {
    padding: 8px 13px; border-radius: 6px; font-size: 11px;
    font-family: var(--mono); cursor: pointer; border: 1px solid var(--border2);
    background: transparent; color: var(--muted); transition: all 0.15s;
  }
  .btn:hover { color: var(--text); border-color: #333345; }
  .btn.active { border-color: color-mix(in srgb, var(--c) 40%, transparent); background: color-mix(in srgb, var(--c) 10%, transparent); color: var(--c); }
  .btn.arb-btn.active { --c: var(--arb); }

  select {
    padding: 8px 10px; border-radius: 6px; font-size: 11px;
    font-family: var(--mono); cursor: pointer; border: 1px solid var(--border2);
    background: var(--surface); color: var(--muted); outline: none;
  }

  /* ── MAIN ── */
  main { max-width: 1280px; margin: 0 auto; padding: 20px 28px 60px; }

  .stats-bar {
    display: flex; gap: 20px; margin-bottom: 18px;
    font-family: var(--mono); font-size: 11px; color: var(--muted);
    flex-wrap: wrap;
  }
  .stats-bar span { display: flex; align-items: center; gap: 5px; }

  /* ── GRID ── */
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
    gap: 10px;
  }

  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-left: 3px solid var(--c, #333);
    border-radius: 8px;
    padding: 15px 16px;
    cursor: pointer;
    transition: border-color 0.2s, background 0.2s, transform 0.15s;
    position: relative;
    overflow: hidden;
    animation: fadeUp 0.3s ease both;
  }
  @keyframes fadeUp {
    from { opacity: 0; transform: translateY(10px); }
    to   { opacity: 1; transform: translateY(0); }
  }
  .card:hover { background: #0f0f14; border-color: color-mix(in srgb, var(--c) 50%, transparent); transform: translateY(-1px); }

  .card-platform {
    font-family: var(--mono); font-size: 10px; font-weight: 600;
    letter-spacing: 1.5px; text-transform: uppercase;
    color: var(--c); opacity: 0.85; margin-bottom: 7px;
    display: flex; align-items: center; justify-content: space-between;
  }
  .arb-badge {
    font-size: 9px; padding: 2px 6px; border-radius: 3px;
    border: 1px solid var(--arb); color: var(--arb);
    background: color-mix(in srgb, var(--arb) 10%, transparent);
    letter-spacing: 1px;
  }
  .note-badge {
    font-size: 9px; padding: 2px 6px; border-radius: 3px;
    border: 1px solid #444; color: #666;
  }

  .card-question {
    font-size: 13px; color: #ccccd8; line-height: 1.45;
    margin-bottom: 13px;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
    overflow: hidden;
  }

  .prices { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 11px; }
  .price-label { font-family: var(--mono); font-size: 9px; color: var(--muted); letter-spacing: 1px; margin-bottom: 5px; }
  .price-row { display: flex; align-items: center; gap: 8px; }
  .price-bar-track { flex: 1; height: 5px; background: var(--border2); border-radius: 3px; overflow: hidden; }
  .price-bar-fill { height: 100%; border-radius: 3px; transition: width 0.5s ease; background: var(--c); box-shadow: 0 0 6px color-mix(in srgb, var(--c) 60%, transparent); }
  .price-val { font-family: var(--mono); font-size: 13px; font-weight: 600; color: var(--c); min-width: 38px; }
  .price-val.dim { color: var(--muted); font-weight: 400; }

  .card-meta {
    display: flex; gap: 14px;
    font-family: var(--mono); font-size: 10px; color: var(--muted);
  }

  /* ── EMPTY / LOADING ── */
  .center-msg {
    display: flex; flex-direction: column; align-items: center;
    justify-content: center; padding: 80px 0;
    color: var(--muted); font-family: var(--mono); font-size: 12px; gap: 14px;
  }
  .spinner {
    width: 22px; height: 22px;
    border: 2px solid var(--border2);
    border-top-color: var(--poly);
    border-radius: 50%;
    animation: spin 0.7s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  .error-bar {
    background: #ff44440c; border: 1px solid #ff444422;
    border-radius: 6px; padding: 10px 14px; margin-bottom: 16px;
    font-family: var(--mono); font-size: 11px; color: #ff6666;
  }
</style>
</head>
<body>

<header>
  <div class="header-top">
    <div class="logo">
      <div class="logo-dot"></div>
      <span class="logo-name">PredictScope</span>
      <span class="logo-tag">LOCAL · LIVE</span>
    </div>
    <div class="platform-pills" id="pillsContainer"></div>
  </div>
  <div class="search-row">
    <div class="search-wrap">
      <span class="search-icon">⌕</span>
      <input type="text" id="searchInput" placeholder="Search markets across all platforms…">
    </div>
    <button class="btn" id="btnPoly" onclick="togglePlatform('polymarket')" style="--c:var(--poly)">Polymarket</button>
    <button class="btn" id="btnMani" onclick="togglePlatform('manifold')"   style="--c:var(--mani)">Manifold</button>
    <button class="btn" id="btnKal"  onclick="togglePlatform('kalshi')"     style="--c:var(--kal)">Kalshi</button>
    <select id="sortSelect" onchange="renderMarkets()">
      <option value="volume">Sort: Volume</option>
      <option value="yes_high">Sort: YES ↑</option>
      <option value="yes_low">Sort: YES ↓</option>
      <option value="ending">Sort: Ending Soon</option>
    </select>
    <button class="btn arb-btn" id="btnArb" onclick="toggleArb()">⚡ ARB only</button>
    <button class="btn" onclick="loadMarkets()">↻ Refresh</button>
  </div>
</header>

<main>
  <div class="stats-bar" id="statsBar"></div>
  <div id="errorBar"></div>
  <div id="content"><div class="center-msg"><div class="spinner"></div><span>Fetching markets…</span></div></div>
</main>

<script>
const PLATFORMS = {
  polymarket: { name: 'Polymarket', color: 'var(--poly)' },
  manifold:   { name: 'Manifold',   color: 'var(--mani)' },
  kalshi:     { name: 'Kalshi',     color: 'var(--kal)'  },
};

let allMarkets = [];
let activePlatforms = new Set(['polymarket', 'manifold', 'kalshi']);
let showArbOnly = false;
let fetchedAt = null;
let counts = {};
let errors = {};
let searchTimeout = null;

// ── Platform toggles ──
function togglePlatform(p) {
  if (activePlatforms.has(p)) {
    if (activePlatforms.size > 1) activePlatforms.delete(p);
  } else {
    activePlatforms.add(p);
  }
  updateButtons();
  renderMarkets();
}
function toggleArb() {
  showArbOnly = !showArbOnly;
  document.getElementById('btnArb').classList.toggle('active', showArbOnly);
  renderMarkets();
}
function updateButtons() {
  ['polymarket','manifold','kalshi'].forEach(p => {
    const map = { polymarket:'btnPoly', manifold:'btnMani', kalshi:'btnKal' };
    document.getElementById(map[p]).classList.toggle('active', activePlatforms.has(p));
  });
}

// ── Fetch ──
async function loadMarkets() {
  const q = document.getElementById('searchInput').value.trim();
  document.getElementById('content').innerHTML = '<div class="center-msg"><div class="spinner"></div><span>Fetching markets…</span></div>';
  updatePills({}, {});
  try {
    const res = await fetch('/api/markets' + (q ? `?q=${encodeURIComponent(q)}` : ''));
    const data = await res.json();
    allMarkets = data.markets || [];
    counts = data.counts || {};
    errors = data.errors || {};
    fetchedAt = data.fetched_at;
    updatePills(counts, errors);
    renderMarkets();
  } catch(e) {
    document.getElementById('content').innerHTML = '<div class="center-msg"><span>Failed to fetch from local server.</span></div>';
  }
}

function updatePills(counts, errors) {
  const c = document.getElementById('pillsContainer');
  c.innerHTML = Object.entries(PLATFORMS).map(([key, p]) => {
    const err = errors[key];
    const n = counts[key] ?? '…';
    const cls = err ? 'err' : (n === '…' ? 'loading' : 'ok');
    const style = cls === 'ok' ? `style="--c:${p.color}"` : '';
    return `<div class="pill ${cls}" ${style}>
      <div class="pill-dot" style="background:${cls==='ok'?p.color:cls==='err'?'#ff4444':'#333'}"></div>
      <span>${p.name}</span>
      <span style="opacity:0.6">${err ? 'ERR' : n}</span>
    </div>`;
  }).join('');
}

// ── ARB detection ──
function detectArb(markets) {
  const map = {};
  markets.forEach(m => {
    const key = m.question.slice(0,50).toLowerCase().replace(/[^a-z0-9]/g,'');
    if (!map[key]) map[key] = [];
    map[key].push(m);
  });
  const arbIds = new Set();
  Object.values(map).forEach(group => {
    if (group.length < 2) return;
    const prices = group.map(m => m.yes_price).filter(x => x !== null && x !== undefined);
    if (prices.length > 1 && Math.max(...prices) - Math.min(...prices) > 0.05)
      group.forEach(m => arbIds.add(m.id));
  });
  return arbIds;
}

// ── Render ──
function renderMarkets() {
  const sort = document.getElementById('sortSelect').value;
  const arbIds = detectArb(allMarkets);
  const errBar = document.getElementById('errorBar');
  const errs = Object.entries(errors).filter(([,v]) => v);
  errBar.innerHTML = errs.length
    ? `<div class="error-bar">⚠ Could not reach: ${errs.map(([k])=>PLATFORMS[k].name).join(', ')} — check your internet connection.</div>`
    : '';

  let markets = allMarkets
    .filter(m => activePlatforms.has(m.platform))
    .filter(m => !showArbOnly || arbIds.has(m.id));

  if (sort === 'volume')   markets.sort((a,b) => (b.volume||0)-(a.volume||0));
  if (sort === 'yes_high') markets.sort((a,b) => (b.yes_price||0)-(a.yes_price||0));
  if (sort === 'yes_low')  markets.sort((a,b) => (a.yes_price||0)-(b.yes_price||0));
  if (sort === 'ending')   markets.sort((a,b) => new Date(a.end_date||'9999')-new Date(b.end_date||'9999'));

  const stats = document.getElementById('statsBar');
  const time = fetchedAt ? new Date(fetchedAt).toLocaleTimeString('en-GB') : '';
  stats.innerHTML = `
    <span>${markets.length} markets</span>
    <span>·</span>
    <span style="color:${arbIds.size?'var(--arb)':'inherit'}">${arbIds.size} ARB opportunities</span>
    <span>·</span>
    <span>Updated ${time}</span>
  `;

  if (!markets.length) {
    document.getElementById('content').innerHTML = '<div class="center-msg"><span>No markets found.</span></div>';
    return;
  }

  const fmtVol = v => v > 1e6 ? `$${(v/1e6).toFixed(1)}M` : v > 1e3 ? `$${(v/1e3).toFixed(0)}K` : `$${Math.round(v||0)}`;
  const fmtDate = d => { try { return new Date(d).toLocaleDateString('en-GB',{day:'numeric',month:'short'}); } catch{return '';} };

  document.getElementById('content').innerHTML = `<div class="grid">${markets.map((m,i) => {
    const color = { polymarket:'var(--poly)', manifold:'var(--mani)', kalshi:'var(--kal)' }[m.platform] || '#888';
    const pct = v => v !== null && v !== undefined ? Math.round(v*100) : null;
    const yp = pct(m.yes_price), np = pct(m.no_price);
    const isArb = arbIds.has(m.id);
    const delay = Math.min(i * 30, 400);

    return `<div class="card" style="--c:${color};animation-delay:${delay}ms" onclick="window.open('${m.url}','_blank')">
      <div class="card-platform">
        <span>${PLATFORMS[m.platform]?.name || m.platform}</span>
        <span>
          ${isArb ? '<span class="arb-badge">ARB</span>' : ''}
          ${m.note ? `<span class="note-badge">${m.note}</span>` : ''}
        </span>
      </div>
      <div class="card-question">${m.question}</div>
      <div class="prices">
        <div>
          <div class="price-label">YES</div>
          <div class="price-row">
            <div class="price-bar-track"><div class="price-bar-fill" style="width:${yp||0}%"></div></div>
            <span class="price-val ${yp===null?'dim':''}">${yp!==null ? yp+'%' : 'N/A'}</span>
          </div>
        </div>
        <div>
          <div class="price-label">NO</div>
          <div class="price-row">
            <div class="price-bar-track"><div class="price-bar-fill" style="width:${np||0}%"></div></div>
            <span class="price-val ${np===null?'dim':''}">${np!==null ? np+'%' : 'N/A'}</span>
          </div>
        </div>
      </div>
      <div class="card-meta">
        <span>VOL ${fmtVol(m.volume)}</span>
        ${m.end_date ? `<span>ENDS ${fmtDate(m.end_date)}</span>` : ''}
      </div>
    </div>`;
  }).join('')}</div>`;
}

// ── Search with debounce ──
document.getElementById('searchInput').addEventListener('input', () => {
  clearTimeout(searchTimeout);
  searchTimeout = setTimeout(loadMarkets, 450);
});

// ── Init ──
updateButtons();
loadMarkets();
</script>
</body>
</html>
"""

# ─────────────────────────────────────────────
# ENTRYPOINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    # Local dev: auto-open browser
    if port == 5000:
        import webbrowser
        print("\n" + "─" * 50)
        print("  PredictScope — Prediction Market Aggregator")
        print("─" * 50)
        print(f"  Starting server at http://localhost:{port}")
        print("  Press Ctrl+C to stop")
        print("─" * 50 + "\n")
        def open_browser():
            time.sleep(1.2)
            webbrowser.open(f"http://localhost:{port}")
        threading.Thread(target=open_browser, daemon=True).start()
    app.run(host="0.0.0.0", port=port, debug=False)
