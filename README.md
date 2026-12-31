# 校园图书管理系统

《工程案例》项目 1。Vue 3 + Vite + Element Plus + ECharts 前端独立运行，Flask 2.3 + SQLAlchemy 2.0 后端访问 MySQL 8.0。接口以 `/api/v1` 开头，JWT 装饰器和角色菜单限制访问。

## 功能

- 运营概览：实时书目、借阅、在借、本年借阅计数，近五年趋势、馆藏分布、责任人排行与最近十条操作。
- 图书目录：书名、作者、ISBN 模糊搜索，分类和上下架状态筛选，按出版日期排序。增删改查、详情中的关联借阅、PDF 附件。
- 借阅管理：按关联书名、ISBN、读者搜索，分类和借阅状态筛选，按借出日期排序。登记、改期、归还和管理员删除已归还记录。
- 读者只看馆藏及自己的借阅。馆员管理图书和办理借还。管理员还可删除已归还的记录。库存按单册统计，扣除借出、留书、维修与退役单册。

## 常用操作

- 在任意业务页面按 Ctrl + K 输入书名、ISBN、作者或 C 开头的单册号。目录中的“单册”直接打开对应书目。馆员首页可直接登记借出。
- 馆员在“到期管理”选择逾期或七天内到期，筛选读者，可导出当前清单为 CSV。站内提醒仅发送给该笔借阅的读者，同一笔每天最多一次。在借期间可以查看最近的提醒和已读状态。不会发送邮件或短信。
- 读者在图书目录点击“＋ 想读”。“我的书房”显示待取、提醒、续借、想读清单。推荐排除已借过、已预约、已收藏和不可借的书，先匹配想读分类，再按全馆借阅次数排序。
- 读者可提交或撤回待处理的荐购。馆员采纳或暂不采纳时须填写回复。采纳后可预填书名、作者与 ISBN 进入图书登记，补全出版信息等字段后保存。有 ISBN 的申请会按书号显示对应馆藏。未提供 ISBN 时不能自动匹配。
- 旧库先停服备份，再执行 python db/upgrade.py。新库照常运行 db/seed.py --demo。tests/services_test.py 只在独立演示库运行，会创建提醒与荐购。

## 科研资源与成果归档

管理员和馆员登录后可看到九个菜单。读者可以使用我的书房、目录、个人借阅、流通工作台与新书荐购。科研档案仅供馆内工作人员管理。演示库附带 6 个模拟课题、12 篇模拟论文，不能作为真实科研成果引用。

1. 在“科研项目”按名称、类别或状态筛选，点击开始日期切换排序。点击“古籍数字化与版本比对”，查看负责人、日期、预算、附件、创建时间和两篇关联论文。点击论文名可进入论文详情并返回项目。
2. 在“论文成果”输入项目名，选择“只看代表作”，按发表年份切换顺序。新增或编辑时可设置项目归属、DOI、作者和期刊，上传 PDF。论文可不关联项目。已有论文的项目需要先解除关联才允许删除。
3. 在“科研看板”点击刷新，系统从数据库获取当前数据，计算四项统计、五年论文趋势、类别分布、负责人排行，显示最近十条系统操作。
4. 旧版停服备份后运行 python db/upgrade.py --demo 可添加科研表、权限和模拟数据。首次安装由 seed.py --demo 一并完成。独立演示测试库可运行 python tests/research_test.py 验证权限、增删改查、关联保护和文件往返。

## 流通工作台

在工作台检索《时间简史》，选择读者，点击“代为预约”。在下方队列点击“取书借出”，观察单册号与到期日。也可由读者登录预约，馆员办理取书。

要演示排队，新建只有一册的图书，先送修，再依次替两位读者预约。修复入库后首位获得 48 小时取书权。取消首位预约即可看到第二位递补。超时在下次查询或借还操作时处理。有人排队时禁止续借或延长借期。无人排队且未逾期时，每笔借阅可续借一次，延长 14 天。

同一书目的事务先锁定书目行。copies 记录单册，loan_items 关联借阅和续借时间，holds 的生成列和唯一约束防止重复预约与同册重复留书。已有数据库请停服备份，配置下文连接串，执行 python db/upgrade.py。历史已归还借阅保留原状，仅为在借记录分配单册。

在独立演示库启动后，先运行 python tests/smoke.py，再运行 python tests/circulation_test.py。后者会创建测试书目，模拟过期和并发请求，需配置同一测试库的连接串。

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
   $env:LIBRARY_ADMIN_PASSWORD = 'ReplaceWithYourOwnDemoPassword!'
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

`docs/` 另含架构图、借出流程图和本地演示指引。若本地压缩包包含 `library.git.bundle`，可运行 `git clone library.git.bundle campus-library-history` 查看本地提交记录。

## 书号与附件校验

新增和修改书目时，前后端都校验 ISBN-10 或 ISBN-13 的校验位。ISBN-10 末位允许 X，ISBN-13 以 978 或 979 开头。连字符在入库前去掉。示例书目用于功能演示，校验位正确不能证明书号对应实际出版版本。

附件使用独立接口。服务端以 pypdf 严格解析最多 5 MiB、未加密且至少有一页的 PDF。上传失败会保留已保存的书目信息和原附件，可在同一表单更换文件后重试。

从早期演示版升级时先按 backend/requirements.txt 更新依赖，备份旧演示库后可在该库执行 db/upgrade_demo.sql 校正五条原始样例。新建演示库无需执行升级脚本。


## 最新演示

桌面版更新了运营概览、图书目录、单册流通、到期跟进、荐购书封和科研项目。项目页支持按关联论文作者检索。

[下载演示视频](../../releases/tag/v2.5-demo)
