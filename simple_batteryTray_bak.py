#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sys
import smbus
import time
import logging
import signal
import INA219

signal.signal(signal.SIGINT, signal.SIG_DFL)
logging.basicConfig(format="%(message)s", level=logging.INFO,
                    filename='log_ups.txt', filemode='a')

ina = INA219.INA219(addr=0x43)


class BatteryMonitor:
    def __init__(self):
        self.charge = 0
        self.counter = 0
        self.shutdown_triggered = False
        self.last_minute_log = -1  # 添加一个变量记录上次记录日志的分钟数


    def run(self):
        while True:
            bus_voltage = ina.getBusVoltage_V()  # 电压(V)
            current = -int(ina.getCurrent_mA())  # 电流(mA)
            now = time.localtime(time.time())  # 获取当前时间

            # 判断是否在充电(电流>50mA视为充电)
            self.charge = 1 if current > 50 else 0

            # # 计算电量百分比
            # p = round((bus_voltage - 3) / 0.9 * 100)
            # 计算电量百分比(修改为3.3V-4.2V范围)
            p = round((bus_voltage - 3.3) / (4.2 - 3.3) * 100)
            p = max(0, min(100, p))  # 限制在0-100%范围内

            # 每分钟记录一次日志（当分钟数变化时记录）
            # 记录日志（每分钟记录一次）
            # if time.localtime(time.time()).tm_sec == 0:  # 每分钟的第0秒记录
            #     local_time = time.localtime(time.time())
            #     log_msg = (f"{local_time.tm_year:04d}-{local_time.tm_mon:02d}-{local_time.tm_mday:02d} "
            #                f"{local_time.tm_hour:02d}:{local_time.tm_min:02d}:{local_time.tm_sec:02d}  "
            #                f"{p}%  {bus_voltage:.2f}V  {current}mA")
            #     logging.info(log_msg)

            # 每隔20分钟记录一次日志（在每分钟的第0秒检查）
            if now.tm_sec == 0 and now.tm_min % 20 == 0:  # 关键修改点
                log_msg = (f"{now.tm_year:04d}-{now.tm_mon:02d}-{now.tm_mday:02d} "
                           f"{now.tm_hour:02d}:{now.tm_min:02d}:{now.tm_sec:02d}  "
                           f"{p}%  {bus_voltage:.2f}V  {current}mA ")
                logging.info(log_msg)

            # 低电量处理
            if bus_voltage <= 3.4  and not self.charge and not self.shutdown_triggered:
                logging.warning("Battery level critical! System will shutdown in 60 seconds!")
                self.shutdown_triggered = True
                self.counter = 60

                # 60秒倒计时
                while self.counter > 0:
                    logging.info(f"Auto shutdown after {self.counter} seconds")
                    time.sleep(1)
                    self.counter -= 1

                # 倒计时结束执行关机
                self.shutdown()
                break

            time.sleep(1)  # 每秒检查一次

    def shutdown(self):
        """通过I2C命令控制硬件关机"""
        address = os.popen("i2cdetect -y -r 1 0x2d 0x2d | egrep '2d' | awk '{print $2}'").read()
        if address == '2d\n':
            # 向0x2d设备的0x01寄存器写入0x55触发关机
            os.popen("i2cset -y 1 0x2d 0x01 0x55")
        os.system("poweroff")


if __name__ == "__main__":
    monitor = BatteryMonitor()
    monitor.run()