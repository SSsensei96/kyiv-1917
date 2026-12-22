from stage import *
import zipfile,subprocess,sys
copy(Path(__file__).with_name('verify.py'),C/'verify.py')
def digest(f):
    with f.open('rb') as st:return hashlib.file_digest(st,'sha256').hexdigest()
files={f.relative_to(C).as_posix():digest(f) for f in sorted(C.rglob('*')) if f.is_file() and f.name!='SHA256SUMS.txt'}
write(C/'SHA256SUMS.txt',''.join(h+'  '+n+'\n' for n,h in files.items()))
files['SHA256SUMS.txt']=digest(C/'SHA256SUMS.txt')
subprocess.run([sys.executable,'-B',str(C/'verify.py')],check=True)
z=Z/'Kyiv_1917_v1.0-rc1.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as archive:
    for n in files:archive.write(C/n,'Kyiv_1917/'+n)
with zipfile.ZipFile(z) as archive:
    assert len(archive.infolist())==len(files)
    for n,h in files.items():
        with archive.open('Kyiv_1917/'+n) as st:assert hashlib.file_digest(st,'sha256').hexdigest()==h,n
copy(C/'Methods.pdf',Z/'Kyiv_1917_Methods.pdf')
sums=''.join(digest(f)+'  '+f.name+'\n' for f in (z,Z/'Kyiv_1917_Methods.pdf'))
write(Z/'SHA256SUMS.txt',sums)
print(len(files),z.stat().st_size,sums)
for f in (O/'release_tools').glob('*'):
    if f.is_file():copy(f,A/'Build_sources'/f.name)
log=read(F/'RELEASE_LOG.md').split('## Archive check')[0].rstrip()+f"""

## Archive check

Verified {len(files):,} ZIP members against the staged files by reading each member back and comparing SHA-256 digests. The ZIP contains {z.stat().st_size:,} bytes. The extracted verification script also checked cross-format label agreement and collection totals. The standalone methods PDF duplicates the guide inside the ZIP.

~~~text
{sums}~~~
"""
write(F/'RELEASE_LOG.md',log)
f=O/'phase6_action_log_2026-12-21.md'
write(f,read(f).split('## Local release handover')[0].rstrip()+'\n\n## Local release handover\n\n[Final folder](../Kyiv_1917_Final/START_HERE.md) · [Checks and remaining work](../Kyiv_1917_Final/RELEASE_LOG.md)\n\n'+log.split('\n',1)[1])
write(A/'output'/f.name,read(f).replace('../Kyiv_1917_Final/','../../'))

