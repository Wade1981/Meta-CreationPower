import argparse
import os
import json
import logging
import numpy as np
from sklearn.cluster import KMeans
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestClassifier

class CollaborativeIteration:
    def __init__(self, model_path=None, algorithm="clustering"):
        """
        初始化算法协同迭代器
        
        Args:
            model_path (str): 模型路径
            algorithm (str): 算法类型 (clustering, regression, classification)
        """
        self.model_path = model_path
        self.algorithm = algorithm
        self.algorithm_instance = None
        
        # 配置日志
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # 初始化算法
        self.initialize_algorithm()
    
    def initialize_algorithm(self):
        """
        初始化算法实例
        """
        try:
            if self.algorithm == "clustering":
                # K-means 聚类算法
                self.algorithm_instance = KMeans(n_clusters=5, random_state=42)
                self.logger.info("初始化 K-means 聚类算法")
            elif self.algorithm == "regression":
                # 线性回归算法
                self.algorithm_instance = LinearRegression()
                self.logger.info("初始化线性回归算法")
            elif self.algorithm == "classification":
                # 随机森林分类算法
                self.algorithm_instance = RandomForestClassifier(n_estimators=100, random_state=42)
                self.logger.info("初始化随机森林分类算法")
            else:
                raise ValueError(f"不支持的算法类型: {self.algorithm}")
        except Exception as e:
            self.logger.error(f"初始化算法失败: {str(e)}")
            raise
    
    def load_feedback_data(self, feedback_path="./iteration/feedback.db"):
        """
        加载反馈数据
        
        Args:
            feedback_path (str): 反馈数据库路径
            
        Returns:
            list: 反馈数据列表
        """
        try:
            import sqlite3
            
            conn = sqlite3.connect(feedback_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute("SELECT prompt, response, rating FROM feedback")
            feedbacks = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            self.logger.info(f"加载了 {len(feedbacks)} 条反馈数据")
            return feedbacks
        except Exception as e:
            self.logger.error(f"加载反馈数据失败: {str(e)}")
            return []
    
    def preprocess_data(self, feedbacks):
        """
        预处理数据
        
        Args:
            feedbacks (list): 反馈数据列表
            
        Returns:
            tuple: (特征矩阵, 标签向量)
        """
        try:
            # 提取特征和标签
            features = []
            labels = []
            
            for feedback in feedbacks:
                # 简单特征提取：提示长度、响应长度、评分
                prompt_length = len(feedback["prompt"])
                response_length = len(feedback["response"])
                rating = feedback["rating"]
                
                features.append([prompt_length, response_length])
                labels.append(rating)
            
            # 转换为 numpy 数组
            X = np.array(features)
            y = np.array(labels)
            
            self.logger.info(f"预处理完成，特征形状: {X.shape}, 标签形状: {y.shape}")
            return X, y
        except Exception as e:
            self.logger.error(f"预处理数据失败: {str(e)}")
            return np.array([]), np.array([])
    
    def train_algorithm(self, X, y):
        """
        训练算法
        
        Args:
            X (np.array): 特征矩阵
            y (np.array): 标签向量
        """
        try:
            if X.shape[0] == 0:
                self.logger.warning("没有足够的数据进行训练")
                return
            
            if self.algorithm == "clustering":
                # 聚类算法不需要标签
                self.algorithm_instance.fit(X)
                self.logger.info("聚类算法训练完成")
            else:
                # 回归和分类算法需要标签
                self.algorithm_instance.fit(X, y)
                self.logger.info(f"{self.algorithm} 算法训练完成")
        except Exception as e:
            self.logger.error(f"训练算法失败: {str(e)}")
    
    def generate_insights(self, X, y):
        """
        生成洞察
        
        Args:
            X (np.array): 特征矩阵
            y (np.array): 标签向量
            
        Returns:
            dict: 洞察结果
        """
        try:
            insights = {
                "algorithm": self.algorithm,
                "data_size": X.shape[0],
                "insights": {}
            }
            
            if X.shape[0] == 0:
                insights["insights"]["message"] = "没有足够的数据生成洞察"
                return insights
            
            if self.algorithm == "clustering":
                # 聚类洞察
                labels = self.algorithm_instance.labels_
                cluster_centers = self.algorithm_instance.cluster_centers_
                
                # 分析每个聚类的平均评分
                cluster_ratings = {}
                for i in range(len(np.unique(labels))):
                    cluster_mask = labels == i
                    cluster_ratings[i] = {
                        "size": np.sum(cluster_mask),
                        "average_rating": np.mean(y[cluster_mask]) if np.sum(cluster_mask) > 0 else 0,
                        "center": cluster_centers[i].tolist()
                    }
                
                insights["insights"]["clusters"] = cluster_ratings
                
            elif self.algorithm == "regression":
                # 回归洞察
                predictions = self.algorithm_instance.predict(X)
                r2_score = self.algorithm_instance.score(X, y)
                coefficients = self.algorithm_instance.coef_.tolist()
                
                insights["insights"]["r2_score"] = r2_score
                insights["insights"]["coefficients"] = coefficients
                insights["insights"]["feature_importance"] = {
                    "prompt_length": coefficients[0],
                    "response_length": coefficients[1]
                }
            
            elif self.algorithm == "classification":
                # 分类洞察
                accuracy = self.algorithm_instance.score(X, y)
                feature_importances = self.algorithm_instance.feature_importances_.tolist()
                
                insights["insights"]["accuracy"] = accuracy
                insights["insights"]["feature_importances"] = {
                    "prompt_length": feature_importances[0],
                    "response_length": feature_importances[1]
                }
            
            self.logger.info("生成洞察完成")
            return insights
        except Exception as e:
            self.logger.error(f"生成洞察失败: {str(e)}")
            return {"error": str(e)}
    
    def generate_optimization_recommendations(self, insights):
        """
        生成优化建议
        
        Args:
            insights (dict): 洞察结果
            
        Returns:
            dict: 优化建议
        """
        try:
            recommendations = {
                "timestamp": "2026-03-21",
                "algorithm": self.algorithm,
                "recommendations": []
            }
            
            if "error" in insights:
                recommendations["recommendations"].append({
                    "type": "error",
                    "message": insights["error"]
                })
                return recommendations
            
            if self.algorithm == "clustering":
                # 基于聚类的优化建议
                clusters = insights["insights"].get("clusters", {})
                
                for cluster_id, cluster_info in clusters.items():
                    if cluster_info["average_rating"] < 3:
                        recommendations["recommendations"].append({
                            "type": "cluster_improvement",
                            "cluster_id": cluster_id,
                            "cluster_size": cluster_info["size"],
                            "average_rating": cluster_info["average_rating"],
                            "suggestion": f"优化第 {cluster_id} 聚类的响应质量，该聚类包含 {cluster_info['size']} 条反馈，平均评分为 {cluster_info['average_rating']:.2f}"
                        })
            
            elif self.algorithm == "regression":
                # 基于回归的优化建议
                feature_importance = insights["insights"].get("feature_importance", {})
                
                if feature_importance.get("prompt_length", 0) > 0.5:
                    recommendations["recommendations"].append({
                        "type": "prompt_optimization",
                        "suggestion": "提示长度对评分有显著影响，建议优化提示处理逻辑"
                    })
                
                if feature_importance.get("response_length", 0) > 0.5:
                    recommendations["recommendations"].append({
                        "type": "response_optimization",
                        "suggestion": "响应长度对评分有显著影响，建议优化响应生成逻辑"
                    })
            
            elif self.algorithm == "classification":
                # 基于分类的优化建议
                feature_importances = insights["insights"].get("feature_importances", {})
                accuracy = insights["insights"].get("accuracy", 0)
                
                if accuracy < 0.7:
                    recommendations["recommendations"].append({
                        "type": "model_improvement",
                        "suggestion": f"分类准确率较低 ({accuracy:.2f})，建议增加更多特征或改进模型"
                    })
                
                if feature_importances.get("prompt_length", 0) > 0.6:
                    recommendations["recommendations"].append({
                        "type": "prompt_optimization",
                        "suggestion": "提示长度是重要特征，建议优化提示处理逻辑"
                    })
            
            if not recommendations["recommendations"]:
                recommendations["recommendations"].append({
                    "type": "positive_feedback",
                    "suggestion": "当前模型表现良好，建议保持现有策略"
                })
            
            self.logger.info("生成优化建议完成")
            return recommendations
        except Exception as e:
            self.logger.error(f"生成优化建议失败: {str(e)}")
            return {"error": str(e)}
    
    def save_results(self, insights, recommendations, output_dir="./iteration/results"):
        """
        保存结果
        
        Args:
            insights (dict): 洞察结果
            recommendations (dict): 优化建议
            output_dir (str): 输出目录
        """
        try:
            os.makedirs(output_dir, exist_ok=True)
            
            # 保存洞察结果
            insights_file = os.path.join(output_dir, f"{self.algorithm}_insights.json")
            with open(insights_file, 'w', encoding='utf-8') as f:
                json.dump(insights, f, ensure_ascii=False, indent=2)
            
            # 保存优化建议
            recommendations_file = os.path.join(output_dir, f"{self.algorithm}_recommendations.json")
            with open(recommendations_file, 'w', encoding='utf-8') as f:
                json.dump(recommendations, f, ensure_ascii=False, indent=2)
            
            self.logger.info(f"结果保存成功到: {output_dir}")
        except Exception as e:
            self.logger.error(f"保存结果失败: {str(e)}")

def main():
    parser = argparse.ArgumentParser(description="模型与算法协同迭代")
    parser.add_argument("--algorithm", type=str, default="clustering", choices=["clustering", "regression", "classification"], help="算法类型")
    parser.add_argument("--model", type=str, default=None, help="模型路径")
    parser.add_argument("--feedback", type=str, default="./iteration/feedback.db", help="反馈数据库路径")
    parser.add_argument("--output", type=str, default="./iteration/results", help="结果保存路径")
    
    args = parser.parse_args()
    
    # 创建协同迭代器
    iterator = CollaborativeIteration(model_path=args.model, algorithm=args.algorithm)
    
    # 加载反馈数据
    feedbacks = iterator.load_feedback_data(args.feedback)
    
    # 预处理数据
    X, y = iterator.preprocess_data(feedbacks)
    
    # 训练算法
    iterator.train_algorithm(X, y)
    
    # 生成洞察
    insights = iterator.generate_insights(X, y)
    print("洞察结果:", insights)
    
    # 生成优化建议
    recommendations = iterator.generate_optimization_recommendations(insights)
    print("优化建议:", recommendations)
    
    # 保存结果
    iterator.save_results(insights, recommendations, args.output)

if __name__ == "__main__":
    main()