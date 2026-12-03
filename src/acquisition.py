
import csv
import hashlib
import io
import json
import logging
import re
import urllib.request
from pathlib import Path

import pandas as pd

from src import config
from src.cleaning import parse_month, to_numeric_clean
from src.validation import SchemaError, check_not_empty, check_required_columns, check_types

logger = logging.getLogger(__name__)

PARSERS = {"numeric": to_numeric_clean, "date": parse_month}

def file_sha256(path):
    """sha256 of a file, read in chunks so big files are ok"""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        chunk = f.read(1024 * 1024)
        while chunk:
            digest.update(chunk)
            chunk = f.read(1024 * 1024)
    return digest.hexdigest()

COLUMN_SYNONYMS = {
    "region": ["region", "region name", "regions", "area", "province", "location", "place",
               "geolocation", "geography", "geo"],
    "crop": ["crop", "crop name", "commodity", "commodity name", "product", "item", "crops"],
    "date": ["period", "month", "date", "year month", "month year", "time", "reference period"],
    config.VOLUME_COL: ["volume mt", "volume", "production mt", "production volume", "production",
                        "output", "quantity", "qty", "tonnage", "metric tons", "value"],
    config.PRICE_COL: ["farmgate price php kg", "farmgate price", "price php kg", "price per kg",
                       "price kg", "unit price", "price", "prices", "farmgate", "value"],
}


def _norm_col(name):
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def parse_column_map(text):
    """Turn "region=Province,value=Production" into {"region": "Province", "value": "Production"}.

    allowed roles are region, crop, date and value.
    """
    mapping = {}
    for part in text.split(","):
        part = part.strip()
        if part == "":
            continue
        if "=" not in part:
            raise SchemaError(f"bad column mapping {part!r}; use role=YourColumn, e.g. region=Province")
        role, col = part.split("=", 1)
        role = role.strip()
        col = col.strip()
        if role not in ("region", "crop", "date", "value"):
            raise SchemaError(f"unknown role {role!r} in column mapping; use region, crop, date or value")
        mapping[role] = col
    return mapping


def align_columns(df, rename, value_col, table_name, column_map=None):
    """Rename the user's columns to the names the pipeline expects.

    For every column we look in this order:
      1. the column_map the user gave
      2. a column that already has the expected name
      3. a column with a known synonym name (COLUMN_SYNONYMS)
    Only the 4 needed columns are kept. Raises SchemaError if one can't be found.
    """
    if column_map is None:
        column_map = {}

    by_norm = {}
    for c in df.columns:
        if _norm_col(c) not in by_norm:
            by_norm[_norm_col(c)] = c

    chosen = {}      
    problems = []

    for expected, std in rename.items():
        if std == value_col:
            role = "value"
        else:
            role = std

        if role in column_map:
            wanted = column_map[role]
            found = by_norm.get(_norm_col(wanted))
            if found is None:
                problems.append(f"{role}: column {wanted!r} (from your mapping) not found")
            else:
                chosen[expected] = found
        elif expected in df.columns:
            chosen[expected] = expected
        else:
            found = None
            for synonym in COLUMN_SYNONYMS[std]:
                if synonym in by_norm and by_norm[synonym] not in chosen.values():
                    found = by_norm[synonym]
                    break
            if found is None:
                problems.append(f"{role}: no recognisable column")
            else:
                chosen[expected] = found

    if len(set(chosen.values())) < len(chosen):
        problems.append("the same column was matched to more than one role")

    if problems:
        raise SchemaError(
            f"{table_name}: could not identify the required columns ({'; '.join(problems)}). "
            f"Columns found: {list(df.columns)}. Tell the pipeline which is which, e.g. "
            f"--{table_name}-cols region=<col>,crop=<col>,date=<col>,value=<col>")

    new_names = {}
    for expected, user_col in chosen.items():
        new_names[user_col] = expected
    result = df[list(chosen.values())].rename(columns=new_names)

    changes = {}
    for expected, user_col in chosen.items():
        if user_col != expected:
            changes[user_col] = expected
    if changes:
        logger.info("%s: using columns %s", table_name, changes)

    return result[list(rename)]


MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
PERIOD_COL = re.compile(r"^\s*(\d{4})\s+(" + "|".join(m.title() for m in MONTHS) +
                        r"|Quarter\s*[1-4]|Semester\s*[1-2]|Annual)\s*$", re.IGNORECASE)


def read_table_text(path):
    """Read a csv as text. Skips title lines above the header and guesses the delimiter.

    The header is the first line (in the top 15 lines) with the most fields.
    Returns (dataframe of strings, delimiter, header line number).
    """
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        lines = f.read().splitlines()

    best = (0, 0, ",")  
    seen = 0
    for i, line in enumerate(lines):
        if line.strip() == "":
            continue
        if seen >= 15:
            break
        seen += 1
        for delim in (",", ";", "\t"):
            n = len(next(csv.reader([line], delimiter=delim)))
            if n > best[0]:
                best = (n, i, delim)
    _, header_idx, delim = best

    text = "\n".join(lines[header_idx:])
    df = pd.read_csv(io.StringIO(text), sep=delim, dtype=str, na_values=config.NA_VALUES,
                     keep_default_na=False, skipinitialspace=True)
    df.columns = df.columns.str.strip()
    return df, delim, header_idx


def _clean_geo(series):
    """PSA marks the level with leading dots ('..REGION I', '....Abra') and footnotes ('1/').
    Keep only the region rows (two dots) and remove the dots and footnote marks."""
    text = series.astype("string").str.strip()
    is_region = text.str.match(r"^\.\.[^.]")
    text = text.str.replace(r"^\.+", "", regex=True).str.replace(r"\s+\d+/$", "", regex=True).str.strip()
    return text, is_region


def reshape_wide_periods(df, split_quarters=False):
    """If the table has one column per period (2020 January, 2010 Quarter1, ...), turn it into
    long format: one row per (region, crop, period). Otherwise return df unchanged.

    - Only monthly and quarterly columns are used (semester and annual columns are totals of them).
    - Only region rows are kept for PSA files (the national total and the provinces would
      double count). Missing values ('..') rows are dropped.
    - Quarterly values are spread over the 3 months of the quarter so they can be joined with
      monthly data: split_quarters=True divides the value by 3 (use for volumes, which add up),
      False repeats it (use for prices, which are averages).
    """
    period_cols = [c for c in df.columns if PERIOD_COL.match(c)]
    if not period_cols:
        return df, None
    id_cols = [c for c in df.columns if c not in period_cols]

    long = df.melt(id_vars=id_cols, value_vars=period_cols, var_name="_period", value_name="value")
    long = long[long["value"].notna()]

    for c in id_cols:
        if long[c].astype("string").str.startswith(".").any():
            text, is_region = _clean_geo(long[c])
            long = long[is_region.fillna(False)].copy()
            long[c] = text[long.index]

    parts = long["_period"].str.extract(PERIOD_COL.pattern.replace("^", "^").replace("$", "$"),
                                        flags=re.IGNORECASE)
    year = parts[0].astype(int)
    kind = parts[1].str.lower().str.replace(r"\s+", "", regex=True)
    long = long.assign(_year=year.values, _kind=kind.values)

    monthly = long[long["_kind"].isin(MONTHS)].copy()
    monthly["Period"] = monthly["_year"].astype(str) + "-" + \
        (monthly["_kind"].map({m: i + 1 for i, m in enumerate(MONTHS)})).astype("Int64").astype(str).str.zfill(2) + "-01"

    quarterly = long[long["_kind"].str.startswith("quarter")].copy()
    pieces = [monthly]
    if len(quarterly):
        q_value = pd.to_numeric(quarterly["value"].str.replace(",", "", regex=False), errors="coerce")
        quarterly["_q"] = quarterly["_kind"].str[-1].astype(int)
        for k in range(3):
            piece = quarterly.copy()
            month = (piece["_q"] - 1) * 3 + 1 + k
            piece["Period"] = piece["_year"].astype(str) + "-" + month.astype(str).str.zfill(2) + "-01"
            piece["value"] = (q_value / 3 if split_quarters else q_value).astype("string")
            pieces.append(piece)
    out = pd.concat(pieces, ignore_index=True)
     year_of_row = out["Period"].str[:4].astype(int)
    n_before = len(out)
    out = out[(year_of_row >= config.START_YEAR) & (year_of_row <= config.END_YEAR)]
    dropped = n_before - len(out)
    out = out[id_cols + ["Period", "value"]]
    note = (f"reshaped {len(period_cols)} period columns into {len(out)} region-period rows"
             + (f"; dropped {dropped} rows outside {config.START_YEAR}-{config.END_YEAR}" if dropped else "")
            + ("; quarterly values split evenly over 3 months" if len(quarterly) and split_quarters
               else "; quarterly values repeated for each month" if len(quarterly) else ""))
    return out, note

