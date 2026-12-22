"""Run from any directory with Python 3.11+. Reads frozen inputs only."""
from pathlib import Path
from collections import defaultdict, Counter
import csv
import random
from statistics import quantiles

out = Path(__file__).resolve().parent
root = out.parent / "Scans and Transcription" / "processed"
bench = root / "tier2_benchmark"

def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t")

scores = list(rows(bench / "evaluation_v2/box_level_scores.tsv"))
regions = {r["region_id"]:r for r in rows(bench / "regions.tsv")}
systems = ["stage1", "vlm_37", "vlm_matched", "tess_page"]
issues = defaultdict(lambda: defaultdict(lambda: [0]*5))
pages = set()
for s in scores:
    r = regions[s["region_id"]]
    pages.add(r["page_id"])
    v = issues[r["title_id"]][r["issue_id"]]
    for j,key in enumerate(["ref_chars"] + [m+"_ce" for m in systems]):
        v[j] += int(s[key])
groups = [list(g.values()) for _,g in sorted(issues.items())]
all_issues = sum(groups, [])
assert (len(scores),len(pages),len(all_issues),len(groups)) == (763,49,42,7)
def differences(sample):
    n,a,*b = map(sum,zip(*sample))
    return [100*(a-x)/n for x in b]

print("Issue counts", list(map(len,groups)), "Totals", list(map(sum,zip(*all_issues))))
rng = random.Random(1917)
rep = [differences([rng.choice(g) for g in groups for _ in g]) for _ in range(10000)]
for m,delta,draws in zip(systems[1:],differences(all_issues),zip(*rep)):
    q = quantiles(draws,n=1000,method="inclusive")
    print(m, "difference, lower, upper (pp)", *(round(x,4) for x in (delta,q[24],q[974])))

items = {x["item_id"]:x for x in rows(root / "metadata/items.tsv")}
linked = [r for r in regions.values() if r["item_id"]]
links = defaultdict(list)
for r in linked:
    for i in r["item_id"].split(","):
        assert i in items
        links[i].append(r)
for ad in [False,True]:
    subset = [r for r in linked if (r["item_type"]=="advertisement")==ad]
    print("Ads",ad,len(subset),len({i for r in subset for i in r["item_id"].split(",")}))
print("First ID matches",sum(items[r["item_id"].split(",")[0]]["item_type"]==r["item_type"] for r in linked))
print("Mixed genre IDs",sum(len({r["item_type"] for r in a})>1 for a in links.values()))
singles = [r for r in linked if "," not in r["item_id"]]
print("Single-ID support",Counter(r["item_type"] for r in singles))
print("Single-ID matches",Counter(r["item_type"] for r in singles if items[r["item_id"]]["item_type"]==r["item_type"]))

# Equal allocation by title. Each direction samples independently, so pairs may recur.
rng = random.Random(1917)
queue = []
for t in sorted(issues):
    refs = sorted(k for k,r in regions.items() if r["title_id"]==t and r["item_type"]!="advertisement")
    ids = sorted(k for k,x in items.items() if x["title_id"]==t and x["page_id"] in pages)
    for k in rng.sample(refs,10):
        r = regions[k]
        queue.append(["region_to_item",t,r["page_id"],k,r["item_id"],r["image_filename"]])
    for k in rng.sample(ids,10):
        p = items[k]["page_id"]
        queue.append(["item_to_scan",t,p,",".join(r["region_id"] for r in links[k]),k,p+".jpg"])
assert len(queue)==140
assert all((bench/"images"/r[-1]).is_file() for r in queue)
print("Missing existing links",Counter(r[0] for r in queue if not r[3] or not r[4]))
dest = out/"Tier1_audit_sample.tsv"
if not dest.exists():
    with dest.open("x",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["direction","title","page_id","region_ids","item_ids","scan_filename"])
        w.writerows(queue)
else:
    assert [list(r.values()) for r in rows(dest)]==queue, "Existing sample differs. Preserved."
