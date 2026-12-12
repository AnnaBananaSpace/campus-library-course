# 校园图书管理系统

《工程案例》项目 1。Vue 3 + Vite + Element Plus + ECharts 前端独立运行，Flask 2.3 + SQLAlchemy 2.0 后端访问 MySQL 8.0。接口以 `/api/v1` 开头，JWT 装饰器和角色菜单限制访问。

## 功能

- 运营概览：实时书目、借阅、在借、本年借阅计数，近五年趋势、馆藏分布、责任人排行与最近十条操作。
- 图书目录：书名、作者、ISBN 模糊搜索，分类和上下架状态筛选，按出版日期排序。增删改查、详情中的关联借阅、PDF 附件。
- 借阅管理：按关联书名、ISBN、读者搜索，分类和借阅状态筛选，按借出日期排序。登记、改期、归还和管理员删除已归还记录。
- 读者只看馆藏及自己的借阅。馆员管理图书和办理借还。管理员还可删除已归还的记录。库存由馆藏册数减去未归还记录得出。

## 本地快速启动

需要 Python 3.10–3.14、Node.js 20.19+ 或 22+、MySQL 8.0、PowerShell。MySQL 应使用 UTF-8。若服务器开启 TLS，按其部署配置连接串。

1. 在 MySQL 创建课程专用空数据库 `campus_library`，给课程账号该库的权限。以下示例在 MySQL 管理客户端执行，密码替换为自己指定的强密码。

   ```sql
   CREATE DATABASE campus_library CHARACTER SET utf8mb4;
   CREATE USER 'campus_app'@'localhost' IDENTIFIED BY 'ReplaceWithLocalDbPassword';
   GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, REFERENCES
       ON campus_library.* TO 'campus_app'@'localhost';
   ```

2. 在项目根目录运行。连接串中特殊字符需要按 URL 编码。演示账号共用首启密码，请用独立的演示数据库。

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   $env:LIBRARY_DATABASE_URL = 'mysql+pymysql://campus_app:ReplaceWithLocalDbPassword@localhost:3306/campus_library?charset=utf8mb4'
   $env:LIBRARY_JWT_SECRET = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
   $env:LIBRARY_ADMIN_PASSWORD = 'CampusDemo2026!'
   .\.venv\Scripts\python.exe db\seed.py --demo
   .\.venv\Scripts\python.exe backend\app.py
   ```

   初始化只需执行一次。去掉 `--demo` 会仅生成 admin、基础角色、菜单与分类。应用在本机端口 5005 提供 API。

3. 另开终端，进入项目的 frontend 目录。

   ```powershell
   npm ci
   npm run dev
   ```

   打开 Vite 显示的地址（通常 [localhost:5173](http://localhost:5173)）。演示用户为 `admin`、`librarian`、`reader`、`reader2`，密码为第二步指定的值。首次登录可以按 `运营概览 → 图书目录 → 借阅管理` 演示。

## 接口与数据库

- [OpenAPI 3.0 文档](docs/openapi.json)可导入 Swagger Editor、Apifox 或 Postman，也可访问 [本地 OpenAPI](http://127.0.0.1:5005/api/v1/openapi.json)。
- [数据库建表脚本](db/schema.sql)与[基础数据脚本](db/seed.sql)由 `db/seed.py` 执行。关系、主外键请查看 [ER 图](docs/er-library.svg)。根实体 `books` 与 `loans` 为一对多。
- 对图书的借出、归还、归档与删除先锁定同一书目行。修改业务数据与插入操作日志在同一事务中。读者查询在服务端按用户编号限制结果。
- 主要业务响应为 JSON。PDF 上传使用 multipart，受 Bearer 认证保护的下载返回 PDF 文件。

## 验收与部署

`tests/smoke.py` 面向以 `--demo` 初始化的验收实例。它用管理员、馆员与读者账号检查权限、筛选、附件、业务 CRUD、最后一册并发和看板，并整理目录接口的局部性能数据。测试会创建并清理测试记录，并产生操作日志。设置 `LIBRARY_ADMIN_PASSWORD` 后运行 `python tests/smoke.py`。可用 `LIBRARY_TEST_URL` 指向独立验收实例。

前端执行 `npm run build` 生成 `frontend/dist`。后端可在 `backend` 目录用 `..\.venv\Scripts\waitress-serve.exe --host=127.0.0.1 --port=5005 --call app:create_app` 单独运行。示例反向代理见 [nginx.conf](docs/nginx.conf)。发布实例需换用独立凭据并使用 HTTPS。

`docs/` 另含架构图、借出流程图和本地演示指引。

## 演示视频

在 [发布页](../../releases/tag/v1.0-demo) 下载演示视频。

## 书号与附件校验

新增和修改书目时，前后端都校验 ISBN-10 或 ISBN-13 的校验位。ISBN-10 末位允许 X，ISBN-13 以 978 或 979 开头。连字符在入库前去掉。示例书目用于功能演示，校验位正确不能证明书号对应实际出版版本。

附件使用独立接口。服务端以 pypdf 严格解析最多 5 MiB、未加密且至少有一页的 PDF。上传失败会保留已保存的书目信息和原附件，可在同一表单更换文件后重试。

从早期演示版升级时先按 backend/requirements.txt 更新依赖，备份旧演示库后可在该库执行 db/upgrade_demo.sql 校正五条原始样例。新建演示库无需执行升级脚本。
