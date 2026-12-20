---
name: project-init
description: >-
  Bootstrap or retrofit a repository for agent-driven development. Creates a
  short AGENTS.md map, layered docs and requirements/architecture/test routing
  indexes, ADR templates, and a test-impact workflow that runs the complete
  affected test closure with a safe full-suite fallback. Use when starting a
  new project, initializing project documentation/tests, or making an existing
  repo agent-ready. Not for routine feature work or one-off test runs.
license: MIT
metadata:
  version: "0.1.0"
---

# Project Init — 文档与测试运营系统

把一个仓库初始化或改造为 **agent-ready**：文档可路由、测试按影响选择、规则可长期生效。

**这是安装器，不是日常规则手册。** 运行一次后，后续 Agent 读取的是仓库里的
`AGENTS.md`、`docs/index.md`、文档索引和测试索引；不需要再次调用本 skill。

`<skill-dir>` 指本 `SKILL.md` 所在目录。所有脚本都用实际绝对路径调用。

## 何时使用

- 新项目在写第一批业务代码前；
- 已有项目没有文档路由、测试路由或 agent 入口；
- 想给已有 `README.md`、`AGENTS.md`、`docs/`、测试体系补齐治理；
- 重新运行以修复或升级本 skill 生成的区块（必须幂等）。

## 何时不要使用

- 日常功能开发、Bug 修复或只跑一个测试命令；
- 只需要写一份 README 或一个 spec；
- 想直接生成完整的产品文档或 SDD 全套工件；
- 用户只让你审查或解释当前项目，没有要求改仓库。

## 不可违反的约束

- **先只读盘点，再写。** 先读 `references/doc-routing.md` 和
  `references/test-routing.md`；需要确定命令时读 `references/stack-adapters.md`。
- **不覆盖用户内容。** 已存在的 `AGENTS.md`、文档、测试、CI 文件必须合并或保留；
  无法安全合并时说明原因并询问。不要删除或重命名已有文档来套模板。
- **不编造事实。** 没验证过的命令、框架、测试路径或链接不要写成已验证。未知就是
  `TODO`，并列入最终报告的 blockers。
- **不安装依赖**（包管理器安装、下载二进制等），除非用户明确同意。
- **不提交、不推送**，除非用户在本轮明确要求。
- **不制造空壳。** 只创建最小骨架、真实命中的路由和模板；不要为每个目录都建空文档。
- **不把详情塞进入口文件。** `AGENTS.md` 是地图；详情写进 `docs/` 并由索引链接。
- **模板占位符必须替换。** 不允许把 `{{...}}` 留在生成的标准文件里。
- **命令执行结果才算证据。** 未运行就写 `not run` 和原因。

## 工作流

### Step 0 — 只读盘点

```bash
python3 <skill-dir>/scripts/inspect_repo.py --root . --json
```

如果脚本不可用，手工做等价检查。至少确认：

- Git 根目录、当前分支、工作区是否干净；
- 语言、包管理器、测试 runner、现有测试和 CI；
- 现有 `AGENTS.md` / `CLAUDE.md` / `.github/copilot-instructions.md` / rules；
- 现有 README、`docs/`、规格、ADR、架构文档；
- 哪些命令可从 manifest 或配置中确认，哪些只是猜测。

工作区有未提交改动时不要回退它；只修改与你任务相关且有必要的文件。
如果新项目、已有项目或根目录本身不明确，先问一个简短问题。

### Step 1 — 选择范围并说明写入计划

在编辑前，用几行说明将创建、更新、沿用和暂缺的内容。两条路径：

- **Greenfield**：只问会阻塞初始化的信息（项目目的、技术栈、测试框架）。
  能用安全默认值就先用，并明确说明假设。
- **Brownfield**：先接上已有文档和测试，再补缺口。不要为了统一而迁移所有旧文件。

读取 `references/doc-routing.md` 和 `references/test-routing.md`。
需要把命令映射到具体语言/工具时，再读 `references/stack-adapters.md`。

不要启动完整 SDD 流程；本 skill 只建立文档和测试的长期基础设施。

### Step 2 — 安装文档路由

从 `<skill-dir>/assets/` 取模板，生成或合并：

| 文件 | 作用 |
| --- | --- |
| `AGENTS.md` | 每次自动加载的入口：目标、读文档和写测试的流程、硬约束 |
| `README.md` | 人类入口；如已存在只补缺，不覆盖 |
| `docs/index.md` | 根路由：任务类型 → 下一层索引/文档 → 必须更新什么 |
| `docs/requirements/INDEX.md` | 需求域 → 规格 → 验收标准 → 验收测试 |
| `docs/architecture/INDEX.md` | 模块 → 路径 → 架构文档 → 相关 ADR |
| `docs/testing/INDEX.md` | 测试域 → 测试位置 → 触发条件 → 命令 |
| `docs/testing/strategy.md` | 测试分层、数据/隔离、确定性、flake 和影响闭包规则 |
| `docs/adr/INDEX.md` | ADR 索引；用 `assets/adr-template.md` 创建 `docs/templates/adr.md` |
| `docs/templates/` | 可选的模板：复制 `assets/adr-template.md`、`assets/requirement-template.md` |

模板对应关系：`assets/AGENTS.md.tmpl` → `AGENTS.md`；
`assets/docs-index.md.tmpl` → `docs/index.md`；
`assets/requirements-index.md.tmpl` → `docs/requirements/INDEX.md`；
`assets/architecture-index.md.tmpl` → `docs/architecture/INDEX.md`；
`assets/testing-index.md.tmpl` → `docs/testing/INDEX.md`；
`assets/testing-strategy.md.tmpl` → `docs/testing/strategy.md`；
`assets/adr-index.md.tmpl` → `docs/adr/INDEX.md`。

