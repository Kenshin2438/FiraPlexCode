# Preview and desktop setup

## Web preview

[Build and package all variants](../README.md#build-locally), then serve the repository from its root:

```bash
uv run --locked python -m http.server --bind 127.0.0.1 8000
```

Open <http://127.0.0.1:8000/preview/> to compare weights and variants or check for missing web fonts.

## Desktop setup

Install your variant’s TTFs from a desktop ZIP or `build/stage2/`:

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
