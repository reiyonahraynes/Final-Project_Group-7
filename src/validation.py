import pandas as pd

class SchemaError(ValueError):
  """the table has missing columns/values or wrong type"""

class DataQualityError(ValueError):
  """duplicate keys should not happen"""

def check_not_empty(df, name="table"):
  if len(df) == 0:
    raise SchemaError(f"{name}: file has no data rows")

def check_required_columns(df, required, name="table"):
  missing = []
  for col in required:
    if col not in df.columns:
      missing.append(col)
  if missing:
    raise SchemaError(f"{name}: missing required column(s) {missing}; found {list(df.columns)}")

def check_types(df, schema, parsers, min_valid_share=0.8, name="table"):
  shares = {}
  for col, kind in schema.items():
    not_null = df[col].dropna()
    if not_null.empty:
      raise SchemaError(f"{name}: column '{col}' in file {name} has no value(s)")
    
    if kind == "text":
      shares[col] = 1.0
      continue
    if kind not in parsers:
      raise SchemaError(f"{name}: unknown column kind '{kind}' for '{col}' ")
    
    share = float(parsers[kind](not_null).notna().mean())
    shares[col] = share
    if share < min_valid_share:
      raise SchemaError(f"{name}: column '{col}' expected {kind}, but only {share:.0%} of values parse (minimum {min_valid_share:.0%})")
  
  return shares

def missing_summary(df):
  n = len(df)
  out = pd.DataFrame({"missing": df.isna().sum()})
  out["missing_pct"] = (out["missing"] / n * 100).round(2) if n else 0.0
  return out

def find_duplicate_key(df, keys):
  return df[df.duplicated(subset=keys, keep=False)].sort_values(keys)

def check_unique_key(df, keys, name="table"):
  check_required_columns(df, keys, name)
  n_duplicate = int(df.duplicated(subset=keys, keep=False).sum())
  if n_duplicate:
    raise DataQualityError(f"{name}: {n_duplicate} rows share a non-unique key {keys}")

def quality_report(df, columns, date_parser=None):
  region = columns["region"]
  crop = columns["crop"]
  date = columns["date"]
  value = columns["value"]
  
  raw_value = df[value]
  numeric = pd.to_numeric(raw_value, errors="coerce")

  report = {
    "rows": int(len(df)),
    "missing_region": int(df[region].isna().sum()),
    "missing_crop": int(df[crop].isna().sum()),
    "missing_date": int(df[date].isna().sum()),
    "missing_value": int(raw_value.isna().sum()),
    "value_not_directly_numeric": int((numeric.isna() & raw_value.notna()).sum()),
    "value_negative": int((numeric < 0).sum()),
    "distinct_region_labels": int(df[region].nunique()),
    "distinct_crop_labels": int(df[crop].nunique()),
    "exact_duplicate_rows": int(df.duplicated().sum()),
    "duplicate_key_rows": int(df.duplicated(subset=[region, crop, date], keep=False).sum()),
  }

  if date_parser is not None:
    not_null = df[date].dropna()
    report["unparseable_dates"] = int(date_parser(not_null).isna().sum())
  return report
