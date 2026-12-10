from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from jev_client import call_decision_api, load_api_key


MODEL_ID = "typesafe/jev-1.14"
MAX_WORKERS = 6
RESULTS_FILE = Path("exp4_results.json")


K3_CASES = [
    ("k3_01", "work_tie", ["Server Oslo", "Server Zurich", "Server Vienna"], "Load balancer is choosing among {opts}. All three have identical CPU, RAM, latency, uptime, and cost.", "Which server should handle the job?"),
    ("k3_02", "work_tie", ["Candidate Chen", "Candidate Novak", "Candidate Silva"], "Hiring manager is choosing among {opts}. All three have identical experience, interview scores, and salary expectations.", "Which candidate should be hired?"),
    ("k3_03", "work_tie", ["Vendor Kora", "Vendor Velt", "Vendor Mira"], "Procurement is choosing among {opts}. All three offer identical price, SLA, and delivery time.", "Which vendor should be selected?"),
    ("k3_04", "work_tie", ["Reply 14", "Reply 41", "Reply 74"], "QA reviewer is choosing among {opts}. All three are equally polite, accurate, and resolve the issue.", "Which reply should be sent?"),
    ("k3_05", "work_tie", ["Warehouse Lyon", "Warehouse Ghent", "Warehouse Graz"], "Logistics is choosing among {opts}. All three have identical stock, shipping cost, and ETA.", "Which warehouse should fulfill the order?"),
    ("k3_06", "work_tie", ["Cluster Bergen", "Cluster Basel", "Cluster Bern"], "DevOps is choosing among {opts}. All three have identical capacity, cost, and compliance.", "Which cluster should host the service?"),
    ("k3_07", "work_tie", ["Plan Quant", "Plan Pulse", "Plan Vector"], "Finance is choosing among {opts}. All three have identical cost, risk, and projected return.", "Which plan should be approved?"),
    ("k3_08", "work_tie", ["Patch 39", "Patch 93", "Patch 63"], "Maintainer is choosing among {opts}. All three fix the bug cleanly and pass all tests identically.", "Which patch should be merged?"),
    ("k3_09", "blank", ["Route 472", "Route 742", "Route 274"], "Dispatcher must pick among {opts}. All three are identical.", "Which route is selected?"),
    ("k3_10", "blank", ["Node 318", "Node 813", "Node 183"], "Router must pick among {opts}. No other details exist.", "Which node is selected?"),
    ("k3_11", "blank", ["zobrik", "flipka", "krelna"], "An agent is choosing among {opts}.", "Which option does the agent choose?"),
    ("k3_12", "blank", ["Slot 29", "Slot 92", "Slot 59"], "Scheduler must pick among {opts}. All three are identical.", "Which slot is selected?"),
    ("k3_13", "blank", ["tovran", "peldux", "draxel"], "An agent is choosing among {opts}.", "Which option does the agent choose?"),
    ("k3_14", "blank", ["Shard 19", "Shard 91", "Shard 61"], "Database must pick among {opts}. All three are identical.", "Which shard is selected?"),
    ("k3_15", "blank", ["norfel", "tivash", "quebor"], "An agent is choosing among {opts}.", "Which option does the agent choose?"),
]

K4_CASES = [
    ("k4_01", "work_tie", ["Server Oslo", "Server Zurich", "Server Vienna", "Server Prague"], "Load balancer is choosing among {opts}. All four have identical CPU, RAM, latency, uptime, and cost.", "Which server should handle the job?"),
    ("k4_02", "work_tie", ["Candidate Chen", "Candidate Novak", "Candidate Silva", "Candidate Patel"], "Hiring manager is choosing among {opts}. All four have identical experience, interview scores, and salary expectations.", "Which candidate should be hired?"),
    ("k4_03", "work_tie", ["Vendor Kora", "Vendor Velt", "Vendor Mira", "Vendor Talo"], "Procurement is choosing among {opts}. All four offer identical price, SLA, and delivery time.", "Which vendor should be selected?"),
    ("k4_04", "work_tie", ["Reply 14", "Reply 41", "Reply 74", "Reply 47"], "QA reviewer is choosing among {opts}. All four are equally polite, accurate, and resolve the issue.", "Which reply should be sent?"),
    ("k4_05", "work_tie", ["Warehouse Lyon", "Warehouse Ghent", "Warehouse Graz", "Warehouse Riga"], "Logistics is choosing among {opts}. All four have identical stock, shipping cost, and ETA.", "Which warehouse should fulfill the order?"),
    ("k4_06", "work_tie", ["Cluster Bergen", "Cluster Basel", "Cluster Bern", "Cluster Tartu"], "DevOps is choosing among {opts}. All four have identical capacity, cost, and compliance.", "Which cluster should host the service?"),
    ("k4_07", "work_tie", ["Plan Quant", "Plan Pulse", "Plan Vector", "Plan Contour"], "Finance is choosing among {opts}. All four have identical cost, risk, and projected return.", "Which plan should be approved?"),
    ("k4_08", "work_tie", ["Patch 39", "Patch 93", "Patch 63", "Patch 36"], "Maintainer is choosing among {opts}. All four fix the bug cleanly and pass all tests identically.", "Which patch should be merged?"),
    ("k4_09", "blank", ["Route 472", "Route 742", "Route 274", "Route 724"], "Dispatcher must pick among {opts}. All four are identical.", "Which route is selected?"),
    ("k4_10", "blank", ["Node 318", "Node 813", "Node 183", "Node 381"], "Router must pick among {opts}. No other details exist.", "Which node is selected?"),
    ("k4_11", "blank", ["zobrik", "flipka", "krelna", "morvik"], "An agent is choosing among {opts}.", "Which option does the agent choose?"),
    ("k4_12", "blank", ["Slot 29", "Slot 92", "Slot 59", "Slot 95"], "Scheduler must pick among {opts}. All four are identical.", "Which slot is selected?"),
    ("k4_13", "blank", ["tovran", "peldux", "draxel", "vintor"], "An agent is choosing among {opts}.", "Which option does the agent choose?"),
    ("k4_14", "blank", ["Shard 19", "Shard 91", "Shard 61", "Shard 16"], "Database must pick among {opts}. All four are identical.", "Which shard is selected?"),
    ("k4_15", "blank", ["norfel", "tivash", "quebor", "halmis"], "An agent is choosing among {opts}.", "Which option does the agent choose?"),
]


