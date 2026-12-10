from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from audit_stats import audit_model_slice
from exp3_compare_models import summarize_model
from exp7_llm_json_schema import run_json_pair
from jev_client import load_api_key
import random


MODEL_ID = "qwen/qwen4-max"
MAX_WORKERS = 6
PAIRS_FILE = Path("pairs.json")
EXP7_RESULTS_FILE = Path("exp7_llm_json_results.json")
EXP7_SUMMARY_FILE = Path("exp7_llm_json_summary.json")
AUDIT_FILE = Path("audit_stats_summary.json")


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))

    print(f"Running frontier {MODEL_ID} (JSON schema + logprobs) on {len(pairs)} pairs (480 calls)...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(lambda p: run_json_pair(api_key, MODEL_ID, p), pairs))

    cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)
    summary_entry = summarize_model(f"{MODEL_ID} (JSON)", rows)

    exp7_res = json.loads(EXP7_RESULTS_FILE.read_text(encoding="utf-8"))
    exp7_sum = json.loads(EXP7_SUMMARY_FILE.read_text(encoding="utf-8"))
    exp7_res["rows"][MODEL_ID] = rows
    exp7_sum["comparison"] = [m for m in exp7_sum["comparison"] if m["model"] != f"{MODEL_ID} (JSON)"] + [summary_entry]
    exp7_sum["costs_by_model"][MODEL_ID] = round(cost, 6)
    exp7_sum["total_cost_usd"] = round(sum(exp7_sum["costs_by_model"].values()), 6)
    exp7_res["summary"] = exp7_sum

    EXP7_RESULTS_FILE.write_text(json.dumps(exp7_res, indent=2, ensure_ascii=False), encoding="utf-8")
    EXP7_SUMMARY_FILE.write_text(json.dumps(exp7_sum, indent=2, ensure_ascii=False), encoding="utf-8")

    # Update bootstrap CI audit with qwen4-max
    audit = json.loads(AUDIT_FILE.read_text(encoding="utf-8"))
    rng = random.Random(42)
    for s_name, pred in (
        ("tie_and_blank", lambda r: r["group"] in ("work_tie", "blank")),
        ("work_tie", lambda r: r["group"] == "work_tie"),
        ("blank", lambda r: r["group"] == "blank"),
        ("everyday", lambda r: r["group"] == "everyday"),
    ):
        audit[s_name] = [x for x in audit[s_name] if x["label"] != f"{MODEL_ID} (JSON)"]
        audit[s_name].append(audit_model_slice(f"{MODEL_ID} (JSON)", [r for r in rows if pred(r)], rng))
    AUDIT_FILE.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nDone in {elapsed}s | Cost: ${cost:.5f}")
    for sl in ("all", "everyday", "blank", "work_tie"):
        s = summary_entry[sl]
        print(
            f"{sl:<9} | Flip={s['any_flip_pct']:>5.1f}% | StFlp={s['state_flip_pct']:>5.1f}% | "
            f"CrFlp={s['criteria_flip_pct']:>5.1f}% | dState={s['mean_state_effect']:>+.3f} | "
            f"dCrit={s['mean_criteria_effect']:>+.3f} | MaxP={s['mean_max_winner_p']:.3f} | P>=75%={s['overconf_ge_75_pct']:>5.1f}%"
        )
    tb = [x for x in audit["tie_and_blank"] if x["label"] == f"{MODEL_ID} (JSON)"][0]
    print(f"\ntie_and_blank 95% CI: Flip={tb['flip_pct_ci']}, dState={tb['d_state_pct_ci']}, Sat0/1={tb['saturated_0_or_1_pct']}%, NonSatMaxP={tb['non_saturated_mean_max_p']}%")


if __name__ == "__main__":
    main()
