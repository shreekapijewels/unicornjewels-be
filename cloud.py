"""Unicorn V4: JSON-only WSGI API, PostgreSQL, same-origin frontend proxy."""
import hashlib, hmac, json, logging, os, secrets, time
from datetime import datetime, timezone
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
from urllib.parse import urlparse
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from stock_rules import valid, changes

ROOT=Path(__file__).resolve().parent
LIMIT=15*1024*1024
SESSION_AGE=12*3600
EMPTY={'version':1,'purchases':[],'usage':[],'masters':[]}
DB_URL=os.environ.get('DATABASE_URL','')
APP_ORIGIN=os.environ.get('APP_ORIGIN','').rstrip('/')
SECURE=os.environ.get('COOKIE_SECURE','1')!='0'
COOKIE='__Host-unicorn_session' if SECURE else 'unicorn_dev_session'
if os.environ.get('RENDER') and (not SECURE or not APP_ORIGIN.startswith('https://')):
    raise RuntimeError('On Render, set COOKIE_SECURE=1 and APP_ORIGIN to your exact HTTPS Vercel origin.')
if not DB_URL or urlparse(DB_URL).scheme not in ('postgresql','postgres'):
    raise RuntimeError('DATABASE_URL must be a PostgreSQL connection URL.')
if APP_ORIGIN and (urlparse(APP_ORIGIN).path or urlparse(APP_ORIGIN).query or urlparse(APP_ORIGIN).fragment):
    raise RuntimeError('APP_ORIGIN must be an origin, not a page URL.')

def connect():
    return psycopg.connect(DB_URL, row_factory=dict_row, connect_timeout=10)
def encoded(d): return json.dumps(d,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def digest(p,s): return hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),600000).hex()
def tokenhash(t): return hashlib.sha256(t.encode()).hexdigest()
def init():
    passwords={u:os.environ.get(u.upper()+'_PASSWORD','') for u in ('admin','staff')}
    if any(not 12<=len(p)<=256 for p in passwords.values()) or passwords['admin']==passwords['staff']:
        raise RuntimeError('Set distinct ADMIN_PASSWORD and STAFF_PASSWORD secrets (12–256 characters).')
    with connect() as c:
        # Serialize schema initialization even if multiple processes boot.
        c.execute('SELECT pg_advisory_xact_lock(62141186)')
        for sql in (ROOT/'schema.sql').read_text().split(';'):
            if sql.strip(): c.execute(sql)
        c.execute('INSERT INTO state VALUES(1,0,%s) ON CONFLICT (id) DO NOTHING',(Jsonb(EMPTY),))
        for u,p in passwords.items():
            r=c.execute('SELECT * FROM users WHERE username=%s FOR UPDATE',(u,)).fetchone()
            if not r or not hmac.compare_digest(r['pwhash'],digest(p,r['salt'])):
                s=secrets.token_hex(16)
                c.execute('INSERT INTO users VALUES(%s,%s,%s,%s) ON CONFLICT (username) DO UPDATE SET role=EXCLUDED.role,salt=EXCLUDED.salt,pwhash=EXCLUDED.pwhash',(u,u,s,digest(p,s)))
                c.execute('DELETE FROM sessions WHERE username=%s',(u,))
        c.execute('DELETE FROM sessions WHERE expires<%s',(time.time(),))

def session_token(e):
    try: return SimpleCookie(e.get('HTTP_COOKIE',''))[COOKIE].value
    except (KeyError,ValueError,CookieError): return ''
def session(c,e):
    return c.execute('SELECT u.username,u.role FROM sessions s JOIN users u ON s.username=u.username WHERE s.token=%s AND s.expires>%s',(tokenhash(session_token(e)),time.time())).fetchone()
def cookie(value,age): return f'{COOKIE}={value}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict'+('; Secure' if SECURE else '')
def read_json(e,maxsize=LIMIT):
    n=int(e.get('CONTENT_LENGTH') or '0')
    if n<=0 or n>maxsize: raise ValueError('Invalid request size')
    d=json.loads(e['wsgi.input'].read(n))
    if not isinstance(d,dict): raise ValueError('Expected JSON object')
    return d

