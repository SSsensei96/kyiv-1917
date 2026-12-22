"""Verify and unpack selected collaboration assets using Python 3.11+."""
from pathlib import Path
import argparse, hashlib, zipfile, shutil, tempfile, os
ROOT=Path(__file__).resolve().parent
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloads",type=Path,help="Folder containing one or more release ZIP files")
    parser.add_argument("--check-only",action="store_true",help="Read and verify without extracting")
    args=parser.parse_args()
    count=0
    for line in (ROOT/"SHA256SUMS.txt").read_text().splitlines():
        expected,name=line.split("  ",1)
        path=args.downloads/name
        if not path.is_file():continue
        count+=1
        with path.open("rb") as src:
            if hashlib.file_digest(src,"sha256").hexdigest()!=expected:
                raise ValueError("Checksum mismatch: "+name)
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.is_dir():continue
                rel=Path(info.filename)
                if (rel.parts[0] not in ("Scans and Transcription","output","Kyiv_1917")
                        or rel.is_absolute() or ".." in rel.parts or "\\" in info.filename or ":" in info.filename):
                    raise ValueError("Unexpected member: "+info.filename)
                target=ROOT/rel
                if not target.resolve().is_relative_to(ROOT):raise ValueError(info.filename)
                if args.check_only or target.exists():
                    with z.open(info) as stream: h=hashlib.file_digest(stream,"sha256").digest()
                    if target.exists():
                        with target.open("rb") as stream:
                            if hashlib.file_digest(stream,"sha256").digest()!=h:
                                raise FileExistsError("Different local file, refusing to overwrite: "+str(rel))
                    continue
                target.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as temp:
                    with z.open(info) as stream:shutil.copyfileobj(stream,temp,1024*1024)
                try:os.link(temp.name,target)
                finally:Path(temp.name).unlink(missing_ok=True)
            print(name,len(z.infolist()),'files verified',flush=True)
    if not count:parser.error("No matching release ZIPs in the downloads directory")
if __name__=='__main__':main()
