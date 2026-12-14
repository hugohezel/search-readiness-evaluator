---
name: onboarding
description: Map a scientific repository's metadata to the generic searchability checks using domain knowledge, documentation and record samples. Use for repository onboarding or binding revisions. Return one translation JSON object.
---

# Repository onboarding

For an onboarding request in any language, use this skill and the named repository's `resources.txt` and JSON samples as read-only inputs. Return only `<repository>.translation.json`. If you can deliver a file, return that file alone. In a text-only chat, the entire reply must parse as one raw JSON object. Adapter code, evaluation results and review notes belong to separate tasks.

The shared Zenodo example pairs one raw API response with the repository-wide translation layer. Trace `metadata.creators[].name` to the `actors` binding. The layer also covers optional fields absent from this record. Derive the target repository's paths and meanings independently. [Zenodo raw response](zenodo.response.json) · [Zenodo translation layer](zenodo.translation.json)

## Build the mapping

1. Read `resources.txt` and all samples to identify the evaluated object, the response shape and the limits of the request. For each check below, ask which native fields, alone or together, carry the meaning it needs for this object. A field can serve several checks when its meaning fits each.
2. Use your learned domain knowledge to interpret terminology, units, codes and relationships. Infer meaning from a field's owner, neighboring fields, values and established domain conventions. A clear inference can support a binding even when the supplied notes do not spell it out. When competing interpretations would change the mapping, look up the repository's field dictionary, schema or a relevant domain standard, including sources beyond `resources.txt`. Omit a mapping if its meaning remains ambiguous.
3. Anchor each path in a sample or the contract for the same endpoint and projection. A documented optional field can be mapped even if every sample omits it. Start at the saved response object, including envelope keys. For a top-level array containing one record, start at that record. Preserve native names, values and ownership, such as an actor and their identifiers. Write authored labels in English.
4. Bind a field even when individual values would fail a check. Use `[]` for an established absence of a mapping in this representation. Omit unresolved categories. Use `"complete": false` for known partial coverage, such as a file listing limited to the root directory.

## Checks in `searchability-v1`

Use these questions to select the bindings. In the output, key mappings by binding category. The evaluator owns the check IDs and pass rules.

| What the evaluator checks | Binding inputs |
|---|---|
| G1.1 At least one object ID has a recognized namespace and valid syntax. G1.2 An ID matches the requested object and version, directly or through an authoritative same-level alias. | `dataset_ids` |
| G2.1 At least one nonblank title passes the placeholder check. G2.2 A title contains a distinguishing detail. | `titles` |
| G3.1 The description identifies what the data contain. | `descriptions` |
| G3.2 The description adds a data-content fact beyond all titles. | `titles`, `descriptions` |
| G4.1 There is a searchable subject term, label or indexable code. | `terms` |
| G4.2 Every term can be assessed in context without a clear topical mismatch. | `terms`, `titles`, `descriptions` |
| G4.3 Each declared controlled subject has an existing vocabulary concept and a matching label. | `controlled_subjects` |
| G5.1 The scientific kind of data is identifiable. | `titles`, `descriptions`, `data_types` |
| G5.2 The analytical structure of the data is identifiable, such as an image or time series. | `titles`, `descriptions`, `representations` |
| G5.3 A complete inventory contains at least one data file and identifies every data file's format. | `files` |
| G6.1 At least one creator, contributor or publisher is named. | `actors` |
| G6.2 Every actor has an interpretable role at the required level of detail. | `actors`, `descriptions` |
| G6.3 Each supplied actor ID is valid, exists in its registry and identifies its owner. | `actors` |
| G6.4 An institution is linked to producing or publishing the data. | `actors`, `institutions` |
| G6.5 A valid date identifies publication or update. | `dates` |
| G7.1 The object or population actually studied is identifiable. | `titles`, `descriptions`, `entities` |
| G7.2 An interpretable variable is linked to the entity it measures. | `variables` |
| G7.3 A place or geometry identifies where data were collected or the area they represent. | `spatial`, `descriptions` |
| G7.4 A time point or interval identifies when observations or the represented phenomenon occurred. | `temporal`, `descriptions` |
| G8.1 At least one method, process or instrument produced the data. Each has a production role and identifies the data it affected. | `production_items`, `production_text`, `descriptions` |
| G9.1 An explicit relationship supplies a specific target ID or URI. G9.2 Each target ID has valid syntax and agrees with any supplied scheme. | `relations`, `descriptions` |
| G9.3 Each relationship has a specific type with a known direction or symmetric meaning. G9.4 At least one target is resolvable and every resolvable target reaches its own destination. | `relations`, `descriptions` |

