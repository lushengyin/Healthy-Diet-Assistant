# AI 饮食教练开发文档

> 版本：v0.1  
> 日期：2026-05-01  
> 作者：Codex  
> 定位：独立开发者变现优先版工程落地方案  
> 参考文档：[AI饮食教练_产品需求文档.md](./AI饮食教练_产品需求文档.md)

---

## 1. 文档目标

本文档从资深架构师视角，将 PRD 转换为可执行的工程方案，目标是在 4 周内完成一个可内测、可收费、可迭代的 MVP。

第一版不追求功能大而全，只验证核心商业闭环：

> 用户是否愿意为“低成本饮食记录 + AI 饮食趋势分析 + 个性化改善建议”付费。

---

## 2. MVP 范围

### 2.1 第一版必须实现

| 模块 | 功能 | 优先级 |
|------|------|--------|
| 用户体系 | 微信登录、用户资料、目标设置 | P0 |
| 饮食记录 | 文本输入、AI 解析、结构化入库 | P0 |
| 即时反馈 | 每次记录后返回营养估算和建议 | P0 |
| 今日总结 | 当日饮食汇总、健康分、建议 | P0 |
| 3 天趋势诊断 | 连续记录后的趋势洞察 | P0 |
| 会员系统 | 免费额度、Pro 权限、订阅状态 | P0 |
| 支付 | 微信支付下单、回调、订单状态 | P0 |
| 周报 | Pro 用户查看完整周报 | P1 |
| AI 问答 | 免费限额、Pro 扩展 | P1 |
| 提醒 | 固定时间订阅消息 | P1 |

### 2.2 第一版明确不做

| 功能 | 不做原因 |
|------|----------|
| 拍照识别 | 成本和准确率不稳定，放到 V1.1 |
| 语音输入 | 不是验证付费的必要功能 |
| 家庭模式 | 用户模型复杂度增加 |
| 儿童营养 | 合规和信任成本更高 |
| 慢病饮食 | 容易触碰医疗建议边界 |
| 社区/挑战 | 冷启动阶段没有网络效应 |
| 复杂规则引擎 | 先用固定提醒和简单判断 |

---

## 3. 总体架构

### 3.1 架构原则

1. 单体优先：MVP 阶段不做微服务。
2. 业务闭环优先：记录、分析、付费优先于复杂工程设计。
3. AI 可替换：封装模型适配层，避免绑定单一供应商。
4. 数据可分析：关键 AI 输出拆字段，不能只存 JSON。
5. 合规先行：健康建议必须保持“生活建议”边界。

### 3.2 系统架构图

```text
微信小程序
  |
  | HTTPS
  v
Nginx / 云负载均衡
  |
  v
FastAPI 单体服务
  |
  |-- Auth 模块
  |-- User/Profile 模块
  |-- Food Record 模块
  |-- AI Engine 模块
  |-- Report 模块
  |-- Subscription 模块
  |-- Payment 模块
  |-- Notification 模块
  |
  |------------------> PostgreSQL
  |------------------> Redis
  |------------------> LLM Provider
  |------------------> 微信支付 / 微信订阅消息
```

### 3.3 技术选型

| 层级 | 技术 | 说明 |
|------|------|------|
| 小程序 | 微信小程序原生 | 支付、登录、订阅消息最顺 |
| 后端 | Python 3.12 + FastAPI | 开发效率高，适合 AI 集成 |
| ORM | SQLAlchemy 2.0 async | 类型清晰，异步生态成熟 |
| 迁移 | Alembic | 数据库版本管理 |
| 数据库 | PostgreSQL 15+ | JSONB、索引、事务能力强 |
| 缓存 | Redis 7+ | 限流、额度、任务锁、缓存 |
| 任务 | APScheduler 起步，Celery 后续 | MVP 先轻量实现 |
| AI | DeepSeek 优先，多模型适配 | 成本低，中文能力较好 |
| 部署 | Docker Compose + ECS | 独立开发者维护成本低 |
| 日志 | structlog / loguru | 结构化日志便于排查 |
| 监控 | Sentry + 云监控 | 早期够用 |

