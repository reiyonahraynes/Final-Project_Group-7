# visualization.py
# the plotting functions. each one returns a matplotlib Figure and save_figure saves it.
from pathlib import Path

import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.ticker import NullFormatter, ScalarFormatter

from src import config

TOP_N_CROPS = 8      # crops shown in the crowded figures
MIN_OBS = 30         # fig 4 only shows crops with at least this many observations

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def top_crops(df, n=TOP_N_CROPS):
    """the n crops with the most matched region-month records"""
    return df.groupby("crop").size().nlargest(n).index.tolist()


def _style():
    sns.set_theme(style="whitegrid", context="notebook")


def save_figure(fig, name, out_dir=config.FIGURES_DIR, dpi=150):
    """save the figure as <out_dir>/<name>.png and close it"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.png"
    fig.savefig(path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_volume_vs_price(df, crops=None):
    """Scatter plot of price vs volume for each crop (Q2).

    Both axes are ratios (value divided by its own average) on a log scale, so
    crops with very different levels can share the same axes.
    """
    _style()
    crops = crops or top_crops(df)
    df = df[df["crop"].isin(crops)]
    g = sns.relplot(data=df, x="vol_ratio", y="price_ratio", col="crop", col_order=crops, col_wrap=4,
                    hue="region", height=3.0, aspect=1.1, alpha=0.6, s=18)
    ticks = [0.5, 0.75, 1, 1.5, 2]
    g.set(xscale="log", yscale="log", xticks=ticks, yticks=ticks)
    for ax in g.axes.flat:
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_formatter(ScalarFormatter())
            axis.set_minor_formatter(NullFormatter())
        ax.axhline(1, color="grey", lw=0.8, ls="--")
        ax.axvline(1, color="grey", lw=0.8, ls="--")
    g.set_titles("{col_name}")
    g.set_axis_labels("Volume ÷ own average\n(ratio, log scale)", "Price ÷ own average\n(ratio, log scale)")
    g.figure.suptitle(f"Volume vs price for the {len(crops)} best-covered crops", y=1.02, fontsize=12)
    return g.figure


def plot_seasonal_price(seasonal, crops=None):
    """Line chart of the seasonal price index for each crop (100 = average of the year) (Q3)."""
    _style()
    if crops:
        seasonal = seasonal[seasonal["crop"].isin(crops)]
    fig, ax = plt.subplots(figsize=(9, 5))
    sns.lineplot(data=seasonal, x="month", y="price_index", hue="crop", hue_order=crops, marker="o",
                 palette="tab10", ax=ax)
    ax.axhline(100, color="grey", lw=0.8, ls="--")
    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(MONTH_LABELS)
    ax.set_xlabel("Calendar month")
    ax.set_ylabel("Price index (annual average = 100)")
    ax.set_title("Seasonal price pattern by crop")
    ax.legend(title="Crop", bbox_to_anchor=(1.01, 1), loc="upper left")
    return fig


def plot_regional_value(by_region, crops=None):
    """Stacked horizontal bars of the estimated value (PHP billion) per region and crop (Q1)."""
    _style()
    data = by_region.drop(columns="total", errors="ignore") / 1000   # million -> billion
    if crops:
        keep = [c for c in crops if c in data.columns]
        data = data[keep].assign(Other=data.drop(columns=keep).sum(axis=1))
    data = data.loc[data.sum(axis=1).sort_values().index]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    data.plot(kind="barh", stacked=True, ax=ax, colormap="tab10", width=0.8)
    ax.set_xlabel("Estimated value of production (PHP billion, volume × price)")
    ax.set_ylabel("Region")
    ax.set_title("Estimated value of production by region and crop")
    ax.legend(title="Crop", bbox_to_anchor=(1.01, 1), loc="upper left")
    return fig


def plot_correlation_by_crop(corr):
    """Bar chart of the volume-price Spearman correlation for each crop (Q2)."""
    _style()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    order = corr[corr["n_obs"] >= MIN_OBS].sort_values("spearman_r").reset_index(drop=True)
    fig.set_size_inches(8, max(3, 0.32 * len(order) + 1.5))
    sns.barplot(data=order, x="spearman_r", y="crop", color="#4C72B0", ax=ax)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_xlim(-1, 1)
    ax.set_xlabel("Spearman correlation (log volume ratio vs log price ratio)")
    ax.set_ylabel("Crop")
    ax.set_title("Price falls when supply rises: correlation by crop")
    # write the number of observations next to each bar
    for i, (r, n) in enumerate(zip(order["spearman_r"], order["n_obs"])):
        ax.text(r + (0.02 if r >= 0 else -0.02), i, f"n={n}", va="center",
                ha="left" if r >= 0 else "right", fontsize=8)
    return fig
