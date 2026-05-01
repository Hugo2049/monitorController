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

if ! python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')" 2>/dev/null; then
    warn "Missing Python GTK4 / libadwaita bindings."
    echo ""
    echo "Install with:"
    echo "  sudo pacman -S python-gobject gtk4 libadwaita"
    echo ""
    read -rp "Install now? [Y/n] " ans
    if [[ "${ans,,}" != "n" ]]; then
        sudo pacman -S --needed python-gobject gtk4 libadwaita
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

info "Installing to $SCRIPT_DST..."
cp "$SCRIPT_SRC" "$SCRIPT_DST"
chmod +x "$SCRIPT_DST"
success "Script installed."

# ── 4. Desktop entry ──────────────────────────────────────────────────────────
info "Installing .desktop entry..."
cp "$(dirname "$0")/hyprdisplay.desktop" "$APP_DIR/hyprdisplay.desktop"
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
echo "  hyprdisplay"
echo ""
echo "Or search for 'HyprDisplay' in your app launcher (wofi/rofi)."
echo ""
