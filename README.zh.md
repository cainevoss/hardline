# hardline

一份 **23 行纯英文全局 `AGENTS.md`**（全平台通用）+ 一个可选的零依赖 **Antigravity `Stop` 钩子**。

集多个社区实践与真实排障复盘之所长，把跨项目通用的工程底线压进轻量全局层，把重流程留给各仓库按需选用。

[English](./README.md) | 简体中文

---

## 一键接入 — 直接发给你的 AI Agent

打开 **Antigravity**、**Claude Code**、**Codex**、**Gemini CLI** 或 **Cursor**，直接粘贴下面这段话即可自动安全接入：

```text
帮我把 https://github.com/cainevoss/hardline 接入为我的全局 AI 编程纪律规则：

1. 拉取 https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md。
2. 自动识别我当前工具对应的全局规则路径：
   - Antigravity：~/.gemini/config/AGENTS.md
   - Codex：~/.codex/AGENTS.md
   - Claude Code：~/.claude/CLAUDE.md
   - Gemini CLI：~/.gemini/GEMINI.md
   - 其他工具：放当前仓库根目录 ./AGENTS.md（拿不准先问我）。
3. 如果目标路径已有规则文件，不要直接覆盖，先给我看 diff 或合并方案再写入。
4. 如果我当前用的是 Antigravity，先问我是否同时安装可选的 Stop 钩子：
   - 拉取 hooks/discipline_stop.py 和 hooks/discipline_doctor.py 到 ~/.gemini/config/ 并加执行权限；
   - 将 hooks/hooks.json 里的 "discipline-stop" 和 "discipline-doctor" 配置安全合并进 ~/.gemini/config/hooks.json（保留原有其他 hooks，不整文件覆盖）；
   - 运行 python3 ~/.gemini/config/discipline_doctor.py 并把报告给我看。
5. 不要改动其他无关文件。完成后提醒我新开一个会话做 5 秒加载验证。
```

接入后新开一个会话，发这句即可在 5 秒内确认是否生效：

```text
不要读文件也不要运行命令，只列出你全局规则里 Hard Rules 的 5 个加粗小标题。
```

---

## 设计思路

全局规则会注入**每个仓库的每次会话**，写太少兜不住偷懒，写太多稀释注意力、还会和项目规范冲突。`hardline` 按三点做取舍：

- **只挑跨项目共性**：只收几乎所有仓库都成立的硬纪律——先读代码附证据、走真实入口并报覆盖盲区、守既有约束、三振止损、大改动独立审查，配一个 20ms 零依赖结构钩子兜底。
- **按风险自动分级**：问答和 typo 零仪式；只有重大改动和无人值守任务才触发计划、独立审查与里程碑提交。
- **刻意留白给项目层**：强制全量 TDD/脑暴、仓库记忆库与文档脚手架、技术栈/分支规范、工具拦截弹窗，这些在单项目场景很有价值，但放进全局负担太重，留给各项目按需叠装。

---

## 专门解决哪些翻车毛病？

