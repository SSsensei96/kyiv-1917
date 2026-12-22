"""Read-only analysis of the corpus. Outputs are regenerated under output/phase6."""
from pathlib import Path
from collections import Counter, defaultdict
import csv, json, re, xml.etree.ElementTree as ET, hashlib
from difflib import SequenceMatcher
out=Path(__file__).resolve().parent
dest=out/'phase6'
dest.mkdir(exist_ok=True)
p=out.parent/'Scans and Transcription'/'processed'
b=p/'tier2_benchmark'
def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f,delimiter='\t')
def save(name,fields,rows):
    with (dest/(name+'.tsv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter='\t')
        w.writerow(fields.split())
        w.writerows(rows)

audit=list(read(out/'tier1_preliminary_audit.tsv'))
snap=(out/'tier1_human_audit_decisions_final_20261221.json').read_bytes()
assert hashlib.sha256(snap).hexdigest().upper()=='B907DDEF1E2955AD14F8BB915C9A32693A317441264DA75D9698223202C563E3'
d=json.loads(snap)['decisions']
assert set(d)=={x['audit_id'] for x in audit} and len(d)==140
a=[x for x in audit if not x['region_ids']]
assert len(a)==16 and all(set(d[x['audit_id']]['errors'])=={'segmentation_error','reading_order_error'} for x in a)
print(Counter((x['direction'],bool(d[x['audit_id']]['errors'])) for x in audit))
labels={x['item_id']:x['item_type'] for x in read(p/'metadata/items.tsv')}
genres=sorted(set(labels.values()))
rs=list(read(b/'regions.tsv'))
links=defaultdict(list)
pred=[]
for r in rs:
    if not r['item_id']: continue
    ids=r['item_id'].split(',')
    for i in ids: links[i].append(r)
    pred.append((r['title_id'],r['item_type'],labels[ids[0]],len(ids)))
mixed={i:g for i,g in links.items() if len({r['item_type'] for r in g})>1}
assert len(pred)==708 and len(mixed)==20
metrics=[]; tables=[]
for subset in ['first_id','single_id']:
    for title in ['all']+sorted({x[0] for x in pred}):
        counts=Counter((h,y) for t,h,y,n in pred if (title=='all' or title==t) and (subset=='first_id' or n==1))
        ok=sum(counts[g,g] for g in genres)
        total=sum(counts.values())
        print(subset,title,ok,total,round(100*ok/total,1))
        for g in genres:
            tables.append([subset,title,g]+[counts[g,j] for j in genres])
            h=sum(counts[g,j] for j in genres)
            y=sum(counts[j,g] for j in genres)
            tp=counts[g,g]
            fmt=lambda a,n: round(a/n,5) if n else 'NA'
            metrics.append([subset,title,g,h,y,tp,fmt(tp,y),fmt(tp,h),fmt(2*tp,h+y)])
save('confusion','rule title human '+' '.join(genres),tables)
save('metrics','rule title genre support predicted matches precision recall f1',metrics)
texts={}
want=set(mixed)|{x['item_ids'] for x in a}
for f in sorted((p/'jsonl').glob('*_items.jsonl')):
    for line in f.open(encoding='utf-8-sig'):
        item=json.loads(line)
        if item['item_id'] in want: texts[item['item_id']]=' '.join(item['text'].split())
assert set(texts)==want
save('conflicts','item_id regex regions manual_labels item_text',([i,labels[i],','.join(r['region_id'] for r in g),','.join(r['item_type'] for r in g),texts[i]] for i,g in mixed.items()))
def norm(s):
    return re.sub(r'[^а-яіїєґ0-9]','',s.lower().translate(str.maketrans({'ѣ':'е','і':'и','ё':'е','ъ':'','ѳ':'ф'})))
candidates=[]
for x in a:
    pid=x['page_id']
    item=texts[x['item_ids']]
    target=norm(item)
    ranks=[]
    for node in ET.parse(b/'page_xml'/(pid+'.page.xml')).iterfind('.//{*}TextRegion'):
        text=node.findtext('./{*}TextEquiv/{*}Unicode') or ''
        if not text: continue
        m=SequenceMatcher(None,target,norm(text),autojunk=False).find_longest_match()
        ranks.append((m.size,node.get('id'),m.a,m.b,len(norm(text))))
    for size,rid,offset,start,n in sorted(ranks,reverse=True)[:2]:
        candidates.append([x['audit_id'],x['item_ids'],rid,size,len(target),offset,start,n,item])
save('unlinked_candidates','audit_id item_id candidate_region longest_run item_length item_offset region_offset region_length text',candidates)