---

## 4. 后端工程结构

建议目录：

```text
backend/
├── app/
│   ├── main.py
│   ├── api/
│   │   └── v1/
│   │       ├── auth.py
│   │       ├── users.py
│   │       ├── food_records.py
│   │       ├── reports.py
│   │       ├── chat.py
│   │       ├── subscriptions.py
│   │       └── payments.py
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── errors.py
│   │   ├── logging.py
│   │   └── rate_limit.py
│   ├── db/
│   │   ├── session.py
│   │   └── base.py
│   ├── models/
│   ├── schemas/
│   ├── services/
│   ├── ai/
│   │   ├── provider.py
│   │   ├── schemas.py
│   │   ├── prompts.py
│   │   ├── food_parser.py
│   │   └── report_generator.py
│   ├── tasks/
│   └── utils/
├── alembic/
├── tests/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── .env.example
```

### 4.1 模块职责

| 模块 | 职责 |
|------|------|
| `auth` | 微信登录、JWT、会话 |
| `users` | 用户资料、目标、偏好 |
| `food_records` | 饮食记录创建、查询、修改、删除 |
| `ai` | 模型调用、Prompt、JSON 校验、降级 |
| `reports` | 日报、3 天诊断、周报 |
| `subscriptions` | 免费额度、会员状态、权益判断 |
| `payments` | 微信支付下单、回调、订单状态 |
| `notifications` | 订阅消息、提醒日志 |

---

## 5. 数据库设计

### 5.1 核心实体

```text
users
user_profiles
food_records
daily_reports
weekly_reports
subscriptions
payment_orders
ai_call_logs
notification_logs
user_feedback
```

### 5.2 表设计建议

#### users

```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    wx_openid VARCHAR(128) UNIQUE NOT NULL,
    wx_unionid VARCHAR(128),
    nickname VARCHAR(64),
    avatar_url TEXT,
    status VARCHAR(16) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

#### user_profiles

```sql
CREATE TABLE user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id),
    gender VARCHAR(16),
    age INTEGER,
    height_cm DECIMAL(5,1),
    weight_kg DECIMAL(5,1),
    goal VARCHAR(32) NOT NULL DEFAULT 'healthy_diet',
    activity_level VARCHAR(32),
    allergies JSONB NOT NULL DEFAULT '[]',
    preferences JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

#### food_records

```sql
CREATE TABLE food_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    meal_type VARCHAR(16) NOT NULL,
    raw_text TEXT NOT NULL,
    parsed_foods JSONB NOT NULL DEFAULT '[]',
    nutrition JSONB NOT NULL DEFAULT '{}',
    calories_est INTEGER,
    protein_est DECIMAL(8,2),
    carbs_est DECIMAL(8,2),
    fat_est DECIMAL(8,2),
    fiber_est DECIMAL(8,2),
    health_score INTEGER,
    ai_confidence DECIMAL(3,2),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_food_records_user_recorded_at
ON food_records(user_id, recorded_at DESC);
```

#### daily_reports

```sql
CREATE TABLE daily_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    report_date DATE NOT NULL,
    score INTEGER,
    summary JSONB NOT NULL DEFAULT '{}',
    nutrition JSONB NOT NULL DEFAULT '{}',
    highlights JSONB NOT NULL DEFAULT '[]',
    concerns JSONB NOT NULL DEFAULT '[]',
    suggestions JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, report_date)
);
```

#### weekly_reports

```sql
CREATE TABLE weekly_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    week_start DATE NOT NULL,
    week_end DATE NOT NULL,
    score INTEGER,
    content JSONB NOT NULL DEFAULT '{}',
    markdown TEXT,
    is_pro_only BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, week_start)
);
```

#### subscriptions

