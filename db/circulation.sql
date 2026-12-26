CREATE TABLE IF NOT EXISTS copies (
 id INT PRIMARY KEY AUTO_INCREMENT, book_id INT NOT NULL, serial INT NOT NULL,
 condition_code ENUM('good','repair','retired') NOT NULL DEFAULT 'good',
 UNIQUE(book_id,serial), FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS loan_items (
 loan_id INT PRIMARY KEY, copy_id INT NOT NULL, renewed_at DATETIME NULL,
 FOREIGN KEY(loan_id) REFERENCES loans(id) ON DELETE CASCADE,
 FOREIGN KEY(copy_id) REFERENCES copies(id), INDEX(copy_id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS holds (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, book_id INT NOT NULL, reader_id INT NOT NULL,
 state ENUM('waiting','ready','claimed','expired','cancelled') NOT NULL DEFAULT 'waiting',
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, expires_at DATETIME, copy_id INT,
 active_user INT GENERATED ALWAYS AS (IF(state IN ('waiting','ready'),reader_id,NULL)) STORED,
 protected_copy INT GENERATED ALWAYS AS (IF(state='ready',copy_id,NULL)) STORED,
 UNIQUE(book_id,active_user), UNIQUE(protected_copy), INDEX(book_id,state,id), INDEX(state,expires_at),
 FOREIGN KEY(book_id) REFERENCES books(id), FOREIGN KEY(reader_id) REFERENCES users(id),
 FOREIGN KEY(copy_id) REFERENCES copies(id),
 CHECK(state <> 'ready' OR (expires_at IS NOT NULL AND copy_id IS NOT NULL))
) ENGINE=InnoDB;
INSERT IGNORE INTO menus VALUES (4,'circulation','流通工作台',4);
INSERT IGNORE INTO role_menus VALUES (1,4),(2,4),(3,4);

