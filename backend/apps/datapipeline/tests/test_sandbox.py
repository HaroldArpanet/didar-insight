"""
Exercises the actual sandbox subprocess (apps.datapipeline.sandbox) against
a tiny real Excel file — not mocked — to prove the isolation contract holds:
allowed code runs and produces output, disallowed imports are rejected, and
a hard timeout is enforced.
"""
import openpyxl
import pytest
from django.test import override_settings

from apps.datapipeline.sandbox import run_transform_code


@pytest.fixture
def tiny_excel(tmp_path):
    path = tmp_path / "sample.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "مشتریان"
    ws.append(["Customer_ID", "Credit_Limit"])
    ws.append(["C1", 1000])
    ws.append(["C2", 2000])
    wb.save(path)
    return str(path)


def test_allowed_transform_code_runs_and_returns_records(tiny_excel):
    code = """
def transform(xl):
    import pandas as pd
    df = xl.parse("مشتریان")
    df = df.rename(columns={"Customer_ID": "source_id", "Credit_Limit": "credit_limit"})
    return df
"""
    result = run_transform_code(code, tiny_excel, {"target_domain": "customers"})
    assert result.success, result.stderr
    assert len(result.output_records) == 2
    assert result.output_records[0]["source_id"] == "C1"


def test_denied_network_import_is_rejected(tiny_excel):
    code = """
def transform(xl):
    import socket
    socket.socket().connect(("example.com", 80))
    return xl.parse("مشتریان")
"""
    result = run_transform_code(code, tiny_excel, {"target_domain": "customers"})
    assert not result.success
    assert "not allowed" in result.stderr


def test_missing_transform_function_fails_clearly(tiny_excel):
    code = "x = 1  # no transform() defined"
    result = run_transform_code(code, tiny_excel, {"target_domain": "customers"})
    assert not result.success
    assert "transform" in result.stderr


@override_settings(PIPELINE_SANDBOX_TIMEOUT_SECONDS=1)
def test_runaway_code_is_killed_by_timeout(tiny_excel):
    code = """
def transform(xl):
    while True:
        pass
"""
    result = run_transform_code(code, tiny_excel, {"target_domain": "customers"})
    assert not result.success
    assert result.timed_out
