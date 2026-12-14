"""Draw 200 public record identifiers per repository for the thesis evaluation."""

import argparse
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(HERE.parent))

from evaluation.sampling.indexes import INDEXES
from evaluation.sampling.inventories import INVENTORIES
from src.server import ADAPTERS


SIZE = 200
# Preserve the original per-repository seeds used for the December 2026 draw.
SEED = "20261201"
SLASH_SEED = {"cern-open-data", "gbif", "mast", "nomad-central"}


def draw(repository):
    separator = "/" if repository in SLASH_SEED else ":"
    rng = random.Random(f"{SEED}{separator}{repository}")
    if repository in INVENTORIES:
        identifiers = set(INVENTORIES[repository]())
        adapter = ADAPTERS[repository]
        population = sorted(key for key in identifiers if adapter.can_handle(f"{repository}:{key}"))
        print(f"{repository}: {len(population):,} eligible identifiers", flush=True)
        return rng.sample(population, SIZE)
    return INDEXES[repository](rng, SIZE)


def main():
    repositories = sorted(INVENTORIES.keys() | INDEXES.keys())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", choices=repositories, nargs="+", help="Default: all repositories.")
    parser.add_argument("--data-dir", type=Path, default=HERE / "data")
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    for name in dict.fromkeys(args.repository or repositories):
        sample = draw(name)
        if len(sample) != SIZE or len(set(sample)) != SIZE:
            raise ValueError(f"{name}: expected {SIZE} distinct identifiers")
        if any(not ADAPTERS[name].can_handle(f"{name}:{key}") for key in sample):
            raise ValueError(f"{name}: the catalogue returned an unsupported identifier")
        path = args.data_dir / f"{name}.txt"
        path.write_text("\n".join(sample) + "\n", encoding="utf-8")
        print(f"Wrote {len(sample)} identifiers to {path}", flush=True)


if __name__ == "__main__":
    main()
