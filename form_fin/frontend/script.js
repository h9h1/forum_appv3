// ===== CONFIGURATION - BACKEND SUR PORT 8000 =====
const BACKEND_HOST = window.location.hostname;
const BACKEND_PORT = '8000';

const API_BASE_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}/api`;
const WS_URL = `ws://${BACKEND_HOST}:${BACKEND_PORT}/ws`;

console.log('🚀 Configuration Forum TP:');
console.log(`📡 API Backend: ${API_BASE_URL}`);
console.log(`🔌 WebSocket: ${WS_URL}`);

// ===== VARIABLES GLOBALES =====
let ws = null;
let currentUser = null;
let currentRoom = 'general';
let currentUserRole = 'user';
let reconnectAttempts = 0;
const MAX_RECONNECT_ATTEMPTS = 5;
let replyingTo = null;
let typingUsers = new Set();

// ===== ÉLÉMENTS DOM =====
const loginScreen = document.getElementById('login-screen');
const mainScreen = document.getElementById('main-screen');
const currentUserSpan = document.getElementById('current-user');
const userRoleSpan = document.getElementById('user-role');
const usersList = document.getElementById('users-list');
const onlineCountSpan = document.getElementById('online-count');
const messagesContainer = document.getElementById('messages-container');
const messageInput = document.getElementById('message-input');
const currentRoomSpan = document.getElementById('current-room');
const notificationBadge = document.getElementById('notification-badge');
const groupsList = document.getElementById('groups-list');
const createGroupBtn = document.getElementById('create-group-btn');
const typingIndicator = document.getElementById('typing-indicator');

// ===== INITIALISATION =====
async function initApp() {
    console.log('🚀 Initialisation du forum...');
    
    if ("Notification" in window && Notification.permission === "default") {
        Notification.requestPermission();
    }
    
    const savedUser = localStorage.getItem('forum_user');
    const savedRole = localStorage.getItem('forum_user_role');
    
    if (savedUser && savedRole) {
        try {
            await connectUser(savedUser, savedRole);
        } catch (error) {
            console.log("Session invalide:", error);
            localStorage.removeItem('forum_user');
            localStorage.removeItem('forum_user_role');
        }
    }
    
    setupEventListeners();
}

// ===== WEBSOCKET =====
function initWebSocket(username) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
    }
    
    const wsFullUrl = `${WS_URL}/${encodeURIComponent(username)}`;
    console.log('🔌 Connexion WebSocket:', wsFullUrl);
    
    ws = new WebSocket(wsFullUrl);
    
    ws.onopen = () => {
        console.log('✅ WebSocket connecté');
        reconnectAttempts = 0;
        joinRoom(currentRoom);
    };
    
    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            handleWebSocketMessage(data);
        } catch (error) {
            console.error('❌ Erreur parsing WebSocket:', error);
        }
    };
    
    ws.onclose = () => {
        console.log('❌ WebSocket déconnecté');
        
        if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS && currentUser) {
            reconnectAttempts++;
            setTimeout(() => {
                if (currentUser) {
                    initWebSocket(currentUser);
                }
            }, 2000 * reconnectAttempts);
        }
    };
}

function sendWebSocketMessage(message) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(message));
    }
}

function handleWebSocketMessage(data) {
    switch (data.type) {
        case 'new_message':
            handleNewMessage(data.message);
            break;
        case 'new_reply':
            handleNewReply(data);
            break;
        case 'user_status':
            updateUserStatus(data.username, data.online);
            break;
        case 'room_notification':
            showRoomNotification(data.message);
            break;
        case 'user_typing':
            handleUserTyping(data.username, data.is_typing);
            break;
    }
}

