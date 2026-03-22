# 🚨 RescueLink — DisasterNet v6

> An infrastructure-free disaster communication system built for real-world emergency scenarios where internet and cell towers may be down.

RescueLink enables **real-time coordination between field rescue teams and a central base station** using only two laptops and a WiFi connection — no internet required for core functionality.

Inspired by [ROSNet](https://github.com/neelabhro/ROSNet-A-WMN-based-Framework-using-UAVs-and-Ground-Nodes-for-Disaster-Management) (IEEE award-winning UAV mesh network framework) and classic disaster management systems, this project strips the concept down to a working, demonstrable prototype using Python Flask and SQLite.

---

## 📸 Screenshots

| Field Terminal | Base Station Dashboard |
|---|---|
| SOS button, live map, private chat | 3-column command center with live map |

---

## ✨ Features

### 🆘 Field Terminal (Computer B)
- **SOS Alert** — sends GPS coordinates instantly to base station, tagged as disaster or personal emergency based on location
- **Live Map** — Leaflet map with shelter locations, disaster zones, and user position
- **Location-Based Alerts** — only receives disaster alerts if within the defined radius
- **Incident Reporting** — type, severity, location, details
- **Private Chat** — direct encrypted-style channel with base station
- **First Aid Guides** — offline guides for Bleeding, CPR, Burns, Fracture, Drowning, Shock
- **Call 112** — direct dial on mobile
- **Manual Coordinate Input** — fallback when GPS is blocked on HTTP

### 🖥️ Base Station Dashboard (Computer A)
- **Broadcast Alert System** — set disaster epicenter on map, define radius (10–1000km), broadcast to affected users only
- **Haversine Distance Filtering** — users outside the alert radius don't receive notifications
- **Live Map** — SOS markers, report markers, shelter labels, disaster zone polygons, radius circle
- **Draw Disaster Zones** — click to draw polygon zones on map
- **WhatsApp-style Messaging** — private threads per user, admin can initiate conversations
- **Broadcast Messages** — send to all connected users at once
- **SOS Management** — focus on map, resolve, chat directly from alert
- **Report Management** — filter by disaster/personal/status, update inline
- **Shelter Management** — add by clicking map (no manual lat/lon), deduplication
- **Alert History** — full log of all past alerts with radius and timestamps
- **Beep Alert** — audio notification on new SOS

---

## 🏗️ Architecture

```
                    ┌─────────────────────┐
                    │   Computer A        │
                    │   Flask + SQLite    │
                    │   Base Station      │
                    └────────┬────────────┘
                             │
              WiFi / ngrok tunnel
                             │
              ┌──────────────┴──────────────┐
              │                             │
    ┌─────────▼──────────┐    ┌─────────────▼──────────┐
    │   Computer B        │    │   Any Device            │
    │   Field Terminal    │    │   (Phone, Tablet)       │
    │   Browser only      │    │   Browser only          │
    └────────────────────┘    └────────────────────────┘
```

**Stack:**
- Backend: Python 3 + Flask + SQLite
- Frontend: Vanilla HTML/CSS/JS (no framework)
- Maps: Leaflet.js + OpenStreetMap
- Networking: Windows WiFi / ngrok tunnel
- No external APIs, no database server, no npm

---

## 🚀 Quick Start

### Requirements
- Python 3.8+ with pip
- Two computers on the same network (or ngrok for GPS support)

### Run

**Computer A (Server):**
```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/rescuelink-disasternet.git
cd rescuelink-disasternet

# Install dependencies
pip install flask

# Start server
python app.py
```

Or on Windows — double-click `START_SERVER.bat`

**Computer B (Field):**
Open browser → `http://COMPUTER_A_IP:5000/`

**Admin Dashboard:**
Open browser → `http://localhost:5000/admin`
Default login: `admin` / `admin123`

---

## 🌐 GPS Support (HTTPS via ngrok)

GPS requires HTTPS. Use ngrok to get a trusted HTTPS URL:

```bash
# Install ngrok from ngrok.com
ngrok http 5000
# Opens: https://abc123.ngrok-free.app
```

Computer B opens the ngrok URL — GPS works automatically, no network restrictions.

---

## 📡 How Location-Based Alerts Work

```
Admin sets:
  Epicenter: click on map (e.g. Chennai 13.08°N, 80.27°E)
  Radius: 50 km
  Type: Flood
  
User polls: GET /api/active_alert?lat=13.15&lon=80.30
  Server: haversine(13.08, 80.27, 13.15, 80.30) = 9.2 km
  9.2 km < 50 km → user gets alert ✅

User polls: GET /api/active_alert?lat=8.71&lon=77.75  (Tirunelveli)
  Server: haversine(13.08, 80.27, 8.71, 77.75) = 558 km
  558 km > 50 km → {"active": false, "out_of_range": true} ✅
```

---

## 🗺️ Upgrade Path

| Phase | Setup | Range |
|---|---|---|
| v1–v6 (current) | Two laptops + WiFi | ~50m hotspot, unlimited via ngrok |
| Phase 2 | Raspberry Pi as relay | ~100m |
| Phase 3 | Pi on drone | ~500m line-of-sight |
| Phase 4 | Multi-Pi mesh (BLE) | km-scale |

The Flask app runs identically on a Raspberry Pi — no code changes needed.

---

## 📁 Project Structure

```
rescuelink/
├── app.py              # Flask backend (all routes + Haversine logic)
├── START_SERVER.bat    # Windows one-click launcher
├── rescuelink.db       # SQLite database (auto-created on first run)
└── templates/
    ├── field.html      # Field terminal UI
    ├── admin.html      # Base station dashboard
    └── admin_login.html
```

---

## 🔌 API Reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/active_alert?lat=&lon=` | Get active alert (location-filtered) |
| POST | `/api/sos` | Send SOS with GPS |
| POST | `/api/submit_report` | Submit incident report |
| POST | `/api/send_message` | Send chat message |
| GET | `/api/messages/thread/:name` | Get private thread |
| GET | `/api/messages/broadcast` | Get broadcast messages |
| POST | `/api/admin/disaster/broadcast` | Broadcast disaster alert |
| POST | `/api/admin/disaster/clear` | Clear active alert |
| POST | `/api/admin/reply` | Admin replies to user thread |
| POST | `/api/admin/broadcast_msg` | Admin broadcasts to all |
| GET | `/api/admin/threads` | List all user conversations |
| POST | `/api/admin/zones` | Add disaster zone polygon |
| GET/POST/DELETE | `/api/admin/shelters` | Manage shelters |

---

## 🧠 Inspiration

- **ROSNet** — IEEE award-winning UAV mesh network for disaster management
- **WEA (Wireless Emergency Alerts)** — Android's location-based emergency broadcast system
- **DMS** — PHP-based academic disaster management prototype

This project demonstrates that the core concepts of mesh-based disaster communication can be prototyped with zero specialized hardware using standard web technologies.

---

## 📄 License

MIT License — free to use, modify, and distribute.

---

## 👨‍💻 Author

Built as an academic prototype demonstrating infrastructure-free disaster communication concepts.
