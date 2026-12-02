"""Chart inputs come only from stored successful instalments, not a generated NAV curve."""
from collections import defaultdict

def series(snapshot,fund_code):
    ids={s['id'] for s in snapshot['sips'] if s['fund_code']==fund_code}
    amounts=defaultdict(int)
    for row in snapshot.get('instalments',[]):
        if row['sip_id'] in ids:
            amounts[row['scheduled_date']]+=row['amount_paise'] if row['status']=='successful' else 0
    total=0;points=[]
    for day,amount in sorted(amounts.items()):
        total+=amount;points.append({'date':day,'total_paise':total})
    return points
