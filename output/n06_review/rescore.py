"""Offline N06 sensitivity analysis. Run with Python 3.12, Pillow, RapidFuzz 3.14.7."""
from pathlib import Path
import sys, re, csv, json, tempfile, shutil, hashlib
import xml.etree.ElementTree as ET

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
B=ROOT/'Scans and Transcription'/'processed'
T=B/'tier2_benchmark'
P=B/'prereform'
C=OUT/'cleaned'/'prereform'
sys.path[:0]=[str(OUT/'dependencies'),str(T/'scripts')]
import evaluate_tier2_benchmark as ev

def rows(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f,delimiter='\t'))

def write(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),delimiter='\t',lineterminator='\n')
        w.writeheader()
        w.writerows(data)

def save(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(data,encoding='utf8',newline='')

def read(path):
    return path.read_text(encoding='utf8')

pat=re.compile(r'<details><summary>[^<\n]*?two passes disagreed[^<\n]*?</summary>.*?</details>',re.S)

def clean():
    audit=[]
    blocks={}
    for f in sorted((P/'xml/N06').glob('*.xml')):
        root=ET.parse(f).getroot()
        for pg in root.findall('page'):
            sl,=pg.findall('slice')
            x=sl.text
            match,=pat.finditer(x)
            assert x[match.end():].strip()=='---' and x.count('<details>')==1
            sid=sl.get('id')
            assert sid not in blocks
            blocks[sid]=match[0]
            sl.text=x[:match.start()]+x[match.end():]
            assert sl.text[:match.start()]+match[0]+sl.text[match.start():]==x
            audit.append(dict(page_id=pg.get('id'),slice_id=sid,offset=match.start(),before=len(x),removed=len(match[0]),after=len(sl.text)))
        xml=C/'xml/N06'/f.name
        xml.parent.mkdir(exist_ok=True,parents=True)
        ET.ElementTree(root).write(xml,encoding='utf-8',xml_declaration=True)
        assert ET.tostring(ET.parse(xml).getroot())==ET.tostring(root)
        md=Path('markdown/N06')/f.with_suffix('.md').name
        text=read(P/md)
        assert pat.findall(text)==[blocks[s.get('id')] for s in root.iter('slice')]
        save(C/md,pat.sub('',text))
    assert len(blocks)==184
    write(OUT/'removals.tsv',audit)
    save(OUT/'diagnostics.jsonl',''.join(json.dumps(dict(slice_id=k,diagnostic=v),ensure_ascii=False)+'\n' for k,v in blocks.items()))
    print('Characters:',[sum(r[k] for r in audit) for k in ('before','removed','after')],flush=True)

def score(mode):
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        bench=tmp/'tier2_benchmark'
        for rel in ['sample_manifest.tsv','.eval_tesseract_cache.json','.eval_wholepage_vlm_cache.json','.eval_wholepage_matched_vlm_cache.json','.tier2_diplomatic_crop_cache.json','audit_logs/stage1_before_vs_after_link_cleanup.json','backups/matched_vlm_raw_temp0_2026-12-08.json']:
            if (T/rel).is_file():
                (bench/rel).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(T/rel,bench/rel)
        shutil.copytree(T/'page_xml',bench/'page_xml')
        for rel in ['metadata/titles.tsv','diagnostics/repair_log.tsv']:
            (tmp/rel).parent.mkdir(exist_ok=True)
            shutil.copyfile(B/rel,tmp/rel)
        for m in rows(T/'sample_manifest.tsv'):
            tid=m['title_id']
            rel=Path('xml')/tid/(m['issue_id']+'_prereform.xml')
            source=C if mode=='cleaned' and tid=='N06' else P
            target=tmp/'prereform'/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source/rel,target)
        # The unrelated dedup audit needs the unchanged original source tree.
        audit=ev.audit_deduplication
        ev.audit_deduplication=lambda processed_dir,out_dir:audit(B,out_dir)
        try:
            ev.run_evaluation(bench,tmp)
        finally:
            ev.audit_deduplication=audit
        shutil.copytree(bench/'evaluation_v2',OUT/mode/'evaluation_v2',dirs_exist_ok=True)

if __name__=='__main__':
    clean()
    for mode in ('baseline','cleaned'):
        print(mode,flush=True)
        score(mode)
