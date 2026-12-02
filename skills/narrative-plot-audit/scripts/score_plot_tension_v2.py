#!/usr/bin/env python3
r"""
Deterministic Zero-LLM Scorer, Validator, Prose Preprocessor & Multi-Run Consistency Evaluator
for Pillar 4 (`prompts/plot_tension_annotator_v2.md` — Scheme A 0–100 Mapping).

Scheme A Numerical Mapping (Approved):
  1. `UNFINISHED_SLICE` (`r3_turn_anchor == "NONE"`):
     - `tension_score`: `None` (`N/A`, exempted from finished-story tension statistics)
     - `tier_code`: `"UNFINISHED_NA"`
  2. `PSEUDO_TENSION` (`pathology_id` in `L1..L4`, `deflection == "NO"`):
     - All 3 axes `"NO"` -> `10`
     - At least 1 surface axis `"YES"` -> `18`
     - `tier_code`: `f"PSEUDO_{pathology_id}"`
  3. `HONEST_NEUTRAL`:
     - `local_real_stakes == "NO"` and `state_transition == "NO"` -> `45` (`"NEUTRAL_STATIC"`)
     - `local_real_stakes == "NO"` and `state_transition == "YES"` -> `52` (`"NEUTRAL_TRANSITION"`)
     - `local_real_stakes == "YES"` -> `58` (`"NEUTRAL_STAKES"`)
  4. `GENUINE_PEAK` (`peak_id` in `P1..P6`, `deflection == "YES"` and (`stakes == "YES"` or `asymmetry == "YES"`)):
     - Single peak, 2 axes `"YES"` -> `82` (`f"PEAK_{peak_id}"`)
     - Single peak, all 3 axes `"YES"` -> `90` (`f"PEAK_{peak_id}"`)
     - Independent dual peaks (`secondary_peak_id` in `P1..P6`, `!= peak_id`) -> `95` (`f"PEAK_{peak_id}+{secondary_peak_id}"`)

100% Python stdlib only. Zero third-party dependencies, zero LLM calls.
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

VALID_VERDICTS = ("UNFINISHED_SLICE", "PSEUDO_TENSION", "HONEST_NEUTRAL", "GENUINE_PEAK")
VALID_PEAKS = ("P1", "P2", "P3", "P4", "P5", "P6")
VALID_PATHOLOGIES = ("L1", "L2", "L3", "L4")
VALID_YN = ("YES", "NO")

PEAK_NAMES = {
    "P1": "信息差悬崖与设局反噬",
    "P2": "关系悬置刺痛与主导权逆转",
    "P3": "多轮递进蓄压与高潮急刹破梗",
    "P4": "冰山扣留与单点物证/迟来真相",
    "P5": "语调杀机断崖与元叙事掀桌",
    "P6": "绝境底牌剥夺与致命规则博弈",
}

PATHOLOGY_NAMES = {
    "L1": "封闭安全屋传送带与预制同向假博弈",
    "L2": "零盲区镜像对称互宠与假问罪真互吹",
    "L3": "高危立靶与零受挫单向顺风局",
    "L4": "虚张声势伪钩子与零交锋秒蒸发",
}

SENT_SPLIT_RE = re.compile(r"([^。！？!?…\n]+[。！？!?…]+”|[^。！？!?…\n]+[。！？!?…]+|[^\n]+)")


def strip_metadata_only(raw_text: str) -> str:
    """Strip ONLY file-header/footer scrape chrome without altering 1 char of story prose."""
    lines = raw_text.splitlines()
    # Corpus markdown header pattern: starts with `# ...`, `- 作者：...`, `---`
    if lines and lines[0].startswith("# "):
        for idx in range(1, min(len(lines), 18)):
            if lines[idx].strip() == "---":
                lines = lines[idx + 1 :]
                break
    else:
        # Extracted LOFTER header pattern if `===` separator exists at top
        for idx in range(min(len(lines), 15)):
            if lines[idx].strip().startswith("==="):
                lines = lines[idx + 1 :]
                break

    # Strip trailing LOFTER UI scrape footer chrome if present (never touches story prose)
    while lines and re.match(r"^\s*(热度\(\d+\)|查看全文\s*分享\s*推荐\s*喜欢)", lines[-1]):
        lines.pop()

    return "\n".join(lines).strip("\r\n")


def number_prose_sentences(raw_text: str) -> tuple[str, int]:
    """Convert verbatim story prose into `[S001] ...` lines without modifying prose wording."""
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


def validate_and_score_scheme_a(ann: dict[str, Any], strict: bool = True) -> dict[str, Any]:
    """Validate annotation JSON against rubric invariants and compute Scheme A `0-100` score."""
    errors: list[str] = []

    doc_id = str(ann.get("id", "UNKNOWN"))
    links = ann.get("four_links_anchors") or {}
    for k in ("r1_hook_anchor", "r2_resistance_anchor", "r3_turn_anchor", "r4_aftermath_anchor"):
        val = links.get(k)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"Missing or empty four_links_anchors.{k}")

    axes = ann.get("axes_audit") or {}
    for k in ("stakes", "asymmetry", "deflection"):
        if axes.get(k) not in VALID_YN:
            errors.append(f"axes_audit.{k} must be 'YES' or 'NO', got {axes.get(k)!r}")

    verdict = ann.get("primary_verdict")
    if verdict not in VALID_VERDICTS:
        errors.append(f"Invalid primary_verdict: {verdict!r}")

    details = ann.get("verdict_details") or {}
    r3_val = str(links.get("r3_turn_anchor", "")).strip()
    yes_axes = sum(1 for k in ("stakes", "asymmetry", "deflection") if axes.get(k) == "YES")

    score: int | None = None
    tier_code = "INVALID"
    tier_label = "格式校验失败"

    if verdict == "UNFINISHED_SLICE":
        if r3_val != "NONE":
            errors.append(f"UNFINISHED_SLICE requires r3_turn_anchor == 'NONE', got {r3_val!r}")
        score = None
        tier_code = "UNFINISHED_NA"
        tier_label = "样本未完备豁免 (N/A)"

    elif verdict == "PSEUDO_TENSION":
        if r3_val == "NONE":
            errors.append("PSEUDO_TENSION cannot have r3_turn_anchor == 'NONE'")
        if axes.get("deflection") != "NO":
            errors.append("PSEUDO_TENSION requires axes_audit.deflection == 'NO'")
        pid = details.get("pathology_id")
        pev = details.get("pathology_evidence")
        if pid not in VALID_PATHOLOGIES:
            errors.append(f"PSEUDO_TENSION requires pathology_id in L1..L4, got {pid!r}")
        if not isinstance(pev, str) or not pev.strip():
            errors.append("PSEUDO_TENSION requires non-empty pathology_evidence")
        score = 10 if yes_axes == 0 else 18
        pid_str = pid if pid in VALID_PATHOLOGIES else "LX"
        tier_code = f"PSEUDO_{pid_str}"
        tier_label = f"伪张力/温吞均值谷 · {pid_str} ({PATHOLOGY_NAMES.get(pid_str, '未知病灶')})"

    elif verdict == "HONEST_NEUTRAL":
        if r3_val == "NONE":
            errors.append("HONEST_NEUTRAL cannot have r3_turn_anchor == 'NONE'")
        lrs = details.get("local_real_stakes")
        st = details.get("state_transition")
        if lrs not in VALID_YN:
            errors.append(f"HONEST_NEUTRAL requires local_real_stakes in YES/NO, got {lrs!r}")
        if st not in VALID_YN:
            errors.append(f"HONEST_NEUTRAL requires state_transition in YES/NO, got {st!r}")
        if lrs == "YES":
            score = 58
            tier_code = "NEUTRAL_STAKES"
            tier_label = "诚实平顺叙事 · 含真实痛感底色"
        elif st == "YES":
            score = 52
            tier_code = "NEUTRAL_TRANSITION"
            tier_label = "诚实平顺日常 · 有状态跃迁"
        else:
            score = 45
            tier_code = "NEUTRAL_STATIC"
            tier_label = "诚实平顺日常 · 原位静态切片"

    elif verdict == "GENUINE_PEAK":
        if r3_val == "NONE":
            errors.append("GENUINE_PEAK cannot have r3_turn_anchor == 'NONE'")
        if axes.get("deflection") != "YES":
            errors.append("GENUINE_PEAK requires axes_audit.deflection == 'YES'")
        if axes.get("stakes") != "YES" and axes.get("asymmetry") != "YES":
            errors.append("GENUINE_PEAK requires at least one of stakes/asymmetry == 'YES'")
        pk = details.get("peak_id")
        spk = details.get("secondary_peak_id")
        anchors = details.get("salience_anchors")
        if pk not in VALID_PEAKS:
            errors.append(f"GENUINE_PEAK requires peak_id in P1..P6, got {pk!r}")
        if spk is not None and (spk not in VALID_PEAKS or spk == pk):
            errors.append(f"secondary_peak_id must be null or distinct P1..P6, got {spk!r}")
        if not isinstance(anchors, list) or len(anchors) < 2:
            errors.append("GENUINE_PEAK requires >= 2 salience_anchors")

        pk_str = pk if pk in VALID_PEAKS else "PX"
        if spk in VALID_PEAKS and spk != pk:
            score = 95
            tier_code = f"PEAK_{pk_str}+{spk}"
            tier_label = f"双峰叠加高张力 · {pk_str}+{spk} ({PEAK_NAMES.get(pk_str, '')})"
        elif yes_axes == 3:
            score = 90
            tier_code = f"PEAK_{pk_str}"
            tier_label = f"三轴全满强张力 · {pk_str} ({PEAK_NAMES.get(pk_str, '')})"
        else:
            score = 82
            tier_code = f"PEAK_{pk_str}"
            tier_label = f"达标正峰张力 · {pk_str} ({PEAK_NAMES.get(pk_str, '')})"

    if strict and errors:
        raise ValueError(f"[{doc_id}] Schema/Invariant validation failed: {'; '.join(errors)}")

    return {
        "id": doc_id,
        "primary_verdict": verdict,
        "tension_score": score,
        "tier_code": tier_code,
        "tier_label": tier_label,
        "yes_axes_count": yes_axes,
        "axes_audit": {
            "stakes": axes.get("stakes"),
            "asymmetry": axes.get("asymmetry"),
            "deflection": axes.get("deflection"),
        },
        "peak_id": details.get("peak_id"),
        "secondary_peak_id": details.get("secondary_peak_id"),
        "pathology_id": details.get("pathology_id"),
        "local_real_stakes": details.get("local_real_stakes"),
        "state_transition": details.get("state_transition"),
        "trailing_truncation": bool(ann.get("trailing_truncation", False)),
        "note": str(ann.get("note", "")),
        "valid": len(errors) == 0,
        "errors": errors,
    }


def fleiss_kappa(ratings_matrix: list[list[str]], categories: tuple[str, ...]) -> float:
    """Compute multi-rater Fleiss' Kappa over N items x R raters."""
    if not ratings_matrix:
        return 0.0
    n_items = len(ratings_matrix)
    n_raters = len(ratings_matrix[0])
    if n_raters < 2:
        return 1.0

    cat_idx = {c: i for i, c in enumerate(categories)}
    k = len(categories)
    counts = [[0] * k for _ in range(n_items)]
    for i, row in enumerate(ratings_matrix):
        if len(row) != n_raters:
            raise ValueError("All items must have the same number of raters")
        for r in row:
            counts[i][cat_idx[r]] += 1

    p_i = [
        (sum(c * c for c in row) - n_raters) / (n_raters * (n_raters - 1))
        for row in counts
    ]
    p_bar = sum(p_i) / n_items
    p_j = [sum(counts[i][j] for i in range(n_items)) / (n_items * n_raters) for j in range(k)]
    p_e = sum(p * p for p in p_j)
    if abs(1.0 - p_e) < 1e-12:
        return 1.0
    return (p_bar - p_e) / (1.0 - p_e)


