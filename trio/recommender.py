"""
Health Analysis, Disease-Aware Auto Diet Recommendation, and Physique Workout Planner.
"""

ACTIVITY_MULTIPLIERS = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "athlete": 1.9,
}

PHYSIQUE_LABELS = {
    "weight_loss": "Weight Loss & Fat Burn",
    "weight_gain": "Weight Gain & Mass Building",
    "muscle_gain": "Lean Muscle & Hypertrophy",
    "athletic": "Athletic Stamina & Endurance",
    "maintenance": "Fit & Balanced Recomposition",
}

DISEASE_CATALOG = {
    "diabetes": {
        "label": "Diabetes (Blood Sugar Care)",
        "eat": [
            "High-fiber whole grains (oats, quinoa, brown rice, millets)",
            "Non-starchy greens (spinach, broccoli, bitter gourd, fenugreek)",
            "Lean protein & legumes (lentils, chickpeas, paneer, fish, tofu)",
            "Low-GI fruits (guava, berries, apple with skin) & chia/flax seeds",
        ],
        "avoid": [
            "Refined sugar, sweets, soda, packaged fruit juices",
            "White bread, maida, deep-fried snacks, high-GI polished rice",
        ],
        "rule": "Keep carbs complex and spread evenly across meals; pair carbs with protein/fiber.",
    },
    "hypertension": {
        "label": "Hypertension (High BP / DASH)",
        "eat": [
            "Potassium-rich foods (banana, sweet potato, spinach, coconut water)",
            "Whole grains, unsalted nuts/seeds, beetroot, garlic",
            "Low-fat dairy / curd, steamed or lightly sautéed vegetables",
        ],
        "avoid": [
            "Pickles, papad, canned soups, processed meats, salty chips",
            "Excess table salt (>1500 mg sodium/day) and fried fast food",
        ],
        "rule": "Strict low-sodium target (<=1500 mg/day) and steady hydration.",
    },
    "cholesterol": {
        "label": "High Cholesterol / Heart Care",
        "eat": [
            "Soluble fiber (oats, barley, apples, beans, psyllium)",
            "Omega-3 sources (walnuts, flaxseeds, chia seeds, fatty fish)",
            "Olive oil / mustard oil in moderation, garlic, green tea",
        ],
        "avoid": [
            "Trans fats, vanaspati, bakery pastries, deep-fried street food",
            "Full-fat cream, butter-heavy curries, fatty red/processed meats",
        ],
        "rule": "Keep cholesterol under 200 mg/day and prioritize unsaturated fats.",
    },
    "pcos": {
        "label": "PCOS / Hormonal Balance",
        "eat": [
            "Anti-inflammatory foods (turmeric, berries, leafy greens, walnuts)",
            "High-protein, low-GI meals (moong dal, eggs, tofu, quinoa)",
            "Spearmint tea, pumpkin seeds, flaxseeds",
        ],
        "avoid": [
            "Sugary drinks, refined flour, ultra-processed snacks",
            "Excess caffeine and late-night high-sugar desserts",
        ],
        "rule": "Focus on insulin sensitivity with low-GI carbs and steady protein.",
    },
    "thyroid": {
        "label": "Thyroid Support (Hypothyroid)",
        "eat": [
            "Selenium & zinc foods (Brazil nuts, pumpkin seeds, eggs, lentils)",
            "Iodized salt in normal moderation, berries, cooked cruciferous veggies",
            "High-protein balanced meals to support metabolic rate",
        ],
        "avoid": [
            "Extreme crash diets, excessive raw cabbage/kale right around medication",
            "Highly processed soy/sugary foods",
        ],
        "rule": "Avoid steep calorie starvation; pair steady protein with strength training.",
    },
    "kidney": {
        "label": "Kidney / Renal Care",
        "eat": [
            "Controlled moderate protein portions (egg whites, paneer/tofu in measured amounts)",
            "Apples, berries, cauliflower, garlic, bell peppers",
            "Fresh home-cooked low-salt meals",
        ],
        "avoid": [
            "High-sodium processed foods, dark colas, excess protein supplements",
            "Starfruit and unmonitored high-potassium/phosphorus foods (consult your doctor)",
        ],
        "rule": "Moderate protein (0.8 g/kg) and strict sodium cap (<=1500 mg/day).",
    },
    "acidity": {
        "label": "Acidity / Gastritis / GERD",
        "eat": [
            "Alkaline & soothing foods (oatmeal, banana, melon, buttermilk, cucumber)",
            "Steamed/boiled vegetables, ginger/fennel water, small frequent meals",
        ],
        "avoid": [
            "Very spicy curries, deep-fried foods, vinegar, citrus on empty stomach",
            "Coffee/tea on an empty stomach, carbonated drinks, lying down right after eating",
        ],
        "rule": "Eat smaller meals every 3-4 hours and finish dinner 2-3 hours before sleep.",
    },
    "arthritis": {
        "label": "Joint Pain / Arthritis",
        "eat": [
            "Anti-inflammatory omega-3s (walnuts, flaxseed, chia, salmon)",
            "Turmeric with black pepper, ginger, cherries, colorful vegetables",
        ],
        "avoid": [
            "Refined sugar, fried omega-6 seed oils, processed meats",
        ],
        "rule": "Combine anti-inflammatory nutrition with low-impact joint-safe workouts.",
    },
}


