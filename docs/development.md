# 在本机开发课海

后端使用 Python 3.12、FastAPI、Playwright 和 SQLite，网页使用 React、TypeScript 和 Vite。开发环境使用 uv 和 Node.js 22.12 以上。首次安装需要下载依赖，运行发布包无需开发环境。

## 从源码启动

在仓库根目录执行以下命令。网页和接口共用同一个本机端口，常规使用只需运行最后一条命令。

```powershell
uv sync --locked --python 3.12
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
uv run --locked python -m explorer
```

默认数据目录在 Windows 上是 `%LOCALAPPDATA%\CourseTide`，其余平台使用 `$XDG_DATA_HOME/course-tide` 或 `~/.local/share/course-tide`。建议开发时单独指定工作区，避免与个人记录混用。当前正式发行包只针对 Windows x64。

```powershell
uv run --locked python -m explorer --data-dir .cache/dev --port 48651 --no-browser
```

在另一窗口运行 `npm.cmd --prefix frontend run dev` 可使用前端热更新。Vite 将 `/api` 转发到 `127.0.0.1:48651`。如果这个端口被占用，先看后端实际启动地址。只需使用构建好的网页时直接访问后端地址即可。

## 配置

| 选项 | 默认值或行为 |
| --- | --- |
| `--port` | 0，自动分配。本机同一工作区再次启动时复用已有服务 |
| `--data-dir` | 个人数据目录，包括数据库、浏览器状态与实例锁，必须位于网页目录之外 |
| `--no-browser` | 只启动服务，不自动打开课海网页 |
| `COURSE_BROWSER` | Windows 优先选择 `msedge`，其次 `chrome`，也可指定已安装的 Playwright `chromium` |
| `COURSE_TIDE_DEEPSEEK_KEY_FILE` | 可选。指向仓库外的 UTF-8 文本，内容为一行密钥 |
| `COURSE_TIDE_DEEPSEEK_KEY` | 可选。当前进程的密钥，优先于文件配置 |
| `COURSE_TIDE_MODEL` | 可选。默认使用 `deepseek-flash`，模型须支持 JSON 输出和当前请求格式 |

可直接使用 UI 配置密钥，仅对本次服务生效。也可以先在自己的 PowerShell 窗口中指定本地密钥文件，再启动服务。程序不会自动扫描项目目录或读取 `.env`。

```powershell
$env:COURSE_TIDE_DEEPSEEK_KEY_FILE = Join-Path $env:USERPROFILE "private\course-tide-key.txt"
uv run --locked python -m explorer
```

## 代码地图

| 位置 | 责任 |
| --- | --- |
| `explorer/__main__.py`、`instance.py` | 工作区进程锁、回环端口、打开浏览器 |
| `explorer/api.py` | 本机请求边界、校验、上传、下载和生命周期 |
| `explorer/connectors/` | 登录、教学进度、开课表、自主选课、社区、文件、PDF 和模型的适配 |
| `explorer/domain/` | 学期与教学班模型、排课冲突、历史余量、兴趣匹配和点评证据 |
| `explorer/services/` | 查询进度、取消与续查、学期对照、个人试排、摘要和导出 |
| `explorer/storage/store.py` | 每个工作区独立的 SQLite 文档存储，按学期和课程类型区分 |
| `frontend/src/` | 页面、组件、布局、交互状态、筛选、API 客户端和视图类型 |
| `tests/` | 使用合成记录的领域测试、接口测试、模拟网站和端到端浏览器验证 |
| `tools/` | Windows 图标和发行包构建、资源检查及校验和 |

以周二的公选课为例，浏览器连接读取本期公共选修课目录和排课信息 → 服务按教学班号关联本期记录并取上年同期 → 领域函数给出余量依据、冲突和同师评分 → 接口返回候选 → 网页按用户筛选展示。CSV 使用相同的候选计算，并保留网页提交的班级顺序。试排只修改本地个人记录。

## 验证修改

```powershell
uv run --locked ruff check explorer tools tests
uv run --locked ruff format --check explorer tools tests
npm.cmd --prefix frontend run check
npm.cmd --prefix frontend run build
uv run --locked pytest -q
```

默认测试不打开浏览器。安装 Edge 或 Chrome 后，在同一窗口启用端到端测试。它会启动空白临时工作区，模拟学校表格，验证导入和导出、筛选、单双周、试排、浏览器返回、学期切换、不同窗口的用户切换和窄屏布局。测试不读取真实账号或个人课程数据。

```powershell
$env:COURSE_TIDE_BROWSER_TESTS = "1"
uv run --locked pytest -q
```

## 生成并验证 Windows 版

在 64 位 Windows 的隔离开发环境中构建。以下命令从锁文件重新构建网页，用 PyInstaller 生成目录，写入第三方许可和 SHA-256 校验文件。每次使用新的 `--target` 名称，以便对照不同构建。

```powershell
uv run --locked python -m tools.build_windows --target windows
$env:COURSE_TIDE_ZIP = (Get-ChildItem release/windows -Filter "*.zip").FullName
$env:COURSE_TIDE_BROWSER_TESTS = "1"
uv run --locked pytest -q
Get-FileHash -LiteralPath $env:COURSE_TIDE_ZIP -Algorithm SHA256
```

已经执行干净的网页构建时，可以加 `--built-ui` 复用当前入口及它引用的 JS 和 CSS。带 `COURSE_TIDE_ZIP` 的浏览器测试会把 ZIP 解压到中文路径，从发行包直接启动服务，并验证重复启动会回到同一工作区。

## 部署边界

本版本面向一个系统用户在个人电脑上运行。浏览器登录、工作区和进程锁均按本机使用设计，数据库和浏览器记录由当前系统账户保护。不要直接代理到公网或与他人共用目录。

未来实现托管版时，领域规则与数据解析可继续复用。需要另外实现在线身份认证、逐用户授权与撤销、隔离的任务队列和存储，以及校方允许的托管授权方式。当前回环接口没有面向公网的认证机制。

## 提交修改

尽量以合成表格复现问题，并补充回归测试。页面结构变化先改对应的 connector，计算规则变化先改 domain。请勿提交真实姓名、学号、登录状态、模型密钥、个人课表或点评正文。
