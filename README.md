# FiraPlexCode

FiraPlexCode combines Fira Code Nerd Font with IBM Plex Mono italics. All four styles have programming ligatures and Nerd Font icons.

![FiraPlexCode sample](docs/images/firaplexcode-sample.png)

| Font family | Use |
| --- | --- |
| `FiraPlexCode Nerd Font` | Editors; icons can extend beyond one cell |
| `FiraPlexCode Nerd Font Mono` | Terminals; icons fit in one cell |
| `FiraPlexCode Nerd Font Propo` | Proportional upright icons; italic icons stay single-cell |

## Desktop

Download a desktop ZIP from [Releases], install its four TTFs, and select the family in your editor or terminal. See [installation and editor settings](preview/README.md#desktop-setup).

## Web

Get a `*-web-<version>.zip` from [Releases] or [build it locally](#build-locally). Serve `fonts.css` and its WOFF2 files from the same directory, with `LICENSES.md` and `licenses/` alongside them. For the Mono package:

```html
<link rel="stylesheet" href="/fonts/firaplexcode/fonts.css">
<style>
  pre, code {
    font-family: "FiraPlexCode Nerd Font Mono", ui-monospace, monospace;
  }
</style>
```

The WOFF2 files are not subsetted: they include the same glyphs and ligatures as the TTFs. If you serve them from another origin, configure CORS on the font host.

## Build locally

Install [uv](https://docs.astral.sh/uv/) and FontForge with Python bindings: `brew install fontforge` (macOS) or `sudo apt install fontforge python3-fontforge` (Debian/Ubuntu). From the repository root:

```bash
uv sync --locked
mkdir -p tools
curl -fL -o tools/FontPatcher.zip \
  https://github.com/ryanoasis/nerd-fonts/releases/download/v3.4.0/FontPatcher.zip
unzip -q tools/FontPatcher.zip -d tools/font-patcher

uv run --locked python scripts/fetch_sources.py
uv run --locked python scripts/build_firaplex.py
uv run --locked python scripts/patch_italics.py
uv run --locked python scripts/verify.py
uv run --locked python scripts/package.py
```

- **Outputs:** `dist/` contains per-variant desktop and web ZIPs, plus combined ZIPs when building all variants. Ready-to-serve files are in `dist/web/<SuffixCompact>/`.
- **Single variant:** Append `--variant standard`, `--variant mono`, or `--variant propo` to each command after `fetch_sources.py`.
- **Downloads:** Source archives are checked against `config.json`. If GitHub is unreachable for `fetch_sources.py`, set `GH_MIRROR` to a trusted mirror; hashes are still checked for pinned versions.

## Development

See [local preview](preview/README.md#web-preview) to try the packaged WOFF2. GitHub Actions builds and verifies the fonts; `v*` tags publish the ZIPs to [Releases].

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m unittest discover -s tests
```

To regenerate the sample image after building, run `uv run --locked python scripts/render_sample_image.py`.

## Licenses

The build scripts are MIT-licensed. The generated fonts are distributed under SIL OFL 1.1 with notices for their upstream icon sets; see [LICENSES.md](LICENSES.md).

[Releases]: https://github.com/Kenshin2438/FiraPlexCode/releases