def parse_diseases(raw_diseases):
    if isinstance(raw_diseases, (list, tuple)):
        return [d.strip().lower() for d in raw_diseases if d and d.strip().lower() in DISEASE_CATALOG]
    if not raw_diseases:
        return []
    return [d.strip().lower() for d in str(raw_diseases).split(",") if d.strip().lower() in DISEASE_CATALOG]


def analyze_body(profile):
    """
    Compute full body metrics, metabolic rate, ideal weight, and disease-adjusted daily targets.
    """
    age = max(12, min(100, int(profile.get("age") or 25)))
    gender = (profile.get("gender") or "male").lower()
    height_cm = max(100.0, min(250.0, float(profile.get("height_cm") or 170.0)))
    weight_kg = max(25.0, min(300.0, float(profile.get("weight_kg") or 70.0)))
    target_weight_kg = max(25.0, min(300.0, float(profile.get("target_weight_kg") or weight_kg)))
    activity_level = (profile.get("activity_level") or "moderate").lower()
    physique_goal = (profile.get("physique_goal") or "maintenance").lower()
    diseases = parse_diseases(profile.get("diseases"))

    height_m = height_cm / 100.0
    bmi = round(weight_kg / (height_m * height_m), 1)

    if bmi < 18.5:
        bmi_category = "Underweight"
    elif bmi < 25.0:
        bmi_category = "Healthy Weight"
    elif bmi < 30.0:
        bmi_category = "Overweight"
    else:
        bmi_category = "Obese"

    ideal_min = round(18.5 * (height_m ** 2), 1)
    ideal_max = round(24.9 * (height_m ** 2), 1)

    # Mifflin-St Jeor BMR
    gender_offset = 5 if gender == "male" else (-161 if gender == "female" else -78)
    bmr = round(10.0 * weight_kg + 6.25 * height_cm - 5.0 * age + gender_offset)
    tdee = round(bmr * ACTIVITY_MULTIPLIERS.get(activity_level, 1.55))

    # Calorie adjustment by physique goal (gentler if thyroid is selected)
    if physique_goal == "weight_loss":
        deficit = 350 if "thyroid" in diseases else 450
        min_cal = 1500 if gender == "male" else 1200
        target_calories = max(min_cal, tdee - deficit)
    elif physique_goal == "weight_gain":
        target_calories = tdee + 450
    elif physique_goal == "muscle_gain":
        target_calories = tdee + 250
    elif physique_goal == "athletic":
        target_calories = tdee + 150
    else:
        target_calories = tdee

    # Macro ratios adjusted for goal & diseases
    if "kidney" in diseases:
        protein_g = round(weight_kg * 0.8)
    elif physique_goal in ("muscle_gain", "weight_loss"):
        protein_g = round(weight_kg * 1.8)
    elif physique_goal == "weight_gain":
        protein_g = round(weight_kg * 1.6)
    elif physique_goal == "athletic":
        protein_g = round(weight_kg * 1.5)
    else:
        protein_g = round(weight_kg * 1.2)

    protein_g = max(45, min(260, protein_g))
    protein_cal = protein_g * 4

    # Fat %
    fat_pct = 0.25 if "cholesterol" in diseases else (0.30 if "pcos" in diseases else 0.27)
    fat_g = max(35, round((target_calories * fat_pct) / 9))
    fat_cal = fat_g * 9

    # Carbs remainder (lower GI cap for diabetes/pcos)
    remaining_cal = max(200, target_calories - protein_cal - fat_cal)
    carbs_g = round(remaining_cal / 4)
    if "diabetes" in diseases or "pcos" in diseases:
        max_carb_g = round((target_calories * 0.42) / 4)
        if carbs_g > max_carb_g:
            extra_cal = (carbs_g - max_carb_g) * 4
            carbs_g = max_carb_g
            fat_g += round((extra_cal * 0.6) / 9)
            if "kidney" not in diseases:
                protein_g += round((extra_cal * 0.4) / 4)

    sodium_limit_mg = 1500 if ("hypertension" in diseases or "kidney" in diseases) else 2300
    cholesterol_limit_mg = 200 if ("cholesterol" in diseases or "hypertension" in diseases) else 300
    fiber_g = 32 if ("diabetes" in diseases or "cholesterol" in diseases) else 26
    water_liters = round(max(2.0, min(4.5, weight_kg * 0.035)), 1)

    weight_diff = abs(target_weight_kg - weight_kg)
    weekly_delta_cal = abs(target_calories - tdee) * 7
    if weight_diff >= 0.5 and weekly_delta_cal >= 500:
        est_weeks = max(1, round((weight_diff * 7700) / weekly_delta_cal))
    else:
        est_weeks = 0

    return {
        "bmi": bmi,
        "bmi_category": bmi_category,
        "ideal_weight_min": ideal_min,
        "ideal_weight_max": ideal_max,
        "bmr": bmr,
        "tdee": tdee,
        "target_calories": int(target_calories),
        "protein_g": int(protein_g),
        "carbs_g": int(carbs_g),
        "fat_g": int(fat_g),
        "fiber_g": int(fiber_g),
        "water_liters": water_liters,
        "sodium_limit_mg": sodium_limit_mg,
        "cholesterol_limit_mg": cholesterol_limit_mg,
        "est_weeks": est_weeks,
        "physique_label": PHYSIQUE_LABELS.get(physique_goal, "Balanced Fitness"),
        "diseases": diseases,
    }


