import os, sqlite3, time, io, secrets, hashlib
from contextlib import contextmanager
from datetime import datetime
from fastapi import FastAPI, HTTPException, Header, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import qrcode, jwt
app=FastAPI()
SECRET=os.getenv('JWT_SECRET',secrets.token_hex(32))
DB=os.getenv('QR_DB','qrconnect.db')
@contextman
def db():
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row
    try:
        yield c; c.commit()
    except: c.rollback(); raise
    finally: c.close()
with db() as c:
    c.executescript('''CREATE TABLE IF NOT EXISTS company(id INTEGER PRIMARY KEY,name TEXT,about TEXT,services TEXT,contact TEXT,website TEXT); INSERT OR IGNORE INTO company VALUES(1,'AI Samrat Private Limited','Company profile','Technology services','Update contact details',''); CREATE TABLE IF NOT EXISTS halls(id INTEGER PRIMARY KEY,name TEXT,capacity INTEGER); INSERT OR IGNORE INTO halls VALUES(101,'Hall 101',10),(102,'Hall 102',20),(103,'Hall 103',30); CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,hall INTEGER,owner TEXT,start TEXT,end TEXT); CREATE TABLE IF NOT EXISTS quizzes(id INTEGER PRIMARY KEY,question TEXT,a TEXT,b TEXT,c TEXT,d TEXT,correct TEXT,deadline INTEGER); CREATE TABLE IF NOT EXISTS answers(quiz INTEGER,learner TEXT,choice TEXT,PRIMARY KEY(quiz,learner)); CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,password TEXT,role TEXT);''')
    def hashpw(p):
        salt=secrets.token_hex(16); return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),200000).hex()
    c.execute('INSERT OR IGNORE INTO users VALUES(?,?,?)',('admin',hashpw(os.getenv('ADMIN_PASSWORD','demo-admin-123')),'admin'))
def auth(token,admin=False):
    try: u=jwt.decode(token.removeprefix('Bearer '),SECRET,algorithms=['HS256'])
    except: raise HTTPException(401,'Login required')
    if admin and u['role']!='admin': raise HTTPException(403,'Admin required')
    return u['sub']
class Login(BaseModel):
    name:str; password:str
@app.post('/api/register')
def register(x:Login):
    if not x.name.strip() or len(x.password)<8: raise HTTPException(400,'Name and password of at least 8 characters required')
    with db() as c:
        try: c.execute('INSERT INTO users VALUES(?,?,?)',(x.name,hashpw(x.password),'user'))
        except sqlite3.IntegrityError: raise HTTPException(409,'Account exists')
    return {'ok':True}
@app.post('/api/login')
def login(x:Login):
    with db() as c: u=c.execute('SELECT * FROM users WHERE name=?',(x.name,)).fetchone()
    if not u: raise HTTPException(401,'Invalid credentials')
    salt,h=u['password'].split(':'); actual=hashlib.pbkdf2_hmac('sha256',x.password.encode(),salt.encode(),200000).hex()
    if not secrets.compare_digest(h,actual): raise HTTPException(401,'Invalid credentials')
    return {'token':jwt.encode({'sub':x.name,'role':u['role'],'exp':int(time.time())+86400},SECRET,algorithm='HS256'),'role':u['role'],'name':x.name}
@app.get('/api/company')
def company():
    with db() as c: return dict(c.execute('SELECT * FROM company').fetchone())
class Company(BaseModel):
    name:str; about:str; services:str; contact:str; website:str
@app.put('/api/company')
def update_company(x:Company,authorization:str=Header('')):
    auth(authorization,True)
    with db() as c: c.execute('UPDATE company SET name=?,about=?,services=?,contact=?,website=? WHERE id=1',(x.name,x.about,x.services,x.contact,x.website))
    return {'ok':True}
@app.get('/api/qr')
def qr(text:str):
    if len(text)>1500: raise HTTPException(400,'Text too long')
    b=io.BytesIO(); qrcode.make(text).save(b,format='PNG'); b.seek(0); return StreamingResponse(b,media_type='image/png')
@app.post('/api/decode')
async def decode(file:UploadFile):
    import cv2,numpy as np
    data=await file.read(5000001)
    if len(data)>5000000: raise HTTPException(400,'Maximum 5 MB')
    img=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    if img is None: raise HTTPException(400,'Invalid image')
    value,_,_=cv2.QRCodeDetector().detectAndDecode(img)
    if not value: raise HTTPException(400,'No readable QR found')
    return {'text':value}
