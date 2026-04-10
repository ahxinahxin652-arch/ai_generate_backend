import os
import requests
from celery.exceptions import Retry
from app import db
from app.extensions import celery_app
from app.models.img3d import Img3D  # 确保引入新模型
from run import app

DASHSCOPE_API_KEY = os.getenv("API_KEY")


@celery_app.task(bind=True, name="worker.create_three_view_task", max_retries=3)
def create_three_view_task(self, task_id: int, file_url: str, prompt: str):
    """
    异步调用通义万相-图像生成API
    """
    print(f"开始消费三视图任务，ID: {task_id}")

    # 🌟 调用的是 image-generation 的 API
    url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/image-generation/generation"

    headers = {
        "X-DashScope-Async": "enable",
        "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
        "Content-Type": "application/json"
    }

    # 构造能够让大模型同时识别图片和文字的图文交互 Payload
    payload = {
        "model": "wan2.7-image-pro",
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"image": file_url},  # 参考图输入
                        {"text": prompt}  # 文本限定要求
                    ]
                }
            ]
        },
        "parameters": {
            "enable_sequential": True,  # ★ 开启连贯性（非常关键，保证生成的是同一个角色）
            "n": 3,  # 限定生成 3 张图 (正、侧、背)
            "size": "1024*1024"  # 大小可以按需调整，如 1024*1536
        }
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        res_data = response.json()

        output = res_data.get("output", {})
        wanxiang_task_id = output.get("task_id")

        if not wanxiang_task_id:
            raise Exception(f"万相接口未返回 task_id: {res_data}")

        with app.app_context():
            task_item = db.session.query(Img3D).get(task_id)
            if task_item:
                task_item.wanxiang_task_id = wanxiang_task_id
                task_item.status = 'PENDING'
                db.session.commit()
                print(f"三视图任务派发成功！万相 ID: {wanxiang_task_id}")

    except requests.exceptions.RequestException as e:
        print(f"[Error] 请求通义万相 API 失败: {e}")
        retry_delay = 5 ** self.request.retries
        raise self.retry(exc=e, countdown=retry_delay)

    except Exception as e:
        print(f"[Critical Error] 任务发生错误: {e}")
        with app.app_context():
            task_item = db.session.query(Img3D).get(task_id)
            if task_item:
                task_item.status = 'FAILED'
                db.session.commit()
        return {"status": "failed", "error": str(e)}