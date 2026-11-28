#!/usr/bin/env python3
"""Add Nerd Font icons to the italic faces and write the final variant families."""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont

from _common import (
    ROOT,
    STAGE1_DIR,
    STAGE2_DIR,
    STYLES,
    load_config,
    make_logger,
    resolve_variants,
    save_font,
    stage1_font,
    stage2_font,
    variant_family,
    variant_ids,
)
from _metadata import set_face_metadata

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


def run_patcher(patcher: Path, ttf: Path, out_dir: Path, variant_flags: list[str]) -> Path:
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
def patched_italic(patcher: Path, source: Path, flags: list[str]) -> Iterator[Path]:
    # Keep FontForge's output available until the final face has been saved.
    with TemporaryDirectory(prefix="firaplex-patch-") as scratch:
        yield run_patcher(patcher, source, Path(scratch), flags)


def patch_variant(
    variant: dict, stage1_dir: Path, stage2_dir: Path, cfg: dict, patcher: Path
) -> None:
    family = variant_family(cfg, variant)
    log(f"=== {family} ===")
    for style_name, style in STYLES.items():
        source = stage1_font(stage1_dir, cfg, variant, style_name)
        if not source.is_file():
            raise FileNotFoundError(source)
        output = stage2_font(stage2_dir, cfg, variant, style_name)
        face_source = (
            patched_italic(patcher, source, variant["patcher_flags"])
            if style.is_italic
            else nullcontext(source)
        )
        with face_source as face_path, TTFont(face_path) as font:
            set_face_metadata(font, cfg, variant, family, style)
            save_font(font, output)
        log(f"  -> {output}")


def main() -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=[*variant_ids(cfg), "all"], default="all")
    parser.add_argument("--patcher", type=Path, help="Path to Nerd Fonts font-patcher")
    parser.add_argument("--stage1", type=Path, default=STAGE1_DIR, help="Stage 1 input directory")
    parser.add_argument("--out", type=Path, default=STAGE2_DIR, help="Stage 2 output directory")
    args = parser.parse_args()

    patcher = find_patcher(args.patcher)
    log(f"font-patcher: {patcher}")
    for variant in resolve_variants(cfg, args.variant):
        patch_variant(variant, args.stage1, args.out, cfg, patcher)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
