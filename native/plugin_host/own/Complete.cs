// Small helpers of Paint.NET's public libraries that plugins may call, besides those in Base.cs, Extra.cs and Primitives.cs.
using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using PaintDotNet.Direct2D1;
using PaintDotNet.Direct2D1.Effects;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet
{
    public static partial class MathUtil
    {
        public static double DegreesToRadians(double angle) => angle * (Math.PI / 180);
        public static double RadiansToDegrees(double radians) => radians * (180 / Math.PI);
        public static int Max(int val1, ReadOnlySpan<int> values) { foreach (var v in values) val1 = Math.Max(val1, v); return val1; }
    }

    public static partial class Int64Util
    {
        public static Int128 BigMul(long a, long b) => (Int128)a * b;
        public static long ClampSafe(long value, long bound1, long bound2) => Clamp(value, Math.Min(bound1, bound2), Math.Max(bound1, bound2));
        public static bool SafeIsClamped(long value, long extreme1, long extreme2) => value >= Math.Min(extreme1, extreme2) && value <= Math.Max(extreme1, extreme2);
        public static int Log2RoundUp(long x) => x <= 1 ? 0 : Log2(x - 1) + 1;
        public static int Pow2RoundUp(long x) => 1 << Log2RoundUp(x);
        public static int HighestBit(long x) => x == 0 ? 0 : Log2(x);
        public static long Min(long a, long b, long c, long d) => Math.Min(Math.Min(a, b), Math.Min(c, d));
        public static long Min(long a, params long[] vals) { foreach (var v in vals) a = Math.Min(a, v); return a; }
        public static long Max(long a, long b, long c, long d) => Math.Max(Math.Max(a, b), Math.Max(c, d));
        public static long Max(long a, params long[] vals) { foreach (var v in vals) a = Math.Max(a, v); return a; }
    }

    public static class UInt32Util
    {
        public static uint FromBytesBigEndian(byte b0, byte b1, byte b2, byte b3) => (uint)(b0 << 24 | b1 << 16 | b2 << 8 | b3);
        public static (byte, byte, byte, byte) GetBytesBigEndian(uint v) => ((byte)(v >> 24), (byte)(v >> 16), (byte)(v >> 8), (byte)v);
        public static uint FromBytesLittleEndian(byte b0, byte b1, byte b2, byte b3) => (uint)(b3 << 24 | b2 << 16 | b1 << 8 | b0);
        public static (byte, byte, byte, byte) GetBytesLittleEndian(uint v) => ((byte)v, (byte)(v >> 8), (byte)(v >> 16), (byte)(v >> 24));
        public static uint ReverseEndianness(uint value) => System.Buffers.Binary.BinaryPrimitives.ReverseEndianness(value);
    }

    public static class ArrayUtil { public static T[] Empty<T>() => Array.Empty<T>(); }

    public static partial class HashCodeUtil
    {
        public static int CreateHashCode<T>(T[] items, int startIndex, int length) => CreateHashCode<T>(items.AsSpan(startIndex, length));
        public static int CreateHashCode<T>(ReadOnlySpan<T> span) { var h = new HashCode(); foreach (var i in span) h.Add(i); return h.ToHashCode(); }
        public static int CreateHashCode<T>(Span<T> span) => CreateHashCode((ReadOnlySpan<T>)span);
        public static int CreateHashCode(IEnumerable items) => CreateHashCode(items.Cast<object>());
        public static int CombineHashCodesDeterministic(int hash1, int hash2) => unchecked((hash1 << 5) + hash1 ^ hash2);
        public static int CreateHashCodeDeterministic(string s) { int h = 5381; foreach (char c in s) h = CombineHashCodesDeterministic(h, c); return h; }
    }

    public static class TypeExtensions
    {
        public static bool IsObsolete(this Type type) => type.IsObsolete(true);
        public static bool IsObsolete(this Type type, bool inherit) => type.IsDefined(typeof(ObsoleteAttribute), inherit);
        public static TAttribute[] GetCustomAttributes<TAttribute>(this Type type, bool inherit) where TAttribute : Attribute => (TAttribute[])type.GetCustomAttributes(typeof(TAttribute), inherit);
        public static Type[] GetDirectBaseInterfaces(this Type type) { var all = type.GetInterfaces(); return all.Except(all.SelectMany(i => i.GetInterfaces())).ToArray(); }
        public static IEnumerable<Type> GetBaseTypes(this Type type) { for (var t = type.BaseType; t != null; t = t.BaseType) yield return t; }
    }

    public static class DataObjectExtensions
    {
        public static bool GetDataPresent<T>(this IDataObject dataObject) => dataObject.GetDataPresent(typeof(T));
        public static T GetData<T>(this IDataObject dataObject) => (T)dataObject.GetData(typeof(T));
    }

    public static partial class ExceptionUtil
    {
        public static bool IsCriticalException(Exception e) => e is OutOfMemoryException or StackOverflowException or AccessViolationException or ThreadAbortException or AppDomainUnloadedException;
        public static void Throw(Exception e) => throw e;
        public static void ThrowArgumentNullException() => throw new ArgumentNullException();
        public static void ThrowArgumentNullException(string name, string message) => throw new ArgumentNullException(name, message);
        public static void ThrowArgumentException() => throw new ArgumentException();
        public static void ThrowArgumentOutOfRangeException(string name, string message) => throw new ArgumentOutOfRangeException(name, message);
        public static void ThrowArgumentOutOfRangeException(string name, object value, string message) => throw new ArgumentOutOfRangeException(name, value, message);
        public static void ThrowInvalidCastException() => throw new InvalidCastException();
        public static void ThrowInvalidCastException(string message) => throw new InvalidCastException(message);
        public static void ThrowInvalidEnumArgumentException(string name, int value, Type type) => throw new InvalidEnumArgumentException(name, value, type);
        public static void ThrowInvalidEnumArgumentException<T>(T value, string valueName = "") where T : struct, Enum => throw InvalidEnumArgumentException(value, valueName);
        public static InvalidEnumArgumentException InvalidEnumArgumentException<T>(T value, string valueName = "") where T : struct, Enum => new(valueName, Convert.ToInt32(value), typeof(T));
        public static T ThrowIndexOutOfRangeException<T>() => throw new IndexOutOfRangeException();
        public static void ThrowInternalErrorException(Exception inner) => throw new InternalErrorException(inner.Message);
        public static void ThrowInternalErrorException(string message, Exception inner) => throw new InternalErrorException(message + " " + inner.Message);
        public static void ThrowInvalidOperationException(string message, Exception inner) => throw new InvalidOperationException(message, inner);
        public static void ThrowKeyNotFoundException() => throw new KeyNotFoundException();
        public static void ThrowKeyNotFoundException(string message) => throw new KeyNotFoundException(message);
        public static void ThrowLockRecursionException() => throw new LockRecursionException();
        public static void ThrowLockRecursionException(string message) => throw new LockRecursionException(message);
    }

    [Flags] public enum SurfaceCreationFlags { Default = 0, DoNotZeroFillHint = 1 }
    [Flags] public enum MemoryBlockAllocFlags { Default = 0 }

    public sealed unsafe partial class Surface
    {
        public Surface(Size size, SurfaceCreationFlags flags) : this(size.Width, size.Height) { }
        public Surface(SizeInt32 size, SurfaceCreationFlags flags) : this(size.Width, size.Height) { }
        public Surface(int width, int height, SurfaceCreationFlags flags) : this(width, height) { }
        public ref ColorBgra GetPointReferenceUnchecked(Point at) => ref *GetPointAddressUnchecked(at.X, at.Y);
    }

    public sealed unsafe partial class MemoryBlock
    {
        public MemoryBlock(long bytes, MemoryBlockAllocFlags flags) : this(bytes) { }
        public MemoryBlock(int width, int height, MemoryBlockAllocFlags flags) : this(width, height) { }
        public bool MaySetAllowWrites => false;
        public bool AllowWrites { set { } }
        public void DiscardHint() { }
    }

    public sealed partial class PdnRegion
    {
        public PdnRegion(RectDouble rect) : this(new RectangleF((float)rect.X, (float)rect.Y, (float)rect.Width, (float)rect.Height)) { }
        public static PdnRegion FromRectangles(RectangleF[] rects) => FromRectangles(rects, 0, rects.Length);
        public static PdnRegion FromRectangles(RectangleF[] rects, int start, int length)
        {
            var made = new PdnRegion();
            made.MakeEmpty();
            for (int i = start; i < start + length; i++) made.Union(rects[i]);
            return made;
        }
        public static PdnRegion FromRectangles(Rectangle[] rects) => FromRectangles(rects, 0, rects.Length);
        public static PdnRegion FromRectangles(Rectangle[] rects, int start, int length) => Utility.RectanglesToRegion(rects, start, length);
        public static PdnRegion FromRectangles(RectInt32[] rects, int start, int length) => FromRectangles(rects.Skip(start).Take(length));
        public static PdnRegion FromRectangles(IList<RectInt32> rects) => FromRectangles((IEnumerable<RectInt32>)rects);
        public static PdnRegion FromRectangles(IList<RectInt32> rects, int start, int length) => FromRectangles(rects.Skip(start).Take(length));
        public static PdnRegion FromRectangles(IReadOnlyList<RectInt32> rects) => FromRectangles((IEnumerable<RectInt32>)rects);
        public static PdnRegion FromRectangles(IReadOnlyList<RectInt32> rects, int start, int length) => FromRectangles(rects.Skip(start).Take(length));
    }

    public unsafe partial struct ColorBgra
    {
        public readonly ColorBgr24 Bgr => new(B, G, R);
        // (x with its alpha over y; "overwrite" mixes the two by ya)
        public static ColorBgra Overwrite(ColorBgra x, ColorBgra y, byte ya) => Blend(x, y, ya);
        public static void Overwrite(ColorBgra* both, ColorBgra* y, byte* ya, int length) { for (int i = 0; i < length; i++) both[i] = Blend(both[i], y[i], ya[i]); }
    }

    public partial struct HsvColor
    {
        public bool Equals(HsvColor o) => this == o;
        static HsvColor Of(HsvColorF c, Func<double, double> how) => new((int)how(c.Hue), (int)how(c.Saturation), (int)how(c.Value));
        public static HsvColor Ceiling(HsvColorF c) => Of(c, Math.Ceiling);
        public static HsvColor Floor(HsvColorF c) => Of(c, Math.Floor);
        public static HsvColor Round(HsvColorF c) => Of(c, v => Math.Round(v, MidpointRounding.AwayFromZero));
        public static HsvColor Truncate(HsvColorF c) => Of(c, Math.Truncate);
    }
    public partial struct HsvColorF : IEquatable<HsvColorF>
    {
        public readonly bool Equals(HsvColorF o) => (Hue, Saturation, Value) == (o.Hue, o.Saturation, o.Value);
        public override readonly bool Equals(object o) => o is HsvColorF c && Equals(c);
        public override readonly int GetHashCode() => HashCode.Combine(Hue, Saturation, Value);
        public static bool operator ==(HsvColorF a, HsvColorF b) => a.Equals(b);
        public static bool operator !=(HsvColorF a, HsvColorF b) => !a.Equals(b);
    }
    public partial struct RgbColorF : IEquatable<RgbColorF>
    {
        public readonly double GetIntensity() => 0.114 * Blue + 0.587 * Green + 0.299 * Red;
        public readonly bool Equals(RgbColorF o) => (Red, Green, Blue) == (o.Red, o.Green, o.Blue);
        public override readonly bool Equals(object o) => o is RgbColorF c && Equals(c);
        public override readonly int GetHashCode() => HashCode.Combine(Red, Green, Blue);
        public static bool operator ==(RgbColorF a, RgbColorF b) => a.Equals(b);
        public static bool operator !=(RgbColorF a, RgbColorF b) => !a.Equals(b);
    }

    public readonly unsafe partial struct RegionPtr<T>
    {
        public ExtentPtr<T> ContiguousExtent => Stride == Width * sizeof(T) || Height <= 1 ? new(Ptr, (nint)Width * Height) : throw new InvalidOperationException("There are gaps between the rows");
        public ExtentPtr<byte> BufferExtent => new((byte*)Ptr, Height == 0 ? 0 : (nint)(Height - 1) * Stride + (nint)Width * sizeof(T));
    }
    public readonly unsafe partial struct RegionRowPtr<T>
    {
        internal RegionRowPtr(T* ptr, int length, int y) : this(ptr, length) => Y = y;
        public int Y { get; }
        public int Width => Length;
        public ExtentPtr<T> Extent => new(Ptr, Length);
        public Span<T> Span => new(Ptr, Length);
        public static implicit operator ExtentPtr<T>(RegionRowPtr<T> row) => row.Extent;
        public static implicit operator Span<T>(RegionRowPtr<T> row) => row.Span;
        public static implicit operator RegionPtr<T>(RegionRowPtr<T> row) => new(row.Ptr, row.Length, 1, row.Length * sizeof(T));
        public T* GetAddressOfElement(int x) => (uint)x < (uint)Length ? Ptr + x : throw new ArgumentOutOfRangeException(nameof(x));
    }
    public unsafe partial struct RegionRowPtrEnumerator<T>
    {
        public int CurrentY => _at;
        public T* CurrentPtr => _of.GetRowPtr(_at);
        public int Width => _of.Width;
    }
    public readonly unsafe partial struct RegionPtrOffsetView<T>
    {
        public RegionPtr<T> Region => _of;
        public Point2Int32 Location => new(-_x, -_y);
        public SizeInt32 Size => _of.Size;
        public RectInt32 Bounds => new(-_x, -_y, _of.Width, _of.Height);
        public int Width => _of.Width;
        public int Height => _of.Height;
    }
    public static unsafe partial class RegionPtrExtensions
    {
        static void Verify(bool fine, string name) { if (!fine) throw new ArgumentOutOfRangeException(name); }
        public static void VerifyColumn<T>(this RegionPtr<T> region, int x) where T : unmanaged => Verify((uint)x < (uint)region.Width, nameof(x));
        public static void VerifyColumnRange<T>(this RegionPtr<T> region, int x, int width) where T : unmanaged => Verify(x >= 0 && width >= 0 && x + width <= region.Width, nameof(x));
        public static void VerifyRow<T>(this RegionPtr<T> region, int y) where T : unmanaged => Verify((uint)y < (uint)region.Height, nameof(y));
        public static void VerifyRowRange<T>(this RegionPtr<T> region, int y, int height) where T : unmanaged => Verify(y >= 0 && height >= 0 && y + height <= region.Height, nameof(y));
    }

    public readonly partial struct UIScaleFactor
    {
        static double Of(UIScaleFactor from, UIScaleFactor to) => to.Scale / from.Scale;
        public static double RescalePixels(double px, UIScaleFactor from, UIScaleFactor to) => px * Of(from, to);
        public static float RescalePixels(float px, UIScaleFactor from, UIScaleFactor to) => (float)(px * Of(from, to));
        public static SizeDouble RescalePixels(double w, double h, UIScaleFactor from, UIScaleFactor to) => new(w * Of(from, to), h * Of(from, to));
        public static SizeDouble RescalePixels(SizeDouble s, UIScaleFactor from, UIScaleFactor to) => RescalePixels(s.Width, s.Height, from, to);
        public static SizeFloat RescalePixels(float w, float h, UIScaleFactor from, UIScaleFactor to) => new((float)(w * Of(from, to)), (float)(h * Of(from, to)));
        public static SizeFloat RescalePixels(SizeFloat s, UIScaleFactor from, UIScaleFactor to) => RescalePixels(s.Width, s.Height, from, to);
        public static Point2Double RescalePixels(Point2Double p, UIScaleFactor from, UIScaleFactor to) => new(p.X * Of(from, to), p.Y * Of(from, to));
        public static Point2Float RescalePixels(Point2Float p, UIScaleFactor from, UIScaleFactor to) => new((float)(p.X * Of(from, to)), (float)(p.Y * Of(from, to)));
        public static Vector2Double RescalePixels(Vector2Double v, UIScaleFactor from, UIScaleFactor to) => new(v.X * Of(from, to), v.Y * Of(from, to));
        public static Vector2Float RescalePixels(Vector2Float v, UIScaleFactor from, UIScaleFactor to) => new((float)(v.X * Of(from, to)), (float)(v.Y * Of(from, to)));
        public static RectDouble RescalePixels(RectDouble r, UIScaleFactor from, UIScaleFactor to) => new(r.X * Of(from, to), r.Y * Of(from, to), r.Width * Of(from, to), r.Height * Of(from, to));
        public static RectFloat RescalePixels(RectFloat r, UIScaleFactor from, UIScaleFactor to) => new((float)(r.X * Of(from, to)), (float)(r.Y * Of(from, to)), (float)(r.Width * Of(from, to)), (float)(r.Height * Of(from, to)));
        public static int RescalePixelsInt(int px, UIScaleFactor from, UIScaleFactor to) => (int)Math.Round(px * Of(from, to));
        public static SizeInt32 RescalePixelsInt(int w, int h, UIScaleFactor from, UIScaleFactor to) => new(RescalePixelsInt(w, from, to), RescalePixelsInt(h, from, to));
        public static SizeInt32 RescalePixelsInt(SizeInt32 s, UIScaleFactor from, UIScaleFactor to) => RescalePixelsInt(s.Width, s.Height, from, to);
        public SizeDouble ConvertDipsToPixels(double w, double h) => new(w * Scale, h * Scale);
        public SizeFloat ConvertDipsToPixels(float w, float h) => new((float)(w * Scale), (float)(h * Scale));
        public SizeDouble ConvertPixelsToDips(double w, double h) => new(w / Scale, h / Scale);
        public SizeDouble ConvertPixelsToDips(SizeDouble s) => ConvertPixelsToDips(s.Width, s.Height);
        public SizeFloat ConvertPixelsToDips(float w, float h) => new((float)(w / Scale), (float)(h / Scale));
        public SizeFloat ConvertPixelsToDips(SizeFloat s) => ConvertPixelsToDips(s.Width, s.Height);
        public SizeInt32 ConvertPixelsToDipsInt(int w, int h) => new((int)Math.Round(w / Scale), (int)Math.Round(h / Scale));
    }

    public static class LayerBlendModeExtensions
    {
        static readonly Dictionary<LayerBlendMode, MixMode> _as = new()
        {
            [LayerBlendMode.Normal] = MixMode.CompositeSourceOver, [LayerBlendMode.Multiply] = MixMode.BlendMultiply, [LayerBlendMode.Additive] = MixMode.Blend2Additive, [LayerBlendMode.Reflect] = MixMode.Blend2Reflect, [LayerBlendMode.Glow] = MixMode.Blend2Glow, [LayerBlendMode.Negation] = MixMode.Blend2Negation, [LayerBlendMode.Xor] = MixMode.Blend2XorInt8, [LayerBlendMode.ColorBurn] = MixMode.BlendColorBurn,
            [LayerBlendMode.ColorDodge] = MixMode.BlendColorDodge, [LayerBlendMode.Overlay] = MixMode.BlendOverlay, [LayerBlendMode.Difference] = MixMode.BlendDifference, [LayerBlendMode.Lighten] = MixMode.BlendLighten,
            [LayerBlendMode.Darken] = MixMode.BlendDarken, [LayerBlendMode.Screen] = MixMode.BlendScreen,
        };
        public static MixMode ToMixMode(this LayerBlendMode mode) => _as.GetValueOrDefault(mode, MixMode.CompositeSourceOver);
        public static bool TryGetLayerBlendMode(this MixMode mixMode, out LayerBlendMode? mode) { mode = null; foreach (var one in Enum.GetValues<LayerBlendMode>()) if (one.ToMixMode() == mixMode) { mode = one; return true; } return false; }
        public static LayerBlendMode GetLayerBlendMode(this MixMode mixMode) => mixMode.TryGetLayerBlendMode(out var mode) ? mode.Value : throw new ArgumentException(mixMode.ToString());
    }
}

