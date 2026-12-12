select cast(date as date) as spend_date, asin, cast(spend as double) as ad_spend, cast(ad_sales as double) as ad_sales
from read_csv_auto('{{ var("raw_dir") }}/ad_spend.csv')
where spend >= 0
qualify row_number() over (partition by date, asin order by spend desc) = 1
