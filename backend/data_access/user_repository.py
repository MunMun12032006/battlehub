from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int):
        return self.db.get(User, user_id)

    def get_by_email(self, email: str):
        return self.db.scalars(select(User).where(User.email == email)).first()

    def get_by_username(self, username: str):
        stmt = select(User).where(func.lower(User.username) == username.lower())
        return self.db.scalars(stmt).first()

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    def commit(self) -> None:
        self.db.commit()