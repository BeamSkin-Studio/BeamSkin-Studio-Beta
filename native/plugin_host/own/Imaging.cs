// Colours and pictures as newer effects see them.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using PaintDotNet.ComponentModel;
using PaintDotNet.Rendering;

namespace PaintDotNet.Imaging
{
    public interface IPixelInfo
    {
        int BitsPerPixel { get; }
        int ChannelCount { get; }
        PixelFormat PixelFormat { get; }
        bool SupportsTransparency { get; }
        PixelFormatNumericRepresentation NumericRepresentation => PixelFormat.GetNumericRepresentation();
    }
    public interface INaturalPixelInfo : IPixelInfo { int BytesPerPixel { get; } }
    public interface INaturalPixelInfo<TPixel> : INaturalPixelInfo, IEquatable<TPixel> { }

    public readonly struct PixelFormat : IEquatable<PixelFormat>
    {
        readonly Guid _guid;
        public PixelFormat(in Guid guid) => _guid = guid;
        public Guid Guid => _guid;
        public static implicit operator PixelFormat(in Guid guid) => new(guid);
        public static implicit operator Guid(in PixelFormat format) => format._guid;
        public bool Equals(PixelFormat o) => _guid == o._guid;
        public override bool Equals(object o) => o is PixelFormat p && Equals(p);
        public static bool operator ==(in PixelFormat a, in PixelFormat b) => a._guid == b._guid;
        public static bool operator !=(in PixelFormat a, in PixelFormat b) => a._guid != b._guid;
        public override int GetHashCode() => _guid.GetHashCode();
        public int GetBitsPerPixel() => PixelFormats.Sizes.TryGetValue(this, out var size) ? size.Bytes * 8 : throw new NotSupportedException();
        public PixelFormatNumericRepresentation GetNumericRepresentation() => !PixelFormats.Sizes.TryGetValue(this, out var it) || it.Bytes == 0 ? PixelFormatNumericRepresentation.Unspecified : it.Name.EndsWith("Float") || it.Name.EndsWith("Half") ? PixelFormatNumericRepresentation.Float : PixelFormatNumericRepresentation.UnsignedInteger;
        public string GetName() => PixelFormats.Sizes.TryGetValue(this, out var size) ? size.Name : _guid.ToString();
        public override string ToString() => GetName();
    }

    // (the numbers are those of Windows' imaging component)
    public static class PixelFormats
    {
        internal static readonly Dictionary<PixelFormat, (int Bytes, string Name)> Sizes = new();
        static PixelFormat Made(string name, int bytes, byte last)
        {
            var it = new PixelFormat(new Guid(0x6fddc324, 0x4e03, 0x4bfe, 0xb1, 0x85, 0x3d, 0x77, 0x76, 0x8d, 0xc9, last));
            Sizes[it] = (bytes, name);
            return it;
        }
        static PixelFormat Made(string name, int bytes, string guid) { var it = new PixelFormat(new Guid(guid)); Sizes[it] = (bytes, name); return it; }
        public static PixelFormat DontCare { get; } = Made("DontCare", 0, 0x00);
        public static PixelFormat Undefined => DontCare;
        public static PixelFormat Alpha8 { get; } = Made("Alpha8", 1, "e6cd0116-eeba-4161-aa85-27dd9fb3a895");
        public static PixelFormat Gray8 { get; } = Made("Gray8", 1, 0x08);
        public static PixelFormat Gray32Float { get; } = Made("Gray32Float", 4, 0x11);
        public static PixelFormat Bgr24 { get; } = Made("Bgr24", 3, 0x0c);
        public static PixelFormat Bgr32 { get; } = Made("Bgr32", 4, 0x0e);
        public static PixelFormat Bgra32 { get; } = Made("Bgra32", 4, 0x0f);
        public static PixelFormat Pbgra32 { get; } = Made("Pbgra32", 4, 0x10);
        public static PixelFormat Rgb96Float { get; } = Made("Rgb96Float", 12, "e3fed78f-e8db-4acf-84c1-e97f6136b327");
        public static PixelFormat Rgba32 { get; } = Made("Rgba32", 4, "f5c7ad2d-6a8d-43dd-a7a8-a29935261ae9");
        public static PixelFormat Rgba128Float { get; } = Made("Rgba128Float", 16, 0x19);
        public static PixelFormat Prgba128Float { get; } = Made("Prgba128Float", 16, 0x1a);
        public static PixelFormat Rgb24 { get; } = Made("Rgb24", 3, 0x0d);
        public static PixelFormat Gray16 { get; } = Made("Gray16", 2, 0x0b);
        public static PixelFormat Gray16Half { get; } = Made("Gray16Half", 2, 0x3e);
        public static PixelFormat Rgb48 { get; } = Made("Rgb48", 6, 0x15);
        public static PixelFormat Rgba64 { get; } = Made("Rgba64", 8, 0x16);
        public static PixelFormat Prgba64 { get; } = Made("Prgba64", 8, 0x17);
        public static PixelFormat Rgb128Float { get; } = Made("Rgb128Float", 16, 0x1b);
        public static PixelFormat Cmyk32 { get; } = Made("Cmyk32", 4, 0x1c);
        public static PixelFormat Cmyk64 { get; } = Made("Cmyk64", 8, 0x1f);
        public static PixelFormat Cmyka40 { get; } = Made("Cmyka40", 5, 0x2c);
        public static PixelFormat Cmyka80 { get; } = Made("Cmyka80", 10, 0x2d);
        public static PixelFormat Rgba64Half { get; } = Made("Rgba64Half", 8, 0x3a);
        public static PixelFormat Rgb64Half { get; } = Made("Rgb64Half", 8, 0x42);
        public static PixelFormat Rgb48Half { get; } = Made("Rgb48Half", 6, 0x3b);
        public static PixelFormat Prgba32 { get; } = Made("Prgba32", 4, "3cc4a650-a527-4d37-a916-3142c7ebedba");
        public static PixelFormat Rgb32 { get; } = Made("Rgb32", 4, "d98c6b95-3efe-47d6-bb25-eb1748ab0cf1");
        public static PixelFormat Bgr48 { get; } = Made("Bgr48", 6, "e605a384-b468-46ce-bb2e-36f180e64313");
        public static PixelFormat Rgb64 { get; } = Made("Rgb64", 8, "a1182111-186d-4d42-bc6a-9c8303a8dff9");
        public static PixelFormat Bgra64 { get; } = Made("Bgra64", 8, "1562ff7c-d352-46f9-979e-42976b792246");
        public static PixelFormat Pbgra64 { get; } = Made("Pbgra64", 8, "8c518e8e-a4ec-468b-ae70-c9a35a9c5530");
        public static PixelFormat Prgba64Half { get; } = Made("Prgba64Half", 8, "58ad26c2-c623-4d9d-b320-387e49f8c442");
        internal static PixelFormat Of<T>() where T : unmanaged => Kinds.Format<T>();
    }

