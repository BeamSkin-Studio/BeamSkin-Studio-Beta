// The rest of what an effect can ask its program for, besides what is in Around.cs.
using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet
{
    public interface IArrayPoolBuffer<T> : IDisposable, IReadOnlyList<T>
    {
        T[] Array { get; }
        int RequestedLength { get; }
        Span<T> AsSpan();
        void EnsureCapacity(int minRequestedLength, bool maintainContents = true);
        void SetRequestedLength(int newRequestedLength, bool maintainContents);
    }
    sealed class PoolBuffer<T> : IArrayPoolBuffer<T>
    {
        static readonly System.Buffers.ArrayPool<T> _pool = System.Buffers.ArrayPool<T>.Shared;
        readonly bool _clear;
        public PoolBuffer(int length, bool clear) { Array = _pool.Rent(length); RequestedLength = length; _clear = clear; }
        public T[] Array { get; private set; }
        public int RequestedLength { get; private set; }
        public int Count => RequestedLength;
        public T this[int index] => AsSpan()[index];
        public Span<T> AsSpan() => Array.AsSpan(0, RequestedLength);
        public void EnsureCapacity(int least, bool keep = true) { if (least > RequestedLength) SetRequestedLength(least, keep); }
        public void SetRequestedLength(int length, bool keep)
        {
            if (length > Array.Length)
            {
                var old = Array;
                Array = _pool.Rent(length);
                if (keep) old.AsSpan(0, RequestedLength).CopyTo(Array);
                _pool.Return(old, _clear);
            }
            RequestedLength = length;
        }
        public IEnumerator<T> GetEnumerator() => Array.Take(RequestedLength).GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
        public void Dispose() { if (Array is { } there) { Array = null; RequestedLength = 0; _pool.Return(there, _clear); } }
    }
}

namespace PaintDotNet.Imaging
{
    public interface IManagedColorList : IReadOnlyList<ManagedColor> { IColorContext ColorContext { get; } IReadOnlyList<ColorRgba128Float> GetColors(IColorContext dstColorContext); }
    sealed class ManagedColorList : List<ManagedColor>, IManagedColorList
    {
        public ManagedColorList(IEnumerable<ColorBgra> of) : base(of.Select(c => ManagedColor.Create((SrgbColorA)(ColorBgra32)c))) { }
        public IColorContext ColorContext => this[0].ColorContext;
        public IReadOnlyList<ColorRgba128Float> GetColors(IColorContext to) => this.Select(c => c.Get(to)).ToArray();
    }
}

namespace PaintDotNet.AppModel
{
    public interface IArrayPoolService { IArrayPoolBuffer<T> Rent<T>(int minimumLength); IArrayPoolBuffer<T> Rent<T>(int minimumLength, bool clearArrayOnReturn); }
    public interface ILocalizedEnumValue { Type EnumType { get; } object EnumValue { get; } string LocalizedName { get; } }
    public interface IEnumLocalizer { Type EnumType { get; } ILocalizedEnumValue GetLocalizedEnumValue(object enumValue); IList<ILocalizedEnumValue> GetLocalizedEnumValues(); }
    public interface IEnumLocalizerFactory { IEnumLocalizer Create(Type enumType); }
    public enum PluginType { Effect = 1, FileType = 2, Shape = 3 }
    public readonly struct PluginDirectoryInfo { internal PluginDirectoryInfo(PluginType type, string path) { Type = type; Path = path; } public PluginType Type { get; } public string Path { get; } }
    public interface IFileSystemService { string PerUserAppFilesPath { get; } IEnumerable<string> GetPluginDirectoryRoots(); IEnumerable<PluginDirectoryInfo> GetPluginDirectoryInfos(); }
    public static class FileSystemServiceExtensions
    {
        public static IEnumerable<PluginDirectoryInfo> GetPluginDirectoryInfos(this IFileSystemService service, PluginType type) => service.GetPluginDirectoryInfos().Where(i => i.Type == type);
    }
    public interface ISetting { object DefaultValue { get; } bool IsReadOnly { get; } string Path { get; } object Value { get; set; } Type ValueType { get; } }
    public interface ISetting<TValue> : ISetting { new TValue DefaultValue { get; } new TValue Value { get; set; } }
    public interface IScalarAppSetting<TValue> : ISetting<TValue> { TValue MinValue { get; } TValue MaxValue { get; } }
    public interface ISettingsService { ISetting GetSetting(string path); }
    public static class AppSettingPaths { public static class Effects { public static readonly string DefaultQualityLevel = "Effects/DefaultQualityLevel", DefaultQualityLevelGpu = "Effects/DefaultQualityLevelGpu"; } }
    public interface IUISynchronizationContext { bool IsOnUIThread { get; } void Send(SendOrPostCallback d, object state); void Post(SendOrPostCallback d, object state); }
    public interface IUserPalettesService { IColorContext ColorContext { get; } IManagedColorList Default { get; } IManagedColorList Current { get; } }
    public enum CheckerboardTileSize { Small, Medium }
    public interface ICanvasVisualStyling { SrgbColor BackgroundColor { get; } event EventHandler Changed; }
    public interface ICheckerboardVisualStyling
    {
        SrgbColor Color1 { get; }
        SrgbColor Color2 { get; }
        SizeInt32 GetRepeatingBitmapSize(CheckerboardTileSize tileSize);
        void Render(RegionPtr<ColorBgr32> region, Point2Int32 offset, CheckerboardTileSize tileSize);
    }
    public interface IVisualStylingService { ICanvasVisualStyling Canvas { get; } ICheckerboardVisualStyling Checkerboard { get; } }
    public static class CheckerboardVisualStylingExtensions
    {
        public static void Render(this ICheckerboardVisualStyling service, RegionPtr<ColorBgr32> region, CheckerboardTileSize tileSize) => service.Render(region, default, tileSize);
        public static void Render(this ICheckerboardVisualStyling service, RegionPtr<ColorBgr32> region) => service.Render(region, default, CheckerboardTileSize.Medium);
        public static IBitmapSource<ColorBgr32> CreateBitmapBgr32(this ICheckerboardVisualStyling service, SizeInt32 bitmapSize, CheckerboardTileSize tileSize) => service.CreateBitmapBgr32(bitmapSize, tileSize, default);
        public static IBitmapSource<ColorBgr32> CreateBitmapBgr32(this ICheckerboardVisualStyling service, SizeInt32 bitmapSize, CheckerboardTileSize tileSize, Point2Int32 offset)
        {
            var made = ImagingFactory.CreateRef().CreateBitmap<ColorBgr32>(bitmapSize.Width, bitmapSize.Height);
            using var held = made.Lock(BitmapLockOptions.ReadWrite);
            service.Render(held.AsRegionPtr(), offset, tileSize);
            return made;
        }
    }

