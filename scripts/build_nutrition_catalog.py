"""
Comprehensive Nutrition & Food Catalog Builder for NutriAware.

Imports verified food composition records (no fabricated values) from:
1. IFCT 2017 (Indian Food Composition Tables, ICMR-NIN)
2. USDA FoodData Central SR Legacy & Survey (FNDDS) bulk JSON datasets

Populates `data/nutrition_catalog.db` with:
- 6 Nutrient Categories & 59 Nutrients (Energy kcal + 58 nutrients incl. Starch,
  Trans fat, Cholesterol, Lutein, Zeaxanthin, Polyphenols, Phytosterols, etc.)
- 24 Food Categories (Fruits, Vegetables, Leafy/Root vegetables, Millets, Sprouts,
  South/North Indian & Traditional Indian foods, International foods, etc.)
- 5,000+ verified raw & cooked foods
- Serving sizes (g, kg, ml, l, cup, tbsp, tsp, piece, serving)
- Personalized reference targets (with safe upper intake limits)
"""

import csv
import io
import json
import os
import re
import sqlite3
import urllib.request
import zipfile

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
CATALOG_DB_PATH = os.path.join(BASE_DIR, "data", "nutrition_catalog.db")
CACHE_DIR = os.path.join(BASE_DIR, ".cache_datasets")

IFCT_URL = "https://cdn.jsdelivr.net/npm/@ifct2017/compositions/index.csv"
USDA_SR_LEGACY_ZIP = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_json_2018-04.zip"

NUTRIENT_CATEGORIES = [
    ("Energy", "energy", 1, "Total metabolizable food energy measured in kilocalories (kcal)."),
    ("Macronutrients", "macronutrients", 2, "Proteins, carbohydrates, starch, sugars, dietary fibre, and lipid classes."),
    ("Vitamins", "vitamins", 3, "Essential water-soluble and fat-soluble micronutrients."),
    ("Minerals", "minerals", 4, "Essential macrominerals and trace elements."),
    ("Essential Amino Acids", "essential-amino-acids", 5, "Nine indispensable amino acids obtained from dietary protein."),
    ("Other Nutritional Components", "other-components", 6, "Water, choline, carotenoids, and bioactive phytonutrients."),
]

