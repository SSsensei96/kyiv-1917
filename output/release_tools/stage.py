"""Build a new staged edition from the full local research workspace."""
from pathlib import Path
import json,csv,shutil,xml.etree.ElementTree as ET,re,gzip,base64,collections,hashlib
root=Path(__file__).resolve().parents[2]
F=root/'Kyiv_1917_Final'
C=F/'Corpus'
A=F/'Private'
Z=F/'Zenodo'
O=root/'output'
rel=Path('Scans and Transcription/processed')
P=root/rel
B=P/'tier2_benchmark'
H=O/'phase6/Helium/results'
def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f,delimiter='\t')
def read(p):return p.read_text(encoding='utf-8-sig')
def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(s,encoding='utf-8')
def copy(src,dst=None):
    dest=dst or C/src.relative_to(root)
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dest)
def many(folder,patterns):
    for pat in patterns.split():
        group=[p for p in folder.glob(pat) if p.is_file()]
        if not group:raise ValueError((folder,pat))
        for p in group:copy(p)
def pack(a):
    return base64.b64encode(gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=4,mtime=0)).decode()
def core():
    for x in [C,A,Z]:x.mkdir(parents=True,exist_ok=True)
    many(P,'metadata/issues.tsv metadata/titles.tsv prereform/**/*.xml prereform/**/*.md prereform/**/*.tsv prereform/reading_v2/slices.jsonl diagnostics/*.tsv diagnostics/diagnostic_report.md')
    many(B,'regions.tsv sample_manifest.tsv aligned_items_modern_vs_prereform.tsv coco_layout.json page_xml/*.xml page_xml_prefill_snapshot_2026-12-05/*.xml evaluation_v2/* audit_logs/*.tsv audit_logs/*.json')
    many(B/'phase3_blind_check','blind_raw_locked.tsv phase3_adjudications_final_20261221.json phase3_blind_check_report.md phase3_box_results.tsv phase3_sample_35_metadata.tsv phase3_summary_v2.json alignment_v2.json')
    many(B,'.eval_tesseract_cache.json .eval_wholepage_matched_vlm_cache.json .eval_wholepage_vlm_cache.json')
    many(root/'pipeline_scripts','**/*.py requirements.txt')
    many(O,'Tier1_audit_sample.tsv tier1_human_audit_decisions_final_20261221.json tier1_human_audit_report.md tier1_preliminary_audit.tsv geometry_review.tsv geometry_priorities.tsv review_checks.py phase6.py phase6/check_helium.py phase6/Helium_review.md phase6/Helium/helium.py phase6/Helium/prepare.py phase6/metrics.tsv phase6/confusion.tsv phase6/conflicts.tsv phase6/article_chronicle_review.tsv phase6/unlinked_candidates.tsv')
    many(H,'*.tsv settings.json summary.json progress.sqlite')
    # Retain only the release-facing portion of the review. No local crop or viewer dependencies.
    t=read(O/'phase6/Review.md').split('## Genre diagnostics')[0]
    t=t.replace('See the [side-by-side viewer](Review.html) for scans and text. ','')
    write(C/'output/phase6/Review.md',t)
    human=C/'output/tier1_human_audit_report.md'
    write(human,'> Initial record. See [the separate recheck](phase6/Review.md) for subsequent evidence. The frozen JSON is unchanged.\n\n'+read(human))
    for x in (C/rel/'prereform').rglob('*.md'):
        if x.name=='README.md':write(x,read(x).replace('in the processed scripts folder','in pipeline_scripts/04_corpus_curation_and_alignment'))
    # Keep the original baseline fields. Add separate release fields to normalized records.
    genres={r['item_id']:r for r in rows(H/'genres.tsv')}
    assert len(genres)==57573
    fields=['item_type_regex','item_type_helium','mixed','boundary','uncertain','model_version']
    def extra(k):
        return {f:(int(genres[k][f]) if f in fields[2:5] else genres[k][f]) for f in fields}
    p=C/rel
    meta=list(rows(P/'metadata/items.tsv'))
    assert len(meta)==57573 and {r['item_id'] for r in meta}==genres.keys()
    with (p/'metadata/items.tsv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(meta[0])+fields,delimiter='\t')
        w.writeheader()
        for r in meta:
            assert genres[r['item_id']]['item_type_regex']==r['item_type']
            w.writerow({**r,**extra(r['item_id'])})
    for path in (P/'xml').rglob('*.xml'):
        doc=ET.parse(path)
        for el in doc.iter('item'):
            e=extra(el.get('id'));assert e['item_type_regex']==el.get('type')
            el.attrib.update({k:str(v) for k,v in e.items()})
        q=C/path.relative_to(root);q.parent.mkdir(parents=True,exist_ok=True)
        doc.write(q,encoding='utf-8',xml_declaration=True)
    def comment(m):
        k=m[1]
        return m[0][:-4]+'; '+'; '.join(f'{n}: {v}' for n,v in extra(k).items())+' -->'
    for path in (P/'markdown').rglob('*.md'):
        write(C/path.relative_to(root),re.sub(r'<!-- item_id: ([^; ]+); [^\n]*? -->',comment,read(path)))
    for f in (P/'jsonl').glob('*.jsonl'):
        q=C/f.relative_to(root);q.parent.mkdir(parents=True,exist_ok=True)
        with q.open('w',encoding='utf8') as output:
            for l in f.open(encoding='utf-8-sig'):
                r=json.loads(l);e=extra(r['item_id'])
                assert e['item_type_regex']==r['item_type']
                output.write(json.dumps({**r,**e},ensure_ascii=False)+'\n')
    print('Data staged',flush=True)

def browser():
    p=C/rel
    issues={r['issue_id']:r for r in rows(p/'metadata/issues.tsv')}
    titles=list(rows(p/'metadata/titles.tsv'))
    page={r['page_id']:r for r in rows(p/'prereform/reading_v2/page_status.tsv')}
    reviewed={r['page_id'] for r in rows(p/'tier2_benchmark/sample_manifest.tsv')}
    # Compress by group. No browser request for the normalized corpus or private source paths.
    chunks=[];pages=collections.defaultdict(list)
    for line in (p/'prereform/reading_v2/slices.jsonl').open(encoding='utf-8-sig'):
        r=json.loads(line)
        pages[r['page_id']].append([r['slice_id'].split('-')[-1],r['text'],int(r['api_failure']),int(r['truncation_markers']),int(r['overlap_tokens'])])
    for f in sorted((p/'jsonl').glob('*.jsonl')):
        part=[];size=0
        for line in f.open(encoding='utf-8-sig'):
            r=json.loads(line)
            iss=issues[r['issue_id']];pg=page[r['page_id']]
            mask=int(r['mixed'])+2*int(r['boundary'])+4*int(r['uncertain'])
            part.append([r['item_id'],r['headline'],r['text'],r['date_julian'],r['date_gregorian'],int(r['issue_number']),int(r['page_number']),int(r['word_count']),r['item_type_helium'],r['item_type'],mask,iss['edition'],iss['quality_tier'],pg['scan_locator'],int(r['page_id'] in reviewed),int(pg['failed']),int(pg['cuts']),int(r['illegible_count'])])
            size+=len(r['text'])
            if size>=1800000:
                chunks.append(pack(part));part=[];size=0
        if part:chunks.append(pack(part))
        print('Reader',f.stem,flush=True)
    # Self-contained per-page compressed historic text, decompressed on demand.
    assert set(pages)==set(page)
    cache=root/'tmp/reader_payload.json'
    write(cache,json.dumps([titles,chunks,{k:pack(v) for k,v in pages.items()}],ensure_ascii=False))
def render():
    titles,chunks,dip=json.loads(read(root/'tmp/reader_payload.json'))
    src=read(Path(__file__).with_name('explore.html'))
    html=src.replace('@@TITLES@@',json.dumps(titles,ensure_ascii=False)).replace('@@CHUNKS@@',json.dumps(chunks)).replace('@@PAGES@@',json.dumps(dip))
    write(C/'Explore.html',html)
if __name__=='__main__':
    import sys
    if 'data' in sys.argv:core()
    if 'browser' in sys.argv:browser()
    if 'render' in sys.argv:render()
