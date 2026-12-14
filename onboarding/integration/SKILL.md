---
name: integration
description: Create a new Search Readiness Evaluator adapter from a scientific repository's reviewed translation layer. Use for first-time integration, including identifier support and automatic repository detection.
---

# Create a repository adapter

For `Integrate repository <slug>`, create the repository's first adapter using the application checkout, the reviewed `<slug>.translation.json`, and the target's `resources.txt` and native response samples. Look for the layer in `onboarding/`, in `onboarding/<slug>/`, or among the attachments. Paths starting with `src/` below are relative to the repository root.

## Install the reviewed bindings

Copy the reviewed layer to `src/adapters/<slug>.translation.json`, preserving its original filename. Create `src/adapters/<module>_adapter.py` beside it. For the Python module name, replace any hyphens in the slug with underscores. Keep the exact slug in configuration, routing and the UI. Point `CHECKS_PATH` to the copied layer and any `$schema` to `../searchability/translation.schema.json`. The deployed app packages `src/`.

Preserve field meanings, object level and version. Keep `[]` for known absence and omitted categories for unresolved mappings. Use the same binding root for the evaluator and the displayed `repositoryResponse`. Unwrap a singleton array when the paths start at its record. When bindings span several responses, assemble them under the keys the reviewed paths expect.

## Implement the adapter

- Use another repository's adapter in `src/adapters/` as an interface example. Expose `REPOSITORY`, `DISPLAY_NAME`, `HOSTS`, `CHECKS_PATH`, `can_handle(reference)` and `fetch(reference, *, requested_reference=None, on_event=None)`. Make `can_handle` recognize supported record URLs, DOI patterns and accession forms without network calls. If a bare ID syntax such as a numeric record number is shared, let the router see the overlap and accept a record URL or repository-prefixed form that identifies this adapter unambiguously.
- Request the documented metadata endpoint, parameters, media type and projection. Reuse `src/clients/http_client.py`. Its `fetch_json` expects an object and supports form POSTs. Add opt-in array or JSON POST support when required. Reject error envelopes, ambiguous matches and mismatched identities. Fetch any child metadata the bindings require and mark incomplete retrieval on the affected bindings.
- Load the installed profile with `load_translation` and run the fixed checks with `evaluate_translation`. Give `EvaluationContext` the original reference, requested level and actual metadata URL. For local accessions, use `expected_record_id` and `expected_namespace`. The evaluator treats `expected_identifier` as a DOI. Use `evaluation_response` or `fetch_and_evaluate` from `src/clients/repository_client.py`. Forward `on_event` through record and aggregator evaluation. Supply aggregators with the evaluated object's own DOI, or `None` when unavailable.

## Add the rules the profile needs

Inspect ID paths even when the reviewed layer omits a fixed namespace. Reuse a registered namespace when its meaning fits. For a new one, use the official identifier specification to establish full-value syntax, accepted forms, normalization and any resolver or checksum. Record the source URL in the runtime profile. Add the rule to `src/searchability/registries.json` and bind the namespace to the corresponding ID. Use `identifiers.py` or `identifier_validation.py` when a rule needs code. Keep automatic recognition specific enough to preserve existing namespaces.

Add each new namespace to both namespace enums in `src/searchability/translation.schema.json`, including actor identifier keys. Reuse existing date parsers, formats, relation types and lookups where they fit. Add new formats and lookups when they improve coverage for the new repository. Add new registry entries to the current version and leave registry version changes to the maintainer. For a new date parser, align the schema, `profile.py` and `validators.py`. For a new actor or vocabulary registry lookup, implement its response handling in `lookups.py`. When the onboarding bundle is available, mirror contract changes in `onboarding/translation.schema.json` and its vocabulary in `onboarding/SKILL.md`. Report any rule whose meaning remains unresolved.

## Connect the application

Register the adapter in `ADAPTERS` and its service hosts in `SERVICE_NAMES` in `src/server.py`. The single-input form sends only `reference` to `POST /evaluate`. The router matches registered adapters and resolves a DOI when needed. Forward the original reference to evaluation. The browser gets the repository and its native mappings from the `record_loaded` event.

Finish with a static check of the installed profile against the schema and loader. Trace one real reference through automatic detection and the JSON and NDJSON responses. Skip test suites, fixtures and test scaffolding. Apply the changes in the checkout, or return a complete applicable patch when working from supplied source files. Give one supported reference and note any remaining limitation.
