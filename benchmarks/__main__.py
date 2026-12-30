"""Compare the implemented protocols: python -m benchmarks."""

import argparse
import json
from pathlib import Path

from .compare import same
from .report import render
from .runner import run

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "results"


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks", description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--samples", type=_positive, default=5, help="random inputs per case")
    parser.add_argument("--repeats", type=_positive, default=5, help="timed runs of each input")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument(
        "--check",
        type=Path,
        metavar="RESULTS_JSON",
        help="rerun with that file's settings and compare exact and outputs; write nothing",
    )
    args = parser.parse_args(argv)

    if args.check:
        recorded = json.loads(args.check.read_text(encoding="utf-8"))
        settings = recorded["exact"]["settings"]
        fresh = run(settings["samples"], 1, settings["seed"])
        changed = [
            f"{section}.{key}"
            for section in ("exact", "outputs")
            for key in fresh[section]
            if not same(fresh[section][key], recorded.get(section, {}).get(key))
        ]
        if changed:
            print(f"Results differ from {args.check}: {', '.join(changed)}")
            return 1
        print(f"Exact results and output states match {args.check}")
        return 0

    results = run(args.samples, args.repeats, args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(results, indent=2, allow_nan=False) + "\n"
    (args.output_dir / "results.json").write_text(text, encoding="utf-8")
    summary = render(results)
    (args.output_dir / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)
    print(f"Wrote results.json and summary.md to {args.output_dir}")
    failed = [c for c in results["exact"]["cases"] if c["status"] == "failed"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