# loading
def load_csv(path, schema, min_valid_share=config.MIN_VALID_SHARE, prepare=None, split_quarters=False):
    """Read a raw csv (everything as text) and check it against schema.

    prepare is an optional function that gets the table right after reading it,
    we use it to rename the user's columns (see align_columns).

    Raises FileNotFoundError if the file is missing and SchemaError if the table is
    empty, has missing columns, or a numeric/date column can't be parsed.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Raw file not found: {path}")

    df, delim, header_idx = read_table_text(path)
    if header_idx:
        logger.info("%s: skipped %d title line(s) above the header (delimiter %r)", path.name, header_idx, delim)
    df, note = reshape_wide_periods(df, split_quarters=split_quarters)
    if note:
        logger.info("%s: %s", path.name, note)

    if prepare is not None:
        df = prepare(df)

    name = path.name
    check_not_empty(df, name)
    check_required_columns(df, schema, name)
    check_types(df, schema, PARSERS, min_valid_share, name)

    logger.info("Loaded %s: %d rows x %d cols", name, *df.shape)
    return df


def record_raw_inputs(paths, manifest_path, labels=None):
    """Save the sha256 of each raw file in a json file and warn if one changed since last time.

    labels are the names used in the json, by default the file names.
    """
    if labels is None:
        labels = [Path(p).name for p in paths]

    current = {}
    for label, p in zip(labels, paths):
        current[label] = file_sha256(Path(p))

    manifest_path = Path(manifest_path)
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text())
        for name, digest in current.items():
            if name in previous and previous[name] != digest:
                logger.warning("Raw input %s changed since the manifest was written", name)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(current, indent=2))
    return current


def load_raw_tables(data_dir=config.RAW_DIR, manifest_dir=config.PROCESSED_DIR,
                    volume_path=None, price_path=None, volume_cols=None, price_cols=None):
    """Load and check the volume table and the price table.

    By default they are read from data_dir (crop_volume.csv and crop_prices.csv).
    Give volume_path / price_path to use your own files from anywhere. Their column
    names are matched automatically or with volume_cols / price_cols
    (a dict of role -> your column name).
    """
    data_dir = Path(data_dir)
    if volume_path:
        vol_path = Path(volume_path)
    else:
        vol_path = data_dir / config.VOLUME_FILE
    if price_path:
        price_path = Path(price_path)
    else:
        price_path = data_dir / config.PRICE_FILE

    if vol_path.resolve() == price_path.resolve():
        raise SchemaError(f"volume and price are the same file ({vol_path}); supply two different files")
    logger.info("Volume file: %s | Price file: %s", vol_path, price_path)

    volume = load_csv(vol_path, config.VOLUME_RAW_SCHEMA, prepare=lambda d: align_columns(
        d, config.VOLUME_RENAME, config.VOLUME_COL, "volume", volume_cols),
        split_quarters=True)
    price = load_csv(price_path, config.PRICE_RAW_SCHEMA, prepare=lambda d: align_columns(
        d, config.PRICE_RENAME, config.PRICE_COL, "price", price_cols))

    record_raw_inputs([vol_path, price_path], Path(manifest_dir) / config.MANIFEST_FILE,
                      labels=[config.VOLUME_FILE, config.PRICE_FILE])
    return volume, price


def download_file(url, dest, overwrite=False):
    """Optional: download a file. It will NOT overwrite existing raw data unless overwrite=True."""
    dest = Path(dest)
    if dest.exists() and not overwrite:
        raise FileExistsError(f"{dest} exists; raw data is preserved (pass overwrite=True to replace)")
    dest.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, dest)
    logger.info("Downloaded %s -> %s", url, dest)
    return dest
