-- Apply only to a previous course demo database. No user-created ISBNs are recalculated.
START TRANSACTION;
UPDATE books SET isbn='9787020138326' WHERE isbn='9787020138323' AND title='乡土中国' AND summary='课程演示馆藏，用于展示查询、借阅和库存统计。';
UPDATE books SET isbn='9787508692104' WHERE isbn='9787508692106' AND title='原则' AND summary='课程演示馆藏，用于展示查询、借阅和库存统计。';
UPDATE books SET isbn='9787535792303' WHERE isbn='9787535792308' AND title='时间简史' AND summary='课程演示馆藏，用于展示查询、借阅和库存统计。';
UPDATE books SET isbn='9787508674766' WHERE isbn='9787508674768' AND title='设计心理学' AND summary='课程演示馆藏，用于展示查询、借阅和库存统计。';
UPDATE books SET isbn='9787020101382' WHERE isbn='9787020101384' AND title='城南旧事' AND summary='课程演示馆藏，用于展示查询、借阅和库存统计。';
COMMIT;
