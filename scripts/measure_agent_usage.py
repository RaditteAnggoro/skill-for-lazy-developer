"""Aggregate token and tool usage from local Claude Code and Codex transcripts for one project.

Only the project's own transcripts are read. Codex rollouts are selected by their first
(session_meta) line; the body of an out-of-scope rollout is never parsed. Output contains
aggregates only: no prompt, command, path outside the project, or tool output text.

Token fields are normalized across hosts:
  input_uncached  Claude input_tokens;           Codex input_tokens - cached_input_tokens
  input_cached    Claude cache_read_input_tokens; Codex cached_input_tokens
  cache_write     Claude cache_creation_input_tokens; Codex cache_write_input_tokens
  output          output_tokens (Codex output includes reasoning)
  reasoning       Codex reasoning_output_tokens (not reported by Claude Code transcripts)
"""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

TOKEN_FIELDS = ("input_uncached", "input_cached", "cache_write", "output", "reasoning")
BUILD_TEST = re.compile(r"\b(unittest|pytest|validate_skills|build_release|mvn|mvnw|gradle|gradlew|"
                        r"npm (run )?test|npx playwright|node --test|run_[a-z_]+evals?|run_[a-z_]+benchmark)\b")


def categorize(command):
    text = " " + command
    if BUILD_TEST.search(text):
        return "build_test"
    if re.search(r"[\s|;(]git\s", text):
        return "git"
    if re.search(r"[\s|;(](rg|grep|find|fd|ag)\s", text):
        return "search"
    if re.search(r"[\s|;(](cat|sed|head|tail|nl|less|wc)\s", text):
        return "read"
    if re.search(r"[\s|;(]ls(\s|$)", text):
        return "list"
    return "other"


def new_bucket():
    return {"sessions": 0, "user_turns": 0, "model_requests": 0, "tokens": Counter(),
            "by_model": {}, "tool_calls": Counter(), "commands": Counter(),
            "command_output_bytes": Counter(), "poll_only_calls": 0, "command_failures": 0,
            "unreadable_lines": 0}


def add_tokens(bucket, key, tokens):
    bucket["model_requests"] += 1
    entry = bucket["by_model"].setdefault(key, {"requests": 0})
    entry["requests"] += 1
    # Only fields the host reports are added; an unreported field is absent, not zero.
    for field in TOKEN_FIELDS:
        if field in tokens:
            bucket["tokens"][field] += tokens[field]
            entry[field] = entry.get(field, 0) + tokens[field]


def iter_json_lines(path, bucket):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                yield json.loads(line)
            except ValueError:
                bucket["unreadable_lines"] += 1


def claude_project_dir(project, claude_home):
    return Path(claude_home) / "projects" / re.sub(r"[^A-Za-z0-9-]", "-", str(project))


def claude_tokens(usage):
    return {"input_uncached": usage.get("input_tokens") or 0,
            "input_cached": usage.get("cache_read_input_tokens") or 0,
            "cache_write": usage.get("cache_creation_input_tokens") or 0,
            "output": usage.get("output_tokens") or 0}


def claude_file(path, bucket):
    bucket["sessions"] += 1
    requests = {}
    errors = {}
    commands = {}
    for event in iter_json_lines(path, bucket):
        message = event.get("message") or {}
        content = message.get("content")
        if event.get("type") == "user":
            blocks = content if isinstance(content, list) else []
            results = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"]
            for block in results:
                body = block.get("content")
                text = body if isinstance(body, str) else "".join(
                    part.get("text", "") for part in body or [] if isinstance(part, dict))
                category = commands.get(block.get("tool_use_id"))
                if category:
                    bucket["command_output_bytes"][category] += len(text.encode("utf-8", "ignore"))
                errors[block.get("tool_use_id")] = bool(block.get("is_error"))
            if not results and not event.get("isMeta"):
                bucket["user_turns"] += 1
        elif event.get("type") == "assistant":
            key = event.get("requestId") or event.get("uuid")
            model = message.get("model") or "unknown"
            effort = event.get("effort") or event.get("perTurnEffort")
            # Claude Code records the request's effort on the assistant event; older transcripts do not.
            request = requests.setdefault(key, {"model": "{} · {}".format(model, effort) if effort else model,
                                                "usage": None})
            if isinstance(message.get("usage"), dict):
                request["usage"] = message["usage"]
            for block in content or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    bucket["tool_calls"][block.get("name") or "unknown"] += 1
                    if block.get("name") == "Bash":
                        category = categorize(str((block.get("input") or {}).get("command", "")))
                        bucket["commands"][category] += 1
                        commands[block.get("id")] = category
    for request in requests.values():
        if request["usage"]:
            add_tokens(bucket, request["model"], claude_tokens(request["usage"]))
    bucket["command_failures"] += sum(1 for tool_id, failed in errors.items() if failed and tool_id in commands)


