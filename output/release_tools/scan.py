from stage import *
pattern=re.compile(rb'[A-Za-z]:[\\/]+Users[\\/]+[a-zA-Z0-9_.-]+|/(?:home|Users)/[A-Za-z0-9_]+|AIza[\w-]{30,}|sk-[a-zA-Z0-9_]{25,}|BEGIN [A-Z ]*PRIVATE KEY')
def check():
    bad=[]
    for f in C.rglob('*'):
        if not f.is_file():continue
        assert f.suffix in '.tsv .md .json .py .gz .xml .jsonl .html .pdf .sqlite .txt'.split(),f
        data=gzip.decompress(f.read_bytes()) if f.suffix=='.gz' else f.read_bytes()
        if f.suffix=='.html':
            def decode(m):
                raw=gzip.decompress(base64.b64decode(m.group()))
                if pattern.search(raw):bad.append("decoded payload")
                return b''
            data=re.sub(rb'H4sI[A-Za-z0-9+/=]{40,}',decode,data)
        if pattern.search(data):bad.append(str(f.relative_to(C)))
    print('Path or credential pattern matches',len(bad),bad[:10],flush=True)
    assert not bad
if __name__=='__main__':check()
