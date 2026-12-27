import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agent_notifier as an
import install


class TestPayloadParsing(unittest.TestCase):
    def setUp(self):
        self.cfg = an.load_config()

    def test_antigravity_normal_and_cancel(self):
        self.assertIsNone(
            an.parse_hook_payload("antigravity", {"terminationReason": "USER_CANCELED"}, self.cfg, "en")
        )
        res = an.parse_hook_payload(
            "antigravity",
            {"terminationReason": "NO_TOOL_CALL", "lastUserInput": "Fix unit tests", "workspacePaths": [r"C:\dev\demo-app"]},
            self.cfg,
            "en",
        )
        self.assertIsNotNone(res)
        self.assertEqual(res["source"], "antigravity")
        self.assertEqual(res["project"], "demo-app")
        self.assertEqual(res["status"], "Done")
        self.assertEqual(res["summary"], "Task: Fix unit tests")

    def test_codex_zh_summary_cleaning(self):
        res = an.parse_hook_payload(
            "codex",
            {"hook_event_name": "Stop", "last_assistant_message": "## 已完成\n```py\nprint(1)\n```\n修改完毕。", "cwd": r"D:\repo\my-proj"},
            self.cfg,
            "zh",
        )
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "已完成")
        self.assertEqual(res["project"], "my-proj")
        self.assertIn("[code]", res["summary"])
        self.assertIn("修改完毕", res["summary"])

    def test_claude_stop_hook_active_and_transcript_fallback(self):
        self.assertIsNone(
            an.parse_hook_payload("claude", {"stop_hook_active": True, "last_assistant_message": "loop"}, self.cfg, "en")
        )
        with tempfile.TemporaryDirectory() as td:
            tr = Path(td) / "session.jsonl"
            tr.write_text(
                json.dumps({"message": {"role": "assistant", "content": [{"type": "text", "text": "All 12 tests passed."}]}}) + "\n",
                encoding="utf-8",
            )
            res = an.parse_hook_payload(
                "claude",
                {"hook_event_name": "Stop", "cwd": r"C:\src\api-server", "transcript_path": str(tr)},
                self.cfg,
                "en",
            )
            self.assertIsNotNone(res)
            self.assertEqual(res["source"], "claude")
            self.assertEqual(res["project"], "api-server")
            self.assertEqual(res["summary"], "All 12 tests passed.")

    def test_antigravity_subagent_filtering(self):
        with tempfile.TemporaryDirectory() as td:
            tr = Path(td) / "transcript.jsonl"
            tr.write_text(
                json.dumps({
                    "step_index": 0,
                    "source": "SYSTEM",
                    "type": "SYSTEM_MESSAGE",
                    "content": "<SYSTEM_MESSAGE>\n[Message] sender=parent-uuid content=Do work\n</SYSTEM_MESSAGE>",
                }) + "\n",
                encoding="utf-8",
            )
            payload = {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(tr), "cwd": r"C:\dev\demo"}
            self.assertIsNone(an.parse_hook_payload("antigravity", payload, self.cfg, "zh"))
            cfg_on = dict(self.cfg, notify_subagents=True)
            res = an.parse_hook_payload("antigravity", payload, cfg_on, "zh")
            self.assertIsNotNone(res)
            self.assertTrue(res["is_subagent"])
            self.assertEqual(res["status"], "子任务完成")

    def test_dsh_error_and_abort(self):
        self.assertIsNone(an.parse_hook_payload("dsh", {"reason": "aborted"}, self.cfg, "en"))
        res = an.parse_hook_payload(
            "dsh",
            {"reason": "error", "error": "Gateway timeout", "cwd": r"C:\src\demo", "session_title": "Audit run"},
            self.cfg,
            "zh",
        )
        self.assertTrue(res["is_error"])
        self.assertEqual(res["status"], "异常中断")
        self.assertEqual(res["summary"], "Gateway timeout")
        self.assertEqual(res["title_hint"], "Audit run")

    def test_deep_links_and_window_matching(self):
        # Codex thread deep link
        c = an.parse_hook_payload("codex", {"session_id": "01a2a8cd-ea1d-7c50-82ac-287c0dabd99f", "last_assistant_message": "ok"}, self.cfg, "en")
        self.assertEqual(c["deep_link"], "codex://threads/01a2a8cd-ea1d-7c50-82ac-287c0dabd99f")
        # WorkBuddy chat deep link
        w = an.parse_hook_payload("workbuddy", {"session_id": "chat_987654321", "last_assistant_message": "ok"}, self.cfg, "en")
        self.assertEqual(w["deep_link"], "workbuddy://chat/chat_987654321")
        # Claude Desktop local session resolver
        self.assertEqual(an.build_deep_link("claude", {"session_id": "local_abc-123"}), "claude://code/continue?session=local_abc-123")
        with tempfile.TemporaryDirectory() as td:
            meta_dir = Path(td) / "claude-code-sessions"
            meta_dir.mkdir()
            (meta_dir / "local_xyz-999.json").write_text(
                json.dumps({"sessionId": "local_xyz-999", "cliSessionId": "uuid-1111-2222"}),
                encoding="utf-8",
            )
            link = an.build_deep_link("claude", {"session_id": "uuid-1111-2222"}, claude_search_roots=[Path(td)])
            self.assertEqual(link, "claude://code/continue?session=local_xyz-999")
        # Reject unsafe characters in IDs
        self.assertEqual(an.build_deep_link("codex", {"session_id": "../evil?x=1"}), "")
        # Project & session-title window selection
        wins = [(101, "Alpha - proj-a - Antigravity"), (202, "Beta - proj-b - Antigravity")]
        self.assertEqual(an._pick_best_window(wins, project="proj-b"), 202)
        self.assertEqual(an._pick_best_window(wins, title_hint="Alpha"), 101)
        self.assertEqual(an._pick_best_window(wins, project="missing"), 101)
        # Pure desktop client scope: claude does not target Windows Terminal
        self.assertEqual(self.cfg["clients"]["claude"]["exe_names"], ["claude.exe"])
        # Default card layout is single (Option 4), with dual (Option 1) optional
        self.assertEqual(self.cfg["layout"], "single")

    def test_error_reasons_and_per_client_sound(self):
        # Limit/blocked termination reasons trigger red error cards
        ag_lim = an.parse_hook_payload("antigravity", {"terminationReason": "MAX_INVOCATIONS", "cwd": r"C:\dev\demo"}, self.cfg, "zh")
        self.assertIsNotNone(ag_lim)
        self.assertTrue(ag_lim["is_error"])
        self.assertEqual(ag_lim["status"], "异常中断")
        self.assertIn("调用次数", ag_lim["summary"])

        dsh_tok = an.parse_hook_payload("dsh", {"reason": "max-tokens", "cwd": r"C:\dev\demo"}, self.cfg, "en")
        self.assertTrue(dsh_tok["is_error"])
        self.assertEqual(dsh_tok["status"], "Error")

        # Antigravity transcript tail: model unavailable (ends on USER_INPUT) or ERROR_MESSAGE -> red error card
        with tempfile.TemporaryDirectory() as td:
            tr_no_reply = Path(td) / "no_reply.jsonl"
            tr_no_reply.write_text(
                json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE", "content": "hi"}) + "\n",
                encoding="utf-8",
            )
            r1 = an.parse_hook_payload(
                "antigravity",
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(tr_no_reply), "cwd": r"C:\dev\demo"},
                self.cfg,
                "zh",
            )
            self.assertTrue(r1["is_error"])
            self.assertEqual(r1["status"], "异常中断")
            self.assertIn("模型不可用", r1["summary"])

            tr_api_err = Path(td) / "api_err.jsonl"
            tr_api_err.write_text(
                json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE"}) + "\n"
                + json.dumps({"step_index": 1, "source": "SYSTEM", "type": "ERROR_MESSAGE", "status": "DONE", "error": "API error: unexpected EOF"}) + "\n",
                encoding="utf-8",
            )
            r2 = an.parse_hook_payload(
                "antigravity",
                {"terminationReason": "TERMINAL_STEP_TYPE", "transcriptPath": str(tr_api_err), "cwd": r"C:\dev\demo"},
                self.cfg,
                "en",
            )
            self.assertTrue(r2["is_error"])
            self.assertIn("unexpected EOF", r2["summary"])

            tr_ok = Path(td) / "ok.jsonl"
            tr_ok.write_text(
                json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE"}) + "\n"
                + json.dumps({"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": "Done."}) + "\n",
                encoding="utf-8",
            )
            r3 = an.parse_hook_payload(
                "antigravity",
                {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(tr_ok), "lastUserInput": "Run checks", "cwd": r"C:\dev\demo", "fullyIdle": True},
                self.cfg,
                "en",
            )
            self.assertFalse(r3["is_error"])
            self.assertEqual(r3["status"], "Done")

            # Main agent yielding an interim update while background subagents are still running (fullyIdle=False)
            self.assertIsNone(
                an.parse_hook_payload(
                    "antigravity",
                    {"terminationReason": "NO_TOOL_CALL", "transcriptPath": str(tr_ok), "fullyIdle": False, "cwd": r"C:\dev\demo"},
                    self.cfg,
                    "zh",
                )
            )
            # Still show red error card even if fullyIdle=False when the main turn itself errored
            r_err_busy = an.parse_hook_payload(
                "antigravity",
                {"terminationReason": "ERROR", "error": "Main failed", "fullyIdle": False, "cwd": r"C:\dev\demo"},
                self.cfg,
                "zh",
            )
            self.assertIsNotNone(r_err_busy)
            self.assertTrue(r_err_busy["is_error"])

        # Global sound default off, per-client override supported
        self.assertEqual(an.resolve_sound_setting("workbuddy", False, self.cfg), (False, ""))
        cfg_wb = json.loads(json.dumps(self.cfg))
        cfg_wb["clients"]["workbuddy"]["sound"] = True
        self.assertEqual(
            an.resolve_sound_setting("workbuddy", False, cfg_wb),
            (True, "Windows Notify System Generic.wav"),
        )
        self.assertEqual(
            an.resolve_sound_setting("workbuddy", True, cfg_wb),
            (True, "Windows Notify Messaging.wav"),
        )
        self.assertEqual(
            an.resolve_sound_setting("workbuddy", False, cfg_wb, is_attention=True),
            (True, "Windows Notify Messaging.wav"),
        )
        self.assertEqual(an.resolve_sound_setting("codex", False, cfg_wb), (False, ""))

    def test_approval_and_decision_events_and_card_merging(self):
        # 1. Claude / Codex / WorkBuddy PermissionRequest -> approval card
        a_cmd = an.parse_hook_payload(
            "codex",
            {
                "hook_event_name": "PermissionRequest",
                "thread_id": "thread-100",
                "tool_name": "Bash",
                "tool_input": {"command": "git push origin main"},
                "cwd": r"C:\dev\demo",
            },
            self.cfg,
            "zh",
        )
        self.assertIsNotNone(a_cmd)
        self.assertTrue(a_cmd["is_attention"])
        self.assertEqual(a_cmd["attention_type"], "approval")
        self.assertEqual(a_cmd["status"], "待审批")
        self.assertIn("git push origin main", a_cmd["summary"])
        self.assertEqual(a_cmd["deep_link"], "codex://threads/thread-100")

        # 2. ExitPlanMode PermissionRequest -> decision card
        a_plan = an.parse_hook_payload(
            "claude",
            {"hook_event_name": "PermissionRequest", "tool_name": "ExitPlanMode", "session_id": "s1", "cwd": r"C:\dev\demo"},
            self.cfg,
            "en",
        )
        self.assertIsNotNone(a_plan)
        self.assertEqual(a_plan["attention_type"], "decision")
        self.assertEqual(a_plan["status"], "Decision")
        self.assertIn("Plan ready", a_plan["summary"])

        # 3. Antigravity PreToolUse ask_question -> decision card; unrelated PreToolUse ignored
        ag_q = an.parse_hook_payload(
            "antigravity",
            {
                "hookEventName": "PreToolUse",
                "conversationId": "conv-9",
                "toolCall": {
                    "name": "ask_question",
                    "args": {"questions": [{"question": "Which export format do you prefer?"}]},
                },
                "cwd": r"C:\dev\demo",
            },
            self.cfg,
            "en",
        )
        self.assertIsNotNone(ag_q)
        self.assertEqual(ag_q["attention_type"], "decision")
        self.assertIn("Which export format", ag_q["summary"])
        self.assertIsNone(
            an.parse_hook_payload(
                "antigravity",
                {"hookEventName": "PreToolUse", "toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}},
                self.cfg,
                "en",
            )
        )

        # 4. Codex PreToolUse request_user_input & DSH ask_user_question
        cx_q = an.parse_hook_payload(
            "codex",
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "request_user_input",
                "tool_input": {"questions": [{"question": "选择方案 A 还是方案 B？"}]},
                "thread_id": "thread-200",
                "cwd": r"C:\dev\demo",
            },
            self.cfg,
            "zh",
        )
        self.assertIsNotNone(cx_q)
        self.assertEqual(cx_q["status"], "待决策")
        self.assertIn("选择方案 A", cx_q["summary"])

        dsh_app = an.parse_hook_payload(
            "dsh",
            {"event_kind": "approval", "session_id": "d1", "command": "rm -rf dist", "cwd": r"C:\dev\demo"},
            self.cfg,
            "zh",
        )
        self.assertIsNotNone(dsh_app)
        self.assertEqual(dsh_app["status"], "待审批")
        self.assertIn("rm -rf dist", dsh_app["summary"])

        # 5. Notification hook: permission_prompt & elicitation_dialog alert; idle_prompt ignored (never falls through to Done)
        n_perm = an.parse_hook_payload(
            "claude",
            {
                "hook_event_name": "Notification",
                "notification_type": "permission_prompt",
                "message": "Claude needs permission to run Bash",
                "session_id": "s-dup",
            },
            self.cfg,
            "en",
        )
        self.assertIsNotNone(n_perm)
        self.assertEqual(n_perm["attention_type"], "approval")
        n_elicit = an.parse_hook_payload(
            "workbuddy",
            {"hook_event_name": "Notification", "notification_type": "elicitation_dialog", "message": "Provide API scope"},
            self.cfg,
            "en",
        )
        self.assertIsNotNone(n_elicit)
        self.assertEqual(n_elicit["attention_type"], "decision")
        self.assertIsNone(
            an.parse_hook_payload(
                "claude",
                {"hook_event_name": "Notification", "notification_type": "idle_prompt", "message": "Idle"},
                self.cfg,
                "en",
            )
        )

        # 6. notify_attention=False disables attention cards without disabling Stop cards
        cfg_no_att = json.loads(json.dumps(self.cfg))
        cfg_no_att["notify_attention"] = False
        self.assertIsNone(
            an.parse_hook_payload(
                "codex",
                {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "ls"}},
                cfg_no_att,
                "en",
            )
        )

        # 7. _merge_cards deduplicates repeated attention cards and clears stale attention when session finishes
        first_att = an.parse_hook_payload(
            "codex",
            {"hook_event_name": "PermissionRequest", "thread_id": "t-merge", "tool_name": "Bash", "tool_input": {"command": "npm test"}},
            self.cfg,
            "en",
        )
        second_att = an.parse_hook_payload(
            "codex",
            {"hook_event_name": "Notification", "notification_type": "permission_prompt", "thread_id": "t-merge", "message": "Still waiting"},
            self.cfg,
            "en",
        )
        done_same = an.parse_hook_payload(
            "codex",
            {"hook_event_name": "Stop", "thread_id": "t-merge", "last_assistant_message": "All done"},
            self.cfg,
            "en",
        )
        merged = an._merge_cards([], [first_att], 6)
        merged = an._merge_cards(merged, [second_att], 6)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["summary"], "Still waiting")
        merged = an._merge_cards(merged, [done_same], 6)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["kind"], "done")

    def test_multimonitor_reanchor_logic(self):
        # 4K primary (3840x2064 work) -> vertical 2K only (1600x2464) -> back to 4K primary
        w4k = (0, 0, 3840, 2064)
        w2k = (0, 0, 1600, 2464)
        r4k = an._compute_bottom_right_rect(w4k, 768, 300, 32)
        self.assertEqual(r4k, (3040, 1732, 3808, 2032))
        r2k = an._compute_bottom_right_rect(w2k, 768, 300, 32)
        self.assertEqual(r2k, (800, 2132, 1568, 2432))

        # No movement, same work area -> no reanchor needed
        self.assertFalse(an._needs_reanchor(w4k, w4k, r4k, r4k))
        # Display work area changed (4K disconnected -> 2K only) -> must reanchor
        self.assertTrue(an._needs_reanchor(w4k, w2k, r4k, r4k))
        # Display returned to 4K, Windows left popup stranded at old 2K coordinates -> must reanchor
        self.assertTrue(an._needs_reanchor(w4k, w4k, (800, 2132, 1568, 2432), r4k))
        # If OS clamped window to a different spot on previous attempt, don't loop until moved or work changes
        self.assertFalse(an._needs_reanchor(w4k, w4k, (2900, 1700, 3668, 2000), r4k, last_failed_pos=(2900, 1700)))
        self.assertTrue(an._needs_reanchor(w4k, w2k, (2900, 1700, 3668, 2000), r4k, last_failed_pos=(2900, 1700)))


