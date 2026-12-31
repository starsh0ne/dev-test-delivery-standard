---
name: dev-test-delivery-standard
display_name: "开发测试交付标准"
description: "Reusable end-to-end standard for developing, testing, and delivering any software project so that a stranger cloning from Git can run it from scratch. MUST be loaded when building a new project, fixing bugs for a public/shared repository, preparing a release, pushing to Git, or writing an installation manual. Enforces clean-clone acceptance, spec-first defect fixes, template-as-contract, three-state online detection, preview zero-network, external readiness signals, no blind double-click, sanitization, and honest verification boundaries. Triggers on 开发测试交付标准, 干净 clone 验收, 陌生人可运行, 发布前自检, 交付门禁, 模板即契约, 三态分明, 本地能跑别人不能用, 下载 ZIP 报错, 发布到 Git 前检查."
agent_created: true
---

# 开发测试交付标准

## 用途

把「本地跑通」升级为「干净 clone 里陌生人照文档从零跑通」。适用于任何要交付给别人、推送到 Git、打包分发或跨电脑继续开发的项目（网站、CLI、面板工具、脚本、小程序等）。

> 一句话铁律：**在本地跑通只证明代码能跑；只有在干净 clone 里按陌生人路径跑通，才证明项目能交付。**

## 何时触发

- 新建项目、脚手架，或第一次对外发布 / 推送 Git / 打 tag。
- 修复别人反馈的「下载后不能用」「换台电脑就报错」「照文档走卡住」。
- 编写 `README` / 使用手册 / 配置模板，或调整 `.gitignore`。
- 同一问题连续修到第 2 次仍未根治时（立即停下来按本标准的 spec 流程重来，不要第 3 次打补丁）。

## 五条不可妥协的红线

1. **干净 clone 是独立验收门槛**：每次交付前，只从 Git 已提交内容导出到全新目录（绝不复制工作区文件、绝不沿用本机 `config.json` / `report.json` / `session.json` / `node_modules`），安装依赖并严格按 README 从零跑完整链路。用 `scripts/clean_clone_audit.py` 做静态门禁与命令验收。
2. **三态分明，失败拒写**：「未检测 / 检测失败 / 确实 0 条」必须区分。网络、HTTP、非 JSON、业务错误码一律返回明确失败，**绝不降级为空结果**参与「从 0 开始」决策；失败时禁止一切写操作（提交、发布、删除、覆盖）。
3. **模板即契约**：仓库中的 `*.example` / `*.template` 零真实凭据、零真实业务 ID、零真实书名/账号；占位符只在拿到真实值后**惰性替换**，并同步刷新所有派生字段（URL、端点、路由），禁止把全 0 / 占位 ID 提前固化进派生配置。
4. **默认即能跑、幂等安全**：随仓库提供真实可用的默认目录与示例数据；外部程序（浏览器、CLI、驱动）路径自动探测而非写死；预览 / `--dry-run` 零联网、零写进度文件；写操作有并发互斥与防重复提交。
5. **对齐外部现实与验证边界**：对接外部站点或异步 UI 时，等待就绪信号（按钮可点、弹窗消失、请求返回、状态字段变化），不用固定延时盲等；**首次点击后绝不盲目二次点击**；无法在真实外部平台验证时，用本地 stub 验证状态机并如实标注「未做真实平台提交」。

## 六阶段交付流程

| 阶段 | 动作 | 门禁 |
|---|---|---|
| 1. 定规格 | 多人协作 / 多缺陷修复时先写 `spec.md`（见 `assets/spec-template.md`）：登记症状、根因、修复方案、验收标准 | 每条缺陷有「干净环境可复现」的验收项 |
| 2. 修数据与安全 | 先修缓存/指纹、失败拒写、脱敏、占位符惰性替换，再修 UI 细节 | 预览零联网；失败状态拒绝 confirm；模板零真实值 |
| 3. 补真实交互反馈 | 登录态秒回与可取消、绝对路径自动解析或明确报错、异步就绪信号、平台协议差异（成功码、模式、弹窗） | 每条修复配一条回归用例或静态守卫 |
| 4. 写文档 | README 必须从「克隆 → 安装 → 首次配置 → 完整操作 → 自检 → 排障」独立成篇，示例字段名与真实输出一致 | 陌生人无需阅读源码或历史日志 |
| 5. 干净 clone 验收 | `python "<skill-dir>/scripts/clean_clone_audit.py" --repo <repo> --out <fresh-dir> --cmd "npm ci" --cmd "node xxx.test.mjs" ...` | 静态门禁 0 FAIL，所有命令 PASS |
| 6. 发布前扫描 | 脱敏扫描（模板、测试、文档、暂存区）+ 标签/远端一致性核验 + 如实说明验证边界 | 真实 ID/凭据命中数 == 0 |

## 快速命令

```bash
# 干净 clone 静态门禁 + 命令验收（--out 必须为不存在或空目录）
python "<skill-dir>/scripts/clean_clone_audit.py" --repo "<项目目录>" --out "<临时空目录>" \
  --cmd "npm ci" --cmd "node server.test.mjs" --cmd "node preflight.mjs" \
  --report "<报告.json>" --strict

# 仅做静态审计（不跑命令）
python "<skill-dir>/scripts/clean_clone_audit.py" --repo "<项目目录>" --out "<临时空目录>"

# 自检脚本本身
python "<skill-dir>/scripts/clean_clone_audit.py" --self-test
```

脚本纯 Python 3 标准库、源码纯 ASCII，退出码 `0`=通过、`2`=门禁失败。它会拒绝从工作区直接拷贝，只导出 `git archive HEAD`（或 `git ls-files` 跟踪文件），从根本上杜绝「本地暗依赖」蒙混过关。

## 参考资源

| 路径 | 用途 |
|---|---|
| `references/five-failure-families.md` | 五类高频翻车根因、真实案例复盘与通用防线 |
| `references/clean-clone-gate.md` | 干净 clone 验收 SOP、三态/零联网/就绪信号/脱敏细则 |
| `assets/spec-template.md` | `spec.md` 缺陷登记与验收矩阵模板 |
| `scripts/clean_clone_audit.py` | 确定性静态门禁与干净环境命令验收脚本 |

## 跨 Agent 支持

本标准不绑定单一平台，可安装到 WorkBuddy、Claude Code、Codex：

```bash
python "<skill-dir>/scripts/install_standard.py"            # 安装到全部已识别 Agent
python "<skill-dir>/scripts/install_standard.py" --dry-run  # 预览变更
```

- WorkBuddy：`~/.workbuddy-ai/skills/dev-test-delivery-standard/`
- Claude Code：`~/.claude/skills/dev-test-delivery-standard/` + `~/.claude/CLAUDE.md` 指针
- Codex：`~/.codex/dev-test-delivery-standard/` + `~/.codex/AGENTS.md` 指针

指针文件只追加、不覆盖用户已有内容；`--agent <workbuddy|claude|codex|all>` 可指定目标。
