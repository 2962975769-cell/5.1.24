from extensions import db
from datetime import datetime

class Product(db.Model):
    """商品模型"""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    url = db.Column(db.String(500), unique=True, nullable=False)
    platform = db.Column(db.String(20), nullable=False)  # 'jd' 或 'taobao'
    current_price = db.Column(db.Float, nullable=False)
    image_url = db.Column(db.String(500))
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关系
    price_history = db.relationship('PriceHistory', backref='product', lazy='dynamic', cascade='all, delete-orphan')
    alerts = db.relationship('UserAlert', backref='product', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Product {self.name}>'

class PriceHistory(db.Model):
    """价格历史模型"""
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    price = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    # 促销信息
    promotion_tags = db.Column(db.Text)  # JSON格式存储促销标签列表
    sales_volume = db.Column(db.Integer)  # 销量
    
    def __repr__(self):
        return f'<PriceHistory {self.product_id}: {self.price} at {self.timestamp}>'

class UserAlert(db.Model):
    """用户提醒模型"""
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    email = db.Column(db.String(100))
    wechat = db.Column(db.String(100))  # 微信openid或Server酱的SCKEY
    target_price = db.Column(db.Float)  # 目标价格，低于此价格触发提醒
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_triggered = db.Column(db.DateTime)  # 上次触发提醒的时间
    
    def __repr__(self):
        return f'<UserAlert {self.product_id}: {self.email or self.wechat}>'
