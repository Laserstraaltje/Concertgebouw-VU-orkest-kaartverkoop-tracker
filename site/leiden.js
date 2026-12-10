const csvUrl = "data/leidse_schouwburg_tickets.csv";
const svgNamespace = "http://www.w3.org/2000/svg";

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

function parseCsv(text) {
  const rows = text.trim().split(/\r?\n/);
  if (rows.length < 2) return [];
  const headers = rows[0].split(",");
  const required = ["measurement_time", "estimated_sold_min", "estimated_sold_max", "total_seats"];
  if (required.some((name) => !headers.includes(name))) {
    throw new Error("CSV mist verplichte kolommen.");
  }
  return rows.slice(1).filter(Boolean).map((line) => {
    const values = line.split(",");
    const row = Object.fromEntries(headers.map((header, index) => [header, values[index]]));
    const point = {
      time: row.measurement_time,
      soldMin: Number(row.estimated_sold_min),
      soldMax: Number(row.estimated_sold_max),
      total: Number(row.total_seats),
    };
    if (
      !point.time
      || ![point.soldMin, point.soldMax, point.total].every(Number.isInteger)
      || point.soldMin < 0
      || point.soldMax < point.soldMin
      || point.total < point.soldMax
      || Number.isNaN(new Date(point.time).getTime())
    ) {
      throw new Error("CSV bevat een ongeldige meetregel.");
    }
    return point;
  }).sort((a, b) => a.time.localeCompare(b.time));
}

