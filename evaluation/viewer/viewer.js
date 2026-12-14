import { AGREEMENT_LABELS, analyze, compareReports, label, number, rate, reviewCsv } from "./report.js";
import { barChart, chartLegend, comparisonChart, element, statusChart } from "./charts.js";

const EVALUATOR_TOOL = "search-readiness-evaluator";
const EVALUATOR_NAME = "Search Readiness Evaluator";
const byId = id => document.getElementById(id);
const dialog = byId("inspector");
let loading, detailRequest;
let activeCheck, activeTool, selectedRow;

function api(path, params) {
  return `/api/${path}?${new URLSearchParams(params)}`;
}

async function readJson(url, signal) {
  const response = await fetch(url, { signal });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

function metrics(report, unit) {
  const { checks, records, totals } = report;
  const passed = totals.get("PASS") || 0;
  const decided = passed + (totals.get("FAIL") || 0);
  const total = records.length * checks.length;
  const cards = element("div", null, "metrics");
  for (const [title, value, caption] of [
    ["Records", number.format(records.length), `${unit} per record · ${number.format(checks.length)}`],
    ["Pass rate", rate(passed, decided), `${number.format(passed)} passed out of ${number.format(decided)} definitive verdicts`],
    ["Definitive verdicts", rate(decided, total), `${number.format(decided)} of ${number.format(total)} verdicts are PASS or FAIL`],
  ]) {
    const card = element("div");
    card.append(element("p", title, "metric-label"), element("strong", value), element("p", caption));
    cards.append(card);
  }
  return cards;
}

function chartPanel(title, axis, chart, legendStatuses = []) {
  const panel = element("div", null, "panel chart-panel");
  const heading = element("div", null, "section-heading");
  heading.append(element("h4", title));
  if (legendStatuses.length) {
    heading.append(chartLegend(legendStatuses.map(status => [status, label(status)])));
  }
  const scroll = element("div", null, "bar-scroll");
  scroll.append(chart);
  panel.append(heading, element("p", axis, "axis-caption"), scroll);
  return panel;
}

function renderReport(report, tool, statuses, exportReports = []) {
  const repo = report.repo;
  const name = repo?.name || "All repositories";
  const group = element("section", null, "report-group");
  const heading = element("div", null, "section-heading report-heading");
  const title = element("div");
  title.append(element("h3", name));
  if (repo) title.append(element("p", repo.path, "path"));
  heading.append(title);
  if (exportReports.length) {
    const menu = byId("export-menu").content.firstElementChild.cloneNode(true);
    menu.querySelector(".export-all").addEventListener("click", () => downloadCsv(exportReports, false, menu));
    menu.querySelector(".export-audit").addEventListener("click", () => downloadCsv(exportReports, true, menu));
    heading.append(menu);
  }
  const unit = tool === "fuji" ? "Metrics" : "Checks";
  const chartTitle = tool === "fuji" ? "PASS and FAIL by metric" : "Verdicts by check";
  const barStatuses = ["PASS", "FAIL"];
  if (tool === EVALUATOR_TOOL) barStatuses.push("UNSURE", "NOT_APPLICABLE");
  const chart = barChart(report, chartTitle, barStatuses, check => openCases(check, tool, name));
  group.append(
    heading,
    metrics(report, unit),
    chartPanel(chartTitle, "Number of records", chart, barStatuses),
    chartPanel("Counts by verdict", "Number of verdicts", statusChart(report.totals, statuses)),
  );
  return group;
}

async function loadTool(tool, signal) {
  const section = byId(tool);
  const state = section.querySelector(".load-state");
  const warnings = section.querySelector(".warnings");
  const dashboard = section.querySelector(".reports");
  dashboard.replaceChildren();
  warnings.hidden = true;
  state.hidden = false;
  state.textContent = "Loading results…";
  try {
    const { checks, repositories } = await readJson(api("overview", { tool }), signal);
    if (signal.aborted) return;
    const skipped = repositories.flatMap(repo => repo.skipped.map(item =>
      element("li", `${repo.path}/${item.file} · ${item.reason}`)));
    if (skipped.length) {
      warnings.querySelector("summary").textContent = `Skipped files (${number.format(skipped.length)})`;
      warnings.querySelector("ul").replaceChildren(...skipped);
      warnings.hidden = false;
    }
    const reports = repositories.filter(repo => repo.records.length).map(({ id, name, path, records, audit }) => {
      const repo = { id, name, path };
      return { ...analyze(checks, records.map(record => ({ ...record, repo }))), repo, audit };
    });
    if (!reports.length) {
      state.textContent = "No readable evaluation results found. Select Refresh after saving results.";
      return;
    }

    const overall = analyze(checks, reports.flatMap(report => report.records));
    const includeExport = tool === EVALUATOR_TOOL;
    dashboard.append(
      renderReport(overall, tool, overall.statuses, includeExport ? reports : []),
      ...reports.map(report => renderReport(report, tool, overall.statuses, includeExport ? [report] : [])),
    );
    state.hidden = true;
    return overall;
  } catch (error) {
    if (!signal.aborted) state.textContent = `Could not load results. ${error.message}`;
  }
}

function renderComparison(checker, fuji, state, results) {
  if (!checker || !fuji) {
    state.textContent = "Comparison requires readable results from both tools.";
    return;
  }
  const comparison = compareReports(checker, fuji);
  if (!comparison.count) {
    state.textContent = "Could not match any records unambiguously by repository and identifier.";
    return;
  }
  if (!comparison.pairs.length) {
    state.textContent = "None of the loaded F-UJI metrics map to a check.";
    return;
  }

  const sample = element("p",
    `Matched records (${number.format(comparison.count)}) · Check–metric pairs (${number.format(comparison.pairs.length)})`,
    "comparison-sample");
  const method = element("p",
    `Records are matched by repository and original identifier. The ${EVALUATOR_NAME} catalogue defines the pairs. Each check and metric uses its own scoring rules.`,
    "comparison-guide");
  const charts = element("div", null, "comparison-charts");
  charts.append(
    comparisonChart(comparison, {
      title: "Verdict distribution",
      guide: `Each pair shows ${EVALUATOR_NAME} on top and F-UJI below.`,
      series: comparison.statuses.map(status => [status, label(status)]),
      bars: pair => [[EVALUATOR_NAME, pair.checkerCounts], ["F-UJI", pair.fujiCounts]],
    }),
    comparisonChart(comparison, {
      title: "Agreement and differences by record",
      guide: `The order is ${EVALUATOR_NAME} / F-UJI. “Other combination” covers pairs with at least one verdict outside PASS and FAIL.`,
      series: AGREEMENT_LABELS,
      bars: pair => [["Verdict pairs", pair.agreement]],
      color: "outcome",
    }),
  );
  results.append(sample, method);
  if (comparison.ambiguous) {
    results.append(element("p", `Skipped duplicate repository and identifier pairs · ${number.format(comparison.ambiguous)}`,
      "comparison-guide"));
  }
  results.append(charts);
  state.hidden = true;
}

async function loadResults() {
  loading?.abort();
  loading = new AbortController();
  const { signal } = loading;
  if (dialog.open) dialog.close();
  const state = byId("comparison-state");
  const results = byId("comparison-results");
  state.textContent = "Loading results from both tools…";
  state.hidden = false;
  results.replaceChildren();
  try {
    const [checker, fuji] = await Promise.all([loadTool(EVALUATOR_TOOL, signal), loadTool("fuji", signal)]);
    if (!signal.aborted) renderComparison(checker, fuji, state, results);
  } catch (error) {
    if (!signal.aborted) state.textContent = `Could not load the comparison. ${error.message}`;
  }
}

function openCases(check, tool, scope) {
  activeCheck = check;
  activeTool = tool;
  selectedRow = null;
  byId("case-code").textContent = check.id;
  byId("case-title").textContent = check.title;
  byId("case-question").textContent = check.question || "";
  byId("case-question").hidden = !check.question;
  byId("case-scope").textContent = scope;
  byId("search").value = "";
  if (!dialog.open) dialog.showModal();
  renderCaseList();
}

function renderCaseList() {
  const search = byId("search").value.trim().toLowerCase();
  const rows = activeCheck.rows.filter(row => row.record.identifier.toLowerCase().includes(search));
  byId("case-count").textContent = number.format(rows.length);
  const list = byId("case-list");
  const buttons = rows.map(row => {
    const button = element("button", null, "case-row");
    button.append(element("span", row.record.identifier, "case-id"),
      element("small", `${row.record.repo.name} · ${label(row.status)} · ${rate(row.otherPassed, row.otherDecided)}`));
    button.setAttribute("aria-pressed", String(row === selectedRow));
    button.addEventListener("click", () => inspectRow(row, button));
    return button;
  });
  list.replaceChildren(...buttons);
  list.scrollTop = 0;
  if (!rows.length) {
    selectedRow = null;
    detailRequest?.abort();
    byId("record-detail").textContent = "No records match your search.";
  } else if (!rows.includes(selectedRow)) {
    inspectRow(rows[0], buttons[0]);
  }
}

function link(text, href) {
  const a = element("a", text);
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function disclosure(title, content) {
  const details = element("details", null, "disclosure");
  details.append(element("summary", title), content);
  return details;
}

function showCheckerDetail(content, detail, status) {
  const summary = element("p", detail.summary || "No explanation was saved for this check.", "explanation");
  content.replaceChildren(summary);
  const first = detail.evidence[0];
  const reason = first?.reason || first?.message;
  if (first?.status === status && reason && reason !== detail.summary) {
    content.append(element("blockquote", reason));
  }
  if (detail.passRule) content.append(disclosure("Pass rule", element("p", detail.passRule)));
  if (detail.evidenceCount) {
    const count = detail.evidence.length === detail.evidenceCount ? detail.evidenceCount : `${detail.evidence.length} of ${detail.evidenceCount}`;
    const evidence = element("pre", JSON.stringify(detail.evidence, null, 2));
    content.append(disclosure(`Evidence (${count})`, evidence));
  }
  if (detail.steps.length) {
    const steps = element("ol");
    steps.append(...detail.steps.map(step => element("li", step)));
    content.append(disclosure(`Check steps (${detail.steps.length})`, steps));
  }
}

async function inspectRow(row, button) {
  detailRequest?.abort();
  detailRequest = new AbortController();
  const { signal } = detailRequest;
  selectedRow = row;
  byId("case-list").querySelector('[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
  button.setAttribute("aria-pressed", "true");
  const { record, status, otherPassed, otherDecided } = row;
  const tool = activeTool;
  const params = { tool, repository: record.repo.id, file: record.file };
  const pane = byId("record-detail");
  const badge = element("span", label(status), "verdict");
  badge.dataset.status = status;
  const links = element("div", null, "record-links");
  if (/^https?:\/\//i.test(record.sourceUrl)) links.append(link("Source metadata ↗", record.sourceUrl));
  links.append(link("Full JSON ↗", api("file", params)));
  const unit = tool === "fuji" ? "metrics" : "checks";
  const score = element("p", otherDecided
    ? `Other ${unit} with a definitive verdict · ${otherPassed}/${otherDecided} PASS (${rate(otherPassed, otherDecided)})`
    : `No other ${unit} had a definitive verdict.`);
  const content = element("div", "Loading evidence…");
  pane.replaceChildren(badge, element("h3", record.identifier), score, links, content);
  pane.scrollTop = 0;
  try {
    const detail = await readJson(api("check", { ...params, check: activeCheck.id }), signal);
    if (tool === "fuji") {
      const evidence = Object.keys(detail.metric).length
        ? disclosure("F-UJI metric result", element("pre", JSON.stringify(detail.metric, null, 2)))
        : element("p", "No details were saved for this metric.");
      content.replaceChildren(evidence);
    } else {
      showCheckerDetail(content, detail, status);
    }
    const provenance = [detail.version, detail.evaluatedAt, record.file].filter(Boolean).join(" · ");
    content.append(element("p", provenance, "provenance"));
  } catch (error) {
    if (!signal.aborted) content.textContent = `Could not load evidence. ${error.message}`;
  }
}

function downloadCsv(reports, blind, menu) {
  const csv = reviewCsv(reports, blind);
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv, "\r\n"], { type: "text/csv;charset=utf-8" }));
  const download = element("a");
  download.href = url;
  const scope = reports.length === 1 ? reports[0].repo.id.split("/").at(-1) : EVALUATOR_TOOL;
  download.download = `${scope}-${blind ? "manual-audit" : "results"}.csv`;
  download.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  menu.open = false;
}

byId("refresh").addEventListener("click", loadResults);
byId("search").addEventListener("input", renderCaseList);
byId("close").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => detailRequest?.abort());
loadResults();
