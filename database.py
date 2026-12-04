
from pathlib import Path

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession
)
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase


# Database file path
BASE_DIR = Path(__file__).resolve().parent
DATABASE_FILE = BASE_DIR / "staffing_aiop.db"


# Async database URL
DATABASE_URL = URL.create(
    drivername="sqlite+aiosqlite",
    database=str(DATABASE_FILE)
)


# Create async engine
engine = create_async_engine(
    DATABASE_URL,
    echo=False
)


# Create async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)


# Base class for all database models
class Base(DeclarativeBase):
    pass


# Database dependency for FastAPI
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


# Create database tables
async def create_tables():

    async with engine.begin() as conn:

        await conn.run_sync(Base.metadata.create_all)
