-- custom test: returns rows only if something is wrong
select * from {{ ref('stg_daily_sales') }} where units_sold < 0
