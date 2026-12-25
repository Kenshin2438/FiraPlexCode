#!/usr/bin/env python3
"""Verify every expected Stage 2 face for the selected Nerd Font variant(s).

Checks canonical names, style metadata, UPM, icon coverage and FiraCode's
contextual ligatures. With the dev dependency uharfbuzz installed, also checks
that representative operators actually shape with default OpenType features.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

from fontTools.ttLib import TTFont

from firaplex import STAGE2_DIR, make_logger, variant_parser
from firaplex.model import TARGET_UPM, BuildConfig, FontFace

try:
    import uharfbuzz as hb
except ImportError:
    hb = None

log = make_logger("verify")

# Sample Custom C (BMP) and vector-square (plane 15) to catch BMP-only character maps.
REQUIRED_ICONS = (0xE61E, 0xF0001)
LIGATURE_MARKERS = {"--": "hyphen_hyphen.liga", "==": "equal_equal.liga"}


def operator_glyph_ids(font: hb.Font, text: str, features: dict[str, bool]) -> set[int]:
    # Surround the operator with letters to give the run a Latin script context.
    buffer = hb.Buffer()
    buffer.add_str(f"a {text} b")
    buffer.guess_segment_properties()
    hb.shape(font, buffer, features)
    return {info.codepoint for info in buffer.glyph_infos}


@dataclass
class FaceChecks:
    """Collect independent diagnostics for one expected face."""

    face: FontFace
    errors: list[str] = field(default_factory=list)

    def expect(self, label: str, actual: object, expected: object) -> None:
        if actual != expected:
            self.errors.append(f"{label}={actual!r}, expected {expected!r}")

    def check_container(self, font: TTFont) -> None:
        self.expect("container flavor", font.flavor, None)
        if "glyf" not in font or "loca" not in font:
            self.errors.append("missing TrueType outline tables")

    def check_names(self, font: TTFont) -> None:
        family = self.face.variant.family
        style = self.face.style
        legacy_family, legacy_style = style.legacy_names(family)
        names = {
            1: legacy_family,
            2: legacy_style,
            4: f"{family} {style.subfamily}",
            6: style.postscript_name(family),
            16: family,
            17: style.subfamily,
        }
        for name_id, expected in names.items():
            record = font["name"].getName(name_id, 3, 1, 0x409)
            actual = record.toUnicode() if record else None
            self.expect(f"Windows name[{name_id}]", actual, expected)

    def check_style(self, font: TTFont) -> None:
        style = self.face.style
        os2, head, post = font["OS/2"], font["head"], font["post"]
        self.expect("OS/2.usWeightClass", os2.usWeightClass, style.weight)
        self.expect("head.unitsPerEm", head.unitsPerEm, TARGET_UPM)
        self.expect("post.italicAngle", post.italicAngle, style.italic_angle)
        self.expect("post.isFixedPitch", bool(post.isFixedPitch), self.face.fixed_pitch)
        for bit, label, expected in (
            (0, "italic", style.is_italic),
            (5, "bold", style.is_bold),
            (6, "regular", style.is_regular),
            (9, "oblique", False),
        ):
            self.expect(f"OS/2.fsSelection {label}", bool(os2.fsSelection & (1 << bit)), expected)
        self.expect("head.macStyle bold", bool(head.macStyle & 1), style.is_bold)
        self.expect("head.macStyle italic", bool(head.macStyle & 2), style.is_italic)

    def check_icons(self, font: TTFont) -> None:
        cmap = font.getBestCmap() or {}
        for codepoint in REQUIRED_ICONS:
            if cmap.get(codepoint, ".notdef") == ".notdef":
                self.errors.append(f"missing Nerd Fonts icon U+{codepoint:04X}")

    def check_ligatures(self, font: TTFont, path: Path) -> None:
        if "GSUB" not in font:
            self.errors.append("missing GSUB table - ligatures cannot work")
            return
        gsub = font["GSUB"].table
        features = gsub.FeatureList.FeatureRecord if gsub.FeatureList else []
        lookups = [
            index
            for record in features
            if record.FeatureTag == "calt"
            for index in record.Feature.LookupListIndex
        ]
        lookup_count = len(gsub.LookupList.Lookup) if gsub.LookupList else 0
        valid_lookups = bool(lookups) and all(0 <= index < lookup_count for index in lookups)
        if not valid_lookups:
            self.errors.append("GSUB 'calt' feature missing valid lookups")
        missing = set(LIGATURE_MARKERS.values()) - set(font.getGlyphOrder())
        if missing:
            self.errors.append(f"missing ligature glyphs: {', '.join(sorted(missing))}")
        if hb is None or not valid_lookups or missing:
            return

        # The marker must appear by default and disappear when calt is disabled.
        hb_font = hb.Font(hb.Face(path.read_bytes()))
        for text, marker in LIGATURE_MARKERS.items():
            gid = font.getGlyphID(marker)
            default = operator_glyph_ids(hb_font, text, {})
            without_calt = operator_glyph_ids(hb_font, text, {"calt": False})
            if gid not in default or gid in without_calt:
                self.errors.append(
                    f"HarfBuzz did not shape {text!r} to {marker!r} only with default calt"
                )


def verify_one(path: Path, face: FontFace) -> list[str]:
    """Report an unreadable face without interrupting checks on the remaining faces."""
    checks = FaceChecks(face)
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return ["missing or empty expected TTF"]
        with TTFont(path) as font:
            checks.check_container(font)
            checks.check_names(font)
            checks.check_style(font)
            checks.check_icons(font)
            checks.check_ligatures(font, path)
    except Exception as exc:
        checks.errors.append(f"could not verify font: {exc}")
    return checks.errors


def main() -> int:
    config = BuildConfig.load()
    parser = variant_parser(config, __doc__)
    parser.add_argument("--dir", type=Path, default=STAGE2_DIR, help="Stage 2 TTF directory.")
    args = parser.parse_args()

    variants = config.select(args.variant)
    if not variants:
        log("no configured variants to verify")
        return 1
    if hb is None:
        log("uharfbuzz not installed; skipping the shaping check (install dev dependencies)")

    faces = [face for variant in variants for face in variant.faces]
    failed = 0
    for face in faces:
        path = face.stage2_path(args.dir)
        errors = verify_one(path, face)
        if errors:
            failed += 1
            log(f"FAIL  {path}")
            for error in errors:
                log(f"        - {error}")
        else:
            log(f"ok    {path}")

    count = len(faces)
    if failed:
        log(f"{failed} of {count} expected TTFs failed verification")
        return 1
    log(f"all {count} TTFs passed verification")
    return 0


if __name__ == "__main__":
    sys.exit(main())
