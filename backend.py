g"""
SmartPark Backend — Flask REST API + SQLite Storage
Run: python backend.py
API runs at http://localhost:5000
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3, json, os
from datetime import datetime
from collections import deque

app = Flask(__name__)
CORS(app)

DB_PATH = "parking.db"

# ══════════════════════════════════════════════
#  DATABASE SETUP
# ══════════════════════════════════════════════

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS slots (
            slot_id     TEXT PRIMARY KEY,
            level       TEXT NOT NULL,
            label       TEXT NOT NULL,
            slot_type   TEXT NOT NULL,
            row_idx     INTEGER,
            col_idx     INTEGER,
            is_occupied INTEGER DEFAULT 0
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS vehicles (
            plate       TEXT PRIMARY KEY,
            level       TEXT NOT NULL,
            slot_id     TEXT NOT NULL,
            slot_label  TEXT NOT NULL,
            vehicle_type TEXT NOT NULL,
            entry_level TEXT NOT NULL,
            entry_time  TEXT NOT NULL,
            path_json   TEXT,
            steps_json  TEXT,
            distance_m  INTEGER,
            est_time    TEXT,
            turns       INTEGER,
            FOREIGN KEY (slot_id) REFERENCES slots(slot_id)
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS parking_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            plate       TEXT,
            action      TEXT,
            slot_id     TEXT,
            level       TEXT,
            timestamp   TEXT
        )
    """)

    conn.commit()

    # Seed slots if empty
    c.execute("SELECT COUNT(*) FROM slots")
    if c.fetchone()[0] == 0:
        _seed_slots(c)
        conn.commit()

    conn.close()
    print("[DB] Database initialised at", DB_PATH)

