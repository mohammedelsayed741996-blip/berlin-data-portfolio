select s.session_key
from {{ ref('int_sessions') }} as s
inner join {{ ref('payment_referrers') }} as r on r.source = s.source
