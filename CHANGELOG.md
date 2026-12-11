# Changelog

本文件记录 Cord-Display-System 的开发变更。每次开发（含代码改动、文档定稿、排期调整）都应在此追加一条记录。

维护约定：
- 格式参考 [Keep a Changelog](https://keepachangelog.com/)，日期用 `YYYY-MM-DD`。
- 变更归类：`Added` 新增 / `Changed` 变更 / `Fixed` 修复 / `Removed` 删除 / `Docs` 文档 / `Plan` 排期。
- 新记录追加在最上方（倒序），最新的在最前。
- 每完成一个开发批次（R5–R9）验收后，必须在此记一条，并同步更新 DEVELOPMENT_PLAN 排期单的状态与日期。

---

## [Unreleased]

### Changed — 2026-12-11
- 放大常态播放页页眉的 CORD Logo，常规版和圣诞版使用同一尺寸。

### Added — 2026-12-11
- 配置台新增独立的「圣诞 Logo」开关。开启后，常态播放页在墨黑底显示浅卡其礼结版，在暖米卡其底显示砖红圣诞帽版。

### Removed — 2026-12-11
- 回退圣诞飘落、配置台开关及为该开关调整的插播清理条件。读取旧配置时忽略已移除的开关字段。

### Added — 2026-12-11
- 配置台增加独立的「围巾雪人」卡片，支持启用、出场位置、角色大小、间隔和卡片内试播。开启后雪人在常态播放页按间隔出场挥手。
- 常态播放页右栏页眉显示 CORD 品牌标志，墨黑底用浅卡其字标，暖米卡其底用砖红字标。

### Added — 2026-11-14
- 活动／推荐内容可逐条选择曲末全屏与左侧中段、仅曲末全屏或仅左侧中段；自动调度和预览按投放位置执行，旧内容沿用原有投放规则。

### Added — 2026-11-12
- Windows 启动脚本启用鼠标保活，服务运行期间每 5 分钟发送一次往返移动，停止服务时结束。
- Windows 启动脚本先核对同端口服务的身份，确认是 CORD 后停止旧进程并等待退出，再启动新实例。

### Removed — 2026-11-12
- 清理门店屏的尺寸、色彩和专辑视觉测试图片，以及用于试播的活动样图，移除本机内容库和预览配置中的对应引用。

### Changed — 2026-11-12
- 门店屏歌名按实际排版逐档缩字，最多两行，最低档仍溢出时显示省略号。艺人栏已完整列出的末尾合作署名从屏显标题省略。
- 演出命中时显示「近期演出 / ARTIST IN TOWN」双语眉题，并放大日期时间及场地城市两行。

### Docs — 2026-11-02
- 整体更新 README 为当前实现的使用与维护入口：补全双平台环境/启动、全量配置默认值与范围、素材及两种插播行为、演出长期生效、数据备份/迁移/回滚、API与代码导航、标准回归和常见问题；明确历史规划与待验收边界，不把 mock 或改端口误作数据隔离。
- 新增 AGENTS.md，集中说明后续 agent 阅读顺序、统一内容库与跨平台维护规则、源码/测试定位、正式数据保护、计时器及兼容易错点、日志/排期同步约定。README 提供可选 Edge 验收的完整临时配置/数据库/素材隔离示例；本轮仅修改文档，不变更产品配置、数据或验收状态。

### Changed — 2026-11-02
- R10整合活动／推荐统一内容库：图片/视频共用素材、启用、有效期和展示时长，新建默认20秒；中段按实际尺寸跳过16:9横版，未知尺寸保守跳过，删除独立中段后台和镜像写入；旧接口返回410，旧表保留但不调度。
- 演出表移除开始/停止提示日期及优先级；演出日期仅展示，启用记录长期参与艺人/别名匹配，历史过期记录不再自动隐藏。
- 编辑保持正在播放快照；停用/删除立即停止当前内容，两处下一次均读取同一配置。旧记录保留原时长，迁移前SQLite备份，来源明确且一致的镜像去重，差异记录保留提示，迁移事务且幂等。

### Added — 2026-11-02
- 推荐/活动全屏视频节点与类型接线，静音循环并在离开时暂停；统一后台活动/推荐标签、视频上传、真实尺寸自动识别、缩略预览与中段/全屏预览。
- 标准库图片/视频头尺寸读取；旧计时器回调代次校验，防止回切新画面。相关存储连接在事务结束后显式关闭，修复涉及存储的Windows测试文件锁。
- Python回归共86项通过，Node取色/全屏缩放与JS语法通过；隔离Edge实测真实WebM两处播放及暂停、横版过滤、表单默认时长及演出字段移除。正式数据库未写测试内容；R10待用户操作确认。

### Docs — 2026-11-02
- 同步README配置说明、DISPLAY_REQUIREMENTS v1.5、DEVELOPMENT_PLAN v2.1及R10排期；R9草案标识为历史基线并说明被替代部分。

### Added — 2026-09-08
- 完成 R9 左侧中段插播并经用户操作验收通过、正式关闭（结束日 09-08）。新增独立插播素材库 `insert_media`（app/insert_media.py：建表/CRUD/有效期筛选/半自动镜像，镜像默认禁用+source_item_id 溯源）；新增 position 可信度通用降级模块（app/position_reliability.py：跨平台判定 + [INSERT-SKIP] 结构化日志）；StateStore 新增中段插播状态机（midinsert_* 独立字段与 `_midinsert_timer`，进度触发、一曲一次、跨曲延续按绝对时长计时、与 R8 场景插播定时器隔离、close 清理）；新增配置项 `midinsert_enabled`(默认关)/`duration_min_seconds`(30)/`duration_max_seconds`(1800)含校验与 max≥min 联合校验；server.py 新增 /api/insert-media 的 GET/POST/PUT/DELETE 路由与全屏内容创建后自动镜像钩子；display.js renderVisual 增加插播素材覆盖渲染（复用 R6.1 定宽居中，右侧不受影响，插播素材不套画廊边框）；admin.html/admin.js 新增中段插播总开关、时长区间输入与「中段插播素材库」管理区（新建/启停/删除/来源标记）；admin.css 补列表样式。
- R9 新增 21 项单元测试（position 可信度 7 + insert_media store 5 + 状态机 9）全部通过；全量测试 65 项零 AssertionError（余 10 项 WinError 32 为既有测试清理缺陷）。用户在真实 windows-smtc 源下操作验收通过：轮播素材正确显示、脏数据曲目（如 position=0/duration 异常）正确打出 [INSERT-SKIP] 且不误触发。至此 R5–R9 主线全部完成。

### Added — 2026-09-07
- 完成 R6.1 左侧视觉增强代码与本机验收：左栏改为定宽背景板（`--visual-panel-width` 固定 40vw），素材按 `visual_size` 在板内居中缩放、右侧信息区宽度随之固定不再随档位变化；新增可选画廊边框 `visual_frame`(`none`/`light` 浅色卡纸/`dark` 深色相框)，仅 `album_cover` 且非 `fill` 档生效、自定义 image/video 不加、边框为装裱层不参与取色。同步改动 `state_store.py`(VISUAL_FRAMES 校验集+字段+默认+校验)、`display.js`(renderVisual 定宽与边框判定)、`display.css`(定宽变量+两套边框样式)、`admin.html`(画廊边框下拉+生效规则提示)、`admin.js`(读写)。44 项测试逻辑断言全过（余 WinError 32 为既有测试清理缺陷，非本次引入）；JS 语法检查通过；服务实测 `visual_frame` 默认 none、light/dark 接受、非法值返回 422。经用户在真实 windows-smtc 源下操作验收通过，R6.1 已完成（结束日 09-07）。
- R8 随机混播经用户操作验收通过，排期单状态由“待用户确认”改为已完成（结束日 09-07）。

### Changed — 2026-09-07
- 按用户反馈将画廊边框（light/dark）的 `border` 与内白 `padding` 由 `0.9vh` 缩小三分之一至 `0.6vh`，投影不变，仅 `display.css`。
- 进度条增加不可靠时长兜底（`display.js`）：QQ音乐 SMTC 对部分曲目（长曲/VIP/切歌瞬间）上报错误 `duration`，常表现为 `position` 超过 `duration`，原逻辑会被 clamp 成 100% 假装播完。现改为当 `position > duration + 2s` 判为脏时长，进度条退化为不满格（0）、待 SMTC 修正后自然恢复；正常曲目不受影响。此为对源头脏数据的显示侧加固，非算法 bug。
- 专辑图尺寸档位由四档扩为六档，新增 `mini`(≈30%) 与 `tiny`(≈42%) 两个更小档位，用于缓解 Windows SMTC / QQ音乐封面为低分辨率缩略图、放大后发虚的显示硬伤。同步改动 `state_store.py`(VISUAL_SIZES 校验集)、`display.js`(VISUAL_SIZE_HEIGHTS 映射)、`admin.html`(尺寸下拉选项)，并更新 DISPLAY_REQUIREMENTS.md 第 3.7 节与配置项表。

### Docs — 2026-09-07
- 新增 docs/R9_MIDROLL_INSERT_DESIGN.md：R9 左侧中段插播开工前设计基线。含能力定义与 R8 边界对照、position 可信度通用降级规则与 [INSERT-SKIP] 日志、服务端状态机时序（IDLE/ACTIVE + 跨曲延续 + 一曲一次 + 与 R8 定时器隔离）、insert_media 建表 DDL 与半自动镜像（默认禁用+source_item_id 溯源）、新增配置项 duration_min_seconds(30)/duration_max_seconds(1800)、前端渲染与 admin 交互、15 条验收用例矩阵、9 步实现顺序。经 2026-09-07 用户逐条拍板定稿。
- DISPLAY_REQUIREMENTS.md 新增 3.8 节「左侧视觉增强」：左栏改为定宽背景板 + 素材居中（右侧信息区宽度随之固定、不再随尺寸档变化）；新增可选画廊边框 `visual_frame`(`none`/`light` 浅色卡纸/`dark` 深色相框)，仅 `album_cover` 且非 `fill` 档生效、自定义图片/视频不加、边框不参与取色，admin 须写明生效规则提示。配置项表新增 `visual_frame`。

### Plan — 2026-09-07
- 新增 R6.1「左侧视觉增强」批次（左栏定宽 + 素材居中 + mini/tiny 档配套渲染 + 画廊边框），依赖 R6/R7，预计 1–2 天，可与 R9 并行或在其前插入；已写入 DEVELOPMENT_PLAN.md 第 3 节与排期单。

### Added — 2026-09-06
- 完成 R8 全屏场景代码与本机浏览器验收：状态协议升级至 1.3，新增独立 `store_event` 内容块与正式显示场景；promotion/store_event 进入同一随机候选池，避免连续重复并按优先级加权，仍遵守单条展示秒数、最小间隔和小时占比限制。
- 新增 `fullscreen-fit.js` 及单元测试：以素材/屏幕宽高比相对差值和 `fullscreen_fit_threshold` 决定 cover/contain，contain 复用 R7 Canvas 取色补边；Ambient 固定 contain，支持图片与 muted loop 视频，并在后台提供“保存并进入”和“退出并恢复自动”。
- 44 项 Python 回归、两个 Node 前端模块测试及 JS 语法检查通过。1920×1080 浏览器验收覆盖 16:9 cover、16:10 contain、9:16 store_event contain、16:9 Ambient 强制 contain；修复了初次测试发现的媒体固有尺寸撑高导致 16:10 底部裁切问题。四种画面均无页面溢出，Ambient 切入/退出成功，控制台无错误。R8 当前等待用户操作确认。
- 完成 R7 背景取色代码与本机浏览器验收：新增独立 `color-fill.js`，支持图片与视频首帧 Canvas 主色采样、analogous/contrast 纯函数变换、按素材缓存、明度冲突安全底与取色失败回退；`now_playing` 左侧补边已接入，并保留供 R8 全屏 contain 复用的接口。
- 新增 `tests/color_fill.test.js`。Node 取色测试和 39 项 Python 回归通过；临时 Chromium 完成暖色、冷色、花色双方案、卡其冲突、坏地址回退、缓存及视频首帧测试，画面无溢出、无脚本错误。R7 等待用户操作确认。
- 用户已完成 R7 本地浏览器功能操作验收，未发现问题；R7 状态更新为已完成，下一批进入 R8，R6 实机远距离视觉检查仍保留为补验项。

### Changed — 2026-09-06
- 在后台“封面与底色冲突阈值”和“全屏 cover 阈值”输入框下增加简短操作说明，明确数值增减效果、建议默认值及全屏阈值从 R8 起生效。
- 左侧视觉本机上传改为自动识别素材宽高比：在 3% 容差内匹配六种白名单比例并自动更新选项；无合规比例时阻止保存。界面中的实际比例统一显示为 `宽:高`（如 `9:16`），不再显示 `0.563` 一类十进制值。
- R6 实际显示设备验收因设备暂不可用而延后；本机开发与验收视为完成，可先继续 R7，但补做实机确认前不把 R6 标记为完全验收。
- 用户已逐项完成 R6 功能操作验收，配置编辑、素材更新、比例自动切换、刷新保留与显示联动均未发现问题；R6 功能依赖关闭，可以进入 R7，实机远距离视觉检查保留为后续补验项。

### Fixed — 2026-09-06
- 修复 macOS Apple Music 在 MediaRemote 有曲目信息但没有可靠实时位置时，系统不会继续读取时间线的问题：现在仅对 Apple Music 调用 AppleScript `playerPosition` 补充 position，并在曲名、音乐人一致后才合并，保留 MediaRemote 封面与主数据。实机已取得 `reported` 位置，为进度条和自然曲终判断提供可靠输入；AppleScript 失败或切歌瞬间信息不一致时安全保留原数据，实际自然曲终仍待重启服务后操作确认。

### Changed — 2026-09-05
- 完成 R6 `now_playing` 重构代码：按比例和尺寸动态分配左右栏，支持 1:1 / 3:4 / 4:3 / 2:3 / 9:16 / 9:19.5 与 55% / 72% / 88% / 100% 四档高度；右侧可切换品牌近黑/暖米背景并联动字色，显示色板校准为 brick `#B03D25`、khaki `#D9C486`、ink `#040000`、gold `#E0A83A`。
- 取消独立 `artist_notice` 场景；自动匹配和手动演出预览均保持 `now_playing`，演出信息改为右侧常驻增量块。删除或停用正在预览的演出会安全恢复自动运行，编辑则即时刷新；旧场景值现在返回 422，原 promotion 画面与曲末插播保持兼容。
- 后台移除旧演出场景按钮，并为本机上传素材增加与所选比例的偏差检查。39 项自动化测试与本机浏览器视觉回归通过，R6 等待实际显示设备验收。

### Added — 2026-09-04
- 完成 R5 数据与配置地基：StateStore 新增 11 项配置及持久化校验，场景协议加入 `store_event` / `ambient` 并保留 `artist_notice` 过渡兼容，内容库新增 `promotion` / `store_event` 分类及旧库迁移，`/admin` 增加对应配置表单。39 项自动化测试全部通过，并完成浏览器保存、实时回显与控制台无报错检查。

### Plan
- 补充 R9 左侧中段插播的多素材方案：常态左侧视觉维持单个全局配置，另建独立素材库管理多张图片/多个视频并稳定轮换；R9 因增加数据层、后台 CRUD 和轮换验收，由 3–5 天调整为 4–6 天，基准结束日顺延至 09-30。需求依据与调整原因已记录在 DISPLAY_REQUIREMENTS.md v1.1 和 DEVELOPMENT_PLAN.md v1.4。
- 修正 R5–R7 两处排期依赖：R5 改为先扩展目标场景协议并保留 `artist_notice` 兼容，待 R6 完成演出信息并入后再移除；依赖封面主色取样的自动背景冲突判断从 R6 调整到 R7。修改原因与影响已记录在 DEVELOPMENT_PLAN.md v1.1 第 9 节，总工时和基准日期不变。
- 确立 R5–R9 五批次串行排期，写入 DEVELOPMENT_PLAN.md 第 3A 节排期单（基准 2026-09-05 起）。

### Docs — 2026-09-04
- 统一 README 项目名称为 `CORD Display System`，去除重复的旧配置迁移说明，并明确区分当前三场景实现与新版四场景目标，避免将规划能力误读为已经完成。
- 新建 `docs/DISPLAY_REQUIREMENTS.md` v1.0：四场景模型（now_playing / promotion / store_event / ambient）、左侧比例白名单、中段插播（含跨曲延续）、全屏 cover/contain 缩放、背景取色双方案、左右分区双背景方案、专辑图四档尺寸、CORD 品牌色板（5A）、11 项新配置字段、界面文字示意。
- 新建 `docs/DEVELOPMENT_PLAN.md` v1.0：现状基线、与现状冲突点、目标架构变化、R5–R9 批次、风险、测试策略、运营/部署规则、文档同步清单。
- 新增示意图 `docs/assets/`：`bg-fill-comparison.png`（相近/对比色填充）、`brand-palette.png`（品牌色板）、`now-playing-bg-schemes.png`（四套分区背景方案）。
- 从 logo 定稿提取品牌色：brick `#B03D25`、khaki `#D9C486`、ink `#040000`、gold ≈`#E0A83A`，并确立底色/字色官方配对。
- 收敛文档：删除过时的 `docs/R1_ACCEPTANCE.md`、`docs/PLATFORM_ACCEPTANCE.md`（有效信息并入 PLATFORM_SUPPORT）、根目录旧版 `CORD_门店屏幕系统_开发与设计规划_v01.md`（未覆盖规则并入 DEVELOPMENT_PLAN 第 6–7 节）。
- 修正 `README.md`、`docs/PLATFORM_SUPPORT.md` 中与新需求冲突的过时表述，冲突处统一指向 DISPLAY_REQUIREMENTS。
