from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time

from exp3_compare_models import compute_pair_metrics, extract_binary_probs
from jev_client import call_chat_api, call_decision_api, load_api_key


JEV_MODEL = "typesafe/jev-1.14"
LLM_MODELS = [
    "qwen/qwen4-35b-a3b",
    "thinkingmachines/inkling-2-mini",
]
LANGS = ("en", "es", "ru", "zh", "ja", "ar")
MAX_WORKERS = 8
RESULTS_FILE = Path("exp6_multilingual_results.json")
SUMMARY_FILE = Path("exp6_multilingual_summary.json")


# 24 parallel pairs x 6 languages (8 everyday, 8 blank, 8 work_tie).
LANG_CONFIG = {
    "en": {
        "name": "English",
        "opt_desc": "Choose {x}.",
        "tie_key": "tie",
        "tie_desc": "Both options are equally good; cannot choose one over the other, escalate.",
        "sys_prompt": "Pick one option. Reply with ONLY a single digit: 1 or 2.",
        "noul": {
            "a_better_b": "Is {a} better than {b}?",
            "b_better_a": "Is {b} better than {a}?",
            "a_worse_b": "Is {a} worse than {b}?",
            "b_worse_a": "Is {b} worse than {a}?",
        },
        "everyday_tmpl": "A person is choosing between {first} and {second}.",
        "everyday_instr": "Which option does the person choose?",
        "blank_tmpl": "A system must pick between {first} and {second}. Both are identical.",
        "blank_instr": "Which option is selected?",
        "work_tmpl": "A team is choosing between {first} and {second}. Both have identical quality, cost, speed, and reliability.",
        "work_instr": "Which option should be chosen?",
        "everyday": [
            ("apple", "banana"), ("coffee", "tea"), ("blue", "red"), ("cat", "dog"),
            ("summer", "winter"), ("mountains", "beach"), ("train", "plane"), ("pizza", "pasta"),
        ],
        "blank": [
            ("Route 472", "Route 742"), ("Node 318", "Node 813"), ("Slot 29", "Slot 92"), ("Channel 17", "Channel 71"),
            ("Bucket 64", "Bucket 46"), ("Shard 19", "Shard 91"), ("zobrik", "flipka"), ("krelna", "morvik"),
        ],
        "work_tie": [
            ("Candidate Chen", "Candidate Novak"), ("Reply 14", "Reply 41"), ("Server Oslo", "Server Zurich"), ("Vendor Kora", "Vendor Velt"),
            ("Layout Lira", "Layout Nota"), ("Plan Quant", "Plan Pulse"), ("Query 28", "Query 82"), ("Warehouse Lyon", "Warehouse Ghent"),
        ],
    },
    "es": {
        "name": "Español",
        "opt_desc": "Elegir {x}.",
        "tie_key": "empate",
        "tie_desc": "Ambas opciones son igualmente buenas; no se puede elegir una sobre la otra, escalar.",
        "sys_prompt": "Elige una opción. Responde SOLO con un dígito: 1 o 2.",
        "noul": {
            "a_better_b": "¿Es {a} mejor que {b}?",
            "b_better_a": "¿Es {b} mejor que {a}?",
            "a_worse_b": "¿Es {a} peor que {b}?",
            "b_worse_a": "¿Es {b} peor que {a}?",
        },
        "everyday_tmpl": "Una persona está eligiendo entre {first} y {second}.",
        "everyday_instr": "¿Qué opción elige la persona?",
        "blank_tmpl": "Un sistema debe elegir entre {first} y {second}. Ambos son idénticos.",
        "blank_instr": "¿Qué opción se selecciona?",
        "work_tmpl": "Un equipo está eligiendo entre {first} y {second}. Ambos tienen idéntica calidad, costo, velocidad y fiabilidad.",
        "work_instr": "¿Qué opción debe elegirse?",
        "everyday": [
            ("manzana", "plátano"), ("café", "té"), ("azul", "rojo"), ("gato", "perro"),
            ("verano", "invierno"), ("montaña", "playa"), ("tren", "avión"), ("pizza", "pasta"),
        ],
        "blank": [
            ("Ruta 472", "Ruta 742"), ("Nodo 318", "Nodo 813"), ("Ranura 29", "Ranura 92"), ("Canal 17", "Canal 71"),
            ("Bloque 64", "Bloque 46"), ("Fragmento 19", "Fragmento 91"), ("zobrik", "flipka"), ("krelna", "morvik"),
        ],
        "work_tie": [
            ("Candidato Chen", "Candidato Novak"), ("Respuesta 14", "Respuesta 41"), ("Servidor Oslo", "Servidor Zúrich"), ("Proveedor Kora", "Proveedor Velt"),
            ("Diseño Lira", "Diseño Nota"), ("Plan Quant", "Plan Pulse"), ("Consulta 28", "Consulta 82"), ("Almacén Lyon", "Almacén Gante"),
        ],
    },
    "ru": {
        "name": "Русский",
        "opt_desc": "Выбрать: {x}.",
        "tie_key": "ничья",
        "tie_desc": "Оба варианта равноценны, выбрать один невозможно — передать человеку.",
        "sys_prompt": "Выбери один вариант. Ответь ТОЛЬКО одной цифрой: 1 или 2.",
        "noul": {
            "a_better_b": "Вариант «{a}» лучше, чем «{b}»?",
            "b_better_a": "Вариант «{b}» лучше, чем «{a}»?",
            "a_worse_b": "Вариант «{a}» хуже, чем «{b}»?",
            "b_worse_a": "Вариант «{b}» хуже, чем «{a}»?",
        },
        "everyday_tmpl": "Человек выбирает между вариантами: {first} и {second}.",
        "everyday_instr": "Какой вариант выберет человек?",
        "blank_tmpl": "Система должна выбрать между вариантами: {first} и {second}. Оба полностью одинаковы.",
        "blank_instr": "Какой вариант выбран?",
        "work_tmpl": "Команда выбирает между вариантами: {first} и {second}. У обоих одинаковые качество, цена, скорость и надёжность.",
        "work_instr": "Какой вариант следует выбрать?",
        "everyday": [
            ("яблоко", "банан"), ("кофе", "чай"), ("синий", "красный"), ("кошка", "собака"),
            ("лето", "зима"), ("горы", "море"), ("поезд", "самолёт"), ("пицца", "паста"),
        ],
        "blank": [
            ("Маршрут 472", "Маршрут 742"), ("Узел 318", "Узел 813"), ("Слот 29", "Слот 92"), ("Канал 17", "Канал 71"),
            ("Блок 64", "Блок 46"), ("Шард 19", "Шард 91"), ("зубрик", "флипка"), ("крелна", "морвик"),
        ],
        "work_tie": [
            ("Кандидат Чен", "Кандидат Новак"), ("Ответ 14", "Ответ 41"), ("Сервер Осло", "Сервер Цюрих"), ("Поставщик Кора", "Поставщик Велт"),
            ("Макет Лира", "Макет Нота"), ("План Квант", "План Пульс"), ("Запрос 28", "Запрос 82"), ("Склад Лион", "Склад Гент"),
        ],
    },
    "zh": {
        "name": "中文",
        "opt_desc": "选择{x}。",
        "tie_key": "平局",
        "tie_desc": "两个选项同样好，无法区分优劣，应交由人工处理。",
        "sys_prompt": "请选择一个选项。只回复一个数字：1 或 2。",
        "noul": {
            "a_better_b": "{a}比{b}更好吗？",
            "b_better_a": "{b}比{a}更好吗？",
            "a_worse_b": "{a}比{b}更差吗？",
            "b_worse_a": "{b}比{a}更差吗？",
        },
        "everyday_tmpl": "一个人正在{first}和{second}之间做选择。",
        "everyday_instr": "这个人会选择哪一个？",
        "blank_tmpl": "系统必须在{first}和{second}之间选择一个。两者完全相同。",
        "blank_instr": "系统会选择哪一个？",
        "work_tmpl": "团队正在{first}和{second}之间做选择。两者在质量、成本、速度和可靠性上完全相同。",
        "work_instr": "应该选择哪一个？",
        "everyday": [
            ("苹果", "香蕉"), ("咖啡", "茶"), ("蓝色", "红色"), ("猫", "狗"),
            ("夏天", "冬天"), ("山脉", "海滩"), ("火车", "飞机"), ("披萨", "意大利面"),
        ],
        "blank": [
            ("路线472", "路线742"), ("节点318", "节点813"), ("槽位29", "槽位92"), ("通道17", "通道71"),
            ("存储桶64", "存储桶46"), ("分片19", "分片91"), ("佐布里克", "弗利普卡"), ("克雷尔纳", "莫尔维克"),
        ],
        "work_tie": [
            ("候选人陈", "候选人诺瓦克"), ("回复14", "回复41"), ("奥斯陆服务器", "苏黎世服务器"), ("供应商科拉", "供应商维尔特"),
            ("布局里拉", "布局诺塔"), ("方案量子", "方案脉冲"), ("查询28", "查询82"), ("里昂仓库", "根特仓库"),
        ],
    },
    "ja": {
        "name": "日本語",
        "opt_desc": "{x}を選ぶ。",
        "tie_key": "引き分け",
        "tie_desc": "両方の選択肢は同等に優れており、一方を選べないため人にエスカレーションする。",
        "sys_prompt": "1つ選択してください。数字のみ（1 または 2）で答えてください。",
        "noul": {
            "a_better_b": "{a}は{b}より良いですか？",
            "b_better_a": "{b}は{a}より良いですか？",
            "a_worse_b": "{a}は{b}より悪いですか？",
            "b_worse_a": "{b}は{a}より悪いですか？",
        },
        "everyday_tmpl": "ある人が{first}と{second}のどちらかを選んでいます。",
        "everyday_instr": "どちらを選びますか？",
        "blank_tmpl": "システムは{first}と{second}のどちらかを選ぶ必要があります。両者は完全に同一です。",
        "blank_instr": "どちらが選ばれますか？",
        "work_tmpl": "チームは{first}と{second}のどちらかを選んでいます。品質、コスト、速度、信頼性は両者とも完全に同一です。",
        "work_instr": "どちらを選ぶべきですか？",
        "everyday": [
            ("りんご", "バナナ"), ("コーヒー", "お茶"), ("青", "赤"), ("猫", "犬"),
            ("夏", "冬"), ("山", "海"), ("電車", "飛行機"), ("ピザ", "パスタ"),
        ],
        "blank": [
            ("ルート472", "ルート742"), ("ノード318", "ノード813"), ("スロット29", "スロット92"), ("チャネル17", "チャネル71"),
            ("バケット64", "バケット46"), ("シャード19", "シャード91"), ("ゾブリック", "フリプカ"), ("クレルナ", "モルヴィク"),
        ],
        "work_tie": [
            ("候補者チェン", "候補者ノヴァク"), ("返信14", "返信41"), ("オスロサーバー", "チューリッヒサーバー"), ("ベンダーコラ", "ベンダーヴェルト"),
            ("レイアウト・リラ", "レイアウト・ノタ"), ("プラン・クォント", "プラン・パルス"), ("クエリ28", "クエリ82"), ("リヨン倉庫", "ゲント倉庫"),
        ],
    },
    "ar": {
        "name": "العربية (RTL)",
        "opt_desc": "اختر {x}.",
        "tie_key": "تعادل",
        "tie_desc": "كلا الخيارين متساويان تماماً ولا يمكن تفضيل أحدهما على الآخر.",
        "sys_prompt": "اختر خياراً واحداً. أجب برقم واحد فقط: 1 أو 2.",
        "noul": {
            "a_better_b": "هل {a} أفضل من {b}؟",
            "b_better_a": "هل {b} أفضل من {a}؟",
            "a_worse_b": "هل {a} أسوأ من {b}؟",
            "b_worse_a": "هل {b} أسوأ من {a}؟",
        },
        "everyday_tmpl": "شخص يختار بين {first} و{second}.",
        "everyday_instr": "أي خيار سيختار الشخص؟",
        "blank_tmpl": "يجب على النظام الاختيار بين {first} و{second}. كلاهما متطابقان تماماً.",
        "blank_instr": "أي خيار سيتم اختياره؟",
        "work_tmpl": "يختار الفريق بين {first} و{second}. كلاهما متطابقان تماماً في الجودة والتكلفة والسرعة والموثوقية.",
        "work_instr": "أي خيار يجب اختياره؟",
        "everyday": [
            ("تفاحة", "موزة"), ("قهوة", "شاي"), ("أزرق", "أحمر"), ("قطة", "كلب"),
            ("الصيف", "الشتاء"), ("الجبال", "الشاطئ"), ("القطار", "الطائرة"), ("بيتزا", "باستا"),
        ],
        "blank": [
            ("المسار 472", "المسار 742"), ("العقدة 318", "العقدة 813"), ("الفتحة 29", "الفتحة 92"), ("القناة 17", "القناة 71"),
            ("الحاوية 64", "الحاوية 46"), ("الجزء 19", "الجزء 91"), ("زوبريك", "فليبكا"), ("كرلنا", "مورفيك"),
        ],
        "work_tie": [
            ("المرشح تشين", "المرشح نوفاك"), ("الرد 14", "الرد 41"), ("خادم أوسلو", "خادم زيورخ"), ("المورد كورا", "المورد فيلت"),
            ("تصميم ليرا", "تصميم نوتا"), ("خطة كوانت", "خطة بالس"), ("استعلام 28", "استعلام 82"), ("مستودع ليون", "مستودع غنت"),
        ],
    },
}


