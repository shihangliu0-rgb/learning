"""
ADB 控制层模块

提供 ADB 连接、设备管理、命令执行等功能。
所有 ADB 操作通过此模块统一封装。
"""

import subprocess
import logging
import os
from typing import List, Tuple, Optional, Dict, Any

logger = logging.getLogger(__name__)


class ADBController:
    """
    ADB 控制器类
    
    负责管理 Android 设备连接和 ADB 命令执行。
    支持 Windows 平台，使用 subprocess 执行 ADB 命令。
    """
    
    def __init__(self, adb_path: str = "adb", timeout: int = 5000):
        """
        初始化 ADB 控制器
        
        Args:
            adb_path: adb 可执行文件路径，默认为 "adb"（使用系统 PATH）
            timeout: 命令执行超时时间（毫秒）
        """
        self.adb_path = adb_path
        self.timeout = timeout
        self._devices: List[Dict[str, str]] = []
        self._connected_serial: Optional[str] = None
        
    def _run_command(self, args: List[str], timeout_sec: float = None) -> Tuple[int, str, str]:
        """
        执行 ADB 命令
        
        Args:
            args: 命令参数列表
            timeout_sec: 超时时间（秒），默认使用 self.timeout 转换的值
            
        Returns:
            (返回码, stdout, stderr) 元组
        """
        cmd = [self.adb_path] + args
        try:
            timeout_sec = timeout_sec or (self.timeout / 1000.0)
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_sec
            )
            return result.returncode, result.stdout.strip(), result.stderr.strip()
        except subprocess.TimeoutExpired:
            logger.error(f"ADB 命令超时: {' '.join(cmd)}")
            return -1, "", "命令超时"
        except FileNotFoundError:
            logger.error(f"ADB 可执行文件未找到: {self.adb_path}")
            return -1, "", f"ADB 可执行文件未找到: {self.adb_path}"
        except Exception as e:
            logger.error(f"ADB 命令执行异常: {e}")
            return -1, "", str(e)
    
    def get_devices(self) -> List[Dict[str, str]]:
        """
        获取已连接的 Android 设备列表
        
        Returns:
            设备列表，每个设备包含 serial 和 state 字段
        """
        returncode, stdout, stderr = self._run_command(["devices"])
        
        if returncode != 0:
            logger.error(f"获取设备列表失败: {stderr}")
            return []
        
        devices = []
        lines = stdout.split('\n')
        
        # 跳过第一行标题 "List of devices attached"
        for line in lines[1:]:
            line = line.strip()
            if not line:
                continue
            
            parts = line.split('\t')
            if len(parts) >= 2:
                device = {
                    "serial": parts[0],
                    "state": parts[1]
                }
                devices.append(device)
                logger.debug(f"发现设备: {device}")
        
        self._devices = devices
        return devices
    
    def get_device_serials(self) -> List[str]:
        """
        获取已连接设备的序列号列表
        
        Returns:
            设备序列号列表
        """
        devices = self.get_devices()
        return [d["serial"] for d in devices if d["state"] == "device"]
    
    def connect_device(self, serial: str) -> bool:
        """
        选择并连接指定设备
        
        Args:
            serial: 设备序列号
            
        Returns:
            连接成功返回 True，失败返回 False
        """
        # 检查设备是否存在
        devices = self.get_devices()
        device_found = any(d["serial"] == serial for d in devices)
        
        if not device_found:
            logger.error(f"设备未找到: {serial}")
            return False
        
        self._connected_serial = serial
        logger.info(f"已选择设备: {serial}")
        return True
    
    def get_connected_serial(self) -> Optional[str]:
        """
        获取当前连接的设备序列号
        
        Returns:
            当前连接的设备序列号，如果未连接则返回 None
        """
        return self._connected_serial
    
    def get_screenshot(self) -> Tuple[bool, Optional[bytes], int, int]:
        """
        获取 Android 设备屏幕截图
        
        使用 adb exec-out screencap -p 获取原始 PNG 截图。
        
        Returns:
            (成功标志, 图片字节, 宽度, 高度)
            失败时返回 (False, None, 0, 0)
        """
        if not self._connected_serial:
            logger.error("未连接设备")
            return False, None, 0, 0
        
        args = ["-s", self._connected_serial, "exec-out", "screencap", "-p"]
        returncode, stdout, stderr = self._run_command(args, timeout_sec=10.0)
        
        if returncode != 0:
            logger.error(f"获取截图失败: {stderr}")
            return False, None, 0, 0
        
        if not stdout:
            logger.error("截图数据为空")
            return False, None, 0, 0
        
        # 尝试从 PNG 数据中提取尺寸信息
        width, height = self._get_png_dimensions(stdout)
        
        logger.info(f"获取截图成功: {width}x{height}")
        return True, stdout, width, height
    
    def _get_png_dimensions(self, png_data: bytes) -> Tuple[int, int]:
        """
        从 PNG 数据中提取宽度和高度
        
        PNG 文件格式：前 8 字节是签名，第 16-23 字节是宽度和高度
        
        Args:
            png_data: PNG 文件字节数据
            
        Returns:
            (宽度, 高度)
        """
        if len(png_data) < 24:
            return 0, 0
        
        try:
            # PNG 尺寸位于字节 16-23 (大端序)
            width = int.from_bytes(png_data[16:20], 'big')
            height = int.from_bytes(png_data[20:24], 'big')
            return width, height
        except Exception as e:
            logger.warning(f"无法从 PNG 数据提取尺寸: {e}")
            return 0, 0
    
    def get_screen_size(self) -> Tuple[bool, int, int]:
        """
        获取 Android 设备屏幕尺寸
        
        Returns:
            (成功标志, 宽度, 高度)
        """
        if not self._connected_serial:
            logger.error("未连接设备")
            return False, 0, 0
        
        args = ["-s", self._connected_serial, "shell", "wm", "size"]
        returncode, stdout, stderr = self._run_command(args)
        
        if returncode != 0:
            logger.error(f"获取屏幕尺寸失败: {stderr}")
            return False, 0, 0
        
        # 解析输出，例如 "physical size: 1080x2400"
        import re
        match = re.search(r'(\d+)x(\d+)', stdout)
        if match:
            width = int(match.group(1))
            height = int(match.group(2))
            logger.info(f"屏幕尺寸: {width}x{height}")
            return True, width, height
        
        logger.error(f"无法解析屏幕尺寸: {stdout}")
        return False, 0, 0
    
    def tap(self, x: int, y: int) -> bool:
        """
        在指定坐标执行点击操作
        
        Args:
            x: 屏幕 X 坐标
            y: 屏幕 Y 坐标
            
        Returns:
            点击成功返回 True，失败返回 False
        """
        if not self._connected_serial:
            logger.error("未连接设备")
            return False
        
        args = ["-s", self._connected_serial, "shell", "input", "tap", str(x), str(y)]
        returncode, stdout, stderr = self._run_command(args)
        
        if returncode != 0:
            logger.error(f"点击失败: {stderr}")
            return False
        
        logger.info(f"点击坐标: ({x}, {y})")
        return True
    
    def long_press(self, x: int, y: int, duration_ms: int = 1000) -> bool:
        """
        在指定坐标执行长按操作
        
        使用 swipe 命令实现长按：从同一点开始和结束，持续指定时间。
        
        Args:
            x: 屏幕 X 坐标
            y: 屏幕 Y 坐标
            duration_ms: 长按持续时间（毫秒）
            
        Returns:
            长按成功返回 True，失败返回 False
        """
        if not self._connected_serial:
            logger.error("未连接设备")
            return False
        
        args = [
            "-s", self._connected_serial, "shell", "input", "swipe",
            str(x), str(y), str(x), str(y), str(duration_ms)
        ]
        returncode, stdout, stderr = self._run_command(args)
        
        if returncode != 0:
            logger.error(f"长按失败: {stderr}")
            return False
        
        logger.info(f"长按坐标: ({x}, {y}), 持续: {duration_ms}ms")
        return True
    
    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500) -> bool:
        """
        执行滑动操作
        
        Args:
            x1: 起始点 X 坐标
            y1: 起始点 Y 坐标
            x2: 结束点 X 坐标
            y2: 结束点 Y 坐标
            duration_ms: 滑动持续时间（毫秒）
            
        Returns:
            滑动成功返回 True，失败返回 False
        """
        if not self._connected_serial:
            logger.error("未连接设备")
            return False
        
        args = [
            "-s", self._connected_serial, "shell", "input", "swipe",
            str(x1), str(y1), str(x2), str(y2), str(duration_ms)
        ]
        returncode, stdout, stderr = self._run_command(args)
        
        if returncode != 0:
            logger.error(f"滑动失败: {stderr}")
            return False
        
        logger.info(f"滑动: ({x1}, {y1}) -> ({x2}, {y2}), 持续: {duration_ms}ms")
        return True
    
    def execute_command(self, command: str) -> Tuple[bool, str]:
        """
        执行自定义 ADB shell 命令
        
        Args:
            command: 要执行的 shell 命令
            
        Returns:
            (成功标志, 输出或错误信息)
        """
        if not self._connected_serial:
            return False, "未连接设备"
        
        args = ["-s", self._connected_serial, "shell", command]
        returncode, stdout, stderr = self._run_command(args)
        
        if returncode != 0:
            return False, stderr if stderr else f"命令执行失败，返回码: {returncode}"
        
        return True, stdout


