# 初始化验证

只在最后验证阶段读取。验证的是**生成的仓库基础设施**，不是具体业务功能。

## 自动检查

```bash
python3 <skill-dir>/scripts/verify_init.py --root .
```

退出码 `0` 表示没有 ERROR；`1` 表示必须修复；`2` 表示参数/运行错误。

检查项：

- 必需文件是否存在：`AGENTS.md`、`README.md`、`docs/index.md`、
  `docs/requirements/INDEX.md`、`docs/architecture/INDEX.md`、
  `docs/testing/INDEX.md`、`docs/testing/strategy.md`、`docs/adr/INDEX.md`；
- 托管文件里是否还残留 `{{...}}` 模板占位符；
- `AGENTS.md`、`docs/index.md` 的行数是否超过建议值（警告）；
- Markdown 相对链接（忽略代码块、外链和页内锚点）是否可解析；
- `tests/test-map.json` 存在时：JSON 是否有效，是否含合法命令数组、areas 等；
- PR 模板、测试映射等可选文件缺失时，只警告并提示补充。

`verify_init.py` 不能证明测试命令能运行或文档事实正确。它还检查：

```text
Python 3.9+
```

脚本只用标准库。`ERROR` 必须修复；`WARN` 要么修复，要么在最终报告说明为什么保留。

## 必须人工/Agent 确认的事

- [ ] `AGENTS.md` 中的命令是真实项目命令；没有把示例当已配置。
- [ ] 路由表至少覆盖项目当前真实存在的一个需求域、一个架构域和一个测试域。
- [ ] 没有把已有规则覆盖掉；只更新了托管区块或做了保留式合并。
- [ ] 已阅读 `references/doc-routing.md` 和 `references/test-routing.md` 的要求。
- [ ] 若测试框架存在：执行一次安全的命令发现（如 collect/help）；能安全运行时运行最小的 smoke/unit；记录结果。
- [ ] 若测试框架不存在：已向用户说明，未擅自安装，`TODO / blockers` 中有记录。
- [ ] 若有 `tests/test-map.json`：试跑 `--dry-run`，确认已知模块选对、未知路径会回退全量。
- [ ] 第二次应用本 skill 的更新步骤不应重复追加内容；`git diff` 应只有预期改动。
- [ ] 最终报告没有把未验证的事说成已通过。

## 汇报格式

```text
Initialized docs & test harness:
Created: ...
Updated: ...
Preserved / skipped: ...
Detected stack: ...
Verified commands: ...
Verification: ...
TODO / blockers: ...
How to use: AGENTS.md -> docs/index.md -> matched index -> docs; tests from docs/testing/INDEX.md.
```

## 常见 blocker

- 用户没有提供技术栈/测试框架，仓库也没有 manifest；
- 仓库已有大型 `AGENTS.md` 无法安全自动合并；
- 没有可运行测试环境的数据库/浏览器；
- 选择器没有 native affected 支持且映射不完整；
- 未安装依赖且未获授权。

**这些情况不要把初始化说成“全部完成”。** 写清已完成的最小部分和未完成项，让用户决定下一步。