```sql
CREATE TABLE subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id),
    plan VARCHAR(16) NOT NULL DEFAULT 'free',
    status VARCHAR(16) NOT NULL DEFAULT 'active',
    started_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

#### payment_orders

```sql
CREATE TABLE payment_orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    order_no VARCHAR(64) UNIQUE NOT NULL,
    plan VARCHAR(16) NOT NULL,
    amount_cents INTEGER NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    wx_prepay_id VARCHAR(128),
    wx_transaction_id VARCHAR(128),
    paid_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

#### ai_call_logs

```sql
CREATE TABLE ai_call_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    scene VARCHAR(32) NOT NULL,
    model_name VARCHAR(64) NOT NULL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    latency_ms INTEGER,
    request_payload JSONB,
    response_payload JSONB,
    success BOOLEAN NOT NULL DEFAULT true,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_ai_call_logs_user_created_at
ON ai_call_logs(user_id, created_at DESC);
```

---

## 6. API 设计

### 6.1 通用约定

#### 鉴权

除微信登录和支付回调外，所有接口都需要 `Authorization: Bearer <token>`。

#### 响应格式

```json
{
  "code": 0,
  "message": "ok",
  "data": {}
}
```

#### 错误码

| code | 含义 |
|------|------|
| 0 | 成功 |
| 40001 | 参数错误 |
| 40101 | 未登录或 token 失效 |
| 40301 | 权限不足或 Pro 权益不足 |
| 42901 | 免费额度已用完 |
| 50001 | 系统错误 |
| 50002 | AI 服务暂不可用 |

### 6.2 用户与登录

```http
POST /api/v1/auth/wechat-login
```

请求：

```json
{
  "code": "wx_login_code"
}
```

响应：

```json
{
  "token": "jwt",
  "is_new_user": true,
  "user": {
    "id": "uuid",
    "nickname": "用户"
  }
}
```

```http
GET /api/v1/me
PUT /api/v1/me/profile
```

### 6.3 饮食记录

```http
POST /api/v1/food-records
```

请求：

```json
{
  "text": "中午吃了黄焖鸡米饭，加了个卤蛋",
  "meal_type": "lunch",
  "recorded_at": "2026-05-01T12:30:00+08:00"
}
```

响应：

```json
{
  "record_id": "uuid",
  "meal_type": "lunch",
  "foods": [
    {
      "name": "黄焖鸡米饭",
      "amount": "一份",
      "calories_est": 650
    }
  ],
  "nutrition": {
    "calories": 725,
    "protein": 35,
    "carbs": 92,
    "fat": 24
  },
  "feedback": {
    "summary": "这顿主食偏多，蛋白质还不错。",
    "suggestion": "晚餐可以多吃蔬菜，主食减半。"
  }
}
```

其他接口：

```http
GET /api/v1/food-records/today
GET /api/v1/food-records?start_date=2026-05-01&end_date=2026-05-07
GET /api/v1/food-records/{id}
PUT /api/v1/food-records/{id}
DELETE /api/v1/food-records/{id}
```

### 6.4 报告

```http
GET /api/v1/reports/daily?date=2026-05-01
POST /api/v1/reports/daily/generate
GET /api/v1/reports/diagnosis/three-days
GET /api/v1/reports/weekly/current
```

周报接口需要 Pro 权限，免费用户只返回简版摘要和升级提示。

### 6.5 AI 问答

```http
POST /api/v1/ai/chat
```

请求：

```json
{
  "question": "我今天蛋白质吃够了吗？"
}
```

服务端需要携带用户今日记录和目标信息进入上下文。

### 6.6 订阅与支付

```http
GET /api/v1/subscription/status
POST /api/v1/payment/create-order
POST /api/v1/payment/wechat-notify
GET /api/v1/payment/orders/{order_no}
```

---

## 7. AI 设计

### 7.1 AI 调用场景

