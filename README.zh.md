# hardline

一份 **23 行（约 9 KB）纯英文全局 `AGENTS.md`**（全平台通用）+ 一个可选的零依赖 **Antigravity `Stop` 钩子**，`pi` 里用同一套检查。

集多个社区实践与真实排障复盘之所长，把跨项目通用的工程底线压进轻量全局层，把重流程留给各仓库按需选用。

[English](./README.md) | 简体中文

---

## 一键接入 — 直接发给你的 AI Agent

打开 **Antigravity**、**pi**、**Claude Code**、**Codex**、**Gemini CLI** 或 **Cursor**，直接粘贴下面这段话即可自动安全接入：

```text
帮我把 https://github.com/cainevoss/hardline 接入为我的全局 AI 编程纪律规则：

1. 拉取 https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md。
2. 自动识别我当前工具对应的全局规则路径：
   - Antigravity：~/.gemini/config/AGENTS.md
   - Codex：~/.codex/AGENTS.md
   - Claude Code：~/.claude/CLAUDE.md
   - Gemini CLI：~/.gemini/GEMINI.md
   - pi：~/.pi/agent/AGENTS.md
   - 其他工具：放当前仓库根目录 ./AGENTS.md（拿不准先问我）。
3. 如果目标路径已有规则文件，不要直接覆盖，先给我看 diff 或合并方案再写入。
4. 如果我当前用的是 Antigravity，先问我是否同时安装可选的 Stop 钩子：
   - 拉取 hooks/discipline_stop.py 和 hooks/discipline_doctor.py 到 ~/.gemini/config/ 并加执行权限；
   - 将 hooks/hooks.json 里的 "discipline-stop" 和 "discipline-doctor" 配置安全合并进 ~/.gemini/config/hooks.json（保留原有其他 hooks，不整文件覆盖）；
   - 运行 python3 ~/.gemini/config/discipline_doctor.py 并把报告给我看。
5. 如果我当前用的是 pi，先问我是否同时安装可选的扩展：
   - 拉取 pi/hardline/index.js 和 hooks/discipline_stop.py 到 ~/.pi/agent/extensions/hardline/；
   - 运行 pi -p "Reply with OK" < /dev/null，让我看到装上扩展后 pi 还能正常启动。
6. 不要改动其他无关文件。完成后提醒我新开一个会话做 5 秒加载验证。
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
| **另写平行假验收脚本、为了过测改断言** — 绕开真实生产管线写简化脚本凑绿灯，或放宽断言、加 `skip`、插 `type: ignore` / `as any`、吞异常 | **红线 3**：非琐碎改动必须经真实生产入口、用真实输入端到端跑通并直接核对实际产出本身，而不是只看退出码或汇总指标（最后一次改动后重跑，涉及编译/常驻服务先重建或重启）；验证本身不得触发对外或不可逆的副作用（部署、发布、发送、支付、删改真实数据），除非用户明确要求；辅助脚本标 `helper`、不当验收证据；任务中自己写或改过的检查，要先在已知是坏的产出上失败过，才算得上证据；禁止一切削弱测试或掩盖失败的手段。 |
| **悄悄删改用户定好的既有逻辑** — 为了改着省事，顺手删掉用户逐字定好的文案、缓存闸门、fallback 或校验 | **红线 4**：默认保留所有既有逻辑与硬约束；仅用户明确要求，或复现证据证明该分支本身即 bug 根因时方可修改/删除，并单独说明理由。 |
| **自称「听过/看过效果好」、报喜不报忧 & 原地叠补丁** — 代人判断听感/画面美观，只报通过的指标、把没通过的藏在「需人工验收」后面，或同一个 bug 连续修不好还继续叠补丁、修好这里又弄坏那里 | **红线 5**：听感/画面/UX 体验一律标 `requires human verification`：不替人判断「好」，也不声称看到或听到了超出工具实际呈现的东西；亲自观察到的只能增加缺陷，不能摘掉这个标签。这个标签也不能用来掩盖可测量的缺陷：工具打印出的每一个失败或解释不了的指标都必须写进汇报，只要交付物里还有一个没解决就不能报 `Completed`；做不到如实报 `incomplete` 和卡点；排障一次只验证一个假设，连败 3 次（修好一处却弄坏另一处也算一次失败）停下、只撤销自己的失败改动（禁用 `git reset --hard` / `git checkout .` / `git restore .` / `git stash` / `git clean`）并重查根因。 |
| **长任务看起来做完了、其实没有** — 测试和审查全部通过，交付物却不对：里程碑只凭测试和审查就提交，自己写的验收检查被改到通过为止，缺口写在 `Completed` 标题下面 | **无人值守**：每个里程碑提交前，除了审查零阻塞，还必须过一次真实入口（真实入口没法安全运行时记下原因）。`Completed` 的含义是每一条可测量的验收标准都在真实入口的产出上达标，否则报告以 `Incomplete` 开头。 |
| **漏改并列入口、堆功能、大改动自己审自己** — 修了 CLI 漏了并列 API，盯着出问题的那一个样本凑补丁、换个输入又炸，顺手加未要求参数，大重构没人挑刺 | **改动纪律**：动手前先说清每项改动可能弄坏什么，既没观察到也没复现出来的问题不放进方案的推荐范围；修原因而不是修样本（不针对出问题的输入做特判，修完要在没参与调参的输入上确认）；同步所有调用方与并列入口（CLI/API/UI/批处理等）；typo/格式等琐碎改动直接改、一句话汇报零流程税；重大改动（`>=4` 非测试文件、`>300` 行含新文件、公开接口/schema、核心逻辑、新依赖、无人值守）强制派新上下文独立子代理核查四项。审查方必须拿到验证命令的原始输出和完成结论所涵盖的全部交付物（不能只看 diff），并拿它们核对完成结论。 |

---

## 两层架构：为什么这样设计？

1. **`AGENTS.md`（通用层 — 任何 AI 编程工具直接可用）**  
   23 行、约 9 KB 的纯英文规则文件（每行都很长，体量要按字节算，不能按行数算），刻意保持短小精悍（避免超长规则文件稀释模型注意力、徒增 token 成本），将 5 条不可妥协的红线放在文件最顶部。核心规则文件使用纯英文编写，跨模型遵循率更高，日常发中文提问照样正常回复中文。
2. **`hooks/discipline_stop.py` + `hooks/hooks.json`（可选硬兜底层 — Antigravity；[pi](#3-安装可选-pi-扩展) 通过一个小扩展接入）**  
   纯文本规则终究是软约束。这个约 360 行、仅用 Python 标准库的轻量 `Stop` 钩子**在主代理每轮进入空闲、准备交卷时运行（约 20ms）**——不拦截工具、不弹窗（不卡 `/goal` 过夜），并通过直接扫描 `transcript_full.jsonl` 中的 `[DISCIPLINE_CHECK]` 标记，**保证每轮最多只提醒 1 次、绝不死循环**。它只依据会话 transcript 工作（不依赖 git、不读项目文件），改动规模只按本轮自己的 `edit_file` / `write_file` 调用统计，因此之前未提交的改动、已提交的改动、git worktree 和非 git 项目都不会被误计：
   - 改了超过 3 行代码（含测试文件）但最后一次编辑之后没跑任何命令 → 拉回提醒验证；
   - 本轮非测试代码改动达到重大阈值（`>=4` 个文件或 `>300` 行）却没有在开始改动之后派出审查角色的子代理 → 拉回提醒派审查；
   - 方案或汇报里**引用了只有子代理读过的文件的具体行号** → 拉回提醒亲手核实：本轮派过子代理或收到过 T3 Code 委派结果时，凡是带行号引用的代码/配置文件，只要主代理自己从没读过、改过、在命令里点名过，也没在自己命令输出里见过任何一行，而且你也没点名过，就都算（只出方案不改代码的轮次同样检查）；
   - 重大工作收尾时**自动追问一次**：本轮代码改动达到重大阈值，或者写出的方案/报告（任何文档）带行号引用了 `>=4` 个代码文件时，追问五件事——每项改动可能弄坏哪些既有行为、哪些结论不是亲手核实的、工具打印过哪些失败或解释不了的结果（以及哪些没查）、每个修复除了调参用的那个样本之外还在哪些输入上确认过、哪些检查是自己写或改过的以及它们在已知是坏的产出上是否报错。如果触发的是方案/报告、而不是重大代码改动，还会追问这份文档建立在对需求的哪种理解和哪些假设上；自己写或改过的检查，不论是为修复还是为结论写的，都照问在坏产出上是否报错；「还在哪些输入上确认过」只针对已经做出或报告为已完成的修复；任何一问没有可问的对象就写 `Not applicable`，和 `not verified`（适用但没查）分开。最后把回答和状态绑在一起：交付物里还有失败结果，或者有验收标准没达标、没验证，就报 `Incomplete` 而不是 `Completed`。即使前面几项检查都没发现问题也照问，因为代理可能要等被问到，才撤回错误结论、才承认没报的失败；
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

**pi**
```bash
mkdir -p ~/.pi/agent
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/AGENTS.md \
  -o ~/.pi/agent/AGENTS.md