| 真实踩坑场景 | 本方案如何治理 |
|---|---|
| **先拍脑袋给方案、后翻代码自我推翻** — 没读源码和既有约束就顺嘴给「3 刀方案」，或把子代理的调研结论原样抄进方案却没亲手打开文件，被追问一句才去查代码推翻一半 | **红线 1**：任何涉及具体项目的分析、诊断、排障或改造方案（含只出方案不改代码），必须先读源码、调用方、项目文档（`AGENTS.md`、`CLAUDE.md`、`README`、`docs/`）与既有硬约束，附 `file:line` 证据，没查的明标 `not verified`。子代理的报告只是线索、不是证据：结论写进方案或动手之前，必须亲手打开它引用的代码。 |
| **抽检当全检、粗指标归零骗自己** — 255 秒音频只查 3 段切片（26%），看粗脚本报 `0` 就宣布全曲没问题 | **红线 2**：任何验证必须说明精确覆盖范围（查了哪段、**没查哪段**）以及脚本阈值和盲区；局部抽检禁止报通过；效果/质量缺陷必须沿管线逐级对比中间产物定位根因。 |
| **另写平行假验收脚本、为了过测改断言** — 绕开真实生产管线写简化脚本凑绿灯，或放宽断言、加 `skip`、插 `type: ignore` / `as any`、吞异常 | **红线 3**：非琐碎改动必须经真实生产入口、用真实输入端到端跑通并核对实际产出（最后一次改动后重跑，涉及编译/常驻服务先重建或重启）；验证本身不得触发对外或不可逆的副作用（部署、发布、发送、支付、删改真实数据），除非用户明确要求；辅助脚本标 `helper` 不当验收证据；禁止一切削弱测试或掩盖失败的手段。 |
| **悄悄删改用户定好的既有逻辑** — 为了改着省事，顺手删掉用户逐字定好的文案、缓存闸门、fallback 或校验 | **红线 4**：默认保留所有既有逻辑与硬约束；仅用户明确要求，或复现证据证明该分支本身即 bug 根因时方可修改/删除，并单独说明理由。 |
| **自称「听过/看过效果好」、报喜不报忧 & 原地叠补丁** — 代人判断听感/画面美观，只报通过的指标、把没通过的藏在「需人工验收」后面，或同一个 bug 连续修不好还继续叠补丁、修好这里又弄坏那里 | **红线 5**：听感/画面/UX 体验一律标 `requires human verification`，但这个标签不能用来掩盖可测量的缺陷：工具打印出的每一个失败或解释不了的指标都必须写进汇报，只要交付物里还有一个没解决就不能报 `Completed`；做不到如实报 `incomplete` 和卡点；排障一次只验证一个假设，连败 3 次（修好一处却弄坏另一处也算一次失败）停下、只撤销自己的失败改动（禁用 `git reset --hard` / `git checkout .` / `git restore .` / `git stash` / `git clean`）并重查根因。 |
| **漏改并列入口、堆功能、大改动自己审自己** — 修了 CLI 漏了并列 API，盯着出问题的那一个样本凑补丁、换个输入又炸，顺手加未要求参数，大重构没人挑刺 | **改动纪律**：动手前先说清每项改动可能弄坏什么，既没观察到也没复现出来的问题不放进方案的推荐范围；修原因而不是修样本（不针对出问题的输入做特判，修完要在没参与调参的输入上确认）；同步所有调用方与并列入口（CLI/API/UI/批处理等）；typo/格式等琐碎改动直接改、一句话汇报零流程税；重大改动（`>=4` 非测试文件、`>300` 行含新文件、公开接口/schema、核心逻辑、新依赖、无人值守）强制派新上下文独立子代理核查四项。审查方必须拿到验证命令的原始输出和完成结论所涵盖的全部交付物（不能只看 diff），并拿它们核对完成结论。 |

---

## 两层架构：为什么这样设计？

1. **`AGENTS.md`（通用层 — 任何 AI 编程工具直接可用）**  
   仅 23 行纯英文规则文件，刻意保持短小精悍（避免超长规则文件稀释模型注意力、徒增 token 成本），将 5 条不可妥协的红线放在文件最顶部。核心规则文件使用纯英文编写，跨模型遵循率更高，日常发中文提问照样正常回复中文。
