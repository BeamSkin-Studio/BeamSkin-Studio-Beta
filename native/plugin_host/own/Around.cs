// Services, layers, file types and the words that the parts taken over ask for.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using PaintDotNet.AppModel;
using PaintDotNet.Clipboard;
using PaintDotNet.ComponentModel;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Clipboard
{
    public interface IClipboard { IClipboardTransaction Open(IntPtr hwnd); }
    public interface IClipboardTransaction : IDisposable { IClipboard Clipboard { get; } void Empty(); }
    public static class ClipboardExtensions
    {
        public static IClipboardTransaction TryOpen(this IClipboard c, IntPtr hwnd) { try { return c.Open(hwnd); } catch { return null; } }
        public static void SetText(this IClipboard c, string text) => System.Windows.Forms.Clipboard.SetText(text);
        public static bool ContainsText(this IClipboard c) => System.Windows.Forms.Clipboard.ContainsText();
        public static string TryGetText(this IClipboard c) => ContainsText(c) ? System.Windows.Forms.Clipboard.GetText() : null;
        public static bool ContainsImage(this IClipboard c) => System.Windows.Forms.Clipboard.ContainsImage();
        public static Surface TryGetSurface(this IClipboard c)
        {
            using var image = System.Windows.Forms.Clipboard.GetImage();
            if (image == null) return null;
            using var plain = new Bitmap(image);
            return Surface.CopyFromBitmap(plain);
        }
    }
    public static class ClipboardTransactionExtensions
    {
        public static void AddText(this IClipboardTransaction t, string text) => System.Windows.Forms.Clipboard.SetText(text);
        public static string TryGetText(this IClipboardTransaction t) => t.Clipboard.TryGetText();
        public static bool ContainsText(this IClipboardTransaction t) => t.Clipboard.ContainsText();
    }
}

namespace PaintDotNet.AppModel
{
    public enum AppInstallType { Classic, Portable, Appx }
    [Flags] public enum ExceptionDetailOptions { Default = 0, ExcludeDiagnostics = 1 }
    public interface IAppInfoService { Version AppVersion { get; } AppInstallType InstallType { get; } string InstallDirectory { get; } string UserDataDirectory { get; } }
    public interface IUserFilesService { string UserFilesPath { get; } string TryGetUserFilesPath(); }
    public interface IPalettesService { IReadOnlyList<ColorBgra> DefaultPalette { get; } IReadOnlyList<ColorBgra> CurrentPalette { get; } }
    public interface IShellService { bool LaunchUrl(IWin32Window owner, string url); bool LaunchFolder(IWin32Window owner, string folderPath); bool LaunchFolderAndSelectFile(IWin32Window owner, string filePath); }
    public interface IExceptionDialogService
    {
        void ShowErrorDialog(IWin32Window owner, Exception exception, ExceptionDetailOptions options);
        void ShowErrorDialog(IWin32Window owner, string message, Exception exception, ExceptionDetailOptions options);
        void ShowErrorDialog(IWin32Window owner, string message, string detailsText);
    }
    public interface IClipboardService : IClipboard { }
    public static class ServiceProviderExtensions
    {
        public static T GetService<T>(IServiceProvider from) where T : class => (T)from?.GetService(typeof(T));
        public static void AssertService<T>(IServiceProvider from) where T : class { }
    }

    // What the Skin Maker offers to an effect.
    sealed partial class Offered : IServiceProvider, IAppInfoService, IUserFilesService, IPalettesService, IShellService, IExceptionDialogService, IClipboardService, IClipboardTransaction, Effects.IEffectsService
    {
        IReadOnlyList<Effects.IEffectInfo> Effects.IEffectsService.EffectInfos => Effects.Known.All.Value;
        internal static string Folder;
        internal static ColorBgra[] Palette = Array.Empty<ColorBgra>();
        public object GetService(Type type) => type.IsInstanceOfType(this) ? this : type == typeof(DirectWrite.IDirectWriteFactory) ? DirectWrite.DirectWriteFactory.CreateRef() : type == typeof(IImagingFactory) ? ImagingFactory.CreateRef() : type == typeof(Direct2D1.IDirect2DFactory) ? Direct2D1.Direct2DFactory.Create() : null;
        public Version AppVersion => new(5, 1, 0, 0);
        public AppInstallType InstallType => AppInstallType.Portable;
        public string InstallDirectory => Folder;
        public string UserDataDirectory => Folder;
        public string UserFilesPath => Folder;
        public string TryGetUserFilesPath() => Folder;
        public IReadOnlyList<ColorBgra> DefaultPalette => Usual;
        public IReadOnlyList<ColorBgra> CurrentPalette => Palette.Length > 0 ? Palette : Usual;
        static readonly ColorBgra[] Usual = Enumerable.Range(0, 96).Select(i =>
        {
            if (i < 8) return ColorBgra.FromBgra((byte)(i * 255 / 7), (byte)(i * 255 / 7), (byte)(i * 255 / 7), 255);
            var c = new ColorHsv96Float((i - 8) % 11 * 360f / 11, (i - 8) / 11 < 4 ? 100 : 100 - 22 * ((i - 8) / 11 - 3), (i - 8) / 11 < 4 ? 25 + 25 * ((i - 8) / 11) : 100).ToRgb();
            return ColorBgra.FromBgra((byte)(c.B * 255), (byte)(c.G * 255), (byte)(c.R * 255), 255);
        }).ToArray();
        // (only pages of the web: a plugin cannot start a program this way)
        public bool LaunchUrl(IWin32Window owner, string url) => SystemLayer.Tracing.Open(url);
        public bool LaunchFolder(IWin32Window owner, string folder) { if (!Directory.Exists(folder)) return false; Process.Start("explorer.exe", "\"" + folder + "\""); return true; }
        public bool LaunchFolderAndSelectFile(IWin32Window owner, string file) => LaunchFolder(owner, Path.GetDirectoryName(file));
        public void ShowErrorDialog(IWin32Window owner, Exception e, ExceptionDetailOptions o) => ShowErrorDialog(owner, e.Message, (string)null);
        public void ShowErrorDialog(IWin32Window owner, string message, Exception e, ExceptionDetailOptions o) => ShowErrorDialog(owner, message + "\n\n" + e.Message, (string)null);
        public void ShowErrorDialog(IWin32Window owner, string message, string details) => MessageBox.Show(owner, message, "Plugin", MessageBoxButtons.OK, MessageBoxIcon.Error);
        public IClipboardTransaction Open(IntPtr hwnd) => this;
        public IClipboard Clipboard => this;
        public void Empty() => System.Windows.Forms.Clipboard.Clear();
        public void Dispose() { }
    }
}

