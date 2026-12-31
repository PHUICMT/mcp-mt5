"""Requested vs effective date range, run provenance, and report comparability."""
from pathlib import Path

import pytest

from mcp_mt5 import server
from mcp_mt5.parsers import PARSER_VERSION, parse_period_field, parse_terminal_build, parse_tester_report
from mcp_mt5.paths import MT5Layout
from mcp_mt5.reports import comparability, compare_reports, regression_check


@pytest.fixture
def fake_layout(tmp_path: Path, monkeypatch):
    install = tmp_path / "MT5"
    install.mkdir()
    (install / "terminal64.exe").write_bytes(b"")
    data = tmp_path / "data"
    for sub in ("MQL5/Experts", "Tester/logs"):
        (data / sub).mkdir(parents=True)
    L = MT5Layout(install=install, data=data, terminal_hash="TESTHASH", edition="mt5")
    monkeypatch.setattr(server, "_layout_cache", L)
    return L


REPORT = """<html><body><table>
<tr><td>Expert:</td><td>{expert}</td></tr>
<tr><td>Symbol:</td><td>{symbol}</td></tr>
<tr><td>Period:</td><td>{period}</td></tr>
<tr><td>Initial Deposit:</td><td>10 000.00</td></tr>
<tr><td>Total Net Profit:</td><td>{profit}</td></tr>
</table></body></html>"""


def _report(tmp_path: Path, name: str, *, expert="EA", symbol="EURUSD",
            period="H1 (2020.01.02 - 2024.01.01)", profit="1000.00") -> Path:
    p = tmp_path / name
    p.write_text(REPORT.format(expert=expert, symbol=symbol, period=period, profit=profit), encoding="utf-8")
    return p


# -- period parsing ------------------------------------------------------------------

def test_parse_period_field_splits_timeframe_and_dates():
    out = parse_period_field("H1 (2020.01.02 - 2024.01.01)")
    assert out["timeframe"] == "H1"
    assert out["from"] == "2020.01.02"
    assert out["to"] == "2024.01.01"


def test_parse_period_field_keeps_raw_and_guesses_nothing():
    out = parse_period_field("H1")
    assert out["timeframe"] == "H1"
    assert "from" not in out and out["raw"] == "H1"
    assert parse_period_field(None) == {"raw": None}


def test_report_carries_period_and_parser_version(tmp_path: Path):
    parsed = parse_tester_report(_report(tmp_path, "r.htm").read_text(encoding="utf-8"))
    assert parsed["period"]["from"] == "2020.01.02"
    assert parsed["parser_version"] == PARSER_VERSION


def test_parse_terminal_build():
    assert parse_terminal_build("MetaTrader 5 x64 build 6162 started") == 6162
    assert parse_terminal_build("nothing here") is None


# -- comparability -------------------------------------------------------------------

def test_reports_over_different_periods_are_not_comparable(tmp_path: Path):
    base = _report(tmp_path, "base.htm")
    cand = _report(tmp_path, "cand.htm", period="H1 (2022.01.03 - 2024.01.01)")
    out = compare_reports(base, cand)
    assert out["comparability"]["comparable"] is False
    assert any(d["key"] == "period_from" for d in out["comparability"]["differences"])


def test_different_symbol_blocks_the_guard(tmp_path: Path):
    base = _report(tmp_path, "base.htm")
    cand = _report(tmp_path, "cand.htm", symbol="GBPUSD", profit="1200.00")
    out = regression_check(base, cand, guards={"net_profit": -10})
    assert out["ok"] is False
    assert out["violations"][0]["kind"] == "not_comparable"


def test_same_setup_stays_comparable_and_a_new_expert_is_only_a_note(tmp_path: Path):
    base = _report(tmp_path, "base.htm")
    cand = _report(tmp_path, "cand.htm", expert="EA_v2", profit="1100.00")
    out = compare_reports(base, cand)
    assert out["comparability"]["comparable"] is True
    assert any("different experts" in n for n in out["comparability"]["notes"])


