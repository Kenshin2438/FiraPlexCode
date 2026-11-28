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
from dataclasses import dataclass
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
ICON_NOTICE_DIR = Path("licenses/nerd-fonts")
LICENSE_PATHS = [Path("LICENSES.md"), *(ICON_NOTICE_DIR / name for name in ICON_NOTICES)]
ARCHIVE_EXTRAS = [ROOT / "README.md", *(ROOT / path for path in LICENSE_PATHS)]


@dataclass(frozen=True)
class VariantRelease:
    ttfs: list[Path]
    web_fonts: list[Path]
    stylesheet: Path
    css_rules: list[str]
    archives: list[Path]


def make_zip(path: Path, files: list[Path]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, arcname=file.name)
        for file in ARCHIVE_EXTRAS:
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


def variant_ttfs(stage2: Path, cfg: dict, variant: dict) -> dict[str, Path]:
    return {style: stage2_font(stage2, cfg, variant, style) for style in STYLES}


def inputs_ready(required: list[Path]) -> bool:
    missing = [path for path in required if not path.is_file() or path.stat().st_size == 0]
    for path in missing:
        log(f"missing or empty input: {path}")
    return not missing


def stage_archive_pair(
    staged: Path, stem: str, version: str, ttfs: list[Path], web_files: list[Path]
) -> list[Path]:
    desktop = staged / f"{stem}-{version}.zip"
    web = staged / f"{stem}-web-{version}.zip"
    make_zip(desktop, ttfs)
    make_zip(web, web_files)
    return [desktop, web]


def stage_variant(
    staged: Path, cfg: dict, variant: dict, *, ttfs_by_style: dict[str, Path], version: str
) -> VariantRelease | None:
    suffix = variant_compact_suffix(variant["suffix"])
    css_family = variant_family(cfg, variant)
    web_dir = staged / "web" / suffix
    web_dir.mkdir(parents=True)

    web_fonts = []
    css_rules = []
    for style, ttf in ttfs_by_style.items():
        woff2 = web_dir / ttf.with_suffix(".woff2").name
        try:
            write_woff2(ttf, woff2)
        except Exception as exc:
            log(f"could not convert {ttf}: {exc}")
            return None
        web_fonts.append(woff2)
        css_rules.append(font_face(css_family, style, woff2.name))

    stylesheet = web_dir / "fonts.css"
    stylesheet.write_text("\n".join(css_rules), encoding="utf-8")
    ttfs = list(ttfs_by_style.values())
    archive_stem = f"{cfg['family_name']}-{suffix}"
    archives = stage_archive_pair(staged, archive_stem, version, ttfs, [*web_fonts, stylesheet])

    for notice in LICENSE_PATHS:
        dest = web_dir / notice
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / notice, dest)

    return VariantRelease(
        ttfs=ttfs,
        web_fonts=web_fonts,
        stylesheet=stylesheet,
        css_rules=css_rules,
        archives=archives,
    )


def stage_combined(
    staged: Path, releases: list[VariantRelease], family: str, version: str
) -> list[Path]:
    stylesheet = staged / "fonts.css"
    stylesheet.write_text(
        "\n".join(rule for release in releases for rule in release.css_rules), encoding="utf-8"
    )
    ttfs = [ttf for release in releases for ttf in release.ttfs]
    web_fonts = [font for release in releases for font in release.web_fonts]
    return stage_archive_pair(staged, f"{family}-all", version, ttfs, [*web_fonts, stylesheet])


def publish_web_files(staged: Path, out: Path, releases: list[VariantRelease]) -> None:
    for release in releases:
        web_dir = release.stylesheet.parent
        notices = [web_dir / notice for notice in LICENSE_PATHS]
        loose_files = [*release.web_fonts, release.stylesheet, *notices]
        for file in loose_files:
            dest = out / file.relative_to(staged)
            dest.parent.mkdir(parents=True, exist_ok=True)
            file.replace(dest)


def publish_archives(out: Path, archives: list[Path]) -> None:
    for archive in archives:
        path = out / archive.name
        archive.replace(path)
        log(f"wrote {path} ({path.stat().st_size:,} bytes)")


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=[*variant_ids(cfg), "all"], default="all")
    parser.add_argument("--stage2", type=Path, default=STAGE2_DIR, help="Stage 2 input directory.")
    parser.add_argument("--out", type=Path, default=DIST_DIR, help="Release output directory.")
    parser.add_argument("--version", help="Archive filename version (default: from config.json).")
    args = parser.parse_args()

    version = args.version or cfg["version"]
    if "/" in version or "\\" in version:
        parser.error("--version must not contain path separators")

    variants = resolve_variants(cfg, args.variant)
    if not variants:
        log("no configured variants to package")
        return 1
    variant_faces = [variant_ttfs(args.stage2, cfg, variant) for variant in variants]
    ttf_inputs = [ttf for ttfs_by_style in variant_faces for ttf in ttfs_by_style.values()]
    if not inputs_ready([*ttf_inputs, *ARCHIVE_EXTRAS]):
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    # Do not publish any files until all conversions and archives have succeeded.
    with TemporaryDirectory(prefix=".package-", dir=args.out) as temp:
        staged = Path(temp)
        releases = []
        for variant, ttfs_by_style in zip(variants, variant_faces, strict=True):
            release = stage_variant(
                staged, cfg, variant, ttfs_by_style=ttfs_by_style, version=version
            )
            if release is None:
                return 1
            releases.append(release)

        archives = [archive for release in releases for archive in release.archives]
        if args.variant == "all":
            archives.extend(stage_combined(staged, releases, cfg["family_name"], version))

        publish_web_files(staged, args.out, releases)
        publish_archives(args.out, archives)

    log("Packaging complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
