# Agent 接手与维护指南

适用：CORD Display System 全仓库。更新时间：2026-11-02。

## 1. 接手顺序

1. 阅读 [README.md](README.md)，了解启动、配置、备份、接口与测试方式。
2. 检查 `git status --short`，区分既有未提交改动与本次修改。不要重置、清理或覆盖用户/上一轮 agent 的改动。
3. 阅读 [DISPLAY_REQUIREMENTS.md](docs/DISPLAY_REQUIREMENTS.md) 的总原则和第 10 节当前统一配置规则。
4. 阅读 [DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) 第 3A 节及末尾 R10 记录、[CHANGELOG.md](CHANGELOG.md) 最新记录和 [PLATFORM_SUPPORT.md](docs/PLATFORM_SUPPORT.md)。
5. 按任务读取当前真实源码和测试，再制定最小修改范围。需求文档代表约束，源码代表现状；不一致时明确区分缺陷、历史规划与最新决定，不猜测。

[R9_MIDROLL_INSERT_DESIGN.md](docs/R9_MIDROLL_INSERT_DESIGN.md) 是历史设计基线，不是重新搭建独立素材库的授权。历史排期的风险、时段、每日次数、发布状态等描述并非全部已实现。

## 2. 必须保持的产品规则

- Windows/macOS 共用前端、API、状态、配置、数据库模型和调度核心。平台差异只放在 `app/sources/`、工具安装及启动层，不复制出两个长期分叉产品。
- 显示场景只有 `now_playing`、`promotion`、`store_event`、`ambient`；`artist_notice` 只是右侧内容块，不恢复独立演出场景。
- 活动/推荐使用 `display_items` 一个库。中段和曲末共用素材、启用、有效期及每条 `display_seconds`，新建默认 20 秒，不新增第二份停留配置。
- `insert_media` 模块/表仅为旧数据兼容，旧 API 返回 410。禁止恢复镜像写入、独立中段后台或双库调度。
- 16:9 含约 3% 相对容差的素材中段跳过，曲末仍可显示；未知尺寸、纯文字只参与曲末。统一库的实际比例规则与常态视觉白名单是两回事。
- 编辑内容保持当前播放快照和截止时间，下一轮使用新配置；停用/删除当前记录立即结束其展示。
- 中段服务端触发，一曲一次、跨曲按绝对时长继续，右侧跟随最新曲目；无可靠进度安全跳过，不估算伪造精确位置。
- 曲末与中段是两个独立计时器，但曲末全屏真正开始时必须取消中段。保留取消、关闭及代次校验，防止旧回调结束新一轮。
- 音乐人演出只按启用和规范化艺人/别名匹配，日期用于展示，不用有效期或优先级。用户人工保持每位艺人只有一条启用记录，异常重复按最近编辑兜底。
- 常态左侧定宽背景板、六档尺寸；画廊边框仅用于非 fill 的专辑封面，不作用于自定义素材或中段素材。
- 门店宣传是手动常驻，不参与活动/推荐自动候选。任何预览都影响正式连接的显示页，结束后需恢复自动。

## 3. 修改定位

| 任务 | 先读实现 | 重点回归 |
|---|---|---|
| 配置字段/状态协议 | [state_store.py](app/state_store.py)、[admin.js](frontend/assets/admin.js) | [test_server.py](tests/test_server.py)、[test_unified_content.py](tests/test_unified_content.py) |
| 内容 CRUD/迁移 | [display_items.py](app/display_items.py)、[server.py](app/server.py) | [test_display_items.py](tests/test_display_items.py)、[test_unified_content.py](tests/test_unified_content.py) |
| 插播调度/生命周期 | [state_store.py](app/state_store.py) | [test_scheduler.py](tests/test_scheduler.py)、[test_midinsert_state_machine.py](tests/test_midinsert_state_machine.py) |
| 进度可信度 | [position_reliability.py](app/position_reliability.py)、[sources/](app/sources/) | [test_position_reliability.py](tests/test_position_reliability.py)、[test_sources.py](tests/test_sources.py) |
| 演出匹配 | [artist_events.py](app/artist_events.py)、[state_store.py](app/state_store.py) | [test_artist_events.py](tests/test_artist_events.py) |
| 素材尺寸/横版过滤 | [media_metadata.py](app/media_metadata.py)、[display_items.py](app/display_items.py) | [test_unified_content.py](tests/test_unified_content.py) |
| 页面视觉/视频 | [display.js](frontend/assets/display.js)、[display.css](frontend/assets/display.css)、[display.html](frontend/display.html) | Node 模块测试与隔离浏览器验收 |
| 取色/全屏适配 | [color-fill.js](frontend/assets/color-fill.js)、[fullscreen-fit.js](frontend/assets/fullscreen-fit.js) | [color_fill.test.js](tests/color_fill.test.js)、[fullscreen_fit.test.js](tests/fullscreen_fit.test.js) |

