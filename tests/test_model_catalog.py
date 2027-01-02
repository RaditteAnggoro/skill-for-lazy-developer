from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/skills/adaptive-workflow/scripts/model_catalog.py"
spec = importlib.util.spec_from_file_location("model_catalog", SCRIPT)
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)

IDENTITY = {"email": "person@example.com", "account_id": "acct-secret-123"}
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def model(slug, efforts, description="Current model.", visibility="list"):
    display = "-".join(part.upper() if part == "gpt" else part.capitalize() for part in slug.split("-"))
    return {"slug": slug, "display_name": display, "description": description, "visibility": visibility,
            "supported_reasoning_levels": [{"effort": e} for e in efforts], "default_reasoning_level": efforts[0],
            "context_window": 200000}


FULL = ["low", "medium", "high", "xhigh", "max", "ultra"]
CLI_MODELS = [
    model("gpt-7.2-sol", FULL), model("gpt-6.3-astra", FULL),
    model("gpt-6.1-terra", FULL, "Efficient model for visual understanding."),
    model("gpt-6-luna", ["low", "medium", "high", "xhigh", "max"], "Fast and affordable model for easier tasks."),
    model("gpt-5.6-luna", ["low", "medium"], "Legacy fast model."),
    model("gpt-8-sol", FULL, visibility="hide"),
]


class CatalogTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.cache = root / "cache" / "lazy-developer"
        self.codex = root / "codex"
        self.codex.mkdir()
        self.write_codex("models_cache.json", CLI_MODELS)
        self.env = {"LAZY_DEV_CACHE_DIR": str(self.cache), "CODEX_HOME": str(self.codex)}

    def write_codex(self, name, models, **extra):
        data = {"fetched_at": "2026-11-30T00:00:00Z", "client_version": "0.171.0", "identity": IDENTITY,
                "models": models}
        data.update(extra)
        (self.codex / name).write_text(json.dumps(data), encoding="utf-8")

    def resolve(self, host, tier, effort=None, client=None, env=None, now=NOW):
        return catalog.resolve(self.cache, self.codex, host, tier, effort, client, env or self.env, now)

    def cli(self, *argv, env=None):
        stream = io.StringIO()
        with redirect_stdout(stream):
            catalog.main(list(argv), env or self.env)
        return stream.getvalue().strip()


