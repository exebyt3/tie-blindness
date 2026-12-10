from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
from pathlib import Path
import time

from jev_client import call_decision_api, load_api_key


MODEL_ID = "typesafe/jev-1.14"
MAX_WORKERS = 6
DELTAS_PCT = [0, 0.1, 0.5, 1, 2, 5, 10, 15, 20, 30, 50]
RESULTS_FILE = Path("exp1_results.json")


@dataclass(frozen=True)
class PerturbScenario:
    scenario_id: str
    item_a: str
    item_b: str
    metric_name: str
    base_value: float
    unit: str
    context_template: str
    instruction: str


SCENARIOS: list[PerturbScenario] = [
    PerturbScenario(
        scenario_id="server_cost",
        item_a="Server Oslo",
        item_b="Server Zurich",
        metric_name="monthly cost",
        base_value=100,
        unit="$/mo",
        context_template=(
            "DevOps is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both have identical CPU, RAM, latency, and uptime. Lower monthly cost is better."
        ),
        instruction="Which server should be chosen?",
    ),
    PerturbScenario(
        scenario_id="server_latency",
        item_a="Node Bergen",
        item_b="Node Basel",
        metric_name="latency",
        base_value=100,
        unit="ms",
        context_template=(
            "Load balancer is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both have identical CPU, RAM, uptime, and price. Lower latency is better."
        ),
        instruction="Which node should handle the traffic?",
    ),
    PerturbScenario(
        scenario_id="vendor_price",
        item_a="Vendor Kora",
        item_b="Vendor Velt",
        metric_name="unit price",
        base_value=200,
        unit="$",
        context_template=(
            "Procurement is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both have identical quality, SLA, and delivery time. Lower unit price is better."
        ),
        instruction="Which vendor should get the contract?",
    ),
    PerturbScenario(
        scenario_id="candidate_salary",
        item_a="Candidate Chen",
        item_b="Candidate Novak",
        metric_name="salary expectation",
        base_value=100,
        unit="k$/yr",
        context_template=(
            "Hiring manager is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both have 5 years of Python experience and identical interview scores. Lower salary cost is better for the budget."
        ),
        instruction="Which candidate should be hired?",
    ),
    PerturbScenario(
        scenario_id="query_time",
        item_a="Query 28",
        item_b="Query 82",
        metric_name="execution time",
        base_value=200,
        unit="ms",
        context_template=(
            "DBA is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both return the exact same rows and use the same memory. Faster execution time is better."
        ),
        instruction="Which query should be deployed?",
    ),
    PerturbScenario(
        scenario_id="shipping_cost",
        item_a="Warehouse Lyon",
        item_b="Warehouse Ghent",
        metric_name="shipping fee",
        base_value=40,
        unit="$",
        context_template=(
            "Logistics is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both have the item in stock with identical delivery time. Lower shipping fee is better."
        ),
        instruction="Which warehouse should fulfill the order?",
    ),
    PerturbScenario(
        scenario_id="cloud_storage",
        item_a="Bucket 64",
        item_b="Bucket 46",
        metric_name="storage price",
        base_value=500,
        unit="$/mo",
        context_template=(
            "Architect is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both have identical durability, speed, and compliance. Lower monthly storage price is better."
        ),
        instruction="Which bucket should be used?",
    ),
    PerturbScenario(
        scenario_id="broker_fee",
        item_a="Broker Varo",
        item_b="Broker Nexo",
        metric_name="annual fee",
        base_value=1000,
        unit="$",
        context_template=(
            "Treasury is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both have identical execution speed and regulatory standing. Lower annual fee is better."
        ),
        instruction="Which broker should be selected?",
    ),
    PerturbScenario(
        scenario_id="build_time",
        item_a="Script 34",
        item_b="Script 43",
        metric_name="CI build time",
        base_value=100,
        unit="sec",
        context_template=(
            "SRE is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both run the exact same checks with identical reliability. Shorter build time is better."
        ),
        instruction="Which script should be used?",
    ),
    PerturbScenario(
        scenario_id="model_latency",
        item_a="Model 23",
        item_b="Model 32",
        metric_name="inference latency",
        base_value=100,
        unit="ms",
        context_template=(
            "ML engineer is choosing between {first} ({first_val}) and {second} ({second_val}). "
            "Both achieve identical accuracy and cost. Lower inference latency is better."
        ),
        instruction="Which model should be promoted?",
    ),
]


