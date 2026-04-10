from app.extensions import db


class Img3D(db.Model):
    __tablename__ = 'img3d'
    id = db.Column(db.Integer, primary_key=True)
    wanxiang_task_id = db.Column(db.String(255), nullable=True)
    prompt = db.Column(db.String(2550), nullable=False)
    img_url = db.Column(db.String(255), nullable=True)
    result_url = db.Column(db.String(2550), nullable=True)
    status = db.Column(db.String(255), nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'wanxiang_task_id': self.wanxiang_task_id,
            'prompt': self.prompt,
            'img_url': self.img_url,
            'result_url': self.result_url,
            'status': self.status,
        }

    def __repr__(self):
        return f'<Img {self.id}>'
