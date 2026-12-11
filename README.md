# CORD Display System

CORD 门店音乐展示屏的本机一体化系统。Python 标准库服务负责音乐播放器采集、统一状态、SQLite 内容管理、插播调度和 SSE 推送；原生 HTML/CSS/JavaScript 提供显示端与配置台。Windows 和 macOS 共用同一产品核心，不维护两套版本。

本文按 **2026-11-02 工作区实现**整理。R5–R9 已完成历史功能验收；R10 统一内容库已实现并完成自动化与本机浏览器检查，仍待用户操作验收，不能视为两平台实机全部验收。R6 真实门店屏远距离视觉补验、部署恢复与长期运行验收仍保留。

## 1. 文档入口与阅读顺序

| 文档 | 用途 |
|---|---|
| [README.md](README.md) | 从启动、日常配置到备份与排错的当前使用说明 |
| [AGENTS.md](AGENTS.md) | 后续 agent 接手、修改边界、测试安全与交付检查 |
| [DISPLAY_REQUIREMENTS.md](docs/DISPLAY_REQUIREMENTS.md) | 产品需求与显示规则；当前统一配置看第 10 节 |
| [DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) | 历史里程碑、待验收项与排期；当前状态看第 3A 节和末尾 R10 记录 |
| [PLATFORM_SUPPORT.md](docs/PLATFORM_SUPPORT.md) | 平台采集边界与历史实机证据 |
| [R9_MIDROLL_INSERT_DESIGN.md](docs/R9_MIDROLL_INSERT_DESIGN.md) | 中段状态机历史基线；独立素材库与镜像方案已被 R10 替代 |
| [CHANGELOG.md](CHANGELOG.md) | 开发和文档变更记录，最新记录在最上方 |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | 第三方组件说明 |

代码、接口和字段现状以工作区为准；需求变更以用户最新确认和需求文档最新修订为准。规划中的草稿状态、每日时段/曝光上限、自动开机与进程守护等，不等于当前已经实现。历史段落中的“R9 尚未实现”“独立中段库”“演出有效期/优先级”和“四档尺寸”不能直接当成当前规范。

## 2. 运行环境与启动

### 2.1 环境要求

- Python 3.9 或更高版本；当前应用运行只使用标准库，无需 `pip install`，仓库没有必须安装的 Python 依赖清单。
- Windows 需要系统 PowerShell 和发布 SMTC 媒体信息的播放器；采集脚本已随仓库内置。
- macOS 推荐安装项目本地 MediaRemote 辅助工具；构建需要 Git、make 和 Xcode Command Line Tools，首次下载需要网络。
- 使用现代浏览器。视频是否可播放取决于实际编码，不仅是文件扩展名；建议优先使用经过目标浏览器验证的 MP4/H.264 或 WebM。
- Node.js 仅用于前端测试，不是运行依赖。可选 Edge 浏览器脚本推荐 Node.js 22 或更新版本。

### 2.2 Windows

在仓库根目录双击 [start.bat](start.bat)，或在该目录的 PowerShell 执行：

```powershell
py -3 run.py --source auto --open --replace-running --keep-awake
```

启动脚本优先选择可用的 `py -3`，否则使用 `python`。如果均找不到 Python，先安装 Python 并确认对应命令可用。

`start.bat` 启动前会检查本机 `8765` 端口。健康检查确认是已有的 CORD 服务时，脚本会停止它并等待退出，然后启动新实例。端口由其他服务占用或身份无法确认时，启动会报错退出。

`start.bat` 会启用鼠标保活。服务运行时，Windows 每 5 分钟收到一组往返的微小鼠标移动，按 `Ctrl+C` 停止服务时结束。门店实测时，保持 Windows 登录在桌面，并将空闲熄屏时间设为超过 5 分钟。

### 2.3 macOS

首次在仓库根目录安装项目本地采集工具：

```bash
zsh scripts/setup-macos-mediaremote.sh
```

脚本固定构建 `nowplaying-cli v2.1.0` 并校验提交，安装到项目 `.tools/nowplaying-cli/`，不使用或修改系统 Homebrew。若缺少构建工具，先完成 `xcode-select --install` 的人工安装流程。

然后双击 [start-macos.command](start-macos.command)，或执行：

```bash
python3 run.py --source auto --open
```

如果双击没有执行权限，可在仓库根目录运行 `zsh start-macos.command`。macOS 可能要求允许终端或 Python 控制“音乐”/Spotify；拒绝授权时 AppleScript 降级或位置补充可能不可用。

