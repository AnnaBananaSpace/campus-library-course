from datetime import date, datetime, timedelta, timezone
from functools import wraps
from io import BytesIO
import os
import re
from pathlib import Path

from flask import Flask, g, jsonify, request, send_file
import jwt
from pypdf import PdfReader
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash


if __package__:
    from . import circulation as flow
else:
    import circulation as flow

Problem = flow.Problem


def normalize_isbn(raw):
    value = raw.upper()
    if not re.fullmatch(r"[0-9]+(?:-[0-9]+)*-?X?", value) or value.endswith("-"):
        raise Problem("ISBN 只能在编号各段之间使用连字符")
    value = value.replace("-", "")
    if re.fullmatch(r"[0-9]{9}[0-9X]", value):
        check = sum((10 - i) * int(c) for i, c in enumerate(value[:9]))
        check += 10 if value[-1] == "X" else int(value[-1])
        valid = check % 11 == 0 and value != "0000000000"
    elif re.fullmatch(r"97[89][0-9]{10}", value):
        valid = sum(int(c) * (1 if i % 2 == 0 else 3)
                    for i, c in enumerate(value)) % 10 == 0
    else:
        raise Problem("请输入 ISBN-10 或以 978、979 开头的 ISBN-13")
    if not valid:
        raise Problem("ISBN 校验位错误，请核对书号")
    return value


def validate_pdf(body):
    if len(body) > 5 * 1024 * 1024 or not body.startswith(b"%PDF-"):
        raise Problem("仅支持不超过 5 MiB 的 PDF")
    if not body.rstrip().endswith(b"%%EOF"):
        raise Problem("PDF 文件不完整")
    try:
        reader = PdfReader(BytesIO(body), strict=True)
        if reader.is_encrypted or not len(reader.pages):
            raise Problem("请上传未加密且至少有一页的 PDF")
        for page in reader.pages:
            if page.get("/Type") != "/Page" or min(page.mediabox.width, page.mediabox.height) <= 0:
                raise Problem("PDF 页面无效")
            page.get_contents()
    except Problem:
        raise
    except Exception as exc:
        # Parser failures must not expose internal details or replace the old file.
        raise Problem("PDF 结构损坏或无法读取，请重新导出后上传") from exc


def all_rows(conn, query, **values):
    return [dict(row) for row in conn.execute(text(query), values).mappings()]


def one(conn, query, **values):
    row = conn.execute(text(query), values).mappings().first()
    return dict(row) if row else None


def scalar(conn, query, **values):
    return conn.execute(text(query), values).scalar_one()


def audit(conn, action, subject):
    conn.execute(text(
        "INSERT INTO audit_logs(actor_id,action,subject) VALUES(:actor,:action,:subject)"
    ), dict(actor=g.user["id"], action=action, subject=str(subject)))


def required(row, message):
    if row is None:
        raise Problem(message, 404)
    return row


def json_data():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise Problem("请提交 JSON 对象")
    return value


def field(data, key, limit, *, optional=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value.strip()) > limit or (not optional and not value.strip()):
        raise Problem(f"{key} 需为{'最多' if optional else '1 至'} {limit} 字符的文本")
    return value.strip()


def integer(value, key, minimum=1, maximum=2147483647):
    if type(value) is not int or not minimum <= value <= maximum:
        raise Problem(f"{key} 需为 {minimum} 至 {maximum} 的整数")
    return value


