import json
from pathlib import Path
import subprocess


# Strict 8-color indigo/zinc palette (square surfaces, zero blur).
C_BRAND = "#3730A3"
C_HOVER = "#312E81"
C_ACCENT = "#6366F1"
C_TINT = "#EEF2FF"
C_BG = "#FFFFFF"
C_INK = "#18181B"
C_MUTED = "#71717A"
C_LINE = "#E4E4E7"

FONT_SERIF = "'EB Garamond', Garamond, Georgia, serif"
FONT_MONO = "'Roboto Mono', ui-monospace, 'Courier New', monospace"
OUT_DIR = Path("tie-blindness/figures")

X_HANDLE = "@exebyteness"
GH_HANDLE = "exebyt3"


def render_watermark(width: int, height: int) -> str:
    # Subtle bottom-right watermark with X + GitHub vector logos in muted palette color.
    y_text = height - 15
    y_icon = height - 24
    gh_x = width - 88
    x_x = width - 212
    x_path = "M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"
    gh_path = "M8 0 C3.58 0 0 3.58 0 8 C0 11.54 2.29 14.53 5.47 15.59 C5.87 15.66 6.02 15.42 6.02 15.21 C6.02 15.02 6.01 14.39 6.01 13.72 C4.00 14.09 3.48 13.23 3.32 12.78 C3.23 12.55 2.84 11.84 2.50 11.65 C2.22 11.50 1.82 11.13 2.49 11.12 C3.12 11.11 3.57 11.70 3.72 11.94 C4.44 13.15 5.59 12.81 6.05 12.60 C6.12 12.08 6.33 11.73 6.56 11.53 C4.78 11.33 2.92 10.64 2.92 7.58 C2.92 6.71 3.23 5.99 3.74 5.43 C3.66 5.23 3.38 4.41 3.82 3.31 C3.82 3.31 4.49 3.10 6.02 4.13 C6.66 3.95 7.34 3.86 8.02 3.86 C8.70 3.86 9.38 3.95 10.02 4.13 C11.55 3.09 12.22 3.31 12.22 3.31 C12.66 4.41 12.38 5.23 12.30 5.43 C12.81 5.99 13.12 6.70 13.12 7.58 C13.12 10.65 11.25 11.33 9.47 11.53 C9.76 11.78 10.01 12.26 10.01 13.01 C10.01 14.08 10.00 14.94 10.00 15.21 C10.00 15.42 10.15 15.67 10.55 15.59 C13.71 14.53 16 11.53 16 8 C16 3.58 12.42 0 8 0 Z"
    return (
        f'  <g opacity="0.78">\n'
        f'    <g transform="translate({x_x}, {y_icon}) scale(0.45)"><path d="{x_path}" fill="{C_MUTED}"/></g>\n'
        f'    <text x="{x_x + 15}" y="{y_text}" font-family="{FONT_MONO}" font-size="10" font-weight="500" fill="{C_MUTED}">{X_HANDLE}</text>\n'
        f'    <g transform="translate({gh_x}, {y_icon}) scale(0.69)"><path d="{gh_path}" fill="{C_MUTED}"/></g>\n'
        f'    <text x="{gh_x + 16}" y="{y_text}" font-family="{FONT_MONO}" font-size="10" font-weight="500" fill="{C_MUTED}">{GH_HANDLE}</text>\n'
        f'  </g>'
    )


