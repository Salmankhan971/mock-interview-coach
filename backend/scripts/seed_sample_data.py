"""Seed local development database with a demo user and sample profile."""

import asyncio
from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import AsyncSessionLocal, init_db
from app.models.entities import User, UserProfile


async def seed() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(User).where(User.email == "demo@interviewcoach.local"))
        if res.scalar_one_or_none() is None:
            user = User(
                email="demo@interviewcoach.local",
                password_hash=hash_password("DemoPass123!"),
                full_name="Ali Raza",
            )
            db.add(user)
            await db.flush()
            db.add(
                UserProfile(
                    user_id=user.id,
                    target_role="Flutter & Python Developer",
                    experience_level="entry",
                    preferred_language="bilingual",
                )
            )
            await db.commit()
            print("Seeded demo user: demo@interviewcoach.local / DemoPass123!")
        else:
            print("Demo user already exists.")


if __name__ == "__main__":
    asyncio.run(seed())
