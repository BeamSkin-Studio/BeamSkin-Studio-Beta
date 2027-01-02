// Effects for the graphics card, as plugins see them: an effect with named properties, put together from other effects.
// What Direct2D has itself is an EffectNode. What is made of several others (CustomEffect, DynamicImage) is a Built: it makes its picture
// again when one of its properties has changed, just before something is drawn.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using ComputeSharp.D2D1;
using ComputeSharp.D2D1.Interop;
using PaintDotNet.ComponentModel;
using PaintDotNet.Direct2D1.Effects;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    // ------------------------------------------------------------------------------------------------ pictures made of others
    abstract unsafe class Built : Node
    {
        readonly List<Node> _inputs = new();
        Node _made;
        bool _old = true;
        long _pass;
        void* _now;
        protected Built() : base(null) { }
        protected override void Free() { foreach (var n in _inputs) n?.Let(); _inputs.Clear(); _made?.Let(); _made = null; }
        public virtual int InputCount
        {
            get => _inputs.Count;
            set
            {
                if (value == _inputs.Count) return;
                while (_inputs.Count > value) { _inputs[^1]?.Let(); _inputs.RemoveAt(_inputs.Count - 1); }
                while (_inputs.Count < value) _inputs.Add(null);
                Changed();
            }
        }
        internal void Changed() => _old = true;
        internal long Pass => _pass;
        // (what depends on how large an input is, is made anew for every drawing)
        internal bool Always;
        internal Node Input(int i) => i < _inputs.Count ? _inputs[i] : null;
        internal void Join(int i, Node node)
        {
            if (i < 0 || i >= _inputs.Count) throw new ArgumentOutOfRangeException(nameof(i));
            node?.Hold();
            if (node != _inputs[i]) Changed();
            _inputs[i]?.Let();
            _inputs[i] = node;
        }
        protected abstract Node Build();
        internal override void* Ready(long pass)
        {
            if (_pass == pass) return _now;
            Renew(pass);
            return _now = _made == null ? null : _made.Ready(pass);
        }
        internal override Node Core(long pass) { if (_pass != pass) Renew(pass); return _made?.Core(pass); }
        void Renew(long pass)
        {
            _pass = pass;
            if (_old || Always)
            {
                var made = Build();
                made?.Hold();
                _made?.Let();
                _made = made;
                _old = false;
            }
        }
    }

    // One of the inputs of such a picture, for what it is made of.
    sealed unsafe class Inlet : Node
    {
        readonly Built _of;
        readonly int _index;
        internal Inlet(Built of, int index) : base(null) { _of = of; _index = index; }
        internal override void* Ready(long pass) { var it = _of.Input(_index); return it == null ? null : it.Ready(pass); }
        internal override Node Core(long pass) => _of.Input(_index)?.Core(pass);
    }

    sealed class EffectRoom : RefTrackedObject, IDeviceEffectContext
    {
        internal readonly Context On;
        internal EffectRoom(Context on) => On = on;
        internal static EffectRoom Of(IDeviceEffectFactory factory) => factory switch { EffectRoom r => r, Context c => new(c), _ => throw Lack.Of(factory?.GetType().Name ?? "no device context") };
        public IDeviceEffect CreateEffect(in DeviceEffectID id) => On.CreateEffect(id);
        public IDeviceColorContext CreateColorContext(DeviceColorSpace space) => On.CreateColorContext(space);
        public IDeviceColorContext CreateColorContext(ReadOnlySpan<byte> profile) => On.CreateColorContext(profile);
        public IDeviceColorContext CreateColorContext(IColorContext context) => On.CreateColorContext(context);
        public ILookupTable3D CreateLookupTable3D(BufferPrecision precision, int extentX, int extentY, int extentZ, ExtentPtr<byte> data, uint rowStride, uint planeStride) => On.CreateLookupTable3D(precision, extentX, extentY, extentZ, data, rowStride, planeStride);
        public Vector2Float Dpi => new(96, 96);
        public ITransformNode CreateTransformNodeFromEffect(IDeviceEffect effect) => new TransformNode(Node.Of(effect));
        public bool IsBufferPrecisionSupported(BufferPrecision precision) => On.IsBufferPrecisionSupported(precision);
    }

    sealed class TransformNode : RefTrackedObject, ITransformNode
    {
        internal readonly Node It;
        internal TransformNode(Node it) { It = it; it.Hold(); }
        protected override void Dispose(bool disposing) => It.Let();
        internal void Join(int index, Node node) { ((Built)It).Join(index, node); }
        public int InputCount => ((Built)It).InputCount;
    }

    sealed class TransformGraph : RefTrackedObject, ITransformGraph
    {
        readonly Built _of;
        readonly List<Node> _nodes = new();
        internal Node Output;
        internal TransformGraph(Built of) => _of = of;
        static TransformNode Is(ITransformNode node) => node as TransformNode ?? throw Lack.Of(node.GetType().Name);
        public int InputCount => _of.InputCount;
        public void AddNode(ITransformNode node) { var n = Is(node).It; n.Hold(); _nodes.Add(n); }
        public void RemoveNode(ITransformNode node) { var n = Is(node).It; if (_nodes.Remove(n)) n.Let(); if (Output == n) Output = null; }
        public void SetOutputNode(ITransformNode node) => Show(Is(node).It);
        internal void Show(Node node) { node?.Hold(); Output?.Let(); Output = node; }
        public void SetSingleTransformNode(ITransformNode node)
        {
            Clear(); AddNode(node);
            for (int i = 0; i < Math.Min(InputCount, node.InputCount); i++) ConnectToEffectInput(i, node, i);
            SetOutputNode(node);
        }
        public void ConnectNode(ITransformNode from, ITransformNode to, int index) => Is(to).Join(index, Is(from).It);
        public void ConnectToEffectInput(int effectIndex, ITransformNode node, int index) => Is(node).Join(index, new Inlet(_of, effectIndex));
        public void SetPassthroughGraph(int index) { Clear(); Show(new Inlet(_of, index)); }
        public void Clear() { Show(null); foreach (var n in _nodes) n.Let(); _nodes.Clear(); }
        protected override void Dispose(bool disposing) { if (disposing) Clear(); }
    }

    // An effect of a plugin (or one of Paint.NET's that is not one of Direct2D's): its properties lie here.
    sealed unsafe class CustomNode : Built, IDeviceEffect
    {
        readonly CustomEffectProperties _props;
        readonly CustomEffectImpl _impl;
        readonly TransformGraph _graph;
        readonly Dictionary<int, object> _values = new();
        Dictionary<string, (int Index, DeviceEffectPropertyType Type)> _names;
        bool _made;

        internal CustomNode(EffectRoom room, CustomEffectProperties props)
        {
            _props = props;
            props.Storage = this;
            InputCount = props.LeastInputs;
            _graph = new(this);
            _impl = props.Impl();
            _impl.Of = props;
            _impl.Initialize(room, _graph);
            _made = true;
        }
        protected override void Free() { base.Free(); _graph?.Dispose(); _impl?.Dispose(); }
        public override int InputCount { get => base.InputCount; set { bool other = value != base.InputCount; base.InputCount = value; if (_made && other) _impl.SetGraph(_graph); } }
        protected override Node Build() { _impl.PrepareForRender(ChangeType.Properties); return _graph.Output; }

        public bool IsInputSet(int index) => Input(index) != null;
        public IDeviceImage GetInput(int index) { Input(index)?.Hold(); return Input(index); }
        public void SetInput(int index, IDeviceImage input, bool invalidate = true) => Join(index, Of(input));

        Dictionary<string, (int Index, DeviceEffectPropertyType Type)> Names => _names ??= _props.GetType().GetProperties()
            .Where(p => typeof(IEffectPropertyAccessor).IsAssignableFrom(p.PropertyType) && p.DeclaringType != typeof(DeviceEffectProperties))
            .Select(p => (p.Name, It: (IEffectPropertyAccessor)p.GetValue(_props))).ToDictionary(p => p.Name, p => (p.It.Index, p.It.PropertyType));
        public int PropertyCount => Names.Count;
        public bool TryGetSubProperties(int index, out IDeviceEffectProperties sub) { sub = null; return false; }
        public bool TryGetPropertyName(int index, out string name) { name = Names.FirstOrDefault(n => n.Value.Index == index).Key; return name != null; }
        public bool TryGetPropertyIndex(string name, out int index) { bool is_ = Names.TryGetValue(name, out var it); index = is_ ? it.Index : -1; return is_; }
        public bool TryGetPropertyType(int index, out DeviceEffectPropertyType type) { type = Names.Values.FirstOrDefault(n => n.Index == index).Type; return type != 0; }
        public bool TryGetValueSize(int index, out int size) { size = _values.TryGetValue(index, out var v) ? v is byte[] b ? b.Length : sizeof(void*) : 0; return true; }
        int Index(string name) => TryGetPropertyIndex(name, out var i) ? i : throw new ArgumentException("No property " + name);
        public void GetValue(int index, DeviceEffectPropertyType type, Span<byte> data) { data.Clear(); if (_values.TryGetValue(index, out var v) && v is byte[] b) b.AsSpan(0, Math.Min(b.Length, data.Length)).CopyTo(data); }
        public void GetValueByName(string name, DeviceEffectPropertyType type, Span<byte> data) => GetValue(Index(name), type, data);
        public void SetValue(int index, DeviceEffectPropertyType type, ReadOnlySpan<byte> data)
        {
            if (_values.TryGetValue(index, out var v) && v is byte[] b && data.SequenceEqual(b)) return;
            _values[index] = data.ToArray();
            Changed();
        }
        public void SetValueByName(string name, DeviceEffectPropertyType type, ReadOnlySpan<byte> data) => SetValue(Index(name), type, data);
        public void SetValueRef(int index, DeviceEffectPropertyType type, IObjectRef value) { _values[index] = Refs.Of(value); Changed(); }
        public void SetValueRefByName(string name, DeviceEffectPropertyType type, IObjectRef value) => SetValueRef(Index(name), type, value);
        public IObjectRef GetValueRef(int index, DeviceEffectPropertyType type, Type of) => _values.TryGetValue(index, out var v) ? Refs.Of(v as IObjectRef) : null;
        public IObjectRef GetValueRefByName(string name, DeviceEffectPropertyType type, Type of) => GetValueRef(Index(name), type, of);
    }

    // "One more that holds this": what CreateRef gives.
    static class Refs
    {
        public static T Of<T>(T it) where T : class { if (it is Native n) n.Hold(); else if (it is DeviceEffect e) e.Hold(); else if (it is DynamicImage d) d.Hold(); return it; }
    }

    // ------------------------------------------------------------------------------------------------ effects with settings by name
    public interface IDynamicImageInputInfo { int Index { get; } string Name { get; } }
    public interface IDynamicImagePropertyInfo { string Name { get; } Type ValueType { get; } }

    public abstract class DynamicImage : IDynamicImage
    {
        int _uses = 1;
        internal readonly Moving Inner;
        internal readonly Context On;
        internal DynamicImage(IDeviceContext deviceContext, Props props)
        {
            On = deviceContext as Context ?? throw Lack.Of("this device context");
            Inner = new Moving(this);
            Properties = props;
            props.Of = Inner;
            foreach (var p in props.GetType().GetProperties().Where(p => p.PropertyType == typeof(InputAccessor))) Inner.InputCount = Math.Max(Inner.InputCount, ((InputAccessor)p.GetValue(props)).Index + 1);
            Dynamics.Defaults(this);
        }
        internal void Hold() => System.Threading.Interlocked.Increment(ref _uses);
        public bool IsDisposed => _uses <= 0;
        public void Dispose() { if (System.Threading.Interlocked.Decrement(ref _uses) == 0) Dispose(true); }
        protected virtual void Dispose(bool disposing) => Inner.Let();
        public IDirect2DFactory Factory => Gpu.It.Factory;
        public Props Properties { get; }
        public int InputCount { get => Inner.InputCount; set => Inner.InputCount = value; }
        public int MinInputCount => 0;
        public int MaxInputCount => int.MaxValue;
        public BufferPrecision Precision { get; set; }
        public IDeviceImage GetInput(int index) => Refs.Of(Inner.Input(index));
        public void SetInput(int index, IDeviceImage image) => Inner.Join(index, Node.Of(image));
        public object GetValueObject(string name) => Inner.Values.TryGetValue(name, out var v) ? v : null;
        public void SetValueObject(string name, object value) { if (Inner.Values.TryGetValue(name, out var v) && Equals(v, value)) return; Inner.Values[name] = value; Inner.Changed(); }

        public abstract class Props
        {
            internal Moving Of;
            private protected InputAccessor CreateInputAccessor(int index, string name) => new(Of, index, name);
            private protected ValuePropertyAccessor<T> CreateAccessor<T>(string name) where T : struct => new(Of, name);
            private protected ObjectPropertyAccessor<T> CreateObjectAccessor<T>(string name) where T : class => new(Of, name);
        }
        public readonly struct InputAccessor
        {
            readonly Moving _of;
            internal InputAccessor(Moving of, int index, string name) { _of = of; Index = index; Name = name; }
            public int Index { get; }
            public string Name { get; }
            public IDeviceImage Get() => Refs.Of(_of.Input(Index));
            public void Set(IDeviceImage image) => _of.Join(Index, Node.Of(image));
        }
        public readonly struct ValuePropertyAccessor<T> where T : struct
        {
            readonly Moving _of;
            readonly string _name;
            internal ValuePropertyAccessor(Moving of, string name) { _of = of; _name = name; }
            public T GetValue() => _of.Values.TryGetValue(_name, out var v) ? (T)v : default;
            public void SetValue(in T value) { if (_of.Values.TryGetValue(_name, out var v) && v.Equals(value)) return; _of.Values[_name] = value; _of.Changed(); }
        }
        public readonly struct ObjectPropertyAccessor<T> where T : class
        {
            readonly Moving _of;
            readonly string _name;
            internal ObjectPropertyAccessor(Moving of, string name) { _of = of; _name = name; }
            public T GetValue() => _of.Values.TryGetValue(_name, out var v) ? (T)v : null;
            public void SetValue(T value) { _of.Values[_name] = value; _of.Changed(); }
        }
    }
    sealed class Moving : Built
    {
        readonly DynamicImage _of;
        internal readonly Dictionary<string, object> Values = new();
        internal Moving(DynamicImage of) => _of = of;
        Node _last;
        protected override void Free() { base.Free(); _last?.Let(); _last = null; }
        protected override Node Build() { using var make = new Maker(EffectRoom.Of(_of.On), this); var made = Of(Dynamics.Make(_of, make)); made.Hold(); _last?.Let(); return _last = made; }
    }
    public abstract class DynamicEffect : DynamicImage, IDynamicEffect
    {
        internal DynamicEffect(IDeviceContext deviceContext, Props props) : base(deviceContext, props) { }
        public new Props Properties => (Props)base.Properties;
        string IDynamicEffect.DisplayName => Properties.DisplayName;
        string IDynamicEffect.Author => Properties.Author;
        string IDynamicEffect.Category => Properties.Category;
        string IDynamicEffect.Description => Properties.Description;
        public new abstract class Props : DynamicImage.Props
        {
            public abstract string DisplayName { get; }
            public abstract string Author { get; }
            public abstract string Category { get; }
            public abstract string Description { get; }
        }
    }

    // Takes the pixels of its input from where the maps say: a map's red and green are the place, its alpha is how much of it.
    public sealed class SampleMapRenderer : DynamicEffect
    {
        public SampleMapRenderer(IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public new sealed class Props : DynamicEffect.Props
        {
            public override string DisplayName => "Sample Map Renderer";
            public override string Author => "BeamSkin Studio";
            public override string Category => "Transform";
            public override string Description => "Takes pixels from where maps say";
            public InputAccessor Input => CreateInputAccessor(0, "Input");
            public SampleMapAccessor SampleMaps => new(Of);
            public ValuePropertyAccessor<SampleMapEdgeMode> EdgeMode => CreateAccessor<SampleMapEdgeMode>("EdgeMode");
            public ValuePropertyAccessor<SampleMapSamplingMode> SamplingMode => CreateAccessor<SampleMapSamplingMode>("SamplingMode");
        }
        public readonly struct SampleMapAccessor : IReadOnlyList<InputAccessor>
        {
            readonly Moving _of;
            internal SampleMapAccessor(Moving of) => _of = of;
            public int Count => _of.InputCount - 1;
            public void SetCount(int count) => _of.InputCount = count + 1;
            public InputAccessor this[int index] => new(_of, index + 1, "SampleMap" + index);
            public IEnumerator<InputAccessor> GetEnumerator() { for (int i = 0; i < Count; i++) yield return this[i]; }
            IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
        }
    }

    // ------------------------------------------------------------------------------------------------ putting effects together
    // (each effect made here is let go when all are joined: then only the one that it goes into holds it)
    sealed unsafe class Maker : IDisposable
    {
        internal readonly EffectRoom Room;
        readonly Built _of;
        readonly List<IDisposable> _all = new();
        internal Maker(EffectRoom room, Built of) { Room = room; _of = of; }
        public void Dispose() { foreach (var one in _all) one.Dispose(); _all.Clear(); }
        public int Inputs => _of.InputCount;
        public bool Has(int index) => _of.Input(index) != null;
        public Node In(int index) => New(new Inlet(_of, index));
        public RectFloat Box(IDeviceImage of) { if (_of != null) _of.Always = true; return Room.On.Bounds(Node.Of(of), _of?.Pass ?? Node.NextPass()); }
        public T New<T>(T it) where T : IDisposable { _all.Add(it); return it; }

        // One of Direct2D's own: its number, its inputs, and its properties by their number there.
        public EffectNode Of(DeviceEffectID id, params IDeviceImage[] inputs)
        {
            var made = New((EffectNode)Room.CreateEffect(id));
            if (made.InputCount != inputs.Length) made.InputCount = inputs.Length;
            for (int i = 0; i < inputs.Length; i++) made.SetInput(i, inputs[i]);
            return made;
        }

        // One of the shaders in GpuShaders.cs.
        // (``far``: how many pixels around its own a pixel needs, when its shader doesn't say that itself)
        public Node Run<T>(in T shader, params IDeviceImage[] inputs) where T : unmanaged, ID2D1PixelShader, global::ComputeSharp.D2D1.Descriptors.ID2D1PixelShaderDescriptor<T> => Run(shader, -1, inputs);
        public Node Run<T>(in T shader, int far, IDeviceImage[] inputs) where T : unmanaged, ID2D1PixelShader, global::ComputeSharp.D2D1.Descriptors.ID2D1PixelShaderDescriptor<T>
        {
            if (Own.On) return New(Direct2D1.Run.Of(shader, far, inputs.Select(Node.Of).ToArray()));
            D2D1PixelShaderEffect.RegisterForD2D1Factory1<T>(Native.Of(Gpu.It.Factory), out var id);
            var made = Of(id, inputs);
            D2D1PixelShaderEffect.SetConstantBufferForD2D1Effect(made.P, shader);
            if (far >= 0) { var reach = D2D1DrawTransformMapper<T>.Inflate(far); D2D1PixelShaderEffect.SetTransformMapperForD2D1Effect(made.P, reach); _reaches.Add(made, reach); }
            return made;
        }
        static readonly ConditionalWeakTable<object, object> _reaches = new();
    }

    static class EffectNodes
    {
        public static unsafe EffectNode Set<T>(this EffectNode node, int index, T value) where T : unmanaged { node.SetValue(index, 0, new ReadOnlySpan<byte>(&value, sizeof(T))); return node; }
        public static EffectNode Set(this EffectNode node, int index, bool value) => node.Set(index, value ? 1 : 0);
        public static EffectNode Set(this EffectNode node, int index, ReadOnlySpan<float> values) { node.SetValue(index, 0, MemoryMarshal.AsBytes(values)); return node; }
        public static EffectNode Set(this EffectNode node, int index, RectFloat r) => node.Set(index, new EdgesF(r));
    }
}

