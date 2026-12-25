"""Extract official app icons from locally installed Windows clients into icons_cache/.

No third-party brand assets are distributed with this repository. Icons are read
strictly from executables or resources already installed on the user's own machine.
Custom user overrides placed in icons/<client>.png always take precedence.
"""

from __future__ import annotations

import ctypes
import io
import json
import os
import struct
import sys
import winreg
from pathlib import Path

try:
    from PIL import Image

    HAS_PIL = True
except Exception:
    HAS_PIL = False

ROOT_DIR = Path(__file__).resolve().parent
CUSTOM_ICON_DIR = ROOT_DIR / "icons"
CACHE_ICON_DIR = ROOT_DIR / "icons_cache"
ICON_SIZE = 128


def _normalize_square(img: "Image.Image", pad_ratio: float = 0.06) -> "Image.Image":
    rgba = img.convert("RGBA")
    bbox = rgba.getbbox()
    if bbox:
        rgba = rgba.crop(bbox)
    side = max(rgba.size)
    pad = max(1, int(round(side * pad_ratio)))
    canvas = Image.new("RGBA", (side + 2 * pad, side + 2 * pad), (0, 0, 0, 0))
    canvas.paste(rgba, (pad + (side - rgba.width) // 2, pad + (side - rgba.height) // 2), rgba)
    return canvas.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)


def _extract_pe_icon(exe_path: Path) -> "Image.Image | None":
    if not HAS_PIL or not exe_path.exists():
        return None
    try:
        kernel32 = ctypes.windll.kernel32
        LOAD_LIBRARY_AS_DATAFILE = 0x00000002
        RT_GROUP_ICON = 14
        RT_ICON = 3

        enum_proc = ctypes.WINFUNCTYPE(
            ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
        )
        kernel32.LoadLibraryExW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32]
        kernel32.LoadLibraryExW.restype = ctypes.c_void_p
        kernel32.FreeLibrary.argtypes = [ctypes.c_void_p]
        kernel32.EnumResourceNamesW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, enum_proc, ctypes.c_void_p]
        kernel32.FindResourceW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        kernel32.FindResourceW.restype = ctypes.c_void_p
        kernel32.LoadResource.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.LoadResource.restype = ctypes.c_void_p
        kernel32.LockResource.argtypes = [ctypes.c_void_p]
        kernel32.LockResource.restype = ctypes.c_void_p
        kernel32.SizeofResource.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.SizeofResource.restype = ctypes.c_uint32

        hmod = kernel32.LoadLibraryExW(str(exe_path), None, LOAD_LIBRARY_AS_DATAFILE)
        if not hmod:
            return None
        try:
            groups: list[int] = []

            def cb(_h, _t, name, _lp):
                groups.append(name)
                return True

            kernel32.EnumResourceNamesW(hmod, ctypes.c_void_p(RT_GROUP_ICON), enum_proc(cb), None)
            if not groups:
                return None
            hres = kernel32.FindResourceW(hmod, groups[0], ctypes.c_void_p(RT_GROUP_ICON))
            sz = kernel32.SizeofResource(hmod, hres)
            ptr = kernel32.LockResource(kernel32.LoadResource(hmod, hres))
            gdata = ctypes.string_at(ptr, sz)
            _, _, count = struct.unpack_from("<HHH", gdata, 0)
            best = None
            for i in range(count):
                off = 6 + i * 14
                w, h, _, _, _, bc, _, nid = struct.unpack_from("<BBBBHHIH", gdata, off)
                rw, rh = (256 if w == 0 else w), (256 if h == 0 else h)
                if best is None or (rw * rh, bc) > (best[0], best[1]):
                    best = (rw * rh, bc, nid, rw, rh)
            if not best:
                return None
            ihres = kernel32.FindResourceW(hmod, ctypes.c_void_p(best[2]), ctypes.c_void_p(RT_ICON))
            isz = kernel32.SizeofResource(hmod, ihres)
            iptr = kernel32.LockResource(kernel32.LoadResource(hmod, ihres))
            idata = ctypes.string_at(iptr, isz)
            if idata[:8] == b"\x89PNG\r\n\x1a\n":
                return Image.open(io.BytesIO(idata)).convert("RGBA")
            w_b = 0 if best[3] >= 256 else best[3]
            h_b = 0 if best[4] >= 256 else best[4]
            ico = struct.pack("<HHHBBBBHHII", 0, 1, 1, w_b, h_b, 0, 0, 1, best[1], len(idata), 22) + idata
            return Image.open(io.BytesIO(ico)).convert("RGBA")
        finally:
            kernel32.FreeLibrary(hmod)
    except Exception:
        return None


