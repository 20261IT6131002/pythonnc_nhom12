# database/note_repo.py — Thao tác với collection "notes"

import re
from datetime import datetime
from bson import ObjectId

from config import COL_NOTES
from database.connection import get_db


def get_notes(user_id: str, filter: str, keyword: str = "") -> list[dict]:
    """
    Lấy danh sách ghi chú của người dùng.

    filter:
        - "Tất cả ghi chú" / "all" / "": Tất cả ghi chú chưa xóa
        - "Đánh dấu" / "starred": Ghi chú đã đánh dấu
        - "Thùng rác" / "trash": Ghi chú trong thùng rác
        - Giá trị khác: Lọc theo nhãn (label)
    """
    db = get_db()

    query: dict = {
        "user_id": str(user_id),
    }

    filter_norm = (filter or "").strip().lower()

    # Lọc theo trạng thái
    if filter_norm in ("starred", "đánh dấu"):
        query["deleted"] = False
        query["starred"] = True
    elif filter_norm in ("trash", "thùng rác"):
        query["deleted"] = True
    elif filter_norm not in ("", "all", "tất cả", "tất cả ghi chú"):
        query["deleted"] = False
        query["label"] = filter
    else:
        query["deleted"] = False

    # Tìm kiếm theo tiêu đề và nội dung
    if keyword and keyword.strip():
        search_keyword = re.escape(keyword.strip())
        query["$or"] = [
            {"title": {"$regex": search_keyword, "$options": "i"}},
            {"content": {"$regex": search_keyword, "$options": "i"}},
        ]

    return list(db[COL_NOTES].find(query).sort("_id", -1))


def create_note(user_id: str, title: str, label: str, content: str) -> str:
    """Tạo ghi chú mới cho người dùng và trả về note_id (string)."""
    db = get_db()

    note_data = {
        "user_id": str(user_id),
        "title": title,
        "label": label,
        "content": content,
        "starred": False,
        "deleted": False,
        "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    result = db[COL_NOTES].insert_one(note_data)
    return str(result.inserted_id)


def update_note(note_id: str, user_id: str, title: str, label: str, content: str) -> bool:
    """Cập nhật tiêu đề, nhãn và nội dung ghi chú thuộc về user_id."""
    if not ObjectId.is_valid(note_id) or not user_id:
        return False
    db = get_db()
    result = db[COL_NOTES].update_one(
        {"_id": ObjectId(note_id), "user_id": str(user_id), "deleted": False},
        {
            "$set": {
                "title": title,
                "label": label,
                "content": content,
            }
        },
    )
    return result.matched_count > 0


def soft_delete(note_id: str, user_id: str) -> bool:
    """Chuyển ghi chú thuộc về user_id vào thùng rác."""
    if not ObjectId.is_valid(note_id) or not user_id:
        return False
    db = get_db()
    result = db[COL_NOTES].update_one(
        {"_id": ObjectId(note_id), "user_id": str(user_id), "deleted": False},
        {"$set": {"deleted": True}},
    )
    return result.matched_count > 0


def restore(note_id: str, user_id: str) -> bool:
    """Khôi phục ghi chú thuộc về user_id khỏi thùng rác."""
    if not ObjectId.is_valid(note_id) or not user_id:
        return False
    db = get_db()
    result = db[COL_NOTES].update_one(
        {"_id": ObjectId(note_id), "user_id": str(user_id), "deleted": True},
        {"$set": {"deleted": False}},
    )
    return result.matched_count > 0


def hard_delete(note_id: str, user_id: str) -> bool:
    """Xóa vĩnh viễn ghi chú thuộc về user_id khỏi MongoDB (chỉ khi đã ở thùng rác)."""
    if not ObjectId.is_valid(note_id) or not user_id:
        return False
    db = get_db()
    result = db[COL_NOTES].delete_one(
        {"_id": ObjectId(note_id), "user_id": str(user_id), "deleted": True}
    )
    return result.deleted_count > 0


def toggle_star(note_id: str, user_id: str) -> bool:
    """Đảo trạng thái đánh dấu ghi chú thuộc về user_id (True <-> False)."""
    if not ObjectId.is_valid(note_id) or not user_id:
        return False
    db = get_db()
    oid = ObjectId(note_id)
    query = {"_id": oid, "user_id": str(user_id), "deleted": False}
    note = db[COL_NOTES].find_one(query)
    if note is None:
        return False

    current_starred = bool(note.get("starred", False))
    result = db[COL_NOTES].update_one(
        query,
        {"$set": {"starred": not current_starred}},
    )
    return result.matched_count > 0
