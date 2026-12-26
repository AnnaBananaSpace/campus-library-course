"""Copy-level lending. All writes acquire the book row before touching its queue."""
from sqlalchemy import text


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def rows(conn, sql, **args):
    return [dict(row) for row in conn.execute(text(sql), args).mappings()]


def change(conn, sql, **args):
    return conn.execute(text(sql), args)


FREE = """ FROM copies cp WHERE cp.book_id=:book AND cp.condition_code='good'
    AND NOT EXISTS(SELECT 1 FROM loan_items i JOIN loans l ON l.id=i.loan_id
                   WHERE i.copy_id=cp.id AND l.returned_on IS NULL)
    AND NOT EXISTS(SELECT 1 FROM holds h WHERE h.protected_copy=cp.id)"""
AVAILABLE = "(SELECT COUNT(*) " + FREE.replace(":book", "b.id") + ")"


def resize(conn, book, total):
    count, top = change(conn, """SELECT COALESCE(SUM(condition_code!='retired'),0),
        COALESCE(MAX(serial),0) FROM copies WHERE book_id=:book""", book=book).one()
    delta = total - int(count)
    if delta > 0:
        conn.execute(text("INSERT INTO copies(book_id,serial) VALUES(:book,:serial)"),
                     [dict(book=book, serial=top+n+1) for n in range(delta)])
    elif delta < 0:
        removable = rows(conn, "SELECT cp.id" + FREE + " ORDER BY cp.serial DESC LIMIT :n",
                         book=book, n=-delta)
        if len(removable) != -delta:
            raise Problem("只能缩减空闲单册，请先处理在借、留书和维修记录", 409)
        conn.execute(text("UPDATE copies SET condition_code='retired' WHERE id=:id"), removable)


def dispatch(conn, book):
    change(conn, """UPDATE holds SET state='expired' WHERE book_id=:book
        AND state='ready' AND expires_at<=NOW()""", book=book)
    waiting = rows(conn, """SELECT id FROM holds WHERE book_id=:book
        AND state='waiting' ORDER BY id""", book=book)
    if waiting:
        copies = rows(conn, "SELECT cp.id"+FREE+" ORDER BY cp.serial LIMIT :n",
                      book=book, n=len(waiting))
        for hold, copy in zip(waiting, copies):
            change(conn, """UPDATE holds SET state='ready',copy_id=:copy,
                   expires_at=DATE_ADD(NOW(), INTERVAL 48 HOUR) WHERE id=:id""",
                   copy=copy["id"], id=hold["id"])


def take(conn, book, reader, requested=None):
    dispatch(conn, book)
    reserved = rows(conn, """SELECT id,copy_id FROM holds WHERE book_id=:book
                    AND active_user=:reader AND state='ready'""", book=book, reader=reader)
    if reserved:
        selected = reserved[0]
        if requested and requested != selected["copy_id"]:
            raise Problem("请领取该读者已保留的单册", 409)
        change(conn, "UPDATE holds SET state='claimed' WHERE id=:id", id=selected["id"])
        return selected["copy_id"]
    free = rows(conn, "SELECT cp.id"+FREE+" AND (:cid=0 OR cp.id=:cid) ORDER BY cp.serial LIMIT 1",
                book=book, cid=requested or 0)
    if not free:
        raise Problem("单册已借出、维修或为其他读者保留，可加入预约队列", 409)
    return free[0]["id"]


def expire_due(conn, lock):
    for item in rows(conn, """SELECT DISTINCT book_id FROM holds WHERE state='ready'
                       AND expires_at<=NOW() ORDER BY book_id"""):
        lock(conn, item["book_id"])
        dispatch(conn, item["book_id"])


