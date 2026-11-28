#!/usr/bin/env python3
"""Fetch the pinned FiraCode and IBM Plex Mono source faces."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import zipfile
from collections.abc import Collection
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from _common import CACHE_DIR, SOURCES_DIR, firacode_filename, load_config, make_logger

log = make_logger("fetch")


def require_members(zipped: zipfile.ZipFile, members: Collection[str]) -> None:
    missing = set(members) - set(zipped.namelist())
    if missing:
        raise ValueError(f"{zipped.filename} is missing: {', '.join(sorted(missing))}")


def check_archive(path: Path, sha256: str | None, members: Collection[str]) -> None:
    if sha256:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != sha256:
            raise ValueError(f"SHA-256 mismatch for {path.name}")
    with zipfile.ZipFile(path) as zipped:
        require_members(zipped, members)


def fetch_archive(
    url: str, dest: Path, sha256: str | None, members: Collection[str], *, force: bool
) -> None:
    if dest.is_file() and not force:
        try:
            check_archive(dest, sha256, members)
        except (ValueError, zipfile.BadZipFile) as exc:
            log(f"ignoring invalid cache: {exc}")
        else:
            log(f"cached {dest}")
            return

    mirror = os.environ.get("GH_MIRROR", "").strip().rstrip("/")
    urls = [f"{mirror}/{url}", url] if mirror else [url]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as scratch:
        download = Path(scratch) / dest.name
        for candidate in urls:
            try:
                log(f"GET {candidate}")
                request = Request(candidate, headers={"User-Agent": "FiraPlexCode-fetch"})
                with urlopen(request, timeout=60) as response, download.open("wb") as out:
                    shutil.copyfileobj(response, out)
                check_archive(download, sha256, members)
                download.replace(dest)
                return
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                log(f"download failed: {exc}")
    raise RuntimeError(f"could not fetch a valid archive from {url}")


def extract_faces(archive: Path, members: dict[str, Path]) -> None:
    with zipfile.ZipFile(archive) as zipped:
        require_members(zipped, members)
        for member, dest in members.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=dest.parent) as scratch:
                staged = Path(scratch) / dest.name
                with zipped.open(member) as src, staged.open("wb") as out:
                    shutil.copyfileobj(src, out)
                staged.replace(dest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Re-download both source archives.")
    parser.add_argument(
        "--sources", type=Path, default=SOURCES_DIR, help="Extracted fonts directory."
    )
    parser.add_argument("--cache", type=Path, default=CACHE_DIR, help="Download cache directory.")
    parser.add_argument("--firacode-version", help="Override the pinned FiraCode release.")
    parser.add_argument("--plex-version", help="Override the pinned IBM Plex release.")
    args = parser.parse_args()

    cfg = load_config()
    sources = cfg["sources"]
    fira_faces = {}
    for variant in cfg["variants"]:
        for style in ("Regular", "Bold"):
            name = firacode_filename(variant, style)
            fira_faces[name] = args.sources / "firacode-nerd" / variant["id"] / name
    plex_faces = {
        f"{sources['ibm_plex_archive_path']}/{name}": args.sources / "plex-mono" / name
        for name in ("IBMPlexMono-Italic.ttf", "IBMPlexMono-BoldItalic.ttf")
    }

    try:
        for key, name, override, members in (
            ("firacode_nerd", "FiraCode", args.firacode_version, fira_faces),
            ("ibm_plex", "IBMPlex", args.plex_version, plex_faces),
        ):
            pinned = sources[f"{key}_version"]
            version = override or pinned
            checksum = sources[f"{key}_sha256"] if version == pinned else None
            url = sources[f"{key}_url_template"].format(version=version)
            archive = args.cache / f"{name}-{version}.zip"
            fetch_archive(url, archive, checksum, members, force=args.force)
            extract_faces(archive, members)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        log(str(exc))
        return 1

    log(f"Source faces ready in {args.sources}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
