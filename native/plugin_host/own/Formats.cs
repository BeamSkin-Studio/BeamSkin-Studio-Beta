// Plugins for file formats: what they can open and save, and doing it.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.Json.Nodes;
using System.Threading;
using System.Windows.Forms;
using PaintDotNet;
using PaintDotNet.AppModel;
using PaintDotNet.IndirectUI;
using PaintDotNet.PropertySystem;

public static unsafe partial class PluginHost
{
    static readonly Dictionary<Type, FileType[]> _formats = new();
    static readonly Dictionary<string, SaveConfigToken> _wishes = new();

    static bool IsFactory(Type t) => !t.IsAbstract && (typeof(IFileTypeFactory).IsAssignableFrom(t) || typeof(IFileTypeFactory2).IsAssignableFrom(t) || typeof(PaintDotNet.FileTypes.IFileTypeFactory).IsAssignableFrom(t)) && t.GetConstructor(Type.EmptyTypes) != null;

    static FileType[] Of(Type factory)
    {
        if (_formats.TryGetValue(factory, out var known)) return known;
        var made = Activator.CreateInstance(factory);
        if (made is PaintDotNet.FileTypes.IFileTypeFactory newest) return _formats[factory] = (newest.CreateFileTypes(new Offered()) ?? Array.Empty<PaintDotNet.FileTypes.IFileType>()).Where(t => t != null).Select(PaintDotNet.FileTypes.Bridge.Of).ToArray();
        return _formats[factory] = (made is IFileTypeFactory2 newer ? newer.GetFileTypeInstances(new Offered()) : ((IFileTypeFactory)made).GetFileTypeInstances()) ?? Array.Empty<FileType>();
    }

    static IEnumerable<(Type, int, FileType)> Formats(string file)
    {
        if (Theirs(file)) yield break;
        Type[] types;
        try { types = Load(file).GetTypes(); } catch (System.Reflection.ReflectionTypeLoadException e) { types = e.Types.Where(t => t != null).ToArray(); }
        // (some tell twice, for an older and a newer Paint.NET)
        var seen = new HashSet<string>();
        foreach (var type in types.Where(IsFactory).OrderByDescending(typeof(PaintDotNet.FileTypes.IFileTypeFactory).IsAssignableFrom).ThenByDescending(typeof(IFileTypeFactory2).IsAssignableFrom))
        {
            var all = Of(type);
            for (int i = 0; i < all.Length; i++) if (all[i] != null && seen.Add(all[i].Name + "|" + string.Join("|", all[i].Extensions))) yield return (type, i, all[i]);
        }
    }

    static JsonArray Endings(IReadOnlyList<string> of) => new((of ?? Array.Empty<string>()).Select(e => (e.StartsWith('.') ? e : "." + e).ToLowerInvariant()).Distinct().Select(e => (JsonNode)e).ToArray());

    static JsonObject About(Type type, int index, FileType format)
    {
        var about = new JsonObject
        {
            ["type"] = type.FullName, ["index"] = index, ["name"] = format.Name ?? type.Name, ["load"] = Endings(format.Options.LoadExtensions), ["save"] = Endings(format.Options.SaveExtensions),
            ["layers"] = format.SupportsLayers,
        };
        Try("settings", () => about["asks"] = format is PropertyBasedFileType with ? with.CreateSavePropertyCollection().Any() : format.SupportsSaving && format.SupportsConfiguration);
        Try("author", () =>
        {
            var support = format as IPluginSupportInfo ?? (format as IPluginSupportInfoProvider)?.GetPluginSupportInfo() ?? Activator.CreateInstance(type) as IPluginSupportInfo
                ?? type.Assembly.GetCustomAttributes(typeof(PluginSupportInfoAttribute), false).FirstOrDefault() as IPluginSupportInfo;
            about["author"] = support?.Author ?? ""; about["version"] = (support?.Version ?? type.Assembly.GetName().Version)?.ToString() ?? "";
        });
        return about;
    }

    static FileType Format(JsonNode asked) => Of(Load((string)asked["file"]).GetType((string)asked["type"], true))[(int)asked["index"]];

