"""Retrieve a published project from the global MDposit catalogue."""

import re
from pathlib import Path
from urllib.parse import quote, unquote

from ..clients.http_client import fetch_json
from ..searchability.catalogue import registries
from .common import finish_record, local_value, record_url


REPOSITORY = "mdposit"
DISPLAY_NAME = "MDposit"
HOSTS = {"mdposit.mddbr.eu"}
API_URL = "https://mdposit.mddbr.eu/api/rest/v2/projects"
CHECKS_PATH = Path(__file__).with_name("mdposit.translation.json")
_NAMESPACE = "mdposit_project"
_ACCESSION = re.compile(registries()["identifiers"][_NAMESPACE]["pattern"], re.I | re.ASCII)
_NODE_ACCESSION = re.compile(r"([A-Za-z][A-Za-z0-9]*)-([A-Za-z0-9][A-Za-z0-9_]*)")
_API_PATH = re.compile(r"/api/rest/(?:v1|v2|current)/projects/([^/]+)/?")
_BROWSER_PATH = re.compile(r"/id/([^/]+)(?:/[^/]+)?/?")


def _project_id(reference):
    value = local_value(reference, REPOSITORY)
    explicit = value != reference.strip()
    if url := record_url(value, HOSTS):
        match = _API_PATH.fullmatch(url.path)
        if match is None and url.path in {"", "/"}:
            match = _BROWSER_PATH.fullmatch(url.fragment.partition("?")[0])
        if match is None:
            return None
        value = unquote(match[1])
        explicit = True
    if _ACCESSION.fullmatch(value):
        return value.upper()
    if explicit and (match := _NODE_ACCESSION.fullmatch(value)) and match[1].lower() != "md":
        return f"{match[1].lower()}-{match[2]}"
    return None


def can_handle(reference):
    return _project_id(reference) is not None


def fetch(reference, *, requested_reference=None, on_event=None):
    project_id = _project_id(reference)
    if project_id is None:
        raise ValueError("Enter an MDposit accession, project URL or repository-prefixed node accession.")
    source_url = f"{API_URL}/{quote(project_id, safe='')}"
    record = fetch_json(source_url, service=DISPLAY_NAME)
    accession = record.get("accession")
    if ("error" in record or not isinstance(record.get("metadata"), dict)
            or not isinstance(accession, str) or not _ACCESSION.fullmatch(accession)):
        raise ValueError("MDposit did not return a project record with a valid global accession.")
    accession = accession.upper()
    if _ACCESSION.fullmatch(project_id):
        matched = accession == project_id
    else:
        node, _, local = project_id.partition("-")
        matched = record.get("node") == node and record.get("local") == local
    if not matched:
        raise ValueError("MDposit returned a different project.")

    # A verified node accession identifies the same project as the global accession.
    return finish_record(
        record, profile_path=CHECKS_PATH, display_name=DISPLAY_NAME, source_url=source_url,
        reference=requested_reference or reference, expected_id=accession, namespace=_NAMESPACE,
        level="object", on_event=on_event,
    )