def test_missing_identity_fields_are_unknown_not_equal():
    comp = comparability({"symbol": "EURUSD"}, {}, {}, {})
    assert comp["comparable"] is True
    assert "symbol" in comp["unknown"] and "period_from" in comp["unknown"]


# -- requested vs effective ------------------------------------------------------------

def _ini(tmp_path: Path, from_date="2020.01.01", to_date="2024.01.01") -> Path:
    p = tmp_path / "tester.ini"
    p.write_text(
        "[Tester]\nExpert=Advisors\\MyEA\nSymbol=EURUSD\nPeriod=H1\nModel=1\n"
        f"FromDate={from_date}\nToDate={to_date}\nReport=out\n[Common]\nServer=Broker-Demo\n",
        encoding="utf-8",
    )
    return p


@pytest.mark.parametrize("period", [None, "H1"])
def test_date_range_is_unknown_without_dates_from_a_report(tmp_path: Path, period):
    report = _report(tmp_path, "r.htm", period=period) if period else None
    out = server._date_range(_ini(tmp_path), {}, report)
    assert out["matched"] is None
    assert out["requested"] == {"from": "2020.01.01", "to": "2024.01.01"}
    assert out["effective"] == {"from": None, "to": None}
    assert out["source"] == "unknown"


def test_journal_start_time_change_marks_the_range_unmatched(tmp_path: Path):
    notes = {"start_time_changed": "2022.01.02 00:00"}
    out = server._date_range(_ini(tmp_path), notes, None)
    assert out["matched"] is False
    assert out["effective"]["from"] == "2022.01.02"
    assert out["source"] == "journal:start_time_changed"


def test_report_period_wins_over_the_ini(tmp_path: Path):
    report = _report(tmp_path, "r.htm", period="H1 (2022.01.03 - 2024.01.01)")
    out = server._date_range(_ini(tmp_path), {}, report)
    assert out["source"] == "report:period"
    assert out["matched"] is False
    assert out["effective"] == {"from": "2022.01.03", "to": "2024.01.01"}


def test_report_period_confirms_a_matching_run(tmp_path: Path):
    report = _report(tmp_path, "r.htm", period="H1 (2020.01.01 - 2024.01.01)")
    out = server._date_range(_ini(tmp_path, from_date="2020.01.01"), {}, report)
    assert out["matched"] is True


# -- provenance ------------------------------------------------------------------------

def test_provenance_records_config_binary_and_terminal(fake_layout, tmp_path: Path):
    L = server.layout()
    binary = L.experts_dir / "Advisors" / "MyEA.ex5"
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_bytes(b"MZ fake")
    cfg = _ini(tmp_path)

    prov = server._provenance(L, cfg, portable=False, journal_text="MetaTrader 5 x64 build 6162 started")

    assert prov["config"]["sha256"] and len(prov["config"]["sha256"]) == 64
    assert prov["tester"]["symbol"] == "EURUSD" and prov["tester"]["fromdate"] == "2020.01.01"
    assert prov["expert_binary"]["exists"] is True and prov["expert_binary"]["sha256"]
    assert prov["terminal"]["build"] == 6162
    assert prov["terminal"]["server"] == "Broker-Demo"
    assert prov["parser_version"] == PARSER_VERSION


def test_provenance_reports_a_missing_binary_instead_of_guessing(fake_layout, tmp_path: Path):
    prov = server._provenance(server.layout(), _ini(tmp_path), portable=False)
    assert prov["expert_binary"]["exists"] is False
    assert prov["expert_binary"]["sha256"] is None
    assert prov["terminal"]["build"] is None


def test_provenance_never_records_credentials(tmp_path: Path, fake_layout):
    cfg = tmp_path / "creds.ini"
    cfg.write_text("[Tester]\nExpert=EA\n[Common]\nLogin=12345\nPassword=hunter2\nServer=Broker-Demo\n",
                   encoding="utf-8")
    blob = repr(server._provenance(server.layout(), cfg, portable=False))
    assert "hunter2" not in blob and "12345" not in blob


# -- diff_runs -------------------------------------------------------------------------