class TestInstallerRoundTrip(unittest.TestCase):
    def test_standard_hook_idempotent_install_and_uninstall(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "settings.json"
            p.write_text(
                json.dumps({"theme": "auto", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo keep"}]}]}}),
                encoding="utf-8",
            )
            cmd = "C:/Python/python.exe -X utf8 C:/tools/agent_notifier.py --hook claude"
            sub_cmd = cmd + " --subagent"
            app_cmd = cmd + " --event approval"
            dec_cmd = cmd + " --event decision"
            not_cmd = cmd + " --event notification"
            install.install_standard_stop_hook(
                p, "claude", cmd, subagent_cmd=sub_cmd, approval_cmd=app_cmd, decision_cmd=dec_cmd, notification_cmd=not_cmd
            )
            install.install_standard_stop_hook(
                p, "claude", cmd, subagent_cmd=sub_cmd, approval_cmd=app_cmd, decision_cmd=dec_cmd, notification_cmd=not_cmd
            )  # idempotent
            data = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(data["theme"], "auto")
            self.assertEqual(len(data["hooks"]["Stop"]), 2)
            self.assertEqual(len(data["hooks"]["SubagentStop"]), 1)
            self.assertEqual(len(data["hooks"]["PermissionRequest"]), 1)
            self.assertEqual(data["hooks"]["PreToolUse"][0]["matcher"], "AskUserQuestion")
            self.assertIn("permission_prompt", data["hooks"]["Notification"][0]["matcher"])

            # Codex must NOT receive a Notification hook key (strict schema parser)
            cx = Path(td) / "codex_hooks.json"
            install.install_standard_stop_hook(
                cx, "codex", cmd, subagent_cmd=sub_cmd, approval_cmd=app_cmd, decision_cmd=dec_cmd, notification_cmd=not_cmd
            )
            cx_data = json.loads(cx.read_text(encoding="utf-8"))
            self.assertIn("PermissionRequest", cx_data["hooks"])
            self.assertEqual(cx_data["hooks"]["PreToolUse"][0]["matcher"], "request_user_input")
            self.assertNotIn("Notification", cx_data["hooks"])

            install.uninstall_standard_stop_hook(p)
            data2 = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(len(data2["hooks"]["Stop"]), 1)
            for ev in ("SubagentStop", "PermissionRequest", "PreToolUse", "Notification"):
                self.assertNotIn(ev, data2["hooks"])
            self.assertEqual(data2["hooks"]["Stop"][0]["hooks"][0]["command"], "echo keep")

    def test_antigravity_and_dsh_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            ag = Path(td) / "hooks.json"
            ag.write_text(json.dumps({"other-hook": {"enabled": True}}), encoding="utf-8")
            install.install_antigravity_hook(
                ag,
                "python agent_notifier.py --hook antigravity",
                decision_cmd="python agent_notifier.py --hook antigravity --event decision",
            )
            ag_data = json.loads(ag.read_text(encoding="utf-8"))
            self.assertIn("agent-notifier", ag_data)
            self.assertEqual(ag_data["agent-notifier"]["PreToolUse"][0]["matcher"], "ask_question")
            install.uninstall_antigravity_hook(ag)
            restored = json.loads(ag.read_text(encoding="utf-8"))
            self.assertNotIn("agent-notifier", restored)
            self.assertIn("other-hook", restored)

            yml = Path(td) / "cordis.patch.yml"
            yml.write_text("- id: ui-theme\n  config:\n    fontSize: 16\n", encoding="utf-8")
            plug_out = Path(td) / "dsh.local.mjs"
            install.install_dsh_plugin(yml, Path(r"C:\Py\python.exe"), Path(r"C:\app\agent_notifier.py"), plug_out)
            self.assertTrue(plug_out.exists())
            self.assertIn("id: agent-notifier", yml.read_text(encoding="utf-8"))
            install.uninstall_dsh_plugin(yml, plug_out)
            self.assertFalse(plug_out.exists())
            self.assertNotIn("id: agent-notifier", yml.read_text(encoding="utf-8"))
            self.assertIn("id: ui-theme", yml.read_text(encoding="utf-8"))

            # ensure_user_config creates config.json once and preserves existing user edits
            user_cfg = Path(td) / "config.json"
            install.ensure_user_config(ROOT / "config.default.json", user_cfg)
            self.assertTrue(user_cfg.exists())
            user_cfg.write_text('{"layout": "dual"}\n', encoding="utf-8")
            install.ensure_user_config(ROOT / "config.default.json", user_cfg)
            self.assertIn('"dual"', user_cfg.read_text(encoding="utf-8"))


class TestRepositoryHygiene(unittest.TestCase):
    def test_no_third_party_icons_or_hardcoded_user_paths_in_tracked_files(self):
        # icons/ must only contain README.md (no committed PNG/ICO brand assets)
        tracked_icons = [p.name for p in (ROOT / "icons").iterdir() if p.suffix.lower() in (".png", ".ico", ".webp")]
        self.assertEqual(tracked_icons, [])
        user_path_re = re.compile(r"[A-Za-z]:[/\\]Users[/\\][^/\\]+", re.IGNORECASE)
        for rel in ("agent_notifier.py", "extract_icons.py", "install.py", "config.default.json", "plugins/dsh_task_done_plugin.mjs"):
            txt = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIsNone(user_path_re.search(txt), f"Hardcoded user path found in {rel}")


class TestChildEnvSanitizing(unittest.TestCase):
    def test_strips_electron_run_as_node_for_spawned_children(self):
        old = {k: os.environ.get(k) for k in an.CHILD_ENV_STRIP}
        try:
            os.environ["ELECTRON_RUN_AS_NODE"] = "1"
            os.environ["NODE_OPTIONS"] = "--require=shim"
            os.environ["KEEP_ME"] = "1"
            an.sanitize_child_env()
            self.assertNotIn("ELECTRON_RUN_AS_NODE", os.environ)
            self.assertNotIn("NODE_OPTIONS", os.environ)
            self.assertEqual(os.environ.get("KEEP_ME"), "1")
        finally:
            for k in an.CHILD_ENV_STRIP:
                if old[k] is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old[k]
            os.environ.pop("KEEP_ME", None)


if __name__ == "__main__":
    unittest.main()
