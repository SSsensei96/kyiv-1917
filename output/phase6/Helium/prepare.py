"""Offline only. Build a portable classification input and local comparison key."""
import csv, gzip, json, hashlib
from pathlib import Path

D=Path(__file__).resolve().parent
P=D.parents[2]/'Scans and Transcription'/'processed'
def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f,delimiter='\t')

def main():
    seen=set()
    items=[]
    baseline={}
    for f in sorted((P/'jsonl').glob('N??_items.jsonl')):
        for line in f.open(encoding='utf-8-sig'):
            x=json.loads(line)
            key=x['item_id']
            body=x['text']
            title=x.get('headline') or ''
            if title.strip() and not body.startswith(title):
                body=title+'\n'+body
            if not body.strip() or key in seen: raise ValueError(key)
            seen.add(key)
            items.append([key,body])
            baseline[key]=x['item_type']
    assert len(items)==57573
    links=[[r['region_id'],r['item_id'].split(',')[0],r['item_type']]
           for r in table(P/'tier2_benchmark'/'regions.tsv') if r['item_id']]
    assert len(links)==708 and sum(baseline[k]==g for _,k,g in links)==446
    for file,data in [('texts',items),('local_key',[baseline,links])]:
        raw=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
        (D/(file+'.json.gz')).write_bytes(gzip.compress(raw,compresslevel=5,mtime=0))
        print(file,len(data),hashlib.sha256(raw).hexdigest())
if __name__=='__main__':main()
