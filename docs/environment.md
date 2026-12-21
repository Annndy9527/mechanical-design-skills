# 运行环境与排错

[返回安装步骤](installation.md) · [项目首页](../README.md)

两个技能可以按需安装。以下是 Windows 下脚本针对的工作环境。技能包不附带商业软件、商业软件许可、字体或 Python 运行环境。Windows 安装器的“检查环境”只查常见程序入口。请按实际任务选择下表中需要的环境。

| 操作 | 最少需要 |
| --- | --- |
| 结构讨论、读图要点和制图规划 | Codex 识别相应技能 |
| 创建和重开原生 PRT、运行装配示例 | PowerShell、Siemens NX 和 NX Open Python journal 执行环境 |
| 运行 CAD 测试、读取 STEP、生成 DXF 校样 | CAD Python 环境 |
| 检查或修订已有 DWG | 主 Python 环境、CAD Python 环境和 AutoCAD Core Console |
| 从单件 STEP 制作 DWG 并复打 PDF | 两组 Python 依赖、AutoCAD 和打印配置 |
| 从 PRT 制作 DWG 并复打 PDF | 上一行的环境，另需 NX、STEP 和 DWG 转换功能 |

## Python 环境

`$py` 负责流程调度、原生程序和 PDF 检查。`$cadPy` 负责几何与 DXF。两者可以指向同一解释器。主程序使用 Python 3.11 及以上版本的 `hashlib.file_digest`。以下命令以 64 位 Python 3.12 为例。

| 环境 | 依赖包 | 脚本导入名称 |
| --- | --- | --- |
| 主 Python | `psutil`、`pywin32`、`PyMuPDF` | `psutil`、`win32api`、`fitz` |
| CAD Python | `build123d` 及其匹配的 Open CASCADE 绑定、`ezdxf`、`shapely`、`numpy` | `build123d`、`OCP`、`ezdxf`、`shapely`、`numpy` |

### 已有可用环境

以下命令只选择解释器。若几何库在另一个环境中，将 `$cadPy` 设为该环境的 `python.exe` 绝对路径。不要把本地路径写回技能源码。

```powershell
$py = (Get-Command -Name python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$cadPy = $py
```

### 可选的新环境

以下命令仅用于需要 CAD 脚本依赖的全新 Python 环境。请先在设计项目根目录打开 PowerShell。它会在**目标项目**的 `runtime` 下新建虚拟环境，通过 pip 下载并安装依赖。请先确认软件源、磁盘空间和网络权限。已有可用环境时跳过此节。

```powershell
$project = (Get-Location).ProviderPath
$venv = Join-Path $project 'runtime\mechanical-python'
if (Test-Path -LiteralPath $venv) { throw '目标已存在，请核对已有环境' }
python -m venv $venv
if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败' }
$py = Join-Path $venv 'Scripts\python.exe'
$cadPy = $py
& $py -m pip install psutil pywin32 PyMuPDF build123d ezdxf shapely numpy
if ($LASTEXITCODE -ne 0) { throw '依赖安装失败' }
& $py -m pip check
if ($LASTEXITCODE -ne 0) { throw '发现依赖冲突' }
```

### 验证解释器

```powershell
& $py -B -X utf8 -c "import sys, hashlib, fitz, psutil, win32api; assert sys.version_info >= (3,11) and hasattr(hashlib, 'file_digest'); print('Main Python OK')"
if ($LASTEXITCODE -ne 0) { throw '主 Python 环境不完整' }
& $cadPy -B -X utf8 -c "import build123d, OCP, ezdxf, shapely, numpy; from OCP.STEPControl import STEPControl_Reader; print('CAD Python OK')"
if ($LASTEXITCODE -ne 0) { throw 'CAD Python 环境不完整' }
```

仅运行几何测试时可以只做第二项。随后运行[安装说明](installation.md)中的 CAD 测试，验证投影和标注相关接口。新装环境的包版本取决于 Python 版本和安装源，应以实际测试为准。

## Siemens NX

