import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header
import requests
from config import Config
from datetime import datetime

class Notifier:
    """提醒通知类"""
    
    def __init__(self):
        self.email_config = Config.EMAIL_CONFIG
        self.wechat_config = Config.WECHAT_CONFIG
    
    def send_email_alert(self, to_email, product, analysis_result):
        """
        发送邮件提醒
        """
        if not self.email_config.get('sender_email'):
            print("邮件配置不完整，无法发送邮件")
            return False
        
        try:
            # 创建邮件
            msg = MIMEMultipart()
            msg['From'] = self.email_config['sender_email']
            msg['To'] = to_email
            msg['Subject'] = Header(f'【价格提醒】{product.get("name", "商品")} 出现真实优惠！', 'utf-8')
            
            # 构建邮件内容
            real_discount = analysis_result.get('real_discount_analysis', {})
            buy_advice = analysis_result.get('buy_advice', {})
            
            html_content = f"""
            <html>
            <head>
                <style>
                    body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                    .header {{ background-color: #f8f9fa; padding: 20px; text-align: center; border-radius: 5px; }}
                    .product-info {{ margin: 20px 0; padding: 15px; background-color: #f8f9fa; border-radius: 5px; }}
                    .price-info {{ display: flex; justify-content: space-between; margin: 10px 0; }}
                    .current-price {{ font-size: 24px; color: #e74c3c; font-weight: bold; }}
                    .discount-badge {{ background-color: #e74c3c; color: white; padding: 5px 10px; border-radius: 3px; font-size: 14px; }}
                    .analysis-section {{ margin: 20px 0; }}
                    .analysis-item {{ margin: 10px 0; padding: 10px; border-left: 3px solid #3498db; }}
                    .footer {{ margin-top: 30px; padding: 20px; text-align: center; color: #666; font-size: 12px; }}
                    .buy-button {{ display: inline-block; background-color: #3498db; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px; margin: 10px 0; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h2>🎉 价格提醒通知</h2>
                        <p>您关注的商品出现了真实优惠！</p>
                    </div>
                    
                    <div class="product-info">
                        <h3>{product.get('name', '商品')}</h3>
                        <p><strong>平台：</strong>{'京东' if product.get('platform') == 'jd' else '淘宝/天猫'}</p>
                        
                        <div class="price-info">
                            <div>
                                <p><strong>当前价格：</strong></p>
                                <p class="current-price">¥{product.get('current_price', 0):.2f}</p>
                            </div>
                            <div style="text-align: right;">
                                <p><strong>优惠幅度：</strong></p>
                                <p>
                                    <span class="discount-badge">
                                        优惠 {real_discount.get('discount_percent', 0):.1f}%
                                    </span>
                                </p>
                            </div>
                        </div>
                        
                        <div class="price-info">
                            <div>
                                <p><strong>近30天均价：</strong></p>
                                <p>¥{real_discount.get('avg_30d_price', 0):.2f}</p>
                            </div>
                            <div style="text-align: right;">
                                <p><strong>节省金额：</strong></p>
                                <p style="color: #27ae60; font-weight: bold;">
                                    ¥{real_discount.get('discount_amount', 0):.2f}
                                </p>
                            </div>
                        </div>
                    </div>
                    
                    <div class="analysis-section">
                        <h3>📊 价格分析</h3>
                        
                        <div class="analysis-item">
                            <p><strong>价格健康度评分：</strong>{analysis_result.get('price_health_score', 0)}/100</p>
                        </div>
                        
                        <div class="analysis-item">
                            <p><strong>购买建议：</strong>{buy_advice.get('action', '观望')}</p>
                            <p><strong>建议购买价格：</strong>¥{buy_advice.get('suggested_buy_price', 0):.2f}</p>
                        </div>
                        
                        <div class="analysis-item">
                            <p><strong>分析理由：</strong></p>
                            <ul>
                                {''.join([f'<li>{reason}</li>' for reason in buy_advice.get('reasoning', [])])}
                            </ul>
                        </div>
                    </div>
                    
                    <div style="text-align: center; margin: 20px 0;">
                        <a href="{product.get('url', '#')}" class="buy-button" style="color: white;">立即购买</a>
                    </div>
                    
                    <div class="footer">
                        <p>此邮件由价格跟踪系统自动发送</p>
                        <p>发送时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
                        <p>如需取消提醒，请登录系统管理您的提醒设置</p>
                    </div>
                </div>
            </body>
            </html>
            """
            
            # 添加HTML内容
            msg.attach(MIMEText(html_content, 'html', 'utf-8'))
            
            # 发送邮件
            server = smtplib.SMTP(self.email_config['smtp_server'], self.email_config['smtp_port'])
            if self.email_config.get('use_tls', True):
                server.starttls()
            server.login(self.email_config['sender_email'], self.email_config['sender_password'])
            server.sendmail(self.email_config['sender_email'], [to_email], msg.as_string())
            server.quit()
            
            print(f"邮件提醒已发送至: {to_email}")
            return True
            
        except Exception as e:
            print(f"发送邮件失败: {e}")
            return False
    
    def send_wechat_alert(self, wechat_id, product, analysis_result):
        """
        发送微信提醒
        目前使用Server酱（方糖）服务
        """
        if not self.wechat_config.get('enable', False):
            print("微信提醒未启用")
            return False
        
        try:
            real_discount = analysis_result.get('real_discount_analysis', {})
            buy_advice = analysis_result.get('buy_advice', {})
            
            # 构建消息内容
            title = f"【价格提醒】{product.get('name', '商品')} 优惠{real_discount.get('discount_percent', 0):.1f}%"
            
            content = f"""
## 🎉 价格提醒通知

### 📦 商品信息
- **商品名称**：{product.get('name', '商品')}
- **平台**：{'京东' if product.get('platform') == 'jd' else '淘宝/天猫'}
- **当前价格**：¥{product.get('current_price', 0):.2f}
- **近30天均价**：¥{real_discount.get('avg_30d_price', 0):.2f}

### 💰 优惠信息
- **优惠幅度**：{real_discount.get('discount_percent', 0):.1f}%
- **节省金额**：¥{real_discount.get('discount_amount', 0):.2f}

### 📊 价格分析
- **价格健康度**：{analysis_result.get('price_health_score', 0)}/100
- **购买建议**：{buy_advice.get('action', '观望')}
- **建议购买价格**：¥{buy_advice.get('suggested_buy_price', 0):.2f}

### 🔗 购买链接
[点击查看商品]({product.get('url', '#')})

---
*此消息由价格跟踪系统自动发送*
*发送时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
            
            # 使用Server酱发送
            # 注意：Server酱需要用户自己申请SCKEY
            if self.wechat_config.get('serverchan_key'):
                url = f"https://sctapi.ftqq.com/{self.wechat_config['serverchan_key']}.send"
                data = {
                    'title': title,
                    'desp': content
                }
                
                response = requests.post(url, data=data)
                if response.status_code == 200:
                    print(f"微信提醒已发送至: {wechat_id}")
                    return True
                else:
                    print(f"发送微信提醒失败: {response.text}")
                    return False
            else:
                print("未配置Server酱密钥，无法发送微信提醒")
                return False
                
        except Exception as e:
            print(f"发送微信提醒失败: {e}")
            return False
    
    def send_custom_alert(self, to_email, wechat_id, product, analysis_result):
        """
        发送自定义提醒（邮件和微信）
        """
        email_success = False
        wechat_success = False
        
        if to_email:
            email_success = self.send_email_alert(to_email, product, analysis_result)
        
        if wechat_id:
            wechat_success = self.send_wechat_alert(wechat_id, product, analysis_result)
        
        return email_success or wechat_success
