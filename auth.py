import base64
import hashlib
import os
import re
from typing import Optional, Tuple, Dict, Any
from database import get_connection

def derive_key(password: str, salt_bytes: bytes) -> str:
    """Derive key matching PBKDF2WithHmacSHA256 (120,000 iterations, 256 bits)."""
    derived = hashlib.pbkdf2_hmac(
        hash_name='sha256',
        password=password.encode('utf-8'),
        salt=salt_bytes,
        iterations=120000,
        dklen=32
    )
    return base64.b64encode(derived).decode('utf-8')

def validate_registration(name: str, email: str, phone: str, password: str, confirm_password: str) -> Tuple[bool, str]:
    if not name or not name.strip():
        return False, "Full name is required."
    
    clean_email = email.strip().lower()
    email_pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    if not re.match(email_pattern, clean_email):
        return False, "Please enter a valid email address."
    
    clean_phone = re.sub(r"\D", "", phone)
    if len(clean_phone) < 10:
        return False, "Phone number must have at least 10 digits."
    
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    
    if password != confirm_password:
        return False, "Passwords do not match."
    
    return True, ""

def register_user(name: str, email: str, phone: str, password: str) -> Tuple[bool, str, Optional[int]]:
    salt = os.urandom(16)
    salt_b64 = base64.b64encode(salt).decode('utf-8')
    hash_b64 = derive_key(password, salt)
    clean_email = email.strip().lower()
    
    conn = get_connection()
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (name, email, phone, salt, hash) VALUES (?, ?, ?, ?, ?)",
                (name.strip(), clean_email, phone.strip(), salt_b64, hash_b64)
            )
            user_id = cursor.lastrowid
            return True, "Account created successfully.", user_id
    except Exception as e:
        if "UNIQUE constraint failed" in str(e):
            return False, "Could not register. This email may already be in use.", None
        return False, f"Registration error: {e}", None
    finally:
        conn.close()

def login_user(email: str, password: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    clean_email = email.strip().lower()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, email, phone, salt, hash FROM users WHERE email = ?", (clean_email,))
        row = cursor.fetchone()
        if not row:
            return False, "Email or password is incorrect.", None
        
        salt_bytes = base64.b64decode(row['salt'])
        expected_hash = derive_key(password, salt_bytes)
        if expected_hash != row['hash']:
            return False, "Email or password is incorrect.", None
        
        user_info = {
            "id": row['id'],
            "name": row['name'],
            "email": row['email'],
            "phone": row['phone']
        }
        return True, "Login successful.", user_info
    except Exception as e:
        return False, f"Login error: {e}", None
    finally:
        conn.close()

def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, email, phone FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None
    finally:
        conn.close()

def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, email, phone FROM users WHERE email = ?", (email.strip().lower(),))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None
    finally:
        conn.close()
