from dataclasses import replace

import lichtfeld as lf
from .controller import Controller
from .navigation import Settings

_controller = None


class SpaceMousePanel(lf.ui.Panel):
    id = "spacemouse.navigator"
    label = "SpaceMouse"
    space = lf.ui.PanelSpace.MAIN_PANEL_TAB
    order = 255
    update_policy = "interval"
    update_interval_ms = 200

    def on_update(self, doc):
        return True

    def draw(self, ui):
        c = _controller
        if c is None:
            return
        ui.heading("SpaceMouse")
        ui.text_wrapped(c.status)
        ui.text_wrapped("Input: automatic via 3DxWare (not the Gamepad picker).")
        if ui.button("Reconnect SpaceMouse"):
            c.retry.set()
        if c.warning:
            ui.text_wrapped(c.warning)
        changed, enabled = ui.checkbox("Navigation enabled", c.enabled)
        if changed:
            c.enabled = enabled
        s = c.settings
        modes = ["Orbit", "Fly"]
        changed, idx = ui.combo("Mode", modes.index(s.mode), modes)
        if changed:
            s = replace(s, mode=modes[idx])
        changed, idx = ui.combo("Axis input", int(s.dominant),
                                ["Simultaneous (6 axes)", "Single dominant axis"])
        if changed:
            s = replace(s, dominant=bool(idx))
        for key, label, lo, hi in (("move", "Movement speed", .1, 5.), ("turn", "Rotation speed", .1, 5.),
                                    ("deadzone", "Dead zone", 0., .35)):
            changed, v = ui.slider_float(label, getattr(s, key), lo, hi)
            if changed:
                s = replace(s, **{key:v})
        for key, label in (("lock_roll", "Lock roll (keep upright)"), ("pan", "Translation"),
                           ("rotate", "Rotation")):
            changed, v = ui.checkbox(label, getattr(s, key))
            if changed:
                s = replace(s, **{key:v})
        if ui.collapsing_header("Axis directions", False):
            inversions = list(s.invert)
            for i, label in enumerate(("Horizontal", "Vertical", "Dolly", "Pitch", "Yaw", "Roll")):
                changed, v = ui.checkbox("Invert " + label, inversions[i])
                if changed:
                    inversions[i] = v
            s = replace(s, invert=tuple(inversions))
        if ui.button("Restore navigation defaults"):
            s = Settings()
        if s != c.settings:
            c.save(s)


def start():
    global _controller
    if _controller is not None:
        return
    c = Controller(lf)
    lf.register_class(SpaceMousePanel)
    try:
        lf.ui.set_panel_enabled(SpaceMousePanel.id, True)
        _controller = c
        c.start()
    except Exception:
        _controller = None
        lf.unregister_class(SpaceMousePanel)
        raise


def stop():
    global _controller
    if _controller is not None:
        _controller.stop()
        _controller = None
        lf.unregister_class(SpaceMousePanel)
