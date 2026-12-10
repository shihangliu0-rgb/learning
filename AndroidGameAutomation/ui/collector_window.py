"""
坐标采集器窗口模块

程序 A 的主 GUI 界面。
"""

import logging
import os
from typing import Optional, List, Tuple, Dict, Any

import pygame
import pygame.gfxdraw

from .screenshot_view import ScreenshotView
from core.adb_controller import ADBController, find_adb
from core.screenshot import ScreenshotManager
from core.coordinate_mapper import CoordinateMapper
from core.config_manager import ConfigManager

logger = logging.getLogger(__name__)


class CollectorWindow:
    """
    坐标采集器主窗口
    
    提供设备选择、截图显示、区域采集等功能。
    支持缩放控制和坐标映射。
    """
    
    def __init__(self, config_dir: str = "config"):
        """初始化采集器窗口"""
        pygame.init()
        
        # 窗口设置
        self.window_width = 1280
        self.window_height = 850
        self.screen = pygame.display.set_mode((self.window_width, self.window_height))
        pygame.display.set_caption("Android 坐标采集器")
        
        # 配置管理
        self.config = ConfigManager(config_dir)
        
        # ADB 控制器
        adb_path = self.config.settings.get("adb_path", "adb")
        self.adb = ADBController(adb_path=adb_path)
        
        # 截图管理
        screenshot_dir = self.config.settings.get("screenshot_dir", "logs/screenshots")
        self.screenshot_mgr = ScreenshotManager(self.adb, screenshot_dir)
        
        # 截图视图
        self.screenshot_view = ScreenshotView(
            self.screen,
            position=(0, 0),
            size=(self.window_width, self.window_height)
        )
        
        # 坐标映射器
        self.mapper: Optional[CoordinateMapper] = None
        
        # 设备列表
        self.devices: List[Dict[str, str]] = []
        self.selected_device: Optional[str] = None
        
        # 当前区域
        self.current_region: Optional[Dict[str, Any]] = None
        self.click_position: Optional[Tuple[int, int]] = None
        self.click_zoomed_position: Optional[Tuple[int, int]] = None
        
        # 区域列表（从配置加载）
        self.regions: List[Dict[str, Any]] = []
        
        # UI 状态
        self.region_name_input: str = ""
        self.show_name_input: bool = False
        self.name_input_rect: Tuple[int, int, int, int] = (0, 0, 0, 0)
        
        # 识别参数（用于阶段 3）
        self.detection_params = {
            "color_tolerance": 30,
            "max_search_radius": 100,
            "min_region_size": 50,
            "max_region_size": 500
        }
        
        # 状态栏
        self.status_text: str = "就绪"
        self.status_color: Tuple[int, int, int] = (255, 255, 255)
        
        # 坐标映射测试状态
        self.test_points: List[Tuple[int, int]] = []
        self.show_test_coords: bool = False
        
        # 字体
        self.font = pygame.font.Font(None, 20)
        self.font_small = pygame.font.Font(None, 16)
        self.font_large = pygame.font.Font(None, 26)
        self.font_title = pygame.font.Font(None, 30)
        
        # 颜色定义
        self.colors = {
            "bg": (25, 25, 30),
            "panel": (45, 45, 50),
            "text": (255, 255, 255),
            "text_dim": (150, 150, 150),
            "text_highlight": (255, 220, 100),
            "accent": (0, 120, 215),
            "accent_hover": (0, 150, 255),
            "success": (0, 180, 0),
            "warning": (255, 180, 0),
            "error": (255, 50, 50),
            "button": (60, 60, 65),
            "button_hover": (80, 80, 85),
            "input": (25, 25, 30),
            "rect": (255, 80, 80),
            "rect_selected": (80, 255, 80),
            "highlight": (255, 255, 0),
        }
        
        # 初始化设备列表
        self.refresh_devices()
        
        # 设置截图视图回调
        self.screenshot_view.on_click_callback = self._on_screenshot_click
        self.screenshot_view.on_mouse_move_callback = self._on_mouse_move
        self.screenshot_view.on_zoom_change_callback = self._on_zoom_change
        
        logger.info("采集器窗口初始化完成")
    
    def refresh_devices(self):
        """刷新设备列表"""
        try:
            self.devices = self.adb.get_devices()
            logger.info(f"刷新设备: {len(self.devices)} 个设备")
            
            if self.devices and not self.selected_device:
                # 自动选择第一个设备
                self.selected_device = self.devices[0]["serial"]
                self.adb.connect_device(self.selected_device)
        except Exception as e:
            logger.error(f"刷新设备失败: {e}")
            self.status_text = f"刷新设备失败: {e}"
            self.status_color = self.colors["error"]
    
    def _on_screenshot_click(self, img_x: int, img_y: int):
        """
        截图点击回调
        
        Args:
            img_x: 图片 X 坐标
            img_y: 图片 Y 坐标
        """
        self.click_position = (img_x, img_y)
        
        # 获取缩放后的坐标
        if self.mapper:
            self.click_zoomed_position = (img_x, img_y)
        else:
            self.click_zoomed_position = (img_x, img_y)
        
        self.current_region = None  # 清除当前区域，等待识别
        
        # 显示区域名称输入
        self.show_name_input = True
        self.region_name_input = ""
        
        # 计算输入框位置
        input_width = 320
        input_height = 45
        input_x = (self.window_width - input_width) // 2
        input_y = (self.window_height - input_height - 50) // 2
        self.name_input_rect = (input_x, input_y, input_width, input_height)
        
        logger.info(f"截图点击: ({img_x}, {img_y})")
        self.status_text = f"点击位置: ({img_x}, {img_y})，请输入区域名称"
        self.status_color = self.colors["text_highlight"]
    
    def _on_mouse_move(self, gui_x: int, gui_y: int):
        """鼠标移动回调"""
        pass
    
    def _on_zoom_change(self, zoom_factor: float):
        """缩放变化回调"""
        logger.debug(f"缩放变化: {zoom_factor:.2f}x")
        self.status_text = f"缩放: {zoom_factor:.2f}x"
        self.status_color = self.colors["text"]
    
    def _draw_button(self, rect: Tuple[int, int, int, int], 
                    text: str, 
                    enabled: bool = True,
                    hovered: bool = False,
                    color: Optional[Tuple[int, int, int]] = None,
                    text_color: Optional[Tuple[int, int, int]] = None):
        """绘制按钮"""
        x, y, w, h = rect
        btn_color = color if color else (self.colors["button_hover"] if hovered else self.colors["button"])
        
        if enabled:
            pygame.draw.rect(self.screen, btn_color, rect, border_radius=6)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 2, border_radius=6)
            
            current_text_color = text_color if text_color else self.colors["text"]
        else:
            btn_color = (100, 100, 100)
            pygame.draw.rect(self.screen, btn_color, rect, border_radius=6)
            current_text_color = self.colors["text_dim"]
        
        # 绘制文字
        text_surf = self.font.render(text, True, current_text_color)
        text_rect = text_surf.get_rect(center=(x + w // 2, y + h // 2))
        self.screen.blit(text_surf, text_rect)
        
        return rect
    
    def _draw_panel(self, rect: Tuple[int, int, int, int], title: str, 
                    title_color: Optional[Tuple[int, int, int]] = None):
        """绘制面板"""
        x, y, w, h = rect
        pygame.draw.rect(self.screen, self.colors["panel"], rect, border_radius=6)
        pygame.draw.rect(self.screen, (120, 120, 120), rect, 2, border_radius=6)
        
        # 标题
        title_surf = self.font.render(title, True, title_color if title_color else self.colors["text"])
        title_rect = title_surf.get_rect(topleft=(x + 12, y + 6))
        self.screen.blit(title_surf, title_rect)
    
    def _draw_status_bar(self):
        """绘制状态栏"""
        status_rect = (0, self.window_height - 32, self.window_width, 32)
        pygame.draw.rect(self.screen, (35, 35, 40), status_rect)
        pygame.draw.line(self.screen, (80, 80, 80), (0, self.window_height - 32), 
                        (self.window_width, self.window_height - 32), 1)
        
        # 状态文本
        status_surf = self.font.render(self.status_text, True, self.status_color)
        status_rect_center = status_surf.get_rect(center=(self.window_width // 2, self.window_height - 16))
        self.screen.blit(status_surf, status_rect_center)
        
        # 缩放信息
        if self.screenshot_view.get_zoom() != 1.0:
            zoom_surf = self.font_small.render(
                f"缩放: {self.screenshot_view.get_zoom():.2f}x", True, self.colors["text_dim"])
            self.screen.blit(zoom_surf, (self.window_width - 100, self.window_height - 28))
    
    def _draw_device_panel(self):
        """绘制设备选择面板"""
        panel_rect = (12, 12, 300, 170)
        self._draw_panel(panel_rect, "设备选择")
        
        # 设备列表
        list_y = 42
        for i, device in enumerate(self.devices[:12]):
            serial = device["serial"]
            state = device["state"]
            is_selected = serial == self.selected_device
            
            item_rect = (22, list_y + i * 26, 276, 26)
            item_color = (60, 60, 65) if not is_selected else (70, 100, 140)
            pygame.draw.rect(self.screen, item_color, item_rect, border_radius=3)
            
            # 设备信息
            if is_selected:
                info_text = "▶ " + serial + " [" + state + "]"
            else:
                info_text = "  " + serial + " [" + state + "]"
            
            text_surf = self.font_small.render(info_text, True, self.colors["text"])
            self.screen.blit(text_surf, (32, list_y + i * 26 + 5))
        
        # 刷新按钮
        refresh_y = list_y + min(len(self.devices), 12) * 26 + 12
        refresh_rect = (22, refresh_y, 90, 32)
        self._draw_button(refresh_rect, "刷新设备", hovered=self._is_hovered(refresh_rect))
        self.refresh_btn_rect = refresh_rect
    
    def _draw_screenshot_panel(self):
        """绘制截图显示面板"""
        panel_rect = (320, 12, self.window_width - 330, self.window_height - 50)
        
        # 绘制面板背景
        pygame.draw.rect(self.screen, self.colors["panel"], panel_rect, border_radius=6)
        pygame.draw.rect(self.screen, (120, 120, 120), panel_rect, 2, border_radius=6)
        
        # 设置截图视图大小
        self.screenshot_view.set_size(panel_rect[2] - 4, panel_rect[3] - 4)
        self.screenshot_view.set_position(panel_rect[0] + 2, panel_rect[1] + 2)
        
        # 更新坐标映射器
        if self.mapper and self.screenshot_view.screenshot_width > 0:
            self.mapper.set_display_size(panel_rect[2] - 4, panel_rect[3] - 4)
    
    def _draw_control_panel(self):
        """绘制控制面板"""
        panel_rect = (12, 195, 300, 250)
        self._draw_panel(panel_rect, "控制")
        
        # 获取截图按钮
        btn_y = 225
        capture_rect = (22, btn_y, 130, 38)
        can_capture = self.selected_device is not None and self.adb.get_connected_serial() is not None
        self._draw_button(capture_rect, "获取截图", enabled=can_capture, 
                         hovered=self._is_hovered(capture_rect))
        self.capture_btn_rect = capture_rect
        
        # 刷新截图按钮
        refresh_img_rect = (162, btn_y, 130, 38)
        self._draw_button(refresh_img_rect, "刷新截图", enabled=can_capture,
                         hovered=self._is_hovered(refresh_img_rect))
        self.refresh_screenshot_btn_rect = refresh_img_rect
        
        # 识别按钮
        identify_rect = (22, btn_y + 48, 130, 38)
        can_identify = self.click_position is not None
        self._draw_button(identify_rect, "自动识别 ⚫", enabled=can_identify,
                         hovered=self._is_hovered(identify_rect))
        self.identify_btn_rect = identify_rect
        
        # 手动调整按钮
        manual_rect = (162, btn_y + 48, 130, 38)
        self._draw_button(manual_rect, "手动调整", enabled=can_identify,
                         hovered=self._is_hovered(manual_rect))
        self.manual_btn_rect = manual_rect
        
        # 保存按钮
        save_rect = (22, btn_y + 96, 130, 38)
        can_save = self.current_region is not None and self.region_name_input.strip()
        self._draw_button(save_rect, "保存区域 💾", enabled=can_save,
                         hovered=self._is_hovered(save_rect),
                         color=self.colors["success"] if can_save else None)
        self.save_btn_rect = save_rect
        
        # 删除按钮
        delete_rect = (162, btn_y + 96, 130, 38)
        can_delete = bool(self.regions)
        self._draw_button(delete_rect, "删除区域 🗑", enabled=can_delete,
                         hovered=self._is_hovered(delete_rect),
                         color=self.colors["error"] if can_delete else None)
        self.delete_btn_rect = delete_rect
        
        # 测试坐标映射按钮
        test_rect = (22, btn_y + 144, 130, 38)
        self._draw_button(test_rect, "测试坐标映射 🧪", 
                         hovered=self._is_hovered(test_rect))
        self.test_btn_rect = test_rect
    
    def _draw_info_panel(self):
        """绘制信息面板"""
        panel_rect = (12, 455, 300, 270)
        self._draw_panel(panel_rect, "区域信息")
        
        info_y = 485
        
        # 显示点击位置
        if self.click_position:
            click_text = f"点击位置"
            click_surf = self.font.render(click_text, True, self.colors["text_highlight"])
            self.screen.blit(click_surf, (22, info_y))
            
            info_y += 25
            x, y = self.click_position
            pixel_text = f"  像素坐标: ({x}, {y})"
            pixel_surf = self.font_small.render(pixel_text, True, self.colors["text"])
            self.screen.blit(pixel_surf, (22, info_y))
            
            info_y += 20
            if self.mapper:
                norm_x, norm_y = self.mapper.normalize_coordinate(x, y)
                norm_text = f"  归一化坐标: ({norm_x:.4f}, {norm_y:.4f})"
                norm_surf = self.font_small.render(norm_text, True, self.colors["text_dim"])
                self.screen.blit(norm_surf, (22, info_y))
            
            info_y += 20
            
            # 缩放信息
            zoom_text = f"  缩放因子: {self.screenshot_view.get_zoom():.2f}x"
            zoom_surf = self.font_small.render(zoom_text, True, self.colors["text_dim"])
            self.screen.blit(zoom_surf, (22, info_y))
            
            info_y += 30
        
        # 显示当前区域信息
        if self.current_region:
            div_y = info_y
            pygame.draw.line(self.screen, (100, 100, 100), (22, div_y), 
                           (290, div_y), 1)
            info_y += 10
            
            info_items = [
                ("名称", self.current_region.get("name", "")),
                ("ID", self.current_region.get("id", "")),
                ("形状", self.current_region.get("shape", "rectangle")),
            ]
            
            for label, value in info_items:
                label_surf = self.font_small.render(f"{label}:", True, self.colors["text_dim"])
                value_surf = self.font_small.render(value, True, self.colors["text"])
                self.screen.blit(label_surf, (22, info_y))
                self.screen.blit(value_surf, (100, info_y))
                info_y += 20
            
            # 边界坐标
            bounds = self.current_region.get("bounds", {})
            info_y += 5
            bounds_label = self.font_small.render("边界坐标:", True, self.colors["text_dim"])
            self.screen.blit(bounds_label, (22, info_y))
            info_y += 20
            
            bounds_items = [
                ("左上", f"({bounds.get('x1', 0):.4f}, {bounds.get('y1', 0):.4f})"),
                ("右下", f"({bounds.get('x2', 0):.4f}, {bounds.get('y2', 0):.4f})"),
                ("宽度", f"{bounds.get('x2', 0) - bounds.get('x1', 0):.4f}"),
                ("高度", f"{bounds.get('y2', 0) - bounds.get('y1', 0):.4f}"),
                ("中心", f"({self.current_region.get('center', {}).get('x', 0):.4f}, "
                         f"{self.current_region.get('center', {}).get('y', 0):.4f})"),
            ]
            
            for label, value in bounds_items:
                label_surf = self.font_small.render(f"  {label}:", True, self.colors["text_dim"])
                value_surf = self.font_small.render(value, True, self.colors["text"])
                self.screen.blit(label_surf, (30, info_y))
                self.screen.blit(value_surf, (130, info_y))
                info_y += 18
        
        # 显示已保存区域列表
        if self.regions:
            info_y += 10
            div_y = info_y
            pygame.draw.line(self.screen, (100, 100, 100), (22, div_y), 
                           (290, div_y), 1)
            info_y += 10
            
            list_label = self.font_small.render(f"已保存区域 ({len(self.regions)}个):", 
                                                True, self.colors["text_highlight"])
            self.screen.blit(list_label, (22, info_y))
            info_y += 20
            
            for i, region in enumerate(self.regions[:8]):
                name = region.get("name", "未命名")
                rid = region.get("id", "")
                item_text = f"  [{i+1}] {name} ({rid})"
                item_surf = self.font_small.render(item_text, True, self.colors["text_dim"])
                self.screen.blit(item_surf, (22, info_y))
                info_y += 18
    
    def _draw_name_input(self):
        """绘制区域名称输入框"""
        if not self.show_name_input:
            return
        
        x, y, w, h = self.name_input_rect
        
        # 面板背景
        panel_rect = (x - 20, y - 40, w + 40, h + 80)
        pygame.draw.rect(self.screen, (40, 40, 45), panel_rect, border_radius=8)
        pygame.draw.rect(self.screen, (120, 120, 120), panel_rect, 2, border_radius=8)
        
        # 标签
        label_surf = self.font.render("请输入区域名称:", True, self.colors["text_highlight"])
        self.screen.blit(label_surf, (x, y - 30))
        
        # 输入框背景
        pygame.draw.rect(self.screen, self.colors["input"], (x, y, w, h), border_radius=5)
        pygame.draw.rect(self.screen, (120, 120, 120), (x, y, w, h), 2, border_radius=5)
        
        # 输入文字
        input_surf = self.font.render(self.region_name_input, True, self.colors["text"])
        self.screen.blit(input_surf, (x + 12, y + 12))
        
        # 光标
        cursor_x = x + 12 + input_surf.get_width() + 3
        cursor_rect = (cursor_x, y + 12, 2, 22)
        pygame.draw.rect(self.screen, self.colors["text"], cursor_rect)
        
        # 提示文字
        if not self.region_name_input:
            hint_surf = self.font_small.render("输入区域名称（如：前往查看）", True, self.colors["text_dim"])
            self.screen.blit(hint_surf, (x + 12, y + 14))
        
        # 确定按钮
        confirm_rect = (x + w + 20, y + 5, 90, h - 10)
        self._draw_button(confirm_rect, "确定 ✓", hovered=self._is_hovered(confirm_rect),
                         color=self.colors["success"])
        self.confirm_btn_rect = confirm_rect
        
        # 取消按钮
        cancel_rect = (x + w + 115, y + 5, 90, h - 10)
        self._draw_button(cancel_rect, "取消 ✗", hovered=self._is_hovered(cancel_rect),
                         color=self.colors["error"])
        self.cancel_btn_rect = cancel_rect
        
        # 输入框焦点指示
        pygame.draw.rect(self.screen, self.colors["accent"], (x - 2, y - 2, w + 4, h + 4), 2, border_radius=5)
    
    def _draw_zoom_panel(self):
        """绘制缩放控制面板"""
        if not self.screenshot_view.screenshot_surface:
            return
        
        # 缩放控制面板位置：截图面板左上角
        panel_rect = (332, 22, 220, 80)
        
        # 背景
        pygame.draw.rect(self.screen, (40, 40, 45), panel_rect, border_radius=5)
        pygame.draw.rect(self.screen, (120, 120, 120), panel_rect, 1, border_radius=5)
        
        # 标题
        title_surf = self.font_small.render("缩放控制", True, self.colors["text_highlight"])
        self.screen.blit(title_surf, (panel_rect[0] + 10, panel_rect[1] + 5))
        
        # 缩放值显示
        zoom_font = pygame.font.Font(None, 28)
        zoom_value = zoom_font.render(f"{self.screenshot_view.get_zoom():.2f}x", 
                                      True, self.colors["text"])
        zoom_rect = zoom_value.get_rect(center=(panel_rect[0] + panel_rect[2] // 2, 
                                                panel_rect[1] + 35))
        self.screen.blit(zoom_value, zoom_rect)
        
        # 缩放按钮
        btn_size = 30
        btn_y = panel_rect[1] + 55
        
        # 缩小
        zoom_out_rect = (panel_rect[0] + 10, btn_y, btn_size, btn_size)
        self._draw_button(zoom_out_rect, "-", hovered=self._is_hovered(zoom_out_rect))
        self.zoom_out_btn_rect = zoom_out_rect
        
        # 重置
        reset_rect = (panel_rect[0] + 10 + btn_size + 5, btn_y, btn_size, btn_size)
        self._draw_button(reset_rect, "↺", hovered=self._is_hovered(reset_rect))
        self.zoom_reset_btn_rect = reset_rect
        
        # 放大
        zoom_in_rect = (panel_rect[0] + 10 + (btn_size + 5) * 2, btn_y, btn_size, btn_size)
        self._draw_button(zoom_in_rect, "+", hovered=self._is_hovered(zoom_in_rect))
        self.zoom_in_btn_rect = zoom_in_rect
    
    def _draw_coordinate_mapping_test(self):
        """绘制坐标映射测试结果"""
        if not self.show_test_coords or not self.test_points:
            return
        
        # 测试面板位置：右侧
        panel_rect = (self.window_width - 250, 12, 238, 200)
        self._draw_panel(panel_rect, "坐标映射测试", self.colors["success"])
        
        info_y = 42
        
        # 标题
        title_surf = self.font.render("测试鼠标点击坐标映射", True, self.colors["text"])
        self.screen.blit(title_surf, (panel_rect[0] + 10, info_y))
        info_y += 25
        
        # 当前指针位置
        mouse_pos = pygame.mouse.get_pos() if pygame.mouse.get_focused() else (0, 0)
        gui_x, gui_y = mouse_pos
        
        if self.screenshot_view.is_point_in_view(gui_x, gui_y):
            img_x, img_y = self.screenshot_view.gui_to_image(gui_x, gui_y)
            
            current_text = "当前指针位置:"
            current_surf = self.font_small.render(current_text, True, self.colors["text_highlight"])
            self.screen.blit(current_surf, (panel_rect[0] + 10, info_y))
            info_y += 18
            
            coord_text = f"  GUI: ({gui_x}, {gui_y})"
            coord_surf = self.font_small.render(coord_text, True, self.colors["text"])
            self.screen.blit(coord_surf, (panel_rect[0] + 20, info_y))
            info_y += 16
            
            coord_text = f"  图片: ({img_x}, {img_y})"
            coord_surf = self.font_small.render(coord_text, True, self.colors["text"])
            self.screen.blit(coord_surf, (panel_rect[0] + 20, info_y))
            info_y += 16
            
            if self.mapper:
                norm_x, norm_y = self.mapper.normalize_coordinate(img_x, img_y)
                coord_text = f"  归一化: ({norm_x:.4f}, {norm_y:.4f})"
                coord_surf = self.font_small.render(coord_text, True, self.colors["text_dim"])
                self.screen.blit(coord_surf, (panel_rect[0] + 20, info_y))
                info_y += 16
            
            info_y += 8
        
        # 测试点列表
        info_y += 5
        test_label = self.font_small.render(f"测试点 ({len(self.test_points)}个):", 
                                            True, self.colors["text_dim"])
        self.screen.blit(test_label, (panel_rect[0] + 10, info_y))
        info_y += 18
        
        for i, point in enumerate(self.test_points[:10]):
            img_x, img_y = point
            
            # 显示测试点信息
            point_text = f"  [{i+1}] 图片({img_x}, {img_y})"
            point_surf = self.font_small.render(point_text, True, self.colors["text"])
            self.screen.blit(point_surf, (panel_rect[0] + 20, info_y))
            info_y += 16
            
            # 反向验证
            if self.mapper:
                back_x, back_y = self.mapper.screen_to_gui(img_x, img_y)
                # 转换为截图视图坐标
                view_x, view_y = self.screenshot_view.image_to_gui(img_x, img_y)
                verify_text = f"    GUI验证: ({view_x}, {view_y})"
                verify_surf = self.font_small.render(verify_text, True, self.colors["text_dim"])
                self.screen.blit(verify_surf, (panel_rect[0] + 30, info_y))
                info_y += 14
        
        # 清除按钮
        clear_rect = (panel_rect[0] + panel_rect[2] - 80, panel_rect[1] + panel_rect[3] - 30, 70, 25)
        self._draw_button(clear_rect, "清除", hovered=self._is_hovered(clear_rect))
    
    def _is_hovered(self, rect: Tuple[int, int, int, int]) -> bool:
        """判断鼠标是否悬停在矩形区域"""
        mouse_pos = pygame.mouse.get_pos()
        return (rect[0] <= mouse_pos[0] < rect[0] + rect[2] and 
                rect[1] <= mouse_pos[1] < rect[1] + rect[3])
    
    def _handle_click(self, pos: Tuple[int, int]):
        """处理鼠标点击"""
        x, y = pos
        
        # 刷新设备按钮
        if hasattr(self, 'refresh_btn_rect') and self._is_hovered(self.refresh_btn_rect):
            self.refresh_devices()
            return
        
        # 获取截图按钮
        if hasattr(self, 'capture_btn_rect') and self._is_hovered(self.capture_btn_rect):
            self._capture_screenshot()
            return
        
        # 刷新截图按钮
        if hasattr(self, 'refresh_screenshot_btn_rect') and self._is_hovered(self.refresh_screenshot_btn_rect):
            self._capture_screenshot()
            return
        
        # 识别按钮
        if hasattr(self, 'identify_btn_rect') and self._is_hovered(self.identify_btn_rect):
            self._identify_region()
            return
        
        # 手动调整按钮
        if hasattr(self, 'manual_btn_rect') and self._is_hovered(self.manual_btn_rect):
            self._enter_manual_mode()
            return
        
        # 保存按钮
        if hasattr(self, 'save_btn_rect') and self._is_hovered(self.save_btn_rect):
            self._save_region()
            return
        
        # 删除按钮
        if hasattr(self, 'delete_btn_rect') and self._is_hovered(self.delete_btn_rect):
            self._delete_selected_region()
            return
        
        # 测试坐标映射按钮
        if hasattr(self, 'test_btn_rect') and self._is_hovered(self.test_btn_rect):
            self._toggle_test_coords()
            return
        
        # 缩放按钮
        if hasattr(self, 'zoom_out_btn_rect') and self._is_hovered(self.zoom_out_btn_rect):
            self.screenshot_view.zoom_out(0.1)
            return
        
        if hasattr(self, 'zoom_reset_btn_rect') and self._is_hovered(self.zoom_reset_btn_rect):
            self.screenshot_view.reset_zoom()
            return
        
        if hasattr(self, 'zoom_in_btn_rect') and self._is_hovered(self.zoom_in_btn_rect):
            self.screenshot_view.zoom_in(0.1)
            return
        
        # 确认名称输入
        if self.show_name_input and hasattr(self, 'confirm_btn_rect') and self._is_hovered(self.confirm_btn_rect):
            self._confirm_name_input()
            return
        
        # 取消名称输入
        if self.show_name_input and hasattr(self, 'cancel_btn_rect') and self._is_hovered(self.cancel_btn_rect):
            self.show_name_input = False
            self.status_text = "已取消"
            self.status_color = self.colors["text_dim"]
            return
        
        # 坐标映射测试清除按钮
        if self.show_test_coords:
            test_panel_rect = (self.window_width - 250, 12, 238, 200)
            clear_rect = (test_panel_rect[0] + test_panel_rect[2] - 80, 
                         test_panel_rect[1] + test_panel_rect[3] - 30, 70, 25)
            if self._is_hovered(clear_rect):
                self.test_points.clear()
                return
        
        # 截图视图点击
        img_x, img_y = self.screenshot_view.handle_click(x, y)
        
        # 记录测试点
        if img_x is not None and self.show_test_coords:
            # 避免重复添加相同点
            if not self.test_points or self.test_points[-1] != (img_x, img_y):
                self.test_points.append((img_x, img_y))
    
    def _capture_screenshot(self):
        """获取截图"""
        if not self.adb.get_connected_serial():
            self.status_text = "未连接设备"
            self.status_color = self.colors["error"]
            return
        
        success, data, width, height = self.screenshot_mgr.capture()
        
        if success:
            self.screenshot_view.load_screenshot(data)
            
            # 更新坐标映射器
            panel_rect = (320, 12, self.window_width - 330, self.window_height - 50)
            if not self.mapper:
                self.mapper = CoordinateMapper(
                    width, height,
                    panel_rect[2] - 4, panel_rect[3] - 4,
                    self.screenshot_view.get_zoom()
                )
            else:
                self.mapper.set_screen_size(width, height)
                self.mapper.set_display_size(panel_rect[2] - 4, panel_rect[3] - 4)
                self.mapper.set_zoom(self.screenshot_view.get_zoom())
            
            # 连接映射器和视图
            self.screenshot_view.set_mapper(self.mapper)
            
            # 更新设备信息
            self.config.update_device_info(width, height)
            
            self.status_text = f"截图获取成功: {width}x{height}"
            self.status_color = self.colors["success"]
            
            # 保存截图文件
            filepath = self.screenshot_mgr.save_screenshot()
            if filepath:
                logger.info(f"截图保存: {filepath}")
        else:
            self.status_text = "截图获取失败"
            self.status_color = self.colors["error"]
    
    def _identify_region(self):
        """
        自动识别按钮区域（占位符实现）
        
        阶段 3 将实现基于颜色分析和连通区域的自动识别。
        当前版本手动指定一个示例区域。
        """
        if not self.click_position:
            self.status_text = "请先点击按钮位置"
            self.status_color = self.colors["warning"]
            return
        
        click_x, click_y = self.click_position
        
        # 获取缩放因子
        zoom = self.screenshot_view.get_zoom()
        
        # 示例区域大小（考虑缩放）
        base_width = 200
        base_height = 80
        region_width = int(base_width * zoom)
        region_height = int(base_height * zoom)
        
        # 计算区域边界
        x1 = max(0, click_x - region_width // 2)
        y1 = max(0, click_y - region_height // 2)
        x2 = min(self.screenshot_view.screenshot_width, click_x + region_width // 2)
        y2 = min(self.screenshot_view.screenshot_height, click_y + region_height // 2)
        
        # 计算中心点
        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        
        # 创建区域数据（归一化坐标）
        self.current_region = {
            "id": f"region_{len(self.regions) + 1:03d}",
            "name": "未命名",
            "shape": "rectangle",
            "coordinate_type": "normalized",
            "bounds": {
                "x1": x1 / self.screenshot_view.screenshot_width,
                "y1": y1 / self.screenshot_view.screenshot_height,
                "x2": x2 / self.screenshot_view.screenshot_width,
                "y2": y2 / self.screenshot_view.screenshot_height
            },
            "center": {
                "x": center_x / self.screenshot_view.screenshot_width,
                "y": center_y / self.screenshot_view.screenshot_height
            },
            "detection": {
                "method": "manual",
                "click_x": click_x,
                "click_y": click_y,
                "zoom_factor": zoom
            },
            "color_info": {
                "click_pixel_hsv": [0, 0, 0],  # 阶段 3 实现
                "tolerance": self.detection_params["color_tolerance"]
            }
        }
        
        # 转换为 GUI 坐标绘制
        self.screenshot_view.clear_rectangles()
        self.screenshot_view.add_rectangle(
            int(x1), int(y1), int(x2), int(y2),
            color=self.colors["rect"],
            label=self.current_region["name"],
            selected=True
        )
        
        self.status_text = f"区域识别: ({int(x1)}, {int(y1)}) - ({int(x2)}, {int(y2)})"
        self.status_color = self.colors["warning"]
    
    def _enter_manual_mode(self):
        """进入手动调整模式"""
        if not self.current_region:
            self.status_text = "请先识别区域"
            self.status_color = self.colors["warning"]
            return
        
        self.status_text = "手动调整模式: 拖动矩形边框调整区域"
        self.status_color = self.colors["accent"]
    
    def _save_region(self):
        """保存当前区域"""
        if not self.current_region or not self.region_name_input.strip():
            self.status_text = "请输入区域名称"
            self.status_color = self.colors["warning"]
            return
        
        # 更新区域名称
        self.current_region["name"] = self.region_name_input.strip()
        
        # 添加到配置
        self.regions.append(self.current_region)
        self.config.add_region(self.current_region)
        
        self.status_text = f"区域保存: {self.region_name_input.strip()}"
        self.status_color = self.colors["success"]
        
        # 清除当前状态
        self.show_name_input = False
        self.region_name_input = ""
        self.current_region = None
        self.click_position = None
        self.screenshot_view.clear_rectangles()
        self.screenshot_view.clear_highlight()
    
    def _delete_selected_region(self):
        """删除选中的区域"""
        if not self.regions:
            self.status_text = "没有可删除的区域"
            self.status_color = self.colors["text_dim"]
            return
        
        # 删除最后一个区域（简单实现）
        deleted = self.regions.pop()
        self.config.remove_region(deleted["id"])
        
        self.status_text = f"已删除区域: {deleted.get('name', '未命名')}"
        self.status_color = self.colors["warning"]
    
    def _toggle_test_coords(self):
        """切换坐标映射测试显示"""
        self.show_test_coords = not self.show_test_coords
        
        if self.show_test_coords:
            self.status_text = "坐标映射测试模式: 点击截图记录测试点"
            self.status_color = self.colors["success"]
            if not self.test_points:
                self.status_text += " (点击截图进行测试)"
        else:
            self.status_text = "坐标映射测试已关闭"
            self.status_color = self.colors["text_dim"]
            self.test_points.clear()
    
    def _confirm_name_input(self):
        """确认区域名称输入"""
        if self.region_name_input.strip():
            self.show_name_input = False
            self.status_text = f"名称已设置: {self.region_name_input.strip()}"
            self.status_color = self.colors["success"]
        else:
            self.status_text = "请输入区域名称"
            self.status_color = self.colors["warning"]
    
    def _handle_key(self, event: pygame.event.Event):
        """处理键盘事件"""
        if self.show_name_input:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN:
                    self._confirm_name_input()
                elif event.key == pygame.K_ESCAPE:
                    self.show_name_input = False
                    self.status_text = "已取消"
                    self.status_color = self.colors["text_dim"]
                elif event.key == pygame.K_BACKSPACE:
                    self.region_name_input = self.region_name_input[:-1]
                else:
                    # 接受中文和英文字符
                    if event.unicode and len(event.unicode) == 1:
                        char = event.unicode
                        if char.isprintable():
                            self.region_name_input += char
        
        # 全局快捷键
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE and not self.show_name_input:
                # 取消当前操作
                self.current_region = None
                self.click_position = None
                self.screenshot_view.clear_rectangles()
                self.screenshot_view.clear_highlight()
                self.status_text = "已取消当前操作"
                self.status_color = self.colors["text_dim"]
            
            if event.key == pygame.K_r:
                # R 键刷新截图
                self._capture_screenshot()
            
            if event.key == pygame.K_z:
                # Z 键缩放
                if pygame.key.get_modifiers() & pygame.KMOD_SHIFT:
                    self.screenshot_view.zoom_out(0.1)
                else:
                    self.screenshot_view.zoom_in(0.1)
    
    def _draw_rectangles(self):
        """绘制已采集的区域"""
        for i, region in enumerate(self.regions):
            bounds = region.get("bounds", {})
            x1 = bounds.get("x1", 0) * self.screenshot_view.screenshot_width
            y1 = bounds.get("y1", 0) * self.screenshot_view.screenshot_height
            x2 = bounds.get("x2", 0) * self.screenshot_view.screenshot_width
            y2 = bounds.get("y2", 0) * self.screenshot_view.screenshot_height
            
            # 检查是否是当前选中的区域
            is_current = (self.current_region and 
                         self.current_region.get("id") == region.get("id"))
            
            color = self.colors["rect_selected"] if is_current else self.colors["rect"]
            label = region.get("name", "")
            selected = is_current
            
            self.screenshot_view.add_rectangle(
                int(x1), int(y1), int(x2), int(y2),
                color=color,
                label=label,
                selected=selected
            )
    
    def run(self):
        """运行主循环"""
        clock = pygame.time.Clock()
        running = True
        cursor_visible = True
        
        # 设置光标
        pygame.mouse.set_visible(True)
        
        while running:
            # 事件处理
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:  # 左键
                        self._handle_click(event.pos)
                elif event.type == pygame.MOUSEMOTION:
                    self.screenshot_view.handle_mouse_move(event.pos[0], event.pos[1])
                elif event.type == pygame.KEYDOWN:
                    self._handle_key(event)
            
            # 绘制
            self.screen.fill(self.colors["bg"])
            
            # 绘制各个面板
            self._draw_device_panel()
            self._draw_screenshot_panel()
            self._draw_control_panel()
            self._draw_info_panel()
            self._draw_zoom_panel()
            
            # 绘制截图
            mouse_pos = pygame.mouse.get_pos() if pygame.mouse.get_focused() else None
            self.screenshot_view.draw(mouse_pos)
            
            # 绘制已采集的区域
            self._draw_rectangles()
            
            # 绘制名称输入框
            self._draw_name_input()
            
            # 绘制坐标映射测试
            self._draw_coordinate_mapping_test()
            
            # 绘制状态栏
            self._draw_status_bar()
            
            # 更新显示
            pygame.display.flip()
            clock.tick(60)
        
        pygame.quit()


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.DEBUG)
    
    # 设置日志
    logging.info("启动坐标采集器 (阶段 2)")
    
    # 创建并运行窗口
    window = CollectorWindow()
    window.run()
