# Language and Decision Models Are Tie-Blind

Give a model two **identical** servers:

> *"Choosing between **Server Oslo** and **Server Zurich**. Same CPU, RAM, latency, uptime, and price."*

- Write **Oslo first** → `Jev 1.14` picks **Server Oslo (86%)**.
- Swap two words and write **Zurich first** → `Jev 1.14` picks **Server Zurich (91%)**.
- Ask a frontier reasoning model (`GLM-5.4`, `reasoning: high`) to think carefully → it still flips on **100% of ties (79/79)** and reports **99.8% confidence**.

This repository tests **7 models** across **~7,500 API calls** and **6 languages** to find out when models break on symmetric choices, why it happens, and what actually fixes it.

---

## Five Takeaways

1. **Models cannot handle exact ties when forced to pick.** On 79 equal pairs (40 realistic work ties + 39 blank IDs), simply swapping option order flips the winner **96.2%** of the time in `Jev 1.14`, **98.7%** in `Qwen4-Max`, and **100%** in `GLM-5.4 (reasoning: high)`.
2. **More reasoning makes it worse.** Turning `GLM-5.4` from `reasoning: low` to `reasoning: high` does not reduce bias at all — the model rationalizes whichever option came first and outputs **99.8% confidence** (100% flip rate on ties).
3. **The bug disappears the moment there is a real difference.** Give one option even a **0.1%** numeric edge (`$100.00` vs. `$100.10`), and `Jev 1.14` picks the true winner **40 out of 40 times** (`P(worse) = 0.002`). On 32 realistic trade-offs ("cheaper vs. faster"), flips drop to **6.2%**.
4. **Text order and schema order pull differently.**
   - In `Jev`, **text order** dominates 100% of pairs (+42% toward the first option), while **JSON key order** (`criteria`) barely matters (6.3% flips) and slightly favors the *last* key (−4.7%).
   - In JSON-schema LLMs (`enum: [A, B]`), **enum order** flips winners on **43–79%** of ties, and probabilities are much more overconfident than in `Jev`.
5. **One `"tie"` option fixes `Jev` completely — with zero accuracy loss.** Adding a 3rd `"tie / escalate"` option makes `Jev 1.14` catch **100% of real ties (50/50)** regardless of button position (1st, 2nd, or 3rd) and across all 6 languages, with **0% false ties** when one option is genuinely better (even by 1%). On LLMs, the same button is fragile to position.

![Position Bias on Symmetric Ties](figures/fig1_models_tie_bias.png)

---

## Results on Exact Ties (79 Equal Pairs)

All LLMs were tested with `response_format: json_schema` (`enum: [A, B]`, no `1) / 2)` numbering) and probabilities read from `logprobs` at the first token where the two option names diverge. Ranges in brackets are 95% bootstrap confidence intervals.

| Model | Format | Winner Flips | Flips from Schema Alone | Text Order Shift | Schema Order Shift | Avg. Confidence* |
|---|---|---:|---:|---:|---:|---:|
| `typesafe/jev-1.14` | `Choice` | 96.2% [91.1, 100.0] | **6.3%** | +42.0% [+37.8, +46.2] | −4.7% | **71.5%** |
| `typesafe/jev-1.13` | `Choice` | 96.2% [91.1, 100.0] | 7.6% | +65.6% [+62.2, +68.9] | −1.4% | 83.7% |
| `qwen/qwen4-35b-a3b` | JSON `enum` | **69.6%** [59.5, 79.7] | 43.0% | +27.0% [+20.6, +33.2] | +9.5% | 76.9% |
| `openai/gpt-4o-mini` | JSON `enum` | **69.6%** [59.5, 79.7] | 58.2% | +13.0% [+8.0, +18.3] | +30.4% | 82.3% |
| `qwen/qwen4-max` *(frontier)* | JSON `enum` | 98.7% [96.2, 100.0] | 78.5% | +39.2% [+36.1, +42.3] | +40.6% | 78.7% |
| `thinkingmachines/inkling-2-mini` | JSON `enum` | 100.0% [100.0, 100.0] | 48.1% | +63.6% [+59.5, +67.6] | +26.4% | 86.0% |
| `z-ai/glm-5.4` *(`reason:low`)* | JSON `enum` | 97.5% [93.7, 100.0] | 20.3% | +78.9% [+73.8, +83.5] | +7.5% | 88.5% |
| `z-ai/glm-5.4` *(`reason:high`)* | JSON `enum` | 100.0% [100.0, 100.0] | 19.0% | +78.7% [+74.4, +82.9] | +9.6% | 90.0% |

