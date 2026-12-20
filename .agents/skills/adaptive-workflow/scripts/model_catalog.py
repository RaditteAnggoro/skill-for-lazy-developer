"""Daily, cross-project model availability catalog for Lazy Developer routing.

One cache file outside every project records which models and effort levels each host
offers this user. It is refreshed at most once per 24 hours on first use; an
"unavailable model" error is recorded immediately without any model request.

Sources (read-only):
  codex   Codex's own local model catalogs ($CODEX_HOME/models_cache*.json), per client
          and account. An unknown format fails closed to `inherit`.
  claude  documented aliases, minus user declarations and recorded unavailability.

No email, token, or raw account identity is stored; accounts are keyed by a short hash.
Claude Code and Codex configuration is never modified.

Usage:
  python3 model_catalog.py resolve --host claude --tier deep [--effort high]
  python3 model_catalog.py status | refresh [--force]
  python3 model_catalog.py mark-unavailable --host claude --model fable
  python3 model_catalog.py declare --host claude --unavailable fable
  python3 model_catalog.py disable | enable
Environment: LAZY_DEV_MODEL_CATALOG=off disables it; LAZY_DEV_CACHE_DIR overrides the
location; LAZY_DEV_CODEX_MODEL_MAPPING=off makes Codex resolution effort-only.
On Windows, use `py -3` when `python3` is unavailable.
"""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model_routing import load_policy  # noqa: E402

SCHEMA_VERSION = 1
TTL = timedelta(hours=24)
LOCK_STALE_SECONDS = 60
STALE_WINDOW = timedelta(days=7)
SLUG = re.compile(r"^gpt-(\d+(?:\.\d+)?)-([a-z]+)$")


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0)


def cache_dir(env=None, platform=None, home=None):
    env = os.environ if env is None else env
    platform = platform or sys.platform
    home = Path(home) if home else Path.home()
    if env.get("LAZY_DEV_CACHE_DIR"):
        return Path(env["LAZY_DEV_CACHE_DIR"])
    if platform.startswith("win"):
        base = env.get("LOCALAPPDATA") or str(home / "AppData" / "Local")
        return Path(base) / "lazy-developer"
    return Path(env.get("XDG_CACHE_HOME") or home / ".cache") / "lazy-developer"


def disabled(directory, env=None):
    env = os.environ if env is None else env
    return env.get("LAZY_DEV_MODEL_CATALOG", "").casefold() == "off" or (directory / "disabled").exists()


class Lock:
    """Cross-platform exclusive lock using an atomically created file."""

    def __init__(self, path, timeout=10.0):
        self.path, self.timeout = Path(path), timeout

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > LOCK_STALE_SECONDS:
                        self.path.unlink()
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > deadline:
                    raise TimeoutError("model catalog is locked")
                time.sleep(0.05)

    def __exit__(self, *_):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


