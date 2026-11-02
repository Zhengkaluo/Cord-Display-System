# R9 · 左侧中段插播（Mid-roll Insert）设计草案

> 状态：开工前设计基线（2026-09-07 定稿，用户逐条拍板）
> 依赖：R6（now_playing 布局）、R7（取色）均已完成
> 预计工期：4–6 天
> 本文保留2026-09-07的R9历史设计基线。2026-11-02统一内容库修订已替代其中“独立素材库/镜像/独立停留时长”部分；当前以 DISPLAY_REQUIREMENTS.md v1.5 第3.4/10节为准。可信进度、一曲一次、跨曲及计时器隔离仍保留。

---

## 1. 能力定义

在一首歌**播放中途**，把 `now_playing` 场景的**左侧视觉区**从常态封面临时切换为一段插播素材（图片/视频），停留一段时间后切回。整个过程：

- 只影响**左侧视觉区**，右侧曲目信息全程正常更新，**不切换整屏场景**（与 R8 全屏 promotion/store_event 场景级插播是两个维度）。
- 服务端驱动、独立计时，与 R8 曲末场景插播定时器严格隔离。

与 R8 的边界对照：

| 维度 | R8 曲末场景插播 | R9 左侧中段插播 |
|---|---|---|
| 影响范围 | 整屏切到 promotion/store_event 场景 | 仅 now_playing 左侧视觉区 |
| 触发时机 | 曲末自然结束后 | 曲中 `insert_at_percent` 处 |
| 状态字段 | `active_insert`/`insert_source`/`insert_ends_at`/`_insert_timer` | `midinsert_*` 独立前缀（见 §5） |
| 右侧信息 | 不适用（整屏切走） | 全程正常更新 |

---

## 2. 触发条件与 position 可信度（通用降级）

中段插播只在 position 可信时触发。可信度规则做成**跨平台通用**（不只 QQ音乐），任一不满足即判不可信、不触发、左侧保持常态封面：

1. `position` 与 `duration` 都存在且 > 0；
2. `position ≤ duration + 2`（2 秒容差，兼容正常播放临界抖动）；
3. `duration ∈ [duration_min_seconds, duration_max_seconds]`（合理区间，后台可配）。

在可信前提下，当**已播进度百分比 ≥ `insert_at_percent`** 且该曲**尚未触发过**中段插播、且**曲总时长 > `insert_min_song_seconds`** 时，触发一次插播。

### 2.1 不可信时的日志（[INSERT-SKIP]）

判定不可信时，用项目现有 `print` 风格输出一条结构化单行（项目未引入 logging 模块，保持一致）：

```
[INSERT-SKIP] <ISO8601时间戳> reason=<原因码> position=<值> duration=<值> min=<下限> max=<上限> title="<曲名>"
```

原因码枚举：
- `missing_position_or_duration` — position/duration 缺失或 ≤ 0
- `position_exceeds_duration` — position 超过 duration + 容差
- `duration_out_of_range` — duration 不在 [min, max] 区间

示例：
```
[INSERT-SKIP] 2026-09-07T20:15:03Z reason=duration_out_of_range position=140.0 duration=2451.0 min=30 max=1800 title="Lonely God"
```

便于 `grep INSERT-SKIP` 捞出全部异常、按 reason/title 定位。同一曲重复不可信只在状态变化时打印一次，避免每 2 秒轮询刷屏（实现用"上次已记 skip 的 track 指纹"去重）。

---

## 3. 状态机（服务端驱动）

状态机放 `StateStore`，随 SourceRunner 每 2 秒轮询驱动 + 一个独立定时器兜底切回。

### 3.1 状态

- `IDLE`：无插播，左侧显示常态视觉（封面/image/video）。
- `ACTIVE`：插播进行中，左侧显示插播素材，按**绝对停留时长**计时。

### 3.2 时序（Mermaid）

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> ACTIVE: midinsert_enabled=true 且 可信position 且 进度≥insert_at_percent 且 本曲未触发过 且 时长>insert_min_song_seconds 且 素材池非空
    ACTIVE --> ACTIVE: 换曲(跨曲延续,不重置计时) / 忽略新触发 / 右侧跟新曲更新
    ACTIVE --> IDLE: 绝对停留时长走完 → 回落到当时有效的常态左侧视觉
    IDLE --> IDLE: midinsert_enabled=false→不触发 / position不可信→跳过并打[INSERT-SKIP] / 素材池空→静默 / 本曲已触发过→不再触发
