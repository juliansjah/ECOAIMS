from api.database import Base, engine
from api.models import *

def initialize_database():
    print("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("Database tables created.")

if __name__ == "__main__":
    initialize_database()
