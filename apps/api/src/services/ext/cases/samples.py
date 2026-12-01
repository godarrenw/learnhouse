"""Teaching templates to be customized before publication."""

SAMPLES = (
    (
        "semiconductor-process",
        {
            "title": "半导体工艺异常检测",
            "industry": "semiconductor",
            "difficulty": "intermediate",
            "summary": "用晶圆工艺传感器数据识别异常批次，比较漏检与误报对产线的影响。",
            "problem_statement": (
                "晶圆刻蚀工位记录压力、温度、气体流量和射频功率。质量检测在加工结束后才出结果，"
                "工程师希望用过程数据提前标出可疑批次。以批次为单位按生产时间划分数据，"
                "建立异常检测基线，并用固定误报率下的召回率和典型误报案例解释报警阈值。"
            ),
            "tags_json": ["异常检测", "过程监控", "晶圆"],
        },
    ),
    (
        "additive-maintenance",
        {
            "title": "增材制造设备预测性维护",
            "industry": "additive",
            "difficulty": "advanced",
            "summary": "结合振动、温度与维护日志，判断增材制造设备何时需要提前检修。",
            "problem_statement": (
                "金属增材制造设备在长时间构建中可能因铺粉机构或传动部件异常而停机。"
                "将振动、电机电流和温度序列与维护工单对齐，按设备和时间留出测试集。"
                "比较规则阈值与时序模型，在给定误报预算下评估预警提前量，并设计人工检查流程。"
            ),
            "tags_json": ["预测性维护", "时间序列", "设备监测"],
        },
    ),
    (
        "battery-quality",
        {
            "title": "新能源电池质量检测",
            "industry": "new-energy",
            "difficulty": "basic",
            "summary": "用电芯表面图像筛查划痕、凹陷等缺陷，并设计低置信度样本的复核流程。",
            "problem_statement": (
                "动力电池产线在封装前拍摄电芯表面。正常样本占多数，光照变化容易造成误报。"
                "按生产批次拆分数据，训练一个图像分类基线，用缺陷召回率和混淆矩阵检查表现，"
                "再为低置信度样本设置人工复核阈值。"
            ),
            "tags_json": ["机器视觉", "质量检测", "动力电池"],
        },
    ),
)
