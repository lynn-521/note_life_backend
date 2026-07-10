# 综合家庭管家（Family Butler）· 后端文档索引

本目录汇总 **后端（Python FastAPI + SQLite）** 的产品与架构文档。App 端相关文档见 `note_life_app/docs/`。

## 文档清单

| 文档 | 说明 |
|------|------|
| [PRD.md](./PRD.md) | 产品需求文档《家庭管家产品设计 v0.1》—— 同步协议、库存聚合、通知策略的总源头 |
| [architecture.md](./architecture.md) | 后端架构设计 + App 联网客户端契约（FastAPI + SQLite、Docker 部署、双地址切网） |

## 部署速览（详见 `architecture.md` §一）

- **技术栈**：Python FastAPI + SQLAlchemy + SQLite（单文件 `./data/app.db`），零外部依赖
- **部署**：`docker compose up -d`（镜像 `python:3.12-slim`，挂 `./data` 卷，`restart: unless-stopped`）
- **鉴权**：家庭共享密钥 `FAMILY_TOKEN`（Bearer）；`/healthz` 公开探活
- **同步**：`POST /sync/pull?since=` 拉变更、`POST /sync/push` 批量 upsert（整行 LWW + 软删传播）
- **库存**：`GET /stock/levels|expiring|low` 实时聚合（**不存绝对值**）

## 本地开发 / 测试

```bash
python -m venv .venv && pip install -r requirements.txt pytest httpx
uvicorn app.main:app --port 8000        # 访问 /docs
pytest -q                               # 14 用例全过
```

## 配套资源

- App 端架构：`note_life_app/docs/architecture.md`
- 设计原型：`prototype/`（研发期产出，不在本仓库）

---

> 维护说明：PRD 与 `note_life_app/docs/PRD.md` 内容一致，以 `note_life_app` 仓库 `docs/PRD.md` 为更新源。
