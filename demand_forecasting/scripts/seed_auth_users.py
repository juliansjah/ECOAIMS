#!/usr/bin/env python3
"""
seed_auth_users.py
Seed database users using passlib PBKDF2-SHA256 hashing.
Matching the CryptContext config in api/routes/auth.py.
"""
import sys
import os
import sqlite3
from pathlib import Path
from passlib.context import CryptContext

# Matching auth.py config
pwd_context = CryptContext(
    schemes=["pbkdf2_sha256", "sha256_crypt"],
    default="pbkdf2_sha256",
    pbkdf2_sha256__default_rounds=310000,
)

DB_PATH = Path(__file__).parent.parent / ".run" / "ecoaims.db"

USERS = [
    # (username, password, display_name, role)
    ("admin",            "admin123",       "System Administrator", "energy_manager"),
    ("energy_manager",   "EnergyMan123",   "Energy Manager",       "energy_manager"),
    ("facility_operator","EnergyMan123",   "Facility Operator",    "facility_operator"),
    ("researcher",       "EnergyMan123",   "Researcher",           "researcher"),
    ("auditor",          "EnergyMan123",   "Auditor",              "auditor"),
    ("viewer_user",      "ViewerPass456",  "Viewer User",          "viewer"),
]

def main():
    if not DB_PATH.exists():
        print(f"❌ Database not found: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    # Check users table exists
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
    if not cur.fetchone():
        print("❌ Table 'users' not found in database")
        conn.close()
        sys.exit(1)

    # Clear existing users
    cur.execute("SELECT COUNT(*) FROM users")
    existing = cur.fetchone()[0]
    print(f"📋 Existing users: {existing}")

    print(f"\n🔄 Seeding {len(USERS)} users with PBKDF2-SHA256 hashing...")
    print(f"   Scheme: pbkdf2_sha256, rounds: 310000\n")

    cur.execute("DELETE FROM users")
    print("   Cleared existing users.")

    for username, password, display_name, role in USERS:
        pwd_hash = pwd_context.hash(password)
        cur.execute("""
            INSERT INTO users (username, password_hash, display_name, role, is_active)
            VALUES (?, ?, ?, ?, 1)
        """, (username, pwd_hash, display_name, role))
        print(f"   ✅ {username:20s} | role={role:20s} | hash={pwd_hash[:40]}...")

    conn.commit()

    # Verify
    cur.execute("SELECT id, username, role FROM users ORDER BY id")
    rows = cur.fetchall()
    print(f"\n📊 Database now has {len(rows)} users:")
    for r in rows:
        print(f"   - id={r[0]}, username={r[1]}, role={r[2]}")

    conn.close()
    print(f"\n✅ Seeding complete!")
    print(f"💡 Login credentials:")
    for username, password, _, _ in USERS:
        print(f"   • {username:20s} / {password}")

if __name__ == "__main__":
    main()