function svgElement(name, attributes = {}) {
  const element = document.createElementNS(svgNamespace, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  return element;
}

function drawChart(points) {
  const svg = document.querySelector("#sales-chart");
  const emptyState = document.querySelector("#empty-state");
  const chartNote = document.querySelector("#chart-note");
  svg.replaceChildren();
  chartNote.hidden = points.length !== 1;
  if (points.length === 0) {
    emptyState.hidden = false;
    svg.setAttribute("aria-label", "Nog geen meetpunten voor de kaartverkoop");
    return;
  }
  emptyState.hidden = true;

  const plot = { left: 58, right: 895, top: 26, bottom: 285 };
  const values = points.flatMap((point) => [point.soldMin, point.soldMax]);
  const spread = Math.max(10, Math.max(...values) - Math.min(...values));
  const minimum = Math.max(0, Math.floor((Math.min(...values) - spread * 0.18) / 10) * 10);
  const maximum = Math.ceil((Math.max(...values) + spread * 0.18) / 10) * 10 || 10;
  const x = (index) => plot.left + (
    points.length === 1 ? (plot.right - plot.left) / 2 : index * (plot.right - plot.left) / (points.length - 1)
  );
  const y = (value) => plot.bottom - ((value - minimum) / (maximum - minimum)) * (plot.bottom - plot.top);

  const defs = svgElement("defs");
  const gradient = svgElement("linearGradient", { id: "area-fill", x1: "0", x2: "0", y1: "0", y2: "1" });
  gradient.append(svgElement("stop", { offset: "0%", "stop-color": "#bd4d55", "stop-opacity": ".15" }));
  gradient.append(svgElement("stop", { offset: "100%", "stop-color": "#bd4d55", "stop-opacity": "0" }));
  defs.append(gradient);
  svg.append(defs);

  const grid = svgElement("g");
  for (let tick = 0; tick <= 4; tick += 1) {
    const value = minimum + (maximum - minimum) * tick / 4;
    const tickY = y(value);
    grid.append(svgElement("line", {
      x1: plot.left, x2: plot.right, y1: tickY, y2: tickY, class: "chart-grid",
    }));
    const label = svgElement("text", {
      x: plot.left - 13, y: tickY + 4, "text-anchor": "end", class: "chart-axis-label",
    });
    label.textContent = formatNumber(Math.round(value));
    grid.append(label);
  }
  svg.append(grid);

  const coordinates = points.map((point, index) => [x(index), y((point.soldMin + point.soldMax) / 2)]);
  const linePath = coordinates
    .map(([pointX, pointY], index) => `${index ? "L" : "M"}${pointX},${pointY}`)
    .join(" ");
  const areaPath = `${linePath} L${coordinates[coordinates.length - 1][0]},${plot.bottom} L${coordinates[0][0]},${plot.bottom} Z`;
  svg.append(svgElement("path", { d: areaPath, class: "chart-area" }));
  svg.append(svgElement("path", { d: linePath, class: "chart-line" }));

  const candidateIndices = [...new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])];
  const seenDates = new Set();
  candidateIndices.forEach((index) => {
    const date = points[index].time.slice(0, 10);
    if (seenDates.has(date)) return;
    seenDates.add(date);
    const label = svgElement("text", {
      x: x(index), y: 322,
      "text-anchor": index === 0 ? "start" : index === points.length - 1 ? "end" : "middle",
      class: "chart-axis-label",
    });
    label.textContent = new Intl.DateTimeFormat("nl-NL", { day: "numeric", month: "short" })
      .format(new Date(points[index].time));
    svg.append(label);
  });

  const tooltip = document.querySelector("#chart-tooltip");
  coordinates.forEach(([pointX, pointY], index) => {
    const point = points[index];
    if (point.soldMin !== point.soldMax) {
      svg.append(svgElement("line", {
        x1: pointX, x2: pointX, y1: y(point.soldMin), y2: y(point.soldMax),
        stroke: "#bd4d55", "stroke-width": "2",
      }));
    }
    const circle = svgElement("circle", {
      cx: pointX, cy: pointY, r: points.length > 50 ? 3 : 4,
      class: "chart-point", tabindex: "0", role: "img",
      "aria-label": `${formatTime(point.time)}: ${formatNumber(point.soldMin)}–${formatNumber(point.soldMax)} tickets geschat verkocht`,
    });
    const updateTooltip = () => {
      const estimate = point.soldMin === point.soldMax
        ? formatNumber(point.soldMax)
        : `${formatNumber(point.soldMin)}–${formatNumber(point.soldMax)}`;
      tooltip.textContent = `${formatTime(point.time)} · ${estimate} geschat verkocht`;
      tooltip.hidden = false;
    };
    circle.addEventListener("mouseenter", updateTooltip);
    circle.addEventListener("focus", updateTooltip);
    circle.addEventListener("mouseleave", () => { tooltip.hidden = true; });
    circle.addEventListener("blur", () => { tooltip.hidden = true; });
    svg.append(circle);
  });
  svg.setAttribute(
    "aria-label",
    `Verkoopontwikkeling van ${formatNumber(points[0].soldMin)}–${formatNumber(points[0].soldMax)} naar ${formatNumber(points[points.length - 1].soldMin)}–${formatNumber(points[points.length - 1].soldMax)} geschatte tickets`,
  );
}

async function loadTracker() {
  try {
    const response = await fetch(csvUrl, { cache: "no-store" });
    if (!response.ok) throw new Error(`Meetgegevens laden mislukt (${response.status}).`);
    const points = parseCsv(await response.text());
    if (points.length) {
      const latest = points[points.length - 1];
      document.querySelector("#sold-range").textContent = latest.soldMin === latest.soldMax
        ? formatNumber(latest.soldMax)
        : `${formatNumber(latest.soldMin)}–${formatNumber(latest.soldMax)}`;
      document.querySelector("#seat-count").textContent = formatNumber(latest.total);
      document.querySelector("#other-range").textContent =
        `${formatNumber(latest.total - latest.soldMax)}–${formatNumber(latest.total - latest.soldMin)}`;
      document.querySelector("#measured-value").textContent = formatTime(latest.time);
    }
    drawChart(points);
  } catch (error) {
    console.error("Fout bij laden van de Leidse tickettracker:", error);
    document.querySelector("#load-error").hidden = false;
  }
}

loadTracker();
