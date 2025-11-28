import os
import re
import secrets 
import requests 
import time # assuming this is imported
import json # assuming this is imported
import hmac # assuming this is imported
import hashlib # assuming this is imported
from google import genai       # NEW IMPORT

from datetime import datetime, timedelta 
from functools import wraps # Needed for decorators
from sqlalchemy.orm import relationship
from flask import (
    Flask, request, jsonify, render_template, redirect, url_for, session, 
    flash, make_response, send_from_directory, abort, send_file
) # Added send_from_directory, abort, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail, Message as MailMessage # Renamed Message to MailMessage to avoid conflict
from werkzeug.security import generate_password_hash, check_password_hash 
from sqlalchemy.orm import relationship, backref
from sqlalchemy import or_, not_, Column, Integer, ForeignKey, Boolean, String, Text, DateTime 
from sqlalchemy.orm import relationship 

# ----------------------------------------------------
# --- Configuration & Keys ---
# ----------------------------------------------------
app = Flask(__name__)
app.config['SECRET_KEY'] = 'a_secure_random_key_here' 
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///oo.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# File Upload Configuration
app.config['FILE_UPLOAD_PATH'] = os.environ.get('FILE_UPLOAD_PATH', os.path.join(os.path.abspath(os.path.dirname(__file__)), 'uploads'))
os.makedirs(app.config['FILE_UPLOAD_PATH'], exist_ok=True) # Ensure the directory exists



# ----------------------------------------------------
# --- File & Slug Utilities ---
# ----------------------------------------------------
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'mov', 'avi', 'wmv'}
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
VIDEO_EXTENSIONS = {'mp4', 'mov', 'avi', 'wmv'}

def allowed_file(filename):
    """Checks if a file has an allowed extension."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def secure_filename(filename):
    """Generates a secure, unique filename."""
    ext = filename.rsplit('.', 1)[1].lower()
    return f"{secrets.token_urlsafe(16)}.{ext}"

def slugify(text):
    """Converts text into a URL-friendly slug."""
    text = text.lower()
    text = re.sub(r'[^a-z0-9\s-]', '', text) 
    text = re.sub(r'[\s]+', '-', text)       
    text = re.sub(r'-{2,}', '-', text)      
    return text.strip('-')

# --- Helper Decorator (Assuming a user login mechanism) ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            # Assuming a 'login' route exists
            return redirect(url_for('login')) 
        return f(*args, **kwargs)
    return decorated_function




# Flask-Mail Configuration 
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'teamchampstutorial@gmail.com' 
app.config['MAIL_PASSWORD'] = 'qxov zber zleq agqn' # Replace with a real Google App Password
app.config['MAIL_DEFAULT_SENDER'] = 'teamchampstutorial@gmail.com'

CONTACT_RECIPIENT = 'teamchampstutorial@gmail.com' 




# 💳 PAYSTACK CONFIGURATION
# 🛑 CRITICAL: REPLACE THIS with your actual Paystack Secret Key (sk_live_...)
PAYSTACK_SECRET_KEY = 'sk_test_1ac55f6dfe151c3941cb5d3c5c02ee75c6b71ce3'
PAYSTACK_INIT_URL = 'https://api.paystack.co/transaction/initialize'
PAYSTACK_VERIFY_BASE_URL = 'https://api.paystack.co/transaction/verify/'
# ✨ ADDED MISSING CONSTANT
PAYSTACK_PLAN_URL = 'https://api.paystack.co/plan' 

# 🔧 Mocking Switch: Set to True to bypass real Paystack API calls during development/testing
MOCK_API_CALLS = True 

# FIX: Initializing the global dictionary for caching Paystack plan codes
MOCK_PLANS = {}



# Placeholder functions/class definitions needed by the routes:
def get_headers():
    # Explicitly use global for the constant read
    global PAYSTACK_SECRET_KEY 
    return {'Authorization': f'Bearer {PAYSTACK_SECRET_KEY}', 'Content-Type': 'application/json'}



db = SQLAlchemy(app)
mail = Mail(app) 
# ----------------------------------------------------
# --- Database Models (Extended and Corrected) ---

# ----------------------------------------------------
# --- Database Models (INCLUDING NEW BLOG/COMMENT) ---

# ----------------------------------------------------
# --- DATABASE MODELS (Comprehensive User and Related Models) ---
# ----------------------------------------------------
class User(db.Model):
    """
    Comprehensive User Model including authentication, community, and subscription tracking.
    """
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False) 
    last_login_ip = db.Column(db.String(45), nullable=True) 
    last_login_location = db.Column(db.String(255), nullable=True)
    reset_token = db.Column(db.String(100), nullable=True, unique=True)
    token_expiration = db.Column(db.DateTime, nullable=True)
    
    # Subscription Fields (Retained for Payment Logic)
    is_premium = db.Column(db.Boolean, default=False)
    subscription_end_date = db.Column(db.DateTime, nullable=True)
    
    # Relationships
    communities = db.relationship("CommunityMembership", back_populates="user")
    groups = db.relationship("GroupMembership", back_populates="user")
    messages = db.relationship("Message", back_populates="user", foreign_keys="[Message.user_id]")
    deleted_messages = db.relationship("Message", back_populates="deleted_for_user", foreign_keys="[Message.deleted_for_user_id]")
    
    # Ensures .query property is available on the model
    query = db.session.query_property() 
    
    def __repr__(self):
        return f'<User {self.email}>'

class Community(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    invite_code = db.Column(db.String(32), unique=True, nullable=False, default=lambda: secrets.token_urlsafe(16))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    requires_approval = db.Column(db.Boolean, default=False) 
    owner = db.relationship("User", backref=backref('owned_communities', lazy=True), foreign_keys=[owner_id])
    memberships = db.relationship("CommunityMembership", back_populates="community", cascade="all, delete-orphan")
    groups = db.relationship("Group", back_populates="community", cascade="all, delete-orphan")

class CommunityMembership(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    community_id = db.Column(db.Integer, db.ForeignKey('community.id'), primary_key=True)
    is_admin = db.Column(db.Boolean, default=False)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)
    pending_approval = db.Column(db.Boolean, default=False)
    user = db.relationship("User", back_populates="communities")
    community = db.relationship("Community", back_populates="memberships")

class GroupMembership(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), primary_key=True)
    is_admin = db.Column(db.Boolean, default=False)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship("User", back_populates="groups")
    group = db.relationship("Group", back_populates="memberships")

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reply_to_id = db.Column(db.Integer, db.ForeignKey('message.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False, index=True) 
    content = db.Column(db.Text, nullable=True) 
    timestamp = db.Column(db.DateTime, index=True, default=datetime.utcnow) 
    file_path = db.Column(db.String(512), nullable=True) 
    deleted_for_all = db.Column(db.Boolean, default=False, nullable=False) 
    deleted_for_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True) 
    reply_to = db.relationship('Message', remote_side=[id], backref=db.backref('replies', lazy='dynamic', cascade="all, delete-orphan"))
    user = db.relationship('User', back_populates='messages', foreign_keys=[user_id]) 
    deleted_for_user = db.relationship('User', back_populates='deleted_messages', foreign_keys=[deleted_for_user_id])
    group = db.relationship('Group', back_populates='messages')
    
    def __repr__(self):
        return f'<Message {self.id} (Group: {self.group_id})>'

# --- BLOG MODELS ---
class BlogPost(db.Model):
    """Database model for blog posts."""
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    content = db.Column(db.Text, nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    slug = db.Column(db.String(255), unique=True, nullable=False)
    
    # Relationships
    author = db.relationship("User", backref=db.backref('blog_posts', lazy=True))
    media = db.relationship("MediaFile", back_populates="post", cascade="all, delete-orphan")
    comments = db.relationship("Comment", backref="post", lazy='dynamic', cascade="all, delete-orphan")
    
    def __repr__(self):
        return f'<BlogPost {self.title}>'

class MediaFile(db.Model):
    """Stores paths for files associated with a blog post."""
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('blog_post.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False) 
    original_filename = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(50), nullable=False) 
    mime_type = db.Column(db.String(100), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship
    post = db.relationship("BlogPost", back_populates="media")

    def __repr__(self):
        return f'<MediaFile {self.filename}>'

class Comment(db.Model):
    """Database model for storing comments on blog posts."""
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('blog_post.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    parent_id = db.Column(db.Integer, db.ForeignKey('comment.id'), nullable=True) 

    # Relationships
    author = db.relationship("User", backref=db.backref('comments', lazy=True))
    
    # Self-Referential Relationship for replies
    parent = db.relationship(
        'Comment', 
        remote_side=[id], 
        backref=db.backref(
            'replies', 
            lazy='dynamic',
            cascade="all, delete-orphan"
        )
    )

    def __repr__(self):
        return f'<Comment {self.id} on Post {self.post_id}>'

class Testimonial(db.Model):
    """Database model for storing customer testimonials."""
    id = db.Column(db.Integer, primary_key=True)
    # Allows for submission by logged-in users or public users
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True) 
    name = db.Column(db.String(100), nullable=False) # Name of the person submitting
    email = db.Column(db.String(120), nullable=True) # Email for contact (optional or for verification)
    content = db.Column(db.Text, nullable=False)
    rating = db.Column(db.Integer, nullable=True) # E.g., a star rating from 1 to 5
    is_approved = db.Column(db.Boolean, default=False) # Requires admin approval before display
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship (Optional: if you want to link it to the User model)
    submitter = db.relationship("User", backref=db.backref('testimonials', lazy=True))

    def __repr__(self):
        return f'<Testimonial {self.id} by {self.name}>'
            

# --- Mentorship Models ---
class MentorProfile(db.Model):
    """
    Stores information about users who have successfully applied and paid
    to become a mentor.
    """
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    track = db.Column(db.String(100), nullable=False)  # e.g., 'Web Development', 'Data Science'
    bio = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    application_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship to User
    user = db.relationship("User", backref=db.backref('mentor_profile', uselist=False, cascade="all, delete-orphan"))
    
    # Relationships for mentees and payment
    mentorships_as_mentor = db.relationship("Mentorship", foreign_keys="[Mentorship.mentor_id]", back_populates="mentor", cascade="all, delete-orphan")
    payment_records = db.relationship("MentorPayment", back_populates="mentor", cascade="all, delete-orphan")

    def __repr__(self):
        return f'<MentorProfile {self.user.name} - {self.track}>'

class Mentorship(db.Model):
    """
    Links a Mentee (regular User) to a Mentor (MentorProfile).
    Also stores the agreed-upon quote and status.
    """
    id = db.Column(db.Integer, primary_key=True)
    mentee_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    mentor_id = db.Column(db.Integer, db.ForeignKey('mentor_profile.id'), nullable=False)
    
    # Pricing fields for the mentee's specific plan
    quote_amount = db.Column(db.Integer, nullable=True)  # Amount in cents/kobo (e.g., 50000 for $500 or 500000 for N5000)
    quote_currency = db.Column(db.String(10), nullable=True) # e.g., 'NGN', 'USD'
    quote_description = db.Column(db.String(255), nullable=True) # e.g., 'Weekly 1:1 sessions'
    
    status = db.Column(db.String(50), default='pending_quote') # 'pending_quote', 'quoted', 'accepted', 'active', 'ended'
    started_at = db.Column(db.DateTime, nullable=True)

    # Relationships
    mentee = db.relationship("User", foreign_keys=[mentee_id], backref=db.backref('mentorships_as_mentee', lazy=True))
    mentor = db.relationship("MentorProfile", foreign_keys=[mentor_id], back_populates="mentorships_as_mentor")
    
    # Group chat relationship for mentor-mentee groups
    group_chat = db.relationship("Group", backref=db.backref('mentorship_track', uselist=False))
    
    def __repr__(self):
        return f'<Mentorship {self.mentee_id} with {self.mentor_id} - {self.status}>'

class MentorPayment(db.Model):
    """
    Stores records of the *mentor's* monthly subscription payment (N5,000/10$).
    """
    id = db.Column(db.Integer, primary_key=True)
    mentor_id = db.Column(db.Integer, db.ForeignKey('mentor_profile.id'), nullable=False)
    paystack_ref = db.Column(db.String(255), unique=True, nullable=False)
    amount = db.Column(db.Integer, nullable=False) # In kobo/cents
    currency = db.Column(db.String(10), nullable=False)
    paid_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_successful = db.Column(db.Boolean, default=False)

    mentor = db.relationship("MentorProfile", back_populates="payment_records")

    def __repr__(self):
        return f'<MentorPayment {self.paystack_ref} by {self.mentor_id}>'

class PrivateMessage(db.Model):
    """
    Model for private chat between a Mentor and a Mentee (or any two users).
    """
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)

    sender = db.relationship("User", foreign_keys=[sender_id], backref=db.backref('sent_pms', lazy=True))
    recipient = db.relationship("User", foreign_keys=[recipient_id], backref=db.backref('received_pms', lazy=True))
    
    def __repr__(self):
        return f'<PrivateMessage {self.id} from {self.sender_id} to {self.recipient_id}>'

class Group(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    community_id = db.Column(db.Integer, db.ForeignKey('community.id'), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_locked = db.Column(db.Boolean, default=False)
    
    # --- Mentorship Link ---
    # Add a foreign key to Mentorship.id to link the Group to a specific Mentorship track
    mentorship_id = db.Column(db.Integer, db.ForeignKey('mentorship.id'), nullable=True, unique=True)
    
    community = db.relationship("Community", back_populates="groups")
    owner = db.relationship('User', backref=backref('owned_groups', lazy=True), foreign_keys=[owner_id])
    memberships = db.relationship("GroupMembership", back_populates="group", cascade="all, delete-orphan")
    messages = db.relationship("Message", back_populates="group", cascade="all, delete-orphan")
# Create database tables within the application context
with app.app_context():
    db.create_all() 
    
# ... (rest of your existing code) ...

# --- Utility Functions (Auth, Membership, Admin Checks) ---
# --- New Mentor Pricing Constants ---
MENTOR_NGN_PRICE = 500000  # 5,000 NGN in kobo
MENTOR_USD_PRICE = 1000    # 10 USD in cents (10 * 100)


def get_mentor_subscription_price(location_info):
    """
    Determines the *mentor's* subscription price and currency.
    """
    country = location_info.get('country')
    
    if country == 'NG':
        return {
            'amount': MENTOR_NGN_PRICE,
            'currency': 'NGN',
            'display': '₦5,000.00',
            'name': 'Mentor Subscription (NGN)'
        }
    else:
        return {
            'amount': MENTOR_USD_PRICE,
            'currency': 'USD',
            'display': '$10.00',
            'name': 'Mentor Subscription (USD)'
        }

def mentor_required(f):
    """Decorator to ensure the logged-in user is an active mentor."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = get_current_user()
        if not user or not user.mentor_profile or not user.mentor_profile.is_active:
            flash('You must be an active mentor to access this page.', 'danger')
            return redirect(url_for('mentor_application'))
        return f(*args, **kwargs)
    return decorated_function
