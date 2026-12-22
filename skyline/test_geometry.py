"""Tests for geometry.py — where each day sits and how tall and bright its bar is.

Stdlib only, so these run alongside test_fetch.py before Blender is installed.

This is the arithmetic that can be wrong while everything still looks fine: post.py's guard
asks whether something rendered, not whether the right thing rendered, and the bars carry no
labels, so a misplaced or miscoloured one is invisible unless you go looking.
"""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geometry  # noqa: E402


def days(counts, start="2026-01-04"):          # 2026-01-04 is a Sunday
    d0 = dt.date.fromisoformat(start)
    return [{"date": (d0 + dt.timedelta(days=i)).isoformat(), "count": c}
            for i, c in enumerate(counts)]


class Rows(unittest.TestCase):
    def test_sunday_is_the_top_row(self):
        self.assertEqual(geometry.row(dt.date(2026, 1, 4)), 0)

    def test_saturday_is_the_bottom_row(self):
        self.assertEqual(geometry.row(dt.date(2026, 1, 10)), 6)

    def test_sunday_sits_behind_saturday(self):
        self.assertGreater(geometry.y_of(0), geometry.y_of(6))


class Cells(unittest.TestCase):
    def test_a_year_lays_out_week_by_week(self):
        c = geometry.cells(days([0] * 21))
        self.assertEqual([w for w, _, _ in c][:8], [0, 0, 0, 0, 0, 0, 0, 1])
        self.assertEqual([r for _, r, _ in c][:8], [0, 1, 2, 3, 4, 5, 6, 0])

    def test_a_calendar_starting_mid_week_keeps_its_row(self):
        """GitHub's grid starts on a Sunday, so a Wednesday start belongs in row 3 of week 0."""
        c = geometry.cells(days([0] * 7, start="2026-01-07"))   # a Wednesday
        self.assertEqual(c[0][:2], (0, 3))
        self.assertEqual(c[4][:2], (1, 0))                      # the following Sunday

    def test_every_day_is_placed(self):
        self.assertEqual(len(geometry.cells(days([1] * 365))), 365)


class Columns(unittest.TestCase):
    def test_the_grid_is_centred_on_the_origin(self):
        weeks = 53
        self.assertAlmostEqual(geometry.x_of(0, weeks), -geometry.x_of(weeks - 1, weeks))

    def test_weeks_run_left_to_right(self):
        self.assertLess(geometry.x_of(0, 53), geometry.x_of(52, 53))


class Height(unittest.TestCase):
    def test_an_empty_day_is_flat_not_absent(self):
        self.assertEqual(geometry.height(0, 400), geometry.FLAT)

    def test_the_busiest_day_reaches_full_height(self):
        self.assertAlmostEqual(geometry.height(400, 400), geometry.HMIN + geometry.HMAX)

    def test_taller_is_always_busier(self):
        hs = [geometry.height(c, 400) for c in (1, 5, 20, 100, 400)]
        self.assertEqual(hs, sorted(hs))

    def test_a_quiet_day_survives_an_outlier(self):
        """The point of the log scale: linearly, 1 against 400 would be a quarter of a percent."""
        self.assertGreater(geometry.height(1, 400) / geometry.height(400, 400), 0.1)

    def test_a_single_contribution_year_does_not_divide_by_zero(self):
        self.assertAlmostEqual(geometry.height(1, 1), geometry.HMIN + geometry.HMAX)


class Shading(unittest.TestCase):
    def test_quartiles_of_a_known_spread(self):
        self.assertEqual(geometry.quartiles(range(1, 9)), (3, 5, 7))

    def test_empty_days_are_ignored_when_choosing_cut_points(self):
        self.assertEqual(geometry.quartiles([0] * 50 + list(range(1, 9))), (3, 5, 7))

    def test_bands_run_from_empty_to_busiest(self):
        q = (3, 5, 7)
        self.assertEqual([geometry.shade(c, q) for c in (0, 1, 3, 4, 5, 6, 7, 8)],
                         [0, 1, 1, 2, 2, 3, 3, 4])

    def test_an_outlier_does_not_flatten_the_rest(self):
        """Why this exists instead of GitHub's contributionLevel: one huge day must not
        push every ordinary day into the lightest band."""
        counts = list(range(1, 21)) + [400]
        q = geometry.quartiles(counts)
        ordinary = {geometry.shade(c, q) for c in range(1, 21)}
        self.assertEqual(ordinary, {1, 2, 3, 4})
        self.assertEqual(geometry.shade(400, q), 4)

    def test_a_calendar_with_no_contributions_does_not_crash(self):
        q = geometry.quartiles([0, 0, 0])
        self.assertEqual(geometry.shade(0, q), 0)


if __name__ == "__main__":
    unittest.main()
