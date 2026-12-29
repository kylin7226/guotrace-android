# guotrace-android

Home Assistant 自定义集成：通过 ADB 从运行在 [redroid](https://github.com/kylin7226/ha-addon/tree/main/redroid)
容器里的快递 App（菜鸟 / 拼多多 / 京东 / 顺丰 / 丰巢）读取包裹状态与取件码。

- 数据源：`uiautomator` 控件树 + `dumpsys notification`（入柜取件码）
- 状态归一化与跨 App 去重合并移植自 [homeassistant-guotrace](https://github.com/kylin7226/homeassistant-guotrace)
- 依赖：`adb-shell`、`PyYAML`；HA 2026.12+

## 安装

1. 在 HAOS 安装 redroid 应用并启动（ADB 5555）。
2. 复制 `custom_components/guotrace_android` 到 HA 的 `config/custom_components/`。
3. 设置 → 设备与服务 → 添加集成 → 「裹迹 Android」，填 redroid 地址与端口，勾选 App。
4. 在 Redroid 面板扫码登录各 App；实体与卡片数据即出现。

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

支持状态分组（待取/运输中/…）、按 App 筛选、取件码点按复制、轨迹展开、手动刷新与登录失效提示。
展开行可编辑备注（持久化到 `.storage`）、★ 关注（置顶）、👁 隐藏，复制完整单号并跳转 17TRACK 查询。
✎ 别名（如"给爸妈买的"）与 ✓ 已取（90 天内显示为已取件）由 organizer 持久化。

## 补充查询与变更检测

- **补充查询**：列表页轨迹稀疏时，按运单号调快递100 / 快递鸟 API 补全完整轨迹
  （集成选项里选服务并填客户/密钥，默认关闭；每次轮询最多 1 次外部查询，按运单缓存 1h/24h）。
- **变更检测**：对比相邻快照，按运单粒度触发 `guotrace_android_parcel_changed`
  （`new` / `status` / `progress`），可直接用于自动化。
- **诊断**：集成详情页导出 host/apps、courier 服务、同步日志与状态计数（密钥脱敏）。
- **应用部署**：卡片 ⬆ 按钮一键安装/升级全部勾选 App（`APK_SOURCES` 下载 → `adb push` → `pm install -r`，
  可在集成选项 `apk_sources` 覆盖各 App 的 APK 地址）。
- **登录状态**：`login_state` 三态 `logged_in`（解析到包裹）/ `ok`（页面正常）/ `expired`（登录页），
  随包裹实体与卡片横幅暴露。

## 配置项

| 项 | 默认 | 说明 |
| --- | --- | --- |
| host / port | `core-redroid` / 5555 | redroid ADB 地址 |
| apps | 菜鸟+拼多多+京东+顺丰 | 启用的 App（含快递100共 6 个，列表按 `pm list packages` 过滤已安装） |
| poll_interval | 15 分钟 | 轮询间隔（5–1440） |

每个 App 附带「应用信息」实体：`dumpsys package` 读取 versionName/versionCode，
`dumpsys activity` 判断前台/后台/未安装，App 被杀时可在 HA 中观察。

控件定位在 `selectors.yaml`，App 改版时只改该文件。

## 开发

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[test]" homeassistant
.venv/bin/python -m pytest
```