def application(e,start):
    def response(n,d,extra=()):
        raw=encoded(d).encode()
        headers=[('Content-Type','application/json; charset=utf-8'),('Content-Length',str(len(raw))),('Cache-Control','private, no-store, max-age=0'),('CDN-Cache-Control','no-store'),('Vercel-CDN-Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer')]
        if SECURE: headers.append(('Strict-Transport-Security','max-age=31536000'))
        names={200:'OK',400:'Bad Request',401:'Unauthorized',403:'Forbidden',404:'Not Found',409:'Conflict',429:'Too Many Requests',503:'Service Unavailable'}
        start(f'{n} {names[n]}',headers+list(extra)); return [raw]
    def error(n,msg): return response(n,{'error':msg})
    method=e.get('REQUEST_METHOD'); path=e.get('PATH_INFO')
    try:
        if method=='GET' and path in ('/health','/api/health'):
            with connect() as c: c.execute('SELECT revision FROM state WHERE id=1').fetchone()
            return response(200,{'status':'ok','database':'postgresql'})
        if method=='POST':
            if e.get('HTTP_X_UNICORN_REQUEST')!='1' or e.get('CONTENT_TYPE','').split(';')[0].strip().lower()!='application/json':
                return error(403,'Invalid request headers')
            if e.get('HTTP_SEC_FETCH_SITE')=='cross-site' or (APP_ORIGIN and e.get('HTTP_ORIGIN')!=APP_ORIGIN):
                return error(403,'Origin rejected. Check APP_ORIGIN and Vercel rewrite.')
        if method=='POST' and path=='/api/login':
            f=read_json(e,4096); u=f.get('username',''); p=f.get('password','')
            if not isinstance(u,str) or not isinstance(p,str): return error(401,'Incorrect username or password.')
            u=u.strip().lower()
            if u not in ('admin','staff') or len(p)>256: return error(401,'Incorrect username or password.')
            now=time.time(); k='account:'+u
            with connect() as c:
                r=c.execute('SELECT * FROM users WHERE username=%s FOR UPDATE',(u,)).fetchone()
                c.execute('DELETE FROM attempts WHERE key=%s AND time<%s',(k,now-300))
                if c.execute('SELECT count(*) AS count FROM attempts WHERE key=%s',(k,)).fetchone()['count']>=10: return error(429,'Too many attempts. Try after 5 minutes.')
                c.execute('INSERT INTO attempts VALUES(%s,%s)',(k,now))
                if not r or not hmac.compare_digest(r['pwhash'],digest(p,r['salt'])): return error(401,'Incorrect username or password.')
                t=secrets.token_urlsafe(32)
                c.execute('DELETE FROM attempts WHERE key=%s',(k,))
                c.execute('DELETE FROM sessions WHERE expires<%s OR token=%s',(now,tokenhash(session_token(e))))
                c.execute('INSERT INTO sessions VALUES(%s,%s,%s)',(tokenhash(t),u,now+SESSION_AGE))
            return response(200,{'user':u,'role':r['role']},[('Set-Cookie',cookie(t,SESSION_AGE))])
        with connect() as c:
            u=session(c,e)
            if method=='POST' and path=='/api/logout':
                c.execute('DELETE FROM sessions WHERE token=%s',(tokenhash(session_token(e)),))
                c.commit()
                return response(200,{'status':'ok'},[('Set-Cookie',cookie('',0))])
            if not u: return error(401,'Sign in first')
            if method=='GET' and path=='/api/state':
                r=c.execute('SELECT revision,body FROM state WHERE id=1').fetchone()
                return response(200,{'revision':r['revision'],'data':r['body'],'user':u['username'],'role':u['role']})
            if method=='GET' and path=='/api/audit':
                if u['role']!='admin': return error(403,'Admin access only')
                rows=c.execute('SELECT revision,time,username AS "user",action FROM audit ORDER BY revision DESC LIMIT 200').fetchall()
                return response(200,{'rows':rows})
            if method=='POST' and path=='/api/save':
                request=read_json(e); d=request['data']; valid(d)
                restore=request.get('restore',False)
                if type(restore) is not bool or type(request.get('revision')) is not int: return error(400,'Invalid revision or restore flag')
                if restore and u['role']!='admin': return error(403,'Admin access only')
                # Row lock + revision check prevent lost updates, including across instances.
                r=c.execute('SELECT revision,body FROM state WHERE id=1 FOR UPDATE').fetchone()
                if request['revision']!=r['revision']: return error(409,'Another user saved changes first. Reopen the form and retry with latest stock.')
                action=changes(r['body'],d,u['role']); rev=r['revision']+1
                if restore: action='Restored backup; '+action
                c.execute('INSERT INTO audit VALUES(%s,%s,%s,%s,%s)',(rev,datetime.now(timezone.utc).isoformat(timespec='seconds'),u['username'],action,Jsonb(r['body'])))
                c.execute('UPDATE state SET revision=%s,body=%s WHERE id=1',(rev,Jsonb(d)))
                c.commit() # report success only after transaction commit
                return response(200,{'revision':rev,'data':d,'user':u['username'],'role':u['role']})
            return error(404,'Not found')
    except PermissionError as ex: return error(403,str(ex))
    except (ValueError,KeyError,TypeError,OverflowError,UnicodeError): return error(400,'Invalid request or stock data. Check quantities and fields.')
    except psycopg.Error:
        logging.exception('Database operation failed')
        return error(503,'Database unavailable. Refresh before retrying.')

init()
