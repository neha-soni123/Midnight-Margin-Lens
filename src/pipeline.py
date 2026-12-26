"""Clean, answer the 12 questions, test the experiment, forecast. Run: python src/pipeline.py"""
import json, duckdb, numpy as np, pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
import os; os.makedirs('data/processed',exist_ok=True)
R,P,O='data/raw/','data/processed/','reports/'
L=pd.Timestamp('2026-09-28')
C=json.load(open(R+'cost_sheet.json'))
raw=pd.read_csv(R+'orders.csv')
stores=pd.read_csv(R+'stores.csv'); ex=pd.read_csv(R+'experiment_assignment.csv')
rider=pd.read_csv(R+'cost_rider_by_hour.csv')

# Cleaning
d=raw.copy(); utc=d.created_at.str.endswith('Z')
t=pd.to_datetime(d.created_at.str.replace('T',' ').str.rstrip('Z'))
d['ts']=t+pd.to_timedelta(np.where(utc,330,0),unit='m')
m={'bombay':'Mumbai','mumbai':'Mumbai','bengaluru':'Bengaluru','bangalore':'Bengaluru','blr':'Bengaluru','gurgaon':'Gurugram','gurugram':'Gurugram','hyd':'Hyderabad','hyderabad':'Hyderabad'}
city=d.city.str.strip().str.lower().map(m); assert city.notna().all()
fixed=int((city!=d.city).sum()); d['city']=city
q={'Original rows':len(d),'UTC timestamps converted to IST':int(utc.sum()),'City values corrected':fixed}
n=len(d); d=d.drop_duplicates('order_id'); q['Duplicate rows removed']=n-len(d)
n=len(d); d=d[~d.is_test]; q['Test rows removed']=n-len(d)
ref=d[d.status=='REFUNDED'].copy(); ref['oid']=ref.order_id.str.removesuffix('-R')
q['Cancelled rows removed']=int((d.status=='CANCELLED').sum())
q['Refund rows netted into orders']=len(ref)
o=d[d.status=='DELIVERED'].copy()
o['refund']=o.order_id.map(-ref.groupby('oid').gmv.sum()).fillna(0)
q['Refunds without a delivered order']=int((~ref.oid.isin(o.order_id)).sum())
q['Discount above GMV (kept, flagged)']=int((o.discount>o.gmv).sum())
q['Missing delivery minutes (delivered)']=int(o.delivered_minutes.isna().sum())
q['Final delivered orders']=len(o)

# Unit economics
o['hour']=o.ts.dt.hour; o['night']=o.hour<4; o['post']=o.ts>=L
o['date']=o.ts.dt.normalize(); o['week']=o.date-pd.to_timedelta(o.ts.dt.weekday,unit='D')
o=o.merge(rider,on='hour',how='left').merge(ex[['customer_id','experiment_group']],on='customer_id',how='left')
o['net_revenue']=C['gross_margin_on_goods']*(o.gmv-o.discount)+o.delivery_fee
o['packaging']=C['packaging_cost_per_order']
o['order_margin']=o.net_revenue-o.rider_cost_per_order-o.packaging
en=stores[stores.night_enabled]
sn=en[['store_id','city']].merge(pd.DataFrame({'date':pd.date_range(L,o.date.max())}),how='cross')
sn['store_cost']=C['night_store_cost_per_store_per_night_inr']
k=o[o.night&o.post].groupby(['store_id','date']).size()
sn=sn.join(k.rename('orders'),on=['store_id','date']).fillna({'orders':0})
q['Store-nights']=len(sn); q['Zero-order store-nights']=int((sn.orders==0).sum())
q['Night orders at non-night stores']=int((o.night&o.post&~o.store_id.isin(en.store_id)).sum())
o['store_alloc']=0.0
mask=o.night&o.post
per=o[mask].groupby(['store_id','date']).order_id.transform('size')
o.loc[mask,'store_alloc']=C['night_store_cost_per_store_per_night_inr']/per
o.to_parquet(P+'orders.parquet'); sn.to_parquet(P+'store_nights.parquet')
json.dump(q,open(P+'quality.json','w'),indent=1)

