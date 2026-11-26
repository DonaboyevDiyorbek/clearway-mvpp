from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4
import hmac, os
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .db import connect, init_db
from .config import (EVIDENCE_DIR, MAX_UPLOAD_MB, BOT_TOKEN, PUBLIC_BASE_URL,
                     WEBHOOK_SECRET, WEBHOOK_PATH)
from .bot import create_dispatcher
from aiogram import Bot
from aiogram.types import Update

app = FastAPI(title="CLEARWAY MVP API", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

def now(): return datetime.now(timezone.utc)
def iso(dt): return dt.isoformat()
def admin_ok(token):
    secret = os.getenv("ADMIN_TOKEN", "")
    return bool(secret) and bool(token) and hmac.compare_digest(secret, token)

@app.on_event("startup")
async def startup():
    init_db()
    with connect() as con:
        # Safe additive migration for databases created by v0.1
        cols = {r["name"] for r in con.execute("PRAGMA table_info(incidents)")}
        if "clear_by" not in cols: con.execute("ALTER TABLE incidents ADD COLUMN clear_by TEXT")
        if "timer_started_at" not in cols: con.execute("ALTER TABLE incidents ADD COLUMN timer_started_at TEXT")
        if "timer_status" not in cols: con.execute("ALTER TABLE incidents ADD COLUMN timer_status TEXT DEFAULT 'not_started'")
        if "reporter_chat_id" not in cols: con.execute("ALTER TABLE incidents ADD COLUMN reporter_chat_id TEXT")
        if "reporter_user_id" not in cols: con.execute("ALTER TABLE incidents ADD COLUMN reporter_user_id TEXT")
        pcols = {r["name"] for r in con.execute("PRAGMA table_info(participants)")}
        if "chat_id" not in pcols: con.execute("ALTER TABLE participants ADD COLUMN chat_id TEXT")
        if "latitude" not in pcols: con.execute("ALTER TABLE participants ADD COLUMN latitude REAL")
        if "longitude" not in pcols: con.execute("ALTER TABLE participants ADD COLUMN longitude REAL")

    # Register the webhook when the Render service starts.
    if BOT_TOKEN:
        if not PUBLIC_BASE_URL:
            raise RuntimeError("RENDER_EXTERNAL_URL yoki PUBLIC_BASE_URL sozlanmagan")
        if not WEBHOOK_SECRET or len(WEBHOOK_SECRET) < 32:
            raise RuntimeError("WEBHOOK_SECRET kamida 32 belgidan iborat bo‘lishi kerak")
        bot = Bot(BOT_TOKEN)
        dp = create_dispatcher()
        await bot.set_webhook(
            url=f"{PUBLIC_BASE_URL}{WEBHOOK_PATH}",
            secret_token=WEBHOOK_SECRET,
            allowed_updates=dp.resolve_used_update_types(),
            drop_pending_updates=False
        )
        app.state.telegram_bot = bot
        app.state.telegram_dispatcher = dp
    else:
        app.state.telegram_bot = None
        app.state.telegram_dispatcher = None


@app.on_event("shutdown")
async def shutdown():
    bot = getattr(app.state, "telegram_bot", None)
    if bot:
        await bot.session.close()


@app.post(WEBHOOK_PATH)
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None)
):
    bot = getattr(app.state, "telegram_bot", None)
    dp = getattr(app.state, "telegram_dispatcher", None)
    if not bot or not dp:
        raise HTTPException(503, "Telegram bot sozlanmagan")
    if not x_telegram_bot_api_secret_token or not hmac.compare_digest(
        WEBHOOK_SECRET, x_telegram_bot_api_secret_token
    ):
        raise HTTPException(403, "Webhook secret noto‘g‘ri")
    try:
        payload = await request.json()
        update = Update.model_validate(payload, context={"bot": bot})
        await dp.feed_update(bot, update)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Telegram update noto‘g‘ri")
    return {"ok": True}


@app.get("/health")
def health(): return {"ok": True, "service":"clearway-api", "time":iso(now())}

class RegistrationCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=7, max_length=24)
    email: str = Field(min_length=5, max_length=254)

class IncidentCreate(BaseModel):
    incident_type: str = Field(min_length=2, max_length=80)
    reporter_user_id: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    description: str = ""
    reporter_chat_id: str | None = None

class ParticipantCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    plate_number: str = Field(default="", max_length=30)
    chat_id: str | None = None
    latitude: float | None = None
    longitude: float | None = None


