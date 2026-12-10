"""Read aligned LOBSTER message and post-event book files."""

import csv
from dataclasses import dataclass
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

Level = tuple[int, int]
NS_PER_SECOND = 1_000_000_000
DAY_NS = 86_400 * NS_PER_SECOND
DUMMY_PRICE = 9_999_999_999
VISIBLE = (1, 2, 3, 4)
TIMESTAMP_NOISE_NS = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Book:
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    @property
    def mid_twice(self) -> int | None:
        if self.bids and self.asks and self.bids[0][0] < self.asks[0][0]:
            return self.bids[0][0] + self.asks[0][0]
        return None


@dataclass(frozen=True, slots=True)
class Snapshot:
    time_ns: int
    book: Book
    trading: bool

    @property
    def mid_twice(self) -> int | None:
        return self.book.mid_twice if self.trading else None


@dataclass(slots=True)
class Audit:
    rows: int = 0
    normalized_timestamp_rows: int = 0
    visible_delta_checks: int = 0
    event_price_outside_depth: int = 0
    unchanged_book_checks: int = 0
    unverified_rows: int = 0
    mismatched_rows: int = 0
    first_mismatch: str | None = None


def timestamp_ns(value: str) -> int:
    return _timestamp_ns(value, normalize_export_noise=False)[0]


def _timestamp_ns(value: str, *, normalize_export_noise: bool) -> tuple[int, bool]:
    whole, dot, fraction = value.partition(".")
    if not whole.isascii() or not whole.isdecimal() or (
        dot and (not fraction.isascii() or not fraction.isdecimal())
    ):
        raise ValueError(f"invalid seconds since midnight: {value!r}")
    time = int(whole) * NS_PER_SECOND + int(fraction[:9].ljust(9, "0"))
    extra = fraction[9:]
    if extra:
        if not normalize_export_noise:
            raise ValueError(f"invalid seconds since midnight: {value!r}")
        remainder = Decimal(f"0.{extra}")
        if remainder >= 1 - TIMESTAMP_NOISE_NS:
            time += 1
        elif remainder > TIMESTAMP_NOISE_NS:
            raise ValueError(f"message timestamp is not within {TIMESTAMP_NOISE_NS} ns of a nanosecond: {value!r}")
    if time >= DAY_NS:
        raise ValueError("timestamp is outside a single session day")
    return time, bool(extra)


def _levels(values: list[int], side: int) -> tuple[Level, ...]:
    levels = []
    padded = False
    for price, quantity in zip(values[::2], values[1::2], strict=True):
        if price == -side * DUMMY_PRICE and quantity == 0:
            padded = True
            continue
        if padded or not 0 < price < DUMMY_PRICE or quantity <= 0:
            raise ValueError("bad book price, size, or padding")
        if levels and side * price >= side * levels[-1][0]:
            raise ValueError("book levels are not in strict price order")
        levels.append((price, quantity))
    return tuple(levels)


def _known(levels: tuple[Level, ...], price: int, side: int, depth: int) -> bool:
    # A zero inside the reported price range is known. A zero beyond the last
    # level is only known when the feed padded that side instead of truncating it.
    return len(levels) < depth or side * price >= side * levels[-1][0]


def _visible_error(
    before: Book, after: Book, side: int, price: int, delta: int, depth: int
) -> tuple[bool, str | None]:
    old_target = before.bids if side == 1 else before.asks
    new_target = after.bids if side == 1 else after.asks
    verified_target = _known(old_target, price, side, depth) and _known(new_target, price, side, depth)
    for direction, old, new in ((1, before.bids, after.bids), (-1, before.asks, after.asks)):
        old_sizes, new_sizes = dict(old), dict(new)
        prices = old_sizes.keys() | new_sizes.keys()
        if direction == side and verified_target:
            prices.add(price)
        for level_price in prices:
            if not (_known(old, level_price, direction, depth) and _known(new, level_price, direction, depth)):
                continue
            expected = delta if direction == side and level_price == price else 0
            actual = new_sizes.get(level_price, 0) - old_sizes.get(level_price, 0)
            if expected != actual:
                return verified_target, f"side={direction} price={level_price}: expected {expected:+d}, got {actual:+d}"
    return verified_target, None


def load_session(messages: Path, orderbook: Path) -> tuple[list[Snapshot], Audit]:
    """Validate what is observable; don't infer the unseen order queue."""
    snapshots: list[Snapshot] = []
    audit = Audit()
    depth = 0
    trading = True
    with messages.open(newline="", encoding="utf-8") as event_file, orderbook.open(
        newline="", encoding="utf-8"
    ) as book_file:
        pairs = zip_longest(csv.reader(event_file), csv.reader(book_file))
        for line, (event, row) in enumerate(pairs, 1):
            try:
                if event is None or row is None:
                    raise ValueError("message and book files have different row counts")
                if len(event) != 6 or not row or len(row) % 4:
                    raise ValueError("expected six message fields and four book fields per level")
                if line == 1:
                    depth = len(row) // 4
                elif len(row) != 4 * depth:
                    raise ValueError("book depth changed within the file")
                time, normalized = _timestamp_ns(event[0], normalize_export_noise=True)
                audit.normalized_timestamp_rows += normalized
                kind, order_id, quantity, price, side = map(int, event[1:])
                if kind not in range(1, 8) or order_id < 0 or quantity < 0:
                    raise ValueError("invalid event type, order ID, or quantity")
                if kind in VISIBLE and (side not in (-1, 1) or price <= 0 or quantity == 0):
                    raise ValueError("invalid visible event side, price, or quantity")
                if snapshots and time < snapshots[-1].time_ns:
                    raise ValueError("message timestamps went backwards")
                if kind == 7:
                    if price not in (-1, 0, 1):
                        raise ValueError("invalid trading halt state")
                    trading = price == 1  # Quoting-only (0) does not allow execution.
                values = list(map(int, row))
                bids, asks = [], []
                for j in range(0, len(values), 4):
                    asks.extend(values[j:j + 2])
                    bids.extend(values[j + 2:j + 4])
                next_book = Book(_levels(bids, 1), _levels(asks, -1))
                error = None
                if not snapshots or kind == 6:
                    audit.unverified_rows += 1
                elif kind in VISIBLE:
                    delta = quantity if kind == 1 else -quantity
                    checked, error = _visible_error(
                        snapshots[-1].book, next_book, side, price, delta, depth
                    )
                    audit.visible_delta_checks += checked
                    audit.event_price_outside_depth += not checked
                else:
                    audit.unchanged_book_checks += 1
                    if next_book != snapshots[-1].book:
                        error = "hidden execution or halt changed the displayed book"
                if error:
                    audit.mismatched_rows += 1
                    if audit.first_mismatch is None:
                        audit.first_mismatch = f"row {line}: {error}"
                snapshots.append(Snapshot(time, next_book, trading))
                audit.rows += 1
            except ValueError as exc:
                raise ValueError(f"row {line}: {exc}") from exc
    if not snapshots:
        raise ValueError("empty session")
    return snapshots, audit