def scan_claude(project, claude_home):
    main, subagent = new_bucket(), new_bucket()
    directory = claude_project_dir(project, claude_home)
    if directory.is_dir():
        for path in sorted(directory.glob("*.jsonl")):
            claude_file(path, main)
        for path in sorted(directory.glob("*/subagents/*.jsonl")):
            claude_file(path, subagent)
    return {"main": main, "subagent": subagent}


def codex_tokens(usage):
    total = usage.get("input_tokens") or 0
    cached = usage.get("cached_input_tokens") or 0
    return {"input_uncached": max(0, total - cached), "input_cached": cached,
            "cache_write": usage.get("cache_write_input_tokens") or 0,
            "output": usage.get("output_tokens") or 0,
            "reasoning": usage.get("reasoning_output_tokens") or 0}


def in_project(cwd, project):
    project = os.path.normpath(str(project))
    cwd = os.path.normpath(str(cwd or ""))
    return cwd == project or cwd.startswith(project + os.sep)


def codex_file(handle, bucket):
    bucket["sessions"] += 1
    current = "unknown"
    for line in handle:
        try:
            event = json.loads(line)
        except ValueError:
            bucket["unreadable_lines"] += 1
            continue
        payload = event.get("payload") or {}
        kind = event.get("type")
        subtype = payload.get("type")
        if kind == "turn_context":
            current = "{} · {}".format(payload.get("model") or "unknown", payload.get("effort") or "default")
        elif kind == "event_msg" and subtype == "task_started":
            bucket["user_turns"] += 1
        elif kind == "token_usage_record":
            add_tokens(bucket, current, codex_tokens(payload.get("usage") or {}))
        elif subtype in ("custom_tool_call", "function_call"):
            name = payload.get("name") or "unknown"
            bucket["tool_calls"][name] += 1
            functions = set(re.findall(r"\btools\.([A-Za-z_]\w*)", payload.get("input") or ""))
            if functions == {"write_stdin"}:
                bucket["poll_only_calls"] += 1
        elif kind == "event_msg" and subtype == "item_completed":
            item = payload.get("item") or {}
            if item.get("type") == "CommandExecution":
                command = item.get("command") or ""
                command = " ".join(map(str, command)) if isinstance(command, list) else str(command)
                category = categorize(command)
                bucket["commands"][category] += 1
                bucket["command_output_bytes"][category] += len((item.get("aggregated_output") or "").encode("utf-8", "ignore"))
                if item.get("exit_code") not in (0, None):
                    bucket["command_failures"] += 1
            elif item.get("type") == "McpToolCall":
                bucket["tool_calls"]["mcp:" + str(item.get("server"))] += 1


def scan_codex(project, codex_home):
    main, subagent = new_bucket(), new_bucket()
    for path in sorted(Path(codex_home, "sessions").glob("**/rollout-*.jsonl")):
        with open(path, encoding="utf-8", errors="replace") as handle:
            try:
                meta = json.loads(handle.readline()).get("payload") or {}
            except ValueError:
                continue
            if not in_project(meta.get("cwd"), project):
                continue  # header only; the body of another project's rollout is never read
            source = meta.get("source")
            target = subagent if isinstance(source, dict) and "subagent" in source else main
            codex_file(handle, target)
    return {"main": main, "subagent": subagent}


def finish(bucket):
    out = dict(bucket)
    for key in ("tokens", "tool_calls", "commands", "command_output_bytes"):
        out[key] = dict(sorted(bucket[key].items()))
    out["by_model"] = dict(sorted(bucket["by_model"].items()))
    return out


def measure(project, claude_home, codex_home):
    project = Path(project).resolve()
    report = {"project": project.name, "claude_code": scan_claude(project, claude_home),
              "codex": scan_codex(project, codex_home)}
    for host in ("claude_code", "codex"):
        report[host] = {role: finish(bucket) for role, bucket in report[host].items()}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--claude-home", type=Path, default=Path.home() / ".claude")
    parser.add_argument("--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"))
    args = parser.parse_args(argv)
    json.dump(measure(args.project, args.claude_home, args.codex_home), sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
