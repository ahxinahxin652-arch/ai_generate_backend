import os
from flask import Flask, jsonify
from flask_cors import CORS
from .extensions import db, cors, socketio
from .config import Config
from .utils.db_utils import ensure_database_exists


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.json.ensure_ascii = False
    ensure_database_exists(app.config["SQLALCHEMY_DATABASE_URI"])
    db.init_app(app)

    # 配置CORS - 使用extensions中初始化的cors对象
    CORS(app,
         resources={r"/api/*": {"origins": "*"}},
         supports_credentials=True,
         allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
         methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])

    socketio.init_app(app, cors_allowed_origins="*")
    with app.app_context():
        db.create_all()

    # 注册任务模块蓝图
    from app.modules.task.api.routes import task_bp
    app.register_blueprint(task_bp, url_prefix="/api/task")

    from app.modules.img.api.routes import img_bp
    app.register_blueprint(img_bp, url_prefix="/api/img")

    from app.modules.img3d.api.routes import img3d_bp
    app.register_blueprint(img3d_bp, url_prefix="/api/img3d")

    from app.modules.face.api.routes import face_bp
    app.register_blueprint(face_bp, url_prefix="/api/face")

    from app.modules.script.api.routes import script_bp
    app.register_blueprint(script_bp, url_prefix="/api/script")

    # 确保上传目录存在
    if not os.path.exists(app.config['UPLOAD_FOLDER']):
        os.makedirs(app.config['UPLOAD_FOLDER'])

    return app