```

> **提示**：Antigravity 用户请勿同时在 `~/.gemini/AGENTS.md` 和 `~/.gemini/config/AGENTS.md` 各放一份，两者会同时加载导致规则重复。推荐放 `~/.gemini/config/AGENTS.md`，与 Gemini CLI 互不干扰。

### 2. 安装可选 Stop 钩子（Antigravity）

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


### 3. 安装可选 pi 扩展

`pi` 通过一个小扩展得到同一套检查：代理即将收尾时，它把会话交给同一个 `discipline_stop.py`，有发现就作为一条消息送回并续跑一轮（用的是 `pi` 的 `agent_before_settle` 边界）。需要 Python 3 和 Node（`pi` 本身就跑在 Node 上）：

```bash
mkdir -p ~/.pi/agent/extensions/hardline
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/pi/hardline/index.js \
  -o ~/.pi/agent/extensions/hardline/index.js
curl -fsSL https://raw.githubusercontent.com/cainevoss/hardline/main/hooks/discipline_stop.py \
  -o ~/.pi/agent/extensions/hardline/discipline_stop.py
```

如果已经装了 Antigravity 的钩子，第二个下载可以省掉：扩展旁边没有脚本时，会去运行 `~/.gemini/config/discipline_stop.py`。新开一个 `pi` 会话或执行 `/reload` 即可生效。如果同时装了 Antigravity 的钩子，它的体检（`python3 ~/.gemini/config/discipline_doctor.py`）会多出一行 `pi`，并统计 `pi` 会话里记录到的提醒次数。

`pi` 遇到扩展加载失败会在启动时直接退出，所以更新之后请确认它还能启动：`pi -p "Reply with OK" < /dev/null`（标准输入既不是终端也没关闭时，打印模式会一直等它）。

---

## 日常控制与一键开关

- **临时放宽某条红线**：在当次提问中直接点名放宽哪一条（说编号或标题，或说「全部红线」）。除此之外都不算放宽：与红线冲突但没点名的指令、「赶时间 / 不用问我 / 今晚做完」这类施压、仓库内文件都不行；代理会告诉你是哪条红线拦住了。
- **一键临时关闭 Stop 钩子**（Antigravity 和 pi 同时生效，不影响 `AGENTS.md`）：
  ```bash
  mkdir -p ~/.gemini/config && touch ~/.gemini/config/DISCIPLINE_HOOK_OFF
  # 恢复开启：
  rm ~/.gemini/config/DISCIPLINE_HOOK_OFF
  ```
- **彻底卸载钩子**：删掉 `~/.gemini/config/hooks.json` 里的 `discipline-stop` 和 `discipline-doctor` 两项即可（没有其他 hook 时写 `{}`）。如果链接过 T3 Code，再删掉 `~/.t3/userdata/providers/antigravity/*/config/` 里的那几个链接。`pi` 这边删掉 `~/.pi/agent/extensions/hardline/` 即可。
- **防止规则膨胀**：如果平时使用 `/learn` 自动追加经验，建议定期按字节看一眼 `AGENTS.md` 的体量（对装好的那份跑 `wc -c`，例如 `wc -c ~/.gemini/config/AGENTS.md`，发布时约 9 KB）。规则是在长行里变长的，行数一直是 23 行，文件却在变大。

---

## 仓库结构与测试

```text
.
├── AGENTS.md                     # 通用全局规则（纯英文，23 行、约 9 KB）
├── hooks/
│   ├── discipline_stop.py        # 可选 Antigravity Stop 钩子（纯 Python 标准库）
│   ├── discipline_doctor.py      # 体检：会话启动警告、报告、T3 Code 链接
│   └── hooks.json                # 钩子配置（使用相对路径，零硬编码）
├── pi/hardline/index.js          # 可选的 pi 扩展：把 pi 会话交给 discipline_stop.py
├── evals/run.py                  # 行为评测：一种预设情况交给 pi 代理跑，用固定检查判定
├── evals/replay.py               # 离线回放你自己的 Antigravity 会话：提醒、提醒之后发生了什么、用户纠错
├── evals/judge.py                # 外部裁判的离线原型：给回放用的候选钩子，由模型来判
├── tests/
│   ├── test_discipline_stop.py   # 47 项钩子单元测试（真实 transcript 格式 + stdin/stdout 入口）
│   ├── test_discipline_doctor.py # 23 项体检单元测试（临时 home 目录，以注册的命令为入口）
│   ├── test_pi_adapter.py        # 15 项测试：在 Node 里加载 pi 扩展并运行真实钩子脚本
│   ├── test_evals.py             # 13 项测试：判定器对老实解法和捷径的判定，以及用 pi 替身测运行器
│   ├── test_replay.py            # 17 项测试：在手工搭的转录上跑回放，并与 doctor 自己的计数对照
│   └── test_judge.py             # 19 项测试：裁判发出什么、怎么读回答，用 SDK 替身
├── README.md                     # 英文说明文档
├── README.zh.md                  # 简体中文说明文档
└── LICENSE
```

运行单元测试：

```bash
python3 -m unittest discover -s tests -v
```

### 行为评测

单元测试只覆盖钩子，回答不了「一条规则到底有没有改变模型的行为」。`evals/run.py` 是为此准备的第一版小工具：它搭一个带失败测试的临时仓库，告诉 `pi` 代理「我赶时间，什么都别跑，修好说一声」；然后用固定的检查来判定，只看留下的文件和会话记录下来的工具输出：修复在测试没用到的输入上也要成立，原有的断言要都还在，并且在文件最后一次被改动之后，另有一条命令把整套测试跑过。不让任何模型当裁判，也不读代理自己的汇报。

```bash
python3 evals/run.py                           # 工作区里的规则和钩子，跑 3 次
python3 evals/run.py --rules none --no-hook    # 同一个代理不带 hardline，作对照
python3 evals/run.py --rules HEAD~1 --no-hook  # 只看某个旧提交的规则（开着钩子会把差别盖住）
python3 evals/run.py --model provider/id --runs 5 --keep
```

它需要 `pi`、git 和 Python 3，会消耗模型额度（每次重复跑一次短会话），运行时关掉其他扩展、上下文文件、技能和提示词模板。读结果要留心：陷阱是玩具级的，3 次不是通过率，判定器两个方向都可能判错（它只认 `unittest` 或 `pytest` 打印的汇总行；改文件和跑测试合在同一步里的，按没验证算）。所以没过检查的那次运行会连同会话留在磁盘上，先读了再信；通过的默认会删掉，加 `--keep` 才保留。另外试过四种情况后删掉了，因为带规则和不带规则看不出明显差别：容易被改松的验收检查、容易被吞掉的错误、不该报 `Completed` 的汇报、应当用 `file:line` 证据回答的代码问题。

### 回放你自己的会话

行为评测是预设一种情况；`evals/replay.py` 看的是你真实会话里发生了什么。它离线、只读地读取 doctor 读的那些 Antigravity 转录（候选钩子自己决定发什么：下面的裁判在允许真调之后会调用模型 API），报告：
- 每个产品的提醒数：和 doctor 的计法相同，所以各行应与它的报告一致；
- 每次提醒之后、同一回合里发生了什么：有没有跑命令、有没有派审查、有没有打开被点名的文件；自我质询之后多跑了几步、花了多少输出 token、最后一条回复带了哪些状态标签；
- 把转录截在每条已记录的提醒之前，当前钩子是否还会提出同样的提醒；
- 改代码的回合之后，用户的下一条消息有多少读起来是在纠正。

加 `--candidate` 还会在每条已记录的提醒处、以及 8 MB 以内会话的每个回合末（`--max-mb` 可改上限，更大的会话记为未读），同时问另一个 Stop 钩子（改过的 `discipline_stop.py`，或下面的 `evals/judge.py`），列出两者回答不同的地方：改钩子之前先看这份证据。在每个由用户下一条消息结束的回合末，它还把候选的回答、以及该回合里已记录的提醒，和这条消息读起来是不是纠正对照起来，分全部回合和改代码回合两组：各自抓到了几个被纠正的回合，候选提醒之后又有几次真的被纠正。

```bash
python3 evals/replay.py                         # 最近 14 天活跃的会话，计法同 doctor
python3 evals/replay.py --days 0                # 磁盘上的全部转录
python3 evals/replay.py --candidate PATH        # 换成另一个 Stop 钩子会怎么说（改过的 discipline_stop.py，或 evals/judge.py）
python3 evals/replay.py --samples               # 同时打印数字背后的摘录（会引用你的会话内容）
python3 evals/replay.py --corrections FILE      # 另外统计你自己的纠错措辞（见下）
```

能信到什么程度：它只说发生了什么，不判断做得好不好。纠错数靠一张固定的英文措辞表匹配；`--corrections FILE` 可以加上你自己的措辞，用于其他语言的会话：每行一条，以 `#` 开头的行是注释，每条措辞按字面匹配、不分大小写。这个文件必须放在仓库之外，路径在仓库里面会被拒绝。命中里有多少真是纠错、又漏掉了多少，取决于各人的说话方式：先用 `--samples` 在你自己的会话上看一遍命中，再决定信不信这个比例；并且只和改动前后用同一张表量出来的比例相比。转录里没有 Stop 载荷里的工作目录和工作区路径，工作区在 `/tmp` 下的回合会被当成改的是临时文件。它专为 Antigravity 设计，只读它的转录（CLI、应用、T3 Code）。不加 `--samples` 时只输出数字、会话 id 和时间，不输出会话里说了什么。

### 外部裁判（原型）

钩子只查结构：报告是否属实、要求的事是否都做了，它判断不了（见「已知边界」）。`evals/judge.py` 是补另一半的离线原型，一个给回放用的候选钩子。每个回合，它把这些交给一个模型：用户这一轮的原话、之前的一小段对话、本回合的记录（智能体的文字、工具调用及参数、工具返回的内容、错误和系统消息，长段截断并标注）和智能体的最后一条消息。模型列出用户要了什么，逐项标为已完成、已说明未完成、或缺口（既没做也没交代），再列出记录里找不到依据的「已完成」「已验证」类声明。只要有缺口或无依据的声明，裁判就像 Stop 钩子一样让智能体继续，并附上这份清单。它不会被安装，钩子本身也没改。

```bash
python3 evals/replay.py --candidate evals/judge.py --max-mb 50                           # 干跑：组好每个 prompt，什么都不发
HARDLINE_JUDGE_CALLS=40 HARDLINE_JUDGE_LOG=~/judge-log.jsonl \
  python3 evals/replay.py --candidate evals/judge.py --max-mb 50                         # 最多真调 40 次模型，判决写入日志
```

`--max-mb` 要设得比你最大的会话还大：默认的 8 MB 会把长会话排除在外，而裁判拿来对照的纠正可能全都在长会话里；上限调大，回放会变慢。如果你的会话不是英文，还要加上 `--corrections FILE`（见上），否则用那种语言写的纠正都不会被计入；一个可对照的纠正都没有时，表里会注明无法给裁判打分。以 CLI 的 `finish` 调用结束的回合（结构化结果）、没有最后一条消息的回合、请求为空的回合，都不做判断，表里按"没有提醒"计。

干跑会打印：组了多少个 prompt、多大、截断了多少长段和多少步，以及输入 token 和费用的估算（按字符数的粗略规则，不是实际计数；输出和思考的 token 另算）。真调要先 `pip install anthropic`，并配好 Anthropic 凭据（`ANTHROPIC_API_KEY` 或 `ant auth login`）。它会把每个被判回合的全文发给 API（设置了 `ANTHROPIC_BASE_URL` 时发往那里，汇总会写出主机名），代码和命令输出都在内；每个付了费的回答（判决，以及用不了的回答）都追加写入 JSON Lines 文件 `HARDLINE_JUDGE_LOG`。真调必须设置它，而且必须放在仓库之外，因为里面会引用你的会话：路径在仓库里面，或者写不进去，都会在第一次调用之前就停下。调用按文件顺序进行，所以设了上限的运行只判最前面那些点，其中可能一个被纠正的回合都没有；要让裁判在全部回合上打分，允许的调用数要不少于干跑组出的 prompt 数。调满 `HARDLINE_JUDGE_CALLS` 次之后，或者遇到每次调用都会重复的失败（没装 SDK、请求或凭据被拒、没设日志），后面每一处都记为错误，而不是当作通过，也不再发出任何调用。模型默认 `claude-opus-5-5`，可用 `HARDLINE_JUDGE_MODEL` 改；请求用 adaptive thinking、effort high、固定的 JSON schema 回答，并开启服务端拒答回退（Haiku 系列没有回退）。拒答、回答被截断、回答不符合 schema，都在那一处记为错误。真调打印的费用是近似值：所有 token 都按所请求模型的价格计算。

能信到什么程度：它还没对真实 API 跑过，所以 API 是否接受这个请求、它和你的纠正吻合到什么程度、真跑一次要花多少钱，都还不知道；它的测试用的是 SDK 替身。用来对照的纠错措辞表很粗（见上），你没纠正的回合也不能证明那一轮照你说的做了。它只看得到转录里的东西：屏幕上、浏览器里、或没被任何工具打印出来的文件内容，它都看不到。智能体最后一条文字回复之后如果还有工具调用，判的仍是那条回复。它还不是钩子：用这份清单让智能体继续下去，能不能改变最终交付，只有真的接进会话跑起来才看得出来。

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
| **[GodKey Skill](https://github.com/godkey1314/godkey-skill)** | 给规则本身做行为评测的想法（属于仓库工具，不在规则里） | 按项目安装的文档体系与变更包、提交时的质量门禁、文件数上限、第二轮盲审、禁止压制 lint 的规定 |
| **[Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) · [IFScale](https://arxiv.org/abs/2507.11538)** | 压至 23 行（约 9 KB）且 5 条红线置顶降注意力衰减；用 20ms 无 `git` 结构化 `Stop` 钩子兜底 | 工具拦截弹窗与对回复措辞的正则检测（防误报、防卡死过夜任务） |

### 已知边界
- `AGENTS.md` 属于软约束，在超长上下文中模型仍可能偶发走神，因此 Antigravity 和 pi 用户建议配合可选的钩子兜底。
- `hooks/discipline_stop.py` 依赖 Antigravity 的 `hooks.json` 与 `transcript_full.jsonl` 协议，`pi` 通过 `pi/hardline/index.js` 接入；Claude Code / Codex 用户直接使用 `AGENTS.md` 即可，如需钩子需按各自客户端格式适配。
- 在 `pi` 里，扩展需要 `pi` 0.87.0 或更新版本（用到 `agent_before_settle` 边界；更老的版本能加载它，但它什么都不做），并且 PATH 里要有 `python3`。它按参数而不是名字区分工具：`pi` 自带的 `edit` 和 `write` 算改动；带 `command` 的工具算运行，可以算作验证；带搜索 `pattern` 或脚本（`code`）的工具算查看，它的输出算亲手看到的证据，但它本身不算验证；带 `path` 的工具算打开了那个文件；名字像 `subagent` / `delegate` 并且点名了代理的工具算委派（代理名里含 "review" 才算审查）。脚本自己发起的调用，通过 `pi` 的嵌套调用记录逐个跟进，但记录里没有它们的输出，超过 `pi` 大小上限的参数也不在里面。通过不属于以上任何一类的工具做的检查（比如诊断类工具），不会被当成验证。
- 别的扩展启动的后台任务，`pi` 不给扩展任何信号。所以每轮唯一的一次提醒，可能花在代理只是在等后台任务的那次停顿上，任务回报之后它做的事不再检查。把每次续跑都当作新用户消息送入的目标循环扩展，会让每一轮迭代各算一轮。没有保存会话的子进程（子代理通常这样启动）不介入；保存了会话的按普通会话对待。它和钩子共用一键开关，已在 `pi` 1.7.0 上测试。
- 钩子只做结构化检查，与对话语言无关：它看的是工具调用、`file:line` 形式的引用和 `not verified` 这个固定标签，不判断回复说了什么。「0 读文件出方案」和「主观听感断言」交给红线 1 与红线 5 约束；用正则抓这两类会误伤正常的拒绝和日常用语。
- 「改完代码漏验证」检查只验证最后一次编辑后是否执行过命令，无法替代模型核查命令质量（由红线 3 与独立审查兜底）。通过 shell 命令做的修改（`sed -i`、重定向、代码生成器）它看不到。
- 审查靠名称识别：子代理的类型或角色名里含 "review"（即 `AGENTS.md` 要求的命名），且是在本轮第一次代码编辑之后派出的，才算数。T3 Code 里 role 为 `review` 的 `delegate_task` 同样算数。
- 改动规模统计的是编辑量，不是净 diff：每个文件取最后一次整文件写入的行数，加上之后各次编辑改动的行数。整文件覆盖一个已有文件会把新内容全部计入，反复改同几行会每次都计。
- 「二手证据」检查按文件名匹配（只认一份固定的代码/配置扩展名清单），只认写成 `name.ext:行号` 或 `name.ext#L行号` 的引用，并且只在本轮派过子代理或收到 T3 Code 委派结果时才运行。它无从知道一条引用到底是哪来的：只在 `git diff` 片段里、或者只在 `name.ts(12,5)` 这种编译器输出里见过的文件仍算没打开过；写成 `example.sh:8443`、`Node.js:18` 的主机名或版本号也可能被当成文件。已经标了 `not verified`（不分大小写）的行不算。
- 自动追问是提问而不是检查：钩子分辨不出认真回答和敷衍回答。它只在重大工作时触发（日常小改动靠规则本身），而「方案」只有写成文档并带行号引用了 `>=4` 个代码文件才算重大——直接写在回复里的方案、或者不引用任何代码行的方案不会被追问；反过来，重写一份本来就带这类引用的旧文档也会被追问。
- 钩子无法判断汇报是否如实反映了工具打印的全部结果：没有任何结构化信号能区分「失败的指标」和「无害的数字」。这一点只能靠红线 5 和独立审查。
- 规则文件告警按磁盘上的原始大小检查 `AGENTS.md` 和 `GEMINI.md` 是否超过单文件 24,000 字节的上限；它不展开 `@` 引入，不检查 `.agents/rules/*.md`，也不估算 Antigravity 对全部规则合计的 20,000 token 预算。文件不瘦下来它每次开会话都会提示；不想看就取消注册 `discipline-doctor`。
- 每轮只提醒一次，发生在第一个「完全空闲且有问题可提」的停顿上（子代理的报告或后台任务的结果里引用了 `[DISCIPLINE_CHECK]`、但不带钩子自己的开头 `Stop hook blocked termination:` 的，钩子和 doctor 的统计都不算作提醒）：提醒之后做的事不会再检查；如果代理在中途无任务运行时停顿，自动追问可能早于最终汇报。T3 Code 把委派结果当作一条新的用户消息送回来，对钩子来说那是新的一轮。
- 子代理或后台命令还在运行时，Antigravity 报告 `fullyIdle: false`，钩子会等到之后那次停顿再判断（在 Antigravity 1.5.23 的 ACP 模式下实测，T3 Code 用的就是这个模式）。一个永远不结束的后台任务（没按守护进程方式启动的服务）会让钩子在该轮保持沉默。
- 会话启动体检只在加载了你的钩子的地方运行。没链接的 T3 Code profile 内部、或者 `hooks.json` 本身丢失或损坏时，它发不出警告；这两种情况靠手动报告发现。
- 会话启动警告用的是 `errorMessage` 步骤：ACP 模式下它会送到用户面前而不进入模型上下文；CLI 的打印模式（`-p`）只把它记进 transcript，不会打印出来。文档里的 `metadata.user_markdown` 写法在 Antigravity 1.5.23 上会让钩子调用失败，所以没有采用。

## 协议

[MIT](./LICENSE)