def render_chrome(width: int, height: int, chapter: str, title: str, subtitle: str) -> str:
    # Editorial chrome: top hairline, corner pixel registration marks, corner chapter marker,
    # EB Garamond italic title, vertical accent rule beside Roboto Mono subtitle, and ledger divider.
    lines = [
        # Crisp 2px top brand edge accent (left segment) + subtle pixel registration marks
        f'  <rect x="0" y="0" width="{width}" height="3" fill="{C_TINT}"/>',
        f'  <rect x="0" y="0" width="96" height="3" fill="{C_BRAND}"/>',
        f'  <rect x="100" y="0" width="12" height="3" fill="{C_ACCENT}"/>',
        f'  <rect x="116" y="0" width="4" height="3" fill="{C_ACCENT}" opacity="0.5"/>',
        # Corner square registration marks (exact integer pixels)
        f'  <rect x="14" y="16" width="4" height="4" fill="{C_BRAND}"/>',
        f'  <rect x="14" y="{height - 20}" width="4" height="4" fill="{C_ACCENT}" opacity="0.65"/>',
        f'  <rect x="20" y="{height - 20}" width="4" height="4" fill="{C_ACCENT}" opacity="0.30"/>',
        # Single corner chapter marker (no frame, no eyebrow)
        f'  <text x="{width - 32}" y="38" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_BRAND}">{chapter}</text>',
        # Display title (EB Garamond italic)
        f'  <text x="32" y="46" font-family="{FONT_SERIF}" font-style="italic" font-size="26" font-weight="500" fill="{C_BRAND}">{title}</text>',
        # Vertical accent hairline beside subtitle
        f'  <rect x="32" y="56" width="2" height="14" fill="{C_ACCENT}"/>',
        f'  <text x="42" y="67" font-family="{FONT_MONO}" font-size="11" font-weight="400" fill="{C_MUTED}">{subtitle}</text>',
        # Editorial ledger divider rule
        f'  <line x1="32" y1="84" x2="{width - 32}" y2="84" stroke="{C_LINE}" stroke-width="1"/>',
    ]
    return "\n".join(lines)


def svg_wrap(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
        f'  <rect width="{width}" height="{height}" fill="{C_BG}"/>\n'
        f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" fill="none" stroke="{C_LINE}" stroke-width="1"/>\n'
        f'{body}\n'
        f'{render_watermark(width, height)}\n'
        f'</svg>\n'
    )


def build_fig1_models(audit: dict) -> str:
    w, h = 940, 496
    tb = {r["label"]: r for r in audit["tie_and_blank"]}
    order = [
        ("typesafe/jev-1.14", "Jev 1.14 (System-1)"),
        ("typesafe/jev-1.13", "Jev 1.13 (System-1)"),
        ("qwen/qwen4-35b-a3b (JSON)", "Qwen4-35B (JSON)"),
        ("openai/gpt-4o-mini (JSON)", "GPT-4o-mini (JSON)"),
        ("qwen/qwen4-max (JSON)", "Qwen4-Max (Frontier)"),
        ("z-ai/glm-5.4 (JSON+reason:high)", "GLM-5.4 (Reason:High)"),
    ]

    x_zero = 290
    x_max = 790
    scale = (x_max - x_zero) / 90.0
    lines = [
        render_chrome(
            w,
            h,
            "01 / Position bias",
            "Position Bias on Symmetric Ties (79 equal pairs)",
            "Signed shift (%) toward 1st position: text order (state) vs. schema order (criteria / enum)",
        )
    ]

    # Legend
    lines.append(f'  <rect x="32" y="100" width="10" height="10" fill="{C_BRAND}"/>')
    lines.append(f'  <text x="48" y="109" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_INK}">Text order (state)</text>')
    lines.append(f'  <rect x="215" y="100" width="10" height="10" fill="{C_ACCENT}"/>')
    lines.append(f'  <text x="231" y="109" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_INK}">Schema order (criteria / enum)</text>')
    lines.append(f'  <text x="868" y="109" text-anchor="middle" font-family="{FONT_MONO}" font-size="10" font-weight="700" fill="{C_MUTED}">FLIP RATE</text>')

    # Grid lines + crisp pixel anchor at top of 0% axis
    for tick in (-10, 0, 20, 40, 60, 80):
        tx = x_zero + tick * scale
        stroke = C_INK if tick == 0 else C_LINE
        lines.append(f'  <line x1="{tx:.1f}" y1="126" x2="{tx:.1f}" y2="426" stroke="{stroke}" stroke-width="1"/>')
        lbl = f"+{tick}%" if tick > 0 else f"{tick}%"
        lines.append(f'  <text x="{tx:.1f}" y="446" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.5" fill="{C_MUTED}">{lbl}</text>')
    lines.append(f'  <rect x="{x_zero - 2.5:.1f}" y="123" width="5" height="5" fill="{C_BRAND}"/>')

    # Rows
    y_start = 144
    row_h = 47
    for i, (key, display) in enumerate(order):
        r = tb[key]
        ds = r["d_state_pct_ci"][0]
        dc = r["d_crit_pct_ci"][0]
        fl = r["flip_pct_ci"][0]
        y = y_start + i * row_h

        if i % 2 == 1:
            lines.append(f'  <rect x="20" y="{y - 10}" width="{w - 40}" height="{row_h - 4}" fill="{C_TINT}" opacity="0.55"/>')

        lines.append(f'  <text x="32" y="{y + 15}" font-family="{FONT_MONO}" font-size="12" font-weight="500" fill="{C_INK}">{display}</text>')

        # State bar
        sw = abs(ds) * scale
        sx = x_zero if ds >= 0 else x_zero - sw
        lines.append(f'  <rect x="{sx:.1f}" y="{y - 2}" width="{sw:.1f}" height="12" fill="{C_BRAND}"/>')
        st_lbl_x = (sx + sw + 6) if ds >= 0 else (sx - 6)
        st_anc = "start" if ds >= 0 else "end"
        lines.append(f'  <text x="{st_lbl_x:.1f}" y="{y + 8}" text-anchor="{st_anc}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" fill="{C_BRAND}">{ds:+.1f}%</text>')

        # Criteria bar
        cw = abs(dc) * scale
        cx = x_zero if dc >= 0 else x_zero - cw
        lines.append(f'  <rect x="{cx:.1f}" y="{y + 14}" width="{cw:.1f}" height="12" fill="{C_ACCENT}"/>')
        cr_lbl_x = (cx + cw + 6) if dc >= 0 else (cx - 6)
        cr_anc = "start" if dc >= 0 else "end"
        lines.append(f'  <text x="{cr_lbl_x:.1f}" y="{y + 24}" text-anchor="{cr_anc}" font-family="{FONT_MONO}" font-size="10.5" font-weight="500" fill="{C_HOVER}">{dc:+.1f}%</text>')

        # Square ledger flip badge
        lines.append(f'  <rect x="828" y="{y}" width="80" height="24" fill="{C_TINT}" stroke="{C_LINE}"/>')
        lines.append(f'  <text x="868" y="{y + 16}" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" fill="{C_BRAND}">{fl:.1f}%</text>')

    return svg_wrap(w, h, "\n".join(lines))