```

### 3.3 关键规则

- **一曲一次**：每首歌最多触发一次。以"曲目指纹（title+artist+album）+ 起播标记"判断是否已触发；换到新曲指纹时重置"本曲已触发"标志（但不重置正在进行的插播计时）。
- **跨曲延续**：`ACTIVE` 期间按 `midinsert_ends_at`（绝对时间）计时，换曲**不重置**、不中断。延续到下一首时：右侧信息跟**新曲**走，左侧仍显示插播素材，计时走完后左侧回落到**当时有效**的常态视觉（即新曲的封面/当前 visual_mode）。
- **插播中忽略新触发**：`ACTIVE` 期间即便新曲也满足触发条件，忽略；本段结束回 `IDLE` 后再按新曲重新计算。
- **停留时长**：单条素材设了 `hold_seconds` 用它，否则用全局 `insert_hold_seconds`。计时从触发时刻起算绝对时长。
- **与 R8 隔离**：R9 完全不碰 `active_insert`/`insert_source`/`_insert_timer`；仅当 `display.mode == now_playing` 时 R9 状态机才活动，整屏切到 R8 场景时 R9 视为 `IDLE`（不与场景插播叠加）。
- **服务关闭清理**：`close()` 时取消 `_midinsert_timer`，与现有 `_cancel_insert_timer_locked` 并列新增 `_cancel_midinsert_timer_locked`。

---

## 4. 插播素材库 insert_media

独立于全屏内容库 `display_items`，新建独立 SQLite 表（复用 `cord-screen.db`，新表 `insert_media`）。

### 4.1 建表 DDL

```sql
CREATE TABLE IF NOT EXISTS insert_media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL DEFAULT '',
    media_type TEXT NOT NULL DEFAULT 'image',   -- image | video
    media_url TEXT NOT NULL,                     -- /media/ 或 http(s)
    aspect TEXT NOT NULL DEFAULT '1:1',          -- 复用左侧比例白名单
    size TEXT NOT NULL DEFAULT 'medium',         -- 复用 visual_size 档位
    hold_seconds INTEGER,                        -- 可空；空则用全局 insert_hold_seconds
    enabled INTEGER NOT NULL DEFAULT 0,          -- 半自动镜像灌入默认禁用
    active_from TEXT NOT NULL DEFAULT '',
    active_until TEXT NOT NULL DEFAULT '',
    source_item_id INTEGER,                      -- 溯源：来自哪条 display_items；手动新建为空
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS insert_media_active_idx
    ON insert_media(enabled, active_from, active_until, id);
