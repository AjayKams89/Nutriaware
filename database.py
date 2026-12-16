"""
Database layer and curated nutrition awareness content for NutriAware.

Manages SQLite connection helpers, automatic schema initialization in
`instance/nutriware.db`, seeding of 22 nutrition quiz questions and a
demo student account (optional convenience for presentations), plus
structured educational datasets for the Nutrition, Food Guide, Diet Planner,
and Daily Tips modules.
"""

from datetime import date, datetime, timedelta
import json
import os
import shutil
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
DB_PATH = os.path.join(INSTANCE_DIR, "nutriware.db")
CATALOG_DB_PATH = os.path.join(BASE_DIR, "data", "nutrition_catalog.db")


def is_vercel_env():
    """Return True when running inside Vercel's serverless environment."""
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def resolve_db_path(db_path=None):
    """Resolve the writable SQLite path for local dev or Vercel serverless."""
    if db_path:
        return db_path
    env_path = os.environ.get("NUTRIAWARE_DB_PATH", "").strip()
    if env_path:
        return env_path
    if is_vercel_env():
        return os.path.join("/tmp", "nutriware.db")
    return DB_PATH


def _open_sqlite(target_path):
    parent = os.path.dirname(target_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db_connection(db_path=None):
    """Return a SQLite connection with Row factory and foreign keys enabled."""
    target_path = resolve_db_path(db_path)
    if not os.path.exists(target_path):
        init_db(target_path)
    return _open_sqlite(target_path)


def _ensure_catalog_migration(conn):
    """Additive migration for comprehensive nutrition catalog and tracking tables."""
    # If an earlier catalog schema lacks role_summary/upper_limit and has 0 user selections,
    # upgrade only the read-only catalog tables while preserving all user/tracker/quiz data.
    nut_cols = {r[1] for r in conn.execute("PRAGMA table_info(nutrients)").fetchall()}
    if nut_cols and "role_summary" not in nut_cols:
        for old_tbl in (
            "food_nutrients",
            "serving_sizes",
            "nutritional_reference_targets",
            "foods",
            "food_categories",
            "nutrients",
            "nutrient_categories",
            "data_sources",
        ):
            conn.execute(f"DROP TABLE IF EXISTS {old_tbl}")

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS data_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            short_code TEXT UNIQUE NOT NULL,
            url TEXT NOT NULL,
            license_note TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS nutrient_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            display_order INTEGER NOT NULL,
            description TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS nutrients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            unit TEXT NOT NULL,
            rda_default REAL,
            upper_limit REAL,
            role_summary TEXT NOT NULL,
            display_order INTEGER NOT NULL,
            FOREIGN KEY (category_id) REFERENCES nutrient_categories(id)
        );

        CREATE TABLE IF NOT EXISTS food_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            display_order INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_code TEXT NOT NULL,
            name TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            source_id INTEGER NOT NULL,
            diet_type TEXT NOT NULL,
            preparation_state TEXT NOT NULL,
            is_indian INTEGER NOT NULL DEFAULT 0,
            default_serving_g REAL NOT NULL DEFAULT 100.0,
            UNIQUE (source_id, external_code),
            FOREIGN KEY (category_id) REFERENCES food_categories(id),
            FOREIGN KEY (source_id) REFERENCES data_sources(id)
        );

        CREATE INDEX IF NOT EXISTS idx_foods_name ON foods(normalized_name);
        CREATE INDEX IF NOT EXISTS idx_foods_category ON foods(category_id);
        CREATE INDEX IF NOT EXISTS idx_foods_diet ON foods(diet_type);
        CREATE INDEX IF NOT EXISTS idx_foods_indian ON foods(is_indian);
        CREATE INDEX IF NOT EXISTS idx_foods_prep ON foods(preparation_state);

        CREATE TABLE IF NOT EXISTS food_nutrients (
            food_id INTEGER NOT NULL,
            nutrient_id INTEGER NOT NULL,
            amount_per_100g REAL,
            unit TEXT NOT NULL,
            source_id INTEGER NOT NULL,
            PRIMARY KEY (food_id, nutrient_id),
            FOREIGN KEY (food_id) REFERENCES foods(id) ON DELETE CASCADE,
            FOREIGN KEY (nutrient_id) REFERENCES nutrients(id) ON DELETE CASCADE,
            FOREIGN KEY (source_id) REFERENCES data_sources(id)
        );

        CREATE INDEX IF NOT EXISTS idx_fn_nutrient_amount ON food_nutrients(nutrient_id, amount_per_100g DESC);

        CREATE TABLE IF NOT EXISTS serving_sizes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_id INTEGER NOT NULL,
            unit_type TEXT NOT NULL,
            label TEXT NOT NULL,
            grams_equivalent REAL NOT NULL,
            FOREIGN KEY (food_id) REFERENCES foods(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_serving_food ON serving_sizes(food_id);

        CREATE TABLE IF NOT EXISTS nutritional_reference_targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nutrient_id INTEGER NOT NULL,
            age_group TEXT NOT NULL,
            sex TEXT NOT NULL,
            activity_level TEXT NOT NULL,
            target_amount REAL NOT NULL,
            unit TEXT NOT NULL,
            upper_limit REAL,
            standard_name TEXT NOT NULL,
            FOREIGN KEY (nutrient_id) REFERENCES nutrients(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS user_food_selections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            food_id INTEGER NOT NULL,
            quantity REAL NOT NULL DEFAULT 100.0,
            unit_type TEXT NOT NULL DEFAULT 'g',
            grams_total REAL NOT NULL DEFAULT 100.0,
            selected_date TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (food_id) REFERENCES foods (id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_ufs_user_date ON user_food_selections(user_id, selected_date);

        CREATE TABLE IF NOT EXISTS daily_nutrition_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            record_date TEXT NOT NULL,
            total_kcal REAL NOT NULL DEFAULT 0,
            total_protein_g REAL NOT NULL DEFAULT 0,
            total_carbs_g REAL NOT NULL DEFAULT 0,
            total_fat_g REAL NOT NULL DEFAULT 0,
            total_fibre_g REAL NOT NULL DEFAULT 0,
            summary_json TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (user_id, record_date),
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );
        """
    )
    if conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0] == 0 and os.path.exists(CATALOG_DB_PATH):
        conn.execute("ATTACH DATABASE ? AS cat", (CATALOG_DB_PATH,))
        for tbl in (
            "data_sources",
            "nutrient_categories",
            "nutrients",
            "food_categories",
            "foods",
            "food_nutrients",
            "serving_sizes",
            "nutritional_reference_targets",
        ):
            conn.execute(f"INSERT OR IGNORE INTO main.{tbl} SELECT * FROM cat.{tbl}")
        conn.commit()
        conn.execute("DETACH DATABASE cat")


def init_db(db_path=None):
    """Create all required tables and seed initial quiz questions and demo data."""
    target_path = resolve_db_path(db_path)
    if not os.path.exists(target_path) and os.path.exists(CATALOG_DB_PATH):
        parent = os.path.dirname(target_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        shutil.copy2(CATALOG_DB_PATH, target_path)

    conn = _open_sqlite(target_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                college_name TEXT DEFAULT '',
                daily_water_goal_ml INTEGER NOT NULL DEFAULT 2500,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS meals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                meal_date TEXT NOT NULL,
                meal_type TEXT NOT NULL CHECK (meal_type IN ('Breakfast', 'Lunch', 'Snacks', 'Dinner')),
                food_name TEXT NOT NULL,
                portion TEXT NOT NULL,
                calories INTEGER NOT NULL DEFAULT 0,
                notes TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS water_intake (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                intake_date TEXT NOT NULL,
                glasses INTEGER NOT NULL DEFAULT 0,
                amount_ml INTEGER NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, intake_date),
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS quiz_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                question_text TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct_option TEXT NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
                explanation TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quiz_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                score INTEGER NOT NULL,
                total_questions INTEGER NOT NULL,
                percentage REAL NOT NULL,
                performance_label TEXT NOT NULL,
                answers_json TEXT NOT NULL,
                taken_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS learning_progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                nutrient_slug TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 1,
                completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, nutrient_slug),
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );
            """
        )

        # Additive migration for nutrition catalog, selections, and user profile fields
        _ensure_catalog_migration(conn)
        user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "age" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN age INTEGER NOT NULL DEFAULT 21")
        if "sex" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN sex TEXT NOT NULL DEFAULT 'male'")
        if "activity_level" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN activity_level TEXT NOT NULL DEFAULT 'moderate'")

        # Seed quiz questions if none exist
        existing_questions = conn.execute("SELECT COUNT(*) FROM quiz_questions").fetchone()[0]
        if existing_questions == 0:
            conn.executemany(
                """
                INSERT INTO quiz_questions
                (category, question_text, option_a, option_b, option_c, option_d, correct_option, explanation)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                QUIZ_SEED_QUESTIONS,
            )

        # Seed a single demo student account if no users exist yet
        existing_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing_users == 0:
            _seed_demo_student(conn)

        conn.commit()
    finally:
        conn.close()


def _seed_demo_student(conn):
    """Populate one sample college student account with realistic sample history."""
    demo_hash = generate_password_hash("HealthyLife123")
    cur = conn.execute(
        """
        INSERT INTO users (full_name, email, password_hash, college_name, daily_water_goal_ml)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("Aarav Sharma", "student@nutriaware.edu", demo_hash, "Greenfield Institute of Technology", 2500),
    )
    user_id = cur.lastrowid

    today = date.today()
    sample_meals = [
        (today.isoformat(), "Breakfast", "Rolled Oats with Banana & Chia Seeds", "1 large bowl", 340, "Sustained morning lecture energy"),
        (today.isoformat(), "Lunch", "Brown Rice, Dal Tadka & Cucumber Salad", "1 full plate", 520, "Balanced protein and complex carbs"),
        ((today - timedelta(days=1)).isoformat(), "Breakfast", "Vegetable Poha with Peanuts", "1 bowl", 310, "Light and iron-rich breakfast"),
        ((today - timedelta(days=1)).isoformat(), "Lunch", "Whole Wheat Rotis, Palak Paneer & Curd", "2 rotis + 1 bowl", 560, "Calcium and iron combo"),
        ((today - timedelta(days=1)).isoformat(), "Snacks", "Roasted Makhana & Green Tea", "1 cup", 140, "Study break snack"),
        ((today - timedelta(days=1)).isoformat(), "Dinner", "Grilled Tofu & Mixed Vegetable Stir-fry", "1 bowl", 420, "Light dinner before sleep"),
        ((today - timedelta(days=2)).isoformat(), "Breakfast", "Boiled Eggs & Whole Grain Toast", "2 eggs + 2 slices", 360, "High-protein start"),
        ((today - timedelta(days=2)).isoformat(), "Lunch", "Rajma Chawal with Onion Salad", "1 bowl", 540, "Complete plant protein meal"),
        ((today - timedelta(days=2)).isoformat(), "Dinner", "Moong Dal Khichdi & Yogurt", "1 bowl", 410, "Easy to digest"),
        ((today - timedelta(days=3)).isoformat(), "Breakfast", "Idli Sambar with Coconut Chutney", "3 idlis", 350, "Fermented gut-friendly meal"),
        ((today - timedelta(days=3)).isoformat(), "Snacks", "Apple Slices with Peanut Butter", "1 medium apple", 210, "Pre-evening walk snack"),
    ]
    conn.executemany(
        """
        INSERT INTO meals (user_id, meal_date, meal_type, food_name, portion, calories, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [(user_id, *m) for m in sample_meals],
    )

    water_days = [
        (today.isoformat(), 6, 1500),
        ((today - timedelta(days=1)).isoformat(), 10, 2500),
        ((today - timedelta(days=2)).isoformat(), 8, 2000),
        ((today - timedelta(days=3)).isoformat(), 9, 2250),
        ((today - timedelta(days=4)).isoformat(), 7, 1750),
        ((today - timedelta(days=5)).isoformat(), 10, 2500),
    ]
    conn.executemany(
        """
        INSERT INTO water_intake (user_id, intake_date, glasses, amount_ml)
        VALUES (?, ?, ?, ?)
        """,
        [(user_id, d, g, ml) for d, g, ml in water_days],
    )

    for slug in ("carbohydrates", "proteins", "water", "vitamins"):
        conn.execute(
            "INSERT INTO learning_progress (user_id, nutrient_slug, completed) VALUES (?, ?, 1)",
            (user_id, slug),
        )

    sample_answers = json.dumps(
        [
            {
                "question_id": 1,
                "question_text": QUIZ_SEED_QUESTIONS[0][1],
                "selected": QUIZ_SEED_QUESTIONS[0][6],
                "correct": QUIZ_SEED_QUESTIONS[0][6],
                "is_correct": True,
                "explanation": QUIZ_SEED_QUESTIONS[0][7],
                "category": QUIZ_SEED_QUESTIONS[0][0],
            }
        ]
    )
    past_quizzes = [
        (user_id, 15, 22, 68.2, "Good Start — Keep Building!", sample_answers, (datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")),
        (user_id, 19, 22, 86.4, "Nutrition Champion!", sample_answers, (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")),
    ]
    conn.executemany(
        """
        INSERT INTO quiz_results (user_id, score, total_questions, percentage, performance_label, answers_json, taken_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        past_quizzes,
    )


DAILY_TIPS = [
    {
        "title": "Pair Iron with Vitamin C",
        "tip": "Squeeze fresh lemon juice over spinach, lentils, or poha. Vitamin C significantly improves plant-based iron absorption, helping prevent campus fatigue.",
        "tag": "Smart Absorption",
    },
    {
        "title": "Hydrate Before Your First Coffee",
        "tip": "Drink 1–2 glasses of plain water right after waking up before reaching for tea or coffee to restore hydration lost overnight and sharpen morning focus.",
        "tag": "Hydration Habit",
    },
    {
        "title": "Build a Half-Plate of Color",
        "tip": "Aim to fill half of your lunch and dinner plate with colorful vegetables or salad—different colors deliver different protective antioxidants and fiber.",
        "tag": "Balanced Plate",
    },
    {
        "title": "Keep Study Snacks Whole & Crunchy",
        "tip": "Swap ultra-processed chips during late-night study sessions for roasted chickpeas, almonds, or fruit with yogurt to avoid sudden blood-sugar crashes.",
        "tag": "Study Fuel",
    },
    {
        "title": "Don't Skip Breakfast Before Early Lectures",
        "tip": "Even a 5-minute breakfast like oats, banana with peanut butter, or boiled eggs stabilizes energy and improves memory retention during morning classes.",
        "tag": "Brain Energy",
    },
    {
        "title": "Include Protein in Every Main Meal",
        "tip": "Adding dal, curd, paneer, eggs, tofu, or sprouts to each meal keeps you fuller longer and supports muscle repair after walking or campus sports.",
        "tag": "Satiety & Strength",
    },
    {
        "title": "Choose Whole Grains Over Refined Flour",
        "tip": "Brown rice, whole wheat rotis, millets, and oats release glucose gradually, giving steady concentration instead of post-lunch drowsiness.",
        "tag": "Steady Glucose",
    },
]


def get_daily_tip(offset=0):
    """Return a deterministic daily rotating nutrition tip."""
    day_index = (date.today().timetuple().tm_yday + offset) % len(DAILY_TIPS)
    return DAILY_TIPS[day_index]


NUTRIENTS_DATA = [
    {
        "slug": "carbohydrates",
        "name": "Carbohydrates",
        "badge": "Primary Energy Source",
        "tagline": "Steady fuel for brain power, lectures, and active campus days.",
        "image": "images/nutrient-carbs.svg",
        "description": (
            "Carbohydrates are organic macronutrients made of sugars, starches, and dietary fiber. "
            "Complex carbohydrates digest slowly, supplying a steady stream of glucose to your brain and muscles."
        ),
        "importance": (
            "Your brain relies almost exclusively on glucose for mental clarity, concentration, and memory. "
            "Choosing whole-food complex carbs prevents energy slumps during long study hours."
        ),
        "functions": [
            "Provide primary fuel (glucose) for the brain, nervous system, and red blood cells",
            "Power muscle contractions during walking, workouts, and sports",
            "Spare dietary protein so protein can focus on tissue repair rather than energy",
            "Store short-term energy as glycogen in the liver and skeletal muscles",
        ],
        "food_sources": [
            "Rolled oats & whole-grain porridge",
            "Brown rice, quinoa & millets (ragi, jowar)",
            "Whole wheat chapati & multigrain bread",
            "Sweet potatoes, bananas, apples & legumes",
        ],
        "benefits": [
            "Sustained mental alertness without mid-afternoon crashes",
            "Improved workout endurance and faster recovery",
            "Better mood regulation via serotonin synthesis support",
        ],
        "deficiency_effects": [
            "Persistent fatigue, brain fog, and difficulty concentrating",
            "Irritability, dizziness, or low blood sugar (hypoglycemia)",
            "Muscle breakdown when the body burns protein for emergency fuel",
        ],
    },
    {
        "slug": "proteins",
        "name": "Proteins",
        "badge": "Body Builders",
        "tagline": "Essential amino acids for tissue repair, enzymes, and immunity.",
        "image": "images/nutrient-proteins.svg",
        "description": (
            "Proteins are complex molecules built from 20 amino acids, nine of which are essential and must "
            "come from food. They form the structural framework of cells, muscles, skin, and immune antibodies."
        ),
        "importance": (
            "College students often eat carb-heavy cafeteria meals low in protein. Adequate protein maintains "
            "lean muscle mass, stabilizes appetite, and keeps immune defenses strong."
        ),
        "functions": [
            "Build and repair muscles, organs, skin, hair, and nails",
            "Produce vital enzymes that drive digestion and metabolism",
            "Form antibodies to fight campus colds and infections",
            "Transport oxygen (hemoglobin) and regulate hormones",
        ],
        "food_sources": [
            "Lentils (dal), chickpeas, kidney beans (rajma) & sprouts",
            "Eggs, Greek yogurt, curd & paneer",
            "Tofu, tempeh & soy chunks",
            "Lean poultry, fish, peanuts & pumpkin seeds",
        ],
        "benefits": [
            "Longer-lasting fullness that reduces unhealthy snack cravings",
            "Stronger muscles and faster recovery from physical activity",
            "Resilient immune system during high-stress exam weeks",
        ],
        "deficiency_effects": [
            "Muscle weakness, slow recovery, and frequent fatigue",
            "Brittle nails, hair thinning, and dry skin",
            "Weakened immunity and slower wound healing",
        ],
    },
    {
        "slug": "fats",
        "name": "Healthy Fats",
        "badge": "Brain & Hormone Support",
        "tagline": "Unsaturated lipids for vitamin absorption, cell membranes, and focus.",
        "image": "images/nutrient-fats.svg",
        "description": (
            "Dietary fats are concentrated energy sources composed of fatty acids. Monounsaturated and polyunsaturated "
            "fats (especially omega-3s) protect cardiovascular and neurological health, unlike artificial trans fats."
        ),
        "importance": (
            "Avoiding all fats can harm hormone balance and block absorption of Vitamins A, D, E, and K. "
            "Choosing smart plant and seed fats supports sharp memory and heart health."
        ),
        "functions": [
            "Enable absorption of fat-soluble vitamins (A, D, E, and K)",
            "Build healthy cell membranes and protective myelin sheaths around nerves",
            "Support hormone production and anti-inflammatory pathways",
            "Provide dense, long-lasting backup energy and cushion vital organs",
        ],
        "food_sources": [
            "Walnuts, almonds, flaxseeds & chia seeds",
            "Avocados, olives & cold-pressed olive or mustard oil",
            "Fatty fish (salmon, sardines, mackerel)",
            "Natural peanut butter & sesame seeds",
        ],
        "benefits": [
            "Sharper cognitive function and reduced inflammation",
            "Healthy glowing skin and balanced hormone levels",
            "Improved cholesterol profile and long-term heart protection",
        ],
        "deficiency_effects": [
            "Dry, flaky skin and poor temperature regulation",
            "Deficiencies in fat-soluble vitamins (A, D, E, K)",
            "Hormonal imbalances, low energy, and impaired focus",
        ],
    },
    {
        "slug": "vitamins",
        "name": "Vitamins",
        "badge": "Metabolic Spark Plugs",
        "tagline": "Essential micronutrients powering immunity, vision, and cellular energy.",
        "image": "images/nutrient-vitamins.svg",
        "description": (
            "Vitamins are organic micronutrients required in small amounts for hundreds of biochemical reactions. "
            "They include water-soluble vitamins (B-complex, C) and fat-soluble vitamins (A, D, E, K)."
        ),
        "importance": (
            "Even mild vitamin gaps—especially Vitamin D, B12, and C—can cause tiredness, low mood, and frequent "
            "illness in students spending long hours indoors studying."
        ),
        "functions": [
            "B-vitamins convert carbohydrates, fats, and proteins into usable cellular energy",
            "Vitamin C boosts collagen synthesis, immunity, and iron absorption",
            "Vitamin A maintains healthy eyesight and protective mucous barriers",
            "Vitamin D supports calcium absorption, bone density, and mood",
        ],
        "food_sources": [
            "Citrus fruits, amla, guava & bell peppers (Vitamin C)",
            "Spinach, carrots, sweet potatoes & mangoes (Vitamin A)",
            "Fortified milk, mushrooms, eggs & morning sunlight (Vitamin D)",
            "Whole grains, legumes, dairy & leafy greens (B-complex)",
        ],
        "benefits": [
            "Stronger immune defense against seasonal infections",
            "Better eye comfort during heavy laptop and screen study",
            "Vibrant skin, brisk energy metabolism, and mental sharpness",
        ],
        "deficiency_effects": [
            "Low immunity, bleeding gums, or slow recovery (Vitamin C)",
            "Night vision trouble and dry skin (Vitamin A)",
            "Bone aches, low mood, and fatigue (Vitamin D / B12)",
        ],
    },
    {
        "slug": "minerals",
        "name": "Minerals",
        "badge": "Structural & Nerve Balancers",
        "tagline": "Inorganic elements for strong bones, oxygen transport, and hydration.",
        "image": "images/nutrient-minerals.svg",
        "description": (
            "Minerals are naturally occurring inorganic elements—including macrominerals (calcium, potassium, "
            "magnesium) and trace minerals (iron, zinc, iodine)—vital for structural and electrical body functions."
        ),
        "importance": (
            "Iron-deficiency tiredness and low calcium intake are remarkably common among college students. "
            "Mineral-rich whole foods keep nerve signals crisp and bones resilient."
        ),
        "functions": [
            "Calcium and phosphorus build strong teeth and peak bone density",
            "Iron forms hemoglobin to carry oxygen from lungs to brain and muscles",
            "Potassium and magnesium regulate heartbeat, nerve impulses, and muscle relaxation",
            "Zinc supports immune cell growth, taste perception, and tissue healing",
        ],
        "food_sources": [
            "Milk, yogurt, ragi (finger millet) & sesame seeds (Calcium)",
            "Spinach, lentils, garden cress & fortified grains (Iron)",
            "Bananas, coconut water, potatoes & beans (Potassium)",
            "Pumpkin seeds, cashews, whole grains & chickpeas (Zinc & Magnesium)",
        ],
        "benefits": [
            "Higher stamina and reduced breathlessness during campus walks",
            "Fewer muscle cramps and steadier blood pressure",
            "Stronger skeletal health built during peak young-adult years",
        ],
        "deficiency_effects": [
            "Anemia, pale skin, dizziness, and chronic tiredness (Iron)",
            "Weakened bones and higher fracture risk later in life (Calcium)",
            "Muscle cramps, restless sleep, and poor stress resilience (Magnesium)",
        ],
    },
    {
        "slug": "fiber",
        "name": "Dietary Fiber",
        "badge": "Gut & Digestive Ally",
        "tagline": "Plant roughage that feeds beneficial gut microbes and steadies energy.",
        "image": "images/nutrient-fiber.svg",
        "description": (
            "Dietary fiber is the indigestible part of plant foods. Soluble fiber dissolves in water to form a "
            "gentle gel that slows sugar absorption, while insoluble fiber adds bulk for smooth digestion."
        ),
        "importance": (
            "Fast food and refined snacks strip away fiber, leading to sluggish digestion and sudden hunger. "
            "Fiber-rich meals support a thriving gut microbiome linked to better mood and immunity."
        ),
        "functions": [
            "Promote regular bowel movements and prevent constipation",
            "Slow carbohydrate digestion to prevent sharp blood-sugar spikes",
            "Bind excess LDL cholesterol in the digestive tract for heart health",
            "Act as prebiotics nourishing beneficial gut bacteria",
        ],
        "food_sources": [
            "Oats, barley, brown rice & whole wheat bran",
            "Apples, pears, guava & berries (with edible peel)",
            "Broccoli, carrots, green peas & leafy vegetables",
            "Chia seeds, flaxseeds, lentils & black beans",
        ],
        "benefits": [
            "Comfortable digestion and reduced bloating",
            "Steady fullness that supports healthy weight maintenance",
            "Balanced blood sugar and sustained focus between meals",
        ],
        "deficiency_effects": [
            "Constipation, sluggish digestion, and abdominal discomfort",
            "Rapid blood-sugar swings and frequent cravings after eating",
            "Lower gut microbiome diversity over time",
        ],
    },
    {
        "slug": "water",
        "name": "Water",
        "badge": "Essential Life Fluid",
        "tagline": "The foundational nutrient powering every cell, focus, and thermoregulation.",
        "image": "images/nutrient-water.svg",
        "description": (
            "Water makes up roughly 60% of the human body and acts as the universal medium for nutrient transport, "
            "temperature control, joint lubrication, and cellular waste removal."
        ),
        "importance": (
            "Even 1–2% mild dehydration measurably reduces concentration, increases headaches, and mimics hunger "
            "or fatigue—especially when students rely only on caffeinated drinks."
        ),
        "functions": [
            "Transport dissolved nutrients and oxygen to every cell via blood plasma",
            "Regulate internal body temperature through perspiration",
            "Lubricate joints, cushion the spinal cord, and protect sensitive tissues",
            "Flush metabolic waste products safely through the kidneys",
        ],
        "food_sources": [
            "Plain clean drinking water (target ~2.5 to 3 liters daily)",
            "Coconut water, buttermilk (chaas) & herbal infusions",
            "Water-rich produce: cucumber, watermelon, oranges & tomatoes",
            "Clear vegetable soups and hydrating broths",
        ],
        "benefits": [
            "Sharper short-term memory, mood, and lecture alertness",
            "Fewer tension headaches and healthier, clearer skin",
            "Smooth digestion and optimal physical stamina",
        ],
        "deficiency_effects": [
            "Headaches, dry mouth, dizziness, and sluggish thinking",
            "Dark-colored urine and reduced kidney waste clearance",
            "Constipation and early muscle fatigue during exercise",
        ],
    },
]


FOOD_GUIDE_ITEMS = [
    # Fruits
    {
        "id": 1,
        "name": "Apple",
        "category": "Fruits",
        "image": "images/food-apple.svg",
        "nutritional_benefits": "Rich in soluble pectin fiber (~4g per medium fruit), polyphenols, and gentle natural sugars.",
        "important_nutrients": ["Dietary Fiber", "Vitamin C", "Potassium", "Quercetin"],
        "health_benefits": "Supports gut bacteria, steadies blood sugar between classes, and makes an effortless backpack snack.",
    },
    {
        "id": 2,
        "name": "Banana",
        "category": "Fruits",
        "image": "images/food-banana.svg",
        "nutritional_benefits": "Provides quick-digesting natural energy, vitamin B6, and ~420 mg of heart-healthy potassium.",
        "important_nutrients": ["Potassium", "Vitamin B6", "Carbohydrates", "Prebiotic Fiber"],
        "health_benefits": "Prevents muscle cramps during campus sports, boosts pre-study energy, and aids calm nervous system function.",
    },
    {
        "id": 3,
        "name": "Mixed Berries",
        "category": "Fruits",
        "image": "images/food-berries.svg",
        "nutritional_benefits": "Packed with anthocyanin antioxidants, vitamin C, and high fiber with very low glycemic load.",
        "important_nutrients": ["Vitamin C", "Manganese", "Antioxidants", "Fiber"],
        "health_benefits": "Protects brain cells from oxidative stress, supports memory retention, and enhances yogurt or oatmeal bowls.",
    },
    {
        "id": 4,
        "name": "Orange",
        "category": "Fruits",
        "image": "images/food-orange.svg",
        "nutritional_benefits": "Delivers over 85% of daily Vitamin C needs in one fruit along with hydrating juice and folate.",
        "important_nutrients": ["Vitamin C", "Folate", "Potassium", "Flavonoids"],
        "health_benefits": "Strengthens immunity against seasonal colds and dramatically boosts iron absorption from plant meals.",
    },
    # Vegetables
    {
        "id": 5,
        "name": "Spinach",
        "category": "Vegetables",
        "image": "images/food-spinach.svg",
        "nutritional_benefits": "Nutrient-dense leafy green loaded with non-heme iron, folate, vitamin K, and protective lutein.",
        "important_nutrients": ["Iron", "Vitamin K", "Folate", "Magnesium"],
        "health_benefits": "Supports oxygen delivery, bone strength, and eye protection during long hours of laptop reading.",
    },
    {
        "id": 6,
        "name": "Broccoli",
        "category": "Vegetables",
        "image": "images/food-broccoli.svg",
        "nutritional_benefits": "Cruciferous vegetable offering vitamin C, sulforaphane phytonutrients, potassium, and plant fiber.",
        "important_nutrients": ["Vitamin C", "Vitamin K", "Fiber", "Sulforaphane"],
        "health_benefits": "Supports cellular detoxification, immune defense, and digestive regularity.",
    },
    {
        "id": 7,
        "name": "Carrots",
        "category": "Vegetables",
        "image": "images/food-carrots.svg",
        "nutritional_benefits": "Abundant in beta-carotene (converted to Vitamin A), crisp insoluble fiber, and biotin.",
        "important_nutrients": ["Beta-Carotene (Vit A)", "Fiber", "Vitamin K", "Potassium"],
        "health_benefits": "Promotes sharp vision, healthy skin barrier, and crunchy low-calorie snacking with hummus or curd dip.",
    },
    {
        "id": 8,
        "name": "Bell Peppers",
        "category": "Vegetables",
        "image": "images/food-bellpepper.svg",
        "nutritional_benefits": "Red and yellow peppers contain even more Vitamin C per gram than oranges plus vitamin B6.",
        "important_nutrients": ["Vitamin C", "Vitamin A", "Vitamin B6", "Carotenoids"],
        "health_benefits": "Brightens stir-fries and wraps while boosting collagen repair and antioxidant protection.",
    },
    # Dairy products
    {
        "id": 9,
        "name": "Low-Fat Milk",
        "category": "Dairy products",
        "image": "images/food-milk.svg",
        "nutritional_benefits": "Balanced source of complete dairy protein, bioavailable calcium, vitamin B12, and riboflavin.",
        "important_nutrients": ["Calcium", "Complete Protein", "Vitamin B12", "Phosphorus"],
        "health_benefits": "Strengthens bones and teeth while supporting post-exercise muscle recovery and hydration.",
    },
    {
        "id": 10,
        "name": "Curd / Greek Yogurt",
        "category": "Dairy products",
        "image": "images/food-yogurt.svg",
        "nutritional_benefits": "Probiotic-rich fermented dairy providing concentrated protein, calcium, and gut-friendly live cultures.",
        "important_nutrients": ["Probiotics", "Protein", "Calcium", "Vitamin B2"],
        "health_benefits": "Improves digestion, cools spicy meals, and supports gut-brain balance during exam stress.",
    },
    {
        "id": 11,
        "name": "Paneer (Cottage Cheese)",
        "category": "Dairy products",
        "image": "images/food-paneer.svg",
        "nutritional_benefits": "High-protein vegetarian staple rich in slow-digesting casein protein, calcium, and selenium.",
        "important_nutrients": ["Protein", "Calcium", "Phosphorus", "Vitamin B12"],
        "health_benefits": "Provides sustained satiety and muscle-building amino acids for vegetarian college students.",
    },
    {
        "id": 12,
        "name": "Buttermilk (Chaas)",
        "category": "Dairy products",
        "image": "images/food-buttermilk.svg",
        "nutritional_benefits": "Lightly spiced fermented dairy drink high in electrolytes, probiotics, and hydration with low calories.",
        "important_nutrients": ["Electrolytes", "Probiotics", "Calcium", "Water"],
        "health_benefits": "Refreshes the body in warm weather, aids lunch digestion, and replaces sugary sodas naturally.",
    },
    # Cereals and grains
    {
        "id": 13,
        "name": "Rolled Oats",
        "category": "Cereals and grains",
        "image": "images/food-oats.svg",
        "nutritional_benefits": "Whole grain famous for beta-glucan soluble fiber, slow-release complex carbs, and manganese.",
        "important_nutrients": ["Beta-Glucan Fiber", "Complex Carbs", "Iron", "Magnesium"],
        "health_benefits": "Cooks in 5 minutes in a hostel kettle, lowers LDL cholesterol, and sustains morning focus.",
    },
    {
        "id": 14,
        "name": "Brown Rice",
        "category": "Cereals and grains",
        "image": "images/food-brownrice.svg",
        "nutritional_benefits": "Unrefined whole grain retaining its nutritious bran and germ layers full of B-vitamins and magnesium.",
        "important_nutrients": ["Complex Carbs", "Magnesium", "Vitamin B6", "Fiber"],
        "health_benefits": "Delivers steadier energy than polished white rice and pairs perfectly with dals and curries.",
    },
    {
        "id": 15,
        "name": "Quinoa",
        "category": "Cereals and grains",
        "image": "images/food-quinoa.svg",
        "nutritional_benefits": "Gluten-free seed grain that contains all nine essential amino acids alongside iron and folate.",
        "important_nutrients": ["Complete Protein", "Iron", "Fiber", "Magnesium"],
        "health_benefits": "Elevates salads and grain bowls with high protein and slow-burning carbohydrates.",
    },
    {
        "id": 16,
        "name": "Whole Wheat & Millets",
        "category": "Cereals and grains",
        "image": "images/food-wholewheat.svg",
        "nutritional_benefits": "Traditional staple grains (atta, ragi, jowar) offering insoluble fiber, B-vitamins, and calcium.",
        "important_nutrients": ["Dietary Fiber", "Niacin (B3)", "Calcium (Ragi)", "Complex Carbs"],
        "health_benefits": "Keeps digestive rhythm healthy and provides affordable, hearty daily energy.",
    },
    # Protein-rich foods
    {
        "id": 17,
        "name": "Lentils & Moong Dal",
        "category": "Protein-rich foods",
        "image": "images/food-lentils.svg",
        "nutritional_benefits": "Budget-friendly plant protein powerhouse packed with folate, iron, potassium, and prebiotic fiber.",
        "important_nutrients": ["Plant Protein", "Folate", "Iron", "Soluble Fiber"],
        "health_benefits": "Forms a complete amino-acid profile when paired with rice or roti and supports heart health.",
    },
    {
        "id": 18,
        "name": "Boiled Eggs",
        "category": "Protein-rich foods",
        "image": "images/food-eggs.svg",
        "nutritional_benefits": "Gold-standard complete protein (~6g per egg) plus choline for brain memory and vitamin D.",
        "important_nutrients": ["Complete Protein", "Choline", "Vitamin D", "Vitamin B12"],
        "health_benefits": "Supports neurotransmitter synthesis for memory and keeps morning hunger away.",
    },
    {
        "id": 19,
        "name": "Chickpeas & Sprouts",
        "category": "Protein-rich foods",
        "image": "images/food-chickpeas.svg",
        "nutritional_benefits": "Rich in plant protein, manganese, and resistant starch that feeds beneficial gut flora.",
        "important_nutrients": ["Protein", "Fiber", "Iron", "Zinc"],
        "health_benefits": "Great roasted or sprouted in chaat for an affordable high-protein hostel snack.",
    },
    {
        "id": 20,
        "name": "Tofu & Soy Chunks",
        "category": "Protein-rich foods",
        "image": "images/food-tofu.svg",
        "nutritional_benefits": "Complete plant-based soy protein rich in calcium, isoflavones, and iron with minimal saturated fat.",
        "important_nutrients": ["Complete Protein", "Calcium", "Iron", "Isoflavones"],
        "health_benefits": "Absorbs spices wonderfully in stir-fries and supports lean muscle repair on vegan diets.",
    },
    # Nuts and seeds
    {
        "id": 21,
        "name": "Almonds",
        "category": "Nuts and seeds",
        "image": "images/food-almonds.svg",
        "nutritional_benefits": "Loaded with vitamin E, monounsaturated healthy fats, magnesium, and plant protein.",
        "important_nutrients": ["Vitamin E", "Healthy Fats", "Magnesium", "Fiber"],
        "health_benefits": "A handful (8–10 soaked or roasted almonds) fuels brain stamina and protects cell membranes.",
    },
    {
        "id": 22,
        "name": "Chia Seeds",
        "category": "Nuts and seeds",
        "image": "images/food-chiaseeds.svg",
        "nutritional_benefits": "Tiny seeds rich in plant-based omega-3 fatty acids, calcium, and soluble gel-forming fiber.",
        "important_nutrients": ["Omega-3 ALA", "Fiber", "Calcium", "Magnesium"],
        "health_benefits": "Aids hydration when soaked in water or oats and provides sustained slow-release energy.",
    },
    {
        "id": 23,
        "name": "Walnuts",
        "category": "Nuts and seeds",
        "image": "images/food-walnuts.svg",
        "nutritional_benefits": "One of the richest plant sources of omega-3 fatty acids, copper, and brain-protective polyphenols.",
        "important_nutrients": ["Omega-3 Fatty Acids", "Copper", "Manganese", "Polyphenols"],
        "health_benefits": "Directly supports cognitive performance, focus, and cardiovascular wellness.",
    },
    {
        "id": 24,
        "name": "Pumpkin Seeds",
        "category": "Nuts and seeds",
        "image": "images/food-pumpkinseeds.svg",
        "nutritional_benefits": "Concentrated source of zinc, magnesium, plant iron, and tryptophan.",
        "important_nutrients": ["Zinc", "Magnesium", "Iron", "Healthy Fats"],
        "health_benefits": "Boosts immune function, supports restful sleep quality, and tops salads or oatmeal effortlessly.",
    },
]


FOOD_CATEGORIES = [
    "Fruits",
    "Vegetables",
    "Dairy products",
    "Cereals and grains",
    "Protein-rich foods",
    "Nuts and seeds",
]


SAMPLE_MEAL_SLOTS = {
    "Breakfast": [
        {
            "title": "Oats & Berry Power Bowl",
            "items": "Rolled oats cooked in milk or soy milk, topped with sliced banana, berries, and 1 tbsp chia seeds.",
            "nutrients": "Complex Carbs + Fiber + Omega-3 + Calcium",
        },
        {
            "title": "Vegetable Poha & Sprouts",
            "items": "Flattened rice cooked with peas, carrots, onions, peanuts, a squeeze of lemon, and steamed moong sprouts.",
            "nutrients": "Iron + Vitamin C + Plant Protein",
        },
        {
            "title": "Whole Grain Egg & Avocado Toast",
            "items": "2 boiled or scrambled eggs on whole-wheat toast with tomato slices and a small glass of buttermilk.",
            "nutrients": "Complete Protein + Choline + B-Vitamins",
        },
    ],
    "Lunch": [
        {
            "title": "Balanced Thali Plate",
            "items": "2 whole-wheat rotis, 1 bowl palak paneer or tofu, 1 bowl yellow dal, cucumber-carrot salad, and curd.",
            "nutrients": "Balanced Macros + Iron + Probiotics",
        },
        {
            "title": "Rajma Brown Rice Bowl",
            "items": "Steamed brown rice paired with kidney bean curry, crunchy cabbage kachumber salad, and lemon wedge.",
            "nutrients": "Complete Plant Protein + Fiber + Potassium",
        },
        {
            "title": "Quinoa & Chickpea Harvest Salad",
            "items": "Cooked quinoa tossed with boiled chickpeas, bell peppers, spinach, pumpkin seeds, and olive-lemon dressing.",
            "nutrients": "Folate + Zinc + Healthy Fats + Fiber",
        },
    ],
    "Evening Snack": [
        {
            "title": "Fruit & Nut Study Mix",
            "items": "1 crisp apple or guava paired with 8–10 almonds and 2 walnut halves plus green tea.",
            "nutrients": "Vitamin E + Antioxidants + Sustained Focus",
        },
        {
            "title": "Roasted Chickpea & Makhana Cup",
            "items": "Spiced roasted chickpeas and fox nuts (makhana) with a glass of salted chaas.",
            "nutrients": "Protein + Electrolytes + Low-GI Crunch",
        },
        {
            "title": "Yogurt Parfait Cup",
            "items": "Thick curd/Greek yogurt layered with seasonal fruit chunks and roasted flax or pumpkin seeds.",
            "nutrients": "Probiotics + Calcium + Zinc",
        },
    ],
    "Dinner": [
        {
            "title": "Moong Dal Khichdi & Stir-Fry",
            "items": "Warm moong dal and rice khichdi with broccoli-carrot saute and a small bowl of cucumber raita.",
            "nutrients": "Easy-to-Digest Protein + Fiber + Fluids",
        },
        {
            "title": "Grilled Tofu / Chicken & Millet Plate",
            "items": "Herbed grilled tofu or lean chicken breast with roasted bell peppers, spinach, and 1 jowar/wheat roti.",
            "nutrients": "Lean Protein + Vitamin C + Magnesium",
        },
        {
            "title": "Lentil Soup & Whole-Grain Toast",
            "items": "Hearty tomato-lentil soup with steamed mixed vegetables and toasted multigrain bread.",
            "nutrients": "Plant Protein + Lycopene + B-Vitamins",
        },
    ],
}


def generate_meal_plan(preference="Vegetarian", style="Mess / Cafeteria Smart Picks", goal="Sustained Study Energy"):
    """
    Generate an educational sample daily meal plan based on user preferences.
    Returns a dictionary of 4 balanced meal suggestions plus variety guidance.
    """
    plans = {
        ("Vegetarian", "Sustained Study Energy"): {
            "Breakfast": ("Vegetable Dalia or Oats with Almonds & Banana", "Slow-release whole grains prevent mid-morning lecture fatigue."),
            "Lunch": ("2 Whole-Wheat Rotis, Dal Tadka, Mix-Veg Sabzi, Curd & Salad", "Combines plant protein, gut probiotics, and colorful fiber."),
            "Evening Snack": ("1 Apple with 1 tbsp Peanut Butter & Green Tea", "Balanced carb + healthy fat prevents late-afternoon cravings."),
            "Dinner": ("Moong Dal Khichdi with Roasted Broccoli & Carrot Raita", "Light, comforting, and easy to digest before sleep."),
        },
        ("Vegetarian", "High Protein Campus Fitness"): {
            "Breakfast": ("Besan Chilla (2) stuffed with Paneer & Mint Chutney + Milk", "Strong vegetarian protein start for muscle repair."),
            "Lunch": ("Rajma & Brown Rice Bowl with Steamed Sprouts & Curd", "Complete amino acids plus magnesium and probiotics."),
            "Evening Snack": ("Roasted Chickpeas (Chana) with Pumpkin Seeds & Orange", "Crunchy protein + Vitamin C for iron absorption."),
            "Dinner": ("Palak Paneer or Soya Chunks Curry with 2 Millet Rotis & Salad", "Rich in iron, calcium, and slow-digesting protein."),
        },
        ("Vegetarian", "Light & Refreshing"): {
            "Breakfast": ("2 Idlis with Vegetable Sambar & Fresh Fruit Bowl", "Fermented, low-oil breakfast gentle on the stomach."),
            "Lunch": ("Lemon Brown Rice, Curd Rice or Buttermilk, Stir-fried Beans & Cucumber Salad", "Hydrating, probiotic-rich midday balance."),
            "Evening Snack": ("Watermelon or Berries Bowl with 1 tbsp Chia Seeds", "Hydrating antioxidants and soluble fiber."),
            "Dinner": ("Clear Lentil-Vegetable Soup with 1 Whole-Wheat Toast & Steamed Greens", "Light evening nourishment without heaviness."),
        },
        ("Eggetarian", "Sustained Study Energy"): {
            "Breakfast": ("2 Boiled Eggs, 2 Whole-Wheat Toasts & 1 Banana", "Choline for memory plus steady grain carbohydrates."),
            "Lunch": ("Brown Rice, Yellow Dal, Bhindi/Beans Sabzi & Cucumber Salad", "Fiber-rich plate keeping afternoon drowsiness away."),
            "Evening Snack": ("Curd Bowl with Walnuts & Pomegranate", "Omega-3s and probiotics for afternoon library hours."),
            "Dinner": ("Vegetable Omelette with Spinach & 1–2 Whole-Wheat Rotis", "Light protein-packed evening meal."),
        },
        ("Eggetarian", "High Protein Campus Fitness"): {
            "Breakfast": ("3-Egg White + 1 Whole Egg Scramble with Oats & Berries", "High-bioavailability protein paired with beta-glucan fiber."),
            "Lunch": ("Egg Curry or Grilled Paneer, Quinoa/Brown Rice & Stir-fried Broccoli", "Sustained amino acids and micronutrients."),
            "Evening Snack": ("Boiled Egg Chaat or Sprouts Salad with Lemon", "High-satiety snack after gym or sports."),
            "Dinner": ("Moong Dal Soup, 2 Boiled Eggs & Sauteed Bell Peppers", "Clean recovery meal rich in protein and vitamin C."),
        },
        ("Vegan", "Sustained Study Energy"): {
            "Breakfast": ("Rolled Oats in Fortified Soy Milk with Chia Seeds & Berries", "Plant omega-3s, calcium, and slow-release energy."),
            "Lunch": ("Chickpea & Spinach Curry with Brown Rice & Carrot-Lemon Salad", "Iron boosted by vitamin C from lemon."),
            "Evening Snack": ("Roasted Makhana, Almonds & 1 Guava/Orange", "Crunchy antioxidants and vitamin E."),
            "Dinner": ("Tofu & Bell Pepper Stir-Fry with Quinoa or 2 Whole-Wheat Rotis", "Complete soy protein with colorful phytonutrients."),
        },
        ("Non-Vegetarian", "High Protein Campus Fitness"): {
            "Breakfast": ("2 Boiled Eggs, Whole-Grain Toast & Papaya/Apple", "Balanced protein, fiber, and digestive enzymes."),
            "Lunch": ("Grilled Chicken or Fish Curry, Brown Rice, Dal & Green Salad", "Lean protein paired with complex carbs and greens."),
            "Evening Snack": ("Greek Yogurt or Curd with Pumpkin Seeds & Berries", "Gut health plus zinc and recovery protein."),
            "Dinner": ("Herb-Grilled Chicken or Tofu Bowl with Steamed Broccoli, Carrots & Millet Roti", "Nutrient-dense, light evening recovery plate."),
        },
    }

    # Select best matching plan, falling back gracefully by preference
    chosen = plans.get((preference, goal))
    if not chosen:
        for (pref_key, _), val in plans.items():
            if pref_key == preference:
                chosen = val
                break
    if not chosen:
        chosen = plans[("Vegetarian", "Sustained Study Energy")]

    style_tip_map = {
        "Hostel Quick-Prep": "Quick-Prep Tip: Use an electric kettle, soaked oats/chia, roasted chana, and seasonal whole fruits requiring zero stove cooking.",
        "Mess / Cafeteria Smart Picks": "Cafeteria Tip: Fill half your tray with salad/sabzi first, pick dal + curd for protein, and limit deep-fried sides to occasional treats.",
        "Home-Cooked": "Home-Cooked Tip: Batch-soak lentils overnight, use cold-pressed oils moderately, and keep colorful veggies pre-chopped.",
    }

    return {
        "preference": preference,
        "style": style,
        "goal": goal,
        "style_tip": style_tip_map.get(style, style_tip_map["Mess / Cafeteria Smart Picks"]),
        "meals": [
            {"slot": "Breakfast", "meal": chosen["Breakfast"][0], "why": chosen["Breakfast"][1]},
            {"slot": "Lunch", "meal": chosen["Lunch"][0], "why": chosen["Lunch"][1]},
            {"slot": "Evening Snack", "meal": chosen["Evening Snack"][0], "why": chosen["Evening Snack"][1]},
            {"slot": "Dinner", "meal": chosen["Dinner"][0], "why": chosen["Dinner"][1]},
        ],
    }


# 22 Quiz Questions covering all 6 required quiz topics
QUIZ_SEED_QUESTIONS = [
    (
        "Nutrients",
        "Which macronutrient serves as the brain's primary and preferred source of quick, steady energy?",
        "Dietary Fiber",
        "Carbohydrates",
        "Vitamin C",
        "Minerals",
        "B",
        "Carbohydrates break down into glucose, which is the primary fuel used by the brain and central nervous system.",
    ),
    (
        "Nutrients",
        "What are the building blocks that combine in chains to form dietary proteins?",
        "Fatty acids",
        "Monosaccharides",
        "Amino acids",
        "Electrolytes",
        "C",
        "Proteins are built from 20 different amino acids; 9 are essential and must be obtained from food.",
    ),
    (
        "Nutrients",
        "Which group of vitamins requires dietary fat in a meal for proper absorption in the gut?",
        "Vitamins B1, B2, B6, and C",
        "Vitamins A, D, E, and K",
        "Folate and Niacin only",
        "Vitamin C and Biotin",
        "B",
        "Vitamins A, D, E, and K are fat-soluble, meaning healthy dietary fats help your body absorb them effectively.",
    ),
    (
        "Nutrients",
        "Which type of dietary fiber dissolves in water to form a gel and helps steady blood sugar and cholesterol?",
        "Soluble fiber",
        "Trans fat",
        "Refined starch",
        "Cholesterol",
        "A",
        "Soluble fiber (found in oats, apples, and chia seeds) slows glucose absorption and helps bind excess LDL cholesterol.",
    ),
    (
        "Balanced Diet",
        "According to the balanced plate model, roughly what portion of your plate should consist of vegetables and fruits?",
        "One-tenth",
        "One-quarter",
        "One-half",
        "One-eighth",
        "C",
        "Filling about half your plate with colorful vegetables and fruits ensures high fiber, vitamins, and protective antioxidants.",
    ),
    (
        "Balanced Diet",
        "Why is pairing rice or wheat roti with lentils (dal) or chickpeas nutritionally smart for vegetarians?",
        "It eliminates all carbohydrates",
        "It creates a complementary complete amino acid profile",
        "It removes dietary fiber",
        "It doubles vitamin D levels",
        "B",
        "Grains and legumes complement each other's amino acids, providing all essential amino acids together.",
    ),
    (
        "Balanced Diet",
        "Why is dietary variety emphasized across all food groups rather than eating the same single 'superfood' daily?",
        "No single food supplies every essential vitamin, mineral, and amino acid",
        "Variety increases artificial preservatives",
        "Single foods have zero calories",
        "Variety stops water absorption",
        "A",
        "Different foods provide unique nutrients and phytonutrients; rotating foods prevents hidden micronutrient gaps.",
    ),
    (
        "Balanced Diet",
        "Which breakfast choice gives a college student the steadiest energy through a 3-hour morning lecture?",
        "Sugary pastry and soda",
        "Rolled oats with banana, chia seeds, and milk",
        "Potato chips only",
        "Black coffee with zero food",
        "B",
        "Combining complex carbs, fiber, protein, and healthy fats prevents blood-sugar spikes and mid-morning crashes.",
    ),
    (
        "Vitamins & Minerals",
        "Which vitamin significantly boosts the absorption of plant-based (non-heme) iron from spinach and lentils?",
        "Vitamin K",
        "Vitamin C",
        "Vitamin E",
        "Vitamin B12",
        "B",
        "Vitamin C (such as lemon juice or bell peppers) converts plant iron into a form much easier for the intestine to absorb.",
    ),
    (
        "Vitamins & Minerals",
        "A deficiency of iron in the diet most directly leads to which condition?",
        "Scurvy",
        "Iron-deficiency anemia and fatigue",
        "Night blindness",
        "Rickets",
        "B",
        "Iron is essential for hemoglobin, which carries oxygen in red blood cells; low iron causes tiredness and anemia.",
    ),
    (
        "Vitamins & Minerals",
        "Which mineral works closely with Vitamin D to build and maintain strong bones and teeth?",
        "Sodium",
        "Calcium",
        "Chloride",
        "Sulfur",
        "B",
        "Calcium forms the mineral matrix of bones and teeth, and Vitamin D is required to absorb calcium efficiently.",
    ),
    (
        "Vitamins & Minerals",
        "Which nutrient is abundant in carrots and sweet potatoes and supports healthy night vision?",
        "Beta-carotene (Vitamin A precursor)",
        "Vitamin B12",
        "Omega-3 ALA",
        "Sodium",
        "A",
        "Beta-carotene converts to Vitamin A in the body, which is vital for retinal health and low-light vision.",
    ),
    (
        "Healthy Food",
        "Which fermented dairy food naturally supplies live probiotic bacteria that support gut health?",
        "Butter",
        "Curd / Greek Yogurt",
        "White sugar",
        "Refined vegetable oil",
        "B",
        "Curd and yogurt contain beneficial live cultures (probiotics) alongside protein and calcium.",
    ),
    (
        "Healthy Food",
        "Which nuts and seeds are especially well known for plant-based omega-3 fatty acids that support brain health?",
        "Walnuts and chia seeds",
        "White flour and cornstarch",
        "Candy coated peanuts",
        "Refined salt",
        "A",
        "Walnuts, chia seeds, and flaxseeds provide alpha-linolenic acid (ALA), an essential plant omega-3 fatty acid.",
    ),
    (
        "Healthy Food",
        "Why is brown rice generally preferred over polished white rice for everyday sustained energy?",
        "Brown rice has zero carbohydrates",
        "Brown rice retains its fiber- and vitamin-rich bran and germ layers",
        "White rice has more protein than lentils",
        "Brown rice contains artificial caffeine",
        "B",
        "Whole grains like brown rice keep their outer bran and germ, offering more fiber, magnesium, and B-vitamins.",
    ),
    (
        "Healthy Food",
        "Which vegetable family includes broccoli and cauliflower and is prized for Vitamin C and protective phytonutrients?",
        "Cruciferous vegetables",
        "Artificial sweeteners",
        "Refined cereals",
        "Hydrogenated oils",
        "A",
        "Broccoli, cabbage, and cauliflower belong to the cruciferous family, rich in vitamin C, fiber, and sulforaphane.",
    ),
    (
        "Hydration",
        "Roughly what percentage of an adult human body is composed of water?",
        "About 15%",
        "About 30%",
        "About 60%",
        "About 95%",
        "C",
        "Water accounts for roughly 60% of adult body weight and serves as the medium for blood circulation and cellular reactions.",
    ),
    (
        "Hydration",
        "How does even mild dehydration (1–2% body water loss) affect college students during study hours?",
        "It improves concentration dramatically",
        "It can cause headaches, fatigue, and reduced focus",
        "It doubles muscle mass overnight",
        "It has zero effect on the brain",
        "B",
        "Even mild dehydration impairs short-term memory, alertness, and mood while triggering tiredness or headaches.",
    ),
    (
        "Hydration",
        "Which beverage choice hydrates the body cleanly without adding excess refined sugar or caffeine?",
        "Energy drinks",
        "Sugary cola",
        "Plain water or unsweetened buttermilk (chaas)",
        "Double-espresso shot only",
        "C",
        "Plain water, coconut water, and buttermilk replenish fluids cleanly without blood-sugar spikes.",
    ),
    (
        "Food Habits",
        "Which study-snack habit best prevents late-night energy crashes during exam preparation?",
        "Eating roasted nuts, fruit, or makhana with water",
        "Drinking three sugary energy drinks",
        "Skipping meals all day then eating deep-fried snacks at midnight",
        "Eating only candy bars",
        "A",
        "Whole snacks combine fiber, healthy fats, and micronutrients for steady alertness without a sugar crash.",
    ),
    (
        "Food Habits",
        "Why is eating slowly and mindfully without scrolling screens helpful for healthy digestion?",
        "It decreases saliva production",
        "It improves chewing and gives fullness signals time to reach the brain",
        "It destroys all vitamins in food",
        "It prevents water absorption",
        "B",
        "Chewing thoroughly starts enzyme digestion in the mouth and allows satiety hormones (~15–20 minutes) to register fullness.",
    ),
    (
        "Food Habits",
        "What is the best approach when choosing nutrition advice you see on social media?",
        "Follow extreme crash diets immediately",
        "Eliminate entire food groups without reason",
        "Rely on balanced, evidence-based habits and consult qualified professionals for medical needs",
        "Replace all meals with supplements",
        "C",
        "Sustainable health comes from balanced whole-food habits; personalized medical diets should always be guided by professionals.",
    ),
]