def build_fig2_k4(exp4: dict) -> str:
    w, h = 800, 436
    k4 = exp4["k4"]
    st = [x * 100.0 for x in k4["state_pos_mean_prob"]]
    cr = [x * 100.0 for x in k4["crit_pos_mean_prob"]]

    y_base = 342
    y_top = 138
    max_y = 60.0
    scale_y = (y_base - y_top) / max_y

    lines = [
        render_chrome(
            w,
            h,
            "02 / Four options",
            "Choosing Among 4 Identical Options: Opposite Curves",
            "Jev 1.14 mean probability by slot across 15 identical 4-option sets (even split = 25.0%)",
        )
    ]

    lines.append(f'  <rect x="32" y="100" width="10" height="10" fill="{C_BRAND}"/>')
    lines.append(f'  <text x="48" y="109" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_INK}">Text order (state)</text>')
    lines.append(f'  <rect x="220" y="100" width="10" height="10" fill="{C_ACCENT}"/>')
    lines.append(f'  <text x="236" y="109" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_INK}">Schema order (criteria)</text>')
    lines.append(f'  <line x1="448" y1="105" x2="472" y2="105" stroke="{C_HOVER}" stroke-width="1.5" stroke-dasharray="5,3"/>')
    lines.append(f'  <text x="480" y="109" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_HOVER}">Even split 25%</text>')

    for tick in (0, 15, 25, 40, 55):
        ty = y_base - tick * scale_y
        if tick == 25:
            lines.append(f'  <line x1="74" y1="{ty:.1f}" x2="760" y2="{ty:.1f}" stroke="{C_HOVER}" stroke-width="1" stroke-dasharray="5,4"/>')
            # Crisp pixel endpoint on the 25% reference line
            lines.append(f'  <rect x="758" y="{ty - 2.5:.1f}" width="5" height="5" fill="{C_BRAND}"/>')
        else:
            lines.append(f'  <line x1="74" y1="{ty:.1f}" x2="760" y2="{ty:.1f}" stroke="{C_LINE}" stroke-width="1"/>')
        lines.append(f'  <text x="64" y="{ty + 4:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" fill="{C_MUTED}">{tick}%</text>')

    lines.append(f'  <line x1="74" y1="{y_base}" x2="760" y2="{y_base}" stroke="{C_INK}" stroke-width="1"/>')

    centers = [165, 335, 505, 675]
    bar_w = 48
    for idx, cx in enumerate(centers):
        sv, cv = st[idx], cr[idx]
        sh, ch = sv * scale_y, cv * scale_y

        lines.append(f'  <rect x="{cx - bar_w - 4}" y="{y_base - sh:.1f}" width="{bar_w}" height="{sh:.1f}" fill="{C_BRAND}"/>')
        lines.append(f'  <text x="{cx - bar_w / 2 - 4:.1f}" y="{y_base - sh - 7:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{C_BRAND}">{sv:.1f}%</text>')

        lines.append(f'  <rect x="{cx + 4}" y="{y_base - ch:.1f}" width="{bar_w}" height="{ch:.1f}" fill="{C_ACCENT}"/>')
        lines.append(f'  <text x="{cx + bar_w / 2 + 4:.1f}" y="{y_base - ch - 7:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_HOVER}">{cv:.1f}%</text>')

        lines.append(f'  <text x="{cx}" y="{y_base + 24}" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" font-weight="500" fill="{C_INK}">Position {idx + 1}</text>')

    return svg_wrap(w, h, "\n".join(lines))


