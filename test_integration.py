"""Run only against a disposable EMPTY PostgreSQL database. Requires installed requirements.
Set TEST_DATABASE_URL (never production URL); uses dedicated test credentials.
Does not drop or clear any existing database. Test records remain in test DB.
"""
import copy,io,json,os,concurrent.futures
from wsgiref.util import setup_testing_defaults
url=os.environ.get('TEST_DATABASE_URL')
if not url or os.environ.get('CONFIRM_DISPOSABLE_DB')!='YES':
    raise SystemExit('Set TEST_DATABASE_URL and CONFIRM_DISPOSABLE_DB=YES for a disposable database.')
# Check for existing app tables before initializing passwords or writing data.
import psycopg
with psycopg.connect(url) as c:
    if c.execute("SELECT to_regclass('state'),to_regclass('users')").fetchone()!=(None,None):
        raise SystemExit('Test database must be empty; refusing existing app database.')
os.environ.update(DATABASE_URL=url,APP_ORIGIN='https://test.example',ADMIN_PASSWORD='test-admin-password-123!',STAFF_PASSWORD='test-staff-password-456!',COOKIE_SECURE='1')
os.environ.pop('RENDER',None)
import cloud

def request(method,path,data=None,cookie='',origin='https://test.example'):
    env={};setup_testing_defaults(env);raw=json.dumps(data).encode() if data is not None else b''
    env.update(REQUEST_METHOD=method,PATH_INFO=path,HTTP_COOKIE=cookie,CONTENT_LENGTH=str(len(raw)),CONTENT_TYPE='application/json',HTTP_X_UNICORN_REQUEST='1',HTTP_ORIGIN=origin,**{'wsgi.input':io.BytesIO(raw)})
    result=[];body=b''.join(cloud.application(env,lambda s,h:result.extend([int(s.split()[0]),dict(h)])))
    return result[0],result[1],json.loads(body)
def login(user):
    s,h,d=request('POST','/api/login',{'username':user,'password':os.environ[user.upper()+'_PASSWORD']});assert s==200,(s,d)
    assert 'Secure' in h['Set-Cookie'] and 'HttpOnly' in h['Set-Cookie'];return h['Set-Cookie'].split(';')[0]
def state(cookie):
    s,h,d=request('GET','/api/state',cookie=cookie);assert s==200,(s,d);return d
admin=login('admin');staff=login('staff')
assert request('GET','/api/health')[0]==200
assert request('GET','/api/state')[0]==401
assert request('GET','/api/audit',cookie=staff)[0]==403
assert request('POST','/api/login',{},origin='https://wrong.example')[0]==403
old=state(admin);d=copy.deepcopy(old['data']);d['purchases'].append(dict(id='test1',lot='TEST',date='2026-12-25',supplier='test',shape='Round',size='3 MM',quality='D-F',pcs=10,ct=1,rate=100,payment=0))
assert request('POST','/api/save',{'revision':0,'data':d},admin)[0]==200
assert state(staff)['data']==d
assert request('POST','/api/save',{'revision':0,'data':d},staff)[0]==409
assert request('POST','/api/save',{'revision':1,'data':d,'restore':True},staff)[0]==403
empty=copy.deepcopy(d);empty['purchases']=[]
assert request('POST','/api/save',{'revision':1,'data':empty},staff)[0]==403
bad=copy.deepcopy(d);bad['usage']=[dict(id='u1',lot='test',date='2026-12-25',tag='',type='Ring',shape='Round',size='3 MM',karigar='',remarks='',issuedCt=2,returnCt=0,issuedPcs=2,returnPcs=0,sale=None)]
assert request('POST','/api/save',{'revision':1,'data':bad},admin)[0]==400
changes=[copy.deepcopy(d),copy.deepcopy(d)];changes[0]['purchases'][0]['pcs']=11;changes[1]['purchases'][0]['pcs']=12
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    results=list(pool.map(lambda pair:request('POST','/api/save',{'revision':1,'data':pair[0]},pair[1])[0],zip(changes,[admin,staff])))
assert sorted(results)==[200,409],results
cloud.init();assert state(admin)['revision']==2
assert len(request('GET','/api/audit',cookie=admin)[2]['rows'])==2
assert request('POST','/api/logout',{},staff)[0]==200
assert request('GET','/api/state',cookie=staff)[0]==401
print('PASS: PostgreSQL init, login, shared state, concurrent writes, permissions, origin checks, audit and logout.')
