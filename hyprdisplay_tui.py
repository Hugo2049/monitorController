#!/usr/bin/env python3
"""
HyprDisplay TUI — Terminal monitor control for Hyprland
Requires: pip install textual  (or: pacman -S python-textual)
"""

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, ScrollableContainer, Vertical
from textual.reactive import reactive
from textual.widgets import (
    Button, Footer, Header, Label, RadioButton,
    RadioSet, Rule, Select, Static, Switch,
)
from textual import on, work
import subprocess, json, sys

# ──────────────────────────────────────────────────────────────────────────────
# ASCII banner
# ──────────────────────────────────────────────────────────────────────────────

BANNER = """\
 _   _                  ____  _           _
| | | |_   _ _ __  _ __| __ )(_)___ _ __ | | __ _ _   _
| |_| | | | | '_ \\| '__|  _ \\| / __| '_ \\| |/ _` | | | |
|  _  | |_| | |_) | |  | |_) | \\__ \\ |_) | | (_| | |_| |
|_| |_|\\__, | .__/|_|  |____/|_|___/ .__/|_|\\__,_|\\__, |
       |___/|_|                    |_|             |___/
              Monitor Control for Hyprland\
"""

# ──────────────────────────────────────────────────────────────────────────────
# Hyprland helpers  (same as GUI version)
# ──────────────────────────────────────────────────────────────────────────────

def hyprctl(*args):
    return subprocess.run(['hyprctl', *args], capture_output=True, text=True)

def get_monitors():
    try:
        return json.loads(hyprctl('monitors', 'all', '-j').stdout)
    except Exception as e:
        print(f"[HyprDisplay] {e}", file=sys.stderr)
        return []

def apply_monitor_cmd(cfg: str) -> bool:
    r = hyprctl('keyword', 'monitor', cfg)
    return r.returncode == 0

def is_internal(m):
    return m.get('name', '').startswith(('eDP', 'DSI', 'LVDS', 'DPI'))

def get_internal(monitors):
    return next((m for m in monitors if is_internal(m)), None)

def get_externals(monitors):
    return [m for m in monitors if not is_internal(m)]

def detect_preset(monitors):
    internal  = get_internal(monitors)
    externals = get_externals(monitors)
    if not internal or not externals:
        return None
    int_on   = not internal.get('disabled', False)
    ext_on   = any(not e.get('disabled', False) for e in externals)
    mirrored = any(e.get('mirrorOf', 'none') not in ('none', None, '') for e in externals)
    if int_on and mirrored:   return 'mirror'
    if int_on and not ext_on: return 'laptop'
    if not int_on and ext_on: return 'external'
    if int_on and ext_on:     return 'dual'
    return None

SCALE_OPTIONS = ['0.5', '0.75', '1.0', '1.25', '1.5', '1.75', '2.0', '2.5', '3.0']

PRESETS = [
    ('dual',     '⊞  Dual Extended',          'Both monitors side by side'),
    ('mirror',   '◫  Mirror',                  'Same image on both screens'),
    ('laptop',   '💻  Laptop / Internal Only', 'Disable external monitor(s)'),
    ('external', '🖥  External Only',           'Disable internal screen'),
]

def build_commands(preset, monitors, card_values: dict) -> list[str]:
    """card_values: {name: (res, hz, scale)}"""
    internal  = get_internal(monitors)
    externals = get_externals(monitors)
    cmds, pos_x = [], 0

    def vals(m):
        return card_values.get(m['name'], (
            f"{m['width']}x{m['height']}", f"{m['refreshRate']:.2f}", str(m['scale'])
        ))

    def advance(res, scale):
        nonlocal pos_x
        try: pos_x += int(int(res.split('x')[0]) / float(scale))
        except: pos_x += 1920

    if preset == 'dual':
        for m in ([internal] if internal else []) + externals:
            res, hz, scale = vals(m)
            cmds.append(f"{m['name']},{res}@{hz},{pos_x}x0,{scale}")
            advance(res, scale)

    elif preset == 'mirror':
        primary = internal or (externals[0] if externals else None)
        if primary:
            res, hz, scale = vals(primary)
            cmds.append(f"{primary['name']},{res}@{hz},0x0,{scale}")
            for ext in (externals if primary == internal else externals[1:]):
                er, eh, es = vals(ext)
                cmds.append(f"{ext['name']},{er}@{eh},0x0,{es},mirror,{primary['name']}")

    elif preset == 'laptop':
        if internal:
            res, hz, scale = vals(internal)
            cmds.append(f"{internal['name']},{res}@{hz},0x0,{scale}")
        for ext in externals:
            cmds.append(f"{ext['name']},disable")

    elif preset == 'external':
        if internal: cmds.append(f"{internal['name']},disable")
        for ext in externals:
            res, hz, scale = vals(ext)
            cmds.append(f"{ext['name']},{res}@{hz},{pos_x}x0,{scale}")
            advance(res, scale)

    else:  # custom — recalculate positions
        for m in sorted(monitors, key=lambda m: m['x']):
            res, hz, scale = vals(m)
            cmds.append(f"{m['name']},{res}@{hz},{pos_x}x0,{scale}")
            advance(res, scale)

    return cmds

