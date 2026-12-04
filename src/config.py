# config.py
# settings for the whole project: folders, column names and label spellings.
# if you use different data you mostly only need to change things in here.
from pathlib import Path

# ---------------- folders
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
FIGURES_DIR = ROOT / "outputs" / "figures"
REPORTS_DIR = ROOT / "outputs" / "reports"

VOLUME_FILE = "crop_volume.csv"
PRICE_FILE = "crop_prices.csv"
MANIFEST_FILE = "raw_manifest.json"

# these strings count as missing when we read the csv files
NA_VALUES = ["", "..", "...", "NA", "N/A", "n/a", "NaN", "nan", "null", "NULL", "None", "-", "--"]

# ---------------- columns we expect in the raw files
# column name -> what kind it is ("text", "numeric" or "date")
VOLUME_RAW_SCHEMA = {
    "Region": "text",
    "Crop": "text",
    "Period": "date",
    "Volume_MT": "numeric",
}
PRICE_RAW_SCHEMA = {
    "region_name": "text",
    "commodity": "text",
    "month": "date",
    "farmgate_price_php_kg": "numeric",
}

# at least this share of the values in a numeric/date column must be readable
MIN_VALID_SHARE = 0.80

# ---------------- names we use after loading
VOLUME_RENAME = {"Region": "region", "Crop": "crop", "Period": "date", "Volume_MT": "volume_mt"}
PRICE_RENAME = {
    "region_name": "region",
    "commodity": "crop",
    "month": "date",
    "farmgate_price_php_kg": "price_php_kg",
}
KEY_COLS = ["region", "crop", "date"]
VOLUME_COL = "volume_mt"
PRICE_COL = "price_php_kg"

# date formats we try, in this order (explicit formats so day/month don't get mixed up)
DATE_FORMATS = ["%Y-%m-%d", "%Y-%m", "%b %Y", "%B %Y", "%m/%Y"]

# ---------------- spellings
# proper name -> other ways it is written in the files.
# capital letters, spaces and punctuation are ignored when matching, so no need to list those.
REGION_VARIANTS = {
    "NCR": ["national capital region", "national capital region ncr", "metro manila"],
    "CAR": ["cordillera administrative region", "cordillera administrative region car", "cordillera"],
    "MIMAROPA": ["mimaropa region", "region iv-b", "region iv-b mimaropa"],
    "Bicol Region": ["region v", "region v bicol region", "region v - bicol region", "bicol"],
    "Negros Island Region": ["negros island region nir", "nir"],
    "Eastern Visayas": ["region viii", "region viii eastern visayas"],
    "Zamboanga Peninsula": ["region ix", "region ix zamboanga peninsula"],
    "SOCCSKSARGEN": ["region xii", "region xii soccsksargen"],
    "Caraga": ["region xiii", "region xiii caraga"],
    "CALABARZON": ["region iv-a", "region iv-a (calabarzon)", "region 4a"],
    "Central Luzon": ["region iii", "region iii - central luzon"],
    "Western Visayas": ["region vi", "region vi - western visayas"],
    "Central Visayas": ["region vii", "region vii - central visayas"],
    "Northern Mindanao": ["region x", "region x - northern mindanao"],
    "Davao Region": ["region xi", "region xi - davao region", "davao"],
    "Cagayan Valley": ["region ii", "region ii - cagayan valley"],
    "Ilocos Region": ["region i", "region i - ilocos region", "ilocos"],
    "BARMM": ["bangsamoro autonomous region in muslim mindanao"],
}
CROP_VARIANTS = {
    "Rice": ["palay", "rice (regular milled)"],
    "Corn": ["maize", "corn grain"],
    "Tomato": ["tomatoes"],
    "Onion": ["onions", "red onion"],
    "Cabbage": ["cabbages"],
    "Banana": ["bananas", "saging"],
    "Garlic": ["garlic (native)"],
    # fruit names: price file spelling -> volume file spelling
    "Atis": ["atis sugarapple"],
    "Banana Bungulan": ["banana bungulan green"],
    "Banana Cavendish": ["banana cavendish green"],
    "Banana Lakatan": ["banana lakatan green"],
    "Banana Latundan": ["banana latundan green"],
    "Banana Saba": ["banana saba green"],
    "Banana Others": ["banana other variety"],
    "Chico": ["chico sapota"],
    "Guava, Guapple": ["guapple"],
    "Guyabano": ["guayabano soursop"],
    "Melon (Honey-dew)": ["honeydew melon"],
    "Melon (Muskmelon)": ["muskmelon"],
    "Mandarin": ["mandarin ladu", "mandarin szinkom"],  # two varieties -> averaged in cleaning
    "Mango Carabao": ["mango carabao green"],
    "Mango Indian": ["mango indian green"],
    "Mango Piko": ["mango piko green"],
    "Mango Others": ["mango other variety"],
    "Papaya, Hawaiian": ["papaya hawaiian"],
    "Papaya, Native": ["papaya native"],
    "Papaya, Solo": ["papaya solo"],
    "Papaya": ["papaya sinta"],
    "Pineapple": ["pineapple formosa", "pineapple hawaiian", "pineapple native"],  # averaged in cleaning
    "Santol": ["santol native"],
    "Sineguelas": ["siniguelas jamaica plum"],
    "Tamarind Fruit": ["tamarind"],
}

# ---------------- analysis settings
ANOMALY_Z_THRESHOLD = 2.5
RANDOM_SEED = 42

# regions
LUZON_REGIONS = ["NCR", "CAR", "Ilocos Region", "Cagayan Valley", "Central Luzon",
                 "CALABARZON", "MIMAROPA", "Bicol Region"]

# crops to leave out of the analysis and figures (exact names after cleaning; empty list = keep all)

# varieties to merge into one fruit: new name -> crop names after cleaning
# volumes are added up, prices are averaged weighted by volume
CROP_GROUPS = {
    "Banana": ["Banana Bungulan", "Banana Cavendish", "Banana Lakatan", "Banana Latundan",
               "Banana Saba", "Banana Others"],
    "Mango": ["Mango Carabao", "Mango Indian", "Mango Piko", "Mango Others"],
    "Papaya": ["Papaya", "Papaya, Hawaiian", "Papaya, Native", "Papaya, Solo"],
    "Guava": ["Guava", "Guava, Guapple"],
    "Melon": ["Melon (Honey-dew)", "Melon (Muskmelon)", "Golden Melon"],
    "Grapes": ["Grapes, green", "Grapes, red"],
}

# crops left out of the analysis and figures (exact cleaned names; [] = keep all)
EXCLUDE_CROPS = ['Anonas', 'Aratelis (Manzanita)', 'Balimbing', 'Canistel', 'Camatchili', 'Duhat', 'Karamay', 'Marang']

START_YEAR = 2020
END_YEAR = 2026
