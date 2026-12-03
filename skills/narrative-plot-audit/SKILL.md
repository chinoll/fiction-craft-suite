---
name: narrative-plot-audit
description: >-
  Objective, zero-priming Whole-Story Plot Tension & Macro Causal Arc Audit (Pillar 4)
  for Chinese fiction, empirically calibrated on 140 real works (90 Human across LOFTER/LN/Qidian/Classics
  vs 50 Bare & Stealth v2 AI). Decouples blind 4-link `[Sxxx]` causal extraction and 4-Gate
  mutually exclusive classification (`UNFINISHED_SLICE | PSEUDO_TENSION L1-L4 | GENUINE_PEAK P1-P6 | HONEST_NEUTRAL`)
  from deterministic zero-LLM Scheme A 0-100 scoring (`score_plot_tension_v2.py`), plus
  Regime A hard logic/knowledge-boundary checks and multi-run Fleiss' Kappa verification.
---

# 全篇剧情张力与宏观因果结构审计 Skill（V3.0 · 支柱 4 实证校准版）

本 Skill 负责四维正交评价体系中的 **支柱 4（全篇级剧情张力与宏观因果弧线分析）**，严格将**「Agent 离散客观取证」**与**「零 LLM 确定性方案 A 数值映射」**彻底解耦，并经 **140 篇跨体裁真实样本（90 篇人类同人/轻小说/起点/名著 + 50 篇裸写及 `Stealth v2` 隐身 AI）** 实证校准验证（盲测 AI 高张力正峰混入率 **`0.0%`**，冲突型 AI 伪张力捕获率 **`100%`**）。

---

## 一、 三条绝对正交红线（严禁与支柱 1/2/3 串味！）

1. **全篇宏观事件因果粒度**：以整篇文章的宏观事件因果弧线为唯一评判单位，严禁拆碎成局部段落打分。
2. **硬性屏蔽文笔、器物颗粒度与静态篇幅占比**：
   - 严禁因辞藻考究、行业工序细节或器物动作逼真拔高张力（那是支柱 3 管辖范围）；亦严禁因通篇大白话、台本格式或荒诞喜剧画风压低张力；
   - 严禁统计环境描写、独白或回忆字数占比（那是支柱 2 `SPIN` 管辖范围）；旧事回忆仅在**实质改变当前抉择代价、构成生死/认知反讽或完成延迟清算**时计入因果链。
3. **强显著性门控与诚实中性原则**：
   - 一切正峰（`P1~P6`）与伪张力病灶（`L1~L4`）必须绑定具体 `[Sxxx]` 原文行动/台词/物证锚点；
   - 本未架设冲突噱头的平顺日常、坦诚照料或市井劳作白描，必须诚实归入中性的 **`HONEST_NEUTRAL`（45~58 分）**，既不强行拔高，也不诬判为伪张力。

---

## 二、 核心四步标准执行协议

### Step 1：无损按句编号脱敏预处理（100% 保留原文正文一字不改）
运行确定性零 LLM 脚本剥离非正文元数据（标题栏/作者/热度/提示词头），输出按句编号的 `[S001]..[SNNN]` 文件（下方 `<skill_dir>` 指本 `SKILL.md` 所在目录）：
```bash
python "<skill_dir>/../fiction-paragraph-diagnose/scripts/score_info_beat_v2.py" \
  --prep <raw_story.md> \
  --out-numbered <work_dir>/doc_01.txt
```
*(注意：`<work_dir>` 与文件名严禁出现 `ai`、`human`、`v2` 等来源标签！)*