namespace PaintDotNet.Direct2D1.Effects
{
    // ------------------------------------------------------------------------------------------------ properties
    // How a value lies in an effect: as Direct2D has it.
    abstract class Carrier<T> { public abstract T Get(IDeviceEffectProperties from, int index); public abstract void Set(IDeviceEffectProperties to, int index, DeviceEffectPropertyType type, in T value); }
    sealed unsafe class AsIs<T> : Carrier<T> where T : unmanaged
    {
        public static readonly AsIs<T> It = new();
        public override T Get(IDeviceEffectProperties from, int index) { T v = default; from.GetValue(index, 0, new Span<byte>(&v, sizeof(T))); return v; }
        public override void Set(IDeviceEffectProperties to, int index, DeviceEffectPropertyType type, in T value) { T v = value; to.SetValue(index, type, new ReadOnlySpan<byte>(&v, sizeof(T))); }
    }
    sealed class Truth : Carrier<bool>
    {
        public static readonly Truth It = new();
        public override bool Get(IDeviceEffectProperties from, int index) => AsIs<int>.It.Get(from, index) != 0;
        public override void Set(IDeviceEffectProperties to, int index, DeviceEffectPropertyType type, in bool value) => AsIs<int>.It.Set(to, index, type, value ? 1 : 0);
    }
    sealed class Edged : Carrier<RectFloat>
    {
        public static readonly Edged It = new();
        public override RectFloat Get(IDeviceEffectProperties from, int index) => AsIs<EdgesF>.It.Get(from, index).Rect;
        public override void Set(IDeviceEffectProperties to, int index, DeviceEffectPropertyType type, in RectFloat value) => AsIs<EdgesF>.It.Set(to, index, type, new EdgesF(value));
    }
    sealed class Words : Carrier<string>
    {
        public static readonly Words It = new();
        public override string Get(IDeviceEffectProperties from, int index)
        {
            if (!from.TryGetValueSize(index, out int size) || size < 2) return "";
            var chars = new char[size / 2];
            from.GetValue(index, 0, MemoryMarshal.AsBytes(chars.AsSpan()));
            return new string(chars).TrimEnd('\0');
        }
        public override void Set(IDeviceEffectProperties to, int index, DeviceEffectPropertyType type, in string value) => to.SetValue(index, type, MemoryMarshal.AsBytes((value + "\0").AsSpan()));
    }
    sealed class Object<T> : Carrier<T>
    {
        public static readonly Object<T> It = new();
        public override T Get(IDeviceEffectProperties from, int index) => (T)from.GetValueRef(index, typeof(T) == typeof(IDeviceColorContext) ? DeviceEffectPropertyType.ColorContext : DeviceEffectPropertyType.IObjectRef, typeof(T));
        public override void Set(IDeviceEffectProperties to, int index, DeviceEffectPropertyType type, in T value) => to.SetValueRef(index, type, (IObjectRef)value);
    }
    sealed class Row<T> : Carrier<IReadOnlyList<T>> where T : unmanaged
    {
        public static readonly Row<T> It = new();
        public static T[] Read(IDeviceEffectProperties from, int index)
        {
            if (!from.TryGetValueSize(index, out int size) || size == 0) return Array.Empty<T>();
            var all = new T[size / Unsafe.SizeOf<T>()];
            from.GetValue(index, 0, MemoryMarshal.AsBytes(all.AsSpan()));
            return all;
        }
        public override IReadOnlyList<T> Get(IDeviceEffectProperties from, int index) => Read(from, index);
        public override void Set(IDeviceEffectProperties to, int index, DeviceEffectPropertyType type, in IReadOnlyList<T> value) => to.SetValue(index, type, MemoryMarshal.AsBytes((value as T[] ?? value.ToArray()).AsSpan()));
    }