# ----------------------------------------------------
def get_current_user():
    """Fetches the current user object from the database."""
    if 'user_id' in session:
        return db.session.get(User, session['user_id'])
    return None

def is_community_member(user_id, community_id):
    """Checks if a user is an active member of a community."""
    membership = db.session.get(CommunityMembership, (user_id, community_id))
    return membership is not None and not membership.pending_approval

def is_group_member(user_id, group_id):
    """Checks if a user is a member of a group."""
    return db.session.get(GroupMembership, (user_id, group_id)) is not None

def is_community_owner(user_id, community_id):
    """Checks if a user is the owner of a community."""
    community = db.session.get(Community, community_id)
    return community and community.owner_id == user_id

def is_community_admin(user_id, community_id):
    """Checks if a user is an admin (or owner) of a community."""
    if is_community_owner(user_id, community_id):
        return True
    membership = db.session.get(CommunityMembership, (user_id, community_id))
    return membership and membership.is_admin

def is_group_admin(user_id, group_id):
    """Checks if a user is an admin of a group."""
    group_membership = db.session.get(GroupMembership, (user_id, group_id))
    return group_membership and group_membership.is_admin

def get_community_member_list(community_id):
    """Returns a list of all active members (User objects) in a community."""
    memberships = CommunityMembership.query.filter_by(community_id=community_id, pending_approval=False).all()
    user_ids = [m.user_id for m in memberships]
    return User.query.filter(User.id.in_(user_ids)).all()

def get_group_member_list(group_id):
    """Returns a list of all members (User objects) in a group."""
    memberships = GroupMembership.query.filter_by(group_id=group_id).all()
    user_ids = [m.user_id for m in memberships]
    return User.query.filter(User.id.in_(user_ids)).all()


def validate_email(email):
    """Simple regex for basic email format validation."""
    email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(email_regex, email)

def get_ip_and_location():
    """Retrieves the user's IP address and uses a public API for geolocation."""
    ip_address = request.headers.get('X-Forwarded-For', request.remote_addr)
    if ',' in ip_address:
        ip_address = ip_address.split(',')[0].strip()

    location_data = {'ip': ip_address, 'location': 'Unknown', 'country': 'Unknown'}
    
    try:
        if ip_address in ('127.0.0.1', '::1'):
            location_data['location'] = 'Localhost (Development)'
            location_data['country'] = 'NG' # Default to NG for local testing
            print(f"📍 Detected Local IP: {ip_address}")
            return location_data
            
        api_url = f"https://ipinfo.io/{ip_address}/json"
        response = requests.get(api_url, timeout=5)
        response.raise_for_status() 
        
        data = response.json()
        
        city = data.get('city')
        region = data.get('region')
        country = data.get('country')
        
        location_parts = [part for part in [city, region, country] if part]
        
        if location_parts:
            location_data['location'] = ', '.join(location_parts)
            location_data['country'] = country
        
        print(f"🌍 Geolocation Successful for IP {ip_address}: {location_data['location']}")

    except requests.exceptions.RequestException as e:
        print(f"❌ Geolocation API Error for IP {ip_address}: {e}")
    
    return location_data

def get_user_price(location_info):
    """
    Determines the price and currency based on the user's location.
    
    Returns:
        dict: {'amount': int, 'currency': str, 'display': str, 'name': str}
    """
    country = location_info.get('country')
    
    # 25,000 NGN in kobo (NGN prices are generally lower for regional relevance)
    if country == 'NG':
        return {
            'amount': 2500000, # 25000 * 100 kobo 
            'currency': 'NGN',
            'display': '₦25,000.00',
            'name': 'Local NGN'
        }
    else:
        # 50.00 USD in cents (Standard international price)
        return {
            'amount': 5000, # 50.00 * 100 cents
            'currency': 'USD',
            'display': '$50.00',
            'name': 'International USD'
        }



def get_user_mentor_subscription_price(location_info):
    """
    Determines the specific mentor subscription price and currency 
    based on the user's location as requested (₦5k or $10).
    
    Returns:
        dict: {'amount': int, 'currency': str, 'display': str, 'name': str}
    """
    country_code = location_info.get('country')

    if country_code == 'NG':
        # 5,000 NGN in kobo (Paystack/local format)
        return {
            'amount': 5000 * 100, 
            'currency': 'NGN',
            'display': '₦5,000.00',
            'name': 'Nigerian Mentor Subscription'
        }
    else:
        # 10.00 USD in cents (Stripe/international format - assuming Paystack supports USD)
        return {
            'amount': 10 * 100, 
            'currency': 'USD',
            'display': '$10.00',
            'name': 'International Mentor Subscription'
        }




# ----------------------------------------------------
# --- Email Sending Functions ---
# ----------------------------------------------------

def send_welcome_email(recipient_email, recipient_name):
    """Sends a welcome email upon signup."""
    print(f"✅ Attempting to send welcome email to {recipient_name} at {recipient_email}")
    try:
        msg = Message(
            "Welcome to Aura Skills!", 
            recipients=[recipient_email], 
            body=f"Hello {recipient_name},\n\nWelcome to Aura Skills! We're glad to have you."
        )
        mail.send(msg)
        print(f"✅ Welcome email sent to {recipient_name} at {recipient_email}")
        return True
    except Exception as e:
        print(f"❌ Error sending welcome email: {e}")
        return False

def send_login_alert_email(user, ip_address, location):
    """Sends a security alert email upon successful login, including IP/Location."""
    subject = "⚠️ New Login Detected on Your Aura Skills Account"
    login_time = datetime.now().strftime("%Y-%m-%d at %I:%M:%S %p")
    
    body = f"""
Hello {user.name},

A successful login to your Aura Skills account was just detected.

Time: {login_time}
Email: {user.email}
IP Address: {ip_address} 
Location: {location}

If this was you, you can safely ignore this alert.
"""
    
    msg = Message(subject, recipients=[user.email], body=body)
    
    try:
        mail.send(msg) 
        print(f"✅ Login alert email sent to {user.email}")
        return True
    except Exception as e:
        print(f"❌ Error sending login alert email to {user.email}: {e}")
        return False
def send_logout_email(user):
    """Sends a confirmation email upon user logout."""
    subject = "🚪 Logout Confirmation for Your Aura Skills Account"
    logout_time = datetime.now().strftime("%Y-%m-%d at %I:%M:%S %p")
    
    body = f"""
Hello {user.name},

You have successfully logged out of your Aura Skills account.

Time of Logout: {logout_time}
Email: {user.email}

If you did not initiate this action, please log in immediately if you think your account may be compromised.
"""
    
    # 🔑 FIX APPLIED: Using MailMessage instead of the conflicting Message model
    msg = MailMessage(subject, recipients=[user.email], body=body)
    
    try:
        mail.send(msg) 
        print(f"✅ Logout confirmation email sent to {user.email}")
        return True
    except Exception as e:
        print(f"❌ Error sending logout confirmation email to {user.email}: {e}")
        return False
def send_profile_update_email(user, update_type):
    """Sends a security alert email upon a successful profile update."""
    subject = f"✅ Your Aura Skills Profile Was Updated: {update_type}"
    update_time = datetime.now().strftime("%Y-%m-%d at %I:%M:%S %p")
    
    body = f"""
Hello {user.name},

This is a confirmation that your Aura Skills profile was successfully updated.

Details:
Update Type: {update_type}
Time: {update_time}
Email: {user.email}

If you made this change, you can safely ignore this email. 
If you did NOT authorize this change, please log in immediately and change your password.
"""
    
    msg = Message(subject, recipients=[user.email], body=body)
    
    try:
        mail.send(msg) 
        print(f"✅ Profile update alert email sent for {update_type} to {user.email}")
        return True
    except Exception as e:
        print(f"❌ Error sending profile update email to {user.email}: {e}")
        return False
def send_password_reset_email(user):
    """Generates a token and sends a password reset link to the user's email."""
    # 1. Generate a secure, URL-safe token
    token = secrets.token_urlsafe(32)
    expiration = datetime.now() + timedelta(hours=1) # Token is valid for 1 hour

    # 2. Store the token and expiration in the database
    user.reset_token = token
    user.token_expiration = expiration
    db.session.commit()

    # 3. Create the password reset link
    reset_url = url_for('reset_password', token=token, _external=True)

    subject = "🔒 Aura Skills Password Reset Request"
    body = f"""
Hello {user.name},

We received a request to reset the password for your Aura Skills account.

To reset your password, please click on the following link:
{reset_url}

This link is valid for 1 hour and can only be used once.

If you did not request a password reset, please ignore this email. Your password will remain unchanged.

Thanks,
The Aura Skills Team
"""
    
    # 🚨 FIX APPLIED HERE: Changed 'Message' to 'MailMessage' 
    # to match your aliased import: 'from flask_mail import Message as MailMessage'
    msg = MailMessage(subject, recipients=[user.email], body=body) 
    
    try:
        mail.send(msg) 
        print(f"✅ Password reset email sent to {user.email} with token: {token}")
        return True
    except Exception as e:
        # Optionally, you might want to log 'e' to a more robust system 
        # instead of just printing it.
        print(f"❌ Error sending password reset email to {user.email}: {e}")
        return False
    