要求：

- `AGENTS.md` 控制在约 100–120 行；根路由与域索引各保持一屏以内。
- `AGENTS.md` 的托管区块用 `<!-- project-init:managed:start -->` 和
  `<!-- project-init:managed:end -->` 包住。新仓库可整份使用模板；已有文件只替换
  托管区块，没有标记时先读清内容再合并，避免重复和冲突。
- 已有文档不强行迁移：把真实路径写进索引；占位域只在确有必要时创建。
- 根路由只写“去哪里读/更新”，不要把架构或需求的全文复制进去。
- 需求使用稳定 ID（例如 `REQ-BILL-01`）和可验收标准；架构重要取舍用 ADR 记录。
- `CLAUDE.md`、Cursor rules、Copilot instructions 等工具专属文件不要复制
  `AGENTS.md` 全文。已有入口用导入或短指针（见 `references/doc-routing.md`）。

### Step 3 — 安装测试路由与影响闭包

读取 `references/test-routing.md`。生成或合并 `docs/testing/INDEX.md` 和
`docs/testing/strategy.md`，并尽量让下面的东西真实可用：

- 项目原生测试框架和统一命令入口；
- 测试分层和每条测试域对应哪些代码/需求；
- **受影响测试闭包**：直接测试、反向依赖、契约、需求验收、关联 smoke、变更测试本身；
- **保守回退**：未映射路径、共享/全局代码、依赖/锁文件、测试配置、schema、CI 变化
  → 全量测试；不确定就是全量；
- 全量测试仍在合并门禁、主分支、定时或发布前兜底。

如果仓库有 Nx、Bazel、Pants 等原生 affected 能力，优先接它。
否则可将 `<skill-dir>/assets/scripts/test_affected.py` 复制为
`scripts/test_affected.py`，将 `<skill-dir>/assets/test-map.json.tmpl` 复制为
`tests/test-map.json`，填成真实的源码→测试和命令映射，再把
`test:affected` / `test:full` 接到项目原生命令入口。

**已知限制要说清楚**：映射文件是保守近似，不是完整依赖图。无法证明安全时运行全量。
没有测试框架或命令时，先询问是否选择/安装；没有用户同意就不要装。此时把
“test harness” 列为 blocker，不要说测试系统已经配置完成。新项目在技术栈已知时，
至少加一个真实可运行的 smoke/unit 测试作为示例。

### Step 4 — 接入检查与防止回退

- 用 `<skill-dir>/assets/pull-request-template.md` 创建或合并
  `.github/PULL_REQUEST_TEMPLATE.md`（若项目使用 GitHub）。
- 写入 `AGENTS.md` 的“完成标准”：行为变化写/改测试；Bug 先写复现测试；文档和代码
  同 PR 更新；生成文档不手改；不能靠删除/跳过测试通过。
- 可选：检查 Markdown 相对链接、生成文档漂移、测试配置改动触发全量。
- 真正的红线用 linter、测试、权限、hook、CI 守，不要只在提示词里说“不要”。

### Step 5 — 验证

读取 `references/verification.md`，然后运行：

```bash
python3 <skill-dir>/scripts/verify_init.py --root .
```

修复所有 `ERROR`；`WARN` 要修或向用户说明。只运行当前环境安全、且用户允许运行的
测试命令；把实际执行结果记下来。没有运行的就写 `not run` 和原因。
再检查一次：第二次应用托管区块应没有重复内容或非预期 diff。

### Step 6 — 报告并交接

最终回复保持简洁，包含：

```text
Created:
Updated:
Preserved / skipped:
Detected stack and verified commands:
Verification performed:
TODO / blockers:
Next step:
```

明确告诉用户：日常开发不需要再次运行 `project-init`；从下一次任务开始，入口是
`AGENTS.md` → `docs/index.md` → 命中的文档 → 命中的测试。

## 参考文件怎么读

| 什么时候读 | 文件 |
| --- | --- |
| 设计或合并文档路由之前 | `references/doc-routing.md` |
| 配置测试索引、映射和回退规则之前 | `references/test-routing.md` |
| 需要把命令映射到具体语言/工具时 | `references/stack-adapters.md` |
| 最终验证和汇报之前 | `references/verification.md` |

## 常见偷懒及其真相

| 常见说法 | 必须怎么做 |
| --- | --- |
| “项目还小，以后再建索引” | 现在建最小路由；不需要提前生成完整文档集 |
| “先写代码，测试之后再补” | 行为变更写/改测试；Bug 先有复现测试；纯文档/注释改动才可豁免 |
| “只改了一点，肯定只影响当前模块” | 用影响映射或依赖图判断；未知、共享或基础设施变化 → 全量 |
| “已有 AGENTS.md，直接覆盖更快” | 合并；保留用户规则；不能安全合并时询问 |
| “把 SDD 全套模板都生成最保险” | 只生成项目当前需要的部分；过度文档会增加审查成本 |
| “测试没跑，但代码看起来没问题” | 未运行就标 `not run` 和原因；不能自称完成验证 |

## 退出条件

- [ ] `AGENTS.md` 有用且短，托管区块可重复更新；没有覆盖用户规则。
- [ ] 根路由、需求索引、架构索引、测试索引、测试策略、ADR 索引已存在。
- [ ] 文档中的相对链接有效；没有未替换的 `{{...}}`；未知处明确标 `TODO`。
- [ ] 测试命令要么已实测，要么明确记录为未验证/blocker；没有编造。
- [ ] 受影响测试闭包、未知回退到全量和全量兜底规则都写清楚。
- [ ] `verify_init.py` 无 `ERROR`。
- [ ] 最终报告说明了创建、更新、验证和 blocker。