namespace PaintDotNet
{
    public sealed class PluginSupportInfo
    {
        sealed class Found : IPluginSupportInfo { public string DisplayName { get; init; } public string Author { get; init; } public string Copyright { get; init; } public Version Version { get; init; } public Uri WebsiteUri { get; init; } }
        public static IPluginSupportInfo GetPluginSupportInfo(Type type)
        {
            try { if (type.GetCustomAttribute<PluginSupportInfoAttribute>() is { } mine) return mine; } catch { }
            return GetPluginSupportInfo(type.Assembly);
        }
        public static IPluginSupportInfo GetPluginSupportInfo(object of) => GetPluginSupportInfo(of.GetType());
        public static IPluginSupportInfo GetPluginSupportInfo(Assembly assembly)
        {
            try { if (assembly.GetCustomAttribute<PluginSupportInfoAttribute>() is { } all) return all; } catch { }
            string Of<T>(Func<T, string> what) where T : Attribute { try { return assembly.GetCustomAttribute<T>() is { } a ? what(a) : ""; } catch { return ""; } }
            var copyright = Of<AssemblyCopyrightAttribute>(a => a.Copyright);
            return new Found { DisplayName = Of<AssemblyTitleAttribute>(a => a.Title), Author = Of<AssemblyCompanyAttribute>(a => a.Company) is { Length: > 0 } company ? company : copyright, Copyright = copyright, Version = assembly.GetName().Version };
        }
    }

    [AttributeUsage(AttributeTargets.Class | AttributeTargets.Assembly, AllowMultiple = false)]
    public class PluginSupportInfoAttribute : Attribute, IPluginSupportInfo
    {
        IPluginSupportInfo _from;
        string _name, _author, _copyright;
        Version _version;
        Uri _site;
        public PluginSupportInfoAttribute() { }
        public PluginSupportInfoAttribute(Type type) { try { _from = Activator.CreateInstance(type) as IPluginSupportInfo; } catch { } }
        public PluginSupportInfoAttribute(string displayName, string author, string copyright, Version version, Uri websiteUri) { _name = displayName; _author = author; _copyright = copyright; _version = version; _site = websiteUri; }
        public string DisplayName { get => _name ?? _from?.DisplayName ?? ""; set => _name = value; }
        public string Author { get => _author ?? _from?.Author ?? ""; set => _author = value; }
        public string Copyright { get => _copyright ?? _from?.Copyright ?? ""; set => _copyright = value; }
        public Version Version { get => _version ?? _from?.Version; set => _version = value; }
        public Uri WebsiteUri { get => _site ?? _from?.WebsiteUri; set => _site = value; }
    }
    [AttributeUsage(AttributeTargets.Class | AttributeTargets.Assembly, AllowMultiple = false)]
    public sealed class PluginSupportInfoAttribute<T> : PluginSupportInfoAttribute where T : class, new() { public PluginSupportInfoAttribute() : base(typeof(T)) { } }

    public enum LayerBlendMode { Normal, Multiply, Additive, ColorBurn, ColorDodge, Reflect, Glow, Overlay, Difference, Negation, Lighten, Darken, Screen, Xor }

