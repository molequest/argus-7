#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Static checks for the LVGL UI files: widget bounds, unique IDs, fonts, glyph coverage, and wording."""

# Fonts with ignore_missing_glyphs draw nothing for a missing character, so a label can go blank
# without a build error. The glyph checks find those cases before a flash.

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# CI and this repo do not install the PyYAML type stubs
import yaml  # type: ignore[import-untyped, unused-ignore]

SCREEN_W: int = 800
SCREEN_H: int = 480
# A child may overlap its parent's edge by this many pixels before it counts as cut off
BOUNDS_SLACK_PX: int = 2
# Smallest button, dropdown, or switch side. The panel has about 5.2 px per mm, so 36 px is about 7 mm.
MIN_TOUCH_PX: int = 36
TOUCH_TYPES: frozenset[str] = frozenset({"button", "dropdown", "switch"})
# Labels with these long modes shorten or scroll their text on purpose, so their width is not checked
SHORTENING_MODES: frozenset[str] = frozenset({"DOT", "SCROLL", "SCROLL_CIRCULAR"})
PAGE_FILES: tuple[str, ...] = ("UI/canvas.yaml", "UI/hud.yaml")
WIDGET_TYPES: frozenset[str] = frozenset({
    "arc", "bar", "button", "buttonmatrix", "checkbox", "dropdown", "image", "label", "led",
    "line", "obj", "roller", "slider", "spinner", "switch", "tabview", "textarea",
})
# ESPHome's glyph list for a font that names no glyphs and no glyphsets
DEFAULT_GLYPHS: str = ' !"%()+=,-.:/?0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz°'
LABEL_CALLS: tuple[str, ...] = (
    "lv_label_set_text", "lv_label_set_text_fmt", "argus::set_label", "argus::set_text_cached",
    "argus::set_text_if_changed", "argus::set_label_cached",
)
_RE_LABEL_CALL = re.compile(r"(?:" + "|".join(re.escape(c) for c in LABEL_CALLS) + r")\(id\((\w+)\)(.*)")
_RE_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
_RE_FORMAT = re.compile(r"%[-+ 0#]*\d*(?:\.\d+)?(?:l|ll|h|z)?[a-zA-Z]")
_RE_SUBST = re.compile(r"\$\{[^}]+\}")
_RE_HIDDEN_FLAG = re.compile(r"lv_obj_(?:add|clear|remove)_flag\([^;]*LV_OBJ_FLAG_HIDDEN")
_RE_STANDBY = re.compile(r"standby", re.IGNORECASE)
_RE_C_ESCAPE = re.compile(r'\\(U[0-9a-fA-F]{8}|u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|[\\"\'nrt])')
_C_SIMPLE_ESCAPES: dict[str, str] = {"\\": "\\", '"': '"', "'": "'", "n": "\n", "r": "\r", "t": "\t"}


def _unescape_c_literal(literal: str) -> str:
    """Decode C string escapes (\\U, \\u, \\x, \\n, etc.) while keeping UTF-8 text intact."""
    def _repl(match: re.Match[str]) -> str:
        seq = match.group(1)
        if seq[0] in ("U", "u", "x"):
            return chr(int(seq[1:], 16))
        return _C_SIMPLE_ESCAPES[seq]

    return _RE_C_ESCAPE.sub(_repl, literal)


@dataclass(frozen=True)
class Tagged:
    """An ESPHome-tagged YAML value, kept as its tag and raw text."""

    tag: str
    value: Any


def _construct_tagged(loader: Any, suffix: str, node: Any) -> Tagged:
    """Build a Tagged value for any ESPHome tag."""
    if isinstance(node, yaml.ScalarNode):
        return Tagged(suffix, loader.construct_scalar(node))
    if isinstance(node, yaml.SequenceNode):
        return Tagged(suffix, loader.construct_sequence(node, deep=True))
    assert isinstance(node, yaml.MappingNode)
    return Tagged(suffix, loader.construct_mapping(node, deep=True))


# A SafeLoader that keeps ESPHome tags such as !lambda and !include as Tagged values
_Loader: Any = type("_Loader", (yaml.SafeLoader,), {})
_Loader.add_multi_constructor("!", _construct_tagged)
# "<<: !include file" merges a file that this script does not read, so the line is dropped
_RE_MERGE_INCLUDE = re.compile(r"^\s*<<:\s*!include.*$", re.MULTILINE)


def load_yaml(path: Path) -> Any:
    """Load an ESPHome YAML file without resolving its tags or merged includes."""
    text = _RE_MERGE_INCLUDE.sub("", path.read_text(encoding="utf-8"))
    return yaml.load(text, Loader=_Loader)


