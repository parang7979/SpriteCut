import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from spritecut.clip_preview import clip_preview, path_motion


class ClipPreviewTests(unittest.TestCase):
    def test_compare_directions_with_registered_axes_and_contact_timing(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            clips = self.clip(root/"sheets", [40, 60])
            data = json.loads(clips.read_text())
            front = data["clips"].pop("walk")
            front.update(loop=False, cycle_advance_px=0)
            back = {**front, "frames": [
                {**front["frames"][0], "ms": 25, "contacts": ["near_boot"], "events": ["plant"]},
                {**front["frames"][1], "ms": 75, "contacts": ["near_boot", "far_boot"]},
            ]}
            data["clips"] = {"front": front, "back": back}
            clips.write_text(json.dumps(data))
            tracks = {}
            for direction, tips in (("front", [[1, 1], [0, 2]]), ("back", [[3, 1], [1, 3]])):
                track = root/f"{direction}-tracks.json"
                track.write_text(json.dumps({
                    "cell": [4, 4], "pivot": [2, 3], "landmarks": ["hip", "neck"],
                    "frames": [{"points": {"hip": [1, 3], "neck": tip}} for tip in tips],
                }))
                tracks[direction] = track
            index = clip_preview(clips, root/"review", "back", before=clips, before_clip="front",
                                 tracks=tracks["back"], before_tracks=tracks["front"],
                                 axes=[("body", "hip", "neck")])
            result = json.loads(index.read_text())
            self.assertEqual(result["before_clip"], "front")
            prior = result["pose_axes"]["before"]["frames"]
            current = result["pose_axes"]["current"]["frames"]
            self.assertEqual([frame["elapsed_ms"] for frame in prior], [0, 40])
            self.assertEqual([frame["elapsed_ms"] for frame in current], [0, 25])
            self.assertEqual([frame["axes"]["body"]["clockwise_from_up_deg"] for frame in prior], [0, -45])
            self.assertEqual([frame["axes"]["body"]["clockwise_from_up_deg"] for frame in current], [45, None])
            self.assertEqual(current[0]["contacts"], ["near_boot"])
            self.assertEqual(current[0]["events"], ["plant"])
            self.assertAlmostEqual(current[0]["axes"]["body"]["length_px"], 8**0.5)
            with Image.open(index.parent/result["axis_playback"]) as image:
                self.assertEqual(image.n_frames, 3)
                self.assertEqual(image.convert("RGB").getpixel((75, 37)), (116, 229, 224))
                self.assertEqual(image.convert("RGB").getpixel((245, 37)), (116, 229, 224))
                for i, ms in enumerate([25, 15, 60]):
                    image.seek(i)
                    self.assertEqual(image.info["duration"], ms)

    def test_single_clip_axes_and_invalid_landmarks(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            clips = self.clip(root/"sheets", [40, 60])
            track = root/"tracks.json"
            track.write_text(json.dumps({
                "cell": [4, 4], "pivot": [2, 3], "landmarks": ["heel", "crown"],
                "frames": [{"points": {"heel": [2, 3], "crown": [3, 1]}}] * 2,
            }))
            index = clip_preview(clips, root/"review", "walk", tracks=track,
                                 axes=[("fall", "heel", "crown")])
            result = json.loads(index.read_text())
            self.assertEqual(list(result["pose_axes"]), ["current"])
            self.assertTrue((index.parent/result["axis_playback"]).is_file())
            with self.assertRaisesRegex(ValueError, "registered landmarks"):
                clip_preview(clips, root/"invalid", "walk", tracks=track,
                             axes=[("fall", "heel", "missing")])
            self.assertFalse((root/"invalid").exists())

    def test_gap_review_counts_islands_on_each_native_clock(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            old = self.clip(root/"old", [40, 60])
            new = self.clip(root/"new", [25, 75])
            sheet = Image.new("RGBA", (8, 4))
            # Two diagonal-touching blocks form one island in the first cell.
            for rect in ((0, 0, 2, 2), (2, 2, 4, 4), (4, 0, 8, 1), (4, 3, 8, 4)):
                sheet.paste((255, 255, 255, 96), rect)
            sheet.paste((255, 255, 255, 95), (4, 1, 5, 3))
            for path in (old, new):
                sheet.save(path.parent/"color.png")
            index = clip_preview(new, root/"review", "walk", before=old, check_gaps=True)
            report = json.loads(index.read_text())["gaps"]
            for name, elapsed in [("before", 40), ("current", 25)]:
                self.assertEqual(report[name], {"frames_checked": 2, "split_frames": [
                    {"frame_index": 1, "elapsed_ms": elapsed, "components": [
                        {"area_px": 4, "rect": [0, 0, 4, 1]}, {"area_px": 4, "rect": [0, 3, 4, 1]}]}]})
            sheet.putpixel((7, 3), (0, 0, 0, 0))
            sheet.save(new.parent/"color.png")
            single = clip_preview(new, root/"single", "walk", check_gaps=True)
            gaps = json.loads(single.read_text())["gaps"]
            self.assertEqual(gaps["current"]["split_frames"], [])
            self.assertNotIn("before", gaps)

    def test_registered_reference_shares_elapsed_clock_and_pivot(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            old = self.clip(root/"old", [40, 60])
            new = self.clip(root/"new", [25, 75])
            sheet = Image.new("RGBA", (16, 8))
            sheet.putpixel((4, 4), (255, 0, 0, 255))
            sheet.putpixel((12, 4), (0, 0, 255, 255))
            sheet.save(root/"art.png")
            spec = {"source": {"file": "art.png", "frames": 2, "cell": [8, 8],
                               "durations_ms": [60, 40]}, "pivot": [4, 4], "scale": 1}
            ref = root/"reference.json"
            ref.write_text(json.dumps(spec))
            index = clip_preview(new, root/"out", "walk", before=old, reference=ref)
            review = json.loads(index.read_text())
            with Image.open(index.parent/review["comparison"]) as image:
                self.assertEqual(image.width, 3*160)
                for i, ms in enumerate([25, 15, 20, 40]):
                    image.seek(i)
                    self.assertEqual(image.info["duration"], ms)
                    rgb = image.convert("RGB").getpixel((81, 48))
                    self.assertEqual(rgb, (255, 0, 0) if i < 3 else (0, 0, 255))
            spec["source"]["durations_ms"] = [10, 10]
            ref.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError, "total duration"):
                clip_preview(new, root/"invalid", "walk", before=old, reference=ref)
            self.assertFalse((root/"invalid").exists())

    def test_one_shot_speed_uses_departing_frame_time_and_excludes_loop_closure(self):
        self.assertEqual(path_motion([(0, 0), (3, 4), (3, 4)], [20, 80, 1], False), {
            "vertical_range_px": 4, "path_length_px": 5, "peak_speed_px_s": 250,
            "segment_speeds_px_s": [250, 0]})
        single = path_motion([(2, 4)], [20], False)
        self.assertEqual(single["peak_speed_px_s"], 0)
        self.assertEqual(single["segment_speeds_px_s"], [])

    def test_retimed_root_motion_shows_each_held_position_in_world_space(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            old = self.clip(root/"old", [40, 60])
            new = self.clip(root/"new", [20, 40, 40])
            for path, xs in ((old, [0, -4]), (new, [0, -1, -4])):
                data = json.loads(path.read_text())
                clip = data["clips"]["walk"]
                clip["cycle_advance_px"] = -4
                for frame, x in zip(clip["frames"], xs):
                    frame.update(root_x_px=x, x=0)
                path.write_text(json.dumps(data))
            index = clip_preview(new, root/"preview", "walk", before=old)
            with Image.open(index.parent/json.loads(index.read_text())["comparison"]) as im:
                for i, (left, right) in enumerate(((0,0), (0,-1), (-4,-1), (-4,-4))):
                    im.seek(i)
                    row = im.convert("RGB")
                    for j, displacement in enumerate((left, right)):
                        x = next(x for x in range(j*160, (j+1)*160)
                                 if row.getpixel((x, 43)) == (255, 80, 30))
                        self.assertEqual(x-j*160, 90+5*displacement)

    def clip(self, folder, times):
        folder.mkdir()
        sheet = Image.new("RGBA", (8, 4))
        sheet.putpixel((2, 2), (255, 80, 30, 255))
        sheet.putpixel((5, 1), (40, 160, 30, 255))
        sheet.save(folder/"color.png")
        frames = [dict(x=(i%2)*4, y=0, w=4, h=4, ms=ms) for i, ms in enumerate(times)]
        clip = dict(maps={"color": "color.png"}, frames=frames, loop=True, cycle_advance_px=8)
        path = folder/"clips.json"
        path.write_text(json.dumps(dict(cell=[4, 4], pivot=[2, 3], clips={"walk": clip})))
        return path

    def test_native_clock_and_registered_comparison(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for ms, extension in ((25, ".png"), (40, ".gif")):
                path = self.clip(root/f"bake-{ms}", [ms, ms])
                index = clip_preview(path, root/f"review-{ms}", "walk", before=path)
                review = json.loads(index.read_text())
                for key in ("comparison", "playback"):
                    image = index.parent/review[key]
                    self.assertEqual(image.suffix, extension)
                    with Image.open(image) as im:
                        self.assertEqual(im.n_frames, 2)
                        for n in range(im.n_frames):
                            im.seek(n)
                            self.assertEqual(im.info["duration"], ms)

    def test_retimed_images_and_tracks_use_elapsed_time(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            old = self.clip(root/"old", [40, 60])
            new = self.clip(root/"new", [25, 25, 50])
            for path, xs in ((old, [0, 10]), (new, [0, 3, 10])):
                (path.parent/"tracks.json").write_text(json.dumps({
                    "cell": [4, 4], "pivot": [2, 3], "landmarks": ["hand"],
                    "frames": [{"points": {"hand": [x, 1]}} for x in xs]}))
            index = clip_preview(new, root/"review", "walk", before=old,
                                 tracks=new.parent/"tracks.json", before_tracks=old.parent/"tracks.json")
            review = json.loads(index.read_text())
            self.assertEqual(review["landmarks"]["hand"]["max_delta_px"], 7)
            # Loop closure uses the final hold. Retiming the comparison must not
            # subdivide either clip's distances or shorten its sample intervals.
            self.assertEqual(review["landmarks"]["hand"]["before"], {
                "vertical_range_px": 0, "path_length_px": 20, "peak_speed_px_s": 250,
                "segment_speeds_px_s": [250, 1000 / 6]})
            self.assertEqual(review["landmarks"]["hand"]["after"], {
                "vertical_range_px": 0, "path_length_px": 20, "peak_speed_px_s": 280,
                "segment_speeds_px_s": [120, 280, 200]})
            with Image.open(index.parent/review["comparison"]) as im:
                self.assertEqual(im.n_frames, 4)
                for i,(ms,old_red,new_red) in enumerate(((25,True,True),(15,True,False),
                                                         (10,False,False),(50,False,True))):
                    im.seek(i)
                    self.assertEqual(im.info["duration"], ms)
                    for panel,red in enumerate((old_red,new_red)):
                        self.assertEqual(im.convert("RGB").getpixel((panel*160+81,43)) == (255,80,30), red)

    def test_unequal_one_shots_hold_the_shorter_final_image_and_landmark(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            short = self.clip(root/"short", [20, 20])
            long = self.clip(root/"long", [30, 30, 20])
            for path, xs in ((short, [0, 3]), (long, [0, 3, 8])):
                data = json.loads(path.read_text())
                data["clips"]["walk"].update(loop=False, cycle_advance_px=0)
                path.write_text(json.dumps(data))
                (path.parent/"tracks.json").write_text(json.dumps({
                    "cell": [4, 4], "pivot": [2, 3], "landmarks": ["hand"],
                    "frames": [{"points": {"hand": [x, 1]}} for x in xs]}))
            for panel, (old, new) in enumerate(((short, long), (long, short))):
                index = clip_preview(new, root/f"review-{panel}", "walk", before=old,
                                     tracks=new.parent/"tracks.json", before_tracks=old.parent/"tracks.json")
                review = json.loads(index.read_text())
                self.assertEqual(review["comparison_duration_ms"], 80)
                self.assertEqual(review["before_duration_ms"], (40, 80)[panel])
                self.assertEqual(review["landmarks"]["hand"]["max_delta_px"], 5)
                with Image.open(index.parent/review["comparison"]) as im:
                    elapsed = 0
                    for i in range(im.n_frames):
                        im.seek(i)
                        last = im.convert("RGB")
                        elapsed += im.info["duration"]
                    self.assertEqual(elapsed, 80)
                    self.assertEqual(last.getpixel((panel*160+76, 38)), (40,160,30))
                    self.assertEqual(last.getpixel(((1-panel)*160+81, 43)), (255,80,30))

    def test_reject_different_total_durations_before_writing(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            first = self.clip(root/"first", [25, 25])
            second = self.clip(root/"second", [40, 40])
            with self.assertRaisesRegex(ValueError, "total duration"):
                clip_preview(first, root/"review", "walk", before=second)
            self.assertFalse((root/"review").exists())
