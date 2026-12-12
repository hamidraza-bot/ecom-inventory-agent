from inventory_agent.llm_client import Explainer, MockLLM, has_foreign_numbers

FACT = dict(asin="B00001XYZ", title_untrusted="Mug", days_of_cover=5.2, reorder_point=210,
            risk="CRITICAL", lead_time_days=14, suggested_qty=390)


def test_valid_output_passes():
    ex = Explainer(MockLLM("valid")); r = ex.explain([FACT])
    assert r[FACT["asin"]].suggested_action == "REVIEW_PO" and ex.stats["fallbacks"] == 0

def test_invalid_json_retries_once_then_succeeds():
    llm = MockLLM("invalid_once"); ex = Explainer(llm); r = ex.explain([FACT])
    assert llm.calls == 2 and ex.stats["fallbacks"] == 0 and FACT["asin"] in r

def test_invalid_json_twice_falls_back_and_logs():
    llm = MockLLM("invalid_always"); ex = Explainer(llm); r = ex.explain([FACT])
    assert llm.calls == 2 and ex.stats["fallbacks"] == 1 and ex.failures
    assert r[FACT["asin"]].confidence == 1.0   # deterministic template

def test_hallucinated_number_rejected():
    ex = Explainer(MockLLM("hallucinated")); r = ex.explain([FACT])
    assert ex.stats["fallbacks"] == 1 and "37" not in r[FACT["asin"]].explanation

def test_number_guard_unit():
    assert not has_foreign_numbers("5.2 days vs 14 day lead", FACT)
    assert has_foreign_numbers("will sell 99 units", FACT)

def test_cache_avoids_second_call():
    llm = MockLLM("valid"); ex = Explainer(llm); ex.explain([FACT]); ex.explain([FACT])
    assert llm.calls == 1 and ex.stats["cache_hits"] == 1
