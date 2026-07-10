# 综合家庭管家（Family Butler）后端

家庭内部使用、**无商业化**、数据本地优先、隐私内网化的轻量后端。
技术栈：**Python FastAPI + 同步 SQLAlchemy + SQLite（单文件）**。

- 18 个资源路由（CRUD + `/bulk` 批量 upsert）
- `/sync/pull` + `/sync/push`（整行 LWW 合并 + 软删传播）
- `/stock/levels`、`/stock/expiring`、`/stock/low`（库存实时聚合，**不存绝对值**）
- `/healthz`（公开探活，供 App 双地址自动切换）
- `/reminders/pending`（预留，首版返回待发提醒列表）

字段严格对齐 App 端 `lib/data/models/*`（`camelCase`、`num`→数值、`DateTime`→UTC ISO 以 `Z` 结尾、枚举用 `.name`），App 端 `fromJson` 可直接读取，无需适配层。

---

## 一、本地运行（开发 / 调试）

> 需要 Python 3.12+（本环境验证使用 3.13）。

```bash
# 1. 进入项目目录
cd note_life_backend

# 2. 创建虚拟环境并安装依赖
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. （可选）设置家庭共享密钥；不设置则关闭鉴权（仅调试）
export FAMILY_TOKEN="你的强随机令牌"
# Windows PowerShell: $env:FAMILY_TOKEN="你的强随机令牌"

# 4. 启动（首次启动自动建表 + 种子数据）
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 5. 验证
curl http://127.0.0.1:8000/healthz
```

- 数据库默认位于 `app/data/app.db`（首次运行自动创建目录）。
- 交互式文档：`http://127.0.0.1:8000/docs`

---

## 二、Docker 一键部署（家庭服务器）

```bash
cd note_life_backend

# 1. 配置密钥
cp .env.example .env
# 编辑 .env，将 FAMILY_TOKEN 改为强随机串（如 `openssl rand -hex 24`）

# 2. 一键启动
docker compose up -d

# 3. 验证
curl http://<家庭服务器IP>:8000/healthz

# 4. 查看日志 / 停止
docker compose logs -f
docker compose down
```

- SQLite 数据挂在 `./data` 卷，重启不丢。
- 所有数据请求需携带 `Authorization: Bearer <FAMILY_TOKEN>`；`/healthz` 公开。

---

## 三、App 端「我的 → 服务器设置」

填入：
- 内网地址：`http://<家庭服务器IP>:8000`
- 外网地址：`https://note-life.example.com`（有公网/反代时）
- 共享密钥：与 `FAMILY_TOKEN` 一致

App 的 `ApiClient` 会优先内网（短超时 1500ms），失败自动回退外网，并用 `/healthz` 探测可达性。

---

## 四、运行测试

```bash
pip install pytest httpx
pytest -q
```

测试覆盖：① `/healthz` 200；② 无 token 访问受保护端点 401；③ 带 token `push` 一条成员后 `pull` 能拉回；④ `/stock/levels` 聚合（种子数据 `牛奶`：入库 10 − 出库 3 = 7）。

> 若本环境未联网导致依赖安装失败：代码已通过静态校验，请在可联网环境执行
> `pip install -r requirements.txt pytest httpx && pytest -q`。

---

## 五、端点速览

| 资源 | 路径 | 说明 |
|------|------|------|
| 成员 | `/members` (+`/bulk`) | CRUD + 批量 |
| 分类 | `/categories` (+`/bulk`) | CRUD + 批量 |
| 商品 | `/products` (+`/bulk`) | CRUD + 批量 |
| 库存批次 | `/stock_batches` (+`/bulk`) | CRUD + 批量 |
| 入库 | `/inbound` (+`/bulk`) | 流水 append-only |
| 出库 | `/outbound` (+`/bulk`) | 流水 append-only |
| 用药 | `/medications` (+`/bulk`) | CRUD + 批量 |
| 排程 | `/dose_schedules` (+`/bulk`) | CRUD + 批量 |
| 打卡 | `/dose_logs` (+`/bulk`) | CRUD + 批量 |
| 菜谱 | `/recipes` (+`/bulk`) | 内嵌 ingredients/cookableBy |
| 食材 | `/recipes/{id}/ingredients` | GET/PUT |
| 会做 | `/recipes/{id}/cookable_by` | GET/PUT |
| 每日菜单 | `/daily_meals` (+`/bulk`) | CRUD + 批量 |
| 备忘 | `/memos` (+`/bulk`) | CRUD + 批量 |
| 旅游计划 | `/travel_plans` (+`/bulk`) | CRUD + 批量 |
| 行程日 | `/travel_days` (+`/bulk`) | CRUD + 批量 |
| 清单项 | `/travel_items` (+`/bulk`) | CRUD + 批量 |
| 提醒规则 | `/reminder_rules` (+`/bulk`) | CRUD + 批量 |
| 提醒日志 | `/reminder_logs` (+`/bulk`) | CRUD + 批量 |
| 库存 | `/stock/levels`、`/stock/expiring`、`/stock/low` | 实时聚合 |
| 同步 | `POST /sync/pull?since=`、`POST /sync/push` | LWW 合并 |
| 提醒 | `GET /reminders/pending` | 预留 |
| 探活 | `GET /healthz` | 公开 |

---

## 六、设计说明 / 与蓝图的偏差

- **同步 SQLAlchemy**：蓝图建议 `aiosqlite` 异步，但本实现按任务要求使用同步
  `SQLAlchemy`（`connect_args={"check_same_thread": False}`），并精简依赖
  （不引入 `aiosqlite`/`pydantic-settings`，配置用 `os.environ`），更易在家庭
  环境落地。若需异步，可将 `db.py` 引擎替换为 `aiosqlite` 并改用 `async` 会话。
- **4 张扩展表**：`daily_meals` / `travel_days` / `travel_items` / `reminder_logs`
  在后端补 `created_at/updated_at/version/deleted_at` 列，统一同步协议（与蓝图 §1.4.1 一致）。
- **库存不存绝对值**：`/stock/*` 全部由 `Σ入库 − Σ出库` 实时聚合。
- **无外发 / 无第三方**：后端不持有微信凭证、不接分析埋点、不做主动调度。
- **首版不接微信**：`/reminders/pending` 仅返回待发列表，供未来云函数消费。
