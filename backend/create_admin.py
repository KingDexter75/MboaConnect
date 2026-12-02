"""Crée ou met à jour un compte administrateur MboaConnect.

Usage :
    python create_admin.py <email> <mot-de-passe> [nom]

Sans arguments, les variables d'environnement ADMIN_EMAIL, ADMIN_PASSWORD et
ADMIN_NAME sont utilisées. Le script est volontairement séparé de l'API : aucun
endpoint public ne doit pouvoir créer un rôle « admin ».
"""

import os
import sys

from database import SessionLocal, init_database
from models import User
from security import hash_password


def main() -> int:
    email = (
        sys.argv[1] if len(sys.argv) > 1 else os.getenv("ADMIN_EMAIL", "")
    ).strip().lower()
    password = sys.argv[2] if len(sys.argv) > 2 else os.getenv("ADMIN_PASSWORD", "")
    name = (
        sys.argv[3]
        if len(sys.argv) > 3
        else os.getenv("ADMIN_NAME", "Administrateur MboaConnect")
    ).strip()

    if not email or "@" not in email:
        print("Adresse e-mail administrateur manquante ou invalide.")
        return 1
    if len(password) < 8:
        print("Le mot de passe doit contenir au moins 8 caractères.")
        return 1

    init_database()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user:
            user.password_hash = hash_password(password)
            user.role = "admin"
            user.name = name or user.name
            action = "mis à jour"
        else:
            db.add(
                User(
                    email=email,
                    password_hash=hash_password(password),
                    name=name or "Administrateur MboaConnect",
                    role="admin",
                )
            )
            action = "créé"
        db.commit()
    finally:
        db.close()

    print(f"Compte administrateur {action} : {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
