const form = document.getElementById("record-form");
const referenceInput = document.getElementById("record-reference");
const submitButton = document.getElementById("submit-button");
const statusOutput = document.getElementById("status");
const repositoryOutputLabel = document.getElementById("repository-output-label");
const repositoryOutput = document.getElementById("repository-output");
const responsePanel = document.getElementById("response-panel");
const responseDialog = document.getElementById("response-dialog");
const responseSizeToggle = document.getElementById("response-size-toggle");
const responsePlaceholder = document.createElement("div");
const groupList = document.getElementById("check-groups");
const checksOutput = document.getElementById("group-checks");
const scoreOutput = document.getElementById("score-output");
const AGGREGATORS = "aggregators";
const AGGREGATOR_RULE = "This check passes if the aggregator returns a record ID for the dataset’s DOI. It fails if the dataset has no DOI or the aggregator confirms there is no matching record. A service error or an invalid reply gives ERROR.";
const ruleSentenceSegmenter = typeof Intl.Segmenter === "function"
  ? new Intl.Segmenter("en", {granularity: "sentence"})
  : null;
const FINDING_ICONS = {PASS: "✓", FAIL: "✗", UNSURE: "?"};
const FIELD_NAMES = {
  titles: "Title", descriptions: "Description", dataset_ids: "Dataset identifier", input: "Requested identifier",
  terms: "Subject term", controlled_subjects: "Controlled subject", files: "File", actors: "Actor",
  actor_ids: "Actor identifier", institutions: "Institution", dates: "Date", spatial: "Location",
  temporal: "Time coverage", variables: "Variable", entities: "Studied entity", data_types: "Data type",
  representations: "Representation", production_items: "Production item", production_text: "Production text",
  relations: "Relationship", relation_targets: "Related identifier",
};
const checkPanels = new Map();
let previewCatalogue;
let currentChecks = [];
let currentAggregators = [];
let selectedGroupId;
let pageScrollBeforeExpand = 0;
let responseResizeAnimation;
let rawFields = [];
const rawPointers = new Map();
const mappedMatches = new Map();
let highlightedFields = [];

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function statusBadge(status, icon) {
  if (!status) return document.createTextNode("");
  if (status === "RUNNING") {
    const spinner = element("span", "check-spinner");
    spinner.setAttribute("role", "status");
    spinner.setAttribute("aria-label", "Check in progress");
    spinner.title = "Check in progress";
    return spinner;
  }
  const badge = element("span", `check-${status.toLowerCase()}`, icon ?? `[${status}]`);
  if (icon) {
    badge.setAttribute("role", "img");
    badge.setAttribute("aria-label", status);
    badge.title = status;
  }
  return badge;
}

function renderScore() {
  const applicable = currentChecks.filter((check) => check.status !== "NOT_APPLICABLE");
  const passed = applicable.filter((check) => check.status === "PASS").length;
  const hasResults = currentChecks.some((check) => check.status && check.status !== "RUNNING");
  scoreOutput.textContent = `${hasResults ? passed : "—"} / ${applicable.length} PASS`;
}

function fact(list, label, content) {
  list.append(element("dt", null, label), content);
}

function nativePath(parts) {
  return parts.map((key, index) => {
    if (typeof key === "number") return `[${key}]`;
    if (!key || /[.\[\]]/.test(key)) return `[${JSON.stringify(key)}]`;
    return index ? "." + key : key;
  }).join("");
}

function fieldLink(path, pointer = false) {
  const entry = pointer && rawPointers.get(path);
  const label = entry ? nativePath(entry.path) : path;
  const button = element("button", "mapped-field-link", label || "Whole record");
  button.type = "button";
  button.dataset.path = path;
  if (pointer) button.dataset.pointer = "true";
  button.setAttribute("aria-controls", "repository-output");
  setFieldAvailability(button);
  button.addEventListener("click", () => highlightMappedField(path, pointer));
  return button;
}