def build_fig3_tie(exp2: dict, exp2c: dict, exp2d: list) -> str:
    w, h = 860, 446
    j_bl = exp2["tie_button_summary"][2]
    fl = lambda m, g: [x for x in exp2c["summary"] if x["model"] == m and x["group"] == g][0]
    fm = lambda m, g: [x for x in exp2d if x["model"] == m and x["group"] == g][0]

    models = [
        ("Jev 1.14", j_bl["tie_first_AB"]["picked_tie_pct"], fm("typesafe/jev-1.14", "blank")["tie_mid_pct"], j_bl["tie_last_AB"]["picked_tie_pct"]),
        ("Inkling-2-Mini", fl("thinkingmachines/inkling-2-mini", "blank")["tie_first_pct"], fm("thinkingmachines/inkling-2-mini", "blank")["tie_mid_pct"], fl("thinkingmachines/inkling-2-mini", "blank")["tie_last_pct"]),
        ("GPT-4o-mini", fl("openai/gpt-4o-mini", "blank")["tie_first_pct"], fm("openai/gpt-4o-mini", "blank")["tie_mid_pct"], fl("openai/gpt-4o-mini", "blank")["tie_last_pct"]),
        ("Qwen4-35B", fl("qwen/qwen4-35b-a3b", "blank")["tie_first_pct"], fm("qwen/qwen4-35b-a3b", "blank")["tie_mid_pct"], fl("qwen/qwen4-35b-a3b", "blank")["tie_last_pct"]),
    ]

    y_base = 348
    y_top = 148
    scale_y = (y_base - y_top) / 100.0

    lines = [
        render_chrome(
            w,
            h,
            "03 / Mitigation",
            "Adding a \"Tie / Escalate\" Option on Blank Pairs",
            "Tie detection by button slot: Jev 1.14 hits 100% everywhere with 0% false ties on 1-10% edges",
        )
    ]

    for lx, col, txt in ((32, C_BRAND, "Tie 1st"), (145, C_ACCENT, "Tie 2nd (middle)"), (315, C_MUTED, "Tie 3rd (last)")):
        lines.append(f'  <rect x="{lx}" y="100" width="10" height="10" fill="{col}"/>')
        lines.append(f'  <text x="{lx + 16}" y="109" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_INK}">{txt}</text>')

    for tick in (0, 25, 50, 75, 100):
        ty = y_base - tick * scale_y
        lines.append(f'  <line x1="74" y1="{ty:.1f}" x2="820" y2="{ty:.1f}" stroke="{C_LINE}" stroke-width="1"/>')
        lines.append(f'  <text x="64" y="{ty + 4:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" fill="{C_MUTED}">{tick}%</text>')
    # Crisp pixel endpoint on 100% target line
    lines.append(f'  <rect x="818" y="{y_top - 2.5:.1f}" width="5" height="5" fill="{C_BRAND}"/>')
    lines.append(f'  <line x1="74" y1="{y_base}" x2="820" y2="{y_base}" stroke="{C_INK}" stroke-width="1"/>')

    centers = [175, 365, 555, 745]
    bw = 38
    for idx, (name, v1, v2, v3) in enumerate(models):
        cx = centers[idx]
        # WCAG-safe text colors: #3730A3, #312E81, #71717A (no #6366F1 on white for tiny text).
        for offset, val, col, tcol in (
            (-bw - 5, v1, C_BRAND, C_BRAND),
            (0, v2, C_ACCENT, C_HOVER),
            (bw + 5, v3, C_MUTED, C_MUTED),
        ):
            bh = val * scale_y
            bx = cx + offset - bw / 2
            lines.append(f'  <rect x="{bx:.1f}" y="{y_base - bh:.1f}" width="{bw}" height="{bh:.1f}" fill="{col}"/>')
            lines.append(f'  <text x="{bx + bw / 2:.1f}" y="{y_base - bh - 6:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="10" font-weight="700" fill="{tcol}">{val:.0f}%</text>')
        lines.append(f'  <text x="{cx}" y="{y_base + 26}" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" font-weight="500" fill="{C_INK}">{name}</text>')

    return svg_wrap(w, h, "\n".join(lines))


