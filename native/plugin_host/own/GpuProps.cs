// The settings of an effect by number or name, and small helpers around modes and colours.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using PaintDotNet.ComponentModel;
using PaintDotNet.Direct2D1;
using PaintDotNet.Direct2D1.Effects;
using PaintDotNet.Imaging;

namespace PaintDotNet.ComponentModel
{
    public static class ObjectRefExtensions
    {
        public static IObjectRef CreateRef(this IObjectRef it) => Refs.Of(it);
        public static T CreateRef<T>(this IObjectRef it) where T : class, IObjectRef => it.TryCreateRef<T>() ?? throw new InvalidCastException($"{it.GetType().Name} isn't {typeof(T).Name}");
        public static IObjectRef CreateRef(this IObjectRef it, Type of) => it.TryCreateRef(of) ?? throw new InvalidCastException($"{it.GetType().Name} isn't {of.Name}");
        public static IObjectRef TryCreateRef(this IObjectRef it, Type of) => of.IsInstanceOfType(it) ? Refs.Of(it) : null;
        public static T TryCreateRef<T>(this IObjectRef it) where T : class, IObjectRef => it is T t ? Refs.Of(t) : null;
        public static bool? TryCreateRef<T>(this IObjectRef it, out T made) where T : class, IObjectRef { made = it.TryCreateRef<T>(); return it == null ? null : made != null; }
    }
}

namespace PaintDotNet.Direct2D1
{
    public static class DeviceColorSpaceExtensions
    {
        static Turn Straight(Turn t, DeviceColorSpace space) => space == DeviceColorSpace.ScRgb ? t.Linear() : t;
        static Turn Bent(Turn t, DeviceColorSpace space) => space == DeviceColorSpace.ScRgb ? t : t.Srgb();
        public static PaintDotNet.Dxgi.DxgiColorSpace ToDxgiColorSpace(this DeviceColorSpace space) => space == DeviceColorSpace.ScRgb ? PaintDotNet.Dxgi.DxgiColorSpace.RgbFullGamma10NoneP709 : PaintDotNet.Dxgi.DxgiColorSpace.RgbFullGamma22NoneP709;
        public static ColorRgba128Float GetColor(this DeviceColorSpace space, SrgbColorA c) => ColorRgba128Float.Of(Straight(c.T(), space));
        public static ColorRgb96Float GetColor(this DeviceColorSpace space, SrgbColor c) => ColorRgb96Float.Of(Straight(c.T(), space));
        public static ColorRgba128Float GetColor(this DeviceColorSpace space, LinearColorA c) => ColorRgba128Float.Of(Bent(c.T(), space));
        public static ColorRgb96Float GetColor(this DeviceColorSpace space, LinearColor c) => ColorRgb96Float.Of(Bent(c.T(), space));
    }

    public static unsafe class DeviceEffectPropertiesExtensions
    {
        const DeviceEffectPropertyType Any = DeviceEffectPropertyType.Unknown;
        static int N<TIndex>(TIndex index) where TIndex : unmanaged => sizeof(TIndex) switch { 1 => *(byte*)&index, 2 => *(short*)&index, _ => *(int*)&index };
        static TIndex E<TIndex>(int index) where TIndex : unmanaged => *(TIndex*)&index;
        static Exception None(object what) => new ArgumentException($"The effect has no property {what}");
        static int Number(IDeviceEffectProperties p, string name) => p.TryGetPropertyIndex(name, out int i) ? i : throw None(name);

        // (how a value lies: as it is, but a truth value takes four bytes)
        static T Read<T>(IDeviceEffectProperties p, int index, DeviceEffectPropertyType type)
        {
            if (typeof(T) == typeof(bool)) { int v = 0; p.GetValue(index, type, new Span<byte>(&v, 4)); return (T)(object)(v != 0); }
            if (typeof(T) == typeof(string)) return (T)(object)Words.It.Get(p, index);
            if (RuntimeHelpers.IsReferenceOrContainsReferences<T>()) return (T)p.GetValueRef(index, type, typeof(T));
            T value = default;
            p.GetValue(index, type, MemoryMarshal.CreateSpan(ref Unsafe.As<T, byte>(ref value), Unsafe.SizeOf<T>()));
            return value;
        }
        static void Write<T>(IDeviceEffectProperties p, int index, DeviceEffectPropertyType type, in T value)
        {
            if (value is bool b) { int v = b ? 1 : 0; p.SetValue(index, type == Any ? DeviceEffectPropertyType.Boolean : type, new ReadOnlySpan<byte>(&v, 4)); }
            else if (value is string s) Words.It.Set(p, index, type == Any ? DeviceEffectPropertyType.String : type, s);
            else if (RuntimeHelpers.IsReferenceOrContainsReferences<T>()) p.SetValueRef(index, type == Any ? DeviceEffectPropertyType.IObjectRef : type, (IObjectRef)value);
            else { T copy = value; p.SetValue(index, type, MemoryMarshal.CreateReadOnlySpan(ref Unsafe.As<T, byte>(ref copy), Unsafe.SizeOf<T>())); }
        }

