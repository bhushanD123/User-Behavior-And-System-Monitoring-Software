# Monitor System — Requirements & Setup

## Project Structure
```
monitor_system/
├── backend/
│   ├── app.py          ← Flask API server
│   ├── models.py       ← Database models
│   └── screenshots/    ← Uploaded screenshots (auto-created)
├── frontend/
│   └── index.html      ← Full SPA (Admin Panel + User Dashboard)
└── agent/
    └── agent.py        ← Runs on each user's machine
```

## 1. Backend Setup

```bash
cd backend
pip install flask flask-jwt-extended flask-sqlalchemy flask-socketio flask-cors werkzeug requests
python app.py
```

Server starts at: http://localhost:5000
Default admin login: admin / admin123

## 2. Agent Setup (on each user machine)

```bash
cd agent
pip install psutil pillow pystray requests
```

Edit agent.py — set these 3 variables:
```python
SERVER_URL = "http://YOUR_SERVER_IP:5000"
USERNAME   = "user1"       # must match a user in the system
PASSWORD   = "user1pass"
```

Or use environment variables:
```bash
set MONITOR_SERVER=http://192.168.1.100:5000
set MONITOR_USER=bhu
set MONITOR_PASS=mypassword
python agent.py
```

## 3. Admin Panel

Open browser → http://localhost:5000
Login: admin / admin123

### Admin can:
- Add new users with role + job role
- Block/unblock users
- Add block rules (block specific apps or categories per user or globally)
- Set permissions per job role (which categories/apps are allowed)
- See all user activity in real time (live feed via WebSocket)
- View all events in filterable table

### User can:
- See their own activity dashboard
- View time breakdown by app and category
- Browse their screenshots

## 4. API Endpoints Reference

### Auth
- POST /api/auth/login          → returns JWT token
- GET  /api/auth/me             → current user info

### Admin
- GET  /api/admin/users         → list all users
- POST /api/admin/users         → create user
- PATCH /api/admin/users/:id    → update user (block/unblock/role)
- DELETE /api/admin/users/:id   → delete user
- GET  /api/admin/activity      → all events (all users)
- GET  /api/admin/stats         → summary counts
- GET  /api/admin/permissions   → job role permissions
- POST /api/admin/permissions   → set/update permission
- GET  /api/admin/blocks        → block rules
- POST /api/admin/blocks        → add block rule
- DELETE /api/admin/blocks/:id  → remove block rule

### Agent (called by agent.py)
- POST /api/agent/session/start       → start a session
- POST /api/agent/session/:id/end     → end session
- POST /api/agent/event               → send one activity event
- POST /api/agent/screenshot          → upload screenshot file
- POST /api/agent/check_permission    → check if app/category is allowed

### User
- GET /api/user/events          → own events
- GET /api/user/stats           → own usage stats

## 5. Job Roles & Default Permissions

| Role       | Allowed Categories      | Blocked By Default  |
|------------|-------------------------|---------------------|
| Developer  | Work, System            | Entertainment       |
| HR         | Work, Browser, System   | Entertainment       |
| Manager    | All                     | None                |
| General    | Work, System            | Entertainment       |

Admin can change these any time from the Permissions page.
