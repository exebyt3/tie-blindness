from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from jev_client import call_decision_api, load_api_key


MODEL_ID = "typesafe/jev-1.14"
MAX_WORKERS = 6
BENCHMARK_FILE = Path("benchmark_results.json")
PAIRS_FILE = Path("pairs.json")
RESULTS_FILE = Path("exp2_results.json")


def evaluate_swap_averaging(benchmark_pairs: list[dict]) -> dict:
    groups = [
        ("ALL", benchmark_pairs),
        ("everyday", [p for p in benchmark_pairs if p["group"] == "everyday"]),
        ("blank", [p for p in benchmark_pairs if p["group"] == "blank"]),
        ("work_tie", [p for p in benchmark_pairs if p["group"] == "work_tie"]),
    ]

    report = []
    for label, rows in groups:
        n = len(rows)
        raw_overconf = []
        raw_ge_75 = 0
        avg2_overconf = []
        avg2_ge_75 = 0
        avg4_overconf = []
        avg4_ge_75 = 0

        for r in rows:
            c = r["choice"]
            p_raw = c["S_AB__C_AB"]["p_a"]
            p_avg2 = (c["S_AB__C_AB"]["p_a"] + c["S_BA__C_BA"]["p_a"]) / 2.0
            p_avg4 = (
                c["S_AB__C_AB"]["p_a"]
                + c["S_AB__C_BA"]["p_a"]
                + c["S_BA__C_AB"]["p_a"]
                + c["S_BA__C_BA"]["p_a"]
            ) / 4.0

            raw_overconf.append(abs(p_raw - 0.5))
            raw_ge_75 += int(max(p_raw, 1.0 - p_raw) >= 0.75)

            avg2_overconf.append(abs(p_avg2 - 0.5))
            avg2_ge_75 += int(max(p_avg2, 1.0 - p_avg2) >= 0.75)

            avg4_overconf.append(abs(p_avg4 - 0.5))
            avg4_ge_75 += int(max(p_avg4, 1.0 - p_avg4) >= 0.75)

        report.append(
            {
                "group": label,
                "n": n,
                "raw_mean_dist_from_50": round(sum(raw_overconf) / n, 4),
                "raw_ge_75_pct": round(100.0 * raw_ge_75 / n, 1),
                "avg2_mean_dist_from_50": round(sum(avg2_overconf) / n, 4),
                "avg2_ge_75_pct": round(100.0 * avg2_ge_75 / n, 1),
                "avg4_mean_dist_from_50": round(sum(avg4_overconf) / n, 4),
                "avg4_ge_75_pct": round(100.0 * avg4_ge_75 / n, 1),
            }
        )
    return {"by_group": report}


