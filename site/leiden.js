const csvUrl = "data/leidse_schouwburg_tickets.csv";

function formatNumber(value) {
  return new Intl.NumberFormat("nl-NL").format(value);
}

async function loadEstimate() {
  try {
    const response = await fetch(csvUrl, { cache: "no-store" });
    if (!response.ok) throw new Error(`Meetgegevens laden mislukt (${response.status}).`);

    const [headerLine, ...lines] = (await response.text()).trim().split(/\r?\n/);
    const headers = headerLine.split(",");
    const rows = lines.filter(Boolean).map((line) => {
      const values = line.split(",");
      return Object.fromEntries(headers.map((header, index) => [header, values[index]]));
    });
    const latest = rows[rows.length - 1];
    if (!latest) throw new Error("De meetgegevens bevatten geen meetregels.");

    const soldMin = Number(latest.estimated_sold_min);
    const soldMax = Number(latest.estimated_sold_max);
    const seats = Number(latest.total_seats);
    const measuredAt = new Date(latest.measurement_time);
    if (
      ![soldMin, soldMax, seats].every(Number.isInteger)
      || soldMin < 0 || soldMax < soldMin || seats < soldMax
      || Number.isNaN(measuredAt.getTime())
    ) {
      throw new Error("De meetgegevens bevatten een ongeldige meetregel.");
    }

    document.querySelector("#sold-range").textContent =
      `${formatNumber(soldMin)}–${formatNumber(soldMax)}`;
    document.querySelector("#seat-count").textContent = formatNumber(seats);
    document.querySelector("#other-range").textContent =
      `${formatNumber(seats - soldMax)}–${formatNumber(seats - soldMin)}`;
    document.querySelector("#measured-value").textContent = new Intl.DateTimeFormat("nl-NL", {
      day: "2-digit", month: "2-digit", year: "numeric",
    }).format(measuredAt);
  } catch (error) {
    console.error("Fout bij laden van de Leidse tickettracker:", error);
    document.querySelector("#load-error").hidden = false;
  }
}

loadEstimate();