function mappedPaths(check, binding, property = "paths") {
  const entries = (check.mappedFields || []).filter((entry) => entry.binding === binding);
  const identifierSyntax = check.testId === "G1.1" && binding === "dataset_ids" && property === "paths";
  const paths = entries.flatMap((entry) => {
    if (identifierSyntax && entry.slots) {
      const {value, scheme} = entry.slots;
      return [value, scheme].filter((path) => path !== undefined);
    }
    return entry[property] || [];
  });
  return [...new Set(paths)];
}

function renderMappedFields(check) {
  const description = element("dd");
  const mappings = check.mappedFields || [];
  const bindings = check.bindings || [...new Set(mappings.map((mapping) => mapping.binding))];
  for (const binding of bindings) {
    const line = element("span", "mapped-field");
    line.append(element("code", "binding-name", binding));
    const paths = mappedPaths(check, binding);
    if (check.mappedFields) line.append(paths.length ? " → " : " → No mapped fields");
    paths.forEach((path, index) => {
      if (index) line.append(", ");
      line.append(fieldLink(path));
    });
    description.append(line);
  }
  if (!check.mappedFields) description.append("Load a record to see its repository fields.");
  return description;
}

function valuePreview(value, limit = 40, prefixLength = limit) {
  if (value === undefined) return "not supplied";
  const shorten = (text) => text.length > limit ? text.slice(0, prefixLength).trimEnd() + "…" : text;
  if (typeof value === "string") return JSON.stringify(shorten(value.replace(/\s+/g, " ").trim()));
  return shorten(JSON.stringify(value));
}

function snippetFieldLink(path, pointer = false) {
  const link = fieldLink(path, pointer);
  link.textContent = JSON.stringify(link.textContent);
  return link;
}

function fieldsForHeading(fields, check) {
  return fields.flatMap((field) => {
    if (field.path !== undefined || field.relative !== undefined) return field;
    const property = field.slot === "identifiers" ? "identifierPaths" : "paths";
    const paths = mappedPaths(check, field.binding, property);
    return paths.length ? paths.map((mappedPath) => ({...field, mappedPath})) : field;
  });
}

function fieldCaption(field) {
  const caption = element("div");
  const name = FIELD_NAMES[field.binding] || field.binding.replaceAll("_", " ");
  const slot = field.slot && field.slot !== "value" ? " " + field.slot.replaceAll("_", " ") : "";
  caption.append(element("strong", null, name + slot), " ");
  const snippet = element("code", "field-snippet");
  if (field.binding === "input") {
    snippet.append('"input": ', valuePreview(field.value));
  } else if (field.path !== undefined) {
    const entry = rawPointers.get(field.path);
    snippet.append(entry ? snippetFieldLink(field.path, true) : JSON.stringify(field.path),
      ": ", valuePreview(Object.hasOwn(field, "value") ? field.value : entry?.value));
  } else if (field.relative !== undefined) {
    const owner = rawPointers.get(field.owner);
    const path = [owner && nativePath(owner.path), field.relative].filter(Boolean).join(".");
    snippet.append(JSON.stringify(path), ": not supplied");
  } else if (field.mappedPath !== undefined) {
    snippet.append(snippetFieldLink(field.mappedPath),
      findRawFields(field.mappedPath, false).length ? ": no applicable value" : ": not supplied");
  } else {
    caption.append("has no mapped field");
    return caption;
  }
  caption.append(snippet);
  return caption;
}

function renderFieldHeading(fields, check) {
  const heading = element("div", "finding-heading");
  const shownBindings = new Set();
  const extra = [];
  for (const field of fieldsForHeading(fields, check)) {
    if (heading.childElementCount < 4 || !shownBindings.has(field.binding)) {
      heading.append(fieldCaption(field));
      shownBindings.add(field.binding);
    } else {
      extra.push(field);
    }
  }
  if (extra.length) {
    const more = element("details", "additional-fields");
    more.append(element("summary", null, `${extra.length} more ${extra.length === 1 ? "field" : "fields"}`));
    more.addEventListener("toggle", () => {
      for (const field of extra) more.append(fieldCaption(field));
    }, {once: true});
    heading.append(more);
  }
  if (!fields.length) heading.textContent = "No metadata field was available for this step.";
  return heading;
}

