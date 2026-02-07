#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import smbus
import time

# INA219 寄存器地址
_REG_BUSVOLTAGE = 0x02


class INA219:
    def __init__(self, i2c_bus=1, addr=0x43):
        self.bus = smbus.SMBus(i2c_bus)
        self.addr = addr

    def read(self, address):
        """从指定地址读取2字节数据"""
        data = self.bus.read_i2c_block_data(self.addr, address, 2)
        return (data[0] << 8) | data[1]

    def get_bus_voltage(self):
        """读取总线电压（单位：伏特）"""
        raw_voltage = self.read(_REG_BUSVOLTAGE)
        return (raw_voltage >> 3) * 0.004  # 转换公式来自INA219数据手册


if __name__ == "__main__":
    try:
        ina219 = INA219(addr=0x43)  # 默认I2C地址0x43
        while True:
            bus_voltage = ina219.get_bus_voltage()
            print(f"Bus Voltage: {bus_voltage:.3f} V")
            time.sleep(1)

    except KeyboardInterrupt:
        print("\nProgram stopped")
    except Exception as e:
        print(f"Error: {e}")