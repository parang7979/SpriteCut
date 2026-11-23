import unittest

import numpy as np
from PIL import Image

from spritecut.foot_review import NEW, OLD, REPAINT, comparison_ink, release_window


class FootReviewTests(unittest.TestCase):
    def test_left_release_across_loop_seam(self):
        samples = []
        marks = ["toe", "toe", None, None, None, "heel", "heel", "toe"]
        heels = [9.35, 9, 8.5, 8, 8.5, 10, 10, 9.8]
        toes = [10, 10, 9.96, 9.4, 8.7, 9.6, 10, 10]
        for i, mark in enumerate(marks):
            support = {"shoe": {"mark": mark, "point": [i, 10]}} if mark else {}
            samples.append({"contact_points": support, "points": {"left_heel": [i, heels[i]],"left_toe":[i,toes[i]]}})
        tracks = {"frames": samples, "landmarks": {"left_heel": {"part": "shoe"}}}
        floor, stages, window = release_window(tracks, "left")
        self.assertEqual(floor, 10)
        self.assertEqual(stages, {"Heel rise": 7, "Roll": 0, "Last support": 1, "First air": 2, "Toe clear": 4})
        self.assertEqual(window, [7, 0, 1, 2, 3, 4])

    def test_difference_preserves_direction_and_finds_equally_covered_repaint(self):
        old = np.array([[(10,20,30,90), (12,30,22,80), (60,30,20,255), (80,80,80,255),
                         (0,0,0,0)]], dtype="uint8")
        new = old.copy()
        new[0,0,3] -= 1
        new[0,1,3] += 1
        new[0,2,0] += 1
        diff = np.asarray(comparison_ink(Image.fromarray(old), Image.fromarray(new)))
        for i, color in enumerate((OLD, NEW, REPAINT)):
            self.assertEqual(bytes(diff[0,i,:3]), bytes.fromhex(color[1:]))
            self.assertEqual(diff[0,i,3], 255)
        self.assertEqual(len(set(diff[0,3,:3])), 1)
        self.assertEqual(diff[0,4,3], 0)
