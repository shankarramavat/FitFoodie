import base64
import datetime as DT
import json
import os
import re
from io import BytesIO
from urllib.parse import parse_qs, unquote, urlparse

import pymysql
from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from food import estimate_calories, nutrients
from ml_model import food_identifier_candidates

load_dotenv()

app = Flask(__name__)


class MySQL:
    def __init__(self, flask_app=None):
        self.app = flask_app
        if flask_app:
            self.init_app(flask_app)

    def init_app(self, flask_app):
        self.app = flask_app

        @flask_app.teardown_appcontext
        def close_db(error):
            db = getattr(g, "_database", None)
            if db is not None:
                try:
                    db.close()
                except Exception:
                    pass

    @property
    def connection(self):
        db = getattr(g, "_database", None)
        if db is not None:
            try:
                db.ping(reconnect=True)
                return db
            except Exception:
                db = None

        connect_kwargs = {
            "host": self.app.config["MYSQL_HOST"],
            "user": self.app.config["MYSQL_USER"],
            "password": self.app.config["MYSQL_PASSWORD"],
            "db": self.app.config["MYSQL_DB"],
            "port": int(self.app.config.get("MYSQL_PORT", 3306)),
            "connect_timeout": 10,
            "charset": "utf8mb4",
        }
        if self.app.config.get("MYSQL_SSL"):
            connect_kwargs["ssl"] = {"ssl": {}}

        db = g._database = pymysql.connect(**connect_kwargs)
        return db


mysql = MySQL(app)

app.secret_key = os.getenv("FLASK_SECRET_KEY", "default_secret_key")

DEFAULT_GOALS = {
    "calorie_goal": 2000,
    "protein_goal": 60000,   # mg (60g)
    "carbs_goal": 250000,    # mg (250g)
    "fat_goal": 65000,       # mg (65g)
}


def _configure_database():
    """Configure MySQL connection settings from DATABASE_URL or individual env vars."""
    database_url = os.getenv("DATABASE_URL") or os.getenv("MYSQL_URL")
    use_ssl = os.getenv("MYSQL_SSL", "").lower() in ("1", "true", "yes", "required")

    if database_url and database_url.startswith("mysql"):
        parsed = urlparse(database_url)
        query_params = parse_qs(parsed.query)
        ssl_mode = (query_params.get("ssl-mode") or query_params.get("sslmode") or [""])[0].lower()
        host = parsed.hostname or "localhost"

        app.config["MYSQL_USER"] = unquote(parsed.username or "root")
        app.config["MYSQL_PASSWORD"] = unquote(parsed.password or "")
        app.config["MYSQL_HOST"] = host
        app.config["MYSQL_PORT"] = parsed.port or 3306
        app.config["MYSQL_DB"] = parsed.path.lstrip("/") or "defaultdb"
        app.config["MYSQL_SSL"] = (
            use_ssl
            or ssl_mode in ("required", "verify_ca", "verify_identity")
            or any(domain in host for domain in (".aivencloud.com", ".tidbcloud.com", ".psdb.cloud"))
        )
    else:
        host = os.getenv("MYSQLHOST") or os.getenv("MYSQL_HOST", "localhost")
        app.config["MYSQL_HOST"] = host
        app.config["MYSQL_USER"] = os.getenv("MYSQLUSER") or os.getenv("MYSQL_USER", "root")
        app.config["MYSQL_PASSWORD"] = os.getenv("MYSQLPASSWORD") or os.getenv("MYSQL_PASSWORD", "root")
        app.config["MYSQL_DB"] = os.getenv("MYSQLDATABASE") or os.getenv("MYSQL_DB", "geeklogin")
        app.config["MYSQL_PORT"] = int(os.getenv("MYSQLPORT") or os.getenv("MYSQL_PORT", "3306"))
        app.config["MYSQL_SSL"] = use_ssl or any(
            domain in host for domain in (".aivencloud.com", ".tidbcloud.com", ".psdb.cloud")
        )


_configure_database()


def _verify_password(stored_password, provided_password):
    """Verify hashed passwords and gracefully support legacy plaintext rows."""
    if not stored_password:
        return False
    if stored_password.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored_password, provided_password)
    return stored_password == provided_password


def _ensure_tables():
    """Create required database tables if they do not already exist."""
    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS accounts (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(100) NOT NULL,
            password VARCHAR(255) NOT NULL,
            email VARCHAR(100) NOT NULL
        )
        """
    )
    cursor.execute(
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
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS user_goals (
            u_id INT PRIMARY KEY,
            calorie_goal INT DEFAULT 2000,
            protein_goal INT DEFAULT 60000,
            carbs_goal INT DEFAULT 250000,
            fat_goal INT DEFAULT 65000
        )
        """
    )
    mysql.connection.commit()
    cursor.close()


