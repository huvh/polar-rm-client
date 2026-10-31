# ASCII Bad Apple 默认开屏壁纸

默认 `StartupVisual → Wallpaper Profile` 改为 `ASCIIBadApple`。保留旧壁纸和导入入口；重置壁纸、删除用户壁纸后的默认回退也使用新默认。只换背景内容，不改液态玻璃、shader、启动导航或视频工作线程实现。

## 资源

- 来源：<https://github.com/Chion82/ASCII_bad_apple>，固定提交 `e15402689a94cb6d3ea08b56bff535e14beae47a`。
- 将上游 `play.txt` 的全部 2181 帧按其原始句点替换规则、100×30 字符和 10 Hz 时间线离线栅格化；不是以普通黑白原视频冒充 ASCII。
- 本地运行资源为 `assets/wallpapers/builtin/ascii-bad-apple.mp4`、同名 PNG 缩略图、JSON 来源/输出哈希清单和 `ASCII-BAD-APPLE-NOTICE.txt`。H.264、1280×720、218.1 秒、无音轨。
- 使用既有视频线程循环解码和 GPU 纹理合成。源动画的 10 Hz 不限制启动菜单刷新率；离开启动页后继续服从既有暂停与关闭所有者。
- 上游固定提交没有提供 LICENSE；按维护者要求提交适配和运行素材，保留来源与权利说明，不推断上游提供了额外素材许可。

离线重建：`python tools/build_ascii_bad_apple_wallpaper.py --source-dir LOCAL_CHECKOUT --font LOCAL_MONOSPACE_TTF --ffmpeg LOCAL_FFMPEG_EXE --out-dir assets/wallpapers/builtin`。
此工具检查原始数据哈希，不运行上游 Python 或 mplayer；运行客户端不需要转换工具、源仓库或网络。

## 配置兼容

默认修订号更新为 2。旧黑洞默认，以及没有修订号的更早默认视频，会在加载的副本中迁移；修订号 1 下明确选取的其他视频、导入壁纸与粒子/PKG 模式不变。修订号 2 下手动选回黑洞会持久保留。

维护者要求同步仓库默认时，提交的 `configs/default.json` 基于原仓库版本，只更新默认壁纸和修订号，不包含本机额外设置；本机该文件内容保持原样。新拉取的源码默认配置及便携包首次启动均使用 ASCII Bad Apple。

## 验证

- 新增 11 项专项：完整资源哈希、真实解码/尾帧/循环读取、视频暂停恢复和关闭、无外部播放器、缩略图缓存、CPU/GPU 帧与玻璃数据共用、默认迁移和重置、菜单高刷新请求。
- Windows 原生 OpenGL / RTX 5070 Ti Laptop GPU：1280×720、1600×900、1920×1080、2560×1440 均通过，截图记录在仓库同级 `ascii-bad-apple-evidence-20261101/gpu/`。仅为背景合成检查，不代表整机帧率验收。
- 扩展相关回归 58 套：56 PASS、2 FAIL、0 SKIP / INCOMPLETE，源码起止指纹一致；通过套件含 630 项 unittest。
- 两个现存失败：旧默认目录快照（上轮已对照 HEAD 证实同样 6 个断言失败）；`smoke_test` 引用已移除的 `rm_client.ui.hero_deploy`，在未修改 HEAD 测试的内存导入中复现同一异常。未重录快照或更改无关 Hero 模块来掩盖失败。新增的仅开屏默认值快照断言独立通过。
- 原始运行报告、GPU 图像及 HEAD 导入对照均保存在上述证据目录。
