using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Mechanical Design Skills")]
[assembly: AssemblyVersion("0.2.0.0")]
[assembly: AssemblyProduct("Mechanical Design Skills")]

public static class Installer
{
    private static readonly StringComparer Names = StringComparer.OrdinalIgnoreCase;

    // The executable carries the exact skills-only ZIP. Never copy adjacent files.
    private static Dictionary<string, byte[]> Payload(string name)
    {
        if (name != "ug" && name != "cad") throw new ArgumentException("未知技能。");
        var data = new Dictionary<string, byte[]>(Names);
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("skills.zip"))
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
        {
            foreach (var entry in zip.Entries)
            {
                if (!entry.FullName.StartsWith(name + "/", StringComparison.Ordinal)) continue;
                var parts = entry.FullName.Substring(name.Length + 1).Split('/');
                if (parts.Any(p => !Regex.IsMatch(p, @"^[A-Za-z0-9_][A-Za-z0-9_.-]*$") || p.EndsWith(".")))
                    throw new InvalidDataException("技能包内的路径无效。");
                using (var input = entry.Open())
                using (var bytes = new MemoryStream())
                {
                    input.CopyTo(bytes);
                    data.Add(String.Join(@"\", parts), bytes.ToArray());
                }
            }
        }
        if (!data.ContainsKey("SKILL.md") ||
            !Regex.IsMatch(Encoding.UTF8.GetString(data["SKILL.md"]), @"(?m)^name: " + name + @"\r?$"))
            throw new InvalidDataException("缺少技能入口或名称不匹配。");
        return data;
    }

    public static string Folder(string input)
    {
        if (String.IsNullOrWhiteSpace(input) || !Regex.IsMatch(input, @"^[A-Za-z]:[\\/]"))
            throw new IOException("请选择本地磁盘上的绝对路径。");
        var path = Path.GetFullPath(input).TrimEnd('\\');
        if (path.Length <= 3) throw new IOException("请选择具体的文件夹。");
        // Check each ancestor before traversing it, including existing junctions.
        var cursor = Path.GetPathRoot(path);
        foreach (var part in path.Substring(cursor.Length).Split('\\'))
        {
            if (part.Contains(":") || part.EndsWith(".") || part.EndsWith(" "))
                throw new IOException("目录名称无效。");
            cursor = Path.Combine(cursor, part);
            try
            {
                var attr = File.GetAttributes(cursor);
                if ((attr & FileAttributes.ReparsePoint) != 0 || (attr & FileAttributes.Directory) == 0)
                    throw new IOException("目录包含链接或同名文件，请选择实际目录。\n" + cursor);
            }
            catch (FileNotFoundException) {}
            catch (DirectoryNotFoundException) {}
        }
        return path;
    }

    private static void Verify(string folder, Dictionary<string, byte[]> data)
    {
        var dirs = new Stack<string>();
        dirs.Push(folder);
        int count = 0;
        while (dirs.Count > 0)
        {
            foreach (string file in Directory.EnumerateFileSystemEntries(dirs.Pop()))
            {
                string rel = file.Substring(folder.Length + 1);
                var attr = File.GetAttributes(file);
                if ((attr & FileAttributes.ReparsePoint) != 0) throw new IOException("遇到链接，已停止。\n" + file);
                if ((attr & FileAttributes.Directory) != 0)
                {
                    if (!data.Keys.Any(k => k.StartsWith(rel + @"\", StringComparison.OrdinalIgnoreCase)))
                        throw new IOException("发现额外的子目录，已保留原文件。\n" + file);
                    dirs.Push(file);
                    continue;
                }
                byte[] expected;
                if (!data.TryGetValue(rel, out expected) || new FileInfo(file).Length != expected.Length ||
                    !File.ReadAllBytes(file).SequenceEqual(expected))
                    throw new IOException("已有同名技能，但内容不同。请先核对并备份原目录。\n" + folder);
                count++;
            }
        }
        if (count != data.Count) throw new IOException("已有同名技能，文件不完整。请先核对原目录。\n" + folder);
    }

    private static void MoveAll(string from, string to, List<string> names)
    {
        var moved = new Stack<string>();
        try
        {
            foreach (var name in names)
            {
                Folder(from);
                Folder(to);
                Directory.Move(Path.Combine(from, name), Path.Combine(to, name));
                moved.Push(name);
            }
        }
        catch
        {
            foreach (var name in moved)
                Directory.Move(Path.Combine(to, name), Path.Combine(from, name));
            throw;
        }
    }

    public static string Install(string destination, string[] selected)
    {
        string root = Folder(destination);
        var pending = new List<string>();
        foreach (var name in selected.Distinct(Names))
        {
            var data = Payload(name);
            string target = Folder(Path.Combine(root, name));
            if (Directory.Exists(target)) Verify(target, data);
            else pending.Add(name);
        }
        if (pending.Count == 0) return "所选技能已安装，文件一致，无需重复安装。";
        Directory.CreateDirectory(root);
        var stage = Path.Combine(root, ".mds-" + Guid.NewGuid().ToString("N"));
        // Keep an interrupted write out of the final directories. No recursive deletion.
        foreach (var name in pending)
        {
            var dir = Path.Combine(stage, name);
            var data = Payload(name);
            foreach (var item in data)
            {
                string file = Path.Combine(dir, item.Key);
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write))
                    output.Write(item.Value, 0, item.Value.Length);
            }
            Verify(dir, data);
        }
        MoveAll(stage, root, pending);
        Directory.Delete(stage, false);
        return "已安装 " + String.Join("、", pending) + "。在 Codex 输入 $ 查找技能。";
    }

    public static string Backup(string destination, string[] selected, string backupParent)
    {
        string root = Folder(destination);
        string parent = Folder(backupParent);
        if (!Directory.Exists(parent) || !Names.Equals(Path.GetPathRoot(root), Path.GetPathRoot(parent)) ||
            (parent + @"\").StartsWith(root + @"\", StringComparison.OrdinalIgnoreCase))
            throw new IOException("请选择与技能目录同一磁盘、位于技能目录外的备份文件夹。");
        var names = selected.Distinct(Names).ToList();
        foreach (string name in names)
        {
            var data = Payload(name);
            var dir = Folder(Path.Combine(root, name));
            if (!Directory.Exists(dir)) throw new IOException("未找到 " + name + "，请只勾选已安装的技能。");
            Verify(dir, data);
        }
        string saved = Path.Combine(parent, "Mechanical-Design-Backup-" + Guid.NewGuid().ToString("N").Substring(0, 10));
        Directory.CreateDirectory(saved);
        MoveAll(root, saved, names);
        return saved;
    }
}

public sealed class SetupWindow : Form
{
    readonly Color ink = Color.FromArgb(24, 43, 52);
    readonly Color muted = Color.FromArgb(69, 92, 103);
    readonly Color accent = Color.FromArgb(0, 103, 93);
    readonly CheckBox ug = new CheckBox(), cad = new CheckBox();
    readonly TextBox location = new TextBox();
    readonly ComboBox scope = new ComboBox();
    readonly Label hint = new Label(), status = new Label();
    readonly Button browse = new Button(), install = new Button(), backup = new Button();
    readonly string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
    const string Title = "机械设计技能";
    const string VersionText = "v0.2.0";

    Font Face(float px, bool bold = false)
    {
        return new Font("Microsoft YaHei UI", px, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel);
    }

    T Place<T>(T c, string text, int x, int y, int width, int height) where T : Control
    {
        c.Text = text;
        c.SetBounds(x, y, width, height);
        Controls.Add(c);
        return c;
    }

    Label Caption(string text, int x, int y, int w, int h, int size, Color color, bool bold)
    {
        var label = Place(new Label(), text, x, y, w, h);
        label.ForeColor = color;
        label.Font = Face(size, bold);
        return label;
    }

    void Style(Button button, bool primary = false)
    {
        button.FlatStyle = FlatStyle.Flat;
        button.Cursor = Cursors.Hand;
        button.FlatAppearance.BorderColor = primary ? accent : Color.FromArgb(184, 202, 202);
        button.BackColor = primary ? accent : Color.White;
        button.ForeColor = primary ? Color.White : ink;
    }

    public SetupWindow()
    {
        Text = Title + "   ·   Mechanical Design Skills";
        BackColor = Color.White;
        ForeColor = ink;
        Font = Face(15);
        ClientSize = new Size(650, 486);
        AutoScaleMode = AutoScaleMode.None;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        StartPosition = FormStartPosition.CenterScreen;
        MaximizeBox = false;
        ShowIcon = false;
        Place(new Panel(), "", 0, 0, 650, 6).BackColor = accent;
        Caption("为 Codex 添加机械设计技能", 30, 23, 520, 38, 25, ink, true);
        Caption(VersionText, 556, 31, 75, 25, 15, accent, true);
        Caption("离线安装，只复制技能文件。可单独安装，已有的不同版本会保留。", 32, 68, 590, 26, 14, muted, false);
        Caption("选择技能", 30, 110, 210, 26, 16, ink, true);
        Place(ug, "UG 建模   $ug", 34, 142, 195, 29).Checked = true;
        Place(cad, "CAD 出图   $cad", 327, 142, 210, 29).Checked = true;
        Caption("结构讨论、NX 零件与装配", 54, 174, 250, 24, 14, muted, false);
        Caption("STEP 投影、工程图与 DWG 核验", 346, 174, 280, 24, 14, muted, false);
        Caption("安装位置", 30, 218, 110, 29, 16, ink, true);
        scope.DropDownStyle = ComboBoxStyle.DropDownList;
        scope.Items.AddRange(new object[]{"当前用户（推荐）", "仅此项目", "自定义技能目录"});
        Place(scope, "", 154, 216, 231, 32);
        Place(location, "", 34, 261, 476, 30);
        Style(Place(browse, "选择目录…", 520, 258, 98, 34));
        Place(hint, "", 32, 304, 590, 44).ForeColor = muted;
        hint.Font = Face(14);
        Place(status, "", 32, 359, 590, 46).ForeColor = accent;
        status.Font = Face(14);
        var check = Place(new Button(), "检查环境", 33, 419, 112, 42);
        Style(check);
        Style(Place(backup, "停用并备份…", 157, 419, 142, 42));
        Style(Place(install, "安装所选技能", 450, 419, 168, 42), true);
        install.Font = Face(16, true);
        install.Click += (sender, e) => Execute(false);
        backup.Click += (sender, e) => Execute(true);
        check.Click += delegate {
            try { MessageBox.Show(this, Detect(), "本机环境检查"); }
            catch (Exception e) { MessageBox.Show(this, e.Message, "环境检查未完成"); }
        };
        scope.SelectedIndexChanged += (sender, e) => RefreshScope();
        location.TextChanged += (sender, e) => RefreshActions();
        ug.CheckedChanged += (sender,e) => RefreshActions();
        cad.CheckedChanged += (sender,e) => RefreshActions();
        browse.Click += delegate {
            var dir = Pick(scope.SelectedIndex == 1 ? "选择现有项目的根目录" : "选择实际的技能父目录");
            if (dir != null) location.Text = dir;
        };
        scope.SelectedIndex = 0;
    }

    string Pick(string title)
    {
        using (var dialog = new FolderBrowserDialog { Description = title })
            return dialog.ShowDialog(this) == DialogResult.OK ? dialog.SelectedPath : null;
    }

    void RefreshScope()
    {
        location.ReadOnly = scope.SelectedIndex == 0;
        browse.Enabled = !location.ReadOnly;
        location.Text = location.ReadOnly ? Path.Combine(home, ".agents", "skills") : "";
        hint.Text = new [] {
            "适用于当前用户的项目。已有统一的技能目录时，请选择“自定义技能目录”。",
            @"选择项目根目录，程序会在其中创建 .agents\skills 文件夹。",
            "选择 Codex 已识别的技能父目录。程序会直接放入 ug、cad 文件夹。"
        }[scope.SelectedIndex];
        RefreshActions();
    }

    void RefreshActions()
    {
        install.Enabled = backup.Enabled = (ug.Checked || cad.Checked) && !String.IsNullOrWhiteSpace(location.Text);
        status.Text = "安装后在 Codex 输入 $，查找 UG建模 或 CAD出图。";
    }

    void Execute(bool disable)
    {
        try
        {
            var selected = new List<string>();
            if (ug.Checked) selected.Add("ug");
            if (cad.Checked) selected.Add("cad");
            var dir = Installer.Folder(location.Text.Trim());
            if (scope.SelectedIndex != 0 && !Directory.Exists(dir))
                throw new IOException("请先选择已存在的文件夹。");
            if (scope.SelectedIndex == 1) dir = Path.Combine(dir, ".agents", "skills");
            if (disable)
            {
                var parent = Pick("选择同一磁盘上、技能搜索目录之外的备份位置");
                if (parent == null) return;
                var prompt = "将 " + String.Join("、", selected) + " 从\n" + dir + "\n移到以下目录的新备份文件夹中？\n" + parent;
                if (MessageBox.Show(this, prompt, Title, MessageBoxButtons.YesNo,
                                    MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
                var saved = Installer.Backup(dir, selected.ToArray(), parent);
                status.Text = "所选技能已移出，原文件保存在备份目录。";
                MessageBox.Show(this, "已备份到\n" + saved, Title);
                return;
            }
            status.Text = Installer.Install(dir, selected.ToArray());
            MessageBox.Show(this, status.Text + "\n\n" + dir, Title);
        }
        catch (Exception e)
        {
            status.Text = "操作未完成。请核对目录和已有技能，再重试。";
            MessageBox.Show(this, e.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    static bool InPath(string exe)
    {
        return (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';').Any(
            dir => Regex.IsMatch(dir.Trim().Trim('"'), @"^[A-Za-z]:[\\/]") &&
                   File.Exists(Path.Combine(dir.Trim().Trim('"'), exe)));
    }

    public static string Detect()
    {
        string nx = Environment.GetEnvironmentVariable("UGII_BASE_DIR");
        bool journal = (!String.IsNullOrEmpty(nx) && File.Exists(Path.Combine(nx, @"NXBIN\run_journal.exe")))
                       || InPath("run_journal.exe");
        bool acad = InPath("accoreconsole.exe");
        using (var key = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Autodesk\AutoCAD\R25.0"))
        {
            if (key != null)
                foreach (var name in key.GetSubKeyNames())
                    using (var sub = key.OpenSubKey(name))
                    {
                        string dir = sub == null ? null : sub.GetValue("AcadLocation") as string;
                        if (dir != null && File.Exists(Path.Combine(dir, "accoreconsole.exe"))) acad = true;
                    }
        }
        return "仅讨论结构、规划出图时，Codex 识别技能即可。\n\n" +
               "Python 入口      " + (InPath("python.exe") ? "找到" : "未找到") +
               "\nNX Journal       " + (journal ? "找到" : "未找到") +
               "\nAutoCAD Core  " + (acad ? "找到" : "未找到") +
               "\n\n只检查常见位置，不启动软件。依赖包和许可证请按仓库的环境说明核对。";
    }

    [STAThread]
    public static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new SetupWindow());
    }
}
