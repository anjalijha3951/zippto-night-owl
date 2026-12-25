import pandas as pd, numpy as np, json
CITY={'bengaluru':'Bengaluru','bangalore':'Bengaluru','blr':'Bengaluru','mumbai':'Mumbai','bombay':'Mumbai','gurugram':'Gurugram','gurgaon':'Gurugram','hyderabad':'Hyderabad','hyd':'Hyderabad'}
def load():
    df=pd.read_csv('orders.csv')
    raw=len(df)
    df['city_clean']=df.city.str.strip().str.lower().map(CITY)
    # timestamp IST
    ts=pd.to_datetime(df.created_at.str.replace('Z','',regex=False), format='mixed')
    is_utc=df.created_at.str.endswith('Z')
    df['ts_ist']=ts+pd.to_timedelta(np.where(is_utc,5.5,0),unit='h')
    df['is_utc']=is_utc
    # dedupe by order_id: prefer app (IST original) then first
    df=df.sort_values(['order_id','source_system'],ascending=[True,True]) # app < legacy
    dedup=df.drop_duplicates('order_id',keep='first').copy()
    clean=dedup[~dedup.is_test].copy()
    clean['hour']=clean.ts_ist.dt.hour
    clean['date']=clean.ts_ist.dt.date
    clean['is_night']=clean.hour.between(0,3)
    clean['since_launch']=clean.ts_ist>=pd.Timestamp('2026-09-28')
    return df,dedup,clean
if __name__=='__main__':
    raw,dedup,clean=load()
    d=clean[clean.status=='DELIVERED']
    print('raw',len(raw),'dedup',len(dedup),'clean all status',len(clean),'delivered',len(d))
    print('ts range delivered',d.ts_ist.min(),d.ts_ist.max())
    print('since launch delivered',d.since_launch.sum(),'night',d[d.since_launch].is_night.sum())
    print(d.groupby(['since_launch','is_night']).size())
    print('hour dist since launch'); print(d[d.since_launch].groupby('hour').size().to_string())
    print('hour dist before'); print(d[~d.since_launch].groupby('hour').size().to_string())
    print('night by date prelaunch max',d[(~d.since_launch)&d.is_night].groupby('date').size().tail())
    print('stores night orders',d[d.since_launch&d.is_night].store_id.nunique(), sorted(d[d.since_launch&d.is_night].store_id.unique()))
    print('delivery fee night since',pd.crosstab(d[d.since_launch&d.is_night].promo_code.fillna('NONE'),d[d.since_launch&d.is_night].delivery_fee))
    print('delivery fee day since',pd.crosstab(d[d.since_launch&~d.is_night].promo_code.fillna('NONE'),d[d.since_launch&~d.is_night].delivery_fee))
