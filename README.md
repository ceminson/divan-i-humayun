# Divan-i Humayun · The Imperial Council of LLMs

> **Five frontier models enter one table. Every model must dismantle a rival's weakest claim. A blind judge verifies every cited file path against real disk. Yes-men get fined.**

[![CI](https://github.com/ceminson/divan-i-humayun/actions/workflows/ci.yml/badge.svg)](https://github.com/ceminson/divan-i-humayun/actions/workflows/ci.yml)
[![Live Interactive Ballot](https://img.shields.io/badge/Live%20Demo-Interactive%20Ballot-B0180E?style=flat)](https://ceminson.github.io/divan-i-humayun/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-211B16?style=flat)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(pure%20stdlib)-54473D?style=flat)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-B0180E?style=flat)](LICENSE)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/council-fight-demo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="assets/council-fight-demo.svg" />
    <img src="assets/council-fight-demo.svg" alt="Divan-i Humayun 5-Model Adversarial Council Live Demo" width="100%" />
  </picture>
</p>

Named after the Ottoman Imperial Council (*Divan-i Humayun*) where rival viziers debated state affairs under strict procedural record-keeping, **`divan-i-humayun`** is a **zero-dependency Python 3.9+ CLI** that turns multi-LLM brainstorming from a polite echo chamber into a **verifiable adversarial trial**.

---

## Why Not Just Ask One Model (or a Polite Chat Loop)?

Most multi-LLM scripts dump five models into a loop, collect 30 pages of polite agreement (*"Great point! I completely agree!"*), and trust whatever nonexistent file paths the models hallucinate. **`divan-i-humayun`** enforces courtroom-grade verification:

| Capability | Typical Multi-LLM Wrapper | **`divan-i-humayun`** |
|---|---|---|
| **Runtime Dependencies** | Node + React + LangChain + 200 MB packages | **`0` runtime dependencies** (100% Python 3.9+ stdlib) |
| **Hallucinated File Paths** | Unchecked | **Real-Disk Claim Verifier** inspects every backticked path & `:line` against `--repo-root` (`-5` penalty per fake path) |
| **Refutation-Context Awareness** | Penalizes skeptics quoting fake paths | Distinguishes affirmative claims (`PATH_NOT_FOUND`) from skeptics calling out a lie (`REFUTED_MISSING_PATH`, `0` penalty) |
| **Yes-Man / Sycophancy** | Encouraged by default | **Anti-Sycophancy Guard (`-3`)** + mandatory measurable **Kill Criterion (`-2` if missing)** |
| **Judge Bias** | Debaters vote on themselves | **Blind Excluded Judge** strips names to `Councilor-1..N` and flags `SAME_FAMILY_BIAS_WARNING` |
| **Session Integrity** | Plain mutable Markdown | **SHA-256 Hash-Chained Ledger (`ledger.jsonl`)** + `divan verify` tamper check |
| **Outbound Privacy** | Raw prompts sent to APIs | **Fail-Closed Outbound Redaction** scrubs API keys, tokens, emails, phones, IBAN, and Mod-11 national IDs before dispatch |
| **Human Decision UI** | Wall of terminal text | **Live SSE Spectator (`127.0.0.1`)** + **Single-File Offline Interactive Ballot HTML** with `localStorage` checkboxes & 1-click Markdown export |
| **Quota & Timeout Resilience** | One 429 crashes the whole run | Rate-limited or timed-out seats mute cleanly while sibling models keep deliberating |
| **Cross-Session Memory** | Amnesia every week | `--prev` **Accountability Diff** tracks which approved proposals shipped vs stalled |

---

## 60-Second Zero-API-Key Quickstart

Run a full 5-model, 2-round adversarial battle right now with **$0 API cost**:

```bash
git clone https://github.com/ceminson/divan-i-humayun.git
cd divan-i-humayun
python3 -m pip install --no-deps .

# Run a 2-round adversarial trial against this very repository
divan demo --out demo_out --rounds 2 --repo-root .
```

In under 1 second, `divan demo` will:
1. Deliberate across 5 council seats in parallel (`ThreadPoolExecutor`).
2. Catch a councilor hallucinating nonexistent `quantum_cache.py` and `neural_router.py` while slipping into sycophancy (`0/30`).
3. Verify 15 real file citations on disk without penalizing skeptics who quoted the fake paths to refute them.
4. Write a SHA-256 hash-chained `ledger.jsonl`, readable `transcript.md`, `verdict.json`, `spectator.html`, and an offline interactive **`ballot.html`**.

---

## Real Output: Single-File Interactive Decision Ballot (`ballot.html`)

Zero CDN. Works directly over `file://`, remembers your approvals in `localStorage`, toggles Ahar Parchment / Gece Ink, exports selected items to Markdown in one click, and prints cleanly to A4 PDF.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/ballot-preview-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="assets/ballot-preview.png" />
    <img src="assets/ballot-preview.png" alt="Divan-i Humayun Interactive Decision Ballot HTML Preview" width="100%" />
  </picture>
</p>

---

## Run With Free Local Models (Ollama) or Frontier APIs / CLIs

`divan-i-humayun` ships with **6 zero-dependency adapters**:

| Adapter | Works With | Cost |
|---|---|---|
| `ollama` | Local Llama, Qwen, DeepSeek-R1, Gemma, Mistral (`http://127.0.0.1:11434`) | **$0 (100% Local)** |
| `openai_compat` | OpenAI, DeepSeek, OpenRouter, Groq, vLLM, LM Studio (`api_key_env`) | API key via env |
| `gemini` | Google Gemini REST API (`GEMINI_API_KEY`) | API key via env |
| `subprocess` | Local agent CLIs (`claude`, `opencode`, `codex`, custom scripts) via safe argv list | Existing CLI |
| `manual` | External agent or human seat via `divan say` | Free |
| `mock` | Built-in deterministic 5-model adversarial benchmark & CI fixture | **$0** |

### Start a Local Ollama Council ($0 Cloud Cost)

```bash
divan init --preset ollama --out council.json
divan open "Should we split our monolith into an event-sourced SQLite core?" --config council.json --protocol golden_idea
divan round --config council.json --repo-root .
divan round --config council.json --repo-root .
divan judge --repo-root .
divan ballot
```

### Watch Live in the Browser (SSE Zero-Reload Chamber)

```bash
divan watch --port 8787
# Open http://127.0.0.1:8787/ — watch live speakers, toggle Ahar/Obsidian, and inject Moderator notes
```

### Pre-Register Predictions Before Running an Experiment

Stop hindsight bias and goalpost-moving by sealing your hypothesis and falsification trigger with SHA-256 before running a benchmark:

```bash
divan seal "Blind disk verification cuts hallucinated file refs by >80%" \
  --falsify "Falsified if hallucination rate stays above 15% across 20 PRs"
```

---

## Three Built-In Debate Protocols

- **`golden_idea`** *(default)* — Refute the weakest claim in 1 sentence, fuse two rival proposals into one minimal design, and declare a measurable **Kill Criterion**.
- **`debate`** — Direct adversarial cross-examination naming a rival councilor and dismantling their core assumption with concrete evidence.
- **`red_team`** — Hostile opposing-counsel trial hunting for silent failure modes, security/PII leaks, bloat, and cross-platform bugs.

---

## CLI Command Reference

| Command | Description |
|---|---|
| `divan demo` | Instant 0-API-key 5-model battle + blind judge + interactive `ballot.html` |
| `divan init --preset ollama\|demo` | Generate a starter `council.json` |
| `divan open "Topic" --protocol ...` | Open a new SHA-256 hash-chained council ledger |
| `divan round [SESSION]` | Run one parallel deliberation round (cached by prompt SHA-256) |
| `divan say SPEAKER "Text"` | Inject a turn from Moderator, human reviewer, or external agent |
| `divan judge [SESSION] [--prev OLD]` | Run blind `/30` scoring + real-disk claim audit + carryover diff |
| `divan ballot [SESSION]` | Generate single-file offline interactive Decision Ballot HTML |
| `divan watch [SESSION] --port 8787` | Start local SSE live spectator chamber with Moderator interject |
| `divan verify [SESSION]` | Verify cryptographic SHA-256 integrity of `ledger.jsonl` |
| `divan seal "Claim" --falsify "..."` | Pre-register a timestamped SHA-256 prediction seal |
| `divan pdf ballot.html verdict.pdf` | Export Ballot or Transcript to clean A4 PDF via local Chrome/Edge |

---

## GitHub Actions: Judge a PR in the Imperial Council

Copy [`.github/workflows/divan-pr-judge.yml`](.github/workflows/divan-pr-judge.yml) into any repository to convene a council on demand and upload the interactive **`ballot.html`** as a workflow artifact.

---

## Architecture

```text
divan_i_humayun/
├── config.py        # JSON & TOML (3.11+) council configs + demo/ollama presets
├── guard.py         # Outbound secret/PII redaction, anti-sycophancy & vendor-bias checks
├── ledger.py        # Append-only SHA-256 hash-chained JSONL + Markdown mirror + carryover diff
├── adapters.py      # 6 zero-dep adapters (Mock, Ollama, OpenAI-compat, Gemini, Subprocess, Manual)
├── orchestrator.py  # Parallel ThreadPoolExecutor rounds + 3 protocols + quota isolation
├── evaluator.py     # Blind /30 judge + refutation-aware real-disk path verifier + prediction seals
├── ballot.py        # Single-file offline Obsidian/Ahar interactive HTML decision ballot
├── server.py        # Local 127.0.0.1 SSE zero-reload spectator chamber
├── pdf_export.py    # Cross-platform Chrome/Chromium/Edge A4 PDF export
└── cli.py           # UTF-8 safe cross-platform CLI
```

---

## Development & Verification

```bash
python3 -m unittest discover -s tests -v
```

Tested across **Ubuntu, macOS, and Windows** on **Python 3.11, 3.12, and 3.13** with **zero runtime dependencies**.

---

## License

MIT License — Copyright (c) 2026 [Cagri Eminoglu](https://github.com/ceminson).
