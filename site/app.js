const csvUrl = "data/vu_orkest_tickets.csv";
const svgNamespace = "http://www.w3.org/2000/svg";

function parseCsv(text) {
  const rows = text.trim().split(/\r?\n/);
  if (rows.length < 2) return [];
  const headers = rows[0].split(",");
  const required = ["measurement_time", "estimated_sold_seats", "available_seats", "sellable_capacity"];
  if (required.some((name) => !headers.includes(name))) {
    throw new Error("CSV mist verplichte kolommen.");
  }
  return rows.slice(1).filter(Boolean).map((line) => {
    const values = line.split(",");
    const row = Object.fromEntries(headers.map((header, index) => [header, values[index]]));
    const point = {
      time: row.measurement_time,
      sold: Number(row.estimated_sold_seats),
      available: Number(row.available_seats),
      capacity: Number(row.sellable_capacity),
    };
    if (!point.time || ![point.sold, point.available, point.capacity].every(Number.isFinite)) {
      throw new Error("CSV bevat een ongeldige meetregel.");
    }
    return point;
  }).sort((a, b) => a.time.localeCompare(b.time));
}

function formatNumber(value) {
  return new Intl.NumberFormat("nl-NL").format(value);
}

function formatTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) throw new Error("Ongeldige meetdatum.");
  return new Intl.DateTimeFormat("nl-NL", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  }).format(date);
}