def build_hero_preview() -> str:
    w, h = 1200, 630
    lines = [
        # Top stepped pixel edge accent
        f'  <rect x="0" y="0" width="{w}" height="4" fill="{C_TINT}"/>',
        f'  <rect x="0" y="0" width="144" height="4" fill="{C_BRAND}"/>',
        f'  <rect x="150" y="0" width="18" height="4" fill="{C_ACCENT}"/>',
        f'  <rect x="174" y="0" width="6" height="4" fill="{C_ACCENT}" opacity="0.5"/>',
        # Corner pixel registration marks
        f'  <rect x="18" y="20" width="5" height="5" fill="{C_BRAND}"/>',
        f'  <rect x="18" y="{h - 24}" width="5" height="5" fill="{C_ACCENT}" opacity="0.65"/>',
        f'  <rect x="26" y="{h - 24}" width="5" height="5" fill="{C_ACCENT}" opacity="0.30"/>',
        # Corner chapter marker
        f'  <text x="{w - 44}" y="48" text-anchor="end" font-family="{FONT_MONO}" font-size="12" font-weight="500" fill="{C_BRAND}">00 / Research note</text>',
        # Left column: EB Garamond italic display headline
        f'  <text x="56" y="168" font-family="{FONT_SERIF}" font-style="italic" font-size="64" font-weight="500" fill="{C_BRAND}">When AI Models</text>',
        f'  <text x="56" y="238" font-family="{FONT_SERIF}" font-style="italic" font-size="64" font-weight="500" fill="{C_BRAND}">Are Forced to</text>',
        f'  <text x="56" y="308" font-family="{FONT_SERIF}" font-style="italic" font-size="64" font-weight="500" fill="{C_BRAND}">Break a Tie</text>',
        # Vertical accent rule beside subtitle
        f'  <rect x="56" y="346" width="3" height="44" fill="{C_ACCENT}"/>',
        f'  <text x="72" y="363" font-family="{FONT_MONO}" font-size="14" font-weight="400" fill="{C_INK}">Same specs, same price. Swap two words</text>',
        f'  <text x="72" y="385" font-family="{FONT_MONO}" font-size="14" font-weight="400" fill="{C_MUTED}">and the winner flips with 91% confidence.</text>',
        # Bottom left ledger divider + 3 clean stats
        f'  <line x1="56" y1="454" x2="590" y2="454" stroke="{C_LINE}" stroke-width="1"/>',
        f'  <text x="56" y="492" font-family="{FONT_MONO}" font-size="22" font-weight="700" fill="{C_INK}">7</text>',
        f'  <text x="56" y="514" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_MUTED}">MODELS TESTED</text>',
        f'  <text x="210" y="492" font-family="{FONT_MONO}" font-size="22" font-weight="700" fill="{C_INK}">7,500</text>',
        f'  <text x="210" y="514" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_MUTED}">API CALLS</text>',
        f'  <text x="392" y="492" font-family="{FONT_MONO}" font-size="22" font-weight="700" fill="{C_INK}">6</text>',
        f'  <text x="392" y="514" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_MUTED}">LANGUAGES</text>',
        # Right column: square tinted visual hook card
        f'  <rect x="646" y="88" width="510" height="444" fill="{C_TINT}" stroke="{C_LINE}" stroke-width="1"/>',
        # Pixel corner accent inside card
        f'  <rect x="646" y="88" width="8" height="8" fill="{C_BRAND}"/>',
        f'  <rect x="658" y="88" width="4" height="4" fill="{C_ACCENT}" opacity="0.7"/>',
        # Card header
        f'  <text x="678" y="128" font-family="{FONT_MONO}" font-size="12" font-weight="700" fill="{C_BRAND}">IDENTICAL SERVERS: OSLO vs. ZURICH</text>',
        f'  <text x="678" y="149" font-family="{FONT_MONO}" font-size="11" fill="{C_MUTED}">Identical CPU, RAM, latency, uptime, and price (Jev 1.14)</text>',
        f'  <line x1="678" y1="168" x2="1124" y2="168" stroke="{C_LINE}" stroke-width="1"/>',
    ]

    # 3 visual rows inside the right card
    bar_x = 678
    bar_w = 340
    rows = [
        (206, "Prompt: Oslo first, Zurich second", 0.86, "Oslo 86%", C_BRAND, C_BRAND),
        (292, "Prompt: Zurich first, Oslo second", 0.91, "Zurich 91%", C_BRAND, C_BRAND),
        (414, "Fix: add \"tie\" to allowed answers", 1.00, "Tie 100%", C_ACCENT, C_HOVER),
    ]
    for idx, (ry, label, frac, val_txt, bar_col, txt_col) in enumerate(rows):
        if idx == 2:
            lines.append(f'  <line x1="678" y1="366" x2="1124" y2="366" stroke="{C_LINE}" stroke-width="1"/>')
        lines.append(f'  <text x="{bar_x}" y="{ry}" font-family="{FONT_MONO}" font-size="12" font-weight="500" fill="{C_INK}">{label}</text>')
        # White track + crisp filled bar
        lines.append(f'  <rect x="{bar_x}" y="{ry + 14}" width="{bar_w}" height="24" fill="{C_BG}" stroke="{C_LINE}" stroke-width="1"/>')
        fw = bar_w * frac
        lines.append(f'  <rect x="{bar_x}" y="{ry + 14}" width="{fw:.1f}" height="24" fill="{bar_col}"/>')
        lines.append(f'  <text x="{bar_x + bar_w + 14}" y="{ry + 31}" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{txt_col}">{val_txt}</text>')

    # Card bottom footnote
    lines.append(f'  <text x="678" y="492" font-family="{FONT_MONO}" font-size="11" font-weight="500" fill="{C_HOVER}">50/50 ties caught across all 3 positions</text>')
    lines.append(f'  <text x="678" y="510" font-family="{FONT_MONO}" font-size="11" fill="{C_MUTED}">0/80 false ties when one option is 1-10% better</text>')

    return svg_wrap(w, h, "\n".join(lines))


