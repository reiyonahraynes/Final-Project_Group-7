# over_time.py
# volume and price over time for the same crop and region (figure 6).
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from src import config


MIN_POINTS = 12


def quarterly_series(ready, crops):
    """For each crop, take the region with the most complete quarters and return its volume and
    price as a rolling 4-quarter average (this removes the seasonal swings), both as an index
    (first available value = 100). Crops with fewer than MIN_POINTS usable points are dropped."""
    vol, price = config.VOLUME_COL, config.PRICE_COL
    d = ready[ready["crop"].isin(crops)].assign(q=lambda x: x["date"].dt.to_period("Q"))
    g = d.groupby(["region", "crop", "q"]).agg(
        n=("date", "nunique"), vol=(vol, "sum"), price=(price, "mean")).reset_index()
    g = g[(g["n"] == 3) & (g["vol"] > 0) & (g["price"] > 0)]
    best = g.groupby(["crop", "region"]).size().reset_index(name="quarters")
    best = best.sort_values(["crop", "quarters"], ascending=[True, False]).drop_duplicates("crop")
    out = []
    for _, row in best.iterrows():
        s = g[(g["crop"] == row["crop"]) & (g["region"] == row["region"])].sort_values("q")
        full = pd.period_range(s["q"].min(), s["q"].max(), freq="Q")
        s = s.set_index("q").reindex(full)          # missing quarters become gaps in the lines
        # rolling 4-quarter average; a gap in the quarters leaves a gap in the line
        s["vol"] = s["vol"].rolling(4, min_periods=4).mean()
        s["price"] = s["price"].rolling(4, min_periods=4).mean()
        ok = s.dropna(subset=["vol", "price"])
        if len(ok) < MIN_POINTS:
            continue
        s["volume_index"] = s["vol"] / ok["vol"].iloc[0] * 100
        s["price_index"] = s["price"] / ok["price"].iloc[0] * 100
        s["crop"], s["region"] = row["crop"], row["region"]
        out.append(s.rename_axis("q").reset_index())
    res = pd.concat(out, ignore_index=True)
    res["date"] = res["q"].dt.start_time
    return res[["crop", "region", "q", "date", "vol", "price", "volume_index", "price_index"]]


def plot_over_time(series, crops=None):
    """One panel per crop: volume and price index over time for its best-covered region."""
    sns.set_theme(style="whitegrid", context="notebook")
    crops = crops or list(series["crop"].unique())
    crops = [c for c in crops if c in set(series["crop"])]
    ncol = 2
    nrow = int(np.ceil(len(crops) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(11, 2.9 * nrow), sharex=True, squeeze=False)
    for ax, crop in zip(axes.flat, crops):
        s = series[series["crop"] == crop]
        ax.plot(s["date"], s["volume_index"], color="#4C72B0", marker="o", ms=3, lw=1.5, label="Volume")
        ax.plot(s["date"], s["price_index"], color="#C44E52", marker="o", ms=3, lw=1.5, label="Price")
        ax.axhline(100, color="grey", lw=0.8, ls="--")
        ax.set_title(f"{crop} ({s['region'].iloc[0]})", fontsize=10)
        ax.set_ylabel("Index (start = 100)")
    for ax in list(axes.flat)[len(crops):]:
        ax.set_visible(False)
    axes.flat[0].legend(loc="upper left", fontsize=9)
    fig.suptitle("Harvest volume and farmgate price over time, same crop and region (4-quarter rolling average)",
                 fontsize=12, y=1.0)
    fig.tight_layout()
    return fig
