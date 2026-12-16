"""
Comprehensive Nutrition & Food Explorer Blueprint for NutriAware.

Provides:
- /explore-nutrition: Nutrient-based food discovery, advanced filters,
  9-unit quantity calculator, food comparison, and daily tracker integration.
- /api/explorer/*: Indexed SQLite JSON endpoints using real IFCT 2017 and
  USDA FoodData Central composition records.
"""

from datetime import date, datetime
import json
from flask import Blueprint, current_app, jsonify, render_template, request, session

from database import get_db_connection

explorer_bp = Blueprint("nutrition_explorer", __name__)


def _db():
    return get_db_connection(current_app.config.get("DB_PATH"))


def _age_to_group(age):
    try:
        return "18-30" if int(age) <= 30 else "31-50"
    except (TypeError, ValueError):
        return "18-30"


def _get_targets_map(conn, age=21, sex="male", activity_level="moderate"):
    age_group = _age_to_group(age)
    sex_clean = sex if sex in ("male", "female") else "male"
    act_clean = activity_level if activity_level in ("sedentary", "moderate", "active") else "moderate"

    rows = conn.execute(
        """
        SELECT n.slug, n.name, n.unit, n.rda_default, n.upper_limit AS default_ul,
               nc.slug AS category_slug, nc.name AS category_name,
               t.target_amount, t.upper_limit AS profile_ul, t.standard_name
        FROM nutrients n
        JOIN nutrient_categories nc ON n.category_id = nc.id
        LEFT JOIN nutritional_reference_targets t
          ON t.nutrient_id = n.id
         AND t.age_group = ?
         AND t.sex = ?
         AND t.activity_level = ?
        ORDER BY n.display_order ASC
        """,
        (age_group, sex_clean, act_clean),
    ).fetchall()

    targets = {}
    for r in rows:
        ul = r["profile_ul"] if r["profile_ul"] is not None else r["default_ul"]
        targets[r["slug"]] = {
            "slug": r["slug"],
            "name": r["name"],
            "unit": r["unit"],
            "category_slug": r["category_slug"],
            "category_name": r["category_name"],
            "target": r["target_amount"] if r["target_amount"] is not None else r["rda_default"],
            "upper_limit": ul,
            "standard": r["standard_name"] or "ICMR-NIN / USDA DRI",
        }
    return targets


def _resolve_grams(conn, food_id, qty, unit_type):
    if unit_type == "g":
        return qty
    if unit_type == "kg":
        return qty * 1000.0
    if unit_type == "ml":
        return qty
    if unit_type == "l":
        return qty * 1000.0
    row = conn.execute(
        "SELECT grams_equivalent FROM serving_sizes WHERE food_id = ? AND unit_type = ? LIMIT 1",
        (food_id, unit_type),
    ).fetchone()
    if row:
        return qty * row["grams_equivalent"]
    fallbacks = {"cup": 150.0, "tbsp": 15.0, "tsp": 5.0, "piece": 100.0, "serving": 100.0}
    return qty * fallbacks.get(unit_type, 100.0)


