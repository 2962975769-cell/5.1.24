import requests
from bs4 import BeautifulSoup
import re
import json
from config import Config
from datetime import datetime

class ProductCrawler:
    """商品爬虫类"""
    
    def __init__(self, platform):
        self.platform = platform
        self.headers = Config.CRAWLER_HEADERS
    
    def fetch_product_info(self, url):
        """
        获取商品信息
        返回包含商品名称、价格、图片等信息的字典
        """
        try:
            if self.platform == 'jd':
                return self._fetch_jd_product(url)
            elif self.platform == 'taobao':
                return self._fetch_taobao_product(url)
            else:
                return None
        except Exception as e:
            print(f"爬取商品信息失败: {e}")
            return None
    
    def _fetch_jd_product(self, url):
        """
        抓取京东商品信息
        注意：京东有反爬虫机制，实际生产环境可能需要更复杂的处理
        """
        try:
            # 提取商品ID
            sku_match = re.search(r'/(\d+)\.html', url)
            if not sku_match:
                return None
            sku_id = sku_match.group(1)
            
            # 尝试获取商品页面
            response = requests.get(url, headers=self.headers, timeout=10)
            response.encoding = 'utf-8'
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 提取商品名称
            name = ''
            name_elem = soup.find('div', class_='sku-name')
            if name_elem:
                name = name_elem.get_text(strip=True)
            if not name:
                name_elem = soup.find('h1', class_='goods-item-title')
                if name_elem:
                    name = name_elem.get_text(strip=True)
            
            # 提取价格（京东价格通常通过API获取）
            # 这里使用模拟价格，实际应用中需要调用京东价格API
            price = self._get_jd_price(sku_id)
            if not price:
                # 尝试从页面提取
                price_elem = soup.find('span', class_='p-price')
                if price_elem:
                    price_text = price_elem.get_text(strip=True)
                    price_match = re.search(r'[\d.]+', price_text)
                    if price_match:
                        price = float(price_match.group())
            
            # 提取商品图片
            image_url = ''
            img_elem = soup.find('img', id='spec-img')
            if img_elem and img_elem.get('src'):
                image_url = 'https:' + img_elem.get('src') if img_elem.get('src').startswith('//') else img_elem.get('src')
            if not image_url:
                img_elem = soup.find('img', class_='fs-img')
                if img_elem and img_elem.get('data-origin'):
                    image_url = 'https:' + img_elem.get('data-origin')
            
            # 提取促销标签
            promotion_tags = []
            promo_elems = soup.find_all('span', class_='p-promo')
            for elem in promo_elems:
                promo_text = elem.get_text(strip=True)
                if promo_text:
                    promotion_tags.append(promo_text)
            
            # 提取销量（京东销量通常不直接显示）
            sales_volume = None
            
            return {
                'name': name or f'京东商品 {sku_id}',
                'price': price or 0.0,
                'image_url': image_url,
                'promotion_tags': promotion_tags,
                'sales_volume': sales_volume,
                'description': ''
            }
            
        except Exception as e:
            print(f"抓取京东商品失败: {e}")
            return None
    
    def _get_jd_price(self, sku_id):
        """
        获取京东商品价格
        实际应用中需要调用京东价格API
        这里返回None，因为需要更复杂的API调用
        """
        # 京东价格API示例（实际需要认证）
        # price_url = f'https://p.3.cn/prices/mgets?skuIds=J_{sku_id}'
        # try:
        #     response = requests.get(price_url, headers=self.headers, timeout=10)
        #     if response.status_code == 200:
        #         data = response.json()
        #         if data and len(data) > 0:
        #             return float(data[0].get('p', 0))
        # except Exception as e:
        #     print(f"获取京东价格失败: {e}")
        return None
    
    def _fetch_taobao_product(self, url):
        """
        抓取淘宝/天猫商品信息
        注意：淘宝有严格的反爬虫机制，实际生产环境可能需要使用代理或更复杂的处理
        """
        try:
            # 提取商品ID
            id_match = re.search(r'id=(\d+)', url)
            if not id_match:
                return None
            item_id = id_match.group(1)
            
            # 尝试获取商品页面
            response = requests.get(url, headers=self.headers, timeout=10)
            response.encoding = 'utf-8'
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 提取商品名称
            name = ''
            name_elem = soup.find('h1', class_='tb-main-title')
            if name_elem:
                name = name_elem.get_text(strip=True)
            if not name:
                name_elem = soup.find('div', class_='tb-detail-hd')
                if name_elem:
                    h1_elem = name_elem.find('h1')
                    if h1_elem:
                        name = h1_elem.get_text(strip=True)
            
            # 提取价格（淘宝价格通常通过JavaScript变量获取）
            # 这里使用模拟价格，实际应用中需要解析JavaScript
            price = self._get_taobao_price(soup)
            if not price:
                # 尝试从页面提取
                price_elem = soup.find('em', class_='tb-rmb-num')
                if price_elem:
                    price_text = price_elem.get_text(strip=True)
                    price_match = re.search(r'[\d.]+', price_text)
                    if price_match:
                        price = float(price_match.group())
            
            # 提取商品图片
            image_url = ''
            img_elem = soup.find('img', id='J_ImgBooth')
            if img_elem and img_elem.get('src'):
                image_url = 'https:' + img_elem.get('src') if img_elem.get('src').startswith('//') else img_elem.get('src')
            
            # 提取促销标签
            promotion_tags = []
            # 淘宝促销标签通常在特定区域，需要具体分析
            
            # 提取销量
            sales_volume = None
            sales_elem = soup.find('span', class_='tm-count')
            if sales_elem:
                sales_text = sales_elem.get_text(strip=True)
                sales_match = re.search(r'[\d,]+', sales_text)
                if sales_match:
                    try:
                        sales_volume = int(sales_match.group().replace(',', ''))
                    except:
                        pass
            
            return {
                'name': name or f'淘宝商品 {item_id}',
                'price': price or 0.0,
                'image_url': image_url,
                'promotion_tags': promotion_tags,
                'sales_volume': sales_volume,
                'description': ''
            }
            
        except Exception as e:
            print(f"抓取淘宝商品失败: {e}")
            return None
    
    def _get_taobao_price(self, soup):
        """
        从页面中提取淘宝价格
        实际应用中需要解析JavaScript变量
        """
        # 尝试查找script标签中的价格信息
        script_tags = soup.find_all('script')
        for script in script_tags:
            script_content = script.string
            if script_content:
                # 查找价格相关的JavaScript变量
                price_patterns = [
                    r'"price"\s*:\s*["\']?([\d.]+)["\']?',
                    r'"reservePrice"\s*:\s*["\']?([\d.]+)["\']?',
                    r'tb-price\s*=\s*["\']?([\d.]+)["\']?'
                ]
                for pattern in price_patterns:
                    match = re.search(pattern, script_content)
                    if match:
                        try:
                            return float(match.group(1))
                        except:
                            pass
        return None
    
    def fetch_price_history(self, product_id, platform):
        """
        获取商品历史价格数据
        实际应用中需要调用各平台的历史价格API或使用第三方服务
        这里返回None，因为需要更复杂的实现
        """
        return None
