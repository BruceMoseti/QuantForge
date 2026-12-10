"""Download the pinned public sample from LOBSTER; never add it to the repo."""

import hashlib
import io
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://php.lobsterdata.com/info/sample/LOBSTER_SampleFile_AAPL_2012-06-21_5.zip"
SHA256 = "46419dd0d6106be5fcf43600ccd08b2baa5d4cfb76284f1c58773537a3adac50"
MAX_BYTES = 8 * 1024 * 1024
PREFIX = "AAPL_2012-06-21_34200000_57600000"


def main() -> None:
    target = ROOT / ".artifacts"
    files = [f"{PREFIX}_{kind}_5.csv" for kind in ("message", "orderbook")]
    with urllib.request.urlopen(SOURCE, timeout=30) as reply:
        raw = reply.read(MAX_BYTES + 1)
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise SystemExit("LOBSTER sample hash changed; check the source before using new data")
    target.mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for name in files:
            member, = [entry for entry in archive.namelist() if Path(entry).name == name]
            path = target / name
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


if __name__ == "__main__":
    main()
