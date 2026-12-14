"""Flask application for SmartAttend AI Virtual Classroom Attendance System."""

from __future__ import annotations

import csv
import io
import os
import re
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from backend import database as db
from backend import face_engine

load_dotenv(db.BASE_DIR / ".env")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv(
    "FLASK_SECRET_KEY", "smartattend-college-minor-project-secret"
)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25 MB

_db_initialized = False
_db_error: str | None = None


def _ensure_db_ready() -> tuple[bool, str | None]:
    global _db_initialized, _db_error
    if _db_initialized:
        return True, None
    try:
        db.init_db()
        _db_initialized = True
        _db_error = None
        return True, None
    except Exception as exc:
        _db_error = str(exc)
        return False, _db_error


# Initialize once at startup if MySQL is already running
_ensure_db_ready()


@app.before_request
def load_logged_in_user():
    if request.endpoint in {"static", "health_check"}:
        return None

    ready, err = _ensure_db_ready()
    if not ready:
        if request.path.startswith("/api/"):
            return (
                jsonify(
                    {
                        "error": (
                            f"MySQL connection failed: {err}. "
                            "Check MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD in .env."
                        )
                    }
                ),
                503,
            )
        return render_template("db_error.html", error=err), 503

    user_id = session.get("user_id")
    g.user = db.get_user(int(user_id)) if user_id else None
    if user_id and g.user is None:
        session.clear()
    return None


@app.context_processor
def inject_user():
    return {"current_user": getattr(g, "user", None)}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("login_page"))
        return view(*args, **kwargs)

    return wrapped


