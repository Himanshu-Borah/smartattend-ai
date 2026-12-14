# SmartAttend AI — Virtual Classroom Attendance System

A website-based **AI Virtual Classroom Attendance System** built with **Python (Flask)**, **OpenCV (Haar Cascade & LBPH Face Recognition)**, **MySQL**, and a responsive **HTML/CSS/JavaScript** web interface. Designed for a college minor project with multi-teacher support, per-subject attendance tracking, and login/registration.

---

## Key Features

1. **Login & Registration (`/login`)**
   - Separate **Teacher** and **Student** accounts stored in MySQL (`users` table) with hashed passwords.
   - Built-in demo accounts (auto-seeded on first run):
     - **Teacher 1:** `prof.sharma@college.edu` / `teacher123`
     - **Teacher 2:** `prof.verma@college.edu` / `teacher123`
     - **Student:** `student@college.edu` / `student123`

2. **Live Virtual Classroom (`/`)**
   - Teachers can **type any subject name** (e.g., `DBMS`, `Operating Systems`, `AI & Machine Learning`) and choose a date so every teacher's classes are stored separately in MySQL.
   - Students can log in, select an active teacher/subject class, and verify their attendance via webcam.
   - Real-time AI bounding-box overlay with **LBPH Face Recognition** and **Eye-Attention Check** (`Attentive` vs `Eyes Away`).
   - Live **Marked Present** list and **Classroom Chat & Raise Hand**.

3. **Student Enrollment (`/enroll` — Teacher Only)**
   - Register students with Roll Number, Name, Department, and Email.
   - Capture 8 face samples via webcam or upload photo files and automatically retrain `data/trainer.yml`.

4. **Attendance Dashboard (`/dashboard`)**
   - **Teachers:** Filter by your own subjects and sessions, view KPIs (Total, Present, Absent, Avg. Attention %), manually toggle Present/Absent, and **Export CSV**.
   - **Students:** View personal **My Attendance History** across all teachers and subjects.

---

## Tech Stack

- **Backend:** Python 3, Flask, PyMySQL, python-dotenv
- **AI / Computer Vision:** OpenCV (`opencv-contrib-python` — Haar Cascade + LBPH Face Recognizer)
- **Database:** MySQL 8 (`smartattend_db`)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript + HTML5 Canvas

---

## MySQL Setup

1. Make sure **MySQL Server** is running on your computer (e.g., Windows `MySQL80` service or XAMPP).
2. Open `.env` inside the project folder and set your MySQL credentials:
   ```env
   MYSQL_HOST=127.0.0.1
   MYSQL_PORT=3306
   MYSQL_USER=root
   MYSQL_PASSWORD=your_mysql_password
   MYSQL_DB=smartattend_db
   FLASK_SECRET_KEY=smartattend-college-minor-project-secret-2026
   ```
3. You do **not** need to create tables manually — the app automatically creates `smartattend_db` and all tables on startup! *(The full SQL script is also provided in `schema.sql` if you want to inspect or run it in MySQL Workbench.)*

---

## How to Run (Windows PowerShell)

1. Open PowerShell in the project folder:
   ```powershell
   cd C:\Users\LENOVO\.gemini\antigravity\scratch\ai-virtual-classroom-attendance
   ```
2. Start the Flask server:
   ```powershell
   .\venv\Scripts\python.exe app.py
   ```
3. Open your browser to `http://127.0.0.1:5000` (it will redirect to `/login`).

---

## Cloud Deployment (Render / Railway)

The repository includes `Procfile`, `render.yaml`, `.gitignore`, and cloud-ready `requirements.txt` (`gunicorn` + `opencv-contrib-python-headless`).

1. **Provision a MySQL database** (e.g., Railway MySQL, Aiven, or TiDB Cloud).
2. **Set environment variables** in your Render/Railway dashboard:
   - `FLASK_SECRET_KEY`: a strong random secret string
   - Either `MYSQL_URL` (`mysql://user:password@host:port/database`) **or** discrete `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB` (plus `MYSQL_SSL=true` if your provider requires TLS).
3. **Start Command** (auto-detected from `Procfile`):
   ```bash
   gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
   ```
4. **Health Check Path:** `/health`

> **Note:** On free cloud tiers with ephemeral storage, enrolled face samples and `data/trainer.yml` reset on redeploy unless you attach a persistent volume mounted at `/opt/render/project/src/data` (or `/app/data`).