    // ------------------------------------------------------------------------------- opening
    sealed class Opening : IJob
    {
        readonly JsonNode _asked;
        public Opening(JsonNode asked) => _asked = asked;
        public void Run() => InBack(this, _asked, () =>
        {
            var folder = (string)_asked["folder"];
            var layers = new JsonArray();
            using var from = File.OpenRead((string)_asked["path"]);
            using var picture = Format(_asked).Load(from) ?? throw new InvalidDataException("The plugin read nothing");
            if (picture.Layers.Count == 0) throw new InvalidDataException("There is no picture in the file");
            foreach (var layer in picture.Layers)
            {
                var file = Path.Combine(folder, $"layer{layers.Count}.raw");
                using (var to = File.Create(file))
                    for (int y = 0; y < picture.Height; y++) to.Write(new ReadOnlySpan<byte>(layer.Pixels.GetRowPointer(y), 4 * picture.Width));
                layers.Add(new JsonObject { ["name"] = layer.Name ?? "", ["file"] = file, ["opacity"] = (int)layer.Opacity, ["visible"] = layer.Visible, ["mode"] = layer.BlendMode.ToString(), ["background"] = layer.IsBackground });
                Say(new JsonObject { ["part"] = 100.0 * layers.Count / picture.Layers.Count });
            }
            double inch = picture.DpuUnit == MeasurementUnit.Centimeter ? Document.CmPerInch : picture.DpuUnit == MeasurementUnit.Pixel ? 0 : 1;
            Say(new JsonObject { ["picture"] = new JsonObject { ["width"] = picture.Width, ["height"] = picture.Height, ["dpi"] = Number(picture.DpuX * inch), ["layers"] = layers } });
        });
        public void Set(JsonObject values) { }
        public void Help() { }
        public void Finish(bool really) { }
        public void Trouble(Exception e) { }
        public void End(Exception problem, bool really = false) => Over(this, problem, really);
    }

    static void InBack(IJob job, JsonNode asked, Action what)
    {
        var watch = Watch(asked);
        new Thread(() =>
        {
            Exception problem = null;
            bool made = false;
            try { what(); made = true; }
            catch (Exception e) { if (!Left(e)) problem = Inner(e); }
            _here.BeginInvoke(() => { watch.Dispose(); job.End(problem, made); });
        }, 1 << 24) { IsBackground = true, Name = "file" }.Start();
    }

    // Somebody pressed Cancel in a window of the plugin: most of them say it this way.
    static bool Left(Exception e)
    {
        for (; e != null; e = e.InnerException) if (e is OperationCanceledException) return true;
        return false;
    }

    static void Over(IJob job, Exception problem, bool really)
    {
        if (_job != job) return;
        _job = null;
        Say(problem != null ? Problem(problem) : new JsonObject { ["done"] = really });
    }

    // ------------------------------------------------------------------------------- saving
    sealed class Saving : IJob
    {
        readonly JsonNode _asked;
        readonly FileType _format;
        readonly string _key;
        PropertyCollection _props;
        readonly Dictionary<string, (string, bool)> _told = new();
        Form _window;
        bool _over;
        public Saving(JsonNode asked) { _asked = asked; _format = Format(asked); _key = (string)asked["file"] + "|" + (string)asked["type"] + "|" + (int)asked["index"]; }

        public void Run()
        {
            Behind(_asked);
            bool ask = (bool)_asked["ask"];
            if (_format is PropertyBasedFileType with)
            {
                _props = with.CreateSavePropertyCollection();
                if (_asked["values"] is JsonObject kept) foreach (var (name, value) in kept) Put(_props, name, value);
                if (!ask || !_props.Any()) { Finish(true); return; }
                var controls = Controls(new[] { with.CreateSaveConfigUI(_props) }, _props);
                foreach (var property in _props) _told[property.Name] = Job.Said(property);
                Say(new JsonObject { ["controls"] = new JsonObject { ["title"] = _format.Name, ["items"] = controls, ["help"] = "", ["asks_help"] = false } });
                return;
            }
            _wishes.TryGetValue(_key, out var token);
            token ??= _format.CreateDefaultSaveConfigToken();
            if (ask && _format.SupportsConfiguration && _format.CreateSaveConfigWidget() is { } widget && widget is not NoSaveConfigWidget)
            {
                if (!Ask(widget, ref token)) { Over(this, null, false); return; }
                _wishes[_key] = (SaveConfigToken)token.Clone();
            }
            Write(token);
        }

