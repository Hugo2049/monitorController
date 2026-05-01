# monitorController

A GUI and TUI app to control your monitors on **Hyprland** (Arch Linux).
Change layouts, resolution, refresh rate, and scale — all without touching config files.

![HyprDisplay](https://img.shields.io/badge/Hyprland-Monitor%20Control-blue)
![Python](https://img.shields.io/badge/Python-3.x-green)
![GTK4](https://img.shields.io/badge/GTK-4%20%2B%20libadwaita-orange)
![License](https://img.shields.io/badge/License-GPL%20v2-yellow)

---

## Preview

<img width="1893" height="1011" alt="image" src="https://github.com/user-attachments/assets/d9852d1d-db59-4bc4-a89d-4b58315aeb80" />

---

## Features

- **Layout presets** — Dual Extended, Mirror, Laptop Only, External Only
- **Per-monitor settings** — resolution, refresh rate, and scale dropdowns
- **20-second confirmation** — apply changes and auto-revert if you don't confirm
- **Waybar restart** — automatically restarts Waybar after applying so it shows on all screens
- **Generic** — auto-detects any connected monitors, no hardcoded names
- **Safe** — confirmation dialog before disabling a screen
- **Two interfaces** — GTK4 GUI window and a terminal TUI

---

## Requirements

- Arch Linux with Hyprland
- Python 3
- GTK4 + libadwaita Python bindings (for GUI)
- Textual (for TUI)

Install dependencies:

```bash
sudo pacman -S python-gobject gtk4 libadwaita python-textual
```

---

## Installation

```bash
git clone https://github.com/Hugo2049/monitorController
cd monitorController
chmod +x install.sh
./install.sh
```

The install script will:
1. Check and offer to install dependencies
2. Copy the GUI app to `~/.local/bin/hyprdisplay`
3. Copy the TUI app to `~/.local/bin/hyprdisplay-tui`
4. Register a `.desktop` entry so it appears in your app launcher (wofi/rofi)

---

## Running

### GUI

```bash
hyprdisplay
```

Or search for **HyprDisplay** in your app launcher (wofi/rofi).

Bind it to a key in your Hyprland config:

```
bind = $mainMod SHIFT, M, exec, hyprdisplay
```

### TUI

```bash
hyprdisplay-tui
```

Runs inside any terminal. Useful over SSH or if you prefer staying in the terminal.

#### TUI Navigation

| Key | Action |
|-----|--------|
| `Tab` | Move to next element |
| `Shift+Tab` | Move to previous element |
| `Enter` / `Space` | Open a dropdown / confirm selection |
| `↑` `↓` | Move inside a dropdown |
| `Escape` | Close a dropdown |
| `r` | Refresh monitors |
| `q` | Quit |
| Mouse scroll | Scroll through the UI |

---

## Development

Since both apps are single Python files, you can symlink them for instant live edits:

```bash
ln -sf ~/path/to/repo/hyprdisplay.py ~/.local/bin/hyprdisplay
ln -sf ~/path/to/repo/hyprdisplay_tui.py ~/.local/bin/hyprdisplay-tui
```

Any save is immediately live — no reinstall needed.

---

## How it works

The app reads your monitor state via `hyprctl monitors all -j` and applies
changes using `hyprctl keyword monitor`. Changes are session-only and do not
modify your `hyprland.conf` — on next boot Hyprland reloads its config as normal.

Monitors are auto-classified as internal (`eDP-*`, `DSI-*`, `LVDS-*`) or
external, so presets work correctly on any hardware.

---

## Built with

- [Hyprland](https://hyprland.org/) — Wayland compositor
- [JaKooLit's dotfiles](https://github.com/JaKooLit/Hyprland-Dots) — the Hyprland setup this was built and tested on
- [Claude](https://claude.ai) by Anthropic — AI assistance throughout development
- GTK4 + libadwaita — native Linux GUI
- [Textual](https://github.com/Textualize/textual) — terminal TUI framework

---

## License

This project is licensed under the **GNU General Public License v2.0**.
See the [LICENSE](LICENSE) file for details.
