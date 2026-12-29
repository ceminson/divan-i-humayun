"""Configuration loader and built-in council presets (Python 3.9+ stdlib)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class CouncilorConfig:
    """Single seat at the Imperial Council."""

    name: str
    adapter: str  # mock | ollama | openai_compat | gemini | subprocess | manual
    model: str
    role: str
    color: str = "#B0180E"
    vendor_family: str = "other"  # anthropic | openai | google | deepseek | meta | other
    endpoint: str = ""
    api_key_env: str = ""
    command: List[str] = field(default_factory=list)
    timeout_sec: int = 180
    readonly: bool = True


@dataclass
class CouncilConfig:
    """Full council session configuration."""

    title: str = "Divan-i Humayun"
    protocol: str = "golden_idea"  # debate | golden_idea | red_team
    context_window_chars: int = 14000
    max_words_per_turn: int = 240
    redact_outbound: bool = True
    require_kill_criterion: bool = True
    councilors: List[CouncilorConfig] = field(default_factory=list)
    judge: Optional[CouncilorConfig] = None


def default_demo_config() -> CouncilConfig:
    """Zero-API-key adversarial 5-model council for instant local demo and CI."""
    return CouncilConfig(
        title="Divan-i Humayun (Adversarial Demo)",
        protocol="golden_idea",
        councilors=[
            CouncilorConfig(
                name="DeepSeek",
                adapter="mock",
                model="deepseek-reasoner",
                role="Systems & Data-Model Architect",
                color="#2563EB",
                vendor_family="deepseek",
            ),
            CouncilorConfig(
                name="Claude",
                adapter="mock",
                model="claude-opus",
                role="Epistemic Rigor & Verification Auditor",
                color="#D97706",
                vendor_family="anthropic",
            ),
            CouncilorConfig(
                name="GPT",
                adapter="mock",
                model="gpt-frontier",
                role="Product Craft & Developer Experience",
                color="#059669",
                vendor_family="openai",
            ),
            CouncilorConfig(
                name="Gemini",
                adapter="mock",
                model="gemini-pro",
                role="Retrieval, Grounding & Scale Strategist",
                color="#7C3AED",
                vendor_family="google",
            ),
            CouncilorConfig(
                name="Gemma",
                adapter="mock",
                model="gemma-31b-local",
                role="Devil's Advocate (Privacy, Bloat & BS Detector)",
                color="#B0180E",
                vendor_family="google",
            ),
        ],
        judge=CouncilorConfig(
            name="BlindJudge",
            adapter="mock",
            model="independent-judge",
            role="Excluded Blind Evaluator (No Debate Participation)",
            color="#0F172A",
            vendor_family="independent",
        ),
    )


def default_ollama_config() -> CouncilConfig:
    """100% free local Ollama council preset (zero cloud API cost)."""
    return CouncilConfig(
        title="Divan-i Humayun (Local Ollama)",
        protocol="golden_idea",
        councilors=[
            CouncilorConfig(
                name="DeepSeek-R1",
                adapter="ollama",
                model="deepseek-r1:8b",
                role="Algorithms & Edge-Case Skeptic",
                color="#2563EB",
                vendor_family="deepseek",
                endpoint="http://127.0.0.1:11434/api/chat",
            ),
            CouncilorConfig(
                name="Qwen",
                adapter="ollama",
                model="qwen2.5-coder:7b",
                role="Implementation & Test Pragmatist",
                color="#059669",
                vendor_family="qwen",
                endpoint="http://127.0.0.1:11434/api/chat",
            ),
            CouncilorConfig(
                name="Gemma",
                adapter="ollama",
                model="gemma3:12b",
                role="Devil's Advocate (Complexity & Privacy)",
                color="#B0180E",
                vendor_family="google",
                endpoint="http://127.0.0.1:11434/api/chat",
            ),
            CouncilorConfig(
                name="Llama",
                adapter="ollama",
                model="llama3.1:8b",
                role="User Experience & Maintainability",
                color="#D97706",
                vendor_family="meta",
                endpoint="http://127.0.0.1:11434/api/chat",
            ),
        ],
        judge=CouncilorConfig(
            name="BlindJudge",
            adapter="ollama",
            model="mistral:7b",
            role="Independent Blind Evaluator",
            color="#0F172A",
            vendor_family="mistral",
            endpoint="http://127.0.0.1:11434/api/chat",
        ),
    )


def _councilor_from_dict(raw: Dict[str, Any]) -> CouncilorConfig:
    return CouncilorConfig(
        name=str(raw["name"]),
        adapter=str(raw.get("adapter", "mock")),
        model=str(raw.get("model", "default")),
        role=str(raw.get("role", "Council Member")),
        color=str(raw.get("color", "#B0180E")),
        vendor_family=str(raw.get("vendor_family", "other")),
        endpoint=str(raw.get("endpoint", "")),
        api_key_env=str(raw.get("api_key_env", "")),
        command=[str(x) for x in raw.get("command", [])],
        timeout_sec=int(raw.get("timeout_sec", 180)),
        readonly=bool(raw.get("readonly", True)),
    )


def load_config(path: Optional[Path] = None, preset: str = "demo") -> CouncilConfig:
    """Load council config from JSON or TOML (Python 3.11+ tomllib), or return a preset."""
    if path is None:
        if preset == "ollama":
            return default_ollama_config()
        return default_demo_config()

    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".toml":
        try:
            import tomllib  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "TOML config requires Python 3.11+ (stdlib tomllib). Use .json on Python 3.9/3.10."
            ) from exc
        data = tomllib.loads(text)
    else:
        data = json.loads(text)

    councilors = [_councilor_from_dict(c) for c in data.get("councilors", [])]
    if not councilors:
        raise ValueError(f"No councilors defined in {p}")
    judge_raw = data.get("judge")
    judge = _councilor_from_dict(judge_raw) if isinstance(judge_raw, dict) else None
    return CouncilConfig(
        title=str(data.get("title", "Divan-i Humayun")),
        protocol=str(data.get("protocol", "golden_idea")),
        context_window_chars=int(data.get("context_window_chars", 14000)),
        max_words_per_turn=int(data.get("max_words_per_turn", 240)),
        redact_outbound=bool(data.get("redact_outbound", True)),
        require_kill_criterion=bool(data.get("require_kill_criterion", True)),
        councilors=councilors,
        judge=judge,
    )


def config_to_dict(cfg: CouncilConfig) -> Dict[str, Any]:
    """Serialize CouncilConfig cleanly to JSON-ready dict (never contains secret values)."""
    def _c(c: CouncilorConfig) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "name": c.name,
            "adapter": c.adapter,
            "model": c.model,
            "role": c.role,
            "color": c.color,
            "vendor_family": c.vendor_family,
            "timeout_sec": c.timeout_sec,
            "readonly": c.readonly,
        }
        if c.endpoint:
            d["endpoint"] = c.endpoint
        if c.api_key_env:
            d["api_key_env"] = c.api_key_env
        if c.command:
            d["command"] = c.command
        return d

    out: Dict[str, Any] = {
        "title": cfg.title,
        "protocol": cfg.protocol,
        "context_window_chars": cfg.context_window_chars,
        "max_words_per_turn": cfg.max_words_per_turn,
        "redact_outbound": cfg.redact_outbound,
        "require_kill_criterion": cfg.require_kill_criterion,
        "councilors": [_c(c) for c in cfg.councilors],
    }
    if cfg.judge:
        out["judge"] = _c(cfg.judge)
    return out
