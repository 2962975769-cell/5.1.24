from database import db
from datetime import datetime, timedelta
import statistics
from collections import defaultdict, Counter
from config import Config
import json

class PriceAnalyzer:
    """价格分析引擎 - 重构版"""
    
    # 虚假促销风险标签权重（越高表示越可能是虚假促销）
    PROMOTION_RISK_WEIGHTS = {
        '限时特惠': 0.8,
        '限时秒杀': 0.9,
        '限量优惠': 0.85,
        '今日特价': 0.75,
        '最后一天': 0.9,
        '即将结束': 0.8,
        '先涨后降': 1.0,
        '虚假促销': 1.0,
        '满减活动': 0.4,
        '优惠券': 0.3,
        '会员专享': 0.35,
        '新人专享': 0.5,
        '首单立减': 0.5,
        '组合优惠': 0.4,
        '套装优惠': 0.35,
        '赠品活动': 0.25,
        '积分抵扣': 0.2,
        '包邮': 0.1,
        '分期免息': 0.2,
        '换新补贴': 0.3
    }
    
    # 高风险促销标签集合
    HIGH_RISK_PROMOTIONS = {'限时特惠', '限时秒杀', '限量优惠', '今日特价', '最后一天', '即将结束'}
    
    def __init__(self):
        self.config = Config.PRICE_ANALYSIS_CONFIG
    
    def analyze_product(self, product_id):
        """
        分析商品价格 - 重构版核心逻辑流
        执行顺序：基础统计 → 促销分析 → 真实优惠检测 → 健康度评分 → 购买建议
        其中真实优惠检测结果是购买建议的绝对优先级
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
        
        # 执行各项分析 - 重构后的逻辑流
        analysis = {}
        
        # 1. 基础价格统计
        price_stats = self._calculate_price_statistics(price_history)
        analysis.update(price_stats)
        
        # 2. 促销策略分析（必须在真实优惠检测之前执行）
        promotion_analysis = self._analyze_promotions(price_history)
        analysis.update(promotion_analysis)
        
        # 3. 价格波动分析
        volatility_analysis = self._analyze_volatility(price_history)
        analysis.update(volatility_analysis)
        
        # 4. 真实优惠检测（核心判断，结果将作为购买建议的绝对优先级）
        real_discount_analysis = self._detect_real_discount(
            product['current_price'], 
            price_history,
            promotion_analysis
        )
        analysis.update(real_discount_analysis)
        
        # 5. 价格健康度评分（优化版，包含促销水分指数异常检测）
        health_score = self._calculate_health_score(
            price_history, 
            product['current_price'],
            promotion_analysis,
            real_discount_analysis
        )
        analysis['price_health_score'] = health_score
        
        # 6. 购买建议（强制依赖真实优惠检测结果作为绝对优先级）
        buy_advice = self._generate_buy_advice(
            product['current_price'],
            price_stats,
            health_score,
            real_discount_analysis,
            promotion_analysis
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
    
    def _calculate_health_score(self, price_history, current_price, promotion_analysis=None, real_discount_analysis=None):
        """
        计算价格健康度评分（0-100分）- 优化版
        重构后的权重分配和计算逻辑：
        
        评分维度（权重已优化）：
        1. 真实优惠验证（权重30%）- 新增：如果是真实优惠，直接加分
        2. 促销水分指数（权重30%）- 升级：基于规则的异常检测，而非简单频率统计
        3. 历史低位偏离度（权重20%）- 保留但权重降低
        4. 价格稳定性（权重10%）- 保留
        5. 近期价格趋势（权重10%）- 保留
        
        创新点：
        - 促销水分指数：基于promotion_tags的异常检测
        - 检测"先涨后降"模式
        - 分析高风险促销标签（如"限时秒杀"、"最后一天"等）
        - 计算促销前后价格变化的异常程度
        """
        if len(price_history) < 7:
            return 50
        
        scores = []
        weights = []
        
        # 1. 真实优惠验证（权重30%）- 新增维度
        is_real_discount = False
        if real_discount_analysis:
            is_real_discount = real_discount_analysis.get('is_real_discount', False)
        
        if is_real_discount:
            # 真实优惠直接得高分（85-100分）
            real_discount_score = 90
            scores.append(real_discount_score)
            weights.append(0.3)
        else:
            # 非真实优惠得基础分（30-50分）
            real_discount_score = 40
            scores.append(real_discount_score)
            weights.append(0.3)
        
        # 2. 促销水分指数（权重30%）- 升级为基于规则的异常检测
        promotion_water_score = self._calculate_promotion_water_index(
            price_history, 
            promotion_analysis
        )
        scores.append(promotion_water_score)
        weights.append(0.3)
        
        # 3. 历史低位偏离度（权重20%）- 权重从40%降为20%
        min_price = min(ph['price'] for ph in price_history)
        if min_price > 0:
            deviation = (current_price - min_price) / min_price
            # 偏离度为0时得100分，偏离50%时得0分
            deviation_score = max(0, min(100, 100 - deviation * 200))
            scores.append(deviation_score)
            weights.append(0.2)
        
        # 4. 价格稳定性（权重10%）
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
                    weights.append(0.1)
            except:
                pass
        
        # 5. 近期价格趋势（权重10%）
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
                weights.append(0.1)
        
        # 计算加权平均分
        if scores and sum(weights) > 0:
            # 归一化权重
            total_weight = sum(weights)
            normalized_weights = [w / total_weight for w in weights]
            
            weighted_score = sum(s * w for s, w in zip(scores, normalized_weights))
            
            # 额外调整：如果检测到先涨后降，强制降低分数
            if promotion_analysis and promotion_analysis.get('promotion_analysis', {}).get('price_rise_before_drop', False):
                weighted_score = weighted_score * 0.7  # 打7折
            
            # 额外调整：如果是真实优惠，给予额外加分
            if is_real_discount:
                weighted_score = min(100, weighted_score + 5)
            
            return round(weighted_score)
        
        return 50
    
    def _calculate_promotion_water_index(self, price_history, promotion_analysis=None):
        """
        计算促销水分指数（0-100分）- 基于规则的异常检测
        分数越高表示促销越真实，水分越少
        
        检测规则：
        1. "先涨后降"模式检测 - 最严重的虚假促销
        2. 高风险促销标签检测 - 如"限时秒杀"、"最后一天"等
        3. 促销频率异常检测 - 过于频繁的促销可能是虚假的
        4. 促销前后价格变化异常检测 - 促销前涨价，促销后降价
        5. 销量与价格关联性分析 - 价格低但销量不升可能是虚假促销
        """
        if len(price_history) < 7:
            return 70  # 数据不足时返回中性分数
        
        base_score = 100
        penalties = []
        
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
        
        # 规则1：检测"先涨后降"模式 - 最严重的虚假促销
        if promotion_analysis and promotion_analysis.get('promotion_analysis', {}).get('price_rise_before_drop', False):
            penalties.append(40)  # 扣除40分
        
        # 规则2：分析促销标签风险
        all_promotion_tags = []
        promotion_count = 0
        
        for ph in price_history:
            promo_tags = ph.get('promotion_tags')
            if promo_tags and promo_tags != '[]':
                try:
                    tags = json.loads(promo_tags)
                    all_promotion_tags.extend(tags)
                    promotion_count += 1
                except:
                    pass
        
        # 检测高风险促销标签
        high_risk_count = 0
        for tag in all_promotion_tags:
            if tag in self.HIGH_RISK_PROMOTIONS:
                high_risk_count += 1
                # 根据标签风险权重扣分
                risk_weight = self.PROMOTION_RISK_WEIGHTS.get(tag, 0.5)
                penalties.append(risk_weight * 15)  # 每个高风险标签最多扣15分
        
        # 规则3：促销频率异常检测
        total_records = len(price_history)
        if total_records > 0:
            promotion_ratio = promotion_count / total_records
            
            if promotion_ratio > 0.6:  # 超过60%的时间都在促销
                penalties.append(20)  # 扣除20分
            elif promotion_ratio > 0.4:  # 超过40%的时间在促销
                penalties.append(10)  # 扣除10分
        
        # 规则4：促销前后价格变化异常检测
        # 检测促销前是否有明显涨价
        sorted_history = sorted(price_history, key=lambda x: parse_timestamp(x.get('timestamp')))
        
        for i in range(3, len(sorted_history)):
            current = sorted_history[i]
            prev_3 = sorted_history[i-3:i]
            
            # 检查当前是否有促销
            current_has_promo = False
            current_promo_tags = current.get('promotion_tags')
            if current_promo_tags and current_promo_tags != '[]':
                current_has_promo = True
            
            if current_has_promo and len(prev_3) >= 2:
                # 计算促销前3天的平均价格
                prev_prices = [p['price'] for p in prev_3]
                prev_avg = statistics.mean(prev_prices)
                
                # 检查促销前是否有涨价
                if len(prev_prices) >= 2:
                    first_half = prev_prices[:len(prev_prices)//2]
                    second_half = prev_prices[len(prev_prices)//2:]
                    
                    first_avg = statistics.mean(first_half)
                    second_avg = statistics.mean(second_half)
                    
                    # 如果促销前价格上涨超过8%
                    if first_avg > 0 and (second_avg - first_avg) / first_avg > 0.08:
                        # 同时检查当前价格是否低于上涨后的价格
                        if current['price'] < second_avg:
                            penalties.append(25)  # 扣除25分
        
        # 规则5：销量与价格关联性分析（如果有销量数据）
        # 检测价格低但销量不升的异常情况
        sales_data_available = False
        price_sales_correlation = []
        
        for ph in price_history:
            if ph.get('sales_volume') is not None:
                sales_data_available = True
                price_sales_correlation.append({
                    'price': ph['price'],
                    'sales': ph['sales_volume']
                })
        
        if sales_data_available and len(price_sales_correlation) >= 5:
            # 按价格排序
            sorted_by_price = sorted(price_sales_correlation, key=lambda x: x['price'])
            
            # 检查价格最低的30%的销量是否显著高于价格最高的30%
            n = len(sorted_by_price)
            low_price_count = max(1, int(n * 0.3))
            high_price_count = max(1, int(n * 0.3))
            
            low_price_sales = [x['sales'] for x in sorted_by_price[:low_price_count]]
            high_price_sales = [x['sales'] for x in sorted_by_price[-high_price_count:]]
            
            low_avg_sales = statistics.mean(low_price_sales)
            high_avg_sales = statistics.mean(high_price_sales)
            
            # 如果低价时销量没有比高价时高出20%，可能是虚假促销
            if high_avg_sales > 0 and (low_avg_sales - high_avg_sales) / high_avg_sales < 0.2:
                penalties.append(15)  # 扣除15分
        
        # 计算总扣分项
        total_penalty = sum(penalties)
        
        # 确保分数在0-100范围内
        final_score = max(0, min(100, base_score - total_penalty))
        
        return round(final_score)
    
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
        
        # 计算促销水分指数（用于展示）
        promotion_water_index = self._calculate_promotion_water_index(price_history, {
            'promotion_analysis': {'price_rise_before_drop': price_rise_before_drop}
        })
        
        return {
            'promotion_analysis': {
                'has_promotion': len(promotion_tags) > 0,
                'promotion_frequency': promotion_freq,
                'common_promotion_tags': [{'tag': tag, 'count': count} for tag, count in common_tags],
                'price_rise_before_drop': price_rise_before_drop,
                'promotion_water_index': promotion_water_index,
                'warning': '检测到先涨后降模式，可能是虚假促销' if price_rise_before_drop else None
            }
        }
    
    def _detect_price_rise_before_drop(self, price_history):
        """
        检测"先涨后降"模式 - 增强版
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
        
        # 检查最近的价格变化 - 增强版检测逻辑
        for i in range(5, len(sorted_history)):
            current = sorted_history[i]
            previous = sorted_history[max(0, i-10):i]
            
            # 检查是否有促销
            has_promotion = False
            promo_tags = current.get('promotion_tags')
            if promo_tags and promo_tags != '[]':
                try:
                    tags = json.loads(promo_tags)
                    # 检查是否包含高风险促销标签
                    for tag in tags:
                        if tag in self.HIGH_RISK_PROMOTIONS:
                            has_promotion = True
                            break
                    # 如果没有高风险标签，但有任何促销标签
                    if not has_promotion and len(tags) > 0:
                        has_promotion = True
                except:
                    has_promotion = True
            
            if has_promotion and len(previous) >= 3:
                # 检查促销前的价格趋势
                prev_prices = [p['price'] for p in previous]
                
                # 检测逻辑1：促销前7天内是否有明显涨价（超过8%）
                if len(prev_prices) >= 3:
                    try:
                        # 检查价格是否呈上涨趋势
                        first_third = prev_prices[:len(prev_prices)//3]
                        last_third = prev_prices[-len(prev_prices)//3:]
                        
                        first_avg = statistics.mean(first_third)
                        last_avg = statistics.mean(last_third)
                        
                        # 如果促销前价格上涨超过8%
                        if first_avg > 0 and (last_avg - first_avg) / first_avg > 0.08:
                            # 同时检查当前价格是否低于上涨后的价格
                            if current['price'] < last_avg:
                                return True
                    except:
                        pass
                
                # 检测逻辑2：检查是否存在"先涨后降"的典型模式
                # 即：促销前N天有一个明显的涨价，然后促销当天降价
                if len(prev_prices) >= 5:
                    # 找到促销前的最高价格
                    max_prev_price = max(prev_prices)
                    min_prev_price = min(prev_prices)
                    
                    # 如果促销前价格波动超过15%，且当前价格低于促销前的最高价
                    if min_prev_price > 0 and (max_prev_price - min_prev_price) / min_prev_price > 0.15:
                        if current['price'] < max_prev_price:
                            # 检查当前价格是否接近促销前的最低价
                            if current['price'] <= min_prev_price * 1.05:
                                return True
        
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
        检测真实优惠 - 重构版
        这是整个系统的核心判断，结果将作为购买建议的绝对优先级
        
        真实优惠的严格条件：
        1. 价格低于近30天均价15%以上（硬性阈值）
        2. 不是"先涨后降"的虚假促销（必须排除）
        3. 当前价格接近或低于历史低位（额外验证）
        4. 促销水分指数合格（如果有促销）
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
        
        # 条件1：检查是否低于近30天均价15%以上
        threshold = self.config.get('real_discount_threshold', 0.15)
        is_below_threshold = avg_30d > 0 and (avg_30d - current_price) / avg_30d > threshold
        
        # 条件2：检查是否是先涨后降
        is_price_rise_before_drop = promotion_analysis.get('promotion_analysis', {}).get('price_rise_before_drop', False)
        
        # 条件3：检查当前价格是否接近历史低位
        min_price = min(ph['price'] for ph in price_history)
        is_near_low = min_price > 0 and (current_price - min_price) / min_price <= 0.05  # 5%以内
        
        # 条件4：检查促销水分指数（如果有促销）
        promotion_water_index = promotion_analysis.get('promotion_analysis', {}).get('promotion_water_index', 50)
        has_promotion = promotion_analysis.get('promotion_analysis', {}).get('has_promotion', False)
        
        # 如果有促销，检查促销水分指数是否合格（>=60分）
        promotion_valid = True
        if has_promotion:
            promotion_valid = promotion_water_index >= 60
        
        # 计算优惠幅度
        discount_amount = avg_30d - current_price
        discount_percent = (discount_amount / avg_30d * 100) if avg_30d > 0 else 0
        
        # 综合判断 - 严格条件
        # 必须满足：低于阈值 + 不是先涨后降 + （接近历史低位 OR 促销水分合格）
        is_real_discount = (
            is_below_threshold and 
            not is_price_rise_before_drop and 
            (is_near_low or promotion_valid)
        )
        
        # 生成详细的分析信息
        real_discount_details = {
            'current_price': current_price,
            'avg_30d_price': round(avg_30d, 2),
            'discount_amount': round(discount_amount, 2),
            'discount_percent': round(discount_percent, 2),
            'is_below_threshold': is_below_threshold,
            'is_price_rise_before_drop': is_price_rise_before_drop,
            'is_near_historical_low': is_near_low,
            'promotion_water_index': promotion_water_index,
            'promotion_valid': promotion_valid,
            'threshold_percent': threshold * 100,
            'historical_low_price': min_price,
            'deviation_from_low': ((current_price - min_price) / min_price * 100) if min_price > 0 else 0
        }
        
        # 生成消息
        if is_real_discount:
            message = '检测到真实优惠！价格低于近30天均价15%以上，且无虚假促销迹象。'
        elif is_price_rise_before_drop:
            message = '当前价格不是真实优惠：检测到"先涨后降"模式，可能是虚假促销。'
        elif not is_below_threshold:
            message = f'当前价格优惠幅度不足：需要低于近30天均价{threshold*100}%以上才视为真实优惠。'
        elif not promotion_valid and has_promotion:
            message = '当前促销水分较高，促销水分指数未达到合格标准。'
        else:
            message = '当前价格不满足真实优惠的全部条件。'
        
        real_discount_details['message'] = message
        
        return {
            'is_real_discount': is_real_discount,
            'real_discount_analysis': real_discount_details
        }
    
    def _generate_buy_advice(self, current_price, price_stats, health_score, real_discount_analysis, promotion_analysis=None):
        """
        生成购买建议 - 重构版
        核心设计：强制依赖真实优惠检测结果作为决策的绝对优先级
        
        决策逻辑（严格优先级）：
        1. 如果 is_real_discount = True → 强制返回"立即购买"，置信度95%
           - 不受历史低位偏离度、健康度评分等其他因素影响
           - 这是最高优先级的决策
        
        2. 如果 is_real_discount = False → 基于其他因素综合判断
           - 但"历史低位偏离度"不再独立决定action，而是作为参考因素
           - 消除原代码中的逻辑冲突
        
        创新点：
        - 完全消除"历史低位偏离度"独立判断导致的逻辑冲突
        - 真实优惠检测结果是唯一的最高优先级决策依据
        - 其他因素仅在非真实优惠场景下作为辅助参考
        """
        # 获取真实优惠检测结果 - 这是最高优先级的决策依据
        is_real_discount = real_discount_analysis.get('is_real_discount', False)
        real_discount_details = real_discount_analysis.get('real_discount_analysis', {})
        discount_percent = real_discount_details.get('discount_percent', 0)
        
        # 计算建议购买价格
        min_price = price_stats.get('min_price_90d', current_price)
        avg_price = price_stats.get('avg_price_30d', current_price)
        
        # 建议购买价格：历史最低价和近30天均价的较低值的95%
        suggested_buy_price = min(min_price, avg_price) * 0.95
        
        # 初始化建议
        advice = {
            'buy_advice': {
                'suggested_buy_price': round(suggested_buy_price, 2),
                'action': '观望',
                'confidence': 50,
                'reasoning': [],
                'decision_basis': ''  # 新增：明确说明决策依据
            }
        }
        
        # 分析原因列表
        reasoning = []
        
        # ============================================
        # 核心决策逻辑1：真实优惠检测（绝对优先级）
        # ============================================
        if is_real_discount:
            # 强制返回"立即购买"，这是最高优先级的决策
            # 不受任何其他因素影响
            advice['buy_advice']['action'] = '立即购买'
            advice['buy_advice']['confidence'] = 95  # 高置信度
            advice['buy_advice']['decision_basis'] = '真实优惠检测'
            
            # 添加核心原因
            reasoning.append(f'【核心决策依据】检测到真实优惠：当前价格低于近30天均价{discount_percent:.1f}%，且无虚假促销迹象。')
            reasoning.append('这是最高优先级的决策依据，建议立即购买。')
            
            # 添加辅助信息（不影响决策，仅作参考）
            if health_score >= 80:
                reasoning.append('辅助验证：价格健康度优秀，价格水分少。')
            elif health_score >= 60:
                reasoning.append('辅助验证：价格健康度良好。')
            
            deviation = price_stats.get('deviation_from_low', 0)
            if deviation <= 5:
                reasoning.append('辅助验证：当前价格接近历史低位。')
            
            # 直接返回，不再执行后续逻辑
            advice['buy_advice']['reasoning'] = reasoning
            return advice
        
        # ============================================
        # 核心决策逻辑2：非真实优惠场景（综合判断）
        # ============================================
        # 注意：在这个场景下，"历史低位偏离度"不再独立决定action
        # 而是作为参考因素之一，与健康度评分、促销分析等综合判断
        
        advice['buy_advice']['decision_basis'] = '综合评估（非真实优惠）'
        
        # 添加非真实优惠的说明
        reasoning.append(f'【核心决策依据】未检测到真实优惠：{real_discount_details.get("message", "价格不满足真实优惠条件")}')
        
        # 检查是否有虚假促销迹象
        is_price_rise_before_drop = False
        if promotion_analysis:
            is_price_rise_before_drop = promotion_analysis.get('promotion_analysis', {}).get('price_rise_before_drop', False)
        
        if is_price_rise_before_drop:
            reasoning.append('警告：检测到"先涨后降"模式，当前促销可能是虚假优惠。')
            advice['buy_advice']['action'] = '建议观望'
            advice['buy_advice']['confidence'] = 30
        
        else:
            # 综合健康度评分和价格位置进行判断
            # 注意：这里不再根据deviation独立设置action
            
            # 基于健康度评分的判断
            if health_score >= 80:
                reasoning.append('价格健康度优秀，价格水分较少。')
            elif health_score >= 60:
                reasoning.append('价格健康度良好。')
            else:
                reasoning.append('价格健康度一般，可能存在价格水分。')
            
            # 价格位置仅作为参考信息，不再决定action
            deviation = price_stats.get('deviation_from_low', 0)
            if deviation <= 5:
                reasoning.append('参考信息：当前价格接近历史低位。')
            elif deviation <= 15:
                reasoning.append('参考信息：当前价格略高于历史低位。')
            else:
                reasoning.append(f'参考信息：当前价格比历史低位高{deviation:.1f}%。')
            
            # 检查最低价格时间
            lowest_days_ago = price_stats.get('lowest_price_days_ago')
            if lowest_days_ago is not None:
                if lowest_days_ago <= 7:
                    reasoning.append('参考信息：历史最低价格出现在最近7天内，价格波动可能较大。')
                elif lowest_days_ago <= 30:
                    reasoning.append('参考信息：历史最低价格出现在最近30天内。')
                else:
                    reasoning.append('参考信息：历史最低价格出现在30天前，价格可能已经回升。')
            
            # 综合判断action
            # 在非真实优惠场景下，默认是"观望"
            # 只有当多个有利因素同时存在时，才考虑"可以购买"
            
            favorable_factors = 0
            if health_score >= 70:
                favorable_factors += 1
            if deviation <= 10:
                favorable_factors += 1
            if real_discount_details.get('is_below_threshold', False):
                # 虽然不是真实优惠（可能因为有虚假促销迹象），但价格确实低于阈值
                favorable_factors += 0.5
            
            if favorable_factors >= 2:
                advice['buy_advice']['action'] = '可以购买'
                advice['buy_advice']['confidence'] = 65
                reasoning.append('综合评估：多个有利因素存在，可以考虑购买。')
            elif favorable_factors >= 1:
                advice['buy_advice']['action'] = '观望'
                advice['buy_advice']['confidence'] = 50
                reasoning.append('综合评估：部分因素有利，建议继续观望。')
            else:
                advice['buy_advice']['action'] = '建议观望'
                advice['buy_advice']['confidence'] = 35
                reasoning.append('综合评估：有利因素较少，建议继续观望等待更好时机。')
        
        # 添加建议购买价格的说明
        reasoning.append(f'建议购买价格：¥{suggested_buy_price:.2f}（基于历史最低价和近30天均价的综合评估）')
        
        advice['buy_advice']['reasoning'] = reasoning
        
        return advice
