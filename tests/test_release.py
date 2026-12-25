import json
import re
import subprocess
import sys
import unittest
from io import BytesIO
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
VARIANTS = {variant["id"]: variant for variant in CONFIG["variants"]}
STYLES = {
    "Light": ("Light", "normal", 300),
    "LightItalic": ("Light Italic", "italic", 300),
    "Regular": ("Regular", "normal", 400),
    "Italic": ("Italic", "italic", 400),
    "Retina": ("Retina", "normal", 450),
    "RetinaItalic": ("Retina Italic", "italic", 450),
    "Medium": ("Medium", "normal", 500),
    "MediumItalic": ("Medium Italic", "italic", 500),
    "SemiBold": ("SemiBold", "normal", 600),
    "SemiBoldItalic": ("SemiBold Italic", "italic", 600),
    "Bold": ("Bold", "normal", 700),
    "BoldItalic": ("Bold Italic", "italic", 700),
}
CMAP = {32: "space", 45: "hyphen", 61: "equal", 97: "a", 98: "b", 0xE61E: "icon", 0xF0001: "icon2"}


def make_font(path, family, style_key, fixed_pitch):
    style, slant, weight = STYLES[style_key]
    italic = slant == "italic"
    bold = weight == 700
    glyphs = [".notdef", *CMAP.values(), "hyphen_hyphen.liga", "equal_equal.liga"]
    pen = TTGlyphPen(None)
    pen.moveTo((50, 0))
    pen.lineTo((350, 0))
    pen.lineTo((200, 500))
    pen.closePath()
    outline = pen.glyph()

    font = FontBuilder(1950, isTTF=True)
    font.setupGlyphOrder(glyphs)
    font.setupCharacterMap(CMAP.copy())
    font.setupGlyf(dict.fromkeys(glyphs, outline))
    font.setupHorizontalMetrics(dict.fromkeys(glyphs, (600, 50)))
    font.setupHorizontalHeader(ascent=1500, descent=-450)
    legacy_family, legacy_style = family, style
    if weight not in (400, 700):
        short_family = family.replace(" Nerd Font ", " NF ")
        legacy_family = f"{short_family} {style.removesuffix(' Italic')}"
        legacy_style = "Italic" if italic else "Regular"
    font.setupNameTable(
        {
            1: legacy_family,
            2: legacy_style,
            4: f"{family} {style}",
            6: f"{family.replace(' ', '')}-{style_key}",
            16: family,
            17: style,
        }
    )
    selection = 1 if italic else 0
    selection |= (1 << 5) if bold else 0
    selection |= (1 << 6) if weight == 400 and not italic else 0
    font.setupOS2(usWeightClass=weight, fsSelection=selection)
    font.font["head"].macStyle = int(bold) | (int(italic) << 1)
    font.setupPost(italicAngle=-10 if italic else 0, isFixedPitch=int(fixed_pitch))
    font.addOpenTypeFeatures(
        "feature calt { sub hyphen hyphen by hyphen_hyphen.liga;"
        " sub equal equal by equal_equal.liga; } calt;"
    )
    font.save(path)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.stage2 = Path(temp.name) / "Stage 2"
        self.out = Path(temp.name) / "Release output"
        notices = ROOT / "licenses" / "nerd-fonts"
        self.references = {"README.md", "LICENSES.md"} | {
            p.relative_to(ROOT).as_posix() for p in notices.iterdir() if p.is_file()
        }
        self.assertIn("licenses/nerd-fonts/Attribution.md", self.references)

    def make_faces(self, *variants):
        faces = {}
        for variant_id in variants:
            variant = VARIANTS[variant_id]
            family = f"{CONFIG['family_name']} {variant['suffix']}"
            suffix = variant["suffix"].replace(" ", "")
            folder = self.stage2 / suffix
            folder.mkdir(parents=True)
            for style in STYLES:
                path = folder / f"{family.replace(' ', '')}-{style}.ttf"
                fixed_pitch = variant_id != "propo" or STYLES[style][1] == "italic"
                make_font(path, family, style, fixed_pitch)
                faces[path] = family, style
            (folder / "unexpected.ttf").write_bytes(b"not a face")
        return faces

    def cli(self, script, *args, status=0, repo=ROOT):
        result = subprocess.run(
            [sys.executable, repo / "scripts" / f"{script}.py", *args],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr

    def package(self, *args, status=0):
        return self.cli(
            "package",
            "--stage2",
            self.stage2,
            "--out",
            self.out,
            "--version",
            "test",
            *args,
            status=status,
        )

    def assert_release_pair(self, suffix, faces, *, loose=False):
        prefix = f"{CONFIG['family_name']}-{suffix}"
        with ZipFile(self.out / f"{prefix}-test.zip") as desktop:
            self.assertCountEqual(desktop.namelist(), [*self.references, *(p.name for p in faces)])
            for path in faces:
                self.assertEqual(desktop.read(path.name), path.read_bytes())
            for name in self.references:
                self.assertEqual(desktop.read(name), (ROOT / name).read_bytes())

        web_names = {p.with_suffix(".woff2").name for p in faces}
        with ZipFile(self.out / f"{prefix}-web-test.zip") as web:
            self.assertCountEqual(web.namelist(), [*self.references, *web_names, "fonts.css"])
            for name in self.references:
                self.assertEqual(web.read(name), (ROOT / name).read_bytes())
            css = web.read("fonts.css").decode()
            self.assertEqual(css.count("@font-face"), len(faces))
            self.assertCountEqual(re.findall(r'url\("([^"]+)"\)', css), web_names)
            for path, (family, style) in faces.items():
                woff2_name = path.with_suffix(".woff2").name
                slant, weight = STYLES[style][1:]
                rule = next(block for block in css.split("}") if f'url("{woff2_name}")' in block)
                self.assertIn(f'font-family: "{family}";', rule)
                self.assertIn('format("woff2")', rule)
                self.assertIn(f"font-style: {slant};", rule)
                self.assertIn(f"font-weight: {weight};", rule)
                self.assertIn("font-display: swap;", rule)
                self.assertNotIn("unicode-range", rule)
                with TTFont(BytesIO(web.read(woff2_name))) as font:
                    self.assertEqual(font.flavor, "woff2")
                    self.assertEqual(font.getBestCmap(), CMAP)
                    self.assertIn("GSUB", font)
            if loose:
                folder = self.out / "web" / suffix
                expected = [*web_names, "fonts.css", *(self.references - {"README.md"})]
                self.assertCountEqual(
                    [p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()],
                    expected,
                )
                for name in expected:
                    self.assertEqual((folder / name).read_bytes(), web.read(name))

    def test_selected_variant_has_only_its_desktop_and_web_releases(self):
        faces = self.make_faces("mono")
        self.package("--variant", "mono")
        self.assertCountEqual(
            [p.name for p in self.out.glob("*.zip")],
            ["FiraPlexCode-NerdFontMono-test.zip", "FiraPlexCode-NerdFontMono-web-test.zip"],
        )
        self.assert_release_pair("NerdFontMono", faces, loose=True)

    def test_default_releases_include_all_faces(self):
        faces = self.make_faces(*VARIANTS)
        self.cli("verify", "--dir", self.stage2)
        self.package()
        self.assertEqual(len(list(self.out.glob("*.zip"))), 2 * (len(VARIANTS) + 1))
        self.assert_release_pair("all", faces)
        for variant in VARIANTS.values():
            suffix = variant["suffix"].replace(" ", "")
            self.assert_release_pair(
                suffix,
                {p: face for p, face in faces.items() if p.parent.name == suffix},
                loose=True,
            )

    def test_incomplete_or_corrupt_input_never_publishes(self):
        faces = self.make_faces(*VARIANTS)
        path = list(faces)[-1]
        path.unlink()
        for contents in (None, b"", b"not a font"):
            with self.subTest(contents=contents):
                if contents is not None:
                    path.write_bytes(contents)
                self.assertIn(path.name, self.package(status=1))
                self.assertFalse(self.out.exists() and any(self.out.iterdir()))

    def test_missing_icon_notice_prevents_release(self):
        self.make_faces("mono")
        repo = self.stage2.parent / "Checkout"
        copytree(ROOT / "scripts", repo / "scripts")
        for name in ("config.json", "README.md", "LICENSES.md"):
            copyfile(ROOT / name, repo / name)
        copytree(ROOT / "licenses", repo / "licenses")
        (repo / "licenses" / "nerd-fonts" / "WeatherIcons.txt").unlink()

        diagnostics = self.cli(
            "package",
            "--variant",
            "mono",
            "--stage2",
            self.stage2,
            "--out",
            self.out,
            status=1,
            repo=repo,
        )
        self.assertIn("WeatherIcons.txt", diagnostics)
        self.assertFalse(self.out.exists())

    def test_verify_rejects_retina_as_regular_family_member(self):
        faces = self.make_faces("mono")
        path = next(p for p in faces if p.name.endswith("-Retina.ttf"))
        family, _ = faces[path]
        with TTFont(path) as font:
            font["name"].setName(family, 1, 3, 1, 0x409)
            font["name"].setName("Retina", 2, 3, 1, 0x409)
            font["OS/2"].fsSelection |= 1 << 6
            font.save(path)
        diagnostics = self.cli("verify", "--dir", self.stage2, "--variant", "mono", status=1)
        self.assertIn(path.name, diagnostics)
        self.assertIn("Windows name[1]", diagnostics)
        self.assertIn("Windows name[2]", diagnostics)
        self.assertIn("OS/2.fsSelection regular", diagnostics)

    def test_verify_checks_selected_faces_and_rejects_wrong_metadata(self):
        faces = self.make_faces("propo")
        self.cli("verify", "--dir", self.stage2, "--variant", "propo")
        self.assertIn(
            "missing or empty expected TTF", self.cli("verify", "--dir", self.stage2, status=1)
        )

        path = next(p for p in faces if p.name.endswith("-Regular.ttf"))
        with TTFont(path) as font:
            font["head"].macStyle |= 1  # Mark Regular as bold.
            # Reverse the expected pitch for the 400 pair: upright varies, italic is fixed.
            font["post"].isFixedPitch = 1
            for table in font["cmap"].tables:
                table.cmap.pop(0xF0001, None)
            font.save(path)
        italic = next(p for p in faces if p.name.endswith("-Italic.ttf"))
        with TTFont(italic) as font:
            font["post"].isFixedPitch = 0
            font.save(italic)
        diagnostics = self.cli("verify", "--dir", self.stage2, "--variant", "propo", status=1)
        self.assertIn(italic.name, diagnostics)
        self.assertIn("post.isFixedPitch=False, expected True", diagnostics)
        for message in (
            "head.macStyle bold",
            "post.isFixedPitch",
            "missing Nerd Fonts icon U+F0001",
        ):
            self.assertIn(message, diagnostics)
