"""Check the derived copies against the source, then fingerprint the run."""
from rescore import B, C, T, P, OUT, ROOT, rows, write, read, ET, json, hashlib
import sys,rapidfuzz,PIL
from collections import Counter
import re

def verify():
    diagnostics={r['slice_id']:r['diagnostic'] for r in map(json.loads,read(OUT/'diagnostics.jsonl').splitlines())}
    records={r['slice_id']:r for r in rows(OUT/'removals.tsv')}
    assert len(records)==len(diagnostics)==184
    files=sorted((P/'xml/N06').glob('*.xml'))
    assert len(files)==46
    for f in files:
        src=ET.parse(f).getroot()
        cleaned=ET.parse(C/'xml/N06'/f.name).getroot()
        md='markdown/N06/'+f.stem+'.md'
        before=read(P/md)
        for s in cleaned.iter('slice'):
            key=s.get('id')
            block=diagnostics.pop(key)
            row=records.pop(key)
            i=int(row['offset'])
            assert len(block)==int(row['removed']) and len(s.text)==int(row['after'])
            assert 'two passes disagreed' not in s.text and s.text.strip()
            s.text=s.text[:i]+block+s.text[i:]
            assert before.count(block)==1
            before=before.replace(block,'')
        assert before==read(C/md)
        assert ET.tostring(cleaned)==ET.tostring(src)
    assert not diagnostics and not records
    normalized=[*(B/'markdown/N06').glob('*.md'),*(B/'xml/N06').glob('*.xml'),B/'jsonl/N06_items.jsonl']
    assert len(normalized)==93
    for f in normalized:
        assert b'two passes disagreed' not in f.read_bytes()
    jsonfile=C/'reading_v2/N06_slices.jsonl'
    assert len(read(jsonfile).splitlines())==184 and 'two passes disagreed' not in read(jsonfile)
    for f in (P/'xml').glob('*/*.xml'):
        if f.parent.name!='N06':
            assert b'two passes disagreed' not in f.read_bytes()
    inputs=files+[P/'markdown/N06'/f.with_suffix('.md').name for f in files]+[P/'reading_v2/slices.jsonl',T/'sample_manifest.tsv',B/'metadata/titles.tsv',B/'diagnostics/repair_log.tsv',B/'diagnostics/dedup_log.tsv']
    inputs+=[T/'scripts'/name for name in ('tier2_io.py','scoring_v2.py','evaluate_tier2_benchmark.py')]
    inputs+=[T/name for name in ('.tier2_diplomatic_crop_cache.json','.eval_tesseract_cache.json','.eval_wholepage_vlm_cache.json','.eval_wholepage_matched_vlm_cache.json','backups/matched_vlm_raw_temp0_2026-12-08.json','audit_logs/stage1_before_vs_after_link_cleanup.json')]
    for m in rows(T/'sample_manifest.tsv'):
        inputs.extend([T/'page_xml'/(m['page_id']+'.page.xml'),P/'xml'/m['title_id']/(m['issue_id']+'_prereform.xml')])
    inputs+=list((T/'evaluation_v2').glob('*.tsv'))
    def hashes(files):
        return [dict(file=f.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(set(files)) if f.is_file()]
    write(OUT/'input_hashes.tsv',hashes(inputs))
    results=list((OUT/'cleaned').rglob('*'))+list((OUT/'baseline').rglob('*'))+[p for p in OUT.iterdir() if p.suffix in ('.tsv','.jsonl','.py') and p.name!='output_hashes.tsv']
    write(OUT/'output_hashes.tsv',hashes(results))
    print('Verified reversible XML text and exact Markdown exclusions, 46 issues, 184 pages.')
    print(sys.version.split()[0],rapidfuzz.__version__,PIL.__version__)

if __name__=='__main__':
    verify()
