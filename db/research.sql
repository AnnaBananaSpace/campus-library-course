CREATE TABLE IF NOT EXISTS projects (
 id VARCHAR(20) PRIMARY KEY, title VARCHAR(100) NOT NULL,
 category ENUM('国家级','省部级','横向','校级') NOT NULL,
 leader_id INT NOT NULL, start_date DATE NOT NULL, end_date DATE NOT NULL,
 budget DECIMAL(12,2) NOT NULL, status ENUM('进行中','已结题','延期','终止') NOT NULL,
 attachment_name VARCHAR(160), attachment MEDIUMBLOB,
 created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
 FOREIGN KEY(leader_id) REFERENCES users(id), CHECK(end_date>=start_date AND budget>=0)
);
CREATE TABLE IF NOT EXISTS papers (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, title VARCHAR(200) NOT NULL, authors VARCHAR(200) NOT NULL,
 journal VARCHAR(100) NOT NULL, publication_year INT NOT NULL, doi VARCHAR(50) UNIQUE,
 project_id VARCHAR(20), representative BOOLEAN NOT NULL DEFAULT FALSE,
 attachment_name VARCHAR(160), attachment MEDIUMBLOB,
 created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
 FOREIGN KEY(project_id) REFERENCES projects(id), INDEX(publication_year)
);
INSERT IGNORE INTO menus VALUES (5,'projects','科研项目',5),(6,'papers','论文成果',6),(7,'research','科研看板',7);
INSERT IGNORE INTO role_menus VALUES (1,5),(1,6),(1,7),(2,5),(2,6),(2,7);
