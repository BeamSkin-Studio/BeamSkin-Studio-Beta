// Effects for the graphics card: what lies between a plugin and Windows' own Direct2D. Each object here holds one of Direct2D.
// The pictures that an effect is put together from are nodes (Node): they are joined in Direct2D only when something is drawn, so that
// effects made of several others (GpuEffects.cs) can change until then.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Threading;
using PaintDotNet.ComponentModel;
using PaintDotNet.Dxgi;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet
{
    static class Lack { public static Exception Of(string what) => new MissingMethodException("Not here: " + what); }
}

namespace PaintDotNet.Direct2D1
{
    using static Slots;

    public class Direct2D1Exception : Exception { public Direct2D1Exception(string message, int result) : base(message) => HResult = result; public Direct2D1Exception() { } }
    public class RecreateDeviceContextException : Direct2D1Exception { public RecreateDeviceContextException(string message, int result) : base(message, result) { } public RecreateDeviceContextException() { } }

    static unsafe class Raw
    {
        public static void* F(void* of, int slot) => (*(void***)of)[slot];
        public static void AddRef(void* p) { if (p != null) ((delegate* unmanaged[Stdcall]<void*, uint>)F(p, 1))(p); }
        public static void Release(void* p) { if (p != null) ((delegate* unmanaged[Stdcall]<void*, uint>)F(p, 2))(p); }
        public static void* As(void* p, Guid id) { void* made; return ((delegate* unmanaged[Stdcall]<void*, Guid*, void**, int>)F(p, 0))(p, &id, &made) < 0 ? null : made; }
        public static void Check(int result)
        {
            if (result >= 0) return;
            throw (uint)result switch
            {
                0x8899000C or 0x887A0005 or 0x887A0006 or 0x887A0007 => new RecreateDeviceContextException("The graphics card took too long and Windows started it again. Smaller settings may help.", result),
                0x8007000E or 0x8876017C or 0x887A0004 or 0x8899001D => new Direct2D1Exception("The memory of the graphics card is not enough for this.", result),
                _ => new Direct2D1Exception($"Direct2D could not do this (0x{result:X8}).", result),
            };
        }
    }

    // Counted: a node that another one uses lives on when the plugin has thrown its own hold away.
    abstract unsafe class Native : IObjectRef
    {
        internal void* P;
        int _uses = 1;
        protected Native(void* p) => P = p;
        ~Native() => Free();
        public bool IsDisposed => Volatile.Read(ref _uses) <= 0;
        public void Dispose() => Let();
        internal void Hold() => Interlocked.Increment(ref _uses);
        internal void Let() { if (Interlocked.Decrement(ref _uses) == 0) { GC.SuppressFinalize(this); Free(); } }
        protected virtual void Free() { var p = P; P = null; Raw.Release(p); }
        internal static void* Of(object it) => it == null ? null : it is Native n ? n.P : throw Lack.Of(it.GetType().Name);
    }

    abstract unsafe class Resource : Native, IDirect2DResource
    {
        protected Resource(void* p) : base(p) { }
        public IDirect2DFactory Factory => Gpu.It.Factory;
    }

    // The card. (Windows draws itself when there is none: slow, but the same.)
    sealed unsafe class Gpu
    {
        static Gpu _it;
        static readonly object _lock = new();
        public static Gpu It { get { lock (_lock) return _it ??= new Gpu(); } }
        // (after the card has been started again nothing of before works)
        public static void Lost() { lock (_lock) _it = null; if (Own.On) Card.Lost(); }
        public static bool IsLost(Exception e) => unchecked((uint)e.HResult) is 0x8899000C or 0x887A0005 or 0x887A0006 or 0x887A0007 or 0x887A0020;
        public readonly IDirect2DFactory Factory;
        public readonly void* Device;
        public readonly bool Real;

        [DllImport("d3d11.dll")] static extern int D3D11CreateDevice(void* adapter, int type, void* software, uint flags, int* levels, uint count, uint sdk, void** device, int* level, void** context);
        [DllImport("d2d1.dll")] static extern int D2D1CreateFactory(int type, Guid* id, int* options, void** factory);

        Gpu()
        {
            if (Own.On) { Factory = new OwnFactory(); Real = Card.It.Real; return; }
            void* d3d = null, dxgi, factory, device;
            int* levels = stackalloc int[] { 0xb100, 0xb000, 0xa100, 0xa000 };
            Real = Environment.GetEnvironmentVariable("SKIN_MAKER_NO_GPU") != "1" && D3D11CreateDevice(null, 1, null, 0x20, levels, 4, 7, &d3d, null, null) >= 0;
            if (!Real) Raw.Check(D3D11CreateDevice(null, 5, null, 0x20, levels, 4, 7, &d3d, null, null));
            var id = IdD2D1Factory1;
            int options = 0;
            Raw.Check(D2D1CreateFactory(1, &id, &options, &factory));
            Factory = new Factory(factory);
            dxgi = Raw.As(d3d, new Guid("54ec77fa-1377-44e6-8c32-88fd5f44c84c"));
            int result = ((delegate* unmanaged[Stdcall]<void*, void*, void**, int>)Raw.F(factory, D2D1Factory1.CreateDevice))(factory, dxgi, &device);
            Raw.Release(dxgi); Raw.Release(d3d);
            Raw.Check(result);
            Device = device;
        }

