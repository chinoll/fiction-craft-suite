#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
情节安排分析 Skill（narrative-plot-audit）多轮评测验证脚本
计算：
1. Accuracy（准确率）、Precision（精确率，AI 为正类）、Recall（召回率）、F1（逐轮 + 多数投票）
2. 多次独立评分一致性：成对一致率、全票一致率、Fleiss' Kappa（整体判定 + 6 个情节维度各自一致性）
3. ai_plot_score 跨轮平均绝对偏差（MAD）与标准差
4. 支持分别汇报“全量样本”与“剔除野生疑似AI混血样本后”的严格指标
"""

import argparse
import itertools
import json
import math
import statistics
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

DIMS_V2 = [
    "sensory_and_pacing_slack",
    "story_graph_causality",
    "subplot_and_prop_lifecycle",
    "emotional_budget_and_ambiguity",
    "interiority_vs_theme_exposition",
    "ending_trajectory_and_residue",
]

DIMS_V1 = [
    "opening_cut",
    "scene_gap_tolerance",
    "conflict_and_reversal",
    "emotional_budget_pacing",
    "subtext_vs_exposition",
    "ending_and_risk_voice",
]

DIMS = DIMS_V2[:]


def fleiss_kappa(ratings_per_item: List[List[str]], categories: List[str]) -> float:
    """计算 N 个样本、k 轮独立评委在给定类别集上的 Fleiss' Kappa"""
    n_items = len(ratings_per_item)
    if n_items == 0:
        return 0.0
    k = len(ratings_per_item[0])
    if k < 2:
        return 1.0
    cat_idx = {c: i for i, c in enumerate(categories)}
    total_ratings = n_items * k
    col_sums = [0] * len(categories)
    p_i_sum = 0.0
    for item_ratings in ratings_per_item:
        counts = [0] * len(categories)
        for r in item_ratings:
            if r in cat_idx:
                counts[cat_idx[r]] += 1
        for j, c in enumerate(counts):
            col_sums[j] += c
        p_i = (sum(c * c for c in counts) - k) / (k * (k - 1))
        p_i_sum += p_i
    p_bar = p_i_sum / n_items
    p_e = sum((cs / total_ratings) ** 2 for cs in col_sums)
    if abs(1.0 - p_e) < 1e-9:
        return 1.0 if abs(p_bar - 1.0) < 1e-9 else 0.0
    return (p_bar - p_e) / (1.0 - p_e)


def agreement_stats(ratings_per_item: List[List[str]]) -> Tuple[float, float]:
    """返回 (成对一致率%, 全票一致率%)"""
    if not ratings_per_item:
        return 0.0, 0.0
    unanimous = sum(1 for rs in ratings_per_item if len(set(rs)) == 1) / len(ratings_per_item) * 100
    pair_hits = 0
    pair_total = 0
    for rs in ratings_per_item:
        for a, b in itertools.combinations(rs, 2):
            pair_total += 1
            if a == b:
                pair_hits += 1
    pairwise = (pair_hits / pair_total * 100) if pair_total else 0.0
    return round(pairwise, 1), round(unanimous, 1)


def binary_metrics(y_true: List[str], y_pred: List[str], pos_label: str = "ai") -> Dict[str, float]:
    tp = sum(1 for t, p in zip(y_true, y_pred) if t == pos_label and p == pos_label)
    fp = sum(1 for t, p in zip(y_true, y_pred) if t != pos_label and p == pos_label)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t == pos_label and p != pos_label)
    tn = sum(1 for t, p in zip(y_true, y_pred) if t != pos_label and p != pos_label)
    n = len(y_true)
    acc = (tp + tn) / n if n else 0.0
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return {
        "n": n, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "acc": round(acc * 100, 1),
        "prec": round(prec * 100, 1),
        "rec": round(rec * 100, 1),
        "f1": round(f1 * 100, 1),
    }


def compute_score_from_dims(ev: Dict) -> float:
    a_cnt = sum(1 for d in DIMS if ev[d]["label"] == "A")
    m_cnt = sum(1 for d in DIMS if ev[d]["label"] == "M")
    return round((a_cnt * 2 + m_cnt) / 12.0 * 100.0, 1)


