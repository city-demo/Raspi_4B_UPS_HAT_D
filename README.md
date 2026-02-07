# UPS HAT D - OpenWRT 电池监控程序

Raspi_4B_UPS_HAT_(D)是一个用于树莓派4B的 UPS（不间断电源）HAT 扩展板的电池监控和自动关机程序。本项目基于 WaveShare 提供的原始代码进行优化修改，特别适配 OpenWRT 系统环境，实现后台持续监控功能。

## 功能特性

- **实时电池监控**：持续监测电池电压、电流和电量百分比
- **低电量保护**：当电池电压低于 3.35V 且未充电时，60 秒后自动关机
- **充电检测**：自动检测充电状态（电流 > 50mA 视为充电）
- **完善的日志管理**：支持日志轮转、历史记录自动清理
- **信号处理**：优雅地处理系统关机/重启信号，支持配置重载
- **后台守护**：无需图形界面，适合 OpenWRT 等嵌入式系统

## 硬件要求

- **树莓派 4B + UPS HAT D 扩展板**
- **INA219 电流/电压传感器**（I2C 地址：0x43）
- **电池电压范围**：3.3V - 4.2V
- **硬件关机控制器**（可选，I2C 地址：0x2d）

## 文件说明

| 文件名 | 说明 |
|--------|------|
| `simple_batteryTray.py` | **核心程序** - 无界面后台监控版本，适配 OpenWRT |
| `INA219.py` | INA219 传感器驱动库 |
| `vaw.py` | 快速查看电压、电流、功率和电量百分比的脚本 |
| `bus_voltage.py` | 简化的电压读取脚本 |
| `batteryTray.py` | PyQt5 图形界面版本（原始代码，仅供参考） |

## 快速开始

### 1. 环境依赖

```bash
# OpenWRT 中安装 Python3 和相关依赖
opkg update
opkg install python3 python3-pip i2c-tools kmod-i2c-core kmod-i2c-algo-bit kmod-i2c-gpio kmod-i2c-bcm2835 
pip3 install smbus

# 或在树莓派 OS 中
apt-get install i2c-tools
pip3 install smbus
```

### 2. 运行程序

#### 直接运行（测试）

```bash
python3 simple_batteryTray.py
```

#### 后台运行（推荐）

```bash
# 使用 nohup 后台运行
nohup python3 simple_batteryTray.py >/dev/null 2>&1 &

# 查看进程
ps | grep simple_batteryTray
```

#### 配置开机自启动

**方法 1：添加到 /etc/rc.local**

```bash
# 编辑 /etc/rc.local，在 exit 0 之前添加：
nohup python3 /root/UPS_HAT_D/simple_batteryTray.py >/dev/null 2>&1 &
```

**方法 2：创建 OpenWRT init 脚本**

```bash
# 创建服务脚本 /etc/init.d/battery_monitor
# 然后运行：
chmod +x /etc/init.d/battery_monitor
/etc/init.d/battery_monitor enable
/etc/init.d/battery_monitor start
```

### 3. 查看电池状态

```bash
# 查看完整的电压、电流、功率和电量信息
python3 vaw.py

# 查看实时电压
python3 bus_voltage.py
```

## 配置说明

### 环境变量配置

```bash
# 设置日志目录（默认：/root/logs）
export BATTERY_LOG_DIR=/custom/path/to/logs

# 然后运行程序
python3 simple_batteryTray.py
```

### 核心参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| 低电量阈值 | 3.35V | 电压低于此值触发关机流程 |
| 关机倒计时 | 60 秒 | 低电量后等待关机的时间 |
| 充电判断阈值 | 50mA | 电流超过此值视为充电中 |
| 日志最大大小 | 5MB | 单个日志文件最大大小 |
| 日志保留天数 | 30 天 | 历史日志文件保留时间 |
| 日志轮转间隔 | 1 小时 | 检查日志大小的频率 |

