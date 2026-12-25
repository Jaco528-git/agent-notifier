"""One-command installer / uninstaller for Agent Notifier on Windows.

Automatically detects installed AI coding agents, registers Stop hooks (or the
DeepSeek Harness plugin) without overwriting unrelated hooks, backs up modified
config files, and extracts official icons from locally installed clients.

Usage:
  python install.py                              Auto-detect & install
  python install.py --clients codex,claude       Install selected clients only
  python install.py --lang en                    Force English UI in config.json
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
USER_CONFIG = ROOT_DIR / "config.json"

ALL_CLIENTS = ("codex", "claude", "antigravity", "dsh", "workbuddy")
MARKER_TOKEN = "agent_notifier.py"


def _posix(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/")


def _hook_command(client: str, python_exe: Path, script_path: Path, subagent: bool = False) -> str:
    py = _posix(python_exe)
    sc = _posix(script_path)
    py_q = f'"{py}"' if " " in py else py
    sc_q = f'"{sc}"' if " " in sc else sc
    extra = " --subagent" if subagent else ""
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


def install_standard_stop_hook(
    config_path: Path,
    client: str,
    cmd: str,
    dry_run: bool = False,
    subagent_cmd: str | None = None,
) -> str:
    """Install into Codex (~/.codex/hooks.json), Claude (~/.claude/settings.json),
    or WorkBuddy (~/.workbuddy/settings.json)."""
    data = _load_json_dict(config_path)
    hooks = data.setdefault("hooks", {})
    stop_list = hooks.setdefault("Stop", [])
    if not isinstance(stop_list, list):
        raise ValueError(f"Unexpected hooks.Stop type in {config_path}")

    cleaned, _ = _clean_hook_event_list(stop_list)
    cleaned.append({"hooks": [{"type": "command", "command": cmd, "timeout": 10}]})
    hooks["Stop"] = cleaned

    if subagent_cmd:
        sub_list = hooks.setdefault("SubagentStop", [])
        if isinstance(sub_list, list):
            sub_clean, _ = _clean_hook_event_list(sub_list)
            sub_clean.append({"hooks": [{"type": "command", "command": subagent_cmd, "timeout": 10}]})
            hooks["SubagentStop"] = sub_clean
    elif isinstance(hooks.get("SubagentStop"), list):
        sub_clean, _ = _clean_hook_event_list(hooks["SubagentStop"])
        if sub_clean:
            hooks["SubagentStop"] = sub_clean
        else:
            hooks.pop("SubagentStop", None)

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
    for ev in ("Stop", "SubagentStop"):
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


def install_antigravity_hook(config_path: Path, cmd: str, dry_run: bool = False) -> str:
    data = _load_json_dict(config_path)
    data["agent-notifier"] = {
        "enabled": True,
        "Stop": [{"type": "command", "command": cmd, "timeout": 10}],
    }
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


def apply_user_prefs(
    lang: str | None = None,
    layout: str | None = None,
    timeout: int | None = None,
    notify_subagents: bool | None = None,
    defer_fullscreen: bool | None = None,
    sound: bool | None = None,
    sound_clients: list[str] | None = None,
    dry_run: bool = False,
) -> None:
    if dry_run:
        return
    if (
        lang is None
        and layout is None
        and timeout is None
        and notify_subagents is None
        and defer_fullscreen is None
        and sound is None
        and not sound_clients
    ):
        return
    data = _load_json_dict(USER_CONFIG) if USER_CONFIG.exists() else {}
    if lang in ("auto", "zh", "en"):
        data["language"] = lang
    if layout in ("single", "dual"):
        data["layout"] = layout
    if timeout is not None:
        data["auto_dismiss_seconds"] = max(0, int(timeout))
    if notify_subagents is not None:
        data["notify_subagents"] = bool(notify_subagents)
    if defer_fullscreen is not None:
        data["defer_when_fullscreen"] = bool(defer_fullscreen)
    if sound is not None:
        data["sound"] = bool(sound)
    if sound_clients:
        clients_cfg = data.setdefault("clients", {})
        for c in sound_clients:
            clients_cfg.setdefault(c, {})["sound"] = True
    _write_json(USER_CONFIG, data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Install or uninstall Agent Notifier hooks.")
    parser.add_argument(
        "--clients",
        help=f"Comma-separated clients to configure ({','.join(ALL_CLIENTS)}). Defaults to auto-detected.",
    )
    parser.add_argument("--lang", choices=("auto", "zh", "en"), help="Set UI language preference in config.json")
    parser.add_argument("--layout", choices=("single", "dual"), help="Card layout: single (top-right × + full-width Focus, default) or dual (right badge + 62/38 split)")
    parser.add_argument("--timeout", type=int, help="Auto-dismiss cards after N seconds (0 = stay until dismissed)")
    parser.add_argument("--subagents", action="store_true", help="Also notify when delegated subagents finish")
    parser.add_argument("--defer-fullscreen", action="store_true", help="Queue notifications while a fullscreen game/app is active")
    parser.add_argument("--sound", action="store_true", help="Enable Windows notification sound globally (default off)")
    parser.add_argument("--sound-clients", help="Enable sound only for selected clients, e.g. workbuddy,dsh")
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
            sub_cmd = _hook_command(client, python_exe, NOTIFIER_SCRIPT, subagent=True) if args.subagents else None
            if client == "antigravity":
                msg = install_antigravity_hook(target_path, cmd, dry_run=args.dry_run)
            elif client == "dsh":
                msg = install_dsh_plugin(target_path, python_exe, NOTIFIER_SCRIPT, DSH_PLUGIN_LOCAL, dry_run=args.dry_run)
            else:
                msg = install_standard_stop_hook(target_path, client, cmd, dry_run=args.dry_run, subagent_cmd=sub_cmd)
        print(f"  [{client:11s}] {msg}")

    if not args.uninstall:
        snd_clients = [c.strip().lower() for c in (args.sound_clients or "").split(",") if c.strip()]
        invalid_snd = [c for c in snd_clients if c not in ALL_CLIENTS]
        if invalid_snd:
            raise SystemExit(f"Unsupported --sound-clients value(s): {', '.join(invalid_snd)}")
        apply_user_prefs(
            lang=args.lang,
            layout=args.layout,
            timeout=args.timeout,
            notify_subagents=True if args.subagents else None,
            defer_fullscreen=True if args.defer_fullscreen else None,
            sound=True if args.sound else None,
            sound_clients=snd_clients or None,
            dry_run=args.dry_run,
        )

    if not args.uninstall and not args.no_icons and not args.dry_run:
        print("\nExtracting icons from locally installed clients into icons_cache/:")
        import extract_icons

        for k, v in extract_icons.extract_all(force=False).items():
            print(f"  [{k:11s}] {v}")

    if not args.uninstall:
        print("\nIMPORTANT — First-run Hook Trust Approval:")
        print("  Clients with hook security prompts (such as Codex and Claude) may ask")
        print("  you to review and approve this local Stop hook on first run. Verify the")
        print("  command points to your local agent_notifier.py before approving.")
        print("\nTest the popup immediately:")
        print(f"  python \"{NOTIFIER_SCRIPT}\" --demo")


if __name__ == "__main__":
    main()