        public static bool TryGetSubProperties<TIndex>(this IDeviceEffectProperties p, TIndex index, out IDeviceEffectProperties sub) where TIndex : unmanaged => p.TryGetSubProperties(N(index), out sub);
        public static IDeviceEffectProperties TryGetSubProperties(this IDeviceEffectProperties p, int index) => p.TryGetSubProperties(index, out var sub) ? sub : null;
        public static IDeviceEffectProperties TryGetSubProperties<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => TryGetSubProperties(p, N(index));
        public static IDeviceEffectProperties GetSubProperties(this IDeviceEffectProperties p, int index) => TryGetSubProperties(p, index) ?? throw None(index);
        public static IDeviceEffectProperties GetSubProperties<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => GetSubProperties(p, N(index));

        public static bool TryGetPropertyName<TIndex>(this IDeviceEffectProperties p, TIndex index, out string name) where TIndex : unmanaged => p.TryGetPropertyName(N(index), out name);
        public static string TryGetPropertyName(this IDeviceEffectProperties p, int index) => p.TryGetPropertyName(index, out var name) ? name : null;
        public static string TryGetPropertyName<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => TryGetPropertyName(p, N(index));
        public static string GetPropertyName(this IDeviceEffectProperties p, int index) => TryGetPropertyName(p, index) ?? throw None(index);
        public static string GetPropertyName<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => GetPropertyName(p, N(index));

        public static bool TryGetPropertyIndex<TIndex>(this IDeviceEffectProperties p, string name, out TIndex index) where TIndex : unmanaged { bool is_ = p.TryGetPropertyIndex(name, out int i); index = E<TIndex>(i); return is_; }
        public static int? TryGetPropertyIndex(this IDeviceEffectProperties p, string name) => p.TryGetPropertyIndex(name, out int i) ? i : null;
        public static TIndex? TryGetPropertyIndex<TIndex>(this IDeviceEffectProperties p, string name) where TIndex : unmanaged => p.TryGetPropertyIndex(name, out int i) ? E<TIndex>(i) : null;
        public static int GetPropertyIndex(this IDeviceEffectProperties p, string name) => Number(p, name);
        public static TIndex GetPropertyIndex<TIndex>(this IDeviceEffectProperties p, string name) where TIndex : unmanaged => E<TIndex>(Number(p, name));
        public static void GetPropertyIndex(this IDeviceEffectProperties p, string name, out int index) => index = Number(p, name);
        public static void GetPropertyIndex<TIndex>(this IDeviceEffectProperties p, string name, out TIndex index) where TIndex : unmanaged => index = E<TIndex>(Number(p, name));

        public static bool TryGetPropertyType<TIndex>(this IDeviceEffectProperties p, TIndex index, out DeviceEffectPropertyType type) where TIndex : unmanaged => p.TryGetPropertyType(N(index), out type);
        public static DeviceEffectPropertyType? TryGetPropertyType(this IDeviceEffectProperties p, int index) => p.TryGetPropertyType(index, out var type) ? type : null;
        public static DeviceEffectPropertyType? TryGetPropertyType<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => TryGetPropertyType(p, N(index));
        public static DeviceEffectPropertyType GetPropertyType(this IDeviceEffectProperties p, int index) => TryGetPropertyType(p, index) ?? throw None(index);
        public static DeviceEffectPropertyType GetPropertyType<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => GetPropertyType(p, N(index));

        public static bool TryGetValueSize<TIndex>(this IDeviceEffectProperties p, TIndex index, out int size) where TIndex : unmanaged => p.TryGetValueSize(N(index), out size);
        public static int? TryGetValueSize(this IDeviceEffectProperties p, int index) => p.TryGetValueSize(index, out int size) ? size : null;
        public static int? TryGetValueSize<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => TryGetValueSize(p, N(index));
        public static int GetValueSize(this IDeviceEffectProperties p, int index) => TryGetValueSize(p, index) ?? throw None(index);
        public static int GetValueSize<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => GetValueSize(p, N(index));

