from app import app, db, User, Book, Review, Reservation, UserFeaturedBooks, create_initial_user

def init_database():
    with app.app_context():
        # Create all tables
        db.create_all()
        
        # Create initial admin user
        create_initial_user()
        
        print("Database initialized successfully!")

if __name__ == "__main__":
    init_database()
