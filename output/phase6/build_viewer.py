from pathlib import Path
import csv,html
out=Path(__file__).resolve().parent
b=out.parents[1]/'Scans and Transcription'/'processed'/'tier2_benchmark'
def rows(f):
    return csv.DictReader(f.open(encoding='utf-8-sig'),delimiter='\t')
regions={x['region_id']:x for x in rows(b/'regions.tsv')}
manual=[[2],[19,24],[2],[2],[8],[28],[43],[2],[43],[19],[1],[16],[25],[1,2],[3,4],[1,2]]
notes=[l.split('|')[2:4] for l in (out/'Review.md').read_text(encoding='utf8').splitlines() if l.startswith('| T1-')]
cases=list(rows(out/'unlinked_candidates.tsv'))[::2]
assert len(notes)==len(cases)==len(manual)==16
body=[]
for x,ns,(where,why) in zip(cases,manual,notes):
    page=x['item_id'].rsplit('-',1)[0]
    images=''
    for n in ns:
        r=regions[page+'-r%03d'%n]
        left,y,w,h=[int(r[k]) for k in ['x','y','w','h']]
        src='../../Scans%20and%20Transcription/processed/tier2_benchmark/images/'+r['image_filename']
        assert (b/'images'/r['image_filename']).exists()
        images+=f'<div><b>r{n:03}</b> · <a href="{src}" target="_blank">Full scan</a><div class="clip" style="width:{w}px;height:{h}px"><img loading="lazy" alt="{page}" src="{src}" style="margin-left:-{left}px;margin-top:-{y}px"></div></div>'
    aid=x['audit_id']
    body.append(f'<section id="{aid}"><article><h2>{aid} · {where}</h2><code>{x["item_id"]}</code><p>{html.escape(x["text"])}</p><details><summary>Show secondary review note</summary><p>{html.escape(why.replace("**",""))}</p></details></article><aside>{images}</aside></section>')
(out/'Review.html').write_text("""<!doctype html><html lang="en"><meta charset="utf-8"><title>Kyiv 1917 · Scan review</title>
<style>body{margin:auto;max-width:1500px;background:#fbf8f1;color:#142d40;font:16px/1.55 Segoe UI, sans-serif}header,nav,section{padding:18px 3%}nav{position:sticky;top:0;z-index:3;background:#12344a;display:flex;flex-wrap:wrap;gap:10px}nav a{color:white;font-size:14px}section{border-bottom:1px solid #acb5ba;display:grid;grid-template-columns:40% 57%;gap:3%;scroll-margin-top:100px}article{min-width:0;overflow-wrap:anywhere}p{font:19px/1.55 Georgia}aside{max-height:78vh;overflow:auto}.clip{overflow:hidden}img{display:block}details{background:#efe6ce;padding:12px}summary{cursor:pointer}a{color:#12625b}@media(max-width:800px){section{display:block}}</style>
<header><h1>Kyiv 1917 · Unlinked items</h1>Compare each normalized item against the print before opening the note. Scroll within tall or wide regions. Proposed locations are provisional. This viewer is read-only.</header><nav>"""+' '.join(f'<a href="#{x["audit_id"]}">{x["audit_id"]}</a>' for x in cases)+'</nav>'+''.join(body)+'</html>',encoding='utf8')
