# monitorController

A simple GUI app to control your monitors on **Hyprland** (Arch Linux).
Change layouts, resolution, refresh rate, and scale — all without touching config files.

![HyprDisplay](https://img.shields.io/badge/Hyprland-Monitor%20Control-blue)
![Python](https://img.shields.io/badge/Python-3.x-green)
![GTK4](https://img.shields.io/badge/GTK-4%20%2B%20libadwaita-orange)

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

---

## Requirements

- Arch Linux with Hyprland
- Python 3
- GTK4 + libadwaita Python bindings

Install dependencies:

```bash
sudo pacman -S python-gobject gtk4 libadwaita
```

---

## Installation

```bash
git clone https://github.com/Hugo2049/monitorController
cd hyprdisplay
chmod +x install.sh
./install.sh
```

The install script will:
1. Check and offer to install dependencies
2. Copy the app to `~/.local/bin/hyprdisplay`
3. Register a `.desktop` entry so it appears in your app launcher (wofi/rofi)

---

## Running

From terminal:

```bash
hyprdisplay
```

From your app launcher (wofi/rofi): search for **HyprDisplay**

Or bind it to a key in your Hyprland config:

```
bind = $mainMod SHIFT, M, exec, hyprdisplay
```

---

## Development

Since it's a single Python file, you can symlink it for instant live edits:

```bash
ln -sf ~/path/to/repo/hyprdisplay.py ~/.local/bin/hyprdisplay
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

---

## License

MIT — do whatever you want with it.
