"""
The categorize() decision tree is deterministic Python — exactly the
"calculation node code" the master spec says must never be an LLM call
(section 4.2: "this ties directly to the workshop's explicit rule against
LLM arithmetic"). These tests exercise every branch directly, no DB needed.
"""
from apps.rules_engine.golden.categorize import categorize


def _rfm(m_score=3):
    return {"m_score": m_score, "r_score": 3, "f_score": 3, "rfm_score": 9}


def _margin(pct, coverage=1.0):
    return {"real_margin_pct": pct, "cost_coverage_pct": coverage}


def _wallet(headroom=0):
    return {"headroom_amount": headroom}


def _complaints(severity=0):
    return {"weighted_severity_score": severity}


def test_negative_margin_high_monetary_routes_to_fix():
    result = categorize(_rfm(m_score=4), _margin(-0.1), _wallet(), _complaints(0))
    assert result["category"] == "FIX"


def test_negative_margin_low_monetary_routes_to_reduce():
    result = categorize(_rfm(m_score=1), _margin(-0.1), _wallet(), _complaints(0))
    assert result["category"] == "REDUCE"


def test_high_complaints_low_monetary_routes_to_reduce_even_with_good_margin():
    result = categorize(_rfm(m_score=1), _margin(0.3), _wallet(), _complaints(severity=10))
    assert result["category"] == "REDUCE"


def test_good_margin_low_complaints_with_headroom_routes_to_grow():
    result = categorize(_rfm(), _margin(0.25), _wallet(headroom=5000), _complaints(0))
    assert result["category"] == "GROW"


def test_good_margin_low_complaints_no_headroom_routes_to_protect():
    result = categorize(_rfm(), _margin(0.25), _wallet(headroom=0), _complaints(0))
    assert result["category"] == "PROTECT"


def test_mid_range_margin_routes_to_protect():
    result = categorize(_rfm(), _margin(0.05), _wallet(), _complaints(3))
    assert result["category"] == "PROTECT"


def test_unresolved_margin_routes_to_fix_not_a_guess():
    """Section 3.5 / calc_real_margin: insufficient cost data must never be
    silently treated as a real number — it routes to FIX for human review."""
    result = categorize(_rfm(), _margin(None, coverage=0.1), _wallet(), _complaints(0))
    assert result["category"] == "FIX"
    assert "پوشش هزینه" in result["reasons"][0]


def test_every_result_carries_at_least_one_reason():
    for margin_pct in (-0.2, 0.05, 0.3, None):
        result = categorize(_rfm(), _margin(margin_pct, coverage=1.0 if margin_pct is not None else 0.1), _wallet(), _complaints(0))
        assert result["reasons"]