def _seed_slots(cursor):
    """Seed all slots matching exact positions in the floor plan images."""
    # ── BASEMENT 1 (12 cols × 10 rows) ──
    # Image 2: Entry top-right, Exit next to it
    # Top row: slot(sedan) col0, SUVx5 cols2-6, Reserved x3 cols7-9
    # Left col: slots rows 3,4,5,6,7
    # Inner upper block: 6 slots × 2 rows (rows 2-3, cols 2-7)
    # Inner lower block: 6 slots × 2 rows (rows 6-7, cols 2-7)
    # Bottom row: sedan+slots (row 9, cols 1-9)
    b1_slots = [
        # Top row
        ("B1-SED0","B1","SED-0","sedan",0,0),
        ("B1-SUV1","B1","SUV-1","SUV",0,2), ("B1-SUV2","B1","SUV-2","SUV",0,3),
        ("B1-SUV3","B1","SUV-3","SUV",0,4), ("B1-SUV4","B1","SUV-4","SUV",0,5),
        ("B1-SUV5","B1","SUV-5","SUV",0,6),
        ("B1-R1","B1","Res-1","reserved",0,7), ("B1-R2","B1","Res-2","reserved",0,8),
        ("B1-R3","B1","Res-3","reserved",0,9),
        # Left column slots (col 0, rows 3-7)
        ("B1-L1","B1","L-01","sedan",3,0), ("B1-L2","B1","L-02","sedan",4,0),
        ("B1-L3","B1","L-03","sedan",5,0), ("B1-L4","B1","L-04","sedan",6,0),
        ("B1-L5","B1","L-05","sedan",7,0),
        # Inner upper block A (row 2, cols 2-7)
        ("B1-A1","B1","A-01","sedan",2,2),("B1-A2","B1","A-02","sedan",2,3),
        ("B1-A3","B1","A-03","sedan",2,4),("B1-A4","B1","A-04","sedan",2,5),
        ("B1-A5","B1","A-05","sedan",2,6),("B1-A6","B1","A-06","sedan",2,7),
        # Inner upper block B (row 3, cols 2-7)
        ("B1-B1","B1","B-01","sedan",3,2),("B1-B2","B1","B-02","sedan",3,3),
        ("B1-B3","B1","B-03","sedan",3,4),("B1-B4","B1","B-04","sedan",3,5),
        ("B1-B5","B1","B-05","sedan",3,6),("B1-B6","B1","B-06","sedan",3,7),
        # Inner lower block C (row 6, cols 2-7)
        ("B1-C1","B1","C-01","sedan",6,2),("B1-C2","B1","C-02","sedan",6,3),
        ("B1-C3","B1","C-03","sedan",6,4),("B1-C4","B1","C-04","sedan",6,5),
        ("B1-C5","B1","C-05","sedan",6,6),("B1-C6","B1","C-06","sedan",6,7),
        # Inner lower block D (row 7, cols 2-7)
        ("B1-D1","B1","D-01","sedan",7,2),("B1-D2","B1","D-02","sedan",7,3),
        ("B1-D3","B1","D-03","sedan",7,4),("B1-D4","B1","D-04","sedan",7,5),
        ("B1-D5","B1","D-05","sedan",7,6),("B1-D6","B1","D-06","sedan",7,7),
        # Bottom row (row 9)
        ("B1-BOT1","B1","BOT-1","sedan",9,1),("B1-BOT2","B1","BOT-2","sedan",9,2),
        ("B1-BOT3","B1","BOT-3","sedan",9,3),("B1-BOT4","B1","BOT-4","sedan",9,4),
        ("B1-BOT5","B1","BOT-5","sedan",9,5),("B1-BOT6","B1","BOT-6","sedan",9,6),
        ("B1-BOT7","B1","BOT-7","sedan",9,7),
        ("B1-BOT8","B1","BOT-8","sedan",9,8),("B1-BOT9","B1","BOT-9","sedan",9,9),
    ]

    # ── BASEMENT 2 (12 cols × 10 rows) ──
    # Image 1: Perimeter slots outside inner road box
    # Left: LIFT row3, EV rows 2+5, Reserved rows 7+8
    # Right col11: sedan slots rows 2,4,6,8
    # Inner upper block: SLOT+SLOT left, ramp_struct middle, SLOT+SLOT right (rows 2-3)
    # Inner lower block: same pattern rows 5-6
    b2_slots = [
        # Top perimeter (row 0)
        ("B2-T1","B2","T-01","sedan",0,0), ("B2-T2","B2","T-02","sedan",0,2),
        ("B2-T3","B2","SUV-T1","SUV",0,4),("B2-T4","B2","SUV-T2","SUV",0,5),
        ("B2-T5","B2","T-05","sedan",0,9),("B2-T6","B2","T-06","sedan",0,11),
        # Left perimeter
        ("B2-EV1","B2","EV-1","EV",2,0),
        ("B2-EV2","B2","EV-2","EV",5,0),
        ("B2-RES1","B2","RES-1","reserved",7,0),
        ("B2-RES2","B2","RES-2","reserved",8,0),
        # Right perimeter (col 11)
        ("B2-R1","B2","R-01","sedan",2,11),("B2-R2","B2","R-02","sedan",4,11),
        ("B2-R3","B2","R-03","sedan",6,11),("B2-R4","B2","R-04","sedan",8,11),
        # Inner upper block (rows 2-3)
        ("B2-UA1","B2","UA-1","sedan",2,3),("B2-UA2","B2","UA-2","sedan",3,3),
        ("B2-UB1","B2","UB-1","sedan",2,6),("B2-UB2","B2","UB-2","sedan",2,7),
        ("B2-UB3","B2","UB-3","sedan",3,6),("B2-UB4","B2","UB-4","sedan",3,7),
        # Inner lower block (rows 5-6)
        ("B2-LA1","B2","LA-1","sedan",5,3),("B2-LA2","B2","LA-2","sedan",6,3),
        ("B2-LB1","B2","LB-1","sedan",5,6),("B2-LB2","B2","LB-2","sedan",5,7),
        ("B2-LB3","B2","LB-3","sedan",6,6),("B2-LB4","B2","LB-4","sedan",6,7),
        # Bottom perimeter (row 9+)
        ("B2-BOT1","B2","BOT-1","reserved",9,0),
        ("B2-BOT2","B2","BOT-2","sedan",9,2),
        ("B2-SUV1","B2","SUV-1","SUV",9,3),("B2-SUV2","B2","SUV-2","SUV",9,4),
        ("B2-SUV3","B2","SUV-3","SUV",9,5),("B2-SUV4","B2","SUV-4","SUV",9,6),
        ("B2-BOT3","B2","BOT-3","sedan",9,9),("B2-BOT4","B2","BOT-4","sedan",9,11),
    ]

    all_slots = b1_slots + b2_slots
    cursor.executemany(
        "INSERT OR IGNORE INTO slots VALUES (?,?,?,?,?,?,0)", all_slots
    )
    print(f"[DB] Seeded {len(all_slots)} slots")

