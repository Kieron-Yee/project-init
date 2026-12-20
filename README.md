# project-init

An Agent Skill that turns a repository into a long-lived, agent-ready workspace: **short instruction map, routed documentation, tests that run the complete affected closure, and a safe fallback to the full suite.**

这是一个**安装器型** Skill：每次新建或接入项目时运行一次，把后续开发要遵守的文档路由和测试规则写入仓库。之后日常开发读取仓库内的 `AGENTS.md`、`docs/index.md` 和测试索引，不需要再次调用本 Skill。

## What it sets up

- `AGENTS.md` — ~100-line map plus the required pre/post-development workflow
- `docs/index.md` — task router: what to read, where, and what must be updated
- `docs/requirements/INDEX.md` and `docs/architecture/INDEX.md` — domain maps to specs, code and ADRs
- `docs/testing/INDEX.md` and `docs/testing/strategy.md` — test domains, standard commands and fallback policy
- `docs/adr/INDEX.md` + templates for ADRs and requirements
- optional `scripts/test_affected.py` and `tests/test-map.json` for repositories without a native affected-test graph
- a PR template for docs/test impact

The generated tests policy is: **run the complete affected closure, not necessarily the whole suite — and fall back to the full suite whenever impact is unknown or high-risk.** Full tests still run in CI and before release.

See [SKILL.md](SKILL.md) for the agent workflow and [references/](references/) for the full design.

## Install

For a single project, install into `~/.dsh/skills/project-init` so it is available to every new project:

```bash
mkdir -p ~/.dsh/skills
git clone https://github.com/Kieron-Yee/project-init.git ~/.dsh/skills/project-init
```

Or use the open Agent Skills CLI for a user-wide install in supported clients:

```bash
npx skills add Kieron-Yee/project-init -g
```

Some agents scan `~/.agents/skills/`; you can place or symlink the folder there as well. Do not install the initializer only inside one project — it would not be available when you start the next one.

Requires Python 3.9+ for the helper scripts (standard library only); Git is required for the optional affected-test helper.

## Use

In a new or existing repository, ask your agent:

> 用 project-init 初始化和改造这个项目。

The Skill will:

1. inspect the repository read-only (stack, existing instructions, docs, tests, CI);
2. ask only blocking questions, then state what it will create/merge/skip;
3. create or merge the docs routing layer and the testing layer;
4. add PR/testing guardrails and fill only confirmed commands — unknowns stay `TODO`;
5. run `scripts/verify_init.py` and report what was actually verified.

Typical follow-up on later tasks:

```text
AGENTS.md → docs/index.md → matching domain index → 2–4 relevant docs
          → docs/testing/INDEX.md → affected test closure
          → update code, tests and the impacted docs
```

## What is in this repository

```text
project-init/
├── SKILL.md
├── references/
│   ├── doc-routing.md
│   ├── test-routing.md
│   ├── stack-adapters.md
│   └── verification.md
├── assets/                     # templates copied into the target repo
│   ├── AGENTS.md.tmpl
│   ├── docs-index.md.tmpl
│   ├── requirements-index.md.tmpl
│   ├── architecture-index.md.tmpl
│   ├── testing-index.md.tmpl
│   ├── testing-strategy.md.tmpl
│   ├── adr-index.md.tmpl
│   ├── adr-template.md
│   ├── requirement-template.md
│   ├── pull-request-template.md
│   ├── test-map.json.tmpl
│   └── scripts/test_affected.py
├── scripts/
│   ├── inspect_repo.py         # read-only repository inventory
│   └── verify_init.py          # validate generated structure and links
└── tests/                      # unit tests for this Skill's scripts
```

## Helper scripts

```bash
# read-only inventory (safe to run at any time)
python3 scripts/inspect_repo.py --root . --json

# validate docs router/index files and links
python3 scripts/verify_init.py --root .

# only after the target repo has tests/test-map.json configured
python3 assets/scripts/test_affected.py --root <repo> --base origin/main --dry-run
```

`inspect_repo.py` never writes. `verify_init.py` validates structure, links and template placeholders; it does not run tests or prove that docs are factually current.

## Design choices

- **One bootstrapper, many persistent artifacts.** Skills are loaded on demand; the future behavior lives in the repository.
- **Map, not manual.** Keep `AGENTS.md` short and put detail behind routed docs.
- **Progressive disclosure.** A task opens two short indexes and only the matching docs, never all of `docs/`.
- **Safe merging.** Existing files are preserved; managed blocks make re-runs idempotent. No overwriting, no invented commands.
- **Conservative test selection.** Missing mapping, shared code, dependency/test-config/schema changes → full suite. The generic script is an explicit approximation, not a claimed dependency graph.
- **Verification over assertion.** Skills check for unresolved placeholders and broken links, and record what was and wasn't actually run.

## Limitations

- The Skill cannot make a future agent obey rules by itself; it persists rules in auto-loaded files and repository checks. Real enforcement needs linters, tests, permissions, hooks or CI.
- The generic `test_affected.py` maps globs; it does not compute transitive dependencies. Prefer Nx / Bazel / Pants or a project's native affected tooling when available.
- It does not install test frameworks or add dependencies without explicit approval. A repository with no test setup gets a blocker, not a fake green check.
- There is no universal definition of "affected": the map and fallback must be reviewed for the project's architecture.

## Credits

Inspired by and building on ideas from these public Skill projects:

- [miniidealab/openlogos — project-init](https://github.com/miniidealab/openlogos/blob/master/skills/project-init/SKILL.md)
- [AI-Builder-Club/skills — setup-codebase-harness](https://github.com/AI-Builder-Club/skills/blob/main/skills/setup-codebase-harness/SKILL.md)
- [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills)

Format follows the open [Agent Skills specification](https://agentskills.io/specification). See [LICENSE](LICENSE) (MIT).
