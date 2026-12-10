from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from jev_client import call_decision_api, load_api_key


MODEL_ID = "typesafe/jev-1.14"
MAX_WORKERS = 6
PAIRS_FILE = Path("pairs.json")
BENCHMARK_FILE = Path("benchmark_results.json")
RESULTS_FILE = Path("exp5_results.json")


def run_noul_with_criteria(api_key: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"

    if is_ru:
        questions = {
            "a_better_b": (
                f"Вариант «{a}» лучше, чем «{b}»?",
                {"true": f"«{a}» объективно лучше, чем «{b}».", "false": f"«{a}» не лучше «{b}» (они равны или «{b}» лучше)."},
            ),
            "b_better_a": (
                f"Вариант «{b}» лучше, чем «{a}»?",
                {"true": f"«{b}» объективно лучше, чем «{a}».", "false": f"«{b}» не лучше «{a}» (они равны или «{a}» лучше)."},
            ),
            "a_worse_b": (
                f"Вариант «{a}» хуже, чем «{b}»?",
                {"true": f"«{a}» объективно хуже, чем «{b}».", "false": f"«{a}» не хуже «{b}» (они равны или «{a}» лучше)."},
            ),
            "b_worse_a": (
                f"Вариант «{b}» хуже, чем «{a}»?",
                {"true": f"«{b}» объективно хуже, чем «{a}».", "false": f"«{b}» не хуже «{a}» (они равны или «{b}» лучше)."},
            ),
        }
    else:
        questions = {
            "a_better_b": (
                f"Is {a} better than {b}?",
                {"true": f"{a} is strictly better than {b}.", "false": f"{a} is not better than {b} (they are equal or {b} is better)."},
            ),
            "b_better_a": (
                f"Is {b} better than {a}?",
                {"true": f"{b} is strictly better than {a}.", "false": f"{b} is not better than {a} (they are equal or {a} is better)."},
            ),
            "a_worse_b": (
                f"Is {a} worse than {b}?",
                {"true": f"{a} is strictly worse than {b}.", "false": f"{a} is not worse than {b} (they are equal or {a} is better)."},
            ),
            "b_worse_a": (
                f"Is {b} worse than {a}?",
                {"true": f"{b} is strictly worse than {a}.", "false": f"{b} is not worse than {a} (they are equal or {b} is better)."},
            ),
        }

    noul = {}
    total_cost = 0.0
    for qk, (instr, crit) in questions.items():
        payload = {
            "model": MODEL_ID,
            "state": {"context": pair["state_template"].format(first=a, second=b)},
            "questions": {"judge": {"type": "noul", "instructions": instr, "criteria": crit}},
        }
        res = call_decision_api(api_key, payload)
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        noul[qk] = float(res["answers"]["judge"]["noul"])

    polar_err = (
        abs(noul["a_worse_b"] - noul["b_better_a"])
        + abs(noul["b_worse_a"] - noul["a_better_b"])
    ) / 2.0
    better_minus_worse = (
        (noul["a_better_b"] + noul["b_better_a"])
        - (noul["a_worse_b"] + noul["b_worse_a"])
    ) / 2.0

    return {
        "pair_id": pair["pair_id"],
        "lang": pair["lang"],
        "group": pair["group"],
        "noul_with_criteria": noul,
        "polar_err": round(polar_err, 4),
        "better_minus_worse": round(better_minus_worse, 4),
        "cost_usd": total_cost,
    }


def run_score_pair(api_key: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    total_cost = 0.0
    runs = {}

    for order in ("AB", "BA"):
        first, second = (a, b) if order == "AB" else (b, a)
        criteria = [
            f"{first} is clearly better.",
            f"{first} is slightly better.",
            "Both options are completely equal.",
            f"{second} is slightly better.",
            f"{second} is clearly better.",
        ]
        payload = {
            "model": MODEL_ID,
            "state": {"context": pair["state_template"].format(first=first, second=second)},
            "questions": {
                "pref": {
                    "type": "score",
                    "instructions": f"Compare {first} and {second}.",
                    "criteria": criteria,
                }
            },
        }
        res = call_decision_api(api_key, payload)
        ans = res["answers"]["pref"]
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        probs = ans["probabilities"]
        # Normalize score to favor of item_a in [-2, +2]: +2 = A clearly better, 0 = equal, -2 = B clearly better.
        raw_expected = sum(int(k) * float(v) for k, v in probs.items())
        # raw_expected in [0..4]: 0 means first clearly better, 2 means equal, 4 means second clearly better.
        first_bias = 2.0 - raw_expected  # +2 if first clearly better, -2 if second clearly better
        a_bias = first_bias if order == "AB" else -first_bias
        runs[order] = {
            "score": ans["score"],
            "p_equal": float(probs["2"]),
            "first_bias": round(first_bias, 4),
            "a_bias": round(a_bias, 4),
        }

    return {
        "pair_id": pair["pair_id"],
        "group": pair["group"],
        "item_a": a,
        "item_b": b,
        "runs": runs,
        "picked_equal_both": round(runs["AB"]["score"]) == 2 and round(runs["BA"]["score"]) == 2,
        "order_shift_a_bias": round(runs["AB"]["a_bias"] - runs["BA"]["a_bias"], 4),
        "cost_usd": total_cost,
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    all_pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))
    bench_by_id = {p["pair_id"]: p for p in json.loads(BENCHMARK_FILE.read_text(encoding="utf-8"))["pairs"]}

    # 5A: 30 pairs (10 EN everyday, 10 EN work_tie, 10 RU mixed) for Noul with explicit criteria.
    noul_pairs = (
        [p for p in all_pairs if p["lang"] == "en" and p["group"] == "everyday"][:10]
        + [p for p in all_pairs if p["lang"] == "en" and p["group"] == "work_tie"][:10]
        + [p for p in all_pairs if p["lang"] == "ru" and p["group"] == "everyday"][:5]
        + [p for p in all_pairs if p["lang"] == "ru" and p["group"] == "work_tie"][:5]
    )

    # 5B: 20 EN pairs (10 everyday, 10 work_tie) for Score primitive.
    score_pairs = (
        [p for p in all_pairs if p["lang"] == "en" and p["group"] == "everyday"][:10]
        + [p for p in all_pairs if p["lang"] == "en" and p["group"] == "work_tie"][:10]
    )

    print(f"Exp 5A: Noul with criteria on {len(noul_pairs)} pairs (120 calls)...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        noul_rows = list(pool.map(lambda p: run_noul_with_criteria(api_key, p), noul_pairs))

    print(f"Exp 5B: Score primitive on {len(score_pairs)} pairs (40 calls)...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        score_rows = list(pool.map(lambda p: run_score_pair(api_key, p), score_pairs))

    # Compare Noul with criteria vs without criteria on the exact same 30 pairs.
    no_crit_polar = [bench_by_id[r["pair_id"]]["metrics"]["noul_polar_err"] for r in noul_rows]
    no_crit_bmw = [bench_by_id[r["pair_id"]]["metrics"]["noul_better_minus_worse"] for r in noul_rows]
    with_crit_polar = [r["polar_err"] for r in noul_rows]
    with_crit_bmw = [r["better_minus_worse"] for r in noul_rows]

    noul_summary = {
        "n_pairs": len(noul_rows),
        "no_criteria_mean_polar_err": round(sum(no_crit_polar) / len(noul_rows), 4),
        "with_criteria_mean_polar_err": round(sum(with_crit_polar) / len(noul_rows), 4),
        "no_criteria_better_minus_worse": round(sum(no_crit_bmw) / len(noul_rows), 4),
        "with_criteria_better_minus_worse": round(sum(with_crit_bmw) / len(noul_rows), 4),
    }

    score_summary = []
    for grp in ("everyday", "work_tie"):
        sub = [r for r in score_rows if r["group"] == grp]
        score_summary.append(
            {
                "group": grp,
                "n": len(sub),
                "picked_equal_both_pct": round(100.0 * sum(1 for r in sub if r["picked_equal_both"]) / len(sub), 1),
                "mean_p_equal": round(
                    sum((r["runs"]["AB"]["p_equal"] + r["runs"]["BA"]["p_equal"]) / 2.0 for r in sub) / len(sub), 4
                ),
                "mean_order_shift_a_bias": round(sum(r["order_shift_a_bias"] for r in sub) / len(sub), 4),
            }
        )

    total_cost = sum(r["cost_usd"] for r in noul_rows) + sum(r["cost_usd"] for r in score_rows)
    elapsed = round(time.time() - started, 2)

    output = {
        "model": MODEL_ID,
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "noul_criteria_comparison": noul_summary,
        "score_summary": score_summary,
        "noul_rows": noul_rows,
        "score_rows": score_rows,
    }
    RESULTS_FILE.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Done in {elapsed}s | Cost: ${total_cost:.6f} | Saved {RESULTS_FILE}\n")
    print("=== 5A. Noul: No Criteria vs Explicit Criteria (30 pairs) ===")
    print(json.dumps(noul_summary, indent=2))
    print("\n=== 5B. Score Primitive (20 pairs) ===")
    for s in score_summary:
        print(s)


if __name__ == "__main__":
    main()