    // Hue 0 to 360, saturation and value 0 to 100.
    public partial struct ColorHsv96Float : IEquatable<ColorHsv96Float>
    {
        public const float HueMinValue = 0, HueMaxValue = 360, SaturationMinValue = 0, SaturationMaxValue = 100, ValueMinValue = 0, ValueMaxValue = 100;
        public float Hue { get; set; }
        public float Saturation { get; set; }
        public float Value { get; set; }
        public ColorHsv96Float(float hue, float saturation, float value) { Hue = hue; Saturation = saturation; Value = value; }
        public static ColorHsv96Float FromRgb(ColorRgb96Float c)
        {
            float max = MathF.Max(c.R, MathF.Max(c.G, c.B)), min = MathF.Min(c.R, MathF.Min(c.G, c.B)), d = max - min, h = 0;
            if (d > 0)
            {
                h = max == c.R ? (c.G - c.B) / d : max == c.G ? 2 + (c.B - c.R) / d : 4 + (c.R - c.G) / d;
                h = (h * 60 + 360) % 360;
            }
            return new(h, max == 0 ? 0 : d / max * 100, max * 100);
        }
        public ColorRgb96Float ToRgb()
        {
            float h = ((Hue % 360) + 360) % 360 / 60, s = Saturation / 100, v = Value / 100;
            int i = (int)h % 6;
            float f = h - (int)h, p = v * (1 - s), q = v * (1 - s * f), t = v * (1 - s * (1 - f));
            return i switch { 0 => new(v, t, p), 1 => new(q, v, p), 2 => new(p, v, t), 3 => new(p, q, v), 4 => new(t, p, v), _ => new(v, p, q) };
        }
        public bool Equals(ColorHsv96Float o) => Hue == o.Hue && Saturation == o.Saturation && Value == o.Value;
        public override bool Equals(object o) => o is ColorHsv96Float c && Equals(c);
        public static bool operator ==(ColorHsv96Float a, ColorHsv96Float b) => a.Equals(b);
        public static bool operator !=(ColorHsv96Float a, ColorHsv96Float b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(Hue, Saturation, Value);
    }

    public enum ColorContextType { Uninitialized, Profile, ExifColorSpace }
    public enum ExifColorSpace { Srgb = 1, AdobeRgb = 2, Uncalibrated = 65535 }

    public interface IColorContext : IObjectRef, IEquatable<IColorContext>
    {
        ColorContextType Type { get; }
        ExifColorSpace ExifColorSpace { get; }
        ReadOnlyMemory<byte> GetProfileBytes();
    }

    public abstract class ManagedColor : IEquatable<ManagedColor>
    {
        public abstract IColorContext ColorContext { get; }
        internal abstract ColorRgba128Float It { get; }
        sealed class Given : ManagedColor { readonly ColorRgba128Float _it; public Given(ColorRgba128Float it) => _it = it; internal override ColorRgba128Float It => _it; public override IColorContext ColorContext => Srgb.It; }
        public static ManagedColor Create(ColorRgba128Float value, IColorContext context) => new Given(value);
        public static ManagedColor Create(SrgbColorA value) => new Given(value);
        public ColorRgba128Float Get(IColorContext context) => It;
        public bool Equals(ManagedColor o) => o is not null && It == o.It;
        public override bool Equals(object o) => o is ManagedColor c && Equals(c);
        public static bool operator ==(ManagedColor a, ManagedColor b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(ManagedColor a, ManagedColor b) => !(a == b);
        public override int GetHashCode() => It.GetHashCode();
    }

    public static class ManagedColorExtensions
    {
        public static ColorBgra32 GetBgra32(this ManagedColor c, IColorContext context) => ColorBgra32.Round(c.It);
        public static SrgbColorA GetSrgb(this ManagedColor c) => (SrgbColorA)c.It;
        // (for the card: as light when the effect works with light)
        public static ColorRgba128Float Get(this ManagedColor c, PaintDotNet.Direct2D1.IDeviceColorContext context) => context is { ColorSpace: PaintDotNet.Direct2D1.DeviceColorSpace.ScRgb } ? Light(c.It) : c.It;
        public static ColorRgba128Float Get(this ManagedColor c, PaintDotNet.Direct2D1.IDeviceContext on) => on is PaintDotNet.Direct2D1.Context { Linear: true } ? Light(c.It) : c.It;
        static ColorRgba128Float Light(ColorRgba128Float c)
        {
            static float One(float v) => v <= 0.04045f ? v / 12.92f : MathF.Pow((v + 0.055f) / 1.055f, 2.4f);
            return new(One(c.R), One(c.G), One(c.B), c.A);
        }
    }

    public interface IPalette : IObjectRef { }

    public unsafe interface IBitmapSource : IObjectRef
    {
        SizeInt32 Size { get; }
        Vector2Double Resolution { get; }
        PixelFormat PixelFormat { get; }
        void CopyPixels(void* pBuffer, int bufferStride, uint bufferSize, in RectInt32? srcRect);
        IPalette GetPalette();
    }
    public interface IBitmapSource<TPixel> : IBitmapSource where TPixel : unmanaged { }

    public interface IBitmap : IBitmapSource
    {
        new Vector2Double Resolution { get; set; }
        IBitmapLock Lock(RectInt32 rect, BitmapLockOptions lockOptions);
        void SetPalette(IPalette palette);
    }
    public interface IBitmap<TPixel> : IBitmap, IBitmapSource<TPixel> where TPixel : unmanaged
    {
        new IBitmapLock<TPixel> Lock(RectInt32 rect, BitmapLockOptions lockOptions);
    }

    public unsafe interface IBitmapLock : IObjectRef
    {
        PixelFormat PixelFormat { get; }
        SizeInt32 Size { get; }
        void* Buffer { get; }
        int BufferStride { get; }
        uint BufferSize { get; }
    }
    public unsafe interface IBitmapLock<TPixel> : IBitmapLock where TPixel : unmanaged { new TPixel* Buffer { get; } }

    [Flags] public enum BitmapLockOptions { Read = 1, Write = 2, ReadWrite = 3 }
    [Flags] public enum BitmapAllocationOptions { Default = 0, Uninitialized = 1, Contiguous = 2 }
    public enum BitmapInterpolationMode { NearestNeighbor, Linear, Cubic, Fant, HighQualityCubic }

    unsafe class Lock<T> : RefTrackedObject, IBitmapLock<T>, IBitmapLock where T : unmanaged
    {
        readonly RegionPtr<T> _of;
        readonly object _keeps;
        public Lock(RegionPtr<T> of, object keeps) { _of = of; _keeps = keeps; }
        public PixelFormat PixelFormat => PixelFormats.Of<T>();
        public SizeInt32 Size => _of.Size;
        public T* Buffer => _of.Ptr;
        void* IBitmapLock.Buffer => _of.Ptr;
        public int BufferStride => _of.Stride;
        public uint BufferSize => _of.Height == 0 ? 0 : (uint)((long)_of.Stride * (_of.Height - 1) + _of.Width * sizeof(T));
    }