    public static class LayerBlendModeUtil
    {
        public static CompositionOp CreateCompositionOp(this LayerBlendMode blendMode, byte opacity = 255) => new BlendCompositionOp((UserBlendOp)Activator.CreateInstance(UserBlendOps.FromLayerBlendMode(blendMode)), opacity);
        sealed class BlendCompositionOp : CompositionOp
        {
            readonly UserBlendOp _as;
            readonly UserBlendOp _it;
            public BlendCompositionOp(UserBlendOp it, int opacity) { _as = it; _it = opacity == 255 ? it : it.CreateWithOpacity(opacity); }
            public override ColorBgra Apply(ColorBgra lhs, ColorBgra rhs) => _it.Apply(lhs, rhs);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* lhs, ColorBgra* rhs, int length) => _it.Apply(dst, lhs, rhs, length);
            public override CompositionOp CreateWithOpacity(int opacity) => new BlendCompositionOp(_as, opacity);
        }
    }

    public static class PdnInfo
    {
        public static string GetBareProductName() => "Plugin";
        public static bool IsFinalBuild => true;
        public static void OpenUrl(IWin32Window owner, string url) => SystemLayer.Tracing.Open(url);
        public static Version GetVersion() => new(5, 1, 0, 0);
    }

    // The few words that ready-made effects and controls ask for, by their key.
    public static class PdnResources
    {
        static readonly Dictionary<string, string> _words = new()
        {
            ["Form.OkButton.Text"] = "OK", ["Form.CancelButton.Text"] = "Cancel", ["HistogramControl.Luminosity"] = "Luminosity",
            ["Effects.Blurring.Submenu.Name"] = "Blurs",
        };
        public static string GetString(string key)
        {
            if (_words.TryGetValue(key, out var word)) return word;
            var parts = key.Split('.');
            var last = parts.LastOrDefault(p => p is not ("Name" or "Text" or "DisplayName" or "Description")) ?? key;
            return string.Concat(last.Select((c, i) => i > 0 && char.IsUpper(c) && !char.IsUpper(last[i - 1]) ? " " + c : c.ToString()));
        }
        static readonly ImageResource _none = ImageResource.FromImage(new Bitmap(16, 16));
        public static ImageResource GetImageResource(string name) => _none;
        public static ImageResource GetImageResource2(string name) => _none;
        public static Stream GetResourceStream(string name) => null;
        public static System.Globalization.CultureInfo Culture => System.Globalization.CultureInfo.CurrentUICulture;
    }
}

namespace PaintDotNet.Rendering
{
    public abstract class CompositionOp : BinaryPixelOp { public abstract CompositionOp CreateWithOpacity(int opacity); }
}

namespace PaintDotNet.SystemLayer
{
    public static class Tracing
    {
        public static void Ping(string text) => Console.Error.WriteLine(text);
        public static void Enter() { }
        public static void Leave() { }
        public static void LogFeature(string text) { }
        internal static bool Open(string url)
        {
            if (!Uri.TryCreate(url, UriKind.Absolute, out var uri) || uri.Scheme != "http" && uri.Scheme != "https") return false;
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true });
            return true;
        }
    }

    public static unsafe class Memory
    {
        public static void Copy(void* dst, void* src, ulong length) => Buffer.MemoryCopy(src, dst, length, length);
        public static void SetToZero(void* dst, ulong length) => NativeMemory.Clear(dst, (nuint)length);
        public static IntPtr Allocate(ulong bytes) => (IntPtr)NativeMemory.Alloc((nuint)bytes);
        public static IntPtr AllocateLarge(ulong bytes) => (IntPtr)NativeMemory.Alloc((nuint)bytes);
        public static void Free(IntPtr at) => NativeMemory.Free((void*)at);
        public static void FreeLarge(IntPtr at) => NativeMemory.Free((void*)at);
    }

    public static class Processor { public static int LogicalCpuCount => Environment.ProcessorCount; }

    public static class PdnGraphics
    {
        [StructLayout(LayoutKind.Sequential)] struct Header { public uint Size, Kind, Count, Bytes; public int Left, Top, Right, Bottom; }
        [DllImport("gdi32.dll")] static extern int GetRegionData(IntPtr region, int count, IntPtr data);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr it);
        // The rectangles that a region consists of.
        public static unsafe void GetRegionScans(Region region, out Rectangle[] scans, out int area)
        {
            using var none = new Bitmap(1, 1);
            using var g = Graphics.FromImage(none);
            scans = Array.Empty<Rectangle>(); area = 0;
            if (region.IsEmpty(g)) return;
            var handle = region.GetHrgn(g);
            try
            {
                int bytes = GetRegionData(handle, 0, IntPtr.Zero);
                if (bytes <= 0) return;
                var data = new byte[bytes];
                fixed (byte* p = data)
                {
                    GetRegionData(handle, bytes, (IntPtr)p);
                    var header = (Header*)p;
                    var r = (int*)(p + header->Size);
                    scans = new Rectangle[header->Count];
                    for (int i = 0; i < scans.Length; i++, r += 4) { scans[i] = Rectangle.FromLTRB(r[0], r[1], r[2], r[3]); area += scans[i].Width * scans[i].Height; }
                }
            }
            finally { DeleteObject(handle); }
        }
    }
}