# (slug, category_slug, name, unit, rda_default, upper_limit, role_summary, display_order)
NUTRIENTS_SPEC = [
    ("energy-kcal", "energy", "Energy", "kcal", 2000.0, None, "Fuel for basal metabolism, brain activity, and physical movement.", 1),
    # Macronutrients (13)
    ("protein", "macronutrients", "Protein", "g", 55.0, None, "Builds and repairs muscles, enzymes, hormones, and immune antibodies.", 2),
    ("carbohydrates", "macronutrients", "Carbohydrates", "g", 275.0, None, "Primary glucose fuel for brain concentration and muscle work.", 3),
    ("total-fat", "macronutrients", "Total fat", "g", 65.0, None, "Concentrated energy source aiding fat-soluble vitamin absorption and cell structure.", 4),
    ("dietary-fibre", "macronutrients", "Dietary fibre", "g", 30.0, None, "Supports healthy digestion, gut microbiome, and steady blood glucose.", 5),
    ("total-sugar", "macronutrients", "Total sugar", "g", 50.0, 50.0, "Simple mono- and disaccharides; keep added sugars moderate.", 6),
    ("starch", "macronutrients", "Starch", "g", 180.0, None, "Complex plant polysaccharide providing sustained glucose release.", 7),
    ("saturated-fat", "macronutrients", "Saturated fat", "g", 20.0, 22.0, "Solid dietary fats; moderation supports healthy LDL cholesterol.", 8),
    ("unsaturated-fat", "macronutrients", "Unsaturated fat", "g", 40.0, None, "Combined monounsaturated and polyunsaturated heart-healthy lipids.", 9),
    ("monounsaturated-fat", "macronutrients", "Monounsaturated fat", "g", 22.0, None, "Heart-healthy unsaturated lipids found in nuts, seeds, and olive/mustard oil.", 10),
    ("polyunsaturated-fat", "macronutrients", "Polyunsaturated fat", "g", 18.0, None, "Essential fatty acids required for cell membranes and inflammation balance.", 10),
    ("omega-3", "macronutrients", "Omega-3 fatty acids", "g", 1.6, None, "Anti-inflammatory ALA, EPA, and DHA supporting brain and heart health.", 11),
    ("omega-6", "macronutrients", "Omega-6 fatty acids", "g", 14.0, None, "Essential linoleic and arachidonic fatty acids for skin and cell signaling.", 12),
    ("trans-fat", "macronutrients", "Trans fat", "g", 0.0, 2.0, "Hydrogenated/ruminant fats; keep as low as possible.", 13),
    ("cholesterol", "macronutrients", "Cholesterol", "mg", 300.0, 300.0, "Lipid sterol present in animal foods; used for cell membranes and hormones.", 14),
    # Vitamins (13)
    ("vitamin-a", "vitamins", "Vitamin A", "mcg", 800.0, 3000.0, "Supports night vision, epithelial barriers, and immune defense.", 15),
    ("vitamin-b1", "vitamins", "Vitamin B1 – Thiamine", "mg", 1.2, None, "Coenzyme converting carbohydrates into usable cellular ATP.", 16),
    ("vitamin-b2", "vitamins", "Vitamin B2 – Riboflavin", "mg", 1.3, None, "Drives mitochondrial redox reactions and skin/eye health.", 17),
    ("vitamin-b3", "vitamins", "Vitamin B3 – Niacin", "mg", 16.0, 35.0, "Precursor to NAD/NADP for energy metabolism and DNA repair.", 18),
    ("vitamin-b5", "vitamins", "Vitamin B5 – Pantothenic acid", "mg", 5.0, None, "Required for Coenzyme A synthesis and fatty acid oxidation.", 19),
    ("vitamin-b6", "vitamins", "Vitamin B6 – Pyridoxine", "mg", 1.5, 100.0, "Essential for amino acid metabolism and neurotransmitter synthesis.", 20),
    ("vitamin-b7", "vitamins", "Vitamin B7 – Biotin", "mcg", 30.0, None, "Cofactor for carboxylase enzymes in glucose and fat metabolism.", 21),
    ("vitamin-b9", "vitamins", "Vitamin B9 – Folate", "mcg", 400.0, 1000.0, "Vital for DNA synthesis, cell division, and red blood cell formation.", 22),
    ("vitamin-b12", "vitamins", "Vitamin B12 – Cobalamin", "mcg", 2.4, None, "Maintains nerve myelin sheaths and prevents megaloblastic anemia.", 23),
    ("vitamin-c", "vitamins", "Vitamin C", "mg", 80.0, 2000.0, "Water-soluble antioxidant boosting collagen synthesis and iron absorption.", 24),
    ("vitamin-d", "vitamins", "Vitamin D", "mcg", 15.0, 100.0, "Regulates calcium absorption, bone density, and immune modulation.", 25),
    ("vitamin-e", "vitamins", "Vitamin E", "mg", 15.0, 1000.0, "Fat-soluble antioxidant protecting cell membranes from oxidative stress.", 26),
    ("vitamin-k", "vitamins", "Vitamin K", "mcg", 90.0, None, "Activates blood-clotting proteins and bone-mineralizing osteocalcin.", 27),
    # Minerals (15)
    ("calcium", "minerals", "Calcium", "mg", 1000.0, 2500.0, "Builds bone/tooth mineral matrix and enables muscle contraction.", 28),
    ("iron", "minerals", "Iron", "mg", 17.0, 45.0, "Core component of hemoglobin and myoglobin for oxygen transport.", 29),
    ("magnesium", "minerals", "Magnesium", "mg", 380.0, None, "Cofactor in 300+ enzymes regulating nerve signals, sleep, and ATP.", 30),
    ("potassium", "minerals", "Potassium", "mg", 3400.0, None, "Primary intracellular electrolyte balancing fluids and blood pressure.", 31),
    ("sodium", "minerals", "Sodium", "mg", 1500.0, 2300.0, "Regulates extracellular fluid volume and nerve impulses; limit excess.", 32),
    ("zinc", "minerals", "Zinc", "mg", 11.0, 40.0, "Supports immune cell function, wound healing, and taste perception.", 33),
    ("phosphorus", "minerals", "Phosphorus", "mg", 700.0, 4000.0, "Forms ATP energy currency, DNA backbone, and bone mineral.", 34),
    ("copper", "minerals", "Copper", "mg", 0.9, 10.0, "Aids iron mobilization, connective tissue cross-linking, and energy.", 35),
    ("manganese", "minerals", "Manganese", "mg", 2.3, 11.0, "Cofactor for mitochondrial superoxide dismutase antioxidant defense.", 36),
    ("selenium", "minerals", "Selenium", "mcg", 55.0, 400.0, "Essential for thyroid hormone activation and glutathione peroxidase.", 37),
    ("iodine", "minerals", "Iodine", "mcg", 150.0, 1100.0, "Required for T3/T4 thyroid hormones regulating metabolic rate.", 38),
    ("chromium", "minerals", "Chromium", "mcg", 35.0, None, "Trace element supporting normal insulin-mediated glucose uptake.", 39),
    ("molybdenum", "minerals", "Molybdenum", "mcg", 45.0, 2000.0, "Cofactor for sulfite oxidase and purine catabolism enzymes.", 40),
    ("chloride", "minerals", "Chloride", "mg", 2300.0, 3600.0, "Maintains electrolyte neutrality and gastric hydrochloric acid.", 41),
    ("fluoride", "minerals", "Fluoride", "mg", 3.5, 10.0, "Strengthens dental enamel against acid demineralization.", 42),
    # Essential Amino Acids (9)
    ("histidine", "essential-amino-acids", "Histidine", "g", 0.7, None, "Precursor for histamine and tissue growth/repair.", 43),
    ("isoleucine", "essential-amino-acids", "Isoleucine", "g", 1.4, None, "Branched-chain amino acid supporting muscle glucose uptake.", 44),
    ("leucine", "essential-amino-acids", "Leucine", "g", 2.7, None, "Primary BCAA trigger for muscle protein synthesis.", 45),
    ("lysine", "essential-amino-acids", "Lysine", "g", 2.1, None, "Supports collagen formation and calcium absorption.", 46),
    ("methionine", "essential-amino-acids", "Methionine", "g", 1.0, None, "Sulfur amino acid donating methyl groups for cellular metabolism.", 47),
    ("phenylalanine", "essential-amino-acids", "Phenylalanine", "g", 1.75, None, "Precursor for tyrosine, dopamine, and norepinephrine.", 48),
    ("threonine", "essential-amino-acids", "Threonine", "g", 1.05, None, "Maintains gut mucin barrier, elastin, and immune proteins.", 49),
    ("tryptophan", "essential-amino-acids", "Tryptophan", "g", 0.28, None, "Precursor for serotonin (mood/sleep) and endogenous niacin.", 50),
    ("valine", "essential-amino-acids", "Valine", "g", 1.82, None, "BCAA supporting muscle coordination and nitrogen balance.", 51),
    # Other Nutritional Components & Bioactives (8)
    ("water", "other-components", "Water", "g", 2500.0, None, "Moisture content contributing to hydration and thermoregulation.", 52),
    ("choline", "other-components", "Choline", "mg", 450.0, 3500.0, "Builds acetylcholine neurotransmitter and cell membrane phospholipids.", 53),
    ("beta-carotene", "other-components", "Beta-carotene", "mcg", 3000.0, None, "Provitamin A carotenoid pigment with antioxidant properties.", 54),
    ("lycopene", "other-components", "Lycopene", "mcg", 5000.0, None, "Red carotenoid phytonutrient abundant in tomatoes and watermelon.", 55),
    ("lutein", "other-components", "Lutein", "mcg", 6000.0, None, "Macular carotenoid filtering blue light and protecting eye retina.", 56),
    ("zeaxanthin", "other-components", "Zeaxanthin", "mcg", 2000.0, None, "Retinal carotenoid working alongside lutein for visual acuity.", 57),
    ("polyphenols", "other-components", "Polyphenols & Antioxidants", "mg", 500.0, None, "Plant phenolic bioactives supporting vascular and cellular health.", 58),
    ("phytosterols", "other-components", "Phytosterols", "mg", 300.0, None, "Plant sterols that help reduce intestinal cholesterol absorption.", 59),
]

