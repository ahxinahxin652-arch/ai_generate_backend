import os
import requests
from celery import Celery
from flask import Blueprint, request, jsonify
from app import db
from app.extensions import celery_app
from app.models.task import Task
from app.utils.alioss_utils import ali_oss

task_bp = Blueprint('task', __name__)
# 通义万相API_KEY
DASHSCOPE_API_KEY = os.getenv("API_KEY")


# 查看任务状态
@task_bp.route('/<int:task_id>', methods=['GET'])
def get_courses(task_id):

    """获取课程列表"""
    try:
        task_item = Task.query.get(task_id)

        if not task_item:
            print("任务工单不存在")
            return jsonify({
                'success': False,
                'message': '任务不存在'
            }), 404

        # 如果任务工单状态为FAILED，证明不适合动态化
        if task_item.status == 'FAILED':
            task_item.status = 'FAILED'
            # 失败，返回静态图 + 提示 兜底
            task_item.video_url = task_item.img_url
            db.session.commit()  # 保存到数据库
            return jsonify({
                'success': True,
                'data': task_item.to_dict()
            }), 200

        # 获取任务工单的通义万相ID
        wanxiang_task_id = task_item.wanxiang_task_id
        print("开始查询任务状态："+wanxiang_task_id)
        # 发起异步 cURL 请求，查询通义万相最新状态
        headers = {
            "Authorization": f"Bearer {DASHSCOPE_API_KEY}",
            "Content-Type": "application/json"
        }
        api_url = f"https://dashscope.aliyuncs.com/api/v1/tasks/{wanxiang_task_id}"

        try:
            # 使用同步的 requests 库
            response = requests.get(api_url, headers=headers, timeout=10.0)
            response.raise_for_status()
            res_data = response.json()
        except requests.exceptions.RequestException as e:
            print("网络错误：", e)
            return jsonify({
                'success': False,
                'message': '任务仍在排队中'
            }), 403

        # 解析万相返回结果
        output = res_data.get("output", {})
        wx_status = output.get("task_status")

        # 1. 如果任务正在排队
        if wx_status == 'PENDING':
            print("任务正在排队")

        # 2. 如果任务正在运行
        elif wx_status == 'RUNNING':
            print("任务开始运行")
            # 修改任务工单状态
            task_item.status = 'RUNNING'
            db.session.commit()  # 保存到数据库

        # 3. 如果任务状态成功，打印视频URL
        elif wx_status == 'SUCCEEDED':
            video_url = output.get("video_url")
            print("任务执行成功，视频URL为：" + video_url)
            # 上传视频到自己的OSS，然后将视频地址存入数据库
            my_video_url = ali_oss.upload_from_url(video_url)

            if my_video_url:
                print("成功上传视频到OSS：" + my_video_url)
                task_item.video_url = my_video_url
            else:
                print("OSS转存失败，保留原始万相链接")
                task_item.video_url = video_url  # 兜底机制

            # 修改任务工单状态
            task_item.status = 'SUCCEEDED'
            db.session.commit()  # 保存到数据库

        # 4. 如果任务失败，返回False
        elif wx_status == 'FAILED':
            print("任务执行失败：" + output.get("message"))
            print("任务执行失败：" + output.get("code"))
            task_item.status = 'FAILED'
            # 失败，返回静态图 + 提示 兜底
            task_item.video_url = task_item.img_url
            db.session.commit()
            # 后面还需要触发兜底机制

        return jsonify({
            'success': True,
            'data': task_item.to_dict()
        }), 200

    except Exception as e:
        print("获取任务 - 异常详情:")
        return jsonify({
            'success': False,
            'message': f'获取课程列表失败: {str(e)}'
        }), 500


# 图片上传接口
@task_bp.route('/upload', methods=['POST'])
def upload_image():
    try:
        # 1. 检查请求中是否有文件
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': '没有文件部分'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': '未选择文件'}), 400

        if file:
            # 2. 生成唯一文件名，防止覆盖
            # 直接将文件流传递给 OSS 工具类
            # file.read() 获取文件字节码
            file_url = ali_oss.upload_image(file.read(), file.filename)

            if not file_url:
                return jsonify({'success': False, 'message': '上传到云端失败'}), 500

            # 上传成功，创建任务工单
            print("图片上传成功")
            new_task = Task(
                img_url=file_url,
                status='PENDING'
            )
            db.session.add(new_task)
            db.session.commit()

            # 创建好的任务工单ID
            task_id = new_task.id

            # 将图生视频任务扔入Celery队列
            celery_app.send_task(
                "worker.create_wanxiang_task",
                args=[task_id, file_url]
            )

            return jsonify({
                'success': True,
                'message': '图片上传成功',
                'data': {
                    'task_id': new_task.id
                }
            }), 200

    except Exception as e:
        db.session.rollback()
        print(e)
        return jsonify({'success': False, 'message': f'上传失败: {str(e)}'}), 500