function renderFinding(finding, check) {
  const item = element("li", "check-finding");
  const content = element("div", "finding-content");
  item.append(statusBadge(finding.status, FINDING_ICONS[finding.status] ?? "?"), content);
  content.append(renderFieldHeading(finding.fields || [], check));
  const facts = element("dl", "finding-facts");
  finding.facts.forEach(({label, text, rule, path}) => {
    const description = element("dd", null, text);
    if (rule) description.append(" Expected format ", element("code", null, rule));
    if (rawPointers.has(path)) description.append(" ", fieldLink(path, true));
    fact(facts, label, description);
  });
  (finding.quotes || []).forEach(({path, quote}) => {
    const evidence = element("dd", "finding-quote");
    evidence.append(element("q", null, quote));
    if (rawPointers.has(path)) evidence.append(" ", fieldLink(path, true));
    fact(facts, "Supporting evidence", evidence);
  });
  content.append(facts);
  return item;
}

function renderCheckPanel(check, title, rule, content) {
  const key = check.testId ?? check.label;
  let panel = checkPanels.get(key);
  if (!panel) {
    panel = element("details", "individual-check");
    const summary = element("summary", "check-title");
    const label = element("span");
    const criteria = element("span", "check-criteria");
    label.id = `check-title-${checkPanels.size}`;
    criteria.id = `${label.id}-criteria`;
    criteria.setAttribute("role", "paragraph");
    summary.setAttribute("aria-labelledby", label.id);
    summary.setAttribute("aria-describedby", criteria.id);
    summary.append(label, criteria);
    panel.append(summary, element("div"));
    checkPanels.set(key, panel);
  }
  panel.setAttribute("aria-busy", String(check.status === "RUNNING"));
  const [label, criteria] = panel.firstElementChild.children;
  label.replaceChildren(statusBadge(check.status), ` ${title}`);
  const ruleText = rule ?? "";
  criteria.textContent = ruleSentenceSegmenter
    ? Array.from(ruleSentenceSegmenter.segment(ruleText), ({segment}) => segment.trim()).join("\n")
    : ruleText.replace(/([.!?]) +/g, "$1\n");
  if (check.decisionMethod === "LLM" || check.decisionMethod === "BOTH") {
    const badge = element("span", "llm-badge", "LLM");
    badge.title = "Includes a language model step";
    label.prepend(badge);
  }
  panel.lastElementChild.replaceChildren(...content);
  return panel;
}

function renderCheck(check) {
  const facts = element("dl", "check-facts");
  fact(facts, "Mapped fields", renderMappedFields(check));
  const content = [facts];
  const summary = check.explanation?.summary || check.message;
  const items = check.explanation?.items || [];
  if (!items.length && check.explanation?.fields) content.push(renderFieldHeading(check.explanation.fields, check));
  if (summary && !(items.length === 1 && items[0].facts.some((fact) => fact.text === summary))) {
    content.push(element("p", check.status === "ERROR" ? "error" : "check-reason", summary));
  }
  if (items.length) {
    const list = element("ul", "check-findings");
    items.forEach((item) => list.append(renderFinding(item, check)));
    content.push(list);
  }
  return renderCheckPanel(check, `${check.testId} ${check.question || check.label}`, check.passRule, content);
}

function renderAggregator(check) {
  const inputs = element("dl", "check-facts");
  const doi = element("dd");
  doi.append(element("code", "binding-name", "doi"), " → ", valuePreview(check.doi ?? undefined, 80, 79));
  fact(inputs, "Lookup input", doi);
  const content = [inputs];
  if (check.message) content.push(element("p", null, check.message));
  if (check.sourceUrl) {
    try {
      const url = new URL(check.sourceUrl);
      if (["http:", "https:"].includes(url.protocol)) {
        const link = element("a", null, "Lookup source");
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        content.push(link);
      }
    } catch { /* A malformed source is displayed through the result, never executed. */ }
  }
  return renderCheckPanel(check, check.label, AGGREGATOR_RULE, content);
}