    // A picture in memory of any of the kinds above.
    unsafe class Picture<T> : RefTrackedObject, IBitmap<T>, Effects.IEffectInputBitmap<T> where T : unmanaged
    {
        readonly RegionPtr<T> _of;
        readonly object _keeps;
        readonly bool _mine;
        public Picture(int width, int height) : this(new MemoryBlock((long)width * height * sizeof(T)), width, height) => _mine = true;
        Picture(MemoryBlock memory, int width, int height) { _keeps = memory; _of = new((T*)memory.VoidStar, width, height, width * sizeof(T)); }
        public Picture(RegionPtr<T> of, object keeps) { _of = of; _keeps = keeps; }
        public RegionPtr<T> All => _of;
        public SizeInt32 Size => _of.Size;
        public PixelFormat PixelFormat => PixelFormats.Of<T>();
        public Vector2Double Resolution { get; set; } = new(96, 96);
        public IColorContext ColorContext => Srgb.It;
        public IPalette GetPalette() => null;
        public void SetPalette(IPalette palette) { }
        public IBitmapLock<T> Lock(RectInt32 rect) => new Lock<T>(_of.Slice(rect), this);
        public IBitmapLock<T> Lock(RectInt32 rect, BitmapLockOptions options) => Lock(rect);
        IBitmapLock IBitmap.Lock(RectInt32 rect, BitmapLockOptions options) => Lock(rect);
        IBitmapLock Effects.IEffectInputBitmap.Lock(RectInt32 rect) => Lock(rect);
        public void CopyPixels(void* to, int stride, uint size, in RectInt32? from)
        {
            var part = _of.Slice(from ?? _of.Bounds);
            part.CopyTo(new RegionPtr<T>((T*)to, part.Width, part.Height, stride));
        }
        protected override void Dispose(bool disposing) { if (_mine && disposing) ((MemoryBlock)_keeps).Dispose(); }
    }

    static unsafe class Pictures
    {
        public static Picture<ColorBgra32> From(Image image)
        {
            if (image == null) return null;
            var made = new Picture<ColorBgra32>(image.Width, image.Height);
            using var plain = new Bitmap(image.Width, image.Height, System.Drawing.Imaging.PixelFormat.Format32bppArgb);
            using (var g = Graphics.FromImage(plain)) g.DrawImage(image, new Rectangle(0, 0, image.Width, image.Height));
            var bits = plain.LockBits(new Rectangle(0, 0, image.Width, image.Height), System.Drawing.Imaging.ImageLockMode.ReadOnly, System.Drawing.Imaging.PixelFormat.Format32bppArgb);
            new RegionPtr<ColorBgra32>((ColorBgra32*)bits.Scan0, image.Width, image.Height, bits.Stride).CopyTo(made.All);
            plain.UnlockBits(bits);
            return made;
        }

        public static Bitmap ToImage(IBitmapSource source)
        {
            if (source == null) return null;
            if (source.PixelFormat != PixelFormats.Bgra32 && source.PixelFormat != PixelFormats.Bgr32) source = As<ColorBgra32>(source);
            var made = new Bitmap(source.Size.Width, source.Size.Height, System.Drawing.Imaging.PixelFormat.Format32bppArgb);
            var bits = made.LockBits(new Rectangle(0, 0, made.Width, made.Height), System.Drawing.Imaging.ImageLockMode.WriteOnly, System.Drawing.Imaging.PixelFormat.Format32bppArgb);
            source.CopyPixels((void*)bits.Scan0, bits.Stride, (uint)(bits.Stride * made.Height), null);
            made.UnlockBits(bits);
            return made;
        }

        // The same picture with other pixels.
        public static Picture<T> As<T>(IBitmapSource source) where T : unmanaged
        {
            if (source is Picture<T> same) return same;
            return source switch
            {
                Picture<ColorBgra32> p => Turned<ColorBgra32, T>(p), Picture<ColorPbgra32> p => Turned<ColorPbgra32, T>(p), Picture<ColorBgr32> p => Turned<ColorBgr32, T>(p), Picture<ColorBgr24> p => Turned<ColorBgr24, T>(p),
                Picture<ColorRgba32> p => Turned<ColorRgba32, T>(p), Picture<ColorPrgba32> p => Turned<ColorPrgba32, T>(p), Picture<ColorAlpha8> p => Turned<ColorAlpha8, T>(p), Picture<ColorGray8> p => Turned<ColorGray8, T>(p),
                Picture<ColorRgba128Float> p => Turned<ColorRgba128Float, T>(p), Picture<ColorPrgba128Float> p => Turned<ColorPrgba128Float, T>(p), Picture<ColorRgb96Float> p => Turned<ColorRgb96Float, T>(p),
                Picture<ColorRgba64> p => Turned<ColorRgba64, T>(p), Picture<ColorRgba64Half> p => Turned<ColorRgba64Half, T>(p), Picture<ColorPrgba64Half> p => Turned<ColorPrgba64Half, T>(p), Picture<ColorGray32Float> p => Turned<ColorGray32Float, T>(p),
                _ => Kind.Of(source.PixelFormat).Turn<T>(source),
            };
        }

        // The same colours in another colour space.
        public static Picture<T> Changed<T>(IBitmapSource source, IColorContext from, IColorContext to) where T : unmanaged
        {
            var way = new Space.Way(Space.Of(from), Space.Of(to));
            return way.Same ? As<T>(source) : Kind.Of(source.PixelFormat).Change<T>(source, way);
        }

        internal static Picture<T> Turned<F, T>(Picture<F> source) where F : unmanaged where T : unmanaged
        {
            var made = new Picture<T>(source.Size.Width, source.Size.Height) { Resolution = source.Resolution };
            System.Threading.Tasks.Parallel.For(0, source.Size.Height, y =>
            {
                F* from = source.All.GetRowPtr(y);
                T* to = made.All.GetRowPtr(y);
                for (int x = 0; x < source.All.Width; x++) to[x] = Kinds.To<T>(Kinds.From(from[x]));
            });
            return made;
        }
    }