@explorer_bp.route("/explore-nutrition")
def explore_nutrition():
    conn = _db()
    try:
        categories = conn.execute(
            "SELECT id, name, slug, description FROM nutrient_categories ORDER BY display_order ASC"
        ).fetchall()
        nutrients = conn.execute(
            """
            SELECT n.id, n.name, n.slug, n.unit, n.rda_default, n.upper_limit, n.role_summary,
                   nc.slug AS category_slug
            FROM nutrients n
            JOIN nutrient_categories nc ON n.category_id = nc.id
            ORDER BY n.display_order ASC
            """
        ).fetchall()
        food_categories = conn.execute(
            "SELECT id, name, slug FROM food_categories ORDER BY display_order ASC"
        ).fetchall()
        total_foods = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
        sources = conn.execute("SELECT name, short_code FROM data_sources").fetchall()

        user_profile = {"age": 21, "sex": "male", "activity_level": "moderate"}
        if session.get("user_id"):
            u = conn.execute(
                "SELECT age, sex, activity_level FROM users WHERE id = ?",
                (session["user_id"],),
            ).fetchone()
            if u:
                user_profile = {
                    "age": u["age"] or 21,
                    "sex": u["sex"] or "male",
                    "activity_level": u["activity_level"] or "moderate",
                }
    finally:
        conn.close()

    grouped_nutrients = []
    for cat in categories:
        items = [dict(n) for n in nutrients if n["category_slug"] == cat["slug"]]
        grouped_nutrients.append({**dict(cat), "nutrients": items})

    return render_template(
        "explore_nutrition.html",
        grouped_nutrients=grouped_nutrients,
        all_nutrients_count=len(nutrients),
        food_categories=food_categories,
        total_foods=total_foods,
        sources=sources,
        user_profile=user_profile,
        today_iso=date.today().isoformat(),
    )


