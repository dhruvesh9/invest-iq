"""Run the explicitly requested empty-duplicate cleanup through the admin role."""
from pathlib import Path
import httpx
from dotenv import dotenv_values
settings=dotenv_values(Path(__file__).resolve().parents[1]/'.env')
with httpx.Client(base_url='http://127.0.0.1:8000',timeout=15) as client:
    login=client.post('/api/login',json={'email':'admin@example.com','password':settings.get('ADMIN_DEMO_PASSWORD','')});login.raise_for_status()
    response=client.post('/api/admin/chat-cleanup',json={'confirm':True});response.raise_for_status()
    print('Old empty duplicate conversations removed:',response.json()['removed'])
