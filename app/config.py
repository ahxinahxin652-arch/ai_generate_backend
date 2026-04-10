import logging
import os
from dotenv import load_dotenv

# 加载环境变量（如果需要）
load_dotenv()


class Config:
    # 基础配置
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL") or "mysql+pymysql://root:123456@127.0.0.1:3306/ai_generate"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 获取项目根目录，并定义上传文件夹路径
    BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
    # 限制最大上传大小（可选，例如 16MB）
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024

    # 全局配置（非类内）- 建议统一移到 Config 类中，避免混乱
    # 日志配置
    LOG_LEVEL = logging.DEBUG
    LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
