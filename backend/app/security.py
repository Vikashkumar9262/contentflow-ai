import base64, hashlib, hmac, json, time
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from . import config
bearer = HTTPBearer(auto_error=False)

def sign(role):
    payload = base64.urlsafe_b64encode(json.dumps({'role':role,'exp':int(time.time())+8*3600}).encode()).decode()
    sig = hmac.new(config.SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'

def login(username, password):
    expected = {'admin':config.ADMIN_PASSWORD,'editor':config.EDITOR_PASSWORD,'reviewer':config.REVIEWER_PASSWORD}.get(username, '')
    if not expected or not hmac.compare_digest(expected.encode(), password.encode()):
        raise HTTPException(401,'Invalid credentials')
    return {'access_token':sign(username),'role':username,'token_type':'bearer'}

def current(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    try:
        payload, sig = credentials.credentials.split('.')
        expected = hmac.new(config.SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected): raise ValueError()
        claims = json.loads(base64.urlsafe_b64decode(payload))
        if claims['exp'] <= time.time() or claims['role'] not in ('admin','editor','reviewer'): raise ValueError()
        return claims['role']
    except Exception:
        raise HTTPException(401,'Sign in required')

def require(*roles):
    def check(role=Depends(current)):
        if role not in roles: raise HTTPException(403,'Role not permitted')
        return role
    return check
