"""Build the internal Kyiv methods guide from the frozen workspace. Run with Python, reportlab and Pillow."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import simpleSplit,ImageReader
from PIL import Image
import csv,collections,json
D=Path(__file__).resolve().parent
O=D.parent
P=O.parent/'Scans and Transcription'/'processed'
B=P/'tier2_benchmark'
E=B/'evaluation_v2'
R=O/'phase6/Helium/results'
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f,delimiter='\t')
tit=list(rows(P/'metadata/titles.tsv'))
status=list(rows(P/'prereform/reading_v2/page_status.tsv'))
bytitle=list(rows(E/'by_title_metrics.tsv'))
systems={x['system']:x for x in rows(E/'summary_systems.tsv')}
seq={x['system']:x for x in rows(E/'strict_page_order_metrics.tsv')}
sweep={x['system']:x for x in rows(E/'chunk_size_sensitivity.tsv')}
g=list(rows(R/'genres.tsv'))
items={x['item_id']:x for x in rows(P/'metadata/items.tsv')}
met={(x['method'],x['genre']):x for x in rows(R/'linked_metrics.tsv')}
assert len(g)==len(items)==57573 and len(status)==3519 and sum(int(x['slices']) for x in status)==24079
W,H=595,842
L=44;U=W-2*L
for key,file in [('ser','georgia'),('bold','georgiab'),('reg','segoeui'),('b','segoeuib'),('mono','consola')]:
    fm.registerFont(TTFont(key,'C:/Windows/Fonts/'+file+'.ttf'))
c=canvas.Canvas(str(D/'Kyiv_1917_methods_v3.pdf'),pagesize=(W,H),pageCompression=1)
c.setTitle('The 1917 Kyiv press | From archival scans to a searchable corpus')
c.setAuthor('Kyiv 1917 corpus project')
ink='#142F3B'; text='#213844'; gray='#4F636B'; red='#A3382A'; teal='#076B65'; mint='#E4F1ED'; paper='#FCFAF5'; line='#CFD9D6'; pale='#F0F2EE'; white='#FFFFFF'; sand='#F9EBDE'
def box(x,y,w,h,col):
    c.setFillColor(HexColor(col));c.rect(x,H-y-h,w,h,stroke=0,fill=1)
def ln(x,y,x2,y2,col=line,sw=.7):
    c.setStrokeColor(HexColor(col));c.setLineWidth(sw);c.line(x,H-y,x2,H-y2)
def txt(x,y,s,f='reg',fs=10,col=text,a='l'):
    s=str(s);c.setFillColor(HexColor(col));c.setFont(f,fs)
    {'l':c.drawString,'r':c.drawRightString,'c':c.drawCentredString}[a](x,H-y,s)
    wid=fm.stringWidth(s,f,fs)
    if a=='l' and x+wid>W-12:print('wide',num,s)
def wrap(s,w,f='reg',fs=11):
    return simpleSplit(s,f,fs,w)
def para(x,y,w,s,fs=11,leading=15.2,f='reg',col=text):
    for z in wrap(s,w,f,fs):
        txt(x,y,z,f,fs,col);y+=leading
    return y
def scan(file,x,y,w,h,rect):
    path=B/'images'/(file+'.jpg')
    a,b,r,t=rect
    k=max(w/(r-a),h/(t-b))
    c.saveState()
    cp=c.beginPath();cp.rect(x,H-y-h,w,h);c.clipPath(cp,stroke=0)
    crop=Image.open(path).crop((a,b,r,t))
    c.drawImage(ImageReader(crop),x+(w-(r-a)*k)/2,H-y-h/2-(t-b)*k/2,(r-a)*k,(t-b)*k)
    c.restoreState()
def page(n,section,title,lead):
    global Y,num
    num=n
    box(0,0,W,H,paper)
    c.bookmarkPage('p'+str(n));c.addOutlineEntry(title,'p'+str(n))
    txt(L,35,'KYIV   /   1917      •      METHODS     03','b',9,teal)
    txt(W-L,35,section.upper(),'b',9,red,'r')
    ln(L,46,W-L,46,ink,1.05)
    fs=min(25.3,24.9*U/fm.stringWidth(title,'bold',24.9))
    txt(L,84,title,'bold',fs,ink)
    Y=para(L,110,U,lead,12.3,17.3,'ser',gray)+11
def sub(s):
    global Y
    txt(L,Y+10,s,'b',13.2,teal);Y+=29
def p(s):
    global Y
    Y=para(L,Y,U,s)+11
def small(s):
    global Y
    Y=para(L,Y,U,s,9.35,13.3,'reg',gray)+10
def note(head,s,warm=False):
    global Y
    h=43+14.4*len(wrap(s,U-29,'reg',10.55));box(L,Y-8,U,h,sand if warm else mint)
    box(L,Y-8,2.5,h,red if warm else teal)
    txt(L+13,Y+10,head,'b',11.3,red if warm else teal)
    para(L+13,Y+28,U-29,s,10.55,14.4)
    Y+=h+11
def table(head,data,widths,left=1,fs=10,hh=24,hi=()):
    global Y
    widths=[v*U/sum(widths) for v in widths]
    Y-=5
    for j,row in enumerate([head]+data):
        assert len(row)==len(widths)
        box(L,Y,U,hh,ink if j==0 else mint if j in hi else pale if j%2 else white)
        x=L
        for k,(z,w) in enumerate(zip(row,widths)):
            f='b' if j==0 or j in hi or k==0 else 'reg'
            size=min(fs if j else fs-.25,(w-12)/max(.01,fm.stringWidth(str(z),f,1)))
            if size<7.3:print('tiny',num,z,round(size,1))
            txt(x+6 if k<left else x+w-6,Y+hh*.5+size*.34,z,f,size,white if not j else teal if j in hi else ink,'l' if k<left else 'r')
            x+=w
        Y+=hh
    ln(L,Y,W-L,Y);Y+=20
def end(source):
    print(num,round(Y))
    if Y>775:print('overflow',num,Y)
    ln(L,778,W-L,778)
    para(L,792,U,source,8.4,10.4,'reg',gray)
    txt(L,821,'RESEARCH COPY     /     21 DEC 2026','b',8,teal)
    txt(W-L,821,'%02d    /    20'%num,'b',8.6,ink,'r')
    c.showPage()
def pct(a):return f'{float(a)*100:.2f}%'
def count(a):return f'{int(a):,}'
def code(lines):
    global Y
    for a in lines:
        txt(L,Y,a,'mono',10.1,ink);Y+=15
    Y+=9
num=1
c.bookmarkPage('p1');c.addOutlineEntry('The 1917 Kyiv press','p1')
box(0,0,W,H,ink)
txt(L,50,'CORPUS METHODS      /      THIRD EDITION','b',10,'#A8DED0')
txt(W-L,50,'21 DEC 2026','b',10,white,'r')
ln(L,66,W-L,66,'#7B9B9F')
txt(L,136,'The 1917 Kyiv press','bold',43,white)
para(L,177,490,'From archival downloads to a searchable corpus of Russian and Ukrainian newspapers',19,26,'ser','#E5EDE8')
cover='kyiv1917-N03-19170328-i002-p01'
scan(cover,0,252,W,287,(0,0,1966,949))
txt(L,559,'Нова Рада     /     Issue 2, page 1     /     28 March 1917, Old Style     /     Masthead detail','reg',9.4,white)
for xx,a,b in [(44,'832','issues'),(164,'3,519','pages'),(282,'57,573','text items'),(408,'9.73 M','normalized words')]:
    txt(xx,630,a,'bold',24,white);txt(xx,651,b,'reg',10.8,'#A8DED0')
ln(L,687,W-L,687,'#7B9B9F')
para(L,717,494,'How the collection was assembled, how its text was checked and what the evidence supports for historical research.',14,20,'ser',white)
txt(L,797,'SCORING V2     /     FROZEN AUDITS     /     HELIUM GENRE LABELS','b',8.8,'#A8DED0')
c.showPage()

page(2,'Reader’s guide','What is finished?','The corpus is built. The comparison of six optical character recognition (OCR) workflows, the two human audits and the full genre classification run are complete.')
p('A defensible first release can describe the evidence at each stage and preserve an open list of known defects. The work that remains concerns how to describe and distribute this snapshot. It does not require another full transcription or a new 600-item annotation exercise.')
small('Terminology   /   Tier-1 is the normalized corpus of text items. Tier-2 is the smaller scan-linked reference. Diplomatic text retains period spelling. A slice is a stored transcription unit, a region is a box on an image and an item is a segment of reading text.')
sub('How to use this guide')
for n,stop,h,d in [(3,4,'Collect the newspapers','Archive downloads, dates, title selection and local image coverage.'),(5,7,'Build two linked text layers','Page geometry, transcription, normalization, repair and identifiers.'),(8,11,'Measure OCR performance','Reference regions, six workflows, matching, reading order and intervals.'),(12,13,'Check the reference itself','Blind transcription, adjudication and the effect of a moved boundary.'),(14,15,'Inspect the reading text','Human decisions and a separate scan recheck of 16 unlinked items.'),(16,18,'Classify and filter items','Rules, Helium, genre agreement, flags and extraction counts.'),(19,20,'Reuse and release the data','Worked lookup, source files, reproducibility and a publication checklist.')]:
    ln(L,Y-5,W-L,Y-5)
    txt(L,Y+12,'%02d–%02d'%(n,stop),'b',11,red)
    txt(L+64,Y+12,h,'b',11.6,ink)
    txt(L+64,Y+28,d,'reg',10.2,gray)
    c.linkRect('',f'p{n}',(L,H-Y-34,W-L,H-Y+6),relative=0,thickness=0)
    Y+=46
Y+=14
note('A stopping rule for the first paper','Report the measured results with their denominators. Disclose the disputed passages and the coverage of the images. Publish a versioned package once permissions, authorship and repository details are settled. More accurate genre models can follow in a later release.')
small('The edition number belongs to this guide. It does not change scoring v2, the frozen reference or either human decision file. The contents above and the PDF bookmarks provide navigation.')
end('Project record   •   README.md, output/phase5_action_log_2026-12-21.md and output/phase6_action_log_2026-12-21.md.')

page(3,'Acquisition   /   01','From archive catalogues to local files','The source archives delivered two different objects. One supplied issue PDFs. The other served individual photographed pages at several zoom levels.')
sub('1   Download issue PDFs from the Ukrainian national library')
p('The downloader for the Vernadsky National Library of Ukraine (NBUV) reads the IRBIS catalogue, decodes Windows-1251 pages and collects document identifiers and issue numbers. It resolves several link formats, pads the document identifier to eight digits and builds the corresponding issue PDF address.')
p('The downloader uses six workers by default. It retries interrupted requests and streams each response to a temporary file. A PDF signature and a minimum-size check catch obvious failures. A completed file replaces the temporary copy, so a resumed run can skip existing files.')
code(['irbis-nbuv.gov.ua/E_LIB/PDF/{document_id}/{issue}.pdf'])
sub('2   Download individual page images from GPIB')
p('The State Public Historical Library of Russia (GPIB) hosts the historyrussia.org collections. The crawlers follow collection pagination, open each issue viewer and recover ordered page IDs. They inspect viewer metadata and image links when the first pattern fails. For each page they first request zoom 8, then try alternative levels if necessary.')
p('The scripts preserve the order of the viewer pages, retain the JPEGs and check response size before resuming a download. This order can include wrappers, supplements or blank leaves. Printed numbers must be read on the image when citing a page.')
code(['historyrussia.org/pages/{page_id}/zooms/{zoom}'])
sub('3   Preserve the source image')
p('For a PDF page with a single suitable embedded JPEG, the pipeline extracts the image stream directly. Complex pages can be rendered at 300 dpi. This avoids unnecessary resampling of small type. The raw scan, historical transcription and cleaned working text live in separate folders.')
note('Archive provenance','N01, N04 and N05 draw on NBUV. N02 combines library and local material. N03, N06 and N07 use GPIB images. A successful download establishes file availability. Scan completeness and legibility require separate checks.')
end('Acquisition scripts   •   pipeline_scripts/01_acquisition/   •   download_irbis.py, download_nova_rada.py and download_znamya_truda.py.')

page(4,'Collection   /   02','Seven newspapers, two calendars','The comparison covers 1 March to 1 November 1917 in the Julian calendar, equivalent to 14 March to 14 November Gregorian. One undated N05 issue is retained.')
p('The working selection retained 832 of 1,163 source issue records. Dates follow the printed Old Style convention, with a 13-day offset for Gregorian dates in this period. The two edition series of Kievskaya Mysl are tracked separately.')
data=[]
for t in tit:
    z=[x for x in status if x['issue_id'].startswith('kyiv1917-'+t['title_id']) and x['scan_status']=='located']
    data.append([t['title_id'],t['title_original'],t['language_iso'],t['issue_count'],t['page_count'],count(t['item_count']),count(t['word_count']),str(len(z))])
table(['ID','Printed title','Lang.','Issues','Pages','Items','Words','Located'],data+[['All','Seven titles','',832,'3,519','57,573','9,731,349',894]],[34,143,38,42,43,52,71,52],3,9.5,24,[8])
small('Located counts pages with a usable file locator. Word totals describe the normalized reading layer. Language denotes the principal language of each newspaper. Embedded quotations and advertising can switch language.')
sub('Political and temporal coverage')
p('The selection spans a Russian monarchist-conservative daily (N01), a Russian liberal paper (N02), Ukrainian liberal, Socialist-Revolutionary and Social Democratic titles (N03–N05), a Menshevik-dominated united committee paper (N06) and a Bolshevik committee paper (N07). Their publication spans differ. Compare overlapping weeks when studying change over time.')
sub('Why there are three different scan counts')
p('The original inventory matched local paths for 427 issues. A later page-level check found at least one locator for 416 issues and all expected pages for 108. Among the 3,519 pages, 894 are located, 1,655 lack a local link, 926 have a missing image and 44 lack page images in the linked source.')
note('What “located” means','A numbered image file or a PDF with the expected page count passed the locator check. It remains possible for a local file to show the wrong leaf. The 894 located pages describe this workspace, not the number originally transcribed.')
end('Inventory   •   processed/metadata/titles.tsv, issues.tsv and processed/prereform/reading_v2/page_status.tsv. All processed paths are relative to Scans and Transcription/.')


page(5,'Transcription   /   03','How the page was divided','A newspaper column can curve across the height of a bound page. A fixed grid can cut through words even when the column count is correct.')
sub('Find the printed area before choosing cuts')
p('Measurements in the project calibration notes show margins varying from 109 to 182 pixels. The scripts estimate skew from vertical printer rules, with text-row projections as a fallback. Local horizontal bands vote on likely gutters. This reduces the effect of page curvature and uneven lighting.')
p('Operators inspected preview overlays before transcription. The scripts could isolate the masthead, preserve a wide banner across columns and split a long column near a low-ink row. Overlap protects lines at a cut. It also creates repeated text to reconcile later.')
sub('Three ways to read the same schematic page')
for j,(label,detail) in enumerate([('Horizontal bands','Cuts cross column order'),('Column crops','Read down each column'),('Tier-aware blocks','Respect a horizontal break')]):
    x=L+j*174
    box(x,Y,154,128,white)
    box(x+10,Y+9,134,13,ink)
    for col in range(3):
        for k in range(18):
            if j==2 and k==10:continue
            box(x+10+col*46,Y+29+k*5,40 if k%5 else 31,1.5,'#A8B5B4')
    if j==0:
        for k in (57,86):
            ln(x+5,Y+k,x+149,Y+k,red,2)
    else:
        for k in (53,99):ln(x+k,Y+24,x+k,Y+(77 if j==2 else 119),teal,1.8)
        if j==2:
            ln(x+6,Y+80,x+148,Y+80,red,2)
            ln(x+78,Y+82,x+78,Y+118,teal,1.8)
    txt(x,Y+145,label,'b',10.6,ink);txt(x,Y+159,detail,'reg',9.5,gray)
Y+=188
sub('The production records vary by title')
p('Early N01 and N02 files include six overlapping horizontal bands. N03 files often contain a header and subdivided columns. N04 and N05 usually preserve four columns, sometimes with a separate head. N07 stores three column records per page. The N06 workflow compares staggered passes before storing one assembled record per page.')
note('How to interpret a slice','The 24,079 count refers to stored transcription units. It cannot be read as the number of model calls. Later N01 code supports recursive layout cuts and advertisement handling. The historical files predate some of those options.')
end('Geometry   •   pipeline_scripts/02_slicing_and_transcription/   •   preview_slices scripts, title-specific transcription scripts and the archived Markdown headings.')

page(6,'Transcription   /   04','What the two text layers preserve','A historian searching across spelling reforms and a reader checking a quotation need different representations of the same page.')
sub('Stage 1   /   Read the historical spelling')
p('The vision-language model receives a crop and instructions to preserve printed forms, line breaks and uncertain readings. The workflows use cached responses so interrupted processing can resume. They check long repeats, output limits and cut markers. For example, N06 compares two passes offset by 400 pixels with 160-pixel overlap and logs disagreements.')
data=[]
for t in tit:
    n=sum(int(x['slices']) for x in status if x['issue_id'].startswith('kyiv1917-'+t['title_id']))
    data.append([t['title_id'],t['title_translit'],t['columns_typical'],count(n),t['ocr_model_default'].replace('gemini-','').replace('-flash',''),t['cleaning_model'].split()[0].replace('gemini-','').replace('-flash','')])
table(['ID','Newspaper','Columns','Stored units','OCR','Cleaning'],data,[37,151,67,80,58,94],2,9.8,22)
small('Numeric entries are the project’s recorded Gemini Flash defaults. N02 used a legacy OCR workflow and DeepSeek for cleaning. Defaults are provenance labels rather than a per-request version guarantee.')
sub('Reassemble the reading text')
p('The cleaning pass joins overlap seams, removes technical slice labels, reconnects paragraphs and reconstructs the sequence of articles. Rules and model instructions differ by language. The reading output is stored separately so users can return to the archived transcription.')
table(['Printed form','Reading form','Editorial policy'],[['Кіевъ','Киев','Russian spelling after the reform'],['Временнаго','Временного','Modernized Russian ending'],['соціялістичний','соціялістичний','Preserve period Ukrainian vocabulary'],['ґ','ґ','Preserve the Ukrainian letter']],[118,118,266],3,10,22)
small('Ukrainian passages retain period grammar and vocabulary while selected archaic glyphs are regularized. Russian quotations within a Ukrainian issue require language-sensitive treatment.')
end('Model inventory   •   processed/metadata/titles.tsv and reading_v2/page_status.tsv. Cleaning prompts and scripts are archived in pipeline_scripts/03_cleaning_and_modernization/.')

page(7,'Curation   /   05','Repairs, identifiers and alignment','A stable identifier lets a reader retrieve the same record across formats. Whether two records describe the same passage is a separate question.')
sub('Preserve before repairing')
p('The curation workflow retained the original files and wrote repairs to an overlay. A model reprocessed 51 failed pages. Deterministic cleanup removed four slice headings, normalized 1,666 residual pre-reform characters and removed 1,646 repeated blocks. A 50-case spot check found the snippets in source files. It did not verify that each deletion was justified.')
p('All 832 normalized XML issues parse. The diagnostics classify 807 as passing and 25 with calendar or metadata warnings. XML structure and marker checks can detect broken records, but they cannot certify that every sentence survived.')
sub('Read an identifier from left to right')
code(['kyiv1917-N03-19170713-i087-p03-a006'])
table(['Part','Meaning','What can be joined'],[['N03','Newspaper','Title, language and archive metadata'],['19170713-i087','Julian date and issue','Issue XML and historical transcription'],['p03','Logical page','Scan locator and page status'],['a006','Normalized item','JSONL, item metadata and Helium label'],['s…  /  r…','Slice or region suffix','Source extraction or reviewed layout box']],[112,150,245],3,9.8,22)
p('Page-local matching folds spelling variants and tests word and three-word sequence overlap in both directions. This can associate short items with long slices or a slice with a long item. It yields at least one link for 57,060 of 57,573 items (99.1%). The remaining 513 have no such link.')
note('A separate diplomatic reading copy','The reading_v2 copy marks 48 service failures on 10 pages and 119 cut markers on 74 pages in 70 issues. Nine pages have no surviving text. It trims 6,397 tokens at 156 exact same-page seams, requiring at least 20 tokens, 120 characters and ten distinct tokens. The comparison on page 10 uses the original slices.')
end('Curation   •   pipeline_scripts/04_corpus_curation_and_alignment/   •   build_tier1_corpus.py, repair_corpus_issues.py, build_prereform_layer.py and build_reading_v2.py.')

page(8,'Reference design   /   06','How 49 pages became a benchmark','The team sampled pages and then marked regions within them. Each page can contain many regions, and a long article can span several boxes.')
sub('Select pages across titles and dates')
p('The selection script filters dated, scan-available issues that passed quality checks. For each newspaper it chooses a consecutive page pair from one issue and five additional pages from five other issues spread across date quantiles. This yields 42 issues and 49 pages. Of those pages, 42 are numbered 1–3 and seven are later pages.')
sub('Draw, transcribe and review regions')
p('A layout model proposed regions. Gemini 3.7 Flash supplied historical crop text. The curator checked boxes, text, genre, reading order and continuations against scans in the browser editor. Separate columns can share one item. Cross-page continuations carry group identifiers. Commercial advertising was grouped for layout and masking.')
table(['Region type','Reviewed','Linked','Distinct items','Use'],[['Editorial',763,698,444,'Diplomatic text scoring'],['Advertising',55,10,27,'Layout and input masking'],['All regions',818,708,471,'PAGE XML and COCO']],[95,67,54,87,191],1,10,25,[3])
small('The final column describes use. Linkage can be many-to-many. Of seven regions listing multiple IDs, five are ads. Thirty editorial links were cleaned and seven duplicate region identifiers were repaired.')
sub('Preserve the original pre-fill')
p('A December 5 snapshot makes it possible to distinguish 564 editorial regions with unchanged text from 199 with edits. Unchanged text can coexist with a changed boundary. That distinction motivated the independent audit on pages 12–13.')
small('On edited boxes, slices scored 8.61% local CER and whole-page 3.7 scored 13.38%. On unchanged boxes the rates were 7.08% and 8.10%. This split cannot detect errors shared by both the model and reviewer.')
note('Boundaries of the evaluation','The 763 editorial regions supply 117,742 scoring tokens and 866,614 characters. The other 3,470 corpus pages have text items without reviewed layout boxes. The study evaluates transcription. It makes no claim about automatic box detection accuracy or intersection over union.')
end('Reference   •   processed/tier2_benchmark/   •   sample_manifest.tsv, regions.tsv, page_xml/, coco_layout.json and page_xml_prefill_snapshot_2026-12-05/.')

page(9,'Measurement   /   07','What a character error rate measures','A comparison starts with a reference, a candidate and a choice of unit. The benchmark compares historical spelling against historical spelling.')
sub('Prepare both strings under scoring v2')
p('Join syllabic line-end hyphens, standardize whitespace and remove Markdown table pipes and alignment markup at scoring time. Keep the PAGE XML unchanged. Count Unicode code points, including internal spaces, for characters. Words are whitespace tokens, so punctuation can change the word score.')
sub('Count the least costly sequence of edits')
p('A deletion, insertion or substitution costs one. A match costs zero. Levenshtein distance is the minimum total cost. Divide the summed edits by the summed reference length in the same units. Repetition can produce a rate above 100%.')
table(['Illustrative text','String','Character units','Word units'],[['Reference','миръ и хлѣбъ',12,3],['Candidate','мир и хлебъ',11,3],['Error rate','Two changed words','2 / 12 = 16.67%','2 / 3 = 66.67%']],[111,149,125,121],2,10.2,24,[3])
small('The candidate drops the hard sign in миръ and substitutes е for ѣ. The normalized spelling would be a misleading reference for this recognition task.')
sub('Local matching versus sequential reading')
p('Split each box near 250 characters at word boundaries and merge a short tail. Search the same page for each piece. Short pieces use fuzzy partial matching. Above 220 characters the algorithm tests 80-character probes and evaluates nearby candidate spans. The search is heuristic. Word error uses the same character-selected spans.')
p('Local CER divides summed piece distances by full prepared box lengths, retaining 2,837 separator characters omitted between pieces at this setting. Page CER compares complete strings in recorded order. A local match can reuse a span, so duplication and order need separate checks.')
note('Example   /   Assume spaces carry no cost','If the reference reads ABC DEF and the output reads DEF ABC ABC, both reference pieces can be located exactly. One third of the output is unused. Sequential scoring also penalizes the reversal.')
end('Scoring   •   pipeline_scripts/05_tier2_benchmark_and_annotator/scoring_v2.py and evaluate_diplomatic_boxlevel.py. The example strings are illustrative.')

page(10,'Results   /   08','Six workflows on the same pages','The archived slices have the lowest pooled local character error. Whole-page Gemini 3.7 preserves continuous page order much better.')
order=[('stage1','Stage-1 slices'),('vlm_37','Whole page 3.7'),('tess_box','Tesseract, crops'),('vlm_matched','Title-matched'),('vlm_25','Whole page 2.5'),('tess_page','Tesseract, page')]
data=[]
for k,name in order:
    a=systems[k];b=seq[k]
    data.append([name,pct(a['dip_cer_micro']),pct(a['dip_wer_micro']),pct(b['strict_page_cer_micro']),pct(b['page_bow_recall_micro']),pct(a['extra_text_all49']) if a['extra_text_all49'] else '—'])
table(['Workflow','Local CER','Local WER','Page CER','BoW recall','Uncovered'],data,[129,72,75,72,78,78],1,9.8,25,[1,2])
small('CER is character error rate. WER is word error rate. Both local columns use 250-character targets except for direct scoring of human crops. BoW denotes bag of words. The dash indicates a measure inapplicable to the crop workflow.')
sub('How the inputs differ')
p('Whole-page vision models and full-page Tesseract receive images with advertising regions masked. Tesseract 5 uses orus or ukr+orus, page segmentation mode 1 on pages and mode 6 on human-defined crops enlarged twofold. Those crops give it manual layout assistance. Stage-1 scores use archived diplomatic outputs with project-specific ad exclusions.')
p('The title-matched Gemini run uses Flash 3.8 for N01, 3.7 for N06 and 2.5 elsewhere. Two N02 repetitions at temperature zero prompted a 0.25 retry. On the identical 47-page subset excluding both, title-matched local CER was 15.09% versus 7.86% for slices. Matching model names leaves other input and prompt differences.')
small('For slices and whole-page 3.7 respectively, the equal-title mean CER is 7.02% and 7.19%. Weighting title CER by normalized corpus word shares gives 7.89% and 12.44%. The local CER column above instead pools edits and reference characters.')
sub('How much text was recovered?')
p('Bag-of-words recall sums the smaller reference and output counts for each token on each page, then divides total matches by total reference tokens. Precision uses output tokens instead. Their harmonic mean is F1. Slices reach 82.55% F1, compared with 88.31% for whole-page 3.7.')
small('A box counts as found at local CER ≤ 50%. Of 51 Stage-1 misses, four were found elsewhere in the issue, twelve were masthead or service regions and 35 remained unexplained. Uncovered output can include ad text, duplicates and other unmatched material.')
end('Evaluation v2   •   summary_systems.tsv, strict_page_order_metrics.tsv, matched_vlm_runaway_sensitivity.json and stage1_missed_boxes_audit.tsv. Pretrained models were evaluated without supervised training on these pages.')

page(11,'Results   /   09','Why the ranking changes','The three largest titles supply 79.6% of corpus words. Large gains on a few dense pages can outweigh smaller losses on many compact pages.')
table(['Title','Columns','Boxes','Slices','Page 3.7','Matched','Page Tesseract'],[[x['title_id'],tit[j]['columns_typical'],x['boxes'],pct(x['stage1_cer']),pct(x['vlm_37_cer']),pct(x['vlm_matched_cer']),pct(x['tess_page_cer'])] for j,x in enumerate(bytitle)],[49,62,53,70,77,73,105],1,9.6,20,[1,2,3])
small('Local CER by title. Whole-page 3.7 has fewer local edits on 37 of 49 pages. Slices have 66,047 edits overall against 86,349 for 3.7. Omitting N02 narrows their pooled rates to 6.46% and 6.57%.')
sub('Longer passages require more continuity')
x0=L+32;y0=Y+110
for val in [0,5,10,15,20,25]:
    y=y0-val*4.6;ln(x0,y,410,y);txt(x0-6,y+3,str(val)+'%','reg',8,gray,'r')
for j,key in enumerate(['c125','c250','c500','c1000','full_box']):
    txt(x0+j*81,y0+15,['125','250','500','1,000','Full box'][j],'b',9,ink,'c')
for k,color,label in [('stage1',teal,'Slices'),('vlm_matched',gray,'Matched'),('vlm_37',red,'Page 3.7')]:
    pts=[(x0+j*81,y0-float(sweep[k][key+'_cer_micro'])*460) for j,key in enumerate(['c125','c250','c500','c1000','full_box'])]
    for a,b in zip(pts,pts[1:]):ln(*a,*b,color,1.9)
    for x,y in pts:
        c.setFillColor(HexColor(color));c.circle(x,H-y,2.7,stroke=0,fill=1)
    txt(418,y+3,label+'   '+pct(sweep[k]['full_box_cer_micro']),'b',9.1,color)
Y=y0+39
small('Pooled local CER at five equally spaced test settings. The crossover occurs between 500 and 1,000 characters. At 1,000, slices score 10.83% versus 9.87% for 3.7.')
sub('Paired differences in pooled local CER')
table(['Slices minus comparator','Difference','Approx. 95% interval'],[['Whole-page 3.7','−2.34 pp','−5.70 to +0.93 pp'],['Title-matched','−9.94 pp','−14.77 to −4.80 pp'],['Full-page Tesseract','−32.66 pp','−40.10 to −25.33 pp']],[218,110,171],1,9.7,19)
small('Within each title, resample six issues with replacement, keeping paired pages and systems together. Recompute pooled differences 10,000 times (seed 1917). The 3.7 interval includes zero. Title, density, scan quality and processing choices vary together.')
end('Source   •   evaluation_v2/by_title_metrics.tsv, chunk_size_sensitivity.tsv and box_level_scores.tsv. Paired bootstrap code in output/review_checks.py. pp = percentage points.')


page(12,'Independent audit   /   10','How reliable is the reference?','A curator checking a plausible machine transcription can overlook an error. A second reader transcribed a sample from the scans without seeing the pre-fill.')
sub('Define the population before drawing the sample')
p('Of 564 unchanged editorial boxes, 238 were non-masthead regions containing 15–95 original tokens. Their scoring lengths comprise 95,010 characters and 12,387 tokens, or 11.0% of reference characters. Five whole boxes per newspaper were sampled with seed 1917. The 35 boxes span 24 pages in 23 issues.')
p('The second reader received crops and page context. A SHA-256 digest locked the returned readings before comparison. The original curator checked all 163 differing word spans against the scans. One box matched exactly. The recorded decisions attributed 96 differences to blind-reader slips, 55 to pre-fill errors and 12 to ambiguous print.')
sub('Reconstruct each box before counting edits')
p('Recombine accepted readings and calculate the distance once per box to avoid counting adjacent word splits twice. Use the cleaned frozen reference length as denominator. The main estimate retains the original reading for ambiguous print. A sensitivity estimate adopts the blind reading instead.')
table(['Quantity','Weighted CER','95% interval, CER','Weighted WER'],[['Before adjudication','2.653%','1.174–4.587%','8.607%'],['Residual reference error','1.742%','0.335–3.618%','3.655%'],['Adopt ambiguous readings','1.775%','0.410–3.631%','4.160%'],['Blind-reader changes','0.878%','0.611–1.236%','4.448%']],[174,99,127,106],1,9.6,24,[2])
small('The primary WER interval is 1.963–5.680%. The pooled sample has 437 character edits in 14,075 characters (3.105%) and 95 token edits in 1,913 tokens (4.966%).')
small('For example, N07 contributes 7,392 of 95,010 eligible characters. Its raw sample disagreement is 378/2,178. Multiplying these ratios gives its contribution of about 1.35 percentage points to the 2.653% weighted disagreement.')
note('Why the weighted estimate differs','Divide sampled edits by sampled length within each title, then weight the seven rates by eligible character shares for CER or token shares for WER. Resample five whole boxes within each title 10,000 times with seed 1917. The intervals are approximate. Longer boxes, mastheads and edited regions fall outside this inference.')
end('Independent audit   •   tier2_benchmark/phase3_blind_check/   •   phase3_summary_v2.json, phase3_blind_check_report.md and phase3_adjudications_final_20261221.json.')

page(13,'Independent audit   /   11','A boundary moved, the text stayed fixed','In the first issue of Голос социал-демократа, the lower edge of a box moved down 248 pixels after the initial transcription.')
x=L;w=185;h=w*705/316;top=Y
scan('kyiv1917-N07-19170314-i001-p01',x,top,w,h,(832,751,1148,1456))
split=top+h*457/705
ln(L-4,split,L+w+7,split,red,2)
ln(L-4,top+h,L+w+7,top+h,teal,2)
tx=L+209
txt(tx,top+11,'SAMPLE 28     /     N07     /     14 MARCH','b',9.3,teal)
yy=para(tx,top+39,294,'The scan at left shows the full reviewed box. The red line marks the bottom of the original crop. The green line marks the revised boundary.',10.9,15.6)
yy=para(tx,yy+14,294,'The recorded text breaks off at «международ». The scan continues below it. The blind transcription exposed the missing lines when the reader saw the enlarged crop.',10.9,15.6)
txt(tx,yy+37,'357 of 437','bold',24,ink)
yy=para(tx,yy+57,294,'reference character edits came from this one region. It accounts for 81.7% of the edits and 40 of 95 token edits.',10.9,15.6)
txt(tx,split+4,'Original height     457 px','b',10.5,red)
para(tx,split+31,294,'Keep the region in the primary result. Omitting it as a diagnostic leaves 80 edits in 13,408 characters. The weighted rate becomes 0.473% CER and 2.631% WER across 34 boxes.',10.6,15)
txt(tx,top+h+3,'Revised height     705 px','b',10.5,teal)
Y=top+h+33
sub('What the geometry inspection established')
p('The team inspected eight priority shifts. Four concerned short headings or datelines, two were width trims and one was this expanded box. The remaining case, N02 issue 240, page 3, r015, gained 58 pixels in width and merits a text check. A revised box should trigger renewed reading of its edges.')
small('Keep the frozen benchmark alongside any corrected version. A layout can be geometrically accurate while its transcription remains incomplete.')
end('Image   •   kyiv1917-N07-19170314-i001-p01-r006, local GPIB scan. Coordinates in source pixels. See output/geometry_8_priority_report.md and geometry_priorities.tsv.')

page(14,'Reading layer   /   12','Checking the text historians search','The normalized layer needs its own test. A faithful historical spelling and a correct modernized spelling can differ even when neither contains an error.')
p('The project sampled ten regions and ten normalized items per title using seed 1917. The resulting 140 checks cover 45 benchmark pages. Seven identical item IDs appear in both directions. Region-to-item review seeks omissions. Item-to-scan review asks where the published text occurs on the page.')
p('The reviewer could display neighboring regions attached to the same item. Of the 70 item-to-scan checks, 16 had no region link and five linked to layout-only ads. For those records the scan was essential. The table summarizes the original 140 saved decisions.')
table(['Recorded decision','Region to item','Item to scan','Total','Share'],[['Checks',70,70,140,'100%'],['No recorded error',63,52,115,'82.1%'],['Segmentation',4,16,20,'14.3%'],['Reading order',3,16,19,'13.6%'],['Omission',3,1,4,'2.9%'],['Unsupported addition',0,1,1,'0.7%'],['Normalization, names or numbers',0,0,0,'0.0%']],[186,94,91,54,58],1,9.4,24,[2])
small('Flags overlap. N01 and N06 each had 17/20 unflagged, N02, N04 and N05 each had 18/20, N07 had 15/20 and N03 had 12/20. These are observations in the original sample.')
sub('Links and text quality answer different questions')
p('Of 117 linked checks, the reviewer judged 93 exact and 24 partial, with no incorrect links recorded. Among the other 23 checks, three were classed as absent from Tier-1 and 20 as other unlinked material. An item can be correctly located yet contain a transcription error.')
note('Why the word “recorded” matters','Every one of the 16 unlinked items received both structural flags. The follow-up inspection on page 15 found examples of coherent short notices and separate text discrepancies. The original 82.1% is a record of audit decisions, not a corpus-wide guarantee of fidelity.',True)
end('Human decisions   •   output/Tier1_audit_sample.tsv, tier1_human_audit_report.md and tier1_human_audit_decisions_final_20261221.json. Frozen decision SHA-256 begins B907DDEF.')

page(15,'Reading layer   /   13','Following an error back to the scan','A targeted secondary inspection examined all 16 unlinked items. It traced two changed readings to Stage-1 and a missing paragraph to a disagreement between passes.')
sub('Nova Rada   /   13 July 1917   /   Issue 87, page 3')
scan('kyiv1917-N03-19170713-i087-p03',L,Y-4,218,117,(130,1357,401,1502))
txt(L+234,Y+10,'T1-054     /     ITEM a006','b',9.4,teal)
para(L+234,Y+32,271,'The scan and reviewed region read “одсунути українські курси”. Both the archived OCR and Tier-1 say “одсунути розгляд бюджету”. The proposal changes from deferring Ukrainian courses to deferring consideration of a budget.',10.55,14.5)
Y+=145
scan('kyiv1917-N03-19170713-i087-p03',L,Y-4,218,119,(130,1843,401,1991))
txt(L+234,Y+10,'T1-055     /     ITEM a011','b',9.4,teal)
para(L+234,Y+32,271,'The title of a hymn runs over a line break. The scan and reviewed transcription read “До України”. The archived OCR and normalized item read “Дні України”. The spelling conversion inherited the discrepancy.',10.55,14.5)
Y+=150
sub('Znamya Truda   /   11 May 1917   /   Issue 41, page 2')
p('In T1-120, item a001 jumps from “возможно больше” to “Но тем энергичней”. The image includes an intervening paragraph about the election campaign. The comparison log marks an empty reading on the first pass and preserves the paragraph in the second. This narrows the investigation without assigning the loss to a particular processing step.')
note('Separate evidence from adjudication','These AI-assisted checks are follow-up observations. The original decisions and reference remain intact. A curator can record a new decision for each case in a dated correction file. Selecting suspicious cases does not support a revised population error rate.',True)
small('The same review found several short local notices in coherent order within larger regions. A missing link can reflect the difference between a column-sized reference and an item-sized text.')
end('Scan details   •   kyiv1917-N03-19170713-i087-p03-r002, GPIB. Evidence and proposed dispositions for all 16 cases are in output/phase6/Review.md and Review.html.')

page(16,'Genre metadata   /   14','How Helium labelled the corpus','The original rules and the second classifier assign a genre to each normalized text item. Both sets of labels remain available under the same item ID.')
sub('Start with a reproducible baseline')
p('The corpus builder applies a sequence of bilingual regular expressions. Article serves as a fallback, producing 37,331 article labels (64.8%). Human genre labels in the image benchmark instead apply to regions. To compare the two, link a region to the first item in its recorded ID list.')
sub('Apply one fixed instruction to every item')
p('The project ran gemini-helium over the complete normalized texts. Each input row had a temporary number and the text, with the headline added if absent. The prompt withheld existing labels, IDs and images. It asked the model to classify each row independently, choose one dominant purpose and return compact codes.')
table(['Code','Primary genre','Decision cue in the prompt'],[['A','Article','Sustained report, argument, speech, essay or fiction'],['T','Telegram','Wire or dispatch cues beyond a date alone'],['C','Chronicle','Local digest, short event report or community notice'],['D','Advertisement','Offer, classified, theatre listing or promotion'],['O','Obituary','Death, funeral or memorial announcement'],['S','Service','Subscription, imprint or administrative information'],['M','Masthead','Title, date, page number or running header alone']],[49,116,330],3,9.7,22)
sub('Validate the response before accepting a group')
p('The runner groups up to 40 texts at a target ceiling of 42,000 characters. It requests a JSON array with minimal thinking and a 2,048-token output limit. A count, sequence or code error leaves the group pending. The SQLite checkpoint records 1,963 accepted calls and 101 invalid responses. The final export has zero pending items.')
small('No supervised model was trained. The optional 600-item review supplied no evaluation labels. The review uses existing human region annotations. The recorded model name does not identify a fixed backend revision.')
end('Inference   •   output/phase6/Helium/helium.py and results/settings.json, progress.sqlite, genres.tsv and summary.json. Original rule code in build_tier1_corpus.py.')

page(17,'Genre evaluation   /   15','Which labels improved?','Across 708 linked regions, agreement rose from 446 (63.0%) to 553 (78.1%). Helium gained 179 correct assignments and lost 72 that the rules got right.')
data=[]
for y in ['article','telegram','chronicle','advertisement','obituary','service','masthead']:
    a=met['helium',y];r=met['regex',y]
    data.append([y.title(),a['support'],a['predicted']]+[f'{100*float(x):.1f}%' for x in [a['precision'],a['recall'],r['f1'],a['f1']]])
table(['Genre','Human','Model','Precision','Recall','Rule F1','Helium F1'],data,[114,55,53,71,63,64,79],1,9.7,24,[1,2])
small('Precision divides correct predictions by model predictions. Recall divides correct predictions by human labels. F1 is their harmonic mean. Macro-F1 gives each class equal weight and rises from 0.328 to 0.740. Five obituary examples give little information about rare failures.')
sub('The result survives two changes in counting')
p('Excluding seven multi-ID regions gives 547/701 matches for Helium and 445/701 for rules. Expanding all links, excluding 20 items linked to conflicting manual genres and counting each remaining item once gives 350/451 (77.6%) versus 262/451 (58.1%). Region labels are still proxies for item labels.')
p('The main gain of 15.1 percentage points has an approximate 95% interval from +5.9 to +24.3 points using the paired issue bootstrap on page 11. Agreement improved for four newspapers and fell for N04, N05 and N07. On N07, 17 of 25 disagreements concern manual articles labelled chronicle.')
note('The main ambiguity is the short local report','Of 127 predicted chronicle regions, 45 were labelled chronicle and 62 article. Those 62 disagreements trace to 45 distinct items. A researcher studying local reporting can search both categories and verify where the newspaper’s rubric begins and ends.',True)
small('Only ten advertisement regions had item links. The evaluation cannot establish the purity of the 9,391-item advertisement collection or an overall accuracy rate for all 57,573 items.')
end('Genre evidence   •   output/phase6/Helium/results/linked_regions.tsv and linked_metrics.tsv, check_helium.py, Helium_review.md and article_chronicle_review.tsv.')


page(18,'Research use   /   16','Building a genre selection','The second classifier changed 29,735 assignments. Use the labels to find candidate material and retain enough metadata to reproduce the selection.')
data=[]
for y in ['article','telegram','chronicle','advertisement','obituary','service','masthead','all']:
    ss=[r for r in g if y=='all' or r['item_type_helium']==y]
    keep=[r for r in ss if all(r[f]=='0' for f in ['mixed','boundary','uncertain'])]
    def volume(q):return count(sum(int(items[r['item_id']]['word_count']) for r in q))
    data.append([y.title(),count(len(ss)),volume(ss),count(len(keep)),volume(keep)])
table(['Helium label','Items','Words','Unflagged items','Unflagged words'],data,[110,62,95,112,121],1,9.8,24,[8])
small('The word totals come from item metadata and cover each normalized item once. They describe what would be returned by a filter. Separate genre files need not be stored.')
sub('Three flags can overlap')
p('The model marked 899 mixed items, 6,413 possible boundary problems and 397 uncertain decisions. The union covers 7,443 items. Excluding them retains 50,130 items and about 84.3% of words. Linked-region agreement rises only from 78.1% to 78.6%. For chronicles it falls to 41/119 (34.5%).')
sub('A reproducible filter for telegrams')
p('Join each normalized JSONL record to genres.tsv on item_id. Check that the IDs agree exactly and appear once on both sides. Keep the original type and the inferred type in the result. To select unflagged telegrams use all four conditions below.')
code(['item_type_helium = telegram     mixed = 0','boundary = 0                    uncertain = 0'])
note('Expected result','16,201 items and 2,200,814 normalized words. A comparison using all telegram predictions retains 18,455 items. Save both denominators and tabulate by newspaper and date before comparing trends.')
end('Counts   •   processed/metadata/items.tsv joined to output/phase6/Helium/results/genres.tsv. The standalone genre file leaves the underlying normalized text and original labels unchanged.')

page(19,'Research use   /   17','How to trace a passage to print','Begin with the record that matches the research task. The item and region identifiers refer to different units, even when both point to the same leaf.')
sub('Worked lookup   /   A notice from Nova Rada')
code(['kyiv1917-N03-19170713-i087-p03-a006'])
for j,(h,t) in enumerate([('Retrieve the normalized item','Find the ID in metadata/items.tsv and jsonl/N03_items.jsonl. Read the text, the issue date and nearby items. Join the genre table if the query depends on genre.'),('Look up the page','Remove the final item suffix and look up the page in prereform/reading_v2/page_status.tsv. Follow the scan locator. A PDF fragment gives a one-based file page. Confirm the printed number separately.'),('Inspect the diplomatic evidence','Use the matching issue in prereform/xml/ or prereform/markdown/. Check cut markers and overlap at the target passage. For a benchmark page also search regions.tsv and PAGE XML. A missing item link may require inspection of the entire column.'),('Record the reading used','Here the notice lies inside r002 although the item has no direct reference link. The scan resolves the disagreement on page 15. Record the newspaper, date convention, issue, printed page, item ID, source region and spelling policy with the quotation.')],1):
    box(L,Y-5,25,25,teal);txt(L+12.5,Y+12,str(j),'b',11,white,'c')
    txt(L+36,Y+6,h,'b',11.6,ink)
    Y=para(L+36,Y+24,U-36,t,10.6,14.6)+15
sub('Other downstream uses')
p('The Sketch Engine compiler can build vertical text and use a corpus hyphenation lexicon. The political extraction script for N01–N03 requests line-range decisions, then reconstructs retained text from the original blocks. These are separate derivatives with their own selection rules.')
note('Avoid double counting','Use the normalized item text for a normalized word count. Adding diplomatic child text or concatenating overlapping slices increases the denominator. For historical spelling studies, inspect the image and report which transcription supplied each observation.')
end('Traceability   •   metadata/items.tsv, jsonl/, prereform/ and tier2_benchmark/ under processed/. Optional derivatives are documented in pipeline_scripts/06_downstream_extraction/.')

page(20,'Release   /   18','A finish line for the first release','The methods paper can report this snapshot. The work left for release is finite, and improving every imperfect transcription is outside that scope.')
sub('What to preserve with the research record')
table(['Evidence','Workspace location'],[['Acquisition and processing code','pipeline_scripts/01_acquisition/ through 06_downstream_extraction/'],['Issue, page and item evidence','processed/metadata/, xml/, jsonl/ and prereform/reading_v2/'],['Frozen reference and scores','tier2_benchmark/page_xml/ and evaluation_v2/'],['Blind decisions','tier2_benchmark/phase3_blind_check/'],['Reading-layer decisions','output/tier1_human_audit_decisions_final_20261221.json'],['Secondary scan review','output/phase6/Review.md and Review.html'],['Genre predictions and settings','output/phase6/Helium/results/'],['Genre checks','output/phase6/check_helium.py and Helium_review.md']],[164,343],2,9.2,21)
small('Here processed/ is inside Scans and Transcription/ and tier2_benchmark/ is inside processed/. The files above are an evidence map. Select distributable components separately.')
sub('Before submission and deposit')
p('1. Reconcile the paper, README and deposit description. Include the Helium comparison as a region-level diagnostic. Report the 140 original checks separately from the secondary observations. Record whether each proposed correction is accepted or still open in this version.')
p('2. Confirm authors, contributions, declarations and permissions. Document licences for text, code, annotations and images separately. This internal guide contains scan excerpts. Check image permissions before public distribution and provide locators where images must be withheld.')
p('3. Stage a clean package with a data dictionary, version identifier, citation file and checksums. Exclude credentials, private logs and working backups. Test a passage lookup and the item-to-genre join from the package. Insert the repository DOI once assigned.')
note('What can wait','A new detector, a larger blind study, a 600-item annotation campaign and a different classifier are independent research projects. Retain the existing outputs, state the use each check supports and let the next release carry improvements.')
end('Methods edition 03   •   21 December 2026. Workspace evidence takes precedence over preliminary reports. Local verification scripts are output/review_checks.py and output/phase6/check_helium.py.')
c.save()

