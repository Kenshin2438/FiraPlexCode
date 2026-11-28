# Preview and desktop setup

## Web preview

[Build and package all variants](../README.md#build-locally), then serve the repository from its root:

```bash
uv run --locked python -m http.server --bind 127.0.0.1 8000
```

Open <http://127.0.0.1:8000/preview/> to switch variants, sizes, and ligatures. The page loads WOFF2 from `dist/web/` and reports any missing styles.

## Desktop setup

Extract a desktop ZIP or use the TTFs from `build/stage2/`. Install all four styles of the variant you want:

- **Linux:** Copy the TTFs to `~/.local/share/fonts/FiraPlexCode/` and run `fc-cache -f`.
- **macOS:** Open the TTFs in Font Book and install them.
- **Windows:** Right-click the TTFs and choose **Install**.

Set your editor or terminal to the installed family. For example, for Mono:

**VS Code** (`settings.json`)

```jsonc
{
  "editor.fontFamily": "'FiraPlexCode Nerd Font Mono', monospace",
  "editor.fontLigatures": true,
  "terminal.integrated.fontFamily": "'FiraPlexCode Nerd Font Mono'"
}
```

**Alacritty** (`alacritty.toml`)

```toml
[font.normal]
family = "FiraPlexCode Nerd Font Mono"
```

**WezTerm** (`wezterm.lua`)

```lua
config.font = wezterm.font("FiraPlexCode Nerd Font Mono")
```
