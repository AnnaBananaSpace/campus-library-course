"""Run against a dedicated demo instance. It creates and removes its own records."""
import concurrent.futures
from datetime import date, timedelta
from io import BytesIO
from pypdf import PdfWriter
import json
import os
from pathlib import Path
import statistics
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = os.environ.get("LIBRARY_TEST_URL", "http://127.0.0.1:5005") + "/api/v1"
PASSWORD = os.environ["LIBRARY_ADMIN_PASSWORD"]
RESULTS = []


def call(path, method="GET", body=None, token=None, expected=200, raw=False):
    headers = {"Authorization": "Bearer "+token} if token else {}
    if isinstance(body, dict):
        body = json.dumps(body, ensure_ascii=False).encode()
        headers["Content-Type"] = "application/json"
    elif body:
        headers["Content-Type"] = "multipart/form-data; boundary=book-test-boundary"
    try:
        response = urlopen(Request(BASE+path, data=body, headers=headers, method=method), timeout=20)
    except HTTPError as error:
        response = error
    with response:
        content = response.read()
        status = response.status
    assert status in (expected if isinstance(expected, tuple) else (expected,)), (path, expected, status, content)
    return (status, content) if raw else (status, json.loads(content))


def login(user):
    return call("/auth/login", "POST", dict(username=user, password=PASSWORD))[1]["token"]


def record(label):
    print("PASS", label, flush=True)
    RESULTS.append(label)


def sample_pdf(pages=1, encrypted=False):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    if encrypted:
        writer.encrypt("test-only")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def main():
    call("/health")
    call("/books", expected=401)
    call("/books", token="invalid", expected=401)
    call("/auth/login", "POST", dict(username="admin", password="invalid"), expected=401)
    admin, reader, reader2, librarian = (login(x) for x in ("admin", "reader", "reader2", "librarian"))
    assert len(call("/auth/me", token=admin)[1]["menus"]) == 3
    assert len(call("/auth/me", token=reader)[1]["menus"]) == 2
    call("/dashboard", token=reader, expected=403)
    call("/books", "POST", {}, reader, 403)
    record("登录、令牌校验及角色权限")
    prefix = "978" + str(time.time_ns())[-9:]
    check = -sum(int(n) * (1, 3)[i % 2] for i, n in enumerate(prefix)) % 10
    book = dict(isbn=prefix + str(check), title="自动验收测试书", author="测试作者",
                publisher="测试出版社", published_on="2020-03-11", category_id=1, stock_total=1,
                summary="自动测试数据", archived=False)
    call("/books", "POST", dict(book, published_on="2025-02-29"), admin, 400)
    created = call("/books", "POST", book, admin, 201)[1]["id"]
    for invalid in ("9780000000000", "0-8044-2957-0", "1234567890128", "0--8044-2957-X"):
        call("/books", "POST", dict(book, isbn=invalid), admin, 400)
        call(f"/books/{created}", "PUT", dict(book, isbn=invalid), admin, 400)
    other = call("/books", "POST", dict(book, isbn="0-8044-2957-x"), admin, 201)[1]["id"]
    assert call(f"/books/{other}", token=admin)[1]["book"]["isbn"] == "080442957X"
    call("/books", "POST", dict(book, isbn="080442957X"), admin, 409)
    record("ISBN-10、ISBN-13 校验及格式归一化")
    call("/books", "POST", book, admin, 409)
    found = call("/books?q=%E6%B5%8B%E8%AF%95&category=1&status=active&order=asc&size=1", token=admin)[1]
    assert found["total"] >= 2 and len(found["items"]) == 1
    call("/books/" + str(other), "PUT", dict(book, isbn="0-306-40615-2",
                                         archived=True, summary="修改成功"), librarian)
    archived = call("/books?status=archived", token=reader)[1]["items"]
    assert any(row["id"] == other for row in archived)
    call("/books/"+str(other), "DELETE", token=admin)
    record("图书增删改查、模糊筛选及输入冲突")
    path = "/books/" + str(created)
    pdf = sample_pdf(2)
    upload = b'--book-test-boundary\r\nContent-Disposition: form-data; name="file"; filename="demo.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
    end = b"\r\n--book-test-boundary--\r\n"
    call(path+"/attachment", "POST", upload+b"wrong"+end, admin, 400)
    call(path+"/attachment", "POST", upload+pdf+end, admin, 201)
    for bad in (b"%PDF-1.7\n%%EOF\n", pdf[:-10], sample_pdf(0), sample_pdf(encrypted=True),
                pdf + b" " * (5 * 1024 * 1024)):
        call(path+"/attachment", "POST", upload+bad+end, admin, 400)
    call(path+"/attachment", "POST", upload.replace(b".pdf", b".txt")+pdf+end, admin, 400)
    call(path+"/attachment", "POST", upload+pdf+end, reader, 403)
    assert call(path+"/attachment", token=reader, raw=True)[1] == pdf
    record("PDF 校验、上传和下载")
    deadline = (date.today()+timedelta(days=15)).isoformat()
    def attempt(reader_id):
        return call("/loans","POST",dict(book_id=created,reader_id=reader_id,due_on=deadline),admin,(201,409))
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        attempts = list(pool.map(attempt, (3,4)))
    assert sorted(status for status,_ in attempts) == [201,409]
    loan_id = next(result["id"] for status,result in attempts if status == 201)
    loan = "/loans/" + str(loan_id)
    admin_details = call(loan, token=admin)[1]
    owner, other_reader = (reader, reader2) if admin_details["reader_id"] == 3 else (reader2, reader)
    assert call(path, token=admin)[1]["book"]["available"] == 0
    assert len(call(path, token=owner)[1]["loans"]) == 1
    assert call(path, token=other_reader)[1]["loans"] == []
    call(loan, token=other_reader, expected=404)
    call(path, "DELETE", token=admin, expected=409)
    call(loan, "DELETE", token=admin, expected=409)
    record("并发抢借最后一册仅一人成交，读者数据隔离")
    call(loan, "PATCH", dict(due_on="2020-01-01"), librarian, 400)
    call(loan, "PATCH", dict(due_on=deadline,note="验收调整"), librarian)
    call(loan, "PATCH", dict(return_book=True), librarian)
    call(loan, "PATCH", dict(return_book=True), librarian, 409)
    assert call(path, token=admin)[1]["book"]["available"] == 1
    call(loan, "DELETE", token=librarian, expected=403)
    call(loan, "DELETE", token=admin)
    call(path, "DELETE", token=admin)
    record("借阅修改、归还、重复归还和删除")
    dash = call("/dashboard", token=admin)[1]
    assert len(dash["trend"]) == 5 and len(dash["logs"]) == 10 and len(dash["categories"]) >= 5
    assert all(row["actor"] and row["created_at"] for row in dash["logs"])
    record("看板统计与最近十条日志")
    for _ in range(8):
        call("/books?size=12", token=admin)
    def timed(index):
        start = time.perf_counter()
        call("/books?size=12", token=admin)
        return (time.perf_counter()-start)*1000
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        start = time.perf_counter()
        timings = list(pool.map(timed,range(120)))
        wall = time.perf_counter()-start
    timings.sort()
    result = dict(groups=RESULTS, requests=len(timings), concurrency=8, errors=0,
                  p50_ms=round(statistics.median(timings),2), p95_ms=round(timings[113],2),
                  throughput_rps=round(len(timings)/wall,1))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if os.environ.get("LIBRARY_TEST_RESULT"):
        Path(os.environ["LIBRARY_TEST_RESULT"]).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