    public interface IEffectPropertyAccessor { int Index { get; } DeviceEffectPropertyType PropertyType { get; } Type ValueType { get; } }
    public interface IEffectPropertyAccessor<T> : IEffectPropertyAccessor { T GetValue(); void SetValue(in T value); }
    public readonly struct EffectPropertyAccessor<T> : IEffectPropertyAccessor<T>
    {
        internal readonly IDeviceEffectProperties Of;
        readonly Carrier<T> _how;
        internal EffectPropertyAccessor(IDeviceEffectProperties of, int index, DeviceEffectPropertyType type, Carrier<T> how) { Of = of; Index = index; PropertyType = type; _how = how; }
        public int Index { get; }
        public DeviceEffectPropertyType PropertyType { get; }
        public Type ValueType => typeof(T);
        public string GetName() => Of.TryGetPropertyName(Index, out var name) ? name : null;
        public T GetValue() => _how.Get(Of, Index);
        public void SetValue(in T value) => _how.Set(Of, Index, PropertyType, value);
    }
    public static class EffectPropertyAccessorExtensions
    {
        public static int GetCount<T>(this EffectPropertyAccessor<IReadOnlyList<T>> a) where T : unmanaged => Row<T>.Read(a.Of, a.Index).Length;
        public static void GetValue<T>(this EffectPropertyAccessor<IReadOnlyList<T>> a, Span<T> value) where T : unmanaged => Row<T>.Read(a.Of, a.Index).CopyTo(value);
        public static void SetValue<T>(this EffectPropertyAccessor<IReadOnlyList<T>> a, ReadOnlySpan<T> value) where T : unmanaged => a.Of.SetValue(a.Index, a.PropertyType, MemoryMarshal.AsBytes(value));
    }

