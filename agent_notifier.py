"""Agent Notifier — Persistent, non-focus-stealing Windows desktop notifications
for AI agents (Codex, Claude, Antigravity/Gemini, DeepSeek Harness,
WorkBuddy, and custom agents).

Usage:
  python agent_notifier.py --hook <client> [--subagent] [--event <stop|approval|decision|notification>]
  python agent_notifier.py --ui [--lang auto|zh|en]
  python agent_notifier.py --demo [--lang auto|zh|en]
  python agent_notifier.py --self-test
"""

from __future__ import annotations

import copy
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime
from pathlib import Path

try:
    import winsound
except Exception:
    winsound = None

try:
    from PIL import Image, ImageDraw, ImageTk

    HAS_PIL = True
except Exception:
    HAS_PIL = False

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "config.default.json"
USER_CONFIG_PATH = ROOT_DIR / "config.json"
CUSTOM_ICON_DIR = ROOT_DIR / "icons"
CACHE_ICON_DIR = ROOT_DIR / "icons_cache"
QUEUE_DIR = Path(tempfile.gettempdir()) / "agent_notifier_queue"
MUTEX_NAME = "Local\\AgentNotifierUI_v1"

I18N = {
    "zh": {
        "header": "任务提醒（{n}）",
        "clear_all": "全部关闭",
        "done": "已完成",
        "subagent_done": "子任务完成",
        "approval": "待审批",
        "decision": "待决策",
        "attention": "待确认",
        "error": "异常中断",
        "project_prefix": "项目：",
        "task_prefix": "任务：",
        "default_done": "本轮任务已完成，等待查看结果",
        "default_error": "任务执行过程中出现错误",
        "att_approval_default": "操作需要你的审批才能继续",
        "att_decision_default": "需要你的确认或决策才能继续",
        "att_plan": "方案已就绪，等待确认是否继续执行",
        "att_cmd_prefix": "请求执行命令：",
        "att_file_prefix": "请求修改文件：",
        "att_url_prefix": "请求访问：",
        "att_tool_prefix": "请求授权工具：",
        "att_decision_prefix": "等待决策：",
        "err_max_invocations": "已达到最大调用次数限制，任务中断",
        "err_max_tokens": "已达到上下文 / Token 上限，任务中断",
        "err_blocked": "任务受阻中断，等待处理",
        "err_no_reply": "模型不可用或未返回回复，任务中断",
        "focus": "切回窗口",
        "focus_approval": "切回审批",
        "focus_decision": "切回决策",
        "dismiss": "知道了",
    },
    "en": {
        "header": "Agent Notifications ({n})",
        "clear_all": "Clear all",
        "done": "Done",
        "subagent_done": "Subagent Done",
        "approval": "Approval",
        "decision": "Decision",
        "attention": "Action Needed",
        "error": "Error",
        "project_prefix": "Project: ",
        "task_prefix": "Task: ",
        "default_done": "Turn completed and ready for review.",
        "default_error": "An error occurred during execution.",
        "att_approval_default": "Waiting for your approval to continue.",
        "att_decision_default": "Waiting for your decision to continue.",
        "att_plan": "Plan ready — waiting for your confirmation.",
        "att_cmd_prefix": "Approve command: ",
        "att_file_prefix": "Approve file edit: ",
        "att_url_prefix": "Approve URL: ",
        "att_tool_prefix": "Approve tool: ",
        "att_decision_prefix": "Question: ",
        "err_max_invocations": "Stopped: reached maximum invocation limit.",
        "err_max_tokens": "Stopped: reached token budget limit.",
        "err_blocked": "Stopped: task blocked and needs attention.",
        "err_no_reply": "Model unavailable or returned no reply.",
        "focus": "Focus",
        "focus_approval": "Review",
        "focus_decision": "Respond",
        "dismiss": "Dismiss",
    },
}

ATTENTION_DECISION_TOOLS = {
    "ask_question",
    "askuserquestion",
    "ask_user_question",
    "questionrequest",
    "request_user_input",
    "exitplanmode",
    "exit_plan_mode",
    "plan_review",
    "plan-review",
}

PLAN_APPROVAL_TOOLS = {
    "exitplanmode",
    "exit_plan_mode",
    "plan_review",
    "plan-review",
}

CANCEL_REASONS = {
    "user_canceled",
    "user_cancelled",
    "cancelled",
    "canceled",
    "aborted",
    "interrupted",
    "forked",
}

ERROR_REASONS = {
    "error",
    "max_invocations",
    "max_forced_invocations",
    "max_token_budget_exceeded",
    "max-tokens",
    "max_tokens",
    "blocked",
}