# ══════════════════════════════════════════════
#  PATH FINDING  (BFS)
# ══════════════════════════════════════════════

ROWS, COLS = 10, 12

# ── B1 Road Network (matches Image 2) ──
# Entry: top-right col 11, row 0 → drops down right side to row 1
# Top road: row 1, cols 1-11
# Left vertical spine: col 1, rows 1-8
# Right vertical spine: col 10, rows 1-8
# Middle road: row 5, cols 1-10
# Bottom road: row 8, cols 1-10
# DOWN PATH TO EXIT (ramp to B2): right side col 8-9, rows 2-3
# ENTRY FROM B2 (ramp up from B2): right side col 8, rows 5-7
B1_ROADS = set(
    [(r,11) for r in range(0,2)] +       # entry drop col11 rows 0-1
    [(1,c)  for c in range(1,12)] +       # top road row1 (full width)
    [(r,1)  for r in range(1,9)] +        # left spine col1 rows 1-8
    [(r,8)  for r in range(1,9)] +        # right inner spine col8 rows 1-8
    [(r,10) for r in range(1,9)] +        # right outer spine col10 rows 1-8
    [(4,c)  for c in range(1,11)] +       # middle road row4 (between blocks)
    [(6,c)  for c in range(1,9)] +        # lower block aisle row6
    [(8,c)  for c in range(1,11)] +       # bottom road row8
    [(2,9),(2,10),(3,9),(3,10)] +         # DOWN ramp area top-right
    [(6,9),(6,10),(7,9),(7,10)]           # ENTRY ramp lower-right
)

# ── B2 Road Network (matches Image 1) ──
# Entry from B1: right side col 10 row 6 (ramp down from B1)
# Exit to B1: right side col 10 row 2 (ramp up to B1)
# Inner box roads: row1, row4, row7, row9 (horizontal); col2, col10 (vertical)
B2_ROADS = set(
    [(1,c)  for c in range(2,11)] +       # top inner road
    [(r,2)  for r in range(1,10)] +       # left inner vertical
    [(r,10) for r in range(1,10)] +       # right inner vertical
    [(4,c)  for c in range(2,11)] +       # middle road 1
    [(7,c)  for c in range(2,11)] +       # middle road 2
    [(9,c)  for c in range(2,11)] +       # bottom inner road
    [(2,10),(3,10)] +                      # exit ramp right col
    [(5,10),(6,10)]                        # entry ramp right col
)

ENTRY_POS = { "B1": (0, 11), "B2": (6, 10) }   # B1: ENTRY gate top-right; B2: entry ramp from B1

def bfs_path(level, start_r, start_c, end_r, end_c):
    roads = B1_ROADS if level == "B1" else B2_ROADS

    def passable(r, c):
        if r < 0 or r >= ROWS or c < 0 or c >= COLS:
            return False
        return (r, c) in roads or (r == start_r and c == start_c) or (r == end_r and c == end_c)

    visited = [[False]*COLS for _ in range(ROWS)]
    prev = [[None]*COLS for _ in range(ROWS)]
    queue = deque([(start_r, start_c)])
    visited[start_r][start_c] = True

    while queue:
        r, c = queue.popleft()
        if r == end_r and c == end_c:
            break
        for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
            nr, nc = r+dr, c+dc
            if 0 <= nr < ROWS and 0 <= nc < COLS and not visited[nr][nc] and passable(nr, nc):
                visited[nr][nc] = True
                prev[nr][nc] = (r, c)
                queue.append((nr, nc))

    if not visited[end_r][end_c]:
        return []

    path = []
    cur = (end_r, end_c)
    while cur:
        path.append(list(cur))
        r, c = cur
        cur = prev[r][c]
    path.reverse()
    return path

