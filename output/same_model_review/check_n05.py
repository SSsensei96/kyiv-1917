"""Trace the page-ending marker in raw N05 files. Does not identify model calls."""
import csv,re
from pathlib import Path
here=Path(__file__).resolve().parent
source=here.parents[1]/'Scans and Transcription'
audit=source/'processed/prereform/diagnostics/prereform_audit.tsv'
manifest=source/'processed/tier2_benchmark/sample_manifest.tsv'
def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream,delimiter='\t'))
selected={r['page_id'] for r in rows(manifest)}
out=[]
for title in ('N04','N05'):
    folder,=(source/'original_texts_prereform').glob(title[1:]+'*')
    files={x.name:x for x in folder.rglob('*.md')}
    found=[]
    for r in rows(audit):
        if r['title_id']!=title:continue
        text=files[r['source_filename']].read_text(encoding='utf-8-sig')
        pg=re.split(r'(?m)^## Page (\d+)[^\n]*$',text)
        assert len(pg)==1+2*int(r['page_count'])
        for i in range(1,len(pg),2):
            page_id=r['issue_id']+'-p'+pg[i].zfill(2)
            lines=pg[i+1].strip().splitlines()
            found.append((title,r['issue_id'],page_id,page_id in selected,not lines or lines[-1].strip()!='---'))
    missing=[r for r in found if r[-1]]
    print(title,len(found),'pages;',len(missing),'missing separators in',len({r[1] for r in missing}),'issues.')
    print('Benchmark pages with missing separator:',[r[2] for r in missing if r[3]])
    out.extend(found)
with (here/'page_endings.tsv').open('w',encoding='utf8',newline='') as f:
    w=csv.writer(f,delimiter='\t',lineterminator='\n')
    w.writerow(['title_id','issue_id','page_id','in_benchmark','missing_final_separator'])
    w.writerows(out)
