from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timezone

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )
    
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    
    is_active = db.Column(db.Boolean, default=True)
    role = db.Column(db.String(20), default="user")

    description = db.Column(db.Text, nullable=True)

    calls = db.relationship("Call", backref="user", lazy=True)

    def __repr__(self):
        return f"<User {self.username}>"

class Call(db.Model):
    __tablename__ = "calls"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    call_time = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    duration_seconds = db.Column(db.Integer, nullable=True)
    transcript = db.Column(db.Text, nullable=True)

    status = db.Column(
        db.String(50),
        nullable=False,
        default="completed"
    )

    outcome = db.Column(
        db.String(100),
        nullable=True,
        index=True
    )

    caller_number = db.Column(db.String(50), nullable=True)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self):
        return f"<Call {self.id} - User {self.user_id} at {self.call_time}>"

class CallOutcome:
    APPOINTMENT_SCHEDULED = "appointment_scheduled"
    NO_ACTION = "no_action"
    MISSED_CALL = "missed_call"
    CANCELED = "canceled"