    public readonly struct EffectInputAccessor
    {
        internal EffectInputAccessor(IDeviceEffectProperties of, int index) { Storage = of; Index = index; }
        public int Index { get; }
        public IDeviceEffectProperties Storage { get; }
        IDeviceEffect Of => (IDeviceEffect)Storage;
        public bool IsSet => Of.IsInputSet(Index);
        public IDeviceImage Get() => Of.GetInput(Index);
        public void Set(IDeviceImage input, bool invalidate = true) => Of.SetInput(Index, input, invalidate);
    }

    // (inputs from a place on: as many as are wanted)
    static class Inputs
    {
        public static void Add(IDeviceEffectProperties of, int first, IDeviceImage input)
        {
            var e = (IDeviceEffect)of;
            int at = e.InputCount;
            while (at > first && !e.IsInputSet(at - 1)) at--;
            if (at == e.InputCount) e.InputCount = at + 1;
            e.SetInput(at, input);
        }
        public static void Set(IDeviceEffectProperties of, int first, ReadOnlySpan<IDeviceImage> inputs)
        {
            var e = (IDeviceEffect)of;
            e.InputCount = first + inputs.Length;
            for (int i = 0; i < inputs.Length; i++) e.SetInput(first + i, inputs[i]);
        }
        public static IEnumerator<EffectInputAccessor> All(IReadOnlyList<EffectInputAccessor> of) { for (int i = 0; i < of.Count; i++) yield return of[i]; }
    }
    public readonly struct CompositeEffectSourceInputListAccessor : IReadOnlyList<EffectInputAccessor>
    {
        readonly int _first;
        internal CompositeEffectSourceInputListAccessor(DeviceEffectProperties of, int first) { Storage = of.Storage; _first = first; }
        public IDeviceEffectProperties Storage { get; }
        public int Count { get => ((IDeviceEffect)Storage).InputCount - _first; set => ((IDeviceEffect)Storage).InputCount = value + _first; }
        public EffectInputAccessor this[int index] => new(Storage, index + _first);
        public void Add(IDeviceImage input, bool invalidate = true) => Inputs.Add(Storage, _first, input);
        public void Set(ReadOnlySpan<IDeviceImage> inputs, bool invalidate = true) => Inputs.Set(Storage, _first, inputs);
        public IEnumerator<EffectInputAccessor> GetEnumerator() => Inputs.All(this);
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }
    public readonly struct InputSelectorEffectInputListAccessor : IReadOnlyList<EffectInputAccessor>
    {
        readonly int _first;
        internal InputSelectorEffectInputListAccessor(DeviceEffectProperties of, int first) { Storage = of.Storage; _first = first; }
        public IDeviceEffectProperties Storage { get; }
        public int Count { get => ((IDeviceEffect)Storage).InputCount - _first; set => ((IDeviceEffect)Storage).InputCount = value + _first; }
        public EffectInputAccessor this[int index] => new(Storage, index + _first);
        public void Add(IDeviceImage input, bool invalidate = true) => Inputs.Add(Storage, _first, input);
        public void Set(ReadOnlySpan<IDeviceImage> inputs, bool invalidate = true) => Inputs.Set(Storage, _first, inputs);
        public IEnumerator<EffectInputAccessor> GetEnumerator() => Inputs.All(this);
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }
    public readonly struct PrimitiveBlendEffectSourceInputListAccessor : IReadOnlyList<EffectInputAccessor>
    {
        readonly int _first;
        internal PrimitiveBlendEffectSourceInputListAccessor(DeviceEffectProperties of, int first) { Storage = of.Storage; _first = first; }
        public IDeviceEffectProperties Storage { get; }
        public int Count { get => ((IDeviceEffect)Storage).InputCount - _first; set => ((IDeviceEffect)Storage).InputCount = value + _first; }
        public EffectInputAccessor this[int index] => new(Storage, index + _first);
        public void Add(IDeviceImage input, bool invalidate = true) => Inputs.Add(Storage, _first, input);
        public void Set(ReadOnlySpan<IDeviceImage> inputs, bool invalidate = true) => Inputs.Set(Storage, _first, inputs);
        public IEnumerator<EffectInputAccessor> GetEnumerator() => Inputs.All(this);
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }

