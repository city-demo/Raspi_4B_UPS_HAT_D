#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from INA219 import INA219  # 直接导入已有的 INA219 类

if __name__ == "__main__":
    try:
        ina219 = INA219(addr=0x43)  # 实例化

        # 读取数据
        bus_voltage = ina219.getBusVoltage_V()
        current = -ina219.getCurrent_mA()   # 电流方向可能反向
        power = ina219.getPower_W()

        # 电量百分比（3.3V-4.2V）
        percent = (bus_voltage - 3.3) / 0.9 * 100
        percent = max(0, min(100, percent))

        # 同一行输出
        print(f"{bus_voltage:.3f} V | {current/1000:.3f} A | "
              f"{power:.3f} W  | {percent:.1f}%")

    except Exception as e:
        print(f"Error: {e}")
