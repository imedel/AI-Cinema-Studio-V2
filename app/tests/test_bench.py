import pytest

from ascv2.bench import blind, decide
from ascv2.config import write_json_atomic


def _row(engine, q, t, red=False, swap=0, preset="final"):
    return {"preset": preset, "engine": engine, "blind_quality": q, "time_mean_s": t,
            "excluded": (["rojo"] if red else []) + (["swap"] if swap > 5 else [])}


def test_decision_rule_quality_then_time():
    rows = [_row("wan5b", 4.2, 600), _row("ltx", 4.15, 300), _row("wan14b", 4.8, 900, red=True)]
    d = decide.decide(rows)["final"]
    assert d["engine"] == "ltx"  # empate (<0,1) con wan5b → gana el más rápido; wan14b excluido
    assert not d["provisional"]


def test_decision_provisional_without_blind():
    rows = [_row("wan5b", None, 600), _row("fastwan", None, 90)]
    assert decide.decide(rows)["final"]["engine"] == "fastwan"


def test_blind_flow(tmp_path):
    run = tmp_path / "eval1"
    run.mkdir()
    write_json_atomic(run / "run.json", {"id": "eval1", "runs": [
        {"status": "ok", "prompt": "a", "job": "videos/001"},
        {"status": "error", "prompt": "b"},
        {"status": "ok", "prompt": "c", "job": "videos/003"},
    ]})
    q1 = blind.queue_for(run, "Ana")
    assert len(q1) == 2 and all("engine" not in x for x in q1)  # sin pistas del motor
    with pytest.raises(ValueError):
        blind.rate(run, "Ana", q1[0]["anon"], 6, 3)
    blind.rate(run, "Ana", q1[0]["anon"], 5, 4)
    blind.rate(run, "Luis", q1[0]["anon"], 3, 2)
    s = blind.scores_by_index(run)
    (idx, v), = s.items()
    assert sorted(v["quality"]) == [2, 4] and sorted(v["raters"]) == ["Ana", "Luis"]