    // A kind of pixels that is only known by its format while the program runs.
    abstract unsafe class Kind
    {
        static readonly Dictionary<PixelFormat, Kind> All = new();
        static Kind()
        {
            foreach (var type in new[] { typeof(ColorBgra32), typeof(ColorPbgra32), typeof(ColorBgr32), typeof(ColorBgr24), typeof(ColorRgb24), typeof(ColorRgb32), typeof(ColorRgba32), typeof(ColorPrgba32),
                typeof(ColorAlpha8), typeof(ColorAlpha16), typeof(ColorAlpha16Half), typeof(ColorAlpha32Float), typeof(ColorGray8), typeof(ColorGray16), typeof(ColorGray16Half), typeof(ColorGray32Float),
                typeof(ColorBgr48), typeof(ColorRgb48), typeof(ColorRgb48Half), typeof(ColorRgb64), typeof(ColorRgb64Half), typeof(ColorRgba64), typeof(ColorPrgba64), typeof(ColorBgra64), typeof(ColorPbgra64),
                typeof(ColorRgba64Half), typeof(ColorPrgba64Half), typeof(ColorRgb96Float), typeof(ColorRgb128Float), typeof(ColorRgba128Float), typeof(ColorPrgba128Float), typeof(ColorCmyk32), typeof(ColorCmyk64) })
            {
                var it = (Kind)Activator.CreateInstance(typeof(Kind<>).MakeGenericType(type));
                All[it.Format] = it;
            }
        }
        public static Kind Of(in PixelFormat format) => All.TryGetValue(format, out var it) ? it : throw new NotSupportedException("a picture of the kind " + format);
        public abstract PixelFormat Format { get; }
        public abstract IBitmap New(int width, int height);
        public abstract IBitmap At(void* at, int width, int height, int stride, object keeps);
        public abstract IBitmap As(IBitmapSource source);
        public abstract IBitmapSource Clip(IBitmapSource source, RectInt32 part, BitmapExtendMode how = BitmapExtendMode.Clamp);
        public abstract IBitmapSource Turn(IBitmapSource source, BitmapTransformOptions how);
        public abstract IBitmapSource Scale(IBitmapSource source, int width, int height, BitmapInterpolationMode how);
        public abstract Picture<T> Turn<T>(IBitmapSource source) where T : unmanaged;
        public abstract Picture<T> Change<T>(IBitmapSource source, Space.Way way) where T : unmanaged;
        public abstract IBitmap Changed(IBitmapSource source, IColorContext from, IColorContext to);
        // (for plugins that open and save files: NewFiles.cs)
        public abstract FileTypes.IFileTypeDocument Sheets(SizeInt32 size);
        public abstract FileTypes.IFileTypeBitmapSource Sheet(IBitmapSource source, IColorContext to, bool fromSrgb = false);
    }
    sealed unsafe class Kind<P> : Kind where P : unmanaged
    {
        public override PixelFormat Format => PixelFormats.Of<P>();
        public override IBitmap New(int width, int height) => new Picture<P>(width, height);
        public override IBitmap At(void* at, int width, int height, int stride, object keeps) => new Picture<P>(new RegionPtr<P>((P*)at, width, height, stride), keeps);
        public override IBitmap As(IBitmapSource source) => Pictures.As<P>(source);
        public override IBitmapSource Clip(IBitmapSource source, RectInt32 part, BitmapExtendMode how) => new Clipped<P>(source, part, how);
        static Picture<P> Here(IBitmapSource source)
        {
            if (source is Picture<P> p) return p;
            var made = new Picture<P>(source.Size.Width, source.Size.Height) { Resolution = source.Resolution };
            source.CopyPixels(made.All.Ptr, made.All.Stride, (uint)((long)made.All.Stride * made.All.Height), null);
            return made;
        }
        public override Picture<T> Turn<T>(IBitmapSource source) => typeof(T) == typeof(P) ? (Picture<T>)(object)Here(source) : Pictures.Turned<P, T>(Here(source));
        public override Picture<T> Change<T>(IBitmapSource source, Space.Way way)
        {
            var from = Here(source);
            var made = new Picture<T>(from.Size.Width, from.Size.Height) { Resolution = from.Resolution };
            System.Threading.Tasks.Parallel.For(0, from.Size.Height, y =>
            {
                P* f = from.All.GetRowPtr(y);
                T* to = made.All.GetRowPtr(y);
                P last = default;
                T known = default;
                for (int x = 0; x < from.All.Width; x++)
                {
                    // (neighbours are often the same)
                    if (x == 0 || !new ReadOnlySpan<byte>(f + x, sizeof(P)).SequenceEqual(new ReadOnlySpan<byte>(&last, sizeof(P)))) { last = f[x]; known = Kinds.To<T>(way.Of(Kinds.From(last))); }
                    to[x] = known;
                }
            });
            return made;
        }
        public override IBitmap Changed(IBitmapSource source, IColorContext from, IColorContext to) => Pictures.Changed<P>(source, from, to);
        public override FileTypes.IFileTypeDocument Sheets(SizeInt32 size) => new FileTypes.Sheets<P>(size);
        public override FileTypes.IFileTypeBitmapSource Sheet(IBitmapSource source, IColorContext to, bool fromSrgb)
        {
            var now = fromSrgb ? Srgb.It : source is FileTypes.IFileTypeBitmapSource with ? with.ColorContext : Srgb.It;
            if (to == null && source is FileTypes.Sheet<P> same) return same;
            var made = Pictures.Changed<P>(source, now, to ?? now);
            return new FileTypes.Sheet<P>(made.All, made, () => to ?? now);
        }
        public override IBitmapSource Turn(IBitmapSource source, BitmapTransformOptions how)
        {
            var from = Here(source);
            int turns = (int)how & 3, w = from.Size.Width, h = from.Size.Height;
            bool x_ = (how & BitmapTransformOptions.FlipHorizontal) != 0, y_ = (how & BitmapTransformOptions.FlipVertical) != 0;
            var made = (turns & 1) == 0 ? new Picture<P>(w, h) : new Picture<P>(h, w);
            for (int y = 0; y < made.Size.Height; y++)
            {
                P* to = made.All.GetRowPtr(y);
                for (int x = 0; x < made.Size.Width; x++)
                {
                    var (sx, sy) = turns switch { 1 => (y, h - 1 - x), 2 => (w - 1 - x, h - 1 - y), 3 => (w - 1 - y, x), _ => (x, y) };   // (turned clockwise, then mirrored)
                    to[x] = from.All.GetRowPtr(y_ ? h - 1 - sy : sy)[x_ ? w - 1 - sx : sx];
                }
            }
            return made;
        }
        public override IBitmapSource Scale(IBitmapSource source, int width, int height, BitmapInterpolationMode how)
        {
            var from = Here(source);
            var made = new Picture<P>(width, height);
            int w = from.Size.Width, h = from.Size.Height;
            if (how == BitmapInterpolationMode.NearestNeighbor)
            {
                for (int y = 0; y < height; y++) for (int x = 0; x < width; x++) made.All.GetRowPtr(y)[x] = from.All.GetRowPtr(Math.Min(h - 1, (int)((y + 0.5) * h / height)))[Math.Min(w - 1, (int)((x + 0.5) * w / width))];
                return made;
            }
            // (every other way: a tent or a cubic as wide as the step when the picture gets smaller)
            bool cubic = how is BitmapInterpolationMode.Cubic or BitmapInterpolationMode.HighQualityCubic, wide = how is BitmapInterpolationMode.Fant or BitmapInterpolationMode.HighQualityCubic;
            var across = Weights(w, width, cubic, wide);
            var down = Weights(h, height, cubic, wide);
            var rows = new System.Numerics.Vector4[h][];
            System.Threading.Tasks.Parallel.For(0, h, y =>
            {
                var row = new System.Numerics.Vector4[width];
                P* f = from.All.GetRowPtr(y);
                for (int x = 0; x < width; x++)
                {
                    var sum = System.Numerics.Vector4.Zero;
                    var (first, by) = across[x];
                    for (int i = 0; i < by.Length; i++) { var t = Kinds.From(f[Math.Clamp(first + i, 0, w - 1)]).Pre(); sum += new System.Numerics.Vector4(t.R, t.G, t.B, t.A) * by[i]; }
                    row[x] = sum;
                }
                rows[y] = row;
            });
            System.Threading.Tasks.Parallel.For(0, height, y =>
            {
                P* to = made.All.GetRowPtr(y);
                var (first, by) = down[y];
                for (int x = 0; x < width; x++)
                {
                    var sum = System.Numerics.Vector4.Zero;
                    for (int i = 0; i < by.Length; i++) sum += rows[Math.Clamp(first + i, 0, h - 1)][x] * by[i];
                    to[x] = Kinds.To<P>(new Turn(sum.X, sum.Y, sum.Z, Math.Clamp(sum.W, 0, 1)).Plain());
                }
            });
            return made;
        }
        static (int, float[])[] Weights(int from, int to, bool cubic, bool wide)
        {
            double step = (double)from / to, spread = wide ? Math.Max(1, step) : 1, reach = (cubic ? 2 : 1) * spread;
            var all = new (int, float[])[to];
            for (int i = 0; i < to; i++)
            {
                double mid = (i + 0.5) * step - 0.5;
                int first = (int)Math.Ceiling(mid - reach), last = (int)Math.Floor(mid + reach);
                var by = new float[last - first + 1];
                double sum = 0;
                for (int k = 0; k < by.Length; k++)
                {
                    double d = Math.Abs(first + k - mid) / spread;
                    double v = !cubic ? Math.Max(0, 1 - d) : d < 1 ? (1.5 * d - 2.5) * d * d + 1 : d < 2 ? ((-0.5 * d + 2.5) * d - 4) * d + 2 : 0;
                    by[k] = (float)v; sum += v;
                }
                for (int k = 0; k < by.Length; k++) by[k] = (float)(by[k] / sum);
                all[i] = (first, by);
            }
            return all;
        }
    }