    public abstract class DeviceEffectProperties
    {
        protected abstract DeviceEffectID ClassID { get; }
        internal DeviceEffectID Number => ClassID;
        public IDeviceEffectProperties Storage { get; internal set; }
        const int System = unchecked((int)0x80000000);
        public EffectPropertyAccessor<DeviceEffectID> ID => new(Storage, System, DeviceEffectPropertyType.ClassID, AsIs<DeviceEffectID>.It);
        public EffectPropertyAccessor<string> DisplayName => CreateStringPropertyAccessor(System + 1);
        public EffectPropertyAccessor<string> Author => CreateStringPropertyAccessor(System + 2);
        public EffectPropertyAccessor<string> Category => CreateStringPropertyAccessor(System + 3);
        public EffectPropertyAccessor<string> Description => CreateStringPropertyAccessor(System + 4);
        public EffectPropertyAccessor<bool> Cached => CreateBooleanPropertyAccessor(System + 6);
        public EffectPropertyAccessor<BufferPrecision> Precision => CreateEnumPropertyAccessor<BufferPrecision>(System + 7);
        public EffectPropertyAccessor<uint> MinInputCount => CreateUInt32PropertyAccessor(System + 8);
        public EffectPropertyAccessor<uint> MaxInputCount => CreateUInt32PropertyAccessor(System + 9);
        EffectPropertyAccessor<T> Plain<T>(int index, DeviceEffectPropertyType type) where T : unmanaged => new(Storage, index, type, AsIs<T>.It);
        protected EffectInputAccessor CreateInputAccessor(int index) => new(Storage, index);
        protected EffectPropertyAccessor<IReadOnlyList<T>> CreateReadOnlyListAsBlobPropertyAccessor<T>(int index) where T : unmanaged => new(Storage, index, DeviceEffectPropertyType.Blob, Row<T>.It);
        protected EffectPropertyAccessor<bool> CreateBooleanPropertyAccessor(int index) => new(Storage, index, DeviceEffectPropertyType.Boolean, Truth.It);
        protected EffectPropertyAccessor<Guid> CreateClassIDPropertyAccessor(int index) => Plain<Guid>(index, DeviceEffectPropertyType.ClassID);
        protected EffectPropertyAccessor<IDeviceColorContext> CreateColorContextPropertyAccessor(int index) => new(Storage, index, DeviceEffectPropertyType.ColorContext, Object<IDeviceColorContext>.It);
        protected EffectPropertyAccessor<ColorRgb96Float> CreateColorRgb96FloatAsVector3FloatPropertyAccessor(int index) => Plain<ColorRgb96Float>(index, DeviceEffectPropertyType.Vector3Float);
        protected EffectPropertyAccessor<ColorRgba128Float> CreateColorRgba128FloatAsVector4FloatPropertyAccessor(int index) => Plain<ColorRgba128Float>(index, DeviceEffectPropertyType.Vector4Float);
        protected EffectPropertyAccessor<TEnum> CreateEnumPropertyAccessor<TEnum>(int index) where TEnum : unmanaged, Enum => Plain<TEnum>(index, DeviceEffectPropertyType.Enum);
        protected EffectPropertyAccessor<float> CreateFloatPropertyAccessor(int index) => Plain<float>(index, DeviceEffectPropertyType.Float);
        protected EffectPropertyAccessor<int> CreateInt32PropertyAccessor(int index) => Plain<int>(index, DeviceEffectPropertyType.Int32);
        protected EffectPropertyAccessor<Matrix3x2Float> CreateMatrix3x2FloatPropertyAccessor(int index) => Plain<Matrix3x2Float>(index, DeviceEffectPropertyType.Matrix3x2Float);
        protected EffectPropertyAccessor<Matrix4x4Float> CreateMatrix4x4FloatPropertyAccessor(int index) => Plain<Matrix4x4Float>(index, DeviceEffectPropertyType.Matrix4x4Float);
        protected EffectPropertyAccessor<Matrix5x4Float> CreateMatrix5x4FloatPropertyAccessor(int index) => Plain<Matrix5x4Float>(index, DeviceEffectPropertyType.Matrix5x4Float);
        protected EffectPropertyAccessor<T> CreateObjectRefPropertyAccessor<T>(int index) where T : class, IObjectRef => new(Storage, index, DeviceEffectPropertyType.IObjectRef, Object<T>.It);
        protected EffectPropertyAccessor<Point2Float> CreatePoint2FloatAsVector2FloatPropertyAccessor(int index) => Plain<Point2Float>(index, DeviceEffectPropertyType.Vector2Float);
        protected EffectPropertyAccessor<Point3Float> CreatePoint3FloatAsVector3FloatPropertyAccessor(int index) => Plain<Point3Float>(index, DeviceEffectPropertyType.Vector3Float);
        protected EffectPropertyAccessor<RectFloat> CreateRectFloatAsVector4FloatPropertyAccessor(int index) => new(Storage, index, DeviceEffectPropertyType.Vector4Float, Edged.It);
        protected EffectPropertyAccessor<SizeFloat> CreateSizeFloatAsVector2FloatPropertyAccessor(int index) => Plain<SizeFloat>(index, DeviceEffectPropertyType.Vector2Float);
        protected EffectPropertyAccessor<string> CreateStringPropertyAccessor(int index) => new(Storage, index, DeviceEffectPropertyType.String, Words.It);
        protected EffectPropertyAccessor<uint> CreateUInt32PropertyAccessor(int index) => Plain<uint>(index, DeviceEffectPropertyType.UInt32);
        protected EffectPropertyAccessor<T> CreateValueAsBlobPropertyAccessor<T>(int index) where T : unmanaged => Plain<T>(index, DeviceEffectPropertyType.Blob);
        protected EffectPropertyAccessor<Vector2Float> CreateVector2FloatPropertyAccessor(int index) => Plain<Vector2Float>(index, DeviceEffectPropertyType.Vector2Float);
        protected EffectPropertyAccessor<Vector3Float> CreateVector3FloatPropertyAccessor(int index) => Plain<Vector3Float>(index, DeviceEffectPropertyType.Vector3Float);
        protected EffectPropertyAccessor<Vector4Float> CreateVector4FloatPropertyAccessor(int index) => Plain<Vector4Float>(index, DeviceEffectPropertyType.Vector4Float);
    }