def _include_target(node: Any, base_dir: Path) -> tuple[Any, Path, str] | None:
    """Load the file of an !include tag with its vars filled in. Return its data, folder, and a label."""
    if not isinstance(node, Tagged) or node.tag != "include":
        return None
    spec = node.value if isinstance(node.value, dict) else {"file": node.value}
    path = (base_dir / str(spec["file"])).resolve()
    text = path.read_text(encoding="utf-8")
    vars_map = spec.get("vars") or {}
    for key, val in vars_map.items():
        text = text.replace("${" + str(key) + "}", str(val))
    label = path.name + (" (" + ", ".join(f"{k}={v}" for k, v in vars_map.items()) + ")" if vars_map else "")
    return yaml.load(_RE_MERGE_INCLUDE.sub("", text), Loader=_Loader), path.parent, label


@dataclass
class Report:
    """Collected problems, each with the file it came from."""

    errors: list[str] = field(default_factory=list)

    def add(self, path: str, message: str) -> None:
        """Record one problem."""
        self.errors.append(f"{path}: {message}")


@dataclass
class Widget:
    """One LVGL widget with its geometry, text, and effective font."""

    kind: str
    wid: str
    conf: dict[str, Any]
    font: str | None
    parent_size: tuple[int | None, int | None]
    path: str


def _int_or_none(value: Any) -> int | None:
    """Return a plain pixel value, or None for percentages, sizes like SIZE_CONTENT, and lambdas."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _style_fonts(firmware_yaml: Path) -> dict[str, str]:
    """Map each LVGL style definition that sets a font to that font."""
    data = load_yaml(firmware_yaml)
    styles = (data.get("lvgl") or {}).get("style_definitions") or []
    return {s["id"]: s["text_font"] for s in styles if isinstance(s, dict) and "text_font" in s}


def _widget_font(conf: dict[str, Any], inherited: str | None, style_fonts: dict[str, str]) -> str | None:
    """Return the font a widget draws with: its own, then its styles, then its parent's."""
    font = conf.get("text_font")
    if isinstance(font, str):
        return font
    styles = conf.get("styles")
    for style in [styles] if isinstance(styles, str) else (styles or []):
        if isinstance(style, str) and style in style_fonts:
            return style_fonts[style]
    return inherited


def iter_widgets(
    node: Any, path: str, font: str | None, parent_size: tuple[int | None, int | None],
    style_fonts: dict[str, str], base_dir: Path,
) -> Iterator[Widget]:
    """Walk a page tree, following !include tags, and yield every widget with its parent's size and font."""
    included = _include_target(node, base_dir)
    if included is not None:
        data, inc_dir, inc_label = included
        yield from iter_widgets(data, inc_label, font, parent_size, style_fonts, inc_dir)
        return
    if isinstance(node, list):
        for item in node:
            yield from iter_widgets(item, path, font, parent_size, style_fonts, base_dir)
        return
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        if key in WIDGET_TYPES and isinstance(value, dict):
            wfont = _widget_font(value, font, style_fonts)
            yield Widget(key, str(value.get("id", "-")), value, wfont, parent_size, path)
            size = (_int_or_none(value.get("width")), _int_or_none(value.get("height")))
            yield from iter_widgets(value.get("widgets"), path, wfont, size, style_fonts, base_dir)
            for tab in value.get("tabs") or []:
                tab_inc = _include_target(tab, base_dir)
                if tab_inc is not None:
                    tab_data, tab_dir, tab_label = tab_inc
                    yield from iter_widgets(tab_data.get("widgets"), tab_label, wfont, size, style_fonts, tab_dir)
                elif isinstance(tab, dict):
                    yield from iter_widgets(tab.get("widgets"), path, wfont, size, style_fonts, base_dir)
        elif key == "widgets":
            yield from iter_widgets(
                value, path, _widget_font(node, font, style_fonts), parent_size, style_fonts, base_dir
            )


def font_glyphs(fonts_yaml: Path) -> dict[str, set[str] | None]:
    """Map each font ID to its exact glyph set, or None when glyphsets or an include make it broad."""
    result: dict[str, set[str] | None] = {}
    for font in load_yaml(fonts_yaml) or []:
        if not isinstance(font, dict) or "id" not in font:
            continue
        glyph_sources: list[Any] = [font.get("glyphs")]
        glyph_sources += [extra.get("glyphs") for extra in font.get("extras") or [] if isinstance(extra, dict)]
        if font.get("glyphsets") or any(isinstance(g, Tagged) for g in glyph_sources):
            result[font["id"]] = None
            continue
        chars: set[str] = set()
        for source in glyph_sources:
            for item in [source] if isinstance(source, str) else (source or []):
                chars.update(str(item))
        result[font["id"]] = chars if font.get("glyphs") is not None else chars | set(DEFAULT_GLYPHS)
    return result


