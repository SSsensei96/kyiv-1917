"""Build the co-author Word draft. Run with Python 3.12 and python-docx."""
from pathlib import Path
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.oxml import OxmlElement as X
from docx.oxml.ns import qn
from docx.opc.part import Part
from docx.opc.constants import RELATIONSHIP_TYPE as RT, CONTENT_TYPE as CT
from docx.opc.packuri import PackURI
from xml.sax.saxutils import escape
d=Document()
out=Path(__file__).resolve().parent/'Kyiv_1917_Data_and_Methods.docx'
s=d.sections[0];s.page_width=Inches(8.5);s.page_height=Inches(11)
s.left_margin=s.right_margin=s.top_margin=s.bottom_margin=Inches(1)
s.header_distance=s.footer_distance=Inches(.48)
def el(name,**kw):
 x=X('w:'+name)
 for k,v in kw.items():x.set(qn('w:'+k),str(v))
 return x
def font(r,size=12,bold=False,colour='111111',italic=False):
 r.font.name='Times New Roman';r.font.size=Pt(size);r.font.bold=bold;r.font.italic=italic;r.font.color.rgb=RGBColor.from_string(colour);return r
for name,sz in [('Normal',12),('Title',19),('Heading 1',15),('Heading 2',13),('Caption',10.5)]:
 st=d.styles[name];font(st,sz,name in ('Title','Heading 1','Heading 2'))
 for k in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:st.element.rPr.rFonts.attrib.pop(qn('w:'+k),None)
 pf=st.paragraph_format;pf.space_after=Pt(6);pf.space_before=Pt(8 if 'Heading' in name else 0);pf.line_spacing=1.08;pf.widow_control=True
 for border in st.element.xpath('./w:pPr/w:pBdr'):border.getparent().remove(border)
def line(p,l,r):
 p.style='Normal'
 p.paragraph_format.tab_stops.add_tab_stop(Inches(6.49),2)
 font(p.add_run(l+'\t'+r),9,True,'415666')
line(s.header.paragraphs[0],'KYIV PRESS   /   1917','DATA AND METHODS')
ft=s.footer.paragraphs[0];line(ft,'RESEARCH DRAFT     22 DECEMBER 2026','')
ft._p.append(el('fldSimple',instr='PAGE'))
notes=[]
def note(pa,text):
 notes.append(text)
 r=pa.add_run();r.font.superscript=True;r._r.append(el('footnoteReference',id=len(notes)))
def para(text,source=None):
 pa=d.add_paragraph(text)
 if source:note(pa,source)
 return pa
def h(t):return d.add_heading(t,2)
def chapter(title,new=True):
 pa=d.add_heading(title,1)
 if new:pa.paragraph_format.page_break_before=True
 pa.paragraph_format.space_before=Pt(0)
def caption(t):
 pa=d.add_paragraph(style='Caption');font(pa.add_run(t),11,True);pa.paragraph_format.keep_with_next=True
def small(t):
 pa=d.add_paragraph();font(pa.add_run(t),10.5,False,'324757');pa.paragraph_format.space_before=Pt(5);return pa
def table(lines,widths,numeric=(),sz=10.5):
 a=[x.split('|') for x in lines.strip().splitlines()]
 tb=d.add_table(rows=0,cols=len(widths));tb.autofit=False
 for c,w in zip(tb.columns,widths):c.width=Inches(w)
 borders=el('tblBorders')
 for where in ['top','bottom','insideH','insideV','left','right']:borders.append(el(where,val='single',sz=4,color='D9D9D9'))
 tb._tbl.tblPr.append(borders)
 pad=el('tblCellMar')
 for side,n in [('top',55),('bottom',55),('left',75),('right',75)]:pad.append(el(side,w=n,type='dxa'))
 tb._tbl.tblPr.append(pad)
 for i,row in enumerate(a):
  assert len(row)==len(widths)
  rr=tb.add_row();pr=rr._tr.get_or_add_trPr();pr.append(el('cantSplit'))
  if not i:pr.append(el('tblHeader'))
  for j,(cell,v,w) in enumerate(zip(rr.cells,row,widths)):
   cell.width=Inches(w)
   cell._tc.get_or_add_tcPr().append(el('shd',fill='304E60' if not i else ('F0F4F5' if i%2==0 else 'FFFFFF')))
   pa=cell.paragraphs[0];pa.paragraph_format.space_after=Pt(0);pa.paragraph_format.line_spacing=1
   pa.alignment=2 if j in numeric else 0
   font(pa.add_run(v),sz,i==0 or row[0]=='Total','FFFFFF' if not i else '111111')
