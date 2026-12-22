from sqlalchemy import Column, String, Boolean, ForeignKey, BigInteger, DateTime, func
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now(), onupdate=func.now())


CONTROL_FIELDS = ("trading", "ai_analysis", "buying", "selling")


class User(Base):
    trading = Column(Boolean, nullable=False, default=True, server_default="true")
    ai_analysis = Column(Boolean, nullable=False, default=True, server_default="true")
    buying = Column(Boolean, nullable=False, default=True, server_default="true")
    selling = Column(Boolean, nullable=False, default=True, server_default="true")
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
