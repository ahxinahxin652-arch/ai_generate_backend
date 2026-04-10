from app.extensions import db


class Task(db.Model):
    __tablename__ = 'task'
    id = db.Column(db.Integer, primary_key=True, )
    wanxiang_task_id = db.Column(db.String(255), nullable=True)
    img_url = db.Column(db.String(255), nullable=True)
    video_url = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(2550), nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'wanxiang_task_id': self.wanxiang_task_id,
            'img_url': self.img_url,
            'video_url': self.video_url,
            'status': self.status,
        }

    def __repr__(self):
        return f'<Task {self.id}>'
