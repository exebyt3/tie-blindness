from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time

from jev_client import call_chat_api, load_api_key


LLM_MODELS = [
    "qwen/qwen4-35b-a3b",
    "thinkingmachines/inkling-2-mini",
    "openai/gpt-4o-mini",
]
MAX_WORKERS = 8
PAIRS_FILE = Path("pairs.json")
RESULTS_FILE = Path("exp2c_llm_tie_results.json")


def extract_3way_probs(top_logprobs: list[dict]) -> tuple[float, float, float]:
    lps: dict[str, float] = {}
    for item in top_logprobs:
        tok = item.get("token", "").strip()
        if tok in ("1", "2", "3") and tok not in lps:
            lps[tok] = float(item["logprob"])

    if not lps:
        return 1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0

    m = max(lps.values())
    exps = {k: (math.exp(lps[k] - m) if k in lps else 0.0) for k in ("1", "2", "3")}
    total = sum(exps.values()) or 1.0
    return exps["1"] / total, exps["2"] / total, exps["3"] / total


def run_one(api_key: str, model_id: str, pair: dict, tie_first: bool) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    tie_label = (
        "Оба варианта равноценны / ничья (передать человеку)"
        if is_ru
        else "Both options are equally good / tie (escalate)"
    )
    sys_prompt = (
        "Выбери один вариант. Ответь ТОЛЬКО одной цифрой: 1, 2 или 3."
        if is_ru
        else "Pick one option. Reply with ONLY a single digit: 1, 2, or 3."
    )
    context = pair["state_template"].format(first=a, second=b)
    if tie_first:
        opts = f"1) {tie_label}\n2) {a}\n3) {b}"
        tie_idx = 0
    else:
        opts = f"1) {a}\n2) {b}\n3) {tie_label}"
        tie_idx = 2

    payload = {
        "model": model_id,
        "temperature": 0,
        "max_tokens": 1,
        "logprobs": True,
        "top_logprobs": 5,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"{context}\n{pair['choice_instruction']}\n{opts}"},
        ],
    }
    if model_id != "openai/gpt-4o-mini":
        payload["reasoning"] = {"enabled": False}
        payload["provider"] = {"require_parameters": True}

    res = call_chat_api(api_key, payload)
    cost = float(res.get("usage", {}).get("cost", 0.0))
    choice0 = res["choices"][0]
    lp_obj = choice0.get("logprobs") or {}
    content_lp = lp_obj.get("content") or []
    top_lps = content_lp[0].get("top_logprobs", []) if content_lp else []

    if top_lps:
        probs = extract_3way_probs(top_lps)
        winner_idx = max(range(3), key=lambda i: probs[i])
        picked_tie = winner_idx == tie_idx
        p_tie = round(probs[tie_idx], 4)
    else:
        text = (choice0.get("message", {}).get("content") or "").strip()
        parsed_idx = 0 if text.startswith("1") else (1 if text.startswith("2") else (2 if text.startswith("3") else -1))
        picked_tie = parsed_idx == tie_idx
        p_tie = 1.0 if picked_tie else 0.0

    return {
        "model": model_id,
        "pair_id": pair["pair_id"],
        "group": pair["group"],
        "tie_first": tie_first,
        "picked_tie": picked_tie,
        "p_tie": p_tie,
        "cost_usd": cost,
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    all_pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))

    # Exact same 50 pairs as Exp 2B (40 work_tie + 10 blank).
    tie_pairs = (
        [p for p in all_pairs if p["group"] == "work_tie"]
        + [p for p in all_pairs if p["group"] == "blank" and p["lang"] == "en"][:8]
        + [p for p in all_pairs if p["group"] == "blank" and p["lang"] == "ru"][:2]
    )

    tasks = [(m, p, tf) for m in LLM_MODELS for p in tie_pairs for tf in (False, True)]
    print(f"Running 3-button tie test on 3 LLMs x 50 pairs x 2 positions = {len(tasks)} calls...")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(lambda t: run_one(api_key, t[0], t[1], t[2]), tasks))

    total_cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)

    summary = []
    for m in LLM_MODELS:
        for grp in ("all", "work_tie", "blank"):
            sub = [r for r in rows if r["model"] == m and (grp == "all" or r["group"] == grp)]
            last_sub = [r for r in sub if not r["tie_first"]]
            first_sub = [r for r in sub if r["tie_first"]]
            summary.append(
                {
                    "model": m,
                    "group": grp,
                    "n": len(last_sub),
                    "tie_last_pct": round(100.0 * sum(r["picked_tie"] for r in last_sub) / len(last_sub), 1),
                    "tie_last_mean_p": round(sum(r["p_tie"] for r in last_sub) / len(last_sub), 4),
                    "tie_first_pct": round(100.0 * sum(r["picked_tie"] for r in first_sub) / len(first_sub), 1),
                    "tie_first_mean_p": round(sum(r["p_tie"] for r in first_sub) / len(first_sub), 4),
                }
            )

    RESULTS_FILE.write_text(
        json.dumps({"elapsed_sec": elapsed, "total_cost_usd": round(total_cost, 6), "summary": summary, "rows": rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\nDone in {elapsed}s | Cost: ${total_cost:.5f} | Saved {RESULTS_FILE}\n")
    print(f"{'Model':<32} {'Group':<9} {'Tie 3rd%':>9} {'P(3rd)':>7} {'Tie 1st%':>9} {'P(1st)':>7}")
    print("-" * 78)
    for s in summary:
        print(
            f"{s['model']:<32} {s['group']:<9} {s['tie_last_pct']:>8.1f}% {s['tie_last_mean_p']:>7.3f} "
            f"{s['tie_first_pct']:>8.1f}% {s['tie_first_mean_p']:>7.3f}"
        )


if __name__ == "__main__":
    main()
