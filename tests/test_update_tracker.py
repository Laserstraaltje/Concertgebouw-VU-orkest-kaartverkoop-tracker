import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from update_tracker import Seat, estimate_sales, parse_seats


class ParseSeatsTests(unittest.TestCase):
    def test_applies_taken_seat_ids_to_map(self):
        svg = """<svg xmlns="http://www.w3.org/2000/svg">
          <g id="SID-10" class="seat s-s" data-price-zone-id="3" transform="matrix(1,0,0,1,10,700)"/>
          <g id="SID-20" class="seat s-s" data-price-zone-id="4" transform="matrix(1,0,0,1,20,20)"/>
        </svg>"""
        self.assertEqual(
            parse_seats(svg, {"20"}),
            [Seat("10", "clk", "3", 700.0), Seat("20", "occ", "4", 20.0)],
        )

    def test_rejects_seat_without_id(self):
        svg = '<svg><g class="seat s-s" transform="matrix(1,0,0,1,0,700)"/></svg>'
        with self.assertRaisesRegex(ValueError, "identifier"):
            parse_seats(svg, set())


class EstimateSalesTests(unittest.TestCase):
    def test_excludes_podium_and_reserved_places_from_sales_estimate(self):
        seats = [
            Seat("1", "occ", "4", 20),   # Unopened podium seat: never treated as sold.
            Seat("2", "clk", "4", 20),   # Also excluded if podium seats are released later.
            Seat("3", "clk", "3", 700),
            Seat("4", "clk", "3", 700),
            Seat("5", "occ", "3", 700),
            Seat("6", "occ", "3", 700),
        ]
        self.assertEqual(estimate_sales(seats, reserved_seats=1), (1, 2, 3))

    def test_rejects_reserved_count_that_exceeds_sellable_capacity(self):
        with self.assertRaisesRegex(ValueError, "reserved-seat estimate"):
            estimate_sales([Seat("1", "clk", "3", 700)], reserved_seats=2)

    def test_uses_the_configured_reserved_seat_estimate_by_default(self):
        seats = [Seat(str(index), "occ", "3", 700) for index in range(200)]
        seats.append(Seat("available", "clk", "3", 700))
        self.assertEqual(estimate_sales(seats), (0, 1, 1))


if __name__ == "__main__":
    unittest.main()
