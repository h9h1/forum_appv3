from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import List, Dict, Optional
from datetime import datetime
import uvicorn
import threading
import os
from pathlib import Path

# Ajouter le chemin courant pour importer database
from database import db

# ===== MODÈLES PYDANTIC =====
class UserRegister(BaseModel):
    username: str
    password: str
    email: Optional[str] = ""

class UserLogin(BaseModel):
    username: str
    password: str

class ReplyCreate(BaseModel):
    parent_id: int
    content: str
    room: str = "general"

class GroupCreate(BaseModel):
    name: str

class UserAction(BaseModel):
    username: str
    action: str

# ===== GESTIONNAIRE WEBSOCKET =====
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.room_connections: Dict[str, List[WebSocket]] = {}
    
    async def connect(self, websocket: WebSocket, username: str):
        await websocket.accept()
        self.active_connections[username] = websocket
        await self.broadcast_json({
            "type": "user_status",
            "username": username,
            "online": True,
            "timestamp": datetime.now().isoformat()
        })
    
    def disconnect(self, username: str):
        if username in self.active_connections:
            del self.active_connections[username]
    
    async def broadcast_json(self, message: dict, exclude: Optional[WebSocket] = None):
        for username, connection in list(self.active_connections.items()):
            try:
                if connection != exclude:
                    await connection.send_json(message)
            except:
                self.disconnect(username)
    
    async def broadcast_to_room(self, room: str, message: dict, exclude: Optional[WebSocket] = None):
        if room in self.room_connections:
            for connection in self.room_connections[room]:
                try:
                    if connection != exclude:
                        await connection.send_json(message)
                except:
                    pass
    
    async def join_room(self, websocket: WebSocket, room: str):
        if room not in self.room_connections:
            self.room_connections[room] = []
        if websocket not in self.room_connections[room]:
            self.room_connections[room].append(websocket)

manager = ConnectionManager()

# ===== PREMIÈRE APPLICATION - BACKEND API (PORT 8000) =====
app_api = FastAPI(title="Forum TP - Backend API", version="2.0")

# Configuration CORS
app_api.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Middleware pour logger
@app_api.middleware("http")
async def log_requests(request: Request, call_next):
    print(f"[API 8000] {request.method} {request.url.path}")
    response = await call_next(request)
    return response

# ===== ROUTES API =====
@app_api.get("/")
async def api_root():
    return {"message": "Forum TP API - Backend sur port 8000"}

@app_api.get("/api/health")
async def health_check():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

@app_api.post("/api/register")
async def register(user_data: UserRegister):
    success, message = db.create_user(user_data.username, user_data.password, user_data.email)
    if success:
        return {"success": True, "message": message}
    raise HTTPException(status_code=400, detail=message)

@app_api.post("/api/login")
async def login(user_data: UserLogin):
    success, result = db.verify_user(user_data.username, user_data.password)
    if success:
        return {
            "success": True,
            "username": result["username"],
            "user_id": result["id"],
            "role": result.get("role", "user")
        }
    raise HTTPException(status_code=401, detail=result)

@app_api.get("/api/users")
async def get_users():
    users = db.get_all_users()
    for user in users:
        user["online"] = user["username"] in manager.active_connections
    return users

@app_api.get("/api/groups")
async def get_groups():
    return db.get_all_groups()

@app_api.get("/api/messages")
async def get_messages(room: str = "general", limit: int = 50):
    return db.get_messages(room=room, limit=limit)

@app_api.get("/api/threads")
async def get_threads(room: str = "general"):
    return db.get_thread_messages(room=room)

# ===== ROUTE CRÉATION GROUPE (CORRIGÉE) =====
@app_api.post("/api/groups")
async def create_group(group_data: GroupCreate, request: Request):
    """Créer un nouveau groupe"""
    username = request.headers.get("X-Username")
    
    print(f"📝 Tentative création groupe par: {username}")
    print(f"📦 Données groupe: {group_data}")
    
    if not username:
        raise HTTPException(status_code=401, detail="Non authentifié - header X-Username manquant")
    
    user = db.get_user_by_username(username)
    if not user:
        raise HTTPException(status_code=401, detail="Utilisateur non trouvé")
    
    if not user.get('approved', False):
        raise HTTPException(status_code=401, detail="Compte non approuvé")
    
    try:
        group = db.create_group(group_data.name, username)
        if "error" in group:
            raise HTTPException(status_code=400, detail=group["error"])
        print(f"✅ Groupe créé: {group}")
        return {"success": True, "group": group}
    except Exception as e:
        print(f"❌ Erreur création groupe: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur création groupe: {str(e)}")

@app_api.post("/api/messages/{message_id}/reply")
async def reply_to_message(message_id: int, reply_data: ReplyCreate, request: Request):
    username = request.headers.get("X-Username")
    if not username:
        raise HTTPException(status_code=401, detail="Non authentifié")
    
    reply, error = db.add_reply(message_id, username, reply_data.content, reply_data.room)
    if error:
        raise HTTPException(status_code=400, detail=error)
    
    await manager.broadcast_to_room(reply_data.room, {
        "type": "new_reply",
        "reply": reply,
        "parent_id": message_id
    })
    
    return {"success": True, "reply": reply}

# ===== ROUTES ADMIN =====
@app_api.get("/api/admin/pending")
async def get_pending_users(request: Request):
    username = request.headers.get("X-Username")
    if not username or not db.is_admin(username):
        raise HTTPException(status_code=403, detail="Accès réservé aux admins")
    return db.get_pending_users()