@explorer_bp.route("/api/explorer/foods")
def api_explorer_foods():
    nutrients_param = request.args.get("nutrients", "").strip()
    selected_slugs = [s.strip().lower() for s in nutrients_param.split(",") if s.strip()]
    match_mode = request.args.get("match", "all").lower()
    if match_mode not in ("all", "any"):
        match_mode = "all"

    try:
        min_amount = max(0.0, float(request.args.get("min_amount", 0) or 0))
    except ValueError:
        min_amount = 0.0

    q = request.args.get("q", "").strip().lower()
    category_slug = request.args.get("category", "all").strip().lower()
    diet = request.args.get("diet", "all").strip()
    origin = request.args.get("origin", "all").strip().lower()
    prep = request.args.get("prep", "all").strip().lower()
    preset = request.args.get("preset", "").strip().lower()
    sort_by = request.args.get("sort", "highest_nutrient").strip().lower()

    min_kcal = request.args.get("min_kcal", type=float)
    max_kcal = request.args.get("max_kcal", type=float)
    page = max(1, request.args.get("page", 1, type=int) or 1)
    per_page = min(48, max(6, request.args.get("per_page", 18, type=int) or 18))

    conn = _db()
    try:
        slug_to_id = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM nutrients").fetchall()}
        selected_slugs = [s for s in selected_slugs if s in slug_to_id][:15]

        where_clauses = ["1=1"]
        params = []

        if q:
            where_clauses.append("(f.normalized_name LIKE ? OR LOWER(f.name) LIKE ?)")
            params.extend([f"%{q}%", f"%{q}%"])

        if category_slug and category_slug != "all":
            where_clauses.append("fc.slug = ?")
            params.append(category_slug)

        if diet == "Vegetarian":
            where_clauses.append("f.diet_type IN ('Vegetarian', 'Vegan')")
        elif diet == "Vegan":
            where_clauses.append("f.diet_type = 'Vegan'")
        elif diet == "Eggetarian":
            where_clauses.append("f.diet_type IN ('Eggetarian', 'Vegetarian', 'Vegan')")
        elif diet == "Non-Vegetarian":
            where_clauses.append("f.diet_type = 'Non-Vegetarian'")

        if origin == "indian":
            where_clauses.append("f.is_indian = 1")
        elif origin == "international":
            where_clauses.append("f.is_indian = 0")

        if prep in ("raw", "cooked"):
            where_clauses.append("f.preparation_state = ?")
            params.append(prep)

        # Calorie range filter
        if min_kcal is not None or max_kcal is not None:
            kcal_nid = slug_to_id["energy-kcal"]
            kcal_conds = ["fn_k.food_id = f.id", "fn_k.nutrient_id = ?"]
            params.append(kcal_nid)
            if min_kcal is not None:
                kcal_conds.append("fn_k.amount_per_100g >= ?")
                params.append(min_kcal)
            if max_kcal is not None:
                kcal_conds.append("fn_k.amount_per_100g <= ?")
                params.append(max_kcal)
            where_clauses.append(f"EXISTS (SELECT 1 FROM food_nutrients fn_k WHERE {' AND '.join(kcal_conds)})")

        # Quick nutritional presets
        if preset == "high_protein":
            where_clauses.append("EXISTS (SELECT 1 FROM food_nutrients fn_p WHERE fn_p.food_id = f.id AND fn_p.nutrient_id = ? AND fn_p.amount_per_100g >= 15)")
            params.append(slug_to_id["protein"])
        elif preset == "high_fibre":
            where_clauses.append("EXISTS (SELECT 1 FROM food_nutrients fn_fb WHERE fn_fb.food_id = f.id AND fn_fb.nutrient_id = ? AND fn_fb.amount_per_100g >= 6)")
            params.append(slug_to_id["dietary-fibre"])
        elif preset == "low_sodium":
            where_clauses.append("EXISTS (SELECT 1 FROM food_nutrients fn_na WHERE fn_na.food_id = f.id AND fn_na.nutrient_id = ? AND fn_na.amount_per_100g <= 140)")
            params.append(slug_to_id["sodium"])
        elif preset == "low_sugar":
            where_clauses.append("EXISTS (SELECT 1 FROM food_nutrients fn_sg WHERE fn_sg.food_id = f.id AND fn_sg.nutrient_id = ? AND fn_sg.amount_per_100g <= 5)")
            params.append(slug_to_id["total-sugar"])

        # Multi-nutrient ALL or ANY filter with minimum threshold
        if selected_slugs:
            n_ids = [slug_to_id[s] for s in selected_slugs]
            ph = ",".join("?" for _ in n_ids)
            thresh = min_amount if min_amount > 0 else 0.0001
            if match_mode == "all":
                where_clauses.append(
                    f"""
                    f.id IN (
                        SELECT food_id FROM food_nutrients
                        WHERE nutrient_id IN ({ph})
                          AND amount_per_100g IS NOT NULL
                          AND amount_per_100g >= ?
                        GROUP BY food_id
                        HAVING COUNT(DISTINCT nutrient_id) = ?
                    )
                    """
                )
                params.extend(n_ids)
                params.append(thresh)
                params.append(len(n_ids))
            else:
                where_clauses.append(
                    f"""
                    f.id IN (
                        SELECT DISTINCT food_id FROM food_nutrients
                        WHERE nutrient_id IN ({ph})
                          AND amount_per_100g IS NOT NULL
                          AND amount_per_100g >= ?
                    )
                    """
                )
                params.extend(n_ids)
                params.append(thresh)

        where_sql = " AND ".join(where_clauses)
        total = conn.execute(
            f"SELECT COUNT(*) FROM foods f JOIN food_categories fc ON f.category_id = fc.id WHERE {where_sql}",
            params,
        ).fetchone()[0]

        primary_nut = selected_slugs[0] if selected_slugs else "protein"
        offset = (page - 1) * per_page

        if sort_by == "az":
            food_rows = conn.execute(
                f"""
                SELECT f.id, f.name, f.diet_type, f.preparation_state, f.is_indian,
                       fc.name AS category_name, fc.slug AS category_slug,
                       ds.short_code AS source_code, ds.name AS source_name
                FROM foods f
                JOIN food_categories fc ON f.category_id = fc.id
                JOIN data_sources ds ON f.source_id = ds.id
                WHERE {where_sql}
                ORDER BY f.name ASC
                LIMIT ? OFFSET ?
                """,
                [*params, per_page, offset],
            ).fetchall()
        else:
            if sort_by in ("highest_kcal", "lowest_kcal"):
                sort_nid = slug_to_id["energy-kcal"]
                direction = "DESC" if sort_by == "highest_kcal" else "ASC"
            else:
                sort_nid = slug_to_id[primary_nut]
                direction = "ASC" if sort_by == "lowest_nutrient" else "DESC"

            null_fallback = 9999999 if direction == "ASC" else -1
            food_rows = conn.execute(
                f"""
                SELECT f.id, f.name, f.diet_type, f.preparation_state, f.is_indian,
                       fc.name AS category_name, fc.slug AS category_slug,
                       ds.short_code AS source_code, ds.name AS source_name,
                       COALESCE(fn_s.amount_per_100g, ?) AS sort_val
                FROM foods f
                JOIN food_categories fc ON f.category_id = fc.id
                JOIN data_sources ds ON f.source_id = ds.id
                LEFT JOIN food_nutrients fn_s
                  ON fn_s.food_id = f.id AND fn_s.nutrient_id = ?
                WHERE {where_sql}
                ORDER BY sort_val {direction}, f.is_indian DESC, f.name ASC
                LIMIT ? OFFSET ?
                """,
                [null_fallback, sort_nid, *params, per_page, offset],
            ).fetchall()

        food_ids = [r["id"] for r in food_rows]
        display_slugs = list(dict.fromkeys(["energy-kcal", "protein", "carbohydrates", "total-fat", "dietary-fibre", *selected_slugs]))
        nut_map = {}
        srv_map = {}

        if food_ids:
            f_ph = ",".join("?" for _ in food_ids)
            s_ph = ",".join("?" for _ in display_slugs)
            for r in conn.execute(
                f"""
                SELECT fn.food_id, n.slug, n.name, fn.amount_per_100g, fn.unit
                FROM food_nutrients fn
                JOIN nutrients n ON fn.nutrient_id = n.id
                WHERE fn.food_id IN ({f_ph}) AND n.slug IN ({s_ph})
                """,
                [*food_ids, *display_slugs],
            ).fetchall():
                nut_map.setdefault(r["food_id"], {})[r["slug"]] = {
                    "name": r["name"],
                    "amount": r["amount_per_100g"],
                    "unit": r["unit"],
                }

            for s in conn.execute(
                f"SELECT food_id, unit_type, label, grams_equivalent FROM serving_sizes WHERE food_id IN ({f_ph})",
                food_ids,
            ).fetchall():
                srv_map.setdefault(s["food_id"], []).append(dict(s))
    finally:
        conn.close()

    foods_out = [
        {
            "id": r["id"],
            "name": r["name"],
            "diet_type": r["diet_type"],
            "preparation_state": r["preparation_state"],
            "is_indian": bool(r["is_indian"]),
            "category_name": r["category_name"],
            "category_slug": r["category_slug"],
            "source_code": r["source_code"],
            "source_name": r["source_name"],
            "nutrients": nut_map.get(r["id"], {}),
            "servings": srv_map.get(r["id"], [{"unit_type": "g", "label": "100 g", "grams_equivalent": 100.0}]),
        }
        for r in food_rows
    ]

    return jsonify(
        {
            "ok": True,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": max(1, (total + per_page - 1) // per_page),
            "foods": foods_out,
        }
    )


