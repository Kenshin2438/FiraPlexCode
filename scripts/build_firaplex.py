#!/usr/bin/env python3
"""Build FiraPlexCode uprights and graft FiraCode ligatures onto Plex Mono italics."""

from __future__ import annotations

import argparse
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem

from _common import (
    SOURCES_DIR,
    STAGE1_DIR,
    STYLES,
    StyleSpec,
    firacode_filename,
    is_fixed_pitch,
    load_config,
    make_logger,
    resolve_variants,
    save_font,
    set_name_records,
    stage1_font,
    variant_ids,
)
from _ligatures import graft_ligatures

log = make_logger("build")

TARGET_UPM = 1950
TARGET_ADVANCE = 1200


def set_face_metadata(
    font: TTFont, cfg: dict, variant: dict, family: str, style: StyleSpec
) -> None:
    """Set the canonical RIBBI names and style fields at either build stage."""
    version = cfg["version"]
    vendor = cfg["vendor_id"]
    ps_name = f"{family.replace(' ', '')}-{style.ps_subfamily}"
    full_name = f"{family} {style.subfamily}"
    set_name_records(
        font,
        {
            0: cfg["copyright"],
            1: family,
            2: style.subfamily,
            3: f"{version};{vendor};{ps_name}",
            4: full_name,
            5: f"Version {version}",
            6: ps_name,
            # Leave the upstream trademark notices (name ID 7) intact.
            8: cfg["manufacturer"],
            9: cfg["designer"],
            11: cfg["project_url"],
            13: (
                "FiraCode and IBM Plex Mono are licensed under the SIL Open Font License 1.1. "
                "Icons come from Nerd Fonts and retain their respective upstream licenses. "
                "See LICENSES.md for notices."
            ),
            14: cfg["license_url"],
            16: family,
            17: style.subfamily,
            18: "",  # FontForge can leave a competing Macintosh full name.
        },
    )

    os2 = font["OS/2"]
    os2.version = max(os2.version, 4)  # USE_TYPO_METRICS and WWS require version 4.
    selection = (1 << 7) | (1 << 8)
    if style.is_italic:
        selection |= 1 << 0
    if style.is_bold:
        selection |= 1 << 5
    if not (style.is_italic or style.is_bold):
        selection |= 1 << 6
    os2.fsSelection = selection
    os2.usWeightClass = 700 if style.is_bold else 400
    os2.usWidthClass = 5
    os2.achVendID = vendor[:4].ljust(4)
    fixed_pitch = is_fixed_pitch(variant, style)
    os2.panose.bFamilyType = 2  # Latin text
    os2.panose.bProportion = 9 if fixed_pitch else 0  # Monospaced or unspecified

    head = font["head"]
    head.fontRevision = float(version)
    head.macStyle = int(style.is_bold) | (int(style.is_italic) << 1)
    post = font["post"]
    post.italicAngle = style.italic_angle
    post.isFixedPitch = int(fixed_pitch)


def normalize_italic_widths(font: TTFont) -> None:
    # Keep zero-width marks and advances wider than one cell.
    metrics = font["hmtx"].metrics
    wide = 0
    for glyph, (advance, lsb) in metrics.items():
        if 0 < advance < TARGET_ADVANCE:
            metrics[glyph] = (TARGET_ADVANCE, lsb + (TARGET_ADVANCE - advance) // 2)
        elif advance > TARGET_ADVANCE:
            wide += 1
    if wide:
        log(f"  {wide} glyphs wider than {TARGET_ADVANCE} units left unchanged")


def align_italic_metrics(font: TTFont) -> None:
    # FiraCode NF's line box and height metrics, shared across variants.
    hhea = font["hhea"]
    os2 = font["OS/2"]
    hhea.ascent = os2.sTypoAscender = os2.usWinAscent = 1800
    hhea.descent = os2.sTypoDescender = -600
    os2.usWinDescent = 600
    hhea.lineGap = os2.sTypoLineGap = 0
    if hasattr(os2, "sCapHeight"):
        os2.sCapHeight = 1377
    if hasattr(os2, "sxHeight"):
        os2.sxHeight = 1053


def prepare_italic(font: TTFont, donor: Path) -> None:
    if font["head"].unitsPerEm != TARGET_UPM:
        scale_upem(font, new_upem=TARGET_UPM)
        # Plex's hinting distorts small glyphs after rescaling.
        for tag in ("fpgm", "prep", "cvt ", "gasp"):
            if tag in font:
                del font[tag]
        glyf = font["glyf"]
        for name in font.getGlyphOrder():
            glyph = glyf[name]
            if hasattr(glyph, "program") and glyph.program.bytecode:
                glyph.removeHinting()

    normalize_italic_widths(font)
    glyphs, lookups = graft_ligatures(font, donor)
    log(f"  grafted {lookups} calt lookups and {glyphs} glyphs from {donor.name}")
    align_italic_metrics(font)


def build_variant(variant: dict, sources_dir: Path, out_dir: Path, cfg: dict) -> None:
    variant_id = variant["id"]
    log(f"=== variant: {variant_id} ===")
    fc_dir = sources_dir / "firacode-nerd" / variant_id

    for style_name, style in STYLES.items():
        weight = "Bold" if style.is_bold else "Regular"
        firacode = fc_dir / firacode_filename(variant, weight)
        source = (
            sources_dir / "plex-mono" / f"IBMPlexMono-{style_name}.ttf"
            if style.is_italic
            else firacode
        )
        output = stage1_font(out_dir, cfg, variant, style_name)
        log(f"{source.name} -> {output}")
        with TTFont(source) as font:
            if style.is_italic:
                prepare_italic(font, firacode)
            elif (upm := font["head"].unitsPerEm) != TARGET_UPM:
                raise ValueError(f"{source}: expected {TARGET_UPM} units per em, got {upm}")
            set_face_metadata(font, cfg, variant, cfg["family_name"], style)
            save_font(font, output)


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=[*variant_ids(cfg), "all"], default="all")
    parser.add_argument("--sources", type=Path, default=SOURCES_DIR, help="Fetched source fonts")
    parser.add_argument("--out", type=Path, default=STAGE1_DIR, help="Stage 1 output directory")
    args = parser.parse_args()

    for variant in resolve_variants(cfg, args.variant):
        build_variant(variant, args.sources, args.out, cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
