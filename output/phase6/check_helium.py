"""Local read-only verification of the user-run Helium results."""
from pathlib import Path
import csv,json,sqlite3,random,statistics,gzip,hashlib
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent
P=D.parents[1]/'Scans and Transcription'/'processed'
R=D/'Helium'/'results'
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f,delimiter='\t')
items={x['item_id']:x for x in read(P/'metadata/items.tsv')}
rows=list(read(R/'genres.tsv'))
g={x['item_id']:x for x in rows}
assert len(rows)==len(items)==len(g)==57573 and g.keys()==items.keys()
assert not list(read(R/'pending.tsv'))
s=json.loads((R/'summary.json').read_text())
flags=['mixed','boundary','uncertain']
def flag(k):return any(g[k][f]=='1' for f in flags)
def lab(k,m):return g[k]['item_type_'+m]
def words(ids):return sum(int(items[k]['word_count']) for k in ids)
genres=sorted(set(x['item_type'] for x in items.values()))
assert all(lab(k,'regex')==items[k]['item_type'] and lab(k,'helium') in genres and all(g[k][f] in ('0','1') for f in flags) for k in g)
assert s['completed']==len(g) and s['remaining']==0 and s['genres']==Counter(lab(k,'helium') for k in g)
for f in flags:assert sum(int(x[f]) for x in rows)==s[f]
db=sqlite3.connect((R/'progress.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
assert db.execute('pragma integrity_check').fetchone()==('ok',)
assert db.execute('select count(*) from labels').fetchone()[0]==len(g)
jobs=Counter()
for k,y,m,b,u,v,j in db.execute('select * from labels'):
    assert [y,str(m),str(b),str(u),v]==[g[k][f] for f in ['item_type_helium',*flags,'model_version']]
    jobs[j]+=1
calls=list(db.execute('select * from calls'))
assert [sum(x[i] for x in calls) for i in [2,3]]==s['reported_input_output_tokens']
assert set(jobs)=={x[0] for x in calls if x[4]=='ok'}
assert db.execute('select run from fingerprint').fetchall()==[(json.loads((R/'settings.json').read_text())['run'],)]
print('jobs',len(jobs),len(calls),max(jobs.values()),Counter(x[1] for x in calls))
db.close()
texts=dict(json.loads(gzip.decompress((R.parent/'texts.json.gz').read_bytes())))
checked=set()
for f in sorted((P/'jsonl').glob('N??_items.jsonl')):
    for line in f.open(encoding='utf-8-sig'):
        x=json.loads(line);h=x['headline'] or '';t=x['text'];k=x['item_id']
        assert texts[k]==(h+'\n'+t if h.strip() and not t.startswith(h) else t)
        checked.add(k)
assert checked==texts.keys()==g.keys()
links=[]
sets=defaultdict(set)
for r in read(P/'tier2_benchmark'/'regions.tsv'):
    if not r['item_id']:continue
    ids=r['item_id'].split(',');k=ids[0]
    for i in ids:sets[i].add(r['item_type'])
    links.append((r['region_id'],k,r['item_type'],lab(k,'regex'),lab(k,'helium'),len(ids)))
assert [list(x[:5]) for x in links]==[list(x.values()) for x in read(R/'linked_regions.tsv')]
assert len(links)==s['linked_regions']
def scores(data):
    return (len(data),sum(x[2]==x[3] for x in data),sum(x[2]==x[4] for x in data))
assert scores(links)==(708,s['regex_matches'],s['helium_matches'])
def ratio(a,n):return f'{100*a/n:.1f}%'
def metric(data,j,y):
    h=sum(x[2]==y for x in data);p=sum(x[j]==y for x in data)
    c=sum(x[2]==x[j]==y for x in data)
    return [h,p,c,c/p if p else None,c/h if h else None,2*c/(h+p) if h+p else None]
stored=list(read(R/'linked_metrics.tsv'))
assert len(stored)==14
for x in stored:
    j={'regex':3,'helium':4}[x['method']]
    for a,b in zip(metric(links,j,x['genre']),list(x.values())[2:]):
        assert (a is None and b=='NA') or (a is not None and abs(a-float(b))<.000006)
for j in [3,4]:print('macro',statistics.mean(metric(links,j,y)[-1] for y in genres))
print('paired transitions',Counter((x[2]==x[3],x[2]==x[4]) for x in links))
print('unanimous item',scores([(None,k,next(iter(y)),lab(k,'regex'),lab(k,'helium')) for k,y in sets.items() if len(y)==1]))
for name,subset in [('single', [x for x in links if x[5]==1]),('unflagged',[x for x in links if not flag(x[1])]),('flagged',[x for x in links if flag(x[1])])]:
    print(name,scores(subset))
for y in genres:print(y,Counter(x[2] for x in links if x[4]==y))
for y in ['all']+genres:
    ids=[k for k in g if y=='all' or lab(k,'helium')==y]
    keep=[k for k in ids if not flag(k)]
    print(y,len(ids),words(ids),len(keep),words(keep),len(ids)-len(keep),sum(lab(k,'regex')!=lab(k,'helium') for k in ids))
print('flags',Counter(tuple(g[k][f] for f in flags) for k in g))
by=defaultdict(lambda:defaultdict(list))
for x in links:by[items[x[1]]['title_id']][items[x[1]]['issue_id']].append(x)
strata=[]
for t,issues in sorted(by.items()):
    print(t,scores(sum(issues.values(),[])))
    strata.append([scores(v) for v in issues.values()])
rng=random.Random(1917);deltas=[]
for _ in range(10000):
    n,r,h=map(sum,zip(*(rng.choice(v) for v in strata for _ in v)))
    deltas.append((h-r)*100/n)
q=statistics.quantiles(deltas,n=1000,method='inclusive')
print('issues',sum(map(len,strata)),'paired interval',q[24],q[974])
print('hash',hashlib.sha256((R/'genres.tsv').read_bytes()).hexdigest())
queue=defaultdict(list)
for rid,k,h,old,new,n in links:
    if h=='article' and new=='chronicle':queue[k].append(rid)
with (D/'article_chronicle_review.tsv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f,delimiter='\t')
    w.writerow(['item_id','region_count','region_ids','regex','helium','manual_region','mixed','boundary','uncertain','text'])
    for k,v in sorted(queue.items(),key=lambda x:(-len(x[1]),x[0])):
        w.writerow([k,len(v),','.join(v),lab(k,'regex'),lab(k,'helium'),'article',*[g[k][a] for a in flags],' '.join(texts[k].split())])
print('article/chronicle queue',len(queue),sum(map(len,queue.values())))