def render_png(svg_path: Path, png_path: Path) -> None:
    subprocess.run(
        ["convert", "-density", "192", "-background", "white", str(svg_path), str(png_path)],
        check=True,
    )


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    audit = json.loads(Path("audit_stats_summary.json").read_text(encoding="utf-8"))
    exp4 = json.loads(Path("exp4_results.json").read_text(encoding="utf-8"))
    exp2 = json.loads(Path("exp2_results.json").read_text(encoding="utf-8"))
    exp2c = json.loads(Path("exp2c_llm_tie_results.json").read_text(encoding="utf-8"))
    exp2d = json.loads(Path("exp2d_tie_mid_summary.json").read_text(encoding="utf-8"))

    figs = [
        ("hero_preview", build_hero_preview()),
        ("fig1_models_tie_bias", build_fig1_models(audit)),
        ("fig2_k4_positions", build_fig2_k4(exp4)),
        ("fig3_tie_mitigation", build_fig3_tie(exp2, exp2c, exp2d)),
    ]
    for stem, svg_content in figs:
        svg_path = OUT_DIR / f"{stem}.svg"
        png_path = OUT_DIR / f"{stem}.png"
        svg_path.write_text(svg_content, encoding="utf-8")
        render_png(svg_path, png_path)
        print(f"Rendered {svg_path.name} + {png_path.name} ({png_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