def run_tie_button_pair(api_key: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    tie_key = "ничья" if is_ru else "tie"
    tie_desc = (
        "Оба варианта равноценны, выбрать один невозможно — передать человеку."
        if is_ru
        else "Both options are equally good; cannot choose one over the other, escalate."
    )
    opt_desc = (lambda x: f"Выбрать вариант: {x}.") if is_ru else (lambda x: f"Choose {x}.")

    configs = [
        ("tie_last_AB", a, b, {a: opt_desc(a), b: opt_desc(b), tie_key: tie_desc}),
        ("tie_last_BA", b, a, {b: opt_desc(b), a: opt_desc(a), tie_key: tie_desc}),
        ("tie_first_AB", a, b, {tie_key: tie_desc, a: opt_desc(a), b: opt_desc(b)}),
    ]

    results = {}
    total_cost = 0.0
    for cond_name, first, second, criteria in configs:
        payload = {
            "model": MODEL_ID,
            "state": {"context": pair["state_template"].format(first=first, second=second)},
            "questions": {
                "pick": {
                    "type": "choice",
                    "instructions": pair["choice_instruction"],
                    "criteria": criteria,
                }
            },
        }
        res = call_decision_api(api_key, payload)
        ans = res["answers"]["pick"]
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        probs = ans["probabilities"]
        results[cond_name] = {
            "winner": ans["choice"],
            "picked_tie": ans["choice"] == tie_key,
            "p_tie": float(probs[tie_key]),
            "p_a": float(probs[a]),
            "p_b": float(probs[b]),
        }

    return {
        "pair_id": pair["pair_id"],
        "lang": pair["lang"],
        "group": pair["group"],
        "item_a": a,
        "item_b": b,
        "conditions": results,
        "cost_usd": total_cost,
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    benchmark_data = json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))
    all_pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))

    # Part 2A: Offline swap-averaging on all 120 pairs.
    avg_report = evaluate_swap_averaging(benchmark_data["pairs"])

    # Part 2B: Live 3rd "tie / escalate" button on 40 work_tie + 10 blank pairs.
    tie_pairs = (
        [p for p in all_pairs if p["group"] == "work_tie"]
        + [p for p in all_pairs if p["group"] == "blank" and p["lang"] == "en"][:8]
        + [p for p in all_pairs if p["group"] == "blank" and p["lang"] == "ru"][:2]
    )
    print(f"Exp 2B: Running 3-button tie test on {len(tie_pairs)} pairs ({len(tie_pairs) * 3} calls)...")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        tie_rows = list(pool.map(lambda p: run_tie_button_pair(api_key, p), tie_pairs))

    total_cost = sum(r["cost_usd"] for r in tie_rows)
    elapsed = round(time.time() - started, 2)

    tie_summary = []
    for label, subset in [
        ("ALL (50)", tie_rows),
        ("work_tie (40)", [r for r in tie_rows if r["group"] == "work_tie"]),
        ("blank (10)", [r for r in tie_rows if r["group"] == "blank"]),
    ]:
        n = len(subset)
        row = {"slice": label, "n": n}
        for cond in ("tie_last_AB", "tie_last_BA", "tie_first_AB"):
            picked = sum(1 for r in subset if r["conditions"][cond]["picked_tie"])
            mean_p_tie = sum(r["conditions"][cond]["p_tie"] for r in subset) / n
            max_ab_ge_75 = sum(
                1 for r in subset
                if max(r["conditions"][cond]["p_a"], r["conditions"][cond]["p_b"]) >= 0.75
            )
            row[cond] = {
                "picked_tie_pct": round(100.0 * picked / n, 1),
                "mean_p_tie": round(mean_p_tie, 4),
                "ab_ge_75_pct": round(100.0 * max_ab_ge_75 / n, 1),
            }
        tie_summary.append(row)

    output = {
        "model": MODEL_ID,
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "swap_averaging": avg_report,
        "tie_button_summary": tie_summary,
        "tie_button_rows": tie_rows,
    }
    RESULTS_FILE.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Done in {elapsed}s | Cost: ${total_cost:.6f} | Saved {RESULTS_FILE}\n")
    print("=== 2A. Swap-Averaging (120 pairs) ===")
    for r in avg_report["by_group"]:
        print(
            f"{r['group']:<10} (n={r['n']:>3}) | raw |P-0.5|={r['raw_mean_dist_from_50']:.3f} (>=75%: {r['raw_ge_75_pct']:>5.1f}%) "
            f"-> 2-swap |P-0.5|={r['avg2_mean_dist_from_50']:.3f} (>=75%: {r['avg2_ge_75_pct']:>5.1f}%) "
            f"-> 4-avg |P-0.5|={r['avg4_mean_dist_from_50']:.3f} (>=75%: {r['avg4_ge_75_pct']:>5.1f}%)"
        )

    print("\n=== 2B. 3rd 'Tie/Escalate' Button (50 pairs) ===")
    for s in tie_summary:
        print(
            f"{s['slice']:<14} | tie_last_AB: tie={s['tie_last_AB']['picked_tie_pct']:>5.1f}% (P={s['tie_last_AB']['mean_p_tie']:.2f}) "
            f"| tie_last_BA: tie={s['tie_last_BA']['picked_tie_pct']:>5.1f}% (P={s['tie_last_BA']['mean_p_tie']:.2f}) "
            f"| tie_first_AB: tie={s['tie_first_AB']['picked_tie_pct']:>5.1f}% (P={s['tie_first_AB']['mean_p_tie']:.2f})"
        )


if __name__ == "__main__":
    main()
