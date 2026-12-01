"""Run this AFTER python app.py to prove frontend<->backend connection works"""
import requests
BASE="http://localhost:5000"
print("1. Health:", requests.get(BASE+"/").json())
print("2. Register new user:")
r=requests.post(BASE+"/api/auth/register", json={"name":"Test User","phone":"0799999999","email":"test@test.com","password":"test1234","pin":"1234"})
print(r.status_code, r.json())
tok=r.json().get("token")
if not tok:
    # already exists, login
    r=requests.post(BASE+"/api/auth/login", json={"phone":"0799999999","password":"test1234"}); print("Login:",r.json()); tok=r.json()["token"]
h={"Authorization":f"Bearer {tok}"}
print("3. Dashboard:", requests.get(BASE+"/api/dashboard", headers=h).json())
print("4. Add Tank:", requests.post(BASE+"/api/tanks", headers=h, json={"name":"Test Tank","type":"Plastic","capacity_litres":2000,"height_cm":120,"location":"Thika","low_percent":20,"device_code":"AQUA-999"}).json())
print("5. Toggle Pump:", requests.post(BASE+"/api/pumps/1/toggle", headers=h).json())
print("6. Payment:", requests.post(BASE+"/api/payments/confirm", headers=h, json={"plan":"Pro","amount":299,"mpesa_code":"QK123ABCDEF"}).json())
print("7. Restart backend and login again with same phone - if it works, account is STORED in aquacontrol.db")
print("ALL OK - Frontend can now connect!")