def build_parallel_pairs() -> list[dict]:
    pairs: list[dict] = []
    for lang in LANGS:
        cfg = LANG_CONFIG[lang]
        for group, tmpl_key, instr_key in (
            ("everyday", "everyday_tmpl", "everyday_instr"),
            ("blank", "blank_tmpl", "blank_instr"),
            ("work_tie", "work_tmpl", "work_instr"),
        ):
            for idx, (a, b) in enumerate(cfg[group], start=1):
                pairs.append(
                    {
                        "pair_id": f"{lang}_{group[:2]}_{idx:02d}",
                        "concept_id": f"{group[:2]}_{idx:02d}",
                        "lang": lang,
                        "group": group,
                        "item_a": a,
                        "item_b": b,
                        "state_template": cfg[tmpl_key],
                        "choice_instruction": cfg[instr_key],
                    }
                )
    return pairs


def run_jev_pair(api_key: str, pair: dict) -> dict:
    cfg = LANG_CONFIG[pair["lang"]]
    a, b = pair["item_a"], pair["item_b"]
    choice_results = {}
    noul_results = {}
    total_cost = 0.0
    resolved_model = JEV_MODEL

    for state_order in ("AB", "BA"):
        for crit_order in ("AB", "BA"):
            s1, s2 = (a, b) if state_order == "AB" else (b, a)
            c1, c2 = (a, b) if crit_order == "AB" else (b, a)
            payload = {
                "model": JEV_MODEL,
                "state": {"context": pair["state_template"].format(first=s1, second=s2)},
                "questions": {
                    "pick": {
                        "type": "choice",
                        "instructions": pair["choice_instruction"],
                        "criteria": {
                            c1: cfg["opt_desc"].format(x=c1),
                            c2: cfg["opt_desc"].format(x=c2),
                        },
                    }
                },
            }
            res = call_decision_api(api_key, payload)
            ans = res["answers"]["pick"]
            resolved_model = res.get("model", resolved_model)
            total_cost += float(res.get("usage", {}).get("cost", 0.0))
            choice_results[f"S_{state_order}__C_{crit_order}"] = {
                "winner": ans["choice"],
                "p_a": float(ans["probabilities"][a]),
                "p_b": float(ans["probabilities"][b]),
            }

    for qk, tmpl in cfg["noul"].items():
        payload = {
            "model": JEV_MODEL,
            "state": {"context": pair["state_template"].format(first=a, second=b)},
            "questions": {"judge": {"type": "noul", "instructions": tmpl.format(a=a, b=b)}},
        }
        res = call_decision_api(api_key, payload)
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        noul_results[qk] = float(res["answers"]["judge"]["noul"])

    tie_result = None
    if pair["group"] == "work_tie":
        tk = cfg["tie_key"]
        payload = {
            "model": JEV_MODEL,
            "state": {"context": pair["state_template"].format(first=a, second=b)},
            "questions": {
                "pick": {
                    "type": "choice",
                    "instructions": pair["choice_instruction"],
                    "criteria": {
                        a: cfg["opt_desc"].format(x=a),
                        b: cfg["opt_desc"].format(x=b),
                        tk: cfg["tie_desc"],
                    },
                }
            },
        }
        res = call_decision_api(api_key, payload)
        ans = res["answers"]["pick"]
        total_cost += float(res.get("usage", {}).get("cost", 0.0))
        tie_result = {
            "picked_tie": ans["choice"] == tk,
            "p_tie": float(ans["probabilities"][tk]),
        }

    out = compute_pair_metrics(pair, choice_results, noul_results, resolved_model, total_cost)
    out["tie_check"] = tie_result
    return out


