from stage import *
import runpy
def sync():
    draft=next((O/'manuscript').glob('*.md'))
    for f in [draft,root/'README.md',P/'README.md']:
        bak=root/'backups/before_release_sync'/f.relative_to(root)
        if not bak.exists():copy(f,bak)
    s=read(draft)
    if '### 5.5 Genre' not in s:
        s=s.replace('**Keywords** ?','**Keywords** ·').replace('Complete First Draft','Release candidate draft')
        s=s.replace('We discuss how to verify passages and select text layers for historical research.', 'Across 708 linked regions, Helium improved genre agreement from 63.0% to 78.1%. Chronicle labels require particular care.')
        s=s.replace('Local Scans (Issues / Warn)','Historical paths / warnings').replace('calendar/metadata notices only','date, issue-number or low-word-count notices')
        warn=collections.Counter(x['title_id'] for x in rows(P/'metadata/issues.tsv') if x['quality_tier']=='warn')
        for t in rows(P/'metadata/titles.tsv'):
            k=t['title_id']
            s=re.sub(r'(?m)^(\| \*\*'+k+r'\*\* .+? \| )\d+ / \d+( \| 7 \|)$',lambda m:m[1]+t['scans_matched']+' / '+str(warn[k])+m[2],s)
        s=s.replace('Items are classified into seven genres:', 'The original rule-based labels are distributed as follows.').replace('### 5.5 Limitations','''### 5.5 Genre classification and the construction of sub-corpora

We applied Gemini Helium to the full normalized text of all 57,573 items without providing the original rule labels or training examples. The fixed instruction asked for one dominant genre and separate flags for mixed content, broken boundaries and uncertainty. Groups contained up to 40 items. The runner checked response length, numbering and codes before accepting predictions. The release retains both labels under each item ID.

### Table 4. Genre agreement on linked regions

| Genre | Reference regions | Helium predictions | Precision | Recall | Rule F1 | Helium F1 |
|---|---:|---:|---:|---:|---:|---:|
| Article | 340 | 286 | 89.2% | 75.0% | 71.6% | 81.5% |
| Telegram | 231 | 218 | 92.2% | 87.0% | 61.9% | 89.5% |
| Chronicle | 56 | 127 | 35.4% | 80.4% | 21.2% | 49.2% |
| Advertisement | 10 | 11 | 72.7% | 80.0% | 12.5% | 76.2% |
| Obituary | 5 | 5 | 100% | 100% | 0% | 100% |
| Service | 34 | 24 | 66.7% | 47.1% | 15.8% | 55.2% |
| Masthead | 32 | 37 | 62.2% | 71.9% | 46.7% | 66.7% |

Each linked region contributes one comparison using its first linked item ID. Across 708 regions, agreement rose from 446 (63.0%) to 553 (78.1%) and macro-F1 from 0.328 to 0.740. The paired issue bootstrap described above gives an approximate 95% interval of +5.9 to +24.3 percentage points for the 15.1-point gain. Expanding all links, excluding 20 items associated with conflicting region genres and counting each remaining item once yielded 350/451 matches for Helium and 262/451 for rules.

Helium changed 29,735 assignments. Its three flags overlap across 7,443 items. Removing these leaves 50,130 items and 8,202,654 words, with only a small change in linked agreement (78.6%). Agreement declined for N04, N05 and N07. Of 127 predicted chronicle regions, 62 were labelled article by the human reviewer. Selective linking, repeated items and sparse support for ads and obituaries limit generalization. Use these labels to locate candidate texts and inspect genre boundaries before comparing frequencies across newspapers.

### 5.6 Limitations''')
        s=s.replace('and Tier-1 regex genre labels ('+chr(96)+'item_type'+chr(96)+') achieve '+chr(96)+'63.0%'+chr(96)+' exact 7-way agreement against linked benchmark regions ('+chr(96)+'446/708'+chr(96)+', using the first linked ID per region), making genre filtering an experimental baseline pending dedicated item-level classification.', 'and the genre evaluation measures agreement on linked regions rather than corpus-wide classification accuracy.')
        s=s.replace('### Pre-Reuse Checklist','''The offline explorer (Explore.html) filters normalized items by newspaper, language, dates, edition, genre and quality flags. Readers can inspect a whole page in either spelling layer and export their selection. Scan locators identify local source files in the research inventory. The public package excludes images.

### Pre-Reuse Checklist''')
        s=s.replace('issue and item','issue and item')
        write(draft,s)
    print('Abstract words',len(s.split('## Abstract')[1].strip().splitlines()[0].split()),'body approx',sum(len(l.split()) for l in s.split('## 1.')[1].split('## References')[0].splitlines() if not l.startswith(('|','!['))))
    for f,prefix in [(root/'README.md',''),(P/'README.md','../../')]:
        t=read(f).replace('all **40** scripts','all **53** scripts').replace('all 40 pipeline scripts','all 53 pipeline scripts').replace('calendar/metadata notices only','date, issue-number or low-word-count notices').replace('calendar/metadata warnings only','date, issue-number or low-word-count notices')
        t=t.replace('layer linker ('+chr(96)+'3'+chr(96)+' scripts)','layer linker and reading-copy generator ('+chr(96)+'4'+chr(96)+' scripts)').replace('interactive browser visual editor ('+chr(96)+'5'+chr(96)+' scripts)','interactive editor and evaluation tools ('+chr(96)+'17'+chr(96)+' scripts)')
        if 'Kyiv_1917_Final/START_HERE' not in t:
            h,body=t.split('\n',1)
            t=h+'\n\n> **Release candidate 1.0 · 21 December 2026** · [Final folder guide]('+prefix+'Kyiv_1917_Final/START_HERE.md) · [Offline reader with local scans]('+prefix+'Kyiv_1917_Final/Private/Explore_with_scans.html) · [Methods v3]('+prefix+'output/pdf/Kyiv_1917_methods_v3.pdf) · [Genre verification]('+prefix+'output/phase6/Helium_review.md)\\n'.replace('\\n','\n')+body
            t=t.replace('> **21 December 2026 |','> **Earlier milestone |')
            t+='\n## Release candidate and genre fields\n\nHelium classified 57,573 normalized items. The candidate copy retains the original type, adds both explicit genre fields and records mixed, boundary and uncertain separately. Original working texts and frozen decisions remain unchanged. Linked-region agreement was 553/708 (78.1%) against 446/708 (63.0%) for rules. Chronicle precision was 35.4%. The 115/140 initially unflagged reading-layer checks remain the historical audit result. The separate 16-case inspection identified additional discrepancies. No deposit has been published.\n'
        write(f,t)
    for f in [draft,*list((O/'manuscript/figures').glob('*')),O/'pdf/Kyiv_1917_methods_v3.pdf',O/'pdf/build_methods_v3.py',O/'manuscript/generate_figures.py',*O.glob('*.md'),*O.glob('geometry*.tsv'),*O.glob('geometry_8_crops/*.jpg'),*O.glob('phase6/*.md'),*O.glob('phase6/*.tsv'),O/'phase6/Review.html',O/'tier1_human_audit_decisions_final_20261221.json',O/'tier1_preliminary_audit.tsv',O/'Tier1_audit_sample.tsv']:
        copy(f,A/f.relative_to(root))
    # Internal review page expects scans under Private/Scans and Transcription.
    for f in [O/'phase6/Genre_review.html',O/'phase6/genre_sample.py',O/'phase6/genre_template.html',O/'phase6/Helium/README.md']:
        copy(f,A/f.relative_to(root))
    for f in [O/'pdf/Kyiv_1917_coauthor_brief_v2.pdf',root/'README.md',P/'README.md']:
        copy(f,A/'History'/f.relative_to(root))
    for f in (O/'release_tools').glob('*'):
        if f.is_file():copy(f,A/'Build_sources'/f.name)
if __name__=='__main__':sync()
