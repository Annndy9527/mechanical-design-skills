# 安装和第一次运行

[项目首页](../README.md) · [下载与校验](https://github.com/Annndy9527/mechanical-design-skills/releases/latest) · [运行环境与排错](environment.md)

只需选择下列一种方式。技能负责告诉 Codex 如何处理任务，附带脚本、资料和示例。安装不会配置商业软件、激活许可证或下载 Python 依赖。先做结构讨论或审图规划时，可以直接跳到[验证安装](#验证安装)。

## 1. 交给 Codex 安装

在 Codex 中发出安装请求，附上仓库地址即可。若只想在某个项目中使用，先打开该项目，并说明“只安装到当前项目”。

> 请帮我安装 https://github.com/Annndy9527/mechanical-design-skills 里的两个技能。

### 给安装助手的说明

1. 先确认用户要安装哪些技能、安装到哪里。若只是咨询仓库内容，保持只读。按当前机器和项目的安装规则工作，优先使用已配置并由 Codex 识别的技能目录。已有目标时无需重复询问。
2. 从本仓库的同一版本选取 `skills/ug`、`skills/cad`，可只装一项。可以使用可用的技能安装工具，也可将完整目录放到目标位置。不要把仓库根目录当成单个技能。若从 Release 安装，使用 `Mechanical-Design-Skills-Only.zip` 中的 `ug/` 和 `cad/`。
3. 写入前检查用户级和项目级是否有同名技能、目录链接或本地修改。相同内容可复用，有差异时先说明，保留原文件并征得用户同意再处理。不要替用户修改全局配置或静默安装运行依赖。
4. 完成后检查所选目录中的 `SKILL.md`、名称、脚本与相对引用，报告实际目录和可用范围。只在得到明确授权后运行建模或制图任务。文件检查通过与 Codex 已经列出技能应分别说明。

## 2. Windows 一键安装

[下载 Windows 安装包](https://github.com/Annndy9527/mechanical-design-skills/releases/latest/download/Mechanical-Design-Skills-Windows.zip)，完整解压并双击 **Install.exe**。使用 Windows 的 .NET Framework 4.8 运行环境。无需 Git、Python 或管理员权限，目标目录需要可写。程序未进行代码签名，建议先[核对下载文件](#如何核对下载)。如果系统限制运行，请使用纯技能包，无需更改系统安全设置。

1. 勾选 **UG 建模**、**CAD 出图**，或保留两项。
2. 核对安装位置。**当前用户** 使用用户主目录下的 `.agents\skills`。**仅此项目** 选择现有项目根目录，程序会在里面创建 `.agents\skills`。**自定义技能目录** 直接选择已被 Codex 识别的技能父目录。
3. 点击 **安装所选技能**。安装器先核对所有选项，再写入缺少的目录。完全相同的技能会跳过，发现同名不同内容、额外文件或路径链接时会停止。请勿通过合并文件夹来解决冲突。

**检查环境** 只查看常见位置和 PATH 中的 Python、NX Journal 和 AutoCAD Core Console 入口。它不运行这些程序，也不验证模块、版本或许可证。更多检查见[运行环境](environment.md)。

## 3. 手动解压

[下载纯技能包](https://github.com/Annndy9527/mechanical-design-skills/releases/latest/download/Mechanical-Design-Skills-Only.zip)。ZIP 顶层直接包含 `ug` 和 `cad`。在资源管理器中打开压缩包，选中所需文件夹，复制到下表中的一个位置。使用“全部解压”时，把目的地指定到技能父目录，检查系统是否自动多加了包名。

| 安装范围 | 目标目录 | 完成后的示例 |
| --- | --- | --- |
| 当前用户 | `%USERPROFILE%\.agents\skills` | `%USERPROFILE%\.agents\skills\ug\SKILL.md` |
| 仅当前项目 | `<项目根目录>\.agents\skills` | `<项目根目录>\.agents\skills\cad\SKILL.md` |
| 已有统一管理的目录 | Codex 已识别的技能父目录 | `<技能父目录>\ug\SKILL.md` |

如果有专用技能目录，请按本机设置安装，避免重复放入多个搜索位置。标准位置见 [OpenAI 的技能发现说明](https://learn.chatgpt.com/docs/build-skills)。默认目录不存在时可手动创建。保留每个技能下的 `agents`、`references`、`scripts` 及适用的 `examples` 等子目录。

安装两个技能后的关键文件如下。

```text
<技能父目录>/
├── ug/
│   ├── SKILL.md
│   ├── examples/plate_pin.py
│   └── scripts/run-journal.ps1
└── cad/
    ├── SKILL.md
    └── scripts/draft.py
```

### 如何核对下载

公开下载无需登录。GitHub 自动附加的 `Source code` 是源码包，里面的技能在 `skills/` 下。如果只想安装，请使用上述两个专用附件之一。

同一版本的 [SHA256SUMS.txt](https://github.com/Annndy9527/mechanical-design-skills/releases/latest/download/SHA256SUMS.txt) 列出两个 ZIP 的摘要。在下载目录中打开 PowerShell，运行下列命令，按文件名逐一比对。

```powershell
Get-ChildItem -File -Filter 'Mechanical-Design-Skills-*.zip' | Get-FileHash -Algorithm SHA256
```

## 验证安装

用 Codex 打开要工作的项目，在输入框中键入 `$`，查找 **UG建模** 或 **CAD出图**。未显示时检查安装范围和目录层级，确认 `SKILL.md` 里的名称为 `ug` 或 `cad`，再重启 Codex。可以先任选一句试用。

> 使用 $ug 解释双孔板示例中的孔距怎样控制两个孔的位置。只讨论，暂不运行程序。

> 使用 $cad 解释 STEP 单件校样和完整装配图的区别，暂不生成文件。

### 准备运行示例

只有需要实际调用软件或脚本时，才需要下面的操作。请在**设计项目根目录**打开 PowerShell 7，先运行以下两行。后续示例沿用这两个变量，输出放在设计项目的 `runtime` 中。

```powershell
$project = (Get-Location).ProviderPath
$target = Join-Path $HOME '.agents\skills'
```

仅安装到项目时，改用 `$target = Join-Path $project '.agents\skills'`。若使用自定义目录，将 `$target` 设为直接包含 `ug` 或 `cad` 的文件夹绝对路径。

### 只检查 CAD 脚本

请先设置下方示例所需的 [CAD Python 环境](environment.md#python-环境)，确认 `$cadPy` 指向已安装依赖的解释器。本组测试在内存中运行，不启动原生软件。

```powershell
& $cadPy -B -X utf8 "$target\cad\scripts\test_drafting.py" -v
if ($LASTEXITCODE -ne 0) { throw 'CAD 测试失败' }
```

预期会看到 `Ran 10 tests` 和 `OK`。检查内容包括尺寸倍率、剖面孔洞、文字修订范围、图层锁定、多重引线及明细栏覆盖。

### 运行 NX 示例

需要能执行 NX Open Python journal 的本地 NX 环境。运行前请确保已安装 `ug`。安装目录发现方式见[环境说明](environment.md)。示例会在项目的 `runtime` 下创建新目录，目录名由本次运行生成。

```powershell
$ug = Join-Path $target 'ug'
$caseDir = Join-Path $project ('runtime\plate-' + [guid]::NewGuid().ToString('N'))
& "$ug\scripts\run-journal.ps1" "$ug\examples\plate_pin.py" -JournalArgs @($caseDir)
& "$ug\scripts\run-journal.ps1" "$ug\examples\check_plate_pin.py" -JournalArgs @($caseDir)
$check = Get-Content -LiteralPath "$caseDir\check.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if ($check.status -ne 'passed') { throw '请先检查 NX 回读结果' }
$check.base.joint.pin_origin
$check.edited.joint.pin_origin
```

预期销轴原点由 `(15, 0, 4)` 移到 `(17, 0, 4)`，单位为毫米。检查结束后打开 `joint.prt` 可查看原始装配。保留同目录的两个零件，避免装配引用丢失。

### 把单件交给 CAD

先按[环境说明](environment.md)准备 `$py` 和 `$cadPy`。下面用已保存的 `plate.prt` 演示。已有独立 STEP 时，跳过 NX 示例，将下方第二行替换为 `$part = (Get-Item -LiteralPath (Read-Host '输入单件 STEP 的绝对路径')).FullName`。两种输入生成 DWG 和 PDF 都需要 AutoCAD。

```powershell
$tools = Join-Path $target 'cad\scripts'
$part = Join-Path $caseDir 'plate.prt'
$job = Join-Path $project ('runtime\drawing-' + [guid]::NewGuid().ToString('N'))
& $py -B -X utf8 "$tools\draft.py" $part $job --cad-python $cadPy --title '双孔板投影' --number 'DEMO-01'
if ($LASTEXITCODE -ne 0) { throw '出图未通过，请保留本次运行目录排查' }
Get-Item -LiteralPath "$job\cad\drawing.dwg", "$job\cad\plot.pdf"
```

单件输入必须只有一个实体。自动创建 NX 三视图还要求毫米单位、无已有图页、标准视向正确。已有图页、装配图和已有 DWG 的处理步骤见[运行流程](../skills/cad/references/workflow.md)。

| 验收项 | 查看内容 |
| --- | --- |
| `cad/drawing.dwg` | 三视图方向、可编辑尺寸、孔位和图层 |
| `cad/plot.pdf` | 纸张、比例、线宽、字体和文字遮挡 |
| `dxf-check.json`、`pdf-check.json` | 图元、实测尺寸、复打差异及布局提示 |
| `proof.json` | 自动检查状态。即使为 `automatic_checks_passed_visual_review_required`，仍需人工看图 |

## 更新和停用

- **更新**　先确认旧版的位置和本地改动。将旧版备份到 Codex 技能搜索范围以外，安装新版后再做上面的验证。不要直接覆盖本地修改。
- **使用安装器停用**　选择原安装位置，只勾选需要停用的技能。点 **停用并备份**，选择同一磁盘上、技能目录外的备份位置，确认后将完整目录移入新备份文件夹。只处理与该安装包完全一致的技能。
- **手动停用或恢复**　关闭相关任务，将需要停用的技能文件夹移到搜索范围外。恢复时先确认目标没有重名，再把原文件夹放回。保留项目模型、图纸和运行记录。

## 维护者如何构建和测试

普通安装无需此步骤。在 64 位 Windows 上使用 Python 3.11 或更高版本、.NET Framework 4.8 的 C# 编译器和 PowerShell 7。在仓库根目录执行下列命令，仅测试自己从已审阅源码构建的版本。

```powershell
$build = & python -I -B -X utf8 .\tools\build_release.py
if ($LASTEXITCODE -ne 0) { throw '打包失败' }
$build
.\tools\test_install.ps1 -ReleaseDir $build[0]
```

每次构建会在 `runtime/release` 下创建独立目录。测试只在构建目录中解压、安装和备份，核对两个 ZIP 的内容、校验值、重复安装和冲突处理。发布时只需上传两个 ZIP 和 `SHA256SUMS.txt`。
