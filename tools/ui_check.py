#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Static checks for the LVGL UI files: widget bounds, unique IDs, fonts, glyph coverage, and wording."""

# Fonts with ignore_missing_glyphs draw nothing for a missing character, so a label can go blank
# without a build error. The glyph checks find those cases before a flash.

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

# CI and this repo do not install the PyYAML type stubs
import yaml  # type: ignore[import-untyped, unused-ignore]

SCREEN_W: int = 800
SCREEN_H: int = 480
# A child may overlap its parent's edge by this many pixels before it counts as cut off
BOUNDS_SLACK_PX: int = 2
PAGE_FILES: Tuple[str, ...] = ("UI/canvas.yaml", "UI/hud.yaml")
WIDGET_TYPES: frozenset[str] = frozenset({
    "arc", "bar", "button", "buttonmatrix", "checkbox", "dropdown", "image", "label", "led",
    "line", "obj", "roller", "slider", "spinner", "switch", "tabview", "textarea",
})
# ESPHome's glyph list for a font that names no glyphs and no glyphsets
DEFAULT_GLYPHS: str = ' !"%()+=,-.:/?0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz°'
LABEL_CALLS: Tuple[str, ...] = (
    "lv_label_set_text", "lv_label_set_text_fmt", "argus::set_label", "argus::set_text_cached",
    "argus::set_text_if_changed", "argus::set_label_cached",
)
_RE_LABEL_CALL = re.compile(r"(?:" + "|".join(re.escape(c) for c in LABEL_CALLS) + r")\(id\((\w+)\)(.*)")
_RE_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
_RE_FORMAT = re.compile(r"%[-+ 0#]*\d*(?:\.\d+)?(?:l|ll|h|z)?[a-zA-Z]")
_RE_SUBST = re.compile(r"\$\{[^}]+\}")
_RE_HIDDEN_FLAG = re.compile(r"lv_obj_(?:add|clear|remove)_flag\([^;]*LV_OBJ_FLAG_HIDDEN")
_RE_STANDBY = re.compile(r"standby", re.IGNORECASE)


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


@dataclass
class Report:
    """Collected problems, each with the file it came from."""

    errors: List[str] = field(default_factory=list)

    def add(self, path: str, message: str) -> None:
        """Record one problem."""
        self.errors.append(f"{path}: {message}")


@dataclass
class Widget:
    """One LVGL widget with its geometry, text, and effective font."""

    kind: str
    wid: str
    conf: Dict[str, Any]
    font: Optional[str]
    parent_size: Tuple[Optional[int], Optional[int]]
    path: str


def _int_or_none(value: Any) -> Optional[int]:
    """Return a plain pixel value, or None for percentages, sizes like SIZE_CONTENT, and lambdas."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _style_fonts(firmware_yaml: Path) -> Dict[str, str]:
    """Map each LVGL style definition that sets a font to that font."""
    data = load_yaml(firmware_yaml)
    styles = (data.get("lvgl") or {}).get("style_definitions") or []
    return {s["id"]: s["text_font"] for s in styles if isinstance(s, dict) and "text_font" in s}


def _widget_font(conf: Dict[str, Any], inherited: Optional[str], style_fonts: Dict[str, str]) -> Optional[str]:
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
    node: Any, path: str, font: Optional[str], parent_size: Tuple[Optional[int], Optional[int]],
    style_fonts: Dict[str, str],
) -> Iterator[Widget]:
    """Walk a page tree and yield every widget with its parent's size and its effective font."""
    if isinstance(node, list):
        for item in node:
            yield from iter_widgets(item, path, font, parent_size, style_fonts)
        return
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        if key in WIDGET_TYPES and isinstance(value, dict):
            wfont = _widget_font(value, font, style_fonts)
            yield Widget(key, str(value.get("id", "-")), value, wfont, parent_size, path)
            size = (_int_or_none(value.get("width")), _int_or_none(value.get("height")))
            yield from iter_widgets(value.get("widgets"), path, wfont, size, style_fonts)
            for tab in value.get("tabs") or []:
                if isinstance(tab, dict):
                    yield from iter_widgets(tab.get("widgets"), path, wfont, size, style_fonts)
        elif key == "widgets":
            yield from iter_widgets(value, path, _widget_font(node, font, style_fonts), parent_size, style_fonts)


