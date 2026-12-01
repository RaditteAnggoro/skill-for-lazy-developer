import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest

from scripts.measure_agent_usage import claude_project_dir, main, measure

SECRETS = ("SECRET-PROMPT", "cat secret-notes.txt", "TOPSECRET-OUTPUT", "OTHER-PROJECT-BODY")


def write_jsonl(path, events):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(e if isinstance(e, str) else json.dumps(e) for e in events) + "\n", encoding="utf-8")


def claude_request(request_id, model, usage, tools=()):
    return {"type": "assistant", "requestId": request_id,
            "message": {"model": model, "usage": usage, "content": list(tools)}}


class MeasureAgentUsageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.project = root / "work" / "demo.project"
        self.project.mkdir(parents=True)
        self.claude_home = root / "claude"
        self.codex_home = root / "codex"
        claude_dir = claude_project_dir(self.project.resolve(), self.claude_home)
        usage = {"input_tokens": 10, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 50, "output_tokens": 20}
        bash = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "cat secret-notes.txt"}}
        write_jsonl(claude_dir / "s1.jsonl", [
            {"type": "user", "message": {"content": "SECRET-PROMPT"}},
            claude_request("r1", "claude-opus-5-5", usage, [bash]),
            claude_request("r1", "claude-opus-5-5", usage),  # same request logged twice
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "TOPSECRET-OUTPUT", "is_error": True}]}},
            claude_request("r2", "claude-opus-5-5", usage),
            "{broken line",
        ])
        write_jsonl(claude_dir / "s1" / "subagents" / "agent-a.jsonl", [
            claude_request("r9", "claude-haiku-5-5", {"input_tokens": 5, "output_tokens": 7}),
            dict(claude_request("r10", "claude-haiku-5-5", {"input_tokens": 3, "output_tokens": 4}), effort="low"),
        ])
        meta = {"type": "session_meta", "payload": {"cwd": str(self.project.resolve()), "source": "cli"}}
        sub_meta = {"type": "session_meta", "payload": {"cwd": str(self.project.resolve() / "sub"),
                                                        "source": {"subagent": {"thread_spawn": {"depth": 1}}}}}
        write_jsonl(self.codex_home / "sessions" / "2026" / "a" / "rollout-1.jsonl", [
            meta,
            {"type": "event_msg", "payload": {"type": "task_started"}},
            {"type": "turn_context", "payload": {"model": "gpt-test-sol", "effort": "high"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec",
                                                  "input": "await tools.exec_command({cmd: 'cat secret-notes.txt'})"}},
            {"type": "token_usage_record", "payload": {"usage": {"input_tokens": 1000, "cached_input_tokens": 900,
                                                                 "output_tokens": 30, "reasoning_output_tokens": 12}}},
            {"type": "event_msg", "payload": {"type": "item_completed", "item": {
                "type": "CommandExecution", "command": "cat secret-notes.txt",
                "aggregated_output": "TOPSECRET-OUTPUT", "exit_code": 1}}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec",
                                                  "input": "await tools.write_stdin({session_id: 1, chars: ''})"}},
            {"type": "token_usage_record", "payload": {"usage": {"input_tokens": 1100, "cached_input_tokens": 1000,
                                                                 "output_tokens": 5}}},
        ])
        write_jsonl(self.codex_home / "sessions" / "2026" / "b" / "rollout-2.jsonl", [
            sub_meta,
            {"type": "turn_context", "payload": {"model": "gpt-test-luna", "effort": "low"}},
            {"type": "token_usage_record", "payload": {"usage": {"input_tokens": 200, "cached_input_tokens": 0,
                                                                 "output_tokens": 9}}},
        ])
        other = {"type": "session_meta", "payload": {"cwd": str(root / "work" / "demo.project-other")}}
        write_jsonl(self.codex_home / "sessions" / "2026" / "c" / "rollout-3.jsonl",
                    [other, "{OTHER-PROJECT-BODY not json", {"type": "token_usage_record"}])
        self.report = measure(self.project, self.claude_home, self.codex_home)

    def test_claude_requests_are_deduplicated_and_normalized(self):
        main_bucket = self.report["claude_code"]["main"]
        self.assertEqual(main_bucket["model_requests"], 2)
        self.assertEqual(main_bucket["tokens"], {"cache_write": 100, "input_cached": 2000,
                                                 "input_uncached": 20, "output": 40})
        self.assertEqual(main_bucket["user_turns"], 1)
        self.assertEqual(main_bucket["commands"], {"read": 1})
        self.assertEqual(main_bucket["command_failures"], 1)
        self.assertEqual(main_bucket["unreadable_lines"], 1)

    def test_subagents_are_counted_separately(self):
        self.assertEqual(self.report["claude_code"]["subagent"]["by_model"]["claude-haiku-5-5"]["requests"], 1)
        self.assertEqual(self.report["claude_code"]["subagent"]["by_model"]["claude-haiku-5-5 · low"]["output"], 4)
        codex_sub = self.report["codex"]["subagent"]
        self.assertEqual(codex_sub["sessions"], 1)
        self.assertEqual(codex_sub["by_model"]["gpt-test-luna · low"]["input_uncached"], 200)

    def test_codex_tokens_split_cached_input_and_track_model_effort(self):
        codex = self.report["codex"]["main"]
        self.assertEqual(codex["tokens"], {"cache_write": 0, "input_cached": 1900, "input_uncached": 200,
                                           "output": 35, "reasoning": 12})
        self.assertEqual(codex["by_model"]["gpt-test-sol · high"]["requests"], 2)
        self.assertEqual(codex["poll_only_calls"], 1)
        self.assertEqual(codex["command_failures"], 1)
        self.assertEqual(codex["command_output_bytes"], {"read": len("TOPSECRET-OUTPUT")})

    def test_other_project_rollouts_are_never_parsed(self):
        total_sessions = self.report["codex"]["main"]["sessions"] + self.report["codex"]["subagent"]["sessions"]
        self.assertEqual(total_sessions, 2)
        self.assertEqual(self.report["codex"]["main"]["unreadable_lines"], 0)

    def test_report_contains_no_transcript_text_or_full_paths(self):
        text = json.dumps(self.report)
        for secret in SECRETS:
            self.assertNotIn(secret, text)
        self.assertNotIn(str(self.project.parent), text)
        self.assertEqual(self.report["project"], "demo.project")

    def test_cli_prints_the_same_json(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = main(["--project", str(self.project), "--claude-home", str(self.claude_home),
                         "--codex-home", str(self.codex_home)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stream.getvalue()), json.loads(json.dumps(self.report)))

    def test_missing_homes_yield_empty_buckets(self):
        empty = measure(self.project, Path(self.tmp.name) / "none", Path(self.tmp.name) / "none")
        self.assertEqual(empty["claude_code"]["main"]["sessions"], 0)
        self.assertEqual(empty["codex"]["main"]["model_requests"], 0)


if __name__ == "__main__":
    unittest.main()
