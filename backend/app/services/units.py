import re

# Mass units normalized to grams
MASS_TO_GRAMS: dict[str, float] = {
    "mg": 0.001,
    "g": 1.0,
    "gram": 1.0,
    "grams": 1.0,
    "kg": 1000.0,
    "kilogram": 1000.0,
    "kilograms": 1000.0,
    "oz": 28.3495,
    "ounce": 28.3495,
    "ounces": 28.3495,
    "lb": 453.592,
    "lbs": 453.592,
    "pound": 453.592,
    "pounds": 453.592,
}

# Volume units normalized to milliliters
VOLUME_TO_ML: dict[str, float] = {
    "ml": 1.0,
    "milliliter": 1.0,
    "milliliters": 1.0,
    "l": 1000.0,
    "liter": 1000.0,
    "liters": 1000.0,
    "litre": 1000.0,
    "litres": 1000.0,
    "tsp": 4.92892,
    "teaspoon": 4.92892,
    "teaspoons": 4.92892,
    "tbsp": 14.7868,
    "tablespoon": 14.7868,
    "tablespoons": 14.7868,
    "fl_oz": 29.5735,
    "fl oz": 29.5735,
    "cup": 236.588,
    "cups": 236.588,
}

GENERIC_COUNT_UNITS = {"pcs", "pc", "piece", "pieces", "unit", "units", "whole", "item", "items"}

UNIT_ALIASES: dict[str, str] = {
    "gram": "g",
    "grams": "g",
    "kilogram": "kg",
    "kilograms": "kg",
    "ounce": "oz",
    "ounces": "oz",
    "lbs": "lb",
    "pound": "lb",
    "pounds": "lb",
    "milliliter": "ml",
    "milliliters": "ml",
    "liter": "l",
    "liters": "l",
    "litre": "l",
    "litres": "l",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "cups": "cup",
    "fl oz": "fl_oz",
    "pc": "pcs",
    "piece": "pcs",
    "pieces": "pcs",
    "unit": "pcs",
    "units": "pcs",
    "whole": "pcs",
    "item": "pcs",
    "items": "pcs",
    "cloves": "clove",
    "slices": "slice",
    "cans": "can",
    "bottles": "bottle",
    "packs": "pack",
    "packages": "pack",
    "bunches": "bunch",
    "heads": "head",
    "stalks": "stalk",
    "bags": "bag",
    "boxes": "box",
    "loaves": "loaf",
}

INGREDIENT_SYNONYMS: dict[str, str] = {
    "green onion": "scallion",
    "spring onion": "scallion",
    "coriander": "cilantro",
    "fresh cilantro": "cilantro",
    "garlic clove": "garlic",
    "clove garlic": "garlic",
    "roma tomato": "tomato",
    "cherry tomato": "tomato",
    "yellow onion": "onion",
    "white onion": "onion",
    "red onion": "onion",
    "extra virgin olive oil": "olive oil",
    "kosher salt": "salt",
    "sea salt": "salt",
    "ground black pepper": "black pepper",
    "chicken breast fillet": "chicken breast",
    "all purpose flour": "flour",
    "all-purpose flour": "flour",
    "plain yogurt": "yogurt",
    "greek yogurt": "yogurt",
    "unsalted butter": "butter",
    "salted butter": "butter",
    "parmesan cheese": "parmesan",
    "cheddar cheese": "cheddar",
    "mozzarella cheese": "mozzarella",
    "feta cheese": "feta",
    "jasmine rice": "rice",
    "white rice": "rice",
    "basmati rice": "rice",
    "spaghetti": "pasta",
    "penne": "pasta",
}

PANTRY_STAPLES: set[str] = {
    "water",
    "salt",
    "black pepper",
    "pepper",
}

CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Produce": (
        "tomato", "onion", "garlic", "broccoli", "spinach", "lettuce", "carrot",
        "potato", "sweet potato", "avocado", "lemon", "lime", "banana", "berry",
        "strawberry", "blueberry", "apple", "cucumber", "pepper", "bell pepper",
        "mushroom", "cilantro", "basil", "parsley", "scallion", "ginger", "leek",
        "celery", "zucchini", "kale", "cabbage", "corn", "peas",
    ),
    "Dairy": (
        "milk", "butter", "egg", "cheese", "parmesan", "cheddar", "mozzarella",
        "feta", "yogurt", "cream", "heavy cream", "sour cream", "cream cheese",
    ),
    "Protein": (
        "chicken", "beef", "pork", "salmon", "shrimp", "tuna", "tofu", "bacon",
        "sausage", "turkey", "chickpea", "lentil", "black bean", "bean", "tempeh",
    ),
    "Grains": (
        "rice", "pasta", "noodle", "bread", "tortilla", "flour", "oat", "quinoa",
        "couscous", "bagel", "pita", "ramen", "arborio",
    ),
    "Spices": (
        "salt", "pepper", "soy sauce", "olive oil", "sesame oil", "vinegar",
        "honey", "sugar", "paprika", "cumin", "oregano", "thyme", "cinnamon",
        "chili", "sriracha", "miso", "pesto", "peanut butter", "broth", "stock",
        "curry", "teriyaki", "tomato paste", "marinara", "mustard", "mayo",
    ),
    "Beverages": (
        "coffee", "tea", "juice", "soda", "sparkling water", "oat milk", "almond milk",
    ),
}


def normalize_unit(unit: str) -> str:
    cleaned = re.sub(r"\s+", " ", unit.strip().lower())
    return UNIT_ALIASES.get(cleaned, cleaned or "pcs")


def _singularize_word(word: str) -> str:
    if len(word) <= 3:
        return word
    irregular = {
        "tomatoes": "tomato",
        "potatoes": "potato",
        "leaves": "leaf",
        "loaves": "loaf",
        "halves": "half",
        "berries": "berry",
        "strawberries": "strawberry",
        "blueberries": "blueberry",
        "cherries": "cherry",
        "anchovies": "anchovy",
        "chillies": "chili",
        "chilies": "chili",
    }
    if word in irregular:
        return irregular[word]
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("es") and word[-3] in ("s", "x", "z", "h"):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def normalize_ingredient_name(name: str) -> str:
    cleaned = name.strip().lower()
    cleaned = re.sub(r"[^a-z0-9\s-]", " ", cleaned)
    cleaned = cleaned.replace("-", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""

    words = [_singularize_word(w) for w in cleaned.split(" ")]
    singularized = " ".join(words)
    return INGREDIENT_SYNONYMS.get(singularized, singularized)


def guess_category(name: str) -> str:
    norm = normalize_ingredient_name(name)
    for category, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw == norm or kw in norm:
                return category
    return "Other"


def unit_family(unit: str) -> str:
    u = normalize_unit(unit)
    if u in MASS_TO_GRAMS:
        return "mass"
    if u in VOLUME_TO_ML:
        return "volume"
    if u in GENERIC_COUNT_UNITS:
        return "count"
    return f"named:{u}"


def convert_quantity(qty: float, from_unit: str, to_unit: str) -> float | None:
    """Convert qty from `from_unit` to `to_unit`, or return None if incompatible."""
    fu = normalize_unit(from_unit)
    tu = normalize_unit(to_unit)
    if fu == tu:
        return float(qty)

    if fu in MASS_TO_GRAMS and tu in MASS_TO_GRAMS:
        grams = qty * MASS_TO_GRAMS[fu]
        return grams / MASS_TO_GRAMS[tu]

    if fu in VOLUME_TO_ML and tu in VOLUME_TO_ML:
        ml = qty * VOLUME_TO_ML[fu]
        return ml / VOLUME_TO_ML[tu]

    if fu in GENERIC_COUNT_UNITS and tu in GENERIC_COUNT_UNITS:
        return float(qty)

    return None


def round_qty(value: float) -> float:
    if value == 0:
        return 0.0
    if abs(value - round(value)) < 1e-4:
        return float(round(value))
    return round(value, 2)


def format_qty(qty: float, unit: str) -> str:
    r = round_qty(qty)
    qty_str = str(int(r)) if r.is_integer() else f"{r:g}"
    return f"{qty_str} {normalize_unit(unit)}"
