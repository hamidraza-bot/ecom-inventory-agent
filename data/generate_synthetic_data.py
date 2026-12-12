"""Seeded synthetic data generator. Simulates Amazon seller ops; NOT real data.
Spec said 25 products but 20+5+3+2 scenarios = 30, so we generate 30 (scenario counts win).
Dirty-data products are healthy underneath: after cleaning they must NOT be flagged."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

SEED, DAYS, START = 42, 90, pd.Timestamp("2026-09-01")
OUT = Path(__file__).parent / "raw"
SUPPLIERS = ["Shenzhen Goods Co", "Yiwu Trading", "Ningbo Supply", "Dongguan Makers"]
SPIKE_DAYS = [30, 55, 75]  # demand spikes (x2)
WEEKDAY = [0.9, 0.95, 1.0, 1.0, 1.1, 1.15, 0.9]
TITLES = [
    "Insulated Steel Water Bottle 1L", "Wireless Noise-Cancelling Earbuds",
    "Ergonomic Memory Foam Pillow", "LED Strip Lights 5m RGB", "Non-Stick Frying Pan 28cm",
    "Yoga Mat Pro 6mm Anti-Slip", "USB-C Fast Charger 65W", "Ceramic Dinnerware Set 16-Piece",
    "Portable Mini Blender USB", "Cotton Bath Towels Set of 4", "Smart Watch Fitness Tracker",
    "Adjustable Laptop Stand Aluminium", "Air Fryer XL 5.5L Digital", "Scented Soy Candle Gift Set",
    "Resistance Bands Set of 5", "Electric Toothbrush Sonic", "Travel Backpack Water-Resistant",
    "Cast Iron Skillet 26cm", "Humidifier Cool Mist 4L", "Wireless Mouse Ergonomic",
    "Bamboo Cutting Board Set", "Hair Dryer Ionic Salon", "Stainless Lunch Box Leak-Proof",
    "Desk Lamp LED Dimmable", "Running Shoes Lightweight", "Kitchen Knife Set 6-Piece",
    "Weighted Blanket 7kg", "Bluetooth Speaker Waterproof", "Coffee Grinder Electric Burr",
    "Storage Boxes Stackable Set of 6",
]


def main(out_dir=None, seed=SEED):
    out = Path(out_dir) if out_dir else OUT
    rng = np.random.default_rng(seed)
    scen = ["stockout"] * 20 + ["healthy"] * 5 + ["overstock"] * 3 + ["dirty_nulls_negatives", "dirty_duplicates"]
    rng.shuffle(scen)
    dates = list(pd.date_range(START, periods=DAYS, freq="D"))
    prods, sales, inv, ads, labels = [], [], [], [], []
    for i, s in enumerate(scen):
        asin = f"B0{i:04d}XYZ"
        price = round(float(rng.uniform(12, 80)), 2)
        lead = int(rng.integers(7, 31))
        base = float(rng.uniform(10, 40))
        prods.append(dict(asin=asin, sku=f"SKU-{i:03d}", title=TITLES[i % len(TITLES)], price=price,
                          cogs=round(price * rng.uniform(0.25, 0.45), 2), lead_time_days=lead,
                          supplier=SUPPLIERS[i % 4]))
        units = []
        for d, dt in enumerate(dates):
            lam = base * WEEKDAY[dt.weekday()] * (2 if d in SPIKE_DAYS else 1)
            units.append(int(rng.poisson(lam)))
        if s == "stockout":
            doc, risk_expected = rng.uniform(0.2, 0.9) * lead, True
        elif s in ("healthy",) or s.startswith("dirty"):
            doc, risk_expected = lead + rng.uniform(30, 50), False
        else:
            doc, risk_expected = rng.uniform(120, 200), False
        final_oh = int(round(doc * base))
        oh, series = final_oh, []
        for d in range(DAYS - 1, -1, -1):  # walk backwards so stock is consistent with sales
            series.append(oh)
            oh += units[d]
        series = series[::-1]
        for d, dt in enumerate(dates):
            sales.append(dict(date=dt.date(), asin=asin, units_sold=units[d],
                              revenue=round(units[d] * price, 2)))
            inv.append(dict(date=dt.date(), asin=asin, units_on_hand=series[d], units_inbound=0))
            sp = round(float(rng.uniform(0.02, 0.08)) * units[d] * price, 2)
            ads.append(dict(date=dt.date(), asin=asin, spend=sp, ad_sales=round(sp * rng.uniform(2, 6), 2)))
        labels.append(dict(asin=asin, scenario=s, should_flag=risk_expected))
    sales = pd.DataFrame(sales)
    # inject dirt
    nn = labels[[x["scenario"] for x in labels].index("dirty_nulls_negatives")]["asin"]
    idx = sales.index[sales.asin == nn]
    sales["units_sold"] = sales["units_sold"].astype("Float64")
    sales.loc[rng.choice(idx, 5, replace=False), "units_sold"] = pd.NA
    sales.loc[rng.choice(idx, 3, replace=False), "units_sold"] = -4
    dd = labels[[x["scenario"] for x in labels].index("dirty_duplicates")]["asin"]
    sales = pd.concat([sales, sales[sales.asin == dd].sample(10, random_state=seed)], ignore_index=True)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(prods).to_csv(out / "products.csv", index=False)
    sales.to_csv(out / "daily_sales.csv", index=False)
    pd.DataFrame(inv).to_csv(out / "inventory_snapshots.csv", index=False)
    pd.DataFrame(ads).to_csv(out / "ad_spend.csv", index=False)
    (out / "labels.json").write_text(json.dumps(labels, indent=1))
    print(f"wrote {len(prods)} products, {len(sales)} sales rows -> {out}")
    return {"products": len(prods), "sales_rows": len(sales), "out_dir": str(out)}


if __name__ == "__main__":
    main()
