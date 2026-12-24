"""Reset a forgotten password. Run:  python reset_password.py"""
import getpass

from database.db import init_db
from modules import auth

init_db()
username = input("Username: ")
password = getpass.getpass("New password (min 8 characters): ")
try:
    auth.reset_password(username, password)
    print("Password changed. You can log in now.")
except ValueError as e:
    print("Error:", e)