# 第三方组件与再分发声明

本仓库随包分发以下第三方二进制，用于设备端界面读取（uiautomator2）。它们不是本项目原创，按 Apache License 2.0 再分发。

## `custom_components/guotrace_android/vendor/u2.jar`

- 上游：openatx/uiautomator2（<https://github.com/openatx/uiautomator2>）
- 许可：Apache License 2.0
- 文件 sha256：`87c8ac9505970d42aa5922baa90114808fda6f47f9e5fbd4caa0f621c2c8d30d`
- 用途：设备端 `app_process` 加载，提供 JSON-RPC 界面树服务（`dumpWindowHierarchy`）。
  由集成首次采集时自动 push 到设备 `/data/local/tmp/u2.jar`；上游 jar 内附带的
  `LICENSE-junit.txt` 属于其打包依赖 junit，随 jar 保留。
- 来源仓库：<https://github.com/regrevia/adb-mobile-use>（vendor/u2.jar 同源同哈希）

## Apache License 2.0

全文见 <https://www.apache.org/licenses/LICENSE-2.0>。

```
Copyright 2017 openatx

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```