def teacher_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("login_page"))
        if g.user["role"] != "teacher":
            if request.path.startswith("/api/"):
                return jsonify({"error": "Teacher access required."}), 403
            return redirect(url_for("classroom_page"))
        return view(*args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Authentication Pages & API
# ---------------------------------------------------------------------------

@app.route("/login")
def login_page():
    if g.user is not None:
        return redirect(url_for("classroom_page"))
    return render_template("login.html", active_page="login")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login_page"))


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    user = db.authenticate_user(email, password)
    if not user:
        return jsonify({"error": "Invalid email or password."}), 401

    session.clear()
    session["user_id"] = user["id"]
    return jsonify({"user": user})


@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip()
    password = data.get("password") or ""
    role = (data.get("role") or "teacher").strip().lower()
    department = (data.get("department") or "Computer Science").strip()
    roll_no = (data.get("roll_no") or "").strip() or None

    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required."}), 400
    if len(password) < 4:
        return jsonify({"error": "Password must be at least 4 characters."}), 400
    if role == "student" and not roll_no:
        return jsonify({"error": "Roll Number is required for student accounts."}), 400

    try:
        user = db.create_user(
            name=name,
            email=email,
            password=password,
            role=role,
            department=department,
            roll_no=roll_no,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    session.clear()
    session["user_id"] = user["id"]
    return jsonify({"user": user})


# ---------------------------------------------------------------------------
# Web Pages
# ---------------------------------------------------------------------------

@app.route("/")
@login_required
def classroom_page():
    return render_template("index.html", active_page="classroom")


@app.route("/enroll")
@teacher_required
def enroll_page():
    return render_template("enroll.html", active_page="enroll")


@app.route("/dashboard")
@login_required
def dashboard_page():
    return render_template("dashboard.html", active_page="dashboard")


# ---------------------------------------------------------------------------
# Classroom Sessions API (Per Teacher & Subject)
# ---------------------------------------------------------------------------

@app.route("/api/sessions", methods=["GET"])
@login_required
def api_list_sessions():
    subject_filter = (request.args.get("subject") or "").strip() or None

    if g.user["role"] == "teacher":
        teacher_id = g.user["id"]
        sessions = db.list_sessions(teacher_id=teacher_id, subject=subject_filter)
        if not sessions and not subject_filter:
            default_session = db.get_or_create_session(
                teacher_id=teacher_id, subject="AI & Machine Learning"
            )
            sessions = [default_session]
        subjects = db.list_teacher_subjects(teacher_id)
        return jsonify({"sessions": sessions, "subjects": subjects})

    # Students can view & join sessions created by any teacher
    sessions = db.list_sessions(subject=subject_filter)
    subjects = sorted({s["subject"] for s in sessions})
    return jsonify({"sessions": sessions, "subjects": subjects})


@app.route("/api/sessions", methods=["POST"])
@teacher_required
def api_create_session():
    data = request.get_json(silent=True) or {}
    subject = (data.get("subject") or "").strip() or "AI & Machine Learning"
    session_date = (data.get("session_date") or "").strip() or None

    sess = db.get_or_create_session(
        teacher_id=g.user["id"],
        subject=subject,
        session_date=session_date,
    )
    subjects = db.list_teacher_subjects(g.user["id"])
    return jsonify({"session": sess, "subjects": subjects})


# ---------------------------------------------------------------------------
# Student Enrollment & Model Training API (Teacher Only)
# ---------------------------------------------------------------------------

@app.route("/api/students", methods=["GET"])
@login_required
def api_list_students():
    return jsonify({"students": db.list_students()})


@app.route("/api/students/enroll", methods=["POST"])
@teacher_required
def api_enroll_student():
    data = request.get_json(silent=True) or {}
    roll_no = (data.get("roll_no") or "").strip()
    name = (data.get("name") or "").strip()
    department = (data.get("department") or "Computer Science").strip()
    email = (data.get("email") or "").strip()
    images = data.get("images") or []

    if not roll_no or not name:
        return jsonify({"error": "Roll Number and Student Name are required."}), 400
    if not images:
        return jsonify({"error": "Please capture or upload at least one face image."}), 400

    student = db.create_or_get_student(
        roll_no=roll_no,
        name=name,
        department=department,
        email=email,
    )

    saved_count, total_samples = face_engine.save_face_samples(student["id"], images)
    if saved_count == 0:
        if student["sample_count"] == 0:
            db.delete_student(student["id"])
        return (
            jsonify(
                {
                    "error": (
                        "No clear face detected in the provided frames. "
                        "Please ensure good lighting and look directly at the camera."
                    )
                }
            ),
            400,
        )

    db.update_student_sample_count(student["id"], total_samples)
    train_result = face_engine.train_model()
    updated_student = db.get_student(student["id"])

    return jsonify(
        {
            "student": updated_student,
            "saved_count": saved_count,
            "total_samples": total_samples,
            "training": train_result,
        }
    )


@app.route("/api/students/<int:student_id>", methods=["DELETE"])
@teacher_required
def api_delete_student(student_id: int):
    deleted = db.delete_student(student_id)
    if not deleted:
        return jsonify({"error": "Student not found."}), 404

    face_engine.delete_student_samples(student_id)
    train_result = face_engine.train_model()
    return jsonify({"deleted": True, "training": train_result})


@app.route("/api/train", methods=["POST"])
@teacher_required
def api_train_model():
    result = face_engine.train_model()
    return jsonify(result)


# ---------------------------------------------------------------------------
# AI Attendance & Reporting API
# ---------------------------------------------------------------------------

@app.route("/api/attendance/recognize", methods=["POST"])
@login_required
def api_recognize_attendance():
    data = request.get_json(silent=True) or {}
    image_b64 = data.get("image")
    session_id = data.get("session_id")
    subject = (data.get("subject") or "AI & Machine Learning").strip()

    if not image_b64:
        return jsonify({"error": "Missing frame image."}), 400

    if not session_id:
        if g.user["role"] == "teacher":
            sess = db.get_or_create_session(g.user["id"], subject)
            session_id = sess["id"]
        else:
            return jsonify({"error": "Please select an active class session first."}), 400

    sess = db.get_session(int(session_id))
    if not sess:
        return jsonify({"error": "Classroom session not found."}), 404

    analysis = face_engine.analyze_frame(image_b64)
    marked_students: list[dict] = []

    for det in analysis["detections"]:
        if det["recognized"] and det["student_id"] is not None:
            record = db.record_ai_attendance(
                session_id=int(session_id),
                student_id=int(det["student_id"]),
                attentive=bool(det["attentive"]),
                confidence=float(det["confidence"]),
            )
            marked_students.append(
                {
                    "student_id": det["student_id"],
                    "roll_no": det["roll_no"],
                    "name": det["name"],
                    "attentive": det["attentive"],
                    "confidence": det["confidence"],
                    "record": record,
                }
            )

    return jsonify(
        {
            "session_id": int(session_id),
            "frame_width": analysis["frame_width"],
            "frame_height": analysis["frame_height"],
            "model_ready": analysis["model_ready"],
            "detections": analysis["detections"],
            "marked": marked_students,
        }
    )


@app.route("/api/attendance/report", methods=["GET"])
@login_required
def api_attendance_report():
    session_id_raw = request.args.get("session_id")
    if session_id_raw:
        sess = db.get_session(int(session_id_raw))
        if not sess:
            return jsonify({"error": "Session not found."}), 404
        if g.user["role"] == "teacher" and sess["teacher_id"] != g.user["id"]:
            return jsonify({"error": "Access denied for another teacher's class."}), 403
        session_id = sess["id"]
    elif g.user["role"] == "teacher":
        sess = db.get_or_create_session(g.user["id"], "AI & Machine Learning")
        session_id = sess["id"]
    else:
        return jsonify({"error": "session_id is required."}), 400

    rows = db.get_session_attendance_report(session_id)
    total = len(rows)
    present = sum(1 for r in rows if r["status"] == "Present")
    absent = total - present
    att_values = [r["attention_pct"] for r in rows if r["total_checks"] > 0]
    avg_attention = round(sum(att_values) / len(att_values), 1) if att_values else 0.0

    return jsonify(
        {
            "session": sess,
            "session_id": session_id,
            "summary": {
                "total_students": total,
                "present_count": present,
                "absent_count": absent,
                "avg_attention": avg_attention,
            },
            "records": rows,
        }
    )


@app.route("/api/attendance/my-history", methods=["GET"])
@login_required
def api_my_attendance_history():
    roll_no = g.user.get("roll_no") or ""
    if not roll_no:
        return jsonify({"records": []})
    return jsonify({"records": db.get_student_attendance_history(roll_no)})


@app.route("/api/attendance/manual", methods=["POST"])
@teacher_required
def api_manual_attendance():
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    student_id = data.get("student_id")
    status = data.get("status", "Present")

    if not session_id or not student_id:
        return jsonify({"error": "session_id and student_id are required."}), 400

    sess = db.get_session(int(session_id))
    if not sess or sess["teacher_id"] != g.user["id"]:
        return jsonify({"error": "You can only update attendance for your own classes."}), 403

    record = db.set_manual_attendance(
        session_id=int(session_id),
        student_id=int(student_id),
        status=str(status),
    )
    return jsonify({"record": record})


@app.route("/api/attendance/export", methods=["GET"])
@teacher_required
def api_export_csv():
    session_id_raw = request.args.get("session_id")
    if session_id_raw:
        sess = db.get_session(int(session_id_raw))
        if not sess or sess["teacher_id"] != g.user["id"]:
            return jsonify({"error": "Session not found or access denied."}), 403
    else:
        sess = db.get_or_create_session(g.user["id"], "AI & Machine Learning")

    rows = db.get_session_attendance_report(sess["id"])

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Teacher",
            "Subject",
            "Date",
            "Roll No",
            "Student Name",
            "Department",
            "Status",
            "First Seen",
            "Last Seen",
            "Attention (%)",
            "AI Checks",
            "Avg Confidence (%)",
            "Marked By",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                sess["teacher_name"],
                sess["subject"],
                sess["session_date"],
                r["roll_no"],
                r["name"],
                r["department"],
                r["status"],
                r["first_seen"],
                r["last_seen"],
                r["attention_pct"],
                r["total_checks"],
                r["confidence"],
                r["source"],
            ]
        )

    safe_subj = re.sub(r"[^a-zA-Z0-9_-]+", "_", sess["subject"]).strip("_")
    filename = f"attendance_{safe_subj}_{sess['session_date']}.csv"

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------------------------
# Virtual Classroom Chat API
# ---------------------------------------------------------------------------

@app.route("/api/chat", methods=["GET"])
@login_required
def api_get_chat():
    session_id = request.args.get("session_id")
    if not session_id:
        return jsonify({"messages": []})
    return jsonify({"messages": db.list_chat_messages(int(session_id))})


@app.route("/api/chat", methods=["POST"])
@login_required
def api_post_chat():
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    sender = (data.get("sender") or g.user["name"]).strip()
    message = (data.get("message") or "").strip()

    if not message:
        return jsonify({"error": "Message cannot be empty."}), 400
    if not session_id:
        return jsonify({"error": "session_id is required."}), 400

    msg = db.add_chat_message(int(session_id), sender, message)
    return jsonify({"message": msg})


@app.route("/health")
def health_check():
    ready, err = _ensure_db_ready()
    return jsonify({"status": "ok", "db_ready": ready, "db_error": err}), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
