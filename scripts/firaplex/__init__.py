"""Paths and command-line helpers shared by the build scripts."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .model import BuildConfig

ROOT = Path(__file__).resolve().parents[2]
SOURCES_DIR = ROOT / "sources"
CACHE_DIR = ROOT / ".cache"
STAGE1_DIR = ROOT / "build" / "stage1"
STAGE2_DIR = ROOT / "build" / "stage2"
DIST_DIR = ROOT / "dist"


def variant_parser(config: BuildConfig, description: str | None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    choices = [variant.id for variant in config.variants]
    parser.add_argument("--variant", choices=[*choices, "all"], default="all")
    return parser


def make_logger(prefix: str) -> Callable[[str], None]:
    def log(message: str) -> None:
        print(f"[{prefix}] {message}", file=sys.stderr)

    return log