@explorer_bp.route("/api/explorer/food/<int:food_id>")
def api_explorer_food_detail(food_id):
    conn = _db()
    try:
        food = conn.execute(
            """
            SELECT f.id, f.name, f.diet_type, f.preparation_state, f.is_indian,
                   fc.name AS category_name, ds.name AS source_name, ds.short_code AS source_code
            FROM foods f
            JOIN food_categories fc ON f.category_id = fc.id
            JOIN data_sources ds ON f.source_id = ds.id
            WHERE f.id = ?
            """,
            (food_id,),
        ).fetchone()
        if not food:
            return jsonify({"ok": False, "error": "Food not found."}), 404

        rows = conn.execute(
            """
            SELECT n.slug, n.name, n.unit, nc.name AS category_name, fn.amount_per_100g
            FROM nutrients n
            JOIN nutrient_categories nc ON n.category_id = nc.id
            LEFT JOIN food_nutrients fn ON fn.nutrient_id = n.id AND fn.food_id = ?
            ORDER BY nc.display_order ASC, n.display_order ASC
            """,
            (food_id,),
        ).fetchall()
    finally:
        conn.close()

    return jsonify({"ok": True, "food": dict(food), "nutrients": [dict(r) for r in rows]})


@explorer_bp.route("/api/explorer/compare")
def api_explorer_compare():
    ids_raw = request.args.get("ids", "").strip()
    food_ids = list(dict.fromkeys(int(x) for x in ids_raw.split(",") if x.strip().isdigit()))[:5]
    if not food_ids:
        return jsonify({"ok": True, "foods": [], "rows": []})

    conn = _db()
    try:
        ph = ",".join("?" for _ in food_ids)
        foods = conn.execute(
            f"""
            SELECT f.id, f.name, f.diet_type, f.preparation_state, fc.name AS category_name, ds.short_code AS source_code
            FROM foods f
            JOIN food_categories fc ON f.category_id = fc.id
            JOIN data_sources ds ON f.source_id = ds.id
            WHERE f.id IN ({ph})
            """,
            food_ids,
        ).fetchall()

        nutrients = conn.execute(
            """
            SELECT n.id, n.slug, n.name, n.unit, nc.name AS category_name
            FROM nutrients n
            JOIN nutrient_categories nc ON n.category_id = nc.id
            ORDER BY nc.display_order ASC, n.display_order ASC
            """
        ).fetchall()

        fn_rows = conn.execute(
            f"SELECT food_id, nutrient_id, amount_per_100g FROM food_nutrients WHERE food_id IN ({ph})",
            food_ids,
        ).fetchall()
    finally:
        conn.close()

    val_map = {(r["food_id"], r["nutrient_id"]): r["amount_per_100g"] for r in fn_rows}
    matrix = []
    for n in nutrients:
        vals = {str(f["id"]): val_map.get((f["id"], n["id"])) for f in foods}
        if any(v is not None for v in vals.values()):
            matrix.append(
                {
                    "slug": n["slug"],
                    "name": n["name"],
                    "unit": n["unit"],
                    "category_name": n["category_name"],
                    "values": vals,
                }
            )

    return jsonify({"ok": True, "foods": [dict(f) for f in foods], "rows": matrix})