def _meal(slot, title, detail, kcal, protein_g, carbs_g, fat_g):
    return {
        "slot": slot,
        "title": title,
        "detail": detail,
        "kcal": kcal,
        "protein_g": protein_g,
        "carbs_g": carbs_g,
        "fat_g": fat_g,
    }


def generate_diet_plan(profile, analysis):
    """
    Build a 6-meal personalized daily diet plan + disease food rules.
    """
    physique = (profile.get("physique_goal") or "maintenance").lower()
    diet_pref = (profile.get("diet_pref") or "veg").lower()
    diseases = analysis["diseases"]

    low_sodium = "hypertension" in diseases or "kidney" in diseases
    low_gi = "diabetes" in diseases or "pcos" in diseases
    low_fat = "cholesterol" in diseases or "acidity" in diseases

    # Early morning hydration / booster
    if "acidity" in diseases:
        early = _meal("Early Morning", "Soaked fennel water & 5 soaked almonds", "Gentle alkaline start; avoid citrus/coffee empty stomach.", 55, 2, 2, 4)
    elif "diabetes" in diseases:
        early = _meal("Early Morning", "Fenugreek (methi) seed water & 4 walnuts", "Helps morning glucose control and omega-3 intake.", 80, 2, 2, 7)
    else:
        early = _meal("Early Morning", "Warm water with soaked chia seeds & 5 almonds", "Hydration, fiber, and healthy fats to kickstart metabolism.", 75, 2, 4, 5)

    # Breakfast by diet preference & goal
    if diet_pref == "vegan":
        if physique in ("weight_gain", "muscle_gain"):
            breakfast = _meal("Breakfast", "Oats + soy milk + peanut butter & banana bowl", "High-calorie plant protein and slow-release energy.", 480, 20, 62, 16)
        else:
            breakfast = _meal("Breakfast", "Moong dal chilla (2) with mint chutney & tofu", "High-protein, low-GI savory breakfast.", 340, 21, 38, 10)
    elif diet_pref == "non_veg":
        if physique in ("weight_gain", "muscle_gain"):
            breakfast = _meal("Breakfast", "3 egg omelette (1 yolk) + 2 multigrain toasts + banana", "Complete amino acids with complex carbs for muscle growth.", 510, 28, 54, 18)
        else:
            breakfast = _meal("Breakfast", "Egg white & spinach scramble + 1 multigrain toast", "Lean protein and micronutrients with controlled calories.", 310, 24, 24, 10)
    elif diet_pref == "eggetarian":
        if physique in ("weight_gain", "muscle_gain"):
            breakfast = _meal("Breakfast", "2 boiled eggs + oatmeal with milk & nuts", "High-protein + complex carbs for lean mass.", 490, 24, 55, 17)
        else:
            breakfast = _meal("Breakfast", "Vegetable egg white omelette + oats porridge", "Keeps you full for hours with low fat.", 320, 22, 30, 10)
    else:  # veg
        if physique in ("weight_gain", "muscle_gain"):
            breakfast = _meal("Breakfast", "Paneer bhurji (100g) + 2 multigrain rotis + curd", "Calorie-dense vegetarian protein and calcium.", 520, 25, 52, 22)
        else:
            breakfast = _meal("Breakfast", "Vegetable oats upma + 100g low-fat paneer", "Rich in soluble fiber and steady vegetarian protein.", 350, 19, 40, 11)

    if low_gi and "banana" in breakfast["title"].lower():
        breakfast["title"] = breakfast["title"].replace("banana", "apple/berries")
        breakfast["detail"] += " Swapped banana for lower-GI berries/apple."

    # Mid-morning snack
    if physique in ("weight_gain", "muscle_gain"):
        mid_morning = _meal("Mid-Morning", "Roasted peanuts & sprouts chaat with cucumber", "Extra protein and calorie boost between meals.", 260, 12, 22, 14)
    else:
        mid_morning = _meal("Mid-Morning", "1 medium apple or guava + green tea", "Antioxidants and soluble fiber with minimal calories.", 105, 1, 24, 0)

    # Lunch
    if diet_pref == "non_veg":
        if physique in ("weight_gain", "muscle_gain"):
            lunch = _meal("Lunch", "Grilled chicken breast (150g) + brown rice + dal + salad", "Balanced hypertrophy meal with clean carbs and protein.", 620, 44, 68, 15)
        else:
            lunch = _meal("Lunch", "Grilled fish/chicken (130g) + 1 millet roti + green salad", "High protein, low-fat, and rich in fiber.", 430, 38, 34, 13)
    elif diet_pref == "vegan":
        lunch = _meal("Lunch", "Rajma / chickpea curry + quinoa or brown rice + kachumber salad", "Complete vegan amino profile with high fiber.", 480 if physique == "weight_loss" else 590, 22, 74, 12)
    else:
        if physique in ("weight_gain", "muscle_gain"):
            lunch = _meal("Lunch", "2 whole wheat rotis + thick dal + 100g paneer/tofu + rice + curd", "Rich vegetarian mass-building lunch.", 640, 28, 82, 19)
        else:
            lunch = _meal("Lunch", "2 jowar/multigrain rotis + moong dal + palak sabzi + cucumber salad", "Low-GI, high-fiber lunch supporting fat loss.", 420, 19, 58, 10)

    # Evening snack
    if "acidity" in diseases:
        evening = _meal("Evening Snack", "Roasted makhana (fox nuts) + plain buttermilk", "Light, non-spicy, gut-soothing snack.", 150, 5, 22, 4)
    elif physique in ("weight_gain", "muscle_gain"):
        evening = _meal("Evening Snack", "Homemade protein smoothie (milk/soy + oats + flaxseed + nuts)", "Easy-to-digest calorie & protein boost.", 380, 18, 44, 14)
    else:
        evening = _meal("Evening Snack", "Boiled chana / sprouts chaat + roasted makhana", "High-satiety, low-fat evening fuel.", 185, 9, 28, 3)

    # Dinner
    if diet_pref == "non_veg":
        dinner = _meal("Dinner", "Clear vegetable & chicken soup + sautéed broccoli & grilled paneer/fish", "Light on digestion while protecting overnight muscle recovery.", 380 if physique == "weight_loss" else 500, 34, 24, 14)
    elif diet_pref == "vegan":
        dinner = _meal("Dinner", "Tofu & vegetable stir-fry + steamed quinoa/millet", "Plant protein with low glycemic load at night.", 360 if physique == "weight_loss" else 480, 22, 42, 12)
    else:
        dinner = _meal("Dinner", "Moong dal khichdi or grilled tofu/paneer + steamed veggies", "Easy-to-digest protein & fiber before sleep.", 370 if physique == "weight_loss" else 500, 20, 48, 11)

    if low_sodium:
        lunch["detail"] += " Cook with minimal salt, lemon, and herbs."
        dinner["detail"] += " Avoid pickles, papad, and soy sauce."
    if low_fat:
        dinner["detail"] += " Use <=1 tsp olive/mustard oil; avoid butter/cream."

    meals = [early, breakfast, mid_morning, lunch, evening, dinner]

    eat_list = []
    avoid_list = []
    rules = []
    for d in diseases:
        info = DISEASE_CATALOG[d]
        eat_list.extend(info["eat"])
        avoid_list.extend(info["avoid"])
        rules.append(f"{info['label']}: {info['rule']}")

    if not diseases:
        eat_list = [
            "Whole grains (oats, brown rice, millets, whole wheat)",
            "Lean proteins (dal, paneer, tofu, eggs, fish, chicken breast)",
            "3-4 servings of colorful vegetables & 1-2 whole fruits daily",
            "Healthy fats (almonds, walnuts, chia/flax seeds)",
        ]
        avoid_list = [
            "Sugary sodas, packaged juices, deep-fried fast food",
            "Refined flour snacks and late-night ultra-processed desserts",
        ]
        rules = ["Stay consistent within +/- 150 kcal of your target and hit your daily protein goal."]

    return {
        "meals": meals,
        "eat_list": list(dict.fromkeys(eat_list)),
        "avoid_list": list(dict.fromkeys(avoid_list)),
        "rules": rules,
    }


