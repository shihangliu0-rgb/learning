#!/usr/bin/env python3
"""
自动化执行器 (程序 B) 主入口

根据配置的坐标区域自动执行点击、长按、滑动等操作。
"""

import sys
import os
import logging

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.executor_window import ExecutorWindow


def setup_logging(log_dir: str = "logs"):
    """设置日志系统"""
    os.makedirs(log_dir, exist_ok=True)
    
    log_file = os.path.join(log_dir, "executor.log")
    
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    return logging.getLogger("executor")


def main():
    """主函数"""
    # 设置日志
    logger = setup_logging()
    logger.info("=" * 50)
    logger.info("启动 Android 自动化执行器 (程序 B)")
    logger.info(f"Python 版本: {sys.version}")
    logger.info("=" * 50)
    
    try:
        # 创建并运行窗口
        window = ExecutorWindow()
        window.run()
        
        logger.info("程序正常退出")
        return 0
        
    except Exception as e:
        logger.error(f"程序异常: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
