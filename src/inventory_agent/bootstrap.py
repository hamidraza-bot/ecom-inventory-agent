"""One-command demo bootstrap: synthetic data + warehouse, no manual steps.

dbt is the canonical warehouse builder (``make dbt`` / ``--dbt``). For hosted
demos (Streamlit Cloud) and fresh clones, a DuckDB SQL fallback builds the
exact same staging views and marts in seconds, so the dashboard works on
first load instead of crashing on a missing warehouse file.
"""
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb

from .pipeline import ROOT, default_db_path

RAW_FILES = ("products.csv", "daily_sales.csv", "inventory_snapshots.csv",
             "ad_spend.csv", "labels.json")


def raw_dir() -> Path:
    return Path(os.getenv("INVENTORY_DATA_DIR") or ROOT / "data" / "raw")


def ensure_synthetic_data(force: bool = False, out_dir=None) -> Path:
    out = Path(out_dir) if out_dir else raw_dir()
    if not force and all((out / name).exists() for name in RAW_FILES):
        return out
    generator_path = ROOT / "data" / "generate_synthetic_data.py"
    spec = importlib.util.spec_from_file_location("generate_synthetic_data", generator_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main(out_dir=out)
    return out


def warehouse_ready(db_path=None) -> bool:
    path = Path(db_path) if db_path else default_db_path()
    if not path.exists():
        return False
    try:
        con = duckdb.connect(str(path), read_only=True)
        try:
            tables = {r[0] for r in con.execute(
                "select table_name from information_schema.tables").fetchall()}
            if not {"mart_inventory_status", "mart_daily_product_performance"} <= tables:
                return False
            count = con.execute("select count(*) from mart_inventory_status").fetchone()[0]
            return count > 0
        finally:
            con.close()
    except Exception:
        return False


def build_warehouse_sql(db_path=None, data_dir=None, fee_rate: float = 0.15) -> Path:
    """Build staging views + marts directly in DuckDB (mirrors the dbt models)."""
    path = Path(db_path) if db_path else default_db_path()
    raw = Path(data_dir) if data_dir else raw_dir()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    try:
        con.execute(f"""
        create or replace view stg_products as
          select asin, sku, title, cast(price as double) as price, cast(cogs as double) as cogs,
                 cast(lead_time_days as int) as lead_time_days, supplier
          from read_csv_auto('{raw}/products.csv')
          where price > 0 and lead_time_days > 0;
        create or replace view stg_daily_sales as
          select cast(date as date) as sale_date, asin, cast(units_sold as int) as units_sold,
                 cast(revenue as double) as revenue
          from read_csv_auto('{raw}/daily_sales.csv')
          where units_sold is not null and units_sold >= 0
          qualify row_number() over (partition by date, asin order by revenue desc) = 1;
        create or replace view stg_inventory_snapshots as
          select cast(date as date) as snapshot_date, asin,
                 cast(units_on_hand as int) as units_on_hand,
                 cast(units_inbound as int) as units_inbound
          from read_csv_auto('{raw}/inventory_snapshots.csv')
          where units_on_hand >= 0
          qualify row_number() over (partition by date, asin order by units_on_hand desc) = 1;
        create or replace view stg_ad_spend as
          select cast(date as date) as spend_date, asin, cast(spend as double) as ad_spend,
                 cast(ad_sales as double) as ad_sales
          from read_csv_auto('{raw}/ad_spend.csv')
          where spend >= 0
          qualify row_number() over (partition by date, asin order by spend desc) = 1;
        create or replace table mart_daily_product_performance as
          select s.sale_date, s.asin, s.units_sold, s.revenue,
                 s.units_sold * p.cogs as cogs_total,
                 s.revenue * {fee_rate} as fees,
                 a.ad_spend, a.ad_sales,
                 s.revenue - s.units_sold * p.cogs - s.revenue * {fee_rate}
                   - coalesce(a.ad_spend, 0) as contribution_margin,
                 case when a.ad_sales > 0 then a.ad_spend / a.ad_sales * 100 end as acos,
                 case when s.revenue > 0 then a.ad_spend / s.revenue * 100 end as tacos
          from stg_daily_sales s
          join stg_products p using (asin)
          left join stg_ad_spend a on a.asin = s.asin and a.spend_date = s.sale_date;
        create or replace table mart_inventory_status as
          with ref_date as (select max(sale_date) as as_of from stg_daily_sales),
          vel as (
            select asin,
              avg(units_sold) filter (where sale_date > as_of - 7) as velocity_7d,
              avg(units_sold) filter (where sale_date > as_of - 30) as velocity_30d
            from stg_daily_sales, ref_date group by asin),
          econ as (
            select asin, sum(revenue) as revenue_30d, sum(units_sold) as units_sold_30d,
                   sum(coalesce(ad_spend, 0)) as ad_spend_30d,
                   sum(contribution_margin) as contribution_margin_30d,
                   case when sum(ad_sales) > 0 then sum(ad_spend) / sum(ad_sales) * 100 end as acos_30d,
                   case when sum(revenue) > 0 then sum(ad_spend) / sum(revenue) * 100 end as tacos_30d
            from mart_daily_product_performance, ref_date
            where sale_date > as_of - 30 group by asin),
          latest as (
            select * from stg_inventory_snapshots
            qualify row_number() over (partition by asin order by snapshot_date desc) = 1)
          select p.asin, p.sku, p.title, p.supplier, p.price, p.cogs, p.lead_time_days,
                 l.snapshot_date as as_of, l.units_on_hand, l.units_inbound,
                 v.velocity_7d, v.velocity_30d,
                 e.revenue_30d, e.units_sold_30d, e.ad_spend_30d,
                 e.contribution_margin_30d, e.acos_30d, e.tacos_30d
          from stg_products p
          join latest l using (asin)
          join vel v using (asin)
          left join econ e using (asin);
        """)
    finally:
        con.close()
    return path


def build_warehouse_dbt() -> Path:
    """Canonical build via dbt (models + data tests)."""
    dbt = shutil.which("dbt") or str(Path(sys.executable).parent / "dbt")
    result = subprocess.run([dbt, "build", "--profiles-dir", "."],
                            cwd=ROOT / "dbt_project", check=False)
    if result.returncode != 0:
        raise RuntimeError("dbt build failed; see output above")
    return default_db_path()


def ensure_demo_ready(force_data: bool = False, force_build: bool = False,
                      prefer_dbt: bool = False) -> Path:
    """Guarantee data + warehouse exist; returns the warehouse path."""
    ensure_synthetic_data(force=force_data)
    if prefer_dbt:
        return build_warehouse_dbt()
    if force_build or not warehouse_ready():
        try:
            return build_warehouse_sql()
        except Exception:
            # Read-only deploy filesystem: fall back to a temp warehouse.
            fallback = Path("/tmp/ecom-inventory-agent/warehouse.duckdb")
            os.environ["INVENTORY_WAREHOUSE_PATH"] = str(fallback)
            return build_warehouse_sql(db_path=fallback)
    return default_db_path()
