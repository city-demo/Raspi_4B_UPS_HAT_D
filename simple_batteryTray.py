#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import sys
import smbus
import time
import logging
import signal
import INA219
import threading
import glob
import datetime
import re

class BatteryMonitor:
    def __init__(self):

        # 初始化 INA219
        for _ in range(3):
            try:
                self.ina = INA219.INA219(addr=0x43)
                break
            except Exception as e:
                logging.error(f"INA219 init attempt failed: {str(e)}")
                time.sleep(2)
        else:
            sys.exit(1)

        self._lock = threading.Lock()
        self.charge = 0
        self.counter = 0
        self.shutdown_triggered = False
        self.running = True  # 控制主循环的标志


        # 从环境变量获取配置，或使用默认值
        self.log_dir = os.getenv('BATTERY_LOG_DIR', '/root/logs')
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            # 验证目录可写
            test_file = os.path.join(self.log_dir, '.permission_test')
            with open(test_file, 'w') as f:
                f.write('test')
            os.remove(test_file)
        except Exception as e:
            print(f"Invalid BATTERY_LOG_DIR ({self.log_dir}): {str(e)}", file=sys.stderr)
            sys.exit(1)


        self.log_file = os.path.join(self.log_dir, 'battery_monitor.log')
        self.history_dir = os.path.join(self.log_dir, 'battery_monitor.history')
        self.max_log_size = 5 * 1024 * 1024  # 5MB
        self.log_retention_days = 30
        # 注册信号处理（SIGTERM 用于 reboot，SIGINT 用于手动终止）
        signal.signal(signal.SIGTERM, self.handle_signal)#kill <pid> 默认发送的信号  系统关机/重启时向所有进程发送
        signal.signal(signal.SIGINT, self.handle_signal) #终端按下Ctrl+C时发送
        signal.signal(signal.SIGHUP, self.handle_signal)  # 添加守护进程重载支持
        signal.signal(signal.SIGQUIT, self.handle_signal) # 添加强制退出

    def setup_logging(self):
        """初始化日志系统，使用文件大小检查手动轮转"""
        try:
            # 创建日志目录和历史目录
            os.makedirs(self.log_dir, mode=0o700, exist_ok=True)
            os.makedirs(self.history_dir, mode=0o700, exist_ok=True)

            # 配置日志格式
            log_format = "%(asctime)s - %(levelname)s - %(message)s"
            formatter = logging.Formatter(log_format)

            # 使用基本的FileHandler而不是RotatingFileHandler
            handler = logging.FileHandler(
                self.log_file,
                encoding='utf-8',
                delay=False  # 立即创建文件以便设置权限
            )
            handler.setFormatter(formatter)

            # 清除任何现有的处理器
            logging.getLogger().handlers = []
            logging.basicConfig(
                level=logging.INFO,
                handlers=[handler]
            )

            # 设置日志文件权限
            if os.path.exists(self.log_file):
                os.chmod(self.log_file, 0o644)

            logging.info("Logging system initialized with manual rotation")

        except Exception as e:
            sys.stderr.write(f"FATAL: Failed to initialize logging: {str(e)}\n")
            sys.exit(1)

    def rotate_logs(self):
        """手动检查日志大小并轮转"""
        with self._lock:
            try:
                if not os.path.exists(self.log_file):
                    return False

                if os.path.getsize(self.log_file) < self.max_log_size:
                    return False

                timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                dest_file = os.path.join(self.history_dir, f"battery_monitor_{timestamp}.log")

                # 关闭并替换 handler
                for handler in logging.getLogger().handlers[:]:
                    handler.flush()  # 确保写入缓冲区
                    handler.close()
                    logging.getLogger().removeHandler(handler)

                # 移动旧文件
                if os.path.exists(self.log_file):
                    os.rename(self.log_file, dest_file)
                    os.chmod(dest_file, 0o644)

                # 创建新的 handler
                new_handler = logging.FileHandler(
                    self.log_file,
                    encoding='utf-8',
                    delay=False
                )
                new_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
                logging.getLogger().addHandler(new_handler)
                os.chmod(self.log_file, 0o644)

                logging.info(f"Rotated log file to {os.path.basename(dest_file)}")
                return True

            except Exception as e:
                logging.getLogger().handlers.clear()
                try:
                    handler = logging.FileHandler(
                        self.log_file,
                        encoding='utf-8',
                        delay=False
                    )
                    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
                    logging.getLogger().addHandler(handler)
                    logging.error("Recovered logging after rotation failure")
                except Exception as e:
                    sys.stderr.write(f"CRITICAL: Failed to recover logging: {str(e)}\n")
                    logging.getLogger().addHandler(logging.StreamHandler(sys.stderr))
                return False

    def clean_old_logs(self):
        """清理超过保留期限的历史日志（基于文件名中的时间戳）"""
        try:
            cutoff_date = datetime.datetime.now() - datetime.timedelta(days=self.log_retention_days)
            pattern = os.path.join(self.history_dir, "battery_monitor_*.log")

            for log_file in glob.glob(pattern):
                base_name = os.path.basename(log_file)

                match = re.match(r"battery_monitor_(\d{8}_\d{6})\.log", base_name)
                if not match:
                    logging.debug(f"Skipping unmatched log file: {base_name}")
                    continue

                try:
                    file_date = datetime.datetime.strptime(match.group(1), "%Y%m%d_%H%M%S")
                    if file_date < cutoff_date:
                        try:
                            os.remove(log_file)
                            logging.info(f"Removed old log file: {base_name}")
                        except OSError as e:
                            logging.warning(f"Could not remove {base_name}: {str(e)}")
                except ValueError:
                    logging.debug(f"Ignoring malformed timestamp in log file: {base_name}")

        except Exception as e:
            logging.error(f"Log cleanup error: {str(e)}", exc_info=True)

    def handle_signal(self, signum, _frame):
        """线程安全的信号处理"""
        with self._lock:
            if not self.running:  # 避免重复处理
                return

            self.running = False
            # 如果是SIGHUP则重新加载配置
            if signum == signal.SIGHUP:
                logging.info("Reloading configuration...")
                self.log_dir = os.getenv('BATTERY_LOG_DIR', '/root/logs')  # 重载配置
            # # 跳过倒计时
            # if hasattr(self, 'counter'):
            #     self.counter = 0

        # 记录信号
        signal_name = {
            signal.SIGTERM: 'SIGTERM',
            signal.SIGINT: 'SIGINT',
            signal.SIGHUP: 'SIGHUP',
            signal.SIGQUIT: 'SIGQUIT'
        }.get(signum, f'UNKNOWN({signum})')
        logging.info(f"Received {signal_name}, exit")
        sys.exit(0)

    def shutdown(self):
        with self._lock:
            # """仅在低电量时执行硬件关机"""
            logging.warning("Executing hardware shutdown due to low battery!")

            try:
                # 检查是否存在硬件关机控制器（0x2d）
                address = os.popen("i2cdetect -y -r 1 0x2d 0x2d | grep -q '2d' && echo 'yes'").read().strip()
                if address == 'yes':
                    os.system("i2cset -y 1 0x2d 0x01 0x55")  # 发送关机命令
                    time.sleep(1)  # 给硬件关机命令执行时间
                os.system("poweroff")  # 确保系统关机
                time.sleep(2)  # 给关机命令执行时间
            except Exception as e:
                logging.error(f"Shutdown failed: {str(e)}")
            finally:
                sys.exit(0)   # 改为标准退出

    def run(self):

        """主监控循环"""
        self.setup_logging()
        last_rotate_check = time.time()
        last_clean_check = time.time()
        logging.info("Battery monitoring started")

        while self.running:
            try:
                # 每小时检查日志轮转
                if time.time() - last_rotate_check > 3600:
                    self.rotate_logs()
                    last_rotate_check = time.time()

                # 每天检查日志清理
                if time.time() - last_clean_check > 86400:
                    self.clean_old_logs()
                    last_clean_check = time.time()



                # 读取电压和电流
                bus_voltage = self.ina.getBusVoltage_V()
                current = -int(self.ina.getCurrent_mA()) # 负号因硬件电流方向相反
                now = time.localtime()

                # 判断充电状态（电流 > 50mA 视为充电）
                self.charge = current > 50

                # 计算电量百分比（3.3V-4.2V 范围）
                p = round((bus_voltage - 3.3) / 0.9 * 100)
                p = max(0, min(100, p))

                if now.tm_min % 5  == 0 and  now.tm_sec == 0:
                    log_msg = f"{p}%  {bus_voltage:.2f}V  {current}mA"
                    logging.info(log_msg)

                # 低电量处理（电压 ≤ 3.35V 且未充电）
                if bus_voltage <= 3.35 and not self.charge and not self.shutdown_triggered:
                    logging.warning("Low battery! System will shutdown in 60 seconds.")
                    self.shutdown_triggered = True
                    self.counter = 60

                    # 60秒倒计时（每秒检查 self.running）
                    while self.counter > 0 and self.running:
                        current = -int(self.ina.getCurrent_mA())# 更新电流数据
                        if current > 50:  # 如果开始充电，取消关机
                            logging.info("Charging detected, cancelling shutdown")
                            self.shutdown_triggered = False
                            break

                        logging.info(f"Shutdown in {self.counter}s...")
                        time.sleep(1)
                        self.counter -= 1

                    # 倒计时结束且未收到退出信号，则关机
                    if self.running and self.shutdown_triggered:
                        self.shutdown()
                        break

                time.sleep(1)  # 每秒检测一次

            except Exception as e:
                logging.error(f"Monitoring error: {str(e)}", exc_info=True)
                time.sleep(5)  # 出错后等待5秒重试



if __name__ == "__main__":

    # 在程序初始化时屏蔽无关信号
    if hasattr(signal, 'pthread_sigmask'):  # Linux only
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1, signal.SIGUSR2})

    monitor = BatteryMonitor()
    monitor.run()  # 直接运行主循环


    #在/etc/rc.local需要以
    # nohup python3 /root/UPS_HAT_D/simple_batteryTray.py >/dev/null 2>&1 & 运行程序
    # 否则会无法接受到信号关机重启
