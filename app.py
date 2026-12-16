"""
NutriAware – Your Health, Your Nutrition.

Main Flask application handling authentication, nutrition education,
healthy food guide, balanced diet suggestions, daily habit tracking,
nutrition awareness quiz, and Chart.js progress analytics.
"""

from datetime import date, datetime, timedelta
from functools import wraps
import json
import os
import re

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    render_template_string,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import (
    BASE_DIR,
    DAILY_TIPS,
    FOOD_CATEGORIES,
    FOOD_GUIDE_ITEMS,
    NUTRIENTS_DATA,
    SAMPLE_MEAL_SLOTS,
    generate_meal_plan,
    get_daily_tip,
    get_db_connection,
    init_db,
    is_vercel_env,
)

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
VALID_MEAL_TYPES = ("Breakfast", "Lunch", "Snacks", "Dinner")
VALID_NUTRIENT_SLUGS = {item["slug"] for item in NUTRIENTS_DATA}


def create_app(db_path=None):
    """Application factory so NutriAware can run both directly and in tests."""
    app = Flask(
        __name__,
        template_folder=os.path.join(BASE_DIR, "templates"),
        static_folder=os.path.join(BASE_DIR, "static"),
    )
    app.secret_key = (
        os.environ.get("NUTRIAWARE_SECRET_KEY")
        or os.environ.get("SECRET_KEY")
        or "nutriaware-college-wellness-dev-key-2026"
    )
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = is_vercel_env()
    app.config["DB_PATH"] = db_path

    # Automatically initialize SQLite database and seed questions
    init_db(db_path)

    from nutrition_explorer import explorer_bp
    app.register_blueprint(explorer_bp)

    def db():
        return get_db_connection(app.config.get("DB_PATH"))

    def get_current_user():
        user_id = session.get("user_id")
        if not user_id:
            return None
        conn = db()
        try:
            user = conn.execute(
                "SELECT id, full_name, email, college_name, daily_water_goal_ml, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return user
        finally:
            conn.close()

    def login_required(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please log in to access your personalized NutriAware tools.", "warning")
                return redirect(url_for("login", next=request.path))
            return view_func(*args, **kwargs)

        return wrapped

    @app.context_processor
    def inject_globals():
        return {
            "current_user": get_current_user(),
            "daily_tip": get_daily_tip(),
            "today_iso": date.today().isoformat(),
            "current_year": date.today().year,
        }

    # ------------------------------------------------------------------
    # Public & Informational Routes
    # ------------------------------------------------------------------

    @app.route("/")
    def index():
        return render_template(
            "index.html",
            nutrients=NUTRIENTS_DATA,
            featured_foods=FOOD_GUIDE_ITEMS[:6],
        )

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/api/daily-tip")
    def api_daily_tip():
        offset = request.args.get("offset", default=0, type=int)
        tip = get_daily_tip(offset)
        return jsonify({"tip": tip, "total": len(DAILY_TIPS)})

    # ------------------------------------------------------------------
    # Authentication Routes
    # ------------------------------------------------------------------

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if session.get("user_id"):
            return redirect(url_for("dashboard"))

        form_data = {"full_name": "", "email": "", "college_name": "", "daily_water_goal_ml": "2500"}

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            college_name = request.form.get("college_name", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")
            water_goal_raw = request.form.get("daily_water_goal_ml", "2500").strip()

            form_data = {
                "full_name": full_name,
                "email": email,
                "college_name": college_name,
                "daily_water_goal_ml": water_goal_raw or "2500",
            }

            errors = []
            if len(full_name) < 2:
                errors.append("Full name must be at least 2 characters long.")
            if not EMAIL_REGEX.match(email):
                errors.append("Please enter a valid email address.")
            if len(password) < 6:
                errors.append("Password must be at least 6 characters long.")
            if password != confirm_password:
                errors.append("Passwords do not match.")

            try:
                water_goal = int(water_goal_raw or 2500)
                if water_goal < 1000 or water_goal > 5000:
                    errors.append("Daily water goal should be between 1000 ml and 5000 ml.")
            except ValueError:
                water_goal = 2500
                errors.append("Daily water goal must be a valid number.")

            if not errors:
                conn = db()
                try:
                    existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
                    if existing:
                        errors.append("An account with this email already exists. Please log in.")
                    else:
                        pw_hash = generate_password_hash(password)
                        cur = conn.execute(
                            """
                            INSERT INTO users (full_name, email, password_hash, college_name, daily_water_goal_ml)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (full_name, email, pw_hash, college_name, water_goal),
                        )
                        conn.commit()
                        session.clear()
                        session["user_id"] = cur.lastrowid
                        flash(f"Welcome to NutriAware, {full_name}! Your wellness account is ready.", "success")
                        return redirect(url_for("dashboard"))
                finally:
                    conn.close()

            for err in errors:
                flash(err, "danger")

        return render_template("register.html", form_data=form_data)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if session.get("user_id"):
            return redirect(url_for("dashboard"))

        email_value = ""
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            email_value = email

            if not email or not password:
                flash("Please enter both your email address and password.", "danger")
                return render_template("login.html", email_value=email_value)

            conn = db()
            try:
                user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            finally:
                conn.close()

            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session["user_id"] = user["id"]
                flash(f"Welcome back, {user['full_name']}!", "success")
                next_url = request.args.get("next") or request.form.get("next")
                if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                return redirect(url_for("dashboard"))

            flash("Invalid email or password. Please try again.", "danger")

        return render_template("login.html", email_value=email_value)

    @app.route("/demo-login", methods=["POST"])
    def demo_login():
        conn = db()
        try:
            user = conn.execute(
                "SELECT * FROM users WHERE email = ?", ("student@nutriaware.edu",)
            ).fetchone()
        finally:
            conn.close()

        if not user:
            flash("Demo student account is not available. Please register a new account.", "warning")
            return redirect(url_for("register"))

        session.clear()
        session["user_id"] = user["id"]
        flash(f"Signed in with Demo Student Account ({user['full_name']}).", "success")
        return redirect(url_for("dashboard"))

    @app.route("/logout", methods=["GET", "POST"])
    def logout():
        session.clear()
        flash("You have been logged out safely. Stay hydrated!", "info")
        return redirect(url_for("index"))

    # ------------------------------------------------------------------
    # Personalized Dashboard
    # ------------------------------------------------------------------

    @app.route("/dashboard")
    @login_required
    def dashboard():
        user_id = session["user_id"]
        today_str = date.today().isoformat()
        conn = db()
        try:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

            learned_rows = conn.execute(
                "SELECT nutrient_slug FROM learning_progress WHERE user_id = ? AND completed = 1",
                (user_id,),
            ).fetchall()
            learned_slugs = {r["nutrient_slug"] for r in learned_rows}
            learned_count = len(learned_slugs)
            total_nutrients = len(NUTRIENTS_DATA)
            learning_pct = round((learned_count / total_nutrients) * 100)

            water_row = conn.execute(
                "SELECT glasses, amount_ml FROM water_intake WHERE user_id = ? AND intake_date = ?",
                (user_id, today_str),
            ).fetchone()
            water_ml = water_row["amount_ml"] if water_row else 0
            water_glasses = water_row["glasses"] if water_row else 0
            water_goal = user["daily_water_goal_ml"] or 2500
            water_pct = min(100, round((water_ml / water_goal) * 100))

            today_meals = conn.execute(
                """
                SELECT id, meal_type, food_name, portion, calories
                FROM meals
                WHERE user_id = ? AND meal_date = ?
                ORDER BY created_at DESC
                """,
                (user_id, today_str),
            ).fetchall()
            today_calories = sum(m["calories"] for m in today_meals)
            covered_slots = sorted({m["meal_type"] for m in today_meals})

            quiz_rows = conn.execute(
                """
                SELECT id, score, total_questions, percentage, performance_label, taken_at
                FROM quiz_results
                WHERE user_id = ?
                ORDER BY taken_at DESC, id DESC
                """,
                (user_id,),
            ).fetchall()
            latest_quiz = quiz_rows[0] if quiz_rows else None
            best_quiz_pct = max((q["percentage"] for q in quiz_rows), default=0)
        finally:
            conn.close()

        return render_template(
            "dashboard.html",
            learned_count=learned_count,
            total_nutrients=total_nutrients,
            learning_pct=learning_pct,
            water_ml=water_ml,
            water_glasses=water_glasses,
            water_goal=water_goal,
            water_pct=water_pct,
            today_meals=today_meals,
            today_calories=today_calories,
            covered_slots=covered_slots,
            latest_quiz=latest_quiz,
            best_quiz_pct=best_quiz_pct,
            quiz_attempts_count=len(quiz_rows),
        )

    # ------------------------------------------------------------------
    # Nutrition Education Module
    # ------------------------------------------------------------------

    @app.route("/nutrition")
    def nutrition():
        query = request.args.get("q", "").strip().lower()
        nutrients = NUTRIENTS_DATA
        if query:
            nutrients = [
                n
                for n in NUTRIENTS_DATA
                if query in n["name"].lower()
                or query in n["description"].lower()
                or any(query in src.lower() for src in n["food_sources"])
            ]

        completed_slugs = set()
        if session.get("user_id"):
            conn = db()
            try:
                rows = conn.execute(
                    "SELECT nutrient_slug FROM learning_progress WHERE user_id = ? AND completed = 1",
                    (session["user_id"],),
                ).fetchall()
                completed_slugs = {r["nutrient_slug"] for r in rows}
            finally:
                conn.close()

        return render_template(
            "nutrition.html",
            nutrients=nutrients,
            all_nutrients_count=len(NUTRIENTS_DATA),
            completed_slugs=completed_slugs,
            search_query=request.args.get("q", "").strip(),
        )

    @app.route("/nutrition/toggle", methods=["POST"])
    @login_required
    def toggle_nutrient_progress():
        is_json = request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        payload = request.get_json(silent=True) if request.is_json else request.form
        slug = (payload.get("nutrient_slug") or "").strip().lower()

        if slug not in VALID_NUTRIENT_SLUGS:
            if is_json:
                return jsonify({"ok": False, "error": "Invalid nutrient topic."}), 400
            flash("Invalid nutrient topic selected.", "danger")
            return redirect(url_for("nutrition"))

        user_id = session["user_id"]
        conn = db()
        try:
            existing = conn.execute(
                "SELECT id, completed FROM learning_progress WHERE user_id = ? AND nutrient_slug = ?",
                (user_id, slug),
            ).fetchone()

            if existing:
                new_state = 0 if existing["completed"] else 1
                conn.execute(
                    "UPDATE learning_progress SET completed = ?, completed_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_state, existing["id"]),
                )
            else:
                new_state = 1
                conn.execute(
                    "INSERT INTO learning_progress (user_id, nutrient_slug, completed) VALUES (?, ?, 1)",
                    (user_id, slug),
                )
            conn.commit()

            completed_count = conn.execute(
                "SELECT COUNT(*) FROM learning_progress WHERE user_id = ? AND completed = 1",
                (user_id,),
            ).fetchone()[0]
        finally:
            conn.close()

        total_nutrients = len(NUTRIENTS_DATA)
        if is_json:
            return jsonify(
                {
                    "ok": True,
                    "slug": slug,
                    "completed": bool(new_state),
                    "completed_count": completed_count,
                    "total_nutrients": total_nutrients,
                    "percentage": round((completed_count / total_nutrients) * 100),
                }
            )

        flash("Learning progress updated!", "success")
        return redirect(url_for("nutrition"))

    # ------------------------------------------------------------------
    # Healthy Food Guide
    # ------------------------------------------------------------------

    @app.route("/food-guide")
    def food_guide():
        selected_category = request.args.get("category", "All").strip()
        search_query = request.args.get("q", "").strip()

        filtered = FOOD_GUIDE_ITEMS
        if selected_category and selected_category != "All":
            filtered = [f for f in filtered if f["category"] == selected_category]

        if search_query:
            q_lower = search_query.lower()
            filtered = [
                f
                for f in filtered
                if q_lower in f["name"].lower()
                or q_lower in f["category"].lower()
                or q_lower in f["nutritional_benefits"].lower()
                or q_lower in f["health_benefits"].lower()
                or any(q_lower in nut.lower() for nut in f["important_nutrients"])
            ]

        return render_template(
            "food_guide.html",
            foods=filtered,
            all_foods=FOOD_GUIDE_ITEMS,
            categories=FOOD_CATEGORIES,
            selected_category=selected_category,
            search_query=search_query,
        )

    # ------------------------------------------------------------------
    # Balanced Diet Planner
    # ------------------------------------------------------------------

    @app.route("/diet-planner")
    def diet_planner():
        preference = request.args.get("preference", "Vegetarian")
        style = request.args.get("style", "Mess / Cafeteria Smart Picks")
        goal = request.args.get("goal", "Sustained Study Energy")
        generated_plan = generate_meal_plan(preference=preference, style=style, goal=goal)
        return render_template(
            "diet_planner.html",
            sample_slots=SAMPLE_MEAL_SLOTS,
            generated_plan=generated_plan,
        )

    @app.route("/api/generate-meal-plan", methods=["POST"])
    def api_generate_meal_plan():
        data = request.get_json(silent=True) or request.form
        preference = data.get("preference", "Vegetarian")
        style = data.get("style", "Mess / Cafeteria Smart Picks")
        goal = data.get("goal", "Sustained Study Energy")
        plan = generate_meal_plan(preference=preference, style=style, goal=goal)
        return jsonify({"ok": True, "plan": plan})

    # ------------------------------------------------------------------
    # Daily Habit Tracker (Meals & Water Intake)
    # ------------------------------------------------------------------

    @app.route("/tracker")
    @login_required
    def tracker():
        user_id = session["user_id"]
        selected_date = request.args.get("date", date.today().isoformat()).strip()
        try:
            datetime.strptime(selected_date, "%Y-%m-%d")
        except ValueError:
            selected_date = date.today().isoformat()

        conn = db()
        try:
            user = conn.execute("SELECT daily_water_goal_ml FROM users WHERE id = ?", (user_id,)).fetchone()
            water_goal = user["daily_water_goal_ml"] if user else 2500

            day_meals = conn.execute(
                """
                SELECT id, meal_date, meal_type, food_name, portion, calories, notes, created_at
                FROM meals
                WHERE user_id = ? AND meal_date = ?
                ORDER BY CASE meal_type
                    WHEN 'Breakfast' THEN 1
                    WHEN 'Lunch' THEN 2
                    WHEN 'Snacks' THEN 3
                    WHEN 'Dinner' THEN 4
                    ELSE 5 END, created_at DESC
                """,
                (user_id, selected_date),
            ).fetchall()

            water_row = conn.execute(
                "SELECT glasses, amount_ml FROM water_intake WHERE user_id = ? AND intake_date = ?",
                (user_id, selected_date),
            ).fetchone()
            water_ml = water_row["amount_ml"] if water_row else 0
            water_glasses = water_row["glasses"] if water_row else 0
            water_pct = min(100, round((water_ml / water_goal) * 100))

            # Previous daily tracking summary (combine meals & water across recent dates)
            history_rows = conn.execute(
                """
                SELECT d.track_date,
                       COALESCE(m.meal_count, 0) AS meal_count,
                       COALESCE(m.total_cal, 0) AS total_cal,
                       COALESCE(w.amount_ml, 0) AS water_ml,
                       COALESCE(w.glasses, 0) AS water_glasses
                FROM (
                    SELECT meal_date AS track_date FROM meals WHERE user_id = ?
                    UNION
                    SELECT intake_date AS track_date FROM water_intake WHERE user_id = ?
                ) d
                LEFT JOIN (
                    SELECT meal_date, COUNT(*) AS meal_count, SUM(calories) AS total_cal
                    FROM meals WHERE user_id = ?
                    GROUP BY meal_date
                ) m ON d.track_date = m.meal_date
                LEFT JOIN (
                    SELECT intake_date, amount_ml, glasses
                    FROM water_intake WHERE user_id = ?
                ) w ON d.track_date = w.intake_date
                ORDER BY d.track_date DESC
                LIMIT 14
                """,
                (user_id, user_id, user_id, user_id),
            ).fetchall()
        finally:
            conn.close()

        day_calories = sum(m["calories"] for m in day_meals)

        return render_template(
            "tracker.html",
            selected_date=selected_date,
            day_meals=day_meals,
            day_calories=day_calories,
            water_ml=water_ml,
            water_glasses=water_glasses,
            water_goal=water_goal,
            water_pct=water_pct,
            history_rows=history_rows,
            meal_types=VALID_MEAL_TYPES,
        )

    @app.route("/tracker/meal/add", methods=["POST"])
    @login_required
    def add_meal():
        user_id = session["user_id"]
        meal_date = request.form.get("meal_date", date.today().isoformat()).strip()
        meal_type = request.form.get("meal_type", "").strip()
        food_name = request.form.get("food_name", "").strip()
        portion = request.form.get("portion", "").strip()
        calories_raw = request.form.get("calories", "0").strip()
        notes = request.form.get("notes", "").strip()

        try:
            datetime.strptime(meal_date, "%Y-%m-%d")
        except ValueError:
            meal_date = date.today().isoformat()

        errors = []
        if meal_type not in VALID_MEAL_TYPES:
            errors.append("Please select a valid meal type (Breakfast, Lunch, Snacks, or Dinner).")
        if len(food_name) < 2:
            errors.append("Please enter the food or meal name.")
        if not portion:
            portion = "1 serving"

        try:
            calories = int(calories_raw or 0)
            if calories < 0 or calories > 5000:
                errors.append("Calories should be between 0 and 5000 kcal.")
        except ValueError:
            calories = 0
            errors.append("Calories must be a whole number.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return redirect(url_for("tracker", date=meal_date))

        conn = db()
        try:
            conn.execute(
                """
                INSERT INTO meals (user_id, meal_date, meal_type, food_name, portion, calories, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, meal_date, meal_type, food_name, portion, calories, notes),
            )
            conn.commit()
        finally:
            conn.close()

        flash(f"Added '{food_name}' to {meal_type} for {meal_date}.", "success")
        return redirect(url_for("tracker", date=meal_date))

    @app.route("/tracker/meal/delete/<int:meal_id>", methods=["POST"])
    @login_required
    def delete_meal(meal_id):
        user_id = session["user_id"]
        redirect_date = request.form.get("meal_date", date.today().isoformat())

        conn = db()
        try:
            row = conn.execute(
                "SELECT id, food_name, meal_date FROM meals WHERE id = ? AND user_id = ?",
                (meal_id, user_id),
            ).fetchone()
            if not row:
                flash("Meal entry not found or unauthorized.", "danger")
            else:
                redirect_date = row["meal_date"]
                conn.execute("DELETE FROM meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
                conn.commit()
                flash(f"Removed '{row['food_name']}' from your tracker.", "info")
        finally:
            conn.close()

        return redirect(url_for("tracker", date=redirect_date))

    @app.route("/tracker/water/update", methods=["POST"])
    @login_required
    def update_water():
        is_json = request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        data = request.get_json(silent=True) if request.is_json else request.form

        user_id = session["user_id"]
        intake_date = (data.get("intake_date") or date.today().isoformat()).strip()
        try:
            datetime.strptime(intake_date, "%Y-%m-%d")
        except ValueError:
            intake_date = date.today().isoformat()

        conn = db()
        try:
            user = conn.execute("SELECT daily_water_goal_ml FROM users WHERE id = ?", (user_id,)).fetchone()
            water_goal = user["daily_water_goal_ml"] if user else 2500

            current = conn.execute(
                "SELECT amount_ml FROM water_intake WHERE user_id = ? AND intake_date = ?",
                (user_id, intake_date),
            ).fetchone()
            current_ml = current["amount_ml"] if current else 0

            if "set_ml" in data and str(data.get("set_ml")).strip() != "":
                try:
                    new_ml = int(data.get("set_ml"))
                except ValueError:
                    new_ml = current_ml
            else:
                try:
                    delta_ml = int(data.get("delta_ml", 250))
                except ValueError:
                    delta_ml = 0
                new_ml = current_ml + delta_ml

            new_ml = max(0, min(8000, new_ml))
            new_glasses = round(new_ml / 250)

            conn.execute(
                """
                INSERT INTO water_intake (user_id, intake_date, glasses, amount_ml, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, intake_date) DO UPDATE SET
                    glasses = excluded.glasses,
                    amount_ml = excluded.amount_ml,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, intake_date, new_glasses, new_ml),
            )
            conn.commit()
        finally:
            conn.close()

        water_pct = min(100, round((new_ml / water_goal) * 100))
        if is_json:
            return jsonify(
                {
                    "ok": True,
                    "intake_date": intake_date,
                    "amount_ml": new_ml,
                    "glasses": new_glasses,
                    "water_goal": water_goal,
                    "water_pct": water_pct,
                }
            )

        flash(f"Water intake updated to {new_ml} ml ({new_glasses} glasses) for {intake_date}.", "success")
        return redirect(url_for("tracker", date=intake_date))

    # ------------------------------------------------------------------
    # Nutrition Awareness Quiz & Results
    # ------------------------------------------------------------------

    @app.route("/quiz")
    @login_required
    def quiz():
        conn = db()
        try:
            questions = conn.execute(
                """
                SELECT id, category, question_text, option_a, option_b, option_c, option_d
                FROM quiz_questions
                ORDER BY id ASC
                """
            ).fetchall()
        finally:
            conn.close()

        return render_template("quiz.html", questions=questions)

    @app.route("/quiz/submit", methods=["POST"])
    @login_required
    def submit_quiz():
        is_json = request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        user_id = session["user_id"]

        if request.is_json:
            payload = request.get_json(silent=True) or {}
            submitted_answers = payload.get("answers", {})
        else:
            submitted_answers = {}
            for key, val in request.form.items():
                if key.startswith("q_"):
                    q_id = key.replace("q_", "")
                    submitted_answers[q_id] = val

        conn = db()
        try:
            questions = conn.execute("SELECT * FROM quiz_questions ORDER BY id ASC").fetchall()
            if not questions:
                if is_json:
                    return jsonify({"ok": False, "error": "Quiz questions unavailable."}), 400
                flash("Quiz questions are currently unavailable.", "danger")
                return redirect(url_for("dashboard"))

            score = 0
            review_items = []
            for q in questions:
                qid_str = str(q["id"])
                selected = str(submitted_answers.get(qid_str, "")).strip().upper()
                if selected not in ("A", "B", "C", "D"):
                    selected = ""
                is_correct = selected == q["correct_option"]
                if is_correct:
                    score += 1

                options_map = {
                    "A": q["option_a"],
                    "B": q["option_b"],
                    "C": q["option_c"],
                    "D": q["option_d"],
                }
                review_items.append(
                    {
                        "question_id": q["id"],
                        "category": q["category"],
                        "question_text": q["question_text"],
                        "selected": selected,
                        "selected_text": options_map.get(selected, "Not answered"),
                        "correct": q["correct_option"],
                        "correct_text": options_map[q["correct_option"]],
                        "is_correct": is_correct,
                        "explanation": q["explanation"],
                    }
                )

            total = len(questions)
            percentage = round((score / total) * 100, 1)

            if percentage >= 85:
                label = "Nutrition Champion!"
            elif percentage >= 65:
                label = "Great Awareness!"
            elif percentage >= 45:
                label = "Good Start — Keep Building!"
            else:
                label = "Keep Exploring Nutrition!"

            cur = conn.execute(
                """
                INSERT INTO quiz_results (user_id, score, total_questions, percentage, performance_label, answers_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, score, total, percentage, label, json.dumps(review_items)),
            )
            conn.commit()
            result_id = cur.lastrowid
        finally:
            conn.close()

        redirect_target = url_for("quiz_results", result_id=result_id)
        if is_json:
            return jsonify({"ok": True, "result_id": result_id, "redirect_url": redirect_target})

        flash(f"Quiz submitted! You scored {score}/{total} ({percentage}%).", "success")
        return redirect(redirect_target)

    @app.route("/quiz/results/<int:result_id>")
    @login_required
    def quiz_results(result_id):
        user_id = session["user_id"]
        conn = db()
        try:
            result = conn.execute(
                "SELECT * FROM quiz_results WHERE id = ? AND user_id = ?",
                (result_id, user_id),
            ).fetchone()
        finally:
            conn.close()

        if not result:
            flash("Quiz result not found.", "warning")
            return redirect(url_for("progress"))

        try:
            review_items = json.loads(result["answers_json"])
        except (TypeError, json.JSONDecodeError):
            review_items = []

        # Category-wise summary
        category_stats = {}
        for item in review_items:
            cat = item.get("category", "General")
            if cat not in category_stats:
                category_stats[cat] = {"correct": 0, "total": 0}
            category_stats[cat]["total"] += 1
            if item.get("is_correct"):
                category_stats[cat]["correct"] += 1

        pct = result["percentage"]
        if pct >= 85:
            advice = "Outstanding command of balanced nutrition, hydration, and food habits. Keep inspiring your peers!"
        elif pct >= 65:
            advice = "Strong foundation! Review the few missed explanations below and explore the Food Guide to master every topic."
        elif pct >= 45:
            advice = "You're on the right path. Spend 10 minutes reviewing our 7 Essential Nutrients module and try the quiz again."
        else:
            advice = "Great first step toward nutrition awareness! Explore the Nutrition Education cards and retake the quiz anytime."

        return render_template(
            "results.html",
            result=result,
            review_items=review_items,
            category_stats=category_stats,
            advice=advice,
        )

    # ------------------------------------------------------------------
    # Progress & Reports Module (Chart.js Analytics)
    # ------------------------------------------------------------------

    @app.route("/progress")
    @login_required
    def progress():
        user_id = session["user_id"]
        conn = db()
        try:
            user = conn.execute("SELECT daily_water_goal_ml FROM users WHERE id = ?", (user_id,)).fetchone()
            water_goal = user["daily_water_goal_ml"] if user else 2500

            quiz_history = conn.execute(
                """
                SELECT id, score, total_questions, percentage, performance_label, taken_at
                FROM quiz_results
                WHERE user_id = ?
                ORDER BY taken_at DESC, id DESC
                """,
                (user_id,),
            ).fetchall()

            water_history = conn.execute(
                """
                SELECT intake_date, glasses, amount_ml
                FROM water_intake
                WHERE user_id = ?
                ORDER BY intake_date DESC
                LIMIT 14
                """,
                (user_id,),
            ).fetchall()

            meal_history = conn.execute(
                """
                SELECT meal_date, meal_type, food_name, portion, calories
                FROM meals
                WHERE user_id = ?
                ORDER BY meal_date DESC, created_at DESC
                LIMIT 20
                """,
                (user_id,),
            ).fetchall()

            learned_rows = conn.execute(
                "SELECT nutrient_slug FROM learning_progress WHERE user_id = ? AND completed = 1",
                (user_id,),
            ).fetchall()
            learned_slugs = {r["nutrient_slug"] for r in learned_rows}
        finally:
            conn.close()

        avg_quiz = round(sum(q["percentage"] for q in quiz_history) / len(quiz_history), 1) if quiz_history else 0
        avg_water = round(sum(w["amount_ml"] for w in water_history) / len(water_history)) if water_history else 0
        total_meals_logged = len(meal_history)

        return render_template(
            "progress.html",
            quiz_history=quiz_history,
            water_history=water_history,
            meal_history=meal_history,
            nutrients=NUTRIENTS_DATA,
            learned_slugs=learned_slugs,
            water_goal=water_goal,
            avg_quiz=avg_quiz,
            avg_water=avg_water,
            total_meals_logged=total_meals_logged,
        )

    @app.route("/api/progress-data")
    @login_required
    def api_progress_data():
        user_id = session["user_id"]
        conn = db()
        try:
            user = conn.execute("SELECT daily_water_goal_ml FROM users WHERE id = ?", (user_id,)).fetchone()
            water_goal = user["daily_water_goal_ml"] if user else 2500

            quiz_rows = conn.execute(
                """
                SELECT score, total_questions, percentage, taken_at
                FROM quiz_results
                WHERE user_id = ?
                ORDER BY taken_at ASC, id ASC
                LIMIT 12
                """,
                (user_id,),
            ).fetchall()

            # Build continuous last-7-days timeline for water and calories
            today = date.today()
            last_7_dates = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]

            water_rows = conn.execute(
                "SELECT intake_date, amount_ml FROM water_intake WHERE user_id = ? AND intake_date >= ?",
                (user_id, last_7_dates[0]),
            ).fetchall()
            water_map = {r["intake_date"]: r["amount_ml"] for r in water_rows}

            cal_rows = conn.execute(
                """
                SELECT meal_date, SUM(calories) AS total_cal, COUNT(*) AS meal_count
                FROM meals
                WHERE user_id = ? AND meal_date >= ?
                GROUP BY meal_date
                """,
                (user_id, last_7_dates[0]),
            ).fetchall()
            cal_map = {r["meal_date"]: r["total_cal"] for r in cal_rows}
            meal_count_map = {r["meal_date"]: r["meal_count"] for r in cal_rows}

            meal_type_rows = conn.execute(
                "SELECT meal_type, COUNT(*) AS cnt FROM meals WHERE user_id = ? GROUP BY meal_type",
                (user_id,),
            ).fetchall()
            type_map = {r["meal_type"]: r["cnt"] for r in meal_type_rows}

            learned_count = conn.execute(
                "SELECT COUNT(*) FROM learning_progress WHERE user_id = ? AND completed = 1",
                (user_id,),
            ).fetchone()[0]
        finally:
            conn.close()

        short_labels = [datetime.strptime(d, "%Y-%m-%d").strftime("%b %d") for d in last_7_dates]

        return jsonify(
            {
                "quiz": {
                    "labels": [f"Attempt {i + 1}" for i in range(len(quiz_rows))],
                    "percentages": [q["percentage"] for q in quiz_rows],
                },
                "water": {
                    "labels": short_labels,
                    "amounts": [water_map.get(d, 0) for d in last_7_dates],
                    "goal": water_goal,
                },
                "meals": {
                    "labels": short_labels,
                    "calories": [cal_map.get(d, 0) for d in last_7_dates],
                    "counts": [meal_count_map.get(d, 0) for d in last_7_dates],
                    "by_type": {t: type_map.get(t, 0) for t in VALID_MEAL_TYPES},
                },
                "learning": {
                    "completed": learned_count,
                    "remaining": max(0, len(NUTRIENTS_DATA) - learned_count),
                    "total": len(NUTRIENTS_DATA),
                },
            }
        )

    # ------------------------------------------------------------------
    # Error Handlers
    # ------------------------------------------------------------------

    @app.route("/healthz")
    def healthz():
        return jsonify({"status": "ok", "runtime": "vercel" if is_vercel_env() else "local"})

    @app.errorhandler(404)
    def page_not_found(_err):
        return (
            render_template_string(
                """
                {% extends 'base.html' %}
                {% block title %}Page Not Found | NutriAware{% endblock %}
                {% block content %}
                <section class="section">
                  <div class="container">
                    <div class="empty-state card">
                      <div class="empty-icon"><i data-lucide="compass"></i></div>
                      <h1>404 — Page Not Found</h1>
                      <p>The nutrition page you requested could not be found. Let's get you back on track.</p>
                      <a href="{{ url_for('index') }}" class="btn btn-primary">Return Home</a>
                    </div>
                  </div>
                </section>
                {% endblock %}
                """
            ),
            404,
        )

    @app.errorhandler(500)
    def internal_error(_err):
        return (
            render_template_string(
                """
                {% extends 'base.html' %}
                {% block title %}Something Went Wrong | NutriAware{% endblock %}
                {% block content %}
                <section class="section">
                  <div class="container">
                    <div class="empty-state card">
                      <div class="empty-icon"><i data-lucide="alert-triangle"></i></div>
                      <h1>500 — Unexpected Error</h1>
                      <p>Something unexpected happened on the server. Please try again or return to your dashboard.</p>
                      <a href="{{ url_for('index') }}" class="btn btn-primary">Return Home</a>
                    </div>
                  </div>
                </section>
                {% endblock %}
                """
            ),
            500,
        )

    return app


app = create_app()

if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "1") == "1" and not is_vercel_env()
    app.run(debug=debug_mode, host="127.0.0.1", port=5000)
