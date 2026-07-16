# Dashboard API Documentation

## Overview

This document provides comprehensive documentation for the Dashboard APIs in the Demokrito MRSP Django project.

**Base URL**: `http://127.0.0.1:8001/dashboard/api/v1/`

## Authentication

The Dashboard APIs require JWT (JSON Web Token) authentication:
- **Authentication Method**: JWT Token in Authorization header
- **Header Format**: `Authorization: JWT <your-jwt-token>`
- **Token Source**: Obtain from login API (`/api/auth/v1/user-login-api/`)

## API Endpoints

### 1. Dashboard Count Data API

#### Endpoint
```
GET /dashboard/api/v1/dashboard/count/
```

#### Description
Retrieves statistical count data for the dashboard based on user role and permissions.

#### Authentication
**Required**: JWT token in Authorization header

#### Request Headers
```
Authorization: JWT eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json
```

#### Request Parameters
None required.

#### Response Format
```json
{
    "results": {
        "survey_forms": 68,
        "response_validations": 0,
        "total_approvals": 0,
        "team_members": 2
    },
    "message": "Success"
}
```

#### Response Fields
| Field | Type | Description |
|-------|------|-------------|
| `survey_forms` | Integer | Total number of document conversions accessible to user |
| `response_validations` | Integer | Number of response validations (currently 0) |
| `total_approvals` | Integer | Number of approved documents |
| `team_members` | Integer | Number of team members in user's scope |

#### User Role Behavior
- **SUPERADMIN**: Returns all system-wide data
- **PROJECT_MANAGER**: Returns company-specific data
- **TEAM**: Returns team-accessible data within company

#### Sample Requests

**cURL:**
```bash
curl -X GET \
  -H "Authorization: JWT your-jwt-token-here" \
  -H "Content-Type: application/json" \
  http://127.0.0.1:8001/dashboard/api/v1/dashboard/count/
```

**JavaScript (Axios):**
```javascript
const response = await axios.get(
  'http://127.0.0.1:8001/dashboard/api/v1/dashboard/count/',
  {
    headers: {
      'Authorization': 'JWT ' + localStorage.getItem('jwt_token'),
      'Content-Type': 'application/json'
    }
  }
);
```

**Python (Requests):**
```python
import requests

headers = {
    'Authorization': f'JWT {jwt_token}',
    'Content-Type': 'application/json'
}

response = requests.get(
    'http://127.0.0.1:8001/dashboard/api/v1/dashboard/count/',
    headers=headers
)
```

#### Sample Response
```json
{
    "results": {
        "survey_forms": 68,
        "response_validations": 0,
        "total_approvals": 0,
        "team_members": 2
    },
    "message": "Success"
}
```

### 2. Dashboard Graph Data API

#### Endpoint
```
GET /dashboard/api/v1/dashboard/graph/
```

#### Description
Retrieves timeline data for dashboard graphs showing monthly statistics throughout the current year.

#### Authentication
**Required**: JWT token in Authorization header

#### Request Headers
```
Authorization: JWT eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json
```

#### Request Parameters
None required.

#### Response Format
```json
{
    "results": {
        "validations_timeline": [0, 0, 0, 0, 0, 0, 0, 0, 0],
        "surveys_timeline": [0, 0, 0, 0, 0, 0, 55, 13, 0]
    },
    "message": "Success"
}
```

#### Response Fields
| Field | Type | Description |
|-------|------|-------------|
| `validations_timeline` | Array[Integer] | Monthly validation counts from January to current month |
| `surveys_timeline` | Array[Integer] | Monthly survey form counts from January to current month |

#### Timeline Data
- **Array Length**: From January to current month (1-12 elements)
- **Index Mapping**: Array[0] = January, Array[1] = February, etc.
- **Data Scope**: Based on user role permissions (same as count data)

#### Sample Requests

**cURL:**
```bash
curl -X GET \
  -H "Authorization: JWT your-jwt-token-here" \
  -H "Content-Type: application/json" \
  http://127.0.0.1:8001/dashboard/api/v1/dashboard/graph/
```

**JavaScript (Fetch):**
```javascript
const response = await fetch(
  'http://127.0.0.1:8001/dashboard/api/v1/dashboard/graph/',
  {
    method: 'GET',
    headers: {
      'Authorization': 'JWT ' + getJWTToken(),
      'Content-Type': 'application/json'
    }
  }
);
const data = await response.json();
```

#### Sample Response
```json
{
    "results": {
        "validations_timeline": [0, 0, 0, 0, 0, 0, 0, 0, 0],
        "surveys_timeline": [0, 0, 0, 0, 0, 0, 55, 13, 0]
    },
    "message": "Success"
}
```

## Error Handling

### Authentication Errors

**401 Unauthorized (Missing Token):**
```json
{
    "detail": "Authentication credentials were not provided."
}
```

**401 Unauthorized (Invalid Token):**
```json
{
    "detail": "Signature has expired."
}
```

**401 Unauthorized (Malformed Token):**
```json
{
    "detail": "Error decoding signature."
}
```

### Server Errors

**500 Internal Server Error:**
```json
{
    "results": {
        "survey_forms": 0,
        "response_validations": 0,
        "total_approvals": 0,
        "team_members": 0
    },
    "message": "Success"
}
```
*Note: The API returns default zero values instead of error responses for better frontend stability.*

## Data Integrity Features

### Null Value Handling
- All count fields are guaranteed to return integers (never null)
- Database query failures return 0 instead of null
- Missing user attributes are handled gracefully
- Exception handling ensures API stability

### User Permission Handling
- Users without company associations receive zero counts
- Anonymous users are handled with default responses
- Role-based data filtering is applied consistently

## Rate Limiting
Currently no rate limiting is implemented, but it's recommended for production use.

## CORS Support
CORS is configured to allow cross-origin requests from frontend applications.

## Development Notes
- **Database**: Uses SQLite for development
- **Timezone**: All timestamps are in UTC
- **Caching**: No caching implemented (consider Redis for production)
- **Logging**: All API calls are logged for debugging

## Production Considerations
1. Implement rate limiting
2. Add response caching
3. Use PostgreSQL instead of SQLite
4. Enable HTTPS
5. Add API monitoring and alerting
6. Implement request/response compression
