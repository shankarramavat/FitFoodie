import os
import sqlite3
import ssl as ssl_lib
from urllib.parse import parse_qs, unquote, urlparse

from flask import g


def detect_db_config():
    """
    Detect configured database backend in priority order:
    1. PostgreSQL (POSTGRES_URL / POSTGRES_PRISMA_URL / DATABASE_URL=postgres...)
    2. MySQL (DATABASE_URL=mysql... / MYSQL_URL / MYSQLHOST / MYSQL_HOST)
    3. SQLite zero-config fallback (/tmp/fitfoodie.db on Vercel or local fitfoodie.db)
    """
    pg_url = (
        os.getenv("DATABASE_URL_UNPOOLED")
        or os.getenv("POSTGRES_URL_NON_POOLING")
        or os.getenv("POSTGRES_URL")
        or os.getenv("POSTGRES_PRISMA_URL")
    )
    db_url = os.getenv("DATABASE_URL") or os.getenv("MYSQL_URL") or ""

    if pg_url or db_url.startswith(("postgres://", "postgresql://")):
        url = pg_url or db_url
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        sslmode = (query.get("sslmode") or [""])[0].lower()
        host = parsed.hostname or "localhost"
        use_ssl = sslmode != "disable" and host not in ("localhost", "127.0.0.1")
        return {
            "backend": "postgres",
            "host": host,
            "port": parsed.port or 5432,
            "user": unquote(parsed.username or "postgres"),
            "password": unquote(parsed.password or ""),
            "database": parsed.path.lstrip("/") or "postgres",
            "ssl": use_ssl,
        }

    mysql_host = os.getenv("MYSQLHOST") or os.getenv("MYSQL_HOST")
    if db_url.startswith("mysql") or mysql_host:
        if db_url.startswith("mysql"):
            parsed = urlparse(db_url)
            query = parse_qs(parsed.query)
            ssl_mode = (query.get("ssl-mode") or query.get("sslmode") or [""])[0].lower()
            host = parsed.hostname or "localhost"
            user = unquote(parsed.username or "root")
            password = unquote(parsed.password or "")
            port = parsed.port or 3306
            database = parsed.path.lstrip("/") or "defaultdb"
        else:
            host = mysql_host
            user = os.getenv("MYSQLUSER") or os.getenv("MYSQL_USER", "root")
            password = os.getenv("MYSQLPASSWORD") or os.getenv("MYSQL_PASSWORD", "root")
            database = os.getenv("MYSQLDATABASE") or os.getenv("MYSQL_DB", "geeklogin")
            port = int(os.getenv("MYSQLPORT") or os.getenv("MYSQL_PORT", "3306"))
            ssl_mode = ""

        use_ssl = (
            os.getenv("MYSQL_SSL", "").lower() in ("1", "true", "yes", "required")
            or ssl_mode in ("required", "verify_ca", "verify_identity")
            or any(d in host for d in (".aivencloud.com", ".tidbcloud.com", ".psdb.cloud"))
        )
        return {
            "backend": "mysql",
            "host": host,
            "port": int(port),
            "user": user,
            "password": password,
            "database": database,
            "ssl": use_ssl,
        }

    # Zero-config SQLite fallback so app never crashes without cloud DB vars
    if os.getenv("VERCEL") or os.getenv("VERCEL_ENV"):
        sqlite_path = "/tmp/fitfoodie.db"
    else:
        sqlite_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fitfoodie.db")

    return {
        "backend": "sqlite",
        "path": sqlite_path,
    }