def path_to_steps(path):
    """Convert BFS path into human-readable turn-by-turn directions."""
    if not path:
        return []

    steps = [{"icon": "🚗", "text": "Enter through the parking entry gate"}]
    if len(path) < 2:
        steps.append({"icon": "🅿️", "text": "Park at your allocated slot"})
        return steps

    prev_dir = None
    for i in range(1, len(path)):
        dr = path[i][0] - path[i-1][0]
        dc = path[i][1] - path[i-1][1]
        d = (dr, dc)

        # Map direction to readable instruction
        dir_map = {
            ( 0, 1): ("➡️",  "Go STRAIGHT (drive right along road"),
            ( 0,-1): ("⬅️",  "Go STRAIGHT (drive left along road"),
            ( 1, 0): ("⬇️",  "Turn and go DOWN the ramp / vertical lane"),
            (-1, 0): ("⬆️",  "Go UP the ramp / vertical lane"),
        }

        if d != prev_dir and d in dir_map:
            icon, text = dir_map[d]
            # Special labels for known cells
            r, c = path[i]
            if c == 9 and dr == 1:
                text = "⬇️ Drive DOWN from entry gate"
            elif c == 1 and dr != 0:
                text = ("⬇️ Take LEFT ramp DOWN to lower road" if dr==1
                        else "⬆️ Take LEFT ramp UP to upper road")
            elif c == 0 and (r,c) == (3,0):
                text = "⬇️ Follow ramp to Basement 2"
            elif dr == 0 and dc == 1:
                text = "➡️ Drive RIGHT along road lane"
            elif dr == 0 and dc == -1:
                text = "⬅️ Drive LEFT along road lane"

            steps.append({"icon": icon, "text": text})
            prev_dir = d

    # Final step — park
    steps.append({"icon": "🅿️", "text": "Park at your allocated slot on the LEFT/RIGHT side"})
    return steps

def smart_route(level, entry_r, entry_c, candidates):
    """
    SMART-ROUTE Algorithm — Multi-target BFS.
    Finds the nearest reachable compatible slot in a single BFS pass.
    Instead of: pick slot first → find path (2 steps, may not be truly nearest)
    SMART-ROUTE: expand BFS frontier until ANY candidate is hit (1 pass, truly nearest).

    Args:
        level: "B1" or "B2"
        entry_r, entry_c: starting position
        candidates: list of dicts with row_idx, col_idx, slot_id, slot_type, label

    Returns:
        (best_slot_dict, path_list) or (None, [])
    """
    roads = B1_ROADS if level == "B1" else B2_ROADS
    target_map = {(s["row_idx"], s["col_idx"]): s for s in candidates}

    visited = set()
    prev    = {}
    queue   = deque([(entry_r, entry_c)])
    visited.add((entry_r, entry_c))

    while queue:
        r, c = queue.popleft()

        if (r, c) in target_map:
            # Nearest compatible slot found — reconstruct path
            path = []
            cur  = (r, c)
            while cur in prev:
                path.append(list(cur))
                cur = prev[cur]
            path.append([entry_r, entry_c])
            path.reverse()
            return target_map[(r, c)], path

        for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
            nr, nc = r+dr, c+dc
            if 0 <= nr < ROWS and 0 <= nc < COLS and (nr,nc) not in visited:
                if (nr,nc) in roads or (nr,nc) in target_map:
                    visited.add((nr, nc))
                    prev[(nr, nc)] = (r, c)
                    queue.append((nr, nc))

    return None, []  # no reachable slot found


# ══════════════════════════════════════════════
#  API ROUTES
# ══════════════════════════════════════════════

@app.route("/api/slots", methods=["GET"])
def get_slots():
    """Return all slots with occupancy info."""
    conn = get_db()
    rows = conn.execute("SELECT * FROM slots").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route("/api/vehicles", methods=["GET"])