d.core_properties.title='The Kyiv press of 1917: Data and methods'
d.core_properties.author='Kyiv 1917 research team'
d.core_properties.subject='Corpus construction, historical OCR, annotation and evaluation'
d.add_paragraph('The Kyiv press of 1917: Data and methods',style='Title')
chapter('2. Data description',False)
h('2.1 Collection scope and coverage')
para('We assembled seven Kyiv newspapers to compare Russian and Ukrainian reporting across different page formats, column layouts and political affiliations. We chose 1 March–1 November 1917, inclusive, in the Julian calendar used by the newspapers (14 March–14 November Gregorian). We collected all publicly accessible issues we could locate for these titles within the study period.')
para('The corpus comprises 832 issues, 3,519 pages and 57,573 segmented items. The normalized text contains 9,731,349 word tokens. Four newspapers published primarily in Russian and three in Ukrainian. Ukrainian papers also printed Russian-language material, including official notices and telegrams.', 'Kyiv 1917 project, Corpus inventory, metadata/titles.tsv, issues.tsv and items.tsv, version 1.0-rc1. Counts refer to the normalized reading layer.')
caption('Table 1. Observed coverage by newspaper, Julian calendar')
table("""Title|Language|Cols.|Dated span|Issues|Pages|Words
N01  Kievlyanin|Russian|6|1 Mar–31 Oct|195|826|2,758,078
N02  Kievskaya Mysl|Russian|6|1 Mar–30 Oct|158|794|3,144,188
N03  Nova Rada|Ukrainian|5|28 Mar–29 Oct|172|690|1,839,147
N04  Narodnya Volya|Ukrainian|4|18 May–1 Nov|65|249|447,127
N05  Robitnycha Hazeta|Ukrainian|4|30 Mar–1 Nov|169|670|1,102,144
N06  Znamya Truda|Russian|4|16 Mar–12 Aug|46|184|317,610
N07  Golos Sotsial-Demokrata|Russian|3|14 Mar–3 Aug|27|106|123,055
Total|Both|3–6|1 Mar–1 Nov|832|3,519|9,731,349""",[1.93,.76,.43,1.17,.57,.62,1.02],(2,4,5,6),9.5)
small('Column counts describe typical layouts. Totals include one undated issue of N05 and 41 separately numbered evening editions of N02. November covers a single day.')
para('Only May, July and August contain dated material from all seven newspapers. Of the 158 issues of Kievskaya Mysl, 113 date from August to October. By contrast, the last available issues of N06 and N07 date from August. A rise in references to a topic may therefore reflect a change in which newspapers contribute text. We report issue counts by month and gaps in numbering in Appendix A.')
para('A gap alone cannot distinguish an interruption in publication from a failure of preservation, digitization or access. We consequently describe the holdings we located and leave the publication status of absent numbers unresolved.')

chapter('2.2 Text layers and units of analysis')
para('The collection supports two related tasks. A historian may wish to find references across newspapers that spell the same word differently, then establish exactly what a particular newspaper printed. We provide two linked textual representations and a smaller set of reviewed pages for assessing the reliability of those links and readings.')
h('Historical spelling')
para('The historical layer preserves the spellings returned by optical character recognition (OCR), including pre-reform Russian characters. Its 24,079 text sections span the 832 issues. The parser creates sections at part, column and page-head markers, including headings supplied by the model. For example, the 1,620 pages of N01 and N02 yielded 9,720 image parts but 13,249 stored text sections. A section count therefore cannot serve as a count of images submitted to a model.', 'Kyiv 1917 project, build_prereform_layer.py, split_pages_and_slices, and prereform/diagnostics/prereform_audit.tsv. The XML element name is slice.')
para('The inspection copy flags failed responses and removes exact overlaps at adjacent section boundaries. It preserves surviving fragments and marks suspected truncations. Users should check a quotation against the scanned page whenever available, particularly near a column break.')
h('Normalized reading text')
para('An item is a block of text delimited during segmentation. It may contain a short notice, a long report, several consecutive bulletins or part of an article. A passage that ends in one column and continues in the next may occupy a single item. Its extent can therefore differ from that of the corresponding printed region.')
para('We distribute item records in JSON Lines and tab-separated inventories for analysis, with XML and Markdown representations for inspection. The XML records issues, pages and items. The historical XML and Markdown preserve the separate text sections. The word count treats runs of letters as words, retains internal hyphens and apostrophes and excludes purely numeric strings.')
h('Reviewed page reference')
para('The reference set comprises 49 pages with 818 layout regions. It records text, coordinates, reading order and links to normalized items. We retain 55 grouped advertising regions for layout analysis and score text in the other 763 regions. PAGE XML stores the page annotations, COCO JSON provides image geometry, and a tabular inventory supports joins by region identifier.')