    public abstract class CustomEffectProperties : DeviceEffectProperties
    {
        protected CustomEffectProperties() { }
        protected override DeviceEffectID ClassID => GetType().GUID;
        protected abstract CustomEffectImpl CreateImpl();
        internal CustomEffectImpl Impl() => CreateImpl();
        protected virtual string GetDisplayName() => null;
        protected virtual string GetAuthor() => null;
        protected virtual string GetCategory() => null;
        protected virtual string GetDescription() => null;
        protected virtual EffectRegistrationType GetRegistrationType() => default;
        protected virtual int? GetMinInputs() => null;
        protected virtual int? GetMaxInputs() => null;
        internal int LeastInputs => GetMinInputs() ?? GetType().GetProperties(BindingFlags.Instance | BindingFlags.Public).Count(p => p.PropertyType == typeof(EffectInputAccessor));
    }

    // ------------------------------------------------------------------------------------------------ effects
    public abstract class DeviceEffect : IDeviceEffect
    {
        int _uses = 1;
        internal readonly Node Inner;
        IDeviceEffect It => (IDeviceEffect)Inner;
        internal DeviceEffect(IDeviceEffectFactory factory, DeviceEffectProperties props)
        {
            var room = EffectRoom.Of(factory);
            Properties = props;
            if (props is CustomEffectProperties own) Inner = new CustomNode(room, own);
            else { Inner = (EffectNode)room.CreateEffect(props.Number); props.Storage = It; }
        }
        ~DeviceEffect() { if (_uses > 0) Dispose(false); }
        internal void Hold() => global::System.Threading.Interlocked.Increment(ref _uses);
        public bool IsDisposed => _uses <= 0;
        public void Dispose() { if (global::System.Threading.Interlocked.Decrement(ref _uses) == 0) { GC.SuppressFinalize(this); Dispose(true); } }
        protected virtual void Dispose(bool disposing) { if (disposing) Inner?.Let(); }
        public DeviceEffectProperties Properties { get; }
        public IDirect2DFactory Factory => Gpu.It.Factory;
        public int InputCount { get => It.InputCount; set => It.InputCount = value; }
        public bool IsInputSet(int index) => It.IsInputSet(index);
        public IDeviceImage GetInput(int index) => It.GetInput(index);
        public void SetInput(int index, IDeviceImage input, bool invalidate = true) => It.SetInput(index, input, invalidate);
        public int PropertyCount => It.PropertyCount;
        public bool TryGetSubProperties(int index, out IDeviceEffectProperties sub) => It.TryGetSubProperties(index, out sub);
        public bool TryGetPropertyName(int index, out string name) => It.TryGetPropertyName(index, out name);
        public bool TryGetPropertyIndex(string name, out int index) => It.TryGetPropertyIndex(name, out index);
        public bool TryGetPropertyType(int index, out DeviceEffectPropertyType type) => It.TryGetPropertyType(index, out type);
        public bool TryGetValueSize(int index, out int size) => It.TryGetValueSize(index, out size);
        public int GetValueSize(int index) => It.TryGetValueSize(index, out var size) ? size : 0;
        public void GetValue(int index, DeviceEffectPropertyType type, Span<byte> data) => It.GetValue(index, type, data);
        public void GetValueByName(string name, DeviceEffectPropertyType type, Span<byte> data) => It.GetValueByName(name, type, data);
        public IObjectRef GetValueRef(int index, DeviceEffectPropertyType type, Type interfaceType) => It.GetValueRef(index, type, interfaceType);
        public IObjectRef GetValueRefByName(string name, DeviceEffectPropertyType type, Type interfaceType) => It.GetValueRefByName(name, type, interfaceType);
        public void SetValue(int index, DeviceEffectPropertyType type, ReadOnlySpan<byte> data) => It.SetValue(index, type, data);
        public void SetValueByName(string name, DeviceEffectPropertyType type, ReadOnlySpan<byte> data) => It.SetValueByName(name, type, data);
        public void SetValueRef(int index, DeviceEffectPropertyType type, IObjectRef value) => It.SetValueRef(index, type, value);
        public void SetValueRefByName(string name, DeviceEffectPropertyType type, IObjectRef value) => It.SetValueRefByName(name, type, value);
    }
    public abstract class DeviceEffect<TProperties> : DeviceEffect where TProperties : DeviceEffectProperties
    {
        internal DeviceEffect(IDeviceEffectFactory factory) : base(factory, (DeviceEffectProperties)Activator.CreateInstance(typeof(TProperties), true)) { }
        public new TProperties Properties => (TProperties)base.Properties;
    }
    public abstract class CustomEffect<TProperties> : DeviceEffect<TProperties> where TProperties : CustomEffectProperties { protected CustomEffect(IDeviceEffectFactory factory) : base(factory) { } }