PRT 读取与投影脚本面向 **NX 2412**。NX Open 模块由 NX 自带的 `run_journal.exe` 加载。以普通 Python 直接运行 NX 示例会缺少 `NXOpen`。

```powershell
if (-not $env:UGII_BASE_DIR) { throw '请先确认 NX 安装根目录' }
$nxRoot = $env:UGII_BASE_DIR
Test-Path -LiteralPath (Join-Path $nxRoot 'NXBIN\run_journal.exe')
Test-Path -LiteralPath (Join-Path $nxRoot 'TRANSLATORS\step242\ugstep242.def')
Test-Path -LiteralPath (Join-Path $nxRoot 'DXFDWG\dxfdwg.def')
```

第一项对应 journal 执行器，后两项分别用于 AP242 和图页导出。文件存在只说明路径可用，还需确认相应软件许可。仅使用 `$ug` 时，[启动器](../skills/ug/scripts/run-journal.ps1)也可传 `-NxRoot`，或从命令搜索路径查找执行器。`$cad` 的 NX 转换脚本还会通过 `UGII_BASE_DIR` 定位转换配置。

## AutoCAD 和打印

[原生程序入口](../skills/cad/scripts/native.py)默认查找 AutoCAD 2025 的 R25.0 注册表项。单独调用该脚本时可用 `--exe` 指定 `accoreconsole.exe`。`draft.py` 会调用默认发现流程。

单件校样采用第一角投影、A2 横向图纸和模型空间纸面毫米。原生打印流程使用中文纸张名称、`DWG To PDF.pc3` 与 `monochrome.ctb`。字体样式使用宋体和 Times New Roman。其他语言、打印设备和布局需先核对纸张名称、字体替换、图框尺度和打印结果。

## 只从 STEP 生成 DXF

已有毫米制、单实体 STEP 且只需要校样时，可直接调用投影脚本。沿用[准备运行示例](installation.md#准备运行示例)中的 `$project`、`$target` 和上面的 `$cadPy`。示例在项目工作区新建目录，图名和图号可按实际零件调整。

```powershell
$tools = Join-Path $target 'cad\scripts'
$step = (Get-Item -LiteralPath (Read-Host '输入单件 STEP 的绝对路径')).FullName
$job = Join-Path $project ('runtime\projection-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $job -ErrorAction Stop | Out-Null
& $cadPy -B -X utf8 "$tools\project.py" $step "$job\review.dxf" --title '双孔板投影' --number 'DEMO-01' --hidden
if ($LASTEXITCODE -ne 0) { throw 'STEP 投影未通过' }
& $cadPy -B -X utf8 "$tools\dxf_ops.py" "$job\review.dxf" "$job\check.json" --sheet "$job\review.json"
if ($LASTEXITCODE -ne 0) { throw 'DXF 核查未通过' }
```

查看 `review.dxf` 中的三视图，核对 `review.json` 的投影方向和比例。`check.json` 记录校核结果。此路径不生成 DWG 或打印 PDF。

## 遇到问题时

| 现象 | 先检查什么 |
| --- | --- |
| 找不到技能 | 安装范围、当前项目根目录、技能文件夹层级、重复安装及 `SKILL.md` 中的名称 |
| `No module named OCP` 或 `fitz` | 用实际运行脚本的解释器执行上面的导入检查。前者随匹配的几何绑定安装，后者由 PyMuPDF 提供 |
| NX 图页过期或引用缺失 | 在工作副本中补齐装配引用、更新图页，确认同版模型后重新导出 |
| `A batch instance is in use` | 等待已有批处理结束。不要终止他人的 NX 或 AutoCAD 进程 |
| 输出目录已存在 | 换用新的运行目录，保留上次运行记录以便排查 |
| 视图、字体或打印核验失败 | 先看首个失败步骤，核对单位、标准视向、纸张和字体。不要为通过检查而放宽阈值 |

原生任务还有输入总量、运行空间、内存和时间限制，详见[运行流程](../skills/cad/references/workflow.md)。排错时只分享必要的错误类别和脱敏结果。
