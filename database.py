import sqlite3
from datetime import datetime

def create_tables():
    conn = sqlite3.connect('energyEye.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL 
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS meters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            location TEXT NOT NULL,
            meter_number TEXT NOT NULL,
            created_at TEXT NOT NULL ,       
            user_id INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)ON DELETE CASCADE
            
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            value REAL NOT NULL,
            timestamp TEXT NOT NULL,
            image_url TEXT,
            meter_id INTEGER NOT NULL,
            FOREIGN KEY (meter_id) REFERENCES meters(id)ON DELETE CASCADE
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            meter_id TEXT,
            alert_type TEXT NOT NULL,
            message TEXT NOT NULL,
            threshold REAL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
  

    conn.commit()
    conn.close()
print("database created successfulyy")

if __name__=='__main__':
    create_tables()