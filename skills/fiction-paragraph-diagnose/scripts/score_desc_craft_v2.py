#!/usr/bin/env python3
r"""
Deterministic Zero-LLM Scorer & Validator for Pillar 3
(`desc_craft_annotator_v2.md` — Coarse Scene-Block Description Craft).

Empirical Baseline (20 Novels: 10 Human vs 5 Bare AI vs 5 Skill v2 AI):
  - Human Mean (n=10): NEUTRAL = 79.4%, ORGANIC_HIGH = 16.6%, OVER_STAGED = 0.0% (0/10!), CLICHE_DEGEN = 4.1%, craft_score = 56.3
  - Bare AI Mean (n=5): CLICHE_DEGEN = 30.9%, ORGANIC_HIGH = 0.0%, craft_score = 33.8 (AUROC = 0.980)
  - Skill v2 AI Mean (n=5): OVER_STAGED = 23.0%, CLICHE_DEGEN = 0.0%, craft_score = 44.1 (All-AI AUROC = 0.885)
  - Quality Gate: `OVER_STAGED <= 10.0%` (target 0%), `CLICHE_DEGEN <= 12.0%`, `NEG_TOTAL < 20.0%`

100% Python stdlib only. Zero LLM / network calls.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import statistics
import sys
from typing import Any

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
SENT_LINE_RE = re.compile(r"^\[S(\d+)\]\s*(.*)$")
VALID_MODES = ("META", "ACT_SCENE", "DLG_DRIVEN", "PSY_MONOLOGUE", "ENV_SCENE", "NAR_SUMMARY")
VALID_LABELS = ("NEUTRAL", "ORGANIC_HIGH", "OVER_STAGED", "CLICHE_DEGEN")


def parse_numbered_sents(numbered_text: str) -> list[dict[str, Any]]:
    out = []
    for line in numbered_text.splitlines():
        m = SENT_LINE_RE.match(line.strip())
        if m:
            txt = m.group(2)
            out.append({"id": int(m.group(1)), "text": txt, "cjk": len(CJK_RE.findall(txt))})
    return out


def score_desc_craft(sents: list[dict[str, Any]], ann: dict[str, Any]) -> dict[str, Any]:
    n_sents = len(sents)
    blocks_raw = sorted(ann.get("blocks") or [], key=lambda x: int(x["start"]))
    expected = 1
    exact = True
    norm_blocks = []

    for b in blocks_raw:
        s, e = int(b["start"]), int(b["end"])
        dm = str(b.get("dom_mode", "NAR_SUMMARY")).strip().upper()
        if dm not in VALID_MODES:
            dm = "NAR_SUMMARY"
        cl = b.get("craft_label")
        if isinstance(cl, str):
            cl = cl.strip().upper()
        if s != expected:
            exact = False
            if s > expected:
                norm_blocks.append({
                    "start": expected,
                    "end": s - 1,
                    "n_sents": s - expected,
                    "cjk": sum(sents[i - 1]["cjk"] for i in range(expected - 1, s - 1)),
                    "dom_mode": "NAR_SUMMARY",
                    "craft_label": "NEUTRAL",
                    "evidence": "gap_fill",
                })
                expected = s
            else:
                s = expected
        if e >= s and s <= n_sents:
            e = min(e, n_sents)
            if dm == "META":
                cl = None
            elif cl not in VALID_LABELS:
                cl = "NEUTRAL"
            norm_blocks.append({
                "start": s,
                "end": e,
                "n_sents": e - s + 1,
                "cjk": sum(sents[i - 1]["cjk"] for i in range(s - 1, e)),
                "dom_mode": dm,
                "craft_label": cl,
                "evidence": str(b.get("evidence", "")),
            })
            expected = e + 1

    if expected <= n_sents:
        exact = False
        norm_blocks.append({
            "start": expected,
            "end": n_sents,
            "n_sents": n_sents - expected + 1,
            "cjk": sum(sents[i - 1]["cjk"] for i in range(expected - 1, n_sents)),
            "dom_mode": "NAR_SUMMARY",
            "craft_label": "NEUTRAL",
            "evidence": "tail_fill",
        })

    story_blocks = [b for b in norm_blocks if b["dom_mode"] != "META"]
    story_cjk = max(1, sum(b["cjk"] for b in story_blocks))

    dom_cjk = collections.Counter()
    lbl_cjk = collections.Counter()
    spans_by_lbl = collections.defaultdict(list)
    for b in story_blocks:
        dom_cjk[b["dom_mode"]] += b["cjk"]
        lbl_cjk[b["craft_label"]] += b["cjk"]
        spans_by_lbl[b["craft_label"]].append(
            f"[S{b['start']:03d}-S{b['end']:03d}] ({b['dom_mode']}, {b['cjk']}字) {b['evidence']}"
        )

    org_sh = lbl_cjk["ORGANIC_HIGH"] / story_cjk
    neu_sh = lbl_cjk["NEUTRAL"] / story_cjk
    ovr_sh = lbl_cjk["OVER_STAGED"] / story_cjk
    cli_sh = lbl_cjk["CLICHE_DEGEN"] / story_cjk
    neg_sh = ovr_sh + cli_sh

    if neg_sh >= 0.25 and org_sh < neg_sh:
        doc_state = "NEGATIVE_ARTIFACT"
    elif org_sh >= 0.15 and neg_sh < 0.20:
        doc_state = "POSITIVE_ORGANIC"
    else:
        doc_state = "INDETERMINATE_NEUTRAL"

    craft_score = round(50.0 * neu_sh + 100.0 * org_sh + 10.0 * ovr_sh + 0.0 * cli_sh, 1)

    me = ann.get("modality_eval") or {}
    mod_verdicts = {}
    for m in ("ACT", "PSY", "ENV"):
        v = str((me.get(m) or {}).get("verdict", "NEUTRAL")).strip().upper()
        note = str((me.get(m) or {}).get("note", ""))
        mod_verdicts[m] = {"verdict": v, "note": note}

    fails = []
    prescriptions = []
    if ovr_sh > 0.10:
        fails.append(f"场景块编排匠气/道具分镜过载 (OVER_STAGED={ovr_sh*100:.1f}% > 10.0%，人类10篇均值=0.0%)")
    if cli_sh > 0.12:
        fails.append(f"陈旧套语/全知情绪双报偏高 (CLICHE_DEGEN={cli_sh*100:.1f}% > 12.0%，人类10篇均值=4.1%)")
    if neg_sh >= 0.20:
        fails.append(f"负面描写病灶总占比超标 (OVER_STAGED+CLICHE={neg_sh*100:.1f}% >= 20.0%)")

    if spans_by_lbl["OVER_STAGED"]:
        prescriptions.append(
            "给以下 OVER_STAGED 场景块做减法留白（健康叙事约八成场景块为平实 NEUTRAL；删掉一次性环境杂物清单、监控式动作拆帧连词与书面分点条目，将保留的主干动作顺势合回连贯自然段）："
            + "；".join(spans_by_lbl["OVER_STAGED"])
        )
    if spans_by_lbl["CLICHE_DEGEN"]:
        prescriptions.append(
            "清洗以下 CLICHE_DEGEN 场景块（删掉程式化五官微反应套语、无交互样板空镜，以及‘不是A而是B/表面如何身体却如何’等潜台词总结句）："
            + "；".join(spans_by_lbl["CLICHE_DEGEN"])
        )

    return {
        "id": str(ann.get("id", "DOC")),
        "passed": len(fails) == 0,
        "craft_score": craft_score,
        "doc_state": doc_state,
        "coverage_exact": exact,
        "story_cjk": story_cjk,
        "n_blocks": len(story_blocks),
        "avg_block_sents": round(statistics.mean(b["n_sents"] for b in story_blocks), 1) if story_blocks else 0.0,
        "shares": {
            "ORGANIC_HIGH": round(org_sh, 4),
            "NEUTRAL": round(neu_sh, 4),
            "OVER_STAGED": round(ovr_sh, 4),
            "CLICHE_DEGEN": round(cli_sh, 4),
            "NEG_TOTAL": round(neg_sh, 4),
        },
        "modality_eval": mod_verdicts,
        "fails": fails,
        "prescriptions": prescriptions,
        "over_staged_spans": spans_by_lbl["OVER_STAGED"],
        "cliche_spans": spans_by_lbl["CLICHE_DEGEN"],
        "organic_spans": spans_by_lbl["ORGANIC_HIGH"],
    }


def selftest(prompt_path: pathlib.Path) -> None:
    txt = prompt_path.read_text(encoding="utf-8")
    priming_re = re.compile(r"(?<![A-Z_])AI(?![A-Z_])|人工智能|人类|活人感|盲标|盲评|盲测|大模型|LLM|RLHF", flags=re.I)
    hits = priming_re.findall(txt)
    if hits:
        raise AssertionError(f"Priming words found in {prompt_path.name}: {hits}")
    demos = re.findall(r"输入：\n```text\n(.*?)\n```\n标准输出：\n```json\n(.*?)\n```", txt, flags=re.S)
    assert len(demos) == 6, f"Expected 6 Few-Shot demos in {prompt_path.name}, got {len(demos)}"
    print(f"=== Self-Test: {prompt_path.name} ({len(txt)} chars | 0 priming hits | {len(demos)} demos) ===")
    for inp, out_j in demos:
        sents = parse_numbered_sents(inp)
        ann = json.loads(out_j)
        res = score_desc_craft(sents, ann)
        sh = res["shares"]
        print(
            f"  {res['id']:8s} | exact={str(res['coverage_exact']):5s} | score={res['craft_score']:5.1f} "
            f"| ORG={sh['ORGANIC_HIGH']*100:5.1f}% NEU={sh['NEUTRAL']*100:5.1f}% OVR={sh['OVER_STAGED']*100:5.1f}% CLI={sh['CLICHE_DEGEN']*100:5.1f}%"
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-LLM Pillar 3 Description Craft Scorer")
    ap.add_argument("--numbered", type=pathlib.Path, help="Path to [S001] numbered prose file")
    ap.add_argument("--ann", type=pathlib.Path, help="Path to desc_craft annotation JSON")
    ap.add_argument("--selftest", type=pathlib.Path, help="Self-test prompt file")
    ap.add_argument("--json", action="store_true", help="Output raw JSON")
    args = ap.parse_args()

    if args.selftest:
        selftest(args.selftest)
        return 0
    if args.numbered and args.ann:
        sents = parse_numbered_sents(args.numbered.read_text(encoding="utf-8"))
        ann = json.loads(args.ann.read_text(encoding="utf-8"))
        res = score_desc_craft(sents, ann)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            sh = res["shares"]
            print(
                f"[{res['id']}] PASS={res['passed']} | CraftScore={res['craft_score']} ({res['doc_state']}) | "
                f"ORG={sh['ORGANIC_HIGH']*100:.1f}% NEU={sh['NEUTRAL']*100:.1f}% OVR={sh['OVER_STAGED']*100:.1f}% CLI={sh['CLICHE_DEGEN']*100:.1f}%"
            )
            for p in res["prescriptions"]:
                print("  ->", p)
        return 0 if res["passed"] else 1

    default_p = pathlib.Path(__file__).resolve().parent.parent / "references" / "desc_craft_annotator_v2.md"
    if default_p.exists():
        selftest(default_p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
