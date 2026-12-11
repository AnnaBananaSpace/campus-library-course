CREATE TABLE roles (
 id SMALLINT PRIMARY KEY, code VARCHAR(24) NOT NULL UNIQUE, label VARCHAR(40) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE menus (
 id SMALLINT PRIMARY KEY, code VARCHAR(24) NOT NULL UNIQUE, label VARCHAR(40) NOT NULL, position SMALLINT NOT NULL
) ENGINE=InnoDB;
CREATE TABLE role_menus (
 role_id SMALLINT NOT NULL, menu_id SMALLINT NOT NULL, PRIMARY KEY(role_id,menu_id),
 FOREIGN KEY(role_id) REFERENCES roles(id), FOREIGN KEY(menu_id) REFERENCES menus(id)
) ENGINE=InnoDB;
CREATE TABLE users (
 id INT AUTO_INCREMENT PRIMARY KEY, username VARCHAR(40) NOT NULL UNIQUE,
 display_name VARCHAR(60) NOT NULL, password_hash VARCHAR(255) NOT NULL, role_id SMALLINT NOT NULL,
 FOREIGN KEY(role_id) REFERENCES roles(id)
) ENGINE=InnoDB;
CREATE TABLE categories (
 id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(40) NOT NULL UNIQUE
) ENGINE=InnoDB;
CREATE TABLE books (
 id INT AUTO_INCREMENT PRIMARY KEY, isbn VARCHAR(20) NOT NULL UNIQUE, title VARCHAR(160) NOT NULL,
 author VARCHAR(120) NOT NULL, publisher VARCHAR(120) NOT NULL, published_on DATE NOT NULL,
 category_id INT NOT NULL, owner_id INT NOT NULL, stock_total INT NOT NULL, archived BOOLEAN NOT NULL DEFAULT FALSE,
 summary VARCHAR(1000) NOT NULL, attachment_name VARCHAR(160), attachment LONGBLOB,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK(stock_total BETWEEN 1 AND 9999), FOREIGN KEY(category_id) REFERENCES categories(id),
 FOREIGN KEY(owner_id) REFERENCES users(id), INDEX(category_id,archived,published_on)
) ENGINE=InnoDB;
CREATE TABLE loans (
 id INT AUTO_INCREMENT PRIMARY KEY, book_id INT NOT NULL, reader_id INT NOT NULL, operator_id INT NOT NULL,
 borrowed_on DATE NOT NULL, due_on DATE NOT NULL, returned_on DATE, note VARCHAR(250) NOT NULL DEFAULT '',
 FOREIGN KEY(book_id) REFERENCES books(id), FOREIGN KEY(reader_id) REFERENCES users(id),
 FOREIGN KEY(operator_id) REFERENCES users(id), CHECK(due_on >= borrowed_on),
 CHECK(returned_on IS NULL OR returned_on >= borrowed_on), INDEX(book_id,returned_on), INDEX(reader_id,borrowed_on)
) ENGINE=InnoDB;
CREATE TABLE audit_logs (
 id BIGINT AUTO_INCREMENT PRIMARY KEY, actor_id INT NOT NULL, action VARCHAR(50) NOT NULL,
 subject VARCHAR(180) NOT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(actor_id) REFERENCES users(id)
) ENGINE=InnoDB;
