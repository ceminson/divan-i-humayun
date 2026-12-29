"""Command-line interface for divan-i-humayun (zero-dependency Python 3.9+ stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from . import __version__
from .ballot import write_ballot
from .config import config_to_dict, default_demo_config, default_ollama_config, load_config
from .evaluator import evaluate_session, seal_prediction
from .ledger import SessionLedger
from .orchestrator import open_session, run_round
from .pdf_export import export_html_to_pdf
from .server import create_spectator_server, render_spectator_html


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _default_sessions_root() -> Path:
    return Path.cwd() / ".divan_sessions"


def _resolve_session(arg: Optional[str]) -> Path:
    if arg:
        return Path(arg).expanduser().resolve()
    root = _default_sessions_root()
    if not root.exists():
        raise SystemExit("No council sessions found in .divan_sessions/. Run `divan open` or `divan demo` first.")
    dirs = sorted([d for d in root.iterdir() if d.is_dir() and (d / "ledger.jsonl").exists()], key=lambda p: p.stat().st_mtime)
    if not dirs:
        raise SystemExit("No active council ledger found in .divan_sessions/.")
    return dirs[-1]


def cmd_init(args: argparse.Namespace) -> int:
    cfg = default_ollama_config() if args.preset == "ollama" else default_demo_config()
    out = Path(args.out).expanduser()
    out.write_text(json.dumps(config_to_dict(cfg), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote starter council config ({args.preset}): {out}")
    return 0


def cmd_open(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config) if args.config else None, preset=args.preset)
    if args.protocol:
        cfg.protocol = args.protocol
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    session_dir = Path(args.out).expanduser().resolve() if args.out else (_default_sessions_root() / f"divan_{stamp}")
    ledger = open_session(session_dir, cfg, args.topic)
    print(f"Opened council session: {ledger.session_dir}")
    print(f"  Ledger:     {ledger.jsonl_path}")
    print(f"  Transcript: {ledger.md_path}")
    return 0


def cmd_round(args: argparse.Namespace) -> int:
    sdir = _resolve_session(args.session)
    cfg = load_config(Path(args.config) if args.config else None, preset=args.preset)
    ledger = SessionLedger(sdir)
    results = run_round(ledger, cfg, repo_root=Path(args.repo_root), use_cache=not args.no_cache)
    print(f"=== Round {ledger.current_round()} Complete ({len(results)} seats) ===")
    for r in results:
        if "reason" in r:
            print(f"  [MUTED] {r['speaker']}: {r['reason']}")
        else:
            fl = f" flags={r['flags']}" if r.get("flags") else ""
            print(f"  [SPOKE] {r['speaker']} ({r['latency_ms']} ms){fl}")
    return 0


def cmd_say(args: argparse.Namespace) -> int:
    sdir = _resolve_session(args.session)
    ledger = SessionLedger(sdir)
    if args.speaker.lower() == "moderator":
        ledger.append("moderator_note", {"text": args.text})
    else:
        ledger.append(
            "speech",
            {
                "round": max(1, ledger.current_round()),
                "speaker": args.speaker,
                "model": "external",
                "role": "External / Human Seat",
                "color": "#D4B475",
                "vendor_family": "human",
                "text": args.text,
                "latency_ms": 0,
                "char_count": len(args.text),
                "flags": [],
                "redactions": [],
                "from_cache": False,
            },
        )
    print(f"Appended turn by {args.speaker} to {ledger.md_path}")
    return 0


def cmd_judge(args: argparse.Namespace) -> int:
    sdir = _resolve_session(args.session)
    ledger = SessionLedger(sdir)
    prev = SessionLedger(Path(args.prev)) if args.prev else None
    verdict = evaluate_session(
        ledger,
        repo_root=Path(args.repo_root),
        judge_family=args.judge_family,
        prev_ledger=prev,
    )
    print(verdict["summary_markdown"])
    print(f"\nVerdict JSON: {sdir / 'verdict.json'}")
    return 0


def cmd_ballot(args: argparse.Namespace) -> int:
    sdir = _resolve_session(args.session)
    ledger = SessionLedger(sdir)
    out = write_ballot(ledger, Path(args.out) if args.out else None)
    print(f"Interactive Ballot HTML: {out}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    sdir = _resolve_session(args.session)
    ledger = SessionLedger(sdir)
    srv = create_spectator_server(ledger, host=args.host, port=args.port)
    print(f"Live SSE Chamber listening at http://{args.host}:{args.port}/ (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    sdir = _resolve_session(args.session)
    ledger = SessionLedger(sdir)
    ok, count, msg = ledger.verify_chain()
    print(f"Chain integrity: {'OK' if ok else 'FAILED'} ({count} events) — {msg}")
    return 0 if ok else 2


def cmd_seal(args: argparse.Namespace) -> int:
    out = Path(args.out).expanduser().resolve() if args.out else (_default_sessions_root() / "seals")
    seal = seal_prediction(args.prediction, args.falsify, out)
    print(f"Sealed prediction SHA-256: {seal['sha256']}")
    print(f"Seal file: {seal['seal_path']}")
    return 0


def cmd_pdf(args: argparse.Namespace) -> int:
    pdf_out = export_html_to_pdf(Path(args.html), Path(args.out))
    print(f"Exported A4 PDF: {pdf_out}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Zero-API-key 2-round adversarial demo proving disk verification, anti-sycophancy, and ballot UI."""
    out_dir = Path(args.out).expanduser().resolve()
    cfg = default_demo_config()
    topic = args.topic or "Design a verifiable multi-LLM council CLI with zero runtime dependencies"
    ledger = open_session(out_dir, cfg, topic)
    repo_root = Path(args.repo_root).resolve()

    for _ in range(args.rounds):
        run_round(ledger, cfg, repo_root=repo_root)

    verdict = evaluate_session(ledger, repo_root=repo_root, judge_family="independent")
    ballot_path = write_ballot(ledger, out_dir / "ballot.html", verdict=verdict)
    spectator_path = out_dir / "spectator.html"
    spectator_path.write_text(render_spectator_html(ledger, live=False), encoding="utf-8")
    ok_chain, count, _ = ledger.verify_chain()

    print("=== DIVAN-I HUMAYUN · ZERO-KEY ADVERSARIAL DEMO ===")
    print(verdict["summary_markdown"])
    print(f"\nChain Integrity:  {'VERIFIED' if ok_chain else 'FAILED'} ({count} hash-chained events)")
    print(f"Transcript MD:    {ledger.md_path}")
    print(f"Decision Ballot:  {ballot_path}")
    print(f"Chamber Snapshot: {spectator_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="divan",
        description="Divan-i Humayun: zero-dependency adversarial multi-LLM parliament & blind judge.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_demo = sub.add_parser("demo", help="Run an instant 0-API-key 5-model adversarial council demo")
    p_demo.add_argument("--out", default="demo_out", help="Output directory for ledger, verdict, and ballot.html")
    p_demo.add_argument("--rounds", type=int, default=2, help="Number of debate rounds (default: 2)")
    p_demo.add_argument("--repo-root", default=".", help="Workspace root for real-disk claim verification")
    p_demo.add_argument("--topic", default="", help="Custom debate topic")
    p_demo.set_defaults(func=cmd_demo)

    p_init = sub.add_parser("init", help="Write a starter council.json config")
    p_init.add_argument("--preset", choices=["demo", "ollama"], default="ollama")
    p_init.add_argument("--out", default="council.json")
    p_init.set_defaults(func=cmd_init)

    p_open = sub.add_parser("open", help="Open a new council session")
    p_open.add_argument("topic", help="Debate topic or architecture question")
    p_open.add_argument("--protocol", choices=["debate", "golden_idea", "red_team"], default="golden_idea")
    p_open.add_argument("--config", default=None, help="Path to council.json or council.toml")
    p_open.add_argument("--preset", choices=["demo", "ollama"], default="demo")
    p_open.add_argument("--out", default=None, help="Explicit session directory")
    p_open.set_defaults(func=cmd_open)

    p_round = sub.add_parser("round", help="Execute one parallel debate round")
    p_round.add_argument("session", nargs="?", default=None)
    p_round.add_argument("--config", default=None)
    p_round.add_argument("--preset", choices=["demo", "ollama"], default="demo")
    p_round.add_argument("--repo-root", default=".")
    p_round.add_argument("--no-cache", action="store_true")
    p_round.set_defaults(func=cmd_round)

    p_say = sub.add_parser("say", help="Inject a turn from an external agent or Moderator")
    p_say.add_argument("speaker")
    p_say.add_argument("text")
    p_say.add_argument("session", nargs="?", default=None)
    p_say.set_defaults(func=cmd_say)

    p_judge = sub.add_parser("judge", help="Run blind evaluation + real-disk claim verification")
    p_judge.add_argument("session", nargs="?", default=None)
    p_judge.add_argument("--repo-root", default=".")
    p_judge.add_argument("--judge-family", default="independent")
    p_judge.add_argument("--prev", default=None, help="Previous session directory for carryover diff")
    p_judge.set_defaults(func=cmd_judge)

    p_bal = sub.add_parser("ballot", help="Generate single-file interactive HTML decision ballot")
    p_bal.add_argument("session", nargs="?", default=None)
    p_bal.add_argument("--out", default=None)
    p_bal.set_defaults(func=cmd_ballot)

    p_watch = sub.add_parser("watch", help="Start live SSE spectator UI on 127.0.0.1")
    p_watch.add_argument("session", nargs="?", default=None)
    p_watch.add_argument("--host", default="127.0.0.1")
    p_watch.add_argument("--port", type=int, default=8787)
    p_watch.set_defaults(func=cmd_watch)

    p_ver = sub.add_parser("verify", help="Verify SHA-256 hash chain of a session ledger")
    p_ver.add_argument("session", nargs="?", default=None)
    p_ver.set_defaults(func=cmd_verify)

    p_seal = sub.add_parser("seal", help="Pre-register a SHA-256 sealed prediction before running an experiment")
    p_seal.add_argument("prediction")
    p_seal.add_argument("--falsify", required=True, help="Observable condition that disproves the prediction")
    p_seal.add_argument("--out", default=None)
    p_seal.set_defaults(func=cmd_seal)

    p_pdf = sub.add_parser("pdf", help="Export ballot/transcript HTML to A4 PDF via local headless Chrome/Edge")
    p_pdf.add_argument("html")
    p_pdf.add_argument("out")
    p_pdf.set_defaults(func=cmd_pdf)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    _ensure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
