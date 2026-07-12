# 综合家庭管家（Family Butler）· 后端架构设计 + App 联网客户端契约

> 文档版本：v1.0（后端蓝图 + 客户端契约，供后端工程师与 App 工程师落地）
> 作者：高见远（架构师）｜ 配套：`docs/system_design.md`（App 端）、`docs/class-diagram.mermaid`、`docs/家庭管家产品设计.md`（PRD）
> 场景定位：**家庭内部使用、无商业化、数据本地优先、隐私不外泄**，目标 = 家庭小型服务器 **Docker 一键部署**
> 后端技术栈（已锁定）：**Python FastAPI + SQLite（aiosqlite 异步）**；App 联网 = **双地址 + 健康检查兜底**

---

## 0. 关键结论速览（给主理人）

| # | 主题 | 一句话结论 |
|---|------|-----------|
| 1 | 后端形态 | 单进程 FastAPI + 单文件 SQLite（`/app/data/app.db`），无外部依赖，Docker 一键起 |
| 2 | 端点 | 18 个资源路由（CRUD + 批量 upsert）+ `/sync` + `/stock/*` 聚合 + `/inbound/detect`（拍照多物识别 stub）+ `/healthz` |
| 3 | 同步协议 | `POST /sync/pull?since=` 拉变更、`POST /sync/push` 批量 upsert；**整行 LWW（updatedAt+version）**，软删走 `deletedAt`，流水类 append-only 并集 |
| 4 | 鉴权 | **家庭共享密钥 `FAMILY_TOKEN`**（Bearer）；`/healthz` 公开，其余全鉴权；CORS 默认 `*` 允许家庭多端 |
| 5 | 库存 | **不存绝对值**：`GET /stock/levels` = Σ入库 − Σ出库；`/stock/expiring`、`/stock/low` 预警查询；计算全下沉接口层 |
| 6 | Docker | `python:3.12-slim` 精简镜像；`docker-compose.yml` 挂 `./data` 卷、注入 `FAMILY_TOKEN`、`restart: unless-stopped`；`docker compose up -d` 即跑 |
| 7 | App 切网 | `ApiClient` 封装双地址：先内网（短超时 1500ms）→ 失败自动回退外网；记忆"当前可用地址"；`isReachable` 用 `GET /healthz` 探测 |
| 8 | SyncEngine 改造 | 替换占位桩为 `HttpSyncEngine`：`push` 本地 `updatedAt>lastSyncAt` 的脏数据、`pull` 合并、离线进队列、联网重放 |
| 9 | 通知 | 首版后端**不接微信**；App 仍用 `LoggingNotificationChannel`；后端预留 `GET /reminders/pending` 供未来云函数消费 |

---

## 一、后端架构（Python FastAPI + SQLite）

### 1.1 设计原则（家庭内网 / 无商业化 / 易部署）

1. **零外部服务**：只依赖 SQLite 单文件，不引入 Redis/Postgres/MQ；家庭量级（单家庭、数十实体、千级流水）足够。
2. **数据本地优先 + 服务端聚合**：服务端**只存流水、不存库存绝对值**；库存/临期/低库存由接口层 SQL 聚合（PRD §6.4）。
3. **隐私不外泄**：不接任何第三方分析/埋点；无外发请求；无付费分层；微信推送首版不做（仅留接口）。
4. **同步零转换成本**：后端 JSON 字段名 **100% 对齐 App 端 `lib/data/models/*`**（`camelCase`、`num`→数值、枚举 `.name` 小写蛇形、`TimeOfDay`→`"HH:mm"` 字符串）。App 端 `fromJson` 直读、无需适配层。
5. **Docker 一键部署**：镜像小、单文件卷、重启不丢数据。

### 1.2 项目结构

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI 入口：CORS、鉴权中间件、挂载路由、启动建表+seed
│   ├── config.py               # pydantic-settings：读 FAMILY_TOKEN / CORS_ORIGINS / DB_PATH / PORT
│   ├── db.py                   # SQLAlchemy async engine(aiosqlite) + Base + async_session + get_db
│   ├── models.py               # SQLAlchemy ORM（19 表，字段对齐 App）
│   ├── schemas.py              # Pydantic（请求/响应，camelCase 对齐 App JSON）
│   ├── auth.py                 # FAMILY_TOKEN 依赖 / 中间件
│   ├── health.py               # GET /healthz（App 切网探测）
│   ├── sync.py                 # POST /sync/pull、POST /sync/push（LWW 合并）
│   ├── stock.py                # GET /stock/levels、/stock/expiring、/stock/low
│   ├── inbound_detect.py       # POST /inbound/detect 多物识别 stub（预留 LLM 接入）
│   ├── seed.py                 # 首启动种子（成员 爸/妈/宝/奶/爷 + 分类 食物/药品/日用品/其他）
│   └── routers/                # 按资源分路由（见 §1.5）
│       ├── __init__.py
│       ├── members.py          categories.py      products.py
│       ├── stock_batches.py    inbound.py          outbound.py
│       ├── inbound_detect.py   # POST /inbound/detect（multipart 入参）
│       ├── medications.py      dose_schedules.py   dose_logs.py
│       ├── recipes.py          recipe_cookable_by.py  recipe_ingredients.py
│       ├── daily_meals.py      memos.py
│       ├── travel_plans.py     travel_days.py      travel_items.py
│       └── reminder_rules.py   reminder_logs.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── README.md
└── data/                       # SQLite 卷挂载点（docker-compose 挂 ./data）
    └── .gitkeep