def main():
    parser = argparse.ArgumentParser(description="评估 narrative-plot-audit Skill 的准确率、精确率与多轮一致性")
    parser.add_argument("--truth", required=True, help="ground_truth.json 路径")
    parser.add_argument("--runs", nargs="+", required=True, help="多轮独立审计输出的 JSON 文件列表")
    parser.add_argument("--out", default="", help="输出 Markdown 评估报告路径")
    args = parser.parse_args()

    truth_data = json.loads(Path(args.truth).read_text(encoding="utf-8"))
    truth_map = {item["doc_id"]: item for item in truth_data["docs"]}
    doc_ids = sorted(truth_map.keys())

    runs = []
    global DIMS
    for rp in args.runs:
        data = json.loads(Path(rp).read_text(encoding="utf-8"))
        ev_map = {e["doc_id"]: e for e in data["evaluations"]}
        sample_ev = next(iter(ev_map.values()))
        if "sensory_and_pacing_slack" in sample_ev:
            DIMS = DIMS_V2[:]
        elif "opening_cut" in sample_ev:
            DIMS = DIMS_V1[:]
        # 重新校验 ai_plot_score 避免心算误差
        for doc_id, e in ev_map.items():
            e["recalc_score"] = compute_score_from_dims(e)
        runs.append((Path(rp).stem, ev_map))

    lines = ["# 情节安排分析 Skill（narrative-plot-audit）实证评测报告\n"]
    lines.append(f"- **测试样本数**：{len(doc_ids)} 篇完全匿名文档（含 LOFTER 真人百合同人 + AI 裸测 + AI 强约束去味）")
    lines.append(f"- **独立评分轮次**：{len(runs)} 轮完全隔离上下文的独立 Agent 运行（{', '.join(r[0] for r in runs)}）\n")

    # 1. 分类性能（全量 vs 剔除野生疑似AI混血样本）
    def eval_subset(subset_ids: List[str], title: str):
        lines.append(f"## {title}（N = {len(subset_ids)}）\n")
        lines.append("| 评分轮次 | 准确率 (Accuracy) | AI 识别精确率 (Precision) | AI 召回率 (Recall) | F1 | 混淆矩阵 (TP/FP/FN/TN) |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: |")
        y_true = [truth_map[d]["true_label"] for d in subset_ids]
        for rname, emap in runs:
            y_pred = [emap[d]["predicted_source"] for d in subset_ids]
            m = binary_metrics(y_true, y_pred, pos_label="ai")
            lines.append(
                f"| `{rname}` | **{m['acc']}%** | **{m['prec']}%** | **{m['rec']}%** | **{m['f1']}%** | "
                f"{m['tp']} / {m['fp']} / {m['fn']} / {m['tn']} |"
            )
        # 多数投票
        maj_pred = []
        for d in subset_ids:
            votes = [emap[d]["predicted_source"] for _, emap in runs]
            maj_pred.append(Counter(votes).most_common(1)[0][0])
        mm = binary_metrics(y_true, maj_pred, pos_label="ai")
        lines.append(
            f"| **多数投票 ({len(runs)} 轮融合)** | **{mm['acc']}%** | **{mm['prec']}%** | **{mm['rec']}%** | **{mm['f1']}%** | "
            f"{mm['tp']} / {mm['fp']} / {mm['fn']} / {mm['tn']} |\n"
        )

    eval_subset(doc_ids, "一、全量样本人机分类指标（含野生疑似 AI 润色 LOFTER 样本）")
    clean_ids = [d for d in doc_ids if not truth_map[d].get("wild_suspected_ai", False)]
    if len(clean_ids) < len(doc_ids):
        eval_subset(clean_ids, "二、纯净标签子集指标（剔除作者自嘲“yunoseek生成”且指标异常的《蚀光》）")

    # 2. 多轮评分一致性
    lines.append("## 三、多次独立评分一致性（Inter-Run Consistency）\n")
    lines.append("| 评估项目 | 成对一致率 (Pairwise) | 全票一致率 (3/3) | Fleiss' Kappa | 一致性等级 |")
    lines.append("| :--- | :---: | :---: | :---: | :---: |")

    def kappa_level(k: float) -> str:
        if k >= 0.81:
            return "极高一致 (Almost Perfect)"
        if k >= 0.61:
            return "高度一致 (Substantial)"
        if k >= 0.41:
            return "中等一致 (Moderate)"
        if k >= 0.21:
            return "一般一致 (Fair)"
        return "偏低 (Slight/Poor)"

    pred_matrix = [[emap[d]["predicted_source"] for _, emap in runs] for d in doc_ids]
    pw, un = agreement_stats(pred_matrix)
    kp = round(fleiss_kappa(pred_matrix, ["human", "ai"]), 3)
    lines.append(f"| **最终人机归属判定 (`predicted_source`)** | **{pw}%** | **{un}%** | **{kp}** | {kappa_level(kp)} |")

    for dim in DIMS:
        dm = [[emap[d][dim]["label"] for _, emap in runs] for d in doc_ids]
        dpw, dun = agreement_stats(dm)
        dkp = round(fleiss_kappa(dm, ["H", "M", "A"]), 3)
        lines.append(f"| 维度 `{dim}` (H/M/A) | {dpw}% | {dun}% | **{dkp}** | {kappa_level(dkp)} |")

    # 分数稳定性
    score_stds = []
    score_mads = []
    for d in doc_ids:
        sc = [emap[d]["recalc_score"] for _, emap in runs]
        score_stds.append(statistics.stdev(sc) if len(sc) > 1 else 0.0)
        mean_sc = statistics.mean(sc)
        score_mads.append(statistics.mean(abs(x - mean_sc) for x in sc))
    lines.append(
        f"\n- **情节 AI 指数（0–100）跨轮稳定性**：平均绝对偏差 MAD = **{round(statistics.mean(score_mads), 2)} 分**，平均标准差 SD = **{round(statistics.mean(score_stds), 2)} 分**。\n"
    )

    # 3. 逐篇详情与分歧诊断
    lines.append("## 四、逐篇 3 轮评分与错判/分歧明细\n")
    lines.append("| 匿名ID | 真实来源与类型 | 3轮判定 | 3轮情节AI分 | 6维多数票(开/留/冲/情/潜/尾) | 是否命中 |")
    lines.append("| :--- | :--- | :---: | :---: | :---: | :---: |")
    for d in doc_ids:
        info = truth_map[d]
        preds = [emap[d]["predicted_source"] for _, emap in runs]
        scores = [emap[d]["recalc_score"] for _, emap in runs]
        maj = Counter(preds).most_common(1)[0][0]
        dim_str = "/".join(
            Counter(emap[d][dim]["label"] for _, emap in runs).most_common(1)[0][0]
            for dim in DIMS
        )
        ok = "✅" if maj == info["true_label"] else ("⚠️野生异常" if info.get("wild_suspected_ai") else "❌")
        lines.append(
            f"| `{d}` | `{info['orig_file']}` ({info['category']}) | {' / '.join(preds)} | "
            f"{' / '.join(str(s) for s in scores)} | `{dim_str}` | {ok} |"
        )

    md = "\n".join(lines) + "\n"
    print(md)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"\n[已保存 Skill 评测报告] {args.out}")


if __name__ == "__main__":
    main()