def send_user_confirmation_email(recipient_email, recipient_name):
    """Sends a friendly confirmation email to the user after contact form submission."""
    subject = "✅ Your Contact Request Has Been Received"
    body = f"""
Dear {recipient_name},

Thank you for reaching out to Aura Skills. We have successfully received your message and 
a member of our support team will get back to you shortly, usually within 24 hours.

If your inquiry is urgent, please refer to the phone number on our contact page.

Best regards,
The Aura Skills Team
"""
    
    msg = Message(subject, recipients=[recipient_email], body=body)
    try:
        mail.send(msg)
        print(f"✅ User confirmation email sent to {recipient_email}")
        return True
    except Exception as e:
        print(f"❌ Error sending user confirmation email: {e}")
        return False


def send_contact_form_email(sender_name, sender_email, topic, message_body):
    """Sends the user's contact message to the defined CONTACT_RECIPIENT."""
    
    # Structure the email body for the support team
    body = f"""
A new contact request has been submitted via the Aura Skills website form:

Sender Name: {sender_name}
Sender Email: {sender_email}
Topic: {topic.upper()}
---
Message:
{message_body}
---
Please respond directly to {sender_email} within 24 hours.
"""
    
    subject = f"[Aura Support] New Inquiry: {topic.title()} from {sender_name}"
    
    msg = Message(
        subject,
        # Set the reply-to header so your response goes directly to the user
        reply_to=sender_email, 
        recipients=[CONTACT_RECIPIENT], # Your support email address
        body=body
    )
    
    try:
        mail.send(msg) 
        print(f"✅ Contact form email sent for topic: {topic}")
        return True
    except Exception as e:
        print(f"❌ Error sending contact form email: {e}")
        return False


# ----------------------------------------------------
# --- Application Routes ---
# ----------------------------------------------------

## 🏠 Main Routes

@app.route('/api/toggle_screen_reader_mode', methods=['POST'])
def api_toggle_screen_reader_mode():
    """API endpoint to toggle the screen reader mode using AJAX."""
    current_mode = session.get('screen_reader_mode', False)
    session['screen_reader_mode'] = not current_mode
    
    return jsonify({
        'status': 'success', 
        'mode_enabled': session['screen_reader_mode'],
        'message': 'Accessibility mode ' + ('enabled' if session['screen_reader_mode'] else 'disabled')
    })

# --- 2. The Traditional Redirect Endpoint (Optional, good for non-AJAX forms/links) ---
@app.route('/toggle_screen_reader_mode', methods=['POST'])
def toggle_screen_reader_mode():
    """
    Toggles the screen reader (accessibility) mode setting in the user's session.
    Redirects the user back.
    """
    current_mode = session.get('screen_reader_mode', False)
    session['screen_reader_mode'] = not current_mode
    
    if session['screen_reader_mode']:
        flash('Screen Reader / Accessibility Mode Enabled.', 'info')
    else:
        flash('Screen Reader / Accessibility Mode Disabled.', 'info')

    # Redirect the user back to the page they came from, or the index if unknown
    return redirect(request.referrer or url_for('index'))


@app.route('/')
def index():
    is_logged_in = 'user_id' in session

    # ✅ Fetch last 5 latest blog posts
    latest_posts = BlogPost.query.order_by(BlogPost.created_at.desc()).limit(5).all()

    return render_template('index.html', 
                           is_logged_in=is_logged_in,
                           latest_posts=latest_posts)

@app.route('/about')
def about():
    # Assume 'about.html' exists
    return render_template('about.html')

@app.route('/logout')
def logout():
    user = None
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
    session.pop('user_id', None)
    if user:
        send_logout_email(user)
        flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
def dashboard():
    """Displays the user's dashboard, requires login."""
    if 'user_id' not in session:
        flash('Please log in to access the dashboard.', 'error')
        return redirect(url_for('login')) 
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    if user is None:
        session.pop('user_id', None)
        flash('User account not found.', 'error')
        return redirect(url_for('login'))

    # Assume 'dashboard.html' exists
    return render_template('dashboard.html', user=user)

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    errors = {}
    values = {}
    if request.method == 'POST':
        sender_name = request.form.get('name')
        sender_email = request.form.get('email')
        topic = request.form.get('topic')
        message_body = request.form.get('message')

        values = {'name': sender_name, 'email': sender_email, 'topic': topic, 'message': message_body}

        if not sender_name: errors['name'] = 'Name is required.'
        if not validate_email(sender_email): errors['email'] = 'Invalid email format.'
        if not topic: errors['topic'] = 'Topic is required.'
        if not message_body: errors['message'] = 'Message body is required.'

        if not errors:
            if send_contact_form_email(sender_name, sender_email, topic, message_body):
                send_user_confirmation_email(sender_email, sender_name)
                flash('Your message has been sent successfully! We will be in touch shortly.', 'success')
                return redirect(url_for('contact'))
            else:
                flash('A server error occurred while sending your message. Please try again later.', 'error')

        return render_template('contact.html', errors=errors, values=values), 400
    
    return render_template('contact.html', errors={}, values={})

## 🔐 Auth Routes
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        full_name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        errors = {}
        
        # Simple Validation Checks
        if not full_name: errors['name'] = 'Name is required.'
        if not validate_email(email): errors['email'] = 'Invalid email format.'
        if User.query.filter_by(email=email).first(): errors['email'] = 'Email already registered.'
        if len(password or '') < 6: errors['password'] = 'Password must be at least 6 characters.'

        if not errors:
            # 1. Get IP and Location Data
            location_info = get_ip_and_location() 

            # 2. Secure Hashing: Hash the password before storing it
            hashed_password = generate_password_hash(password, method='pbkdf2:sha256') 
            
            # 3. Create User with IP/Location Data
            new_user = User(
                name=full_name, 
                email=email, 
                password=hashed_password,
                last_login_ip=location_info['ip'], 
                last_login_location=location_info['location']
            )
            try:
                db.session.add(new_user)
                db.session.commit()
                send_welcome_email(new_user.email, new_user.name)
                
                # After successful signup, log the user in
                session['user_id'] = new_user.id
                flash('Account created successfully! Welcome!', 'success')
                return redirect(url_for('dashboard')) 
            except Exception as e:
                db.session.rollback()
                errors['general'] = f'Database Error: {e}. Try again.'
                return render_template('signup.html', errors=errors, values={'name': full_name, 'email': email}), 500
        
        return render_template('signup.html', errors=errors, values={'name': full_name, 'email': email}), 400

    return render_template('signup.html', errors={}, values={})

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Handles rendering the login form (GET) and processing authentication (POST)."""
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        errors = {}
        user = User.query.filter_by(email=email).first()
        
        # Validation and Authentication
        if user is None:
            errors['general'] = 'Invalid email or password.' 
        elif not check_password_hash(user.password, password): 
            errors['general'] = 'Invalid email or password.' 
        
        # Handle Errors
        if errors:
            flash(errors['general'], 'error')
            return render_template('login.html', errors=errors, values={'email': email}), 401
        
        # Successful Login - Capture IP and Location, Update DB
        location_info = get_ip_and_location()

        # Send alert email *if* the location has significantly changed (optional security check)
        if user.last_login_location != 'Localhost (Development)' and user.last_login_location != location_info['location']:
             send_login_alert_email(user, location_info['ip'], location_info['location'])
        
        # Update the user's IP and location in the database
        user.last_login_ip = location_info['ip']
        user.last_login_location = location_info['location']
        db.session.commit()
        
        # Start the user session by storing user_id
        session['user_id'] = user.id 
        flash('Login successful!', 'success')
        
        # Redirect to the main dashboard
        return redirect(url_for('dashboard'))

    # Handle GET request
    return render_template('login.html', errors={}, values={})

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Renders the forgotten password form and handles email submission."""
    if request.method == 'POST':
        email = request.form.get('email')
        
        user = User.query.filter_by(email=email).first()
        
        if user:
            send_password_reset_email(user)
        
        flash('If an account with that email address exists, a password reset link has been sent.', 'info')
        return redirect(url_for('login')) 
        
    return render_template('forgot_password.html', errors={}, values={})


