/**
 * SocketChat room.js
 * Complete real-time messaging client
 */

class SocketChat {
    constructor(roomId, currentUserId, currentUserName) {
        this.roomId = roomId;
        this.currentUserId = currentUserId;
        this.currentUserName = currentUserName;
        this.socket = null;
        this.messageList = null;
        this.messageInput = null;
        this.sendButton = null;
        this.typingIndicator = null;
        this.membersList = null;
        this.isConnected = false;
        this.messageCache = [];
        this.isTyping = false;
        this.typingTimeout = null;
        this.lastSenderId = null;
        this.messageGroupCount = 0;
        
        this.init();
    }
    
    init() {
        // Get DOM elements
        this.messageList = document.querySelector('.message-list');
        this.messageInput = document.querySelector('#message-input');
        this.sendButton = document.querySelector('#send-button');
        this.typingIndicator = document.querySelector('.typing-indicator');
        this.membersList = document.querySelector('.members-list');
        this.charCount = document.querySelector('#char-count');
        
        if (!this.messageList || !this.messageInput || !this.sendButton) {
            console.error('Required DOM elements not found');
            return;
        }
        
        // Get session token
        const sessionToken = this.getSessionToken();
        if (!sessionToken) {
            console.error('No session token found');
            return;
        }
        
        // Connect to Socket.IO
        this.connect(sessionToken);
        
        // Setup event listeners
        this.setupEventListeners();
    }
    
    getSessionToken() {
        // Get from meta tag or cookie
        const meta = document.querySelector('meta[name="session-token"]');
        if (meta) {
            return meta.getAttribute('content');
        }
        // Fallback to cookie
        const cookies = document.cookie.split(';');
        for (let cookie of cookies) {
            const [name, value] = cookie.trim().split('=');
            if (name === 'session_token') {
                return value;
            }
        }
        return null;
    }
    
    connect(sessionToken) {
        this.socket = io({
            auth: {
                session_token: sessionToken
            },
            transports: ['websocket', 'polling']
        });
        
        this.socket.on('connect', () => {
            console.log('Connected to server');
            this.isConnected = true;
            this.joinRoom();
        });
        
        this.socket.on('disconnect', () => {
            console.log('Disconnected from server');
            this.isConnected = false;
            this.showSystemMessage('Disconnected from server. Trying to reconnect...', true);
        });
        
        this.socket.on('connect_error', (error) => {
            console.error('Connection error:', error);
            this.showSystemMessage('Connection error. Please refresh the page.', true);
        });
        
        // Socket event handlers
        this.socket.on('connected', (data) => {
            console.log('Connected event:', data);
        });
        
        this.socket.on('chat_history', (messages) => {
            this.renderChatHistory(messages);
        });
        
        this.socket.on('new_message', (message) => {
            this.appendMessage(message);
        });
        
        this.socket.on('system_message', (message) => {
            this.appendSystemMessage(message);
        });
        
        this.socket.on('user_online', (data) => {
            this.updateMemberStatus(data.user_id, true);
        });
        
        this.socket.on('user_offline', (data) => {
            this.updateMemberStatus(data.user_id, false);
            this.appendSystemMessage({
                content: `${data.username} left the room`,
                timestamp: data.timestamp
            });
        });
        
        this.socket.on('online_users', (data) => {
            this.updateOnlineUsers(data.users);
        });
        
        this.socket.on('typing_started', (data) => {
            this.showTypingIndicator(data.username);
        });
        
        this.socket.on('typing_stopped', (data) => {
            this.hideTypingIndicator();
        });
        
        this.socket.on('error', (data) => {
            console.error('Socket error:', data.message);
            this.showSystemMessage(data.message, true);
        });
    }
    
    joinRoom() {
        if (!this.isConnected || !this.roomId) {
            return;
        }
        
        this.socket.emit('join_room', {
            room_id: this.roomId
        });
    }
    
