# Fiction Craft Suite（中文小说母语质感写作与长篇情节套件）

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

`fiction-craft-suite` 是一套面向 **中文小说、百合同人（Pure Yuri）、日系轻小说、类型网文与现代写实小说** 的 Agent 创作、长篇连载情节规划与实证盲测插件套件。

套件内所有母语造句规则、连载推进结构与诊断门禁均校准自 **1,070 篇（360 万字）真实人类中文小说**、**997 篇真实人类百合同人** 及 **16 部（131 章 / 53.6 万字）真实人类多章连载长篇**，采用「**Idea 生产 / 长篇大纲 / 单章起草三层解耦 + 零坏样例负向污染 + 分体裁语域隔离 + 跨章剧透物理隔离台账 + 零 LLM 确定性脚本**」架构。

---

## 包含的 6 个核心 Skill

| Skill 名称 | 目录路径 | 核心职责 |
| :--- | :--- | :--- |
| **`humanlike-fiction-draft`** | `skills/humanlike-fiction-draft/` | **核心母语质感正文起草**：含通用母语底座（`1,070 篇` 实测统计表、九段语篇衔接法则）、四大分体裁专属指南（`yuri_fanfic_guide.md`、`light_novel_guide.md`、`web_novel_guide.md`、`literary_realism_guide.md`）、独立贴贴微观导演指南（`tietie_guide.md`）及纯人类按需案例库 |
| **`longform-plot-architect`** | `skills/longform-plot-architect/` | **长篇连载情节设计与分章大纲规划（`1 → N 章`）**：与脑洞生产完全解耦；接收现成一句话 Idea 或已写首章，盘点四颗推进齿轮，配置「50% 中点拆壳换轨」与「慢热破壁 / 先越界后沉沦」双轴曲线，并通过 `state_ledger.py` 管理跨章台账与剧透隔离式《单章施工单》 |
| **`creative-idea-divergent`** | `skills/creative-idea-divergent/` | **纯 `0 → 1` 反坍缩脑洞进化引擎**：没点子时使用；基于两层负采样探雷、跨世界观 5 轴脱壳基因池（`seed_pool.json`）、交叉变异算子与 `OOC 0~3` 标尺，多轮交互产出精悍《核心脑洞种子卡》 |
| **`fiction-paragraph-diagnose`** | `skills/fiction-paragraph-diagnose/` | **微观有效信息量（支柱 2）与场景块描写机理（支柱 3）盲测诊断**：将空白上下文盲标（抓 `SPIN / CRAMMED / OVER_STAGED / CLICHE_DEGEN`）与确定性 Python 计分彻底解耦 |
| **`narrative-plot-audit`** | `skills/narrative-plot-audit/` | **全篇剧情张力与宏观因果弧线审计（支柱 4）**：四环 `[Sxxx]` 取证 + 四门互斥瀑布流（精准拦截 `L1~L4` 伪张力，锚定 `P1~P6` 真张力正峰）+ 零 LLM 方案 A 计分 |
| **`seed-pool-distill`** | `skills/seed-pool-distill/` | **创意基因脱壳蒸馏器**：将任意优秀人类作品逆向拆解为去人名、去时代设定的 5 轴可复用叙事基因并校验去重入库 |

---

## 安装方式

### 1. 作为 Antigravity 全局插件安装（推荐，包含全部 6 个 Skill）
将本仓库克隆至全局插件目录，无需重启即可自动加载：

```bash
# macOS / Linux
git clone https://github.com/chinoll/fiction-craft-suite.git ~/.gemini/config/plugins/fiction-craft-suite

# Windows (PowerShell)
git clone https://github.com/chinoll/fiction-craft-suite.git "$HOME\.gemini\config\plugins\fiction-craft-suite"
```

### 2. 按需单独导入指定 Skill（适用于项目级 `.agents/skills/`）
每个 Skill 均可独立复制到目标工作区的 `.agents/skills/<skill-name>`（例如仅复制 `humanlike-fiction-draft` 与 `longform-plot-architect`）。

---

## 快速使用指南（三层解耦流水线）

1. **已有 Idea 或已写第 1 章 → 规划长篇连载大纲并逐章起草**：
   > `请用 longform-plot-architect 帮我把这个点子（或第 1 章）规划成 10 章连载大纲` → 拍板主线与分章表后导出《第 k 章施工单》 → `用 humanlike-fiction-draft 按施工单起草本章正文`

2. **还没灵感 → 纯 `0 → 1` 找反套路脑洞**：
   > `请用 creative-idea-divergent 帮我构思一个反套路纯百脑洞` → 产出《核心脑洞种子卡》后，长篇转交 `longform-plot-architect`，短篇直交 `humanlike-fiction-draft`。

3. **单章 / 短篇直接起草（可附个人喜爱的正面参考文风）**：
   > `请使用 humanlike-fiction-draft 技能，结合我附上的正面参考小说文风，起草正文：[设定]`

4. **分支版本说明**：
   - **`master`（默认推荐，`v2.5.0`）**：完整实证版——集成长篇大纲架构师、`1,070 篇` 与 `997 篇百合` 统计基线表、V2 通用母语骨法、V3 纯百留白精粹与按需案例库；
   - **`v2-lineage`（`v2.1`）**：自包含双指南极短快切版。可通过 `git checkout v2-lineage` 切换体验。

---

## 开源协议

本项目基于 **[GNU General Public License v3.0 (GPLv3)](./LICENSE)** 开源发布。
