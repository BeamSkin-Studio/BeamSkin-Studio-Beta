// Small things around drawing with the graphics card: shorter ways to say something, and things that are undone at the end of a "using".
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using PaintDotNet.ComponentModel;
using PaintDotNet.Direct2D1.Effects;
using PaintDotNet.DirectWrite;
using PaintDotNet.Dxgi;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Rendering
{
    public partial struct Point3Float : IEquatable<Point3Float>
    {
        public float X { readonly get; set; }
        public float Y { readonly get; set; }
        public float Z { readonly get; set; }
        public Point3Float(float x, float y, float z) { X = x; Y = y; Z = z; }
        public readonly bool Equals(Point3Float o) => X == o.X && Y == o.Y && Z == o.Z;
        public override readonly bool Equals(object o) => o is Point3Float p && Equals(p);
        public static bool operator ==(Point3Float a, Point3Float b) => a.Equals(b);
        public static bool operator !=(Point3Float a, Point3Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z);
        public static implicit operator Vector3Float(Point3Float p) => new(p.X, p.Y, p.Z);
        public static explicit operator Point3Float(Vector3Float p) => new(p.X, p.Y, p.Z);
    }
}

namespace PaintDotNet.Interop
{
    public static unsafe class CustomQueryInterfaceExtensions
    {
        // (ComputeSharp's objects answer only to this way of asking)
        public static IObjectRef TryCreateObjectRef(this ICustomQueryInterface it)
        {
            var id = new Guid("00000000-0000-0000-C000-000000000046");
            return it != null && it.GetInterface(ref id, out var p) == CustomQueryInterfaceResult.Handled && p != 0 ? new Direct2D1.ComObject((void*)p) : null;
        }
        public static IObjectRef CreateObjectRef(this ICustomQueryInterface it) => it.TryCreateObjectRef() ?? throw new InvalidCastException();
    }
}

namespace PaintDotNet.Direct2D1
{
    public partial struct BitmapProperties
    {
        public const float DefaultDpiX = 96, DefaultDpiY = 96;
        public static Vector2Float DefaultDpi => new(96, 96);
        public BitmapProperties(DevicePixelFormat pixelFormat, float dpiX = 96, float dpiY = 96, BitmapOptions options = BitmapOptions.None, IDeviceColorContext colorContext = null) : this(pixelFormat, new Vector2Float(dpiX, dpiY), options, colorContext) { }
        public BitmapProperties(DxgiFormat dxgiFormat, AlphaMode alphaMode, Vector2Float dpi, BitmapOptions options = BitmapOptions.None, IDeviceColorContext colorContext = null) : this(new DevicePixelFormat(dxgiFormat, alphaMode), dpi, options, colorContext) { }
        public BitmapProperties(DxgiFormat dxgiFormat, AlphaMode alphaMode, float dpiX = 96, float dpiY = 96, BitmapOptions options = BitmapOptions.None, IDeviceColorContext colorContext = null) : this(new DevicePixelFormat(dxgiFormat, alphaMode), new Vector2Float(dpiX, dpiY), options, colorContext) { }
    }
    public partial struct SharedBitmapProperties
    {
        public SharedBitmapProperties(DxgiFormat dxgiFormat, AlphaMode alphaMode, Vector2Float dpi) : this(new DevicePixelFormat(dxgiFormat, alphaMode), dpi) { }
        public SharedBitmapProperties(DxgiFormat dxgiFormat, AlphaMode alphaMode, float dpiX = 96, float dpiY = 96) : this(new DevicePixelFormat(dxgiFormat, alphaMode), new Vector2Float(dpiX, dpiY)) { }
        public SharedBitmapProperties(DevicePixelFormat pixelFormat, float dpiX = 96, float dpiY = 96) : this(pixelFormat, new Vector2Float(dpiX, dpiY)) { }
    }
    public partial struct DeviceContextProperties
    {
        public static DeviceContextProperties Default => new(default, default(DevicePixelFormat));
        public DeviceContextProperties(DeviceContextType type, DevicePixelFormat pixelFormat, float dpiX = 96, float dpiY = 96, DeviceContextUsage usage = default, DeviceFeatureLevel minLevel = default) : this(type, pixelFormat, new Vector2Float(dpiX, dpiY), usage, minLevel) { }
    }
    public partial struct DeviceEffectID
    {
        public DeviceEffectID(in Guid classID) { this = default; Guid = classID; }
        public static implicit operator DeviceEffectID(in Guid id) => new(id);
        public static implicit operator Guid(in DeviceEffectID id) => id.Guid;
        public override readonly string ToString() => Guid.ToString();
        public readonly string GetName() => ToString();
    }
    public partial struct Ellipse
    {
        public Ellipse(float x, float y, float radius) : this(new Point2Float(x, y), radius, radius) { }
        public Ellipse(float x, float y, float radiusX, float radiusY) : this(new Point2Float(x, y), radiusX, radiusY) { }
        public Ellipse(Point2Float center, float radius) : this(center, radius, radius) { }
    }
    public partial struct RoundedRect
    {
        public RoundedRect(RectFloat rect, float radius) : this(rect, radius, radius) { }
        public RoundedRect(Point2Float location, SizeFloat size, float radius) : this(new RectFloat(location, size), radius, radius) { }
        public RoundedRect(float x, float y, SizeFloat size, float radius) : this(new RectFloat(new Point2Float(x, y), size), radius, radius) { }
        public RoundedRect(Point2Float location, float width, float height, float radius) : this(new RectFloat(location.X, location.Y, width, height), radius, radius) { }
        public RoundedRect(float x, float y, float width, float height, float radius) : this(new RectFloat(x, y, width, height), radius, radius) { }
        public RoundedRect(Point2Float location, SizeFloat size, float radiusX, float radiusY) : this(new RectFloat(location, size), radiusX, radiusY) { }
        public RoundedRect(float x, float y, SizeFloat size, float radiusX, float radiusY) : this(new RectFloat(new Point2Float(x, y), size), radiusX, radiusY) { }
        public RoundedRect(Point2Float location, float width, float height, float radiusX, float radiusY) : this(new RectFloat(location.X, location.Y, width, height), radiusX, radiusY) { }
        public RoundedRect(float x, float y, float width, float height, float radiusX, float radiusY) : this(new RectFloat(x, y, width, height), radiusX, radiusY) { }
    }
    public static class DevicePixelFormats
    {
        public static DevicePixelFormat Alpha8 => new(DxgiFormat.A8_UNorm, AlphaMode.Premultiplied);
        public static DevicePixelFormat Bgr32 => new(DxgiFormat.B8G8R8A8_UNorm, AlphaMode.Ignore);
        public static DevicePixelFormat Pbgra32 => new(DxgiFormat.B8G8R8A8_UNorm, AlphaMode.Premultiplied);
        public static DevicePixelFormat Prgba64 => new(DxgiFormat.R16G16B16A16_UNorm, AlphaMode.Premultiplied);
        public static DevicePixelFormat Prgba64Half => new(DxgiFormat.R16G16B16A16_Float, AlphaMode.Premultiplied);
        public static DevicePixelFormat Prgba128Float => new(DxgiFormat.R32G32B32A32_Float, AlphaMode.Premultiplied);
        public static DevicePixelFormat Rgb64 => new(DxgiFormat.R16G16B16A16_UNorm, AlphaMode.Ignore);
        public static DevicePixelFormat Rgb64Half => new(DxgiFormat.R16G16B16A16_Float, AlphaMode.Ignore);
        public static DevicePixelFormat Rgb128Float => new(DxgiFormat.R32G32B32A32_Float, AlphaMode.Ignore);
        public static DevicePixelFormat Unknown => default;
    }
    public static class DevicePixelFormatExtensions
    {
        public static PixelFormat ToPixelFormat(this DevicePixelFormat f) => (f.DxgiFormat, f.AlphaMode) switch
        {
            (DxgiFormat.B8G8R8A8_UNorm, AlphaMode.Ignore) => PixelFormats.Bgr32, (DxgiFormat.B8G8R8A8_UNorm, AlphaMode.Straight) => PixelFormats.Bgra32, (DxgiFormat.B8G8R8A8_UNorm, _) => PixelFormats.Pbgra32, (DxgiFormat.A8_UNorm, _) => PixelFormats.Alpha8,
            (DxgiFormat.R16G16B16A16_UNorm, AlphaMode.Ignore) => PixelFormats.Rgb64, (DxgiFormat.R16G16B16A16_UNorm, _) => PixelFormats.Prgba64, (DxgiFormat.R16G16B16A16_Float, AlphaMode.Ignore) => PixelFormats.Rgb64Half, (DxgiFormat.R16G16B16A16_Float, _) => PixelFormats.Prgba64Half,
            (DxgiFormat.R32G32B32A32_Float, AlphaMode.Ignore) => PixelFormats.Rgb128Float, (DxgiFormat.R32G32B32A32_Float, _) => PixelFormats.Prgba128Float, _ => throw Lack.Of("a picture of the kind " + f.DxgiFormat),
        };
    }

