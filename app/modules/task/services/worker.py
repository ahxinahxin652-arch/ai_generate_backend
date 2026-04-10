import os
import requests
from celery import Celery
from celery.exceptions import Retry

from app import db
from app.extensions import celery_app
from app.models.task import Task
from run import app

# ==================== 1. Worker 配置与初始化 ====================
# 配置 RabbitMQ 作为 Broker
DASHSCOPE_API_KEY = os.getenv("API_KEY")

# 可选：配置 Celery 参数，例如并发数、预取数量等
celery_app.conf.update(
    worker_prefetch_multiplier=1,  # 公平分发，防止某个 worker 囤积过多任务
    task_acks_late=True  # 任务执行成功后才确认，防止进程崩溃导致任务丢失
)


def check_image_is_suitable(file_url: str) -> tuple[bool, str]:
    """
    使用 qwen-vl-plus 校验图片是否适合做 3D 旋转视频
    返回: (是否通过, 失败原因)
    """
    url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
        "Content-Type": "application/json"
    }

    # 这里的 Prompt 扮演审核员的角色
    prompt = (
        "你是一个图片审核员。请判断这张图片是否为纯文字海报、平面排版设计，或者根本没有明确的三维商品主体。"
        "如果是纯文字海报或无法进行3D旋转的平面图，请回复 'REJECT:这是一张平面海报或无主体的图片，无法生成动态展示'。"
        "如果图片中有明确的商品实体（如鞋子、杯子、电子产品等）适合做3D展示，请回复 'PASS'。"
    )

    payload = {
        "model": "qwen-vl-plus",  # 视觉大模型，速度快，成本极低
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": file_url}}
                ]
            }
        ]
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=10)
        response.raise_for_status()
        result_text = response.json()['choices'][0]['message']['content'].strip()

        if result_text.startswith("REJECT"):
            # 提取具体的拒绝理由
            reason = result_text.split(":", 1)[1] if ":" in result_text else "图片不适合生成视频"
            return False, reason
        else:
            return True, ""

    except Exception as e:
        print(f"视觉校验请求异常: {e}")
        # 如果审核接口崩了，默认放行，避免阻断核心业务
        return True, ""


@celery_app.task(bind=True, name="worker.create_wanxiang_task", max_retries=3)
def create_wanxiang_task(self, task_id: int, file_url: str):
    print("开始消费任务")
    # 1. 检测图片是否适用于动态化
    is_suitable, reject_reason = check_image_is_suitable(file_url)

    if not is_suitable:
        print(f"图片审核未通过被拦截，原因：{reject_reason}")
        with app.app_context():
            task_item = db.session.query(Task).get(task_id)
            if task_item:
                task_item.status = 'FAILED'
                # 如果你的数据库模型有 message/error_msg 字段，可以存入 reject_reason 供前端展示
                # task_item.message = reject_reason
                db.session.commit()
        return {"status": "failed", "error": "Image rejected by VLM: " + reject_reason}
    """
    异步调用通义万相的“创建任务”接口
    使用 bind=True 允许我们访问 task 实例本身，以便调用 self.retry()
    """
    url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/video-generation/video-synthesis"

    headers = {
        "X-DashScope-Async": "enable",
        "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "wan2.6-i2v-flash",
        "input": {
            "prompt": "产品特写，放置在隐形展示台上进行360度匀速自转（Turntable shot, 360-degree rotation showcase）。背景带有梦幻的发光动态粒子特效（Glowing "
                      "dynamic particle effects），电影级顶光照明，高画质，保持商品主体结构稳定不变形。",
            "img_url": file_url  # 🌟 直接写在这里，去掉 media 数组
        },
        "parameters": {
            "resolution": "720P",
            "duration": 5,
            "prompt_extend": False,
            "watermark": False
        }
    }

    try:
        # 发起 HTTP POST 请求
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()  # 检查 HTTP 状态码是否为 2xx

        res_data = response.json()

        # 提取通义万相的外部 task_id
        output = res_data.get("output", {})
        wanxiang_task_id = output.get("task_id")

        # 万相任务创建失败
        if not wanxiang_task_id:
            print("通义万相任务创建失败：" + res_data.code)
            raise Exception("万相接口未返回 task_id")

        # 万相任务创建成功，将获取到的万相 ID 写回数据库
        with app.app_context():
            task_item = db.session.query(Task).get(task_id)  # 推荐用这种写法在 Celery 中查数据

            if task_item:
                # 1. 赋值万相 ID
                task_item.wanxiang_task_id = wanxiang_task_id
                # 2. 建议顺便更新状态，表示已经开始 PENDING 排队
                task_item.status = 'PENDING'

                # 3. 提交事务保存到数据库
                db.session.commit()
                print(f"数据库更新成功！内部任务 ID: {task_id}, 万相任务 ID: {wanxiang_task_id}")
            else:
                print(f"严重异常：在数据库中未找到 ID 为 {task_id} 的任务工单")

    except requests.exceptions.RequestException as e:
        print(f"[Error] 请求通义万相 API 失败: {e}")
        # 如果是因为网络抖动或被限流导致失败，触发指数退避重试
        # countdown 参数设置下次重试的等待时间（例如：第 1 次 5 秒，第 2 次 25 秒...）
        retry_delay = 5 ** self.request.retries
        raise self.retry(exc=e, countdown=retry_delay)

    except Exception as e:
        # 针对图片本身严重违规等无法通过重试解决的错误
        print(f"[Critical Error] 发生不可逆转的错误: {e}")
        # 这里可以调用一个数据库操作，直接将工单状态置为 FAILED
        # update_task_status(internal_task_id, status="FAILED", error_msg=str(e))
        return {"status": "failed", "error": str(e)}
