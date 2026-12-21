"""各テーブルのリポジトリ."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .database import Database


class _Repo:
    def __init__(self, db: Database):
        self.db = db


# ---------------------------------------------------------------- マスタ
class DepartmentRepository(_Repo):
    def list(self):
        return self.db.fetchall("SELECT * FROM departments ORDER BY department_id")

    def add(self, name: str) -> int:
        return self.db.execute("INSERT INTO departments(name) VALUES (?)", (name,)).lastrowid


class ClassRepository(_Repo):
    def list(self):
        return self.db.fetchall(
            """SELECT c.*, d.name AS department_name FROM classes c
               JOIN departments d ON d.department_id = c.department_id
               ORDER BY c.school_year DESC, d.name, c.grade, c.class_name"""
        )

    def add(self, department_id: int, school_year: int, grade: int, class_name: str) -> int:
        return self.db.execute(
            "INSERT INTO classes(department_id, school_year, grade, class_name) VALUES (?,?,?,?)",
            (department_id, school_year, grade, class_name),
        ).lastrowid


class RoomRepository(_Repo):
    def list(self):
        return self.db.fetchall("SELECT * FROM rooms ORDER BY room_id")

    def get(self, room_id: int):
        return self.db.fetchone("SELECT * FROM rooms WHERE room_id = ?", (room_id,))

    def add(self, name: str) -> int:
        return self.db.execute("INSERT INTO rooms(name) VALUES (?)", (name,)).lastrowid


# ---------------------------------------------------------------- 利用者
class UserRepository(_Repo):
    def find_by_login_id(self, login_id: str):
        return self.db.fetchone("SELECT * FROM users WHERE login_id = ?", (login_id,))

    def get(self, user_id: int):
        return self.db.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))

    def add(self, login_id: str, password_hash: str, name: str, role: str) -> int:
        return self.db.execute(
            "INSERT INTO users(login_id, password_hash, name, role, is_active) VALUES (?,?,?,?,1)",
            (login_id, password_hash, name, role),
        ).lastrowid

    def set_active(self, user_id: int, active: bool) -> None:
        self.db.execute("UPDATE users SET is_active = ? WHERE user_id = ?", (int(active), user_id))

    def set_password_hash(self, user_id: int, password_hash: str) -> None:
        self.db.execute("UPDATE users SET password_hash = ? WHERE user_id = ?", (password_hash, user_id))

    def list_by_role(self, role: str):
        return self.db.fetchall("SELECT * FROM users WHERE role = ? ORDER BY login_id", (role,))


class StudentRepository(_Repo):
    _SELECT = """
        SELECT s.student_id, s.user_id, s.class_id, u.name, u.login_id, u.is_active,
               c.school_year, c.grade, c.class_name, d.name AS department_name
        FROM students s
        JOIN users u ON u.user_id = s.user_id
        JOIN classes c ON c.class_id = s.class_id
        JOIN departments d ON d.department_id = c.department_id
    """

    def get(self, student_id: str):
        return self.db.fetchone(self._SELECT + " WHERE s.student_id = ?", (student_id,))

    def find_by_user_id(self, user_id: int):
        return self.db.fetchone(self._SELECT + " WHERE s.user_id = ?", (user_id,))

    def list(self):
        return self.db.fetchall(self._SELECT + " ORDER BY s.student_id")

    def add(self, student_id: str, user_id: int, class_id: int) -> None:
        self.db.execute(
            "INSERT INTO students(student_id, user_id, class_id) VALUES (?,?,?)",
            (student_id, user_id, class_id),
        )

    def update_class(self, student_id: str, class_id: int) -> None:
        self.db.execute("UPDATE students SET class_id = ? WHERE student_id = ?", (class_id, student_id))


class TeacherRepository(_Repo):
    def find_by_user_id(self, user_id: int):
        return self.db.fetchone(
            """SELECT t.teacher_id, t.user_id, u.name FROM teachers t
               JOIN users u ON u.user_id = t.user_id WHERE t.user_id = ?""",
            (user_id,),
        )

    def list(self):
        return self.db.fetchall(
            """SELECT t.teacher_id, t.user_id, u.name, u.login_id FROM teachers t
               JOIN users u ON u.user_id = t.user_id ORDER BY t.teacher_id"""
        )

    def add(self, user_id: int) -> int:
        return self.db.execute("INSERT INTO teachers(user_id) VALUES (?)", (user_id,)).lastrowid


class CardRepository(_Repo):
    def find_by_uid(self, card_uid: str):
        return self.db.fetchone("SELECT * FROM cards WHERE card_uid = ?", (card_uid,))

    def find_active_by_student(self, student_id: str):
        return self.db.fetchone(
            "SELECT * FROM cards WHERE student_id = ? AND status = 'active'", (student_id,)
        )

    def list_by_student(self, student_id: str):
        return self.db.fetchall(
            "SELECT * FROM cards WHERE student_id = ? ORDER BY registered_at DESC", (student_id,)
        )

    def add(self, student_id: str, card_uid: str, registered_at: str) -> int:
        return self.db.execute(
            "INSERT INTO cards(student_id, card_uid, status, registered_at) VALUES (?,?, 'active', ?)",
            (student_id, card_uid, registered_at),
        ).lastrowid

    def invalidate(self, card_id: int, invalidated_at: str) -> None:
        self.db.execute(
            "UPDATE cards SET status = 'invalid', invalidated_at = ? WHERE card_id = ?",
            (invalidated_at, card_id),
        )


# ---------------------------------------------------------------- 講義
class CourseRepository(_Repo):
    _SELECT = """
        SELECT co.*, u.name AS teacher_name FROM courses co
        JOIN teachers t ON t.teacher_id = co.teacher_id
        JOIN users u ON u.user_id = t.user_id
    """

    def get(self, course_id: int):
        return self.db.fetchone(self._SELECT + " WHERE co.course_id = ?", (course_id,))

    def list(self):
        return self.db.fetchall(self._SELECT + " ORDER BY co.year DESC, co.term, co.name")

    def list_by_teacher(self, teacher_id: int):
        return self.db.fetchall(
            self._SELECT + " WHERE co.teacher_id = ? ORDER BY co.year DESC, co.term, co.name", (teacher_id,)
        )

    def list_by_student(self, student_id: str):
        return self.db.fetchall(
            self._SELECT
            + """ JOIN enrollments e ON e.course_id = co.course_id
                  WHERE e.student_id = ? ORDER BY co.year DESC, co.term, co.name""",
            (student_id,),
        )

    def add(self, name: str, teacher_id: int, year: int, term: str) -> int:
        return self.db.execute(
            "INSERT INTO courses(name, teacher_id, year, term) VALUES (?,?,?,?)",
            (name, teacher_id, year, term),
        ).lastrowid


class SessionRepository(_Repo):
    _SELECT = """
        SELECT cs.*, co.name AS course_name, co.teacher_id, r.name AS room_name
        FROM course_sessions cs
        JOIN courses co ON co.course_id = cs.course_id
        JOIN rooms r ON r.room_id = cs.room_id
    """

    def get(self, session_id: int):
        return self.db.fetchone(self._SELECT + " WHERE cs.session_id = ?", (session_id,))

    def list_by_course(self, course_id: int):
        return self.db.fetchall(
            self._SELECT + " WHERE cs.course_id = ? ORDER BY cs.session_no", (course_id,)
        )

    def list_on_date(self, held_date: date, teacher_id: int | None = None):
        sql = self._SELECT + " WHERE cs.held_date = ?"
        params: list = [held_date.isoformat()]
        if teacher_id is not None:
            sql += " AND co.teacher_id = ?"
            params.append(teacher_id)
        return self.db.fetchall(sql + " ORDER BY cs.start_time", tuple(params))

    def list_for_student_between(self, student_id: str, start: date, end: date):
        return self.db.fetchall(
            self._SELECT
            + """ JOIN enrollments e ON e.course_id = cs.course_id
                  WHERE e.student_id = ? AND cs.held_date BETWEEN ? AND ?
                  ORDER BY cs.held_date, cs.start_time""",
            (student_id, start.isoformat(), end.isoformat()),
        )

    def find_open_in_room(self, room_id: int):
        return self.db.fetchall(
            self._SELECT + " WHERE cs.room_id = ? AND cs.status = 'open' ORDER BY cs.start_time",
            (room_id,),
        )

    def next_session_no(self, course_id: int) -> int:
        row = self.db.fetchone(
            "SELECT COALESCE(MAX(session_no), 0) + 1 AS n FROM course_sessions WHERE course_id = ?",
            (course_id,),
        )
        return row["n"]

    def add(self, course_id, session_no, held_date, start_time, second_half_start_time, end_time, room_id) -> int:
        return self.db.execute(
            """INSERT INTO course_sessions(course_id, session_no, held_date, start_time,
                   second_half_start_time, end_time, room_id, status)
               VALUES (?,?,?,?,?,?,?, 'scheduled')""",
            (course_id, session_no, held_date, start_time, second_half_start_time, end_time, room_id),
        ).lastrowid

    def set_status(self, session_id: int, status: str) -> None:
        self.db.execute("UPDATE course_sessions SET status = ? WHERE session_id = ?", (status, session_id))


class EnrollmentRepository(_Repo):
    def list_students(self, course_id: int):
        return self.db.fetchall(
            """SELECT s.student_id, u.name FROM enrollments e
               JOIN students s ON s.student_id = e.student_id
               JOIN users u ON u.user_id = s.user_id
               WHERE e.course_id = ? ORDER BY s.student_id""",
            (course_id,),
        )

    def exists(self, student_id: str, course_id: int) -> bool:
        return self.db.fetchone(
            "SELECT 1 FROM enrollments WHERE student_id = ? AND course_id = ?", (student_id, course_id)
        ) is not None

    def add(self, student_id: str, course_id: int) -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO enrollments(student_id, course_id) VALUES (?,?)", (student_id, course_id)
        )

    def remove(self, student_id: str, course_id: int) -> None:
        self.db.execute("DELETE FROM enrollments WHERE student_id = ? AND course_id = ?", (student_id, course_id))


# ---------------------------------------------------------------- 出欠
class AttendanceRepository(_Repo):
    _SELECT = """
        SELECT a.*, u.name AS student_name, p.photo_id, p.deleted_at AS photo_deleted_at
        FROM attendances a
        JOIN students s ON s.student_id = a.student_id
        JOIN users u ON u.user_id = s.user_id
        LEFT JOIN attendance_photos p ON p.student_id = a.student_id AND p.session_id = a.session_id
    """

    def get(self, student_id: str, session_id: int):
        return self.db.fetchone(
            self._SELECT + " WHERE a.student_id = ? AND a.session_id = ?", (student_id, session_id)
        )

    def list_by_session(self, session_id: int):
        return self.db.fetchall(self._SELECT + " WHERE a.session_id = ? ORDER BY a.student_id", (session_id,))

    def list_by_student_course(self, student_id: str, course_id: int):
        return self.db.fetchall(
            """SELECT a.*, cs.session_no, cs.held_date, cs.start_time, cs.second_half_start_time,
                      cs.end_time, cs.status AS session_status
               FROM attendances a JOIN course_sessions cs ON cs.session_id = a.session_id
               WHERE a.student_id = ? AND cs.course_id = ?
               ORDER BY cs.held_date DESC, cs.session_no DESC""",
            (student_id, course_id),
        )

    def list_by_course(self, course_id: int):
        return self.db.fetchall(
            """SELECT a.* FROM attendances a JOIN course_sessions cs ON cs.session_id = a.session_id
               WHERE cs.course_id = ?""",
            (course_id,),
        )

    def create_pending(self, student_id: str, session_id: int, consecutive: bool) -> None:
        """受付開始時の初期行（未判定）を作成する。既にあれば何もしない."""
        self.db.execute(
            """INSERT OR IGNORE INTO attendances(student_id, session_id, first_half_status,
                   second_half_status, checked_at, input_method)
               VALUES (?, ?, 'pending', ?, NULL, 'system')""",
            (student_id, session_id, "pending" if consecutive else None),
        )

    def record_checkin(self, student_id, session_id, first, second, checked_at, input_method) -> bool:
        """打刻を記録する。打刻は1回のみなので、未打刻の行だけを更新する（重複登録防止）."""
        cur = self.db.execute(
            """UPDATE attendances SET first_half_status = ?, second_half_status = ?,
                   checked_at = ?, input_method = ?
               WHERE student_id = ? AND session_id = ? AND checked_at IS NULL""",
            (first, second, checked_at, input_method, student_id, session_id),
        )
        return cur.rowcount == 1

    def update_status(self, student_id: str, session_id: int, half: int, status: str, input_method: str) -> None:
        column = "first_half_status" if half == 1 else "second_half_status"
        self.db.execute(
            f"UPDATE attendances SET {column} = ?, input_method = ? WHERE student_id = ? AND session_id = ?",
            (status, input_method, student_id, session_id),
        )

    def finalize_pending(self, session_id: int) -> int:
        """出欠確定: 未判定の時限のみ欠席にする。教師等が確定した区分は保持する."""
        n1 = self.db.execute(
            """UPDATE attendances SET first_half_status = 'absent'
               WHERE session_id = ? AND first_half_status = 'pending'""",
            (session_id,),
        ).rowcount
        n2 = self.db.execute(
            """UPDATE attendances SET second_half_status = 'absent'
               WHERE session_id = ? AND second_half_status = 'pending'""",
            (session_id,),
        ).rowcount
        return n1 + n2


class PhotoRepository(_Repo):
    def get(self, photo_id: int):
        return self.db.fetchone("SELECT * FROM attendance_photos WHERE photo_id = ?", (photo_id,))

    def find(self, student_id: str, session_id: int):
        return self.db.fetchone(
            "SELECT * FROM attendance_photos WHERE student_id = ? AND session_id = ?", (student_id, session_id)
        )

    def add(self, student_id, session_id, file_path, taken_at, expires_at) -> int:
        return self.db.execute(
            """INSERT INTO attendance_photos(student_id, session_id, file_path, taken_at, expires_at)
               VALUES (?,?,?,?,?)""",
            (student_id, session_id, file_path, taken_at, expires_at),
        ).lastrowid

    def list_expired(self, now: str):
        return self.db.fetchall(
            "SELECT * FROM attendance_photos WHERE deleted_at IS NULL AND expires_at <= ?", (now,)
        )

    def mark_deleted(self, photo_id: int, deleted_at: str) -> None:
        self.db.execute("UPDATE attendance_photos SET deleted_at = ? WHERE photo_id = ?", (deleted_at, photo_id))


class CorrectionRepository(_Repo):
    def add(self, student_id, session_id, target_half, before, after, reason, corrected_by, corrected_at) -> int:
        return self.db.execute(
            """INSERT INTO attendance_corrections(student_id, session_id, target_half, before_status,
                   after_status, reason, corrected_by, corrected_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (student_id, session_id, target_half, before, after, reason, corrected_by, corrected_at),
        ).lastrowid

    def list_for(self, student_id: str, session_id: int):
        return self.db.fetchall(
            """SELECT c.*, u.name AS corrected_by_name FROM attendance_corrections c
               JOIN users u ON u.user_id = c.corrected_by
               WHERE c.student_id = ? AND c.session_id = ?
               ORDER BY c.corrected_at DESC, c.correction_id DESC""",
            (student_id, session_id),
        )