function renderSelectedChecks() {
  if (selectedGroupId === AGGREGATORS) {
    checksOutput.replaceChildren(...currentAggregators.map(renderAggregator));
    return;
  }
  const checks = currentChecks.filter((check) => check.group === selectedGroupId);
  checksOutput.replaceChildren(...checks.map(renderCheck));
}

function selectGroup(id) {
  selectedGroupId = id;
  for (const button of groupList.children) {
    button.setAttribute("aria-pressed", String(button.dataset.group === id));
  }
  renderSelectedChecks();
}

function groupButton(id, label) {
  const button = element("button", null, label);
  button.type = "button";
  button.disabled = true;
  button.dataset.group = id;
  button.setAttribute("aria-controls", checksOutput.id);
  button.setAttribute("aria-pressed", "false");
  button.addEventListener("click", () => selectGroup(id));
  return button;
}

function enableCompletedGroups() {
  for (const button of groupList.children) {
    if (!button.disabled) continue;
    const id = button.dataset.group;
    const checks = id === AGGREGATORS ? currentAggregators : currentChecks.filter((check) => check.group === id);
    if (!checks.length || checks.some((check) => !check.status || check.status === "RUNNING")) continue;
    button.disabled = false;
    if (selectedGroupId === undefined) selectGroup(id);
  }
}

function pendingChecks(catalogue) {
  currentChecks = catalogue?.checks.slice() || [];
  selectedGroupId = undefined;
  checksOutput.replaceChildren();
  if (!catalogue) {
    scoreOutput.textContent = "—";
    groupList.replaceChildren();
    return;
  }
  const buttons = catalogue.groups.map(({id, title}) => groupButton(id, `${id} ${title}`));
  buttons.push(groupButton(AGGREGATORS, "Aggregators"));
  groupList.replaceChildren(...buttons);
  renderScore();
}

function updateCheck(check) {
  const index = currentChecks.findIndex((item) => item.testId === check.testId);
  if (index < 0) throw new Error("The stream returned a check outside the loaded catalogue.");
  currentChecks[index] = {...currentChecks[index], ...check};
  if (currentChecks[index].group === selectedGroupId) renderCheck(currentChecks[index]);
  renderScore();
}

function updateAggregator(check) {
  const index = currentAggregators.findIndex((item) => item.label === check.label);
  if (index < 0) currentAggregators.push(check);
  else currentAggregators[index] = check;
  if (selectedGroupId === AGGREGATORS) renderSelectedChecks();
}

function setResponseExpanded(expanded) {
  if (responseDialog.open === expanded) return;
  const from = responsePanel.getBoundingClientRect();
  responseResizeAnimation?.cancel();
  const {scrollTop, scrollLeft} = repositoryOutput;
  const label = expanded ? "Restore raw response" : "Expand raw response";
  responseSizeToggle.title = label;
  responseSizeToggle.setAttribute("aria-label", label);
  responseSizeToggle.setAttribute("aria-expanded", String(expanded));
  if (expanded) {
    pageScrollBeforeExpand = window.scrollY;
    responsePlaceholder.style.height = `${responsePanel.offsetHeight}px`;
    responsePanel.before(responsePlaceholder);
    responseDialog.append(responsePanel);
    responseDialog.showModal();
  } else {
    responseDialog.close();
    responsePlaceholder.replaceWith(responsePanel);
    window.scrollTo({top: pageScrollBeforeExpand});
  }
  repositoryOutput.scrollTo(scrollLeft, scrollTop);
  responseSizeToggle.focus({preventScroll: true});

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const to = responsePanel.getBoundingClientRect();
  const translate = `translate(${from.left - to.left}px, ${from.top - to.top}px)`;
  const scale = `scale(${from.width / to.width}, ${from.height / to.height})`;
  responseResizeAnimation = responsePanel.animate(
    [{transform: `${translate} ${scale}`}, {transform: "none"}],
    {duration: 320, easing: "ease-in-out"}
  );
}