FOOD_CATEGORIES = [
    ("Fruits", "fruits", 1),
    ("Vegetables", "vegetables", 2),
    ("Leafy vegetables", "leafy-vegetables", 3),
    ("Root vegetables", "root-vegetables", 4),
    ("Nuts and seeds", "nuts-and-seeds", 5),
    ("Dry fruits", "dry-fruits", 6),
    ("Pulses and legumes", "pulses-and-legumes", 7),
    ("Cereals and grains", "grains-and-cereals", 8),
    ("Millets", "millets", 9),
    ("Sprouts", "sprouts", 10),
    ("Dairy products", "dairy-products", 11),
    ("Eggs", "eggs", 12),
    ("Meat", "meat", 13),
    ("Poultry", "poultry", 14),
    ("Fish", "fish", 15),
    ("Seafood", "seafood", 16),
    ("Oils and fats", "oils-and-fats", 17),
    ("Herbs and spices", "herbs-and-spices", 18),
    ("Beverages", "beverages", 19),
    ("Mushrooms", "mushrooms", 20),
    ("Traditional Indian foods", "traditional-indian-foods", 21),
    ("South Indian foods", "south-indian-foods", 22),
    ("North Indian foods", "north-indian-foods", 23),
    ("International foods", "international-foods", 24),
]


def parse_float(val):
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"na", "n/a", "null", "none", "tr", "trace", "-"}:
        return None
    try:
        num = float(s)
        return num if num >= 0 else None
    except ValueError:
        return None


def normalize_name(name):
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def detect_prep_state(name):
    low = name.lower()
    if any(w in low for w in ("cooked", "boiled", "steamed", "roasted", "baked", "fried", "grilled", "stewed", "braised", "sauteed", "toasted", "curry", "sambar", "rasam", "idli", "dosa", "chapati", "roti", "dal", "khichdi", "biryani", "paratha", "poha", "upma", "paneer", "curd")):
        return "cooked"
    return "raw"