function svgElement(name, attributes = {}) {
  const element = document.createElementNS(svgNamespace, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  return element;
}

function showStats(points) {
  const latest = points[points.length - 1];
  document.querySelector("#sold-value").textContent = formatNumber(latest.sold);
  document.querySelector("#capacity-value").textContent = formatNumber(latest.capacity);
  document.querySelector("#updated-value").textContent = formatTime(latest.time);
  document.querySelector("#available-foot").textContent = `beschikbare plaatsen: ${formatNumber(latest.available)}`;
  document.querySelector("#measurement-count").textContent =
    `${formatNumber(points.length)} ${points.length === 1 ? "meting" : "metingen"}`;

  const latestDate = latest.time.slice(0, 10);
  const previousDate = new Date(`${latestDate}T00:00:00Z`);
  previousDate.setUTCDate(previousDate.getUTCDate() - 1);
  const previousDateString = previousDate.toISOString().slice(0, 10);
  const previous = [...points].reverse().find((point) => point.time.slice(0, 10) === previousDateString);
  const change = previous ? latest.sold - previous.sold : null;
  document.querySelector("#daily-sales-value").textContent = change === null
    ? "—"
    : `${change > 0 ? "+" : ""}${formatNumber(change)}`;
}

function drawChart(points) {
  const svg = document.querySelector("#sales-chart");
  const emptyState = document.querySelector("#empty-state");
  const chartNote = document.querySelector("#chart-note");
  chartNote.hidden = points.length !== 1;
  if (points.length === 0) {
    emptyState.hidden = false;
    svg.setAttribute("aria-label", "Nog geen meetpunten voor de kaartverkoop");
    return;
  }

  const width = 920;
  const height = 350;
  const plot = { left: 58, right: 895, top: 26, bottom: 285 };
  const values = points.map((point) => point.sold);
  const spread = Math.max(10, Math.max(...values) - Math.min(...values));
  const minimum = Math.max(0, Math.floor((Math.min(...values) - spread * 0.18) / 10) * 10);
  const maximum = Math.ceil((Math.max(...values) + spread * 0.18) / 10) * 10 || 10;
  const x = (index) => plot.left + (points.length === 1 ? (plot.right - plot.left) / 2 : index * (plot.right - plot.left) / (points.length - 1));
  const y = (value) => plot.bottom - ((value - minimum) / (maximum - minimum)) * (plot.bottom - plot.top);
  const grid = svgElement("g");
  const defs = svgElement("defs");
  const gradient = svgElement("linearGradient", { id: "area-fill", x1: "0", x2: "0", y1: "0", y2: "1" });
  gradient.append(svgElement("stop", { offset: "0%", "stop-color": "#bd4d55", "stop-opacity": ".15" }));
  gradient.append(svgElement("stop", { offset: "100%", "stop-color": "#bd4d55", "stop-opacity": "0" }));
  defs.append(gradient);
  svg.append(defs);

  for (let tick = 0; tick <= 4; tick += 1) {
    const value = minimum + (maximum - minimum) * tick / 4;
    const tickY = y(value);
    grid.append(svgElement("line", { x1: plot.left, x2: plot.right, y1: tickY, y2: tickY, class: "chart-grid" }));
    const label = svgElement("text", { x: plot.left - 13, y: tickY + 4, "text-anchor": "end", class: "chart-axis-label" });
    label.textContent = formatNumber(Math.round(value));
    grid.append(label);
  }
  svg.append(grid);

  const coordinates = points.map((point, index) => [x(index), y(point.sold)]);
  const linePath = coordinates.map(([pointX, pointY], index) => `${index ? "L" : "M"}${pointX},${pointY}`).join(" ");
  const areaPath = `${linePath} L${coordinates[coordinates.length - 1][0]},${plot.bottom} L${coordinates[0][0]},${plot.bottom} Z`;
  svg.append(svgElement("path", { d: areaPath, class: "chart-area" }));
  svg.append(svgElement("path", { d: linePath, class: "chart-line" }));

  const candidateIndices = [...new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])];
  const seenDates = new Set();
  const labelIndices = candidateIndices.filter((index) => {
    const date = points[index].time.slice(0, 10);
    if (seenDates.has(date)) return false;
    seenDates.add(date);
    return true;
  });
  labelIndices.forEach((index) => {
    const pointX = x(index);
    const label = svgElement("text", {
      x: pointX, y: 322,
      "text-anchor": index === 0 ? "start" : index === points.length - 1 ? "end" : "middle",
      class: "chart-axis-label",
    });
    label.textContent = new Intl.DateTimeFormat("nl-NL", { day: "numeric", month: "short" }).format(new Date(points[index].time));
    svg.append(label);
  });

  const tooltip = document.querySelector("#chart-tooltip");
  coordinates.forEach(([pointX, pointY], index) => {
    const point = svgElement("circle", {
      cx: pointX, cy: pointY, r: points.length > 50 ? 3 : 4,
      class: "chart-point", tabindex: "0", role: "img",
      "aria-label": `${formatTime(points[index].time)}: ${formatNumber(points[index].sold)} tickets verkocht`,
    });
    const updateTooltip = () => {
      tooltip.textContent = `${formatTime(points[index].time)} · ${formatNumber(points[index].sold)} verkocht`;
      tooltip.hidden = false;
    };
    point.addEventListener("mouseenter", updateTooltip);
    point.addEventListener("focus", updateTooltip);
    point.addEventListener("mouseleave", () => { tooltip.hidden = true; });
    point.addEventListener("blur", () => { tooltip.hidden = true; });
    svg.append(point);
  });
  svg.setAttribute("aria-label", `Verkoopontwikkeling van ${formatNumber(points[0].sold)} naar ${formatNumber(points[points.length - 1].sold)} geschatte tickets`);
}

async function loadTracker() {
  try {
    const response = await fetch(csvUrl, { cache: "no-store" });
    if (!response.ok) throw new Error(`Meetgegevens laden mislukt (${response.status}).`);
    const points = parseCsv(await response.text());
    if (points.length) showStats(points);
    else {
      document.querySelector("#sold-value").textContent = "—";
      document.querySelector("#capacity-value").textContent = "—";
      document.querySelector("#updated-value").textContent = "—";
      document.querySelector("#available-foot").textContent = "beschikbare plaatsen: —";
      document.querySelector("#daily-sales-value").textContent = "—";
      document.querySelector("#measurement-count").textContent = "0 metingen";
    }
    drawChart(points);
  } catch (error) {
    console.error("Fout bij laden van de tickettracker:", error);
    document.querySelector("#load-error").hidden = false;
  }
}

loadTracker();
