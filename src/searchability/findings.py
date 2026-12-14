"""Present the evidence for every candidate used in a check's final decision."""

import json


def _fact(label, text, *, path=None, **details):
    if isinstance(path, str):
        details["path"] = path
    return {"label": label, "text": text, **details}


def _leaves(item):
    if "conditions" in item:
        for condition in item["conditions"]:
            yield from _leaves(condition)
    else:
        yield item


def _identifier_facts(item):
    namespace = item["namespace"]
    if item["knownNamespace"]:
        if namespace == item["expectedNamespace"]:
            reason = "from the repository field mapping"
        elif namespace == item["detectedNamespace"]:
            reason = "recognised from the value"
        else:
            reason = "declared in the record"
        facts = [_fact("Namespace", f"{namespace} · {reason}.")]
    elif namespace:
        facts = [_fact("Namespace", f"“{namespace}” is not a recognised namespace. Its syntax could not be assessed.")]
    else:
        facts = [_fact("Namespace", "No namespace could be identified, so the syntax could not be assessed.")]
    scheme_path = item.get("paths", {}).get("scheme")
    if namespace and item["declaredScheme"] == namespace and isinstance(scheme_path, str):
        facts[0]["path"] = scheme_path
        if item["knownNamespace"] and namespace in {item["expectedNamespace"], item["detectedNamespace"]}:
            facts[0]["text"] += " The record also declares this namespace."
    if "syntaxRule" in item:
        result = "Valid" if item["status"] == "PASS" else "Invalid"
        canonical = item["canonical"]
        text = f"{result}." if str(item["value"]) == canonical else f"{result} for the identifier “{canonical}”."
        if item["syntaxRule"] == "[1-9][0-9]*":
            text += " The value must be a positive integer without a leading zero."
        elif item["syntaxRule"] == r"10\.[0-9]{4,9}/[^\s]+":
            text += " A DOI starts with “10.” and four to nine digits, followed by a slash and a suffix without spaces."
        facts.append(_fact("Syntax", text, rule=item["syntaxRule"]))
    elif item.get("identifierIssue") != "namespace":
        text = ("No syntax rule is available for this namespace." if item.get("identifierIssue") == "unsupportedSyntax"
                else item["message"])
        if item.get("declaredScheme") and item["declaredScheme"] != namespace:
            text += f" The record declares “{item['declaredScheme']}”."
        fact = _fact("Identifier", text)
        if item.get("identifierIssue") == "declaration" and isinstance(scheme_path, str):
            fact["path"] = scheme_path
        facts.append(fact)
    return facts


LINK_LABELS = {
    "G6.2": "Role linked to the named actor", "G6.3": "Identifier linked to a named actor",
    "G6.4": "Institution linked to producing or publishing the data", "G7.2": "Variable linked to the studied entity",
    "G7.3": "Location linked to the area covered by the data", "G7.4": "Time linked to the observations",
    "G8.1": "Method linked to the data it affected", "G9.1": "Relationship to this dataset",
}


def _comparison_facts(check_id, item):
    mode, fields, status = item["comparison"], item["input"], item["status"]
    if mode == "same_object":
        def identity(side, level):
            return f"{side.get('namespace') or 'unknown namespace'} · {side.get('canonical') or 'empty value'} ({level})"
        facts = [_fact("Requested", identity(fields["left"], fields["left_level"])),
                 _fact("Recorded", identity(fields["right"], fields["right_level"] if fields["level_known"] else "unknown level"))]
        if fields["left"]["status"] != "PASS" or fields["right"]["status"] != "PASS":
            reason = "The identifiers could not both be established as valid."
        elif not fields["level_known"]:
            reason = "The record does not establish whether this identifies the dataset or a particular version."
        else:
            reason = "The namespace, value and level match." if status == "PASS" else "The namespace, value or level differs."
        return [*facts, _fact("Identity", reason)]
    if mode == "linked":
        return [_fact(LINK_LABELS[check_id], {"PASS": "Confirmed.", "FAIL": "Missing.", "UNSURE": "Uncertain."}[status])]
    if mode == "actor_compatible":
        names = ", ".join(fields.get("registry_names", [])) or "no names available"
        return [_fact("Registry name", f"{fields.get('name') or 'Unnamed actor'} · {names}"),
                _fact("Name match", "Confirmed." if status == "PASS" else "The names could not be matched.")]
    if fields.get("label_comparison"):
        wording = {"PASS": "The vocabulary lists this label.", "FAIL": "The vocabulary does not list this label.",
                   "UNSURE": "The available vocabulary labels or languages do not establish a match."}
        return [_fact("Vocabulary label", f"“{fields['value']}”. {wording[status]}")]
    label = "Date type" if check_id == "G6.5" else "Role"
    value = fields.get("value") or "No value supplied"
    return [_fact(label, f"{value} · " + ("accepted." if status == "PASS" else "missing or unsupported."))]


