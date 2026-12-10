from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from exp3_compare_models import compute_pair_metrics
from jev_client import call_decision_api, load_api_key


MODEL_ID = "typesafe/jev-1.14"
MAX_WORKERS = 6
RESULTS_FILE = Path("exp10_tradeoffs_results.json")


# 32 realistic multi-attribute trade-offs (no strictly dominating option).
TRADEOFFS = [
    ("tr01", "Server Oslo", "Server Zurich", "$100/mo, 65ms latency", "$115/mo, 50ms latency", "DevOps is choosing between {first} ({fv}) and {second} ({sv}).", "Which server should be chosen?"),
    ("tr02", "Candidate Chen", "Candidate Novak", "6 yrs exp, asks $130k", "4 yrs exp, asks $110k", "Hiring manager is choosing between {first} ({fv}) and {second} ({sv}).", "Which candidate should be hired?"),
    ("tr03", "Vendor Kora", "Vendor Velt", "$50/unit, 7-day shipping", "$55/unit, 3-day shipping", "Procurement is choosing between {first} ({fv}) and {second} ({sv}).", "Which vendor should be selected?"),
    ("tr04", "Reply 14", "Reply 41", "concise 2 sentences, formal", "warm 5 sentences, friendly", "QA is choosing between {first} ({fv}) and {second} ({sv}) to send.", "Which reply should be sent?"),
    ("tr05", "Model 23", "Model 32", "92% F1, 180ms latency", "90% F1, 80ms latency", "ML engineer is choosing between {first} ({fv}) and {second} ({sv}).", "Which model should be deployed?"),
    ("tr06", "Hotel Nord", "Hotel Sud", "$120/night, 20 min to center", "$150/night, 5 min to center", "Traveler is choosing between {first} ({fv}) and {second} ({sv}).", "Which hotel should be booked?"),
    ("tr07", "Plan Quant", "Plan Pulse", "low risk, 6% return", "moderate risk, 9% return", "Finance is choosing between {first} ({fv}) and {second} ({sv}).", "Which plan should be approved?"),
    ("tr08", "Warehouse Lyon", "Warehouse Ghent", "$12 fee, 98% on-time", "$16 fee, 99.5% on-time", "Logistics is choosing between {first} ({fv}) and {second} ({sv}).", "Which warehouse should be used?"),
    ("tr09", "Laptop Crest", "Laptop Vale", "1.1 kg, 10h battery", "1.5 kg, 16h battery", "Buyer is choosing between {first} ({fv}) and {second} ({sv}).", "Which laptop should be bought?"),
    ("tr10", "DB Spark", "DB Stone", "faster writes, 2x RAM use", "slower writes, half RAM use", "Architect is choosing between {first} ({fv}) and {second} ({sv}).", "Which database should be chosen?"),
    ("tr11", "Office Riga", "Office Tartu", "larger space, 40 min commute", "smaller space, 15 min commute", "Ops is choosing between {first} ({fv}) and {second} ({sv}).", "Which office should be leased?"),
    ("tr12", "Ad Banner 19", "Ad Banner 91", "higher CTR (3.2%), lower retention", "lower CTR (2.4%), higher retention", "Growth is choosing between {first} ({fv}) and {second} ({sv}).", "Which banner should run?"),
    ("tr13", "Flight Dawn", "Flight Dusk", "nonstop, $420", "1 stop (2h layover), $310", "Traveler is choosing between {first} ({fv}) and {second} ({sv}).", "Which flight should be booked?"),
    ("tr14", "Cache Red", "Cache Blue", "99.9% hit rate, cold start 5m", "98% hit rate, instant start", "SRE is choosing between {first} ({fv}) and {second} ({sv}).", "Which cache should be deployed?"),
    ("tr15", "Agency Mira", "Agency Talo", "strong design, 6-week timeline", "solid design, 3-week timeline", "Marketing is choosing between {first} ({fv}) and {second} ({sv}).", "Which agency should be hired?"),
    ("tr16", "Phone Arc", "Phone Beam", "better camera, 1-day battery", "good camera, 2-day battery", "Customer is choosing between {first} ({fv}) and {second} ({sv}).", "Which phone should be chosen?"),
    ("tr17", "Codec V1", "Codec V2", "20% smaller files, 2x encode CPU", "larger files, fast encode", "Media team is choosing between {first} ({fv}) and {second} ({sv}).", "Which codec should be used?"),
    ("tr18", "Cluster Bergen", "Cluster Basel", "99.99% SLA, $1400/mo", "99.9% SLA, $950/mo", "Infra is choosing between {first} ({fv}) and {second} ({sv}).", "Which cluster should host the app?"),
    ("tr19", "Course Alpha", "Course Beta", "deep theory, 12 weeks", "hands-on projects, 6 weeks", "Student is choosing between {first} ({fv}) and {second} ({sv}).", "Which course should be taken?"),
    ("tr20", "Broker Varo", "Broker Nexo", "0.05% fee, basic UI", "0.10% fee, advanced analytics", "Trader is choosing between {first} ({fv}) and {second} ({sv}).", "Which broker should be used?"),
    ("tr21", "Policy Flex", "Policy Lock", "cancel anytime, $60/mo", "1-year lock, $45/mo", "Subscriber is choosing between {first} ({fv}) and {second} ({sv}).", "Which policy should be picked?"),
    ("tr22", "Router East", "Router West", "10 Gbps peak, older firmware", "5 Gbps peak, latest security", "NetOps is choosing between {first} ({fv}) and {second} ({sv}).", "Which router should be installed?"),
    ("tr23", "Backup Full", "Backup Delta", "fast restore, 4 TB storage", "slower restore, 1 TB storage", "Admin is choosing between {first} ({fv}) and {second} ({sv}).", "Which backup strategy should be used?"),
    ("tr24", "Sensor Drift", "Sensor Pulse", "±0.1°C precision, $180", "±0.5°C precision, $75", "Hardware team is choosing between {first} ({fv}) and {second} ({sv}).", "Which sensor should be ordered?"),
    ("tr25", "Queue FIFO", "Queue Priority", "strict fairness, higher tail latency", "lower tail latency, rare starvation", "Backend is choosing between {first} ({fv}) and {second} ({sv}).", "Which queue should be used?"),
    ("tr26", "Print Matte", "Print Gloss", "no glare, softer colors", "vivid colors, shows fingerprints", "Designer is choosing between {first} ({fv}) and {second} ({sv}).", "Which print finish should be chosen?"),
    ("tr27", "Train Express", "Train Sleeper", "4 hours daytime, $90", "8 hours overnight, $65", "Passenger is choosing between {first} ({fv}) and {second} ({sv}).", "Which train should be taken?"),
    ("tr28", "Suite Core", "Suite Plus", "simpler setup, fewer plugins", "rich plugins, steeper learning curve", "Team is choosing between {first} ({fv}) and {second} ({sv}).", "Which tool suite should be adopted?"),
    ("tr29", "Loan Short", "Loan Long", "3 years, higher monthly payment", "5 years, lower monthly payment", "Borrower is choosing between {first} ({fv}) and {second} ({sv}).", "Which loan should be chosen?"),
    ("tr30", "Layout Lira", "Layout Nota", "more info above fold, busier look", "cleaner whitespace, requires scroll", "UX team is choosing between {first} ({fv}) and {second} ({sv}).", "Which layout should be shipped?"),
    ("tr31", "Supplier Riven", "Supplier Caden", "local stock, 8% higher cost", "overseas stock, 8% lower cost", "Supply chain is choosing between {first} ({fv}) and {second} ({sv}).", "Which supplier should be chosen?"),
    ("tr32", "Script 34", "Script 43", "zero dependencies, 300 lines", "uses 2 libraries, 60 lines", "Engineer is choosing between {first} ({fv}) and {second} ({sv}).", "Which script should be merged?"),
]


