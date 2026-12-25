from sqlalchemy import delete, or_, select
from sqlalchemy import Column, String, Boolean, ForeignKey, BigInteger, DateTime, func
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy import JSON, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.associationproxy import association_proxy


class Base(DeclarativeBase):
    created_at = Column(DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now(), onupdate=func.now())


CONTROL_FIELDS = ("trading", "ai_analysis", "buying", "selling")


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


    settings = relationship("UserSettings", uselist=False, lazy="selectin")
    trading = association_proxy("settings", "trading")
    buying = association_proxy("settings", "buying")
    selling = association_proxy("settings", "selling")
    ai_analysis = association_proxy("settings", "ai_analysis")


class UserSettings(Base):
    __tablename__ = "user_settings"
    preferences = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict)
    trading = Column(Boolean, nullable=False, default=True, server_default="true")
    ai_analysis = Column(Boolean, nullable=False, default=True, server_default="true")
    buying = Column(Boolean, nullable=False, default=True, server_default="true")
    selling = Column(Boolean, nullable=False, default=True, server_default="true")
    user_id = Column(String(32), ForeignKey("users.id"), primary_key=True)
    client_hash = Column(String(64), unique=True)
    token_hash = Column(String(64), unique=True)
    client = Column(String)
    token = Column(String)


class Session(Base):
    __tablename__ = "sessions"
    id = Column(String(32), primary_key=True)
    user_id = Column(String(32), ForeignKey("users.id"), index=True, nullable=False)
    expires = Column(BigInteger, nullable=False)

# Compatibility name for credential lookups and offline backups.
Broker = UserSettings


@event.listens_for(User, "init")
def create_settings(user, args, kwargs):
    kwargs.setdefault("settings", UserSettings())

def find_login(db, name: str) -> User | None:
    return db.scalar(select(User).where(or_(User.username == name, User.email == name)))


def list_users(db):
    return db.scalars(select(User).order_by(User.username))


def active_desks(db):
    return db.scalars(select(User).where(User.active, User.role != "VIEWER")).all()


def session_user(db, sid: str, uid: str, now: int) -> User | None:
    return db.scalar(select(User).join(Session, Session.user_id == User.id).where(
        Session.id == sid, Session.expires > now, User.id == uid, User.active))


def expire_sessions(db, now: int) -> None:
    db.execute(delete(Session).where(Session.expires <= now))


def revoke_session(db, sid: str) -> None:
    db.execute(delete(Session).filter_by(id=sid))


def revoke_user_sessions(db, uid: str) -> None:
    db.execute(delete(Session).filter_by(user_id=uid))
