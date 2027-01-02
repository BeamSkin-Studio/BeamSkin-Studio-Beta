// Runs effects for BeamSkin Studio's Live Skin Maker. addon_host.exe loads this library into the .NET runtime that comes with the
// Skin Maker. It talks in lines of JSON over its input and output:
//   {"do":"list","files":[...]}                       -> {"file":..,"effects":[..]} or {"file":..,"error":..} for each, {"listed":n}
//   {"do":"run","file","type","source","result",...}  -> {"controls":{..}} or {"open":title}, {"made":n,..} ..., then {"done":true|false} or {"error":..}
//   {"do":"open","file","type","index","path","folder"}   -> {"picture":{"width","height","layers":[{"name","file",..}]}}, {"done":true}: a picture opened by a format plugin
//   {"do":"save","file","type","index","path","layers",..} -> the same as for "run", and the picture is saved by a format plugin
//   {"do":"set","values":{..}}, {"do":"help"}, {"do":"finish","ok":true}   while {"controls":..} are shown; {"state":{..}} is what a rule has changed
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Loader;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading;
using System.Windows.Forms;
using PaintDotNet;
using PaintDotNet.AppModel;
using PaintDotNet.Effects;
using PaintDotNet.Effects.Gpu;
using PaintDotNet.Imaging;
using PaintDotNet.IndirectUI;
using PaintDotNet.PropertySystem;
using PaintDotNet.Rendering;
using PaintDotNet.Threading;