responseSizeToggle.addEventListener("click", () => setResponseExpanded(!responseDialog.open));
responseDialog.addEventListener("cancel", (event) => {
  event.preventDefault();
  setResponseExpanded(false);
});

function clearRepositoryResponse() {
  rawFields = [];
  rawPointers.clear();
  mappedMatches.clear();
  highlightedFields = [];
  repositoryOutputLabel.textContent = "Raw response";
  repositoryOutput.textContent = "";
  updateMappedFieldLinks();
}

function renderResponseValue(value, path = [], depth = 0, pointer = "") {
  const node = element("span");
  const field = {path, node, value};
  rawFields.push(field);
  rawPointers.set(pointer, field);
  if (value !== null && typeof value === "object") {
    const array = Array.isArray(value);
    const entries = Object.entries(value);
    node.append(array ? "[" : "{");
    entries.forEach(([key, item], index) => {
      node.append("\n" + "  ".repeat(depth + 1));
      const childPointer = pointer + "/" + key.replaceAll("~", "~0").replaceAll("/", "~1");
      const child = renderResponseValue(item, [...path, array ? Number(key) : key], depth + 1, childPointer);
      if (!array) child.prepend(`${JSON.stringify(key)}: `);
      if (index < entries.length - 1) child.append(",");
      node.append(child);
    });
    if (entries.length) node.append("\n" + "  ".repeat(depth));
    node.append(array ? "]" : "}");
  } else {
    node.textContent = JSON.stringify(value);
  }
  return node;
}

function showRepositoryResponse(response, repository) {
  clearRepositoryResponse();
  repositoryOutputLabel.textContent = `Raw response · ${repository}`;
  repositoryOutput.replaceChildren(renderResponseValue(response));
  repositoryOutput.scrollTop = 0;
  repositoryOutput.scrollLeft = 0;
  updateMappedFieldLinks();
}

function findRawFields(path, pointer) {
  if (!rawFields.length) return [];
  if (pointer) return rawPointers.has(path) ? [rawPointers.get(path).node] : [];
  if (mappedMatches.has(path)) return mappedMatches.get(path);
  const parts = [...path.matchAll(/([^.[\]]+)|\[(\d*)\]/g)]
    .map(([, key, index]) => key ?? (index === "" ? null : Number(index)));
  const matches = rawFields.filter((field) => field.path.length === parts.length && parts.every((part, index) =>
    part === null ? typeof field.path[index] === "number" : part === field.path[index])).map((field) => field.node);
  mappedMatches.set(path, matches);
  return matches;
}

function setFieldAvailability(button) {
  button.disabled = !findRawFields(button.dataset.path, button.dataset.pointer === "true").length;
  button.title = button.disabled ? "Field is absent from this response" : "Highlight in Raw response";
}

function updateMappedFieldLinks() {
  checksOutput.querySelectorAll(".mapped-field-link").forEach(setFieldAvailability);
}

function highlightMappedField(path, pointer) {
  highlightedFields.forEach((node) => node.classList.remove("raw-field-highlight"));
  highlightedFields = findRawFields(path, pointer);
  highlightedFields.forEach((node) => node.classList.add("raw-field-highlight"));
  if (!highlightedFields.length) return;
  repositoryOutput.focus({preventScroll: true});
  repositoryOutput.scrollTop += highlightedFields[0].getBoundingClientRect().top
    - repositoryOutput.getBoundingClientRect().top - repositoryOutput.clientHeight / 3;
  repositoryOutput.scrollLeft = 0;
  repositoryOutput.scrollIntoView({block: "nearest", inline: "nearest"});
}

function finishEvaluation(result) {
  if (!currentChecks.length) throw new Error("The check catalogue could not be loaded.");
  currentChecks = result.checks.recordLevel;
  currentAggregators = result.checks.aggregators;
  enableCompletedGroups();
  renderSelectedChecks();
  renderScore();
  repositoryOutputLabel.textContent = `Raw response · ${result.repositoryName}`;
  statusOutput.textContent = result.metadataProvider ? `${result.metadataProvider} · ${result.resolvedDoi}` : "Evaluation complete.";
}

