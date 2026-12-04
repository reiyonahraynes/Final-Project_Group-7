
import logging
import timeit
import warnings

import numpy as np
import pandas as pd

from src import config

logger = logging.getLogger(__name__)
SERIES = ["region", "crop"]


# new columns
def add_derived(df):
    """Add year, month, value (PHP million) and the ratios.

    value_php_m = volume_mt * 1000 (kg per tonne) * price_php_kg / 1e6
    vol_ratio and price_ratio = the number divided by the average of its own
    region-crop series. This way a big region doesn't look like it has "more supply"
    just because it is big.
    """
    out = df.copy()
    out["year"] = out["date"].dt.year
    out["month"] = out["date"].dt.month
    out["value_php_m"] = out[config.VOLUME_COL] * 1000 * out[config.PRICE_COL] / 1e6
    grp = out.groupby(SERIES)
    out["vol_ratio"] = out[config.VOLUME_COL] / grp[config.VOLUME_COL].transform("mean")
    out["price_ratio"] = out[config.PRICE_COL] / grp[config.PRICE_COL].transform("mean")
    return out


# Q1
def value_by_crop(df):
    """total volume, average price and total value for each crop"""
    result = df.groupby("crop").agg(total_volume_mt=(config.VOLUME_COL, "sum"),
                                    mean_price_php_kg=(config.PRICE_COL, "mean"),
                                    total_value_php_m=("value_php_m", "sum"),
                                    n_obs=("value_php_m", "size"))
    return result.sort_values("total_value_php_m", ascending=False)


def value_by_region(df):
    """total value (PHP million) for each region (rows) and crop (columns)"""
    pivot = df.pivot_table(index="region", columns="crop", values="value_php_m", aggfunc="sum", fill_value=0)
    pivot["total"] = pivot.sum(axis=1)
    return pivot.sort_values("total", ascending=False)


# Q2
def volume_price_correlation(df):
    """Spearman correlation between log(vol_ratio) and log(price_ratio) for each crop.

    Because we use the ratios, it answers: when a region supplies more than its
    usual amount, is the price lower?
    """
    rows = []
    for crop, g in df.groupby("crop"):
        g = g[(g["vol_ratio"] > 0) & (g["price_ratio"] > 0)]  # log of 0 is -inf, so skip those rows
        x = np.log(g["vol_ratio"])
        y = np.log(g["price_ratio"])
        rows.append({"crop": crop, "n_obs": len(g), "spearman_r": x.corr(y, method="spearman")})
    return pd.DataFrame(rows).sort_values("spearman_r").reset_index(drop=True)


# Q3
def seasonal_price_index(df):
    """Average price index for each crop and calendar month.

    Each price is divided by the average of its region-crop-year (100 = average of
    that year) and then averaged over the regions and years.
    """
    d = df.copy()
    d["annual_mean"] = d.groupby(SERIES + ["year"])[config.PRICE_COL].transform("mean")
    d["price_index"] = d[config.PRICE_COL] / d["annual_mean"] * 100
    return d.groupby(["crop", "month"], as_index=False)["price_index"].mean()


# Q4
def regional_price_premium(df):
    """percent difference between a region's average price and the crop's overall average price"""
    crop_mean = df.groupby("crop")[config.PRICE_COL].mean().rename("crop_mean")
    rc = df.groupby(["region", "crop"])[config.PRICE_COL].mean().rename("region_mean").reset_index()
    rc = rc.merge(crop_mean, on="crop")
    rc["premium_pct"] = (rc["region_mean"] / rc["crop_mean"] - 1) * 100
    return rc


# numpy part (Q5)
def build_price_cube(df, value=config.PRICE_COL):
    """Put the table into a 3D numpy array cube[crop, region, month] (NaN where there is no data).

    Returns the cube and the crops, regions and months that go with each axis.
    """
    crops = pd.Index(sorted(df["crop"].unique()))
    regions = pd.Index(sorted(df["region"].unique()))
    months = pd.Index(sorted(df["date"].unique()))

    cube = np.full((len(crops), len(regions), len(months)), np.nan)
    crop_idx = crops.get_indexer(df["crop"])
    region_idx = regions.get_indexer(df["region"])
    month_idx = months.get_indexer(df["date"])
    cube[crop_idx, region_idx, month_idx] = df[value].to_numpy()
    return cube, crops, regions, months