def _get_user_goals(user_id):
    """Fetch user's daily nutrition goals, falling back to sensible defaults."""
    goals = DEFAULT_GOALS.copy()
    try:
        cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT * FROM user_goals WHERE u_id = %s", (user_id,))
        row = cursor.fetchone()
        cursor.close()
        if row:
            for key in goals:
                if row.get(key):
                    goals[key] = int(row[key])
    except Exception:
        pass
    return goals


def _parse_servings(raw_value):
    try:
        val = float(raw_value)
        return max(0.25, min(10.0, val))
    except (TypeError, ValueError):
        return 1.0


@app.route("/status")
def status():
    try:
        cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
        cursor.execute("SELECT 1 AS ok")
        cursor.fetchone()
        cursor.close()
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception as exc:
        return jsonify({"status": "error", "database": str(exc)}), 500


@app.route("/setup-database")
def setup_database():
    try:
        _ensure_tables()
        return (
            "<h1>Database tables created successfully!</h1>"
            "<p>You can now <a href='/fitFoodie/register'>register</a> "
            "or <a href='/fitFoodie/login'>login</a>.</p>"
        )
    except Exception as exc:
        return f"<h1>Error creating tables:</h1><pre>{str(exc)}</pre>", 500


@app.route("/fitFoodie/login", methods=["GET", "POST"])
def login():
    msg = request.args.get("msg", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if not email or not password:
            return render_template("login.html", msg="Please enter email and password!")

        try:
            cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
            cursor.execute("SELECT * FROM accounts WHERE email = %s", (email,))
            account = cursor.fetchone()
            cursor.close()
        except Exception as exc:
            print(f"Login DB error: {exc}")
            return render_template(
                "login.html",
                msg="Database connection failed. Please check database configuration.",
            )

        if account and _verify_password(account.get("password"), password):
            session["loggedin"] = True
            session["id"] = account["id"]
            session["username"] = account["username"]
            session["email"] = account["email"]
            return redirect(url_for("home"))

        msg = "Incorrect email or password!"
    return render_template("login.html", msg=msg)


@app.route("/")
def home():
    if "loggedin" in session:
        return render_template("home.html", username=session.get("username"), login=True)
    return render_template("home.html", login=False)


@app.route("/fitFoodie/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/fitFoodie/register", methods=["GET", "POST"])
def register():
    msg = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password")
        email = request.form.get("email", "").strip()

        if not username or not password or not email:
            msg = "Please fill out the form!"
        elif confirm_password is not None and password != confirm_password:
            msg = "Passwords do not match!"
        elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            msg = "Invalid email address!"
        elif not re.match(r"^[A-Za-z0-9_]+$", username):
            msg = "Username must contain only letters, numbers, and underscores!"
        else:
            try:
                _ensure_tables()
                cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
                cursor.execute(
                    "SELECT id FROM accounts WHERE username = %s OR email = %s",
                    (username, email),
                )
                account = cursor.fetchone()
                if account:
                    cursor.close()
                    msg = "Account with this username or email already exists!"
                else:
                    hashed_pw = generate_password_hash(password)
                    cursor.execute(
                        "INSERT INTO accounts (username, password, email) VALUES (%s, %s, %s)",
                        (username, hashed_pw, email),
                    )
                    mysql.connection.commit()
                    cursor.close()
                    return redirect(url_for("login", msg="Registration successful! Please login."))
            except Exception as exc:
                print(f"Register DB error: {exc}")
                msg = "Database connection failed. Please check database configuration."

    return render_template("register.html", msg=msg)


@app.route("/fitFoodie/profile", methods=["GET", "POST"])
def profile():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    msg = ""
    if request.method == "POST":
        try:
            _ensure_tables()
            cal_goal = max(500, min(10000, int(request.form.get("calorie_goal", 2000))))
            protein_goal_g = max(10, min(500, int(request.form.get("protein_goal_g", 60))))
            carbs_goal_g = max(10, min(1000, int(request.form.get("carbs_goal_g", 250))))
            fat_goal_g = max(10, min(500, int(request.form.get("fat_goal_g", 65))))

            cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
            cursor.execute(
                """
                INSERT INTO user_goals (u_id, calorie_goal, protein_goal, carbs_goal, fat_goal)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    calorie_goal = VALUES(calorie_goal),
                    protein_goal = VALUES(protein_goal),
                    carbs_goal = VALUES(carbs_goal),
                    fat_goal = VALUES(fat_goal)
                """,
                (
                    session["id"],
                    cal_goal,
                    protein_goal_g * 1000,
                    carbs_goal_g * 1000,
                    fat_goal_g * 1000,
                ),
            )
            mysql.connection.commit()
            cursor.close()
            msg = "Daily nutrition goals updated!"
        except Exception as exc:
            print(f"Goal update error: {exc}")
            msg = "Could not update goals right now."

    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    cursor.execute("SELECT * FROM accounts WHERE id = %s", (session["id"],))
    account = cursor.fetchone()
    cursor.close()
    if not account:
        session.clear()
        return redirect(url_for("login"))

    goals = _get_user_goals(session["id"])
    return render_template("profile.html", account=account, goals=goals, msg=msg, login=True)


ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _save_nutrient_entry(food_name, user_id, nutrients_value):
    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    cursor.execute(
        """
        INSERT INTO nutrients (fname, u_id, fat, carbohydrates, cholesterol, protein, sodium)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            food_name,
            user_id,
            float(nutrients_value.get("fat", 0) or 0),
            float(nutrients_value.get("carbohydrates", 0) or 0),
            float(nutrients_value.get("cholesterol", 0) or 0),
            float(nutrients_value.get("protein", 0) or 0),
            float(nutrients_value.get("sodium", 0) or 0),
        ),
    )
    mysql.connection.commit()
    cursor.close()


@app.route("/fitFoodie/input", methods=["GET"])
def input():
    if "loggedin" not in session:
        return redirect(url_for("login"))
    return render_template("input.html", login=True)


@app.route("/fitFoodie/output", methods=["POST"])
def upload_input():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    inp = request.form.get("inp", "").strip()
    if not inp:
        flash("Please enter a food item.")
        return redirect(url_for("input"))

    servings = _parse_servings(request.form.get("servings", 1.0))
    nutr_result = nutrients(inp, servings=servings)
    nutrients_value = nutr_result[0] or {}
    nutr_img_url = nutr_result[1] or ""
    calories = estimate_calories(nutrients_value)
    label = f"{inp} ({servings:g}x)" if servings != 1.0 else inp

    _save_nutrient_entry(label, session["id"], nutrients_value)
    return render_template(
        "result.html",
        nutr=nutr_img_url,
        nutrients_value=nutrients_value,
        calories=calories,
        servings=servings,
        login=True,
        inp=label,
    )


@app.route("/fitFoodie/upload", methods=["GET"])
def upload():
    if "loggedin" not in session:
        return redirect(url_for("login"))
    return render_template("uploads.html", login=True)


@app.route("/fitFoodie/upload", methods=["POST"])
def upload_image():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    if "file" not in request.files:
        flash("No file selected.")
        return redirect(url_for("upload"))

    file = request.files["file"]
    if file.filename == "":
        flash("No image selected for uploading.")
        return redirect(url_for("upload"))

    if not (file and allowed_file(file.filename)):
        flash("Allowed image types are: png, jpg, jpeg, gif, webp.")
        return redirect(url_for("upload"))

    filename = secure_filename(file.filename)
    file_bytes = file.read()
    servings = _parse_servings(request.form.get("servings", 1.0))

    try:
        image = Image.open(BytesIO(file_bytes)).convert("RGB")
        resized_img = image.resize((400, 400))
        buffered = BytesIO()
        resized_img.save(buffered, format="JPEG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
    except Exception:
        flash("Invalid image file. Please upload a valid photo.")
        return redirect(url_for("upload"))

    try:
        candidates = food_identifier_candidates(file_bytes, top_k=5)
        food_name = candidates[0]["name"]
    except Exception as exc:
        flash(f"Could not identify food from image: {exc}")
        return redirect(url_for("upload"))

    nutr_result = nutrients(food_name, servings=servings)
    nutrients_value = nutr_result[0] or {}
    nutr_img_url = nutr_result[1] or ""
    calories = estimate_calories(nutrients_value)
    label = f"{food_name} ({servings:g}x)" if servings != 1.0 else food_name

    _save_nutrient_entry(label, session["id"], nutrients_value)

    return render_template(
        "uploads.html",
        filename=filename,
        image_data=img_str,
        food=food_name,
        display_food=label,
        candidates=candidates,
        nutr=nutr_img_url,
        nutrients_value=nutrients_value,
        calories=calories,
        servings=servings,
        login=True,
    )


@app.route("/fitFoodie/delete/<int:entry_id>", methods=["POST"])
def delete_entry(entry_id):
    if "loggedin" not in session:
        return redirect(url_for("login"))

    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    try:
        cursor.execute("DELETE FROM nutrients WHERE id = %s AND u_id = %s", (entry_id, session["id"]))
    except Exception:
        cursor.execute("DELETE FROM nutrients WHERE fid = %s AND u_id = %s", (entry_id, session["id"]))
    mysql.connection.commit()
    cursor.close()
    return redirect(url_for("dashboard"))


@app.route("/display/<filename>")
def display_image(filename):
    return redirect(url_for("static", filename="uploads/" + filename), code=301)


@app.route("/dashboard")
def dashboard():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    cursor.execute("SELECT * FROM nutrients WHERE u_id = %s ORDER BY time DESC", (session["id"],))
    raw_rows = cursor.fetchall() or []

    data = []
    today_date = DT.date.today()
    today_totals = {"fat": 0.0, "carbohydrates": 0.0, "cholesterol": 0.0, "protein": 0.0, "sodium": 0.0, "calories": 0.0}
    all_totals = {"fat": 0.0, "carbohydrates": 0.0, "cholesterol": 0.0, "protein": 0.0, "sodium": 0.0, "calories": 0.0}

    for row in raw_rows:
        item = dict(row)
        item["entry_id"] = item.get("id") or item.get("fid")
        row_cal = estimate_calories(item)
        item["calories"] = row_cal

        for key in ("fat", "carbohydrates", "cholesterol", "protein", "sodium"):
            all_totals[key] += float(item.get(key) or 0)
        all_totals["calories"] += row_cal

        row_time = item.get("time")
        row_date = row_time.date() if isinstance(row_time, DT.datetime) else row_time
        if row_date == today_date:
            for key in ("fat", "carbohydrates", "cholesterol", "protein", "sodium"):
                today_totals[key] += float(item.get(key) or 0)
            today_totals["calories"] += row_cal

        data.append(item)

    cursor.close()

    goals = _get_user_goals(session["id"])
    progress = {
        "calories_pct": min(100, round((today_totals["calories"] / goals["calorie_goal"]) * 100)) if goals["calorie_goal"] else 0,
        "protein_pct": min(100, round((today_totals["protein"] / goals["protein_goal"]) * 100)) if goals["protein_goal"] else 0,
        "carbs_pct": min(100, round((today_totals["carbohydrates"] / goals["carbs_goal"]) * 100)) if goals["carbs_goal"] else 0,
        "fat_pct": min(100, round((today_totals["fat"] / goals["fat_goal"]) * 100)) if goals["fat_goal"] else 0,
    }

    return render_template(
        "dashboard.html",
        data=data,
        login=True,
        fat=round(all_totals["fat"], 2),
        carbohydrates=round(all_totals["carbohydrates"], 2),
        cholesterol=round(all_totals["cholesterol"], 2),
        protein=round(all_totals["protein"], 2),
        sodium=round(all_totals["sodium"], 2),
        total_calories=round(all_totals["calories"], 1),
        today_totals={k: round(v, 1) for k, v in today_totals.items()},
        goals=goals,
        progress=progress,
    )


@app.route("/getAllHistory")
def getAllHistory():
    if "loggedin" not in session:
        return redirect(url_for("login"))
    return redirect(url_for("dashboard"))


ALLOWED_REPORT_NUTRIENTS = {
    "fat": "fat",
    "protein": "protein",
    "sodium": "sodium",
    "cholesterol": "cholesterol",
}


@app.route("/fitFoodie/report", methods=["GET", "POST"])
def getDailyReport():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    quantity = []
    durations = []
    nutrient = "fat"
    period = "M"
    is_post = request.method == "POST"

    if is_post:
        nutrient = request.form.get("ntrlist", "fat")
        period = request.form.get("duration", "M")
        col = ALLOWED_REPORT_NUTRIENTS.get(nutrient)

        if col:
            today = DT.date.today()
            cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)

            if period in ("W", "M"):
                start_date = (
                    today - DT.timedelta(days=7)
                    if period == "W"
                    else DT.date(today.year, today.month, 1)
                )
                cursor.execute(
                    f"""
                    SELECT SUM({col}) AS nutr, DATE(time) AS day_time
                    FROM nutrients
                    WHERE u_id = %s AND DATE(time) <= %s AND DATE(time) >= %s
                    GROUP BY DATE(time)
                    ORDER BY DATE(time)
                    """,
                    (session["id"], today, start_date),
                )
                rows = cursor.fetchall()
                for row in rows:
                    quantity.append(round(float(row["nutr"] or 0), 2))
                    durations.append(row["day_time"].strftime("%m/%d/%Y"))
            elif period == "Y":
                months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
                cursor.execute(
                    f"""
                    SELECT SUM({col}) AS nutr, MONTH(time) AS month_num
                    FROM nutrients
                    WHERE u_id = %s AND YEAR(time) = %s
                    GROUP BY MONTH(time)
                    ORDER BY MONTH(time)
                    """,
                    (session["id"], today.year),
                )
                rows = cursor.fetchall()
                for row in rows:
                    month_idx = int(row["month_num"]) - 1
                    if 0 <= month_idx < 12:
                        quantity.append(round(float(row["nutr"] or 0), 2))
                        durations.append(months[month_idx])

            cursor.close()

    return render_template(
        "charts.html",
        quantity=json.dumps(quantity),
        durations=json.dumps(durations),
        nutrient=nutrient,
        period=period,
        isPost=is_post,
        login=True,
    )


if __name__ == "__main__":
    app.run(debug=True)
