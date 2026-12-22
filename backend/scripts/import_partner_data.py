"""Import a department supplied CSV. Preview is the default."""
import argparse
from pathlib import Path

from app.db.session import SessionLocal
from app.services.partner_data import import_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["asset", "observation", "license", "field"])
    parser.add_argument("file", type=Path)
    parser.add_argument("--source", required=True, help="Issuing department and dataset version")
    parser.add_argument("--apply", action="store_true", help="Commit the imported records")
    args = parser.parse_args()
    with SessionLocal() as db, args.file.open(encoding="utf-8-sig", newline="") as stream:
        try:
            count = import_rows(db, args.kind, args.source.strip(), stream)
            if args.apply:
                db.commit()
            else:
                db.rollback()
            print(f"{count} records {'imported' if args.apply else 'validated; no changes saved'}")
        except Exception:
            db.rollback()
            raise


if __name__ == "__main__":
    main()
