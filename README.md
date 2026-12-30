# guotrace-android

Home Assistant 自定义集成：通过 ADB 从运行在 [redroid](https://github.com/kylin7226/ha-addon/tree/main/redroid)
容器里的快递 App（菜鸟 / 拼多多 / 京东 / 顺丰 / 丰巢 / 快递100）读取包裹状态、取件码与物流轨迹。

- 数据源：`uiautomator` 控件树（优先常驻 uiautomator2 服务，回退 CLI `/dev/tty`）+ `dumpsys notification`（入柜取件码）
- 导航：轮询等待（`dumpsys activity` 前台校验 + 退避轮询）替代固定 sleep；滑动坐标按 `wm size` 动态计算；失败时 `logcat` 识别崩溃/ANR
- 控件树文本清洗零宽字符与多余空白，App 改版时优先适配 `selectors.yaml`
- 状态归一化与跨 App 去重合并移植自 [homeassistant-guotrace](https://github.com/kylin7226/homeassistant-guotrace)
- 依赖：`adb-shell`、`PyYAML`；HA 2026.12+；随包分发 Apache-2.0 的 `vendor/u2.jar`（见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)）

## 安装

### HACS（推荐）

1. HACS → 右上角菜单 → **Custom repositories**，添加 `https://github.com/kylin7226/guotrace-android`，类别选 **Integration**。
2. 在 HACS 搜索 **GuoTrace Android** 安装，重启 Home Assistant。
3. 在 HAOS 安装 redroid 应用并启动（ADB 5555）。

### 手动安装

复制 `custom_components/guotrace_android` 到 HA 的 `config/custom_components/` 并重启。

### 配置

1. 设置 → 设备与服务 → 添加集成 → 「裹迹 Android」，填 redroid 地址与端口，勾选 App（列表按设备已安装应用过滤）。
2. 在 Redroid 面板扫码登录各 App；实体与卡片数据即出现。
3. 之后可在集成卡片菜单「重新配置」修改地址/端口（如平板无线调试端口 42893）与启用的 App，无需删除条目。
4. 删除集成条目时只清理集成部署到设备的辅助服务（`/data/local/tmp/u2.jar` 与 uiautomator2 进程），不会卸载 App 或清除登录数据。

## 卡片

集成会自动注册 Lovelace 资源（`/guotrace_android/guotrace-android-card.js`），
在仪表盘添加类型 `guotrace-android-card` 的卡片即可：

```yaml
type: custom:guotrace-android-card
title: 📦 全家快递
# theme_preset: ocean   # ocean / meadow / apricot / iris（自动明暗两套）
# summary_only: true    # 仅显示各状态数量，不展开列表
# hide_fields: [eta, courier, received]   # 隐藏预计送达/快递员/签收时间
```

支持状态分组（待取/运输中/…）、按 App 筛选、取件码点按复制、轨迹展开、手动刷新、应用更新与登录失效提示。
展开行可编辑备注（持久化到 `.storage`）、★ 关注（置顶）、👁 隐藏（顶部出现「已隐藏」切换以便恢复），复制完整单号并跳转 17TRACK 查询。
✎ 别名（如"给爸妈买的"）与 ✓ 已取（90 天内显示为已取件）由 organizer 持久化。

## 补充查询与变更检测

- **补充查询**：列表页轨迹稀疏时，按运单号调快递100 / 快递鸟 API 补全完整轨迹
  （集成选项里选服务并填客户/密钥，默认关闭；保存后自动生效，每次轮询最多 1 次外部查询，按运单缓存 1h/24h）。
- **变更检测**：每次成功轮询（含定时与手动）对比相邻快照，按运单粒度触发 `guotrace_android_parcel_changed`
  （`new` / `status` / `progress`），可直接用于自动化。
- **诊断**：集成详情页导出 host/apps、courier 服务、同步日志与状态计数（密钥脱敏）。
- **应用部署**：卡片 ⬆ 按钮一键安装/升级全部勾选 App（`APK_SOURCES` 下载 → `adb push` → `pm install -r`，
  可在集成选项 `apk_sources` 覆盖各 App 的 APK 地址）。
- **登录状态**：`login_state` 三态 `logged_in`（解析到包裹）/ `ok`（页面正常）/ `expired`（登录页），
  随包裹实体与卡片横幅暴露。

## 配置项

| 项 | 默认 | 说明 |
| --- | --- | --- |
| host / port | `core-redroid` / 5555 | redroid ADB 地址（「重新配置」可修改，无线调试端口也可） |
| apps | 菜鸟+拼多多+京东+顺丰 | 启用的 App（含快递100共 6 个，列表按 `pm list packages` 过滤已安装；「重新配置」可改） |
| poll_interval | 15 分钟 | 轮询间隔（5–1440，修改后自动重载生效） |
| courier_service / customer / api_key | 关闭 / — / — | 快递100 或快递鸟补充查询凭据（密码框） |
| apk_sources | 内置 | 覆盖各 App APK 下载地址（JSON，仅接受 http/https） |

每个 App 附带「应用信息」实体：`dumpsys package` 读取 versionName/versionCode，
`dumpsys activity` 判断前台/后台/未安装，App 被杀时可在 HA 中观察。

控件定位在 `selectors.yaml`，App 改版时只改该文件。

## 开发

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[test]" homeassistant
.venv/bin/python -m pytest   # 67 个用例
```
