import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.security import hash_password
from app.models import User
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)

USERS = [
    {
        "id": "GOV-ADMIN",
        "name": "InfraSetu Administrator",
        "role": "admin",
        "organisation": "InfraSetu Government Administration",
    },
    {
        "id": "USR-8821",
        "name": "R. Deshmukh",
        "role": "citizen",
        "organisation": "Citizen",
    },
    {
        "id": "CON-01",
        "name": "Apex Infrastructure",
        "role": "contractor",
        "organisation": "Empanelled Contractor",
    },
]

db = SessionLocal()

try:
    password_hash = hash_password("demo1234")

    for data in USERS:
        user = db.get(User, data["id"])

        if user:
            user.name = data["name"]
            user.role = data["role"]
            user.organisation = data["organisation"]
            user.password_hash = password_hash
            print(f"{data['id']} password updated successfully.")
        else:
            user = User(
                id=data["id"],
                name=data["name"],
                role=data["role"],
                organisation=data["organisation"],
                password_hash=password_hash,
            )
            db.add(user)
            print(f"{data['id']} created successfully.")

    db.commit()

finally:
    db.close()