def zscore_along(cube, axis=-1):
    """z-scores along one axis, ignoring NaN (population std, ddof=0).

    mean and std keep the axis (keepdims=True) so numpy can broadcast them back
    over the whole cube without any loops.
    Edge cases: a series that is all NaN stays NaN, and a series with no variance
    gets z = 0 (instead of 0/0).
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning) 
        mean = np.nanmean(cube, axis=axis, keepdims=True)
        std = np.nanstd(cube, axis=axis, keepdims=True)
    return (cube - mean) / np.where(std > 0, std, np.inf)


def zscore_loop(cube):
    """Slow version with normal python loops. Used to check that zscore_along is right."""
    out = np.full(cube.shape, np.nan)
    for i in range(cube.shape[0]):
        for j in range(cube.shape[1]):
            s = cube[i, j]
            ok = ~np.isnan(s)
            if not ok.any():
                continue
            sd = s[ok].std()
            out[i, j, ok] = (s[ok] - s[ok].mean()) / sd if sd > 0 else 0.0
    return out


def flag_price_anomalies(df, threshold=config.ANOMALY_Z_THRESHOLD):
    """Find the rows where the price is more than threshold standard deviations away
    from the mean of its own region-crop series (Q5).

    Steps: build the cube, get the z-scores along the month axis, make a boolean mask
    of |z| > threshold, and read the flagged cells back into a table.
    """
    cube, crops, regions, months = build_price_cube(df)
    z = zscore_along(cube)
    mask = np.abs(np.nan_to_num(z, nan=0.0)) > threshold
    ci, ri, mi = np.nonzero(mask)
    out = pd.DataFrame({"crop": crops[ci], "region": regions[ri], "date": months[mi],
                        "price_php_kg": cube[ci, ri, mi], "z_score": z[ci, ri, mi]})
    return out.sort_values("z_score", key=np.abs, ascending=False).reset_index(drop=True)


def verify_zscore(cube):
    """True if the numpy z-scores are the same as the loop ones (NaNs in the same places)"""
    return bool(np.allclose(zscore_along(cube), zscore_loop(cube), equal_nan=True))


# benchmark (speed test)
def _zscore_pandas(arr2d):
    n, m = arr2d.shape
    long = pd.DataFrame({"s": np.repeat(np.arange(n), m), "x": arr2d.ravel()})
    g = long.groupby("s")["x"]
    mean, std = g.transform("mean"), g.transform("std", ddof=0)
    z = (long["x"] - mean) / np.where(std > 0, std, np.inf)
    return z.to_numpy().reshape(n, m)


def benchmark_zscore(n_series_list=(100, 1_000, 10_000), n_months=60, repeats=5, seed=config.RANDOM_SEED):
    """Time 3 ways of doing the z-score (python loop, numpy, pandas groupby) and check they agree.

    Uses random data with about 3% NaN and timeit.repeat. We save the best and the
    median time, and compare every method with the loop result using np.allclose.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for n in n_series_list:
        data = rng.normal(50, 10, size=(n, n_months))
        data[rng.random(data.shape) < 0.03] = np.nan
        cube = data[:, None, :]   

        methods = {
            "python_loop": lambda: zscore_loop(cube)[:, 0, :],
            "numpy_vectorised": lambda: zscore_along(cube)[:, 0, :],
            "pandas_groupby": lambda: _zscore_pandas(data),
        }
        reference = methods["python_loop"]()
        base = None
        for name, fn in methods.items():
            times = timeit.repeat(fn, number=1, repeat=repeats)
            ok = bool(np.allclose(fn(), reference, equal_nan=True))
            best = min(times)
            if name == "python_loop":
                base = best
            rows.append({"n_series": n, "n_months": n_months, "n_values": n * n_months, "method": name,
                         "best_s": best, "median_s": float(np.median(times)),
                         "speedup_vs_loop": base / best, "matches_loop": ok})
    return pd.DataFrame(rows)


def benchmark_conclusion(bench, actual_series):
    """short text that says if the numpy optimisation was worth it"""
    big = bench[bench["method"] == "numpy_vectorised"].sort_values("n_series").iloc[-1]
    small = bench[(bench["method"] == "python_loop") & (bench["n_series"] == bench["n_series"].min())].iloc[0]
    all_ok = bool(bench["matches_loop"].all())
    return (
        f"All methods matched the loop reference: {all_ok}. At {int(big.n_series):,} series x "
        f"{int(big.n_months)} months NumPy was {big.speedup_vs_loop:,.0f}x faster than the loop. "
        f"This project's real data has {actual_series} region-crop series; even the loop takes about "
        f"{small.best_s * 1000:.1f} ms for {int(small.n_series)} series, so the optimisation is not needed "
        "for speed here. It is still warranted as the default because it is shorter, equally readable, "
        "and keeps working if the dataset grows to many more regions/crops/markets. "
        "Limitations: one machine, synthetic normal data, best-of-N wall-clock timing (no memory profiling), "
        "and a single operation (z-score), so results do not generalise to other computations."
    )
