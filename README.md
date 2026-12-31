# 开发测试交付标准（dev-test-delivery-standard）

一套跨项目可复用的 **开发 → 测试 → 交付** 硬门槛，源于多次「本地跑通、别人下载 ZIP 却用不了」的真实事故复盘。

> 核心铁律：**在本地跑通只证明代码能跑；只有在干净 clone 里按陌生人路径跑通，才证明项目能交付。**

## 安装（用户级，所有项目可用）

推荐用自带安装脚本（支持 WorkBuddy / Claude Code / Codex，见下方「支持的 Agent」）：

```bash
python scripts/install_standard.py            # 自动识别已安装 Agent 并安装
python scripts/install_standard.py --dry-run  # 先预览
```

手动安装到 WorkBuddy 也可直接复制：

```bash
# macOS / Linux
mkdir -p ~/.workbuddy-ai/skills
cp -r dev-test-delivery-standard ~/.workbuddy-ai/skills/

# Windows（PowerShell）
New-Item -ItemType Directory -Force "$env:USERPROFILE\.workbuddy-ai\skills" | Out-Null
Copy-Item -Recurse dev-test-delivery-standard "$env:USERPROFILE\.workbuddy-ai\skills\"
```

安装后，新建项目、修 bug、发布到 Git、编写安装手册时会自动触发；也可直接说「按开发测试交付标准验收」。

## 五条红线

1. **干净 clone 是独立验收门槛**：只从 Git 已提交内容导出到全新目录，绝不复制工作区文件；安装依赖并按 README 从零跑完整链路。
2. **三态分明，失败拒写**：「未检测 / 检测失败 / 确实 0 条」必须区分，失败绝不降级为空结果参与写决策。
3. **模板即契约**：模板零真实凭据与业务 ID；占位符惰性替换并同步刷新所有派生字段，禁止固化为有效值。
4. **默认即能跑、幂等安全**：自带可用默认目录与示例；外部路径自动探测；预览零联网零写文件；写操作互斥且防重复提交。
5. **等待就绪信号 + 诚实标注验证边界**：外部站点/异步 UI 等真实就绪信号，首次点击后绝不盲目二次点击；无法真实验证时用 stub 验证状态机并如实说明。

## 内容与用法

| 路径 | 用途 |
|---|---|
| `SKILL.md` | 触发条件、五条红线、六阶段交付流程 |
| `references/five-failure-families.md` | 五类高频翻车根因、真实案例与通用防线 |
| `references/clean-clone-gate.md` | 干净 clone 验收 SOP、三态/零联网/就绪信号/脱敏细则 |
| `assets/spec-template.md` | `spec.md` 缺陷登记与验收矩阵模板 |
| `scripts/clean_clone_audit.py` | 确定性门禁脚本（Python 3 标准库，纯 ASCII 源码） |

### 门禁脚本

```bash
python scripts/clean_clone_audit.py --self-test

python scripts/clean_clone_audit.py \
  --repo "<项目目录>" --out "<临时空目录>" \
  --cmd "npm ci" --cmd "node xxx.test.mjs" \
  --strict --report "<验收报告.json>"
```

- 只导出 `git archive HEAD` / `git ls-files` 跟踪文件，从源头杜绝本机暗依赖。
- 静态检查：个人绝对路径、凭据/会话文件、敏感值、模板全 0 或疑似真实长 ID、源码非 ASCII。
- 在干净导出目录顺序执行 `--cmd`，任一失败退出码 `2`；`--allow-pattern` 可放行系统浏览器标准路径等已知白名单，行内 `# NOQA_ABS_PATH` 可标注刻意构造的合成夹具路径。

## 支持的 Agent

同一套标准、同一份 `SKILL.md` 与门禁脚本，可安装到以下任意或全部 Agent：

| Agent | 安装位置 | 触发方式 |
|---|---|---|
| WorkBuddy | `~/.workbuddy-ai/skills/dev-test-delivery-standard/`（或 `~/.workbuddy/skills/`） | 自动按 SKILL.md 描述触发 |
| Claude Code | `~/.claude/skills/dev-test-delivery-standard/` | 自动按 SKILL.md 描述触发；`~/.claude/CLAUDE.md` 追加一行指针 |
| Codex | `~/.codex/dev-test-delivery-standard/` | `~/.codex/AGENTS.md` 追加一行指针（合并，不覆盖） |

一键安装（自动识别已安装的 Agent，指针文件只追加不覆盖）：

```bash
python scripts/install_standard.py                 # 安装到全部已识别 Agent
python scripts/install_standard.py --agent codex   # 只装 Codex
python scripts/install_standard.py --dry-run       # 预览
```

也可以只把本仓库 clone 到上述任一目录，手动在对应全局说明文件中加一行引用。
