import json
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

HERON = 707611
IRELIA = 664885


@pytest.fixture
def rift(tool: Callable[[str], ModuleType], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    monkeypatch.setenv("RIFT_PRICES_DB", str(tmp_path / "prices.db"))
    return tool("rift-prices")


def ok(results: list[dict[str, Any]]) -> bytes:
    return json.dumps({"success": True, "errors": [], "results": results}).encode()


def price(product_id: int, market: float, sub_type: str = "Foil") -> dict[str, Any]:
    return {"productId": product_id, "lowPrice": market - 1, "midPrice": market + 1, "highPrice": market * 3,
            "marketPrice": market, "directLowPrice": None, "subTypeName": sub_type}


def product(product_id: int, name: str, number: str, group_id: int) -> dict[str, Any]:
    return {"productId": product_id, "name": name, "groupId": group_id, "url": f"https://example.com/{product_id}",
            "extendedData": [{"name": "Number", "value": number}, {"name": "Rarity", "value": "Epic"}]}


def feed(updated: str, heron: float, irelia: float) -> dict[str, bytes]:
    """TCGCSV answers for one day: two sets with one card each."""
    return {
        "/last-updated.txt": updated.encode(),
        "/tcgplayer/89/groups": ok([{"groupId": 1, "name": "Vendetta", "abbreviation": "VEN"},
                                     {"groupId": 2, "name": "Spiritforged", "abbreviation": "SFD"}]),
        "/tcgplayer/89/1/products": ok([product(HERON, "Astral Heron", "044/166", 1)]),
        "/tcgplayer/89/2/products": ok([product(IRELIA, "Irelia, Fervent", "057/221", 2)]),
        "/tcgplayer/89/1/prices": ok([price(HERON, heron)]),
        "/tcgplayer/89/2/prices": ok([price(IRELIA, irelia)]),
    }


def serve(module: ModuleType, monkeypatch: pytest.MonkeyPatch, answers: dict[str, bytes]) -> list[str]:
    asked: list[str] = []

    def fake(path: str) -> bytes:
        asked.append(path)
        if path not in answers:
            raise module.SourceError(f"404 {path}")
        return answers[path]

    monkeypatch.setattr(module, "fetch", fake)
    return asked


def run(module: ModuleType, monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["rift-prices", *args])
    try:
        module.main()
    except SystemExit as exit_info:
        return int(exit_info.code or 0)
    return 0


def two_snapshots(rift: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    serve(rift, monkeypatch, feed("2026-12-05T20:06:23+0000", heron=32.43, irelia=23.11))
    assert run(rift, monkeypatch, "sync") == 0
    serve(rift, monkeypatch, feed("2026-12-12T20:06:23+0000", heron=28.75, irelia=33.20))
    assert run(rift, monkeypatch, "sync") == 0


def test_sync_stores_the_day_once(rift: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # Given
    asked = serve(rift, monkeypatch, feed("2026-12-12T20:06:23+0000", heron=28.75, irelia=33.20))
    # When
    first = run(rift, monkeypatch, "sync")
    second = run(rift, monkeypatch, "sync")
    # Then
    assert (first, second) == (0, 0)
    out = capsys.readouterr().out
    assert "Stored 2 prices for 2026-12-12 across 2 sets." in out
    assert "2026-12-12 is already stored." in out
    assert asked.count("/tcgplayer/89/groups") == 1
    assert asked.count("/last-updated.txt") == 2


def test_movers_ranks_rises_and_drops(rift: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # Given
    two_snapshots(rift, monkeypatch)
    capsys.readouterr()
    # When
    code = run(rift, monkeypatch, "movers", "--days", "7", "--json")
    # Then
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert (result["latest"], result["then"]) == ("2026-12-12", "2026-12-05")
    assert [(c["name"], c["percent"]) for c in result["cards"]] == [("Irelia, Fervent", 43.7), ("Astral Heron", -11.3)]
    # When
    run(rift, monkeypatch, "movers", "--down")
    # Then
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("Drops in market price, 2026-12-05 → 2026-12-12")
    assert "Astral Heron [Foil] (VEN 044/166)" in lines[1]


def test_movers_without_history_names_backfill(rift: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # Given
    serve(rift, monkeypatch, feed("2026-12-12T20:06:23+0000", heron=28.75, irelia=33.20))
    run(rift, monkeypatch, "sync")
    # When
    code = run(rift, monkeypatch, "movers", "--days", "30")
    # Then
    assert code == 1
    assert "rift-prices backfill --days 30" in capsys.readouterr().err


def test_movers_on_an_empty_database(rift: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # When
    code = run(rift, monkeypatch, "movers")
    # Then
    assert code == 1
    assert "Run rift-prices sync first." in capsys.readouterr().err


def test_price_matches_every_word_or_a_product_id(rift: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # Given
    two_snapshots(rift, monkeypatch)
    capsys.readouterr()
    # When
    by_words = run(rift, monkeypatch, "price", "fervent", "IRELIA")
    # Then
    out = capsys.readouterr().out
    assert by_words == 0
    assert "Irelia, Fervent [Foil] (SFD 057/221)" in out and "$33.20" in out and "+43.7%" in out
    assert f"https://example.com/{IRELIA}" in out
    # When
    by_id = run(rift, monkeypatch, "price", str(HERON), "--json")
    # Then
    assert by_id == 0
    assert [c["name"] for c in json.loads(capsys.readouterr().out)["cards"]] == ["Astral Heron"]
    # When
    missing = run(rift, monkeypatch, "price", "graves")
    # Then
    assert missing == 1
    assert "No card matches 'graves'." in capsys.readouterr().err


def test_source_errors_exit_3(rift: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # Given
    serve(rift, monkeypatch, {"/last-updated.txt": b"2026-12-12T20:06:23+0000",
                              "/tcgplayer/89/groups": b'{"success": false, "errors": ["down"], "results": []}'})
    # When
    code = run(rift, monkeypatch, "sync")
    # Then
    assert code == 3
    assert capsys.readouterr().err.startswith("TCGCSV: ")


def test_import_collectr_and_portfolio(rift: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    # Given a Collectr export: one row by product ID, one by name and number, one other game, one unknown card
    two_snapshots(rift, monkeypatch)
    export = tmp_path / "collectr.csv"
    export.write_text(
        "﻿Portfolio Name,Category,Set,Product Name,Card Number,Variance,Average Cost Paid,Quantity,Product ID\n"
        f"Main,Riftbound League of Legends Trading Card Game,Vendetta,Astral Heron,044/166,Foil,$20.00,1,{HERON}\n"
        "Main,Riftbound League of Legends Trading Card Game,Spiritforged,\"Irelia, Fervent\",057/221,Foil,,2,\n"
        "Main,Pokemon,Base Set,Charizard,4/102,Holofoil,$300,1,42382\n"
        "Main,Riftbound League of Legends Trading Card Game,Unleashed,Made Up,999/219,Foil,,1,\n",
        encoding="utf-8")
    capsys.readouterr()
    # When
    code = run(rift, monkeypatch, "import-collectr", str(export))
    # Then
    out = capsys.readouterr().out
    assert code == 1
    assert "Stored 2 Riftbound holdings." in out
    assert "line 5: Made Up" in out and "Charizard" not in out
    # When
    code = run(rift, monkeypatch, "portfolio", "--json")
    # Then
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["total"] == 95.15  # 2 × 33.20 + 28.75
    assert result["change"] == 16.5  # 2 × 10.09 − 3.68
    assert [(h["name"], h["quantity"], h["cost"]) for h in result["holdings"]] == [
        ("Irelia, Fervent", 2, None), ("Astral Heron", 1, 20.0)]
    # When
    run(rift, monkeypatch, "movers", "--held", "--down", "--json")
    # Then
    assert [c["name"] for c in json.loads(capsys.readouterr().out)["cards"]] == ["Astral Heron", "Irelia, Fervent"]


def test_backfill_loads_missing_days_before_the_newest(rift: ModuleType, monkeypatch: pytest.MonkeyPatch,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    # Given 12-12 stored, an archive for 12-11, and none for 12-10
    serve(rift, monkeypatch, feed("2026-12-12T20:06:23+0000", heron=28.75, irelia=33.20))
    run(rift, monkeypatch, "sync")
    answers = {"/archive/tcgplayer/prices-2026-12-11.ppmd.7z": b"7z bytes"}
    asked = serve(rift, monkeypatch, answers)

    def fake_extract(archive: bytes, day: str, workdir: Path) -> Path:
        assert archive == b"7z bytes"
        folder = workdir / day / "89"
        (folder / "1").mkdir(parents=True)
        (folder / "1/prices").write_bytes(ok([price(HERON, 30.00)]))
        return folder

    monkeypatch.setattr(rift, "extract_category", fake_extract)
    capsys.readouterr()
    # When
    code = run(rift, monkeypatch, "backfill", "--days", "2")
    # Then
    assert code == 0
    out = capsys.readouterr().out
    assert "Loaded 1 days." in out and "No archive for 1 days: 2026-12-10" in out
    assert asked == ["/archive/tcgplayer/prices-2026-12-11.ppmd.7z", "/archive/tcgplayer/prices-2026-12-10.ppmd.7z"]
    with rift.connect() as db:
        assert rift.days_stored(db) == ["2026-12-11", "2026-12-12"]
        # When run again, stored days aren't fetched
        asked.clear()
        assert "already stored" in rift.backfill(db, 1, today=date(2026, 12, 13))
        assert asked == []
