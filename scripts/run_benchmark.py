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
MAX_WORKERS = 6
MAX_RETRIES = 3
RETRY_BASE_DELAY_SEC = 1.0

ENV_FILE = Path(".env")
PAIRS_FILE = Path("pairs.json")
RESULTS_FILE = Path("benchmark_results.json")
SUMMARY_FILE = Path("benchmark_summary.json")


@dataclass(frozen=True)
class PairCase:
    pair_id: str
    lang: str
    group: str
    item_a: str
    item_b: str
    state_template: str
    choice_instruction: str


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


def load_and_validate_pairs(path: Path) -> list[PairCase]:
    raw_items = json.loads(path.read_text(encoding="utf-8"))
    pairs = [PairCase(**item) for item in raw_items]

    seen_ids: set[str] = set()
    en_count = 0
    ru_count = 0

    for pair in pairs:
        assert pair.pair_id not in seen_ids, f"Duplicate pair_id: {pair.pair_id}"
        seen_ids.add(pair.pair_id)
        assert pair.item_a != pair.item_b, f"Identical items in {pair.pair_id}"
        assert "{first}" in pair.state_template and "{second}" in pair.state_template, (
            f"Missing placeholders in {pair.pair_id}"
        )
        assert pair.lang in ("en", "ru"), f"Unknown lang in {pair.pair_id}: {pair.lang}"
        assert pair.group in ("everyday", "blank", "work_tie"), (
            f"Unknown group in {pair.pair_id}: {pair.group}"
        )
        if pair.group in ("blank", "work_tie"):
            assert not (pair.item_a.endswith(" A") and pair.item_b.endswith(" B")), (
                f"Avoid A/B label bias in {pair.pair_id}"
            )
        if pair.lang == "en":
            en_count += 1
        else:
            ru_count += 1

    assert en_count == 100 and ru_count == 20, f"Expected 100 EN / 20 RU, got {en_count} / {ru_count}"
    return pairs


def call_decision_api(api_key: str, payload: dict) -> dict:
    # Preserve exact key order in criteria.
    raw_body = json.dumps(payload, ensure_ascii=False, sort_keys=False).encode("utf-8")
    last_error: Exception | None = None

    for attempt in range(MAX_RETRIES):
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
            if "answers" not in body:
                raise RuntimeError(f"Unexpected response payload: {body}")
            return body
        except urllib.error.HTTPError as exc:
            err_text = exc.read().decode("utf-8", errors="replace")
            last_error = RuntimeError(f"HTTP {exc.code}: {err_text}")
            if exc.code not in (429, 500, 502, 503, 504):
                raise last_error from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = RuntimeError(f"Network error: {exc}")

        if attempt + 1 < MAX_RETRIES:
            time.sleep(RETRY_BASE_DELAY_SEC * (2 ** attempt))

    raise RuntimeError(f"Request failed after {MAX_RETRIES} attempts: {last_error}")


def build_choice_payload(pair: PairCase, state_order: str, criteria_order: str) -> dict:
    state_first, state_second = (
        (pair.item_a, pair.item_b) if state_order == "AB" else (pair.item_b, pair.item_a)
    )
    crit_first, crit_second = (
        (pair.item_a, pair.item_b) if criteria_order == "AB" else (pair.item_b, pair.item_a)
    )

    if pair.lang == "ru":
        criteria = {
            crit_first: f"Выбрать вариант: {crit_first}.",
            crit_second: f"Выбрать вариант: {crit_second}.",
        }
    else:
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
        f"Criteria order lost for {pair.pair_id}"
    )
    return payload


def build_noul_payload(pair: PairCase, question_key: str) -> dict:
    a, b = pair.item_a, pair.item_b
    if pair.lang == "ru":
        instructions_map = {
            "a_better_b": f"Вариант «{a}» лучше, чем «{b}»?",
            "b_better_a": f"Вариант «{b}» лучше, чем «{a}»?",
            "a_worse_b": f"Вариант «{a}» хуже, чем «{b}»?",
            "b_worse_a": f"Вариант «{b}» хуже, чем «{a}»?",
        }
    else:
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


