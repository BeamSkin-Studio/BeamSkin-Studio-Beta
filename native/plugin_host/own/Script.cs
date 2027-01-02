// Scripts of CodeLab, Paint.NET's editor for effects in C#, and whole plugins as one file of C#: they are compiled here, with Microsoft's
// compiler, into a library that is run like any other plugin. What surrounds a script (the names it may use and what its settings mean) follows
// the templates of CodeLab, https://github.com/BoltBait/CodeLab, Copyright (c) 2018 David Issel, MIT licence.
using System;
using System.Collections.Generic;
using System.Collections.Immutable;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.PortableExecutable;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using PaintDotNet;
using PaintDotNet.Direct2D1;
using PaintDotNet.Effects;
using PaintDotNet.Effects.Gpu;
using PaintDotNet.Imaging;
using PaintDotNet.IndirectUI;
using PaintDotNet.PropertySystem;
using PaintDotNet.Rendering;
using Property = PaintDotNet.PropertySystem.Property;

namespace SkinMaker
{
    sealed class ScriptProblem : Exception { public ScriptProblem(string said) : base(said) { } }

    // --------------------------------------------------------------------------------------- from the text to a library
    static class Scripts
    {
        static readonly Lazy<MetadataReference[]> _known = new(() => Directory.GetFiles(Path.GetDirectoryName(typeof(object).Assembly.Location), "*.dll")
            .Concat(Directory.GetFiles(Path.GetDirectoryName(typeof(Scripts).Assembly.Location), "*.dll")).Where(f => !f.EndsWith(".SourceGenerators.dll") && Managed(f)).GroupBy(Path.GetFileName).Select(g => (MetadataReference)MetadataReference.CreateFromFile(g.First())).ToArray());
        static bool Managed(string file)
        {
            try { using var it = new PEReader(File.OpenRead(file)); return it.HasMetadata; } catch { return false; }
        }

