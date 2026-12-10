"""
配置管理模块

负责 JSON 配置文件的读写操作。
"""

import json
import logging
import os
import threading
from typing import Dict, List, Optional, Any
from pathlib import Path

logger = logging.getLogger(__name__)


class ConfigManager:
    """
    配置管理器
    
    负责管理 coordinates.json 和 settings.json 的读写。
    支持线程安全的写入操作，避免程序意外退出导致文件损坏。
    """
    
    def __init__(self, config_dir: str = "config"):
        """
        初始化配置管理器
        
        Args:
            config_dir: 配置文件目录
        """
        self.config_dir = Path(config_dir)
        self.coordinates_file = self.config_dir / "coordinates.json"
        self.settings_file = self.config_dir / "settings.json"
        
        self._write_lock = threading.Lock()
        
        # 确保配置目录存在
        self.config_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载配置
        self.settings = self._load_settings()
        self.coordinates = self._load_coordinates()
    
    def _load_settings(self) -> Dict[str, Any]:
        """加载 settings.json"""
        if self.settings_file.exists():
            try:
                with open(self.settings_file, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                logger.info(f"加载设置: {self.settings_file}")
                return settings
            except json.JSONDecodeError as e:
                logger.error(f"settings.json 解析失败: {e}")
                return self._default_settings()
            except Exception as e:
                logger.error(f"加载 settings.json 失败: {e}")
                return self._default_settings()
        else:
            logger.warning(f"settings.json 不存在: {self.settings_file}")
            return self._default_settings()
    
    def _load_coordinates(self) -> Dict[str, Any]:
        """加载 coordinates.json"""
        if self.coordinates_file.exists():
            try:
                with open(self.coordinates_file, 'r', encoding='utf-8') as f:
                    coords = json.load(f)
                logger.info(f"加载坐标配置: {self.coordinates_file}")
                return coords
            except json.JSONDecodeError as e:
                logger.error(f"coordinates.json 解析失败: {e}")
                return self._default_coordinates()
            except Exception as e:
                logger.error(f"加载 coordinates.json 失败: {e}")
                return self._default_coordinates()
        else:
            logger.warning(f"coordinates.json 不存在: {self.coordinates_file}")
            return self._default_coordinates()
    
    def _default_settings(self) -> Dict[str, Any]:
        """默认设置"""
        return {
            "adb_path": "adb",
            "default_device": None,
            "screenshot_dir": "logs/screenshots",
            "timeout_ms": 5000,
            "retry_count": 3
        }
    
    def _default_coordinates(self) -> Dict[str, Any]:
        """默认坐标配置"""
        return {
            "version": 1,
            "device": {
                "width": 0,
                "height": 0
            },
            "game": {
                "name": ""
            },
            "regions": []
        }
    
    def save_settings(self, settings: Optional[Dict[str, Any]] = None) -> bool:
        """
        保存设置到 settings.json
        
        Args:
            settings: 要保存的设置，如果为 None 则保存当前设置
            
        Returns:
            保存成功返回 True
        """
        if settings is not None:
            self.settings = settings
        
        with self._write_lock:
            try:
                # 写入临时文件，确保数据完整
                temp_file = self.settings_file.with_suffix('.tmp')
                with open(temp_file, 'w', encoding='utf-8') as f:
                    json.dump(self.settings, f, indent=2, ensure_ascii=False)
                
                # 重命名为正式文件
                temp_file.rename(self.settings_file)
                logger.info(f"保存设置: {self.settings_file}")
                return True
            except Exception as e:
                logger.error(f"保存 settings.json 失败: {e}")
                # 清理临时文件
                if temp_file.exists():
                    temp_file.unlink()
                return False
    
    def save_coordinates(self, coordinates: Optional[Dict[str, Any]] = None) -> bool:
        """
        保存坐标配置到 coordinates.json
        
        Args:
            coordinates: 要保存的坐标配置，如果为 None 则保存当前配置
            
        Returns:
            保存成功返回 True
        """
        if coordinates is not None:
            self.coordinates = coordinates
        
        with self._write_lock:
            try:
                # 写入临时文件，确保数据完整
                temp_file = self.coordinates_file.with_suffix('.tmp')
                with open(temp_file, 'w', encoding='utf-8') as f:
                    json.dump(self.coordinates, f, indent=2, ensure_ascii=False)
                
                # 重命名为正式文件
                temp_file.rename(self.coordinates_file)
                logger.info(f"保存坐标配置: {self.coordinates_file}")
                return True
            except Exception as e:
                logger.error(f"保存 coordinates.json 失败: {e}")
                # 清理临时文件
                if temp_file.exists():
                    temp_file.unlink()
                return False
    
    def update_device_info(self, width: int, height: int):
        """
        更新设备信息
        
        Args:
            width: 设备屏幕宽度
            height: 设备屏幕高度
        """
        self.coordinates["device"] = {
            "width": width,
            "height": height
        }
        self.save_coordinates()
    
    def update_game_info(self, name: str):
        """
        更新游戏名称
        
        Args:
            name: 游戏名称
        """
        self.coordinates["game"] = {
            "name": name
        }
        self.save_coordinates()
    
    def add_region(self, region: Dict[str, Any]) -> bool:
        """
        添加一个区域到配置
        
        Args:
            region: 区域数据字典
            
        Returns:
            添加成功返回 True
        """
        if "regions" not in self.coordinates:
            self.coordinates["regions"] = []
        
        self.coordinates["regions"].append(region)
        return self.save_coordinates()
    
    def remove_region(self, region_id: str) -> bool:
        """
        删除指定 ID 的区域
        
        Args:
            region_id: 要删除的区域 ID
            
        Returns:
            删除成功返回 True
        """
        if "regions" not in self.coordinates:
            return False
        
        original_len = len(self.coordinates["regions"])
        self.coordinates["regions"] = [
            r for r in self.coordinates["regions"] 
            if r.get("id") != region_id
        ]
        
        if len(self.coordinates["regions"]) < original_len:
            return self.save_coordinates()
        return False
    
    def update_region(self, region_id: str, updates: Dict[str, Any]) -> bool:
        """
        更新指定 ID 的区域
        
        Args:
            region_id: 要更新的区域 ID
            updates: 要更新的字段
            
        Returns:
            更新成功返回 True
        """
        if "regions" not in self.coordinates:
            return False
        
        for region in self.coordinates["regions"]:
            if region.get("id") == region_id:
                region.update(updates)
                return self.save_coordinates()
        
        return False
    
    def get_regions(self) -> List[Dict[str, Any]]:
        """获取所有区域列表"""
        return self.coordinates.get("regions", [])
    
    def get_region_by_id(self, region_id: str) -> Optional[Dict[str, Any]]:
        """
        根据 ID 获取区域
        
        Args:
            region_id: 区域 ID
            
        Returns:
            区域数据，如果未找到返回 None
        """
        for region in self.coordinates.get("regions", []):
            if region.get("id") == region_id:
                return region
        return None
    
    def get_region_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        根据名称获取区域
        
        Args:
            name: 区域名称
            
        Returns:
            区域数据，如果未找到返回 None
        """
        for region in self.coordinates.get("regions", []):
            if region.get("name") == name:
                return region
        return None
    
    def get_device_info(self) -> Dict[str, int]:
        """获取设备信息"""
        return self.coordinates.get("device", {"width": 0, "height": 0})
    
    def get_game_info(self) -> Dict[str, str]:
        """获取游戏信息"""
        return self.coordinates.get("game", {"name": ""})
    
    def clear_regions(self) -> bool:
        """清除所有区域"""
        self.coordinates["regions"] = []
        return self.save_coordinates()
    
    def get_coordinates_file_path(self) -> str:
        """获取 coordinates.json 文件路径"""
        return str(self.coordinates_file)
    
    def get_settings_file_path(self) -> str:
        """获取 settings.json 文件路径"""
        return str(self.settings_file)


# 便利函数
def load_json(filepath: str) -> Optional[Dict[str, Any]]:
    """
    加载 JSON 文件
    
    Args:
        filepath: 文件路径
        
    Returns:
        解析后的字典，如果失败返回 None
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logging.error(f"加载 JSON 失败: {e}")
        return None


def save_json(filepath: str, data: Dict[str, Any], atomic: bool = True) -> bool:
    """
    保存数据到 JSON 文件
    
    Args:
        filepath: 文件路径
        data: 要保存的数据
        atomic: 是否使用原子写入（先写临时文件再重命名）
        
    Returns:
        保存成功返回 True
    """
    try:
        if atomic:
            # 写入临时文件
            temp_file = Path(filepath).with_suffix('.tmp')
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            temp_file.rename(filepath)
        else:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        logging.error(f"保存 JSON 失败: {e}")
        return False


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.DEBUG)
    
    config = ConfigManager()
    
    print("设置文件:", config.get_settings_file_path())
    print("坐标文件:", config.get_coordinates_file_path())
    print("设置:", config.settings)
    print("坐标:", config.coordinates)
    
    # 测试添加区域
    test_region = {
        "id": "region_001",
        "name": "测试按钮",
        "shape": "rectangle",
        "coordinate_type": "normalized",
        "bounds": {"x1": 0.25, "y1": 0.72, "x2": 0.75, "y2": 0.80},
        "center": {"x": 0.50, "y": 0.76}
    }
    
    config.add_region(test_region)
    print("区域列表:", config.get_regions())
