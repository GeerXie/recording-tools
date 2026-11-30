域控参数修改工具 · 使用说明
Controller Parameter Tool · Usage notes
================================

中文在前，English version below（英文版在后面）。


作用：修改 TDA4 域控上 v2xeu_v27hl_json_cfg/pagcrf_par_gen.json 的 4 个 FCTB 测试参数
  fctbSwitch_UB                        → 1.0
  FrontCrossingFirstFrameMinLatLow_F   → 0.0
  FrontCrossingFirstFrameMinLatMid_F   → 0.0
  FrontCrossingFirstFrameMinLatHigh_F  → 0.0


【安装】
  随「录制工具合集」一起安装：解压合集后运行 bash install.sh（见合集里的 README.txt）。
  程序装在 ~/board-param-tool/，桌面和应用菜单里都会有「域控参数修改」图标。
  不用图标也可以在终端里直接运行：python3 ~/board-param-tool/board_param_tool.py


【使用】
  1. 插上 USB 网口转接头，网线接到车上，车辆和域控上电。
  2. 双击桌面「域控参数修改」，按提示选择：
       1) 修改参数      显示当前值 → 你确认 → 自动备份到本机 → 修改 → 核对 → sync
       2) 检查是否生效  重启域控之后用：确认参数还在、域控确实重启过、ipilot 已用新配置启动
       3) 从备份还原    把参数改回修改前的值
  3. 修改或还原之后，要在车辆处于安全状态时【重启域控】，新参数才生效。
     程序不会自动重启域控。重启后再选 2 检查，看到「✅ 检查通过」才算生效。
  4. 程序不会打开防火墙。XMT 录制需要开防火墙时，用桌面「摄像头开防火墙」。


【怎么看结果】
  · 绿色 ✅ 正常，黄色 ⚠ 需要注意，红色 ❌ 失败。
  · 修改成功的最后一行是「✅ 修改完成！」；出错时会写明原因并显示「操作已中止」。
    写入前出错不会改动板子；万一写入时连接中断，程序会重新读取板子，告诉你现在是新文件还是旧文件。
  · 检查时，如果这台电脑有这次修改的记录，会精确判断；没有记录（比如在别的电脑上改的），
    会按板子时间判断，并注明「按板子时间判断」。


【说明】
  · 找板子：按这个顺序，一般不需要你改 IP：
        上次连接成功的地址 → 172.168.2.60 → 192.168.1.100
        → 在车上网口所在的网段里自动搜索
        → 需要密码的设备让你选 → 让你手动输入板子的 IP
    每个地址都会先登录确认（上面有 ipilot 配置目录）才认作域控，J3 等其他设备不会被当成域控。
    172.168.2.60 和 192.168.1.100 是同一块板子；走 172.168.2.60 不需要开防火墙，一般也不需要密码。
    连上之后会记住这个地址，下次直接用。
  · 网络：需要时临时给网口添加地址（网口没连接时，启用一个不保存的临时连接），先问你再做，
    程序结束时自动撤销；即使直接关掉窗口，下次运行时也会先清理。不改动电脑里保存的网络设置。
  · 备份：保存在本机 ~/board_backups/TDA4_<板子编号>/，按板子的硬件编号分开存放，
    不会把一辆车的备份还原到另一辆车。板子上不会留下任何备份或临时文件。
    「还原」默认使用最近一次的「修改前备份」；「还原前备份」只用来撤销一次还原，会写回当时的值。
    每次修改/还原的记录：~/board_backups/操作记录.log
  · 只改上面 4 个参数，文件里其他内容一个字符都不动；改完自动核对。
  · 以后要改别的参数：用文本编辑器打开 board_param_tool.py，修改开头「配置」一节的 CHANGES。


================================
English
================================

Purpose: changes 4 FCTB test parameters in v2xeu_v27hl_json_cfg/pagcrf_par_gen.json on the TDA4
domain controller:
  fctbSwitch_UB                        → 1.0
  FrontCrossingFirstFrameMinLatLow_F   → 0.0
  FrontCrossingFirstFrameMinLatMid_F   → 0.0
  FrontCrossingFirstFrameMinLatHigh_F  → 0.0


[Install]
  Installed together with the Recording Toolkit (录制工具合集): unzip the toolkit and run
  bash install.sh (see README.txt in the toolkit).
  The program is installed in ~/board-param-tool/; a "域控参数修改" (Controller Parameter Tool) icon
  appears on the desktop and in the applications menu.
  Without the icon, you can also run it in a terminal: python3 ~/board-param-tool/board_param_tool.py


[Usage]
  1. Plug in the USB Ethernet adapter, connect the cable to the car, and power on the vehicle and
     the controller.
  2. Double-click "域控参数修改" (Controller Parameter Tool) on the desktop and choose:
       1) Modify parameters        show current values → you confirm → automatic backup to this PC
                                   → modify → verify → sync
       2) Check whether it took    use after rebooting the controller: confirms the parameters are still
          effect                   there, the controller really rebooted, and ipilot started with the
                                   new configuration
       3) Restore from backup      set the parameters back to their values before the change
  3. After modifying or restoring, [reboot the controller] while the vehicle is in a safe state;
     only then do the new parameters take effect.
     The program never reboots the controller by itself. After the reboot, choose 2 to check; it has
     taken effect only when you see "✅ 检查通过 / Check passed".
  4. The program does not open the firewall. When XMT recording needs the firewall open, use
     "摄像头开防火墙" (Camera Firewall) on the desktop.


[Reading the results]
  · Green ✅ = OK, yellow ⚠ = needs attention, red ❌ = failed.
  · A successful modification shows "✅ 修改完成！ / Modification complete!"; on an error the reason is
    shown, followed by "操作已中止 / Operation aborted".
    An error before writing never changes the board; if the connection drops while writing, the
    program re-reads the board and tells you whether it now has the new file or the old one.
  · When checking, if this PC has a record of the change, the result is exact; without a record
    (e.g. the change was made on another PC) it is judged by the board's clock and marked
    "按板子时间判断 / judged by the board's clock".


[Notes]
  · Finding the board, in this order (normally you don't need to change any IP):
        last successfully connected address → 172.168.2.60 → 192.168.1.100
        → automatic search in the subnet of the car-side network port
        → you pick from devices that need a password → you type the board's IP by hand
    Each address is logged into first and is only accepted as the controller if it has the ipilot
    config directory, so J3 and other devices are never mistaken for the controller.
    172.168.2.60 and 192.168.1.100 are the same board; 172.168.2.60 needs no firewall opening and
    usually no password.
    Once connected, the address is remembered and used directly next time.
  · Network: when needed, the program temporarily adds an address to the network port (if the port
    has no connection, it brings up a temporary, unsaved connection). It asks you first, and undoes
    it automatically when it ends; even if you just close the window, it cleans up at the next run.
    The network settings saved on the PC are not changed.
  · Backups: kept on this PC in ~/board_backups/TDA4_<board ID>/, separated by the board's hardware
    ID, so one car's backup is never restored to another car. Nothing (no backup or temp file) is
    left on the board.
    "Restore" uses the latest "修改前备份" (backup before modification) by default; a "还原前备份"
    (backup before restore) is only for undoing a restore and writes back the values from that time.
    Log of every modification/restore: ~/board_backups/操作记录.log
  · Only the 4 parameters above are changed; every other character in the file stays untouched, and
    the result is verified automatically.
  · To change other parameters later: open board_param_tool.py in a text editor and edit CHANGES in
    the "配置 / Configuration" section at the top.
