"""Live SSE Spectator Server (127.0.0.1, zero-reload delta streaming, zero external packages)."""

from __future__ import annotations

import html
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from .ledger import SessionLedger


def render_spectator_html(ledger: SessionLedger, live: bool = True) -> str:
    """Render live SSE spectator UI (or static standalone snapshot when live=False)."""
    meta = ledger.metadata()
    title = html.escape(str(meta.get("title", "Divan-i Humayun")))
    topic = html.escape(str(meta.get("topic", "Imperial Council Session")))
    initial_events = json.dumps(ledger.events(), ensure_ascii=False)
    live_js = "true" if live else "false"
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Live Chamber</title>
<style>
  :root {{
    --bg:#07090E; --panel:#10141F; --border:#23293B; --ink:#EEE7DA; --muted:#959086;
    --crimson:#C93026; --emerald:#10B981; --gold:#D4B475;
    --serif: Georgia, serif; --mono: ui-monospace, SFMono-Regular, Menlo, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
  }}
  [data-theme="light"] {{
    --bg:#F3EBDC; --panel:#FAF6ED; --border:#D5C8B0; --ink:#1B1612; --muted:#665B4E;
    --crimson:#B0180E; --emerald:#047857; --gold:#8C6A2E;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font-family:var(--sans); }}
  .topbar {{
    position: sticky; top:0; z-index:20; display:flex; flex-wrap:wrap; align-items:center; gap:12px;
    padding:12px 24px; background:var(--panel); border-bottom:1px solid var(--border);
  }}
  .dot {{ width:10px; height:10px; border-radius:50%; background:var(--emerald); box-shadow:0 0 12px var(--emerald); animation:pulse 1.6s infinite; }}
  @keyframes pulse {{ 0%,100%{{opacity:1;transform:scale(1)}} 50%{{opacity:.35;transform:scale(.82)}} }}
  .brand {{ font-family:var(--serif); font-size:1.1rem; font-weight:600; }}
  .status {{ font-family:var(--mono); font-size:.78rem; color:var(--muted); }}
  .actions {{ margin-left:auto; display:flex; gap:8px; }}
  button {{
    font-family:var(--mono); font-size:.76rem; padding:6px 10px; border-radius:6px; cursor:pointer;
    border:1px solid var(--border); background:var(--bg); color:var(--ink);
  }}
  main {{ max-width:900px; margin:24px auto 90px; padding:0 18px; }}
  h1 {{ font-family:var(--serif); font-size:1.75rem; font-weight:500; margin:0 0 16px; }}
  h2.rnd {{ font-family:var(--mono); font-size:.82rem; color:var(--gold); text-transform:uppercase; letter-spacing:.12em; margin:24px 0 12px; border-bottom:1px solid var(--border); padding-bottom:6px; }}
  .card {{
    background:var(--panel); border:1px solid var(--border); border-left:4px solid var(--accent,#888);
    border-radius:8px; padding:14px 18px; margin-bottom:12px;
  }}
  .meta {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-family:var(--mono); font-size:.75rem; color:var(--muted); margin-bottom:8px; }}
  .meta b {{ color:var(--ink); font-size:.84rem; }}
  .flag {{ padding:2px 6px; border-radius:4px; background:rgba(201,48,38,.16); color:var(--crimson); border:1px solid var(--crimson); font-size:.68rem; }}
  .body {{ font-size:.93rem; line-height:1.58; white-space:pre-wrap; }}
  .interject {{
    position:fixed; bottom:0; left:0; right:0; background:var(--panel); border-top:1px solid var(--border);
    padding:10px 24px; display:flex; gap:10px; justify-content:center;
  }}
  .interject input {{
    width:min(680px,70vw); padding:8px 12px; border-radius:6px; border:1px solid var(--border);
    background:var(--bg); color:var(--ink); font-family:var(--sans);
  }}
  .interject button {{ background:var(--crimson); border-color:var(--crimson); color:#fff; font-weight:700; }}
</style>
</head>
<body>
<div class="topbar">
  <span class="dot" id="dot"></span>
  <span class="brand">{title}</span>
  <span class="status" id="status">Standing by...</span>
  <div class="actions">
    <button type="button" id="themeBtn">Ahar / Obsidian</button>
  </div>
</div>
<main>
  <h1>{topic}</h1>
  <div id="feed"></div>
</main>
<form class="interject" id="sayForm">
  <input id="sayInput" placeholder="Moderator interjection (press Enter to inject into council ledger)..." autocomplete="off">
  <button type="submit">Interject</button>
</form>
<script>
(function() {{
  const LIVE = {live_js};
  const feed = document.getElementById('feed');
  const statusEl = document.getElementById('status');
  const seen = new Set();
  function esc(s) {{ return String(s||'').replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c])); }}
  function renderEvent(ev) {{
    if (!ev || seen.has(ev.entry_hash)) return;
    seen.add(ev.entry_hash);
    const d = ev.data || {{}};
    if (ev.type === 'round_start') {{
      const h = document.createElement('h2'); h.className = 'rnd'; h.textContent = 'Round ' + (d.round || 1);
      feed.appendChild(h);
    }} else if (ev.type === 'speech') {{
      const card = document.createElement('div'); card.className = 'card';
      card.style.setProperty('--accent', d.color || '#B0180E');
      const flags = (d.flags || []).map(f => '<span class="flag">' + esc(f) + '</span>').join('');
      card.innerHTML = '<div class="meta"><b>' + esc(d.speaker) + '</b><span>' + esc(d.model) + ' · ' + esc(d.role) + '</span><span>' + (d.latency_ms||0) + ' ms</span>' + flags + '</div><div class="body">' + esc(d.text) + '</div>';
      feed.appendChild(card);
    }} else if (ev.type === 'speaker_muted') {{
      const card = document.createElement('div'); card.className = 'card';
      card.innerHTML = '<div class="meta"><b>' + esc(d.speaker) + '</b><span class="flag">MUTED</span></div><div class="body">' + esc(d.reason) + '</div>';
      feed.appendChild(card);
    }} else if (ev.type === 'moderator_note') {{
      const card = document.createElement('div'); card.className = 'card';
      card.style.setProperty('--accent', '#D4B475');
      card.innerHTML = '<div class="meta"><b>Moderator</b><span>' + esc(ev.ts) + '</span></div><div class="body">' + esc(d.text) + '</div>';
      feed.appendChild(card);
    }}
  }}
  const initial = {initial_events};
  initial.forEach(renderEvent);
  document.getElementById('themeBtn').addEventListener('click', () => {{
    const cur = document.documentElement.getAttribute('data-theme');
    document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
  }});
  if (!LIVE) {{
    document.getElementById('sayForm').style.display = 'none';
    statusEl.textContent = 'Static snapshot · ' + seen.size + ' ledger events';
    return;
  }}
  const es = new EventSource('/events');
  es.addEventListener('ledger', e => {{ renderEvent(JSON.parse(e.data)); }});
  es.addEventListener('state', e => {{
    const st = JSON.parse(e.data);
    const act = Object.keys(st.active_speakers || {{}});
    statusEl.textContent = act.length ? ('Deliberating: ' + act.join(', ')) : ('Idle · ' + seen.size + ' events');
  }});
  document.getElementById('sayForm').addEventListener('submit', async e => {{
    e.preventDefault();
    const inp = document.getElementById('sayInput');
    const txt = inp.value.trim(); if (!txt) return;
    inp.value = '';
    await fetch('/say', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify({{text: txt}}) }});
  }});
}})();
</script>
</body>
</html>
"""


def create_spectator_server(ledger: SessionLedger, host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    """Create a local-only SSE HTTP server streaming ledger events in real time."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path in {"/", "/index.html"}:
                body = render_spectator_html(ledger, live=True).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/health":
                body = json.dumps({"ok": True, "events": len(ledger.events())}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                sent = 0
                try:
                    for _ in range(1800):  # 30-min cap per connection; EventSource auto-reconnects
                        evs = ledger.events()
                        while sent < len(evs):
                            chunk = f"event: ledger\ndata: {json.dumps(evs[sent], ensure_ascii=False)}\n\n"
                            self.wfile.write(chunk.encode("utf-8"))
                            sent += 1
                        st = ledger.get_live_state()
                        self.wfile.write(f"event: state\ndata: {json.dumps(st, ensure_ascii=False)}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        time.sleep(1.0)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return
                return

            self.send_error(404, "Not found")

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/say":
                self.send_error(404, "Not found")
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(min(length, 32768)).decode("utf-8", errors="replace")
            try:
                data: Dict[str, Any] = json.loads(raw)
                txt = str(data.get("text") or "").strip()
            except Exception:
                txt = ""
            if not txt:
                self.send_error(400, "Empty text")
                return
            ledger.append("moderator_note", {"text": txt})
            body = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((host, port), Handler)
