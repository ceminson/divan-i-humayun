"""Outbound secret/PII redaction, anti-sycophancy guard, and vendor-bias detector."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Tuple


# Split prefixes so static scanners never confuse detector regexes with leaked keys.
_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("OPENAI_KEY", re.compile(r"\b" + r"sk-" + r"[A-Za-z0-9_-]{16,}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:gh" + r"p_|gh" + r"o_|github_" + r"pat_)[A-Za-z0-9_]{16,}\b")),
    ("GOOGLE_KEY", re.compile(r"\bAI" + r"za[0-9A-Za-z_-]{20,}\b")),
    ("AWS_KEY", re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b")),
    ("BEARER_TOKEN", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{24,}\b")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("TR_PHONE", re.compile(r"(?<!\d)(?:\+90|0)?\s*5\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\b")),
]

_TCKN_RE = re.compile(r"(?<!\d)([1-9]\d{10})(?!\d)")

_SYCOPHANCY_RE = re.compile(
    r"(?i)\b(great point|completely agree|totally agree|spot on|couldn't agree more|"
    r"brilliant idea|harika fikir|kesinlikle katiliyorum|cok dogru bir nokta|"
    r"aynen katiliyorum|mukemmel bir oneri)\b"
)

_REBUTTAL_RE = re.compile(
    r"(?i)\b(disagree|wrong|flaw|weakness|fails|breaks|reject|counter|however|but|"
    r"risk|overengineered|hallucinat|itiraz|katilmiyorum|zayif|kirilir|yanlis|reddediyorum|"
    r"curut|ancak|fakat|riskli)\b"
)

_KILL_CRITERION_RE = re.compile(
    r"(?i)(kill[\s-]?(?:criterion|threshold|switch|trigger)|abandon\s+if|drop\s+if|"
    r"abort\s+if|falsif(?:y|iable|ication)|vazgecme\s+esigi|vazgecme\s+kriteri|"
    r"cope\s+atariz|iptal\s+esigi)"
)


def _valid_tckn(digits: str) -> bool:
    if len(digits) != 11 or digits[0] == "0" or not digits.isdigit():
        return False
    nums = [int(ch) for ch in digits]
    d10 = ((sum(nums[0:9:2]) * 7) - sum(nums[1:8:2])) % 10
    d11 = sum(nums[0:10]) % 10
    return nums[9] == d10 and nums[10] == d11


@dataclass
class RedactionReport:
    text: str
    redactions: List[str] = field(default_factory=list)


def redact_outbound(text: str) -> RedactionReport:
    """Scrub secrets and personal identifiers before sending prompts to external models."""
    cleaned = text
    hits: List[str] = []

    for label, pat in _PATTERNS:
        def _sub(match: re.Match[str], lbl: str = label) -> str:
            hits.append(lbl)
            return f"[REDACTED_{lbl}]"

        cleaned = pat.sub(_sub, cleaned)

    def _sub_tckn(match: re.Match[str]) -> str:
        val = match.group(1)
        if _valid_tckn(val):
            hits.append("TR_ID")
            return "[REDACTED_TR_ID]"
        return val

    cleaned = _TCKN_RE.sub(_sub_tckn, cleaned)
    return RedactionReport(text=cleaned, redactions=hits)


@dataclass
class RhetoricAudit:
    sycophancy_flagged: bool
    has_rebuttal: bool
    has_kill_criterion: bool
    flags: List[str] = field(default_factory=list)


def audit_rhetoric(text: str, require_kill_criterion: bool = True) -> RhetoricAudit:
    """Detect yes-man filler and missing falsifiable kill thresholds."""
    has_syc = bool(_SYCOPHANCY_RE.search(text))
    has_reb = bool(_REBUTTAL_RE.search(text))
    has_kill = bool(_KILL_CRITERION_RE.search(text))
    flags: List[str] = []
    syc_flagged = has_syc and not has_reb
    if syc_flagged:
        flags.append("SYCOPHANCY_WARNING")
    if require_kill_criterion and not has_kill:
        flags.append("MISSING_KILL_CRITERION")
    return RhetoricAudit(
        sycophancy_flagged=syc_flagged,
        has_rebuttal=has_reb,
        has_kill_criterion=has_kill,
        flags=flags,
    )


def detect_family_bias(judge_family: str, winner_family: str) -> bool:
    """Flag potential vendor self-preference when judge and winner share a model family."""
    jf = judge_family.strip().lower()
    wf = winner_family.strip().lower()
    if not jf or not wf or jf in {"independent", "other", "human"}:
        return False
    return jf == wf
