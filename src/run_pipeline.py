# run_pipeline.py
# runs everything from start to finish on your two datasets:
#   python -m src.run_pipeline                              (asks for the two files)
#   python -m src.run_pipeline --volume vol.csv --price prices.csv
import argparse
import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no window, we only save the figures to files

import pandas as pd

from src import acquisition, analysis, cleaning, config, crop_groups, integration, visualization, over_time

logger = logging.getLogger("pipeline")


def setup_logging(log_file=None):
    # log to the screen and (if given) also to a file
    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, mode="w"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                        handlers=handlers, force=True)


def run(data_dir=config.RAW_DIR, processed_dir=config.PROCESSED_DIR,
        figures_dir=config.FIGURES_DIR, reports_dir=config.REPORTS_DIR,
        benchmark=False, volume_path=None, price_path=None, volume_cols=None, price_cols=None, regions=None):
    """Run all the steps: load -> clean -> merge -> analyse -> figures -> reports.

    volume_path and price_path are your own files (if None the files in data_dir are used).
    volume_cols and price_cols say which of your columns are region/crop/date/value
    when they can't be found automatically.
    """
    for d in (processed_dir, figures_dir, reports_dir):
        Path(d).mkdir(parents=True, exist_ok=True)
    processed_dir = Path(processed_dir)
    reports_dir = Path(reports_dir)

    # 1. load the raw files
    raw_vol, raw_price = acquisition.load_raw_tables(
        data_dir, processed_dir, volume_path, price_path, volume_cols, price_cols)

    # 2. cleaning (we save the before/after evidence too)
    vol = cleaning.clean_volume(raw_vol)
    price = cleaning.clean_price(raw_price)
    for name, res in (("volume", vol), ("price", price)):
        res.evidence().to_csv(reports_dir / f"cleaning_evidence_{name}.csv")
        res.steps_frame().to_csv(reports_dir / f"cleaning_steps_{name}.csv", index=False)
        res.data.to_csv(processed_dir / f"{name}_clean.csv", index=False)

    # 3. merge the two tables
    merged, merge_report = integration.merge_volume_price(vol.data, price.data)
    merged.to_csv(processed_dir / "merged.csv", index=False)
    integration.unmatched_summary(merged).to_csv(reports_dir / "unmatched_records.csv", index=False)
    pd.Series(merge_report).to_csv(reports_dir / "merge_report.csv", header=["value"])
    ready = crop_groups.merge_crop_groups(integration.analysis_ready(merged))
    if regions:
        ready = ready[ready["region"].isin(regions)].reset_index(drop=True)
        if ready.empty:
            raise ValueError(f"no analysis rows left after filtering to regions: {regions}")
    if config.EXCLUDE_CROPS:
        ready = ready[~ready["crop"].isin(config.EXCLUDE_CROPS)].reset_index(drop=True)
    ready = analysis.add_derived(ready)
    ready.to_csv(processed_dir / "analysis_ready.csv", index=False)

    # 4. analysis
    results = {
        "Q1_crop": analysis.value_by_crop(ready),
        "Q1_region": analysis.value_by_region(ready),
        "Q2": analysis.volume_price_correlation(ready),
        "Q3": analysis.seasonal_price_index(ready),
        "Q4": analysis.regional_price_premium(ready),
        "Q5": analysis.flag_price_anomalies(ready),
    }
    cube, *_ = analysis.build_price_cube(ready)
    assert analysis.verify_zscore(cube), "vectorised z-score disagrees with loop reference"
    for key, frame in results.items():
        frame.to_csv(reports_dir / f"analysis_{key}.csv")

    # 5. figures
    crops = visualization.top_crops(ready)
    time_series = over_time.quarterly_series(ready, crops)
    time_series.to_csv(reports_dir / "analysis_over_time.csv", index=False)
    figs = {
        "fig1_volume_vs_price": visualization.plot_volume_vs_price(ready, crops),
        "fig2_seasonal_price_index": visualization.plot_seasonal_price(results["Q3"], crops),
        "fig3_regional_value": visualization.plot_regional_value(results["Q1_region"], crops),
        "fig4_correlation_by_crop": visualization.plot_correlation_by_crop(results["Q2"]),
        "fig5_over_time": over_time.plot_over_time(time_series, crops),
    }
    paths = []
    for name, fig in figs.items():
        paths.append(visualization.save_figure(fig, name, figures_dir))

    # 6. speed test (only if asked)
    bench_text = None
    if benchmark:
        bench = analysis.benchmark_zscore()
        bench.to_csv(reports_dir / "benchmark.csv", index=False)
        bench_text = analysis.benchmark_conclusion(bench, cube.shape[0] * cube.shape[1])
        (reports_dir / "benchmark_conclusion.txt").write_text(bench_text + "\n")
        logger.info("Benchmark: %s", bench_text)

    findings = write_findings(results, merge_report, ready, reports_dir / "findings.md")
    logger.info("Pipeline finished: %d figures, %d analysis rows", len(paths), len(ready))
    return {"results": results, "merge_report": merge_report, "ready": ready, "figures": paths,
            "findings": findings, "benchmark": bench_text, "cleaning": {"volume": vol, "price": price}}