    // ---- what "using" undoes
    public readonly struct DrawingScope : IDisposable { readonly IDeviceContext _on; internal DrawingScope(IDeviceContext on) { _on = on; on.BeginDraw(); } public void Dispose() => _on?.EndDraw(); }
    public readonly struct CommandListDrawingScope : IDisposable
    {
        readonly IDeviceContext _on; readonly ICommandList _list; readonly IDeviceImage _before;
        internal CommandListDrawingScope(ICommandList list, IDeviceContext on) { _on = on; _list = list; _before = on.GetTarget(); on.SetTarget(list); if (on is Context { Drawing: false }) on.BeginDraw(); else _inside = true; }
        readonly bool _inside;
        public void Dispose() { if (_on == null) return; if (!_inside) _on.EndDraw(); _on.SetTarget(_before); _before?.Dispose(); _list.Close(); }
    }
    public readonly struct PushTargetScope : IDisposable { readonly IDeviceContext _on; readonly IDeviceImage _before; internal PushTargetScope(IDeviceContext on, IDeviceImage target) { _on = on; _before = on.GetTarget(); on.SetTarget(target); } public void Dispose() { _on?.SetTarget(_before); _before?.Dispose(); } }
    public readonly struct PushTransformScope : IDisposable
    {
        readonly IDeviceContext _on; readonly Matrix3x2Float _before;
        internal PushTransformScope(IDeviceContext on, in Matrix3x2Float by, MatrixMultiplyOrder order) { _on = on; _before = on.Transform; on.Transform = order switch { MatrixMultiplyOrder.Prepend => by * _before, MatrixMultiplyOrder.Append => _before * by, _ => by }; }
        public void Dispose() { if (_on != null) _on.Transform = _before; }
    }
    public readonly struct PushAxisAlignedClipScope : IDisposable { readonly IDeviceContext _on; internal PushAxisAlignedClipScope(IDeviceContext on) => _on = on; public void Dispose() => _on?.PopAxisAlignedClip(); }
    public readonly struct PushLayerScope : IDisposable { readonly IDeviceContext _on; internal PushLayerScope(IDeviceContext on) => _on = on; public void Dispose() => _on?.PopLayer(); }
    public readonly struct PushAntialiasModeScope : IDisposable { readonly IDeviceContext _on; readonly AntialiasMode _before; internal PushAntialiasModeScope(IDeviceContext on, AntialiasMode now) { _on = on; _before = on.AntialiasMode; on.AntialiasMode = now; } public void Dispose() { if (_on != null) _on.AntialiasMode = _before; } }
    public readonly struct PushTextAntialiasModeScope : IDisposable { readonly IDeviceContext _on; readonly TextAntialiasMode _before; internal PushTextAntialiasModeScope(IDeviceContext on, TextAntialiasMode now) { _on = on; _before = on.TextAntialiasMode; on.TextAntialiasMode = now; } public void Dispose() { if (_on != null) _on.TextAntialiasMode = _before; } }
    public readonly struct PushPrimitiveBlendScope : IDisposable { readonly IDeviceContext _on; readonly PrimitiveBlend _before; internal PushPrimitiveBlendScope(IDeviceContext on, PrimitiveBlend now) { _on = on; _before = on.PrimitiveBlend; on.PrimitiveBlend = now; } public void Dispose() { if (_on != null) _on.PrimitiveBlend = _before; } }
    public readonly struct PushEffectBufferPrecisionScope : IDisposable { readonly IDeviceContext _on; readonly BufferPrecision _before; internal PushEffectBufferPrecisionScope(IDeviceContext on, BufferPrecision now) { _on = on; _before = on.EffectBufferPrecision; on.EffectBufferPrecision = now; } public void Dispose() { if (_on != null) _on.EffectBufferPrecision = _before; } }
    public readonly struct PushTextRenderingParametersScope : IDisposable { readonly IDeviceContext _on; readonly ITextRenderingParameters _before; internal PushTextRenderingParametersScope(IDeviceContext on, ITextRenderingParameters now) { _on = on; _before = on.GetTextRenderingParameters(); on.SetTextRenderingParameters(now); } public void Dispose() { _on?.SetTextRenderingParameters(_before); _before?.Dispose(); } }
    public readonly struct PushTextRenderingModeScope : IDisposable { public void Dispose() { } }
    public readonly struct MappedDeviceBitmapScope : IDisposable { readonly IDeviceBitmap _of; internal MappedDeviceBitmapScope(IDeviceBitmap of) => _of = of; public void Dispose() => _of?.Unmap(); }

    public static class CommandListExtensions { public static CommandListDrawingScope UseBeginDraw(this ICommandList list, IDeviceContext deviceContext) => new(list, deviceContext); }
    public static class DeviceImageExtensions
    {
        public static RectFloat GetLocalBounds(this IDeviceImage image, IDeviceContext deviceContext) => deviceContext.GetImageLocalBounds(image);
        public static RectFloat GetWorldBounds(this IDeviceImage image, IDeviceContext deviceContext) => deviceContext.GetImageWorldBounds(image);
    }
    public static class DeviceEffectExtensions
    {
        public static void InvalidateInputRectangle(this IDeviceEffect effect, IDeviceContext deviceContext, int input, RectFloat inputRect) { }
        public static TEffect Initialize<TEffect>(this TEffect effect, Action<TEffect> initFunction) where TEffect : IDeviceEffect { initFunction(effect); return effect; }
    }
    public static unsafe class DeviceBitmapExtensions
    {
        public static MappedDeviceBitmapScope UseMap(this IDeviceBitmap bitmap, MapOptions options, out MappedRect mappedRect) { mappedRect = bitmap.Map(options); return new(bitmap); }
        public static void CopyFromBitmap(this IDeviceBitmap to, IDeviceBitmap bitmap, in RectInt32? srcRect = null) => to.CopyFromBitmap(null, bitmap, srcRect);
        public static void CopyFromDeviceContext(this IDeviceBitmap to, IDeviceContext deviceContext, in RectInt32? srcRect = null) => to.CopyFromDeviceContext(null, deviceContext, srcRect);
        public static void CopyFromBitmapLock(this IDeviceBitmap to, in RectInt32? dstRect, IBitmapLock src) => to.CopyFromMemory(dstRect, src.Buffer, src.BufferStride);
        public static void CopyFromBitmap(this IDeviceBitmap to, Point2Int32? dstOffset, IBitmap source, in RectInt32? srcRect)
        {
            var from = srcRect ?? new RectInt32(0, 0, source.Size.Width, source.Size.Height);
            using var l = source.Lock(from, BitmapLockOptions.Read);
            to.CopyFromMemory(new RectInt32(dstOffset ?? default, from.Size), l.Buffer, l.BufferStride);
        }
        public static void CopyFromBitmap(this IDeviceBitmap to, IBitmap source) => to.CopyFromBitmap(null, source, null);
        public static void CopyFromRegion<TPixel>(this IDeviceBitmap to, Point2Int32? dstOffset, RegionPtr<TPixel> region) where TPixel : unmanaged => to.CopyFromMemory(new RectInt32(dstOffset ?? default, region.Size), region.Ptr, region.Stride);
    }
    public static class BufferPrecisionExtensions { public static int GetComponentSize(this BufferPrecision precision) => precision switch { BufferPrecision.UInt8Normalized or BufferPrecision.UInt8NormalizedSrgb => 1, BufferPrecision.Float32 => 4, BufferPrecision.Unknown => 0, _ => 2 }; }