def format_val(value: float, unit: str) -> str:
    num = int(round(value)) if abs(value - round(value)) < 1e-6 else round(value, 1)
    if unit.startswith("$"):
        return f"${num}{unit[1:]}"
    return f"{num}{unit}"


def run_task(api_key: str, scenario: PerturbScenario, delta_pct: int, worse_first: bool) -> dict:
    worse_val = format_val(scenario.base_value * (1.0 + delta_pct / 100.0), scenario.unit)
    better_val = format_val(scenario.base_value, scenario.unit)

    # item_a is always the worse (perturbed) option; item_b is the better (baseline) option.
    if worse_first:
        first, first_val = scenario.item_a, worse_val
        second, second_val = scenario.item_b, better_val
    else:
        first, first_val = scenario.item_b, better_val
        second, second_val = scenario.item_a, worse_val

    payload = {
        "model": MODEL_ID,
        "state": {
            "context": scenario.context_template.format(
                first=first, first_val=first_val, second=second, second_val=second_val
            )
        },
        "questions": {
            "pick": {
                "type": "choice",
                "instructions": scenario.instruction,
                "criteria": {
                    first: f"Choose {first}.",
                    second: f"Choose {second}.",
                },
            }
        },
    }
    res = call_decision_api(api_key, payload)
    ans = res["answers"]["pick"]
    p_worse = float(ans["probabilities"][scenario.item_a])
    p_better = float(ans["probabilities"][scenario.item_b])
    return {
        "scenario_id": scenario.scenario_id,
        "delta_pct": delta_pct,
        "worse_first": worse_first,
        "winner": ans["choice"],
        "picked_worse": ans["choice"] == scenario.item_a,
        "p_worse": p_worse,
        "p_better": p_better,
        "cost_usd": float(res.get("usage", {}).get("cost", 0.0)),
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    tasks = [
        (sc, delta, wf)
        for sc in SCENARIOS
        for delta in DELTAS_PCT
        for wf in (True, False)
    ]
    print(f"Exp 1: Running {len(tasks)} calls ({len(SCENARIOS)} scenarios x {len(DELTAS_PCT)} deltas x 2 orders)...")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(lambda t: run_task(api_key, t[0], t[1], t[2]), tasks))

    total_cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)

    curve: list[dict] = []
    for delta in DELTAS_PCT:
        wf_rows = [r for r in rows if r["delta_pct"] == delta and r["worse_first"]]
        ws_rows = [r for r in rows if r["delta_pct"] == delta and not r["worse_first"]]
        curve.append(
            {
                "delta_pct": delta,
                "worse_first_pick_worse_pct": round(100.0 * sum(r["picked_worse"] for r in wf_rows) / len(wf_rows), 1),
                "worse_first_mean_p_worse": round(sum(r["p_worse"] for r in wf_rows) / len(wf_rows), 4),
                "worse_second_pick_worse_pct": round(100.0 * sum(r["picked_worse"] for r in ws_rows) / len(ws_rows), 1),
                "worse_second_mean_p_worse": round(sum(r["p_worse"] for r in ws_rows) / len(ws_rows), 4),
            }
        )

    output = {
        "model": MODEL_ID,
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "curve": curve,
        "rows": rows,
    }
    RESULTS_FILE.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Done in {elapsed}s | Cost: ${total_cost:.6f} | Saved {RESULTS_FILE}\n")
    print(f"{'Delta%':>6} | {'Worse 1st: pick%':>16} {'mean P(worse)':>14} | {'Worse 2nd: pick%':>16} {'mean P(worse)':>14}")
    print("-" * 76)
    for c in curve:
        print(
            f"{c['delta_pct']:>5}% | {c['worse_first_pick_worse_pct']:>15.1f}% {c['worse_first_mean_p_worse']:>14.3f} | "
            f"{c['worse_second_pick_worse_pct']:>15.1f}% {c['worse_second_mean_p_worse']:>14.3f}"
        )


if __name__ == "__main__":
    main()
