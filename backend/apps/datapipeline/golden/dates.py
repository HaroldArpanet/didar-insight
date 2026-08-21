"""
Flexible date parsing for the golden pipeline. DATASET.xlsx stores dates as
text almost everywhere (per METADATA.xlsx Physical_Data_Type). The 20
CRM_MASTER-sourced customers (CUST-XXX) use Jalali `YYYY/MM/DD` — one of the
two concrete tells (alongside cyclical credit limits) that they are a
different, unresolved-identity source (section 0 of the master spec).
"""
import datetime as dt
import re

import jdatetime
import pandas as pd

_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_JALALI_RE = re.compile(r"^\d{4}/\d{2}/\d{2}$")


def parse_date_flexible(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, pd.Timestamp):
        return value.date()
    text = str(value).strip()
    if not text:
        return None
    if _ISO_RE.match(text):
        return dt.date.fromisoformat(text)
    if _JALALI_RE.match(text):
        y, m, d = (int(p) for p in text.split("/"))
        return jdatetime.date(y, m, d).togregorian()
    # last resort — let pandas try
    parsed = pd.to_datetime(text, errors="coerce")
    return parsed.date() if not pd.isna(parsed) else None


def parse_datetime_flexible(value):
    d = parse_date_flexible(value)
    return dt.datetime.combine(d, dt.time.min, tzinfo=dt.timezone.utc) if d else None
