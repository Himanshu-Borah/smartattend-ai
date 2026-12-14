-- MySQL Schema for SmartAttend AI Virtual Classroom Attendance System
-- Note: The Flask app automatically creates this database & tables on startup,
-- or you can run this script manually in MySQL Workbench / CLI.

CREATE DATABASE IF NOT EXISTS smartattend_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE smartattend_db;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('teacher', 'student') NOT NULL DEFAULT 'teacher',
    department VARCHAR(120) NOT NULL DEFAULT 'Computer Science',
    roll_no VARCHAR(50) NULL,
    created_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS students (
    id INT AUTO_INCREMENT PRIMARY KEY,
    roll_no VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    department VARCHAR(120) NOT NULL DEFAULT 'Computer Science',
    email VARCHAR(150) NOT NULL DEFAULT '',
    sample_count INT NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    teacher_id INT NOT NULL,
    subject VARCHAR(150) NOT NULL,
    session_date DATE NOT NULL,
    started_at DATETIME NOT NULL,
    CONSTRAINT fk_sessions_teacher
        FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE KEY uq_teacher_subject_date (teacher_id, subject, session_date)
);

CREATE TABLE IF NOT EXISTS attendance (
    id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT NOT NULL,
    student_id INT NOT NULL,
    status ENUM('Present', 'Absent') NOT NULL DEFAULT 'Present',
    first_seen DATETIME NOT NULL,
    last_seen DATETIME NOT NULL,
    total_checks INT NOT NULL DEFAULT 1,
    attentive_checks INT NOT NULL DEFAULT 1,
    confidence DOUBLE NOT NULL DEFAULT 0.0,
    source ENUM('AI', 'Manual') NOT NULL DEFAULT 'AI',
    CONSTRAINT fk_attendance_session
        FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE,
    CONSTRAINT fk_attendance_student
        FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
    UNIQUE KEY uq_session_student (session_id, student_id)
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT NOT NULL,
    sender VARCHAR(120) NOT NULL,
    message TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT fk_chat_session
        FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);
