"""Identify the native fields behind an individual verdict from the recorded inputs."""

from collections import defaultdict


def row_fields(row, slots=None):
    paths = row.get("paths", {})
    slots = list(paths if slots is None else slots)
    if ("name" in slots and paths.get("name") is None and ("given" in paths or "family" in paths)
            and (row["values"].get("name") or "name" not in row.get("sourcePaths", {}))):
        slots = [slot for slot in slots if slot != "name"] + ["given", "family"]
    fields = []
    for slot in slots:
        source_slot = row.get("sourceSlots", {}).get(slot, slot)
        path = paths.get(slot)
        if path is None:
            path = row.get("sourcePaths", {}).get(source_slot)
        base = {"binding": row["binding"], "slot": source_slot}
        pointers = path if isinstance(path, list) else (path,)
        for pointer in pointers:
            if not isinstance(pointer, str):
                continue
            field = {**base, "path": pointer}
            if row["binding"] == "input" or row["key"].startswith(pointer + "#"):
                field["value"] = row.get("original", row["values"]).get(slot)
            fields.append(field)
        if path is None and source_slot in row.get("missingFields", {}):
            fields.append({**base, "owner": row["path"], "relative": row["missingFields"][source_slot]})
    if not fields and "path" in row:
        fields.append({"binding": row["binding"], "path": row["path"]})
    return fields


def distinct_fields(fields):
    unique = {}
    for field in fields:
        key = (field["binding"], field.get("slot"), field.get("path"), field.get("owner"), field.get("relative"),
               field.get("value"))
        unique.setdefault(key, field)
    return list(unique.values())


class FindingFields:
    def __init__(self, definition, steps):
        self.check_id = definition["id"]
        self.bindings = definition["bindings"]
        self.rows = {}
        self.reads = defaultdict(list)
        self.validations = {}
        self.model_context = []
        self.model_candidates = defaultdict(list)
        self.model_paths = defaultdict(list)
        for step in steps:
            if not step["executed"]:
                continue
            inputs = step["input"]
            if step["operation"] == "READ":
                output = step["output"]
                rows = output["rows"] if isinstance(output, dict) else output
                binding = inputs.get("binding", "input")
                self.reads[binding].extend(rows)
                self.rows.update((row["key"], row) for row in rows)
            elif step["operation"] == "VALIDATE" and "rows" in inputs:
                rule = inputs["rule"]
                slots = {"text": (inputs["parameters"].get("slot", "value"),),
                         "identifier": ("value", "scheme"), "date": ("value", "event")}.get(rule)
                for row in inputs["rows"]:
                    self.validations[row["key"], rule] = row_fields(row, slots)
            elif step["operation"] == "LLM":
                required = set(inputs["requiredKeys"])
                for entry in inputs["fields"]:
                    field = {name: entry[name] for name in ("binding", "slot", "path")}
                    if entry["key"].startswith(entry["path"] + "#"):
                        field["value"] = entry["text"]
                    target = self.model_candidates[entry["key"]] if entry["key"] in required else self.model_context
                    target.append(field)
                    self.model_paths[field["path"]].append(field)

    def _model_fields(self, key, quotes):
        # Other candidates in a batched request belong to their own verdicts.
        cited = [field for quote in quotes for field in self.model_paths[quote["path"]]
                 if "value" not in field or quote["quote"] in field["value"]]
        cited_roles = {field["binding"] for field in cited}
        quoted_paths = {quote["path"] for quote in quotes}
        context = [field for field in self.model_context
                   if self.model_candidates or (self.check_id == "G3.2" and field["binding"] == "titles")
                   or field["binding"] not in cited_roles or field["path"] in quoted_paths]
        return [*self.model_candidates.get(key, []), *context, *cited]

    def read_fields(self, bindings=None):
        fields = []
        names = self.reads if bindings is None else bindings
        for binding in names:
            rows = self.reads.get(binding, [])
            if rows:
                for row in rows:
                    fields.extend(row_fields(row))
            elif binding in self.bindings or binding == "input":
                fields.append({"binding": binding})
        return distinct_fields(fields) or [{"binding": name} for name in self.bindings]

    def for_empty_result(self):
        if self.model_paths:
            return distinct_fields(field for group in self.model_paths.values() for field in group)
        if self.check_id == "G6.3":
            return [{"binding": "actors", "slot": "identifiers"}]
        return self.read_fields()

    def for_item(self, item, parts, quotes):
        key = item.get("key")
        fields = []
        context = list(item.get("contextFields", []))
        for part in parts:
            context.extend(part.get("input", {}).get("contextFields", []))
            if "reason" in part or ("value" in part and part.get("evidence") == []):
                fields.extend(self._model_fields(part.get("key", key), quotes))
            if "rule" in part:
                fields.extend(self.validations.get((part.get("key", key), part["rule"]), []))
        row = self.rows.get(key)
        if row and (not fields or any("comparison" in part for part in parts)):
            slots = {"G6.2": ("name", "role", "role_text"), "G9.3": ("target", "predicate", "direction"),
                     "G9.4": ("target", "scheme")}.get(self.check_id)
            fields.extend(row_fields(row, slots))
        if self.check_id == "G1.2":
            context = self.read_fields(["input"])
        return distinct_fields([*context, *fields]) or self.read_fields()
