"""Tests for post.py — the overlay pass that writes the HUD onto each frame.

Needs the render dependencies (OpenCV, Pillow, NumPy), so unlike test_fetch.py this one
runs after `pip install -r skyline/requirements.txt`:

    python -m unittest discover -s skyline -v

These cover the parts that fail silently rather than loudly: a label drifting off the edge
of the image, or the rounded corners and vignette inverting. Nothing here checks that the
result looks good — only that it lands where it is supposed to.
"""
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post  # noqa: E402

W, H = 1120, 440


def canvas():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    return im, ImageDraw.Draw(im)


class Plural(unittest.TestCase):
    def test_singular(self):
        self.assertEqual(post.plural(1, "day"), "1 day")

    def test_plural(self):
        self.assertEqual(post.plural(2, "day"), "2 days")

    def test_zero_is_plural(self):
        self.assertEqual(post.plural(0, "day"), "0 days")

    def test_thousands_are_grouped(self):
        self.assertEqual(post.plural(1234, "day"), "1,234 days")


class TagPlacement(unittest.TestCase):
    """`bounds` is what keeps a label on the image when its bar sits near an edge."""

    def setUp(self):
        self.im, self.d = canvas()

    def test_a_tag_past_the_right_edge_is_pulled_back(self):
        x0, y0, x1, y1 = post.tag(self.d, W - 20, 100, "peak_day 400 · Aug 28",
                                  post.AMBER, bounds=W)
        self.assertLessEqual(x1, W - 12)
        self.assertGreaterEqual(x0, 12)

    def test_a_tag_past_the_left_edge_is_pushed_in(self):
        x0, _, x1, _ = post.tag(self.d, -200, 100, "today 9", post.EMERALD, bounds=W)
        self.assertGreaterEqual(x0, 12)
        self.assertLessEqual(x1, W - 12)

    def test_without_bounds_a_tag_is_left_where_it_is_put(self):
        x0, _, _, _ = post.tag(self.d, 300, 100, "today 9", post.EMERALD)
        self.assertEqual(x0, 300)

    def test_right_anchor_ends_at_the_given_x(self):
        x0, _, x1, _ = post.tag(self.d, 800, 100, "today 9", post.EMERALD, anchor="rs")
        self.assertEqual(x1, 800)
        self.assertLess(x0, x1)

    def test_a_longer_label_is_wider(self):
        narrow = post.tag_size(self.d, "today 9")[0]
        wide = post.tag_size(self.d, "peak_day 400 · Aug 28")[0]
        self.assertGreater(wide, narrow)

    def test_the_box_is_actually_painted(self):
        im, d = canvas()
        x0, y0, x1, y1 = post.tag(d, 400, 200, "today 9", post.EMERALD)
        px = im.getpixel((int(x0 + 3), int(y0 + 3)))
        self.assertEqual(px[:3], post.EMERALD)


class Brackets(unittest.TestCase):
    def test_the_frame_is_padded_outwards(self):
        _, d = canvas()
        box = (400, 200, 500, 300)
        x0, y0, x1, y1 = post.brackets(d, box, post.AMBER, pad=7)
        self.assertEqual((x0, y0, x1, y1), (393, 193, 507, 307))


class Masks(unittest.TestCase):
    def test_rounded_alpha_clears_the_corners_and_fills_the_middle(self):
        a = post.rounded_alpha(100, 200, 20)
        self.assertEqual(a.shape, (100, 200))
        self.assertLess(int(a[0, 0]), 40)        # corner cut away
        self.assertEqual(int(a[50, 100]), 255)   # middle solid
        self.assertEqual(int(a[50, 0]), 255)     # mid-edge solid

    def test_vignette_is_brightest_in_the_middle(self):
        v = post.vignette(200, 400)
        self.assertEqual(v.shape, (200, 400))
        self.assertGreater(int(v[100, 200]), int(v[0, 0]))
        self.assertGreater(int(v[100, 200]), int(v[-1, -1]))
        self.assertLessEqual(int(v.max()), 255)

    def test_vignette_strength_is_adjustable(self):
        weak = post.vignette(200, 400, amount=0.1)
        strong = post.vignette(200, 400, amount=0.6)
        self.assertGreater(int(weak[0, 0]), int(strong[0, 0]))