@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Validates the token and allows the user to set a new password."""
    # 1. Find the user with the matching token
    user = User.query.filter_by(reset_token=token).first()

    # 2. Check for Token Validity
    is_expired = user and user.token_expiration < datetime.now()
    
    if user is None or is_expired:
        flash('Invalid or expired password reset link. Please try again.', 'error')
        if user:
            user.reset_token = None
            user.token_expiration = None
            db.session.commit()
        return redirect(url_for('forgot_password'))
    
    # 3. Handle POST request (User submits new password)
    if request.method == 'POST':
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        errors = {}
        
        if len(new_password or '') < 6:
            errors['new_password'] = 'Password must be at least 6 characters.'
        if new_password != confirm_password:
            errors['confirm_password'] = 'Passwords do not match.'

        if not errors:
            # Hash and set the new password
            user.password = generate_password_hash(new_password, method='pbkdf2:sha256')
            # Invalidate the token after successful use
            user.reset_token = None 
            user.token_expiration = None
            db.session.commit()
            
            flash('Your password has been successfully reset. Please log in.', 'success')
            return redirect(url_for('login'))
        
        return render_template('reset_password.html', token=token, errors=errors), 400

    # 4. Handle GET request (Display the new password form)
    return render_template('reset_password.html', token=token, errors={})

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    """Displays user profile and handles updates (Name, Email, Password)."""
    if 'user_id' not in session:
        return redirect(url_for('login')) 
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    if user is None:
        session.pop('user_id', None)
        flash('User account not found.', 'error')
        return redirect(url_for('login'))

    errors = {}

    if request.method == 'POST':
        form_type = request.form.get('form_type')
        
        try:
            if form_type == 'general_update':
                new_name = request.form.get('name')
                new_email = request.form.get('email')
                
                if new_email != user.email and User.query.filter_by(email=new_email).first():
                    errors['email'] = 'Email already registered by another account.'

                if not errors:
                    update_detail = []
                    if new_name != user.name:
                        update_detail.append("Name")
                    if new_email != user.email:
                        update_detail.append("Email")
                        
                    user.name = new_name
                    user.email = new_email
                    db.session.commit()
                    flash('Name and email updated successfully!', 'success')
                    
                    if update_detail:
                        send_profile_update_email(user, " and ".join(update_detail))
                        
            elif form_type == 'password_update':
                old_password = request.form.get('old_password')
                new_password = request.form.get('new_password')
                
                if not check_password_hash(user.password, old_password):
                    errors['old_password'] = 'Incorrect current password.'
                
                if len(new_password or '') < 6:
                    errors['new_password'] = 'New password must be at least 6 characters.'
                
                if not errors:
                    user.password = generate_password_hash(new_password, method='pbkdf2:sha256')
                    db.session.commit()
                    flash('Your password has been changed successfully!', 'success')
                    send_profile_update_email(user, "Password Change")
            
            if errors:
                return render_template('profile.html', user=user, errors=errors), 400

            # Redirect after successful POST to avoid re-submission
            return redirect(url_for('profile'))

        except Exception as e:
            db.session.rollback()
            flash(f'An unexpected error occurred: {e}', 'error')
            return render_template('profile.html', user=user, errors=errors), 500

    return render_template('profile.html', user=user, errors=errors)



def get_or_create_paystack_plan(price_info):
    """
    Checks for and, if necessary, creates a Paystack Plan for a recurring charge.
    Returns the required 'plan_code'.
    """
    # Explicitly declare globals to fix NameError for variables defined at module scope
    global PAYSTACK_PLAN_URL, MOCK_PLANS, MOCK_API_CALLS
    
    amount = price_info['amount']
    currency = price_info['currency']
    
    # Unique Plan ID based on price, currency, and interval
    plan_key = f"monthly-{amount}-{currency}" 

    # --- MOCKING LOGIC START ---
    if MOCK_API_CALLS:
        if plan_key not in MOCK_PLANS:
            # Simulate success response from Paystack
            mock_plan_code = f"PLN_MOCK_{currency}_{amount}"
            MOCK_PLANS[plan_key] = mock_plan_code 
            print(f"✨ MOCKED Paystack Plan Creation Success: {mock_plan_code}")
        return MOCK_PLANS[plan_key]
    # --- MOCKING LOGIC END ---

    if plan_key in MOCK_PLANS:
        return MOCK_PLANS[plan_key]

    plan_payload = {
        'name': price_info['name'],
        'interval': 'monthly',
        'amount': amount, # in kobo/cents
        'currency': currency,
    }

    try:
        # In a real app, this creates the plan on Paystack
        response = requests.post(PAYSTACK_PLAN_URL, headers=get_headers(), json=plan_payload, timeout=10)
        response.raise_for_status() 
        data = response.json()
        
        if data['status']:
            plan_code = data['data']['plan_code']
            MOCK_PLANS[plan_key] = plan_code # Store for future checks
            print(f"✨ Created Paystack Plan: {plan_code}")
            return plan_code
        else:
            print(f"Paystack Plan Creation Failed: {data.get('message')}")
            # Fallback logic for API failure
            mock_plan_code = f"PLN_{currency}_{amount}_{int(time.time())}"
            MOCK_PLANS[plan_key] = mock_plan_code
            return mock_plan_code

    except requests.exceptions.RequestException as e:
        print(f"Paystack API Request Error during Plan Creation: {e}")
        # Fallback logic for network failure
        mock_plan_code = f"PLN_{currency}_{amount}_{int(time.time())}"
        MOCK_PLANS[plan_key] = mock_plan_code
        return mock_plan_code


# --- Core Webhook Route ---
@app.route('/paystack-webhook', methods=['POST'])
def paystack_webhook():
    """
    Paystack webhook handler for securing premium access on subscription events.
    This handles both initial payment and monthly renewals.
    """
    # Explicitly declare global for the constant read
    global PAYSTACK_SECRET_KEY
    
    signature = request.headers.get('x-paystack-signature')
    event_payload = request.data 

    # 1. Verify the webhook signature against your SECRET_KEY
    computed_signature = hmac.new(
        key=PAYSTACK_SECRET_KEY.encode('utf-8'),
        msg=event_payload,
        digestmod=hashlib.sha512
    ).hexdigest()

    if signature != computed_signature:
        print("❌ Webhook Security Error: Invalid signature received.")
        return {'status': 'error', 'message': 'Invalid signature'}, 401

    try:
        data = json.loads(event_payload.decode('utf-8'))
    except json.JSONDecodeError:
        print("❌ Webhook Error: Invalid JSON payload.")
        return {'status': 'error', 'message': 'Invalid JSON'}, 400

    event_type = data.get('event')
    transaction_data = data.get('data', {})
    user_email = transaction_data.get('customer', {}).get('email')
    
    # Retrieve user using the rich User model
    user = User.query.filter_by(email=user_email).first()

    if not user:
        # If user is not found, log error but return 200 so Paystack doesn't retry
        print(f"⚠️ Webhook received event for unknown user: {user_email}")
        return {'status': 'ok', 'message': 'User not found, but event processed'}, 200

    # 2. Handle Subscription Success (Initial or Renewal)
    if event_type == 'charge.success' and transaction_data.get('status') == 'success':
        plan_code = transaction_data.get('plan')
        
        if plan_code:
            # This is a successful subscription charge (initial or renewal)
            user.is_premium = True
            # UPDATED: Set subscription end date to 30 days from now (approx one month)
            user.subscription_end_date = datetime.utcnow() + timedelta(days=30) 
            db.session.commit()
            print(f"✅ Webhook Success: User {user_email} granted/maintained PREMIUM access via Plan {plan_code}.")
            return {'status': 'ok', 'message': 'Subscription active, access granted'}, 200
        
    # 3. Handle Subscription Failure/Disable
    if event_type == 'subscription.disable' or event_type == 'invoice.payment_failed':
        # Subscription disabled (e.g., cancelled by user or multiple failed renewal attempts)
        user.is_premium = False
        user.subscription_end_date = None # UPDATED: Clear end date upon revocation
        db.session.commit()
        print(f"🔴 Webhook Warning: User {user_email} access REVOKED due to {event_type}.")
        return {'status': 'ok', 'message': 'Subscription disabled, access revoked'}, 200

    # Acknowledge receipt of any other event
    return {'status': 'ok', 'message': 'Event received'}, 200


@app.route('/pricing')
def pricing():
    is_logged_in = 'user_id' in session
    if not is_logged_in:
        flash("Please log in to see your personalized price.", 'info')

    location_info = get_ip_and_location()
    recommended_price = get_user_price(location_info)
    location_data = location_info['location']
    
    # Fetch user status for display
    user_status = "Free User"
    if is_logged_in:
        user = User.query.get(session['user_id'])
        if user and user.is_premium:
            if user.subscription_end_date and user.subscription_end_date < datetime.utcnow() + timedelta(days=7):
                 user_status = "Premium Subscriber (Expiring Soon!)"
            else:
                 user_status = "Premium Subscriber"
    
    # NOTE: You need to provide a template named 'pricing.html' for this to work.
    return render_template(
        'pricing.html',
        is_logged_in=is_logged_in,
        location_data=location_data,
        recommended_price=recommended_price,
        user_status=user_status
    )

@app.route('/initiate_payment', methods=['POST'])
def initiate_payment():
    """Initializes a Paystack *Subscription* transaction."""
    if 'user_id' not in session:
        flash('Please log in to initiate payment.', 'error')
        return redirect(url_for('login')) 

    user = User.query.get(session['user_id'])
    if not user:
        flash('User account not found.', 'error')
        return redirect(url_for('pricing'))
        
    location_info = get_ip_and_location() 
    recommended_price = get_user_price(location_info)
    
    # 1. GET OR CREATE THE PAYSTACK PLAN
    # This is the essential step for recurring billing.
    plan_code = get_or_create_paystack_plan(recommended_price)
    
    # 2. Prepare Payload for Paystack
    payload = {
        'email': user.email, 
        'currency': recommended_price['currency'], 
        'plan': plan_code, # <<< CRITICAL: Use plan code for subscription
        'metadata': {'user_id': user.id, 'plan_code': plan_code},
        'callback_url': url_for('payment_callback', _external=True) 
    }

    # --- MOCKING LOGIC FOR INITIATE PAYMENT START ---
    global MOCK_API_CALLS
    if MOCK_API_CALLS:
        # Simulate a successful response with a fake URL
        authorization_url = url_for('payment_callback', reference="mock_ref_123", _external=True)
        print(f"✅ MOCKED API Call: Redirecting to {authorization_url}")
        return redirect(authorization_url)
    # --- MOCKING LOGIC END ---

    try:
        # 3. Call Paystack Initialization API
        # Explicitly declare global for the constant read
        global PAYSTACK_INIT_URL
        response = requests.post(PAYSTACK_INIT_URL, headers=get_headers(), json=payload, timeout=10)
        response.raise_for_status() 
        
        data = response.json()
        
        if data['status'] and data['data']['authorization_url']:
            # 4. Success! Redirect to the Paystack checkout page
            authorization_url = data['data']['authorization_url']
            return redirect(authorization_url)
        else:
            print(f"Paystack API Response Error: {data.get('message', 'No message')}")
            flash('Payment initialization failed: Invalid response from gateway.', 'error')
            return redirect(url_for('pricing'))

    except requests.exceptions.RequestException as e:
        print(f"Paystack API Request Error: {e}")
        # The original error flash message is here
        flash('Payment gateway connection error. Please try again.', 'error')
        return redirect(url_for('pricing'))

@app.route('/payment-callback')
def payment_callback():
    """
    Verifies the transaction after the user returns from Paystack.
    Updates user access immediately upon successful verification.
    """
    # Explicitly declare global for the constant read
    global PAYSTACK_VERIFY_BASE_URL, MOCK_API_CALLS
    
    reference = request.args.get('reference')
    if not reference:
        flash('Payment verification failed: No transaction reference provided.', 'error')
        return redirect(url_for('pricing'))
        
    # --- Load User for Immediate Access Grant ---
    user = None
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
    
    if not user:
        flash('Payment verification failed: User session lost.', 'error')
        return redirect(url_for('pricing'))

    # --- MOCKING LOGIC FOR VERIFICATION START ---
    if MOCK_API_CALLS and "mock_ref" in reference:
        # 1. Grant Access Immediately (for smooth UX in mock)
        user.is_premium = True
        # UPDATED: Set subscription end date for mock flow
        user.subscription_end_date = datetime.utcnow() + timedelta(days=30) 
        db.session.commit() 
        
        # 2. Redirect
        flash(f'Subscription payment successful (MOCKED)! Access granted.', 'success')
        return redirect(url_for('premium'))
    # --- MOCKING LOGIC END ---
    
    PAYSTACK_VERIFY_URL = PAYSTACK_VERIFY_BASE_URL + reference

    try:
        # 1. Call Paystack Verification API
        response = requests.get(PAYSTACK_VERIFY_URL, headers=get_headers(), timeout=10)
        response.raise_for_status()
        verification_data = response.json()

        if verification_data['status'] and verification_data['data']['status'] == 'success':
            # Verification Success. 
            # 2. Grant Access Immediately (The webhook will confirm later)
            user.is_premium = True
            # UPDATED: Set subscription end date for real flow
            user.subscription_end_date = datetime.utcnow() + timedelta(days=30) 
            db.session.commit()
            
            # 3. Redirect
            flash(f'Subscription payment successful! Your access has been granted.', 'success')
            return redirect(url_for('premium'))
        else:
            flash(f'Subscription payment failed: {verification_data.get("message", "Transaction not successful")}. Please try again.', 'error')
            return redirect(url_for('pricing'))

    except requests.exceptions.RequestException as e:
        print(f"Paystack Verification Error: {e}")
        flash('Could not verify payment due to a server error. Please contact support.', 'error')
        return redirect(url_for('pricing'))

# NOTE: Ensure 'from google import genai' and 'import os' are at the top of your file.

# ----------------------------------------------------
# --- Gemini AI Configuration ---
# ----------------------------------------------------
GEMINI_MODEL_NAME = 'gemini-2.5-flash'
# FIX APPLIED: Key is now assigned directly as a string, NOT loaded via os.getenv() incorrectly.
GEMINI_API_KEY = "AIzaSyAIE9ua8s3ZoV42yrC73a9BKHZh_eidiUU" 

gemini_client = None
gemini_chat_session = None


# --- Gemini AI Initialization ---
try:
    if GEMINI_API_KEY:
        gemini_client = genai.Client(api_key=GEMINI_API_KEY)
        # Initialize a multi-turn chat session globally for the application
        # NOTE: In a production app with multiple users, you'd create a new chat session per user/session.
        gemini_chat_session = gemini_client.chats.create(model=GEMINI_MODEL_NAME)
        print("✅ Gemini AI Assistant initialized and chat session ready.")
    else:
        print("⚠️ GEMINI_API_KEY not found. AI features disabled.")
        
except Exception as e:
    # Check your console for the precise error message here!
    print(f"❌ Error initializing Gemini client: {e}")
    gemini_client = None
    gemini_chat_session = None

@app.route('/ask_ai', methods=['POST'])
@login_required # Ensure only logged-in users can use the AI assistant
def ask_ai():
    """
    Handles POST requests from the front-end chatbot to send a message
    to the Gemini AI Assistant and returns the response.
    """
    global gemini_chat_session
    
    # 1. Check for API readiness
    if gemini_chat_session is None:
        # This is the message you are currently seeing
        return jsonify({
            "error": "AI Assistant is unavailable.", 
            "response": "Sorry, the AI Assistant service is currently offline. Please contact support."
        }), 503 # Service Unavailable
    
    # 2. Get the prompt from the AJAX request
    data = request.get_json()
    user_prompt = data.get('prompt')
    
    if not user_prompt:
        return jsonify({"error": "No prompt provided."}), 400
    
    # Example context addition:
    contextual_prompt = f"Regarding the current lesson (Web Dev: Beginner Track), the user asks: {user_prompt}"
    
    try:
        # 3. Send the message to the Gemini chat session
        response = gemini_chat_session.send_message(contextual_prompt)
        
        # 4. Return the AI's response text
        return jsonify({"response": response.text})
        
    except Exception as e:
        print(f"Gemini API Error: {e}")
        return jsonify({
            "error": f"API call failed: {e}",
            "response": "I'm having trouble connecting right now. Please try again later."
        }), 500

# ----------------------------------------------------
# --- PREMIUM COURSES ROUTE (EXISTING CODE) ---
# ----------------------------------------------------

@app.route('/premium-courses-details')
def premium():
    """
    Secured route for premium content.
    Handles redirection to pricing if subscription has expired.
    """
    if 'user_id' not in session:
        flash('You must be logged in to access premium content.', 'error')
        return redirect(url_for('login'))
    
    # Assuming User.query.get is available, using db.session.get is better practice
    user = db.session.get(User, session['user_id']) 
    
    # Check 1: User exists and is flagged as premium
    if not user or not user.is_premium:
        flash('Access Denied. Please subscribe to view premium courses.', 'error')
        return redirect(url_for('pricing'))

    # CHECK 2: Subscription Expiration Logic
    if user.subscription_end_date and user.subscription_end_date < datetime.utcnow():
        # Subscription has expired! Revoke access flag, clear date, commit changes.
        user.is_premium = False
        user.subscription_end_date = None 
        db.session.commit()
        
        flash('Your premium subscription has expired. Please renew your subscription.', 'warning')
        return redirect(url_for('pricing'))
        
    # NOTE: You need to provide a template named 'course-player.html' for this to work.
    return render_template('course-player.html')













# ... (other Flask routes and application initialization) ...

@app.route('/courses-details')
def coursesdetails():
    # Enforce login for this page too
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('course-details.html')

# AFTER: (Remove the login check)
@app.route('/courses')
def courses():
    # Pass a variable to the template to indicate if the user is logged in
    # 'user_id' in session is the standard way to check for Flask-Login/session-based auth
    is_logged_in = 'user_id' in session
    # The page is now accessible by everyone
    return render_template('courses.html', is_logged_in=is_logged_in)











@app.route('/community/<int:community_id>/add_admin/<int:member_id>', methods=['POST'])
def community_add_admin(community_id, member_id):
    """Allows the community owner to grant admin status to a member."""
    user = get_current_user()
    
    # 🛑 ONLY OWNER CAN ADD ADMINS
    if not user or not is_community_owner(user.id, community_id):
        flash('Only the community owner can grant admin privileges.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    membership = CommunityMembership.query.filter_by(
        user_id=member_id, 
        community_id=community_id,
        pending_approval=False
    ).first()
    
    if membership:
        if membership.is_admin:
            flash('User is already a community admin.', 'warning')
        else:
            membership.is_admin = True
            db.session.commit()
            # In a real app, send a notification to the promoted user
            flash(f'Admin privileges granted to user {member_id}.', 'success')
    else:
        flash('User is not an active member of this community.', 'warning')

    return redirect(url_for('community_view', community_id=community_id))

@app.route('/community/<int:community_id>/remove_admin/<int:member_id>', methods=['POST'])
def community_remove_admin(community_id, member_id):
    """Community owner removes an admin (cannot remove self)."""
    user = get_current_user()
    
    # 🛑 ONLY OWNER CAN REMOVE ADMINS
    if not user or not is_community_owner(user.id, community_id):
        flash('Only the community owner can remove other admins.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))
    
    if user.id == member_id:
        flash('You cannot remove yourself as owner.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    membership = CommunityMembership.query.filter_by(
        user_id=member_id, 
        community_id=community_id
    ).first()

    if membership and membership.is_admin:
        membership.is_admin = False
        db.session.commit()
        flash(f'Admin privileges revoked from user {member_id}.', 'success')
    else:
        flash('User is not a community admin or not found.', 'warning')

    return redirect(url_for('community_view', community_id=community_id))

# ----------------------------------------------------
# --- Group Management Routes (NEW) ---
# ----------------------------------------------------

@app.route('/group/<int:group_id>/request_join', methods=['POST'])
def group_request_join(group_id):
    """Allows a community member to request to join a group."""
    user = get_current_user()
    group = db.session.get(Group, group_id)
    
    if not user or not group:
        flash('Authentication or group error.', 'danger')
        return redirect(url_for('commudashboard'))
        
    community_id = group.community_id
    
    if not is_community_member(user.id, community_id):
        flash('You must be a member of the parent community to join this group.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    if is_group_member(user.id, group_id):
        flash('You are already a member of this group.', 'info')
        return redirect(url_for('group_view', group_id=group_id))

    # This simplified version just notifies the user that the request is sent, 
    # requiring an admin to manually add them (which is the implied 'request' mechanism here).
    flash(f'Your request to join "{group.name}" has been noted. A group admin must add you manually.', 'info')
    
    # In a real app, you would notify group admins here.
    
    return redirect(url_for('community_view', community_id=community_id))


@app.route('/group/<int:group_id>/remove/<int:member_id>', methods=['POST'])
def group_remove_member(group_id, member_id):
    """Allows a group admin or community admin to remove a user from a group."""
    user = get_current_user()
    group = db.session.get(Group, group_id)

    if not user or not group:
        flash('Error.', 'danger')
        return redirect(url_for('commudashboard'))
        
    # Check if the current user has permission (Group Admin or Community Admin)
    is_allowed = is_group_admin(user.id, group_id) or is_community_admin(user.id, group.community_id)
    
    if not is_allowed:
        flash('Permission denied. Only admins can remove members from a group.', 'danger')
        return redirect(url_for('group_view', group_id=group_id))

    if member_id == user.id:
        flash('You cannot remove yourself this way. Please use the Leave Group button.', 'warning')
        return redirect(url_for('group_view', group_id=group_id))
        
    membership = GroupMembership.query.filter_by(user_id=member_id, group_id=group_id).first()

    if membership:
        db.session.delete(membership)
        db.session.commit()
        flash(f'User {member_id} removed from the group "{group.name}".', 'success')
    else:
        flash('User is not a member of this group.', 'warning')

    return redirect(url_for('group_view', group_id=group_id))

# ----------------------------------------------------
# --- Chat & File Routes (UPDATED and NEW) ---
# ----------------------------------------------------

@app.route('/group/<int:group_id>/send', methods=['POST'])
def send_message(group_id):
    """API endpoint to send a message to a group, handling files, replies, and announcements."""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401
        
    user = get_current_user()
    group = db.session.get(Group, group_id)
    content = request.form.get('content')
    reply_to_id = request.form.get('reply_to_id')
    
    if not is_group_member(user.id, group_id):
        return jsonify({'success': False, 'message': 'Not a member.'}), 403

    is_admin_or_owner = is_group_admin(user.id, group_id) or is_community_admin(user.id, group.community_id)

    # 1. CHECK GROUP LOCK AND ANNOUNCEMENT RESTRICTION
    if group.is_locked and not is_admin_or_owner:
        return jsonify({'success': False, 'message': 'This group is locked by an admin.'}), 403
            
    if group.name == '📣 Announcements' and not is_community_admin(user.id, group.community_id):
        return jsonify({'success': False, 'message': 'Only community admins can post in announcements.'}), 403

    # 2. HANDLE FILE UPLOAD
    file_path = None
    if 'file' in request.files:
        uploaded_file = request.files['file']
        if uploaded_file.filename != '':
            # Simple, non-secure filename construction (needs improvement in production)
            filename = secrets.token_urlsafe(16) + os.path.splitext(uploaded_file.filename)[1]
            secure_path = os.path.join(app.config['FILE_UPLOAD_PATH'], filename)
            uploaded_file.save(secure_path)
            file_path = secure_path
            
    if not content and not file_path:
        return jsonify({'success': False, 'message': 'Message or file cannot be empty.'}), 400

    # 3. CREATE MESSAGE
    new_message = Message(
        group_id=group_id,
        user_id=user.id,
        content=content.strip() if content else '',
        reply_to_id=reply_to_id if reply_to_id else None,
        file_path=file_path # Store the file path
    )
    db.session.add(new_message)
    db.session.commit()

    flash('Message sent!', 'success')
    return redirect(url_for('group_view', group_id=group_id))

@app.route('/file/<int:message_id>/download')
def download_file(message_id):
    """NEW: Serves an uploaded file for download, restricted to group members."""
    user = get_current_user()
    
    if not user:
        flash('You must be logged in to download files.', 'warning')
        return redirect(url_for('login'))

    message = db.session.get(Message, message_id)
    
    if not message or not message.file_path or message.deleted_for_all:
        flash('File not found or was deleted.', 'danger')
        return redirect(url_for('commudashboard')) 

    # Security check: User must be a member of the group to download the file
    if not is_group_member(user.id, message.group_id):
        flash('Permission denied. You must be a group member.', 'danger')
        return redirect(url_for('group_view', group_id=message.group_id))

    # Extract the filename from the file_path
    filename = os.path.basename(message.file_path)
    
    try:
        # Use send_from_directory for secure file serving
        return send_from_directory(
            app.config['FILE_UPLOAD_PATH'], 
            filename, 
            as_attachment=True,
            download_name=filename # Use the actual filename for the downloaded file
        )
    except FileNotFoundError:
        flash('The requested file could not be found on the server.', 'danger')
        abort(404)


@app.route('/group/<int:group_id>/<int:message_id>/edit', methods=['POST'])
def edit_message(group_id, message_id):
    """Allows a user to edit their own message within 10 minutes (600 seconds)."""
    user = get_current_user()
    if not user:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401
    
    message = db.session.get(Message, message_id)
    new_content = request.form.get('content')
    
    if not message or message.group_id != group_id:
        return jsonify({'success': False, 'message': 'Message not found.'}), 404
        
    if message.user_id != user.id:
        return jsonify({'success': False, 'message': 'You can only edit your own messages.'}), 403
    
    # 🛑 10-minute edit restriction check
    edit_deadline = message.timestamp + timedelta(minutes=10)
    if datetime.utcnow() > edit_deadline:
        return jsonify({'success': False, 'message': 'Cannot edit messages older than 10 minutes.'}), 403
    
    if new_content and new_content.strip():
        message.content = new_content.strip()
        # message.edited_at = datetime.utcnow() # Recommended tracking field
        db.session.commit()
        return jsonify({'success': True, 'message': 'Message updated.'})
        
    return jsonify({'success': False, 'message': 'Content cannot be empty.'})


@app.route('/group/<int:group_id>/message/<int:message_id>/delete', methods=['POST'])
def delete_message(group_id, message_id):
    """
    Handles the deletion of a message.
    Messages are hard-deleted for all within 10 minutes if sender, or by admin at any time.
    """
    if 'user_id' not in session:
        flash('You must be logged in to perform this action.', 'warning')
        return redirect(url_for('login'))

    user = get_current_user()
    message = db.session.get(Message, message_id)
    
    if not message or message.group_id != group_id or message.deleted_for_all:
        flash('Message not found or already deleted.', 'danger')
        return redirect(url_for('group_view', group_id=group_id))
    
    if not is_group_member(user.id, group_id):
        flash('Permission denied.', 'danger')
        return redirect(url_for('group_view', group_id=group_id))

    is_admin = is_group_admin(user.id, group_id) or is_community_admin(user.id, message.group.community_id)
    time_diff_seconds = (datetime.utcnow() - message.timestamp).total_seconds()
    
    try:
        if message.user_id == user.id:
            # User is the sender (Self-Deletion Logic)
            if time_diff_seconds < 600: # 🛑 10 minutes (600 seconds)
                # Delete for everyone
                message.deleted_for_all = True
                # Optional: Delete the file from disk if message had a file_path
                flash('Message deleted for everyone.', 'success')
            else:
                # Delete only for themselves (soft-delete for user)
                message.deleted_for_user_id = user.id
                flash('Message deleted for yourself.', 'success')
                
        elif is_admin:
            # Admin Deletion Logic (delete for all regardless of time)
            message.deleted_for_all = True
            flash('Admin deleted message for everyone.', 'success')
            
        else:
            flash('You cannot delete this message.', 'danger')
            return redirect(url_for('group_view', group_id=group_id))

        db.session.commit()
        
    except Exception as e:
        db.session.rollback()
        flash(f'An error occurred while deleting the message: {e}', 'danger')
        
    return redirect(url_for('group_view', group_id=group_id))


# ----------------------------------------------------
# --- Existing Routes (Included for Completeness) ---
# ----------------------------------------------------

@app.route('/db_setup')
def db_setup():
    """Initializes the database and creates a dummy user for testing."""
    try:
        db.drop_all()
        db.create_all()
        
        # Create a test user
        test_user = User(
            name="Test User 1",
            email="test1@example.com",
            password=generate_password_hash("password123", method='pbkdf2:sha256')
        )
        db.session.add(test_user)
        db.session.commit()
        session['user_id'] = test_user.id
        
        flash('Database reset and dummy user created. Logged in as Test User 1.', 'success')
        return redirect(url_for('commudashboard'))
    except Exception as e:
        flash(f"Error during DB setup: {e}", "danger")
        return "Database setup failed. Check console for errors."

@app.route('/all community/groups')
def commudashboard():
    """Main application dashboard: shows communities the user belongs to."""
    if 'user_id' not in session:
        flash('You must be logged in to access this page.', 'warning')
        return redirect(url_for('login'))
        
    user = get_current_user()
    user_memberships = CommunityMembership.query.filter_by(user_id=user.id, pending_approval=False).all()
    community_ids = [m.community_id for m in user_memberships]
    communities = Community.query.filter(Community.id.in_(community_ids)).all()
    
    return render_template('dashboard1.html', user=user, communities=communities)

@app.route('/community/create', methods=['GET', 'POST'])
def community_create():
    """Allows a user to create a new Community."""
    if 'user_id' not in session:
        flash('You must be logged in to access this page.', 'warning')
        return redirect(url_for('login'))
        
    user = get_current_user()
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        requires_approval = 'requires_approval' in request.form
        
        if not name:
            flash('Community name is required.', 'danger')
            return redirect(url_for('community_create'))
        
        # 1. Create the Community
        new_community = Community(
            name=name, 
            description=description, 
            owner_id=user.id, 
            requires_approval=requires_approval
        )
        db.session.add(new_community)
        db.session.flush() 
        
        # 2. Add the creator as the first member (and admin)
        membership = CommunityMembership(
            user_id=user.id, 
            community_id=new_community.id, 
            is_admin=True,
            pending_approval=False
        )
        db.session.add(membership)
        
        # 3. Create the mandatory "Announcements" group
        announcements_group = Group(
            name='📣 Announcements',
            description='Official announcements for the community. Only admins can post.',
            community_id=new_community.id,
            owner_id=user.id,
            is_locked=False 
        )
        db.session.add(announcements_group)
        db.session.flush()
        
        # 4. Add the creator to the Announcements group (as admin)
        group_membership = GroupMembership(
            user_id=user.id,
            group_id=announcements_group.id,
            is_admin=True
        )
        db.session.add(group_membership)

        db.session.commit()
        flash(f'Community "{name}" and its Announcements group created successfully!', 'success')
        return redirect(url_for('community_view', community_id=new_community.id))

    return render_template('community_create.html', user=user)

@app.route('/community/<int:community_id>')
def community_view(community_id):
    """View the Community dashboard, showing its groups and members."""
    if 'user_id' not in session:
        flash('You must be logged in to access this page.', 'warning')
        return redirect(url_for('login'))
        
    user = get_current_user()
    community = db.session.get(Community, community_id)
    
    if not community:
        flash('Community not found.', 'danger')
        return redirect(url_for('commudashboard'))
        
    # Check if user is a member or has a pending request
    membership = CommunityMembership.query.filter_by(
        user_id=user.id, 
        community_id=community_id
    ).first()
    
    if not membership or membership.pending_approval:
        flash('You are not an active member of this community or your membership is pending approval.', 'danger')
        return redirect(url_for('commudashboard'))
        
    groups = Group.query.filter_by(community_id=community_id).all()
    
    is_admin = is_community_admin(user.id, community_id)
    is_owner = is_community_owner(user.id, community_id)
    
    user_group_memberships = {
        gm.group_id: True for gm in GroupMembership.query.filter_by(user_id=user.id).all()
    }
    
    members = get_community_member_list(community_id)

    pending_requests_count = 0
    if is_admin:
        pending_requests_count = CommunityMembership.query.filter_by(
            community_id=community_id,
            pending_approval=True
        ).count()

    return render_template(
        'community_dashboard.html', 
        user=user, 
        community=community, 
        groups=groups,
        is_admin=is_admin,
        is_owner=is_owner, # Pass owner status
        user_group_memberships=user_group_memberships,
        members=members, 
        pending_requests_count=pending_requests_count 
    )

@app.route('/community/join', methods=['GET', 'POST'])
def community_join():
    """Form to join a community using its invite code, handling approval logic."""
    if 'user_id' not in session:
        flash('You must be logged in to access this page.', 'warning')
        return redirect(url_for('login'))
        
    user = get_current_user() 
    
    if request.method == 'POST':
        invite_code = request.form.get('invite_code')
        community = Community.query.filter_by(invite_code=invite_code).first()
        
        if not community:
            flash('Invalid invite code. Community not found.', 'danger')
            return redirect(url_for('community_join'))

        if is_community_member(user.id, community.id):
            flash(f'You are already a member of "{community.name}".', 'info')
            return redirect(url_for('community_view', community_id=community.id))

        if community.requires_approval:
            # Join request is pending approval
            membership = CommunityMembership(user_id=user.id, community_id=community.id, is_admin=False, pending_approval=True)
            db.session.add(membership)
            db.session.commit()
            flash(f'Request to join "{community.name}" sent. A community admin must approve you.', 'info')
            return redirect(url_for('commudashboard'))
        else:
            # Direct join
            membership = CommunityMembership(user_id=user.id, community_id=community.id, is_admin=False, pending_approval=False)
            db.session.add(membership)
            
            # Automatically add user to the Announcements group
            announcements_group = Group.query.filter_by(community_id=community.id, name='📣 Announcements').first()
            
            if announcements_group:
                group_membership = GroupMembership(user_id=user.id, group_id=announcements_group.id, is_admin=False)
                db.session.add(group_membership)

            db.session.commit()
            flash(f'Successfully joined the community: "{community.name}"!', 'success')
            return redirect(url_for('community_view', community_id=community.id))
        
    return render_template('community_join.html', user=user)

@app.route('/community/<int:community_id>/leave', methods=['POST'])
def community_leave(community_id):
    """Allows a user or admin to leave a community."""
    user = get_current_user()
    if not user:
        return redirect(url_for('login'))

    community = db.session.get(Community, community_id)
    if not community:
        flash('Community not found.', 'danger')
        return redirect(url_for('commudashboard'))

    # Owner check (Owner cannot simply leave, they must delete the community or transfer ownership)
    if is_community_owner(user.id, community_id):
        flash('The community owner cannot leave. Delete the community or transfer ownership.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    membership = CommunityMembership.query.filter_by(user_id=user.id, community_id=community_id).first()
    if membership:
        db.session.delete(membership)
        
        # Remove user from all groups in this community
        GroupMembership.query.filter(
            GroupMembership.user_id == user.id,
            GroupMembership.group_id.in_(
                db.select(Group.id).filter(Group.community_id == community_id)
            )
        ).delete(synchronize_session=False)

        db.session.commit()
        flash(f'You have left the community "{community.name}".', 'info')
    
    return redirect(url_for('commudashboard'))

@app.route('/community/<int:community_id>/settings', methods=['GET', 'POST'])
def community_settings(community_id):
    """Admin page to manage community name, description, and join settings."""
    user = get_current_user()
    is_admin = is_community_admin(user.id, community_id)

    if not user or not is_admin:
        flash('Permission denied.', 'danger')
        return redirect(url_for('commudashboard'))

    community = db.session.get(Community, community_id)
    if not community:
        flash('Community not found.', 'danger')
        return redirect(url_for('commudashboard'))

    if request.method == 'POST':
        # Admin settings updates (omitted for brevity but assume they go here)
        pass 
    
    pending_requests_list = CommunityMembership.query.filter_by(
        community_id=community_id, 
        pending_approval=True
    ).all()
    
    return render_template(
        'community_settings.html', 
        user=user, 
        community=community,
        is_admin=is_admin,
        is_owner=is_community_owner(user.id, community_id),
        pending_requests=pending_requests_list 
    )
@app.route('/community/<int:community_id>/requests')
def community_manage_requests(community_id):
    """Admin page to view and manage pending membership requests."""
    user = get_current_user()
    
    if not user or not is_community_admin(user.id, community_id):
        flash('Permission denied. Only community admins can view requests.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    community = db.session.get(Community, community_id)
    if not community:
        flash('Community not found.', 'danger')
        return redirect(url_for('commudashboard'))

    pending_requests = CommunityMembership.query.filter_by(
        community_id=community_id, 
        pending_approval=True
    ).all()

    return render_template(
        'community_requests.html',
        community=community,
        pending_requests=pending_requests,
        user=user
    )

@app.route('/community/<int:community_id>/request/<int:user_id>/approve', methods=['POST'])
def community_approve_request(community_id, user_id):
    """Approves a pending membership request."""
    user = get_current_user()
    if not user or not is_community_admin(user.id, community_id):
        flash('Permission denied.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    membership = CommunityMembership.query.filter_by(
        user_id=user_id, 
        community_id=community_id
    ).first()
    
    if membership and membership.pending_approval:
        membership.pending_approval = False
        
        # Auto-add the approved user to the Announcements group
        announcements_group = Group.query.filter_by(community_id=community_id, name='📣 Announcements').first()
        if announcements_group and not is_group_member(user_id, announcements_group.id):
             group_membership = GroupMembership(user_id=user_id, group_id=announcements_group.id, is_admin=False)
             db.session.add(group_membership)

        db.session.commit()
        flash(f'User {user_id} approved and added to the community!', 'success')
    else:
        flash('Request not found or already approved.', 'warning')
        
    return redirect(url_for('community_manage_requests', community_id=community_id))


@app.route('/community/<int:community_id>/request/<int:user_id>/reject', methods=['POST'])
def community_reject_request(community_id, user_id):
    """Rejects and deletes a pending membership request."""
    user = get_current_user()
    if not user or not is_community_admin(user.id, community_id):
        flash('Permission denied.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    membership = CommunityMembership.query.filter_by(
        user_id=user_id, 
        community_id=community_id
    ).first()
    
    if membership and membership.pending_approval:
        db.session.delete(membership)
        db.session.commit()
        flash(f'Request from user {user_id} rejected.', 'info')
    else:
        flash('Request not found.', 'warning')
        
    return redirect(url_for('community_manage_requests', community_id=community_id))

@app.route('/community/<int:community_id>/group/create', methods=['GET', 'POST'])
def group_create(community_id):
    """Allows a community admin to create a new Group within a Community."""
    if 'user_id' not in session:
        flash('You must be logged in to access this page.', 'warning')
        return redirect(url_for('login'))
        
    user = get_current_user() 
    community = db.session.get(Community, community_id)
    
    if not community:
        flash('Community not found.', 'danger')
        return redirect(url_for('commudashboard'))

    # Check for admin status
    if not is_community_admin(user.id, community_id):
        flash('Only community admins can create new groups.', 'danger')
        return redirect(url_for('community_view', community_id=community_id))

    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        is_locked = 'is_locked' in request.form 

        if not name:
            flash('Group name is required.', 'danger')
            return redirect(url_for('group_create', community_id=community_id))

        # 1. Create the Group 
        new_group = Group(
            name=name, 
            description=description, 
            community_id=community_id, 
            owner_id=user.id,
            is_locked=is_locked
        )
        db.session.add(new_group)
        db.session.flush()

        # 2. Add the creator as the first member (and admin)
        group_membership = GroupMembership(
            user_id=user.id,
            group_id=new_group.id,
            is_admin=True
        )
        db.session.add(group_membership)

        db.session.commit()
        flash(f'Group "{name}" created successfully in {community.name}.', 'success')
        return redirect(url_for('group_view', group_id=new_group.id))

    return render_template('group_create.html', community=community, user=user)

@app.route('/group/<int:group_id>')
def group_view(group_id):
    """View the Group chat, its messages, and members."""
    if 'user_id' not in session:
        flash('You must be logged in to access this page.', 'warning')
        return redirect(url_for('login'))
        
    user = get_current_user()
    group = db.session.get(Group, group_id)
    
    if not group:
        flash('Group not found.', 'danger')
        return redirect(url_for('commudashboard'))
        
    if not is_group_member(user.id, group_id):
        flash('You are not a member of this group.', 'danger')
        return redirect(url_for('community_view', community_id=group.community_id))

    # Get messages, excluding those deleted for all, or soft-deleted by this user
    messages = Message.query.filter(
        Message.group_id == group_id,
        Message.deleted_for_all == False,
        or_(
            Message.deleted_for_user_id == None,
            Message.deleted_for_user_id != user.id
        )
    ).order_by(Message.timestamp.asc()).all()
    
    members = get_group_member_list(group_id)
    is_admin = is_group_admin(user.id, group_id) or is_community_admin(user.id, group.community_id)

    return render_template(
        'group_chat.html', 
        user=user, 
        group=group, 
        messages=messages,
        members=members, 
        is_admin=is_admin,
        NOW=datetime.utcnow() 
    )
    
@app.route('/group/<int:group_id>/leave', methods=['POST'])
def group_leave(group_id):
    """Allows a user to leave a group."""
    user = get_current_user()
    if not user:
        return redirect(url_for('login'))

    group = db.session.get(Group, group_id)
    if not group:
        flash('Group not found.', 'danger')
        return redirect(url_for('commudashboard'))

    # Prevent owner from leaving their own group
    if group.owner_id == user.id:
        flash('You are the group owner and cannot simply leave.', 'danger')
        return redirect(url_for('group_view', group_id=group_id))

    membership = db.session.get(GroupMembership, (user.id, group_id))
    if membership:
        db.session.delete(membership)
        db.session.commit()
        flash(f'You have left the group "{group.name}".', 'info')
    
    return redirect(url_for('community_view', community_id=group.community_id))

@app.route('/group/<int:group_id>/settings', methods=['GET', 'POST'])
def group_settings(group_id):
    """Admin page to manage group name, description, and lock status."""
    user = get_current_user()
    # Check if user is a group admin OR community admin
    is_admin = is_group_admin(user.id, group_id) or is_community_admin(user.id, db.session.get(Group, group_id).community_id)
    
    if not user or not is_admin:
        flash('Permission denied. Only admins can change group settings.', 'danger')
        return redirect(url_for('group_view', group_id=group_id))

    group = db.session.get(Group, group_id)
    if not group:
        flash('Group not found.', 'danger')
        return redirect(url_for('commudashboard'))

    if request.method == 'POST':
        new_name = request.form.get('name')
        new_description = request.form.get('description')
        is_locked_state = 'is_locked' in request.form 

        if new_name and new_name != group.name:
            group.name = new_name
        
        group.description = new_description
        group.is_locked = is_locked_state
        
        db.session.commit()
        flash('Group settings updated.', 'success')
        return redirect(url_for('group_view', group_id=group.id))

    return render_template('group_settings.html', user=user, group=group, is_admin=is_admin)





# ... (rest of the file content)

@app.route('/blog')
def blog_home():
    """Display the main blog page with a list of all posts."""
    # --- ADDED: Fetch the current user ---
    current_user = get_current_user() 
    # -------------------------------------
    
    posts = BlogPost.query.order_by(BlogPost.created_at.desc()).all()
    
    # --- UPDATED: Pass the current_user to the template ---
    return render_template('blog_home.html', posts=posts, current_user=current_user)
    # ------------------------------------------------------

@app.route('/blog/<slug>')
def blog_post(slug):
    """Display a single blog post and its comments."""
    post = BlogPost.query.filter_by(slug=slug).first_or_404()
    
    # Fetch only top-level comments (comments that are not replies)
    top_level_comments = Comment.query.filter(
        Comment.post_id == post.id,
        Comment.parent_id == None
    ).order_by(Comment.created_at.asc()).all()
    
    current_user = get_current_user() 

    return render_template(
        'blog_post.html', 
        post=post, 
        comments=top_level_comments,
        current_user=current_user
    )
@app.route('/blog/new', methods=['GET', 'POST'])
@login_required
def new_post():
    """Route to create a new blog post with file uploads."""
    # Renamed local variable 'user' to 'current_user' for consistency
    current_user = get_current_user()
    
    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        files = request.files.getlist('media_files') 
        
        if not title or not content:
            flash('Title and Content are required.', 'danger')
            return redirect(url_for('new_post'))

        initial_slug = slugify(title)
        unique_slug = initial_slug
        counter = 1
        
        # Check for slug uniqueness
        while BlogPost.query.filter_by(slug=unique_slug).first():
            unique_slug = f"{initial_slug}-{counter}"
            counter += 1

        new_post = BlogPost(
            title=title,
            content=content,
            # Use current_user.id here
            author_id=current_user.id,
            slug=unique_slug
        )
        db.session.add(new_post)
        db.session.commit() 

        uploaded_count = 0
        for file in files:
            if file and allowed_file(file.filename):
                original_filename = file.filename
                secure_name = secure_filename(original_filename)
                
                save_path = os.path.join(app.config['FILE_UPLOAD_PATH'], secure_name)
                file.save(save_path)
                
                ext = original_filename.rsplit('.', 1)[1].lower()
                if ext in IMAGE_EXTENSIONS:
                    file_type = 'image'
                elif ext in VIDEO_EXTENSIONS:
                    file_type = 'video'
                else:
                    file_type = 'other'

                media = MediaFile(
                    post_id=new_post.id,
                    filename=secure_name,
                    original_filename=original_filename,
                    file_type=file_type,
                    mime_type=file.mimetype 
                )
                db.session.add(media)
                uploaded_count += 1

        db.session.commit()
        flash(f'Post "{title}" created successfully! Uploaded {uploaded_count} file(s).', 'success')
        return redirect(url_for('blog_post', slug=new_post.slug))

    # Passed 'current_user' to the template
    return render_template('new_post.html', current_user=current_user)
@app.route('/blog/comment/<int:post_id>', methods=['POST'])
@login_required
def add_comment(post_id):
    """Handles adding a new comment or reply to a blog post."""
    post = db.session.get(BlogPost, post_id)
    user = get_current_user()

    if not post:
        abort(404)

    content = request.form.get('content')
    parent_id = request.form.get('parent_id') # Used for replies
    
    if not content or not content.strip():
        flash('Comment cannot be empty.', 'danger')
        return redirect(url_for('blog_post', slug=post.slug) + '#comments-section')

    try:
        parent_comment = None
        if parent_id and parent_id.isdigit():
            parent_comment = db.session.get(Comment, int(parent_id))
            # Ensure the parent comment belongs to the same post
            if parent_comment and parent_comment.post_id != post_id:
                 parent_comment = None 

        new_comment = Comment(
            post_id=post_id,
            user_id=user.id,
            content=content,
            parent_id=parent_comment.id if parent_comment else None
        )
        db.session.add(new_comment)
        db.session.commit()
        flash('Your comment has been posted successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'An error occurred while posting your comment.', 'danger')

    # Redirect back to the post, anchor to the comments section
    return redirect(url_for('blog_post', slug=post.slug) + '#comments-section')


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Serves uploaded files securely."""
    try:
        return send_from_directory(
            app.config['FILE_UPLOAD_PATH'],
            filename,
            as_attachment=False
        )
    except FileNotFoundError:
        abort(404)


