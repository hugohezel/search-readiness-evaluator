"""Repositories that publish a complete list of eligible identifiers."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.parse import urlencode

from .api import get_json, sitemap_locations


SNAPSHOT_TAG = re.compile(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}")


def mdposit():
    url = "https://mdposit.mddbr.eu/api/rest/v2/projects?"
    ids = []
    page = 1
    while True:
        params = {"return": "accession", "limit": 100, "page": page}
        result = get_json(url + urlencode(params))
        ids.extend(row["accession"] for row in result["projects"])
        if page * 100 >= result["filteredCount"]:
            break
        page += 1
    if len(set(ids)) != result["filteredCount"]:
        raise ValueError("MDposit catalogue changed during pagination")
    return ids


def metabolights():
    studies = get_json("https://www.ebi.ac.uk/metabolights/ws/studies")
    return studies["content"]


def openml():
    url = "https://openml.org/api/v1/json/data/list/status/active"
    ids = []
    page_size = 1000
    while True:
        try:
            result = get_json(f"{url}/limit/{page_size}/offset/{len(ids)}")
        except HTTPError as error:
            if error.code == 412 and json.load(error).get("error", {}).get("code") == "372":
                return ids  # The last full page was also the end of the catalogue.
            raise
        batch = result["data"]["dataset"]
        ids.extend(str(row["did"]) for row in batch)
        if len(batch) < page_size:
            return ids


def openneuro():
    query = """
        query ListSnapshots($after: String) {
          datasets(first: 100, after: $after) {
            edges { node { id public latestSnapshot { id tag } } }
            pageInfo { hasNextPage endCursor }
          }
        }
    """
    ids = []
    after = None
    while True:
        result = get_json(
            "https://openneuro.org/crn/graphql",
            payload={"query": query, "variables": {"after": after}},
        )
        for error in result.get("errors", []):
            # A public catalogue row can point to a dataset with no accessible snapshot.
            if error["path"][-1] != "latestSnapshot" or "404 Not Found" not in error["message"]:
                raise ValueError(error["message"])
        page = result["data"]["datasets"]
        for edge in page["edges"]:
            if edge is None:  # GraphQL propagates a missing snapshot to the edge.
                continue
            dataset = edge["node"]
            snapshot = dataset["latestSnapshot"]
            if dataset["public"] and snapshot and SNAPSHOT_TAG.fullmatch(snapshot["tag"]):
                ids.append(snapshot["id"])
        if not page["pageInfo"]["hasNextPage"]:
            return ids
        after = page["pageInfo"]["endCursor"]


def pangaea():
    pages = sitemap_locations("https://doi.pangaea.de/sitemap.xml")
    with ThreadPoolExecutor(max_workers=3) as pool:
        return [url.rsplit("/", 1)[1] for page in pool.map(sitemap_locations, pages) for url in page]


INVENTORIES = {
    "mdposit": mdposit,
    "metabolights": metabolights,
    "openml": openml,
    "openneuro": openneuro,
    "pangaea": pangaea,
}
