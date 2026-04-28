# ===== IMPORTS =====
from flask import Flask, jsonify, request
from flask_cors import CORS
import sqlite3
from datetime import datetime, timedelta
import bcrypt
import jwt
import os
from dotenv import load_dotenv
from functools import wraps

# Load secret key from .env file
load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY", "fallback_secret_key")

app = Flask(__name__)
load_dotenv()
CORS(app)

DB_NAME = "energyEye.db"  # must match your actual db filename


# ===== HELPER FUNCTIONS =====
def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def success_response(data, message="Success", status_code=200):
    return jsonify({"status": "success", "message": message, "data": data}), status_code


def error_response(message, status_code=400):
    return jsonify({"status": "error", "message": message, "data": None}), status_code


def validate_registration(data):
    if not data:
        return False, "Request body is empty"

    # Accept both keys
    username = data.get("username") or data.get("user_name")
    email = data.get("email")
    password = data.get("password")

    if not username:
        return False, "username is required"
    if len(username) < 3:
        return False, "username must be at least 3 characters"
    if len(username) > 30:
        return False, "username must be less than 30 characters"

    if not email:
        return False, "email is required"
    if "@" not in email:
        return False, "email must contain @"

    if not password:
        return False, "password is required"
    if len(password) < 6:
        return False, "password must be at least 6 characters"

    return True, None


def validate_meter(data):
    if not data:
        return False, "Request body is empty"

    location = data.get("location")
    meter_number = data.get("meter_number")

    if not location or not isinstance(location, str) or not location.strip():
        return False, "location is required"
    if len(location) > 100:
        return False, "location is too long (max 100)"

    if not meter_number or not isinstance(meter_number, str) or not meter_number.strip():
        return False, "meter_number is required"
    if len(meter_number) > 50:
        return False, "meter_number is too long (max 50)"

    return True, None


def validate_reading(data):
    if not data:
        return False, "Request body is empty"

    meter_id = data.get("meter_id")
    value = data.get("value")

    if meter_id is None:
        return False, "meter_id is required"

    # Accept int OR numeric string like "1"
    if isinstance(meter_id, str):
        if not meter_id.isdigit():
            return False, "meter_id must be an integer"
        meter_id = int(meter_id)

    if not isinstance(meter_id, int):
        return False, "meter_id must be an integer"

    if value is None:
        return False, "value is required"

    # Accept int, float, or numeric string like "142.5"
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return False, "value must be a number"

    if not isinstance(value, (int, float)):
        return False, "value must be a number"
    if value < 0:
        return False, "value cannot be negative"
    if value > 999999:
        return False, "value seems unrealistically high"

    return True, None


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None

        if "Authorization" in request.headers:
            auth_header = request.headers["Authorization"]
            if auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]

        if not token:
            return error_response("Token is missing! Please login first.", 401)

        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
            current_user_id = payload["user_id"]
            current_username = payload["username"]
        except jwt.ExpiredSignatureError:
            return error_response("Token has expired! Please login again.", 401)
        except jwt.InvalidTokenError:
            return error_response("Token is invalid!", 401)

        return f(current_user_id, current_username, *args, **kwargs)

    return decorated


def iso_range_from_dates(start_date: str, end_date: str):
    start_iso = f"{start_date}T00:00:00"
    end_iso = f"{end_date}T23:59:59"
    return start_iso, end_iso


