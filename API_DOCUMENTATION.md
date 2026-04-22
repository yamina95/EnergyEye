# EnergyEye API Documentation

Base URL: `http://127.0.0.1:5000`

## Authentication

All protected endpoints require a JWT token in the Authorization header:
```
Authorization: Bearer YOUR_TOKEN_HERE
```

## Endpoints

### 1. User Registration
**POST** `/api/users/register`

**Body:**
```json
{
    "username": "yamina",
    "email": "yamina@test.com",
    "password": "123456"
}
```

**Response:**
```json
{
    "status": "success",
    "message": "Account created successfully!",
    "data": {
        "user_id": 1,
        "username": "yamina",
        "email": "yamina@test.com"
    }
}
```

### 2. User Login
**POST** `/api/users/login`

**Body:**
```json
{
    "username": "yamina",
    "password": "123456"
}
```

**Response:**
```json
{
    "status": "success",
    "message": "Login successful!",
    "data": {
        "token": "eyJhbGci...",
        "username": "yamina",
        "user_id": 1
    }
}
```

### 3. Add Reading
**POST** `/api/readings`

**Body:**
```json
{
    "meter_id": "METER001",
    "value": 125.5
}
```

**Response:**
```json
{
    "status": "success",
    "message": "Reading added successfully!",
    "data": {
        "reading_id": 1,
        "meter_id": "METER001",
        "value": 125.5
    }
}
```

### 4. Get All Readings (Protected)
**GET** `/api/readings`

**Headers:** `Authorization: Bearer TOKEN`

**Response:**
```json
{
    "status": "success",
    "data": {
        "count": 5,
        "readings": [...],
        "requested_by": "yamina"
    }
}
```

### 5. Get Readings by Meter
**GET** `/api/readings/METER001`

**Response:**
```json
{
    "meter_id": "METER001",
    "count": 3,
    "readings": [...]
}
```

### 6. Filter Readings by Date
**GET** `/api/readings/filter?start=2025-03-01&end=2025-03-31&meter_id=METER001`

### 7. Get Consumption Summary (Protected)
**GET** `/api/consumption/summary?period=today&meter_id=METER001`

**Headers:** `Authorization: Bearer TOKEN`

**Periods:** today, week, month

**Response:**
```json
{
    "status": "success",
    "data": {
        "period": "today",
        "total_consumption": 25.5,
        "average_daily": 25.5,
        "reading_count": 10
    }
}
```

### 8. Get Consumption Breakdown (Protected)
**GET** `/api/consumption/breakdown?type=daily&days=7&meter_id=METER001`

**Headers:** `Authorization: Bearer TOKEN`

**Response:**
```json
{
    "status": "success",
    "data": {
        "breakdown": [
            {"date": "2025-03-01", "consumption": 20.5, "reading_count": 5},
            {"date": "2025-03-02", "consumption": 22.0, "reading_count": 6}
        ]
    }
}
```

### 9. Get Alerts (Protected)
**GET** `/api/alerts?unread_only=true`

**Headers:** `Authorization: Bearer TOKEN`

### 10. Create Alert (Protected)
**POST** `/api/alerts`

**Headers:** `Authorization: Bearer TOKEN`

**Body:**
```json
{
    "meter_id": "METER001",
    "alert_type": "high_consumption",
    "message": "Daily limit exceeded!",
    "threshold": 50
}
```

### 11. Mark Alert as Read (Protected)
**PUT** `/api/alerts/1/read`

**Headers:** `Authorization: Bearer TOKEN`

### 12. Check Consumption & Auto-Create Alerts (Protected)
**POST** `/api/alerts/check-consumption`

**Headers:** `Authorization: Bearer TOKEN`

**Body:**
```json
{
    "meter_id": "METER001",
    "daily_limit": 50
}
```

## Error Responses

All errors follow this format:
```json
{
    "status": "error",
    "message": "Error description",
    "data": null
}
```

## Status Codes
- 200: Success
- 201: Created
- 400: Bad Request
- 401: Unauthorized
- 404: Not Found
- 409: Conflict
- 500: Server Error