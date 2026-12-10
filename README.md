# Language and Decision Models Are Tie-Blind

**Position Bias, Overconfidence, and Order Conflicts on Symmetric Choices — Jev vs. Frontier LLMs**

An empirical investigation (~7,500 API calls across 7 models and 6 languages) into what happens when a typed decision model (`typesafe/jev-1.14`, `jev-1.13`) or a language model (`qwen/qwen4-max`, `z-ai/glm-5.4` with `reasoning: low/high`, `qwen/qwen4-35b-a3b`, `thinkingmachines/inkling-2-mini`, `openai/gpt-4o-mini`) is forced to choose between two **genuinely symmetric or equal options**.

---

## Key Findings

1. **Both System-1 decision models and frontier LLMs collapse on exact ties.** On 79 non-subjective tie pairs (`work_tie + blank`), swapping option order flips the winner **96.2%** of the time in `jev-1.14`, **98.7%** in `qwen/qwen4-max`, and **100.0%** in `z-ai/glm-5.4 (reasoning: high)` — with **71–99.8%** confidence.
2. **System-2 reasoning makes tie blindness worse, not better.** Turning `z-ai/glm-5.4` from `reasoning: low` to `reasoning: high` leaves text-order bias at **+78.7%** (nearly double `jev-1.14`'s **+42.0%**) and pushes winner flips to **79/79 (100.0%)** with **99.8%** average max probability.
3. **The bug is localized strictly to exact ties.** As soon as one option has even a **0.1%** numeric advantage (`$100.10` vs `$100.00`), `jev-1.14` picks the true winner **40/40 times** (`mean P(worse) = 0.002`). On 32 realistic multi-attribute trade-offs ("cheaper vs. faster"), flip rate drops to **6.2%**.
4. **Opposite position mechanics in `Jev` vs. JSON-schema LLMs.**
   - In `Jev`, **text order (`state`)** dominates **100% of pairs** (+42.0% on ties, >50% probability for slot 1 even at `K=4`), while **schema key order (`Choice.criteria`)** pulls *weakly in the opposite direction* (1st-key penalty of −3% to −6%, flipping winners on only **6.7%** of pairs).
   - In JSON-schema LLMs (`enum: [A, B]`), **enum order** flips winners on **38–66%** of pairs (up to **78.5%** on ties in `qwen4-max`), and probabilities are far more overconfident (**94–100%** pairs ≥75% vs. **59.2%** in `jev-1.14`).
5. **A single `"tie / escalate"` option fixes `Jev` completely at zero accuracy cost.** Adding an explicit tie option yields **100.0% tie detection (50/50)** across all 3 button positions (1st, 2nd, 3rd) and all 6 languages (`en`, `es`, `ru`, `zh`, `ja`, `ar`), with **0.0% false ties** on real winners (`δ = 1%..10%`). On LLMs, the same button is brittle to position (`qwen4-35b-a3b` drops from 97.5% to 57.5% when `tie` moves to 1st; `gpt-4o-mini` drops from 100% to 30% on blank pairs when `tie` is in the middle).

![Position Bias on Symmetric Ties](figures/fig1_models_tie_bias.svg)

---

## Main Results: Ties (`work_tie + blank`, n = 79)

All LLMs evaluated via `response_format: json_schema` (`enum: [A, B]`, no `1)/2)` digits) with `logprobs` extracted at the first diverging token of the JSON value. 95% confidence intervals computed via 5,000-resample bootstrap.

| Model | Interface | Flip % [95% CI] | Schema Flip % | Text Shift (`state`) [95% CI] | Schema Shift (`criteria`/`enum`) | Top-5 Sat. (0/1) | Mean P (non-sat.) |
|---|---|---:|---:|---:|---:|---:|---:|
| `typesafe/jev-1.14` | `Choice` | 96.2% [91.1, 100.0] | **6.3%** | +42.0% [+37.8, +46.2] | −4.7% | 0.0% | **71.5%** |
| `typesafe/jev-1.13` | `Choice` | 96.2% [91.1, 100.0] | 7.6% | +65.6% [+62.2, +68.9] | −1.4% | 0.0% | 83.7% |
| `qwen/qwen4-35b-a3b` | JSON `enum` | **69.6%** [59.5, 79.7] | 43.0% | +27.0% [+20.6, +33.2] | +9.5% | 0.0% | 76.9% |
| `openai/gpt-4o-mini` | JSON `enum` | **69.6%** [59.5, 79.7] | 58.2% | +13.0% [+8.0, +18.3] | +30.4% | 0.6% | 82.3% |
| `qwen/qwen4-max` *(frontier)* | JSON `enum` | 98.7% [96.2, 100.0] | 78.5% | +39.2% [+36.1, +42.3] | +40.6% | 0.0% | 78.7% |
| `thinkingmachines/inkling-2-mini` | JSON `enum` | 100.0% [100.0, 100.0] | 48.1% | +63.6% [+59.5, +67.6] | +26.4% | 15.8% | 86.0% |
| `z-ai/glm-5.4` *(`reason:low`)* | JSON `enum` | 97.5% [93.7, 100.0] | 20.3% | +78.9% [+73.8, +83.5] | +7.5% | 38.6% | 88.5% |
| `z-ai/glm-5.4` *(`reason:high`)* | JSON `enum` | 100.0% [100.0, 100.0] | 19.0% | +78.7% [+74.4, +82.9] | +9.6% | 31.0% | 90.0% |

---

## Multi-Option Position Curves (`K = 3` and `K = 4`)

Testing 15 identical 3-option tuples and 15 identical 4-option tuples via cyclic rotations isolates pure slot weights:
- **`state` (text order)** shows extreme primacy: slot 1 captures **57.9%** at `K=3` (100% wins) and **51.2%** at `K=4` (95% wins).
- **`Choice.criteria` (JSON key order)** shows a consistent **1st-key penalty** (`23.1%` vs. `25.0%` uniform) and a mild recency boost on the last key (`26.8%`).

![4-Way Position Curves](figures/fig2_k4_positions.svg)

---

## Mitigations & False-Tie Control

| Mitigation | True Ties Caught | False Ties on Real Winners (`δ = 1%..10%`) | Accuracy on Real Winners | Extra Latency |
|---|---:|---:|---:|---:|
| `jev-1.14` + 3rd `tie` button (any slot) | **100.0%** (50/50) | **0.0%** (0/80) | **100.0%** | 1× (none) |
| `jev-1.14` `Score` (5-point scale, middle = equal) | **100.0%** (20/20) | **0.0%** (0/80) | **100.0%** | 1× (none) |
| `jev-1.14` 2-call swap-averaging | Cuts `P ≥ 75%` from 90% → **5%** | — | Preserved | 2× |
| `qwen4-35b-a3b` (JSON + `tie` 3rd / 1st) | 97.5% / 57.5% (`work_tie`) | 8.8% (20% at `δ = 1%`) | 91.2% | 1× |

![Tie Button Mitigation Across Positions](figures/fig3_tie_mitigation.svg)

---

## Additional Controls

- **Paraphrase invariance (`exp9`, 4 styles without *"Both are identical"*):** bullet specs, narrative memos, inline tables, and indirect parity descriptions all produce **100% flip rate** and **+62.7% to +79.0%** text-order shifts on `jev-1.14`.
- **Cross-lingual consistency (`exp6`, 24 parallel pairs × 6 languages: `en`, `es`, `ru`, `zh`, `ja`, `ar` RTL):** `jev-1.14` exhibits the same primacy (+43%..+55%) and criteria 1st-key penalty (−3%..−5%) across all 6 scripts — including right-to-left Arabic (+43.9%) — confirming token-sequence order rather than visual left-to-right bias. The 3rd `tie` button achieves **100% (48/48)** across all 6 languages.
- **`Noul` polarity asymmetry (`exp5`):** On binary questions, `jev-1.14` answers "yes" more often to *"Is A better than B?"* than *"Is B worse than A?"* (11.0% gap). Adding explicit `true`/`false` `criteria` cuts this polarity gap by more than half (to **5.0%**).

---

## Repository Layout

```text
├── README.md                  # English research report (this file)
├── REPORT_RU.md               # Russian summary report
├── figures/                   # Publication SVG charts
├── data/                      # 120-pair dataset (pairs.json) + all raw/summary JSONs
└── scripts/                   # Reproducible Python 3.11+ stdlib runners (zero external deps)
```

### Reproducing

```bash
export OPENROUTER_API_KEY="sk-or-..."
python3 scripts/run_benchmark.py      # 120 pairs on jev-1.14 (960 calls, ~$0.013)
python3 scripts/exp8_false_ties.py    # False-tie control (~$0.005)
python3 scripts/audit_stats.py        # 95% bootstrap CIs + top-5 logprobs audit (offline)
```

License: [MIT](LICENSE).
