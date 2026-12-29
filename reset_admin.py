"""Forgot your password? Run:  python reset_admin.py
It removes the admin account (history is kept). NetWatch then asks you to create a new one.
"""
import database as db

if input("Delete the NetWatch admin account? Type YES to confirm: ").strip() == "YES":
    db.init_db()
    db.execute("DELETE FROM admins")
    print("Done. Start NetWatch and create a new account.")
else:
    print("Nothing changed.")