        // Its own controls, in a window with OK and Cancel.
        bool Ask(SaveConfigWidget widget, ref SaveConfigToken token)
        {
            using var window = new Form { Text = _format.Name, FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false, ShowInTaskbar = false, AutoScaleMode = AutoScaleMode.Dpi, StartPosition = FormStartPosition.CenterScreen, Font = SystemFonts.MessageBoxFont };
            widget.Token = token;
            widget.Location = new Point(12, 12);
            if (widget.Width < 180) widget.Width = 180;
            var ok = new Button { Text = "OK", DialogResult = DialogResult.OK, AutoSize = true };
            var no = new Button { Text = "Cancel", DialogResult = DialogResult.Cancel, AutoSize = true };
            window.Controls.AddRange(new Control[] { widget, ok, no });
            void Lay()
            {
                int wide = Math.Max(widget.Width, ok.Width + no.Width + 8), high = Math.Max(widget.Height, widget.PreferredSize.Height);
                window.ClientSize = new Size(wide + 24, high + ok.Height + 36);
                no.Location = new Point(window.ClientSize.Width - no.Width - 12, window.ClientSize.Height - no.Height - 12);
                ok.Location = new Point(no.Left - ok.Width - 8, no.Top);
            }
            window.AcceptButton = ok; window.CancelButton = no;
            window.Load += (_, _) => Lay();
            widget.SizeChanged += (_, _) => Lay();
            _window = window;
            Job.Place(window, _asked);
            bool really = window.ShowDialog() == DialogResult.OK;
            _window = null;
            if (really) token = widget.Last() ?? token;
            return really;
        }

        public void Set(JsonObject values)
        {
            if (_props == null || _over) return;
            if (Job.Changed(_props, _told, values) is { Count: > 0 } state) Say(new JsonObject { ["state"] = state });
        }
        public void Help() { }
        public void Finish(bool really)
        {
            if (_window != null) { _window.DialogResult = really ? DialogResult.OK : DialogResult.Cancel; _window.Close(); return; }
            if (_over) return;
            _over = true;
            if (!really) { Over(this, null, false); return; }
            Write(new PropertyBasedSaveConfigToken(_props));
        }

        void Write(SaveConfigToken token) => InBack(this, _asked, () =>
        {
            int width = (int)_asked["width"], height = (int)_asked["height"];
            var open = new List<Shared>();
            try
            {
                using var picture = new Document(width, height);
                if (_asked["dpi"] is { } dpi) { picture.DpuUnit = MeasurementUnit.Inch; picture.DpuX = picture.DpuY = (double)dpi; }
                foreach (var one in _asked["layers"].AsArray())
                {
                    var from = new Shared((string)one["file"], false);
                    open.Add(from);
                    var surface = new Surface(width, height, width * 4, new MemoryBlock(from.First, 4L * width * height));
                    picture.Layers.Add(new BitmapLayer(surface, true)
                    {
                        Name = (string)one["name"] ?? "", Opacity = (byte)(int)one["opacity"], Visible = (bool)one["visible"], IsBackground = (bool?)one["background"] ?? false,
                        BlendMode = Enum.TryParse<LayerBlendMode>((string)one["mode"], out var mode) ? mode : LayerBlendMode.Normal,
                    });
                }
                var last = DateTime.MinValue;
                using var to = new FileStream((string)_asked["path"], FileMode.Create, FileAccess.ReadWrite);
                _format.Save(picture, to, token, null, (_, e) =>
                {
                    if ((DateTime.UtcNow - last).TotalMilliseconds < 100) return;
                    last = DateTime.UtcNow;
                    Say(new JsonObject { ["part"] = Number(e.Percent) });
                });
            }
            finally { foreach (var one in open) one.Dispose(); }
        });

        public void Trouble(Exception e) { if (_window != null && (Lacks(e) || e is FileNotFoundException)) { _window.DialogResult = DialogResult.Cancel; } }
        public void End(Exception problem, bool really = false) => Over(this, problem, really);
    }
}
