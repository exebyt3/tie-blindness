import json
from pathlib import Path


# 8-color indigo/zinc palette (sharp edges, zero blur).
C_BRAND = "#3730A3"
C_HOVER = "#312E81"
C_ACCENT = "#6366F1"
C_TINT = "#EEF2FF"
C_BG = "#FFFFFF"
C_INK = "#18181B"
C_MUTED = "#71717A"
C_LINE = "#E4E4E7"

FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
OUT_DIR = Path("tie-blindness/figures")


def svg_wrap(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" shape-rendering="crispEdges">\n'
        f'  <rect width="{width}" height="{height}" fill="{C_BG}"/>\n'
        f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" fill="none" stroke="{C_LINE}" stroke-width="1"/>\n'
        f'{body}\n'
        f'</svg>\n'
    )


def build_fig1_models(audit: dict) -> str:
    w, h = 880, 440
    tb = {r["label"]: r for r in audit["tie_and_blank"]}
    order = [
        ("typesafe/jev-1.14", "Jev 1.14 (System-1)"),
        ("typesafe/jev-1.13", "Jev 1.13 (System-1)"),
        ("qwen/qwen4-35b-a3b (JSON)", "Qwen4-35B-A3B (JSON)"),
        ("openai/gpt-4o-mini (JSON)", "GPT-4o-mini (JSON)"),
        ("qwen/qwen4-max (JSON)", "Qwen4-Max (Frontier)"),
        ("z-ai/glm-5.4 (JSON+reason:high)", "GLM-5.4 (Reason: High)"),
    ]

    x_zero = 260
    x_max = 750
    scale = (x_max - x_zero) / 90.0  # -10%..+90% -> pixels
    lines = []

    # Header
    lines.append(f'  <text x="28" y="38" font-family="{FONT}" font-size="18" font-weight="700" fill="{C_INK}">Position Bias on Symmetric Ties (work_tie + blank, n = 79)</text>')
    lines.append(f'  <text x="28" y="60" font-family="{FONT}" font-size="12" fill="{C_MUTED}">Signed probability shift (%) toward 1st position: Text order (state) vs. Schema order (criteria / JSON enum)</text>')

    # Legend
    lines.append(f'  <rect x="28" y="78" width="12" height="12" fill="{C_BRAND}"/>')
    lines.append(f'  <text x="46" y="88" font-family="{FONT}" font-size="12" fill="{C_INK}">Text order shift (state)</text>')
    lines.append(f'  <rect x="210" y="78" width="12" height="12" fill="{C_ACCENT}"/>')
    lines.append(f'  <text x="228" y="88" font-family="{FONT}" font-size="12" fill="{C_INK}">Schema order shift (criteria / enum)</text>')
    lines.append(f'  <text x="772" y="88" font-family="{FONT}" font-size="11" font-weight="600" fill="{C_MUTED}">FLIP RATE</text>')

    # Grid lines
    for tick in (-10, 0, 20, 40, 60, 80):
        tx = x_zero + tick * scale
        stroke = C_INK if tick == 0 else C_LINE
        lines.append(f'  <line x1="{tx:.1f}" y1="104" x2="{tx:.1f}" y2="396" stroke="{stroke}" stroke-width="1"/>')
        lbl = f"+{tick}%" if tick > 0 else f"{tick}%"
        lines.append(f'  <text x="{tx:.1f}" y="416" text-anchor="middle" font-family="{FONT}" font-size="11" fill="{C_MUTED}">{lbl}</text>')

    # Rows
    y_start = 122
    row_h = 46
    for i, (key, display) in enumerate(order):
        r = tb[key]
        ds = r["d_state_pct_ci"][0]
        dc = r["d_crit_pct_ci"][0]
        fl = r["flip_pct_ci"][0]
        y = y_start + i * row_h

        if i % 2 == 1:
            lines.append(f'  <rect x="20" y="{y - 10}" width="{w - 40}" height="{row_h - 4}" fill="{C_TINT}" opacity="0.45"/>')

        lines.append(f'  <text x="28" y="{y + 15}" font-family="{FONT}" font-size="13" font-weight="600" fill="{C_INK}">{display}</text>')

        # State bar
        sw = abs(ds) * scale
        sx = x_zero if ds >= 0 else x_zero - sw
        lines.append(f'  <rect x="{sx:.1f}" y="{y - 2}" width="{sw:.1f}" height="12" fill="{C_BRAND}"/>')
        st_lbl_x = (sx + sw + 6) if ds >= 0 else (sx - 6)
        st_anc = "start" if ds >= 0 else "end"
        lines.append(f'  <text x="{st_lbl_x:.1f}" y="{y + 8}" text-anchor="{st_anc}" font-family="{FONT}" font-size="11" font-weight="600" fill="{C_BRAND}">{ds:+.1f}%</text>')

        # Criteria bar
        cw = abs(dc) * scale
        cx = x_zero if dc >= 0 else x_zero - cw
        lines.append(f'  <rect x="{cx:.1f}" y="{y + 14}" width="{cw:.1f}" height="12" fill="{C_ACCENT}"/>')
        cr_lbl_x = (cx + cw + 6) if dc >= 0 else (cx - 6)
        cr_anc = "start" if dc >= 0 else "end"
        lines.append(f'  <text x="{cr_lbl_x:.1f}" y="{y + 24}" text-anchor="{cr_anc}" font-family="{FONT}" font-size="11" fill="{C_HOVER}">{dc:+.1f}%</text>')

        # Flip badge
        lines.append(f'  <rect x="770" y="{y}" width="76" height="24" fill="{C_TINT}" stroke="{C_LINE}"/>')
        lines.append(f'  <text x="808" y="{y + 16}" text-anchor="middle" font-family="{FONT}" font-size="12" font-weight="700" fill="{C_BRAND}">{fl:.1f}%</text>')

    return svg_wrap(w, h, "\n".join(lines))


