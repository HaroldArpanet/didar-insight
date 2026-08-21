from apps.datapipeline.validation import validate_contract


def test_empty_output_fails():
    report = validate_contract([], expected_columns=["source_id"], input_row_count=10)
    assert not report.passed
    assert report.errors


def test_missing_expected_column_fails():
    records = [{"source_id": "C1"}]
    report = validate_contract(records, expected_columns=["source_id", "credit_limit"], input_row_count=1)
    assert not report.passed
    assert any("credit_limit" in e for e in report.errors)


def test_high_null_rate_warns_but_does_not_fail():
    records = [{"source_id": "C1", "credit_limit": None}] * 20 + [{"source_id": "C2", "credit_limit": 100}]
    report = validate_contract(records, expected_columns=["source_id", "credit_limit"], input_row_count=21, max_null_rate=0.05)
    assert report.passed
    assert report.warnings


def test_implausible_row_ratio_fails():
    records = [{"source_id": f"C{i}"} for i in range(3)]
    report = validate_contract(records, expected_columns=["source_id"], input_row_count=100)
    assert not report.passed
    assert any("نسبت" in e for e in report.errors)


def test_healthy_output_passes():
    records = [{"source_id": f"C{i}", "credit_limit": 1000} for i in range(10)]
    report = validate_contract(records, expected_columns=["source_id", "credit_limit"], input_row_count=10)
    assert report.passed
    assert not report.errors
