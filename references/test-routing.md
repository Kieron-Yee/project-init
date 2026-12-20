# 测试路由与影响闭包

目标：**每次不必跑全量，但本次变更的影响闭包必须跑全。**

影响闭包 = 变更模块的测试 + 反向依赖该模块的测试 + 需求验收测试 + 受影响的契约/消费者测试 + 关联关键 smoke 测试 + 新增/修改的测试本身。未知或高风险时回退全量。

## 1. 测试分层

按能抓住问题的最低成本层来写，不要为了覆盖率把所有东西都做成 E2E。

| 层 | 验证什么 | 典型位置 | 运行成本 |
| --- | --- | --- | --- |
| Unit | 纯逻辑、边界、错误分支；不依赖网络/真实数据库 | 就近或 `tests/unit/<domain>/` | 毫秒级 |
| Integration | 跨边界协作：DB、文件系统、HTTP handler、消息队列 | `tests/integration/<domain>/` | 秒级 |
| Contract | API/事件/schema 的消费者-提供方契约 | `tests/contract/` | 秒级 |
| E2E / Smoke | 少量关键用户链路，真实入口驱动 | `tests/e2e/`、`tests/smoke/` | 分钟级，控制数量 |

- 每一条验收标准至少有一个对应的自动化测试，或在规格里明确写出未覆盖原因。
- Bug：先写一个在修复前会失败的回归测试；不要只修代码。
- 新行为：至少覆盖主路径和一个重要错误/边界分支。
- 接口变化：更新 contract/consumer 测试。
- 测试要断言行为，不要只断言实现细节或框架本身。
- 不把“覆盖率百分比”当唯一目标。验收标准和需求 ID 的对应关系重要得多。

## 2. 统一命令入口

`docs/testing/INDEX.md` 是 Agent 每次开发必读的测试路由；`docs/testing/strategy.md` 是写测试时读的详细策略。

把命令接到项目原生的入口（`package.json` scripts、`Makefile`、`justfile`、`tox` 等），并采用稳定的逻辑名：

| 逻辑命令 | 用途 |
| --- | --- |
| `test` | 当前聚焦测试（可选，开发中快速循环） |
| `test:affected` | 提交前：本次变更的影响闭包 |
| `test:full` | 全量测试；合并/主分支/定时/发布前兜底 |

实际命令必须从 manifest、配置或实测得到。不能确定时写 `TODO`，不要猜。
测试策略里还要写：需要的服务/环境、如何启动、已知慢测试、flake 处理、不可运行的平台/硬件。

测试必须可重复：固定时间/随机种子，测试数据隔离，临时数据库/容器，不依赖执行顺序；每个测试可独立运行。不要用 `sleep` 掩盖竞态。

## 3. 影响闭包

| 变更 | 至少运行 |
| --- | --- |
| 某模块代码 | 该模块的 unit/integration 测试 |
| 共享库 / 公共模块 | 所有使用者的测试（通过依赖图或保守映射） |
| 公共接口/契约 | 对应 contract tests 和消费者测试 |
| 需求/验收标准 | 对应需求 ID 的验收测试 |
| 用户可见关键链路 | 关联 smoke/E2E |
| 测试文件变更 | 该测试文件所在测试域；它自身必须运行 |
| 依赖、锁文件、runner、fixture、CI、schema、全局配置 | 全量或明确的大范围，不能只跑一个模块 |
| 无法映射的路径 | 全量（保守回退） |

“共享库只影响一个模块”是假设，不是事实。要么用构建图求出反向依赖闭包，要么在映射中把它列入所有使用者的路径，或放入全量触发清单。

## 4. 选择实现优先级

1. **原生依赖/构建图工具**：Nx、Bazel、Pants、Gradle/Maven 多模块等能给出 affected 目标时，优先用它们。把实际调用封装到 `test:affected`。
2. **显式测试映射**：没有构建图工具时，使用 `tests/test-map.json` + `scripts/test_affected.py`。
3. **无法可靠选择**：运行全量；记录尚未接入选择器。

