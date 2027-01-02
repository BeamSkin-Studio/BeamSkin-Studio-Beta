// Shaders of plugins without Windows' own Direct2D (see GpuOwn.cs). A plugin hands Direct2D an object that says which program it is, which numbers it
// needs and how its pictures lie to each other, in the way that Microsoft's documents describe for "custom effects"; ComputeSharp makes these
// objects. Here are the other ends of that talk, which are normally in Direct2D.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Threading;
using System.Xml.Linq;
using PaintDotNet.ComponentModel;
using PaintDotNet.Dxgi;

namespace PaintDotNet.Direct2D1
{
    // One of our objects as others see it from outside of .NET: a table of functions, and a count of those who hold it.
    abstract unsafe class Face
    {
        struct Body { public void** Table; public IntPtr Me; public int Count; }
        internal void* Pointer;
        protected Face(void** table) { var b = (Body*)NativeMemory.Alloc((nuint)sizeof(Body)); *b = new() { Table = table, Me = GCHandle.ToIntPtr(GCHandle.Alloc(this)), Count = 1 }; Pointer = b; }
        protected virtual void Gone() { }
        internal static T Of<T>(void* p) where T : Face => (T)GCHandle.FromIntPtr(((Body*)p)->Me).Target;
        internal void Let() { if (Pointer != null) Drop(Pointer); }
        static uint Drop(void* p)
        {
            var b = (Body*)p;
            int left = Interlocked.Decrement(ref b->Count);
            if (left == 0) { var h = GCHandle.FromIntPtr(b->Me); var me = (Face)h.Target; h.Free(); me.Pointer = null; NativeMemory.Free(b); me.Gone(); }
            return (uint)Math.Max(left, 0);
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Ask(void* me, Guid* id, void** to) { Interlocked.Increment(ref ((Body*)me)->Count); *to = me; return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static uint More(void* me) => (uint)Interlocked.Increment(ref ((Body*)me)->Count);
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static uint Less(void* me) => Drop(me);
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int No(void* me) => unchecked((int)0x80004001);
        // (what is not filled in says that it is not there)
        protected static void** Table(int count)
        {
            var t = (void**)NativeMemory.Alloc((nuint)(count * sizeof(void*)));
            for (int i = 3; i < count; i++) t[i] = (delegate* unmanaged[Stdcall]<void*, int>)&No;
            t[0] = (delegate* unmanaged[Stdcall]<void*, Guid*, void**, int>)&Ask; t[1] = (delegate* unmanaged[Stdcall]<void*, uint>)&More; t[2] = (delegate* unmanaged[Stdcall]<void*, uint>)&Less;
            return t;
        }
        protected static int Say(Exception e) { Console.Error.WriteLine("shader: " + e); return e.HResult < 0 ? e.HResult : unchecked((int)0x80004005); }
    }

    static unsafe class Told
    {
        internal sealed class Entry { internal Guid Id; internal int Inputs; internal (string Name, DeviceEffectPropertyType Type, IntPtr Set, IntPtr Get)[] Settings; internal IntPtr Make; }
        internal static readonly Dictionary<Guid, Entry> All = new();
        // (programs that were loaded, by their number)
        internal static readonly Dictionary<Guid, byte[]> Programs = new();

        internal static void Register(Guid id, string xml, (string Name, IntPtr Set, IntPtr Get)[] bindings, IntPtr make)
        {
            var root = XDocument.Parse(xml).Root;
            var settings = root.Elements("Property").Select(p => ((string)p.Attribute("name"), Kind((string)p.Attribute("type"))))
                .Select(p => (p.Item1, p.Item2, Of: bindings.FirstOrDefault(b => b.Name == p.Item1))).Where(p => p.Of.Name != null).Select(p => (p.Item1, p.Item2, p.Of.Set, p.Of.Get)).ToArray();
            lock (All) All[id] = new() { Id = id, Inputs = root.Element("Inputs")?.Elements("Input").Count() ?? 0, Settings = settings, Make = make };
        }
        static DeviceEffectPropertyType Kind(string name) => name switch
        {
            "string" => DeviceEffectPropertyType.String, "bool" => DeviceEffectPropertyType.Boolean, "uint32" => DeviceEffectPropertyType.UInt32, "int32" => DeviceEffectPropertyType.Int32, "float" => DeviceEffectPropertyType.Float,
            "vector2" => DeviceEffectPropertyType.Vector2Float, "vector3" => DeviceEffectPropertyType.Vector3Float, "vector4" => DeviceEffectPropertyType.Vector4Float, "blob" => DeviceEffectPropertyType.Blob, "iunknown" => DeviceEffectPropertyType.IObjectRef,
            "enum" => DeviceEffectPropertyType.Enum, "clsid" => DeviceEffectPropertyType.ClassID, "matrix3x2" => DeviceEffectPropertyType.Matrix3x2Float, "matrix4x3" => DeviceEffectPropertyType.Matrix4x3Float,
            "matrix4x4" => DeviceEffectPropertyType.Matrix4x4Float, "matrix5x4" => DeviceEffectPropertyType.Matrix5x4Float, "colorcontext" => DeviceEffectPropertyType.ColorContext, _ => DeviceEffectPropertyType.Unknown,
        };
        internal static ToldEffect Of(Guid id) { Entry it; lock (All) if (!All.TryGetValue(id, out it)) return null; return new(it); }
    }

    sealed unsafe class ToldEffect : EffectNode, IDeviceEffect
    {
        static readonly Guid _impl = new("a248fd3f-3e6c-4e63-9f03-7f68ecc91db9");
        readonly Told.Entry _it;
        internal void* Impl, Draws;
        void* _object;
        internal readonly Info Info = new();
        readonly Around _around = new();
        ToldStep _step;
        internal ToldEffect(Told.Entry it)
        {
            _it = it;
            base.InputCount = it.Inputs;
            void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void**, int>)it.Make)(&made));
            _object = made;
            Impl = Raw.As(made, _impl);
            if (Impl == null) throw new Direct2D1Exception("A shader is not in the form that is known here", unchecked((int)0x80004002));
            var graph = new Plot(it.Inputs);
            try { Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, void*, int>)Raw.F(Impl, 3))(Impl, _around.Pointer, graph.Pointer)); Draws = graph.Node; }
            finally { graph.Let(); }
            if (Draws == null) throw Lack.Of("an effect that is made of several shaders itself");
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, int>)Raw.F(Draws, 7))(Draws, Info.Pointer));
        }
        protected override void Free()
        {
            base.Free();
            _step?.Let(); _step = null;
            var (d, i, o) = ((IntPtr)Draws, (IntPtr)Impl, (IntPtr)_object); Draws = Impl = _object = null;
            Raw.Release((void*)d); Raw.Release((void*)i); Raw.Release((void*)o);
            Info?.Let(); _around?.Let();
        }
        public override int InputCount { get => base.InputCount; set { if (value != _it.Inputs) throw new ArgumentException($"This shader has {_it.Inputs} inputs"); } }
        protected override Node Build() { var made = new ToldStep(this, Enumerable.Range(0, InputCount).Select(Input).ToArray()); _step?.Let(); return _step = made; }

        public override int PropertyCount => _it.Settings.Length;
        public override bool TryGetPropertyName(int index, out string name) { name = index >= 0 && index < _it.Settings.Length ? _it.Settings[index].Name : null; return name != null; }
        public override bool TryGetPropertyIndex(string name, out int index) { index = Array.FindIndex(_it.Settings, s => s.Name == name); return index >= 0; }
        public override bool TryGetPropertyType(int index, out DeviceEffectPropertyType type) { type = index >= 0 && index < _it.Settings.Length ? _it.Settings[index].Type : 0; return type != 0; }
        public override bool TryGetValueSize(int index, out int size)
        {
            size = 0;
            if (index < 0 || index >= _it.Settings.Length) return false;
            uint real = 0;
            ((delegate* unmanaged[Stdcall]<void*, byte*, uint, uint*, int>)_it.Settings[index].Get)(_object, null, 0, &real);
            size = (int)real;
            return true;
        }
        void There(int index) { if (index < 0 || index >= _it.Settings.Length) throw new ArgumentException("No property " + index); }
        public override void GetValue(int index, DeviceEffectPropertyType type, Span<byte> data) { There(index); uint real; fixed (byte* d = data) Raw.Check(((delegate* unmanaged[Stdcall]<void*, byte*, uint, uint*, int>)_it.Settings[index].Get)(_object, d, (uint)data.Length, &real)); }
        public override void SetValue(int index, DeviceEffectPropertyType type, ReadOnlySpan<byte> data)
        {
            There(index);
            byte none = 0;
            fixed (byte* d = data) Raw.Check(((delegate* unmanaged[Stdcall]<void*, byte*, uint, int>)_it.Settings[index].Set)(_object, d == null ? &none : d, (uint)data.Length));
            if (_step != null) _step.Stamp = Step.Mark();
        }
        public override void SetValueRef(int index, DeviceEffectPropertyType type, IObjectRef value) { var p = value is ComObject c ? c.P : Of(value); SetValue(index, type, new ReadOnlySpan<byte>(&p, sizeof(void*))); }
        public override IObjectRef GetValueRef(int index, DeviceEffectPropertyType type, Type interfaceType) { void* p; GetValue(index, type, new Span<byte>(&p, sizeof(void*))); return p == null ? null : new ComObject(p); }
    }

    sealed unsafe class ToldStep : Step
    {
        readonly ToldEffect _of;
        internal ToldStep(ToldEffect of, Node[] inputs) : base(inputs) { _of = of; of.Info.Of = this; }
        struct Edge4 { public int L, T, R, B; }
        static int I(long v) => v <= -Area.Far ? int.MinValue : v >= Area.Far ? int.MaxValue : (int)v;
        static long N(int v) => v <= -Area.Far ? -Area.Far : v >= Area.Far ? Area.Far : v;
        static Edge4 E(Area a) => a.Empty ? default : new() { L = I(a.L), T = I(a.T), R = I(a.R), B = I(a.B) };
        static Area A(Edge4 e) { var a = new Area(N(e.L), N(e.T), N(e.R), N(e.B)); return a.Empty ? Area.None : a; }
        internal override void Before() => Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(_of.Impl, 4))(_of.Impl, 1));
        internal override Area Out(Area[] of)
        {
            var into = stackalloc Edge4[of.Length + 1]; var full = stackalloc Edge4[of.Length + 1]; Edge4 made, solid;
            for (int i = 0; i < of.Length; i++) { into[i] = E(of[i]); full[i] = default; }
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Edge4*, Edge4*, uint, Edge4*, Edge4*, int>)Raw.F(_of.Draws, 5))(_of.Draws, into, full, (uint)of.Length, &made, &solid));
            return A(made);
        }
        internal override void Need(Area want, Area[] of, Area[] need)
        {
            var into = stackalloc Edge4[of.Length + 1]; var w = E(want);
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Edge4*, Edge4*, uint, int>)Raw.F(_of.Draws, 4))(_of.Draws, &w, into, (uint)of.Length));
            for (int i = 0; i < need.Length; i++) need[i] = A(into[i]);
        }
        internal override Seen Make(Area want, Seen[] from)
        {
            var to = Card.It.Canvas(want.W, want.H, Fine(want));
            Onto(want, from, to, want.L, want.T, Ink2.Copy);
            return new(to, want, want.L, want.T);
        }
        internal override bool Onto(Area want, Seen[] from, Tex to, long x, long y, Ink2 ink)
        {
            var info = _of.Info;
            Card.It.Draw(to, x, y, want, Card.It.Program(info.Program, () => Told.Programs[info.Program]), info.Numbers, from, Enumerable.Range(0, from.Length).Select(i => info.Filters[i] ?? 0x15).ToArray(), info.Tables(from.Length), ink);
            return true;
        }
    }

    // Where a shader says which program it is and which numbers go with it (ID2D1DrawInfo).
    sealed unsafe class Info : Face
    {
        internal ToldStep Of;
        internal Guid Program;
        internal byte[] Numbers = Array.Empty<byte>();
        internal readonly int?[] Filters = new int?[16];
        readonly Lookup[] _tables = new Lookup[16];
        internal (Tex, int, int, int, int)[] Tables(int inputs)
        {
            int last = Array.FindLastIndex(_tables, t => t != null);
            return last < inputs ? null : _tables[inputs..(last + 1)].Select(t => t == null ? default : t.Look()).ToArray();
        }
        void Other() { if (Of != null) Of.Stamp = Step.Mark(); }
        protected override void Gone() { foreach (var t in _tables) t?.Let(); }
        internal Info() : base(_all) { }
        static readonly void** _all = Made();
        static void** Made()
        {
            var t = Table(12);
            t[3] = (delegate* unmanaged[Stdcall]<void*, uint, ulong, int>)&Input;
            t[4] = (delegate* unmanaged[Stdcall]<void*, int, int, int>)&Buffer;
            t[5] = t[6] = (delegate* unmanaged[Stdcall]<void*, int, void>)&Nothing;
            t[7] = (delegate* unmanaged[Stdcall]<void*, byte*, uint, int>)&Values;
            t[8] = (delegate* unmanaged[Stdcall]<void*, uint, void*, int>)&Textures;
            t[10] = (delegate* unmanaged[Stdcall]<void*, Guid*, int, int>)&Pixels;
            return t;
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Input(void* me, uint index, ulong what) { if (index >= 16) return unchecked((int)0x80070057); Of<Info>(me).Filters[index] = (int)(uint)what; return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Buffer(void* me, int precision, int depth) => 0;
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Nothing(void* me, int what) { }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })]
        static int Values(void* me, byte* data, uint count)
        {
            var it = Of<Info>(me); var now = new ReadOnlySpan<byte>(data, (int)count);
            if (!now.SequenceEqual(it.Numbers)) { it.Numbers = now.ToArray(); it.Other(); }
            return 0;
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })]
        static int Textures(void* me, uint index, void* texture)
        {
            if (index >= 16) return unchecked((int)0x80070057);
            var it = Of<Info>(me); var now = texture == null ? null : Of<Lookup>(texture);
            if (ReferenceEquals(it._tables[index], now)) return 0;
            if (texture != null) Raw.AddRef(texture);
            it._tables[index]?.Let(); it._tables[index] = now; it.Other();
            return 0;
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Pixels(void* me, Guid* id, int options) { if (!Told.Programs.ContainsKey(*id)) return unchecked((int)0x88990028); Of<Info>(me).Program = *id; return 0; }
    }

    // A table that a shader looks things up in (ID2D1ResourceTexture).
    sealed unsafe class Lookup : Face
    {
        internal struct About { public uint* Sizes; public uint Dimensions; public int Precision, Depth, Filter; public int* Modes; }
        Tex _tex;
        readonly int _dimensions, _filter, _x, _y, _z;
        internal Lookup(About* a, byte* data, uint* strides) : base(_all)
        {
            bool one = a->Depth == 1;
            var f = a->Precision switch
            {
                1 => one ? Own.R8 : DxgiFormat.R8G8B8A8_UNorm, 2 => one ? Own.R8 : DxgiFormat.R8G8B8A8_UNorm_Srgb, 3 => one ? Own.R16 : DxgiFormat.R16G16B16A16_UNorm,
                4 => one ? Own.R16F : DxgiFormat.R16G16B16A16_Float, _ => one ? Own.R32F : DxgiFormat.R32G32B32A32_Float,
            };
            _dimensions = (int)a->Dimensions; _filter = a->Filter;
            int Mode(int i) => i < _dimensions ? a->Modes[i] switch { 1 => 1, 2 => 2, _ => 3 } : 3;
            (_x, _y, _z) = (Mode(0), Mode(1), Mode(2));
            _tex = Card.It.Table(_dimensions, (int)a->Sizes[0], _dimensions > 1 ? (int)a->Sizes[1] : 1, _dimensions > 2 ? (int)a->Sizes[2] : 1, f, data, _dimensions > 1 ? (int)strides[0] : 0, _dimensions > 2 ? (int)strides[1] : 0);
        }
        protected override void Gone() { _tex?.Let(); _tex = null; }
        internal (Tex, int, int, int, int) Look() => (_tex, _filter, _x, _y, _z);
        static readonly void** _all = Made();
        static void** Made() { var t = Table(4); t[3] = (delegate* unmanaged[Stdcall]<void*, uint*, uint*, uint*, uint, byte*, uint, int>)&Update; return t; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })]
        static int Update(void* me, uint* from, uint* to, uint* strides, uint dimensions, byte* data, uint count)
        {
            try
            {
                var it = Of<Lookup>(me); int n = it._dimensions;
                int At(uint* p, int i, int none) => p == null || i >= n ? none : (int)p[i];
                Card.It.Write(it._tex, At(from, 0, 0), At(from, 1, 0), At(from, 2, 0), At(to, 0, it._tex.W), At(to, 1, it._tex.H), At(to, 2, 1), data, n > 1 && strides != null ? (int)strides[0] : 0, n > 2 && strides != null ? (int)strides[1] : 0);
                return 0;
            }
            catch (Exception e) { return Say(e); }
        }
    }

    // What a shader is told about where it runs (ID2D1EffectContext).
    sealed unsafe class Around : Face
    {
        internal Around() : base(_all) { }
        static readonly void** _all = Made();
        static void** Made()
        {
            var t = Table(24);
            t[3] = (delegate* unmanaged[Stdcall]<void*, float*, float*, void>)&Dpi;
            t[4] = (delegate* unmanaged[Stdcall]<void*, Guid*, void**, int>)&Effect;
            t[5] = (delegate* unmanaged[Stdcall]<void*, int*, uint, int*, int>)&Level;
            t[11] = (delegate* unmanaged[Stdcall]<void*, Guid*, byte*, uint, int>)&Load;
            t[14] = (delegate* unmanaged[Stdcall]<void*, Guid*, int>)&Loaded;
            t[15] = (delegate* unmanaged[Stdcall]<void*, Guid*, Lookup.About*, byte*, uint*, uint, void**, int>)&Texture;
            t[22] = (delegate* unmanaged[Stdcall]<void*, int, byte*, uint, int>)&Feature;
            t[23] = (delegate* unmanaged[Stdcall]<void*, int, int>)&Precision;
            return t;
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Dpi(void* me, float* x, float* y) { *x = 96; *y = 96; }
        // (ComputeSharp makes one only to ask it for the lock of the factory)
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Effect(void* me, Guid* id, void** to) { *to = new Door().Pointer; return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Level(void* me, int* all, uint count, int* best) { *best = 0; for (uint i = 0; i < count; i++) if (all[i] <= 0xb000) *best = Math.Max(*best, all[i]); return *best != 0 ? 0 : unchecked((int)0x88990013); }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Load(void* me, Guid* id, byte* code, uint count) { lock (Told.Programs) Told.Programs[*id] = new ReadOnlySpan<byte>(code, (int)count).ToArray(); return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Loaded(void* me, Guid* id) { lock (Told.Programs) return Told.Programs.ContainsKey(*id) ? 1 : 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })]
        static int Texture(void* me, Guid* id, Lookup.About* about, byte* data, uint* strides, uint count, void** to) { *to = null; try { *to = new Lookup(about, data, strides).Pointer; return 0; } catch (Exception e) { return Say(e); } }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Feature(void* me, int feature, byte* to, uint count) { new Span<byte>(to, (int)count).Clear(); return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Precision(void* me, int precision) => 1;
    }

    // Where a shader says that it is the only step of its effect (ID2D1TransformGraph).
    sealed unsafe class Plot : Face
    {
        static readonly Guid _draws = new("36bfdcb6-9739-435d-a30d-a653beff6a6f");
        readonly int _inputs;
        internal void* Node;
        internal Plot(int inputs) : base(_all) => _inputs = inputs;
        static readonly void** _all = Made();
        static void** Made() { var t = Table(12); t[3] = (delegate* unmanaged[Stdcall]<void*, uint>)&Inputs; t[4] = (delegate* unmanaged[Stdcall]<void*, void*, int>)&Single; return t; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static uint Inputs(void* me) => (uint)Of<Plot>(me)._inputs;
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Single(void* me, void* node) { var it = Of<Plot>(me); Raw.Release(it.Node); it.Node = Raw.As(node, _draws); return it.Node == null ? unchecked((int)0x80004002) : 0; }
    }

    // An object that leads to the factory, and the lock that it has there (ID2D1Multithread). There is nothing to lock: the card has its own (Card.Gate).
    sealed unsafe class Door : Face
    {
        internal Door() : base(_all) { }
        static readonly void** _all = Made();
        static void** Made() { var t = Table(20); t[3] = (delegate* unmanaged[Stdcall]<void*, void**, void>)&Factory; return t; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Factory(void* me, void** to) => *to = new Lock().Pointer;
    }
    sealed unsafe class Lock : Face
    {
        internal Lock() : base(_all) { }
        static readonly void** _all = Made();
        static void** Made() { var t = Table(20); t[3] = (delegate* unmanaged[Stdcall]<void*, int>)&Safe; t[4] = t[5] = (delegate* unmanaged[Stdcall]<void*, void>)&Nothing; return t; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Safe(void* me) => 1;
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Nothing(void* me) { }
    }
}
