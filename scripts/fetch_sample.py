"""Download pinned public samples from LOBSTER; never add them to the repo."""

import argparse
import hashlib
import io
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE = "2012-06-21"
SAMPLE_URL = "https://php.lobsterdata.com/info/sample/"
ARCHIVE_SHA256 = {
    "AAPL": "46419dd0d6106be5fcf43600ccd08b2baa5d4cfb76284f1c58773537a3adac50",
    "AMZN": "23290152d0a588359ac59a969d385748112de5733065c81f5ba3ae9d770f74db",
    "GOOG": "a1146b74a3951cc34a8571c75940b7fd498445e48949123cae88a29a4e8b5441",
    "INTC": "2c76234e46906591598b893c5bab853f67e956c1520171b36f7df644dc35c96e",
    "MSFT": "94e65c07786b8d54712fe9a12aee29d51f418d402e96b6e21b4af1d0bd44131d",
}
MAX_BYTES = 8 * 1024 * 1024


def sample_files(ticker: str) -> tuple[Path, Path]:
    prefix = f"{ticker}_{DATE}_34200000_57600000"
    target = ROOT / ".artifacts"
    return target / f"{prefix}_message_5.csv", target / f"{prefix}_orderbook_5.csv"


def fetch_sample(ticker: str) -> None:
    url = f"{SAMPLE_URL}LOBSTER_SampleFile_{ticker}_{DATE}_5.zip"
    with urllib.request.urlopen(url, timeout=30) as reply:
        raw = reply.read(MAX_BYTES + 1)
    if hashlib.sha256(raw).hexdigest() != ARCHIVE_SHA256[ticker]:
        raise SystemExit(f"{ticker} sample hash changed; check the source before using new data")
    (ROOT / ".artifacts").mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for path in sample_files(ticker):
            member, = [entry for entry in archive.namelist() if Path(entry).name == path.name]
            if path.exists():
                with path.open("rb") as existing, archive.open(member) as trusted:
                    if hashlib.file_digest(existing, "sha256").digest() != hashlib.file_digest(
                        trusted, "sha256"
                    ).digest():
                        raise SystemExit(f"Existing file differs from the sample: {path}")
            else:
                with archive.open(member) as src, path.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
            print(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="download all five depth-five books, not just AAPL")
    args = parser.parse_args()
    for ticker in ARCHIVE_SHA256 if args.all else ("AAPL",):
        fetch_sample(ticker)


if __name__ == "__main__":
    main()