def ensure_schema():
    """
    This tries to make your DB compatible with the code.
    It creates missing tables/columns so your endpoints won't crash.
    """
    conn = get_db_connection()
    cur = conn.cursor()

    # alerts table (if missing)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        meter_id INTEGER,
        alert_type TEXT NOT NULL,
        message TEXT NOT NULL,
        threshold REAL,
        is_read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """)

    # Helper to add column if missing
    def add_column_if_missing(table, col_name, col_def_sql):
        cur.execute(f"PRAGMA table_info({table});")
        cols = [r["name"] for r in cur.fetchall()]
        if col_name not in cols:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {col_def_sql}")

    # Make sure meters has user_id + created_at
    add_column_if_missing("meters", "user_id", "user_id INTEGER")
    add_column_if_missing("meters", "created_at", "created_at TEXT")

    # Make sure readings has meter_id + timestamp + image_url
    add_column_if_missing("readings", "meter_id", "meter_id INTEGER")
    add_column_if_missing("readings", "timestamp", "timestamp TEXT")
    add_column_if_missing("readings", "image_url", "image_url TEXT")

    conn.commit()
    conn.close()


def meter_belongs_to_user(cursor, meter_id: int, user_id: int) -> bool:
    cursor.execute("SELECT id FROM meters WHERE id = ? AND user_id = ?", (meter_id, user_id))
    return cursor.fetchone() is not None


# Run schema check once when app starts
ensure_schema()


# ===== ERROR HANDLERS =====
@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Route not found", "status": 404}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    return jsonify({"error": "Method not allowed", "status": 405}), 405


@app.errorhandler(500)
def internal_error(error):
    return jsonify({"error": "Internal server error", "status": 500}), 500


# ===== ROUTES =====
@app.route("/")
def home():
    return jsonify({
        "message": "EnergyEye API v1.0",
        "endpoints": {
            "POST /api/users/register": "Register a new user",
            "POST /api/users/login": "Login and get token",
            "POST /api/meters": "Create meter for logged-in user (protected)",
            "GET /api/meters": "List user meters (protected)",
            "POST /api/readings": "Add a new meter reading (protected)",
            "POST /api/external/reading": "Add a new reading from AI / Render / device using API key",
            "GET /api/readings": "Get all readings for logged-in user (protected)",
            "GET /api/readings/<meter_id>": "Get readings for one meter (protected)",
            "GET /api/readings/filter": "Get readings by date range (protected)",
            "GET /api/billing": "Calculate usage + cost (protected)",
            "GET /api/consumption/summary": "Consumption summary (protected)",
            "GET /api/consumption/breakdown": "Consumption breakdown (protected)",
            "POST /api/alerts": "Create alert (protected)",
            "GET /api/alerts": "List alerts (protected)",
            "PUT /api/alerts/<alert_id>/read": "Mark alert read (protected)",
            "POST /api/alerts/check-consumption": "Auto alert if consumption high (protected)"
        }
    })


# ===== USERS =====
@app.route("/api/users/register", methods=["POST"])
def register():
    try:
        data = request.get_json()

        is_valid, msg = validate_registration(data)
        if not is_valid:
            return error_response(msg)

        user_name = data.get("username") or data.get("user_name")
        email = data.get("email")
        password = data.get("password")

        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

        conn = get_db_connection()
        cursor = conn.cursor()

        # IMPORTANT: DB column is user_name
        cursor.execute("SELECT id FROM users WHERE user_name = ?", (user_name,))
        if cursor.fetchone():
            conn.close()
            return error_response("Username already taken", 409)

        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        if cursor.fetchone():
            conn.close()
            return error_response("Email already registered", 409)

        cursor.execute("""
            INSERT INTO users (user_name, email, password_hash, created_at)
            VALUES (?, ?, ?, ?)
        """, (user_name, email, password_hash, datetime.now().isoformat()))

        conn.commit()
        user_id = cursor.lastrowid
        conn.close()

        return success_response(
            data={"user_id": user_id, "username": user_name, "email": email},
            message="Account created successfully!",
            status_code=201
        )

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/users/login", methods=["POST"])
def login():
    try:
        data = request.get_json()
        if not data:
            return error_response("Request body is empty")

        username = data.get("username")
        password = data.get("password")

        if not username or not password:
            return error_response("username and password are required")

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_name = ?", (username,))
        user = cursor.fetchone()
        conn.close()

        if not user:
            return error_response("Invalid username or password", 401)

        if not bcrypt.checkpw(password.encode("utf-8"), user["password_hash"].encode("utf-8")):
            return error_response("Invalid username or password", 401)

        token_payload = {
            "user_id": user["id"],
            "username": user["user_name"],
            "exp": datetime.utcnow() + timedelta(hours=24)
        }
        token = jwt.encode(token_payload, SECRET_KEY, algorithm="HS256")

        return success_response(
            data={"token": token, "user_id": user["id"], "user_name": user["user_name"]},
            message="Login successful!"
        )

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


# ===== METERS (PROTECTED) =====
@app.route("/api/meters", methods=["POST"])
@token_required
def create_meter(current_user_id, current_username):
    try:
        data = request.get_json()
        is_valid, msg = validate_meter(data)
        if not is_valid:
            return error_response(msg)

        location = data["location"].strip()
        meter_number = data["meter_number"].strip()

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM meters WHERE meter_number = ? AND user_id = ?", (meter_number, current_user_id))
        if cursor.fetchone():
            conn.close()
            return error_response("You already have a meter with this meter_number", 409)

        cursor.execute("""
            INSERT INTO meters (location, meter_number, created_at, user_id)
            VALUES (?, ?, ?, ?)
        """, (location, meter_number, datetime.now().isoformat(), current_user_id))

        conn.commit()
        meter_id = cursor.lastrowid
        conn.close()

        return success_response(
            data={"meter_id": meter_id, "location": location, "meter_number": meter_number},
            message="Meter created successfully!",
            status_code=201
        )

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/meters", methods=["GET"])
@token_required
def list_meters(current_user_id, current_username):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, location, meter_number, created_at
            FROM meters
            WHERE user_id = ?
            ORDER BY created_at DESC
        """, (current_user_id,))
        rows = cursor.fetchall()
        conn.close()

        meters = [{
            "id": r["id"],
            "location": r["location"],
            "meter_number": r["meter_number"],
            "created_at": r["created_at"]
        } for r in rows]

        return success_response({"count": len(meters), "meters": meters})

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


