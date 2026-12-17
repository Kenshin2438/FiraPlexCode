#!/usr/bin/env python3
"""Package the complete Stage 2 TTF sets as desktop and WOFF2 web releases.

Each variant gets its own flat ZIP of TTFs and another of WOFF2s with CSS.
When packaging all variants, also create combined desktop and web archives.
The web fonts and their CSS are also available loose under <out>/web/.
"""

from __future__ import annotations

import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont
from fontTools.ttLib.woff2 import WOFF2FlavorData

from firaplex import DIST_DIR, ROOT, STAGE2_DIR, make_logger, variant_parser
from firaplex.model import BuildConfig, FontFace, FontVariant

log = make_logger("pack")

# A directory scan would silently omit a missing license from every release.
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
class PackagedFace:
    ttf: Path
    woff2: Path
    css: str


def make_zip(path: Path, files: list[Path]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, arcname=file.name)
        for file in ARCHIVE_EXTRAS:
            archive.write(file, arcname=file.relative_to(ROOT).as_posix())


def write_woff2(ttf: Path, woff2: Path) -> None:
    """Write a full WOFF2 and compare its decoded tables with the original TTF."""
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
                    original = normalized_head(original)
                    decoded = normalized_head(decoded)
                if original != decoded:
                    raise ValueError(f"WOFF2 round-trip changed the {tag!r} table")


def normalized_head(data: bytes) -> bytes:
    # WOFF2 can change checkSumAdjustment (bytes 8–11) and flag bit 11.
    # The flags are big-endian, so bit 11 is the 0x08 mask in byte 16.
    return data[:8] + data[12:16] + bytes([data[16] & ~0x08]) + data[17:]


def css_rule(face: FontFace, filename: str) -> str:
    style = face.style
    return (
        "@font-face {\n"
        f'  font-family: "{face.variant.family}";\n'
        f'  src: url("{filename}") format("woff2");\n'
        f"  font-style: {'italic' if style.is_italic else 'normal'};\n"
        f"  font-weight: {style.weight};\n"
        "  font-display: swap;\n"
        "}\n"
    )


def inputs_ready(required: list[Path]) -> bool:
    missing = [path for path in required if not path.is_file() or path.stat().st_size == 0]
    for path in missing:
        log(f"missing or empty input: {path}")
    return not missing


def write_archives(
    staged: Path, stem: str, version: str, faces: list[PackagedFace], *, web_dir: Path | None = None
) -> None:
    # The combined stylesheet is only needed inside the web ZIP.
    stylesheet = (web_dir or staged) / "fonts.css"
    stylesheet.write_text("\n".join(face.css for face in faces), encoding="utf-8")
    make_zip(staged / f"{stem}-{version}.zip", [face.ttf for face in faces])
    web_files = [face.woff2 for face in faces]
    make_zip(staged / f"{stem}-web-{version}.zip", [*web_files, stylesheet])


def stage_variant(
    staged: Path, stage2: Path, variant: FontVariant, version: str
) -> list[PackagedFace] | None:
    web_dir = staged / "web" / variant.compact_suffix
    web_dir.mkdir(parents=True)

    packaged = []
    for face in variant.faces:
        ttf = face.stage2_path(stage2)
        woff2 = web_dir / ttf.with_suffix(".woff2").name
        try:
            write_woff2(ttf, woff2)
        except Exception as exc:
            log(f"could not convert {ttf}: {exc}")
            return None
        packaged.append(PackagedFace(ttf, woff2, css_rule(face, woff2.name)))

    archive_stem = f"{variant.base_family}-{variant.compact_suffix}"
    write_archives(staged, archive_stem, version, packaged, web_dir=web_dir)

    for notice in LICENSE_PATHS:
        dest = web_dir / notice
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / notice, dest)

    return packaged


def publish(staged: Path, out: Path) -> None:
    for file in (staged / "web").rglob("*"):
        if file.is_file():
            dest = out / file.relative_to(staged)
            dest.parent.mkdir(parents=True, exist_ok=True)
            file.replace(dest)

    for archive in sorted(staged.glob("*.zip")):
        path = out / archive.name
        archive.replace(path)
        log(f"wrote {path} ({path.stat().st_size:,} bytes)")


def main() -> int:
    config = BuildConfig.load()
    parser = variant_parser(config, __doc__)
    parser.add_argument("--stage2", type=Path, default=STAGE2_DIR, help="Stage 2 input directory.")
    parser.add_argument("--out", type=Path, default=DIST_DIR, help="Release output directory.")
    parser.add_argument("--version", help="Archive filename version (default: from config.json).")
    args = parser.parse_args()

    version = args.version or config.version
    if "/" in version or "\\" in version:
        parser.error("--version must not contain path separators")

    variants = config.select(args.variant)
    if not variants:
        log("no configured variants to package")
        return 1
    ttf_inputs = [face.stage2_path(args.stage2) for variant in variants for face in variant.faces]
    if not inputs_ready([*ttf_inputs, *ARCHIVE_EXTRAS]):
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    # A failed conversion or ZIP write must leave the previous release untouched.
    with TemporaryDirectory(prefix=".package-", dir=args.out) as temp:
        staged = Path(temp)
        all_faces = []
        for variant in variants:
            faces = stage_variant(staged, args.stage2, variant, version)
            if faces is None:
                return 1
            all_faces.extend(faces)

        if args.variant == "all":
            write_archives(staged, f"{config.family_name}-all", version, all_faces)

        publish(staged, args.out)

    log("Packaging complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
