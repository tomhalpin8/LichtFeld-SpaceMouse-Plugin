from dataclasses import asdict
import json
import os
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic

from .driver import Driver
from .navigation import Settings, level_basis, shape, step, sub, unit
from math import dist


def prefs_path():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LichtFeld Studio" / "SpaceMouse Navigator" / "settings.json"


class Controller:
    def __init__(self, host, path=None):
        self.host = host
        self.path = path or prefs_path()
        self.settings = Settings()
        self.warning = ""
        try:
            self.settings = Settings.parse(json.loads(self.path.read_text("utf-8")))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            self.warning = f"Settings not loaded: {exc}"
        self.enabled = True
        self.status = "Starting"
        self.stop_event = Event()
        self.retry = Event()
        self.lock = Lock()
        self.queued = False
        self.latest = None
        self.last = 0.
        self.driver = None
        self.thread = Thread(target=self._run, name="LichtFeld SpaceMouse", daemon=True)

    def save(self, s):
        enable_lock = s.lock_roll and not self.settings.lock_roll
        self.settings = s
        if enable_lock:
            self.host.ui.schedule_on_ui_thread(self._level)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(asdict(s), indent=2), "utf-8")
            tmp.replace(self.path)
            self.warning = ""
        except OSError as exc:
            self.warning = f"Settings not saved: {exc}"

    def _vertical(self):
        get_axis = getattr(self.host, "get_navigation_up_axis", None)
        # LichtFeld's camera API exposes display coordinates, not raw data coordinates.
        return (0.,0.,-1.) if get_axis and get_axis() == "data_z" else (0.,1.,0.)

    def _level(self):
        if self.stop_event.is_set() or not self.settings.lock_roll or not self.enabled:
            return
        cam = self.host.get_camera()
        if cam is not None and dist(cam.eye,cam.target) > 1e-5:
            _,_,up = level_basis(unit(sub(cam.eye,cam.target)),cam.up,self._vertical())
            self.host.set_camera(cam.eye,cam.target,up)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.retry.set()
        if self.thread.is_alive():
            self.thread.join(1.5)

    def _sample(self, axes):
        with self.lock:
            self.latest = (axes, monotonic()) if axes and any(axes) else None
            if self.latest is None or self.queued:
                return
            self.queued = True
        try:
            self.host.ui.schedule_on_ui_thread(self._apply)
        except Exception:
            with self.lock:
                self.queued = False
            raise

    def _apply(self):
        with self.lock:
            sample = self.latest
            self.queued = False
            self.latest = None
        now = monotonic()
        driver = self.driver
        if (self.stop_event.is_set() or not self.enabled or not sample or
                now-sample[1] > .12 or driver is None or not driver.dll.sm_foreground()):
            self.last = 0.
            return
        dt = now-self.last if 0 < now-self.last < .12 else 1/60
        self.last = now
        cam = self.host.get_camera()
        if cam is not None:
            s = self.settings
            pose = step(cam.eye, cam.target, cam.up, sample[0], dt, s,
                        self._vertical() if s.lock_roll else (0.,1.,0.))
            if pose is not None:
                self.host.set_camera(*pose)

    def _run(self):
        while not self.stop_event.is_set():
            d = None
            try:
                d = Driver()
                self.driver = d
                while not self.stop_event.is_set():
                    if self.retry.is_set():
                        self.retry.clear()
                        self._sample(None)
                        d.close()
                    if not self.enabled or not d.dll.sm_foreground():
                        self._sample(None)
                        d.close()
                        self.status = "Paused" if not self.enabled else "Standby: focus LichtFeld"
                        self.stop_event.wait(.18)
                        continue
                    if not d.handle:
                        d.open()
                        model = "SpaceMouse Enterprise" if d.kind.value == 0xC633 else f"SpaceMouse (0x{d.kind.value:04X})"
                        self.status = f"Connected: {model}" if d.kind.value else "3DxWare ready: move the cap to verify input"
                    s = self.settings
                    raw = d.read()
                    if not d.kind.value and any(raw):
                        self.status = "Connected: SpaceMouse (motion confirmed)"
                    self._sample(shape(raw, s))
                    self.stop_event.wait(.008)
            except Exception as exc:
                self.status = f"Waiting for 3DxWare: {exc}"
            finally:
                self._sample(None)
                if d is not None:
                    d.close()
                self.driver = None
            self.retry.wait(1.5)
            self.retry.clear()
