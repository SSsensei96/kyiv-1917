from stage import *
def images():
    paths={x['scan_locator'].split('#')[0] for x in rows(P/'prereform/reading_v2/page_status.tsv') if x['scan_locator']}
    assert len(paths)==578
    for path in paths:
        f=P.parent/path
        assert f.resolve().is_relative_to((P.parent/'original_scans').resolve())
        q=A/f.relative_to(root)
        if not q.exists() or q.stat().st_size!=f.stat().st_size:copy(f,q)
        assert hashlib.sha256(f.read_bytes()).digest()==hashlib.sha256(q.read_bytes()).digest()
    for f in (B/'images').glob('*.jpg'):copy(f,A/f.relative_to(root))
    print('Verified',len(paths),'local originals and 49 benchmark images')
def reader():
    s=read(C/'Explore.html')
    s=s.replace('Images are excluded.', 'The local edition links to the available archive files. Check printed page numbers separately.').replace('Release candidate 1.0 · Offline','Research copy · Local scans')
    s=s.replace('<div id="metadata">','<a style="display:block;color:var(--green);margin-top:10px;font-weight:bold" id="scan" target="_blank" rel="noopener"></a><div id="metadata">')
    s=s.replace("const t=papers[itemTitle(r)],id=pageId(r);","""const t=papers[itemTitle(r)],id=pageId(r);
 const loc=r[13].split('#');
 $('scan').hidden=!r[13]&&!r[14];
 $('scan').textContent=r[13]?'Open archived scan ↗':'Open benchmark image ↗';
 $('scan').href='Scans%20and%20Transcription/'+(r[13]?loc[0].split('/').map(encodeURIComponent).join('/')+(loc[1]?'#'+loc[1]:''):'processed/tier2_benchmark/images/'+id+'.jpg');""")
    write(A/'Explore_with_scans.html',s)
if __name__=='__main__':
    reader();images()
