from pathlib import Path
import zipfile,shutil,re,hashlib,json,os,sys
root=Path.cwd()
repo=Path("collaboration/kyiv-1917")
assets=repo.parent/'downloads'
assets.mkdir(exist_ok=True,parents=True)
repo.mkdir(exist_ok=True,parents=True)
s=Path('Scans and Transcription')
p=s/'processed'
t=p/'tier2_benchmark'
ban={'__pycache__','dependencies','.git','.venv','xml_backup_before_unverified_strip_20261205_133837','tessdata'}
def files(folder):
 for f in folder.rglob('*'):
  if f.is_file() and not ban.intersection(f.parts) and f.suffix.lower() not in ('.exe','.dll','.pyc','.pyd','.rar','.zip','.env') and not f.name.startswith('~$'):
   if 'backups' in f.parts and f.name!='matched_vlm_raw_temp0_2026-12-08.json':continue
   yield f
def scrub(f):
 data=f.read_bytes()
 if f.suffix.lower() in ['.md','.html','.txt','.json','.jsonl','.tsv','.py','.xml','.svg','.cjs']:
  if re.search(rb'AIza[0-9A-Za-z_-]{35}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-[a-zA-Z0-9_-]{30,}|----BEGIN [A-Z ]*PRIVATE KEY----',data):
   raise ValueError('Review before sharing '+str(f))
  if f.suffix.lower() in ['.md','.py','.html','.txt','.cjs','.tsv','.json','.jsonl']:
   data=data.replace(b'C:\\Users\\user\\',b'./').replace(b'C:\\\\Users\\\\user\\\\',b'./').replace(b'C:/Users/user/',b'./')
   data=re.sub(rb'/home/[A-Za-z0-9_-]+/',b'./',data)
   data=re.sub(rb'annotator \(\x60[A-Za-z]{2}\x60\)',b'annotator',data)
 return data
def stage(f):
 target=repo/f
 target.parent.mkdir(exist_ok=True,parents=True)
 target.write_bytes(scrub(f))
def pack(name,group):
 dest=assets/(name+'.zip')
 with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
  for f in sorted(group):
   if f.suffix.lower() in ['.jpg','.png','.pdf','.gz']:z.write(f,f.as_posix(),compress_type=zipfile.ZIP_STORED)
   else:z.writestr(f.as_posix(),scrub(f))
 print(dest,dest.stat().st_size,flush=True)
if 'code' in sys.argv:
 for folder in [Path('pipeline_scripts'),p/'scripts',p/'diagnostics',t,Path('output')]:
  for f in files(folder):
   if f.suffix in ('.sqlite','.gz') or 'images' in f.parts or 'previews' in f.parts or 'handoff' in f.parts or 'demo_exports' in f.parts or 'geometry_8_crops' in f.parts:continue
   if f.name=='diagnostics.jsonl' or f.name in ['Review.html','Genre_review.html','Region_review.html']:continue
   if f.stat().st_size>15000000:continue
   stage(f)
 for f in [p/'metadata/titles.tsv',p/'metadata/issues.tsv',p/'prereform/reading_v2/page_status.tsv',p/'prereform/reading_v2/slice_review.tsv',p/'prereform/diagnostics/prereform_audit.tsv',Path("Kyiv_1917/Corpus/verify.py"),Path('README.md')]:
  if f.name=='README.md':
   (repo/'WORKSPACE_NOTES.md').write_bytes(scrub(f))
  else:stage(f)
 print('Staged',len(list(files(repo))))
if 'assets' in sys.argv:
 pack('analysis-inputs',[f for f in files(Path('output')) if f.suffix in ['.gz','.sqlite'] or 'demo_exports' in f.parts or 'geometry_8_crops' in f.parts or f.name in ['diagnostics.jsonl','Review.html','Genre_review.html','Region_review.html']])
 pack('benchmark-images',[f for f in files(t) if any(a in f.parts for a in ['images','previews','handoff'])])
 pack('source-texts',list(files(s/'original_language'))+list(files(s/'original_texts_prereform')))
 for folder in sorted((s/'original_scans').iterdir(),reverse=True):
  if folder.is_dir():pack('scans-N'+folder.name[:2],files(folder))
 pack('working-corpus',[f for f in files(p) if t not in f.parents and f.parent not in (p/'scripts',p/'diagnostics') and f.name not in ['issues.tsv','titles.tsv','page_status.tsv','slice_review.tsv','prereform_audit.tsv']])
 shutil.copyfile('Kyiv_1917/Zenodo/Kyiv_1917_v1.0-rc1.zip',assets/'Kyiv_1917_v1.0-rc1.zip')
 with (assets/'SHA256SUMS.txt').open('w',encoding='utf8',newline='') as out:
  for f in sorted(assets.glob('*.zip')):
   with f.open('rb') as fp:out.write(hashlib.file_digest(fp,'sha256').hexdigest()+'  '+f.name+'\n')
 print('Finished',flush=True)
