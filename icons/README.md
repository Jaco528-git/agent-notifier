# Custom Icons / 自定义图标

This repository does **not** ship third-party brand logos or trademarked artwork.

When you run `python install.py` (or `python extract_icons.py`), Agent Notifier automatically extracts icons from supported clients already installed on your own Windows PC into `icons_cache/` (git-ignored).

To replace or add an icon manually, simply drop a square PNG file into this folder matching the client key in `config.default.json` (or `config.json`):

- `icons/codex.png`
- `icons/claude.png`
- `icons/dsh.png`
- `icons/antigravity.png`
- `icons/workbuddy.png`
- `icons/<your-custom-agent>.png`

Files in `icons/` always take priority over `icons_cache/` and the built-in geometric badges.

---

本仓库**不包含**任何第三方官方 Logo 或商标图片。

运行 `python install.py`（或 `python extract_icons.py`）时，程序会自动从你本机已安装的客户端提取图标并缓存在 `icons_cache/`（已在 `.gitignore` 忽略）。

如需手动替换或新增图标，直接把正方形透明 PNG 放入本目录，文件名对应配置中的客户端键名即可（如 `codex.png`、`claude.png`、`dsh.png`、`antigravity.png`、`workbuddy.png`）。本目录中的图片优先级最高。
