# 实际使用与排查

## 选择合适的工具

优先使用已有的结构化接口。需要现场看图表或定位页面时，可以让 Agent 选用本工具。支持 MCP 不代表每次都会自动选中。你可以把下面这段放入自己信任的 Agent 工作说明中。

> 若任务确需查看 Mac 界面，先确认我已授权将这一步交给 Skydive。只传必要的非敏感只读指令。调用 skydive_status 检查空闲状态，随后按需调用 skydive_run。本人负责确认弹窗，Agent 不得代点确认或回填结果。pending 时用 skydive_result 等原编号。没有可核验结果时说明原因，不能盲目重发。

普通界面观察的示例参数如下。只有获得本次用户授权后才能使用。

```json
{
  "scope": "task:public-help",
  "field": "ui",
  "task": "只看当前已打开的公开帮助页，返回主标题。不要跳转、登录或填写表单。无法判断时返回 UNKNOWN。",
  "origin": "requested",
  "authorized": true
}
```

`origin` 可取 `requested`（用户点名）、`auto`（Agent 自主选用）或 `verification`（验收）。这是统计标签，不证明是谁操作。任务号仅用于关联。通用任务限单行 1200 字符，结果最长 500 字符。

## 遇到问题时

| 状态 | 下一步 |
| --- | --- |
| `accessibility_required` / `post_access_required` | 去「系统设置 → 隐私与安全性 → 辅助功能」检查**实际启动 MCP 的宿主**。只给信任的应用授权，必要时重新打开客户端。终端能用不代表其他客户端能用 |
| `app_not_found` / `not_running` | 检查路径、启动应用并确认已登录 |
| `launcher_hidden` / `focus_unavailable` | 打开 Launcher 的文字输入框，保持屏幕解锁并让出前台。先确认旧任务未提交 |
| `unexpected_app` | 检查应用来源、签名、路径和是否重复运行。不要关掉签名校验 |
| `index_unavailable` | 确认 Skydive 本身能正常工作且任务索引已建立。索引不可读或版本不兼容时停止 |
| `busy` / `draft_present` | 让当前任务完成，自己处理已有草稿 |
| `not_authorized` | 本人取消、确认超时或助手不可用，未发送。系统确认窗等待约 50 秒 |
| `pending` | 用同一个 tag 调用 skydive_result，可能仍在等确认。回传小窗约 180 秒后关闭 |
| `unconfirmed` / `timeout` / `worker_error` / `draft_unconfirmed` | 到 Skydive 核对编号、草稿和执行状态。不确定时不要再发 |
| `unknown` / `expired` / `unavailable` | 编号已消费、已过期、来源不同或无法读图。不要以猜测值继续 |

## 本机数据

- 仅通过本机 stdio 交换 JSON。任务文字经过本地进程传给 Skydive，结果会交给调用方。不要提交任何不允许两方看到的内容。
- 以只读方式检查 `~/Library/Application Support/com.openai.sky.dive/Tasks/` 下的本机 SQLite 任务记录，判断空闲和匹配情况。此项依赖具体版本，未使用官方扩展接口。
- `~/.local/state/skydive-handoff-mcp/` 保存事件时间、任务号、来源和状态，日志不含任务正文。临时结果文件**含回传值**，成功取回后移除，正常运行的后台助手会在结束约四分钟后清理剩余结果。异常退出可能留下文件。系统临时目录还有只含字段名的校验文件。宿主和 Skydive 有各自的历史记录。
- 在项目目录运行 `python3 scripts/usage.py --since 2026-01-01` 按现有任务记录统计，也可以用 `--tag` 查单个编号。接单数不等于成功回传数，已删除的记录也不会被统计。

## 更新、卸载与开发

更新代码后重新安装并重新生成配置，版本目录由源码摘要决定。卸载时在客户端移除 `skydive_handoff` 并重新加载，确认没有活动任务后，可在 Finder 的「前往文件夹」中移除前述安装和状态目录。若专为它授权，可按需在系统设置中撤回。不要删除 Skydive 自己的任务库。

```sh
python3 -m unittest discover -s tests -v
python3 setup.py build
```

测试使用模拟输入、临时数据库和替身程序，覆盖确认拒绝、任务关联、草稿保护和跨进程回传。构建命令把本地助手写入 `.build/`。原型在 Mac 上跑过真实桌面任务。公开版的自动检查不包含真实点击、模型调用或跨版本兼容性验证。
