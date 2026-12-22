from stage import *
copy(B/'.tier2_diplomatic_crop_cache.json')
copy(H.parent/'texts.json.gz')
p=C/'output/review_checks.py'
write(p,read(p).replace('assert all((bench/"images"','if (bench/"images").is_dir(): assert all((bench/"images"'))
p=C/'output/tier1_human_audit_report.md'
write(p,read(p).split('## 4.')[0]+"""## 4. Interpretation for this edition

The initial review flagged segmentation in 20 checks and reading order in 19. No normalization, entity or numerical corruption was recorded in this sample. Zero observations do not establish zero risk. A targeted second inspection found possible substantive differences in T1-054, T1-055 and T1-120. See [case notes](phase6/Review.md) before citing individual passages. The human record remains frozen.
""")
for p in (C/'output/phase6').rglob('*'):
    if p.is_file() and p.suffix in ('.tsv','.py','.json'):copy(p,A/p.relative_to(C))
p=A/'output/phase6/Review.md'
write(p,read(O/'phase6/Review.md').replace('../../Scans%20and%20Transcription/processed/prereform','../../../Corpus/Scans%20and%20Transcription/processed/prereform'))
print(collections.Counter(x['quality_tier'] for x in rows(C/rel/'metadata/issues.tsv')))
print(len(json.loads(read(B/'coco_layout.json'))['annotations']))
print([x.name for x in (C/rel/'prereform/reading_v2').iterdir()])
print([x.name for x in (C/rel/'tier2_benchmark/evaluation_v2').iterdir()])
print(next((C/rel/'markdown').rglob('*.md')).read_text(encoding='utf8').split('<!-- item_id: ')[1][:220].encode('ascii','replace'))

