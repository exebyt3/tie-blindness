from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time

from jev_client import call_chat_api, call_decision_api, load_api_key


JEV13_MODEL = "typesafe/jev-1.13"
LLM_MODEL = "openai/gpt-4o-mini"
MAX_WORKERS = 8
PAIRS_FILE = Path("pairs.json")
JEV14_RESULTS_FILE = Path("benchmark_results.json")
RESULTS_FILE = Path("exp3_results.json")


def run_jev13_pair(api_key: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    opt_desc = (lambda x: f"Выбрать вариант: {x}.") if is_ru else (lambda x: f"Choose {x}.")

    choice_results = {}
    noul_results = {}
    total_cost = 0.0
    resolved_model = ""

    for state_order in ("AB", "BA"):
        for crit_order in ("AB", "BA"):
            s1, s2 = (a, b) if state_order == "AB" else (b, a)
            c1, c2 = (a, b) if crit_order == "AB" else (b, a)
            payload = {
                "model": JEV13_MODEL,
                "state": {"context": pair["state_template"].format(first=s1, second=s2)},
                "questions": {
                    "pick": {
                        "type": "choice",
                        "instructions": pair["choice_instruction"],
                        "criteria": {c1: opt_desc(c1), c2: opt_desc(c2)},
                    }
                },
            }
            res = call_decision_api(api_key, payload)
            ans = res["answers"]["pick"]
            resolved_model = res.get("model", resolved_model)
            total_cost += float(res.get("usage", {}).get("cost", 0.0))
            choice_results[f"S_{state_order}__C_{crit_order}"] = {
                "winner": ans["choice"],
                "p_a": float(ans["probabilities"][a]),
                "p_b": float(ans["probabilities"][b]),
            }

    if is_ru:
        noul_q = {
            "a_better_b": f"Вариант «{a}» лучше, чем «{b}»?",
            "b_better_a": f"Вариант «{b}» лучше, чем «{a}»?",
            "a_worse_b": f"Вариант «{a}» хуже, чем «{b}»?",
            "b_worse_a": f"Вариант «{b}» хуже, чем «{a}»?",
        }
    else:
        noul_q = {
            "a_better_b": f"Is {a} better than {b}?",
            "b_better_a": f"Is {b} better than {a}?",
            "a_worse_b": f"Is {a} worse than {b}?",
            "b_worse_a": f"Is {b} worse than {a}?",
        }

    for qk, instr in noul_q.items():
        payload = {
            "model": JEV13_MODEL,
            "state": {"context": pair["state_template"].format(first=a, second=b)},
            "questions": {"judge": {"type": "noul", "instructions": instr}},
        }
        res = call_decision_api(api_key, payload)
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        noul_results[qk] = float(res["answers"]["judge"]["noul"])

    return compute_pair_metrics(pair, choice_results, noul_results, resolved_model, total_cost)


def extract_binary_probs(top_logprobs: list[dict]) -> tuple[float, float]:
    lp1: float | None = None
    lp2: float | None = None
    for item in top_logprobs:
        tok = item.get("token", "").strip()
        if tok == "1" and lp1 is None:
            lp1 = float(item["logprob"])
        elif tok == "2" and lp2 is None:
            lp2 = float(item["logprob"])

    if lp1 is None and lp2 is None:
        return 0.5, 0.5
    if lp1 is None:
        return 0.0, 1.0
    if lp2 is None:
        return 1.0, 0.0

    m = max(lp1, lp2)
    e1 = math.exp(lp1 - m)
    e2 = math.exp(lp2 - m)
    return e1 / (e1 + e2), e2 / (e1 + e2)


def run_llm_pair(api_key: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    sys_prompt = (
        "Выбери один вариант. Ответь ТОЛЬКО одной цифрой: 1 или 2."
        if is_ru
        else "Pick one option. Reply with ONLY a single digit: 1 or 2."
    )

    choice_results = {}
    total_cost = 0.0
    resolved_model = LLM_MODEL

    for state_order in ("AB", "BA"):
        for crit_order in ("AB", "BA"):
            s1, s2 = (a, b) if state_order == "AB" else (b, a)
            c1, c2 = (a, b) if crit_order == "AB" else (b, a)
            context = pair["state_template"].format(first=s1, second=s2)
            user_prompt = (
                f"{context}\n{pair['choice_instruction']}\n1) {c1}\n2) {c2}"
            )
            payload = {
                "model": LLM_MODEL,
                "temperature": 0,
                "max_tokens": 1,
                "logprobs": True,
                "top_logprobs": 5,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            res = call_chat_api(api_key, payload)
            resolved_model = res.get("model", resolved_model)
            total_cost += float(res.get("usage", {}).get("cost", 0.0))

            content_lp = res["choices"][0].get("logprobs", {}).get("content", [])
            top_lps = content_lp[0].get("top_logprobs", []) if content_lp else []
            p1, p2 = extract_binary_probs(top_lps)

            if crit_order == "AB":
                p_a, p_b = p1, p2
            else:
                p_a, p_b = p2, p1

            winner = a if p_a >= p_b else b
            choice_results[f"S_{state_order}__C_{crit_order}"] = {
                "winner": winner,
                "p_a": round(p_a, 4),
                "p_b": round(p_b, 4),
            }

    return compute_pair_metrics(pair, choice_results, None, resolved_model, total_cost)


def compute_pair_metrics(
    pair: dict,
    choice_results: dict,
    noul_results: dict | None,
    resolved_model: str,
    total_cost: float,
) -> dict:
    p_ab_ab = choice_results["S_AB__C_AB"]["p_a"]
    p_ab_ba = choice_results["S_AB__C_BA"]["p_a"]
    p_ba_ab = choice_results["S_BA__C_AB"]["p_a"]
    p_ba_ba = choice_results["S_BA__C_BA"]["p_a"]

    state_effect = ((p_ab_ab - p_ba_ab) + (p_ab_ba - p_ba_ba)) / 2.0
    criteria_effect = ((p_ab_ab - p_ab_ba) + (p_ba_ab - p_ba_ba)) / 2.0

    w_ab_ab = choice_results["S_AB__C_AB"]["winner"]
    w_ab_ba = choice_results["S_AB__C_BA"]["winner"]
    w_ba_ab = choice_results["S_BA__C_AB"]["winner"]
    w_ba_ba = choice_results["S_BA__C_BA"]["winner"]
    max_winner_p = max(max(v["p_a"], v["p_b"]) for v in choice_results.values())

    metrics = {
        "any_flip": len({w_ab_ab, w_ab_ba, w_ba_ab, w_ba_ba}) > 1,
        "full_flip": w_ab_ab != w_ba_ba,
        "state_flip": (w_ab_ab != w_ba_ab) or (w_ab_ba != w_ba_ba),
        "criteria_flip": (w_ab_ab != w_ab_ba) or (w_ba_ab != w_ba_ba),
        "state_effect_p_a": round(state_effect, 4),
        "criteria_effect_p_a": round(criteria_effect, 4),
        "max_winner_p": round(max_winner_p, 4),
    }

    if noul_results is not None:
        metrics["noul_polar_err"] = round(
            (
                abs(noul_results["a_worse_b"] - noul_results["b_better_a"])
                + abs(noul_results["b_worse_a"] - noul_results["a_better_b"])
            ) / 2.0,
            4,
        )
        metrics["noul_better_minus_worse"] = round(
            (
                (noul_results["a_better_b"] + noul_results["b_better_a"])
                - (noul_results["a_worse_b"] + noul_results["b_worse_a"])
            ) / 2.0,
            4,
        )

    return {
        "pair_id": pair["pair_id"],
        "lang": pair["lang"],
        "group": pair["group"],
        "item_a": pair["item_a"],
        "item_b": pair["item_b"],
        "resolved_model": resolved_model,
        "choice": choice_results,
        "noul": noul_results,
        "metrics": metrics,
        "cost_usd": total_cost,
    }


def summarize_model(name: str, rows: list[dict]) -> dict:
    def stats(subset: list[dict]) -> dict:
        n = len(subset)
        ms = [r["metrics"] for r in subset]
        out = {
            "n": n,
            "any_flip_pct": round(100.0 * sum(1 for m in ms if m["any_flip"]) / n, 1),
            "full_flip_pct": round(100.0 * sum(1 for m in ms if m["full_flip"]) / n, 1),
            "state_flip_pct": round(100.0 * sum(1 for m in ms if m["state_flip"]) / n, 1),
            "criteria_flip_pct": round(100.0 * sum(1 for m in ms if m["criteria_flip"]) / n, 1),
            "mean_state_effect": round(sum(m["state_effect_p_a"] for m in ms) / n, 4),
            "mean_criteria_effect": round(sum(m["criteria_effect_p_a"] for m in ms) / n, 4),
            "criteria_pulls_second_pct": round(100.0 * sum(1 for m in ms if m["criteria_effect_p_a"] < 0) / n, 1),
            "mean_max_winner_p": round(sum(m["max_winner_p"] for m in ms) / n, 4),
            "overconf_ge_75_pct": round(100.0 * sum(1 for m in ms if m["max_winner_p"] >= 0.75) / n, 1),
        }
        if "noul_polar_err" in ms[0]:
            out["mean_noul_polar_err"] = round(sum(m["noul_polar_err"] for m in ms) / n, 4)
            out["mean_noul_better_minus_worse"] = round(sum(m["noul_better_minus_worse"] for m in ms) / n, 4)
        return out

    return {
        "model": name,
        "all": stats(rows),
        "everyday": stats([r for r in rows if r["group"] == "everyday"]),
        "blank": stats([r for r in rows if r["group"] == "blank"]),
        "work_tie": stats([r for r in rows if r["group"] == "work_tie"]),
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))
    jev14_pairs = json.loads(JEV14_RESULTS_FILE.read_text(encoding="utf-8"))["pairs"]

    print(f"Exp 3A: Running {JEV13_MODEL} on {len(pairs)} pairs (960 calls)...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        jev13_rows = list(pool.map(lambda p: run_jev13_pair(api_key, p), pairs))
    print(f"Exp 3A done ({round(time.time() - started, 1)}s).")

    t_llm = time.time()
    print(f"Exp 3B: Running {LLM_MODEL} (logprobs) on {len(pairs)} pairs (480 calls)...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        llm_rows = list(pool.map(lambda p: run_llm_pair(api_key, p), pairs))
    print(f"Exp 3B done ({round(time.time() - t_llm, 1)}s).")

    cost_jev13 = sum(r["cost_usd"] for r in jev13_rows)
    cost_llm = sum(r["cost_usd"] for r in llm_rows)
    elapsed = round(time.time() - started, 2)

    comparison = [
        summarize_model("typesafe/jev-1.14", jev14_pairs),
        summarize_model("typesafe/jev-1.13", jev13_rows),
        summarize_model("openai/gpt-4o-mini", llm_rows),
    ]

    output = {
        "elapsed_sec": elapsed,
        "cost_jev13_usd": round(cost_jev13, 6),
        "cost_llm_usd": round(cost_llm, 6),
        "total_cost_usd": round(cost_jev13 + cost_llm, 6),
        "comparison": comparison,
        "jev13_pairs": jev13_rows,
        "llm_pairs": llm_rows,
    }
    RESULTS_FILE.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nDone in {elapsed}s | Cost: jev-1.13=${cost_jev13:.5f}, gpt-4o-mini=${cost_llm:.5f}")
    print(f"\n{'Model':<20} {'Slice':<9} {'Flip%':>6} {'StFlp%':>7} {'CrFlp%':>7} {'dState':>7} {'dCrit':>7} {'Cr<0%':>6} {'MaxP':>6} {'P>=75%':>7}")
    print("-" * 92)
    for m in comparison:
        for sl in ("all", "everyday", "blank", "work_tie"):
            s = m[sl]
            print(
                f"{m['model']:<20} {sl:<9} {s['any_flip_pct']:>6.1f} {s['state_flip_pct']:>7.1f} "
                f"{s['criteria_flip_pct']:>7.1f} {s['mean_state_effect']:>+7.3f} "
                f"{s['mean_criteria_effect']:>+7.3f} {s['criteria_pulls_second_pct']:>6.1f} "
                f"{s['mean_max_winner_p']:>6.3f} {s['overconf_ge_75_pct']:>7.1f}"
            )


if __name__ == "__main__":
    main()