新增配置须同步字段白名单、默认值、校验、JSON 持久化、后台提交/回显、显示端与测试。新增接口须同步路由、错误响应、前端和文档。数据库升级必须有安全备份、事务、幂等标记和重复启动/旧数据测试；不要通过删除数据库或清空迁移标记“修复”升级。

## 4. 数据与测试安全

正式资源为 `data/runtime-config.json`、`data/cord-screen.db`、`media/`。服务启动即可建表/迁移，并保存数据源模式。`--source mock` 或改端口都不隔离数据，不能用它们保护门店数据。

单元测试使用临时资源。临时联调通过 `create_server` 显式传入独立的 `config_path`、`database_path`、`media_root`；当前 CLI 没有这三个参数，不要假设存在 `--data-dir` 等选项。

[browser_unified_content.mjs](tests/browser_unified_content.mjs) 会停用已有内容、更改配置、上传视频并新增记录，必须配合 README 中的隔离服务示例。它仅支持当前 Windows Edge 流程，HTTP 端口固定 10003、Edge 调试端口 9223，浏览器 profile/结果位于 `data/unified-preview/`。不要拿个人浏览器 profile 测试，也不要结束未知进程释放端口。

开发预览依赖 API/SSE，不能静态预览产品页面。使用环境分配的预览端口；当前为 10003。与可选浏览器测试冲突时先确认并停止自己启动的实例，不随意另选端口。单元测试自身临时 HTTP 端口不属于页面预览。

备份/搬迁先停服务，整体备份数据和素材，注意 SQLite WAL。自动 `pre-unified-v1.bak` 仅在特定旧表结构升级时生成，不替代手动备份。不要自动删除上传文件、备份、旧表或迁移标记。回滚要恢复相配代码和数据，不能只回滚代码。

提交前核对素材、`.bak`、嵌套测试输出等是否意外被跟踪；当前 `.gitignore` 不覆盖所有这些文件。不要执行笼统 `git add .`。

## 5. 实现边界与易错点

- Python 标准库 + 原生前端，无必须的 pip/npm 运行依赖。不要为了文档或小改动引入构建链/框架。
- `source_mode` 仅保存/展示，不热切换已创建的采集器；真正数据源由启动参数决定。
- mock 不自行推进位置，真实采集会覆盖模拟状态；模拟控制不控制实际播放器。
- 曲末用接近结尾+换曲/停止/重播推断，不是播放器专用结束事件；缺位置时的观察时长估算仅用于曲末。
- 小时预算/最小间隔目前只约束自动曲末全屏，不统计中段或手动预览；活动/推荐共用，不是每分类各一套。
- `update_track` 当前会把 position 钳制到 duration。排查脏时间线要查看源归一化和更新前数据，不能只凭 `/api/state` 快照证明原始 position 没有超限；通用可信度模块的边界测试仍须保留。
- 取色按素材地址等缓存，原地覆盖同 URL 不保证重新采样。视频上传成功不代表浏览器解码成功；文件头识别也不是转码或安全检测。
- 后台 LIVE 是 SSE 连通，不是播放器信息有效。无新采集结果可能保留上一条画面，需看系统状态和时间；页面没有跨刷新离线状态恢复保证。
- 没有后台认证/TLS，不向不可信网络暴露；只使用可信素材，尤其 SVG。
- Windows `WinError 32` 连接释放为历史修复项。如再出现，应关闭数据库连接、服务线程和计时器再清理，不能当作可忽略的固有失败。
- 2026-11-02 Python 3.14 回归虽 86 项通过，旧 `InsertMediaStore` 兼容/迁移测试仍报告未关闭 SQLite 连接 `ResourceWarning`，另有 HTTPError 清理警告。本轮仅文档交接，未修复；通过不代表没有资源释放隐患，不能称全库连接释放问题已彻底消除。

## 6. 验证与交付

至少运行 Python 全量 unittest、两项 Node 模块测试和改动 JS 的 `node --check`；命令见 README。记录真实执行结果与未执行项，不用历史通过数冒充本轮验证。

涉及视觉/视频/表单改动时补隔离浏览器检查。涉及采集时补对应平台实机验证；本机 Windows 测试和平台 source 的 mock 测试不能替代 macOS 实机证据。

每次开发、文档定稿、排期调整，都在 [CHANGELOG.md](CHANGELOG.md) 的 `[Unreleased]` 下倒序添加 `YYYY-MM-DD` 记录，分类用 Added/Changed/Fixed/Removed/Docs/Plan。批次实际开工写真实起始日，验收通过后才同步 [DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) 第 3A 节状态及结束日。

当前 R10 待用户操作确认；R6 门店屏视觉补验、开机启动/Kiosk/守护、断网重启恢复和营业长期观察未全部关闭。只更新本轮获得证据的项目，不擅自把这些待验收项改为完成。

最终交付说明本轮范围、验证结果和仍需关注的边界；保留既有修改，不自动提交 Git 或回滚未涉内容。README/需求/平台/排期文档只在确有影响时同步，避免制造重复规范。
