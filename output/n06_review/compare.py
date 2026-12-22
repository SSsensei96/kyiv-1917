"""Run after rescore.py. Uses the paired design in output/review_checks.py."""
from rescore import OUT, B, P, C, T, ev, rows, write, save, read, pat, ET, json, hashlib
from statistics import quantiles
from collections import defaultdict
import random

def reading():
    # N06 only. Retain all flags and IDs and preserve the original search copy.
    diag={r['slice_id']:r['diagnostic'] for r in map(json.loads,read(OUT/'diagnostics.jsonl').splitlines())}
    xml={s.get('id'):s.text for f in (C/'xml/N06').glob('*.xml') for s in ET.parse(f).iter('slice')}
    records=[]
    with (P/'reading_v2/slices.jsonl').open(encoding='utf8') as src:
        for line in src:
            r=json.loads(line)
            if not r['page_id'].startswith('kyiv1917-N06-'):
                assert 'two passes disagreed' not in r['text']
                continue
            k=r['slice_id']
            assert pat.findall(r['text'])==[diag.pop(k)]
            r['text']=pat.sub('',r['text'])
            assert r['text'].strip()==xml.pop(k).strip()
            records.append(json.dumps(r,ensure_ascii=False)+'\n')
    assert len(records)==184 and not diag and not xml
    save(C/'reading_v2/N06_slices.jsonl',''.join(records))

def exact_pages():
    # Derive integer sequential edits from source, not rounded per-page ratios.
    data=[]
    for m in rows(T/'sample_manifest.tsv'):
        pid,tid,iid,n=m['page_id'],m['title_id'],m['issue_id'],int(m['page_number'])
        _,regs=ev.tier2_io.read_page_xml(T/'page_xml'/(pid+'.page.xml'))
        gt=ev.prep_diplomatic('\n\n'.join(r['text'].strip() for r in regs if r['item_type'] not in ('advertisement','illustration') and (r.get('text') or '').strip()))
        ads={x.strip() for r in regs if r['item_type']=='advertisement' and r.get('item_id') for x in r['item_id'].split(',') if x.strip()}
        def errors(folder):
            hyp=ev.prep_diplomatic(ev.load_prereform_page_text(folder,tid,iid,n,ads))
            return ev.seq_edit_distance(gt,hyp)
        orig=errors(B)
        new=errors(C.parent) if tid=='N06' else orig
        data.append(dict(page_id=pid,title=tid,issue=iid,ref=len(gt),before=orig,after=new))
    assert len(data)==49
    write(OUT/'sequential_edits.tsv',data)
    return {r['page_id']:r for r in data}

def bootstrap(grouped):
    # Six issues per title, both pages of a paired issue stay together.
    output=[]
    for subset,titles in [('all',range(1,8)),('broadsheets',range(1,4)),('compact',range(4,8)),('excluding_N02',[1,3,4,5,6,7]),('N06',[6])]:
        groups=[list(grouped['N0'+str(i)].values()) for i in titles]
        assert all(len(g)==6 for g in groups)
        def stats(sample):
            n,a,b,u,m,t,h,x,y=map(sum,zip(*sample))
            return [100*d/k for d,k in [(a-u,n),(b-u,n),(b-m,n),(b-t,n),(b-a,n),(y-x,h),(b,n),(y,h)]]
        rng=random.Random(1917)
        reps=[stats([rng.choice(g) for g in groups for _ in g]) for _ in range(10000)]
        labels=['local_original_minus_37','local_clean_minus_37','local_clean_minus_title_specific','local_clean_minus_full_tesseract','local_change','sequential_change','clean_local_CER_pct','clean_sequential_CER_pct']
        for label,point,dist in zip(labels,stats(sum(groups,[])),zip(*reps)):
            q=quantiles(dist,n=1000,method='inclusive')
            output.append(dict(subset=subset,metric=label,estimate=round(point,6),lower95=round(q[24],6),upper95=round(q[974],6)))
    write(OUT/'intervals.tsv',output)

def compare(pages):
    orig,clean=[OUT/d/'evaluation_v2' for d in ('baseline','cleaned')]
    archive=T/'evaluation_v2'
    checks=[]
    for path in sorted(archive.glob('*.tsv')):
        identical=rows(path)==rows(orig/path.name)
        checks.append(dict(file=path.name,baseline_matches_archive=identical))
    write(OUT/'baseline_checks.tsv',checks)
    assert all(r['baseline_matches_archive'] for r in checks),checks
    grouped=defaultdict(lambda:defaultdict(lambda:[0]*9))
    for filename,keys in [('box_level_scores.tsv',('stage1_ce','stage1_we')),('per_page_metrics.tsv',('stage1_strict_cer','stage1_bow_rec','stage1_bow_f1'))]:
        left,right=rows(orig/filename),rows(clean/filename)
        assert len(left)==len(right)==(763 if filename.startswith('box') else 49)
        for a,b in zip(left,right):
            tid=a['title_id']
            assert all(a[k]==b[k] or (tid=='N06' and k in keys) for k in a)
            pg=pages[a['page_id']]
            v=grouped[tid][pg['issue']]
            if filename.startswith('box'):
                for j,val in enumerate([a['ref_chars'],a['stage1_ce'],b['stage1_ce'],a['vlm_37_ce'],a['vlm_matched_ce'],a['tess_page_ce']]):
                    v[j]+=int(val)
            else:
                assert int(a['gt_page_chars'])==pg['ref']
                for row,col in [(a,'before'),(b,'after')]:
                    assert f"{pg[col]/pg['ref']:.4f}"==row['stage1_strict_cer']
                for j,k in enumerate(('ref','before','after'),6):
                    v[j]+=pg[k]
    summary=[]
    for title in sorted(grouped)+['All']:
        sub=[v for t,g in grouped.items() if title in ('All',t) for v in g.values()]
        n,a,b,u,m,t,h,x,y=map(sum,zip(*sub))
        pct=lambda x,n:round(x*100/n,5)
        summary.append(dict(title=title,local_chars=n,local_before=pct(a,n),local_after=pct(b,n),local_37=pct(u,n),sequential_chars=h,sequential_before=pct(x,h),sequential_after=pct(y,h),local_edit_change=b-a,sequential_edit_change=y-x))
    write(OUT/'by_title.tsv',summary)
    bootstrap(grouped)
    print(read(OUT/'by_title.tsv'))

if __name__=='__main__':
    reading()
    compare(exact_pages())
