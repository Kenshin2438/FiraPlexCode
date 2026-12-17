"""A variant determines icon spacing; a style determines weight and slant.

Each pairing is one face. Stage 1 separates variants by directory. Stage 2
adds the variant suffix to the family name so the fonts can coexist.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

from . import ROOT

TARGET_UPM = 1950


@dataclass(frozen=True)
class StyleSpec:
    subfamily: str
    is_bold: bool = False
    is_italic: bool = False

    @property
    def ps_subfamily(self) -> str:
        return self.subfamily.replace(" ", "")

    def postscript_name(self, family: str) -> str:
        return f"{family.replace(' ', '')}-{self.ps_subfamily}"

    @property
    def weight(self) -> int:
        return 700 if self.is_bold else 400

    @property
    def italic_angle(self) -> float:
        return -10.0 if self.is_italic else 0.0


STYLES = (
    StyleSpec("Regular"),
    StyleSpec("Bold", is_bold=True),
    StyleSpec("Italic", is_italic=True),
    StyleSpec("Bold Italic", is_bold=True, is_italic=True),
)


@dataclass(frozen=True)
class FontVariant:
    """One output family, such as FiraPlexCode Nerd Font Mono."""

    base_family: str
    id: str
    suffix: str
    fixed_pitch: bool = True
    patcher_flags: tuple[str, ...] = ("--complete",)

    @property
    def family(self) -> str:
        return f"{self.base_family} {self.suffix}"

    @property
    def compact_suffix(self) -> str:
        return self.suffix.replace(" ", "")

    @property
    def faces(self) -> tuple[FontFace, ...]:
        return tuple(FontFace(self, style) for style in STYLES)


@dataclass(frozen=True)
class FontFace:
    variant: FontVariant
    style: StyleSpec

    @property
    def fixed_pitch(self) -> bool:
        # Even Propo uses single-cell icons in its patched italics.
        return self.style.is_italic or self.variant.fixed_pitch

    def firacode_path(self, sources_dir: Path) -> Path:
        """Return the upright source that also supplies ligatures for the matching italic."""
        weight = "Bold" if self.style.is_bold else "Regular"
        suffix = {"standard": "", "mono": "Mono", "propo": "Propo"}[self.variant.id]
        filename = f"FiraCodeNerdFont{suffix}-{weight}.ttf"
        return sources_dir / "firacode-nerd" / self.variant.id / filename

    def source_path(self, sources_dir: Path) -> Path:
        if self.style.is_italic:
            return sources_dir / "plex-mono" / f"IBMPlexMono-{self.style.ps_subfamily}.ttf"
        return self.firacode_path(sources_dir)

    def stage1_path(self, root: Path) -> Path:
        filename = f"{self.variant.base_family}-{self.style.ps_subfamily}.ttf"
        return root / self.variant.id / filename

    def stage2_path(self, root: Path) -> Path:
        name = self.style.postscript_name(self.variant.family)
        return root / self.variant.compact_suffix / f"{name}.ttf"


@dataclass(frozen=True)
class BuildConfig:
    family_name: str
    version: str
    vendor_id: str
    manufacturer: str
    designer: str
    project_url: str
    license_url: str
    copyright: str
    sources: dict[str, dict[str, str]]
    variants: tuple[FontVariant, ...]

    @classmethod
    def load(cls, path: Path = ROOT / "config.json") -> BuildConfig:
        data = json.loads(path.read_text(encoding="utf-8"))
        # Local build profiles may carry extra metadata alongside the build settings.
        settings = {f.name: data[f.name] for f in fields(cls)}
        variants = []
        for entry in settings.pop("variants"):
            variant = {f.name: entry[f.name] for f in fields(FontVariant) if f.name in entry}
            variant["base_family"] = settings["family_name"]
            if "patcher_flags" in variant:
                variant["patcher_flags"] = tuple(variant["patcher_flags"])
            variants.append(FontVariant(**variant))
        return cls(**settings, variants=tuple(variants))

    def select(self, selected: str) -> tuple[FontVariant, ...]:
        if selected == "all":
            return self.variants
        return tuple(variant for variant in self.variants if variant.id == selected)
