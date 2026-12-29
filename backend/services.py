"""Reader services and staff follow-up. All reminders stay inside this application."""
from flask import g, jsonify


def register(app, prefix, authorized, audit, flow, lock_book, lock_loan, field,
             body, dates, normalize_isbn):
    rows, execute, problem = flow.rows, flow.change, flow.Problem

    @app.get(prefix + "/services")
    @authorized()
    def services(conn):
        reader = g.user["role"] == "reader"
        uid = g.user["id"] if reader else 0
        flow.expire_due(conn, lock_book)
        loans = rows(conn, """SELECT l.id, l.book_id, b.title, b.isbn, u.display_name reader,
            i.copy_id, i.renewed_at, l.due_on, DATEDIFF(l.due_on,CURRENT_DATE) remaining,
            r.sent_at, r.seen_at, (DATE(r.sent_at)=CURRENT_DATE) reminded,
            EXISTS(SELECT 1 FROM holds h WHERE h.book_id=b.id AND h.state='waiting') queued
            FROM loans l JOIN books b ON b.id=l.book_id JOIN users u ON u.id=l.reader_id
            JOIN loan_items i ON i.loan_id=l.id
            LEFT JOIN reminders r ON r.loan_id=l.id AND r.sent_on=(
              SELECT MAX(m.sent_on) FROM reminders m WHERE m.loan_id=l.id)
            WHERE l.returned_on IS NULL AND (:uid=0 OR l.reader_id=:uid)
            ORDER BY l.due_on,l.id""", uid=uid)
        if not reader:
            return jsonify(loans=dates(loans))
        holds = rows(conn, """SELECT h.id,b.title,h.book_id,h.state,h.expires_at,h.copy_id
            FROM holds h JOIN books b ON h.book_id=b.id WHERE h.active_user=:uid
            ORDER BY h.id""", uid=uid)
        saved = rows(conn, """SELECT b.id,b.title,b.author,b.archived,c.name category,""" +
                     flow.AVAILABLE + """ available FROM reading_list s JOIN books b ON b.id=s.book_id
                     JOIN categories c ON c.id=b.category_id WHERE s.reader_id=:uid
                     ORDER BY s.saved_at DESC,b.id""", uid=uid)
        picks = rows(conn, """SELECT b.id,b.title,b.author,c.name category,
            EXISTS(SELECT 1 FROM reading_list s JOIN books a ON a.id=s.book_id
                   WHERE s.reader_id=:uid AND a.category_id=b.category_id) similar,
            (SELECT COUNT(*) FROM loans l WHERE l.book_id=b.id) popularity,""" +
                     flow.AVAILABLE + """ available FROM books b JOIN categories c ON c.id=b.category_id
            WHERE b.archived=0 AND NOT EXISTS(SELECT 1 FROM reading_list s
            WHERE s.reader_id=:uid AND s.book_id=b.id)
            AND NOT EXISTS(SELECT 1 FROM loans l WHERE l.reader_id=:uid AND l.book_id=b.id)
            AND NOT EXISTS(SELECT 1 FROM holds h WHERE h.active_user=:uid AND h.book_id=b.id)
            HAVING available>0 ORDER BY similar DESC,popularity DESC,b.id DESC LIMIT 4""", uid=uid)
        return jsonify(loans=dates(loans), saved=saved, picks=picks, holds=dates(holds))

    @app.route(prefix + "/shelf/<int:key>", methods=["PUT", "DELETE"])
    @authorized("reader")
    def shelf(conn, key):
        from flask import request
        book = lock_book(conn, key)
        if request.method == "PUT":
            if book["archived"]:
                raise problem("该书已下架", 409)
            query = "INSERT IGNORE INTO reading_list(reader_id,book_id) VALUES(:uid,:book)"
        else:
            query = "DELETE FROM reading_list WHERE reader_id=:uid AND book_id=:book"
        execute(conn, query, uid=g.user["id"], book=key)
        return jsonify(id=key)

    @app.post(prefix + "/loans/<int:key>/reminder")
    @authorized("admin", "librarian")
    def remind(conn, key):
        lock_loan(conn, key)
        if rows(conn, "SELECT loan_id FROM reminders WHERE loan_id=:key AND sent_on=CURRENT_DATE", key=key):
            raise problem("今天已提醒过该读者", 409)
        result = execute(conn, """INSERT INTO reminders(loan_id,sent_on,sender_id)
            SELECT id,CURRENT_DATE,:uid FROM loans WHERE id=:key AND returned_on IS NULL
            AND due_on<=DATE_ADD(CURRENT_DATE, INTERVAL 7 DAY)
""",
                         key=key, uid=g.user["id"])
        if not result.rowcount:
            raise problem("今日已提醒，或该借阅不在到期前七天及逾期范围内", 409)
        audit(conn, "发送站内提醒", key)
        return jsonify(id=key), 201

    @app.patch(prefix + "/loans/<int:key>/reminder")
    @authorized("reader")
    def seen(conn, key):
        count = execute(conn, """UPDATE reminders r JOIN loans l ON l.id=r.loan_id
            SET r.seen_at=NOW() WHERE l.reader_id=:uid AND l.id=:key AND r.seen_at IS NULL""",
                        key=key, uid=g.user["id"]).rowcount
        if not count:
            raise problem("没有未读提醒", 404)
        return jsonify(id=key)

    @app.get(prefix + "/suggestions")
    @authorized()
    def suggestions(conn):
        uid = g.user["id"] if g.user["role"] == "reader" else 0
        items = rows(conn, """SELECT s.id,s.title,s.author,s.isbn,s.reason,s.state,s.reply,
            s.submitted_at,s.decided_at,u.display_name reader,v.display_name reviewer,
            b.id book_id FROM suggestions s JOIN users u ON u.id=s.reader_id
            LEFT JOIN users v ON v.id=s.reviewer_id LEFT JOIN books b ON b.isbn=s.isbn
            WHERE :uid=0 OR s.reader_id=:uid ORDER BY (s.state='pending') DESC,s.id DESC""", uid=uid)
        return jsonify(items=dates(items))

    @app.post(prefix + "/suggestions")
    @authorized("reader")
    def suggest(conn):
        data = body()
        isbn = field(data, "isbn", 20, optional=True)
        if isbn:
            isbn = normalize_isbn(isbn)
            if rows(conn, "SELECT id FROM books WHERE isbn=:isbn", isbn=isbn):
                raise problem("馆内已有该 ISBN，请先在图书目录查询", 409)
        item = execute(conn, """INSERT INTO suggestions(reader_id,title,author,isbn,reason)
            VALUES(:uid,:title,:author,:isbn,:reason)""", uid=g.user["id"], isbn=isbn or None,
                       title=field(data, "title", 160), author=field(data, "author", 100),
                       reason=field(data, "reason", 250))
        audit(conn, "提交荐购", item.lastrowid)
        return jsonify(id=item.lastrowid), 201

    @app.patch(prefix + "/suggestions/<int:key>")
    @authorized()
    def decide(conn, key):
        data = body()
        state = data.get("state")
        reader = g.user["role"] == "reader"
        if (reader and state != "withdrawn") or (not reader and state not in ("accepted", "declined")):
            raise problem("无权执行该操作", 403)
        reply = None if reader else field(data, "reply", 250)
        count = execute(conn, """UPDATE suggestions SET state=:state,reply=:reply,
            reviewer_id=:reviewer,decided_at=NOW() WHERE id=:key AND state='pending'
            AND (:uid=0 OR reader_id=:uid)""", state=state, reply=reply, key=key,
                        reviewer=None if reader else g.user["id"], uid=g.user["id"] if reader else 0).rowcount
        if not count:
            raise problem("申请已处理或不存在", 409)
        audit(conn, "撤回荐购" if reader else "回复荐购", key)
        return jsonify(id=key)
