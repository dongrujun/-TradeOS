from app.core.database import Base, engine
from app.models import *
from app.models.raw_page import RawPage

def init_db():
    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully.")


if __name__ == "__main__":
    init_db()