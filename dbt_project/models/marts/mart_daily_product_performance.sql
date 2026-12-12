-- MARTS = business-ready tables (joins + metrics) that Python / dashboards read.
select s.sale_date, s.asin, s.units_sold, s.revenue,
       s.units_sold * p.cogs as cogs_total,
       s.revenue * {{ var("fee_rate") }} as fees,   -- assumed referral fee; returns = 0 (no data)
       a.ad_spend, a.ad_sales,
       s.revenue - s.units_sold * p.cogs - s.revenue * {{ var("fee_rate") }} - coalesce(a.ad_spend, 0) as contribution_margin,
       case when a.ad_sales > 0 then a.ad_spend / a.ad_sales * 100 end as acos,
       case when s.revenue > 0 then a.ad_spend / s.revenue * 100 end as tacos
from {{ ref('stg_daily_sales') }} s
join {{ ref('stg_products') }} p using (asin)
left join {{ ref('stg_ad_spend') }} a on a.asin = s.asin and a.spend_date = s.sale_date
