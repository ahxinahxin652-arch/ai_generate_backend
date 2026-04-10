import os
import requests
from flask import Blueprint, request, jsonify
from app import db
from app.extensions import celery_app
from app.models.img3d import Img3D  # 引入你的模型表
from app.utils.alioss_utils import ali_oss

img3d_bp = Blueprint('img3d', __name__)
DASHSCOPE_API_KEY = os.getenv("API_KEY")


@img3d_bp.route('/<int:task_id>', methods=['GET'])
def get_img3d_task(task_id):
    """查询任务状态并解析组图"""
    try:
        task_item = Img3D.query.get(task_id)

        if not task_item:
            return jsonify({'success': False, 'message': '任务不存在'}), 404

        # 如果工单状态已经是终态，直接返回，不再请求大模型
        if task_item.status in ['FAILED', 'SUCCEEDED']:
            return jsonify({'success': True, 'data': task_item.to_dict()}), 200

        wanxiang_task_id = task_item.wanxiang_task_id
        if not wanxiang_task_id:
            return jsonify({'success': True, 'data': task_item.to_dict()}), 200

        headers = {
            "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
            "Content-Type": "application/json"
        }
        api_url = f"https://dashscope.aliyuncs.com/api/v1/tasks/{wanxiang_task_id}"

        try:
            response = requests.get(api_url, headers=headers, timeout=10.0)
            response.raise_for_status()
            res_data = response.json()
        except requests.exceptions.RequestException as e:
            return jsonify({'success': False, 'message': '任务仍在排队中'}), 403

        output = res_data.get("output", {})
        wx_status = output.get("task_status")

        if wx_status == 'RUNNING':
            task_item.status = 'RUNNING'
            db.session.commit()

        elif wx_status == 'SUCCEEDED':
            # ★ 解析万相的多图输出数组
            img_urls = []
            for choice in output.get("choices", []):
                for item in choice.get("message", {}).get("content", []):
                    if item.get("type") == "image":
                        img_urls.append(item.get("image"))

            print(f"组图生成成功，共获取到 {len(img_urls)} 张图片")

            # 循环上传到自己的 OSS（利用已有的 upload_from_url 自动识别后缀）
            my_urls = []
            for url in img_urls:
                my_url = ali_oss.upload_from_url(url, folder='images/3d_views')
                my_urls.append(my_url if my_url else url)  # 如果失败则保留万相原生链接兜底

            # 将多张图片的 URL 用逗号拼接，存入数据库的 result_url 字段
            task_item.result_url = ",".join(my_urls)
            task_item.status = 'SUCCEEDED'
            db.session.commit()

        elif wx_status == 'FAILED':
            print("任务失败：" + output.get("message", "未知错误"))
            task_item.status = 'FAILED'
            task_item.result_url = task_item.img_url  # 失败原图兜底
            db.session.commit()

        return jsonify({'success': True, 'data': task_item.to_dict()}), 200

    except Exception as e:
        return jsonify({'success': False, 'message': f'查询异常: {str(e)}'}), 500


@img3d_bp.route('/upload', methods=['POST'])
def upload_image():
    """上传参考图并派发组图任务"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': '没有文件部分'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': '未选择文件'}), 400

        if file:
            file_url = ali_oss.upload_image(file.read(), file.filename, folder='uploads/refs')
            if not file_url:
                return jsonify({'success': False, 'message': '上传到云端失败'}), 500

            # 统一的三视图 Prompt
            prompt = "高质量角色设计，人物三视图立绘，特征必须与参考图前后完全一致。纯白底色。第一张：人物正面全身立绘；第二张：人物侧面全身立绘；第三张：人物背面全身立绘。"

            new_task = Img3D(
                img_url=file_url,
                prompt=prompt,
                status='PENDING'
            )
            db.session.add(new_task)
            db.session.commit()

            # 将任务推入 Celery 队列
            celery_app.send_task(
                "worker.create_three_view_task",
                args=[new_task.id, file_url, prompt]
            )

            return jsonify({
                'success': True,
                'data': {'task_id': new_task.id}
            }), 200

    except Exception as e:
        print(e)
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500