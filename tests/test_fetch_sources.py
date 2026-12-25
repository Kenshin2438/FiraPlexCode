import hashlib
import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from fetch_sources import extract_faces, fetch_archive, main  # noqa: E402
from firaplex.model import BuildConfig  # noqa: E402


class SourceArchiveTests(unittest.TestCase):
    @patch("sys.argv", ["fetch_sources.py", "--plex-version", "other"])
    @patch("fetch_sources.fetch_archive")
    @patch("fetch_sources.BuildConfig.load")
    def test_empty_variant_list_stops_before_downloading(self, load, fetch):
        load.return_value.variants = ()
        self.assertEqual(main(), 1)
        fetch.assert_not_called()

    @patch("sys.argv", ["fetch_sources.py", "--plex-version", "other"])
    @patch("fetch_sources.extract_faces")
    @patch("fetch_sources.fetch_archive")
    def test_plex_override_keeps_fira_digest_and_requires_all_source_faces(self, fetch, extract):
        self.assertEqual(main(), 0)
        fira, plex = fetch.call_args_list
        self.assertEqual(fira.args[2], BuildConfig.load().sources["FiraCode"]["sha256"])
        self.assertCountEqual(
            fira.args[3],
            [
                f"FiraCodeNerdFont{suffix}-{weight}.ttf"
                for suffix in ("", "Mono", "Propo")
                for weight in ("Light", "Regular", "Retina", "Medium", "SemiBold", "Bold")
            ],
        )
        self.assertIn("/other/", plex.args[0])
        self.assertIsNone(plex.args[2])
        self.assertCountEqual(
            plex.args[3],
            [
                "TrueType/IBM-Plex-Mono/IBMPlexMono-LightItalic.ttf",
                "TrueType/IBM-Plex-Mono/IBMPlexMono-Italic.ttf",
                "TrueType/IBM-Plex-Mono/IBMPlexMono-TextItalic.ttf",
                "TrueType/IBM-Plex-Mono/IBMPlexMono-MediumItalic.ttf",
                "TrueType/IBM-Plex-Mono/IBMPlexMono-SemiBoldItalic.ttf",
                "TrueType/IBM-Plex-Mono/IBMPlexMono-BoldItalic.ttf",
            ],
        )
        fira_extract, plex_extract = extract.call_args_list
        self.assertEqual(fira_extract.args, (fira.args[1], fira.args[3]))
        self.assertEqual(plex_extract.args, (plex.args[1], plex.args[3]))

    def test_corrupt_cache_is_replaced_only_after_validation(self):
        with TemporaryDirectory() as temp, patch.dict("os.environ", {"GH_MIRROR": ""}):
            root = Path(temp)
            upstream = root / "source.zip"
            with zipfile.ZipFile(upstream, "w") as archive:
                archive.writestr("font.ttf", b"font data")
            checksum = hashlib.sha256(upstream.read_bytes()).hexdigest()
            dest = root / "cache" / "font.zip"
            dest.parent.mkdir()
            dest.write_bytes(b"corrupt cache")

            with self.assertRaisesRegex(RuntimeError, "could not fetch"):
                fetch_archive(upstream.as_uri(), dest, "0" * 64, ["font.ttf"], force=False)
            self.assertEqual(dest.read_bytes(), b"corrupt cache")

            fetch_archive(upstream.as_uri(), dest, checksum, ["font.ttf"], force=False)
            self.assertEqual(dest.read_bytes(), upstream.read_bytes())
            upstream.unlink()
            fetch_archive(upstream.as_uri(), dest, checksum, ["font.ttf"], force=False)

    def test_unpinned_cache_with_wrong_members_is_refetched(self):
        with TemporaryDirectory() as temp, patch.dict("os.environ", {"GH_MIRROR": ""}):
            root = Path(temp)
            dest = root / "cached.zip"
            with zipfile.ZipFile(dest, "w") as archive:
                archive.writestr("unrelated.txt", b"valid ZIP, wrong release")
            upstream = root / "upstream.zip"
            with zipfile.ZipFile(upstream, "w") as archive:
                archive.writestr("font.ttf", b"font data")

            fetch_archive(upstream.as_uri(), dest, None, ["font.ttf"], force=False)
            self.assertEqual(dest.read_bytes(), upstream.read_bytes())

    def test_extracts_exact_paths_and_checks_completeness_first(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.zip"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("Other/font.ttf", b"wrong member")
                archive.writestr("TrueType/font.ttf", b"right member")
            output = root / "extracted" / "font.ttf"
            members = {"TrueType/font.ttf": output}

            with self.assertRaisesRegex(ValueError, "missing"):
                extract_faces(source, {**members, "missing.ttf": root / "missing.ttf"})
            self.assertFalse(output.exists())

            extract_faces(source, members)
            self.assertEqual(output.read_bytes(), b"right member")