## 日志管理

程序自动管理日志文件：

- **日志位置**：`/root/logs/battery_monitor.log`（可通过环境变量修改）
- **历史日志**：`/root/logs/battery_monitor.history/` 目录下
- **日志格式**：`2025-02-08 14:30:00 - INFO - 85%  3.98V  1200mA`
- **自动轮转**：日志超过 5MB 自动轮转到历史目录
- **自动清理**：每天清理超过 30 天的历史日志

### 查看日志

```bash
# 实时查看日志
tail -f /root/logs/battery_monitor.log

# 查看最近 100 行
tail -n 100 /root/logs/battery_monitor.log
```

## 工作原理

```
启动程序
    ↓
初始化 INA219 传感器（地址 0x43）
    ↓
进入监控循环（每秒检测一次）
    ↓
读取电压和电流
    ↓
计算电量百分比：(电压 - 3.3) / 0.9 × 100
    ↓
判断充电状态（电流 > 50mA）
    ↓
记录日志（每 5 分钟）
    ↓
检查低电量（电压 ≤ 3.35V 且未充电）
    ↓
[低电量] → 60 秒倒计时 → 检测是否充电 → 执行关机
```

## 低电量保护流程

1. 检测到电压 ≤ 3.35V 且未充电
2. 记录警告日志，启动 60 秒倒计时
3. 倒计时期间每秒检查一次：
   - 如果检测到充电（电流 > 50mA），取消关机
   - 如果未充电，继续倒计时
4. 倒计时结束后：
   - 检测硬件关机控制器（I2C 0x2d），如果存在则发送关机命令
   - 执行 `poweroff` 命令关机

## 信号处理

程序支持以下信号：

| 信号 | 用途 |
|------|------|
| SIGTERM | 系统关机/重启时自动调用，优雅退出 |
| SIGINT | Ctrl+C 手动终止 |
| SIGHUP | 重新加载配置（日志目录等） |
| SIGQUIT | 强制退出 |

## 故障排除

### 无法检测到 INA219

```bash
# 检查 I2C 设备
i2cdetect -y 1

# 检查地址 0x43 是否存在
i2cdetect -y 1 0x43 0x43
```

### 程序无法启动

```bash
# 检查 Python 版本（需要 Python 3.x）
python3 --version

# 检查依赖库
python3 -c "import smbus"
python3 -c "import INA219"

# 查看详细错误信息
python3 simple_batteryTray.py
```

### 权限问题

```bash
# OpenWRT 中通常以 root 运行，不需要特殊权限
# 如果遇到权限问题，确保以 root 用户运行

# 检查 I2C 设备权限
ls -l /dev/i2c-1
```

### 日志无法写入

```bash
# 检查日志目录权限
ls -ld /root/logs

# 手动创建目录并设置权限
mkdir -p /root/logs/battery_monitor.history
chmod 755 /root/logs
chmod 644 /root/logs/battery_monitor.log
```

## 性能优化

程序已针对嵌入式环境优化：

- **内存占用**：低内存占用，适合资源受限设备
- **CPU 占用**：每秒检测一次，CPU 占用极低
- **日志管理**：避免日志无限增长，自动轮转和清理
- **信号处理**：优雅退出，避免数据丢失

## 参考资料

- **UPS HAT D 官方资料**：https://www.waveshare.net/wiki/UPS_HAT_(D)
- **INA219 数据手册**：Texas Instruments INA219
- **OpenWRT 文档**：https://openwrt.org/

## 版本说明

本项目基于 WaveShare 原始代码进行以下优化：

- ✅ 移除 PyQt5 依赖，纯命令行版本
- ✅ 完善的日志管理和自动清理
- ✅ 信号处理机制，支持优雅退出
- ✅ 适配 OpenWRT 环境
- ✅ 改进低电量保护逻辑
- ✅ 配置环境变量支持
- ✅ 线程安全改进
