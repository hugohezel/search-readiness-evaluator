# Evaluation

`run.py` evaluates the sample in `evaluation/data/` and saves one JSON result per completed record, by default under `evaluation/results/` for Search Readiness Evaluator and `evaluation/results-fuji-inputs/` for F-UJI.

Run the commands from the repository root.

## Search Readiness Evaluator

For semantic checks, set `LLM_URL` to the model endpoint and provide `LLM_MODEL` and `LLM_API_KEY` as needed. `LLM_RESPONSE_FORMAT` accepts `json_schema` (default) or `json_object`. `LLM_TIMEOUT` defaults to 60 seconds, and `LLM_MAX_CONCURRENCY` defaults to 2 concurrent model requests.

```sh
python3 evaluation/run.py
```

## F-UJI

Build and start F-UJI 4.0.1 locally with Podman.

```sh
podman build -f evaluation/Containerfile.fuji -t localhost/diplomka-fuji:4.0.1 .
podman run --rm -d --name diplomka-fuji -p 127.0.0.1:1071:1071 localhost/diplomka-fuji:4.0.1
```

Once the API is ready, run the evaluation with the container's default credentials.

```sh
FUJI_USERNAME=marvel FUJI_PASSWORD=wonderwoman python3 evaluation/run.py --tool fuji
```

For a different F-UJI instance that uses Basic authentication, set both `FUJI_USERNAME` and `FUJI_PASSWORD` to that instance's credentials.

## Command-line options

| Option | Effect |
| --- | --- |
| `--tool TOOL` | Select `search-readiness-evaluator` (default) or `fuji`. |
| `--repository REPO [REPO ...]` | Process one or more repositories in the given order. By default, process all repositories in alphabetical order. |
| `--limit N` | Process the first `N` sampled records per repository. By default, use the entire sample. |
| `--workers N` | Process up to `N` records concurrently within each repository. The default is 4. |
| `--data-dir DIR` | Read sample lists from `DIR`. The default is `evaluation/data/`. F-UJI pairs `<repo>.txt` with `<repo>_fuji.txt` by row. |
| `--results-dir DIR` | Save results under `DIR/<repo>/`. The runner skips records that already have a JSON result there and reserves `evaluation/results/` for Search Readiness Evaluator. |
| `-h`, `--help` | Show usage and exit. |

Accepted repository names are `cern-open-data`, `ena`, `gbif`, `mast`, `mdposit`, `metabolights`, `nomad-central`, `opencontext`, `openml`, `openneuro`, `pangaea`, and `zenodo`.

### F-UJI options

| Option | Effect |
| --- | --- |
| `--fuji-url URL` | Set the full HTTP(S) `/evaluate` endpoint. Defaults to `FUJI_URL` if set, otherwise `http://127.0.0.1:1071/fuji/api/v1/evaluate`. |
| `--fuji-timeout SECONDS` | Set the HTTP request timeout. The default is 180 seconds. |
| `--fuji-requests-per-minute N` | Limit request starts across all workers. The default is 10 per minute. |
| `--fuji-headless` | Enable headless browser rendering for every F-UJI request. By default, the runner enables it automatically for OpenNeuro landing-page URLs. |