    [Flags] public enum BitmapTransformOptions { None = 0, Rotate90 = 1, Rotate180 = 2, Rotate270 = 3, FlipHorizontal = 8, FlipVertical = 16 }
    public enum BitmapDitherType { None = 0, Solid = 0, Ordered4x4 = 1, Ordered8x8 = 2, Ordered16x16 = 3, Spiral4x4 = 4, Spiral8x8 = 5, DualSpiral4x4 = 6, DualSpiral8x8 = 7, ErrorDiffusion = 8 }
    public enum BitmapPaletteType { Custom = 0, MedianCut = 1, FixedBW = 2, FixedHalftone8 = 3, FixedHalftone27 = 4, FixedHalftone64 = 5, FixedHalftone125 = 6, FixedHalftone216 = 7, FixedWebPalette = 7, FixedHalftone252 = 8, FixedHalftone256 = 9, FixedGray4 = 10, FixedGray16 = 11, FixedGray256 = 12 }

    public static class BitmapSourceExtensions
    {
        public static IBitmap ToBitmap(this IBitmapSource s) => s.ToBitmap(s.Bounds());
        public static unsafe IBitmap ToBitmap(this IBitmapSource s, RectInt32 part)
        {
            var made = Kind.Of(s.PixelFormat).New(part.Width, part.Height);
            using var l = made.Lock(BitmapLockOptions.Write);
            s.CopyPixels(l.Buffer, l.BufferStride, l.BufferSize, part);
            return made;
        }
        public static IBitmapSource CreateClipper(this IBitmapSource s, RectInt32 part) => Kind.Of(s.PixelFormat).Clip(s, part);
        public static IBitmapSource CreateClipper(this IBitmapSource s, Point2Int32 from) => s.CreateClipper(new RectInt32(from.X, from.Y, s.Size.Width - from.X, s.Size.Height - from.Y));
        public static IBitmapSource CreateClipper(this IBitmapSource s, SizeInt32 size) => s.CreateClipper(new RectInt32(0, 0, size.Width, size.Height));
        public static IBitmapSource CreateFormatConverter(this IBitmapSource s, in PixelFormat to) => s.PixelFormat == to ? s : Kind.Of(to).As(s);
        public static IBitmapSource CreateFormatConverter(this IBitmapSource s, in PixelFormat to, BitmapDitherType dither, IPalette palette, double alphaThresholdPercent, BitmapPaletteType paletteTranslate) => s.CreateFormatConverter(to);
        public static IBitmapSource<T> CreateFormatConverter<T>(this IBitmapSource s, BitmapDitherType dither, IPalette palette, double alphaThresholdPercent, BitmapPaletteType paletteTranslate) where T : unmanaged => Pictures.As<T>(s);
        public static IBitmapSource CreateColorTransformer(this IBitmapSource s, IColorContext from, IColorContext to, in PixelFormat format) => Kind.Of(format).Changed(s, from, to);
        public static IBitmapSource CreateColorTransformer(this IBitmapSource s, CicpColorSpace from, IColorContext to, in PixelFormat format) => s.CreateColorTransformer(Space.Of(from), to, format);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource s, CicpColorSpace from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, Space.Of(from), to);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource<T> s, CicpColorSpace from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, Space.Of(from), to);
        public static IBitmapSource CreateColorTransformer(this IBitmapSource s, Dxgi.DxgiColorSpace from, IColorContext to, in PixelFormat format) => s.CreateColorTransformer(Space.Of(from), to, format);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource s, Dxgi.DxgiColorSpace from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, Space.Of(from), to);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource<T> s, Dxgi.DxgiColorSpace from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, Space.Of(from), to);
        public static IBitmapSource CreateColorTransformer(this IBitmapSource s, Direct2D1.SimpleColorProfile from, IColorContext to, in PixelFormat format) => s.CreateColorTransformer(Space.Of(from), to, format);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource s, Direct2D1.SimpleColorProfile from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, Space.Of(from), to);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource<T> s, Direct2D1.SimpleColorProfile from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, Space.Of(from), to);
        public static IBitmapSource CreateFlipRotator(this IBitmapSource s, BitmapTransformOptions how) => Kind.Of(s.PixelFormat).Turn(s, how);
        public static IBitmapSource<T> CreateFlipRotator<T>(this IBitmapSource<T> s, BitmapTransformOptions how) where T : unmanaged => (IBitmapSource<T>)Kind.Of(s.PixelFormat).Turn(s, how);
        public static IBitmapSource Cast(this IBitmapSource s, in PixelFormat format) => s.PixelFormat == format ? s : throw new InvalidCastException($"{s.PixelFormat} isn't {format}");
        public static IBitmapSource<T> Cast<T>(this IBitmapSource s) where T : unmanaged => s as IBitmapSource<T> ?? throw new InvalidCastException($"{s.PixelFormat} isn't {typeof(T).Name}");
        public static IBitmapSource CreateScaler(this IBitmapSource s, int width, int height, BitmapInterpolationMode how) => Kind.Of(s.PixelFormat).Scale(s, width, height, how);
        public static IBitmapSource CreateScaler(this IBitmapSource s, SizeInt32 size, BitmapInterpolationMode how) => s.CreateScaler(size.Width, size.Height, how);
        public static IBitmapSource<T> CreateScaler<T>(this IBitmapSource<T> s, int width, int height, BitmapInterpolationMode how) where T : unmanaged => (IBitmapSource<T>)Kind.Of(s.PixelFormat).Scale(s, width, height, how);
        public static IBitmapSource<T> CreateScaler<T>(this IBitmapSource<T> s, SizeInt32 size, BitmapInterpolationMode how) where T : unmanaged => s.CreateScaler(size.Width, size.Height, how);
        public static unsafe void CopyPixels<T>(this IBitmapSource<T> s, ExtentPtr<T> to, Point2Int32 from) where T : unmanaged => s.CopyPixels(to.Ptr, (int)to.Length * sizeof(T), (uint)(to.Length * sizeof(T)), new RectInt32(from.X, from.Y, (int)to.Length, 1));
        public static RectInt32 Bounds(this IBitmapSource s) => new(0, 0, s.Size.Width, s.Size.Height);
        public static unsafe IBitmap<T> ToBitmap<T>(this IBitmapSource<T> s) where T : unmanaged
        {
            var made = new Picture<T>(s.Size.Width, s.Size.Height);
            s.CopyPixels(made.All);
            return made;
        }
        public static unsafe void CopyPixels<T>(this IBitmapSource<T> s, RegionPtr<T> to) where T : unmanaged
            => s.CopyPixels(to.Ptr, to.Stride, (uint)((long)to.Stride * (to.Height - 1) + to.Width * sizeof(T)), null);
        public static unsafe void CopyPixels<T>(this IBitmapSource<T> s, RegionPtr<T> to, Point2Int32 from) where T : unmanaged
            => s.CopyPixels(to.Ptr, to.Stride, (uint)((long)to.Stride * (to.Height - 1) + to.Width * sizeof(T)), new RectInt32(from, to.Size));
        public static unsafe void CopyPixels(this IBitmapSource s, IBitmapLock to) => s.CopyPixels(to.Buffer, to.BufferStride, to.BufferSize, null);
        public static unsafe void CopyPixels(this IBitmapSource s, IBitmapLock to, Point2Int32 from) => s.CopyPixels(to.Buffer, to.BufferStride, to.BufferSize, new RectInt32(from, to.Size));
        public static unsafe void CopyPixels<T>(this IBitmapSource<T> s, IBitmapLock to) where T : unmanaged => s.CopyPixels(to.Buffer, to.BufferStride, to.BufferSize, null);
        public static unsafe void CopyPixels<T>(this IBitmapSource<T> s, IBitmapLock to, Point2Int32 from) where T : unmanaged => s.CopyPixels(to.Buffer, to.BufferStride, to.BufferSize, new RectInt32(from, to.Size));
        public static IBitmapSource<T> CreateClipper<T>(this IBitmapSource<T> s, RectInt32 part) where T : unmanaged => new Clipped<T>(s, part);
        public static IBitmapSource<T> CreateClipper<T>(this IBitmapSource<T> s, RectInt32 part, BitmapExtendMode how) where T : unmanaged => new Clipped<T>(s, part, how);
        public static IBitmapSource<T> CreateClipper<T>(this IBitmapSource<T> s, Point2Int32 from) where T : unmanaged => new Clipped<T>(s, new(from.X, from.Y, s.Size.Width - from.X, s.Size.Height - from.Y));
        public static IBitmapSource<T> CreateClipper<T>(this IBitmapSource<T> s, SizeInt32 size) where T : unmanaged => new Clipped<T>(s, new(0, 0, size.Width, size.Height));
        public static IBitmapSource<T> CreateFormatConverter<T>(this IBitmapSource s) where T : unmanaged => Pictures.As<T>(s);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource s, IColorContext from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, from, to);
        public static IBitmapSource<T> CreateColorTransformer<T>(this IBitmapSource<T> s, IColorContext from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, from, to);
        public static IBitmap<T> ToBitmap<T>(this IBitmapSource<T> s, RectInt32 part) where T : unmanaged => new Clipped<T>(s, part).ToBitmap();
    }

    public static class BitmapExtensions
    {
        public static IBitmap<ColorPbgra32> CreatePremultipliedAdapter(this IBitmap<ColorBgra32> b, PremultipliedAdapterOptions options) => new Premultiplied(b, options);
        public static IBitmapLock<T> Lock<T>(this IBitmap<T> b, BitmapLockOptions options) where T : unmanaged => b.Lock(b.Bounds(), options);
        public static IBitmapLock Lock(this IBitmap b, BitmapLockOptions options) => b.Lock(b.Bounds(), options);
        public static IBitmap Cast(this IBitmap b, in PixelFormat format) => b.PixelFormat == format ? b : throw new InvalidCastException($"{b.PixelFormat} isn't {format}");
        public static IBitmap<T> Cast<T>(this IBitmap b) where T : unmanaged => b as IBitmap<T> ?? throw new InvalidCastException($"{b.PixelFormat} isn't {typeof(T).Name}");
        // (a window looks at the same memory)
        public static unsafe IBitmap CreateWindow(this IBitmap b, RectInt32 part) { var l = b.Lock(part, BitmapLockOptions.ReadWrite); return Kind.Of(b.PixelFormat).At(l.Buffer, part.Width, part.Height, l.BufferStride, l); }
        public static IBitmap CreateWindow(this IBitmap b, Point2Int32 from) => b.CreateWindow(new RectInt32(from.X, from.Y, b.Size.Width - from.X, b.Size.Height - from.Y));
        public static IBitmap CreateWindow(this IBitmap b, SizeInt32 size) => b.CreateWindow(new RectInt32(0, 0, size.Width, size.Height));
        public static IBitmap<T> CreateWindow<T>(this IBitmap<T> b, RectInt32 part) where T : unmanaged { var l = b.Lock(part, BitmapLockOptions.ReadWrite); return new Picture<T>(l.AsRegionPtr(), l); }
        public static IBitmap<T> CreateWindow<T>(this IBitmap<T> b, Point2Int32 from) where T : unmanaged => b.CreateWindow(new RectInt32(from.X, from.Y, b.Size.Width - from.X, b.Size.Height - from.Y));
        public static IBitmap<T> CreateWindow<T>(this IBitmap<T> b, SizeInt32 size) where T : unmanaged => b.CreateWindow(new RectInt32(0, 0, size.Width, size.Height));
        public static unsafe void WriteSource(this IBitmap b, Point2Int32 at, IBitmapSource s, RectInt32 part)
        {
            if (s.PixelFormat != b.PixelFormat) s = s.CreateFormatConverter(b.PixelFormat);
            using var l = b.Lock(new RectInt32(at, part.Size), BitmapLockOptions.Write);
            s.CopyPixels(l.Buffer, l.BufferStride, l.BufferSize, part);
        }
        static RectInt32 Rest(IBitmapSource s, Point2Int32 from) => new(from.X, from.Y, s.Size.Width - from.X, s.Size.Height - from.Y);
        static RectInt32 Rest(IBitmapSource s, SizeInt32 size) => new(0, 0, size.Width, size.Height);
        public static void WriteSource(this IBitmap b, IBitmapSource s) => b.WriteSource(default, s, s.Bounds());
        public static void WriteSource(this IBitmap b, Point2Int32 at, IBitmapSource s, Point2Int32 from) => b.WriteSource(at, s, Rest(s, from));
        public static void WriteSource(this IBitmap b, Point2Int32 at, IBitmapSource s, SizeInt32 size) => b.WriteSource(at, s, Rest(s, size));
        public static void WriteSource(this IBitmap b, Point2Int32 at, IBitmapSource s) => b.WriteSource(at, s, s.Bounds());
        public static void WriteSource(this IBitmap b, IBitmapSource s, Point2Int32 from) => b.WriteSource(default, s, Rest(s, from));
        public static void WriteSource(this IBitmap b, IBitmapSource s, SizeInt32 size) => b.WriteSource(default, s, Rest(s, size));
        public static void WriteSource(this IBitmap b, IBitmapSource s, RectInt32 part) => b.WriteSource(default, s, part);
        public static void WriteSource<T>(this IBitmap<T> b, IBitmapSource<T> s) where T : unmanaged => b.WriteSource(default, (IBitmapSource)s, s.Bounds());
        public static void WriteSource<T>(this IBitmap<T> b, Point2Int32 at, IBitmapSource<T> s, Point2Int32 from) where T : unmanaged => b.WriteSource(at, (IBitmapSource)s, Rest(s, from));
        public static void WriteSource<T>(this IBitmap<T> b, Point2Int32 at, IBitmapSource<T> s, SizeInt32 size) where T : unmanaged => b.WriteSource(at, (IBitmapSource)s, Rest(s, size));
        public static void WriteSource<T>(this IBitmap<T> b, Point2Int32 at, IBitmapSource<T> s, RectInt32 part) where T : unmanaged => b.WriteSource(at, (IBitmapSource)s, part);
        public static void WriteSource<T>(this IBitmap<T> b, Point2Int32 at, IBitmapSource<T> s) where T : unmanaged => b.WriteSource(at, (IBitmapSource)s, s.Bounds());
        public static void WriteSource<T>(this IBitmap<T> b, IBitmapSource<T> s, Point2Int32 from) where T : unmanaged => b.WriteSource(default, (IBitmapSource)s, Rest(s, from));
        public static void WriteSource<T>(this IBitmap<T> b, IBitmapSource<T> s, SizeInt32 size) where T : unmanaged => b.WriteSource(default, (IBitmapSource)s, Rest(s, size));
        public static void WriteSource<T>(this IBitmap<T> b, IBitmapSource<T> s, RectInt32 part) where T : unmanaged => b.WriteSource(default, (IBitmapSource)s, part);
    }

    public static class BitmapLockExtensions
    {
        public static unsafe RegionPtr<T> AsRegionPtr<T>(this IBitmapLock<T> l) where T : unmanaged => new(l.Buffer, l.Size.Width, l.Size.Height, l.BufferStride);
        public static IBitmap<T> CreateSharedBitmap<T>(this IBitmapLock<T> l) where T : unmanaged => new Picture<T>(l.AsRegionPtr(), l);
    }

    public interface IImagingFactory : IObjectRef
    {
        IColorContext CreateColorContext(ExifColorSpace space);
        IColorContext CreateColorContext(ReadOnlySpan<byte> profileBytes);
        IBitmapEncoder CreateEncoder(Stream stream, in ContainerFormat format, in VendorID? preferredVendor);
        IBitmap CreateBitmap(int width, int height, in PixelFormat pixelFormat);
        IBitmap CreateBitmap(int width, int height, in PixelFormat pixelFormat, BitmapAllocationOptions options);
        unsafe IBitmap CreateBitmap(int width, int height, in PixelFormat pixelFormat, void* pBuffer, int bufferStride, uint bufferSize);
        unsafe IBitmap CreateBitmap(int width, int height, in PixelFormat pixelFormat, void* pBuffer, int bufferStride, uint bufferSize, BitmapAllocationOptions options);
        IBitmapSource CreateBitmapClipper(IBitmapSource source, RectInt32 rect);
        IBitmapSource CreateBitmapFlipRotator(IBitmapSource source, BitmapTransformOptions options);
        IBitmapSource CreateBitmapScaler(IBitmapSource source, int dstWidth, int dstHeight, BitmapInterpolationMode mode);
        IBitmapSource CreateColorTransformedBitmap(IBitmapSource source, IColorContext sourceContext, IColorContext dstContext, in PixelFormat dstPixelFormat);
        IBitmapSource CreateFormatConvertedBitmap(IBitmapSource source, in PixelFormat dstFormat, BitmapDitherType dither, IPalette palette, double alphaThresholdPercent, BitmapPaletteType paletteTranslate);
    }

    sealed class Factory : IImagingFactory
    {
        public static readonly Factory It = new();
        public IColorContext CreateColorContext(ExifColorSpace space) => Space.Of(space);
        public IColorContext CreateColorContext(ReadOnlySpan<byte> profileBytes) => Space.Of(profileBytes);
        public IBitmap CreateBitmap(int width, int height, in PixelFormat format) => Kind.Of(format).New(width, height);
        public IBitmap CreateBitmap(int width, int height, in PixelFormat format, BitmapAllocationOptions options) => Kind.Of(format).New(width, height);
        public unsafe IBitmap CreateBitmap(int width, int height, in PixelFormat format, void* at, int stride, uint size) => Kind.Of(format).At(at, width, height, stride, null);
        public unsafe IBitmap CreateBitmap(int width, int height, in PixelFormat format, void* at, int stride, uint size, BitmapAllocationOptions options) => Kind.Of(format).At(at, width, height, stride, null);
        public IBitmapSource CreateBitmapClipper(IBitmapSource s, RectInt32 part) => s.CreateClipper(part);
        public IBitmapSource CreateBitmapFlipRotator(IBitmapSource s, BitmapTransformOptions how) => s.CreateFlipRotator(how);
        public IBitmapSource CreateBitmapScaler(IBitmapSource s, int width, int height, BitmapInterpolationMode how) => s.CreateScaler(width, height, how);
        public IBitmapSource CreateColorTransformedBitmap(IBitmapSource s, IColorContext from, IColorContext to, in PixelFormat format) => s.CreateColorTransformer(from, to, format);
        public IBitmapSource CreateFormatConvertedBitmap(IBitmapSource s, in PixelFormat to, BitmapDitherType dither, IPalette palette, double alphaThresholdPercent, BitmapPaletteType paletteTranslate) => s.CreateFormatConverter(to);
        public IBitmapEncoder CreateEncoder(Stream stream, in ContainerFormat format, in VendorID? preferredVendor) => new Encoder(stream, format);
        public bool IsDisposed => false;
        public void Dispose() { }
    }

    public static class ImagingFactory { public static IImagingFactory CreateRef() => Factory.It; }

    public static unsafe class ImagingFactoryExtensions
    {
        public static IBitmap CreateBitmap(this IImagingFactory f, SizeInt32 size, in PixelFormat format) => f.CreateBitmap(size.Width, size.Height, format);
        public static IBitmap CreateBitmap(this IImagingFactory f, SizeInt32 size, in PixelFormat format, BitmapAllocationOptions options) => f.CreateBitmap(size.Width, size.Height, format);
        public static IBitmap CreateBitmap(this IImagingFactory f, SizeInt32 size, in PixelFormat format, void* at, int stride, uint bytes) => f.CreateBitmap(size.Width, size.Height, format, at, stride, bytes);
        public static IBitmap CreateBitmap(this IImagingFactory f, SizeInt32 size, in PixelFormat format, void* at, int stride, uint bytes, BitmapAllocationOptions options) => f.CreateBitmap(size.Width, size.Height, format, at, stride, bytes);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, int width, int height, T* at, int stride, uint bytes) where T : unmanaged => new Picture<T>(new RegionPtr<T>(at, width, height, stride), null);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, int width, int height, T* at, int stride, uint bytes, BitmapAllocationOptions options) where T : unmanaged => f.CreateBitmap(width, height, at, stride, bytes);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, SizeInt32 size, T* at, int stride, uint bytes) where T : unmanaged => f.CreateBitmap(size.Width, size.Height, at, stride, bytes);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, SizeInt32 size, T* at, int stride, uint bytes, BitmapAllocationOptions options) where T : unmanaged => f.CreateBitmap(size.Width, size.Height, at, stride, bytes);
        public static IBitmapSource CreateFormatConvertedBitmap(this IImagingFactory f, IBitmapSource s, in PixelFormat to) => s.CreateFormatConverter(to);
        public static IBitmapSource<T> CreateFormatConvertedBitmap<T>(this IImagingFactory f, IBitmapSource s) where T : unmanaged => Pictures.As<T>(s);
        public static IBitmapSource<T> CreateFormatConvertedBitmap<T>(this IImagingFactory f, IBitmapSource s, BitmapDitherType dither, IPalette palette, double alphaThresholdPercent, BitmapPaletteType paletteTranslate) where T : unmanaged => Pictures.As<T>(s);
        public static IColorContext CreateColorContext(this IImagingFactory f, IReadOnlyList<byte> profileBytes) => Space.Of(profileBytes.ToArray());
        public static IColorContext CreateColorContext(this IImagingFactory f, IReadOnlyList<byte> profileBytes, int startIndex, int length) => Space.Of(profileBytes.Skip(startIndex).Take(length).ToArray());
        public static IColorContext CreateColorContext(this IImagingFactory f, KnownColorSpace colorSpace) => Space.Of(colorSpace);
        public static IColorContext CreateColorContext(this IImagingFactory f, CicpColorSpace cicpColorSpace) => cicpColorSpace.CanCreateColorContext ? Space.Of(cicpColorSpace) : throw new NotSupportedException(cicpColorSpace.ToString());
        public static IColorContext CreateColorContext(this IImagingFactory f, Direct2D1.DeviceColorSpace deviceColorSpace) => Space.Of(deviceColorSpace == Direct2D1.DeviceColorSpace.ScRgb ? KnownColorSpace.ScRgb : KnownColorSpace.Srgb);
        public static IColorContext TryCreateLinearizedColorContext(this IImagingFactory f, IColorContext baseColorContext) => Space.Of(baseColorContext).Lit();
        public static IColorContext CreateLinearizedColorContextOrScRgb(this IImagingFactory f, IColorContext baseColorContext) => Space.Of(baseColorContext).Lit();
        public static IBitmapSource CreateColorTransformedBitmap(this IImagingFactory f, IBitmapSource s, CicpColorSpace from, IColorContext to, in PixelFormat format) => s.CreateColorTransformer(from, to, format);
        public static IBitmapSource<T> CreateColorTransformedBitmap<T>(this IImagingFactory f, IBitmapSource s, CicpColorSpace from, IColorContext to) where T : unmanaged => s.CreateColorTransformer<T>(from, to);
        public static IColorContext CreateDefaultColorContext(this IImagingFactory f, in PixelFormat format) => Srgb.It;
        public static IColorContext TryCreateDefaultColorContext(this IImagingFactory f, in PixelFormat format) => Srgb.It;
        public static bool TryCreateDefaultColorContext(this IImagingFactory f, in PixelFormat format, out IColorContext made) { made = Srgb.It; return true; }
        public static IBitmapSource<T> CreateBitmapClipper<T>(this IImagingFactory f, IBitmapSource<T> s, RectInt32 part) where T : unmanaged => s.CreateClipper(part);
        public static IBitmapSource<T> CreateBitmapClipper<T>(this IImagingFactory f, IBitmapSource<T> s, RectInt32 part, BitmapExtendMode how) where T : unmanaged => s.CreateClipper(part, how);
        public static IBitmapSource<T> CreateBitmapFlipRotator<T>(this IImagingFactory f, IBitmapSource<T> s, BitmapTransformOptions how) where T : unmanaged => s.CreateFlipRotator(how);
        public static IBitmapSource CreateBitmapScaler(this IImagingFactory f, IBitmapSource s, SizeInt32 size, BitmapInterpolationMode how) => s.CreateScaler(size, how);
        public static IBitmapSource<T> CreateBitmapScaler<T>(this IImagingFactory f, IBitmapSource<T> s, SizeInt32 size, BitmapInterpolationMode how) where T : unmanaged => s.CreateScaler(size, how);
        public static IBitmapSource<T> CreateBitmapScaler<T>(this IImagingFactory f, IBitmapSource<T> s, int width, int height, BitmapInterpolationMode how) where T : unmanaged => s.CreateScaler(width, height, how);
        public static IBitmapSource<T> CreateColorTransformedBitmap<T>(this IImagingFactory f, IBitmapSource s, IColorContext from, IColorContext to) where T : unmanaged => Pictures.Changed<T>(s, from, to);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, int width, int height) where T : unmanaged => new Picture<T>(width, height);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, int width, int height, BitmapAllocationOptions options) where T : unmanaged => new Picture<T>(width, height);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, SizeInt32 size) where T : unmanaged => new Picture<T>(size.Width, size.Height);
        public static IBitmap<T> CreateBitmap<T>(this IImagingFactory f, SizeInt32 size, BitmapAllocationOptions options) where T : unmanaged => new Picture<T>(size.Width, size.Height);
    }

    public static class ImagingObjectRefExtensions
    {
        // (nothing here is counted: the picture lives as long as somebody holds it)
        public static IBitmap<T> CreateRefT<T>(this IBitmap<T> b) where T : unmanaged => b;
        public static IBitmapSource<T> CreateRefT<T>(this IBitmapSource<T> b) where T : unmanaged => b;
        public static IBitmapSource CreateRef(this IBitmapSource b) => b;
        public static IBitmap CreateRef(this IBitmap b) => b;
        public static IColorContext CreateRef(this IColorContext b) => b;
        public static IImagingFactory CreateRef(this IImagingFactory b) => b;
    }
}
