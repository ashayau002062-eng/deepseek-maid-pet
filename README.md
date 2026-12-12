# DeepSeek 拟人桌宠 · 深海女仆

> **下载（Windows，免安装）**：[Releases v2.0.0](https://github.com/ashayau002062-eng/deepseek-maid-pet/releases/tag/v2.0.0) 附 `DeepSeekMaidPet.exe` 与动作预览 `preview.webp`。EXE SHA256：`f32c3680498805d57a4f4e4ff92986e0046be05df7d2de544fec32cbb607c190`。

Windows 透明置顶桌宠。双击 `dist\DeepSeekMaidPet.exe` 即可运行，不需要安装 Python。`dist\preview.webp` 是约 16.5 秒的动作预览，用浏览器打开即可。预览的海蓝背景只用于演示，实际窗口没有底色。

## 怎么玩

- **单击**眨眼、闪星；**1.2 秒内点三下**会生气。睡着时点一下叫醒她。
- **左键拖动**可以跨屏移动。停一下再松手会直落，甩动松手会带惯性。落地会弹跳、坐下再站起。
- **滚轮**调大小。**右键**打开菜单，可预览表情、主动散步、打盹、关闭自动散步、调整大小和速度，或暂停、退出。关闭「沿任务栏散步」后仍有呼吸、摆尾和表情。
- **左键托盘图标**隐藏或显示，右键打开同一套菜单。暂停、隐藏期间停止动画计时。闲置约 60 秒会睡觉。
- 大小、速度和散步开关保存在 `%APPDATA%\DeepSeekPet\settings.json`，保留旧版大小和速度。建议先试 **230 px、1×**。开机启动默认关闭，只有在菜单勾选后才会写入当前用户的 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\DeepSeekMaidPet`。

## 第二版重做了什么

1. **修正行走与重绘。** 旧版把速度直接当作每帧位移；现在按秒积分，步速随大小和速度倍率调整。每帧主动请求重绘，睡眠、表情不再依赖移动窗口才刷新。各动作共用脚底基线，缩放时不再跳出工作区。
2. **重新制作透明帧。** 7 张原图未改动。优先使用原始 Alpha，分别处理待机白底和跌倒灰底；保留头发、鞋、鲸尾和凳子。把半身表情配准到站姿，眨眼只切眼部。46 张主帧加一层独立鲸尾，均为 512 × 512；待机、眨眼和微笑帧需要叠加 `fin_00.png`。高分屏按设备像素比取图。
3. **重新编排动作。** 呼吸、摆尾与眨眼分开；行走不被自动眨眼打断，微笑结束后重新计时。腾空时只播放空中姿势，落地后才出现扬尘、缓冲和起身。连点可打断尚未结束的眨眼。
4. **改用 Windows 原生透明命中。** 不再每 80 毫秒切换整个窗口的穿透属性。托盘与角色共享动态菜单，支持滚轮缩放、原地陪伴和手动表情。托盘图标取自原图头像。

## 源码运行与构建

在项目根目录使用 PowerShell。测试环境为 Windows、Python 3.12、PySide6 6.12。运行桌宠本身只需要 PySide6；素材工具使用 Pillow、NumPy、OpenCV，打包使用 PyInstaller。

```powershell
python -m pip install -r requirements.txt
python main.py
# 只有需要重新生成素材时才运行下一行
python tools/prepare_sprites.py
python -m unittest discover -s tests -v
python main.py --selftest
.\build_exe.ps1
.\dist\DeepSeekMaidPet.exe --selftest
```

- `config/animations.json`：精灵表网格、帧序、帧率、循环和行为参数。`hold` 会停在末帧等物理事件，`once` 完成后由 `deepseek_pet/brain.py` 处理返回状态。新增素材时还需在 `tools/prepare_sprites.py` 配置锚点与蒙版；参数针对本项目七张原图，不是通用抠图模型。
- `deepseek_pet/window.py`：窗口、输入、物理与动画同步、绘制、托盘。`physics.py`：运动与碰撞。`sprites.py`：按需读取并缓存每帧的一个分辨率。
- 自检不加载个人偏好、不显示托盘。结果写到工作目录 `selftest_output/`，涵盖 10 个状态及恢复站立。自检使用固定步长驱动实际渲染器；不能替代真实桌面穿透测试。
- 本次验收：23 项测试通过；源码和单文件 EXE 的 11 张自检截图像素一致；本机 150% 缩放下验证了窗口中心命中、透明角落穿透、三连击与拖放恢复。未实测不同缩放率的多屏组合。
- 旧版源码和成品的本机备份在 `build/review/muse-src.zip`、`build/review/muse-dist.zip`。如要清理整个 `build/`，先移走需要保留的备份。