def generate_workout_plan(profile, analysis):
    """
    Generate a 7-day workout split tailored to physique goal, activity level, and diseases.
    """
    physique = (profile.get("physique_goal") or "maintenance").lower()
    activity = (profile.get("activity_level") or "moderate").lower()
    diseases = analysis["diseases"]

    joint_safe = "arthritis" in diseases or analysis["bmi"] >= 30.0
    bp_safe = "hypertension" in diseases
    sugar_safe = "diabetes" in diseases

    safety_notes = []
    if joint_safe:
        safety_notes.append("Joint-Safe Mode: Replaced jumping/HIIT impact moves with brisk incline walking, cycling, or resistance bands.")
    if bp_safe:
        safety_notes.append("BP-Safe Mode: Avoid holding breath (Valsalva) on heavy lifts; focus on controlled breathing and moderate loads.")
    if sugar_safe:
        safety_notes.append("Diabetes Tip: Add a 15-minute brisk walk after lunch/dinner to blunt blood sugar spikes.")
    if "acidity" in diseases:
        safety_notes.append("Acidity Tip: Wait at least 90 minutes after meals before floor/core exercises.")

    if physique == "weight_loss":
        cardio_move = "Brisk incline walking / stationary cycling (35 min)" if joint_safe else "Interval brisk walk/jog or jump-rope intervals (25 min)"
        days = [
            {"day": "Monday", "focus": "Full Body Fat Burn + Core", "workout": "Goblet squats 3x12, Push-ups (or wall/knee) 3x10, Bent-over rows 3x12, Plank 3x30s", "cardio": cardio_move, "burn": "320-420 kcal"},
            {"day": "Tuesday", "focus": "Cardio & Lower Body Tone", "workout": "Step-ups 3x12/leg, Glute bridges 3x15, Wall sit 3x35s", "cardio": cardio_move, "burn": "300-380 kcal"},
            {"day": "Wednesday", "focus": "Active Recovery & Mobility", "workout": "Full-body stretching, yoga sun salutations (15 min), foam rolling", "cardio": "30-min relaxed walk", "burn": "150-220 kcal"},
            {"day": "Thursday", "focus": "Upper Body Strength + Posture", "workout": "Dumbbell shoulder press 3x12, Lat pulldown/band pull 3x12, Tricep dips 3x10, Bicep curls 3x12", "cardio": "20-min brisk walk", "burn": "280-360 kcal"},
            {"day": "Friday", "focus": "Metabolic Circuit", "workout": "Kettlebell/dumbbell swings or march 3x15, Lunges (or chair sit-to-stand) 3x12, Deadbugs 3x12", "cardio": cardio_move, "burn": "340-440 kcal"},
            {"day": "Saturday", "focus": "Endurance Walk / Swim / Cycle", "workout": "Light core stability + stretching", "cardio": "45-min steady outdoor walk or cycling", "burn": "280-380 kcal"},
            {"day": "Sunday", "focus": "Rest & Meal Prep", "workout": "Complete rest, hydration, sleep 7-8 hours", "cardio": "Light 15-min evening stroll", "burn": "100 kcal"},
        ]
    elif physique in ("weight_gain", "muscle_gain"):
        intensity_note = "3 sets x 8-12 reps, controlled tempo" if bp_safe else "4 sets x 8-12 reps, progressive overload"
        days = [
            {"day": "Monday", "focus": "Push (Chest, Shoulders, Triceps)", "workout": f"Bench/floor press ({intensity_note}), Overhead press 3x10, Incline dumbbell press 3x10, Tricep pushdowns 3x12", "cardio": "5-min warm-up walk", "burn": "260-340 kcal"},
            {"day": "Tuesday", "focus": "Pull (Back, Rear Delts, Biceps)", "workout": f"Lat pulldown/pull-ups ({intensity_note}), Seated cable/dumbbell row 3x10, Face pulls 3x15, Dumbbell curls 3x12", "cardio": "5-min warm-up", "burn": "260-340 kcal"},
            {"day": "Wednesday", "focus": "Legs & Core", "workout": f"Squats/leg press ({intensity_note}), Romanian deadlifts 3x10, Walking lunges 3x10/leg, Calf raises 3x15, Plank 3x45s", "cardio": "5-min cycling warm-up", "burn": "300-400 kcal"},
            {"day": "Thursday", "focus": "Rest & Recovery", "workout": "Mobility work & stretching (15 min) — muscles grow during rest!", "cardio": "15-min easy walk", "burn": "100 kcal"},
            {"day": "Friday", "focus": "Upper Body Hypertrophy", "workout": "Incline chest press 3x10, One-arm dumbbell row 3x10, Lateral raises 3x15, Hammer curls + Skull crushers 3x12", "cardio": "10-min light incline walk", "burn": "270-350 kcal"},
            {"day": "Saturday", "focus": "Lower Body + Conditioning", "workout": "Goblet squats 3x12, Hip thrusts 3x12, Hamstring curls 3x12, Hanging knee raises 3x12", "cardio": "15-min brisk walk", "burn": "280-360 kcal"},
            {"day": "Sunday", "focus": "Full Rest", "workout": "Sleep 8 hours, hit protein & calorie surplus target", "cardio": "None / light stretching", "burn": "80 kcal"},
        ]
    elif physique == "athletic":
        days = [
            {"day": "Monday", "focus": "Strength & Power Foundation", "workout": "Squats 3x10, Push-ups 3x15, Pull-ups/rows 3x12, Russian twists 3x20", "cardio": "20-min tempo run or cycling", "burn": "360-460 kcal"},
            {"day": "Tuesday", "focus": "Zone 2 Aerobic Base", "workout": "Ankle/hip mobility + core stability (15 min)", "cardio": "40-min steady jog, swim, or cycling", "burn": "350-450 kcal"},
            {"day": "Wednesday", "focus": "Agility & Upper Body", "workout": "Dumbbell press 3x12, Inverted rows 3x12, Farmer's carry 4x30m", "cardio": "15-min agility ladder / brisk intervals", "burn": "320-400 kcal"},
            {"day": "Thursday", "focus": "Active Recovery Yoga", "workout": "30-min yoga & deep hip/hamstring mobility", "cardio": "20-min walk", "burn": "160 kcal"},
            {"day": "Friday", "focus": "Speed / Interval Conditioning", "workout": "Single-leg lunges 3x12, Box step-ups 3x12, Plank shoulder taps 3x20", "cardio": "25-min intervals (1 min fast / 2 min easy)", "burn": "380-480 kcal"},
            {"day": "Saturday", "focus": "Long Endurance Session", "workout": "Post-workout stretch (15 min)", "cardio": "50-min hike, swim, or long cycle", "burn": "400-520 kcal"},
            {"day": "Sunday", "focus": "Rest & Rehydrate", "workout": "Full rest", "cardio": "Gentle walk", "burn": "90 kcal"},
        ]
    else:  # maintenance
        days = [
            {"day": "Monday", "focus": "Full Body Strength", "workout": "Squats 3x12, Push-ups 3x12, Dumbbell rows 3x12, Plank 3x40s", "cardio": "15-min brisk walk", "burn": "250-320 kcal"},
            {"day": "Tuesday", "focus": "Cardio & Core", "workout": "Deadbugs 3x12, Bird-dogs 3x12, Glute bridges 3x15", "cardio": "30-min cycling or brisk walk", "burn": "240-310 kcal"},
            {"day": "Wednesday", "focus": "Mobility & Yoga", "workout": "25-min yoga flow & posture stretches", "cardio": "15-min walk", "burn": "140 kcal"},
            {"day": "Thursday", "focus": "Upper Body Tone", "workout": "Shoulder press 3x12, Lat pulldown/band pull 3x12, Bicep/tricep superset 3x12", "cardio": "15-min walk", "burn": "240-300 kcal"},
            {"day": "Friday", "focus": "Lower Body Strength", "workout": "Lunges 3x12, Step-ups 3x12, Calf raises 3x15, Side planks 2x30s", "cardio": "20-min brisk walk", "burn": "260-330 kcal"},
            {"day": "Saturday", "focus": "Outdoor Fun Activity", "workout": "Sports, badminton, swimming, or long park walk", "cardio": "40-min moderate activity", "burn": "300-400 kcal"},
            {"day": "Sunday", "focus": "Rest & Recovery", "workout": "Sleep & light stretching", "cardio": "Optional easy stroll", "burn": "90 kcal"},
        ]

    if activity == "sedentary":
        safety_notes.append("Starter Pace: Begin with 2 sets per exercise for the first 2 weeks and build up to 3 sets.")

    return {
        "days": days,
        "safety_notes": safety_notes,
    }