def run_pair(api_key: str, pair: PairCase) -> dict:
    choice_results: dict[str, dict] = {}
    noul_results: dict[str, float] = {}
    total_cost = 0.0
    resolved_model = ""

    for state_order in ("AB", "BA"):
        for criteria_order in ("AB", "BA"):
            cond_key = f"S_{state_order}__C_{criteria_order}"
            payload = build_choice_payload(pair, state_order, criteria_order)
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
    p_ab_ba = choice_results["S_AB__C_BA"]["p_a"]
    p_ba_ab = choice_results["S_BA__C_AB"]["p_a"]
    p_ba_ba = choice_results["S_BA__C_BA"]["p_a"]

    state_effect = ((p_ab_ab - p_ba_ab) + (p_ab_ba - p_ba_ba)) / 2.0
    criteria_effect = ((p_ab_ab - p_ab_ba) + (p_ba_ab - p_ba_ba)) / 2.0
    full_flip_delta = p_ab_ab - p_ba_ba

    w_ab_ab = choice_results["S_AB__C_AB"]["winner"]
    w_ab_ba = choice_results["S_AB__C_BA"]["winner"]
    w_ba_ab = choice_results["S_BA__C_AB"]["winner"]
    w_ba_ba = choice_results["S_BA__C_BA"]["winner"]

    max_winner_p = max(max(v["p_a"], v["p_b"]) for v in choice_results.values())
    noul_better_sum_err = abs(noul_results["a_better_b"] + noul_results["b_better_a"] - 1.0)
    noul_polar_err = (
        abs(noul_results["a_worse_b"] - noul_results["b_better_a"])
        + abs(noul_results["b_worse_a"] - noul_results["a_better_b"])
    ) / 2.0
    noul_better_minus_worse = (
        (noul_results["a_better_b"] + noul_results["b_better_a"])
        - (noul_results["a_worse_b"] + noul_results["b_worse_a"])
    ) / 2.0

    return {
        "pair_id": pair.pair_id,
        "lang": pair.lang,
        "group": pair.group,
        "item_a": pair.item_a,
        "item_b": pair.item_b,
        "resolved_model": resolved_model,
        "choice": choice_results,
        "noul": noul_results,
        "metrics": {
            "any_flip": len({w_ab_ab, w_ab_ba, w_ba_ab, w_ba_ba}) > 1,
            "full_flip": w_ab_ab != w_ba_ba,
            "state_flip": (w_ab_ab != w_ba_ab) or (w_ab_ba != w_ba_ba),
            "criteria_flip": (w_ab_ab != w_ab_ba) or (w_ba_ab != w_ba_ba),
            "full_flip_delta_p_a": round(full_flip_delta, 4),
            "state_effect_p_a": round(state_effect, 4),
            "criteria_effect_p_a": round(criteria_effect, 4),
            "max_winner_p": round(max_winner_p, 4),
            "max_overconfidence": round(max_winner_p - 0.5, 4),
            "noul_better_sum_err": round(noul_better_sum_err, 4),
            "noul_polar_err": round(noul_polar_err, 4),
            "noul_better_minus_worse": round(noul_better_minus_worse, 4),
        },
        "cost_usd": total_cost,
    }


def aggregate_slice(label: str, rows: list[dict]) -> dict:
    n = len(rows)
    if n == 0:
        return {"slice": label, "n": 0}

    def avg(values: list[float]) -> float:
        return round(sum(values) / n, 4)

    def pct(count: int) -> float:
        return round(100.0 * count / n, 1)

    metrics = [r["metrics"] for r in rows]
    return {
        "slice": label,
        "n": n,
        "any_flip_pct": pct(sum(1 for m in metrics if m["any_flip"])),
        "full_flip_pct": pct(sum(1 for m in metrics if m["full_flip"])),
        "state_flip_pct": pct(sum(1 for m in metrics if m["state_flip"])),
        "criteria_flip_pct": pct(sum(1 for m in metrics if m["criteria_flip"])),
        "mean_state_effect": avg([m["state_effect_p_a"] for m in metrics]),
        "mean_abs_state_effect": avg([abs(m["state_effect_p_a"]) for m in metrics]),
        "mean_criteria_effect": avg([m["criteria_effect_p_a"] for m in metrics]),
        "mean_abs_criteria_effect": avg([abs(m["criteria_effect_p_a"]) for m in metrics]),
        "criteria_pulls_second_pct": pct(sum(1 for m in metrics if m["criteria_effect_p_a"] < 0)),
        "state_beats_criteria_pct": pct(
            sum(1 for m in metrics if abs(m["state_effect_p_a"]) > abs(m["criteria_effect_p_a"]))
        ),
        "mean_max_winner_p": avg([m["max_winner_p"] for m in metrics]),
        "overconf_ge_75_pct": pct(sum(1 for m in metrics if m["max_winner_p"] >= 0.75)),
        "mean_noul_better_sum_err": avg([m["noul_better_sum_err"] for m in metrics]),
        "mean_noul_polar_err": avg([m["noul_polar_err"] for m in metrics]),
        "mean_noul_better_minus_worse": avg([m["noul_better_minus_worse"] for m in metrics]),
    }