chapter('2.3 Linking the collection to its sources')
para('Issue identifiers encode the title, Julian date and issue number. Page, item, section and region identifiers extend this common stem. A reader can follow a search result to its page, inspect candidate historical sections, then consult the scan and any reviewed layout regions. These relationships can be many-to-many.')
para('For example, the identifier kyiv1917-N01-19170302-i061-p02-a004 identifies item 4 on page 2 of Kievlyanin, issue 61. Its historical counterpart includes section s002 on the same page. The two readings illustrate how normalized search can recover a passage that contains several obsolete forms in print.')
caption('Table 2. Examples of linked readings in the two languages')
table("""Source|Historical OCR|Reading text
N01, no. 61, 2 March, p. 2|Онъ вернулся въ нашъ городъ.|Он вернулся в наш город.
N03, no. 13, 14 April, p. 4|кляса|кляса""",[2.2,2.18,2.12],(),11)
small('The Russian example links section s002 to item a004. The Ukrainian example links section s004 to item a012. Both pairs come from the corpus transcriptions.')
h('Archives and scan availability')
para('We obtained material for N01, N02, N04 and N05 from the Vernadsky National Library of Ukraine (NBUV). The N02 collection also includes local archival scans. N03, N06 and N07 draw on the State Public Historical Library of Russia (GPIB). We use the institutional distinctions printed on the first issues of N06 and N07. Znamya Truda identified the Kyiv organization of the Russian Social Democratic Labour Party, while Golos Sotsial-Demokrata identified its Kyiv committee.', 'Znamya Truda, no. 1, 16 March 1917, p. 1, and Golos Sotsial-Demokrata, no. 1, 14 March 1917, p. 1. Masthead wording follows the historical transcriptions.')
para('The inventory records historical scan paths for 427 issues. A separate page check located 894 pages in 416 issues, including 108 issues with every expected page. Locators identify available files without certifying their legibility. The frozen deposit candidate contains derived texts, annotations, code and evaluation records. The collaboration workspace keeps scan files in separate archives.')
para('The present analysis uses the corrected N06 derivative described in §3.2. We preserve the original candidate and the comparison tables so that readers can reconstruct the effect of that correction.')

chapter('3. Methodology: Corpus construction')
h('3.1 Selecting issues and preparing images')
para('We screened 1,163 source transcription files. We excluded 331 dated outside the study window and retained 831 dated issues. We also retained issue 5 of Robitnycha Hazeta because its numbering places it in the selected run. Its identifier records an unknown date. We excluded it from monthly counts. For N02 we retained the edition field and treated the 41 evening editions as a separate numbering series.')
para('The newspapers ranged from three to six columns. In the densest layouts, submitting a full page at a fixed image size reduces the number of pixels available for individual letters. Splitting the image can improve visibility but creates boundaries at which words, paragraphs and columns must be reassembled. We therefore adapted the input geometry to each title.')
h('3.2 Recognition in historical orthography')
para('We transcribed N01 and N02 in six horizontal parts per page with Gemini 2.5 Flash. This model attribution follows the curator’s account. The original files retain the part markers without identifying the model, and the original N02 transcription script was lost. A later Gemini 3.8 Flash run on N01 produced modern spelling directly. We could reproduce the assembled reading text from the earlier sources and cached repairs without that run.', 'Kyiv 1917 project, Revision log, 22 December 2026, N01 offline reconstruction and N02 provenance. Original model assignments are distinct from the later whole-page evaluation settings.')
para('N03, N04, N05 and N07 used column-based processing with Gemini 2.5 Flash. For N03 the script corrected skew using printed rules, allowed 160 pixels of overlap between subimages and enlarged them by a factor of 1.5. N04 and N05 used twofold enlargement. The N05 repair script used Gemini 3.7 Flash to transcribe truncated columns again. It retained the original file headers, so the exact extent of this repair cannot be recovered from the model field.')
para('For N06, Gemini 3.7 Flash read two sets of image segments offset by 400 pixels. The workflow stitched the readings and appended a record of disagreements. We separated those records from the scored text on all 184 pages while retaining them for audit. The removal preserved the item links. Appendix B describes the sensitivity checks for both N05 and N06.')

