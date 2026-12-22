"""Tests for fetch.py — the stage that decides what numbers the skyline shows.

Run from the repository root:

    python -m unittest discover -s skyline -v

No network and no Blender: the calendar fragment is synthesised to the same shape
github.com/users/LOGIN/contributions returns.
"""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch  # noqa: E402

START = dt.date(2026, 1, 1)


def calendar_html(counts, tip_tag="tool-tip", phrase="{n} contribution{s} on {date}",
                  empty_phrase="No contributions on {date}"):
    """Build a calendar fragment. The non-default arguments stand in for upstream markup drift."""
    tds, tips = [], []
    for i, c in enumerate(counts):
        date = (START + dt.timedelta(days=i)).isoformat()
        cid = f"contribution-day-component-{i}"
        tds.append(f'<td data-date="{date}" id="{cid}" data-level="{0 if c == 0 else min(4, 1 + c // 3)}">')
        text = (empty_phrase if c == 0 else phrase).format(n=c, s="" if c == 1 else "s", date=date)
        tips.append(f'<{tip_tag} for="{cid}">{text}</{tip_tag}>')
    return "".join(tds) + "".join(tips)


class PublicCalendarParsing(unittest.TestCase):
    """Counts come from an undocumented tooltip, so drift must fail rather than read as zero."""

    def setUp(self):
        self._http = fetch.http

    def tearDown(self):
        fetch.http = self._http

    def parse(self, html):
        fetch.http = lambda url, data=None, headers=None: html.encode()
        return fetch.from_public_page("someone")

    def test_reads_a_normal_calendar(self):
        counts = [i % 7 for i in range(365)]
        days, history, scope = self.parse(calendar_html(counts))
        self.assertEqual(len(days), 365)
        self.assertEqual(sum(d["count"] for d in days), sum(counts))
        self.assertEqual(scope, "last-year")
        self.assertEqual(history[days[0]["date"]], days[0]["count"])

    def test_reads_a_singular_day(self):
        days, _, _ = self.parse(calendar_html([1] + [0] * 364))
        self.assertEqual(days[0]["count"], 1)

    def test_thousands_separator(self):
        html = calendar_html([0] * 365).replace(
            "No contributions on 2026-01-01", "1,234 contributions on 2026-01-01")
        days, _, _ = self.parse(html)
        self.assertEqual(days[0]["count"], 1234)

    def test_an_account_with_no_contributions_is_not_an_error(self):
        """Every day reading "No contributions" is a real answer, not broken markup."""
        days, _, _ = self.parse(calendar_html([0] * 365))
        self.assertEqual(sum(d["count"] for d in days), 0)

    def test_renamed_tooltip_element_raises(self):
        """Regression: this used to yield a full year of zeros and publish over a good image."""
        with self.assertRaises(RuntimeError) as cm:
            self.parse(calendar_html([5] * 365, tip_tag="gh-tip"))
        self.assertIn("markup has changed", str(cm.exception))

    def test_reworded_tooltip_raises(self):
        with self.assertRaises(RuntimeError) as cm:
            self.parse(calendar_html([5] * 365, phrase="{n} commits on {date}"))
        self.assertIn("markup has changed", str(cm.exception))

    def test_short_calendar_raises(self):
        with self.assertRaises(RuntimeError):
            self.parse(calendar_html([1] * 10))


class Streaks(unittest.TestCase):
    def history(self, counts, start=START):
        return {(start + dt.timedelta(days=i)).isoformat(): c for i, c in enumerate(counts)}

    def test_longest_run_is_found(self):
        h = self.history([1, 1, 1, 0, 1, 1])
        self.assertEqual(fetch.streaks(h, "2026-01-06")[1], 3)

    def test_current_streak_counts_back_from_today(self):
        h = self.history([1, 1, 0, 1, 1, 1])
        cur, _ = fetch.streaks(h, "2026-01-06")
        self.assertEqual(cur, 3)

    def test_an_empty_today_does_not_end_the_streak(self):
        """A run is still live early in the day, before anything has been pushed."""
        h = self.history([1, 1, 1, 0])
        self.assertEqual(fetch.streaks(h, "2026-01-04")[0], 3)

    def test_two_empty_days_do_end_it(self):
        h = self.history([1, 1, 1, 0, 0])
        self.assertEqual(fetch.streaks(h, "2026-01-05")[0], 0)

    def test_days_after_today_are_ignored(self):
        h = self.history([1, 1, 1, 1, 1])
        cur, best = fetch.streaks(h, "2026-01-03")
        self.assertEqual((cur, best), (3, 3))

    def test_a_gap_in_the_dates_breaks_the_run(self):
        """Missing keys are not the same as a zero day."""
        h = {"2026-01-01": 1, "2026-01-02": 1, "2026-03-01": 1}
        self.assertEqual(fetch.streaks(h, "2026-03-01")[1], 2)

    def test_no_contributions_at_all(self):
        self.assertEqual(fetch.streaks(self.history([0, 0, 0]), "2026-01-03"), (0, 0))


class Build(unittest.TestCase):
    def test_summary_fields(self):
        days = [{"date": (START + dt.timedelta(days=i)).isoformat(), "count": c, "level": 0}
                for i, c in enumerate([1, 9, 0, 4])]
        data = fetch.build("someone", days, {d["date"]: d["count"] for d in days}, "all-time")
        self.assertEqual(data["total_last_year"], 14)
        self.assertEqual(data["peak"], {"date": "2026-01-02", "count": 9})
        self.assertEqual(data["today"], "2026-01-04")
        self.assertEqual(data["longest_streak_scope"], "all-time")

    def test_peak_prefers_the_most_recent_of_equal_days(self):
        days = [{"date": (START + dt.timedelta(days=i)).isoformat(), "count": c, "level": 0}
                for i, c in enumerate([7, 3, 7])]
        data = fetch.build("someone", days, {d["date"]: d["count"] for d in days}, "all-time")
        self.assertEqual(data["peak"]["date"], "2026-01-03")


if __name__ == "__main__":
    unittest.main()