        // The library of a script; one that is made already is taken from ``folder``.
        public static string Compiled(string file, string folder)
        {
            var text = File.ReadAllText(file);
            var key = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(typeof(Scripts).Assembly.ManifestModule.ModuleVersionId + file + text)))[..24];
            folder = Path.Combine(folder, "scripts");
            var made = Path.Combine(folder, key + ".dll");
            if (File.Exists(made)) return made;
            var library = Make(text, file, "Script_" + key);
            Directory.CreateDirectory(folder);
            var fresh = made + "." + Environment.ProcessId;
            File.WriteAllBytes(fresh, library);
            try { File.Move(fresh, made, true); } catch (IOException) when (File.Exists(made)) { File.Delete(fresh); }
            return made;
        }

        static byte[] Make(string text, string file, string name)
        {
            (string Text, List<Diagnostic> Wrong) best = default;
            foreach (var source in Wrapped(text, file).Distinct())
            {
                var (library, wrong) = Build(source, file, name);
                if (library != null) return library;
                if (best.Wrong == null || wrong.Count < best.Wrong.Count) best = (source, wrong);
            }
            var first = best.Wrong[0];
            var line = first.Location.GetMappedLineSpan().StartLinePosition.Line + 1;
            Console.Error.WriteLine(string.Join("\n", best.Wrong.Take(20)));
            throw new ScriptProblem($"Line {line}: {first.GetMessage(CultureInfo.InvariantCulture)} ({first.Id})" + (best.Wrong.Count > 1 ? $" There are {best.Wrong.Count} errors." : ""));
        }

        static (byte[], List<Diagnostic>) Build(string source, string file, string name)
        {
            var how = new CSharpParseOptions(LanguageVersion.Preview, DocumentationMode.None);
            Compilation all = CSharpCompilation.Create(name, Trees(source, how, file), _known.Value, new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                allowUnsafe: true, optimizationLevel: OptimizationLevel.Release, deterministic: true, generalDiagnosticOption: ReportDiagnostic.Suppress));
            if (source.Contains("ComputeSharp"))        // (effects with shaders of their own: these are turned into programs for the card now)
                CSharpGeneratorDriver.Create(ShaderMakers(), null, how).RunGeneratorsAndUpdateCompilation(all, out all, out _);
            using var into = new MemoryStream();
            var resources = Pictures(source, file).Append(new ResourceDescription("script", () => new MemoryStream(Encoding.UTF8.GetBytes(source)), true));
            var done = all.Emit(into, manifestResources: resources);
            return done.Success ? (into.ToArray(), null) : (null, done.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).OrderBy(d => d.Location.GetMappedLineSpan().StartLinePosition.Line).ToList());
        }

        // [AutoConstructor] on a shader comes from a small package that many effects use: it gives it a constructor with all its fields.
        static IEnumerable<SyntaxTree> Trees(string source, CSharpParseOptions how, string file)
        {
            var tree = CSharpSyntaxTree.ParseText(source, how, file, Encoding.UTF8);
            if (!source.Contains("[AutoConstructor")) { yield return tree; yield break; }
            static bool Marked(TypeDeclarationSyntax t) => t.AttributeLists.SelectMany(l => l.Attributes).Any(a => a.Name.ToString() is "AutoConstructor" or "AutoConstructorAttribute");
            var root = tree.GetRoot();
            root = root.ReplaceNodes(root.DescendantNodes().OfType<TypeDeclarationSyntax>().Where(Marked), (_, type) =>
            {
                var fields = type.Members.OfType<FieldDeclarationSyntax>().Where(f => !f.Modifiers.Any(m => m.IsKind(SyntaxKind.StaticKeyword) || m.IsKind(SyntaxKind.ConstKeyword)))
                    .SelectMany(f => f.Declaration.Variables.Where(v => v.Initializer == null).Select(v => (Type: f.Declaration.Type.ToString(), Name: v.Identifier.Text))).ToArray();
                if (fields.Length == 0) return type;
                return type.AddMembers(SyntaxFactory.ParseMemberDeclaration($"public {type.Identifier.Text}({string.Join(", ", fields.Select(f => f.Type + " " + f.Name))}) {{ {string.Join(" ", fields.Select(f => $"this.{f.Name} = {f.Name};"))} }}"));
            });
            yield return CSharpSyntaxTree.Create((CSharpSyntaxNode)root, how, file, Encoding.UTF8);
            if (!source.Contains("class AutoConstructorAttribute")) yield return CSharpSyntaxTree.ParseText("[System.AttributeUsage(System.AttributeTargets.All)] sealed class AutoConstructorAttribute : System.Attribute { }", how);
        }

        static IEnumerable<ISourceGenerator> ShaderMakers()
        {
            var here = Path.GetDirectoryName(typeof(Scripts).Assembly.Location);
            foreach (var one in new[] { "ComputeSharp.Core.SourceGenerators.dll", "ComputeSharp.D2D1.SourceGenerators.dll" })
            {
                var path = new[] { here, Path.GetDirectoryName(typeof(object).Assembly.Location) }.Select(f => Path.Combine(f, one)).FirstOrDefault(File.Exists);
                if (path == null) continue;
                foreach (var type in System.Runtime.Loader.AssemblyLoadContext.Default.LoadFromAssemblyPath(path).GetTypes().Where(t => t.GetCustomAttribute<GeneratorAttribute>() != null))
                    yield return Activator.CreateInstance(type) is var made && made is IIncrementalGenerator now ? now.AsSourceGenerator() : (ISourceGenerator)made;
            }
        }

        // The pictures that a whole plugin has in its library: that beside it, or an empty one.
        static IEnumerable<ResourceDescription> Pictures(string source, string file)
        {
            var spaces = Regex.Matches(source, @"\bnamespace\s+([\w.]+)").Select(m => m.Groups[1].Value).Distinct().ToArray();
            foreach (var name in Regex.Matches(source, @"typeof\s*\(\s*\w+\s*\)\s*,\s*""([^""]+\.(?:png|gif|ico|bmp|jpg))""", RegexOptions.IgnoreCase).Select(m => m.Groups[1].Value).Distinct())
            {
                var beside = Path.Combine(Path.GetDirectoryName(file), Path.GetFileName(name));
                byte[] data;
                if (File.Exists(beside)) data = File.ReadAllBytes(beside);
                else
                {
                    using var into = new MemoryStream();
                    using var empty = new Bitmap(16, 16);
                    empty.Save(into, System.Drawing.Imaging.ImageFormat.Png);
                    data = into.ToArray();
                }
                foreach (var space in spaces) yield return new ResourceDescription(space + "." + name, () => new MemoryStream(data), true);
            }
        }

        // ------------------------------------------------------------- what surrounds a script
        const string Common = "using System; using System.IO; using System.Linq; using System.Diagnostics; using System.Threading; using System.Threading.Tasks; using System.Reflection; using System.Windows.Forms; "
            + "using System.IO.Compression; using System.Collections.Generic; using System.Text; using System.Text.RegularExpressions; using System.Runtime.InteropServices; using System.Runtime.Versioning; "
            + "using System.Runtime.CompilerServices; using Registry = Microsoft.Win32.Registry; using RegistryKey = Microsoft.Win32.RegistryKey; using PaintDotNet; using PaintDotNet.AppModel; using PaintDotNet.Effects; "
            + "using PaintDotNet.Clipboard; using PaintDotNet.IndirectUI; using PaintDotNet.Collections; using PaintDotNet.PropertySystem; using IntSliderControl = System.Int32; using CheckboxControl = System.Boolean; "
            + "using TextboxControl = System.String; using DoubleSliderControl = System.Double; using ListBoxControl = System.Byte; using RadioButtonControl = System.Byte; using MultiLineTextboxControl = System.String; "
            + "using AngleControl = System.Double; using FolderControl = System.String; using FilenameControl = System.String; using ReseedButtonControl = System.Byte; using LabelComment = System.String; using LayerControl = System.Int32; ";
        const string Now = "using PaintDotNet.Imaging; using PaintDotNet.Rendering; using PaintDotNet.Direct2D1; using PaintDotNet.DirectWrite; using FontFamily = System.String; "
            + "using ColorWheelControl = PaintDotNet.Imaging.ManagedColor; using PanSliderControl = PaintDotNet.Rendering.Vector2Double; using RollControl = PaintDotNet.Rendering.Vector3Double; ";
        const string Old = "using System.Drawing; using System.Drawing.Text; using System.Drawing.Drawing2D; ";

        // (the graphics card's effects, where one of the older effects has the same name)
        static readonly string Card = string.Concat(typeof(Scripts).Assembly.GetExportedTypes().Where(t => t.Namespace == "PaintDotNet.Direct2D1.Effects" && !t.IsNested && !t.IsGenericType && typeof(Scripts).Assembly.GetType("PaintDotNet.Effects." + t.Name) != null)
            .Select(t => "using " + t.Name + " = PaintDotNet.Direct2D1.Effects." + t.Name + "; "));
        const string Card2 = "using PaintDotNet.Direct2D1.Effects; using PaintDotNet.Effects.Gpu; ";

        static IEnumerable<string> Wrapped(string text, string file)
        {
            text = text.Replace("\r\n", "\n");
            var root = (CompilationUnitSyntax)CSharpSyntaxTree.ParseText(text, new CSharpParseOptions(LanguageVersion.Preview, kind: SourceCodeKind.Regular)).GetRoot();
            if (root.Members.Count > 0 && root.Members.All(m => m is BaseNamespaceDeclarationSyntax or BaseTypeDeclarationSyntax or DelegateDeclarationSyntax))
            {                                           // a whole plugin: as it is, or with the usings that new projects have by themselves
                yield return text;
                string many = "global using System; global using System.Collections.Generic; global using System.IO; global using System.Linq; global using System.Threading; global using System.Threading.Tasks; ";
                yield return many + "\n#line 1\n" + text;
                if (text.Contains("PaintDotNet.Direct2D1.Effects")) yield return many + Card.Replace("using ", "global using ") + "\n#line 1\n" + text;
                yield return many + "global using System.Drawing; global using System.Windows.Forms;\n#line 1\n" + text;
                yield break;
            }
            var inside = CSharpSyntaxTree.ParseText("class _ {\n" + text + "\n}", new CSharpParseOptions(LanguageVersion.Preview)).GetRoot().DescendantNodes().OfType<ClassDeclarationSyntax>().First();
            var does = inside.Members.OfType<MethodDeclarationSyntax>().ToArray();
            bool Has(string name, string first) => does.Any(m => m.Identifier.Text == name && (m.ParameterList.Parameters.FirstOrDefault()?.Type?.ToString() ?? "").Split('.').Last() == first);
            var about = Header(text);
            string stem = Path.GetFileNameWithoutExtension(file);
            string Said(string key) => about.GetValueOrDefault(key, "");
            string Quoted(string s) => SymbolDisplay.FormatLiteral(s, true);
            var kind = Has("OnCreateOutput", "IDeviceContext") ? "GpuScript" : Has("OnDraw", "IDeviceContext") ? "DrawScript" : Has("OnRender", "IBitmapEffectOutput") ? "BitmapScript"
                : Has("Render", "Surface") ? "ClassicScript" : throw new ScriptProblem("There is no Render function in it that could be run.");
            bool asks = ScriptSettings.Lines(text).Any(l => l.Type != "LabelComment"), adjusts = Regex.IsMatch(Said("submenu"), "^adjustments?$", RegexOptions.IgnoreCase);
            var version = Version.TryParse(Regex.Match(Said("version"), @"\d+(\.\d+){1,3}") is { Success: true } v ? v.Value : Said("version") + ".0", out var given) ? given : new Version(1, 0);
            var main = "[assembly: AssemblyVersion(" + Quoted(version.ToString()) + ")] [assembly: AssemblyCopyright(" + Quoted(Said("author")) + ")] [assembly: AssemblyTitle(" + Quoted(stem) + ")] [assembly: AssemblyDescription("
                + Quoted(Said("desc")) + ")]\nnamespace CodeLabScripts {\n" + (adjusts ? "[EffectCategory(EffectCategory.Adjustment)]" : "") + "public class " + Regex.Replace("_" + stem, @"\W", "_") + " : SkinMaker." + kind + " {\n"
                + "public " + Regex.Replace("_" + stem, @"\W", "_") + "() : base(" + Quoted(Said("name") is { Length: > 0 } n ? n : Said("title") is { Length: > 0 } t ? t : stem) + ", " + Quoted(adjusts ? "" : Said("submenu")) + ", "
                + (asks ? "true" : "false") + ") { }\n";
            if (kind == "ClassicScript")
            {
                main += "protected override void ScriptRender(Surface dst, Surface src, System.Drawing.Rectangle rect) => Render(dst, src, rect);\n";
                if (Has("PreRender", "Surface")) main += "protected override void ScriptBegin(Surface dst, Surface src) => PreRender(dst, src);\n";
            }
            // (RandomNumber was an object of .NET once and is a set of functions now)
            if (kind != "GpuScript" && kind != "DrawScript" && Regex.IsMatch(text, @"\bRandomNumber\s*\.\s*Next(Double|Bytes|Single)?\s*\((?!\s*ref\b)")) main += "Random RandomNumber => ScriptRandom;\n";
            main += "#line 1 " + Quoted(Path.GetFileName(file)).Replace("\\\\", "\\") + "\n" + Regex.Replace(text, @"\b(?:RadioButtonControl|ListBoxControl)<([\w.]+)>(?=\s+\w+\s*=)", "$1") + "\n#line hidden\n}}\n";
            if (kind != "ClassicScript")
            {
                yield return Common + Now + (kind == "BitmapScript" ? "" : Card2 + Card) + "\n" + main;
                yield return Common + Now + Old + (kind == "BitmapScript" ? "" : Card2 + Card) + "\n" + main;
                yield break;
            }
            // (the names have meant different things over the years: the first choice that fits is taken)
            string Is(string name, string what) => "using " + name + " = " + what + "; ";
            string pan = "PaintDotNet.Rendering.Vector2Double", pair = "PaintDotNet.Pair<double, double>", roll = "PaintDotNet.Rendering.Vector3Double", tuple = "System.Tuple<double, double, double>";
            var pans = Regex.IsMatch(text, @"PanSliderControl\s+\w+\s*=\s*(Pair\b|new\s+Pair\b)") ? new[] { pair } : new[] { pan, pair };
            var rolls = Regex.IsMatch(text, @"RollControl\s+\w+\s*=\s*(Tuple\b|new\s+Tuple\b)") ? new[] { tuple } : new[] { roll, tuple };
            foreach (var wheel in new[] { "PaintDotNet.ColorBgra", "PaintDotNet.Imaging.ManagedColor" }.Take(text.Contains("ColorWheelControl") ? 2 : 1))
                foreach (var p in pans.Take(text.Contains("PanSliderControl") ? 2 : 1))
                    foreach (var r in rolls.Take(text.Contains("RollControl") ? 2 : 1))
                        foreach (var more in new[] { "using PaintDotNet.Rendering; ", "using PaintDotNet.Rendering; using PaintDotNet.Imaging; ", "using PaintDotNet.Rendering; using PaintDotNet.Imaging; using PaintDotNet.Direct2D1; using PaintDotNet.DirectWrite; using Brush = System.Drawing.Brush; using Font = System.Drawing.Font; using FontFamily = System.Drawing.FontFamily; using FontStyle = System.Drawing.FontStyle; using Image = System.Drawing.Image; using Bitmap = System.Drawing.Bitmap; ", "" })
                            yield return Common + Old + more + Is("ColorWheelControl", wheel) + Is("PanSliderControl", p) + Is("RollControl", r) + "\n" + main;
        }

        public static Dictionary<string, string> Header(string text)
        {
            var found = new Dictionary<string, string>();
            foreach (var line in text.Split('\n'))
            {
                if (Regex.Match(line, @"^\s*//\s*(Name|Submenu|Author|Title|Version|Desc|Keywords|URL|Help)\s*:\s*(.*?)\s*$", RegexOptions.IgnoreCase) is { Success: true } m) { if (m.Groups[2].Value != "") found.TryAdd(m.Groups[1].Value.ToLowerInvariant(), m.Groups[2].Value); }
                else if (line.Trim() is { Length: > 0 } other && !other.StartsWith("//")) break;
            }
            return found;
        }
    }

    // --------------------------------------------------------------------------------------- the settings of a script
    // A line of its "UICode" is a field with a comment, like   IntSliderControl Amount1 = 0; // [0,100] {Amount2} Strength
    public sealed class ScriptSettings
    {
        internal sealed record Line(string Type, string Name, string Value, string Label, string[] Limits, string When, bool Not)
        {
            public double Limit(int i, double usual) => i < Limits.Length && double.TryParse(Limits[i], NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : usual;
            public string[] Parts => Label.Split('|').Select(p => p.Trim()).ToArray();
            public string Title => Parts[0] is { Length: > 0 } t ? t : Name;
        }
        static readonly Regex _line = new(@"^\s*(?<type>[\w.]+(?:\s*<[^=;]*>)?)\s+(?<name>\w+)\s*=\s*(?<value>(?:@""(?:[^""]|"""")*""|""(?:\\.|[^""\\])*""|[^;""])*);\s*(?://+\s*(?<about>.*?))?\s*$");

        internal static IEnumerable<Line> Lines(string text)
        {
            var lines = text.Split('\n').Select(l => l.TrimEnd('\r')).ToArray();
            int start = Array.FindIndex(lines, l => Regex.IsMatch(l, @"^\s*#region\s+UICode")), end = start < 0 ? -1 : Array.FindIndex(lines, start, l => Regex.IsMatch(l, @"^\s*#endregion"));
            var of = start >= 0 && end > start ? lines[(start + 1)..end] : lines.Where(l => Regex.IsMatch(l, @"^\s*\S+\s+Amount\d+\s*=")).ToArray();
            foreach (var line in of)
            {
                if (_line.Match(line) is not { Success: true } m) continue;
                var about = m.Groups["about"].Value;
                var when = Regex.Match(about, @"\{\s*(!?)\s*(\w+)\s*\}");
                about = Regex.Replace(about, @"\{[^}]*\}", "").Trim();
                var limits = Regex.Match(about, @"^\[([^\]]*)\]\s*");
                yield return new(Regex.Replace(m.Groups["type"].Value, @"\s", ""), m.Groups["name"].Value, m.Groups["value"].Value.Trim(), about[limits.Length..].Trim(),
                                 limits.Success ? limits.Groups[1].Value.Split(',').Select(v => v.Trim()).ToArray() : Array.Empty<string>(), when.Groups[2].Value, when.Groups[1].Value == "!");
            }
        }

        readonly object _script;
        readonly Func<IEffectEnvironment2> _around;
        readonly List<(Line Line, FieldInfo Field)> _all = new();
        internal readonly string Text;
        internal readonly uint Seed = unchecked((uint)Environment.TickCount * 2654435761u);
        internal uint Turn;                             // the seed after the "new random numbers" button
        internal ScriptSettings(object script, Func<IEffectEnvironment2> around)
        {
            _script = script; _around = around;
            using var read = new StreamReader(script.GetType().Assembly.GetManifestResourceStream("script"));
            Text = Regex.Replace(read.ReadToEnd(), @"^[\s\S]*?\n#line 1 [^\n]*\n", "");
            foreach (var line in Lines(Text))
                if (script.GetType().GetField(line.Name, BindingFlags.Instance | BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public) is { } field) _all.Add((line, field));
            Turn = Hash(Seed);
        }
        internal static uint Hash(uint v) { uint s = v * 747796405u + 2891336453u, w = (s >> (int)((s >> 28) + 4) ^ s) * 277803737u; return w >> 22 ^ w; }
        internal bool Says(string words) => Regex.IsMatch(Text, @"^\s*//[ \t-]*" + words, RegexOptions.IgnoreCase | RegexOptions.Multiline);

        static bool Colour(Type t) => t == typeof(ColorBgra) || t == typeof(ManagedColor) || t == typeof(ColorBgra32) || t == typeof(SrgbColorA) || t == typeof(Color);
        static ColorBgra Plain(object c) => c switch { ColorBgra b => b, ColorBgra32 n => n, Color d => ColorBgra.FromBgra(d.B, d.G, d.R, d.A), SrgbColorA s => (ColorBgra32)s, ManagedColor m => Of(m), _ => ColorBgra.Black };
        internal static ColorBgra Of(ManagedColor m) { var c = m.Get(m.ColorContext); return ColorBgra.FromBgra(Byte(c.B), Byte(c.G), Byte(c.R), Byte(c.A)); }
        static byte Byte(float v) => (byte)Math.Clamp(MathF.Round(v * 255), 0, 255);
        static bool Blends(Type t) => t == typeof(LayerBlendMode) || typeof(BinaryPixelOp).IsAssignableFrom(t) || t == typeof(CompositionOp);

        string Kind(Line line, FieldInfo field)
        {
            var type = field.FieldType;
            string said = line.Type.Split('.').Last(), first = line.Limits.FirstOrDefault() ?? "";
            if (said == "LabelComment") return "label";
            if (said == "LayerControl") return "layer";
            if (type == typeof(Uri)) return "link";
            if (said == "FontFamily" || type == typeof(FontFamily)) return "font";
            if (type == typeof(string)) return said == "FolderControl" ? "folder" : said == "FilenameControl" || first != "" && !char.IsDigit(first[0]) ? "file" : said == "MultiLineTextboxControl" || first == "1" && line.Limits.Length > 1 ? "lines" : "text";
            if (Colour(type)) return "color";
            if (Blends(type)) return "blend";
            if (type.IsEnum) return "enum";
            if (type == typeof(bool)) return "bool";
            if (type == typeof(byte) && (said == "ReseedButtonControl" || line.Parts.Length < 2 && first == "255")) return "seed";
            if (type == typeof(byte) && (said == "RadioButtonControl" || first == "1" && line.Limits.Length == 1)) return "radio";
            if (type == typeof(byte) && line.Parts.Length > 1) return "list";
            if (type == typeof(double) || type == typeof(float) || type == typeof(decimal)) return said == "AngleControl" || line.Limit(0, 0) == -180 && line.Limit(1, 0) == 180 ? "angle" : "double";
            if (type == typeof(Vector2Double) || type == typeof(Pair<double, double>)) return "point";
            if (type == typeof(Vector3Double) || type == typeof(Tuple<double, double, double>)) return "ball";
            return type.IsPrimitive ? "int" : "";
        }

        static string[] Fonts() { using var all = new System.Drawing.Text.InstalledFontCollection(); return all.Families.Select(f => f.Name).ToArray(); }

        internal PropertyCollection Make()
        {
            var props = new List<Property>();
            var rules = new List<PropertyCollectionRule>();
            foreach (var (line, field) in _all)
            {
                object usual = field.GetValue(_script);
                string name = line.Name, kind = Kind(line, field);
                double Near(double v, double low, double high) => Math.Clamp(v, low, high);
                switch (kind)
                {
                    case "label": case "folder": case "file": props.Add(new StringProperty(name, kind == "label" ? "" : usual as string ?? "")); break;
                    case "text": case "lines": props.Add(new StringProperty(name, usual as string ?? "", (int)Math.Max(1, line.Limit(line.Limits.Length - 1, kind == "text" ? 255 : 32767)))); break;
                    case "link": props.Add(new UriProperty(name, usual as Uri ?? new Uri("about:blank"))); break;
                    case "bool": props.Add(new BooleanProperty(name, usual is true)); break;
                    case "seed": props.Add(new Int32Property(name, Convert.ToInt32(usual), 0, 255)); break;
                    case "color":
                    {
                        var wish = line.Limits.FirstOrDefault() ?? "";
                        var c = wish.StartsWith("PrimaryColor") ? _around().PrimaryColor is { } p ? Of(p) : default : wish.StartsWith("SecondaryColor") ? _around().SecondaryColor is { } s ? Of(s) : default : Plain(usual);
                        props.Add(wish.Contains('?') ? new Int32Property(name, unchecked((int)c.Bgra), int.MinValue, int.MaxValue) : new Int32Property(name, (int)(c.Bgra & 0xffffff), 0, 0xffffff));
                        break;
                    }
                    case "angle": case "double":
                    {
                        double low = line.Limit(0, kind == "angle" ? -180 : 0), high = line.Limit(1, kind == "angle" ? 180 : 100);
                        props.Add(new DoubleProperty(name, Near(Convert.ToDouble(usual), low, Math.Max(low, high)), low, Math.Max(low, high)));
                        break;
                    }
                    case "int":
                    {
                        int low = (int)line.Limit(0, 0), high = Math.Max(low, (int)line.Limit(1, 100));
                        props.Add(new Int32Property(name, (int)Near(Convert.ToInt32(usual), low, high), low, high));
                        break;
                    }
                    case "point":
                    {
                        var at = usual is Pair<double, double> p ? p : Pair.Create(((Vector2Double)usual).X, ((Vector2Double)usual).Y);
                        props.Add(new DoubleVectorProperty(name, Pair.Create(Near(at.First, -1, 1), Near(at.Second, -1, 1)), Pair.Create(-1.0, -1.0), Pair.Create(1.0, 1.0)));
                        break;
                    }
                    case "ball": props.Add(new DoubleVector3Property(name, Tuple.Create(0.0, 0.0, 0.0), Tuple.Create(-180.0, -180.0, 0.0), Tuple.Create(180.0, 180.0, 90.0))); break;
                    case "radio": case "list": case "enum": case "blend": case "font": case "layer":
                    {
                        var values = kind switch
                        {
                            "enum" => Enum.GetValues(field.FieldType).Cast<object>().Distinct().ToArray(), "blend" => Enum.GetValues<LayerBlendMode>().Cast<object>().ToArray(), "font" => Fonts(),
                            "layer" => Enumerable.Range(0, _around().Document.Layers.Count).Reverse().Cast<object>().ToArray(), _ => Enumerable.Range(0, Math.Max(1, line.Parts.Length - 1)).Cast<object>().ToArray(),
                        };
                        object now = kind switch
                        {
                            "blend" => Regex.Match(line.Value, @"(\w+?)(BlendOp\b[^.]*)?\)?$") is { Success: true } m && Enum.TryParse<LayerBlendMode>(m.Groups[1].Value, out var mode) ? mode : LayerBlendMode.Normal,
                            "font" => usual is string s && s != "" ? s : (usual as FontFamily)?.Name ?? "Arial", "layer" => _around().SourceLayerIndex, "enum" => usual, _ => Convert.ToInt32(usual),
                        };
                        props.Add(new StaticListChoiceProperty(name, values, Math.Max(0, Array.IndexOf(values, now))));
                        break;
                    }
                }
            }
            foreach (var (line, _) in _all)             // (one that only counts with another one switched on)
            {
                var source = props.FirstOrDefault(p => p.Name == line.When);
                if (source == null || line.When == line.Name || props.All(p => p.Name != line.Name)) continue;
                object off = source switch
                {
                    BooleanProperty => false, DoubleProperty => 0.0, StringProperty => "", DoubleVectorProperty => Pair.Create(0.0, 0.0), DoubleVector3Property => Tuple.Create(0.0, 0.0, 0.0), StaticListChoiceProperty list => list.ValueChoices[0], _ => 0,
                };
                rules.Add(new ReadOnlyBoundToNameValuesRule(line.Name, line.Not, ((object)line.When, off)));
            }
            return new PropertyCollection(props, rules);
        }

        internal ControlInfo Window(PropertyCollection props)
        {
            var panel = ControlInfo.CreateDefaultConfigUI(props);
            foreach (var (line, field) in _all)
            {
                var kind = Kind(line, field);
                void Set(ControlInfoPropertyNames what, object to) => panel.SetPropertyControlValue(line.Name, what, to);
                void As(PropertyControlType type) => panel.SetPropertyControlType(line.Name, type);
                var control = panel.FindControlForPropertyName(line.Name);
                if (control == null) continue;
                bool inside = kind is "bool" or "seed" or "link" or "label" or "layer";
                Set(ControlInfoPropertyNames.DisplayName, inside ? "" : line.Title);
                if (inside) Set(kind == "seed" ? ControlInfoPropertyNames.ButtonText : ControlInfoPropertyNames.Description, kind == "label" ? field.GetValue(_script) as string ?? "" : line.Title);
                switch (kind)
                {
                    case "label": As(PropertyControlType.Label); break;
                    case "folder": As(PropertyControlType.FolderChooser); break;
                    case "file":
                        As(PropertyControlType.FileChooser);
                        Set(ControlInfoPropertyNames.FileTypes, string.Join("|", line.Limits).Split('|').Select(t => t.Trim().TrimStart('.', '*')).Where(t => t != "").ToArray());
                        Set(ControlInfoPropertyNames.AllowAllFiles, true);
                        break;
                    case "lines": Set(ControlInfoPropertyNames.Multiline, true); break;
                    case "seed": As(PropertyControlType.IncrementButton); break;
                    case "color": As(PropertyControlType.ColorWheel); break;
                    case "angle": As(PropertyControlType.AngleChooser); Set(ControlInfoPropertyNames.DecimalPlaces, 3); break;
                    case "double": if (line.Limit(1, 100) < 1000) Set(ControlInfoPropertyNames.DecimalPlaces, 3); break;
                    case "point": Set(ControlInfoPropertyNames.DecimalPlaces, 3); break;
                    case "ball": As(PropertyControlType.RollBallAndSliders); Set(ControlInfoPropertyNames.DecimalPlaces, 3); break;
                    case "radio": case "list":
                        if (kind == "radio") As(PropertyControlType.RadioButton);
                        for (int i = 1; i < line.Parts.Length; i++) control.SetValueDisplayName(i - 1, line.Parts[i]);
                        break;
                    case "enum": case "blend":
                        var values = ((StaticListChoiceProperty)props[line.Name]).ValueChoices;
                        for (int i = 0; i < values.Length; i++) control.SetValueDisplayName(values[i], kind == "enum" && i + 1 < line.Parts.Length ? line.Parts[i + 1] : Regex.Replace(values[i].ToString(), "(?<=[a-z])(?=[A-Z])", " "));
                        break;
                    case "layer":
                        for (int i = 0; i < _around().Document.Layers.Count; i++) control.SetValueDisplayName(i, _around().Document.Layers[i].Name);
                        break;
                }
            }
            return panel;
        }

        // What was chosen, into the fields of the script.
        internal void Fill(PropertyBasedEffectConfigToken token)
        {
            foreach (var (line, field) in _all)
            {
                if (token.GetProperty(line.Name) is not { } property) continue;
                object value = property.Value;
                var type = field.FieldType;
                switch (Kind(line, field))
                {
                    case "label": case "link": case "": continue;
                    case "color":
                        var c = ColorBgra.FromUInt32(unchecked((uint)(int)value));
                        if (property is Int32Property { MinValue: 0 }) c.A = 255;
                        value = type == typeof(ColorBgra) ? c : type == typeof(ManagedColor) ? ManagedColor.Create((SrgbColorA)(ColorBgra32)c) : type == typeof(SrgbColorA) ? (SrgbColorA)(ColorBgra32)c : type == typeof(Color) ? c.ToColor() : (ColorBgra32)c;
                        break;
                    case "point": { var p = (Pair<double, double>)value; if (type == typeof(Vector2Double)) value = new Vector2Double(p.First, p.Second); break; }
                    case "ball": { var t = (Tuple<double, double, double>)value; if (type == typeof(Vector3Double)) value = new Vector3Double(t.Item1, t.Item2, t.Item3); break; }
                    case "blend": if (type != typeof(LayerBlendMode)) value = typeof(UserBlendOp).IsAssignableFrom(type) ? UserBlendOps.CreateBlendOp(UserBlendOps.FromLayerBlendMode((LayerBlendMode)value)) : LayerBlendModeUtil.CreateCompositionOp((LayerBlendMode)value); break;
                    case "font": if (type == typeof(FontFamily)) value = new FontFamily((string)value); break;
                    case "seed": Turn = Hash(unchecked(Seed + (uint)(int)value)); value = Convert.ChangeType(value, type); break;
                    case "enum": case "bool": case "text": case "lines": case "file": case "folder": break;
                    default: value = Convert.ChangeType(value, type, CultureInfo.InvariantCulture); break;
                }
                field.SetValue(field.IsStatic ? null : _script, value);
            }
        }
    }

    // Random numbers as functions: the same seed gives the same ones, whatever part of the picture is drawn first.
    public static class ScriptNumbers
    {
        static uint Both(uint a, uint b) => unchecked((a << 5) + a ^ b);
        public static uint InitializeSeed(uint seed, float x, float y) => Both(seed, Both(Hash(Unsafe.As<float, uint>(ref x)), Hash(Unsafe.As<float, uint>(ref y))));
        public static uint InitializeSeed(uint seed, Point2Int32 at) => Both(seed, Both(Hash(unchecked((uint)at.X)), Hash(unchecked((uint)at.Y))));
        public static uint Hash(uint input) => ScriptSettings.Hash(input);
        public static float NextFloat(ref uint seed) => ((seed = Hash(seed)) >> 8) * 5.96046448E-08f;
        public static int NextInt32(ref uint seed) => unchecked((int)(seed = Hash(seed)));
        public static int NextInt32(ref uint seed, int most) => (int)((seed = Hash(seed)) & 0x7fffffff) % most;
        public static int Next(ref uint seed) => NextInt32(ref seed);
        public static int Next(ref uint seed, int most) => NextInt32(ref seed, most);
        public static byte NextByte(ref uint seed) => (byte)((seed = Hash(seed)) & 255);
    }

    // --------------------------------------------------------------------------------------- the four kinds of scripts
    public abstract class ClassicScript : PropertyBasedEffect
    {
        readonly ScriptSettings _settings;
        ThreadLocal<Random> _random = new();
        int _told;
        static EffectOptions Wishes(bool asks) => new() { Flags = asks ? EffectFlags.Configurable : EffectFlags.None };
        protected ClassicScript(string name, string menu, bool asks) : base(name, (Image)null, menu == "" ? null : menu, Wishes(asks))
        {
            _settings = new(this, () => EnvironmentParameters);
            if (_settings.Says(@"Force\s*Single\s*Threaded")) Options.Flags |= EffectFlags.SingleThreaded;
            if (_settings.Says(@"Force\s*(Single\s*Render\s*Call|ROI)")) Options.RenderingSchedule = EffectRenderingSchedule.None;
        }
        protected uint RandomNumberInstanceSeed => _settings.Seed;
        protected uint RandomNumberRenderSeed => _settings.Turn;
        protected Random ScriptRandom => _random.Value ??= new Random(unchecked((int)_settings.Turn + Interlocked.Increment(ref _told)));
        protected static class RandomNumber
        {
            public static uint InitializeSeed(uint seed, float x, float y) => ScriptNumbers.InitializeSeed(seed, x, y);
            public static uint InitializeSeed(uint seed, Point2Int32 at) => ScriptNumbers.InitializeSeed(seed, at);
            public static uint Hash(uint input) => ScriptSettings.Hash(input);
            public static float NextFloat(ref uint seed) => ScriptNumbers.NextFloat(ref seed);
            public static int NextInt32(ref uint seed) => ScriptNumbers.NextInt32(ref seed);
            public static int NextInt32(ref uint seed, int most) => ScriptNumbers.NextInt32(ref seed, most);
            public static int Next(ref uint seed) => ScriptNumbers.NextInt32(ref seed);
            public static int Next(ref uint seed, int most) => ScriptNumbers.NextInt32(ref seed, most);
            public static byte NextByte(ref uint seed) => ScriptNumbers.NextByte(ref seed);
        }
        protected abstract void ScriptRender(Surface dst, Surface src, Rectangle rect);
        protected virtual void ScriptBegin(Surface dst, Surface src) { }
        protected override PropertyCollection OnCreatePropertyCollection() => _settings.Make();
        protected override ControlInfo OnCreateConfigUI(PropertyCollection props) => _settings.Window(props);
        protected override void OnSetRenderInfo(PropertyBasedEffectConfigToken token, RenderArgs dst, RenderArgs src)
        {
            _settings.Fill(token);
            _random = new();
            ScriptBegin(dst.Surface, src.Surface);
            base.OnSetRenderInfo(token, dst, src);
        }
        protected override void OnRender(Rectangle[] rects, int start, int length)
        {
            for (int i = start; i < start + length && !IsCancelRequested; i++) ScriptRender(DstArgs.Surface, SrcArgs.Surface, rects[i]);
        }
    }

    public abstract class BitmapScript : PropertyBasedBitmapEffect
    {
        readonly ScriptSettings _settings;
        ThreadLocal<Random> _random = new();
        int _told;
        protected BitmapScript(string name, string menu, bool asks) : base(name, (Image)null, menu == "" ? null : menu, BitmapEffectOptions.Create() with { IsConfigurable = asks }) => _settings = new(this, () => Environment);
        protected uint RandomNumberInstanceSeed => _settings.Seed;
        protected uint RandomNumberRenderSeed => _settings.Turn;
        protected Random ScriptRandom => _random.Value ??= new Random(unchecked((int)_settings.Turn + Interlocked.Increment(ref _told)));
        protected static class RandomNumber
        {
            public static uint InitializeSeed(uint seed, float x, float y) => ScriptNumbers.InitializeSeed(seed, x, y);
            public static uint InitializeSeed(uint seed, Point2Int32 at) => ScriptNumbers.InitializeSeed(seed, at);
            public static uint Hash(uint input) => ScriptSettings.Hash(input);
            public static float NextFloat(ref uint seed) => ScriptNumbers.NextFloat(ref seed);
            public static int NextInt32(ref uint seed) => ScriptNumbers.NextInt32(ref seed);
            public static int NextInt32(ref uint seed, int most) => ScriptNumbers.NextInt32(ref seed, most);
            public static int Next(ref uint seed) => ScriptNumbers.NextInt32(ref seed);
            public static int Next(ref uint seed, int most) => ScriptNumbers.NextInt32(ref seed, most);
            public static byte NextByte(ref uint seed) => ScriptNumbers.NextByte(ref seed);
        }
        protected override PropertyCollection OnCreatePropertyCollection() => _settings.Make();
        protected override ControlInfo OnCreateConfigUI(PropertyCollection props) => _settings.Window(props);
        protected override void OnInitializeRenderInfo(IBitmapEffectRenderInfo info)
        {
            if (_settings.Says(@"Force\s*Single\s*Threaded")) info.Flags |= BitmapEffectRenderingFlags.SingleThreaded;
            if (_settings.Says(@"Force\s*(Single\s*Render\s*Call|ROI)")) info.Schedule = BitmapEffectRenderingSchedule.None;
            base.OnInitializeRenderInfo(info);
        }
        protected override void OnSetToken(PropertyBasedEffectConfigToken token) { _settings.Fill(token); _random = new(); base.OnSetToken(token); }
    }

    public abstract class GpuScript : PropertyBasedGpuImageEffect
    {
        readonly ScriptSettings _settings;
        protected GpuScript(string name, string menu, bool asks) : base(name, (Image)null, menu == "" ? null : menu, GpuImageEffectOptions.Create() with { IsConfigurable = asks }) => _settings = new(this, () => Environment);
        protected override PropertyCollection OnCreatePropertyCollection() => _settings.Make();
        protected override ControlInfo OnCreateConfigUI(PropertyCollection props) => _settings.Window(props);
        protected override void OnInitializeRenderInfo(IGpuImageEffectRenderInfo info) { Begin(_settings, info); base.OnInitializeRenderInfo(info); }
        internal static void Begin(ScriptSettings settings, IGpuEffectRenderInfo info)
        {
            info.InputAlphaMode = info.OutputAlphaMode = settings.Says(@"Force\s*Straight\s*Alpha") ? GpuEffectAlphaMode.Straight : GpuEffectAlphaMode.Premultiplied;
            info.ColorContext = settings.Says(@"Force\s*Working\s*Space(?!\s*Linear)") ? GpuEffectColorContext.WorkingSpace : GpuEffectColorContext.WorkingSpaceLinear;
        }
        protected override void OnSetToken(PropertyBasedEffectConfigToken token) { _settings.Fill(token); base.OnSetToken(token); }
    }

    public abstract class DrawScript : PropertyBasedGpuDrawingEffect
    {
        readonly ScriptSettings _settings;
        protected DrawScript(string name, string menu, bool asks) : base(name, (Image)null, menu == "" ? null : menu, GpuDrawingEffectOptions.Create() with { IsConfigurable = asks }) => _settings = new(this, () => Environment);
        protected override PropertyCollection OnCreatePropertyCollection() => _settings.Make();
        protected override ControlInfo OnCreateConfigUI(PropertyCollection props) => _settings.Window(props);
        protected override void OnInitializeRenderInfo(IGpuDrawingEffectRenderInfo info) { GpuScript.Begin(_settings, info); base.OnInitializeRenderInfo(info); }
        protected override void OnSetToken(PropertyBasedEffectConfigToken token) { _settings.Fill(token); base.OnSetToken(token); }
    }
}