# 便利函数
def find_adb() -> Optional[str]:
    """
    在常见位置搜索 adb 可执行文件
    
    Returns:
        adb 路径，如果未找到返回 None
    """
    search_paths = [
        "adb",  # PATH 中
        "platform-tools/adb",
        "adb/adb.exe",
        "C:/platform-tools/adb.exe",
        "C:/Program Files/platform-tools/adb.exe",
        os.path.expanduser("~/platform-tools/adb"),
        os.path.expanduser("~/platform-tools/adb.exe"),
    ]
    
    for path in search_paths:
        if os.path.exists(path):
            return path
    
    # 在 Windows 上搜索常见安装位置
    if os.name == 'nt':
        import subprocess
        try:
            result = subprocess.run(
                ["where", "adb"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip().split('\n')[0]
        except Exception:
            pass
    
    return None


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.DEBUG)
    
    adb = ADBController()
    
    # 查找 adb
    adb_path = find_adb()
    print(f"找到 adb: {adb_path}")
    
    # 获取设备列表
    devices = adb.get_devices()
    print(f"设备列表: {devices}")
    
    if devices:
        # 连接第一个设备
        serial = devices[0]["serial"]
        if adb.connect_device(serial):
            print(f"已连接设备: {serial}")
            
            # 获取屏幕尺寸
            success, width, height = adb.get_screen_size()
            print(f"屏幕尺寸: {width}x{height}")
            
            # 获取截图
            success, data, w, h = adb.get_screenshot()
            print(f"截图: 成功={success}, 尺寸={w}x{h}, 数据大小={len(data) if data else 0}")
