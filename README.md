<div align="center">

# Agent Notifier

**Persistent bottom-right Windows notifications for desktop AI agent clients — alerts on task completion, approvals, decisions, and errors without stealing focus; click once to jump straight back.**

[![Windows 10/11](https://img.shields.io/badge/Windows-10%2F11-0078D4?style=flat-square)](#)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=flat-square)](LICENSE)

[**English**](#english) · [**简体中文**](#简体中文)

<br />

<img src="docs/demo-en.png" alt="Agent Notifier Demo (English)" width="400" />

</div>

---

<a id="english"></a>

## English

### Tabbed away while your agent was running and forgot to check back? Missed the chime on a quick break?

**Keep the reminder on screen until you're ready.** **Agent Notifier** stacks persistent, non-focus-stealing cards in the bottom-right corner across desktop AI clients — covering task completions, approval/decision prompts (amber cards), and errors (red cards). One click jumps straight back to the conversation or window.

### Install

```powershell
git clone https://github.com/Jaco528-git/agent-notifier.git
cd agent-notifier
pip install -r requirements.txt   # optional: rounded UI & local icon extraction
python install.py                 # auto-detects installed desktop clients (or --clients codex,claude)
python agent_notifier.py --demo   # preview
```

Existing config files are backed up automatically (`*.bak-*`), and unrelated hooks are left untouched. To remove:

```powershell
python install.py --uninstall
```

> [!IMPORTANT]
> **First-run hook approval:** Desktop clients with hook security prompts (such as **Codex** and **Claude (fku)**) ask you to approve the local hooks (`Stop` / `PermissionRequest` / `PreToolUse`) on first trigger. Verify each command points to your local `agent_notifier.py` before approving.

### Supported Desktop Clients

| Client | Hook / Config | Supported Events | Click "Focus" Behavior |
|---|---|---|---|
| **Codex** | `~/.codex/hooks.json` | Done / Error, Approvals (`PermissionRequest`), Decisions (`request_user_input`) | Jumps to the exact thread (`codex://threads/<id>`), falls back to window |
| **Claude (fku)** | `~/.claude/settings.json` | Done / Error, Approvals (`PermissionRequest`), Decisions (`AskUserQuestion`, `ExitPlanMode`, MCP elicitation) | Jumps to the local desktop session (`claude://code/continue`), falls back to window |
| **WorkBuddy** | `~/.workbuddy/settings.json` | Done / Error, Approvals (`PermissionRequest`), Decisions (`AskUserQuestion`, elicitation) | Jumps to the exact chat (`workbuddy://chat/<id>`), falls back to window |
| **Gemini (Antigravity)** | `~/.gemini/config/hooks.json` | Done / Error, Decisions (`ask_question`) *(Antigravity has no `PermissionRequest` hook yet)* | Matches and focuses the corresponding project window |
| **DeepSeek (DSH)** | `~/.dsh/profiles/desktop/cordis.patch.yml` | Done / Error, Approvals (`approval/asked`), Decisions (`ask_user_question`) | Focuses the DSH desktop window (restart DSH after install) |

### Configuration (`config.json`)

Edit `config.json` (created automatically on install) to customize any option:

| Key | Default | Description |
|---|---|---|
| `layout` | `"single"` | Card layout: `"single"` or `"dual"` (see comparison below) |
| `auto_dismiss_seconds` | `0` | `0` keeps cards on screen until closed; set `N` seconds to auto-dismiss (pauses while hovering) |
| `notify_attention` | `true` | `true` shows amber cards when an agent pauses for approval or a decision (auto-cleared once that turn finishes) |
| `notify_subagents` | `false` | `false` notifies main agent turns only; `true` also notifies when delegated subagents finish |
| `defer_when_fullscreen` | `false` | `true` holds popups silently during fullscreen games/presentations and shows them once you exit |
| `sound` | `false` | `true` enables Windows 11 native chimes globally (`sound_done` / `sound_attention` / `sound_error`, custom `.wav` supported); or set `"sound": true` inside `clients.<name>` for specific clients only |
| `language` | `"auto"` | `"auto"` follows Windows display language, or lock to `"en"` / `"zh"` |

<div align="center">
  <img src="docs/layouts-en.png" alt="Single vs Dual Card Layout (English)" width="760" />
</div>

- **Icons**: No third-party logos are bundled in this repo. `install.py` extracts icons from apps already installed on your PC into `icons_cache/` (git-ignored). Drop any PNG into `icons/<client>.png` to override.
- **Scope**: Windows 10/11 desktop clients only (not terminal/CLI sessions).

---

<a id="简体中文"></a>

## 简体中文

### 等待 Agent 运行期间摸鱼忘记切回？上个厕所错过了完成提示音？

**让提醒一直待在右下角就行。** **Agent Notifier** 统一接管多款桌面 AI 客户端的任务完成、待审批/待决策（琥珀黄卡）与异常中断（红卡）提醒，常驻不消失、不抢游戏或办公焦点，点一下直接回到对应对话或窗口。

<div align="center">
  <img src="docs/demo-zh.png" alt="Agent Notifier 中文实机效果" width="400" />
</div>

### 安装与卸载

```powershell
git clone https://github.com/Jaco528-git/agent-notifier.git
cd agent-notifier
pip install -r requirements.txt   # 可选：开启微圆角与本机图标提取
python install.py                 # 自动检测已装客户端（也可用 --clients codex,claude 指定）
python agent_notifier.py --demo   # 立刻预览效果
```

安装前自动备份原有配置（`*.bak-*`），不覆盖其他已有 Hook。卸载执行：

```powershell
python install.py --uninstall
```

> [!IMPORTANT]
> **首次运行需要审批信任 Hook**：**Codex**、**Claude (fku)** 等带 Hook 安全校验的客户端，首次触发时会弹出信任确认。核对命令路径指向本机 `agent_notifier.py` 后同意即可。

### 支持的桌面客户端

| 客户端 | 接入配置 | 支持的提醒类型 | 点击「切回窗口」效果 |
|---|---|---|---|
| **Codex** | `~/.codex/hooks.json` | 完成 / 异常、工具审批（`PermissionRequest`）、选项决策（`request_user_input`） | 走原生深链直达对应对话，不可用时回退切窗口 |
| **Claude (fku)** | `~/.claude/settings.json` | 完成 / 异常、工具审批（`PermissionRequest`）、提问与方案决策（`AskUserQuestion` / `ExitPlanMode` / MCP 弹窗） | 走原生深链直达对应本地会话，不可用时回退切窗口 |
| **WorkBuddy** | `~/.workbuddy/settings.json` | 完成 / 异常、工具审批（`PermissionRequest`）、选项决策（`AskUserQuestion` / 通知弹窗） | 走原生深链直达对应对话，不可用时回退切窗口 |
| **Gemini (Antigravity)** | `~/.gemini/config/hooks.json` | 完成 / 异常、选项决策（`ask_question`）*（Antigravity 官方暂未开放 `PermissionRequest` Hook）* | 按项目名匹配并切回对应项目窗口 |
| **DeepSeek (DSH)** | `~/.dsh/profiles/desktop/cordis.patch.yml` | 完成 / 异常、操作审批（`approval/asked`）、选项决策（`ask_user_question`） | 切回 DSH 客户端窗口（安装后重启 DSH 生效） |

### 自定义配置（`config.json`）

安装时会自动生成 `config.json`，需要调整参数直接修改该文件即可：

| 配置项 | 默认值 | 含义说明 |
|---|---|---|
| `layout` | `"single"` | 卡片排版：`"single"` 或 `"dual"`，效果见下图 |
| `auto_dismiss_seconds` | `0` | 弹窗保留时间：`0` 表示一直常驻直到手动关闭；填正整数表示 N 秒后自动消失（鼠标悬停时暂停倒计时） |
| `notify_attention` | `true` | `true` 在客户端等待审批或选项决策时弹出琥珀黄提醒卡（同一会话完成后自动清理旧待办卡） |
| `notify_subagents` | `false` | `false` 仅主 Agent 完工时弹窗；改为 `true` 后子 Agent 完成任务也会提醒 |
| `defer_when_fullscreen` | `false` | `false` 默认弹出但不抢焦点；改为 `true` 后全屏游戏/演示期间暂缓弹出，切回桌面再补弹 |
| `sound` | `false` | 改为 `true` 全局开启 Windows 11 原生提示音（`sound_done` / `sound_attention` / `sound_error`，支持填自定义 `.wav`）；也可只给单个客户端在 `clients.<端名>` 下加 `"sound": true` |
| `language` | `"auto"` | `"auto"` 随 Windows 系统显示语言自动切换中/英文，也可手动固定为 `"zh"` 或 `"en"` |

<div align="center">
  <img src="docs/layouts-zh.png" alt="两种卡片排版实机对比（single 与 dual）" width="760" />
</div>

- **图标说明**：仓库不含任何第三方官方图标；安装时自动从本机已装客户端提取图标缓存到 `icons_cache/`（不入库），也可把自定义 PNG 放进 `icons/<客户端名>.png` 替换。
- **适用范围**：仅面向 Windows 10/11 桌面客户端，不适配纯命令行 / CLI 工具。

---

[License](LICENSE)