def classify_diet(cat_slug, name):
    low = name.lower()
    if cat_slug in ("meat", "poultry", "fish", "seafood"):
        return "Non-Vegetarian"
    if any(w in low for w in ("chicken", "beef", "pork", "lamb", "mutton", "goat", "turkey", "duck", "fish", "salmon", "tuna", "shrimp", "prawn", "crab", "lobster", "oyster", "clam", "meat", "bacon", "ham", "sausage", "mackerel", "sardine", "anchovy", "roe", "liver", "veal", "venison", "bison")):
        return "Non-Vegetarian"
    if cat_slug == "eggs" or any(w in low for w in ("egg,", "eggs", "egg white", "egg yolk", "omelet")):
        return "Eggetarian"
    if cat_slug == "dairy-products" or any(w in low for w in ("milk", "cheese", "paneer", "curd", "yogurt", "yoghurt", "butter", "ghee", "cream", "whey", "buttermilk", "lassi", "kheer", "raita", "ice cream", "honey", "kefir")):
        if any(p in low for p in ("soy milk", "almond milk", "coconut milk", "oat milk", "rice milk", "peanut butter", "almond butter", "cocoa butter")):
            return "Vegan"
        return "Vegetarian"
    return "Vegan"


def map_ifct_category(grup, name):
    g = (grup or "").lower()
    n = name.lower()
    if any(m in n for m in ("ragi", "finger millet", "jowar", "sorghum", "bajra", "pearl millet", "foxtail", "kodo", "barnyard", "little millet", "proso")):
        return "millets"
    if "sprout" in n:
        return "sprouts"
    if "mushroom" in g or "mushroom" in n:
        return "mushrooms"
    if "cereal" in g:
        return "grains-and-cereals"
    if "grain legumes" in g or "pulse" in g:
        return "pulses-and-legumes"
    if "green leafy" in g:
        return "leafy-vegetables"
    if "roots and tubers" in g:
        return "root-vegetables"
    if "other vegetables" in g:
        return "vegetables"
    if "fruit" in g:
        if any(d in n for d in ("raisin", "dates", "fig, dry", "dried", "apricot, dry")):
            return "dry-fruits"
        return "fruits"
    if "nuts and oil seeds" in g:
        return "nuts-and-seeds"
    if "milk" in g:
        return "dairy-products"
    if "egg" in g:
        return "eggs"
    if "poultry" in g:
        return "poultry"
    if "animal meat" in g:
        return "meat"
    if "marine fish" in g or "freshwater fish" in g:
        return "fish"
    if "shellfish" in g or "mollusc" in g or "crustacean" in g:
        return "seafood"
    if "edible oils" in g or "fats" in g:
        return "oils-and-fats"
    if "condiment" in g or "spice" in g:
        return "herbs-and-spices"
    if "beverage" in g:
        return "beverages"
    return "traditional-indian-foods"


def map_usda_category(cat_name, desc):
    c = (cat_name or "").lower()
    d = desc.lower()
    if any(s in d for s in ("idli", "dosa", "sambar", "rasam", "upma", "pongal", "vada")):
        return "south-indian-foods"
    if any(n in d for n in ("chapati", "roti", "naan", "paratha", "paneer", "rajma", "dal ", "biryani", "poha", "raita", "khichdi")):
        return "north-indian-foods"
    if "sprout" in d:
        return "sprouts"
    if "mushroom" in d:
        return "mushrooms"
    if "millet" in d or "sorghum" in d:
        return "millets"
    if "fruit" in c:
        if any(dr in d for dr in ("raisin", "dried", "prune", "date,")):
            return "dry-fruits"
        return "fruits"
    if "vegetable" in c:
        if any(lf in d for lf in ("spinach", "kale", "lettuce", "chard", "collard", "mustard greens", "fenugreek", "amaranth leaves", "arugula", "cabbage")):
            return "leafy-vegetables"
        if any(rt in d for rt in ("carrot", "potato", "beet", "radish", "turnip", "sweet potato", "yam", "cassava", "onion", "garlic", "ginger")):
            return "root-vegetables"
        return "vegetables"
    if "nut" in c or "seed" in c:
        return "nuts-and-seeds"
    if "legume" in c:
        return "pulses-and-legumes"
    if "cereal" in c or "grain" in c or "pasta" in c:
        return "grains-and-cereals"
    if "dairy" in c or "egg" in c:
        if "egg" in d and "milk" not in d and "cheese" not in d and "noodle" not in d:
            return "eggs"
        return "dairy-products"
    if "poultry" in c:
        return "poultry"
    if "beef" in c or "pork" in c or "lamb" in c or "sausage" in c:
        return "meat"
    if "finfish" in c or "fish" in c or "shellfish" in c:
        if any(sf in d for sf in ("shrimp", "crab", "lobster", "oyster", "clam", "mussel", "scallop", "squid")):
            return "seafood"
        return "fish"
    if "fats and oils" in c:
        return "oils-and-fats"
    if "spice" in c or "herb" in c:
        return "herbs-and-spices"
    if "beverage" in c:
        return "beverages"
    return "international-foods"


