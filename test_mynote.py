"""Kiểm thử tự động cho ứng dụng MyNote (TC01–TC12).

Sử dụng lớp giả lập FakeDB trong bộ nhớ để kiểm tra tầng Repo và Controller
(xác thực, CRUD ghi chú, tìm kiếm/lọc, quyền sở hữu user_id, xử lý lỗi CSDL
và kiểm tra ObjectId hợp lệ) mà không cần phụ thuộc mạng.
"""

from __future__ import annotations

import copy
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bson import ObjectId
from pymongo.errors import DuplicateKeyError, PyMongoError

from config import COL_NOTES, COL_USERS
from controllers.auth_controller import AuthController
from controllers.note_controller import NoteController
from database import note_repo, user_repo


def _match_query(doc: dict, query: dict) -> bool:
    for key, expected in query.items():
        if key == "$or":
            if not any(_match_query(doc, branch) for branch in expected):
                return False
        elif isinstance(expected, dict) and "$regex" in expected:
            pattern = expected["$regex"]
            flags = re.IGNORECASE if "i" in expected.get("$options", "") else 0
            if not re.search(pattern, str(doc.get(key, "")), flags):
                return False
        else:
            if doc.get(key) != expected:
                return False
    return True


class _FakeCursor:
    def __init__(self, docs: list[dict]):
        self._docs = docs

    def sort(self, field: str, direction: int) -> "_FakeCursor":
        self._docs.sort(key=lambda d: d.get(field), reverse=(direction < 0))
        return self

    def __iter__(self):
        return iter(self._docs)


class FakeCollection:
    """Mô phỏng collection PyMongo trong bộ nhớ."""

    def __init__(self, unique_field: str | None = None):
        self._docs: list[dict] = []
        self._unique_field = unique_field

    def insert_one(self, doc: dict):
        record = copy.deepcopy(doc)
        if "_id" not in record:
            record["_id"] = ObjectId()
        if self._unique_field:
            val = record.get(self._unique_field)
            if any(d.get(self._unique_field) == val for d in self._docs):
                raise DuplicateKeyError(f"Duplicate value for {self._unique_field}: {val}")
        self._docs.append(record)
        return SimpleNamespace(inserted_id=record["_id"])

    def find_one(self, query: dict) -> dict | None:
        for doc in self._docs:
            if _match_query(doc, query):
                return copy.deepcopy(doc)
        return None

    def find(self, query: dict) -> _FakeCursor:
        matched = [copy.deepcopy(d) for d in self._docs if _match_query(d, query)]
        return _FakeCursor(matched)

    def update_one(self, query: dict, update: dict):
        for doc in self._docs:
            if _match_query(doc, query):
                if "$set" in update:
                    doc.update(copy.deepcopy(update["$set"]))
                return SimpleNamespace(matched_count=1, modified_count=1)
        return SimpleNamespace(matched_count=0, modified_count=0)

    def delete_one(self, query: dict):
        for idx, doc in enumerate(self._docs):
            if _match_query(doc, query):
                del self._docs[idx]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)


class FakeDB:
    """Mô phỏng đối tượng Database với hai collection users và notes."""

    def __init__(self):
        self._collections = {
            COL_USERS: FakeCollection(unique_field="username"),
            COL_NOTES: FakeCollection(),
        }

    def __getitem__(self, name: str) -> FakeCollection:
        return self._collections[name]


