"""Run the same frozen protocol on the published LOBSTER samples."""

import argparse
import json
import subprocess
import sys

from .fetch_sample import ARCHIVE_SHA256, DATE, ROOT, sample_files

LATENCY_SOURCE = "Exchange-to-book capture in an Ubuntu 26.04 arm64 VM; synthetic traffic with 2% injected packet loss"


def replay(ticker: str) -> dict:
    messages, book = sample_files(ticker)
    command = [
        sys.executable, "-m", "quantforge",
        "--messages", str(messages),
        "--orderbook", str(book),
        "--latency", str(ROOT / "results/latency-trace.csv.gz"),
        "--source", f"LOBSTER {ticker}, {DATE}, depth 5",
        "--latency-source", LATENCY_SOURCE,
        "--shares", "100", "--interval", "1", "--horizon", "1", "--fee-bps", "0.3", "--seed", "42",
    ]
    try:
        return json.loads(subprocess.check_output(command, cwd=ROOT))
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"{ticker} replay failed (exit {exc.returncode})") from None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="run all five depth-five books, not just AAPL")
    args = parser.parse_args()
    # Replay one book at a time so only one session's snapshots are held in memory.
    results = {ticker: replay(ticker) for ticker in ARCHIVE_SHA256} if args.all else replay("AAPL")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
