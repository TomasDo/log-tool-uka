# Carme 每日日志分类规则

适用于 Carme 单髁导航软件的每日文本。规则取自 `CarmeApp` 运行时日志调用、示教模块转发消息与本次核对的历史格式。证据仅限当前文件，不能由日志条数推算病例数或故障次数。

## 维护与查询

- 分类从消息正文开始，按异常、噪声、步骤映射、关键信息的优先级匹配，每组取首个命中。匹配区分大小写，保留原文拼写。表中 `exact` 匹配去除首尾空白后的整条消息，`prefix` 匹配开头，`regex` 表示正则表达式。修改表格后可重新加载规则。遇到无效阈值或正则表达式时保留上次成功加载的规则，并在 `/api/spec` 返回错误。
- 软件步骤列用于显示与查询，事件 ID 用于关联、轨道和汇总。只改显示名时应保留事件 ID。轨道 `l1`、`l2`、`l3`、`device` 分别表示页面、步骤、细节和设备。空白表示不单独设置轨道。具体切分与结果归属由程序结合上下文处理。
- `show` 表示业务视图可见，`hide` 仍可通过全文搜索查看。`pin` 标记启动或版本，`key` 提醒核对，`anomaly` 标记待查事件。E/C 始终展示为异常，未知 W 以警告显示。
- 方案编号来自 `loading plan id`，加载、成功进入主页面、点击开始手术是三个独立事件。间隙图切换时会清除另一模式的显示轨迹。具体截骨面或钻孔步骤已打开，不能据此推断截骨或钻孔完成。
- 配准误差与验证点误差按 `Business/UKARegister.cpp` 及 `Pages/UKAPrepare.cpp` 中的有效条件判断。有效的非负记录须小于 1 mm。表中 `>=1` 包含边界 1 mm。配准误差另有大于 1.5 mm 时的条件提示，不能据此推断弹窗已出现。负值、非有限数和缺失值单列为无效。力线角保留原始数值和符号，不使用误差阈值。
- 股骨和胫骨采点按骨别及输出组核对。配套记录按阵列坐标、探针 NDI、阵列 NDI 分批输出，日志序号不能直接视为物理点标识。验证点坐标写出前已经变换到 CT 坐标系。
- 融合记录的 session 属于导航流程，和进程或方案编号分开解释。发送、等待、无运动反馈、停止未确认、流程结束都可单独检索。一条运动中断可能紧随多条状态快照。自定义模块启动监听、接受连接和心跳恢复分别记录。

## 步骤映射

### 启动与加载

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| startup carme application...... | exact | 软件启动 | lifecycle | show | pin |  | startup | l1 |  |
| Carme software version: | prefix | Carme 软件版本 | lifecycle | show | pin |  | version |  |  |
| Carme application exit | exact | 软件退出 | lifecycle | show | key |  | exit |  |  |
| ^user .* login sucess$ | regex | 登录成功 | page | show | key |  | login | l1 |  |
| switch from manage page to login page | exact | 返回登录页 | page | show | key |  | back_to_login | l1 |  |
| switch from home page to manage page | exact | 返回方案管理 | page | show | key |  | back_to_plans | l1 |  |
| start import plan path | prefix | 开始导入方案 | key | show | none |  | plan_import |  |  |
| ^read plan path .* from external sucess$ | regex | 读取外部方案成功 | key | show | none |  | plan_read |  |  |
| ^import plan path .* sucess$ | regex | 导入方案成功 | key | show | key |  | plan_imported |  |  |
| start loading implant database | exact | 开始加载假体库 | key | show | none |  | database_start |  |  |
| end loading implant database | exact | 结束加载假体库 | key | show | none |  | database_end |  |  |
| start loading plan | exact | 开始加载方案 | key | show | key |  | plan_loading |  |  |
| loading plan id | prefix | 加载方案编号 | key | show | key |  | plan_load |  | 标识本次加载，不能单凭编号确认加载成功 |
| loading plan side left | exact | 手术侧为左侧 | key | show | key |  | plan_side |  |  |
| loading plan side right | exact | 手术侧为右侧 | key | show | key |  | plan_side |  |  |
| loading plan inout side in | exact | 内侧间室 | key | show | key |  | plan_inout |  |  |
| loading plan inout side out | exact | 外侧间室 | key | show | key |  | plan_inout |  |  |
| this plan is a new plan and login encryption dog | exact | 新方案启动授权流程 | key | show | none |  | plan_new |  |  |
| this plan has been opened before and don't login encryption dog | exact | 再次打开方案 | key | show | none |  | plan_reopen |  |  |
| loading plan sucess and switch to home page | exact | 方案加载成功 | page | show | key |  | plan_loaded | l1 | 进入主页面 |
| select pure guider mode | exact | 导板模式 | robot | show | key |  | mode_guider | device |  |
| select polish mode | exact | 打磨模式 | robot | show | key |  | mode_polish | device |  |
| implant selection applied | prefix | 应用假体选择 | key | show | key |  | implant_selection |  | 核对申请与实际应用的品牌、系列 |
| click start operation btn | exact | 点击开始手术 | lifecycle | show | key |  | operation_start |  |  |
| planviewer page take over | exact | 方案预览 | page | show | key |  | page_plan | l1 |  |
| prepare page take over | exact | 准备 | page | show | key |  | page_prepare | l1 |  |
| gap measure page take over | exact | 术中评估 | page | show | key |  | page_gap | l1 | 可继续查看实时与全程间隙评估 |
| cutter navigation page take over | exact | 导航 | page | show | key |  | page_navigation | l1 |  |
| end navigation | exact | 结束导航 | page | show | key |  | navigation_end | l1 |  |

