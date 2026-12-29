CREATE TABLE IF NOT EXISTS reading_list (
 reader_id INT NOT NULL, book_id INT NOT NULL, saved_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(reader_id,book_id), FOREIGN KEY(reader_id) REFERENCES users(id),
 FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS reminders (
 loan_id INT NOT NULL, sent_on DATE NOT NULL, sender_id INT NOT NULL,
 sent_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, seen_at DATETIME,
 PRIMARY KEY(loan_id,sent_on), FOREIGN KEY(loan_id) REFERENCES loans(id) ON DELETE CASCADE,
 FOREIGN KEY(sender_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS suggestions (
 id INT PRIMARY KEY AUTO_INCREMENT, reader_id INT NOT NULL, title VARCHAR(160) NOT NULL,
 author VARCHAR(100) NOT NULL, isbn VARCHAR(20), reason VARCHAR(250) NOT NULL,
 state ENUM('pending','accepted','declined','withdrawn') NOT NULL DEFAULT 'pending',
 reply VARCHAR(250), reviewer_id INT, submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP, decided_at DATETIME,
 active_title VARCHAR(160) GENERATED ALWAYS AS (IF(state='pending',title,NULL)) STORED,
 UNIQUE(reader_id,active_title,author), FOREIGN KEY(reader_id) REFERENCES users(id),
 FOREIGN KEY(reviewer_id) REFERENCES users(id)
);
INSERT IGNORE INTO menus VALUES (8,'desk','到期管理',5),(9,'shelf','我的书房',0),(10,'requests','新书荐购',6);
INSERT IGNORE INTO role_menus VALUES (1,8),(2,8),(3,9),(1,10),(2,10),(3,10);
UPDATE menus SET position=id+2 WHERE id IN (5,6,7);