def write_findings(results, merge_report, ready, path):
    """Write the answer to each question in findings.md using the numbers we calculated."""
    q1 = results["Q1_crop"]
    q2 = results["Q2"]
    q3 = results["Q3"]
    q4 = results["Q4"]
    q5 = results["Q5"]
    top_region = results["Q1_region"].index[0]
    seasonal_range = q3.groupby("crop")["price_index"].agg(lambda s: s.max() - s.min()).sort_values()
    premium = q4.groupby("region")["premium_pct"].mean().sort_values()
    neg = int((q2["spearman_r"] < 0).sum())
    text = f"""# Findings (generated by src/run_pipeline.py)

Analysis sample: {len(ready):,} matched region-crop-month records with both volume and price
({merge_report['matched']:,} matched of {merge_report['n_volume']:,} volume and {merge_report['n_price']:,} price rows).

**Q1 - Value.** `{q1.index[0]}` has the highest estimated value (PHP {q1.iloc[0].total_value_php_m:,.0f} million);
`{q1.index[-1]}` the lowest (PHP {q1.iloc[-1].total_value_php_m:,.0f} million). `{top_region}` is the top region.
Code: `analysis.value_by_crop`, `analysis.value_by_region` -> `analysis_Q1_*.csv`, `fig3_regional_value.png`.

**Q2 - Price vs supply.** The within-series Spearman correlation is negative for {neg} of {len(q2)} crops
(range {q2.spearman_r.min():.2f} to {q2.spearman_r.max():.2f}). Strongest: `{q2.iloc[0].crop}`.
This shows association within each region-crop series, not causation.
Code: `analysis.volume_price_correlation` -> `analysis_Q2.csv`, `fig1_volume_vs_price.png`, `fig4_correlation_by_crop.png`.

**Q3 - Seasonality.** Seasonal swing (max-min of the monthly price index) is largest for `{seasonal_range.index[-1]}`
({seasonal_range.iloc[-1]:.0f} index points) and smallest for `{seasonal_range.index[0]}` ({seasonal_range.iloc[0]:.0f}).
Code: `analysis.seasonal_price_index` -> `analysis_Q3.csv`, `fig2_seasonal_price_index.png`.

**Q4 - Regional premium.** Highest average premium: `{premium.index[-1]}` ({premium.iloc[-1]:+.1f}%);
lowest: `{premium.index[0]}` ({premium.iloc[0]:+.1f}%) relative to each crop's overall mean price.
Code: `analysis.regional_price_premium` -> `analysis_Q4.csv`.

**Q5 - Anomalies.** {len(q5)} region-crop-months have prices beyond {config.ANOMALY_Z_THRESHOLD} SD of their own series
({len(q5) / len(ready):.1%} of records). Code: `analysis.flag_price_anomalies` (NumPy cube, broadcasting, boolean mask)
-> `analysis_Q5.csv`.
"""
    Path(path).write_text(text)
    return text


def ask_for_path(label):
    # keep asking until the user types a path to a file that exists
    while True:
        answer = input(f"Path to the {label} dataset (CSV): ").strip().strip("\"'")
        path = Path(answer).expanduser()
        if path.is_file():
            return path
        print(f"  not found: {path}")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Run the whole pipeline on your volume and price datasets.",
        epilog="Example:\n  python -m src.run_pipeline --volume my_volume.csv --price my_prices.csv\n"
               "If the columns are not found automatically, add e.g. "
               "--volume-cols region=Province,crop=Item,date=Month,value=Production",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--volume", type=Path, help="your crop-volume CSV (default: data/raw/crop_volume.csv)")
    ap.add_argument("--price", type=Path, help="your crop-price CSV (default: data/raw/crop_prices.csv)")
    ap.add_argument("--volume-cols", default="", metavar="MAP",
                    help="column mapping for the volume file, e.g. region=Province,value=Production")
    ap.add_argument("--price-cols", default="", metavar="MAP",
                    help="column mapping for the price file, e.g. crop=Item,value=Price")
    ap.add_argument("--interactive", action="store_true",
                    help="ask for the two file paths (happens automatically if data/raw is empty)")
    ap.add_argument("--out-dir", type=Path,
                    help="save processed data, figures and reports here (default: data/ and outputs/)")
    ap.add_argument("--benchmark", action="store_true", help="also run the speed benchmark")
    ap.add_argument("--luzon", action="store_true", help="only use the Luzon regions")
    args = ap.parse_args(argv)

    # if no files were given and data/raw is empty we need to ask for them
    default_files = [config.RAW_DIR / config.VOLUME_FILE, config.RAW_DIR / config.PRICE_FILE]
    defaults_exist = default_files[0].is_file() and default_files[1].is_file()
    if not args.interactive and not args.volume and not args.price and not defaults_exist:
        if sys.stdin.isatty():
            print("No datasets found in data/raw/ - please give the two files.")
            args.interactive = True
        else:
            ap.error(
                "no datasets supplied. Either pass --volume FILE --price FILE, or save them as "
                f"data/raw/{config.VOLUME_FILE} and data/raw/{config.PRICE_FILE}")
    if args.interactive:
        args.volume = ask_for_path("crop VOLUME")
        args.price = ask_for_path("crop PRICE")
    if bool(args.volume) != bool(args.price):
        ap.error("give both --volume and --price (or neither)")

    if args.out_dir:
        processed = args.out_dir / "processed"
        figures = args.out_dir / "figures"
        reports = args.out_dir / "reports"
    else:
        processed, figures, reports = config.PROCESSED_DIR, config.FIGURES_DIR, config.REPORTS_DIR
    setup_logging(reports / "pipeline.log")

    try:
        run(config.RAW_DIR, processed, figures, reports, benchmark=args.benchmark,
            volume_path=args.volume, price_path=args.price,
            volume_cols=acquisition.parse_column_map(args.volume_cols),
            price_cols=acquisition.parse_column_map(args.price_cols),
            regions=config.LUZON_REGIONS if args.luzon else None)
    except Exception as exc:
        logger.exception("Pipeline failed")
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
