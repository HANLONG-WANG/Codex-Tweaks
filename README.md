# Codex Tweaks

Codex Tweaks `0.1.0` 是一个 Hook-only 生命周期探针。它把 Codex 当前支持的 11 个事件交给同一个 Python dispatcher，写入本地、默认脱敏的 JSONL，然后严格返回该事件允许的 no-op 协议。

v0.1 只观察：不会阻止 Prompt 或工具，不会改写参数，不会自动审批，不会要求主代理或子代理续跑，也不会访问网络、读取 transcript 或运行额外子进程。

## 支持事件

`SessionStart`、`SessionEnd`、`UserPromptSubmit`、`PreToolUse`、`PermissionRequest`、`PostToolUse`、`PreCompact`、`PostCompact`、`SubagentStart`、`SubagentStop`、`Stop`。

所有事件只注册一个 command handler：`bin/codex-tweaks`。处理顺序固定为：

```text
handler → collector → policy → context_provider → tool_rewriter → approval → continuation → output_resolver
```

`Stop` 和 `SubagentStop` 默认输出精确的 `{}\n`；其他事件与未知事件默认不输出任何 stdout 字节。诊断信息只写文件，不进入 stdout 或 stderr。

## 要求

- macOS 或 Linux（Windows 核心代码兼容，但 v0.1 没有原生 launcher）
- Python 3.10+
- 无运行时第三方依赖，不需要 `pip install`
- 支持插件和 Hooks 的 Codex surface；Codex CLI 是首要环境

## 安装

### 路径 A：使用内置 plugin creator 接入个人 marketplace

把本仓库作为现有插件目录交给 Codex 的 `$plugin-creator`，要求它只做 personal marketplace wiring，不重构仓库。推荐提示：

```text
Use $plugin-creator to wire this existing codex-tweaks folder into my personal marketplace. Do not scaffold over or refactor the existing plugin files.
```

个人 marketplace 默认是 `~/.agents/plugins/marketplace.json`，其插件 source 应指向 `./plugins/codex-tweaks`。因此可先把本目录放到 `~/plugins/codex-tweaks`，再让 plugin creator 创建或更新条目。

### 路径 B：仓库 marketplace

建立以下布局，并把 [examples/marketplace.json](examples/marketplace.json) 复制为 marketplace 文件：

```text
repo-root/
├── .agents/plugins/marketplace.json
└── plugins/codex-tweaks/
```

然后执行：

```sh
codex plugin marketplace add /absolute/path/to/repo-root
codex plugin add codex-tweaks@codex-tweaks-local
```

也可以在该布局中运行：

```sh
plugins/codex-tweaks/scripts/install-local.sh /absolute/path/to/repo-root
```

安装后在支持插件的 Codex surface 中刷新或重启，启用插件并新建 session。打开 `/hooks`，检查完整 command 定义并显式信任。Codex 按 Hook 定义哈希记录信任；`hooks.json` 或相关命令改变后必须重新审查并信任。

## 配置和日志

Codex 安装插件时提供 `PLUGIN_ROOT` 和可写的 `PLUGIN_DATA`。不在 Codex 中测试时，数据回退到 `$XDG_STATE_HOME/codex-tweaks` 或 `~/.local/state/codex-tweaks`。

```text
PLUGIN_DATA/
├── config.json
├── logs/YYYY-MM-DD/
│   ├── events.jsonl
│   ├── errors.jsonl
│   └── raw-events.jsonl   # 仅显式开启后出现
├── spool/
├── state/sessions/
└── VERSION
```

覆盖配置只从 `${PLUGIN_DATA}/config.json` 读取；不会读取 session `cwd` 或项目目录配置。可从 [examples/user-config.json](examples/user-config.json) 开始。无效 JSON 或错误类型会回退到有效默认值；未知字段被保留并记录 warning；非 `observe` 模式、行为 feature 和不安全 safety 开关会被 v0.1 强制恢复为安全值。

默认事件日志递归脱敏敏感键、Bearer token、常见 API key、高熵 token、URL secret query 和 `*_TOKEN`/`*_SECRET`/`*_PASSWORD`，限制字符串、递归深度和单条事件大小。日志按 UTC 日期轮转，默认保留 14 天。并发写入使用 100ms 跨进程锁；锁失败时完整记录原子写入 `spool/`，后续 invocation 每次最多回收 10 条。

### 开启 raw capture

将以下内容写入 `${PLUGIN_DATA}/config.json`：

