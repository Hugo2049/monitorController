#!/usr/bin/env python3
"""
HyprDisplay — Monitor control app for Hyprland
Generic: works with any monitors, auto-detected via hyprctl.
"""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, GLib, Pango
import subprocess
import json
import sys


# ──────────────────────────────────────────────────────────────────────────────
# Hyprland helpers
# ──────────────────────────────────────────────────────────────────────────────

def hyprctl(*args):
    return subprocess.run(['hyprctl', *args], capture_output=True, text=True)


def get_monitors():
    try:
        # 'all' includes disabled/inactive monitors too
        r = hyprctl('monitors', 'all', '-j')
        return json.loads(r.stdout)
    except Exception as e:
        print(f"[HyprDisplay] {e}", file=sys.stderr)
        return []


def apply_monitor_cmd(cfg: str) -> bool:
    r = hyprctl('keyword', 'monitor', cfg)
    print(f"  hyprctl keyword monitor \"{cfg}\"  rc={r.returncode} out={r.stdout.strip()!r}", flush=True)
    return r.returncode == 0


# ──────────────────────────────────────────────────────────────────────────────
# Monitor classification
# ──────────────────────────────────────────────────────────────────────────────

def is_internal(monitor):
    """True if this looks like a built-in laptop/tablet screen."""
    name = monitor.get('name', '')
    return name.startswith(('eDP', 'DSI', 'LVDS', 'DPI'))


def get_internal(monitors):
    return next((m for m in monitors if is_internal(m)), None)


def get_externals(monitors):
    return [m for m in monitors if not is_internal(m)]


def detect_current_preset(monitors):
    internal  = get_internal(monitors)
    externals = get_externals(monitors)

    if not internal or not externals:
        return None   # single monitor — no preset applies

    int_on  = not internal.get('disabled', False)
    ext_on  = any(not e.get('disabled', False) for e in externals)
    mirrored = any(
        e.get('mirrorOf', 'none') not in ('none', None, '')
        for e in externals
    )

    if int_on and mirrored:  return 'mirror'
    if int_on and not ext_on: return 'laptop'
    if not int_on and ext_on: return 'external'
    if int_on and ext_on:     return 'dual'
    return None


PRESETS = [
    ('dual',     '⊞  Dual Extended', 'Both monitors side by side'),
    ('mirror',   '◫  Mirror',         'Same image on both screens'),
    ('laptop',   '💻  Laptop / Internal Only', 'Disable external monitor(s)'),
    ('external', '🖥  External Only',  'Disable internal screen'),
]


def build_commands(preset, monitors, cards):
    """
    Build hyprctl monitor commands from a preset + UI card values.
    Works with any number/combination of monitors.
    """
    internal  = get_internal(monitors)
    externals = get_externals(monitors)
    cmds      = []
    pos_x     = 0  # running left→right offset

    def card_values(m):
        card = cards.get(m['name'])
        res   = card.get_res()   if card else f"{m['width']}x{m['height']}"
        hz    = card.get_hz()    if card else f"{m['refreshRate']:.2f}"
        scale = card.get_scale() if card else str(m['scale'])
        return res, hz, scale

    if preset == 'dual':
        # Internal first (left), then externals (right)
        ordered = ([internal] if internal else []) + externals
        for m in ordered:
            res, hz, scale = card_values(m)
            cmds.append(f"{m['name']},{res}@{hz},{pos_x}x0,{scale}")
            try:
                pos_x += int(int(res.split('x')[0]) / float(scale))
            except (ValueError, ZeroDivisionError):
                pos_x += 1920

    elif preset == 'mirror':
        # Internal is primary; each external mirrors it
        if internal:
            res, hz, scale = card_values(internal)
            cmds.append(f"{internal['name']},{res}@{hz},0x0,{scale}")
            for ext in externals:
                er, eh, es = card_values(ext)
                cmds.append(f"{ext['name']},{er}@{eh},0x0,{es},mirror,{internal['name']}")
        else:
            # No internal — mirror first external onto the rest
            primary = externals[0]
            res, hz, scale = card_values(primary)
            cmds.append(f"{primary['name']},{res}@{hz},0x0,{scale}")
            for ext in externals[1:]:
                er, eh, es = card_values(ext)
                cmds.append(f"{ext['name']},{er}@{eh},0x0,{es},mirror,{primary['name']}")

    elif preset == 'laptop':
        if internal:
            res, hz, scale = card_values(internal)
            cmds.append(f"{internal['name']},{res}@{hz},0x0,{scale}")
        for ext in externals:
            cmds.append(f"{ext['name']},disable")

    elif preset == 'external':
        if internal:
            cmds.append(f"{internal['name']},disable")
        for ext in externals:
            res, hz, scale = card_values(ext)
            cmds.append(f"{ext['name']},{res}@{hz},{pos_x}x0,{scale}")
            try:
                pos_x += int(int(res.split('x')[0]) / float(scale))
            except (ValueError, ZeroDivisionError):
                pos_x += 1920

    else:
        # No preset — recalculate positions to avoid overlaps after scale changes
        sorted_mons = sorted(monitors, key=lambda m: m['x'])
        for m in sorted_mons:
            card = cards.get(m['name'])
            if not card:
                continue
            res, hz, scale = card_values(m)
            cmds.append(f"{m['name']},{res}@{hz},{pos_x}x0,{scale}")
            try:
                pos_x += int(int(res.split('x')[0]) / float(scale))
            except (ValueError, ZeroDivisionError):
                pos_x += 1920

    return cmds


