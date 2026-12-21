# Mechanical Design Skills

**用 Codex 在 Siemens NX 里建立可改尺寸的零件和装配，在 AutoCAD 里制作、修订和核对机械工程图。**

这套工具面向 Windows 上的机械设计工作。可以从草图、接口尺寸或现有零件开始，也可以直接拿一份 STEP 或 DWG 来审图。两个技能可以单独使用，已经有三维模型时可以直接从 `$cad` 开始。

[交给 Codex 安装](#1-交给-codex-安装) · [Windows 安装包](https://github.com/Annndy9527/mechanical-design-skills/releases/latest/download/Mechanical-Design-Skills-Windows.zip) · [纯技能包](https://github.com/Annndy9527/mechanical-design-skills/releases/latest/download/Mechanical-Design-Skills-Only.zip) · [运行环境](docs/environment.md) · [版本记录](CHANGELOG.md)

| 你要做的事 | 调用 | 交付和检查 |
| --- | --- | --- |
| 从想法推敲结构、定位和拆装顺序 | [`$ug`](skills/ug/SKILL.md) | 解释方案取舍，列出接口尺寸、依据及待测项。可以只讨论 |
| 建模、改型、验证装配 | [`$ug`](skills/ug/SKILL.md) | 用 NX Open 创建原生特征和装配约束，重开 `.prt`，改参后量测几何、检查自由度 |
| 从 PRT 或 STEP 出图 | [`$cad`](skills/cad/SKILL.md) | 单实体可生成 A2 三视图校样。零件图和装配图按实际结构补充剖视、尺寸、序号和明细栏 |
| 检查或修订已有 DWG | [`$cad`](skills/cad/SKILL.md) | 在副本上定点修改短文字，复开 DWG，比较图元、尺寸、多重引线和打印结果 |

## 三种安装方式，任选一种

第一次使用建议选第 1 种。已有 `ug` 或 `cad` 时，先核对版本和安装位置，避免同名技能重复出现。

### 1. 交给 Codex 安装

把下面这句话发给 Codex 即可。

> 请帮我安装 https://github.com/Annndy9527/mechanical-design-skills 里的两个技能。

只想安装一个时，在消息里写“只装 ug”或“只装 cad”。无需自己下载压缩包或输入命令。

**给 Codex**　收到本仓库的安装请求时，请按[安装说明](docs/installation.md#给安装助手的说明)将 `skills/ug` 和 `skills/cad` 作为两个独立技能处理。遵循本机规则，检查同名目录，完成后报告安装路径和验证结果。

### 2. Windows 一键安装

**[下载 Windows 安装包](https://github.com/Annndy9527/mechanical-design-skills/releases/latest/download/Mechanical-Design-Skills-Windows.zip)** · [最新 Release 与校验值](https://github.com/Annndy9527/mechanical-design-skills/releases/latest)

完整解压后双击 **`Install.exe`**，勾选 UG 建模、CAD 出图或两者，确认位置后点 **安装所选技能**。默认装给当前用户，也可以指定一个项目或已有技能目录。安装器离线运行，无需先装 Python。程序未签名，若系统限制运行，可选第 3 种方式。

### 3. 手动解压技能文件夹

**[下载纯技能包](https://github.com/Annndy9527/mechanical-design-skills/releases/latest/download/Mechanical-Design-Skills-Only.zip)**。这个 ZIP 打开后只有 `ug` 和 `cad` 两个文件夹。把需要的文件夹直接解压到 Codex 的技能目录，保留其中的脚本、资料和示例。

| 谁能使用 | Windows 下的解压位置 |
| --- | --- |
| 当前用户的所有项目 | `%USERPROFILE%\.agents\skills\` |
| 仅指定项目 | `<项目根目录>\.agents\skills\` |
| 已统一管理技能的用户 | 使用 Codex 已识别的技能目录 |

解压后应能直接找到 `ug/SKILL.md` 或 `cad/SKILL.md`。不要多套一层压缩包名或 `skills`。遇到同名目录先取消合并，按[更新说明](docs/installation.md#更新和停用)处理。

### 确认安装

在 Codex 输入 `$`，查找 **UG建模** 或 **CAD出图**。如果没有出现，先检查目录层级，再重启 Codex。

只讨论结构或规划图纸，装好技能就能开始。实际建模、转换或打印需要相应的 Python 依赖、NX 或 AutoCAD。三个入口都只安装技能。[按任务准备环境](docs/environment.md) · [首次运行和验证](docs/installation.md#验证安装)

## 跟着一个孔距看完整流程

示例中有一块 **50 × 30 × 4 mm** 的板和一根台阶销。板的两个 Ø4 mm 通孔关于中心对称，销装在右孔中。只改一个参数 `hole_pitch`，就能同时检验零件的尺寸关系和装配约束。

![双孔板和台阶销分解示意。孔距从 30 增至 34 毫米时，两孔各向外移动 2 毫米，销轴随右孔移动。](docs/images/plate-pin.svg)

1. **建模**　[建模脚本](skills/ug/examples/plate_pin.py)把两孔中心设在 `±hole_pitch/2`，创建 `plate.prt`、`pin.prt` 和总装 `joint.prt`。板固定，销保留绕自身轴线旋转的自由度。
2. **验证**　[回读脚本](skills/ug/examples/check_plate_pin.py)在独立 NX 进程里重开总装，临时把孔距从 30 改到 34 mm。预期右孔和销轴的 X 坐标从 +15 移至 +17 mm，孔径仍为 4 mm。脚本撤销改动并检查三个文件的内容是否保持原样。
3. **出图**　将保存的 **`plate.prt`** 交给 [单件出图脚本](skills/cad/scripts/draft.py)。它使用原始的 **30 mm** 孔距。要出 34 mm 版，需另存改参后的零件。总装 `joint.prt` 需要单独规划视图和明细栏。

上图按示例参数绘制。两组独立构造的 STEP 样件已通过三视图投影和 DXF 回读检查。NX 装配求解、DWG 复开和 PDF 复打仍需在具备相应软件与许可的环境中验证。

## 在 Codex 里试用

安装后，可以把以下任意一段作为第一条指令。请先指定允许写入的项目工作区。

**只讨论机构**

> 用 $ug 比较台阶销和带挡圈直销的定位与拆卸方式。销需要转动，只能从上方装入。列出必须补测的尺寸，先不改模型。

**运行仓库中的建模示例**

> 用 $ug 在项目中新建示例目录，运行双孔板与台阶销示例。重开总装，比较改参前后的孔中心、孔径、销轴位置和自由度。保留原始模型。

**制作单件校样**

> 用 $cad 读取上一步保存的 plate.prt，制作第一角投影 A2 三视图。给我可编辑的 DWG 和打印 PDF，复开核对尺寸，列出仍需补充的制造标注。

## 工具如何配合

- **NX 路径**　通过 [PowerShell 启动器](skills/ug/scripts/run-journal.ps1)调用 NX 自带的 journal 执行器。PRT 出图可沿用同版图页，或在符合条件的单件副本上新建三视图。
- **STEP 路径**　[几何读取](skills/cad/scripts/model.py)和[投影](skills/cad/scripts/project.py)使用 Open CASCADE。仅需 DXF 校样时，可以在 CAD Python 环境中完成，无需启动 NX 和 AutoCAD。
- **DWG 与打印**　[原生程序入口](skills/cad/scripts/native.py)调用 AutoCAD Core Console，在独立目录中另存和复开图纸。[DXF 核验](skills/cad/scripts/dxf_ops.py)与 [PDF 核验](skills/cad/scripts/plot_check.py)分别检查图元和纸面结果。

**交付边界**　校样中的括号尺寸用于核对外形。跨格式导出的 DWG 不会随 PRT 自动更新。公差、材料、工艺及标准符合性仍需按设计依据审定。详见[制图方法](skills/cad/references/drafting.md)和[命令参考](skills/cad/references/workflow.md)。

**文件边界**　模型、图纸、工作副本和日志请保存在技能仓库之外。运行记录可能包含路径、命令、图纸内容和进程信息。对外分享前另行检查文件属性、图签及外部引用。
