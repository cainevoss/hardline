# agent-discipline

一套极简的全局 AI 编程纪律方案：一份 **23 行纯英文 `AGENTS.md`**（全平台通用）+ 一个可选的零依赖 **Antigravity `Stop` 钩子**。不装重流程大礼包，不往每个项目塞模板文档，专治 AI 编程里最常见、最致命的几类翻车。

[English](./README.md) | 简体中文

---

## 一键接入 — 直接发给你的 AI Agent

打开 **Antigravity**、**Claude Code**、**Codex**、**Gemini CLI** 或 **Cursor**，直接粘贴下面这段话即可自动安全接入：

```text
帮我把 https://github.com/ryananthonymartinez/agent-discipline 接入为我的全局 AI 编程纪律规则：

1. 拉取 https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md。
2. 自动识别我当前工具对应的全局规则路径：
   - Antigravity：~/.gemini/config/AGENTS.md
   - Codex：~/.codex/AGENTS.md
   - Claude Code：~/.claude/CLAUDE.md
   - Gemini CLI：~/.gemini/GEMINI.md
   - 其他工具：放当前仓库根目录 ./AGENTS.md（拿不准先问我）。
3. 如果目标路径已有规则文件，不要直接覆盖，先给我看 diff 或合并方案再写入。
4. 如果我当前用的是 Antigravity，先问我是否同时安装可选的 Stop 钩子：
   - 拉取 hooks/discipline_stop.py 到 ~/.gemini/config/discipline_stop.py 并加执行权限；
   - 将 hooks/hooks.json 里的 "discipline-stop" 配置安全合并进 ~/.gemini/config/hooks.json（保留原有其他 hooks，不整文件覆盖）。
5. 不要改动其他无关文件。完成后提醒我新开一个会话做 5 秒加载验证。
```

接入后新开一个会话，发这句即可在 5 秒内确认是否生效：

```text
不要读文件也不要运行命令，只列出你全局规则里 Hard Rules 的 5 个加粗小标题。
```

---

## 专门解决哪些翻车毛病？

| 真实踩坑场景 | 本方案如何治理 |
|---|---|
| **先拍脑袋给方案、后翻代码自我推翻** — 没读源码和既有约束就顺嘴给「3 刀方案」，被追问一句才去查代码推翻一半 | **红线 1**：任何涉及具体项目的分析、诊断、排障或改造方案（含只出方案不改代码），必须先读源码、调用方、项目文档（`AGENTS.md`、`CLAUDE.md`、`README`、`docs/`）与既有硬约束，附 `file:line` 证据，没查的明标 `not verified`。 |
| **抽检当全检、粗指标归零骗自己** — 255 秒音频只查 3 段切片（26%），看粗脚本报 `0` 就宣布全曲没问题 | **红线 2**：任何验证必须说明精确覆盖范围（查了哪段、**没查哪段**）以及脚本阈值和盲区；局部抽检禁止报通过；效果/质量缺陷必须沿管线逐级对比中间产物定位根因。 |
| **另写平行假验收脚本、为了过测改断言** — 绕开真实生产管线写简化脚本凑绿灯，或放宽断言、加 `skip`、插 `type: ignore` / `as any`、吞异常 | **红线 3**：非琐碎改动必须经真实生产入口、用真实输入端到端跑通并核对实际产出（最后一次改动后重跑，涉及编译/常驻服务先重建或重启）；辅助脚本标 `helper` 不当验收证据；禁止一切削弱测试或掩盖失败的手段。 |
| **悄悄删改用户定好的既有逻辑** — 为了改着省事，顺手删掉用户逐字定好的文案、缓存闸门、fallback 或校验 | **红线 4**：默认保留所有既有逻辑与硬约束；仅用户明确要求，或复现证据证明该分支本身即 bug 根因时方可修改/删除，并单独说明理由。 |
| **自称「听过/看过效果好」& 原地叠补丁** — 代人判断听感/画面美观，或同一个 bug 连续修不好还继续叠补丁 | **红线 5**：听感/画面/UX 体验一律标 `requires human verification`；做不到如实报 `incomplete` 和卡点；排障一次只验证一个假设，连败 3 次停下回退重查根因。 |
| **漏改并列入口、堆功能、大改动自己审自己** — 修了 CLI 漏了并列 API，顺手加未要求参数，大重构没人挑刺 | **改动纪律**：同步所有调用方与并列入口（CLI/API/UI/批处理等）；typo/格式等琐碎改动直接改、一句话汇报零流程税；重大改动（`>=4` 非测试文件、`>100` 行含新文件、公开接口/schema、核心逻辑、新依赖、无人值守）强制派新上下文独立子代理核查四项。 |

---

## 两层架构：为什么这样设计？

1. **`AGENTS.md`（通用层 — 任何 AI 编程工具直接可用）**  
   仅 23 行纯英文规则文件，刻意保持短小精悍（避免超长规则文件稀释模型注意力、徒增 token 成本），将 5 条不可妥协的红线放在文件最顶部。核心规则文件使用纯英文编写，跨模型遵循率更高，日常发中文提问照样正常回复中文。
