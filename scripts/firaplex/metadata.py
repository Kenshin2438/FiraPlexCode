"""Set OpenType family names and style flags in both build stages."""

from __future__ import annotations

import os
from pathlib import Path

from fontTools.ttLib import TTFont

from .model import BuildConfig, FontFace, StyleSpec

# Windows Unicode/en-US and Mac Roman/English.
NAME_PLATFORMS = ((3, 1, 0x409), (1, 0, 0))


def _replace_name_records(font: TTFont, records: dict[int, str]) -> None:
    names = font["name"]
    for name_id, value in records.items():
        # An empty value deletes every translation; an omitted ID stays untouched.
        names.removeNames(nameID=name_id)
        if value:
            for platform in NAME_PLATFORMS:
                names.setName(value, name_id, *platform)


def _name_records(config: BuildConfig, family: str, style: StyleSpec) -> dict[int, str]:
    postscript_name = style.postscript_name(family)
    legacy_family, legacy_style = style.legacy_names(family)
    return {
        0: config.copyright,
        1: legacy_family,
        2: legacy_style,
        3: f"{config.version};{config.vendor_id};{postscript_name}",  # Unique font identifier
        4: f"{family} {style.subfamily}",  # Full font name
        5: f"Version {config.version}",
        6: postscript_name,
        # Keep the upstream trademark notices (name ID 7).
        8: config.manufacturer,
        9: config.designer,
        11: config.project_url,
        13: (
            "FiraCode and IBM Plex Mono are licensed under the SIL Open Font License 1.1. "
            "Icons come from Nerd Fonts and retain their respective upstream licenses. "
            "See LICENSES.md for notices."
        ),
        14: config.license_url,
        # Group all weights under the same typographic family.
        16: family,
        17: style.subfamily,
        18: "",  # FontForge can leave a competing Macintosh full name.
    }


def _selection_flags(style: StyleSpec) -> int:
    # Rebuild the flags rather than inheriting conflicting styles from the source font.
    selection = (1 << 7) | (1 << 8)  # USE_TYPO_METRICS and WWS
    if style.is_italic:
        selection |= 1 << 0
    if style.is_bold:
        selection |= 1 << 5
    if style.is_regular:
        selection |= 1 << 6  # REGULAR
    return selection


def set_face_metadata(font: TTFont, config: BuildConfig, face: FontFace, family: str) -> None:
    style = face.style
    _replace_name_records(font, _name_records(config, family, style))

    os2 = font["OS/2"]
    os2.version = max(os2.version, 4)  # USE_TYPO_METRICS and WWS require version 4.
    os2.fsSelection = _selection_flags(style)
    os2.usWeightClass = style.weight
    os2.usWidthClass = 5
    os2.achVendID = config.vendor_id[:4].ljust(4)
    os2.panose.bFamilyType = 2  # Latin text
    os2.panose.bProportion = 9 if face.fixed_pitch else 0  # Monospaced or unspecified

    head = font["head"]
    head.fontRevision = float(config.version)
    head.macStyle = int(style.is_bold) | (int(style.is_italic) << 1)
    post = font["post"]
    post.italicAngle = style.italic_angle
    post.isFixedPitch = int(face.fixed_pitch)


def save_font(font: TTFont, path: Path) -> None:
    """Preserve font timestamps unless SOURCE_DATE_EPOCH pins both to the build time."""
    font.recalcTimestamp = False
    if epoch := os.environ.get("SOURCE_DATE_EPOCH"):
        # TrueType timestamps count from 1904 rather than 1970.
        font["head"].created = font["head"].modified = int(epoch) + 2_082_844_800
    path.parent.mkdir(parents=True, exist_ok=True)
    font.save(path)
