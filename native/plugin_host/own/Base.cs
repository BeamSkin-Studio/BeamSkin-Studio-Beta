// Small things that everything else stands on.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

namespace PaintDotNet
{
    public interface IIsDisposed { bool IsDisposed { get; } }
}

namespace PaintDotNet.ComponentModel
{
    public interface IIsDisposed : PaintDotNet.IIsDisposed { }

    public interface IObjectRef : IDisposable, IIsDisposed { }

    public class RefTrackedObject : IObjectRef
    {
        int _disposed;
        public bool IsDisposed => Volatile.Read(ref _disposed) != 0;
        ~RefTrackedObject() { if (Interlocked.Exchange(ref _disposed, 1) == 0) Dispose(false); }
        public void Dispose()
        {
            if (Interlocked.Exchange(ref _disposed, 1) != 0) return;
            Dispose(true);
            GC.SuppressFinalize(this);
        }
        protected virtual void Dispose(bool disposing) { }
    }
}

namespace PaintDotNet
{
    using PaintDotNet.ComponentModel;

    public abstract class Disposable : IDisposable, IIsDisposed
    {
        int _disposed;
        protected Disposable() { }
        ~Disposable() { if (Interlocked.Exchange(ref _disposed, 1) == 0) Dispose(false); }
        public bool IsDisposed => Volatile.Read(ref _disposed) != 0;
        public void Dispose()
        {
            if (Interlocked.Exchange(ref _disposed, 1) != 0) return;
            Dispose(true);
            GC.SuppressFinalize(this);
        }
        protected virtual void Dispose(bool disposing) { }
    }

    public static class DisposableUtil
    {
        public static void Free<T>(ref T what) where T : class, IDisposable { var it = what; what = null; it?.Dispose(); }
        public static void Free<T>(ref T what, bool disposing) where T : class, IDisposable { if (disposing) Free(ref what); else what = null; }
    }

    public class ValueEventArgs<T> : EventArgs
    {
        public T Value { get; }
        public ValueEventArgs(T value) => Value = value;
    }

    public delegate void ValueEventHandler<T>(object sender, ValueEventArgs<T> e);

    public partial struct TupleStruct<T1, T2>
    {
        public T1 Item1 { get; }
        public T2 Item2 { get; }
        public TupleStruct(T1 item1, T2 item2) { Item1 = item1; Item2 = item2; }
        public static implicit operator TupleStruct<T1, T2>((T1, T2) from) => new(from.Item1, from.Item2);
        public static implicit operator TupleStruct<T1, T2>(Tuple<T1, T2> from) => new(from.Item1, from.Item2);
        public static implicit operator Tuple<T1, T2>(TupleStruct<T1, T2> from) => new(from.Item1, from.Item2);
    }

    public static partial class TupleStruct
    {
        public static TupleStruct<T1, T2> Create<T1, T2>(T1 a, T2 b) => new(a, b);
    }

    [Serializable]
    public struct Pair<T1, T2> : IEquatable<Pair<T1, T2>>
    {
        readonly T1 first;
        readonly T2 second;
        public Pair(T1 first, T2 second) { this.first = first; this.second = second; }
        public T1 First => first;
        public T2 Second => second;
        public static implicit operator Tuple<T1, T2>(Pair<T1, T2> from) => new(from.first, from.second);
        public static implicit operator Pair<T1, T2>(Tuple<T1, T2> from) => new(from.Item1, from.Item2);
        public static implicit operator (T1, T2)(Pair<T1, T2> from) => (from.first, from.second);
        public static implicit operator Pair<T1, T2>((T1, T2) from) => new(from.Item1, from.Item2);
        public bool Equals(Pair<T1, T2> o) => EqualityComparer<T1>.Default.Equals(first, o.first) && EqualityComparer<T2>.Default.Equals(second, o.second);
        public override bool Equals(object o) => o is Pair<T1, T2> p && Equals(p);
        public static bool operator ==(Pair<T1, T2> a, Pair<T1, T2> b) => a.Equals(b);
        public static bool operator !=(Pair<T1, T2> a, Pair<T1, T2> b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(first, second);
        public override string ToString() => $"({first}, {second})";
    }

