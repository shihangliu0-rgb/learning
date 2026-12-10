"""
自动化执行器窗口模块

程序 B 的主 GUI 界面。
"""

import logging
import os
from typing import Optional, List, Tuple, Dict, Any

import pygame

from core.adb_controller import ADBController, find_adb
from core.screenshot import ScreenshotManager
from core.coordinate_mapper import CoordinateMapper
from core.config_manager import ConfigManager

logger = logging.getLogger(__name__)


class ExecutorWindow:
    """
    自动化执行器主窗口
    
    提供设备选择、截图显示、动作序列执行等功能。
    """
    
    def __init__(self, config_dir: str = "config"):
        """初始化执行器窗口"""
        pygame.init()
        
        # 窗口设置
        self.window_width = 1200
        self.window_height = 800
        self.screen = pygame.display.set_mode((self.window_width, self.window_height))
        pygame.display.set_caption("Android 自动化执行器")
        
        # 配置管理
        self.config = ConfigManager(config_dir)
        
        # ADB 控制器
        adb_path = self.config.settings.get("adb_path", "adb")
        self.adb = ADBController(adb_path=adb_path)
        
        # 截图管理
        screenshot_dir = self.config.settings.get("screenshot_dir", "logs/screenshots")
        self.screenshot_mgr = ScreenshotManager(self.adb, screenshot_dir)
        
        # 坐标映射器
        self.mapper: Optional[CoordinateMapper] = None
        
        # 设备列表
        self.devices: List[Dict[str, str]] = []
        self.selected_device: Optional[str] = None
        
        # 执行状态
        self.is_running: bool = False
        self.is_paused: bool = False
        
        # 颜色定义
        self.colors = {
            "bg": (30, 30, 30),
            "panel": (50, 50, 50),
            "text": (255, 255, 255),
            "text_dim": (150, 150, 150),
            "accent": (0, 120, 215),
            "success": (0, 180, 0),
            "warning": (255, 180, 0),
            "error": (255, 50, 50),
            "button": (60, 60, 60),
            "button_hover": (80, 80, 80),
            "running": (0, 100, 200),
            "paused": (200, 150, 0),
        }
        
        # 初始化设备列表
        self.refresh_devices()
        
        # 字体
        self.font = pygame.font.Font(None, 20)
        self.font_small = pygame.font.Font(None, 16)
        
        logger.info("执行器窗口初始化完成")
    
    def refresh_devices(self):
        """刷新设备列表"""
        try:
            self.devices = self.adb.get_devices()
            logger.info(f"刷新设备: {len(self.devices)} 个设备")
            
            if self.devices and not self.selected_device:
                self.selected_device = self.devices[0]["serial"]
                self.adb.connect_device(self.selected_device)
        except Exception as e:
            logger.error(f"刷新设备失败: {e}")
    
    def _draw_button(self, rect: Tuple[int, int, int, int], 
                    text: str, 
                    enabled: bool = True,
                    hovered: bool = False,
                    color: Optional[tuple] = None):
        """绘制按钮"""
        x, y, w, h = rect
        btn_color = color if color else (self.colors["button_hover"] if hovered else self.colors["button"])
        
        if enabled:
            pygame.draw.rect(self.screen, btn_color, rect, border_radius=5)
            pygame.draw.rect(self.screen, (100, 100, 100), rect, 2, border_radius=5)
            
            text_color = self.colors["text"]
        else:
            btn_color = (100, 100, 100)
            pygame.draw.rect(self.screen, btn_color, rect, border_radius=5)
            text_color = self.colors["text_dim"]
        
        text_surf = self.font.render(text, True, text_color)
        text_rect = text_surf.get_rect(center=(x + w // 2, y + h // 2))
        self.screen.blit(text_surf, text_rect)
        
        return rect
    
    def _is_hovered(self, rect: Tuple[int, int, int, int]) -> bool:
        """判断鼠标是否悬停在矩形区域"""
        mouse_pos = pygame.mouse.get_pos()
        return (rect[0] <= mouse_pos[0] < rect[0] + rect[2] and 
                rect[1] <= mouse_pos[1] < rect[1] + rect[3])
    
    def _draw_panel(self, rect: Tuple[int, int, int, int], title: str):
        """绘制面板"""
        x, y, w, h = rect
        pygame.draw.rect(self.screen, self.colors["panel"], rect, border_radius=5)
        pygame.draw.rect(self.screen, (100, 100, 100), rect, 2, border_radius=5)
        
        title_surf = self.font.render(title, True, self.colors["text"])
        title_rect = title_surf.get_rect(topleft=(x + 10, y + 5))
        self.screen.blit(title_surf, title_rect)
    
    def _draw_status_bar(self, status_text: str):
        """绘制状态栏"""
        status_rect = (0, self.window_height - 30, self.window_width, 30)
        pygame.draw.rect(self.screen, (40, 40, 40), status_rect)
        
        status_surf = self.font_small.render(status_text, True, self.colors["text"])
        status_rect_center = status_surf.get_rect(center=(self.window_width // 2, self.window_height - 15))
        self.screen.blit(status_surf, status_rect_center)
    
    def _draw_device_panel(self):
        """绘制设备选择面板"""
        panel_rect = (10, 10, 280, 150)
        self._draw_panel(panel_rect, "设备选择")
        
        list_y = 40
        for i, device in enumerate(self.devices[:10]):
            serial = device["serial"]
            state = device["state"]
            is_selected = serial == self.selected_device
            
            item_rect = (20, list_y + i * 25, 260, 25)
            item_color = (60, 60, 60) if not is_selected else (70, 100, 140)
            pygame.draw.rect(self.screen, item_color, item_rect, border_radius=3)
            
            info_text = f"{serial} [{state}]"
            if is_selected:
                info_text = "▶ " + info_text
            
            text_surf = self.font_small.render(info_text, True, self.colors["text"])
            self.screen.blit(text_surf, (30, list_y + i * 25 + 5))
        
        refresh_rect = (20, list_y + min(len(self.devices), 10) * 25 + 10, 80, 30)
        self._draw_button(refresh_rect, "刷新", hovered=self._is_hovered(refresh_rect))
    
    def _draw_screenshot_panel(self):
        """绘制截图显示面板"""
        panel_rect = (300, 10, self.window_width - 310, self.window_height - 50)
        
        pygame.draw.rect(self.screen, self.colors["panel"], panel_rect, border_radius=5)
        pygame.draw.rect(self.screen, (100, 100, 100), panel_rect, 2, border_radius=5)
    
    def _draw_control_panel(self):
        """绘制控制面板"""
        panel_rect = (10, 170, 280, 250)
        self._draw_panel(panel_rect, "控制")
        
        btn_y = 200
        
        # 获取截图按钮
        capture_rect = (20, btn_y, 120, 35)
        can_capture = self.selected_device is not None and self.adb.get_connected_serial() is not None
        self._draw_button(capture_rect, "获取截图", enabled=can_capture, 
                         hovered=self._is_hovered(capture_rect))
        self.capture_btn_rect = capture_rect
        
        # 开始按钮
        start_rect = (20, btn_y + 45, 120, 35)
        can_start = not self.is_running
        self._draw_button(start_rect, "开始", enabled=can_start,
                         hovered=self._is_hovered(start_rect),
                         color=self.colors["success"] if can_start else None)
        self.start_btn_rect = start_rect
        
        # 暂停按钮
        pause_rect = (150, btn_y + 45, 120, 35)
        can_pause = self.is_running and not self.is_paused
        self._draw_button(pause_rect, "暂停", enabled=can_pause,
                         hovered=self._is_hovered(pause_rect),
                         color=self.colors["warning"] if can_pause else None)
        self.pause_btn_rect = pause_rect
        
        # 继续按钮
        continue_rect = (20, btn_y + 90, 120, 35)
        can_continue = self.is_running and self.is_paused
        self._draw_button(continue_rect, "继续", enabled=can_continue,
                         hovered=self._is_hovered(continue_rect),
                         color=self.colors["success"] if can_continue else None)
        self.continue_btn_rect = continue_rect
        
        # 停止按钮
        stop_rect = (150, btn_y + 90, 120, 35)
        can_stop = self.is_running
        self._draw_button(stop_rect, "停止", enabled=can_stop,
                         hovered=self._is_hovered(stop_rect),
                         color=self.colors["error"] if can_stop else None)
        self.stop_btn_rect = stop_rect
        
        # 状态显示
        status_y = btn_y + 140
        if self.is_running:
            status_text = "运行中..."
            status_color = self.colors["running"]
        elif self.is_paused:
            status_text = "已暂停"
            status_color = self.colors["paused"]
        else:
            status_text = "就绪"
            status_color = self.colors["text_dim"]
        
        status_surf = self.font.render(status_text, True, status_color)
        self.screen.blit(status_surf, (20, status_y))
    
    def _draw_log_panel(self):
        """绘制日志面板"""
        panel_rect = (300, self.window_height - 100, self.window_width - 310, 90)
        self._draw_panel(panel_rect, "执行日志")
        
        # 日志显示区域
        log_text = "日志区域..." if not self.is_running else "执行中..."
        log_surf = self.font_small.render(log_text, True, self.colors["text_dim"])
        self.screen.blit(log_surf, (panel_rect[0] + 10, panel_rect[1] + 30))
    
    def _handle_click(self, pos: Tuple[int, int]):
        """处理鼠标点击"""
        x, y = pos
        
        # 刷新设备按钮
        refresh_rect = (20, 40 + min(len(self.devices), 10) * 25 + 10, 80, 30)
        if self._is_hovered(refresh_rect):
            self.refresh_devices()
            return
        
        # 获取截图按钮
        if hasattr(self, 'capture_btn_rect') and self._is_hovered(self.capture_btn_rect):
            self._capture_screenshot()
            return
        
        # 开始按钮
        if hasattr(self, 'start_btn_rect') and self._is_hovered(self.start_btn_rect):
            self._start_execution()
            return
        
        # 暂停按钮
        if hasattr(self, 'pause_btn_rect') and self._is_hovered(self.pause_btn_rect):
            self._pause_execution()
            return
        
        # 继续按钮
        if hasattr(self, 'continue_btn_rect') and self._is_hovered(self.continue_btn_rect):
            self._continue_execution()
            return
        
        # 停止按钮
        if hasattr(self, 'stop_btn_rect') and self._is_hovered(self.stop_btn_rect):
            self._stop_execution()
            return
    
    def _capture_screenshot(self):
        """获取截图"""
        if not self.adb.get_connected_serial():
            return
        
        success, data, width, height = self.screenshot_mgr.capture()
        
        if success:
            # 更新坐标映射器
            panel_rect = (300, 10, self.window_width - 310, self.window_height - 50)
            self.mapper = CoordinateMapper(
                width, height,
                panel_rect[2], panel_rect[3]
            )
            logger.info(f"截图获取成功: {width}x{height}")
    
    def _start_execution(self):
        """开始执行"""
        logger.info("开始执行动作序列")
        self.is_running = True
        self.is_paused = False
    
    def _pause_execution(self):
        """暂停执行"""
        logger.info("暂停执行")
        self.is_paused = True
    
    def _continue_execution(self):
        """继续执行"""
        logger.info("继续执行")
        self.is_paused = False
    
    def _stop_execution(self):
        """停止执行"""
        logger.info("停止执行")
        self.is_running = False
        self.is_paused = False
    
    def run(self):
        """运行主循环"""
        clock = pygame.time.Clock()
        running = True
        
        while running:
            # 事件处理
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        self._handle_click(event.pos)
            
            # 绘制
            self.screen.fill(self.colors["bg"])
            
            self._draw_device_panel()
            self._draw_screenshot_panel()
            self._draw_control_panel()
            self._draw_log_panel()
            
            self._draw_status_bar("就绪" if not self.is_running else 
                                 ("运行中..." if not self.is_paused else "已暂停"))
            
            pygame.display.flip()
            clock.tick(60)
        
        pygame.quit()


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    window = ExecutorWindow()
    window.run()
