#!/usr/bin/env python3
"""Append one estimated ticket-sales measurement from the public Tixly seat map."""

import csv
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

EVENT_ID = 123787
SEAT_MAP_URL = f"https://tix.concertgebouw.nl/nl/buyingflow/hallsvg/{EVENT_ID}/0/"
TAKEN_SEATS_URL = (
    "https://tix.concertgebouw.nl/nl/buyingflow/takenseats/"
    f"?eventId={EVENT_ID}&groupId=0&subscriptionId=0&split=false"
)
RESERVED_SEATS = 150
PODIUM_PRICE_ZONE = "4"
PODIUM_MAX_Y = 600
DATA_FILE = Path(__file__).resolve().parents[1] / "site" / "data" / "vu_orkest_tickets.csv"
CSV_FIELDS = (
    "measurement_time",
    "date",
    "estimated_sold_seats",
    "available_seats",
    "sellable_capacity",
    "source",
)
MATRIX_RE = re.compile(
    r"matrix\(\s*[-+.\deE]+\s*,\s*[-+.\deE]+\s*,\s*[-+.\deE]+\s*,\s*[-+.\deE]+\s*,"
    r"\s*([-+.\deE]+)\s*,\s*([-+.\deE]+)\s*\)"
)


@dataclass(frozen=True)
class Seat:
    seat_id: str
    status: str
    price_zone: str
    y: float


def parse_seats(svg: str, unavailable_ids: set[str]) -> list[Seat]:
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as error:
        raise ValueError("Seat-map response is not valid SVG/XML.") from error

    seats = []
    for element in root.iter():
        if not element.tag.endswith("g"):
            continue
        classes = set(element.get("class", "").split())
        if "seat" not in classes:
            continue

        seat_id = element.get("id", "")
        if not seat_id.startswith("SID-"):
            raise ValueError("A seat has a missing or unrecognized identifier.")
        transform = element.get("transform", "")
        match = MATRIX_RE.search(transform)
        if not match:
            raise ValueError("A seat has an unrecognized position transform.")
        seats.append(
            Seat(
                seat_id=seat_id.removeprefix("SID-"),
                status="occ" if seat_id.removeprefix("SID-") in unavailable_ids else "clk",
                price_zone=element.get("data-price-zone-id", ""),
                y=float(match.group(2)),
            )
        )

    if not seats:
        raise ValueError("No seats were found in the public seat map.")
    if len({seat.seat_id for seat in seats}) != len(seats):
        raise ValueError("The public seat map contains duplicate seat identifiers.")
    return seats


def estimate_sales(seats: list[Seat], reserved_seats: int = RESERVED_SEATS) -> tuple[int, int, int]:
    if reserved_seats < 0:
        raise ValueError("Reserved seat count cannot be negative.")
    sellable_seats = [
        seat for seat in seats
        if not (seat.price_zone == PODIUM_PRICE_ZONE and seat.y < PODIUM_MAX_Y)
    ]
    if not sellable_seats:
        raise ValueError("No sellable seats remain after excluding the podium.")

    available = sum(seat.status == "clk" for seat in sellable_seats)
    capacity = len(sellable_seats) - reserved_seats
    estimated_sold = capacity - available
    if capacity < 0 or estimated_sold < 0:
        raise ValueError(
            "The public seat map does not support the configured reserved-seat estimate."
        )
    return estimated_sold, available, capacity


def fetch_seat_map() -> str:
    request = urllib.request.Request(
        SEAT_MAP_URL,
        headers={
            "Accept": "image/svg+xml",
            "User-Agent": "VU-Orkest-Ticket-Tracker/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"Seat-map request failed with HTTP {response.status}.")
        return response.read().decode("utf-8")


def fetch_unavailable_seat_ids() -> set[str]:
    request = urllib.request.Request(
        TAKEN_SEATS_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "VU-Orkest-Ticket-Tracker/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"Unavailable-seat request failed with HTTP {response.status}.")
        payload = json.load(response)

    unavailable_ids = payload.get("si") if isinstance(payload, dict) else None
    if not isinstance(unavailable_ids, list) or not all(
        isinstance(seat_id, int) for seat_id in unavailable_ids
    ):
        raise ValueError("The public unavailable-seat response has an unexpected format.")
    return {str(seat_id) for seat_id in unavailable_ids}


def append_measurement(path: Path = DATA_FILE) -> tuple[int, int, int]:
    unavailable_ids = fetch_unavailable_seat_ids()
    seats = parse_seats(fetch_seat_map(), unavailable_ids)
    estimated_sold, available, capacity = estimate_sales(seats)
    now = datetime.now(ZoneInfo("Europe/Amsterdam"))
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0

    with path.open("a", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow(
            {
                "measurement_time": now.isoformat(timespec="seconds"),
                "date": now.strftime("%Y-%m-%d"),
                "estimated_sold_seats": estimated_sold,
                "available_seats": available,
                "sellable_capacity": capacity,
                "source": "automatic",
            }
        )
    return estimated_sold, available, capacity


if __name__ == "__main__":
    sold, available, capacity = append_measurement()
    print(
        f"Measurement saved: estimated sold={sold}, "
        f"available={available}, sellable capacity={capacity}"
    )
