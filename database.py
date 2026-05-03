import sqlite3
import json
from datetime import datetime, timedelta
from config import Config
import os

class Database:
    """数据库操作类（使用标准sqlite3）"""
    
    def __init__(self, db_path=None):
        if db_path is None:
            basedir = os.path.abspath(os.path.dirname(__file__))
            db_path = os.path.join(basedir, 'price_tracker.db')
        self.db_path = db_path
        self._init_db()
    
    def _get_connection(self):
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _init_db(self):
        """初始化数据库表"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # 创建商品表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS product (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                platform TEXT NOT NULL,
                current_price REAL NOT NULL,
                image_url TEXT,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 创建价格历史表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                price REAL NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                promotion_tags TEXT,
                sales_volume INTEGER,
                FOREIGN KEY (product_id) REFERENCES product (id)
            )
        ''')
        
        # 创建用户提醒表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_alert (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                email TEXT,
                wechat TEXT,
                target_price REAL,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_triggered TIMESTAMP,
                FOREIGN KEY (product_id) REFERENCES product (id)
            )
        ''')
        
        # 创建索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_price_history_product_id ON price_history (product_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_price_history_timestamp ON price_history (timestamp)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_alert_product_id ON user_alert (product_id)')
        
        conn.commit()
        conn.close()
    
    # 商品相关操作
    def get_product_by_url(self, url):
        """根据URL获取商品"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM product WHERE url = ?', (url,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    def get_product_by_id(self, product_id):
        """根据ID获取商品"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM product WHERE id = ?', (product_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    def add_product(self, name, url, platform, current_price, image_url='', description=''):
        """添加新商品"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO product (name, url, platform, current_price, image_url, description)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (name, url, platform, current_price, image_url, description))
        product_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return product_id
    
    def update_product_price(self, product_id, current_price):
        """更新商品价格"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE product 
            SET current_price = ?, last_updated = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (current_price, product_id))
        conn.commit()
        conn.close()
    
    # 价格历史相关操作
    def add_price_history(self, product_id, price, promotion_tags=None, sales_volume=None):
        """添加价格历史记录"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO price_history (product_id, price, promotion_tags, sales_volume)
            VALUES (?, ?, ?, ?)
        ''', (product_id, price, json.dumps(promotion_tags) if promotion_tags else None, sales_volume))
        history_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return history_id
    
    def get_price_history(self, product_id, limit=90):
        """获取商品价格历史"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM price_history 
            WHERE product_id = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
        ''', (product_id, limit))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    def get_price_history_asc(self, product_id, limit=90):
        """获取商品价格历史（升序）"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM price_history 
            WHERE product_id = ? 
            ORDER BY timestamp ASC 
            LIMIT ?
        ''', (product_id, limit))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    # 用户提醒相关操作
    def add_alert(self, product_id, email=None, wechat=None, target_price=None):
        """添加价格提醒"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO user_alert (product_id, email, wechat, target_price, is_active)
            VALUES (?, ?, ?, ?, 1)
        ''', (product_id, email, wechat, target_price))
        alert_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return alert_id
    
    def get_active_alerts(self):
        """获取所有活跃的提醒"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM user_alert WHERE is_active = 1
        ''')
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    def update_alert_triggered(self, alert_id):
        """更新提醒触发时间"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE user_alert 
            SET last_triggered = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (alert_id,))
        conn.commit()
        conn.close()
    
    # 批量操作
    def add_mock_history_data(self, product_id, base_price, days=90):
        """添加模拟历史价格数据（用于演示）"""
        import random
        
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.utcnow()
        
        # 生成过去90天的价格数据
        for i in range(days - 1, -1, -1):
            date = now - timedelta(days=i)
            
            # 模拟价格波动：基础价格的±30%
            price_variation = random.uniform(-0.3, 0.3)
            price = base_price * (1 + price_variation)
            price = round(price, 2)
            
            # 随机生成促销标签
            promotion_tags = []
            if random.random() < 0.3:
                promotion_options = ['限时特惠', '满减活动', '优惠券', '会员专享', '限时秒杀']
                promotion_tags = random.sample(promotion_options, random.randint(1, 2))
            
            # 随机生成销量
            sales_volume = random.randint(100, 1000) if random.random() < 0.7 else None
            
            cursor.execute('''
                INSERT INTO price_history (product_id, price, timestamp, promotion_tags, sales_volume)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                product_id, 
                price, 
                date.strftime('%Y-%m-%d %H:%M:%S'),
                json.dumps(promotion_tags) if promotion_tags else None,
                sales_volume
            ))
        
        conn.commit()
        conn.close()

# 创建全局数据库实例
db = Database()
