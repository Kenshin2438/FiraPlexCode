"""Shared configuration, face identities, and output paths."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
SOURCES_DIR = ROOT / "sources"
CACHE_DIR = ROOT / ".cache"
STAGE1_DIR = ROOT / "build" / "stage1"
STAGE2_DIR = ROOT / "build" / "stage2"
DIST_DIR = ROOT / "dist"


def load_config(path: Path = CONFIG_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def variant_ids(cfg: dict) -> list[str]:
    return [variant["id"] for variant in cfg["variants"]]


def resolve_variants(cfg: dict, selected: str) -> list[dict]:
    variants = cfg["variants"]
    return variants if selected == "all" else [v for v in variants if v["id"] == selected]


def make_logger(prefix: str) -> Callable[[str], None]:
    def log(message: str) -> None:
        print(f"[{prefix}] {message}", file=sys.stderr)

    return log


@dataclass(frozen=True)
class StyleSpec:
    subfamily: str
    is_bold: bool = False
    is_italic: bool = False

    @property
    def ps_subfamily(self) -> str:
        return self.subfamily.replace(" ", "")

    @property
    def italic_angle(self) -> float:
        return -10.0 if self.is_italic else 0.0


STYLES = {
    "Regular": StyleSpec("Regular"),
    "Bold": StyleSpec("Bold", is_bold=True),
    "Italic": StyleSpec("Italic", is_italic=True),
    "BoldItalic": StyleSpec("Bold Italic", is_bold=True, is_italic=True),
}

# Windows Unicode/en-US and Mac Roman/English.
NAME_PLATFORMS = ((3, 1, 0x409), (1, 0, 0))


def set_name_records(font, records: dict[int, str]) -> None:
    # Remove stale localized copies too, but leave unrelated feature UI names alone.
    names = font["name"]
    for name_id, value in records.items():
        names.removeNames(nameID=name_id)
        if value:
            for platform in NAME_PLATFORMS:
                names.setName(value, name_id, *platform)


def variant_compact_suffix(suffix: str) -> str:
    return suffix.replace(" ", "")


def variant_family(cfg: dict, variant: dict) -> str:
    return f"{cfg['family_name']} {variant['suffix']}"


def is_fixed_pitch(variant: dict, style: StyleSpec) -> bool:
    # Propo keeps proportional icons only in its FiraCode upright faces.
    return style.is_italic or variant["fixed_pitch"]


def firacode_filename(variant: dict, weight: str) -> str:
    upstream_suffix = {"standard": "", "mono": "Mono", "propo": "Propo"}
    return f"FiraCodeNerdFont{upstream_suffix[variant['id']]}-{weight}.ttf"


def stage1_font(root: Path, cfg: dict, variant: dict, style: str) -> Path:
    return root / variant["id"] / f"{cfg['family_name']}-{style}.ttf"


def stage2_font(root: Path, cfg: dict, variant: dict, style: str) -> Path:
    folder = variant_compact_suffix(variant["suffix"])
    family = variant_compact_suffix(variant_family(cfg, variant))
    return root / folder / f"{family}-{style}.ttf"


def save_font(font, path: Path) -> None:
    font.recalcTimestamp = False
    if epoch := os.environ.get("SOURCE_DATE_EPOCH"):
        # TrueType timestamps count from 1904 rather than 1970.
        font["head"].created = font["head"].modified = int(epoch) + 2_082_844_800
    path.parent.mkdir(parents=True, exist_ok=True)
    font.save(path)