# ... (Place this near your existing routes) ...

@app.route('/submit-testimonial', methods=['GET', 'POST'])
def submit_testimonial():
    """Renders the testimonial submission form and handles the POST request."""
    current_user = get_current_user()
    
    if request.method == 'POST':
        # Get data from the form
        name = request.form.get('name')
        email = request.form.get('email')
        content = request.form.get('content')
        rating_str = request.form.get('rating')
        
        # Simple validation
        if not name or not content:
            flash('Name and Testimonial content are required.', 'danger')
            return redirect(url_for('submit_testimonial'))

        try:
            rating = int(rating_str) if rating_str else None
            if rating is not None and (rating < 1 or rating > 5):
                 rating = None # Ignore invalid rating
        except ValueError:
            rating = None # Ignore non-integer rating

        # Determine user_id: If logged in, use their ID
        user_id = current_user.id if current_user else None

        # Create new testimonial object
        new_testimonial = Testimonial(
            user_id=user_id,
            name=name,
            email=email,
            content=content,
            rating=rating,
            # Testimonials start unapproved for moderation
            is_approved=False 
        )

        try:
            db.session.add(new_testimonial)
            db.session.commit()
            flash('Thank you! Your testimonial has been submitted successfully and is awaiting review.', 'success')
            return redirect(url_for('submit_testimonial'))
        except Exception as e:
            db.session.rollback()
            # Log the error for debugging
            app.logger.error(f"Error submitting testimonial: {e}") 
            flash('An error occurred during submission. Please try again.', 'danger')
            return redirect(url_for('submit_testimonial'))

    # GET request
    # Pass user data to pre-fill the form if they are logged in
    return render_template('submit_testimonial.html', user=current_user)

