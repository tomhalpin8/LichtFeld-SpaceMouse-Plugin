import math
import importlib.util
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from time import monotonic
from unittest.mock import Mock, patch

# LichtFeld loads the repository root as a package using its manifest name.
root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("spacemouse", root / "__init__.py")
package = sys.modules["spacemouse"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)

from spacemouse.controller import Controller
from spacemouse.driver import Driver
from spacemouse.navigation import Settings, cross, dot, shape, step, sub, unit

E, T, U = (0., 0., 5.), (0., 0., 0.), (0., 1., 0.)
YAW = (0, 0, 0, 0, 1, 0)
S = Settings()


class Navigation(unittest.TestCase):
    def test_dead_zone_and_invalid_input(self):
        self.assertEqual(shape((1, 4, 10, -1, math.nan, math.inf), S), (0.,)*6)
        self.assertIsNone(step(E, T, U, (0,)*6, .02, S))
        self.assertIsNone(step(T, T, U, YAW, .02, S))

    def test_shape_controls(self):
        s = replace(S, dominant=True, invert=(True,)*6)
        self.assertEqual(shape((0,-500,0,0,100,0), s), (0,1,0,0,0,0))
        self.assertEqual(shape((500,)*6, replace(S, pan=False)), (0,0,0,1,1,1))
        self.assertEqual(shape((500,)*6, replace(S, rotate=False)), (1,1,1,0,0,0))

    def test_orbit_preserves_pivot_radius_and_basis(self):
        e,t,u = E,T,U
        for _ in range(300):
            e,t,u = step(e,t,u,(0,0,0,.5,.8,.3),.016,S)
        self.assertEqual(t, T)
        self.assertAlmostEqual(math.dist(e,t),5.)
        self.assertAlmostEqual(math.hypot(*u),1.)
        self.assertAlmostEqual(sum(x*y for x,y in zip(e,u)),0.)

    def test_translation_and_fly(self):
        e,t,u = step(E,T,U,(1,0,0,0,0,0),.02,S)
        self.assertAlmostEqual(t[0],e[0])
        self.assertLess(e[0],0)
        self.assertLess(step(E,T,U,(0,0,1,0,0,0),.02,S)[0][2],5)
        e,t,u = step(E,T,U,YAW,.02,replace(S,mode="Fly"))
        self.assertEqual(e,E)
        self.assertNotEqual(t,T)
        self.assertEqual(step(E,T,U,YAW,5,S),step(E,T,U,YAW,.05,S))

    def test_invalid_preferences(self):
        self.assertEqual(Settings.parse({"move":"bad","turn":math.nan,"invert":[1]*6}),S)
        self.assertEqual(Settings.parse({"move":100}).move,5)

    def test_combined_input_and_immediate_release(self):
        for mode in ("Orbit", "Fly"):
            s = replace(S, mode=mode)
            pose = E,T,U
            anchor = 1 if mode == "Orbit" else 0
            for pan,yaw in ((210,190),(190,210),(0,210)):
                after = step(*pose,shape((pan,0,0,0,yaw,0),s),.016,s)
                self.assertEqual(after[anchor] != pose[anchor], bool(pan))
                self.assertGreater(math.dist(unit(sub(after[0],after[1])),
                                             unit(sub(pose[0],pose[1]))),.001)
                pose = after
            self.assertIsNone(step(*pose,shape((0,)*6,s),.016,s))

    def test_legacy_stop_preferences_are_ignored(self):
        s = Settings.parse({"mode":"Fly","lock_roll":True,"translation_stop":2,"rotation_stop":2})
        self.assertEqual(s,replace(S,mode="Fly",lock_roll=True))

    def test_roll_cannot_take_over_dominant_axis(self):
        axes = shape((0,0,0,65,0,345),replace(S,dominant=True,lock_roll=True))
        self.assertGreater(axes[3],0)
        self.assertEqual(axes[5],0)

    def test_upright_in_both_modes_and_up_conventions(self):
        for mode in ("Fly","Orbit"):
            for v in ((0.,1.,0.),(0.,0.,-1.)):
                s = replace(S,mode=mode,lock_roll=True)
                e,t,u = E,T,U
                for _ in range(350):
                    e,t,u = step(e,t,u,(0,0,0,1,.4,1),.02,s,v)
                    b = unit(sub(e,t))
                    self.assertAlmostEqual(dot(cross(u,b),v),0,places=8)
                    self.assertGreater(dot(u,v),.008)
                self.assertAlmostEqual(math.dist(e,t),5)
                self.assertEqual(e,E) if mode == "Fly" else self.assertEqual(t,T)
                self.assertLess(abs(dot(b,v)),1.)

    def test_lock_levels_existing_bank_without_moving_eye_or_target(self):
        self.host.get_camera = lambda:NS(eye=E,target=T,up=(.6,.8,0))
        self.c.save(replace(S,lock_roll=True))
        self.jobs.pop()()
        self.host.set_camera.assert_called_once_with(E,T,U)
        self.assertEqual(Controller(self.host,self.path).settings,self.c.settings)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"prefs.json"
        self.jobs = []
        self.host = NS(ui=NS(schedule_on_ui_thread=self.jobs.append),
                       get_camera=lambda:NS(eye=E,target=T,up=U),set_camera=Mock())
        self.c = Controller(self.host,self.path)
        self.c.driver = NS(dll=NS(sm_foreground=lambda: True))

    def test_persistence(self):
        self.c.save(replace(S,mode="Fly",move=.6))
        self.assertEqual(Controller(self.host,self.path).settings,self.c.settings)

    def test_driver_errors_explain_next_step(self):
        for code, message in ((0x80040154, "Install or repair"), (0x8007048F, "disconnected")):
            with self.assertRaisesRegex(OSError, message):
                Driver.check(code - 2**32)

    def test_unidentified_device_and_reconnect(self):
        controller = self.c
        d = Mock(handle=False, kind=NS(value=0))
        d.dll.sm_foreground.return_value = True
        d.open.side_effect = lambda: setattr(d, "handle", True)
        d.close.side_effect = lambda: setattr(d, "handle", False)
        statuses = []
        def read():
            statuses.append(controller.status)
            if len(statuses) == 1:
                controller.retry.set()
            if len(statuses) == 3:
                controller.stop_event.set()
                controller.retry.set()
            return (50.,0.,0.,0.,0.,0.)
        d.read.side_effect = read
        with patch("spacemouse.controller.Driver", return_value=d):
            controller._run()
        self.assertEqual(d.open.call_count, 2)
        self.assertIn("move the cap", statuses[0])
        self.assertIn("motion confirmed", statuses[-1])

    def test_coalescing_and_release(self):
        self.c._sample(YAW)
        self.c._sample(YAW)
        self.assertEqual(len(self.jobs),1)
        self.jobs.pop()()
        self.host.set_camera.assert_called_once()
        self.host.set_camera.reset_mock()
        self.c._sample(YAW)
        self.c._sample(None)
        self.jobs.pop()()
        self.host.set_camera.assert_not_called()

    def test_stale_focus_and_shutdown(self):
        self.c._sample(YAW)
        self.c.latest = (YAW,monotonic() - .5)
        self.jobs.pop()()
        self.c.driver.dll.sm_foreground = lambda: False
        self.c._sample(YAW)
        self.jobs.pop()()
        self.c.driver.dll.sm_foreground = lambda: True
        self.c._sample(YAW)
        self.c.stop()
        self.jobs.pop()()
        self.host.set_camera.assert_not_called()