class Hud(unittest.TestCase):
    def test_the_stats_are_drawn_somewhere_visible(self):
        data = {"total_last_year": 2076, "current_streak": 7, "longest_streak": 19,
                "longest_streak_scope": "all-time", "today": "2026-12-22", "login": "mijaleta"}
        layer = post.static_hud((W, H), data)
        self.assertEqual(layer.size, (W, H))
        painted = np.asarray(layer)[..., 3] > 0
        self.assertTrue(painted.any(), "the HUD layer came out empty")
        # everything in this layer belongs in the lower band, over the floor
        rows = np.where(painted.any(axis=1))[0]
        self.assertGreater(int(rows.min()), H // 2)


class RenderGuard(unittest.TestCase):
    """The picture's equivalent of fetch.py's markup guard: a dead render must not publish."""

    def frames(self, n=8, lit=True, moving=True):
        # one fixed pattern, so frames differ only when the camera is said to move
        bars = np.random.default_rng(0).integers(60, 255, (H // 2 - 60, W, 3), dtype=np.uint8)
        out = []
        for i in range(n):
            a = np.zeros((H, W, 3), np.uint8)
            if lit:
                a[60:H // 2] = np.roll(bars, (i * 40) if moving else 0, axis=1)
            a[H - 60:, 40:300] = 230   # the HUD survives even when the 3D pass dies
            out.append(Image.fromarray(a, "RGB"))
        return out

    def test_a_healthy_render_passes(self):
        post.check(self.frames(), (W, H))

    def test_a_black_skyline_raises(self):
        with self.assertRaises(RuntimeError) as cm:
            post.check(self.frames(lit=False), (W, H))
        self.assertIn("3D render failed", str(cm.exception))

    def test_identical_frames_raise(self):
        with self.assertRaises(RuntimeError) as cm:
            post.check(self.frames(moving=False), (W, H))
        self.assertIn("identical", str(cm.exception))

    def test_a_single_frame_is_not_called_frozen(self):
        """--only renders one frame; that is not a broken animation."""
        post.check(self.frames(n=1), (W, H))


class WrittenFiles(unittest.TestCase):
    """check() inspects frames in memory; verify_written() inspects the bytes on disk."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.frames = [Image.fromarray(
            np.random.default_rng(i).integers(0, 255, (H, W, 3), dtype=np.uint8), "RGB")
            for i in range(6)]

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def animation(self, name="a.webp"):
        p = os.path.join(self.dir, name)
        self.frames[0].save(p, save_all=True, append_images=self.frames[1:],
                            duration=67, loop=0, quality=82, method=4)
        return p

    def test_a_complete_animation_passes(self):
        post.verify_written(self.animation(), self.frames, (W, H))

    def test_a_single_frame_still_passes(self):
        p = os.path.join(self.dir, "s.webp")
        self.frames[0].save(p, quality=88, method=6)
        post.verify_written(p, self.frames[:1], (W, H))

    def test_a_truncated_file_raises(self):
        p = self.animation()
        whole = open(p, "rb").read()
        open(p, "wb").write(whole[: int(len(whole) * 0.6)])
        with self.assertRaises(Exception):
            post.verify_written(p, self.frames, (W, H))

    def test_a_short_animation_raises(self):
        p = os.path.join(self.dir, "short.webp")
        self.frames[0].save(p, save_all=True, append_images=self.frames[1:3],
                            duration=67, loop=0, quality=82, method=4)
        with self.assertRaises(RuntimeError) as cm:
            post.verify_written(p, self.frames, (W, H))
        self.assertIn("frames", str(cm.exception))

    def test_the_wrong_size_raises(self):
        p = os.path.join(self.dir, "small.webp")
        self.frames[0].resize((W // 2, H // 2)).save(p, quality=82)
        with self.assertRaises(RuntimeError) as cm:
            post.verify_written(p, self.frames[:1], (W, H))
        self.assertIn("expected", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
