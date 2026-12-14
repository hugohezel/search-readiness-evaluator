"""Sample large public indexes by random rank or by checking candidate identifiers."""

import csv
import io
import time
from bisect import bisect_right
from calendar import monthrange
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from itertools import accumulate, islice
from urllib.parse import urlencode

from .api import fetch, get_json


CERN = "https://opendata.cern.ch"
ENA = "https://www.ebi.ac.uk/ebisearch/ws/rest/project"
GBIF = "https://api.gbif.org/v1/dataset"
MAST = "https://mast.stsci.edu/vo-tap/api/v0.1/caom/sync"
NOMAD = "https://nomad-lab.eu/prod/v1/api/v1/entries/query"
ZENODO_LIMIT = 25_000_000  # Above the latest allocated record on 2026-12-01.


def partition_offsets(rng, size, counts, total):
    """Draw from the whole index, then locate each rank in its API partition."""
    ends = list(accumulate(counts))
    if ends[-1] != total:
        raise ValueError("Partition counts do not match the public catalogue total.")
    for rank in rng.sample(range(total), size):
        group = bisect_right(ends, rank)
        yield group, rank - (ends[group - 1] if group else 0)


def cern(rng, size):
    def search(query, *, size=1, page=1):
        params = {"q": "type.primary:Dataset" + query, "size": size, "page": page}
        return get_json(CERN + "/api/records/", params=params)["hits"]

    # The integer range includes gaps. Long IDs are sparse, so add them explicitly.
    long_ids = []
    page = 1
    while True:
        hits = search(" AND recid:??????*", size=20, page=page)
        long_ids.extend(row["id"] for row in hits["hits"])
        if len(long_ids) == hits["total"]:
            break
        if not hits["hits"]:
            raise ValueError("CERN's index changed while collecting long IDs")
        page += 1
    candidates = [str(key) for key in range(1, 100000)] + sorted(set(long_ids))
    print(f"CERN: {search('')['total']} datasets, including {len(long_ids)} IDs of 6+ digits", flush=True)
    rng.shuffle(candidates)
    selected = []
    for start in range(0, len(candidates), 10):
        batch = candidates[start:start + 10]
        hits = search(" AND recid:(" + " OR ".join(batch) + ")", size=len(batch))
        found = {row["id"] for row in hits["hits"] if row["metadata"]["type"]["primary"] == "Dataset"}
        selected.extend(key for key in batch if key in found)
        if len(selected) >= size:
            return selected[:size]
    raise ValueError("Too few CERN datasets")


def gbif(rng, size):
    def record_at(offset):
        page = get_json(GBIF, params={"limit": 1, "offset": offset})
        if page["count"] != total:
            raise ValueError("GBIF dataset count changed during the draw")
        return page["results"][0]["key"]

    total = get_json(GBIF, params={"limit": 0})["count"]
    print(f"GBIF: {total} current registered datasets", flush=True)
    ranks = rng.sample(range(total), size)
    with ThreadPoolExecutor(max_workers=5) as pool:
        return list(pool.map(record_at, ranks))


