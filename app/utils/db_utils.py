from urllib.parse import urlparse
import pymysql


def ensure_database_exists(uri: str):
    parsed = urlparse(uri)
    dbname = parsed.path.lstrip("/") or ""
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 3306
    user = parsed.username or "root"
    password = parsed.password or ""
    conn = pymysql.connect(host=host, port=port, user=user, password=password, autocommit=True)
    with conn.cursor() as cur:
        # 创建数据库（指定字符集）
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{dbname}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        # 关键：设置数据库默认时区为东八区（UTC+8）
        cur.execute(f"USE `{dbname}`")
        cur.execute("SET time_zone = '+8:00'")  # 会话级时区
        cur.execute("SET GLOBAL time_zone = '+8:00'")  # 全局级时区（需管理员权限）
    conn.close()