def font_files(fonts_yaml: Path, font_dirs: list[Path]) -> dict[str, tuple[Path, int]]:
    """Map each font ID to its TTF file and pixel size, for the fonts whose file can be found."""
    result: dict[str, tuple[Path, int]] = {}
    for font in load_yaml(fonts_yaml) or []:
        if not isinstance(font, dict) or "id" not in font:
            continue
        spec, size = font.get("file"), int(font.get("size", 20))
        if isinstance(spec, str) and spec.startswith("gfonts://"):
            family, _, weight = spec[len("gfonts://"):].partition("@")
        elif isinstance(spec, dict) and spec.get("type") == "gfonts":
            family, weight = str(spec["family"]), str(spec.get("weight", "400"))
        elif isinstance(spec, str):
            local = (fonts_yaml.parent / spec).resolve()
            if local.is_file():
                result[font["id"]] = (local, size)
            continue
        else:
            continue
        # ESPHome caches Google Fonts as "<Family>@<weight>@<italic>@v1.ttf"
        name = f"{family.replace('+', ' ')}@{weight or '400'}@False@v1.ttf"
        for folder in font_dirs:
            if (folder / name).is_file():
                result[font["id"]] = (folder / name, size)
                break
    return result


def check_text_width(widgets: list[Widget], files: dict[str, tuple[Path, int]], report: Report) -> int:
    """Measure static label text against the label width with the real font. Return the number checked."""
    try:
        # Pillow is optional: the ESPHome image has it, a bare Python may not
        from PIL import ImageFont  # type: ignore[import-untyped, unused-ignore]
    except ImportError:
        return 0
    cache: dict[tuple[Path, int], Any] = {}
    checked = 0
    for w in widgets:
        text, width = w.conf.get("text"), _int_or_none(w.conf.get("width"))
        if w.kind != "label" or not isinstance(text, str) or width is None or "${" in text:
            continue
        if str(w.conf.get("long_mode", "WRAP")).upper() in SHORTENING_MODES or w.font not in files:
            continue
        key = files[w.font]
        if key not in cache:
            cache[key] = ImageFont.truetype(str(key[0]), key[1])
        checked += 1
        for line in text.split("\n"):
            px = float(cache[key].getlength(line))
            if px > width + 1:
                report.add(w.path, f"label {w.wid} text {line!r} is {px:.0f} px wide in a {width} px label ({w.font})")
    return checked


def _missing(text: str, glyphs: set[str]) -> str:
    """Return the characters of text that the glyph set lacks, in order and without repeats."""
    out = ""
    for ch in text:
        if ch not in glyphs and ch not in out and ch not in "\n\t":
            out += ch
    return out


def all_widgets(root: Path) -> list[Widget]:
    """Return every widget on every page, with included files expanded."""
    style_fonts = _style_fonts(root / "firmware/argus-7.yaml")
    widgets: list[Widget] = []
    for rel in PAGE_FILES:
        page = load_yaml(root / rel)
        widgets += iter_widgets(page.get("widgets"), rel, None, (SCREEN_W, SCREEN_H), style_fonts, (root / rel).parent)
    return widgets


