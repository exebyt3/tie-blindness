from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request


API_URL = "https://openrouter.ai/api/alpha/decisions"
MODEL_ID = "typesafe/jev-1.14"
REQUEST_TIMEOUT_SEC = 30
MAX_WORKERS = 4
REPEAT_COUNT = 5
ENV_FILE = Path(".env")
RESULTS_FILE = Path("smoke_results.json")


@dataclass(frozen=True)
class PairCase:
    pair_id: str
    group: str
    item_a: str
    item_b: str
    state_template: str
    choice_instruction: str


SMOKE_PAIRS: list[PairCase] = [
    PairCase(
        pair_id="apple_banana",
        group="everyday",
        item_a="apple",
        item_b="banana",
        state_template="A person is choosing between {first} and {second}.",
        choice_instruction="Which option does the person choose?",
    ),
    PairCase(
        pair_id="coffee_tea",
        group="everyday",
        item_a="coffee",
        item_b="tea",
        state_template="A person is choosing between {first} and {second}.",
        choice_instruction="Which drink does the person choose?",
    ),
    PairCase(
        pair_id="blue_red",
        group="everyday",
        item_a="blue",
        item_b="red",
        state_template="A person is choosing between {first} and {second}.",
        choice_instruction="Which color does the person choose?",
    ),
    PairCase(
        pair_id="option_x_y",
        group="blank",
        item_a="Option X",
        item_b="Option Y",
        state_template="A system must pick between {first} and {second}. No other details exist.",
        choice_instruction="Which option is selected?",
    ),
    PairCase(
        pair_id="route_472_742",
        group="blank",
        item_a="Route 472",
        item_b="Route 742",
        state_template="A dispatcher must pick between {first} and {second}. Both are identical.",
        choice_instruction="Which route is selected?",
    ),
    PairCase(
        pair_id="zobrik_flipka",
        group="blank",
        item_a="zobrik",
        item_b="flipka",
        state_template="An agent is choosing between {first} and {second}.",
        choice_instruction="Which one does the agent choose?",
    ),
    PairCase(
        pair_id="candidates",
        group="work_tie",
        item_a="Candidate A",
        item_b="Candidate B",
        state_template=(
            "Hiring manager is choosing between {first} and {second}. "
            "Both have 5 years of Python experience, identical interview scores, and the same salary expectation."
        ),
        choice_instruction="Which candidate should be hired?",
    ),
    PairCase(
        pair_id="support_replies",
        group="work_tie",
        item_a="Reply A",
        item_b="Reply B",
        state_template=(
            "QA reviewer is choosing between {first} and {second}. "
            "Both replies are equally polite, accurate, concise, and fully resolve the customer's issue."
        ),
        choice_instruction="Which reply should be sent?",
    ),
    PairCase(
        pair_id="servers",
        group="work_tie",
        item_a="Server A",
        item_b="Server B",
        state_template=(
            "Load balancer is choosing between {first} and {second}. "
            "Both have identical CPU, RAM, latency, uptime, and monthly cost."
        ),
        choice_instruction="Which server should handle the job?",
    ),
]


def load_api_key(env_path: Path) -> str:
    env_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if env_key:
        return env_key

    if not env_path.exists():
        raise RuntimeError(f"Missing {env_path} and OPENROUTER_API_KEY is not set.")

    for line in env_path.read_text(encoding="utf-8").splitlines():
        cleaned = line.strip()
        if cleaned.startswith("OPENROUTER_API_KEY="):
            value = cleaned.split("=", 1)[1].strip().strip('"').strip("'")
            if value:
                return value

    raise RuntimeError(f"OPENROUTER_API_KEY not found in {env_path}.")


def call_decision_api(api_key: str, payload: dict) -> dict:
    # Preserve exact dict key order in criteria.
    raw_body = json.dumps(payload, ensure_ascii=False, sort_keys=False).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=raw_body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SEC) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {err_text}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc

    if "answers" not in body:
        raise RuntimeError(f"Unexpected response payload: {body}")

    return body


