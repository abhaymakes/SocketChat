from flask import Blueprint, render_template, url_for
from flask_login import login_required, current_user
from flask_socketio import emit, join_room, leave_room, close_room
from . import socketio
from .models import Room, RoomMember
from app.sockets.helpers import get_online_users_in_room
from . import db

main = Blueprint('main', __name__)

@main.route('/')
def index():
    return render_template('index.html')

@main.route('/dashboard')
@login_required
def dashboard():
    rooms = db.session.scalars(db.select(Room)).all()

    joined_room_ids = {
        membership.room_id
        for membership in current_user.memberships
    }

    joined_rooms = [
        membership.room
        for membership in current_user.memberships
    ]

    member_counts = {room.id: len(room.members) for room in rooms}
    online_counts = {room.id: len(get_online_users_in_room(str(room.id))) for room in rooms}

    return render_template(
        'dashboard.html',
        rooms=rooms,
        joined_rooms=joined_rooms,
        joined_room_ids=joined_room_ids,
        name=current_user.name,
        member_counts=member_counts,   
        online_counts=online_counts,   
    )

@main.route('/profile', methods=['GET'])
@login_required
def profile():
    return render_template('profile.html')

@socketio.on('my_event')
def handle_my_event(data):
    print(f"Received data: {data}")
    emit('response', {'data': 'Message received!', 'original': data})

@socketio.on('math_form_submitted')
def form_data_submission_handle(data):

    num1 = int(data['num1'])
    num2 = int(data['num2'])
    operand = data['operand']

    calculated_result = 0

    if operand == "add":
        calculated_result = num1 + num2
    elif operand == "subtract":
        calculated_result = num1 - num2
    elif operand == "multiply":
        calculated_result = num1 * num2
    elif operand == "divide":
        calculated_result = num1 / num2 if num2 != 0 else "[Cannot divide by zero]"
    else:
        calculated_result = "[An error occurred]"

    response = {'result': calculated_result}
    emit('math_form_response', response)