## JSON contract

Use the directory name as `repository`. Set `catalogue` to `searchability-v1` and `registries` to `core-v1`. Optional `sources` lists the HTTP(S) URLs actually used, including external references that informed an interpretation.

For example, MAST uses Modified Julian Dates for both observation bounds and public release. The bounds supply temporal coverage (G7.4), while the release supplies the publication date (G6.5). This excerpt shows the two bindings.

```json
{
  "repository": "mast",
  "catalogue": "searchability-v1",
  "registries": "core-v1",
  "bindings": {
    "dates": [
      {"path": "data[0].t_obs_release", "event": "publication", "parser": "mjd"}
    ],
    "temporal": [
      {"path": "data[0]", "fields": {"start": "t_min", "end": "t_max"}, "event": "collection", "parser": "mjd"}
    ]
  }
}
```

Each category contains a list of distinct bindings. Use a path string or an object with `path`. Paths support dot-separated keys, `items[]` for each element, `items[0]` for a fixed index and `""` for the current item. In `fields`, map a slot below to a path relative to the selected object. Without `fields`, a scalar supplies `name` for actors, institutions and files, `target` for relations, and `value` otherwise.

| Binding category | Allowed field slots |
|---|---|
| `dataset_ids` | value, scheme, level, scope |
| `titles`, `descriptions` | value, language |
| `terms` | value, code, scheme |
| `controlled_subjects` | id, label, scheme, language |
| `data_types`, `representations`, `production_text` | value |
| `files` | name, format, mime, role |
| `actors` | name, given, family, role, role_text, affiliation, type |
| `institutions` | name, role |
| `dates` | value, event |
| `entities` | value, id |
| `variables` | name, label, code, entity, entity_ref |
| `spatial` | place, latitude, longitude, geometry, crs |
| `temporal` | point, start, end, event |
| `production_items` | name, role, scope |
| `relations` | target, scheme, predicate, direction |

Choose binding options that express the field's role in this repository.

- `level` is `object`, `version` or `concept`. Fixed `namespace` values are `doi`, `orcid`, `gnd`, `url`, `handle`, `ark`, `urn`, `pmid`, `pmcid`, `arxiv`, `isbn`, `issn`, `ror`, `uuid`, `lcsh`, `efo`, `mesh`, `fos`, `zenodo_record`, `opencontext_record`, `mast_observation`, `metabolights_study`, `mdposit_project`, `mongodb_object_id`, `pdb`, `uniprot` and `inchikey`. Keep a documented local ID path even when its namespace is unregistered. Omit the fixed namespace in that case.
- Only `actors` accepts `identifiers`. Use registered namespace keys with actor-relative paths, or a list such as `[{"path":"ids[]","fields":{"value":"id","scheme":"scheme"}}]` for typed identifiers. An entry in that list can use `maps.scheme` to translate native scheme labels.
- Use a constant for `role`, `event`, `scope`, `predicate`, `type`, `crs`, `language` or `name_order` when the field or container establishes it for every selected item. Use `dataset_to_target`, `target_to_dataset` or `symmetric` for `direction`. Date `parser` values are `iso`, `iso_extended`, `iso_interval`, `year`, `dmy`, `ymd_slash` and `mjd`.
- `html`, `requires_subtype`, `allow_open` and `complete` are booleans. `maps` maps a slot to native-to-canonical string pairs. `definitions` maps codes to documented labels. `if_any` takes a nonempty list of distinct relative paths and selects an item when any has a nonblank value.

Before returning the JSON, validate its structure against the supplied schema when available. Trace each binding through the target samples where the field occurs to verify that it selects the intended entity. [Translation schema](translation.schema.json)
