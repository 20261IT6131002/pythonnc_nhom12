# controllers/note_controller.py — Xử lý logic ghi chú
#
# Triển khai:
#   - get_notes_with_status(user_id, filter, keyword) -> (list[Note], str)
#       + Phân biệt rõ danh sách rỗng và lỗi kết nối/truy vấn
#   - get_notes(user_id, filter, keyword) -> list[Note]
#       + Gọi note_repo.get_notes()
#       + Chuyển list dict từ MongoDB thành list Note object
#
#   - create_note(user_id, title, label, content) -> (bool, str)
#       + Validate: title không được rỗng
#       + Gọi note_repo.create_note()
#       + Trả về (True, note_id) hoặc (False, thông báo lỗi)
#
#   - update_note(note_id, title, label, content, user_id=None) -> (bool, str)
#       + Validate: title không được rỗng, kiểm tra quyền sở hữu user_id
#       + Trả về (True, "") hoặc (False, thông báo lỗi)
#
#   - delete_note(note_id, permanent=False, user_id=None) -> (bool, str)
#       + permanent=False → gọi note_repo.soft_delete() (vào thùng rác)
#       + permanent=True  → gọi note_repo.hard_delete() (xóa vĩnh viễn)
#
#   - restore_note(note_id, user_id=None) -> (bool, str)
#       + Gọi note_repo.restore()
#
#   - toggle_star(note_id, user_id=None) -> (bool, str)
#       + Gọi note_repo.toggle_star()

from pymongo.errors import PyMongoError

from controllers.auth_controller import AuthController
from database import note_repo
from models.note import Note

VALID_LABELS = {"Công việc", "Học tập", "Cá nhân", "Khác"}
_DB_ERROR = "Không thể kết nối cơ sở dữ liệu. Vui lòng kiểm tra mạng và thử lại."
_NOT_FOUND_ERROR = "Không tìm thấy ghi chú hoặc bạn không có quyền thao tác."


class NoteController:
    @staticmethod
    def _resolve_user_id(user_id: str | None) -> str:
        if user_id:
            return str(user_id)
        current = AuthController.get_current_user()
        return str(current.id) if current and current.id else ""

    @staticmethod
    def get_notes_with_status(user_id: str, filter: str, keyword: str = "") -> tuple[list[Note], str]:
        if not user_id:
            return [], "Thiếu thông tin người dùng."
        try:
            docs = note_repo.get_notes(user_id, filter, keyword or "")
            return ([Note.from_dict(doc) for doc in docs] if docs else []), ""
        except PyMongoError:
            return [], _DB_ERROR
        except Exception as exc:
            return [], f"Không thể tải danh sách ghi chú: {exc}"

    @staticmethod
    def get_notes(user_id: str, filter: str, keyword: str = "") -> list[Note]:
        notes, _err = NoteController.get_notes_with_status(user_id, filter, keyword)
        return notes

    @staticmethod
    def create_note(user_id: str, title: str, label: str, content: str) -> tuple[bool, str]:
        clean_title = (title or "").strip()
        if not clean_title:
            return False, "Tiêu đề ghi chú không được để trống."
        if not user_id:
            return False, "Thiếu thông tin người dùng."
        clean_label = label if label in VALID_LABELS else "Khác"
        try:
            note_id = note_repo.create_note(user_id, clean_title, clean_label, content or "")
            return True, str(note_id)
        except PyMongoError:
            return False, _DB_ERROR
        except Exception as exc:
            return False, f"Không thể tạo ghi chú: {exc}"

    @staticmethod
    def update_note(
        note_id: str,
        title: str,
        label: str,
        content: str,
        user_id: str | None = None,
    ) -> tuple[bool, str]:
        clean_title = (title or "").strip()
        if not clean_title:
            return False, "Tiêu đề ghi chú không được để trống."
        if not note_id:
            return False, "Thiếu mã ghi chú."
        owner_id = NoteController._resolve_user_id(user_id)
        if not owner_id:
            return False, "Thiếu thông tin người dùng."
        clean_label = label if label in VALID_LABELS else "Khác"
        try:
            updated = note_repo.update_note(note_id, owner_id, clean_title, clean_label, content or "")
            if not updated:
                return False, _NOT_FOUND_ERROR
            return True, ""
        except PyMongoError:
            return False, _DB_ERROR
        except Exception as exc:
            return False, f"Không thể cập nhật ghi chú: {exc}"

    @staticmethod
    def delete_note(
        note_id: str,
        permanent: bool = False,
        user_id: str | None = None,
    ) -> tuple[bool, str]:
        if not note_id:
            return False, "Thiếu mã ghi chú."
        owner_id = NoteController._resolve_user_id(user_id)
        if not owner_id:
            return False, "Thiếu thông tin người dùng."
        try:
            if permanent:
                ok = note_repo.hard_delete(note_id, owner_id)
            else:
                ok = note_repo.soft_delete(note_id, owner_id)
            if not ok:
                return False, _NOT_FOUND_ERROR
            return True, ""
        except PyMongoError:
            return False, _DB_ERROR
        except Exception as exc:
            return False, f"Không thể xóa ghi chú: {exc}"

    @staticmethod
    def restore_note(note_id: str, user_id: str | None = None) -> tuple[bool, str]:
        if not note_id:
            return False, "Thiếu mã ghi chú."
        owner_id = NoteController._resolve_user_id(user_id)
        if not owner_id:
            return False, "Thiếu thông tin người dùng."
        try:
            ok = note_repo.restore(note_id, owner_id)
            if not ok:
                return False, _NOT_FOUND_ERROR
            return True, ""
        except PyMongoError:
            return False, _DB_ERROR
        except Exception as exc:
            return False, f"Không thể khôi phục ghi chú: {exc}"

    @staticmethod
    def toggle_star(note_id: str, user_id: str | None = None) -> tuple[bool, str]:
        if not note_id:
            return False, "Thiếu mã ghi chú."
        owner_id = NoteController._resolve_user_id(user_id)
        if not owner_id:
            return False, "Thiếu thông tin người dùng."
        try:
            ok = note_repo.toggle_star(note_id, owner_id)
            if not ok:
                return False, _NOT_FOUND_ERROR
            return True, ""
        except PyMongoError:
            return False, _DB_ERROR
        except Exception as exc:
            return False, f"Không thể cập nhật đánh dấu: {exc}"