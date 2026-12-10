"""
坐标映射模块

负责 GUI 坐标与手机屏幕坐标之间的转换。
"""

import logging
from typing import Tuple, Optional

logger = logging.getLogger(__name__)


class CoordinateMapper:
    """
    坐标映射器
    
    负责将 GUI 中的鼠标坐标映射到手机屏幕原始坐标。
    考虑了图片缩放、居中、留白等因素。
    """
    
    def __init__(self, 
                 screen_width: int, 
                 screen_height: int,
                 display_width: int = 800, 
                 display_height: int = 600,
                 zoom_factor: float = 1.0):
        """
        初始化坐标映射器
        
        Args:
            screen_width: 手机屏幕原始宽度（像素）
            screen_height: 手机屏幕原始高度（像素）
            display_width: GUI 中显示的图片区域宽度（像素）
            display_height: GUI 中显示的图片区域高度（像素）
            zoom_factor: 缩放因子（1.0 = 默认，>1.0 = 放大，<1.0 = 缩小）
        """
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.display_width = display_width
        self.display_height = display_height
        self.zoom_factor = zoom_factor
        
        # 计算缩放比例和偏移
        self._update_mapping()
    
    def _update_mapping(self):
        """更新映射参数"""
        if self.screen_width <= 0 or self.screen_height <= 0:
            self.scale_x = 1.0
            self.scale_y = 1.0
            self.offset_x = 0
            self.offset_y = 0
            self.display_image_width = self.display_width
            self.display_image_height = self.display_height
            return
        
        # 应用缩放因子
        effective_width = int(self.screen_width * self.zoom_factor)
        effective_height = int(self.screen_height * self.zoom_factor)
        
        # 计算缩放比例，保持宽高比
        scale_x = self.display_width / effective_width if effective_width > 0 else 1.0
        scale_y = self.display_height / effective_height if effective_height > 0 else 1.0
        self.scale_x = min(scale_x, scale_y)  # 使用较小的缩放比例保持宽高比
        self.scale_y = self.scale_x  # 保持宽高比
        
        # 计算显示图片的实际大小
        self.display_image_width = int(effective_width * self.scale_x)
        self.display_image_height = int(effective_height * self.scale_x)
        
        # 计算偏移（居中）
        self.offset_x = (self.display_width - self.display_image_width) // 2
        self.offset_y = (self.display_height - self.display_image_height) // 2
        
        logger.debug(f"坐标映射: zoom={self.zoom_factor:.2f}, scale={self.scale_x:.3f}, "
                    f"offset=({self.offset_x}, {self.offset_y}), "
                    f"display_img=({self.display_image_width}, {self.display_image_height})")
    
    def set_display_size(self, width: int, height: int):
        """
        设置 GUI 显示区域大小
        
        Args:
            width: 显示区域宽度
            height: 显示区域高度
        """
        self.display_width = width
        self.display_height = height
        self._update_mapping()
    
    def set_screen_size(self, width: int, height: int):
        """
        设置手机屏幕尺寸
        
        Args:
            width: 屏幕宽度
            height: 屏幕高度
        """
        self.screen_width = width
        self.screen_height = height
        self._update_mapping()
    
    def set_zoom(self, factor: float):
        """
        设置缩放因子
        
        Args:
            factor: 缩放因子 (0.1 ~ 3.0)
        """
        self.zoom_factor = max(0.1, min(3.0, factor))
        self._update_mapping()
    
    def zoom_in(self, step: float = 0.1):
        """放大"""
        self.set_zoom(self.zoom_factor + step)
    
    def zoom_out(self, step: float = 0.1):
        """缩小"""
        self.set_zoom(self.zoom_factor - step)
    
    def reset_zoom(self):
        """重置缩放为 1.0"""
        self.set_zoom(1.0)
    
    def get_zoom(self) -> float:
        """获取当前缩放因子"""
        return self.zoom_factor
    
    def gui_to_screen(self, gui_x: int, gui_y: int) -> Tuple[int, int]:
        """
        将 GUI 坐标转换为手机屏幕坐标
        
        Args:
            gui_x: GUI 中的 X 坐标
            gui_y: GUI 中的 Y 坐标
            
        Returns:
            (屏幕 X 坐标, 屏幕 Y 坐标)
            如果点不在显示区域内，返回 (-1, -1)
        """
        # 检查点是否在显示图片区域内
        if not self._is_point_in_display(gui_x, gui_y):
            return -1, -1
        
        # 减去偏移，除以缩放比例
        screen_x = int((gui_x - self.offset_x) / self.scale_x)
        screen_y = int((gui_y - self.offset_y) / self.scale_x)
        
        return screen_x, screen_y
    
    def screen_to_gui(self, screen_x: int, screen_y: int) -> Tuple[int, int]:
        """
        将手机屏幕坐标转换为 GUI 坐标
        
        Args:
            screen_x: 屏幕 X 坐标
            screen_y: 屏幕 Y 坐标
            
        Returns:
            (GUI X 坐标, GUI Y 坐标)
        """
        gui_x = int(screen_x * self.scale_x + self.offset_x)
        gui_y = int(screen_y * self.scale_x + self.offset_y)
        
        return gui_x, gui_y
    
    def normalize_coordinate(self, screen_x: int, screen_y: int) -> Tuple[float, float]:
        """
        将屏幕坐标转换为归一化坐标 (0.0 ~ 1.0)
        
        Args:
            screen_x: 屏幕 X 坐标
            screen_y: 屏幕 Y 坐标
            
        Returns:
            (归一化 X, 归一化 Y)
        """
        norm_x = screen_x / self.screen_width if self.screen_width > 0 else 0.0
        norm_y = screen_y / self.screen_height if self.screen_height > 0 else 0.0
        
        # 确保在 0~1 范围内
        norm_x = max(0.0, min(1.0, norm_x))
        norm_y = max(0.0, min(1.0, norm_y))
        
        return norm_x, norm_y
    
    def denormalize_coordinate(self, norm_x: float, norm_y: float) -> Tuple[int, int]:
        """
        将归一化坐标转换为屏幕坐标
        
        Args:
            norm_x: 归一化 X (0.0 ~ 1.0)
            norm_y: 归一化 Y (0.0 ~ 1.0)
            
        Returns:
            (屏幕 X 坐标, 屏幕 Y 坐标)
        """
        screen_x = int(norm_x * self.screen_width)
        screen_y = int(norm_y * self.screen_height)
        
        # 确保在有效范围内
        screen_x = max(0, min(screen_x, self.screen_width - 1))
        screen_y = max(0, min(screen_y, self.screen_height - 1))
        
        return screen_x, screen_y
    
    def _is_point_in_display(self, gui_x: int, gui_y: int) -> bool:
        """
        判断 GUI 点是否在显示图片区域内（私有方法）
        
        Args:
            gui_x: GUI X 坐标
            gui_y: GUI Y 坐标
            
        Returns:
            是否在显示区域内
        """
        left = self.offset_x
        top = self.offset_y
        right = self.offset_x + self.display_image_width
        bottom = self.offset_y + self.display_image_height
        return left <= gui_x < right and top <= gui_y < bottom
    
    def is_point_in_display_public(self, gui_x: int, gui_y: int) -> bool:
        """
        判断 GUI 点是否在显示图片区域内（公共方法）
        
        Args:
            gui_x: GUI X 坐标
            gui_y: GUI Y 坐标
            
        Returns:
            是否在显示区域内
        """
        return self._is_point_in_display(gui_x, gui_y)
    
    def get_display_bounds(self) -> Tuple[int, int, int, int]:
        """
        获取显示图片在 GUI 中的边界
        
        Returns:
            (left, top, right, bottom)
        """
        left = self.offset_x
        top = self.offset_y
        right = self.offset_x + self.display_image_width
        bottom = self.offset_y + self.display_image_height
        return left, top, right, bottom
    
    def get_mapping_info(self) -> dict:
        """
        获取当前映射信息
        
        Returns:
            包含映射参数的字典
        """
        return {
            "screen_width": self.screen_width,
            "screen_height": self.screen_height,
            "display_width": self.display_width,
            "display_height": self.display_height,
            "zoom_factor": self.zoom_factor,
            "scale": self.scale_x,
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
            "display_image_width": self.display_image_width,
            "display_image_height": self.display_image_height
        }
    
    def format_coordinate(self, screen_x: int, screen_y: int, 
                         include_normalized: bool = True) -> str:
        """
        格式化坐标字符串
        
        Args:
            screen_x: 屏幕 X 坐标
            screen_y: 屏幕 Y 坐标
            include_normalized: 是否包含归一化坐标
            
        Returns:
            格式化后的坐标字符串
        """
        result = f"像素: ({screen_x}, {screen_y})"
        
        if include_normalized:
            norm_x, norm_y = self.normalize_coordinate(screen_x, screen_y)
            result += f" | 归一化: ({norm_x:.4f}, {norm_y:.4f})"
        
        return result


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.DEBUG)
    
    # 假设手机屏幕 1080x2400，GUI 显示区域 800x600
    mapper = CoordinateMapper(1080, 2400, 800, 600)
    
    print("映射信息:", mapper.get_mapping_info())
    
    # 测试坐标转换
    gui_points = [(100, 100), (400, 300), (700, 500)]
    for gui_x, gui_y in gui_points:
        screen_x, screen_y = mapper.gui_to_screen(gui_x, gui_y)
        print(f"GUI({gui_x}, {gui_y}) -> 屏幕({screen_x}, {screen_y})")
        
        # 验证转换
        back_gui_x, back_gui_y = mapper.screen_to_gui(screen_x, screen_y)
        print(f"  反向: 屏幕({screen_x}, {screen_y}) -> GUI({back_gui_x}, {back_gui_y})")
    
    # 测试归一化坐标
    norm_x, norm_y = mapper.normalize_coordinate(540, 1200)
    print(f"归一化: 屏幕(540, 1200) -> ({norm_x:.4f}, {norm_y:.4f})")
    
    screen_x, screen_y = mapper.denormalize_coordinate(norm_x, norm_y)
    print(f"反归一化: ({norm_x:.4f}, {norm_y:.4f}) -> 屏幕({screen_x}, {screen_y})")
    
    # 测试缩放
    print("\n=== 缩放测试 ===")
    mapper.set_zoom(0.5)
    print(f"缩放 0.5: scale={mapper.scale_x:.3f}, offset=({mapper.offset_x}, {mapper.offset_y})")
    
    mapper.set_zoom(1.5)
    print(f"缩放 1.5: scale={mapper.scale_x:.3f}, offset=({mapper.offset_x}, {mapper.offset_y})")
    
    mapper.reset_zoom()
    print(f"重置: scale={mapper.scale_x:.3f}, offset=({mapper.offset_x}, {mapper.offset_y})")
    
    # 测试坐标格式化
    print("\n=== 坐标格式化测试 ===")
    print(mapper.format_coordinate(540, 1200))
