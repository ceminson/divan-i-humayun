"""Comprehensive zero-dependency test suite for divan-i-humayun."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from divan_i_humayun.ballot import write_ballot
from divan_i_humayun.cli import main as cli_main
from divan_i_humayun.config import CouncilorConfig, CouncilConfig, default_demo_config, load_config, config_to_dict
from divan_i_humayun.evaluator import anonymize_speeches, evaluate_session, seal_prediction, verify_disk_claims
from divan_i_humayun.guard import audit_rhetoric, detect_family_bias, redact_outbound
from divan_i_humayun.ledger import SessionLedger, diff_sessions
from divan_i_humayun.orchestrator import open_session, run_round
from divan_i_humayun.server import create_spectator_server


class TestDivanIHumayun(unittest.TestCase):
    def test_01_outbound_redaction_scrubs_secrets_and_pii(self) -> None:
        fake_key = "sk-" + "ExampleSecretToken9876543210"
        fake_gh = "gh" + "p_ExampleToken1234567890abcdef"
        sample = f"Use {fake_key} and {fake_gh}, contact user@example.org or 10000000146."  # is-it-trash: ignore
        rep = redact_outbound(sample)
        self.assertNotIn(fake_key, rep.text)
        self.assertNotIn(fake_gh, rep.text)
        self.assertNotIn("user@example.org", rep.text)
        self.assertNotIn("10000000146", rep.text)  # is-it-trash: ignore
        self.assertIn("OPENAI_KEY", rep.redactions)
        self.assertIn("GITHUB_TOKEN", rep.redactions)
        self.assertIn("EMAIL", rep.redactions)
        self.assertIn("TR_ID", rep.redactions)

    def test_02_anti_sycophancy_and_kill_criterion(self) -> None:
        yes_man = audit_rhetoric("Great point! I completely agree with every word.", require_kill_criterion=True)
        self.assertTrue(yes_man.sycophancy_flagged)
        self.assertIn("SYCOPHANCY_WARNING", yes_man.flags)
        self.assertIn("MISSING_KILL_CRITERION", yes_man.flags)

        sharp = audit_rhetoric(
            "I disagree with that design because it fails under load. Kill Criterion: abandon if p99 > 200ms.",
            require_kill_criterion=True,
        )
        self.assertFalse(sharp.sycophancy_flagged)
        self.assertTrue(sharp.has_kill_criterion)
        self.assertEqual(sharp.flags, [])

    def test_03_same_family_bias_detection(self) -> None:
        self.assertTrue(detect_family_bias("anthropic", "anthropic"))
        self.assertFalse(detect_family_bias("independent", "anthropic"))
        self.assertFalse(detect_family_bias("google", "deepseek"))

    def test_04_real_disk_claim_verifier_catches_hallucinations(self) -> None:
        text = (
            "Check `divan_i_humayun/guard.py:10` and `pyproject.toml`, "
            "and also inspect `divan_i_humayun/nonexistent_magic.py` and `../../../etc/passwd.md`."
        )
        checks = {c.raw_ref: c.status for c in verify_disk_claims(text, ROOT)}
        self.assertEqual(checks["divan_i_humayun/guard.py:10"], "VERIFIED_ON_DISK")
        self.assertEqual(checks["pyproject.toml"], "VERIFIED_ON_DISK")
        self.assertEqual(checks["divan_i_humayun/nonexistent_magic.py"], "PATH_NOT_FOUND")
        self.assertEqual(checks["../../../etc/passwd.md"], "PATH_NOT_FOUND")

    def test_05_line_out_of_range_detected(self) -> None:
        checks = verify_disk_claims("See `pyproject.toml:99999` for details.", ROOT)
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0].status, "LINE_OUT_OF_RANGE")

    def test_06_hash_chain_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ledger = open_session(Path(td) / "s1", default_demo_config(), "Test Topic")
            ledger.append("moderator_note", {"text": "First note"})
            ok, count, _ = ledger.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(count, 2)

            # Tamper with the ledger file
            raw = ledger.jsonl_path.read_text(encoding="utf-8").replace("First note", "Tampered note")
            ledger.jsonl_path.write_text(raw, encoding="utf-8")
            ok2, _, msg = ledger.verify_chain()
            self.assertFalse(ok2)
            self.assertIn("Tampered", msg)

    def test_07_parallel_round_and_quota_muting_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = CouncilConfig(
                title="Quota Isolation Test",
                councilors=[
                    CouncilorConfig(name="DeepSeek", adapter="mock", model="m1", role="Architect", vendor_family="deepseek"),
                    CouncilorConfig(
                        name="NoKeyModel",
                        adapter="openai_compat",
                        model="gpt-x",
                        role="Missing Key",
                        api_key_env="DIVAN_DEFINITELY_UNSET_KEY_999",
                        vendor_family="openai",
                    ),
                    CouncilorConfig(name="Gemma", adapter="mock", model="m2", role="Skeptic", vendor_family="google"),
                ],
            )
            ledger = open_session(Path(td) / "s_quota", cfg, "Resilience test")
            res = run_round(ledger, cfg, repo_root=ROOT)
            self.assertEqual(len(res), 3)
            muted = [r for r in res if "reason" in r]
            spoke = [r for r in res if "text" in r]
            self.assertEqual(len(muted), 1)
            self.assertEqual(muted[0]["speaker"], "NoKeyModel")
            self.assertEqual(len(spoke), 2)

    def test_08_blind_anonymization_and_hallucination_penalty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = default_demo_config()
            ledger = open_session(Path(td) / "s_blind", cfg, "Build verifiable council CLI")
            run_round(ledger, cfg, repo_root=ROOT)
            anon, seat_map = anonymize_speeches(ledger.speeches())
            self.assertEqual(len(seat_map), 5)
            self.assertTrue(all(a["seat"].startswith("Councilor-") for a in anon))

            verdict = evaluate_session(ledger, repo_root=ROOT, judge_family="independent")
            self.assertGreaterEqual(verdict["total_verified_paths"], 3)
            self.assertGreaterEqual(verdict["total_hallucinated_paths"], 2)
            gemini_prop = next(p for p in verdict["proposals"] if p["speaker"] == "Gemini")
            self.assertTrue(gemini_prop["sycophancy_flagged"])
            self.assertTrue(any("HALLUCINATED_PATH" in pen for pen in gemini_prop["penalties"]))
            self.assertLess(gemini_prop["total_score"], verdict["proposals"][0]["total_score"])

    def test_09_cross_session_carryover_diff(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = default_demo_config()
            s1 = open_session(Path(td) / "week1", cfg, "Week 1 Council")
            run_round(s1, cfg, repo_root=ROOT)
            evaluate_session(s1, repo_root=ROOT)

            s2 = open_session(Path(td) / "week2", cfg, "Week 2 Council")
            s2.append("moderator_note", {"text": "We shipped the Hash-Chained Ledger and Real-Disk Path Verifier."})
            diff = diff_sessions(s1, s2)
            self.assertTrue(diff["has_previous"])
            statuses = {it["status"] for it in diff["items"]}
            self.assertIn("ADDRESSED", statuses)

    def test_10_preregistered_prediction_seal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            seal = seal_prediction(
                "Adding blind disk verification cuts hallucinated file citations by >80%",
                "Falsified if hallucination rate stays above 15% across 20 runs",
                Path(td),
            )
            self.assertEqual(len(seal["sha256"]), 64)
            self.assertTrue(Path(seal["seal_path"]).exists())

    def test_11_interactive_ballot_html_generation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = default_demo_config()
            ledger = open_session(Path(td) / "s_ballot", cfg, "Ballot UI Test")
            run_round(ledger, cfg, repo_root=ROOT)
            verdict = evaluate_session(ledger, repo_root=ROOT)
            out = write_ballot(ledger, Path(td) / "ballot.html", verdict=verdict)
            html_txt = out.read_text(encoding="utf-8")
            self.assertIn("HALLUCINATED PATH", html_txt)
            self.assertIn("DISK VERIFIED", html_txt)
            self.assertIn("Copy Selected Markdown", html_txt)
            self.assertIn("localStorage", html_txt)

    def test_12_live_sse_server_health_and_interject(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = default_demo_config()
            ledger = open_session(Path(td) / "s_sse", cfg, "SSE Chamber Test")
            srv = create_spectator_server(ledger, host="127.0.0.1", port=0)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                    health = json.loads(r.read().decode("utf-8"))
                self.assertTrue(health["ok"])

                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/say",
                    data=json.dumps({"text": "Moderator checkpoint"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as r2:
                    self.assertEqual(r2.status, 200)
                self.assertTrue(any(e["type"] == "moderator_note" for e in ledger.events()))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_13_config_roundtrip_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "council.json"
            p.write_text(json.dumps(config_to_dict(default_demo_config())), encoding="utf-8")
            loaded = load_config(p)
            self.assertEqual(len(loaded.councilors), 5)
            self.assertEqual(loaded.protocol, "golden_idea")

    def test_14_cli_demo_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "demo_run"
            rc = cli_main(["demo", "--out", str(out), "--rounds", "2", "--repo-root", str(ROOT)])
            self.assertEqual(rc, 0)
            self.assertTrue((out / "ledger.jsonl").exists())
            self.assertTrue((out / "transcript.md").exists())
            self.assertTrue((out / "verdict.json").exists())
            self.assertTrue((out / "ballot.html").exists())
            self.assertTrue((out / "spectator.html").exists())
            rc_ver = cli_main(["verify", str(out)])
            self.assertEqual(rc_ver, 0)

    def test_15_skeptic_refuting_missing_path_not_penalized(self) -> None:
        text = (
            "I reject the proposal because `divan_i_humayun/quantum_cache.py` does not even exist; "
            "use `divan_i_humayun/guard.py` and output `ballot.html`."
        )
        checks = {c.raw_ref: c.status for c in verify_disk_claims(text, ROOT)}
        self.assertEqual(checks["divan_i_humayun/quantum_cache.py"], "REFUTED_MISSING_PATH")
        self.assertEqual(checks["divan_i_humayun/guard.py"], "VERIFIED_ON_DISK")
        self.assertEqual(checks["ballot.html"], "OUTPUT_ARTIFACT")


if __name__ == "__main__":
    unittest.main()