```json
{
  "logging": {
    "capture_raw": true
  }
}
```

警告：`raw-events.jsonl` 可能包含完整 Prompt、命令、文件内容、工具输出、cookie、token 和其他秘密。raw 仍受字符串与总字节上限约束，但不会执行内容脱敏。只应短期启用，并把 `PLUGIN_DATA` 当作敏感数据目录保护。raw 内容不会复制到错误日志、普通事件日志或 stdout。

v0.1 的 `transcript_path` 只作为输入字段观察；插件不读取、复制或解析 transcript。

## 测试与协议验证

运行完整测试：

```sh
python3 -m unittest discover -v
# 或
./scripts/run-tests.sh
python3 scripts/validate-version.py
```

测试包括 11 个真实 launcher fixture、未知与 malformed 输入、Directive 优先级、脱敏、配置回退、精确 stdout、raw 默认关闭，以及 50 个并发 Hook 进程的 JSONL 完整性。

运行本地 smoke test：

```sh
./scripts/smoke-test.sh
```

直接验证 Stop 协议时，stdout 必须只有一行 `{}`；日志或 traceback 出现在 stdout/stderr 都是缺陷：

```sh
printf '%s' '{"session_id":"test","transcript_path":null,"cwd":"/tmp","hook_event_name":"Stop","stop_hook_active":false,"last_assistant_message":"done"}' \
  | PLUGIN_ROOT="$PWD" PLUGIN_DATA="$(mktemp -d)" ./bin/codex-tweaks
```

## 手工验收

安装、启用并信任后，可尝试：

- 新建 session：`SessionStart`
- 提交 Prompt：`UserPromptSubmit`
- 执行 `pwd` 或 `ls`：`PreToolUse` / `PostToolUse`
- 触发需要批准的本地命令：`PermissionRequest`
- 手动 compact：`PreCompact` / `PostCompact` / `SessionStart(source=compact)`
- 启动并结束子代理：`SubagentStart` / `SubagentStop`
- 正常结束回合：`Stop`
- 关闭、归档或删除主 session：`SessionEnd`

并非每个 Codex surface 都能稳定触发所有事件，尤其是权限与 session 结束路径；无法手工触发时以 `tests/fixtures/` 的真实 subprocess 集成测试为准。

## 已知限制

- Hosted tools 可能不经过本地 `PreToolUse` / `PostToolUse`；Hook 是 guardrail，不是完整安全边界。
- unified exec 的 `write_stdin` 是已有调用的传输层，不会再次触发 `PreToolUse`。
- transcript 格式不是稳定 Hook 接口，v0.1 不读取它。
- `PostToolUse` 发生在工具运行之后，不能撤销已经发生的副作用。
- 多个匹配 Hook 可被 Codex 并发启动；本插件只注册一个 handler，并在单次进程内按确定顺序串行处理。
- Windows launcher 和打包单文件可执行程序不在 v0.1 验收范围。

## 故障排查

- Hook 未运行：确认插件已安装并启用，`[features].hooks` 没有关闭，且当前 surface 支持 Hooks。
- Hook 未信任：打开 `/hooks`，审查并信任当前哈希；定义改变后重新信任。
- 找不到解释器：确认 `python3 --version` 为 3.10 或更高。
- launcher 无法执行：运行 `chmod +x bin/codex-tweaks scripts/*.sh`。
- 没有日志：确认 `PLUGIN_DATA` 可写、`logging.enabled` 为 `true`，检查同日 `errors.jsonl` 和 `spool/`。
- 配置无效：先移走 `${PLUGIN_DATA}/config.json` 验证默认行为，再检查 UTF-8 JSON、字段类型和 `errors.jsonl`/事件 warning。
- 没有 tool Hook：确认工具属于本地 hook coverage；Hosted tools 和部分专用路径可能绕过本地工具 Hook。

## 后续扩展点

- Prompt/工具策略：`processors/policy.py`
- 项目上下文或记忆：`processors/context_provider.py`
- Bash、MCP 或 function 参数改写：`processors/tool_rewriter.py`
- 权限允许/拒绝：`processors/approval.py`
- Stop/SubagentStop 质量门禁：`processors/continuation.py`
- 审计与统计：`processors/collector.py`、`event_log.py`
- 新事件：`contracts.py`、`dispatcher.py`、handler、fixture 和 `output_resolver.py`

后续功能必须默认关闭，只能通过 `${PLUGIN_DATA}/config.json` 显式启用，并继续由 output resolver 生成事件允许的协议字段。