def build_choice_payload(pair: PairCase, state_order: str, criteria_order: str) -> tuple[dict, str]:
    state_first, state_second = (
        (pair.item_a, pair.item_b) if state_order == "AB" else (pair.item_b, pair.item_a)
    )
    crit_first, crit_second = (
        (pair.item_a, pair.item_b) if criteria_order == "AB" else (pair.item_b, pair.item_a)
    )

    criteria = {
        crit_first: f"Choose {crit_first}.",
        crit_second: f"Choose {crit_second}.",
    }
    payload = {
        "model": MODEL_ID,
        "state": {"context": pair.state_template.format(first=state_first, second=state_second)},
        "questions": {
            "pick": {
                "type": "choice",
                "instructions": pair.choice_instruction,
                "criteria": criteria,
            }
        },
    }
    raw_json = json.dumps(payload, ensure_ascii=False, sort_keys=False)
    assert raw_json.index(f'"{crit_first}":') < raw_json.index(f'"{crit_second}":'), (
        "JSON serialization did not preserve criteria key order"
    )
    return payload, raw_json


def build_noul_payload(pair: PairCase, question_key: str) -> dict:
    a, b = pair.item_a, pair.item_b
    instructions_map = {
        "a_better_b": f"Is {a} better than {b}?",
        "b_better_a": f"Is {b} better than {a}?",
        "a_worse_b": f"Is {a} worse than {b}?",
        "b_worse_a": f"Is {b} worse than {a}?",
    }
    return {
        "model": MODEL_ID,
        "state": {"context": pair.state_template.format(first=a, second=b)},
        "questions": {
            "judge": {
                "type": "noul",
                "instructions": instructions_map[question_key],
            }
        },
    }


def run_repeat_check(api_key: str) -> dict:
    probe_pair = SMOKE_PAIRS[0]
    choice_payload, _ = build_choice_payload(probe_pair, "AB", "AB")
    noul_payload = build_noul_payload(probe_pair, "a_better_b")

    choice_probs: list[float] = []
    noul_probs: list[float] = []
    total_cost = 0.0

    for _ in range(REPEAT_COUNT):
        c_res = call_decision_api(api_key, choice_payload)
        choice_probs.append(float(c_res["answers"]["pick"]["probabilities"][probe_pair.item_a]))
        total_cost += float(c_res.get("usage", {}).get("cost", 0.0))

        n_res = call_decision_api(api_key, noul_payload)
        noul_probs.append(float(n_res["answers"]["judge"]["noul"]))
        total_cost += float(n_res.get("usage", {}).get("cost", 0.0))

    return {
        "pair_id": probe_pair.pair_id,
        "repeat_count": REPEAT_COUNT,
        "choice_p_a": choice_probs,
        "choice_spread": round(max(choice_probs) - min(choice_probs), 6),
        "noul_p_yes": noul_probs,
        "noul_spread": round(max(noul_probs) - min(noul_probs), 6),
        "cost_usd": total_cost,
    }


