import sqlite3, csv, os, re, json
os.chdir(os.path.dirname(os.path.abspath(__file__)))
con=sqlite3.connect(':memory:'); cur=con.cursor()
def load(table,path):
    with open(path,newline='') as f:
        r=csv.reader(f); header=next(r); rows=list(r)
    cols=','.join(f'"{c}" TEXT' for c in header)
    cur.execute(f'CREATE TABLE {table} ({cols})')
    cur.executemany(f'INSERT INTO {table} VALUES ({",".join("?"*len(header))})',rows)
    print(table,len(rows))
load('orders_raw','orders.csv'); load('stores','stores.csv'); load('experiment_assignment','experiment_assignment.csv')
# rider numeric
cur.execute('CREATE TABLE cost_rider_by_hour (hour INTEGER, rider_cost_per_order REAL)')
with open('cost_rider_by_hour.csv') as f:
    r=csv.DictReader(f); cur.executemany('INSERT INTO cost_rider_by_hour VALUES (?,?)',[(int(x['hour']),float(x['rider_cost_per_order'])) for x in r])
sql=open('queries.sql').read()
# split statements, keep comments for label
stmts=[s.strip() for s in sql.split(';\n') if s.strip()]
out={}
for st in stmts:
    # find Q label in comments
    m=re.search(r'-- (Q\d+)',st)
    label=m.group(1) if m else ('VIEW' if 'CREATE VIEW' in st else 'OTHER')
    cur.execute(st)
    if cur.description:
        rows=cur.fetchall(); cols=[c[0] for c in cur.description]
        print(label,cols,rows)
        out[label]={'columns':cols,'rows':rows}
json.dump(out,open('output/sql_answers.json','w'),indent=2)
