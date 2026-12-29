"""Single-file offline Interactive Decision Ballot HTML generator (zero external CDN)."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ledger import SessionLedger

# Single vermilion calligraphy diamond drop (et.NK geometry)
_INK_DROP_SVG = (
    '<svg class="ink-drop" viewBox="0 0 100 89.3" aria-hidden="true">'
    '<path d="M100.0 36.8 42.1 0.0 0.0 52.5 57.9 89.3Z"/>'
    "</svg>"
)

# Tapered reed-pen brush divider (organic varying stroke, zero ruler lines)
_BRUSH_DIVIDER_SVG = (
    '<svg class="brush-rule" viewBox="0 0 1000 10" preserveAspectRatio="none" aria-hidden="true">'
    '<path d="M0 5.4 Q120 2.1 260 4.3 T540 3.7 T820 4.6 Q930 5.0 1000 5.2 '
    'Q920 6.1 810 6.8 T530 6.4 T250 7.1 Q110 6.5 0 5.4 Z"/>'
    "</svg>"
)

# Subtle flowing ink water & mist horizon strokes behind the hero header (zero hard box clip)
_HORIZON_WAVE_SVG = (
    '<svg class="ink-horizon" viewBox="0 0 920 34" preserveAspectRatio="none" aria-hidden="true">'
    '<path class="ripple" d="M0 16 Q170 6 350 15 T710 12 Q820 17 920 11"/>'
    '<path class="ripple soft" d="M30 24 Q240 16 460 23 T890 20"/>'
    '<path class="ripple faint" d="M80 30 Q340 25 600 30 T840 28"/>'
    "</svg>"
)


def _render_md_inline(text: str) -> str:
    esc = html.escape(text)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = esc.replace("\n", "<br>")
    return esc


def render_ballot_html(ledger: SessionLedger, verdict: Optional[Dict[str, Any]] = None) -> str:
    """Build a self-contained Emanet Single-Ink (Ahar / Gece) interactive HTML decision ballot."""
    meta = ledger.metadata()
    if verdict is None:
        v_events = [e["data"] for e in ledger.events() if e["type"] == "verdict"]
        verdict = v_events[-1] if v_events else {}

    ok_chain, event_count, _ = ledger.verify_chain()
    proposals: List[Dict[str, Any]] = list(verdict.get("proposals", []))
    topic = str(meta.get("topic", "Imperial Council Deliberation")).rstrip(".")
    title = str(meta.get("title", "Divan-i Humayun")).rstrip(".")
    protocol = str(meta.get("protocol", "golden_idea"))
    storage_key = f"divan_ballot_{ledger.session_dir.name}"

    toc_items = []
    folios = []
    for rank, p in enumerate(proposals, 1):
        pid = html.escape(str(p.get("id", f"D-{rank:02d}")))
        ptitle = html.escape(str(p.get("title", "")))
        seat = html.escape(str(p.get("seat", "")))
        speaker = html.escape(str(p.get("speaker", "")))
        model = html.escape(str(p.get("model", "")))
        score = int(p.get("total_score", 0))
        rubric = p.get("rubric") or {}
        penalties = p.get("penalties") or []
        checks = p.get("disk_checks") or []
        rnd = int(p.get("round", 1))
        has_fault = bool(penalties) or any(
            str(ck.get("status", "")) not in {"VERIFIED_ON_DISK", "REFUTED_MISSING_PATH", "OUTPUT_ARTIFACT"}
            for ck in checks
        )

        toc_cls = "toc-link toc-fault" if has_fault else "toc-link"
        toc_items.append(
            f'<a class="{toc_cls}" href="#card-{pid}">'
            f'<span class="toc-id">{pid}</span>'
            f'<span class="toc-score">{score}/30</span>'
            f'<span class="toc-title">{ptitle[:44]}</span></a>'
        )

        marks = []
        for ck in checks:
            ref = html.escape(str(ck.get("ref", "")))
            st = str(ck.get("status", ""))
            if st == "VERIFIED_ON_DISK":
                marks.append(f'<span class="mark mark-ok">&#9670; DISK VERIFIED · {ref}</span>')
            elif st == "REFUTED_MISSING_PATH":
                marks.append(f'<span class="mark mark-meta">&#9671; REFUTED FAKE PATH · {ref}</span>')
            elif st == "OUTPUT_ARTIFACT":
                marks.append(f'<span class="mark mark-meta">&#9671; OUTPUT ARTIFACT · {ref}</span>')
            else:
                marks.append(f'<span class="mark mark-surh">&#9670; HALLUCINATED PATH · {ref}</span>')
        for pen in penalties:
            marks.append(f'<span class="mark mark-surh">&#9670; {html.escape(str(pen))}</span>')
        if p.get("has_kill_criterion"):
            marks.append('<span class="mark mark-meta">&#9671; Kill criterion set</span>')

        mark_html = "".join(marks) if marks else '<span class="mark mark-meta">&#9671; No file paths cited</span>'
        raw_excerpt = str(p.get("excerpt", "")).strip()
        ex_lines = raw_excerpt.splitlines()
        if len(ex_lines) > 1 and re.sub(r"[#*_`]+", "", ex_lines[0]).strip() == str(p.get("title", "")).strip():
            raw_excerpt = "\n".join(ex_lines[1:]).strip()
        body_html = _render_md_inline(raw_excerpt)
        folio_cls = "card folio-fault" if has_fault else "card"
        score_cls = "score-surh" if has_fault or score < 16 else "score-ink"

        folios.append(
            f"""
            <article class="{folio_cls}" id="card-{pid}" data-id="{pid}">
              <div class="card-top">
                <label class="pick">
                  <input type="checkbox" class="pick-box" data-id="{pid}" data-title="{ptitle}" data-score="{score}" data-speaker="{speaker}">
                  <span class="card-id">#{rank} · {pid}</span>
                </label>
                <span class="seat-tag">{seat} · {speaker} <em>({model})</em> · Round {rnd}</span>
                <span class="score-badge {score_cls}">{score} / 30</span>
              </div>
              <h3 class="card-title">{ptitle}</h3>
              <div class="mark-row">{mark_html}</div>
              <div class="card-body">{body_html}</div>
              <div class="rubric-bar">
                <span>Impact <b>{rubric.get('impact_10', 0)}/10</b></span>
                <span>Feasibility <b>{rubric.get('feasibility_5', 0)}/5</b></span>
                <span>Risk <b>{rubric.get('risk_5', 0)}/5</b></span>
                <span>Metric <b>{rubric.get('measurability_5', 0)}/5</b></span>
                <span>Disk <b>{rubric.get('grounding_5', 0)}/5</b></span>
                <span>Penalty <b>-{rubric.get('penalty', 0)}</b></span>
              </div>
              {_BRUSH_DIVIDER_SVG}
            </article>
            """
        )

    carryover = verdict.get("carryover_diff") or {}
    carry_html = ""
    if carryover.get("has_previous") and carryover.get("items"):
        rows = []
        for item in carryover["items"]:
            st = html.escape(str(item.get("status", "")))
            cls = "mark-ok" if st == "ADDRESSED" else "mark-surh"
            rows.append(
                f"<tr><td><code>{html.escape(str(item.get('id','')))}</code></td>"
                f"<td>{html.escape(str(item.get('title','')))}</td>"
                f"<td>{item.get('prev_score',0)}/30</td>"
                f"<td><span class='mark {cls}'>{st}</span></td></tr>"
            )
        carry_html = (
            '<section class="carryover" id="carryover"><h2>Cross-Session Accountability Diff '
            f'<em>(vs {html.escape(str(carryover.get("prev_session","")))})</em></h2>'
            "<table><thead><tr><th>ID</th><th>Previous Proposal</th><th>Prev Score</th><th>Status</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></section>"
        )

    bias_banner = ""
    if verdict.get("same_family_bias_warning"):
        bias_banner = (
            '<div class="bias-alert">Same-family bias marginalia: the blind judge shares a vendor family '
            "with the top-ranked councilor. Inspect scores carefully.</div>"
        )

    chain_label = f"SHA-256 chain verified · {event_count} events" if ok_chain else "Chain integrity warning"
    verified_total = int(verdict.get("total_verified_paths", 0))
    halluc_total = int(verdict.get("total_hallucinated_paths", 0))
    storage_json = json.dumps(storage_key)

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} · Imperial Decision Ballot</title>
<style>
  :root {{
    --bg: #EEE4CE;
    --surface: #F7F0E0;
    --wash: rgba(33, 27, 22, 0.045);
    --ink: #211B16;
    --soluk: #54473D;
    --surh: #B0180E;
    --rule: rgba(33, 27, 22, 0.22);
    --wave-mist: rgba(33, 27, 22, 0.06);
    --wave-water: rgba(33, 27, 22, 0.11);
    --serif: 'EB Garamond', Georgia, 'Iowan Old Style', 'Palatino Linotype', serif;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}
  [data-theme="dark"] {{
    --bg: #090A0D;
    --surface: #111216;
    --wash: rgba(244, 239, 227, 0.045);
    --ink: #F4EFE3;
    --soluk: rgba(244, 239, 227, 0.72);
    --surh: #D92B1C;
    --rule: rgba(244, 239, 227, 0.18);
    --wave-mist: rgba(244, 239, 227, 0.05);
    --wave-water: rgba(244, 239, 227, 0.09);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--serif);
    font-size: 18px;
    line-height: 1.52;
    font-variant-numeric: lining-nums;
    -webkit-font-smoothing: antialiased;
  }}
  .layout {{ display: grid; grid-template-columns: 270px 1fr; min-height: 100vh; }}
  aside {{
    position: sticky; top: 0; height: 100vh; overflow-y: auto;
    padding: 32px 22px 48px;
    background: var(--surface);
  }}
  .brand {{
    font-size: 1.48rem; font-weight: 500; letter-spacing: -0.015em;
    margin: 0 0 2px; line-height: 1.1;
  }}
  .ink-drop {{
    display: inline-block; width: .20em; height: .18em;
    margin-left: .09em; fill: var(--surh); vertical-align: baseline;
  }}
  .sub {{
    font-style: italic; font-size: .95rem; color: var(--soluk);
    margin-bottom: 14px;
  }}
  .brush-rule {{
    display: block; width: 100%; height: 6px; fill: var(--ink); opacity: 0.24;
    margin: 14px 0 0;
  }}
  .toc {{ margin-top: 14px; display: flex; flex-direction: column; gap: 4px; }}
  .toc-link {{
    display: grid; grid-template-columns: auto auto 1fr; gap: 8px; align-items: baseline;
    padding: 6px 8px; text-decoration: none; color: var(--ink);
    font-size: .94rem; transition: background .18s ease;
  }}
  .toc-link:hover {{ background: var(--wash); }}
  .toc-id {{ font-weight: 600; }}
  .toc-score {{ font-style: italic; font-size: .88rem; color: var(--soluk); }}
  .toc-fault .toc-score {{ color: var(--surh); }}
  .toc-title {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--soluk); }}

  main {{ padding: 34px 48px 110px; max-width: 960px; }}
  header.hero {{
    position: relative;
    padding: 4px 0 36px; margin-bottom: 18px;
  }}
  .ink-horizon {{
    position: absolute; left: 0; right: 0; bottom: 0; width: 100%; height: 30px;
    pointer-events: none; z-index: 0;
  }}
  .ink-horizon .ripple {{ fill: none; stroke: var(--ink); stroke-width: 1.05; opacity: .24; }}
  .ink-horizon .ripple.soft {{ stroke-width: .8; opacity: .14; }}
  .ink-horizon .ripple.faint {{ stroke-width: .65; opacity: .08; }}
  header.hero > * {{ position: relative; z-index: 1; }}
  .eyebrow {{
    font-style: italic; font-size: 1rem; color: var(--soluk);
  }}
  h1 {{
    font-size: 2.35rem; font-weight: 500; letter-spacing: -0.02em;
    margin: 6px 0 12px; line-height: 1.08; text-wrap: balance;
  }}
  .kpis {{
    display: flex; flex-wrap: wrap; gap: 22px; margin-top: 12px;
    font-size: .96rem; color: var(--soluk);
  }}
  .kpi b {{ color: var(--ink); font-weight: 600; }}
  .kpi-fail b {{ color: var(--surh); }}
  .bias-alert {{
    margin: 0 0 20px; padding: 10px 0 10px 16px;
    border-left: 2.5px solid var(--surh); font-style: italic; color: var(--surh);
  }}

  .card {{
    padding: 18px 0 6px; margin-bottom: 10px; scroll-margin-top: 24px;
    transition: background .18s ease;
  }}
  .card.selected {{ background: var(--wash); padding-left: 16px; padding-right: 16px; }}
  .card.folio-fault {{ padding-left: 16px; border-left: 2px solid var(--surh); }}
  .card-top {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: 12px; margin-bottom: 6px; }}
  .pick {{
    display: inline-flex; align-items: center; gap: 8px; cursor: pointer;
    font-weight: 600; font-size: .98rem;
  }}
  .pick input {{ width: 15px; height: 15px; accent-color: var(--ink); cursor: pointer; }}
  .seat-tag {{ font-size: .95rem; color: var(--soluk); }}
  .score-badge {{ margin-left: auto; font-size: 1.12rem; font-weight: 600; }}
  .score-ink {{ color: var(--ink); }}
  .score-surh {{ color: var(--surh); }}
  .card-title {{
    font-size: 1.38rem; font-weight: 500; letter-spacing: -0.012em;
    margin: 2px 0 8px; line-height: 1.2;
  }}
  .mark-row {{ display: flex; flex-wrap: wrap; gap: 14px; margin-bottom: 10px; }}
  .mark {{ font-size: .88rem; color: var(--soluk); }}
  .mark-ok {{ color: var(--ink); font-weight: 500; }}
  .mark-surh {{ color: var(--surh); font-weight: 600; }}
  .mark-meta {{ font-style: italic; color: var(--soluk); }}
  .card-body {{ font-size: 1.03rem; color: var(--ink); max-width: 78ch; }}
  .card-body code {{
    font-family: var(--mono); font-size: .78em;
    background: var(--wash); padding: 1px 5px;
  }}
  .rubric-bar {{
    display: flex; flex-wrap: wrap; gap: 18px; margin-top: 12px;
    font-size: .90rem; font-style: italic; color: var(--soluk);
  }}
  .rubric-bar b {{ color: var(--ink); font-style: normal; font-weight: 600; }}

  .dock {{
    position: fixed; top: 18px; right: 28px; display: flex; align-items: center; gap: 12px;
    background: var(--surface); padding: 7px 14px;
    border-bottom: 1px solid var(--rule); z-index: 50;
  }}
  .dock button {{
    font-family: var(--serif); font-size: .90rem; padding: 4px 12px; cursor: pointer;
    border: 1px solid var(--rule); background: transparent; color: var(--ink);
  }}
  .dock button.primary {{ background: var(--ink); border-color: var(--ink); color: var(--bg); font-weight: 500; }}
  .dock .count {{ font-style: italic; font-size: .90rem; color: var(--soluk); }}

  .carryover {{ margin-top: 32px; }}
  .carryover h2 {{ font-size: 1.45rem; font-weight: 500; margin: 0 0 10px; }}
  .carryover table {{ width: 100%; border-collapse: collapse; font-size: .96rem; }}
  .carryover th {{
    text-align: left; font-weight: 400; font-style: italic; color: var(--soluk);
    border-bottom: 1px solid var(--ink); padding: 6px 10px 6px 0;
  }}
  .carryover td {{ text-align: left; padding: 8px 10px 8px 0; border-bottom: 1px solid var(--rule); }}

  @media (max-width: 860px) {{
    .layout {{ grid-template-columns: 1fr; }}
    aside {{ position: static; height: auto; padding: 24px 20px; }}
    main {{ padding: 24px 20px 96px; }}
  }}
  @media print {{
    aside, .dock {{ display: none !important; }}
    .layout {{ display: block; }}
    body {{ background: #EEE4CE; color: #211B16; }}
    .card {{ break-inside: avoid; }}
  }}
</style>
</head>
<body>
<div class="layout">
  <aside>
    <p class="brand">{html.escape(title)}{_INK_DROP_SVG}</p>
    <div class="sub">Imperial Decision Ballot</div>
    {_BRUSH_DIVIDER_SVG}
    <nav class="toc">{''.join(toc_items)}</nav>
  </aside>
  <main>
    <header class="hero">
      <div class="eyebrow">Divan-i Humayun · Protocol: {html.escape(protocol)}</div>
      <h1>{html.escape(topic)}{_INK_DROP_SVG}</h1>
      <div class="kpis">
        <span class="kpi">Proposals <b>{len(proposals)}</b></span>
        <span class="kpi">Disk Verified <b>{verified_total}</b></span>
        <span class="kpi kpi-fail">Hallucinations Caught <b>{halluc_total}</b></span>
        <span class="kpi"><em>{html.escape(chain_label)}</em></span>
      </div>
      {_HORIZON_WAVE_SVG}
    </header>
    {bias_banner}
    {''.join(folios)}
    {carry_html}
  </main>
</div>
<div class="dock">
  <span class="count" id="selCount">0 / {len(proposals)} selected</span>
  <button type="button" id="themeBtn">Ahar / Gece</button>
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
    const old = btn.textContent; btn.textContent = 'Copied';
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
