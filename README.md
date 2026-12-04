# Final-Project_Group-7

# A Comprehensive Analysis Linking Regional Fruit Crop Volume to Agricultural Price Index Changes in the Philippines from 2020-2026

## Problem and Questions

### Problem

When food prices rise, consumers usually can't tell why. It could be a poor harvest in their region, a nationwide supply shortage, or something else. Price data and harvest data are published separately, and harvest data is split by region and crop, so it is hard to connect the two.

This project combines regional crop volume data with farmgate price data and lets users filter by crop and region. The resulting patterns help consumers understand price changes, plan their budgets, anticipate price hikes, and check whether the same crop is priced differently in other regions.

### Questions

| # | Question |
|---|----------|
| Q1 | How do changes in regional crop harvest volume relate to changes in agricultural prices for the same fruit crop and region over time? | 
| Q2 | Which region has the highest volume but still a high price increase, and what does it mean for consumers? | 
| Q3 | Which fruit crops and regions have the largest price increases, and how does it relate to lower harvest volume? | 

---

## Members

| Name | Main responsibilities |
|------|-----------------------|
| Theo Elijah Emaas | Integration, Analysis, Data Quality Test |
| Lindsay Nicole Maldia | Config, Acquisition |
| Jewel Haven Manansala | Cleaning, Readme |
| Reiyonah Jashea Raynes | Validation |
| Francesca Ysabelle Rivera | Visualization, Requirements |

---

## Repository URL and Final Commit

- Repository URL: https://github.com/reiyonahraynes/Final-Project_Group-7
- Final Commit: ba226a3ae2f98c602d9b829dbe58dbc6eba9c6d9


---

## Folder Structure

```
.
├── src/
│   ├── config.py          
│   ├── acquisition.py     
│   ├── validation.py      
│   ├── cleaning.py        
│   ├── integration.py     
│   ├── crop_groups.py     
│   ├── analysis.py        
│   ├── visualization.py   
│   └── run_pipeline.py    
├── Test/
│   └── data_quality test.py  
├── data/
│   ├── raw/               
│   └── processed/         
├── outputs/
│   ├── figures/           
│   └── reports/           
├── requirements.txt
└── README.md
```

---

## Python and Dependency Versions

Requires **Python 3.12** or newer

All versions are pinned in `requirements.txt`.

---

## Data Access

The datasets came from the Philippine Statistics Authority (PSA): `volume crops.csv` (crop production volume) and `Fruits Farmgate Prices by Commodity, by Region and Province, Monthly, 2010-2026.csv` (farmgate prices). The data is publicly available. Save them in `data/raw/` as `crop_volume.csv` and `crop_prices.csv`, or pass their paths when running the program. Only data from 2020 to 2026 is used.

---

## Setup, Execution and Test Steps

**Setup**

```
git clone https://github.com/reiyonahraynes/Final-Project_Group-7.git
cd Final-Project_Group-7
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

On macOS/Linux, use `source venv/bin/activate` instead of `venv\Scripts\activate`.

**Run**

```
python -m src.run_pipeline
python -m src.run_pipeline --volume my_volume.csv --price my_prices.csv
python -m src.run_pipeline --luzon
python -m src.run_pipeline --benchmark
```

**Test**

```
pytest "Test/data_quality test.py" -v
```

---
## Output Locations
- `data/processed/` - cleaned volume and price tables, `merged.csv`, `analysis_ready.csv`, `raw_manifest.json`
- `outputs/figures/` - `fig1_volume_vs_price.png`, `fig2_seasonal_price_index.png`, `fig3_regional_value.png`, `fig4_correlation_by_crop.png`
- `outputs/reports/` - `findings.md`, result tables (`analysis_Q1_crop.csv`, `analysis_Q1_region.csv`, `analysis_Q2.csv` to `analysis_Q5.csv`), cleaning reports (`cleaning_steps_*.csv`, `cleaning_evidence_*.csv`), merge reports (`merge_report.csv`, `unmatched_records.csv`) and `pipeline.log`

---
## Limitations

This utilizes dataset parameters exclusively restricted to food items sourced from the Philippine Statistics Authority (PSA) covering the years 2020 to 2026. Additionally, non-food commodities and data points outside this six-year window are excluded from the analysis.

---
## AI Disclosure

AI was used as a guide and for debugging. Each member reviewed, ran, and tested their own code, and the group is responsible for all submitted work.