def register(app, prefix, authorized, lock, lock_loan, audit, body, integer, date_json):
    from flask import g, jsonify

    @app.get(prefix + "/circulation")
    @authorized()
    def overview(conn):
        expire_due(conn, lock)
        staff = g.user["role"] != "reader"
        uid = 0 if staff else g.user["id"]
        copies = rows(conn, """SELECT cp.id,cp.book_id,cp.serial,b.title,b.isbn,b.archived,
            CASE WHEN l.id IS NOT NULL THEN 'loan' WHEN h.id IS NOT NULL THEN 'ready'
                 WHEN cp.condition_code='repair' THEN 'repair'
                 WHEN b.archived THEN 'archived' ELSE 'free' END state,
            IF(:uid=0 OR :uid=l.reader_id,l.id,NULL) loan_id,
            IF(:uid=0 OR :uid=l.reader_id,l.due_on,NULL) due_on,
            IF(:uid=0 OR :uid=l.reader_id,i.renewed_at,NULL) renewed_at,
            IF(:uid=0 OR :uid=l.reader_id,u.display_name,NULL) borrower
            FROM copies cp JOIN books b ON b.id=cp.book_id
            LEFT JOIN (loan_items i JOIN loans l ON l.id=i.loan_id AND l.returned_on IS NULL)
                ON i.copy_id=cp.id
            LEFT JOIN users u ON u.id=l.reader_id LEFT JOIN holds h ON h.protected_copy=cp.id
            WHERE cp.condition_code!='retired' ORDER BY b.id,cp.serial""",uid=uid)
        holds = rows(conn, """SELECT h.id,h.book_id,b.title,h.reader_id,u.display_name reader,
            h.state,h.created_at,h.expires_at,h.copy_id,
            IF(h.state='waiting',(SELECT COUNT(*) FROM holds q WHERE q.book_id=h.book_id
                AND q.state='waiting' AND q.id<=h.id),NULL) position
            FROM holds h JOIN users u ON u.id=h.reader_id JOIN books b ON b.id=h.book_id
            WHERE (:uid=0 OR h.reader_id=:uid)
            ORDER BY FIELD(h.state,'ready','waiting','claimed','cancelled','expired'), h.id""",uid=uid)
        return jsonify(copies=date_json(copies), holds=date_json(holds),
                       today=str(change(conn, "SELECT CURRENT_DATE").scalar()))

    @app.post(prefix + "/holds")
    @authorized()
    def reserve(conn):
        data = body()
        book = integer(data.get("book_id"), "book_id")
        reader = integer(data.get("reader_id", g.user["id"]), "reader_id")
        if g.user["role"] == "reader" and reader != g.user["id"]:
            raise Problem("只能为本人预约", 403)
        if lock(conn, book)["archived"]:
            raise Problem("该书已下架", 409)
        dispatch(conn, book)
        if not rows(conn, """SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
                     WHERE u.id=:reader AND r.code='reader'""", reader=reader):
            raise Problem("读者不存在", 404)
        if rows(conn, """SELECT id FROM loans WHERE book_id=:book AND reader_id=:reader
                AND returned_on IS NULL""",book=book,reader=reader):
            raise Problem("已借阅该书，请先归还",409)
        if rows(conn,"SELECT id FROM holds WHERE book_id=:book AND active_user=:reader",
                book=book,reader=reader):
            raise Problem("已有有效预约，请勿重复提交",409)
        key=change(conn,"INSERT INTO holds(book_id,reader_id) VALUES(:book,:reader)",
                   book=book,reader=reader).lastrowid
        dispatch(conn, book)
        audit(conn, "预约图书", f"书目 {book} · 预约 {key}")
        return jsonify(rows(conn,"SELECT id,state,copy_id FROM holds WHERE id=:id",id=key)[0]),201

    @app.delete(prefix + "/holds/<int:key>")
    @authorized()
    def cancel(conn,key):
        found=rows(conn,"SELECT book_id,reader_id FROM holds WHERE id=:id",id=key)
        if not found or (g.user["role"]=="reader" and found[0]["reader_id"]!=g.user["id"]):
            raise Problem("预约不存在",404)
        book=found[0]["book_id"]
        lock(conn,book)
        dispatch(conn,book)
        if change(conn,"""UPDATE holds SET state='cancelled' WHERE id=:id
                AND state IN ('ready','waiting')""",id=key).rowcount!=1:
            raise Problem("预约已结束",409)
        dispatch(conn,book)
        audit(conn,"取消预约",key)
        return jsonify(id=key)

    @app.post(prefix + "/loans/<int:key>/renew")
    @authorized()
    def renew(conn,key):
        item=lock_loan(conn,key)
        if g.user["role"]=="reader" and item["reader_id"]!=g.user["id"]:
            raise Problem("借阅不存在",404)
        book=item["book_id"]
        dispatch(conn,book)
        if item["returned_on"] or item["due_on"]<change(conn,"SELECT CURRENT_DATE").scalar():
            raise Problem("逾期或已归还的借阅不可续借",409)
        if rows(conn,"SELECT id FROM holds WHERE book_id=:book AND state='waiting'",book=book):
            raise Problem("已有读者排队，暂不可续借",409)
        if not change(conn,"UPDATE loan_items SET renewed_at=NOW() WHERE loan_id=:id AND renewed_at IS NULL",
                      id=key).rowcount:
            raise Problem("每笔借阅只能续借一次",409)
        change(conn,"UPDATE loans SET due_on=DATE_ADD(due_on, INTERVAL 14 DAY) WHERE id=:id",id=key)
        audit(conn,"续借 14 天",key)
        return jsonify(id=key)

    @app.patch(prefix + "/copies/<int:key>")
    @authorized("admin","librarian")
    def repair(conn,key):
        condition=body().get("condition")
        if condition not in ("good","repair"):
            raise Problem("单册状态无效")
        found=rows(conn,"SELECT book_id FROM copies WHERE id=:id",id=key)
        if not found:
            raise Problem("单册不存在",404)
        book=found[0]["book_id"]
        lock(conn,book)
        dispatch(conn,book)
        if condition=="repair" and not rows(conn,"SELECT cp.id"+FREE+" AND cp.id=:id",book=book,id=key):
            raise Problem("仅空闲单册可送修",409)
        before="good" if condition=="repair" else "repair"
        if not change(conn,"""UPDATE copies SET condition_code=:state WHERE id=:id
                      AND condition_code=:before""",state=condition,id=key,before=before).rowcount:
            raise Problem("状态已变化，请刷新",409)
        dispatch(conn,book)
        audit(conn,"送修" if condition=="repair" else "修复入库",f"单册 {key}")
        return jsonify(id=key)