def get_vehicles():
    """Return all currently parked vehicles."""
    conn = get_db()
    rows = conn.execute("""
        SELECT v.*, s.row_idx, s.col_idx
        FROM vehicles v JOIN slots s ON v.slot_id = s.slot_id
        ORDER BY v.entry_time DESC
    """).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["path"]  = json.loads(d.pop("path_json",  "[]") or "[]")
        d["steps"] = json.loads(d.pop("steps_json", "[]") or "[]")
        result.append(d)
    return jsonify(result)

@app.route("/api/entry", methods=["POST"])
def vehicle_entry():
    """Allocate a slot and store vehicle using SMART-ROUTE algorithm."""
    data = request.json
    plate        = data.get("plate","").upper().strip()
    vehicle_type = data.get("vehicle_type","sedan")
    entry_level  = data.get("entry_level","B1")

    if not plate or len(plate) < 4:
        return jsonify({"error": "Invalid plate number"}), 400

    conn = get_db()

    # Check duplicate
    existing = conn.execute("SELECT * FROM vehicles WHERE plate=?", (plate,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": f"{plate} is already parked at slot {existing['slot_label']}"}), 409

    # ── SMART-ROUTE: build candidate list with type-preference fallback ──
    slot = None
    path = []
    algo_used = "SMART-ROUTE"

    for lvl in [entry_level, "B2" if entry_level=="B1" else "B1"]:
        ep = ENTRY_POS[lvl]

        # Phase 1: type-matched candidates on this level
        rows = conn.execute("""
            SELECT * FROM slots
            WHERE level=? AND slot_type=? AND is_occupied=0
        """, (lvl, vehicle_type)).fetchall()
        candidates = [dict(r) for r in rows]

        # Phase 1b: fallback — any free slot on this level
        if not candidates:
            rows = conn.execute("""
                SELECT * FROM slots WHERE level=? AND is_occupied=0
            """, (lvl,)).fetchall()
            candidates = [dict(r) for r in rows]
            if candidates:
                algo_used = "SMART-ROUTE (type-fallback)"

        if candidates:
            # Phase 2: Multi-target BFS — finds nearest in one pass
            best, path = smart_route(lvl, ep[0], ep[1], candidates)
            if best:
                slot = best
                break

    if not slot:
        conn.close()
        return jsonify({"error": "Parking full! No slots available."}), 409
    steps = path_to_steps(path)
    turns = count_turns(path)
    dist  = len(path) * 4          # ~4 m per grid cell
    est   = f"{max(1, dist//20)} min"

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn.execute("UPDATE slots SET is_occupied=1 WHERE slot_id=?", (slot["slot_id"],))
    conn.execute("""
        INSERT INTO vehicles VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        plate, slot["level"], slot["slot_id"], slot["label"],
        vehicle_type, entry_level, now,
        json.dumps(path), json.dumps(steps),
        dist, est, turns
    ))
    conn.execute("INSERT INTO parking_log (plate,action,slot_id,level,timestamp) VALUES (?,?,?,?,?)",
                 (plate,"ENTRY",slot["slot_id"],slot["level"],now))
    conn.commit()
    conn.close()

    return jsonify({
        "plate":       plate,
        "level":       slot["level"],
        "slot_id":     slot["slot_id"],
        "slot_label":  slot["label"],
        "vehicle_type":vehicle_type,
        "entry_time":  now,
        "path":        path,
        "steps":       steps,
        "distance_m":  dist,
        "est_time":    est,
        "turns":       turns
    }), 201

@app.route("/api/exit/<plate>", methods=["DELETE"])
def vehicle_exit(plate):
    """Remove vehicle, free slot, and return receipt data."""
    plate = plate.upper()
    conn = get_db()
    v = conn.execute("SELECT * FROM vehicles WHERE plate=?", (plate,)).fetchone()
    if not v:
        conn.close()
        return jsonify({"error": f"{plate} not found"}), 404

    v = dict(v)
    exit_time = datetime.now()
    entry_time = datetime.strptime(v["entry_time"], "%Y-%m-%d %H:%M:%S")
    duration_secs = int((exit_time - entry_time).total_seconds())
    duration_hrs  = duration_secs / 3600.0

    # ── Pricing logic ──
    RATES = { "sedan": 30, "SUV": 50, "EV": 20, "reserved": 60 }   # ₹ per hour
    MIN_CHARGE = { "sedan": 20, "SUV": 30, "EV": 15, "reserved": 40 }
    rate   = RATES.get(v["vehicle_type"], 30)
    min_ch = MIN_CHARGE.get(v["vehicle_type"], 20)

    # First 30 min free, then per-hour billing (rounded up to nearest 30 min)
    if duration_secs <= 1800:          # ≤ 30 min
        amount = 0
        billing_note = "First 30 minutes free"
    else:
        billable_secs = duration_secs - 1800
        billable_slots = -(-billable_secs // 1800)   # ceiling division → 30-min slots
        amount = max(min_ch, int(billable_slots * rate / 2))
        billing_note = f"₹{rate}/hr after free 30 min"

    # Convenience fee + GST
    convenience = 5
    gst_rate = 0.18
    subtotal = amount + convenience
    gst      = round(subtotal * gst_rate)
    total    = subtotal + gst

    exit_ts = exit_time.strftime("%Y-%m-%d %H:%M:%S")
    receipt_id = f"SP{exit_time.strftime('%Y%m%d%H%M%S')}{plate[-4:]}"

    conn.execute("UPDATE slots SET is_occupied=0 WHERE slot_id=?", (v["slot_id"],))
    conn.execute("DELETE FROM vehicles WHERE plate=?", (plate,))
    conn.execute("INSERT INTO parking_log (plate,action,slot_id,level,timestamp) VALUES (?,?,?,?,?)",
                 (plate, "EXIT", v["slot_id"], v["level"], exit_ts))
    conn.commit()
    conn.close()

    # Duration display
    hrs  = duration_secs // 3600
    mins = (duration_secs % 3600) // 60
    secs = duration_secs % 60
    dur_str = f"{hrs}h {mins}m {secs}s" if hrs else f"{mins}m {secs}s"

    return jsonify({
        "receipt_id":    receipt_id,
        "plate":         plate,
        "level":         v["level"],
        "slot_label":    v["slot_label"],
        "vehicle_type":  v["vehicle_type"],
        "entry_time":    v["entry_time"],
        "exit_time":     exit_ts,
        "duration":      dur_str,
        "duration_secs": duration_secs,
        "distance_m":    v["distance_m"],
        "parking_charge":amount,
        "convenience_fee": convenience,
        "gst":           gst,
        "total":         total,
        "billing_note":  billing_note,
        "rate_per_hr":   rate,
        "slot_freed":    v["slot_label"]
    }), 200

@app.route("/api/receipt/<plate>", methods=["GET"])
def get_receipt_preview(plate):
    """Preview receipt for a currently parked vehicle (without checking out)."""
    plate = plate.upper()
    conn = get_db()
    v = conn.execute("SELECT * FROM vehicles WHERE plate=?", (plate,)).fetchone()
    conn.close()
    if not v:
        return jsonify({"error": f"{plate} not found or already exited"}), 404

    v = dict(v)
    now = datetime.now()
    entry_time = datetime.strptime(v["entry_time"], "%Y-%m-%d %H:%M:%S")
    duration_secs = int((now - entry_time).total_seconds())

    RATES = { "sedan": 30, "SUV": 50, "EV": 20, "reserved": 60 }
    MIN_CHARGE = { "sedan": 20, "SUV": 30, "EV": 15, "reserved": 40 }
    rate   = RATES.get(v["vehicle_type"], 30)
    min_ch = MIN_CHARGE.get(v["vehicle_type"], 20)

    if duration_secs <= 1800:
        amount = 0
        billing_note = "First 30 minutes free"
    else:
        billable_secs = duration_secs - 1800
        billable_slots = -(-billable_secs // 1800)
        amount = max(min_ch, int(billable_slots * rate / 2))
        billing_note = f"₹{rate}/hr after free 30 min"

    convenience = 5
    subtotal = amount + convenience
    gst      = round(subtotal * 0.18)
    total    = subtotal + gst

    hrs  = duration_secs // 3600
    mins = (duration_secs % 3600) // 60
    secs = duration_secs % 60
    dur_str = f"{hrs}h {mins}m {secs}s" if hrs else f"{mins}m {secs}s"

    return jsonify({
        "receipt_id":    f"PREVIEW-{plate}",
        "plate":         plate,
        "level":         v["level"],
        "slot_label":    v["slot_label"],
        "vehicle_type":  v["vehicle_type"],
        "entry_time":    v["entry_time"],
        "exit_time":     now.strftime("%Y-%m-%d %H:%M:%S") + " (estimated)",
        "duration":      dur_str,
        "duration_secs": duration_secs,
        "distance_m":    v["distance_m"],
        "parking_charge":amount,
        "convenience_fee": convenience,
        "gst":           gst,
        "total":         total,
        "billing_note":  billing_note,
        "rate_per_hr":   rate,
        "is_preview":    True
    }), 200


@app.route("/api/navigate/<plate>", methods=["GET"])
def get_navigation(plate):
    """Get navigation data for a parked vehicle."""
    plate = plate.upper()
    conn = get_db()
    v = conn.execute("SELECT * FROM vehicles WHERE plate=?", (plate,)).fetchone()
    conn.close()
    if not v:
        return jsonify({"error": "Vehicle not found"}), 404
    d = dict(v)
    d["path"]  = json.loads(d.pop("path_json",  "[]") or "[]")
    d["steps"] = json.loads(d.pop("steps_json", "[]") or "[]")
    return jsonify(d)

@app.route("/api/stats", methods=["GET"])
def get_stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM slots").fetchone()[0]
    occ   = conn.execute("SELECT COUNT(*) FROM slots WHERE is_occupied=1").fetchone()[0]
    b1f   = conn.execute("SELECT COUNT(*) FROM slots WHERE level='B1' AND is_occupied=0").fetchone()[0]
    b2f   = conn.execute("SELECT COUNT(*) FROM slots WHERE level='B2' AND is_occupied=0").fetchone()[0]
    log   = conn.execute("SELECT * FROM parking_log ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    return jsonify({
        "total": total, "occupied": occ, "free": total-occ,
        "B1_free": b1f, "B2_free": b2f,
        "recent_log": [dict(r) for r in log]
    })

@app.route("/api/log", methods=["GET"])
def get_log():
    conn = get_db()
    rows = conn.execute("SELECT * FROM parking_log ORDER BY id DESC LIMIT 50").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route("/receipt", methods=["GET"])
def receipt_page():
    """Serve the payment receipt page."""
    receipt_path = os.path.join(os.path.dirname(__file__), "receipt.html")
    if os.path.exists(receipt_path):
        with open(receipt_path, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html"}
    return "<h2>receipt.html not found in same folder as backend.py</h2>", 404

@app.route("/", methods=["GET"])
def home():
    """Serve the frontend HTML directly from the same folder."""
    frontend_path = os.path.join(os.path.dirname(__file__), "frontend.html")
    if os.path.exists(frontend_path):
        with open(frontend_path, "r", encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/html"}
    # Fallback if frontend.html not found
    return """
    <html><body style='background:#0a0c10;color:#00e5ff;font-family:monospace;padding:40px'>
    <h2>SmartPark API ✅ Running</h2>
    <p style='color:#6b7585'>Place <b>frontend.html</b> in the same folder as backend.py<br>
    then visit <a href='/' style='color:#00e5ff'>localhost:5000</a> to load the full UI.</p>
    <p><a href='/api/stats' style='color:#39ff14'>/api/stats</a> — check backend is working</p>
    </body></html>
    """, 200, {"Content-Type": "text/html"}

if __name__ == "__main__":
    init_db()
    print("\n🚗 SmartPark Backend running!")
    print("   🌐 Frontend UI  →  http://localhost:5000")
    print("   📡 API Stats    →  http://localhost:5000/api/stats")
    print("   🖥️  Python GUI   →  python turtle_gui.py\n")
    app.run(host="0.0.0.0", port=5000, debug=True)