    public static partial class Int32Util
    {
        public static int Clamp(int x, int min, int max) => x < min ? min : x > max ? max : x;
        public static int ClampSafe(int x, int a, int b) => Clamp(x, Math.Min(a, b), Math.Max(a, b));
        public static byte ClampToByte(int x) => (byte)Clamp(x, 0, 255);
        public static bool IsClamped(int x, int min, int max) => x >= min && x <= max;
        public static int Log2(int x) => BitOperations.Log2((uint)x);
        public static int Pow2RoundUp(int x) => (int)System.Numerics.BitOperations.RoundUpToPowerOf2((uint)x);
        public static int Min(int a, int b, int c) => Math.Min(a, Math.Min(b, c));
        public static int Min(int a, int b, int c, int d) => Math.Min(Math.Min(a, b), Math.Min(c, d));
        public static int Max(int a, int b, int c) => Math.Max(a, Math.Max(b, c));
        public static int Max(int a, int b, int c, int d) => Math.Max(Math.Max(a, b), Math.Max(c, d));
        static class BitOperations { public static int Log2(uint x) => System.Numerics.BitOperations.Log2(x); }
    }

    public static partial class DoubleUtil
    {
        public static double Clamp(double x, double min, double max) => x < min ? min : x > max ? max : x;
        public static byte ClampToByte(double x) => x > 255 ? (byte)255 : x < 0 ? (byte)0 : (byte)x;
        public static int ClampToInt32(double x) => (int)Clamp(x, int.MinValue, int.MaxValue);
        public static double Lerp(double from, double to, double frac) => from + frac * (to - from);
        public static bool IsClamped(double x, double min, double max) => x >= min && x <= max;
        public static bool IsInteger(double x) => Math.Floor(x) == x;
        public static bool IsCloseToZero(double x) => Math.Abs(x) < 2.2204460492503131E-15;
        public static bool IsCloseToOne(double x) => IsCloseToZero(x - 1);
    }

    public static partial class FloatUtil
    {
        public static float Clamp(float x, float min, float max) => x < min ? min : x > max ? max : x;
        public static byte ClampToByte(float x) => x > 255 ? (byte)255 : x < 0 ? (byte)0 : (byte)x;
        public static float Lerp(float from, float to, float frac) => from + frac * (to - from);
        public static bool IsClamped(float x, float min, float max) => x >= min && x <= max;
        public static bool IsInteger(float x) => MathF.Floor(x) == x;
    }

    public static partial class ByteUtil
    {
        static readonly float[] _scaling = Enumerable.Range(0, 256).Select(i => i / 255f).ToArray();
        public static float ToScalingFloat(byte x) => _scaling[x];
        public static byte FastScale(byte x, byte frac) { int r = x * frac + 128; return (byte)((r + (r >> 8)) >> 8); }
    }

    public static class Int32Extensions { public static int Clamp(this int x, int min, int max) => Int32Util.Clamp(x, min, max); }
    public static class DoubleExtensions { public static double Clamp(this double x, double min, double max) => DoubleUtil.Clamp(x, min, max); }
    public static class SingleExtensions { public static float Clamp(this float x, float min, float max) => FloatUtil.Clamp(x, min, max); }
    public static class FloatExtensions { public static float Clamp(this float x, float min, float max) => FloatUtil.Clamp(x, min, max); }
    public static class CloneableExtensions { public static T CloneT<T>(this T what) where T : ICloneable => (T)what.Clone(); }

    public static partial class ExceptionUtil
    {
        public static void ThrowArgumentNullException(string name) => throw new ArgumentNullException(name);
        public static void ThrowArgumentException(string message, string name) => throw new ArgumentException(message, name);
        public static void ThrowArgumentException(string message) => throw new ArgumentException(message);
        public static void ThrowArgumentOutOfRangeException(string name) => throw new ArgumentOutOfRangeException(name);
        public static void ThrowInvalidOperationException(string message) => throw new InvalidOperationException(message);
        public static void ThrowObjectDisposedException(string name) => throw new ObjectDisposedException(name);
    }

    public static class ServiceProviderExtensions
    {
        public static T GetService<T>(this IServiceProvider from) where T : class => (T)from?.GetService(typeof(T));
        public static void AssertService<T>(this IServiceProvider from) where T : class { }
    }

    public struct Resolution
    {
        public double X { get; }
        public double Y { get; }
        public MeasurementUnit Units { get; }
        public Resolution(double x, double y, MeasurementUnit units) { X = x; Y = y; Units = units; }
    }

    public readonly partial struct UIScaleFactor
    {
        public int Dpi { get; }
        public UIScaleFactor(int dpi) => Dpi = dpi;
        public double Scale => Dpi / 96.0;
        [DllImport("user32.dll")] static extern int GetDpiForSystem();
        public static UIScaleFactor Current => new(GetDpiForSystem());
        public int ConvertInt32DIPsToPixels(int x) => (int)Math.Round(x * Scale);
        public float ConvertFloatDIPsToPixels(float x) => (float)(x * Scale);
    }

