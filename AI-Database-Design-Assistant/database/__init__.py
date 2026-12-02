import json
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    requirements = db.Column(db.Text, nullable=False)
    schema = db.Column(db.Text, nullable=False, default="{}")
    exports = db.Column(db.Integer, default=0)
    created = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        s = json.loads(self.schema or "{}")
        return dict(id=self.id, name=self.name, requirements=self.requirements,
                    tables=len(s.get("tables", [])), exports=self.exports,
                    created=self.created.strftime("%Y-%m-%d %H:%M"))
