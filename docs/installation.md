# 安装和第一次运行

[返回项目首页](../README.md) · [准备环境与排错](environment.md)

下面以 Windows 上的 PowerShell 7 为例。只做结构讨论时，完成前两步就可以使用 `$ug`。运行软件、转换图纸或检验文件时，再按所选功能准备依赖。

## 1. 取得技能目录

使用有权访问仓库的 GitHub 账号，在 **Code** 菜单下载并解压 ZIP，或用已登录的 Git 客户端取得源码。把源码放在独立目录，在包含 `README.md` 和 `skills` 的仓库根目录打开 PowerShell。请勿把访问令牌写入命令、仓库地址或脚本。

| 需要的功能 | 要复制的完整目录 | 安装后应存在的文件 |
| --- | --- | --- |
| NX 建模与装配 | [skills/ug](../skills/ug/SKILL.md) | `.agents/skills/ug/SKILL.md` |
| 工程制图与审图 | [skills/cad](../skills/cad/SKILL.md) | `.agents/skills/cad/SKILL.md` |

## 2. 安装到目标项目

推荐在一个单独的机械设计项目中试用。Codex 可从项目的 `.agents/skills` 发现技能，具体目录规则见 [OpenAI 技能文档](https://learn.chatgpt.com/docs/build-skills)。若已有统一管理的同名技能，请沿用已有位置，避免重复安装。

可直接复制上表选中的完整文件夹，也可以执行下面的命令。运行前把 `$names` 改为 `@('ug')`、`@('cad')` 或保留两项。输入的项目目录必须已经存在。脚本先检查所有目标，遇到同名目录就停止。

```powershell
$ErrorActionPreference = 'Stop'
$repo = (Get-Location).ProviderPath
$names = @('ug', 'cad')
$project = (Get-Item -LiteralPath (Read-Host '输入目标项目根目录的绝对路径') -Force).FullName
if (-not (Test-Path -LiteralPath $project -PathType Container) -or $project -eq $repo) {
    throw '请选择与技能源码分开的项目目录'
}
$target = Join-Path $project '.agents\skills'
foreach ($folder in @((Join-Path $project '.agents'), $target)) {
    if (Test-Path -LiteralPath $folder) {
        $item = Get-Item -LiteralPath $folder -Force
        if (-not $item.PSIsContainer -or $item.LinkType) { throw '请先核对技能目录及链接指向' }
    }
}
foreach ($name in $names) {
    $source = Join-Path $repo "skills\$name"
    if (-not (Test-Path -LiteralPath "$source\SKILL.md" -PathType Leaf)) { throw "缺少 $name 源文件" }
    if (Test-Path -LiteralPath (Join-Path $target $name)) { throw "$name 已存在，请先比对版本" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
foreach ($name in $names) {
    Copy-Item -LiteralPath (Join-Path $repo "skills\$name") -Destination $target -Recurse
    Get-Item -LiteralPath (Join-Path $target "$name\SKILL.md")
}
```

用 Codex 打开目标项目，在输入框中键入 `$`，查找 **UG建模** 或 **CAD出图**。没有出现时，核对是否多套了一层 `skills` 目录，再重新启动 Codex。可先试一句只读指令。

> 使用 $ug 说明双孔板示例中哪些参数驱动孔位，暂不运行任何程序。

只装了 `cad` 时，可以尝试以下指令。

> 使用 $cad 解释 STEP 单件校样和完整装配图的区别，暂不生成文件。

## 3. 选择一次验证

下面的命令在同一个 PowerShell 会话里执行，沿用上一步的 `$project` 和 `$target`。若手动安装或重新打开了终端，先在**目标项目根目录**执行以下两行。已有统一技能目录时，把 `$target` 设为实际包含 `ug` 或 `cad` 的父目录。

```powershell
$project = (Get-Location).ProviderPath
$target = Join-Path $project '.agents\skills'
```

### 只检查 CAD 脚本

先按[环境说明](environment.md)设好 `$cadPy`。本组测试在内存中运行，不启动原生软件。

```powershell
& $cadPy -B -X utf8 "$target\cad\scripts\test_drafting.py" -v
if ($LASTEXITCODE -ne 0) { throw 'CAD 测试失败' }
```

预期会看到 `Ran 10 tests` 和 `OK`。检查内容包括尺寸倍率、剖面孔洞、文字修订范围、图层锁定、多重引线及明细栏覆盖。

### 运行 NX 示例

需要能执行 NX Open Python journal 的本地 NX 环境。安装目录发现方式见[环境说明](environment.md)。示例会在项目的 `runtime` 下创建新目录，目录名由本次运行生成。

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

单件输入必须只有一个实体。自动创建 NX 三视图还要求毫米单位、无已有图页、标准视向正确。已有图页、装配图和已有 DWG 的处理步骤见[本机流程](../skills/cad/references/workflow.md)。

| 验收项 | 查看内容 |
| --- | --- |
| `cad/drawing.dwg` | 三视图方向、可编辑尺寸、孔位和图层 |
| `cad/plot.pdf` | 纸张、比例、线宽、字体和文字遮挡 |
| `dxf-check.json`、`pdf-check.json` | 图元、实测尺寸、复打差异及布局提示 |
| `proof.json` | 自动检查状态。即使为 `automatic_checks_passed_visual_review_required`，仍需人工看图 |

## 4. 更新和停用

更新前先比较新旧目录，保留本地修改和可回退的旧版。将旧版移到技能搜索路径之外，再安装新版并重复相应检查。停用时，只移出本次安装的技能目录。保留项目中的模型、图纸和运行记录，按项目的访问权限管理它们。