### 准备、注册与验证

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| femur register points num | prefix | 股骨计划注册点数 | key | show | key |  | femur_register_count |  | 方案配置，不能当作当次实采点数 |
| femur verify points num | prefix | 股骨计划验证点数 | key | show | key |  | femur_verify_count |  | 方案配置，验证误差中的点索引从 0 开始 |
| prepare femur register step | exact | 股骨注册 | step | show | key |  | femur_register | l2 |  |
| prepare femur verify step | exact | 股骨验证 | step | show | key |  | femur_verify | l2 |  |
| femur cartilaginous step | exact | 股骨软骨步骤 | step | show | key |  | femur_cartilage | l3 | 进入该步骤不代表已测得厚度 |
| modify femur coarse point, index: | prefix | 股骨粗配准点修改 | step | show | key |  | femur_coarse_edit | l3 | 修改原有点，不新增采点 |
| femur fine points cleared, register result reverted to coarse | exact | 股骨精配准点清空，回退至粗配准 | step | show | key |  | femur_fine_clear | l3 |  |
| probe2femurmarker point | prefix | 股骨注册点坐标 | step | show | none |  | femur_point | l3 | 阵列坐标，按输出序号与探针及阵列 NDI 记录配对 |
| probe2femurmarker check point | prefix | 股骨验证点 CT 坐标 | step | show | key |  | femur_check_point | l3 | 原文标记为 marker，写入前已转换到 CT 坐标系 |
| femur register error | prefix | 股骨精配准误差 | step | show | key | >=1 | femur_error | l3 | 对应配准结果有效性检查，另有大于 1.5 mm 的提示条件 |
| femur verify point | prefix | 股骨验证点误差 | step | show | key | >=1 | verify_femur | l3 | 按日志的原始点索引显示 |
| femurmarker2ct: | prefix | 股骨阵列到 CT 变换矩阵 | key | show | key |  | femur_register_matrix |  | 精配准的矩阵记录 |
| femoralcomponent2femur_cutted: | prefix | 股骨截后假体变换矩阵 | step | show | key |  | femur_cut_matrix | l3 | 写入矩阵本身不能证明各个截骨面验证均完成 |
| tibia register points num | prefix | 胫骨计划注册点数 | key | show | key |  | tibia_register_count |  | 方案配置，不能当作当次实采点数 |
| tibia verify points num | prefix | 胫骨计划验证点数 | key | show | key |  | tibia_verify_count |  | 方案配置，验证误差中的点索引从 0 开始 |
| prepare tibia register step | exact | 胫骨注册 | step | show | key |  | tibia_register | l2 |  |
| prepare tibia verify step | exact | 胫骨验证 | step | show | key |  | tibia_verify | l2 |  |
| tibia cartilaginous step | exact | 胫骨软骨步骤 | step | show | key |  | tibia_cartilage | l3 | 进入该步骤不代表已测得厚度 |
| modify tibia coarse point, index: | prefix | 胫骨粗配准点修改 | step | show | key |  | tibia_coarse_edit | l3 | 修改原有点，不新增采点 |
| tibia fine points cleared, register result reverted to coarse | exact | 胫骨精配准点清空，回退至粗配准 | step | show | key |  | tibia_fine_clear | l3 |  |
| probe2tibiamarker point | prefix | 胫骨注册点坐标 | step | show | none |  | tibia_point | l3 | 阵列坐标，按输出序号与探针及阵列 NDI 记录配对 |
| probe2tibiamarker check point | prefix | 胫骨验证点 CT 坐标 | step | show | key |  | tibia_check_point | l3 | 原文标记为 marker，写入前已转换到 CT 坐标系 |
| tibia register error | prefix | 胫骨精配准误差 | step | show | key | >=1 | tibia_error | l3 | 对应配准结果有效性检查，另有大于 1.5 mm 的提示条件 |
| tibia verify point | prefix | 胫骨验证点误差 | step | show | key | >=1 | verify_tibia | l3 | 按日志的原始点索引显示 |
| tibiamarker2ct: | prefix | 胫骨阵列到 CT 变换矩阵 | key | show | key |  | tibia_register_matrix |  | 精配准的矩阵记录 |
| tray2tibia_cutted: | prefix | 胫骨截后假体变换矩阵 | step | show | key |  | tibia_cut_matrix | l3 | 写入矩阵本身不能证明各个截骨面验证均完成 |
| start calibration probe | exact | 开始探针标定 | step | show | key |  | probe_start | l3 | 仅记录开始 |
| start calibration reamer | exact | 开始磨钻标定 | step | show | key |  | reamer_start | l3 |  |
| finish reamer calibration | exact | 结束磨钻标定 | step | show | key |  | reamer_finish | l3 | 只记录流程结束，无误差数值 |

