import pytest
from inventory_agent.alerts import AlertManager, ConsoleNotifier
from inventory_agent.approval import POStore
from inventory_agent.pipeline import compute_status


def test_status_flow_and_illegal_transitions():
    s = POStore(); po = s.propose("A", 10, "HIGH")
    with pytest.raises(ValueError): s.log(po)               # can't skip approval
    with pytest.raises(ValueError): s.approve(po, "")       # needs a named human
    s.approve(po, "hamid"); s.log(po)
    assert s.status(po) == "logged"
    with pytest.raises(ValueError): s.reject(po, "hamid")   # already final

def test_alert_idempotency_window():
    s, n = POStore(), ConsoleNotifier(); am = AlertManager(s, n, window_hours=24)
    assert am.maybe_send("A", "x", now=0)
    assert not am.maybe_send("A", "x", now=3600)            # inside window -> suppressed
    assert am.maybe_send("B", "x", now=3600)                # other product ok
    assert am.maybe_send("A", "x", now=90000)               # after window -> sends again
    assert len(n.sent) == 3

def _row(**kw):
    base = dict(asin="A", title="t", lead_time_days=10, units_on_hand=100, units_inbound=0,
                velocity_7d=10.0, velocity_30d=10.0)
    return {**base, **kw}

def test_zero_velocity_does_not_crash():
    r = compute_status([_row(velocity_7d=0.0, velocity_30d=0.0)])[0]
    assert r["risk"] == "OVERSTOCK" and r["suggested_qty"] == 0

def test_missing_velocity_is_unknown_not_crash():
    r = compute_status([_row(velocity_7d=float("nan"), velocity_30d=float("nan"))])[0]
    assert r["risk"] == "MEDIUM" and not r["flagged"]

def test_conservative_velocity_used():
    r = compute_status([_row(velocity_7d=20.0, velocity_30d=10.0)])[0]
    assert r["velocity"] == 20.0 and r["days_of_cover"] == 5.0

def test_out_of_stock_is_critical():
    assert compute_status([_row(units_on_hand=0)])[0]["risk"] == "CRITICAL"

WAREHOUSE = __import__("pathlib").Path(__file__).resolve().parents[1] / "warehouse.duckdb"

@pytest.mark.skipif(not WAREHOUSE.exists(), reason="run `make data && make dbt` first")
def test_eval_on_ground_truth_labels():
    import json
    from inventory_agent.pipeline import ROOT, load_mart
    labels = {x["asin"]: x for x in json.loads((ROOT / "data/raw/labels.json").read_text())}
    st = compute_status(load_mart())
    assert len(st) == 30
    assert all(s["flagged"] == labels[s["asin"]]["should_flag"] for s in st)