namespace PaintDotNet.Collections
{
    public static class ListExtensions
    {
        public static void CopyTo<T>(this List<T> list, Span<T> span) => System.Runtime.InteropServices.CollectionsMarshal.AsSpan(list).CopyTo(span);
        public static IList<TResult> Select<T, TResult>(this IList<T> items, Func<T, TResult> selector) => items.AsEnumerable().Select(selector).ToList();
    }
}

namespace PaintDotNet.IO
{
    public static unsafe partial class StreamExtensions
    {
        public static nint ReadAtLeast(this Stream s, ExtentPtr<byte> buffer, nint least, bool throwOnEndOfStream = true) => s.ReadAtLeast(new Span<byte>(buffer.Ptr, checked((int)buffer.Length)), (int)least, throwOnEndOfStream);
        public static void ReadExactly(this Stream s, ExtentPtr<byte> buffer) => s.ReadExactly(new Span<byte>(buffer.Ptr, checked((int)buffer.Length)));
        public static long ProperRead(this Stream s, byte* to, long length) { long all = 0; while (all < length) { int n = s.Read(new Span<byte>(to + all, (int)Math.Min(1 << 20, length - all))); if (n == 0) break; all += n; } return all; }
        public static long ProperRead(this Stream s, byte* to, long length, byte[] chunk) => s.ProperRead(to, length);
        public static int ProperRead(this Stream s, Span<byte> buffer) => s.ReadAtLeast(buffer, buffer.Length, false);
        public static void Write(this Stream s, ExtentPtr<byte> buffer) => s.Write(buffer.Ptr, buffer.Length);
        public static void Write(this Stream s, byte* from, long length) { for (long at = 0; at < length; at += 1 << 20) s.Write(new ReadOnlySpan<byte>(from + at, (int)Math.Min(1 << 20, length - at))); }
        public static void Write(this Stream s, byte* from, long length, byte[] chunk) => s.Write(from, length);
        public static int? TryReadUInt24(this Stream s) { int a = s.ReadByte(), b = s.ReadByte(), c = s.ReadByte(); return c < 0 ? null : a | b << 8 | c << 16; }
        public static void WriteUInt24(this Stream s, int v) { s.WriteByte((byte)v); s.WriteByte((byte)(v >> 8)); s.WriteByte((byte)(v >> 16)); }
        public static long? TryReadInt64(this Stream s) => s.TryReadValue<long>(out var v) ? v : null;
        public static void WriteInt64(this Stream s, long v) => s.WriteValue(v);
        public static ulong? TryReadUInt64(this Stream s) => s.TryReadValue<ulong>(out var v) ? v : null;
        public static void WriteUInt64(this Stream s, ulong v) => s.WriteValue(v);
        public static bool AreNextBytesEqualTo(this Stream s, params byte[] next) => s.AreNextBytesEqualTo(next, (a, b) => a == b);
        public static bool AreNextBytesEqualTo(this Stream s, byte[] next, Func<byte, byte, bool> same) { foreach (var b in next) { int v = s.ReadByte(); if (v < 0 || !same((byte)v, b)) return false; } return true; }
    }
}

