import base64
import datetime
import os
import uuid
from typing import Tuple
from database import get_connection
from auth import derive_key

def seed_demo_data(user_id: int, force: bool = False) -> Tuple[bool, str]:
    """Demo data seeding disabled."""
    return True, "Demo data seeding disabled."