def build_revert_commands(monitors):
    """Snapshot current monitor state so we can revert."""
    cmds = []
    for m in monitors:
        name = m['name']
        if m.get('disabled', False):
            cmds.append(f"{name},disable")
        elif m.get('mirrorOf') and m['mirrorOf'] not in ('none', None, ''):
            cmds.append(
                f"{name},{m['width']}x{m['height']}@{m['refreshRate']:.2f}"
                f",0x0,{m['scale']},mirror,{m['mirrorOf']}"
            )
        else:
            cmds.append(
                f"{name},{m['width']}x{m['height']}@{m['refreshRate']:.2f}"
                f",{m['x']}x{m['y']},{m['scale']}"
            )
    return cmds


# ──────────────────────────────────────────────────────────────────────────────
# MonitorCard widget
# ──────────────────────────────────────────────────────────────────────────────

SCALE_OPTIONS = ['0.5', '0.75', '1.0', '1.25', '1.5', '1.75', '2.0', '2.5', '3.0']


class MonitorCard(Gtk.Box):

    def __init__(self, monitor_data):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.monitor   = monitor_data
        self._modes    = []
        self._unique_res = []
        self._hz_options = []
        self._parse_modes()
        self._build()

    def _parse_modes(self):
        for mode in self.monitor.get('availableModes', []):
            clean = mode.replace('Hz', '')
            parts = clean.split('@')
            if len(parts) == 2:
                self._modes.append((parts[0].strip(), parts[1].strip()))

    def _build(self):
        m    = self.monitor
        name = m['name']
        desc = m.get('description', name)

        frame = Gtk.Frame()
        frame.add_css_class('card')
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Header
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        header.set_margin_top(14); header.set_margin_bottom(10)
        header.set_margin_start(16); header.set_margin_end(16)

        icon = Gtk.Image()
        icon.set_from_icon_name(
            'computer-symbolic' if is_internal(m) else 'video-display-symbolic'
        )
        icon.set_pixel_size(32)
        icon.add_css_class('dim-label')
        header.append(icon)

        lbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lbox.set_hexpand(True)

        name_lbl = Gtk.Label(label=f'<b>{name}</b>', use_markup=True, xalign=0)
        desc_lbl = Gtk.Label(label=desc, xalign=0)
        desc_lbl.add_css_class('dim-label')
        desc_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbox.append(name_lbl)
        lbox.append(desc_lbl)
        header.append(lbox)

        badge = Gtk.Label(
            label=f"{m['width']}x{m['height']} @ {m['refreshRate']:.0f}Hz"
        )
        badge.add_css_class('dim-label')
        badge.add_css_class('caption')
        header.append(badge)

        inner.append(header)
        inner.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Settings grid
        grid = Gtk.Grid()
        grid.set_column_spacing(12); grid.set_row_spacing(2)
        grid.set_margin_top(8); grid.set_margin_bottom(12)
        grid.set_margin_start(16); grid.set_margin_end(16)

        self.res_combo = self._make_res_combo(m)
        grid.attach(self._lbl('Resolution'), 0, 0, 1, 1)
        grid.attach(self.res_combo,          1, 0, 1, 1)

        self.hz_combo = Gtk.DropDown()
        self.hz_combo.set_hexpand(True)
        self._refresh_hz_combo(f"{m['width']}x{m['height']}", f"{m['refreshRate']:.2f}")
        grid.attach(self._lbl('Refresh Rate'), 0, 1, 1, 1)
        grid.attach(self.hz_combo,             1, 1, 1, 1)

        self.scale_combo = self._make_scale_combo(m)
        grid.attach(self._lbl('Scale'), 0, 2, 1, 1)
        grid.attach(self.scale_combo,   1, 2, 1, 1)

        inner.append(grid)
        frame.set_child(inner)
        self.append(frame)

    def _lbl(self, t):
        l = Gtk.Label(label=t, xalign=0)
        l.add_css_class('dim-label')
        l.set_size_request(110, -1)
        return l

    def _make_res_combo(self, m):
        self._unique_res = list(dict.fromkeys(r for r, _ in self._modes))
        store   = Gtk.StringList()
        current = f"{m['width']}x{m['height']}"
        sel     = 0
        for i, r in enumerate(self._unique_res):
            store.append(r)
            if r == current: sel = i
        combo = Gtk.DropDown(model=store, selected=sel, hexpand=True)
        combo.connect('notify::selected', self._on_res_changed)
        return combo

    def _make_scale_combo(self, m):
        store = Gtk.StringList()
        sel   = 0
        for i, s in enumerate(SCALE_OPTIONS):
            store.append(s + '×')
            if abs(float(s) - m['scale']) < 0.01: sel = i
        return Gtk.DropDown(model=store, selected=sel, hexpand=True)

    def _on_res_changed(self, combo, _):
        idx = combo.get_selected()
        if idx < len(self._unique_res):
            self._refresh_hz_combo(self._unique_res[idx])

    def _refresh_hz_combo(self, res, current_hz=None):
        hz_list = [hz for r, hz in self._modes if r == res]
        store   = Gtk.StringList()
        sel     = 0
        for i, hz in enumerate(hz_list):
            store.append(f"{float(hz):.0f} Hz")
            if current_hz and abs(float(hz) - float(current_hz)) < 1.0: sel = i
        self.hz_combo.set_model(store)
        self.hz_combo.set_selected(sel)
        self._hz_options = hz_list

    def get_res(self):
        idx = self.res_combo.get_selected()
        return self._unique_res[idx] if idx < len(self._unique_res) else '1920x1080'

    def get_hz(self):
        idx = self.hz_combo.get_selected()
        return self._hz_options[idx] if idx < len(self._hz_options) else '60.00'

    def get_scale(self):
        idx = self.scale_combo.get_selected()
        return SCALE_OPTIONS[idx] if idx < len(SCALE_OPTIONS) else '1.0'

    def get_hypr_cmd(self, position=None):
        pos = position or f"{self.monitor['x']}x{self.monitor['y']}"
        return f"{self.monitor['name']},{self.get_res()}@{self.get_hz()},{pos},{self.get_scale()}"


