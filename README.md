# FiraPlexCode

FiraPlexCode pairs Fira Code Nerd Font’s upright faces with IBM Plex Mono’s true italics. All four faces—Regular, Bold, Italic, and Bold Italic—include Fira Code’s programming ligatures and Nerd Font icons.

![FiraPlexCode sample](docs/images/firaplexcode-sample.png)

| Font family | Best for |
| --- | --- |
| `FiraPlexCode Nerd Font` | Code editors; icons can extend past one character cell |
| `FiraPlexCode Nerd Font Mono` | Terminals; icons fit in a single cell |
| `FiraPlexCode Nerd Font Propo` | Interfaces with proportional icons in the upright faces; italic icons still use single-cell widths |

## Desktop

Download a variant ZIP from [Releases](https://github.com/Kenshin2438/FiraPlexCode/releases), install all four `.ttf` files, and select the family name above in your editor or terminal. See [preview/README.md](preview/README.md) for configuration examples.

## Web

Download a `*-web-<version>.zip` from [Releases](https://github.com/Kenshin2438/FiraPlexCode/releases), or build it locally. Upload `fonts.css` and its `.woff2` files to the same directory on your site, and keep `LICENSES.md` and `licenses/` with them. For example, using the Mono ZIP:

```html
<link rel="stylesheet" href="/fonts/firaplexcode/fonts.css">
<style>
  pre, code, kbd, samp {
    font-family: "FiraPlexCode Nerd Font Mono", ui-monospace, monospace;
  }
</style>
```

The stylesheet declares both weights (400 and 700) in normal and italic styles. WOFF2 retains the same glyphs, ligatures, and Nerd Font icons as the desktop TTFs; these are full fonts, not subsets. Choose one variant unless your site needs several. When serving fonts from a different origin, allow cross-origin requests for the font files.

## Build locally

Install [uv](https://docs.astral.sh/uv/) and FontForge with Python bindings (`brew install fontforge` on macOS, or `sudo apt install fontforge python3-fontforge` on Debian/Ubuntu). Then run these commands from the repository root:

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

- `fetch_sources.py` verifies the pinned upstream archives against hashes in `config.json`. If GitHub is unreachable, set `GH_MIRROR` to a mirror you trust; pinned downloads still have to match the same hashes.
- Stage 1 normalizes the Plex italics to Fira Code’s metrics, drops hinting tied to the old units per em, and grafts the matching Fira Code `calt` lookups. Stage 2 adds icons to the italic faces and stamps the final family and style metadata on all four faces.
- To build just one variant, pass `--variant standard`, `--variant mono`, or `--variant propo` to each of the four commands after `fetch_sources.py`.
- `dist/` contains separate desktop and web ZIPs for each built variant. A full build adds `FiraPlexCode-all-<version>.zip` and `FiraPlexCode-all-web-<version>.zip`. Loose WOFF2 and CSS are in `dist/web/<SuffixCompact>/`.

## Preview and checks

After packaging all variants, run `uv run --locked python -m http.server 8000` and open <http://localhost:8000/preview/>. The preview uses the packaged WOFF2 files directly. To regenerate the image above, run `uv run --locked python scripts/render_sample_image.py`.

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m unittest discover -s tests
```

## Licenses

The build scripts are MIT-licensed. The generated fonts are distributed under SIL OFL 1.1 with notices for their upstream icon sets; see [LICENSES.md](LICENSES.md).
