import base64
import datetime as DT
import json
import os
import re
import sys
from io import BytesIO

# Ensure trio/ is on sys.path whether loaded as trio.app:app or app:app
_TRIO_DIR = os.path.dirname(os.path.abspath(__file__))
if _TRIO_DIR not in sys.path:
    sys.path.insert(0, _TRIO_DIR)

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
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

from db import Database
from food import estimate_calories, nutrients, scale_nutrients
from ml_model import food_identifier_candidates
from recommender import (
    DISEASE_CATALOG,
    PHYSIQUE_LABELS,
    analyze_body,
    generate_diet_plan,
    generate_workout_plan,
    recommend_next_meals,
)

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "fitfoodie_default_secret_key")

db = Database(app)

DEFAULT_GOALS = {
    "calorie_goal": 2000,
    "protein_goal": 60000,   # mg (60g)
    "carbs_goal": 250000,    # mg (250g)
    "fat_goal": 65000,       # mg (65g)
}

DEFAULT_HEALTH_PROFILE = {
    "age": 25,
    "gender": "male",
    "height_cm": 170.0,
    "weight_kg": 70.0,
    "target_weight_kg": 68.0,
    "activity_level": "moderate",
    "physique_goal": "maintenance",
    "diet_pref": "veg",
    "diseases": "",
    "allergies": "",
}

_TABLES_READY = False


def _ensure_tables():
    global _TABLES_READY
    if not _TABLES_READY or db.is_demo_sqlite:
        db.ensure_tables()
        _TABLES_READY = True


def _verify_password(stored_password, provided_password):
    if not stored_password:
        return False
    if stored_password.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored_password, provided_password)
    return stored_password == provided_password


def _parse_row_date(raw_time):
    if isinstance(raw_time, DT.datetime):
        return raw_time.date()
    if isinstance(raw_time, DT.date):
        return raw_time
    if isinstance(raw_time, str):
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
            try:
                return DT.datetime.strptime(raw_time[:19], fmt).date()
            except ValueError:
                continue
    return None


def _get_user_goals(user_id):
    goals = DEFAULT_GOALS.copy()
    try:
        row = db.query_one("SELECT * FROM user_goals WHERE u_id = %s", (user_id,))
        if row:
            for key in goals:
                if row.get(key):
                    goals[key] = int(row[key])
    except Exception:
        pass
    return goals