| 场景 | scene | 实时性 | 是否需要入库 |
|------|-------|--------|--------------|
| 食物解析 | `food_parse` | 高 | 是 |
| 即时反馈 | `meal_feedback` | 高 | 是 |
| 日报生成 | `daily_report` | 中 | 是 |
| 3 天诊断 | `three_day_diagnosis` | 中 | 是 |
| 周报生成 | `weekly_report` | 低 | 是 |
| 饮食问答 | `chat` | 高 | 可选 |

### 7.2 模型适配层

所有模型调用统一走 `LLMProvider`：

```python
class LLMProvider:
    async def generate_json(
        self,
        *,
        scene: str,
        messages: list[dict],
        schema: type,
        user_id: str | None = None,
    ) -> dict:
        ...
```

要求：

- 支持超时控制。
- 支持失败重试 1 次。
- 支持 JSON 校验失败后的修复重试。
- 记录 `ai_call_logs`。
- 支持模型切换。

### 7.3 食物解析输出 Schema

```json
{
  "meal_type": "lunch",
  "foods": [
    {
      "name": "黄焖鸡米饭",
      "amount": "一份",
      "amount_est": "约600g",
      "components": ["米饭", "鸡肉", "土豆", "汤汁"],
      "calories_est": 650,
      "protein_est": 28,
      "carbs_est": 85,
      "fat_est": 22,
      "fiber_est": 3,
      "tags": ["高碳水", "外卖"],
      "health_note": "主食和油脂偏高"
    }
  ],
  "total_nutrition": {
    "calories": 650,
    "protein": 28,
    "carbs": 85,
    "fat": 22,
    "fiber": 3
  },
  "feedback": {
    "summary": "这顿能量偏高，蛋白质还不错。",
    "suggestion": "晚餐建议多吃蔬菜，主食减半。"
  },
  "confidence": 0.82,
  "need_clarification": false,
  "clarification_question": null
}
```

### 7.4 降级策略

| 异常 | 处理 |
|------|------|
| 模型超时 | 返回“已先记录原文，稍后补充分析” |
| JSON 解析失败 | 自动重试 1 次 |
| 二次失败 | 原文入库，营养字段为空 |
| 额度不足 | 免费用户提示升级，Pro 用户提示稍后重试 |
| 模型供应商异常 | 切换备用模型 |

### 7.5 安全边界

AI 输出必须遵守：

- 不做疾病诊断。
- 不给治疗方案。
- 不承诺减重结果。
- 不鼓励极端节食、催吐、断食。
- 涉及疾病、孕产、儿童、慢病时，提示咨询医生或专业营养师。

---

## 8. 会员与额度

### 8.1 免费额度

| 权益 | 免费版 | Pro |
|------|--------|-----|
| 饮食记录 | 每天 3 次 | 不限 |
| AI 问答 | 每天 1 次 | 每天 20 次 |
| 历史记录 | 3 天 | 不限 |
| 今日总结 | 基础版 | 完整版 |
| 3 天诊断 | 简版 | 完整版 |
| 周报 | 不可见/预览 | 可见 |

### 8.2 权限判断

后端以服务端权限为准，小程序前端只做展示控制。

关键判断点：

- 创建饮食记录前检查当日免费次数。
- AI 问答前检查当日问答次数。
- 查询周报前检查 Pro 状态。
- 查询历史记录时限制免费用户日期范围。

### 8.3 Redis 额度 Key

```text
quota:food_record:{user_id}:{yyyyMMdd}
quota:chat:{user_id}:{yyyyMMdd}
```

每日自然过期。

---

## 9. 支付设计

### 9.1 支付流程

```text
用户点击购买 Pro
  ↓
后端创建 payment_orders
  ↓
调用微信支付 JSAPI 下单
  ↓
返回 prepay 信息给小程序
  ↓
小程序发起支付
  ↓
微信回调后端 notify
  ↓
后端验签、更新订单
  ↓
开通或延长 subscription
```

### 9.2 关键要求

