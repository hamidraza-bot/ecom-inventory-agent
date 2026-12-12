"""Tests for the enhanced surface: enriched status, PO drafts, persistence,
CLI, bootstrap, notifiers, LLM providers, config and the n8n workflow."""
import json
from pathlib import Path

import pytest

from inventory_agent import metrics as m
from inventory_agent.alerts import FileNotifier, TelegramNotifier, make_notifier
from inventory_agent.approval import POStore
from inventory_agent.bootstrap import build_warehouse_sql, ensure_synthetic_data, warehouse_ready
from inventory_agent.cli import main as cli_main
from inventory_agent.config import Config
from inventory_agent.llm_client import AnthropicLLM, Explainer, MockLLM, OpenAILLM, make_llm
from inventory_agent.pipeline import compute_status, load_mart, run, write_reports
from inventory_agent.purchase_orders import build_po_drafts

ROOT = Path(__file__).resolve().parents[1]


def _row(**kw):
    base = dict(asin="B00001XYZ", sku="SKU-001", title="Wireless Earbuds",
                supplier="Shenzhen Goods Co", price=40.0, cogs=12.0,
                lead_time_days=14, as_of="2026-11-29", units_on_hand=50,
                units_inbound=0, velocity_7d=12.0, velocity_30d=10.0,
                revenue_30d=12000.0, units_sold_30d=300, ad_spend_30d=600.0,
                contribution_margin_30d=5000.0, acos_30d=20.0, tacos_30d=5.0)
    return {**base, **kw}


def test_enriched_status_fields():
    s = compute_status([_row()])[0]
    assert s["risk"] == "CRITICAL" and s["flagged"]
    assert s["velocity"] == 12.0 and s["velocity_trend_pct"] == 20.0
    assert s["stockout_date"] == "2026-12-04"  # 50/12 = 4.2 days -> ceil 5
    assert s["suggested_qty"] == 478           # 12*(14+30) - 50
    assert s["estimated_po_cost"] == 478 * 12.0
    assert s["margin_per_unit"] == 40 * 0.85 - 12
    assert s["gap_revenue_at_risk"] > 0
    assert s["urgency_score"] >= 90 and s["priority_rank"] == 1
    assert s["acos_30d"] == 20.0


def test_urgency_and_trend_metrics():
    assert m.urgency_score(0, 14, "CRITICAL") == 100
    assert m.urgency_score(None, 14, "MEDIUM") == 50
    assert m.urgency_score(200, 14, "OVERSTOCK") == 5
    assert m.velocity_trend_pct(12, 10) == 20.0
    assert m.velocity_trend_pct(12, 0) is None
    assert m.gap_revenue_at_risk(20, 14, 10, 40) == 0  # cover exceeds lead time


def test_po_drafts_grouped_by_supplier():
    status = compute_status([_row(), _row(asin="B00002XYZ", supplier="Yiwu Trading"),
                             _row(asin="B00003XYZ", units_on_hand=100_000)])
    drafts = build_po_drafts(status)
    assert [d["supplier"] for d in drafts] == ["Shenzhen Goods Co", "Yiwu Trading"]
    assert drafts[0]["total_units"] == 478
    assert drafts[0]["estimated_cost"] == 478 * 12.0


def test_persistent_store_dedupes_and_audits(tmp_path):
    store = POStore(str(tmp_path / "po.db"))
    status = compute_status([_row()])
    first = run(store=store, notifier=FileNotifier(tmp_path / "a.txt"), status=status)
    second = run(store=store, notifier=FileNotifier(tmp_path / "a.txt"), status=status)
    assert first["report"]["proposals_created"] == 1
    assert second["report"]["proposals_created"] == 0
    assert second["report"]["proposals_reused"] == 1
    assert second["report"]["alerts_sent"] == 0  # 24h idempotency across runs
    po = store.list_pos()[0]
    store.approve(po["id"], "Hamid Raza", "checked supplier")
    decided = store.get(po["id"])
    assert decided["status"] == "approved"
    assert decided["decided_by"] == "Hamid Raza" and decided["note"] == "checked supplier"
    assert decided["decided_at_iso"] is not None
    with pytest.raises(KeyError):
        store.get(9999)


def test_write_reports(tmp_path):
    store = POStore()
    result = run(store=store, notifier=FileNotifier(tmp_path / "a.txt"),
                 status=compute_status([_row()]))
    paths = write_reports(result, tmp_path / "reports")
    report = json.loads(Path(paths["report"]).read_text())
    assert report["flagged"] == 1 and report["supplier_po_drafts"]
    assert "B00001XYZ" in Path(paths["status_csv"]).read_text()
    assert "Shenzhen Goods Co" in Path(paths["po_drafts_csv"]).read_text()


