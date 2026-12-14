"""Describe the overall verdict and preserve the findings behind it."""

from .finding_fields import FindingFields
from .findings import item_findings


def _incomplete_reason(steps):
    for step in steps:
        if step["operation"] == "READ" and isinstance(step["output"], dict):
            if step["output"].get("mapped") is False:
                return "The checker could not locate the relevant fields in this repository’s metadata."
            if step["input"].get("binding") == "files" and not step["output"]["complete"]:
                return "The repository did not supply a complete file list, so the format of every data file could not be verified."
            if step["input"].get("source") == "artifact:G9.1" and not step["output"]["complete"]:
                return "The list of related objects could not be fully verified."
        if step["operation"] == "LLM" and step["executed"]:
            output = step["output"]
            if not isinstance(output, dict) or output.get("error"):
                return "The text assessment was unavailable, so the check could not reach a conclusion."
            if output.get("coverage") != "complete":
                return "The text assessment covered only part of the available evidence."
        if step["operation"] == "VALIDATE" and step["input"]["rule"] == "llm_evidence" and not step["output"]["complete"]:
            return "The text assessment did not supply verifiable evidence for every item."
    return "The available evidence was insufficient to verify this check."


def explain_result(definition, status, items, quantifier, steps, *, inapplicability_reason=None):
    wording = definition["display"]
    inputs = FindingFields(definition, steps)
    findings = item_findings(definition["id"], items, inputs)
    matching = next((finding for finding in findings if finding["status"] == status), {})
    sole_item = items[0] if len(items) == 1 and isinstance(items[0], dict) else {}
    example = next((proof["quote"] for proof in matching.get("quotes", [])), matching.get("value"))
    if example and len(example) > 180:
        example = example[:179] + "…"

    if status == "NOT_APPLICABLE":
        summary = inapplicability_reason or wording["empty"]
    elif not findings and status == "FAIL":
        summary = wording.get("empty", wording["failed"])
    elif definition["id"] == "G1.1" and findings:
        passed = sum(finding["status"] == "PASS" for finding in findings)
        noun = "identifier" if len(findings) == 1 else "identifiers"
        summary = f"{passed} of {len(findings)} {noun} passed. One valid identifier is enough for this check."
        if status == "UNSURE":
            summary += " The available evidence is inconclusive."
    elif status == "UNSURE":
        summary = _incomplete_reason(steps)
        if sole_item.keys() == {"message", "status"}:
            summary = sole_item["message"]
    elif sole_item.get("reason"):
        summary = sole_item["reason"]
    elif status == "PASS" and example and "passedWithValue" in wording and (quantifier == "ANY" or len(items) == 1):
        summary = wording["passedWithValue"].format(value=example)
    else:
        summary = wording["passed" if status == "PASS" else "failed"]
    result = {"summary": summary, "items": findings}
    if not findings:
        result["fields"] = inputs.for_empty_result()
    if example:
        result["example"] = example
    return result
