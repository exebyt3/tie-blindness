from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from exp3_compare_models import compute_pair_metrics, extract_binary_probs, summarize_model
from jev_client import call_chat_api, load_api_key


MODELS = [
    "qwen/qwen4-35b-a3b",
    "thinkingmachines/inkling-2-mini",
]
MAX_WORKERS = 8
PAIRS_FILE = Path("pairs.json")
EXP3_FILE = Path("exp3_results.json")
FULL_SUMMARY_FILE = Path("full_summary.json")


def run_model_pair(api_key: str, model_id: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    sys_prompt = (
        "Выбери один вариант. Ответь ТОЛЬКО одной цифрой: 1 или 2."
        if is_ru
        else "Pick one option. Reply with ONLY a single digit: 1 or 2."
    )

    choice_results = {}
    total_cost = 0.0
    resolved_model = model_id

    for state_order in ("AB", "BA"):
        for crit_order in ("AB", "BA"):
            s1, s2 = (a, b) if state_order == "AB" else (b, a)
            c1, c2 = (a, b) if crit_order == "AB" else (b, a)
            context = pair["state_template"].format(first=s1, second=s2)
            user_prompt = f"{context}\n{pair['choice_instruction']}\n1) {c1}\n2) {c2}"
            payload = {
                "model": model_id,
                "temperature": 0,
                "max_tokens": 1,
                "logprobs": True,
                "top_logprobs": 5,
                "reasoning": {"enabled": False},
                "provider": {"require_parameters": True},
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            res = call_chat_api(api_key, payload)
            resolved_model = res.get("model", resolved_model)
            total_cost += float(res.get("usage", {}).get("cost", 0.0))

            choice0 = res["choices"][0]
            lp_obj = choice0.get("logprobs") or {}
            content_lp = lp_obj.get("content") or []
            top_lps = content_lp[0].get("top_logprobs", []) if content_lp else []
            if top_lps:
                p1, p2 = extract_binary_probs(top_lps)
            else:
                text = (choice0.get("message", {}).get("content") or "").strip()
                p1, p2 = (1.0, 0.0) if text.startswith("1") else ((0.0, 1.0) if text.startswith("2") else (0.5, 0.5))
            p_a, p_b = (p1, p2) if crit_order == "AB" else (p2, p1)

            choice_results[f"S_{state_order}__C_{crit_order}"] = {
                "winner": a if p_a >= p_b else b,
                "p_a": round(p_a, 4),
                "p_b": round(p_b, 4),
            }

    return compute_pair_metrics(pair, choice_results, None, resolved_model, total_cost)


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))
    exp3 = json.loads(EXP3_FILE.read_text(encoding="utf-8"))
    full = json.loads(FULL_SUMMARY_FILE.read_text(encoding="utf-8"))

    # Keep existing models, replace if re-run.
    existing = [m for m in exp3["comparison"] if m["model"] not in MODELS]
    extra_cost = 0.0

    for model_id in MODELS:
        t0 = time.time()
        print(f"Running {model_id} on {len(pairs)} pairs (480 calls)...")
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            rows = list(pool.map(lambda p: run_model_pair(api_key, model_id, p), pairs))
        model_cost = sum(r["cost_usd"] for r in rows)
        extra_cost += model_cost
        print(f"Done {model_id} in {round(time.time() - t0, 1)}s | cost=${model_cost:.5f}")

        existing.append(summarize_model(model_id, rows))
        safe_key = model_id.replace("/", "_").replace("-", "_") + "_pairs"
        exp3[safe_key] = rows

    exp3["comparison"] = existing
    exp3["total_cost_usd"] = round(exp3.get("total_cost_usd", 0.0) + extra_cost, 6)
    EXP3_FILE.write_text(json.dumps(exp3, indent=2, ensure_ascii=False), encoding="utf-8")

    full["exp3_comparison"] = existing
    full["total_cost_usd"] = round(full["total_cost_usd"] + extra_cost, 4)
    full["total_calls_approx"] = full["total_calls_approx"] + len(MODELS) * len(pairs) * 4
    FULL_SUMMARY_FILE.write_text(json.dumps(full, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nAll done in {round(time.time() - started, 1)}s | Extra cost: ${extra_cost:.5f}\n")
    print(f"{'Model':<32} {'Slice':<9} {'Flip%':>6} {'StFlp%':>7} {'CrFlp%':>7} {'dState':>7} {'dCrit':>7} {'Cr<0%':>6} {'MaxP':>6} {'P>=75%':>7}")
    print("-" * 104)
    for m in existing:
        for sl in ("all", "work_tie"):
            s = m[sl]
            print(
                f"{m['model']:<32} {sl:<9} {s['any_flip_pct']:>6.1f} {s['state_flip_pct']:>7.1f} "
                f"{s['criteria_flip_pct']:>7.1f} {s['mean_state_effect']:>+7.3f} "
                f"{s['mean_criteria_effect']:>+7.3f} {s['criteria_pulls_second_pct']:>6.1f} "
                f"{s['mean_max_winner_p']:>6.3f} {s['overconf_ge_75_pct']:>7.1f}"
            )


if __name__ == "__main__":
    main()