def test_config_from_env_and_validation():
    cfg = Config.from_env({"INVENTORY_SAFETY_DAYS": "10", "INVENTORY_FEE_RATE": "0.2"})
    assert cfg.safety_days == 10 and cfg.fee_rate == 0.2
    with pytest.raises(ValueError):
        Config(fee_rate=1.5)


def test_file_and_telegram_notifiers(tmp_path):
    file_notifier = FileNotifier(tmp_path / "alerts.txt")
    file_notifier.send("hello")
    assert "hello" in (tmp_path / "alerts.txt").read_text()

    calls = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"ok": True}).encode()

    def fake_opener(request, timeout):
        calls["url"] = request.full_url
        calls["body"] = json.loads(request.data)
        return FakeResponse()

    tg = TelegramNotifier(token="TESTTOKEN", chat_id="123", opener=fake_opener)
    tg.send("stockout risk")
    assert calls["body"] == {"chat_id": "123", "text": "stockout risk"}
    assert "TESTTOKEN" in calls["url"]
    with pytest.raises(ValueError):
        make_notifier("carrier-pigeon")


def test_llm_providers_with_fake_clients():
    class FakeAnthropic:
        class messages:
            @staticmethod
            def create(**kwargs):
                assert kwargs["system"]
                block = type("B", (), {"text": "[]"})()
                return type("R", (), {"content": [block]})()

    assert AnthropicLLM(client=FakeAnthropic()).complete("hi") == "[]"

    class FakeOpenAI:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    msg = type("M", (), {"content": "[]"})()
                    return type("R", (), {"choices": [type("C", (), {"message": msg})()]})()

    assert OpenAILLM(client=FakeOpenAI()).complete("hi") == "[]"
    assert isinstance(make_llm("mock"), MockLLM)
    with pytest.raises(ValueError):
        make_llm("skynet")


def test_provider_failure_falls_back_to_template():
    class BrokenLLM:
        def complete(self, prompt, max_tokens=800):
            raise RuntimeError("provider down")

    fact = dict(asin="B00001XYZ", title_untrusted="Mug", days_of_cover=5.2,
                reorder_point=210, risk="CRITICAL", lead_time_days=14, suggested_qty=390)
    explainer = Explainer(BrokenLLM())
    result = explainer.explain([fact])
    assert result["B00001XYZ"].suggested_action == "REVIEW_PO"
    assert explainer.stats["fallbacks"] == 1 and explainer.failures


def test_bootstrap_builds_warehouse_from_scratch(tmp_path):
    raw = ensure_synthetic_data(out_dir=tmp_path / "raw")
    db = build_warehouse_sql(db_path=tmp_path / "warehouse.duckdb", data_dir=raw)
    assert warehouse_ready(db)
    rows = load_mart(db)
    assert len(rows) == 30
    assert rows[0]["price"] is not None and rows[0]["revenue_30d"] is not None


def test_cli_status_and_decisions(tmp_path, capsys):
    store_path = str(tmp_path / "po.db")
    store = POStore(store_path)
    po_id = store.propose("B00001XYZ", 100, "HIGH", supplier="Shenzhen Goods Co")
    store.close()
    assert cli_main(["--store", store_path, "list-pos"]) == 0
    assert "B00001XYZ" in capsys.readouterr().out
    assert cli_main(["--store", store_path, "approve", str(po_id), "--by", "Hamid"]) == 0
    assert "approved" in capsys.readouterr().out
    # Illegal repeat decision is a clean CLI error, not a traceback.
    assert cli_main(["--store", store_path, "approve", str(po_id), "--by", "Hamid"]) == 1


def test_n8n_workflow_is_complete_and_connected():
    wf = json.loads((ROOT / "n8n_workflows/inventory_alert_workflow.json").read_text())
    names = {n["name"] for n in wf["nodes"]}
    assert {"Daily 08:00", "Run pipeline", "Parse report", "Any flagged?",
            "Send Telegram summary", "Log no-op"} <= names
    for source, conn in wf["connections"].items():
        assert source in names
        for branch in conn["main"]:
            for target in branch:
                assert target["node"] in names
    branches = wf["connections"]["Any flagged?"]["main"]
    assert branches[0][0]["node"] == "Send Telegram summary"  # flagged > 0 alerts
    assert branches[1][0]["node"] == "Log no-op"
