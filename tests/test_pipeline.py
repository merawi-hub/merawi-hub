import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from scripts.streak_calculator import (
    calculate_streaks,
    normalize_activity,
    update_history,
)
from scripts.streak_dashboard import (
    build_metrics,
    build_svg,
    compute_monthly_totals,
    contribution_level,
    generate_dashboard,
)


class TestStreakCalculator(unittest.TestCase):
    def test_normalize_activity_accepts_list_and_dict(self):
        from_list = normalize_activity({
            "daily_contributions": [
                {"date": "2026-12-01", "count": 3},
                {"date": "2026-12-02", "contributionCount": 5},
            ]
        })
        from_dict = normalize_activity({
            "daily_contributions": {"2026-12-01": 3, "2026-12-02": 5}
        })
        self.assertEqual(from_list, {"2026-12-01": 3, "2026-12-02": 5})
        self.assertEqual(from_dict, from_list)

    def test_calculate_streaks_active_and_longest(self):
        daily = {
            "2026-11-20": 2,
            "2026-11-21": 1,
            "2026-11-22": 4,
            "2026-11-25": 0,
            "2026-11-30": 3,
            "2026-12-01": 2,
        }
        current, longest = calculate_streaks(daily, date(2026, 12, 2))
        self.assertEqual(current, 2)
        self.assertEqual(longest, 3)

    def test_update_history_preserves_history_and_updates_active_period(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            history_file = tmp_dir / "streak-history.json"
            activity_file = tmp_dir / "activity.json"

            history_file.write_text(
                json.dumps({
                    "username": "merawi-hub",
                    "longest_streak": 2,
                    "daily_contributions": {
                        "2025-01-01": 5,
                        "2026-11-30": 2,
                        "2026-12-01": 3,
                    },
                    "streak_history": [
                        {
                            "start_date": "2025-01-01",
                            "end_date": "2025-01-01",
                            "days": 1,
                        },
                        {
                            "start_date": "2026-11-30",
                            "end_date": "2026-12-01",
                            "days": 2,
                        },
                    ],
                }),
                encoding="utf-8",
            )

            activity_file.write_text(
                json.dumps({
                    "username": "merawi-hub",
                    "daily_contributions": [
                        {"date": "2026-12-01", "count": 3},
                        {"date": "2026-12-02", "count": 4},
                    ],
                }),
                encoding="utf-8",
            )

            update_history(str(activity_file), str(history_file))
            updated = json.loads(history_file.read_text(encoding="utf-8"))

            self.assertEqual(updated["daily_contributions"]["2025-01-01"], 5)
            self.assertEqual(updated["daily_contributions"]["2026-12-02"], 4)
            self.assertEqual(updated["longest_streak"], 3)
            self.assertEqual(len(updated["streak_history"]), 2)
            self.assertEqual(
                updated["streak_history"][1],
                {
                    "start_date": "2026-11-30",
                    "end_date": "2026-12-02",
                    "days": 3,
                },
            )

    def test_malformed_and_missing_inputs_raise_useful_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            missing = tmp_dir / "missing.json"
            bad_json = tmp_dir / "bad.json"
            bad_json.write_text("{not valid json", encoding="utf-8")

            with self.assertRaises(FileNotFoundError):
                update_history(str(missing), str(tmp_dir / "out.json"))

            with self.assertRaises(ValueError):
                update_history(str(bad_json), str(tmp_dir / "out.json"))


class TestStreakDashboard(unittest.TestCase):
    def test_contribution_levels(self):
        self.assertEqual(contribution_level(0), 0)
        self.assertEqual(contribution_level(1), 1)
        self.assertEqual(contribution_level(5), 2)
        self.assertEqual(contribution_level(10), 3)
        self.assertEqual(contribution_level(11), 4)

    def test_monthly_totals_across_year_and_leap_year(self):
        contributions = {
            date(2024, 2, 29): 6,
            date(2024, 3, 1): 4,
            date(2025, 1, 15): 10,
        }
        totals = compute_monthly_totals(contributions, date(2025, 1, 31), 12)
        self.assertEqual(len(totals), 12)
        self.assertEqual(totals[0], (2024, 2, 6))
        self.assertEqual(totals[1], (2024, 3, 4))
        self.assertEqual(totals[-1], (2025, 1, 10))

    def test_svg_generation_and_xml_escaping(self):
        sample_data = {
            "username": "user<test>&1",
            "timezone": "Africa/Addis_Ababa",
            "current_streak": 2,
            "longest_streak": 7,
            "daily_contributions": {
                "2026-11-01": 0,
                "2026-12-01": 5,
                "2026-12-02": 12,
            },
            "earned_milestones": [
                {"milestone_days": 7, "earned_at": "2026-11-24"}
            ],
        }
        metrics = build_metrics(sample_data)
        self.assertEqual(metrics.total_365, 17)
        self.assertEqual(metrics.active_days, 2)
        self.assertEqual(metrics.best_day, (date(2026, 12, 2), 12))

        svg_text = build_svg(metrics)
        root = ET.fromstring(svg_text)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")

    def test_end_to_end_pipeline_with_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            activity_file = tmp_dir / "activity.json"
            history_file = tmp_dir / "streak-history.json"
            svg_file = tmp_dir / "streak-dashboard.svg"

            activity_file.write_text(
                json.dumps({
                    "username": "merawi-hub",
                    "daily_contributions": [
                        {"date": "2026-12-01", "count": 4},
                        {"date": "2026-12-02", "count": 8},
                    ],
                }),
                encoding="utf-8",
            )

            update_history(str(activity_file), str(history_file))
            metrics = generate_dashboard(history_file, svg_file)

            self.assertEqual(metrics.total_365, 12)
            self.assertTrue(svg_file.exists())
            ET.parse(svg_file)


if __name__ == "__main__":
    unittest.main()
