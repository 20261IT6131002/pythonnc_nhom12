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


def update_note(note_id: str, title: str, label: str, content: str) -> None:
    """Cập nhật tiêu đề, nhãn và nội dung ghi chú."""
    if not ObjectId.is_valid(note_id):
        return
    db = get_db()
    db[COL_NOTES].update_one(
        {"_id": ObjectId(note_id)},
        {
            "$set": {
                "title": title,
                "label": label,
                "content": content,
            }
        },
    )


def soft_delete(note_id: str) -> None:
    """Chuyển ghi chú vào thùng rác."""
    if not ObjectId.is_valid(note_id):
        return
    db = get_db()
    db[COL_NOTES].update_one(
        {"_id": ObjectId(note_id)},
        {"$set": {"deleted": True}},
    )


def restore(note_id: str) -> None:
    """Khôi phục ghi chú khỏi thùng rác."""
    if not ObjectId.is_valid(note_id):
        return
    db = get_db()
    db[COL_NOTES].update_one(
        {"_id": ObjectId(note_id)},
        {"$set": {"deleted": False}},
    )


def hard_delete(note_id: str) -> None:
    """Xóa vĩnh viễn ghi chú khỏi MongoDB."""
    if not ObjectId.is_valid(note_id):
        return
    db = get_db()
    db[COL_NOTES].delete_one({"_id": ObjectId(note_id)})


def toggle_star(note_id: str) -> None:
    """Đảo trạng thái đánh dấu ghi chú (True <-> False)."""
    if not ObjectId.is_valid(note_id):
        return
    db = get_db()
    oid = ObjectId(note_id)
    note = db[COL_NOTES].find_one({"_id": oid})
    if note is None:
        return

    current_starred = bool(note.get("starred", False))
    db[COL_NOTES].update_one(
        {"_id": oid},
        {"$set": {"starred": not current_starred}},
    )
