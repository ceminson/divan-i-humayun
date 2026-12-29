"""Append-only SHA-256 hash-chained session ledger (.jsonl + .md + live state)."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


GENESIS_HASH = "0" * 64
_LOCK = threading.Lock()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_hash(payload: Dict[str, Any], prev_hash: str) -> str:
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(f"{prev_hash}|{blob}".encode("utf-8")).hexdigest()


class SessionLedger:
    """Manages one council session directory with tamper-evident JSONL + Markdown."""

    def __init__(self, session_dir: Path) -> None:
        self.session_dir = Path(session_dir)
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = self.session_dir / "ledger.jsonl"
        self.md_path = self.session_dir / "transcript.md"
        self.state_path = self.session_dir / "live_state.json"
        self.cache_path = self.session_dir / "prompt_cache.json"

    def _last_hash(self) -> str:
        if not self.jsonl_path.exists():
            return GENESIS_HASH
        lines = [ln for ln in self.jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return GENESIS_HASH
        last = json.loads(lines[-1])
        return str(last.get("entry_hash", GENESIS_HASH))

    def append(self, event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Atomically append one hash-chained event and mirror readable text to transcript.md."""
        with _LOCK:
            prev_hash = self._last_hash()
            payload = {
                "ts": utc_now(),
                "type": event_type,
                "data": data,
            }
            entry_hash = canonical_hash(payload, prev_hash)
            record = {
                **payload,
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
            }
            with self.jsonl_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._mirror_markdown(record)
            return record

    def _mirror_markdown(self, record: Dict[str, Any]) -> None:
        etype = record["type"]
        d = record["data"]
        ts = record["ts"]
        chunk = ""
        if etype == "session_open":
            members = ", ".join(f"{m['name']} ({m['model']})" for m in d.get("councilors", []))
            chunk = (
                f"# {d.get('title', 'Divan-i Humayun')} · {ts}\n\n"
                f"**Topic:** {d.get('topic', '')}\n\n"
                f"**Protocol:** `{d.get('protocol', 'golden_idea')}`\n\n"
                f"**Councilors:** {members}\n\n"
                "> Every claim is `[CANDIDATE]` until verified on disk and approved on the Ballot.\n"
            )
        elif etype == "round_start":
            chunk = f"\n## Round {d.get('round', 1)}\n"
        elif etype == "speech":
            flags = d.get("flags") or []
            flag_str = f" · Flags: `{'`, `'.join(flags)}`" if flags else ""
            chunk = (
                f"\n### {d['speaker']} ({d.get('model', '')} · {d.get('role', '')}) · "
                f"{d.get('latency_ms', 0)} ms{flag_str}\n\n"
                f"{d.get('text', '').strip()}\n"
            )
        elif etype == "speaker_muted":
            chunk = (
                f"\n### {d['speaker']} (muted)\n\n"
                f"_Skipped this round: {d.get('reason', 'quota/timeout')}_\n"
            )
        elif etype == "moderator_note":
            chunk = f"\n### Moderator · {ts}\n\n{d.get('text', '').strip()}\n"
        elif etype == "verdict":
            chunk = f"\n## Blind Judge Verdict · {ts}\n\n{d.get('summary_markdown', '').strip()}\n"

        if chunk:
            with self.md_path.open("a", encoding="utf-8") as fh:
                fh.write(chunk)

    def events(self) -> List[Dict[str, Any]]:
        if not self.jsonl_path.exists():
            return []
        out: List[Dict[str, Any]] = []
        for ln in self.jsonl_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                out.append(json.loads(ln))
        return out

    def verify_chain(self) -> Tuple[bool, int, str]:
        """Verify SHA-256 chain integrity across all events."""
        evs = self.events()
        expected_prev = GENESIS_HASH
        for idx, rec in enumerate(evs):
            if rec.get("prev_hash") != expected_prev:
                return False, idx, f"Broken prev_hash at event {idx}"
            payload = {"ts": rec["ts"], "type": rec["type"], "data": rec["data"]}
            recomputed = canonical_hash(payload, expected_prev)
            if rec.get("entry_hash") != recomputed:
                return False, idx, f"Tampered entry_hash at event {idx}"
            expected_prev = recomputed
        return True, len(evs), "OK"

    def current_round(self) -> int:
        return sum(1 for e in self.events() if e["type"] == "round_start")

    def transcript_tail(self, max_chars: int = 14000) -> str:
        if not self.md_path.exists():
            return ""
        text = self.md_path.read_text(encoding="utf-8")
        return text[-max_chars:]

    def metadata(self) -> Dict[str, Any]:
        for e in self.events():
            if e["type"] == "session_open":
                return dict(e["data"])
        return {}

    def speeches(self) -> List[Dict[str, Any]]:
        return [e["data"] for e in self.events() if e["type"] == "speech"]

    def set_live_state(self, active_speakers: Dict[str, float], status: str = "idle") -> None:
        with _LOCK:
            payload = {
                "updated_at": utc_now(),
                "status": status,
                "active_speakers": active_speakers,
            }
            self.state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def get_live_state(self) -> Dict[str, Any]:
        if not self.state_path.exists():
            return {"updated_at": utc_now(), "status": "idle", "active_speakers": {}}
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception:
            return {"updated_at": utc_now(), "status": "idle", "active_speakers": {}}

    def cache_get(self, prompt_hash: str) -> Optional[str]:
        if not self.cache_path.exists():
            return None
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            val = data.get(prompt_hash)
            return str(val) if isinstance(val, str) else None
        except Exception:
            return None

    def cache_set(self, prompt_hash: str, text: str) -> None:
        with _LOCK:
            data: Dict[str, str] = {}
            if self.cache_path.exists():
                try:
                    data = json.loads(self.cache_path.read_text(encoding="utf-8"))
                except Exception:
                    data = {}
            data[prompt_hash] = text
            self.cache_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def diff_sessions(prev_ledger: SessionLedger, current_ledger: SessionLedger) -> Dict[str, Any]:
    """Compare previous council verdict proposals against current session mentions."""
    prev_verdicts = [e["data"] for e in prev_ledger.events() if e["type"] == "verdict"]
    if not prev_verdicts:
        return {"has_previous": False, "items": []}
    last_v = prev_verdicts[-1]
    prev_props = last_v.get("proposals", [])
    curr_text = current_ledger.transcript_tail(50000).lower()
    rows = []
    for p in prev_props:
        title = str(p.get("title", ""))
        pid = str(p.get("id", ""))
        tokens = [w for w in title.lower().split() if len(w) > 4][:4]
        mentioned = bool(tokens) and sum(1 for t in tokens if t in curr_text) >= max(1, len(tokens) // 2)
        rows.append(
            {
                "id": pid,
                "title": title,
                "prev_score": p.get("total_score", 0),
                "carried_forward": mentioned,
                "status": "ADDRESSED" if mentioned else "UNRESOLVED_CARRYOVER",
            }
        )
    return {
        "has_previous": True,
        "prev_session": str(prev_ledger.session_dir.name),
        "items": rows,
    }
