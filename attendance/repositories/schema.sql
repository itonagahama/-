-- 出席管理システム データベース定義（基本設計書 8.3 テーブル一覧 準拠，15テーブル）
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS departments (
    department_id INTEGER PRIMARY KEY,
    name          VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS classes (
    class_id      INTEGER PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments(department_id),
    school_year   SMALLINT NOT NULL,
    grade         SMALLINT NOT NULL,
    class_name    VARCHAR(20) NOT NULL,
    UNIQUE (department_id, school_year, grade, class_name)
);

CREATE TABLE IF NOT EXISTS rooms (
    room_id INTEGER PRIMARY KEY,
    name    VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY,
    login_id      VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    name          VARCHAR(100) NOT NULL,
    role          VARCHAR(10)  NOT NULL CHECK (role IN ('student', 'teacher', 'admin')),
    is_active     BOOLEAN      NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS students (
    student_id VARCHAR(20) PRIMARY KEY,
    user_id    INTEGER NOT NULL UNIQUE REFERENCES users(user_id),
    class_id   INTEGER NOT NULL REFERENCES classes(class_id)
);

CREATE TABLE IF NOT EXISTS teachers (
    teacher_id INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL UNIQUE REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS cards (
    card_id        INTEGER PRIMARY KEY,
    student_id     VARCHAR(20) NOT NULL REFERENCES students(student_id),
    card_uid       VARCHAR(32) NOT NULL UNIQUE,
    status         VARCHAR(10) NOT NULL CHECK (status IN ('active', 'invalid')),
    registered_at  TIMESTAMP   NOT NULL,
    invalidated_at TIMESTAMP
);
-- 有効なカードは 1 人につき 1 枚まで
CREATE UNIQUE INDEX IF NOT EXISTS ux_cards_one_active
    ON cards(student_id) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS courses (
    course_id  INTEGER PRIMARY KEY,
    name       VARCHAR(200) NOT NULL,
    teacher_id INTEGER NOT NULL REFERENCES teachers(teacher_id),
    year       SMALLINT NOT NULL,
    term       VARCHAR(10) NOT NULL
);

CREATE TABLE IF NOT EXISTS course_sessions (
    session_id             INTEGER PRIMARY KEY,
    course_id              INTEGER NOT NULL REFERENCES courses(course_id),
    session_no             SMALLINT NOT NULL,
    held_date              DATE NOT NULL,
    start_time             TIME NOT NULL,
    second_half_start_time TIME,
    end_time               TIME NOT NULL,
    room_id                INTEGER NOT NULL REFERENCES rooms(room_id),
    status                 VARCHAR(10) NOT NULL DEFAULT 'scheduled'
                           CHECK (status IN ('scheduled', 'open', 'closed')),
    UNIQUE (course_id, session_no)
);

CREATE TABLE IF NOT EXISTS enrollments (
    student_id VARCHAR(20) NOT NULL REFERENCES students(student_id),
    course_id  INTEGER     NOT NULL REFERENCES courses(course_id),
    PRIMARY KEY (student_id, course_id)
);

CREATE TABLE IF NOT EXISTS attendances (
    student_id         VARCHAR(20) NOT NULL REFERENCES students(student_id),
    session_id         INTEGER     NOT NULL REFERENCES course_sessions(session_id),
    first_half_status  VARCHAR(11) NOT NULL DEFAULT 'pending',
    second_half_status VARCHAR(11),
    checked_at         TIMESTAMP,
    input_method       VARCHAR(10) NOT NULL CHECK (input_method IN ('card', 'manual', 'system')),
    PRIMARY KEY (student_id, session_id)
);

CREATE TABLE IF NOT EXISTS attendance_photos (
    photo_id   INTEGER PRIMARY KEY,
    student_id VARCHAR(20) NOT NULL,
    session_id INTEGER     NOT NULL,
    file_path  VARCHAR(500) NOT NULL,
    taken_at   TIMESTAMP NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    deleted_at TIMESTAMP,
    UNIQUE (student_id, session_id),
    FOREIGN KEY (student_id, session_id) REFERENCES attendances(student_id, session_id)
);

CREATE TABLE IF NOT EXISTS attendance_corrections (
    correction_id INTEGER PRIMARY KEY,
    student_id    VARCHAR(20) NOT NULL,
    session_id    INTEGER     NOT NULL,
    target_half   SMALLINT    NOT NULL CHECK (target_half IN (1, 2)),
    before_status VARCHAR(11) NOT NULL,
    after_status  VARCHAR(11) NOT NULL,
    reason        VARCHAR(500) NOT NULL,
    corrected_by  INTEGER NOT NULL REFERENCES users(user_id),
    corrected_at  TIMESTAMP NOT NULL,
    FOREIGN KEY (student_id, session_id) REFERENCES attendances(student_id, session_id)
);

CREATE TABLE IF NOT EXISTS operation_logs (
    log_id         INTEGER PRIMARY KEY,
    user_id        INTEGER REFERENCES users(user_id),
    operation_type VARCHAR(30) NOT NULL,
    detail         VARCHAR(500),
    operated_at    TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS system_settings (
    setting_key   VARCHAR(50)  PRIMARY KEY,
    setting_value VARCHAR(100) NOT NULL,
    description   VARCHAR(200),
    updated_at    TIMESTAMP NOT NULL
);