### 间隙评估、规划与力线

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| switch gap realtime page in gapmeasure page | exact | 实时评估 | step | show | key |  | gap_realtime | l2 |  |
| switch gap whole page in gapmeasure page | exact | 全程评估 | step | show | key |  | gap_whole | l2 |  |
| current whole page is six view | exact | 当前全程评估为六视图 | key | show | none |  | six_view_active |  |  |
| current whole page is not six view | exact | 当前全程评估未进入六视图 | key | show | none |  | six_view_inactive |  |  |
| click reset implant pose button | exact | 点击重置假体位置 | step | show | key |  | implant_reset | l3 |  |
| switch button cut before | exact | 切换截前评估 | step | show | key |  | gap_before | l3 |  |
| gap diagram set cut before | exact | 间隙图切换至截前 | key | show | none |  | gap_diagram_before |  |  |
| femur and tibia model clear cut before track points | exact | 清除截前轨迹显示 | key | show | none |  | gap_hide_before |  | 切页时清除模型显示，原始记录可能保留 |
| femur model reload cut before track points | exact | 重载股骨截前轨迹 | key | show | none |  | gap_reload_femur_before |  |  |
| calculate gap thread stop calculate and update plan implant to bone matrix | exact | 暂停计算并更新截前假体变换 | key | show | none |  | gap_update_before |  |  |
| calculate gap thread restart calculate cut before gap | exact | 重启截前间隙计算 | key | show | none |  | gap_restart_before |  |  |
| start collect cut before knee gap | exact | 开始截前间隙采集 | step | show | key |  | gap_before_start | l3 |  |
| stop collect cut before knee gap | exact | 停止截前间隙采集 | step | show | key |  | gap_before_stop | l3 | 未输出本次采点数或有效性结论 |
| collect cut before knee varus | prefix | 采集截前膝关节力线 | step | show | key |  | force_before | l3 | 查看内翻角与屈曲角的原始符号和数值 |
| force-line report: wrote picture3 | prefix | 写入截前力线图 | step | show | key |  | force_report_before | l3 |  |
| switch button cut after | exact | 切换截后评估 | step | show | key |  | gap_after | l3 |  |
| gap diagram set cut after | exact | 间隙图切换至截后 | key | show | none |  | gap_diagram_after |  |  |
| femur and tibia model clear cut after track points | exact | 清除截后轨迹显示 | key | show | none |  | gap_hide_after |  | 切页时清除模型显示，原始记录可能保留 |
| femur model reload cut after track points | exact | 重载股骨截后轨迹 | key | show | none |  | gap_reload_femur_after |  |  |
| calculate gap thread stop calculate and update cutted implant to bone matrix | exact | 暂停计算并更新截后假体变换 | key | show | none |  | gap_update_after |  |  |
| calculate gap thread restart calculate cut after gap | exact | 重启截后间隙计算 | key | show | none |  | gap_restart_after |  |  |
| start collect cut after knee gap | exact | 开始截后间隙采集 | step | show | key |  | gap_after_start | l3 |  |
| stop collect cut after knee gap | exact | 停止截后间隙采集 | step | show | key |  | gap_after_stop | l3 | 未输出本次采点数或有效性结论 |
| collect cut after knee varus | prefix | 采集截后膝关节力线 | step | show | key |  | force_after | l3 | 查看内翻角与屈曲角的原始符号和数值 |
| force-line report: wrote picture4 | prefix | 写入截后力线图 | step | show | key |  | force_report_after | l3 |  |
| tibia model reload cut before track points | exact | 重载胫骨轨迹 | key | show | none |  | gap_reload_tibia |  | 截前和截后均可能写出 before，需查看对应切换记录 |
| ini file check para uuid is same as load plan uuid | exact | 验证参数与方案编号一致 | key | show | none |  | check_plan_match |  |  |
| ini file check para uuid is not same as load plan uuid | exact | 验证参数与方案编号不一致 | key | show | key |  | check_plan_mismatch |  | 核对历史参数能否用于当前方案 |
| ignore force-line collect: not on realtime page | exact | 非实时页，力线采集被忽略 | key | show | key |  | force_ignored |  |  |
| click start plan button and enter six view in gap whole page | exact | 进入六视图规划 | step | show | key |  | planning_start | l3 |  |
| click end plan button and exit six view in gap whole page | exact | 退出六视图规划 | step | show | key |  | planning_end | l3 |  |
| ^force-line report: skip \S+ \(no collect\)$ | regex | 未采集，跳过力线图 | key | show | key |  | force_report_skip |  |  |
| force-line report renderer: created offscreen vtkRenderWindow | prefix | 创建力线图离屏渲染窗口 | key | show | none |  | force_renderer |  |  |
| force-line report: femur_head ( | prefix | 力线图骨性标志坐标 | key | show | none |  | force_landmarks |  |  |
| force-line report renderer: saved | prefix | 力线图保存记录 | key | show | none |  | force_image_saved |  |  |

### 导航与工具

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| switch tibia step | exact | 胫骨导航 | step | show | key |  | nav_tibia | l2 | 步骤切换，不表示操作已完成 |
| switch femur step | exact | 股骨导航 | step | show | key |  | nav_femur | l2 | 步骤切换，不表示操作已完成 |
| switch femur drill step | exact | 股骨钻孔 | step | show | key |  | nav_femur_drill | l2 | 步骤切换，不表示操作已完成 |
| switch polish step | exact | 打磨 | step | show | key |  | nav_polish | l2 | 步骤切换，不表示操作已完成 |
| switch cutter step | exact | 截骨 | step | show | key |  | nav_cutter | l2 | 步骤切换，不表示操作已完成 |
| switch check step | exact | 截骨验证 | step | show | key |  | nav_check | l2 | 步骤切换，不表示操作已完成 |
| switch polish tibia proximal plane step | exact | 胫骨近端面步骤 | step | show | key |  | polish_tibia_proximal | l3 | 应结合当前模式区分导板与磨钻流程 |
| switch polish tibia vertical plane step | exact | 胫骨垂直面步骤 | step | show | key |  | polish_tibia_vertical | l3 | 应结合当前模式区分导板与磨钻流程 |
| switch polish femur distal step | exact | 股骨远端步骤 | step | show | key |  | polish_femur_distal | l3 | 应结合当前模式区分导板与磨钻流程 |
| switch polish femur posterior step | exact | 股骨后方步骤 | step | show | key |  | polish_femur_posterior | l3 | 应结合当前模式区分导板与磨钻流程 |
| switch polish femur anterior chamfer step | exact | 股骨前斜面步骤 | step | show | key |  | polish_femur_anterior_chamfer | l3 | 应结合当前模式区分导板与磨钻流程 |
| switch polish femur posterior chamfer step | exact | 股骨后斜面步骤 | step | show | key |  | polish_femur_posterior_chamfer | l3 | 应结合当前模式区分导板与磨钻流程 |
| switch femur drill anterior | exact | 股骨前方钻孔 | step | show | key |  | drill_femur_anterior | l3 |  |
| switch femur drill posterior | exact | 股骨后方钻孔 | step | show | key |  | drill_femur_posterior | l3 |  |
| switch cut femur distal hole1 | exact | 股骨远端截骨孔 1 | step | show | key |  | cut_femur_distal_hole1 | l3 |  |
| switch cut femur distal hole2 | exact | 股骨远端截骨孔 2 | step | show | key |  | cut_femur_distal_hole2 | l3 |  |
| switch cut femur posterior hole1 | exact | 股骨后方截骨孔 1 | step | show | key |  | cut_femur_posterior_hole1 | l3 |  |
| switch cut femur posterior hole2 | exact | 股骨后方截骨孔 2 | step | show | key |  | cut_femur_posterior_hole2 | l3 |  |
| switch cut tibia hole1 | exact | 胫骨截骨孔 1 | step | show | key |  | cut_tibia_hole1 | l3 |  |
| switch cut tibia hole2 | exact | 胫骨截骨孔 2 | step | show | key |  | cut_tibia_hole2 | l3 |  |
| switch check tibia vertical step | exact | 胫骨垂直面验证 | step | show | key |  | check_tibia_vertical | l3 | 仅表示切换验证步骤 |
| switch check tibia horizontal step | exact | 胫骨水平面验证 | step | show | key |  | check_tibia_horizontal | l3 | 仅表示切换验证步骤 |
| switch check femur distal step | exact | 股骨远端验证 | step | show | key |  | check_femur_distal | l3 | 仅表示切换验证步骤 |
| switch check femur posterior step | exact | 股骨后方验证 | step | show | key |  | check_femur_posterior | l3 | 仅表示切换验证步骤 |
| switch effector side A | exact | 末端切换到 A 面 | robot | show | key |  | effector_side | device |  |
| switch effector side B | exact | 末端切换到 B 面 | robot | show | key |  | effector_side | device |  |
| lock cutting guider marker to M-006-1 for current plan | exact | 本方案锁定截骨导板示踪器 | robot | show | key |  | guider_lock | device |  |
| auto switch guider marker to side | prefix | 自动切换导板示踪器安装面 | robot | show | key |  | guider_side | device | 0 对应 A 面，1 对应 B 面。日志仅表明程序切换，不证明实际安装面正确 |
| select reamer radius | prefix | 选择磨钻刀具规格 | robot | show | key |  | reamer_selected | device | 原文为 select reamer radius，输出的是除以 2 之前的规格值 |
| switch reamer radius | prefix | 切换磨钻刀具半径 | robot | show | key |  | reamer_radius | device | 输出的是规格值除以 2 后的半径 |
| reamer power stop | exact | 磨钻电源停止记录 | robot | show | key |  | reamer_power_stop | device | 需另查实际状态 |
| start robot fix line follow | exact | 启动定线跟随 | robot | show | key |  | follow_start | device |  |
| stop robot fix line follow | exact | 停止定线跟随 | robot | show | key |  | follow_stop | device |  |

## 关键信息

### 设备与机械臂

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| camera name | prefix | 相机信息 | robot | show | key |  | camera | device |  |
| probe para | prefix | 探针参数 | robot | show | key |  | probe_parameters | device |  |
| Marker type set to 反光球, z offset set to -5.32mm | exact | 反光球与 Z 轴偏移 | robot | show | key |  | marker_ball | device |  |
| Marker type set to 反光贴, z offset set to 0.0mm | exact | 反光贴与 Z 轴偏移 | robot | show | key |  | marker_sticker | device |  |
| kuka app is connected | exact | KUKA 应用已连接 | robot | show | key |  | kuka_connected | device |  |
| gravity command sent for selection 1 | exact | 发送重力补偿选择指令 · 默认 | robot | show | key |  | gravity_request | device | 按 UKAKukaCmd 当前编号解释，仅表示已经发送 |
| gravity command sent for selection 2 | exact | 发送重力补偿选择指令 · 无手柄磨钻 | robot | show | key |  | gravity_request | device | 按 UKAKukaCmd 当前编号解释，仅表示已经发送 |
| gravity command sent for selection 3 | exact | 发送重力补偿选择指令 · 磨钻 | robot | show | key |  | gravity_request | device | 按 UKAKukaCmd 当前编号解释，仅表示已经发送 |
| gravity command sent for selection 4 | exact | 发送重力补偿选择指令 · 导板 | robot | show | key |  | gravity_request | device | 按 UKAKukaCmd 当前编号解释，仅表示已经发送 |
| gravity command sent for selection | prefix | 发送重力补偿选择指令 | robot | show | key |  | gravity_request | device | 选择编号未知，请核对软件版本 |
| cart teach button is pressed | exact | 台车示教按钮按下 | robot | show | key |  | cart_pressed | device |  |
| cart teach button is released | exact | 台车示教按钮松开 | robot | show | key |  | cart_released | device |  |
| teach start requested: module_available= | prefix | 请求启动示教 | robot | show | key |  | teach_requested | device |  |
| teach module unavailable; waiting for cart teach button | exact | 示教模块不可用，等待台车按钮 | robot | show | key |  | teach_unavailable | device |  |
| teach requested; button release observed: | prefix | 示教按钮释放检查 | robot | show | key |  | teach_release_observed | device |  |
| robot teach stop retried; waiting for hard switch release | exact | 重试停止示教，等待释放硬开关 | robot | show | key |  | teach_stop_retry | device |  |
| robot is not teaching state and manual close mask | exact | 非示教状态手动关闭遮罩 | robot | show | key |  | teach_close_mask | device |  |
| robot teach stop requested; waiting for hard switch release | exact | 请求停止示教，等待释放硬开关 | robot | show | key |  | teach_stop_request | device |  |
| teach button pressed after release confirmation; starting robot handguiding | exact | 释放确认后再次按下，启动手动引导 | robot | show | key |  | teach_handguiding | device |  |
| reading handguding button is released so hard switch has close sucess | exact | 手动引导按钮释放，硬开关关闭 | robot | show | key |  | teach_hard_closed | device |  |
| teach workflow state=0, | prefix | 示教流程 · 机械臂断开 | robot | show | key |  | teach_state | device | 示教状态快照，需核对相邻中止记录 |
| teach workflow state=1, | prefix | 示教流程 · 已退出 | robot | show | key |  | teach_state | device | 当前示教状态，不代表手术结束 |
| teach workflow state=2, | prefix | 示教流程 · 示教中 | robot | show | key |  | teach_state | device |  |
| teach workflow state=3, | prefix | 示教流程 · 等待按下台车按钮 | robot | show | key |  | teach_state | device |  |
| teach workflow state=4, | prefix | 示教流程 · 等待释放台车按钮 | robot | show | key |  | teach_state | device |  |
| teach workflow state=5, | prefix | 示教流程 · 等待机械臂进入示教 | robot | show | key |  | teach_state | device |  |
| teach workflow state= | prefix | 示教流程状态 | robot | show | key |  | teach_state | device | 当前 RobotTeachState 编号未识别，请核对软件版本 |
| robot enter no motion state joint, a1: | prefix | 机械臂进入无运动状态 | robot | show | key |  | motion_idle | device |  |
| click stop button on mask widget joint, a1: | prefix | 点击遮罩停止按钮 | robot | show | key |  | mask_stop | device |  |
| send robot cmd default pose calibration | exact | 请求默认位姿校准 | robot | show | key |  | cmd_default_pose_calibration | device | 发送记录不能证明执行完成 |
| send robot cmd current pose calibration | exact | 请求当前位姿校准 | robot | show | key |  | cmd_current_pose_calibration | device | 发送记录不能证明执行完成 |
| send robot cmd teach | exact | 请求示教 | robot | show | key |  | cmd_teach | device | 发送记录不能证明执行完成 |
| send robot cmd origin | exact | 请求回原点 | robot | show | key |  | cmd_origin | device | 发送记录不能证明执行完成 |
| send robot cmd move | exact | 请求移动 | robot | show | key |  | cmd_move | device | 发送记录不能证明执行完成 |
| send robot cmd polish | exact | 请求打磨 | robot | show | key |  | cmd_polish | device | 发送记录不能证明执行完成 |
| send robot cmd fix line | exact | 请求定线 | robot | show | key |  | cmd_fix_line | device | 发送记录不能证明执行完成 |
| send robot cmd fix point | exact | 请求定点 | robot | show | key |  | cmd_fix_point | device | 发送记录不能证明执行完成 |
| send robot cmd fix plane | exact | 请求定面 | robot | show | key |  | cmd_fix_plane | device | 发送记录不能证明执行完成 |
| send robot cmd stop teach | exact | 请求停止示教 | robot | show | key |  | cmd_stop_teach | device | 发送记录不能证明执行完成 |
| send robot cmd stop origin | exact | 请求停止回原点 | robot | show | key |  | cmd_stop_origin | device | 发送记录不能证明执行完成 |
| send robot cmd stop move | exact | 请求停止移动 | robot | show | key |  | cmd_stop_move | device | 发送记录不能证明执行完成 |
| send robot cmd stop fix point | exact | 请求停止定点 | robot | show | key |  | cmd_stop_fix_point | device | 发送记录不能证明执行完成 |
| send robot cmd stop storage | exact | 请求停止收纳 | robot | show | key |  | cmd_stop_storage | device | 发送记录不能证明执行完成 |
| send robot cmd stop polish | exact | 请求停止打磨 | robot | show | key |  | cmd_stop_polish | device | 发送记录不能证明执行完成 |
| send robot cmd stop fix line | exact | 请求停止定线 | robot | show | key |  | cmd_stop_fix_line | device | 发送记录不能证明执行完成 |
| Moving robot to the default origin pose... | exact | 目标默认位姿 · 原点 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default drilling pose at tibia... | exact | 目标默认位姿 · 胫骨钻孔 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default drilling pose at femur rear & drilling... | exact | 目标默认位姿 · 股骨后方与钻孔 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default guider pose at femur drilling... | exact | 目标默认位姿 · 股骨钻孔导板 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default drilling pose at femur distal... | exact | 目标默认位姿 · 股骨远端钻孔 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default polishing pose at femur polishing... | exact | 目标默认位姿 · 股骨打磨 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default guider pose at femur area... | exact | 目标默认位姿 · 股骨区域导板 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default drilling pose at tibia ... | exact | 目标默认位姿 · 胫骨钻孔 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |
| Moving robot to the default drilling pose at femur polishing... | exact | 目标默认位姿 · 股骨打磨步骤钻孔 | robot | show | none |  | default_pose | device | 目标位姿不代表已到达 |

### 按键与融合

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [UKA input] stage=application active= | prefix | 应用活动状态 | robot | show | none |  | input_application | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=filter edge= | prefix | 按键过滤器 | robot | show | none |  | input_filter | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=device valid_before= | prefix | 按键有效性设置 | robot | show | none |  | input_device | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=device edge=press valid= | prefix | 设备层按下 | robot | show | none |  | input_device | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=device edge=release valid= | prefix | 设备层松开 | robot | show | none |  | input_device | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=main edge=press ts= | prefix | 主窗口按下 | robot | show | none |  | input_main | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=main edge=release ts= | prefix | 主窗口松开 | robot | show | none |  | input_main | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=navigation edge=press session= | prefix | 导航页按下 | robot | show | none |  | input_navigation | device | 须结合原文判断是否已转发或忽略 |
| [UKA input] stage=navigation edge=release session= | prefix | 导航页松开 | robot | show | none |  | input_navigation | device | 须结合原文判断是否已转发或忽略 |
| ^\[UKA input\] stage=filter ts=\S+ action=consume reason=tracker_tip$ | regex | 示踪器提示拦截按键 | robot | show | key |  | input_filter | device |  |
| ^\[UKA input\] stage=filter ts=\S+ action=consume reason=tip_held$ | regex | 提示期间持续拦截按键 | robot | show | key |  | input_filter | device |  |
| [UKA fusion] UI stop received cmd= | prefix | 界面收到融合停止指令 | robot | show | key |  | fusion_ui_stop | device | 需要继续核对状态与反馈 |
| fusion geometry step= | prefix | 融合约束几何参数 | robot | show | key |  | fusion_geometry | device |  |
| integration start, step | prefix | 融合流程启动 | robot | show | key |  | integration_start | device |  |
| integration enter teach | exact | 融合流程进入示教 | robot | show | key |  | integration_teach | device |  |
| integration enter fix line | exact | 融合进入定线 | robot | show | key |  | integration_fix_line | device |  |
| integration enter fix plane | exact | 融合进入定面 | robot | show | key |  | integration_fix_plane | device |  |
| integration interrupted, waiting to return to teach | exact | 融合中断，等待返回示教 | robot | show | key |  | integration_interrupted | device |  |
| integration finished | exact | 融合流程结束 | robot | show | key |  | integration_finished | device | 流程结束不能单独证明运动成功 |
| ^\[UKA fusion\] session=\S+ alignment calculation returned finite= | regex | 正位计算返回 | robot | show | key |  | fusion_align_result | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ prepare alignment step= | regex | 准备正位路径 | robot | show | key |  | fusion_align_prepare | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ midpoint step= | regex | 正位中间点 | robot | show | key |  | fusion_midpoint | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ direct alignment upgraded to midpoint reason= | regex | 直接正位改经中间点 | robot | show | key |  | fusion_reroute | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ send .+? flange ptp target_mm= | regex | 发送正位运动目标 | robot | show | key |  | fusion_send | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ motion send returned elapsed_ms= | regex | 运动发送函数返回 | robot | show | key |  | fusion_returned | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ event=stop retry summary retries= | regex | 停止重试汇总 | robot | show | key |  | fusion_retry_summary | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ event=first stop retry wait_ms= | regex | 首次重试停止 | robot | show | key |  | fusion_retry | device | 结合轮次、动作与阶段核对，函数返回不能证明运动完成 |
| ^\[UKA fusion\] session=\S+ event=user stop requested phase= | regex | 融合 · 用户请求停止 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=enter teach phase= | regex | 融合 · 进入示教 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=alignment calculation begin phase= | regex | 融合 · 开始计算正位 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=mask: alignment/progress phase= | regex | 融合 · 显示正位进度遮罩 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=waiting for continuous NOMOTION phase= | regex | 融合 · 等待持续无运动状态 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=waiting for teach exit notification phase= | regex | 融合 · 等待退出示教通知 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=motion dispatch phase= | regex | 融合 · 下发运动 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=NOMOTION notification phase= | regex | 融合 · 收到无运动通知 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=teach exited notification phase= | regex | 融合 · 收到示教退出通知 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=constraint started phase= | regex | 融合 · 进入约束 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=stop dispatch phase= | regex | 融合 · 下发停止指令 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=teach close retried after local teach exit phase= | regex | 融合 · 本地示教退出后重试关闭 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=basic stop requested phase= | regex | 融合 · 请求基础运动停止 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=awaiting NOMOTION phase= | regex | 融合 · 等待无运动状态 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=interrupt phase= | regex | 融合 · 中断状态快照 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=abort requested phase= | regex | 融合 · 请求中止 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=finished phase= | regex | 融合 · 流程结束快照 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=pedal pressed phase= | regex | 融合 · 脚踏按下 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=pedal pending phase= | regex | 融合 · 脚踏事件等待处理 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=pedal ignored outside teach phase= | regex | 融合 · 非示教阶段忽略脚踏 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=pedal released phase= | regex | 融合 · 脚踏松开 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=mask: waiting for stop/release phase= | regex | 融合 · 遮罩等待停止或释放 | robot | show | key |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=.+? phase= | regex | 融合状态快照 | robot | show | key |  | fusion_event | device | 时间与距离中的 -1 可能表示无可用数据，不能当作有效读数 |

### 自定义示教模块

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| custom module listening on | prefix | 自定义模块 · 启动监听 | robot | show | key |  | module_listening | device | 监听、连接、心跳和示教状态需分别确认 |
| custom module TCP connection accepted: | prefix | 自定义模块 · 接受 TCP 连接 | robot | show | key |  | module_connected | device | 监听、连接、心跳和示教状态需分别确认 |
| custom module version query attempt: | prefix | 自定义模块 · 尝试查询版本 | robot | show | key |  | module_version_query | device | 监听、连接、心跳和示教状态需分别确认 |
| custom module heartbeat recovered | exact | 自定义模块 · 心跳恢复 | robot | show | key |  | module_heartbeat_recovered | device | 监听、连接、心跳和示教状态需分别确认 |
| custom module version: | prefix | 自定义模块 · 版本反馈 | robot | show | key |  | module_version | device | 监听、连接、心跳和示教状态需分别确认 |
| closing residual teach mode after recovery | exact | 自定义模块 · 恢复后关闭残留示教 | robot | show | key |  | module_teach_close | device | 监听、连接、心跳和示教状态需分别确认 |
| custom module version query failed after 3 attempts; use legacy mode | exact | 自定义模块 · 版本查询失败，回退旧版模式 | robot | show | key |  | module_legacy | device | 监听、连接、心跳和示教状态需分别确认 |
| custom module heartbeat timeout: miss | prefix | 自定义模块 · 心跳超时 | robot | show | key |  | module_heartbeat_timeout | device | 监听、连接、心跳和示教状态需分别确认 |

### 启动与历史格式

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| APP dir path | prefix | 应用程序路径 | key | show | none |  | application_path |  |  |
| Global Maximum ThreeD Viewers is | prefix | 三维窗口数量上限 | key | show | none |  | viewer_max |  |  |
| ^Create \S+ ThreeD Viewers Success$ | regex | 成功创建三维窗口 | key | show | none |  | viewer_created |  |  |
| QCoreApplication applicationDirPath | prefix | Qt 应用目录 | key | show | none |  | qt_path |  |  |
| load rom path | prefix | 工具配置加载路径 | key | show | none |  | rom_path |  |  |
| set check plane thickness | prefix | 设置验证板厚度 | key | show | none |  | check_thickness |  |  |
| [PlanLoad] probe model missing: | prefix | 加载诊断 · 缺少探针模型 | key | show | key |  | plan_probe_missing |  |  |
| [PlanLoad] SKIP verify | prefix | 加载诊断 · 跳过验证模型处理 | key | show | key |  | plan_skip |  |  |
| [PlanLoad] navigation verification view states ready | exact | 加载诊断 · 验证视图准备就绪 | key | show | none |  | plan_ready |  |  |

## 异常

### 设备与流程

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ^[= ]*CRASH DETECTED[= ]*$ | regex | 软件崩溃 | lifecycle | show | anomaly |  | crash |  | 展开查看堆栈 |
| ^Caught signal \d+\b | regex | 软件崩溃 | lifecycle | show | anomaly |  | crash |  | 收到信号并输出堆栈 |
| [KUKA] motion command response: | prefix | KUKA 运动失败反馈 | robot | show | anomaly |  | motion_failed | device | 程序在此分支发出运动失败信号，原文保留控制端说明 |
| teach request rejected because robot is disconnected | exact | 机械臂断开，示教请求被拒绝 | robot | show | anomaly |  | teach_rejected | device |  |
| send teach cmd but robot app is disconnect | exact | 发送示教命令时机械臂应用已断开 | robot | show | anomaly |  | teach_disconnected | device |  |
| cannot send teach stop command because robot application is disconnected | exact | 机械臂应用断开，无法发送停止示教命令 | robot | show | anomaly |  | teach_stop_failed | device |  |
| teach workflow aborted: | prefix | 示教流程中止 | robot | show | anomaly |  | teach_aborted | device |  |
| kuka app is disconnected | exact | KUKA 应用断开 | robot | show | anomaly |  | kuka_disconnected | device | 请结合当前手术区间、后续连接状态定位 |
| integration align target unavailable | exact | 融合正位目标不可用 | robot | show | anomaly |  | integration_unavailable | device |  |
| ^\[UKA fusion\] session=\S+ alignment calculation failed elapsed_ms= | regex | 正位计算失败 | robot | show | anomaly |  | fusion_align_failed | device |  |
| ^\[UKA fusion\] session=\S+ alignment calculation returned finite=false\b | regex | 正位返回非有限值 | robot | show | anomaly |  | fusion_align_invalid | device |  |
| ^\[UKA fusion\] session=\S+ alignment calculation returned finite=0\b | regex | 正位返回非有限值 | robot | show | anomaly |  | fusion_align_invalid | device |  |
| ^\[UKA fusion\] session=\S+ interrupt reason= | regex | 融合运动中断 | robot | show | anomaly |  | fusion_interrupt | device |  |
| ^\[UKA fusion\] session=\S+ wait for still timed out elapsed_ms= | regex | 等待静止超时 | robot | show | anomaly |  | fusion_still_timeout | device |  |
| ^\[UKA fusion\] session=\S+ constraint region exit distance_mm= | regex | 离开约束区域 | robot | show | anomaly |  | fusion_constraint_exit | device |  |
| ^\[UKA fusion\] session=\S+ event=motion failure response phase= | regex | 融合 · 运动失败反馈 | robot | show | anomaly |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=still timeout phase= | regex | 融合 · 等待静止超时快照 | robot | show | anomaly |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=connection lost while stopping phase= | regex | 融合 · 停止时连接中断 | robot | show | anomaly |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=awaiting stop confirmation phase= | regex | 融合 · 等待停止确认 | robot | show | anomaly |  | fusion_event | device |  |
| ^\[UKA fusion\] session=\S+ event=.+? phase=StopUnconfirmed\b | regex | 融合 · 停止未确认 | robot | show | anomaly |  | fusion_event | device | 当前状态快照，不等同独立故障次数 |
| custom module status query timed out | exact | 自定义模块 · 状态查询超时 | robot | show | anomaly |  | module_query_timeout | device |  |
| custom module listen failed: | prefix | 自定义模块 · 监听失败，等待重试 | robot | show | anomaly |  | module_listen_failed | device |  |
| custom module rejected peer: | prefix | 自定义模块 · 拒绝对端连接 | robot | show | anomaly |  | module_rejected | device |  |
| custom module disconnected | exact | 自定义模块 · 连接断开 | robot | show | anomaly |  | module_disconnected | device |  |
| custom module write failed: | prefix | 自定义模块 · 写入失败 | robot | show | anomaly |  | module_write_failed | device |  |
| custom module heartbeat lost | exact | 自定义模块 · 心跳丢失 | robot | show | anomaly |  | module_heartbeat_lost | device |  |
| custom module receive buffer trimmed | exact | 自定义模块 · 接收缓冲区被裁减 | robot | show | anomaly |  | module_buffer_trimmed | device |  |

### 方案、模型和报告

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ^read plan path .* from external fail$ | regex | 外部方案读取失败 | key | show | anomaly |  | plan_read_failed |  |  |
| loading plan side NA | exact | 手术侧无法识别 | key | show | anomaly |  | plan_side |  |  |
| loading plan inout side NA | exact | 间室无法识别 | key | show | anomaly |  | plan_inout |  |  |
| Cant't find the femur model node in g_map_loaded_model_node | exact | 缺少股骨模型节点 | key | show | anomaly |  | missing_model |  |  |
| Cant't find the tibia model node in g_map_loaded_model_node | exact | 缺少胫骨模型节点 | key | show | anomaly |  | missing_model |  |  |
| Cant't find the femur component model node in g_map_loaded_model_node | exact | 缺少股骨假体模型节点 | key | show | anomaly |  | missing_model |  |  |
| Cant't find the tary model node in g_map_loaded_model_node | exact | 缺少胫骨托模型节点 | key | show | anomaly |  | missing_model |  |  |
| Cant't find the spacer model node in g_map_loaded_model_node | exact | 缺少垫片模型节点 | key | show | anomaly |  | missing_model |  |  |
| Cant't find the probe model node in g_map_loaded_model_node | exact | 缺少探针模型节点 | key | show | anomaly |  | missing_model |  |  |
| Cant't find the reamer model node in g_map_loaded_model_node | exact | 缺少磨钻模型节点 | key | show | anomaly |  | missing_model |  |  |
| mrml scene is null | exact | 三维场景为空 | key | show | anomaly |  | scene_missing |  |  |
| new qMRMLThreeDWidget Failed, Memory allocated failed! | exact | 三维窗口内存分配失败 | key | show | anomaly |  | viewer_memory |  |  |
| Capture Exception When Create Global ThreeD Widget | exact | 创建三维窗口异常 | key | show | anomaly |  | viewer_failed |  |  |
| ^The \S+th threed view widget out of vector range\.$ | regex | 三维窗口索引越界 | key | show | anomaly |  | viewer_range |  |  |
| force-line report renderer: failed to create offscreen window | exact | 力线图 · 创建离屏窗口失败 | key | show | anomaly |  | force_report_failed |  |  |
| force-line report renderer: femur/tibia polydata missing | exact | 力线图 · 缺少股骨或胫骨模型 | key | show | anomaly |  | force_report_failed |  |  |
| force-line report renderer: captured image is null | exact | 力线图 · 捕获图像为空 | key | show | anomaly |  | force_report_failed |  |  |
| force-line report renderer: captured image has no bone content, skip saving | prefix | 力线图 · 截图不含骨模型，跳过保存 | key | show | anomaly |  | force_report_failed |  |  |
| force-line report renderer: failed to save | prefix | 力线图 · 保存图像失败 | key | show | anomaly |  | force_report_failed |  |  |
| force-line report: failed to render | prefix | 力线图 · 渲染失败 | key | show | anomaly |  | force_report_failed |  |  |

## 噪声

### 高频记录与调试信息

| 日志匹配 | 匹配方式 | 软件步骤 | 类别 | 时间轴 | 标注 | 阈值 | 事件 ID | 轨道 | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| detect net ip | prefix | 网络接口地址 | noise | hide | none |  | network_address |  |  |
| ^before [^,\n]+ joint, a1:\S+ a2:\S+ a3:\S+ a4:\S+ a5:\S+ a6:\S+ a7:\S+$ | regex | 关节角转储 | noise | hide | none |  | joint |  |  |
| probe2ndi femur point | prefix | 股骨探针 NDI 坐标 | noise | hide | none |  | femur_ndi |  | 配套记录，不能重复计算采点数 |
| femurmarker2ndi NDIDATA | prefix | 股骨阵列 NDI 位姿 | noise | hide | none |  | femur_marker_ndi |  | 四元数在前，平移在后 |
| probe2ndi tibia point | prefix | 胫骨探针 NDI 坐标 | noise | hide | none |  | tibia_ndi |  | 配套记录，不能重复计算采点数 |
| tibiamarker2ndi NDIDATA | prefix | 胫骨阵列 NDI 位姿 | noise | hide | none |  | tibia_marker_ndi |  | 四元数在前，平移在后 |
| render-trace  | prefix | 渲染调试记录 | noise | hide | none |  | render_trace |  |  |
| implant combo popup combo_ | prefix | 假体下拉框显示或隐藏 | noise | hide | none |  | implant_popup |  |  |
| [PlanLoad] START | prefix | 加载诊断 · 开始 | noise | hide | none |  | plan_debug |  | 构建验证模型，不是术中验证结果 |
| [PlanLoad] END | prefix | 加载诊断 · 结束 | noise | hide | none |  | plan_debug |  | 构建验证模型，不是术中验证结果 |
| [PlanLoad] mesh | prefix | 加载诊断 · 模型参数 | noise | hide | none |  | plan_debug |  | 构建验证模型，不是术中验证结果 |
| [PlanLoad] verify | prefix | 加载诊断 · 验证模型处理 | noise | hide | none |  | plan_debug |  | 构建验证模型，不是术中验证结果 |
