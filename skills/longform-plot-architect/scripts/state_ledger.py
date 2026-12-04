#!/usr/bin/env python3
"""
state_ledger.py — Zero-LLM deterministic cross-chapter state ledger, structural
validator, and spoiler-isolated single-chapter dispatch generator for
longform-plot-architect.

100% Python standard library. Zero network/LLM calls.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def validate_ledger(ledger: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """
    Deterministic anti-treadmill & long-form structure validation.
    Returns (errors, warnings).
    """
    errors: List[str] = []
    warnings: List[str] = []

    for req_key in ("title", "cp_or_cast", "planning_mode", "intimacy_curve", "chapters"):
        if req_key not in ledger or ledger[req_key] in (None, ""):
            errors.append(f"Missing required top-level field: '{req_key}'")

    four_gears = ledger.get("four_gears", {})
    for gear in ("premise_shell", "power_inversion_hook", "external_pressures", "deep_mine"):
        if not str(four_gears.get(gear, "")).strip():
            warnings.append(f"four_gears.{gear} is empty — strongly recommended to prevent plot drift.")

    chapters: List[Dict[str, Any]] = ledger.get("chapters", [])
    if not isinstance(chapters, list) or len(chapters) == 0:
        errors.append("'chapters' must be a non-empty list.")
        return errors, warnings

    planning_mode = ledger.get("planning_mode", "full")
    if planning_mode == "full" and len(chapters) < 3:
        warnings.append(
            f"Full-outline mode has only {len(chapters)} chapter(s); long-form serials typically span 5-15+ chapters."
        )

    prev_venue = ""
    prev_delta = ""
    midpoint_flagged = False
    n_ch = len(chapters)
    mid_low = max(2, math.floor(n_ch * 0.35))
    mid_high = max(3, math.ceil(n_ch * 0.70))

    seen_nums = set()
    for idx, ch in enumerate(chapters):
        cnum = ch.get("chapter", idx + 1)
        if cnum in seen_nums:
            errors.append(f"Duplicate chapter number: {cnum}")
        seen_nums.add(cnum)

        for field in ("title", "venue", "core_event", "irreversible_delta", "ceiling_lock", "cliffhanger"):
            if not str(ch.get(field, "")).strip():
                errors.append(f"Ch {cnum:02d}: required field '{field}' is empty.")

        venue = str(ch.get("venue", "")).strip()
        delta = str(ch.get("irreversible_delta", "")).strip()
        ext = str(ch.get("external_pressure", "")).strip()

        if idx > 0 and venue and venue == prev_venue and not ext:
            warnings.append(
                f"Ch {cnum:02d}: identical venue ('{venue}') to previous chapter with no external_pressure — high risk of episodic treadmill!"
            )
        if idx > 0 and delta and delta == prev_delta:
            errors.append(
                f"Ch {cnum:02d}: identical irreversible_delta to previous chapter — each chapter must advance state irreversibly."
            )

        if ch.get("is_midpoint_flip") is True or "中点" in str(ch.get("title", "")) or "拆壳" in delta:
            midpoint_flagged = True

        prev_venue = venue
        prev_delta = delta

    if planning_mode == "full" and n_ch >= 5 and not midpoint_flagged:
        warnings.append(
            f"No midpoint premise flip detected across {n_ch} chapters (expected around Ch {mid_low}-Ch {mid_high} via 'is_midpoint_flip': true)."
        )

    foreshadowing = ledger.get("foreshadowing", [])
    if planning_mode == "full" and isinstance(foreshadowing, list):
        for item in foreshadowing:
            fid = item.get("id", "?")
            planted = item.get("planted_in")
            payoff = item.get("payoff_in")
            if planted and payoff and payoff <= planted:
                errors.append(
                    f"Foreshadowing '{fid}': payoff_in ({payoff}) must be strictly greater than planted_in ({planted})."
                )
            elif planted and not payoff and not item.get("allow_open", False):
                warnings.append(
                    f"Foreshadowing '{fid}' planted in Ch {planted} has no planned 'payoff_in' chapter."
                )

    return errors, warnings


def cmd_init(args: argparse.Namespace) -> int:
    bp = _load_json(Path(args.blueprint))
    now = datetime.now(timezone.utc).isoformat()

    initial_state = bp.get("initial_state", {})
    live_state = {
        "last_completed_chapter": 0,
        "intimacy_stage": initial_state.get("intimacy_stage", "开局初始阶段"),
        "address_terms": dict(initial_state.get("address_terms", {})),
        "active_props_and_marks": list(initial_state.get("active_props_and_marks", [])),
        "character_blind_spots": dict(initial_state.get("character_blind_spots", {})),
    }

    chapters = bp.get("chapters", [])
    for ch in chapters:
        ch.setdefault("status", "planned")
        if ch["status"] == "drafted":
            live_state["last_completed_chapter"] = max(
                live_state["last_completed_chapter"], int(ch.get("chapter", 0))
            )

    foreshadowing = []
    for f in bp.get("foreshadowing", []):
        f_copy = dict(f)
        planted_in = int(f_copy.get("planted_in", 0) or 0)
        if planted_in > 0 and planted_in <= live_state["last_completed_chapter"]:
            f_copy.setdefault("status", "planted")
        else:
            f_copy.setdefault("status", "planned")
        foreshadowing.append(f_copy)

    ledger = {
        "schema_version": "1.0",
        "updated_at": now,
        "title": bp.get("title", ""),
        "cp_or_cast": bp.get("cp_or_cast", ""),
        "genre": bp.get("genre", "yuri_fanfic"),
        "world": bp.get("world", ""),
        "ooc_level": bp.get("ooc_level", 1),
        "planning_mode": bp.get("planning_mode", "full"),
        "archetype": bp.get("archetype", ""),
        "intimacy_curve": bp.get("intimacy_curve", "curve_a_slow_burn"),
        "pov_strategy": bp.get("pov_strategy", ""),
        "hard_bans": list(bp.get("hard_bans", [])),
        "four_gears": dict(bp.get("four_gears", {})),
        "live_state": live_state,
        "foreshadowing": foreshadowing,
        "chapters": chapters,
    }

    errors, warnings = validate_ledger(ledger)
    if errors and not args.force:
        print("❌ Blueprint validation failed:", file=sys.stderr)
        for e in errors:
            print(f"  - ERROR: {e}", file=sys.stderr)
        for w in warnings:
            print(f"  - WARN:  {w}", file=sys.stderr)
        return 1

    out_path = Path(args.ledger)
    _save_json(out_path, ledger)
    print(f"✅ Initialized state ledger: {out_path} ({len(chapters)} chapters)")
    for w in warnings:
        print(f"  ⚠️ WARN: {w}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    ledger = _load_json(Path(args.ledger))
    errors, warnings = validate_ledger(ledger)
    if errors:
        print("❌ Validation FAILED:")
        for e in errors:
            print(f"  - ERROR: {e}")
    else:
        print("✅ Validation PASSED (0 errors).")
    for w in warnings:
        print(f"  ⚠️ WARN: {w}")
    return 1 if errors else 0


def cmd_dispatch(args: argparse.Namespace) -> int:
    """
    Render a spoiler-isolated Single-Chapter Dispatch Card in Markdown.
    Strictly hides Ch > target_chapter plot twists, midpoint flips (if future),
    and final-chapter secret reveals!
    """
    ledger = _load_json(Path(args.ledger))
    target_num = int(args.chapter)
    chapters: List[Dict[str, Any]] = ledger.get("chapters", [])

    ch_map = {int(c.get("chapter", i + 1)): c for i, c in enumerate(chapters)}
    if target_num not in ch_map:
        print(f"❌ Chapter {target_num} not found in ledger.", file=sys.stderr)
        return 1

    ch = ch_map[target_num]
    prev_ch = ch_map.get(target_num - 1)
    live = ledger.get("live_state", {})

    lines: List[str] = []
    lines.append(f"# 第 {target_num} 章剧透隔离施工单：《{ch.get('title', '')}》")
    lines.append("")
    lines.append("> **交棒说明（给 `humanlike-fiction-draft` 写手）**：本施工单已做跨章剧透物理隔离。请**严格只写本章场景节拍**，严禁抢跑本章上限锁之外的后续剧情，严禁写前情提要总结段。")
    lines.append("")
    lines.append("## 一、基础设定与语域护栏")
    lines.append(f"- **作品与角色**：《{ledger.get('title', '')}》｜{ledger.get('cp_or_cast', '')}")
    lines.append(f"- **世界观与体裁**：{ledger.get('world', '')}（`{ledger.get('genre', '')}`）｜`OOC = {ledger.get('ooc_level', 1)}`")
    lines.append(f"- **本章固定视角（POV）**：**{ch.get('pov', '主视角')}**（严禁越权写出视角外角色的内心底牌！）")
    bans = ledger.get("hard_bans", [])
    if bans:
        lines.append(f"- **硬性禁区**：{'；'.join(bans)}")
    lines.append("")

    lines.append(f"## 二、截至第 {target_num - 1} 章的跨章实时状态快照（防吃书台账）")
    lines.append(f"- **当前关系/亲密刻度**：{live.get('intimacy_stage', '')}")
    addr = live.get("address_terms", {})
    if addr:
        addr_str = " ｜ ".join(f"`{k}`: {v}" for k, v in addr.items())
        lines.append(f"- **当前称呼状态**：{addr_str}")
    props = live.get("active_props_and_marks", [])
    if props:
        lines.append("- **在场器物 / 身体痕迹 / 现存契约**：")
        for p in props:
            lines.append(f"  - {p}")
    blinds = live.get("character_blind_spots", {})
    if blinds:
        lines.append("- **当前信息差盲区（视角角色尚不知情或双方互瞒，严禁无故提前戳破）**：")
        for k, v in blinds.items():
            lines.append(f"  - `{k}`：{v}")

    # Active foreshadowing planted before target_num (without revealing future payoff details!)
    open_fs = [
        f for f in ledger.get("foreshadowing", [])
        if int(f.get("planted_in", 9999)) < target_num and f.get("status") != "paid_off"
    ]
    due_fs = [
        f for f in ledger.get("foreshadowing", [])
        if int(f.get("planted_in", 0)) == target_num or int(f.get("payoff_in", 0)) == target_num
    ]
    if open_fs:
        lines.append("- **前文已埋在场伏笔（保持前后细节一致）**：")
        for f in open_fs:
            lines.append(f"  - `[{f.get('id')}]` {f.get('desc')}")

    if prev_ch:
        lines.append("")
        lines.append(f"## 三、上一章（第 {target_num - 1} 章）末尾断口与无缝开篇要求")
        lines.append("- **续章开篇铁律（实证 `0/115` 提要开局）**：**严禁写“距离昨晚/上次已经过去了X天，这几天里……”总结段！** 第一句必须直接切入具体感官动作、器物画面或紧咬下方上章断口。")
        excerpt = str(prev_ch.get("ending_excerpt", "")).strip() or str(prev_ch.get("cliffhanger", "")).strip()
        if excerpt:
            lines.append("- **上章结尾断口**：")
            for qline in excerpt.splitlines():
                lines.append(f"  > {qline}")

    lines.append("")
    lines.append(f"## 四、第 {target_num} 章专属施工任务（建议字数：3,000～4,800 字）")
    lines.append(f"- **主场景切面**：{ch.get('venue', '')}")
    if ch.get("external_pressure"):
        lines.append(f"- **外部施压 / 新变量**：{ch.get('external_pressure')}")
    lines.append(f"- **本章核心事件**：{ch.get('core_event', '')}")
    beats = ch.get("scene_beats", [])
    if beats:
        lines.append("- **分幕场景节拍（只做透以下节拍，禁走马灯加戏）**：")
        for idx, b in enumerate(beats, 1):
            lines.append(f"  {idx}. {b}")
    if due_fs:
        lines.append("- **本章伏笔埋设 / 回收指令**：")
        for f in due_fs:
            op = "【本章新埋】" if int(f.get("planted_in", 0)) == target_num else "【本章回收兑现】"
            lines.append(f"  - {op} `[{f.get('id')}]`：{f.get('desc')}")
    lines.append(f"- **本章必须达成的不可逆位移**：{ch.get('irreversible_delta', '')}")
    lines.append("")
    lines.append("## 五、本章上限硬锁与断章钩子（严禁越界早泄！）")
    lines.append(f"- **🔒 本章上限硬锁（Stage-Boss Ceiling）**：**{ch.get('ceiling_lock', '')}**")
    lines.append(f"- **🪝 章末断章落点（Rough-Edge Cliffhanger）**：{ch.get('cliffhanger', '')}（停在具体动作、物证或半句台词上，零抒情升华）")

    output_md = "\n".join(lines) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_md, encoding="utf-8")
        print(f"✅ Wrote spoiler-isolated dispatch card for Ch {target_num:02d} -> {out_path}")
    else:
        print(output_md)
    return 0


def cmd_complete_chapter(args: argparse.Namespace) -> int:
    ledger_path = Path(args.ledger)
    ledger = _load_json(ledger_path)
    target_num = int(args.chapter)

    found = False
    for ch in ledger.get("chapters", []):
        if int(ch.get("chapter", -1)) == target_num:
            ch["status"] = "drafted"
            if args.ending_excerpt:
                ch["ending_excerpt"] = args.ending_excerpt
            found = True
            break
    if not found:
        print(f"❌ Chapter {target_num} not found in ledger.", file=sys.stderr)
        return 1

    live = ledger.setdefault("live_state", {})
    live["last_completed_chapter"] = max(int(live.get("last_completed_chapter", 0)), target_num)
    if args.set_stage:
        live["intimacy_stage"] = args.set_stage

    addr = live.setdefault("address_terms", {})
    for pair in args.set_address or []:
        if "=" not in pair:
            print(f"❌ Invalid --set-address '{pair}' (expected 'A->B=称呼')", file=sys.stderr)
            return 1
        k, v = pair.split("=", 1)
        addr[k.strip()] = v.strip()

    marks: List[str] = live.setdefault("active_props_and_marks", [])
    for rm in args.remove_mark or []:
        marks[:] = [m for m in marks if rm not in m]
    for am in args.add_mark or []:
        if am not in marks:
            marks.append(am)

    blinds = live.setdefault("character_blind_spots", {})
    for bpair in args.set_blind_spot or []:
        if "=" not in bpair:
            print(f"❌ Invalid --set-blind-spot '{bpair}' (expected 'Key=Desc')", file=sys.stderr)
            return 1
        k, v = bpair.split("=", 1)
        if v.strip():
            blinds[k.strip()] = v.strip()
        else:
            blinds.pop(k.strip(), None)

    fs_list: List[Dict[str, Any]] = ledger.setdefault("foreshadowing", [])
    for f in fs_list:
        if int(f.get("planted_in", 0)) == target_num and f.get("status") == "planned":
            f["status"] = "planted"
    for pid in args.payoff or []:
        for f in fs_list:
            if f.get("id") == pid:
                f["status"] = "paid_off"
                f["paid_off_in"] = target_num

    for new_f in args.plant or []:
        if ":" not in new_f:
            print(f"❌ Invalid --plant '{new_f}' (expected 'ID:Description')", file=sys.stderr)
            return 1
        fid, fdesc = new_f.split(":", 1)
        fs_list.append(
            {"id": fid.strip(), "desc": fdesc.strip(), "planted_in": target_num, "status": "planted"}
        )

    ledger["updated_at"] = datetime.now(timezone.utc).isoformat()
    _save_json(ledger_path, ledger)
    print(f"✅ Updated ledger after completing Ch {target_num:02d}: {ledger_path}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    ledger = _load_json(Path(args.ledger))
    live = ledger.get("live_state", {})
    chapters = ledger.get("chapters", [])
    drafted = sum(1 for c in chapters if c.get("status") == "drafted")

    print(f"📚 《{ledger.get('title')}》 ({ledger.get('cp_or_cast')})")
    print(f"   Progress: {drafted}/{len(chapters)} chapters drafted | Mode: {ledger.get('planning_mode')} | Curve: {ledger.get('intimacy_curve')}")
    print(f"   Current Stage: {live.get('intimacy_stage')}")
    print(f"   Address Terms: {live.get('address_terms')}")
    print("   Chapters:")
    for c in chapters:
        mark = "✅" if c.get("status") == "drafted" else "📝"
        flip = " [⚡MIDPOINT FLIP]" if c.get("is_midpoint_flip") else ""
        print(f"     {mark} Ch {int(c.get('chapter', 0)):02d} 《{c.get('title')}》 ({c.get('pov')}) — {c.get('venue')}{flip}")
    open_fs = [f for f in ledger.get("foreshadowing", []) if f.get("status") == "planted"]
    if open_fs:
        print("   Open Planted Foreshadowing:")
        for f in open_fs:
            print(f"     - [{f.get('id')}] (Ch {f.get('planted_in')} -> Ch {f.get('payoff_in', '?')}): {f.get('desc')}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Deterministic cross-chapter state ledger & spoiler-isolated dispatcher.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize state_ledger.json from outline_blueprint.json")
    p_init.add_argument("--blueprint", required=True, help="Path to outline_blueprint.json")
    p_init.add_argument("--ledger", required=True, help="Output path for state_ledger.json")
    p_init.add_argument("--force", action="store_true", help="Write ledger even if validation reports errors")
    p_init.set_defaults(func=cmd_init)

    p_val = sub.add_parser("validate", help="Validate anti-treadmill & midpoint structure of state_ledger.json")
    p_val.add_argument("--ledger", required=True, help="Path to state_ledger.json")
    p_val.set_defaults(func=cmd_validate)

    p_disp = sub.add_parser("dispatch", help="Export spoiler-isolated Markdown dispatch card for Chapter K")
    p_disp.add_argument("--ledger", required=True, help="Path to state_ledger.json")
    p_disp.add_argument("--chapter", type=int, required=True, help="Target chapter number (1-based)")
    p_disp.add_argument("--out", help="Optional output markdown file path")
    p_disp.set_defaults(func=cmd_dispatch)

    p_comp = sub.add_parser("complete-chapter", help="Mark Chapter K drafted and update live cross-chapter state")
    p_comp.add_argument("--ledger", required=True, help="Path to state_ledger.json")
    p_comp.add_argument("--chapter", type=int, required=True, help="Completed chapter number")
    p_comp.add_argument("--ending-excerpt", help="Last 2-3 paragraphs of the completed chapter for seamless hook")
    p_comp.add_argument("--set-stage", help="Updated relationship/intimacy stage")
    p_comp.add_argument("--set-address", action="append", help="Update address term 'A->B=称呼' (repeatable)")
    p_comp.add_argument("--add-mark", action="append", help="Add active prop/physical mark (repeatable)")
    p_comp.add_argument("--remove-mark", action="append", help="Substring of prop/mark to remove (repeatable)")
    p_comp.add_argument("--set-blind-spot", action="append", help="Update blind spot 'Key=Desc' (empty Desc removes)")
    p_comp.add_argument("--plant", action="append", help="Plant new unplanned foreshadowing 'ID:Desc'")
    p_comp.add_argument("--payoff", action="append", help="Mark foreshadowing ID as paid_off")
    p_comp.set_defaults(func=cmd_complete_chapter)

    p_stat = sub.add_parser("status", help="Show current serial progress & active state")
    p_stat.add_argument("--ledger", required=True, help="Path to state_ledger.json")
    p_stat.set_defaults(func=cmd_status)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
