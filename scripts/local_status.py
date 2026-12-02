import httpx,json
try:
    with httpx.Client(base_url='http://127.0.0.1:8000',timeout=5) as client:
        login=client.post('/api/login',json={'email':'demo1@example.com','password':'demo@123'})
        response=client.get('/api/invest-iq/status') if login.status_code==200 else login
        if response.status_code==200:print(json.dumps(response.json()))
        else:print('Local server HTTP status:',response.status_code)
except Exception as exc:print('Local server unavailable:',type(exc).__name__)
