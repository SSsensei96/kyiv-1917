"""Locate changes in the 250-character local matches for N06."""
from rescore import B,C,T,OUT,ev,rows,write
from os.path import commonprefix

def inspect():
    changed=[]
    totals=[0,0]
    count=0
    for m in rows(T/'sample_manifest.tsv'):
        if m['title_id']!='N06':
            continue
        pid=m['page_id']
        _,regs=ev.tier2_io.read_page_xml(T/'page_xml'/(pid+'.page.xml'))
        ads={x.strip() for r in regs if r['item_type']=='advertisement' and r.get('item_id') for x in r['item_id'].split(',') if x.strip()}
        a,b=[ev.prep_diplomatic(ev.load_prereform_page_text(parent,'N06',m['issue_id'],int(m['page_number']),ads)) for parent in (B,C.parent)]
        prefix=len(commonprefix([a,b]))
        assert len(b)-prefix<10
        for reg in regs:
            if reg['item_type'] in ('advertisement','illustration') or not (reg.get('text') or '').strip():
                continue
            ref=ev.prep_diplomatic(reg['text'])
            for i,chunk in enumerate(ev.chunks_for_text(ref,250),1):
                count+=1
                x,s,e=ev.best_span(chunk,a)
                y,u,v=ev.best_span(chunk,b)
                totals[0]+=x
                totals[1]+=y
                if x!=y:
                    changed.append(dict(page_id=pid,region_id=reg['region_id'],chunk=i,chars=len(chunk),before=x,after=y,delta=y-x,old_start=s,old_end=e,common_prefix=prefix,entered_removed_tail=e>prefix))
    write(OUT/'changed_chunks.tsv',changed)
    print('N06 chunks, edited chunks, and total CE',count,len(changed),totals)
    return totals

if __name__=='__main__':
    inspect()
