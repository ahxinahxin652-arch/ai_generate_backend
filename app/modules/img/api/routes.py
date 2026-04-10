import os
import requests
from flask import Blueprint, request, jsonify
from app.extensions import db, celery_app
from app.models.img import Img
from app.utils.alioss_utils import ali_oss

img_bp = Blueprint('img', __name__)
DASHSCOPE_API_KEY = os.getenv("API_KEY")


@img_bp.route('/upload', methods=['POST'])
def upload_images_and_prompt():
    try:
        prompt = request.form.get('prompt', '')
        files = request.files.getlist('files')
        tags = request.form.getlist('tags')

        uploaded_urls = []

        # 1. 遍历上传图片到 OSS
        for file in files:
            if file and file.filename != '':
                file_url = ali_oss.upload_image(file.read(), file.filename)
                if file_url:
                    uploaded_urls.append(file_url)
                else:
                    return jsonify({'success': False, 'message': '部分图片上传云端失败'}), 500

        # 用逗号拼接多个URL，防止超出数据库 String(255) 限制（若极多则建议改库表结构为 Text）
        joined_img_urls = ",".join(uploaded_urls)

        # 2. 创建数据库任务工单
        new_task = Img(
            prompt=prompt,
            img_url=joined_img_urls,
            status='PENDING'
        )
        db.session.add(new_task)
        db.session.commit()

        task_id = new_task.id

        # 3. 将任务推入 Celery，将 tags 和 URLs 传递过去以便 Worker 做替换
        celery_app.send_task(
            "worker.create_wanxiang_img_task",
            args=[task_id, prompt, tags, uploaded_urls]
        )

        return jsonify({
            'success': True,
            'data': {'task_id': task_id}
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': f'系统异常: {str(e)}'}), 500


@img_bp.route('/<int:task_id>', methods=['GET'])
def get_task_status(task_id):
    try:
        task_item = Img.query.get(task_id)
        if not task_item:
            return jsonify({'success': False, 'message': '任务不存在'}), 404

        if task_item.status in ['FAILED', 'SUCCEEDED']:
            return jsonify({'success': True, 'data': task_item.to_dict()}), 200

        wanxiang_task_id = task_item.wanxiang_task_id
        if not wanxiang_task_id:
            return jsonify({'success': True, 'data': task_item.to_dict()}), 200

        headers = {"Authorization": f"Bearer {DASHSCOPE_API_KEY}"}
        api_url = f"https://dashscope.aliyuncs.com/api/v1/tasks/{wanxiang_task_id}"

        response = requests.get(api_url, headers=headers, timeout=10.0)
        response.raise_for_status()
        res_data = response.json()

        wx_status = res_data.get("output", {}).get("task_status")

        if wx_status == 'SUCCEEDED':
            # 👉 【核心修改】根据 wan2.7-image-pro 的响应结构解析图片 URL
            choices = res_data.get("output", {}).get("choices", [])
            if choices and len(choices) > 0:
                content_list = choices[0].get("message", {}).get("content", [])

                # 遍历 content 列表，找到 type 为 image 的那一项
                for item in content_list:
                    if item.get("type") == "image" or "image" in item:
                        result_url = item.get("image")
                        # 将万相生成的图片 URL 上传至OSS
                        # 使用 upload_from_url，并指定存入 images 文件夹
                        my_result_url = ali_oss.upload_from_url(result_url, folder='images')

                        # 增加兜底逻辑：如果转存自己 OSS 成功则用自己的，失败则用通义万相原链接
                        if my_result_url:
                            task_item.result_url = my_result_url
                        else:
                            print("转存 OSS 失败，使用原始万相链接")
                            task_item.result_url = result_url
                        break

            task_item.status = 'SUCCEEDED'
            db.session.commit()

        elif wx_status == 'FAILED':
            task_item.status = 'FAILED'
            db.session.commit()

        elif wx_status == 'RUNNING':
            task_item.status = 'RUNNING'
            db.session.commit()

        return jsonify({'success': True, 'data': task_item.to_dict()}), 200

    except Exception as e:
        print(f"查询任务异常: {str(e)}")
        return jsonify({'success': False, 'message': str(e)}), 500
