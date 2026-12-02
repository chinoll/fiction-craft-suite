#!/usr/bin/env python3
"""
World-Agnostic 5-Axis Seed Pool Sampler, Crossover & Mutation Engine
for the `creative-idea-divergent` Skill.

Subcommands:
  sample : Draw 4 orthogonal recipes (2 cold native + 1 crossover + 1 mutated)
  breed  : Interactive Gen-2 targeted crossover/mutation from user-liked genes
  add    : Merge newly distilled genes into seed_pool.json (cluster dedup)
  stats  : Inspect gene pool coverage across axes, genres & OOC levels
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import re
import sys
from collections import Counter

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
POOL_PATH = SKILL_DIR / "references" / "seed_pool.json"
AXES = ["A_space", "B_mechanic", "C_form", "D_dynamics", "E_residue"]
WORLDS = ["modern", "ancient", "fantasy", "scifi"]
# Deterministic zero-LLM check: era/genre-specific nouns that must NOT leak into world-agnostic abstract_core
ERA_LEAK_RE = re.compile(
    r"(微信|QQ|LINE|手机|电脑|耳机|高铁|地铁|宜家|外卖|网吧|电梯|监控|修仙|宗门|灵气|法宝|筑基|机甲|飞船|星舰|AI|芯片|赛博|魔法|魔杖|圣骑士|恶龙|皇帝|朝廷|衙门|丫鬟|少爷)"
)

MUTATION_OPS = {
    "M1_role_inversion": {
        "name": "M1 · 角色强弱位翻转",
        "instruction": "将原作常规的强势/弱势、主动/被动、发起者/受害者立场彻底对调，让平时占上风的一方陷入窘境、平时弱势/呆萌的一方意外掌握主动权。",
    },
    "M2_scale_extreme": {
        "name": "M2 · 赌注尺度极端化",
        "instruction": "二选一极端化冲突尺度：① 极度微观化（整场修罗场或拉扯竟只因半块特价甜点/三文钱/一根发绳爆发）；② 极度公共社死化（私密小误会意外广播到全校/全城/全舰围观）。",
    },
    "M3_hard_au_graft": {
        "name": "M3 · 异质世界观皮肤硬嫁接（Hard-AU）",
        "instruction": "故意保留跨时代/跨世界观容器的荒诞摩擦感，不把容器磨平为平庸日常，让原作人物带着原本的性格死穴硬撞进这个格格不入的世俗场域。",
    },
    "M4_targeted_ooc": {
        "name": "M4 · 单点人设反差爆改（Targeted OOC）",
        "instruction": "仅挑选其中一位角色的 1 个核心性格标签做戏剧化反转或放大（如高冷学霸私下极度抠门/黏人、三无少女写发癫日记），其余人设与关系羁绊保持锚定，制造高反差爽感。",
    },
}


def load_pool(path: pathlib.Path = POOL_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_pool(pool: dict, path: pathlib.Path = POOL_PATH) -> None:
    path.write_text(json.dumps(pool, ensure_ascii=False, indent=2), encoding="utf-8")


def filter_genes(genes: list[dict], max_ooc: int, ban_terms: list[str], preferred_tones: list[str]) -> list[dict]:
    out = []
    for g in genes:
        if g.get("ooc_min", 0) > max_ooc:
            continue
        blob = g.get("cluster", "") + " " + g.get("abstract_core", "")
        if any(b and b in blob for b in ban_terms):
            continue
        out.append(g)
    if not out:
        # Graceful fallback if filter was overly aggressive
        out = [g for g in genes if g.get("ooc_min", 0) <= max_ooc] or genes[:]
    # Weight: lower usage_count + tone match bonus
    scored = []
    for g in out:
        tone_hits = sum(1 for t in preferred_tones if t in g.get("tone_tags", []))
        weight = max(0.1, (1.0 / (1.0 + g.get("usage_count", 0))) * (1.0 + 0.6 * tone_hits))
        scored.append((g, weight))
    return scored


def weighted_pick(scored: list[tuple[dict, float]], used_clusters: set[str], rng: random.Random) -> dict:
    fresh = [(g, w) for g, w in scored if g["cluster"] not in used_clusters]
    cand = fresh if fresh else scored
    total = sum(w for _, w in cand)
    r = rng.random() * total
    acc = 0.0
    for g, w in cand:
        acc += w
        if acc >= r:
            return g
    return cand[-1][0]


def pick_skin(gene: dict, world: str, rng: random.Random, hard_au: bool = False) -> tuple[str, str]:
    skins = gene.get("world_skins", {})
    if hard_au or world == "hard_au":
        # Intentionally pick a contrasting world skin
        other = [w for w in WORLDS if w != world]
        w_key = rng.choice(other)
        return w_key, skins.get(w_key, gene["abstract_core"])
    w_key = world if world in skins else "modern"
    return w_key, skins.get(w_key, gene["abstract_core"])


def format_recipe(idx: int, mode: str, genes_by_axis: dict[str, dict], world: str, ooc: int, rng: random.Random, mutation_key: str | None = None) -> dict:
    hard_au = (world == "hard_au") or (mutation_key == "M3_hard_au_graft")
    slots = {}
    for ax in AXES:
        g = genes_by_axis[ax]
        skin_w, skin_txt = pick_skin(g, world, rng, hard_au=hard_au and ax in {"A_space", "B_mechanic", "C_form"})
        slots[ax] = {
            "id": g["id"],
            "cluster": g["cluster"],
            "abstract_core": g["abstract_core"],
            "projected_skin_world": skin_w,
            "projected_skin": skin_txt,
            "source_genres": g.get("source_genres", [])[:2],
        }
    rec = {
        "recipe_id": f"R{idx}",
        "mode": mode,
        "target_world": world,
        "ooc_level": ooc,
        "slots": slots,
        "mutation": MUTATION_OPS[mutation_key] if mutation_key else None,
    }
    return rec


def cmd_sample(args):
    pool = load_pool()
    rng = random.Random(args.seed) if args.seed is not None else random.Random()
    bans = [x.strip() for x in args.ban.split(",") if x.strip()] if args.ban else []
    tones = [x.strip() for x in args.tone.split(",") if x.strip()] if args.tone else []

    scored_by_ax = {ax: filter_genes(pool["axes"][ax], args.ooc, bans, tones) for ax in AXES}
    used_clusters = {ax: set() for ax in AXES}

    # Build 2 cold native orthogonal parent recipes
    parents = []
    for _ in range(2):
        p = {}
        for ax in AXES:
            g = weighted_pick(scored_by_ax[ax], used_clusters[ax], rng)
            p[ax] = g
            used_clusters[ax].add(g["cluster"])
        parents.append(p)

    # Recipe 3: Crossover child (swap B & E from Parent 2 into Parent 1, plus fresh C)
    child_cross = {
        "A_space": parents[0]["A_space"],
        "B_mechanic": parents[1]["B_mechanic"],
        "C_form": weighted_pick(scored_by_ax["C_form"], used_clusters["C_form"], rng),
        "D_dynamics": parents[0]["D_dynamics"],
        "E_residue": parents[1]["E_residue"],
    }
    used_clusters["C_form"].add(child_cross["C_form"]["cluster"])

    # Recipe 4: Fresh orthogonal + explicit Mutation operator
    child_mut = {}
    for ax in AXES:
        g = weighted_pick(scored_by_ax[ax], used_clusters[ax], rng)
        child_mut[ax] = g
        used_clusters[ax].add(g["cluster"])
    # Respect OOC=0 by avoiding M4_targeted_ooc and M3_hard_au_graft when OOC=0
    allowed_muts = ["M1_role_inversion", "M2_scale_extreme"] if args.ooc == 0 else list(MUTATION_OPS.keys())
    mut_key = rng.choice(allowed_muts)

    recipes = [
        format_recipe(1, "原生正交 #1 (冷门低使用优先)", parents[0], args.world, args.ooc, rng),
        format_recipe(2, "原生正交 #2 (完全不重叠簇)", parents[1], args.world, args.ooc, rng),
        format_recipe(3, "交叉子代 Crossover (R1空间/关系 × R2机制/残余)", child_cross, args.world, args.ooc, rng),
        format_recipe(4, f"变异子代 Mutation ({MUTATION_OPS[mut_key]['name']})", child_mut, args.world, args.ooc, rng, mutation_key=mut_key),
    ][: args.count]

    if args.record_usage:
        used_ids = {r["slots"][ax]["id"] for r in recipes for ax in AXES}
        for ax in AXES:
            for g in pool["axes"][ax]:
                if g["id"] in used_ids:
                    g["usage_count"] = g.get("usage_count", 0) + 1
        save_pool(pool)

    if args.json:
        print(json.dumps({"recipes": recipes}, ensure_ascii=False, indent=2))
        return

    print(f"=== 5 轴跨作品创意抽签与进化配方 (world={args.world} | OOC={args.ooc} | tone={tones or '任意'}) ===\n")
    for r in recipes:
        print(f"### [{r['recipe_id']}] {r['mode']}")
        for ax in AXES:
            s = r["slots"][ax]
            print(f"  - {ax:10s} [{s['id']}·{s['cluster']}]: {s['abstract_core']}  ==> 皮肤({s['projected_skin_world']}): 「{s['projected_skin']}」")
        if r["mutation"]:
            print(f"  * 强制变异算子: {r['mutation']['name']} — {r['mutation']['instruction']}")
        print()


def cmd_breed(args):
    """Gen-2 targeted crossover/mutation keeping user-locked gene IDs."""
    pool = load_pool()
    rng = random.Random(args.seed) if args.seed is not None else random.Random()
    id_map = {g["id"]: g for ax in AXES for g in pool["axes"][ax]}
    locked = {}
    for gid in [x.strip() for x in (args.lock or "").split(",") if x.strip()]:
        if gid in id_map:
            g = id_map[gid]
            locked[g["axis"]] = g

    bans = [x.strip() for x in (args.ban or "").split(",") if x.strip()]
    tones = [x.strip() for x in (args.tone or "").split(",") if x.strip()]
    scored_by_ax = {ax: filter_genes(pool["axes"][ax], args.ooc, bans, tones) for ax in AXES}
    used = {ax: {locked[ax]["cluster"]} if ax in locked else set() for ax in AXES}

    mut_choices = [args.mutate] if args.mutate in MUTATION_OPS else (["M1_role_inversion", "M2_scale_extreme"] if args.ooc == 0 else list(MUTATION_OPS.keys()))
    recipes = []
    for i in range(1, args.count + 1):
        genes = {}
        for ax in AXES:
            if ax in locked:
                genes[ax] = locked[ax]
            else:
                g = weighted_pick(scored_by_ax[ax], used[ax], rng)
                genes[ax] = g
                used[ax].add(g["cluster"])
        mk = mut_choices[(i - 1) % len(mut_choices)] if i >= 2 or args.mutate in MUTATION_OPS else None
        mode = f"二代定向繁殖 #{i} (锁定 {','.join(g['id'] for g in locked.values()) or '无'})"
        recipes.append(format_recipe(i, mode, genes, args.world, args.ooc, rng, mutation_key=mk))

    if args.json:
        print(json.dumps({"recipes": recipes}, ensure_ascii=False, indent=2))
        return
    print(f"=== 二代定向交叉变异配方 (锁定={list(locked.keys())} | world={args.world} | OOC={args.ooc}) ===\n")
    for r in recipes:
        print(f"### [{r['recipe_id']}] {r['mode']}")
        for ax in AXES:
            s = r["slots"][ax]
            mark = "🔒" if ax in locked else "🧬"
            print(f"  {mark} {ax:10s} [{s['id']}·{s['cluster']}]: {s['abstract_core']}  ==> 「{s['projected_skin']}」")
        if r["mutation"]:
            print(f"  * 变异算子: {r['mutation']['name']} — {r['mutation']['instruction']}")
        print()


def validate_gene(item: dict, idx: int = 0) -> list[str]:
    """Deterministic zero-LLM schema & de-skinning leakage validator."""
    errs = []
    if not isinstance(item, dict):
        return [f"[{idx}] 必须是 JSON 对象"]
    ax = item.get("axis")
    if ax not in AXES:
        errs.append(f"[{idx}] axis 非法: {ax!r}，必须为 {AXES}")
    cluster = str(item.get("cluster", "")).strip()
    if not (2 <= len(cluster) <= 14):
        errs.append(f"[{idx}] cluster 长度应在 2-14 字: {cluster!r}")
    core = str(item.get("abstract_core", "")).strip()
    if not (15 <= len(core) <= 75):
        errs.append(f"[{idx}] abstract_core 长度应在 15-75 字 (当前 {len(core)} 字): {core!r}")
    leaks = ERA_LEAK_RE.findall(core)
    if leaks:
        errs.append(f"[{idx}] abstract_core 疑似残留具体时代/世界观专词 {sorted(set(leaks))}，请脱壳为抽象表达")
    skins = item.get("world_skins")
    if not isinstance(skins, dict):
        errs.append(f"[{idx}] 缺少 world_skins 字典")
    else:
        for w in WORLDS:
            sv = str(skins.get(w, "")).strip()
            if not (6 <= len(sv) <= 45):
                errs.append(f"[{idx}] world_skins.{w} 长度应在 6-45 字: {sv!r}")
            elif sv == core:
                errs.append(f"[{idx}] world_skins.{w} 不可直接照抄 abstract_core")
    ooc = item.get("ooc_min")
    if ooc not in (0, 1, 2, 3):
        errs.append(f"[{idx}] ooc_min 必须为整数 0/1/2/3，当前: {ooc!r}")
    if not isinstance(item.get("tone_tags"), list) or not item["tone_tags"]:
        errs.append(f"[{idx}] tone_tags 必须为非空字符串列表")
    if not isinstance(item.get("source_genres"), list) or not item["source_genres"]:
        errs.append(f"[{idx}] source_genres 必须为非空体裁标签列表")
    return errs


def cmd_validate(args):
    new_items = json.loads(pathlib.Path(args.file).read_text(encoding="utf-8"))
    if isinstance(new_items, dict):
        new_items = [new_items]
    all_errs = []
    for i, item in enumerate(new_items):
        all_errs.extend(validate_gene(item, i))
    if all_errs:
        print(f"VALIDATION FAILED ({len(all_errs)} issues in {len(new_items)} items):")
        for e in all_errs:
            print("  -", e)
        sys.exit(1)
    print(f"VALIDATION PASS: {len(new_items)} genes passed schema & era-leakage checks.")


def cmd_add(args):
    pool = load_pool()
    new_items = json.loads(pathlib.Path(args.file).read_text(encoding="utf-8"))
    if isinstance(new_items, dict):
        new_items = [new_items]
    all_errs = []
    for i, item in enumerate(new_items):
        all_errs.extend(validate_gene(item, i))
    if all_errs and not args.force:
        print(f"ABORTED — {len(all_errs)} validation errors (fix JSON or pass --force):")
        for e in all_errs:
            print("  -", e)
        sys.exit(1)
    prefix = {"A_space": "A", "B_mechanic": "B", "C_form": "C", "D_dynamics": "D", "E_residue": "E"}
    added, merged = 0, 0
    for item in new_items:
        # Ensure external novel titles are never persisted into seed_pool.json
        item.pop("source_works", None)
        ax = item["axis"]
        existing = next((g for g in pool["axes"][ax] if g["cluster"] == item["cluster"]), None)
        if existing:
            existing["source_genres"] = sorted(set(existing.get("source_genres", [])) | set(item.get("source_genres", [])))
            existing["tone_tags"] = sorted(set(existing["tone_tags"]) | set(item.get("tone_tags", [])))
            merged += 1
        else:
            nid = f"{prefix[ax]}_{len(pool['axes'][ax]) + 1:03d}"
            item["id"] = nid
            item.setdefault("usage_count", 0)
            pool["axes"][ax].append(item)
            added += 1
    save_pool(pool)
    print(f"Seed pool updated: +{added} new genes, {merged} merged into existing clusters.")


def cmd_stats(args):
    pool = load_pool()
    print(f"=== Seed Pool Inventory (distilled from {pool.get('distilled_from_works', '?')} real human works) ===")
    total = 0
    ooc_c = Counter()
    for ax in AXES:
        gs = pool["axes"][ax]
        total += len(gs)
        for g in gs:
            ooc_c[g.get("ooc_min", 0)] += 1
        print(f"  {ax:12s}: {len(gs):2d} genes | sample clusters: {', '.join(g['cluster'] for g in gs[:6])}")
    print(f"  TOTAL: {total} unique world-agnostic genes | OOC_min dist: {dict(sorted(ooc_c.items()))}")


def main():
    ap = argparse.ArgumentParser(description="5-Axis World-Agnostic Seed Pool Engine")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("sample", help="Draw 4 orthogonal + crossover + mutated recipes")
    p1.add_argument("--world", default="modern", choices=["modern", "ancient", "fantasy", "scifi", "hard_au"])
    p1.add_argument("--ooc", type=int, default=1, choices=[0, 1, 2, 3])
    p1.add_argument("--tone", default="", help="Comma-separated preferred tones, e.g. 喜剧,反差")
    p1.add_argument("--ban", default="", help="Comma-separated banned clusters/keywords from Phase 1 scout")
    p1.add_argument("--count", type=int, default=4)
    p1.add_argument("--seed", type=int, default=None)
    p1.add_argument("--record-usage", action="store_true")
    p1.add_argument("--json", action="store_true")
    p1.set_defaults(func=cmd_sample)

    p2 = sub.add_parser("breed", help="Gen-2 targeted crossover/mutation locking user-liked gene IDs")
    p2.add_argument("--lock", required=True, help="Comma-separated gene IDs to lock, e.g. B_004,D_002")
    p2.add_argument("--world", default="modern", choices=["modern", "ancient", "fantasy", "scifi", "hard_au"])
    p2.add_argument("--ooc", type=int, default=1, choices=[0, 1, 2, 3])
    p2.add_argument("--tone", default="")
    p2.add_argument("--ban", default="")
    p2.add_argument("--mutate", default="auto", choices=["auto", "M1_role_inversion", "M2_scale_extreme", "M3_hard_au_graft", "M4_targeted_ooc"])
    p2.add_argument("--count", type=int, default=3)
    p2.add_argument("--seed", type=int, default=None)
    p2.add_argument("--json", action="store_true")
    p2.set_defaults(func=cmd_breed)

    p3 = sub.add_parser("add", help="Validate & merge newly distilled genes into seed_pool.json")
    p3.add_argument("file", help="Path to JSON gene or array of genes")
    p3.add_argument("--force", action="store_true", help="Bypass non-fatal validation checks")
    p3.set_defaults(func=cmd_add)

    p3v = sub.add_parser("validate", help="Deterministically validate distilled genes (zero-LLM)")
    p3v.add_argument("file", help="Path to JSON gene or array of genes")
    p3v.set_defaults(func=cmd_validate)

    p4 = sub.add_parser("stats", help="Show seed pool statistics")
    p4.set_defaults(func=cmd_stats)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