class OperationLogRepository(_Repo):
    def add(self, user_id: int | None, operation_type: str, detail: str | None, operated_at: str) -> int:
        return self.db.execute(
            "INSERT INTO operation_logs(user_id, operation_type, detail, operated_at) VALUES (?,?,?,?)",
            (user_id, operation_type, detail, operated_at),
        ).lastrowid

    def list_recent(self, limit: int = 200):
        return self.db.fetchall(
            """SELECT l.*, u.name AS user_name FROM operation_logs l
               LEFT JOIN users u ON u.user_id = l.user_id
               ORDER BY l.operated_at DESC, l.log_id DESC LIMIT ?""",
            (limit,),
        )


class SettingRepository(_Repo):
    def get(self, key: str):
        return self.db.fetchone("SELECT * FROM system_settings WHERE setting_key = ?", (key,))

    def list(self):
        return self.db.fetchall("SELECT * FROM system_settings ORDER BY setting_key")

    def upsert(self, key: str, value: str, description: str | None, updated_at: str) -> None:
        self.db.execute(
            """INSERT INTO system_settings(setting_key, setting_value, description, updated_at)
               VALUES (?,?,?,?)
               ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value,
                   updated_at = excluded.updated_at""",
            (key, value, description, updated_at),
        )


@dataclass
class Repositories:
    """全リポジトリをまとめて保持し、サービス層へ注入する."""

    db: Database

    def __post_init__(self):
        db = self.db
        self.departments = DepartmentRepository(db)
        self.classes = ClassRepository(db)
        self.rooms = RoomRepository(db)
        self.users = UserRepository(db)
        self.students = StudentRepository(db)
        self.teachers = TeacherRepository(db)
        self.cards = CardRepository(db)
        self.courses = CourseRepository(db)
        self.sessions = SessionRepository(db)
        self.enrollments = EnrollmentRepository(db)
        self.attendances = AttendanceRepository(db)
        self.photos = PhotoRepository(db)
        self.corrections = CorrectionRepository(db)
        self.logs = OperationLogRepository(db)
        self.settings = SettingRepository(db)
