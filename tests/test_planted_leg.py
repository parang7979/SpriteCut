import unittest

import numpy as np

from spritecut.animation.depth import spatial_pose, transform_pixels
from spritecut.animation.planted_leg import planted_leg_angles
from spritecut.animation.rig import pose_transforms


class PlantedLegTests(unittest.TestCase):
    def test_opposite_twists_keep_the_sole_registered_and_knee_on_its_side(self):
        parts = {"pelvis": {"pivot": [16, 16]}}
        for name, parent, pivot in (("thigh", "pelvis", [12, 16]), ("shin", "thigh", [11, 24]),
                                    ("boot", "shin", [10, 34])):
            parts[name] = {"parent": parent, "pivot": pivot}
        joints = np.array([[12, 16, 0], [11, 24, 0], [10, 34, 0]])
        foot = np.array([[10, 34], [9, 38], [16, 38]])
        for yaw in (-22, 22):
            angles = {}
            pose = {"angles": angles, "translations": {"pelvis": [.5, 1.2]}}
            turns = {"pelvis": [0, yaw]}
            world = spatial_pose(parts, pose_transforms(parts, pose), turns, {})
            hip = transform_pixels(joints[:1, :2], joints[:1, 2], world["thigh"])[0]
            pole = [-1, 0, 2]
            solved = planted_leg_angles(joints, hip, joints[2], pole, world["pelvis"][:3, :3],
                                        segment_yaw_deg=(yaw/2, yaw/4))
            for name, (planar, pitch, twist) in zip(("thigh", "shin", "boot"), solved):
                angles[name] = planar
                turns[name] = [pitch, twist]
            world = spatial_pose(parts, pose_transforms(parts, pose), turns, {})
            sole = transform_pixels(foot, np.zeros(3), world["boot"])
            np.testing.assert_allclose(sole, np.column_stack((foot, np.zeros(3))), atol=1e-8)
            knee = transform_pixels(joints[1:2, :2], joints[1:2, 2], world["shin"])[0]
            line = joints[2] - hip
            offset = knee - hip
            bend = offset - line * np.dot(line, offset) / np.dot(line, line)
            self.assertGreater(np.dot(bend, pole), 0)
            self.assertLess(bend[0], 0)
            self.assertGreater(bend[2], 0)

    def test_straight_leg_and_unreachable_target(self):
        joints = [[0, 0, 0], [0, 5, 0], [0, 10, 0]]
        angles = planted_leg_angles(joints, joints[0], joints[2], [0, 1, 0], np.eye(3))
        np.testing.assert_allclose(angles, 0)
        with self.assertRaisesRegex(ValueError, "reach"):
            planted_leg_angles(joints, joints[0], [0, 11, 0], [0, 0, 1], np.eye(3))
        with self.assertRaisesRegex(ValueError, "knee direction"):
            planted_leg_angles(joints, joints[0], [0, 9, 0], [0, 1, 0], np.eye(3))
