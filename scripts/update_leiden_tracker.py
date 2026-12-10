#!/usr/bin/env python3
"""Append an estimated ticket-sales measurement from the public Ticketmatic seat map."""

import csv
import json
import re
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
from zoneinfo import ZoneInfo

EVENT_PAGE_URL = (
    "https://leidseschouwburg-stadsgehoorzaal.nl/voorstelling/"
    "vu-orkest-vu-orkest-speelt-prokofjev-5/"
)
EXPECTED_TICKET_EVENT_ID = "25282"
EXPECTED_EVENT_TITLE = "VU-Orkest speelt Prokofjev 5"
BASELINE_SOLD = 51
RESERVED_SEATS = 150
DATA_FILE = (
    Path(__file__).resolve().parents[1]
    / "site"
    / "data"
    / "leidse_schouwburg_tickets.csv"
)
CSV_FIELDS = (
    "measurement_time",
    "estimated_sold_min",
    "estimated_sold_max",
    "available_seats",
    "reserved_seats",
    "total_seats",
    "source",
)
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
ACCOUNT_ID_RE = re.compile(
    r'"configs"\s*:\s*\{\s*"global"\s*:\s*\{\s*"account"\s*:\s*\{'
    r'\s*"name"\s*:\s*"[^"]*"\s*,\s*"id"\s*:\s*"([^"]+)"'
)
EVENT_ID_RE = re.compile(r'"events"\s*:\s*\[\s*\{\s*"id"\s*:\s*"([^"]+)"')


class TicketLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ticket_urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if not href:
            return
        parsed = urlsplit(href)
        if (
            parsed.hostname == "apps.ticketmatic.com"
            and parsed.path.endswith("/addtickets")
        ):
            self.ticket_urls.append(href)


def fetch_text(url: str, accept: str) -> str:
    request = urllib.request.Request(
        url,
        headers={"Accept": accept, "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"Request failed with HTTP {response.status}: {url}")
        return response.read().decode("utf-8")


def ticket_widget_url(event_page: str) -> str:
    parser = TicketLinkParser()
    parser.feed(event_page)
    for url in parser.ticket_urls:
        event_ids = parse_qs(urlsplit(url).query).get("event", [])
        if event_ids == [EXPECTED_TICKET_EVENT_ID]:
            return url
    raise ValueError("The public event page has no matching Ticketmatic link.")


def parse_widget_ids(widget_page: str) -> tuple[str, str]:
    if EXPECTED_EVENT_TITLE not in widget_page:
        raise ValueError("Ticketmatic returned a page for an unexpected event.")
    account_match = ACCOUNT_ID_RE.search(widget_page)
    event_match = EVENT_ID_RE.search(widget_page)
    if not account_match or not event_match:
        raise ValueError("Ticketmatic page is missing public event configuration.")
    return account_match.group(1), event_match.group(1)


def fetch_availability(account_id: str, event_id: str) -> dict:
    url = (
        "https://apps.ticketmatic.com/widgets/backend/"
        f"{quote(account_id, safe='')}/nl/eventseatingplan/"
        f"{quote(event_id, safe='')}/availability/0"
    )
    return json.loads(fetch_text(url, "application/json"))


def parse_availability(availability: dict) -> tuple[int, int]:
    sections = availability.get("sections") if isinstance(availability, dict) else None
    if not isinstance(sections, list) or not sections:
        raise ValueError("Ticketmatic returned no seat availability sections.")

    available = 0
    total = 0
    seen_sections = set()
    for section in sections:
        if not isinstance(section, dict):
            raise ValueError("Ticketmatic returned an invalid seat section.")
        section_id = section.get("section")
        rank_id = section.get("rank")
        section_available = section.get("av")
        section_total = section.get("tot")
        if (
            not isinstance(section_id, int)
            or isinstance(section_id, bool)
            or not isinstance(rank_id, int)
            or isinstance(rank_id, bool)
            or not isinstance(section_available, int)
            or isinstance(section_available, bool)
            or not isinstance(section_total, int)
            or isinstance(section_total, bool)
            or section_available < 0
            or section_total < 0
            or section_available > section_total
        ):
            raise ValueError("Ticketmatic returned invalid seat counts.")
        key = (section_id, rank_id)
        if key in seen_sections:
            raise ValueError("Ticketmatic returned a duplicate seat section.")
        seen_sections.add(key)
        available += section_available
        total += section_total

    return available, total


def estimate_sales(
    available: int,
    total: int,
    baseline_available: int,
    baseline_total: int,
    baseline_sold: int = BASELINE_SOLD,
) -> int:
    values = (available, total, baseline_available, baseline_total, baseline_sold)
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in values):
        raise ValueError("Seat counts and the baseline must be non-negative integers.")
    if total != baseline_total:
        raise ValueError("Mapped seat capacity changed since the baseline measurement.")
    if available > total or baseline_available > baseline_total:
        raise ValueError("Available seat count exceeds mapped capacity.")
    return max(0, baseline_sold + baseline_available - available)


def read_measurements(path: Path) -> list[dict[str, str]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open("r", encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def write_measurements(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def append_measurement(path: Path = DATA_FILE) -> tuple[int, int, int]:
    event_page = fetch_text(EVENT_PAGE_URL, "text/html")
    widget_page = fetch_text(ticket_widget_url(event_page), "text/html")
    account_id, event_id = parse_widget_ids(widget_page)
    availability = fetch_availability(account_id, event_id)
    available, total = parse_availability(availability)

    now = datetime.now(ZoneInfo("Europe/Amsterdam"))
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = read_measurements(path)
    baseline_rows = [row for row in rows if row.get("source") == "manual_baseline"]
    if not baseline_rows:
        estimated_sold = BASELINE_SOLD
        measurement = {
            "measurement_time": now.isoformat(timespec="seconds"),
            "estimated_sold_min": estimated_sold,
            "estimated_sold_max": estimated_sold,
            "available_seats": available,
            "reserved_seats": RESERVED_SEATS,
            "total_seats": total,
            "source": "manual_baseline",
        }
        write_measurements(path, [measurement])
    else:
        if len(baseline_rows) != 1:
            raise ValueError("The Leidse tracker must contain exactly one baseline row.")
        baseline = baseline_rows[0]
        try:
            baseline_available = int(baseline["available_seats"])
            baseline_total = int(baseline["total_seats"])
            baseline_sold = int(baseline["estimated_sold_max"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("The Leidse tracker baseline is incomplete.") from error
        estimated_sold = estimate_sales(
            available,
            total,
            baseline_available,
            baseline_total,
            baseline_sold,
        )
        measurement = {
            "measurement_time": now.isoformat(timespec="seconds"),
            "estimated_sold_min": estimated_sold,
            "estimated_sold_max": estimated_sold,
            "available_seats": available,
            "reserved_seats": RESERVED_SEATS,
            "total_seats": total,
            "source": "ticketmatic_delta_estimate",
        }
        rows.append(measurement)
        write_measurements(path, rows)

    return estimated_sold, available, total


if __name__ == "__main__":
    sold, available, total = append_measurement()
    print(
        f"Measurement saved: estimated sold since baseline={sold}, "
        f"available={available}, reserved={RESERVED_SEATS}, total={total}"
    )
