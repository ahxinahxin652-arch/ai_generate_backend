from app.extensions import db


class Face(db.Model):
    __tablename__ = 'face'
    id = db.Column(db.Integer, primary_key=True)
    wanxiang_task_id = db.Column(db.String(255), nullable=True)
    age = db.Column(db.Integer, nullable=True, comment='年龄：1-100，如23代表23岁')
    country = db.Column(db.String(255), nullable=True, comment='国籍：如中国')
    hair = db.Column(db.String(255), nullable=True, comment='头发：如长卷发/短直发/齐肩直发')
    hair_color = db.Column(db.String(255), nullable=True, comment='发色：如黑色')
    face_type = db.Column(db.String(255), nullable=True, comment='脸型：如瓜子脸')
    expression = db.Column(db.String(255), nullable=True, comment='面部表情：如微笑')
    dimple = db.Column(db.Integer, nullable=True, comment='酒窝：1-100，参数越大，酒窝越明显')
    sex = db.Column(db.Integer, nullable=False, comment='性别：0-男，1-女')
    eye_color = db.Column(db.String(255), nullable=True, comment='眼睛颜色：如黄色')
    skin = db.Column(db.Integer, nullable=True, comment='皮肤：1-100，参数越大，皮肤越干净')
    skin_color = db.Column(db.String(255), nullable=True, comment='皮肤颜色：如黄色')
    skin_detail = db.Column(db.Integer, nullable=True, comment='皮肤细节：1-100，参数越大，皮肤越细节')
    mole = db.Column(db.Integer, nullable=True, comment='痣：1-100，参数越大，皮肤上的痣越多')
    light_type = db.Column(db.String(255), nullable=True, comment='灯光类型：如主光')
    light_direction = db.Column(db.String(255), nullable=True, comment='灯光方向：如左侧光')
    result_url = db.Column(db.String(255), nullable=True, comment='生成的图片url')
    status = db.Column(db.String(255), nullable=False, comment='任务工单状态')

    def to_dict(self):
        return {
            'id': self.id,
            'wanxiang_task_id': self.wanxiang_task_id,
            'age': self.age,
            'country': self.country,
            'sex': self.sex,
            'hair': self.hair,
            'hair_color': self.hair_color,
            'face_type': self.face_type,
            'expression': self.expression,
            'dimple': self.dimple,
            'eye_color': self.eye_color,
            'skin': self.skin,
            'skin_color': self.skin_color,
            'skin_detail': self.skin_detail,
            'mole': self.mole,
            'light_type': self.light_type,
            'light_direction': self.light_direction,
            'result_url': self.result_url,
            'status': self.status,
        }

    def __repr__(self):
        return f'<Face {self.id}>'
