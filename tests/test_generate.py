import gzip
import json
from datetime import datetime, timedelta
from hashlib import file_digest
from itertools import groupby
from pathlib import Path

import pytest

from soly_simulator.__main__ import MAX_COUNT, START, generate, main

PROFILE = Path(__file__).parents[1] / "contracts/v1/examples/sensor-profile.json"


@pytest.mark.parametrize("count", [0, 5, 15, 7200])
def test_raw_profile_and_order(count: int) -> None:
    entities = json.loads(PROFILE.read_bytes())["entities"]
    rows = [json.loads(line) for line in generate(42, count)]
    assert len(rows) == count + len(entities)
    assert {row["entity_id"] for row in rows[:8]} == set(entities)
    times = [row["ts"] for row in rows]
    assert times == sorted(times)
    changes = {
        f"sensor.demo_{role}"
        for role in ("pv", "grid", "battery_net", "shelly_1", "shelly_2")
    }
    for minute, (ts, group) in enumerate(
        groupby(rows[8:], key=lambda row: row["ts"]), 1
    ):
        assert ts == (START + timedelta(minutes=minute)).isoformat() + "Z"
        ids = [row["entity_id"] for row in group]
        assert len(ids) == 5
        assert set(ids) == changes
    for index, row in enumerate(rows):
        assert row["entity_id"] in entities
        assert isinstance(row["state"], str)
        fields = {"ts", "entity_id", "state", "measurement_kind"}
        if index < 8:
            assert row["measurement_kind"] == "snapshot"
            assert row["valid_from"] == row["ts"] == "2026-01-01T00:00:00Z"
            fields.add("valid_from")
        else:
            assert row["measurement_kind"] == "change"
            assert row["ts"] > times[0]
        assert set(row) == fields


def test_documented_minutes() -> None:
    rows = [json.loads(line) for line in generate(42, 5)]
    for minute, group, expected in [
        (0, rows[:8], ("0", "1.8", "1200", "600", "600")),
        (1, rows[8:], ("1.2", "-1.8", "-1200", "-600", "-600")),
    ]:
        assert {row["ts"] for row in group} == {f"2026-01-01T00:0{minute}:00Z"}
        states = {row["entity_id"]: row["state"] for row in group}
        roles = ("pv", "grid", "battery_net", "shelly_1", "shelly_2")
        assert tuple(states[f"sensor.demo_{role}"] for role in roles) == expected


def test_cli_reproducibility(tmp_path: Path) -> None:
    def run(name: str, seed: int) -> bytes:
        path = tmp_path / name
        main(["--output", str(path), "--count", "30", "--seed", str(seed)])
        return path.read_bytes()

    data = run("a", 19)
    assert data.count(b"\n") == 38
    assert b"\r" not in data
    assert data == run("b", 19)
    assert data != run("c", 20)


@pytest.mark.parametrize("count", [-5, -1, 1, 2, 3, 4, 17, MAX_COUNT + 5])
def test_invalid_count_creates_no_file(tmp_path: Path, count: int) -> None:
    with pytest.raises(ValueError, match="--count"):
        next(generate(42, count))
    path = tmp_path / "demo.jsonl"
    with pytest.raises(SystemExit, match="2"):
        main(["--output", str(path), "--count", str(count)])
    assert not path.exists()


def test_max_count_leaves_room_for_last_minute_and_drain() -> None:
    assert MAX_COUNT % 5 == 0
    assert next(generate(42, MAX_COUNT))
    last = START + timedelta(minutes=MAX_COUNT // 5)
    end = last + timedelta(minutes=1)
    ticks = [end + timedelta(seconds=10 * i) for i in range(5)]
    assert ticks[-1] == datetime(9999, 12, 31, 23, 59, 40)


def test_gzip_is_reproducible_and_matches_jsonl(tmp_path: Path) -> None:
    first = tmp_path / "a.jsonl.gz"
    second = tmp_path / "b.jsonl.gz"
    for path in (first, second):
        main(["--output", str(path), "--count", "5"])
    data = first.read_bytes()
    assert data == second.read_bytes()
    assert data[4:8] == bytes(4)  # gzip MTIME
    assert gzip.decompress(data) == b"".join(generate(42, 5))


@pytest.mark.parametrize("name", ["demo.jsonl", "demo.jsonl.gz"])
def test_cli_preserves_existing_output(tmp_path: Path, name: str) -> None:
    path = tmp_path / name
    path.write_bytes(b"keep")
    with pytest.raises(SystemExit, match="2"):
        main(["--output", str(path)])
    assert path.read_bytes() == b"keep"


def test_default_dataset(tmp_path: Path) -> None:
    path = tmp_path / "default.jsonl"
    main(["--output", str(path)])
    with path.open("rb") as stream:
        assert sum(1 for _ in stream) == 1_000_008
    with path.open("rb") as stream:
        # Captured from the SOLY-33 generator before adding --scenario.
        assert file_digest(stream, "sha256").hexdigest() == (
            "b69a0e9105176f2ad3f754887d49a1cd8361d3dc08a3643286f5dabcb230c816"
        )


def test_day_night_scenario(tmp_path: Path) -> None:
    first = tmp_path / "day-night.jsonl"
    second = tmp_path / "repeat.jsonl"
    compressed = tmp_path / "day-night.jsonl.gz"
    for path in (first, second, compressed):
        main(["--scenario", "day-night", "--output", str(path)])
    data = first.read_bytes()
    assert data == second.read_bytes() == gzip.decompress(compressed.read_bytes())
    rows = [json.loads(line) for line in data.splitlines()]
    entities = json.loads(PROFILE.read_bytes())["entities"]
    noon, gap, evening = (
        "2026-08-21T10:00:00Z",
        "2026-08-21T10:01:00Z",
        "2026-08-21T20:00:00Z",
    )
    assert [row["ts"] for row in rows] == [noon] * 8 + [gap] * 5 + [evening] * 3

    expected = [
        {
            "pv": "3.6",
            "grid": "-0.6",
            "battery_net": "2400",
            "shelly_1": "1200",
            "shelly_2": "1200",
            "soc_1": "50",
            "soc_2": "50",
            "wallbox": "0",
        },
        dict.fromkeys(("pv", "grid", "battery_net", "shelly_1", "shelly_2"), "0"),
        {"battery_net": "-600", "shelly_1": "-300", "shelly_2": "-300"},
    ]
    for (ts, group), states in zip(
        groupby(rows, key=lambda row: row["ts"]), expected, strict=True
    ):
        batch = list(group)
        assert len(batch) == len(states)
        assert {entities[row["entity_id"]]: row["state"] for row in batch} == states
        for row in batch:
            fields = {"ts", "entity_id", "state", "measurement_kind"}
            if ts == noon:
                assert row["measurement_kind"] == "snapshot"
                assert row["valid_from"] == noon
                fields.add("valid_from")
            else:
                assert row["measurement_kind"] == "change"
            assert set(row) == fields


@pytest.mark.parametrize("option", ["--seed", "--count"])
def test_day_night_rejects_generator_options(tmp_path: Path, option: str) -> None:
    path = tmp_path / "demo.jsonl"
    with pytest.raises(SystemExit, match="2"):
        main(["--scenario", "day-night", "--output", str(path), option, "0"])
    assert not path.exists()
