
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src import config
from src.validation import quality_report

logger = logging.getLogger(__name__)


def normalize_label(text):
    """lowercase, turn anything that is not a letter/number into a space, remove extra spaces"""
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def build_alias_map(variants):
    alias = {}
    for canonical, others in variants.items():
        for label in [canonical] + others:
            alias[normalize_label(label)] = canonical
    return alias


REGION_ALIASES = build_alias_map(config.REGION_VARIANTS)

CROP_ALIASES = build_alias_map({**config.CROP_VARIANTS, "Passion Fruit": ["passion fruit"]})


def standardize_labels(series, aliases, what="label"):
    text = series.astype("string")
    key = text.map(normalize_label, na_action="ignore")
    mapped = key.map(aliases)

    tidy = text.str.strip().str.replace(r"\s+", " ", regex=True)

    unknown = mapped.isna() & text.notna()
    if unknown.any():
        labels = sorted(tidy[unknown].unique())
        logger.info("%s: %d label(s) not in alias map, kept as-is: %s", what, len(labels), labels[:10])
    return mapped.where(~unknown, tidy).astype("string")


def parse_month(series):
    text = series.astype("string").str.strip()
    result = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns]")


    for fmt in config.DATE_FORMATS:
        todo = result.isna() & text.notna()
        if not todo.any():
            break
        parsed = pd.to_datetime(text.where(todo), format=fmt, errors="coerce").astype("datetime64[ns]")
        result = result.fillna(parsed)

    return result.dt.to_period("M").dt.to_timestamp()


NA_TOKENS = {t.lower() for t in config.NA_VALUES} | {"x","n.a.","n.a","na","..."}


def to_numeric_clean(series):
    text = series.astype("string").str.strip()
    text = text.mask(text.str.lower().isin(NA_TOKENS))
    text = text.str.replace(",", "", regex=False).str.replace(r"(?i)php|₱|\s", "", regex=True)
    return pd.to_numeric(text, errors="coerce").astype("float64")


@dataclass
class CleaningResult:
    data: pd.DataFrame
    steps: list = field(default_factory=list)
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)

    def evidence(self):
        keys = list(self.before)
        before_values = [self.before[k] for k in keys]
        after_values = [self.after.get(k) for k in keys]
        return pd.DataFrame({"before": before_values, "after": after_values}, index=keys)

    def steps_frame(self):
        return pd.DataFrame(self.steps)


def _log(steps, step, affected, decision):
    steps.append({"step": step, "rows_affected": int(affected), "decision": decision})
    logger.info("%s: %d rows affected - %s", step, affected, decision)


def _clean_table(raw, rename, value_col, value_rule, table_name):
    steps = []

    role = {"region": "region", "crop": "crop", "date": "date", value_col: "value"}
    raw_cols = {role[new]: old for old, new in rename.items()}
    before = quality_report(raw, raw_cols, date_parser=parse_month)

    df = raw.rename(columns=rename)[list(rename.values())].copy()

    n_region_before = df["region"].nunique()
    df["region"] = standardize_labels(df["region"], REGION_ALIASES, f"{table_name} region")
    df["crop"] = standardize_labels(df["crop"], CROP_ALIASES, f"{table_name} crop")
    _log(steps, "standardize_labels", len(df),
         f"mapped region labels {n_region_before} -> {df['region'].nunique()} via alias map "
         "(case/whitespace/punctuation/aliases); unknown labels kept, not guessed")

    parsed = parse_month(df["date"])
    n_bad_date = int((parsed.isna() & df["date"].notna()).sum())
    df["date"] = parsed
    _log(steps, "parse_dates", n_bad_date,
         "parsed mixed formats to month-start; unparseable dates become NaT and are dropped below")

    raw_numeric_ok = pd.to_numeric(df[value_col], errors="coerce").notna()
    num = to_numeric_clean(df[value_col])
    n_fixed = int((num.notna() & ~raw_numeric_ok).sum())
    df[value_col] = num
    _log(steps, "coerce_numeric", n_fixed,
         "removed thousands separators/whitespace so strings like '1,234.5' become numbers")

    if value_rule == "non_negative":
        invalid = df[value_col] < 0
    else:
        invalid = df[value_col] <= 0
    df.loc[invalid.fillna(False), value_col] = np.nan
    _log(steps, "invalid_values_to_nan", int(invalid.sum()),
         f"{value_col} must be {'>= 0' if value_rule == 'non_negative' else '> 0'}; "
         "violations are sentinel/entry errors and are set to NaN rather than imputed")

    key_missing = df[config.KEY_COLS].isna().any(axis=1)
    df = df[~key_missing]
    _log(steps, "drop_incomplete_keys", int(key_missing.sum()),
         "rows missing region, crop or date cannot be matched to the other table")

    n_exact = int(df.duplicated().sum())
    n_key_dup = int(df.duplicated(subset=config.KEY_COLS, keep=False).sum())
    df = df.groupby(config.KEY_COLS, as_index=False, sort=True)[value_col].mean()

    _log(steps, "aggregate_duplicate_keys", n_key_dup,
         f"same region/crop/month appearing more than once ({n_exact} identical repeats, the rest "
         "revisions or merged varieties): averaged so the key is unique")

    _log(steps, "missing_values_kept", int(df[value_col].isna().sum()),
         "missing measurements are left as NaN; imputing would fabricate the very signal analysed")

    df = df.reset_index(drop=True)
    after_cols = {"region": "region", "crop": "crop", "date": "date", "value": value_col}
    after = quality_report(df, after_cols, date_parser=parse_month)
    return CleaningResult(df, steps, before, after)


def clean_volume(raw):
    return _clean_table(raw, config.VOLUME_RENAME, config.VOLUME_COL, "non_negative", "volume")


def clean_price(raw):
    return _clean_table(raw, config.PRICE_RENAME, config.PRICE_COL, "positive", "price")


def clean_tables(raw_volume, raw_price):
    """clean both tables, returns (volume_result, price_result)"""
    return clean_volume(raw_volume), clean_price(raw_price)


def write_clean(volume_result, price_result, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for label, res in (("volume", volume_result), ("price", price_result)):
        res.data.to_csv(out / f"{label}_clean.csv", index=False)
        res.evidence().to_csv(out / f"{label}_cleaning_evidence.csv")
        res.steps_frame().to_csv(out / f"{label}_cleaning_steps.csv", index=False)
    return out
