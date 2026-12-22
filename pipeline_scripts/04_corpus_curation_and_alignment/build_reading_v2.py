"""Build a reversible reading copy and page-level availability checks. No API calls.
Run after build_prereform_layer.py. Only the v2 derivative and diagnostics are replaced.
"""
import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter

HERE = Path(__file__).resolve().parent
PROCESSED = next(d for d in (HERE.parent, HERE.parents[1]/"Scans and Transcription/processed")
                 if (d/"metadata/issues.tsv").is_file())
ERROR = re.compile(r"^\s*(?:\*\*)?\[(?:ERROR|FAILED|API_ERROR)",re.I)
CUT = re.compile(r"\[(?:TRUNCATED|ОБРЫВ)",re.I)
IMAGE = re.compile(r"page[_ ]*(\d+)\.(?:jpg|jpeg|png)$",re.I)


def source_pages(root, row):
    path = row["scan_path_rel"]
    if not path:
        return {}, "no_local_link"
    src = root/path
    if src.is_dir():
        files = {int(m[1]):p.relative_to(root).as_posix() for p in sorted(src.iterdir())
                 if p.is_file() and (m:=IMAGE.fullmatch(p.name))}
        return files, "missing_image" if files else "no_page_images"
    if src.is_file() and src.suffix.lower()==".pdf":
        try:
            import pymupdf
        except ImportError:
            import pypdfium2 as pdf
            with pdf.PdfDocument(src) as doc:
                count = len(doc)
        else:
            with pymupdf.open(src) as doc:
                count = len(doc)
        if count!=int(row["page_count"]):
            return {}, "pdf_count_mismatch"
        return {n:f"{path}#page={n}" for n in range(1,count+1)}, "missing_pdf_page"
    return {}, "unresolved"


def seam(left,right):
    """Exact same-page suffix and prefix only, ignoring whitespace runs."""
    if not left or not right:
        return 0
    a=left.split()
    b=right.split()
    if min(len(a),len(b))<20:
        return 0
    for n in range(min(len(a),len(b)),19,-1):
        if a[-n]==b[0] and a[-1]==b[n-1] and a[-n:]==b[:n]:
            if len(set(b[:n]))>=10 and len(" ".join(b[:n]))>=120:
                return n
    return 0


def main(base=PROCESSED):
    out=base/"prereform"/"reading_v2"
    out.mkdir(exist_ok=True)
    rows=[]
    flagged=[]
    with (base/"metadata/issues.tsv").open(encoding="utf8",newline="") as fp:
        issues=list(csv.DictReader(fp,delimiter="\t"))
    with (out/"slices.jsonl.part").open("w",encoding="utf8",newline="\n") as target:
        for issue in issues:
            iid=issue["issue_id"]
            images,reason=source_pages(base.parent,issue)
            src=base/"prereform"/"xml"/issue["title_id"]/(iid+"_prereform.xml")
            doc=ET.parse(src).getroot()
            for page in doc.findall("page"):
                pid=page.get("id")
                uri=images.get(int(page.get("n")),"")
                state="located" if uri else reason
                counts=Counter()
                prev=prev_id=""
                for sl in page.findall("slice"):
                    sid=sl.get("id")
                    raw=sl.text or ""
                    fail=bool(ERROR.match(raw))
                    cuts=len(CUT.findall(raw))
                    text="" if fail else raw
                    n=seam(prev,text)
                    start=list(re.finditer(r"\S+",text))[n-1].end() if n else 0
                    cleaned=text[start:].lstrip() if n else text
                    row=dict(page_id=pid,slice_id=sid,api_failure=fail,truncation_markers=cuts,
                             overlap_tokens=n,previous_slice=prev_id if n else "",removed_prefix_chars=start)
                    if n or fail or cuts or not raw.strip():
                        flagged.append({**row,"scan_status":state,"scan_locator":uri})
                    target.write(json.dumps({**row,"text":cleaned},ensure_ascii=False)+"\n")
                    counts.update(slices=1,failed=int(fail),cuts=cuts,seams=int(n>0),trimmed_tokens=n,
                                  content_slices=int(bool(cleaned.strip())))
                    prev,prev_id=text,sid
                rows.append(dict(issue_id=iid,page_id=pid,scan_status=state,scan_locator=uri,
                                 **counts,has_text=bool(counts["content_slices"])))
    if len({r["page_id"] for r in rows})!=sum(int(x["page_count"]) for x in issues):
        raise ValueError("Unexpected page set")
    for name,entries in [("page_status.tsv",rows),("slice_review.tsv",flagged)]:
        tmp=out/(name+".part")
        with tmp.open("w",encoding="utf8",newline="") as fp:
            w=csv.DictWriter(fp,fieldnames=list(entries[0]),delimiter="\t")
            w.writeheader()
            w.writerows(entries)
        tmp.replace(out/name)
    (out/"slices.jsonl.part").replace(out/"slices.jsonl")
    print("Pages",len(rows),"by source",Counter(r["scan_status"] for r in rows))
    print("Issues with a located page",len({r["issue_id"] for r in rows if r["scan_locator"]}))
    print("Failure pages",sum(bool(r["failed"]) for r in rows),"without text",sum(not r["has_text"] for r in rows))
    print("Totals",{k:sum(r[k] for r in rows) for k in ("slices","failed","cuts","seams","trimmed_tokens")})


if __name__=="__main__":
    main()
