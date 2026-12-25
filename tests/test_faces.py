import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from firaplex.model import BuildConfig  # noqa: E402
from patch_italics import patch_source  # noqa: E402
from verify import verify_one  # noqa: E402


class FontFaceTests(unittest.TestCase):
    def setUp(self):
        config = BuildConfig.load()
        (propo,) = config.select("propo")
        self.faces = {face.style.ps_subfamily: face for face in propo.faces}

    def test_config_ignores_extra_metadata_and_preserves_variant_defaults(self):
        source = Path(__file__).resolve().parents[1] / "config.json"
        data = json.loads(source.read_text(encoding="utf-8"))
        data["notes"] = "Local build"
        data["variants"][0]["notes"] = "Default spacing"
        with TemporaryDirectory() as temp:
            path = Path(temp) / "config.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            config = BuildConfig.load(path)
        self.assertEqual(config, BuildConfig.load())
        (standard,) = config.select("standard")
        self.assertTrue(standard.fixed_pitch)
        self.assertEqual(standard.patcher_flags, ("--complete",))

    def test_italics_use_plex_outlines_and_matching_firacode_donors(self):
        sources = Path("Source fonts")
        for upright, italic, plex in (
            ("Light", "LightItalic", "LightItalic"),
            ("Regular", "Italic", "Italic"),
            ("Retina", "RetinaItalic", "TextItalic"),
            ("Medium", "MediumItalic", "MediumItalic"),
            ("SemiBold", "SemiBoldItalic", "SemiBoldItalic"),
            ("Bold", "BoldItalic", "BoldItalic"),
        ):
            with self.subTest(italic=italic):
                face = self.faces[italic]
                self.assertEqual(
                    face.source_path(sources), sources / f"plex-mono/IBMPlexMono-{plex}.ttf"
                )
                donor = sources / f"firacode-nerd/propo/FiraCodeNerdFontPropo-{upright}.ttf"
                self.assertEqual(face.firacode_path(sources), donor)
                self.assertEqual(self.faces[upright].source_path(sources), donor)

    def test_variant_suffix_is_added_only_in_stage_two(self):
        face = self.faces["BoldItalic"]
        root = Path("build")
        self.assertEqual(face.stage1_path(root), root / "propo/FiraPlexCode-BoldItalic.ttf")
        self.assertEqual(
            face.stage2_path(root), root / "NerdFontPropo/FiraPlexCodeNerdFontPropo-BoldItalic.ttf"
        )

    def test_legacy_names_fit_windows_gdi_and_identify_each_face(self):
        seen = set()
        for variant in BuildConfig.load().variants:
            for face in variant.faces:
                family, style = face.style.legacy_names(variant.family)
                with self.subTest(family=family, style=style):
                    self.assertLessEqual(len(family.encode("utf-16-le")), 31 * 2)
                    self.assertNotIn((family, style), seen)
                    seen.add((family, style))

    @patch.object(Path, "is_file", return_value=True)
    @patch.object(Path, "stat", side_effect=FileNotFoundError("removed during verification"))
    def test_disappearing_face_is_reported_without_aborting(self, stat, is_file):
        errors = verify_one(Path("removed.ttf"), self.faces["Regular"])
        self.assertEqual(errors, ["could not verify font: removed during verification"])

    @patch("patch_italics.run_patcher")
    def test_patch_source_passes_through_uprights_and_cleans_up_italics(self, run_patcher):
        def write_patched_font(patcher, source, directory, flags):
            output = directory / "patched.ttf"
            output.write_bytes(b"patched")
            return output

        run_patcher.side_effect = write_patched_font
        with TemporaryDirectory() as temp:
            stage1 = Path(temp)
            patcher = Path("font-patcher")
            upright = self.faces["Regular"]
            italic = self.faces["Italic"]
            for face in (upright, italic):
                source = face.stage1_path(stage1)
                source.parent.mkdir(exist_ok=True)
                source.write_bytes(b"original")

            with patch_source(patcher, upright, stage1) as path:
                self.assertEqual(path, upright.stage1_path(stage1))
            run_patcher.assert_not_called()

            with patch_source(patcher, italic, stage1) as path:
                self.assertEqual(path.read_bytes(), b"patched")
                run_patcher.assert_called_once_with(
                    patcher, italic.stage1_path(stage1), path.parent, ("--complete", "--mono")
                )
            self.assertFalse(path.exists())
            self.assertEqual(italic.stage1_path(stage1).read_bytes(), b"original")