namespace PaintDotNet.Rendering
{
    public partial struct Vector3Double { public Vector3Double(double x, Vector2Double yz) : this(x, yz.X, yz.Y) { } }
    public partial struct Vector3Float { public Vector3Float(float x, Vector2Float yz) : this(x, yz.X, yz.Y) { } }
    public partial struct Vector4Float { public Vector4Float(float x, float y, Vector2Float zw) : this(x, y, zw.X, zw.Y) { } public Vector4Float(float x, Vector3Float yzw) : this(x, yzw.X, yzw.Y, yzw.Z) { } }
    public partial struct Vector2Int64 { public readonly Int128 LengthSquared => (Int128)X * X + (Int128)Y * Y; }

    public static unsafe class SurfaceExtensions
    {
        public static RegionPtr<T> AsRegionPtr<T>(this ISurface<T> s) where T : unmanaged => new(s.Scan0, s.Width, s.Height, s.Stride);
        public static void Clear<T>(this ISurface<T> s) where T : unmanaged => s.AsRegionPtr().Clear();
        public static void Clear<T>(ISurface<T> s, T color) where T : unmanaged => s.AsRegionPtr().Fill(color);
        public static void Fill<T>(this ISurface<T> s, T color) where T : unmanaged => s.AsRegionPtr().Fill(color);
        public static IBitmap<T> CreateSharedBitmap<T>(this ISurfaceRef<T> s) where T : unmanaged => new Picture<T>(s.AsRegionPtr(), s);
        public static IntPtr GetPointPointer<T>(ISurface<T> s, int x, int y) where T : unmanaged => (IntPtr)(s.AsRegionPtr().GetRowPtr(y) + x);
        public static IntPtr GetRowPointer<T>(ISurface<T> s, int y) where T : unmanaged => (IntPtr)s.AsRegionPtr().GetRowPtr(y);
    }
    public static unsafe partial class SurfaceExtensions2
    {
        static void Check<T>(ISurface<T> s, int x, int y) where T : unmanaged { if ((uint)x >= (uint)s.Width || (uint)y >= (uint)s.Height) throw new ArgumentOutOfRangeException(); }
        public static T GetPoint<T>(this ISurface<T> s, int x, int y) where T : unmanaged { Check(s, x, y); return *s.GetPointPointerUnchecked(x, y); }
        public static T GetPoint<T>(this ISurface<T> s, Point2Int32 p) where T : unmanaged => s.GetPoint(p.X, p.Y);
        public static T GetPointUnchecked<T>(this ISurface<T> s, int x, int y) where T : unmanaged => *s.GetPointPointerUnchecked(x, y);
        public static T GetPointUnchecked<T>(this ISurface<T> s, Point2Int32 p) where T : unmanaged => *s.GetPointPointerUnchecked(p.X, p.Y);
        public static bool SetPoint<T>(this ISurface<T> s, int x, int y, T value) where T : unmanaged { if ((uint)x >= (uint)s.Width || (uint)y >= (uint)s.Height) return false; *s.GetPointPointerUnchecked(x, y) = value; return true; }
        public static bool SetPoint<T>(this ISurface<T> s, Point2Int32 p, T value) where T : unmanaged => s.SetPoint(p.X, p.Y, value);
        public static void SetPointUnchecked<T>(this ISurface<T> s, int x, int y, T value) where T : unmanaged => *s.GetPointPointerUnchecked(x, y) = value;
        public static void SetPointUnchecked<T>(this ISurface<T> s, Point2Int32 p, T value) where T : unmanaged => *s.GetPointPointerUnchecked(p.X, p.Y) = value;
        public static T* GetPointPointer<T>(this ISurface<T> s, Point2Int32 p) where T : unmanaged => s.GetPointPointer(p.X, p.Y);
        public static T* GetPointPointerUnchecked<T>(this ISurface<T> s, int x, int y) where T : unmanaged => (T*)((byte*)s.Scan0 + (long)y * s.Stride) + x;
        public static T* GetPointPointerUnchecked<T>(this ISurface<T> s, Point2Int32 p) where T : unmanaged => s.GetPointPointerUnchecked(p.X, p.Y);
        public static T* GetRowPointerUnchecked<T>(this ISurface<T> s, int y) where T : unmanaged => (T*)((byte*)s.Scan0 + (long)y * s.Stride);
    }
    public static unsafe partial class SurfaceBgraExtensions
    {
        // (those with a twin in SurfaceExtensions2 are no extensions: else a script could not say which one it means)
        public static void ConvertToPremultipliedAlpha(this ISurface<ColorBgra> s) { foreach (var row in s.AsRegionPtr().Rows) for (int x = 0; x < row.Length; x++) row[x] = row[x].ConvertToPremultipliedAlpha(); }
        public static void ConvertToPremultipliedAlpha(this ISurface<ColorBgra32> s) { foreach (var row in s.AsRegionPtr().Cast<ColorBgra>().Rows) for (int x = 0; x < row.Length; x++) row[x] = row[x].ConvertToPremultipliedAlpha(); }
        public static void ConvertFromPremultipliedAlpha(this ISurface<ColorBgra> s) { foreach (var row in s.AsRegionPtr().Rows) for (int x = 0; x < row.Length; x++) row[x] = row[x].ConvertFromPremultipliedAlpha(); }
        public static void ConvertFromPremultipliedAlpha(this ISurface<ColorBgra32> s) { foreach (var row in s.AsRegionPtr().Cast<ColorBgra>().Rows) for (int x = 0; x < row.Length; x++) row[x] = row[x].ConvertFromPremultipliedAlpha(); }
        public static void Clear(ISurface<ColorBgra> s) => s.AsRegionPtr().Clear();
        public static void Clear(ISurface<ColorBgra> s, ColorBgra color) => s.AsRegionPtr().Fill(color);
        public static void Fill(ISurface<ColorBgra> s, ColorBgra color) => s.AsRegionPtr().Fill(color);
        public static ColorBgra GetBilinearSampleClamped<TSurfaceBgra>(ref TSurfaceBgra s, float x, float y) where TSurfaceBgra : ISurface<ColorBgra> => GetBilinearSampleClamped((ISurface<ColorBgra>)s, x, y);
        public static ColorBgra GetPointUnchecked(ISurface<ColorBgra> s, int x, int y) => *s.GetPointPointerUnchecked(x, y);
        public static ColorBgra GetPoint(ISurface<ColorBgra> s, Point2Int32 p) => SurfaceExtensions2.GetPoint(s, p.X, p.Y);
        public static ColorBgra GetPoint(ISurface<ColorBgra> s, int x, int y) => SurfaceExtensions2.GetPoint(s, x, y);
        public static bool SetPoint(ISurface<ColorBgra> s, int x, int y, ColorBgra color) => SurfaceExtensions2.SetPoint(s, x, y, color);
        public static void SetPointUnchecked(ISurface<ColorBgra> s, int x, int y, ColorBgra color) => *s.GetPointPointerUnchecked(x, y) = color;
    }
    public static unsafe partial class PixelKernels
    {
        public static void ClearTransparentColors(RegionPtr<ColorBgra32> r) { foreach (var row in r.Rows) for (int x = 0; x < row.Length; x++) if (row[x].A == 0) row[x] = default; }
        public static void ConvertBgra32ToPbgra32(RegionPtr<ColorPbgra32> r) { foreach (var row in r.Rows) for (int x = 0; x < row.Length; x++) { var c = row[x]; row[x] = new ColorBgra32(c.B, c.G, c.R, c.A).ToPremultiplied(); } }
        public static void ConvertPbgra32ToBgra32(RegionPtr<ColorBgra32> r) { foreach (var row in r.Cast<ColorBgra>().Rows) for (int x = 0; x < row.Length; x++) row[x] = row[x].ConvertFromPremultipliedAlpha(); }
        public static void ConvertXyzw32ToZyxw32(RegionPtr<uint> to, RegionPtr<uint> from)
        {
            RegionPtr.VerifyEqualSizes(to, from);
            for (int y = 0; y < to.Height; y++) { var t = to.GetRowPtr(y); var f = from.GetRowPtr(y); for (int x = 0; x < to.Width; x++) { uint v = f[x]; t[x] = v & 0xff00ff00 | v >> 16 & 255 | (v & 255) << 16; } }
        }
        public static void ConvertBgra32ToRgba32(RegionPtr<ColorRgba32> to, RegionPtr<ColorBgra32> from) => ConvertXyzw32ToZyxw32(to.Cast<uint>(), from.Cast<uint>());
        public static void ConvertRgba32ToBgra32(RegionPtr<ColorBgra32> to, RegionPtr<ColorRgba32> from) => ConvertXyzw32ToZyxw32(to.Cast<uint>(), from.Cast<uint>());
        public static void ExtractChannelXyzw32(RegionPtr<byte> to, RegionPtr<uint> from, int channel) => ExtractChannel(to, from.Cast<ColorBgra32>(), channel);
        public static void ExtractChannel(RegionPtr<byte> to, RegionPtr<ColorPbgra32> from, int channel) => ExtractChannel(to, from.Cast<ColorBgra32>(), channel);
        public static void ExtractChannel(RegionPtr<byte> to, RegionPtr<ColorRgba32> from, int channel) => ExtractChannel(to, from.Cast<ColorBgra32>(), channel);
        public static void ExtractChannel(RegionPtr<byte> to, RegionPtr<ColorPrgba32> from, int channel) => ExtractChannel(to, from.Cast<ColorBgra32>(), channel);
        public static void Overwrite(RegionPtr<ColorBgra32> both, RegionPtr<ColorBgra32> other, RegionPtr<ColorAlpha8> by)
        {
            for (int y = 0; y < both.Height; y++) ColorBgra.Overwrite((ColorBgra*)both.GetRowPtr(y), (ColorBgra*)other.GetRowPtr(y), (byte*)by.GetRowPtr(y), both.Width);
        }
        public static void Underwrite(RegionPtr<ColorBgra32> first, RegionPtr<ColorBgra32> both, RegionPtr<ColorAlpha8> by)
        {
            for (int y = 0; y < both.Height; y++)
            {
                var a = (ColorBgra*)first.GetRowPtr(y); var b = (ColorBgra*)both.GetRowPtr(y); var m = (byte*)by.GetRowPtr(y);
                for (int x = 0; x < both.Width; x++) b[x] = ColorBgra.Overwrite(a[x], b[x], m[x]);
            }
        }
    }
}

