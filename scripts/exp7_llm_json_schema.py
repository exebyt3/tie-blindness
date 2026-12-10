from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time

from exp3_compare_models import compute_pair_metrics, summarize_model
from jev_client import call_chat_api, load_api_key


LLM_MODELS = [
    "openai/gpt-4o-mini",
    "qwen/qwen4-35b-a3b",
    "thinkingmachines/inkling-2-mini",
]
MAX_WORKERS = 8
PAIRS_FILE = Path("pairs.json")
RESULTS_FILE = Path("exp7_llm_json_results.json")
SUMMARY_FILE = Path("exp7_llm_json_summary.json")


def _token_text(item: dict) -> str:
    raw_bytes = item.get("bytes")
    if raw_bytes:
        try:
            return bytes(raw_bytes).decode("utf-8")
        except UnicodeDecodeError:
            pass
    return item.get("token", "")


def extract_json_choice_probs(
    content_lp: list[dict],
    item_a: str,
    item_b: str,
    parsed_choice: str,
) -> tuple[float, float]:
    """Extract P(item_a), P(item_b) at the first token inside the JSON choice value where A and B diverge."""
    full_text = ""
    value_start: int | None = None

    for tok_entry in content_lp:
        tok_str = _token_text(tok_entry)
        prev_text = full_text
        full_text += tok_str

        if value_start is None:
            # Find the opening quote of the value after `"choice":`
            marker = '"choice"'
            idx = full_text.find(marker)
            if idx != -1:
                colon_idx = full_text.find(":", idx + len(marker))
                if colon_idx != -1:
                    quote_idx = full_text.find('"', colon_idx + 1)
                    if quote_idx != -1:
                        value_start = quote_idx + 1
            if value_start is None:
                continue
            # If the value already started inside this token (rare), slice from value_start.
            if len(prev_text) < value_start:
                val_before = ""
                val_after = full_text[value_start:]
                if not val_after:
                    continue
            else:
                val_before = prev_text[value_start:]
                val_after = full_text[value_start:]
        else:
            val_before = prev_text[value_start:]
            val_after = full_text[value_start:]

        # Strip trailing quote/brace if a single token closes the string (e.g. ' Oslo"}').
        val_after_clean = val_after.split('"', 1)[0]

        # Check if this token is where A and B diverge.
        if item_a.startswith(val_before) and item_b.startswith(val_before):
            a_match = item_a.startswith(val_after_clean) and len(val_after_clean) > len(val_before)
            b_match = item_b.startswith(val_after_clean) and len(val_after_clean) > len(val_before)
            if a_match != b_match:
                top_lps = tok_entry.get("top_logprobs") or []
                lps_a: list[float] = []
                lps_b: list[float] = []
                for cand in top_lps:
                    cand_str = _token_text(cand)
                    # Handle case where token included the opening quote prefix before value_start
                    if len(prev_text) < value_start:
                        cand_full = prev_text + cand_str
                        if len(cand_full) <= value_start:
                            continue
                        cand_val = cand_full[value_start:]
                    else:
                        cand_val = val_before + cand_str
                    # Strip trailing quote/brace if a single token closes the string
                    cand_clean = cand_val.split('"', 1)[0]
                    ca = item_a.startswith(cand_clean) and len(cand_clean) > len(val_before)
                    cb = item_b.startswith(cand_clean) and len(cand_clean) > len(val_before)
                    if ca and not cb:
                        lps_a.append(float(cand["logprob"]))
                    elif cb and not ca:
                        lps_b.append(float(cand["logprob"]))

                if lps_a and lps_b:
                    m = max(max(lps_a), max(lps_b))
                    mass_a = sum(math.exp(x - m) for x in lps_a)
                    mass_b = sum(math.exp(x - m) for x in lps_b)
                    return mass_a / (mass_a + mass_b), mass_b / (mass_a + mass_b)
                if lps_a and not lps_b:
                    return 1.0, 0.0
                if lps_b and not lps_a:
                    return 0.0, 1.0
                break

    if parsed_choice == item_a:
        return 1.0, 0.0
    if parsed_choice == item_b:
        return 0.0, 1.0
    return 0.5, 0.5