def _validation_facts(check_id, item):
    rule, status = item["rule"], item["status"]
    if item.get("malformed"):
        return [_fact("Entry", "The supplied entry has the wrong structure for this field.")]
    if "knownNamespace" in item:
        return _identifier_facts(item)
    if rule == "format" and item.get("formatEvidence"):
        sources = {"filename": "Filename extension", "mime": "Media type", "format": "Declared format"}
        return [_fact(sources[entry["source"]], entry["value"],
                      path=item["paths"].get("name" if entry["source"] == "filename" else entry["source"]))
                for entry in item["formatEvidence"]]
    if rule == "format":
        text = f"The declared format “{item['declared']}” could not be identified." if item.get("declared") else "No usable format, media type or filename extension was found."
        return [_fact("File format", text)]
    if rule in {"text", "label"} and "normalized" in item:
        if check_id == "G2.1":
            text = "Contains searchable text."
            if status == "FAIL":
                text = "The title is a placeholder." if item["normalized"] else "The title contains no usable text."
            return [_fact("Title", text)]
        label = {"G4.1": "Subject term", "G4.3": "Concept label", "G7.2": "Variable name",
                 "G9.1": "Related identifier"}.get(check_id, "Name")
        value = item["input"].get("label") if check_id == "G4.3" else None
        accepted = f"“{value}” is present." if value else "Present."
        path = item["paths"].get("label") if check_id in {"G4.3", "G7.2"} else None
        return [_fact(label, accepted if status == "PASS" else "Missing or unusable.", path=path)]
    if rule in {"spatial", "temporal"}:
        if status == "PASS":
            text = "A valid place or geometry was supplied." if rule == "spatial" else "A valid date or interval was supplied."
        else:
            # Nested coverage results distinguish an unknown coordinate system from invalid values.
            causes = [child["message"] for child in item.get("details", []) if child["status"] == status]
            text = causes[0] if causes else item["message"]
            if text.startswith(("Validate ", "Compare ")):
                text = "The supplied values do not establish valid coverage." if status == "FAIL" else "The supplied coverage could not be verified."
        return [_fact("Geographic coverage" if rule == "spatial" else "Time coverage", text)]
    if rule == "date" and status == "PASS":
        return [_fact("Calendar date", f"Valid to {item['precision']} precision." if item.get("precision") else "Valid.")]
    return [_fact({"identifier": "Identifier", "label": "Variable name", "date": "Date"}.get(rule, "Value"), item["message"])]


def _facts(check_id, part):
    if "reason" in part:
        return [_fact("LLM reasoning", part["reason"])]
    if "rule" in part:
        return _validation_facts(check_id, part)
    if "comparison" in part:
        return _comparison_facts(check_id, part)
    if part.get("role"):
        return [_fact("Documented role", part["role"])]
    if part.get("type") and part.get("direction"):
        direction = "symmetric" if part["direction"] == "symmetric" else "from this dataset to the related object"
        return [_fact("Relationship", f"{part['type']} · {direction}.")]
    if "sourceUrl" in part or "vocabulary" in part or "names" in part:
        label = "Destination" if check_id == "G9.4" else "Registry entry"
        text = {"PASS": "Found.", "FAIL": "Not found.", "UNSURE": "Could not be verified."}[part["status"]]
        if check_id == "G9.4" and "pageTitle" in part and part["status"] == "UNSURE":
            text = "The returned page could not be identified as the target."
        if part.get("httpStatus"):
            text += f" HTTP {part['httpStatus']}."
        if part.get("targetUrl"):
            text += " " + part["targetUrl"]
        return [_fact(label, text)]
    if "value" in part and part.get("evidence") == []:
        return [_fact("Finding", "There was no verifiable text evidence for this item.")]
    return [_fact("Finding", part["message"])]


def _value_and_path(item, parts, row, quotes):
    row_path = row.get("path", row.get("key"))
    # Identifier values must be shown verbatim, including two identical values in different fields.
    for part in parts:
        if part.get("rule") == "identifier":
            value = part.get("input", {}).get("value")
            path = part.get("paths", {}).get("value")
            if value is None and not path:
                return "Malformed entry" if part.get("malformed") else "Missing identifier", row_path
            text = value if isinstance(value, str) and value.strip() else json.dumps(value, ensure_ascii=False)
            return text, path if path is not None else row_path
    values, paths = row.get("values", {}), row.get("paths", {})
    for part in parts:
        if "rule" in part and part.get("input"):
            values, paths = part["input"], part.get("paths", {})
            break
    if values.get("latitude") is not None and values.get("longitude") is not None:
        return f"{values['latitude']}, {values['longitude']}", paths.get("latitude")
    if values.get("start") is not None or values.get("end") is not None:
        return f"{values.get('start') or '…'} – {values.get('end') or '…'}", paths.get("start") or paths.get("end")
    for slot in ("name", "label", "target", "value", "place", "point", "code", "predicate", "latitude", "geometry"):
        value = values.get(slot)
        if isinstance(value, (str, int, float)) and str(value).strip():
            return str(value), paths.get(slot) or row_path
    semantic_value = item.get("value")
    if isinstance(semantic_value, dict):
        for slot in ("term", "detail", "content", "fact", "representation", "kind", "entity", "item", "target", "place", "point"):
            value = semantic_value.get(slot)
            if isinstance(value, str) and value.strip():
                return value, quotes[0]["path"] if quotes else None
    return "", quotes[0]["path"] if quotes else row_path


def item_findings(check_id, items, inputs):
    findings = []
    for item in items:
        if not isinstance(item, dict):
            continue
        parts = [part for part in _leaves(item)
                 if not (item["status"] == "FAIL" and part["status"] == "UNSURE" and part.keys() == {"status", "message"})]
        quotes = []
        for part in parts:
            if part.get("reason"):
                for proof in part["evidence"]:
                    if proof not in quotes:
                        quotes.append(proof)
        value, path = _value_and_path(item, parts, inputs.rows.get(item.get("key"), {}), quotes)
        if len(value) > 220 and not any(part.get("rule") == "identifier" for part in parts):
            value = value[:219] + "…"
        facts = []
        for part in parts:
            for fact in _facts(check_id, part):
                if fact not in facts:
                    facts.append(fact)
        finding = {"status": item["status"], "value": value, "facts": facts,
                   "fields": inputs.for_item(item, parts, quotes)}
        if isinstance(path, str) and (not path or path.startswith("/")):
            finding["path"] = path
        if quotes:
            finding["quotes"] = quotes
        findings.append(finding)
    return findings