    sealed partial class Offered : IArrayPoolService, IEnumLocalizerFactory, IFileSystemService, ISettingsService, IUISynchronizationContext, IUserPalettesService, IVisualStylingService,
                                   ICanvasVisualStyling, ICheckerboardVisualStyling
    {
        public IArrayPoolBuffer<T> Rent<T>(int least) => Rent<T>(least, false);
        public IArrayPoolBuffer<T> Rent<T>(int least, bool clear) => new PoolBuffer<T>(least, clear);

        // (an enum's values as words: ColorBurn is "Color Burn")
        sealed record Word(Type EnumType, object EnumValue, string LocalizedName) : ILocalizedEnumValue;
        sealed record Words(Type EnumType) : IEnumLocalizer
        {
            public ILocalizedEnumValue GetLocalizedEnumValue(object value) => new Word(EnumType, value, Regex.Replace(value.ToString(), "(?<=[a-z0-9])(?=[A-Z])", " "));
            public IList<ILocalizedEnumValue> GetLocalizedEnumValues() => Enum.GetValues(EnumType).Cast<object>().Distinct().Select(GetLocalizedEnumValue).ToArray();
        }
        public IEnumLocalizer Create(Type enumType) => new Words(enumType);

        public string PerUserAppFilesPath => Folder;
        public IEnumerable<string> GetPluginDirectoryRoots() => new[] { Folder };
        public IEnumerable<PluginDirectoryInfo> GetPluginDirectoryInfos() => Array.Empty<PluginDirectoryInfo>();

        // (the only settings that an effect may know: how carefully the picture is scaled)
        sealed class Quality : IScalarAppSetting<int>
        {
            public string Path { get; init; }
            public int DefaultValue => 2;
            public int Value { get => 2; set { } }
            public int MinValue => 1;
            public int MaxValue => 5;
            public bool IsReadOnly => true;
            public Type ValueType => typeof(int);
            object ISetting.DefaultValue => DefaultValue;
            object ISetting.Value { get => Value; set { } }
        }
        public ISetting GetSetting(string path) => path.StartsWith("Effects/DefaultQualityLevel") ? new Quality { Path = path } : throw new KeyNotFoundException(path);

        internal static SynchronizationContext Window;
        internal static Thread WindowThread;
        public bool IsOnUIThread => Thread.CurrentThread == WindowThread;
        public void Send(SendOrPostCallback d, object state) { if (IsOnUIThread) d(state); else Window.Send(d, state); }
        public void Post(SendOrPostCallback d, object state) => Window.Post(d, state);

        IColorContext IUserPalettesService.ColorContext => Default.ColorContext;
        public IManagedColorList Default => new ManagedColorList(DefaultPalette);
        public IManagedColorList Current => new ManagedColorList(CurrentPalette);

        public ICanvasVisualStyling Canvas => this;
        public ICheckerboardVisualStyling Checkerboard => this;
        public SrgbColor BackgroundColor => (SrgbColor)new ColorBgr32(207, 207, 207);
        public event EventHandler Changed { add { } remove { } }
        public SrgbColor Color1 => (SrgbColor)new ColorBgr32(255, 255, 255);
        public SrgbColor Color2 => (SrgbColor)new ColorBgr32(191, 191, 191);
        public SizeInt32 GetRepeatingBitmapSize(CheckerboardTileSize size) => size == CheckerboardTileSize.Small ? new(8, 8) : new(16, 16);
        public void Render(RegionPtr<ColorBgr32> region, Point2Int32 offset, CheckerboardTileSize size)
        {
            int half = size == CheckerboardTileSize.Small ? 4 : 8;
            ColorBgr32 one = new(255, 255, 255), two = new(191, 191, 191);
            for (int y = 0; y < region.Height; y++)
                for (int x = 0; x < region.Width; x++)
                    region[x, y] = (((x + offset.X) / half ^ (y + offset.Y) / half) & 1) == 0 ? one : two;
        }
    }
}

