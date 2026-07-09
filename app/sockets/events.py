from flask import request, session
from flask_socketio import emit, join_room, leave_room
from datetime import datetime
from app import db, socketio
from app.models import User, Room, RoomMember, Message
from app.sockets.state import online_users, typing_users
from app.sockets.helpers import get_online_users_in_room, sanitize_message


def get_current_socket_user():
    user_id = session.get('socket_user_id')
    token = session.get('socket_session_token')

    if not user_id or not token:
        return None

    user = User.query.get(user_id)
    if not user or user.session_token != token:
        return None

    return user


def validate_user_and_room(room_id):
    user = get_current_socket_user()
    if not user:
        return None, None, {'status': 'error', 'message': 'Authentication required'}, 401

    room = Room.query.get(room_id)
    if not room:
        return None, None, {'status': 'error', 'message': 'Room not found'}, 404

    membership = RoomMember.query.filter_by(user_id=user.id, room_id=room_id).first()
    if not membership:
        return None, None, {'status': 'error', 'message': 'You are not a member of this room'}, 403

    return user, room, None, None


@socketio.on('connect')
def handle_connect(auth):
    token = auth.get('session_token') if isinstance(auth, dict) else None

    if not token:
        return False

    user = User.query.filter_by(session_token=token).first()
    if not user:
        return False

    session['socket_user_id'] = user.id
    session['socket_session_token'] = token

    online_users[user.id] = {
        'user': user,
        'rooms': set(),
        'last_seen': datetime.utcnow()
    }
    emit('connected', {'status': 'ok', 'user_id': user.id})
    return True


@socketio.on('disconnect')
def handle_disconnect():
    user = get_current_socket_user()
    if user and user.id in online_users:
        rooms = online_users[user.id]['rooms'].copy()
        for room_id in rooms:
            emit('user_offline', {
                'user_id': user.id,
                'username': user.name,
                'timestamp': datetime.utcnow().isoformat()
            }, room=str(room_id))

        del online_users[user.id]

    if user:
        to_remove = []
        for key in typing_users.keys():
            try:
                user_id_str, _ = key.split(':', 1)
                if user_id_str == str(user.id):
                    to_remove.append(key)
            except ValueError:
                continue
        for key in to_remove:
            del typing_users[key]


@socketio.on('join_room')
def handle_join_room(data):
    if not data or not isinstance(data, dict):
        emit('error', {'message': 'Invalid data format'})
        return
    
    room_id = data.get('room_id')
    if not room_id:
        emit('error', {'message': 'Room ID required'})
        return
    
    try:
        room_id = int(room_id)
    except (ValueError, TypeError):
        emit('error', {'message': 'Invalid room ID format'})
        return
    
    user, room, error, status = validate_user_and_room(room_id)
    if error:
        emit('error', error)
        return
    
    room_str = str(room_id)
    join_room(room_str)
    
    if user.id not in online_users:
        online_users[user.id] = {
            'user': user,
            'rooms': set(),
            'last_seen': datetime.utcnow()
        }
    online_users[user.id]['rooms'].add(room_str)
    
    online_list = get_online_users_in_room(room_str)
    
    emit('online_users', {
        'users': [{'id': uid, 'name': u['user'].name} for uid, u in online_list]
    })
    
    emit('user_online', {
        'user_id': user.id,
        'username': user.name,
        'timestamp': datetime.utcnow().isoformat()
    }, room=room_str, include_self=False)
    
    messages = Message.query.filter_by(room_id=room_id)\
        .order_by(Message.created_at.asc())\
        .limit(100).all()
    
    history = []
    for msg in messages:
        history.append({
            'id': msg.id,
            'room_id': msg.room_id,
            'user_id': msg.user_id,
            'sender': msg.user.name if msg.user else 'System',
            'content': msg.content,
            'timestamp': msg.created_at.isoformat(),
            'system': msg.is_system
        })
    
    emit('chat_history', history)