def _extract_asar_file(asar_path: Path, predicate) -> bytes | None:
    if not asar_path.exists():
        return None
    try:
        with asar_path.open("rb") as fh:
            _, hsize, _, jlen = struct.unpack("<4I", fh.read(16))
            header = json.loads(fh.read(jlen).decode("utf-8"))
            base = 8 + hsize

            def walk(node: dict, prefix: str = "") -> bytes | None:
                for k, v in node.get("files", {}).items():
                    full = f"{prefix}/{k}" if prefix else k
                    if "files" in v:
                        res = walk(v, full)
                        if res is not None:
                            return res
                    elif predicate(full) and v.get("offset") is not None:
                        fh.seek(base + int(v["offset"]))
                        return fh.read(int(v["size"]))
                return None

            return walk(header)
    except Exception:
        return None


def _local_programs() -> list[Path]:
    roots = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "Programs")
        roots.append(Path(local))
    pf = os.environ.get("ProgramFiles")
    if pf:
        roots.append(Path(pf))
    return roots


def _windows_apps_dirs(prefix: str) -> list[Path]:
    """Locate MSIX package install roots via AppModel registry without listing restricted WindowsApps."""
    found: list[Path] = []
    reg_roots = (
        (winreg.HKEY_CURRENT_USER, r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Appx\AppxAllUserStore\Applications"),
    )
    needle = prefix.rstrip("*").lower()
    for hive, subkey in reg_roots:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                i = 0
                while True:
                    try:
                        name = winreg.EnumKey(key, i)
                        i += 1
                    except OSError:
                        break
                    if not name.lower().startswith(needle):
                        continue
                    try:
                        with winreg.OpenKey(key, name) as pk:
                            root_str, _ = winreg.QueryValueEx(pk, "PackageRootFolder")
                            p = Path(root_str)
                            if p.exists() and p not in found:
                                found.append(p)
                    except OSError:
                        pass
        except OSError:
            pass
    # Fallback: read direct path hints from ~/.codex/config.toml if present
    if needle.startswith("openai.codex"):
        toml_p = Path.home() / ".codex" / "config.toml"
        if toml_p.exists():
            try:
                import re

                txt = toml_p.read_text(encoding="utf-8", errors="ignore")
                for m in re.finditer(r"([A-Za-z]:\\+Program Files\\+WindowsApps\\+OpenAI\.Codex_[^\\'\"/\r\n]+)", txt):
                    p = Path(m.group(1).replace("\\\\", "\\"))
                    if p.exists() and p not in found:
                        found.append(p)
            except Exception:
                pass
    return sorted(found, key=lambda p: p.name, reverse=True)


def extract_antigravity() -> "Image.Image | None":
    for base in _local_programs():
        ico = base / "antigravity" / "resources" / "app.asar.unpacked" / "icon.ico"
        if ico.exists():
            try:
                return _normalize_square(Image.open(ico))
            except Exception:
                pass
        exe = base / "antigravity" / "Antigravity.exe"
        im = _extract_pe_icon(exe)
        if im is not None:
            return _normalize_square(im)
    return None


def extract_workbuddy() -> "Image.Image | None":
    for base in _local_programs():
        exe = base / "WorkBuddy" / "WorkBuddy.exe"
        im = _extract_pe_icon(exe)
        if im is not None:
            return _normalize_square(im)
        wb_dir = base / "WorkBuddy" / "versions"
        if wb_dir.exists():
            for png in sorted(wb_dir.glob("*/resources/app.asar.unpacked/resources/icon.png"), reverse=True):
                try:
                    return _normalize_square(Image.open(png))
                except Exception:
                    pass
    return None


def extract_dsh() -> "Image.Image | None":
    for base in _local_programs():
        png = base / "DeepSeek Harness" / "resources" / "icon.png"
        if png.exists():
            try:
                raw = Image.open(png).convert("RGBA")
                w, h = raw.size
                pix = raw.load()
                out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                opix = out.load()
                # Extract the dark whale silhouette from the white rounded square and tint to DeepSeek blue.
                for y in range(int(h * 0.12), int(h * 0.88)):
                    for x in range(int(w * 0.10), int(w * 0.92)):
                        r, g, b, a = pix[x, y]
                        if a == 0:
                            continue
                        lum = 0.299 * r + 0.587 * g + 0.114 * b
                        if lum < 225:
                            alpha = int(max(0, min(255, round((225.0 - lum) / 140.0 * 255.0))))
                            if alpha > 0:
                                opix[x, y] = (0x4D, 0x6B, 0xFE, alpha)
                if out.getbbox():
                    return _normalize_square(out)
            except Exception:
                pass
        exe = base / "DeepSeek Harness" / "DeepSeek Harness.exe"
        im = _extract_pe_icon(exe)
        if im is not None:
            return _normalize_square(im)
    return None


def extract_codex() -> "Image.Image | None":
    for pkg in _windows_apps_dirs("OpenAI.Codex_*"):
        raw = _extract_asar_file(
            pkg / "app" / "resources" / "webview.asar",
            lambda p: "codex-app-ga-logo" in p.lower() and p.lower().endswith(".png"),
        )
        if raw:
            try:
                return _normalize_square(Image.open(io.BytesIO(raw)), pad_ratio=0.04)
            except Exception:
                pass
        fallback = pkg / "Assets" / "Square44x44Logo.targetsize-256_altform-lightunplated.png"
        if fallback.exists():
            try:
                return _normalize_square(Image.open(fallback), pad_ratio=0.05)
            except Exception:
                pass
    return None


def extract_claude() -> "Image.Image | None":
    for base in _local_programs():
        for rel in (
            Path("AnthropicClaude") / "claude.exe",
            Path("Claude") / "Claude.exe",
            Path("claude-desktop") / "Claude.exe",
        ):
            im = _extract_pe_icon(base / rel)
            if im is not None:
                return _normalize_square(im)
    for pkg in _windows_apps_dirs("Claude_*"):
        for cand in sorted((pkg / "Assets").glob("*256*.png")) if (pkg / "Assets").exists() else []:
            try:
                return _normalize_square(Image.open(cand))
            except Exception:
                pass
    return None


EXTRACTORS = {
    "antigravity": extract_antigravity,
    "codex": extract_codex,
    "claude": extract_claude,
    "dsh": extract_dsh,
    "workbuddy": extract_workbuddy,
}


def extract_all(force: bool = False) -> dict[str, str]:
    """Extract missing icons into icons_cache/. Returns {client: status}."""
    results: dict[str, str] = {}
    if not HAS_PIL:
        return {k: "skipped (Pillow not installed)" for k in EXTRACTORS}
    CACHE_ICON_DIR.mkdir(parents=True, exist_ok=True)
    for key, fn in EXTRACTORS.items():
        if (CUSTOM_ICON_DIR / f"{key}.png").exists() and not force:
            results[key] = "custom"
            continue
        dst = CACHE_ICON_DIR / f"{key}.png"
        if dst.exists() and not force:
            results[key] = "cached"
            continue
        im = fn()
        if im is not None:
            im.save(dst, format="PNG", optimize=True)
            results[key] = "extracted"
        else:
            results[key] = "not_found (using built-in geometric badge)"
    return results


def icon_status() -> dict[str, str]:
    out: dict[str, str] = {}
    for key in EXTRACTORS:
        if (CUSTOM_ICON_DIR / f"{key}.png").exists():
            out[key] = f"custom ({CUSTOM_ICON_DIR / (key + '.png')})"
        elif (CACHE_ICON_DIR / f"{key}.png").exists():
            out[key] = f"cached ({CACHE_ICON_DIR / (key + '.png')})"
        else:
            out[key] = "built-in geometric badge"
    return out


def main() -> None:
    args = sys.argv[1:]
    if "--status" in args:
        for k, v in icon_status().items():
            print(f"  {k:12s}: {v}")
        return
    force = "--force" in args
    res = extract_all(force=force)
    for k, v in res.items():
        print(f"  {k:12s}: {v}")


if __name__ == "__main__":
    main()
