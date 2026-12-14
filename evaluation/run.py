"""Evaluate the saved samples with Search Readiness Evaluator or F-UJI."""

import argparse
import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from socket import EAI_AGAIN, gaierror
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(HERE.parent))

from evaluation import fuji
from src.clients.http_client import retry_after_seconds
from src.server import ADAPTERS, evaluate_reference


DEFAULT_DATA_DIR = HERE / "data"
DEFAULT_RESULTS_DIR = HERE / "results"
FUJI_RESULTS_DIR = HERE / "results-fuji-inputs"
MAX_FETCH_ATTEMPTS = 3


def read_sample(repository, limit, data_dir=DEFAULT_DATA_DIR):
    path = data_dir / f"{repository}.txt"
    identifiers = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    if not identifiers or len(identifiers) != len(set(identifiers)):
        raise ValueError(f"{path} must contain a nonempty sample of unique identifiers.")
    for identifier in identifiers:
        if not identifier or not ADAPTERS[repository].can_handle(f"{repository}:{identifier}"):
            raise ValueError(f"Invalid {repository} identifier in {path}: {identifier!r}")
    return [(repository, identifier) for identifier in identifiers[:limit]]


def read_jobs(repository, limit, data_dir=DEFAULT_DATA_DIR, *, for_fuji=False):
    """Pair the lists by row so both tools save results under the same sample IDs."""
    sample = read_sample(repository, None, data_dir)
    submitted_ids = [None] * len(sample)
    if for_fuji:
        path = data_dir / f"{repository}_fuji.txt"
        submitted_ids = path.read_text(encoding="utf-8").splitlines()
        if len(submitted_ids) != len(sample):
            raise ValueError(f"{path} must have one F-UJI input per row of {repository}.txt.")
        if any(not identifier.strip() for identifier in submitted_ids) or len(set(submitted_ids)) != len(submitted_ids):
            raise ValueError(f"{path} must contain unique, nonempty F-UJI identifiers.")
    return [(*record, submitted_id) for record, submitted_id in zip(sample[:limit], submitted_ids[:limit])]


def save_result(path, result):
    # Only a fully written result becomes visible under the final filename.
    output = NamedTemporaryFile("w", dir=path.parent, suffix=".tmp", delete=False, encoding="utf-8")
    temporary = Path(output.name)
    try:
        with output:
            json.dump(result, output, ensure_ascii=False, separators=(",", ":"))
            output.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def retry_delay(error, attempt):
    """Retry transient fetch failures, deferring to the service for up to 30 seconds."""
    delay = 2 ** attempt
    if isinstance(error, HTTPError):
        if error.code not in (408, 429, 500, 502, 503, 504):
            return None
        delay = max(delay, retry_after_seconds(error.headers.get("Retry-After") if error.headers else None))
    else:
        reason = error.reason if isinstance(error, URLError) else error
        temporary_dns_error = isinstance(reason, gaierror) and reason.errno == EAI_AGAIN
        if not isinstance(reason, (TimeoutError, ConnectionError)) and not temporary_dns_error:
            return None
    return delay if delay <= 30 else None


