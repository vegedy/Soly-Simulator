import json
from pathlib import Path

import pytest

from soly_simulator.__main__ import generate, main

PROFILE = Path(__file__).parents[1] / "contracts/v1/examples/sensor-profile.json"


@pytest.mark.parametrize("count", [0, 1, 5, 17, 7201])
def test_raw_profile_and_order(count: int) -> None:
    entities = json.loads(PROFILE.read_bytes())["entities"]
    rows = [json.loads(line) for line in generate(42, count)]
    assert len(rows) == count + len(entities)
    assert {row["entity_id"] for row in rows[:8]} == set(entities)
    times = [row["ts"] for row in rows]
    assert times == sorted(times)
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


def test_cli_rejects_invalid_count_and_existing_output(tmp_path: Path) -> None:
    path = tmp_path / "demo.jsonl"
    with pytest.raises(SystemExit, match="2"):
        main(["--output", str(path), "--count", "-1"])
    assert not path.exists()
    path.write_bytes(b"keep")
    with pytest.raises(SystemExit, match="2"):
        main(["--output", str(path)])
    assert path.read_bytes() == b"keep"


def test_default_dataset(tmp_path: Path) -> None:
    path = tmp_path / "default.jsonl"
    main(["--output", str(path)])
    with path.open("rb") as stream:
        assert sum(1 for _ in stream) == 1_000_008
