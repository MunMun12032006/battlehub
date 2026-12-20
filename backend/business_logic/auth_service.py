from business_logic.exceptions import AuthenticationError, DuplicateUserError, InvalidInputError
from models import User
from security import create_access_token, hash_password, verify_password


class AuthService:
    def __init__(self, users):
        self.users = users

    def register(self, username: str, email: str, password: str, role: str = "player") -> User:
        if role not in ("player", "organizer"):        # admin tidak bisa dipilih sendiri
            raise InvalidInputError("Role harus player atau organizer")
        email = email.lower()
        if self.users.get_by_email(email):
            raise DuplicateUserError("Email sudah terdaftar")
        if self.users.get_by_username(username):
            raise DuplicateUserError("Username sudah dipakai")

        user = User(username=username, email=email,
                    password_hash=hash_password(password), role=role)
        self.users.add(user)
        self.users.commit()
        return user

    def login(self, email: str, password: str) -> str:
        user = self.users.get_by_email(email.lower())
        # pesan sama untuk email salah dan password salah (tidak membocorkan akun mana yang ada)
        if user is None or not verify_password(password, user.password_hash):
            raise AuthenticationError("Email atau password salah")
        return create_access_token(user.id)