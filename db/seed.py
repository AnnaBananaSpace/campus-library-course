"""Initialize the MySQL schema and demo data from an explicit local configuration."""
import argparse
import os
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import create_engine, text
from werkzeug.security import generate_password_hash


def seed(engine, password, with_demo):
    root = Path(__file__).resolve().parent
    with engine.begin() as conn:
        for statement in (root / "schema.sql").read_text(encoding="utf-8").split(";"):
            if statement.strip():
                conn.execute(text(statement))
        password_hash = generate_password_hash(password, method="scrypt")
        conn.execute(text("SET @admin_password_hash=:value"), {"value": password_hash})
        for statement in (root / "seed.sql").read_text(encoding="utf-8").split(";"):
            if statement.strip():
                conn.execute(text(statement))
        if not with_demo:
            return
        accounts = [(2, 'librarian', '值班馆员', 2), (3, 'reader', '读者 陈昕', 3),
                    (4, 'reader2', '读者 林晓', 3)]
        conn.execute(text("""INSERT INTO users(id,username,display_name,role_id,password_hash)
                         VALUES(:id,:username,:name,:role,:password)"""),
                     [dict(id=id_, username=u, name=n, role=r, password=password_hash) for id_,u,n,r in accounts])
        samples = [
            ('9787302423287','算法设计与分析','王红梅','清华大学出版社','2016-02-01',1,6,2),
            ('9787111544937','计算机程序的构造和解释','Harold Abelson 等','机械工业出版社','2016-07-01',1,5,2),
            ('9787020138326','乡土中国','费孝通','人民文学出版社','2019-09-01',2,6,1),
            ('9787544291170','百年孤独','加西亚·马尔克斯','南海出版公司','2017-08-01',2,5,2),
            ('9787508692104','原则','瑞·达利欧','中信出版社','2018-01-01',3,4,1),
            ('9787535792303','时间简史','史蒂芬·霍金','湖南科学技术出版社','2018-01-01',4,4,1),
            ('9787508674766','设计心理学','唐纳德·诺曼','中信出版社','2017-05-01',5,3,2),
            ('9787111558422','深入理解计算机系统','Randal E. Bryant 等','机械工业出版社','2016-11-01',1,7,2),
            ('9787111536062','机器学习','周志华','清华大学出版社','2016-01-01',1,8,1),
            ('9787020101382','城南旧事','林海音','人民文学出版社','2018-04-01',2,2,2),
        ]
        conn.execute(text("""INSERT INTO books(id,isbn,title,author,publisher,published_on,category_id,stock_total,owner_id,summary)
            VALUES(:id,:isbn,:title,:author,:publisher,:published,:category,:stock,:owner,:summary)"""),
                     [dict(id=i,isbn=a,title=b,author=c,publisher=d,published=e,category=f,stock=g,
                           owner=h,summary="课程演示馆藏，用于展示查询、借阅和库存统计。")
                      for i,(a,b,c,d,e,f,g,h) in enumerate(samples,1)])
        today = date.today()
        records = []
        for offset, count in enumerate([9, 14, 10, 19, 24]):
            for j in range(count):
                started = (today - timedelta(days=25+j%16)) if offset == 4 else date(today.year-4+offset,6,1)+timedelta(days=j)
                if offset == 4 and started.year < today.year:
                    started = date(today.year, 1, 1)
                active = offset == 4 and j < 4
                records.append(dict(book=j%len(samples)+1, reader=3+j%2, borrowed=started,
                                    due=started+timedelta(days=55 if j%2 else 14),
                                    returned=None if active else min(today,started+timedelta(days=8))))
        conn.execute(text("""INSERT INTO loans(book_id,reader_id,operator_id,borrowed_on,due_on,returned_on)
                             VALUES(:book,:reader,2,:borrowed,:due,:returned)"""), records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    password = os.environ.get("LIBRARY_ADMIN_PASSWORD", "")
    if not 10 <= len(password) <= 128:
        parser.error("配置 10 至 128 字符的 LIBRARY_ADMIN_PASSWORD")
    url = os.environ.get("LIBRARY_DATABASE_URL")
    if not url:
        parser.error("配置 LIBRARY_DATABASE_URL")
    from upgrade import migrate
    engine = create_engine(url)
    seed(engine, password, args.demo)
    with engine.begin() as conn:
        migrate(conn, args.demo)
    print("数据库已初始化")