    setupEventListeners() {
        // Send on button click
        this.sendButton.addEventListener('click', () => {
            this.sendMessage();
        });
        
        // Send on Enter key (Shift+Enter for new line)
        this.messageInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this.sendMessage();
            }
        });
        
        // Typing indicator
        this.messageInput.addEventListener('input', () => {
            this.handleTyping();
            this.updateCharCount();
        });
    }
    
    sendMessage() {
        const content = this.messageInput.value.trim();
        
        if (!content || content.length === 0) {
            return;
        }
        
        if (content.length > 512) {
            this.showSystemMessage('Message exceeds 512 character limit.', true);
            return;
        }
        
        // Send message
        this.socket.emit('send_message', {
            room_id: this.roomId,
            content: content
        });
        
        // Clear input
        this.messageInput.value = '';
        this.messageInput.style.height = 'auto';
        this.updateCharCount();
        
        // Stop typing
        if (this.isTyping) {
            this.socket.emit('stop_typing', {
                room_id: this.roomId
            });
            this.isTyping = false;
        }
        
        // Focus input
        this.messageInput.focus();
    }
    
    handleTyping() {
        const content = this.messageInput.value;
        const isTyping = content.length > 0;
        
        if (isTyping !== this.isTyping) {
            this.isTyping = isTyping;
            this.socket.emit('typing', {
                room_id: this.roomId,
                typing: isTyping
            });
        }
        
        // Clear previous timeout
        if (this.typingTimeout) {
            clearTimeout(this.typingTimeout);
        }
        
        // Set timeout to stop typing after 2 seconds of inactivity
        this.typingTimeout = setTimeout(() => {
            if (this.isTyping) {
                this.isTyping = false;
                this.socket.emit('stop_typing', {
                    room_id: this.roomId
                });
            }
        }, 2000);
    }
    
    renderChatHistory(messages) {
        // Clear existing messages
        this.messageList.innerHTML = '';
        
        // Reset grouping
        this.lastSenderId = null;
        this.messageGroupCount = 0;
        
        // Render messages
        messages.forEach((message) => {
            if (message.system) {
                this.appendSystemMessage(message);
            } else {
                this.appendMessage(message);
            }
        });
        
        this.scrollToBottom();
    }
    
    appendMessage(message) {
        const isOwn = message.user_id === this.currentUserId;
        const isSameSender = message.user_id === this.lastSenderId && !isOwn;
        
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${isOwn ? 'message-own' : 'message-other'}`;
        messageDiv.dataset.messageId = message.id;
        
        // Message content wrapper
        const contentWrapper = document.createElement('div');
        contentWrapper.className = 'message-content-wrapper';
        
        // Message header (username for others, only if not grouped)
        if (!isOwn && !isSameSender) {
            const header = document.createElement('div');
            header.className = 'message-header';
            header.textContent = message.sender;
            contentWrapper.appendChild(header);
        }
        
        // Message bubble
        const bubble = document.createElement('div');
        bubble.className = `message-bubble ${isOwn ? 'message-bubble-own' : 'message-bubble-other'}`;
        bubble.textContent = message.content;
        contentWrapper.appendChild(bubble);
        
        // Message timestamp (only if not grouped or if own)
        if (!isSameSender || isOwn) {
            const timestamp = document.createElement('div');
            timestamp.className = 'message-timestamp';
            const date = new Date(message.timestamp);
            timestamp.textContent = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
            contentWrapper.appendChild(timestamp);
        }
        
        messageDiv.appendChild(contentWrapper);
        
        // Update grouping
        if (!isOwn) {
            this.lastSenderId = message.user_id;
            if (!isSameSender) {
                this.messageGroupCount = 0;
            } else {
                this.messageGroupCount++;
            }
        } else {
            this.lastSenderId = null;
            this.messageGroupCount = 0;
        }
        
        this.messageList.appendChild(messageDiv);
        this.scrollToBottom();
    }
    
    appendSystemMessage(message) {
        const messageDiv = document.createElement('div');
        messageDiv.className = 'message-system';
        
        const content = document.createElement('span');
        content.textContent = message.content;
        messageDiv.appendChild(content);
        
        if (message.timestamp) {
            const timestamp = document.createElement('span');
            timestamp.className = 'message-system-timestamp';
            const date = new Date(message.timestamp);
            timestamp.textContent = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
            messageDiv.appendChild(timestamp);
        }
        
        this.messageList.appendChild(messageDiv);
        this.scrollToBottom();
    }
    
    showSystemMessage(text, isError = false) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `message-system ${isError ? 'message-system-error' : ''}`;
        messageDiv.textContent = text;
        this.messageList.appendChild(messageDiv);
        this.scrollToBottom();
        
        // Auto-remove error after 5 seconds
        if (isError) {
            setTimeout(() => {
                if (messageDiv.parentNode) {
                    messageDiv.remove();
                }
            }, 5000);
        }
    }
    
    showTypingIndicator(username) {
        if (!this.typingIndicator) return;
        this.typingIndicator.textContent = `${username} is typing...`;
        this.typingIndicator.style.display = 'block';
        this.scrollToBottom();
    }
    
    hideTypingIndicator() {
        if (!this.typingIndicator) return;
        this.typingIndicator.style.display = 'none';
    }
    
    updateOnlineUsers(users) {
        if (!this.membersList) return;
        
        // Clear existing members (keep header)
        const header = this.membersList.querySelector('.members-header');
        this.membersList.innerHTML = '';
        if (header) {
            this.membersList.appendChild(header);
        }
        
        // Add online users
        users.forEach(user => {
            const memberDiv = document.createElement('div');
            memberDiv.className = 'member-item';
            memberDiv.dataset.userId = user.id;
            
            const statusDot = document.createElement('span');
            statusDot.className = 'status-dot online';
            
            const nameSpan = document.createElement('span');
            nameSpan.textContent = user.name;
            nameSpan.className = 'member-name';
            
            if (user.id === this.currentUserId) {
                const youSpan = document.createElement('span');
                youSpan.className = 'member-badge';
                youSpan.textContent = 'you';
                nameSpan.appendChild(youSpan);
            }
            
            memberDiv.appendChild(statusDot);
            memberDiv.appendChild(nameSpan);
            this.membersList.appendChild(memberDiv);
        });
    }
    
    updateMemberStatus(userId, isOnline) {
        if (!this.membersList) return;
        
        const members = this.membersList.querySelectorAll('.member-item');
        members.forEach(member => {
            if (member.dataset.userId === userId.toString()) {
                const dot = member.querySelector('.status-dot');
                if (dot) {
                    dot.className = `status-dot ${isOnline ? 'online' : 'offline'}`;
                }
            }
        });
    }
    
    updateCharCount() {
        if (!this.charCount) return;
        const length = this.messageInput.value.length;
        this.charCount.textContent = length;
        this.charCount.classList.toggle('text-red-600', length > 512);
    }
    
    scrollToBottom() {
        if (this.messageList) {
            this.messageList.scrollTop = this.messageList.scrollHeight;
        }
    }
}

// Initialize when DOM is ready
document.addEventListener('DOMContentLoaded', function() {
    const roomId = document.querySelector('meta[name="room-id"]')?.getAttribute('content');
    const userId = document.querySelector('meta[name="user-id"]')?.getAttribute('content');
    const userName = document.querySelector('meta[name="user-name"]')?.getAttribute('content');
    
    if (roomId && userId && userName) {
        window.chat = new SocketChat(roomId, parseInt(userId), userName);
    } else {
        console.error('Required meta data not found');
    }
});