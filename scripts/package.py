#!/usr/bin/env python3
"""Package the complete Stage 2 TTF sets as desktop and WOFF2 web releases.

Each variant gets its own flat ZIP of TTFs and another of WOFF2s with CSS.
When packaging all variants, also create combined desktop and web archives.
The web fonts and their CSS are also available loose under <out>/web/.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont
from fontTools.ttLib.woff2 import WOFF2FlavorData

from _common import (
    DIST_DIR,
    ROOT,
    STAGE2_DIR,
    STYLES,
    load_config,
    make_logger,
    resolve_variants,
    stage2_font,
    variant_compact_suffix,
    variant_family,
    variant_ids,
)

log = make_logger("pack")

ICON_NOTICES = (
    "Apache-2.0.txt",
    "Attribution.md",
    "Codicons.txt",
    "Devicon.txt",
    "FontAwesome.txt",
    "FontAwesomeExtension.txt",
    "FontLogos.txt",
    "IECPowerSymbols.txt",
    "MaterialDesignIcons.txt",
    "Octicons.txt",
    "Pomicons.txt",
    "Powerline.txt",
    "PowerlineExtra.txt",
    "SetiUI.txt",
    "WeatherIcons.txt",
)


def make_zip(path: Path, files: list[Path], extras: list[Path]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, arcname=file.name)
        for file in extras:
            archive.write(file, arcname=file.relative_to(ROOT).as_posix())


def write_woff2(ttf: Path, woff2: Path) -> None:
    """Apply only Brotli compression, then check every original font table."""
    with TTFont(ttf, recalcBBoxes=False, recalcTimestamp=False) as source:
        if source.flavor is not None or "glyf" not in source or "loca" not in source:
            raise ValueError("expected an uncompressed TrueType font")
        source.flavor = "woff2"
        # Avoid glyf/loca normalization and preserve the original table bytes.
        source.flavorData = WOFF2FlavorData(transformedTables=set())
        source.save(woff2)

        with TTFont(woff2) as restored:
            if restored.flavor != "woff2" or source.keys() != restored.keys():
                raise ValueError("WOFF2 round-trip did not preserve the font tables")
            for tag in source.keys()[1:]:  # Skip the virtual GlyphOrder table.
                original = source.reader[tag]
                decoded = restored.reader[tag]
                if tag == "head":
                    # The wrapper can change checkSumAdjustment and flag bit 11.
                    original = normalized_head(original)
                    decoded = normalized_head(decoded)
                if original != decoded:
                    raise ValueError(f"WOFF2 round-trip changed the {tag!r} table")


def normalized_head(data: bytes) -> bytes:
    # Ignore checkSumAdjustment at bytes 8–11 and bit 11 of flags at 16–17.
    return data[:8] + data[12:16] + bytes([data[16] & ~0x08]) + data[17:]


def font_face(family: str, style_key: str, filename: str) -> str:
    style = STYLES[style_key]
    return (
        "@font-face {\n"
        f'  font-family: "{family}";\n'
        f'  src: url("{filename}") format("woff2");\n'
        f"  font-style: {'italic' if style.is_italic else 'normal'};\n"
        f"  font-weight: {700 if style.is_bold else 400};\n"
        "  font-display: swap;\n"
        "}\n"
    )


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=[*variant_ids(cfg), "all"], default="all")
    parser.add_argument("--stage2", type=Path, default=STAGE2_DIR, help="Stage 2 input directory.")
    parser.add_argument("--out", type=Path, default=DIST_DIR, help="Release output directory.")
    parser.add_argument("--version", help="Archive filename version (default: from config.json).")
    args = parser.parse_args()

    family = cfg["family_name"]
    version = args.version or cfg["version"]
    if "/" in version or "\\" in version:
        parser.error("--version must not contain path separators")

    selected = resolve_variants(cfg, args.variant)
    if not selected:
        log("no configured variants to package")
        return 1
    fonts = [
        (variant, {style: stage2_font(args.stage2, cfg, variant, style) for style in STYLES})
        for variant in selected
    ]
    notices = ROOT / "licenses" / "nerd-fonts"
    license_files = [ROOT / "LICENSES.md", *(notices / name for name in ICON_NOTICES)]
    extras = [ROOT / "README.md", *license_files]
    required = [path for _, faces in fonts for path in faces.values()] + extras
    missing = [path for path in required if not path.is_file() or path.stat().st_size == 0]
    if missing:
        for path in missing:
            log(f"missing or empty input: {path}")
        return 1

    archive_names = []
    loose_files = []
    all_ttfs = []
    all_woff2 = []
    all_css = []

    args.out.mkdir(parents=True, exist_ok=True)
    # Do not publish any files until all conversions and archives have succeeded.
    with TemporaryDirectory(prefix=".package-", dir=args.out) as temp:
        staged = Path(temp)

        def archive(name: str, files: list[Path]) -> None:
            make_zip(staged / name, files, extras)
            archive_names.append(name)

        for variant, faces in fonts:
            suffix = variant_compact_suffix(variant["suffix"])
            web = staged / "web" / suffix
            web.mkdir(parents=True)
            ttfs = list(faces.values())
            web_fonts, css = [], []
            for style, ttf in faces.items():
                woff2 = web / ttf.with_suffix(".woff2").name
                try:
                    write_woff2(ttf, woff2)
                except Exception as exc:
                    log(f"could not convert {ttf}: {exc}")
                    return 1
                web_fonts.append(woff2)
                css.append(font_face(variant_family(cfg, variant), style, woff2.name))
            stylesheet = web / "fonts.css"
            stylesheet.write_text("\n".join(css), encoding="utf-8")
            archive(f"{family}-{suffix}-{version}.zip", ttfs)
            archive(f"{family}-{suffix}-web-{version}.zip", [*web_fonts, stylesheet])
            loose_files.extend([*web_fonts, stylesheet])
            for notice in license_files:
                dest = web / notice.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                copyfile(notice, dest)
                loose_files.append(dest)
            all_ttfs.extend(ttfs)
            all_woff2.extend(web_fonts)
            all_css.extend(css)

        if args.variant == "all":
            stylesheet = staged / "fonts.css"
            stylesheet.write_text("\n".join(all_css), encoding="utf-8")
            archive(f"{family}-all-{version}.zip", all_ttfs)
            archive(f"{family}-all-web-{version}.zip", [*all_woff2, stylesheet])

        for file in loose_files:
            dest = args.out / file.relative_to(staged)
            dest.parent.mkdir(parents=True, exist_ok=True)
            file.replace(dest)
        for name in archive_names:
            path = args.out / name
            (staged / name).replace(path)
            log(f"wrote {path} ({path.stat().st_size:,} bytes)")

    log("Packaging complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
