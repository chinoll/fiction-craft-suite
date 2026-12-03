# Fiction Craft Suite（中文小说母语质感写作与反套路套件）

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

`fiction-craft-suite` 是一套面向 **中文小说、百合同人（Pure Yuri）、日系轻小说、类型网文与现代写实小说** 的 Agent 创作与实证盲测插件套件。

套件内所有母语造句规则、段落对白频率基线与诊断门禁均校准自 **1,070 篇（360 万字）真实人类中文小说**（含 **997 篇真实人类百合同人**），采用「**零坏样例负向污染 + 分体裁语域隔离 + 按需抽读真实人类原文切片 + 零 LLM 确定性计分脚本**」架构。

---

## 包含的 5 个核心 Skill

| Skill 名称 | 目录路径 | 核心职责 |
| :--- | :--- | :--- |
| **`humanlike-fiction-draft`** | `skills/humanlike-fiction-draft/` | **核心母语质感写作指南**：含通用母语底座（`1,070 篇` 实测统计表、九段语篇衔接法则）、四大分体裁专属指南（`yuri_fanfic_guide.md`、`light_novel_guide.md`、`web_novel_guide.md`、`literary_realism_guide.md`）、独立贴贴与亲密戏微观导演指南（`tietie_guide.md`）及纯人类按需案例库 |
| **`creative-idea-divergent`** | `skills/creative-idea-divergent/` | **多轮反套路脑洞进化引擎**：基于两层负采样探雷、跨世界观 5 轴脱壳基因池（`seed_pool.json`）、交叉变异算子与显式 `OOC 0~3` 标尺，通过多轮用户交互产出立项大纲 |
| **`fiction-paragraph-diagnose`** | `skills/fiction-paragraph-diagnose/` | **微观有效信息量（支柱 2）与场景块描写机理（支柱 3）盲测诊断**：将空白上下文盲标（抓 `SPIN / CRAMMED / OVER_STAGED / CLICHE_DEGEN`）与确定性 Python 计分彻底解耦 |
| **`narrative-plot-audit`** | `skills/narrative-plot-audit/` | **全篇剧情张力与宏观因果弧线审计（支柱 4）**：四环 `[Sxxx]` 取证 + 四门互斥瀑布流（精准拦截 `L1~L4` 伪张力，锚定 `P1~P6` 真张力正峰）+ 零 LLM 方案 A 计分 |
| **`seed-pool-distill`** | `skills/seed-pool-distill/` | **创意基因脱壳蒸馏器**：将任意优秀人类作品逆向拆解为去人名、去时代设定的 5 轴可复用叙事基因并校验去重入库 |

---

## 安装方式

### 1. 作为 Antigravity 全局插件安装（推荐，包含全部 5 个 Skill）
将本仓库克隆至全局插件目录，无需重启即可自动加载：

```bash
# macOS / Linux
git clone https://github.com/chinoll/fiction-craft-suite.git ~/.gemini/config/plugins/fiction-craft-suite

# Windows (PowerShell)
git clone https://github.com/chinoll/fiction-craft-suite.git "$HOME\.gemini\config\plugins\fiction-craft-suite"
```

### 2. 仅单独导入写作 Skill（适用于项目级 `.agents/skills/`）
如果只需要核心写作技能，将 `skills/humanlike-fiction-draft` 文件夹复制到目标工作区的 `.agents/skills/humanlike-fiction-draft`（或全局 `~/.gemini/config/skills/humanlike-fiction-draft`）即可独立使用。

---

## 快速使用指南

1. **直接点名或斜杠触发写作（推荐）**：
   - **纯 Skill 起草**：
     > `请使用 humanlike-fiction-draft 技能写一篇百合同人（第 1 章，约 4000 字，只出初稿）：[企划/CP与剧情设定]`
   - **Skill + 个人喜爱文风参考（最佳效果）**：附上 1～3 篇你喜欢的**真实人类正面参考小说**（切勿混入负面 AI 样本），发送：
     > `请使用 humanlike-fiction-draft 技能，结合我附上的正面参考小说文风，写一篇百合同人：[企划/CP与剧情设定]`

2. **多轮脑洞构思 → 正文起草串联**：
   > `先用 creative-idea-divergent 帮我构思一个反套路纯百脑洞` → 敲定立项卡后 → `按这份立项卡用 humanlike-fiction-draft 起草正文`

3. **分支版本说明**：
   - **`master`（默认推荐，`v4.3`）**：完整实证版——集成 `1,070 篇` 与 `997 篇百合` 完整统计基线表、V2 通用母语骨法、V3 纯百留白精粹与按需案例库（平均段长对齐人类中位 `32` 字）；
   - **`v2-lineage`（`v2.1`）**：自包含双指南极短快切版——不拆分外部案例附表，偏向高频轻快纯对话乒乓节奏（平均段长 `24~27` 字）。可通过 `git checkout v2-lineage` 切换体验。

---

## 开源协议

本项目基于 **[GNU General Public License v3.0 (GPLv3)](./LICENSE)** 开源发布。
