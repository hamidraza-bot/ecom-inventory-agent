-- Latest stock, velocities and 30-day economics per product.
-- Risk / ROP / quantities are computed in Python (tested, config-driven).
with ref_date as (select max(sale_date) as as_of from {{ ref('stg_daily_sales') }}),
vel as (
  select asin,
    avg(units_sold) filter (where sale_date > as_of - 7)  as velocity_7d,   -- avg over days WITH data
    avg(units_sold) filter (where sale_date > as_of - 30) as velocity_30d
  from {{ ref('stg_daily_sales') }}, ref_date group by asin),
econ as (
  select asin,
    sum(revenue) as revenue_30d,
    sum(units_sold) as units_sold_30d,
    sum(coalesce(ad_spend, 0)) as ad_spend_30d,
    sum(contribution_margin) as contribution_margin_30d,
    case when sum(ad_sales) > 0 then sum(ad_spend) / sum(ad_sales) * 100 end as acos_30d,
    case when sum(revenue) > 0 then sum(ad_spend) / sum(revenue) * 100 end as tacos_30d
  from {{ ref('mart_daily_product_performance') }}, ref_date
  where sale_date > as_of - 30
  group by asin),
latest as (
  select * from {{ ref('stg_inventory_snapshots') }}
  qualify row_number() over (partition by asin order by snapshot_date desc) = 1)
select p.asin, p.sku, p.title, p.supplier, p.price, p.cogs, p.lead_time_days,
       l.snapshot_date as as_of, l.units_on_hand, l.units_inbound,
       v.velocity_7d, v.velocity_30d,
       e.revenue_30d, e.units_sold_30d, e.ad_spend_30d,
       e.contribution_margin_30d, e.acos_30d, e.tacos_30d
from {{ ref('stg_products') }} p
join latest l using (asin)
join vel v using (asin)
left join econ e using (asin)
