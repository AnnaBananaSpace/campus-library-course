INSERT INTO roles VALUES (1,'admin','管理员'),(2,'librarian','馆员'),(3,'reader','读者');
INSERT INTO menus VALUES (1,'dashboard','运营概览',1),(2,'books','图书目录',2),(3,'loans','借阅管理',3);
INSERT INTO role_menus VALUES (1,1),(1,2),(1,3),(2,1),(2,2),(2,3),(3,2),(3,3);
INSERT INTO categories(name) VALUES ('计算机科学'),('文学'),('经济管理'),('自然科学'),('艺术设计');
INSERT INTO users(id,username,display_name,role_id,password_hash)
    VALUES(1,'admin','课程管理员',1,@admin_password_hash);