def build_revert(monitors) -> list[str]:
    cmds = []
    for m in monitors:
        name = m['name']
        if m.get('disabled'):
            cmds.append(f"{name},disable")
        elif m.get('mirrorOf') and m['mirrorOf'] not in ('none', None, ''):
            cmds.append(f"{name},{m['width']}x{m['height']}@{m['refreshRate']:.2f},0x0,{m['scale']},mirror,{m['mirrorOf']}")
        else:
            cmds.append(f"{name},{m['width']}x{m['height']}@{m['refreshRate']:.2f},{m['x']}x{m['y']},{m['scale']}")
    return cmds

# ──────────────────────────────────────────────────────────────────────────────
# TUI App
# ──────────────────────────────────────────────────────────────────────────────

class MonitorCard(Static):
    """A self-contained widget for one monitor's settings."""

    def __init__(self, monitor_data: dict):
        super().__init__()
        self.monitor = monitor_data
        self._modes: list[tuple[str, str]] = []
        self._parse_modes()

    def _parse_modes(self):
        for mode in self.monitor.get('availableModes', []):
            clean = mode.replace('Hz', '')
            parts = clean.split('@')
            if len(parts) == 2:
                self._modes.append((parts[0].strip(), parts[1].strip()))

    def compose(self) -> ComposeResult:
        m    = self.monitor
        name = m['name']
        desc = m.get('description', name)
        icon = "💻" if is_internal(m) else "🖥"
        badge = f"{m['width']}x{m['height']} @ {m['refreshRate']:.0f}Hz"

        unique_res  = list(dict.fromkeys(r for r, _ in self._modes))
        current_res = f"{m['width']}x{m['height']}"
        current_hz  = f"{m['refreshRate']:.2f}"

        res_opts   = [(r, r) for r in unique_res]
        hz_for_res = [hz for r, hz in self._modes if r == current_res]
        hz_opts    = [(f"{float(hz):.0f} Hz", hz) for hz in hz_for_res]
        scale_opts = [(f"{s}×", s) for s in SCALE_OPTIONS]
        best_scale = min(SCALE_OPTIONS, key=lambda s: abs(float(s) - m['scale']))

        with Container(classes="monitor-card"):
            yield Label(
                f"{icon}  [bold]{name}[/bold]   [dim]{desc}   {badge}[/dim]",
                classes="monitor-title", markup=True
            )
            with Horizontal(classes="field-row"):
                yield Label("Resolution",   classes="field-label")
                yield Select(res_opts,   value=current_res,  id=f"res-{name}")
            with Horizontal(classes="field-row"):
                yield Label("Refresh Rate", classes="field-label")
                yield Select(hz_opts,   value=current_hz,   id=f"hz-{name}")
            with Horizontal(classes="field-row"):
                yield Label("Scale",        classes="field-label")
                yield Select(scale_opts, value=best_scale,   id=f"scale-{name}")