@explorer_bp.route("/api/explorer/calculate", methods=["POST"])
def api_explorer_calculate():
    payload = request.get_json(silent=True) or {}
    items = payload.get("items") or []
    age = payload.get("age", 21)
    sex = payload.get("sex", "male")
    activity_level = payload.get("activity_level", "moderate")
    valid_units = {"g", "kg", "ml", "l", "cup", "tbsp", "tsp", "piece", "serving"}

    conn = _db()
    try:
        targets = _get_targets_map(conn, age=age, sex=sex, activity_level=activity_level)
        all_nutrients = conn.execute(
            """
            SELECT n.id, n.slug, n.name, n.unit, nc.slug AS category_slug, nc.name AS category_name
            FROM nutrients n
            JOIN nutrient_categories nc ON n.category_id = nc.id
            ORDER BY n.display_order ASC
            """
        ).fetchall()

        totals = {
            n["slug"]: {
                "slug": n["slug"],
                "name": n["name"],
                "unit": n["unit"],
                "category_slug": n["category_slug"],
                "category_name": n["category_name"],
                "amount": 0.0,
                "has_data": False,
                "target": targets[n["slug"]]["target"],
                "upper_limit": targets[n["slug"]]["upper_limit"],
            }
            for n in all_nutrients
        }

        parsed = []
        for raw in items[:50]:
            try:
                fid = int(raw.get("food_id"))
                qty = float(raw.get("quantity", 100))
            except (TypeError, ValueError):
                continue
            if qty <= 0 or qty > 10000:
                continue
            ut = str(raw.get("unit_type", "g")).strip().lower()
            if ut not in valid_units:
                ut = "g"

            f_row = conn.execute("SELECT id, name FROM foods WHERE id = ?", (fid,)).fetchone()
            if not f_row:
                continue

            grams = _resolve_grams(conn, fid, qty, ut)
            factor = grams / 100.0
            parsed.append(
                {
                    "food_id": fid,
                    "name": f_row["name"],
                    "quantity": qty,
                    "unit_type": ut,
                    "grams_total": round(grams, 2),
                }
            )

            for r in conn.execute(
                """
                SELECT n.slug, fn.amount_per_100g
                FROM food_nutrients fn
                JOIN nutrients n ON fn.nutrient_id = n.id
                WHERE fn.food_id = ? AND fn.amount_per_100g IS NOT NULL
                """,
                (fid,),
            ).fetchall():
                slug = r["slug"]
                if slug in totals:
                    totals[slug]["amount"] += r["amount_per_100g"] * factor
                    totals[slug]["has_data"] = True

        meeting, below, above = [], [], []
        gap_slugs = []
        results = []

        for n in all_nutrients:
            slug = n["slug"]
            e = totals[slug]
            amt = round(e["amount"], 2) if e["has_data"] else None
            tgt = e["target"]
            ul = e["upper_limit"]
            pct = round((amt / tgt) * 100, 1) if (amt is not None and tgt and tgt > 0) else None
            rem = round(max(0.0, tgt - (amt or 0.0)), 2) if tgt else None
            exceeds_ul = bool(amt is not None and ul is not None and amt > ul)

            e["amount"] = amt
            e["pct"] = pct
            e["remaining"] = rem
            e["exceeds_upper_limit"] = exceeds_ul
            results.append(e)

            if tgt and tgt > 0:
                val = amt or 0.0
                if exceeds_ul or (pct is not None and pct > 115.0):
                    above.append(e)
                elif pct is not None and pct >= 85.0:
                    meeting.append(e)
                else:
                    below.append(e)
                    if slug not in ("sodium", "total-sugar", "saturated-fat", "trans-fat", "cholesterol", "chloride", "fluoride"):
                        gap_slugs.append((slug, pct or 0.0))

        gap_slugs.sort(key=lambda x: x[1])
        suggestions = []
        used_ids = {p["food_id"] for p in parsed}
        for g_slug, _p in gap_slugs[:3]:
            for sr in conn.execute(
                """
                SELECT f.id, f.name, fc.name AS category_name, f.diet_type,
                       fn.amount_per_100g, n.name AS nutrient_name, n.unit
                FROM food_nutrients fn
                JOIN foods f ON fn.food_id = f.id
                JOIN food_categories fc ON f.category_id = fc.id
                JOIN nutrients n ON fn.nutrient_id = n.id
                WHERE n.slug = ? AND fn.amount_per_100g IS NOT NULL AND fn.amount_per_100g > 0
                ORDER BY fn.amount_per_100g DESC, f.is_indian DESC
                LIMIT 5
                """,
                (g_slug,),
            ).fetchall():
                if sr["id"] not in used_ids:
                    suggestions.append(
                        {
                            "food_id": sr["id"],
                            "food_name": sr["name"],
                            "category_name": sr["category_name"],
                            "diet_type": sr["diet_type"],
                            "target_nutrient": sr["nutrient_name"],
                            "amount_per_100g": round(sr["amount_per_100g"], 2),
                            "unit": sr["unit"],
                        }
                    )
                    used_ids.add(sr["id"])
                    if len(suggestions) >= 6:
                        break
            if len(suggestions) >= 6:
                break
    finally:
        conn.close()

    return jsonify(
        {
            "ok": True,
            "selections": parsed,
            "nutrients": results,
            "status": {"meeting": meeting, "below": below, "above": above},
            "suggestions": suggestions,
        }
    )


