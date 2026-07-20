"""Portable Chinese font configuration for generated Matplotlib charts."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional, Tuple


_CJK_SAMPLE = "中文字体产业链算力"

_FONT_PATH_CANDIDATES = (
    # macOS
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    # Windows
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
)

_FONT_FAMILY_CANDIDATES = (
    "Arial Unicode MS",
    "PingFang SC",
    "Hiragino Sans GB",
    "Heiti SC",
    "Microsoft YaHei",
    "Noto Sans CJK SC",
    "Noto Sans SC",
    "Source Han Sans CN",
    "WenQuanYi Micro Hei",
    "WenQuanYi Zen Hei",
)

_UNRELIABLE_FONT_NAMES = (
    "SimHei",
    "KaiTi",
    "Microsoft YaHei",
    "Noto Sans SC",
    "Noto Sans CJK SC",
    "WenQuanYi Micro Hei",
    "WenQuanYi Zen Hei",
    "Source Han Sans CN",
    "PingFang SC",
    "Heiti SC",
    "Arial Unicode MS",
)

_FONT_LITERAL_RE = re.compile(
    r"(?P<quote>['\"])(?:"
    + "|".join(re.escape(name) for name in _UNRELIABLE_FONT_NAMES)
    + r")(?P=quote)"
)


def _font_has_chinese_glyphs(font_path: str) -> bool:
    """Return whether a font can render a representative Simplified-Chinese sample."""
    try:
        from matplotlib import ft2font

        charmap = ft2font.FT2Font(font_path).get_charmap()
        return all(ord(char) in charmap for char in _CJK_SAMPLE)
    except Exception:
        return False


def _register_font_path(font_path: str, font_manager) -> Optional[Tuple[str, str]]:
    path = str(Path(font_path).expanduser())
    if not os.path.isfile(path) or not _font_has_chinese_glyphs(path):
        return None
    try:
        font_manager.fontManager.addfont(path)
        font_name = font_manager.FontProperties(fname=path).get_name()
        return font_name, path
    except Exception:
        return None


def resolve_chinese_font(font_manager=None) -> Tuple[Optional[str], Optional[str]]:
    """Find and register a Chinese-capable font available on the current system."""
    if font_manager is None:
        from matplotlib import font_manager

    configured_path = os.getenv("FINSIGHT_CJK_FONT_PATH")
    paths = ([configured_path] if configured_path else []) + list(_FONT_PATH_CANDIDATES)
    for font_path in paths:
        if not font_path:
            continue
        resolved = _register_font_path(font_path, font_manager)
        if resolved:
            return resolved

    for family in _FONT_FAMILY_CANDIDATES:
        try:
            path = font_manager.findfont(
                font_manager.FontProperties(family=family),
                fallback_to_default=False,
            )
        except Exception:
            continue
        resolved = _register_font_path(path, font_manager)
        if resolved:
            return resolved

    return None, None


def configure_chinese_font(matplotlib_module=None, font_manager=None) -> Tuple[str, Optional[str]]:
    """Configure Matplotlib and return ``(font family, font path)``."""
    if matplotlib_module is None:
        import matplotlib as matplotlib_module
    if font_manager is None:
        from matplotlib import font_manager

    font_name, font_path = resolve_chinese_font(font_manager)
    if not font_name:
        # Keep charts executable on machines without a CJK font. The caller can
        # surface this value in logs/configuration instead of silently choosing
        # a nonexistent hard-coded family such as SimHei.
        font_name = "DejaVu Sans"

    existing = list(matplotlib_module.rcParams.get("font.sans-serif", []))
    matplotlib_module.rcParams["font.family"] = "sans-serif"
    matplotlib_module.rcParams["font.sans-serif"] = [
        font_name,
        *[item for item in existing if item != font_name],
    ]
    matplotlib_module.rcParams["axes.unicode_minus"] = False
    return font_name, font_path


def install_seaborn_font_guard(seaborn_module, matplotlib_module, font_name: str) -> None:
    """Keep Seaborn style/theme calls from resetting the selected Chinese font."""
    for function_name in ("set_style", "set_theme"):
        original_attr = f"_finsight_original_{function_name}"
        original = getattr(seaborn_module, original_attr, None)
        if original is None:
            original = getattr(seaborn_module, function_name, None)
            if original is None:
                continue
            setattr(seaborn_module, original_attr, original)

        def guarded(*args, _original=original, **kwargs):
            result = _original(*args, **kwargs)
            matplotlib_module.rcParams["font.family"] = "sans-serif"
            matplotlib_module.rcParams["font.sans-serif"] = [font_name]
            matplotlib_module.rcParams["axes.unicode_minus"] = False
            return result

        setattr(seaborn_module, function_name, guarded)


def rewrite_chart_font_references(code: str, font_name: str) -> str:
    """Replace hard-coded, platform-dependent font literals in generated code."""
    if not code or not font_name:
        return code

    def replace(match: re.Match) -> str:
        quote = match.group("quote")
        return f"{quote}{font_name}{quote}"

    return _FONT_LITERAL_RE.sub(replace, code)
