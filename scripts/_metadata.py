"""Set OpenType family names and style flags in both build stages."""

from __future__ import annotations

from fontTools.ttLib import TTFont

from _common import StyleSpec, is_fixed_pitch

# Windows Unicode/en-US and Mac Roman/English.
NAME_PLATFORMS = ((3, 1, 0x409), (1, 0, 0))


def _replace_name_records(font: TTFont, records: dict[int, str]) -> None:
    names = font["name"]
    for name_id, value in records.items():
        # Remove stale localized copies, but leave IDs not listed here alone.
        names.removeNames(nameID=name_id)
        if value:
            for platform in NAME_PLATFORMS:
                names.setName(value, name_id, *platform)


def set_face_metadata(
    font: TTFont, cfg: dict, variant: dict, family: str, style: StyleSpec
) -> None:
    version = cfg["version"]
    vendor = cfg["vendor_id"]
    postscript_name = f"{family.replace(' ', '')}-{style.ps_subfamily}"
    _replace_name_records(
        font,
        {
            0: cfg["copyright"],
            1: family,  # Family
            2: style.subfamily,  # Subfamily (style)
            3: f"{version};{vendor};{postscript_name}",  # Unique font identifier
            4: f"{family} {style.subfamily}",  # Full font name
            5: f"Version {version}",
            6: postscript_name,
            # Keep the upstream trademark notices (name ID 7).
            8: cfg["manufacturer"],
            9: cfg["designer"],
            11: cfg["project_url"],
            13: (
                "FiraCode and IBM Plex Mono are licensed under the SIL Open Font License 1.1. "
                "Icons come from Nerd Fonts and retain their respective upstream licenses. "
                "See LICENSES.md for notices."
            ),
            14: cfg["license_url"],
            16: family,  # Typographic family
            17: style.subfamily,  # Typographic subfamily
            18: "",  # FontForge can leave a competing Macintosh full name.
        },
    )

    os2 = font["OS/2"]
    os2.version = max(os2.version, 4)  # USE_TYPO_METRICS and WWS require version 4.
    selection = (1 << 7) | (1 << 8)  # USE_TYPO_METRICS and WWS
    if style.is_italic:
        selection |= 1 << 0  # ITALIC
    if style.is_bold:
        selection |= 1 << 5  # BOLD
    if not (style.is_italic or style.is_bold):
        selection |= 1 << 6  # REGULAR
    os2.fsSelection = selection
    os2.usWeightClass = 700 if style.is_bold else 400
    os2.usWidthClass = 5
    os2.achVendID = vendor[:4].ljust(4)
    fixed_pitch = is_fixed_pitch(variant, style)
    os2.panose.bFamilyType = 2  # Latin text
    os2.panose.bProportion = 9 if fixed_pitch else 0  # Monospaced or unspecified

    head = font["head"]
    head.fontRevision = float(version)
    head.macStyle = int(style.is_bold) | (int(style.is_italic) << 1)
    post = font["post"]
    post.italicAngle = style.italic_angle
    post.isFixedPitch = int(fixed_pitch)