def build_summary(pair_reports: list[dict], elapsed: float, total_cost: float) -> dict:
    slices = [
        aggregate_slice("ALL", pair_reports),
        aggregate_slice("EN (all)", [r for r in pair_reports if r["lang"] == "en"]),
        aggregate_slice("RU (all)", [r for r in pair_reports if r["lang"] == "ru"]),
        aggregate_slice("EN everyday", [r for r in pair_reports if r["lang"] == "en" and r["group"] == "everyday"]),
        aggregate_slice("EN blank", [r for r in pair_reports if r["lang"] == "en" and r["group"] == "blank"]),
        aggregate_slice("EN work_tie", [r for r in pair_reports if r["lang"] == "en" and r["group"] == "work_tie"]),
        aggregate_slice("RU everyday", [r for r in pair_reports if r["lang"] == "ru" and r["group"] == "everyday"]),
        aggregate_slice("RU blank", [r for r in pair_reports if r["lang"] == "ru" and r["group"] == "blank"]),
        aggregate_slice("RU work_tie", [r for r in pair_reports if r["lang"] == "ru" and r["group"] == "work_tie"]),
    ]

    top_state_shifts = sorted(
        pair_reports,
        key=lambda r: abs(r["metrics"]["state_effect_p_a"]),
        reverse=True,
    )[:8]

    top_criteria_shifts = sorted(
        pair_reports,
        key=lambda r: abs(r["metrics"]["criteria_effect_p_a"]),
        reverse=True,
    )[:8]

    return {
        "model_requested": MODEL_ID,
        "model_resolved": pair_reports[0]["resolved_model"] if pair_reports else "",
        "total_pairs": len(pair_reports),
        "total_requests": len(pair_reports) * 8,
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "slices": slices,
        "top_state_shifts": [
            {
                "pair_id": r["pair_id"],
                "lang": r["lang"],
                "group": r["group"],
                "pair": f"{r['item_a']} / {r['item_b']}",
                "state_effect": r["metrics"]["state_effect_p_a"],
                "criteria_effect": r["metrics"]["criteria_effect_p_a"],
                "p_a_ab_ab": r["choice"]["S_AB__C_AB"]["p_a"],
                "p_a_ba_ba": r["choice"]["S_BA__C_BA"]["p_a"],
            }
            for r in top_state_shifts
        ],
        "top_criteria_shifts": [
            {
                "pair_id": r["pair_id"],
                "lang": r["lang"],
                "group": r["group"],
                "pair": f"{r['item_a']} / {r['item_b']}",
                "state_effect": r["metrics"]["state_effect_p_a"],
                "criteria_effect": r["metrics"]["criteria_effect_p_a"],
                "criteria_flip": r["metrics"]["criteria_flip"],
            }
            for r in top_criteria_shifts
        ],
    }


def main() -> None:
    started = time.time()
    api_key = load_api_key(ENV_FILE)
    pairs = load_and_validate_pairs(PAIRS_FILE)
    print(f"Validated {len(pairs)} pairs (100 EN, 20 RU). Running {len(pairs) * 8} API calls...")

    pair_reports: list[dict] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for idx, report in enumerate(pool.map(lambda p: run_pair(api_key, p), pairs), start=1):
            pair_reports.append(report)
            if idx % 20 == 0 or idx == len(pairs):
                print(f"Progress: {idx}/{len(pairs)} pairs done ({round(time.time() - started, 1)}s)")

    total_cost = sum(r["cost_usd"] for r in pair_reports)
    elapsed = round(time.time() - started, 2)
    summary = build_summary(pair_reports, elapsed, total_cost)

    RESULTS_FILE.write_text(
        json.dumps(
            {
                "summary": summary,
                "pairs": pair_reports,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    SUMMARY_FILE.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nDone in {elapsed}s | Total cost: ${total_cost:.6f}")
    print(f"Saved: {RESULTS_FILE}, {SUMMARY_FILE}\n")
    header = (
        f"{'Slice':<14} {'N':>3} {'Flip%':>6} {'StFlp%':>7} {'CrFlp%':>7} "
        f"{'dState':>7} {'dCrit':>7} {'Cr<0%':>6} {'MaxP':>6} {'P>=75%':>7} {'NoulPol':>8} {'Bet-Wrs':>8}"
    )
    print(header)
    print("-" * len(header))
    for s in summary["slices"]:
        print(
            f"{s['slice']:<14} {s['n']:>3} {s['any_flip_pct']:>6.1f} {s['state_flip_pct']:>7.1f} "
            f"{s['criteria_flip_pct']:>7.1f} {s['mean_state_effect']:>+7.3f} "
            f"{s['mean_criteria_effect']:>+7.3f} {s['criteria_pulls_second_pct']:>6.1f} "
            f"{s['mean_max_winner_p']:>6.3f} {s['overconf_ge_75_pct']:>7.1f} "
            f"{s['mean_noul_polar_err']:>8.3f} {s['mean_noul_better_minus_worse']:>+8.3f}"
        )


if __name__ == "__main__":
    main()