        public Context Create()
        {
            if (Own.On) return new OwnContext();
            void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, void**, int>)Raw.F(Device, D2D1Device.CreateDeviceContext))(Device, 1, &made));
            return new WindowsContext(made);
        }
    }

    // ------------------------------------------------------------------------------------------------ pictures
    abstract unsafe class Node : Resource, IDeviceImage
    {
        static long _pass;
        internal static long NextPass() => Interlocked.Increment(ref _pass);
        protected Node(void* p) : base(p) { }
        // The picture as Direct2D has it, with all that it is made of joined. (``pass``: nothing is joined twice for one drawing.)
        internal virtual void* Ready(long pass) => P;
        // (the same for the effects that are worked out here, GpuOwn.cs: the picture or the step that stands behind this one)
        internal virtual Node Core(long pass) => this;
        internal virtual RectFloat? Known => null;
        internal static Node Of(IDeviceImage image) => image switch { null => null, Node n => n, Effects.DeviceEffect e => e.Inner, DynamicImage d => d.Inner, _ => throw Lack.Of(image.GetType().Name) };
    }

    // A picture that is a view of another one, and knows what its numbers mean.
    sealed unsafe class Shown : Node, global::PaintDotNet.Effects.Gpu.IGpuEffectInputImage, IBitmapImage, IBufferedImage
    {
        readonly Node _of;
        public AlphaMode AlphaMode { get; }
        public IDeviceColorContext ColorContext { get; }
        public Shown(Node of, AlphaMode alpha, IDeviceColorContext colors) : base(null) { _of = of; of.Hold(); AlphaMode = alpha; ColorContext = colors; }
        internal override void* Ready(long pass) => _of.Ready(pass);
        internal override Node Core(long pass) => _of.Core(pass);
        protected override void Free() => _of.Let();
    }

    abstract unsafe class DeviceBitmap : Node
    {
        protected DeviceBitmap(void* p) : base(p) { }
        public abstract SizeInt32 PixelSize { get; }
        public abstract DevicePixelFormat PixelFormat { get; }
        public abstract void CopyFromBitmap(Point2Int32? to, IDeviceBitmap bitmap, in RectInt32? from = null);
        public abstract void CopyFromMemory(in RectInt32? to, void* data, int stride);
        public abstract MappedRect Map(MapOptions options);
        public abstract void Unmap();
    }
    sealed unsafe class WindowsBitmap : DeviceBitmap, IDeviceBitmap
    {
        internal WindowsBitmap(void* p) : base(p) { }
        public override SizeInt32 PixelSize { get { var s = ((delegate* unmanaged[MemberFunction]<void*, SizeInt32>)Raw.F(P, D2D1Bitmap.GetPixelSize))(P); return s; } }
        public SizeFloat Size => ((delegate* unmanaged[MemberFunction]<void*, SizeFloat>)Raw.F(P, D2D1Bitmap.GetSize))(P);
        public override DevicePixelFormat PixelFormat { get { var f = ((delegate* unmanaged[MemberFunction]<void*, Pair2>)Raw.F(P, D2D1Bitmap.GetPixelFormat))(P); return new((DxgiFormat)f.A, (AlphaMode)f.B); } }
        public Vector2Float Dpi { get { float x, y; ((delegate* unmanaged[Stdcall]<void*, float*, float*, void>)Raw.F(P, D2D1Bitmap.GetDpi))(P, &x, &y); return new(x, y); } }
        public BitmapOptions Options => (BitmapOptions)((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1Bitmap1.GetOptions))(P);
        public IDeviceColorContext ColorContext { get { void* c; ((delegate* unmanaged[Stdcall]<void*, void**, void>)Raw.F(P, D2D1Bitmap1.GetColorContext))(P, &c); return c == null ? null : new ColorContext(c); } }
        public override void CopyFromBitmap(Point2Int32? to, IDeviceBitmap bitmap, in RectInt32? from = null)
        {
            var at = to ?? default; var r = from is { } f ? new Edges(f) : default;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Point2Int32*, void*, Edges*, int>)Raw.F(P, D2D1Bitmap.CopyFromBitmap))(P, to == null ? null : &at, ((DeviceBitmap)Of(bitmap)).P, from == null ? null : &r));
        }
        public void CopyFromDeviceContext(Point2Int32? to, IDeviceContext context, in RectInt32? from = null)
        {
            var at = to ?? default; var r = from is { } f ? new Edges(f) : default;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Point2Int32*, void*, Edges*, int>)Raw.F(P, D2D1Bitmap.CopyFromRenderTarget))(P, to == null ? null : &at, Of(context), from == null ? null : &r));
        }
        public override void CopyFromMemory(in RectInt32? to, void* data, int stride)
        {
            var r = to is { } f ? new Edges(f) : default;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Edges*, void*, int, int>)Raw.F(P, D2D1Bitmap.CopyFromMemory))(P, to == null ? null : &r, data, stride));
        }
        public override MappedRect Map(MapOptions options)
        {
            Mapped m;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, Mapped*, int>)Raw.F(P, D2D1Bitmap1.Map))(P, (int)options, &m));
            return new(m.Bits, m.Pitch);
        }
        public override void Unmap() => Raw.Check(((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1Bitmap1.Unmap))(P));
        struct Mapped { public int Pitch; public void* Bits; }
    }
    struct Pair2 { public int A, B; }
    struct Edges
    {
        public int Left, Top, Right, Bottom;
        public Edges(RectInt32 r) { Left = r.X; Top = r.Y; Right = r.X + r.Width; Bottom = r.Y + r.Height; }
    }
    struct EdgesF
    {
        public float Left, Top, Right, Bottom;
        public EdgesF(RectFloat r) { Left = r.X; Top = r.Y; Right = End(r.X, r.Width); Bottom = End(r.Y, r.Height); }
        // (from endless to endless is no number)
        static float End(float from, float size) => float.IsPositiveInfinity(size) ? size : from + size;
        public readonly RectFloat Rect => new(Left, Top, Right - Left, Bottom - Top);
    }

    public unsafe struct MappedRect
    {
        public void* Buffer { readonly get; private set; }
        public int Stride { readonly get; private set; }
        public MappedRect(void* pBuffer, int stride) { this = default; Buffer = pBuffer; Stride = stride; }
    }

    sealed unsafe class CommandList : Node, ICommandList
    {
        internal CommandList(void* p) : base(p) { }
        public void Close() => Raw.Check(((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1CommandList.Close))(P));
    }

    sealed unsafe class ColorContext : Resource, IDeviceColorContext
    {
        internal ColorContext(void* p) : base(p) { }
        internal ColorContext(DeviceColorSpace space, byte[] bytes) : base(null) { _space = space; _bytes = bytes; }
        readonly DeviceColorSpace _space;
        readonly byte[] _bytes;
        internal Profile Profile;
        public DeviceColorSpace ColorSpace => P == null ? _space : (DeviceColorSpace)((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1ColorContext.GetColorSpace))(P);
        public DeviceColorContextType Type => default;
        public ReadOnlyMemory<byte> GetProfileBytes()
        {
            if (P == null) return _bytes ?? Array.Empty<byte>();
            var bytes = new byte[((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1ColorContext.GetProfileSize))(P)];
            fixed (byte* b = bytes) Raw.Check(((delegate* unmanaged[Stdcall]<void*, byte*, int, int>)Raw.F(P, D2D1ColorContext.GetProfile))(P, b, bytes.Length));
            return bytes;
        }
    }

    // ------------------------------------------------------------------------------------------------ one effect that Direct2D has, or that was told to it (a shader)
    abstract class EffectNode : Built, IDeviceEffect
    {
        protected EffectNode() { }
        protected override Node Build() => null;
        public bool IsInputSet(int index) => Input(index) != null;
        public IDeviceImage GetInput(int index) { Input(index)?.Hold(); return Input(index); }
        public void SetInput(int index, IDeviceImage input, bool invalidate = true) => Join(index, Of(input));
        public abstract int PropertyCount { get; }
        public virtual bool TryGetSubProperties(int index, out IDeviceEffectProperties sub) { sub = null; return false; }
        public abstract bool TryGetPropertyName(int index, out string name);
        public abstract bool TryGetPropertyIndex(string name, out int index);
        public abstract bool TryGetPropertyType(int index, out DeviceEffectPropertyType type);
        public abstract bool TryGetValueSize(int index, out int size);
        protected int Index(string name) => TryGetPropertyIndex(name, out var i) ? i : throw new ArgumentException("No property " + name);
        public abstract void GetValue(int index, DeviceEffectPropertyType type, Span<byte> data);
        public void GetValueByName(string name, DeviceEffectPropertyType type, Span<byte> data) => GetValue(Index(name), type, data);
        public abstract void SetValue(int index, DeviceEffectPropertyType type, ReadOnlySpan<byte> data);
        public void SetValueByName(string name, DeviceEffectPropertyType type, ReadOnlySpan<byte> data) => SetValue(Index(name), type, data);
        public abstract void SetValueRef(int index, DeviceEffectPropertyType type, IObjectRef value);
        public void SetValueRefByName(string name, DeviceEffectPropertyType type, IObjectRef value) => SetValueRef(Index(name), type, value);
        public abstract IObjectRef GetValueRef(int index, DeviceEffectPropertyType type, Type interfaceType);
        public IObjectRef GetValueRefByName(string name, DeviceEffectPropertyType type, Type interfaceType) => GetValueRef(Index(name), type, interfaceType);
    }
    sealed unsafe class WindowsEffect : EffectNode, IDeviceEffect
    {
        readonly List<IntPtr> _joined = new();
        void* _output;
        long _pass;

        internal WindowsEffect(void* p) { P = p; base.InputCount = NativeCount; while (_joined.Count < base.InputCount) _joined.Add(0); }

        protected override void Free()
        {
            base.Free();
            var (o, p) = ((IntPtr)_output, (IntPtr)P); _output = null; P = null;
            Raw.Release((void*)o); Raw.Release((void*)p);
        }

        int NativeCount => ((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1Effect.GetInputCount))(P);
        public override int InputCount
        {
            get => base.InputCount;
            set
            {
                Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(P, D2D1Effect.SetInputCount))(P, value));
                base.InputCount = value;
                while (_joined.Count > value) _joined.RemoveAt(_joined.Count - 1);
                while (_joined.Count < value) _joined.Add(0);
            }
        }

        internal override void* Ready(long pass)
        {
            if (_pass != pass)
            {
                _pass = pass;
                for (int i = 0; i < _joined.Count; i++)
                {
                    var now = Input(i) == null ? null : Input(i).Ready(pass);
                    if ((IntPtr)now == _joined[i]) continue;
                    ((delegate* unmanaged[Stdcall]<void*, int, void*, int, void>)Raw.F(P, D2D1Effect.SetInput))(P, i, now, 1);
                    _joined[i] = (IntPtr)now;
                }
            }
            if (_output == null) { void* o; ((delegate* unmanaged[Stdcall]<void*, void**, void>)Raw.F(P, D2D1Effect.GetOutput))(P, &o); _output = o; }
            return _output;
        }

        // ---- its properties
        public override int PropertyCount => ((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1Properties.GetPropertyCount))(P);
        public override bool TryGetPropertyName(int index, out string name)
        {
            int length = ((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(P, D2D1Properties.GetPropertyNameLength))(P, index);
            var chars = stackalloc char[length + 1];
            bool ok = length > 0 && ((delegate* unmanaged[Stdcall]<void*, int, char*, int, int>)Raw.F(P, D2D1Properties.GetPropertyName))(P, index, chars, length + 1) >= 0;
            name = ok ? new string(chars) : null;
            return ok;
        }
        public override bool TryGetPropertyIndex(string name, out int index)
        {
            fixed (char* n = name) index = ((delegate* unmanaged[Stdcall]<void*, char*, int>)Raw.F(P, D2D1Properties.GetPropertyIndex))(P, n);
            return index != -1;
        }
        public override bool TryGetPropertyType(int index, out DeviceEffectPropertyType type) { type = (DeviceEffectPropertyType)((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(P, D2D1Properties.GetType))(P, index); return type != 0; }
        public override bool TryGetValueSize(int index, out int size) { size = ((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(P, D2D1Properties.GetValueSize))(P, index); return TryGetPropertyType(index, out _); }
        // (Direct2D wants to hear its own kind of whole number, and plugins mix them up)
        int Kind(int index, DeviceEffectPropertyType type) =>
            type is DeviceEffectPropertyType.Int32 or DeviceEffectPropertyType.UInt32 or DeviceEffectPropertyType.Enum && TryGetPropertyType(index, out var real)
            && real is DeviceEffectPropertyType.Int32 or DeviceEffectPropertyType.UInt32 or DeviceEffectPropertyType.Enum ? (int)real : (int)type;
        public override void GetValue(int index, DeviceEffectPropertyType type, Span<byte> data)
        {
            fixed (byte* d = data) Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int, byte*, int, int>)Raw.F(P, D2D1Properties.GetValue))(P, index, Kind(index, type), d, data.Length));
        }
        public override void SetValue(int index, DeviceEffectPropertyType type, ReadOnlySpan<byte> data)
        {
            byte none = 0;
            fixed (byte* d = data) Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int, byte*, int, int>)Raw.F(P, D2D1Properties.SetValue))(P, index, Kind(index, type), d == null ? &none : d, data.Length));
        }
        public override void SetValueRef(int index, DeviceEffectPropertyType type, IObjectRef value)
        {
            using var copy = value is not Native && value is PaintDotNet.Imaging.IBitmapSource from ? Copied(from) : null;
            var p = copy != null ? copy.P : Of(value);
            SetValue(index, type, new ReadOnlySpan<byte>(&p, sizeof(void*)));
        }
        [DllImport("ole32.dll")] static extern int CoCreateInstance(Guid* of, void* outer, int where, Guid* like, void** made);
        // One of our pictures as Windows knows them (WIC).
        static ComObject Copied(PaintDotNet.Imaging.IBitmapSource from)
        {
            Guid maker = new("cacaf262-9370-4615-a13b-9f5539da4c0a"), like = new("ec5ec8a9-c395-4314-9c77-54d7a935ff70"), format = from.PixelFormat.Guid;
            var size = from.Size; int row = (size.Width * from.PixelFormat.GetBitsPerPixel() + 7) / 8;
            var bytes = new byte[Math.Max(1, row * size.Height)];
            void* wic, made;
            Raw.Check(CoCreateInstance(&maker, null, 1, &like, &wic));
            try
            {
                fixed (byte* b = bytes)
                {
                    from.CopyPixels(b, row, (uint)bytes.Length, null);
                    Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int, Guid*, int, int, byte*, void**, int>)Raw.F(wic, 20))(wic, size.Width, size.Height, &format, row, bytes.Length, b, &made));
                }
            }
            finally { Raw.Release(wic); }
            return new ComObject(made);
        }
        public override IObjectRef GetValueRef(int index, DeviceEffectPropertyType type, Type interfaceType)
        {
            void* p;
            GetValue(index, type, new Span<byte>(&p, sizeof(void*)));
            return p == null ? null : type == DeviceEffectPropertyType.ColorContext ? new ColorContext(p) : new ComObject(p);
        }
    }

    // An object of somebody else (ComputeSharp's for shaders).
    sealed unsafe class ComObject : Native
    {
        internal ComObject(void* p) : base(p) { }
    }

    // ------------------------------------------------------------------------------------------------ brushes, shapes and lines
    unsafe class Brush : Resource, IDeviceBrush, ISolidColorBrush, ILinearGradientBrush, IRadialGradientBrush, IBitmapBrush, IImageBrush
    {
        readonly Native _keeps;
        internal Brush(void* p, Native keeps = null) : base(p) { _keeps = keeps; keeps?.Hold(); }
        protected override void Free() { base.Free(); _keeps?.Let(); }
        void Set(int slot, float v) => ((delegate* unmanaged[Stdcall]<void*, float, void>)Raw.F(P, slot))(P, v);
        float Get(int slot) => ((delegate* unmanaged[Stdcall]<void*, float>)Raw.F(P, slot))(P);
        void SetPoint(int slot, Point2Float v) => ((delegate* unmanaged[Stdcall]<void*, Point2Float, void>)Raw.F(P, slot))(P, v);
        Point2Float GetPoint(int slot) => ((delegate* unmanaged[MemberFunction]<void*, Point2Float>)Raw.F(P, slot))(P);
        public float Opacity { get => Get(D2D1Brush.GetOpacity); set => Set(D2D1Brush.SetOpacity, value); }
        public Matrix3x2Float Transform
        {
            get { Matrix3x2Float m; ((delegate* unmanaged[Stdcall]<void*, Matrix3x2Float*, void>)Raw.F(P, D2D1Brush.GetTransform))(P, &m); return m; }
            set => ((delegate* unmanaged[Stdcall]<void*, Matrix3x2Float*, void>)Raw.F(P, D2D1Brush.SetTransform))(P, &value);
        }
        ColorRgba128Float ISolidColorBrush.Color
        {
            get => ((delegate* unmanaged[MemberFunction]<void*, ColorRgba128Float>)Raw.F(P, D2D1SolidColorBrush.GetColor))(P);
            set => ((delegate* unmanaged[Stdcall]<void*, ColorRgba128Float*, void>)Raw.F(P, D2D1SolidColorBrush.SetColor))(P, &value);
        }
        Point2Float ILinearGradientBrush.StartPoint { get => GetPoint(D2D1LinearGradientBrush.GetStartPoint); set => SetPoint(D2D1LinearGradientBrush.SetStartPoint, value); }
        Point2Float ILinearGradientBrush.EndPoint { get => GetPoint(D2D1LinearGradientBrush.GetEndPoint); set => SetPoint(D2D1LinearGradientBrush.SetEndPoint, value); }
        Point2Float IRadialGradientBrush.Center { get => GetPoint(D2D1RadialGradientBrush.GetCenter); set => SetPoint(D2D1RadialGradientBrush.SetCenter, value); }
        Point2Float IRadialGradientBrush.GradientOriginOffset { get => GetPoint(D2D1RadialGradientBrush.GetGradientOriginOffset); set => SetPoint(D2D1RadialGradientBrush.SetGradientOriginOffset, value); }
        float IRadialGradientBrush.RadiusX { get => Get(D2D1RadialGradientBrush.GetRadiusX); set => Set(D2D1RadialGradientBrush.SetRadiusX, value); }
        float IRadialGradientBrush.RadiusY { get => Get(D2D1RadialGradientBrush.GetRadiusY); set => Set(D2D1RadialGradientBrush.SetRadiusY, value); }
    }

    sealed unsafe class Plain : Resource, IGradientStopCollection, IStrokeStyle, IDeviceLayer, IDrawingStateBlock { internal Plain(void* p) : base(p) { } }

    unsafe class Geometry : Resource, IPathGeometry, IRectangleGeometry, IRoundedRectangleGeometry, IEllipseGeometry, IGeometryGroup, ITransformedGeometry
    {
        internal Geometry(void* p) : base(p) { }
        const float Fine = 0.25f;
        public int FigureCount { get { int n; Raw.Check(((delegate* unmanaged[Stdcall]<void*, int*, int>)Raw.F(P, D2D1PathGeometry.GetFigureCount))(P, &n)); return n; } }
        public int SegmentCount { get { int n; Raw.Check(((delegate* unmanaged[Stdcall]<void*, int*, int>)Raw.F(P, D2D1PathGeometry.GetSegmentCount))(P, &n)); return n; } }
        public IGeometrySink Open() { void* s; Raw.Check(((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(P, D2D1PathGeometry.Open))(P, &s)); return new Sink(s); }
        public void Stream(IGeometrySink to) => Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, int>)Raw.F(P, D2D1PathGeometry.Stream))(P, Of(to)));
        public RectFloat GetBounds(in Matrix3x2Float? world = null)
        {
            var m = world ?? default; EdgesF r;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Matrix3x2Float*, EdgesF*, int>)Raw.F(P, D2D1Geometry.GetBounds))(P, world == null ? null : &m, &r));
            return r.Left > r.Right ? default : r.Rect;
        }
        public RectFloat GetWidenedBounds(float width, IStrokeStyle style = null, in Matrix3x2Float? world = null, float? fine = null)
        {
            var m = world ?? default; EdgesF r;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, float, void*, Matrix3x2Float*, float, EdgesF*, int>)Raw.F(P, D2D1Geometry.GetWidenedBounds))(P, width, Of(style), world == null ? null : &m, fine ?? Fine, &r));
            return r.Left > r.Right ? default : r.Rect;
        }
        public bool FillContainsPoint(Point2Float point, in Matrix3x2Float? world = null, float? fine = null)
        {
            var m = world ?? default; int r;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Point2Float, Matrix3x2Float*, float, int*, int>)Raw.F(P, D2D1Geometry.FillContainsPoint))(P, point, world == null ? null : &m, fine ?? Fine, &r));
            return r != 0;
        }
        public bool StrokeContainsPoint(Point2Float point, float width, IStrokeStyle style = null, in Matrix3x2Float? world = null, float? fine = null)
        {
            var m = world ?? default; int r;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Point2Float, float, void*, Matrix3x2Float*, float, int*, int>)Raw.F(P, D2D1Geometry.StrokeContainsPoint))(P, point, width, Of(style), world == null ? null : &m, fine ?? Fine, &r));
            return r != 0;
        }
        public GeometryRelation CompareWithGeometry(IGeometry other, in Matrix3x2Float? its = null, float? fine = null)
        {
            var m = its ?? default; int r;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, Matrix3x2Float*, float, int*, int>)Raw.F(P, D2D1Geometry.CompareWithGeometry))(P, Of(other), its == null ? null : &m, fine ?? Fine, &r));
            return (GeometryRelation)r;
        }
        float One(int slot, in Matrix3x2Float? world, float? fine)
        {
            var m = world ?? default; float r;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Matrix3x2Float*, float, float*, int>)Raw.F(P, slot))(P, world == null ? null : &m, fine ?? Fine, &r));
            return r;
        }
        public float ComputeArea(in Matrix3x2Float? world = null, float? fine = null) => One(D2D1Geometry.ComputeArea, world, fine);
        public float ComputeLength(in Matrix3x2Float? world = null, float? fine = null) => One(D2D1Geometry.ComputeLength, world, fine);
        public Point2Float ComputePointAtLength(float length, in Matrix3x2Float? world, float? fine, out Vector2Float along)
        {
            var m = world ?? default; Point2Float at; Vector2Float to;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, float, Matrix3x2Float*, float, Point2Float*, Vector2Float*, int>)Raw.F(P, D2D1Geometry.ComputePointAtLength))(P, length, world == null ? null : &m, fine ?? Fine, &at, &to));
            along = to;
            return at;
        }
        public void CombineWithGeometry(ISimplifiedGeometrySink to, IGeometry other, GeometryCombineMode mode, in Matrix3x2Float? its = null, float? fine = null)
        {
            var m = its ?? default;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, int, Matrix3x2Float*, float, void*, int>)Raw.F(P, D2D1Geometry.CombineWithGeometry))(P, Of(other), (int)mode, its == null ? null : &m, fine ?? Fine, Of(to)));
        }
        public void Outline(ISimplifiedGeometrySink to, in Matrix3x2Float? world = null, float? fine = null)
        {
            var m = world ?? default;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Matrix3x2Float*, float, void*, int>)Raw.F(P, D2D1Geometry.Outline))(P, world == null ? null : &m, fine ?? Fine, Of(to)));
        }
        public void Simplify(ISimplifiedGeometrySink to, GeometrySimplificationOption option = GeometrySimplificationOption.Lines, in Matrix3x2Float? world = null, float? fine = null)
        {
            var m = world ?? default;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, Matrix3x2Float*, float, void*, int>)Raw.F(P, D2D1Geometry.Simplify))(P, (int)option, world == null ? null : &m, fine ?? Fine, Of(to)));
        }
        public void Widen(ISimplifiedGeometrySink to, float width, IStrokeStyle style = null, in Matrix3x2Float? world = null, float? fine = null)
        {
            var m = world ?? default;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, float, void*, Matrix3x2Float*, float, void*, int>)Raw.F(P, D2D1Geometry.Widen))(P, width, Of(style), world == null ? null : &m, fine ?? Fine, Of(to)));
        }
    }

    sealed unsafe class Sink : Native, IGeometrySink
    {
        internal Sink(void* p) : base(p) { }
        public void SetFillMode(FillMode mode) => ((delegate* unmanaged[Stdcall]<void*, int, void>)Raw.F(P, D2D1SimplifiedGeometrySink.SetFillMode))(P, (int)mode);
        public void SetSegmentOptions(PathSegmentOptions options) => ((delegate* unmanaged[Stdcall]<void*, int, void>)Raw.F(P, D2D1SimplifiedGeometrySink.SetSegmentFlags))(P, (int)options);
        public void BeginFigure(Point2Float at, FigureBegin how) => ((delegate* unmanaged[Stdcall]<void*, Point2Float, int, void>)Raw.F(P, D2D1SimplifiedGeometrySink.BeginFigure))(P, at, (int)how);
        public void AddLines(ReadOnlySpan<Point2Float> points) { fixed (Point2Float* p = points) ((delegate* unmanaged[Stdcall]<void*, Point2Float*, int, void>)Raw.F(P, D2D1SimplifiedGeometrySink.AddLines))(P, p, points.Length); }
        public void AddBeziers(ReadOnlySpan<BezierSegment> all) { fixed (BezierSegment* p = all) ((delegate* unmanaged[Stdcall]<void*, BezierSegment*, int, void>)Raw.F(P, D2D1SimplifiedGeometrySink.AddBeziers))(P, p, all.Length); }
        public void EndFigure(FigureEnd how) => ((delegate* unmanaged[Stdcall]<void*, int, void>)Raw.F(P, D2D1SimplifiedGeometrySink.EndFigure))(P, (int)how);
        public void Close() => Raw.Check(((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1SimplifiedGeometrySink.Close))(P));
        public void AddLine(Point2Float to) => ((delegate* unmanaged[Stdcall]<void*, Point2Float, void>)Raw.F(P, D2D1GeometrySink.AddLine))(P, to);
        public void AddBezier(in BezierSegment bezier) { var b = bezier; ((delegate* unmanaged[Stdcall]<void*, BezierSegment*, void>)Raw.F(P, D2D1GeometrySink.AddBezier))(P, &b); }
        public void AddQuadraticBezier(QuadraticBezierSegment b) => ((delegate* unmanaged[Stdcall]<void*, QuadraticBezierSegment*, void>)Raw.F(P, D2D1GeometrySink.AddQuadraticBezier))(P, &b);
        public void AddQuadraticBeziers(ReadOnlySpan<QuadraticBezierSegment> all) { fixed (QuadraticBezierSegment* p = all) ((delegate* unmanaged[Stdcall]<void*, QuadraticBezierSegment*, int, void>)Raw.F(P, D2D1GeometrySink.AddQuadraticBeziers))(P, p, all.Length); }
        public void AddArc(in ArcSegment arc) { var a = arc; ((delegate* unmanaged[Stdcall]<void*, ArcSegment*, void>)Raw.F(P, D2D1GeometrySink.AddArc))(P, &a); }
    }

    // ------------------------------------------------------------------------------------------------ the factory
    sealed unsafe class Factory : Native, IDirect2DFactory
    {
        internal Factory(void* p) : base(p) { }
        delegate int Making(void** made);
        static void* Made(Making how) { void* p; Raw.Check(how(&p)); return p; }

        public IPathGeometry CreatePathGeometry() => new Geometry(Made(m => ((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(P, D2D1Factory1.CreatePathGeometry))(P, m)));
        public IRectangleGeometry CreateRectangleGeometry(RectFloat r) { var e = new EdgesF(r); var p = &e; return new Geometry(Made(m => ((delegate* unmanaged[Stdcall]<void*, EdgesF*, void**, int>)Raw.F(P, D2D1Factory.CreateRectangleGeometry))(P, p, m))); }
        public IRoundedRectangleGeometry CreateRoundedRectangleGeometry(in RoundedRect r) { var e = new Rounded(r); var p = &e; return new Geometry(Made(m => ((delegate* unmanaged[Stdcall]<void*, Rounded*, void**, int>)Raw.F(P, D2D1Factory.CreateRoundedRectangleGeometry))(P, p, m))); }
        public IEllipseGeometry CreateEllipseGeometry(Ellipse r) { var e = new Round(r); var p = &e; return new Geometry(Made(m => ((delegate* unmanaged[Stdcall]<void*, Round*, void**, int>)Raw.F(P, D2D1Factory.CreateEllipseGeometry))(P, p, m))); }
        public IGeometryGroup CreateGeometryGroup(FillMode mode, ReadOnlySpan<IGeometry> of)
        {
            var all = new IntPtr[of.Length]; int n = of.Length;
            for (int i = 0; i < n; i++) all[i] = (IntPtr)Of(of[i]);
            fixed (IntPtr* a = all) { var p = a; return new Geometry(Made(m => ((delegate* unmanaged[Stdcall]<void*, int, IntPtr*, int, void**, int>)Raw.F(P, D2D1Factory.CreateGeometryGroup))(P, (int)mode, p, n, m))); }
        }
        public ITransformedGeometry CreateTransformedGeometry(IGeometry source, in Matrix3x2Float transform) { var t = transform; var p = &t; return new Geometry(Made(m => ((delegate* unmanaged[Stdcall]<void*, void*, Matrix3x2Float*, void**, int>)Raw.F(P, D2D1Factory.CreateTransformedGeometry))(P, Of(source), p, m))); }
        public IStrokeStyle CreateStrokeStyle(in StrokeStyleProperties props, ReadOnlySpan<float> dashes)
        {
            var s = new Stroke { Start = (int)props.StartCap, End = (int)props.EndCap, Dash = (int)props.DashCap, Join = (int)props.LineJoin, Miter = props.MiterLimit, Style = (int)props.DashStyle, Offset = props.DashOffset, Transform = (int)props.TransformType };
            var p = &s; int n = dashes.Length;
            fixed (float* d = dashes) { var of = d; return new Plain(Made(m => ((delegate* unmanaged[Stdcall]<void*, Stroke*, float*, int, void**, int>)Raw.F(P, D2D1Factory1.CreateStrokeStyle))(P, p, of, n, m))); }
        }
        struct Stroke { public int Start, End, Dash, Join; public float Miter; public int Style; public float Offset; public int Transform; }
        public IDrawingStateBlock CreateDrawingStateBlock(in DrawingStateDescription? description = null, DirectWrite.ITextRenderingParameters text = null) => new Plain(Made(m => ((delegate* unmanaged[Stdcall]<void*, void*, void*, void**, int>)Raw.F(P, D2D1Factory1.CreateDrawingStateBlock))(P, null, Of(text), m)));
        public IDeviceContext CreateBitmapDeviceContext(IBitmap target, in DeviceContextProperties properties) => Context.On(target);

        // A shader, described as Direct2D wants it (GpuEffects.cs takes ComputeSharp's packet apart).
        internal void Register(Guid id, string xml, void* bindings, int count, IntPtr make)
        {
            fixed (char* x = xml) Raw.Check(((delegate* unmanaged[Stdcall]<void*, Guid*, char*, void*, int, IntPtr, int>)Raw.F(P, D2D1Factory1.RegisterEffectFromString))(P, &id, x, bindings, count, make));
        }
    }
    struct Rounded { public EdgesF R; public float X, Y; public Rounded(in RoundedRect r) { R = new(r.Rect); X = r.RadiusX; Y = r.RadiusY; } }
    struct Round { public Point2Float At; public float X, Y; public Round(Ellipse e) { At = e.Center; X = e.RadiusX; Y = e.RadiusY; } }

    // ------------------------------------------------------------------------------------------------ where things are drawn
    // (what both kinds have: that of Windows below, and the one in GpuOwn.cs)
    abstract unsafe class Context : Resource, ICompatibleDeviceContext
    {
        protected Context(void* p) : base(p) { }
        protected Node Goal;
        protected Action Ended;
        // (in which numbers colours are here: as light, or as they are in a picture)
        internal bool Linear { get; private set; }
        internal ColorContext Working { get; private set; }
        internal void Use(bool linear) { Linear = linear; Working?.Let(); Working = (ColorContext)CreateColorContext(linear ? DeviceColorSpace.ScRgb : DeviceColorSpace.Srgb); }
        protected int Open;
        internal bool Drawing => Open > 0;
        protected override void Free() { Goal?.Let(); Goal = null; Working?.Let(); Working = null; base.Free(); }

        public abstract Matrix3x2Float Transform { get; set; }
        public abstract SizeInt32 PixelSize { get; }
        public abstract DevicePixelFormat PixelFormat { get; }
        public abstract void SetTarget(IDeviceImage target);
        public abstract void BeginDraw();
        public abstract void EndDraw();
        public abstract ICommandList CreateCommandList();
        public abstract IDeviceEffect CreateEffect(in DeviceEffectID id);
        public abstract IDeviceBitmap CreateBitmap(SizeInt32 size, void* data, int stride, in BitmapProperties from);
        public abstract void DrawImage(IDeviceImage image, Point2Float? to = null, in RectFloat? part = null, InterpolationMode how = InterpolationMode.Linear, CompositeMode mode = CompositeMode.SourceOver);
        public abstract bool IsBufferPrecisionSupported(BufferPrecision precision);
        protected abstract ColorContext Colors(DeviceColorSpace space, ReadOnlySpan<byte> bytes, Profile profile);
        internal abstract RectFloat Bounds(Node image, long pass);

        // A picture in memory that is drawn on: on the card, and copied back at the end.
        internal static Context On(IBitmap bitmap)
        {
            var made = Gpu.It.Create();
            bool eight = bitmap.PixelFormat == PixelFormats.Pbgra32 || bitmap.PixelFormat == PixelFormats.Bgra32 || bitmap.PixelFormat == PixelFormats.Bgr32;
            if (!eight && bitmap.PixelFormat != PixelFormats.Prgba128Float && bitmap.PixelFormat != PixelFormats.Rgba128Float) throw Lack.Of("drawing on " + bitmap.PixelFormat);
            var format = new DevicePixelFormat(eight ? DxgiFormat.B8G8R8A8_UNorm : DxgiFormat.R32G32B32A32_Float, bitmap.PixelFormat == PixelFormats.Bgr32 ? AlphaMode.Ignore : AlphaMode.Premultiplied);
            var size = bitmap.Size;
            var target = (DeviceBitmap)made.Blank(size, format, BitmapOptions.Target);
            using (var l = bitmap.Lock(new RectInt32(0, 0, size.Width, size.Height), BitmapLockOptions.Read)) target.CopyFromMemory(null, l.Buffer, l.BufferStride);
            made.SetTarget((IDeviceImage)target);
            target.Let();
            made.Ended = () =>
            {
                using var l = bitmap.Lock(new RectInt32(0, 0, size.Width, size.Height), BitmapLockOptions.Write);
                made.Read(target, new(0, 0), size, l.Buffer, l.BufferStride, eight ? 4 : 16);
            };
            return made;
        }

        internal IDeviceBitmap Blank(SizeInt32 size, DevicePixelFormat format, BitmapOptions options) => CreateBitmap(size, null, 0, new BitmapProperties(format, 96, 96, options));

        // Pixels of a picture of the card.
        internal void Read(DeviceBitmap from, Point2Int32 at, SizeInt32 size, void* to, int stride, int pixel)
        {
            using var copy = (DeviceBitmap)Blank(size, from.PixelFormat, BitmapOptions.CpuRead | BitmapOptions.CannotDraw);
            copy.CopyFromBitmap(null, (IDeviceBitmap)from, new RectInt32(at, size));
            var m = copy.Map(MapOptions.Read);
            for (int y = 0; y < size.Height; y++) Buffer.MemoryCopy((byte*)m.Buffer + (long)y * m.Stride, (byte*)to + (long)y * stride, (long)size.Width * pixel, (long)size.Width * pixel);
            copy.Unmap();
        }

        public IDeviceBitmap CreateBitmap(IBitmapSource source, in BitmapProperties? properties = null)
        {
            var p = properties ?? default;
            var (format, alpha) = (p.PixelFormat.DxgiFormat, p.PixelFormat.AlphaMode);
            if (format == DxgiFormat.Unknown) (format, alpha) = Formats.Of(source.PixelFormat, alpha);
            p.PixelFormat = new(format, alpha is AlphaMode.Unknown or AlphaMode.Straight ? AlphaMode.Premultiplied : alpha);
            int pixel = source.PixelFormat.GetBitsPerPixel() / 8, width = source.Size.Width, height = source.Size.Height;
            var made = (DeviceBitmap)CreateBitmap(source.Size, null, 0, p);
            // (in parts: the whole picture may be larger than what one piece of memory can hold)
            int rows = Math.Max(1, Math.Min(height, (64 << 20) / Math.Max(1, width * pixel)));
            var memory = NativeMemory.Alloc((nuint)((long)rows * width * pixel));
            try
            {
                for (int y = 0; y < height; y += rows)
                {
                    int now = Math.Min(rows, height - y);
                    source.CopyPixels(memory, width * pixel, (uint)((long)now * width * pixel), new RectInt32(0, y, width, now));
                    made.CopyFromMemory(new RectInt32(0, y, width, now), memory, width * pixel);
                }
            }
            finally { NativeMemory.Free(memory); }
            return (IDeviceBitmap)made;
        }
        public ICompatibleDeviceContext CreateCompatibleDeviceContext(SizeFloat? size = null, SizeInt32? pixels = null, DevicePixelFormat? format = null, CompatibleDeviceContextOptions options = 0)
        {
            var made = Gpu.It.Create();
            var s = pixels ?? (size is { } f ? new SizeInt32((int)MathF.Ceiling(f.Width), (int)MathF.Ceiling(f.Height)) : PixelSize);
            using var target = made.Blank(s, format is { DxgiFormat: not DxgiFormat.Unknown } g ? g : PixelFormat, BitmapOptions.Target);
            made.SetTarget(target);
            return made;
        }
        // (that of a compatible context)
        IDeviceBitmap ICompatibleDeviceContext.Bitmap { get { Goal?.Hold(); return (IDeviceBitmap)Goal; } }

        public IDeviceColorContext CreateColorContext(DeviceColorSpace space) => Colors(space, default, null);
        public IDeviceColorContext CreateColorContext(ReadOnlySpan<byte> profile) => Colors(DeviceColorSpace.Custom, profile, null);
        public IDeviceColorContext CreateColorContext(IColorContext context) => context.Type == ColorContextType.Profile ? CreateColorContext(context.GetProfileBytes().Span) : context.ExifColorSpace == ExifColorSpace.AdobeRgb ? Colors(Profile.AdobeRgb) : CreateColorContext(DeviceColorSpace.Srgb);
        public abstract ILookupTable3D CreateLookupTable3D(BufferPrecision precision, int extentX, int extentY, int extentZ, ExtentPtr<byte> data, uint rowStride, uint planeStride);
        internal IDeviceColorContext Colors(Profile profile) => Colors(DeviceColorSpace.Custom, profile.Bytes, profile);
    }

    sealed unsafe partial class WindowsContext : Context, ICompatibleDeviceContext
    {
        internal WindowsContext(void* p) : base(p)
        {
            EffectBufferPrecision = BufferPrecision.Float32;
            UnitMode = UnitMode.Pixels;
            Use(false);
        }

        delegate int Making(void** made);
        static void* Made(Making how) { void* p; Raw.Check(how(&p)); return p; }

        // ---- what it is like
        public int MaximumBitmapSize => ((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, D2D1RenderTarget.GetMaximumBitmapSize))(P);
        public override SizeInt32 PixelSize => ((delegate* unmanaged[MemberFunction]<void*, SizeInt32>)Raw.F(P, D2D1RenderTarget.GetPixelSize))(P);
        public SizeFloat Size => ((delegate* unmanaged[MemberFunction]<void*, SizeFloat>)Raw.F(P, D2D1RenderTarget.GetSize))(P);
        public override DevicePixelFormat PixelFormat { get { var f = ((delegate* unmanaged[MemberFunction]<void*, Pair2>)Raw.F(P, D2D1RenderTarget.GetPixelFormat))(P); return new((DxgiFormat)f.A, (AlphaMode)f.B); } }
        public Vector2Float Dpi
        {
            get { float x, y; ((delegate* unmanaged[Stdcall]<void*, float*, float*, void>)Raw.F(P, D2D1RenderTarget.GetDpi))(P, &x, &y); return new(x, y); }
            set => ((delegate* unmanaged[Stdcall]<void*, float, float, void>)Raw.F(P, D2D1RenderTarget.SetDpi))(P, value.X, value.Y);
        }
        int Get(int slot) => ((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, slot))(P);
        void Set(int slot, int value) => ((delegate* unmanaged[Stdcall]<void*, int, void>)Raw.F(P, slot))(P, value);
        public AntialiasMode AntialiasMode { get => (AntialiasMode)Get(D2D1RenderTarget.GetAntialiasMode); set => Set(D2D1RenderTarget.SetAntialiasMode, (int)value); }
        public TextAntialiasMode TextAntialiasMode { get => (TextAntialiasMode)Get(D2D1RenderTarget.GetTextAntialiasMode); set => Set(D2D1RenderTarget.SetTextAntialiasMode, (int)value); }
        public PrimitiveBlend PrimitiveBlend { get => (PrimitiveBlend)Get(D2D1DeviceContext.GetPrimitiveBlend); set => Set(D2D1DeviceContext.SetPrimitiveBlend, (int)value); }
        public UnitMode UnitMode { get => (UnitMode)Get(D2D1DeviceContext.GetUnitMode); set => Set(D2D1DeviceContext.SetUnitMode, (int)value); }
        public override Matrix3x2Float Transform
        {
            get { Matrix3x2Float m; ((delegate* unmanaged[Stdcall]<void*, Matrix3x2Float*, void>)Raw.F(P, D2D1RenderTarget.GetTransform))(P, &m); return m; }
            set => ((delegate* unmanaged[Stdcall]<void*, Matrix3x2Float*, void>)Raw.F(P, D2D1RenderTarget.SetTransform))(P, &value);
        }
        struct Controls { public int Precision; public SizeInt32 Tile; }
        Controls Rules { get { Controls c; ((delegate* unmanaged[Stdcall]<void*, Controls*, void>)Raw.F(P, D2D1DeviceContext.GetRenderingControls))(P, &c); return c; } set => ((delegate* unmanaged[Stdcall]<void*, Controls*, void>)Raw.F(P, D2D1DeviceContext.SetRenderingControls))(P, &value); }
        public BufferPrecision EffectBufferPrecision { get => (BufferPrecision)Rules.Precision; set { var c = Rules; c.Precision = (int)value; Rules = c; } }
        public SizeInt32 EffectTileSize { get => Rules.Tile; set { var c = Rules; c.Tile = value; Rules = c; } }
        public bool IsDxgiFormatSupported(DxgiFormat format) => ((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(P, D2D1DeviceContext.IsDxgiFormatSupported))(P, (int)format) != 0;
        public override bool IsBufferPrecisionSupported(BufferPrecision precision) => ((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(P, D2D1DeviceContext.IsBufferPrecisionSupported))(P, (int)precision) != 0;
        public bool IsSupported(in DeviceContextProperties properties) => true;
        public DirectWrite.ITextRenderingParameters GetTextRenderingParameters() { void* p; ((delegate* unmanaged[Stdcall]<void*, void**, void>)Raw.F(P, D2D1RenderTarget.GetTextRenderingParams))(P, &p); return p == null ? null : new DirectWrite.TextParameters(p); }
        public void SetTextRenderingParameters(DirectWrite.ITextRenderingParameters parameters) => ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(P, D2D1RenderTarget.SetTextRenderingParams))(P, Of(parameters));
        public void SaveDrawingState(IDrawingStateBlock block) => ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(P, D2D1RenderTarget.SaveDrawingState))(P, Of(block));
        public void RestoreDrawingState(IDrawingStateBlock block) => ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(P, D2D1RenderTarget.RestoreDrawingState))(P, Of(block));

        public IDeviceImage GetTarget() { Goal?.Hold(); return (IDeviceImage)Goal; }
        public override void SetTarget(IDeviceImage target)
        {
            var node = Node.Of(target);
            node?.Hold();
            ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(P, D2D1DeviceContext.SetTarget))(P, node == null ? null : node.P);
            Goal?.Let();
            Goal = node;
        }
        public override void BeginDraw() { Open++; ((delegate* unmanaged[Stdcall]<void*, void>)Raw.F(P, D2D1RenderTarget.BeginDraw))(P); }
        public override void EndDraw()
        {
            Open--;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, ulong*, ulong*, int>)Raw.F(P, D2D1RenderTarget.EndDraw))(P, null, null));
            Ended?.Invoke();
        }
        public void Flush() => Raw.Check(((delegate* unmanaged[Stdcall]<void*, ulong*, ulong*, int>)Raw.F(P, D2D1RenderTarget.Flush))(P, null, null));

        // ---- making things
        struct Props { public int Format, Alpha; public float X, Y; public int Options; public void* Colors; }
        public override IDeviceBitmap CreateBitmap(SizeInt32 size, void* data, int stride, in BitmapProperties from)
        {
            var q = new Props { Format = (int)from.PixelFormat.DxgiFormat, Alpha = (int)from.PixelFormat.AlphaMode, X = from.Dpi.X == 0 ? 96 : from.Dpi.X, Y = from.Dpi.Y == 0 ? 96 : from.Dpi.Y, Options = (int)from.Options, Colors = Of(from.ColorContext) };
            void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, SizeInt32, void*, int, Props*, void**, int>)Raw.F(P, D2D1DeviceContext.CreateBitmap))(P, size, data, stride, &q, &made));
            return new WindowsBitmap(made);
        }
        public override ICommandList CreateCommandList() => new CommandList(Made(m => ((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(P, D2D1DeviceContext.CreateCommandList))(P, m)));
        public override IDeviceEffect CreateEffect(in DeviceEffectID id) { Guid g = id.Guid; void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, Guid*, void**, int>)Raw.F(P, D2D1DeviceContext.CreateEffect))(P, &g, &made)); return new WindowsEffect(made); }
        public IDeviceLayer CreateLayer(SizeFloat? size = null) { var s = size ?? default; void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, SizeFloat*, void**, int>)Raw.F(P, D2D1RenderTarget.CreateLayer))(P, size == null ? null : &s, &made)); return new Plain(made); }
        struct Usual { public float Opacity; public Matrix3x2Float Transform; public Usual(BrushProperties? p) { Opacity = p?.Opacity ?? 1; Transform = p?.Transform ?? Matrix3x2Float.Identity; } }
        public ISolidColorBrush CreateSolidColorBrush(ColorRgba128Float color, in BrushProperties? properties = null)
        {
            var b = new Usual(properties); void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, ColorRgba128Float*, Usual*, void**, int>)Raw.F(P, D2D1RenderTarget.CreateSolidColorBrush))(P, &color, &b, &made));
            return new Brush(made);
        }
        public IGradientStopCollection CreateGradientStopCollection(ReadOnlySpan<GradientStop> stops, GradientStopGamma gamma = GradientStopGamma.Srgb, ExtendMode mode = ExtendMode.Clamp)
        {
            void* made;
            fixed (GradientStop* s = stops) Raw.Check(((delegate* unmanaged[Stdcall]<void*, GradientStop*, int, int, int, void**, int>)Raw.F(P, D2D1RenderTarget.CreateGradientStopCollection))(P, s, stops.Length, (int)gamma, (int)mode, &made));
            return new Plain(made);
        }
        public IGradientStopCollection CreateGradientStopCollection(ReadOnlySpan<GradientStop> stops, DeviceColorSpace before, DeviceColorSpace after, BufferPrecision precision = BufferPrecision.Float32, ExtendMode mode = ExtendMode.Clamp, ColorInterpolationMode how = ColorInterpolationMode.Premultiplied)
        {
            void* made;
            fixed (GradientStop* s = stops) Raw.Check(((delegate* unmanaged[Stdcall]<void*, GradientStop*, int, int, int, int, int, int, void**, int>)Raw.F(P, D2D1DeviceContext.CreateGradientStopCollection))(P, s, stops.Length, (int)before, (int)after, (int)precision, (int)mode, (int)how, &made));
            return new Plain(made);
        }
        struct Ends { public Point2Float A, B; }
        public ILinearGradientBrush CreateLinearGradientBrush(in LinearGradientBrushProperties of, in BrushProperties? properties, IGradientStopCollection stops)
        {
            var l = new Ends { A = of.StartPoint, B = of.EndPoint }; var b = new Usual(properties); void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Ends*, Usual*, void*, void**, int>)Raw.F(P, D2D1RenderTarget.CreateLinearGradientBrush))(P, &l, &b, Of(stops), &made));
            return new Brush(made);
        }
        struct Radial { public Point2Float Center, Offset; public float X, Y; }
        public IRadialGradientBrush CreateRadialGradientBrush(in RadialGradientBrushProperties of, in BrushProperties? properties, IGradientStopCollection stops)
        {
            var l = new Radial { Center = of.Center, Offset = of.GradientOriginOffset, X = of.RadiusX, Y = of.RadiusY }; var b = new Usual(properties); void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Radial*, Usual*, void*, void**, int>)Raw.F(P, D2D1RenderTarget.CreateRadialGradientBrush))(P, &l, &b, Of(stops), &made));
            return new Brush(made);
        }
        struct Tiled { public int X, Y, How; }
        public IBitmapBrush CreateBitmapBrush(IDeviceBitmap bitmap, in BitmapBrushProperties? of = null, in BrushProperties? properties = null)
        {
            var t = new Tiled { X = (int)(of?.ExtendModeX ?? 0), Y = (int)(of?.ExtendModeY ?? 0), How = (int)(of?.InterpolationMode ?? InterpolationMode.Linear) }; var b = new Usual(properties); void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, Tiled*, Usual*, void**, int>)Raw.F(P, D2D1DeviceContext.CreateBitmapBrush))(P, Of(bitmap), &t, &b, &made));
            return new Brush(made);
        }
        struct Pictured { public EdgesF From; public int X, Y, How; }
        public IImageBrush CreateImageBrush(IDeviceImage image, in ImageBrushProperties of, in BrushProperties? properties = null)
        {
            var node = Node.Of(image);
            var t = new Pictured { From = new(of.SourceRectangle), X = (int)of.ExtendModeX, Y = (int)of.ExtendModeY, How = (int)of.InterpolationMode }; var b = new Usual(properties); void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, Pictured*, Usual*, void**, int>)Raw.F(P, D2D1DeviceContext.CreateImageBrush))(P, node.Ready(Node.NextPass()), &t, &b, &made));
            return new Brush(made, node);
        }
        // ---- colours
        protected override ColorContext Colors(DeviceColorSpace space, ReadOnlySpan<byte> bytes, Profile profile)
        {
            void* made;
            fixed (byte* b = bytes) Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, byte*, int, void**, int>)Raw.F(P, D2D1DeviceContext.CreateColorContext))(P, (int)space, b, bytes.Length, &made));
            return new ColorContext(made) { Profile = profile };
        }

        // ---- drawing
        public void Clear(in ColorRgba128Float? color = null) { var c = color ?? default; ((delegate* unmanaged[Stdcall]<void*, ColorRgba128Float*, void>)Raw.F(P, D2D1RenderTarget.Clear))(P, color == null ? null : &c); }
        public override void DrawImage(IDeviceImage image, Point2Float? to = null, in RectFloat? part = null, InterpolationMode how = InterpolationMode.Linear, CompositeMode mode = CompositeMode.SourceOver)
        {
            var at = to ?? default; var r = part is { } f ? new EdgesF(f) : default;
            ((delegate* unmanaged[Stdcall]<void*, void*, Point2Float*, EdgesF*, int, int, void>)Raw.F(P, D2D1DeviceContext.DrawImage))(P, Node.Of(image).Ready(Node.NextPass()), to == null ? null : &at, part == null ? null : &r, (int)how, (int)mode);
        }
        // (a later version of the same object, which can do more: it has to be let go of)
        void* Later(string name) { var id = new Guid(name); void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, Guid*, void**, int>)Raw.F(P, 0))(P, &id, &made)); return made; }
        sealed class CubeTable : Resource, ILookupTable3D { internal CubeTable(void* p) : base(p) { } }
        public override ILookupTable3D CreateLookupTable3D(BufferPrecision precision, int extentX, int extentY, int extentZ, ExtentPtr<byte> data, uint rowStride, uint planeStride)
        {
            void* two = Later("394ea6a3-0c34-4321-950b-6ca20f0be6c7"), made;      // (ID2D1DeviceContext2)
            var size = stackalloc[] { extentX, extentY, extentZ }; var steps = stackalloc[] { rowStride, planeStride };
            try { Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int*, byte*, uint, uint*, void**, int>)Raw.F(two, 99))(two, (int)precision, size, data.Ptr, (uint)data.Length, steps, &made)); }
            finally { ((delegate* unmanaged[Stdcall]<void*, uint>)Raw.F(two, 2))(two); }
            return new CubeTable(made);
        }
        public void BlendImage(IDeviceImage image, BlendMode mode, Point2Float? to = null, in RectFloat? part = null, InterpolationMode how = InterpolationMode.Linear)
        {
            void* six = Later("985f7e37-4ed0-4a19-98a3-15b0edfde306");      // (ID2D1DeviceContext6)
            var at = to ?? default; var r = part is { } f ? new EdgesF(f) : default;
            try { ((delegate* unmanaged[Stdcall]<void*, void*, int, Point2Float*, EdgesF*, int, void>)Raw.F(six, 119))(six, Node.Of(image).Ready(Node.NextPass()), (int)mode, to == null ? null : &at, part == null ? null : &r, (int)how); }
            finally { ((delegate* unmanaged[Stdcall]<void*, uint>)Raw.F(six, 2))(six); }
        }
        public void FillOpacityMask(IDeviceBitmap mask, IDeviceBrush brush, in RectFloat? to = null, in RectFloat? from = null)
        {
            var t = to is { } a ? new EdgesF(a) : default; var f = from is { } b ? new EdgesF(b) : default;
            // (Direct2D wants hard edges for this)
            var was = AntialiasMode; AntialiasMode = AntialiasMode.Aliased;
            ((delegate* unmanaged[Stdcall]<void*, void*, void*, EdgesF*, EdgesF*, void>)Raw.F(P, D2D1DeviceContext.FillOpacityMask))(P, Of(mask), Of(brush), to == null ? null : &t, from == null ? null : &f);
            AntialiasMode = was;
        }
        public void DrawBitmap(IDeviceBitmap bitmap, in RectFloat? to = null, float opacity = 1, InterpolationMode how = InterpolationMode.Linear, in RectFloat? from = null, in Matrix4x4Float? perspective = null)
        {
            var t = to is { } a ? new EdgesF(a) : default; var f = from is { } b ? new EdgesF(b) : default; var m = perspective ?? default;
            ((delegate* unmanaged[Stdcall]<void*, void*, EdgesF*, float, int, EdgesF*, Matrix4x4Float*, void>)Raw.F(P, D2D1DeviceContext.DrawBitmap))(P, Of(bitmap), to == null ? null : &t, opacity, (int)how, from == null ? null : &f, perspective == null ? null : &m);
        }
        public void DrawLine(Point2Float a, Point2Float b, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) => ((delegate* unmanaged[Stdcall]<void*, Point2Float, Point2Float, void*, float, void*, void>)Raw.F(P, D2D1RenderTarget.DrawLine))(P, a, b, Of(brush), width, Of(style));
        public void DrawRectangle(RectFloat r, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) { var e = new EdgesF(r); ((delegate* unmanaged[Stdcall]<void*, EdgesF*, void*, float, void*, void>)Raw.F(P, D2D1RenderTarget.DrawRectangle))(P, &e, Of(brush), width, Of(style)); }
        public void FillRectangle(RectFloat r, IDeviceBrush brush) { var e = new EdgesF(r); ((delegate* unmanaged[Stdcall]<void*, EdgesF*, void*, void>)Raw.F(P, D2D1RenderTarget.FillRectangle))(P, &e, Of(brush)); }
        public void DrawRoundedRectangle(in RoundedRect r, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) { var e = new Rounded(r); ((delegate* unmanaged[Stdcall]<void*, Rounded*, void*, float, void*, void>)Raw.F(P, D2D1RenderTarget.DrawRoundedRectangle))(P, &e, Of(brush), width, Of(style)); }
        public void FillRoundedRectangle(in RoundedRect r, IDeviceBrush brush) { var e = new Rounded(r); ((delegate* unmanaged[Stdcall]<void*, Rounded*, void*, void>)Raw.F(P, D2D1RenderTarget.FillRoundedRectangle))(P, &e, Of(brush)); }
        public void DrawEllipse(Ellipse r, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) { var e = new Round(r); ((delegate* unmanaged[Stdcall]<void*, Round*, void*, float, void*, void>)Raw.F(P, D2D1RenderTarget.DrawEllipse))(P, &e, Of(brush), width, Of(style)); }
        public void FillEllipse(Ellipse r, IDeviceBrush brush) { var e = new Round(r); ((delegate* unmanaged[Stdcall]<void*, Round*, void*, void>)Raw.F(P, D2D1RenderTarget.FillEllipse))(P, &e, Of(brush)); }
        public void DrawGeometry(IGeometry geometry, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) => ((delegate* unmanaged[Stdcall]<void*, void*, void*, float, void*, void>)Raw.F(P, D2D1RenderTarget.DrawGeometry))(P, Of(geometry), Of(brush), width, Of(style));
        public void FillGeometry(IGeometry geometry, IDeviceBrush brush, IDeviceBrush opacity = null) => ((delegate* unmanaged[Stdcall]<void*, void*, void*, void*, void>)Raw.F(P, D2D1RenderTarget.FillGeometry))(P, Of(geometry), Of(brush), Of(opacity));
        public void DrawTextLayout(Point2Float at, DirectWrite.ITextLayout layout, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont) => ((delegate* unmanaged[Stdcall]<void*, Point2Float, void*, void*, int, void>)Raw.F(P, D2D1RenderTarget.DrawTextLayout))(P, at, Of(layout), Of(brush), (int)options);
        public void DrawText(string text, DirectWrite.ITextFormat format, RectFloat room, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont, DirectWrite.TextMeasuringMode measuring = 0)
        {
            var e = new EdgesF(room);
            fixed (char* t = text) ((delegate* unmanaged[Stdcall]<void*, char*, int, void*, EdgesF*, void*, int, int, void>)Raw.F(P, D2D1RenderTarget.DrawText))(P, t, text.Length, Of(format), &e, Of(brush), (int)options, (int)measuring);
        }
        public void PushAxisAlignedClip(RectFloat r, AntialiasMode mode) { var e = new EdgesF(r); ((delegate* unmanaged[Stdcall]<void*, EdgesF*, int, void>)Raw.F(P, D2D1RenderTarget.PushAxisAlignedClip))(P, &e, (int)mode); }
        public void PopAxisAlignedClip() => ((delegate* unmanaged[Stdcall]<void*, void>)Raw.F(P, D2D1RenderTarget.PopAxisAlignedClip))(P);
        struct Sheet { public EdgesF Bounds; public void* Mask; public int Alias; public Matrix3x2Float Transform; public float Opacity; public void* Brush; public int Options; }
        public void PushLayer(in LayerParameters l, IDeviceLayer layer = null)
        {
            var s = new Sheet { Bounds = new(l.ContentBounds), Mask = Of(l.GeometricMask), Alias = (int)l.MaskAntialiasMode, Transform = l.MaskTransform, Opacity = l.Opacity, Brush = Of(l.OpacityBrush), Options = (int)l.LayerOptions };
            ((delegate* unmanaged[Stdcall]<void*, Sheet*, void*, void>)Raw.F(P, D2D1DeviceContext.PushLayer))(P, &s, Of(layer));
        }
        public void PopLayer() => ((delegate* unmanaged[Stdcall]<void*, void>)Raw.F(P, D2D1RenderTarget.PopLayer))(P);

        internal override RectFloat Bounds(Node image, long pass) { EdgesF r = default; Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, EdgesF*, int>)Raw.F(P, D2D1DeviceContext.GetImageLocalBounds))(P, image.Ready(pass), &r)); return r.Rect; }
        RectFloat Bounds(int slot, IDeviceImage image)
        {
            EdgesF r;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, EdgesF*, int>)Raw.F(P, slot))(P, Node.Of(image).Ready(Node.NextPass()), &r));
            return r.Rect;
        }
        public RectFloat GetImageLocalBounds(IDeviceImage image) => Bounds(D2D1DeviceContext.GetImageLocalBounds, image);
        public RectFloat GetImageWorldBounds(IDeviceImage image) => Bounds(D2D1DeviceContext.GetImageWorldBounds, image);
    }

    static class Formats
    {
        public static (DxgiFormat, AlphaMode) Of(PixelFormat f, AlphaMode wish)
        {
            if (f == PixelFormats.Bgra32) return (DxgiFormat.B8G8R8A8_UNorm, wish);
            if (f == PixelFormats.Pbgra32) return (DxgiFormat.B8G8R8A8_UNorm, AlphaMode.Premultiplied);
            if (f == PixelFormats.Bgr32) return (DxgiFormat.B8G8R8A8_UNorm, AlphaMode.Ignore);
            if (f == PixelFormats.Alpha8) return (DxgiFormat.A8_UNorm, AlphaMode.Premultiplied);
            if (f == PixelFormats.Rgba32 || f == PixelFormats.Prgba32) return (DxgiFormat.R8G8B8A8_UNorm, wish);
            if (f == PixelFormats.Rgba64 || f == PixelFormats.Prgba64) return (DxgiFormat.R16G16B16A16_UNorm, wish);
            if (f == PixelFormats.Rgba64Half || f == PixelFormats.Prgba64Half) return (DxgiFormat.R16G16B16A16_Float, wish);
            if (f == PixelFormats.Rgba128Float || f == PixelFormats.Prgba128Float) return (DxgiFormat.R32G32B32A32_Float, wish);
            throw Lack.Of("a picture of the kind " + f);
        }
    }

    // Colours that Windows has no name for, as the small profile that says what they are.
    sealed class Profile
    {
        public readonly byte[] Bytes;
        readonly double[] _points;
        readonly string _name;
        readonly double _gamma;
        // (the places of red, green and blue, and of the white, in the chart of colours; then the exponent, 0 = that of sRGB)
        Profile(string name, double gamma, params double[] points) { _name = name; _gamma = gamma; _points = points; Bytes = Make(); }
        public static readonly Profile AdobeRgb = new("Adobe RGB compatible", 563 / 256.0, 0.64, 0.33, 0.21, 0.71, 0.15, 0.06, 0.3127, 0.329);
        public static readonly Profile DisplayP3 = new("Display P3", 0, 0.68, 0.32, 0.265, 0.69, 0.15, 0.06, 0.3127, 0.329);
        public static readonly Profile ProPhotoRgb = new("ProPhoto RGB compatible", 1.8, 0.7347, 0.2653, 0.1596, 0.8404, 0.0366, 0.0001, 0.3457, 0.3585);
        public Profile Straight() => new(_name + " (linear)", 1, _points);

        byte[] Make()
        {
            // the three colours so that together they are the white, seen in the light that profiles are written in (D50)
            double[] X(int i) => new[] { _points[i] / _points[i + 1], 1, (1 - _points[i] - _points[i + 1]) / _points[i + 1] };
            double[] r = X(0), g = X(2), b = X(4), w = X(6);
            var m = new System.Numerics.Matrix4x4((float)r[0], (float)g[0], (float)b[0], 0, (float)r[1], (float)g[1], (float)b[1], 0, (float)r[2], (float)g[2], (float)b[2], 0, 0, 0, 0, 1);
            double[] Solve(double[] to)
            {
                double D(double[] a, double[] c, double[] d) => a[0] * (c[1] * d[2] - c[2] * d[1]) - c[0] * (a[1] * d[2] - a[2] * d[1]) + d[0] * (a[1] * c[2] - a[2] * c[1]);
                double all = D(r, g, b);
                return new[] { D(to, g, b) / all, D(r, to, b) / all, D(r, g, to) / all };
            }
            var s = Solve(w);
            double[] D50 = { 0.9642, 1, 0.8249 };
            double[][] bradford = { new[] { 0.8951, 0.2664, -0.1614 }, new[] { -0.7502, 1.7135, 0.0367 }, new[] { 0.0389, -0.0685, 1.0296 } };
            double[][] back = { new[] { 0.9869929, -0.1470543, 0.1599627 }, new[] { 0.4323053, 0.5183603, 0.0492912 }, new[] { -0.0085287, 0.0400428, 0.9684867 } };
            double[] T(double[][] k, double[] v) => k.Select(row => row[0] * v[0] + row[1] * v[1] + row[2] * v[2]).ToArray();
            double[] from = T(bradford, w), into = T(bradford, D50);
            double[] Seen(double[] c, double by) { var t = T(bradford, c.Select(v => v * by).ToArray()); return T(back, t.Select((v, i) => v * into[i] / from[i]).ToArray()); }

            var tags = new List<(string, byte[])>();
            byte[] Be(int v) => new[] { (byte)(v >> 24), (byte)(v >> 16), (byte)(v >> 8), (byte)v };
            byte[] Text(string t) => System.Text.Encoding.ASCII.GetBytes(t);
            byte[] Fix(double v) => Be((int)Math.Round(v * 65536));
            byte[] Xyz(double[] v) => Text("XYZ ").Concat(new byte[4]).Concat(v.SelectMany(Fix)).ToArray();
            byte[] Curve()
            {
                if (_gamma == 1) return Text("curv").Concat(new byte[8]).ToArray();
                if (_gamma != 0) return Text("curv").Concat(new byte[4]).Concat(Be(1)).Concat(new[] { (byte)(int)_gamma, (byte)Math.Round((_gamma - (int)_gamma) * 256) }).ToArray();
                var all = Enumerable.Range(0, 1024).SelectMany(i => { double v = i / 1023.0; v = v <= 0.04045 ? v / 12.92 : Math.Pow((v + 0.055) / 1.055, 2.4); int n = (int)Math.Round(v * 65535); return new[] { (byte)(n >> 8), (byte)n }; });
                return Text("curv").Concat(new byte[4]).Concat(Be(1024)).Concat(all).ToArray();
            }
            var label = Text(_name + "\0");
            tags.Add(("desc", Text("desc").Concat(new byte[4]).Concat(Be(label.Length)).Concat(label).Concat(new byte[78]).ToArray()));
            tags.Add(("cprt", Text("text").Concat(new byte[4]).Concat(Text("No copyright\0")).ToArray()));
            tags.Add(("wtpt", Xyz(D50)));
            tags.Add(("rXYZ", Xyz(Seen(r, s[0])))); tags.Add(("gXYZ", Xyz(Seen(g, s[1])))); tags.Add(("bXYZ", Xyz(Seen(b, s[2]))));
            foreach (var c in new[] { "rTRC", "gTRC", "bTRC" }) tags.Add((c, Curve()));
            var body = new List<byte>(); var table = new List<byte>(Be(tags.Count)); int at = 128 + 4 + 12 * tags.Count;
            foreach (var (name, data) in tags)
            {
                table.AddRange(Text(name)); table.AddRange(Be(at + body.Count)); table.AddRange(Be(data.Length));
                body.AddRange(data); while (body.Count % 4 != 0) body.Add(0);
            }
            var head = new byte[128];
            Be(at + body.Count).CopyTo(head, 0); Be(0x02400000).CopyTo(head, 8); Text("mntrRGB XYZ ").CopyTo(head, 12);
            Be(0x07E70001).CopyTo(head, 24); Be(0x00010000).CopyTo(head, 28); Text("acsp").CopyTo(head, 36);
            D50.SelectMany(Fix).ToArray().CopyTo(head, 68);
            return head.Concat(table).Concat(body).ToArray();
        }
    }
}
