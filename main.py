from config.database import engine
from models import Base


def create_tables():
    print("Starting table creation...")

    Base.metadata.create_all(bind=engine)

    print("Database tables created successfully!")


if __name__ == "__main__":
    create_tables()