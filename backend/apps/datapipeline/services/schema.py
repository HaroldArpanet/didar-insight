import pandas as pd


def extract_schema(file_path: str, sample_rows: int = 5) -> tuple[dict, dict]:
    """Returns (schema_fingerprint, sample_rows_by_sheet). Never returns the full file."""
    xl = pd.ExcelFile(file_path)
    schema, samples = {}, {}
    for sheet in xl.sheet_names:
        df = xl.parse(sheet, nrows=sample_rows)
        schema[sheet] = {"columns": [{"name": c, "dtype": str(df[c].dtype)} for c in df.columns]}
        samples[sheet] = df.head(sample_rows).to_dict(orient="records")
    return schema, samples


def fingerprints_match(a: dict, b: dict) -> bool:
    """Schema match = same sheet names, same column sets (order/dtype drift tolerated)."""
    if set(a.keys()) != set(b.keys()):
        return False
    for sheet, meta in a.items():
        cols_a = {c["name"] for c in meta["columns"]}
        cols_b = {c["name"] for c in b[sheet]["columns"]}
        if cols_a != cols_b:
            return False
    return True