namespace PaintDotNet.Rendering
{
    public enum FunctionInterpolationMode { Point, Linear, Spline }
    public interface IFunctionInterpolator { double Sample(double x); }
    // A curve through points: what lies between two of them.
    public static class FunctionInterpolator
    {
        public static IFunctionInterpolator Create(FunctionInterpolationMode mode, IEnumerable<Point2Double> points) => new Curve(mode, points.Select(p => (p.X, p.Y)));
        public static IFunctionInterpolator Create(FunctionInterpolationMode mode, IEnumerable<KeyValuePair<double, double>> points) => new Curve(mode, points.Select(p => (p.Key, p.Value)));
        public static IFunctionInterpolator Create(FunctionInterpolationMode mode, IEnumerable<Point2Float> points) => new Curve(mode, points.Select(p => ((double)p.X, (double)p.Y)));
        public static IFunctionInterpolator Create(FunctionInterpolationMode mode, IEnumerable<KeyValuePair<float, float>> points) => new Curve(mode, points.Select(p => ((double)p.Key, (double)p.Value)));
        sealed class Curve : IFunctionInterpolator
        {
            readonly FunctionInterpolationMode _mode;
            readonly (double X, double Y)[] _at;
            readonly double[] _bend;                    // the second derivative at each point (a natural spline)
            public Curve(FunctionInterpolationMode mode, IEnumerable<(double X, double Y)> points)
            {
                _mode = mode;
                _at = points.OrderBy(p => p.X).ToArray();
                if (_at.Length == 0) throw new ArgumentException("There are no points");
                int n = _at.Length;
                _bend = new double[n];
                if (mode != FunctionInterpolationMode.Spline || n < 3) return;
                var u = new double[n];
                for (int i = 1; i < n - 1; i++)
                {
                    double wide = _at[i + 1].X - _at[i - 1].X, part = (_at[i].X - _at[i - 1].X) / wide, p = part * _bend[i - 1] + 2;
                    double turn = (_at[i + 1].Y - _at[i].Y) / (_at[i + 1].X - _at[i].X) - (_at[i].Y - _at[i - 1].Y) / (_at[i].X - _at[i - 1].X);
                    _bend[i] = (part - 1) / p;
                    u[i] = (6 * turn / wide - part * u[i - 1]) / p;
                }
                _bend[n - 1] = 0;
                for (int i = n - 2; i >= 0; i--) _bend[i] = _bend[i] * _bend[i + 1] + u[i];
            }
            public double Sample(double x)
            {
                int n = _at.Length;
                if (x <= _at[0].X) return _at[0].Y;
                if (x >= _at[n - 1].X) return _at[n - 1].Y;
                int i = 0;
                while (_at[i + 1].X <= x) i++;
                double wide = _at[i + 1].X - _at[i].X, b = (x - _at[i].X) / wide, a = 1 - b;
                if (_mode == FunctionInterpolationMode.Point) return _at[i].Y;
                double y = a * _at[i].Y + b * _at[i + 1].Y;
                return _mode == FunctionInterpolationMode.Linear ? y : y + ((a * a * a - a) * _bend[i] + (b * b * b - b) * _bend[i + 1]) * wide * wide / 6;
            }
        }
    }
    public static class FunctionInterpolatorExtensions
    {
        public static void CreateLookupTable<TResult>(this IFunctionInterpolator f, Span<TResult> table, double minX = 0, double maxX = 1)
        {
            for (int i = 0; i < table.Length; i++)
                table[i] = (TResult)Convert.ChangeType(f.Sample(table.Length < 2 ? minX : minX + (maxX - minX) * i / (table.Length - 1)), typeof(TResult));
        }
        public static TResult[] CreateLookupTable<TResult>(this IFunctionInterpolator f, int tableLength, double minX = 0, double maxX = 1)
        {
            var table = new TResult[tableLength];
            f.CreateLookupTable<TResult>(table, minX, maxX);
            return table;
        }
    }
}
