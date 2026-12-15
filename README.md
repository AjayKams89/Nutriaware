# NutriAware – Your Health, Your Nutrition

NutriAware is a full-stack health and nutrition awareness web application designed for college students. It helps students understand essential nutrients, explore healthy foods, plan balanced meals, track daily eating and hydration habits, test their nutrition knowledge through an interactive quiz, and monitor progress with Chart.js analytics.

---

## Features

- **Landing Page**: Clean wellness interface with daily rotating health tips, featured nutrition categories, and benefits of healthy eating.
- **User Authentication**: Registration, login, logout confirmation modal, Werkzeug password hashing, session management, and server/client validation (plus a Demo Student Login for presentations).
- **Personalized Dashboard**: Displays learning progress, daily water intake goal progress, today's meal summary, quiz performance, and quick module links.
- **Nutrition Education Module**: Detailed cards for **Carbohydrates, Proteins, Fats, Vitamins, Minerals, Fiber, and Water** covering description, importance, body functions, food sources, benefits, and deficiency effects, with progress tracking.
- **Healthy Food Guide**: 24 nutritious foods across 6 categories (**Fruits, Vegetables, Dairy products, Cereals and grains, Protein-rich foods, Nuts and seeds**) with live search and category filtering.
- **Balanced Diet Planner**: Balanced plate overview, sample meal ideas (Breakfast, Lunch, Evening Snack, Dinner), and an interactive preference-based sample plan generator (educational awareness only, not medical advice).
- **Daily Habit Tracker**: Log/delete Breakfast, Lunch, Snacks, and Dinner entries, track daily water consumption, and view previous daily history saved in SQLite.
- **Nutrition Awareness Quiz**: 22 multiple-choice questions across 6 topics with Next/Previous navigation, question navigator, automatic scoring, answer review with explanations, and database storage.
- **Progress & Reports**: Interactive Chart.js visualizations for quiz trends, 7-day water intake, meal distribution, and calorie trends.
- **About Us Page**: Project mission, objectives, and benefits for college students.

---

## Tech Stack

- **Frontend**: HTML5, CSS3, JavaScript (ES6+), Chart.js, Lucide Icons
- **Backend**: Python Flask, Werkzeug Security
- **Database**: SQLite (`instance/nutriware.db`)

---

## Project Structure

```text
NutriAware/
├── app.py
├── database.py
├── requirements.txt
├── README.md
├── instance/
│   └── nutriware.db
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── nutrition.html
│   ├── food_guide.html
│   ├── diet_planner.html
│   ├── tracker.html
│   ├── quiz.html
│   ├── results.html
│   ├── progress.html
│   └── about.html
└── static/
    ├── css/style.css
    ├── js/script.js
    └── images/
```

---

## Installation & Running Locally

### 1. Navigate to the Project Directory
```powershell
cd C:\Users\minum\.gemini\antigravity\scratch\NutriAware
```

### 2. Create and Activate a Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 4. Run the Application
```powershell
python app.py
```

The SQLite database (`instance/nutriware.db`) is automatically created and seeded on first startup (including 22 quiz questions and a demo student account).

Open your browser and visit:
`http://127.0.0.1:5000`

### Demo Student Account
- **Email**: `student@nutriaware.edu`
- **Password**: `HealthyLife123`

*(Or click **Demo Login** on the Login page, or register a brand-new student account.)*

---

## Testing Checklist

1. **Public Pages**: Visit `/`, `/nutrition`, `/food-guide`, `/diet-planner`, and `/about`; test food search/category filters and sample meal generator.
2. **Authentication**: Register a new student at `/register`, test invalid/duplicate validation, log out via confirmation modal, and log back in at `/login`.
3. **Habit Tracker**: Visit `/tracker`, log Breakfast/Lunch/Snacks/Dinner, add/subtract water glasses, delete a meal entry, and switch dates.
4. **Learning Progress**: On `/nutrition`, toggle **Mark as Learned** on nutrient topics and verify dashboard & progress checklist updates.
5. **Quiz & Reports**: Complete the 22-question quiz at `/quiz`, review score & explanations on `/quiz/results/<id>`, and inspect Chart.js graphs on `/progress`.

> **Disclaimer**: NutriAware is an educational nutrition awareness project for college students and does not provide medical advice or clinical prescriptions.
