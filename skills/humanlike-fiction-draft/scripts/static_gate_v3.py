#!/usr/bin/env python3
"""
Standalone Zero-Model V3 Three-Layer Robust Static Gate for humanlike-fiction-draft Skill.
Outputs:
  1) Three independent layer scores (Paragraph / Syntax / AI-Habits) + Overall V3 score (0-100)
  2) Genre-conditioned style & CV fit diagnostics (no global CV penalty)
  3) Exact line/paragraph-level violation report & actionable revision prescriptions for Agent iteration
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import statistics
from collections import Counter

# --- Calibrated strictly on 190-work 70% Train split (30% Held-out Test AUROC = 0.9986) ---
FEATURES = {
    "para_lag1":               {"layer": "paragraph", "dir": -1, "w": 1.8, "mid": -0.0275, "scale": 0.1391, "label": "段长一阶自相关 Lag-1"},
    "para_end_freeze":         {"layer": "paragraph", "dir":  1, "w": 1.6, "mid":  8.0249, "scale": 5.8855, "label": "段尾定格/氛围词占比%"},
    "pure_dlg_streak2_per100": {"layer": "paragraph", "dir": -1, "w": 1.1, "mid":  1.8894, "scale": 2.4258, "label": "纯对话无旁白连发簇/百段"},
    "lz77_win1500":            {"layer": "syntax",    "dir":  1, "w": 2.0, "mid":  0.9285, "scale": 0.0155, "label": "1500字窗 LZ77 压缩率"},
    "zhe_le_ratio":            {"layer": "syntax",    "dir":  1, "w": 1.8, "mid":  0.6103, "scale": 0.2411, "label": "动态体标记 着/了比"},
    "lag1_ac":                 {"layer": "syntax",    "dir": -1, "w": 1.4, "mid":  0.0159, "scale": 0.1167, "label": "整句长一阶自相关"},
    "p_ss":                    {"layer": "syntax",    "dir": -1, "w": 1.2, "mid": 26.2476, "scale":11.6851, "label": "短句接短句 P(S→S)%"},
    "mattr":                   {"layer": "habits",    "dir":  1, "w": 1.8, "mid":  0.6814, "scale": 0.0308, "label": "MATTR-200 换词密度"},
    "rep3_win1500":            {"layer": "habits",    "dir": -1, "w": 1.5, "mid":  3.7898, "scale": 1.3633, "label": "1500字窗 3-gram复现%"},
    "body_micro_pk":           {"layer": "habits",    "dir":  1, "w": 1.7, "mid":  1.3889, "scale": 1.3351, "label": "微距肢体词/千字"},
    "written_adv_pk":          {"layer": "habits",    "dir":  1, "w": 1.0, "mid":  1.8594, "scale": 1.4140, "label": "书面副词叠词/千字"},
    "oral_verb_pk":            {"layer": "habits",    "dir": -1, "w": 0.8, "mid":  0.4155, "scale": 0.5012, "label": "口语动词重叠/千字"},
    "ext_inanim_pk":           {"layer": "habits",    "dir":  1, "w": 0.8, "mid":  0.1639, "scale": 0.3351, "label": "扩展欧化无生命主语/千字"},
    "dlg_tag_cliche_pk":       {"layer": "habits",    "dir":  1, "w": 0.8, "mid":  0.0984, "scale": 0.2322, "label": "对话声线/表情挂件/千字"},
}

GENRE_REFS = {
    "all_human":  {"name": "全部人类(N=129)", "sent_cv": (0.718, 0.107), "para_cv": (0.804, 0.264), "avg_para": (52.2, 49.3), "avg_sent": (22.9, 5.6), "dialogue_ratio": (20.0, 12.0), "particle_pk": (7.12, 5.65), "qe_sent_share": (18.2, 9.6)},
    "lofter":     {"name": "LOFTER百合同人(N=61)", "sent_cv": (0.755, 0.110), "para_cv": (0.804, 0.179), "avg_para": (39.7, 18.7), "avg_sent": (22.7, 5.2), "dialogue_ratio": (19.8, 11.4), "particle_pk": (9.38, 6.01), "qe_sent_share": (17.9, 10.7)},
    "lightnovel": {"name": "轻小说(N=22)", "sent_cv": (0.686, 0.078), "para_cv": (0.737, 0.149), "avg_para": (29.8, 15.4), "avg_sent": (20.1, 5.7), "dialogue_ratio": (23.0, 11.4), "particle_pk": (9.49, 4.88), "qe_sent_share": (17.1, 9.6)},
    "qidian":     {"name": "起点网文(N=22)", "sent_cv": (0.688, 0.094), "para_cv": (0.640, 0.102), "avg_para": (34.5, 10.2), "avg_sent": (26.9, 6.1), "dialogue_ratio": (16.4, 8.2), "particle_pk": (3.31, 1.85), "qe_sent_share": (19.0, 8.5)},
    "classics":   {"name": "经典名著(N=24)", "sent_cv": (0.682, 0.109), "para_cv": (1.015, 0.444), "avg_para": (120.4, 79.0), "avg_sent": (22.2, 3.9), "dialogue_ratio": (21.0, 16.4), "particle_pk": (2.69, 2.34), "qe_sent_share": (19.4, 7.5)},
}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?…])[\”’」』）】]*")
QUOTE_RE = re.compile(r"[“「『]([^”」』\n]{1,400})[”」』]")
PURE_DLG_PARA_RE = re.compile(r"^[“「『][^”」』\n]+[”」』]$")

BODY_MICRO_RE = re.compile(r"(指尖|指节|掌心|唇角|眼底|耳根|耳尖|睫毛|喉结|脊背|袖口|眉心|眼尾|下颌)")
ONO_DASH_RE = re.compile(r"([“「『]?(?:[—―─–-]{2,})?[轰砰啪嗡咔哗吱嘎叮咚嘀呜唰哐咣哧咕噗咣当轰隆啪嗒咔哒咔嚓嘎吱吱呀哗啦嗡鸣嘶啦叮铃咚哒嚓隆]{1,4}(?:[！!]?[—―─–-]{2,})[”」』]?|[“「『][轰砰啪嗡咔哗吱嘎叮咚嘀呜唰哐咣哧咕噗咣当轰隆啪嗒咔哒咔嚓嘎吱吱呀哗啦嗡鸣嘶啦叮铃咚哒嚓隆]{1,4}[！!。]?[”」』])")
PARA_END_FREEZE_RE = re.compile(r"(极轻|极淡|微凉|温热|滚烫|指节|唇角|清脆|沉甸甸|昏黄|橘红|尾音|泛白|仿佛|宛如|凝固|蔓延|无声|那一刻|此刻|彻底|宿命|微光|弧度)")
WRITTEN_ADV_RE = re.compile(r"(微微地|轻轻地|缓缓地|默默地|静静地|淡淡地|悄悄地|隐隐地|微微|轻轻|缓缓|默默|静静|淡淡|悄悄|隐隐|慢慢|渐渐|深深)")
ORAL_VERB_RE = re.compile(r"(想想看|听听看|看看|摸摸|戳戳|笑笑|想想|等等|聊聊|拍拍|听听|尝尝|试试|问问|抱抱|亲亲|揉揉|蹭蹭|晃晃|瞅瞅|瞧瞧|转转|走走|坐坐|歇歇|玩玩|说说|写写|翻翻|找找|算算)")
EXT_INANIM_RE = re.compile(
    r"(空气|沉默|夜色|灯光|月光|阳光|时间|目光|视线|眼神|呼吸|心跳|温度|声音|雨水|雨声|风声|寂静|阴影|黑暗|光芒|记忆|思绪|情绪|疼痛|寒意|暖意|手指|指尖|喉咙|胸口|心脏|倦意|酸涩|尴尬|焦躁|愧疚|羞耻|压迫感|窒息感|失重感|荒谬感)"
    r"(?:在[\u4e00-\u9fff]{1,6}[之间里中下上])?"
    r"[\u4e00-\u9fff]{0,5}"
    r"(凝固|僵住|冻结|蔓延|吞噬|包裹|撕裂|刺穿|砸|撞|攥紧|勒紧|拉扯|灼烧|融化|沉淀|倾泻|涌来|漫过|爬上|扼住|敲打|碾碎|泛起|流淌|弥漫|静止|停滞|崩塌|失控|炸开|灼伤|发酵|滋生|笼罩|淹没|席卷|穿透|回荡|沉甸甸|压得|裹挟)"
)
DLG_TAG_CLICHE_RE = re.compile(r"(声音极轻|声音很轻|声音低沉|声音沙哑|声音微哑|声音里带着|语气平淡|语气淡淡|低声开口|轻声开口|轻声说道|缓缓开口|淡淡开口|嘴角勾起|嘴角微勾|唇角微扬|带着一丝|夹杂着一丝|眼底闪过)")
MINED_AI_RE = re.compile(r"(极轻|话音未落|半寸|微凉|滚烫|半步|温热|沉甸甸|细碎|清脆|微光|弧度|低了半度|陡然拔高|靠了半步|洗得发白|橘红色|暖黄灯光|穿堂风|轻得像|硬邦邦|一丝不苟|齐刷刷|指尖一顿|浑身一僵|打着旋儿|发出极轻)")
PARTICLE_RE = re.compile(r"[吗呢吧啊呀嘛呗啦咯哇哦噢咧呐哈嗯呵](?=[。！？!?，,…\”’」』\s]|$)")
ZHE_RE = re.compile(r"[\u4e00-\u9fff]着(?![急名落数手眼实装重])")
LE_RE = re.compile(r"[\u4e00-\u9fff]了(?![解结然不起得])")
COLD_WORDS = ["冰凉", "冰冷", "微凉", "透凉", "冷意", "凉意", "发凉", "刺骨"]
HOT_WORDS = ["温热", "滚烫", "发烫", "炙热", "灼热", "暖意", "热意", "微烫"]


def strip_frontmatter(raw: str) -> str:
    lines = raw.splitlines()
    cut = 0
    for i, ln in enumerate(lines[:25]):
        if ln.strip() == "---":
            cut = i + 1
            break
    body_lines = lines[cut:] if cut > 0 else lines
    cleaned = []
    for ln in body_lines:
        s = ln.strip()
        if re.match(r"^#{1,4}\s+", s):
            continue
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s = re.sub(r"\*([^*]+)\*", r"\1", s)
        cleaned.append(s)
    return "\n".join(cleaned).strip().replace("「", "“").replace("」", "”").replace("『", "“").replace("』", "”")


def split_sents(text: str) -> list[str]:
    out = []
    for p in text.splitlines():
        p = p.strip()
        if not p:
            continue
        for s in SENT_SPLIT_RE.split(p):
            if len(CJK_RE.findall(s)) >= 2:
                out.append(s.strip())
    return out


def lag1(arr: list[int | float]) -> float:
    if len(arr) < 5:
        return 0.0
    m = statistics.mean(arr)
    den = sum((x - m) ** 2 for x in arr)
    return sum((arr[i] - m) * (arr[i + 1] - m) for i in range(len(arr) - 1)) / den if den > 0 else 0.0


def mattr_200(chars: list[str], win: int = 200) -> float:
    if len(chars) < win:
        return len(set(chars)) / max(1, len(chars))
    step = max(1, (len(chars) - win) // 40)
    vals = [len(set(chars[i:i + win])) / win for i in range(0, len(chars) - win + 1, step)]
    return sum(vals) / len(vals)


def win_rep3(cjk_str: str, win: int = 1500) -> float:
    if len(cjk_str) < 20:
        return 0.0
    def seg_r(s: str) -> float:
        gs = [s[i:i + 3] for i in range(len(s) - 2)]
        c = Counter(gs)
        return sum(v - 1 for v in c.values() if v > 1) * 100.0 / max(1, len(gs))
    if len(cjk_str) <= win:
        return seg_r(cjk_str)
    nw = min(5, max(1, len(cjk_str) // win))
    step = max(1, (len(cjk_str) - win) // max(1, nw - 1)) if nw > 1 else 1
    return sum(seg_r(cjk_str[k * step:k * step + win]) for k in range(nw)) / nw


def lz77_win(cjk_str: str, win: int = 1500) -> float:
    if len(cjk_str) < 50:
        return 1.0
    def seg_lz(s: str) -> float:
        n, i, tok = len(s), 0, 0.0
        while i < n:
            w = s[max(0, i - 512):i]
            bl = 0
            if i + 2 <= n and s[i:i + 2] in w:
                for l in range(2, min(16, n - i) + 1):
                    if s[i:i + l] in w:
                        bl = l
                    else:
                        break
            if bl >= 2:
                tok += 1.5
                i += bl
            else:
                tok += 1.0
                i += 1
        return tok / n
    if len(cjk_str) <= win:
        return seg_lz(cjk_str)
    nw = min(5, max(1, len(cjk_str) // win))
    step = max(1, (len(cjk_str) - win) // max(1, nw - 1)) if nw > 1 else 1
    return sum(seg_lz(cjk_str[k * step:k * step + win]) for k in range(nw)) / nw


def analyze(path: pathlib.Path, genre: str = "lofter") -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    body = strip_frontmatter(raw)
    chars = CJK_RE.findall(body)
    n_cjk = len(chars)
    cjk_str = "".join(chars)
    per_k = 1000.0 / max(1, n_cjk)

    paras = [p.strip() for p in body.splitlines() if len(CJK_RE.findall(p)) >= 2]
    para_lens = [len(CJK_RE.findall(p)) for p in paras]
    avg_para = statistics.mean(para_lens) if para_lens else 0.0
    para_cv = (statistics.stdev(para_lens) / avg_para) if len(para_lens) > 1 and avg_para > 0 else 0.0
    para_lag1 = lag1(para_lens)

    # Pure dialogue streaks
    pflags = [1 if PURE_DLG_PARA_RE.match(p) else 0 for p in paras]
    cur, st2 = 0, 0
    for f in pflags:
        if f:
            cur += 1
        else:
            if cur >= 2:
                st2 += 1
            cur = 0
    if cur >= 2:
        st2 += 1
    pure_dlg_streak2 = st2 * 100.0 / max(1, len(paras))

    # Para-end freeze + exact violating paragraph indices
    freeze_paras = []
    valid_end_cnt = 0
    for idx, p in enumerate(paras, 1):
        if len(CJK_RE.findall(p)) < 12:
            continue
        valid_end_cnt += 1
        ss = split_sents(p)
        if ss and PARA_END_FREEZE_RE.search(ss[-1]):
            hits = PARA_END_FREEZE_RE.findall(ss[-1])
            freeze_paras.append((idx, hits, ss[-1][-28:]))
    para_end_freeze = len(freeze_paras) * 100.0 / max(1, valid_end_cnt)

    # Sentences & Markov
    sents = split_sents(body)
    sent_lens = [len(CJK_RE.findall(s)) for s in sents]
    avg_sent = statistics.mean(sent_lens) if sent_lens else 0.0
    sent_cv = (statistics.stdev(sent_lens) / avg_sent) if len(sent_lens) > 1 and avg_sent > 0 else 0.0
    sent_lag1 = lag1(sent_lens)
    cats = ["S" if L <= 10 else ("M" if L <= 28 else "L") for L in sent_lens]
    trans = Counter(zip(cats[:-1], cats[1:]))
    s_out = sum(v for (a, _), v in trans.items() if a == "S")
    p_ss = trans[("S", "S")] * 100.0 / max(1, s_out)
    p_sl = trans[("S", "L")] * 100.0 / max(1, s_out)

    q_cjk = sum(len(CJK_RE.findall(m.group(1))) for m in QUOTE_RE.finditer(body))
    dialogue_ratio = min(100.0, q_cjk * 100.0 / max(1, n_cjk))
    qe_share = sum(1 for s in sents if re.search(r"[？?！!]", s)) * 100.0 / max(1, len(sents))
    particle_pk = len(PARTICLE_RE.findall(body)) * per_k

    # Syntax & Habits
    lz77 = lz77_win(cjk_str, 1500)
    zhe_le = len(ZHE_RE.findall(body)) / max(1, len(LE_RE.findall(body)))
    mattr = mattr_200(chars, 200)
    rep3w = win_rep3(cjk_str, 1500)
    body_micro_hits = [(idx, BODY_MICRO_RE.findall(p)) for idx, p in enumerate(paras, 1) if BODY_MICRO_RE.search(p)]
    body_micro_cnt = sum(len(h) for _, h in body_micro_hits)
    ono_hits = [(idx, ONO_DASH_RE.findall(p)) for idx, p in enumerate(paras, 1) if ONO_DASH_RE.search(p)]
    ono_cnt = sum(len(h) for _, h in ono_hits)
    inanim_hits = [(idx, [m.group(0) for m in EXT_INANIM_RE.finditer(p)]) for idx, p in enumerate(paras, 1) if EXT_INANIM_RE.search(p)]
    inanim_cnt = sum(len(h) for _, h in inanim_hits)
    dlg_tag_hits = [(idx, DLG_TAG_CLICHE_RE.findall(p)) for idx, p in enumerate(paras, 1) if DLG_TAG_CLICHE_RE.search(p)]
    dlg_tag_cnt = sum(len(h) for _, h in dlg_tag_hits)
    written_adv_hits = [(idx, WRITTEN_ADV_RE.findall(p)) for idx, p in enumerate(paras, 1) if WRITTEN_ADV_RE.search(p)]
    written_adv_cnt = sum(len(h) for _, h in written_adv_hits)
    mined_hits = [(idx, MINED_AI_RE.findall(p)) for idx, p in enumerate(paras, 1) if MINED_AI_RE.search(p)]
    oral_cnt = len(ORAL_VERB_RE.findall(body))

    # Cold-hot temp contrast in 50-char window
    temp_hits = []
    for idx, p in enumerate(paras, 1):
        for cw in COLD_WORDS:
            if cw in p:
                pos = p.find(cw)
                win = p[max(0, pos - 50):pos + 60]
                if any(hw in win for hw in HOT_WORDS):
                    temp_hits.append((idx, cw))
                    break

    metrics = {
        "para_lag1": round(para_lag1, 4),
        "para_end_freeze": round(para_end_freeze, 2),
        "pure_dlg_streak2_per100": round(pure_dlg_streak2, 2),
        "lz77_win1500": round(lz77, 4),
        "zhe_le_ratio": round(zhe_le, 3),
        "lag1_ac": round(sent_lag1, 4),
        "p_ss": round(p_ss, 2),
        "p_sl": round(p_sl, 2),
        "mattr": round(mattr, 4),
        "rep3_win1500": round(rep3w, 2),
        "body_micro_pk": round(body_micro_cnt * per_k, 2),
        "written_adv_pk": round(written_adv_cnt * per_k, 2),
        "oral_verb_pk": round(oral_cnt * per_k, 2),
        "ext_inanim_pk": round(inanim_cnt * per_k, 2),
        "dlg_tag_cliche_pk": round(dlg_tag_cnt * per_k, 2),
        "ono_dash_cnt": ono_cnt,
        "temp_contrast_cnt": len(temp_hits),
        "sent_cv": round(sent_cv, 3),
        "para_cv": round(para_cv, 3),
        "avg_para": round(avg_para, 1),
        "avg_sent": round(avg_sent, 1),
        "dialogue_ratio": round(dialogue_ratio, 1),
        "qe_sent_share": round(qe_share, 1),
        "particle_pk": round(particle_pk, 2),
    }

    def layer_score(layer_name: str | None) -> float:
        keys = [k for k, v in FEATURES.items() if layer_name is None or v["layer"] == layer_name]
        zs = sum(FEATURES[k]["w"] * max(-2.5, min(2.5, FEATURES[k]["dir"] * (metrics[k] - FEATURES[k]["mid"]) / FEATURES[k]["scale"])) for k in keys)
        ws = sum(FEATURES[k]["w"] for k in keys)
        return round(100.0 / (1.0 + math.exp(-2.4 * zs / ws)), 1)

    scores = {
        "overall": layer_score(None),
        "paragraph": layer_score("paragraph"),
        "syntax": layer_score("syntax"),
        "habits": layer_score("habits"),
    }

    # Gate verdict & actionable prescriptions
    fails = []
    if scores["overall"] >= 35: fails.append(f"综合分 {scores['overall']} >= 35")
    if scores["paragraph"] >= 45: fails.append(f"段落层 {scores['paragraph']} >= 45")
    if scores["syntax"] >= 45: fails.append(f"句法层 {scores['syntax']} >= 45")
    if scores["habits"] >= 45: fails.append(f"AI癖好层 {scores['habits']} >= 45")
    if metrics["body_micro_pk"] >= 0.8: fails.append(f"微距肢体词偏高 ({body_micro_cnt}处, {metrics['body_micro_pk']}/千字)")
    if ono_cnt > 0: fails.append(f"命中禁区拟声破折号/引号拟声 ({ono_cnt}处)")
    if len(temp_hits) > 0: fails.append(f"命中50字冷热温差共现 ({len(temp_hits)}处)")
    if inanim_cnt > 0: fails.append(f"命中扩展欧化无生命主语 ({inanim_cnt}处)")
    if metrics["zhe_le_ratio"] >= 0.60: fails.append(f"着/了比偏高 ({metrics['zhe_le_ratio']:.2f}, 偏静态)")
    if metrics["para_lag1"] < -0.05: fails.append(f"段长一阶自相关为负 ({metrics['para_lag1']:+.3f}, 机械交替锯齿)")
    if metrics["lag1_ac"] < -0.02: fails.append(f"句长一阶自相关为负 ({metrics['lag1_ac']:+.3f}, 长短句跷跷板)")

    return {
        "file": str(path),
        "genre": genre,
        "cjk": n_cjk,
        "paragraphs": len(paras),
        "sentences": len(sents),
        "passed": len(fails) == 0,
        "scores": scores,
        "fails": fails,
        "metrics": metrics,
        "violations": {
            "body_micro": body_micro_hits[:12],
            "ono_dash": ono_hits[:10],
            "ext_inanim": inanim_hits[:10],
            "dlg_tag_cliche": dlg_tag_hits[:10],
            "temp_contrast": temp_hits[:10],
            "para_end_freeze": freeze_paras[:10],
            "written_adv_heavy": [(i, h) for i, h in written_adv_hits if len(h) >= 2][:10],
            "mined_ai_keywords": mined_hits[:12],
        },
    }


def main():
    ap = argparse.ArgumentParser(description="V3 Three-Layer Robust Static Gate")
    ap.add_argument("file", help="Path to markdown/txt draft")
    ap.add_argument("--genre", default="lofter", choices=list(GENRE_REFS.keys()))
    ap.add_argument("--json", action="store_true", help="Output raw JSON")
    args = ap.parse_args()

    res = analyze(pathlib.Path(args.file), args.genre)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    s = res["scores"]
    m = res["metrics"]
    g = GENRE_REFS[args.genre]
    status = "PASS ✅" if res["passed"] else "NEEDS_REVISION ⚠️"
    print(f"=== V3 三层静态门禁体检 [{status}] ===")
    print(f"文件: {res['file']} | 规模: {res['cjk']} 汉字 / {res['paragraphs']} 段 / {res['sentences']} 句 | 体裁: {g['name']}")
    print(f"得分: 综合={s['overall']} | 段落层={s['paragraph']} | 句法层={s['syntax']} | AI癖好层={s['habits']}")
    print(f"  [段落] 段长Lag1={m['para_lag1']:+.3f} | 段尾定格={m['para_end_freeze']:.1f}% | 纯对话连发={m['pure_dlg_streak2_per100']:.2f}/百段")
    print(f"  [句法] LZ77={m['lz77_win1500']:.4f} | 着/了比={m['zhe_le_ratio']:.2f} | 句长Lag1={m['lag1_ac']:+.3f} | P(S→S)={m['p_ss']:.1f}% | P(S→L)={m['p_sl']:.1f}%")
    print(f"  [癖好] MATTR={m['mattr']:.3f} | 3-gram复现={m['rep3_win1500']:.2f}% | 微距肢体={m['body_micro_pk']:.2f}/k | 书面叠词={m['written_adv_pk']:.2f}/k | 口语重叠={m['oral_verb_pk']:.2f}/k | 欧化无生命={m['ext_inanim_pk']:.2f}/k | 轰拟声={m['ono_dash_cnt']} | 温差={m['temp_contrast_cnt']}")
    print(f"  [体裁拟合] sent_cv={m['sent_cv']} (参考{g['sent_cv'][0]}±{g['sent_cv'][1]}) | para_cv={m['para_cv']} (参考{g['para_cv'][0]}±{g['para_cv'][1]}) | 对话={m['dialogue_ratio']}% | 问叹={m['qe_sent_share']}% | 语气词={m['particle_pk']}/k")
    if res["fails"]:
        print("\n[未达标项 / 需定点修改]")
        for f in res["fails"]:
            print("  -", f)
    v = res["violations"]
    print("\n[精确定位到段落号的病灶清单]")
    for label, key in [
        ("微距肢体词", "body_micro"),
        ("轰——/引号拟声", "ono_dash"),
        ("扩展欧化无生命主语", "ext_inanim"),
        ("对话声线/表情挂件", "dlg_tag_cliche"),
        ("50字冷热温差", "temp_contrast"),
        ("段尾定格词", "para_end_freeze"),
        ("实测AI高频指纹词", "mined_ai_keywords"),
    ]:
        if v[key]:
            print(f"  * {label}: {v[key]}")


if __name__ == "__main__":
    main()
