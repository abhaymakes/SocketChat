from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from datetime import datetime
from app import db
from app.models import Room, RoomMember, Message

room_manager = Blueprint('room_manager', __name__)


@room_manager.route('/')
@login_required
def dashboard():
    # Get all rooms
    rooms = Room.query.all()
    return render_template('dashboard.html', rooms=rooms)


@room_manager.route('/create', methods=['POST'])
@login_required
def create_room():
    room_name = request.form.get('room-name', '').strip()
    
    if not room_name:
        flash('Room name is required.', 'error')
        return redirect(url_for('room_manager.dashboard'))
    
    # Check if room exists
    existing = Room.query.filter_by(room_name=room_name).first()
    if existing:
        flash('A room with this name already exists.', 'error')
        return redirect(url_for('room_manager.dashboard'))
    
    # Create room
    room = Room(
        room_name=room_name,
        creator_id=current_user.id,
        created_at=datetime.utcnow()
    )
    db.session.add(room)
    db.session.commit()
    
    # Add creator as member
    membership = RoomMember(
        user_id=current_user.id,
        room_id=room.id,
        joined_at=datetime.utcnow()
    )
    db.session.add(membership)
    
    # Create system message
    system_msg = Message(
        room_id=room.id,
        user_id=None,
        content=f"Room created by {current_user.name}",
        is_system=True,
        created_at=datetime.utcnow()
    )
    db.session.add(system_msg)
    db.session.commit()
    
    flash(f'Room "{room_name}" created successfully!', 'success')
    return redirect(url_for('room_manager.view_room', room_id=room.id))


@room_manager.route('/<int:room_id>')
@login_required
def view_room(room_id):
    room = Room.query.get_or_404(room_id)
    
    # Check if user is a member
    membership = RoomMember.query.filter_by(user_id=current_user.id, room_id=room_id).first()
    if not membership:
        flash('You are not a member of this room.', 'error')
        return redirect(url_for('room_manager.dashboard'))
    
    # Get messages
    messages = Message.query.filter_by(room_id=room_id)\
        .order_by(Message.created_at.asc())\
        .limit(100).all()
    
    return render_template('room.html', room=room, messages=messages)


@room_manager.route('/join/<int:room_id>', methods=['POST'])
@login_required
def join_room_route(room_id):
    room = Room.query.get_or_404(room_id)
    
    # Check if already a member
    existing = RoomMember.query.filter_by(user_id=current_user.id, room_id=room_id).first()
    if existing:
        flash('You are already a member of this room.', 'info')
        return redirect(url_for('room_manager.view_room', room_id=room_id))
    
    # Add member
    membership = RoomMember(user_id=current_user.id, room_id=room_id, joined_at=datetime.utcnow())
    db.session.add(membership)
    
    # Create system message
    system_msg = Message(
        room_id=room_id,
        user_id=None,
        content=f"{current_user.name} joined the room ",
        is_system=True,
        created_at=datetime.utcnow()
    )
    db.session.add(system_msg)
    db.session.commit()
    
    flash(f'Joined room: {room.room_name}', 'success')
    return redirect(url_for('room_manager.view_room', room_id=room_id))


@room_manager.route('/leave/<int:room_id>', methods=['POST'])
@login_required
def leave_room_route(room_id):
    room = Room.query.get_or_404(room_id)
    
    # Check if creator (can't leave own room)
    if room.creator_id == current_user.id:
        flash('You cannot leave a room you created. Delete it instead.', 'error')
        return redirect(url_for('room_manager.view_room', room_id=room_id))
    
    # Remove member
    membership = RoomMember.query.filter_by(user_id=current_user.id, room_id=room_id).first()
    if not membership:
        flash('You are not a member of this room.', 'error')
        return redirect(url_for('room_manager.dashboard'))
    
    db.session.delete(membership)
    
    # Create system message
    system_msg = Message(
        room_id=room_id,
        user_id=None,
        content=f"{current_user.name} left the room",
        is_system=True,
        created_at=datetime.utcnow()
    )
    db.session.add(system_msg)
    db.session.commit()
    
    flash(f'Left room: {room.room_name}', 'info')
    return redirect(url_for('room_manager.dashboard'))


@room_manager.route('/delete/<int:room_id>', methods=['POST'])
@login_required
def delete_room(room_id):
    room = Room.query.get_or_404(room_id)
    
    # Check if user is the creator
    if room.creator_id != current_user.id:
        flash('Only the room creator can delete this room.', 'error')
        return redirect(url_for('room_manager.view_room', room_id=room_id))
    
    room_name = room.room_name
    
    # Delete all messages
    Message.query.filter_by(room_id=room_id).delete()
    
    # Delete all memberships
    RoomMember.query.filter_by(room_id=room_id).delete()
    
    # Delete room
    db.session.delete(room)
    db.session.commit()
    
    flash(f'Room "{room_name}" deleted successfully.', 'success')
    return redirect(url_for('main.dashboard'))