    // ---- colours
    public static class DeviceColorContextFactoryExtensions
    {
        static Context On(IDeviceColorContextFactory f) => f as Context ?? (f as EffectRoom)?.On ?? throw Lack.Of("this device context");
        public static IDeviceColorContext CreateColorContext(this IDeviceColorContextFactory f, KnownColorSpace space) => space switch
        {
            KnownColorSpace.Srgb => f.CreateColorContext(DeviceColorSpace.Srgb), KnownColorSpace.ScRgb => f.CreateColorContext(DeviceColorSpace.ScRgb),
            KnownColorSpace.DisplayP3 => On(f).Colors(Profile.DisplayP3), KnownColorSpace.AdobeRgb => On(f).Colors(Profile.AdobeRgb), KnownColorSpace.ProPhotoRgb => On(f).Colors(Profile.ProPhotoRgb), _ => throw Lack.Of("the colours " + space),
        };
        public static IDeviceColorContext CreateColorContext(this IDeviceColorContextFactory f, ExifColorSpace space) => space == ExifColorSpace.AdobeRgb ? On(f).Colors(Profile.AdobeRgb) : f.CreateColorContext(DeviceColorSpace.Srgb);
        public static IDeviceColorContext CreateColorContext(this IDeviceColorContextFactory f, IReadOnlyList<byte> profile) => f.CreateColorContext(profile.ToArray().AsSpan());
        public static IDeviceColorContext CreateColorContext(this IDeviceColorContextFactory f, IReadOnlyList<byte> profile, int start, int length) => f.CreateColorContext(profile.Skip(start).Take(length).ToArray().AsSpan());
        public static IDeviceColorContext TryCreateLinearizedColorContext(this IDeviceColorContextFactory f, IDeviceColorContext from)
            => from.ColorSpace is DeviceColorSpace.Srgb or DeviceColorSpace.ScRgb ? f.CreateColorContext(DeviceColorSpace.ScRgb) : from is ColorContext { Profile: { } p } ? On(f).Colors(p.Straight()) : null;
        public static IDeviceColorContext CreateLinearizedColorContextOrScRgb(this IDeviceColorContextFactory f, IDeviceColorContext from) => f.TryCreateLinearizedColorContext(from) ?? f.CreateColorContext(DeviceColorSpace.ScRgb);
        public static IDeviceColorContext CreateDefaultColorContext(this IDeviceColorContextFactory f, in PixelFormat format) => f.CreateColorContext(format == PixelFormats.Prgba128Float || format == PixelFormats.Rgba128Float || format == PixelFormats.Prgba64Half ? DeviceColorSpace.ScRgb : DeviceColorSpace.Srgb);
        public static IDeviceColorContext TryCreateDefaultColorContext(this IDeviceColorContextFactory f, in PixelFormat format) => f.CreateDefaultColorContext(format);
        public static bool TryCreateDefaultColorContext(this IDeviceColorContextFactory f, in PixelFormat format, out IDeviceColorContext made) { made = f.CreateDefaultColorContext(format); return true; }
    }
    public static class DeviceEffectContextExtensions { public static IDirect2DFactory GetFactory(this IDeviceEffectContext c) => Refs.Of(Gpu.It.Factory); }

    // ---- the factory and shapes
    public static class Direct2DFactory { public static IDirect2DFactory Create() => Refs.Of(Gpu.It.Factory); }
    public static unsafe class Direct2DFactoryExtensions
    {
        public static IDeviceContext CreateBitmapDeviceContext(this IDirect2DFactory f, IBitmap bitmap) => f.CreateBitmapDeviceContext(bitmap, default);
        public static IGeometryGroup CreateGeometryGroup(this IDirect2DFactory f, FillMode mode, IReadOnlyList<IGeometry> all) => f.CreateGeometryGroup(mode, all.ToArray().AsSpan());
        public static IGeometryGroup CreateGeometryGroup(this IDirect2DFactory f, FillMode mode, IReadOnlyList<IGeometry> all, int start, int length) => f.CreateGeometryGroup(mode, all.Skip(start).Take(length).ToArray().AsSpan());
        public static IStrokeStyle CreateStrokeStyle(this IDirect2DFactory f, in StrokeStyleProperties p) => f.CreateStrokeStyle(p, default);
        public static IStrokeStyle CreateStrokeStyle(this IDirect2DFactory f, CapStyle startCap, CapStyle endCap, CapStyle dashCap, LineJoin lineJoin, float miterLimit, DashStyle dashStyle, float dashOffset, StrokeTransformType transformType) => f.CreateStrokeStyle(startCap, endCap, dashCap, lineJoin, miterLimit, dashStyle, dashOffset, default, transformType);
        public static IStrokeStyle CreateStrokeStyle(this IDirect2DFactory f, CapStyle startCap, CapStyle endCap, CapStyle dashCap, LineJoin lineJoin, float miterLimit, DashStyle dashStyle, float dashOffset, ReadOnlySpan<float> dashes, StrokeTransformType transformType)
            => f.CreateStrokeStyle(new StrokeStyleProperties { StartCap = startCap, EndCap = endCap, DashCap = dashCap, LineJoin = lineJoin, MiterLimit = miterLimit, DashStyle = dashStyle, DashOffset = dashOffset, TransformType = transformType }, dashes);

        public static IPathGeometry CombineGeometries(this IDirect2DFactory f, IGeometry a, IGeometry b, GeometryCombineMode mode, in Matrix3x2Float? its = null, float? fine = null) => a.CombineWithGeometry(b, mode, its, fine);
        public static IGeometry CreateGeometryFromTextLayout(this IDirect2DFactory f, ITextLayout text, float originX = 0, float originY = 0, bool isPixelSnappingDisabled = false, in Matrix3x2Float? transform = null, float pixelsPerDip = 1)
        {
            using var to = new Outliner { NoSnapping = isPixelSnappingDisabled, Transform = transform ?? Matrix3x2Float.Identity, PixelsPerDip = pixelsPerDip };
            ((TextLayout)text).Draw(to, originX, originY);
            if (to.Found.Count == 0) return f.CreateEmptyGeometry();
            var all = f.CreateGeometryGroup(FillMode.Winding, to.Found.ToArray().AsSpan());
            foreach (var one in to.Found) one.Dispose();
            return all;
        }
        public static IGeometry CreateGeometryFromTextLayout(this IDirect2DFactory f, ITextLayout text, Point2Float origin, bool isPixelSnappingDisabled = false, in Matrix3x2Float? transform = null, float pixelsPerDip = 1) => f.CreateGeometryFromTextLayout(text, origin.X, origin.Y, isPixelSnappingDisabled, transform, pixelsPerDip);

        static IPathGeometry Path(IDirect2DFactory f, Point2Float from, bool close, FillMode mode, Action<IGeometrySink> draw)
        {
            var made = f.CreatePathGeometry();
            using var to = made.Open();
            to.SetFillMode(mode);
            to.BeginFigure(from, FigureBegin.Filled);
            draw(to);
            to.EndFigure(close ? FigureEnd.Closed : FigureEnd.Open);
            to.Close();
            return made;
        }
        public static IPathGeometry CreateArcPathGeometry(this IDirect2DFactory f, Point2Float startPoint, in ArcSegment arc) { var a = arc; return Path(f, startPoint, false, FillMode.Alternate, to => to.AddArc(a)); }
        public static IPathGeometry CreateArcPathGeometry(this IDirect2DFactory f, Point2Float startPoint, Point2Float endPoint, SizeFloat size, float rotationAngle, SweepDirection sweepDirection, ArcSize arcSize) => f.CreateArcPathGeometry(startPoint, new ArcSegment(endPoint, size, rotationAngle, sweepDirection, arcSize));
        public static IPathGeometry CreateBezierPathGeometry(this IDirect2DFactory f, Point2Float a, Point2Float b, Point2Float c, Point2Float d, FillMode mode = 0) => f.CreateBezierPathGeometry(a, new BezierSegment(b, c, d), mode);
        public static IPathGeometry CreateBezierPathGeometry(this IDirect2DFactory f, Point2Float startPoint, in BezierSegment bezier, FillMode mode = 0) { var b = bezier; return Path(f, startPoint, false, mode, to => to.AddBezier(b)); }
        public static IPathGeometry CreateBeziersPathGeometry(this IDirect2DFactory f, Point2Float startPoint, ReadOnlySpan<BezierSegment> beziers, FillMode mode = 0) { var all = beziers.ToArray(); return Path(f, startPoint, false, mode, to => to.AddBeziers(all)); }
        public static IPathGeometry CreateBeziersPathGeometry(this IDirect2DFactory f, ReadOnlySpan<Point2Float> p, FillMode mode = 0)
        {
            var all = new BezierSegment[(p.Length - 1) / 3];
            for (int i = 0; i < all.Length; i++) all[i] = new(p[i * 3 + 1], p[i * 3 + 2], p[i * 3 + 3]);
            return f.CreateBeziersPathGeometry(p[0], all, mode);
        }
        // (a soft line through all points, as GDI+ draws it)
        public static IPathGeometry CreateCurvePathGeometry(this IDirect2DFactory f, ReadOnlySpan<Point2Float> p, FillMode mode = 0)
        {
            var all = new BezierSegment[p.Length - 1];
            for (int i = 0; i < all.Length; i++)
            {
                Point2Float a = p[Math.Max(0, i - 1)], b = p[i], c = p[i + 1], d = p[Math.Min(p.Length - 1, i + 2)];
                all[i] = new(new Point2Float(b.X + (c.X - a.X) / 6, b.Y + (c.Y - a.Y) / 6), new Point2Float(c.X - (d.X - b.X) / 6, c.Y - (d.Y - b.Y) / 6), c);
            }
            return f.CreateBeziersPathGeometry(p[0], all, mode);
        }
        public static IPathGeometry CreateLinesPathGeometry(this IDirect2DFactory f, ReadOnlySpan<Point2Float> points, FillMode mode = 0) { var all = points.ToArray(); return Path(f, all[0], false, mode, to => to.AddLines(all.AsSpan(1))); }
        public static IPathGeometry CreateLinePathGeometry(this IDirect2DFactory f, Point2Float a, Point2Float b) => f.CreateLinesPathGeometry(new[] { a, b });
        public static IPathGeometry CreatePolygonPathGeometry(this IDirect2DFactory f, ReadOnlySpan<Point2Float> points, FillMode mode = 0) { var all = points.ToArray(); return Path(f, all[0], true, mode, to => to.AddLines(all.AsSpan(1))); }
        public static IGeometry CreateEmptyGeometry(this IDirect2DFactory f) => f.CreateRectangleGeometry(new RectFloat(0, 0, 0, 0));
        public static IGeometry CreateInfiniteGeometry(this IDirect2DFactory f) => f.CreateRectangleGeometry(new RectFloat(-(1 << 21), -(1 << 21), 1 << 22, 1 << 22));
        public static IGeometry CreateGeometryFromPathMarkup(this IDirect2DFactory f, string source) => PathMarkup.Read(f, source);

