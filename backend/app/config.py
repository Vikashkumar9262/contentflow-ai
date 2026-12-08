import os
from dotenv import load_dotenv
load_dotenv()

def env(key, default=''):
    return os.getenv(key, default)

DATABASE_URL = env('DATABASE_URL', 'sqlite:///./contentflow.db')
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql+psycopg://', 1)
if DATABASE_URL.startswith('postgresql://'):
    DATABASE_URL = DATABASE_URL.replace('postgresql://', 'postgresql+psycopg://', 1)
SECRET = env('APP_SECRET', 'local-dev-secret-change-before-deploy')
ADMIN_PASSWORD = env('ADMIN_PASSWORD', 'local-demo-password')
EDITOR_PASSWORD = env('EDITOR_PASSWORD')
REVIEWER_PASSWORD = env('REVIEWER_PASSWORD')
PRODUCTION = env('APP_ENV') == 'production'
if PRODUCTION and (len(SECRET) < 32 or SECRET.startswith('local-dev') or len(ADMIN_PASSWORD) < 12 or ADMIN_PASSWORD == 'local-demo-password'):
    raise RuntimeError('Set a strong APP_SECRET and ADMIN_PASSWORD for production')
ORIGINS = [x.strip() for x in env('CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',') if x.strip()]
MAX_UPLOAD = 12 * 1024 * 1024
AI_BASE_URL = env('AI_BASE_URL').rstrip('/')
AI_MODEL = env('AI_MODEL', 'llama3.2')
AI_API_KEY = env('AI_API_KEY')
S3_BUCKET = env('S3_BUCKET')
