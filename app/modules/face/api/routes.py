import os
import requests
from flask import Blueprint, request, jsonify
from app import db
from app.extensions import celery_app
from app.models.face import Face
from app.utils.alioss_utils import ali_oss

face_bp = Blueprint('face', __name__)
DASHSCOPE_API_KEY = os.getenv("API_KEY")

@face_bp.route('/generate', methods=['POST'])
def generate_face():
    """接收捏脸参数并派发任务"""
    try:
        data = request.json
        if not data:
            return jsonify({'success': False, 'message': '未提供参数'}), 400

        # 创建任务记录，加入所有新增字段的接收
        new_task = Face(
            age=data.get('age'),
            country=data.get('country'),
            hair=data.get('hair'),
            hair_color=data.get('hair_color'),
            face_type=data.get('face_type'),
            expression=data.get('expression'),
            dimple=int(data.get('dimple', 0)) if data.get('dimple') is not None else 0,
            sex=int(data.get('sex', 1)),
            eye_color=data.get('eye_color'),
            skin=int(data.get('skin', 50)),
            skin_color=data.get('skin_color'),
            skin_detail=int(data.get('skin_detail', 50)),
            mole=int(data.get('mole', 0)) if data.get('mole') is not None else 0,
            light_type=data.get('light_type'),
            light_direction=data.get('light_direction'),
            status='PENDING'
        )
        db.session.add(new_task)
        db.session.commit()

        # 将任务推入 Celery 队列
        celery_app.send_task(
            "worker.create_face_task",
            args=[new_task.id]
        )

        return jsonify({
            'success': True,
            'data': {'task_id': new_task.id}
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500


@face_bp.route('/<int:task_id>', methods=['GET'])
def get_face_task(task_id):
    """查询任务状态并解析生成的图片"""
    try:
        task_item = Face.query.get(task_id)

        if not task_item:
            return jsonify({'success': False, 'message': '任务不存在'}), 404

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

        response = requests.get(api_url, headers=headers, timeout=10.0)
        response.raise_for_status()
        res_data = response.json()

        output = res_data.get("output", {})
        wx_status = output.get("task_status")

        if wx_status == 'RUNNING':
            task_item.status = 'RUNNING'
            db.session.commit()

        elif wx_status == 'SUCCEEDED':
            # 适配 wan2.7-image-pro 的返回结构解析图片
            choices = output.get("choices", [])
            img_url = None

            if choices and len(choices) > 0:
                content = choices[0].get("message", {}).get("content", [])
                for item in content:
                    if item.get("type") == "image":
                        img_url = item.get("image")
                        break

            if img_url:
                # 转存到自己的 OSS
                my_url = ali_oss.upload_from_url(img_url, folder='images/faces')
                task_item.result_url = my_url if my_url else img_url

            task_item.status = 'SUCCEEDED'
            db.session.commit()

        elif wx_status == 'FAILED':
            task_item.status = 'FAILED'
            db.session.commit()

        return jsonify({'success': True, 'data': task_item.to_dict()}), 200

    except Exception as e:
        return jsonify({'success': False, 'message': f'查询异常: {str(e)}'}), 500
