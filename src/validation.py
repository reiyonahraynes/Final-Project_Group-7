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