### 2.4 页面与停止方式

默认打开 [显示端](http://127.0.0.1:8765/display) 和 [本机配置台](http://127.0.0.1:8765/admin)，[健康检查](http://127.0.0.1:8765/health) 返回服务状态。根路径 `/` 跳转显示端。

保持服务终端运行。停止时在该终端按 `Ctrl+C`；只关闭网页不会停止服务。显示端全屏可使用浏览器自身全屏功能，系统尚未提供安装式开机启动或进程守护。

| 启动参数 | 默认值 | 说明 |
|---|---|---|
| `--source` | `mock` | `auto`、`mock`、`windows`、`macos`；日常运行使用 `auto` |
| `--host` | `127.0.0.1` | 仅本机访问；不要直接暴露到公网或不可信局域网 |
| `--port` | `8765` | 页面和 API 共用端口 |
| `--poll-interval` | `2` | 采集间隔，秒；运行时至少为 0.5 秒 |
| `--open` | 不启用 | 自动打开显示端和配置台 |
| `--replace-running` | 不启用 | Windows 上替换同一端口的旧 CORD 服务，`start.bat` 已启用 |
| `--keep-awake` | 不启用 | Windows 鼠标保活，`start.bat` 已启用 |

直接执行 `run.py` 而不传 `--source` 会使用 mock，不读取真实播放器。启动时选择采集器；后台/API 中保存 `source_mode` 不会热切换，必须更改启动参数并重启。

开发页面预览使用平台分配的端口；当前环境为 `10003`。不要为预览随意换端口，也不要把网页直接作为静态 HTML 打开：产品依赖 Python API 与 SSE 服务。

### 2.5 平台数据源差异

| 项目 | Windows | macOS |
|---|---|---|
| 主要入口 | Windows SMTC，经内置 Python/PowerShell 脚本读取 | MediaRemote 系统正在播放信息 |
| 降级/补充 | 时间线和封面以播放器公布内容为准 | Apple Music/Spotify AppleScript 降级；Apple Music 可同曲核对后补位置 |
| 可选环境变量 | `CORD_WINDOWS_SOURCE`：替代采集脚本绝对路径，需兼容现有 JSON 调用协议 | `CORD_NOWPLAYING_CLI`：辅助工具绝对路径 |
| 工具发现 | 默认内置 vendor 脚本 | 环境变量优先，其次项目 `.tools/`，再查 PATH |

两端使用同一后台、API、配置结构、数据库模型和展示调度规则，但配置不会跨电脑自动同步，平台二进制工具也不能直接互拷使用。不能因为共用代码就写成 macOS 已验证所有 Windows 上的行为。

macOS QQ音乐 11.8.1 的历史实测包含曲名、音乐人、专辑、时长、状态和 JPEG 封面，但没有持续可靠的播放位置；网易云仍待平台实机验证。MediaRemote 是非公开系统接口，macOS 大版本升级后要重新验收。

## 3. 日常使用流程

1. 启动真实数据源服务，并在播放器中播放音乐；检查配置台的播放器、曲名、播放状态、进度可信度和更新时间。
2. 配置“左侧视觉素材”，选择跟随专辑封面、自定义图片或视频，保存后查看显示端。
3. 在“活动／推荐内容库”新增需要展示的记录，填写名称、分类、素材与共用时长，启用并保存。
4. 需要时在“音乐人演出表”录入演出及别名；每位音乐人只保留一条启用记录。
5. 在“曲间插播规则”分别设置曲末和中段触发开关并保存。中段默认关闭，开启前确保有非 16:9 且尺寸已确认的素材。
6. 使用记录自己的“中段预览”或“全屏预览”检查画面，结束后点击“恢复自动运行”。预览直接影响所有连接该服务的显示端，不是独立沙盒。

模拟曲目信息、上一首/下一首/播放按钮和“模拟自然结束”仅改变展示状态，不控制真实音乐播放器。真实采集可能在下一次轮询覆盖模拟状态，测试应使用 mock 或隔离服务。mock 不会自行推进播放位置，需要手动更新或模拟自然结束。

门店宣传 `ambient` 是手动常驻模式：“保存并进入门店宣传”会立即切换屏幕，“退出宣传并恢复自动”返回自动逻辑。它不参与活动／推荐自动插播池。

## 4. 配置方式

优先通过配置台保存，不直接编辑数据库或运行配置。表格中的默认值是代码在无有效持久化配置时的值，不会覆盖已有门店配置；实际值看 `/api/state` 的 `config`。

### 4.1 活动／推荐统一内容库

后台只有一个内容库和“活动”“推荐”两个分类标签。自动插播有曲末全屏和左侧中段两个位置，可逐条选择。

| 配置项 / 字段 | 填写内容与规则 |
|---|---|
| 后台名称 `name` | 必填，如“十一月门店活动”；只用于管理辨识 |
| 展示场景 `category` | 活动 `store_event` 或推荐 `promotion` |
| 投放位置 `insert_placement` | 曲末全屏与左侧中段 `both`（默认，旧记录沿用）；仅曲末全屏 `fullscreen`；仅左侧中段 `midinsert`。预览与自动调度遵循同一选项 |
| 素材类型 `media_type` | `image` 或 `video`；本机上传会识别类型 |
| 素材地址 `media_url` | 本机上传后自动填写，或输入 `/media/文件名`、HTTP(S) 地址；不能填写磁盘绝对路径或 `file://` |
| 宽高 `media_width` / `media_height` | 后台自动识别，不手工设置比例；本机文件头为服务端权威来源，外链由浏览器尝试读取尺寸 |
| 共用时长 `display_seconds` | 整数 3–3600 秒，新建默认 20 秒；中段与曲末共用，不随视频自身片长变化 |
| 启用 `enabled` | 新建默认启用；同时控制两种自动展示 |
| 生效日期 `active_from` / `active_until` | 可留空；格式 `YYYY-MM-DD`，按服务电脑本地日期判断，起止日都包含在有效期内，结束不能早于开始 |
| 备用文案 | `eyebrow`、`title`、`details`、`callout`、`footer`；没有素材时主标题必填，标题和详情可换行 |
| 曲末随机权重 `priority` | 整数 -100–100，默认 0；仅调整曲末选中概率，不控制中段轮换 |

后台部分文字长度限制比 API 更严格，以表单提示为准。API 还保留由分类推导的 `content_type=bean/event` 和图片兼容字段 `image_url`；新集成优先使用 `category`、`media_url`、`media_type`。

- 图片支持 PNG/JPG/JPEG/WebP/GIF/SVG，视频支持 MP4/WebM/MOV/M4V；单文件最大 250 MiB，界面提示为 250 MB。
- 选择文件后还需要点击保存；上传后的实际文件名可能被规范化或加数字后缀，应使用返回地址，不猜测原始文件名。
- 16:9 横版素材含约 3% 相对比例容差，中段跳过；投放位置允许曲末时可全屏展示。
- 其他已确认尺寸的素材可中段等比完整显示，尺寸档位在触发时读取全局 `visual_size`；统一库不套用常态素材比例白名单。
- 纯文字或未知尺寸记录只有在投放位置允许曲末时才会展示。若设为仅左侧中段，需换用尺寸已确认的非 16:9 图片或视频。编辑重新保存会尝试重新识别尺寸。
- 已升级过统一内容库的数据库，首次添加投放位置前备份为 `cord-screen.db.pre-insert-placement.bak`。
- 视频两处均静音、从头播放、短片循环，到共用时长结束；退出画面时隐藏视频暂停。
- 编辑只影响下次展示，当前轮保留触发快照和截止时间；停用/删除立即结束该记录当前展示，后续也不再选中。
- 记录删除不会自动删除素材文件。清理文件前检查常态视觉、宣传及其他记录是否引用，并先备份。

建议横屏海报制作 1920×1080；要同时参与中段可使用 9:16、3:4、1:1 等适合左侧的素材。全屏比例设计建议见需求文档；统一库保存当前不强制全屏比例白名单，而是按实际比例适配。

### 4.2 插播触发配置

| 配置项 / 字段 | 默认值 | 范围与用途 |
|---|---|---|
| 自然结束插播 `auto_insert_enabled` | `true` | 布尔值；曲末全屏开关 |
| 曲末最小间隔 `insert_min_interval_minutes` | 20 分钟 | 0–120；活动/推荐共用一个最小间隔 |
| 每小时非音乐上限 `non_music_hourly_max_percent` | 10% | 0–20；当前仅统计自动曲末全屏，按滚动一小时已安排展示秒数控制 |
| 中段开关 `midinsert_enabled` | `false` | 布尔值；左側中段插播开关 |
| 中段最短曲长 `insert_min_song_seconds` | 240 秒 | 0–86400；曲目必须严格大于该值 |
| 中段触发进度 `insert_at_percent` | 50% | 0–100；有效进度达到此百分比后评估 |
| 可信时长下限 `duration_min_seconds` | 30 秒 | 0–86400；中段可信度判定用 |
| 可信时长上限 `duration_max_seconds` | 1800 秒 | 0–86400；不得小于下限 |

共用时长只在每条内容中配置。旧 `insert_hold_seconds` 仍被配置校验接受（默认 20，范围 1–3600），仅供旧记录迁移兼容，不再作为当前中段/曲末统一内容的停留时长来源。

中段仅自动运行、`now_playing` 且正在播放时触发，一曲一次；进度可信模块要求 position/duration 均大于 0、position 不超过 duration+2 秒、duration 位于设定上下限内。异常会按曲去重打印 `[INSERT-SKIP]`，没有合适内容则静默跳过。不要用模拟进度掩盖播放器没有可靠位置的事实。

曲末根据上一首接近结尾（剩余约 6 秒以内）并换曲、停止或重播推断自然结束，不是读取播放器专门的“自然结束”事件。普通暂停/中段切歌不会触发，临近结尾的手动操作可能符合相同推断条件。position 缺失时可按服务持续观察的播放时长估算曲末，但不会据此制造中段可信进度。

中段按 ID 稳定轮换，曲末加权随机；有替代内容时尽量避免紧接着重复同一素材，单条可以复用。两个计时器独立；中段可跨曲按绝对时长继续，右侧跟随最新曲目。真正开始曲末全屏时会取消中段，结束恢复当时有效的常态画面。手动预览不受曲末频控约束，预览后必须恢复自动。

### 4.3 常态左侧视觉与背景

| 字段 | 默认值 | 可配置内容 |
|---|---|---|
| `visual_mode` | `album_cover` | `album_cover`、`image`、`video` |
| `visual_url` | 空 | 自定义素材地址；上传或使用 `/media/...`/HTTP(S) |
| `visual_aspect` | `1:1` | `1:1`、`3:4`、`4:3`、`2:3`、`9:16`、`9:19.5`；封面固定 1:1 |
| `visual_size` | `medium` | `mini`≈30%、`tiny`≈42%、`small`≈55%、`medium`≈72%、`large`≈88%、`fill`=100% 视口高度；宽素材还受栏宽限制 |
| `visual_frame` | `none` | `none`、`light`、`dark`；只对非 fill 的专辑封面生效，不加在自定义或中段素材上 |
| `right_bg_variant` | `dark` | `dark` 深底或 `bright` 亮底，联动字色 |
| `bg_fill_mode` | `analogous` | `analogous` 相近色或 `contrast` 对比色；当前全局共用 |
| `visual_bg_conflict_threshold` | 0.15 | 0–1；越大越容易切换安全底色，0 基本关闭冲突判定 |
| `fullscreen_fit_threshold` | 0.05 | 0–1；比例相对差在阈值内用 cover，否则 contain；越大越容易裁切铺满 |
| `transition_ms` | 750 毫秒 | 0–5000；API/持久化字段，当前后台没有独立输入框 |

左侧背景板固定宽度（CSS 当前 40vw），素材居中缩放，右侧不会随尺寸档位变化而重排栏宽。常态本机自定义素材在浏览器中按约 3% 容差匹配白名单，不匹配会阻止保存；外链需要人工确认比例。不要将该规则混同统一内容库的 16:9 中段过滤规则。

取色由独立 Canvas 模块完成，视频取首帧；素材加载、跨域 CORS 或采样失败时回退品牌安全底色。品牌参考：ink `#040000`、khaki `#D9C486`、brick `#B03D25`、gold 约 `#E0A83A`。画廊边框不参与素材取色。

### 4.4 音乐人演出表

| 字段 | 填写方式 |
|---|---|
| `artist_name` | 标准名，必填，尽量和播放器署名一致 |
| `aliases` | 可选中文名、旧名等；后台用逗号分隔，API 接受字符串或字符串数组 |
| `event_date` | 必填 `YYYY-MM-DD`，仅用于显示，不控制生效 |
| `date_label` | 可选，留空生成如 `NOV 12`；修改日期后如要重新生成标签，需要清空旧标签 |
| `time_label`、`venue`、`city` | 时间、场地、城市，可留空，显示端使用兜底文字 |
| `eyebrow`、`footer` | 提示眉题与页脚，有默认文案 |
| `source_note` | 信息来源/备注，仅后台核对，不显示在电视上 |
| `enabled` | 新建默认 `true`；不需要时手动停用或删除 |

没有开始/停止提示日期和优先级配置。保存后长期匹配，过去的演出日期也不会自动失效。忽略大小写、全半角和常见标点，并拆分 `&`、`feat.`、`/` 等多人署名；按规范化名字精确交集匹配，不是任意子串搜索。

请人工保持每位音乐人只有一条启用记录。重复时按最近编辑记录、再按 ID 兜底。自动命中时演出并入 `now_playing` 右侧，而非独立演出场景；暂停仍可保留匹配，停止播放时自动匹配不显示。

### 4.5 门店宣传

`ambient_media_url` 默认空，`ambient_media_type` 默认 `image`，可为 `image` 或 `video`。没有素材地址不能进入宣传模式。固定 contain 完整显示并自动补边，视频静音循环，无自动结束时长；手动退出后恢复自动。

### 4.6 围巾雪人

在配置台的「围巾雪人」卡片中勾选启用后，可在卡片内点击「试播挥手」。点击「保存雪人设置」后应用到常态播放页。

| 设置 | 默认值 | 可选值 |
|---|---|---|
| 启用 `enabled` | 关闭 | 开启或关闭 |
| 出场位置 `position` | `divider` | 封面下缘靠分栏 `divider`、左栏居中 `center` |
| 角色大小 `size` | `standard` | 小 `small`、标准 `standard`、大 `large`，1080p 下约 170、215、250 px 高 |
| 出场间隔 `interval` | 75 秒 | 45、75、120 秒 |

每轮从出场到退场约 3 秒。显示页在常态画面内独立计时，换歌时继续计时。中段或全屏插播、门店宣传、页面在后台及系统启用「减少动态效果」时收起雪人，回到可展示状态后重新计时。

### 4.7 圣诞 Logo

配置台「圣诞 Logo」默认关闭，切换时自动保存。开启后，常态播放页右侧页眉在墨黑底显示浅卡其礼结版，在暖米卡其底显示砖红圣诞帽版。中段插播期间右侧显示常规 Logo。两张 PNG 随前端分发，开关可与围巾雪人独立使用。

## 5. 保存、备份、升级与迁移

| 位置 | 内容 | 注意 |
|---|---|---|
| [runtime-config.json](data/runtime-config.json) | 全局 `config`、兼容/备用 `content`、围巾雪人 `snowman`、圣诞 Logo `christmas_logo_enabled` | 首次保存时生成；保存使用临时文件后原子替换 |
| [cord-screen.db](data/cord-screen.db) | 活动/推荐、演出、迁移标记 | SQLite，演出存储启用 WAL 模式 |
| [media/](media/) | 本机上传及仓库素材 | 记录用服务路径引用，不能只搬数据库 |
| `.tools/` | macOS 辅助工具 | 项目本地安装，不跨系统复用二进制 |

曲目、当前手动场景、插播计时器、小时统计、轮换游标不跨重启保留。重启读取设置和内容，但不从旧曲目进度继续计时。配置 JSON 无效或字段不合规时加载会降级默认值；后续保存可能覆盖原内容，所以不要在未备份时用不兼容字段手改文件。

### 5.1 安全备份与搬迁

1. 在服务终端按 `Ctrl+C` 停止所有使用这份数据的服务实例。
2. 一起备份整个 `data/` 和 `media/`，另保留匹配的代码版本；如 `-wal`/`-shm` 仍存在，一并保留，不要随意删除。
3. 在目标电脑安装对应 Python/平台采集工具，放回配置、数据库和素材；迁移时保持 `/media/...` 的相对结构。
4. 启动同版代码，检查配置、内容数量、素材加载、真实曲目信息与预览，再恢复自动运行。

不要在服务运行时只复制主数据库文件，未合并的 WAL 写入可能遗漏。需要在线备份时使用 SQLite backup API；开发测试不要对门店数据运行写入脚本。两台电脑独立运行时没有自动配置同步、素材同步或冲突合并。

运行配置和活动数据库已被 Git 忽略，但素材、`.bak` 和嵌套测试输出并非全部被忽略。提交前检查 `git status`，不要笼统 `git add .` 把门店私有内容、浏览器测试配置或备份一起提交。

### 5.2 旧版本统一库迁移

服务启动会初始化数据库，并执行带 `app_meta` 标记的事务迁移。旧内容保留原展示时长，只有新建默认 20 秒；旧中段空时长按旧全局值归一化。

有明确来源且素材、类型、时长、启用和有效期都一致的镜像不会重复生成。配置有差异或来源不明确的旧记录保留为独立内容，后台显示迁移提示，请人工核对分类和重复项。标记保证迁移只执行一次，之后删除记录不会在下次启动重新生成。

检测到旧 `display_items` 缺少 `media_url` 时，在改表前自动创建 `data/cord-screen.db.pre-unified-v1.bak`（已有同名备份不覆盖）。这不是每次启动或所有旧库形态都保证创建的备份；升级前仍应手动备份整个数据和素材。旧 `insert_media` 表保留但不再运行，不能重新接回作为第二个内容来源。

旧演出的有效期/优先级数据库列仅保留兼容，不再影响匹配；原来过期但启用的演出可能重新显示，应人工清理。回滚必须恢复匹配版本的代码、数据库、运行配置和素材，不能只回滚代码或只恢复一个数据库备份。

## 6. 架构、代码导航与接口

数据流：平台采集器 → `SourceRunner` → `StateStore` → SSE → 显示端/配置台。SQLite 内容存储通过候选池和匹配回调供状态机读取；调度决策在服务端，不由各浏览器独立计时。

| 入口 | 职责 |
|---|---|
| [run.py](run.py)、[server.py](app/server.py) | 启动、路由、SSE、上传、媒体 Range 响应、初始化迁移 |
| [state_store.py](app/state_store.py) | 状态协议、配置校验/保存、演出接线、曲末/中段计时器和快照 |
| [display_items.py](app/display_items.py) | 统一内容 CRUD、有效期候选、数据库升级与迁移 |
| [artist_events.py](app/artist_events.py) | 演出 CRUD、名字规范化、别名匹配 |
| [media_metadata.py](app/media_metadata.py) | 标准库文件头尺寸识别与中段候选过滤，不转码 |
| [position_reliability.py](app/position_reliability.py) | 通用位置可信判定与 `[INSERT-SKIP]` 日志 |
| [source_runner.py](app/source_runner.py)、[sources/](app/sources/) | 采集轮询、平台发现和归一化 |
| [display.html](frontend/display.html)、[display.js](frontend/assets/display.js)、[display.css](frontend/assets/display.css) | 正式显示入口、渲染、视频生命周期与样式 |
| [admin.html](frontend/admin.html)、[admin.js](frontend/assets/admin.js)、[admin.css](frontend/assets/admin.css) | 配置台表单、上传、预览及内容操作 |
| [color-fill.js](frontend/assets/color-fill.js)、[fullscreen-fit.js](frontend/assets/fullscreen-fit.js) | 独立取色和全屏适配模块 |
| [insert_media.py](app/insert_media.py)、[test_insert_media.py](tests/test_insert_media.py) | 历史数据兼容，不是当前素材管理入口 |
| [LayoutDesign/](LayoutDesign/)、[CORD门店logo设计/](CORD门店logo设计/) | 设计参考与品牌资产；原型不是正式产品入口 |

当前 `schema_version` 为 `1.4`，顶层状态为 `schema_version`、`revision`、`updated_at`、`track`、`display`、`content`、`config`、`system`。`revision` 表示状态修订，SSE 事件名为 `state`，连接会先发送完整快照并每约 15 秒心跳；浏览器先 GET 快照，再使用 EventSource 自动重连。

`display.mode` 只有 `now_playing`、`promotion`、`store_event`、`ambient`。`artist_notice` 是内容块而非有效场景；中段只设置 `midinsert_*` 覆盖左侧，不切换 `display.mode`。`control_mode=manual` 是预览/宣传，`auto` 是日常运行。

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/health`、`/api/state`、`/api/events` | 健康、完整状态、SSE |
| POST | `/api/config` | JSON 对象局部更新全局配置并保存 |
| POST | `/api/snowman` | JSON 对象局部更新围巾雪人设置并保存。返回完整状态，当前选项见 `config.snowman` |
| POST | `/api/christmas-logo` | 接收布尔开关 `{"enabled":true}` 或 `{"enabled":false}`，保存后返回完整状态。当前开关见 `config.christmas_logo_enabled` |
| POST | `/api/display` | 手动场景或恢复自动：`{"control_mode":"auto"}` |
| POST | `/api/mock/track` | 更新模拟曲目状态，不控制播放器 |
| GET / POST | `/api/display-items` | 列表 / 新建统一内容 |
| PUT / DELETE | `/api/display-items/{id}` | 局部更新 / 删除 |
| POST | `/api/display-items/{id}/preview` | 全屏手动预览，请求体 `{}`，不会按共用时长自动返回 |
| POST | `/api/display-items/{id}/preview-mid` | 中段手动预览，请求体 `{}`，到时结束左侧覆盖但仍需恢复自动 |
| GET / POST | `/api/artist-events` | 列表 / 新建演出 |
| PUT / DELETE | `/api/artist-events/{id}` | 局部更新 / 删除 |
| POST | `/api/artist-events/{id}/preview` | 演出手动预览，请求体 `{}` |
| PUT | `/api/media` | 原始文件字节上传，`X-Filename` 使用 URL 编码文件名，需 Content-Length |
| GET | `/media/...` | 素材读取，支持单段 HTTP Range，供视频定位/播放 |

旧 `/api/insert-media` CRUD 返回 `410 Gone`。`/api/content/artist_notice`、`/api/content/promotion`、`/api/content/store_event` 仍是兼容/备用内容接口，不要用它们新建第二套运营内容库。JSON 请求体最大 1,000,000 字节，必须是对象；未知字段或非法值通常返回 422，非法 JSON/请求体通常返回 400，未找到返回 404。

本机服务没有身份认证、权限系统、TLS 或对不可信用户的隔离。上传扩展名校验不等于文件内容安全审查；只使用可信素材，不上传包含脚本的 SVG。外链不仅影响离线可用性，还可能导致 CORS 取色失败。保持默认 loopback，不直接部署为公网上传服务。

## 7. 开发与测试

### 7.1 标准回归

在仓库根目录运行。Windows：

```powershell
py -3 -m unittest discover -s tests -v
node tests/color_fill.test.js
node tests/fullscreen_fit.test.js
node --check frontend/assets/admin.js
node --check frontend/assets/display.js
node --check tests/browser_unified_content.mjs
```

macOS 使用 `python3 -m unittest discover -s tests -v`，其余 Node 命令相同。HTTP 单元测试显式使用临时数据库、配置和素材目录；它们的临时 HTTP 端口不是前端页面预览端口。不要把测试替换为直接访问正在营业的实例。

可先执行 `py -3 run.py --help`（macOS 用 `python3`）查看参数，此命令不会创建服务。注意 `run.py --source mock` **只隔离采集器，不隔离数据**：仍会使用正式配置、数据库和素材，启动也可能执行迁移。修改端口同样不隔离数据。

本轮文档更新校验（2026-11-02，Windows / Python 3.14.6 / Node.js 24.17.0）：86 项 Python 测试、两项 Node 模块测试和上述三项 JS 语法检查通过。Python 仍产生旧 `InsertMediaStore` 兼容/迁移测试的未关闭 SQLite 连接 `ResourceWarning`，另有 HTTPError 资源清理警告；测试没有失败，本轮未修改代码修复这些警告。可选 Edge 实播与 macOS 实机验收本轮未重跑，前述浏览器完成状态来自 R10 已有记录。

### 7.2 可选 Edge 浏览器验收

[browser_unified_content.mjs](tests/browser_unified_content.mjs) 是 Windows 专用的当前验收辅助脚本，不是只读检查：它会停用目标服务已有内容、更改设置、上传视频并新增测试记录。**绝不能对正式数据库服务运行。**

脚本连接服务 `127.0.0.1:10003`，另使用 Edge 调试端口 `9223`；调试端口已占用会停止，不接管个人浏览器。默认 Edge 安装路径可用 `CORD_TEST_EDGE` 覆盖。浏览器 profile 与结果保存在 `data/unified-preview/`，不要提交；服务数据库和素材需要另外隔离。

如要运行，先确认 `10003` 没有营业实例或其他未知进程占用。在仓库根目录的第一个 PowerShell 终端运行以下完整隔离服务示例；它只复制浏览器验收所需的横版测试图到临时素材目录，不加载正式运行配置和数据库：

```powershell
@'
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
from app.server import create_server

root = Path.cwd()
with TemporaryDirectory(prefix="cord-browser-test-") as temporary:
    folder = Path(temporary)
    media = folder / "media"
    sample_dir = media / "generated_requested_images"
    sample_dir.mkdir(parents=True)
    sample = "P01_promotion_coffee_16x9.png"
    shutil.copy2(root / "media" / "generated_requested_images" / sample, sample_dir / sample)
    server = create_server("127.0.0.1", 10003, media_root=media,
                           config_path=folder / "runtime-config.json",
                           database_path=folder / "test.db")
    print("Isolated data:", folder, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
'@ | py -3 -
```

第二个终端同样在仓库根目录执行：

```powershell
node tests/browser_unified_content.mjs
```

结束后在第一个终端按 `Ctrl+C`，临时服务数据自动清理；浏览器 profile/结果仍留在上述输出目录。不要为了运行该脚本杀掉未知占用进程。新测试应持续使用 `create_server(..., config_path=..., database_path=..., media_root=...)` 显式隔离三类资源，CLI 当前没有对应的数据目录参数。

### 7.3 修改与验收约定

新增配置要同步 `CONFIG_FIELDS`、默认状态、字段校验、表单提交/回显、渲染和测试；数据模型变更要设计事务迁移、幂等标记与备份，覆盖旧版本和重复启动。修改服务端计时器需保留独立计时和代次校验，防止旧回调结束新一轮。

每次开发或文档定稿都在 [CHANGELOG.md](CHANGELOG.md) 的 `[Unreleased]` 下追加带日期的记录；批次验收后同步排期第 3A 节状态和实际结束日。未获得用户或实机验收证据时不擅自标记“已完成”。完整接手检查见 [AGENTS.md](AGENTS.md)。

## 8. 常见问题与注意事项

| 现象 | 检查方向 |
|---|---|
| 页面打不开 | 服务终端是否仍运行，端口是否正确；访问 `/health`，不要直接打开磁盘 HTML |
| 显示一直是示例曲目 | 是否漏传 `--source auto`；mock 不采集实际音乐，也不自行走进度 |
| `waiting` / `No active track` | 播放器是否运行及发布系统媒体信息；macOS 看控制中心，Windows 看 SMTC；没有新曲目结果时也可能保留上一条状态 |
| macOS `tool_missing` 或 AppleScript 权限失败 | 安装项目工具，核对 `CORD_NOWPLAYING_CLI`，人工完成自动化授权；不要假定所有播放器都支持 AppleScript |
| 中段没有插播 | 已恢复自动、开关已保存、曲长严格大于门槛、进度可信且达标、存在有效非 16:9 已知尺寸内容；查看 `[INSERT-SKIP]` 原因码 |
| 曲末没有插播 | 自然结束推断是否成立、开关、内容启用/日期、最小间隔及一小时预算；大时长条目可能超过整小时预算而被跳过 |
| 预览后不再自动切换 | 全屏/演出预览不自动结束；中段预览结束也仍是手动控制，点击“恢复自动运行” |
| 素材可上传却无法播放 | 扩展名被接受不代表编码可解；先在目标浏览器验证，换兼容编码，检查 URL 和媒体请求 |
| 只有安全底色，没有取色 | 图片/视频是否能加载、外链是否允许 CORS；失败回退是设计行为 |
| 修改视频后仍是旧素材 | 检查是否保存成功、当前轮是否保留快照；避免原地覆盖同 URL 素材，改用新文件地址以避免取色缓存复用 |
| 演出过期日期仍显示 | 当前日期不控制演出生效；手动停用/删除，检查艺人别名与重复启用项 |
| 修改配置后未保留 | 是否点击对应表单保存；检查目录写权限、JSON 合规性和服务终端错误；不要并行启动共用数据的写入实例 |
| Windows 测试报 `WinError 32` | 检查测试连接/服务/计时器是否关闭再清理临时文件；这是历史已修复的连接释放问题，不应忽略新回归 |

后台 `LIVE` 仅表示 SSE 连接正常，不保证播放器采集有效；还要看数据状态和更新时间。当前显示页也有连接标记，尚未完全达到规划中的“所有错误只在后台显示”。浏览器服务断线会重连并保留当前已渲染画面，但没有跨页面重启的离线状态持久化保证。

本系统不控制播放器、不自动抓取演出、不自动同步多设备、不提供自动视频转码，也不承诺所有播放器发布精确位置。开机自启、指定显示器/Kiosk、进程守护、长期营业运行与三星门店屏视觉检查属于后续部署验收范围。