# A simple route to display approved testimonials (optional but useful)
@app.route('/testimonials')
def testimonials():
    """Displays a list of all approved testimonials."""
    approved_testimonials = Testimonial.query.filter_by(is_approved=True).order_by(Testimonial.submitted_at.desc()).all()
    return render_template('testimonials.html', testimonials=approved_testimonials)


@app.route('/mentor/apply', methods=['GET', 'POST'])
@login_required
def mentor_application():
    user = get_current_user()
    
    if user.mentor_profile and user.mentor_profile.is_active:
        flash('You are already an active mentor!', 'info')
        return redirect(url_for('mentor_dashboard'))

    if request.method == 'POST':
        track = request.form.get('track')
        bio = request.form.get('bio')
        
        if not track or not bio:
            flash('Please fill in both the track and your bio.', 'danger')
            return redirect(url_for('mentor_application'))
            
        # 1. Check/Create temporary profile (needed for payment linking)
        mentor_profile = user.mentor_profile
        if not mentor_profile:
            mentor_profile = MentorProfile(user_id=user.id, track=track, bio=bio, is_active=False)
            db.session.add(mentor_profile)
            db.session.commit()
        else:
            mentor_profile.track = track
            mentor_profile.bio = bio
            db.session.commit()

        # 2. Get price based on location
        location_info = get_ip_and_location()
        price_data = get_mentor_subscription_price(location_info)

        # 3. Initialize Paystack Transaction
        try:
            headers = {"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
            payload = {
                "email": user.email,
                "amount": price_data['amount'], # In kobo or cents
                "currency": price_data['currency'],
                "callback_url": url_for('mentor_payment_verify', _external=True),
                "metadata": {
                    "mentor_id": mentor_profile.id,
                    "custom_fields": [
                        {"display_name": "Plan", "variable_name": "plan", "value": "MentorSubscription"}
                    ]
                }
            }
            
            response = requests.post(PAYSTACK_INIT_URL, headers=headers, json=payload, timeout=10)
            response.raise_for_status()
            data = response.json()

            if data['status']:
                return redirect(data['data']['authorization_url'])
            else:
                flash(f"Payment initialization failed: {data['message']}", 'danger')
                return redirect(url_for('mentor_application'))
        except requests.exceptions.RequestException as e:
            flash(f"Payment gateway error. Please try again. ({e})", 'danger')
            return redirect(url_for('mentor_application'))
            
    # GET request: Show application form
    location_info = get_ip_and_location()
    price_data = get_mentor_subscription_price(location_info)
    
    # Check if a temporary profile exists (for displaying existing data)
    mentor_profile = user.mentor_profile
    
    return render_template('mentor_apply.html', user=user, price=price_data, profile=mentor_profile)

@app.route('/mentor/verify', methods=['GET'])
@login_required
def mentor_payment_verify():
    reference = request.args.get('trxref') or request.args.get('reference')
    user = get_current_user()

    if not reference:
        flash('Payment verification failed: No reference code provided.', 'danger')
        return redirect(url_for('mentor_application'))
        
    try:
        # 1. Verify Transaction with Paystack
        headers = {"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        response = requests.get(PAYSTACK_VERIFY_BASE_URL + reference, headers=headers, timeout=10)
        response.raise_for_status()
        data = response.json()

        if data['status'] and data['data']['status'] == 'success':
            mentor_id = data['data']['metadata'].get('mentor_id')
            amount_paid = data['data']['amount'] # In kobo/cents
            currency = data['data']['currency']
            
            mentor_profile = MentorProfile.query.get(mentor_id)
            
            if not mentor_profile or mentor_profile.user_id != user.id:
                flash("Security Error: Mismatch between payment and logged-in user.", 'danger')
                return redirect(url_for('mentor_application'))
                
            # 2. Check for duplicate payment
            if MentorPayment.query.filter_by(paystack_ref=reference).first():
                flash('Payment already processed and verified.', 'info')
                return redirect(url_for('mentor_dashboard'))

            # 3. Final Check & Activation (MODIFIED LOGIC)
            required_amount = get_mentor_subscription_price({'country': 'NG' if currency == 'NGN' else 'US'})['amount']

            if amount_paid >= required_amount:
                
                is_renewal = mentor_profile.is_active
                
                # --- Subscription Period Logic ---
                expires_at = datetime.utcnow() + timedelta(days=30)
                
                # If the mentor is already active and is renewing, base the expiry on the current latest expiry
                if is_renewal:
                    # Find the latest successful payment's expiry date
                    latest_payment = MentorPayment.query.filter_by(mentor_id=mentor_profile.id, is_successful=True).order_by(MentorPayment.expires_at.desc()).first()
                    
                    if latest_payment and latest_payment.expires_at > datetime.utcnow():
                        # Extend the subscription from the current expiry date
                        expires_at = latest_payment.expires_at + timedelta(days=30)
                    # Else: If active but expired, use the standard 30 days from now (default value)
                # --- End Subscription Period Logic ---

                # Always ensure the profile is active
                mentor_profile.is_active = True
                
                # Only set application_date on the very first successful payment
                # Assuming 'application_date' is meant to mark when they first became a paid mentor
                if not is_renewal:
                    mentor_profile.application_date = datetime.utcnow()
                
                # Record the new Payment
                payment = MentorPayment(
                    mentor_id=mentor_profile.id,
                    paystack_ref=reference,
                    amount=amount_paid,
                    currency=currency,
                    expires_at=expires_at,  # Use the calculated expiry date
                    is_successful=True
                )
                db.session.add(payment)
                db.session.commit()
                
                flash(f'🎉 Congratulations! Your mentor subscription is {"extended" if is_renewal else "active"}.', 'success')
                return redirect(url_for('mentor_dashboard'))
            else:
                flash('Payment amount was incorrect. Please contact support.', 'danger')
                return redirect(url_for('mentor_application'))

        else:
            flash(f"Payment failed: {data['data']['gateway_response']}", 'danger')
            return redirect(url_for('mentor_application'))
            
    except requests.exceptions.RequestException as e:
        flash(f"An error occurred during verification. Please contact support with ref: {reference}", 'danger')
        return redirect(url_for('mentor_application'))

@app.route('/mentor/dashboard')
@mentor_required
def mentor_dashboard():
    user = get_current_user()
    mentor_profile = user.mentor_profile
    
    # Get all active mentorship tracks
    mentorships = Mentorship.query.filter_by(mentor_id=mentor_profile.id).all()
    
    # Check current subscription status
    latest_payment = MentorPayment.query.filter_by(mentor_id=mentor_profile.id, is_successful=True).order_by(MentorPayment.expires_at.desc()).first()
    
    return render_template('mentor_dashboard.html', user=user, mentor=mentor_profile, mentorships=mentorships, latest_payment=latest_payment)


@app.route('/mentee/dashboard')
@login_required
def mentee_dashboard():
    user = get_current_user()
    
    # Get all mentorships where the user is the mentee
    mentorships = Mentorship.query.filter_by(mentee_id=user.id).all()
    
    # Find all active mentors for browsing
    active_mentors = MentorProfile.query.filter_by(is_active=True).all()
    
    return render_template('mentee_dashboard.html', user=user, mentorships=mentorships, active_mentors=active_mentors)


@app.route('/mentee/request/<int:mentor_user_id>', methods=['POST'])
@login_required
def request_mentorship(mentor_user_id):
    mentee = get_current_user()
    mentor_user = db.session.get(User, mentor_user_id)

    if not mentor_user or not mentor_user.mentor_profile or not mentor_user.mentor_profile.is_active:
        flash('Mentor not found or not active.', 'danger')
        return redirect(url_for('mentee_dashboard'))
    
    mentor_profile = mentor_user.mentor_profile

    # Check if a mentorship request already exists
    existing = Mentorship.query.filter_by(mentee_id=mentee.id, mentor_id=mentor_profile.id).first()
    if existing:
        flash(f'You already have an active or pending mentorship with {mentor_user.name}. Status: {existing.status}', 'info')
        return redirect(url_for('mentee_dashboard'))
        
    # Create new mentorship record
    new_mentorship = Mentorship(
        mentee_id=mentee.id,
        mentor_id=mentor_profile.id,
        status='pending_quote' # Wait for mentor to quote a price
    )
    db.session.add(new_mentorship)
    db.session.commit()
    
    flash(f'Request sent to {mentor_user.name}. Awaiting quote!', 'success')
    return redirect(url_for('mentee_dashboard'))


@app.route('/mentor/quote/<int:mentorship_id>', methods=['GET', 'POST'])
@mentor_required
def quote_mentorship(mentorship_id):
    user = get_current_user()
    mentorship = db.session.get(Mentorship, mentorship_id)
    
    # Security check: Ensure mentor owns this track
    if not mentorship or mentorship.mentor_id != user.mentor_profile.id:
        abort(404) 

    if request.method == 'POST':
        try:
            # Price must be in the smallest unit (kobo/cents)
            quote_amount_float = float(request.form.get('amount'))
            quote_amount_subunit = int(quote_amount_float * 100) # Convert to kobo/cents
            quote_currency = request.form.get('currency').upper()
            quote_description = request.form.get('description')
            
            if quote_amount_subunit <= 0 or quote_currency not in ['NGN', 'USD'] or not quote_description:
                flash('Invalid quote details.', 'danger')
                return redirect(url_for('quote_mentorship', mentorship_id=mentorship_id))
            
            mentorship.quote_amount = quote_amount_subunit
            mentorship.quote_currency = quote_currency
            mentorship.quote_description = quote_description
            mentorship.status = 'quoted'
            db.session.commit()
            
            flash(f'Quote of {quote_currency}{quote_amount_float:.2f} sent to {mentorship.mentee.name}.', 'success')
            return redirect(url_for('mentor_dashboard'))
            
        except ValueError:
            flash('Invalid amount format.', 'danger')
            return redirect(url_for('quote_mentorship', mentorship_id=mentorship_id))

    return render_template('mentor_quote.html', mentorship=mentorship)

# The mentee acceptance/payment route is complex and would follow a similar Paystack flow 
# as the mentor application, but for the custom quote amount.
# For brevity, we'll skip the mentee payment route here but note it's necessary.



# --- Private Chat Routes ---

@app.route('/chat/private/<int:other_user_id>', methods=['GET', 'POST'])
@login_required
def private_chat(other_user_id):
    user = get_current_user()
    other_user = db.session.get(User, other_user_id)
    
    if not other_user:
        abort(404)

    # Check if a mentorship exists between them (to restrict chat)
    # This is a key business logic decision: only allow chat if they are mentor/mentee
    is_mentor_mentee = Mentorship.query.filter(
        or_(
            Mentorship.mentee_id == user.id,
            Mentorship.mentee_id == other_user_id
        ),
        or_(
            Mentorship.mentor_id == user.mentor_profile.id if user.mentor_profile else False,
            Mentorship.mentor_id == other_user.mentor_profile.id if other_user.mentor_profile else False
        ),
        Mentorship.status == 'active'
    ).first()

    if not is_mentor_mentee and not (user.mentor_profile and user.mentor_profile.id == other_user.mentor_profile.id):
        flash('You can only private message your active mentor or mentee.', 'danger')
        # return redirect(url_for('some_safe_page'))
        
    if request.method == 'POST':
        content = request.form.get('content')
        if content:
            new_message = PrivateMessage(
                sender_id=user.id,
                recipient_id=other_user_id,
                content=content
            )
            db.session.add(new_message)
            db.session.commit()
            flash('Message sent.', 'success')
            return redirect(url_for('private_chat', other_user_id=other_user_id))

    # Fetch chat history
    # Messages sent from user TO other_user OR from other_user TO user
    messages = PrivateMessage.query.filter(
        or_(
            (PrivateMessage.sender_id == user.id) & (PrivateMessage.recipient_id == other_user_id),
            (PrivateMessage.sender_id == other_user_id) & (PrivateMessage.recipient_id == user.id)
        )
    ).order_by(PrivateMessage.timestamp.asc()).all()
    
    # Mark unread messages from other user as read
    PrivateMessage.query.filter_by(sender_id=other_user_id, recipient_id=user.id, is_read=False).update({'is_read': True})
    db.session.commit()

    return render_template('private_chat.html', other_user=other_user, messages=messages)

# --- Group Chat Routes (Mentor-Specific) ---

@app.route('/mentor/group/create/<int:mentorship_id>', methods=['GET', 'POST'])
@mentor_required
def create_mentor_group(mentorship_id):
    mentor_profile = get_current_user().mentor_profile
    mentorship = db.session.get(Mentorship, mentorship_id)

    if not mentorship or mentorship.mentor_id != mentor_profile.id:
        abort(404)
        
    if mentorship.group_chat:
        flash(f"A group already exists for this track: {mentorship.group_chat.name}", 'info')
        return redirect(url_for('view_group', group_id=mentorship.group_chat.id))

    # 1. Create a new Group
    group_name = f"{mentor_profile.track} - Mentorship Group"
    new_group = Group(
        name=group_name,
        description=f"Group for {mentorship.mentee.name}'s track with {mentor_profile.user.name}",
        community_id=1, # Assuming a default community with id=1 for all groups
        owner_id=mentor_profile.user_id 
    )
    db.session.add(new_group)
    db.session.flush() # To get the group ID

    # 2. Link Group to Mentorship
    mentorship.group_chat = new_group
    
    # 3. Add Mentor and Mentee as members
    mentor_membership = GroupMembership(user_id=mentor_profile.user_id, group_id=new_group.id, is_admin=True)
    mentee_membership = GroupMembership(user_id=mentorship.mentee_id, group_id=new_group.id)
    
    db.session.add_all([mentor_membership, mentee_membership])
    db.session.commit()

    flash(f'Group chat "{group_name}" created and members added.', 'success')
    return redirect(url_for('view_group', group_id=new_group.id))

# Note: The 'view_group' route is assumed to exist from your base code.
# The mentor could create one large group for ALL their mentees by iterating over their 'mentorships_as_mentor'
# and adding all mentee_ids to a single new Group.




# ----------------------------------------------------
if __name__ == '__main__':
    app.run(debug=True)