    public abstract class CustomEffectImpl : RefTrackedObject, IDeviceEffectImpl
    {
        internal CustomEffectImpl() { }
        internal CustomEffectProperties Of;
        protected CustomEffectProperties Properties => Of;
        protected IDeviceEffectContext EffectContext { get; private set; }
        protected ITransformGraph TransformGraph { get; private set; }
        protected override void Dispose(bool disposing) => base.Dispose(disposing);
        public void Initialize(IDeviceEffectContext effectContext, ITransformGraph transformGraph) { EffectContext = effectContext; TransformGraph = transformGraph; OnInitialize(); }
        protected virtual void OnInitialize() { }
        public void PrepareForRender(ChangeType changeType) => OnPrepareForRender(changeType);
        protected virtual void OnPrepareForRender(ChangeType changeType) { }
        public void SetGraph(ITransformGraph transformGraph) { TransformGraph = transformGraph; OnSetGraph(); }
        protected virtual void OnSetGraph() { }
    }
    public abstract class CustomEffectImpl<TProperties> : CustomEffectImpl where TProperties : CustomEffectProperties
    {
        protected CustomEffectImpl() { }
        protected new TProperties Properties => (TProperties)Of;
    }

    // Paint.NET's own effects as they are here (GpuGraphs.cs): made anew from others when a setting has changed.
    abstract class Graph<TProperties> : CustomEffectImpl<TProperties> where TProperties : CustomEffectProperties
    {
        protected TProperties P => Properties;
        protected sealed override void OnInitialize() => Start();
        protected virtual void Start() { }
        protected sealed override void OnSetGraph() { }
        protected sealed override void OnPrepareForRender(ChangeType changeType)
        {
            using var make = new Maker((EffectRoom)EffectContext, (Built)Of.Storage);
            ((TransformGraph)TransformGraph).Show(Node.Of(Make(make)));
        }
        protected abstract IDeviceImage Make(Maker m);
    }

    public static class StandardDeviation
    {
        // (a blur reaches three times this far)
        public static double FromRadius(double radius) => radius / 3;
        public static float FromRadius(float radius) => radius / 3;
        public static double ToRadius(double standardDeviation) => standardDeviation * 3;
        public static float ToRadius(float standardDeviation) => standardDeviation * 3;
    }

    public static class EffectsObjectRefExtensions { public static IAnalysisEffect CreateRef(this IAnalysisEffect it) => Refs.Of(it); }
}
