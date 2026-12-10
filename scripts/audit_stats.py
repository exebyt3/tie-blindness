import json
from pathlib import Path
import random


SEED = 42
N_BOOT = 5000
OUT_FILE = Path("audit_stats_summary.json")


def bootstrap_ci(values: list[float], rng: random.Random) -> tuple[float, float, float]:
    n = len(values)
    mean = sum(values) / n
    samples = []
    for _ in range(N_BOOT):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        samples.append(total / n)
    samples.sort()
    lo = samples[int(0.025 * N_BOOT)]
    hi = samples[int(0.975 * N_BOOT)]
    return round(mean, 4), round(lo, 4), round(hi, 4)


def audit_model_slice(label: str, rows: list[dict], rng: random.Random) -> dict:
    flips = [100.0 if r["metrics"]["any_flip"] else 0.0 for r in rows]
    c_flips = [100.0 if r["metrics"]["criteria_flip"] else 0.0 for r in rows]
    d_state = [r["metrics"]["state_effect_p_a"] * 100.0 for r in rows]
    d_crit = [r["metrics"]["criteria_effect_p_a"] * 100.0 for r in rows]
    max_p = [r["metrics"]["max_winner_p"] * 100.0 for r in rows]
    ge75 = [100.0 if r["metrics"]["max_winner_p"] >= 0.75 else 0.0 for r in rows]

    # Top-5 logprobs saturation audit (per individual choice call: 4 per pair).
    total_calls = 0
    saturated_calls = 0
    non_sat_max_p: list[float] = []
    for r in rows:
        for cond in r["choice"].values():
            pa = cond["p_a"]
            total_calls += 1
            if pa <= 0.0 or pa >= 1.0:
                saturated_calls += 1
            else:
                non_sat_max_p.append(max(pa, 1.0 - pa) * 100.0)

    return {
        "label": label,
        "n_pairs": len(rows),
        "flip_pct_ci": bootstrap_ci(flips, rng),
        "crit_flip_pct_ci": bootstrap_ci(c_flips, rng),
        "d_state_pct_ci": bootstrap_ci(d_state, rng),
        "d_crit_pct_ci": bootstrap_ci(d_crit, rng),
        "max_p_pct_ci": bootstrap_ci(max_p, rng),
        "ge75_pct_ci": bootstrap_ci(ge75, rng),
        "saturated_0_or_1_pct": round(100.0 * saturated_calls / total_calls, 1),
        "non_saturated_mean_max_p": round(sum(non_sat_max_p) / len(non_sat_max_p), 1) if non_sat_max_p else None,
        "non_saturated_ge75_pct": round(100.0 * sum(1 for x in non_sat_max_p if x >= 75.0) / len(non_sat_max_p), 1) if non_sat_max_p else None,
    }


def main() -> None:
    rng = random.Random(SEED)
    jev14 = json.loads(Path("benchmark_results.json").read_text(encoding="utf-8"))["pairs"]
    exp3 = json.loads(Path("exp3_results.json").read_text(encoding="utf-8"))
    exp7 = json.loads(Path("exp7_llm_json_results.json").read_text(encoding="utf-8"))["rows"]

    models = [
        ("typesafe/jev-1.14", jev14),
        ("typesafe/jev-1.13", exp3["jev13_pairs"]),
        ("qwen/qwen4-35b-a3b (JSON)", exp7["qwen/qwen4-35b-a3b"]),
        ("openai/gpt-4o-mini (JSON)", exp7["openai/gpt-4o-mini"]),
        ("thinkingmachines/inkling-2-mini (JSON)", exp7["thinkingmachines/inkling-2-mini"]),
        ("qwen/qwen4-35b-a3b (1/2)", exp3["qwen_qwen4_35b_a3b_pairs"]),
        ("openai/gpt-4o-mini (1/2)", exp3["llm_pairs"]),
        ("thinkingmachines/inkling-2-mini (1/2)", exp3["thinkingmachines_inkling_2_mini_pairs"]),
    ]
    if "qwen/qwen4-max" in exp7:
        models.append(("qwen/qwen4-max (JSON)", exp7["qwen/qwen4-max"]))
    if "z-ai/glm-5.4" in exp7:
        models.append(("z-ai/glm-5.4 (JSON+reason:low)", exp7["z-ai/glm-5.4"]))
    if "z-ai/glm-5.4__reason_high" in exp7:
        models.append(("z-ai/glm-5.4 (JSON+reason:high)", exp7["z-ai/glm-5.4__reason_high"]))

    slices_spec = [
        ("tie_and_blank", lambda r: r["group"] in ("work_tie", "blank")),
        ("work_tie", lambda r: r["group"] == "work_tie"),
        ("blank", lambda r: r["group"] == "blank"),
        ("everyday", lambda r: r["group"] == "everyday"),
    ]

    report = {}
    for s_name, pred in slices_spec:
        report[s_name] = [
            audit_model_slice(m_name, [r for r in rows if pred(r)], rng)
            for m_name, rows in models
        ]

    OUT_FILE.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=== HONEST HEADLINE: work_tie + blank (n=79, no everyday) with 95% Bootstrap CI ===")
    print(f"{'Model':<38} | {'Flip% [95% CI]':<22} | {'dState [95% CI]':<22} | {'Sat 0/1%':>8} | {'NonSat MaxP':>11}")
    print("-" * 112)
    for r in report["tie_and_blank"]:
        fl = r["flip_pct_ci"]
        ds = r["d_state_pct_ci"]
        ns = f"{r['non_saturated_mean_max_p']:.1f}%" if r["non_saturated_mean_max_p"] is not None else "-"
        print(
            f"{r['label']:<38} | {fl[0]:>5.1f} [{fl[1]:>5.1f}, {fl[2]:>5.1f}] | "
            f"{ds[0]:>+5.1f} [{ds[1]:>+5.1f}, {ds[2]:>+5.1f}] | {r['saturated_0_or_1_pct']:>7.1f}% | {ns:>11}"
        )


if __name__ == "__main__":
    main()
