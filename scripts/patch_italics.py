#!/usr/bin/env python3
"""Add Nerd Font icons to the italic faces and write the final variant families."""

from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont

from firaplex import ROOT, STAGE1_DIR, STAGE2_DIR, make_logger, variant_parser
from firaplex.metadata import save_font, set_face_metadata
from firaplex.model import BuildConfig, FontFace, FontVariant

log = make_logger("patch")


def find_patcher(explicit: Path | None) -> Path:
    if explicit is not None:
        if explicit.is_file():
            return explicit.absolute()
        raise FileNotFoundError(f"--patcher not found: {explicit}")

    candidates = [
        ROOT / "tools" / "font-patcher" / "font-patcher",
        Path("/opt/font-patcher/font-patcher"),
        Path("/usr/local/share/font-patcher/font-patcher"),
        Path.home() / "font-patcher" / "font-patcher",
    ]
    if env := os.environ.get("FONT_PATCHER"):
        candidates.insert(0, Path(env))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.absolute()
    raise FileNotFoundError("font-patcher not found; set FONT_PATCHER or pass --patcher PATH")


def run_patcher(patcher: Path, ttf: Path, out_dir: Path, variant_flags: tuple[str, ...]) -> Path:
    cmd = [
        "fontforge",
        "-quiet",
        "-script",
        str(patcher),
        str(ttf.absolute()),
        "--outputdir",
        str(out_dir.absolute()),
        *variant_flags,
        "--makegroups",
        "1",
        "--careful",
        "--no-progressbars",
    ]
    log(f"$ {shlex.join(cmd)}")
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as error:
        log(error.stdout)
        log(error.stderr)
        raise RuntimeError(
            f"font-patcher failed for {ttf.name} (exit {error.returncode})"
        ) from error

    candidates = list(out_dir.glob("*.ttf"))
    if len(candidates) != 1:
        raise RuntimeError(
            f"font-patcher produced {len(candidates)} TTFs for {ttf.name}; expected 1"
        )
    return candidates[0]


@contextmanager
def patch_source(patcher: Path, face: FontFace, stage1_dir: Path) -> Iterator[Path]:
    """Yield the original upright or a patched italic valid only inside the with block."""
    source = face.stage1_path(stage1_dir)
    if not source.is_file():
        raise FileNotFoundError(source)
    if not face.style.is_italic:
        yield source
        return

    with TemporaryDirectory(prefix="firaplex-patch-") as scratch:
        yield run_patcher(patcher, source, Path(scratch), face.variant.patcher_flags)


def patch_variant(
    variant: FontVariant, stage1_dir: Path, stage2_dir: Path, config: BuildConfig, patcher: Path
) -> None:
    log(f"=== {variant.family} ===")
    for face in variant.faces:
        output = face.stage2_path(stage2_dir)
        with patch_source(patcher, face, stage1_dir) as path, TTFont(path) as font:
            set_face_metadata(font, config, face, variant.family)
            save_font(font, output)
        log(f"  -> {output}")


def main() -> int:
    config = BuildConfig.load()
    parser = variant_parser(config, __doc__)
    parser.add_argument("--patcher", type=Path, help="Path to Nerd Fonts font-patcher")
    parser.add_argument("--stage1", type=Path, default=STAGE1_DIR, help="Stage 1 input directory")
    parser.add_argument("--out", type=Path, default=STAGE2_DIR, help="Stage 2 output directory")
    args = parser.parse_args()

    patcher = find_patcher(args.patcher)
    log(f"font-patcher: {patcher}")
    for variant in config.select(args.variant):
        patch_variant(variant, args.stage1, args.out, config, patcher)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
