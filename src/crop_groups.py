# crop_groups.py
# merges varieties of the same fruit (config.CROP_GROUPS) into one crop.
import numpy as np
import pandas as pd

from src import config


def merge_crop_groups(df, groups=None):
    """Combine varieties into one crop for every region and month.

    volume = sum of the varieties; price = average of the varieties weighted by volume
    (plain average if the volumes add up to 0). Crops not in any group are unchanged.
    """
    groups = config.CROP_GROUPS if groups is None else groups
    if not groups:
        return df
    lookup = {crop: name for name, crops in groups.items() for crop in crops}
    d = df.copy()
    d["crop"] = d["crop"].map(lambda c: lookup.get(c, c))

    vol, price = config.VOLUME_COL, config.PRICE_COL
    d["_pv"] = d[price] * d[vol]
    keys = config.KEY_COLS
    g = d.groupby(keys, as_index=False)
    out = g.agg(**{vol: (vol, "sum"), "_pv": ("_pv", "sum"), "_plain": (price, "mean")})
    out[price] = np.where(out[vol] > 0, out["_pv"] / out[vol].where(out[vol] > 0), out["_plain"])
    return out[keys + [vol, price]].sort_values(keys).reset_index(drop=True)
