import re
from datetime import datetime, timedelta
from app.sockets.state import online_users, typing_users


def is_user_online(user_id):
    return user_id in online_users


def get_online_users_in_room(room_id):
    online = []

    for user_id, data in online_users.items():
        if room_id in data['rooms']:
            online.append((user_id, data))

    return online


def clean_expired_typing():
    now = datetime.utcnow()
    expired = []

    for key, timestamp in typing_users.items():
        if now - timestamp > timedelta(seconds=5):
            expired.append(key)
    for key in expired:
        del typing_users[key]

    return expired


def sanitize_message(content):
    content = re.sub(r'<[^>]+>', '', content)
    content = content.strip()

    return content[:512]