```

> 路由拆分对应 PRD/App 的 18 个数据资源。`recipe_ingredients` 与 `recipe_cookable_by` 为 Recipe 的子表（无独立 id），同步时**随 Recipe 内嵌推送**（见 §1.7）。

### 1.3 技术选型

| 层 | 选型 | 理由 |
|----|------|------|
| Web 框架 | **FastAPI 0.111** | 异步、类型安全、自动 OpenAPI 文档（家庭自部署可看 `/docs`） |
| 服务/ASGI | **uvicorn[standard]** | 生产级异步服务器 |
| ORM | **SQLAlchemy 2.0（async）** | 类型安全、迁移简单（`create_all` 即可，家庭级无需 Alembic） |
| 驱动 | **aiosqlite** | 异步 SQLite 驱动，避免阻塞事件循环 |
| 校验/序列化 | **Pydantic v2** | 请求/响应模型，camelCase 字段与 App 对齐 |
| 配置 | **pydantic-settings** | 读 `FAMILY_TOKEN` 等环境变量 |
| DB | **SQLite**（单文件） | 零运维、单文件卷、家庭量级足够；库存用 SQL 聚合 |

### 1.4 数据字典（字段严格对齐 App 端 `lib/data/models/*`）

#### 1.4.1 通用同步字段（所有 19 表均带）

| 列名（DB） | JSON 字段名 | 类型 | 说明 |
|------------|------------|------|------|
| id | `id` | String(PK) | 全局唯一，`<前缀>_uuid`（前缀同 App：mem_/cat_/prd_/bat_/ino_/out_/med_/sch_/log_/rcp_/meal_/memo_/trv_/day_/item_/rule_） |
| created_at | `createdAt` | DateTime(UTC) | 创建时间 |
| updated_at | `updatedAt` | DateTime(UTC) | 更新时间（合并比较键） |
| version | `version` | int | 版本号（合并比较键，写时自增） |
| deleted_at | `deletedAt` | DateTime? | 软删时间；非空=已删（同步需传播） |

> **重要对齐说明**：App 端现有 19 个数据模型中，**13 个已带 `SyncEntity`（含上述 5 字段）**；另有 4 个仅带 `id` 但未带时间戳（`DailyMeal`/`TravelDay`/`TravelItem`/`ReminderLog`）。为使同步协议**统一**，后端在这 4 张表**额外增加 `createdAt/updatedAt/version/deletedAt` 列**，并要求 App 端将这 4 个模型补上 `SyncEntity` mixin（纯增量、默认值安全，详见 §二.3 改造涉及文件）。`recipe_ingredients`/`recipe_cookable_by` 为纯子表（无 id），用复合主键，不单独参与 sync 拉取。

#### 1.4.2 枚举值（与 App `enums.dart` `.name` 严格一致，小写蛇形）

```
CategoryKind   : food | medicine | daily | other
OutboundReason : consume | discard | other
MedicationType : medicine | supplement
Frequency      : dailyN | specific          ← 注意是 "dailyN"（无下划线）
DoseStatus     : pending | done | skipped
ChannelType    : wxpusher | groupBot | oa | miniProgram | localLog
ReminderType   : expiry | lowstock | medication | dailyRecipe | custom
MealType       : breakfast | lunch | dinner | snack
TravelItemType : luggage | budget
MemberRole     : admin | member
```

#### 1.4.3 各资源实体字段（camelCase = App JSON 键；类型与 App 一致）

**仓库组**

| 表 | App 模型 | 实体字段（JSON 名 : 类型） |
|----|---------|---------------------------|
| `members` | Member | `name:str` `avatar:str?` `role:MemberRole` `wxUid:str?` `color:int` |
| `categories` | Category | `name:str` `kind:CategoryKind` |
| `products` | Product | `name:str` `categoryId:str` `unit:str` `barcode:str?` `location:str?` `lowStockThreshold:int`(默认1) |
| `stock_batches` | StockBatch | `productId:str` `quantity:num` `expireDate:DateTime?` `batchNo:str?` `inboundAt:DateTime` |
| `inbound` | InboundOrder | `productId:str` `qty:num` `operatorId:str` `at:DateTime` `note:str?` |
| `outbound` | OutboundOrder | `productId:str` `qty:num` `reason:OutboundReason`(默认consume) `operatorId:str` `at:DateTime` `note:str?` |

**健康组**

| 表 | App 模型 | 实体字段（JSON 名 : 类型） |
|----|---------|---------------------------|
| `medications` | Medication | `memberId:str` `name:str` `type:MedicationType` `dosage:str` `frequency:Frequency` `times:List["HH:mm"]` `startDate:DateTime?` `endDate:DateTime?` `active:bool`(默认true) |
| `dose_schedules` | DoseSchedule | `medicationId:str` `memberId:str` `scheduledTime:DateTime` |
| `dose_logs` | DoseLog | `medicationId:str` `memberId:str` `scheduledTime:DateTime` `status:DoseStatus`(默认pending) `takenAt:DateTime?` `note:str?` |

> `Medication.times` 在 App 中经 `TimeOfDayListConverter` 序列化为 `List<String>`（每项 `"HH:mm"`）。后端 `times: List[str]`，存储为 JSON 文本，校验格式 `^\d{1,2}:\d{2}$`。

**餐桌组**

| 表 | App 模型 | 实体字段（JSON 名 : 类型） |
|----|---------|---------------------------|
| `recipes` | Recipe | `name:str` `steps:str` `servings:int`(默认1) `tags:List[str]` `authorId:str` `ingredients:List[{productId:str, amount:num, unit:str?}]` `cookableBy:List[str]` |
| `recipe_ingredients` | RecipeIngredient | **子表** PK(`recipeId`,`productId`)：`productId:str` `amount:num` `unit:str?`（随 Recipe 内嵌推送） |
| `recipe_cookable_by` | RecipeCookableBy | **子表** PK(`recipeId`,`memberId`)：`memberId:str`（随 Recipe 内嵌推送） |
| `daily_meals` | DailyMeal | `date:DateTime` `mealType:MealType` `recipeId:str` +（扩展）同步字段 |

**生活组**

| 表 | App 模型 | 实体字段（JSON 名 : 类型） |
|----|---------|---------------------------|
| `memos` | Memo | `title:str` `body:str`(默认'') `authorId:str` `pinned:bool` `done:bool` `dueAt:DateTime?` |
| `travel_plans` | TravelPlan | `title:str` `start:DateTime` `end:DateTime` `memberIds:List[str]` |
| `travel_days` | TravelDay | `planId:str` `dayIndex:int` `date:DateTime` `agenda:str`(默认'') +（扩展）同步字段 |
| `travel_items` | TravelItem | `planId:str` `type:TravelItemType` `name:str` `qty:num?` `amount:num?` `done:bool` `assignedTo:str?` +（扩展）同步字段 |

**提醒组**

| 表 | App 模型 | 实体字段（JSON 名 : 类型） |
|----|---------|---------------------------|
| `reminder_rules` | ReminderRule | `type:ReminderType` `sourceRef:str` `channel:ChannelType` `config:Map` `memberId:str?` `enabled:bool`(默认true) |
| `reminder_logs` | ReminderLog | `ruleId:str` `firedAt:DateTime` `channel:ChannelType` `status:str`(默认'pending') `payload:str?` +（扩展）同步字段 |

#### 1.4.4 类型/序列化铁律（避免同步错位）

- **所有 `DateTime`**：App 以 UTC ISO 8601 字符串（如 `2024-06-18T12:00:00.000Z`）序列化；后端 Pydantic 用 `datetime`，输出强制 UTC 并以 `Z` 结尾（`datetime` 带 `tzinfo=timezone.utc` 后 `.isoformat()` 处理）。
- **`num`（quantity/qty/amount）**：App `num` = int|double；后端用 `float`（SQLite `REAL`）。JSON 数值直读，不发字符串。
- **枚举**：后端用 `str, Enum`（值同 `.name`）；收到未知值返回 422。
- **`List[str]`（tags/memberIds/cookableBy/times）**：JSON 数组；存为 JSON 文本。
- **`Map`（ReminderRule.config）**：JSON 对象；存为 JSON 文本。
- **JSON 键全 camelCase**：Pydantic 字段名直接写 `createdAt`/`updatedAt`/`categoryId`/`lowStockThreshold`/`inboundAt`/`operatorId`/`scheduledTime`/`recipeId`/`productId`/`mealType`/`assignedTo`/`sourceRef`/`cookableBy` 等，与 App `fromJson` **逐一对应，零映射**。

### 1.5 REST 端点清单

> 约定：所有数据路由（除 `/healthz`）均要求 `Authorization: Bearer <FAMILY_TOKEN>`。批量 upsert 端点供 App 同步与离线重放使用。

| 资源 | 方法 & 路径 | 说明 | 请求体 | 响应体 |
|------|------------|------|--------|--------|
| members | `GET /members` | 列表（默认过滤软删） | — | `Member[]` |
| members | `POST /members` | 新增 | `Member`(无 id 由服务端生成或带 id) | `Member` |
| members | `GET /members/{id}` | 详情 | — | `Member` |
| members | `PUT /members/{id}` | 全量更新 | `Member` | `Member` |
| members | `DELETE /members/{id}` | 软删（置 `deletedAt`） | — | `204` |
| members | `POST /members/bulk` | 批量 upsert（同步用） | `Member[]` | `{count:int}` |
| categories | `GET/POST /categories` · `GET/PUT/DELETE /categories/{id}` · `POST /categories/bulk` | 同上结构 | `Category` | `Category` |
| products | `GET/POST /products` · `GET/PUT/DELETE /products/{id}` · `POST /products/bulk` | 同上 | `Product` | `Product` |
| stock_batches | `GET/POST /stock_batches` · …/`{id}` · `/stock_batches/bulk` | 批次 | `StockBatch` | `StockBatch` |
| inbound | `GET/POST /inbound` · …/`{id}` · `/inbound/bulk` | 入库流水（append-only） | `InboundOrder` | `InboundOrder` |
| **inbound_detect** | `POST /inbound/detect` | 拍照入库多物识别（**MVP stub**；预留 LLM 接入） | `multipart/form-data`（字段 `file`） | `{imageId, detections[{id,label,categoryHint,confidence,bbox}]}`（bbox 归一化 [0,1]） |
| outbound | `GET/POST /outbound` · …/`{id}` · `/outbound/bulk` | 出库流水（append-only） | `OutboundOrder` | `OutboundOrder` |
| medications | `GET/POST /medications` · …/`{id}` · `/medications/bulk` | 用药计划 | `Medication` | `Medication` |
| dose_schedules | `GET/POST /dose_schedules` · …/`{id}` · `/bulk` | 排程 | `DoseSchedule` | `DoseSchedule` |
| dose_logs | `GET/POST /dose_logs` · …/`{id}` · `/bulk` | 打卡记录 | `DoseLog` | `DoseLog` |
| recipes | `GET/POST /recipes` · …/`{id}` · `/recipes/bulk` | 菜谱（内嵌 ingredients+cookableBy） | `Recipe` | `Recipe` |
| recipe_ingredients | `GET /recipes/{rid}/ingredients` · `PUT /recipes/{rid}/ingredients` | 食材（随 Recipe 维护，可独立改） | `RecipeIngredient[]` | `RecipeIngredient[]` |
| recipe_cookable_by | `GET /recipes/{rid}/cookable_by` · `PUT /recipes/{rid}/cookable_by` | 谁会做 | `RecipeCookableBy[]` | `RecipeCookableBy[]` |
| daily_meals | `GET/POST /daily_meals` · …/`{id}` · `/bulk` | 每日菜单 | `DailyMeal` | `DailyMeal` |
| memos | `GET/POST /memos` · …/`{id}` · `/memos/bulk` | 备忘录 | `Memo` | `Memo` |
| travel_plans | `GET/POST /travel_plans` · …/`{id}` · `/bulk` | 旅游计划书 | `TravelPlan` | `TravelPlan` |
| travel_days | `GET/POST /travel_days` · …/`{id}` · `/bulk` | 行程日 | `TravelDay` | `TravelDay` |
| travel_items | `GET/POST /travel_items` · …/`{id}` · `/bulk` | 行李/预算项 | `TravelItem` | `TravelItem` |
| reminder_rules | `GET/POST /reminder_rules` · …/`{id}` · `/bulk` | 提醒规则 | `ReminderRule` | `ReminderRule` |
| reminder_logs | `GET/POST /reminder_logs` · …/`{id}` · `/bulk` | 提醒日志 | `ReminderLog` | `ReminderLog` |
| **stock** | `GET /stock/levels` | 库存聚合（Σ入−Σ出） | query:`?productId=`(可选) | `{productId,name,unit,level}[]` |
| **stock** | `GET /stock/expiring` | 临期批次 | query:`?days=3` | `{product, batch, daysLeft}[]` |
| **stock** | `GET /stock/low` | 低库存 | — | `{product, level}[]` |
| **sync** | `POST /sync/pull` | 拉取 `since` 后变更 | query:`since=ISO8601` | `SyncPullResp`（见 §1.7） |
| **sync** | `POST /sync/push` | 批量 upsert | `SyncPushReq`（见 §1.7） | `{applied:int, serverNow:ISO}` |
| **health** | `GET /healthz` | 健康检查（公开，App 切网探测） | — | `{status:"ok", now, version}` |
| **reminders**(预留) | `GET /reminders/pending` | 待发提醒（供未来云函数消费） | query:`?dueBefore=` | `PendingReminder[]` |

> 说明：`bulk` 端点与 `/sync/push` 都做 upsert，但 `bulk` 用于显式 CRUD 批量；`/sync/push` 用于按 `updatedAt+version` 做 LWW 合并（含软删传播）。两者底层共用同一 upsert 逻辑。

### 1.6 库存聚合接口（不存绝对值）

库存由流水实时聚合，**服务端不持久化库存数**：

```sql
-- GET /stock/levels  （按商品）
SELECT p.id                          AS product_id,
       p.name,
       p.unit,
       COALESCE(SUM(i.qty),0)
         - COALESCE((SELECT SUM(o.qty) FROM outbound o
                     WHERE o.product_id = p.id AND o.deleted_at IS NULL),0)
         AS level
FROM products p
LEFT JOIN inbound i ON i.product_id = p.id AND i.deleted_at IS NULL
WHERE p.deleted_at IS NULL
GROUP BY p.id;
```

- **`GET /stock/expiring?days=3`**：`SELECT ... FROM stock_batches sb JOIN products p ... WHERE sb.expire_date BETWEEN now AND now+days AND sb.deleted_at IS NULL`，返回 `{product, batch, daysLeft}`。
- **`GET /stock/low`**：对 `stock/levels` 结果过滤 `level <= p.low_stock_threshold`。
- 计算全在**接口层（SQL）**，App 端只负责展示与本地调度；服务端**不缓存**聚合结果（家庭量级实时算足够快）。

### 1.7 同步协议（对齐 PRD §6.4，关键）

#### 1.7.1 拉取 `POST /sync/pull?since=<ISO8601>`

- 返回**所有同步表**中 `updated_at > since` 的记录（**含已软删记录**——其 `deletedAt` 非空，供客户端应用删除）。
- `recipe_ingredients` / `recipe_cookable_by` **内嵌在 `recipes[]` 中**返回（不作为独立 key）。
- 两个纯 join 子表不单独 pull。

```jsonc
// 响应 SyncPullResp
{
  "syncedAt": "2024-06-18T12:00:00.000Z",   // 服务端 now，作下次 since
  "changes": {
    "members":   [ { ...Member } ],
    "categories":[ { ...Category } ],
    "products":  [ { ...Product } ],
    "stockBatches":[ { ...StockBatch } ],
    "inbound":   [ { ...InboundOrder } ],
    "outbound":  [ { ...OutboundOrder } ],
    "medications":[ { ...Medication } ],
    "doseSchedules":[ { ...DoseSchedule } ],
    "doseLogs":  [ { ...DoseLog } ],
    "recipes":   [ { ...Recipe, "ingredients":[...], "cookableBy":[...] } ],
    "dailyMeals":[ { ...DailyMeal } ],
    "memos":     [ { ...Memo } ],
    "travelPlans":[ { ...TravelPlan } ],
    "travelDays":[ { ...TravelDay } ],
    "travelItems":[ { ...TravelItem } ],
    "reminderRules":[ { ...ReminderRule } ],
    "reminderLogs":[ { ...ReminderLog } ]
  }
}
```

> 客户端把 `syncedAt` 存为 `lastSyncAt`，下次 pull 用。键名用 camelCase 且与 §1.4.3 资源名对应（`stockBatches`/`doseSchedules`/`doseLogs`/`dailyMeals`/`travelPlans`/`travelDays`/`travelItems`/`reminderRules`/`reminderLogs`）。

#### 1.7.2 推送 `POST /sync/push`

```jsonc
// 请求 SyncPushReq
{
  "changes": {
    "products": [ { "id":"prd_xxx", "name":"牛奶", ..., "updatedAt":"...", "version":3, "deletedAt":null } ],
    "recipes":  [ { ..., "ingredients":[{ "productId":"prd_xxx","amount":2,"unit":"盒" }],
                       "cookableBy":["mem_aaa"] } ],
    "outbound": [ { ...OutboundOrder } ]
    // 仅含本地有变更的实体类型
  }
}
```

#### 1.7.3 合并算法（服务端）

```python
# 整行 LWW（PRD "字段级" 的家庭级务实近似，见 §四 假设）
def apply_push(entity_type, records):
    for rec in records:
        existing = db.get(entity_type, rec.id)
        if entity_type in APPEND_ONLY:          # 流水类：inbound/outbound/stock_batches/dose_schedules/dose_logs/reminder_logs
            if existing is None:
                db.insert(rec)                  # 同 id 天然无冲突，幂等
            # 已存在则跳过（append-only，不覆盖）
        else:                                   # 可编辑实体：整行 LWW
            if existing is None:
                db.insert(rec)
            elif (rec.updatedAt, rec.version) > (existing.updatedAt, existing.version):
                db.replace(existing, rec)        # 含 deletedAt → 软删传播
            # 否则保留 server 版
    # recipe 内嵌子表：先 DELETE recipe_ingredients/cookable_by WHERE recipe_id=rec.id，再批量插入 rec.ingredients/cookableBy
```

- **软删**：推送记录带 `deletedAt` 非空 → 服务端置 `deleted_at`（不硬删），pull 时回传，客户端本地同样软删。
- **冲突基**：以 `(updatedAt, version)` 比较；incoming 较新整体覆盖。同家庭低并发下等于 PRD 所述 "字段级 LWW" 的等效实现（详见 §四）。
- **幂等**：同一 `id` 重复 push 安全（append-only 跳过 / LWW 稳定）。

### 1.8 鉴权（家庭共享密钥，无商业化，无 OAuth）

- **方案（明确推荐）**：单一 **`FAMILY_TOKEN`** 环境变量（启动时注入）。所有数据路由校验 `Authorization: Bearer <FAMILY_TOKEN>`。
- 中间件/依赖（`auth.py`）：缺失或错误 → `401`。`/healthz` **公开**（仅探活，便于 App 内网探测，不泄露数据）。
- **CORS**：`CORS_ORIGINS` 环境变量（逗号分隔）默认 `"*"`（家庭内网多端含局域网 IP 直接可访问）；`allow_credentials=False`（Bearer 走 header，无需 cookie）。生产建议收窄为家庭成员设备的 origin。
- 不引入用户账号/OAuth/注册；家庭共享一把密钥即可。"我的"页配置里填同一 token 到 App 端。

```python
# auth.py 要点
from fastapi import Depends, HTTPException, Header
def require_token(authorization: str | None = Header(None),
                  cfg: Settings = Depends(get_settings)):
    if cfg.family_token and (not authorization or authorization != f"Bearer {cfg.family_token}"):
        raise HTTPException(status_code=401, detail="invalid or missing token")
```

### 1.9 职责边界（计算下沉 / 云端兜底留接口）

| 职责 | 归属 | 说明 |
|------|------|------|
| 库存聚合 / 临期 / 低库存计算 | **后端接口层（SQL）** | `GET /stock/*` 实时算，App 只展示 |
| 用药排程展开、到点提醒本地调度 | **App 端**（`LocalReminderEngine`） | 服务端不调度 |
| 提醒规则命中扫描 | **App 端**（启动/变更后 `scanAndFireRules`）+ **服务端预留** | 首版服务端不自动扫 |
| 云端 cron 兜底微信推送 | **预留** `GET /reminders/pending` | 返回到期未确认提醒，由未来云函数/WxPusher 消费；首版不实现发送 |
| 微信渠道 | **App 端** `LoggingNotificationChannel`（首版）/ `WxPusherChannel`（未来） | 后端不持有微信凭证 |

> 结论：**后端只做数据存储 + 聚合查询 + 同步合并**；所有"主动提醒"逻辑在 App，服务端仅留取数接口，避免后端外发请求、保持隐私内网化。

### 1.10 Docker 部署

**`requirements.txt`**
```
fastapi==0.111.*
uvicorn[standard]==0.30.*
sqlalchemy==2.0.*
aiosqlite==0.20.*
pydantic==2.7.*
pydantic-settings==2.3.*
```

**`Dockerfile`**（python:3.12-slim 精简）
```dockerfile
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNWRAPPED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DB_PATH=/app/data/app.db \
    PORT=8000
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
RUN mkdir -p /app/data
EXPOSE 8000
CMD ["sh","-c","uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
```

**`docker-compose.yml`**
```yaml
services:
  family-butler-backend:
    build: .
    image: family-butler-backend:latest
    container_name: family-butler-backend
    environment:
      - FAMILY_TOKEN=${FAMILY_TOKEN}          # 在家庭服务器 .env 中设定
      - CORS_ORIGINS=${CORS_ORIGINS:-*}       # 默认允许所有家庭内网端
      - DB_PATH=/app/data/app.db
      - PORT=8000
    ports:
      - "8000:8000"
    volumes:
      - ./data:/app/data                       # SQLite 单文件卷，重启不丢
    restart: unless-stopped
```

**`.dockerignore`**
```
__pycache__/
*.pyc
.git/
.venv/
data/*.db          # 不要把本地 db 打进镜像
.env
```

**`.env.example`**
```
FAMILY_TOKEN=change-me-to-a-strong-random-token
CORS_ORIGINS=*
```

**`README.md` 要点（家庭一键部署）**
```bash
# 1. 进入 backend 目录
cd backend
# 2. 配置密钥
cp .env.example .env && nano .env      # 改 FAMILY_TOKEN 为强随机串
# 3. 一键启动
docker compose up -d
# 4. 验证
curl http://<家庭服务器IP>:8000/healthz
# 5. App 端「我的 → 服务器设置」填入：
#    内网地址 http://<家庭服务器IP>:8000
#    外网地址 https://note-life.example.com   （有公网/反代时）
#    共享密钥 = 上述 FAMILY_TOKEN
```
> 镜像小（slim + 仅纯 Python 依赖）、单文件卷、重启不丢数据；首次启动自动建表 + 种子数据。

### 1.11 后端 Mermaid 图

**ER 概览（关键关系）**
```mermaid
erDiagram
    MEMBERS ||--o{ MEDICATIONS : "memberId"
    MEMBERS ||--o{ DOSE_SCHEDULES : "memberId"
    MEMBERS ||--o{ DOSE_LOGS : "memberId"
    MEMBERS ||--o{ MEMOS : "authorId"
    MEMBERS ||--o{ RECIPES : "authorId"
    MEMBERS ||--o{ RECIPE_COOKABLE_BY : "memberId"
    CATEGORIES ||--o{ PRODUCTS : "categoryId"
    PRODUCTS ||--o{ INBOUND : "productId"
    PRODUCTS ||--o{ OUTBOUND : "productId"
    PRODUCTS ||--o{ STOCK_BATCHES : "productId"
    MEDICATIONS ||--o{ DOSE_SCHEDULES : "medicationId"
    MEDICATIONS ||--o{ DOSE_LOGS : "medicationId"
    RECIPES ||--o{ RECIPE_INGREDIENTS : "recipeId"
    RECIPES ||--o{ RECIPE_COOKABLE_BY : "recipeId"
    RECIPES ||--o{ DAILY_MEALS : "recipeId"
    TRAVEL_PLANS ||--o{ TRAVEL_DAYS : "planId"
    TRAVEL_PLANS ||--o{ TRAVEL_ITEMS : "planId"
    REMINDER_RULES ||--o{ REMINDER_LOGS : "ruleId"
    INBOUND ||--o{ STOCK_BATCHES : "隐含批次"
```

**Docker 部署图**
```mermaid
flowchart TD
    App[Family Butler App\n双地址 ApiClient] -->|内网 1500ms 超时| LAN[家庭服务器\n:8000]
    App -->|回退 外网| WAN[公网/反代\n:443]
    LAN --> C[family-butler-backend\nFastAPI 容器]
    WAN --> C
    C --> V[(./data/app.db\nSQLite 单文件卷)]
    C -->|启动| S[建表 + seed]
```

---

## 二、App 联网客户端契约（供工程师改 App 端）

> 目标：在**不破坏现有数据层**前提下，让 App 能连后端、自动切内/外网、按 PRD §6.4 同步。

### 2.1 配置模型 `FamilyServerConfig`

新增 `lib/data/models/family_server_config.dart`（或存 `shared_preferences`）：

```dart
/// 家庭服务器连接配置（"我的 → 服务器设置"可编辑）。
class FamilyServerConfig {
  final String internalBaseUrl;  // 内网地址，如 http://192.168.1.20:8000
  final String externalBaseUrl;  // 外网地址，如 https://note-life.example.com
  final String healthPath;       // 探测路径，默认 '/healthz'
  final int timeoutMs;           // 内网短超时，默认 1500
  final String token;            // FAMILY_TOKEN（Bearer）

  const FamilyServerConfig({
    required this.internalBaseUrl,
    required this.externalBaseUrl,
    this.healthPath = '/healthz',
    this.timeoutMs = 1500,
    required this.token,
  });

  factory FamilyServerConfig.fromJson(Map<String, dynamic> json) => /* 标准反序列化 */;
  Map<String, dynamic> toJson() => /* 标准序列化 */;
}
```

- 持久化：`shared_preferences`（key `family_server_config`），或现有 Drift 表（二选一，优先 sp 简单）。
- UI：在 `features/mine/` 增加「服务器设置」入口（填内/外网地址 + 密钥），保存即写回。

### 2.2 `ApiClient` 双地址自动切换

新增 `lib/core/network/api_client.dart`：

```dart
/// 双地址自动切换 HTTP 客户端：优先内网（短超时）→ 失败回退外网。
class ApiClient {
  FamilyServerConfig _cfg;
  String? _activeBaseUrl;              // 记忆"当前可用地址"，减少探测
  final _http = HttpClient();          // 或 dio