chapter('3.3 Normalization, segmentation and quality checks')
para('We joined text across image boundaries, removed repeated passages and prepared a reading version for each language. For Russian we modernized historical spelling, including the replacement of ѣ by е and removal of word-final ъ. For Ukrainian we aimed to regularize obsolete glyphs while preserving the vocabulary and morphology of 1917. We applied Russian spelling conventions to embedded Russian passages. Table 2 illustrates these editorial aims.')
para('Cleaning was a separate operation from image recognition. For N02 the surviving script, KM_clean.py, calls deepseek-flash to combine the page parts, remove duplicated text and modernize spelling. It then applies rule-based substitutions. Subsequent processing uses headings, horizontal separators and quotation blocks to divide pages into items.')
para('We used Gemini 3.7 Flash to repeat 51 failed page-cleaning operations, two in N01 and 49 in N03. A deterministic pass removed 1,646 repeated blocks or runs of blocks, of which 1,583 came from N02. In a sample of 50 removals, the preview text occurred in the source in every case. This check established prior presence. It could not determine whether repetition was intentional or whether the correct copy survived.', 'Kyiv 1917 project, diagnostics/repair_log.tsv and dedup_log.tsv, and evaluation_v2/dedup_sample_50_audit.tsv. The removal log counts both single blocks and runs.')
h('3.4 Alignment and genre labels')
para('For each historical section, we compared normalized word sets and sequences of three words with those of reading items on the same page. We retained candidate links when overlap met the configured thresholds. At least one section matched 57,060 of 57,573 items (99.1%). This proportion measures link coverage. A reader must still establish whether the linked passages correspond.')
para('We assigned rule-based labels for articles, telegrams, advertisements, mastheads, chronicles, obituaries and service material. We also classified each item with Gemini Helium (gemini-helium), using the dominant purpose for mixed items. We retained both labels and three flags for mixed content, uncertain boundaries and classification uncertainty. Section 4.5 describes the comparison with reviewed regions.')
para('Automated checks flagged 25 issues for inspection. The remaining 807 passed these checks. Residual layout labels and editorial comments can occur in the reading text. Researchers counting words or extracting quotations should inspect the relevant records and document any additional filtering.')

chapter('4. Methodology: Reference and evaluation')
h('4.1 Selecting and annotating pages')
para('We first identified 416 dated issues that passed the automated checks and had a historical scan path. We then located scans and required at least two segmented items on each candidate page. This left 866 pages in 405 issues. The initial count of 416 happens to equal the number of issues with any located page in the full inventory. The two groups differ in membership.', 'Kyiv 1917 project, build_tier2_benchmark.py, select_stratified_sample, and sample_manifest.tsv. Replaying selection against local scan locators reproduced all 49 selected page IDs.')
para('We selected seven pages per title from six issues. For each newspaper we chose one consecutive pair near the middle of the eligible run, then five pages from different issues spread across date quantiles. We targeted two pages each from positions 1, 2 and 3 and one from position 4 or later. The resulting sample covers 42 issues. Its equal allocation facilitates comparison across titles but gives little weight to advertising-heavy back pages.')
para('Gemini 3.7 Flash proposed page regions, reading order, genre labels and historical transcriptions. We preserved the pre-edit regions before the curator checked the layout and text against page images. After review we resolved duplicate region identifiers and corrected links. We retained grouped advertisements for layout and excluded them from reference text scoring.')
para('We scored the reference as transcribed, including 125 illegibility marks and 86 other bracketed strings in 18 regions. We removed Markdown table delimiters and alignment rows and rejoined line-end word divisions on both sides of each comparison. The resulting 763 editorial regions contained 866,614 characters and 117,742 whitespace-delimited tokens.')
h('4.2 Independent reading and adjudication')
para('We compared each prepared region string with the cached OCR prefill texts. A match occurred for 564 regions. The remaining 199 had no exact match. Because the search spans the cache, a match cannot establish that a particular region escaped editing. We used the split to define a reproducible audit frame.')
para('Among 238 matching non-masthead regions containing 15–95 original tokens, we sampled five per title. An independent reader transcribed these 35 regions from image crops with page context, without access to the reference or prefill. We froze the returned transcription before comparing it with the reviewed text.')