def check_pages(root: Path, report: Report, widgets: list[Widget]) -> dict[str, Widget]:
    """Check bounds, IDs, fonts, touch sizes, static text glyphs, and wording. Return widgets by ID."""
    glyphs = font_glyphs(root / "UI/fonts.yaml")
    by_id: dict[str, Widget] = {}
    used_fonts: set[str] = set()
    for w in widgets:
        rel = w.path
        label = f"{w.kind} {w.wid}"
        if w.wid != "-":
            if w.wid in by_id:
                report.add(rel, f"duplicate widget id {w.wid} (also in {by_id[w.wid].path})")
            by_id[w.wid] = w
        if w.font is not None:
            used_fonts.add(w.font)
            if not w.font.startswith("montserrat_") and w.font not in glyphs:
                report.add(rel, f"{label} uses undefined font {w.font}")
        x, y = _int_or_none(w.conf.get("x")), _int_or_none(w.conf.get("y"))
        width, height = _int_or_none(w.conf.get("width")), _int_or_none(w.conf.get("height"))
        pw, ph = w.parent_size
        aligned = w.conf.get("align") not in (None, "TOP_LEFT")
        if not aligned and None not in (x, width, pw) and x + width > pw + BOUNDS_SLACK_PX:  # type: ignore[operator]
            report.add(rel, f"{label} ends at x={x + width} past its parent width {pw}")  # type: ignore[operator]
        if not aligned and None not in (y, height, ph) and y + height > ph + BOUNDS_SLACK_PX:  # type: ignore[operator]
            report.add(rel, f"{label} ends at y={y + height} past its parent height {ph}")  # type: ignore[operator]
        if w.kind in TOUCH_TYPES and any(v is not None and v < MIN_TOUCH_PX for v in (width, height)):
            report.add(rel, f"{label} is {width}x{height} px, smaller than the {MIN_TOUCH_PX} px touch minimum")
        text = w.conf.get("text")
        if isinstance(text, str):
            if _RE_STANDBY.search(text):
                report.add(rel, f"{label} says {text!r}: use Off or OFF, never Standby")
            fset = glyphs.get(w.font or "")
            miss = _missing(_RE_SUBST.sub("", text), fset) if fset is not None else ""
            if miss:
                report.add(rel, f"{label} text {text!r} has characters missing from {w.font}: {miss!r}")
    for font_id in sorted(set(glyphs) - used_fonts):
        report.add("UI/fonts.yaml", f"font {font_id} is not used by any widget")
    return by_id


def _code_files(root: Path) -> list[Path]:
    """Return the YAML files whose lambdas write to UI labels."""
    ui_files = [p for p in sorted((root / "UI").glob("*.yaml")) if p.name != "fonts.yaml"]
    return [*ui_files, root / "firmware/argus-7.yaml", *sorted((root / "firmware/packages").glob("*.yaml"))]


def check_code(root: Path, widgets: dict[str, Widget], report: Report) -> None:
    """Check the text that lambdas write to labels, and banned LVGL flag calls."""
    glyphs = font_glyphs(root / "UI/fonts.yaml")
    for path in _code_files(root):
        rel = str(path.relative_to(root))
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if _RE_HIDDEN_FLAG.search(line):
                report.add(f"{rel}:{lineno}", "use lv_obj_set_hidden(), not a flag call with LV_OBJ_FLAG_HIDDEN")
            # A one-line lambda in a YAML double-quoted string writes its C quotes as \"
            code = line.replace('\\"', '"') if 'lambda: "' in line else line
            match = _RE_LABEL_CALL.search(code)
            if match is None or match.group(1) not in widgets:
                continue
            target = widgets[match.group(1)]
            for literal in _RE_STRING.findall(match.group(2)):
                text = _RE_SUBST.sub("", _RE_FORMAT.sub("", literal.replace("%%", "%")))
                text = _unescape_c_literal(text)
                if _RE_STANDBY.search(text):
                    report.add(f"{rel}:{lineno}", f"{target.wid} gets {literal!r}: use Off or OFF, never Standby")
                fset = glyphs.get(target.font or "")
                miss = _missing(text, fset) if fset is not None else ""
                if miss:
                    report.add(f"{rel}:{lineno}", f"{target.wid} ({target.font}) gets {literal!r}, missing {miss!r}")


def check_all(root: Path, font_dirs: list[Path] | None = None) -> tuple[Report, str]:
    """Run every UI check. Return the problems and a one-line summary."""
    report = Report()
    widgets = all_widgets(root)
    by_id = check_pages(root, report, widgets)
    check_code(root, by_id, report)
    dirs = font_dirs or [root / "firmware/.esphome/font"]
    measured = check_text_width(widgets, font_files(root / "UI/fonts.yaml", dirs), report)
    width_note = f"{measured} label widths measured" if measured else "text width skipped (no font files or Pillow)"
    return report, f"{len(widgets)} widgets ({len(by_id)} with IDs), {width_note}"


def main() -> int:
    """Run all UI checks and print each problem. Return 1 when any check fails."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent, help="repository root")
    parser.add_argument(
        "--font-dir", type=Path, action="append", default=[],
        help="folder with ESPHome's cached Google Fonts, for the text width check (default: firmware/.esphome/font)",
    )
    args = parser.parse_args()
    report, summary = check_all(args.root, args.font_dir)
    for err in report.errors:
        print(f"[!] {err}")
    if report.errors:
        print(f"UI check failed: {len(report.errors)} problem(s).")
        return 1
    print(f"UI check passed: {summary}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
