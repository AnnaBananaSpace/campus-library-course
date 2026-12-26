"""Library research collections. Only staff can view or edit research records."""
from datetime import date
from io import BytesIO
import re

from flask import jsonify, request, send_file
from sqlalchemy import text


def register(app, prefix, authorized, audit, field, day, integer, body, dates, pdf, problem, rows):
    staff = authorized("admin", "librarian")

    def leaders(conn):
        return rows(conn, """SELECT u.id,u.display_name name FROM users u
            JOIN roles r ON r.id=u.role_id WHERE r.code IN ('admin','librarian')""")

    @app.get(prefix + "/research")
    @staff
    def collection(conn):
        projects = rows(conn, """SELECT p.id,p.title,p.category,p.leader_id,u.display_name leader,
            p.start_date,p.end_date,p.budget,p.status,p.attachment_name,p.created_at
            FROM projects p JOIN users u ON p.leader_id=u.id ORDER BY p.id""")
        papers = rows(conn, """SELECT id,title,authors,journal,publication_year,doi,
            project_id,representative,attachment_name,created_at FROM papers ORDER BY id DESC""")
        logs = rows(conn, """SELECT a.id,a.action,a.subject,a.created_at,u.display_name actor
            FROM audit_logs a JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 10""")
        return jsonify(projects=dates(projects), papers=dates(papers), leaders=leaders(conn),
                       logs=dates(logs), year=date.today().year)

    def ensure(conn, table, key):
        if not rows(conn, f"SELECT id FROM {table} WHERE id=:key FOR UPDATE", key=key):
            raise problem("记录不存在，请刷新", 404)

    def project(conn, data):
        item = dict(title=field(data, "title", 100), category=field(data, "category", 10),
                    status=field(data, "status", 10), leader_id=integer(data.get("leader_id"), "负责人"),
                    start_date=day(data, "start_date"), end_date=day(data, "end_date"),
                    budget=str(data.get("budget", "")))
        if item["leader_id"] not in [u["id"] for u in leaders(conn)]:
            raise problem("负责人无效")
        if item["category"] not in ("国家级", "省部级", "校级", "横向") or item["status"] not in (
                "进行中", "已结题", "延期", "终止"):
            raise problem("类别或状态无效")
        if item["end_date"] < item["start_date"]:
            raise problem("截止日期早于开始日期")
        if not re.fullmatch(r"[0-9]{1,10}(\.[0-9]{1,2})?", item["budget"]):
            raise problem("预算应为非负金额，最多两位小数")
        return item

    def paper(conn, data):
        doi = field(data, "doi", 50, optional=True) if data.get("doi") is not None else ""
        if doi and not re.fullmatch(r"10\.[0-9]{4,9}/\S+", doi):
            raise problem("DOI 格式无效")
        if type(data.get("representative")) is not bool:
            raise problem("请选择是否代表作")
        link = data.get("project_id")
        if link is not None:
            link = field(data, "project_id", 20)
            ensure(conn, "projects", link)
        return dict(title=field(data, "title", 200), authors=field(data, "authors", 200),
                    journal=field(data, "journal", 100), doi=doi or None, project_id=link,
                    publication_year=integer(data.get("publication_year"), "年份", 1800, date.today().year),
                    representative=data["representative"])

    def routes(table, parse, label):
        # Both table identifiers and column lists are fixed in this module.
        url = prefix + "/" + table

        @staff
        def save(conn, key=None):
            data = body()
            values = parse(conn, data)
            creating = key is None
            if creating:
                if table == "projects":
                    key = field(data, "id", 20)
                    if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
                        raise problem("编号仅支持字母、数字、下划线和短横线")
                    values["id"] = key
                cols = ",".join(values)
                params = ",".join(":" + col for col in values)
                result = conn.execute(text(f"INSERT INTO {table} ({cols}) VALUES ({params})"), values)
                key = key or result.lastrowid
            else:
                ensure(conn, table, key)
                assignments = ",".join(f"{col}=:{col}" for col in values)
                conn.execute(text(f"UPDATE {table} SET {assignments} WHERE id=:key"), dict(values, key=key))
            audit(conn, ("新增" if creating else "编辑") + label, key)
            return jsonify(id=key), 201 if creating else 200

        @staff
        def remove(conn, key):
            ensure(conn, table, key)
            if table == "projects" and rows(conn, "SELECT id FROM papers WHERE project_id=:key", key=key):
                raise problem("请先调整关联论文的归属", 409)
            conn.execute(text(f"DELETE FROM {table} WHERE id=:key"), dict(key=key))
            audit(conn, "删除" + label, key)
            return jsonify(id=key)

        @staff
        def attachment(conn, key):
            ensure(conn, table, key)
            if request.method in ("GET", "HEAD"):
                record = rows(conn, f"SELECT attachment_name,attachment FROM {table} WHERE id=:key", key=key)[0]
                if not record["attachment"]:
                    raise problem("未上传附件", 404)
                return send_file(BytesIO(record["attachment"]), download_name=record["attachment_name"],
                                 as_attachment=True, mimetype="application/pdf", max_age=0)
            file = request.files.get("file")
            name = (file.filename or "").replace("\\", "/").split("/")[-1] if file else ""
            if not name.lower().endswith(".pdf") or len(name) > 160 or not name.isprintable():
                raise problem("请选择文件名有效的 PDF")
            content = file.stream.read(5242881)
            pdf(content)
            conn.execute(text(f"UPDATE {table} SET attachment_name=:name,attachment=:data WHERE id=:key"),
                         dict(name=name, data=content, key=key))
            audit(conn, "上传" + label + "附件", key)
            return jsonify(name=name), 201

        path = url + ("/<int:key>" if table == "papers" else "/<key>")
        app.add_url_rule(url, table + "_add", save, methods=["POST"])
        app.add_url_rule(path, table + "_edit", save, methods=["PUT"])
        app.add_url_rule(path, table + "_remove", remove, methods=["DELETE"])
        app.add_url_rule(path + "/attachment", table + "_file", attachment, methods=["GET", "POST"])

    routes("projects", project, "项目")
    routes("papers", paper, "论文")
