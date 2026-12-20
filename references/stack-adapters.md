# 技术栈适配指南

这份文件只在需要把“测试影响闭包”映射到具体命令时读取。不要盲目套用示例；以仓库的 manifest、配置和本地帮助为准。

## 通用步骤

1. 从 manifest / lockfile 识别包管理器、测试框架、monorepo 工具；
2. 找项目已有命令入口（`package.json` scripts、`Makefile`、`justfile`、`tox.ini`、`pyproject.toml`、`pom.xml`、CI）；
3. 用安全的列表/收集命令确认 runner 存在，例如 `pytest --collect-only`、`go test` 的列表参数或 `--help`；不要跑会改数据的命令；
4. 把已验证的完整命令写进 `docs/testing/INDEX.md` 和 `AGENTS.md`；
5. 没有测试框架或无法确认命令时，先询问；未获同意不要安装依赖，把缺口记入 `TODO / blockers`。

统一逻辑名：`test`（聚焦）、`test:affected`（提交前）、`test:full`（全量）。具体入口可以是 npm/pnpm script、Makefile/just target 或 CI job；逻辑名不必强行相同。

## JavaScript / TypeScript

- 从 `packageManager` 字段和 lockfile 判断包管理器：`pnpm-lock.yaml`、`package-lock.json`、`yarn.lock`、`bun.lock*`。
- 常见 runner：Vitest、Jest、`node --test`。阅读项目已有配置和 scripts。
- 单包示例（只作格式，不是通用命令）：在 `package.json` 增加：
  - `test:affected`: `python3 scripts/test_affected.py --base origin/main`
  - `test:full`: `vitest run`
- 有些 runner 自带 related/changed 能力；先查当前版本的帮助并实际试运行。不同版本的 flag、watch 模式与 CI 行为不同，不要把示例参数当事实。
- Monorepo：Nx、Turborepo、pnpm workspace 等可提供 project graph/affected 能力。优先使用仓库已有工具；把精确的 `base` 和 task 写进命令并在 CI 验证。Turborepo 的 filter 不等于完整反向依赖闭包，需确认它是否包含所有受影响消费者；不确定就回退全量。
- 注意 `npm test -- ...` 的参数转发差异；在脚本内优先用数组形式的 manifest 命令，避免 shell 引号问题。

## Python

- 从 `pyproject.toml`、`uv.lock`、`poetry.lock`、`requirements*.txt`、`tox.ini`、`noxfile.py`、`Makefile` 判断环境/runner。
- 常见命令形态：`python -m pytest tests/...`、`uv run pytest ...`、`poetry run pytest ...`；`pytest --collect-only` 可安全发现测试（仍以项目实际配置为准）。
- pytest 没有可靠的通用 affected 选择器；优先用 `scripts/test_affected.py` + `tests/test-map.json`，或项目已有的 tox/nox 组合。可在测试名或测试元数据中记录需求 ID，例如 `test_refund__rejects_negative_amount__REQ-BILL-02`，或注册自定义 marker。
- 数据库/网络集成测试要用隔离的临时服务或 fixture；没有环境时明确标 `not run`。
- `pytest-testmon` 一类基于历史覆盖的选择工具不是完整依赖闭包，升级/缓存失效时可能漏测；若采用，需要全量定时兜底并明确限制。

## Go

- 常见命令：`go test ./...`（全量）、按包 `go test ./services/billing/...`；monorepo 没有统一 affected 时可用映射脚本。
- 可用 `go list -deps`/构建信息辅助确定依赖，但不要手写一个未经测试的复杂选择器。先按包划分测试域。
- 测试缓存与 `-count=1` 等参数按项目约定确认；不能把缓存命中当作本次实际执行。

## Rust

- 常见命令：`cargo test`、工作区单包 `cargo test -p <crate>`、可选 `cargo nextest run`。
- Cargo 没有内建 affected 测试；使用按 crate/模块的映射或明确的全量回退。
- Doc tests、feature combinations 是否纳入全量由项目策略决定；没跑的写清。

## Java / Kotlin

- Gradle：`./gradlew test`、模块任务 `./gradlew :billing:test`；Maven：`mvn test`、`mvn -pl <module> -am test`。
- 多模块项目优先用构建工具的 task graph / module graph 确定依赖闭包；只跑单模块前确认共享模块的消费者测试。

## Monorepo 选择顺序

1. 仓库已有的构建图（Nx、Bazel、Pants 等）→ 用它，写好 base 参数；
2. 没有图工具 → `tests/test-map.json`，把共享源码加入各消费者 area，或列入 `always_full_on`；
3. 仍然无法确定 → 全量。**不要根据“看起来只改了一点”决定范围。**

## 必须写清的限制

- 通用 `test_affected.py` 只做 glob 映射，不计算传递依赖。
- 选择器只能缩小测试集；全量门禁仍然存在。
- 示例命令不是本仓库命令；`docs/testing/INDEX.md` 里的才是本项目事实。
- 如果 runner 需要真实服务、浏览器、数据库而未在环境配置中，记录下来；不要把 skip 当通过。
