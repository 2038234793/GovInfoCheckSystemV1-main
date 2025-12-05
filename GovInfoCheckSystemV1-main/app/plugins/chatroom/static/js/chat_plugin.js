class ChatClient {
    constructor(socket, nickname) {
        this.socket = socket;
        this.nickname = nickname;
        this.currentRoom = 'general';
        this.rooms = {
            'general': { name: '公共聊天室', messages: [], unread: 0 }
        };
        
        this.elements = {
            chatMessages: document.getElementById('chat-messages'),
            messageInput: document.getElementById('message-input'),
            sendBtn: document.getElementById('send-btn'),
            aiBtn: document.getElementById('ai-btn'),
            onlineUsersContainer: document.getElementById('online-users-container'),
            onlineCountBadge: document.getElementById('online-count-badge'),
            currentChatName: document.getElementById('current-chat-name'),
            currentChatStatus: document.getElementById('current-chat-status'),
            currentChatAvatar: document.getElementById('current-chat-avatar'),
            notification: document.getElementById('notification'),
            notificationMessage: document.getElementById('notification-message')
        };
        
        // Make switchChat globally available for onclick events
        window.switchChat = (roomId, roomName) => this.switchChat(roomId, roomName);
        
        this.initEvents();
        this.initSocket();
    }
    
    initEvents() {
        this.elements.sendBtn.addEventListener('click', () => this.sendMessage());
        this.elements.messageInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.sendMessage();
        });
        this.elements.aiBtn.addEventListener('click', () => {
            const input = this.elements.messageInput;
            if (!input.value.startsWith('@AI ')) {
                input.value = '@AI ' + input.value;
            }
            input.focus();
        });
    }
    
    initSocket() {
        this.socket.on('connect', () => {
            console.log('Connected');
            this.socket.emit('join_room', { nickname: this.nickname });
        });
        
        this.socket.on('message', (data) => {
            // Determine which room this message belongs to
            // If it's a system message or group message, it goes to 'general'
            // If it's a private message, we need to check the sender/receiver
            
            let targetRoom = 'general';
            
            if (data.room && data.room !== 'general') {
                targetRoom = data.room; // Private room ID
                
                // If we don't have this room yet (receiving a DM), create it
                if (!this.rooms[targetRoom]) {
                     // If I am the receiver, the room name should be the sender
                     const otherUser = data.nickname === this.nickname ? data.to_user : data.nickname;
                     this.initPrivateChat(targetRoom, otherUser);
                }
            }
            
            // If message is not for current room, increase unread
            if (targetRoom !== this.currentRoom) {
                 if (this.rooms[targetRoom]) {
                     this.rooms[targetRoom].unread++;
                     this.updateUnreadBadge(targetRoom);
                 }
            } else {
                this.addMessage(data);
            }
            
            // Store message in history
            if (this.rooms[targetRoom]) {
                this.rooms[targetRoom].messages.push(data);
            }
        });
        
        this.socket.on('update_users', (data) => {
            this.updateUsers(data.users);
        });
        
        this.socket.on('history', (data) => {
            if (data.messages) {
                this.rooms['general'].messages = data.messages;
                if (this.currentRoom === 'general') {
                    this.elements.chatMessages.innerHTML = ''; 
                    data.messages.forEach(msg => this.addMessage(msg));
                    this.scrollToBottom();
                }
            }
        });

        // AI Streaming Events
        this.socket.on('ai_stream_chunk', (data) => {
            // AI streaming usually happens in the current active context
            // But we should ideally track which room it belongs to.
            // For now, assuming AI response follows the last user action in current room
            this.appendAiChunk(data);
        });
        
        // Handle private chat init signal
        this.socket.on('private_chat_start', (data) => {
             // data: { room: 'private_x_y', other_user: 'nickname' }
             this.initPrivateChat(data.room, data.other_user);
             this.switchChat(data.room, data.other_user);
        });
    }
    
    initPrivateChat(roomId, userName) {
        if (!this.rooms[roomId]) {
            this.rooms[roomId] = { name: userName, messages: [], unread: 0 };
        }
        // Update UI to highlight or show this user is active?
        // In this design, we click user list to start.
    }

    switchChat(roomId, roomName) {
        this.currentRoom = roomId;
        
        // Update Header
        this.elements.currentChatName.textContent = roomName;
        if (roomId === 'general') {
            this.elements.currentChatStatus.textContent = '在线';
            this.elements.currentChatAvatar.src = "https://ui-avatars.com/api/?name=群聊&background=1A3A5F&color=fff";
        } else {
            this.elements.currentChatStatus.textContent = '私聊中';
            this.elements.currentChatAvatar.src = `https://ui-avatars.com/api/?name=${roomName}&background=0D8ABC&color=fff`;
        }
        
        // Clear messages
        this.elements.chatMessages.innerHTML = '';
        
        // Load history for this room
        if (this.rooms[roomId] && this.rooms[roomId].messages) {
            this.rooms[roomId].messages.forEach(msg => this.addMessage(msg));
        }
        
        // Clear unread
        if (this.rooms[roomId]) {
            this.rooms[roomId].unread = 0;
            this.updateUnreadBadge(roomId); // Logic to remove badge
        }
        
        // Highlight active chat in sidebar (if we had a separate list for active chats)
        document.querySelectorAll('.chat-item').forEach(el => el.classList.remove('bg-card-hover'));
        const activeItem = document.getElementById(`room-${roomId}`);
        if (activeItem) activeItem.classList.add('bg-card-hover');
        
        this.scrollToBottom();
    }
    
    startPrivateChat(userName) {
        if (userName === this.nickname) return; // Can't chat with self
        this.socket.emit('start_private_chat', { to_user: userName });
    }

    sendMessage() {
        const msg = this.elements.messageInput.value.trim();
        if (!msg) return;
        
        this.socket.emit('send_message', {
            nickname: this.nickname,
            message: msg,
            room: this.currentRoom // Send current room ID
        });
        
        this.elements.messageInput.value = '';
    }
    
    updateUsers(users) {
        this.elements.onlineCountBadge.textContent = users.length;
        this.elements.onlineUsersContainer.innerHTML = users.map(user => {
             if (user === this.nickname) return ''; // Don't show self in list to click? Or show but disabled
             
             return `
            <div onclick="window.chatClient.startPrivateChat('${user}')" class="flex items-center space-x-3 p-2 hover:bg-card-hover rounded cursor-pointer transition-colors chat-item">
                <div class="relative">
                    <img src="https://ui-avatars.com/api/?name=${user}&background=1A3A5F&color=fff" class="w-8 h-8 rounded-full">
                    <span class="absolute bottom-0 right-0 w-2 h-2 bg-success rounded-full border border-dark"></span>
                </div>
                <span class="text-sm text-gray-300">${user}</span>
            </div>
        `}).join('');
    }
    
    updateUnreadBadge(roomId) {
         // Visual indicator for unread messages could be implemented here
         // For user list items, we might need to map room IDs to user elements
    }
    
    addMessage(data) {
        // If this is an AI stream start message, create the bubble with ID
        if (data.type === 'ai_stream_start') {
            this.createAiBubble(data);
            return;
        }

        const div = document.createElement('div');
        
        if (data.type === 'system') {
            div.className = 'flex justify-center';
            div.innerHTML = `<span class="text-xs bg-dark text-muted px-3 py-1 rounded-full">${data.content} (${data.time})</span>`;
        } else if (data.type === 'music_card') {
            const cardId = `music-${Date.now()}`;
            div.className = 'flex items-end space-x-3';
            div.id = `msg-${cardId}`;
            
            // Handle cover image
            const coverImg = data.content.cover || data.content.pic || data.content.image || 'https://via.placeholder.com/64';
            
            div.innerHTML = `
                <img src="https://ui-avatars.com/api/?name=Music&background=FF5722&color=fff" class="w-8 h-8 rounded-full">
                <div class="max-w-[70%]">
                    <div class="flex items-center mb-1">
                        <span class="text-xs text-white mr-2">音乐助手</span>
                        <span class="text-xs text-muted">${data.time}</span>
                    </div>
                    <div class="bg-card-hover rounded-t-lg rounded-br-lg p-3 overflow-hidden relative group">
                        <button onclick="document.getElementById('msg-${cardId}').remove()" class="absolute top-2 right-2 text-gray-400 hover:text-white opacity-0 group-hover:opacity-100 transition-opacity">
                            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                            </svg>
                        </button>
                        <div class="flex flex-col gap-3">
                            <div class="flex items-center gap-3">
                                <img src="${coverImg}" class="w-16 h-16 rounded object-cover bg-dark" onerror="this.src='https://via.placeholder.com/64?text=Music'">
                                <div class="flex flex-col overflow-hidden">
                                    <span class="text-sm font-bold text-white truncate" title="${data.content.name}">${data.content.name}</span>
                                    <span class="text-xs text-gray-400 truncate" title="${data.content.singer}">${data.content.singer}</span>
                                </div>
                            </div>
                            <audio controls src="${data.content.url}" class="w-full h-8 rounded opacity-90 hover:opacity-100 transition-opacity"></audio>
                        </div>
                    </div>
                </div>
            `;
        } else if (data.type === 'video_card') {
            const cardId = `video-${Date.now()}`;
            div.className = 'flex items-end space-x-3';
            div.id = `msg-${cardId}`;
            div.innerHTML = `
                <img src="https://ui-avatars.com/api/?name=Movie&background=E91E63&color=fff" class="w-8 h-8 rounded-full">
                <div class="max-w-[80%]">
                    <div class="flex items-center mb-1">
                        <span class="text-xs text-white mr-2">影视助手</span>
                        <span class="text-xs text-muted">${data.time}</span>
                    </div>
                    <div class="bg-card-hover rounded-t-lg rounded-br-lg p-2 overflow-hidden relative group">
                        <button onclick="document.getElementById('msg-${cardId}').remove()" class="absolute top-2 right-2 text-gray-400 hover:text-white z-10 bg-black/50 rounded-full p-1 opacity-0 group-hover:opacity-100 transition-opacity">
                            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                            </svg>
                        </button>
                        <iframe src="${data.content}" width="400" height="400" frameborder="0" allowfullscreen class="rounded bg-black"></iframe>
                    </div>
                </div>
            `;
        } else {
            const isMe = data.nickname === this.nickname;
            if (isMe) {
                div.className = 'flex items-end justify-end space-x-3';
                div.innerHTML = `
                    <div class="max-w-[70%]">
                        <div class="flex justify-end items-center mb-1">
                            <span class="text-xs text-muted">${data.time}</span>
                            <span class="text-xs text-accent ml-2">我</span>
                        </div>
                        <div class="bg-accent rounded-t-lg rounded-bl-lg p-3">
                            <p class="text-sm break-all">${data.content}</p>
                        </div>
                    </div>
                    <img src="https://ui-avatars.com/api/?name=${this.nickname}&background=0D8ABC&color=fff" class="w-8 h-8 rounded-full">
                `;
            } else {
                div.className = 'flex items-end space-x-3';
                div.innerHTML = `
                    <img src="https://ui-avatars.com/api/?name=${data.nickname}&background=1A3A5F&color=fff" class="w-8 h-8 rounded-full">
                    <div class="max-w-[70%]">
                        <div class="flex items-center mb-1">
                            <span class="text-xs text-white mr-2">${data.nickname}</span>
                            <span class="text-xs text-muted">${data.time}</span>
                        </div>
                        <div class="bg-card-hover rounded-t-lg rounded-br-lg p-3">
                            <p class="text-sm break-all">${data.content}</p>
                        </div>
                    </div>
                `;
            }
        }
        
        this.elements.chatMessages.appendChild(div);
        this.scrollToBottom();
    }

    createAiBubble(data) {
        const div = document.createElement('div');
        div.id = `msg-${data.id}`;
        div.className = 'flex items-end space-x-3';
        div.innerHTML = `
            <img src="https://ui-avatars.com/api/?name=AI&background=10B981&color=fff" class="w-8 h-8 rounded-full">
            <div class="max-w-[70%]">
                <div class="flex items-center mb-1">
                    <span class="text-xs text-white mr-2">AI助手</span>
                    <span class="text-xs text-muted">${data.time}</span>
                </div>
                <div class="bg-card-hover rounded-t-lg rounded-br-lg p-3">
                    <p class="text-sm break-all stream-content">正在思考...</p>
                </div>
            </div>
        `;
        this.elements.chatMessages.appendChild(div);
        this.scrollToBottom();
    }

    appendAiChunk(data) {
        const bubble = document.getElementById(`msg-${data.id}`);
        if (bubble) {
            const contentP = bubble.querySelector('.stream-content');
            if (contentP) {
                if (contentP.textContent === '正在思考...') {
                    contentP.textContent = '';
                }
                contentP.textContent += data.content;
                this.scrollToBottom();
            }
        }
    }
    
    updateUsers(users) {
        if (this.elements.onlineCountBadge) {
            this.elements.onlineCountBadge.textContent = users.length;
        }
        if (this.elements.onlineUsersContainer) {
            this.elements.onlineUsersContainer.innerHTML = users.map(user => `
                <div class="flex items-center space-x-3 p-2 hover:bg-card-hover rounded cursor-pointer transition-colors" onclick="window.startPrivateChat('${user}')">
                    <div class="relative">
                        <img src="https://ui-avatars.com/api/?name=${user}&background=1A3A5F&color=fff" class="w-8 h-8 rounded-full">
                        <span class="absolute bottom-0 right-0 w-2 h-2 bg-success rounded-full border border-dark"></span>
                    </div>
                    <span class="text-sm text-gray-300">${user}</span>
                </div>
            `).join('');
        }
        
        // Make startPrivateChat global
        window.startPrivateChat = (user) => {
             if (user === this.nickname) return; // Can't chat with self
             this.socket.emit('start_private_chat', { to_user: user });
        };
    }
    
    scrollToBottom() {
        this.elements.chatMessages.scrollTop = this.elements.chatMessages.scrollHeight;
    }
}

// Init
document.addEventListener('DOMContentLoaded', () => {
    const nickname = document.getElementById('message-input').dataset.nickname;
    // Note: Connecting to namespace /chat
    const socket = io('/chat');
    new ChatClient(socket, nickname);
});
