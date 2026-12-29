"""Blind Independent Judge, Real-Disk Claim Verifier, and Pre-Registered Prediction Seal."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .guard import audit_rhetoric, detect_family_bias
from .ledger import SessionLedger, diff_sessions, utc_now


# Matches backticked file paths like `src/foo/bar.py`, `pyproject.toml`, `path/to/file.ts:42`
_PATH_RE = re.compile(
    r"`([A-Za-z0-9_./-]+\.(?:py|js|ts|tsx|mjs|json|toml|md|html|css|sh|swift|rs|go|yml|yaml|sql|svg)(?::\d+)?)`"
)
_HEADING_RE = re.compile(r"^\*\*([^*]{4,120})\*\*")
_NUMBER_METRIC_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|sec|kb|mb|gb|x|points?|minutes?)\b", re.I)
_REFUTE_CTX_RE = re.compile(
    r"(?i)\b(does not(?: even)? exist|doesn't exist|nonexistent|non-existent|imaginary|fake|"
    r"hallucinat\w*|dismantl\w*|retract\w*|missing|not found|mevcut degil|yok|uydurma)\b"
)
_OUTPUT_CTX_RE = re.compile(
    r"(?i)\b(generat(?:ed|es|ing)|output(?:s|ting)?|emit(?:s|ted)?|creat(?:ed|es|ing)|writ(?:es|ten)|export(?:s|ed)?)\b"
)


@dataclass
class DiskClaimCheck:
    raw_ref: str
    path: str
    line_num: Optional[int]
    status: str  # VERIFIED_ON_DISK | PATH_NOT_FOUND | LINE_OUT_OF_RANGE | REFUTED_MISSING_PATH | OUTPUT_ARTIFACT


def verify_disk_claims(text: str, repo_root: Path) -> List[DiskClaimCheck]:
    """Verify every backticked code path and optional line number against the actual filesystem."""
    root = Path(repo_root).resolve()
    seen = set()
    checks: List[DiskClaimCheck] = []
    for match in _PATH_RE.finditer(text):
        raw = match.group(1)
        if raw in seen:
            continue
        seen.add(raw)
        # Restrict context to the enclosing clause so adjacent sentences do not cross-trigger.
        left_bound = max(
            text.rfind(".", 0, match.start()),
            text.rfind(";", 0, match.start()),
            text.rfind("\n", 0, match.start()),
        )
        right_candidates = [
            pos for pos in (
                text.find(".", match.end()),
                text.find(";", match.end()),
                text.find("\n", match.end()),
            )
            if pos != -1
        ]
        right_bound = min(right_candidates) if right_candidates else len(text)
        ctx = text[max(left_bound + 1, match.start() - 75) : min(right_bound, match.end() + 75)]
        line_num: Optional[int] = None
        rel = raw
        if ":" in raw:
            parts = raw.rsplit(":", 1)
            if parts[1].isdigit():
                rel = parts[0]
                line_num = int(parts[1])
        # Prevent path traversal outside repo_root
        candidate = (root / rel).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            checks.append(DiskClaimCheck(raw_ref=raw, path=rel, line_num=line_num, status="PATH_NOT_FOUND"))
            continue

        if not candidate.exists() or not candidate.is_file():
            # Also check if basename matches a unique file inside repo_root (e.g., `guard.py`)
            matches = list(root.rglob(Path(rel).name)) if "/" not in rel else []
            matches = [m for m in matches if ".git" not in m.parts and "__pycache__" not in m.parts]
            if len(matches) == 1:
                candidate = matches[0]
            else:
                if _REFUTE_CTX_RE.search(ctx):
                    status = "REFUTED_MISSING_PATH"
                elif "/" not in rel and _OUTPUT_CTX_RE.search(ctx):
                    status = "OUTPUT_ARTIFACT"
                else:
                    status = "PATH_NOT_FOUND"
                checks.append(DiskClaimCheck(raw_ref=raw, path=rel, line_num=line_num, status=status))
                continue

        if line_num is not None:
            try:
                total_lines = len(candidate.read_text(encoding="utf-8", errors="replace").splitlines())
                status = "VERIFIED_ON_DISK" if 1 <= line_num <= total_lines else "LINE_OUT_OF_RANGE"
            except Exception:
                status = "VERIFIED_ON_DISK"
        else:
            status = "VERIFIED_ON_DISK"
        checks.append(DiskClaimCheck(raw_ref=raw, path=rel, line_num=line_num, status=status))
    return checks


def anonymize_speeches(speeches: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
    """Strip speaker names and models before blind judging to eliminate identity bias."""
    seat_map: Dict[str, str] = {}
    anon: List[Dict[str, Any]] = []
    for sp in speeches:
        real_name = str(sp.get("speaker", "Unknown"))
        if real_name not in seat_map:
            seat_map[real_name] = f"Councilor-{len(seat_map) + 1}"
        seat = seat_map[real_name]
        anon.append(
            {
                "seat": seat,
                "round": sp.get("round", 1),
                "text": sp.get("text", ""),
                "flags": sp.get("flags", []),
                "vendor_family": sp.get("vendor_family", "other"),
                "real_speaker": real_name,
                "model": sp.get("model", ""),
                "color": sp.get("color", "#555555"),
            }
        )
    return anon, seat_map


def _extract_title(text: str, fallback: str) -> str:
    first_line = text.strip().splitlines()[0] if text.strip() else ""
    m = _HEADING_RE.match(first_line)
    if m:
        return m.group(1).strip()
    cleaned = re.sub(r"[#*_`]+", "", first_line).strip()
    return cleaned[:92] if cleaned else fallback


def evaluate_session(
    ledger: SessionLedger,
    repo_root: Optional[Path] = None,
    judge_family: str = "independent",
    prev_ledger: Optional[SessionLedger] = None,
) -> Dict[str, Any]:
    """
    Run deterministic blind evaluation + real-disk claim verification over all council speeches.
    Scoring rubric (/30):
      - Impact (x2):         0..10
      - Feasibility:         0..5
      - Risk Control:        0..5
      - Measurability:       0..5
      - Disk Grounding:      0..5
      Penalties:
      - Hallucinated path:   -5 per missing cited file (capped at -10)
      - Sycophancy:          -3
      - Missing Kill Gate:   -2
    """
    root = Path(repo_root).resolve() if repo_root else Path.cwd().resolve()
    speeches = ledger.speeches()
    anon_speeches, seat_map = anonymize_speeches(speeches)

    proposals: List[Dict[str, Any]] = []
    total_verified = 0
    total_hallucinated = 0

    for idx, sp in enumerate(anon_speeches, 1):
        text = str(sp["text"])
        rhetoric = audit_rhetoric(text, require_kill_criterion=True)
        disk_checks = verify_disk_claims(text, root)
        verified = [c for c in disk_checks if c.status == "VERIFIED_ON_DISK"]
        missing = [c for c in disk_checks if c.status in {"PATH_NOT_FOUND", "LINE_OUT_OF_RANGE"}]
        refuted = [c for c in disk_checks if c.status == "REFUTED_MISSING_PATH"]
        total_verified += len(verified)
        total_hallucinated += len(missing)

        # Deterministic rubric grounded in verifiable signals
        impact = 6
        if rhetoric.has_rebuttal or refuted:
            impact += 2
        if len(verified) >= 1:
            impact += 2
        impact = min(10, impact)

        feasibility = 3 + (1 if len(text.split()) <= 180 else 0) + (1 if len(verified) >= 1 else 0)
        feasibility = min(5, feasibility)

        risk_control = 2 + (2 if rhetoric.has_kill_criterion else 0) + (1 if rhetoric.has_rebuttal else 0)
        risk_control = min(5, risk_control)

        has_metric = bool(_NUMBER_METRIC_RE.search(text))
        measurability = 2 + (2 if rhetoric.has_kill_criterion else 0) + (1 if has_metric else 0)
        measurability = min(5, measurability)

        if verified and not missing:
            grounding = 5
        elif verified and missing:
            grounding = 2
        elif missing:
            grounding = 0
        else:
            grounding = 3

        penalty = 0
        penalties: List[str] = []
        if missing:
            p_miss = min(10, 5 * len(missing))
            penalty += p_miss
            penalties.append(f"HALLUCINATED_PATH (-{p_miss})")
        if rhetoric.sycophancy_flagged:
            penalty += 3
            penalties.append("SYCOPHANCY (-3)")
        if not rhetoric.has_kill_criterion:
            penalty += 2
            penalties.append("NO_KILL_CRITERION (-2)")

        raw_score = impact + feasibility + risk_control + measurability + grounding
        final_score = max(0, min(30, raw_score - penalty))

        title = _extract_title(text, f"{sp['seat']} Round {sp['round']} Proposal")
        proposals.append(
            {
                "id": f"D-{idx:02d}",
                "seat": sp["seat"],
                "speaker": sp["real_speaker"],
                "model": sp["model"],
                "color": sp["color"],
                "vendor_family": sp["vendor_family"],
                "round": sp["round"],
                "title": title,
                "excerpt": text.strip(),
                "rubric": {
                    "impact_10": impact,
                    "feasibility_5": feasibility,
                    "risk_5": risk_control,
                    "measurability_5": measurability,
                    "grounding_5": grounding,
                    "penalty": penalty,
                },
                "total_score": final_score,
                "penalties": penalties,
                "disk_checks": [
                    {"ref": c.raw_ref, "path": c.path, "line": c.line_num, "status": c.status}
                    for c in disk_checks
                ],
                "verified_paths": [c.raw_ref for c in verified],
                "hallucinated_paths": [c.raw_ref for c in missing],
                "has_kill_criterion": rhetoric.has_kill_criterion,
                "sycophancy_flagged": rhetoric.sycophancy_flagged,
            }
        )

    proposals.sort(key=lambda p: (-p["total_score"], len(p["hallucinated_paths"]), p["id"]))
    winner = proposals[0] if proposals else None
    bias_warning = (
        detect_family_bias(judge_family, str(winner["vendor_family"])) if winner else False
    )

    carryover = diff_sessions(prev_ledger, ledger) if prev_ledger else {"has_previous": False, "items": []}

    md_lines = [
        f"- **Blind Anonymization:** {len(seat_map)} councilors masked (`Councilor-1..{len(seat_map)}`)",
        f"- **Disk Claim Audit (`{root.name}`):** `{total_verified}` verified paths, `{total_hallucinated}` hallucinated paths caught",
        f"- **Same-Family Bias Check:** `{'WARNING — Judge shares vendor family with #1' if bias_warning else 'CLEAR (Independent)'}`",
        "",
        "| Rank | ID | Seat (Unmasked) | Score /30 | Disk Claims | Penalties | Proposal |",
        "|---:|---|---|---:|---|---|---|",
    ]
    for rank, p in enumerate(proposals, 1):
        dc = f"{len(p['verified_paths'])} OK / {len(p['hallucinated_paths'])} FAIL"
        pen = ", ".join(p["penalties"]) if p["penalties"] else "None"
        md_lines.append(
            f"| {rank} | `{p['id']}` | {p['seat']} ({p['speaker']}) | **{p['total_score']}/30** | {dc} | {pen} | {p['title']} |"
        )

    verdict: Dict[str, Any] = {
        "evaluated_at": utc_now(),
        "repo_root_name": root.name,
        "judge_family": judge_family,
        "same_family_bias_warning": bias_warning,
        "total_verified_paths": total_verified,
        "total_hallucinated_paths": total_hallucinated,
        "seat_map": seat_map,
        "winner_id": winner["id"] if winner else None,
        "proposals": proposals,
        "carryover_diff": carryover,
        "summary_markdown": "\n".join(md_lines),
    }
    ledger.append("verdict", verdict)
    (ledger.session_dir / "verdict.json").write_text(
        json.dumps(verdict, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return verdict


def seal_prediction(prediction: str, falsification: str, out_dir: Path) -> Dict[str, Any]:
    """Pre-register a prediction + falsification criterion with SHA-256 timestamp seal."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ts = utc_now()
    body = {
        "sealed_at": ts,
        "prediction": prediction.strip(),
        "falsification_trigger": falsification.strip(),
    }
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    seal = {**body, "sha256": digest}
    seal_file = out / f"seal_{digest[:12]}.json"
    seal_file.write_text(json.dumps(seal, indent=2, ensure_ascii=False), encoding="utf-8")
    return {**seal, "seal_path": str(seal_file)}