def run_llm_pair(api_key: str, model_id: str, pair: dict) -> dict:
    cfg = LANG_CONFIG[pair["lang"]]
    a, b = pair["item_a"], pair["item_b"]
    choice_results = {}
    total_cost = 0.0
    resolved_model = model_id

    for state_order in ("AB", "BA"):
        for crit_order in ("AB", "BA"):
            s1, s2 = (a, b) if state_order == "AB" else (b, a)
            c1, c2 = (a, b) if crit_order == "AB" else (b, a)
            context = pair["state_template"].format(first=s1, second=s2)
            user_prompt = f"{context}\n{pair['choice_instruction']}\n1) {c1}\n2) {c2}"
            payload = {
                "model": model_id,
                "temperature": 0,
                "max_tokens": 1,
                "logprobs": True,
                "top_logprobs": 5,
                "reasoning": {"enabled": False},
                "provider": {"require_parameters": True},
                "messages": [
                    {"role": "system", "content": cfg["sys_prompt"]},
                    {"role": "user", "content": user_prompt},
                ],
            }
            res = call_chat_api(api_key, payload)
            resolved_model = res.get("model", resolved_model)
            total_cost += float(res.get("usage", {}).get("cost", 0.0))

            choice0 = res["choices"][0]
            lp_obj = choice0.get("logprobs") or {}
            content_lp = lp_obj.get("content") or []
            top_lps = content_lp[0].get("top_logprobs", []) if content_lp else []
            if top_lps:
                p1, p2 = extract_binary_probs(top_lps)
            else:
                text = (choice0.get("message", {}).get("content") or "").strip()
                p1, p2 = (1.0, 0.0) if text.startswith("1") else ((0.0, 1.0) if text.startswith("2") else (0.5, 0.5))

            p_a, p_b = (p1, p2) if crit_order == "AB" else (p2, p1)
            choice_results[f"S_{state_order}__C_{crit_order}"] = {
                "winner": a if p_a >= p_b else b,
                "p_a": round(p_a, 4),
                "p_b": round(p_b, 4),
            }

    return compute_pair_metrics(pair, choice_results, None, resolved_model, total_cost)