def default_servings_for_food(cat_slug, name):
    low = name.lower()
    is_liquid = cat_slug in ("beverages", "oils-and-fats") or any(w in low for w in ("milk", "buttermilk", "lassi", "juice", "tea", "coffee", "soup", "oil", "water", "rasam", "sambar"))
    cup_g = 240.0 if is_liquid else (30.0 if cat_slug in ("leafy-vegetables", "nuts-and-seeds", "herbs-and-spices") else (180.0 if cat_slug in ("grains-and-cereals", "millets", "pulses-and-legumes", "south-indian-foods", "north-indian-foods", "traditional-indian-foods") else 150.0))
    tbsp_g = round(cup_g / 16.0, 1)
    tsp_g = round(cup_g / 48.0, 1)

    piece_g = 50.0 if cat_slug == "eggs" else (130.0 if cat_slug == "fruits" else (45.0 if any(w in low for w in ("chapati", "roti", "idli", "dosa", "paratha", "bread")) else 100.0))

    return [
        ("g", "100 g", 100.0),
        ("kg", "1 kg (1000 g)", 1000.0),
        ("ml", "100 ml", 100.0),
        ("l", "1 litre (1000 ml)", 1000.0),
        ("cup", f"1 cup ({round(cup_g)} g)", cup_g),
        ("tbsp", f"1 tbsp ({tbsp_g} g)", tbsp_g),
        ("tsp", f"1 tsp ({tsp_g} g)", tsp_g),
        ("piece", f"1 piece ({round(piece_g)} g)", piece_g),
        ("serving", "1 standard serving (100 g)", 100.0),
    ]


def create_schema(conn):
    conn.executescript(
        """
        PRAGMA foreign_keys = ON;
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
        """
    )


