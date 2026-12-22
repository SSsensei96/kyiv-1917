from stage import *
import pypdfium2 as pdf
from pypdf import PdfReader
from PIL import Image
import runpy
tmp=root/'tmp'/'releaseproof'
tmp.mkdir(parents=True,exist_ok=True)
src=read(O/'pdf/build_methods_v3.py')
i=src.index('def scan(');j=src.index('def page(',i)
src=src[:i]+"""def scan(file,x,y,w,h,rect):
    if file==cover:
        box(0,y,w,h,paper)
        txt(L,y+33,'THE COLLECTION    /    NORMALIZED WORDS BY NEWSPAPER','b',10,red)
        for n,t in enumerate(tit):
            a=y+62+30*n;v=int(t['word_count'])
            txt(L,a,t['title_original'],'ser',10.9,ink)
            box(200,a-9,243,9,mint)
            box(200,a-9,243*v/3144188,9,teal)
            txt(W-L,a,count(v),'b',10.4,ink,'r')
    elif 'N07' in file:
        box(x,y,w,h,mint)
        box(x,y+w*457/316,w,h-w*457/316,sand)
        for n in range(37):
            box(x+12,y+8+n*11,w-24-(30 if n%6==5 else 0),3,'#B3CDC4' if n<24 else '#D7AF96')
        box(x+5,y+95,w-10,53,paper)
        txt(x+w/2,y+116,'Original crop','b',11,ink,'c')
        txt(x+w/2,y+133,'316 × 457 pixels','reg',10,ink,'c')
        box(x+5,y+313,w-10,53,paper)
        txt(x+w/2,y+335,'Additional area','b',11,red,'c')
        txt(x+w/2,y+351,'316 × 248 pixels','reg',10,ink,'c')
    else:
        a,b=('українські курси','розгляд бюджету') if rect[1]<1500 else ('До України','Дні України')
        box(x,y,w,h,mint)
        txt(x+13,y+21,'REVIEWED REGION','b',8.6,teal)
        txt(x+13,y+43,a,'ser',14,ink)
        txt(x+13,y+71,'READING TEXT','b',8.6,red)
        txt(x+13,y+95,b,'ser',14,ink)
"""+src[j:]
src=src.replace('Нова Рада     /     Issue 2, page 1     /     28 March 1917, Old Style     /     Masthead detail','Source    /    Normalized item metadata    •    1 March to 1 November, Old Style').replace('The scan at left shows the full reviewed box.', 'The diagram shows the reviewed area schematically.').replace('This internal guide contains scan excerpts. Check image permissions before public distribution and provide locators where images must be withheld.', 'This edition omits archival images. Use the supplied locators and consult the holding institutions for access.').replace('RESEARCH COPY','DEPOSIT EDITION').replace('Scan details   •','Source page   •').replace('Image   •','Reference   •').replace('See output/geometry_8_priority_report.md and geometry_priorities.tsv.', 'See output/geometry_priorities.tsv.').replace('Review.md and Review.html','Review.md').replace('README.md, output/phase5_action_log_2026-12-21.md and output/phase6_action_log_2026-12-21.md.','README.md and CHANGELOG.md.').replace("str(D/'Kyiv_1917_methods_v3.pdf')","str(root_out/'Methods.pdf')")
exec(compile(src,'methods_deposit','exec'),{'__file__':str(O/'pdf/build_methods_v3.py'),'root_out':C})
s=read(O/'pdf/revise_brief_phase6.py')
s=s.replace('Tables 1â€“3','Tables 1–4').replace('1â€“3','1–3').replace('Tables 1–3','Tables 1–4').replace('N01â€“N03','N01–N03')
s=s.replace("for i in range(7):\n page=d[i]", """for n in range(7):
 edits.setdefault(n,[]).append((39,42 if n!=6 else 255,555,52 if n!=6 else 260,49 if n!=6 else 257,"",""))
for i in range(7):
 page=d[i]""") if False else s