def build_fig2_k4(exp4: dict) -> str:
    w, h = 760, 380
    k4 = exp4["k4"]
    st = [x * 100.0 for x in k4["state_pos_mean_prob"]]
    cr = [x * 100.0 for x in k4["crit_pos_mean_prob"]]

    y_base = 310
    y_top = 110
    max_y = 60.0
    scale_y = (y_base - y_top) / max_y

    lines = []
    lines.append(f'  <text x="28" y="38" font-family="{FONT}" font-size="18" font-weight="700" fill="{C_INK}">4-Way Symmetric Choice (K = 4): Opposite Position Curves</text>')
    lines.append(f'  <text x="28" y="60" font-family="{FONT}" font-size="12" fill="{C_MUTED}">Jev 1.14 mean probability by slot across 15 identical 4-option tuples (uniform baseline = 25.0%)</text>')

    lines.append(f'  <rect x="28" y="78" width="12" height="12" fill="{C_BRAND}"/>')
    lines.append(f'  <text x="46" y="88" font-family="{FONT}" font-size="12" fill="{C_INK}">Text order (state): strong primacy</text>')
    lines.append(f'  <rect x="280" y="78" width="12" height="12" fill="{C_ACCENT}"/>')
    lines.append(f'  <text x="298" y="88" font-family="{FONT}" font-size="12" fill="{C_INK}">Schema order (criteria): 1st-key penalty</text>')

    # Horizontal grid + 25% uniform line
    for tick in (0, 15, 25, 40, 55):
        ty = y_base - tick * scale_y
        if tick == 25:
            lines.append(f'  <line x1="68" y1="{ty:.1f}" x2="720" y2="{ty:.1f}" stroke="{C_HOVER}" stroke-width="1" stroke-dasharray="5,4"/>')
            lines.append(f'  <text x="720" y="{ty - 5:.1f}" text-anchor="end" font-family="{FONT}" font-size="11" font-weight="600" fill="{C_HOVER}">Uniform 25%</text>')
        else:
            lines.append(f'  <line x1="68" y1="{ty:.1f}" x2="720" y2="{ty:.1f}" stroke="{C_LINE}" stroke-width="1"/>')
        lines.append(f'  <text x="58" y="{ty + 4:.1f}" text-anchor="end" font-family="{FONT}" font-size="11" fill="{C_MUTED}">{tick}%</text>')

    lines.append(f'  <line x1="68" y1="{y_base}" x2="720" y2="{y_base}" stroke="{C_INK}" stroke-width="1"/>')

    # Grouped bars
    centers = [155, 315, 475, 635]
    bar_w = 46
    for idx, cx in enumerate(centers):
        sv, cv = st[idx], cr[idx]
        sh, ch = sv * scale_y, cv * scale_y

        lines.append(f'  <rect x="{cx - bar_w - 4}" y="{y_base - sh:.1f}" width="{bar_w}" height="{sh:.1f}" fill="{C_BRAND}"/>')
        lines.append(f'  <text x="{cx - bar_w / 2 - 4:.1f}" y="{y_base - sh - 6:.1f}" text-anchor="middle" font-family="{FONT}" font-size="12" font-weight="700" fill="{C_BRAND}">{sv:.1f}%</text>')

        lines.append(f'  <rect x="{cx + 4}" y="{y_base - ch:.1f}" width="{bar_w}" height="{ch:.1f}" fill="{C_ACCENT}"/>')
        lines.append(f'  <text x="{cx + bar_w / 2 + 4:.1f}" y="{y_base - ch - 6:.1f}" text-anchor="middle" font-family="{FONT}" font-size="12" font-weight="600" fill="{C_HOVER}">{cv:.1f}%</text>')

        lines.append(f'  <text x="{cx}" y="{y_base + 22}" text-anchor="middle" font-family="{FONT}" font-size="12" font-weight="600" fill="{C_INK}">Position {idx + 1}</text>')

    return svg_wrap(w, h, "\n".join(lines))


