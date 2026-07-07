from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_socketio import SocketIO
import os


db = SQLAlchemy()
login_manager = LoginManager()
socketio = SocketIO()

def create_app():

    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    template_dir = os.path.join(root_dir, 'templates')

    app = Flask(__name__, template_folder=template_dir)
    app.config['SECRET_KEY'] = 'mysecretkey'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///socket_chat.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # SESSION_COOKIE_SECURE must be False for local HTTP development, otherwise
    # browsers silently drop the session cookie on every request after login
    # (since the app isn't served over HTTPS), breaking auth entirely.
    app.config['SESSION_COOKIE_SECURE'] = os.environ.get('FLASK_ENV') == 'production'
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    
    socketio.init_app(app, cors_allowed_origins="*")

    from .models import User
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    from .auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')

    from .main import main as main_blueprint
    app.register_blueprint(main_blueprint)

    from .room_manager import room_manager as room_manager_blueprint
    app.register_blueprint(room_manager_blueprint, url_prefix='/room')

    from .security import check_concurrent_login

    app.before_request(check_concurrent_login)

    # Import socket event handlers last, after db/socketio/models are ready,
    # to avoid circular imports (events.py imports db/socketio from this module).
    from app.sockets import events  # noqa: F401

    return app
