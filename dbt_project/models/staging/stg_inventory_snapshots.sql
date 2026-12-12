select cast(date as date) as snapshot_date, asin, cast(units_on_hand as int) as units_on_hand,
       cast(units_inbound as int) as units_inbound
from read_csv_auto('{{ var("raw_dir") }}/inventory_snapshots.csv')
where units_on_hand >= 0
qualify row_number() over (partition by date, asin order by units_on_hand desc) = 1