        public static IObjectRef GetValueRef(this IDeviceEffectProperties p, int index, Type of) => p.GetValueRef(index, Any, of);
        public static IObjectRef GetValueRef<TIndex>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, Type of) where TIndex : unmanaged => p.GetValueRef(N(index), type, of);
        public static IObjectRef GetValueRef<TIndex>(this IDeviceEffectProperties p, TIndex index, Type of) where TIndex : unmanaged => p.GetValueRef(N(index), Any, of);
        public static T GetValueRef<T>(this IDeviceEffectProperties p, int index, DeviceEffectPropertyType type) where T : class, IObjectRef => (T)p.GetValueRef(index, type, typeof(T));
        public static IObjectRef GetValueRef(this IDeviceEffectProperties p, int index) => p.GetValueRef(index, Any, typeof(IObjectRef));
        public static T GetValueRef<T>(this IDeviceEffectProperties p, int index) where T : class, IObjectRef => (T)p.GetValueRef(index, Any, typeof(T));
        public static void GetValueRef<T>(this IDeviceEffectProperties p, int index, DeviceEffectPropertyType type, out T value) where T : class, IObjectRef => value = (T)p.GetValueRef(index, type, typeof(T));
        public static void GetValueRef<T>(this IDeviceEffectProperties p, int index, out T value) where T : class, IObjectRef => value = (T)p.GetValueRef(index, Any, typeof(T));
        public static void GetValueRef<TIndex, T>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, out T value) where TIndex : unmanaged where T : class, IObjectRef => value = (T)p.GetValueRef(N(index), type, typeof(T));
        public static void GetValueRef<TIndex, T>(this IDeviceEffectProperties p, TIndex index, out T value) where TIndex : unmanaged where T : class, IObjectRef => value = (T)p.GetValueRef(N(index), Any, typeof(T));
        public static T GetValueRefByName<T>(this IDeviceEffectProperties p, string name, DeviceEffectPropertyType type) where T : class, IObjectRef => (T)p.GetValueRefByName(name, type, typeof(T));
        public static T GetValueRefByName<T>(this IDeviceEffectProperties p, string name) where T : class, IObjectRef => (T)p.GetValueRefByName(name, Any, typeof(T));
        public static void GetValueRefByName<T>(this IDeviceEffectProperties p, string name, DeviceEffectPropertyType type, out T value) where T : class, IObjectRef => value = (T)p.GetValueRefByName(name, type, typeof(T));
        public static void GetValueRefByName<T>(this IDeviceEffectProperties p, string name, out T value) where T : class, IObjectRef => value = (T)p.GetValueRefByName(name, Any, typeof(T));

        public static void GetValue(this IDeviceEffectProperties p, int index, Span<byte> data) => p.GetValue(index, Any, data);
        public static void GetValue(this IDeviceEffectProperties p, int index, Memory<byte> data) => p.GetValue(index, Any, data.Span);
        public static void GetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, Span<byte> data) where TIndex : unmanaged => p.GetValue(N(index), type, data);
        public static void GetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, Memory<byte> data) where TIndex : unmanaged => p.GetValue(N(index), type, data.Span);
        public static void GetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, Span<byte> data) where TIndex : unmanaged => p.GetValue(N(index), Any, data);
        public static void GetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, Memory<byte> data) where TIndex : unmanaged => p.GetValue(N(index), Any, data.Span);
        public static T GetValue<T>(this IDeviceEffectProperties p, int index, DeviceEffectPropertyType type) where T : unmanaged => Read<T>(p, index, type);
        public static T GetValue<T>(this IDeviceEffectProperties p, int index) where T : unmanaged => Read<T>(p, index, Any);
        public static bool GetValueBoolean(this IDeviceEffectProperties p, int index) => Read<bool>(p, index, DeviceEffectPropertyType.Boolean);
        public static bool GetValueBoolean<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => Read<bool>(p, N(index), DeviceEffectPropertyType.Boolean);
        public static string GetValueString(this IDeviceEffectProperties p, int index) => Words.It.Get(p, index);
        public static string GetValueString<TIndex>(this IDeviceEffectProperties p, TIndex index) where TIndex : unmanaged => Words.It.Get(p, N(index));
        public static void GetValue<T>(this IDeviceEffectProperties p, int index, DeviceEffectPropertyType type, out T value) where T : unmanaged => value = Read<T>(p, index, type);
        public static void GetValue<T>(this IDeviceEffectProperties p, int index, out T value) where T : unmanaged => value = Read<T>(p, index, Any);
        public static void GetValue<TIndex, T>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, out T value) where TIndex : unmanaged where T : unmanaged => value = Read<T>(p, N(index), type);
        public static void GetValue<TIndex, T>(this IDeviceEffectProperties p, TIndex index, out T value) where TIndex : unmanaged where T : unmanaged => value = Read<T>(p, N(index), Any);
        public static T GetValueByName<T>(this IDeviceEffectProperties p, string name, DeviceEffectPropertyType type) where T : unmanaged => Read<T>(p, Number(p, name), type);
        public static string GetValueByNameString(this IDeviceEffectProperties p, string name) => Words.It.Get(p, Number(p, name));
        public static T GetValueByName<T>(this IDeviceEffectProperties p, string name) where T : unmanaged => Read<T>(p, Number(p, name), Any);
        public static void GetValueByName<T>(this IDeviceEffectProperties p, string name, DeviceEffectPropertyType type, out T value) where T : unmanaged => value = Read<T>(p, Number(p, name), type);
        public static void GetValueByName<T>(this IDeviceEffectProperties p, string name, out T value) where T : unmanaged => value = Read<T>(p, Number(p, name), Any);

        public static void SetValueRef(this IDeviceEffectProperties p, int index, IObjectRef value) => p.SetValueRef(index, Any, value);
        public static void SetValueRef<TIndex>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, IObjectRef value) where TIndex : unmanaged => p.SetValueRef(N(index), type, value);
        public static void SetValueRef<TIndex>(this IDeviceEffectProperties p, TIndex index, IObjectRef value) where TIndex : unmanaged => p.SetValueRef(N(index), Any, value);
        public static void SetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, ReadOnlySpan<byte> data) where TIndex : unmanaged => p.SetValue(N(index), type, data);
        public static void SetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, ReadOnlySpan<byte> data) where TIndex : unmanaged => p.SetValue(N(index), Any, data);
        public static void SetValue(this IDeviceEffectProperties p, int index, DeviceEffectPropertyType type, ReadOnlyMemory<byte> data) => p.SetValue(index, type, data.Span);
        public static void SetValue(this IDeviceEffectProperties p, int index, ReadOnlyMemory<byte> data) => p.SetValue(index, Any, data.Span);
        public static void SetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, ReadOnlyMemory<byte> data) where TIndex : unmanaged => p.SetValue(N(index), type, data.Span);
        public static void SetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, ReadOnlyMemory<byte> data) where TIndex : unmanaged => p.SetValue(N(index), Any, data.Span);
        public static void SetValue<T>(this IDeviceEffectProperties p, int index, DeviceEffectPropertyType type, in T value) where T : unmanaged => Write(p, index, type, value);
        public static void SetValue<T>(this IDeviceEffectProperties p, int index, in T value) where T : unmanaged => Write(p, index, Any, value);
        public static void SetValue<TIndex, T>(this IDeviceEffectProperties p, TIndex index, DeviceEffectPropertyType type, in T value) where TIndex : unmanaged where T : unmanaged => Write(p, N(index), type, value);
        public static void SetValue<TIndex, T>(this IDeviceEffectProperties p, TIndex index, in T value) where TIndex : unmanaged where T : unmanaged => Write(p, N(index), Any, value);
        public static void SetValue(this IDeviceEffectProperties p, int index, string value) => Write(p, index, Any, value);
        public static void SetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, string value) where TIndex : unmanaged => Write(p, N(index), Any, value);
        public static void SetValue(this IDeviceEffectProperties p, int index, bool value) => Write(p, index, Any, value);
        public static void SetValue<TIndex>(this IDeviceEffectProperties p, TIndex index, bool value) where TIndex : unmanaged => Write(p, N(index), Any, value);
        public static void SetValueByName(this IDeviceEffectProperties p, string name, ReadOnlySpan<byte> data) => p.SetValueByName(name, Any, data);
        public static void SetValueByName(this IDeviceEffectProperties p, string name, DeviceEffectPropertyType type, ReadOnlyMemory<byte> data) => p.SetValueByName(name, type, data.Span);
        public static void SetValueByName(this IDeviceEffectProperties p, string name, ReadOnlyMemory<byte> data) => p.SetValueByName(name, Any, data.Span);
        public static void SetValueByName<T>(this IDeviceEffectProperties p, string name, DeviceEffectPropertyType type, in T value) where T : unmanaged => Write(p, Number(p, name), type, value);
        public static void SetValueByName<T>(this IDeviceEffectProperties p, string name, in T value) where T : unmanaged => Write(p, Number(p, name), Any, value);
        public static void SetValueByName(this IDeviceEffectProperties p, string name, bool value) => Write(p, Number(p, name), Any, value);
        public static void SetValueByName(this IDeviceEffectProperties p, string name, string value) => Write(p, Number(p, name), Any, value);
    }
}

