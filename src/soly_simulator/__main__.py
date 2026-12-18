"""Stream synthetic v1 raw measurements to a new JSONL file."""

import argparse
import gzip
import json
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from itertools import islice
from pathlib import Path
from random import Random

START = datetime(2026, 1, 1)
DEFAULT_COUNT = 1_000_000
CHANGES_PER_MINUTE = 5
# Five replay ticks start at the exclusive end and finish 40 seconds later.
REPLAY_TAIL = timedelta(minutes=1, seconds=40)
MAX_COUNT = CHANGES_PER_MINUTE * (
    (datetime.max - START - REPLAY_TAIL) // timedelta(minutes=1)
)


def validate_count(count: int) -> None:
    if not 0 <= count <= MAX_COUNT or count % CHANGES_PER_MINUTE:
        raise ValueError(
            f"--count must be a multiple of {CHANGES_PER_MINUTE} between 0 and {MAX_COUNT}"
        )


def readings(seed: int) -> Iterator[tuple[int, str, str]]:
    """Alternate grid charging and solar generation with equal discharge."""
    rng = Random(seed)
    minute = 0
    while True:
        watts = rng.choice((600, 900, 1200))
        for sign in (1, -1):
            # A constant 600 W household load, with power split over two batteries.
            yield minute, "pv", "0" if sign == 1 else "1.2"
            yield minute, "grid", str(sign * (600 + watts) / 1000)
            yield minute, "battery_net", str(sign * watts)
            yield minute, "shelly_1", str(sign * watts // 2)
            yield minute, "shelly_2", str(sign * watts // 2)
            if minute == 0:
                yield minute, "soc_1", "50"
                yield minute, "soc_2", "50"
                yield minute, "wallbox", "0"
            minute += 1


def generate(seed: int, count: int) -> Iterator[bytes]:
    validate_count(count)
    for minute, role, state in islice(readings(seed), count + 8):
        ts = (START + timedelta(minutes=minute)).isoformat() + "Z"
        event = {
            "entity_id": f"sensor.demo_{role}",
            "state": state,
            "ts": ts,
            "measurement_kind": "change" if minute else "snapshot",
        }
        if minute == 0:
            event["valid_from"] = ts
        yield (json.dumps(event, separators=(",", ":")) + "\n").encode()


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", required=True, type=Path, help="new JSONL file (.gz for gzip)"
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--count",
        type=int,
        default=DEFAULT_COUNT,
        help="changes after eight snapshots (nonnegative multiple of 5, default: %(default)s)",
    )
    args = parser.parse_args(argv)
    try:
        validate_count(args.count)
        with args.output.open("xb") as output:
            lines = generate(args.seed, args.count)
            if args.output.suffix == ".gz":
                # Keep the path and creation time out of the gzip header.
                with gzip.GzipFile(
                    filename="", mode="wb", fileobj=output, mtime=0
                ) as compressed:
                    compressed.writelines(lines)
            else:
                output.writelines(lines)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
