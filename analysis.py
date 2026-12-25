import pandas as pd, numpy as np, json, sqlite3, csv, os
from scipy import stats
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from clean import load
raw_df, dedup_df, clean = load()
d = clean[clean.status=='DELIVERED'].copy()
s = d[d.since_launch].copy()
rider = pd.read_csv('cost_rider_by_hour.csv').set_index('hour').rider_cost_per_order
for df in (d,s):
    df['rider']=df.hour.map(rider)
    df['net_rev']=0.22*(df.gmv-df.discount)+df.delivery_fee
    df['margin_pre']=df.net_rev-df.rider-7
    df['ontime']=df.delivered_minutes<=df.promised_minutes
    df['week']=((df.ts_ist-pd.Timestamp('2026-09-28')).dt.days//7)+1
def band(h): return '00-04' if h<4 else '06-12' if h<12 else '12-18' if h<18 else '18-22' if h<22 else '22-24'
s['band']=s.hour.map(band); d['band']=d.hour.map(band)
exp=pd.read_csv('experiment_assignment.csv'); cust=pd.read_csv('customers.csv'); stores=pd.read_csv('stores.csv')
s=s.merge(exp,on='customer_id',how='left'); d=d.merge(exp,on='customer_id',how='left')
night=s[s.is_night]; day=s[~s.is_night]
# refunds linked
r=clean[clean.status=='REFUNDED'].copy(); r['base']=r.order_id.str[:-2]
orig=d.set_index('order_id')
for col in ['is_night','since_launch','city_clean']:
    r['orig_'+col]=r.base.map(orig[col])
rr=r[r.orig_since_launch]
R={}
R['raw_rows']=len(raw_df); R['unique_order_ids']=int(raw_df.order_id.nunique())
R['q10_duplicates']=int(len(raw_df)-raw_df.order_id.nunique())
R['q11_utc']=int(raw_df.created_at.str.endswith('Z').sum())
R['exact_duplicates']=int(raw_df.duplicated().sum())
R['test_raw']=int(raw_df.is_test.sum()); R['test_unique']=int(raw_df[raw_df.is_test].order_id.nunique())
R['noncanonical_city_raw']=int((~raw_df.city.isin({'Bengaluru','Mumbai','Gurugram','Hyderabad'})).sum())
R['city_variants_raw']=sorted(raw_df.city.unique().tolist())
R['status_raw']=raw_df.status.value_counts().to_dict()
R['status_clean']={k:int(v) for k,v in clean.status.value_counts().items()}
R['q1_delivered_clean']=len(d)
R['since_orders']=len(s); R['night_orders']=len(night); R['day_orders']=len(day)
R['q3_night_share_pct']=100*len(night)/len(s)
R['q4_aov']={'night':night.gmv.mean(),'day':day.gmv.mean()}
R['q5_ontime_pct']={'night':100*night.ontime.mean(),'day':100*day.ontime.mean()}
# Q2
q2=[]
for city,g in s.groupby('city_clean'):
    refund=rr[rr.orig_city_clean==city].gmv.sum()
    q2.append({'city':city,'orders':len(g),'gmv':g.gmv.sum(),'refunds':-refund,'net_gmv':g.gmv.sum()+refund})
R['q2_net_gmv_by_city']=sorted(q2,key=lambda x:-x['net_gmv'])
# margin
nights=56; night_stores=int(stores.night_enabled.sum())
R['nights']=nights; R['night_stores']=night_stores; R['store_nights']=nights*night_stores
R['night_store_cost_total']=2300*nights*night_stores
def margin(g, store_cost):
    return {'orders':len(g),'aov':g.gmv.mean(),'discount':g.discount.mean(),'fee':g.delivery_fee.mean(),
      'net_rev':g.net_rev.mean(),'rider':g.rider.mean(),'packaging':7.0,
      'store_per_order':store_cost/len(g) if len(g) else 0,
      'margin_pre_store':g.margin_pre.mean(),
      'margin_per_order':g.margin_pre.mean()-(store_cost/len(g) if len(g) else 0),
      'margin_total':g.margin_pre.sum()-store_cost,'ontime_pct':100*g.ontime.mean()}
R['q6_margin']={'night':margin(night,R['night_store_cost_total']),'day':margin(day,0)}
R['margin_city_night']={city:margin(g,2300*4*nights) for city,g in night.groupby('city_clean')}
R['margin_city_day']={city:margin(g,0) for city,g in day.groupby('city_clean')}
R['q7_worst_city']=min(R['margin_city_night'],key=lambda c:R['margin_city_night'][c]['margin_per_order'])
# hour band x city
R['margin_band']={}
for (city,b),g in s.groupby(['city_clean','band']):
    # store cost only allocated in 00-04 band
    sc=2300*4*nights if b=='00-04' else 0
    R['margin_band'][f'{city}|{b}']=margin(g,sc)
R['margin_band_all']={b:margin(g, R['night_store_cost_total'] if b=='00-04' else 0) for b,g in s.groupby('band')}
# Q8
nc=night.groupby('customer_id').size()
R['q8']={'night_customers':len(nc),'repeat_customers':int((nc>=2).sum()),'repeat_pct':100*(nc>=2).mean(),'orders_per_night_customer':nc.mean()}
# Q9
R['q9_refund_rate_pct']={'night':-100*rr[rr.orig_is_night].gmv.sum()/night.gmv.sum(),
                         'day':-100*rr[~rr.orig_is_night].gmv.sum()/day.gmv.sum()}
R['refund_counts_since']={'night':int(rr.orig_is_night.sum()),'day':int((~rr.orig_is_night).sum())}
R['refund_gmv_since']={'night':float(-rr[rr.orig_is_night].gmv.sum()),'day':float(-rr[~rr.orig_is_night].gmv.sum())}
# Experiment per user
users=exp.copy()
for label,sub in [('night',night),('day',day),('all',s)]:
    g=sub.groupby('customer_id').agg(**{f'{label}_orders':('order_id','count'),f'{label}_gmv':('gmv','sum'),f'{label}_margin_pre':('margin_pre','sum')})
    users=users.merge(g,on='customer_id',how='left')
users=users.fillna(0)
def welch(col):
    a=users[users.experiment_group=='free_delivery'][col]; b=users[users.experiment_group=='control'][col]
    t,p=stats.ttest_ind(a,b,equal_var=False); se=np.sqrt(a.var(ddof=1)/len(a)+b.var(ddof=1)/len(b)); diff=a.mean()-b.mean()
    return {'free':a.mean(),'control':b.mean(),'diff':diff,'ci_low':diff-1.96*se,'ci_high':diff+1.96*se,
            'lift_pct':100*diff/b.mean() if b.mean()!=0 else None,'p':float(p),'se':float(se)}
R['experiment']={col:welch(col) for col in ['night_orders','day_orders','all_orders','night_gmv','day_gmv','night_margin_pre','day_margin_pre','all_margin_pre']}
R['q12']={'free_per_user':R['experiment']['night_orders']['free'],'control_per_user':R['experiment']['night_orders']['control'],
          'lift_pct':R['experiment']['night_orders']['lift_pct'],
          'free_users':int((exp.experiment_group=='free_delivery').sum()),'control_users':int((exp.experiment_group=='control').sum()),
          'free_orders':int(len(night[night.experiment_group=='free_delivery'])),'control_orders':int(len(night[night.experiment_group=='control']))}
# conversion
conv={}
for label in ['night','day']:
    a=(users[users.experiment_group=='free_delivery'][f'{label}_orders']>0); b=(users[users.experiment_group=='control'][f'{label}_orders']>0)
    pa,pb=a.mean(),b.mean(); se=np.sqrt(pa*(1-pa)/len(a)+pb*(1-pb)/len(b))
    conv[label]={'free_pct':100*pa,'control_pct':100*pb,'diff_pp':100*(pa-pb),'ci_low_pp':100*(pa-pb-1.96*se),'ci_high_pp':100*(pa-pb+1.96*se)}
R['conversion']=conv
R['freq_per_converter']={'free':len(night[night.experiment_group=='free_delivery'])/night[night.experiment_group=='free_delivery'].customer_id.nunique(),
                         'control':len(night[night.experiment_group=='control'])/night[night.experiment_group=='control'].customer_id.nunique()}
# AOV night by group order-level Welch + customer-mean AOV
aov={}
for grp,g in night.groupby('experiment_group'):
    aov[grp]={'aov':g.gmv.mean(),'discount':g.discount.mean(),'fee':g.delivery_fee.mean(),'margin_pre':g.margin_pre.mean(),'net_rev':g.net_rev.mean(),'ontime_pct':100*g.ontime.mean(),'orders':len(g)}
R['night_by_group']=aov
a=night[night.experiment_group=='free_delivery'].gmv; b=night[night.experiment_group=='control'].gmv
t,p=stats.ttest_ind(a,b,equal_var=False); se=np.sqrt(a.var(ddof=1)/len(a)+b.var(ddof=1)/len(b))
R['aov_night_test']={'diff':a.mean()-b.mean(),'ci_low':a.mean()-b.mean()-1.96*se,'ci_high':a.mean()-b.mean()+1.96*se,'p':float(p)}
# balance
pre=d[~d.since_launch]
preu=pre.groupby('customer_id').agg(pre_orders=('order_id','count'),pre_gmv=('gmv','sum'),pre_aov=('gmv','mean'))
bal=exp.merge(cust,on='customer_id').merge(preu,on='customer_id',how='left').fillna({'pre_orders':0,'pre_gmv':0})
R['balance']={}
for col in ['pre_orders','pre_gmv','pre_aov']:
    aa=bal[bal.experiment_group=='free_delivery'][col].dropna(); bb=bal[bal.experiment_group=='control'][col].dropna()
    tt,pp=stats.ttest_ind(aa,bb,equal_var=False)
    R['balance'][col]={'free':aa.mean(),'control':bb.mean(),'p':float(pp)}
R['balance_city_pct']=(pd.crosstab(bal.experiment_group,bal.city,normalize='index')*100).round(2).to_dict()
# SRM chi-square vs 50/50
obs=np.array([R['q12']['free_users'],R['q12']['control_users']]); chi,p_srm=stats.chisquare(obs)
R['srm']={'chi2':float(chi),'p':float(p_srm)}
# weekly novelty
weekly=[]
den=exp.experiment_group.value_counts()
for wk in range(1,9):
    row={'week':wk}
    for grp in ['free_delivery','control']:
        n=len(night[(night.week==wk)&(night.experiment_group==grp)])
        row[grp+'_orders']=n; row[grp+'_per_user']=n/den[grp]
    row['lift_pct']=100*(row['free_delivery_per_user']/row['control_per_user']-1)
    # CI for diff per user that week
    sub=night[night.week==wk].groupby('customer_id').size()
    u=exp.set_index('customer_id').join(sub.rename('n')).fillna({'n':0}).reset_index()
    aa=u[u.experiment_group=='free_delivery'].n; bb=u[u.experiment_group=='control'].n
    se=np.sqrt(aa.var(ddof=1)/len(aa)+bb.var(ddof=1)/len(bb)); diff=aa.mean()-bb.mean()
    row['diff']=diff; row['ci_low']=diff-1.96*se; row['ci_high']=diff+1.96*se
    weekly.append(row)
R['weekly_experiment']=weekly
R['weekly_night_total']=[int(len(night[night.week==w])) for w in range(1,9)]
R['weekly_night_city']={city:[int(len(g[g.week==w])) for w in range(1,9)] for city,g in night.groupby('city_clean')}
# Bonus: night users day behaviour, OLS day_since ~ night_user + pre_orders + city
night_users=set(night.customer_id)
uu=cust.copy(); uu['night_user']=uu.customer_id.isin(night_users).astype(int)
for label,sub in [('pre',pre),('day_since',day)]:
    g=sub.groupby('customer_id').agg(**{label+'_orders':('order_id','count'),label+'_gmv':('gmv','sum')})
    uu=uu.merge(g,on='customer_id',how='left')
uu=uu.fillna(0)
R['bonus_day']={'night_users_day_orders':uu[uu.night_user==1].day_since_orders.mean(),
 'non_night_day_orders':uu[uu.night_user==0].day_since_orders.mean(),
 'night_users_pre_orders':uu[uu.night_user==1].pre_orders.mean(),
 'non_night_pre_orders':uu[uu.night_user==0].pre_orders.mean()}
# OLS manual
X=pd.get_dummies(uu[['night_user','pre_orders','city']],columns=['city'],drop_first=True,dtype=float)
X.insert(0,'const',1.0); y=uu.day_since_orders.values; Xm=X.values
beta,res,rank,sv=np.linalg.lstsq(Xm,y,rcond=None); yhat=Xm@beta; resid=y-yhat
# HC1
XtX_inv=np.linalg.inv(Xm.T@Xm); sigma2=(resid@resid)/(len(y)-Xm.shape[1]); cov=sigma2*XtX_inv
se=np.sqrt(np.diag(cov))
R['bonus_ols']={'night_user_coef':float(beta[1]),'se':float(se[1]),'ci_low':float(beta[1]-1.96*se[1]),'ci_high':float(beta[1]+1.96*se[1]),
                'p':float(2*(1-stats.norm.cdf(abs(beta[1]/se[1]))))}
# Forecast: last-4-week mean, week8 rate, linear trend comparison
wk=np.array(R['weekly_night_total'],dtype=float)
slope,intercept=np.polyfit(np.arange(1,9),wk,1)
R['forecast']={'weekly':wk.tolist(),'last4_mean':wk[-4:].mean(),'week8':wk[-1],
 'linear_slope_per_week':float(slope),'linear_next4':[float(intercept+slope*w) for w in range(9,13)],
 'chosen_per_week':float(wk[-4:].mean()),'chosen_4wk_total':float(4*wk[-4:].mean())}
# daily sd for interval
daily=night.groupby(night.ts_ist.dt.date).size()
R['forecast']['daily_mean_last28']=float(daily.tail(28).mean()); R['forecast']['daily_sd_last28']=float(daily.tail(28).std())
# approx 95% PI for 28-day total assuming independent days: mean28 +-1.96*sd*sqrt(28)
m=daily.tail(28).mean()*28; sd=daily.tail(28).std()*np.sqrt(28)
R['forecast']['pi95_low']=float(m-1.96*sd); R['forecast']['pi95_high']=float(m+1.96*sd)
R['forecast_city_per_week']={city:float(np.mean(v[-4:])) for city,v in R['weekly_night_city'].items()}
# break-even
R['breakeven_orders_per_store_night']={'current_fee_mix':2300/night.margin_pre.mean(),
 'if_fee_25_all':2300/(night.margin_pre.mean()+(25-night.delivery_fee.mean()))}
R['orders_per_store_night_city']={city:len(g)/(4*nights) for city,g in night.groupby('city_clean')}
R['orders_per_store_night_all']=len(night)/(16*nights)
# scenario fee 25 for all at current volume, and 2 stores in Gur/Hyd
R['scenario_fee25_margin_city']={city:R['margin_city_night'][city]['margin_per_order']+(25-night[night.city_clean==city].delivery_fee.mean()) for city in R['margin_city_night']}
R['scenario_2stores_margin_city']={city:(night[night.city_clean==city].margin_pre.sum()-2300*2*nights)/len(night[night.city_clean==city]) for city in ['Gurugram','Hyderabad']}
# store-night zero check
cnt=night.groupby(['store_id',night.ts_ist.dt.date]).size()
R['observed_store_nights']=len(cnt); R['min_orders_store_night']=int(cnt.min())
# data quality extra
R['cancelled_clean']=int((clean.status=='CANCELLED').sum()); R['refunded_clean']=int((clean.status=='REFUNDED').sum())
R['refund_rows_raw']=int((raw_df.status=='REFUNDED').sum())
# UTC misclassification impact: if UTC treated as IST, how many since-launch delivered would be night vs correct?
raw_ts=pd.to_datetime(raw_df.created_at.str.replace('Z','',regex=False),format='mixed')
# on cleaned delivered: reconstruct naive hour
naive_hour=pd.to_datetime(d.created_at.str.replace('Z','',regex=False),format='mixed').dt.hour
R['naive_night_since']=int(((naive_hour.between(0,3))&(d.since_launch)).sum())
R['correct_night_since']=len(night)
def conv(o):
    if isinstance(o,(np.integer,)): return int(o)
    if isinstance(o,(np.floating,)): return float(o)
    if isinstance(o,(np.bool_,)): return bool(o)
    raise TypeError(str(type(o)))
with open('output/results.json','w') as f: json.dump(R,f,indent=2,default=conv)
print(json.dumps(R,indent=2,default=conv)[:12000])
