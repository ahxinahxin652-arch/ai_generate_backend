import os
import tempfile

import oss2
import uuid
from datetime import datetime

import requests
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


class AliOSSUtil:
    def __init__(self):
        # 从环境变量读取配置
        self.access_key_id = os.getenv('ALI_ACCESS_KEY_ID')
        self.access_key_secret = os.getenv('ALI_ACCESS_KEY_SECRET')
        self.endpoint = os.getenv('ALI_OSS_ENDPOINT')
        self.bucket_name = os.getenv('ALI_OSS_BUCKET_NAME')

        # 初始化 Auth 和 Bucket 对象
        self.auth = oss2.Auth(self.access_key_id, self.access_key_secret)
        self.bucket = oss2.Bucket(self.auth, self.endpoint, self.bucket_name)

    def upload_image(self, file_data, original_filename, folder='uploads'):
        """
        上传图片到 OSS
        :param file_data: 文件流或字节数据
        :param original_filename: 原始文件名（用于获取后缀）
        :param folder: OSS 中的文件夹名称
        :return: 上传后的完整 URL
        """
        try:
            # 1. 生成唯一文件名，避免覆盖
            ext = os.path.splitext(original_filename)[1]
            unique_filename = f"{uuid.uuid4().hex}{ext}"

            # 2. 构造 OSS 存储路径 (例如: uploads/2026-04-07/xxxx.jpg)
            date_str = datetime.now().strftime("%Y-%m-%d")
            oss_path = f"{folder}/{date_str}/{unique_filename}"

            # 3. 执行上传
            # put_object 接受 file 对象、bytes 或 string
            self.bucket.put_object(oss_path, file_data)

            # 4. 构造访问 URL
            # 注意：如果 Bucket 是私有的，这个 URL 无法直接打开，需要进行签名
            # 如果是公共读，URL 格式如下：
            file_url = f"https://{self.bucket_name}.{self.endpoint}/{oss_path}"

            return file_url

        except Exception as e:
            print(f"OSS 上传异常: {str(e)}")
            return None

    def upload_from_url(self, source_url, folder='videos'):
        """
        从网络 URL 下载文件到本地临时文件，再上传到 OSS (防内存溢出，且解决 seek 报错)
        """
        temp_file_path = None
        try:
            # 1. 提取后缀名
            base_url = source_url.split('?')[0]
            ext = os.path.splitext(base_url)[1]
            if not ext:
                ext = ".mp4"

            # 2. 生成 OSS 存储路径
            unique_filename = f"{uuid.uuid4().hex}{ext}"
            date_str = datetime.now().strftime("%Y-%m-%d")
            oss_path = f"{folder}/{date_str}/{unique_filename}"

            # 3. 发起流式请求
            response = requests.get(source_url, stream=True, timeout=15.0)
            response.raise_for_status()

            # 🌟 4. 核心修改：将视频流分块写入本地临时文件
            # delete=False 保证我们在手动处理完之前文件不会消失
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as temp_file:
                # 每次读取 8KB 写入磁盘，即使视频有 100MB，内存占用也只有 8KB
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        temp_file.write(chunk)
                temp_file_path = temp_file.name

            # 5. 读取本地临时文件并上传到 OSS (本地文件完美支持 seek)
            with open(temp_file_path, 'rb') as f:
                self.bucket.put_object(oss_path, f)

            # 6. 构造访问 URL
            file_url = f"https://{self.bucket_name}.{self.endpoint}/{oss_path}"
            return file_url

        except Exception as e:
            print(f"OSS 转存视频异常: {str(e)}")
            return None

        finally:
            # 🌟 7. 兜底清理：无论成功还是异常，一定要把临时文件删掉，防止撑爆服务器磁盘
            if temp_file_path and os.path.exists(temp_file_path):
                os.remove(temp_file_path)


# 实例化，方便其他模块直接导入使用
ali_oss = AliOSSUtil()