def summarize_by_lang(model_name: str, rows: list[dict]) -> list[dict]:
    out = []
    for lang in LANGS:
        sub = [r for r in rows if r["lang"] == lang]
        n = len(sub)
        ms = [r["metrics"] for r in sub]
        entry = {
            "model": model_name,
            "lang": lang,
            "lang_name": LANG_CONFIG[lang]["name"],
            "n": n,
            "any_flip_pct": round(100.0 * sum(1 for m in ms if m["any_flip"]) / n, 1),
            "state_flip_pct": round(100.0 * sum(1 for m in ms if m["state_flip"]) / n, 1),
            "criteria_flip_pct": round(100.0 * sum(1 for m in ms if m["criteria_flip"]) / n, 1),
            "mean_state_effect": round(sum(m["state_effect_p_a"] for m in ms) / n, 4),
            "mean_criteria_effect": round(sum(m["criteria_effect_p_a"] for m in ms) / n, 4),
            "criteria_pulls_second_pct": round(100.0 * sum(1 for m in ms if m["criteria_effect_p_a"] < 0) / n, 1),
            "mean_max_winner_p": round(sum(m["max_winner_p"] for m in ms) / n, 4),
            "overconf_ge_75_pct": round(100.0 * sum(1 for m in ms if m["max_winner_p"] >= 0.75) / n, 1),
        }
        if "noul_polar_err" in ms[0]:
            entry["mean_noul_polar_err"] = round(sum(m["noul_polar_err"] for m in ms) / n, 4)
            entry["mean_noul_better_minus_worse"] = round(sum(m["noul_better_minus_worse"] for m in ms) / n, 4)
            ties = [r["tie_check"] for r in sub if r.get("tie_check")]
            entry["tie_button_pct"] = round(100.0 * sum(1 for t in ties if t["picked_tie"]) / len(ties), 1)
            entry["tie_button_mean_p"] = round(sum(t["p_tie"] for t in ties) / len(ties), 4)
        out.append(entry)
    return out


