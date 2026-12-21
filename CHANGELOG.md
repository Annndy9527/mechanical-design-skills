# 版本记录

## v0.2.0

- 现在可以把仓库链接和安装要求交给 Codex，也可以在 [Releases](https://github.com/Annndy9527/mechanical-design-skills/releases/latest) 下载 Windows 离线安装包或纯技能包。
- Windows 安装器支持选择 `ug`、`cad` 或同时安装。可安装到当前用户、指定项目或已有技能目录，也可检查常见程序入口、停用并备份本版技能。
- 纯技能包顶层只有 `ug/` 和 `cad/`，每个文件夹都带有完整的技能文件和 MIT 许可证。安装器内嵌同一份压缩包。
- 更新公开下载、环境检查、同名目录处理和首次使用说明。保留原有建模与出图逻辑。NX 和 AutoCAD 的许可、装配求解、DWG 复开与打印效果仍需在实际环境中验证。

## v0.1.0

初版包含两个可以独立安装的 Codex 技能。

- `ug` 提供 NX journal 启动器、双孔板和台阶销建模示例，以及改参、几何和装配回读检查。
- `cad` 提供 STEP 投影、NX 图页处理、DWG 副本修订和 DXF、PDF 核验脚本。单件出图使用当前 Python，也可通过 `--cad-python` 指定几何计算环境。
- [安装说明](docs/installation.md)区分技能安装、离线自检和原生软件验证。[环境说明](docs/environment.md)列出各流程的依赖及常见故障。

本版在发布前运行了 10 项 CAD 测试。另用两块独立构造的 50 × 30 × 4 mm 双孔板做了 STEP 投影和 DXF 回读。孔距分别为 30 和 34 mm，两组图中均读到两个 Ø4 mm 圆和三个视图，外形尺寸一致。

本次发布检查未运行 NX 或 AutoCAD。原生建模、装配求解、DWG 转换及 PDF 打印应按目标环境另行验证。