class Database:
    def __init__(self, flask_app=None):
        self.app = flask_app
        self.config = detect_db_config()
        if flask_app:
            self.init_app(flask_app)

    def init_app(self, flask_app):
        self.app = flask_app

        @flask_app.teardown_appcontext
        def close_db(error):
            conn = getattr(g, "_db_conn", None)
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    @property
    def backend(self):
        return self.config["backend"]

    @property
    def is_demo_sqlite(self):
        return self.backend == "sqlite"

    def get_connection(self):
        conn = getattr(g, "_db_conn", None)
        if conn is not None:
            if self.backend == "mysql":
                try:
                    conn.ping(reconnect=True)
                    return conn
                except Exception:
                    conn = None
            else:
                return conn

        if self.backend == "postgres":
            import pg8000.dbapi

            kwargs = {
                "host": self.config["host"],
                "port": int(self.config["port"]),
                "user": self.config["user"],
                "password": self.config["password"],
                "database": self.config["database"],
                "timeout": 10,
            }
            if self.config.get("ssl"):
                ssl_ctx = ssl_lib.create_default_context()
                ssl_ctx.check_hostname = False
                ssl_ctx.verify_mode = ssl_lib.CERT_NONE
                kwargs["ssl_context"] = ssl_ctx
            conn = g._db_conn = pg8000.dbapi.connect(**kwargs)
            return conn

        if self.backend == "mysql":
            import pymysql

            kwargs = {
                "host": self.config["host"],
                "port": int(self.config["port"]),
                "user": self.config["user"],
                "password": self.config["password"],
                "db": self.config["database"],
                "connect_timeout": 10,
                "charset": "utf8mb4",
                "cursorclass": pymysql.cursors.DictCursor,
            }
            if self.config.get("ssl"):
                kwargs["ssl"] = {"ssl": {}}
            conn = g._db_conn = pymysql.connect(**kwargs)
            return conn

        # SQLite
        conn = sqlite3.connect(self.config["path"], check_same_thread=False)
        conn.row_factory = sqlite3.Row
        g._db_conn = conn
        return conn

    def _adapt_sql(self, sql):
        if self.backend == "sqlite":
            return sql.replace("%s", "?")
        return sql

    def _row_to_dict(self, cursor, row):
        if row is None:
            return None
        if isinstance(row, dict):
            return row
        if isinstance(row, sqlite3.Row):
            return dict(row)
        cols = [desc[0] for desc in cursor.description]
        return dict(zip(cols, row))

    def query_one(self, sql, params=()):
        conn = self.get_connection()
        cur = conn.cursor()
        try:
            cur.execute(self._adapt_sql(sql), params)
            row = cur.fetchone()
            return self._row_to_dict(cur, row)
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            cur.close()

    def query_all(self, sql, params=()):
        conn = self.get_connection()
        cur = conn.cursor()
        try:
            cur.execute(self._adapt_sql(sql), params)
            rows = cur.fetchall() or []
            return [self._row_to_dict(cur, r) for r in rows]
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            cur.close()

    def execute(self, sql, params=()):
        conn = self.get_connection()
        cur = conn.cursor()
        try:
            cur.execute(self._adapt_sql(sql), params)
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            cur.close()

    def ensure_tables(self):
        """Create all required tables in a dialect-compatible way."""
        if self.backend == "postgres":
            stmts = [
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id SERIAL PRIMARY KEY,
                    username VARCHAR(100) NOT NULL,
                    password VARCHAR(255) NOT NULL,
                    email VARCHAR(100) NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS nutrients (
                    id SERIAL PRIMARY KEY,
                    fname VARCHAR(255),
                    u_id INTEGER,
                    fat DOUBLE PRECISION,
                    carbohydrates DOUBLE PRECISION,
                    cholesterol DOUBLE PRECISION,
                    protein DOUBLE PRECISION,
                    sodium DOUBLE PRECISION,
                    time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS user_goals (
                    u_id INTEGER PRIMARY KEY,
                    calorie_goal INTEGER DEFAULT 2000,
                    protein_goal INTEGER DEFAULT 60000,
                    carbs_goal INTEGER DEFAULT 250000,
                    fat_goal INTEGER DEFAULT 65000
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS health_profiles (
                    u_id INTEGER PRIMARY KEY,
                    age INTEGER DEFAULT 25,
                    gender VARCHAR(20) DEFAULT 'male',
                    height_cm DOUBLE PRECISION DEFAULT 170,
                    weight_kg DOUBLE PRECISION DEFAULT 70,
                    target_weight_kg DOUBLE PRECISION DEFAULT 70,
                    activity_level VARCHAR(30) DEFAULT 'moderate',
                    physique_goal VARCHAR(40) DEFAULT 'maintenance',
                    diet_pref VARCHAR(30) DEFAULT 'veg',
                    diseases TEXT DEFAULT '',
                    allergies VARCHAR(255) DEFAULT '',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS weight_logs (
                    id SERIAL PRIMARY KEY,
                    u_id INTEGER NOT NULL,
                    weight_kg DOUBLE PRECISION NOT NULL,
                    water_liters DOUBLE PRECISION DEFAULT 2.5,
                    logged_date VARCHAR(20) NOT NULL
                )
                """,
            ]
        elif self.backend == "mysql":
            stmts = [
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(100) NOT NULL,
                    password VARCHAR(255) NOT NULL,
                    email VARCHAR(100) NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS nutrients (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    fname VARCHAR(255),
                    u_id INT,
                    fat FLOAT,
                    carbohydrates FLOAT,
                    cholesterol FLOAT,
                    protein FLOAT,
                    sodium FLOAT,
                    time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS user_goals (
                    u_id INT PRIMARY KEY,
                    calorie_goal INT DEFAULT 2000,
                    protein_goal INT DEFAULT 60000,
                    carbs_goal INT DEFAULT 250000,
                    fat_goal INT DEFAULT 65000
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS health_profiles (
                    u_id INT PRIMARY KEY,
                    age INT DEFAULT 25,
                    gender VARCHAR(20) DEFAULT 'male',
                    height_cm FLOAT DEFAULT 170,
                    weight_kg FLOAT DEFAULT 70,
                    target_weight_kg FLOAT DEFAULT 70,
                    activity_level VARCHAR(30) DEFAULT 'moderate',
                    physique_goal VARCHAR(40) DEFAULT 'maintenance',
                    diet_pref VARCHAR(30) DEFAULT 'veg',
                    diseases TEXT,
                    allergies VARCHAR(255),
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS weight_logs (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    u_id INT NOT NULL,
                    weight_kg FLOAT NOT NULL,
                    water_liters FLOAT DEFAULT 2.5,
                    logged_date VARCHAR(20) NOT NULL
                )
                """,
            ]
        else:
            stmts = [
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    password TEXT NOT NULL,
                    email TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS nutrients (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fname TEXT,
                    u_id INTEGER,
                    fat REAL,
                    carbohydrates REAL,
                    cholesterol REAL,
                    protein REAL,
                    sodium REAL,
                    time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS user_goals (
                    u_id INTEGER PRIMARY KEY,
                    calorie_goal INTEGER DEFAULT 2000,
                    protein_goal INTEGER DEFAULT 60000,
                    carbs_goal INTEGER DEFAULT 250000,
                    fat_goal INTEGER DEFAULT 65000
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS health_profiles (
                    u_id INTEGER PRIMARY KEY,
                    age INTEGER DEFAULT 25,
                    gender TEXT DEFAULT 'male',
                    height_cm REAL DEFAULT 170,
                    weight_kg REAL DEFAULT 70,
                    target_weight_kg REAL DEFAULT 70,
                    activity_level TEXT DEFAULT 'moderate',
                    physique_goal TEXT DEFAULT 'maintenance',
                    diet_pref TEXT DEFAULT 'veg',
                    diseases TEXT DEFAULT '',
                    allergies TEXT DEFAULT '',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS weight_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    u_id INTEGER NOT NULL,
                    weight_kg REAL NOT NULL,
                    water_liters REAL DEFAULT 2.5,
                    logged_date TEXT NOT NULL
                )
                """,
            ]

        for sql in stmts:
            self.execute(sql)
