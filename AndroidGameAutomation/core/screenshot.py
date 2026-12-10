"""
截图模块

负责从 Android 设备获取屏幕截图并保存。
"""

import logging
import os
from typing import Optional, Tuple
from pathlib import Path

from .adb_controller import ADBController

logger = logging.getLogger(__name__)


class ScreenshotManager:
    """
    截图管理器
    
    负责从 Android 设备获取截图、保存截图、管理截图文件。
    """
    
    def __init__(self, adb: ADBController, screenshot_dir: str = "logs/screenshots"):
        """
        初始化截图管理器
        
        Args:
            adb: ADB 控制器实例
            screenshot_dir: 截图保存目录
        """
        self.adb = adb
        self.screenshot_dir = screenshot_dir
        self._ensure_screenshot_dir()
        
        # 当前截图数据
        self.current_screenshot: Optional[bytes] = None
        self.current_width: int = 0
        self.current_height: int = 0
        self.current_device_width: int = 0
        self.current_device_height: int = 0
        
    def _ensure_screenshot_dir(self):
        """确保截图保存目录存在"""
        dir_path = Path(self.screenshot_dir)
        dir_path.mkdir(parents=True, exist_ok=True)
        logger.debug(f"截图目录: {dir_path.absolute()}")
    
    def capture(self) -> Tuple[bool, Optional[bytes], int, int]:
        """
        从设备获取屏幕截图
        
        Returns:
            (成功标志, 图片字节, 宽度, 高度)
        """
        success, data, width, height = self.adb.get_screenshot()
        
        if success:
            self.current_screenshot = data
            self.current_width = width
            self.current_height = height
            
            # 同时获取设备屏幕尺寸
            dev_success, dev_w, dev_h = self.adb.get_screen_size()
            if dev_success:
                self.current_device_width = dev_w
                self.current_device_height = dev_h
            else:
                # 如果无法获取设备尺寸，使用截图尺寸作为参考
                self.current_device_width = width
                self.current_device_height = height
            
            logger.info(f"截图捕获成功: {width}x{height}")
        else:
            self.current_screenshot = None
            self.current_width = 0
            self.current_height = 0
            logger.error("截图捕获失败")
        
        return success, data, width, height
    
    def save_screenshot(self, filename: Optional[str] = None) -> Optional[str]:
        """
        保存当前截图到文件
        
        Args:
            filename: 文件名，如果为 None 则自动生成
            
        Returns:
            保存的文件路径，如果失败返回 None
        """
        if not self.current_screenshot:
            logger.error("没有可保存的截图")
            return None
        
        if filename is None:
            # 生成唯一文件名
            import time
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
        
        filepath = os.path.join(self.screenshot_dir, filename)
        
        try:
            with open(filepath, 'wb') as f:
                f.write(self.current_screenshot)
            logger.info(f"截图保存成功: {filepath}")
            return filepath
        except Exception as e:
            logger.error(f"保存截图失败: {e}")
            return None
    
    def load_screenshot(self, filepath: str) -> Tuple[bool, Optional[bytes], int, int]:
        """
        从文件加载截图
        
        Args:
            filepath: 截图文件路径
            
        Returns:
            (成功标志, 图片字节, 宽度, 高度)
        """
        try:
            with open(filepath, 'rb') as f:
                data = f.read()
            
            width, height = self._get_png_dimensions(data)
            
            self.current_screenshot = data
            self.current_width = width
            self.current_height = height
            
            logger.info(f"加载截图成功: {filepath} ({width}x{height})")
            return True, data, width, height
        except Exception as e:
            logger.error(f"加载截图失败: {e}")
            return False, None, 0, 0
    
    def _get_png_dimensions(self, png_data: bytes) -> Tuple[int, int]:
        """
        从 PNG 数据中提取宽度和高度
        
        Args:
            png_data: PNG 文件字节数据
            
        Returns:
            (宽度, 高度)
        """
        if len(png_data) < 24:
            return 0, 0
        
        try:
            width = int.from_bytes(png_data[16:20], 'big')
            height = int.from_bytes(png_data[20:24], 'big')
            return width, height
        except Exception as e:
            logger.warning(f"无法从 PNG 数据提取尺寸: {e}")
            return 0, 0
    
    def get_current_screenshot_info(self) -> dict:
        """
        获取当前截图信息
        
        Returns:
            包含截图信息的字典
        """
        return {
            "has_screenshot": self.current_screenshot is not None,
            "width": self.current_width,
            "height": self.current_height,
            "device_width": self.current_device_width,
            "device_height": self.current_device_height,
            "data_size": len(self.current_screenshot) if self.current_screenshot else 0
        }


# 便利函数
def save_screenshot_to_file(data: bytes, filepath: str) -> bool:
    """
    将截图数据保存到文件
    
    Args:
        data: PNG 截图字节数据
        filepath: 保存路径
        
    Returns:
        保存成功返回 True
    """
    try:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, 'wb') as f:
            f.write(data)
        return True
    except Exception as e:
        logging.error(f"保存截图失败: {e}")
        return False


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.DEBUG)
    
    from core.adb_controller import find_adb
    
    adb_path = find_adb()
    if adb_path:
        adb = ADBController(adb_path=adb_path)
        screenshot_mgr = ScreenshotManager(adb)
        
        # 获取设备列表
        devices = adb.get_devices()
        print(f"设备列表: {devices}")
        
        if devices:
            adb.connect_device(devices[0]["serial"])
            
            # 捕获截图
            success, data, w, h = screenshot_mgr.capture()
            print(f"截图: 成功={success}, 尺寸={w}x{h}")
            
            if success:
                # 保存截图
                filepath = screenshot_mgr.save_screenshot()
                print(f"保存截图: {filepath}")
    else:
        print("ADB 未找到")
