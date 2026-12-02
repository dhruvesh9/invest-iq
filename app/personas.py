"""Fictional Indian investor fixtures, never interview evidence or real people."""
from collections import defaultdict
from datetime import date
from decimal import Decimal,ROUND_HALF_UP
import json
import secrets
import uuid

# Net monthly income and essential expenses are scenario inputs, not population estimates.
ROWS=[
 ('Asha Verma','Woman',22,'Lucknow','Uttar Pradesh','Retail associate',20000,14500,1000,4,'Build savings for a vocational course','Lives with family and contributes to household expenses'),
 ('Imran Shaikh','Man',24,'Pune','Maharashtra','Electrical technician',28000,20500,2000,7,'Save for professional certification','Shares rent and supports a parent'),
 ('Kavya Menon','Woman',25,'Kochi','Kerala','Staff nurse',38000,26500,3500,11,'Save toward postgraduate study','Has regular transport and family commitments'),
 ('Arjun Das','Man',23,'Kolkata','West Bengal','Freelance illustrator',45000,31000,5000,9,'Build a studio equipment fund','Income varies; a recent client payment arrived late'),
 ('Harpreet Kaur','Woman',27,'Ludhiana','Punjab','School teacher',55000,34500,8000,14,'Save toward a first home','Shares household costs and helps with a sibling’s education'),
 ('Neel Shah','Non-binary',26,'Ahmedabad','Gujarat','Product designer',75000,43000,12000,6,'Save for further education','Rents independently and pays for professional courses'),
 ('Priya Nair','Woman',28,'Bengaluru','Karnataka','Software engineer',110000,62000,20000,16,'Save toward a home deposit','Pays rent and supports parents in another city'),
 ('Vikram Rao','Man',29,'Hyderabad','Telangana','Chartered accountant',145000,78500,30000,10,'Build long-term savings','Shares household expenses with a partner'),
 ('Zoya Khan','Woman',30,'New Delhi','Delhi','Independent consultant',190000,102000,45000,18,'Fund a future business venture','Monthly receipts vary; keeps business costs separate'),
 ('Siddharth Iyer','Man',28,'Chennai','Tamil Nadu','Engineering manager',240000,119000,60000,12,'Build long-term family savings','Pays a housing loan and supports a parent'),
 ('Ananya Sen','Woman',29,'Mumbai','Maharashtra','Specialist medical practitioner',320000,156000,80000,8,'Save toward a clinic expansion','Keeps professional and personal expenses separate'),
 ('Rohan Mehta','Man',30,'Jaipur','Rajasthan','Business owner',450000,180000,100000,20,'Build long-term savings beyond the business','Income varies; stated income is a monthly planning average'),
]

def fixtures():
    keys=['name','gender','age','city','state','occupation','income_rupees','expenses_rupees','sip_rupees','months','goal','household_context']
    return [dict(zip(keys,row),country='India',id='inv_'+uuid.uuid5(uuid.NAMESPACE_URL,'invest-iq/persona/'+row[0]).hex,data_origin='Fictional scenario; not a real person, survey result or investment recommendation') for row in ROWS]

def seed(con):
    con.executemany('INSERT INTO investor_personas(id,payload) VALUES (?,?) ON CONFLICT DO NOTHING',[(p['id'],json.dumps(p,ensure_ascii=False)) for p in fixtures()])

def choose(con):
    rows=con.execute('SELECT payload FROM investor_personas ORDER BY id').fetchall()
    if not rows:raise ValueError('Investor profiles are being prepared. Please try again shortly.')
    return json.loads(secrets.choice(rows)['payload'])

def populate(con,uid,persona):
    """Create a consistent ledger and holdings from explicit scenario inputs."""
    from .db import AS_OF
    p=persona;amount=p['sip_rupees'];count=1 if amount<3000 else 2 if amount<10000 else 3 if amount<50000 else 4
    weights={1:[1],2:[.6,.4],3:[.5,.3,.2],4:[.4,.3,.2,.1]}[count]
    parts=[int(amount*w/500)*500 for w in weights];parts[-1]+=amount-sum(parts)
    # Explicit account fixtures, not a recommendation or demographic-based allocation.
    codes=['120716','118987','118989','147622'][:count];end=date.fromisoformat(AS_OF);last=end.year*12+end.month-1;first=last-p['months']+1
    y,m=divmod(first,12);first_date=date(y,m+1,5).isoformat();history=[];sips=[];totals=defaultdict(int)
    for i,(code,part) in enumerate(zip(codes,parts)):
        sid='sip_'+uuid.uuid4().hex;day=[5,10,15,20][i];last_status='failed' if p['name']=='Arjun Das' and i==0 else 'successful'
        ny,nm=divmod(last+1,12);sips.append((sid,uid,code,part*100,day,date(ny,nm+1,day).isoformat(),'active',last_status))
        for offset in range(p['months']):
            hy,hm=divmod(first+offset,12);scheduled=date(hy,hm+1,day).isoformat();status='successful'
            if p['name']=='Arjun Das' and i==0 and offset==p['months']-1:status='failed'
            if p['name']=='Kavya Menon' and i==0 and offset in (4,5):status='missed'
            history.append(('pay_'+uuid.uuid4().hex,sid,scheduled,status,part*100,p['data_origin']))
            if status=='successful':totals[code]+=part*100
    con.executemany('INSERT INTO sips VALUES (?,?,?,?,?,?,?,?)',sips)
    con.executemany('INSERT INTO sip_instalments VALUES (?,?,?,?,?,?)',history)
    holdings=[]
    for i,code in enumerate(codes):
        nav=Decimal(con.execute('SELECT nav FROM funds WHERE code=?',(code,)).fetchone()[0]);cost=totals[code]
        # Average purchase price is an explicit scenario assumption; never a NAV-history claim.
        factor=Decimal(['1.028','0.991','1.043','0.965'][(p['months']+i)%4]);average=nav*factor
        units=(Decimal(cost)/100/average).quantize(Decimal('.000001'),rounding=ROUND_HALF_UP)
        holdings.append((uid,code,str(units),cost))
    con.executemany('INSERT INTO holdings VALUES (?,?,?,?)',holdings)
    con.execute('INSERT INTO demo_investor_context VALUES (?,?,?,?)',(uid,p['age'],first_date,p['data_origin']))
    con.execute('INSERT INTO investor_backgrounds VALUES (?,?)',(uid,json.dumps(p,ensure_ascii=False)))
