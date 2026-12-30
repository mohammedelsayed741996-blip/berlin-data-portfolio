select order_id, model, sum(weight) as total
from {{ ref('fct_attribution') }}
group by order_id, model
having abs(sum(weight) - 1) > 0.000001