def auroc(pos: list[float], neg: list[float]) -> float:
    if not pos or not neg:
        return 0.5
    wins = sum(1.0 if x > y else (0.5 if x == y else 0.0) for x in pos for y in neg)
    return wins / (len(pos) * len(neg))


def selftest_prompt(prompt_path: pathlib.Path) -> None:
    """Verify 0 priming words and validate + score all embedded Few-Shot JSON blocks."""
    txt = prompt_path.read_text(encoding="utf-8")
    priming_re = re.compile(
        r"(?<![A-Z_])AI(?![A-Z_])|人工智能|人类|活人感|盲标|盲评|盲测|预制菜|工业糖精|百合同人|同人文|大模型|LLM|RLHF|爽文|小甜饼",
        flags=re.IGNORECASE,
    )
    hits = priming_re.findall(txt)
    if hits:
        raise AssertionError(f"Priming words detected in {prompt_path.name}: {hits}")

    blocks = re.findall(r"```json\n(.*?)\n```", txt, flags=re.DOTALL)
    if len(blocks) != 4:
        raise AssertionError(f"Expected 4 balanced Few-Shot JSON blocks, found {len(blocks)}")

    seen_verdicts = []
    print(f"=== Self-Test: {prompt_path.name} ({len(txt)} chars | 0 priming hits) ===")
    for raw_b in blocks:
        obj = json.loads(raw_b)
        res = validate_and_score_scheme_a(obj, strict=True)
        seen_verdicts.append(res["primary_verdict"])
        print(
            f"  {res['id']:16s} | verdict={res['primary_verdict']:16s} "
            f"| score={str(res['tension_score']):4s} | tier={res['tier_code']:18s} | {res['tier_label']}"
        )
    if set(seen_verdicts) != set(VALID_VERDICTS):
        raise AssertionError(f"Few-Shot blocks do not cover all 4 verdicts: {seen_verdicts}")
    print("All 4 Few-Shot verdicts balanced & Scheme A invariants verified OK!")