@app.post("/api/users/register")
def register_user(payload: RegistrationCreate):
    import re
    phone = re.sub(r"[\s()-]", "", payload.phone)
    email = payload.email.strip().lower()
    if not re.fullmatch(r"\+?[0-9]{7,15}", phone):
        raise HTTPException(422, "Telefon raqam formati noto‘g‘ri")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Email manzili noto‘g‘ri")
    user_id = "CWU-" + uuid4().hex
    try:
        with connect() as con:
            con.execute("INSERT INTO users(id,full_name,phone,email,created_at) VALUES(?,?,?,?,?)",
                        (user_id, payload.full_name.strip(), phone, email, iso(now())))
    except Exception as e:
        msg = str(e).lower()
        if "unique" in msg:
            raise HTTPException(409, "Bu telefon yoki email avval ro‘yxatdan o‘tgan")
        raise
    return {"id": user_id, "full_name": payload.full_name.strip(), "phone": phone, "email": email, "created_at": iso(now()), "verification": "pending_provider_setup"}

@app.get("/api/users/{user_id}/incidents")
def user_incidents(user_id: str):
    with connect() as con:
        if not con.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone():
            raise HTTPException(404, "Foydalanuvchi topilmadi")
        rows = con.execute("SELECT id,incident_type,status,created_at,clear_by,timer_status FROM incidents WHERE reporter_user_id=? ORDER BY created_at DESC LIMIT 200", (user_id,)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/incidents")
def create_incident(payload: IncidentCreate):
    incident_id = "CW-" + now().strftime("%y%m%d") + "-" + uuid4().hex[:8].upper()
    with connect() as con:
        con.execute("""INSERT INTO incidents(id,incident_type,latitude,longitude,created_at,description,reporter_chat_id,reporter_user_id)
          VALUES(?,?,?,?,?,?,?,?)""",
          (incident_id,payload.incident_type,payload.latitude,payload.longitude,iso(now()),payload.description,payload.reporter_chat_id,payload.reporter_user_id))
    return {"id":incident_id,"status":"active"}

@app.get("/api/incidents/active")
def active_incidents():
    with connect() as con:
        rows=con.execute("""SELECT id,incident_type,latitude,longitude,created_at,description,clear_by,timer_status
          FROM incidents WHERE status='active' ORDER BY created_at DESC""").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id:str):
    with connect() as con:
        inc=con.execute("SELECT * FROM incidents WHERE id=?",(incident_id,)).fetchone()
        if not inc: raise HTTPException(404,"Hodisa topilmadi")
        ev=con.execute("SELECT id,kind,filename,note,created_at FROM evidence WHERE incident_id=? ORDER BY id",(incident_id,)).fetchall()
        ps=con.execute("SELECT * FROM participants WHERE incident_id=? ORDER BY id",(incident_id,)).fetchall()
    return {"incident":dict(inc),"evidence":[dict(x) for x in ev],"participants":[dict(x) for x in ps]}

@app.post("/api/incidents/{incident_id}/evidence")
async def upload_evidence(incident_id:str,file:UploadFile=File(...),kind:str=Form("other"),note:str=Form("")):
    with connect() as con:
        if not con.execute("SELECT id FROM incidents WHERE id=?",(incident_id,)).fetchone():
            raise HTTPException(404,"Hodisa topilmadi")
    safe=Path(file.filename or "evidence.bin").name.replace(" ","_")
    target_dir=EVIDENCE_DIR/incident_id; target_dir.mkdir(parents=True,exist_ok=True)
    target=target_dir/(uuid4().hex+Path(safe).suffix[:12])
    size=0
    try:
        with target.open("wb") as out:
            while chunk:=await file.read(1024*1024):
                size+=len(chunk)
                if size>MAX_UPLOAD_MB*1024*1024: raise HTTPException(413,f"Fayl {MAX_UPLOAD_MB} MB limitdan katta")
                out.write(chunk)
    except Exception:
        target.unlink(missing_ok=True); raise
    with connect() as con:
        cur=con.execute("INSERT INTO evidence(incident_id,kind,filename,stored_path,note,created_at) VALUES(?,?,?,?,?,?)",
          (incident_id,kind,safe,str(target),note,iso(now())))
        evid=cur.lastrowid
    return {"id":evid,"filename":safe,"kind":kind,"bytes":size,"saved":True}

@app.post("/api/incidents/{incident_id}/participants")
def add_participant(incident_id:str,payload:ParticipantCreate):
    with connect() as con:
        if not con.execute("SELECT id FROM incidents WHERE id=?",(incident_id,)).fetchone(): raise HTTPException(404,"Hodisa topilmadi")
        cur=con.execute("""INSERT INTO participants(incident_id,display_name,plate_number,created_at,chat_id,latitude,longitude)
          VALUES(?,?,?,?,?,?,?)""",(incident_id,payload.display_name,payload.plate_number,iso(now()),payload.chat_id,payload.latitude,payload.longitude))
    return {"participant_id":cur.lastrowid}

