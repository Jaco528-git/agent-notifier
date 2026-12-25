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

### Install Options

Pass flags to `python install.py` (all preferences are saved to `config.json`, which you can also edit directly from `config.default.json`):

| Flag | Default | Description |
|---|---|---|
| `--clients <list>` | Auto-detect | Only configure specific clients, e.g. `--clients codex,claude,antigravity` |
| `--layout single\|dual` | `single` | `single`: top-right `×` + full-width Focus button; `dual`: right-aligned status pill + 62/38 Focus & Dismiss bar |
| `--timeout <seconds>` | `0` | Auto-dismiss cards after `N` seconds (pauses while hovering); `0` keeps cards on screen until closed |
| `--subagents` | Off | Also notify when delegated subagents finish (default notifies main agent turns only) |
| `--defer-fullscreen` | Off | Hold popups silently during fullscreen games/presentations and show them once you exit |
| `--sound` | Off | Play Windows 11 native chimes globally (`Windows Notify System Generic.wav` for done, `Windows Notify Messaging.wav` for errors; custom `.wav` supported in `config.json`) |
| `--sound-clients <list>` | Off | Enable chimes only for selected clients, e.g. `--sound-clients workbuddy` (avoids doubling other clients' built-in sounds) |
| `--lang auto\|en\|zh` | `auto` | UI language (`auto` follows Windows display language) |
| `--no-icons` | Off | Skip extracting icons from locally installed clients |
| `--dry-run` | Off | Preview planned hook changes without modifying any files |
| `--uninstall` | — | Remove Agent Notifier hooks while preserving unrelated hooks |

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

### 安装选项说明

执行 `python install.py` 时可按需附带以下参数（会自动写入 `config.json`，之后也可复制 `config.default.json` 手动微调）：

| 安装参数 | 默认值 | 含义说明 |
|---|---|---|
| `--clients <列表>` | 自动检测 | 只接入指定客户端，例如 `--clients codex,claude,antigravity` |
| `--layout single\|dual` | `single` | 卡片排版：`single` 为右上角 `×` + 底部满宽「切回窗口」；`dual` 为状态胶囊右移 + 底部 62/38「切回窗口 / 知道了」 |
| `--timeout <秒数>` | `0` | 弹窗保留时间：`0` 表示一直常驻直到手动关闭；填正整数表示 N 秒后自动消失（鼠标悬停时暂停倒计时） |
| `--subagents` | 关闭 | 开启后子 Agent 完成任务也会弹窗；默认仅主 Agent 完成时提醒 |
| `--defer-fullscreen` | 关闭 | 开启后在全屏游戏或演示期间暂缓弹出，切回桌面后补弹；默认直接弹出但不抢焦点 |
| `--sound` | 关闭 | 全局开启 Windows 11 原生提示音（完成音 `Windows Notify System Generic.wav` / 异常音 `Windows Notify Messaging.wav`，也可在 `config.json` 指定自定义 `.wav`） |
| `--sound-clients <列表>` | 关闭 | 仅给指定客户端开启内置提示音，例如 `--sound-clients workbuddy`（避免与其他客户端自带提示音叠音） |
| `--lang auto\|zh\|en` | `auto` | 界面语言：`auto` 随 Windows 系统显示语言自动切换中/英文 |
| `--no-icons` | 关闭 | 跳过自动从本机已装客户端提取图标 |
| `--dry-run` | 关闭 | 仅预览会修改哪些配置文件，不实际写入 |
| `--uninstall` | — | 一键卸载本插件 Hook，保留其他已有 Hook |

- **图标说明**：仓库不含任何第三方官方图标；安装时自动从本机已装客户端提取图标缓存到 `icons_cache/`（不入库），也可把自定义 PNG 放进 `icons/<客户端名>.png` 替换。
- **适用范围**：仅面向 Windows 10/11 桌面客户端，不适配纯命令行 / CLI 工具。

---

[License](LICENSE)
