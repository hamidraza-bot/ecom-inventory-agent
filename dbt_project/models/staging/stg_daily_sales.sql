select cast(date as date) as sale_date, asin, cast(units_sold as int) as units_sold, cast(revenue as double) as revenue
from read_csv_auto('{{ var("raw_dir") }}/daily_sales.csv')
where units_sold is not null and units_sold >= 0          -- drop null / negative (impossible) values
qualify row_number() over (partition by date, asin order by revenue desc) = 1   -- dedupe
