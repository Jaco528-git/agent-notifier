<div align="center">

# Agent Notifier

**Persistent bottom-right Windows notifications for desktop AI agent clients — stays on screen without stealing focus, click once to jump back to the finished conversation or window.**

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

### Got distracted while your agent was working? Missed the chime on a quick break?

**Keep the reminder on screen until you're ready.** **Agent Notifier** stacks persistent, non-focus-stealing cards in the bottom-right corner across desktop AI clients — one click jumps straight back to the finished conversation or window.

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
> **First-run hook approval:** Desktop clients with hook security prompts (such as **Codex** and **Claude (fku)**) ask you to approve the local `Stop` hook on first trigger. Verify the command points to your local `agent_notifier.py` before approving.

### Supported Desktop Clients

| Client | Hook / Config | Click "Focus" Behavior |
|---|---|---|
| **Codex** | `~/.codex/hooks.json` | Jumps to the exact thread (`codex://threads/<id>`), falls back to client window |
| **Claude (fku)** | `~/.claude/settings.json` | Jumps to the local desktop session (`claude://code/continue`), falls back to client window |
| **WorkBuddy** | `~/.workbuddy/settings.json` | Jumps to the exact chat (`workbuddy://chat/<id>`), falls back to client window |
| **Gemini (Antigravity)** | `~/.gemini/config/hooks.json` | Matches and focuses the corresponding project window |
| **DeepSeek (DSH)** | `~/.dsh/profiles/desktop/cordis.patch.yml` | Focuses the DSH desktop window (restart DSH after install) |

### Config, Icons & Notes

- **Options** (`config.default.json` -> `config.json`, or pass flags to `install.py`):
  - `layout`: `"single"` (default: top-right `×` + full-width Focus button) or `"dual"` (right-aligned status pill + 62/38 Focus & Dismiss bar) (`--layout dual`)
  - `auto_dismiss_seconds`: `0` (default, stays on screen) or `N` seconds with hover-pause (`--timeout 15`)
  - `notify_subagents`: `false` (default, main agent only) or `true` (`--subagents`)
  - `defer_when_fullscreen`: `false` (default, shows without stealing focus) or `true` to hold popups during fullscreen apps/games (`--defer-fullscreen`)
  - `sound`: `false` (default, avoids doubling client chimes) or `true` globally; override per client via `clients.<name>.sound` or `--sound-clients workbuddy` (uses Windows 11 native notification chimes for done / error, or any custom `.wav`)
  - `language`: `"auto"` / `"en"` / `"zh"`
- **Icons**: No third-party logos are bundled in this repo. `install.py` extracts icons from apps already installed on your PC into `icons_cache/` (git-ignored). Drop any PNG into `icons/<client>.png` to override.
- **Scope**: Windows 10/11 desktop clients only (not terminal/CLI sessions).

---

<a id="简体中文"></a>

## 简体中文

### 等 Agent 干活摸鱼忘了切回去？上个厕所错过了完成提示音？

**让提醒一直待在右下角就行。** **Agent Notifier** 统一接管多款桌面 AI 客户端的完成提醒，常驻不消失、不抢游戏或办公焦点，点一下直接回到对应对话或窗口。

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

| 客户端 | 接入配置 | 点击「切回窗口」效果 |
|---|---|---|
| **Codex** | `~/.codex/hooks.json` | 走原生深链直达对应对话，不可用时回退切客户端窗口 |
| **Claude (fku)** | `~/.claude/settings.json` | 走原生深链直达对应本地会话，不可用时回退切客户端窗口 |
| **WorkBuddy** | `~/.workbuddy/settings.json` | 走原生深链直达对应对话，不可用时回退切客户端窗口 |
| **Gemini (Antigravity)** | `~/.gemini/config/hooks.json` | 按项目名匹配并切回对应项目窗口 |
| **DeepSeek (DSH)** | `~/.dsh/profiles/desktop/cordis.patch.yml` | 切回 DSH 客户端窗口（安装后重启 DSH 生效） |

### 配置、图标与说明

- **常用选项**（复制 `config.default.json` 为 `config.json`，或在 `install.py` 传参）：
  - `layout`：`"single"`（默认：右上角 `×` 关闭 + 底部满宽「切回窗口」）或 `"dual"`（状态胶囊右移 + 底部 62/38 满宽「切回窗口 / 知道了」，`--layout dual`）
  - `auto_dismiss_seconds`：`0`（默认一直常驻）或填正整数秒数自动关闭，悬停暂停倒计时（`--timeout 15`）
  - `notify_subagents`：`false`（默认仅主 Agent 弹窗）或 `true`（`--subagents`）
  - `defer_when_fullscreen`：`false`（默认弹出但不抢焦点）或 `true`（全屏游戏/演示期间暂缓弹出，`--defer-fullscreen`）
  - `sound`：`false`（默认关闭，不与各客户端自带提示音叠音），可全局开启或按端单独开启（`clients.<客户端>.sound` 或 `--sound-clients workbuddy`，默认使用 Windows 11 原生完成/异常音，也可填自定义 `.wav`）
  - `language`：`"auto"` / `"zh"` / `"en"`
- **图标说明**：仓库不含任何第三方官方图标；安装时自动从本机已装客户端提取图标缓存到 `icons_cache/`（不入库），也可把自定义 PNG 放进 `icons/<客户端名>.png` 替换。
- **适用范围**：仅面向 Windows 10/11 桌面客户端，不适配纯命令行 / CLI 工具。

---

[License](LICENSE)