@explorer_bp.route("/api/explorer/save-to-tracker", methods=["POST"])
def api_explorer_save_to_tracker():
    if not session.get("user_id"):
        return jsonify({"ok": False, "error": "Please log in to save foods to your daily tracker."}), 401

    payload = request.get_json(silent=True) or {}
    items = payload.get("items") or []
    meal_type = payload.get("meal_type", "Lunch")
    if meal_type not in ("Breakfast", "Lunch", "Snacks", "Dinner"):
        meal_type = "Lunch"
    record_date = (payload.get("date") or date.today().isoformat()).strip()
    try:
        datetime.strptime(record_date, "%Y-%m-%d")
    except ValueError:
        record_date = date.today().isoformat()

    if not items:
        return jsonify({"ok": False, "error": "No foods selected to save."}), 400

    uid = session["user_id"]
    conn = _db()
    saved_count = 0
    try:
        conn.execute(
            "DELETE FROM user_food_selections WHERE user_id = ? AND selected_date = ?",
            (uid, record_date),
        )
        for raw in items[:50]:
            try:
                fid = int(raw.get("food_id"))
                qty = float(raw.get("quantity", 100))
            except (TypeError, ValueError):
                continue
            if qty <= 0 or qty > 10000:
                continue
            ut = str(raw.get("unit_type", "g")).strip().lower()
            food = conn.execute("SELECT id, name FROM foods WHERE id = ?", (fid,)).fetchone()
            if not food:
                continue

            grams = _resolve_grams(conn, fid, qty, ut)
            conn.execute(
                """
                INSERT INTO user_food_selections (user_id, food_id, quantity, unit_type, grams_total, selected_date)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (uid, fid, qty, ut, round(grams, 2), record_date),
            )

            # Log each selected food into existing meals table so Dashboard/Tracker/Progress stay in sync
            kcal_row = conn.execute(
                """
                SELECT fn.amount_per_100g
                FROM food_nutrients fn
                JOIN nutrients n ON fn.nutrient_id = n.id
                WHERE fn.food_id = ? AND n.slug = 'energy-kcal'
                """,
                (fid,),
            ).fetchone()
            kcal_val = round((kcal_row["amount_per_100g"] or 0) * (grams / 100.0)) if kcal_row else 0
            conn.execute(
                """
                INSERT INTO meals (user_id, meal_date, meal_type, food_name, portion, calories, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, record_date, meal_type, food["name"], f"{qty} {ut} ({round(grams)} g)", kcal_val, "Added from Explore Nutrition"),
            )
            saved_count += 1

        conn.commit()
    finally:
        conn.close()

    return jsonify({"ok": True, "saved_count": saved_count, "date": record_date, "meal_type": meal_type})


