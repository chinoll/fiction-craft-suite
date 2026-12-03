---
name: fiction-paragraph-diagnose
description: >-
  Zero-priming blind Micro-Beat Effective Information (Pillar 2, Fleiss' Kappa = 0.830)
  & Meso Scene-Block Description Craft (Pillar 3, AUROC = 0.885) diagnostic suite for
  Chinese fiction. Strictly decouples blind discrete annotation (`ADVANCE/BRIDGE/SPIN/CRAMMED`
  and `ORGANIC_HIGH/NEUTRAL/OVER_STAGED/CLICHE_DEGEN`) from deterministic zero-LLM Python
  scoring (`score_info_beat_v2.py`, `score_desc_craft_v2.py`) and unified zero-priming
  glossary (`annotation_glossary.md`).
---

# 中文小说「有效信息量 (支柱 2) + 场景块描写机理 (支柱 3)」零暗示双核诊断 Skill（V2.1）

本 Skill 严格遵循**「零身份暗示盲标 + 100% 确定性零 LLM 脚本计分」**解耦架构，负责四维正交检测体系中的 **支柱 2（句群有效信息量）** 与 **支柱 3（粗粒度场景块描写机理）**，配套跨题材通用名词定义总表 `references/annotation_glossary.md`（供标注与审核 Agent 直接查阅），精准定位精确到句子编号 `[Sxxx]` 的局部改稿处方：

| 诊断核 | 粒度与职责 | 零暗示盲标提示词与词表 | 零 LLM 确定性评分脚本 | 实证校准基线与门禁线 |
| :--- | :--- | :--- | :--- | :--- |
| **支柱 2 · 有效信息量 (`Beat V2`)** | 按语义焦点切分连续句群，专抓 **无增量感官慢镜/情绪双报 (`SPIN`)** 与 **多焦填鸭过载 (`CRAMMED`)** | `references/info_beat_annotator_v2.md`<br>`references/annotation_glossary.md` | `scripts/score_info_beat_v2.py` | 50 篇人类 vs 30 篇对比（3 轮 $\kappa=0.830$）：人类 `ADVANCE=94.0%, SPIN=2.1%, CRAMMED=0.6%`；**门禁：`SPIN ≤ 10%` 且 `CRAMMED = 0%`** |
| **支柱 3 · 描写机理 (`Craft V2`)** | 按粗粒度场景块（每篇 `8~16` 块）评判动作/心理/环境，专抓 **套路退化/二元反差解释冗余 (`CLICHE_DEGEN`)** 与 **一次性杂物清单/监控分镜/书面条目过载 (`OVER_STAGED`)** | `references/desc_craft_annotator_v2.md`<br>`references/annotation_glossary.md` | `scripts/score_desc_craft_v2.py` | 20 篇盲测（AUROC `0.885`）：真实人类 **`NEUTRAL=79.4%`、`ORGANIC_HIGH=16.6%`、`OVER_STAGED=0.0%`**；**门禁：`OVER_STAGED ≤ 10%`、`CLICHE ≤ 12%`、`负向总和 < 20%`** |

---

## 标准三步执行协议（严禁写手自评，强制隔离盲标！）

### Step 1：无损按句编号预处理（零 LLM，100% 保留原文正文一字不改）
运行 `scripts/score_info_beat_v2.py --prep` 自动剥离文件头尾非正文元数据（如标题栏/热度栏），将纯正文切分为 `[S001]..[SNNN]` 原子句文件（下方 `<skill_dir>` 指本 `SKILL.md` 所在目录）：
```bash
python "<skill_dir>/scripts/score_info_beat_v2.py" \
  --prep <raw_draft.md> \
  --out-numbered <work_dir>/numbered_sents.txt
```
> **脱敏铁律**：`<work_dir>` 与文件名严禁包含 `ai`、`human`、`stealth`、`v2` 等来源暗示词（统一使用如 `doc_01/numbered_sents.txt`）。

### Step 2：并发启动 2 个空白上下文隔离 `self` Subagent 执行纯客观盲标
通过 `invoke_subagent`（`TypeName: "self"`）并行派发两个互不可见的空白上下文标注员（**严禁在指令中透露文本是草稿、AI 还是人类作品**）：

1. **Subagent A（支柱 2 · 句群有效信息量标注员）**：
   - 只读 `<skill_dir>/references/info_beat_annotator_v2.md` 与 `<work_dir>/numbered_sents.txt`；
   - 按 `META | ADVANCE | BRIDGE | SPIN | CRAMMED` 完成 `1..N` 连续无损切分，将纯 JSON 写入 `<work_dir>/info_beats.json`。

2. **Subagent B（支柱 3 · 场景块描写机理标注员）**：
   - 只读 `<skill_dir>/references/desc_craft_annotator_v2.md` 与 `<work_dir>/numbered_sents.txt`；
   - 按粗粒度场景块（每块通常 `6~25` 句，严禁逐句碎切！）标注 `dom_mode` 与 `craft_label`（`NEUTRAL | ORGANIC_HIGH | OVER_STAGED | CLICHE_DEGEN`）及全篇 `ACT / PSY / ENV` 定性（缺席标 `NA`），将纯 JSON 写入 `<work_dir>/desc_craft.json`。

### Step 3：确定性零 LLM 脚本计分与导出精确 `[Sxxx]` 手术处方
```bash
python "<skill_dir>/scripts/score_info_beat_v2.py" \
  --numbered <work_dir>/numbered_sents.txt \
  --ann <work_dir>/info_beats.json

python "<skill_dir>/scripts/score_desc_craft_v2.py" \
  --numbered <work_dir>/numbered_sents.txt \
  --ann <work_dir>/desc_craft.json
```

---

## 核心实证判读铁律（审核与回传改稿时必遵，详见 `references/annotation_glossary.md`）

1. **`NEUTRAL`（约 75%~85%）是真实人类叙事的健康底色，严禁强迫症式段段炫技！**
   - 实证显示，去除表面套词后的隐身 AI 最致命的二阶破绽正是 **`OVER_STAGED`（平均 `23.0%`，最高超 `50%`，人类为 `0.0%`）**：为了显得细节丰富，在无核心增量的过渡段内密集罗列单次消耗型杂物清单、监控式动作拆帧鼓点或生硬的“第一条、第二条”书面条目。
   - 改稿遇到 `OVER_STAGED` 处方时，**做减法而非做加法，且严禁把句子拆碎**：直接砍掉一次性杂物清单与拆解式微动作连词，将保留的主干动作顺势合并回 `35~55` 字连贯自然段，让过渡场景大大方方回到平实的 `NEUTRAL`！
2. **高阶亮点 `ORGANIC_HIGH` 贵精不贵多（全篇 1~2 处点睛即可）**：
   - 真正的 `ORGANIC_HIGH` 来自**反常动作/器物状态只演不解释**、**自由间接引语前句立牌坊后句平淡自我拆台**、或**严肃/专业语体一本正经推演荒诞小事**，绝非堆砌形容词。
3. **遇到 `SPIN`、`CRAMMED` 与 `CLICHE_DEGEN` 的精准手术**：
   - `SPIN`（原地空转）：整块删掉换任意路人皆成立的无增量感官慢镜，以及刚演完动作紧跟的那句抽象动机翻译，将上下文合并为连贯段落；
   - `CLICHE_DEGEN`（套路与解释冗余）：清洗程式化五官生理套词、无交互空镜，以及“不是A而是B / 表面如何身体却如何”二元反差总结句；
   - `CRAMMED`（填鸭过载）：单段仅留 1 项绑定当下行动的设定，其余背景前史拆入后续具体行动交互与对白中自然带出。
