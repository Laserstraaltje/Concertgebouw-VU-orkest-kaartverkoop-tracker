import sys
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from update_leiden_tracker import append_measurement, estimate_sales, parse_availability


class EstimateLeidenSalesTests(unittest.TestCase):
    def test_counts_only_the_change_since_the_manual_baseline(self):
        self.assertEqual(estimate_sales(483, 834, 533, 834), 101)
        self.assertEqual(estimate_sales(533, 834, 533, 834), 51)

    def test_does_not_count_available_seats_released_after_the_baseline(self):
        self.assertEqual(estimate_sales(600, 834, 533, 834), 0)

    def test_parses_public_availability_by_seat_rank(self):
        availability = {
            "sections": [
                {"section": 0, "rank": 10000, "av": 387, "tot": 597},
                {"section": 0, "rank": 10001, "av": 99, "tot": 154},
                {"section": 0, "rank": 10002, "av": 47, "tot": 59},
                {"section": 0, "rank": 10005, "av": 0, "tot": 24},
            ]
        }
        self.assertEqual(parse_availability(availability), (533, 834))

    def test_rejects_missing_or_inconsistent_seat_counts(self):
        with self.assertRaisesRegex(ValueError, "no seat availability"):
            parse_availability({"sections": []})
        with self.assertRaisesRegex(ValueError, "invalid seat counts"):
            parse_availability({"sections": [{"section": 0, "rank": 1, "av": 3, "tot": 2}]})

    def test_rejects_duplicate_section_ranks(self):
        sections = [
            {"section": 0, "rank": 1, "av": 1, "tot": 2},
            {"section": 0, "rank": 1, "av": 1, "tot": 2},
        ]
        with self.assertRaisesRegex(ValueError, "duplicate seat section"):
            parse_availability({"sections": sections})

    def test_rejects_a_changed_capacity_since_baseline(self):
        with self.assertRaisesRegex(ValueError, "capacity changed"):
            estimate_sales(400, 800, 500, 834)

    def test_starts_at_51_and_appends_only_changes_since_today(self):
        event_page = (
            '<a href="https://apps.ticketmatic.com/widgets/demo/addtickets?event=25282">'
            "Bestellen</a>"
        )
        widget_page = (
            'VU-Orkest speelt Prokofjev 5 '
            '"configs":{"global":{"account":{"name":"Venue","id":"account"}}} '
            '"events":[{"id":"event-id"}]'
        )
        payloads = [
            {"sections": [{"section": 0, "rank": 1, "av": 533, "tot": 834}]},
            {"sections": [{"section": 0, "rank": 1, "av": 483, "tot": 834}]},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tickets.csv"
            path.write_text(
                "measurement_time,estimated_sold_min,estimated_sold_max,total_seats,source\n"
                "2026-12-02T16:27:00+01:00,0,20,834,opening_estimate\n",
                encoding="utf-8",
            )
            with patch(
                "update_leiden_tracker.fetch_text",
                side_effect=[event_page, widget_page, event_page, widget_page],
            ), patch("update_leiden_tracker.fetch_availability", side_effect=payloads):
                self.assertEqual(append_measurement(path), (51, 533, 834))
                self.assertEqual(append_measurement(path), (101, 483, 834))

            with path.open(encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["source"], "manual_baseline")
        self.assertEqual(rows[0]["estimated_sold_min"], "51")
        self.assertEqual(rows[1]["estimated_sold_min"], "101")


if __name__ == "__main__":
    unittest.main()
