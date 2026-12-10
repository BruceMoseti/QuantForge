"""Build firm features using only values available at each decision time."""

import argparse
import csv
import sys
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Release:
    firm_id: str
    feature: str
    period_end: date
    available_at: datetime
    value: Decimal


def point_in_time(
    releases: list[Release], decisions: list[tuple[str, datetime]]
) -> Iterator[tuple[datetime, Release]]:
    by_firm = defaultdict(list)
    seen = set()
    for release in releases:
        key = (release.firm_id, release.feature, release.period_end, release.available_at)
        if key in seen:
            raise ValueError(f"ambiguous duplicate release: {key}")
        seen.add(key)
        by_firm[release.firm_id].append(release)
    for rows in by_firm.values():
        rows.sort(key=lambda row: row.available_at)

    firm, cursor, latest = None, 0, {}
    for new_firm, decision_at in sorted(decisions):
        if new_firm != firm:
            firm, cursor, latest = new_firm, 0, {}
        rows = by_firm.get(firm, [])
        while cursor < len(rows) and rows[cursor].available_at <= decision_at:
            release = rows[cursor]
            incumbent = latest.get(release.feature)
            if incumbent is None or release.period_end >= incumbent.period_end:
                latest[release.feature] = release
            cursor += 1
        for feature in sorted(latest):
            yield decision_at, latest[feature]


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"expected a timestamp with an explicit offset: {value!r}")
    return parsed.astimezone(UTC)


def _rows(path: Path, fields: tuple[str, ...]) -> Iterator[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or not set(fields).issubset(reader.fieldnames):
            raise ValueError(f"{path.name} needs columns: {', '.join(fields)}")
        for row in reader:
            if any(not row[key] or not row[key].strip() for key in fields):
                raise ValueError(f"{path.name}:{reader.line_num}: missing field")
            yield {key: row[key].strip() for key in fields}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--releases", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    args = parser.parse_args()
    try:
        releases = []
        fields = ("firm_id", "feature", "period_end", "available_at", "value")
        for row in _rows(args.releases, fields):
            available_at, period = _utc(row["available_at"]), date.fromisoformat(row["period_end"])
            value = Decimal(row["value"])
            if period > available_at.date() or not value.is_finite():
                raise ValueError("period cannot end after availability; values must be finite")
            releases.append(Release(row["firm_id"], row["feature"], period, available_at, value))
        decisions = [
            (row["firm_id"], _utc(row["decision_at"]))
            for row in _rows(args.decisions, ("firm_id", "decision_at"))
        ]
        if not decisions or len(decisions) != len(set(decisions)):
            raise ValueError("decision rows must be nonempty and unique")
        rows = point_in_time(releases, decisions)
        writer = csv.writer(sys.stdout)
        writer.writerow((*fields, "decision_at"))
        for time, release in rows:
            writer.writerow((
                release.firm_id, release.feature, release.period_end, release.available_at.isoformat(),
                release.value, time.isoformat(),
            ))
    except (OSError, ValueError, InvalidOperation) as exc:
        parser.exit(2, f"quantforge panel: {exc}\n")


if __name__ == "__main__":
    main()