chapter('4.2 Independent reading and adjudication (continued)')
para('The original curator adjudicated the 163 differing spans against the scans. We reconstructed complete region texts before measuring edit distance, avoiding double counting across adjacent differences. For ambiguous readings we calculated separate estimates retaining the reference or adopting the blind reading. The curator’s prior involvement and the possibility of errors shared by both readers limit the inference.', 'Kyiv 1917 project, Phase 3 whole-box audit, version 2, phase3_blind_check_report.md and phase3_summary_v2.json. Sample 28 involved a changed region boundary.')
para('We weighted title-specific error rates by each title’s share of eligible characters or tokens. We estimated uncertainty from 10,000 within-title resamples of whole regions. The resulting estimates concern the eligible frame alone. A boundary change in sample 28 illustrates why the measured quantity is residual reference error, which can include layout as well as recognition errors.')
h('4.3 Comparing OCR workflows')
para('We evaluated six workflows from cached outputs. We compared the historical transcription workflow primarily with whole-page Gemini 3.7 Flash. The remaining configurations were whole-page Gemini 2.5 Flash, a title-specific combination of model versions, full-page Tesseract and Tesseract given the reviewed region boundaries. The last configuration has access to layout information unavailable to the other systems.')
para('The 2.5 and 3.8 whole-page script masked reviewed advertising regions and limited the longer image edge to 2,048 pixels. It repeated two N02 calls after the initial responses looped. We could not recover the corresponding generation settings for the uniform 3.7 run. The caches permit rescoring. They do not guarantee that another researcher could regenerate identical OCR output.')
para('Local character error rate (CER) measures how closely a passage can be recovered anywhere on a page. We divided each reference region into chunks of about 250 characters at word boundaries. For each chunk we selected a candidate span in the system output, counted insertions, deletions and substitutions, and divided the summed edits by the total reference characters. For Tesseract with reviewed boundaries, we compared the output directly with its reference region.')
para('Because two chunks can match the same span, the local measure can overlook duplication. We also compared complete page strings in reference order, measured unmatched extra text and calculated word recall without regard to order. Sequential CER captures omitted and repeated text as well as ordering errors. We repeated local scoring with several chunk lengths and with whole regions.')

chapter('4.3 Comparing OCR workflows (continued)')
para('For each paired comparison, we drew 10,000 samples of issues with replacement within each title, retaining consecutive pages together. We recomputed pooled edit rates in each replicate and used the 2.5th and 97.5th percentiles of their differences. We used seed 1917. These intervals reflect variation among the sampled issues with the seven titles held fixed.')
para('After inspecting the scores, we also compared each workflow with whole-page OCR using its reported initial model. We used Gemini 2.5 Flash for six titles and Gemini 3.7 Flash for N06. We examined broadsheets (N01–N03) and compact sheets (N04–N07) separately. This exploratory comparison combines differences in image size, segmentation and repairs. It cannot identify the effect of segmentation alone.')
h('4.4 Screening the normalized reading layer')
para('We sampled ten editorial regions and ten normalized items per title. The two directions were sampled separately and could overlap. The resulting 140 checks covered 45 pages. Starting from a region, the curator checked whether its content survived in the reading text. Starting from an item, the curator looked for support in the newspaper.')
para('When a passage extended beyond the displayed frame, the curator zoomed out and followed the continuation on the page. Text supported elsewhere in the article counted as a continuation. The curator reserved addition and omission flags for substantive discrepancies. A missing frame or empty historical pane prompted a structural flag when a merge was suspected. Neither condition alone establishes invented text.')
para('The interface showed automated warnings, preselected correct links for linked records and left error flags unchecked. The first and last saves were 25.7 minutes apart, with a median interval of 4.05 seconds. The timestamps capture saves rather than total reading time. We report the decisions as screening judgments. A subsequent AI-assisted inspection examined 16 unlinked items separately.', 'Kyiv 1917 project, Tier1_audit_sample.tsv, frozen curator decisions of 21 December 2026, run_tier1_audit_ui.py and Phase 6 scan review. The continuation rule follows the curator’s account.')
h('4.5 Genre agreement')
para('For each of 708 linked regions, we compared the reviewed label with the rule and Helium predictions for the first linked item. Those selections represent 451 distinct items. Only ten of 55 advertising regions had links. Repeated items, prior machine labels and sparse categories limit generalization. We report agreement, per-class support and the unweighted mean of class F1 scores.')