def seed_metadata(conn):
    conn.executemany(
        "INSERT OR IGNORE INTO data_sources (name, short_code, url, license_note) VALUES (?, ?, ?, ?)",
        [
            ("Indian Food Composition Tables 2017 (ICMR-NIN)", "IFCT2017", "https://ifct2017.com", "ICMR-NIN IFCT 2017 open educational composition dataset."),
            ("USDA FoodData Central (SR Legacy)", "USDA_SR", "https://fdc.nal.usda.gov", "Public domain (CC0 1.0) USDA FoodData Central SR Legacy."),
        ],
    )
    conn.executemany(
        "INSERT OR IGNORE INTO nutrient_categories (name, slug, display_order, description) VALUES (?, ?, ?, ?)",
        NUTRIENT_CATEGORIES,
    )
    ncat_map = {r[1]: r[0] for r in conn.execute("SELECT id, slug FROM nutrient_categories").fetchall()}

    for slug, cat_slug, name, unit, rda, ul, role, order in NUTRIENTS_SPEC:
        conn.execute(
            """
            INSERT OR IGNORE INTO nutrients (category_id, name, slug, unit, rda_default, upper_limit, role_summary, display_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (ncat_map[cat_slug], name, slug, unit, rda, ul, role, order),
        )

    conn.executemany(
        "INSERT OR IGNORE INTO food_categories (name, slug, display_order) VALUES (?, ?, ?)",
        FOOD_CATEGORIES,
    )

    nut_map = {r[1]: (r[0], r[2], r[3], r[4]) for r in conn.execute("SELECT id, slug, unit, rda_default, upper_limit FROM nutrients").fetchall()}
    profiles = [
        ("18-30", "male", "sedentary", 2100.0, 54.0, 17.0, 1000.0, 1.4, 80.0),
        ("18-30", "male", "moderate", 2500.0, 60.0, 19.0, 1000.0, 1.6, 80.0),
        ("18-30", "male", "active", 2900.0, 68.0, 19.0, 1000.0, 1.8, 90.0),
        ("18-30", "female", "sedentary", 1750.0, 46.0, 21.0, 1000.0, 1.2, 65.0),
        ("18-30", "female", "moderate", 2050.0, 50.0, 21.0, 1000.0, 1.4, 75.0),
        ("18-30", "female", "active", 2400.0, 56.0, 21.0, 1000.0, 1.6, 80.0),
        ("31-50", "male", "moderate", 2400.0, 58.0, 19.0, 1000.0, 1.5, 80.0),
        ("31-50", "female", "moderate", 1950.0, 48.0, 21.0, 1000.0, 1.4, 75.0),
    ]
    for age_g, sex, act, kcal, prot, iron, ca, b1, vitc in profiles:
        overrides = {
            "energy-kcal": kcal,
            "protein": prot,
            "carbohydrates": round((kcal * 0.55) / 4.0, 1),
            "total-fat": round((kcal * 0.25) / 9.0, 1),
            "dietary-fibre": round((kcal / 1000.0) * 14.0, 1),
            "saturated-fat": round((kcal * 0.09) / 9.0, 1),
            "iron": iron,
            "calcium": ca,
            "vitamin-b1": b1,
            "vitamin-c": vitc,
            "water": 2700.0 if sex == "male" else 2200.0,
        }
        for slug, (nid, unit, default_rda, ul) in nut_map.items():
            if default_rda is None:
                continue
            conn.execute(
                """
                INSERT INTO nutritional_reference_targets
                (nutrient_id, age_group, sex, activity_level, target_amount, unit, upper_limit, standard_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (nid, age_g, sex, act, overrides.get(slug, default_rda), unit, ul, "ICMR-NIN / USDA DRI Reference"),
            )


def import_ifct2017(conn, fcat_map, nut_map, source_id, seen_keys):
    raw_csv = urllib.request.urlopen(IFCT_URL, timeout=30).read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(raw_csv))
    col_lookup = {h.split("; ")[-1].strip(): h for h in reader.fieldnames if "; " in h}

    ifct_mapping = [
        ("enerc", "energy-kcal", 1.0 / 4.184),
        ("protcnt", "protein", 1.0),
        ("choavldf", "carbohydrates", 1.0),
        ("fatce", "total-fat", 1.0),
        ("fibtg", "dietary-fibre", 1.0),
        ("fsugar", "total-sugar", 1.0),
        ("starch", "starch", 1.0),
        ("fasat", "saturated-fat", 1.0),
        ("fauns", "unsaturated-fat", 1.0),
        ("fams", "monounsaturated-fat", 1.0),
        ("fapu", "polyunsaturated-fat", 1.0),
        ("facn3", "omega-3", 1.0),
        ("facn6", "omega-6", 1.0),
        ("fatrn", "trans-fat", 1.0),
        ("cholc", "cholesterol", 1000.0),
        ("vita", "vitamin-a", 1_000_000.0),
        ("thia", "vitamin-b1", 1000.0),
        ("ribf", "vitamin-b2", 1000.0),
        ("nia", "vitamin-b3", 1000.0),
        ("pantac", "vitamin-b5", 1000.0),
        ("vitb6c", "vitamin-b6", 1000.0),
        ("biot", "vitamin-b7", 1_000_000.0),
        ("folsum", "vitamin-b9", 1_000_000.0),
        ("vitc", "vitamin-c", 1000.0),
        ("vitd", "vitamin-d", 1_000_000.0),
        ("vite", "vitamin-e", 1000.0),
        ("vitk1", "vitamin-k", 1_000_000.0),
        ("ca", "calcium", 1000.0),
        ("fe", "iron", 1000.0),
        ("mg", "magnesium", 1000.0),
        ("k", "potassium", 1000.0),
        ("na", "sodium", 1000.0),
        ("zn", "zinc", 1000.0),
        ("p", "phosphorus", 1000.0),
        ("cu", "copper", 1000.0),
        ("mn", "manganese", 1000.0),
        ("se", "selenium", 1_000_000.0),
        ("cr", "chromium", 1_000_000.0),
        ("mo", "molybdenum", 1_000_000.0),
        ("his", "histidine", 1.0),
        ("ile", "isoleucine", 1.0),
        ("leu", "leucine", 1.0),
        ("lys", "lysine", 1.0),
        ("met", "methionine", 1.0),
        ("phe", "phenylalanine", 1.0),
        ("thr", "threonine", 1.0),
        ("trp", "tryptophan", 1.0),
        ("val", "valine", 1.0),
        ("water", "water", 1.0),
        ("cartb", "beta-carotene", 1_000_000.0),
        ("lycpn", "lycopene", 1_000_000.0),
        ("lutn", "lutein", 1_000_000.0),
        ("zea", "zeaxanthin", 1_000_000.0),
        ("polyph", "polyphenols", 1000.0),
        ("phystr", "phytosterols", 1000.0),
    ]
    mapped_slugs = {m[1] for m in ifct_mapping}

    inserted = 0
    for row in reader:
        code = (row.get(col_lookup.get("code", ""), "") or "").strip()
        name = (row.get(col_lookup.get("name", ""), "") or "").strip()
        grup = (row.get(col_lookup.get("grup", ""), "") or "").strip()
        if not code or not name:
            continue

        prep = detect_prep_state(name)
        norm = normalize_name(name)
        if (norm, prep) in seen_keys:
            continue
        seen_keys.add((norm, prep))

        cat_slug = map_ifct_category(grup, name)
        diet = classify_diet(cat_slug, name)
        cur = conn.execute(
            """
            INSERT INTO foods (external_code, name, normalized_name, category_id, source_id, diet_type, preparation_state, is_indian, default_serving_g)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, 100.0)
            """,
            (code, name, norm, fcat_map[cat_slug], source_id, diet, prep),
        )
        food_id = cur.lastrowid

        fn_rows = []
        for ifct_code, nut_slug, scale in ifct_mapping:
            hdr = col_lookup.get(ifct_code)
            raw_val = parse_float(row.get(hdr)) if hdr else None
            nid, unit = nut_map[nut_slug]
            val = round(raw_val * scale, 4) if raw_val is not None else None
            if val is not None:
                fn_rows.append((food_id, nid, val, unit, source_id))
            else:
                fn_rows.append((food_id, nid, None, unit, source_id))

        for slug, (nid, unit) in nut_map.items():
            if slug not in mapped_slugs:
                fn_rows.append((food_id, nid, None, unit, source_id))

        conn.executemany(
            "INSERT INTO food_nutrients (food_id, nutrient_id, amount_per_100g, unit, source_id) VALUES (?, ?, ?, ?, ?)",
            fn_rows,
        )
        conn.executemany(
            "INSERT INTO serving_sizes (food_id, unit_type, label, grams_equivalent) VALUES (?, ?, ?, ?)",
            [(food_id, u, l, g) for u, l, g in default_servings_for_food(cat_slug, name)],
        )
        inserted += 1
    return inserted