```

### 4.2 半自动镜像

- 全屏内容库 `display_items` **新增一条带 `image_url` 的内容**时，自动在 `insert_media` 创建一条对应素材：只搬 `image_url → media_url`、`active_from/active_until` 有效期，`media_type='image'`，`source_item_id` 记来源 id。
- **纯文字（无 image_url）内容跳过**，不灌入。
- 灌入的素材 **`enabled=0`（默认禁用）**：自动进库但不自动上屏，需人工在插播库确认比例/停留时长后手动启用。
- **创建后两库解耦**：源 `display_items` 后续增删改**不强制联动** `insert_media`（避免覆盖用户在插播库的独立设置）。源删除时不自动删镜像素材（可选后续增强：标记"来源已删除"提示，不在 R9 首版做）。

### 4.3 候选池轮换

- 候选池 = `insert_media` 中 `enabled=1` 且在有效期内的素材。
- 按稳定游标逐条选择，一轮内不重复；一轮走完重置游标。
- 单条素材时每次触发都播它（配置层提示引导避免只放一条）。
- 空池 / 全失效：到触发点**静默不插播**，左侧保持常态封面，状态停在 `IDLE`。

---

## 5. StateStore 新增字段（midinsert 前缀，与 R8 隔离）

display 快照新增：

| 字段 | 含义 |
|---|---|
| `midinsert_active` | bool，是否插播中 |
| `midinsert_media_id` | 当前插播素材 id |
| `midinsert_media_url` | 当前插播素材 url |
| `midinsert_media_type` | image / video |
| `midinsert_aspect` | 当前素材比例 |
| `midinsert_size` | 当前素材尺寸档 |
| `midinsert_ends_at` | 绝对结束时间（ISO），供前端/兜底判断 |

内部（不进快照）：`_midinsert_timer`（threading.Timer）、`_midinsert_cursor`（轮换游标）、`_midinsert_triggered_fingerprint`（本曲已触发标记）、`_midinsert_last_skip_fingerprint`（skip 日志去重）。

---

## 6. 新增配置项（POST /api/config，持久化 runtime-config.json）

| 配置项 | 默认 | 校验 | 说明 |
|---|---|---|---|
| `midinsert_enabled` | false | bool | 中段插播总开关；关闭时功能完全不触发、左侧永远常态封面。与 R8 `auto_insert_enabled`（曲末场景插播）并列独立 |
| `duration_min_seconds` | 30 | 0 ~ 86400 数值 | position 可信度合理区间下限 |
| `duration_max_seconds` | 1800 | 0 ~ 86400 数值，且 ≥ min | position 可信度合理区间上限（半小时） |

（`insert_min_song_seconds` / `insert_at_percent` / `insert_hold_seconds` 已在 R5 存在，本批直接使用。）

首版说明：`midinsert_enabled` 默认 **false**，功能做出来后先在 admin 手动打开观察效果，效果满意再决定是否改默认或长期开启。状态机在 `midinsert_enabled=false` 时直接停在 IDLE、不做任何触发判定与日志。

---

## 7. 前端 display.js

- 读取 `midinsert_active`：为真时左侧视觉区渲染 `midinsert_media_url`（按 `midinsert_media_type` 用 img 或 muted loop video），套用 `midinsert_aspect`/`midinsert_size`；为假时按常态 `visual_mode` 渲染（复用 R6.1 定宽背景板 + 居中 + 取色补边逻辑）。
- 插播素材同样走 R6.1 的定宽背景板居中；取色补边对插播素材可复用 R7（视频取首帧）。
- **画廊边框 `visual_frame` 只作用于 album_cover 常态封面，插播素材不套边框**（与自定义 image/video 一致）。
- 右侧信息、进度条不受插播影响，全程正常更新（含 R6.1 进度条脏时长兜底）。

---

## 8. admin 交互

新增「左侧插播素材库」管理区：

- 列表 + 新建/编辑/删除；每条：name、media_type、media_url（可选本机上传到 /media）、aspect（左侧比例白名单下拉）、size（visual_size 档位下拉）、hold_seconds（可空，占位提示"留空用全局 insert_hold_seconds"）、enabled 启停、有效期。
- 自动镜像进来的素材在列表标注来源（source_item_id），并默认禁用，旁注提示：**"由全屏内容自动同步，已默认禁用；确认比例与停留时长后再启用。"**
- 全局插播参数区补 `duration_min_seconds`/`duration_max_seconds` 两个数值输入，附提示"用于判定播放进度是否可信，超出区间的曲目不触发中段插播"。
- 新增「中段插播总开关」`midinsert_enabled`（勾选框），置于插播素材库管理区顶部，附提示"关闭时左侧仅显示常态封面，不做任何中段插播"。首版默认关闭，做出来后手动开启观察效果。

---

## 9. 验收用例矩阵

| # | 场景 | 预期 |
|---|---|---|
| 1 | 3 条不同比例/类型素材、启用 | 完整轮换、一轮内不连续重复 |
| 2 | 单条素材 | 每次触发都播它，不报错 |
| 3 | 空池 / 全部失效 | 到触发点静默不插播，左侧保持封面 |
| 4 | 单条设 hold_seconds / 留空 | 设了用自身，留空用全局 insert_hold_seconds |
| 5 | 后台 CRUD + 启停 + 有效期 | 增删改即时生效，过期不进候选池 |
| 6 | 够长曲 + 触发点靠后（如 90%） | 停留跨过曲末，延续到下一首，绝对时长走完才切回 |
| 7 | 延续期间下一首满足触发 | 新触发被忽略，本段结束后才重新计算 |
| 8 | 延续期间右侧信息 | 右侧全程随新曲正常更新，进度条正常 |
| 9 | duration 脏（如 2451s，超 max） | 判不可信、不触发、打 [INSERT-SKIP] reason=duration_out_of_range |
| 10 | position > duration | 判不可信、不触发、打 [INSERT-SKIP] reason=position_exceeds_duration |
| 11 | 无 position 源（如某平台） | 通用降级、不触发，左侧保持封面 |
| 12 | 全屏 R8 场景插播进行中 | R9 视为 IDLE，不与场景插播叠加 |
| 13 | 一曲一次 | 同一首歌本段结束后不再二次触发 |
| 14 | 服务关闭 | _midinsert_timer 被取消，无残留定时器 |
| 15 | 半自动镜像 | 全屏新增带图内容→insert_media 自动建一条 enabled=0 且带 source_item_id；纯文字内容不灌入 |

---

## 10. 实现顺序建议

1. 后端数据层：`insert_media` 表 + `InsertMediaStore`（CRUD/list_eligible/游标轮换）。
2. 配置项：`duration_min_seconds`/`duration_max_seconds` 入 state_store（字段+默认+校验）。
3. position 可信度模块 + [INSERT-SKIP] 日志（纯函数判定，便于单测）。
4. StateStore 中段插播状态机（midinsert 字段 + 定时器 + 跨曲延续 + 与 R8 隔离 + close 清理）。
5. 半自动镜像钩子（display_items.create 带图时联动建 insert_media 禁用条）。
6. 前端 display.js 渲染插播素材（复用 R6.1 定宽居中 + R7 取色）。
7. admin 素材库管理 UI + 全局参数输入。
8. 测试：可信度判定单测、轮换单测、状态机跨曲延续用例、镜像用例；先修 WinError 32 再扩测试。
9. 本机浏览器验收 → 用户操作确认 → 关闭 R9。
