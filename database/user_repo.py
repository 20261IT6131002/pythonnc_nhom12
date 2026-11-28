# database/user_repo.py — Thao tác với collection "users"

from config import COL_USERS
from database.connection import get_db


def create_user(username: str, fullname: str, password_hash: str) -> str:
    """
    Tạo tài khoản người dùng mới.

    Args:
        username: Tên đăng nhập.
        fullname: Họ và tên.
        password_hash: Mật khẩu đã được mã hóa bằng bcrypt.

    Returns:
        ID của người dùng vừa tạo (string).
    """
    db = get_db()

    user_data = {
        "username": username,
        "fullname": fullname,
        "password_hash": password_hash,
    }

    result = db[COL_USERS].insert_one(user_data)
    return str(result.inserted_id)


def find_by_username(username: str) -> dict | None:
    """
    Tìm người dùng theo username.

    Args:
        username: Tên đăng nhập cần tìm.

    Returns:
        Document người dùng nếu tìm thấy, ngược lại trả về None.
    """
    db = get_db()
    return db[COL_USERS].find_one({"username": username})
