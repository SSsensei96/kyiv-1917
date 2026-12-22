"""Read-only status and scoring check using the current production scorer."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"pipeline_scripts/05_tier2_benchmark_and_annotator"))
import run_phase3_blind_check

if __name__ == "__main__":
    run_phase3_blind_check.score_phase3(
        root/"Scans and Transcription/processed/tier2_benchmark", write=False)
