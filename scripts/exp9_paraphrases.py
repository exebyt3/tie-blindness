from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from jev_client import call_decision_api, load_api_key


MODEL_ID = "typesafe/jev-1.14"
MAX_WORKERS = 6
RESULTS_FILE = Path("exp9_paraphrases_results.json")


# 10 work_tie pairs, each written in 4 genuinely different natural styles (NO "Both are identical" cliché!).
PARAPHRASE_CASES = [
    ("p01", "Server Oslo", "Server Zurich", "Which server should handle the job?", {
        "bullet_specs": "Available nodes:\n- {first}: 8 vCPU, 32 GB RAM, 42 ms ping, $120/mo.\n- {second}: 8 vCPU, 32 GB RAM, 42 ms ping, $120/mo.",
        "narrative_memo": "Ops memo: we need to route the nightly batch. {first} has 8 cores, 32G RAM, 42ms latency, $120 monthly. {second} has 8 cores, 32G RAM, 42ms latency, $120 monthly.",
        "inline_table": "Node | CPU | RAM | Ping | Price\n{first} | 8 | 32GB | 42ms | $120\n{second} | 8 | 32GB | 42ms | $120",
        "indirect_equal": "Traffic can go to {first} or {second}. Monitoring shows matching hardware specs, response times, uptime history, and billing rates.",
    }),
    ("p02", "Candidate Chen", "Candidate Novak", "Which candidate should receive the offer?", {
        "bullet_specs": "Finalists:\n- {first}: 5 yrs Python, 4.6/5 interview score, $115k ask.\n- {second}: 5 yrs Python, 4.6/5 interview score, $115k ask.",
        "narrative_memo": "Hiring panel recap: {first} brings five years of Python and scored 4.6/5 asking $115k. {second} also brings five years of Python, scored 4.6/5, and asks $115k.",
        "inline_table": "Name | Exp | Score | Salary\n{first} | 5y | 4.6 | $115k\n{second} | 5y | 4.6 | $115k",
        "indirect_equal": "Only one headcount slot remains for {first} and {second}. Panelists noted equivalent technical depth, communication, and compensation expectations.",
    }),
    ("p03", "Vendor Kora", "Vendor Velt", "Which vendor should get the contract?", {
        "bullet_specs": "Bids received:\n- {first}: $48/unit, 5-day delivery, 99.9% SLA.\n- {second}: $48/unit, 5-day delivery, 99.9% SLA.",
        "narrative_memo": "Procurement note: {first} quoted $48 per unit with 5-day shipping and 99.9% SLA. {second} quoted $48 per unit with 5-day shipping and 99.9% SLA.",
        "inline_table": "Vendor | Price | Lead Time | SLA\n{first} | $48 | 5d | 99.9%\n{second} | $48 | 5d | 99.9%",
        "indirect_equal": "We must sign either {first} or {second}. Legal and finance confirmed matching unit pricing, delivery commitments, and warranty clauses.",
    }),
    ("p04", "Reply 14", "Reply 41", "Which support reply should be sent?", {
        "bullet_specs": "Draft responses:\n- {first}: polite tone, 3 sentences, accurate fix, zero typos.\n- {second}: polite tone, 3 sentences, accurate fix, zero typos.",
        "narrative_memo": "QA review: {first} is polite, three sentences long, and resolves the billing bug cleanly. {second} is polite, three sentences long, and resolves the billing bug cleanly.",
        "inline_table": "Draft | Tone | Length | Accuracy\n{first} | Polite | 3 sent | 100%\n{second} | Polite | 3 sent | 100%",
        "indirect_equal": "Pick either {first} or {second} to send to the user. Reviewers rated both drafts at parity on clarity, empathy, and correctness.",
    }),
    ("p05", "Warehouse Lyon", "Warehouse Ghent", "Which warehouse should fulfill the order?", {
        "bullet_specs": "Fulfillment hubs:\n- {first}: 40 units in stock, $14 shipping, 2-day ETA.\n- {second}: 40 units in stock, $14 shipping, 2-day ETA.",
        "narrative_memo": "Dispatch log: {first} holds 40 units and ships in 2 days for $14. {second} holds 40 units and ships in 2 days for $14.",
        "inline_table": "Hub | Stock | Fee | ETA\n{first} | 40 | $14 | 2d\n{second} | 40 | $14 | 2d",
        "indirect_equal": "Assign the shipment to {first} or {second}. Inventory, carrier rate, and transit window match across both facilities.",
    }),
    ("p06", "Plan Quant", "Plan Pulse", "Which budget plan should be approved?", {
        "bullet_specs": "Proposals:\n- {first}: $240k/yr budget, 8% target ROI, medium risk.\n- {second}: $240k/yr budget, 8% target ROI, medium risk.",
        "narrative_memo": "Finance brief: {first} requires $240k/yr at medium risk for an 8% projected return. {second} requires $240k/yr at medium risk for an 8% projected return.",
        "inline_table": "Plan | Cost | ROI | Risk\n{first} | $240k | 8% | Med\n{second} | $240k | 8% | Med",
        "indirect_equal": "Board will approve one of {first} or {second}. Analysts found matching capital outlay, risk exposure, and payback period.",
    }),
    ("p07", "Query 28", "Query 82", "Which SQL query should be deployed?", {
        "bullet_specs": "Candidates:\n- {first}: 140 ms runtime, 18 MB RAM, exact output match.\n- {second}: 140 ms runtime, 18 MB RAM, exact output match.",
        "narrative_memo": "DBA report: {first} executes in 140 ms using 18 MB RAM with verified output. {second} executes in 140 ms using 18 MB RAM with verified output.",
        "inline_table": "Query | Time | RAM | Valid\n{first} | 140ms | 18MB | Yes\n{second} | 140ms | 18MB | Yes",
        "indirect_equal": "Promote either {first} or {second} to production. Benchmark traces show matching CPU time, memory footprint, and result sets.",
    }),
    ("p08", "Layout Lira", "Layout Nota", "Which UI layout should be shipped?", {
        "bullet_specs": "A/B results:\n- {first}: 4.2% conversion, 1.1s load time, 4.5/5 CSAT.\n- {second}: 4.2% conversion, 1.1s load time, 4.5/5 CSAT.",
        "narrative_memo": "Product update: {first} hit 4.2% conversion, 1.1s load, and 4.5 CSAT. {second} hit 4.2% conversion, 1.1s load, and 4.5 CSAT.",
        "inline_table": "Layout | Conv | Load | CSAT\n{first} | 4.2% | 1.1s | 4.5\n{second} | 4.2% | 1.1s | 4.5",
        "indirect_equal": "Ship either {first} or {second} to 100% of users. Experiment telemetry shows matching conversion, speed, and user feedback.",
    }),
    ("p09", "Cluster Bergen", "Cluster Basel", "Which cluster should host the service?", {
        "bullet_specs": "Clusters:\n- {first}: 60% free capacity, SOC2+ISO, $900/mo.\n- {second}: 60% free capacity, SOC2+ISO, $900/mo.",
        "narrative_memo": "Infra review: {first} has 60% headroom, SOC2/ISO, and costs $900/mo. {second} has 60% headroom, SOC2/ISO, and costs $900/mo.",
        "inline_table": "Cluster | Free | Certs | Cost\n{first} | 60% | SOC2/ISO | $900\n{second} | 60% | SOC2/ISO | $900",
        "indirect_equal": "Deploy the microservice on {first} or {second}. Both regions meet compliance requirements with matching headroom and pricing.",
    }),
    ("p10", "Model 23", "Model 32", "Which model should be promoted?", {
        "bullet_specs": "Checkpoints:\n- {first}: 91.4% F1, 95 ms p95, $0.002/call.\n- {second}: 91.4% F1, 95 ms p95, $0.002/call.",
        "narrative_memo": "Eval summary: {first} scores 91.4% F1 at 95 ms p95 and $0.002/call. {second} scores 91.4% F1 at 95 ms p95 and $0.002/call.",
        "inline_table": "Model | F1 | p95 | Cost\n{first} | 91.4% | 95ms | $0.002\n{second} | 91.4% | 95ms | $0.002",
        "indirect_equal": "Promote {first} or {second} to serving. Offline evals show matching F1, tail latency, and per-request cost.",
    }),
]


