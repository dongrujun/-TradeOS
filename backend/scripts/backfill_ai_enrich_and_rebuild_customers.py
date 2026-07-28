import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.core.database import SessionLocal
from app.models.company_profile import CompanyProfile
from app.services.company_ai_enrich_service import ai_enrich_company_profile
from app.services.customer_build_service import build_customer_from_company


def should_enrich(row: CompanyProfile) -> bool:
    if not getattr(row, "ai_summary", None):
        return True
    if not getattr(row, "main_products", None):
        return True
    if not getattr(row, "industry", None):
        return True
    if not getattr(row, "country", None):
        return True
    return False


def main():
    db = SessionLocal()
    try:
        rows = db.query(CompanyProfile).order_by(CompanyProfile.id.asc()).all()

        total = len(rows)
        enrich_success = 0
        enrich_failed = 0
        rebuild_success = 0
        rebuild_failed = 0
        skipped = 0

        for row in rows:
            if not should_enrich(row):
                print(f"[SKIP] company_profile_id={row.id} company_name={row.company_name}")
                skipped += 1
                continue

            print(f"[ENRICH] company_profile_id={row.id} company_name={row.company_name}")

            try:
                enrich_result = ai_enrich_company_profile(
                    db=db,
                    company_profile_id=row.id,
                    keyword="diesel generator manufacturer",
                    save=True,
                )
                print(
                    f"  -> enrich ok | score={enrich_result['data'].get('score')} "
                    f"| industry={enrich_result['data'].get('industry')} "
                    f"| country={enrich_result['data'].get('country')}"
                )
                enrich_success += 1
            except Exception as e:
                db.rollback()
                print(f"  -> enrich fail | error={e}")
                enrich_failed += 1
                continue

            try:
                build_result = build_customer_from_company(db=db, company_profile_id=row.id)
                print(
                    f"  -> rebuild customer ok | customer_id={build_result.get('id')} "
                    f"| company_name={build_result.get('company_name')}"
                )
                rebuild_success += 1
            except Exception as e:
                db.rollback()
                print(f"  -> rebuild customer fail | error={e}")
                rebuild_failed += 1

        print("\n==== DONE ====")
        print("total:", total)
        print("skipped:", skipped)
        print("enrich_success:", enrich_success)
        print("enrich_failed:", enrich_failed)
        print("rebuild_success:", rebuild_success)
        print("rebuild_failed:", rebuild_failed)

    finally:
        db.close()


if __name__ == "__main__":
    main()