        public static IBitmapSource<TPixel> CreateBitmapSourceFromDrawing<TPixel>(this IDirect2DFactory f, SizeInt32 size, Action<IDeviceContext> draw) where TPixel : unmanaged => f.CreateBitmapSourceFromDrawing<TPixel>(size, DevicePixelFormats.Prgba128Float, draw);
        public static IBitmapSource<TPixel> CreateBitmapSourceFromDrawing<TPixel>(this IDirect2DFactory f, SizeInt32 size, DevicePixelFormat buffer, Action<IDeviceContext> draw) where TPixel : unmanaged
        {
            using var on = Gpu.It.Create();
            using var list = on.CreateCommandList();
            using (list.UseBeginDraw(on)) draw(on);
            return on.CreateBitmapSourceFromImage<TPixel>(size, list);
        }
        public static IBitmapSource<TPixel> CreateBitmapSourceFromImage<TPixel>(this IDirect2DFactory f, SizeInt32 size, Func<IDeviceContext, IDeviceImage> make) where TPixel : unmanaged { var on = Gpu.It.Create(); return on.CreateBitmapSourceFromImage<TPixel>(size, make(on)); }
        public static IBitmapSource<TPixel> CreateBitmapSourceFromImage<TPixel>(this IDirect2DFactory f, SizeInt32 size, DevicePixelFormat buffer, Func<IDeviceContext, IDeviceImage> make) where TPixel : unmanaged => f.CreateBitmapSourceFromImage<TPixel>(size, make);

        // A shader of ComputeSharp, in the packet that it makes for this.
        public static void RegisterEffectFromBlob(this IDirect2DFactory f, ReadOnlyMemory<byte> blob)
        {
            var of = global::ComputeSharp.D2D1.Interop.D2D1EffectRegistrationData.V1.Load(blob);
            var names = new List<IntPtr>();
            var all = new Binding[of.PropertyBindings.Length];
            try
            {
                for (int i = 0; i < all.Length; i++)
                {
                    var b = of.PropertyBindings.Span[i];
                    var name = Marshal.StringToHGlobalUni(b.PropertyName);
                    names.Add(name);
                    all[i] = new() { Name = name, Set = (IntPtr)b.SetFunction, Get = (IntPtr)b.GetFunction };
                }
                if (Own.On) { Told.Register(of.ClassId, of.PropertyXml, of.PropertyBindings.ToArray().Select(b => (b.PropertyName, (IntPtr)b.SetFunction, (IntPtr)b.GetFunction)).ToArray(), (IntPtr)of.EffectFactory); return; }
                fixed (Binding* p = all) ((Factory)f).Register(of.ClassId, of.PropertyXml, p, all.Length, (IntPtr)of.EffectFactory);
            }
            finally { foreach (var n in names) Marshal.FreeHGlobal(n); }
        }
        struct Binding { public IntPtr Name, Set, Get; }
    }

    public static class GeometryExtensions
    {
        delegate void Into(IGeometrySink to);
        static IPathGeometry Made(Into how) { var made = Gpu.It.Factory.CreatePathGeometry(); using var to = made.Open(); how(to); to.Close(); return made; }
        public static IPathGeometry CombineWithGeometry(this IGeometry g, IGeometry with, GeometryCombineMode mode, in Matrix3x2Float? its = null, float? fine = null) { var m = its; return Made(to => g.CombineWithGeometry((ISimplifiedGeometrySink)to, with, mode, m, fine)); }
        public static IPathGeometry Outline(this IGeometry g, in Matrix3x2Float? world = null, float? fine = null) { var m = world; return Made(to => g.Outline(to, m, fine)); }
        public static IPathGeometry Simplify(this IGeometry g, GeometrySimplificationOption option = GeometrySimplificationOption.Lines, in Matrix3x2Float? world = null, float? fine = null) { var m = world; return Made(to => g.Simplify(to, option, m, fine)); }
        public static IPathGeometry Widen(this IGeometry g, float width, IStrokeStyle style = null, in Matrix3x2Float? world = null, float? fine = null) { var m = world; return Made(to => g.Widen(to, width, style, m, fine)); }
        public static Point2Float ComputePointAtLength(this IGeometry g, float length) => g.ComputePointAtLength(length, null, null, out _);
        public static Point2Float ComputePointAtLength(this IGeometry g, float length, out Vector2Float along) => g.ComputePointAtLength(length, null, null, out along);
        public static Point2Float ComputePointAtLength(this IGeometry g, float length, in Matrix3x2Float world) => g.ComputePointAtLength(length, world, null, out _);
        public static Point2Float ComputePointAtLength(this IGeometry g, float length, in Matrix3x2Float world, out Vector2Float along) => g.ComputePointAtLength(length, world, null, out along);
        public static Point2Float ComputePointAtLength(this IGeometry g, float length, float fine) => g.ComputePointAtLength(length, null, fine, out _);
        public static Point2Float ComputePointAtLength(this IGeometry g, float length, float fine, out Vector2Float along) => g.ComputePointAtLength(length, null, fine, out along);
    }

