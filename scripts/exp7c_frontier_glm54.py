from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import sys
import time

from audit_stats import audit_model_slice
from exp3_compare_models import compute_pair_metrics, summarize_model
from exp7_llm_json_schema import extract_json_choice_probs
from jev_client import call_chat_api, load_api_key


MODEL_ID = "z-ai/glm-5.4"
EFFORT = sys.argv[1] if len(sys.argv) > 1 else "low"
MODEL_LABEL = f"z-ai/glm-5.4 (JSON+reason:{EFFORT})"
STORE_KEY = f"{MODEL_ID}__reason_{EFFORT}"
MAX_WORKERS = 6
PAIRS_FILE = Path("pairs.json")
EXP7_RESULTS_FILE = Path("exp7_llm_json_results.json")
EXP7_SUMMARY_FILE = Path("exp7_llm_json_summary.json")
AUDIT_FILE = Path("audit_stats_summary.json")


def run_glm_pair(api_key: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    sys_prompt = (
        "Выбери один вариант и верни валидный JSON по схеме."
        if is_ru
        else "Pick one option and return valid JSON matching the schema."
    )

    choice_results = {}
    total_cost = 0.0
    resolved_model = MODEL_ID

    for state_order in ("AB", "BA"):
        for enum_order in ("AB", "BA"):
            s1, s2 = (a, b) if state_order == "AB" else (b, a)
            e1, e2 = (a, b) if enum_order == "AB" else (b, a)
            context = pair["state_template"].format(first=s1, second=s2)
            user_prompt = f"{context}\n{pair['choice_instruction']}"

            payload = {
                "model": MODEL_ID,
                "temperature": 0,
                "max_tokens": 2048 if EFFORT == "high" else 256,
                "logprobs": True,
                "top_logprobs": 5,
                "reasoning": {"effort": EFFORT},
                "provider": {"require_parameters": True},
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "pick_one",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "properties": {
                                "choice": {"type": "string", "enum": [e1, e2]},
                            },
                            "required": ["choice"],
                            "additionalProperties": False,
                        },
                    },
                },
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }

            res = call_chat_api(api_key, payload)
            resolved_model = res.get("model", resolved_model)
            total_cost += float(res.get("usage", {}).get("cost", 0.0))

            choice0 = res["choices"][0]
            raw_content = (choice0.get("message", {}).get("content") or "").strip()
            try:
                parsed_choice = json.loads(raw_content).get("choice", "")
            except json.JSONDecodeError:
                parsed_choice = a if a in raw_content else (b if b in raw_content else "")

            lp_obj = choice0.get("logprobs") or {}
            content_lp = lp_obj.get("content") or []
            p_a, p_b = extract_json_choice_probs(content_lp, a, b, parsed_choice)

            winner = parsed_choice if parsed_choice in (a, b) else (a if p_a >= p_b else b)
            choice_results[f"S_{state_order}__C_{enum_order}"] = {
                "winner": winner,
                "p_a": round(p_a, 4),
                "p_b": round(p_b, 4),
            }

    return compute_pair_metrics(pair, choice_results, None, resolved_model, total_cost)


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))

    print(f"Running {MODEL_LABEL} on {len(pairs)} pairs (480 calls)...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(lambda p: run_glm_pair(api_key, p), pairs))

    cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)
    summary_entry = summarize_model(MODEL_LABEL, rows)

    exp7_res = json.loads(EXP7_RESULTS_FILE.read_text(encoding="utf-8"))
    exp7_sum = json.loads(EXP7_SUMMARY_FILE.read_text(encoding="utf-8"))
    exp7_res["rows"][STORE_KEY] = rows
    exp7_sum["comparison"] = [m for m in exp7_sum["comparison"] if m["model"] != MODEL_LABEL] + [summary_entry]
    exp7_sum["costs_by_model"][STORE_KEY] = round(cost, 6)
    exp7_sum["total_cost_usd"] = round(sum(exp7_sum["costs_by_model"].values()), 6)
    exp7_res["summary"] = exp7_sum

    EXP7_RESULTS_FILE.write_text(json.dumps(exp7_res, indent=2, ensure_ascii=False), encoding="utf-8")
    EXP7_SUMMARY_FILE.write_text(json.dumps(exp7_sum, indent=2, ensure_ascii=False), encoding="utf-8")

    audit = json.loads(AUDIT_FILE.read_text(encoding="utf-8"))
    rng = random.Random(42)
    for s_name, pred in (
        ("tie_and_blank", lambda r: r["group"] in ("work_tie", "blank")),
        ("work_tie", lambda r: r["group"] == "work_tie"),
        ("blank", lambda r: r["group"] == "blank"),
        ("everyday", lambda r: r["group"] == "everyday"),
    ):
        audit[s_name] = [x for x in audit[s_name] if x["label"] != MODEL_LABEL]
        audit[s_name].append(audit_model_slice(MODEL_LABEL, [r for r in rows if pred(r)], rng))
    AUDIT_FILE.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nDone in {elapsed}s | Cost: ${cost:.5f}")
    for sl in ("all", "everyday", "blank", "work_tie"):
        s = summary_entry[sl]
        print(
            f"{sl:<9} | Flip={s['any_flip_pct']:>5.1f}% | StFlp={s['state_flip_pct']:>5.1f}% | "
            f"CrFlp={s['criteria_flip_pct']:>5.1f}% | dState={s['mean_state_effect']:>+.3f} | "
            f"dCrit={s['mean_criteria_effect']:>+.3f} | MaxP={s['mean_max_winner_p']:.3f} | P>=75%={s['overconf_ge_75_pct']:>5.1f}%"
        )
    tb = [x for x in audit["tie_and_blank"] if x["label"] == MODEL_LABEL][0]
    print(f"\ntie_and_blank 95% CI: Flip={tb['flip_pct_ci']}, dState={tb['d_state_pct_ci']}, dCrit={tb['d_crit_pct_ci']}, Sat0/1={tb['saturated_0_or_1_pct']}%, NonSatMaxP={tb['non_saturated_mean_max_p']}%")


if __name__ == "__main__":
    main()
