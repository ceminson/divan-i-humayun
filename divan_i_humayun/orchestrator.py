"""Parallel multi-LLM debate orchestrator with 3 adversarial protocols and quota resilience."""

from __future__ import annotations

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional

from .adapters import AdapterError, AdapterTimeoutError, QuotaExhaustedError, get_adapter
from .config import CouncilConfig, CouncilorConfig
from .guard import audit_rhetoric, redact_outbound
from .ledger import SessionLedger


PROTOCOLS: Dict[str, str] = {
    "debate": (
        "PROTOCOL: ADVERSARIAL DEBATE. "
        "1) Name one rival councilor and dismantle their weakest assumption with concrete evidence. "
        "2) Propose one sharper alternative citing real repository file paths where applicable. "
        "3) End with a measurable Kill Criterion stating when to abandon your own proposal. "
        "No pleasantries, no filler, no sycophancy."
    ),
    "golden_idea": (
        "PROTOCOL: GOLDEN IDEA SYNTHESIS. "
        "1) Refute the weakest previous claim in 1 sentence. "
        "2) Fuse two rival ideas into 1 minimal, shippable design with real file paths. "
        "3) Define an explicit measurable Kill Criterion (the metric threshold that forces dropping it). "
        "Do not flatter other models."
    ),
    "red_team": (
        "PROTOCOL: RED-TEAM TRIAL. "
        "Act as hostile opposing counsel. Hunt for silent failure modes, security/PII leaks, "
        "hallucinated dependencies, cross-platform bugs, and over-engineering. "
        "State a concrete Kill Criterion for every risk raised."
    ),
}


def build_prompts(
    cfg: CouncilConfig,
    councilor: CouncilorConfig,
    topic: str,
    transcript_tail: str,
    round_num: int,
) -> tuple[str, str]:
    protocol_rule = PROTOCOLS.get(cfg.protocol, PROTOCOLS["golden_idea"])
    sys_prompt = (
        f"You are {councilor.name} ({councilor.model}), serving on {cfg.title}.\n"
        f"Assigned perspective: {councilor.role}.\n"
        f"{protocol_rule}\n"
        f"Hard limit: <= {cfg.max_words_per_turn} words. "
        "Never invent file paths or line numbers that do not exist."
    )
    user_prompt = (
        f"TOPIC:\n{topic}\n\n"
        f"ROUND: {round_num}\n\n"
        f"COUNCIL TRANSCRIPT SO FAR:\n{transcript_tail or '(Opening round — no prior speeches.)'}\n\n"
        "Deliver your numbered proposal now."
    )
    return sys_prompt, user_prompt


def open_session(session_dir: Path, cfg: CouncilConfig, topic: str) -> SessionLedger:
    """Initialize a new council ledger with session metadata."""
    ledger = SessionLedger(session_dir)
    ledger.append(
        "session_open",
        {
            "title": cfg.title,
            "topic": topic,
            "protocol": cfg.protocol,
            "redact_outbound": cfg.redact_outbound,
            "councilors": [
                {
                    "name": c.name,
                    "model": c.model,
                    "role": c.role,
                    "color": c.color,
                    "vendor_family": c.vendor_family,
                    "adapter": c.adapter,
                }
                for c in cfg.councilors
            ],
            "judge": (
                {
                    "name": cfg.judge.name,
                    "model": cfg.judge.model,
                    "vendor_family": cfg.judge.vendor_family,
                }
                if cfg.judge
                else None
            ),
        },
    )
    ledger.set_live_state({}, status="open")
    return ledger


def run_round(
    ledger: SessionLedger,
    cfg: CouncilConfig,
    repo_root: Optional[Path] = None,
    use_cache: bool = True,
) -> List[Dict[str, object]]:
    """Run one parallel round: all councilors deliberate concurrently, first done speaks first."""
    meta = ledger.metadata()
    topic = str(meta.get("topic", "Untitled Council Session"))
    round_num = ledger.current_round() + 1
    ledger.append("round_start", {"round": round_num})
    tail = ledger.transcript_tail(cfg.context_window_chars)

    active: Dict[str, float] = {c.name: time.time() for c in cfg.councilors}
    ledger.set_live_state(dict(active), status=f"round_{round_num}")

    results: List[Dict[str, object]] = []

    def _deliberate(c: CouncilorConfig) -> Dict[str, object]:
        t0 = time.perf_counter()
        sys_p, usr_p = build_prompts(cfg, c, topic, tail, round_num)
        redacted_hits: List[str] = []
        if cfg.redact_outbound:
            rs = redact_outbound(sys_p)
            ru = redact_outbound(usr_p)
            sys_p, usr_p = rs.text, ru.text
            redacted_hits = rs.redactions + ru.redactions

        cache_key = hashlib.sha256(f"{c.name}|{c.model}|{round_num}|{sys_p}|{usr_p}".encode("utf-8")).hexdigest()
        cached_text = ledger.cache_get(cache_key) if use_cache else None

        try:
            if cached_text is not None:
                text = cached_text
                from_cache = True
            else:
                adapter = get_adapter(c.adapter)
                text = adapter.speak(c, sys_p, usr_p, round_num)
                if use_cache:
                    ledger.cache_set(cache_key, text)
                from_cache = False

            latency_ms = int((time.perf_counter() - t0) * 1000)
            rhetoric = audit_rhetoric(text, require_kill_criterion=cfg.require_kill_criterion)
            return {
                "ok": True,
                "councilor": c,
                "text": text,
                "latency_ms": latency_ms,
                "flags": rhetoric.flags,
                "redactions": redacted_hits,
                "from_cache": from_cache,
            }
        except (QuotaExhaustedError, AdapterTimeoutError, AdapterError) as exc:
            return {
                "ok": False,
                "councilor": c,
                "reason": str(exc),
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }

    max_workers = max(1, len(cfg.councilors))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {pool.submit(_deliberate, c): c for c in cfg.councilors}
        for fut in as_completed(futs):
            res = fut.result()
            c: CouncilorConfig = res["councilor"]  # type: ignore[assignment]
            active.pop(c.name, None)
            ledger.set_live_state(dict(active), status=f"round_{round_num}")
            if res["ok"]:
                rec = ledger.append(
                    "speech",
                    {
                        "round": round_num,
                        "speaker": c.name,
                        "model": c.model,
                        "role": c.role,
                        "color": c.color,
                        "vendor_family": c.vendor_family,
                        "text": res["text"],
                        "latency_ms": res["latency_ms"],
                        "char_count": len(str(res["text"])),
                        "flags": res["flags"],
                        "redactions": res["redactions"],
                        "from_cache": res["from_cache"],
                    },
                )
                results.append(rec["data"])
            else:
                rec = ledger.append(
                    "speaker_muted",
                    {
                        "round": round_num,
                        "speaker": c.name,
                        "model": c.model,
                        "reason": res["reason"],
                        "latency_ms": res["latency_ms"],
                    },
                )
                results.append(rec["data"])

    ledger.set_live_state({}, status="idle")
    return results
