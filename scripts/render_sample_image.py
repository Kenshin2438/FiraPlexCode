#!/usr/bin/env python3
"""Shape a code sample with HarfBuzz and render it with Pillow."""

from __future__ import annotations

import argparse
import io
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from PIL import Image, ImageDraw, ImageFont

from firaplex import ROOT, STAGE1_DIR, STAGE2_DIR, make_logger
from firaplex.model import BuildConfig, FontFace

log = make_logger("image")

SCALE = 2  # Render at double resolution for high-density displays.
FONT_SIZE = 20 * SCALE
# Use private code points in plane 16 to avoid Nerd Font icons in planes 0 and 15.
PUA_BASE = 0x100000

BG = "#0d1117"
BORDER = "#30363d"
TITLEBAR = "#161b22"
COLORS = {
    "text": "#e6edf3",
    "comment": "#8b949e",
    "keyword": "#ff7b72",
    "string": "#a5d6ff",
    "number": "#79c0ff",
    "dim": "#6e7681",
}

ICON_ROW = [0xE61E, 0xE70C, 0xE718, 0xF02D, 0xF179, 0xF17A, 0xF268, 0xF308, 0xF41B, 0xF469]

# Each (text, style, color) segment is shaped separately. Keep operators like !== intact.
LINES: list[list[tuple[str, str, str]]] = [
    [("// FiraCode ligatures + IBM Plex Mono italics + Nerd Font icons", "Italic", "comment")],
    [
        ("import", "Bold", "keyword"),
        (" { fetchUser } ", "Regular", "text"),
        ("from", "Bold", "keyword"),
        (' "./api"', "Regular", "string"),
        (";", "Regular", "text"),
    ],
    [],
    [
        ("const", "Bold", "keyword"),
        (" user = ", "Regular", "text"),
        ("await", "Bold", "keyword"),
        (" fetchUser(id", "Regular", "text"),
        (" ?? ", "Regular", "keyword"),
        ("null", "Regular", "number"),
        (");", "Regular", "text"),
    ],
    [
        ("return", "Bold", "keyword"),
        (" a ", "Regular", "text"),
        ("!==", "Regular", "keyword"),
        (" b ", "Regular", "text"),
        ("&&", "Regular", "keyword"),
        (" xs ", "Regular", "text"),
        ("<=", "Regular", "keyword"),
        (" 9", "Regular", "number"),
        (";", "Regular", "text"),
    ],
    [],
    [("-> => == === != !== >= <= && || ?? |> ++ <!--", "Regular", "text")],
    [],
    [("Regular      ", "Regular", "dim"), ("The quick brown fox 0123 <=>", "Regular", "text")],
    [("Bold         ", "Regular", "dim"), ("The quick brown fox 0123 <=>", "Bold", "text")],
    [("Italic       ", "Regular", "dim"), ("The quick brown fox 0123 <=>", "Italic", "text")],
    [("Bold Italic  ", "Regular", "dim"), ("The quick brown fox 0123 <=>", "BoldItalic", "text")],
    [],
    [(" ".join(chr(c) for c in ICON_ROW), "Regular", "string")],
]


def find_fonts() -> dict[str, Path]:
    """Prefer Stage 2, but never mix patched and unpatched faces in the same image."""
    variants = BuildConfig.load().select("standard")
    if not variants:
        raise ValueError("The sample image requires the standard variant in config.json.")
    faces = variants[0].faces
    for root, path_for in ((STAGE2_DIR, FontFace.stage2_path), (STAGE1_DIR, FontFace.stage1_path)):
        fonts = {face.style.ps_subfamily: path_for(face, root) for face in faces}
        if all(path.is_file() for path in fonts.values()):
            return fonts
    raise FileNotFoundError("No complete set of Standard fonts found. Run build_firaplex.py first.")


def remap_glyphs_to_pua(font_path: Path) -> bytes:
    """Map glyph IDs to temporary code points so Pillow can draw unencoded ligatures."""
    with TTFont(font_path, recalcTimestamp=False) as font, io.BytesIO() as buf:
        cmap = font["cmap"]
        subtable = cmap.getcmap(3, 10)
        if subtable is None:
            # Plane 16 needs a full Unicode cmap. Seed it with the existing text mappings.
            subtable = CmapSubtable.newSubtable(12)
            subtable.platformID, subtable.platEncID, subtable.language = 3, 10, 0
            subtable.cmap = dict(font.getBestCmap())
            cmap.tables.append(subtable)
        subtable.cmap.update(
            {PUA_BASE + gid: name for gid, name in enumerate(font.getGlyphOrder())}
        )
        font.save(buf)
        return buf.getvalue()


class StyleRenderer:
    """Use the same in-memory font for shaping and drawing so glyph IDs agree."""

    def __init__(self, font_path: Path):
        data = remap_glyphs_to_pua(font_path)
        self.hb_face = hb.Face(data)
        self.hb_font = hb.Font(self.hb_face)
        self.pil_font = ImageFont.truetype(io.BytesIO(data), FONT_SIZE)
        self.upm = self.hb_face.upem

    def units_to_px(self, units: float) -> float:
        return units * FONT_SIZE / self.upm

    def draw_segment(
        self, draw: ImageDraw.ImageDraw, x: float, top: float, text: str, fill: str
    ) -> float:
        """Draw one segment and return the starting x coordinate of the next, in pixels."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb_font, buf, {"calt": True})
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True):
            ch = chr(PUA_BASE + info.codepoint)
            draw.text(
                (x + self.units_to_px(pos.x_offset), top - self.units_to_px(pos.y_offset)),
                ch,
                font=self.pil_font,
                fill=fill,
                anchor="la",
            )
            x += self.units_to_px(pos.x_advance)
        return x


def render(fonts: dict[str, Path], out_path: Path) -> None:
    renderers = {style: StyleRenderer(p) for style, p in fonts.items()}
    with TTFont(fonts["Regular"]) as font:
        advance, _ = font["hmtx"][font.getBestCmap()[ord("a")]]
        hhea = font["hhea"]
        line_height = hhea.ascent - hhea.descent + hhea.lineGap
    cell_px = renderers["Regular"].units_to_px(advance)
    line_px = renderers["Regular"].units_to_px(line_height)

    pad_x = 24 * SCALE
    pad_y = 16 * SCALE
    titlebar_h = 26 * SCALE
    max_chars = max(sum(len(text) for text, _, _ in line) for line in LINES if line)
    width = int(pad_x * 2 + (max_chars + 1) * cell_px)
    height = int(pad_y * 2 + titlebar_h + len(LINES) * line_px)

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (0, 0, width - 1, height - 1), radius=10 * SCALE, fill=BG, outline=BORDER
    )
    draw.rectangle((1, 1, width - 2, titlebar_h), fill=TITLEBAR)
    for i, dot in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        r = 5 * SCALE
        cx = pad_x + i * 2.6 * r
        cy = titlebar_h / 2
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=dot)
    draw.line((0, titlebar_h, width, titlebar_h), fill=BORDER)

    y = titlebar_h + pad_y
    for line in LINES:
        x = pad_x
        for text, style, color in line:
            x = renderers[style].draw_segment(draw, x, y, text, COLORS[color])
        y += line_px

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    log(f"-> {out_path} ({width}x{height})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "docs" / "images" / "firaplexcode-sample.png",
        help="Output PNG path.",
    )
    args = parser.parse_args()

    fonts = find_fonts()
    log(f"using fonts from {fonts['Regular'].parent}")
    render(fonts, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
