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

> 下面是**零基础详细教程**，照着一步步操作即可。会编程的可以直接跳到文末的[快速版](#给有经验者的快速版)。

### 第一步：安装软件（只需要安装一次）

项目需要两个软件：**Python**（后端运行环境）和 **Node.js**（前端运行环境）。

**1. 安装 Python（版本 ≥ 3.11）**

- 打开官网 <https://www.python.org/downloads/>，点击黄色按钮下载最新版；
- **Windows 用户**：运行安装包时，**务必勾选最下方的 "Add Python to PATH"**，再点 Install Now；
- macOS 用户也可以用命令安装：`brew install python@3.12`；
- 安装完成后，打开终端（macOS 的"终端"或 Windows 的 PowerShell），输入下面命令检查是否成功：

  ```bash
  # macOS / Linux
  python3 --version

  # Windows（两个命令哪个能出结果就用哪个）
  py --version
  python --version
  ```

  能看到 `Python 3.11.x` 或更高的版本号即安装成功。

**2. 安装 Node.js（版本 ≥ 18）**

- 打开官网 <https://nodejs.org/>，下载 **LTS（长期支持版）**，一路"下一步"安装即可；
- 安装完成后在终端输入下面命令验证：

  ```bash
  node -v
  npm -v
  ```

  能看到两个版本号即安装成功。

**3. （推荐，可选）安装 PDF 识别组件 Tesseract**

只有需要解析"文字乱码的 PDF"时才用得上；不装也能正常使用 Word/Excel 题库：

```bash
# macOS
brew install tesseract tesseract-lang

# Windows：到 https://github.com/UB-Mannheim/tesseract/wiki 下载安装包，
# 安装时在 Additional language data 里勾选 Chinese（Simplified）

# Linux (Debian/Ubuntu)
sudo apt install tesseract-ocr tesseract-ocr-chi-sim
```

### 第二步：打开两个终端窗口，进入项目文件夹

启动项目需要**两个终端窗口**（一个跑后端、一个跑前端），先都进入项目文件夹：

```bash
cd /Users/Zhuanz/Documents/examapp
```

> 如果你把项目放在别的路径，就把上面的路径换成你实际的路径。输入 `cd` 后回车，没有任何提示就是成功。

### 第三步：启动后端（在第一个终端窗口）

在**第一个终端窗口**中，按顺序执行以下命令（`#` 开头的是说明，不用输入）：

```bash
# 1. 进入后端目录
cd backend

# 2. 创建 Python 虚拟环境（第一次运行才需要）
# macOS / Linux 用：
python3 -m venv venv
# Windows 用：
py -m venv venv

# 3. 激活虚拟环境
# macOS / Linux：
source venv/bin/activate
# Windows：
venv\Scripts\activate

# 激活成功后，命令行最前面会出现 (venv) 字样

# 4. 安装后端依赖（第一次运行才需要，可能要等几分钟）
pip install -r requirements.txt

# 5. 初始化数据库（第一次运行才需要）
alembic upgrade head

# 6. 启动后端服务
uvicorn app.main:app --reload --port 8000
```

当终端出现下面这行时，说明后端启动成功：

```text
Uvicorn running on http://127.0.0.1:8000
```

> ⚠️ **这个窗口不要关闭**，让它一直开着；停止服务时按 `Ctrl + C`。

> 💡 如果第 4 步下载太慢或超时，可以用国内镜像：
> `pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`

### 第四步：启动前端（在第二个终端窗口）

新开一个终端窗口（原有的终端窗口不要动），执行：

```bash
# 1. 进入项目文件夹
cd /Users/Zhuanz/Documents/examapp

# 2. 进入前端目录
cd frontend

# 3. 安装前端依赖（第一次运行才需要，可能要等几分钟）
npm install

# 4. 启动前端开发服务器
npm run dev
```

当终端出现下面这行时，说明前端启动成功：

```text
Local: http://localhost:5173/
```

> 💡 如果 `npm install` 下载太慢，可以先执行 `npm config set registry https://registry.npmmirror.com` 再重新安装。

### 第五步：打开浏览器使用

打开浏览器（Chrome / Edge / Firefox），在地址栏输入：

```text
http://localhost:5173
```

进入页面后：**注册账号 → 登录 → 上传题库 → 开始刷题**。

### 如何停止项目

分别在两个终端窗口按 `Ctrl + C` 即可。

### 启动失败排查（常见问题）

| 现象 | 解决方法 |
|---|---|
| 提示 `python 不是内部或外部命令`（Windows） | 改用 `py` 命令；或重装 Python 并勾选 "Add Python to PATH" |
| 提示 `pip` 下载超时/很慢 | 使用国内镜像（见上文第 3 步说明） |
| 提示 `ModuleNotFoundError` | 确认命令行前面有 `(venv)`，然后重新执行 `pip install -r requirements.txt` |
| 前端提示 `npm ERR!` | 删除 `frontend/node_modules` 文件夹和 `frontend/package-lock.json`，重新 `npm install` |
| 端口被占用（提示 address already in use） | 换端口启动：`uvicorn app.main:app --port 8001`（此时前端代理目标也需同步修改） |
| 浏览器能打开页面但按钮没反应 | 检查后端终端是否还显示 `Uvicorn running`，后端崩了前端就无法请求数据 |
| PDF 解析提示 OCR 相关错误 | 安装 Tesseract（见第一步第 3 条），或改用 Word/Excel 题库 |

---

### 给有经验者的快速版

```bash
# 后端（终端 1）
cd backend
python3 -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 前端（终端 2）
cd frontend
npm install
npm run dev
```

浏览器打开 <http://localhost:5173>。

### 生产环境（可选，单端口部署）

日常使用推荐上面的开发环境；如果想让应用只用一个端口对外提供服务：

```bash
# 1. 构建前端（会生成 frontend/dist/ 文件夹）
cd frontend
npm run build

# 2. 启动后端（FastAPI 会自动托管构建好的前端页面）
cd ../backend
source venv/bin/activate        # Windows: venv\Scripts\activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

浏览器打开 <http://localhost:8000> 即为完整应用，对外只暴露 8000 一个端口。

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