class HyprDisplayTUI(App):

    CSS = """
    Screen { background: $surface; }

    #banner {
        color: $accent;
        text-align: center;
        padding: 1 2 0 2;
    }

    .section-label {
        color: $text-muted;
        text-style: bold;
        margin: 1 1 0 1;
        padding: 0 1;
    }

    RadioSet {
        border: round $border;
        margin: 0 1 1 1;
        padding: 0 1;
        height: auto;
    }

    .monitor-card {
        border: round $primary;
        margin: 0 1 1 1;
        padding: 0 1 1 1;
        height: auto;
    }

    .monitor-title {
        text-style: bold;
        color: $text;
        padding: 0 0 1 0;
    }

    .field-row {
        height: 3;
        margin-bottom: 0;
    }

    .field-label {
        width: 16;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }

    Select {
        width: 1fr;
    }

    .options-card {
        border: round $border;
        margin: 0 1 1 1;
        padding: 0 1 1 1;
        height: auto;
    }

    .waybar-row {
        height: 3;
        align: left middle;
    }

    .waybar-label {
        width: 1fr;
    }

    #apply-btn {
        margin: 1 4;
        min-width: 22;
        align-horizontal: center;
    }

    #status {
        text-align: center;
        height: 1;
        margin-bottom: 1;
        color: $success;
    }

    #countdown {
        text-align: center;
        height: 1;
        color: $warning;
    }

    .confirm-bar {
        height: 3;
        align: center middle;
        background: $surface-darken-1;
        display: none;
    }

    .confirm-bar.visible {
        display: block;
    }

    .confirm-btn {
        margin: 0 1;
    }
    """

    BINDINGS = [
        Binding("q", "quit",    "Quit"),
        Binding("r", "refresh", "Refresh"),
    ]

    selected_preset: reactive[str | None] = reactive(None)
    countdown:       reactive[int]        = reactive(0)
    status_msg:      reactive[str]        = reactive("")
    confirming:      reactive[bool]       = reactive(False)

    def __init__(self):
        super().__init__()
        self.monitors    = get_monitors()
        self.revert_cmds = []
        self._timer      = None
        self._waybar_on  = True

    # ── Compose ────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        with ScrollableContainer():
            # Banner
            yield Static(BANNER, id="banner")
            yield Rule()

            # Presets
            has_multi = get_internal(self.monitors) and get_externals(self.monitors)
            if has_multi:
                yield Static("  DISPLAY LAYOUT", classes="section-label")
                current = detect_preset(self.monitors)
                self.selected_preset = current
                with RadioSet(id="presets"):
                    for key, label, _ in PRESETS:
                        yield RadioButton(label, value=(key == current), id=f"rb-{key}")

            # Monitor cards
            yield Static("  MONITOR SETTINGS", classes="section-label")
            for m in self.monitors:
                yield MonitorCard(m)

            # Options
            yield Static("  OPTIONS", classes="section-label")
            with Container(classes="options-card"):
                with Horizontal(classes="waybar-row"):
                    yield Label("Restart Waybar on apply", classes="waybar-label")
                    yield Switch(value=True, id="waybar-switch")

            # Apply
            yield Button("Apply Changes", variant="success", id="apply-btn")
            yield Static("", id="status")

            # Confirmation bar
            with Horizontal(classes="confirm-bar", id="confirm-bar"):
                yield Static("", id="countdown")
                yield Button("Keep Changes", variant="success",  id="btn-keep",   classes="confirm-btn")
                yield Button("Revert",       variant="warning",  id="btn-revert", classes="confirm-btn")

        yield Footer()



    # ── Event handlers ─────────────────────────────────────────────

    @on(RadioSet.Changed, "#presets")
    def on_preset_changed(self, event: RadioSet.Changed) -> None:
        rb_id = event.pressed.id or ""
        self.selected_preset = rb_id.replace("rb-", "") if rb_id.startswith("rb-") else None

    @on(Select.Changed)
    def on_select_changed(self, event: Select.Changed) -> None:
        widget_id = event.select.id or ""
        if not widget_id.startswith("res-"):
            return
        name = widget_id[4:]  # strip "res-"
        new_res = event.value
        # Update Hz options for this monitor
        m = next((m for m in self.monitors if m['name'] == name), None)
        if not m:
            return
        modes = []
        for mode in m.get('availableModes', []):
            clean = mode.replace('Hz', '')
            parts = clean.split('@')
            if len(parts) == 2:
                modes.append((parts[0].strip(), parts[1].strip()))
        hz_list = [hz for r, hz in modes if r == new_res]
        hz_opts = [(f"{float(hz):.0f} Hz", hz) for hz in hz_list]
        try:
            hz_sel = self.query_one(f"#hz-{name}", Select)
            hz_sel.set_options(hz_opts)
        except Exception:
            pass

    @on(Switch.Changed, "#waybar-switch")
    def on_waybar_toggle(self, event: Switch.Changed) -> None:
        self._waybar_on = event.value

    @on(Button.Pressed, "#apply-btn")
    def on_apply(self) -> None:
        self._do_apply()

    @on(Button.Pressed, "#btn-keep")
    def on_keep(self) -> None:
        self._resolve_countdown(keep=True)

    @on(Button.Pressed, "#btn-revert")
    def on_revert(self) -> None:
        self._resolve_countdown(keep=False)

    # ── Apply logic ────────────────────────────────────────────────

    def _get_card_values(self) -> dict:
        values = {}
        for m in self.monitors:
            name = m['name']
            try:
                res   = self.query_one(f"#res-{name}",   Select).value
                hz    = self.query_one(f"#hz-{name}",    Select).value
                scale = self.query_one(f"#scale-{name}", Select).value
                if res and hz and scale:
                    values[name] = (str(res), str(hz), str(scale))
            except Exception:
                pass
        return values

    def _do_apply(self) -> None:
        self.revert_cmds = build_revert(self.monitors)
        card_values      = self._get_card_values()
        cmds             = build_commands(self.selected_preset, self.monitors, card_values)

        self.set_status("Applying…")
        errors = sum(0 if apply_monitor_cmd(c) else 1 for c in cmds)

        if errors > 0:
            self.set_status(f"⚠  {errors} command(s) failed", error=True)
            return

        if self._waybar_on:
            self._restart_waybar()

        self._start_countdown()

    def _restart_waybar(self) -> None:
        subprocess.run(['pkill', 'waybar'], capture_output=True)
        self.set_timer(2.5, self._launch_waybar)

    def _launch_waybar(self) -> None:
        subprocess.Popen(['waybar'], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    # ── Countdown ──────────────────────────────────────────────────

    def _start_countdown(self, seconds: int = 20) -> None:
        self.countdown  = seconds
        self.confirming = True
        bar = self.query_one("#confirm-bar")
        bar.add_class("visible")
        self._update_countdown_label()
        self._timer = self.set_interval(1, self._tick)

    def _tick(self) -> None:
        self.countdown -= 1
        self._update_countdown_label()
        if self.countdown <= 0:
            self._resolve_countdown(keep=False)

    def _update_countdown_label(self) -> None:
        s = self.countdown
        try:
            self.query_one("#countdown", Static).update(
                f"Reverting in {s} second{'s' if s != 1 else ''}…"
            )
        except Exception:
            pass

    def _resolve_countdown(self, keep: bool) -> None:
        if not self.confirming:
            return
        self.confirming = False
        if self._timer:
            self._timer.stop()
            self._timer = None
        bar = self.query_one("#confirm-bar")
        bar.remove_class("visible")

        if keep:
            self.monitors = get_monitors()
            self.set_status("✓  Changes kept")
        else:
            self.set_status("↩  Reverting…")
            for cmd in self.revert_cmds:
                apply_monitor_cmd(cmd)
            self.monitors = get_monitors()
            if self._waybar_on:
                self._restart_waybar()
            self.set_status("↩  Reverted to previous settings")

    # ── Actions ────────────────────────────────────────────────────

    def action_refresh(self) -> None:
        self.monitors        = get_monitors()
        self.selected_preset = detect_preset(self.monitors)
        self.refresh()
        # Rebuild the whole screen
        self.set_status("Monitors refreshed")

    def action_quit(self) -> None:
        self.exit()

    # ── Status ─────────────────────────────────────────────────────

    def set_status(self, msg: str, error: bool = False) -> None:
        try:
            lbl = self.query_one("#status", Static)
            color = "red" if error else "green"
            lbl.update(f"[{color}]{msg}[/{color}]")
        except Exception:
            pass


# ──────────────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    if '--help' in sys.argv or '-h' in sys.argv:
        print("HyprDisplay TUI — Monitor control for Hyprland")
        print("Usage: hyprdisplay-tui")
        print("\nKeys:")
        print("  r        Refresh monitors")
        print("  q        Quit")
        sys.exit(0)

    try:
        import textual
    except ImportError:
        print("Error: 'textual' not installed.")
        print("Install with:  pip install textual --break-system-packages")
        print("           or: sudo pacman -S python-textual")
        sys.exit(1)

    HyprDisplayTUI().run()