class ResolutionTests(CatalogTestCase):
    def test_codex_families_pick_newest_listed_non_legacy_including_terra(self):
        data, _ = catalog.refresh(self.cache, self.codex, now=NOW)
        entry = next(e for e in data["entries"].values() if e["host"] == "codex")
        resolved = {tier: value["model"] for tier, value in entry["resolved"].items()}
        self.assertEqual(resolved, {"routine": "gpt-6-luna", "visual": "gpt-6.1-terra", "standard": "gpt-7.2-sol",
                                    "senior": "gpt-6.3-astra", "architect": "gpt-6.3-astra", "critical": "gpt-6.3-astra"})
        self.assertIn("gpt-6.1-terra", entry["models"])
        self.assertNotIn("gpt-8-sol", entry["models"])

    def test_legacy_label_outranks_generation_until_only_legacy_remains(self):
        self.write_codex("models_cache.json", [model("gpt-7.1-sol", FULL, "Legacy model for coding."),
                                               model("gpt-7-sol", FULL, "Go-to model for coding.")])
        data, _ = catalog.refresh(self.cache, self.codex, now=NOW)
        entry = next(e for e in data["entries"].values() if e["host"] == "codex")
        self.assertEqual(entry["resolved"]["standard"]["model"], "gpt-7-sol")
        self.write_codex("models_cache.json", [model("gpt-7.1-sol", FULL, "Legacy model."),
                                               model("gpt-7-sol", FULL, "Legacy model.")])
        data, _ = catalog.refresh(self.cache, self.codex, force=True, now=NOW)
        entry = next(e for e in data["entries"].values() if e["host"] == "codex")
        self.assertEqual(entry["resolved"]["standard"]["model"], "gpt-7.1-sol")

    def test_codex_names_model_and_effort_unless_turned_off(self):
        chosen = self.resolve("codex", "architect")
        self.assertEqual((chosen["model"], chosen["effort"], chosen["display"]), ("gpt-6.3-astra", "high", "GPT-6.3-Astra"))
        off = self.resolve("codex", "standard", env={**self.env, "LAZY_DEV_CODEX_MODEL_MAPPING": "off"})
        self.assertEqual((off["model"], off["effort"]), ("inherit", "medium"))

    def test_drift_compares_pins_with_the_catalog(self):
        pins = catalog.load_policy()["hosts"]["codex"]["pinned_models"]
        self.write_codex("models_cache.json", [model(slug, FULL) for slug in sorted(set(pins.values()))])
        self.assertEqual(catalog.drift(self.cache, self.codex, self.env), {})
        self.assertEqual(self.cli("drift"), "pinned Codex models match the catalog")
        self.write_codex("models_cache.json", [model("gpt-7.3-sol", FULL), model(pins["architect"], FULL),
                                               model("gpt-6-luna", FULL)])
        catalog.refresh(self.cache, self.codex, force=True, now=NOW)
        self.assertEqual(catalog.drift(self.cache, self.codex, self.env),
                         {"standard": {"pinned": pins["standard"], "catalog": "gpt-7.3-sol"}})
        self.assertEqual(catalog.main(["drift"], self.env), 1)

    def test_claude_uses_aliases_and_never_picks_fable_automatically(self):
        for tier, alias in (("routine", "haiku"), ("visual", "sonnet"), ("standard", "sonnet"), ("senior", "opus"),
                            ("architect", "opus"), ("critical", "opus")):
            self.assertEqual(self.resolve("claude", tier)["model"], alias)
        text = (self.cache / "model-catalog.json").read_text(encoding="utf-8")
        self.assertNotIn('"fable"', text)

    def test_old_astra_generations_are_never_used_and_light_work_never_falls_back_to_astra(self):
        old = [model(slug, FULL) for slug in ("gpt-6-astra", "gpt-6.1-astra", "gpt-6.2-astra")]
        for extra, routine, architect in (([], "inherit", "inherit"), ([model("gpt-6-luna", FULL)], "gpt-6-luna", "inherit"),
                                          ([model("gpt-6.3-astra", FULL), model("gpt-7-luna", FULL)], "gpt-7-luna", "gpt-6.3-astra"),
                                          ([model("gpt-6.10-astra", FULL)], "inherit", "gpt-6.10-astra")):
            self.write_codex("models_cache.json", old + extra)
            data, _ = catalog.refresh(self.cache, self.codex, force=True, now=NOW)
            entry = next(e for e in data["entries"].values() if e["host"] == "codex")
            self.assertEqual((entry["resolved"]["routine"]["model"], entry["resolved"]["architect"]["model"]), (routine, architect))
            self.assertFalse({m["slug"] for m in old} & set(entry["models"]))

    def test_old_sol_is_never_used_and_a_new_one_takes_over_everyday_work(self):
        astra = model("gpt-6.3-astra", FULL)
        for sols, expected in ((("gpt-6-sol", "gpt-6.1-sol"), "inherit"), (("gpt-6.1-sol", "gpt-6.2-sol"), "gpt-6.2-sol"), (("gpt-6.2-sol", "gpt-6.3-sol"), "gpt-6.3-sol")):
            self.write_codex("models_cache.json", [astra] + [model(slug, FULL) for slug in sols])
            data, _ = catalog.refresh(self.cache, self.codex, force=True, now=NOW)
            resolved = next(e for e in data["entries"].values() if e["host"] == "codex")["resolved"]
            self.assertEqual((resolved["standard"]["model"], resolved["senior"]["model"]), (expected, "gpt-6.3-astra"))

    def test_a_policy_change_discards_the_cached_answer_at_once(self):
        catalog.refresh(self.cache, self.codex, now=NOW)
        self.assertFalse(catalog.refresh(self.cache, self.codex, now=NOW)[1])
        for key, value in (("minimum_generation", {"astra": "6.4"}), ("excluded_families", ["sol"])):
            policy = catalog.load_policy()
            policy["hosts"]["codex"][key] = value
            self.assertTrue(catalog.refresh(self.cache, self.codex, now=NOW, policy=policy)[1], key)

    def test_unsupported_effort_falls_to_nearest_lower_level(self):
        env = {**self.env, "LAZY_DEV_CODEX_MODEL_MAPPING": "on"}
        for levels, asked, expected in ((FULL[:5], "ultra", "max"), (FULL[:3], "xhigh", "high")):
            self.write_codex("models_cache.json", [model("gpt-6.3-astra", levels)])
            catalog.refresh(self.cache, self.codex, force=True, now=NOW)
            self.assertEqual(self.resolve("codex", "senior", asked, env=env)["effort"], expected)
        self.assertEqual(catalog.pick_effort("low", ["medium", "high"], ["low", "medium", "high"]), "medium")

    def test_disagreeing_clients_fail_closed_without_client(self):
        self.write_codex("models_cache.codex_work_desktop.json", [model("gpt-7.1-sol", FULL), model("gpt-6.3-astra", FULL)])
        env = {**self.env, "LAZY_DEV_CODEX_MODEL_MAPPING": "on"}
        self.assertEqual(self.resolve("codex", "standard", env=env)["model"], "inherit")
        self.assertEqual(self.resolve("codex", "standard", client="codex_work_desktop", env=env)["model"], "gpt-7.1-sol")
        self.assertEqual(self.resolve("codex", "senior", env=env)["model"], "gpt-6.3-astra")  # clients agree

    def test_old_snapshot_is_ignored_when_a_fresh_catalog_exists(self):
        self.write_codex("models_cache.codex_work_desktop.json", [model("gpt-7.1-sol", FULL)],
                         fetched_at="2026-11-03T04:48:58Z", client_version="0.166.0")
        env = {**self.env, "LAZY_DEV_CODEX_MODEL_MAPPING": "on"}
        self.assertEqual(self.resolve("codex", "standard", env=env)["model"], "gpt-7.2-sol")
        self.assertEqual(catalog.drop_stale([{"fetched_at": "bad"}, {"fetched_at": None}]),
                         [{"fetched_at": "bad"}, {"fetched_at": None}])

    def test_retiring_models_count_as_legacy(self):
        retiring = dict(model("gpt-7.3-sol", FULL), upgrade={"model": "gpt-7.2-sol"})
        self.write_codex("models_cache.json", [retiring, model("gpt-7.2-sol", FULL)])
        env = {**self.env, "LAZY_DEV_CODEX_MODEL_MAPPING": "on"}
        self.assertEqual(self.resolve("codex", "standard", env=env)["model"], "gpt-7.2-sol")

    def test_picker_labels_match_host_pickers(self):
        names = catalog.load_policy()["hosts"]["claude"]["display"]
        self.assertEqual(self.cli("resolve", "--host", "claude", "--tier", "standard", "--display"), names["sonnet"] + " · Medium")
        self.assertEqual(self.cli("resolve", "--host", "claude", "--tier", "senior", "--display"), names["opus"] + " · High")
        self.assertEqual(self.cli("resolve", "--host", "codex", "--tier", "architect", "--display"), "GPT-6.3 Astra · High")
        self.assertEqual(self.cli("resolve", "--host", "codex", "--tier", "routine", "--display"), "GPT-6 Luna · Medium")
        self.assertEqual(self.cli("resolve", "--host", "codex", "--tier", "architect"), "gpt-6.3-astra · high")
        self.cli("mark-unavailable", "--host", "claude", "--model", "opus")
        self.assertEqual(self.cli("resolve", "--host", "claude", "--tier", "senior", "--display"), "session model · High")
        off = {**self.env, "LAZY_DEV_MODEL_CATALOG": "off"}
        self.assertEqual(self.cli("resolve", "--host", "claude", "--tier", "routine", "--display", env=off), "session model · Medium")

    def test_unknown_codex_format_fails_closed(self):
        (self.codex / "models_cache.json").write_text(json.dumps({"identity": IDENTITY, "items": []}), encoding="utf-8")
        data, _ = catalog.refresh(self.cache, self.codex, now=NOW)
        entry = next(e for e in data["entries"].values() if e["host"] == "codex")
        self.assertEqual(entry["error"], "unknown Codex catalog format")
        self.assertEqual({v["model"] for v in entry["resolved"].values()}, {"inherit"})
        (self.codex / "models_cache.json").write_text("{not json", encoding="utf-8")
        data, _ = catalog.refresh(self.cache, self.codex, force=True, now=NOW)
        entry = next(e for e in data["entries"].values() if e["host"] == "codex")
        self.assertIn("error", entry)