function applyEvaluationEvent(update) {
  switch (update.event) {
    case "record_loaded":
      previewCatalogue ??= update.catalogue;
      pendingChecks(update.catalogue);
      showRepositoryResponse(update.repositoryResponse, update.catalogue.repository);
      break;
    case "check_started": {
      updateCheck({testId: update.testId, status: "RUNNING"});
      const check = currentChecks.find((item) => item.testId === update.testId);
      statusOutput.textContent = `Checking ${check.testId} — ${check.label}`;
      break;
    }
    case "check_finished":
      updateCheck(update.check);
      enableCompletedGroups();
      statusOutput.textContent = `${currentChecks.filter((check) => check.status && check.status !== "RUNNING").length} / ${currentChecks.length} checks complete`;
      break;
    case "aggregator_started":
      updateAggregator({label: update.label, doi: update.doi, status: "RUNNING"});
      statusOutput.textContent = "Checking aggregators…";
      break;
    case "aggregator_finished":
      updateAggregator(update.check);
      enableCompletedGroups();
      break;
    case "evaluation_finished":
      finishEvaluation(update.result);
      break;
    case "evaluation_error":
      throw new Error(update.error || "Evaluation failed.");
  }
}

async function readEvaluationStream(response, onEvent) {
  if (!response.body) throw new Error("Streaming responses are unavailable in this browser.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;
  const consume = (line) => {
    if (!line.trim()) return;
    const update = JSON.parse(line);
    onEvent(update);
    if (update.event === "evaluation_finished") finished = true;
  };
  try {
    while (!finished) {
      const {value, done} = await reader.read();
      buffer += decoder.decode(value, {stream: !done});
      let newline;
      while (!finished && (newline = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, newline);
        buffer = buffer.slice(newline + 1);
        consume(line);
      }
      if (done) {
        if (!finished && buffer.trim()) consume(buffer);
        break;
      }
    }
    if (!finished) throw new Error("The evaluation connection ended before all results arrived. Please retry.");
  } finally {
    try { await reader.cancel(); } finally { reader.releaseLock(); }
  }
}

function interruptEvaluation(message) {
  currentChecks.filter((check) => check.status === "RUNNING").forEach((check) => updateCheck({...check, status: "ERROR", message}));
  currentAggregators.filter((check) => check.status === "RUNNING").forEach((check) => updateAggregator({...check, status: "ERROR", message}));
}

async function loadDefinitions() {
  try {
    const response = await fetch("/catalogue?repository=auto");
    if (!response.ok) throw new Error("The fixed check catalogue could not be loaded.");
    previewCatalogue = await response.json();
    if (!currentChecks.length) pendingChecks(previewCatalogue);
  } catch (error) {
    if (!statusOutput.textContent) statusOutput.textContent = error.message;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submitButton.disabled) return;
  submitButton.disabled = true;
  statusOutput.classList.remove("error");
  statusOutput.textContent = "Identifying the repository and loading the record…";
  clearRepositoryResponse();
  checkPanels.clear();
  currentAggregators = [];
  pendingChecks(previewCatalogue);
  let recordLoaded = false;
  try {
    const response = await fetch("/evaluate", {method: "POST", headers: {"Content-Type": "application/json", "Accept": "application/x-ndjson"},
      body: JSON.stringify({reference: referenceInput.value.trim()})});
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.error || "Evaluation failed.");
    }
    await readEvaluationStream(response, (update) => {
      if (update.event === "record_loaded") recordLoaded = true;
      applyEvaluationEvent(update);
    });
  } catch (error) {
    statusOutput.classList.add("error");
    statusOutput.textContent = error.message || "Evaluation failed.";
    interruptEvaluation(statusOutput.textContent);
    if (!recordLoaded) clearRepositoryResponse();
  } finally {
    submitButton.disabled = false;
  }
});

loadDefinitions();
