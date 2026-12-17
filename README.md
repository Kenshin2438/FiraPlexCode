# FiraPlexCode

Fira Code with IBM Plex Mono italics. All four styles include programming ligatures and Nerd Font icons.

**[Download fonts][Releases]** · [Editor settings](preview/README.md#desktop-setup) · [Build locally](#build-locally)

![FiraPlexCode sample](docs/images/firaplexcode-sample.png)

| Variant | Font family | Icon spacing |
| --- | --- | --- |
| `standard` | `FiraPlexCode Nerd Font` | May exceed one cell (editors) |
| `mono` | `FiraPlexCode Nerd Font Mono` | Always one cell (terminals) |
| `propo` | `FiraPlexCode Nerd Font Propo` | Proportional upright, single-cell italic |

## Desktop

Install the four TTFs for your variant, then select the family in your editor or terminal.

## Web

Serve the contents of `*-web-<version>.zip`, including licenses, at `/fonts/firaplexcode/`. For Mono:

```html
<link rel="stylesheet" href="/fonts/firaplexcode/fonts.css">
<style>
  pre, code { font-family: "FiraPlexCode Nerd Font Mono", ui-monospace, monospace; }
</style>
```

WOFF2 files retain all glyphs and ligatures. Enable CORS for cross-origin hosting.

## Build locally

Install [uv](https://docs.astral.sh/uv/) and FontForge with Python bindings:

- macOS: `brew install fontforge`
- Debian/Ubuntu: `sudo apt install fontforge python3-fontforge`

From the repository root:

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

- **Output:** ZIPs in `dist/` and [web preview](preview/README.md#web-preview) files in `dist/web/`. Building all variants also produces combined ZIPs.
- **One variant:** Add `--variant mono` (or `standard`, `propo`) to the last four commands.
- **Mirror:** `fetch_sources.py` honors `GH_MIRROR` and checks pinned hashes in `config.json`. The FontPatcher download is separate.

## Development

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m unittest discover -s tests
```

Refresh the sample after building: `uv run --locked python scripts/render_sample_image.py`.

## Licenses

Build scripts: MIT. Fonts: SIL OFL 1.1. See [LICENSES.md](LICENSES.md) for icon licenses and attribution.

[Releases]: https://github.com/Kenshin2438/FiraPlexCode/releases
