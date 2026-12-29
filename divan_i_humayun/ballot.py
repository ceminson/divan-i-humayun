"""Single-file offline Interactive Decision Ballot HTML generator (zero external CDN)."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ledger import SessionLedger


def _render_md_inline(text: str) -> str:
    esc = html.escape(text)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = esc.replace("\n", "<br>")
    return esc


def render_ballot_html(ledger: SessionLedger, verdict: Optional[Dict[str, Any]] = None) -> str:
    """Build a self-contained Obsidian/Ahar interactive HTML decision ballot with localStorage."""
    meta = ledger.metadata()
    if verdict is None:
        v_events = [e["data"] for e in ledger.events() if e["type"] == "verdict"]
        verdict = v_events[-1] if v_events else {}

    ok_chain, event_count, _ = ledger.verify_chain()
    proposals: List[Dict[str, Any]] = list(verdict.get("proposals", []))
    topic = str(meta.get("topic", "Imperial Council Deliberation"))
    title = str(meta.get("title", "Divan-i Humayun"))
    protocol = str(meta.get("protocol", "golden_idea"))
    storage_key = f"divan_ballot_{ledger.session_dir.name}"

    toc_items = []
    cards = []
    for rank, p in enumerate(proposals, 1):
        pid = html.escape(str(p.get("id", f"D-{rank:02d}")))
        ptitle = html.escape(str(p.get("title", "")))
        seat = html.escape(str(p.get("seat", "")))
        speaker = html.escape(str(p.get("speaker", "")))
        model = html.escape(str(p.get("model", "")))
        color = html.escape(str(p.get("color", "#B0180E")))
        score = int(p.get("total_score", 0))
        rubric = p.get("rubric") or {}
        penalties = p.get("penalties") or []
        checks = p.get("disk_checks") or []
        rnd = int(p.get("round", 1))

        toc_items.append(
            f'<a class="toc-link" href="#card-{pid}">'
            f'<span class="toc-id">{pid}</span>'
            f'<span class="toc-score">{score}/30</span>'
            f'<span class="toc-title">{ptitle[:46]}</span></a>'
        )

        pills = []
        for ck in checks:
            ref = html.escape(str(ck.get("ref", "")))
            st = str(ck.get("status", ""))
            if st == "VERIFIED_ON_DISK":
                pills.append(f'<span class="pill pill-ok">DISK VERIFIED · {ref}</span>')
            elif st == "REFUTED_MISSING_PATH":
                pills.append(f'<span class="pill pill-meta">REFUTED FAKE PATH · {ref}</span>')
            elif st == "OUTPUT_ARTIFACT":
                pills.append(f'<span class="pill pill-meta">OUTPUT ARTIFACT · {ref}</span>')
            else:
                pills.append(f'<span class="pill pill-fail">HALLUCINATED PATH · {ref}</span>')
        for pen in penalties:
            pills.append(f'<span class="pill pill-warn">{html.escape(str(pen))}</span>')
        if p.get("has_kill_criterion"):
            pills.append('<span class="pill pill-meta">KILL CRITERION SET</span>')

        pill_html = "".join(pills) if pills else '<span class="pill pill-meta">NO FILE PATHS CITED</span>'
        raw_excerpt = str(p.get("excerpt", "")).strip()
        ex_lines = raw_excerpt.splitlines()
        if len(ex_lines) > 1 and re.sub(r"[#*_`]+", "", ex_lines[0]).strip() == str(p.get("title", "")).strip():
            raw_excerpt = "\n".join(ex_lines[1:]).strip()
        body_html = _render_md_inline(raw_excerpt)
        score_cls = "score-high" if score >= 24 else ("score-mid" if score >= 16 else "score-low")

        cards.append(
            f"""
            <article class="card" id="card-{pid}" data-id="{pid}" style="--accent:{color}">
              <div class="card-top">
                <label class="pick">
                  <input type="checkbox" class="pick-box" data-id="{pid}" data-title="{ptitle}" data-score="{score}" data-speaker="{speaker}">
                  <span class="pick-mark"></span>
                  <span class="card-id">#{rank} · {pid}</span>
                </label>
                <span class="seat-tag">{seat} · {speaker} ({model}) · R{rnd}</span>
                <span class="score-badge {score_cls}">{score} / 30</span>
              </div>
              <h3 class="card-title">{ptitle}</h3>
              <div class="pill-row">{pill_html}</div>
              <div class="card-body">{body_html}</div>
              <div class="rubric-bar">
                <span>Impact <b>{rubric.get('impact_10', 0)}/10</b></span>
                <span>Feasibility <b>{rubric.get('feasibility_5', 0)}/5</b></span>
                <span>Risk <b>{rubric.get('risk_5', 0)}/5</b></span>
                <span>Metric <b>{rubric.get('measurability_5', 0)}/5</b></span>
                <span>Disk <b>{rubric.get('grounding_5', 0)}/5</b></span>
                <span>Penalty <b>-{rubric.get('penalty', 0)}</b></span>
              </div>
            </article>
            """
        )

    carryover = verdict.get("carryover_diff") or {}
    carry_html = ""
    if carryover.get("has_previous") and carryover.get("items"):
        rows = []
        for item in carryover["items"]:
            st = html.escape(str(item.get("status", "")))
            cls = "pill-ok" if st == "ADDRESSED" else "pill-fail"
            rows.append(
                f"<tr><td><code>{html.escape(str(item.get('id','')))}</code></td>"
                f"<td>{html.escape(str(item.get('title','')))}</td>"
                f"<td>{item.get('prev_score',0)}/30</td>"
                f"<td><span class='pill {cls}'>{st}</span></td></tr>"
            )
        carry_html = (
            '<section class="carryover" id="carryover"><h2>Cross-Session Accountability Diff '
            f'(vs {html.escape(str(carryover.get("prev_session","")))})</h2>'
            "<table><thead><tr><th>ID</th><th>Previous Proposal</th><th>Prev Score</th><th>Status</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></section>"
        )

    bias_banner = ""
    if verdict.get("same_family_bias_warning"):
        bias_banner = (
            '<div class="bias-alert">SAME-FAMILY BIAS WARNING: The blind judge shares a vendor family '
            "with the #1 ranked councilor. Inspect scores carefully.</div>"
        )

    chain_label = f"SHA-256 CHAIN VERIFIED ({event_count} events)" if ok_chain else "CHAIN INTEGRITY WARNING"
    verified_total = int(verdict.get("total_verified_paths", 0))
    halluc_total = int(verdict.get("total_hallucinated_paths", 0))
    storage_json = json.dumps(storage_key)

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · Imperial Decision Ballot</title>
<style>
  :root {{
    --bg: #080A0F; --surface: #10131C; --surface2: #161A26; --border: #232838;
    --ink: #EDE7DC; --muted: #9A958A; --crimson: #C93026; --emerald: #10B981;
    --amber: #D97706; --gold: #D4B475;
    --serif: Georgia, "Iowan Old Style", "Palatino Linotype", serif;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}
  [data-theme="light"] {{
    --bg: #F3EBDC; --surface: #FAF6ED; --surface2: #EEE4CE; --border: #D5C8B0;
    --ink: #1B1612; --muted: #665B4E; --crimson: #B0180E; --emerald: #047857;
    --amber: #B45309; --gold: #8C6A2E;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--bg); color: var(--ink); font-family: var(--sans); line-height: 1.55; }}
  .layout {{ display: grid; grid-template-columns: 280px 1fr; min-height: 100vh; }}
  aside {{
    position: sticky; top: 0; height: 100vh; overflow-y: auto; padding: 24px 18px;
    background: var(--surface); border-right: 1px solid var(--border);
  }}
  .brand {{ font-family: var(--serif); font-size: 1.25rem; letter-spacing: .04em; margin: 0 0 4px; }}
  .sub {{ font-family: var(--mono); font-size: .72rem; color: var(--muted); text-transform: uppercase; letter-spacing: .09em; }}
  .toc {{ margin-top: 18px; display: flex; flex-direction: column; gap: 6px; }}
  .toc-link {{
    display: grid; grid-template-columns: auto auto 1fr; gap: 8px; align-items: center;
    padding: 8px 10px; border-radius: 6px; text-decoration: none; color: var(--ink);
    background: var(--surface2); border: 1px solid transparent; font-size: .8rem;
  }}
  .toc-link:hover {{ border-color: var(--crimson); }}
  .toc-id {{ font-family: var(--mono); color: var(--gold); font-weight: 600; }}
  .toc-score {{ font-family: var(--mono); font-size: .74rem; color: var(--muted); }}
  .toc-title {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  main {{ padding: 28px 36px 96px; max-width: 980px; }}
  header.hero {{
    padding-bottom: 20px; border-bottom: 1px solid var(--border); margin-bottom: 24px;
  }}
  .eyebrow {{ font-family: var(--mono); font-size: .74rem; color: var(--crimson); letter-spacing: .12em; text-transform: uppercase; }}
  h1 {{ font-family: var(--serif); font-size: 2rem; font-weight: 500; margin: 6px 0 10px; line-height: 1.2; }}
  .kpis {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }}
  .kpi {{
    font-family: var(--mono); font-size: .75rem; padding: 6px 10px; border-radius: 5px;
    background: var(--surface); border: 1px solid var(--border); color: var(--muted);
  }}
  .kpi b {{ color: var(--ink); }}
  .kpi-ok b {{ color: var(--emerald); }}
  .kpi-fail b {{ color: var(--crimson); }}
  .bias-alert {{
    margin: 0 0 18px; padding: 12px 16px; border-radius: 6px; font-family: var(--mono); font-size: .8rem;
    background: rgba(201,48,38,.14); border: 1px solid var(--crimson); color: var(--ink);
  }}
  .card {{
    background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--accent);
    border-radius: 8px; padding: 18px 20px; margin-bottom: 16px; scroll-margin-top: 24px;
    transition: border-color .15s ease, transform .15s ease;
  }}
  .card.selected {{ border-color: var(--emerald); box-shadow: 0 0 0 1px var(--emerald); }}
  .card-top {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 10px; }}
  .pick {{ display: inline-flex; align-items: center; gap: 8px; cursor: pointer; font-family: var(--mono); font-size: .82rem; font-weight: 700; }}
  .pick input {{ width: 17px; height: 17px; accent-color: var(--emerald); cursor: pointer; }}
  .seat-tag {{ font-family: var(--mono); font-size: .74rem; color: var(--muted); }}
  .score-badge {{
    margin-left: auto; font-family: var(--mono); font-weight: 700; font-size: .85rem;
    padding: 4px 10px; border-radius: 999px;
  }}
  .score-high {{ background: rgba(16,185,129,.16); color: var(--emerald); border: 1px solid var(--emerald); }}
  .score-mid {{ background: rgba(217,119,6,.16); color: var(--amber); border: 1px solid var(--amber); }}
  .score-low {{ background: rgba(201,48,38,.16); color: var(--crimson); border: 1px solid var(--crimson); }}
  .card-title {{ font-family: var(--serif); font-size: 1.18rem; margin: 0 0 10px; font-weight: 600; }}
  .pill-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }}
  .pill {{ font-family: var(--mono); font-size: .7rem; padding: 3px 8px; border-radius: 4px; border: 1px solid var(--border); }}
  .pill-ok {{ background: rgba(16,185,129,.12); border-color: var(--emerald); color: var(--emerald); }}
  .pill-fail {{ background: rgba(201,48,38,.15); border-color: var(--crimson); color: var(--crimson); font-weight: 700; }}
  .pill-warn {{ background: rgba(217,119,6,.14); border-color: var(--amber); color: var(--amber); }}
  .pill-meta {{ background: var(--surface2); color: var(--muted); }}
  .card-body {{ font-size: .92rem; color: var(--ink); }}
  .card-body code {{ font-family: var(--mono); font-size: .82rem; background: var(--surface2); padding: 1px 5px; border-radius: 4px; }}
  .rubric-bar {{
    display: flex; flex-wrap: wrap; gap: 14px; margin-top: 14px; padding-top: 10px;
    border-top: 1px dashed var(--border); font-family: var(--mono); font-size: .73rem; color: var(--muted);
  }}
  .rubric-bar b {{ color: var(--ink); }}
  .dock {{
    position: fixed; bottom: 18px; right: 24px; display: flex; align-items: center; gap: 10px;
    background: var(--surface); border: 1px solid var(--border); padding: 10px 14px; border-radius: 10px;
    box-shadow: 0 14px 40px rgba(0,0,0,.45); z-index: 50;
  }}
  .dock button {{
    font-family: var(--mono); font-size: .78rem; padding: 8px 12px; border-radius: 6px; cursor: pointer;
    border: 1px solid var(--border); background: var(--surface2); color: var(--ink);
  }}
  .dock button.primary {{ background: var(--crimson); border-color: var(--crimson); color: #fff; font-weight: 700; }}
  .dock .count {{ font-family: var(--mono); font-size: .8rem; color: var(--gold); padding-right: 4px; }}
  .carryover {{ margin-top: 28px; }}
  .carryover table {{ width: 100%; border-collapse: collapse; font-size: .84rem; }}
  .carryover th, .carryover td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }}
  @media (max-width: 860px) {{ .layout {{ grid-template-columns: 1fr; }} aside {{ position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--border); }} main {{ padding: 20px 16px 96px; }} }}
  @media print {{
    aside, .dock {{ display: none !important; }}
    .layout {{ display: block; }}
    body {{ background: #fff; color: #111; }}
    .card {{ break-inside: avoid; border: 1px solid #bbb; }}
  }}
</style>
</head>
<body>
<div class="layout">
  <aside>
    <p class="brand">{html.escape(title)}</p>
    <div class="sub">Imperial Decision Ballot</div>
    <nav class="toc">{''.join(toc_items)}</nav>
  </aside>
  <main>
    <header class="hero">
      <div class="eyebrow">DIVAN-I HUMAYUN · PROTOCOL: {html.escape(protocol)}</div>
      <h1>{html.escape(topic)}</h1>
      <div class="kpis">
        <span class="kpi">Proposals: <b>{len(proposals)}</b></span>
        <span class="kpi kpi-ok">Disk Verified: <b>{verified_total}</b></span>
        <span class="kpi kpi-fail">Hallucinations Caught: <b>{halluc_total}</b></span>
        <span class="kpi">{html.escape(chain_label)}</span>
      </div>
    </header>
    {bias_banner}
    {''.join(cards)}
    {carry_html}
  </main>
</div>
<div class="dock">
  <span class="count" id="selCount">0 / {len(proposals)} selected</span>
  <button type="button" id="themeBtn">Ahar / Obsidian</button>
  <button type="button" class="primary" id="copyBtn">Copy Selected Markdown</button>
</div>
<script>
(function() {{
  const KEY = {storage_json};
  const boxes = Array.from(document.querySelectorAll('.pick-box'));
  const countEl = document.getElementById('selCount');
  let saved = {{}};
  try {{ saved = JSON.parse(localStorage.getItem(KEY) || '{{}}'); }} catch (e) {{}}
  function sync() {{
    let n = 0;
    boxes.forEach(b => {{
      const on = Boolean(b.checked);
      if (on) n++;
      const card = b.closest('.card');
      if (card) card.classList.toggle('selected', on);
      saved[b.dataset.id] = on;
    }});
    countEl.textContent = n + ' / ' + boxes.length + ' selected';
    try {{ localStorage.setItem(KEY, JSON.stringify(saved)); }} catch (e) {{}}
  }}
  boxes.forEach(b => {{
    if (saved[b.dataset.id]) b.checked = true;
    b.addEventListener('change', sync);
  }});
  sync();
  document.getElementById('themeBtn').addEventListener('click', () => {{
    const cur = document.documentElement.getAttribute('data-theme');
    document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
  }});
  document.getElementById('copyBtn').addEventListener('click', () => {{
    const picked = boxes.filter(b => b.checked);
    const md = picked.length
      ? '# Approved Divan Decisions\\n\\n' + picked.map(b =>
          '- [x] **' + b.dataset.id + '** (' + b.dataset.score + '/30 · ' + b.dataset.speaker + '): ' + b.dataset.title
        ).join('\\n')
      : '# Approved Divan Decisions\\n\\n(No proposals selected yet.)';
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(md).then(() => flash()).catch(() => fallbackCopy(md));
    }} else {{
      fallbackCopy(md);
    }}
  }});
  function fallbackCopy(txt) {{
    const ta = document.createElement('textarea');
    ta.value = txt; document.body.appendChild(ta); ta.select();
    try {{ document.execCommand('copy'); }} catch (e) {{}}
    document.body.removeChild(ta); flash();
  }}
  function flash() {{
    const btn = document.getElementById('copyBtn');
    const old = btn.textContent; btn.textContent = 'Copied!';
    setTimeout(() => {{ btn.textContent = old; }}, 1400);
  }}
}})();
</script>
</body>
</html>
"""


def write_ballot(ledger: SessionLedger, out_path: Optional[Path] = None, verdict: Optional[Dict[str, Any]] = None) -> Path:
    target = Path(out_path) if out_path else (ledger.session_dir / "ballot.html")
    target.write_text(render_ballot_html(ledger, verdict), encoding="utf-8")
    return target