  ApiClient(this._cfg);

  void updateConfig(FamilyServerConfig cfg) => _cfg = cfg;

  /// 统一请求入口。
  Future<Resp> request({
    required String method,
    required String path,
    Object? body,
  }) async {
    // ① 优先用记忆地址，否则内网
    final primary = _activeBaseUrl ?? _cfg.internalBaseUrl;
    try {
      return await _send(primary, method, path, body, _cfg.timeoutMs);
    } on TimeoutException catch (_) {
      // ② 内网超时/不可达 → 回退外网（更长超时）
      final fallback = _cfg.externalBaseUrl;
      final resp = await _send(fallback, method, path, body, _cfg.timeoutMs * 4);
      _activeBaseUrl = fallback;        // ③ 记忆当前可用地址
      return resp;
    } on SocketException catch (_) {
      final fallback = _cfg.externalBaseUrl;
      final resp = await _send(fallback, method, path, body, _cfg.timeoutMs * 4);
      _activeBaseUrl = fallback;
      return resp;
    }
  }

  /// 用 GET {baseUrl}/healthz 探测可达性。
  Future<bool> isReachable(String baseUrl) async {
    try {
      final r = await _send(baseUrl, 'GET', _cfg.healthPath, null, _cfg.timeoutMs);
      return r.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  Future<Resp> _send(String baseUrl, String method, String path, Object? body, int timeoutMs) async {
    final uri = Uri.parse('$baseUrl$path');
    final req = await _http.openUrl(method, uri);
    req.headers.add('Authorization', 'Bearer ${_cfg.token}');
    req.headers.add('Content-Type', 'application/json');
    req.persistentConnection = false;
    // 设置短超时
    final resp = await req.close().timeout(Duration(milliseconds: timeoutMs));
    // 非 2xx 视为失败（调用方据 statusCode 决定回退）
    return Resp(statusCode: resp.statusCode, body: await resp.transform(utf8.decoder).join());
  }
}
```

> 切换逻辑要点：①内网优先 + 短超时；②超时/连接失败/非 2xx → 回退外网；③记忆可用地址避免每次探测；④`isReachable` 供"服务器设置"页手动测试 & 启动时快速选址。`/healthz` 公开，无需 token 也能探活（与服务端一致）。

### 2.3 `SyncEngine` 改造

替换现有占位桩 `local_stub_sync_engine.dart` 为真实 `http_sync_engine.dart`：

```dart
/// 真实同步引擎：本地变更 push，定时/启动 pull 合并（PRD §6.4）。
class HttpSyncEngine implements SyncEngine {
  final ApiClient _api;
  final AppDatabase _db;
  HttpSyncEngine(this._api, this._db);

  @override
  Future<SyncResult> push(List<SyncEntity> changes) async {
    // 组装 {entityType: [json...]}，POST /sync/push
    // 成功 → 更新 lastSyncAt（shared_preferences）
  }

  @override
  Future<List<SyncEntity>> pull(DateTime since) async {
    // POST /sync/pull?since= → 按 entityType 合并进本地 DB（含软删）
    // 返回合并后的实体（供 UI 刷新）
  }
}
```

**改造要点**
1. **脏数据收集**：本地每个实体已有 `updatedAt`；push 时取本地 `updatedAt > lastSyncAt` 的全部行（含 `deletedAt` 非空的软删行）→ JSON 推送，**无需新增 dirty 字段**。
2. **拉取合并**：`pull(since)` 把远端记录按 `id` upsert 进本地；遇到 `deletedAt` 非空 → 本地同样软删（`base_dao` 统一 `deleted_at IS NULL` 过滤已覆盖）。
3. **离线队列**：无网络时本地改动照常落库（Drift 本地优先）；下次 `push` 自然带上（因 `updatedAt>lastSyncAt`）。失败重试：指数退避，最多 N 次。
4. **触发时机**：App 启动、`app_providers` 装配后首次同步；数据写操作后 debounce 触发；可加定时（如每 5 分钟）。

**涉及文件**

| 文件 | 改动 |
|------|------|
| `lib/data/sync/sync_engine.dart` | 保持抽象不变（`push`/`pull` 签名已对） |
| `lib/data/sync/http_sync_engine.dart` | **新增**：真实实现（替换桩） |
| `lib/data/sync/sync_queue.dart` | **新增**（可选）：离线重试队列 |
| `lib/core/network/api_client.dart` | **新增**：双地址 `ApiClient`（§2.2） |
| `lib/data/models/family_server_config.dart` | **新增**：服务器配置模型（§2.1） |
| `lib/providers/app_providers.dart` | `syncEngineProvider` 由 `LocalStubSyncEngine` → `HttpSyncEngine`；注入 `ApiClient` + `FamilyServerConfig` |
| `lib/data/local_db/daos/base_dao.dart` | 增加 `watchDirtySince(since)` / `upsertFromRemote(json)` 通用方法 |
| `lib/data/models/daily_meal.dart` `travel_day.dart` `travel_item.dart` `reminder_log.dart` | **补 `SyncEntity` mixin**（+ `createdAt/updatedAt/version/deletedAt` 默认值），与后端 4 表扩展对齐 |
| `lib/features/mine/*` | 增加「服务器设置」页（填内/外网地址 + 密钥，存 `FamilyServerConfig`） |
| `lib/data/repositories/*` | 写操作后触发 `ref.read(syncEngineProvider).push(...)`（经 Notifier） |

### 2.4 通知 / 提醒

- **首版后端不接真实微信**：App 端继续用 `LoggingNotificationChannel`（本地日志代替微信），全链路跑通无副作用。
- **未来承接（可选）**：后端预留 `GET /reminders/pending?dueBefore=<ISO>` 返回到期未确认提醒（`{ruleId, type, memberId, title, body, dueAt}[]`），由外部/未来云函数经 `WxPusherChannel`/`GroupBotChannel` 消费下发。App 端 `ReminderDispatcher` 不变（仍本地调度 + 本地日志）。
- 隐私：服务端**不持有任何微信凭证、不外发请求**，符合"家庭内网、无商业化"定位。

### 2.5 App 同步时序图（Mermaid）

```mermaid
sequenceDiagram
    actor U as 用户
    participant UI as 功能页/Notifier
    participant SE as HttpSyncEngine
    participant API as ApiClient
    participant S as 后端 /sync
    participant DB as App DB(Drift)

    U->>UI: 写一笔（入库/备忘…）
    UI->>DB: 本地 upsert（updatedAt=now, version+1）
    UI->>SE: push(本地脏数据)
    SE->>API: POST /sync/push（先内网）
    alt 内网超时/失败
        API->>API: 回退外网
    end
    API->>S: 批量 upsert（LWW 合并）
    S-->>API: {applied, serverNow}
    API-->>SE: 成功
    SE->>SE: 存 lastSyncAt=serverNow

    Note over SE,DB: 启动 / 定时
    SE->>API: POST /sync/pull?since=lastSyncAt
    API->>S: 拉取 since 后全部变更
    S-->>API: SyncPullResp(changes)
    API-->>SE: 变更集
    loop 每个实体
        SE->>DB: upsert / 软删（deletedAt 非空）
    end
    SE-->>UI: 刷新数据流
```

---

## 三、给主理人的关键结论摘要

1. **端点清单**：18 个资源路由（CRUD + `/bulk` 批量 upsert）+ `POST /sync/pull|push` + `GET /stock/{levels,expiring,low}` 聚合 + 公开 `GET /healthz` + 预留 `GET /reminders/pending`。
2. **同步协议**：`pull?since=` 按 `updatedAt` 拉全量变更（含软删）；`push` 批量 upsert；**整行 LWW（`updatedAt+version`）**，流水类 append-only 并集，软删走 `deletedAt`；`recipe_ingredients`/`recipe_cookable_by` 内嵌在 `recipes` 中同步。
3. **鉴权方案**：单一家庭共享密钥 `FAMILY_TOKEN`（Bearer），无 OAuth/账号；`/healthz` 公开探活，其余全鉴权；CORS 默认 `*` 允许家庭多端。
4. **Docker 要点**：`python:3.12-slim` 精简镜像；`docker-compose.yml` 挂 `./data` 卷（SQLite 单文件重启不丢）、注入 `FAMILY_TOKEN`、`restart: unless-stopped`；`docker compose up -d` 即跑，首启自动建表+种子。
5. **ApiClient 切换逻辑**：优先内网（短超时 1500ms）→ 超时/连接失败/非 2xx 自动回退外网（长超时）→ 记忆当前可用地址；`isReachable` 用 `GET /healthz` 探测。
6. **改造涉及文件**：新增 `api_client.dart`/`family_server_config.dart`/`http_sync_engine.dart`（替换 `local_stub_sync_engine.dart`）；改 `app_providers.dart`（换 SyncEngine）、`base_dao.dart`（加远端 upsert）、`features/mine/*`（服务器设置页）；并给 `DailyMeal/TravelDay/TravelItem/ReminderLog` 4 个模型**补 `SyncEntity`** 以对齐后端同步列。
7. **字段零错位铁律**：后端 Pydantic 字段全 camelCase 与 App `fromJson` 一一对应；`num`→数值、`TimeOfDay`→`"HH:mm"`、`DateTime`→UTC ISO `Z`、枚举值同 `.name`——App 端可直接 `fromJson` 无需适配层。

---

## 四、待明确 / 设计假设

1. **"字段级 LWW" 的务实近似**：PRD §6.4 写"字段级 last-write-wins"，但单家庭低并发场景下，本设计采用**整行 LWW（比较 `updatedAt+version`，较新整体覆盖）**——等价于字段级语义且**无需逐字段时间戳存储**。若未来确实需要逐字段粒度，可在表加 `field_versions JSON` 列扩展；当前不实现。
2. **4 个模型需补 `SyncEntity`**：`DailyMeal`/`TravelDay`/`TravelItem`/`ReminderLog` 当前 App 仅带 `id` 无时间戳；为统一同步，后端在这 4 表增加 `createdAt/updatedAt/version/deletedAt`，并要求 App 端补 mixin（纯增量改动）。
3. **`recipe_ingredients`/`recipe_cookable_by` 无 id**：作为 Recipe 子表，采用复合主键 `(recipeId, productId)` / `(recipeId, memberId)`，同步时随 Recipe 内嵌推送（先删后插），不单独 pull。
4. **`num` 统一用 `float`（REAL）**：App `num` 可为 int/double；JSON 数值直读，SQLite 存 REAL，展示层按需要格式化。
5. **库存计算不下推客户端**：服务端 `GET /stock/*` 实时 SQL 聚合；App 只展示，保证多端库存一致。
6. **微信/云函数首版不做**：后端仅留 `GET /reminders/pending` 取数接口；App 端维持 `LoggingNotificationChannel`。

*文档结束 · 后端工程师据本设计 + 字段对齐表实现 `backend/`；App 工程师据 §二 改造客户端。*
