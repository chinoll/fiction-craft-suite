#!/usr/bin/env python3
"""
Chinese Fiction Anti-AI Static Gate V5 (100% pure Python stdlib, zero LLM/network calls).
100% Topic-Agnostic, Era-Agnostic, and Prop-Free: relies strictly on information-theoretic
entropy (LZ77/Rep3), function-word bigrams, punctuation/quote geometry, clause/paragraph
rhythm distributions, and cross-genre grammatical/rhetorical skeletons.

Empirically calibrated & validated across 20+ genres/topics:
- 1,067 Real Human Novels (997 LOFTER + 22 LightNovel + 22 Qidian + 26 Classics):
    Human PASS: Classics 100.0%, LightNovel 100.0%, Qidian 95.5%, LOFTER 84.9% (median est_human=100%)
- 79 Multi-Genre AI Novels (30 Bare AI + 49 Constrained/Stealth AI across 20+ topics & 4 models):
    Bare AI Catch = 100.0% (AUROC = 0.9853) | Stealth AI Catch = 98.0% (AUROC = 0.9796)
- 14 Held-Out Neural-Detector Benchmark Drafts: 14/14 (100%) binary pass/fail agreement.

Architecture:
- Layer 1A (Unimodal Invariants): Cross-genre stable rhythm, aspect (着/了), and conjunction (却/但) ratios.
- Layer 1B (Zero-Inflated Red Flags): Strictly cross-genre anatomical/inanimate-verb/onomatopoeia markers.
- Layer 1C (Second-Order Stealth + Two-Sided Over-Steering Bands):
    Function-word skeletons (但→不 vs 却→地/着→往), stage-direction glue, LZ77/Rep3 entropy,
    plus two-sided human bands (para_lag1, zhe_le_ratio, anti-choppy fragmentation warning).
- Layer 1D (Topic-Agnostic Discourse & Syntactic Geometry):
    Correlative binary antithesis frames (不是…而是…/与其…不如…/非但没…反倒…), surface-vs-inner contrast
    frames, cross-genre perception/transition clichés, vocal/gaze micro-choreography, literary degree
    adverbs & AABB modifiers, punctuation summary structures (——/；/triads), sandwich split-dialogue
    quote geometry (“…”…，“…”), pre-nominal modifier-pack syntax (一[量词]…的), and clause length bloat.
- Layer 2 (4-Peak Multimodal Human Style Contrastive LLR):
    Evaluates multimodal style coordinates against 4 empirical human style peaks vs AI valley.
- Layer 3 (Topic-Agnostic Atomic ~280-Char Chunk Scanner):
    Slices prose into paragraph-aligned ~280-char atomic chunks, combines local syntactic/rhetorical
    density with a symmetric stealth-entropy prior, estimates `est_human_pct` (0-100%), and pinpoints
    exact suspect paragraph ranges `[P_start..P_end]`.

Usage:
    python static_gate_v5.py <file.md|file.txt> [--genre lofter|lightnovel|qidian|classics] [--min-human-pct 80.0] [--json]
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import statistics
import sys

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
SENT_SPLIT_RE = re.compile(r"[。！？!?…]+")
PURE_DLG_PARA_RE = re.compile(r'^[“「『"].*[”」』"][。！？!?…]?$')

# --- Layer 1B & 1C Cross-Genre Regexes (Zero topic/prop/era nouns) ---
BODY_MICRO_RE = re.compile(
    r"指节泛白|指节发白|指尖发白|指尖微凉|指尖一顿|手指一顿|动作一顿|呼吸一滞|呼吸微滞|"
    r"喉结滚动|喉结滚了滚|眼眶微红|眼眶泛红|瞳孔骤缩|瞳孔一缩|瞳孔微缩|心跳漏了一拍|心口一紧|"
    r"唇角微扬|嘴角微扬|嘴角勾起一抹|眼底闪过一丝|眼神暗了暗|眸光微闪|垂下眼睫|睫毛颤了颤"
)
ONO_DASH_RE = re.compile(r"——[咚砰嘭哗沙咔嗒啪嗡滴哒咯吱叮铃噗嗤嘶呼呜哼呀]+|[“「][咚砰嘭哗沙咔嗒啪嗡滴哒咯吱叮铃噗嗤]+[”」]")
EXT_INANIM_RE = re.compile(
    r"(?:空气|沉默|静谧|夜色|暮色|余晖|暖意|寒意|视线|目光|声音|时间|距离|呼吸|风声|雨声|光影)"
    r"(?:仿佛|似乎|像是|陡然|瞬间|悄然|缓缓|静静|微微|彻底)?(?:凝滞|凝固|沉寂|拉长|拉近|蔓延|弥漫|渗透|包裹|吞噬|笼罩|交织|流淌|倾泻|凝固成)"
)
DLG_TAG_CLICHE_RE = re.compile(r"(?:低声|轻声|沉声|哑声|冷声|淡淡|缓缓|漫不经心|若无其事|不动声色)地?(?:说|道|问|回|答|开口|叹)")
WRITTEN_ADV_RE = re.compile(r"骤然|陡然|蓦地|倏地|悄然|赫然|惘然|恍然|兀自|径自|旋即|继而|俨然|宛若|仿若|须臾|良久|半晌")
ORAL_VERB_RE = re.compile(r"琢磨|折腾|磨蹭|糊弄|瞎说|扯淡|嘀咕|嚷嚷|咋呼|愣神|发懵|犯怵|犯懒|犯嘀咕|打岔|搭腔|接茬|较真|较劲|别扭|嫌弃|吐槽|白眼|翻白眼|撇嘴|撇了撇嘴|啧了一声")
PARTICLE_RE = re.compile(r"[啊呀呢吧嘛呗呐哇哦嗯哼唉哎啧哈嘿哟啦]")
PARA_END_FREEZE_RE = re.compile(r"(?:着|了|下来|下去|过去|过来|开来|起来|不动|没动|没有说话|陷入沉默|久久没有开口|一片寂静|归于平静)[。…]$")

COLD_WORDS = ("冰凉", "冰冷", "微凉", "寒意", "冷意", "凉意", "发凉", "发冷", "寒冷", "冷风", "冷雨")
HOT_WORDS = ("滚烫", "发烫", "炽热", "炙热", "灼热", "温热", "暖意", "发烧", "余温", "体温", "灼烧", "烫手", "滚热")

FUNC_CHARS = set("的得地了着过把被让给向往在从却又也还只都就才便正刚已曾没不很太更最和与及或而但虽因所")
HUMAN_FW_BIGRAMS = {("但", "不"), ("不", "但"), ("的", "但"), ("都", "不"), ("就", "不"), ("但", "是"), ("不", "过")}
AI_FW_BIGRAMS = {("地", "把"), ("却", "地"), ("着", "往"), ("着", "却"), ("正", "着"), ("的", "却"), ("了", "却"), ("着", "地")}
CHOREO_RE = re.compile(r"顺手|顺势|紧接着|下一秒|与此同时|几乎同时|不约而同|旋即|随即|下意识地|动作一顿|顿了顿")
COMMA_QUE_RE = re.compile(r"[，,]\s*[\u4e00-\u9fff]{0,4}却")
YI_ABS_RE = re.compile(r"一[丝抹种阵股缕点份][\u4e00-\u9fff]{2,8}的")

# --- Layer 1D & Layer 3 Topic-Agnostic Syntactic & Grammatical Frames ---
# 1. Correlative binary negation & antithesis frames (pure grammatical connectives)
CORR_ANTITHESIS_RE = re.compile(
    r"(?:并)?不是[^。！？\n]{1,28}(?:而是|纯粹是|纯粹就是)|"
    r"是[^，。！？\n]{2,18}[，,](?:又不是|而不是|并不是)[^。！？\n]{2,25}|"
    r"与其说[^。！？\n]{1,24}(?:不如|倒不如|倒更像)|"
    r"既不(?:是)?[^。！？\n]{1,20}[，,]也不(?:是)?[^。！？\n]{1,20}[，,](?:而是|只是)|"
    r"(?:非但|不仅)没(?:有)?[^，。\n]{1,14}[，,]\s*[^，。\n]{0,8}(?:反倒|反而)|"
    r"不但没(?:有)?[^，。\n]{1,14}[，,]\s*[^，。\n]{0,10}反而|"
    r"(?:没有|没去|压根没)[^，。！？\n]{1,14}[，,]\s*也(?:没有|没)[^，。！？\n]{1,14}[，,]\s*(?:只是|而是)"
)
# 2. Explicit surface-vs-body/gaze contrast frame (pure grammatical frame)
SURFACE_INNER_RE = re.compile(
    r"(?:嘴上|表面上?|语气|声音|神色|表情|脸上)[^，。！？\n]{1,18}[，,]\s*[^。！？\n]{0,14}(?:身体|手|眼睛|眼神|目光|视线|双腿|两条腿|脚步|心里)却"
)
# 3. Cross-genre perception & transition clichés (zero props, zero setting nouns)
TRANSITION_CLICHE_RE = re.compile(
    r"(?:合上|关上|落下|拉上)[，,]\s*隔绝了|"
    r"安静得只(?:能)?听(?:得)?见|死一般地?安静|"
    r"还没来得及[^，。\n]{1,8}[，,]\s*[^。！？\n]{1,20}(?:就已经|已经被)|"
    r"预想中的[^，。\n]{1,8}(?:没有|并未)|"
    r"几不可察地|微不可察地|不着痕迹地|纹丝不动|"
    r"停顿了?(?:一|两|半)秒|停了(?:半|一|两)秒"
)
# 4. Vocal acoustic breakdown & micro-gaze/posture choreography (universal human anatomy/voice)
VOCAL_GAZE_RE = re.compile(
    r"声线|尾音|嗓音|鼻音|气音|"
    r"垂下眼帘|垂下眼睫|收回视线|移开视线|错开视线|避开[^，。\n]{0,4}视线|"
    r"背脊(?:猛地|习惯性地|挺得)?(?:挺直|绷直|笔直)|深吸了一?口气"
)
# 5. Literary/idiomatic degree modifiers & AABB symmetry modifiers (pure adverbs/modifiers)
RHET_DEGREE_RE = re.compile(
    r"唯独|俨然|赫然|骤然|蓦地|倏地|悄然|习惯性地|不轻不重地|一眨不眨地|振振有词地|"
    r"严严实实|严丝合缝|结结实实|工工整整|规规矩矩"
)
# 6. Pure punctuation & enumeration geometry (zero content words)
PUNCT_STRUCT_RE = re.compile(
    r"——[^“”「」\n。！？]{10,}[。！]|"
    r"；(?:但|只是|可|而|另一|不过|反观)|"
    r"[\u4e00-\u9fff]{2,12}[，、][\u4e00-\u9fff]{2,14}[，、](?:外加|以及|再到)[\u4e00-\u9fff]{2,16}|"
    r"(?:第[一二三四]条|其一)[，、：:][^\n]{2,80}\n+\s*(?:第[二三四五]条|其二)[，、：:]"
)
# 7. Sandwich split-dialogue geometry (100% quote & comma geometry)
SANDWICH_DLG_RE = re.compile(r"[“「][^”」]+[”」][^“”「」\n]{2,65}[，,][“「][^”」]+[”」]")
# 8. Long pre-nominal numeral-classifier modifier pack (pure syntax)
MOD_PACK_RE = re.compile(r"一[件辆个只双条张份名座栋间套把盏块枚道声阵股][^\n，。！？“”「」]{5,18}的[\u4e00-\u9fff]{1,6}")

# --- Calibrated Layer 1A-1C & Layer 2 Constants (Fitted on 1,067 Multi-Genre Humans vs AI) ---
L1_PARAMS = {
    "lz77_win1500": {"dir": +1, "w": 2.6, "sub": "stealth", "mid": 0.928, "scale": 0.0225},
    "rep3_win1500": {"dir": -1, "w": 1.8, "sub": "stealth", "mid": 3.8375, "scale": 1.242},
    "human_fw_pk": {"dir": -1, "w": 2.6, "sub": "stealth", "mid": 2.1082, "scale": 1.147},
    "fw_diff_pk": {"dir": +1, "w": 2.2, "sub": "stealth", "mid": -0.3308, "scale": 1.9242},
    "choreo_glue_pk": {"dir": +1, "w": 2.6, "sub": "stealth", "mid": 0.377, "scale": 0.4147},
    "zhe_le_ratio": {"dir": +1, "w": 1.6, "sub": "unimodal", "mid": 0.549, "scale": 0.132},
    "lag1_ac": {"dir": -1, "w": 1.8, "sub": "unimodal", "mid": 0.0027, "scale": 0.0854},
    "para_lag1": {"dir": -1, "w": 1.6, "sub": "unimodal", "mid": -0.0589, "scale": 0.1434},
    "p_ss": {"dir": -1, "w": 1.2, "sub": "unimodal", "mid": 27.5975, "scale": 7.929},
    "que_dan_ratio": {"dir": +1, "w": 1.8, "sub": "unimodal", "mid": 0.6193, "scale": 0.3577},
    "comma_que_pk": {"dir": +1, "w": 1.2, "sub": "unimodal", "mid": 1.0048, "scale": 0.4563},
    "yi_abs_pk": {"dir": +1, "w": 1.2, "sub": "unimodal", "mid": 0.541, "scale": 0.3377},
    "body_micro_pk": {"dir": +1, "w": 2.5, "sub": "redflag", "mid": 0.9022, "scale": 0.9392},
    "ext_inanim_pk": {"dir": +1, "w": 2.5, "sub": "redflag", "mid": 0.0875, "scale": 0.25},
    "dlg_tag_cliche_pk": {"dir": +1, "w": 2.2, "sub": "redflag", "mid": 0.0875, "scale": 0.25},
    "para_end_freeze": {"dir": +1, "w": 2.2, "sub": "redflag", "mid": 6.8407, "scale": 6.0937},
    "written_adv_pk": {"dir": +1, "w": 1.6, "sub": "redflag", "mid": 2.2675, "scale": 0.715},
    "temp_contrast_cnt": {"dir": +1, "w": 2.0, "sub": "redflag", "mid": 0.0875, "scale": 0.25},
    "ono_dash_cnt": {"dir": +1, "w": 1.8, "sub": "redflag", "mid": 0.525, "scale": 0.975},
}

OVERSTEER_BANDS = {
    "para_lag1": {"low": -0.143, "high": 0.3075, "med": 0.0715},
    "zhe_le_ratio": {"low": 0.188, "high": 0.86, "med": 0.429},
}

L2_GLOBAL_MU = [3.6233, 0.7713, 3.3172, 8.3278, 0.6099, 23.5612, 25.8691, 17.9935]
L2_GLOBAL_SD = [0.4452, 0.1885, 3.5052, 6.1591, 0.6671, 7.2248, 15.9445, 11.8321]

L2_HUMAN_PEAKS = [
    {"name": "轻快短段日常型", "pi": 0.3042, "mu": [-0.5008, -0.4675, -0.375, -0.1155, -0.269, -0.4435, -0.3678, -0.2243], "sd": [0.6597, 0.5637, 0.6097, 0.7088, 0.8176, 0.5197, 0.6023, 0.6968]},
    {"name": "高频对话贴贴型", "pi": 0.2396, "mu": [-0.6801, 0.178, 1.0991, 1.0023, 0.6217, -0.7082, -0.5513, 1.0725], "sd": [0.6729, 0.7867, 1.0535, 1.2411, 1.2913, 0.6266, 0.6775, 0.9356]},
    {"name": "文学长句长段型", "pi": 0.2503, "mu": [0.8057, -0.4648, -0.5278, -0.5236, -0.1132, 1.1278, 1.1833, -0.3564], "sd": [0.8759, 0.7696, 0.581, 0.5388, 0.7883, 0.9343, 0.9536, 0.8245]},
    {"name": "沉稳中段叙事型", "pi": 0.2059, "mu": [0.5516, 1.0485, -0.0831, -0.3589, -0.1883, 0.1079, -0.2538, -0.4831], "sd": [0.8672, 1.1069, 0.8042, 0.5646, 0.7521, 0.7123, 0.6006, 0.7028]},
]

L2_AI_MU = [1.0355, -0.8672, -0.6642, -0.7717, -0.494, 0.6594, 0.8889, 0.2671]
L2_AI_SD = [0.9335, 0.7234, 0.4381, 0.5525, 0.6356, 0.7018, 1.3889, 1.1278]


def strip_frontmatter(raw: str) -> str:
    if "\n---\n" in raw[:1200]:
        head, rest = raw.split("\n---\n", 1)
        if any(k in head for k in ("作者：", "标签", "来源：", "字数：", "title:", "# ")):
            return rest.strip()
    lines = raw.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, min(30, len(lines))):
            if lines[i].strip() == "---":
                return "\n".join(lines[i + 1:]).strip()
    return raw.strip()


def lag1(seq: list[float]) -> float:
    if len(seq) < 4:
        return 0.0
    mu = statistics.mean(seq)
    num = sum((seq[i] - mu) * (seq[i + 1] - mu) for i in range(len(seq) - 1))
    den = sum((x - mu) ** 2 for x in seq)
    return (num / den) if den > 1e-9 else 0.0


def rep3_windowed(cjk_str: str, win: int = 1500) -> float:
    def seg_rep(s: str) -> float:
        if len(s) < 6:
            return 0.0
        seen = set()
        dup = 0
        tot = len(s) - 2
        for i in range(tot):
            g = s[i:i + 3]
            if g in seen:
                dup += 1
            else:
                seen.add(g)
        return dup * 100.0 / max(1, tot)

    if len(cjk_str) <= win:
        return seg_rep(cjk_str)
    nw = min(5, max(1, len(cjk_str) // win))
    step = max(1, (len(cjk_str) - win) // max(1, nw - 1)) if nw > 1 else 1
    return sum(seg_rep(cjk_str[k * step:k * step + win]) for k in range(nw)) / nw


def lz77_windowed(cjk_str: str, win: int = 1500) -> float:
    def seg_lz(s: str) -> float:
        n = len(s)
        if n < 20:
            return 0.9
        tok, i = 0, 0
        while i < n:
            best = 0
            start = max(0, i - 256)
            window = s[start:i]
            for l in range(2, min(16, n - i) + 1):
                if s[i:i + l] in window:
                    best = l
                else:
                    break
            tok += 1
            i += best if best >= 2 else 1
        return tok / n

    if len(cjk_str) <= win:
        return seg_lz(cjk_str)
    nw = min(5, max(1, len(cjk_str) // win))
    step = max(1, (len(cjk_str) - win) // max(1, nw - 1)) if nw > 1 else 1
    return sum(seg_lz(cjk_str[k * step:k * step + win]) for k in range(nw)) / nw


def log_diag_gauss(x: list[float], mu: list[float], sd: list[float]) -> float:
    return sum(-0.5 * math.log(2.0 * math.pi * s * s) - 0.5 * ((xi - m) / s) ** 2 for xi, m, s in zip(x, mu, sd))


def logsumexp(vals: list[float]) -> float:
    m = max(vals)
    return m + math.log(sum(math.exp(v - m) for v in vals))


def slice_atomic_chunks(paras: list[str]) -> list[tuple[int, int, str]]:
    chunks: list[tuple[int, int, str]] = []
    buf: list[str] = []
    p_start, cur_len = 1, 0
    for idx, p in enumerate(paras, 1):
        plen = len(p)
        if cur_len + plen > 320 and cur_len >= 210:
            chunks.append((p_start, idx - 1, "\n\n".join(buf)))
            buf, p_start, cur_len = [p], idx, plen
        else:
            if not buf:
                p_start = idx
            buf.append(p)
            cur_len += plen
    if buf:
        if chunks and cur_len < 130:
            ps, _, prev_txt = chunks[-1]
            chunks[-1] = (ps, len(paras), prev_txt + "\n\n" + "\n\n".join(buf))
        else:
            chunks.append((p_start, len(paras), "\n\n".join(buf)))
    return chunks


def analyze(path: pathlib.Path, genre: str = "lofter", min_human_pct: float = 80.0) -> dict:
    raw = path.read_text(encoding="utf-8", errors="replace")
    body = strip_frontmatter(raw)
    chars = CJK_RE.findall(body)
    n_cjk = len(chars)
    cjk_str = "".join(chars)
    per_k = 1000.0 / max(1, n_cjk)

    paras_all = [p.strip() for p in body.splitlines() if len(CJK_RE.findall(p)) >= 2]
    paras = [p for p in paras_all if not p.startswith("#")]
    if not paras:
        paras = paras_all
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

    # Dialogue ratio
    dlg_chars = sum(len(CJK_RE.findall(m)) for m in re.findall(r"[“「『]([^”」』\n]+)[”」』]", body))
    dialogue_ratio = dlg_chars * 100.0 / max(1, n_cjk)

    # Sentences & Clauses
    sents = [s.strip() for s in SENT_SPLIT_RE.split(body) if len(CJK_RE.findall(s)) >= 2]
    sent_lens = [len(CJK_RE.findall(s)) for s in sents]
    avg_sent = statistics.mean(sent_lens) if sent_lens else 0.0
    sent_lag1 = lag1(sent_lens)

    clauses = [c for c in re.split(r"[，,、；;。！？!?…—]+", body) if CJK_RE.search(c)]
    avg_clause = statistics.mean([len(CJK_RE.findall(c)) for c in clauses]) if clauses else 10.0

    short_idx = [i for i, l in enumerate(sent_lens[:-1]) if l <= 15]
    p_ss = (sum(1 for i in short_idx if sent_lens[i + 1] <= 15) * 100.0 / len(short_idx)) if short_idx else 30.0
    p_sl = (sum(1 for i in short_idx if sent_lens[i + 1] >= 28) * 100.0 / len(short_idx)) if short_idx else 25.0

    # Entropy & aspect
    lz77 = lz77_windowed(cjk_str)
    rep3w = rep3_windowed(cjk_str)
    zhe_cnt = body.count("着")
    le_cnt = body.count("了")
    zhe_le = zhe_cnt / max(1, le_cnt)

    particle_pk = len(PARTICLE_RE.findall(body)) * per_k
    oral_cnt = len(ORAL_VERB_RE.findall(body))

    # Red-flag hits with paragraph numbers
    freeze_paras = [idx for idx, p in enumerate(paras, 1) if len(CJK_RE.findall(p)) >= 12 and PARA_END_FREEZE_RE.search(p)]
    para_end_freeze = len(freeze_paras) * 100.0 / max(1, len(paras))
    body_micro_hits = [(idx, BODY_MICRO_RE.findall(p)) for idx, p in enumerate(paras, 1) if BODY_MICRO_RE.search(p)]
    body_micro_cnt = sum(len(h) for _, h in body_micro_hits)
    ono_hits = [(idx, ONO_DASH_RE.findall(p)) for idx, p in enumerate(paras, 1) if ONO_DASH_RE.search(p)]
    ono_cnt = sum(len(h) for _, h in ono_hits)
    inanim_hits = [(idx, EXT_INANIM_RE.findall(p)) for idx, p in enumerate(paras, 1) if EXT_INANIM_RE.search(p)]
    inanim_cnt = sum(len(h) for _, h in inanim_hits)
    dlg_tag_hits = [(idx, DLG_TAG_CLICHE_RE.findall(p)) for idx, p in enumerate(paras, 1) if DLG_TAG_CLICHE_RE.search(p)]
    dlg_tag_cnt = sum(len(h) for _, h in dlg_tag_hits)
    written_adv_hits = [(idx, WRITTEN_ADV_RE.findall(p)) for idx, p in enumerate(paras, 1) if WRITTEN_ADV_RE.search(p)]
    written_adv_cnt = sum(len(h) for _, h in written_adv_hits)

    temp_hits = []
    for idx, p in enumerate(paras, 1):
        for cw in COLD_WORDS:
            if cw in p:
                pos = p.find(cw)
                win = p[max(0, pos - 50):pos + 60]
                if any(hw in win for hw in HOT_WORDS):
                    temp_hits.append((idx, cw))
                    break

    # Second-order stealth metrics
    fw_seq = [ch for ch in chars if ch in FUNC_CHARS]
    h_fw = sum(1 for i in range(len(fw_seq) - 1) if (fw_seq[i], fw_seq[i + 1]) in HUMAN_FW_BIGRAMS)
    a_fw = sum(1 for i in range(len(fw_seq) - 1) if (fw_seq[i], fw_seq[i + 1]) in AI_FW_BIGRAMS)
    que_cnt = body.count("却")
    dan_cnt = body.count("但")
    que_dan_ratio = que_cnt / max(1, que_cnt + dan_cnt)

    choreo_hits = [(idx, CHOREO_RE.findall(p)) for idx, p in enumerate(paras, 1) if CHOREO_RE.search(p)]
    choreo_cnt = sum(len(h) for _, h in choreo_hits)
    comma_que_cnt = len(COMMA_QUE_RE.findall(body))
    yi_abs_cnt = len(YI_ABS_RE.findall(body))

    # Layer 1D Topic-Agnostic Discourse & Syntactic Geometry metrics
    anti_hits = [
        (idx, CORR_ANTITHESIS_RE.findall(p) + SURFACE_INNER_RE.findall(p))
        for idx, p in enumerate(paras, 1)
        if CORR_ANTITHESIS_RE.search(p) or SURFACE_INNER_RE.search(p)
    ]
    c_anti = sum(len(h) for _, h in anti_hits)
    tran_hits = [(idx, TRANSITION_CLICHE_RE.findall(p)) for idx, p in enumerate(paras, 1) if TRANSITION_CLICHE_RE.search(p)]
    c_tran = sum(len(h) for _, h in tran_hits)
    vocg_hits = [(idx, VOCAL_GAZE_RE.findall(p)) for idx, p in enumerate(paras, 1) if VOCAL_GAZE_RE.search(p)]
    c_vocg = sum(len(h) for _, h in vocg_hits)
    rhet_hits = [(idx, RHET_DEGREE_RE.findall(p)) for idx, p in enumerate(paras, 1) if RHET_DEGREE_RE.search(p)]
    c_rhet = sum(len(h) for _, h in rhet_hits)
    c_punc = len(PUNCT_STRUCT_RE.findall(body))
    sandwich_hits = [idx for idx, p in enumerate(paras, 1) if SANDWICH_DLG_RE.search(p)]
    c_sand = len(SANDWICH_DLG_RE.findall(body))
    mod_pack_hits = [(idx, MOD_PACK_RE.findall(p)) for idx, p in enumerate(paras, 1) if MOD_PACK_RE.search(p)]
    c_mpck = sum(len(h) for _, h in mod_pack_hits)

    metrics = {
        "lz77_win1500": round(lz77, 4),
        "rep3_win1500": round(rep3w, 2),
        "human_fw_pk": round(h_fw * per_k, 2),
        "ai_fw_pk": round(a_fw * per_k, 2),
        "fw_diff_pk": round((a_fw - h_fw) * per_k, 2),
        "choreo_glue_pk": round(choreo_cnt * per_k, 2),
        "zhe_le_ratio": round(zhe_le, 3),
        "lag1_ac": round(sent_lag1, 4),
        "para_lag1": round(para_lag1, 4),
        "p_ss": round(p_ss, 2),
        "que_dan_ratio": round(que_dan_ratio, 3),
        "comma_que_pk": round(comma_que_cnt * per_k, 2),
        "yi_abs_pk": round(yi_abs_cnt * per_k, 2),
        "body_micro_pk": round(body_micro_cnt * per_k, 2),
        "ext_inanim_pk": round(inanim_cnt * per_k, 2),
        "dlg_tag_cliche_pk": round(dlg_tag_cnt * per_k, 2),
        "para_end_freeze": round(para_end_freeze, 2),
        "written_adv_pk": round(written_adv_cnt * per_k, 2),
        "temp_contrast_cnt": len(temp_hits),
        "ono_dash_cnt": ono_cnt,
        # Layer 1D Topic-Agnostic Discourse metrics
        "antithesis_cnt": c_anti,
        "transition_cliche_cnt": c_tran,
        "vocal_gaze_pk": round(c_vocg * per_k, 2),
        "rhet_degree_pk": round(c_rhet * per_k, 2),
        "punct_struct_pk": round(c_punc * per_k, 2),
        "sandwich_dlg_pk": round(c_sand * per_k, 2),
        "mod_pack_pk": round(c_mpck * per_k, 2),
        "avg_clause": round(avg_clause, 2),
        # Layer 2 Style coordinates
        "avg_para": round(avg_para, 1),
        "para_cv": round(para_cv, 3),
        "pure_dlg_streak2_per100": round(pure_dlg_streak2, 2),
        "particle_pk": round(particle_pk, 2),
        "oral_verb_pk": round(oral_cnt * per_k, 2),
        "avg_sent": round(avg_sent, 1),
        "p_sl": round(p_sl, 2),
        "dialogue_ratio": round(dialogue_ratio, 1),
    }

    # --- Layer 1A-1C scoring ---
    def sub_score(sub_name: str | None) -> float:
        ks = [k for k, v in L1_PARAMS.items() if sub_name is None or v["sub"] == sub_name]
        zs, ws = 0.0, 0.0
        for k in ks:
            p = L1_PARAMS[k]
            z = p["dir"] * (metrics[k] - p["mid"]) / p["scale"]
            z = max(-0.4, min(3.0, z)) if p["sub"] == "redflag" else max(-2.5, min(2.5, z))
            zs += p["w"] * z
            ws += p["w"]
        return round(100.0 / (1.0 + math.exp(-2.6 * zs / ws)), 1)

    s_uni = sub_score("unimodal")
    s_red = sub_score("redflag")
    s_stl_raw = sub_score("stealth")
    s_l1 = sub_score(None)

    # Two-sided Over-Steering & Anti-Fragmentation checks
    oversteer_warnings = []
    ov_pen = 0.0
    if metrics["para_lag1"] > OVERSTEER_BANDS["para_lag1"]["high"]:
        ov_pen += min(25.0, (metrics["para_lag1"] - OVERSTEER_BANDS["para_lag1"]["high"]) * 110.0)
        oversteer_warnings.append(f"段长过度同向漂移 (para_lag1={metrics['para_lag1']:+.3f} > +0.307，疑似矫枉过正)")
    if metrics["zhe_le_ratio"] < OVERSTEER_BANDS["zhe_le_ratio"]["low"]:
        ov_pen += min(15.0, (OVERSTEER_BANDS["zhe_le_ratio"]["low"] - metrics["zhe_le_ratio"]) * 70.0)
        oversteer_warnings.append(f"着/了比过低 (zhe_le={metrics['zhe_le_ratio']:.3f} < 0.188，疑似强行删光'着')")
    if genre != "lightnovel" and avg_para < 22.0 and dialogue_ratio < 32.0:
        oversteer_warnings.append(f"段落切分过碎预警 (avg_para={avg_para:.1f}字 < 22字：建议把叙事碎句合回35-55字连贯自然段)")
    s_stl = round(min(100.0, s_stl_raw + 0.65 * ov_pen), 1)

    # --- Layer 1D Topic-Agnostic Discourse score ---
    z_disc = -1.55
    z_disc += 0.90 * (c_anti * per_k / 0.30)
    z_disc += 0.85 * (c_tran * per_k / 0.25)
    z_disc += 0.65 * max(0.0, (c_vocg * per_k - 0.15) / 0.35)
    z_disc += 0.65 * max(0.0, (c_rhet * per_k - 0.18) / 0.38)
    z_disc += 0.50 * max(0.0, (c_punc * per_k - 0.65) / 0.65)
    z_disc += 0.45 * max(0.0, (c_sand * per_k - 1.15) / 0.90)
    z_disc += 0.35 * max(0.0, (c_mpck * per_k - 0.85) / 0.80)
    z_disc += 0.45 * max(0.0, (avg_clause - 11.00) / 1.10)
    s_disc = round(100.0 / (1.0 + math.exp(-z_disc)), 1)

    # --- Layer 2 Multi-Peak Human Style Contrastive LLR ---
    l2_raw = [
        math.log1p(min(400.0, max(0.0, metrics["avg_para"]))),
        metrics["para_cv"],
        metrics["pure_dlg_streak2_per100"],
        metrics["particle_pk"],
        metrics["oral_verb_pk"],
        metrics["avg_sent"],
        metrics["p_sl"],
        metrics["dialogue_ratio"],
    ]
    x_std = [(l2_raw[j] - L2_GLOBAL_MU[j]) / L2_GLOBAL_SD[j] for j in range(len(l2_raw))]
    peak_lps = [
        (pk["name"], math.log(pk["pi"]) + log_diag_gauss(x_std, pk["mu"], pk["sd"]))
        for pk in L2_HUMAN_PEAKS
    ]
    nearest_peak = max(peak_lps, key=lambda t: t[1])[0]
    lp_human = logsumexp([lp for _, lp in peak_lps])
    lp_ai = log_diag_gauss(x_std, L2_AI_MU, L2_AI_SD)
    style_llr = round(lp_human - lp_ai, 3)
    s_l2 = round(100.0 / (1.0 + math.exp(0.65 * style_llr)), 1)

    base_v4 = 0.72 * s_l1 + 0.28 * s_l2
    overall_v4_compat = round(min(100.0, max(base_v4, 0.75 * s_stl + 0.25 * base_v4)), 1)

    # --- Layer 3 Topic-Agnostic Atomic ~280-Char Chunk Scanner ---
    macro_prior = max(-0.55, min(0.95, 0.45 * (s_stl - 42.0) / 24.0))
    chunks = slice_atomic_chunks(paras)
    tot_chunk_len = sum(len(c) for _, _, c in chunks)
    hum_chunk_len = 0
    suspect_chunks = []

    for c_idx, (ps, pe, s) in enumerate(chunks, 1):
        ccjk = max(len(CJK_RE.findall(s)), 1)
        cpk = 1000.0 / ccjk

        m_anti = CORR_ANTITHESIS_RE.findall(s) + SURFACE_INNER_RE.findall(s)
        m_tran = TRANSITION_CLICHE_RE.findall(s)
        m_vocg = VOCAL_GAZE_RE.findall(s)
        m_rhet = RHET_DEGREE_RE.findall(s)
        cp = len(PUNCT_STRUCT_RE.findall(s))
        cs = len(SANDWICH_DLG_RE.findall(s))
        cm = len(MOD_PACK_RE.findall(s))

        m_bmic = BODY_MICRO_RE.findall(s)
        cinan = len(EXT_INANIM_RE.findall(s))
        cdtag = len(DLG_TAG_CLICHE_RE.findall(s))
        cchor = len(CHOREO_RE.findall(s))
        cyiab = len(YI_ABS_RE.findall(s))

        c_clauses = [c for c in re.split(r"[，,、；;。！？!?…—]+", s) if CJK_RE.search(c)]
        c_avg_cl = statistics.mean([len(CJK_RE.findall(c)) for c in c_clauses]) if c_clauses else 10.0

        c_chars = CJK_RE.findall(s)
        c_fw = [ch for ch in c_chars if ch in FUNC_CHARS]
        ch_fw = sum(1 for i in range(len(c_fw) - 1) if (c_fw[i], c_fw[i + 1]) in HUMAN_FW_BIGRAMS) * cpk
        ca_fw = sum(1 for i in range(len(c_fw) - 1) if (c_fw[i], c_fw[i + 1]) in AI_FW_BIGRAMS) * cpk

        q_chars = sum(len(m) for m in re.findall(r"[“「『]([^”」』\n]+)[”」』]", s))
        q_ratio = q_chars / max(len(s), 1)
        modals = len(re.findall(r"[啊呀呢吧嘛哦啦欸诶呗哈哇～~]", s)) * cpk

        zc = -1.70 + macro_prior
        zc += 0.95 * (len(m_anti) * cpk / 3.2)
        zc += 0.85 * (len(m_tran) * cpk / 3.2)
        zc += 0.75 * (cinan * cpk / 3.2)
        zc += 0.62 * (len(m_vocg) * cpk / 3.2)
        zc += 0.55 * (len(m_bmic) * cpk / 3.2)
        zc += 0.50 * (cdtag * cpk / 3.2)
        zc += 0.52 * (len(m_rhet) * cpk / 3.2)
        zc += 0.52 * (cp * cpk / 3.2)
        zc += 0.42 * (cchor * cpk / 3.2)
        zc += 0.35 * (cyiab * cpk / 3.2)
        zc += 0.42 * max(0.0, (cs * cpk - 1.4) / 2.2)
        zc += 0.38 * max(0.0, (cm * cpk - 3.4) / 3.0)
        zc += 0.45 * max(0.0, (c_avg_cl - 11.2) / 1.8)
        zc += 0.30 * max(0.0, (ca_fw - ch_fw - 0.4) / 2.4)

        if genre in ("lofter", "lightnovel"):
            if q_ratio < 0.08 and modals < 2.0 and c_avg_cl >= 11.0:
                zc += 0.48
            elif q_ratio >= 0.26 and modals >= 7.0:
                zc -= 0.32

        pr = round(1.0 / (1.0 + math.exp(-zc)), 4)
        if pr < 0.50:
            hum_chunk_len += len(s)
        else:
            triggers = []
            if m_anti:
                triggers.append(f"二元反差骨架{m_anti[:2]}")
            if m_tran:
                triggers.append(f"转场套话{m_tran[:2]}")
            if m_vocg:
                triggers.append(f"声学/视线编舞{m_vocg[:2]}")
            if m_bmic:
                triggers.append(f"微距体态{m_bmic[:2]}")
            if m_rhet:
                triggers.append(f"书面关联修饰{m_rhet[:2]}")
            if cp:
                triggers.append(f"破折号/分号/列表结构({cp})")
            if cs >= 2:
                triggers.append(f"夹心对话结构({cs})")
            if cm >= 2:
                triggers.append(f"长定语名词包({cm})")
            if c_avg_cl >= 12.0:
                triggers.append(f"分句偏满(均{c_avg_cl:.1f}字)")
            if not triggers:
                triggers.append("整体高熵/书面虚词骨架")
            preview = s.splitlines()[0][:28]
            suspect_chunks.append({
                "chunk_id": c_idx,
                "para_range": f"P{ps}-P{pe}",
                "chars": len(s),
                "aigc_risk": pr,
                "triggers": triggers,
                "preview": preview,
            })

    est_human_pct = round(100.0 * hum_chunk_len / max(tot_chunk_len, 1), 1)
    chunk_ai_pct = round(100.0 - est_human_pct, 1)

    overall_v5 = round(min(100.0, max(
        0.52 * overall_v4_compat + 0.28 * s_disc + 0.20 * chunk_ai_pct,
        0.68 * s_stl + 0.32 * s_disc,
        chunk_ai_pct * 1.15 if n_cjk >= 1200 else 0.0,
    )), 1)

    scores = {
        "overall_v5": overall_v5,
        "overall_v4": overall_v4_compat,
        "est_human_pct": est_human_pct,
        "layer1_total": s_l1,
        "layer1_unimodal": s_uni,
        "layer1_redflag": s_red,
        "layer1_stealth": s_stl,
        "layer1_discourse": s_disc,
        "oversteer_penalty": round(ov_pen, 1),
        "layer2_style_risk": s_l2,
        "layer2_style_llr": style_llr,
        "nearest_human_peak": nearest_peak,
    }

    # --- Calibrated Topic-Agnostic V5 Gate Verdict ---
    fails = []
    if overall_v5 >= 54.5:
        fails.append(f"V5 综合 AI 风险分偏高 ({overall_v5} >= 54.5)")
    if n_cjk >= 1200 and est_human_pct < min_human_pct:
        fails.append(f"原子块预估人工特征占比未达标 ({est_human_pct}% < {min_human_pct}%，共 {len(suspect_chunks)}/{len(chunks)} 块疑似 AI)")
    if s_red >= 68.0:
        fails.append(f"零膨胀红旗层超标 ({s_red} >= 68.0)")
    if s_stl >= 70.0:
        fails.append(f"二阶隐蔽特征层超标 ({s_stl} >= 70.0：LZ77={metrics['lz77_win1500']} / 人骨={metrics['human_fw_pk']}/k / 胶水={metrics['choreo_glue_pk']}/k)")
    if len(temp_hits) >= 2:
        fails.append(f"多次命中50字冷热温差共现 ({len(temp_hits)}处)")
    if ono_cnt >= 2 and overall_v5 >= 30.0:
        fails.append(f"多次命中禁区拟声破折号/引号拟声 ({ono_cnt}处)")

    # Actionable topic-agnostic prescriptions
    tips = []
    if c_anti > 0:
        tips.append(f"删改二元否定/表里反差语法骨架 ({c_anti}处)：避免'不是…而是…/与其…不如…/非但没…反倒…/嘴上…身体却…'")
    if c_tran > 0:
        tips.append(f"删改高频跨题材转场套话 ({c_tran}处)：避免'合上…隔绝了/安静得只能听见/几不可察地/纹丝不动/停顿了两秒'")
    if metrics["vocal_gaze_pk"] >= 0.4:
        tips.append(f"压降声学零件与视线微动作编舞 ({c_vocg}处，{metrics['vocal_gaze_pk']}/k，人类基线=0.10)：少写'声线/尾音/气音/垂下眼帘/移开视线'")
    if metrics["rhet_degree_pk"] >= 0.6:
        tips.append(f"压降书面修饰与工整AABB词 ({c_rhet}处，{metrics['rhet_degree_pk']}/k，人类基线=0.15)：减少'俨然/赫然/蓦地/一眨不眨地/严丝合缝/规规矩矩'")
    if metrics["sandwich_dlg_pk"] >= 1.3:
        tips.append(f"减少三明治夹心对话几何结构 ({c_sand}处，{metrics['sandwich_dlg_pk']}/k，人类中位数=0.0)：改用'动作：“完整台词。”'与独立纯引号对白交替，保持连贯段落勿拆碎句子")
    if metrics["mod_pack_pk"] >= 1.2:
        tips.append(f"拆掉前置长定语名词包 ({c_mpck}处，{metrics['mod_pack_pk']}/k，人类基线=0.50)：避免同段堆叠'一[量词]+[长修饰语]+的+[名词]'")
    if metrics["choreo_glue_pk"] >= 0.5:
        tips.append(f"删改舞台胶水连接词 ({choreo_cnt}处，{metrics['choreo_glue_pk']}/k，人类中位数=0.0)：砍掉'顺手/顺势/紧接着/下一秒/顿了顿'")
    if metrics["human_fw_pk"] < 1.8:
        tips.append(f"补回人类口语虚词转折骨 (当前 {metrics['human_fw_pk']}/k，人类中位数=3.1)：多用'但…不… / 不…但… / 不过'替代书面'却…地…'")
    if metrics["lz77_win1500"] >= 0.935:
        tips.append(f"表层词汇熵偏高 (LZ77={metrics['lz77_win1500']}，人类中位数=0.910)：减少书面同义替换，允许日常动词与人名自然复现")
    for sc_item in suspect_chunks[:5]:
        tips.append(f"定点修补疑似块 Chunk#{sc_item['chunk_id']} ({sc_item['para_range']}, 风险={sc_item['aigc_risk']:.2f}, 开头“{sc_item['preview']}…”) -> {', '.join(sc_item['triggers'])}")
    tips.extend(oversteer_warnings)

    return {
        "file": str(path),
        "genre": genre,
        "cjk": n_cjk,
        "paragraphs": len(paras),
        "sentences": len(sents),
        "passed": len(fails) == 0,
        "scores": scores,
        "chunk_audit": {
            "total_chunks": len(chunks),
            "suspect_count": len(suspect_chunks),
            "est_human_pct": est_human_pct,
            "min_human_pct": min_human_pct,
            "suspect_chunks": suspect_chunks,
        },
        "fails": fails,
        "tips": tips,
        "metrics": metrics,
        "violations": {
            "antithesis": anti_hits[:10],
            "transition_cliche": tran_hits[:10],
            "vocal_gaze": vocg_hits[:10],
            "rhet_degree": rhet_hits[:10],
            "sandwich_dlg_paras": sandwich_hits[:12],
            "mod_pack": mod_pack_hits[:10],
            "choreo_glue": choreo_hits[:10],
            "body_micro": body_micro_hits[:10],
            "ext_inanim": inanim_hits[:10],
            "dlg_tag_cliche": dlg_tag_hits[:10],
            "temp_contrast": temp_hits[:10],
            "ono_dash": ono_hits[:10],
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Chinese Fiction Anti-AI Static Gate V5 (Zero-LLM, Topic-Agnostic)")
    ap.add_argument("file", help="Path to draft (.md/.txt)")
    ap.add_argument("--genre", default="lofter", choices=["lofter", "lightnovel", "qidian", "classics"])
    ap.add_argument("--min-human-pct", type=float, default=80.0, help="Minimum required atomic-chunk human percentage (default: 80.0)")
    ap.add_argument("--json", action="store_true", help="Output raw JSON")
    args = ap.parse_args()

    res = analyze(pathlib.Path(args.file), genre=args.genre, min_human_pct=args.min_human_pct)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    sc = res["scores"]
    ca = res["chunk_audit"]
    m = res["metrics"]
    status = "PASS ✅" if res["passed"] else "FAIL ❌"
    print(f"=== Static Gate V5 [{status}] | {pathlib.Path(res['file']).name} ({res['cjk']} CJK, {res['paragraphs']} paras) ===")
    print(
        f"Overall V5: {sc['overall_v5']}/100 | Est Human%: {sc['est_human_pct']}% ({ca['total_chunks'] - ca['suspect_count']}/{ca['total_chunks']} green chunks) | "
        f"L1-Discourse: {sc['layer1_discourse']} | L1-Stealth: {sc['layer1_stealth']} | L1-RedFlag: {sc['layer1_redflag']} | "
        f"L2-Style: {sc['layer2_style_risk']} (LLR={sc['layer2_style_llr']:+.2f}, 归属峰={sc['nearest_human_peak']})"
    )
    print(
        f"Key Discourse: 二元反差={m['antithesis_cnt']} | 转场套话={m['transition_cliche_cnt']} | "
        f"声学视线={m['vocal_gaze_pk']}/k (H=0.10) | 书面修饰={m['rhet_degree_pk']}/k (H=0.15) | "
        f"夹心对话={m['sandwich_dlg_pk']}/k (H=0.0) | 长定语包={m['mod_pack_pk']}/k | 分句均长={m['avg_clause']}字 (H=9.9)"
    )
    print(
        f"Key Stealth  : LZ77={m['lz77_win1500']} (H=0.91) | 人骨={m['human_fw_pk']}/k (H=3.1) | AI骨={m['ai_fw_pk']}/k | "
        f"却/(却+但)={m['que_dan_ratio']:.2f} | zhe/le={m['zhe_le_ratio']:.2f} | avg_para={m['avg_para']}字"
    )
    if ca["suspect_chunks"]:
        print("\n[Suspect ~280-Char Atomic Chunks (Risk >= 0.50)]")
        for c in ca["suspect_chunks"]:
            print(f"  ! Chunk #{c['chunk_id']:02d} ({c['para_range']}, {c['chars']}ch) | AIGC_Risk={c['aigc_risk']:.4f} | {', '.join(c['triggers'])} | “{c['preview']}…”")
    if res["fails"]:
        print("\n[Gate Fails]")
        for f in res["fails"]:
            print(f"  - {f}")
    if res["tips"]:
        print("\n[Actionable Prescriptions]")
        for t in res["tips"]:
            print(f"  * {t}")


if __name__ == "__main__":
    main()
