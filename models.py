from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="user")
    created_at = Column(DateTime, default=datetime.now)

    borrow_records = relationship("BorrowRecord", back_populates="user")
    recommend_records = relationship("AIRecommendRecord", back_populates="user")


class Book(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(120), nullable=False, index=True)
    author = Column(String(80), nullable=False)
    category = Column(String(50), nullable=False, index=True)
    publisher = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    highlights = Column(Text, nullable=False, default="")
    suitable_for = Column(Text, nullable=False, default="")
    learning_advice = Column(Text, nullable=False, default="")
    difficulty = Column(String(30), nullable=False, default="入门")
    cover_url = Column(String(500), nullable=False)
    total_count = Column(Integer, nullable=False, default=1)
    available_count = Column(Integer, nullable=False, default=1)
    borrow_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    borrow_records = relationship("BorrowRecord", back_populates="book")


class BorrowRecord(Base):
    __tablename__ = "borrow_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    book_id = Column(Integer, ForeignKey("books.id"), nullable=False)
    status = Column(String(20), nullable=False, default="borrowing")
    borrow_time = Column(DateTime, default=datetime.now)
    return_time = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    user = relationship("User", back_populates="borrow_records")
    book = relationship("Book", back_populates="borrow_records")


class AIRecommendRecord(Base):
    __tablename__ = "ai_recommend_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recommend_type = Column(String(20), nullable=False)
    input_text = Column(Text, nullable=False)
    output_text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User", back_populates="recommend_records")
