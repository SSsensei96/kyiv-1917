"""Build a fixed 400+200 genre sample and stand-alone annotation page."""
from pathlib import Path
import csv,json,random,hashlib
from collections import Counter
out=Path(__file__).resolve().parent
root=out.parents[1]/'Scans and Transcription'/'processed'
def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f,delimiter='\t')
used={x['issue_id'] for x in read(root/'tier2_benchmark/regions.tsv')}
assert len(used)==42
frame={r['item_id']:r for r in read(root/'metadata/items.tsv') if r['issue_id'] not in used}
rng=random.Random(1917)
sample={k:'random' for k in rng.sample(sorted(frame),400)}
for g in ['obituary','chronicle','service','advertisement','masthead']:
    pool=sorted(k for k,r in frame.items() if r['item_type']==g and k not in sample)
    sample.update({k:'enriched_'+g for k in rng.sample(pool,40)})
ids=list(sample)
rng.shuffle(ids)
texts={}
for f in sorted((root/'jsonl').glob('*_items.jsonl')):
    for line in f.open(encoding='utf-8-sig'):
        x=json.loads(line)
        if x['item_id'] in sample:texts[x['item_id']]=x['text']
assert len(texts)==600 and all(texts.values())
data=[dict(code=f'G{j:03d}',text=texts[k],title=frame[k]['title_id'],date=frame[k]['date_julian']) for j,k in enumerate(ids,1)]
payload=json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')
version=hashlib.sha256(payload.encode()).hexdigest()[:16]
with (out/'genre_key.tsv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f,delimiter='\t')
    w.writerow(['sample','code','item_id','issue_id','stratum','regex'])
    for k,x in zip(ids,data):
        w.writerow([version,x['code'],k,frame[k]['issue_id'],sample[k],frame[k]['item_type']])
html=(out/'genre_template.html').read_text(encoding='utf8')
(out/'Genre_review.html').write_text(html.replace('SAMPLE_VERSION',version).replace('SAMPLE_DATA',payload),encoding='utf8')
print('Frame',len(frame),'Sample',version,'Issues',len({frame[k]['issue_id'] for k in ids}),Counter(x['title'] for x in data))
print('Duplicates',len(ids)-len(set(texts.values())))
