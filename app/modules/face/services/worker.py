import os
import requests
from celery.exceptions import Retry
from app import db
from app.extensions import celery_app
from app.models.face import Face
from run import app

DASHSCOPE_API_KEY = os.getenv("API_KEY")


@celery_app.task(bind=True, name="worker.create_face_task", max_retries=3)
def create_face_task(self, task_id: int):
    """异步调用通义万相-文本生成图像API进行捏脸"""
    print(f"开始消费捏脸生成任务，ID: {task_id}")

    with app.app_context():
        task_item = db.session.query(Face).get(task_id)
        if not task_item:
            return {"status": "failed", "error": "任务不存在"}

        # --- 1. 拼接强大的 Prompt 提示词 ---
        gender_str = "女性" if task_item.sex == 1 else "男性"
        age_str = f"{task_item.age}岁的" if task_item.age else ""
        country_str = f"{task_item.country}" if task_item.country else ""

        # 基础面部特征
        face_type_str = f"脸型为{task_item.face_type}，" if task_item.face_type else ""
        expression_str = f"表情{task_item.expression}，" if task_item.expression else "面部自然放松，"

        # 皮肤与细节逻辑转换
        skin_quality = "无瑕疵的完美肌肤" if task_item.skin > 80 else (
            "带有轻微真实毛孔纹理的皮肤" if task_item.skin > 40 else "充满真实质感带有些许雀斑的皮肤")
        detail_level = "8k resolution, raw photo, ultra-detailed, highly realistic" if task_item.skin_detail > 50 else "soft focus, studio portrait"

        # 处理酒窝 (1-100)
        dimple_str = ""
        if task_item.dimple is not None:
            dimple_val = int(task_item.dimple)
            if dimple_val > 70:
                dimple_str = "脸颊带有非常明显迷人的深酒窝，"
            elif dimple_val > 30:
                dimple_str = "笑起来带有浅浅的酒窝，"

        # 处理痣 (1-100)
        mole_str = ""
        if task_item.mole is not None:
            mole_val = int(task_item.mole)
            if mole_val > 70:
                mole_str = "脸部有较多真实自然的痣，增强真实感，"
            elif mole_val > 30:
                mole_str = "脸颊带有一颗精致的美人痣，"
            elif mole_val > 0:
                mole_str = "眼角带有一颗泪痣，"

        # 灯光设计
        light_str = ""
        if task_item.light_type or task_item.light_direction:
            l_type = task_item.light_type or "摄影棚主光"
            l_dir = task_item.light_direction or "从正面"
            light_str = f"灯光布置：{l_type}，{l_dir}打光，营造出绝佳的立体感和光影氛围。"

        prompt = (
            f"高质量逼真肖像摄影，半身像，单人，正面看向镜头。 "
            f"人物特征：一个{age_str}{country_str}{gender_str}，{face_type_str}"
            f"发型为{task_item.hair_color}的{task_item.hair}，"
            f"眼睛颜色为{task_item.eye_color}，"
            f"皮肤颜色为{task_item.skin_color}，皮肤状态为{skin_quality}。 "
            f"面部细节：{expression_str}{dimple_str}{mole_str}五官端正对称。 "
            f"画面要求：极高真实感，人物面部清晰，电影级布景。 "
            f"{light_str} "
            f"画面画质：{detail_level}, masterpiece, best quality, photorealistic."
        )

        # --- 2. API 配置 ---
        url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/image-generation/generation"

        headers = {
            "X-DashScope-Async": "enable",
            "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
            "Content-Type": "application/json"
        }

        # --- 3. Payload 构建 ---
        payload = {
            "model": "wan2.7-image-pro",
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"text": prompt}
                        ]
                    }
                ]
            },
            "parameters": {
                "size": "2K",
                "n": 1,
                "watermark": False,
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

            task_item.wanxiang_task_id = wanxiang_task_id
            db.session.commit()
            print(f"捏脸任务派发成功！万相 ID: {wanxiang_task_id} | 提示词: {prompt}")

        except requests.exceptions.RequestException as e:
            print(f"[Error] 请求通义万相 API 失败: {e}")
            retry_delay = 5 ** self.request.retries
            raise self.retry(exc=e, countdown=retry_delay)

        except Exception as e:
            print(f"[Critical Error] 任务发生错误: {e}")
            task_item.status = 'FAILED'
            db.session.commit()
            return {"status": "failed", "error": str(e)}