# ===== READINGS (PROTECTED) =====
@app.route("/api/readings", methods=["POST"])
@token_required
def add_reading(current_user_id, current_username):
    try:
        data = request.get_json()
        is_valid, msg = validate_reading(data)
        if not is_valid:
            return error_response(msg)

        meter_id = data["meter_id"]
        if isinstance(meter_id, str):
            meter_id = int(meter_id)

        value = data["value"]
        if isinstance(value, str):
            value = float(value)

        conn = get_db_connection()
        cursor = conn.cursor()

        if not meter_belongs_to_user(cursor, meter_id, current_user_id):
            conn.close()
            return error_response("You do not own this meter (or meter not found).", 403)

        cursor.execute("""
            INSERT INTO readings (meter_id, value, timestamp)
            VALUES (?, ?, ?)
        """, (meter_id, value, datetime.now().isoformat()))

        conn.commit()
        reading_id = cursor.lastrowid
        conn.close()

        return success_response(
            data={"reading_id": reading_id, "meter_id": meter_id, "value": value},
            message="Reading added successfully!",
            status_code=201
        )

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


# ===== EXTERNAL / AI / RENDER (API KEY PROTECTED) =====
# ===== EXTERNAL / AI / RENDER (API KEY PROTECTED) =====
@app.route("/api/external/reading", methods=["POST"])
def external_reading():
    try:
        api_key = request.headers.get("X-API-Key")
        if api_key != os.getenv("DEVICE_API_KEY"):
            return error_response("Unauthorized source", 401)

        data = request.get_json() or {}

        is_valid, msg = validate_reading(data)
        if not is_valid:
            return error_response(msg, 400)

        meter_id = data.get("meter_id")
        value = data.get("value")
        image_url = data.get("image_url", None)

        if isinstance(meter_id, str):
            meter_id = int(meter_id)

        if isinstance(value, str):
            value = float(value)

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM meters WHERE id = ?", (meter_id,))
        meter = cursor.fetchone()

        if not meter:
            conn.close()
            return error_response("Meter not found", 404)

        cursor.execute(
            "SELECT value FROM readings WHERE meter_id = ? ORDER BY timestamp DESC LIMIT 1",
            (meter_id,)
        )
        last_reading = cursor.fetchone()

        if last_reading and value < float(last_reading["value"]):
            conn.close()
            return error_response("Reading must be greater than previous value", 400)

        cursor.execute("""
            INSERT INTO readings (meter_id, value, timestamp, image_url)
            VALUES (?, ?, ?, ?)
        """, (meter_id, value, datetime.now().isoformat(), image_url))

        conn.commit()
        reading_id = cursor.lastrowid
        conn.close()

        return success_response(
            {
                "reading_id": reading_id,
                "meter_id": meter_id,
                "value": value,
                "image_url": image_url
            },
            "Reading saved from external source",
            201
        )

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/readings", methods=["GET"])
@token_required
def get_readings(current_user_id, current_username):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT r.*
            FROM readings r
            JOIN meters m ON r.meter_id = m.id
            WHERE m.user_id = ?
            ORDER BY r.timestamp DESC
        """, (current_user_id,))
        rows = cursor.fetchall()
        conn.close()

        readings = [{
            "id": r["id"],
            "meter_id": r["meter_id"],
            "value": r["value"],
            "timestamp": r["timestamp"],
            "image_url": r["image_url"]
        } for r in rows]

        return success_response({"count": len(readings), "readings": readings})

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/readings/<int:meter_id>", methods=["GET"])
@token_required
def get_readings_by_meter(current_user_id, current_username, meter_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        if not meter_belongs_to_user(cursor, meter_id, current_user_id):
            conn.close()
            return error_response("You do not own this meter (or meter not found).", 403)

        cursor.execute("""
            SELECT * FROM readings
            WHERE meter_id = ?
            ORDER BY timestamp DESC
        """, (meter_id,))
        rows = cursor.fetchall()
        conn.close()

        readings = [{
            "id": r["id"],
            "meter_id": r["meter_id"],
            "value": r["value"],
            "timestamp": r["timestamp"],
            "image_url": r["image_url"]
        } for r in rows]

        return success_response({"meter_id": meter_id, "count": len(readings), "readings": readings})

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/readings/filter", methods=["GET"])
@token_required
def get_readings_by_date(current_user_id, current_username):
    try:
        start_date = request.args.get("start")
        end_date = request.args.get("end")
        meter_id = request.args.get("meter_id")

        if not start_date or not end_date:
            return error_response("start and end are required. Example: ?start=2026-03-01&end=2026-03-31", 400)

        start_iso, end_iso = iso_range_from_dates(start_date, end_date)

        conn = get_db_connection()
        cursor = conn.cursor()

        if meter_id:
            if not meter_id.isdigit():
                conn.close()
                return error_response("meter_id must be an integer", 400)
            meter_id = int(meter_id)

            if not meter_belongs_to_user(cursor, meter_id, current_user_id):
                conn.close()
                return error_response("You do not own this meter (or meter not found).", 403)

            cursor.execute("""
                SELECT * FROM readings
                WHERE meter_id = ?
                AND timestamp BETWEEN ? AND ?
                ORDER BY timestamp DESC
            """, (meter_id, start_iso, end_iso))
        else:
            cursor.execute("""
                SELECT r.*
                FROM readings r
                JOIN meters m ON r.meter_id = m.id
                WHERE m.user_id = ?
                AND r.timestamp BETWEEN ? AND ?
                ORDER BY r.timestamp DESC
            """, (current_user_id, start_iso, end_iso))

        rows = cursor.fetchall()
        conn.close()

        readings = [{
            "id": r["id"],
            "meter_id": r["meter_id"],
            "value": r["value"],
            "timestamp": r["timestamp"],
            "image_url": r["image_url"]
        } for r in rows]

        return success_response({"start": start_date, "end": end_date, "meter_id": meter_id or "all", "count": len(readings), "readings": readings})

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


# ===== BILLING (PROTECTED) =====
@app.route("/api/billing", methods=["GET"])
@token_required
def billing(current_user_id, current_username):
    try:
        meter_id = request.args.get("meter_id")
        start_date = request.args.get("start")
        end_date = request.args.get("end")
        price = request.args.get("price", "0.30")

        if not meter_id or not start_date or not end_date:
            return error_response("meter_id, start, end are required.", 400)

        if not meter_id.isdigit():
            return error_response("meter_id must be an integer", 400)
        meter_id = int(meter_id)

        try:
            price_per_unit = float(price)
        except ValueError:
            return error_response("price must be a number", 400)

        start_iso, end_iso = iso_range_from_dates(start_date, end_date)

        conn = get_db_connection()
        cursor = conn.cursor()

        if not meter_belongs_to_user(cursor, meter_id, current_user_id):
            conn.close()
            return error_response("You do not own this meter (or meter not found).", 403)

        cursor.execute("""
            SELECT MIN(value) AS min_v, MAX(value) AS max_v
            FROM readings
            WHERE meter_id = ?
            AND timestamp BETWEEN ? AND ?
        """, (meter_id, start_iso, end_iso))
        row = cursor.fetchone()
        conn.close()

        if not row or row["min_v"] is None or row["max_v"] is None:
            return error_response("Not enough readings in this date range.", 404)

        usage = float(row["max_v"]) - float(row["min_v"])
        if usage < 0:
            return error_response("Usage is negative (meter may have reset).", 400)

        total_cost = usage * price_per_unit

        return success_response({
            "meter_id": meter_id,
            "start": start_date,
            "end": end_date,
            "usage": round(usage, 4),
            "price_per_unit": round(price_per_unit, 4),
            "total_cost": round(total_cost, 2)
        }, message="Billing calculated successfully!")

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


# ===== CONSUMPTION (PROTECTED) =====
@app.route("/api/consumption/summary", methods=["GET"])
@token_required
def get_consumption_summary(current_user_id, current_username):
    try:
        meter_id = request.args.get("meter_id")
        period = request.args.get("period", "today")  # today/week/month

        now = datetime.now()
        if period == "today":
            start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elif period == "week":
            start_dt = now - timedelta(days=7)
        elif period == "month":
            start_dt = now - timedelta(days=30)
        else:
            return error_response("Invalid period. Use: today, week, month", 400)

        conn = get_db_connection()
        cursor = conn.cursor()

        if meter_id:
            if not meter_id.isdigit():
                conn.close()
                return error_response("meter_id must be an integer", 400)
            meter_id = int(meter_id)

            if not meter_belongs_to_user(cursor, meter_id, current_user_id):
                conn.close()
                return error_response("You do not own this meter (or meter not found).", 403)

            cursor.execute("""
                SELECT * FROM readings
                WHERE meter_id = ? AND timestamp >= ?
                ORDER BY timestamp ASC
            """, (meter_id, start_dt.isoformat()))
        else:
            cursor.execute("""
                SELECT r.*
                FROM readings r
                JOIN meters m ON r.meter_id = m.id
                WHERE m.user_id = ? AND r.timestamp >= ?
                ORDER BY r.timestamp ASC
            """, (current_user_id, start_dt.isoformat()))

        readings = cursor.fetchall()
        conn.close()

        if len(readings) < 2:
            return success_response({
                "period": period,
                "meter_id": meter_id or "all",
                "total_consumption": 0,
                "reading_count": len(readings),
                "message": "Not enough readings to calculate consumption"
            })

        first_val = readings[0]["value"]
        last_val = readings[-1]["value"]
        total = float(last_val) - float(first_val)

        days = max((now - start_dt).days, 1)
        avg_daily = total / days

        return success_response({
            "period": period,
            "meter_id": meter_id or "all",
            "total_consumption": round(total, 2),
            "average_daily": round(avg_daily, 2),
            "reading_count": len(readings),
            "start_date": start_dt.isoformat(),
            "end_date": now.isoformat()
        })

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/consumption/breakdown", methods=["GET"])
@token_required
def get_consumption_breakdown(current_user_id, current_username):
    try:
        meter_id = request.args.get("meter_id")
        breakdown_type = request.args.get("type", "daily")
        days = int(request.args.get("days", 7))

        if breakdown_type not in ["daily", "monthly"]:
            return error_response("Invalid type. Use: daily or monthly", 400)

        start_dt = datetime.now() - timedelta(days=days)

        conn = get_db_connection()
        cursor = conn.cursor()

        if meter_id:
            if not meter_id.isdigit():
                conn.close()
                return error_response("meter_id must be an integer", 400)
            meter_id = int(meter_id)

            if not meter_belongs_to_user(cursor, meter_id, current_user_id):
                conn.close()
                return error_response("You do not own this meter (or meter not found).", 403)

            cursor.execute("""
                SELECT * FROM readings
                WHERE meter_id = ? AND timestamp >= ?
                ORDER BY timestamp ASC
            """, (meter_id, start_dt.isoformat()))
        else:
            cursor.execute("""
                SELECT r.*
                FROM readings r
                JOIN meters m ON r.meter_id = m.id
                WHERE m.user_id = ? AND r.timestamp >= ?
                ORDER BY r.timestamp ASC
            """, (current_user_id, start_dt.isoformat()))

        readings = cursor.fetchall()
        conn.close()

        if not readings:
            return success_response({"breakdown_type": breakdown_type, "breakdown": [], "message": "No readings found"})

        daily_map = {}
        for r in readings:
            ts = datetime.fromisoformat(r["timestamp"])
            key = ts.strftime("%Y-%m-%d")
            daily_map.setdefault(key, []).append(float(r["value"]))

        breakdown = []
        for day in sorted(daily_map.keys()):
            vals = daily_map[day]
            breakdown.append({
                "date": day,
                "consumption": round(max(vals) - min(vals), 2),
                "reading_count": len(vals),
                "min_reading": min(vals),
                "max_reading": max(vals)
            })

        return success_response({
            "breakdown_type": breakdown_type,
            "meter_id": meter_id or "all",
            "days": days,
            "breakdown": breakdown,
            "total_days": len(breakdown)
        })

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


# ===== ALERTS (PROTECTED) =====
@app.route("/api/alerts", methods=["POST"])
@token_required
def create_alert(current_user_id, current_username):
    try:
        data = request.get_json() or {}
        meter_id = data.get("meter_id")
        alert_type = data.get("alert_type")
        message = data.get("message")
        threshold = data.get("threshold")

        if not alert_type or not message:
            return error_response("alert_type and message are required", 400)

        conn = get_db_connection()
        cursor = conn.cursor()

        if meter_id is not None:
            if isinstance(meter_id, str) and meter_id.isdigit():
                meter_id = int(meter_id)
            if isinstance(meter_id, int):
                if not meter_belongs_to_user(cursor, meter_id, current_user_id):
                    conn.close()
                    return error_response("You do not own this meter (or meter not found).", 403)
            else:
                conn.close()
                return error_response("meter_id must be an integer", 400)

        cursor.execute("""
            INSERT INTO alerts (user_id, meter_id, alert_type, message, threshold, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (current_user_id, meter_id, alert_type, message, threshold, datetime.now().isoformat()))

        conn.commit()
        alert_id = cursor.lastrowid
        conn.close()

        return success_response({"alert_id": alert_id}, "Alert created successfully!", 201)

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/alerts", methods=["GET"])
@token_required
def get_alerts(current_user_id, current_username):
    try:
        unread_only = request.args.get("unread_only", "false").lower() == "true"

        conn = get_db_connection()
        cursor = conn.cursor()

        if unread_only:
            cursor.execute("""
                SELECT * FROM alerts
                WHERE user_id = ? AND is_read = 0
                ORDER BY created_at DESC
            """, (current_user_id,))
        else:
            cursor.execute("""
                SELECT * FROM alerts
                WHERE user_id = ?
                ORDER BY created_at DESC
            """, (current_user_id,))

        alerts = cursor.fetchall()
        conn.close()

        alerts_list = [{
            "id": a["id"],
            "meter_id": a["meter_id"],
            "alert_type": a["alert_type"],
            "message": a["message"],
            "threshold": a["threshold"],
            "is_read": bool(a["is_read"]),
            "created_at": a["created_at"]
        } for a in alerts]

        unread_count = sum(1 for a in alerts_list if not a["is_read"])

        return success_response({"alerts": alerts_list, "total_count": len(alerts_list), "unread_count": unread_count})

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/alerts/<int:alert_id>/read", methods=["PUT"])
@token_required
def mark_alert_read(current_user_id, current_username, alert_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM alerts WHERE id = ? AND user_id = ?", (alert_id, current_user_id))
        alert = cursor.fetchone()
        if not alert:
            conn.close()
            return error_response("Alert not found", 404)

        cursor.execute("UPDATE alerts SET is_read = 1 WHERE id = ?", (alert_id,))
        conn.commit()
        conn.close()

        return success_response({"alert_id": alert_id, "is_read": True}, "Alert marked as read")

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


@app.route("/api/alerts/check-consumption", methods=["POST"])
@token_required
def check_consumption_alerts(current_user_id, current_username):
    try:
        data = request.get_json() or {}
        meter_id = data.get("meter_id")
        daily_limit = data.get("daily_limit", 50)

        if meter_id is None:
            return error_response("meter_id is required", 400)

        if isinstance(meter_id, str) and meter_id.isdigit():
            meter_id = int(meter_id)
        if not isinstance(meter_id, int):
            return error_response("meter_id must be an integer", 400)

        conn = get_db_connection()
        cursor = conn.cursor()

        if not meter_belongs_to_user(cursor, meter_id, current_user_id):
            conn.close()
            return error_response("You do not own this meter (or meter not found).", 403)

        today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        cursor.execute("""
            SELECT * FROM readings
            WHERE meter_id = ? AND timestamp >= ?
            ORDER BY timestamp ASC
        """, (meter_id, today_start.isoformat()))
        readings = cursor.fetchall()

        if len(readings) < 2:
            conn.close()
            return success_response({"alert_created": False, "message": "Not enough readings to calculate consumption"})

        first_val = float(readings[0]["value"])
        last_val = float(readings[-1]["value"])
        today_consumption = last_val - first_val

        if today_consumption > float(daily_limit):
            alert_message = (
                f"High consumption alert! You've used {today_consumption:.2f} today, "
                f"exceeding the limit of {daily_limit}."
            )
            cursor.execute("""
                INSERT INTO alerts (user_id, meter_id, alert_type, message, threshold, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (current_user_id, meter_id, "high_consumption", alert_message, daily_limit, datetime.now().isoformat()))
            conn.commit()
            alert_id = cursor.lastrowid
            conn.close()

            return success_response({
                "alert_created": True,
                "alert_id": alert_id,
                "consumption": today_consumption,
                "limit": daily_limit,
                "message": alert_message
            }, "Alert created!")

        conn.close()
        return success_response({
            "alert_created": False,
            "consumption": today_consumption,
            "limit": daily_limit,
            "message": f"Consumption is within limits ({today_consumption:.2f}/{daily_limit})."
        })

    except Exception as e:
        return error_response(f"Server error: {str(e)}", 500)


# ===== RUN APP =====
if __name__ == "__main__":
    app.run(debug=True, port=5000)