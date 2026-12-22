"""Offline regression checks. The complete-session test runs on temporary copies."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest
import sys

sys.dont_write_bytecode = True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run_phase3_blind_check as a
from scoring_v2 import flatten_tables, score_text

B=a.DEFAULT_BENCH_DIR
H="phase3_blind_check"


class ScoringTests(unittest.TestCase):
    def test_split_and_merge(self):
        gt="A long-name here"
        blind="A long - name here"
        hunks=a.compute_word_hunks(blind,gt)
        decisions={z["id"]:{"verdict":"prefill_error"} for z in hunks if z["kind"]=="diff"}
        self.assertEqual(a.rebuild(hunks,decisions),blind)
        self.assertEqual(a.RFLevenshtein.distance(gt,blind),2)
        for d in decisions.values():
            d["verdict"]="ambiguous_print"
        self.assertEqual(a.rebuild(hunks,decisions),gt)
        self.assertEqual(a.rebuild(hunks,decisions,True),blind)

    def test_custom_and_invalid(self):
        hunks=a.compute_word_hunks("one two","one three")
        choice={"diff_1":{"verdict":"custom","custom_text":"four five"}}
        self.assertEqual(a.validate_choices(hunks,choice),[])
        self.assertEqual(a.rebuild(hunks,choice),"one four five")
        for bad in [{"diff_2":{"verdict":"blind_typo"}},{"diff_1":{"verdict":"bad"}},
                    {"diff_1":{"verdict":"custom","custom_text":" "}}]:
            with self.assertRaises(ValueError):
                a.validate_choices(hunks,bad)

    def test_markup(self):
        raw="| 1 | 2 |\n| :---: | :---: |\n| — | 6·80 р. |"
        self.assertEqual(a.prep_diplomatic(flatten_tables(raw)),"1 2 - 6·80 р.")
        self.assertEqual(flatten_tables("a | b"),"a | b")
        self.assertEqual(score_text(a.prep_diplomatic(raw),True),"1 2 - 6·80 р.")

    def test_current_frozen_inputs(self):
        rows=a.init_sample(B)
        blind=a.frozen_inputs(B,rows)
        self.assertEqual(len(blind),35)
        self.assertEqual(sum(v["boxes"] for v in a.compute_eligible_pool_stats(B,True).values()),238)
        for r in rows:
            gt=r["_gt_text"]
            sample=blind[r["region_id"]]
            table=gt!=flatten_tables(gt)
            self.assertEqual(score_text(a.prep_diplomatic(gt),table),a.prep_diplomatic(flatten_tables(gt)))
            hunks=a.compute_word_hunks(sample,gt)
            choices={z["id"]:{"verdict":"prefill_error"} for z in hunks if z["kind"]=="diff"}
            self.assertEqual(a.rebuild(hunks,choices),a.prep_diplomatic(sample))
            self.assertEqual(a.rebuild(hunks,{}),a.prep_diplomatic(gt))
        self.assertTrue(a.make_handler(B))

    def test_complete_and_incomplete_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            dest=base/H
            dest.mkdir()
            shutil.copytree(B/"page_xml",base/"page_xml")
            for f in ("sample_manifest.tsv",".tier2_diplomatic_crop_cache.json"):
                shutil.copyfile(B/f,base/f)
            for f in ("phase3_sample_35_metadata.tsv","phase3_action_log.jsonl","blind_raw_locked.tsv","alignment_v2.json"):
                shutil.copyfile(B/H/f,dest/f)
            rows=a.init_sample(base)
            bl=a.frozen_inputs(base,rows)
            session={}
            for r in rows:
                rid=r["region_id"]
                session[rid]={z["id"]:{"verdict":"prefill_error"} for z in a.compute_word_hunks(bl[rid],r["_gt_text"]) if z["kind"]=="diff"}
            path=dest/"phase3_adjudications.json"
            path.write_text(json.dumps(session))
            full=a.score_phase3(base)
            self.assertEqual(full["remaining_hunks"],0)
            for metric in ("cer","wer"):
                self.assertEqual(full["weighted_raw_blind_vs_gt_"+metric],full["weighted_strict_prefill_residual_"+metric])
                self.assertEqual(full["weighted_blind_slip_"+metric][0],0)
            session[rows[0]["region_id"]].pop("diff_1")
            path.write_text(json.dumps(session))
            partial=a.score_phase3(base)
            self.assertEqual(partial["remaining_hunks"],1)
            self.assertNotIn("weighted_strict_prefill_residual_cer",partial)
            with (dest/"blind_raw_locked.tsv").open("ab") as fp:
                fp.write(b"test")
            with self.assertRaises(ValueError):
                a.score_phase3(base)


if __name__=="__main__":
    unittest.main()