def read_catalog(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("schema_version") == SCHEMA_VERSION and isinstance(data.get("entries"), dict):
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return {"schema_version": SCHEMA_VERSION, "entries": {}}


def write_catalog(path, data):
    path = Path(path)
    fd, temp = tempfile.mkstemp(prefix=".model-catalog-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def account_hash(identity):
    if identity in (None, "", {}):
        return "unknown"
    raw = identity if isinstance(identity, str) else json.dumps(identity, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _efforts(model):
    levels = model.get("supported_reasoning_levels") or []
    return [level.get("effort") if isinstance(level, dict) else level for level in levels
            if (level.get("effort") if isinstance(level, dict) else level)]


def generation(text):
    return [int(part) for part in text.split(".")]


def policy_key(policy):
    """Changes whenever the policy would resolve a tier differently, so a cached answer is not reused."""
    rules = {host: {key: data.get(key) for key in ("families", "excluded_families", "minimum_generation")}
             for host, data in policy["hosts"].items()}
    return hashlib.sha256(json.dumps([policy["tiers"], rules], sort_keys=True).encode("utf-8")).hexdigest()[:16]


def parse_codex_catalog(data, excluded, minimum=None):
    """Return (models, error). Fails closed on an unknown shape; generations below `minimum` are never used."""
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        return [], "unknown Codex catalog format"
    models = []
    for item in data["models"]:
        if not isinstance(item, dict) or not isinstance(item.get("slug"), str):
            return [], "unknown Codex catalog entry"
        match = SLUG.match(item["slug"])
        if not match or item.get("visibility") != "list":
            continue
        family = match.group(2)
        if family in excluded or (minimum or {}).get(family) and generation(match.group(1)) < generation(minimum[family]):
            continue
        description = str(item.get("description") or "")
        models.append({
            "slug": item["slug"], "family": family,
            "generation": generation(match.group(1)),
            "efforts": _efforts(item), "default_effort": item.get("default_reasoning_level"),
            "context_window": item.get("context_window"),
            "display": item.get("display_name") or item["slug"],
            # A retiring model (the catalog names its upgrade) counts as legacy.
            "legacy": description.casefold().startswith("legacy") or bool(item.get("upgrade")),
        })
    return models, None


def resolve_families(models, families, unavailable):
    """Take the newest usable model of the first listed family; later families are fallbacks."""
    resolved = {}
    usable = [m for m in models if m["slug"] not in unavailable]
    for tier, names in families.items():
        candidates = next((found for found in ([m for m in usable if m["family"] == name] for name in names) if found), [])
        preferred = [m for m in candidates if not m["legacy"]] or candidates
        if preferred:
            best = max(preferred, key=lambda m: m["generation"])
            resolved[tier] = {"model": best["slug"], "display": best["display"], "efforts": best["efforts"]}
        else:
            resolved[tier] = {"model": "inherit", "efforts": []}
    return resolved


def codex_entries(codex_home, policy, previous):
    entries = {}
    families = policy["hosts"]["codex"]["families"]
    excluded = set(policy["hosts"]["codex"].get("excluded_families", []))
    for path in sorted(Path(codex_home).glob("models_cache*.json")):
        client = path.stem[len("models_cache"):].lstrip("._-") or "default"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        models, error = parse_codex_catalog(data, excluded, policy["hosts"]["codex"].get("minimum_generation"))
        key = "codex|{}|{}".format(client, account_hash((data or {}).get("identity") if isinstance(data, dict) else None))
        old = previous.get(key, {})
        unavailable = dict(old.get("unavailable", {}))
        entry = {"host": "codex", "client": client, "source": "codex local catalog",
                 "client_version": (data or {}).get("client_version") if isinstance(data, dict) else None,
                 "fetched_at": (data or {}).get("fetched_at") if isinstance(data, dict) else None,
                 "unavailable": unavailable, "declared_unavailable": old.get("declared_unavailable", []),
                 "models": [m["slug"] for m in models]}
        if error:
            entry["error"] = error
            entry["resolved"] = {tier: {"model": "inherit", "efforts": []} for tier in families}
        else:
            blocked = set(unavailable) | set(entry["declared_unavailable"])
            entry["resolved"] = resolve_families(models, families, blocked)
        entries[key] = entry
    return entries


def claude_entry(policy, previous):
    key = "claude|default|local"
    old = previous.get(key, {})
    families = policy["hosts"]["claude"]["families"]
    display = policy["hosts"]["claude"].get("display", {})
    blocked = set(old.get("unavailable", {})) | set(old.get("declared_unavailable", []))
    resolved = {}
    for tier, aliases in families.items():
        choice = next((alias for alias in aliases if alias not in blocked), "inherit")
        resolved[tier] = {"model": choice, "display": display.get(choice, choice), "efforts": list(policy["efforts"])}
    return {key: {"host": "claude", "client": "default", "source": "documented aliases",
                  "unavailable": old.get("unavailable", {}),
                  "declared_unavailable": old.get("declared_unavailable", []), "resolved": resolved}}


def refresh(directory, codex_home, force=False, now=None, policy=None):
    """Refresh stale entries. Returns (catalog, refreshed_flag)."""
    policy = policy or load_policy()
    now = now or now_utc()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "model-catalog.json"
    with Lock(directory / "model-catalog.lock"):
        catalog = read_catalog(path)
        checked = catalog.get("checked_at")
        # A catalog resolved under another policy (tiers, families, or minimum generation) is refreshed at once.
        fresh = checked and now - datetime.fromisoformat(checked) < TTL and catalog.get("policy") == policy_key(policy)
        if fresh and not force:
            return catalog, False
        previous = catalog["entries"]
        entries = {}
        entries.update(codex_entries(codex_home, policy, previous))
        entries.update(claude_entry(policy, previous))
        for entry in entries.values():
            entry["checked_at"] = now.isoformat()
        catalog = {"schema_version": SCHEMA_VERSION, "checked_at": now.isoformat(), "policy": policy_key(policy),
                   "entries": entries}
        write_catalog(path, catalog)
        return catalog, True


def update_entries(directory, host, change, policy=None):
    """Record an unavailability or declaration without a refresh or model request."""
    policy = policy or load_policy()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "model-catalog.json"
    with Lock(directory / "model-catalog.lock"):
        catalog = read_catalog(path)
        matched = [entry for entry in catalog["entries"].values() if entry.get("host") == host]
        if not matched and host == "claude":
            catalog["entries"].update(claude_entry(policy, {}))
            matched = [entry for entry in catalog["entries"].values() if entry.get("host") == host]
        for entry in matched:
            change(entry)
            blocked = set(entry.get("unavailable", {})) | set(entry.get("declared_unavailable", []))
            for tier, current in entry.get("resolved", {}).items():
                if current["model"] in blocked:
                    if host == "claude":
                        options = policy["hosts"]["claude"]["families"][tier]
                        choice = next((a for a in options if a not in blocked), "inherit")
                        display = policy["hosts"]["claude"].get("display", {}).get(choice, choice)
                        entry["resolved"][tier] = {"model": choice, "display": display, "efforts": current["efforts"]}
                    else:
                        entry["resolved"][tier] = {"model": "inherit", "efforts": []}
        write_catalog(path, catalog)
        return catalog


def pick_effort(requested, supported, ladder):
    if not supported or requested in supported:
        return requested
    position = ladder.index(requested) if requested in ladder else len(ladder) - 1
    lower = [level for level in ladder[:position] if level in supported]
    return lower[-1] if lower else supported[0]


def resolve(directory, codex_home, host, tier, effort=None, client=None, env=None, now=None, policy=None):
    env = os.environ if env is None else env
    policy = policy or load_policy()
    effort = effort or policy["hosts"][host]["efforts"][tier]
    if disabled(directory, env):
        return {"model": "inherit", "effort": effort, "display": "inherit", "reason": "catalog disabled"}
    catalog, _ = refresh(directory, codex_home, now=now, policy=policy)
    entries = [e for e in catalog["entries"].values() if e.get("host") == host
               and (client is None or e.get("client") == client)]
    entries = drop_stale(entries)
    if not entries:
        return {"model": "inherit", "effort": effort, "display": "inherit", "reason": "no catalog entry"}
    choices = [e["resolved"].get(tier, {"model": "inherit", "efforts": []}) for e in entries]
    models = {choice["model"] for choice in choices}
    if len(models) == 1:
        model = models.pop()
        display = choices[0].get("display", model)
        supported = [level for level in choices[0]["efforts"] if all(level in c["efforts"] for c in choices)]
        reason = entries[0].get("error") or "catalog {}".format(entries[0].get("checked_at"))
    else:
        # Several fresh catalogs (for example two accounts) disagree: never guess which one is running.
        model, display, supported, reason = "inherit", "inherit", [], "clients disagree; pass --client"
    chosen_effort = pick_effort(effort, supported, policy["efforts"] + ["ultra"])
    if host == "codex" and env.get("LAZY_DEV_CODEX_MODEL_MAPPING", "").casefold() == "off":
        return {"model": "inherit", "effort": chosen_effort, "display": "inherit",
                "reason": "Codex model mapping turned off; effort only"}
    return {"model": model, "effort": chosen_effort, "display": display, "reason": reason}


# The Codex picker lists each model flat and separates version and variant with a space
# (catalog display "GPT-6.2-Sol" -> picker "GPT-6.2 Sol").
CODEX_PICKER_NAME = re.compile(r"^(GPT-\d+(?:\.\d+)?)-(?=[A-Za-z])")


def drift(directory, codex_home, env=None, policy=None):
    """Compare the pinned Codex models (used by committed wrappers) with today's catalog."""
    env = os.environ if env is None else env
    policy = policy or load_policy()
    pins = policy["hosts"]["codex"].get("pinned_models", {})
    changes = {}
    for tier, pinned in pins.items():
        current = resolve(directory, codex_home, "codex", tier, env=dict(env, LAZY_DEV_CODEX_MODEL_MAPPING="on"),
                          policy=policy)["model"]
        if current not in ("inherit", pinned):
            changes[tier] = {"pinned": pinned, "catalog": current}
    return changes


def drop_stale(entries, window=STALE_WINDOW):
    """Keep entries fetched within `window` of the freshest one; others are old snapshots."""
    stamps = {}
    for entry in entries:
        try:
            stamps[id(entry)] = datetime.fromisoformat(str(entry.get("fetched_at")).replace("Z", "+00:00"))
        except ValueError:
            pass
    if len(stamps) < 2:
        return entries
    freshest = max(stamps.values())
    return [e for e in entries if id(e) not in stamps or freshest - stamps[id(e)] <= window]


def picker_label(result):
    """Format like the host model pickers, for example `Sonnet 5.5 · Medium`."""
    name = result.get("display") or result["model"]
    if name == "inherit":
        name = "session model"
    name = CODEX_PICKER_NAME.sub(r"\1 ", name)
    effort = result["effort"]
    return "{} · {}".format(name, "XHigh" if effort == "xhigh" else effort.capitalize())


def default_codex_home(env=None):
    env = os.environ if env is None else env
    return Path(env.get("CODEX_HOME") or Path.home() / ".codex")


def main(argv=None, env=None):
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(description="Lazy Developer model availability catalog")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    fresh = sub.add_parser("refresh")
    fresh.add_argument("--force", action="store_true")
    res = sub.add_parser("resolve")
    res.add_argument("--host", choices=["claude", "codex"], required=True)
    res.add_argument("--tier", choices=load_policy()["tiers"], required=True)
    res.add_argument("--effort")
    res.add_argument("--client")
    res.add_argument("--display", action="store_true", help="print the name shown in the host model picker")
    mark = sub.add_parser("mark-unavailable")
    mark.add_argument("--host", choices=["claude", "codex"], required=True)
    mark.add_argument("--model", required=True)
    declare = sub.add_parser("declare")
    declare.add_argument("--host", choices=["claude", "codex"], required=True)
    declare.add_argument("--unavailable", required=True)
    sub.add_parser("drift", help="compare pinned Codex wrapper models with today's catalog")
    sub.add_parser("disable")
    sub.add_parser("enable")
    args = parser.parse_args(argv)

    directory = cache_dir(env)
    codex_home = default_codex_home(env)
    if args.command == "disable":
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "disabled").write_text("disabled\n", encoding="utf-8")
        print("model catalog disabled")
    elif args.command == "enable":
        try:
            (directory / "disabled").unlink()
        except FileNotFoundError:
            pass
        print("model catalog enabled")
    elif args.command == "status":
        catalog = read_catalog(directory / "model-catalog.json")
        summary = {key: {tier: value["model"] for tier, value in entry.get("resolved", {}).items()}
                   for key, entry in catalog["entries"].items()}
        print(json.dumps({"checked_at": catalog.get("checked_at"), "disabled": disabled(directory, env),
                          "entries": summary}, indent=2))
    elif disabled(directory, env) and args.command != "resolve":
        print("model catalog disabled")
    elif args.command == "refresh":
        _, refreshed = refresh(directory, codex_home, force=args.force)
        print("refreshed" if refreshed else "fresh (checked within 24 hours)")
    elif args.command == "drift":
        changes = drift(directory, codex_home, env)
        print(json.dumps(changes, indent=2) if changes else "pinned Codex models match the catalog")
        return 1 if changes else 0
    elif args.command == "resolve":
        result = resolve(directory, codex_home, args.host, args.tier, args.effort, args.client, env)
        print(picker_label(result) if args.display else "{} · {}".format(result["model"], result["effort"]))
    elif args.command == "mark-unavailable":
        update_entries(directory, args.host,
                       lambda entry: entry.setdefault("unavailable", {}).__setitem__(args.model, now_utc().isoformat()))
        print("recorded {} as unavailable for {}".format(args.model, args.host))
    elif args.command == "declare":
        def add(entry):
            names = set(entry.get("declared_unavailable", []))
            names.add(args.unavailable)
            entry["declared_unavailable"] = sorted(names)
        update_entries(directory, args.host, add)
        print("recorded that {} is not available on this plan for {}".format(args.unavailable, args.host))
    return 0


if __name__ == "__main__":
    sys.exit(main())