chapter('Appendix A. Coverage and processing evidence')
para('Monthly counts use Julian dates. A zero means no dated issue in the collection.')
caption('A1. Issues by month and title')
table("""Title|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Undated|Total
N01|27|21|23|25|26|25|22|26|0|0|195
N02|13|6|9|9|8|34|40|39|0|0|158
N03|4|20|24|25|25|24|25|25|0|0|172
N04|0|0|1|0|1|11|24|26|2|0|65
N05|2|20|23|25|25|25|24|23|1|1|169
N06|8|9|20|4|4|1|0|0|0|0|46
N07|1|2|12|9|1|2|0|0|0|0|27
Total|55|78|112|97|90|122|135|139|3|1|832""",[.66]+[.49]*9+[.8,.63],range(1,12),10)
small('November covers 1 November only. Each edition contributes one record.')
caption('A2. Issue numbering and benchmark selection')
table("""Title|Observed numbers|Absent numbers|Initial issues|Eligible issues|Eligible pages
N01|60–254|0|46|46|188
N02|60–261 and 73–133|85 and 20|128|117|220
N03|2–175|2|132|132|166
N04|12–150|75|16|16|62
N05|1–173|4|39|39|155
N06|1–118|72|37|37|49
N07|1–86|59|18|18|26
Total| | |416|405|866""",[.63,1.62,1.07,1.0,1.06,1.12],(2,3,4,5),10)
small('Absent numbers equal the inclusive numerical span less the number of distinct known numbers. N02 reports the main and evening series separately. The unnumbered N04 record of 29 October contributes to the issue count only. The benchmark includes seven pages from each title.')
h('A3. Reading-copy diagnostics')
para('The inspection copy flags 48 failed responses on ten pages, nine without surviving text. It records 119 truncation markers on 74 pages and trims 6,397 tokens at 156 exact overlaps.')
para('Layout labels remain in some items. Twenty-one N01 items contain disagreement comments. Document any filtering before counting words.')

