from sqlalchemy import Column, String, Boolean, ForeignKey, BigInteger
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(String(32), primary_key=True)
    username = Column(String(64), unique=True, nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(10), nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    legacy = Column(Boolean, default=False, nullable=False)
    dashboard_id = Column(String(32), ForeignKey("users.id"))


class Broker(Base):
    __tablename__ = "user_broker_accounts"
    user_id = Column(String(32), ForeignKey("users.id"), primary_key=True)
    client_hash = Column(String(64), unique=True, nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    client = Column(String, nullable=False)
    token = Column(String, nullable=False)


class Session(Base):
    __tablename__ = "sessions"
    id = Column(String(32), primary_key=True)
    user_id = Column(String(32), ForeignKey("users.id"), index=True, nullable=False)
    expires = Column(BigInteger, nullable=False)