def _save_user_goals(user_id, cal_goal, protein_mg, carbs_mg, fat_mg):
    existing = db.query_one("SELECT u_id FROM user_goals WHERE u_id = %s", (user_id,))
    if existing:
        db.execute(
            """
            UPDATE user_goals
            SET calorie_goal = %s, protein_goal = %s, carbs_goal = %s, fat_goal = %s
            WHERE u_id = %s
            """,
            (cal_goal, protein_mg, carbs_mg, fat_mg, user_id),
        )
    else:
        db.execute(
            """
            INSERT INTO user_goals (u_id, calorie_goal, protein_goal, carbs_goal, fat_goal)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (user_id, cal_goal, protein_mg, carbs_mg, fat_mg),
        )


def _get_health_profile(user_id):
    profile = DEFAULT_HEALTH_PROFILE.copy()
    try:
        row = db.query_one("SELECT * FROM health_profiles WHERE u_id = %s", (user_id,))
        if row:
            for key in profile:
                if row.get(key) is not None:
                    profile[key] = row[key]
    except Exception:
        pass
    return profile


def _save_health_profile(user_id, data):
    existing = db.query_one("SELECT u_id FROM health_profiles WHERE u_id = %s", (user_id,))
    params = (
        data["age"],
        data["gender"],
        data["height_cm"],
        data["weight_kg"],
        data["target_weight_kg"],
        data["activity_level"],
        data["physique_goal"],
        data["diet_pref"],
        data["diseases"],
        data["allergies"],
    )
    if existing:
        db.execute(
            """
            UPDATE health_profiles
            SET age = %s, gender = %s, height_cm = %s, weight_kg = %s,
                target_weight_kg = %s, activity_level = %s, physique_goal = %s,
                diet_pref = %s, diseases = %s, allergies = %s
            WHERE u_id = %s
            """,
            params + (user_id,),
        )
    else:
        db.execute(
            """
            INSERT INTO health_profiles (
                u_id, age, gender, height_cm, weight_kg, target_weight_kg,
                activity_level, physique_goal, diet_pref, diseases, allergies
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (user_id,) + params,
        )


def _parse_servings(raw_value):
    try:
        val = float(raw_value)
        return max(0.25, min(10.0, val))
    except (TypeError, ValueError):
        return 1.0


@app.route("/status")
def status():
    try:
        _ensure_tables()
        db.query_one("SELECT 1 AS ok")
        return jsonify(
            {
                "status": "ok",
                "database": "connected",
                "backend": db.backend,
                "persistent_cloud_db": not db.is_demo_sqlite,
            }
        ), 200
    except Exception as exc:
        return jsonify({"status": "error", "database": str(exc), "backend": db.backend}), 500


@app.route("/setup-database")
def setup_database():
    try:
        db.ensure_tables()
        return (
            f"<h1>Database tables ready ({db.backend})!</h1>"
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
            _ensure_tables()
            account = db.query_one("SELECT * FROM accounts WHERE email = %s", (email,))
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
            return redirect(url_for("dashboard"))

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
                account = db.query_one(
                    "SELECT id FROM accounts WHERE username = %s OR email = %s",
                    (username, email),
                )
                if account:
                    msg = "Account with this username or email already exists!"
                else:
                    hashed_pw = generate_password_hash(password)
                    db.execute(
                        "INSERT INTO accounts (username, password, email) VALUES (%s, %s, %s)",
                        (username, hashed_pw, email),
                    )
                    return redirect(url_for("login", msg="Registration successful! Please login."))
            except Exception as exc:
                print(f"Register DB error: {exc}")
                msg = f"Database error: {exc}"

    return render_template("register.html", msg=msg)


@app.route("/fitFoodie/profile", methods=["GET", "POST"])
def profile():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    _ensure_tables()
    msg = ""
    if request.method == "POST":
        try:
            cal_goal = max(500, min(10000, int(request.form.get("calorie_goal", 2000))))
            protein_goal_g = max(10, min(500, int(request.form.get("protein_goal_g", 60))))
            carbs_goal_g = max(10, min(1000, int(request.form.get("carbs_goal_g", 250))))
            fat_goal_g = max(10, min(500, int(request.form.get("fat_goal_g", 65))))

            _save_user_goals(
                session["id"],
                cal_goal,
                protein_goal_g * 1000,
                carbs_goal_g * 1000,
                fat_goal_g * 1000,
            )
            msg = "Daily nutrition goals updated!"
        except Exception as exc:
            print(f"Goal update error: {exc}")
            msg = "Could not update goals right now."

    account = db.query_one("SELECT * FROM accounts WHERE id = %s", (session["id"],))
    if not account:
        session.clear()
        return redirect(url_for("login"))

    goals = _get_user_goals(session["id"])
    return render_template("profile.html", account=account, goals=goals, msg=msg, login=True)


@app.route("/fitFoodie/plan", methods=["GET", "POST"])
def health_plan():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    _ensure_tables()
    msg = ""

    if request.method == "POST":
        selected_diseases = request.form.getlist("diseases")
        profile_data = {
            "age": max(12, min(100, int(request.form.get("age", 25) or 25))),
            "gender": request.form.get("gender", "male"),
            "height_cm": max(100.0, min(250.0, float(request.form.get("height_cm", 170) or 170))),
            "weight_kg": max(25.0, min(300.0, float(request.form.get("weight_kg", 70) or 70))),
            "target_weight_kg": max(25.0, min(300.0, float(request.form.get("target_weight_kg", 68) or 68))),
            "activity_level": request.form.get("activity_level", "moderate"),
            "physique_goal": request.form.get("physique_goal", "maintenance"),
            "diet_pref": request.form.get("diet_pref", "veg"),
            "diseases": ",".join(selected_diseases),
            "allergies": request.form.get("allergies", "").strip()[:200],
        }
        _save_health_profile(session["id"], profile_data)

        analysis = analyze_body(profile_data)
        _save_user_goals(
            session["id"],
            analysis["target_calories"],
            analysis["protein_g"] * 1000,
            analysis["carbs_g"] * 1000,
            analysis["fat_g"] * 1000,
        )
        msg = "Full body analysis updated and daily dashboard targets synced!"

    profile_data = _get_health_profile(session["id"])
    analysis = analyze_body(profile_data)
    diet_plan = generate_diet_plan(profile_data, analysis)
    workout_plan = generate_workout_plan(profile_data, analysis)

    return render_template(
        "plan.html",
        login=True,
        msg=msg,
        profile=profile_data,
        analysis=analysis,
        diet_plan=diet_plan,
        workout_plan=workout_plan,
        disease_catalog=DISEASE_CATALOG,
        physique_labels=PHYSIQUE_LABELS,
    )


@app.route("/fitFoodie/log-meal", methods=["POST"])
def log_recommended_meal():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    _ensure_tables()
    meal_name = request.form.get("meal_name", "").strip()
    if not meal_name:
        return redirect(url_for("dashboard"))

    fat_mg = float(request.form.get("fat_g", 0) or 0) * 1000.0
    carbs_mg = float(request.form.get("carbs_g", 0) or 0) * 1000.0
    protein_mg = float(request.form.get("protein_g", 0) or 0) * 1000.0

    if fat_mg == 0 and carbs_mg == 0 and protein_mg == 0:
        nutr_result = nutrients(meal_name)
        _save_nutrient_entry(meal_name, session["id"], nutr_result[0] or {})
    else:
        _save_nutrient_entry(
            meal_name,
            session["id"],
            {
                "fat": fat_mg,
                "carbohydrates": carbs_mg,
                "protein": protein_mg,
                "cholesterol": 0,
                "sodium": 0,
            },
        )
    flash(f"Logged '{meal_name}' to your dashboard!")
    return redirect(url_for("dashboard"))


@app.route("/fitFoodie/weight-log", methods=["POST"])
def weight_log():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    _ensure_tables()
    try:
        weight_kg = max(25.0, min(300.0, float(request.form.get("weight_kg", 0))))
        water_liters = max(0.0, min(10.0, float(request.form.get("water_liters", 2.5))))
        logged_date = DT.date.today().isoformat()
        db.execute(
            "INSERT INTO weight_logs (u_id, weight_kg, water_liters, logged_date) VALUES (%s, %s, %s, %s)",
            (session["id"], weight_kg, water_liters, logged_date),
        )
        # Keep health_profiles current weight synced
        existing = db.query_one("SELECT u_id FROM health_profiles WHERE u_id = %s", (session["id"],))
        if existing:
            db.execute("UPDATE health_profiles SET weight_kg = %s WHERE u_id = %s", (weight_kg, session["id"]))
        flash(f"Logged weight {weight_kg} kg & water {water_liters} L for today!")
    except (TypeError, ValueError):
        flash("Please enter valid weight and water values.")
    return redirect(url_for("dashboard"))


ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _save_nutrient_entry(food_name, user_id, nutrients_value):
    db.execute(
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


@app.route("/fitFoodie/input", methods=["GET"])
def input():
    if "loggedin" not in session:
        return redirect(url_for("login"))
    return render_template("input.html", login=True)


@app.route("/fitFoodie/output", methods=["POST"])
def upload_input():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    _ensure_tables()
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

    _ensure_tables()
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
        candidates = food_identifier_candidates(file_bytes, top_k=5, filename=filename)
        food_name = candidates[0]["name"]
        ai_nutrients = candidates[0].get("nutrients_mg")
    except Exception as exc:
        return render_template(
            "uploads.html",
            filename=filename,
            image_data=img_str,
            vision_error=str(exc),
            servings=servings,
            login=True,
        )

    nutr_result = nutrients(food_name, servings=servings)
    nutrients_value = nutr_result[0] or {}
    nutr_img_url = nutr_result[1] or ""
    if not any(v > 0 for v in nutrients_value.values()) and ai_nutrients:
        nutrients_value = scale_nutrients(ai_nutrients, servings)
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

    _ensure_tables()
    try:
        db.execute("DELETE FROM nutrients WHERE id = %s AND u_id = %s", (entry_id, session["id"]))
    except Exception:
        db.execute("DELETE FROM nutrients WHERE fid = %s AND u_id = %s", (entry_id, session["id"]))
    return redirect(url_for("dashboard"))


@app.route("/display/<filename>")
def display_image(filename):
    return redirect(url_for("static", filename="uploads/" + filename), code=301)


@app.route("/dashboard")
def dashboard():
    if "loggedin" not in session:
        return redirect(url_for("login"))

    _ensure_tables()
    raw_rows = db.query_all("SELECT * FROM nutrients WHERE u_id = %s ORDER BY time DESC", (session["id"],))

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

        row_date = _parse_row_date(item.get("time"))
        if row_date == today_date:
            for key in ("fat", "carbohydrates", "cholesterol", "protein", "sodium"):
                today_totals[key] += float(item.get(key) or 0)
            today_totals["calories"] += row_cal

        data.append(item)

    goals = _get_user_goals(session["id"])
    progress = {
        "calories_pct": min(100, round((today_totals["calories"] / goals["calorie_goal"]) * 100)) if goals["calorie_goal"] else 0,
        "protein_pct": min(100, round((today_totals["protein"] / goals["protein_goal"]) * 100)) if goals["protein_goal"] else 0,
        "carbs_pct": min(100, round((today_totals["carbohydrates"] / goals["carbs_goal"]) * 100)) if goals["carbs_goal"] else 0,
        "fat_pct": min(100, round((today_totals["fat"] / goals["fat_goal"]) * 100)) if goals["fat_goal"] else 0,
    }

    health_profile = _get_health_profile(session["id"])
    analysis = analyze_body(health_profile)
    auto_rec = recommend_next_meals(today_totals, analysis, health_profile.get("diet_pref", "veg"))
    weight_history = db.query_all(
        "SELECT weight_kg, water_liters, logged_date FROM weight_logs WHERE u_id = %s ORDER BY id DESC LIMIT 7",
        (session["id"],),
    )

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
        analysis=analysis,
        auto_rec=auto_rec,
        health_profile=health_profile,
        weight_history=weight_history,
        db_backend=db.backend,
        is_demo_sqlite=db.is_demo_sqlite,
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

    _ensure_tables()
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
            rows = db.query_all("SELECT * FROM nutrients WHERE u_id = %s", (session["id"],))
            today = DT.date.today()

            if period in ("W", "M"):
                start_date = (
                    today - DT.timedelta(days=7)
                    if period == "W"
                    else DT.date(today.year, today.month, 1)
                )
                buckets = {}
                for row in rows:
                    row_date = _parse_row_date(row.get("time"))
                    if row_date and start_date <= row_date <= today:
                        buckets[row_date] = buckets.get(row_date, 0.0) + float(row.get(col) or 0)
                for day_key in sorted(buckets):
                    durations.append(day_key.strftime("%m/%d/%Y"))
                    quantity.append(round(buckets[day_key], 2))
            elif period == "Y":
                months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
                month_buckets = {}
                for row in rows:
                    row_date = _parse_row_date(row.get("time"))
                    if row_date and row_date.year == today.year:
                        month_buckets[row_date.month] = month_buckets.get(row_date.month, 0.0) + float(row.get(col) or 0)
                for m in sorted(month_buckets):
                    durations.append(months[m - 1])
                    quantity.append(round(month_buckets[m], 2))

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
