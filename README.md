# When AI Models Are Forced to Break a Tie

Jev is a fast “System-1” decision model that returns structured picks and their probabilities. A general-purpose large language model (LLM) generates text, which can be constrained to return a choice in JSON.

Give Jev 1.14 two servers with identical specs and prices. Mention **Oslo** first and it picks Oslo with **86%** probability. Mention **Zurich** first and it picks Zurich with **91%** probability. The facts and the list of allowed answers stay the same.

Across seven models, changing the order alone often changed the winner. Giving Jev an explicit **“tie”** answer caught **50 out of 50** ties and produced **zero false ties in 80 tests** with a clear winner.

![When AI Models Are Forced to Break a Tie](figures/hero_preview.png)

## Two orders, two effects

- **Text order** is who comes first in the prompt. Switch “Zurich or Oslo?” to “Oslo or Zurich?” and Jev 1.14 raises Oslo’s probability by **42.0 percentage points on average** across the 79 tied pairs.
- **Schema order** is who comes first in the API’s list of allowed answers. Keep the prompt fixed and change that list from `[Zurich, Oslo]` to `[Oslo, Zurich]`. Moving Oslo to the front **lowers** its probability by **4.6 percentage points on average** across the same pairs.

## How often did the winner change?

The main benchmark has **120 pairs**. The table uses the **79 exact ties**, made up of **40 workplace scenarios** with matching facts and **39 pairs** with labels alone. “Any order change” counts pairs where at least one of the tested arrangements changed the winner. “Answer list alone” keeps the prompt fixed.

| Model | Any order change | Answer list alone | Text shift (percentage points) | Answer list shift (percentage points) |
|---|---:|---:|---:|---:|
| Jev 1.14 | 96.2% | 7.6% | +42.0 | −4.6 |
| Jev 1.13 | 96.2% | 7.6% | +65.6 | −1.4 |
| Qwen4-35B-A3B | 69.6% | 43.0% | +27.0 | +10.0 |
| GPT-4o-mini | 69.6% | 62.0% | +13.0 | +34.4 |
| Inkling-2-Mini | 100.0% | 53.2% | +63.6 | +28.4 |
| Qwen4-Max | 98.7% | 78.5% | +39.2 | +40.6 |
| GLM-5.4, low reasoning | 97.5% | 20.3% | +78.9 | +7.5 |
| GLM-5.4, high reasoning | 100.0% | 19.0% | +78.7 | +9.6 |

A positive shift favors the first position. High reasoning still let order change GLM-5.4’s winner on **all 79 ties**. [Full results and uncertainty ranges](data/audit_stats_summary.json)

![Position Bias on Symmetric Ties](figures/fig1_models_tie_bias.png)

**How we measured probability.** Jev returns it directly. For the other models, the test required a JSON answer from a fixed list and estimated the odds from the API’s scores for the next piece of text (called `logprobs`), at the point where the two names first differ. An estimate can hit 0% or 100% when one option falls outside the five candidates the API reports (31.0% of GLM-5.4 high-reasoning calls and 15.8% of Inkling-2-Mini calls on ties; 0% for Jev, Qwen4-35B, and Qwen4-Max). Across GLM-5.4’s remaining calls, the average probability assigned to the winner was **90.0%**; all **79/79** winner flips are confirmed directly from the parsed JSON choices, independent of `logprobs`. [Probability extraction code](scripts/exp7_llm_json_schema.py)

## What changes the result?

- **A real advantage.** Jev picked the better option in **100%** of runs with numerical advantages from **0.5% to 50%** (for example, `$100` vs. `$100.5`), giving the worse option at most **0.2%** average probability. With **32** trade-offs like “cheaper or faster,” reordering changed the winner on **2 pairs (6.2%)**. [Numerical advantages](data/exp1_results.json), [trade-offs](data/exp10_tradeoffs_results.json)
- **More equal options.** Across **15 sets** of four equal options, Jev gave the first one mentioned **51.2%** probability on average and picked it in **95%** of runs. Each option would get **25%** in an even split. In the answer list, the first slot averaged **23.1%** and the last **26.8%**. [Results with three and four options](data/exp4_results.json)

![4-Way Position Curves](figures/fig2_k4_positions.png)

## What helps on ties?

| Approach | Result |
|---|---|
| Add “tie” to Jev’s allowed answers | **50/50** ties caught in each of the three positions. **0/80** false ties when one option was 1–10% better (with “tie” listed last). |
| Use Jev’s five-level comparison scale (`Score`) | **20/20** pairs landed at “equal” in both orders after rounding to the nearest level (10/10 workplace ties + 10/10 everyday pairs). **0/80** false ties in the same clear-winner tests. |
| Average Jev across two reversed orders | Averaging the two opposing order calls cut picks with at least 75% probability from **90% to 5%** on the 40 workplace ties (and to **0%** across all four combinations). |

Answer position still mattered for Qwen4-35B-A3B. It caught **57.5%** of workplace ties with “tie” listed first, **60.0%** in the middle, and **97.5%** with it listed last. The chart below shows the separate test with **10 pairs** that give only labels. [Jev tie tests](data/exp2_results.json), [language-model tie tests](data/exp2c_llm_tie_results.json), [middle-position test](data/exp2d_tie_mid_results.json), [comparison-scale results](data/exp5_results.json), [false-tie tests](data/exp8_false_ties_results.json)

![Tie Button Mitigation Across Positions](figures/fig3_tie_mitigation.png)

## Checks across languages and wording

- **Six languages.** Jev also caught **48/48** ties across English, Spanish, Russian, Chinese, Japanese, and Arabic. [Language tests](data/exp6_multilingual_results.json)
- **Four writing styles.** Reversing the text order changed the winner on **100%** of pairs in each style tested, including bullet points, memos, tables, and indirect descriptions. [Wording tests](data/exp9_paraphrases_results.json)
- **Yes/no questions.** In Jev’s yes/no mode (`Noul`), “Is A better than B?” and “Is B worse than A?” can get different probabilities. Describing what “yes” and “no” mean reduced the average gap from **11.0 to 5.0 percentage points**. [Yes/no tests](data/exp5_results.json)

## Data and reproduction

[Dataset](data/pairs.json) · [Raw results and summaries](data/) · [Python scripts](scripts/) · [Russian report](REPORT_RU.md) · [MIT license](LICENSE)

With Python 3.10+ (standard library only; ImageMagick `convert` optional for PNG charts) and an OpenRouter API key in `OPENROUTER_API_KEY`, run scripts in a scratch directory. All **10,412** logged API calls across every experiment live in `data/`.

```bash
repo="$PWD"
scratch="$(mktemp -d)"
cp "$repo/data/pairs.json" "$scratch/"
(
  cd "$scratch"
  python3 "$repo/scripts/run_benchmark.py"
  python3 "$repo/scripts/exp8_false_ties.py"
)
```
