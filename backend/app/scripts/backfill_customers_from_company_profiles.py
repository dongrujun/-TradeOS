from app.core.database import SessionLocal
from app.models.company_profile import CompanyProfile
from app.services.customer_build_service import build_customer_from_company


def main():
    db = SessionLocal()
    try:
        rows = db.query(CompanyProfile).order_by(CompanyProfile.id.asc()).all()
        total = len(rows)
        success = 0
        failed = 0

        for row in rows:
            try:
                result = build_customer_from_company(db=db, company_profile_id=row.id)
                print(f"[OK] company_profile_id={row.id} -> customer_id={result.get('id')} company_name={result.get('company_name')}")
                success += 1
            except Exception as e:
                print(f"[FAIL] company_profile_id={row.id} error={e}")
                failed += 1

        print("---- DONE ----")
        print("total:", total)
        print("success:", success)
        print("failed:", failed)

    finally:
        db.close()


if __name__ == "__main__":
    main()