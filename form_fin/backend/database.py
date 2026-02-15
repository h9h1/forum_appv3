import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple

class SimpleDatabase:
    def __init__(self):
        self.data_dir = '.'
        self.users_file = 'users.json'
        self.messages_file = 'messages.json'
        self.groups_file = 'groups.json'
        self.pending_file = 'pending_users.json'
        self.init_database()
    
    def init_database(self):
        """Initialiser tous les fichiers JSON"""
        print("📁 Initialisation de la base de données...")
        
        # Données par défaut
        files = {
            self.users_file: [],
            self.messages_file: [],
            self.groups_file: [
                {"id": 1, "name": "Général", "members": [], "created_at": datetime.now().isoformat()},
                {"id": 2, "name": "Aide", "members": [], "created_at": datetime.now().isoformat()},
                {"id": 3, "name": "Projets", "members": [], "created_at": datetime.now().isoformat()}
            ],
            self.pending_file: []
        }
        
        # Créer les fichiers s'ils n'existent pas
        for filename, default_data in files.items():
            if not os.path.exists(filename):
                self._write_file(filename, default_data)
                print(f"📁 Fichier créé: {filename}")
        
        # Vérifier/Créer l'admin
        self._ensure_admin_exists()
    
    def _ensure_admin_exists(self):
        """S'assurer que le compte admin existe toujours"""
        users = self._read_file(self.users_file)
        
        # Chercher admin
        admin_exists = False
        for user in users:
            if user.get('username') == 'admin':
                admin_exists = True
                print(f"👤 Admin trouvé: {user.get('username')}")
                break
        
        if not admin_exists:
            print("👤 Création du compte admin...")
            
            # Calculer le prochain ID
            next_id = 1
            if users:
                next_id = max(u.get('id', 0) for u in users) + 1
            
            admin_user = {
                "id": next_id,
                "username": "admin",
                "password": "admin123",
                "email": "admin@forum.local",
                "role": "admin",
                "created_at": datetime.now().isoformat(),
                "approved": True,
                "last_seen": None
            }
            
            users.append(admin_user)
            self._write_file(self.users_file, users)
            print("✅ Compte admin créé: admin / admin123")
        else:
            print("✅ Compte admin existant")
    
    def _read_file(self, filename: str):
        """Lire un fichier JSON"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            return []
        except json.JSONDecodeError:
            return []
    
    def _write_file(self, filename: str, data):
        """Écrire dans un fichier JSON"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)
    
    def get_all_users(self, include_pending: bool = False):
        """Récupérer tous les utilisateurs approuvés"""
        users = self._read_file(self.users_file)
        
        if include_pending:
            pending = self._read_file(self.pending_file)
            return users + pending
        
        # Filtrer seulement les approuvés
        approved_users = [u for u in users if u.get('approved', True)]
        
        # Ne pas envoyer les mots de passe
        for user in approved_users:
            user.pop('password', None)
        
        return approved_users
    
    def get_pending_users(self):
        """Récupérer les utilisateurs en attente"""
        pending = self._read_file(self.pending_file)
        for user in pending:
            user.pop('password', None)
        return pending
    
    def get_user_by_username(self, username: str):
        """Récupérer un utilisateur par nom"""
        # Chercher dans users
        users = self._read_file(self.users_file)
        for user in users:
            if user.get('username') == username:
                return user
        
        # Chercher dans pending
        pending = self._read_file(self.pending_file)
        for user in pending:
            if user.get('username') == username:
                return user
        
        return None
    
    def create_user(self, username: str, password: str, email: str = ""):
        """Créer un nouvel utilisateur (en attente d'approbation)"""
        users = self._read_file(self.users_file)
        pending = self._read_file(self.pending_file)
        
        # Vérifier si l'utilisateur existe déjà
        if any(u.get('username') == username for u in users + pending):
            return False, "L'utilisateur existe déjà"
        
        # Calculer le prochain ID
        all_ids = [u.get('id', 0) for u in users + pending]
        next_id = max(all_ids) + 1 if all_ids else 1
        
        new_user = {
            'id': next_id,
            'username': username,
            'password': password,
            'email': email,
            'role': 'user',
            'created_at': datetime.now().isoformat(),
            'approved': False,
            'last_seen': None
        }
        
        pending.append(new_user)
        self._write_file(self.pending_file, pending)
        
        return True, "Compte créé. En attente d'approbation par un administrateur."
    
    def approve_user(self, username: str):
        """Approuver un utilisateur en attente"""
        pending = self._read_file(self.pending_file)
        users = self._read_file(self.users_file)
        
        user_to_approve = None
        for i, user in enumerate(pending):
            if user.get('username') == username:
                user_to_approve = pending.pop(i)
                break
        
        if not user_to_approve:
            return False, "Utilisateur non trouvé en attente"
        
        user_to_approve['approved'] = True
        users.append(user_to_approve)
        
        self._write_file(self.pending_file, pending)
        self._write_file(self.users_file, users)
        
        return True, f"Utilisateur {username} approuvé avec succès"
    
    def reject_user(self, username: str):
        """Rejeter un utilisateur en attente"""
        pending = self._read_file(self.pending_file)
        
        for i, user in enumerate(pending):
            if user.get('username') == username:
                pending.pop(i)
                self._write_file(self.pending_file, pending)
                return True, f"Utilisateur {username} rejeté"
        
        return False, "Utilisateur non trouvé en attente"
    
    def verify_user(self, username: str, password: str):
        """Vérifier les identifiants d'un utilisateur"""
        user = self.get_user_by_username(username)
        
        if not user:
            return False, "Utilisateur non trouvé"
        
        if not user.get('approved', False):
            return False, "Compte en attente d'approbation par un administrateur"
        
        if user.get('password') != password:
            return False, "Mot de passe incorrect"
        
        self.update_user_last_seen(user['id'])
        user_copy = user.copy()
        user_copy.pop('password', None)
        
        return True, user_copy
    
    def update_user_last_seen(self, user_id: int):
        users = self._read_file(self.users_file)
        for user in users:
            if user.get('id') == user_id:
                user['last_seen'] = datetime.now().isoformat()
                break
        self._write_file(self.users_file, users)
    
    def is_admin(self, username: str):
        user = self.get_user_by_username(username)
        return user and user.get('role') == 'admin'
    
    def get_messages(self, room='general', limit=100):
        messages = self._read_file(self.messages_file)
        room_messages = [msg for msg in messages if msg.get('room') == room]
        room_messages.sort(key=lambda x: x.get('timestamp', ''))
        return room_messages[-limit:] if limit else room_messages
    
    def add_message(self, sender: str, content: str, room='general'):
        messages = self._read_file(self.messages_file)
        
        new_message = {
            'id': len(messages) + 1,
            'sender': sender,
            'content': content,
            'room': room,
            'timestamp': datetime.now().isoformat()
        }
        
        messages.append(new_message)
        self._write_file(self.messages_file, messages)
        return new_message
    
    def add_reply(self, parent_id: int, sender: str, content: str, room='general'):
        messages = self._read_file(self.messages_file)
        
        parent_message = None
        for msg in messages:
            if msg.get('id') == parent_id:
                parent_message = msg
                break
        
        if not parent_message:
            return None, "Message parent non trouvé"
        
        reply = {
            'id': len(messages) + 1,
            'parent_id': parent_id,
            'sender': sender,
            'content': content,
            'room': room,
            'timestamp': datetime.now().isoformat(),
            'is_reply': True
        }
        
        messages.append(reply)
        
        if 'reply_count' not in parent_message:
            parent_message['reply_count'] = 0
        parent_message['reply_count'] += 1
        
        self._write_file(self.messages_file, messages)
        return reply, None
    
    def get_replies(self, parent_id: int):
        messages = self._read_file(self.messages_file)
        replies = [msg for msg in messages if msg.get('parent_id') == parent_id]
        replies.sort(key=lambda x: x.get('timestamp', ''))
        return replies
    
    def get_thread_messages(self, room='general'):
        messages = self._read_file(self.messages_file)
        room_messages = [msg for msg in messages if msg.get('room') == room]
        
        threads = []
        for msg in room_messages:
            if 'parent_id' not in msg:
                thread = msg.copy()
                thread['replies'] = self.get_replies(msg['id'])
                threads.append(thread)
        
        threads.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        return threads
    
    def get_all_groups(self):
        groups = self._read_file(self.groups_file)
        return groups
    
    def create_group(self, name: str, creator: str):
        """Créer un nouveau groupe"""
        print(f"📝 Database - Création groupe: {name} par {creator}")
        
        groups = self._read_file(self.groups_file)
        
        # Vérifier si le groupe existe déjà
        for group in groups:
            if group.get('name', '').lower() == name.lower():
                print(f"❌ Groupe déjà existant: {name}")
                return {"error": "Groupe déjà existant"}
        
        # Calculer le prochain ID
        next_id = 1
        if groups:
            next_id = max(g.get('id', 0) for g in groups) + 1
        
        new_group = {
            'id': next_id,
            'name': name,
            'creator': creator,
            'members': [creator],
            'created_at': datetime.now().isoformat()
        }
        
        groups.append(new_group)
        self._write_file(self.groups_file, groups)
        
        print(f"✅ Groupe créé avec ID: {next_id}")
        return new_group

# Instance globale
db = SimpleDatabase()
