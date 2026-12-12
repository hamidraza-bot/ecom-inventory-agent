-- STAGING = clean 1:1 copies of raw tables (types, dedupe, drop impossible values). No business logic.
select asin, sku, title, cast(price as double) as price, cast(cogs as double) as cogs,
       cast(lead_time_days as int) as lead_time_days, supplier
from read_csv_auto('{{ var("raw_dir") }}/products.csv')
where price > 0 and lead_time_days > 0
