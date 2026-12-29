"""Live SSE Spectator Server (127.0.0.1, zero-reload delta streaming, zero external packages)."""

from __future__ import annotations

import html
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict

from .ledger import SessionLedger

_INK_DROP_SVG = (
    '<svg class="ink-drop" viewBox="0 0 100 89.3" aria-hidden="true">'
    '<path d="M100.0 36.8 42.1 0.0 0.0 52.5 57.9 89.3Z"/>'
    "</svg>"
)


def render_spectator_html(ledger: SessionLedger, live: bool = True) -> str:
    """Render live SSE spectator UI in Emanet Single-Ink (Ahar / Gece)."""
    meta = ledger.metadata()
    title = html.escape(str(meta.get("title", "Divan-i Humayun")).rstrip("."))
    topic = html.escape(str(meta.get("topic", "Imperial Council Session")).rstrip("."))
    initial_events = json.dumps(ledger.events(), ensure_ascii=False)
    live_js = "true" if live else "false"
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Live Chamber</title>
<style>
  :root {{
    --bg:#EEE4CE; --panel:#F7F0E0; --rule:rgba(33,27,22,0.18); --ink:#211B16;
    --soluk:#54473D; --surh:#B0180E;
    --serif: 'EB Garamond', Georgia, 'Iowan Old Style', serif;
  }}
  [data-theme="dark"] {{
    --bg:#090A0D; --panel:#111216; --rule:rgba(244,239,227,0.16); --ink:#F4EFE3;
    --soluk:rgba(244,239,227,0.70); --surh:#D92B1C;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin:0; background:var(--bg); color:var(--ink);
    font-family:var(--serif); font-size:18px; line-height:1.55;
    font-variant-numeric: lining-nums;
  }}
  .topbar {{
    position: sticky; top:0; z-index:20; display:flex; flex-wrap:wrap; align-items:center; gap:14px;
    padding:14px 28px; background:var(--panel); border-bottom:1px solid var(--rule);
  }}
  .ink-drop {{
    display:inline-block; width:.22em; height:.20em; margin-left:.08em; fill:var(--surh);
    vertical-align:baseline;
  }}
  .pulse-drop {{ width:10px; height:9px; fill:var(--surh); animation:pulse 2.2s ease-in-out infinite; }}
  @keyframes pulse {{ 0%,100%{{opacity:1}} 50%{{opacity:.28}} }}
  .brand {{ font-size:1.25rem; font-weight:500; letter-spacing:-0.015em; }}
  .status {{ font-style:italic; font-size:.95rem; color:var(--soluk); }}
  .actions {{ margin-left:auto; display:flex; gap:8px; }}
  button {{
    font-family:var(--serif); font-size:.95rem; padding:6px 14px; cursor:pointer;
    border:1px solid var(--rule); background:transparent; color:var(--ink);
  }}
  main {{ max-width:860px; margin:34px auto 110px; padding:0 24px; }}
  h1 {{ font-size:2.1rem; font-weight:500; letter-spacing:-0.02em; margin:0 0 22px; line-height:1.12; }}
  h2.rnd {{
    font-size:1.05rem; font-style:italic; font-weight:400; color:var(--soluk);
    margin:28px 0 12px; padding-bottom:6px; border-bottom:1px solid var(--rule);
  }}
  .card {{
    padding:16px 0; margin-bottom:6px; border-bottom:1px solid var(--rule);
  }}
  .card.flagged {{ padding-left:16px; border-left:2px solid var(--surh); }}
  .meta {{
    display:flex; flex-wrap:wrap; gap:10px; align-items:baseline;
    font-size:.92rem; color:var(--soluk); margin-bottom:6px;
  }}
  .meta b {{ color:var(--ink); font-size:1.05rem; font-weight:600; }}
  .flag {{ color:var(--surh); font-weight:600; font-style:italic; }}
  .body {{ font-size:1.02rem; line-height:1.58; white-space:pre-wrap; }}
  .interject {{
    position:fixed; bottom:0; left:0; right:0; background:var(--panel); border-top:1px solid var(--rule);
    padding:12px 24px; display:flex; gap:10px; justify-content:center;
  }}
  .interject input {{
    width:min(680px,70vw); padding:8px 12px; border:1px solid var(--rule);
    background:var(--bg); color:var(--ink); font-family:var(--serif); font-size:1rem;
  }}
  .interject button {{ background:var(--ink); border-color:var(--ink); color:var(--bg); font-weight:500; }}
</style>
</head>
<body>
<div class="topbar">
  <svg class="pulse-drop" viewBox="0 0 100 89.3" aria-hidden="true"><path d="M100.0 36.8 42.1 0.0 0.0 52.5 57.9 89.3Z"/></svg>
  <span class="brand">{title}</span>
  <span class="status" id="status">Standing by...</span>
  <div class="actions">
    <button type="button" id="themeBtn">Ahar / Gece</button>
  </div>
</div>
<main>
  <h1>{topic}{_INK_DROP_SVG}</h1>
  <div id="feed"></div>
</main>
<form class="interject" id="sayForm">
  <input id="sayInput" placeholder="Moderator interjection (press Enter to record in ledger)..." autocomplete="off">
  <button type="submit">Record</button>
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
      const hasFlags = (d.flags || []).length > 0;
      const card = document.createElement('div'); card.className = hasFlags ? 'card flagged' : 'card';
      const flags = (d.flags || []).map(f => '<span class="flag">&#9670; ' + esc(f) + '</span>').join('');
      card.innerHTML = '<div class="meta"><b>' + esc(d.speaker) + '</b><span>' + esc(d.model) + ' · ' + esc(d.role) + '</span><span>' + (d.latency_ms||0) + ' ms</span>' + flags + '</div><div class="body">' + esc(d.text) + '</div>';
      feed.appendChild(card);
    }} else if (ev.type === 'speaker_muted') {{
      const card = document.createElement('div'); card.className = 'card flagged';
      card.innerHTML = '<div class="meta"><b>' + esc(d.speaker) + '</b><span class="flag">&#9670; MUTED</span></div><div class="body">' + esc(d.reason) + '</div>';
      feed.appendChild(card);
    }} else if (ev.type === 'moderator_note') {{
      const card = document.createElement('div'); card.className = 'card';
      card.innerHTML = '<div class="meta"><b>Moderator</b><em>' + esc(ev.ts) + '</em></div><div class="body">' + esc(d.text) + '</div>';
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