@app.get('/api/halls')
def halls():
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM halls')]
@app.get('/api/halls/{hall}/bookings')
def slots(hall:int):
    with db() as c: return [dict(r) for r in c.execute('SELECT start,end FROM bookings WHERE hall=? ORDER BY start',(hall,))]
class Booking(BaseModel):
    hall:int; start:str; end:str
@app.post('/api/bookings')
def book(x:Booking,authorization:str=Header('')):
    owner=auth(authorization)
    try: s=datetime.fromisoformat(x.start); e=datetime.fromisoformat(x.end); assert s.tzinfo is not None and e.tzinfo is not None and e>s and s.timestamp()>time.time()
    except: raise HTTPException(400,'Choose a valid future time range')
    from datetime import timezone
    start=s.astimezone(timezone.utc).isoformat(); end=e.astimezone(timezone.utc).isoformat()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM halls WHERE id=?',(x.hall,)).fetchone(): raise HTTPException(404,'Hall not found')
        if c.execute('SELECT 1 FROM bookings WHERE hall=? AND start<? AND end>?',(x.hall,end,start)).fetchone(): raise HTTPException(409,'Slot already booked; choose another time')
        c.execute('INSERT INTO bookings(hall,owner,start,end) VALUES(?,?,?,?)',(x.hall,owner,start,end))
    return {'ok':True}
@app.get('/api/bookings')
def mine(authorization:str=Header('')):
    owner=auth(authorization)
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM bookings WHERE owner=? ORDER BY start',(owner,))]
@app.delete('/api/bookings/{id}')
def cancel(id:int,authorization:str=Header('')):
    with db() as c: c.execute('DELETE FROM bookings WHERE id=? AND owner=?',(id,auth(authorization)))
    return {'ok':True}
class Quiz(BaseModel):
    question:str; a:str; b:str; c:str; d:str; correct:str; seconds:int=120
@app.post('/api/quizzes')
def quiz(x:Quiz,authorization:str=Header('')):
    auth(authorization,True)
    if x.correct not in 'ABCD' or len(x.correct)!=1 or not 10<=x.seconds<=3600: raise HTTPException(400,'Invalid quiz')
    with db() as c: id=c.execute('INSERT INTO quizzes(question,a,b,c,d,correct,deadline) VALUES(?,?,?,?,?,?,?)',(x.question,x.a,x.b,x.c,x.d,x.correct,int(time.time())+x.seconds)).lastrowid
    return {'id':id}
@app.get('/api/quizzes/{id}')
def getquiz(id:int):
    with db() as c: r=c.execute('SELECT id,question,a,b,c,d,deadline FROM quizzes WHERE id=?',(id,)).fetchone()
    if not r: raise HTTPException(404,'Quiz not found')
    return dict(r)
@app.post('/api/quizzes/{id}/answer/{choice}')
def answer(id:int,choice:str,authorization:str=Header('')):
    learner=auth(authorization)
    with db() as c:
        q=c.execute('SELECT deadline FROM quizzes WHERE id=?',(id,)).fetchone()
        if not q or q['deadline']<=time.time() or choice not in ['A','B','C','D']: raise HTTPException(400,'Quiz closed or invalid')
        try: c.execute('INSERT INTO answers VALUES(?,?,?)',(id,learner,choice))
        except sqlite3.IntegrityError: raise HTTPException(409,'Answer already locked')
    return {'ok':True}
@app.get('/api/quizzes/{id}/results')
def results(id:int,authorization:str=Header('')):
    auth(authorization,True)
    with db() as c: return {'learners':[r[0] for r in c.execute("SELECT name FROM users WHERE role='user'")],'answers':[dict(r) for r in c.execute('SELECT learner,choice FROM answers WHERE quiz=?',(id,))]}
class Topic(BaseModel): topic:str
@app.post('/api/draft')
def draft(x:Topic,authorization:str=Header('')):
    auth(authorization,True)
    if not os.getenv('OPENAI_API_KEY'): raise HTTPException(503,'Set OPENAI_API_KEY or enter a question manually')
    from openai import OpenAI
    import json
    try:
        r=OpenAI().chat.completions.create(model=os.getenv('OPENAI_MODEL','gpt-4o-mini'),messages=[{'role':'system','content':'Return one MCQ as JSON with question,a,b,c,d,correct (A/B/C/D).'}, {'role':'user','content':x.topic}],response_format={'type':'json_object'})
        return Quiz(**json.loads(r.choices[0].message.content))
    except Exception: raise HTTPException(502,'AI generation failed; enter question manually')
if os.path.isdir('frontend/dist'): app.mount('/',StaticFiles(directory='frontend/dist',html=True),name='frontend')
