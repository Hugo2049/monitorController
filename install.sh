#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  HyprDisplay — install script
#  Installs the app to ~/.local/bin and registers the .desktop entry
# ─────────────────────────────────────────────────────────────────────────────

set -e

BOLD='\033[1m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m'

info()    { echo -e "${BOLD}→${NC} $*"; }
success() { echo -e "${GREEN}✓${NC} $*"; }
warn()    { echo -e "${YELLOW}!${NC} $*"; }
error()   { echo -e "${RED}✗${NC} $*"; exit 1; }

echo ""
echo -e "${BOLD}HyprDisplay Installer${NC}"
echo "───────────────────────────────"
echo ""

# ── 1. Dependencies ───────────────────────────────────────────────────────────
info "Checking dependencies..."

MISSING=()
python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')" 2>/dev/null || MISSING+=("python-gobject gtk4 libadwaita")
python3 -c "import textual" 2>/dev/null || MISSING+=("python-textual")

if [[ ${#MISSING[@]} -gt 0 ]]; then
    warn "Missing dependencies: ${MISSING[*]}"
    echo ""
    echo "Install with:"
    echo "  sudo pacman -S --needed python-gobject gtk4 libadwaita python-textual"
    echo ""
    read -rp "Install now? [Y/n] " ans
    if [[ "${ans,,}" != "n" ]]; then
        sudo pacman -S --needed python-gobject gtk4 libadwaita python-textual
    else
        error "Dependencies required. Aborting."
    fi
else
    success "Dependencies found."
fi

# ── 2. Directories ────────────────────────────────────────────────────────────
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
mkdir -p "$BIN_DIR" "$APP_DIR"

# ── 3. Install script ─────────────────────────────────────────────────────────
SCRIPT_SRC="$(dirname "$0")/hyprdisplay.py"
SCRIPT_DST="$BIN_DIR/hyprdisplay"

# GUI app — skip copy if already a symlink (dev mode)
info "Installing GUI app to $SCRIPT_DST..."
if [[ -L "$SCRIPT_DST" ]]; then
    warn "GUI already installed as symlink — skipping copy."
else
    cp "$(dirname "$0")/hyprdisplay.py" "$SCRIPT_DST"
    chmod +x "$SCRIPT_DST"
fi
success "GUI app ready."

# TUI app
TUI_SRC="$(dirname "$0")/hyprdisplay_tui.py"
TUI_DST="$BIN_DIR/hyprdisplay-tui"
if [[ -f "$TUI_SRC" ]]; then
    info "Installing TUI app to $TUI_DST..."
    cp -f "$TUI_SRC" "$TUI_DST"
    chmod +x "$TUI_DST"
    success "TUI app installed."
fi

# ── 4. Desktop entry ──────────────────────────────────────────────────────────
info "Installing .desktop entry..."
cp "$(dirname "$0")/hyprdisplay.desktop" "$APP_DIR/hyprdisplay.desktop"
# Patch Exec= to use full path so rofi/wofi can find it regardless of PATH
sed -i "s|Exec=hyprdisplay|Exec=$BIN_DIR/hyprdisplay|" "$APP_DIR/hyprdisplay.desktop"
update-desktop-database "$APP_DIR" 2>/dev/null || true
success ".desktop entry installed."

# ── 5. PATH check ─────────────────────────────────────────────────────────────
if ! echo "$PATH" | grep -q "$BIN_DIR"; then
    warn "$BIN_DIR is not in your PATH."
    echo ""
    echo "Add this to your ~/.bashrc or ~/.zshrc:"
    echo '  export PATH="$HOME/.local/bin:$PATH"'
    echo ""
fi

echo ""
echo -e "${GREEN}${BOLD}Done!${NC} Run HyprDisplay with:"
echo ""
echo "  hyprdisplay         (GUI — GTK4 window)"
echo "  hyprdisplay-tui     (TUI — runs in terminal)"
echo ""
echo "Or search for 'HyprDisplay' in your app launcher (wofi/rofi)."
echo ""