public static unsafe partial class PluginHost
{
    static TextWriter _out;
    static Control _here;
    static IJob _job;
    interface IJob { void Run(); void Set(JsonObject values); void Help(); void Finish(bool really); void Trouble(Exception e); void End(Exception problem, bool really = false); }
    static readonly Assembly _own = typeof(PluginHost).Assembly;
    static readonly Dictionary<string, EffectConfigToken> _tokens = new();
    static readonly Dictionary<string, Assembly> _loaded = new(StringComparer.OrdinalIgnoreCase);
    static readonly Dictionary<string, Place> _places = new(StringComparer.OrdinalIgnoreCase);

    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);

    public static int Run(IntPtr folder)
    {
        _out = TextWriter.Synchronized(new StreamWriter(Console.OpenStandardOutput(), new System.Text.UTF8Encoding(false)) { AutoFlush = true });
        Console.SetOut(TextWriter.Null);                // (a plugin that prints something does not disturb)
        Offered.Folder = Marshal.PtrToStringUni(folder);
        if (PaintDotNet.Direct2D1.Own.On) { AppDomain.CurrentDomain.AssemblyLoad += (_, now) => WithCompiler(now.LoadedAssembly); foreach (var one in AppDomain.CurrentDomain.GetAssemblies()) WithCompiler(one); }
        var thread = new Thread(Main) { Name = "UI" };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        return 0;
    }

    // Shaders that come as text: Wine's compiler does not know all that Microsoft's does, and that one is a part of .NET.
    static void WithCompiler(Assembly of)
    {
        if (of.IsDynamic || of.GetName().Name?.StartsWith("ComputeSharp.D2D1") != true) return;
        try { NativeLibrary.SetDllImportResolver(of, (name, _, _) => name.StartsWith("d3dcompiler_47", StringComparison.OrdinalIgnoreCase) && NativeLibrary.TryLoad(Path.Combine(Path.GetDirectoryName(typeof(object).Assembly.Location), "D3DCompiler_47_cor3.dll"), out var found) ? found : 0); }
        catch (InvalidOperationException) { }
    }

    static void Say(JsonObject what) => _out.WriteLine(what.ToJsonString());

    static Exception Inner(Exception e)
    {
        while (e.InnerException != null && (e is TargetInvocationException || e is AggregateException || e is TypeInitializationException)) e = e.InnerException;
        return e;
    }

    // Is it about something of Paint.NET that is not here?
    static bool Lacks(Exception e) => e is MissingMemberException || e is TypeLoadException t and not (DllNotFoundException or EntryPointNotFoundException) && !t.TypeName.StartsWith("System.");

    static JsonObject Problem(Exception e)
    {
        e = Inner(e);
        Console.Error.WriteLine(e);
        if (e is FileNotFoundException f && f.FileName is { } name && name.Contains(", Version=")) return new() { ["error"] = "library", ["name"] = new AssemblyName(name).Name };
        if (Lacks(e)) return new() { ["error"] = "api" };
        if (e is SkinMaker.ScriptProblem) return new() { ["error"] = "words", ["said"] = e.Message };
        return new() { ["error"] = "words", ["said"] = e.GetType().Name + ": " + e.Message };
    }

    static void Try(string what, Action action)
    {
        try { action(); }
        catch (Exception e) { Console.Error.WriteLine(what + ": " + Inner(e)); }
    }

    static void Main()
    {
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
        Application.ThreadException += (_, e) => { Console.Error.WriteLine("window: " + e.Exception); _job?.Trouble(Inner(e.Exception)); };
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        System.Text.Encoding.RegisterProvider(System.Text.CodePagesEncodingProvider.Instance);
        AppDomain.CurrentDomain.AssemblyResolve += (_, e) => Ours(new AssemblyName(e.Name).Name) ? _own : Beside(new AssemblyName(e.Name).Name);
        _here = new Control();
        _ = _here.Handle;
        SynchronizationContext.SetSynchronizationContext(new WindowsFormsSynchronizationContext());
        PdnSynchronizationContext.Install(SynchronizationContext.Current);
        Offered.Window = SynchronizationContext.Current;
        Offered.WindowThread = Thread.CurrentThread;
        new Thread(Listen) { IsBackground = true, Name = "input" }.Start();
        Say(new JsonObject { ["ready"] = "1" });
        Application.Run();
    }

    static void Listen()
    {
        using var input = new StreamReader(Console.OpenStandardInput(), new System.Text.UTF8Encoding(false));
        string line;
        while ((line = input.ReadLine()) != null)
        {
            JsonNode asked;
            try { asked = JsonNode.Parse(line); } catch { continue; }
            _here.BeginInvoke(() =>
            {
                try
                {
                    switch ((string)asked["do"])
                    {
                        case "list": List(asked["files"].AsArray().Select(f => (string)f)); break;
                        case "run": (_job = new Job(asked)).Run(); break;
                        case "open": (_job = new Opening(asked)).Run(); break;
                        case "save": (_job = new Saving(asked)).Run(); break;
                        case "set": _job?.Set(asked["values"].AsObject()); break;
                        case "help": _job?.Help(); break;
                        case "finish": _job?.Finish((bool)asked["ok"]); break;
                    }
                }
                catch (Exception e) { if (_job != null) _job.End(e); else Say(Problem(e)); }
            });
        }
        Environment.Exit(0);
    }

    // What Paint.NET's own window is for a plugin: some want to know its place and size, others look for it in the list of open windows, or ask
    // Windows for the program's main window: that has to be on the screen and nobody's, so this one is, but all clear, and the mouse goes through.
    sealed class MainWindow : Form
    {
        public MainWindow() { Name = "MainForm"; Text = "Skin Maker"; FormBorderStyle = FormBorderStyle.None; StartPosition = FormStartPosition.Manual; Opacity = 0; }
        protected override bool ShowWithoutActivation => true;
        protected override CreateParams CreateParams
        {
            get { var all = base.CreateParams; all.ExStyle = all.ExStyle & ~0x40000 | 0x80 | 0x20 | 0x8000000; return all; }    // (APPWINDOW; TOOLWINDOW, TRANSPARENT, NOACTIVATE)
        }
    }

    static Form _main;

    static Form Behind(JsonNode asked)
    {
        var room = Screen.PrimaryScreen.WorkingArea;
        if (asked["window"] is JsonArray w) room = new Rectangle((int)w[0], (int)w[1], Math.Max(400, (int)w[2]), Math.Max(300, (int)w[3]));
        else if (asked["at"] is JsonArray at) room = new Rectangle((int)at[0] - 400, (int)at[1] - 300, 800, 600);
        if (_main == null || _main.IsDisposed)
        {
            _main = new MainWindow { Bounds = room };
            _ = _main.Handle;
            // (only windows that were shown are listed, and for effects it is not)
            Try("main window", () => typeof(FormCollection).GetMethod("Add", BindingFlags.Instance | BindingFlags.NonPublic, new[] { typeof(Form) }).Invoke(Application.OpenForms, new object[] { _main }));
        }
        _main.Bounds = room;
        return _main;
    }

    // Windows that a plugin for files opens by itself: they come over the Skin Maker, too.
    static IDisposable Watch(JsonNode asked)
    {
        var main = Behind(asked);
        var front = GetForegroundWindow();
        var seen = new HashSet<Form>(Application.OpenForms.Cast<Form>()) { main };
        main.Show();
        var timer = new System.Windows.Forms.Timer { Interval = 15 };
        timer.Tick += (_, _) =>
        {
            foreach (var window in Application.OpenForms.Cast<Form>().Where(f => f.Visible && f.IsHandleCreated).ToArray())
                if (seen.Add(window)) Try("window", () => { Job.Before(window, asked); Job.Stay(window, (uint)(int)asked["process"]); });
        };
        timer.Start();
        return new Done(() =>
        {
            timer.Dispose();
            GetWindowThreadProcessId(GetForegroundWindow(), out var now);
            if (now == (uint)Environment.ProcessId) SetForegroundWindow(front);         // (back to the Skin Maker)
            main.Hide();
        });
    }

    sealed class Done : IDisposable
    {
        readonly Action _what;
        public Done(Action what) => _what = what;
        public void Dispose() => _what();
    }

    // ------------------------------------------------------------------------------- the plugins
    static readonly HashSet<string> _names = new(StringComparer.OrdinalIgnoreCase)
    {
        "paintdotnet", "PdnLib", "PaintDotNet.Base", "PaintDotNet.Core", "PaintDotNet.Data", "PaintDotNet.Effects", "PaintDotNet.Effects.Core", "PaintDotNet.Effects.Legacy",
        "PaintDotNet.Effects.Gpu", "PaintDotNet.SystemLayer", "PaintDotNet.Framework", "PaintDotNet.Collections", "PaintDotNet.ComponentModel", "PaintDotNet.Fundamentals",
        "PaintDotNet.ObjectModel", "PaintDotNet.Primitives", "PaintDotNet.PropertySystem", "PaintDotNet.Resources", "PaintDotNet.Runtime", "PaintDotNet.UI", "PaintDotNet.Windows",
        "PaintDotNet.Windows.Core", "PaintDotNet.Windows.Framework", "PaintDotNet.Plugins.Compatibility", "PaintDotNet.FileTypes",
    };
    static bool Ours(string name) => _names.Contains(name);
    // (what .NET brings, by the keys that Microsoft signs it with)
    static readonly HashSet<string> _net = new() { "b03f5f7f11d50a3a", "7cec85d7bea7798e", "cc7b13ffcd2ddd51", "31bf3856ad364e35", "b77a5c561934e089", "adb9793829ddae60" };
    // (ComputeSharp: effects for the graphics card are made with it, and so are our own)
    static Assembly Beside(string name)
    {
        var path = Path.Combine(Path.GetDirectoryName(_own.Location), name + ".dll");
        return (name.StartsWith("ComputeSharp") || name.StartsWith("Microsoft.CodeAnalysis")) && File.Exists(path) ? AssemblyLoadContext.Default.LoadFromAssemblyPath(path) : null;
    }

    // A folder with plugins, and the libraries that lie beside them.
    sealed class Place : AssemblyLoadContext
    {
        readonly string _folder;
        public Place(string folder) : base(folder) => _folder = folder;
        protected override Assembly Load(AssemblyName name)
        {
            if (Ours(name.Name) || name.Name.StartsWith("ComputeSharp")) return null;           // (see AssemblyResolve: only there another name is allowed)
            // (made for a newer .NET than this one: nearly always it asks for nothing that is not here, too)
            if (name.Version?.Major > Environment.Version.Major && _net.Contains(Convert.ToHexString(name.GetPublicKeyToken() ?? Array.Empty<byte>()).ToLowerInvariant()))
                try { return Default.LoadFromAssemblyName(new AssemblyName(name.Name)); } catch { }
            foreach (var place in new[] { _folder, Path.Combine(_folder, name.CultureName ?? "") })
            {
                var path = Path.Combine(place, name.Name + ".dll");
                if (!File.Exists(path) || Default.Assemblies.Any(a => a.GetName().Name.Equals(name.Name, StringComparison.OrdinalIgnoreCase))) continue;
                // (what .NET has itself is taken from there)
                try { return Default.LoadFromAssemblyName(new AssemblyName(name.Name)); } catch { }
                return LoadFromAssemblyPath(Older.Ready(path, Offered.Folder, Ours));
            }
            return null;
        }
        protected override IntPtr LoadUnmanagedDll(string name)
        {
            foreach (var path in new[] { Path.Combine(_folder, name), Path.Combine(_folder, name + ".dll"), Path.Combine(_folder, "x64", name + ".dll") })
                if (File.Exists(path)) return LoadUnmanagedDllFromPath(path);
            return IntPtr.Zero;
        }
    }

    static Assembly Load(string file)
    {
        file = Path.GetFullPath(file);
        if (file.EndsWith(".cs", StringComparison.OrdinalIgnoreCase)) file = SkinMaker.Scripts.Compiled(file, Offered.Folder);
        if (_loaded.TryGetValue(file, out var there)) return there;
        var folder = Path.GetDirectoryName(file);
        if (!_places.TryGetValue(folder, out var place)) place = _places[folder] = new Place(folder);
        Assembly made;
        // (two files can say that they are the same library: the second one gets a place of its own)
        var ready = Older.Ready(file, Offered.Folder, Ours);
        try { made = place.LoadFromAssemblyPath(ready); }
        catch (FileLoadException) { made = new Place(folder).LoadFromAssemblyPath(ready); }
        return _loaded[file] = made;
    }

    // (a library of Paint.NET itself that somebody put between the plugins: once loaded, it would stand in the way of ours)
    static bool Theirs(string file) => Ours(Path.GetFileNameWithoutExtension(file));

    static List<Type> Effects(string file)
    {
        if (Theirs(file)) return new();
        Type[] types;
        Exception problem = null;
        try { types = Load(file).GetTypes(); }
        catch (ReflectionTypeLoadException e)
        {
            types = e.Types.Where(t => t != null).ToArray();
            problem = e.LoaderExceptions.FirstOrDefault(x => x is FileNotFoundException) ?? e.LoaderExceptions.FirstOrDefault() ?? e;
        }
        var found = types.Where(t => typeof(IEffect).IsAssignableFrom(t) && !t.IsAbstract && t.GetConstructor(Type.EmptyTypes) != null).ToList();
        return found.Count == 0 && problem != null && !types.Any(IsFactory) ? throw problem : found;
    }

    static void List(IEnumerable<string> files)
    {
        int count = 0;
        foreach (var file in files)
        {
            JsonObject answer;
            try
            {
                var found = new JsonArray();
                Exception problem = null;
                foreach (var type in Effects(file))
                    try { if (About(type) is { } about) found.Add(about); }
                    catch (Exception e) { problem ??= Inner(e); }
                var formats = new JsonArray();
                try { foreach (var (type, index, format) in Formats(file)) formats.Add(About(type, index, format)); }
                catch (Exception e) { problem ??= Inner(e); }
                answer = found.Count + formats.Count == 0 && problem != null ? Problem(problem) : new JsonObject { ["effects"] = found, ["formats"] = formats };
            }
            catch (Exception e) { answer = Problem(e); }
            answer["file"] = file;
            Say(answer);
            count++;
        }
        Say(new JsonObject { ["listed"] = count });
    }

    // The usual submenus have a name in every language: their English one with a * in front.
    static string Menu(string name)
    {
        foreach (var one in typeof(SubmenuNames).GetProperties(BindingFlags.Public | BindingFlags.Static))
            if (one.PropertyType == typeof(string) && (string)one.GetValue(null) == name && name != "") return "*" + one.Name;
        return name;
    }

    static JsonObject About(Type type)
    {
        using var effect = (IEffect)Activator.CreateInstance(type);
        var info = effect.EffectInfo;
        if (info.Category == EffectCategory.DoNotDisplay) return null;
        var about = new JsonObject
        {
            ["type"] = type.FullName, ["name"] = info.Name, ["menu"] = Menu(info.SubmenuName ?? ""),
            ["adjustment"] = info.Category == EffectCategory.Adjustment, ["asks"] = effect.Options.IsConfigurable,
        };
        Try("author", () =>
        {
            var support = info.SupportInfo;
            about["author"] = support?.Author ?? ""; about["version"] = support?.Version?.ToString() ?? "";
        });
        Try("icon", () =>
        {
            var icon = (effect as ClassicEffectBase)?.Picture ?? (effect as EffectBase)?.Icon;
            if (icon == null) return;
            using var small = new Bitmap(icon);
            using var stream = new MemoryStream();
            small.Save(stream, System.Drawing.Imaging.ImageFormat.Png);
            about["icon"] = Convert.ToBase64String(stream.ToArray());
        });
        return about;
    }

    // ------------------------------------------------------------------------------- settings for the Skin Maker to ask for
    static JsonNode Plain(Property property, object value) => property switch
    {
        StaticListChoiceProperty list => Array.FindIndex(list.ValueChoices, v => Equals(v, value)),
        DoubleVectorProperty => value is Pair<double, double> p ? new JsonArray(Number(p.First), Number(p.Second)) : null,
        DoubleVector3Property => value is Tuple<double, double, double> t ? new JsonArray(Number(t.Item1), Number(t.Item2), Number(t.Item3)) : null,
        BooleanProperty => (bool)value, Int32Property => (int)value, DoubleProperty => Number((double)value), ManagedColorProperty => unchecked((int)SkinMaker.ScriptSettings.Of((ManagedColor)value).Bgra),
        StringProperty => (string)value ?? "", UriProperty => value?.ToString() ?? "", _ => null,
    };
    static JsonNode Number(double d) => double.IsFinite(d) ? d : 0;

    static object Back(Property property, JsonNode value) => property switch
    {
        StaticListChoiceProperty list => list.ValueChoices[(int)value],
        DoubleVectorProperty => new Pair<double, double>((double)value[0], (double)value[1]),
        DoubleVector3Property => Tuple.Create((double)value[0], (double)value[1], (double)value[2]),
        BooleanProperty => (bool)value, Int32Property => (int)value.GetValue<double>(), DoubleProperty => (double)value, StringProperty => (string)value,
        ManagedColorProperty color => ManagedColor.Create((SrgbColorA)ColorBgra32.FromUInt32(unchecked((uint)(int)value.GetValue<double>()) | (color.AlphaMode == ManagedColorPropertyAlphaMode.OpaqueOnly ? 0xff000000u : 0))), _ => null,
    };

    static void Put(PropertyCollection to, string name, JsonNode value)
    {
        if (value == null || to[name] is not { } property || property is UriProperty) return;
        try
        {
            var wanted = Back(property, value);
            if (wanted is int i && property is Int32Property whole) wanted = Math.Clamp(i, whole.MinValue, whole.MaxValue);
            if (wanted is double d && property is DoubleProperty number) wanted = Math.Clamp(d, number.MinValue, number.MaxValue);
            if (wanted is string s && property is StringProperty text && s.Length > text.MaxLength) wanted = s[..text.MaxLength];
            if (wanted == null || Equals(property.Value, wanted)) return;
            bool locked = property.ReadOnly;            // (what a rule has locked keeps its value for later)
            if (locked) property.ReadOnly = false;
            property.Value = wanted;
            if (locked) property.ReadOnly = true;
        }
        catch (Exception e) { Console.Error.WriteLine("value of " + name + ": " + e.Message); }
    }

    static JsonArray Controls(IEnumerable<ControlInfo> of, PropertyCollection props)
    {
        var all = new JsonArray();
        foreach (var one in of)
        {
            if (one is TabContainerControlInfo tabs)
                all.Add(new JsonObject { ["kind"] = "tabs", ["pages"] = new JsonArray(tabs.TabPages.Select(p => (JsonNode)new JsonObject { ["label"] = p.Text ?? "", ["items"] = Controls(p.Children, props) }).ToArray()) });
            else if (one is PropertyControlInfo control) { if (Control(control, props) is { } made) all.Add(made); }
            else foreach (var child in Controls(one.Children, props).ToArray()) { child.Parent.AsArray().Remove(child); all.Add(child); }
        }
        return all;
    }

    static JsonObject Control(PropertyControlInfo control, PropertyCollection props)
    {
        var property = props[control.Property.Name];
        var type = (PropertyControlType)control.ControlType.Value;
        if (property == null || type == PropertyControlType.Null) return null;
        object Wish(ControlInfoPropertyNames name) => control.ControlProperties[name]?.Value;
        double Of(ControlInfoPropertyNames name, double usual) => Wish(name) is { } v && v is IConvertible ? Convert.ToDouble(v) : usual;
        string Words(ControlInfoPropertyNames name) => Wish(name) as string ?? "";
        var made = new JsonObject
        {
            ["name"] = property.Name, ["value"] = Plain(property, property.Value), ["usual"] = Plain(property, property.DefaultValue), ["readonly"] = property.ReadOnly,
            ["label"] = Words(ControlInfoPropertyNames.DisplayName), ["text"] = Words(ControlInfoPropertyNames.Description), ["note"] = Words(ControlInfoPropertyNames.Footnote),
        };
        switch (property)
        {
            case BooleanProperty: made["kind"] = "bool"; break;
            case Int32Property whole:
                made["kind"] = type switch { PropertyControlType.ColorWheel => "color", PropertyControlType.IncrementButton => "button", PropertyControlType.AngleChooser => "angle", _ => "int" };
                made["low"] = whole.MinValue; made["high"] = whole.MaxValue; made["button"] = Words(ControlInfoPropertyNames.ButtonText);
                made["alpha"] = whole.MinValue < 0;
                break;
            case ManagedColorProperty color: made["kind"] = "color"; made["alpha"] = color.AlphaMode != ManagedColorPropertyAlphaMode.OpaqueOnly; break;
            case DoubleProperty number:
                made["kind"] = type == PropertyControlType.AngleChooser ? "angle" : "float";
                made["low"] = Number(number.MinValue); made["high"] = Number(number.MaxValue);
                break;
            case DoubleVectorProperty two:
                made["kind"] = type == PropertyControlType.PanAndSlider ? "point" : "two";
                made["low"] = new JsonArray(Number(two.MinValueX), Number(two.MinValueY)); made["high"] = new JsonArray(Number(two.MaxValueX), Number(two.MaxValueY));
                break;
            case DoubleVector3Property three:
                made["kind"] = type == PropertyControlType.RollBallAndSliders ? "ball" : "three";
                made["low"] = new JsonArray(Number(three.MinValueX), Number(three.MinValueY), Number(three.MinValueZ));
                made["high"] = new JsonArray(Number(three.MaxValueX), Number(three.MaxValueY), Number(three.MaxValueZ));
                break;
            case StaticListChoiceProperty list:
                made["kind"] = type == PropertyControlType.RadioButton ? "radio" : "choice";
                made["choices"] = new JsonArray(list.ValueChoices.Select(v => (JsonNode)control.GetValueDisplayName(v)).ToArray());
                break;
            case StringProperty text:
                made["kind"] = type switch { PropertyControlType.FileChooser => "file", PropertyControlType.FolderChooser => "folder", PropertyControlType.Label => "label", _ => "text" };
                made["most"] = text.MaxLength; made["multi"] = Wish(ControlInfoPropertyNames.Multiline) is true; made["all"] = Wish(ControlInfoPropertyNames.AllowAllFiles) is true;
                made["types"] = new JsonArray((Wish(ControlInfoPropertyNames.FileTypes) as System.Collections.IEnumerable)?.OfType<string>().Select(t => (JsonNode)t).ToArray() ?? Array.Empty<JsonNode>());
                break;
            case UriProperty: made["kind"] = "link"; break;
            default: return null;
        }
        if (property is DoubleProperty or DoubleVectorProperty or DoubleVector3Property)
        {
            made["places"] = (int)Of(ControlInfoPropertyNames.DecimalPlaces, 2);
            made["step"] = Of(property is DoubleProperty ? ControlInfoPropertyNames.UpDownIncrement : ControlInfoPropertyNames.UpDownIncrementX, 0.01);
        }
        made["curved"] = Wish(ControlInfoPropertyNames.UseExponentialScale) is true;
        return made;
    }

    // ------------------------------------------------------------------------------- one effect on one picture
    sealed class Shared : IDisposable
    {   // the picture as a file that both programs have in their memory: BGRA, not premultiplied, no gaps between the rows
        readonly MemoryMappedFile _file;
        readonly MemoryMappedViewAccessor _view;
        public byte* First;

        // ``written``: the other program sees what changes; else changes stay here
        public Shared(string path, bool written)
        {
            // (the Skin Maker has it open too)
            var stream = new FileStream(path, FileMode.Open, written ? FileAccess.ReadWrite : FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            var how = written ? MemoryMappedFileAccess.ReadWrite : MemoryMappedFileAccess.CopyOnWrite;
            _file = MemoryMappedFile.CreateFromFile(stream, null, 0, how, HandleInheritability.None, false);
            _view = _file.CreateViewAccessor(0, 0, how);
            _view.SafeMemoryMappedViewHandle.AcquirePointer(ref First);
        }

        public void Dispose()
        {
            _view.SafeMemoryMappedViewHandle.ReleasePointer();
            _view.Dispose();
            _file.Dispose();
        }
    }

    sealed class Job : IJob
    {
        readonly JsonNode _asked;
        readonly int _width, _height;
        readonly long _row;
        readonly string _key;
        readonly List<IDisposable> _open = new();
        Type _type;
        IEffect _effect;
        Surface _source, _target;
        GpuEffect _card;
        Shared _from, _to;
        Rectangle _area;
        EffectEnvironmentParameters _around;
        PropertyCollection _props;
        readonly Dictionary<string, (string, bool)> _told = new();
        Form _window;
        Thread _worker;
        readonly object _lock = new();
        EffectConfigToken _next, _shown;
        bool _waiting, _ended, _given, _over, _begun;
        volatile Action _stop = () => { };
        volatile bool _old;                             // the settings that are worked on are not the last ones any more
        int _made;
        Exception _failed;

        public Job(JsonNode asked)
        {
            _asked = asked;
            _width = (int)asked["width"]; _height = (int)asked["height"]; _row = 4L * _width;
            _key = (string)asked["file"] + "|" + (string)asked["type"];
        }

        static ColorBgra Color(JsonNode c) => ColorBgra.FromBgra((byte)(int)c[2], (byte)(int)c[1], (byte)(int)c[0], (byte)(int)c[3]);

        T Keep<T>(T it) where T : IDisposable { _open.Add(it); return it; }

        IEffect Make()
        {
            var made = (IEffect)Activator.CreateInstance(_type);
            if (made is Effect old) { old.Services = new Offered(); old.EnvironmentParameters = _around; }
            else if (made is EffectBase now) { now.Offers = new Offered(); now.Around = _around; }
            return made;
        }

        public void Run()
        {
            _type = Effects((string)_asked["file"]).First(t => t.FullName == (string)_asked["type"]);
            Offered.Palette = _asked["palette"]?.AsArray().Select(Color).ToArray() ?? Array.Empty<ColorBgra>();
            _from = Keep(new Shared((string)_asked["source"], false));
            _to = Keep(new Shared((string)_asked["result"], true));
            _source = Keep(new Surface(_width, _height, (int)_row, new MemoryBlock(_from.First, _height * _row)));
            _target = Keep(new Surface(_width, _height));
            var rows = _asked["selection"].AsArray().Select(r => Rectangle.Intersect(new(0, 0, _width, _height), new((int)r[0], (int)r[1], (int)r[2], (int)r[3]))).Where(r => r.Width > 0 && r.Height > 0).DefaultIfEmpty(new(0, 0, _width, _height)).ToArray();
            _area = rows.Aggregate(Rectangle.Union);
            var region = Keep(rows.Length == 1 ? new PdnRegion(rows[0]) : Utility.RectanglesToRegion(rows, 0, rows.Length));
            _around = new EffectEnvironmentParameters(Color(_asked["first"]), Color(_asked["second"]), (float)(double)_asked["brush"], region, _source);
            _effect = Keep(Make());
            _worker = new Thread(Work, 1 << 24) { IsBackground = true, Name = "render" };
            bool ask = (bool)_asked["ask"];
            if (_effect is IWithProperties with)
            {
                _props = with.CreatePropertyCollection();
                if (_asked["values"] is JsonObject kept) foreach (var (name, value) in kept) Put(_props, name, value);
                if (_effect.Options.IsConfigurable && ask) { Show(with); return; }
                _worker.Start();
                Finish(true);
                return;
            }
            _tokens.TryGetValue(_key, out var token);
            if (_effect.Options.IsConfigurable && (ask || token == null))
            {
                using var form = _effect.CreateConfigForm() ?? throw new InvalidOperationException("The plugin has no window for its settings");
                form.SetEffect(_effect);
                if (token != null) Try("last settings", () => form.Token = (EffectConfigToken)token.Clone());
                form.TokenChanged += (_, _) => Wanted(form.Token);
                _window = form as Form;
                if (_window != null) Place(_window, _asked);
                _worker.Start();
                Wanted(form.Token);
                var behind = Behind(_asked);
                bool really = form.ShowDialog(behind) == DialogResult.OK;
                token = form.Token;
                _window = null;
                if (_failed != null) { End(_failed); return; }
                if (really && token != null) _tokens[_key] = (EffectConfigToken)token.Clone();
                Close(really, token);
                return;
            }
            _worker.Start();
            Close(true, token);
        }

        // ------------------------------------------------------- the Skin Maker asks for the settings
        void Show(IWithProperties with)
        {
            var ui = with.CreateConfigUI(_props);
            var window = with.WindowProperties();
            var kind = (WindowHelpContentType)window[ControlInfoPropertyNames.WindowHelpContentType].Value;
            var controls = Controls(new[] { ui }, _props);
            foreach (var property in _props) _told[property.Name] = Said(property);
            Say(new JsonObject
            {
                ["controls"] = new JsonObject
                {
                    ["title"] = (string)window[ControlInfoPropertyNames.WindowTitle].Value, ["items"] = controls,
                    ["help"] = kind == WindowHelpContentType.PlainText ? (string)window[ControlInfoPropertyNames.WindowHelpContent].Value : "", ["asks_help"] = kind == WindowHelpContentType.CustomViaCallback,
                },
            });
            _worker.Start();
            Wanted(new PropertyBasedEffectConfigToken(_props));
        }

        internal static (string, bool) Said(Property property) => (Plain(property, property.Value)?.ToJsonString(), property.ReadOnly);

        public void Set(JsonObject values)
        {
            if (_props == null || _over) return;
            if (Changed(_props, _told, values) is { Count: > 0 } state) Say(new JsonObject { ["state"] = state });
            Wanted(new PropertyBasedEffectConfigToken(_props));
        }

        // Puts them in, and tells what a rule of the plugin has changed then.
        internal static JsonObject Changed(PropertyCollection props, Dictionary<string, (string, bool)> told, JsonObject values)
        {
            foreach (var (name, value) in values) { Put(props, name, value); if (told.TryGetValue(name, out var old)) told[name] = (value?.ToJsonString(), old.Item2); }
            var state = new JsonObject();
            foreach (var property in props)
            {
                var now = Said(property);
                if (told.TryGetValue(property.Name, out var old) && Same(old, now)) continue;
                told[property.Name] = now;
                state[property.Name] = new JsonObject { ["value"] = Plain(property, property.Value), ["readonly"] = property.ReadOnly };
            }
            return state;
        }

        static bool Same((string, bool) a, (string, bool) b) =>
            a.Item2 == b.Item2 && (a.Item1 == b.Item1 || double.TryParse(a.Item1, System.Globalization.CultureInfo.InvariantCulture, out var x)
                && double.TryParse(b.Item1, System.Globalization.CultureInfo.InvariantCulture, out var y) && x == y);

        public void Help() => (_effect as IWithProperties)?.HelpClicked(null);

        public void Finish(bool really)
        {
            if (_window != null) { _window.DialogResult = really ? DialogResult.OK : DialogResult.Cancel; _window.Close(); return; }
            Close(really, _props == null ? null : new PropertyBasedEffectConfigToken(_props));
        }

        void Close(bool really, EffectConfigToken token)
        {
            if (_over) return;
            _over = true;
            if (!really) { _given = _old = true; Stop(); }
            // (what is shown already is not made again: it is what was confirmed, and some plugins count on being asked only once)
            if (really && (_made == 0 || _old || _failed != null || _props == null && !Alike.Are(token, _shown))) Wanted(token, true);
            else lock (_lock) { _ended = true; Monitor.Pulse(_lock); }
            new Thread(() =>
            {
                _worker.Join();
                _here.BeginInvoke(() => End(_failed, really));
            }) { IsBackground = true }.Start();
        }

        // A window of the plugin's own that cannot go on.
        public void Trouble(Exception e)
        {
            if (!Lacks(e) && e is not FileNotFoundException || _window == null) return;
            _failed = e;
            _window.DialogResult = DialogResult.Cancel;
        }

        public void End(Exception problem, bool really = false)
        {
            if (_job != this) return;
            _job = null;
            _old = true;
            Stop();
            lock (_lock) { _ended = _given = true; _waiting = false; Monitor.Pulse(_lock); }
            if (_worker?.IsAlive == true) _worker.Join(2000);
            for (int i = _open.Count - 1; i >= 0; i--) Try("close", _open[i].Dispose);
            Say(problem != null ? Problem(problem) : new JsonObject { ["done"] = really });
        }

        internal static void Place(Form window, JsonNode asked)
        {
            uint app = (uint)(int)asked["process"];
            window.Load += (_, _) => window.ShowInTaskbar = false;
            window.Shown += (_, _) => { Before(window, asked); Say(new JsonObject { ["open"] = window.Text }); };
            Stay(window, app);
        }

        // In the middle of the Skin Maker, and in front
        internal static void Before(Form window, JsonNode asked)
        {
            if (asked["at"] is JsonArray at && window.WindowState == FormWindowState.Normal)
            {
                var room = Screen.FromPoint(new Point((int)at[0], (int)at[1])).WorkingArea;
                window.Location = new Point(Math.Max(room.Left, Math.Min((int)at[0] - window.Width / 2, room.Right - window.Width)),
                                            Math.Max(room.Top, Math.Min((int)at[1] - window.Height / 2, room.Bottom - window.Height)));
            }
            SetForegroundWindow(window.Handle);
        }

        internal static void Stay(Form window, uint app)
        {
            // over the Skin Maker, but not over other programs
            var over = new System.Windows.Forms.Timer { Interval = 200 };
            over.Tick += (_, _) =>
            {
                GetWindowThreadProcessId(GetForegroundWindow(), out var front);
                bool ours = front == app || front == (uint)Environment.ProcessId;
                if (window.TopMost != ours && window.IsHandleCreated && !window.IsDisposed) window.TopMost = ours;
            };
            over.Start();
            window.FormClosed += (_, _) => over.Dispose();
        }

        // ------------------------------------------------------- the picture
        // (all of it under the lock: so the worker can't leave before the last picture, and what is stopped is the old one)
        void Wanted(EffectConfigToken token, bool last = false)
        {
            lock (_lock)
            {
                _next = (EffectConfigToken)token?.Clone();
                _waiting = true;
                _old = true;
                _ended |= last;
                Stop();
                Monitor.Pulse(_lock);
            }
        }

        void Stop()
        {   // (an effect that has just begun may not know how to end yet)
            try { _stop(); } catch (Exception e) { Console.Error.WriteLine("stop: " + e.GetType().Name); }
        }

        void Work()
        {
            while (true)
            {
                EffectConfigToken token;
                lock (_lock)
                {
                    while (!_waiting && !_ended) Monitor.Wait(_lock);
                    if (!_waiting) return;
                    token = _next;
                    _shown = (EffectConfigToken)token?.Clone();
                    _waiting = _old = false;
                    _failed = null;
                }
                try { Render(token); }
                catch (Exception e)
                {
                    e = Inner(e);
                    Console.Error.WriteLine("render: " + e);
                    // (only the last one counts: some have no picture yet while their window opens)
                    lock (_lock) if (!_waiting && !_given) _failed = e;
                    if (_props != null && !_old && !_over) Say(new JsonObject { ["trouble"] = Problem(e) });
                }
            }
        }

        List<Rectangle> Tiles(int width, int height)
        {
            var tiles = new List<Rectangle>();
            for (int y = _area.Top; y < _area.Bottom; y += height)
                for (int x = _area.Left; x < _area.Right; x += width)
                    tiles.Add(Rectangle.Intersect(_area, new Rectangle(x, y, width, height)));
            return tiles;
        }

        void Render(EffectConfigToken token)
        {
            int number = ++_made;
            var done = new ConcurrentQueue<Rectangle>();
            void Across(Rectangle tile)
            {
                for (int y = tile.Top; y < tile.Bottom; y++)
                    Buffer.MemoryCopy((byte*)_target.Scan0.Pointer + (long)y * _target.Stride + 4L * tile.Left, _to.First + y * _row + 4L * tile.Left, 4L * tile.Width, 4L * tile.Width);
            }
            void Finished(Rectangle tile) { Across(tile); done.Enqueue(tile); }
            void Tell()
            {
                int top = int.MaxValue, bottom = 0;
                while (done.TryDequeue(out var tile)) { top = Math.Min(top, tile.Top); bottom = Math.Max(bottom, tile.Bottom); }
                if (bottom > 0 && !_old) Say(new JsonObject { ["made"] = number, ["top"] = top, ["bottom"] = bottom, ["whole"] = false });
            }
            using var clock = new System.Threading.Timer(_ => Tell(), null, 250, 250);
            if (_effect is Effect classic)
            {
                using var from = new RenderArgs(_source);
                using var to = new RenderArgs(_target);
                // (what it drew before is still there the next time, as plugins know it from Paint.NET: some clear it only once)
                if (!_begun) { _target.CopySurface(_source); _begun = true; }
                _stop = classic.SignalCancelRequest;
                classic.ResetCancelRequest();
                classic.SetRenderInfo(token, to, from);
                int side = Schedule(classic.Options.RenderingSchedule);
                var tiles = side == 0 ? new List<Rectangle> { _area } : Tiles(side < 0 ? _area.Width : side, Math.Abs(side));
                void One(Rectangle tile) { classic.Render(token, to, from, new[] { tile }, 0, 1); Finished(tile); }
                // (the first one alone: many plugins work out there what all the others need)
                if (tiles.Count > 1 && !_old) { One(tiles[0]); tiles.RemoveAt(0); }
                Each(tiles, classic.EffectFlags.HasFlag(EffectFlags.SingleThreaded) ? 1 : Threads(), One);
                // (and some draw outside of the part they were asked for, also where another one was finished already)
                if (!_old) System.Threading.Tasks.Parallel.ForEach(Tiles(_area.Width, 64), Across);
            }
            else if (_effect is GpuEffect)
            {
                // (the same one draws every time: most of what it has on the graphics card stays when a setting changes)
                if (_card == null) { var made = (GpuEffect)Make(); lock (_open) _open.Add(made); _card = made; }
                _stop = _card.SignalCancelRequest;
                _card.ResetCancelRequest();
                if (_old) return;
                for (int again = 0; ; again++)
                    try { _card.Show(token, _area, (byte*)_target.Scan0.Pointer, _target.Stride, Finished); break; }
                    catch (OperationCanceledException) when (_old) { return; }
                    catch (Exception e) when (again == 0 && PaintDotNet.Direct2D1.Gpu.IsLost(e)) { Console.Error.WriteLine("graphics card lost, once more: " + e.Message); _card.Lose(); PaintDotNet.Direct2D1.Gpu.Lost(); }
            }
            else
            {
                using var newer = (BitmapEffect)Make();
                var how = newer.Begin();
                _stop = newer.SignalCancelRequest;
                newer.Take(token);
                var tiles = how.Schedule == BitmapEffectRenderingSchedule.None ? new List<Rectangle> { _area }
                    : how.Schedule == BitmapEffectRenderingSchedule.HorizontalStrips ? Tiles(_area.Width, 64) : Tiles(256, 256);
                void One(Rectangle tile)
                {
                    newer.Render(new RegionPtr<ColorBgra32>((ColorBgra32*)((byte*)_target.Scan0.Pointer + (long)tile.Top * _target.Stride + 4L * tile.Left),
                        new SizeInt32(tile.Width, tile.Height), _target.Stride), tile);
                    Finished(tile);
                }
                if (how.Flags.HasFlag(BitmapEffectRenderingFlags.FirstTileIsRenderedWithBarrier)) { One(tiles[0]); tiles.RemoveAt(0); }
                Each(tiles, how.Flags.HasFlag(BitmapEffectRenderingFlags.SingleThreaded) ? 1 : Threads(), One);
            }
            _stop = () => { };
            clock.Change(Timeout.Infinite, Timeout.Infinite);
            if (!_old) Say(new JsonObject { ["made"] = number, ["top"] = _area.Top, ["bottom"] = _area.Bottom, ["whole"] = true });
        }

        static int Threads() => Math.Max(1, Environment.ProcessorCount - 1);

        // the side of a tile; negative: strips as wide as the picture; 0: all at once
        static int Schedule(EffectRenderingSchedule s) => s switch
        {
            EffectRenderingSchedule.None => 0, EffectRenderingSchedule.SmallHorizontalStrips => -16,
            EffectRenderingSchedule.Tiles128x128 => 128, EffectRenderingSchedule.Tiles256x256 => 256, EffectRenderingSchedule.Tiles512x512 => 512,
            EffectRenderingSchedule.Tiles1024x1024 => 1024, EffectRenderingSchedule.Tiles2048x2048 => 2048, EffectRenderingSchedule.Tiles4096x4096 => 4096,
            EffectRenderingSchedule.DefaultTilesForGpuRendering => 1024, _ => 128,
        };

        void Each(List<Rectangle> tiles, int threads, Action<Rectangle> one)
        {
            int at = -1;
            Exception problem = null;
            void Some()
            {
                while (!_old && problem == null)
                {
                    int i = Interlocked.Increment(ref at);
                    if (i >= tiles.Count) return;
                    try { one(tiles[i]); }
                    catch (OperationCanceledException) when (_old) { return; }
                    catch (Exception e) { problem ??= e; }
                }
            }
            var several = Enumerable.Range(0, Math.Max(0, Math.Min(threads, tiles.Count) - 1)).Select(_ => new Thread(Some, 1 << 23) { IsBackground = true }).ToArray();
            foreach (var thread in several) thread.Start();
            Some();
            foreach (var thread in several) thread.Join();
            if (problem != null) throw new AggregateException(problem);
        }
    }
}
