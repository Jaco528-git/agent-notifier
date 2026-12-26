"""One-command installer / uninstaller for Agent Notifier on Windows.

Automatically detects installed AI coding agents, registers Stop hooks (or the
DeepSeek Harness plugin) without overwriting unrelated hooks, backs up modified
config files, and extracts official icons from locally installed clients.

Usage:
  python install.py                              Auto-detect & install
  python install.py --clients codex,claude       Install selected clients only
  python install.py --dry-run                    Preview changes without writing
  python install.py --uninstall                  Remove Agent Notifier hooks
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
NOTIFIER_SCRIPT = ROOT_DIR / "agent_notifier.py"
DSH_PLUGIN_TEMPLATE = ROOT_DIR / "plugins" / "dsh_task_done_plugin.mjs"
DSH_PLUGIN_LOCAL = ROOT_DIR / "plugins" / "dsh_task_done_plugin.local.mjs"
DEFAULT_CONFIG = ROOT_DIR / "config.default.json"
USER_CONFIG = ROOT_DIR / "config.json"

ALL_CLIENTS = ("codex", "claude", "antigravity", "dsh", "workbuddy")
MARKER_TOKEN = "agent_notifier.py"


def _posix(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/")


def _hook_command(
    client: str,
    python_exe: Path,
    script_path: Path,
    subagent: bool = False,
    event: str = "",
) -> str:
    py = _posix(python_exe)
    sc = _posix(script_path)
    py_q = f'"{py}"' if " " in py else py
    sc_q = f'"{sc}"' if " " in sc else sc
    extra = ""
    if subagent:
        extra += " --subagent"
    if event:
        extra += f" --event {event}"
    return f"{py_q} -X utf8 {sc_q} --hook {client}{extra}"


def _backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = path.with_name(f"{path.name}.bak-{stamp}")
    shutil.copy2(path, bak)
    return bak


def _load_json_dict(path: Path) -> dict:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _is_our_hook(entry: dict) -> bool:
    if not isinstance(entry, dict):
        return False
    cmd = str(entry.get("command") or "")
    return MARKER_TOKEN in cmd.replace("\\", "/")


def _clean_hook_event_list(event_list: list) -> tuple[list, bool]:
    changed = False
    cleaned = []
    for grp in event_list:
        if isinstance(grp, dict) and isinstance(grp.get("hooks"), list):
            kept = [h for h in grp["hooks"] if not _is_our_hook(h)]
            if len(kept) != len(grp["hooks"]):
                changed = True
            if kept:
                grp = dict(grp)
                grp["hooks"] = kept
                cleaned.append(grp)
        else:
            cleaned.append(grp)
    return cleaned, changed


def _upsert_hook_group(hooks: dict, event_name: str, command: str, matcher: str | None = None) -> None:
    ev_list = hooks.setdefault(event_name, [])
    if not isinstance(ev_list, list):
        raise ValueError(f"Unexpected hooks.{event_name} type")
    cleaned, _ = _clean_hook_event_list(ev_list)
    entry: dict = {"hooks": [{"type": "command", "command": command, "timeout": 10}]}
    if matcher is not None:
        entry["matcher"] = matcher
    cleaned.append(entry)
    hooks[event_name] = cleaned


def install_standard_stop_hook(
    config_path: Path,
    client: str,
    cmd: str,
    dry_run: bool = False,
    subagent_cmd: str | None = None,
    approval_cmd: str | None = None,
    decision_cmd: str | None = None,
    notification_cmd: str | None = None,
) -> str:
    """Install Stop, SubagentStop, approval (PermissionRequest), and decision hooks
    into Codex (~/.codex/hooks.json), Claude (~/.claude/settings.json), or
    WorkBuddy (~/.workbuddy/settings.json)."""
    data = _load_json_dict(config_path)
    hooks = data.setdefault("hooks", {})

    _upsert_hook_group(hooks, "Stop", cmd)

    if subagent_cmd:
        _upsert_hook_group(hooks, "SubagentStop", subagent_cmd)
    elif isinstance(hooks.get("SubagentStop"), list):
        sub_clean, _ = _clean_hook_event_list(hooks["SubagentStop"])
        if sub_clean:
            hooks["SubagentStop"] = sub_clean
        else:
            hooks.pop("SubagentStop", None)

    if approval_cmd:
        _upsert_hook_group(hooks, "PermissionRequest", approval_cmd)

    if decision_cmd:
        if client == "codex":
            decision_matcher = "request_user_input"
        elif client == "workbuddy":
            decision_matcher = "AskUserQuestion|QuestionRequest"
        else:
            decision_matcher = "AskUserQuestion"
        _upsert_hook_group(hooks, "PreToolUse", decision_cmd, matcher=decision_matcher)

    # Codex does not define a Notification hook event; register Notification only for Claude/WorkBuddy.
    if notification_cmd and client in ("claude", "workbuddy"):
        _upsert_hook_group(
            hooks,
            "Notification",
            notification_cmd,
            matcher="permission_prompt|elicitation_dialog|elicitation_url_dialog",
        )

    if dry_run:
        return f"[dry-run] would update {config_path}"
    bak = _backup(config_path)
    _write_json(config_path, data)
    return f"installed -> {config_path}" + (f" (backup: {bak.name})" if bak else "")


def uninstall_standard_stop_hook(config_path: Path, dry_run: bool = False) -> str:
    if not config_path.exists():
        return "not found (skipped)"
    data = _load_json_dict(config_path)
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return "no hooks (skipped)"

    any_changed = False
    for ev in ("Stop", "SubagentStop", "PermissionRequest", "PreToolUse", "Notification"):
        if isinstance(hooks.get(ev), list):
            cleaned, changed = _clean_hook_event_list(hooks[ev])
            if changed:
                any_changed = True
                if cleaned:
                    hooks[ev] = cleaned
                else:
                    hooks.pop(ev, None)

    if not any_changed:
        return "no agent-notifier entry found"
    if not hooks:
        data.pop("hooks", None)

    if dry_run:
        return f"[dry-run] would clean {config_path}"
    bak = _backup(config_path)
    _write_json(config_path, data)
    return f"removed from {config_path}" + (f" (backup: {bak.name})" if bak else "")


def install_antigravity_hook(
    config_path: Path,
    cmd: str,
    dry_run: bool = False,
    decision_cmd: str | None = None,
) -> str:
    data = _load_json_dict(config_path)
    entry: dict = {
        "enabled": True,
        "Stop": [{"type": "command", "command": cmd, "timeout": 10}],
    }
    if decision_cmd:
        entry["PreToolUse"] = [
            {
                "matcher": "ask_question",
                "hooks": [{"type": "command", "command": decision_cmd, "timeout": 10}],
            }
        ]
    data["agent-notifier"] = entry
    if dry_run:
        return f"[dry-run] would update {config_path}"
    bak = _backup(config_path)
    _write_json(config_path, data)
    return f"installed -> {config_path}" + (f" (backup: {bak.name})" if bak else "")


def uninstall_antigravity_hook(config_path: Path, dry_run: bool = False) -> str:
    if not config_path.exists():
        return "not found (skipped)"
    data = _load_json_dict(config_path)
    if "agent-notifier" not in data:
        return "no agent-notifier entry found"
    data.pop("agent-notifier", None)
    if dry_run:
        return f"[dry-run] would clean {config_path}"
    bak = _backup(config_path)
    _write_json(config_path, data)
    return f"removed from {config_path}" + (f" (backup: {bak.name})" if bak else "")


DSH_BLOCK_RE = re.compile(
    r"\n?- insert:\s*\n\s*- id:\s*agent-notifier\s*\n\s*name:[^\n]*\n\s*disabled:[^\n]*\n?",
    re.MULTILINE,
)


def install_dsh_plugin(
    patch_path: Path,
    python_exe: Path,
    script_path: Path,
    plugin_out: Path,
    dry_run: bool = False,
) -> str:
    template = DSH_PLUGIN_TEMPLATE.read_text(encoding="utf-8")
    rendered = template.replace("__PYTHON_EXE__", _posix(python_exe)).replace(
        "__NOTIFIER_SCRIPT__", _posix(script_path)
    )
    existing = patch_path.read_text(encoding="utf-8") if patch_path.exists() else ""
    cleaned = DSH_BLOCK_RE.sub("\n", existing).rstrip()
    block = (
        f'- insert:\n'
        f'    - id: agent-notifier\n'
        f'      name: "{_posix(plugin_out)}"\n'
        f'      disabled: false\n'
    )
    new_yml = (cleaned + "\n" + block) if cleaned else block

    if dry_run:
        return f"[dry-run] would generate {plugin_out.name} and update {patch_path}"
    plugin_out.parent.mkdir(parents=True, exist_ok=True)
    plugin_out.write_text(rendered, encoding="utf-8")
    bak = _backup(patch_path)
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    patch_path.write_text(new_yml, encoding="utf-8")
    return f"installed -> {patch_path}" + (f" (backup: {bak.name})" if bak else "")


def uninstall_dsh_plugin(patch_path: Path, plugin_out: Path, dry_run: bool = False) -> str:
    if not patch_path.exists():
        return "not found (skipped)"
    existing = patch_path.read_text(encoding="utf-8")
    if "id: agent-notifier" not in existing:
        return "no agent-notifier entry found"
    cleaned = DSH_BLOCK_RE.sub("\n", existing).rstrip() + "\n"
    if dry_run:
        return f"[dry-run] would clean {patch_path}"
    bak = _backup(patch_path)
    patch_path.write_text(cleaned, encoding="utf-8")
    if plugin_out.exists():
        plugin_out.unlink(missing_ok=True)
    return f"removed from {patch_path}" + (f" (backup: {bak.name})" if bak else "")


def client_paths(home: Path) -> dict[str, Path]:
    return {
        "codex": home / ".codex" / "hooks.json",
        "claude": home / ".claude" / "settings.json",
        "antigravity": home / ".gemini" / "config" / "hooks.json",
        "workbuddy": home / ".workbuddy" / "settings.json",
        "dsh": home / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml",
    }


def detect_installed_clients(home: Path) -> list[str]:
    paths = client_paths(home)
    detected = []
    for key, p in paths.items():
        if p.exists() or p.parent.exists():
            detected.append(key)
    return detected


def ensure_user_config(default_path: Path = DEFAULT_CONFIG, user_path: Path = USER_CONFIG, dry_run: bool = False) -> str:
    if user_path.exists():
        return f"kept existing {user_path.name}"
    if dry_run:
        return f"[dry-run] would create {user_path.name} from {default_path.name}"
    if default_path.exists():
        shutil.copy2(default_path, user_path)
        return f"created {user_path.name} (edit anytime to customize)"
    return "skipped (config.default.json not found)"


def main() -> None:
    parser = argparse.ArgumentParser(description="Install or uninstall Agent Notifier hooks.")
    parser.add_argument(
        "--clients",
        help=f"Comma-separated clients to configure ({','.join(ALL_CLIENTS)}). Defaults to auto-detected.",
    )
    parser.add_argument("--uninstall", action="store_true", help="Remove Agent Notifier hooks")
    parser.add_argument("--no-icons", action="store_true", help="Skip automatic local icon extraction")
    parser.add_argument("--dry-run", action="store_true", help="Show planned actions without writing files")
    args = parser.parse_args()

    home = Path.home()
    paths = client_paths(home)
    if args.clients:
        targets = [c.strip().lower() for c in args.clients.split(",") if c.strip()]
        invalid = [c for c in targets if c not in ALL_CLIENTS]
        if invalid:
            raise SystemExit(f"Unsupported client(s): {', '.join(invalid)}. Valid: {', '.join(ALL_CLIENTS)}")
    else:
        targets = detect_installed_clients(home)
        if not targets:
            print("No supported client config directories were detected automatically.")
            print("Specify manually, e.g.: python install.py --clients codex,claude")
            return

    python_exe = Path(sys.executable)
    print(f"Agent Notifier {'uninstall' if args.uninstall else 'install'}")
    print(f"  Script : {NOTIFIER_SCRIPT}")
    print(f"  Python : {python_exe}")
    print(f"  Targets: {', '.join(targets)}\n")

    for client in targets:
        target_path = paths[client]
        if args.uninstall:
            if client == "antigravity":
                msg = uninstall_antigravity_hook(target_path, dry_run=args.dry_run)
            elif client == "dsh":
                msg = uninstall_dsh_plugin(target_path, DSH_PLUGIN_LOCAL, dry_run=args.dry_run)
            else:
                msg = uninstall_standard_stop_hook(target_path, dry_run=args.dry_run)
        else:
            cmd = _hook_command(client, python_exe, NOTIFIER_SCRIPT)
            # Always register SubagentStop, approval, and decision hooks; agent_notifier filters via config.json.
            sub_cmd = _hook_command(client, python_exe, NOTIFIER_SCRIPT, subagent=True)
            app_cmd = _hook_command(client, python_exe, NOTIFIER_SCRIPT, event="approval")
            dec_cmd = _hook_command(client, python_exe, NOTIFIER_SCRIPT, event="decision")
            not_cmd = _hook_command(client, python_exe, NOTIFIER_SCRIPT, event="notification")
            if client == "antigravity":
                msg = install_antigravity_hook(
                    target_path, cmd, dry_run=args.dry_run, decision_cmd=dec_cmd
                )
            elif client == "dsh":
                msg = install_dsh_plugin(target_path, python_exe, NOTIFIER_SCRIPT, DSH_PLUGIN_LOCAL, dry_run=args.dry_run)
            else:
                msg = install_standard_stop_hook(
                    target_path,
                    client,
                    cmd,
                    dry_run=args.dry_run,
                    subagent_cmd=sub_cmd,
                    approval_cmd=app_cmd,
                    decision_cmd=dec_cmd,
                    notification_cmd=not_cmd,
                )
        print(f"  [{client:11s}] {msg}")

    if not args.uninstall:
        cfg_msg = ensure_user_config(dry_run=args.dry_run)
        print(f"  [{'config':11s}] {cfg_msg}")

    if not args.uninstall and not args.no_icons and not args.dry_run:
        print("\nExtracting icons from locally installed clients into icons_cache/:")
        import extract_icons

        for k, v in extract_icons.extract_all(force=False).items():
            print(f"  [{k:11s}] {v}")

    if not args.uninstall:
        print("\nIMPORTANT — First-run Hook Trust Approval:")
        print("  Clients with hook security prompts (such as Codex and Claude) may ask")
        print("  you to review and approve these local hooks on first run. Verify each")
        print("  command points to your local agent_notifier.py before approving.")
        print("\nCustomize layout, auto-dismiss, subagents, fullscreen, or sound anytime in config.json.")
        print("Test the popup immediately:")
        print(f"  python \"{NOTIFIER_SCRIPT}\" --demo")


if __name__ == "__main__":
    main()
