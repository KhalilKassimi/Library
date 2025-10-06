from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
import uuid
from datetime import datetime, timedelta
import logging
import traceback
import sys

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('app_debug.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

app = Flask(__name__, template_folder='templates')
app.config['SECRET_KEY'] = 'kassimi_library_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:@localhost/kassimi_library'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    is_admin = db.Column(db.Boolean, default=False)
    books = db.relationship('Book', backref='user', lazy=True)
    featured_books = db.relationship('Book', secondary='user_featured_books',
                                   backref=db.backref('featured_by_users', lazy=True),
                                   lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def has_featured(self, book):
        return UserFeaturedBooks.query.filter_by(
            user_id=self.id, book_id=book.id).first() is not None

class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(100), nullable=False)
    isbn = db.Column(db.String(13), unique=True)
    category = db.Column(db.String(50), nullable=False)
    cover_image = db.Column(db.String(200))
    details = db.Column(db.Text)
    is_featured = db.Column(db.Boolean, default=False)
    quantity = db.Column(db.Integer, default=1)
    available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    views = db.Column(db.Integer, default=0)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reservations = db.relationship('Reservation', backref='book', lazy=True)
    reviews = db.relationship('Review', backref='book', lazy=True)

    @property
    def available_copies(self):
        reserved_count = Reservation.query.filter_by(book_id=self.id, status='pending').count()
        return self.quantity - reserved_count

    @property
    def is_available(self):
        return self.available_copies > 0

    @property
    def average_rating(self):
        if not self.reviews:
            return None
        total_rating = sum(review.rating for review in self.reviews)
        return total_rating / len(self.reviews)

    @property
    def review_count(self):
        return len(self.reviews)

    @property
    def is_owner(self):
        """Check if current user is the owner of the book"""
        return current_user.is_authenticated and self.user_id == current_user.id

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5 stars
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    address = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, approved, delivered, cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class UserFeaturedBooks(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Add unique constraint to prevent duplicate entries
    __table_args__ = (db.UniqueConstraint('user_id', 'book_id', name='unique_user_book'),)

BOOK_CATEGORIES = [
    'Novels', 'Islamic Religion', 'Psychology', 'Science', 'History', 
    'Biography', 'Self Help', 'Business', 'Technology', 'Art'
]

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Add error handler
@app.errorhandler(Exception)
def handle_exception(e):
    # Log the full traceback
    logger.error("Unhandled Exception", exc_info=True)
    
    # Detailed error information
    error_details = {
        'error_type': type(e).__name__,
        'error_message': str(e),
        'traceback': traceback.format_exc()
    }
    
    # Log detailed error
    logger.error(f"Detailed Error: {error_details}")
    
    # Return a user-friendly error message
    return f"Internal Server Error: {str(e)}", 500

# Routes
@app.context_processor
def inject_now():
    from datetime import datetime
    return {'now': datetime.utcnow()}

@app.route('/')
def index():
    # Get trending books (most viewed)
    trending_books = Book.query.order_by(Book.views.desc()).limit(8).all()
    
    # Get featured books for current user if authenticated
    if current_user.is_authenticated:
        featured_books = current_user.featured_books.order_by(Book.created_at.desc()).all()
    else:
        featured_books = []
    
    # Get popular books (most reserved)
    popular_books_subquery = db.session.query(
        Reservation.book_id,
        db.func.count(Reservation.id).label('reservation_count')
    ).group_by(Reservation.book_id).subquery()
    
    popular_books = db.session.query(Book).join(
        popular_books_subquery,
        Book.id == popular_books_subquery.c.book_id
    ).order_by(popular_books_subquery.c.reservation_count.desc()).limit(8).all()
    
    # Get latest books
    latest_books = Book.query.order_by(Book.created_at.desc()).limit(8).all()
    
    # Get categories with book counts
    categories_with_count = db.session.query(
        Book.category,
        db.func.count(Book.id).label('book_count')
    ).group_by(Book.category).all()
    
    # Convert to dictionary for easy access
    categories_dict = {category: count for category, count in categories_with_count}
    
    return render_template('index.html',
                         trending_books=trending_books,
                         featured_books=featured_books,
                         popular_books=popular_books,
                         latest_books=latest_books,
                         all_categories=BOOK_CATEGORIES,
                         categories_with_count=categories_dict)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            flash('Login successful!', 'success')
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password', 'error')

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists!', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered!', 'danger')
            return redirect(url_for('register'))
        
        # Check if this is the first user
        is_first_user = User.query.count() == 0
        
        user = User(
            username=username,
            email=email,
            is_admin=is_first_user  # Make first user an admin
        )
        user.set_password(password)
        
        try:
            db.session.add(user)
            db.session.commit()
            flash('Registration successful! You can now log in.', 'success')
            if is_first_user:
                flash('You have been registered as an admin user!', 'info')
            return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash('An error occurred during registration.', 'danger')
            return redirect(url_for('register'))
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/search')
def search():
    query = request.args.get('query', '')
    category = request.args.get('category', '')
    
    # Base query
    book_query = Book.query
    
    # Apply filters
    if query:
        book_query = book_query.filter(
            db.or_(
                Book.title.ilike(f'%{query}%'),
                Book.author.ilike(f'%{query}%'),
                Book.details.ilike(f'%{query}%'),
                Book.isbn.ilike(f'%{query}%')
            )
        )
    
    if category:
        book_query = book_query.filter(Book.category == category)
    
    # Get results
    books = book_query.order_by(Book.created_at.desc()).all()
    
    return render_template('search.html',
                         books=books,
                         query=query,
                         category=category,
                         categories=BOOK_CATEGORIES)

@app.route('/add_book', methods=['GET', 'POST'])
@login_required
def add_book():
    if not current_user.is_admin:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        title = request.form.get('title')
        author = request.form.get('author')
        isbn = request.form.get('isbn')
        category = request.form.get('category')
        quantity = request.form.get('quantity', type=int)
        details = request.form.get('details')
        
        # Handle cover image
        cover_image = None
        if 'cover_image' in request.files:
            file = request.files['cover_image']
            if file and file.filename:
                filename = secure_filename(file.filename)
                unique_filename = f"{uuid.uuid4()}_{filename}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
                cover_image = unique_filename
        
        # Create new book
        new_book = Book(
            title=title,
            author=author,
            isbn=isbn,
            category=category,
            quantity=quantity,
            details=details,
            cover_image=cover_image,
            user_id=current_user.id
        )
        
        db.session.add(new_book)
        db.session.commit()
        flash('Book added successfully!', 'success')
        return redirect(url_for('index'))
    
    return render_template('add_book.html', categories=BOOK_CATEGORIES)

@app.route('/toggle_featured/<int:book_id>')
@login_required
def toggle_featured(book_id):
    book = Book.query.get_or_404(book_id)
    
    # Check if user has already featured this book
    featured = UserFeaturedBooks.query.filter_by(
        user_id=current_user.id, book_id=book.id).first()
    
    if featured:
        # Remove from user's featured books
        db.session.delete(featured)
        action = "removed from"
    else:
        # Add to user's featured books
        featured = UserFeaturedBooks(user_id=current_user.id, book_id=book.id)
        db.session.add(featured)
        action = "added to"
    
    db.session.commit()
    flash(f'Book {action} your featured collection.', 'success')
    return redirect(url_for('index'))

@app.route('/book/<int:book_id>')
def view_book(book_id):
    book = Book.query.get_or_404(book_id)
    # Increment view count
    book.views += 1
    # Get similar books from the same category
    similar_books = Book.query.filter_by(category=book.category).filter(Book.id != book.id).limit(3).all()
    db.session.commit()
    return render_template('view_book.html', book=book, similar_books=similar_books)

@app.route('/reserve/<int:book_id>', methods=['GET', 'POST'])
@login_required
def reserve_book(book_id):
    book = Book.query.get_or_404(book_id)
    
    if not book.is_available:
        flash('Sorry, this book is not available for reservation.', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        reservation = Reservation(
            book_id=book_id,
            user_id=current_user.id,
            name=request.form['name'],
            email=request.form['email'],
            phone=request.form['phone'],
            address=request.form['address']
        )
        db.session.add(reservation)
        db.session.commit()
        flash('Book reserved successfully! We will contact you for delivery.', 'success')
        return redirect(url_for('index'))
    
    return render_template('reserve.html', book=book)

@app.route('/add_review/<int:book_id>', methods=['POST'])
@login_required
def add_review(book_id):
    book = Book.query.get_or_404(book_id)
    rating = int(request.form['rating'])
    comment = request.form.get('comment', '')
    
    existing_review = Review.query.filter_by(
        book_id=book_id, 
        user_id=current_user.id
    ).first()
    
    if existing_review:
        existing_review.rating = rating
        existing_review.comment = comment
    else:
        review = Review(
            book_id=book_id,
            user_id=current_user.id,
            rating=rating,
            comment=comment
        )
        db.session.add(review)
    
    db.session.commit()
    flash('Review added successfully!', 'success')
    return redirect(url_for('view_book', book_id=book_id))

def create_initial_user():
    # Check if any user exists
    existing_users = User.query.count()
    logger.info(f"Existing users: {existing_users}")
    
    if existing_users == 0:
        admin_user = User(
            username='khalilkassimi',
            email='kassimikhalil24@gmail.com',
            is_admin=True
        )
        admin_user.set_password('khalil2002')
        db.session.add(admin_user)
        db.session.commit()
        logger.info("Initial user 'khalilkassimi' created successfully!")

if __name__ == '__main__':
    try:
        # Create necessary directories if they don't exist
        for directory in ['static/uploads', 'static/images', 'static/css']:
            os.makedirs(os.path.join(os.path.dirname(__file__), directory), exist_ok=True)
        
        # Create default book cover if it doesn't exist
        default_cover_path = os.path.join(os.path.dirname(__file__), 'static/images/default-book.jpg')
        if not os.path.exists(default_cover_path):
            # Create a simple default cover using PIL
            from PIL import Image, ImageDraw, ImageFont
            img = Image.new('RGB', (300, 400), color='#f0f0f0')
            d = ImageDraw.Draw(img)
            d.rectangle([0, 0, 300, 400], outline='#cccccc', width=2)
            d.text((150, 200), "No Cover", fill='#666666', anchor="mm")
            img.save(default_cover_path)
        
        with app.app_context():
            # Create database tables
            db.create_all()
            # Create initial admin user
            create_initial_user()
            
        # Run the application
        app.run(host='0.0.0.0', port=5000, debug=True)
    except Exception as e:
        print(f"Error during startup: {str(e)}")
        raise e
