#!/usr/bin/env python3
r"""
Unified Zero-LLM 4-Pillar Gate Preprocessor & Clinical Aggregator (`four_pillar_gate.py`).

Connects all 4 strictly orthogonal, empirically calibrated detectors in `fiction-craft-suite`:
  - Pillar 1 (Surface, Stealth & Chunk Gate): `static_gate_v5.py` (1,070 Human vs 81 AI + 23 Chunk Anchors, Bare AUROC=0.985, Stealth AUROC=0.980)
  - Pillar 2 (Beat Effective Information)   : `score_info_beat_v2.py` (50 Human vs 30 AI, 3-run Fleiss' Kappa=0.830)
  - Pillar 3 (Scene-Block Description Craft): `score_desc_craft_v2.py` (20 Novels, AUROC=0.885, 0% Human OVER_STAGED)
  - Pillar 4 (Whole-Story Plot Tension V2)  : `score_plot_tension_v2.py` (140 Real Works, Scheme A 0-100 Mapping)

Subcommands:
  1) `prep <draft.md> --work-dir <neutral_dir> [--genre lofter]`
     - Runs Pillar 1 (`static_gate_v5`) immediately;
     - Writes 100% verbatim `[S001]..[SNNN]` numbered prose to `<work_dir>/doc.txt`;
     - Prints exact paths for the 3 isolated blind `self` subagents (`info_beats.json`, `desc_craft.json`, `plot_tension.json`).
  2) `report <draft.md> --work-dir <neutral_dir> [--genre lofter] [--mode peak|neutral] [--json]`
     - Deterministically validates and scores all 4 pillars;
     - Outputs overall 4-pillar gate status (`PASS / FAIL`) and merged surgical rewrite prescriptions.

100% Python stdlib only. Zero LLM / network calls.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any

THIS_DIR = pathlib.Path(__file__).resolve().parent
SUITE_SKILLS = THIS_DIR.parent.parent
DIAG_SCRIPTS = SUITE_SKILLS / "fiction-paragraph-diagnose" / "scripts"
DIAG_REFS = SUITE_SKILLS / "fiction-paragraph-diagnose" / "references"
PLOT_SCRIPTS = SUITE_SKILLS / "narrative-plot-audit" / "scripts"
PLOT_REFS = SUITE_SKILLS / "narrative-plot-audit" / "references"

for p in (THIS_DIR, DIAG_SCRIPTS, PLOT_SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import static_gate_v5  # type: ignore
import score_info_beat_v2  # type: ignore
import score_desc_craft_v2  # type: ignore
import score_plot_tension_v2  # type: ignore


def cmd_prep(draft: pathlib.Path, work_dir: pathlib.Path, genre: str) -> int:
    work_dir.mkdir(parents=True, exist_ok=True)
    raw = draft.read_text(encoding="utf-8")
    numbered, n_sents = score_info_beat_v2.number_prose_sentences(raw)
    doc_txt = work_dir / "doc.txt"
    doc_txt.write_text(numbered, encoding="utf-8")

    p1 = static_gate_v5.analyze(draft, genre)
    (work_dir / "pillar1_static.json").write_text(json.dumps(p1, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"=== [Pillar 1 · Static Gate V5] PASS={p1['passed']} | overall_v5={p1['scores']['overall_v5']} | "
          f"est_human={p1['scores']['est_human_pct']}% (discourse={p1['scores']['layer1_discourse']}, "
          f"stealth={p1['scores']['layer1_stealth']}, peak={p1['scores']['nearest_human_peak']}) ===")
    for f in p1["fails"]:
        print("  [FAIL]", f)
    for t in p1["tips"]:
        print("  [TIP ]", t)

    print(f"\n=== Prepared Verbatim Numbered Prose: {doc_txt} ({n_sents} sentences) ===")
    print("Dispatch 3 isolated blank-context `self` subagents in parallel (shared glossary: "
          f"{DIAG_REFS / 'annotation_glossary.md'}):")
    print(f"  1) Pillar 2 (Info Beat V2)  : prompt={DIAG_REFS / 'info_beat_annotator_v2.md'} -> out={work_dir / 'info_beats.json'}")
    print(f"  2) Pillar 3 (Desc Craft V2) : prompt={DIAG_REFS / 'desc_craft_annotator_v2.md'} -> out={work_dir / 'desc_craft.json'}")
    print(f"  3) Pillar 4 (Plot Tension)  : prompt={PLOT_REFS / 'plot_tension_annotator_v2.md'} (read lines 1-400 & 401-753) -> out={work_dir / 'plot_tension.json'}")
    return 0


def cmd_report(draft: pathlib.Path, work_dir: pathlib.Path, genre: str, mode: str, as_json: bool) -> int:
    p1 = static_gate_v5.analyze(draft, genre)
    doc_txt = work_dir / "doc.txt"
    if not doc_txt.exists():
        numbered, _ = score_info_beat_v2.number_prose_sentences(draft.read_text(encoding="utf-8"))
        doc_txt.write_text(numbered, encoding="utf-8")
    sents = score_info_beat_v2.parse_numbered_sents(doc_txt.read_text(encoding="utf-8"))

    p2: dict[str, Any] | None = None
    p3: dict[str, Any] | None = None
    p4: dict[str, Any] | None = None

    f_info = work_dir / "info_beats.json"
    if f_info.exists():
        p2 = score_info_beat_v2.score_info_beats(sents, json.loads(f_info.read_text(encoding="utf-8")))

    f_craft = work_dir / "desc_craft.json"
    if f_craft.exists():
        p3 = score_desc_craft_v2.score_desc_craft(sents, json.loads(f_craft.read_text(encoding="utf-8")))

    f_tens = work_dir / "plot_tension.json"
    if f_tens.exists():
        p4_raw = score_plot_tension_v2.validate_and_score_scheme_a(
            json.loads(f_tens.read_text(encoding="utf-8")), strict=False
        )
        p4_fails = list(p4_raw["errors"])
        p4_rx = []
        verdict = p4_raw["primary_verdict"]
        if verdict == "PSEUDO_TENSION":
            p4_fails.append(f"命中伪张力病灶 {p4_raw['tier_code']} (得分={p4_raw['tension_score']})：{p4_raw['note']}")
            pid = p4_raw.get("pathology_id")
            if pid == "L1":
                p4_rx.append("重构因果链(破除 L1)：砍掉连环无害物理小意外升温传送带与早已备妥妥协方案的预制假博弈；要么补入真实失控筹码与认知盲区冲上 P1-P3 正峰，要么撤掉伪摩擦诚实写平顺日常。")
            elif pid == "L2":
                p4_rx.append("重构因果链(破除 L2)：打破 1:1 镜像对称摊牌或 50:50 假问罪真互吹，引入单向认知错位、未结清的刺痛代价或主导权 180° 倒转。")
            elif pid == "L3":
                p4_rx.append("重构因果链(破除 L3)：禁止数句质疑全场秒折服、未经铺垫话术令对手自爆或零代价脱险；中段必须让主角原计划失效或核心底牌被剥夺，付出实质代价后非线性破局。")
            else:
                p4_rx.append("重构因果链(破除 L4)：禁止靠偷听独白自动招供、外部载体自动泄底或单轮说教秒解核心冲突；让分歧产生实质行动后果后再正面碰撞。")
        elif mode == "peak" and verdict == "HONEST_NEUTRAL":
            p4_fails.append(f"目标为强剧情张力模式(--mode peak)，当前仅达 HONEST_NEUTRAL ({p4_raw['tension_score']}分，{p4_raw['tier_code']})")
            p4_rx.append("补强正峰做功：当前叙事平顺但缺乏非线性偏折(deflection=NO)，请锚定 P1~P6 之一补入信息差反噬、多轮受挫急刹或单点物证破防。")
        p4 = {**p4_raw, "passed": len(p4_fails) == 0, "fails": p4_fails, "prescriptions": p4_rx}

    all_passed = p1["passed"] and (p2["passed"] if p2 else True) and (p3["passed"] if p3 else True) and (p4["passed"] if p4 else True)
    merged_rx = list(p1["tips"])
    if p2:
        merged_rx.extend(p2["prescriptions"])
    if p3:
        merged_rx.extend(p3["prescriptions"])
    if p4:
        merged_rx.extend(p4["prescriptions"])

    summary = {
        "all_passed": all_passed,
        "mode": mode,
        "pillar1_static": {
            "passed": p1["passed"],
            "overall_v5": p1["scores"]["overall_v5"],
            "overall_v4": p1["scores"]["overall_v4"],
            "est_human_pct": p1["scores"]["est_human_pct"],
            "discourse": p1["scores"]["layer1_discourse"],
            "redflag": p1["scores"]["layer1_redflag"],
            "stealth": p1["scores"]["layer1_stealth"],
            "nearest_peak": p1["scores"]["nearest_human_peak"],
            "suspect_chunks": p1["chunk_audit"]["suspect_chunks"],
            "fails": p1["fails"],
        },
        "pillar2_info": p2,
        "pillar3_craft": p3,
        "pillar4_tension": p4,
        "surgical_prescriptions": merged_rx,
    }

    if as_json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"================ FOUR-PILLAR GATE REPORT (ALL_PASSED = {all_passed}) ================")
        print(f"  [1] Static Gate V5   : PASS={p1['passed']} | risk={p1['scores']['overall_v5']} | est_human={p1['scores']['est_human_pct']}% (disc={p1['scores']['layer1_discourse']}, stealth={p1['scores']['layer1_stealth']}, peak={p1['scores']['nearest_human_peak']})")
        if p2:
            sh2 = p2["shares"]
            print(f"  [2] Effective Info V2: PASS={p2['passed']} | score={p2['info_score']} | ADV={sh2['ADVANCE']*100:.1f}% SPIN={sh2['SPIN']*100:.1f}% CRAM={sh2['CRAMMED']*100:.1f}%")
        if p3:
            sh3 = p3["shares"]
            print(f"  [3] Desc Craft V2    : PASS={p3['passed']} | score={p3['craft_score']} | ORG={sh3['ORGANIC_HIGH']*100:.1f}% NEU={sh3['NEUTRAL']*100:.1f}% OVR={sh3['OVER_STAGED']*100:.1f}% CLI={sh3['CLICHE_DEGEN']*100:.1f}%")
        if p4:
            print(f"  [4] Plot Tension V2  : PASS={p4['passed']} | score={p4['tension_score']} | {p4['primary_verdict']} ({p4['tier_code']}) | {p4['note']}")
        if merged_rx:
            print("\n--- Surgical Prescriptions ---")
            for idx, rx in enumerate(merged_rx, 1):
                print(f"  {idx}. {rx}")
    return 0 if all_passed else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Unified Zero-LLM 4-Pillar Gate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prep", help="Run Pillar 1 and prepare [S001] numbered prose for Pillars 2-4")
    p_prep.add_argument("draft", type=pathlib.Path)
    p_prep.add_argument("--work-dir", type=pathlib.Path, required=True)
    p_prep.add_argument("--genre", default="lofter", choices=["lofter", "lightnovel", "qidian", "classics"])

    p_rep = sub.add_parser("report", help="Aggregate all 4 pillars and output surgical prescriptions")
    p_rep.add_argument("draft", type=pathlib.Path)
    p_rep.add_argument("--work-dir", type=pathlib.Path, required=True)
    p_rep.add_argument("--genre", default="lofter", choices=["lofter", "lightnovel", "qidian", "classics"])
    p_rep.add_argument("--mode", default="peak", choices=["peak", "neutral"], help="'peak' requires GENUINE_PEAK; 'neutral' allows HONEST_NEUTRAL")
    p_rep.add_argument("--json", action="store_true")

    args = ap.parse_args()
    if args.cmd == "prep":
        return cmd_prep(args.draft, args.work_dir, args.genre)
    return cmd_report(args.draft, args.work_dir, args.genre, args.mode, args.json)


if __name__ == "__main__":
    sys.exit(main())
