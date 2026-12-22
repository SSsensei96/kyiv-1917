"""Run python verify.py with Python 3.11 or newer from the extracted edition."""
from pathlib import Path
import csv,json,hashlib,collections,xml.etree.ElementTree as ET,re,sys
if not __debug__:raise RuntimeError("Use Python without -O")
d=Path(__file__).resolve().parent
p=d/'Scans and Transcription/processed'
b=p/'tier2_benchmark'
def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as stream:yield from csv.DictReader(stream,delimiter='\t')
def sha(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def verify():
    sums=(d/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines()
    for line in sums:
        h,n=line.split('  ',1)
        assert (d/n).resolve().is_relative_to(d) and sha(d/n)==h,n
    print(len(sums),'file checksums verified')
    issues=list(rows(p/'metadata/issues.tsv'))
    assert len(issues)==832 and sum(int(r['page_count']) for r in issues)==3519
    assert collections.Counter(x['quality_tier'] for x in issues)=={'pass':807,'warn':25}
    items=list(rows(p/'metadata/items.tsv'))
    assert len(items)==57573 and sum(int(r['word_count']) for r in items)==9731349
    assert collections.Counter(r['issue_id'] for r in items)=={i['issue_id']:int(i['item_count']) for i in issues}
    keys='item_type_regex item_type_helium mixed boundary uncertain model_version'.split()
    def labels(r):return tuple(str(r[k]) for k in keys)
    index={r['item_id']:labels(r) for r in items}
    assert len(index)==57573 and all(r['item_type']==r['item_type_regex'] for r in items)
    assert sum(r[2:5]==('0','0','0') for r in index.values())==50130
    def compare(records):
        seen=set()
        for k,v in records:
            assert k not in seen and index[k]==v,k
            seen.add(k)
        assert seen==index.keys(),len(seen)
    compare((r['item_id'],labels(r)) for r in rows(d/'output/phase6/Helium/results/genres.tsv'))
    compare((r['item_id'],labels(r)) for path in (p/'jsonl').glob('*.jsonl') for r in map(json.loads,path.open(encoding='utf8')))
    xml=list((p/'xml').rglob('*.xml'))
    assert len(xml)==832
    compare((el.get('id'),labels(el.attrib)) for f in xml for el in ET.parse(f).iter('item'))
    def comments():
        for f in (p/'markdown').rglob('*.md'):
            for line in re.findall(r'<!-- (item_id: .*?) -->',f.read_text(encoding='utf8')):
                r=dict(t.split(': ',1) for t in line.split('; '))
                yield r['item_id'],labels(r)
    compare(comments())
    print('All 57,573 item IDs, labels and flags agree across five representations')
    assert len(list(rows(p/'prereform/reading_v2/page_status.tsv')))==3519
    assert sum(1 for _ in (p/'prereform/reading_v2/slices.jsonl').open('rb'))==24079
    coco=json.loads((b/'coco_layout.json').read_text(encoding='utf-8-sig'))
    assert len(coco['images'])==len(list((b/'page_xml').glob('*.xml')))==49
    assert len(coco['annotations'])==len(list(rows(b/'regions.tsv')))==818
    assert len(list(rows(d/'output/Tier1_audit_sample.tsv')))==140
    print('Issue, page, word, slice, benchmark and audit totals verified')
if __name__=='__main__':verify()
