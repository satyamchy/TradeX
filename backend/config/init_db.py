import os
from uuid import uuid4
from sqlalchemy import select
from config.database import connect, bind_ledger
from config.settings import validate
from models.accounts import Base, User
from schemas.accounts import Create
from app.shared.security import hash_password


def initialize(factory):
    validate()
    Base.metadata.create_all(factory.kw["bind"])
    with factory.begin() as db:
        owner = db.scalar(select(User).filter_by(legacy=True))
        if owner is None:
            if db.scalar(select(User.id)):
                raise RuntimeError("Missing legacy owner, review database before proceeding")
            try:
                data = Create(username=os.environ["OWNER_USERNAME"], email=os.environ["OWNER_EMAIL"],
                              password=os.environ["OWNER_PASSWORD"], role="OWNER")
            except Exception:
                raise RuntimeError("Invalid first owner environment variables") from None
            owner = User(id=uuid4().hex, username=data.username.lower(), email=data.email.lower(),
                         password_hash=hash_password(data.password), role="OWNER", legacy=True)
            db.add(owner)
            db.flush()
        bind_ledger(owner)


if __name__ == "__main__":
    initialize(connect())