def evaluate_one(repository, identifier, results_dir, *, fuji_client=None, fuji_identifier=None):
    filename_id = quote(identifier, safe="" if os.name == "nt" else ":")
    path = results_dir / repository / f"id_{filename_id}.json"
    legacy_journal = path.with_suffix(".partial.jsonl") if fuji_client is None else None
    if path.is_file():
        if legacy_journal is not None:
            legacy_journal.unlink(missing_ok=True)
        return "skipped", ""
    path.parent.mkdir(parents=True, exist_ok=True)
    record_loaded = False

    def mark_loaded(event):
        nonlocal record_loaded
        if event["event"] == "record_loaded":
            record_loaded = True

    for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
        try:
            if fuji_client is None:
                result = evaluate_reference(f"{repository}:{identifier}", repository, on_event=mark_loaded)
                del result["repositoryResponse"]
            else:
                result = fuji_client.evaluate(repository, fuji_identifier)
            break
        except Exception as error:
            delay = retry_delay(error, attempt) if not record_loaded and attempt < MAX_FETCH_ATTEMPTS else None
            if isinstance(error, HTTPError):
                error.close()
            if delay is None:
                return "error", f"{type(error).__name__}: {error}"
            time.sleep(delay)

    result["identifier"] = identifier
    save_result(path, result)
    if legacy_journal is not None:
        legacy_journal.unlink(missing_ok=True)
    return "saved", ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", choices=("search-readiness-evaluator", "fuji"),
                        default="search-readiness-evaluator", metavar="TOOL",
                        help="Choose %(default)s (the default) or fuji.")
    parser.add_argument("--repository", choices=sorted(ADAPTERS), nargs="+",
                        help="Process repositories in this order (default: all, alphabetically).")
    parser.add_argument("--workers", type=int, default=4,
                        help="Concurrent records (default: 4). LLM_MAX_CONCURRENCY separately limits LLM calls (default: 2).")
    parser.add_argument("--limit", type=int, help="Use only the first N sampled IDs per repository.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR,
                        help="Folder containing the sample lists, including *_fuji.txt for F-UJI.")
    parser.add_argument("--results-dir", type=Path,
                        help="Destination for this run (default: evaluation/results or evaluation/results-fuji-inputs).")
    fuji_options = parser.add_argument_group("F-UJI options")
    fuji_options.add_argument("--fuji-url", default=os.environ.get("FUJI_URL") or fuji.DEFAULT_URL,
                              help=f"Full F-UJI /evaluate URL (default: FUJI_URL or {fuji.DEFAULT_URL}).")
    fuji_options.add_argument("--fuji-timeout", type=int, default=fuji.DEFAULT_TIMEOUT,
                              help=f"HTTP timeout in seconds (default: {fuji.DEFAULT_TIMEOUT}).")
    fuji_options.add_argument("--fuji-requests-per-minute", type=int, default=fuji.DEFAULT_REQUESTS_PER_MINUTE,
                              help=f"Shared rate for all workers (default: {fuji.DEFAULT_REQUESTS_PER_MINUTE}/min).")
    fuji_options.add_argument("--fuji-headless", action="store_true",
                              help="Ask F-UJI to render landing pages with its headless browser.")
    args = parser.parse_args()
    if args.workers < 1 or (args.limit is not None and args.limit < 1):
        parser.error("--workers and --limit must be positive.")
    fuji_client = None
    results_dir = args.results_dir or DEFAULT_RESULTS_DIR
    if args.tool == "fuji":
        results_dir = args.results_dir or FUJI_RESULTS_DIR
        if results_dir.resolve() == DEFAULT_RESULTS_DIR.resolve():
            parser.error("Use a different --results-dir for F-UJI than evaluation/results.")
        try:
            endpoint = urlsplit(args.fuji_url)
            if (endpoint.scheme not in {"http", "https"} or not endpoint.hostname
                    or endpoint.username is not None or endpoint.password is not None):
                raise ValueError
        except ValueError:
            parser.error("--fuji-url must be an HTTP(S) URL without embedded credentials.")
        if args.fuji_timeout < 1:
            parser.error("--fuji-timeout must be positive.")
        username, password = os.environ.get("FUJI_USERNAME"), os.environ.get("FUJI_PASSWORD")
        if bool(username) != bool(password):
            parser.error("Set both FUJI_USERNAME and FUJI_PASSWORD for F-UJI Basic authentication.")
        try:
            fuji_client = fuji.FujiClient(
                url=args.fuji_url, timeout=args.fuji_timeout,
                basic_auth=(username, password) if username and password else None,
                use_headless=args.fuji_headless, requests_per_minute=args.fuji_requests_per_minute,
            )
        except ValueError as error:
            parser.error(str(error))

    repositories = dict.fromkeys(args.repository or sorted(ADAPTERS))
    try:
        samples = [read_jobs(repo, args.limit, args.data_dir, for_fuji=fuji_client is not None)
                   for repo in repositories]
    except (OSError, ValueError) as error:
        parser.error(str(error))
    total = sum(len(sample) for sample in samples)
    if fuji_client is None and not os.environ.get("LLM_URL", "").strip():
        print("LLM_URL is unset. Semantic model calls will return UNSURE.", file=sys.stderr, flush=True)

    counts = Counter()
    completed = 0
    pool = ThreadPoolExecutor(max_workers=args.workers)
    try:
        for sample in samples:
            futures = {
                pool.submit(evaluate_one, repository, identifier, results_dir,
                            fuji_client=fuji_client, fuji_identifier=submitted_id): (repository, identifier)
                for repository, identifier, submitted_id in sample
            }
            for future in as_completed(futures):
                repository, identifier = futures[future]
                status, detail = future.result()
                counts[status] += 1
                completed += 1
                print(f"[{completed}/{total}] {repository} {identifier} {status} {detail}".rstrip(), flush=True)
    finally:
        if fuji_client is not None:
            fuji_client.cancel_pending()
        pool.shutdown(cancel_futures=True)
    print(f"Saved {counts['saved']}, skipped {counts['skipped']}, errors {counts['error']}.")
    return int(bool(counts["error"]))


if __name__ == "__main__":
    sys.exit(main())