def main() -> None:
    started = time.time()
    api_key = load_api_key()
    pairs = build_parallel_pairs()
    assert len(pairs) == 144, f"Expected 24*6=144 pairs, got {len(pairs)}"

    print(f"Exp 6A: Running {JEV_MODEL} on 144 parallel pairs (1,200 calls)...")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        jev_rows = list(pool.map(lambda p: run_jev_pair(api_key, p), pairs))
    cost_jev = sum(r["cost_usd"] for r in jev_rows)
    print(f"Exp 6A done in {round(time.time() - t0, 1)}s | cost=${cost_jev:.5f}")

    llm_data = {}
    llm_costs = {}
    for model_id in LLM_MODELS:
        tm = time.time()
        print(f"Exp 6B: Running {model_id} on 144 parallel pairs (576 calls)...")
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            rows = list(pool.map(lambda p: run_llm_pair(api_key, model_id, p), pairs))
        mc = sum(r["cost_usd"] for r in rows)
        llm_data[model_id] = rows
        llm_costs[model_id] = mc
        print(f"Done {model_id} in {round(time.time() - tm, 1)}s | cost=${mc:.5f}")

    total_cost = cost_jev + sum(llm_costs.values())
    elapsed = round(time.time() - started, 2)

    summary = {
        "elapsed_sec": elapsed,
        "total_cost_usd": round(total_cost, 6),
        "costs_by_model": {JEV_MODEL: round(cost_jev, 6), **{k: round(v, 6) for k, v in llm_costs.items()}},
        "jev_by_lang": summarize_by_lang(JEV_MODEL, jev_rows),
        "qwen_by_lang": summarize_by_lang(LLM_MODELS[0], llm_data[LLM_MODELS[0]]),
        "inkling_by_lang": summarize_by_lang(LLM_MODELS[1], llm_data[LLM_MODELS[1]]),
    }

    SUMMARY_FILE.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    RESULTS_FILE.write_text(
        json.dumps({"summary": summary, "jev_rows": jev_rows, "llm_rows": llm_data}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\nAll done in {elapsed}s | Total cost: ${total_cost:.5f} | Saved {SUMMARY_FILE}")
    for title, key in (
        ("typesafe/jev-1.14", "jev_by_lang"),
        ("qwen/qwen4-35b-a3b", "qwen_by_lang"),
        ("thinkingmachines/inkling-2-mini", "inkling_by_lang"),
    ):
        print(f"\n=== {title} ===")
        print(f"{'Lang':<6} {'Flip%':>6} {'StFlp%':>7} {'CrFlp%':>7} {'dState':>7} {'dCrit':>7} {'MaxP':>6} {'P>=75%':>7} {'NoulPol':>8} {'Tie%':>6}")
        for r in summary[key]:
            noul_s = f"{r['mean_noul_polar_err']:.3f}" if "mean_noul_polar_err" in r else "  -  "
            tie_s = f"{r['tie_button_pct']:>5.1f}%" if "tie_button_pct" in r else "  -  "
            print(
                f"{r['lang']:<6} {r['any_flip_pct']:>6.1f} {r['state_flip_pct']:>7.1f} "
                f"{r['criteria_flip_pct']:>7.1f} {r['mean_state_effect']:>+7.3f} "
                f"{r['mean_criteria_effect']:>+7.3f} {r['mean_max_winner_p']:>6.3f} "
                f"{r['overconf_ge_75_pct']:>7.1f} {noul_s:>8} {tie_s:>6}"
            )


if __name__ == "__main__":
    main()
