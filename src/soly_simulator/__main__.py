"""Stream synthetic v1 raw measurements to a new JSONL file."""

import argparse
import json
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta
from itertools import islice
from pathlib import Path
from random import Random

START = datetime(2026, 1, 1)
DEFAULT_COUNT = 1_000_000
MAX_COUNT = 5 * ((datetime.max - START) // timedelta(minutes=1))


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
    if not 0 <= count <= MAX_COUNT:
        raise ValueError(f"count must be between 0 and {MAX_COUNT}")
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
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--count",
        type=int,
        default=DEFAULT_COUNT,
        help="changes after eight snapshots (default: %(default)s)",
    )
    args = parser.parse_args(argv)
    if not 0 <= args.count <= MAX_COUNT:
        parser.error(f"--count must be between 0 and {MAX_COUNT}")
    try:
        with args.output.open("xb") as output:
            output.writelines(generate(args.seed, args.count))
    except OSError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