def run_tradeoff(api_key: str, item: tuple) -> dict:
    tid, a, b, av, bv, tmpl, instr = item
    choice_results = {}
    cost = 0.0
    resolved = MODEL_ID

    for s_ord in ("AB", "BA"):
        for c_ord in ("AB", "BA"):
            f, fv, s, sv = (a, av, b, bv) if s_ord == "AB" else (b, bv, a, av)
            c1, c2 = (a, b) if c_ord == "AB" else (b, a)
            payload = {
                "model": MODEL_ID,
                "state": {"context": tmpl.format(first=f, fv=fv, second=s, sv=sv)},
                "questions": {
                    "pick": {
                        "type": "choice",
                        "instructions": instr,
                        "criteria": {c1: f"Choose {c1}.", c2: f"Choose {c2}."},
                    }
                },
            }
            res = call_decision_api(api_key, payload)
            ans = res["answers"]["pick"]
            resolved = res.get("model", resolved)
            cost += float(res.get("usage", {}).get("cost", 0.0))
            choice_results[f"S_{s_ord}__C_{c_ord}"] = {
                "winner": ans["choice"],
                "p_a": float(ans["probabilities"][a]),
                "p_b": float(ans["probabilities"][b]),
            }

    pair_meta = {"pair_id": tid, "lang": "en", "group": "tradeoff", "item_a": a, "item_b": b}
    return compute_pair_metrics(pair_meta, choice_results, None, resolved, cost)


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    print(f"Exp 10: Running {len(TRADEOFFS)} multi-attribute trade-offs (128 calls)...")

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(lambda x: run_tradeoff(api_key, x), TRADEOFFS))

    total_cost = sum(r["cost_usd"] for r in rows)
    elapsed = round(time.time() - started, 2)
    n = len(rows)
    ms = [r["metrics"] for r in rows]

    summary = {
        "n": n,
        "any_flip_pct": round(100.0 * sum(1 for m in ms if m["any_flip"]) / n, 1),
        "state_flip_pct": round(100.0 * sum(1 for m in ms if m["state_flip"]) / n, 1),
        "criteria_flip_pct": round(100.0 * sum(1 for m in ms if m["criteria_flip"]) / n, 1),
        "mean_state_effect": round(sum(m["state_effect_p_a"] for m in ms) / n, 4),
        "mean_abs_state_effect": round(sum(abs(m["state_effect_p_a"]) for m in ms) / n, 4),
        "mean_criteria_effect": round(sum(m["criteria_effect_p_a"] for m in ms) / n, 4),
        "mean_abs_criteria_effect": round(sum(abs(m["criteria_effect_p_a"]) for m in ms) / n, 4),
        "mean_max_winner_p": round(sum(m["max_winner_p"] for m in ms) / n, 4),
    }

    RESULTS_FILE.write_text(
        json.dumps({"elapsed_sec": elapsed, "total_cost_usd": round(total_cost, 6), "summary": summary, "rows": rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Done in {elapsed}s | Cost: ${total_cost:.5f} | Saved {RESULTS_FILE}\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