- 支付回调必须验签。
- 回调处理必须幂等。
- 订单状态只能按合法状态机流转。
- 支付成功后再开通会员。
- 金额必须以后端订单金额为准，不能信任前端。

### 9.3 订单状态

```text
pending -> paid
pending -> cancelled
paid -> refunded
```

---

## 10. 小程序页面

### 10.1 页面列表

```text
pages/
├── index              # 首页：今日概览 + 快捷记录
├── onboarding         # 初始目标设置
├── record             # 饮食记录输入
├── record-detail      # 单条记录详情
├── daily-report       # 今日总结
├── three-day-report   # 3 天诊断
├── weekly-report      # 周报
├── chat               # AI 问答
├── subscription       # 会员订阅
├── profile            # 个人中心
└── settings           # 设置
```

### 10.2 首页信息架构

首页只放最关键的信息：

- 今日健康分
- 快捷记录输入框
- 今日三餐记录状态
- 今日建议
- 周报/3 天诊断入口
- Pro 权益入口

### 10.3 关键交互原则

- 记录饮食不超过 3 步。
- AI 分析超过 2 秒时展示加载状态。
- 所有营养数据都标注“估算”。
- 付费提示只在关键节点出现。
- 免费用户也要得到基础价值，避免一上来就被拦住。

---

## 11. 定时任务

### 11.1 MVP 任务

| 任务 | 时间 | 说明 |
|------|------|------|
| daily_report_job | 每天 21:00 | 为活跃用户生成日报 |
| weekly_report_job | 周日 20:00 | 为 Pro 用户生成周报 |
| reminder_job | 每天 12:00 / 18:00 | 固定提醒记录 |
| quota_cleanup_job | 每天 00:10 | 可选，Redis 自动过期即可 |

### 11.2 任务锁

使用 Redis 分布式锁避免多实例重复执行：

```text
lock:job:daily_report:{date}
lock:job:weekly_report:{week_start}
```

---

## 12. 安全与合规

### 12.1 数据安全

- 用户 token 使用短期 JWT + 服务端刷新策略。
- 敏感配置全部放 `.env`，禁止提交仓库。
- 数据库只开放内网访问。
- 生产环境启用 HTTPS。
- 关键操作记录日志，但不在日志中打印完整用户隐私。

### 12.2 隐私合规

上线前必须准备：

- 用户协议
- 隐私政策
- 个人信息收集清单
- 健康相关信息授权说明
- 账号注销能力
- 饮食记录删除能力

### 12.3 内容合规

产品统一表述为：

- 饮食记录
- 营养估算
- 健康生活建议
- 饮食习惯分析

避免表述：

- 治疗
- 诊断
- 医生级建议
- 慢病管理
- 保证减重
- 精准热量

---

## 13. 部署方案

### 13.1 MVP 部署拓扑

```text
腾讯云/阿里云 ECS
  ├── Nginx
  ├── FastAPI container
  ├── APScheduler worker container
  ├── PostgreSQL
  └── Redis
```

早期可以单机部署，等有稳定用户后再拆云数据库和独立 Redis。

### 13.2 环境划分

| 环境 | 用途 |
|------|------|
| local | 本地开发 |
| staging | 小程序体验版、支付沙箱、内测 |
| production | 正式用户 |

### 13.3 必需环境变量

```env
APP_ENV=local
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/diet_coach
REDIS_URL=redis://localhost:6379/0
JWT_SECRET=change-me
WECHAT_APP_ID=
WECHAT_APP_SECRET=
WECHAT_PAY_MCH_ID=
WECHAT_PAY_API_V3_KEY=
WECHAT_PAY_CERT_SERIAL_NO=
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=
```

---

## 14. 日志与监控

### 14.1 关键日志

- 用户登录失败
- AI 调用失败
- AI JSON 校验失败
- 支付回调失败
- 订单状态异常
- 订阅开通失败
- 定时任务执行失败

### 14.2 关键指标

