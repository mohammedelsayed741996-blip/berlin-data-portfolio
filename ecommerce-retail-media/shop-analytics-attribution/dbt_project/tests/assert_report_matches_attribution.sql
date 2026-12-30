select r.net, a.net as attribution_net
from (select sum(revenue_linear) as net from {{ ref('rpt_channel_daily') }}) as r
cross join (select sum(revenue_net_kept) as net from {{ ref('fct_attribution') }} where model = 'linear') as a
where abs(r.net - a.net) > 0.01
