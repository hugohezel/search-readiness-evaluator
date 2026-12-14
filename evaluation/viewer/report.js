const percent = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 1 });
export const number = new Intl.NumberFormat("en");
export const rate = (passed, decided) => decided ? percent.format(passed / decided) : "—";

const STATUS_ORDER = ["PASS", "FAIL", "UNSURE", "NOT_APPLICABLE", "ERROR", "WARN", "MISSING", "UNKNOWN"];
const SHORT_NAMES = { NOT_APPLICABLE: "N/A", MISSING: "Missing", UNKNOWN: "Unknown" };
const DECIDED = new Set(["PASS", "FAIL"]);
export const AGREEMENT_LABELS = new Map([
  ["PASS/PASS", "Both PASS"],
  ["FAIL/FAIL", "Both FAIL"],
  ["PASS/FAIL", "PASS / FAIL"],
  ["FAIL/PASS", "FAIL / PASS"],
  ["OTHER", "Other combination"],
]);

export function label(status) {
  return Object.hasOwn(SHORT_NAMES, status) ? SHORT_NAMES[status] : status;
}

function orderedStatuses(observed) {
  const statuses = STATUS_ORDER.filter(status => DECIDED.has(status) || observed.has(status));
  statuses.push(...Array.from(observed.keys()).filter(status => !STATUS_ORDER.includes(status)).sort());
  return statuses;
}

function increment(counts, status) {
  counts.set(status, (counts.get(status) || 0) + 1);
}

export function analyze(catalogue, records) {
  const totals = new Map();
  const checks = catalogue.map(definition => ({
    ...definition, counts: new Map(), rows: [],
  }));
  for (const record of records) {
    const passed = record.statuses.filter(status => status === "PASS").length;
    const failed = record.statuses.filter(status => status === "FAIL").length;
    record.statuses.forEach((status, index) => {
      const check = checks[index];
      const otherPassed = passed - Number(status === "PASS");
      const otherDecided = passed + failed - Number(status === "PASS" || status === "FAIL");
      const row = { record, status, otherPassed, otherDecided };
      check.rows.push(row);
      increment(totals, status);
      increment(check.counts, status);
    });
  }
  return { checks, records, totals, statuses: orderedStatuses(totals) };
}

function indexRecords(records) {
  const indexed = new Map();
  for (const record of records) {
    const key = JSON.stringify([record.repository, record.identifier]);
    indexed.set(key, indexed.has(key) ? null : record);
  }
  return indexed;
}

export function compareReports(checker, fuji) {
  const fujiRecords = indexRecords(fuji.records);
  const matches = [];
  let ambiguous = 0;
  for (const [key, checkerRecord] of indexRecords(checker.records)) {
    if (!fujiRecords.has(key)) continue;
    const fujiRecord = fujiRecords.get(key);
    if (checkerRecord && fujiRecord) matches.push([checkerRecord, fujiRecord]);
    else ambiguous++;
  }

  const observed = new Set();
  const pairs = [];
  const metrics = new Map(fuji.checks.map((metric, index) => [metric.id, { metric, index }]));
  checker.checks.forEach((check, checkerIndex) => {
    for (const metricId of new Set(check.fujiCounterparts || [])) {
      const definition = metrics.get(metricId);
      if (!definition) continue;
      const checkerCounts = new Map(), fujiCounts = new Map(), agreement = new Map();
      for (const [checkerRecord, fujiRecord] of matches) {
        const left = checkerRecord.statuses[checkerIndex];
        const right = fujiRecord.statuses[definition.index];
        increment(checkerCounts, left);
        increment(fujiCounts, right);
        observed.add(left);
        observed.add(right);
        const outcome = DECIDED.has(left) && DECIDED.has(right) ? `${left}/${right}` : "OTHER";
        increment(agreement, outcome);
      }
      pairs.push({ check, metric: definition.metric, checkerCounts, fujiCounts, agreement });
    }
  });
  return { count: matches.length, ambiguous, pairs, statuses: orderedStatuses(observed) };
}

export function reviewCsv(reports, blind) {
  const columns = ["repository", "file", "identifier", "source_url", "check_id", "question"];
  const extra = blind ? ["pass_rule", "manual_status", "note"] : ["status", "other_pass", "other_decided"];
  const table = [[...columns, ...extra]];
  for (const report of reports) {
    for (const check of report.checks) {
      const rows = blind ? report.audit[check.id].map(index => check.rows[index]) : check.rows;
      for (const { record, status, otherPassed, otherDecided } of rows) {
        const common = [report.repo.id, record.file, record.identifier, record.sourceUrl, check.id, check.question];
        table.push([...common, ...(blind ? [check.passRule, "", ""] : [status, otherPassed, otherDecided])]);
      }
    }
  }
  const quote = value => `"${String(value ?? "").replaceAll('"', '""')}"`;
  return table.map(row => row.map(quote).join(",")).join("\r\n");
}