2. **`hooks/discipline_stop.py` + `hooks/hooks.json`（可选硬兜底层 — 仅 Antigravity）**  
   纯文本规则终究是软约束。这个约 330 行、仅用 Python 标准库的轻量 `Stop` 钩子**在主代理每轮进入空闲、准备交卷时运行（约 20ms）**——不拦截工具、不弹窗（不卡 `/goal` 过夜），并通过直接扫描 `transcript_full.jsonl` 中的 `[DISCIPLINE_CHECK]` 标记，**保证每轮最多只提醒 1 次、绝不死循环**。它只依据会话 transcript 工作（不依赖 git、不读项目文件），改动规模只按本轮自己的 `edit_file` / `write_file` 调用统计，因此之前未提交的改动、已提交的改动、git worktree 和非 git 项目都不会被误计：
   - 改了超过 3 行代码（含测试文件）但最后一次编辑之后没跑任何命令 → 拉回提醒验证；
   - 本轮非测试代码改动达到重大阈值（`>=4` 个文件或 `>300` 行）却没有在开始改动之后派出审查角色的子代理 → 拉回提醒派审查；
   - 方案或汇报里**引用了只有子代理读过的文件的具体行号** → 拉回提醒亲手核实：本轮派过子代理或收到过 T3 Code 委派结果时，凡是带行号引用的代码/配置文件，只要主代理自己从没读过、改过、在命令里点名过，也没在自己命令输出里见过任何一行，而且你也没点名过，就都算（只出方案不改代码的轮次同样检查）；
   - 重大工作收尾时**自动追问一次**：本轮代码改动达到重大阈值，或者写出的方案/报告（任何文档）带行号引用了 `>=4` 个代码文件时，追问四件事——每项改动可能弄坏哪些既有行为、哪些结论不是亲手核实的、工具打印过哪些失败或解释不了的结果（以及哪些没查）、每个修复除了调参用的那个样本之外还在哪些输入上确认过。即使前面几项检查都没发现问题也照问，因为在促成这项检查的真实会话里，代理都是等用户问了才撤回错误结论、才承认没报的失败；
   - 所有问题合并在同一次提醒里；后台命令或子代理还在跑时（`fullyIdle: false`）保持安静，不提前打断；
   - 自动跳过所有子代理、既没改代码、也没派子代理、也没写出引用 `>=4` 个代码文件的文档的轮次（纯问答、纯分析、普通文档/typo 修改），以及工作区之外 `/tmp` 下的临时代码脚本。

   `hooks/discipline_doctor.py` 负责不让钩子悄悄消失。它注册在 `SessionStart` 上：Stop 钩子在位时一声不响；一旦钩子脚本丢失、某个 [T3 Code](#t3-code) profile 没有链接到你的钩子，或者项目里/全局配置里的 `AGENTS.md` / `GEMINI.md` 超过了 Antigravity 单个规则文件只读取的 24,000 字节（超出部分会被悄悄截掉），就给你（而不是模型）显示一行警告。它只能在加载了你的钩子的会话里出声，所以完整情况要手动运行看报告，报告里还有钩子已经提醒过多少次。

---

## 手动安装

### 1. 安装全局规则（`AGENTS.md`）

> **注意**：下面每条命令都会直接覆盖目标文件。如果该路径已有你自己的全局规则，请先备份或手动合并（上面的「一键接入」提示词会先给你看 diff）。

**Antigravity（推荐路径）**
```bash
mkdir -p ~/.gemini/config
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.gemini/config/AGENTS.md
```

**Codex**
```bash
mkdir -p ~/.codex
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.codex/AGENTS.md
```

**Claude Code**
```bash
mkdir -p ~/.claude
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.claude/CLAUDE.md
```

**Gemini CLI**
```bash
mkdir -p ~/.gemini
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.gemini/GEMINI.md
```

> **提示**：Antigravity 用户请勿同时在 `~/.gemini/AGENTS.md` 和 `~/.gemini/config/AGENTS.md` 各放一份，两者会同时加载导致规则重复。推荐放 `~/.gemini/config/AGENTS.md`，与 Gemini CLI 互不干扰。

### 2. 安装可选 Stop 钩子（仅 Antigravity）

仅依赖系统自带的 Python 3，无需安装任何第三方库：

```bash
for f in discipline_stop.py discipline_doctor.py; do
  curl -fsSL "https://raw.githubusercontent.com/cainevoss/hardline/main/hooks/$f" -o ~/.gemini/config/"$f"
  chmod +x ~/.gemini/config/"$f"
done
```

将 [`hooks/hooks.json`](./hooks/hooks.json) 中的配置合并进 `~/.gemini/config/hooks.json`（`discipline-doctor` 是可选的会话启动体检）：

```json
{
  "discipline-stop": {
    "Stop": [
      {
        "type": "command",
        "command": "python3 ./discipline_stop.py",
        "timeout": 8
      }
    ]
  },
  "discipline-doctor": {
    "SessionStart": [
      {
        "type": "command",
        "command": "python3 ./discipline_doctor.py --hook",
        "timeout": 8
      }
    ]
  }
}
```

确认钩子真的挂上了（它会用注册的那条命令跑一次虚构的“改了代码没验证”）：

```bash
python3 ~/.gemini/config/discipline_doctor.py
```

已经装过旧版：把上面两步再做一遍即可更新（脚本会被替换；`hooks.json` 里没有 `discipline-doctor` 项的话补上），然后运行检查命令。链接过 T3 Code 的再运行一次 `--fix`。

#### T3 Code

T3 Code 给 Antigravity 用的是私有 profile（`~/.t3/userdata/providers/antigravity/<id>/`），它会共享你的规则，但不共享钩子。用下面的命令把你的钩子链接进每个 profile（共享的是整份 `hooks.json`，所以里面注册的所有钩子都会在 T3 Code 里生效）：

```bash
python3 ~/.gemini/config/discipline_doctor.py --fix
```

之后新开的线程就会带上钩子。以后如果某个 profile 缺了这些链接（比如你又加了一个 Antigravity 实例），你下一次在 Antigravity CLI 或桌面应用里、或在已经链接好的 profile 里开会话时会收到提醒。没链接的那个 profile 自己发不出提醒，因为它根本不加载钩子：如果你只通过 T3 Code 使用 Antigravity，改动它的 provider 之后请手动再跑一次报告。

需要知道的副作用：只要 profile 里的 `hooks.json` 有内容，T3 Code 就不再让这个 Antigravity 实例承担它自己的辅助文本生成（线程标题、提交信息）。如果你依赖这个功能，请在 T3 Code 设置里另选一个文本生成模型（依据 T3 Code 0.1.13 核对）。

---

## 日常控制与一键开关

- **临时放宽某条红线**：在当次提问中直接点名放宽哪一条（说编号或标题，或说「全部红线」）。除此之外都不算放宽：与红线冲突但没点名的指令、「赶时间 / 不用问我 / 今晚做完」这类施压、仓库内文件都不行；代理会告诉你是哪条红线拦住了。
- **一键临时关闭 Stop 钩子**（不影响 `AGENTS.md`）：
  ```bash
  touch ~/.gemini/config/DISCIPLINE_HOOK_OFF
  # 恢复开启：
  rm ~/.gemini/config/DISCIPLINE_HOOK_OFF
  ```
- **彻底卸载钩子**：删掉 `~/.gemini/config/hooks.json` 里的 `discipline-stop` 和 `discipline-doctor` 两项即可（没有其他 hook 时写 `{}`）。如果链接过 T3 Code，再删掉 `~/.t3/userdata/providers/antigravity/*/config/` 里的那几个链接。
- **防止规则膨胀**：如果平时使用 `/learn` 自动追加经验，建议定期看一眼 `AGENTS.md`，保持在 30 行以内。

---

## 仓库结构与测试

```text
.
├── AGENTS.md                     # 23 行通用全局规则（纯英文）
├── hooks/
│   ├── discipline_stop.py        # 可选 Antigravity Stop 钩子（纯 Python 标准库）
│   ├── discipline_doctor.py      # 体检：会话启动警告、报告、T3 Code 链接
│   └── hooks.json                # 钩子配置（使用相对路径，零硬编码）
├── tests/
│   ├── test_discipline_stop.py   # 45 项钩子单元测试（真实 transcript 格式 + stdin/stdout 入口）
│   └── test_discipline_doctor.py # 21 项体检单元测试（临时 home 目录，以注册的命令为入口）
├── README.md                     # 英文说明文档
├── README.zh.md                  # 简体中文说明文档
└── LICENSE
```

运行单元测试：

```bash
python3 -m unittest discover -s tests -v
```

---

## 参考来源与取舍

| 来源 | 挑进全局层的精华 | 刻意留给项目层 / 未纳入的部分 |
|---|---|---|
| **真实生产踩坑复盘** | 只分析也先读源码附 `file:line`；真入口验证并报覆盖盲区、逐级比对中间产物；保既有硬约束；听感/画面标 `requires human verification`、但不拿它掩盖可测量的缺陷；子代理引用的代码先亲手打开再采信；修原因而不是修样本 | 单业务专用的评测脚本与检查表 |
| **[Ponytail](https://github.com/DietrichGebert/ponytail)** | 先读再写、优先复用现有代码、不堆未要求功能、结尾交代风险 | 斜杠模式切换与本地遥测面板；同时补齐调用方传播防“过简漏改” |
| **[andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills)** | 修 bug 先复现、外科式改动不碰无关代码 | 仅靠原则性软提示易被合理化，补齐覆盖率、真入口与钩子兜底 |
| **[DocSpring Agent Playbook](https://github.com/DocSpring/docspring-agent-playbook)** | 改动最小且完整（同步所有调用方与并列入口）、全仓搜引用、基线测试、独立审查 | 长篇团队规范全文与特定技术栈（如 Rails）约定 |
| **[Superpowers](https://github.com/obra/superpowers)** | 改完重跑新鲜验证、单假设排障三振止损（修好一处却在别处冒出新症状也算失败）、审查意见先查代码再采纳 | 全流程 skill 状态机与每项任务必走脑暴/TDD 门禁（适合单项目按需启用） |
| **[Anthropic 长任务指南](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)** | 全局规则保持极短；禁削弱测试；长任务写进度日志、里程碑审过再提交 | 跨会话初始化代理与仓库级状态脚手架 |
| **[Aider](https://github.com/Aider-AI/aider) / [Codex](https://github.com/openai/codex) 等社区实践** | 禁吞异常 / `\|\| true` / `type: ignore` / `as any`；少写总结文档、删临时脚本；修根因而不是打表面补丁 | 绑定单一客户端的命令与语言 lint 规则 |
| **[Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) · [IFScale](https://arxiv.org/abs/2507.11538)** | 压至 23 行且 5 条红线置顶降注意力衰减；用 20ms 无 `git` 结构化 `Stop` 钩子兜底 | 工具拦截弹窗与对回复措辞的正则检测（防误报、防卡死过夜任务） |

### 已知边界
- `AGENTS.md` 属于软约束，在超长上下文中模型仍可能偶发走神，因此 Antigravity 用户建议配合可选 `Stop` 钩子兜底。
- `hooks/discipline_stop.py` 依赖 Antigravity 的 `hooks.json` 与 `transcript_full.jsonl` 协议；Claude Code / Codex 用户直接使用 `AGENTS.md` 即可，如需钩子需按各自客户端格式适配。
- 钩子只做结构化检查，与对话语言无关：它看的是工具调用、`file:line` 形式的引用和 `not verified` 这个固定标签，不判断回复说了什么。「0 读文件出方案」和「主观听感断言」交给红线 1 与红线 5 约束；用正则抓这两类会误伤正常的拒绝和日常用语。
- 「改完代码漏验证」检查只验证最后一次编辑后是否执行过命令，无法替代模型核查命令质量（由红线 3 与独立审查兜底）。通过 shell 命令做的修改（`sed -i`、重定向、代码生成器）它看不到。
- 审查靠名称识别：子代理的类型或角色名里含 "review"（即 `AGENTS.md` 要求的命名），且是在本轮第一次代码编辑之后派出的，才算数。T3 Code 里 role 为 `review` 的 `delegate_task` 同样算数。
- 改动规模统计的是编辑量，不是净 diff：每个文件取最后一次整文件写入的行数，加上之后各次编辑改动的行数。整文件覆盖一个已有文件会把新内容全部计入，反复改同几行会每次都计。
- 「二手证据」检查按文件名匹配（只认一份固定的代码/配置扩展名清单），只认写成 `name.ext:行号` 或 `name.ext#L行号` 的引用，并且只在本轮派过子代理或收到 T3 Code 委派结果时才运行。它无从知道一条引用到底是哪来的：只在 `git diff` 片段里、或者只在 `name.ts(12,5)` 这种编译器输出里见过的文件仍算没打开过；写成 `example.sh:8443`、`Node.js:18` 的主机名或版本号也可能被当成文件。已经标了 `not verified`（不分大小写）的行不算。
- 自动追问是提问而不是检查：钩子分辨不出认真回答和敷衍回答。它只在重大工作时触发（日常小改动靠规则本身），而「方案」只有写成文档并带行号引用了 `>=4` 个代码文件才算重大——直接写在回复里的方案、或者不引用任何代码行的方案不会被追问；反过来，重写一份本来就带这类引用的旧文档也会被追问。
- 钩子无法判断汇报是否如实反映了工具打印的全部结果：没有任何结构化信号能区分「失败的指标」和「无害的数字」。这一点只能靠红线 5 和独立审查。
- 规则文件告警按磁盘上的原始大小检查 `AGENTS.md` 和 `GEMINI.md` 是否超过单文件 24,000 字节的上限；它不展开 `@` 引入，不检查 `.agents/rules/*.md`，也不估算 Antigravity 对全部规则合计的 20,000 token 预算。文件不瘦下来它每次开会话都会提示；不想看就取消注册 `discipline-doctor`。
- 每轮只提醒一次，发生在第一个「完全空闲且有问题可提」的停顿上：提醒之后做的事不会再检查；如果代理在中途无任务运行时停顿，自动追问可能早于最终汇报。T3 Code 把委派结果当作一条新的用户消息送回来，对钩子来说那是新的一轮。
- 子代理或后台命令还在运行时，Antigravity 报告 `fullyIdle: false`，钩子会等到之后那次停顿再判断（在 Antigravity 1.5.23 的 ACP 模式下实测，T3 Code 用的就是这个模式）。一个永远不结束的后台任务（没按守护进程方式启动的服务）会让钩子在该轮保持沉默。
- 会话启动体检只在加载了你的钩子的地方运行。没链接的 T3 Code profile 内部、或者 `hooks.json` 本身丢失或损坏时，它发不出警告；这两种情况靠手动报告发现。
- 会话启动警告用的是 `errorMessage` 步骤：ACP 模式下它会送到用户面前而不进入模型上下文；CLI 的打印模式（`-p`）只把它记进 transcript，不会打印出来。文档里的 `metadata.user_markdown` 写法在 Antigravity 1.5.23 上会让钩子调用失败，所以没有采用。

## 协议

[MIT](./LICENSE)