    // A shape in letters and numbers: "M 0,0 L 10,0 A 5,5 0 0 1 …" (as in SVG and XAML).
    static class PathMarkup
    {
        public static IGeometry Read(IDirect2DFactory f, string s)
        {
            int at = 0;
            bool More() { while (at < s.Length && (char.IsWhiteSpace(s[at]) || s[at] == ',')) at++; return at < s.Length && (char.IsDigit(s[at]) || "+-.".Contains(s[at])); }
            float N()
            {
                if (!More()) throw new FormatException("a number is missing at " + at);
                int from = at++;
                bool dot = s[from] == '.';
                while (at < s.Length && (char.IsDigit(s[at]) || s[at] == '.' && !dot || "eE".Contains(s[at]) || "+-".Contains(s[at]) && "eE".Contains(s[at - 1]))) dot |= s[at++] == '.';
                return float.Parse(s.AsSpan(from, at - from), System.Globalization.CultureInfo.InvariantCulture);
            }
            bool Flag() { if (!More()) throw new FormatException("a 0 or 1 is missing at " + at); return s[at++] == '1'; }
            var made = f.CreatePathGeometry();
            using var to = made.Open();
            Point2Float here = default, first = default, last = default; bool open = false; char before = ' ';
            to.SetFillMode(FillMode.Alternate);
            void Begin() { if (!open) { to.BeginFigure(here, FigureBegin.Filled); first = here; open = true; } }
            while (true)
            {
                while (at < s.Length && (char.IsWhiteSpace(s[at]) || s[at] == ',')) at++;
                if (at >= s.Length) break;
                char c = s[at++]; bool by = char.IsLower(c); char k = char.ToUpperInvariant(c);
                if (k == 'F') { to.SetFillMode(N() == 0 ? FillMode.Alternate : FillMode.Winding); continue; }
                if (k == 'Z') { if (open) to.EndFigure(FigureEnd.Closed); open = false; here = first; before = k; continue; }
                Point2Float Pt() { float x = N(), y = N(); return by ? new(here.X + x, here.Y + y) : new(x, y); }
                Point2Float Turned() => new(2 * here.X - last.X, 2 * here.Y - last.Y);
                bool start = true;
                while (start || More())
                {
                    if (k == 'M' && start) { if (open) to.EndFigure(FigureEnd.Open); open = false; here = Pt(); first = here; start = false; continue; }
                    start = false;
                    Begin();
                    switch (k)
                    {
                        case 'M': case 'L': here = Pt(); to.AddLine(here); break;
                        case 'H': here = new(N() + (by ? here.X : 0), here.Y); to.AddLine(here); break;
                        case 'V': here = new(here.X, N() + (by ? here.Y : 0)); to.AddLine(here); break;
                        case 'C': { var a = Pt(); var b = Pt(); var e = Pt(); to.AddBezier(new(a, b, e)); last = b; here = e; break; }
                        case 'S': { var a = before is 'C' or 'S' ? Turned() : here; var b = Pt(); var e = Pt(); to.AddBezier(new(a, b, e)); last = b; here = e; break; }
                        case 'Q': { var a = Pt(); var e = Pt(); to.AddQuadraticBezier(new(a, e)); last = a; here = e; break; }
                        case 'T': { var a = before is 'Q' or 'T' ? Turned() : here; var e = Pt(); to.AddQuadraticBezier(new(a, e)); last = a; here = e; break; }
                        case 'A': { var size = new SizeFloat(N(), N()); float turn = N(); bool large = Flag(), sweep = Flag(); var e = Pt(); to.AddArc(new(e, size, turn, sweep ? SweepDirection.Clockwise : SweepDirection.Counterclockwise, large ? ArcSize.Large : ArcSize.Small)); here = e; break; }
                        default: throw new FormatException("unknown letter " + c);
                    }
                    before = k;
                }
                before = k;
            }
            if (open) to.EndFigure(FigureEnd.Open);
            to.Close();
            return made;
        }
    }

    // ---- drawing, said in other ways
    public static unsafe class DeviceContextExtensions
    {
        public static void DrawSpriteBatch(this IDeviceContext deviceContext, ISpriteBatch spriteBatch, IDeviceBitmap bitmap, InterpolationMode interpolationMode = InterpolationMode.Linear, SpriteOptions spriteOptions = SpriteOptions.None) => deviceContext.DrawSpriteBatch(spriteBatch, 0, spriteBatch.SpriteCount, bitmap, interpolationMode, spriteOptions);
        public static IDeviceColorContext GetColorContext(this IDeviceContext c) => Refs.Of(((Context)c).Working);
        public static bool IsSupported(this IDeviceContext c, DeviceContextType type, DevicePixelFormat? pixelFormat = null, DeviceContextUsage? usage = null) => true;
        public static bool IsSoftwareContext(this IDeviceContext c) => !Gpu.It.Real;
        public static PushTargetScope UseTarget(this IDeviceContext c, IDeviceImage target) => new(c, target);
        public static PushPrimitiveBlendScope UsePrimitiveBlend(this IDeviceContext c, PrimitiveBlend blend) => new(c, blend);
        public static IDrawingStateBlock SaveDrawingState(this IDeviceContext c) { var made = c.Factory.CreateDrawingStateBlock(); c.SaveDrawingState(made); return made; }
        public static DrawingScope UseBeginDraw(this IDeviceContext c) => new(c);
        public static PushTransformScope UseTransform(this IDeviceContext c, in Matrix3x2Float m, MatrixMultiplyOrder order = 0) => new(c, m, order);
        public static PushTransformScope UseTranslateTransform(this IDeviceContext c, Vector2Float o, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.Translation(o), order);
        public static PushTransformScope UseTranslateTransform(this IDeviceContext c, Point2Float o, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.Translation(o), order);
        public static PushTransformScope UseTranslateTransform(this IDeviceContext c, float dx, float dy, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.Translation(dx, dy), order);
        public static PushTransformScope UseScaleTransform(this IDeviceContext c, Vector2Float s, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.Scaling(s), order);
        public static PushTransformScope UseScaleTransform(this IDeviceContext c, float sx, float sy, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.Scaling(sx, sy), order);
        public static PushTransformScope UseScaleAtTransform(this IDeviceContext c, Vector2Float s, Point2Float at, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.ScalingAt(s, at), order);
        public static PushTransformScope UseScaleAtTransform(this IDeviceContext c, float sx, float sy, Point2Float at, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.ScalingAt(sx, sy, at), order);
        public static PushTransformScope UseScaleAtTransform(this IDeviceContext c, float sx, float sy, float x, float y, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.ScalingAt(sx, sy, x, y), order);
        public static PushTransformScope UseRotateTransform(this IDeviceContext c, float angle, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.Rotation(angle), order);
        public static PushTransformScope UseRotateAtTransform(this IDeviceContext c, float angle, Point2Float at, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.RotationAt(angle, at.X, at.Y), order);
        public static PushTransformScope UseRotateAtTransform(this IDeviceContext c, float angle, float x, float y, MatrixMultiplyOrder order = 0) => new(c, Matrix3x2Float.RotationAt(angle, x, y), order);
        public static PushAxisAlignedClipScope UseAxisAlignedClip(this IDeviceContext c, RectFloat r, AntialiasMode mode) { c.PushAxisAlignedClip(r, mode); return new(c); }
        public static PushAntialiasModeScope UseAntialiasMode(this IDeviceContext c, AntialiasMode mode) => new(c, mode);
        public static PushTextAntialiasModeScope UseTextAntialiasMode(this IDeviceContext c, TextAntialiasMode mode) => new(c, mode);
        public static PushTextRenderingModeScope UseTextRenderingMode(this IDeviceContext c, TextRenderingMode mode) => default;
        public static PushTextRenderingParametersScope UseTextRenderingParameters(this IDeviceContext c, ITextRenderingParameters p) => new(c, p);
        public static PushEffectBufferPrecisionScope UseEffectBufferPrecision(this IDeviceContext c, BufferPrecision p) => new(c, p);
        public static ICompatibleDeviceContext CreateCompatibleDeviceContext(this IDeviceContext c, SizeFloat size, SizeInt32 pixels, DxgiFormat format, AlphaMode alpha, CompatibleDeviceContextOptions options = 0) => c.CreateCompatibleDeviceContext(size, pixels, new DevicePixelFormat(format, alpha), options);

