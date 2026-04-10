import os

from celery import Celery
from dotenv import load_dotenv
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from flask_socketio import SocketIO

# 强制在此处读取 .env 文件
load_dotenv()

db = SQLAlchemy()
cors = CORS()
socketio = SocketIO(async_mode="eventlet")

BROKER_URL = os.getenv("CELERY_BROKER_URL")
# 合并为一个统一的 celery_app
celery_app = Celery(
    "main_tasks",
    broker=BROKER_URL,
    include=[
        'app.modules.task.services.worker',  # 视频任务模块
        'app.modules.img.services.worker',    # 图片任务模块
        'app.modules.img3d.services.worker',    # 图片3d任务模块
        'app.modules.face.services.worker',    # 捏脸任务模块
    ]
)