不要为了“省测试时间”写一个只会按文件名猜、永不回退全量的脚本。选择器宁可多跑，也不要漏跑后还报告成功。

### 测试映射格式

从 `assets/test-map.json.tmpl` 复制为 `tests/test-map.json`，把所有占位符换成真实路径与命令：

```json
{
  "version": 1,
  "full_command": ["python3", "-m", "pytest"],
  "ignore": ["docs/**", "**/*.md"],
  "always_full_on": [
    "**/pyproject.toml",
    "**/uv.lock",
    "tests/conftest.py",
    "tests/support/**"
  ],
  "areas": [
    {
      "id": "billing",
      "sources": ["src/billing/**", "src/shared/money/**"],
      "tests": ["tests/billing/**", "tests/contract/billing/**"],
      "commands": [
        ["python3", "-m", "pytest", "tests/billing", "tests/contract/billing"]
      ]
    }
  ]
}
```

语义：

- `sources` / `tests`：改动路径匹配任一 glob 时选中该测试域。`*` 不跨目录，`**` 可以跨目录。
- `commands`：命中该域后要执行的命令 argv 参数数组（不经过 shell）。每个域可以有多个命令。
- `ignore`：只改这些路径时不需要运行代码测试（例如纯文档）。文档站检查另算；不要用它忽略代码。
- `always_full_on`：匹配任一模式就运行 `full_command`，例如依赖锁、runner 配置、共享 fixture、schema/migration 设置、CI。
- 任何改动既不匹配 `ignore`，也不匹配 `always_full_on`，又没匹配任何测试域 → **全量**。
- 通用脚本只做直接的 glob 映射，**不会自动计算传递依赖**。共享模块要么列入每个使用者的 `sources`，要么列入 `always_full_on`；有成熟构建图时不要用这个近似脚本。

使用方式：

```bash
python3 scripts/test_affected.py --root . --base origin/main --dry-run
python3 scripts/test_affected.py --root . --base origin/main
python3 scripts/test_affected.py --root . --run-full
```

把第一/第二条命令包装到项目的 `test:affected`（CI 中显式指定 base），全量包装到 `test:full`。
脚本会在 stdout 打印选中的 area、原因和真实执行的命令；命令失败则非零退出。CI 里必须要求这个 gate；本地 Agent 必须报告是否实际运行过。

## 5. 全量测试仍要兜底

- 主分支 / merge queue：全量测试；
- 夜间或按计划：全量测试；
- 发布前：全量测试；
- 选择器、映射或测试基础设施改动：跑全量；
- 如果全量测试一两分钟能跑完，直接每次都跑全量更简单、更可靠，不要为省几十秒维护复杂选择器。

选择器的漏测是长期风险：当全量测试抓到一个本应被 affected 选中的测试时，把场景补进映射并记录。不要因为局部测试通过就声称全量安全。

## 6. 完成标准与证据

- [ ] 新行为有新增/更新的测试；Bug 有修复前失败的复现测试。
- [ ] 相关需求 ID 与验收测试关联；未覆盖的验收标准已说明。
- [ ] 运行了项目标准的影响闭包命令（或说明全量由 CI 兜底）。
- [ ] 未运行的测试写清命令、原因和风险，不写“应该没问题”。
- [ ] 没有删除、跳过、改弱测试来让套件通过。
- [ ] 测试结果和命令写进最终报告和 PR 的 `Test impact`。

推荐最终报告：

```text
Tests added/changed:
Tests run (commands + result):
Not run / why:
Selection notes (areas or full fallback):
```

## 7. 常见错误

- 只跑新写的那一条测试，不跑受影响域或既有测试；
- 改共享库只跑一个调用方；
- 依赖/lockfile/runner 配置变化仍只跑局部；
- 不运行就写“全部通过”或只说“逻辑很简单”；
- 测试里只复制实现细节，没有验证用户可观察行为；
- 用反复 rerun 掩盖随机失败，而不是修复 flake 或标隔离；
- 把测试映射当完整依赖图；没有说明它的限制；
- 只把规则写在 skill 或提示词里，没有放进仓库的可执行命令/PR 检查。