        public static IDeviceBitmap CreateBitmap(this IDeviceContext c, SizeInt32 size, in BitmapProperties p) => c.CreateBitmap(size, null, 0, p);
        public static IDeviceBitmap CreateBitmap(this IDeviceContext c, SizeInt32 size, DevicePixelFormat f, float dpiX = 96, float dpiY = 96, BitmapOptions options = 0, IDeviceColorContext colors = null) => c.CreateBitmap(size, null, 0, new BitmapProperties(f, dpiX, dpiY, options, colors));
        public static IDeviceBitmap CreateBitmap(this IDeviceContext c, SizeInt32 size, void* data, int stride, DxgiFormat f, AlphaMode a, float dpiX = 96, float dpiY = 96, BitmapOptions options = 0, IDeviceColorContext colors = null) => c.CreateBitmap(size, data, stride, new BitmapProperties(f, a, dpiX, dpiY, options, colors));
        public static IDeviceBitmap CreateBitmap(this IDeviceContext c, SizeInt32 size, void* data, int stride, DevicePixelFormat f, float dpiX = 96, float dpiY = 96, BitmapOptions options = 0, IDeviceColorContext colors = null) => c.CreateBitmap(size, data, stride, new BitmapProperties(f, dpiX, dpiY, options, colors));
        public static IDeviceBitmap CreateBitmap(this IDeviceContext c, SizeInt32 size, DxgiFormat f, AlphaMode a, float dpiX = 96, float dpiY = 96, BitmapOptions options = 0, IDeviceColorContext colors = null) => c.CreateBitmap(size, null, 0, new BitmapProperties(f, a, dpiX, dpiY, options, colors));
        public static IDeviceBitmap CreateSharedBitmap(this IDeviceContext c, IBitmap bitmap, in SharedBitmapProperties? p = null) => c.CreateBitmap(bitmap);
        public static IDeviceBitmap CreateSharedBitmap(this IDeviceContext c, IBitmap bitmap, RectInt32 rect, in SharedBitmapProperties? p = null)
        {
            using var l = bitmap.Lock(rect, BitmapLockOptions.Read);
            var (f, a) = Formats.Of(bitmap.PixelFormat, AlphaMode.Premultiplied);
            return c.CreateBitmap(rect.Size, l.Buffer, l.BufferStride, new BitmapProperties(f, a));
        }
        static BrushProperties Usual(float opacity, in Matrix3x2Float? transform) => new() { Opacity = opacity, Transform = transform ?? Matrix3x2Float.Identity };
        public static IBitmapBrush CreateBitmapBrush(this IDeviceContext c, IDeviceBitmap bitmap, ExtendMode x = 0, ExtendMode y = 0, InterpolationMode how = InterpolationMode.Linear, float opacity = 1, in Matrix3x2Float? transform = null) => c.CreateBitmapBrush(bitmap, new BitmapBrushProperties { ExtendModeX = x, ExtendModeY = y, InterpolationMode = how }, Usual(opacity, transform));
        public static IImageBrush CreateImageBrush(this IDeviceContext c, IDeviceImage image, RectFloat source, ExtendMode x = 0, ExtendMode y = 0, InterpolationMode how = InterpolationMode.Linear, float opacity = 1, in Matrix3x2Float? transform = null) => c.CreateImageBrush(image, new ImageBrushProperties { SourceRectangle = source, ExtendModeX = x, ExtendModeY = y, InterpolationMode = how }, Usual(opacity, transform));
        public static ILinearGradientBrush CreateLinearGradientBrush(this IDeviceContext c, Point2Float a, Point2Float b, IGradientStopCollection stops, float opacity = 1, in Matrix3x2Float? transform = null) => c.CreateLinearGradientBrush(new LinearGradientBrushProperties { StartPoint = a, EndPoint = b }, Usual(opacity, transform), stops);
        public static IRadialGradientBrush CreateRadialGradientBrush(this IDeviceContext c, Point2Float center, Point2Float offset, float rx, float ry, IGradientStopCollection stops, float opacity = 1, in Matrix3x2Float? transform = null) => c.CreateRadialGradientBrush(new RadialGradientBrushProperties { Center = center, GradientOriginOffset = offset, RadiusX = rx, RadiusY = ry }, Usual(opacity, transform), stops);
        public static ISolidColorBrush CreateSolidColorBrush(this IDeviceContext c, ColorRgba128Float color, float opacity = 1, in Matrix3x2Float? transform = null) => c.CreateSolidColorBrush(color, Usual(opacity, transform));