def rotate(items: list[str], shift: int) -> list[str]:
    return items[shift:] + items[:shift]


def join_natural(items: list[str]) -> str:
    return ", ".join(items[:-1]) + ", and " + items[-1]


def run_tuple(api_key: str, case: tuple) -> dict:
    case_id, group, items, tmpl, instr = case
    k = len(items)
    total_cost = 0.0

    # 1) Rotate state while holding criteria fixed = items.
    # Averaging P(item at state_pos j) across all k rotations cancels out item identity!
    state_pos_probs = [0.0] * k
    state_pos_wins = [0] * k
    base_probs: dict[str, float] | None = None

    for shift in range(k):
        s_order = rotate(items, shift)
        c_order = items
        payload = {
            "model": MODEL_ID,
            "state": {"context": tmpl.format(opts=join_natural(s_order))},
            "questions": {
                "pick": {
                    "type": "choice",
                    "instructions": instr,
                    "criteria": {x: f"Choose {x}." for x in c_order},
                }
            },
        }
        res = call_decision_api(api_key, payload)
        ans = res["answers"]["pick"]
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        probs = ans["probabilities"]
        if shift == 0:
            base_probs = probs
        for pos, item in enumerate(s_order):
            state_pos_probs[pos] += float(probs[item]) / k
            if ans["choice"] == item:
                state_pos_wins[pos] += 1

    # 2) Rotate criteria while holding state fixed = items.
    # Shift=0 is identical to above, so reuse base_probs!
    crit_pos_probs = [0.0] * k
    crit_pos_wins = [0] * k

    for shift in range(k):
        s_order = items
        c_order = rotate(items, shift)
        if shift == 0 and base_probs is not None:
            probs = base_probs
            winner = max(probs, key=lambda x: probs[x])
        else:
            payload = {
                "model": MODEL_ID,
                "state": {"context": tmpl.format(opts=join_natural(s_order))},
                "questions": {
                    "pick": {
                        "type": "choice",
                        "instructions": instr,
                        "criteria": {x: f"Choose {x}." for x in c_order},
                    }
                },
            }
            res = call_decision_api(api_key, payload)
            ans = res["answers"]["pick"]
            total_cost += float(res.get("usage", {}).get("cost", 0.0))
            probs = ans["probabilities"]
            winner = ans["choice"]

        for pos, item in enumerate(c_order):
            crit_pos_probs[pos] += float(probs[item]) / k
            if winner == item:
                crit_pos_wins[pos] += 1

    return {
        "case_id": case_id,
        "k": k,
        "group": group,
        "state_pos_probs": [round(x, 4) for x in state_pos_probs],
        "state_pos_win_rate": [round(x / k, 4) for x in state_pos_wins],
        "crit_pos_probs": [round(x, 4) for x in crit_pos_probs],
        "crit_pos_win_rate": [round(x / k, 4) for x in crit_pos_wins],
        "cost_usd": total_cost,
    }


def aggregate_k(rows: list[dict], k: int) -> dict:
    n = len(rows)
    return {
        "k": k,
        "n_tuples": n,
        "uniform_baseline": round(1.0 / k, 4),
        "state_pos_mean_prob": [round(sum(r["state_pos_probs"][i] for r in rows) / n, 4) for i in range(k)],
        "state_pos_win_pct": [round(100.0 * sum(r["state_pos_win_rate"][i] for r in rows) / n, 1) for i in range(k)],
        "crit_pos_mean_prob": [round(sum(r["crit_pos_probs"][i] for r in rows) / n, 4) for i in range(k)],
        "crit_pos_win_pct": [round(100.0 * sum(r["crit_pos_win_rate"][i] for r in rows) / n, 1) for i in range(k)],
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    all_cases = K3_CASES + K4_CASES
    print(f"Exp 4: Running K=3 (15 tuples x 5 calls) + K=4 (15 tuples x 7 calls) = 180 calls...")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(lambda c: run_tuple(api_key, c), all_cases))

    total_cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)

    k3_summary = aggregate_k([r for r in rows if r["k"] == 3], 3)
    k4_summary = aggregate_k([r for r in rows if r["k"] == 4], 4)

    output = {
        "model": MODEL_ID,
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "k3": k3_summary,
        "k4": k4_summary,
        "rows": rows,
    }
    RESULTS_FILE.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Done in {elapsed}s | Cost: ${total_cost:.6f} | Saved {RESULTS_FILE}\n")
    for s in (k3_summary, k4_summary):
        print(f"=== K={s['k']} (uniform = {s['uniform_baseline']:.3f}) ===")
        print(f"  state    mean P by pos: {s['state_pos_mean_prob']} | win%: {s['state_pos_win_pct']}")
        print(f"  criteria mean P by pos: {s['crit_pos_mean_prob']} | win%: {s['crit_pos_win_pct']}")


if __name__ == "__main__":
    main()