2. **`hooks/discipline_stop.py` + `hooks/hooks.json`（可选硬兜底层 — 仅 Antigravity）**  
   纯文本规则终究是软约束。这个约 230 行、仅用 Python 标准库的轻量 `Stop` 钩子**只在主代理每轮准备交卷时运行一次（约 20ms）**——不拦截工具、不弹窗（不卡 `/goal` 过夜），并通过直接扫描 `transcript_full.jsonl` 中的 `[DISCIPLINE_CHECK]` 标记，**数学保证每轮最多只触发 1 次、绝不死循环**：
   - 改完代码后最后一次编辑之后没跑任何验证命令 → 拉回提醒验证；
   - 本轮非测试代码改动达到重大阈值（只统计本轮改过的文件，**绝不误计你原本未提交的脏文件**）却没派独立审查子代理 → 拉回提醒派审查；
   - 英文对话下 0 读文件直接抛出代码改造方案，或做主观感官断言未标需人工验收 → 拉回提醒；
   - 自动跳过所有子代理、纯问答、纯文档/typo 修改以及家目录聊天。

---

## 手动安装

### 1. 安装全局规则（`AGENTS.md`）

**Antigravity（推荐路径）**
```bash
mkdir -p ~/.gemini/config
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.gemini/config/AGENTS.md
```

**Codex**
```bash
mkdir -p ~/.codex
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.codex/AGENTS.md
```

**Claude Code**
```bash
mkdir -p ~/.claude
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.claude/CLAUDE.md
```

**Gemini CLI**
```bash
mkdir -p ~/.gemini
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/AGENTS.md \
  -o ~/.gemini/GEMINI.md
```

> **提示**：Antigravity 用户请勿同时在 `~/.gemini/AGENTS.md` 和 `~/.gemini/config/AGENTS.md` 各放一份，两者会同时加载导致规则重复。推荐放 `~/.gemini/config/AGENTS.md`，与 Gemini CLI 互不干扰。

### 2. 安装可选 Stop 钩子（仅 Antigravity）

仅依赖系统自带的 Python 3，无需安装任何第三方库：

```bash
curl -fsSL https://raw.githubusercontent.com/ryananthonymartinez/agent-discipline/main/hooks/discipline_stop.py \
  -o ~/.gemini/config/discipline_stop.py
chmod +x ~/.gemini/config/discipline_stop.py
```

将 [`hooks/hooks.json`](./hooks/hooks.json) 中的 `discipline-stop` 配置合并进 `~/.gemini/config/hooks.json`：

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
  }
}
```

---

## 日常控制与一键开关

- **临时放宽某条红线**：在当次提问中直接点名放宽哪一条即可；「赶时间 / 不用问我 / 今晚做完」或仓库内文件不会放宽红线。
- **一键临时关闭 Stop 钩子**（不影响 `AGENTS.md`）：
  ```bash
  touch ~/.gemini/config/DISCIPLINE_HOOK_OFF
  # 恢复开启：
  rm ~/.gemini/config/DISCIPLINE_HOOK_OFF
  ```
- **彻底卸载钩子**：删掉 `~/.gemini/config/hooks.json` 里的 `discipline-stop` 项即可（没有其他 hook 时写 `{}`）。
- **防止规则膨胀**：如果平时使用 `/learn` 自动追加经验，建议定期看一眼 `AGENTS.md`，保持在 30 行以内。

---

## 仓库结构与测试

```text
.
├── AGENTS.md                     # 23 行通用全局规则（纯英文）
├── hooks/
│   ├── discipline_stop.py        # 可选 Antigravity Stop 钩子（纯 Python 标准库）
│   └── hooks.json                # 钩子配置（使用相对路径，零硬编码）
├── tests/
│   └── test_discipline_stop.py   # 9 项钩子单元测试
├── README.md                     # 英文说明文档
├── README.zh.md                  # 简体中文说明文档
└── LICENSE
```

运行钩子单元测试：

```bash
python3 -m unittest discover -s tests -v
```

---

## 参考来源与已知局限

本方案结合真实生产事故复盘，吸收了多个公开工程实践的精华（Ponytail、Karpathy 风格短规则、DocSpring Playbook、Superpowers 的验证/排障/审查核心条款、Anthropic 长任务指南、Aider/Codex 约定），同时刻意排除了过重的文档与流程框架（Memory Bank、全局强制 TDD、重型 Spec 脚手架）。

**坦诚说明边界：**
- `AGENTS.md` 属于软约束，在超长上下文中模型仍可能偶发走神，因此 Antigravity 用户建议配合可选 `Stop` 钩子兜底。
- `hooks/discipline_stop.py` 依赖 Antigravity 的 `hooks.json` 与 `transcript_full.jsonl` 协议；Claude Code / Codex 用户直接使用 `AGENTS.md` 即可，如需钩子需按各自客户端格式适配。
- 钩子的结构化检查（改完代码漏验证、大改动漏派独立审查）与对话语言无关，中文/英文对话同等有效；自然语言抓包（0 读文件方案、主观听感断言）仅匹配英文措辞。
- 「改完代码漏验证」检查只验证最后一次编辑后是否执行过命令，无法替代模型核查命令质量（由红线 3 与独立审查兜底）。

## 协议

[MIT](./LICENSE)