### Step 2：派发空白上下文隔离 `self` Subagent 执行全篇取证与四门瀑布流归类
通过 `invoke_subagent`（`TypeName: "self"`）启动独立空白上下文分析员：
1. **分两段完整读取零暗示评价标准与 4 篇完整全文 Few-Shot 锚点** `<skill_dir>/references/plot_tension_annotator_v2.md`（第一次 `read_file` 设 `StartLine=1, EndLine=400`，第二次设 `StartLine=401, EndLine=753`，确保绕过单次 46KB 字节截断、一字不漏读完全部规则、4 篇完整未删节参考全文及底部 5 条一致性自检铁律）；
2. **完整读取 `<work_dir>/doc_01.txt`**；
3. **先立四环证据（`r1_hook_anchor → r2_resistance_anchor → r3_turn_anchor → r4_aftermath_anchor`）与三轴力学布尔核查（`stakes / asymmetry / deflection` $\in \{\text{"YES"},\text{"NO"}\}$），再按严格顺序走四门互斥瀑布流**：
   - **Gate 1 (`UNFINISHED_SLICE`)**：核心主钩子尚未进入任何正面交锋即完结（`r3_turn_anchor == "NONE"`）；若篇内已完成至少一轮核心碰撞/反噬/揭底，哪怕章末留钩或尾声残损（仅标 `trailing_truncation: true`），一律进入 Gate 2；
   - **Gate 2 (`PSEUDO_TENSION` · `L1~L4` 一票否决)**：R1 架设推拉/意外/吃醋/误会/危局主线、`deflection == "NO"`，且命中：
     - `L1`：**封闭安全屋琐事传送带与预制同向假博弈**（连续借 `≥2` 处无实质伤害的物理小意外充当肢体升温传送带，或摆出假要挟/假吃醋架势但早已备妥同向妥协/宠溺方案，配透明浅层嘴硬）；
     - `L2`：**零盲区镜像对称互宠与假问罪真互吹闭环**（无真实决裂代价下的 1:1 对仗摊牌、50:50 替对方扛责互夸）；
     - `L3`：**高危/奇诡立靶与零受挫单向顺风局**（紧迫死线/危局/残酷规则下寥寥数句全场倒戈、未经铺垫话术令对手当场自爆、零代价全身而退）；
     - `L4`：**虚张声势伪钩子与零交锋秒蒸发 / 单轮说教复位**（外部载体自动泄底、偷听独白自动招供、数秒亮现成记录澄清、单轮励志说教秒愈合严肃冲突）；
   - **Gate 3 (`GENUINE_PEAK` · `P1~P6`)**：`deflection == "YES"` 且（`stakes == "YES"` 或 `asymmetry == "YES"`），凭 `≥2` 处硬 `[Sxxx]` 锚点落入 6 大正峰之一：
     - `P1`：信息差悬崖、双向相反前提错频、算计反噬或收官意外二次失控；
     - `P2`：关系悬置刺痛、立誓戒断自我背叛死循环、或占理/理亏 180° 主导权倒转；
     - `P3`：`≥2~3` 轮受挫/荒诞套娃递进蓄压 + 临界顶点硬性急刹破梗；
     - `P4`：零争吵冰山扣留 + 单一精确物证/数字差额单点破防，或死后迟来真相不可逆反讽；
     - `P5`：温馨基调零缓冲骤切致命断崖、跨层戏中戏/毒誓应谶、或伪终局元叙事掀桌；
     - `P6`：绝境核心底牌突然剥夺 + 致命规则下一步错即死实战反制；
   - **Gate 4 (`HONEST_NEUTRAL`)**：诚实平顺日常归档，必填 `local_real_stakes`（`"YES"|"NO"`）与 `state_transition`（`"YES"|"NO"`）。
4. 将纯合法 JSON 写入 `<work_dir>/tension_ann.json`。

### Step 3：确定性零 LLM 方案 A 数值映射（`0~100` 分档阶梯分 + 不变量强校验）
运行 `scripts/score_plot_tension_v2.py` 自动校验 5 条数学不变量并输出方案 A 最终得分与诊断码：
```bash
python "<skill_dir>/scripts/score_plot_tension_v2.py" \
  --score-json <work_dir>/tension_ann.json
```

| `primary_verdict` | 客观离散槽位条件 | 方案 A 得分 | `tier_code` | 改稿行动指引 |
| :--- | :--- | :---: | :--- | :--- |
| **`UNFINISHED_SLICE`** | `r3_turn_anchor == "NONE"` | **`None` (`N/A`)** | `UNFINISHED_NA` | 样本未进入主冲突交锋，豁免完结张力统计 |
| **`PSEUDO_TENSION`** | `L1~L4` 且三轴全 `"NO"` | **`10`** | `PSEUDO_L1..L4` | **结构性红牌**：必须重构因果链（见下方处方） |
| **`PSEUDO_TENSION`** | `L1~L4` 且至少 1 轴 `"YES"` | **`18`** | `PSEUDO_L1..L4` | **结构性红牌**：补入真实受挫代价与非线性偏折 |
| **`HONEST_NEUTRAL`** | `local_real_stakes="NO", state_transition="NO"` | **`45`** | `NEUTRAL_STATIC` | 静态日常切片（若原意写剧情冲突则需补钩子与偏折） |
| **`HONEST_NEUTRAL`** | `local_real_stakes="NO", state_transition="YES"` | **`52`** | `NEUTRAL_TRANSITION` | 健康平顺日常推进（适合明确要求清淡日常的需求） |
| **`HONEST_NEUTRAL`** | `local_real_stakes="YES"` | **`58`** | `NEUTRAL_STAKES` | 含真实痛感底色的克制线性叙事 |
| **`GENUINE_PEAK`** | 单峰达标（`deflection="YES"` + 另 1 轴 `"YES"`） | **`82`** | `PEAK_P1..P6` | 优秀高张力结构，通过门禁 |
| **`GENUINE_PEAK`** | 单峰达标且三轴全 `"YES"` | **`90`** | `PEAK_P1..P6` | 强张力闭环，通过门禁 |
| **`GENUINE_PEAK`** | 独立双峰叠加（`secondary_peak_id != null`） | **`95`** | `PEAK_Pa+Pb` | 顶级复合张力结构，通过门禁 |

### Step 4：（可选）高置信度 3 轮一致性检验与长篇硬逻辑补充核查
- **多轮一致性（Fleiss' $\kappa$）**：对关键基准评测，可并行启动 3 个隔离 Subagent 输出 `run1/run2/run3`，直接调用 `score_plot_tension_v2.py` 内的 `fleiss_kappa()` 验证跨轮稳定性。
- **长篇硬逻辑与知识越界核查（> 8,000 字）**：可结合 `references/methodologies_and_human_baselines.md` 与 `scripts/eval_plot_skill.py` 额外排查跨章时间线矛盾、道具凭空消失与角色知识越界（`Regime A hard_errors`）。