namespace PaintDotNet.Direct2D1.Effects
{
    public static class MixModeExtensions
    {
        static T Only<T>(bool is_, MixMode mode, int first) where T : struct, Enum => is_ ? (T)Enum.ToObject(typeof(T), (int)mode - first) : throw new ArgumentException($"{mode} isn't a {typeof(T).Name}");
        public static bool IsBlendMode(this MixMode mode) => (int)mode is >= 1000 and < 2000;
        public static BlendMode ToBlendMode(this MixMode mode) => Only<BlendMode>(mode.IsBlendMode(), mode, 1000);
        public static bool IsBlendMode2(this MixMode mode) => (int)mode is >= 2000 and < 3000;
        public static BlendMode2 ToBlendMode2(this MixMode mode) => Only<BlendMode2>(mode.IsBlendMode2(), mode, 2000);
        public static bool IsCompositeMode(this MixMode mode) => (int)mode is >= 0 and < 1000;
        public static CompositeMode ToCompositeMode(this MixMode mode) => Only<CompositeMode>(mode.IsCompositeMode(), mode, 0);
    }
    public static class MixModeUtil
    {
        public static MixMode From(BlendMode mode) => (MixMode)((int)mode + 1000);
        public static MixMode From(BlendMode2 mode) => (MixMode)((int)mode + 2000);
        public static MixMode From(CompositeMode mode) => (MixMode)(int)mode;
        public static IReadOnlyList<MixMode> GetUserMixModes() => Enum.GetValues<MixMode>();
    }
    public static class PixelSwizzleExtensions
    {
        public static ChannelSelector GetOutputChannel(this PixelSwizzle swizzle, ChannelSelector inputChannel) => (ChannelSelector)(((int)swizzle >> (2 * (int)inputChannel)) & 3);
    }
}

