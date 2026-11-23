import math
import unittest

from spritecut.animation.arm_surfaces import arm_surfaces


class ArmSurfaceTests(unittest.TestCase):
    def sample(self, frame, angle):
        points = {"shoulder": [1, 0, -1], "elbow": [0, 0, -1], "wrist": [0, 0, 0],
                  "index": [0, -.5, 1], "middle": [0, 0, 1], "little": [0, .5, 1]}
        eye = [math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0]
        return {"source_frame": frame, "_surface_input": {"points": points, "toward_camera": eye}}

    def measure(self, samples, side="right"):
        marks = {name: name for name in samples[0]["_surface_input"]["points"]}
        return [row[side] for row in arm_surfaces(samples, {side: marks})]

    def test_unwrap_and_fill_at_source_frame_times(self):
        samples = [self.sample(i, a) for i, a in [(1, 170), (2, 0), (5, -170)]]
        samples[1]["_surface_input"]["toward_camera"] = [0, 0, 1]
        rows = self.measure(samples)
        for key in ("hand", "elbow"):
            self.assertAlmostEqual(rows[1][key]["angle_deg"], 175)
            self.assertTrue(rows[1][key]["estimated"])
            self.assertIsNone(rows[1][key]["facing_dot"])
            self.assertAlmostEqual(rows[2][key]["angle_deg"], 190)

    def test_perspective_and_handedness(self):
        sample = self.sample(1, 90)
        sample["_surface_input"]["camera_position"] = [1, 0, 0]
        right, = self.measure([sample])
        left, = self.measure([sample], "left")
        self.assertAlmostEqual(right["hand"]["facing_dot"], 1)
        self.assertAlmostEqual(left["hand"]["facing_dot"], -1)
        self.assertAlmostEqual(left["elbow"]["facing_dot"], 2**-.5)

    def test_degenerate_knuckles_and_straight_arm(self):
        first, second = [self.sample(i, 30) for i in (2, 3)]
        first["_surface_input"]["points"]["little"] = first["_surface_input"]["points"]["index"]
        first["_surface_input"]["points"]["shoulder"] = [0, 0, -2]
        repaired, good = self.measure([first, second])
        for key in ("hand", "elbow"):
            self.assertTrue(repaired[key]["estimated"])
            self.assertFalse(good[key]["estimated"])
            self.assertEqual(repaired[key]["angle_deg"], good[key]["angle_deg"])
        with self.assertRaisesRegex(ValueError, "no readable surface"):
            self.measure([first])
