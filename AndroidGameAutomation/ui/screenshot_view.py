"""
截图显示模块

使用 Pygame 在 GUI 中显示截图，支持鼠标交互和缩放控制。
"""

import logging
import os
from typing import Optional, Tuple, Callable, List, Dict, Any
from pathlib import Path

import pygame
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


class ScreenshotView:
    """
    截图显示视图
    
    负责在 Pygame 窗口中显示手机截图，支持缩放、居中显示，
    以及鼠标点击事件处理和缩放控制。
    """
    
    def __init__(self, screen: pygame.Surface, position: Tuple[int, int] = (0, 0),
                 size: Optional[Tuple[int, int]] = None):
        """
        初始化截图视图
        
        Args:
            screen: Pygame 主屏幕 Surface
            position: 视图在窗口中的位置 (x, y)
            size: 视图大小 (width, height)，如果为 None 则使用可用空间
        """
        self.screen = screen
        self.position = position  # (x, y) 视图左上角在窗口中的位置
        self.size = size  # (width, height) 视图大小
        
        # 截图数据
        self.screenshot_data: Optional[bytes] = None
        self.screenshot_surface: Optional[pygame.Surface] = None
        self.screenshot_width: int = 0
        self.screenshot_height: int = 0
        
        # 缩放和显示参数
        self.scale: float = 1.0
        self.zoom_factor: float = 1.0  # 用户缩放因子
        self.display_width: int = 0
        self.display_height: int = 0
        self.offset_x: int = 0
        self.offset_y: int = 0
        
        # 绘制元素
        self.rectangles: List[Dict[str, Any]] = []  # 绘制的矩形列表
        self.highlight_point: Optional[Tuple[int, int]] = None  # 高亮的点击点
        
        # 回调函数
        self.on_click_callback: Optional[Callable] = None
        self.on_mouse_move_callback: Optional[Callable] = None
        self.on_zoom_change_callback: Optional[Callable] = None
        
        # 坐标映射器引用（用于坐标转换）
        self.mapper = None
        
    def set_mapper(self, mapper):
        """设置坐标映射器引用"""
        self.mapper = mapper
    
    def set_size(self, width: int, height: int):
        """设置视图大小"""
        self.size = (width, height)
        self._update_display_transform()
    
    def load_screenshot(self, data: bytes) -> bool:
        """
        加载截图数据
        
        Args:
            data: PNG 格式的截图字节数据
            
        Returns:
            加载成功返回 True
        """
        try:
            # 使用 PIL 加载图片，转换为 numpy 数组
            from io import BytesIO
            img = Image.open(BytesIO(data))
            
            # 转换为 RGB (移除 alpha 通道)
            if img.mode == 'RGBA':
                img = img.convert('RGB')
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            
            # 获取原始尺寸
            self.screenshot_width = img.width
            self.screenshot_height = img.height
            self.screenshot_data = data
            
            # 将 PIL 图片转换为 pygame Surface
            img_array = np.array(img)
            # PIL 是 RGB，pygame 是 RGB（不需要 BGR 转换，Pygame 2.x 支持 RGB）
            self.screenshot_surface = pygame.surfarray.make_surface(img_array)
            
            # 更新显示转换
            self._update_display_transform()
            
            logger.info(f"加载截图: {self.screenshot_width}x{self.screenshot_height}")
            return True
            
        except Exception as e:
            logger.error(f"加载截图失败: {e}")
            return False
    
    def _update_display_transform(self):
        """更新显示转换参数"""
        if not self.size or not self.screenshot_surface:
            return
        
        view_width, view_height = self.size
        
        # 计算有效屏幕尺寸（考虑用户缩放）
        effective_width = int(self.screenshot_width * self.zoom_factor)
        effective_height = int(self.screenshot_height * self.zoom_factor)
        
        # 计算缩放比例，保持宽高比
        scale_x = view_width / effective_width if effective_width > 0 else 1.0
        scale_y = view_height / effective_height if effective_height > 0 else 1.0
        self.scale = min(scale_x, scale_y)
        
        # 计算显示大小（已缩放的图片在视图中的大小）
        self.display_width = int(effective_width * self.scale)
        self.display_height = int(effective_height * self.scale)
        
        # 计算偏移（居中显示）
        self.offset_x = self.position[0] + (view_width - self.display_width) // 2
        self.offset_y = self.position[1] + (view_height - self.display_height) // 2
        
        logger.debug(f"显示转换: zoom={self.zoom_factor:.2f}, scale={self.scale:.3f}, "
                    f"display=({self.display_width}, {self.display_height}), "
                    f"offset=({self.offset_x}, {self.offset_y})")
    
    def set_position(self, x: int, y: int):
        """设置视图位置"""
        self.position = (x, y)
        self._update_display_transform()
    
    def get_display_rect(self) -> Tuple[int, int, int, int]:
        """
        获取显示图片的矩形区域
        
        Returns:
            (left, top, right, bottom)
        """
        left = self.offset_x
        top = self.offset_y
        right = self.offset_x + self.display_width
        bottom = self.offset_y + self.display_height
        return left, top, right, bottom
    
    def is_point_in_view(self, x: int, y: int) -> bool:
        """
        判断点是否在显示图片区域内
        
        Args:
            x: 点 X 坐标
            y: 点 Y 坐标
            
        Returns:
            是否在显示区域内
        """
        left, top, right, bottom = self.get_display_rect()
        return left <= x < right and top <= y < bottom
    
    def gui_to_image(self, gui_x: int, gui_y: int) -> Tuple[int, int]:
        """
        将 GUI 坐标转换为图片坐标（考虑缩放）
        
        Args:
            gui_x: GUI 中的 X 坐标
            gui_y: GUI 中的 Y 坐标
            
        Returns:
            (图片 X 坐标, 图片 Y 坐标)
            如果点不在显示区域内，返回 (-1, -1)
        """
        if not self.is_point_in_view(gui_x, gui_y):
            return -1, -1
        
        # 首先转换为缩放后的坐标
        scaled_x = gui_x - self.offset_x
        scaled_y = gui_y - self.offset_y
        
        # 然后除以缩放比例得到图片坐标
        img_x = int(scaled_x / self.scale)
        img_y = int(scaled_y / self.scale)
        
        return img_x, img_y
    
    def image_to_gui(self, img_x: int, img_y: int) -> Tuple[int, int]:
        """
        将图片坐标转换为 GUI 坐标（考虑缩放）
        
        Args:
            img_x: 图片 X 坐标
            img_y: 图片 Y 坐标
            
        Returns:
            (GUI X 坐标, GUI Y 坐标)
        """
        gui_x = int(img_x * self.scale + self.offset_x)
        gui_y = int(img_y * self.scale + self.offset_y)
        return gui_x, gui_y
    
    def get_zoomed_coordinate(self, gui_x: int, gui_y: int) -> Tuple[int, int, float]:
        """
        获取考虑缩放的坐标信息
        
        Args:
            gui_x: GUI X 坐标
            gui_y: GUI Y 坐标
            
        Returns:
            (图片坐标 X, 图片坐标 Y, 缩放因子)
        """
        img_x, img_y = self.gui_to_image(gui_x, gui_y)
        return img_x, img_y, self.zoom_factor
    
    def set_zoom(self, factor: float):
        """
        设置缩放因子
        
        Args:
            factor: 缩放因子 (0.1 ~ 3.0)
        """
        self.zoom_factor = max(0.1, min(3.0, factor))
        self._update_display_transform()
        
        if self.on_zoom_change_callback:
            self.on_zoom_change_callback(self.zoom_factor)
    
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
    
    def add_rectangle(self, x1: int, y1: int, x2: int, y2: int, 
                     color: Tuple[int, int, int] = (255, 0, 0),
                     label: Optional[str] = None,
                     selected: bool = False):
        """
        添加一个要绘制的矩形
        
        Args:
            x1, y1: 左上角坐标（图片坐标）
            x2, y2: 右下角坐标（图片坐标）
            color: 矩形颜色 (R, G, B)
            label: 矩形标签
            selected: 是否为选中的矩形
        """
        # 将图片坐标转换为 GUI 坐标（考虑缩放）
        gui_x1, gui_y1 = self.image_to_gui(x1, y1)
        gui_x2, gui_y2 = self.image_to_gui(x2, y2)
        
        rect_data = {
            'gui_x1': gui_x1,
            'gui_y1': gui_y1,
            'gui_x2': gui_x2,
            'gui_y2': gui_y2,
            'color': color,
            'label': label,
            'img_x1': x1,
            'img_y1': y1,
            'img_x2': x2,
            'img_y2': y2,
            'selected': selected
        }
        
        self.rectangles.append(rect_data)
    
    def clear_rectangles(self):
        """清除所有绘制的矩形"""
        self.rectangles.clear()
    
    def remove_rectangle(self, index: int) -> bool:
        """移除指定索引的矩形"""
        if 0 <= index < len(self.rectangles):
            self.rectangles.pop(index)
            return True
        return False
    
    def update_rectangle(self, index: int, x1: int, y1: int, x2: int, y2: int):
        """
        更新指定索引的矩形坐标
        
        Args:
            index: 矩形索引
            x1, y1: 新的左上角坐标（图片坐标）
            x2, y2: 新的右下角坐标（图片坐标）
        """
        if 0 <= index < len(self.rectangles):
            rect = self.rectangles[index]
            rect['img_x1'] = x1
            rect['img_y1'] = y1
            rect['img_x2'] = x2
            rect['img_y2'] = y2
            
            # 更新 GUI 坐标
            rect['gui_x1'], rect['gui_y1'] = self.image_to_gui(x1, y1)
            rect['gui_x2'], rect['gui_y2'] = self.image_to_gui(x2, y2)
    
    def set_highlight_point(self, img_x: int, img_y: int):
        """设置高亮的点击点"""
        self.highlight_point = (img_x, img_y)
    
    def clear_highlight(self):
        """清除高亮点"""
        self.highlight_point = None
    
    def draw(self, mouse_pos: Optional[Tuple[int, int]] = None):
        """
        绘制截图和矩形
        
        Args:
            mouse_pos: 当前鼠标位置 (x, y)，如果提供则绘制光标十字线和坐标
        """
        if not self.screenshot_surface:
            return
        
        # 绘制截图
        self.screen.blit(self.screenshot_surface, (self.offset_x, self.offset_y))
        
        # 绘制矩形
        for rect in self.rectangles:
            gui_x1, gui_y1 = rect['gui_x1'], rect['gui_y1']
            gui_x2, gui_y2 = rect['gui_x2'], rect['gui_y2']
            color = rect['color']
            is_selected = rect.get('selected', False)
            
            # 绘制矩形边框（选中的矩形使用更粗的线）
            line_width = 3 if is_selected else 2
            pygame.draw.rect(self.screen, color, 
                           (gui_x1, gui_y1, gui_x2 - gui_x1, gui_y2 - gui_y1), line_width)
            
            # 填充选中的矩形（半透明）
            if is_selected:
                overlay = pygame.Surface((gui_x2 - gui_x1, gui_y2 - gui_y1), pygame.SRCALPHA)
                overlay.fill((*color, 40))
                self.screen.blit(overlay, (gui_x1, gui_y1))
            
            # 绘制矩形角落标记
            corner_size = 10
            for corner_x, corner_y in [
                (gui_x1, gui_y1),  # 左上
                (gui_x2, gui_y1),  # 右上
                (gui_x1, gui_y2),  # 左下
                (gui_x2, gui_y2)   # 右下
            ]:
                pygame.draw.line(self.screen, color, 
                               (corner_x - corner_size, corner_y), 
                               (corner_x + corner_size, corner_y), line_width)
                pygame.draw.line(self.screen, color, 
                               (corner_x, corner_y - corner_size), 
                               (corner_x, corner_y + corner_size), line_width)
            
            # 绘制标签
            if rect['label']:
                font = pygame.font.Font(None, 20)
                text_color = (255, 255, 255) if is_selected else color
                text_bg = (0, 0, 0, 180) if is_selected else (*color, 180)
                
                text = font.render(rect['label'], True, text_color)
                text_rect = text.get_rect()
                text_rect.topleft = (gui_x1 + 5, gui_y1 - 25)
                
                # 背景
                bg_surf = pygame.Surface(text_rect.size, pygame.SRCALPHA)
                bg_surf.fill(text_bg)
                self.screen.blit(bg_surf, text_rect)
                self.screen.blit(text, text_rect)
        
        # 绘制高亮点击点
        if self.highlight_point:
            hx, hy = self.highlight_point
            gui_x, gui_y = self.image_to_gui(hx, hy)
            
            # 绘制十字线
            cross_size = 20
            cross_color = (255, 255, 0)  # 黄色
            
            pygame.draw.line(self.screen, cross_color,
                           (gui_x - cross_size, gui_y), (gui_x + cross_size, gui_y), 2)
            pygame.draw.line(self.screen, cross_color,
                           (gui_x, gui_y - cross_size), (gui_x, gui_y + cross_size), 2)
            
            # 绘制圆点
            pygame.draw.circle(self.screen, cross_color, (gui_x, gui_y), 5)
            pygame.draw.circle(self.screen, (0, 0, 0), (gui_x, gui_y), 5, 2)
        
        # 绘制鼠标十字线和坐标
        if mouse_pos and self.is_point_in_view(mouse_pos[0], mouse_pos[1]):
            img_x, img_y = self.gui_to_image(mouse_pos[0], mouse_pos[1])
            gui_x, gui_y = mouse_pos
            
            # 垂直线和水平线
            line_color = (255, 255, 0)  # 黄色
            line_length = min(self.display_width, self.display_height) // 2
            
            pygame.draw.line(self.screen, line_color, 
                           (gui_x, self.offset_y), 
                           (gui_x, self.offset_y + self.display_height), 1)
            pygame.draw.line(self.screen, line_color, 
                           (self.offset_x, gui_y), 
                           (self.offset_x + self.display_width, gui_y), 1)
            
            # 圆点标记
            pygame.draw.circle(self.screen, line_color, (gui_x, gui_y), 4)
            pygame.draw.circle(self.screen, (0, 0, 0), (gui_x, gui_y), 4, 2)
            
            # 显示坐标信息
            self._draw_coordinate_info(gui_x, gui_y, img_x, img_y)
    
    def _draw_coordinate_info(self, gui_x: int, gui_y: int, img_x: int, img_y: int):
        """绘制坐标信息"""
        # 获取缩放信息
        zoom_text = f"缩放: {self.zoom_factor:.2f}x"
        
        # 像素坐标
        pixel_text = f"像素: ({img_x}, {img_y})"
        
        # 归一化坐标
        if self.screenshot_width > 0 and self.screenshot_height > 0:
            norm_x = img_x / self.screenshot_width
            norm_y = img_y / self.screenshot_height
            norm_text = f"归一化: ({norm_x:.4f}, {norm_y:.4f})"
        else:
            norm_text = ""
        
        # 合并所有信息
        all_info = [zoom_text, pixel_text]
        if norm_text:
            all_info.append(norm_text)
        info_text = " | ".join(all_info)
        
        # 绘制背景
        font = pygame.font.Font(None, 18)
        text_surface = font.render(info_text, True, (255, 255, 255))
        text_rect = text_surface.get_rect()
        
        # 位置：鼠标右上角或左下角
        margin = 10
        if gui_x + text_rect.width + margin < self.offset_x + self.display_width:
            pos_x = gui_x + margin
        else:
            pos_x = gui_x - text_rect.width - margin
        
        if gui_y + text_rect.height + margin < self.offset_y + self.display_height:
            pos_y = gui_y + margin
        else:
            pos_y = gui_y - text_rect.height - margin
        
        # 绘制半透明背景
        bg_rect = pygame.Rect(pos_x - 5, pos_y - 5, text_rect.width + 10, text_rect.height + 10)
        bg_surf = pygame.Surface(bg_rect.size, pygame.SRCALPHA)
        bg_surf.fill((0, 0, 0, 180))
        self.screen.blit(bg_surf, bg_rect)
        
        # 绘制文字
        self.screen.blit(text_surface, (pos_x, pos_y))
    
    def handle_click(self, x: int, y: int) -> Optional[Tuple[int, int]]:
        """
        处理点击事件
        
        Args:
            x: 点击的 GUI X 坐标
            y: 点击的 GUI Y 坐标
            
        Returns:
            点击的图片坐标，如果不在显示区域内返回 None
        """
        if not self.is_point_in_view(x, y):
            return None
        
        img_x, img_y = self.gui_to_image(x, y)
        
        # 设置高亮点
        self.set_highlight_point(img_x, img_y)
        
        # 调用回调函数
        if self.on_click_callback:
            self.on_click_callback(img_x, img_y)
        
        return img_x, img_y
    
    def handle_mouse_move(self, x: int, y: int):
        """处理鼠标移动事件"""
        if self.on_mouse_move_callback:
            self.on_mouse_move_callback(x, y)
    
    def draw_zoom_control(self, rect: Tuple[int, int, int, int]):
        """
        绘制缩放控制面板
        
        Args:
            rect: 控制面板矩形 (x, y, width, height)
        """
        x, y, w, h = rect
        
        # 背景
        pygame.draw.rect(self.screen, (50, 50, 50), rect, border_radius=5)
        pygame.draw.rect(self.screen, (100, 100, 100), rect, 2, border_radius=5)
        
        # 标题
        title_font = pygame.font.Font(None, 18)
        title = title_font.render("缩放控制", True, (255, 255, 255))
        self.screen.blit(title, (x + 10, y + 5))
        
        # 缩放按钮
        btn_size = 35
        btn_y = y + 30
        
        # 缩小按钮
        zoom_out_rect = (x + 10, btn_y, btn_size, btn_size)
        self._draw_zoom_btn(zoom_out_rect, "-", self.zoom_out)
        
        # 重置按钮
        reset_rect = (x + 10 + btn_size + 5, btn_y, btn_size, btn_size)
        self._draw_zoom_btn(reset_rect, "1.0", self.reset_zoom)
        
        # 放大按钮
        zoom_in_rect = (x + 10 + (btn_size + 5) * 2, btn_y, btn_size, btn_size)
        self._draw_zoom_btn(zoom_in_rect, "+", self.zoom_in)
        
        # 当前缩放值显示
        zoom_font = pygame.font.Font(None, 24)
        zoom_value = zoom_font.render(f"{self.zoom_factor:.2f}x", True, (255, 255, 255))
        value_rect = zoom_value.get_rect(center=(x + w // 2, btn_y + btn_size + 5))
        self.screen.blit(zoom_value, value_rect)
    
    def _draw_zoom_btn(self, rect: Tuple[int, int, int, int], text: str, callback: Callable):
        """绘制缩放按钮"""
        x, y, w, h = rect
        
        # 检查悬停
        mouse_pos = pygame.mouse.get_pos()
        hovered = x <= mouse_pos[0] < x + w and y <= mouse_pos[1] < y + h
        
        color = (80, 80, 80) if hovered else (60, 60, 60)
        pygame.draw.rect(self.screen, color, rect, border_radius=5)
        pygame.draw.rect(self.screen, (120, 120, 120), rect, 2, border_radius=5)
        
        text_surf = pygame.font.Font(None, 20).render(text, True, (255, 255, 255))
        text_rect = text_surf.get_rect(center=(x + w // 2, y + h // 2))
        self.screen.blit(text_surf, text_rect)
        
        # 存储按钮矩形以便点击检测
        self._zoom_buttons = getattr(self, '_zoom_buttons', {})
        self._zoom_buttons[text] = (rect, callback)
    
    def handle_zoom_click(self, pos: Tuple[int, int]):
        """处理缩放按钮点击"""
        if hasattr(self, '_zoom_buttons'):
            for text, (rect, callback) in self._zoom_buttons.items():
                x, y, w, h = rect
                if x <= pos[0] < x + w and y <= pos[1] < y + h:
                    callback()
                    return True
        return False
    
    def get_screenshot_info(self) -> dict:
        """获取截图信息"""
        return {
            "has_screenshot": self.screenshot_surface is not None,
            "width": self.screenshot_width,
            "height": self.screenshot_height,
            "display_width": self.display_width,
            "display_height": self.display_height,
            "scale": self.scale,
            "zoom_factor": self.zoom_factor,
            "offset_x": self.offset_x,
            "offset_y": self.offset_y
        }


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.DEBUG)
    
    pygame.init()
    
    # 创建窗口
    width, height = 900, 700
    screen = pygame.display.set_mode((width, height))
    pygame.display.set_caption("截图显示测试 - 缩放控制")
    
    # 创建视图
    view = ScreenshotView(screen, position=(50, 50), size=(800, 600))
    
    # 创建测试图片
    from io import BytesIO
    test_img = Image.new('RGB', (1080, 2400), color=(100, 200, 100))
    draw = ImageDraw.Draw(test_img)
    draw.rectangle([100, 200, 500, 600], fill=(255, 0, 0), outline=(0, 0, 0))
    draw.rectangle([600, 800, 900, 1200], fill=(0, 255, 0), outline=(0, 0, 0))
    
    buffer = BytesIO()
    test_img.save(buffer, format='PNG')
    test_data = buffer.getvalue()
    
    # 加载截图
    view.load_screenshot(test_data)
    
    # 添加测试矩形
    view.add_rectangle(100, 200, 500, 600, color=(255, 0, 0), label="按钮 A")
    view.add_rectangle(600, 800, 900, 1200, color=(0, 255, 0), label="按钮 B", selected=True)
    
    # 设置高亮点
    view.set_highlight_point(300, 400)
    
    # 缩放控制面板位置
    zoom_panel_rect = (10, height - 80, 200, 70)
    
    running = True
    clock = pygame.time.Clock()
    
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:  # 左键点击
                    # 检查是否点击缩放按钮
                    if view.handle_zoom_click(event.pos):
                        continue
                    
                    # 否则处理截图点击
                    img_x, img_y = view.handle_click(event.pos[0], event.pos[1])
                    if img_x is not None:
                        print(f"点击位置: 图片坐标 ({img_x}, {img_y})")
        
        screen.fill((30, 30, 30))
        
        # 获取鼠标位置
        mouse_pos = pygame.mouse.get_pos() if pygame.mouse.get_focused() else None
        
        # 绘制截图和控件
        view.draw(mouse_pos)
        view.draw_zoom_control(zoom_panel_rect)
        
        pygame.display.flip()
        clock.tick(60)
    
    pygame.quit()
