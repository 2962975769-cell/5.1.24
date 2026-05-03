from database import db
from datetime import datetime, timedelta
import statistics
from collections import defaultdict, Counter
from config import Config
import json

class PriceAnalyzer:
    """价格分析引擎"""
    
    def __init__(self):
        self.config = Config.PRICE_ANALYSIS_CONFIG
    
    def analyze_product(self, product_id):
        """
        分析商品价格
        返回包含价格健康度、促销分析、购买建议等信息的字典
        """
        product = db.get_product_by_id(product_id)
        if not product:
            return {'error': '商品不存在'}
        
        # 获取价格历史数据（升序）
        price_history = db.get_price_history_asc(product_id, limit=90)
        
        if len(price_history) < 7:
            # 数据不足，返回基础分析
            return {
                'current_price': product['current_price'],
                'price_health_score': 50,
                'is_real_discount': False,
                'message': '价格历史数据不足，无法进行完整分析',
                'suggested_buy_price': product['current_price'] * 0.9
            }
        
        # 执行各项分析
        analysis = {}
        
        # 1. 基础价格统计
        price_stats = self._calculate_price_statistics(price_history)
        analysis.update(price_stats)
        
        # 2. 价格健康度评分
        health_score = self._calculate_health_score(price_history, product['current_price'])
        analysis['price_health_score'] = health_score
        
        # 3. 促销分析
        promotion_analysis = self._analyze_promotions(price_history)
        analysis.update(promotion_analysis)
        
        # 4. 价格波动分析
        volatility_analysis = self._analyze_volatility(price_history)
        analysis.update(volatility_analysis)
        
        # 5. 真实优惠检测
        real_discount_analysis = self._detect_real_discount(
            product['current_price'], 
            price_history,
            promotion_analysis
        )
        analysis.update(real_discount_analysis)
        
        # 6. 购买建议
        buy_advice = self._generate_buy_advice(
            product['current_price'],
            price_stats,
            health_score,
            real_discount_analysis
        )
        analysis.update(buy_advice)
        
        return analysis
    
    def _calculate_price_statistics(self, price_history):
        """计算价格统计信息"""
        prices = [ph['price'] for ph in price_history]
        
        now = datetime.utcnow()
        days_30_ago = now - timedelta(days=30)
        days_90_ago = now - timedelta(days=90)
        
        # 辅助函数：解析时间戳
        def parse_timestamp(ts):
            if isinstance(ts, str):
                try:
                    return datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')
                except:
                    try:
                        return datetime.fromisoformat(ts)
                    except:
                        return now
            return ts
        
        # 近30天价格
        prices_30d = []
        prices_90d = []
        
        for ph in price_history:
            ts = parse_timestamp(ph.get('timestamp'))
            if ts >= days_30_ago:
                prices_30d.append(ph['price'])
            if ts >= days_90_ago:
                prices_90d.append(ph['price'])
        
        if not prices_30d:
            prices_30d = prices
        if not prices_90d:
            prices_90d = prices
        
        stats = {
            'current_price': price_history[-1]['price'] if price_history else 0,
            'min_price_90d': min(prices_90d) if prices_90d else 0,
            'max_price_90d': max(prices_90d) if prices_90d else 0,
            'avg_price_30d': statistics.mean(prices_30d) if prices_30d else 0,
            'avg_price_90d': statistics.mean(prices_90d) if prices_90d else 0,
            'median_price_90d': statistics.median(prices_90d) if prices_90d else 0,
            'lowest_price_days_ago': self._find_lowest_price_days_ago(price_history),
            'price_history_count': len(price_history)
        }
        
        # 计算当前价格与历史低位的偏离度
        if stats['min_price_90d'] > 0:
            stats['deviation_from_low'] = (stats['current_price'] - stats['min_price_90d']) / stats['min_price_90d'] * 100
        else:
            stats['deviation_from_low'] = 0
        
        return stats
    
    def _find_lowest_price_days_ago(self, price_history):
        """找到历史最低价格是多少天前"""
        if not price_history:
            return None
        
        # 辅助函数：解析时间戳
        def parse_timestamp(ts):
            if isinstance(ts, str):
                try:
                    return datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')
                except:
                    try:
                        return datetime.fromisoformat(ts)
                    except:
                        return datetime.utcnow()
            return ts
        
        min_price = min(ph['price'] for ph in price_history)
        min_price_entries = [ph for ph in price_history if ph['price'] == min_price]
        
        # 取最近的最低价格
        if min_price_entries:
            # 找到时间最近的条目
            latest_min = max(min_price_entries, key=lambda x: parse_timestamp(x.get('timestamp')))
            latest_ts = parse_timestamp(latest_min.get('timestamp'))
            days_ago = (datetime.utcnow() - latest_ts).days
            return days_ago
        
        return None
    
    def _calculate_health_score(self, price_history, current_price):
        """
        计算价格健康度评分（0-100分）
        评分维度：
        1. 历史低位偏离度（权重40%）
        2. 促销频率（权重20%）
        3. 价格稳定性（权重20%）
        4. 近期价格趋势（权重20%）
        """
        if len(price_history) < 7:
            return 50
        
        scores = []
        weights = []
        
        # 1. 历史低位偏离度（越低越好）
        min_price = min(ph['price'] for ph in price_history)
        if min_price > 0:
            deviation = (current_price - min_price) / min_price
            # 偏离度为0时得100分，偏离50%时得0分
            deviation_score = max(0, min(100, 100 - deviation * 200))
            scores.append(deviation_score)
            weights.append(0.4)
        
        # 2. 促销频率（促销越少越健康）
        promotion_count = 0
        for ph in price_history:
            promo_tags = ph.get('promotion_tags')
            if promo_tags and promo_tags != '[]':
                promotion_count += 1
        
        promotion_ratio = promotion_count / len(price_history)
        # 无促销得100分，全是促销得0分
        promotion_score = 100 - promotion_ratio * 100
        scores.append(promotion_score)
        weights.append(0.2)
        
        # 3. 价格稳定性（波动越小越健康）
        prices = [ph['price'] for ph in price_history]
        if len(prices) >= 2:
            try:
                stdev = statistics.stdev(prices)
                mean_price = statistics.mean(prices)
                if mean_price > 0:
                    cv = stdev / mean_price  # 变异系数
                    # 变异系数0得100分，0.5得0分
                    stability_score = max(0, min(100, 100 - cv * 200))
                    scores.append(stability_score)
                    weights.append(0.2)
            except:
                pass
        
        # 4. 近期价格趋势（下降趋势更好）
        if len(price_history) >= 7:
            recent_prices = [ph['price'] for ph in price_history[-7:]]
            older_prices = [ph['price'] for ph in price_history[-14:-7]] if len(price_history) >= 14 else recent_prices
            
            recent_avg = statistics.mean(recent_prices)
            older_avg = statistics.mean(older_prices)
            
            if older_avg > 0:
                trend_ratio = (recent_avg - older_avg) / older_avg
                # 下降10%得100分，上升10%得0分
                trend_score = 50 - trend_ratio * 500
                trend_score = max(0, min(100, trend_score))
                scores.append(trend_score)
                weights.append(0.2)
        
        # 计算加权平均分
        if scores and sum(weights) > 0:
            # 归一化权重
            total_weight = sum(weights)
            normalized_weights = [w / total_weight for w in weights]
            
            weighted_score = sum(s * w for s, w in zip(scores, normalized_weights))
            return round(weighted_score)
        
        return 50
    
    def _analyze_promotions(self, price_history):
        """分析促销策略"""
        if len(price_history) < 7:
            return {
                'promotion_analysis': {
                    'has_promotion': False,
                    'warning': '数据不足，无法分析促销策略'
                }
            }
        
        # 辅助函数：解析时间戳
        def parse_timestamp(ts):
            if isinstance(ts, str):
                try:
                    return datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')
                except:
                    try:
                        return datetime.fromisoformat(ts)
                    except:
                        return datetime.utcnow()
            return ts
        
        promotion_tags = []
        promotion_dates = []
        
        for ph in price_history:
            promo_tags = ph.get('promotion_tags')
            if promo_tags and promo_tags != '[]':
                try:
                    tags = json.loads(promo_tags)
                    promotion_tags.extend(tags)
                    promotion_dates.append(parse_timestamp(ph.get('timestamp')))
                except:
                    pass
        
        # 统计促销频率
        promotion_freq = len(promotion_dates) / len(price_history) if price_history else 0
        
        # 检测"先涨后降"模式
        price_rise_before_drop = self._detect_price_rise_before_drop(price_history)
        
        # 促销标签统计
        tag_counter = Counter(promotion_tags)
        common_tags = tag_counter.most_common(5)
        
        return {
            'promotion_analysis': {
                'has_promotion': len(promotion_tags) > 0,
                'promotion_frequency': promotion_freq,
                'common_promotion_tags': [{'tag': tag, 'count': count} for tag, count in common_tags],
                'price_rise_before_drop': price_rise_before_drop,
                'warning': '检测到先涨后降模式，可能是虚假促销' if price_rise_before_drop else None
            }
        }
    
    def _detect_price_rise_before_drop(self, price_history):
        """
        检测"先涨后降"模式
        检查促销前是否有明显的价格上涨
        """
        if len(price_history) < 14:
            return False
        
        # 辅助函数：解析时间戳
        def parse_timestamp(ts):
            if isinstance(ts, str):
                try:
                    return datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')
                except:
                    try:
                        return datetime.fromisoformat(ts)
                    except:
                        return datetime.utcnow()
            return ts
        
        # 按时间排序
        sorted_history = sorted(price_history, key=lambda x: parse_timestamp(x.get('timestamp')))
        
        # 检查最近的价格变化
        for i in range(7, len(sorted_history)):
            current = sorted_history[i]
            previous = sorted_history[i-7:i]
            
            # 检查是否有促销
            has_promotion = False
            promo_tags = current.get('promotion_tags')
            if promo_tags and promo_tags != '[]':
                has_promotion = True
            
            if has_promotion:
                # 检查促销前7天的价格趋势
                prev_prices = [p['price'] for p in previous]
                if len(prev_prices) >= 2:
                    # 检查是否有明显的价格上涨
                    try:
                        first_half_avg = statistics.mean(prev_prices[:len(prev_prices)//2])
                        second_half_avg = statistics.mean(prev_prices[len(prev_prices)//2:])
                        
                        # 如果促销前价格上涨超过10%，可能是先涨后降
                        if first_half_avg > 0 and (second_half_avg - first_half_avg) / first_half_avg > 0.1:
                            # 同时检查当前价格是否低于上涨后的价格
                            if current['price'] < second_half_avg:
                                return True
                    except:
                        pass
        
        return False
    
    def _analyze_volatility(self, price_history):
        """分析价格波动"""
        if len(price_history) < 7:
            return {
                'volatility_analysis': {
                    'warning': '数据不足，无法分析价格波动'
                }
            }
        
        prices = [ph['price'] for ph in price_history]
        
        # 计算日价格变化
        daily_changes = []
        for i in range(1, len(prices)):
            if prices[i-1] > 0:
                change = (prices[i] - prices[i-1]) / prices[i-1] * 100
                daily_changes.append(change)
        
        # 统计价格波动特征
        if daily_changes:
            avg_change = statistics.mean(daily_changes)
            max_rise = max(daily_changes) if daily_changes else 0
            max_drop = min(daily_changes) if daily_changes else 0
            
            # 计算大波动次数（变化超过5%）
            large_changes = [c for c in daily_changes if abs(c) > 5]
            large_change_count = len(large_changes)
        else:
            avg_change = 0
            max_rise = 0
            max_drop = 0
            large_change_count = 0
        
        # 计算价格波动等级
        volatility_level = '低'
        if len(prices) >= 7:
            try:
                stdev = statistics.stdev(prices)
                mean_price = statistics.mean(prices)
                if mean_price > 0:
                    cv = stdev / mean_price
                    if cv > 0.2:
                        volatility_level = '高'
                    elif cv > 0.1:
                        volatility_level = '中'
            except:
                pass
        
        return {
            'volatility_analysis': {
                'volatility_level': volatility_level,
                'avg_daily_change': round(avg_change, 2),
                'max_single_rise': round(max_rise, 2),
                'max_single_drop': round(max_drop, 2),
                'large_change_count': large_change_count,
                'warning': '价格波动较大，建议谨慎购买' if volatility_level == '高' else None
            }
        }
    
    def _detect_real_discount(self, current_price, price_history, promotion_analysis):
        """
        检测真实优惠
        条件：
        1. 低于近30天均价15%以上
        2. 不是"先涨后降"的虚假促销
        3. 价格健康度评分较高
        """
        if len(price_history) < 7:
            return {
                'is_real_discount': False,
                'real_discount_analysis': {
                    'warning': '数据不足，无法判断是否为真实优惠'
                }
            }
        
        # 辅助函数：解析时间戳
        def parse_timestamp(ts):
            if isinstance(ts, str):
                try:
                    return datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')
                except:
                    try:
                        return datetime.fromisoformat(ts)
                    except:
                        return datetime.utcnow()
            return ts
        
        now = datetime.utcnow()
        days_30_ago = now - timedelta(days=30)
        
        # 近30天价格
        prices_30d = [ph['price'] for ph in price_history if parse_timestamp(ph.get('timestamp')) >= days_30_ago]
        
        if not prices_30d:
            prices_30d = [ph['price'] for ph in price_history]
        
        avg_30d = statistics.mean(prices_30d)
        
        # 检查是否低于近30天均价15%以上
        threshold = self.config.get('real_discount_threshold', 0.15)
        is_below_threshold = avg_30d > 0 and (avg_30d - current_price) / avg_30d > threshold
        
        # 检查是否是先涨后降
        is_price_rise_before_drop = promotion_analysis.get('promotion_analysis', {}).get('price_rise_before_drop', False)
        
        # 计算优惠幅度
        discount_amount = avg_30d - current_price
        discount_percent = (discount_amount / avg_30d * 100) if avg_30d > 0 else 0
        
        # 综合判断
        is_real_discount = is_below_threshold and not is_price_rise_before_drop
        
        return {
            'is_real_discount': is_real_discount,
            'real_discount_analysis': {
                'current_price': current_price,
                'avg_30d_price': round(avg_30d, 2),
                'discount_amount': round(discount_amount, 2),
                'discount_percent': round(discount_percent, 2),
                'is_below_threshold': is_below_threshold,
                'is_price_rise_before_drop': is_price_rise_before_drop,
                'threshold_percent': threshold * 100,
                'message': '检测到真实优惠！' if is_real_discount else 
                          '当前价格不是真实优惠' if is_price_rise_before_drop else
                          '当前价格优惠幅度不足'
            }
        }
    
    def _generate_buy_advice(self, current_price, price_stats, health_score, real_discount_analysis):
        """生成购买建议"""
        is_real_discount = real_discount_analysis.get('is_real_discount', False)
        discount_percent = real_discount_analysis.get('real_discount_analysis', {}).get('discount_percent', 0)
        
        # 计算建议购买价格
        min_price = price_stats.get('min_price_90d', current_price)
        avg_price = price_stats.get('avg_price_30d', current_price)
        
        # 建议购买价格：历史最低价和近30天均价的较低值的95%
        suggested_buy_price = min(min_price, avg_price) * 0.95
        
        # 生成建议
        advice = {
            'buy_advice': {
                'suggested_buy_price': round(suggested_buy_price, 2),
                'action': '观望',
                'confidence': 50,
                'reasoning': []
            }
        }
        
        # 分析原因
        reasoning = []
        
        if is_real_discount:
            advice['buy_advice']['action'] = '立即购买'
            advice['buy_advice']['confidence'] = 90
            reasoning.append(f'当前价格低于近30天均价{discount_percent:.1f}%，是真实优惠')
        
        if health_score >= 80:
            reasoning.append('价格健康度优秀，价格水分少')
        elif health_score >= 60:
            reasoning.append('价格健康度良好')
        else:
            reasoning.append('价格健康度一般，可能存在价格水分')
        
        # 检查当前价格位置
        deviation = price_stats.get('deviation_from_low', 0)
        if deviation <= 5:
            if not is_real_discount:
                advice['buy_advice']['action'] = '可以购买'
                advice['buy_advice']['confidence'] = 70
            reasoning.append('当前价格接近历史低位')
        elif deviation <= 15:
            if not is_real_discount:
                advice['buy_advice']['action'] = '观望'
                advice['buy_advice']['confidence'] = 60
            reasoning.append('当前价格略高于历史低位')
        else:
            if not is_real_discount:
                advice['buy_advice']['action'] = '建议观望'
                advice['buy_advice']['confidence'] = 40
            reasoning.append(f'当前价格比历史低位高{deviation:.1f}%')
        
        # 检查最低价格时间
        lowest_days_ago = price_stats.get('lowest_price_days_ago')
        if lowest_days_ago is not None:
            if lowest_days_ago <= 7:
                reasoning.append('历史最低价格出现在最近7天内，价格波动可能较大')
            elif lowest_days_ago <= 30:
                reasoning.append('历史最低价格出现在最近30天内')
            else:
                reasoning.append('历史最低价格出现在30天前，价格可能已经回升')
        
        advice['buy_advice']['reasoning'] = reasoning
        
        return advice