USDA_NUMBER_MAP = {
    "208": ("energy-kcal", 1.0),
    "203": ("protein", 1.0),
    "205": ("carbohydrates", 1.0),
    "204": ("total-fat", 1.0),
    "291": ("dietary-fibre", 1.0),
    "269": ("total-sugar", 1.0),
    "209": ("starch", 1.0),
    "606": ("saturated-fat", 1.0),
    "645": ("monounsaturated-fat", 1.0),
    "646": ("polyunsaturated-fat", 1.0),
    "605": ("trans-fat", 1.0),
    "601": ("cholesterol", 1.0),
    "320": ("vitamin-a", 1.0),
    "404": ("vitamin-b1", 1.0),
    "405": ("vitamin-b2", 1.0),
    "406": ("vitamin-b3", 1.0),
    "410": ("vitamin-b5", 1.0),
    "415": ("vitamin-b6", 1.0),
    "417": ("vitamin-b9", 1.0),
    "418": ("vitamin-b12", 1.0),
    "401": ("vitamin-c", 1.0),
    "328": ("vitamin-d", 1.0),
    "323": ("vitamin-e", 1.0),
    "430": ("vitamin-k", 1.0),
    "301": ("calcium", 1.0),
    "303": ("iron", 1.0),
    "304": ("magnesium", 1.0),
    "306": ("potassium", 1.0),
    "307": ("sodium", 1.0),
    "309": ("zinc", 1.0),
    "305": ("phosphorus", 1.0),
    "312": ("copper", 1.0),
    "315": ("manganese", 1.0),
    "317": ("selenium", 1.0),
    "313": ("fluoride", 0.001),
    "512": ("histidine", 1.0),
    "503": ("isoleucine", 1.0),
    "504": ("leucine", 1.0),
    "505": ("lysine", 1.0),
    "506": ("methionine", 1.0),
    "508": ("phenylalanine", 1.0),
    "502": ("threonine", 1.0),
    "501": ("tryptophan", 1.0),
    "510": ("valine", 1.0),
    "255": ("water", 1.0),
    "421": ("choline", 1.0),
    "321": ("beta-carotene", 1.0),
    "337": ("lycopene", 1.0),
    "338": ("lutein", 1.0),
    "636": ("phytosterols", 1.0),
}
OMEGA3_NUMS = {"851", "629", "621", "631"}
OMEGA6_NUMS = {"618", "620", "675"}


