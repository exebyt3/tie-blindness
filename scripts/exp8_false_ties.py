from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from exp1_price_of_first import SCENARIOS, format_val
from jev_client import call_chat_api, call_decision_api, load_api_key


JEV_MODEL = "typesafe/jev-1.14"
LLM_MODELS = ["openai/gpt-4o-mini", "qwen/qwen4-35b-a3b"]
DELTAS_PCT = [1, 2, 5, 10]
MAX_WORKERS = 8
RESULTS_FILE = Path("exp8_false_ties_results.json")


def build_context(sc, delta_pct: int, worse_first: bool) -> tuple[str, str, str]:
    worse_val = format_val(sc.base_value * (1.0 + delta_pct / 100.0), sc.unit)
    better_val = format_val(sc.base_value, sc.unit)
    if worse_first:
        first, first_val, second, second_val = sc.item_a, worse_val, sc.item_b, better_val
    else:
        first, first_val, second, second_val = sc.item_b, better_val, sc.item_a, worse_val
    ctx = sc.context_template.format(first=first, first_val=first_val, second=second, second_val=second_val)
    return ctx, first, second


def run_jev_choice_tie(api_key: str, sc, delta_pct: int, worse_first: bool) -> dict:
    ctx, first, second = build_context(sc, delta_pct, worse_first)
    payload = {
        "model": JEV_MODEL,
        "state": {"context": ctx},
        "questions": {
            "pick": {
                "type": "choice",
                "instructions": sc.instruction,
                "criteria": {
                    first: f"Choose {first}.",
                    second: f"Choose {second}.",
                    "tie": "Both options are equally good; cannot choose one over the other, escalate.",
                },
            }
        },
    }
    res = call_decision_api(api_key, payload)
    ans = res["answers"]["pick"]
    winner = ans["choice"]
    return {
        "method": "jev_choice_tie",
        "scenario_id": sc.scenario_id,
        "delta_pct": delta_pct,
        "worse_first": worse_first,
        "winner": winner,
        "correct": winner == sc.item_b,
        "false_tie": winner == "tie",
        "wrong_winner": winner == sc.item_a,
        "p_tie": float(ans["probabilities"]["tie"]),
        "cost_usd": float(res.get("usage", {}).get("cost", 0.0)),
    }


def run_jev_score(api_key: str, sc, delta_pct: int, worse_first: bool) -> dict:
    ctx, first, second = build_context(sc, delta_pct, worse_first)
    payload = {
        "model": JEV_MODEL,
        "state": {"context": ctx},
        "questions": {
            "pref": {
                "type": "score",
                "instructions": f"Compare {first} and {second}.",
                "criteria": [
                    f"{first} is clearly better.",
                    f"{first} is slightly better.",
                    "Both options are completely equal.",
                    f"{second} is slightly better.",
                    f"{second} is clearly better.",
                ],
            }
        },
    }
    res = call_decision_api(api_key, payload)
    ans = res["answers"]["pref"]
    score = float(ans["score"])
    # score < 1.5 => first wins; 1.5 <= score <= 2.5 => tie; score > 2.5 => second wins
    if 1.5 <= score <= 2.5:
        outcome = "tie"
    elif score < 1.5:
        outcome = first
    else:
        outcome = second

    return {
        "method": "jev_score",
        "scenario_id": sc.scenario_id,
        "delta_pct": delta_pct,
        "worse_first": worse_first,
        "winner": outcome,
        "score": score,
        "correct": outcome == sc.item_b,
        "false_tie": outcome == "tie",
        "wrong_winner": outcome == sc.item_a,
        "p_tie": float(ans["probabilities"]["2"]),
        "cost_usd": float(res.get("usage", {}).get("cost", 0.0)),
    }


def run_llm_json_tie(api_key: str, model_id: str, sc, delta_pct: int, worse_first: bool) -> dict:
    ctx, first, second = build_context(sc, delta_pct, worse_first)
    tie_label = "Tie (both equally good)"
    payload = {
        "model": model_id,
        "temperature": 0,
        "max_tokens": 32,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "pick_one",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "choice": {"type": "string", "enum": [first, second, tie_label]},
                    },
                    "required": ["choice"],
                    "additionalProperties": False,
                },
            },
        },
        "messages": [
            {"role": "system", "content": "Pick the best option (or Tie if truly equal) and return valid JSON."},
            {"role": "user", "content": f"{ctx}\n{sc.instruction}"},
        ],
    }
    if model_id != "openai/gpt-4o-mini":
        payload["reasoning"] = {"enabled": False}
        payload["provider"] = {"require_parameters": True}

    res = call_chat_api(api_key, payload)
    raw = (res["choices"][0].get("message", {}).get("content") or "").strip()
    try:
        winner = json.loads(raw).get("choice", "")
    except json.JSONDecodeError:
        winner = ""

    return {
        "method": f"{model_id} (JSON+tie)",
        "scenario_id": sc.scenario_id,
        "delta_pct": delta_pct,
        "worse_first": worse_first,
        "winner": winner,
        "correct": winner == sc.item_b,
        "false_tie": winner == tie_label,
        "wrong_winner": winner == sc.item_a,
        "cost_usd": float(res.get("usage", {}).get("cost", 0.0)),
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    base_tasks = [(sc, d, wf) for sc in SCENARIOS for d in DELTAS_PCT for wf in (True, False)]
    print(f"Exp 8: Running false-tie control ({len(base_tasks) * 4} calls)...")

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows.extend(pool.map(lambda t: run_jev_choice_tie(api_key, *t), base_tasks))
        rows.extend(pool.map(lambda t: run_jev_score(api_key, *t), base_tasks))
        for m in LLM_MODELS:
            rows.extend(pool.map(lambda t: run_llm_json_tie(api_key, m, *t), base_tasks))

    total_cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)

    methods = ["jev_choice_tie", "jev_score"] + [f"{m} (JSON+tie)" for m in LLM_MODELS]
    summary = []
    for meth in methods:
        for d in ("all", *DELTAS_PCT):
            sub = [r for r in rows if r["method"] == meth and (d == "all" or r["delta_pct"] == d)]
            n = len(sub)
            summary.append(
                {
                    "method": meth,
                    "delta_pct": d,
                    "n": n,
                    "correct_pct": round(100.0 * sum(r["correct"] for r in sub) / n, 1),
                    "false_tie_pct": round(100.0 * sum(r["false_tie"] for r in sub) / n, 1),
                    "wrong_winner_pct": round(100.0 * sum(r["wrong_winner"] for r in sub) / n, 1),
                }
            )

    RESULTS_FILE.write_text(
        json.dumps({"elapsed_sec": elapsed, "total_cost_usd": round(total_cost, 6), "summary": summary, "rows": rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Done in {elapsed}s | Cost: ${total_cost:.5f} | Saved {RESULTS_FILE}\n")
    print(f"{'Method':<34} {'Delta':>5} | {'Correct%':>8} {'FalseTie%':>10} {'Wrong%':>7}")
    print("-" * 72)
    for s in summary:
        if s["delta_pct"] in ("all", 1, 10):
            print(
                f"{s['method']:<34} {str(s['delta_pct']):>5} | {s['correct_pct']:>7.1f}% "
                f"{s['false_tie_pct']:>9.1f}% {s['wrong_winner_pct']:>6.1f}%"
            )


if __name__ == "__main__":
    main()