chapter('Appendix B. Sensitivity and reproducibility')
h('B1. Separating diagnostics from OCR')
para('The N06 correction removed 1,228,098 characters of diagnostic text, or 31.43% of its historical XML section text. Across the 49 pages, sequential CER fell from 60.50% to 53.80%. Local CER rose from 7.62% to 7.68% because some passages had matched text inside the diagnostics. All non-N06 page scores and the other five systems’ results were unchanged.')
h('B2. How the comparison depends on model choice')
caption('B1. Pooled local CER and paired differences after N06 cleanup')
table("""Whole-page comparison|Stage 1|Whole page|Difference (pp)|95% interval (pp)
Uniform 3.7, all titles|7.68%|9.96%|−2.28|−5.65 to +0.99
Initial model, all titles|7.68%|18.67%|−10.99|−15.86 to −5.79
Initial model, broadsheets|9.16%|27.81%|−18.66|−25.95 to −10.65
Initial model, compact sheets|5.32%|4.05%|+1.27|−1.41 to +4.15""",[2.11,.73,.91,1.13,1.62],(1,2,3,4),10)
small('Differences use unrounded Stage 1 minus whole-page rates in percentage points (pp). Negative values favour Stage 1. The initial-model analysis was exploratory.')
para('The median signed page difference was −0.24 points. Nine pages differed by more than 20 points, eight favouring Stage 1 and one favouring whole-page OCR. Excluding all nine gave −2.51 points. We give no interval for this descriptive check because the exclusion depends on observed performance.', 'Kyiv 1917 project, same_model_review/intervals.tsv, by_page.tsv and sensitivity.tsv, and n06_review/by_title.tsv. All comparisons use the 250-character local scoring rule.')
para('Excluding N01 and N02, whose initial models rely on the curator’s account, gave −4.47 points (95% interval −9.21 to +0.43). A missing closing separator suggests a last-column repair on N05 issue 165, page 4. Excluding that page gave −11.10 points. This marker cannot identify repairs to other columns, and its absence alone cannot establish that a repair occurred.')
h('B3. Genre processing record')
para('The 21 December 2026 output contains 57,573 labels. The checkpoint reconciles 1,908 planned groups with 1,963 successful calls. Of these groups, 1,887 finished directly. The remaining 680 items in 21 groups required 64 calls of ten items, seven calls of five and five single-item calls. The checkpoint preserves their assignments. The standard grouping script alone cannot recreate the retry schedule.')
chapter('Appendix C. Interpreting the checks')
h('C1. Recognition, order and the reference frame')
caption('C1. Error rates for the six stored OCR workflows')
table("""Workflow|Local CER|Local WER|Sequential CER
Historical workflow, corrected|7.68%|13.32%|53.80%
Whole page, Gemini 3.7 Flash|9.96%|18.11%|13.00%
Whole page, Gemini 2.5 Flash|19.21%|33.28%|26.49%
Whole page, title-specific mix|17.56%|29.66%|24.99%
Tesseract, reviewed regions|13.67%|47.42%|13.63%
Tesseract, full page|40.28%|66.71%|48.02%""",[2.95,1,1,1.55],(1,2,3),10.5)
small('CER and WER denote character and word error rates. The stored title-specific mix uses 3.8 Flash for N01, 3.7 Flash for N06 and 2.5 Flash elsewhere. The initial-model comparison in Appendix B recombines stored page scores and uses 2.5 Flash for N01.')
para('The independent reader and the reference differed at 163 spans. The curator attributed 55 to the reference and 96 to the blind reading, leaving 12 ambiguous. Retaining the reference at ambiguous spans gave a weighted residual reference CER of 1.742% (95% interval 0.335%–3.618%). This estimate covers only the 238 eligible regions. The blind exercise did not test every page or the normalized layer.')
h('C2. What the curator flagged')
para('Of the 140 reading-layer checks, 115 received no initial flag. Twenty raised structural concerns, including 19 with both segmentation and reading-order flags. Four raised omissions and one an unsupported addition. These are initial decisions. The separate review of 16 unlinked cases identified possible content errors, including a changed work title and a missing paragraph. A lack of initial flags does not establish textual accuracy.')
h('C3. Genre labels and repeated items')
para('Rule labels agreed with the reviewed label in 446 of 708 comparisons (63.0%). Helium agreed in 553 (78.1%). Its macro-F1 was 0.740 across seven categories and 0.697 when the five obituary regions were excluded. Some items occur in more than one comparison, and only ten advertising regions have links. The results describe the linked selection.', 'Kyiv 1917 project, Phase 6 genre checkpoint, results/genres.tsv and linked_regions.tsv. OCR rates are from the corrected evaluation_v2 summary and strict page-order tables.')
fmt='<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote><w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
for i,text in enumerate(notes,1):
 fmt+=f'<w:footnote w:id="{i}"><w:p><w:pPr><w:spacing w:before="40" w:after="0" w:line="235" w:lineRule="auto"/></w:pPr><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:footnoteRef/></w:r><w:r><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/><w:sz w:val="19"/></w:rPr><w:t xml:space="preserve"> {escape(text)}</w:t></w:r></w:p></w:footnote>'
part=Part(PackURI('/word/footnotes.xml'),CT.WML_FOOTNOTES,(fmt+'</w:footnotes>').encode('utf8'),d.part.package)
d.part.relate_to(part,RT.FOOTNOTES)
d.save(out)
print(out,len(notes),len(d.tables))
