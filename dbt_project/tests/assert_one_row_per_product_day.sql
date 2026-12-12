select sale_date, asin, count(*) c from {{ ref('stg_daily_sales') }} group by 1,2 having c > 1