@app_api.post("/api/admin/users/{action}")
async def manage_user(action: str, user_action: UserAction, request: Request):
    username = request.headers.get("X-Username")
    if not username or not db.is_admin(username):
        raise HTTPException(status_code=403, detail="Accès réservé aux admins")
    
    if action == "approve":
        success, message = db.approve_user(user_action.username)
        if success:
            await manager.send_to_user(user_action.username, {
                "type": "account_approved",
                "username": user_action.username,
                "message": "Votre compte a été approuvé!"
            })
            return {"success": True, "message": message}
        raise HTTPException(status_code=400, detail=message)
    
    elif action == "reject":
        success, message = db.reject_user(user_action.username)
        if success:
            return {"success": True, "message": message}
        raise HTTPException(status_code=400, detail=message)
    
    raise HTTPException(status_code=400, detail="Action invalide")

@app_api.get("/api/admin/stats")
async def get_admin_stats(request: Request):
    username = request.headers.get("X-Username")
    if not username or not db.is_admin(username):
        raise HTTPException(status_code=403, detail="Accès réservé aux admins")
    
    users = db.get_all_users(include_pending=False)
    pending = db.get_pending_users()
    
    return {
        "total_users": len(users),
        "online_users": len(manager.active_connections),
        "pending_users": len(pending),
        "total_messages": len(db._read_file('messages.json')),
        "total_groups": len(db._read_file('groups.json'))
    }

# ===== WEBSOCKET ENDPOINT =====
@app_api.websocket("/ws/{username}")
async def websocket_endpoint(websocket: WebSocket, username: str):
    user = db.get_user_by_username(username)
    if not user or not user.get('approved', False):
        await websocket.close(code=1008, reason="Compte non approuvé")
        return
    
    await manager.connect(websocket, username)
    
    try:
        while True:
            data = await websocket.receive_json()
            message_type = data.get("type")
            
            if message_type == "message":
                content = data.get("content", "").strip()
                room = data.get("room", "general")
                
                if content:
                    message = db.add_message(username, content, room)
                    await manager.broadcast_to_room(room, {
                        "type": "new_message",
                        "message": message
                    })
                    
            elif message_type == "reply":
                parent_id = data.get("parent_id")
                content = data.get("content", "").strip()
                room = data.get("room", "general")
                
                if content and parent_id:
                    reply, error = db.add_reply(parent_id, username, content, room)
                    if not error:
                        await manager.broadcast_to_room(room, {
                            "type": "new_reply",
                            "reply": reply,
                            "parent_id": parent_id
                        })
                        
            elif message_type == "join_room":
                room = data.get("room", "general")
                await manager.join_room(websocket, room)
                
                await manager.broadcast_to_room(room, {
                    "type": "room_notification",
                    "message": f"{username} a rejoint {room}",
                    "room": room,
                    "username": username
                }, exclude=websocket)
                
            elif message_type == "typing":
                room = data.get("room", "general")
                await manager.broadcast_to_room(room, {
                    "type": "user_typing",
                    "username": username,
                    "room": room,
                    "is_typing": data.get("is_typing", False)
                }, exclude=websocket)
                
    except WebSocketDisconnect:
        manager.disconnect(username)
        await manager.broadcast_json({
            "type": "user_status",
            "username": username,
            "online": False,
            "timestamp": datetime.now().isoformat()
        })

# ===== DEUXIÈME APPLICATION - FRONTEND STATIC (PORT 3000) =====
app_front = FastAPI(title="Forum TP - Frontend", version="2.0")

# Middleware pour logger
@app_front.middleware("http")
async def log_frontend_requests(request: Request, call_next):
    print(f"[Front 3000] {request.method} {request.url.path}")
    response = await call_next(request)
    return response

# Servir les fichiers statiques
frontend_path = Path(__file__).parent.parent / "frontend"
print(f"📁 Dossier frontend: {frontend_path}")

if frontend_path.exists():
    @app_front.get("/")
    async def serve_index():
        return FileResponse(frontend_path / "index.html")
    
    @app_front.get("/admin")
    async def serve_admin():
        return FileResponse(frontend_path / "admin.html")
    
    @app_front.get("/style.css")
    async def serve_css():
        return FileResponse(frontend_path / "style.css")
    
    @app_front.get("/script.js")
    async def serve_js():
        return FileResponse(frontend_path / "script.js")
    
    @app_front.get("/{filename:path}")
    async def serve_file(filename: str):
        file_path = frontend_path / filename
        if file_path.exists() and file_path.is_file():
            return FileResponse(file_path)
        return JSONResponse(
            status_code=404,
            content={"error": "File not found", "path": filename}
        )
else:
    print(f"❌ ERREUR: Dossier frontend non trouvé à {frontend_path}")

# ===== FONCTIONS POUR LANCER LES DEUX SERVEURS =====
def run_api():
    print("\n" + "="*60)
    print("🚀 API Backend démarrée sur http://localhost:8000")
    print("="*60)
    uvicorn.run(app_api, host="0.0.0.0", port=8000)

def run_front():
    print("\n" + "="*60)
    print("🎨 Frontend servi sur http://localhost:3000")
    print("="*60)
    uvicorn.run(app_front, host="0.0.0.0", port=3000)

# ===== POINT D'ENTRÉE PRINCIPAL =====
if __name__ == "__main__":
    print("="*60)
    print("🎯 FORUM TP - 2 PORTS")
    print("="*60)
    print("📡 Backend API:    http://localhost:8000")
    print("🌐 Frontend:       http://localhost:3000")
    print("📋 Admin:          http://localhost:3000/admin")
    print("👤 Compte admin:   admin / admin123")
    print("="*60)
    
    thread_api = threading.Thread(target=run_api, daemon=True)
    thread_front = threading.Thread(target=run_front, daemon=True)
    
    try:
        thread_api.start()
        thread_front.start()
        thread_api.join()
        thread_front.join()
    except KeyboardInterrupt:
        print("\n\n👋 Arrêt des serveurs...")