namespace PaintDotNet.Drawing
{
    public enum BitmapAlphaMode { Opaque = 0, Straight = 1, Premultiplied = 2 }
    // Pictures of .NET from those of Paint.NET. (An "aliased" one shares the memory.)
    public static unsafe class SurfaceBgraExtensions
    {
        static Bitmap Shared<T>(ISurface<T> s, RectInt32 r, System.Drawing.Imaging.PixelFormat format) where T : unmanaged => new(r.Width, r.Height, s.Stride, format, (IntPtr)(s.AsRegionPtr().GetRowPtr(r.Y) + r.X));
        static RectInt32 All<T>(ISurface<T> s) where T : unmanaged => new(0, 0, s.Width, s.Height);
        static System.Drawing.Imaging.PixelFormat Of(BitmapAlphaMode mode) => mode switch { BitmapAlphaMode.Opaque => System.Drawing.Imaging.PixelFormat.Format32bppRgb, BitmapAlphaMode.Premultiplied => System.Drawing.Imaging.PixelFormat.Format32bppPArgb, _ => System.Drawing.Imaging.PixelFormat.Format32bppArgb };
        static Bitmap Copied(Bitmap shared, System.Drawing.Imaging.PixelFormat format) { using (shared) return shared.Clone(new Rectangle(0, 0, shared.Width, shared.Height), format); }
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra> s) => Shared(s, All(s), Of(BitmapAlphaMode.Straight));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra> s, bool alpha) => Shared(s, All(s), Of(alpha ? BitmapAlphaMode.Straight : BitmapAlphaMode.Opaque));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra> s, BitmapAlphaMode mode) => Shared(s, All(s), Of(mode));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra> s, RectInt32 bounds, bool alpha) => Shared(s, bounds, Of(alpha ? BitmapAlphaMode.Straight : BitmapAlphaMode.Opaque));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra> s, RectInt32 bounds, BitmapAlphaMode mode) => Shared(s, bounds, Of(mode));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra32> s) => Shared(s, All(s), Of(BitmapAlphaMode.Straight));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra32> s, BitmapAlphaMode mode) => Shared(s, All(s), Of(mode));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorBgra32> s, RectInt32 bounds, BitmapAlphaMode mode) => Shared(s, bounds, Of(mode));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorPbgra32> s) => Shared(s, All(s), Of(BitmapAlphaMode.Premultiplied));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorPbgra32> s, BitmapAlphaMode mode) => Shared(s, All(s), Of(mode));
        public static Bitmap CreateAliasedGdipBitmap(this ISurface<ColorPbgra32> s, RectInt32 bounds, BitmapAlphaMode mode) => Shared(s, bounds, Of(mode));
        public static Bitmap ToGdipBitmap(this ISurface<ColorBgra> s) => s.ToGdipBitmap(System.Drawing.Imaging.PixelFormat.Format32bppArgb);
        public static Bitmap ToGdipBitmap(this ISurface<ColorBgra> s, System.Drawing.Imaging.PixelFormat format) => Copied(s.CreateAliasedGdipBitmap(), format);
        public static Bitmap ToGdipBitmap(this ISurface<ColorBgra32> s) => s.ToGdipBitmap(System.Drawing.Imaging.PixelFormat.Format32bppArgb);
        public static Bitmap ToGdipBitmap(this ISurface<ColorBgra32> s, System.Drawing.Imaging.PixelFormat format) => Copied(s.CreateAliasedGdipBitmap(), format);
        public static Bitmap ToGdipBitmap(this ISurface<ColorPbgra32> s) => s.ToGdipBitmap(System.Drawing.Imaging.PixelFormat.Format32bppPArgb);
        public static Bitmap ToGdipBitmap(this ISurface<ColorPbgra32> s, System.Drawing.Imaging.PixelFormat format) => Copied(s.CreateAliasedGdipBitmap(), format);
    }
}

