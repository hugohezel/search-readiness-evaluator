import { label, number } from "./report.js";

export function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

export function chartLegend(series, color = "status") {
  const legend = element("div", null, "legend");
  for (const [key, name] of series) {
    const item = element("span", name);
    item.dataset[color] = key;
    legend.append(item);
  }
  return legend;
}

function svg(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text != null) node.textContent = text;
  return node;
}

function tickStep(maximum) {
  const rough = Math.max(1, maximum / 4);
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  return magnitude * [1, 2, 5, 10].find(step => step * magnitude >= rough);
}

function chartFrame({ width, maximum, description, baseline = 175, bottom = 28 }) {
  const left = 64, right = 8, top = 23;
  const height = baseline + bottom;
  const tick = tickStep(maximum);
  const upper = Math.max(tick, Math.ceil(maximum / tick) * tick);
  const y = value => baseline - value / upper * (baseline - top);
  const chart = svg("svg", {
    viewBox: `0 0 ${width} ${height}`, "aria-label": description,
  });
  for (let value = 0; value <= upper; value += tick) {
    chart.append(
      svg("line", { x1: left, x2: width - right, y1: y(value), y2: y(value), class: "grid-line" }),
      svg("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end" }, number.format(value)),
    );
  }
  return { chart, left, plotWidth: width - left - right, baseline, height, y };
}

export function barChart({ checks, statuses }, description, barStatuses, openCases) {
  const angledLabels = checks.some(check => check.id.length > 7);
  const maximum = Math.max(...checks.flatMap(check => barStatuses.map(status => check.counts.get(status) || 0)));
  const { chart, left, plotWidth, baseline, height, y } = chartFrame({
    width: 1040, maximum, description, bottom: angledLabels ? 104 : 28,
  });
  chart.setAttribute("role", "group");
  chart.classList.toggle("angled-labels", angledLabels);
  const stepX = plotWidth / checks.length;
  const groupWidth = stepX * 0.8;
  const barStep = groupWidth / barStatuses.length;
  const barWidth = barStep * 0.88;
  const describedStatuses = [...new Set([...barStatuses, ...statuses])];
  checks.forEach((check, index) => {
    const x = left + (index + 0.5) * stepX;
    const counts = describedStatuses.map(status => `${label(status)} ${number.format(check.counts.get(status) || 0)}`).join(" · ");
    const title = `${check.id} · ${check.title}\n${counts}`;
    const group = svg("g", { class: "bar-group", tabindex: 0, role: "button", "aria-label": title });
    group.append(
      svg("title", {}, title),
      svg("rect", { class: "bar-target", x: x - stepX / 2, y: 0, width: stepX, height }),
    );
    barStatuses.forEach((status, barIndex) => {
      const center = x - groupWidth / 2 + (barIndex + 0.5) * barStep;
      const top = y(check.counts.get(status) || 0);
      group.append(svg("rect", {
        x: center - barWidth / 2, y: top, width: barWidth, height: baseline - top, rx: 1.6, "data-status": status,
      }));
    });
    const labelY = baseline + (angledLabels ? 12 : 19);
    const axisLabel = { x, y: labelY, "text-anchor": angledLabels ? "end" : "middle" };
    if (angledLabels) axisLabel.transform = `rotate(-55 ${x} ${labelY})`;
    group.append(svg("text", axisLabel, check.id));
    group.addEventListener("click", () => openCases(check));
    group.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openCases(check);
      }
    });
    chart.append(group);
  });
  return chart;
}

export function statusChart(totals, statuses) {
  const values = statuses.map(status => totals.get(status) || 0);
  const counts = statuses.map((status, index) => `${label(status)} ${number.format(values[index])}`);
  const { chart, left, plotWidth, baseline, y } = chartFrame({
    width: Math.max(560, statuses.length * 75 + 72),
    maximum: Math.max(...values),
    description: `Verdict counts by status. ${counts.join(", ")}`,
    baseline: 140,
  });
  chart.setAttribute("role", "img");
  chart.classList.add("status-chart");
  chart.style.minWidth = `${Math.max(295, statuses.length * 57 + 45)}px`;
  const stepX = plotWidth / statuses.length;
  const barWidth = Math.min(84, stepX * 0.58);
  statuses.forEach((status, index) => {
    const x = left + (index + 0.5) * stepX;
    const top = y(values[index]);
    const bar = svg("rect", {
      x: x - barWidth / 2, y: top, width: barWidth, height: baseline - top, rx: 2, "data-status": status,
    });
    bar.append(svg("title", {}, counts[index]));
    chart.append(
      bar,
      svg("text", { x, y: top - 7, "text-anchor": "middle", class: "bar-count" }, number.format(values[index])),
      svg("text", { x, y: baseline + 19, "text-anchor": "middle" }, label(status)),
    );
  });
  return chart;
}

function comparisonBar(name, counts, series, color) {
  const bar = element("div", null, "comparison-bar");
  const descriptions = [];
  for (const [key, caption] of series) {
    const count = counts.get(key);
    if (!count) continue;
    const description = `${caption} ${number.format(count)}`;
    const segment = element("span");
    segment.dataset[color] = key;
    segment.style.flexGrow = count;
    descriptions.push(description);
    bar.append(segment);
  }
  bar.title = [name, ...descriptions].join("\n");
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", `${name} · ${descriptions.join(" · ")}`);
  return bar;
}

export function comparisonChart({ pairs, count }, { title, guide, series, bars, color = "status" }) {
  const panel = element("section", null, "panel comparison-panel");
  const header = element("div");
  header.append(element("h3", title), element("p", guide, "comparison-guide"), chartLegend(series, color));
  const body = element("div");
  const scale = element("div", null, "comparison-scale");
  const limits = element("span", null, "comparison-limits");
  limits.append(element("span", "0"), element("span", number.format(count)));
  scale.append(element("span", "Number of records"), limits);
  body.append(scale);

  for (const pair of pairs) {
    const { check, metric } = pair;
    const pairLabel = element("div", null, "comparison-pair");
    const checkId = element("strong", check.id);
    checkId.title = check.title;
    const metricId = element("span", metric.id);
    metricId.title = metric.title;
    pairLabel.append(checkId, metricId);
    const plots = element("div", null, "comparison-bars");
    for (const [name, counts] of bars(pair)) {
      plots.append(comparisonBar(`${check.id} / ${metric.id} · ${name}`, counts, series, color));
    }
    const row = element("div", null, "comparison-row");
    row.append(pairLabel, plots);
    body.append(row);
  }
  panel.append(header, body);
  return panel;
}
