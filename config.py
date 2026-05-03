import os

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'price-tracker-secret-key'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'price_tracker.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # 爬虫配置
    CRAWLER_HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive'
    }
    
    # 价格分析配置
    PRICE_ANALYSIS_CONFIG = {
        'real_discount_threshold': 0.15,  # 低于近30天均价15%视为真实优惠
        'price_history_days': 90,  # 跟踪90天价格历史
        'promotion_detection_window': 7,  # 促销检测窗口（天）
        'price_drop_sensitivity': 0.05  # 价格变动敏感度5%
    }
    
    # 邮件提醒配置
    EMAIL_CONFIG = {
        'smtp_server': 'smtp.example.com',
        'smtp_port': 587,
        'sender_email': 'your_email@example.com',
        'sender_password': 'your_password',
        'use_tls': True
    }
    
    # 微信提醒配置（使用Server酱等服务）
    WECHAT_CONFIG = {
        'serverchan_key': '',  # Server酱的SCKEY
        'enable': False
    }
