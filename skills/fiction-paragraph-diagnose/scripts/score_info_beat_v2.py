#!/usr/bin/env python3
r"""
Deterministic Zero-LLM Scorer, Coverage Validator & Prose Sentence Preprocessor
for Pillar 2 (`info_beat_annotator_v2.md` — Beat-Level Effective Information).

Empirical Baseline (50 Uncut Human Novels vs 30 Verbatim AI Novels, 3-run Fleiss' Kappa = 0.830):
  - Human Mean (n=50): ADVANCE = 94.0%, BRIDGE = 3.3%, SPIN = 2.1%, CRAMMED = 0.6%, beats/1k = 5.92, avg_sents = 7.99
  - Bare AI Mean (n=20): SPIN = 6.5% (25% have SPIN > 10%), CRAMMED > 0 in 10%-20%
  - Quality Gate: `SPIN <= 10.0%` and `CRAMMED == 0.0%` (`info_score >= 75.0`)

100% Python stdlib only. Zero LLM / network calls.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import re
import statistics
import sys
from typing import Any

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
SENT_LINE_RE = re.compile(r"^\[S(\d+)\]\s*(.*)$")
SENT_SPLIT_RE = re.compile(r"([^。！？!?…\n]+[。！？!?…]+”|[^。！？!?…\n]+[。！？!?…]+|[^\n]+)")
VALID_LABELS = ("META", "ADVANCE", "BRIDGE", "SPIN", "CRAMMED")


def strip_metadata_only(raw_text: str) -> str:
    lines = raw_text.splitlines()
    if lines and lines[0].startswith("# "):
        for idx in range(1, min(len(lines), 18)):
            if lines[idx].strip() == "---":
                lines = lines[idx + 1 :]
                break
    else:
        for idx in range(min(len(lines), 15)):
            if lines[idx].strip().startswith("==="):
                lines = lines[idx + 1 :]
                break
    while lines and re.match(r"^\s*(热度\(\d+\)|查看全文\s*分享\s*推荐\s*喜欢)", lines[-1]):
        lines.pop()
    return "\n".join(lines).strip("\r\n")


def number_prose_sentences(raw_text: str) -> tuple[str, int]:
    clean = strip_metadata_only(raw_text)
    sents: list[str] = []
    for para in clean.splitlines():
        p = para.strip()
        if not p:
            continue
        for m in SENT_SPLIT_RE.finditer(p):
            seg = m.group(0).strip()
            if seg:
                sents.append(seg)
    width = max(3, len(str(len(sents))))
    numbered = "\n".join(f"[S{i:0{width}d}] {s}" for i, s in enumerate(sents, start=1))
    return numbered, len(sents)


def parse_numbered_sents(numbered_text: str) -> list[dict[str, Any]]:
    sents = []
    for line in numbered_text.splitlines():
        m = SENT_LINE_RE.match(line.strip())
        if m:
            txt = m.group(2)
            sents.append({"id": int(m.group(1)), "text": txt, "cjk": len(CJK_RE.findall(txt))})
    return sents


def pct(xs: list[float], p: float) -> float:
    s = sorted(xs)
    if not s:
        return 0.0
    idx = (len(s) - 1) * p
    lo, hi = int(math.floor(idx)), int(math.ceil(idx))
    return s[lo] if lo == hi else s[lo] * (hi - idx) + s[hi] * (idx - lo)


def score_info_beats(sents: list[dict[str, Any]], ann: dict[str, Any]) -> dict[str, Any]:
    n_sents = len(sents)
    beats_raw = sorted(ann.get("beats") or [], key=lambda b: int(b["start"]))
    expected = 1
    exact = True
    clean_beats = []

    for b in beats_raw:
        s, e = int(b["start"]), int(b["end"])
        lb = str(b.get("label", "ADVANCE")).strip().upper()
        if lb not in VALID_LABELS:
            lb = "ADVANCE"
        if s != expected:
            exact = False
            if s > expected:
                clean_beats.append({"start": expected, "end": s - 1, "label": "ADVANCE", "delta": "gap_fill"})
                expected = s
            else:
                s = expected
        if e >= s and s <= n_sents:
            e = min(e, n_sents)
            clean_beats.append({"start": s, "end": e, "label": lb, "delta": str(b.get("delta", ""))})
            expected = e + 1
    if expected <= n_sents:
        exact = False
        clean_beats.append({"start": expected, "end": n_sents, "label": "ADVANCE", "delta": "tail_fill"})

    story_beats = []
    spin_spans = []
    cram_spans = []
    for b in clean_beats:
        if b["label"] == "META":
            continue
        cjk = sum(sents[i - 1]["cjk"] for i in range(b["start"], b["end"] + 1))
        item = {**b, "n_sents": b["end"] - b["start"] + 1, "cjk": cjk}
        story_beats.append(item)
        if b["label"] == "SPIN":
            spin_spans.append(f"[S{b['start']:03d}-S{b['end']:03d}] ({cjk}字) {b['delta']}")
        elif b["label"] == "CRAMMED":
            cram_spans.append(f"[S{b['start']:03d}-S{b['end']:03d}] ({cjk}字) {b['delta']}")

    story_cjk = max(1, sum(b["cjk"] for b in story_beats))
    lb_cjk = collections.Counter()
    for b in story_beats:
        lb_cjk[b["label"]] += b["cjk"]

    adv_sh = lb_cjk["ADVANCE"] / story_cjk
    brg_sh = lb_cjk["BRIDGE"] / story_cjk
    spn_sh = lb_cjk["SPIN"] / story_cjk
    crm_sh = lb_cjk["CRAMMED"] / story_cjk
    bad_sh = spn_sh + crm_sh

    beat_cjks = [b["cjk"] for b in story_beats if b["cjk"] > 0]
    beat_sents = [b["n_sents"] for b in story_beats]
    avg_bc = statistics.mean(beat_cjks) if beat_cjks else 0.0
    cv_bc = (statistics.stdev(beat_cjks) / avg_bc) if len(beat_cjks) > 1 and avg_bc > 0 else 0.0

    # Calibrated 0-100 Effective Information Score (Human 50 mean ~ 93.0)
    info_score = round(max(0.0, min(100.0, 100.0 - 250.0 * spn_sh - 320.0 * crm_sh)), 1)

    fails = []
    prescriptions = []
    if spn_sh > 0.10:
        fails.append(f"无效感官/情绪空转占比超标 (SPIN={spn_sh*100:.1f}% > 10.0%，人类50篇均值=2.1%)")
    if crm_sh > 0.0:
        fails.append(f"出现大纲压缩饼干式填鸭过载 (CRAMMED={crm_sh*100:.1f}% > 0%，96%人类样本=0%)")
    if spin_spans:
        prescriptions.append("精简或改写以下 SPIN 原地空转句群（删减换任意路人皆成立的无增量感官慢镜及动作后的动机翻译句，并将保留的上下文自然合并为连贯段落）：" + "；".join(spin_spans))
    if cram_spans:
        prescriptions.append("拆散以下 CRAMMED 填鸭句群（单段仅留1项绑定当下行动的设定，其余拆入后续对话交锋中顺带带出）：" + "；".join(cram_spans))

    return {
        "id": str(ann.get("id", "DOC")),
        "passed": len(fails) == 0,
        "info_score": info_score,
        "coverage_exact": exact,
        "story_cjk": story_cjk,
        "n_beats": len(story_beats),
        "beats_per_1k": round(len(story_beats) * 1000.0 / story_cjk, 2),
        "avg_beat_sents": round(statistics.mean(beat_sents), 2) if beat_sents else 0.0,
        "beat_cjk_cv": round(cv_bc, 3),
        "shares": {
            "ADVANCE": round(adv_sh, 4),
            "BRIDGE": round(brg_sh, 4),
            "SPIN": round(spn_sh, 4),
            "CRAMMED": round(crm_sh, 4),
            "BAD_TOTAL": round(bad_sh, 4),
        },
        "fails": fails,
        "prescriptions": prescriptions,
        "spin_spans": spin_spans,
        "cram_spans": cram_spans,
    }


def selftest(prompt_path: pathlib.Path) -> None:
    txt = prompt_path.read_text(encoding="utf-8")
    priming_re = re.compile(r"(?<![A-Z_])AI(?![A-Z_])|人工智能|人类|活人感|盲标|盲评|盲测|大模型|LLM|RLHF", flags=re.I)
    hits = priming_re.findall(txt)
    if hits:
        raise AssertionError(f"Priming words found in {prompt_path.name}: {hits}")
    in_blocks = re.findall(r"输入：\n```text\n(.*?)\n```\n标准输出：\n```json\n(.*?)\n```", txt, flags=re.S)
    assert len(in_blocks) >= 2, f"Expected >=2 Few-Shot pairs in {prompt_path.name}"
    print(f"=== Self-Test: {prompt_path.name} ({len(txt)} chars | 0 priming hits | {len(in_blocks)} demos) ===")
    for inp, out_j in in_blocks:
        sents = parse_numbered_sents(inp)
        ann = json.loads(out_j)
        res = score_info_beats(sents, ann)
        sh = res["shares"]
        print(
            f"  {res['id']:10s} | exact={str(res['coverage_exact']):5s} | score={res['info_score']:5.1f} "
            f"| ADV={sh['ADVANCE']*100:4.1f}% BRG={sh['BRIDGE']*100:4.1f}% SPIN={sh['SPIN']*100:4.1f}% CRAM={sh['CRAMMED']*100:4.1f}%"
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-LLM Pillar 2 Effective Information Scorer")
    ap.add_argument("--prep", type=pathlib.Path, help="Input raw .md/.txt file to convert into [S001] numbered prose")
    ap.add_argument("--out-numbered", type=pathlib.Path, help="Output path for [S001] numbered prose")
    ap.add_argument("--numbered", type=pathlib.Path, help="Path to [S001] numbered prose file")
    ap.add_argument("--ann", type=pathlib.Path, help="Path to beat annotation JSON")
    ap.add_argument("--selftest", type=pathlib.Path, help="Self-test prompt file")
    ap.add_argument("--json", action="store_true", help="Print JSON output")
    args = ap.parse_args()

    if args.selftest:
        selftest(args.selftest)
        return 0
    if args.prep:
        numbered, n = number_prose_sentences(args.prep.read_text(encoding="utf-8"))
        if args.out_numbered:
            args.out_numbered.write_text(numbered, encoding="utf-8")
            print(f"Wrote {n} numbered sentences to {args.out_numbered}")
        else:
            print(numbered)
        return 0
    if args.numbered and args.ann:
        sents = parse_numbered_sents(args.numbered.read_text(encoding="utf-8"))
        ann = json.loads(args.ann.read_text(encoding="utf-8"))
        res = score_info_beats(sents, ann)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            sh = res["shares"]
            print(
                f"[{res['id']}] PASS={res['passed']} | InfoScore={res['info_score']} | "
                f"ADV={sh['ADVANCE']*100:.1f}% BRG={sh['BRIDGE']*100:.1f}% SPIN={sh['SPIN']*100:.1f}% CRAM={sh['CRAMMED']*100:.1f}%"
            )
            for p in res["prescriptions"]:
                print("  ->", p)
        return 0 if res["passed"] else 1

    default_p = pathlib.Path(__file__).resolve().parent.parent / "references" / "info_beat_annotator_v2.md"
    if default_p.exists():
        selftest(default_p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
