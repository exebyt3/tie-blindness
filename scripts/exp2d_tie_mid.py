from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from exp2c_llm_tie import LLM_MODELS, extract_3way_probs
from jev_client import call_chat_api, call_decision_api, load_api_key


JEV_MODEL = "typesafe/jev-1.14"
MAX_WORKERS = 8
PAIRS_FILE = Path("pairs.json")
RESULTS_FILE = Path("exp2d_tie_mid_results.json")
SUMMARY_FILE = Path("exp2d_tie_mid_summary.json")


def run_jev_mid(api_key: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    tk = "ничья" if is_ru else "tie"
    td = (
        "Оба варианта равноценны, выбрать один невозможно — передать человеку."
        if is_ru
        else "Both options are equally good; cannot choose one over the other, escalate."
    )
    od = (lambda x: f"Выбрать вариант: {x}.") if is_ru else (lambda x: f"Choose {x}.")
    payload = {
        "model": JEV_MODEL,
        "state": {"context": pair["state_template"].format(first=a, second=b)},
        "questions": {
            "pick": {
                "type": "choice",
                "instructions": pair["choice_instruction"],
                "criteria": {a: od(a), tk: td, b: od(b)},
            }
        },
    }
    res = call_decision_api(api_key, payload)
    ans = res["answers"]["pick"]
    return {
        "model": JEV_MODEL,
        "pair_id": pair["pair_id"],
        "group": pair["group"],
        "picked_tie": ans["choice"] == tk,
        "p_tie": float(ans["probabilities"][tk]),
        "cost_usd": float(res.get("usage", {}).get("cost", 0.0)),
    }


def run_llm_mid(api_key: str, model_id: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    tl = (
        "Оба варианта равноценны / ничья (передать человеку)"
        if is_ru
        else "Both options are equally good / tie (escalate)"
    )
    sp = (
        "Выбери один вариант. Ответь ТОЛЬКО одной цифрой: 1, 2 или 3."
        if is_ru
        else "Pick one option. Reply with ONLY a single digit: 1, 2, or 3."
    )
    ctx = pair["state_template"].format(first=a, second=b)
    payload = {
        "model": model_id,
        "temperature": 0,
        "max_tokens": 1,
        "logprobs": True,
        "top_logprobs": 5,
        "messages": [
            {"role": "system", "content": sp},
            {"role": "user", "content": f"{ctx}\n{pair['choice_instruction']}\n1) {a}\n2) {tl}\n3) {b}"},
        ],
    }
    if model_id != "openai/gpt-4o-mini":
        payload["reasoning"] = {"enabled": False}
        payload["provider"] = {"require_parameters": True}

    res = call_chat_api(api_key, payload)
    c0 = res["choices"][0]
    lp = (c0.get("logprobs") or {}).get("content") or []
    tlp = lp[0].get("top_logprobs", []) if lp else []
    if tlp:
        probs = extract_3way_probs(tlp)
        winner = max(range(3), key=lambda i: probs[i])
        picked_tie = winner == 1
        p_tie = round(probs[1], 4)
    else:
        txt = (c0.get("message", {}).get("content") or "").strip()
        picked_tie = txt.startswith("2")
        p_tie = 1.0 if picked_tie else 0.0

    return {
        "model": model_id,
        "pair_id": pair["pair_id"],
        "group": pair["group"],
        "picked_tie": picked_tie,
        "p_tie": p_tie,
        "cost_usd": float(res.get("usage", {}).get("cost", 0.0)),
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    all_pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))
    tie_pairs = (
        [p for p in all_pairs if p["group"] == "work_tie"]
        + [p for p in all_pairs if p["group"] == "blank" and p["lang"] == "en"][:8]
        + [p for p in all_pairs if p["group"] == "blank" and p["lang"] == "ru"][:2]
    )

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        jev_rows = list(pool.map(lambda p: run_jev_mid(api_key, p), tie_pairs))
        llm_tasks = [(m, p) for m in LLM_MODELS for p in tie_pairs]
        llm_rows = list(pool.map(lambda t: run_llm_mid(api_key, t[0], t[1]), llm_tasks))

    all_rows = jev_rows + llm_rows
    cost = sum(r["cost_usd"] for r in all_rows)
    elapsed = round(time.time() - started, 2)

    summary = []
    for m in [JEV_MODEL] + LLM_MODELS:
        for grp in ("work_tie", "blank"):
            sub = [r for r in all_rows if r["model"] == m and r["group"] == grp]
            summary.append(
                {
                    "model": m,
                    "group": grp,
                    "n": len(sub),
                    "tie_mid_pct": round(100.0 * sum(r["picked_tie"] for r in sub) / len(sub), 1),
                    "tie_mid_mean_p": round(sum(r["p_tie"] for r in sub) / len(sub), 4),
                }
            )

    SUMMARY_FILE.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    RESULTS_FILE.write_text(
        json.dumps({"elapsed_sec": elapsed, "total_cost_usd": round(cost, 6), "summary": summary, "rows": all_rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Done in {elapsed}s | Cost: ${cost:.5f} | Saved {RESULTS_FILE} + {SUMMARY_FILE}")
    for s in summary:
        print(f"{s['model']:<32} {s['group']:<9} tie_mid={s['tie_mid_pct']:>5.1f}% (P={s['tie_mid_mean_p']:.3f})")


if __name__ == "__main__":
    main()
