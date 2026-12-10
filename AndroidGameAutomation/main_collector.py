#!/usr/bin/env python3
"""
坐标采集器 (程序 A) 主入口

用于采集 Android 游戏界面中的按钮区域坐标。
"""

import sys
import os
import logging

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.collector_window import CollectorWindow


def setup_logging(log_dir: str = "logs"):
    """设置日志系统"""
    os.makedirs(log_dir, exist_ok=True)
    
    log_file = os.path.join(log_dir, "collector.log")
    
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    return logging.getLogger("collector")


def main():
    """主函数"""
    # 设置日志
    logger = setup_logging()
    logger.info("=" * 50)
    logger.info("启动 Android 坐标采集器 (程序 A)")
    logger.info(f"Python 版本: {sys.version}")
    logger.info("=" * 50)
    
    try:
        # 创建并运行窗口
        window = CollectorWindow()
        window.run()
        
        logger.info("程序正常退出")
        return 0
        
    except Exception as e:
        logger.error(f"程序异常: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