def recommend_next_meals(today_totals, analysis, diet_pref="veg"):
    """
    Real-time dashboard recommender based on remaining daily calories/macros and disease limits.
    """
    rem_cal = round(analysis["target_calories"] - float(today_totals.get("calories", 0)), 1)
    rem_protein = round(analysis["protein_g"] - (float(today_totals.get("protein", 0)) / 1000.0), 1)
    sodium_today = float(today_totals.get("sodium", 0))
    chol_today = float(today_totals.get("cholesterol", 0))
    diseases = analysis["diseases"]

    alerts = []
    if sodium_today >= analysis["sodium_limit_mg"] * 0.85:
        alerts.append(
            f"Sodium alert: You are at {round(sodium_today)} / {analysis['sodium_limit_mg']} mg today. Choose unsalted/fresh foods for your next meal."
        )
    if chol_today >= analysis["cholesterol_limit_mg"] * 0.85:
        alerts.append(
            f"Cholesterol alert: {round(chol_today)} / {analysis['cholesterol_limit_mg']} mg consumed today. Avoid fried or dairy-heavy items."
        )
    if rem_cal < -150:
        alerts.append(
            f"Calorie check: You are {abs(round(rem_cal))} kcal over today's target. Keep the rest of the day light (herbal tea, cucumber/clear soup) + take a 20-min walk."
        )

    suggestions = []
    if rem_cal <= 150:
        suggestions.append({
            "name": "Cucumber mint salad & green tea",
            "reason": "Low-calorie, hydrating option since you've nearly met today's calorie target.",
            "kcal": 60,
            "protein_g": 2,
            "carbs_g": 11,
            "fat_g": 1,
        })
    elif rem_protein >= 25:
        if diet_pref == "non_veg":
            suggestions.append({
                "name": "Grilled chicken breast with steamed broccoli",
                "reason": f"High protein (~35g) to close your remaining {rem_protein}g protein gap.",
                "kcal": 290,
                "protein_g": 35,
                "carbs_g": 10,
                "fat_g": 12,
            })
        elif diet_pref == "vegan":
            suggestions.append({
                "name": "Stir-fried tofu & edamame quinoa bowl",
                "reason": f"Plant protein (~26g) to close your remaining {rem_protein}g protein gap.",
                "kcal": 340,
                "protein_g": 26,
                "carbs_g": 36,
                "fat_g": 10,
            })
        else:
            suggestions.append({
                "name": "Low-fat paneer tikka & moong sprouts salad",
                "reason": f"Rich vegetarian protein (~25g) to cover your remaining {rem_protein}g protein gap.",
                "kcal": 310,
                "protein_g": 25,
                "carbs_g": 24,
                "fat_g": 12,
            })
    else:
        suggestions.append({
            "name": "Vegetable oats bowl with chia seeds",
            "reason": f"Balanced complex carbs & fiber to fit your remaining {round(rem_cal)} kcal.",
            "kcal": 260,
            "protein_g": 9,
            "carbs_g": 42,
            "fat_g": 6,
        })

    if "diabetes" in diseases or "pcos" in diseases:
        suggestions.append({
            "name": "Roasted chana & buttermilk",
            "reason": "Low-glycemic snack that keeps blood sugar steady.",
            "kcal": 150,
            "protein_g": 8,
            "carbs_g": 22,
            "fat_g": 3,
        })
    elif analysis["physique_label"].startswith("Weight Gain"):
        suggestions.append({
            "name": "Peanut butter banana oat smoothie",
            "reason": "Healthy calorie surplus (~380 kcal) to support steady weight gain.",
            "kcal": 380,
            "protein_g": 14,
            "carbs_g": 48,
            "fat_g": 15,
        })
    else:
        suggestions.append({
            "name": "Mixed vegetable clear soup & roasted makhana",
            "reason": "Light, nutrient-dense evening option.",
            "kcal": 140,
            "protein_g": 4,
            "carbs_g": 24,
            "fat_g": 3,
        })

    return {
        "remaining_calories": rem_cal,
        "remaining_protein_g": rem_protein,
        "alerts": alerts,
        "suggestions": suggestions[:3],
    }