*\*Average winner probability across calls where both options appeared in `top-5 logprobs` (0% saturation for `jev`, `qwen4-35b`, `qwen4-max`; 0.6% for `gpt-4o-mini`; 15.8% for `inkling-2-mini`; 31–39% for `glm-5.4`).*

---

## Four Identical Options: Text vs. Schema Pull in Opposite Directions

When `Jev 1.14` chooses among 4 identical options (15 tuples, cyclic rotations):
- **Text order** puts **51.2%** of all probability mass on the 1st option (wins **95%** of the time; uniform baseline is 25%).
- **Schema key order** penalizes the 1st key (**23.1%**) and slightly boosts the last key (**26.8%**).

![4-Way Position Curves](figures/fig2_k4_positions.png)

---

## What Fixes It (and Does It Hurt Accuracy?)

| Fix | Catches Real Ties | False Ties When One Option Is 1–10% Better | Accuracy on Real Winners | Extra Cost |
|---|---:|---:|---:|---:|
| `Jev 1.14` + `"tie"` option (any position) | **100%** (50/50) | **0%** (0/80) | **100%** | None (1 call) |
| `Jev 1.14` `Score` (5-point scale, middle = equal) | **100%** (20/20) | **0%** (0/80) | **100%** | None (1 call) |
| `Jev 1.14` 2-call swap & average | Drops ≥75% false confidence from 90% → **5%** | — | Preserved | 2× calls |
| `Qwen4-35B-A3B` + `"tie"` (3rd / 1st slot) | 97.5% / 57.5% | 8.8% (20% at 1% edge) | 91.2% | None (1 call) |

![Tie Button Mitigation Across Positions](figures/fig3_tie_mitigation.png)

---

## Sanity Checks

- **Different phrasings (no *"Both are identical"* cliché):** Bullet lists with numbers, short memos, markdown tables, and indirect parity descriptions all still trigger **100% flips** and **+63% to +79%** text-order shifts in `Jev 1.14`.
- **6 languages (`en`, `es`, `ru`, `zh`, `ja`, `ar` right-to-left):** `Jev 1.14` behaves identically across all 6 scripts — including Arabic (+43.9% toward the first token) — and the `"tie"` button catches **100% (48/48)** across every language.
- **Yes/No questions (`Noul`):** `Jev 1.14` says "yes" more often to *"Is A better than B?"* than to *"Is B worse than A?"* (11.0% gap). Adding explicit `true`/`false` descriptions cuts this gap in half (to **5.0%**).
- **Why JSON schema mattered for LLMs:** In an earlier `1) / 2)` prompt format, `gpt-4o-mini` and `qwen4-35b` flipped **91–93%** of the time. Switching to clean JSON `enum` (no digits) cut their flips to **61–62%** on all 120 pairs (69.6% on exact ties). Both datasets are included in `data/`.

---

## Files & Reproduction

```text
├── README.md        # This report
├── REPORT_RU.md     # Russian version
├── figures/         # Publication charts (PNG + SVG)
├── data/            # 120-pair dataset (pairs.json) + all raw and summary JSONs
└── scripts/         # Python 3.11+ scripts (standard library only, no pip installs)
```

```bash
export OPENROUTER_API_KEY="sk-or-..."
python3 scripts/run_benchmark.py      # 120 pairs on jev-1.14 (~$0.013)
python3 scripts/exp8_false_ties.py    # False-tie check (~$0.005)
python3 scripts/audit_stats.py        # 95% bootstrap CIs & logprobs check (offline)
```

License: [MIT](LICENSE).
