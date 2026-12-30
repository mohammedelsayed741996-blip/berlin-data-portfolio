-- Every model has to hand out exactly the revenue of the shop database.
select a.model, a.net, s.net as shop_net
from (select model, sum(revenue_net) as net, sum(revenue_net_kept) as kept from {{ ref('fct_attribution') }} group by model) as a
cross join (select sum(revenue_net) as net, sum(revenue_net_kept) as kept from {{ ref('stg_shop__orders') }}) as s
where abs(a.net - s.net) > 0.01 or abs(a.kept - s.kept) > 0.01
