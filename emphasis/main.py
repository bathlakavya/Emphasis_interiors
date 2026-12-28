import csv, io, os, secrets, smtplib, sqlite3, time
from email.message import EmailMessage
from fastapi import FastAPI, Header, HTTPException, Request, BackgroundTasks
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

DB = os.getenv("DB_PATH", "leads.db")
ADMIN_KEY = os.getenv("ADMIN_KEY", "")
STATUSES = ["New", "Contacted", "Site Visit", "Won", "Lost"]
# Placeholder details: replace with real projects
PROJECTS = {i: {"concept": "Placeholder: design concept", "materials": "Placeholder: materials and finishes",
                "details": "Placeholder: area, location, duration"} for i in range(1, 5)}
app = FastAPI(docs_url=None, redoc_url=None)
hits = {}

def q(sql, args=()):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    with con:
        rows = [dict(r) for r in con.execute(sql, args)]
    con.close()
    return rows

q("""CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, ref TEXT UNIQUE, token TEXT, name TEXT,
phone TEXT UNIQUE, email TEXT, locality TEXT, property TEXT, budget TEXT, source TEXT,
viewed TEXT DEFAULT '', status TEXT DEFAULT 'New', created TEXT DEFAULT CURRENT_TIMESTAMP)""")

class Lead(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(pattern=r"^[6-9]\d{9}$")
    email: str = Field("", max_length=120)
    locality: str = Field("", max_length=80)
    property: str = Field("", max_length=40)
    budget: str = Field("", max_length=40)
    source: str = Field("", max_length=80)
    consent: bool

def notify(lead: Lead):
    user, pw, to = os.getenv("SMTP_USER"), os.getenv("SMTP_PASS"), os.getenv("OWNER_EMAIL")
    if not (user and pw and to):
        return
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = "New website lead", user, to
    m.set_content(f"{lead.name}\n{lead.phone}\n{lead.property}, {lead.budget}")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as s:
        s.login(user, pw)
        s.send_message(m)

@app.post("/api/leads")
def add_lead(lead: Lead, request: Request, bg: BackgroundTasks):
    ip, now = request.client.host, time.time()
    hits[ip] = [t for t in hits.get(ip, []) if now - t < 600]
    if len(hits[ip]) >= 10:
        raise HTTPException(429, "Too many requests. Try again later.")
    hits[ip].append(now)
    if not lead.consent:
        raise HTTPException(400, "Consent is required.")
    ref, token = "EI-" + secrets.token_hex(3).upper(), secrets.token_urlsafe(24)
    q("""INSERT INTO leads(ref,token,name,phone,email,locality,property,budget,source)
    VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(phone) DO UPDATE SET name=excluded.name, email=excluded.email,
    locality=excluded.locality, property=excluded.property, budget=excluded.budget""",
      (ref, token, lead.name, lead.phone, lead.email, lead.locality, lead.property, lead.budget, lead.source))
    bg.add_task(notify, lead)
    return q("SELECT ref, token FROM leads WHERE phone=?", (lead.phone,))[0]

@app.get("/api/projects/{pid}")
def project(pid: int, x_token: str = Header("")):
    rows = q("SELECT id, viewed FROM leads WHERE token=?", (x_token,))
    if not rows or pid not in PROJECTS:
        raise HTTPException(401, "Share your details to view this project.")
    seen = set(filter(None, rows[0]["viewed"].split(","))) | {str(pid)}
    q("UPDATE leads SET viewed=? WHERE id=?", (",".join(sorted(seen)), rows[0]["id"]))
    return PROJECTS[pid]

def admin(key: str):
    if not ADMIN_KEY or not secrets.compare_digest(key.encode(), ADMIN_KEY.encode()):
        raise HTTPException(401, "Wrong admin key.")

COLS = "id,ref,created,name,phone,email,locality,property,budget,source,viewed,status"

@app.get("/api/admin/leads")
def leads(x_admin_key: str = Header("")):
    admin(x_admin_key)
    return q(f"SELECT {COLS} FROM leads ORDER BY id DESC")

@app.post("/api/admin/leads/{lid}/status/{status}")
def set_status(lid: int, status: str, x_admin_key: str = Header("")):
    admin(x_admin_key)
    if status not in STATUSES:
        raise HTTPException(400, "Unknown status.")
    q("UPDATE leads SET status=? WHERE id=?", (status, lid))

@app.delete("/api/admin/leads/{lid}")
def delete(lid: int, x_admin_key: str = Header("")):
    admin(x_admin_key)
    q("DELETE FROM leads WHERE id=?", (lid,))

@app.get("/api/admin/export")
def export(x_admin_key: str = Header("")):
    admin(x_admin_key)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(COLS.split(","))
    for r in q(f"SELECT {COLS} FROM leads"):
        w.writerow(["'" + v if isinstance(v, str) and v[:1] in "=+-@" else v for v in r.values()])
    return Response(out.getvalue(), media_type="text/csv")

@app.get("/admin")
def admin_page():
    return FileResponse("static/admin.html")

app.mount("/", StaticFiles(directory="static", html=True))
