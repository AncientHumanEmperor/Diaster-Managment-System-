"""
RescueLink DisasterNet v6
=========================
New: Location-based alert filtering (Haversine), shelter map pick,
     admin-initiated chat, shelter dedup fix
"""
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from datetime import datetime
import sqlite3, hashlib, socket, json, math

app = Flask(__name__)
app.secret_key = "rescuelink-v6-2024"
DB = "rescuelink.db"

# ── Haversine distance (km) ────────────────────────────────────────────────

def haversine(lat1, lon1, lat2, lon2):
    """Returns distance in km between two lat/lon points."""
    R = 6371
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = math.sin(d_lat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def get_db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def ts():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def get_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close(); return ip
    except: return "192.168.1.19"

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sos_alerts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, lat REAL, lon REAL,
            message TEXT, status TEXT DEFAULT 'active',
            emergency_type TEXT DEFAULT 'personal',
            disaster_id INTEGER, timestamp TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reports(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, location TEXT NOT NULL,
            type TEXT NOT NULL, details TEXT NOT NULL,
            severity TEXT DEFAULT 'medium',
            lat REAL, lon REAL, status TEXT DEFAULT 'open',
            emergency_type TEXT DEFAULT 'personal',
            disaster_id INTEGER, timestamp TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT NOT NULL, role TEXT NOT NULL,
            content TEXT NOT NULL,
            thread TEXT NOT NULL DEFAULT 'broadcast',
            read_by_admin INTEGER DEFAULT 0,
            read_by_user INTEGER DEFAULT 0,
            timestamp TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS shelters(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, address TEXT,
            lat REAL NOT NULL, lon REAL NOT NULL,
            capacity INTEGER DEFAULT 100, status TEXT DEFAULT 'open'
        );
        CREATE TABLE IF NOT EXISTS disaster_alerts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL, zone TEXT NOT NULL,
            severity TEXT NOT NULL, instructions TEXT,
            lat REAL, lon REAL,
            radius_km REAL DEFAULT 100,
            status TEXT DEFAULT 'active',
            issued_by TEXT DEFAULT 'admin',
            timestamp TEXT NOT NULL, cleared_at TEXT
        );
        CREATE TABLE IF NOT EXISTS disaster_zones(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, type TEXT NOT NULL,
            color TEXT DEFAULT '#ff3355',
            coordinates TEXT NOT NULL,
            status TEXT DEFAULT 'active',
            disaster_id INTEGER, timestamp TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admins(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL, password TEXT NOT NULL
        );
        """)
        pw = hashlib.sha256("admin123".encode()).hexdigest()
        db.execute("INSERT OR IGNORE INTO admins(username,password) VALUES(?,?)", ("admin", pw))

        # Seed shelters — deduplicated
        shelters = [
            ("Chennai Central Shelter","Park Town",13.0827,80.2707,500),
            ("Anna Nagar Relief Camp","Anna Nagar",13.0843,80.2101,300),
            ("Adyar Community Center","Adyar",13.0067,80.2568,200),
            ("Tambaram Relief Center","Tambaram",12.9249,80.1000,400),
        ]
        for s in shelters:
            # Check if exists before inserting
            exists = db.execute("SELECT id FROM shelters WHERE name=?", (s[0],)).fetchone()
            if not exists:
                db.execute("INSERT INTO shelters(name,address,lat,lon,capacity) VALUES(?,?,?,?,?)", s)

        # Fix duplicates in existing DB
        db.executescript("""
        CREATE TABLE IF NOT EXISTS shelters_clean AS
            SELECT MIN(id) as id, name, address, lat, lon, capacity, status
            FROM shelters GROUP BY name;
        DROP TABLE IF EXISTS shelters_old;
        ALTER TABLE shelters RENAME TO shelters_old;
        CREATE TABLE shelters(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, address TEXT,
            lat REAL NOT NULL, lon REAL NOT NULL,
            capacity INTEGER DEFAULT 100, status TEXT DEFAULT 'open'
        );
        INSERT OR IGNORE INTO shelters(id,name,address,lat,lon,capacity,status)
            SELECT id,name,address,lat,lon,capacity,status FROM shelters_clean;
        DROP TABLE IF EXISTS shelters_clean;
        DROP TABLE IF EXISTS shelters_old;
        """)
        db.commit()

def get_active_disaster():
    with get_db() as db:
        return db.execute(
            "SELECT * FROM disaster_alerts WHERE status='active' ORDER BY id DESC LIMIT 1"
        ).fetchone()

def user_in_alert_radius(alert, user_lat, user_lon):
    """Check if user is within alert radius."""
    if not alert or not user_lat or not user_lon:
        return False
    if not alert["lat"] or not alert["lon"]:
        # No epicenter set — broadcast to everyone
        return True
    dist = haversine(float(user_lat), float(user_lon), float(alert["lat"]), float(alert["lon"]))
    return dist <= float(alert["radius_km"] or 100)

# ── Field routes ───────────────────────────────────────────────────────────

@app.route("/")
def field(): return render_template("field.html")

@app.route("/api/active_alert")
def api_active_alert():
    """Returns alert only if user is within radius."""
    user_lat = request.args.get("lat")
    user_lon = request.args.get("lon")
    alert = get_active_disaster()
    if not alert:
        return jsonify({"active": False})

    # If user provided location, check radius
    if user_lat and user_lon:
        try:
            if not user_in_alert_radius(alert, float(user_lat), float(user_lon)):
                return jsonify({"active": False, "out_of_range": True,
                                "distance_km": round(haversine(float(user_lat), float(user_lon),
                                                               float(alert["lat"]), float(alert["lon"])), 1)
                               })
        except: pass

    with get_db() as db:
        zones = [dict(z) for z in db.execute(
            "SELECT * FROM disaster_zones WHERE disaster_id=? AND status='active'", (alert["id"],)
        ).fetchall()]
    return jsonify({"active": True, "alert": dict(alert), "zones": zones})

@app.route("/api/active_zones")
def api_active_zones():
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute(
            "SELECT * FROM disaster_zones WHERE status='active'"
        ).fetchall()])

@app.route("/api/sos", methods=["POST"])
def send_sos():
    d = request.get_json()
    alert = get_active_disaster()
    # Check if SOS location is within alert radius
    etype = "personal"
    did = None
    if alert and d.get("lat") and d.get("lon"):
        if user_in_alert_radius(alert, d["lat"], d["lon"]):
            etype = "disaster"
            did = alert["id"]
    elif alert and not d.get("lat"):
        # No location — assume disaster context if alert active
        etype = "disaster"
        did = alert["id"] if alert else None

    with get_db() as db:
        db.execute(
            "INSERT INTO sos_alerts(name,lat,lon,message,status,emergency_type,disaster_id,timestamp) VALUES(?,?,?,?,?,?,?,?)",
            (d.get("name","Unknown"), d.get("lat"), d.get("lon"),
             d.get("message","SOS!"), "active", etype, did, ts())
        )
        db.commit()
    return jsonify({"status": "ok", "emergency_type": etype})

@app.route("/api/submit_report", methods=["POST"])
def submit_report():
    d = request.get_json()
    alert = get_active_disaster()
    etype = "personal"
    did = None
    if alert and d.get("lat") and d.get("lon"):
        if user_in_alert_radius(alert, d["lat"], d["lon"]):
            etype = "disaster"
            did = alert["id"]

    with get_db() as db:
        db.execute(
            "INSERT INTO reports(name,location,type,details,severity,lat,lon,status,emergency_type,disaster_id,timestamp) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (d["name"], d["location"], d["type"], d["details"],
             d.get("severity","medium"), d.get("lat"), d.get("lon"),
             "open", etype, did, ts())
        )
        db.commit()
    return jsonify({"status": "ok"})

@app.route("/api/send_message", methods=["POST"])
def send_message():
    d = request.get_json()
    sender = d["sender"]
    role = d.get("role", "field")
    content = d["content"]
    thread = d.get("thread", sender if role == "field" else "broadcast")
    with get_db() as db:
        db.execute(
            "INSERT INTO messages(sender,role,content,thread,read_by_admin,read_by_user,timestamp) VALUES(?,?,?,?,?,?,?)",
            (sender, role, content, thread,
             1 if role == "base" else 0,
             1 if role == "field" else 0,
             ts())
        )
        db.commit()
    return jsonify({"status": "ok"})

@app.route("/api/messages/thread/<string:thread_name>")
def get_thread(thread_name):
    with get_db() as db:
        msgs = db.execute(
            "SELECT * FROM messages WHERE thread=? ORDER BY id ASC", (thread_name,)
        ).fetchall()
        db.execute(
            "UPDATE messages SET read_by_user=1 WHERE thread=? AND role='base'", (thread_name,)
        )
        db.commit()
    return jsonify([dict(m) for m in msgs])

@app.route("/api/messages/broadcast")
def get_broadcast():
    with get_db() as db:
        msgs = db.execute(
            "SELECT * FROM messages WHERE thread='broadcast' ORDER BY id ASC"
        ).fetchall()
    return jsonify([dict(m) for m in msgs])

@app.route("/api/messages/unread_check/<string:uname>")
def unread_check(uname):
    with get_db() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM messages WHERE thread=? AND role='base' AND read_by_user=0",
            (uname,)
        ).fetchone()[0]
        broadcast_count = db.execute(
            "SELECT COUNT(*) FROM messages WHERE thread='broadcast' AND role='base'"
        ).fetchone()[0]
    return jsonify({"unread": count, "broadcast_total": broadcast_count})

@app.route("/api/my_reports")
def api_my_reports():
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute(
            "SELECT * FROM reports ORDER BY id DESC LIMIT 20"
        ).fetchall()])

@app.route("/api/shelters")
def api_shelters():
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute(
            "SELECT * FROM shelters WHERE status='open'"
        ).fetchall()])

# ── Admin routes ───────────────────────────────────────────────────────────

@app.route("/admin/login", methods=["GET","POST"])
def admin_login():
    err = None
    if request.method == "POST":
        pw = hashlib.sha256(request.form["password"].encode()).hexdigest()
        with get_db() as db:
            row = db.execute(
                "SELECT * FROM admins WHERE username=? AND password=?",
                (request.form["username"], pw)
            ).fetchone()
        if row:
            session["admin"] = row["username"]
            return redirect(url_for("admin_dashboard"))
        err = "Invalid credentials"
    return render_template("admin_login.html", error=err)

@app.route("/admin")
def admin_dashboard():
    if not session.get("admin"): return redirect(url_for("admin_login"))
    return render_template("admin.html")

@app.route("/admin/logout")
def admin_logout():
    session.clear(); return redirect(url_for("admin_login"))

@app.route("/api/admin/stats")
def api_stats():
    if not session.get("admin"): return jsonify({}), 401
    active_alert = get_active_disaster()
    with get_db() as db:
        return jsonify({
            "total_reports":   db.execute("SELECT COUNT(*) FROM reports").fetchone()[0],
            "open_reports":    db.execute("SELECT COUNT(*) FROM reports WHERE status='open'").fetchone()[0],
            "high_reports":    db.execute("SELECT COUNT(*) FROM reports WHERE severity='high'").fetchone()[0],
            "active_sos":      db.execute("SELECT COUNT(*) FROM sos_alerts WHERE status='active'").fetchone()[0],
            "total_messages":  db.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
            "disaster_sos":    db.execute("SELECT COUNT(*) FROM sos_alerts WHERE emergency_type='disaster'").fetchone()[0],
            "personal_sos":    db.execute("SELECT COUNT(*) FROM sos_alerts WHERE emergency_type='personal'").fetchone()[0],
            "active_disaster": dict(active_alert) if active_alert else None,
            "active_zones":    db.execute("SELECT COUNT(*) FROM disaster_zones WHERE status='active'").fetchone()[0],
            "unread_messages": db.execute("SELECT COUNT(*) FROM messages WHERE read_by_admin=0 AND role='field'").fetchone()[0],
        })

# ── Admin messaging ────────────────────────────────────────────────────────

@app.route("/api/admin/threads")
def get_threads():
    if not session.get("admin"): return jsonify([]), 401
    with get_db() as db:
        rows = db.execute("""
            SELECT thread,
                MAX(timestamp) as last_time,
                SUM(CASE WHEN read_by_admin=0 AND role='field' THEN 1 ELSE 0 END) as unread,
                (SELECT content FROM messages m2 WHERE m2.thread=m.thread ORDER BY id DESC LIMIT 1) as last_msg
            FROM messages m
            WHERE thread != 'broadcast'
            GROUP BY thread
            ORDER BY last_time DESC
        """).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route("/api/admin/thread/<string:thread_name>")
def admin_get_thread(thread_name):
    if not session.get("admin"): return jsonify([]), 401
    with get_db() as db:
        msgs = db.execute(
            "SELECT * FROM messages WHERE thread=? ORDER BY id ASC", (thread_name,)
        ).fetchall()
        db.execute(
            "UPDATE messages SET read_by_admin=1 WHERE thread=? AND role='field'", (thread_name,)
        )
        db.commit()
    return jsonify([dict(m) for m in msgs])

@app.route("/api/admin/reply", methods=["POST"])
def admin_reply():
    if not session.get("admin"): return jsonify({}), 401
    d = request.get_json()
    with get_db() as db:
        db.execute(
            "INSERT INTO messages(sender,role,content,thread,read_by_admin,read_by_user,timestamp) VALUES(?,?,?,?,?,?,?)",
            ("Base Station", "base", d["content"], d["thread"], 1, 0, ts())
        )
        db.commit()
    return jsonify({"status": "ok"})

@app.route("/api/admin/broadcast_msg", methods=["POST"])
def admin_broadcast_msg():
    if not session.get("admin"): return jsonify({}), 401
    d = request.get_json()
    with get_db() as db:
        db.execute(
            "INSERT INTO messages(sender,role,content,thread,read_by_admin,read_by_user,timestamp) VALUES(?,?,?,?,?,?,?)",
            ("Base Station", "base", d["content"], "broadcast", 1, 0, ts())
        )
        db.commit()
    return jsonify({"status": "ok"})

# ── Disaster management ────────────────────────────────────────────────────

@app.route("/api/admin/disaster/broadcast", methods=["POST"])
def broadcast_disaster():
    if not session.get("admin"): return jsonify({}), 401
    d = request.get_json()
    with get_db() as db:
        db.execute(
            "UPDATE disaster_alerts SET status='cleared', cleared_at=? WHERE status='active'", (ts(),)
        )
        cur = db.execute(
            "INSERT INTO disaster_alerts(type,zone,severity,instructions,lat,lon,radius_km,status,issued_by,timestamp) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (d["type"], d["zone"], d["severity"], d.get("instructions",""),
             d.get("lat"), d.get("lon"), d.get("radius_km", 100),
             "active", "admin", ts())
        )
        alert_id = cur.lastrowid
        db.commit()
    return jsonify({"status": "ok", "alert_id": alert_id})

@app.route("/api/admin/disaster/clear", methods=["POST"])
def clear_disaster():
    if not session.get("admin"): return jsonify({}), 401
    with get_db() as db:
        db.execute(
            "UPDATE disaster_alerts SET status='cleared', cleared_at=? WHERE status='active'", (ts(),)
        )
        db.execute("UPDATE disaster_zones SET status='inactive' WHERE status='active'")
        db.commit()
    return jsonify({"status": "ok"})

@app.route("/api/admin/disaster/history")
def disaster_history():
    if not session.get("admin"): return jsonify([]), 401
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute(
            "SELECT * FROM disaster_alerts ORDER BY id DESC LIMIT 20"
        ).fetchall()])

@app.route("/api/admin/zones", methods=["GET","POST"])
def admin_zones():
    if not session.get("admin"): return jsonify([]), 401
    if request.method == "POST":
        d = request.get_json()
        alert = get_active_disaster()
        did = alert["id"] if alert else None
        with get_db() as db:
            db.execute(
                "INSERT INTO disaster_zones(name,type,color,coordinates,status,disaster_id,timestamp) VALUES(?,?,?,?,?,?,?)",
                (d["name"], d.get("type","Flood"), d.get("color","#ff3355"),
                 json.dumps(d["coordinates"]), "active", did, ts())
            )
            db.commit()
        return jsonify({"status": "ok"})
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute(
            "SELECT * FROM disaster_zones ORDER BY id DESC"
        ).fetchall()])

@app.route("/api/admin/zones/<int:zid>", methods=["DELETE"])
def delete_zone(zid):
    if not session.get("admin"): return jsonify({}), 401
    with get_db() as db:
        db.execute("UPDATE disaster_zones SET status='inactive' WHERE id=?", (zid,))
        db.commit()
    return jsonify({"status": "ok"})

@app.route("/api/admin/sos")
def api_admin_sos():
    if not session.get("admin"): return jsonify([]), 401
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute(
            "SELECT * FROM sos_alerts ORDER BY id DESC"
        ).fetchall()])

@app.route("/api/admin/sos/<int:sid>/resolve", methods=["POST"])
def resolve_sos(sid):
    if not session.get("admin"): return jsonify({}), 401
    with get_db() as db:
        db.execute("UPDATE sos_alerts SET status='resolved' WHERE id=?", (sid,))
        db.commit()
    return jsonify({"status": "ok"})

@app.route("/api/admin/reports")
def api_admin_reports():
    if not session.get("admin"): return jsonify([]), 401
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute(
            "SELECT * FROM reports ORDER BY id DESC"
        ).fetchall()])

@app.route("/api/admin/reports/<int:rid>", methods=["POST"])
def update_report(rid):
    if not session.get("admin"): return jsonify({}), 401
    d = request.get_json()
    with get_db() as db:
        db.execute("UPDATE reports SET status=? WHERE id=?", (d["status"], rid))
        db.commit()
    return jsonify({"status": "ok"})

@app.route("/api/admin/shelters", methods=["GET","POST"])
def api_admin_shelters():
    if not session.get("admin"): return jsonify([]), 401
    if request.method == "POST":
        d = request.get_json()
        with get_db() as db:
            # Check for duplicate name
            exists = db.execute("SELECT id FROM shelters WHERE name=?", (d["name"],)).fetchone()
            if exists:
                return jsonify({"status": "error", "message": "Shelter with this name already exists"})
            db.execute(
                "INSERT INTO shelters(name,address,lat,lon,capacity,status) VALUES(?,?,?,?,?,?)",
                (d["name"], d.get("address",""), d["lat"], d["lon"], d.get("capacity",100), "open")
            )
            db.commit()
        return jsonify({"status": "ok"})
    with get_db() as db:
        return jsonify([dict(r) for r in db.execute("SELECT * FROM shelters").fetchall()])

@app.route("/api/admin/shelters/<int:sid>", methods=["DELETE"])
def delete_shelter(sid):
    if not session.get("admin"): return jsonify({}), 401
    with get_db() as db:
        db.execute("DELETE FROM shelters WHERE id=?", (sid,))
        db.commit()
    return jsonify({"status": "ok"})

if __name__ == "__main__":
    init_db()
    ip = get_ip()
    print(f"\n{'='*52}\n  RescueLink DisasterNet v6\n{'='*52}")
    print(f"\n  Admin  → http://localhost:5000/admin")
    print(f"  Field  → http://{ip}:5000/")
    print(f"\n  For GPS: C:\\ngrok http 5000")
    print(f"  Ctrl+C to stop\n{'='*52}\n")
    app.run(host="0.0.0.0", port=5000, debug=False)