def day(data, key):
    value = field(data, key, 10)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise Problem(f"{key} 使用 YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise Problem(f"{key} 日期无效") from exc


def date_json(rows):
    for row in rows:
        for key, value in row.items():
            if isinstance(value, date):
                row[key] = value.isoformat(sep=" ", timespec="seconds") if isinstance(value, datetime) else value.isoformat()
    return rows


def search_term():
    value = request.args.get("q", "").strip()
    if len(value) > 160:
        raise Problem("关键词最长为 160 字符")
    return "%" + value.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"


def choice(key, options, default=""):
    value = request.args.get(key, default)
    if value not in options:
        raise Problem(f"{key} 筛选值无效")
    return value


def pages(conn, columns, source, order, values):
    if any(not re.fullmatch(r"[0-9]{1,7}", request.args.get(k, d))
           for k, d in [("page", "1"), ("size", "12")]):
        raise Problem("分页参数无效")
    page = integer(int(request.args.get("page", 1)), "page", 1, 1000000)
    size = integer(int(request.args.get("size", 12)), "size", 1, 100)
    total = scalar(conn, f"SELECT COUNT(*) {source}", **values)
    items = all_rows(conn, f"SELECT {columns} {source} ORDER BY {order} LIMIT :size OFFSET :start",
                     **values, size=size, start=(page - 1) * size)
    return jsonify(items=date_json(items), total=total, page=page, size=size)


BOOK_FROM = """FROM books b JOIN categories c ON c.id=b.category_id
               JOIN users u ON u.id=b.owner_id"""
BOOK_FIELDS = """b.id,b.isbn,b.title,b.author,b.publisher,b.published_on,b.category_id,c.name category,
                 b.owner_id,u.display_name owner,b.stock_total,b.archived,b.summary,b.attachment_name,b.created_at,
                 """ + flow.AVAILABLE + " available"
LOAN_FROM = """FROM loans l JOIN books b ON b.id=l.book_id JOIN categories c ON c.id=b.category_id
               JOIN users r ON r.id=l.reader_id JOIN users u ON u.id=l.operator_id"""
LOAN_FIELDS = """l.id,l.book_id,b.title,b.isbn,c.name category,l.reader_id,r.display_name reader,l.operator_id,
                (SELECT i.copy_id FROM loan_items i WHERE i.loan_id=l.id) copy_id,u.display_name operator,l.borrowed_on,l.due_on,l.returned_on,l.note,
                CASE WHEN l.returned_on IS NOT NULL THEN 'returned'
                     WHEN l.due_on < CURRENT_DATE THEN 'overdue' ELSE 'active' END status"""


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE_URL=os.environ.get("LIBRARY_DATABASE_URL"),
        JWT_SECRET=os.environ.get("LIBRARY_JWT_SECRET", ""),
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
    )
    app.config.update(config or {})
    if not app.config["DATABASE_URL"] or len(app.config["JWT_SECRET"].encode()) < 32:
        raise RuntimeError("配置 LIBRARY_DATABASE_URL 和不少于 32 字节的 LIBRARY_JWT_SECRET")
    engine = create_engine(app.config["DATABASE_URL"], pool_pre_ping=True, isolation_level="READ COMMITTED")
    prefix = "/api/v1"

    @app.errorhandler(Problem)
    def problem(exc):
        return jsonify(error=str(exc)), exc.status

    @app.errorhandler(HTTPException)
    def http_problem(exc):
        messages = {404: "接口不存在", 405: "请求方法不支持", 413: "请求文件过大"}
        return jsonify(error=messages.get(exc.code, "请求无法处理")), exc.code

    @app.errorhandler(IntegrityError)
    def conflict(exc):
        app.logger.info("Data constraint rejected the write")
        return jsonify(error="存在重复编号或关联数据冲突"), 409

    @app.errorhandler(SQLAlchemyError)
    def database_error(exc):
        app.logger.error("Database operation failed (%s)", type(exc).__name__)
        return jsonify(error="数据库暂不可用，请重试"), 503

    @app.errorhandler(500)
    def internal_error(exc):
        return jsonify(error="服务处理失败"), 500

    def authorized(*roles):
        def decorate(fn):
            @wraps(fn)
            def secured(*args, **kwargs):
                header = request.headers.get("Authorization", "")
                if not header.startswith("Bearer "):
                    raise Problem("请先登录", 401)
                try:
                    claims = jwt.decode(header[7:], app.config["JWT_SECRET"], algorithms=["HS256"],
                                        options={"require": ["exp", "sub"]})
                    user_id = int(claims["sub"])
                except (jwt.InvalidTokenError, ValueError):
                    raise Problem("登录已失效，请重新登录", 401)
                with engine.begin() as conn:
                    g.user = one(conn, """SELECT u.id,u.username,u.display_name,r.code role,r.label role_label,u.role_id
                                          FROM users u JOIN roles r ON r.id=u.role_id WHERE u.id=:id""", id=user_id)
                    if not g.user:
                        raise Problem("账号已失效", 401)
                    if roles and g.user["role"] not in roles:
                        raise Problem("当前角色无权执行此操作", 403)
                    return fn(conn, *args, **kwargs)
            return secured
        return decorate

    @app.get(prefix + "/health")
    def health():
        with engine.connect() as conn:
            scalar(conn, "SELECT 1")
        return jsonify(status="ok")

    @app.get(prefix + "/openapi.json")
    def specification():
        return send_file(Path(__file__).resolve().parents[1] / "docs" / "openapi.json", mimetype="application/json")

    @app.post(prefix + "/auth/login")
    def login():
        payload = json_data()
        username, password = field(payload, "username", 40), field(payload, "password", 128)
        with engine.begin() as conn:
            g.user = one(conn, "SELECT id,password_hash FROM users WHERE username=:name", name=username)
            if not g.user or not check_password_hash(g.user["password_hash"], password):
                raise Problem("用户名或密码错误", 401)
            audit(conn, "登录", username)
            exp = datetime.now(timezone.utc) + timedelta(hours=4)
            token = jwt.encode({"sub": str(g.user["id"]), "exp": exp}, app.config["JWT_SECRET"], algorithm="HS256")
        return jsonify(token=token, expires_in=14400)

    @app.get(prefix + "/auth/me")
    @authorized()
    def me(conn):
        menus = all_rows(conn, """SELECT m.code,m.label FROM menus m JOIN role_menus rm ON m.id=rm.menu_id
                                 WHERE rm.role_id=:role ORDER BY m.position""", role=g.user["role_id"])
        return jsonify(user=g.user, menus=menus)

    @app.get(prefix + "/categories")
    @authorized()
    def categories(conn):
        return jsonify(items=all_rows(conn, "SELECT id,name FROM categories ORDER BY id"))

    @app.get(prefix + "/readers")
    @authorized("admin", "librarian")
    def readers(conn):
        return jsonify(items=all_rows(conn, """SELECT u.id,u.username,u.display_name FROM users u
                  JOIN roles r ON r.id=u.role_id WHERE r.code='reader' ORDER BY u.id"""))

    @app.get(prefix + "/books")
    @authorized()
    def books(conn):
        flow.expire_due(conn, lock_book)
        category = request.args.get("category", "")
        if category and not re.fullmatch(r"[0-9]{1,9}", category):
            raise Problem("分类编号无效")
        status = choice("status", {"", "active", "archived"}, "active")
        sort = choice("order", {"asc", "desc"}, "desc")
        return pages(conn, BOOK_FIELDS, BOOK_FROM + """
            WHERE (b.title LIKE :q ESCAPE '!' OR b.author LIKE :q ESCAPE '!' OR b.isbn LIKE :q ESCAPE '!')
              AND (:cat=0 OR b.category_id=:cat)
              AND (:status='' OR b.archived=(:status='archived'))""",
                     "b.published_on " + sort + ",b.id DESC", dict(q=search_term(), cat=int(category or 0), status=status))

    @app.get(prefix + "/books/<int:book_id>")
    @authorized()
    def book_detail(conn, book_id):
        flow.expire_due(conn, lock_book)
        book = required(one(conn, f"SELECT {BOOK_FIELDS} {BOOK_FROM} WHERE b.id=:id", id=book_id), "图书不存在")
        privacy = " AND l.reader_id=:reader" if g.user["role"] == "reader" else ""
        loans = all_rows(conn, f"SELECT {LOAN_FIELDS} {LOAN_FROM} WHERE l.book_id=:id{privacy} ORDER BY l.id DESC",
                         id=book_id, reader=g.user["id"])
        return jsonify(book=date_json([book])[0], loans=date_json(loans))

    def lock_book(conn, book_id):
        return required(one(conn, "SELECT id,stock_total,archived FROM books WHERE id=:id FOR UPDATE",
                            id=book_id), "图书不存在")

    def outstanding(conn, book_id):
        return scalar(conn, "SELECT COUNT(*) FROM loans WHERE book_id=:id AND returned_on IS NULL", id=book_id)

    @app.post(prefix + "/books")
    @app.put(prefix + "/books/<int:book_id>")
    @authorized("admin", "librarian")
    def save_book(conn, book_id=None):
        data = json_data()
        book = {key: field(data, key, limit) for key, limit in
                {"isbn": 20, "title": 160, "author": 120, "publisher": 120}.items()}
        book["isbn"] = normalize_isbn(book["isbn"])
        archived = data.get("archived", False)
        if type(archived) is not bool:
            raise Problem("archived 必须为布尔值")
        book.update(published_on=day(data, "published_on"), category_id=integer(data.get("category_id"), "category_id"),
                    stock_total=integer(data.get("stock_total"), "stock_total", 1, 9999),
                    summary=field(data, "summary", 1000, optional=True), archived=archived)
        required(one(conn, "SELECT id FROM categories WHERE id=:id", id=book["category_id"]), "分类不存在")
        if book_id is None:
            book_id = conn.execute(text("""INSERT INTO books
              (isbn,title,author,publisher,published_on,category_id,stock_total,summary,archived,owner_id)
              VALUES(:isbn,:title,:author,:publisher,:published_on,:category_id,:stock_total,:summary,:archived,:owner)"""),
                                   dict(book, owner=g.user["id"])).lastrowid
            flow.resize(conn,book_id,book["stock_total"])
            audit(conn, "新增图书", book["title"])
            return jsonify(id=book_id), 201
        lock_book(conn, book_id)
        flow.dispatch(conn,book_id)
        if archived and one(conn,"SELECT id FROM holds WHERE book_id=:id AND active_user IS NOT NULL",id=book_id):
            raise Problem("请先处理该书的有效预约",409)
        current = outstanding(conn, book_id)
        if current > book["stock_total"] or (archived and current):
            raise Problem("还有未归还册数，无法按该库存或状态保存", 409)
        conn.execute(text("""UPDATE books SET isbn=:isbn,title=:title,author=:author,publisher=:publisher,
          published_on=:published_on,category_id=:category_id,stock_total=:stock_total,summary=:summary,
          archived=:archived WHERE id=:id"""), dict(book, id=book_id))
        flow.resize(conn,book_id,book["stock_total"])
        flow.dispatch(conn,book_id)
        audit(conn, "编辑图书", book["title"])
        return jsonify(id=book_id)

    @app.delete(prefix + "/books/<int:book_id>")
    @authorized("admin", "librarian")
    def delete_book(conn, book_id):
        lock_book(conn, book_id)
        if scalar(conn, "SELECT COUNT(*) FROM loans WHERE book_id=:id", id=book_id):
            raise Problem("图书存在借阅历史，可在归还后下架", 409)
        if one(conn,"SELECT id FROM holds WHERE book_id=:id",id=book_id):
            raise Problem("已有预约历史，请使用下架功能",409)
        conn.execute(text("DELETE FROM books WHERE id=:id"), {"id": book_id})
        audit(conn, "删除图书", book_id)
        return jsonify(id=book_id)

    @app.post(prefix + "/books/<int:book_id>/attachment")
    @authorized("admin", "librarian")
    def upload(conn, book_id):
        item = request.files.get("file")
        if not item or not item.filename or not item.filename.lower().endswith(".pdf"):
            raise Problem("请选择 PDF 文件")
        name = item.filename.replace("\\", "/").split("/")[-1]
        if not name or len(name) > 160 or any(ord(c) < 32 for c in name):
            raise Problem("附件名称无效或超过 160 字符")
        body = item.stream.read(5 * 1024 * 1024 + 1)
        validate_pdf(body)
        lock_book(conn, book_id)
        conn.execute(text("UPDATE books SET attachment_name=:name,attachment=:body WHERE id=:id"),
                     dict(name=name, body=body, id=book_id))
        audit(conn, "上传附件", book_id)
        return jsonify(name=name), 201

    @app.get(prefix + "/books/<int:book_id>/attachment")
    @authorized()
    def download(conn, book_id):
        item = required(one(conn, """SELECT attachment_name,attachment FROM books
                                    WHERE id=:id AND attachment IS NOT NULL""", id=book_id), "附件不存在")
        response = send_file(BytesIO(item["attachment"]), download_name=item["attachment_name"],
                             as_attachment=True, mimetype="application/pdf", max_age=0)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get(prefix + "/loans")
    @authorized()
    def loans(conn):
        category = request.args.get("category", "")
        if category and not re.fullmatch(r"[0-9]{1,9}", category):
            raise Problem("分类编号无效")
        status = choice("status", {"", "active", "overdue", "returned"})
        sort = choice("order", {"asc", "desc"}, "desc")
        return pages(conn, LOAN_FIELDS, LOAN_FROM + """ WHERE
           (b.title LIKE :q ESCAPE '!' OR r.display_name LIKE :q ESCAPE '!' OR b.isbn LIKE :q ESCAPE '!')
           AND (:cat=0 OR b.category_id=:cat) AND (:reader=0 OR l.reader_id=:reader)
           AND (:status='' OR (:status='returned' AND l.returned_on IS NOT NULL)
                OR (:status='active' AND l.returned_on IS NULL AND l.due_on>=CURRENT_DATE)
                OR (:status='overdue' AND l.returned_on IS NULL AND l.due_on<CURRENT_DATE))""",
                     "l.borrowed_on " + sort + ",l.id DESC",
                     dict(q=search_term(), cat=int(category or 0), status=status,
                          reader=g.user["id"] if g.user["role"] == "reader" else 0))

    def get_loan(conn, loan_id):
        return required(one(conn, f"SELECT {LOAN_FIELDS} {LOAN_FROM} WHERE l.id=:id", id=loan_id), "借阅记录不存在")

    @app.get(prefix + "/loans/<int:loan_id>")
    @authorized()
    def loan_detail(conn, loan_id):
        loan = get_loan(conn, loan_id)
        if g.user["role"] == "reader" and loan["reader_id"] != g.user["id"]:
            raise Problem("借阅记录不存在", 404)
        return jsonify(date_json([loan])[0])

    @app.post(prefix + "/loans")
    @authorized("admin", "librarian")
    def borrow(conn):
        data = json_data()
        book_id = integer(data.get("book_id"), "book_id")
        reader = integer(data.get("reader_id"), "reader_id")
        book = lock_book(conn, book_id)
        required(one(conn, """SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
                              WHERE u.id=:id AND r.code='reader'""", id=reader), "读者不存在")
        if book["archived"] or outstanding(conn, book_id) >= book["stock_total"]:
            raise Problem("图书已下架或可借库存不足", 409)
        if scalar(conn, """SELECT COUNT(*) FROM loans WHERE book_id=:book AND reader_id=:reader
                           AND returned_on IS NULL""", book=book_id, reader=reader):
            raise Problem("该读者仍持有此书", 409)
        today = scalar(conn, "SELECT CURRENT_DATE")
        due = day(data, "due_on")
        if due < today:
            raise Problem("到期日期不可早于借出日期")
        selected = integer(data["copy_id"],"copy_id") if "copy_id" in data else None
        copy_id = flow.take(conn,book_id,reader,selected)
        loan_id = conn.execute(text("""INSERT INTO loans(book_id,reader_id,operator_id,borrowed_on,due_on,note)
           VALUES(:book,:reader,:actor,:today,:due,:note)"""),
                               dict(book=book_id, reader=reader, actor=g.user["id"], today=today,
                                    due=due, note=field(data, "note", 250, optional=True))).lastrowid
        flow.change(conn,"INSERT INTO loan_items(loan_id,copy_id) VALUES(:loan,:copy)",loan=loan_id,copy=copy_id)
        audit(conn,"登记借阅",f"借阅 {loan_id} · 单册 {copy_id}")
        return jsonify(id=loan_id,copy_id=copy_id), 201

    def lock_loan(conn, loan_id):
        initial = required(one(conn, "SELECT book_id FROM loans WHERE id=:id", id=loan_id), "借阅记录不存在")
        lock_book(conn, initial["book_id"])
        return required(one(conn, "SELECT * FROM loans WHERE id=:id FOR UPDATE", id=loan_id), "借阅记录不存在")

    @app.patch(prefix + "/loans/<int:loan_id>")
    @authorized("admin", "librarian")
    def edit_loan(conn, loan_id):
        loan = lock_loan(conn, loan_id)
        data = json_data()
        if not data or set(data) - {"due_on", "note", "return_book"}:
            raise Problem("支持修改到期日期、备注或办理归还")
        if loan["returned_on"] and ("return_book" in data or "due_on" in data):
            raise Problem("该记录已经归还", 409)
        due = day(data, "due_on") if "due_on" in data else loan["due_on"]
        if due < loan["borrowed_on"]:
            raise Problem("到期日期不可早于借出日期")
        returning = data.get("return_book", False)
        if type(returning) is not bool:
            raise Problem("return_book 必须为布尔值")
        if not returning and due > loan["due_on"]:
            flow.dispatch(conn, loan["book_id"])
            if flow.rows(conn, "SELECT id FROM holds WHERE book_id=:book AND state='waiting'", book=loan["book_id"]):
                raise Problem("有读者正在排队，不可延长借期", 409)
        note = field(data, "note", 250, optional=True) if "note" in data else loan["note"]
        conn.execute(text("""UPDATE loans SET due_on=:due,note=:note,
                             returned_on=CASE WHEN :returned THEN CURRENT_DATE ELSE returned_on END WHERE id=:id"""),
                     dict(due=due, note=note, returned=returning, id=loan_id))
        if returning:
            flow.dispatch(conn,loan["book_id"])
        audit(conn, "办理归还" if returning else "编辑借阅", loan_id)
        return jsonify(id=loan_id)

    @app.delete(prefix + "/loans/<int:loan_id>")
    @authorized("admin")
    def delete_loan(conn, loan_id):
        loan = lock_loan(conn, loan_id)
        if loan["returned_on"] is None:
            raise Problem("仅可删除已归还记录", 409)
        conn.execute(text("DELETE FROM loans WHERE id=:id"), {"id": loan_id})
        audit(conn, "删除借阅", loan_id)
        return jsonify(id=loan_id)

    @app.get(prefix + "/dashboard")
    @authorized("admin", "librarian")
    def dashboard(conn):
        stats = one(conn, """SELECT (SELECT COUNT(*) FROM books) books,COUNT(*) loans,
          COUNT(CASE WHEN returned_on IS NULL THEN 1 END) active,
          COUNT(CASE WHEN borrowed_on>=MAKEDATE(YEAR(CURRENT_DATE),1) THEN 1 END) this_year FROM loans""")
        year = scalar(conn, "SELECT YEAR(CURRENT_DATE)")
        trend = all_rows(conn, """SELECT YEAR(borrowed_on) year,COUNT(*) count FROM loans
                    WHERE borrowed_on>=MAKEDATE(:first,1) GROUP BY YEAR(borrowed_on)""", first=year-4)
        counts = {row["year"]: row["count"] for row in trend}
        categories = all_rows(conn, """SELECT c.name,COUNT(b.id) value FROM categories c
                         LEFT JOIN books b ON b.category_id=c.id GROUP BY c.id,c.name ORDER BY c.id""")
        ranking = all_rows(conn, """SELECT u.display_name name,COUNT(b.id) value FROM books b
                      JOIN users u ON u.id=b.owner_id GROUP BY u.id,u.display_name ORDER BY value DESC,u.id LIMIT 8""")
        logs = all_rows(conn, """SELECT a.id,a.action,a.subject,a.created_at,u.display_name actor FROM audit_logs a
                   JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 10""")
        return jsonify(stats=stats, trend=[{"year": y, "count": counts.get(y, 0)} for y in range(year-4, year+1)],
                       categories=categories, ranking=ranking, logs=date_json(logs))

    if __package__:
        from . import research
    else:
        import research
    research.register(app, prefix, authorized, audit, field, day, integer, json_data,
                      date_json, validate_pdf, Problem, all_rows)
    if __package__:
        from . import services
    else:
        import services
    services.register(app, prefix, authorized, audit, flow, lock_book, lock_loan, field,
                      json_data, date_json, normalize_isbn)
    flow.register(app,prefix,authorized,lock_book,lock_loan,audit,json_data,integer,date_json)
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("LIBRARY_PORT", "5005")))