@explorer_bp.route("/api/explorer/selections")
def api_explorer_selections():
    if not session.get("user_id"):
        return jsonify({"ok": True, "items": []})
    record_date = (request.args.get("date") or date.today().isoformat()).strip()
    conn = _db()
    try:
        rows = conn.execute(
            """
            SELECT ufs.food_id, ufs.quantity, ufs.unit_type, ufs.grams_total, f.name
            FROM user_food_selections ufs
            JOIN foods f ON ufs.food_id = f.id
            WHERE ufs.user_id = ? AND ufs.selected_date = ?
            ORDER BY ufs.id ASC
            """,
            (session["user_id"], record_date),
        ).fetchall()

        fids = [r["food_id"] for r in rows]
        srv_map = {}
        if fids:
            ph = ",".join("?" for _ in fids)
            for s in conn.execute(
                f"SELECT food_id, unit_type, label, grams_equivalent FROM serving_sizes WHERE food_id IN ({ph})",
                fids,
            ).fetchall():
                srv_map.setdefault(s["food_id"], []).append(dict(s))
    finally:
        conn.close()

    return jsonify(
        {
            "ok": True,
            "items": [
                {**dict(r), "servings": srv_map.get(r["food_id"], [{"unit_type": "g", "label": "100 g", "grams_equivalent": 100.0}])}
                for r in rows
            ],
        }
    )