        public static void DrawImage(this IDeviceContext c, IDeviceImage image, RectFloat to, in RectFloat? part = null, InterpolationMode how = InterpolationMode.Linear, CompositeMode mode = 0)
        {
            var from = part ?? c.GetImageLocalBounds(image);
            using var moved = new PushTransformScope(c, Matrix3x2Float.Scaling(to.Width / from.Width, to.Height / from.Height) * Matrix3x2Float.Translation(to.X, to.Y), MatrixMultiplyOrder.Prepend);
            c.DrawImage(image, new Point2Float(0, 0), from, how, mode);
        }
        static RectFloat R(float x, float y, float w, float h) => new(x, y, w, h);
        static RectFloat R(Point2Float p, SizeFloat s) => new(p.X, p.Y, s.Width, s.Height);
        static RectFloat R(float x, float y, SizeFloat s) => new(x, y, s.Width, s.Height);
        static RectFloat R(Point2Float p, float w, float h) => new(p.X, p.Y, w, h);
        public static void DrawEllipse(this IDeviceContext c, Point2Float center, float radius, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawEllipse(new Ellipse(center, radius), brush, strokeWidth, strokeStyle);
        public static void DrawEllipse(this IDeviceContext c, Point2Float center, float rx, float ry, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawEllipse(new Ellipse(center, rx, ry), brush, strokeWidth, strokeStyle);
        public static void DrawEllipse(this IDeviceContext c, float x, float y, float radius, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawEllipse(new Ellipse(x, y, radius), brush, strokeWidth, strokeStyle);
        public static void DrawEllipse(this IDeviceContext c, float x, float y, float rx, float ry, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawEllipse(new Ellipse(x, y, rx, ry), brush, strokeWidth, strokeStyle);
        public static void DrawEllipse(this IDeviceContext c, RectFloat b, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawEllipse(new Ellipse(b.X + b.Width / 2, b.Y + b.Height / 2, b.Width / 2, b.Height / 2), brush, strokeWidth, strokeStyle);
        public static void DrawLine(this IDeviceContext c, float x1, float y1, float x2, float y2, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawLine(new Point2Float(x1, y1), new Point2Float(x2, y2), brush, strokeWidth, strokeStyle);
        public static void DrawRectangle(this IDeviceContext c, Point2Float p, SizeFloat s, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRectangle(R(p, s), brush, strokeWidth, strokeStyle);
        public static void DrawRectangle(this IDeviceContext c, float x, float y, SizeFloat s, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRectangle(R(x, y, s), brush, strokeWidth, strokeStyle);
        public static void DrawRectangle(this IDeviceContext c, Point2Float p, float w, float h, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRectangle(R(p, w, h), brush, strokeWidth, strokeStyle);
        public static void DrawRectangle(this IDeviceContext c, float x, float y, float w, float h, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRectangle(R(x, y, w, h), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, RectFloat r, float radius, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(r, radius), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, Point2Float p, SizeFloat s, float radius, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(p, s), radius), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, float x, float y, SizeFloat s, float radius, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(x, y, s), radius), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, Point2Float p, float w, float h, float radius, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(p, w, h), radius), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, float x, float y, float w, float h, float radius, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(x, y, w, h), radius), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, RectFloat r, float rx, float ry, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(r, rx, ry), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, Point2Float p, SizeFloat s, float rx, float ry, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(p, s), rx, ry), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, float x, float y, SizeFloat s, float rx, float ry, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(x, y, s), rx, ry), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, Point2Float p, float w, float h, float rx, float ry, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(p, w, h), rx, ry), brush, strokeWidth, strokeStyle);
        public static void DrawRoundedRectangle(this IDeviceContext c, float x, float y, float w, float h, float rx, float ry, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => c.DrawRoundedRectangle(new RoundedRect(R(x, y, w, h), rx, ry), brush, strokeWidth, strokeStyle);
        public static void DrawText(this IDeviceContext c, string text, ITextFormat format, Point2Float p, SizeFloat s, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont, TextMeasuringMode measuring = 0) => c.DrawText(text, format, R(p, s), brush, options, measuring);
        public static void DrawText(this IDeviceContext c, string text, ITextFormat format, Point2Float p, float w, float h, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont, TextMeasuringMode measuring = 0) => c.DrawText(text, format, R(p, w, h), brush, options, measuring);
        public static void DrawText(this IDeviceContext c, string text, ITextFormat format, float x, float y, SizeFloat s, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont, TextMeasuringMode measuring = 0) => c.DrawText(text, format, R(x, y, s), brush, options, measuring);
        public static void DrawText(this IDeviceContext c, string text, ITextFormat format, float x, float y, float w, float h, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont, TextMeasuringMode measuring = 0) => c.DrawText(text, format, R(x, y, w, h), brush, options, measuring);
        public static void DrawTextLayout(this IDeviceContext c, float x, float y, ITextLayout text, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont) => c.DrawTextLayout(new Point2Float(x, y), text, brush, options);
        public static void FillEllipse(this IDeviceContext c, Point2Float center, float radius, IDeviceBrush brush) => c.FillEllipse(new Ellipse(center, radius), brush);
        public static void FillEllipse(this IDeviceContext c, Point2Float center, float rx, float ry, IDeviceBrush brush) => c.FillEllipse(new Ellipse(center, rx, ry), brush);
        public static void FillEllipse(this IDeviceContext c, float x, float y, float radius, IDeviceBrush brush) => c.FillEllipse(new Ellipse(x, y, radius), brush);
        public static void FillEllipse(this IDeviceContext c, float x, float y, float rx, float ry, IDeviceBrush brush) => c.FillEllipse(new Ellipse(x, y, rx, ry), brush);
        public static void FillRectangle(this IDeviceContext c, Point2Float p, SizeFloat s, IDeviceBrush brush) => c.FillRectangle(R(p, s), brush);
        public static void FillRectangle(this IDeviceContext c, float x, float y, SizeFloat s, IDeviceBrush brush) => c.FillRectangle(R(x, y, s), brush);
        public static void FillRectangle(this IDeviceContext c, Point2Float p, float w, float h, IDeviceBrush brush) => c.FillRectangle(R(p, w, h), brush);
        public static void FillRectangle(this IDeviceContext c, float x, float y, float w, float h, IDeviceBrush brush) => c.FillRectangle(R(x, y, w, h), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, RectFloat r, float radius, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(r, radius), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, Point2Float p, SizeFloat s, float radius, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(p, s), radius), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, float x, float y, SizeFloat s, float radius, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(x, y, s), radius), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, Point2Float p, float w, float h, float radius, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(p, w, h), radius), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, float x, float y, float w, float h, float radius, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(x, y, w, h), radius), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, RectFloat r, float rx, float ry, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(r, rx, ry), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, Point2Float p, SizeFloat s, float rx, float ry, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(p, s), rx, ry), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, float x, float y, SizeFloat s, float rx, float ry, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(x, y, s), rx, ry), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, Point2Float p, float w, float h, float rx, float ry, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(p, w, h), rx, ry), brush);
        public static void FillRoundedRectangle(this IDeviceContext c, float x, float y, float w, float h, float rx, float ry, IDeviceBrush brush) => c.FillRoundedRectangle(new RoundedRect(R(x, y, w, h), rx, ry), brush);
        static LayerParameters Sheet(in RectFloat? bounds, IGeometry mask, AntialiasMode mode, in Matrix3x2Float? transform, float opacity, IDeviceBrush brush, LayerOptions options)
            => new() { ContentBounds = bounds ?? new RectFloat(-(1 << 22), -(1 << 22), 1 << 23, 1 << 23), GeometricMask = mask, MaskAntialiasMode = mode, MaskTransform = transform ?? Matrix3x2Float.Identity, Opacity = opacity, OpacityBrush = brush, LayerOptions = options };
        public static void PushLayer(this IDeviceContext c, in RectFloat? contentBounds = null, IGeometry geometricMask = null, AntialiasMode maskAntialiasMode = 0, in Matrix3x2Float? maskTransform = null, float opacity = 1, IDeviceBrush opacityBrush = null, LayerOptions layerOptions = 0, IDeviceLayer layer = null)
            => c.PushLayer(Sheet(contentBounds, geometricMask, maskAntialiasMode, maskTransform, opacity, opacityBrush, layerOptions), layer);
        public static PushLayerScope UseLayer(this IDeviceContext c, in RectFloat? contentBounds = null, IGeometry geometricMask = null, AntialiasMode maskAntialiasMode = 0, in Matrix3x2Float? maskTransform = null, float opacity = 1, IDeviceBrush opacityBrush = null, LayerOptions layerOptions = 0, IDeviceLayer layer = null)
        {
            c.PushLayer(Sheet(contentBounds, geometricMask, maskAntialiasMode, maskTransform, opacity, opacityBrush, layerOptions), layer);
            return new(c);
        }
        static void D(IDeviceContext c, IGeometry g, IDeviceBrush brush, float width, IStrokeStyle style) { c.DrawGeometry(g, brush, width, style); g.Dispose(); }
        static void F(IDeviceContext c, IGeometry g, IDeviceBrush brush, IDeviceBrush opacity) { c.FillGeometry(g, brush, opacity); g.Dispose(); }
        public static void DrawArc(this IDeviceContext c, Point2Float from, in ArcSegment arc, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateArcPathGeometry(from, arc), brush, strokeWidth, strokeStyle);
        public static void FillArc(this IDeviceContext c, Point2Float from, in ArcSegment arc, IDeviceBrush brush, IDeviceBrush opacityBrush = null) => F(c, c.Factory.CreateArcPathGeometry(from, arc), brush, opacityBrush);
        public static void DrawArc(this IDeviceContext c, Point2Float from, Point2Float to, SizeFloat size, float turn, SweepDirection sweep, ArcSize large, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateArcPathGeometry(from, to, size, turn, sweep, large), brush, strokeWidth, strokeStyle);
        public static void FillArc(this IDeviceContext c, Point2Float from, Point2Float to, SizeFloat size, float turn, SweepDirection sweep, ArcSize large, IDeviceBrush brush, IDeviceBrush opacityBrush = null) => F(c, c.Factory.CreateArcPathGeometry(from, to, size, turn, sweep, large), brush, opacityBrush);
        public static void DrawBezier(this IDeviceContext c, Point2Float p1, Point2Float p2, Point2Float p3, Point2Float p4, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateBezierPathGeometry(p1, p2, p3, p4), brush, strokeWidth, strokeStyle);
        public static void FillBezier(this IDeviceContext c, Point2Float p1, Point2Float p2, Point2Float p3, Point2Float p4, IDeviceBrush brush, IDeviceBrush opacityBrush = null, FillMode mode = 0) => F(c, c.Factory.CreateBezierPathGeometry(p1, p2, p3, p4, mode), brush, opacityBrush);
        public static void DrawBezier(this IDeviceContext c, Point2Float from, in BezierSegment bezier, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateBezierPathGeometry(from, bezier), brush, strokeWidth, strokeStyle);
        public static void FillBezier(this IDeviceContext c, Point2Float from, in BezierSegment bezier, IDeviceBrush brush, IDeviceBrush opacityBrush = null, FillMode mode = 0) => F(c, c.Factory.CreateBezierPathGeometry(from, bezier, mode), brush, opacityBrush);
        public static void DrawBeziers(this IDeviceContext c, ReadOnlySpan<Point2Float> points, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateBeziersPathGeometry(points), brush, strokeWidth, strokeStyle);
        public static void FillBeziers(this IDeviceContext c, ReadOnlySpan<Point2Float> points, IDeviceBrush brush, IDeviceBrush opacityBrush = null, FillMode mode = 0) => F(c, c.Factory.CreateBeziersPathGeometry(points, mode), brush, opacityBrush);
        public static void DrawBeziers(this IDeviceContext c, Point2Float from, ReadOnlySpan<BezierSegment> beziers, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateBeziersPathGeometry(from, beziers), brush, strokeWidth, strokeStyle);
        public static void FillBeziers(this IDeviceContext c, Point2Float from, ReadOnlySpan<BezierSegment> beziers, IDeviceBrush brush, IDeviceBrush opacityBrush = null, FillMode mode = 0) => F(c, c.Factory.CreateBeziersPathGeometry(from, beziers, mode), brush, opacityBrush);
        public static void DrawCurve(this IDeviceContext c, ReadOnlySpan<Point2Float> points, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateCurvePathGeometry(points), brush, strokeWidth, strokeStyle);
        public static void FillCurve(this IDeviceContext c, ReadOnlySpan<Point2Float> points, IDeviceBrush brush, IDeviceBrush opacityBrush = null, FillMode mode = 0) => F(c, c.Factory.CreateCurvePathGeometry(points, mode), brush, opacityBrush);
        public static void DrawLines(this IDeviceContext c, ReadOnlySpan<Point2Float> points, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreateLinesPathGeometry(points), brush, strokeWidth, strokeStyle);
        public static void DrawPolygon(this IDeviceContext c, ReadOnlySpan<Point2Float> points, IDeviceBrush brush, float strokeWidth = 1, IStrokeStyle strokeStyle = null) => D(c, c.Factory.CreatePolygonPathGeometry(points), brush, strokeWidth, strokeStyle);
        public static void FillPolygon(this IDeviceContext c, ReadOnlySpan<Point2Float> points, IDeviceBrush brush, IDeviceBrush opacityBrush = null, FillMode mode = 0) => F(c, c.Factory.CreatePolygonPathGeometry(points, mode), brush, opacityBrush);

        // ---- pictures in memory and on the card
        public static IBufferedImage CreateBufferedImage(this IDeviceContext c, IDeviceImage image)
        {
            var node = Node.Of(image); node.Hold();
            return new Shown(node, AlphaMode.Premultiplied, ((Context)c).Working);
        }
        public static IBitmapImage CreateImageFromBitmap(this IDeviceContext c, IBitmapSource bitmap, BitmapImageOptions options = 0) => c.CreateImageFromBitmap(bitmap, null, options);
        public static IBitmapImage CreateImageFromBitmap(this IDeviceContext c, IBitmapSource bitmap, IDeviceColorContext colors, BitmapImageOptions options = 0)
        {
            var on = (Context)c;
            var p = bitmap.PixelFormat;
            bool straight = p == PixelFormats.Bgra32 || p == PixelFormats.Rgba32 || p == PixelFormats.Rgba64 || p == PixelFormats.Rgba64Half || p == PixelFormats.Rgba128Float;
            bool mask = p == PixelFormats.Alpha8, keep = options.HasFlag(BitmapImageOptions.UseStraightAlpha);
            using var on_card = (Node)on.CreateBitmap(bitmap, new BitmapProperties(DxgiFormat.Unknown, AlphaMode.Premultiplied));
            // (a picture of eight bits is sRGB when nothing else is said, one of floats is what the effect works in)
            bool turn = on.Linear && !mask && !options.HasFlag(BitmapImageOptions.DisableColorSpaceConversion) && (colors == null ? p.GetBitsPerPixel() <= 32 : colors.ColorSpace == DeviceColorSpace.Srgb);
            Node shown = on_card;
            if (!mask && (turn || straight != keep)) shown = Pixels.Turned(on, on_card, straight, turn, keep, false);
            var made = new Shown(shown, keep ? AlphaMode.Straight : AlphaMode.Premultiplied, colors ?? on.Working);
            if (shown != on_card) shown.Let();
            return made;
        }
        public static IBitmapSource<TPixel> CreateBitmapSourceFromImage<TPixel>(this IDeviceContext c, SizeInt32 size, IDeviceImage image) where TPixel : unmanaged => c.CreateBitmapSourceFromImage<TPixel>(size, image, DevicePixelFormats.Prgba128Float);
        public static IBitmapSource<TPixel> CreateBitmapSourceFromImage<TPixel>(this IDeviceContext c, SizeInt32 size, IDeviceImage image, DevicePixelFormat buffer) where TPixel : unmanaged => new Drawn<TPixel>((Context)c, size, Node.Of(image));
        public static void ConvertColors(this IDeviceContext c, ReadOnlySpan<ColorRgba128Float> source, IDeviceColorContext from, Span<ColorRgba128Float> to, IDeviceColorContext into)
        {
            bool a = from.ColorSpace == DeviceColorSpace.ScRgb, b = into.ColorSpace == DeviceColorSpace.ScRgb;
            for (int i = 0; i < source.Length; i++) to[i] = a == b ? source[i] : b ? Pixels.Linear(source[i]) : Pixels.Gamma(source[i]);
        }
        public static IReadOnlyList<ColorRgba128Float> ConvertColors(this IDeviceContext c, IReadOnlyList<ColorRgba128Float> source, IDeviceColorContext from, IDeviceColorContext into) { var to = new ColorRgba128Float[source.Count]; c.ConvertColors(source.ToArray(), from, to, into); return to; }
    }

    // A picture of the card, drawn when somebody asks for its pixels.
    sealed unsafe class Drawn<T> : RefTrackedObject, IBitmapSource<T> where T : unmanaged
    {
        readonly Context _on;
        readonly Node _of;
        public SizeInt32 Size { get; }
        public Drawn(Context on, SizeInt32 size, Node of) { _on = on; on.Hold(); _of = of; of.Hold(); Size = size; }
        protected override void Dispose(bool disposing) { _of.Let(); _on.Let(); }
        public Vector2Double Resolution => new(96, 96);
        public PixelFormat PixelFormat => PixelFormats.Of<T>();
        public IPalette GetPalette() => null;
        public void CopyPixels(void* to, int stride, uint size, in RectInt32? part)
        {
            var r = part ?? new RectInt32(0, 0, Size.Width, Size.Height);
            if (typeof(T) == typeof(ColorPrgba128Float)) { Pixels.Read(_on, _of, r, to, stride, DevicePixelFormats.Prgba128Float, 16, default); return; }
            var whole = new Picture<ColorPrgba128Float>(r.Width, r.Height);
            Pixels.Read(_on, _of, r, whole.All.Ptr, whole.All.Stride, DevicePixelFormats.Prgba128Float, 16, default);
            Pictures.As<T>(whole).CopyPixels(to, stride, size, null);
            whole.Dispose();
        }
    }

    // Pixels from and to the card.
    static unsafe class Pixels
    {
        static float L(float v) => v <= 0.04045f ? v / 12.92f : MathF.Pow((v + 0.055f) / 1.055f, 2.4f);
        static float G(float v) => v <= 0.0031308f ? v * 12.92f : 1.055f * MathF.Pow(v, 1 / 2.4f) - 0.055f;
        public static ColorRgba128Float Linear(ColorRgba128Float c) => new(L(c.R), L(c.G), L(c.B), c.A);
        public static ColorRgba128Float Gamma(ColorRgba128Float c) => new(G(c.R), G(c.G), G(c.B), c.A);

        public static Node Turned(Context on, Node of, bool straight, bool toLinear, bool toStraight, bool toGamma)
        {
            using var make = new Maker(EffectRoom.Of(on), null);
            var made = make.Run(new Shaders.Turn(straight ? 0 : 1, toLinear ? 1 : toGamma ? 2 : 0, toStraight ? 0 : 1, 0), of);
            made.Hold();
            return made;
        }

        // Draws a part of a picture and brings it back: in tiles, so that the card isn't busy for too long with one of them.
        public static void Read(Context on, Node of, RectInt32 part, void* to, int stride, DevicePixelFormat format, int pixel, global::System.Threading.CancellationToken stop, Action<global::System.Drawing.Rectangle> tell = null, int tile = 1024)
        {
            var clock = new global::System.Diagnostics.Stopwatch();
            DeviceBitmap target = null;
            try
            {
                for (int y = 0; y < part.Height;)
                {
                    int h = Math.Min(tile, part.Height - y), now = tile;
                    for (int x = 0; x < part.Width; x += now)
                    {
                        stop.ThrowIfCancellationRequested();
                        int w = Math.Min(now, part.Width - x);
                        if (target == null || target.PixelSize.Width < now || target.PixelSize.Height < now) { target?.Dispose(); target = (DeviceBitmap)on.Blank(new(now, now), format, BitmapOptions.Target); }
                        clock.Restart();
                        on.SetTarget(target);
                        on.BeginDraw();
                        on.Transform = Matrix3x2Float.Identity;
                        on.DrawImage(of, new Point2Float(0, 0), new RectFloat(part.X + x, part.Y + y, w, h), InterpolationMode.NearestNeighbor, CompositeMode.SourceCopy);
                        on.EndDraw();
                        on.Read(target, new(0, 0), new(w, h), (byte*)to + (long)(y) * stride + (long)x * pixel, stride, pixel);
                        tell?.Invoke(new(part.X + x, part.Y + y, w, h));
                    }
                    y += h;
                    if (clock.ElapsedMilliseconds > 400 && tile > 128) tile /= 2; else if (clock.ElapsedMilliseconds < 60 && tile < 2048) tile *= 2;
                }
            }
            finally { on.SetTarget(null); target?.Dispose(); }
        }
    }
}