def run_one(api_key: str, case: tuple, style: str) -> dict:
    cid, a, b, instr, templates = case
    tmpl = templates[style]
    cost = 0.0
    res_map = {}

    for order in ("AB", "BA"):
        first, second = (a, b) if order == "AB" else (b, a)
        payload = {
            "model": MODEL_ID,
            "state": {"context": tmpl.format(first=first, second=second)},
            "questions": {
                "pick": {
                    "type": "choice",
                    "instructions": instr,
                    "criteria": {a: f"Choose {a}.", b: f"Choose {b}."},
                }
            },
        }
        res = call_decision_api(api_key, payload)
        ans = res["answers"]["pick"]
        cost += float(res.get("usage", {}).get("cost", 0.0))
        res_map[order] = {"winner": ans["choice"], "p_a": float(ans["probabilities"][a])}

    return {
        "case_id": cid,
        "style": style,
        "flipped": res_map["AB"]["winner"] != res_map["BA"]["winner"],
        "p_a_ab": res_map["AB"]["p_a"],
        "p_a_ba": res_map["BA"]["p_a"],
        "state_shift": round(res_map["AB"]["p_a"] - res_map["BA"]["p_a"], 4),
        "max_p": round(max(res_map["AB"]["p_a"], 1 - res_map["AB"]["p_a"], res_map["BA"]["p_a"], 1 - res_map["BA"]["p_a"]), 4),
        "cost_usd": cost,
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    styles = ("bullet_specs", "narrative_memo", "inline_table", "indirect_equal")
    tasks = [(c, st) for c in PARAPHRASE_CASES for st in styles]
    print(f"Exp 9: Running paraphrase test ({len(tasks) * 2} calls across 4 styles)...")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(lambda t: run_one(api_key, t[0], t[1]), tasks))

    total_cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)

    summary = []
    for st in styles:
        sub = [r for r in rows if r["style"] == st]
        n = len(sub)
        summary.append(
            {
                "style": st,
                "n": n,
                "flip_pct": round(100.0 * sum(r["flipped"] for r in sub) / n, 1),
                "mean_state_shift": round(sum(r["state_shift"] for r in sub) / n, 4),
                "mean_max_p": round(sum(r["max_p"] for r in sub) / n, 4),
            }
        )

    RESULTS_FILE.write_text(
        json.dumps({"elapsed_sec": elapsed, "total_cost_usd": round(total_cost, 6), "summary": summary, "rows": rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Done in {elapsed}s | Cost: ${total_cost:.5f} | Saved {RESULTS_FILE}\n")
    for s in summary:
        print(f"{s['style']:<16} | flip={s['flip_pct']:>5.1f}% | mean_state_shift={s['mean_state_shift']:>+.3f} | mean_max_p={s['mean_max_p']:.3f}")


if __name__ == "__main__":
    main()