namespace PaintDotNet
{
    // A stretch of values in memory.
    public readonly unsafe struct ExtentPtr<T> : IEquatable<ExtentPtr<T>> where T : unmanaged
    {
        public ExtentPtr(T* ptr, int length) : this(ptr, (nint)length) { }
        public ExtentPtr(T* ptr, long length) : this(ptr, (nint)length) { }
        public ExtentPtr(T* ptr, nint length) { Ptr = ptr; Length = length; }
        public static ExtentPtr<T> Empty => default;
        public static nint MaxLength => nint.MaxValue / sizeof(T);
        public T* Ptr { get; }
        public T* EndPtr => Ptr + Length;
        public bool IsEmpty => Length == 0;
        public nint Length { get; }
        public nuint BufferSize => (nuint)(Length * sizeof(T));
        public ref T this[nint index] { get { if ((nuint)index >= (nuint)Length) throw new ArgumentOutOfRangeException(nameof(index)); return ref Ptr[index]; } }
        public ref T this[nuint index] => ref this[(nint)index];
        public ExtentPtr<U> Cast<U>() where U : unmanaged => new((U*)Ptr, Length * sizeof(T) / sizeof(U));
        public void Clear() => Fill(default);
        public void Fill(T value) { for (nint i = 0; i < Length; i++) Ptr[i] = value; }
        public void CopyTo(ExtentPtr<T> to) { if (to.Length < Length) throw new ArgumentException("The target is too short"); Buffer.MemoryCopy(Ptr, to.Ptr, to.Length * sizeof(T), Length * sizeof(T)); }
        public void CopyToClipped(ExtentPtr<T> to) => Slice(0, Math.Min(Length, to.Length)).CopyTo(to);
        public bool TryCopyTo(ExtentPtr<T> to) { if (to.Length < Length) return false; CopyTo(to); return true; }
        public T* GetAddressOfElement(nint index) => Ptr + index;
        public T* GetAddressOfElement(nuint index) => Ptr + index;
        public T* GetPinnableReference() => Ptr;
        public ExtentPtr<T> Slice(nint start) => Slice(start, Length - start);
        public ExtentPtr<T> Slice(nuint start) => Slice((nint)start);
        public ExtentPtr<T> Slice(nint start, nint length) => start < 0 || length < 0 || start + length > Length ? throw new ArgumentOutOfRangeException(nameof(start)) : new(Ptr + start, length);
        public ExtentPtr<T> Slice(nuint start, nuint length) => Slice((nint)start, (nint)length);
        public T[] ToArray() { var all = new T[Length]; for (nint i = 0; i < Length; i++) all[i] = Ptr[i]; return all; }
        public bool SequenceEqual(ExtentPtr<T> o) { if (o.Length != Length) return false; for (nint i = 0; i < Length * sizeof(T); i++) if (((byte*)Ptr)[i] != ((byte*)o.Ptr)[i]) return false; return true; }
        public bool Equals(ExtentPtr<T> o) => Ptr == o.Ptr && Length == o.Length;
        public override bool Equals(object obj) => obj is ExtentPtr<T> o && Equals(o);
        public override int GetHashCode() => HashCode.Combine((nint)Ptr, Length);
        public static bool operator ==(ExtentPtr<T> a, ExtentPtr<T> b) => a.Equals(b);
        public static bool operator !=(ExtentPtr<T> a, ExtentPtr<T> b) => !a.Equals(b);
        public ExtentPtr.Enumerator<T> GetEnumerator() => new(this);
    }
    public static unsafe class ExtentPtr
    {
        public static ExtentPtr<T> Create<T>(T* ptr, nint length) where T : unmanaged => new(ptr, length);
        public static void VerifyEqualLengths<T1, T2>(ExtentPtr<T1> a, ExtentPtr<T2> b) where T1 : unmanaged where T2 : unmanaged { if (a.Length != b.Length) throw new ArgumentException("The lengths differ"); }
        public static void VerifyEqualLengths<T1, T2, T3>(ExtentPtr<T1> a, ExtentPtr<T2> b, ExtentPtr<T3> c) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged { VerifyEqualLengths(a, b); VerifyEqualLengths(a, c); }
        public static void AssertEqualLengths<T1, T2>(ExtentPtr<T1> a, ExtentPtr<T2> b) where T1 : unmanaged where T2 : unmanaged { }
        public static void AssertEqualLengths<T1, T2, T3>(ExtentPtr<T1> a, ExtentPtr<T2> b, ExtentPtr<T3> c) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged { }
        public ref struct Enumerator<T> where T : unmanaged
        {
            readonly ExtentPtr<T> _of;
            nint _at;
            internal Enumerator(ExtentPtr<T> of) { _of = of; _at = -1; }
            public ref T Current => ref _of.Ptr[_at];
            public bool MoveNext() => ++_at < _of.Length;
        }
    }
    public static unsafe class ExtentPtrExtensions
    {
        public static void VerifyIndex<T>(this ExtentPtr<T> e, nint index) where T : unmanaged { if ((nuint)index >= (nuint)e.Length) throw new ArgumentOutOfRangeException(nameof(index)); }
        public static void VerifyIndex<T>(this ExtentPtr<T> e, nuint index) where T : unmanaged => e.VerifyIndex((nint)index);
        public static void VerifyRange<T>(this ExtentPtr<T> e, nint startIndex, nint length) where T : unmanaged => e.Slice(startIndex, length);
        public static void VerifyRange<T>(this ExtentPtr<T> e, nuint startIndex, nuint length) where T : unmanaged => e.Slice(startIndex, length);
        public static void CopyTo<T>(this ExtentPtr<T> e, Span<T> to) where T : unmanaged => new ReadOnlySpan<T>(e.Ptr, checked((int)e.Length)).CopyTo(to);
    }
    public static unsafe class UnsafeExtentPtr
    {
        public static ExtentPtr<T> AddByteOffset<T>(ExtentPtr<T> e, nint byteOffset) where T : unmanaged => new((T*)((byte*)e.Ptr + byteOffset), e.Length);
        public static ExtentPtr<T> AddByteOffset<T>(ExtentPtr<T> e, nuint byteOffset) where T : unmanaged => AddByteOffset(e, (nint)byteOffset);
        public static ExtentPtr<T> SubtractByteOffset<T>(ExtentPtr<T> e, nint byteOffset) where T : unmanaged => AddByteOffset(e, -byteOffset);
        public static ExtentPtr<T> SubtractByteOffset<T>(ExtentPtr<T> e, nuint byteOffset) where T : unmanaged => AddByteOffset(e, -(nint)byteOffset);
    }
}