s=s.replace('Discussion draft with Tables 1–4 and Figures 1–3. See output/phase6/Review.md for follow-up evidence.', 'Discussion draft with four tables and three figures. See the Phase 6 review for further evidence.')
s=s.replace('Genre rules agreed with 446/708 linked regions (63.0%, first ID). Item-level assessment remains open.', 'Across 708 linked regions, Helium agreed on 553 (78.1%) and rules on 446 (63.0%). See the update on page 8.')
s=s.replace('for i in range(7):\n page=d[i]',"""edits[6].append((61,297,555,316,305,'output/pdf/Kyiv_1917_methods_v3.pdf    |    Illustrated methods and validation guide',''))
for i in range(7):
 page=d[i]""")
s=s.replace('for i in range(7):\n page=d[i]',"""for i in range(7):
 page=d[i]
 textpage=page.get_textpage()
 footer=textpage.search('1917 Kyiv Historical Press Corpus — Co-Author').get_next()
 if footer:
  yy=textpage.get_charbox(footer[0])[1]
  edits.setdefault(i,[]).append((38,yy-3,557,yy+9,yy,'Kyiv 1917    /    Research briefing     •     21 December 2026                                        '+str(i+1)+' of 8',''))
 textpage.close()""")
s=s.split("w.write(D/'updated.pdf')")[0]+"""
from reportlab.lib.pagesizes import A4
cc=Canvas(str(D/'add.pdf'),pagesize=A4)
def t(y,text,sz=11,strong=False,color='#183640'):
 cc.setFillColor(color);cc.setFont('Helvetica-Bold' if strong else 'Helvetica',sz);cc.drawString(42,y,text)
t(785,'KYIV 1917    /    RESEARCH BRIEFING                                      RELEASE UPDATE    /    08',10,True,'#076B65')
t(735,'Genre results and deposit status',23,True)
y=688
for h,body in [
('Full coverage','Gemini Helium assigned a primary genre to all 57,573 items. The release copy keeps both the original rules and Helium labels. Across 708 linked regions, agreement rose from 446 to 553. Macro-F1 rose from 0.328 to 0.740.'),
('Which labels are useful?','Telegram precision reached 92.2% with 87.0% recall. Article precision reached 89.2% with 75.0% recall. Only 45 of 127 predicted chronicle regions matched the reference. The obituary and ad samples are too small for reliable corpus-wide conclusions.'),
('Filtering the reading text','The three model flags overlap. Excluding all flags leaves 50,130 items and 8,202,654 normalized words. Use the explorer to compare full and unflagged results by title and date.'),
('The human audit remains frozen','The original audit recorded 115 of 140 checks without flags. The targeted follow-up identified a changed proposal, a changed work title and a missing paragraph. Preserve those observations separately until adjudicated.'),
('How to use the handover','The preceding pages summarize the earlier v2 briefing. Use the updated manuscript and methods guide for final wording. The deposit candidate excludes scan images. The private folder includes the scan-linked reader and the co-author documents.'),
('Publication decisions','Confirm creators, licences, declarations and release terms. Assign the DOI through the repository and add it to the citation and manuscript. No files have been submitted.')]:
 t(y,h,13,True,'#076B65');y-=20
 for ln in simpleSplit(body,'Helvetica',11,505):
  t(y,ln);y-=15
 y-=22
assert y>45,y
t(36,'Kyiv 1917    /    Research briefing     •     21 December 2026                                          8 of 8',9,True)
cc.save()
w.add_page(PdfReader(D/'add.pdf').pages[0])
w.write(target)
"""
target=O/'pdf/Kyiv_1917_coauthor_release_brief.pdf'
exec(compile(s,'coauthor','exec'),{'__file__':str(O/'pdf/revise_brief_phase6.py'),'target':target})
copy(target,A/'output/pdf'/target.name)
for f,n in [(C/'Methods.pdf',20),(target,8)]:
 doc=pdf.PdfDocument(f)
 assert len(doc)==n
 sheet=Image.new('RGB',(5*180,((n+4)//5)*256),'#cccccc')
 for i in range(n):
  pg=doc[i]
  if n==20:assert not list(pg.get_objects(filter=[3]))
  im=pg.render(scale=1.0).to_pil()
  if i in [0,6,7,12,14]:im.save(tmp/(str(n)+'_'+str(i)+'.png'))
  im.thumbnail((178,254));sheet.paste(im,(i%5*180,i//5*256))
 sheet.save(tmp/f'{n}.png')