# 12 questions
con=duckdb.connect(); con.register('o',o); con.register('sn',sn); con.register('ex',ex); con.register('raw',raw)
S="CASE WHEN night THEN 'night' ELSE 'day' END AS period"
def by(x): return f"SELECT {S}, {x} FROM o WHERE post GROUP BY 1 ORDER BY 1"
cm=f"""WITH a AS (SELECT {S},COUNT(*) n,SUM(order_margin) m FROM o WHERE post GROUP BY 1)
SELECT period,m/n AS order_level,(m-CASE WHEN period='night' THEN (SELECT SUM(store_cost) FROM sn) ELSE 0 END)/n AS after_store_cost FROM a ORDER BY 1"""
Q=[('Delivered orders',"SELECT COUNT(*) orders FROM o",'Base volume for all analysis.'),
('Net GMV by city since launch',"SELECT city,SUM(gmv-refund) net_gmv FROM o WHERE post GROUP BY 1 ORDER BY 2 DESC",'Ranks cities by retained sales.'),
('Night order share %',"SELECT 100*AVG(night::INT) pct FROM o WHERE post",'Size of the night business.'),
('AOV night vs day',by('AVG(gmv) aov'),'Basket value comparison.'),
('On-time % night vs day',by('100*AVG((delivered_minutes<=promised_minutes)::INT) on_time'),'Service quality comparison.'),
('Contribution margin per order',cm,'after_store_cost is the answer; negative means loss.'),
('Worst night city',"""WITH a AS (SELECT city,COUNT(*) n,SUM(order_margin) m FROM o WHERE post AND night GROUP BY 1),
s AS (SELECT city,SUM(store_cost) c FROM sn GROUP BY 1) SELECT city,(m-c)/n margin FROM a JOIN s USING(city) ORDER BY 2""",'First row is the priority city to fix.'),
('Night repeat rate %',"SELECT 100*AVG((n>=2)::INT) pct FROM (SELECT customer_id,COUNT(*) n FROM o WHERE post AND night GROUP BY 1)",'Repeat among night buyers.'),
('Refund rate % night vs day',by('100*SUM(refund)/SUM(gmv) refund_pct'),'Revenue lost to refunds.'),
('Duplicate rows removed',"SELECT (SELECT COUNT(*) FROM raw)-(SELECT COUNT(DISTINCT order_id) FROM raw) dups",'Would have inflated sales.'),
('Raw UTC rows',"SELECT COUNT(*) utc_rows FROM raw WHERE created_at LIKE '%Z'",'Shifted by +5:30.'),
('Night orders per assigned user',"""WITH u AS (SELECT ex.customer_id,ex.experiment_group g,COUNT(o.order_id) n FROM ex LEFT JOIN o
ON o.customer_id=ex.customer_id AND o.post AND o.night GROUP BY 1,2), a AS (SELECT g,COUNT(*) users,AVG(n) per_user FROM u GROUP BY 1)
SELECT *,100*(per_user/MAX(per_user) FILTER(WHERE g='control') OVER()-1) lift_pct FROM a ORDER BY g""",'Intention-to-treat lift.')]
A=['# Answer table']
for i,(name,sql,why) in enumerate(Q,1):
    r=con.sql(sql).df().round(4)
    A.append(f"## {i}. {name}\n```sql\n{sql}\n```\n**Result**\n```\n{r.to_string(index=False)}\n```\n**Interpretation:** {why}")
    print(i,r.to_dict('records'))
open(O+'answers.md','w').write('\n\n'.join(A))

# Experiment, one row per assigned user
u=ex.set_index('customer_id')
def agg(f,c): return f.groupby('customer_id')[c].sum().reindex(u.index,fill_value=0)
o['one']=1; o['cm']=o.order_margin-o.store_alloc
pre,post,night=o[~o.post],o[o.post],o[o.post&o.night]
u['pre_orders']=agg(pre,'one'); u['pre_gmv']=agg(pre,'gmv')
u['night_conversion']=(agg(night,'one')>0)*1; u['night_orders']=agg(night,'one')
u['all_orders']=agg(post,'one'); u['day_orders']=u.all_orders-u.night_orders
u['margin_order_level']=agg(post,'order_margin'); u['margin_allocated']=agg(post,'cm'); u['night_margin_order_level']=agg(night,'order_margin')
rows=[]
def test(name,a,b):
    a,b=np.asarray(a,float),np.asarray(b,float); df=a.mean()-b.mean()
    se=np.sqrt(a.var(ddof=1)/len(a)+b.var(ddof=1)/len(b))
    rows.append([name,a.mean(),b.mean(),df,df-1.96*se,df+1.96*se,stats.ttest_ind(a,b,equal_var=False).pvalue,len(a),len(b)])
T,K=u[u.experiment_group=='free_delivery'],u[u.experiment_group=='control']
for c in u.columns[2 if 'assigned_at' in u.columns[:2] else 1:]:
    if c not in ('assigned_at','experiment_group'): test(c,T[c],K[c])
for c in ['pre_orders','pre_gmv']: 
    if c not in [r[0] for r in rows]: test(c,T[c],K[c])
g=night.groupby(['experiment_group','customer_id']).gmv.mean()
test('night_AOV_buyers_only',g['free_delivery'],g['control'])
for w,f in night.groupby('week'):
    x=agg(f,'one'); test(f'week_{w:%m-%d}',x[T.index],x[K.index])
E=pd.DataFrame(rows,columns=['metric','free','control','diff','ci_low','ci_high','p_value','n_free','n_control'])
E.to_csv(P+'experiment.csv',index=False); print(E.round(4).to_string(index=False))
print('SRM p',stats.chisquare([len(T),len(K)]).pvalue)

# Forecast: trend + weekday OLS on daily night orders
day=night.groupby('date').size().rename('y').reset_index()
day['t']=(day.date-L).dt.days; day['dow']=day.date.dt.day_name()
f=pd.DataFrame({'date':pd.date_range(day.date.max()+pd.Timedelta('1D'),periods=28)})
f['t']=(f.date-L).dt.days; f['dow']=f.date.dt.day_name()
s=smf.ols('y~t+dow',day).fit().get_prediction(f).summary_frame(alpha=.05)
f=f.assign(forecast=s['mean'].values,low=s.obs_ci_lower.clip(0).values,high=s.obs_ci_upper.values)
f.to_csv(P+'forecast.csv',index=False); day.to_csv(P+'daily_night.csv',index=False)

w=post.groupby('night')[['gmv','discount','net_revenue','rider_cost_per_order','packaging','store_alloc','order_margin','refund']].sum()
print(w.T.round(0).to_string()); print('store total',sn.store_cost.sum(),q)
nu=set(night.customer_id)
print(pre.assign(nu=pre.customer_id.isin(nu)).groupby('nu').agg(orders=('one','size'),users=('customer_id','nunique'),aov=('gmv','mean')))
print('forecast wk',f.forecast.values.reshape(4,7).sum(1))
