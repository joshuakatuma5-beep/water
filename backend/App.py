
"""
AquaControl Pro - Backend v2 - READY TO CONNECT TO FRONTEND
Owner: Joshua Katuma | M-PESA: Kelvin Kathuma - Pochi 0792612307

Run:
  pip install -r requirements.txt
  python app.py
  -> http://localhost:5000

Frontend: Settings > Backend URL = http://localhost:5000 > Test Connection
"""
import sqlite3, hashlib, secrets, os
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify, g
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # allows frontend on any domain to call backend
DB = "aquacontrol.db"
OWNER_POCHI = "0792612307"
OWNER_MPESA_NAME = "Kelvin Kathuma"
OWNER_DISPLAY = "Joshua Katuma"

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop("db", None)
    if db: db.close()

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    h = hashlib.sha256((salt + pw).encode()).hexdigest()
    return f"{salt}${h}"

def check_pw(pw, stored):
    try:
        salt, h = stored.split("$")
        return hashlib.sha256((salt + pw).encode()).hexdigest() == h
    except: return False

def init_db():
    db = sqlite3.connect(DB)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT, phone TEXT UNIQUE NOT NULL, email TEXT,
      password_hash TEXT, pin_hash TEXT,
      is_verified INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS tanks(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
      name TEXT, type TEXT DEFAULT 'Plastic', capacity_litres INTEGER DEFAULT 5000,
      height_cm INTEGER DEFAULT 150, location TEXT DEFAULT '',
      low_percent INTEGER DEFAULT 20, current_litres INTEGER DEFAULT 0,
      device_code TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS pumps(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
      name TEXT DEFAULT 'Main Pump', device_id TEXT,
      is_on INTEGER DEFAULT 0, auto_mode INTEGER DEFAULT 0,
      health TEXT DEFAULT 'Good', last_seen TEXT);
    CREATE TABLE IF NOT EXISTS readings(
      id INTEGER PRIMARY KEY AUTOINCREMENT, pump_id INTEGER, tank_id INTEGER,
      water_level_percent REAL, flow_litres_min REAL DEFAULT 0, voltage REAL DEFAULT 0,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS alerts(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, type TEXT, message TEXT,
      is_read INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS payments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, plan TEXT, amount INTEGER,
      mpesa_code TEXT, pochi_number TEXT, mpesa_name TEXT,
      status TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS tokens(token TEXT PRIMARY KEY, user_id INTEGER, expires_at TEXT);
    """)
    # Demo user: 0712345678 / demo1234 / PIN 1234
    row = db.execute("SELECT id FROM users WHERE phone='0712345678'").fetchone()
    if not row:
        db.execute("INSERT INTO users(name,phone,email,password_hash,pin_hash,is_verified) VALUES(?,?,?,?,?,1)",
                   ("Joshua Katuma","0712345678","joshua@aquacontrol.co.ke", hash_pw("demo1234"), hash_pw("1234")))
        uid = db.execute("SELECT id FROM users WHERE phone='0712345678'").fetchone()[0]
        db.execute("INSERT INTO tanks(user_id,name,type,capacity_litres,height_cm,location,low_percent,current_litres,device_code) VALUES(?,?,?,?,?,?,?,?,?)",
                   (uid,"Main Tank","Plastic",5000,150,"Thika Plot 12",20,3200,"AQUA-001"))
        db.execute("INSERT INTO pumps(user_id,name,device_id) VALUES(?,?,?)", (uid,"Main Pump","AQUA-001"))
        db.commit()
        print("Demo user created: 0712345678 / demo1234 / PIN 1234")
    db.close()

def auth_required(f):
    @wraps(f)
    def w(*a, **kw):
        token = request.headers.get("Authorization","").replace("Bearer ","")
        if not token: return jsonify({"error":"Login required"}), 401
        db = get_db()
        r = db.execute("SELECT * FROM tokens WHERE token=?", (token,)).fetchone()
        if not r or r["expires_at"] < datetime.now().isoformat():
            return jsonify({"error":"Session expired"}), 401
        g.user_id = r["user_id"]
        return f(*a, **kw)
    return w

def make_token(uid):
    db = get_db(); t = secrets.token_hex(24)
    exp = (datetime.now()+timedelta(hours=24)).isoformat()
    db.execute("INSERT INTO tokens VALUES(?,?,?)", (t,uid,exp)); db.commit()
    return t

# ---------- HOME / HEALTH ----------
@app.route("/", methods=["GET"])
def home():
    return jsonify({"app":"AquaControl Pro Backend","status":"running","owner_display":OWNER_DISPLAY,"mpesa_name":OWNER_MPESA_NAME,"pochi":OWNER_POCHI})

# ---------- AUTH ----------
@app.route("/api/auth/register", methods=["POST"])
def register():
    d = request.json or {}
    name, phone, email = d.get("name","User").strip(), d.get("phone","").strip(), d.get("email","")
    password, pin = d.get("password","") or d.get("pin",""), d.get("pin","1234")
    # Frontend sends password + pin separately. If only pin sent, use it as password too.
    if len(phone) < 10: return jsonify({"error":"Phone must be 10 digits, e.g. 0712345678"}), 400
    if len(password) < 4: return jsonify({"error":"Password / PIN must be 4+ characters"}), 400
    db = get_db()
    try:
        db.execute("INSERT INTO users(name,phone,email,password_hash,pin_hash) VALUES(?,?,?,?,?)",
                   (name, phone, email, hash_pw(password), hash_pw(str(pin))))
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error":"This phone already has an account. Try Login."}), 400
    u = db.execute("SELECT id FROM users WHERE phone=?", (phone,)).fetchone()
    # Auto-create default pump for new user
    db.execute("INSERT INTO pumps(user_id,name,device_id) VALUES(?,?,?)", (u["id"],"Main Pump", f"AQUA-{u['id']:03d}"))
    db.commit()
    return jsonify({"message":"Account created and stored in backend. Now login.","user_id":u["id"],"token": make_token(u["id"])}), 201

@app.route("/api/auth/login", methods=["POST"])
def login():
    d = request.json or {}
    phone = d.get("phone","").strip()
    pw = d.get("password","") or d.get("pin","") or d.get("code","")
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
    if not u: return jsonify({"error":"No account with this phone. Create account first."}), 401
    # Accept password OR pin (frontend has both login modes)
    if not (check_pw(pw, u["password_hash"] or "") or check_pw(pw, u["pin_hash"] or "")):
        return jsonify({"error":"Wrong password / PIN"}), 401
    return jsonify({"token": make_token(u["id"]), "name": u["name"], "phone": u["phone"], "user_id": u["id"]})

@app.route("/api/auth/forgot", methods=["POST"])
def forgot():
    d = request.json or {}
    # Demo: code 123456 - in production send real SMS via Africa's Talking
    if d.get("code") != "123456":
        return jsonify({"message":"SMS code sent (demo code 123456)","demo_code":"123456"})
    phone, new_pw = d.get("phone",""), d.get("new_password","") or d.get("new_pin","")
    db = get_db()
    db.execute("UPDATE users SET password_hash=?, pin_hash=? WHERE phone=?", (hash_pw(new_pw), hash_pw(new_pw), phone))
    db.commit()
    return jsonify({"message":"Password / PIN changed. Login now."})

# ---------- DASHBOARD ----------
@app.route("/api/dashboard", methods=["GET"])
@auth_required
def dashboard():
    db = get_db(); uid = g.user_id
    tanks = [dict(r) for r in db.execute("SELECT * FROM tanks WHERE user_id=?", (uid,))]
    for t in tanks:
        t["level_percent"] = round(t["current_litres"]/max(t["capacity_litres"],1)*100,1)
    pumps = [dict(r) for r in db.execute("SELECT * FROM pumps WHERE user_id=?", (uid,))]
    alerts = [dict(r) for r in db.execute("SELECT * FROM alerts WHERE user_id=? ORDER BY created_at DESC LIMIT 10", (uid,))]
    payments = [dict(r) for r in db.execute("SELECT * FROM payments WHERE user_id=? ORDER BY created_at DESC LIMIT 5", (uid,))]
    user = db.execute("SELECT id,name,phone,email FROM users WHERE id=?", (uid,)).fetchone()
    return jsonify({"user":dict(user),"tanks":tanks,"pumps":pumps,"alerts":alerts,"payments":payments,
                    "owner":{"display":OWNER_DISPLAY,"mpesa_name":OWNER_MPESA_NAME,"pochi":OWNER_POCHI}})

# ---------- TANKS ----------
@app.route("/api/tanks", methods=["GET"])
@auth_required
def list_tanks():
    db=get_db(); rows=db.execute("SELECT * FROM tanks WHERE user_id=?", (g.user_id,))
    out=[]
    for r in rows:
        d=dict(r); d["level_percent"]=round(d["current_litres"]/max(d["capacity_litres"],1)*100,1); out.append(d)
    return jsonify(out)

@app.route("/api/tanks", methods=["POST"])
@auth_required
def add_tank():
    d=request.json or {}
    if not d.get("name"): return jsonify({"error":"Tank name required"}),400
    db=get_db()
    cur=db.execute("INSERT INTO tanks(user_id,name,type,capacity_litres,height_cm,location,low_percent,current_litres,device_code) VALUES(?,?,?,?,?,?,?,?,?)",
        (g.user_id, d.get("name"), d.get("type","Plastic"), int(d.get("capacity_litres",5000) or 5000),
         int(d.get("height_cm",150) or 150), d.get("location",""), int(d.get("low_percent",20) or 20),
         int(d.get("current_litres",0) or 0), d.get("device_code","") or d.get("device_id","")))
    db.commit()
    t=db.execute("SELECT * FROM tanks WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(t)), 201

@app.route("/api/tanks/<int:tid>", methods=["PUT","PATCH"])
@auth_required
def update_tank(tid):
    d=request.json or {}; db=get_db()
    t=db.execute("SELECT * FROM tanks WHERE id=? AND user_id=?", (tid,g.user_id)).fetchone()
    if not t: return jsonify({"error":"Tank not found"}),404
    db.execute("UPDATE tanks SET name=?, type=?, capacity_litres=?, height_cm=?, location=?, low_percent=?, device_code=? WHERE id=?",
        (d.get("name",t["name"]), d.get("type",t["type"]), int(d.get("capacity_litres",t["capacity_litres"])),
         int(d.get("height_cm",t["height_cm"])), d.get("location",t["location"]),
         int(d.get("low_percent",t["low_percent"])), d.get("device_code",t["device_code"]), tid))
    db.commit(); return jsonify({"message":"Tank updated"})

@app.route("/api/tanks/<int:tid>", methods=["DELETE"])
@auth_required
def delete_tank(tid):
    db=get_db(); db.execute("DELETE FROM tanks WHERE id=? AND user_id=?", (tid,g.user_id)); db.commit()
    return jsonify({"message":"Tank deleted"})

# ---------- PUMPS ----------
@app.route("/api/pumps/<int:pid>/toggle", methods=["POST"])
@auth_required
def toggle_pump(pid):
    db=get_db(); p=db.execute("SELECT * FROM pumps WHERE id=? AND user_id=?", (pid,g.user_id)).fetchone()
    if not p: return jsonify({"error":"Pump not found"}),404
    ns = 0 if p["is_on"] else 1
    db.execute("UPDATE pumps SET is_on=? WHERE id=?", (ns,pid)); db.commit()
    print(f">>> PUMP {p['device_id']} -> {'ON' if ns else 'OFF'}")
    return jsonify({"pump_id":pid,"is_on":bool(ns),"message":"Pump turned ON" if ns else "Pump turned OFF"})

@app.route("/api/pumps/<int:pid>/auto", methods=["POST"])
@auth_required
def auto_pump(pid):
    db=get_db(); auto=(request.json or {}).get("auto",True)
    db.execute("UPDATE pumps SET auto_mode=? WHERE id=? AND user_id=?", (1 if auto else 0,pid,g.user_id)); db.commit()
    return jsonify({"pump_id":pid,"auto_mode":bool(auto)})

# ---------- PAYMENTS - POCHI ----------
@app.route("/api/payments/confirm", methods=["POST"])
@auth_required
def confirm_payment():
    d=request.json or {}
    code=(d.get("mpesa_code") or d.get("code") or "").strip()
    if len(code) < 5: return jsonify({"error":"Enter valid M-PESA code, e.g. QK123ABCDEF"}),400
    db=get_db()
    cur=db.execute("INSERT INTO payments(user_id,plan,amount,mpesa_code,pochi_number,mpesa_name,status) VALUES(?,?,?,?,?,?,?)",
        (g.user_id, d.get("plan","Pro"), int(d.get("amount",299) or 299), code, OWNER_POCHI, OWNER_MPESA_NAME, "pending"))
    db.commit()
    # In production: verify code via Safaricom Daraja / M-PESA statement. For Pochi, owner approves in My Business.
    return jsonify({"message":"Payment received. Waiting for owner confirmation. Pro will activate after approval.",
                    "payment_id":cur.lastrowid,"paid_to":OWNER_MPESA_NAME,"pochi":OWNER_POCHI,
                    "receipt_no":f"AQUA-{cur.lastrowid:05d}","status":"pending"}), 201

@app.route("/api/payments/approve/<int:pid>", methods=["POST"])
@auth_required
def approve_payment(pid):
    db=get_db(); db.execute("UPDATE payments SET status='confirmed' WHERE id=?", (pid,)); db.commit()
    return jsonify({"message":"Payment approved. Pro activated."})

# ---------- HARDWARE ESP32 ----------
@app.route("/api/device/heartbeat", methods=["POST"])
def heartbeat():
    d=request.json or {}
    db=get_db()
    p=db.execute("SELECT * FROM pumps WHERE device_id=?", (d.get("device_id"),)).fetchone()
    if not p: return jsonify({"error":"Unknown device. Check Device Code in app."}),404
    level=float(d.get("level_percent",0))
    db.execute("UPDATE pumps SET last_seen=?, health=? WHERE id=?", (datetime.now().isoformat(), "Good" if float(d.get("voltage",230))>180 else "Low Voltage", p["id"]))
    tank=db.execute("SELECT * FROM tanks WHERE user_id=? ORDER BY id LIMIT 1", (p["user_id"],)).fetchone()
    if tank:
        litres=int(tank["capacity_litres"]*level/100)
        db.execute("UPDATE tanks SET current_litres=? WHERE id=?", (litres,tank["id"]))
        db.execute("INSERT INTO readings(pump_id,tank_id,water_level_percent,flow_litres_min,voltage) VALUES(?,?,?,?,?)",
                   (p["id"],tank["id"],level,d.get("flow",0),d.get("voltage",0)))
        if level < tank["low_percent"]:
            db.execute("INSERT INTO alerts(user_id,type,message) VALUES(?,?,?)", (p["user_id"],"LOW_TANK",f"Tank low: {level}%"))
        if level >= 98 and p["is_on"]:
            db.execute("UPDATE pumps SET is_on=0 WHERE id=?", (p["id"],))
            db.execute("INSERT INTO alerts(user_id,type,message) VALUES(?,?,?)", (p["user_id"],"TANK_FULL","Tank full - pump auto-stopped"))
    db.commit()
    p2=db.execute("SELECT is_on FROM pumps WHERE id=?", (p["id"],)).fetchone()
    return jsonify({"command":"ON" if p2["is_on"] else "OFF","level_percent":level})

if __name__=="__main__":
    init_db()
    print("="*60)
    print("AquaControl Backend v2 running at http://localhost:5000")
    print("Demo: 0712345678 / demo1234 / PIN 1234")
    print("Pochi: 0792612307 - Kelvin Kathuma | Owner: Joshua Katuma")
    print("="*60)
    app.run(host="0.0.0.0", port=5000, debug=True)
