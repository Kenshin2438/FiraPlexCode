import hashlib
import sys
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from fetch_sources import extract_faces, fetch_archive  # noqa: E402


class SourceArchiveTests(unittest.TestCase):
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