def import_usda_sr_legacy_bulk(conn, fcat_map, nut_map, source_id, seen_keys):
    os.makedirs(CACHE_DIR, exist_ok=True)
    zip_path = os.path.join(CACHE_DIR, "sr_legacy.zip")
    if not os.path.exists(zip_path):
        print("    Downloading USDA SR Legacy bulk JSON (~18 MB)...")
        req = urllib.request.Request(USDA_SR_LEGACY_ZIP, headers={"User-Agent": "NutriAware-CatalogBuilder/2.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(zip_path, "wb") as out:
            out.write(resp.read())

    with zipfile.ZipFile(zip_path, "r") as zf:
        json_name = next(n for n in zf.namelist() if n.endswith(".json"))
        with zf.open(json_name) as jf:
            payload = json.load(jf)

    foods = payload.get("SRLegacyFoods") or payload.get("FoundationFoods") or []
    inserted = 0
    for item in foods:
        fdc_id = str(item.get("fdcId", ""))
        desc = (item.get("description") or "").strip()
        if not fdc_id or not desc:
            continue

        prep = detect_prep_state(desc)
        norm = normalize_name(desc)
        if (norm, prep) in seen_keys:
            continue

        cat_obj = item.get("foodCategory") or {}
        cat_name = cat_obj.get("description", "") if isinstance(cat_obj, dict) else str(cat_obj)
        cat_slug = map_usda_category(cat_name, desc)
        diet = classify_diet(cat_slug, desc)

        nut_vals = {}
        o3_sum, o3_found = 0.0, False
        o6_sum, o6_found = 0.0, False

        for fn in item.get("foodNutrients", []):
            n_obj = fn.get("nutrient") or {}
            num = str(n_obj.get("number") or fn.get("number") or "")
            amt = parse_float(fn.get("amount"))
            if amt is None:
                continue
            if num in USDA_NUMBER_MAP:
                slug, scale = USDA_NUMBER_MAP[num]
                nut_vals[slug] = round(amt * scale, 4)
            elif num in OMEGA3_NUMS:
                o3_sum += amt
                o3_found = True
            elif num in OMEGA6_NUMS:
                o6_sum += amt
                o6_found = True

        if o3_found:
            nut_vals["omega-3"] = round(o3_sum, 4)
        if o6_found:
            nut_vals["omega-6"] = round(o6_sum, 4)
        if "monounsaturated-fat" in nut_vals or "polyunsaturated-fat" in nut_vals:
            nut_vals["unsaturated-fat"] = round(
                nut_vals.get("monounsaturated-fat", 0.0) + nut_vals.get("polyunsaturated-fat", 0.0), 4
            )

        if "energy-kcal" not in nut_vals and "protein" not in nut_vals:
            continue

        seen_keys.add((norm, prep))
        is_ind = 1 if cat_slug in ("south-indian-foods", "north-indian-foods", "traditional-indian-foods") else 0

        cur = conn.execute(
            """
            INSERT INTO foods (external_code, name, normalized_name, category_id, source_id, diet_type, preparation_state, is_indian, default_serving_g)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 100.0)
            """,
            (fdc_id, desc, norm, fcat_map[cat_slug], source_id, diet, prep, is_ind),
        )
        food_id = cur.lastrowid

        # Store only available non-null values in food_nutrients to keep DB ultra-fast & compact
        # (unavailable nutrients are returned as NULL/None by LEFT JOIN or missing lookup)
        fn_rows = []
        for slug, val in nut_vals.items():
            nid, unit = nut_map[slug]
            fn_rows.append((food_id, nid, val, unit, source_id))
        conn.executemany(
            "INSERT INTO food_nutrients (food_id, nutrient_id, amount_per_100g, unit, source_id) VALUES (?, ?, ?, ?, ?)",
            fn_rows,
        )

        # Serving sizes (food-specific USDA portions + standard conversions)
        srv_rows = []
        added_units = set()
        for portion in item.get("foodPortions", [])[:4]:
            gw = parse_float(portion.get("gramWeight"))
            pname = (portion.get("portionDescription") or portion.get("modifier") or "").strip()
            if gw and gw > 0 and pname:
                pl = pname.lower()
                ut = "cup" if "cup" in pl else ("tbsp" if "tbsp" in pl or "tablespoon" in pl else ("tsp" if "tsp" in pl or "teaspoon" in pl else ("piece" if any(k in pl for k in ("piece", "slice", "whole", "medium", "large", "egg")) else "serving")))
                if ut not in added_units:
                    srv_rows.append((food_id, ut, f"{pname} ({round(gw, 1)} g)", round(gw, 1)))
                    added_units.add(ut)

        for ut, lbl, gw in default_servings_for_food(cat_slug, desc):
            if ut not in added_units:
                srv_rows.append((food_id, ut, lbl, gw))
                added_units.add(ut)

        conn.executemany(
            "INSERT INTO serving_sizes (food_id, unit_type, label, grams_equivalent) VALUES (?, ?, ?, ?)",
            srv_rows,
        )
        inserted += 1
        if inserted % 1000 == 0:
            conn.commit()
    return inserted


def build_catalog():
    os.makedirs(os.path.dirname(CATALOG_DB_PATH), exist_ok=True)
    if os.path.exists(CATALOG_DB_PATH):
        os.remove(CATALOG_DB_PATH)

    conn = sqlite3.connect(CATALOG_DB_PATH)
    create_schema(conn)
    seed_metadata(conn)

    src_map = {r[1]: r[0] for r in conn.execute("SELECT id, short_code FROM data_sources").fetchall()}
    fcat_map = {r[1]: r[0] for r in conn.execute("SELECT id, slug FROM food_categories").fetchall()}
    nut_map = {r[1]: (r[0], r[2]) for r in conn.execute("SELECT id, slug, unit FROM nutrients").fetchall()}
    seen_keys = set()

    print("1/2 Importing IFCT 2017 Indian Food Composition Tables...")
    ifct_count = import_ifct2017(conn, fcat_map, nut_map, src_map["IFCT2017"], seen_keys)
    conn.commit()
    print(f"    -> Imported {ifct_count} IFCT 2017 Indian foods.")

    print("2/2 Importing USDA FoodData Central SR Legacy bulk dataset...")
    usda_count = import_usda_sr_legacy_bulk(conn, fcat_map, nut_map, src_map["USDA_SR"], seen_keys)
    conn.commit()
    print(f"    -> Imported {usda_count} USDA SR Legacy foods.")

    total_foods = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
    total_fn = conn.execute("SELECT COUNT(*) FROM food_nutrients WHERE amount_per_100g IS NOT NULL").fetchone()[0]
    conn.execute("VACUUM")
    conn.close()
    print(f"[DONE] Catalog built: {total_foods} verified foods, {total_fn} nutrient measurements.")


if __name__ == "__main__":
    build_catalog()