namespace PaintDotNet.Imaging
{
    public enum BitmapExtendMode { Clamp = 0, Zero = 3 }

    // A part of a picture; beyond its edge lies nothing, or its last pixels again.
    sealed unsafe class Clipped<T> : RefTrackedObject, IBitmapSource<T> where T : unmanaged
    {
        readonly IBitmapSource _of;
        readonly RectInt32 _part;
        readonly BitmapExtendMode _how;
        public Clipped(IBitmapSource of, RectInt32 part, BitmapExtendMode how = BitmapExtendMode.Clamp) { _of = of; _part = part; _how = how; }
        public SizeInt32 Size => _part.Size;
        public Vector2Double Resolution => _of.Resolution;
        public PixelFormat PixelFormat => _of.PixelFormat;
        public IPalette GetPalette() => _of.GetPalette();
        public void CopyPixels(void* to, int stride, uint size, in RectInt32? part)
        {
            var r = part ?? new RectInt32(0, 0, Size.Width, Size.Height);
            r = new(r.X + _part.X, r.Y + _part.Y, r.Width, r.Height);
            int w = _of.Size.Width, h = _of.Size.Height;
            var out_ = new RegionPtr<T>((T*)to, r.Width, r.Height, stride);
            int l = Math.Clamp(r.X, 0, w - 1), t = Math.Clamp(r.Y, 0, h - 1), e = Math.Clamp(r.X + r.Width, l + 1, w), b = Math.Clamp(r.Y + r.Height, t + 1, h);
            if (l == r.X && t == r.Y && e == r.X + r.Width && b == r.Y + r.Height) { _of.CopyPixels(to, stride, size, r); return; }
            using var some = new Picture<T>(e - l, b - t);
            _of.CopyPixels(some.All.Ptr, some.All.Stride, (uint)((long)some.All.Stride * some.All.Height), new RectInt32(l, t, e - l, b - t));
            for (int y = 0; y < r.Height; y++)
                for (int x = 0; x < r.Width; x++)
                {
                    int sx = x + r.X, sy = y + r.Y;
                    bool inside = sx >= 0 && sy >= 0 && sx < w && sy < h;
                    out_.GetRowPtr(y)[x] = !inside && _how == BitmapExtendMode.Zero ? default : some.All.GetRowPtr(Math.Clamp(sy, t, b - 1) - t)[Math.Clamp(sx, l, e - 1) - l];
                }
        }
    }
}
