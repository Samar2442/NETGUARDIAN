# Installation Guide (Windows PowerShell)

## Prerequisites
- Python 3.12+
- Node.js 18+ and `npm`

## Backend Setup
```powershell
cd D:\NETGUARDIAN\backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
$env:PYTHONPATH = "D:\NETGUARDIAN\backend"
python -m app.database.seed
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Frontend Setup
```powershell
cd D:\NETGUARDIAN\frontend
npm install
npm run dev
```
Access the UI at `http://localhost:5173` and Swagger API docs at `http://127.0.0.1:8000/docs`.