def font_glyphs(fonts_yaml: Path) -> Dict[str, Optional[Set[str]]]:
    """Map each font ID to its exact glyph set, or None when glyphsets or an include make it broad."""
    result: Dict[str, Optional[Set[str]]] = {}
    for font in load_yaml(fonts_yaml) or []:
        if not isinstance(font, dict) or "id" not in font:
            continue
        glyph_sources: List[Any] = [font.get("glyphs")]
        glyph_sources += [extra.get("glyphs") for extra in font.get("extras") or [] if isinstance(extra, dict)]
        if font.get("glyphsets") or any(isinstance(g, Tagged) for g in glyph_sources):
            result[font["id"]] = None
            continue
        chars: Set[str] = set()
        for source in glyph_sources:
            for item in [source] if isinstance(source, str) else (source or []):
                chars.update(str(item))
        result[font["id"]] = chars if font.get("glyphs") is not None else chars | set(DEFAULT_GLYPHS)
    return result


def _missing(text: str, glyphs: Set[str]) -> str:
    """Return the characters of text that the glyph set lacks, in order and without repeats."""
    out = ""
    for ch in text:
        if ch not in glyphs and ch not in out and ch not in "\n\t":
            out += ch
    return out


def check_pages(root: Path, report: Report) -> Dict[str, Widget]:
    """Check bounds, IDs, fonts, static text glyphs, and wording on every page. Return widgets by ID."""
    glyphs = font_glyphs(root / "UI/fonts.yaml")
    style_fonts = _style_fonts(root / "firmware/argus-7.yaml")
    by_id: Dict[str, Widget] = {}
    for rel in PAGE_FILES:
        page = load_yaml(root / rel)
        for w in iter_widgets(page.get("widgets"), rel, None, (SCREEN_W, SCREEN_H), style_fonts):
            label = f"{w.kind} {w.wid}"
            if w.wid != "-":
                if w.wid in by_id:
                    report.add(rel, f"duplicate widget id {w.wid} (also in {by_id[w.wid].path})")
                by_id[w.wid] = w
            if w.font is not None and not w.font.startswith("montserrat_") and w.font not in glyphs:
                report.add(rel, f"{label} uses undefined font {w.font}")
            x, y = _int_or_none(w.conf.get("x")), _int_or_none(w.conf.get("y"))
            width, height = _int_or_none(w.conf.get("width")), _int_or_none(w.conf.get("height"))
            pw, ph = w.parent_size
            aligned = w.conf.get("align") not in (None, "TOP_LEFT")
            if not aligned and None not in (x, width, pw) and x + width > pw + BOUNDS_SLACK_PX:  # type: ignore[operator]
                report.add(rel, f"{label} ends at x={x + width} past its parent width {pw}")  # type: ignore[operator]
            if not aligned and None not in (y, height, ph) and y + height > ph + BOUNDS_SLACK_PX:  # type: ignore[operator]
                report.add(rel, f"{label} ends at y={y + height} past its parent height {ph}")  # type: ignore[operator]
            text = w.conf.get("text")
            if isinstance(text, str):
                if _RE_STANDBY.search(text):
                    report.add(rel, f"{label} says {text!r}: use Off or OFF, never Standby")
                fset = glyphs.get(w.font or "")
                miss = _missing(_RE_SUBST.sub("", text), fset) if fset is not None else ""
                if miss:
                    report.add(rel, f"{label} text {text!r} has characters missing from {w.font}: {miss!r}")
    return by_id


def _code_files(root: Path) -> List[Path]:
    """Return the YAML files whose lambdas write to UI labels."""
    files = [root / "UI/bridge.yaml", root / "UI/canvas.yaml", root / "UI/hud.yaml", root / "firmware/argus-7.yaml"]
    return files + sorted((root / "firmware/packages").glob("*.yaml"))


def check_code(root: Path, widgets: Dict[str, Widget], report: Report) -> None:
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
                text = text.encode("utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8")
                if _RE_STANDBY.search(text):
                    report.add(f"{rel}:{lineno}", f"{target.wid} gets {literal!r}: use Off or OFF, never Standby")
                fset = glyphs.get(target.font or "")
                miss = _missing(text, fset) if fset is not None else ""
                if miss:
                    report.add(f"{rel}:{lineno}", f"{target.wid} ({target.font}) gets {literal!r}, missing {miss!r}")


def main() -> int:
    """Run all UI checks and print each problem. Return 1 when any check fails."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent, help="repository root")
    args = parser.parse_args()
    report = Report()
    widgets = check_pages(args.root, report)
    check_code(args.root, widgets, report)
    for err in report.errors:
        print(f"[!] {err}")
    if report.errors:
        print(f"UI check failed: {len(report.errors)} problem(s).")
        return 1
    print(f"UI check passed: {len(widgets)} widgets with IDs, bounds, fonts, glyphs, and wording.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