FALLBACK_CONFIG = {
    "language": "auto",
    "layout": "single",
    "max_cards": 6,
    "auto_dismiss_seconds": 0,
    "notify_attention": True,
    "notify_subagents": False,
    "defer_when_fullscreen": False,
    "sound": False,
    "sound_done": "Windows Notify System Generic.wav",
    "sound_attention": "Windows Notify Messaging.wav",
    "sound_error": "Windows Notify Messaging.wav",
    "auto_extract_icons": True,
    "ui": {
        "card_width": 368,
        "outer_bg": "#F3F5F8",
        "card_bg": "#FFFFFF",
        "card_border": "#DCE2EC",
        "font_en_title": ["Segoe UI Variable Display", "Segoe UI", "Microsoft YaHei UI"],
        "font_en_text": ["Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI"],
        "font_zh": ["Microsoft YaHei UI", "Segoe UI"],
    },
    "clients": {
        "codex": {
            "label": "Codex",
            "accent": "#7C3AED",
            "accent_gradient": ["#B37CFF", "#7C3AED"],
            "pill_bg": "#F3EEFF",
            "pill_fg": "#6D28D9",
            "exe_names": ["codex.exe"],
        },
        "claude": {
            "label": "Claude",
            "accent": "#D97757",
            "accent_gradient": ["#E89276", "#D97757"],
            "pill_bg": "#FDF1EC",
            "pill_fg": "#A44627",
            "exe_names": ["claude.exe"],
        },
        "dsh": {
            "label": "DeepSeek",
            "accent": "#4D6BFE",
            "accent_gradient": ["#4D6BFE", "#2563EB"],
            "pill_bg": "#EDF1FF",
            "pill_fg": "#2A45C7",
            "exe_names": ["deepseek harness.exe"],
        },
        "antigravity": {
            "label": "Gemini",
            "accent": "#1A73E8",
            "accent_gradient": ["#EA4335", "#FBBC05", "#34A853", "#4285F4"],
            "pill_bg": "#EEF4FF",
            "pill_gradient": ["#FDECEC", "#FEF6D8", "#E5F7EC", "#E8F0FE"],
            "pill_fg": "#1E293B",
            "exe_names": ["antigravity.exe"],
        },
        "workbuddy": {
            "label": "WorkBuddy",
            "accent": "#0AAF86",
            "accent_gradient": ["#10D09E", "#069672"],
            "pill_bg": "#E6F8F3",
            "pill_fg": "#066E54",
            "exe_names": ["workbuddy-app.exe", "workbuddy.exe"],
        },
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config() -> dict:
    cfg = copy.deepcopy(FALLBACK_CONFIG)
    if DEFAULT_CONFIG_PATH.exists():
        try:
            cfg = _deep_merge(cfg, json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    if USER_CONFIG_PATH.exists():
        try:
            cfg = _deep_merge(cfg, json.loads(USER_CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def detect_language(setting: str = "auto") -> str:
    val = (setting or "auto").strip().lower()
    if val in ("zh", "en"):
        return val
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "zh" if (lang_id & 0x3FF) == 0x04 else "en"
    except Exception:
        return "en"


def resolve_sound_setting(
    source: str,
    is_error: bool,
    cfg: dict,
    is_attention: bool = False,
) -> tuple[bool, str]:
    """Return (enabled, wav_name_or_path) for a given client and status."""
    meta = cfg.get("clients", {}).get(source, {})
    client_sound = meta.get("sound", None)
    if client_sound is False:
        return False, ""
    if client_sound is True:
        enabled = True
        custom_done = ""
    elif isinstance(client_sound, str) and client_sound.strip():
        enabled = True
        custom_done = client_sound.strip()
    else:
        enabled = bool(cfg.get("sound", False))
        custom_done = ""
    if not enabled:
        return False, ""
    if is_error:
        name = str(meta.get("sound_error") or cfg.get("sound_error") or "Windows Notify Messaging.wav").strip()
    elif is_attention:
        name = str(
            meta.get("sound_attention")
            or cfg.get("sound_attention")
            or cfg.get("sound_error")
            or "Windows Notify Messaging.wav"
        ).strip()
    else:
        name = custom_done or str(cfg.get("sound_done") or "Windows Notify System Generic.wav").strip()
    return True, name


def _locate_wav(name_or_path: str) -> Path | None:
    if not name_or_path:
        return None
    p = Path(name_or_path)
    if p.exists():
        return p
    win_media = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Media" / name_or_path
    if win_media.exists():
        return win_media
    return None


def play_notification_sound(items: list[dict], cfg: dict) -> bool:
    """Play one non-blocking sound for the highest-priority audible item in the batch."""
    if not items or winsound is None:
        return False
    # Priority: error (2) > attention (1) > done (0), preferring newest within the same priority.
    chosen: tuple[int, str] | None = None
    for it in reversed(items):
        is_err = bool(it.get("is_error"))
        is_att = bool(it.get("is_attention")) or it.get("kind") == "attention"
        prio = 2 if is_err else (1 if is_att else 0)
        enabled, name = resolve_sound_setting(
            it.get("source", "antigravity"), is_err, cfg, is_attention=is_att
        )
        if not enabled:
            continue
        if chosen is None or prio > chosen[0]:
            chosen = (prio, name)
            if prio == 2:
                break
    if chosen is None:
        return False
    prio, name = chosen
    try:
        wav_path = _locate_wav(name)
        if wav_path is not None:
            winsound.PlaySound(
                str(wav_path),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        else:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION if prio >= 1 else winsound.MB_ICONASTERISK)
        return True
    except Exception:
        return False


def _inspect_antigravity_transcript_tail(transcript_path: str) -> tuple[bool, str]:
    """Detect model-unavailable or API-error endings in Antigravity's transcript
    even when the Stop hook omits the error field."""
    if not transcript_path:
        return False, ""
    p = Path(transcript_path)
    if not p.exists():
        return False, ""
    try:
        size = p.stat().st_size
        if size <= 0:
            return False, ""
        with p.open("rb") as fh:
            if size > 65536:
                fh.seek(size - 65536)
            tail = fh.read().decode("utf-8", errors="ignore")
        lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
        if not lines:
            return False, ""
        rec = json.loads(lines[-1])
        if not isinstance(rec, dict):
            return False, ""
        rec_type = str(rec.get("type") or "").strip().upper()
        rec_status = str(rec.get("status") or "").strip().upper()
        rec_err = str(rec.get("error") or "").strip()
        if rec_type == "ERROR_MESSAGE" or rec_status == "ERROR" or rec_err:
            return True, rec_err
        if rec_type == "USER_INPUT":
            return True, "__NO_MODEL_REPLY__"
    except Exception:
        pass
    return False, ""


def _error_reason_summary(reason: str, tr: dict) -> str:
    r = reason.strip().lower()
    if r in ("max_invocations", "max_forced_invocations"):
        return tr["err_max_invocations"]
    if r in ("max_token_budget_exceeded", "max-tokens", "max_tokens"):
        return tr["err_max_tokens"]
    if r == "blocked":
        return tr["err_blocked"]
    return tr["default_error"]


def is_fullscreen_busy() -> bool:
    """Return True if a fullscreen D3D game, fullscreen app, or presentation is active."""
    try:
        state = ctypes.c_int(0)
        hr = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if hr == 0:
            # 2=QUNS_BUSY, 3=QUNS_RUNNING_D3D_FULL_SCREEN, 4=QUNS_PRESENTATION_MODE
            return state.value in (2, 3, 4)
    except Exception:
        pass
    return False


def hex_rgb(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def sample_rgb(stops: list[str] | tuple[str, ...], t: float) -> tuple[int, int, int]:
    if len(stops) == 1:
        return hex_rgb(stops[0])
    t = max(0.0, min(1.0, t))
    scaled = t * (len(stops) - 1)
    idx = min(int(scaled), len(stops) - 2)
    frac = scaled - idx
    r1, g1, b1 = hex_rgb(stops[idx])
    r2, g2, b2 = hex_rgb(stops[idx + 1])
    return (
        int(round(r1 + (r2 - r1) * frac)),
        int(round(g1 + (g2 - g1) * frac)),
        int(round(b1 + (b2 - b1) * frac)),
    )


def sample_gradient(stops: list[str] | tuple[str, ...], t: float) -> str:
    r, g, b = sample_rgb(stops, t)
    return f"#{r:02X}{g:02X}{b:02X}"


def _make_grad_img(w: int, h: int, stops: list[str] | tuple[str, ...], vertical: bool = False):
    if vertical:
        strip = Image.new("RGB", (1, h))
        denom = max(1, h - 1)
        strip.putdata([sample_rgb(stops, y / denom) for y in range(h)])
        return strip.resize((w, h), Image.NEAREST)
    strip = Image.new("RGB", (w, 1))
    denom = max(1, w - 1)
    strip.putdata([sample_rgb(stops, x / denom) for x in range(w)])
    return strip.resize((w, h), Image.NEAREST)


def _draw_rounded_card_bg(
    w: int,
    h: int,
    r: int,
    outer_bg: str,
    card_bg: str,
    border_col: str,
    bar_stops: list[str] | tuple[str, ...],
    bar_x: int,
    bar_y: int,
    bar_w: int,
    bar_h: int,
):
    ss = 4
    W, H, R = w * ss, h * ss, r * ss
    img = Image.new("RGB", (W, H), hex_rgb(outer_bg))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        [0, 0, W - 1, H - 1],
        radius=R,
        fill=hex_rgb(card_bg),
        outline=hex_rgb(border_col),
        width=ss,
    )
    bx, by, bw_p, bh_p = bar_x * ss, bar_y * ss, max(2, bar_w * ss), max(2, bar_h * ss)
    grad = _make_grad_img(bw_p, bh_p, bar_stops, vertical=True)
    bmask = Image.new("L", (bw_p, bh_p), 0)
    ImageDraw.Draw(bmask).rounded_rectangle(
        [0, 0, bw_p - 1, bh_p - 1], radius=bw_p // 2, fill=255
    )
    img.paste(grad, (bx, by), bmask)
    return img.resize((w, h), Image.LANCZOS)


def _draw_rounded_fill(w: int, h: int, r: int, outside_bg: str, stops: list[str] | tuple[str, ...]):
    ss = 4
    W, H, R = w * ss, h * ss, r * ss
    base = Image.new("RGB", (W, H), hex_rgb(outside_bg))
    grad = _make_grad_img(W, H, stops, vertical=False)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=R, fill=255)
    base.paste(grad, (0, 0), mask)
    return base.resize((w, h), Image.LANCZOS)


def _draw_grad_outline_btn(
    w: int,
    h: int,
    r: int,
    border_px: int,
    outside_bg: str,
    stops: list[str] | tuple[str, ...],
    inner_bg: str,
):
    ss = 4
    W, H, R, B = w * ss, h * ss, r * ss, border_px * ss
    base = Image.new("RGB", (W, H), hex_rgb(outside_bg))
    grad = _make_grad_img(W, H, stops, vertical=False)
    outer_m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(outer_m).rounded_rectangle([0, 0, W - 1, H - 1], radius=R, fill=255)
    base.paste(grad, (0, 0), outer_m)
    inner_m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(inner_m).rounded_rectangle(
        [B, B, W - 1 - B, H - 1 - B], radius=max(0, R - B), fill=255
    )
    inner_fill = Image.new("RGB", (W, H), hex_rgb(inner_bg))
    base.paste(inner_fill, (0, 0), inner_m)
    return base.resize((w, h), Image.LANCZOS)


def _draw_fallback_badge(size: int, stops: list[str] | tuple[str, ...], style: str = "dot"):
    """Original geometric fallback icon (zero third-party assets)."""
    ss = 4
    S = size * ss
    bg = Image.new("RGB", (S, S), (255, 255, 255))
    grad = _make_grad_img(S, S, stops, vertical=False)
    mask = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(mask)
    m = ss * 1
    d.rounded_rectangle([m, m, S - 1 - m, S - 1 - m], radius=int(S * 0.28), fill=255)
    bg.paste(grad, (0, 0), mask)
    fg = ImageDraw.Draw(bg)
    c = S / 2.0
    if style == "spark":
        r = S * 0.27
        w = max(2, int(round(S * 0.095)))
        for deg in (0, 60, 120):
            rad = math.radians(deg)
            dx, dy = math.cos(rad) * r, math.sin(rad) * r
            fg.line([(c - dx, c - dy), (c + dx, c + dy)], fill=(255, 255, 255), width=w)
        cap = w / 2.0
        for deg in range(0, 360, 60):
            rad = math.radians(deg)
            ex, ey = c + math.cos(rad) * r, c + math.sin(rad) * r
            fg.ellipse([ex - cap, ey - cap, ex + cap, ey + cap], fill=(255, 255, 255))
    else:
        r = S * 0.16
        fg.ellipse([c - r, c - r, c + r, c + r], fill=(255, 255, 255))
    return bg.resize((size, size), Image.LANCZOS)


def log_error(msg: str) -> None:
    try:
        QUEUE_DIR.mkdir(parents=True, exist_ok=True)
        with (QUEUE_DIR / "error.log").open("a", encoding="utf-8") as fh:
            fh.write(f"[{datetime.now().isoformat(timespec='seconds')}] {msg}\n")
    except Exception:
        pass


def clean_preview(text: str, limit: int = 92) -> str:
    if not text:
        return ""
    text = re.sub(r"```[\s\S]*?```", " [code] ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#>*`~_]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def _read_claude_transcript_tail(transcript_path: str) -> str:
    if not transcript_path:
        return ""
    p = Path(transcript_path)
    if not p.exists():
        return ""
    try:
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()[-25:]
        for line in reversed(lines):
            if not line.strip():
                continue
            obj = json.loads(line)
            msg = obj.get("message") if isinstance(obj, dict) else None
            if isinstance(msg, dict) and msg.get("role") == "assistant":
                content = msg.get("content")
                if isinstance(content, str) and content.strip():
                    return content.strip()
                if isinstance(content, list):
                    parts = [
                        b.get("text", "").strip()
                        for b in content
                        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
                    ]
                    joined = " ".join(x for x in parts if x)
                    if joined:
                        return joined
    except Exception:
        pass
    return ""


SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,128}$")
CLAUDE_LOCAL_ID_RE = re.compile(r"^local_[A-Za-z0-9-]{1,64}$")
SAFE_DEEP_LINK_PREFIXES = (
    "codex://threads/",
    "workbuddy://chat/",
    "claude://code/continue?session=",
)


def _resolve_claude_local_session_id(session_id: str, search_roots: list[Path] | None = None) -> str:
    """Resolve a Claude Stop-hook session_id to Claude Desktop's local_<id> format."""
    sid = (session_id or "").strip()
    if not sid:
        return ""
    if CLAUDE_LOCAL_ID_RE.match(sid):
        return sid

    if search_roots is None:
        search_roots = []
        appdata = os.environ.get("APPDATA")
        if appdata:
            search_roots.append(Path(appdata) / "Claude")
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            pkgs = Path(local_app) / "Packages"
            if pkgs.exists():
                try:
                    for p in pkgs.glob("Claude_*"):
                        search_roots.append(p / "LocalCache" / "Roaming" / "Claude")
                except Exception:
                    pass

    candidates: list[Path] = []
    for base in search_roots:
        for sub in ("claude-code-sessions", "local-agent-mode-sessions"):
            d = base / sub
            if d.exists():
                try:
                    candidates.extend(d.rglob("*.json"))
                except Exception:
                    pass

    candidates.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0.0, reverse=True)
    for fp in candidates[:60]:
        try:
            obj = json.loads(fp.read_text(encoding="utf-8", errors="ignore"))
            if not isinstance(obj, dict):
                continue
            cli_ids = [obj.get("cliSessionId")]
            prev = obj.get("previousCliSessionIds")
            if isinstance(prev, list):
                cli_ids.extend(prev)
            if sid in cli_ids:
                local_id = str(obj.get("sessionId") or obj.get("id") or fp.stem).strip()
                if CLAUDE_LOCAL_ID_RE.match(local_id):
                    return local_id
        except Exception:
            continue
    return ""


def build_deep_link(source: str, payload: dict, claude_search_roots: list[Path] | None = None) -> str:
    """Build a native desktop deep link to the exact finished conversation when supported."""
    if source == "codex":
        sid = str(
            payload.get("thread_id")
            or payload.get("codex_thread_id")
            or payload.get("session_id")
            or payload.get("conversation_id")
            or ""
        ).strip()
        if SAFE_ID_RE.match(sid):
            return f"codex://threads/{sid}"
    elif source == "workbuddy":
        sid = str(
            payload.get("session_id")
            or payload.get("conversation_id")
            or payload.get("chat_id")
            or ""
        ).strip()
        if SAFE_ID_RE.match(sid):
            return f"workbuddy://chat/{sid}"
    elif source == "claude":
        sid = str(payload.get("session_id") or payload.get("conversation_id") or "").strip()
        local_id = _resolve_claude_local_session_id(sid, search_roots=claude_search_roots)
        if local_id:
            return f"claude://code/continue?session={local_id}"
    return ""


def _pick_best_window(windows: list[tuple[int, str]], project: str = "", title_hint: str = "") -> int | None:
    """Pick the most specific visible desktop window matching title_hint or project name."""
    if not windows:
        return None
    hint = (title_hint or "").strip().lower()
    if hint:
        for hwnd, title in windows:
            if hint in title.lower():
                return hwnd
    proj = (project or "").strip().lower()
    if proj:
        for sep in (f" - {proj} - ", f" — {proj} — ", f" - {proj}", f" {proj} "):
            for hwnd, title in windows:
                if sep in title.lower():
                    return hwnd
        for hwnd, title in windows:
            if proj in title.lower():
                return hwnd
    return windows[0][0]


def is_subagent_payload(source: str, payload: dict, cli_subagent: bool = False) -> bool:
    """Detect whether a Stop hook payload came from a delegated subagent."""
    if cli_subagent or payload.get("is_subagent") is True or payload.get("isSubagent") is True:
        return True
    ev = str(payload.get("hook_event_name") or payload.get("hookEventName") or "").strip().lower()
    if ev == "subagentstop":
        return True
    for key in ("parentConversationId", "parent_conversation_id", "agent_id", "subagent_id"):
        if str(payload.get(key) or "").strip():
            return True
    if source == "antigravity":
        tp = str(payload.get("transcriptPath") or payload.get("transcript_path") or "").strip()
        if tp:
            p = Path(tp)
            if p.exists():
                try:
                    with p.open("r", encoding="utf-8", errors="ignore") as fh:
                        first_line = fh.readline().strip()
                    if first_line:
                        rec = json.loads(first_line)
                        if isinstance(rec, dict) and rec.get("source") == "SYSTEM" and rec.get("type") == "SYSTEM_MESSAGE":
                            content = str(rec.get("content") or "")
                            if "<SYSTEM_MESSAGE>" in content or "sender=" in content:
                                return True
                except Exception:
                    pass
    return False


def _extract_session_key(source: str, payload: dict, deep_link: str = "") -> str:
    if deep_link:
        return deep_link
    for key in (
        "thread_id",
        "codex_thread_id",
        "session_id",
        "conversationId",
        "conversation_id",
        "chat_id",
    ):
        val = str(payload.get(key) or "").strip()
        if val:
            return f"{source}:{val}"
    return ""


def _extract_question_text(tool_args: dict, payload: dict) -> str:
    qs = tool_args.get("questions")
    if isinstance(qs, list) and qs:
        first = qs[0]
        if isinstance(first, dict):
            q = str(first.get("question") or first.get("header") or first.get("title") or "").strip()
            if q:
                return q
        elif isinstance(first, str) and first.strip():
            return first.strip()
    for src in (tool_args, payload):
        if not isinstance(src, dict):
            continue
        for key in ("question", "prompt", "message", "title", "description"):
            val = str(src.get(key) or "").strip()
            if val:
                return val
    return ""


def _parse_attention_event(payload: dict, tr: dict, cli_event: str = "") -> tuple[str, str] | None:
    """Detect approval/decision hooks (PermissionRequest, PreToolUse on question tools,
    Notification permission/elicitation, or DSH approval/asked).

    Returns:
      ("approval", summary) or ("decision", summary) for actionable alerts,
      ("ignore", "") for non-actionable attention hooks that must NOT fall through to Stop,
      None for regular Stop / SubagentStop / turn-end payloads.
    """
    hook_ev = str(payload.get("hook_event_name") or payload.get("hookEventName") or "").strip().lower()
    ev = str(payload.get("event_kind") or cli_event or "").strip().lower()

    if ev not in ("approval", "decision", "notification") and hook_ev not in (
        "permissionrequest",
        "pretooluse",
        "notification",
        "elicitation",
    ):
        return None

    tc = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    tool_name = str(payload.get("tool_name") or payload.get("tool") or tc.get("name") or "").strip()
    tn_low = tool_name.lower()

    raw_args = payload.get("tool_input")
    if isinstance(raw_args, str) and raw_args.strip().startswith("{"):
        try:
            raw_args = json.loads(raw_args)
        except Exception:
            raw_args = {}
    if not isinstance(raw_args, dict):
        raw_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
    tool_args = raw_args

    # 1. Notification hook (Claude / WorkBuddy): only alert on permission or elicitation prompts.
    if ev == "notification" or hook_ev == "notification":
        ntype = str(
            payload.get("notification_type") or payload.get("notificationType") or payload.get("type") or ""
        ).strip().lower()
        msg = clean_preview(str(payload.get("message") or payload.get("title") or "").strip(), 88)
        if ntype == "permission_prompt":
            return "approval", (msg or tr["att_approval_default"])
        if ntype in ("elicitation_dialog", "elicitation_url_dialog", "agent_needs_input", "question", "decision"):
            return "decision", (msg or tr["att_decision_default"])
        return "ignore", ""

    # 2. MCP Elicitation hook (Claude)
    if hook_ev == "elicitation":
        msg = clean_preview(str(payload.get("message") or payload.get("title") or "").strip(), 88)
        return "decision", (msg or tr["att_decision_default"])

    # 3. PreToolUse / decision tool (ask_question, AskUserQuestion, request_user_input, ask_user_question)
    if ev == "decision" or hook_ev == "pretooluse":
        if hook_ev == "pretooluse" and tn_low not in ATTENTION_DECISION_TOOLS and ev != "decision":
            return "ignore", ""
        if tn_low in PLAN_APPROVAL_TOOLS:
            return "decision", tr["att_plan"]
        q = _extract_question_text(tool_args, payload)
        summary = f"{tr['att_decision_prefix']}{clean_preview(q, 82)}" if q else tr["att_decision_default"]
        return "decision", summary

    # 4. PermissionRequest / approval (Claude, Codex, WorkBuddy, DSH approval/asked)
    if tn_low in PLAN_APPROVAL_TOOLS:
        return "decision", tr["att_plan"]
    if tn_low in ATTENTION_DECISION_TOOLS:
        q = _extract_question_text(tool_args, payload)
        summary = f"{tr['att_decision_prefix']}{clean_preview(q, 82)}" if q else tr["att_decision_default"]
        return "decision", summary

    cmd = str(
        tool_args.get("command")
        or tool_args.get("CommandLine")
        or tool_args.get("cmd")
        or payload.get("command")
        or ""
    ).strip()
    if cmd:
        return "approval", f"{tr['att_cmd_prefix']}{clean_preview(cmd, 80)}"

    fp = str(
        tool_args.get("file_path")
        or tool_args.get("path")
        or tool_args.get("Path")
        or tool_args.get("TargetFile")
        or tool_args.get("AbsolutePath")
        or payload.get("file_path")
        or ""
    ).strip()
    if fp:
        fname = Path(fp).name or fp
        return "approval", f"{tr['att_file_prefix']}{clean_preview(fname, 76)}"

    url = str(tool_args.get("url") or tool_args.get("Url") or payload.get("url") or "").strip()
    if url:
        return "approval", f"{tr['att_url_prefix']}{clean_preview(url, 80)}"

    msg = str(
        payload.get("message")
        or payload.get("reason")
        or payload.get("title")
        or tool_args.get("description")
        or tool_args.get("reason")
        or ""
    ).strip()
    if msg:
        return "approval", clean_preview(msg, 88)

    if tool_name:
        return "approval", f"{tr['att_tool_prefix']}{clean_preview(tool_name, 76)}"

    return "approval", tr["att_approval_default"]


def _merge_cards(existing: list[dict], incoming: list[dict], max_cards: int) -> list[dict]:
    """Append incoming cards while deduplicating repeated attention prompts and
    clearing stale attention cards once the same session finishes or errors."""
    cards = list(existing)
    for ni in incoming:
        ni.setdefault("_elapsed", 0.0)
        src = ni.get("source", "")
        sk = str(ni.get("session_key") or "")
        kind = ni.get("kind") or (
            "error" if ni.get("is_error") else ("attention" if ni.get("is_attention") else "done")
        )
        if sk:
            cards = [
                c
                for c in cards
                if not (
                    c.get("source") == src
                    and str(c.get("session_key") or "") == sk
                    and (c.get("kind") == "attention" or bool(c.get("is_attention")))
                )
            ]
        elif kind == "attention":
            cards = [
                c
                for c in cards
                if not (
                    c.get("source") == src
                    and (c.get("kind") == "attention" or bool(c.get("is_attention")))
                    and c.get("summary") == ni.get("summary")
                )
            ]
        cards.append(ni)
    if len(cards) > max_cards:
        del cards[:-max_cards]
    return cards


def parse_hook_payload(
    source: str,
    payload: dict,
    cfg: dict | None = None,
    lang_override: str = "auto",
    cli_subagent: bool = False,
    cli_event: str = "",
) -> dict | None:
    cfg = cfg or load_config()
    clients = cfg.get("clients", {})
    lang = detect_language(lang_override if lang_override != "auto" else cfg.get("language", "auto"))
    tr = I18N[lang]

    cwd = str(payload.get("cwd") or "").strip()
    if not cwd:
        roots = payload.get("workspacePaths") or payload.get("workspace_roots") or []
        if isinstance(roots, list) and roots:
            cwd = str(roots[0])
    project = Path(cwd).name if cwd else ""
    src_key = source if source in clients else "antigravity"
    deep_link = build_deep_link(src_key, payload)
    title_hint = str(payload.get("session_title") or payload.get("conversationTitle") or "").strip()
    session_key = _extract_session_key(src_key, payload, deep_link)

    # Check approval / decision events first (always notify when enabled, even if triggered by a subagent).
    att = _parse_attention_event(payload, tr, cli_event=cli_event)
    if att is not None:
        att_type, att_summary = att
        if att_type == "ignore" or not bool(cfg.get("notify_attention", True)):
            return None
        status = tr["approval"] if att_type == "approval" else (tr["decision"] if att_type == "decision" else tr["attention"])
        return {
            "id": f"{time.time_ns()}_{os.getpid()}",
            "source": src_key,
            "kind": "attention",
            "attention_type": att_type,
            "is_error": False,
            "is_attention": True,
            "is_subagent": is_subagent_payload(source, payload, cli_subagent=cli_subagent),
            "status": status,
            "project": project,
            "summary": att_summary,
            "deep_link": deep_link,
            "title_hint": title_hint,
            "session_key": session_key,
            "time": datetime.now().strftime("%H:%M:%S"),
        }

    if payload.get("stop_hook_active") is True:
        return None
    reason = str(
        payload.get("terminationReason")
        or payload.get("stop_reason")
        or payload.get("reason")
        or ""
    ).strip()
    if reason.lower() in CANCEL_REASONS:
        return None

    is_sub = is_subagent_payload(source, payload, cli_subagent=cli_subagent)
    if is_sub and not bool(cfg.get("notify_subagents", False)):
        return None

    err = str(payload.get("error") or "").strip()
    is_error = bool(err) or reason.lower() in ERROR_REASONS
    no_model_reply = False
    if source == "antigravity" and not is_error:
        tp = str(payload.get("transcriptPath") or payload.get("transcript_path") or "").strip()
        tail_err, tail_msg = _inspect_antigravity_transcript_tail(tp)
        if tail_err:
            is_error = True
            if tail_msg == "__NO_MODEL_REPLY__":
                no_model_reply = True
            elif tail_msg:
                err = tail_msg

    if is_error:
        if no_model_reply:
            summary = tr["err_no_reply"]
        else:
            summary = clean_preview(err) or _error_reason_summary(reason, tr)
    elif source == "antigravity" and not bool(cfg.get("notify_subagents", False)) and (
        payload.get("fullyIdle") is False or payload.get("fully_idle") is False
    ):
        # Main agent yielded an interim status while background subagents/tasks are still running.
        return None
    elif source == "antigravity":
        prompt = str(payload.get("lastUserInput") or "").strip()
        summary = f"{tr['task_prefix']}{clean_preview(prompt, 84)}" if prompt else tr["default_done"]
    else:
        msg = str(payload.get("last_assistant_message") or "").strip()
        if not msg and source == "claude":
            msg = _read_claude_transcript_tail(
                str(payload.get("agent_transcript_path") or payload.get("transcript_path") or "")
            )
        summary = clean_preview(msg) or tr["default_done"]

    if is_error:
        status = tr["error"]
    elif is_sub:
        agent_type = str(payload.get("agent_type") or "").strip()
        status = f"{agent_type}" if (agent_type and len(agent_type) <= 16) else tr["subagent_done"]
    else:
        status = tr["done"]

    return {
        "id": f"{time.time_ns()}_{os.getpid()}",
        "source": src_key,
        "kind": "error" if is_error else "done",
        "attention_type": "",
        "is_error": is_error,
        "is_attention": False,
        "is_subagent": is_sub,
        "status": status,
        "project": project,
        "summary": summary,
        "deep_link": deep_link,
        "title_hint": title_hint,
        "session_key": session_key,
        "time": datetime.now().strftime("%H:%M:%S"),
    }


def enqueue_item(item: dict) -> None:
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = QUEUE_DIR / f"{item['id']}.tmp"
    dst = QUEUE_DIR / f"{item['id']}.json"
    tmp.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
    tmp.replace(dst)


CHILD_ENV_STRIP = ("ELECTRON_RUN_AS_NODE", "NODE_OPTIONS")


def sanitize_child_env() -> None:
    """Strip launcher-only env vars inherited from WorkBuddy's hook runner.

    WorkBuddy runs hook commands with ELECTRON_RUN_AS_NODE=1. If the popup UI or the
    workbuddy:// deep link launched from it inherits that flag, the Electron app starts
    in Node mode and exits silently, so clicking "focus" appears to do nothing.
    """
    for key in CHILD_ENV_STRIP:
        os.environ.pop(key, None)


def spawn_ui(lang: str = "auto", layout: str = "") -> None:
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    launcher = str(pythonw if pythonw.exists() else exe)
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 4  # SW_SHOWNOACTIVATE — never steal foreground focus on launch
    cmd = [launcher, str(Path(__file__).resolve()), "--ui"]
    if lang in ("zh", "en"):
        cmd.extend(["--lang", lang])
    if layout in ("single", "dual"):
        cmd.extend(["--layout", layout])
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        startupinfo=si,
        close_fds=True,
    )


def run_hook(
    source: str,
    lang: str = "auto",
    cli_subagent: bool = False,
    cli_event: str = "",
) -> None:
    try:
        cfg = load_config()
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        item = parse_hook_payload(
            source,
            payload,
            cfg=cfg,
            lang_override=lang,
            cli_subagent=cli_subagent,
            cli_event=cli_event,
        )
        if item is not None:
            enqueue_item(item)
            spawn_ui(lang=lang)
    except Exception:
        log_error(f"hook({source}): {traceback.format_exc()}")

    # Always return passive non-blocking JSON so native permission/question UI proceeds normally.
    if source == "antigravity":
        sys.stdout.write('{"decision":"allow"}\n')
    else:
        sys.stdout.write("{}\n")
    sys.stdout.flush()


def focus_client_window(
    source: str,
    cfg: dict,
    project: str = "",
    title_hint: str = "",
    deep_link: str = "",
) -> bool:
    # 1. Prefer native desktop deep link to jump directly into the finished conversation.
    if deep_link and deep_link.startswith(SAFE_DEEP_LINK_PREFIXES):
        try:
            os.startfile(deep_link)
            return True
        except Exception as exc:
            log_error(f"deep_link({source}): {exc}")

    # 2. Fallback: focus the best-matching desktop window (by session title or project name).
    meta = cfg.get("clients", {}).get(source, {})
    exe_names = {x.lower() for x in meta.get("exe_names", ())}
    if not exe_names:
        return False

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    matches: list[tuple[int, str]] = []
    wnd_proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def enum_cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        tlen = user32.GetWindowTextLengthW(hwnd)
        if tlen <= 0:
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        hproc = kernel32.OpenProcess(0x1000, False, pid.value)
        if not hproc:
            return True
        try:
            buf = ctypes.create_unicode_buffer(512)
            sz = wt.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(sz)):
                exe = buf.value.rsplit("\\", 1)[-1].lower()
                if exe in exe_names:
                    tbuf = ctypes.create_unicode_buffer(tlen + 1)
                    user32.GetWindowTextW(hwnd, tbuf, tlen + 1)
                    matches.append((hwnd, tbuf.value))
        finally:
            kernel32.CloseHandle(hproc)
        return True

    user32.EnumWindows(wnd_proc(enum_cb), 0)
    hwnd = _pick_best_window(matches, project=project, title_hint=title_hint)
    if not hwnd:
        return False

    user32.ShowWindow(hwnd, 9 if user32.IsIconic(hwnd) else 5)
    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
    attached_fg = bool(fg_tid and fg_tid != cur_tid and user32.AttachThreadInput(cur_tid, fg_tid, True))
    attached_tgt = bool(tgt_tid and tgt_tid != cur_tid and user32.AttachThreadInput(cur_tid, tgt_tid, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached_tgt:
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
    return True


def drain_queue() -> list[dict]:
    items: list[dict] = []
    if not QUEUE_DIR.exists():
        return items
    for p in sorted(QUEUE_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                items.append(data)
        except Exception:
            pass
        try:
            p.unlink(missing_ok=True)
        except Exception:
            pass
    return items


def _compute_bottom_right_rect(
    work_rect: tuple[int, int, int, int],
    w: int,
    h: int,
    margin: int,
) -> tuple[int, int, int, int]:
    wl, wt_y, wr, wb = work_rect
    x = max(wl + margin, wr - w - margin)
    y = max(wt_y + margin, wb - h - margin)
    return (x, y, x + w, y + h)


def _needs_reanchor(
    last_work: tuple[int, int, int, int] | None,
    current_work: tuple[int, int, int, int],
    actual_rect: tuple[int, int, int, int] | None,
    expected_rect: tuple[int, int, int, int],
    last_failed_pos: tuple[int, int] | None = None,
    tol: int = 6,
) -> bool:
    if last_work != current_work:
        return True
    if actual_rect is None:
        return False
    pos = (actual_rect[0], actual_rect[1])
    if last_failed_pos is not None and pos == last_failed_pos:
        return False
    return abs(actual_rect[0] - expected_rect[0]) > tol or abs(actual_rect[1] - expected_rect[1]) > tol


def run_ui(lang_override: str = "auto", layout_override: str = "") -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not mutex or kernel32.GetLastError() == 183:
        if mutex:
            kernel32.CloseHandle(mutex)
        return

    cfg = load_config()
    if cfg.get("auto_extract_icons", True) and HAS_PIL and not CACHE_ICON_DIR.exists():
        try:
            import extract_icons

            extract_icons.extract_all(force=False)
        except Exception:
            pass

    import tkinter as tk
    from tkinter import font as tkfont

    lang = detect_language(lang_override if lang_override != "auto" else cfg.get("language", "auto"))
    raw_layout = (layout_override or str(cfg.get("layout", "single"))).strip().lower()
    layout_mode = raw_layout if raw_layout in ("single", "dual") else "single"
    tr = I18N[lang]
    ui_cfg = cfg.get("ui", {})
    clients = cfg.get("clients", {})
    max_cards = int(cfg.get("max_cards", 6))
    auto_dismiss_sec = max(0.0, float(cfg.get("auto_dismiss_seconds", 0) or 0))
    defer_fullscreen = bool(cfg.get("defer_when_fullscreen", False))

    user32 = ctypes.windll.user32
    user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
    user32.GetAncestor.restype = wt.HWND
    user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = wt.LONG
    user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
    user32.SetWindowLongW.restype = wt.LONG
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
    user32.SetWindowPos.restype = wt.BOOL
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowRect.restype = wt.BOOL
    dpi = user32.GetDpiForSystem() or 96
    scale = dpi / 96.0
    px = lambda n: max(1, int(round(n * scale)))

    cards: list[dict] = _merge_cards([], drain_queue(), max_cards)
    if not cards:
        kernel32.CloseHandle(mutex)
        return

    # Thread-local WH_CBT hook cancels Win32 activation ONLY while showing/mapping
    # the window (suppress_activate=True), then lets normal mouse clicks flow through
    # while WS_EX_NOACTIVATE keeps clicks from stealing foreground focus.
    suppress_activate = True
    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
    user32.SetWindowsHookExW.restype = wt.HANDLE
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.CallNextHookEx.argtypes = [wt.HANDLE, ctypes.c_int, wt.WPARAM, wt.LPARAM]
    user32.UnhookWindowsHookEx.argtypes = [wt.HANDLE]

    def _cbt_no_activate(code: int, wparam: int, lparam: int) -> int:
        if code == 5 and suppress_activate:  # HCBT_ACTIVATE during initial show only
            return 1
        if code == 3:  # HCBT_CREATEWND
            h = int(wparam)
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(h, cls, 64)
            if cls.value == "TkTopLevel":
                ex = user32.GetWindowLongW(h, -20)
                user32.SetWindowLongW(h, -20, ex | 0x00000080 | 0x08000000)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _install_cbt_guard():
        return user32.SetWindowsHookExW(5, cbt_cb_ref, None, kernel32.GetCurrentThreadId())

    def _remove_cbt_guard() -> None:
        nonlocal cbt_hook, suppress_activate
        suppress_activate = False
        if cbt_hook:
            user32.UnhookWindowsHookEx(cbt_hook)
            cbt_hook = None

    cbt_cb_ref = HOOKPROC(_cbt_no_activate)
    cbt_hook = _install_cbt_guard()

    root = tk.Tk()
    root.withdraw()
    outer_bg = ui_cfg.get("outer_bg", "#F3F5F8")
    card_bg = ui_cfg.get("card_bg", "#FFFFFF")
    card_border = ui_cfg.get("card_border", "#DCE2EC")
    root.tk.call("tk", "scaling", dpi / 72.0)

    win = tk.Toplevel(root)
    win.withdraw()
    win.overrideredirect(True)
    win.configure(bg=outer_bg)

    installed_fonts = set(tkfont.families(root))

    def pick_font(candidates: list[str]) -> str:
        for name in candidates:
            if name in installed_fonts:
                return name
        return "Microsoft YaHei UI"

    font_en = pick_font(ui_cfg.get("font_en_title", ["Segoe UI Variable Display", "Segoe UI", "Microsoft YaHei UI"]))
    font_en_text = pick_font(ui_cfg.get("font_en_text", ["Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI"]))
    font_ui = pick_font(ui_cfg.get("font_zh", ["Microsoft YaHei UI", "Segoe UI"])) if lang == "zh" else font_en_text

    f_header = tkfont.Font(root=root, family=font_ui, size=9, weight="bold")
    f_title = tkfont.Font(root=root, family=font_en, size=10, weight="bold")
    f_pill = tkfont.Font(root=root, family=font_ui, size=8, weight="bold")
    f_time = tkfont.Font(root=root, family=font_en_text, size=8)
    f_meta = tkfont.Font(root=root, family=font_ui, size=8)
    f_body = tkfont.Font(root=root, family=font_ui, size=9)
    f_btn_primary = tkfont.Font(root=root, family=font_ui, size=8, weight="bold")
    f_btn_secondary = tkfont.Font(root=root, family=font_ui, size=8)
    f_close = tkfont.Font(root=root, family=font_en_text, size=9, weight="bold")

    win11_dwm = sys.getwindowsversion().build >= 22000
    outer = tk.Frame(
        win,
        bg=outer_bg,
        highlightbackground="#CFD7E3",
        highlightthickness=0 if win11_dwm else px(1),
    )
    outer.pack(fill="both", expand=True)

    header = tk.Frame(outer, bg=outer_bg)
    header_lbl = tk.Label(header, text="", bg=outer_bg, fg="#4A5568", font=f_header)
    header_lbl.pack(side="left", padx=(px(10), 0), pady=px(6))
    header_img_refs: list[object] = []

    def clear_all() -> None:
        cards.clear()
        root.after(10, root.destroy)

    if HAS_PIL:
        cw = f_btn_secondary.measure(tr["clear_all"]) + px(18)
        ch = f_btn_secondary.metrics("linespace") + px(6)
        c_norm = ImageTk.PhotoImage(_draw_rounded_fill(cw, ch, px(5), outer_bg, ("#E8EDF4",)), master=root)
        c_hov = ImageTk.PhotoImage(_draw_rounded_fill(cw, ch, px(5), outer_bg, ("#D8E0EC",)), master=root)
        header_img_refs.extend([c_norm, c_hov])
        clear_cv = tk.Canvas(header, width=cw, height=ch, bd=0, highlightthickness=0, bg=outer_bg, cursor="hand2")
        clear_bg_id = clear_cv.create_image(0, 0, anchor="nw", image=c_norm)
        clear_cv.create_text(cw / 2, ch / 2, text=tr["clear_all"], fill="#334155", font=f_btn_secondary)
        clear_cv.bind("<Enter>", lambda _e: clear_cv.itemconfigure(clear_bg_id, image=c_hov))
        clear_cv.bind("<Leave>", lambda _e: clear_cv.itemconfigure(clear_bg_id, image=c_norm))
        clear_cv.bind("<ButtonRelease-1>", lambda _e: clear_all())
        clear_cv.pack(side="right", padx=px(9), pady=px(5))
    else:
        tk.Button(
            header,
            text=tr["clear_all"],
            bg="#E8EDF4",
            fg="#334155",
            activebackground="#D8E0EC",
            bd=0,
            relief="flat",
            cursor="hand2",
            font=f_btn_secondary,
            padx=px(8),
            pady=px(2),
            command=clear_all,
        ).pack(side="right", padx=px(8), pady=px(4))

    body_container = tk.Frame(outer, bg=outer_bg)
    body_container.pack(fill="both", expand=True, padx=px(8), pady=(px(4), px(8)))

    icon_cache: dict[str, object] = {}
    card_img_refs: list[object] = []
    win_rect = [0, 0, 0, 0]
    last_work_area: tuple[int, int, int, int] | None = None
    last_failed_pos: tuple[int, int] | None = None
    shown_once = False
    currently_hidden = False

    def get_client_icon(source: str, meta: dict):
        if source in icon_cache:
            return icon_cache[source]
        if not HAS_PIL:
            icon_cache[source] = None
            return None
        size = px(18)
        for folder in (CUSTOM_ICON_DIR, CACHE_ICON_DIR):
            cand = folder / f"{source}.png"
            if cand.exists():
                try:
                    bg_im = Image.new("RGBA", (size, size), hex_rgb(card_bg) + (255,))
                    fg_im = Image.open(cand).convert("RGBA").resize((size, size), Image.LANCZOS)
                    comp = Image.alpha_composite(bg_im, fg_im).convert("RGB")
                    photo = ImageTk.PhotoImage(comp, master=root)
                    icon_cache[source] = photo
                    return photo
                except Exception:
                    pass
        stops = meta.get("accent_gradient", [meta.get("accent", "#64748B")])
        badge_style = "spark" if source == "claude" else "dot"
        photo = ImageTk.PhotoImage(_draw_fallback_badge(size, stops, style=badge_style), master=root)
        icon_cache[source] = photo
        return photo

    def get_top_hwnd() -> int:
        hwnd = win.winfo_id()
        return user32.GetAncestor(hwnd, 2) or hwnd

    def apply_window_style() -> None:
        hwnd = get_top_hwnd()
        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(
            hwnd, GWL_EXSTYLE, style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        )
        if win11_dwm:
            try:
                dwmapi = ctypes.windll.dwmapi
                dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
                dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(ctypes.c_uint32(0x00E3D7CF)), 4)
            except Exception:
                pass

    def get_primary_work_area() -> tuple[int, int, int, int]:
        work = wt.RECT()
        user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0)
        return (work.left, work.top, work.right, work.bottom)

    def get_actual_rect() -> tuple[int, int, int, int] | None:
        r = wt.RECT()
        if user32.GetWindowRect(get_top_hwnd(), ctypes.byref(r)):
            return (r.left, r.top, r.right, r.bottom)
        return None

    def is_pointer_over_window() -> bool:
        pt = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(pt)):
            return False
        x0, y0, x1, y1 = win_rect
        return x0 <= pt.x <= x1 and y0 <= pt.y <= y1

    def position_bottom_right() -> None:
        nonlocal shown_once, currently_hidden, suppress_activate, cbt_hook, last_work_area, last_failed_pos
        win.update_idletasks()
        if defer_fullscreen and is_fullscreen_busy():
            if shown_once:
                win.withdraw()
                shown_once = False
            currently_hidden = True
            return

        base_w = int(ui_cfg.get("card_width", 368)) + 16
        w = px(base_w)
        h = win.winfo_reqheight()
        work_tuple = get_primary_work_area()
        margin = px(16)
        x, y, x2, y2 = _compute_bottom_right_rect(work_tuple, w, h, margin)
        last_work_area = work_tuple
        win_rect[:] = [x, y, x2, y2]
        currently_hidden = False
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.update_idletasks()
        if not shown_once:
            # Block Win32 activation strictly while mapping, then unhook so clicks & destroy run cleanly.
            suppress_activate = True
            if not cbt_hook:
                cbt_hook = _install_cbt_guard()
            try:
                apply_window_style()
                win.attributes("-topmost", True)
                win.deiconify()
                win.update_idletasks()
                apply_window_style()
                user32.SetWindowPos(get_top_hwnd(), wt.HWND(-1), x, y, w, h, 0x0010 | 0x0040)
            finally:
                root.after(80, _remove_cbt_guard)
            shown_once = True
            last_failed_pos = None
            return
        apply_window_style()
        hwnd = get_top_hwnd()
        # Typed 64-bit HWND_TOPMOST (-1), SWP_NOACTIVATE (0x0010) | SWP_SHOWWINDOW (0x0040)
        user32.SetWindowPos(hwnd, wt.HWND(-1), x, y, w, h, 0x0010 | 0x0040)
        after = get_actual_rect()
        if after is not None and (abs(after[0] - x) > 6 or abs(after[1] - y) > 6):
            last_failed_pos = (after[0], after[1])
        else:
            last_failed_pos = None

    def dismiss_card(card_id: str) -> None:
        nonlocal cards
        cards = [c for c in cards if c.get("id") != card_id]
        if not cards:
            # Defer destroy out of Canvas tag_bind event dispatch to prevent Tcl use-after-free.
            root.after(10, root.destroy)
            return
        root.after(10, render_cards)

    def open_and_dismiss(card_id: str, card_item: dict) -> None:
        focus_client_window(
            card_item.get("source", "antigravity"),
            cfg,
            project=card_item.get("project", ""),
            title_hint=card_item.get("title_hint", ""),
            deep_link=card_item.get("deep_link", ""),
        )
        dismiss_card(card_id)

    def render_cards() -> None:
        for child in body_container.winfo_children():
            child.destroy()
        card_img_refs.clear()

        if len(cards) >= 2:
            header_lbl.configure(text=tr["header"].format(n=len(cards)))
            if not header.winfo_ismapped():
                header.pack(fill="x", before=body_container)
            body_container.pack_configure(pady=(px(2), px(8)))
        else:
            if header.winfo_ismapped():
                header.pack_forget()
            body_container.pack_configure(pady=(px(8), px(8)))

        card_w = px(int(ui_cfg.get("card_width", 368)))
        for idx, item in enumerate(reversed(cards[-max_cards:])):
            source = item.get("source", "antigravity")
            meta = clients.get(source) or next(iter(clients.values()))
            is_err = bool(item.get("is_error"))
            is_att = (not is_err) and (bool(item.get("is_attention")) or item.get("kind") == "attention")
            att_type = str(item.get("attention_type") or "").strip().lower()
            if is_err:
                accent = "#D93025"
                grad_stops = ["#D93025"]
                pill_stops = ["#FCE8E6"]
                pill_fg = "#A50E0E"
                focus_label = tr["focus"]
            elif is_att:
                accent = "#D97706"
                grad_stops = ["#F59E0B", "#D97706"]
                pill_stops = ["#FEF3C7"]
                pill_fg = "#92400E"
                focus_label = (
                    tr["focus_approval"]
                    if att_type == "approval"
                    else (tr["focus_decision"] if att_type == "decision" else tr["focus"])
                )
            else:
                accent = meta.get("accent", "#4D6BFE")
                grad_stops = meta.get("accent_gradient", [accent])
                pill_stops = meta.get("pill_gradient", [meta.get("pill_bg", "#EEF4FF")])
                pill_fg = meta.get("pill_fg", "#1E293B")
                focus_label = tr["focus"]
            status_text = item.get("status") or (
                tr["error"] if is_err else (tr["attention"] if is_att else tr["done"])
            )
            cid = item["id"]
            proj = item.get("project", "")
            summary = item.get("summary", tr["default_done"])
            time_str = item.get("time", "")

            if HAS_PIL:
                cv = tk.Canvas(
                    body_container,
                    width=card_w,
                    height=px(110),
                    bd=0,
                    highlightthickness=0,
                    bg=outer_bg,
                )
                cv.pack(fill="x", pady=(0 if idx == 0 else px(7), 0))

                x0 = px(20)
                x_right = card_w - px(14)
                inner_w = x_right - x0
                y_top = px(11)
                icon_img = get_client_icon(source, meta)
                x_brand = x0
                if icon_img is not None:
                    cv.create_image(x0, y_top + px(1), anchor="nw", image=icon_img)
                    x_brand += px(24)

                y_mid = y_top + px(10)
                label_txt = meta.get("label", source)
                cv.create_text(x_brand, y_mid, anchor="w", text=label_txt, fill="#0F172A", font=f_title)
                brand_w = f_title.measure(label_txt)

                pw = f_pill.measure(status_text) + px(14)
                ph = f_pill.metrics("linespace") + px(4)
                pill_tk = ImageTk.PhotoImage(
                    _draw_rounded_fill(pw, ph, px(4), card_bg, pill_stops), master=root
                )
                card_img_refs.append(pill_tk)
                y_pill = y_mid - ph // 2

                if layout_mode == "dual":
                    # Layout "dual" (Option 1): status pill pinned top-right with time; 62/38 full-width buttons.
                    x_pill = x_right - pw
                    cv.create_image(x_pill, y_pill, anchor="nw", image=pill_tk)
                    cv.create_text(x_pill + pw / 2, y_pill + ph / 2, text=status_text, fill=pill_fg, font=f_pill)
                    cv.create_text(x_pill - px(8), y_mid, anchor="e", text=time_str, fill="#64748B", font=f_time)
                else:
                    # Layout "single" (Option 4, default): pill left + subtle top-right × close + single full-width Focus button.
                    x_pill = x_brand + brand_w + px(8)
                    cv.create_image(x_pill, y_pill, anchor="nw", image=pill_tk)
                    cv.create_text(x_pill + pw / 2, y_pill + ph / 2, text=status_text, fill=pill_fg, font=f_pill)

                    xsz = px(20)
                    x_norm = ImageTk.PhotoImage(
                        _draw_rounded_fill(xsz, xsz, px(5), card_bg, ["#F1F5F9"]), master=root
                    )
                    x_hov = ImageTk.PhotoImage(
                        _draw_rounded_fill(xsz, xsz, px(5), card_bg, ["#E2E8F0"]), master=root
                    )
                    card_img_refs.extend([x_norm, x_hov])
                    xx = x_right - xsz
                    xy = y_mid - xsz // 2
                    tx = f"close_{idx}"
                    x_bg_id = cv.create_image(xx, xy, anchor="nw", image=x_norm, tags=(tx,))
                    x_txt_id = cv.create_text(
                        xx + xsz / 2, xy + xsz / 2 - px(0.5), text="×", fill="#64748B", font=f_close, tags=(tx,)
                    )
                    cv.tag_bind(
                        tx,
                        "<Enter>",
                        lambda _e, c=cv, i=x_bg_id, ti=x_txt_id, im=x_hov: (
                            c.itemconfigure(i, image=im),
                            c.itemconfigure(ti, fill="#0F172A"),
                            c.configure(cursor="hand2"),
                        ),
                    )
                    cv.tag_bind(
                        tx,
                        "<Leave>",
                        lambda _e, c=cv, i=x_bg_id, ti=x_txt_id, im=x_norm: (
                            c.itemconfigure(i, image=im),
                            c.itemconfigure(ti, fill="#64748B"),
                            c.configure(cursor=""),
                        ),
                    )
                    cv.tag_bind(tx, "<ButtonRelease-1>", lambda _e, _id=cid: dismiss_card(_id))
                    cv.create_text(xx - px(8), y_mid, anchor="e", text=time_str, fill="#64748B", font=f_time)

                y_cur = max(y_top + px(22), y_pill + ph + px(5))
                if proj:
                    proj_id = cv.create_text(
                        x0, y_cur, anchor="nw", text=f"{tr['project_prefix']}{proj}", fill="#64748B", font=f_meta
                    )
                    pb = cv.bbox(proj_id)
                    y_cur = (pb[3] if pb else y_cur + f_meta.metrics("linespace")) + px(4)

                sum_id = cv.create_text(
                    x0,
                    y_cur,
                    anchor="nw",
                    text=summary,
                    fill="#334155",
                    font=f_body,
                    width=inner_w,
                )
                sb = cv.bbox(sum_id)
                y_btn = (sb[3] if sb else y_cur + f_body.metrics("linespace")) + px(10)

                b_h = f_btn_primary.metrics("linespace") + px(11)
                gap = px(8)
                if layout_mode == "dual":
                    b1_w = int(round((inner_w - gap) * 0.62))
                    b2_w = inner_w - gap - b1_w
                else:
                    b1_w = inner_w
                    b2_w = 0

                if is_err:
                    b1_norm = ImageTk.PhotoImage(
                        _draw_rounded_fill(b1_w, b_h, px(6), card_bg, ["#D93025"]), master=root
                    )
                    b1_hov = ImageTk.PhotoImage(
                        _draw_rounded_fill(b1_w, b_h, px(6), card_bg, ["#B91C1C"]), master=root
                    )
                    b1_fg = "#FFFFFF"
                elif is_att:
                    b1_norm = ImageTk.PhotoImage(
                        _draw_grad_outline_btn(b1_w, b_h, px(6), max(2, px(1.5)), card_bg, grad_stops, "#FFFBEB"),
                        master=root,
                    )
                    b1_hov = ImageTk.PhotoImage(
                        _draw_grad_outline_btn(b1_w, b_h, px(6), max(2, px(1.5)), card_bg, grad_stops, "#FEF3C7"),
                        master=root,
                    )
                    b1_fg = "#92400E"
                else:
                    b1_norm = ImageTk.PhotoImage(
                        _draw_grad_outline_btn(b1_w, b_h, px(6), max(2, px(1.5)), card_bg, grad_stops, card_bg),
                        master=root,
                    )
                    b1_hov = ImageTk.PhotoImage(
                        _draw_grad_outline_btn(b1_w, b_h, px(6), max(2, px(1.5)), card_bg, grad_stops, "#F8FAFC"),
                        master=root,
                    )
                    b1_fg = "#1E293B"
                card_img_refs.extend([b1_norm, b1_hov])

                t1 = f"focus_{idx}"
                b1_bg_id = cv.create_image(x0, y_btn, anchor="nw", image=b1_norm, tags=(t1,))
                cv.create_text(
                    x0 + b1_w / 2, y_btn + b_h / 2, text=focus_label, fill=b1_fg, font=f_btn_primary, tags=(t1,)
                )
                cv.tag_bind(t1, "<Enter>", lambda _e, c=cv, i=b1_bg_id, im=b1_hov: (c.itemconfigure(i, image=im), c.configure(cursor="hand2")))
                cv.tag_bind(t1, "<Leave>", lambda _e, c=cv, i=b1_bg_id, im=b1_norm: (c.itemconfigure(i, image=im), c.configure(cursor="")))
                cv.tag_bind(t1, "<ButtonRelease-1>", lambda _e, _id=cid, _it=item: open_and_dismiss(_id, _it))

                if b2_w > 0:
                    b2_norm = ImageTk.PhotoImage(
                        _draw_rounded_fill(b2_w, b_h, px(6), card_bg, ["#F1F5F9"]), master=root
                    )
                    b2_hov = ImageTk.PhotoImage(
                        _draw_rounded_fill(b2_w, b_h, px(6), card_bg, ["#E2E8F0"]), master=root
                    )
                    card_img_refs.extend([b2_norm, b2_hov])
                    x_b2 = x0 + b1_w + gap
                    t2 = f"dismiss_{idx}"
                    b2_bg_id = cv.create_image(x_b2, y_btn, anchor="nw", image=b2_norm, tags=(t2,))
                    cv.create_text(
                        x_b2 + b2_w / 2, y_btn + b_h / 2, text=tr["dismiss"], fill="#334155", font=f_btn_secondary, tags=(t2,)
                    )
                    cv.tag_bind(t2, "<Enter>", lambda _e, c=cv, i=b2_bg_id, im=b2_hov: (c.itemconfigure(i, image=im), c.configure(cursor="hand2")))
                    cv.tag_bind(t2, "<Leave>", lambda _e, c=cv, i=b2_bg_id, im=b2_norm: (c.itemconfigure(i, image=im), c.configure(cursor="")))
                    cv.tag_bind(t2, "<ButtonRelease-1>", lambda _e, _id=cid: dismiss_card(_id))

                card_h = y_btn + b_h + px(11)
                cv.configure(height=card_h)
                bg_tk = ImageTk.PhotoImage(
                    _draw_rounded_card_bg(
                        card_w,
                        card_h,
                        px(8),
                        outer_bg,
                        card_bg,
                        card_border,
                        grad_stops,
                        px(9),
                        px(10),
                        px(4),
                        card_h - px(20),
                    ),
                    master=root,
                )
                card_img_refs.append(bg_tk)
                bg_id = cv.create_image(0, 0, anchor="nw", image=bg_tk)
                cv.tag_lower(bg_id)
            else:
                card = tk.Frame(
                    body_container,
                    bg=card_bg,
                    highlightbackground=card_border,
                    highlightthickness=px(1),
                )
                card.pack(fill="x", pady=(0 if idx == 0 else px(6), 0))
                tk.Frame(card, bg=accent, width=px(5)).pack(side="left", fill="y")
                content = tk.Frame(card, bg=card_bg)
                content.pack(side="left", fill="both", expand=True, padx=px(10), pady=px(8))
                top_row = tk.Frame(content, bg=card_bg)
                top_row.pack(fill="x")
                tk.Label(top_row, text=meta.get("label", source), bg=card_bg, fg="#0F172A", font=f_title).pack(side="left")
                if layout_mode == "dual":
                    tk.Label(
                        top_row, text=status_text, bg=pill_stops[0], fg=pill_fg, font=f_pill, padx=px(6), pady=px(1)
                    ).pack(side="right")
                    tk.Label(top_row, text=time_str, bg=card_bg, fg="#64748B", font=f_time).pack(side="right", padx=(0, px(6)))
                else:
                    tk.Label(
                        top_row, text=status_text, bg=pill_stops[0], fg=pill_fg, font=f_pill, padx=px(6), pady=px(1)
                    ).pack(side="left", padx=(px(6), 0))
                    tk.Button(
                        top_row, text="×", bg="#F1F5F9", fg="#64748B", bd=0, relief="flat", cursor="hand2",
                        font=f_close, padx=px(5), pady=0, command=lambda _id=cid: dismiss_card(_id),
                    ).pack(side="right")
                    tk.Label(top_row, text=time_str, bg=card_bg, fg="#64748B", font=f_time).pack(side="right", padx=(0, px(6)))
                if proj:
                    tk.Label(
                        content, text=f"{tr['project_prefix']}{proj}", bg=card_bg, fg="#64748B", font=f_meta, anchor="w"
                    ).pack(fill="x", pady=(px(3), 0))
                tk.Label(
                    content,
                    text=summary,
                    bg=card_bg,
                    fg="#334155",
                    font=f_body,
                    justify="left",
                    anchor="w",
                    wraplength=px(330),
                ).pack(fill="x", pady=(px(4), px(7)))
                btn_row = tk.Frame(content, bg=card_bg)
                btn_row.pack(fill="x")
                tk.Button(
                    btn_row,
                    text=focus_label,
                    bg="#D93025" if is_err else ("#FFFBEB" if is_att else card_bg),
                    fg="#FFFFFF" if is_err else ("#92400E" if is_att else "#1E293B"),
                    bd=1,
                    relief="solid",
                    cursor="hand2",
                    font=f_btn_primary,
                    padx=px(10),
                    pady=px(3),
                    command=lambda _id=cid, _it=item: open_and_dismiss(_id, _it),
                ).pack(side="left", fill="x", expand=True)
                if layout_mode == "dual":
                    tk.Button(
                        btn_row,
                        text=tr["dismiss"],
                        bg="#F1F5F9",
                        fg="#334155",
                        bd=0,
                        relief="flat",
                        cursor="hand2",
                        font=f_btn_secondary,
                        padx=px(10),
                        pady=px(3),
                        command=lambda _id=cid: dismiss_card(_id),
                    ).pack(side="left", fill="x", expand=True, padx=(px(8), 0))

        position_bottom_right()

    last_tick = time.monotonic()
    pending_sound_items: list[dict] = []

    def poll_loop() -> None:
        nonlocal cards, last_tick, pending_sound_items, last_failed_pos
        now_t = time.monotonic()
        dt = max(0.0, now_t - last_tick)
        last_tick = now_t

        changed = False
        new_items = drain_queue()
        if new_items:
            cards = _merge_cards(cards, new_items, max_cards)
            changed = True
            if defer_fullscreen and is_fullscreen_busy():
                pending_sound_items.extend(new_items)
            else:
                play_notification_sound(new_items, cfg)

        if defer_fullscreen:
            fs_now = is_fullscreen_busy()
            if fs_now != currently_hidden:
                position_bottom_right()
                if not currently_hidden and pending_sound_items:
                    play_notification_sound(pending_sound_items, cfg)
                    pending_sound_items.clear()

        if auto_dismiss_sec > 0 and not currently_hidden and not is_pointer_over_window():
            kept = []
            for c in cards:
                c["_elapsed"] = float(c.get("_elapsed", 0.0)) + dt
                if c["_elapsed"] < auto_dismiss_sec:
                    kept.append(c)
                else:
                    changed = True
            cards = kept
            if not cards:
                root.destroy()
                return

        if changed:
            render_cards()
        elif shown_once and not currently_hidden:
            # Auto-reanchor if a display connects/disconnects, taskbar shifts, or Windows relocates the popup.
            cur_work = get_primary_work_area()
            if cur_work != last_work_area:
                last_failed_pos = None
            actual = get_actual_rect()
            if _needs_reanchor(
                last_work_area,
                cur_work,
                actual,
                (win_rect[0], win_rect[1], win_rect[2], win_rect[3]),
                last_failed_pos=last_failed_pos,
            ):
                position_bottom_right()
        root.after(300, poll_loop)

    render_cards()
    if currently_hidden:
        pending_sound_items.extend(cards)
    else:
        play_notification_sound(cards, cfg)
    root.after(300, poll_loop)
    try:
        root.mainloop()
    finally:
        _remove_cbt_guard()
        kernel32.CloseHandle(mutex)


def enqueue_demo(lang: str = "auto", layout: str = "") -> None:
    cfg = load_config()
    resolved = detect_language(lang if lang != "auto" else cfg.get("language", "auto"))
    tr = I18N[resolved]
    now = datetime.now().strftime("%H:%M:%S")
    if resolved == "en":
        samples = [
            ("workbuddy", "Finished draft review and aligned section terminology."),
            ("antigravity", "Task: Add retry backoff tests and verify timeout handling."),
            ("dsh", "Completed schema audit and flagged 3 field mismatches."),
            ("claude", "Fixed worker pool race condition; all 42 tests passed."),
            ("codex", "Refactored data pipeline and updated benchmark summary."),
        ]
    else:
        samples = [
            ("workbuddy", "已完成草稿校对与术语统一，等待确认修改。"),
            ("antigravity", "任务：补齐接口重试测试并校验超时处理逻辑。"),
            ("dsh", "已完成数据口径核查，标记出 3 处字段差异。"),
            ("claude", "已修复并发队列竞态问题，全部 42 项测试通过。"),
            ("codex", "已完成数据处理脚本重构并更新基准汇总表。"),
        ]

    for i, (src, msg) in enumerate(samples):
        enqueue_item(
            {
                "id": f"{time.time_ns()}_{i}",
                "source": src,
                "is_error": False,
                "status": tr["done"],
                "project": "demo-workspace",
                "summary": msg,
                "time": now,
            }
        )
        time.sleep(0.01)
    spawn_ui(lang=resolved, layout=layout)


def run_self_test() -> None:
    cfg = load_config()
    assert parse_hook_payload("antigravity", {"terminationReason": "USER_CANCELED"}, cfg, "en") is None
    b = parse_hook_payload(
        "antigravity",
        {"terminationReason": "NO_TOOL_CALL", "lastUserInput": "Run benchmarks", "cwd": r"C:\work\demo-app"},
        cfg,
        "en",
    )
    assert b and b["project"] == "demo-app" and b["summary"] == "Task: Run benchmarks" and b["status"] == "Done"
    c = parse_hook_payload(
        "codex",
        {"hook_event_name": "Stop", "last_assistant_message": "## Done\nAll checks passed.", "cwd": r"C:\work\demo-app"},
        cfg,
        "en",
    )
    assert c and c["source"] == "codex" and "All checks passed." in c["summary"]
    cl = parse_hook_payload(
        "claude",
        {"hook_event_name": "Stop", "stop_hook_active": False, "last_assistant_message": "Refactored module.", "cwd": r"C:\work\demo-app"},
        cfg,
        "zh",
    )
    assert cl and cl["source"] == "claude" and cl["status"] == "已完成"
    assert parse_hook_payload("claude", {"stop_hook_active": True}, cfg, "en") is None
    # Subagent filtering default False vs enabled True
    assert parse_hook_payload("claude", {"hook_event_name": "SubagentStop", "agent_id": "sub1", "last_assistant_message": "ok"}, cfg, "en") is None
    cfg_sub = copy.deepcopy(cfg)
    cfg_sub["notify_subagents"] = True
    sub_res = parse_hook_payload("claude", {"hook_event_name": "SubagentStop", "agent_id": "sub1", "last_assistant_message": "ok"}, cfg_sub, "en")
    assert sub_res and sub_res["is_subagent"] and sub_res["status"] == "Subagent Done"
    e = parse_hook_payload("dsh", {"reason": "error", "error": "Upstream timeout", "cwd": r"C:\work\demo-app"}, cfg, "en")
    assert e and e["is_error"] and e["status"] == "Error"
    stops = cfg["clients"]["antigravity"]["accent_gradient"]
    assert sample_gradient(stops, 0.0) == "#EA4335" and sample_gradient(stops, 1.0) == "#4285F4"
    os.environ["ELECTRON_RUN_AS_NODE"] = "1"
    sanitize_child_env()
    assert "ELECTRON_RUN_AS_NODE" not in os.environ
    print("SELF-TEST OK")


def main() -> None:
    sanitize_child_env()
    args = sys.argv[1:]
    lang = "auto"
    layout = ""
    cli_subagent = False
    cli_event = ""
    if "--subagent" in args:
        cli_subagent = True
        args = [a for a in args if a != "--subagent"]
    if "--event" in args:
        idx = args.index("--event")
        if idx + 1 < len(args):
            cli_event = args[idx + 1].strip().lower()
            args = args[:idx] + args[idx + 2 :]
    if "--lang" in args:
        idx = args.index("--lang")
        if idx + 1 < len(args):
            lang = args[idx + 1]
            args = args[:idx] + args[idx + 2 :]
    if "--layout" in args:
        idx = args.index("--layout")
        if idx + 1 < len(args):
            layout = args[idx + 1].strip().lower()
            args = args[:idx] + args[idx + 2 :]

    if len(args) >= 2 and args[0] == "--hook":
        run_hook(args[1].lower(), lang=lang, cli_subagent=cli_subagent, cli_event=cli_event)
    elif args == ["--ui"]:
        run_ui(lang_override=lang, layout_override=layout)
    elif args == ["--demo"]:
        enqueue_demo(lang=lang, layout=layout)
    elif args == ["--self-test"]:
        run_self_test()
    else:
        print(
            "Usage: agent_notifier.py --hook <codex|claude|antigravity|dsh|workbuddy> [--subagent] [--event <stop|approval|decision|notification>] "
            "| --ui | --demo [--lang zh|en] [--layout single|dual] | --self-test"
        )


if __name__ == "__main__":
    main()