def main() -> int:
    parser = argparse.ArgumentParser(description="Scheme A Plot Tension v2 Scorer & Validator")
    parser.add_argument("--selftest", type=pathlib.Path, help="Validate prompt file & embedded Few-Shot JSONs")
    parser.add_argument("--score-json", type=pathlib.Path, help="Validate and score a single annotation JSON file")
    parser.add_argument("--score-dir", type=pathlib.Path, help="Validate and score all *.json files in a directory")
    args = parser.parse_args()

    if args.selftest:
        selftest_prompt(args.selftest)
        return 0

    if args.score_json:
        obj = json.loads(args.score_json.read_text(encoding="utf-8"))
        res = validate_and_score_scheme_a(obj, strict=False)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["valid"] else 1

    if args.score_dir:
        rows = []
        for p in sorted(args.score_dir.glob("*.json")):
            obj = json.loads(p.read_text(encoding="utf-8"))
            rows.append(validate_and_score_scheme_a(obj, strict=False))
        for r in rows:
            print(
                f"{r['id']:12s} | valid={str(r['valid']):5s} | {r['primary_verdict']:16s} "
                f"| score={str(r['tension_score']):4s} | {r['tier_code']:18s} | {r['note']}"
            )
        scores = [r["tension_score"] for r in rows if r["tension_score"] is not None]
        if scores:
            print(f"\nFinished docs={len(scores)} | Mean={statistics.mean(scores):.2f} | Median={statistics.median(scores):.1f}")
        return 0

    base_dir = pathlib.Path(__file__).resolve().parent.parent
    for sub in ("references", "prompts"):
        cand = base_dir / sub / "plot_tension_annotator_v2.md"
        if cand.exists():
            selftest_prompt(cand)
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