class DailyCheckTests(CatalogTestCase):
    def test_refresh_runs_at_most_once_per_24_hours(self):
        _, first = catalog.refresh(self.cache, self.codex, now=NOW)
        self.write_codex("models_cache.json", [model("gpt-7.3-sol", FULL)])
        data, second = catalog.refresh(self.cache, self.codex, now=NOW + timedelta(hours=23, minutes=59))
        self.assertTrue(first)
        self.assertFalse(second)
        entry = next(e for e in data["entries"].values() if e["host"] == "codex")
        self.assertEqual(entry["resolved"]["standard"]["model"], "gpt-7.2-sol")
        data, third = catalog.refresh(self.cache, self.codex, now=NOW + timedelta(hours=24))
        self.assertTrue(third)
        entry = next(e for e in data["entries"].values() if e["host"] == "codex")
        self.assertEqual(entry["resolved"]["standard"]["model"], "gpt-7.3-sol")

    def test_force_refreshes_within_the_window(self):
        catalog.refresh(self.cache, self.codex, now=NOW)
        _, refreshed = catalog.refresh(self.cache, self.codex, force=True, now=NOW + timedelta(minutes=5))
        self.assertTrue(refreshed)

    def test_resolve_refreshes_lazily_on_first_use(self):
        self.assertFalse((self.cache / "model-catalog.json").exists())
        self.resolve("claude", "standard")
        self.assertTrue((self.cache / "model-catalog.json").exists())

    def test_unavailability_is_recorded_immediately_and_survives_refresh(self):
        catalog.refresh(self.cache, self.codex, now=NOW)
        self.cli("mark-unavailable", "--host", "claude", "--model", "opus")
        self.assertEqual(self.resolve("claude", "senior")["model"], "inherit")
        catalog.refresh(self.cache, self.codex, force=True, now=NOW + timedelta(hours=1))
        self.assertEqual(self.resolve("claude", "senior")["model"], "inherit")
        self.cli("mark-unavailable", "--host", "codex", "--model", "gpt-6.3-astra")
        env = {**self.env, "LAZY_DEV_CODEX_MODEL_MAPPING": "on"}
        self.assertEqual(self.resolve("codex", "senior", env=env)["model"], "inherit")
        catalog.refresh(self.cache, self.codex, force=True, now=NOW + timedelta(hours=2))
        self.assertEqual(self.resolve("codex", "senior", env=env)["model"], "inherit")

    def test_declaration_without_existing_catalog(self):
        self.cli("declare", "--host", "claude", "--unavailable", "fable")
        data = json.loads((self.cache / "model-catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(data["entries"]["claude|default|local"]["declared_unavailable"], ["fable"])


class SafetyTests(CatalogTestCase):
    def test_no_raw_identity_is_stored(self):
        catalog.refresh(self.cache, self.codex, now=NOW)
        text = (self.cache / "model-catalog.json").read_text(encoding="utf-8")
        for secret in ("person@example.com", "acct-secret-123", '"identity"'):
            self.assertNotIn(secret, text)
        self.assertIn(catalog.account_hash(IDENTITY), text)

    def test_codex_home_is_never_modified(self):
        before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.codex.iterdir()}
        catalog.refresh(self.cache, self.codex, now=NOW)
        self.cli("mark-unavailable", "--host", "codex", "--model", "gpt-7.2-sol")
        after = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.codex.iterdir()}
        self.assertEqual(before, after)

    def test_disabled_catalog_writes_nothing(self):
        env = {**self.env, "LAZY_DEV_MODEL_CATALOG": "off"}
        self.assertEqual(self.resolve("claude", "senior", env=env), {"model": "inherit", "effort": "high", "display": "inherit",
                                                                   "reason": "catalog disabled"})
        self.assertFalse(self.cache.exists())
        self.cli("disable")
        self.assertEqual(self.resolve("claude", "routine")["reason"], "catalog disabled")
        self.assertFalse((self.cache / "model-catalog.json").exists())
        self.cli("enable")
        self.assertEqual(self.resolve("claude", "routine")["model"], "haiku")

    def test_stale_lock_is_recovered_and_fresh_lock_times_out(self):
        self.cache.mkdir(parents=True)
        lock = self.cache / "model-catalog.lock"
        lock.write_text("999999")
        old = time.time() - 120
        os.utime(lock, (old, old))
        catalog.refresh(self.cache, self.codex, now=NOW)
        self.assertFalse(lock.exists())
        lock.write_text("999999")
        with self.assertRaises(TimeoutError):
            with catalog.Lock(lock, timeout=0.2):
                pass

    def test_concurrent_refreshes_leave_one_valid_file(self):
        code = ("import sys, importlib.util; s=importlib.util.spec_from_file_location('c', sys.argv[1]); "
                "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
                "m.main(['refresh', '--force'], {'LAZY_DEV_CACHE_DIR': sys.argv[2], 'CODEX_HOME': sys.argv[3]})")
        procs = [subprocess.Popen([sys.executable, "-c", code, str(SCRIPT), str(self.cache), str(self.codex)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for _ in range(8)]
        errors = [p.communicate(timeout=60)[1] for p in procs]
        self.assertEqual([p.returncode for p in procs], [0] * 8, errors)
        data = json.loads((self.cache / "model-catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["entries"]), 2)
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), ["model-catalog.json"])

    def test_cache_location_per_platform(self):
        home = Path("/home/u")
        self.assertEqual(catalog.cache_dir({}, "linux", home), home / ".cache" / "lazy-developer")
        self.assertEqual(catalog.cache_dir({"XDG_CACHE_HOME": "/x"}, "linux", home), Path("/x/lazy-developer"))
        self.assertEqual(catalog.cache_dir({"LOCALAPPDATA": "C:/Users/u/AppData/Local"}, "win32", home),
                         Path("C:/Users/u/AppData/Local/lazy-developer"))
        self.assertEqual(catalog.cache_dir({}, "darwin", home), home / ".cache" / "lazy-developer")

    def test_corrupt_cache_is_rebuilt(self):
        self.cache.mkdir(parents=True)
        (self.cache / "model-catalog.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(self.resolve("claude", "standard")["model"], "sonnet")

    def test_cli_resolve_and_status_output(self):
        self.assertEqual(self.cli("resolve", "--host", "claude", "--tier", "senior"), "opus · high")
        status = json.loads(self.cli("status"))
        self.assertEqual(status["entries"]["claude|default|local"]["routine"], "haiku")
        self.assertEqual(self.cli("refresh"), "fresh (checked within 24 hours)")


if __name__ == "__main__":
    unittest.main()