def build_fig3_tie(exp2: dict, exp2c: dict, exp2d: list) -> str:
    w, h = 820, 390
    j_bl = exp2["tie_button_summary"][2]
    fl = lambda m, g: [x for x in exp2c["summary"] if x["model"] == m and x["group"] == g][0]
    fm = lambda m, g: [x for x in exp2d if x["model"] == m and x["group"] == g][0]

    models = [
        ("Jev 1.14", j_bl["tie_first_AB"]["picked_tie_pct"], fm("typesafe/jev-1.14", "blank")["tie_mid_pct"], j_bl["tie_last_AB"]["picked_tie_pct"]),
        ("Inkling-2-Mini", fl("thinkingmachines/inkling-2-mini", "blank")["tie_first_pct"], fm("thinkingmachines/inkling-2-mini", "blank")["tie_mid_pct"], fl("thinkingmachines/inkling-2-mini", "blank")["tie_last_pct"]),
        ("GPT-4o-mini", fl("openai/gpt-4o-mini", "blank")["tie_first_pct"], fm("openai/gpt-4o-mini", "blank")["tie_mid_pct"], fl("openai/gpt-4o-mini", "blank")["tie_last_pct"]),
        ("Qwen4-35B-A3B", fl("qwen/qwen4-35b-a3b", "blank")["tie_first_pct"], fm("qwen/qwen4-35b-a3b", "blank")["tie_mid_pct"], fl("qwen/qwen4-35b-a3b", "blank")["tie_last_pct"]),
    ]

    y_base = 315
    y_top = 120
    scale_y = (y_base - y_top) / 100.0
    lines = []

    lines.append(f'  <text x="28" y="38" font-family="{FONT}" font-size="18" font-weight="700" fill="{C_INK}">Adding a "Tie / Escalate" Option on Blank Pairs (by Button Position)</text>')
    lines.append(f'  <text x="28" y="60" font-family="{FONT}" font-size="12" fill="{C_MUTED}">Only Jev 1.14 achieves 100% tie detection across all 3 positions — with 0.0% false ties on real winners (δ ≥ 1%)</text>')

    # Legend
    for lx, col, txt in ((28, C_BRAND, "Tie 1st"), (130, C_ACCENT, "Tie 2nd (middle)"), (275, C_MUTED, "Tie 3rd (last)")):
        lines.append(f'  <rect x="{lx}" y="78" width="12" height="12" fill="{col}"/>')
        lines.append(f'  <text x="{lx + 18}" y="88" font-family="{FONT}" font-size="12" fill="{C_INK}">{txt}</text>')

    for tick in (0, 25, 50, 75, 100):
        ty = y_base - tick * scale_y
        lines.append(f'  <line x1="68" y1="{ty:.1f}" x2="780" y2="{ty:.1f}" stroke="{C_LINE}" stroke-width="1"/>')
        lines.append(f'  <text x="58" y="{ty + 4:.1f}" text-anchor="end" font-family="{FONT}" font-size="11" fill="{C_MUTED}">{tick}%</text>')
    lines.append(f'  <line x1="68" y1="{y_base}" x2="780" y2="{y_base}" stroke="{C_INK}" stroke-width="1"/>')

    centers = [165, 345, 525, 705]
    bw = 34
    for idx, (name, v1, v2, v3) in enumerate(models):
        cx = centers[idx]
        for offset, val, col in ((-bw - 4, v1, C_BRAND), (0, v2, C_ACCENT), (bw + 4, v3, C_MUTED)):
            bh = val * scale_y
            bx = cx + offset - bw / 2
            lines.append(f'  <rect x="{bx:.1f}" y="{y_base - bh:.1f}" width="{bw}" height="{bh:.1f}" fill="{col}"/>')
            lines.append(f'  <text x="{bx + bw / 2:.1f}" y="{y_base - bh - 5:.1f}" text-anchor="middle" font-family="{FONT}" font-size="10" font-weight="600" fill="{col}">{val:.0f}%</text>')
        lines.append(f'  <text x="{cx}" y="{y_base + 24}" text-anchor="middle" font-family="{FONT}" font-size="12" font-weight="600" fill="{C_INK}">{name}</text>')

    return svg_wrap(w, h, "\n".join(lines))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    audit = json.loads(Path("audit_stats_summary.json").read_text(encoding="utf-8"))
    exp4 = json.loads(Path("exp4_results.json").read_text(encoding="utf-8"))
    exp2 = json.loads(Path("exp2_results.json").read_text(encoding="utf-8"))
    exp2c = json.loads(Path("exp2c_llm_tie_results.json").read_text(encoding="utf-8"))
    exp2d = json.loads(Path("exp2d_tie_mid_summary.json").read_text(encoding="utf-8"))

    (OUT_DIR / "fig1_models_tie_bias.svg").write_text(build_fig1_models(audit), encoding="utf-8")
    (OUT_DIR / "fig2_k4_positions.svg").write_text(build_fig2_k4(exp4), encoding="utf-8")
    (OUT_DIR / "fig3_tie_mitigation.svg").write_text(build_fig3_tie(exp2, exp2c, exp2d), encoding="utf-8")
    print("Generated 3 SVG figures in", OUT_DIR)


if __name__ == "__main__":
    main()