// ===== AUTHENTIFICATION =====
async function login() {
    const username = document.getElementById('login-username')?.value.trim() || '';
    const password = document.getElementById('login-password')?.value.trim() || '';
    
    if (!username || !password) {
        showAuthMessage('Veuillez remplir tous les champs', 'error');
        return;
    }
    
    try {
        const response = await fetch(`${API_BASE_URL}/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Identifiants incorrects');
        }
        
        const data = await response.json();
        showAuthMessage('Connexion réussie !', 'success');
        await connectUser(data.username, data.role);
        
    } catch (error) {
        showAuthMessage(error.message, 'error');
        console.error('❌ Login error:', error);
    }
}

async function register() {
    const username = document.getElementById('register-username')?.value.trim() || '';
    const password = document.getElementById('register-password')?.value.trim() || '';
    const email = document.getElementById('register-email')?.value.trim() || '';
    
    if (!username || !password) {
        showAuthMessage('Veuillez remplir tous les champs', 'error');
        return;
    }
    
    try {
        const response = await fetch(`${API_BASE_URL}/register`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password, email })
        });
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || "Erreur d'inscription");
        }
        
        const data = await response.json();
        showAuthMessage(data.message, 'success');
        
        document.getElementById('register-username').value = '';
        document.getElementById('register-password').value = '';
        document.getElementById('register-email').value = '';
        
    } catch (error) {
        showAuthMessage(error.message, 'error');
        console.error('❌ Register error:', error);
    }
}

async function connectUser(username, role) {
    currentUser = username;
    currentUserRole = role;
    
    localStorage.setItem('forum_user', username);
    localStorage.setItem('forum_user_role', role);
    
    if (currentUserSpan) currentUserSpan.textContent = username;
    if (userRoleSpan) {
        userRoleSpan.textContent = role === 'admin' ? '(Administrateur)' : '(Utilisateur)';
    }
    
    if (loginScreen) loginScreen.style.display = 'none';
    if (mainScreen) mainScreen.style.display = 'flex';
    
    initWebSocket(username);
    
    await Promise.all([
        loadUsers(),
        loadGroups(),
        loadMessages()
    ]);
}

// ===== API CALLS =====
async function loadUsers() {
    try {
        const response = await fetch(`${API_BASE_URL}/users`);
        if (!response.ok) throw new Error('Erreur chargement utilisateurs');
        
        const users = await response.json();
        updateUsersList(users);
        
    } catch (error) {
        console.error('❌ Erreur chargement utilisateurs:', error);
    }
}

async function loadGroups() {
    try {
        const response = await fetch(`${API_BASE_URL}/groups`);
        if (!response.ok) throw new Error('Erreur chargement groupes');
        
        const groups = await response.json();
        updateGroupsList(groups);
        
    } catch (error) {
        console.error('❌ Erreur chargement groupes:', error);
    }
}

async function loadMessages() {
    try {
        const response = await fetch(`${API_BASE_URL}/threads?room=${currentRoom}`);
        if (!response.ok) throw new Error('Erreur chargement messages');
        
        const threads = await response.json();
        displayThreads(threads);
        
    } catch (error) {
        console.error('❌ Erreur chargement messages:', error);
        messagesContainer.innerHTML = `
            <div class="message-error">
                <i class="fas fa-exclamation-triangle"></i>
                Impossible de charger les messages
            </div>
        `;
    }
}

// ===== CRÉATION DE GROUPE (CORRIGÉE) =====
async function createGroup() {
    console.log('🔍 DEBUG - Début création groupe');
    console.log('   - currentUser:', currentUser);
    console.log('   - API URL:', API_BASE_URL);
    
    if (!currentUser) {
        alert('❌ Vous devez être connecté pour créer un groupe');
        return;
    }
    
    const groupName = prompt('Nom du nouveau groupe:');
    console.log('   - Nom saisi:', groupName);
    
    if (!groupName || groupName.trim() === '') {
        console.log('❌ Annulé: nom vide');
        return;
    }
    
    try {
        console.log('📤 Envoi requête création groupe...');
        const response = await fetch(`${API_BASE_URL}/groups`, {
            method: 'POST',
            headers: { 
                'Content-Type': 'application/json',
                'X-Username': currentUser
            },
            body: JSON.stringify({ name: groupName.trim() })
        });
        
        console.log('📥 Réponse status:', response.status);
        
        if (!response.ok) {
            const errorData = await response.json();
            console.error('❌ Erreur réponse:', errorData);
            throw new Error(errorData.detail || `Erreur HTTP ${response.status}`);
        }
        
        const data = await response.json();
        console.log('✅ Réponse succès:', data);
        
        if (data.success) {
            alert(`✅ Groupe "${groupName}" créé avec succès!`);
            loadGroups();
            // Optionnel: changer automatiquement vers le nouveau groupe
            changeRoom(groupName.trim().toLowerCase());
        } else {
            throw new Error(data.detail || 'Erreur inconnue');
        }
        
    } catch (error) {
        console.error('❌ Erreur création groupe:', error);
        alert('❌ Erreur: ' + error.message);
    }
}

// ===== GESTION DES MESSAGES =====
function sendMessage() {
    const content = messageInput.value.trim();
    
    if (!content || !ws || ws.readyState !== WebSocket.OPEN || !currentUser) {
        return;
    }
    
    sendWebSocketMessage({
        type: 'message',
        content: content,
        room: currentRoom,
        sender: currentUser
    });
    
    addMessageToUI({
        sender: currentUser,
        content: content,
        timestamp: new Date().toISOString()
    });
    
    messageInput.value = '';
    scrollToBottom();
}

function handleNewMessage(message) {
    if (message.room === currentRoom) {
        addMessageToUI(message);
        scrollToBottom();
    }
}

function showReplyInput(messageId, username) {
    hideAllReplyInputs();
    
    const messageElement = document.querySelector(`[data-message-id="${messageId}"]`);
    if (!messageElement) return;
    
    const replyDiv = document.createElement('div');
    replyDiv.className = 'reply-input-container';
    replyDiv.innerHTML = `
        <div class="reply-header">
            <span>Réponse à <strong>${username}</strong></span>
            <button class="cancel-reply" onclick="cancelReply()">
                <i class="fas fa-times"></i>
            </button>
        </div>
        <div class="reply-input-wrapper">
            <input type="text" class="reply-input" data-parent-id="${messageId}">
            <button class="send-reply" onclick="sendReply(${messageId})">
                <i class="fas fa-reply"></i>
            </button>
        </div>
    `;
    
    messageElement.appendChild(replyDiv);
    setTimeout(() => {
        const input = replyDiv.querySelector('.reply-input');
        if (input) input.focus();
    }, 100);
}

function sendReply(parentId) {
    const input = document.querySelector(`.reply-input[data-parent-id="${parentId}"]`);
    if (!input) return;
    
    const content = input.value.trim();
    if (!content) return;
    
    sendWebSocketMessage({
        type: 'reply',
        parent_id: parentId,
        content: content,
        room: currentRoom
    });
    
    addReplyToUI({
        parent_id: parentId,
        sender: currentUser,
        content: content,
        timestamp: new Date().toISOString()
    }, parentId);
    
    input.value = '';
    hideAllReplyInputs();
}

function handleNewReply(data) {
    addReplyToUI(data.reply, data.parent_id);
    updateReplyCount(data.parent_id);
}

function addReplyToUI(reply, parentId) {
    const parentMessage = document.querySelector(`[data-message-id="${parentId}"]`);
    if (!parentMessage) return;
    
    let repliesContainer = parentMessage.querySelector('.replies-container');
    if (!repliesContainer) {
        repliesContainer = document.createElement('div');
        repliesContainer.className = 'replies-container';
        parentMessage.appendChild(repliesContainer);
    }
    
    const replyElement = document.createElement('div');
    replyElement.className = 'reply-item';
    
    const time = new Date(reply.timestamp).toLocaleTimeString([], {
        hour: '2-digit', minute: '2-digit'
    });
    
    replyElement.innerHTML = `
        <div class="reply-content">
            <strong>${reply.sender}</strong>
            <span class="reply-time">${time}</span>
            <p>${escapeHtml(reply.content)}</p>
        </div>
    `;
    
    repliesContainer.appendChild(replyElement);
    updateReplyCount(parentId);
}

// ===== UI UPDATES =====
function updateUsersList(users) {
    if (!usersList) return;
    
    usersList.innerHTML = '';
    
    const onlineUsers = users.filter(u => u.online);
    if (onlineCountSpan) {
        onlineCountSpan.textContent = `(${onlineUsers.length})`;
    }
    
    users.sort((a, b) => {
        if (a.online && !b.online) return -1;
        return a.username.localeCompare(b.username);
    });
    
    users.forEach(user => {
        const li = document.createElement('li');
        li.innerHTML = `
            <span class="online-dot ${user.online ? 'green' : 'grey'}"></span>
            ${user.username}
            ${user.username === currentUser ? ' <span class="you-badge">vous</span>' : ''}
            ${user.role === 'admin' ? ' <i class="fas fa-crown admin-badge"></i>' : ''}
        `;
        usersList.appendChild(li);
    });
}

function updateUserStatus(username, online) {
    loadUsers();
}

function updateGroupsList(groups) {
    if (!groupsList) return;
    
    groupsList.innerHTML = '';
    
    groups.forEach(group => {
        const li = document.createElement('li');
        li.className = 'group-item';
        if (group.name.toLowerCase() === currentRoom) {
            li.classList.add('active');
        }
        li.dataset.room = group.name.toLowerCase();
        li.innerHTML = `<i class="fas fa-hashtag"></i> ${group.name}`;
        li.onclick = () => changeRoom(group.name.toLowerCase());
        groupsList.appendChild(li);
    });
}

function displayThreads(threads) {
    if (!messagesContainer) return;
    
    messagesContainer.innerHTML = '';
    
    if (threads.length === 0) {
        messagesContainer.innerHTML = `
            <div class="no-messages">
                <i class="fas fa-comment-slash"></i>
                Aucune discussion dans cette salle.
            </div>
        `;
        return;
    }
    
    threads.forEach(thread => {
        addMessageToUI(thread);
        if (thread.replies && thread.replies.length > 0) {
            thread.replies.forEach(reply => addMessageToUI(reply));
        }
    });
    
    scrollToBottom();
}

function addMessageToUI(message) {
    if (!messagesContainer) return;
    
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message-item';
    messageDiv.dataset.messageId = message.id || Date.now();
    
    const time = new Date(message.timestamp).toLocaleTimeString([], {
        hour: '2-digit', minute: '2-digit'
    });
    
    const isOwnMessage = message.sender === currentUser;
    const isReply = message.is_reply || message.parent_id;
    
    if (!isReply) {
        messageDiv.innerHTML = `
            <div class="message-header">
                <div class="message-sender">
                    <strong>${message.sender}</strong>
                    ${isOwnMessage ? '<span class="you-badge">vous</span>' : ''}
                </div>
                <div class="message-actions">
                    <span class="message-time">${time}</span>
                    <button class="reply-btn" onclick="showReplyInput(${message.id || Date.now()}, '${message.sender}')">
                        <i class="fas fa-reply"></i>
                    </button>
                </div>
            </div>
            <div class="message-content">${escapeHtml(message.content)}</div>
        `;
        
        messageDiv.style.background = isOwnMessage ? '#e3f2fd' : '#f5f5f5';
        messageDiv.style.borderLeft = `4px solid ${isOwnMessage ? '#2196f3' : '#4caf50'}`;
    } else {
        messageDiv.innerHTML = `
            <div class="reply-content">
                <strong>${message.sender}</strong>
                <span class="reply-time">${time}</span>
                <p>${escapeHtml(message.content)}</p>
            </div>
        `;
        messageDiv.style.marginLeft = '30px';
        messageDiv.style.borderLeft = '2px solid #ddd';
    }
    
    messagesContainer.appendChild(messageDiv);
}

function changeRoom(roomName) {
    currentRoom = roomName;
    if (currentRoomSpan) {
        currentRoomSpan.textContent = roomName.charAt(0).toUpperCase() + roomName.slice(1);
    }
    
    document.querySelectorAll('.group-item').forEach(item => {
        item.classList.remove('active');
    });
    
    const activeItem = document.querySelector(`.group-item[data-room="${roomName}"]`);
    if (activeItem) activeItem.classList.add('active');
    
    joinRoom(roomName);
    loadMessages();
}

function joinRoom(roomName) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        sendWebSocketMessage({ type: 'join_room', room: roomName });
    }
}

// ===== UTILITAIRES =====
function setupEventListeners() {
    if (messageInput) {
        messageInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                sendMessage();
            }
        });
    }
    
    if (createGroupBtn) {
        console.log('🔧 Bouton création groupe attaché');
        createGroupBtn.addEventListener('click', createGroup);
    } else {
        console.error('❌ Bouton création groupe non trouvé!');
    }
}

function showAuthMessage(text, type) {
    const messageDiv = document.getElementById('auth-message');
    if (!messageDiv) return;
    
    messageDiv.textContent = text;
    messageDiv.style.color = type === 'error' ? '#e53e3e' : '#38a169';
    
    setTimeout(() => {
        messageDiv.textContent = '';
    }, 3000);
}

function showRoomNotification(message) {
    if (!messagesContainer) return;
    
    const notificationDiv = document.createElement('div');
    notificationDiv.className = 'room-notification';
    notificationDiv.textContent = message;
    messagesContainer.appendChild(notificationDiv);
    scrollToBottom();
}

function handleUserTyping(username, isTyping) {
    if (username === currentUser || !typingIndicator) return;
    
    if (isTyping) {
        typingUsers.add(username);
    } else {
        typingUsers.delete(username);
    }
    
    if (typingUsers.size > 0) {
        const users = Array.from(typingUsers);
        let text = users.length === 1 ? 
            `${users[0]} est en train d'écrire...` : 
            `${users.length} personnes écrivent...`;
        typingIndicator.textContent = text;
        typingIndicator.style.display = 'block';
    } else {
        typingIndicator.style.display = 'none';
    }
}

function updateReplyCount(messageId) {
    const messageElement = document.querySelector(`[data-message-id="${messageId}"]`);
    if (!messageElement) return;
    
    const replies = messageElement.querySelectorAll('.reply-item');
    const count = replies.length;
    
    let replyCountBadge = messageElement.querySelector('.reply-count');
    if (count > 0) {
        if (!replyCountBadge) {
            replyCountBadge = document.createElement('span');
            replyCountBadge.className = 'reply-count';
            const replyButton = messageElement.querySelector('.reply-btn');
            if (replyButton) replyButton.appendChild(replyCountBadge);
        }
        replyCountBadge.textContent = count;
    } else if (replyCountBadge) {
        replyCountBadge.remove();
    }
}

function hideAllReplyInputs() {
    document.querySelectorAll('.reply-input-container').forEach(el => el.remove());
}

window.cancelReply = hideAllReplyInputs;

function scrollToBottom() {
    if (messagesContainer) {
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function logout() {
    if (ws) ws.close();
    
    currentUser = null;
    localStorage.removeItem('forum_user');
    localStorage.removeItem('forum_user_role');
    
    if (mainScreen) mainScreen.style.display = 'none';
    if (loginScreen) loginScreen.style.display = 'flex';
}

// ===== DÉMARRAGE =====
document.addEventListener('DOMContentLoaded', initApp);
