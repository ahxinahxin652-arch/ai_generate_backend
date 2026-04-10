import os
import requests
from app.extensions import db, celery_app
from app.models.img import Img
from run import app

DASHSCOPE_API_KEY = os.getenv("API_KEY")


@celery_app.task(bind=True, name="worker.create_wanxiang_img_task", max_retries=3)
def create_wanxiang_img_task(self, task_id: int, original_prompt: str, tags: list, uploaded_urls: list):
    print(f"开始消费图文联动任务，内部ID: {task_id}")

    # 【可选逻辑】：你可以保留 prompt 中的 [@标签]，让模型知道哪张图对应哪个角色
    # 如果不需要，也可以在这里把 tag 从 original_prompt 中 replace 掉
    final_prompt = original_prompt

    # 接口地址更新为 image-generation/generation
    url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/image-generation/generation"
    headers = {
        "X-DashScope-Async": "enable",
        "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
        "Content-Type": "application/json"
    }

    # 👉 【核心修改】动态组装 content 数组
    content_list = []

    # 1. 依次推入所有上传的参考图片
    # 注意：传给万相的图片 URL 必须是公网可访问的（你的 OSS 地址没问题）
    for img_url in uploaded_urls:
        content_list.append({"image": img_url})

    # 2. 推入用户的文本提示词
    content_list.append({"text": final_prompt})

    # 构造全新的 Payload
    payload = {
        "model": "wan2.7-image-pro",
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": content_list
                }
            ]
        },
        "parameters": {
            "size": "2K",  # 这里可以根据前端需求动态传入，暂时写死 2K
            "n": 1,
            "watermark": False
        }
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        res_data = response.json()

        wanxiang_task_id = res_data.get("output", {}).get("task_id")

        if not wanxiang_task_id:
            raise Exception(f"万相接口未返回 task_id: {res_data}")

        with app.app_context():
            task_item = db.session.query(Img).get(task_id)
            if task_item:
                task_item.wanxiang_task_id = wanxiang_task_id
                task_item.status = 'PENDING'
                db.session.commit()
                print(f"万相任务创建成功！外部ID: {wanxiang_task_id}")

    except requests.exceptions.RequestException as e:
        print(f"[Error] 请求通义万相 API 失败: {e}")
        retry_delay = 5 ** self.request.retries
        raise self.retry(exc=e, countdown=retry_delay)

    except Exception as e:
        print(f"[Critical Error] 发生不可逆转的错误: {e}")
        with app.app_context():
            task_item = db.session.query(Img).get(task_id)
            if task_item:
                task_item.status = 'FAILED'
                db.session.commit()
        return {"status": "failed", "error": str(e)}
