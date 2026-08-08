# 刷题助手（examapp）

一款**单机部署**的刷题应用：上传 DOCX / PDF / XLSX 题库文件，自动解析为结构化题目，即可在浏览器中刷题、判分、回顾错题。数据完全保存在本地，无需联网。

---

## 功能特性

### 题库管理

- 上传题库文件（`.docx` / `.pdf` / `.xlsx`，最大 50MB）
- 三种解析模板，按文件格式自动匹配：Word/PDF 文本题库、Word/PDF 表格题库、Excel 题库
- 解析预览 + 手动修正（编辑/删除题目后确认导入）
- PDF 增强识别：文本层乱码时保留结构信息（题号/选项/答案），仅对乱码内容做局部 OCR
- 解析置信度与一致性校验：低置信度、题干/答案缺失、答案越界等问题自动标注，预览页可筛选"只看存疑题目"

### 刷题

- 支持五种题型：单选题、多选题、判断题、填空题、简答题
- 即时判分与解析展示（判分在后端完成）
- 上一题/下一题导航、进度条、随机模式
- 刷题结束弹出结果面板：正确率环形图、答对/答错统计、本次错题列表（可点击跳转）

### 错题本

- 答错自动收集，重刷答对自动移出（保留历史记录）
- 按题库分组展示，显示错误次数与最近错误时间
- 按错误次数分级提醒：1 次普通 / 2 次注意 / 3-4 次重点复习 / 5 次以上高频错题
- 每道错题可添加个人备注（记忆口诀、易错点等）

### 个性化设置

- 夜间模式（苹果深色配色，一键切换并持久化）
- 字体大小四档调节（小 / 标准 / 大 / 特大）

---

## 技术栈

### 后端（`backend/`）

| 类别 | 技术 |
|---|---|
| Web 框架 | FastAPI（≥0.110） |
| 语言 | Python ≥ 3.11 |
| ORM | SQLAlchemy 2.0（async） |
| 数据库 | SQLite（默认，aiosqlite）/ MySQL 8.0（可选，aiomysql） |
| 迁移 | Alembic |
| 认证 | JWT（python-jose）+ bcrypt 密码哈希 |
| 文档解析 | python-docx / PyMuPDF / openpyxl |
| PDF OCR | pytesseract + Pillow（文本层乱码时局部识别） |

### 前端（`frontend/`）

| 类别 | 技术 |
|---|---|
| 框架 | Vue 3 + Vite |
| 语言 | TypeScript |
| UI 组件库 | Element Plus |
| 状态管理 | Pinia |
| 路由 | Vue Router 4 |
| HTTP 客户端 | Axios |

---

## 项目结构

```text
examapp/
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── main.py          # 应用入口（生产环境托管前端静态文件）
│   │   ├── config.py        # 全局配置（环境变量驱动）
│   │   ├── models/          # SQLAlchemy 模型
│   │   ├── schemas/         # Pydantic 请求/响应模型
│   │   ├── routers/         # API 路由（认证/题库/刷题/错题本）
│   │   ├── parsers/         # 解析引擎（DOCX/PDF/XLSX + 规则引擎 + 模板）
│   │   ├── middleware/      # JWT 认证中间件
│   │   └── utils/           # 文件处理、密码/JWT、答案判分
│   ├── alembic/             # 数据库迁移
│   ├── uploads/             # 上传文件存储目录
│   └── requirements.txt
├── frontend/                # Vue 3 前端
│   ├── src/
│   │   ├── views/           # 页面（登录/首页/上传/预览/刷题/错题本/设置）
│   │   ├── stores/          # Pinia stores
│   │   ├── api/             # Axios 请求封装
│   │   ├── router/          # 路由
│   │   └── styles/          # 全局样式（苹果风设计系统）
│   └── package.json
├── PRD.md                   # 产品需求文档
└── AGENTS.md                # 开发规范
```

---

## 启动方式

### 环境要求

- Python ≥ 3.11
- Node.js ≥ 18
- macOS / Windows / Linux 均可
- （可选）[Tesseract OCR](https://github.com/tesseract-ocr/tesseract) 与中文语言包 `chi_sim`，用于 PDF 文本层乱码时的增强识别；未安装时此类 PDF 会解析失败或回退

### 开发环境（前后端分离）

```bash
# 1. 启动后端（端口 8000）
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head            # 初始化/升级数据库
uvicorn app.main:app --reload --port 8000

# 2. 启动前端（端口 5173，/api 已代理到 8000）
cd frontend
npm install
npm run dev
```

浏览器打开 <http://localhost:5173>，注册账号后即可使用。

### 生产环境（单端口部署）

```bash
# 构建前端
cd frontend && npm run build    # 产出 frontend/dist/

# 启动后端（FastAPI 自动托管前端静态文件）
cd backend
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

浏览器打开 <http://localhost:8000> 即为完整应用，对外只暴露一个端口。

---

## 配置说明

后端配置通过环境变量注入，也可在 `backend/.env` 中设置（开发环境有安全默认值）：

| 变量 | 说明 | 默认值（仅开发） |
|---|---|---|
| `DATABASE_URL` | 异步数据库连接串 | `sqlite+aiosqlite:///./examapp.db` |
| `DATABASE_URL_SYNC` | Alembic 迁移用同步连接串 | `sqlite:///./examapp.db` |
| `JWT_SECRET_KEY` | JWT 签名密钥 | `dev-secret-change-in-production` |
| `JWT_EXPIRE_HOURS` | Token 有效期（小时） | `24` |
| `UPLOAD_DIR` | 上传文件目录 | `./uploads` |
| `MAX_UPLOAD_SIZE_MB` | 上传大小上限（MB） | `50` |

切换 MySQL 示例：

```bash
export DATABASE_URL="mysql+aiomysql://root:密码@localhost:3306/examapp"
export DATABASE_URL_SYNC="mysql+pymysql://root:密码@localhost:3306/examapp"
```

> 生产环境务必通过环境变量设置 `JWT_SECRET_KEY`，禁止使用默认值。

---

## 核心流程

```mermaid
flowchart LR
    A[上传题库文件] --> B[选择解析模板]
    B --> C[自动解析]
    C --> D[解析预览 + 修正]
    D --> E[确认导入]
    E --> F[开始刷题]
    F --> G{判分}
    G -->|正确| H[进入下一题]
    G -->|错误| I[自动进入错题本]
    H --> F
    I --> J[错题本分组回顾/备注]
    F --> K[结束刷题]
    K --> L[正确率结果弹窗]
```

---

## 常见问题

- **PDF 解析不准？** 优先使用 Word/Excel 源文件；PDF 文本层乱码时会走增强识别模式，预览页会标注低置信度题目，可手动修正后导入。
- **扫描件 PDF 支持吗？** 文本层为空时会尝试整页 OCR，但准确率有限；建议转为文字型 PDF、Word 或 Excel。
- **数据存在哪里？** 默认 SQLite（`backend/examapp.db`），上传文件在 `backend/uploads/`，备份这两个路径即可。
