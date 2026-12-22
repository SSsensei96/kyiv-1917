import pypdfium2 as pdf
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit
from pypdf import PdfReader,PdfWriter
D=Path(__file__).resolve().parents[2]/'tmp'/'check6'
D.mkdir(parents=True,exist_ok=True)
d=pdf.PdfDocument(D.parents[1]/'backups/pre_phase6_brief/Kyiv_1917_coauthor_brief_v2.pdf')
c=Canvas(str(D/'overlay.pdf'),pagesize=d[0].get_size())
edits={
0:[(39,478,555,544,534,"Two linked text layers","The diplomatic layer records period spellings in 24,079 scan slices. Fuzzy matching connects 99.1% of items to one or more slices. The reading layer contains 57,573 items and 9,731,349 words across 832 issues. Structural checks returned 807 passes and 25 warnings. Verify quotations against the scan."),
(323,296,555,350,340,"Two completed audits","35 blind boxes and 140 Tier-1 checks. Reviewers initially recorded no flags for 115 checks. A secondary scan inspection identified discrepancies."),
(51,204,555,257,247,"Dense broadsheets","On N01â€“N03 (79.6% of words), slicing yielded lower local CER than both whole-page comparators. Against the title-matched workflow, rates were 11.28% vs. 36.84% for Kievskaya Mysl, 8.67% vs. 25.85% for Nova Rada and 7.01% vs. 13.08% for Kievlyanin."),
(51,57,555,100,90,"Reading layer","The initial audit recorded no flags for 115/140 checks (82.1%). Subsequent inspection of 16 unlinked items identified a changed education proposal and a missing paragraph. Adjudication is pending.")],
4:[(311,102,553,221,210,"Performance on edited regions","In 199 regions where reviewers edited the pre-fill, local CER was 8.61% for slices, 13.38% for whole-page Gemini 3.7 and 26.11% for the title-matched workflow. The comparison shows that the observed advantage persists on this subset. Errors shared by the models and the reference may still affect the scores.")],
6:[(40,754,555,781,772,"Reuse depends on the text layer and the research question.","The checks below document known limitations. Review highlighted cases before relying on the affected passages."),
(51,600,290,729,719,"Tier-1 audit and genre","Reviewers initially recorded no flags in 115/140 checks. They flagged segmentation in 20, reading order in 19, omissions in four and an addition in one. Of 117 linked records, 93 were exact and 24 partial. A targeted scan review of the 16 unlinked items identified additional content discrepancies. See the Phase 6 review before interpreting the counts. Genre rules agreed with 446/708 linked regions (63.0%, first ID). Item-level assessment remains open."),
(314,498,551,538,528,"2. Eight geometry shifts inspected.","Adjudicate outstanding cases and version corrections separately from the frozen reference."),
(61,366,555,397,388,"output/manuscript/Kyiv_1917_JOHD_Discussion_Draft.md","Discussion draft with Tables 1â€“3 and Figures 1â€“3. See output/phase6/Review.md for follow-up evidence.")]}
for i in range(7):
 page=d[i]
 if i in edits:
  for obj in list(page.get_objects(filter=[1])):
   x,y,x2,y2=obj.get_bounds()
   for l,b,r,t,*_ in edits[i]:
    if l-1<=(x+x2)/2<=r and b<=(y+y2)/2<=t:
     page.remove_obj(obj);break
  page.gen_content()
  for l,b,r,t,y,head,body in edits[i]:
   color={(0,323):'fef2f2',(4,311):'fef2f2',(6,61):'f8fafc'}.get((i,l),'ffffff')
   c.setFillColor('#'+color)
   c.rect(l-1,b,r-l+1,t-b,fill=1,stroke=0)
   c.setFillColorRGB(.08,.19,.29)
   c.setFont('Helvetica-Bold',9)
   c.drawString(l,y,head)
   size=9
   while True:
    lines=simpleSplit(body,'Helvetica',size,r-l-2)
    if y-len(lines)*size*1.3>b+1:break
    size-=.15
   print(i,head,round(size,2))
   c.setFont('Helvetica',size)
   for line in lines:
    y-=size*1.3;c.drawString(l,y,line)
 c.showPage()
c.save();d.save(D/'base.pdf')
w=PdfWriter()
for i,(a,b) in enumerate(zip(PdfReader(D/'base.pdf').pages,PdfReader(D/'overlay.pdf').pages)):
 if i in edits:a.merge_page(b)
 w.add_page(a)
w.write(D/'updated.pdf')
doc=pdf.PdfDocument(D/'updated.pdf')
for i in range(7):doc[i].render(scale=1).to_pil().save(D/f'p{i}.png')
