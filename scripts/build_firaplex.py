#!/usr/bin/env python3
"""Build FiraPlexCode uprights and graft FiraCode ligatures onto Plex Mono italics."""

from __future__ import annotations

from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem

from firaplex import SOURCES_DIR, STAGE1_DIR, make_logger, variant_parser
from firaplex.ligatures import graft_ligatures
from firaplex.metadata import save_font, set_face_metadata
from firaplex.model import TARGET_UPM, BuildConfig, FontVariant

log = make_logger("build")

TARGET_ADVANCE = 1200


def normalize_italic_widths(font: TTFont) -> None:
    """Pad narrow glyphs to one cell, leaving zero-width marks and wide glyphs alone."""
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
    # Match FiraCode's vertical metrics so switching to italics doesn't shift the line.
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

    # Adjust only Plex advances. The donor glyphs already have their intended widths.
    normalize_italic_widths(font)
    glyphs, lookups = graft_ligatures(font, donor)
    log(f"  grafted {lookups} calt lookups and {glyphs} glyphs from {donor.name}")
    align_italic_metrics(font)


def build_variant(
    variant: FontVariant, sources_dir: Path, out_dir: Path, config: BuildConfig
) -> None:
    log(f"=== variant: {variant.id} ===")
    for face in variant.faces:
        source = face.source_path(sources_dir)
        output = face.stage1_path(out_dir)
        log(f"{source.name} -> {output}")
        with TTFont(source) as font:
            if face.style.is_italic:
                prepare_italic(font, face.firacode_path(sources_dir))
            elif (upm := font["head"].unitsPerEm) != TARGET_UPM:
                raise ValueError(f"{source}: expected {TARGET_UPM} units per em, got {upm}")
            set_face_metadata(font, config, face, config.family_name)
            save_font(font, output)


def main() -> int:
    config = BuildConfig.load()
    parser = variant_parser(config, __doc__)
    parser.add_argument("--sources", type=Path, default=SOURCES_DIR, help="Fetched source fonts")
    parser.add_argument("--out", type=Path, default=STAGE1_DIR, help="Stage 1 output directory")
    args = parser.parse_args()

    for variant in config.select(args.variant):
        build_variant(variant, args.sources, args.out, config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