def ena(rng, size):
    def search(query, rows=0, start=0):
        params = {"query": query, "size": rows, "start": start, "format": "json", "sort": "acc:ascending"}
        return get_json(ENA, params=params)

    # EBI Search limits deep pagination. Use disjoint publication quarters,
    # and include the open ends and studies with no publication date.
    periods = ["first_public_date:[* TO 1999-12-31]"]
    for year in range(2000, 2027):
        for month in (1, 4, 7, 10):
            last_month = month + 2
            last_day = monthrange(year, last_month)[1]
            periods.append(f"first_public_date:[{year}-{month:02}-01 TO {year}-{last_month:02}-{last_day:02}]")
    periods.extend(["first_public_date:[2027-01-01 TO *]", "*:* AND NOT first_public_date:[* TO *]"])

    def accession_at(position):
        group, offset = position
        page = search(periods[group], rows=1, start=offset)
        if page["hitCount"] != counts[group]:
            raise ValueError("The ENA Study index changed during the draw.")
        return page["entries"][0]["id"]

    total = search("*:*")["hitCount"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = [page["hitCount"] for page in pool.map(search, periods)]
        if max(counts) > 100_000:
            raise ValueError("An ENA date partition exceeds the EBI Search offset limit.")
        return list(pool.map(accession_at, partition_offsets(rng, size, counts, total)))


def mast(rng, size):
    def query(adql):
        params = {"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": adql}
        rows = csv.DictReader(io.StringIO(fetch(MAST, params=params).decode()))
        if rows.fieldnames != ["obsid"]:
            raise ValueError(f"Unexpected MAST TAP response: {rows.fieldnames}")
        return [int(row["obsid"]) for row in rows]

    def unique_matches(candidates):
        keys = ",".join(candidates)
        counts = Counter(query(f"SELECT obsid FROM dbo.obspointing WHERE obsid IN ({keys})"))
        return {str(key) for key, count in counts.items() if count == 1}

    maximum, = query("SELECT TOP 1 obsid FROM dbo.obspointing ORDER BY obsid DESC")
    print(f"MAST: testing obsid values between 1 and {maximum}", flush=True)
    return sample_public_ids(rng, size, maximum, unique_matches, batch_size=250, workers=1)


def nomad(rng, size):
    """Resolve uniform global ranks through time buckets below the API's offset limit."""
    def iso(milliseconds):
        return datetime.fromtimestamp(milliseconds / 1000, timezone.utc).isoformat()

    def histogram(period):
        payload = {
            "owner": "public", "query": {"entry_create_time": period} if period else {},
            "pagination": {"page_size": 0},
            "aggregations": {"times": {"auto_date_histogram": {
                "quantity": "entry_create_time", "buckets": 200,
            }}},
        }
        response = get_json(NOMAD, payload=payload)
        buckets = response["aggregations"]["times"]["auto_date_histogram"]["data"]
        count = response["pagination"]["total"]
        if sum(bucket["count"] for bucket in buckets) != count:
            raise ValueError("The NOMAD date histogram does not cover all matching records")
        return count, buckets

    def resolve(buckets, ranks, upper=None):
        """Reduce the global ranks to offsets in small, disjoint search results."""
        tasks = []
        start = 0
        for i, bucket in enumerate(buckets):
            end = start + bucket["count"]
            offsets = [rank - start for rank in ranks if start <= rank < end]
            start = end
            if not offsets:
                continue
            period = {"gte": iso(bucket["value"])}
            stop = iso(buckets[i + 1]["value"]) if i + 1 < len(buckets) else upper
            if stop is not None:
                period["lt"] = stop
            if bucket["count"] <= 10000:
                tasks.extend((period, offset) for offset in offsets)
                continue
            count, children = histogram(period)
            if count != bucket["count"]:
                raise ValueError("NOMAD counts changed during the draw")
            if max(child["count"] for child in children) == count:
                # Bulk uploads may give hundreds of thousands of entries the same timestamp.
                tasks.extend((period, offset) for offset in sorted(offsets))
            else:
                tasks.extend(resolve(children, offsets, stop))
        return tasks

    @lru_cache(maxsize=None)
    def range_count(start, stop, lower, upper):
        period = {"gte": start}
        if stop is not None:
            period["lt"] = stop
        payload = {"owner": "public", "pagination": {"page_size": 0}, "query": {
            "entry_create_time": period, "entry_id": {"gte": lower, "lt": upper},
        }}
        return get_json(NOMAD, payload=payload)["pagination"]["total"]

    def record_at(task):
        period, offset = task
        query = {"entry_create_time": period}
        # Bisect the sorted ID alphabet when bulk imports exceed the offset limit.
        alphabet = "-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz"
        prefix = ""
        while offset >= 10000:
            left, right = 0, len(alphabet)
            while right - left > 1 and offset >= 10000:
                middle = (left + right) // 2
                count = range_count(period["gte"], period.get("lt"), prefix + alphabet[left], prefix + alphabet[middle])
                if offset < count:
                    right = middle
                else:
                    left = middle
                    offset -= count
            lower = prefix + alphabet[left]
            upper = prefix + (alphabet[right] if right < len(alphabet) else "{")
            query["entry_id"] = {"gte": lower, "lt": upper}
            prefix = lower
        payload = {"owner": "public", "query": query, "required": {"include": ["entry_id"]},
                   "pagination": {"order_by": "entry_id", "page_size": 1, "page_offset": offset}}
        return get_json(NOMAD, payload=payload)["data"][0]["entry_id"]

    total, buckets = histogram({})
    print(f"NOMAD: {total} public entries", flush=True)
    tasks = resolve(buckets, rng.sample(range(total), size))
    with ThreadPoolExecutor(max_workers=5) as pool:
        selected = list(pool.map(record_at, tasks))
    rng.shuffle(selected)
    return selected


def opencontext(rng, size):
    # Uniform positions in the complete catalogue. Prefixes keep individual
    # offsets small enough for the live index to serve efficiently.
    def query(prefix="", start=0):
        params = {"type": "subjects", "response": "metadata,uuid", "rows": 1, "start": start}
        if prefix:
            params["uuid"] = prefix + "*"
        url = "https://opencontext.org/query/.json?" + urlencode(params)
        result = get_json(url, agent="oc-api-client")
        time.sleep(1)  # Each worker makes at most one request per second.
        return result

    prefixes = "0123456789abcdef"
    total = query()["totalResults"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        counts = [page["totalResults"] for page in pool.map(query, prefixes)]
        def identifier_at(position):
            index, start = position
            page = query(prefixes[index], start)
            if page["totalResults"] != counts[index] or page["startIndex"] != start:
                raise ValueError("Open Context catalogue changed during sampling")
            identifier, = page["uuids"]
            if not identifier.startswith(prefixes[index]):
                raise ValueError("Unexpected Open Context UUID")
            return identifier

        ids = list(pool.map(identifier_at, partition_offsets(rng, size, counts, total)))
    print(f"Open Context: {total:,} subjects", flush=True)
    return ids


def unique_candidates(rng, limit):
    drawn = set()
    while len(drawn) < limit:
        candidate = rng.randint(1, limit)
        if candidate not in drawn:
            drawn.add(candidate)
            yield str(candidate)


def sample_public_ids(rng, size, limit, lookup, *, batch_size, workers):
    # Uniformly draw positions without replacement. Retain public records in
    # draw order, independently of response order and the number of workers.
    candidates = unique_candidates(rng, limit)
    selected = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while len(selected) < size:
            batches = [list(islice(candidates, batch_size)) for _ in range(workers)]
            batches = [batch for batch in batches if batch]
            if not batches:
                raise ValueError("Too few public records in the specified ID range.")
            for batch, found in zip(batches, pool.map(lookup, batches)):
                if not found.issubset(batch):
                    raise ValueError("Search returned records outside the requested batch.")
                selected.extend(candidate for candidate in batch if candidate in found)
            print(f"Confirmed {len(selected)} public identifiers", flush=True)
    return selected[:size]


def public_zenodo_ids(candidates):
    # A public API request can return up to 25 records, including earlier versions.
    params = {
        "q": "id:(" + " OR ".join(candidates) + ")",
        "size": len(candidates),
        "allversions": "true",
    }
    url = "https://zenodo.org/api/records?" + urlencode(params)
    hits = get_json(url)["hits"]
    found = {str(record["id"]) for record in hits["hits"]}
    if len(found) != hits["total"]:
        raise ValueError("Zenodo returned incomplete search results.")
    return found


def zenodo(rng, size):
    return sample_public_ids(rng, size, ZENODO_LIMIT, public_zenodo_ids, batch_size=25, workers=3)


INDEXES = {
    "cern-open-data": cern,
    "ena": ena,
    "gbif": gbif,
    "mast": mast,
    "nomad-central": nomad,
    "opencontext": opencontext,
    "zenodo": zenodo,
}