class TestMyNote(unittest.TestCase):
    def setUp(self):
        self.fake_db = FakeDB()
        AuthController.logout()
        self._patch_user_db = patch("database.user_repo.get_db", return_value=self.fake_db)
        self._patch_note_db = patch("database.note_repo.get_db", return_value=self.fake_db)
        self._patch_user_db.start()
        self._patch_note_db.start()

    def tearDown(self):
        AuthController.logout()
        self._patch_user_db.stop()
        self._patch_note_db.stop()

    def _create_user_and_login(self, username: str, fullname: str, password: str = "Secret123"):
        ok, err = AuthController.register(username, fullname, password, password)
        self.assertTrue(ok, err)
        user, err = AuthController.login(username, password)
        self.assertIsNotNone(user, err)
        return user

    # ── TC01 (FR01 / UC01): Đăng ký hợp lệ ──────────────────────────────────
    def test_tc01_register_success(self):
        ok, err = AuthController.register("Alice_01", "Nguyen Alice", "Secret123", "Secret123")
        self.assertEqual((ok, err), (True, ""))
        stored = user_repo.find_by_username("alice_01")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["username"], "alice_01")
        self.assertTrue(stored["password_hash"].startswith("$2"))

    # ── TC02 (FR01 / UC01): Đăng ký trùng tên đăng nhập ────────────────────
    def test_tc02_register_duplicate_username(self):
        ok, _ = AuthController.register("alice", "Alice Mot", "Secret123", "Secret123")
        self.assertTrue(ok)
        ok_dup, err_dup = AuthController.register("ALICE", "Khac", "Secret123", "Secret123")
        self.assertFalse(ok_dup)
        self.assertEqual(err_dup, "Tên đăng nhập đã tồn tại.")

    # ── TC03 (FR01 / UC01): Nhập sai 5 mẫu đăng ký ─────────────────────────
    def test_tc03_register_invalid_inputs(self):
        samples = [
            ("ab", "Nguyen A", "Secret123", "Secret123"),          # username ngắn
            ("a b!", "Nguyen A", "Secret123", "Secret123"),        # ký tự lạ
            ("valid_user", "   ", "Secret123", "Secret123"),       # họ tên rỗng
            ("valid_user", "Nguyen A", "123", "123"),              # mật khẩu ngắn
            ("valid_user", "Nguyen A", "Secret123", "Secret999"),  # xác nhận lệch
        ]
        for username, fullname, password, confirm in samples:
            with self.subTest(username=username, fullname=fullname, password=password):
                ok, err = AuthController.register(username, fullname, password, confirm)
                self.assertFalse(ok)
                self.assertTrue(bool(err))

    # ── TC04 (FR02 / UC02–03): Đăng nhập, lưu phiên và đăng xuất ───────────
    def test_tc04_login_session_and_logout(self):
        AuthController.register("Alice_01", "Nguyen Alice", "Secret123", "Secret123")
        user, err = AuthController.login("alice_01", "Secret123")
        self.assertEqual(err, "")
        self.assertIsNotNone(user)
        self.assertEqual(user.username, "alice_01")
        self.assertEqual(AuthController.get_current_user(), user)

        AuthController.logout()
        self.assertIsNone(AuthController.get_current_user())

    # ── TC05 (FR02 / UC02): Đăng nhập sai mật khẩu / không tồn tại / rỗng ──
    def test_tc05_login_invalid_cases(self):
        AuthController.register("alice_01", "Nguyen Alice", "Secret123", "Secret123")

        user_wrong_pw, err_wrong_pw = AuthController.login("alice_01", "WrongPass")
        user_missing, err_missing = AuthController.login("no_such_user", "Secret123")
        user_empty, err_empty = AuthController.login("", "")

        self.assertIsNone(user_wrong_pw)
        self.assertIsNone(user_missing)
        self.assertIsNone(user_empty)
        self.assertEqual(err_wrong_pw, err_missing)
        self.assertTrue(bool(err_empty))

    # ── TC06 (FR03 / UC04): Tạo ghi chú hợp lệ, nhãn lạ và tiêu đề rỗng ────
    def test_tc06_create_note_validation(self):
        user = self._create_user_and_login("user_a", "User A")

        ok1, note_id = NoteController.create_note(user.id, "Ghi chú 1", "Học tập", "Nội dung 1")
        self.assertTrue(ok1)
        self.assertTrue(ObjectId.is_valid(note_id))

        ok2, note_id2 = NoteController.create_note(user.id, "Ghi chú 2", "KhongHopLe", "Nội dung 2")
        self.assertTrue(ok2)
        notes = NoteController.get_notes(user.id, "Tất cả ghi chú")
        note2 = next(n for n in notes if n.id == note_id2)
        self.assertEqual(note2.label, "Khác")

        ok3, err3 = NoteController.create_note(user.id, "   ", "Học tập", "Nội dung")
        self.assertFalse(ok3)
        self.assertTrue(bool(err3))

    # ── TC07 (FR04 / UC05): Cập nhật ghi chú ───────────────────────────────
    def test_tc07_update_note(self):
        user = self._create_user_and_login("user_a", "User A")
        ok, note_id = NoteController.create_note(user.id, "Ban đầu", "Khác", "Nội dung cũ")
        self.assertTrue(ok)

        ok_upd, err_upd = NoteController.update_note(
            note_id, "Tiêu đề mới", "Công việc", "Nội dung mới", user_id=user.id
        )
        self.assertEqual((ok_upd, err_upd), (True, ""))

        notes = NoteController.get_notes(user.id, "Tất cả ghi chú")
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Tiêu đề mới")
        self.assertEqual(notes[0].label, "Công việc")
        self.assertEqual(notes[0].content, "Nội dung mới")

    # ── TC08 (FR07–09 / UC09–11): Đánh dấu sao, lọc và tìm kiếm regex ──────
    def test_tc08_star_filter_and_regex_search(self):
        user = self._create_user_and_login("user_a", "User A")
        ok, note_id = NoteController.create_note(user.id, "Ôn tập C++?", "Học tập", "Con trỏ & OOP")
        self.assertTrue(ok)

        ok_star, err_star = NoteController.toggle_star(note_id, user_id=user.id)
        self.assertEqual((ok_star, err_star), (True, ""))

        starred = NoteController.get_notes(user.id, "Đánh dấu")
        self.assertEqual([n.id for n in starred], [note_id])

        found = NoteController.get_notes(user.id, "Tất cả ghi chú", keyword="C++?")
        self.assertEqual([n.id for n in found], [note_id])

    # ── TC09 (FR05–06 / UC06–08): Xóa mềm, khôi phục và xóa vĩnh viễn ──────
    def test_tc09_soft_delete_restore_and_hard_delete(self):
        user = self._create_user_and_login("user_a", "User A")
        ok, note_id = NoteController.create_note(user.id, "Nháp", "Cá nhân", "Nội dung")
        self.assertTrue(ok)

        # Chặn xóa vĩnh viễn khi chưa xóa mềm (deleted=False)
        ok_early, _ = NoteController.delete_note(note_id, permanent=True, user_id=user.id)
        self.assertFalse(ok_early)

        # Xóa mềm -> vào Thùng rác
        ok_soft, _ = NoteController.delete_note(note_id, permanent=False, user_id=user.id)
        self.assertTrue(ok_soft)
        self.assertEqual([n.id for n in NoteController.get_notes(user.id, "Thùng rác")], [note_id])

        # Khôi phục -> quay lại danh sách thường
        ok_res, _ = NoteController.restore_note(note_id, user_id=user.id)
        self.assertTrue(ok_res)
        self.assertEqual([n.id for n in NoteController.get_notes(user.id, "Tất cả ghi chú")], [note_id])

        # Xóa mềm lại rồi xóa vĩnh viễn
        self.assertTrue(NoteController.delete_note(note_id, permanent=False, user_id=user.id)[0])
        self.assertTrue(NoteController.delete_note(note_id, permanent=True, user_id=user.id)[0])
        self.assertEqual(NoteController.get_notes(user.id, "Thùng rác"), [])

    # ── TC10 (NFR Bảo mật): Phân tách dữ liệu giữa hai tài khoản ───────────
    def test_tc10_user_data_isolation(self):
        user_a = self._create_user_and_login("user_a", "User A")
        ok, note_id = NoteController.create_note(user_a.id, "Bí mật A", "Cá nhân", "Nội dung A")
        self.assertTrue(ok)

        user_b = self._create_user_and_login("user_b", "User B")
        self.assertEqual(NoteController.get_notes(user_b.id, "Tất cả ghi chú"), [])
        self.assertFalse(NoteController.update_note(note_id, "Hack", "Khác", "Hack", user_id=user_b.id)[0])
        self.assertFalse(NoteController.toggle_star(note_id, user_id=user_b.id)[0])
        self.assertFalse(NoteController.delete_note(note_id, permanent=False, user_id=user_b.id)[0])
        self.assertFalse(NoteController.delete_note(note_id, permanent=True, user_id=user_b.id)[0])
        self.assertFalse(NoteController.restore_note(note_id, user_id=user_b.id)[0])

        # Dữ liệu của User A vẫn nguyên vẹn
        notes_a = NoteController.get_notes(user_a.id, "Tất cả ghi chú")
        self.assertEqual(len(notes_a), 1)
        self.assertEqual(notes_a[0].title, "Bí mật A")
        self.assertFalse(notes_a[0].starred)
        self.assertFalse(notes_a[0].deleted)

    # ── TC11 (NFR Xử lý lỗi): Ngoại lệ PyMongoError khi mất kết nối ────────
    def test_tc11_database_error_handling(self):
        user = self._create_user_and_login("user_a", "User A")
        fake_id = str(ObjectId())

        with patch("database.note_repo.get_db", side_effect=PyMongoError("network down")):
            notes, err = NoteController.get_notes_with_status(user.id, "Tất cả ghi chú")
            self.assertEqual(notes, [])
            self.assertTrue(bool(err))

            for ok, msg in [
                NoteController.create_note(user.id, "T", "Khác", "C"),
                NoteController.update_note(fake_id, "T", "Khác", "C", user_id=user.id),
                NoteController.delete_note(fake_id, permanent=False, user_id=user.id),
                NoteController.delete_note(fake_id, permanent=True, user_id=user.id),
                NoteController.restore_note(fake_id, user_id=user.id),
                NoteController.toggle_star(fake_id, user_id=user.id),
            ]:
                self.assertFalse(ok)
                self.assertTrue(bool(msg))

    # ── TC12 (NFR Ràng buộc ID): Từ chối note_id không hợp lệ ──────────────
    def test_tc12_invalid_object_id_rejected(self):
        user = self._create_user_and_login("user_a", "User A")
        bad_id = "not-an-id"

        self.assertFalse(note_repo.update_note(bad_id, user.id, "T", "Khác", "C"))
        self.assertFalse(note_repo.soft_delete(bad_id, user.id))
        self.assertFalse(note_repo.restore(bad_id, user.id))
        self.assertFalse(note_repo.hard_delete(bad_id, user.id))
        self.assertFalse(note_repo.toggle_star(bad_id, user.id))


if __name__ == "__main__":
    unittest.main(verbosity=2)