| 指标 | 说明 |
|------|------|
| food_record_create_success_rate | 饮食记录成功率 |
| ai_parse_latency_ms | AI 解析耗时 |
| ai_parse_fail_rate | AI 解析失败率 |
| payment_success_rate | 支付成功率 |
| daily_active_users | 日活 |
| three_day_retention | 3 天留存 |
| paid_conversion_rate | 付费转化率 |

---

## 15. 测试策略

### 15.1 单元测试

优先覆盖：

- 会员额度判断
- 饮食记录创建
- AI JSON 校验
- 报告生成逻辑
- 支付回调幂等

### 15.2 集成测试

关键链路：

```text
微信登录 -> 设置目标 -> 创建饮食记录 -> AI 解析 -> 入库 -> 获取今日总结
```

```text
创建订单 -> 模拟支付回调 -> 开通 Pro -> 查询周报
```

### 15.3 人工测试清单

- 新用户首次进入是否能完成目标设置。
- 用户输入模糊饮食是否能追问或降级。
- 免费用户超过记录次数是否被正确限制。
- Pro 用户权益是否即时生效。
- 支付回调重复通知是否不会重复延长会员。

---

## 16. 开发里程碑

### 第 1 周：后端核心闭环

交付：

- FastAPI 项目骨架
- PostgreSQL / Redis 初始化
- 用户登录
- 用户目标设置
- 饮食记录 API
- AI 食物解析
- AI 调用日志

验收：

```text
输入一句饮食描述，后端能返回结构化解析、即时建议，并成功入库。
```

### 第 2 周：小程序核心体验

交付：

- 首页
- Onboarding
- 记录页
- 今日记录
- 今日总结
- 基础个人中心

验收：

```text
用户可以从小程序完成注册、目标设置、记录一餐、查看今日反馈。
```

### 第 3 周：商业化闭环

交付：

- 会员状态
- 免费额度限制
- 订阅页
- 微信支付下单
- 支付回调
- Pro 权限解锁

验收：

```text
用户可以完成购买 Pro，并在支付后立即获得会员权益。
```

### 第 4 周：报告与内测

交付：

- 3 天趋势诊断
- 周报
- 固定提醒
- 基础埋点
- 错误监控
- 内测反馈表

验收：

```text
30-50 名种子用户可以连续使用，产品能记录关键留存和付费指标。
```

---

## 17. 主要风险与架构应对

| 风险 | 应对 |
|------|------|
| 用户不愿持续记录 | 降低记录成本，3 天后给明显反馈 |
| AI 解析不准 | 标注估算，支持用户编辑，记录纠错 |
| 支付资质未准备 | 先做 H5/微信群手动收款验证 |
| 微信审核受阻 | 避免医疗表述，提前准备协议和隐私政策 |
| AI API 不稳定 | Provider 层支持备用模型 |
| 成本失控 | 记录 token、限制免费额度、缓存报告 |
| 技术范围膨胀 | 严格遵守 MVP 不做清单 |

---

## 18. 待确认事项

这些事项会影响正式开发顺序：

1. 是否已有个体工商户或公司主体，用于申请微信支付商户号？
2. 第一版目标用户是否锁定为“减脂外卖党”？
3. 第一版是否接受只做文本记录，不做语音和拍照？
4. 是否优先做微信小程序正式版，还是先做 H5/网页内测版？
5. Pro 价格采用 ¥19.9/月 + ¥99/年，还是先用早鸟价 ¥49/年？

---

## 19. 下一步建议

建议先完成 3 个工程前置动作：

1. 创建后端项目骨架：FastAPI、SQLAlchemy、Alembic、PostgreSQL、Redis。
2. 创建小程序项目骨架：首页、记录页、目标设置页。
3. 先打通最小链路：文本记录 -> AI 解析 -> 入库 -> 返回建议。

当最小链路跑通后，再接会员、支付、周报。这样可以最快看到产品是否“有用”，也最容易开始拉人内测。