    // The memory that pictures lie in.
    public sealed unsafe partial class MemoryBlock : Disposable, ICloneable
    {
        readonly MemoryBlock _parent;
        void* _at;
        public long Length { get; }
        public MemoryBlock Parent => _parent;
        public MemoryBlock(int width, int height) : this(checked(4L * width * height)) { }
        public MemoryBlock(long bytes)
        {
            if (bytes <= 0) throw new ArgumentOutOfRangeException(nameof(bytes), "Bytes must be greater than zero");
            Length = bytes;
            _at = NativeMemory.AllocZeroed((nuint)bytes);
            GC.AddMemoryPressure(bytes);
        }
        public MemoryBlock(MemoryBlock parent, long offset, long length)
        {
            if (offset + length > parent.Length || offset < 0) throw new ArgumentOutOfRangeException(nameof(offset));
            _parent = parent;
            _at = (byte*)parent.VoidStar + offset;
            Length = length;
        }
        // (memory that belongs to somebody else: the picture both programs have)
        internal MemoryBlock(void* at, long length) { _at = at; Length = length; _borrowed = true; }
        readonly bool _borrowed;
        public void* VoidStar { get { ObjectDisposedException.ThrowIf(IsDisposed, this); return _at; } }
        public IntPtr Pointer => (IntPtr)VoidStar;
        public byte this[long i]
        {
            get => (ulong)i < (ulong)Length ? ((byte*)VoidStar)[i] : throw new ArgumentOutOfRangeException(nameof(i));
            set { if ((ulong)i >= (ulong)Length) throw new ArgumentOutOfRangeException(nameof(i)); ((byte*)VoidStar)[i] = value; }
        }
        public static void CopyBlock(MemoryBlock dst, long dstOffset, MemoryBlock src, long srcOffset, long length)
        {
            if (length < 0 || srcOffset < 0 || dstOffset < 0 || srcOffset + length > src.Length || dstOffset + length > dst.Length) throw new ArgumentOutOfRangeException(nameof(length));
            Buffer.MemoryCopy((byte*)src.VoidStar + srcOffset, (byte*)dst.VoidStar + dstOffset, length, length);
        }
        public MemoryBlock Clone() { var made = new MemoryBlock(Length); CopyBlock(made, 0, this, 0, Length); return made; }
        object ICloneable.Clone() => Clone();
        public byte[] ToByteArray() => ToByteArray(0, Length);
        public byte[] ToByteArray(long start, long length) => new Span<byte>((byte*)VoidStar + start, checked((int)length)).ToArray();
        protected override void Dispose(bool disposing)
        {
            if (_parent == null && !_borrowed && _at != null) { NativeMemory.Free(_at); GC.RemoveMemoryPressure(Length); }
            _at = null;
        }
    }

    // A picture for a menu or a control.
    public abstract class ImageResource
    {
        static long _last;
        Image _image;
        public long ID { get; } = Interlocked.Increment(ref _last);
        public Image Reference => _image ??= Load();
        public Image GetCopy() => new Bitmap(Reference);
        protected abstract Image Load();
        sealed class Given : ImageResource { readonly Image _it; public Given(Image it) => _it = it; protected override Image Load() => _it; }
        public static ImageResource FromImage(Image image) => image == null ? null : new Given(image);
    }
}

namespace PaintDotNet.Collections
{
    public static class EnumerableExtensions
    {
        public static int FirstIndexWhere<T>(this IEnumerable<T> of, Func<T, bool> which)
        {
            int i = 0;
            foreach (var one in of) { if (which(one)) return i; i++; }
            return -1;
        }
        public static T[] ToArrayEx<T>(this IEnumerable<T> of) => of.ToArray();
        public static T[] ToArrayEx<T>(this System.Collections.IEnumerable of) => of.Cast<T>().ToArray();
        public static void ForEach<T>(this IEnumerable<T> of, Action<T> what) { foreach (var one in of) what(one); }
    }
}

namespace PaintDotNet.Threading
{
    public sealed class PdnSynchronizationContext : SynchronizationContext
    {
        static PdnSynchronizationContext _it;
        readonly SynchronizationContext _under;
        PdnSynchronizationContext(SynchronizationContext under) => _under = under;
        internal static void Install(SynchronizationContext under) => _it = new(under);
        public static PdnSynchronizationContext Instance => _it;
        public override void Post(SendOrPostCallback d, object state) => _under.Post(d, state);
        public override void Send(SendOrPostCallback d, object state) => _under.Send(d, state);
    }
}