def _run_json(tmp_path: Path, name: str, *, ea_hash="aaa", cfg_hash="ccc", build=6162,
              report="C:/moved/report.htm", effective=("2020.01.01", "2024.01.01"), matched=True,
              status="completed") -> str:
    import json
    rec = {
        "run_id": name,
        "status": status,
        "result": {
            "report_path": None if report is None else str(report),
            "date_range": {
                "requested": {"from": "2020.01.01", "to": "2024.01.01"},
                "effective": {"from": effective[0], "to": effective[1]},
                "matched": matched,
                "source": "report:period",
            },
            "provenance": {
                "config": {"path": "x.ini", "sha256": cfg_hash},
                "tester": {"expert": "Advisors/MyEA", "symbol": "EURUSD", "period": "H1",
                           "model": "1", "deposit": "10000", "fromdate": "2020.01.01", "todate": "2024.01.01"},
                "expert_binary": {"path": "MyEA.ex5", "exists": True, "sha256": ea_hash},
                "terminal": {"build": build, "server": "Broker-Demo", "data_dir": "D:/data"},
                "parser_version": PARSER_VERSION,
            },
        },
    }
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps(rec), encoding="utf-8")
    return str(p)


def test_diff_runs_attributes_a_single_code_change(tmp_path: Path):
    a = _run_json(tmp_path, "a", ea_hash="aaa")
    b = _run_json(tmp_path, "b", ea_hash="bbb")
    out = server.diff_runs(a, b)
    assert out["attributable"] is True
    assert out["changed_axes"] == ["code"]
    assert "expert_binary_sha256" in [d["field"] for d in out["differences"]]


def test_diff_runs_refuses_to_attribute_two_changed_axes(tmp_path: Path):
    a = _run_json(tmp_path, "a", ea_hash="aaa", build=6162)
    b = _run_json(tmp_path, "b", ea_hash="bbb", build=6200)
    out = server.diff_runs(a, b)
    assert out["attributable"] is False
    assert out["changed_axes"] == ["code", "environment"]
    assert "does not explain" in out["conclusion"]


def test_diff_runs_flags_a_run_that_missed_its_requested_period(tmp_path: Path):
    a = _run_json(tmp_path, "a", ea_hash="aaa")
    b = _run_json(tmp_path, "b", ea_hash="bbb", effective=("2022.01.03", "2024.01.01"), matched=False)
    out = server.diff_runs(a, b)
    assert out["attributable"] is False
    assert any("requested period" in x for x in out["blockers"])


def test_diff_runs_says_noise_when_nothing_differs(tmp_path: Path):
    a = _run_json(tmp_path, "a")
    b = _run_json(tmp_path, "b")
    out = server.diff_runs(a, b)
    assert out["differences"] == []
    assert out["attributable"] is False
    assert "noise" in out["conclusion"]


@pytest.mark.parametrize("cfg_hash", ["ccc", "changed"])
def test_diff_runs_draws_no_conclusion_from_runs_that_failed(tmp_path: Path, cfg_hash):
    failed = {"report": None, "effective": (None, None), "matched": None, "status": "timeout"}
    a = _run_json(tmp_path, "a", **failed)
    b = _run_json(tmp_path, "b", cfg_hash=cfg_hash, **failed)
    out = server.diff_runs(a, b)
    assert out["attributable"] is False
    assert any("did not finish" in blocker and "timeout" in blocker for blocker in out["blockers"])
    assert any("no report" in blocker for blocker in out["blockers"])
    assert "effective_range" in out["unknown_fields"]
    assert "does not explain" in out["conclusion"] and "noise" not in out["conclusion"]


def test_diff_runs_needs_a_report_from_both_runs(tmp_path: Path):
    a = _run_json(tmp_path, "a")
    b = _run_json(tmp_path, "b", ea_hash="bbb", report=None, effective=(None, None), matched=None)
    out = server.diff_runs(a, b)
    assert out["attributable"] is False
    assert [blocker for blocker in out["blockers"] if b in blocker and a not in blocker]


def test_diff_runs_rejects_an_unknown_reference():
    with pytest.raises(Exception, match="unknown run"):
        server.diff_runs("nope", "nope2")


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__])