# ──────────────────────────────────────────────────────────────────────────────
# Main window
# ──────────────────────────────────────────────────────────────────────────────

class HyprDisplayWindow(Adw.ApplicationWindow):

    def __init__(self, **kw):
        super().__init__(**kw)
        self.set_title('HyprDisplay')
        self.set_default_size(660, 680)
        self.monitors_data   = get_monitors()
        self.selected_preset = detect_current_preset(self.monitors_data)
        self.monitor_cards   = {}
        self._first_check    = None
        self._confirm_timer    = None
        self._confirm_resolved = True
        self._confirm_revert   = []
        self._confirm_seconds  = 0
        self._confirm_body     = None
        self._confirm_dialog   = None
        self._waybar_poll_count = 0
        self._build_ui()

    def _build_ui(self):
        tv = Adw.ToolbarView()
        hb = Adw.HeaderBar()
        hb.set_title_widget(Adw.WindowTitle(title='HyprDisplay', subtitle='Monitor Control'))
        btn = Gtk.Button(icon_name='view-refresh-symbolic')
        btn.set_tooltip_text('Reload monitors from Hyprland')
        btn.connect('clicked', self.on_refresh)
        hb.pack_start(btn)
        tv.add_top_bar(hb)
        self._scroll = Gtk.ScrolledWindow()
        self._scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._scroll.set_child(self._build_content())
        tv.set_content(self._scroll)
        self.set_content(tv)

    def _build_content(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_margin_top(20); box.set_margin_bottom(28)
        box.set_margin_start(20); box.set_margin_end(20)

        has_internal  = get_internal(self.monitors_data) is not None
        has_externals = len(get_externals(self.monitors_data)) > 0
        multi_monitor = has_internal and has_externals

        # Presets — only show if there are multiple monitors
        if multi_monitor:
            box.append(self._section('Display Layout'))
            pg = Adw.PreferencesGroup()
            self._first_check = None
            for key, label, subtitle in PRESETS:
                row = Adw.ActionRow()
                row.set_title(label); row.set_subtitle(subtitle)
                check = Gtk.CheckButton()
                check.set_valign(Gtk.Align.CENTER)
                if self._first_check is None: self._first_check = check
                else: check.set_group(self._first_check)
                if key == self.selected_preset: check.set_active(True)
                check.connect('toggled', self._on_preset_toggled, key)
                row.add_suffix(check)
                row.set_activatable_widget(check)
                pg.add(row)
            box.append(pg)
        elif not self.monitors_data:
            info = Adw.StatusPage()
            info.set_icon_name('video-display-symbolic')
            info.set_title('No Monitors Detected')
            info.set_description('Click the refresh button to reload.')
            box.append(info)
            return box

        # Monitor cards
        box.append(self._section('Monitor Settings', top=20 if multi_monitor else 0))
        self.monitor_cards = {}
        cards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in self.monitors_data:
            card = MonitorCard(m)
            self.monitor_cards[m['name']] = card
            cards.append(card)
        box.append(cards)

        # Options
        box.append(self._section('Options', top=20))
        opts = Adw.PreferencesGroup()
        wr = Adw.ActionRow()
        wr.set_title('Restart Waybar on Apply')
        wr.set_subtitle('Fixes bar disappearing or showing on wrong screen')
        self.waybar_toggle = Gtk.Switch()
        self.waybar_toggle.set_active(True)
        self.waybar_toggle.set_valign(Gtk.Align.CENTER)
        wr.add_suffix(self.waybar_toggle)
        opts.add(wr)
        box.append(opts)

        # Apply
        ab = Gtk.Button(label='Apply Changes')
        ab.add_css_class('suggested-action'); ab.add_css_class('pill')
        ab.set_halign(Gtk.Align.CENTER)
        ab.set_margin_top(24); ab.set_size_request(210, 44)
        ab.connect('clicked', self.on_apply)
        box.append(ab)

        self.status_label = Gtk.Label(label='')
        self.status_label.add_css_class('dim-label')
        self.status_label.set_margin_top(6)
        box.append(self.status_label)
        return box

    def _section(self, text, top=0):
        lbl = Gtk.Label(
            label=f'<span size="small" weight="bold" alpha="70%">{text.upper()}</span>',
            use_markup=True, xalign=0)
        lbl.set_margin_bottom(8); lbl.set_margin_top(top); lbl.set_margin_start(4)
        return lbl

    # ── Callbacks ──────────────────────────────────────────────────

    def _on_preset_toggled(self, check, key):
        if check.get_active(): self.selected_preset = key
        elif self.selected_preset == key: self.selected_preset = None

    def on_refresh(self, _=None):
        self.monitors_data   = get_monitors()
        self.selected_preset = detect_current_preset(self.monitors_data)
        self._first_check    = None
        self._scroll.set_child(self._build_content())
        self._set_status('Monitors refreshed.')

    def on_apply(self, _):
        if self.selected_preset in ('laptop', 'external'):
            d = Adw.AlertDialog(
                heading='Disable a screen?',
                body='One or more monitors will be turned off. '
                     'You can restore them by choosing a different layout.',
            )
            d.add_response('cancel', 'Cancel')
            d.add_response('apply',  'Apply Anyway')
            d.set_response_appearance('apply', Adw.ResponseAppearance.DESTRUCTIVE)
            d.connect('response', lambda dlg, r: self._do_apply() if r == 'apply' else None)
            d.present(self)
        else:
            self._do_apply()

    # ── Apply + revert ─────────────────────────────────────────────

    def _do_apply(self):
        revert_cmds = build_revert_commands(self.monitors_data)
        cmds        = build_commands(
            self.selected_preset, self.monitors_data, self.monitor_cards
        )
        print("\n[HyprDisplay] Applying:", flush=True)
        errors = sum(0 if apply_monitor_cmd(c) else 1 for c in cmds)
        if errors > 0:
            self._set_status(f'⚠ {errors} command(s) failed.', ok=False)
            return
        if self.waybar_toggle.get_active():
            self._restart_waybar()
        self._start_countdown(revert_cmds)

    def _start_countdown(self, revert_cmds, seconds=20):
        if self._confirm_timer is not None:
            GLib.source_remove(self._confirm_timer)
        self._confirm_seconds  = seconds
        self._confirm_revert   = revert_cmds
        self._confirm_resolved = False
        self._confirm_body     = Gtk.Label()
        self._confirm_body.set_margin_top(4)
        self._update_countdown_label()
        d = Adw.AlertDialog(heading='Keep these changes?')
        d.set_extra_child(self._confirm_body)
        d.add_response('revert', 'Revert')
        d.add_response('keep',   'Keep Changes')
        d.set_default_response('keep')
        d.set_response_appearance('keep', Adw.ResponseAppearance.SUGGESTED)
        d.connect('response', self._on_countdown_response)
        d.present(self)
        self._confirm_dialog = d
        self._confirm_timer  = GLib.timeout_add_seconds(1, self._countdown_tick)

    def _update_countdown_label(self):
        s = self._confirm_seconds
        self._confirm_body.set_label(
            f'Reverting automatically in {s} second{"s" if s != 1 else ""}.'
        )

    def _countdown_tick(self):
        if self._confirm_resolved: return False
        self._confirm_seconds -= 1
        self._update_countdown_label()
        if self._confirm_seconds <= 0:
            self._confirm_resolved = True
            self._confirm_dialog.close()
            self._revert()
            return False
        return True

    def _on_countdown_response(self, dialog, response):
        if self._confirm_resolved: return
        self._confirm_resolved = True
        if self._confirm_timer is not None:
            GLib.source_remove(self._confirm_timer)
            self._confirm_timer = None
        if response == 'keep':
            self.monitors_data   = get_monitors()
            self.selected_preset = detect_current_preset(self.monitors_data)
            self._scroll.set_child(self._build_content())
            self._set_status('✓ Changes kept.', ok=True)
        else:
            self._revert()

    def _revert(self):
        self._set_status('↩ Reverting…')
        print("\n[HyprDisplay] Reverting:", flush=True)
        for cmd in self._confirm_revert: apply_monitor_cmd(cmd)
        self.monitors_data   = get_monitors()
        self.selected_preset = detect_current_preset(self.monitors_data)
        self._scroll.set_child(self._build_content())
        if self.waybar_toggle.get_active(): self._restart_waybar()
        self._set_status('↩ Reverted to previous settings.')

    # ── Waybar ─────────────────────────────────────────────────────

    def _restart_waybar(self):
        subprocess.run(['pkill', 'waybar'], capture_output=True)
        self._waybar_poll_count = 0
        GLib.timeout_add(500, self._poll_then_launch_waybar)

    def _poll_then_launch_waybar(self):
        self._waybar_poll_count += 1
        monitors = get_monitors()
        active   = [m for m in monitors if not m.get('disabled', False)]
        # Count how many monitors we expect to be active
        if self.selected_preset == 'laptop':
            expected = 1
        elif self.selected_preset == 'external':
            expected = len(get_externals(self.monitors_data))
        else:
            expected = len(self.monitors_data)
        if len(active) >= max(expected, 1) or self._waybar_poll_count >= 12:
            self._launch_waybar()
            return False
        return True

    def _launch_waybar(self):
        subprocess.Popen(
            ['waybar'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return False

    # ── Status ─────────────────────────────────────────────────────

    def _set_status(self, msg, ok=None):
        self.status_label.set_label(msg)
        for cls in ('success', 'error', 'dim-label'):
            self.status_label.remove_css_class(cls)
        if ok is True:    self.status_label.add_css_class('success')
        elif ok is False: self.status_label.add_css_class('error')
        else:             self.status_label.add_css_class('dim-label')
        GLib.timeout_add_seconds(5, lambda: self.status_label.set_label('') or False)


# ──────────────────────────────────────────────────────────────────────────────
# Application
# ──────────────────────────────────────────────────────────────────────────────

class HyprDisplayApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id='io.github.hyprdisplay')
        self.connect('activate', self.on_activate)

    def on_activate(self, app):
        HyprDisplayWindow(application=app).present()


if __name__ == '__main__':
    sys.exit(HyprDisplayApp().run(sys.argv))
