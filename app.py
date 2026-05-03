from flask import Flask, render_template, request, jsonify
from config import Config
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
import re
import json

# 导入数据库模块
from database import db

# 导入分析引擎
from price_analyzer import PriceAnalyzer

# 导入爬虫
from crawler import ProductCrawler

# 导入提醒模块
from notifier import Notifier

app = Flask(__name__)
app.config.from_object(Config)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/track', methods=['POST'])
def track_product():
    data = request.json
    url = data.get('url')
    email = data.get('email')
    wechat = data.get('wechat')
    
    if not url:
        return jsonify({'error': '请提供商品链接'}), 400
    
    # 解析商品链接，识别平台
    platform = identify_platform(url)
    if not platform:
        return jsonify({'error': '不支持的平台，目前仅支持京东和淘宝'}), 400
    
    # 检查商品是否已存在
    product = db.get_product_by_url(url)
    
    if not product:
        # 创建新商品
        crawler = ProductCrawler(platform)
        product_data = crawler.fetch_product_info(url)
        
        # 如果爬取失败，使用模拟数据
        if not product_data:
            # 生成模拟数据
            product_data = {
                'name': f'{platform}商品 - 模拟数据',
                'price': 999.0,
                'image_url': '',
                'promotion_tags': [],
                'sales_volume': None,
                'description': ''
            }
        
        # 添加商品到数据库
        product_id = db.add_product(
            name=product_data['name'],
            url=url,
            platform=platform,
            current_price=product_data['price'],
            image_url=product_data.get('image_url', ''),
            description=product_data.get('description', '')
        )
        
        # 添加初始价格记录
        db.add_price_history(
            product_id=product_id,
            price=product_data['price'],
            promotion_tags=product_data.get('promotion_tags', []),
            sales_volume=product_data.get('sales_volume')
        )
        
        # 模拟历史价格数据（实际应用中需要从历史数据接口获取）
        db.add_mock_history_data(product_id, product_data['price'])
        
        # 重新获取商品信息
        product = db.get_product_by_id(product_id)
    else:
        # 更新现有商品的价格
        crawler = ProductCrawler(platform)
        product_data = crawler.fetch_product_info(url)
        
        if product_data:
            # 更新商品价格
            db.update_product_price(product['id'], product_data['price'])
            
            # 添加新的价格记录
            db.add_price_history(
                product_id=product['id'],
                price=product_data['price'],
                promotion_tags=product_data.get('promotion_tags', []),
                sales_volume=product_data.get('sales_volume')
            )
            
            # 重新获取商品信息
            product = db.get_product_by_id(product['id'])
    
    # 分析价格
    analyzer = PriceAnalyzer()
    analysis_result = analyzer.analyze_product(product['id'])
    
    # 如果用户提供了联系方式，创建提醒
    if email or wechat:
        db.add_alert(
            product_id=product['id'],
            email=email,
            wechat=wechat,
            target_price=analysis_result.get('suggested_buy_price')
        )
    
    return jsonify({
        'success': True,
        'product': {
            'id': product['id'],
            'name': product['name'],
            'platform': product['platform'],
            'current_price': product['current_price'],
            'image_url': product['image_url']
        },
        'analysis': analysis_result
    })

@app.route('/product/<int:product_id>')
def get_product_detail(product_id):
    product = db.get_product_by_id(product_id)
    
    if not product:
        return jsonify({'error': '商品不存在'}), 404
    
    # 获取价格历史
    price_history = db.get_price_history(product_id, limit=90)
    
    # 分析价格
    analyzer = PriceAnalyzer()
    analysis_result = analyzer.analyze_product(product_id)
    
    # 处理价格历史数据
    processed_history = []
    for ph in price_history:
        # 解析promotion_tags
        promotion_tags = []
        if ph.get('promotion_tags'):
            try:
                promotion_tags = json.loads(ph['promotion_tags'])
            except:
                pass
        
        # 处理timestamp
        timestamp = ph.get('timestamp')
        if timestamp:
            if isinstance(timestamp, str):
                # 尝试解析字符串
                try:
                    timestamp = datetime.strptime(timestamp, '%Y-%m-%d %H:%M:%S')
                except:
                    try:
                        timestamp = datetime.fromisoformat(timestamp)
                    except:
                        pass
        
        processed_history.append({
            'timestamp': timestamp.isoformat() if hasattr(timestamp, 'isoformat') else str(timestamp),
            'price': ph['price'],
            'promotion_tags': promotion_tags,
            'sales_volume': ph.get('sales_volume')
        })
    
    return jsonify({
        'product': {
            'id': product['id'],
            'name': product['name'],
            'url': product['url'],
            'platform': product['platform'],
            'current_price': product['current_price'],
            'image_url': product['image_url'],
            'description': product.get('description', ''),
            'last_updated': product.get('last_updated')
        },
        'price_history': processed_history,
        'analysis': analysis_result
    })

@app.route('/check-alerts', methods=['GET'])
def check_alerts():
    """检查并触发价格提醒"""
    analyzer = PriceAnalyzer()
    notifier = Notifier()
    
    alerts = db.get_active_alerts()
    triggered_alerts = []
    
    for alert in alerts:
        analysis_result = analyzer.analyze_product(alert['product_id'])
        
        if analysis_result.get('is_real_discount', False):
            # 触发提醒
            product = db.get_product_by_id(alert['product_id'])
            
            if product:
                if alert.get('email'):
                    notifier.send_email_alert(
                        alert['email'],
                        product,
                        analysis_result
                    )
                
                if alert.get('wechat'):
                    notifier.send_wechat_alert(
                        alert['wechat'],
                        product,
                        analysis_result
                    )
                
                # 标记提醒为已触发
                db.update_alert_triggered(alert['id'])
                
                triggered_alerts.append({
                    'product': product['name'],
                    'current_price': product['current_price'],
                    'analysis': analysis_result
                })
    
    return jsonify({
        'success': True,
        'triggered_alerts': triggered_alerts,
        'count': len(triggered_alerts)
    })

def identify_platform(url):
    """识别商品平台"""
    if 'jd.com' in url or 'jd.hk' in url:
        return 'jd'
    elif 'taobao.com' in url or 'tmall.com' in url:
        return 'taobao'
    else:
        return None

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