namespace PaintDotNet.Effects
{
    public sealed unsafe partial class EffectEnvironmentParameters
    {
        internal EffectEnvironmentParameters With(ColorBgra? first = null, ColorBgra? second = null, float? brush = null, IBitmapSource source = null)
        {
            var picture = SourceSurface;
            if (source != null)
            {
                var from = Pictures.As<ColorBgra32>(source);
                picture = new Surface(source.Size.Width, source.Size.Height);
                from.CopyPixels(new RegionPtr<ColorBgra32>((ColorBgra32*)picture.Scan0.VoidStar, picture.Width, picture.Height, picture.Stride), default);
            }
            return new(first ?? PrimaryColor, second ?? SecondaryColor, brush ?? BrushWidth, _selection, picture);
        }
    }
    public static partial class EffectEnvironmentExtensions
    {
        public static IEffectEnvironment CloneWithNewUserColors(this IEffectEnvironment e, ColorBgra32 first, ColorBgra32 second) => ((EffectEnvironmentParameters)e).With(first, second);
        public static IEffectEnvironment CloneWithNewBrushSize(this IEffectEnvironment e, float size) => ((EffectEnvironmentParameters)e).With(brush: size);
        public static IEffectEnvironment CloneWithNewSource(this IEffectEnvironment e, IBitmapSource source) => ((EffectEnvironmentParameters)e).With(source: source);
        public static IEffectEnvironment CloneWithAliasedSelection(this IEffectEnvironment e) => ((EffectEnvironmentParameters)e).With();
    }
    public static class EffectEnvironment2Extensions
    {
        public static IEffectEnvironment2 CloneWithNewUserColors(this IEffectEnvironment2 e, ManagedColor first, ManagedColor second) => ((EffectEnvironmentParameters)e).With(SkinMaker.ScriptSettings.Of(first), SkinMaker.ScriptSettings.Of(second));
        public static IEffectEnvironment2 CloneWithNewBrushSize(this IEffectEnvironment2 e, float size) => ((EffectEnvironmentParameters)e).With(brush: size);
        public static IEffectEnvironment2 CloneWithNewSource(this IEffectEnvironment2 e, IBitmapSource source) => ((EffectEnvironmentParameters)e).With(source: source);
        public static IEffectEnvironment2 CloneWithAliasedSelection(this IEffectEnvironment2 e) => ((EffectEnvironmentParameters)e).With();
    }
    public static class EffectInfo2Extensions
    {
        public static Image GetImageAsImage(this IEffectInfo2 info) => (info as About)?.Icon;
        public static Icon GetImageAsIcon(this IEffectInfo2 info) { if (info.GetImageAsImage() is not { } image) return null; using var bitmap = new Bitmap(image); return Icon.FromHandle(bitmap.GetHicon()); }
    }
    public static class EffectSelectionInfoExtensions
    {
        public static IEnumerable<RectInt32> GetRenderScansClipped(this IEffectSelectionInfo info, RectInt32 clip) => info.RenderScans.Select(r => RectInt32.Intersect(r, clip)).Where(r => r.Width > 0 && r.Height > 0);
    }
}