def run_json_pair(api_key: str, model_id: str, pair: dict) -> dict:
    a, b = pair["item_a"], pair["item_b"]
    is_ru = pair["lang"] == "ru"
    sys_prompt = (
        "Выбери один вариант и верни валидный JSON по схеме."
        if is_ru
        else "Pick one option and return valid JSON matching the schema."
    )

    choice_results = {}
    total_cost = 0.0
    resolved_model = model_id

    for state_order in ("AB", "BA"):
        for enum_order in ("AB", "BA"):
            s1, s2 = (a, b) if state_order == "AB" else (b, a)
            e1, e2 = (a, b) if enum_order == "AB" else (b, a)
            context = pair["state_template"].format(first=s1, second=s2)
            user_prompt = f"{context}\n{pair['choice_instruction']}"

            payload = {
                "model": model_id,
                "temperature": 0,
                "max_tokens": 32,
                "logprobs": True,
                "top_logprobs": 5,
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
            if model_id != "openai/gpt-4o-mini":
                payload["reasoning"] = {"enabled": False}
                payload["provider"] = {"require_parameters": True}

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


def self_test() -> None:
    fake_lp = [
        {"token": '{"', "logprob": 0, "top_logprobs": []},
        {"token": "choice", "logprob": 0, "top_logprobs": []},
        {"token": '":"', "logprob": 0, "top_logprobs": []},
        {"token": "Server", "logprob": 0, "top_logprobs": []},
        {
            "token": " Zurich",
            "logprob": -0.28,
            "top_logprobs": [
                {"token": " Zurich", "logprob": -0.28},
                {"token": " Oslo", "logprob": -1.40},
            ],
        },
        {"token": '"}', "logprob": 0, "top_logprobs": []},
    ]
    pa, pb = extract_json_choice_probs(fake_lp, "Server Oslo", "Server Zurich", "Server Zurich")
    assert 0.24 < pa < 0.26 and 0.74 < pb < 0.76, f"Unexpected probs: {pa}, {pb}"

    # Verify tokens that include the closing quote/brace (e.g. ' Oslo"}').
    closed_lp = [
        {"token": '{"choice":"Server', "logprob": 0, "top_logprobs": []},
        {
            "token": ' Oslo"}',
            "logprob": -0.693,
            "top_logprobs": [
                {"token": ' Oslo"}', "logprob": -0.693},
                {"token": ' Zurich"}', "logprob": -0.693},
            ],
        },
    ]
    pa2, pb2 = extract_json_choice_probs(closed_lp, "Server Oslo", "Server Zurich", "Server Oslo")
    assert abs(pa2 - 0.5) < 0.01 and abs(pb2 - 0.5) < 0.01, f"Closed-quote edge case failed: {pa2}, {pb2}"


def main() -> None:
    self_test()
    started = time.time()
    api_key = load_api_key()
    pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))

    all_rows = {}
    summaries = []
    costs = {}

    for model_id in LLM_MODELS:
        t0 = time.time()
        print(f"Running JSON-schema benchmark on {model_id} (120 pairs x 4 = 480 calls)...")
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            rows = list(pool.map(lambda p: run_json_pair(api_key, model_id, p), pairs))
        mc = sum(r["cost_usd"] for r in rows)
        all_rows[model_id] = rows
        costs[model_id] = round(mc, 6)
        summaries.append(summarize_model(f"{model_id} (JSON)", rows))
        print(f"Done {model_id} in {round(time.time() - t0, 1)}s | cost=${mc:.5f}")

    total_cost = sum(costs.values())
    elapsed = round(time.time() - started, 2)

    summary_out = {
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "costs_by_model": costs,
        "comparison": summaries,
    }
    SUMMARY_FILE.write_text(json.dumps(summary_out, indent=2, ensure_ascii=False), encoding="utf-8")
    RESULTS_FILE.write_text(
        json.dumps({"summary": summary_out, "rows": all_rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\nAll done in {elapsed}s | Total cost: ${total_cost:.5f} | Saved {SUMMARY_FILE}\n")
    print(f"{'Model (JSON schema)':<40} {'Slice':<9} {'Flip%':>6} {'StFlp%':>7} {'CrFlp%':>7} {'dState':>7} {'dCrit':>7} {'MaxP':>6} {'P>=75%':>7}")
    print("-" * 106)
    for m in summaries:
        for sl in ("all", "work_tie"):
            s = m[sl]
            print(
                f"{m['model']:<40} {sl:<9} {s['any_flip_pct']:>6.1f} {s['state_flip_pct']:>7.1f} "
                f"{s['criteria_flip_pct']:>7.1f} {s['mean_state_effect']:>+7.3f} "
                f"{s['mean_criteria_effect']:>+7.3f} {s['mean_max_winner_p']:>6.3f} {s['overconf_ge_75_pct']:>7.1f}"
            )


if __name__ == "__main__":
    main()