@socketio.on('leave_room')
def handle_leave_room(data):
    if not data or not isinstance(data, dict):
        emit('error', {'message': 'Invalid data format'})
        return
    
    room_id = data.get('room_id')
    if not room_id:
        emit('error', {'message': 'Room ID required'})
        return
    
    try:
        room_id = int(room_id)
    except (ValueError, TypeError):
        emit('error', {'message': 'Invalid room ID format'})
        return
    
    user, room, error, status = validate_user_and_room(room_id)
    if error:
        emit('error', error)
        return
    
    room_str = str(room_id)
    leave_room(room_str)
    
    if user.id in online_users:
        online_users[user.id]['rooms'].discard(room_str)
        if not online_users[user.id]['rooms']:
            online_users[user.id]['last_seen'] = datetime.utcnow()
    
    emit('left_room', {'status': 'ok'})


@socketio.on('send_message')
def handle_send_message(data):
    if not data or not isinstance(data, dict):
        emit('error', {'message': 'Invalid data format'})
        return
    
    room_id = data.get('room_id')
    content = data.get('content', '').strip()
    
    if not room_id:
        emit('error', {'message': 'Room ID required'})
        return
    
    try:
        room_id = int(room_id)
    except (ValueError, TypeError):
        emit('error', {'message': 'Invalid room ID format'})
        return
    
    user, room, error, status = validate_user_and_room(room_id)
    if error:
        emit('error', error)
        return
    
    if not content or len(content) == 0:
        emit('error', {'message': 'Message cannot be empty'})
        return
    
    if len(content) > 512:
        emit('error', {'message': 'Message exceeds 512 character limit'})
        return
    
    content = sanitize_message(content)
    
    message = Message(
        room_id=room_id,
        user_id=user.id,
        content=content,
        is_system=False,
        created_at=datetime.utcnow()
    )
    db.session.add(message)
    db.session.commit()
    
    payload = {
        'id': message.id,
        'room_id': message.room_id,
        'user_id': message.user_id,
        'sender': user.name,
        'content': message.content,
        'timestamp': message.created_at.isoformat(),
        'system': False
    }
    
    emit('new_message', payload, room=str(room_id))
    
    typing_key = f"{user.id}:{room_id}"
    if typing_key in typing_users:
        del typing_users[typing_key]
        emit('typing_stopped', {
            'user_id': user.id,
            'username': user.name
        }, room=str(room_id), include_self=False)


@socketio.on('typing')
def handle_typing(data):
    if not data or not isinstance(data, dict):
        return
    
    room_id = data.get('room_id')
    is_typing = data.get('typing', False)
    
    if not room_id:
        return
    
    try:
        room_id = int(room_id)
    except (ValueError, TypeError):
        return
    
    user, room, error, status = validate_user_and_room(room_id)
    if error:
        return
    
    typing_key = f"{user.id}:{room_id}"
    room_str = str(room_id)
    
    if is_typing:
        typing_users[typing_key] = datetime.utcnow()
        emit('typing_started', {
            'user_id': user.id,
            'username': user.name
        }, room=room_str, include_self=False)
    else:
        if typing_key in typing_users:
            del typing_users[typing_key]
            emit('typing_stopped', {
                'user_id': user.id,
                'username': user.name
            }, room=room_str, include_self=False)


@socketio.on('stop_typing')
def handle_stop_typing(data):
    if not data or not isinstance(data, dict):
        return
    
    room_id = data.get('room_id')
    
    if not room_id:
        return
    
    try:
        room_id = int(room_id)
    except (ValueError, TypeError):
        return
    
    user, room, error, status = validate_user_and_room(room_id)
    if error:
        return
    
    typing_key = f"{user.id}:{room_id}"
    if typing_key in typing_users:
        del typing_users[typing_key]
        emit('typing_stopped', {
            'user_id': user.id,
            'username': user.name
        }, room=str(room_id), include_self=False)