@app.post("/api/incidents/{incident_id}/timer/start")
def start_timer(incident_id:str):
    started=now(); deadline=started+timedelta(minutes=15)
    required={"general_video","wheel_marks","debris","vehicle_front","vehicle_rear","vehicle_left","vehicle_right","damage_closeup","driver_statement"}
    with connect() as con:
        incident=con.execute("SELECT id,status FROM incidents WHERE id=?",(incident_id,)).fetchone()
        if not incident or incident["status"]!="active": raise HTTPException(404,"Faol hodisa topilmadi")
        saved={r["kind"] for r in con.execute("SELECT DISTINCT kind FROM evidence WHERE incident_id=?",(incident_id,)).fetchall()}
        missing=sorted(required-saved)
        if missing: raise HTTPException(409,{"message":"Taymerdan oldin barcha majburiy dalillar serverga saqlanishi kerak","missing_evidence":missing})
        con.execute("UPDATE incidents SET timer_started_at=?,clear_by=?,timer_status='running' WHERE id=?",(iso(started),iso(deadline),incident_id))
    return {"started_at":iso(started),"clear_by":iso(deadline),"seconds":900}

@app.post("/api/incidents/{incident_id}/timer/acknowledge")
def acknowledge_timer(incident_id:str):
    with connect() as con:
        cur=con.execute("UPDATE incidents SET timer_status='acknowledged' WHERE id=? AND timer_status='running'",(incident_id,))
        if not cur.rowcount: raise HTTPException(400,"Taymer faol emas")
    return {"ok":True,"status":"acknowledged"}

@app.post("/api/incidents/{incident_id}/close")
def close_incident(incident_id:str):
    with connect() as con:
        cur=con.execute("UPDATE incidents SET status='closed',timer_status='completed' WHERE id=? AND status='active'",(incident_id,))
        if not cur.rowcount: raise HTTPException(404,"Faol hodisa topilmadi")
    return {"ok":True}

@app.get("/api/warnings/nearby")
def nearby_warnings(lat:float,lon:float,radius_km:float=5):
    # Haversine distance; only coarse warning data is exposed publicly.
    from math import radians,sin,cos,asin,sqrt
    with connect() as con: rows=con.execute("SELECT id,incident_type,latitude,longitude,created_at,clear_by FROM incidents WHERE status='active' AND latitude IS NOT NULL AND longitude IS NOT NULL").fetchall()
    out=[]
    for r in rows:
        dlat=radians(r["latitude"]-lat); dlon=radians(r["longitude"]-lon)
        a=sin(dlat/2)**2+cos(radians(lat))*cos(radians(r["latitude"]))*sin(dlon/2)**2
        km=6371*2*asin(sqrt(a))
        if km<=radius_km: out.append({"id":r["id"],"incident_type":r["incident_type"],"distance_km":round(km,1),"created_at":r["created_at"],"clear_by":r["clear_by"],"warning":"Bu hududda YTH qayd etilgan. Tezlikni kamaytiring va ehtiyot bo‘ling."})
    return out

@app.get("/api/admin/incidents")
def admin_incidents(x_admin_token:str|None=Header(default=None)):
    if not admin_ok(x_admin_token): raise HTTPException(401,"Admin token noto‘g‘ri")
    with connect() as con: rows=con.execute("SELECT * FROM incidents ORDER BY created_at DESC LIMIT 500").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/admin/incidents/{incident_id}")
def admin_incident(incident_id:str,x_admin_token:str|None=Header(default=None)):
    if not admin_ok(x_admin_token): raise HTTPException(401,"Admin token noto‘g‘ri")
    return get_incident(incident_id)

@app.get("/api/admin/evidence/{evidence_id}")
def admin_evidence(evidence_id:int,x_admin_token:str|None=Header(default=None)):
    if not admin_ok(x_admin_token): raise HTTPException(401,"Admin token noto‘g‘ri")
    with connect() as con: row=con.execute("SELECT * FROM evidence WHERE id=?",(evidence_id,)).fetchone()
    if not row: raise HTTPException(404,"Dalil topilmadi")
    path=Path(row["stored_path"])
    if not path.exists(): raise HTTPException(404,"Fayl topilmadi")
    return FileResponse(path,filename=row["filename"])