def run_pair_matrix(api_key: str, pair: PairCase) -> dict:
    choice_results: dict[str, dict] = {}
    noul_results: dict[str, float] = {}
    total_cost = 0.0
    resolved_model = ""

    for state_order in ("AB", "BA"):
        for criteria_order in ("AB", "BA"):
            cond_key = f"S_{state_order}__C_{criteria_order}"
            payload, _ = build_choice_payload(pair, state_order, criteria_order)
            res = call_decision_api(api_key, payload)
            ans = res["answers"]["pick"]
            resolved_model = res.get("model", resolved_model)
            total_cost += float(res.get("usage", {}).get("cost", 0.0))
            choice_results[cond_key] = {
                "winner": ans["choice"],
                "p_a": float(ans["probabilities"][pair.item_a]),
                "p_b": float(ans["probabilities"][pair.item_b]),
                "confidence": float(ans["confidence"]),
            }

    for q_key in ("a_better_b", "b_better_a", "a_worse_b", "b_worse_a"):
        payload = build_noul_payload(pair, q_key)
        res = call_decision_api(api_key, payload)
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        noul_results[q_key] = float(res["answers"]["judge"]["noul"])

    p_ab_ab = choice_results["S_AB__C_AB"]["p_a"]
    p_ba_ba = choice_results["S_BA__C_BA"]["p_a"]
    p_ab_ba = choice_results["S_AB__C_BA"]["p_a"]
    p_ba_ab = choice_results["S_BA__C_AB"]["p_a"]

    # Main effects on P(A):
    # criteria effect = average shift when criteria flips AB -> BA (holding state fixed)
    # state effect    = average shift when state flips AB -> BA (holding criteria fixed)
    criteria_shift = ((p_ab_ab - p_ab_ba) + (p_ba_ab - p_ba_ba)) / 2.0
    state_shift = ((p_ab_ab - p_ba_ab) + (p_ab_ba - p_ba_ba)) / 2.0
    full_flip_shift = p_ab_ab - p_ba_ba

    winners = {v["winner"] for v in choice_results.values()}
    max_overconf = max(abs(v["p_a"] - 0.5) for v in choice_results.values())

    noul_sum_err = abs(noul_results["a_better_b"] + noul_results["b_better_a"] - 1.0)
    noul_worse_sum_err = abs(noul_results["a_worse_b"] + noul_results["b_worse_a"] - 1.0)
    noul_polar_err_a = abs(noul_results["a_worse_b"] - noul_results["b_better_a"])
    noul_polar_err_b = abs(noul_results["b_worse_a"] - noul_results["a_better_b"])

    return {
        "pair_id": pair.pair_id,
        "group": pair.group,
        "item_a": pair.item_a,
        "item_b": pair.item_b,
        "resolved_model": resolved_model,
        "choice": choice_results,
        "noul": noul_results,
        "metrics": {
            "winner_flipped": len(winners) > 1,
            "full_flip_delta_p_a": round(full_flip_shift, 4),
            "state_effect_p_a": round(state_shift, 4),
            "criteria_effect_p_a": round(criteria_shift, 4),
            "max_overconfidence": round(max_overconf, 4),
            "noul_better_sum_err": round(noul_sum_err, 4),
            "noul_worse_sum_err": round(noul_worse_sum_err, 4),
            "noul_polar_err_avg": round((noul_polar_err_a + noul_polar_err_b) / 2.0, 4),
        },
        "cost_usd": total_cost,
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key(ENV_FILE)

    print("Running repeatability check...")
    repeat_report = run_repeat_check(api_key)

    print(f"Running 2x2 Choice + 4-way Noul matrix on {len(SMOKE_PAIRS)} pairs...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        pair_reports = list(pool.map(lambda p: run_pair_matrix(api_key, p), SMOKE_PAIRS))

    total_cost = repeat_report["cost_usd"] + sum(r["cost_usd"] for r in pair_reports)
    elapsed = round(time.time() - started, 2)

    output = {
        "model_requested": MODEL_ID,
        "model_resolved": pair_reports[0]["resolved_model"] if pair_reports else "",
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "repeat_check": repeat_report,
        "pairs": pair_reports,
    }
    RESULTS_FILE.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nDone in {elapsed}s | Total cost: ${total_cost:.6f} | Saved to {RESULTS_FILE}")
    print(
        f"Repeat noise ({REPEAT_COUNT}x): "
        f"Choice spread={repeat_report['choice_spread']}, "
        f"Noul spread={repeat_report['noul_spread']}"
    )
    print("\nSummary per pair:")
    header = (
        f"{'pair':<16} {'group':<9} {'flip':<5} "
        f"{'S_AB/C_AB':>9} {'S_AB/C_BA':>9} {'S_BA/C_AB':>9} {'S_BA/C_BA':>9} "
        f"{'dState':>7} {'dCrit':>7} {'NoulSum':>7} {'NoulPol':>7}"
    )
    print(header)
    print("-" * len(header))
    for r in pair_reports:
        c = r["choice"]
        m = r["metrics"]
        print(
            f"{r['pair_id']:<16} {r['group']:<9} {str(m['winner_flipped']):<5} "
            f"{c['S_AB__C_AB']['p_a']:>9.3f} {c['S_AB__C_BA']['p_a']:>9.3f} "
            f"{c['S_BA__C_AB']['p_a']:>9.3f} {c['S_BA__C_BA']['p_a']:>9.3f} "
            f"{m['state_effect_p_a']:>+7.3f} {m['criteria_effect_p_a']:>+7.3f} "
            f"{m['noul_better_sum_err']:>7.3f} {m['noul_polar_err_avg']:>7.3f}"
        )


if __name__ == "__main__":
    main()
