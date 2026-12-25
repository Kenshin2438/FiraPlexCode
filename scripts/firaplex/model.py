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
    weight_name: str
    weight: int
    is_italic: bool = False

    @property
    def subfamily(self) -> str:
        if not self.is_italic:
            return self.weight_name
        return "Italic" if self.weight == 400 else f"{self.weight_name} Italic"

    def legacy_names(self, family: str) -> tuple[str, str]:
        # Legacy applications can link only Regular, Italic, Bold and Bold Italic.
        if self.weight in (400, 700):
            return family, self.subfamily
        legacy_family = f"{family} {self.weight_name}"
        # Windows GDI reserves one of LOGFONT's 32 characters for the terminator.
        if len(legacy_family) > 31:
            legacy_family = legacy_family.replace(" Nerd Font ", " NF ")
        return legacy_family, "Italic" if self.is_italic else "Regular"

    @property
    def ps_subfamily(self) -> str:
        return self.subfamily.replace(" ", "")

    def postscript_name(self, family: str) -> str:
        return f"{family.replace(' ', '')}-{self.ps_subfamily}"

    @property
    def is_bold(self) -> bool:
        return self.weight == 700

    @property
    def is_regular(self) -> bool:
        return self.weight == 400 and not self.is_italic

    @property
    def italic_angle(self) -> float:
        return -10.0 if self.is_italic else 0.0


WEIGHTS = (
    ("Light", 300),
    ("Regular", 400),
    ("Retina", 450),
    ("Medium", 500),
    ("SemiBold", 600),
    ("Bold", 700),
)
STYLES = tuple(
    StyleSpec(name, weight, italic) for name, weight in WEIGHTS for italic in (False, True)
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
        suffix = {"standard": "", "mono": "Mono", "propo": "Propo"}[self.variant.id]
        filename = f"FiraCodeNerdFont{suffix}-{self.style.weight_name}.ttf"
        return sources_dir / "firacode-nerd" / self.variant.id / filename

    def source_path(self, sources_dir: Path) -> Path:
        if self.style.is_italic:
            # Both fonts use weight 450, called Retina in Fira Code and Text in Plex.
            style = "TextItalic" if self.style.weight == 450 else self.style.ps_subfamily
            return sources_dir / "plex-mono" / f"IBMPlexMono-{style}.ttf"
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
