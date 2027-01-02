// Drawing without Windows' own Direct2D (see GpuOwn.cs): pictures of the card, brushes, recorded drawings and the object that plugins draw with.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using PaintDotNet.DirectWrite;
using PaintDotNet.Dxgi;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    sealed unsafe class OwnFactory : Native, IDirect2DFactory
    {
        internal OwnFactory() : base(null) { }
        protected override void Free() { }
        public IPathGeometry CreatePathGeometry() => new PathShape();
        public IRectangleGeometry CreateRectangleGeometry(RectFloat r) => new RectShape(r);
        public IRoundedRectangleGeometry CreateRoundedRectangleGeometry(in RoundedRect r) => new RoundShape(r);
        public IEllipseGeometry CreateEllipseGeometry(Ellipse r) => new DiscShape(r);
        public IGeometryGroup CreateGeometryGroup(FillMode mode, ReadOnlySpan<IGeometry> of) => new GroupShape(mode, of.ToArray());
        public ITransformedGeometry CreateTransformedGeometry(IGeometry source, in Matrix3x2Float transform) => new TurnedShape(source, transform);
        public IStrokeStyle CreateStrokeStyle(in StrokeStyleProperties props, ReadOnlySpan<float> dashes) => new StrokeLook(props, dashes);
        public IDrawingStateBlock CreateDrawingStateBlock(in DrawingStateDescription? description = null, ITextRenderingParameters text = null) => new StateBox(description ?? new DrawingStateDescription { Transform = Matrix3x2Float.Identity });
        public IDeviceContext CreateBitmapDeviceContext(IBitmap target, in DeviceContextProperties properties) => Context.On(target);
        public IDeviceEffectProperties GetEffectProperties(in DeviceEffectID id) => OwnEffect.Of(id) ?? throw new ArgumentException("No such effect");
        public IReadOnlyList<DeviceEffectID> GetRegisteredEffects() => Known.All.Keys.Concat(Told.All.Keys).Select(g => new DeviceEffectID(g)).ToArray();
    }
    sealed unsafe class StateBox : Native, IDrawingStateBlock { internal StateBox(in DrawingStateDescription d) : base(null) => Description = d; protected override void Free() { } public IDirect2DFactory Factory => Gpu.It.Factory; public DrawingStateDescription Description { get; set; } }
    sealed unsafe class LayerBox : Native, IDeviceLayer { internal LayerBox(SizeFloat size) : base(null) => Size = size; protected override void Free() { } public IDirect2DFactory Factory => Gpu.It.Factory; public SizeFloat Size { get; } }

    // ------------------------------------------------------------------------------------------------ pictures
    sealed unsafe class OwnBitmap : DeviceBitmap, IDeviceBitmap, ILeaf
    {
        readonly Tex _tex;
        readonly BitmapProperties _props;
        readonly IDeviceColorContext _colors;
        Node _whole;
        internal Tex Tex => _tex;
        internal OwnBitmap(SizeInt32 size, void* data, int stride, in BitmapProperties from) : base(null)
        {
            var (f, a) = (from.PixelFormat.DxgiFormat, from.PixelFormat.AlphaMode);
            if (f == DxgiFormat.B8G8R8X8_UNorm) { f = DxgiFormat.B8G8R8A8_UNorm; a = AlphaMode.Ignore; }
            _props = from; _props.PixelFormat = new(f, a);
            if (_props.Dpi.X == 0 || _props.Dpi.Y == 0) _props.Dpi = new(96, 96);
            _colors = Refs.Of(from.ColorContext);
            PixelSize = size;
            if (from.Options.HasFlag(BitmapOptions.CpuRead)) _tex = Card.It.Desk(size.Width, size.Height, f);
            else
            {
                _tex = Card.It.Canvas(size.Width, size.Height, f);
                if (data == null) Card.It.Clear(_tex, default); else Card.It.Write(_tex, 0, 0, size.Width, size.Height, data, stride);
            }
            Stamp = Step.Mark();
        }
        protected override void Free() { _whole?.Let(); _tex?.Let(); _colors?.Dispose(); }
        public long Stamp { get; private set; }
        internal void Changed() => Stamp = Step.Mark();
        public Area Whole => new(0, 0, PixelSize.Width, PixelSize.Height);
        public Seen See() => new(_tex.Hold(), Whole, 0, 0);
        // (what such a picture has as alpha says nothing)
        internal override Node Core(long pass)
        {
            if (_props.PixelFormat.AlphaMode != AlphaMode.Ignore) return this;
            if (_whole == null) { _whole = Run.Of(new Programs.Full(), 0, new Sheet(See())); ((Run)_whole).In[0].Let(); }
            _whole = Same(_whole);
            return _whole;
        }
        long _seen;
        Node Same(Node made) { if (_seen != Stamp) { _seen = Stamp; ((Step)made).Stamp = Step.Mark(); } return made; }
        public override SizeInt32 PixelSize { get; }
        public SizeFloat Size => new(PixelSize.Width * 96 / Dpi.X, PixelSize.Height * 96 / Dpi.Y);
        public override DevicePixelFormat PixelFormat => _props.PixelFormat;
        public Vector2Float Dpi => _props.Dpi;
        public BitmapOptions Options => _props.Options;
        public IDeviceColorContext ColorContext => Refs.Of(_colors);
        public override void CopyFromBitmap(Point2Int32? to, IDeviceBitmap bitmap, in RectInt32? from = null) => Take(to, ((OwnBitmap)Of(bitmap)).Tex, from);
        public void CopyFromDeviceContext(Point2Int32? to, IDeviceContext context, in RectInt32? from = null) { using var target = ((OwnContext)context).GetTarget(); Take(to, ((OwnBitmap)Of(target)).Tex, from); }
        void Take(Point2Int32? to, Tex other, RectInt32? from)
        {
            var (x, y) = (to?.X ?? 0, to?.Y ?? 0); var r = from ?? new RectInt32(0, 0, other.W, other.H);
            if (other.F != _tex.F) throw Lack.Of($"copying {other.F} to {_tex.F}");
            Card.It.Copy(_tex, x, y, other, r.X, r.Y, Math.Min(r.Width, PixelSize.Width - x), Math.Min(r.Height, PixelSize.Height - y));
            Changed();
        }
        public override void CopyFromMemory(in RectInt32? to, void* data, int stride)
        {
            var r = to ?? new RectInt32(0, 0, PixelSize.Width, PixelSize.Height);
            Card.It.Write(_tex, r.X, r.Y, r.Width, r.Height, data, stride);
            Changed();
        }
        public override MappedRect Map(MapOptions options) => Card.It.Open(_tex);
        public override void Unmap() => Card.It.Close(_tex);
    }

    // ------------------------------------------------------------------------------------------------ brushes
    sealed unsafe class Stops : Native, IGradientStopCollection
    {
        internal Stops(ReadOnlySpan<GradientStop> all, GradientStopGamma gamma, ExtendMode mode, DeviceColorSpace before, DeviceColorSpace after, BufferPrecision precision, ColorInterpolationMode how) : base(null)
        {
            GradientStops = all.ToArray().OrderBy(s => s.Position).ToArray(); ColorInterpolationGamma = gamma; ExtendMode = mode; PreInterpolationSpace = before; PostInterpolationSpace = after; BufferPrecision = precision; ColorInterpolationMode = how;
        }
        protected override void Free() { _tex?.Let(); _tex = null; }
        public IDirect2DFactory Factory => Gpu.It.Factory;
        public GradientStopGamma ColorInterpolationGamma { get; }
        public ExtendMode ExtendMode { get; }
        public DeviceColorSpace PreInterpolationSpace { get; }
        public DeviceColorSpace PostInterpolationSpace { get; }
        public BufferPrecision BufferPrecision { get; }
        public ColorInterpolationMode ColorInterpolationMode { get; }
        public IReadOnlyList<GradientStop> GradientStops { get; }
        public IReadOnlyList<GradientStop> GammaTransformedGradientStops => GradientStops;
        Tex _tex;
        internal (Tex, int, int, int, int) Table()
        {
            if (_tex == null || _tex.Of != Card.It)
            {
                int n = Math.Max(1, GradientStops.Count);
                var t = new ColorRgba128Float[2 * n];
                for (int i = 0; i < GradientStops.Count; i++) { t[i] = GradientStops[i].Color; t[n + i] = new(GradientStops[i].Position, 0, 0, 0); }
                fixed (void* p = t) _tex = Card.It.Table(n, 2, DxgiFormat.R32G32B32A32_Float, p, n * 16);
            }
            return (_tex.Hold(), 0, 3, 3, 3);
        }
    }

    sealed unsafe class OwnBrush : Native, ISolidColorBrush, ILinearGradientBrush, IRadialGradientBrush, IBitmapBrush, IImageBrush
    {
        internal enum Kind { Solid, Line, Round, Picture }
        internal readonly Kind What;
        public float Opacity { get; set; } = 1;
        public Matrix3x2Float Transform { get; set; } = Matrix3x2Float.Identity;
        public ColorRgba128Float Color { get; set; }
        public Point2Float StartPoint { get; set; }
        public Point2Float EndPoint { get; set; }
        public Point2Float Center { get; set; }
        public Point2Float GradientOriginOffset { get; set; }
        public float RadiusX { get; set; }
        public float RadiusY { get; set; }
        public ExtendMode ExtendModeX { get; set; }
        public ExtendMode ExtendModeY { get; set; }
        public InterpolationMode InterpolationMode { get; set; }
        RectFloat? _part;
        internal Stops Stops;
        Node _image;
        internal OwnBrush(Kind what, in BrushProperties? p, Stops stops = null, Node image = null) : base(null)
        {
            What = what; Stops = stops; _image = image;
            if (p is { } q) { Opacity = q.Opacity; if (q.Transform != default) Transform = q.Transform; }
            stops?.Hold(); image?.Hold();
        }
        protected override void Free() { Stops?.Let(); _image?.Let(); }
        public IDirect2DFactory Factory => Gpu.It.Factory;
        public IGradientStopCollection GradientStopCollection => Refs.Of(Stops);
        public IDeviceBitmap GetBitmap() => (IDeviceBitmap)Refs.Of(_image);
        public void SetBitmap(IDeviceBitmap bitmap) => SetImage(bitmap);
        public IDeviceImage GetImage() => Refs.Of(_image);
        public void SetImage(IDeviceImage image) { var n = Node.Of(image); n?.Hold(); _image?.Let(); _image = n; }
        public RectFloat SourceRectangle { get => _part ?? default; set => _part = value; }
        // (what was recorded keeps the brush as it was then)
        internal OwnBrush Same() => new(What, new BrushProperties(Opacity, Transform), Stops, _image)
        { Color = Color, StartPoint = StartPoint, EndPoint = EndPoint, Center = Center, GradientOriginOffset = GradientOriginOffset, RadiusX = RadiusX, RadiusY = RadiusY, ExtendModeX = ExtendModeX, ExtendModeY = ExtendModeY, InterpolationMode = InterpolationMode, _part = _part };
        internal float4 Full => new(Color.R * Color.A * Opacity, Color.G * Color.A * Opacity, Color.B * Color.A * Opacity, Color.A * Opacity);

        // The brush as an endless picture, seen through ``world``.
        internal Node Everywhere(in Matrix3x2Float world)
        {
            if (What == Kind.Solid) return Run.Of(new Programs.Filled(Full), -1);
            var m = Transform * world;
            if (!m.HasInverse) return Run.Of(new Programs.Filled(default), -1);
            var i = m.Inverse;
            float3 a = new(i.M11, i.M21, i.OffsetX), b = new(i.M12, i.M22, i.OffsetY);
            if (What == Kind.Picture)
            {
                // (the part of an image that is taken begins where the brush does)
                if (_part is { } q) { a.Z += q.X; b.Z += q.Y; }
                var box = _part is { } p ? new EdgesF(p) : new EdgesF(new Work(Node.NextPass()).Done(w => w.Box(_image)).Rect);
                return OwnEffects.Spread(_image, a, b, new(0, 0, 1), InterpolationMode, ExtendModeX, ExtendModeY, box, Opacity, 0);
            }
            bool before = Stops.PreInterpolationSpace == DeviceColorSpace.ScRgb, after = Stops.PostInterpolationSpace == DeviceColorSpace.ScRgb;
            int light = Stops.ColorInterpolationGamma == GradientStopGamma.Linear ? 1 : before == after ? 0 : after ? 2 : 3;
            var all = Stops.GradientStops; bool steps = Stops.ExtendMode == ExtendMode.Wrap;
            for (int k = 1; k < all.Count; k++) steps |= all[k].Position - all[k - 1].Position < 0.002f;
            var (from, to) = What == Kind.Line ? (StartPoint, EndPoint) : (new Point2Float(Center.X, Center.Y), new Point2Float(Center.X + GradientOriginOffset.X, Center.Y + GradientOriginOffset.Y));
            return Run.Of(new Programs.Gradient(What == Kind.Line ? 0 : 1, a, b, new(from.X, from.Y, to.X, to.Y), new(RadiusX, RadiusY), Stops.GradientStops.Count, (int)Stops.ExtendMode, light, Stops.ColorInterpolationMode == ColorInterpolationMode.Premultiplied ? 1 : 0, Opacity, steps ? 1 : 0), -1, new[] { Stops.Table() });
        }
    }

    // ------------------------------------------------------------------------------------------------ a recorded drawing
    sealed unsafe class Tape : Step, ICommandList
    {
        internal readonly List<Action<OwnContext>> Acts = new();
        readonly List<Native> _held = new();
        internal T Keep<T>(T it) where T : Native { if (it != null) { it.Hold(); _held.Add(it); } return it; }
        protected override void Free() { base.Free(); foreach (var h in _held) h.Let(); _held.Clear(); Acts.Clear(); }
        public void Close() { }
        Area _box; long _boxFor = -1;
        internal override Area Out(Area[] of)
        {
            if (_boxFor == Stamp) return _box;
            using var on = new OwnContext(null, 0, 0, Area.All) { Measured = Area.None };
            on.Play(this);
            _boxFor = Stamp;
            return _box = on.Measured.Value;
        }
        internal override void Need(Area want, Area[] of, Area[] need) { }
        internal override Seen Make(Area want, Seen[] from)
        {
            var to = Card.It.Canvas(want.W, want.H, Fine(want));
            Card.It.Clear(to, default);
            using (var on = new OwnContext(to, want.L, want.T, want)) on.Play(this);
            return new(to, want, want.L, want.T);
        }
    }

    // The same drawn again at another size or turned: as sharp as if it had been drawn so.
    sealed unsafe class Replay : Step
    {
        readonly Tape _tape; readonly Matrix3x2Float _m; long _for = -1; Area _box;
        internal Replay(Tape tape, in Matrix3x2Float m) : base() { _tape = tape; tape.Hold(); _m = m; Stamp = tape.Stamp; }
        protected override void Free() { _tape.Let(); base.Free(); }
        internal override Area Out(Area[] of)
        {
            if (_for == _tape.Stamp) return _box;
            using var on = new OwnContext(null, 0, 0, Area.All) { Measured = Area.None, Transform = _m };
            on.Play(_tape);
            _for = _tape.Stamp;
            return _box = on.Measured.Value;
        }
        internal override void Need(Area want, Area[] of, Area[] need) { }
        internal override Seen Make(Area want, Seen[] from)
        {
            var to = Card.It.Canvas(want.W, want.H, Fine(want));
            Card.It.Clear(to, default);
            using (var on = new OwnContext(to, want.L, want.T, want) { Transform = _m }) on.Play(_tape);
            return new(to, want, want.L, want.T);
        }
    }

    // ------------------------------------------------------------------------------------------------ what plugins draw with
    sealed unsafe partial class OwnContext : Context, ICompatibleDeviceContext
    {
        struct State
        {
            public Matrix3x2Float World; public AntialiasMode Anti; public TextAntialiasMode Text; public PrimitiveBlend Mix; public UnitMode Unit; public Vector2Float Dpi;
            public readonly Matrix3x2Float Now => Unit == UnitMode.Dips && (Dpi.X != 96 || Dpi.Y != 96) ? World * Matrix3x2Float.Scaling(Dpi.X / 96, Dpi.Y / 96) : World;
        }
        State _s = new() { World = Matrix3x2Float.Identity, Unit = UnitMode.Pixels, Dpi = new(96, 96) };
        Matrix3x2Float _under = Matrix3x2Float.Identity;
        // where it goes: a texture whose first pixel lies at a place, or a recorded drawing
        sealed class Board { internal Tex Tex; internal long X, Y; internal Area Area; internal LayerParameters Layer; internal Matrix3x2Float World; internal int Clips; }
        Board _board;
        Tape _tape;
        readonly Stack<Board> _boards = new();
        readonly List<EdgesF> _clips = new();
        // (only to know how far a drawing reaches)
        internal Area? Measured;
        // (of the sprite that is drawn now, GpuMore.cs: its colour, and whether what lies around its part of the picture stays out)
        float4? _tint; bool _within;

        internal OwnContext() : base(null) => Use(false);
        internal OwnContext(Tex to, long x, long y, Area area) : base(null) => _board = new() { Tex = to?.Hold(), X = x, Y = y, Area = area };
        protected override void Free() { Leave(); base.Free(); }
        void Leave() { while (_boards.Count > 0) { _board?.Tex?.Let(); _board = _boards.Pop(); } _board?.Tex?.Let(); _board = null; _clips.Clear(); }

        Matrix3x2Float Now => _s.Now * _under;
        internal void Play(Tape tape)
        {
            var (s, u) = (_s, _under);
            _under = _s.Now * _under;
            foreach (var act in tape.Acts) act(this);
            _s = s; _under = u;
        }
        // (the state goes with each thing that is recorded: who plays it back later has another one)
        bool Taped(Action<OwnContext> act)
        {
            if (_tape == null) return false;
            var s = _s;
            _tape.Acts.Add(on => { on._s = s; act(on); });
            _tape.Stamp = Step.Mark();
            return true;
        }
        OwnBrush Kept(IDeviceBrush brush) { if (brush == null) return null; var b = ((OwnBrush)brush).Same(); _tape.Keep(b); b.Let(); return b; }

        // ---- what it is like
        public int MaximumBitmapSize => 16384;
        public override SizeInt32 PixelSize => Goal is OwnBitmap b ? b.PixelSize : default;
        public SizeFloat Size => Goal is OwnBitmap b ? b.Size : default;
        public override DevicePixelFormat PixelFormat => Goal is OwnBitmap b ? b.PixelFormat : default;
        public Vector2Float Dpi { get => _s.Dpi; set => _s.Dpi = value.X <= 0 || value.Y <= 0 ? new(96, 96) : value; }
        public AntialiasMode AntialiasMode { get => _s.Anti; set => _s.Anti = value; }
        public TextAntialiasMode TextAntialiasMode { get => _s.Text; set => _s.Text = value; }
        public PrimitiveBlend PrimitiveBlend { get => _s.Mix; set => _s.Mix = value; }
        public UnitMode UnitMode { get => _s.Unit; set => _s.Unit = value; }
        public override Matrix3x2Float Transform { get => _s.World; set => _s.World = value; }
        public BufferPrecision EffectBufferPrecision { get; set; } = BufferPrecision.Float32;
        public SizeInt32 EffectTileSize { get; set; }
        public bool IsDxgiFormatSupported(DxgiFormat format) => format is DxgiFormat.R32G32B32A32_Float or DxgiFormat.R16G16B16A16_Float or DxgiFormat.R16G16B16A16_UNorm or DxgiFormat.B8G8R8A8_UNorm or DxgiFormat.R8G8B8A8_UNorm or DxgiFormat.A8_UNorm;
        public override bool IsBufferPrecisionSupported(BufferPrecision precision) => true;
        public bool IsSupported(in DeviceContextProperties properties) => true;
        ITextRenderingParameters _text;
        public ITextRenderingParameters GetTextRenderingParameters() => _text;
        public void SetTextRenderingParameters(ITextRenderingParameters parameters) => _text = parameters;
        public void SaveDrawingState(IDrawingStateBlock block) => ((StateBox)block).Description = new() { AntialiasMode = _s.Anti, TextAntialiasMode = _s.Text, Transform = _s.World, PrimitiveBlend = _s.Mix, UnitMode = _s.Unit };
        public void RestoreDrawingState(IDrawingStateBlock block) { var d = ((StateBox)block).Description; _s.Anti = d.AntialiasMode; _s.Text = d.TextAntialiasMode; _s.World = d.Transform; _s.Mix = d.PrimitiveBlend; _s.Unit = d.UnitMode; }

        public IDeviceImage GetTarget() { Goal?.Hold(); return Goal; }
        public override void SetTarget(IDeviceImage target)
        {
            var node = Node.Of(target);
            node?.Hold(); Goal?.Let(); Goal = node;
            Leave();
            _tape = node as Tape;
            if (node is OwnBitmap b) _board = new() { Tex = b.Tex.Hold(), Area = b.Whole };
            else if (node != null && _tape == null) throw new ArgumentException("This cannot be drawn on");
        }
        public override void BeginDraw() => Open++;
        public override void EndDraw() { Open--; Flush(); (Goal as OwnBitmap)?.Changed(); Ended?.Invoke(); }
        public void Flush() => Card.It.Go();

        // ---- making things
        public override IDeviceBitmap CreateBitmap(SizeInt32 size, void* data, int stride, in BitmapProperties from) => new OwnBitmap(size, data, stride, from);
        public override ICommandList CreateCommandList() => new Tape();
        public override IDeviceEffect CreateEffect(in DeviceEffectID id) => (IDeviceEffect)Told.Of(id.Guid) ?? OwnEffect.Of(id) ?? throw new Direct2D1Exception($"There is no effect {id.Guid}", unchecked((int)0x88990028));
        public override ILookupTable3D CreateLookupTable3D(BufferPrecision precision, int extentX, int extentY, int extentZ, ExtentPtr<byte> data, uint rowStride, uint planeStride) => new CubeTable(precision, extentX, extentY, extentZ, data.Ptr, rowStride, planeStride);
        public IDeviceLayer CreateLayer(SizeFloat? size = null) => new LayerBox(size ?? default);
        public ISolidColorBrush CreateSolidColorBrush(ColorRgba128Float color, in BrushProperties? properties = null) => new OwnBrush(OwnBrush.Kind.Solid, properties) { Color = color };
        public IGradientStopCollection CreateGradientStopCollection(ReadOnlySpan<GradientStop> stops, GradientStopGamma gamma = GradientStopGamma.Srgb, ExtendMode mode = ExtendMode.Clamp) => new Stops(Tame(stops), gamma, mode, DeviceColorSpace.Srgb, DeviceColorSpace.Srgb, BufferPrecision.Float32, ColorInterpolationMode.Straight);
        public IGradientStopCollection CreateGradientStopCollection(ReadOnlySpan<GradientStop> stops, DeviceColorSpace before, DeviceColorSpace after, BufferPrecision precision = BufferPrecision.Float32, ExtendMode mode = ExtendMode.Clamp, ColorInterpolationMode how = ColorInterpolationMode.Straight) => new Stops(stops, GradientStopGamma.Srgb, mode, before, after, precision, how);
        static GradientStop[] Tame(ReadOnlySpan<GradientStop> all) { static float One(float v) => Math.Clamp(v, 0, 1); var made = all.ToArray(); for (int i = 0; i < made.Length; i++) { var c = made[i].Color; made[i].Color = new(One(c.R), One(c.G), One(c.B), One(c.A)); } return made; }
        public ILinearGradientBrush CreateLinearGradientBrush(in LinearGradientBrushProperties of, in BrushProperties? properties, IGradientStopCollection stops) => new OwnBrush(OwnBrush.Kind.Line, properties, (Stops)stops) { StartPoint = of.StartPoint, EndPoint = of.EndPoint };
        public IRadialGradientBrush CreateRadialGradientBrush(in RadialGradientBrushProperties of, in BrushProperties? properties, IGradientStopCollection stops) => new OwnBrush(OwnBrush.Kind.Round, properties, (Stops)stops) { Center = of.Center, GradientOriginOffset = of.GradientOriginOffset, RadiusX = of.RadiusX, RadiusY = of.RadiusY };
        public IBitmapBrush CreateBitmapBrush(IDeviceBitmap bitmap, in BitmapBrushProperties? of = null, in BrushProperties? properties = null) => new OwnBrush(OwnBrush.Kind.Picture, properties, null, Node.Of(bitmap)) { ExtendModeX = of?.ExtendModeX ?? 0, ExtendModeY = of?.ExtendModeY ?? 0, InterpolationMode = of?.InterpolationMode ?? InterpolationMode.Linear };
        public IImageBrush CreateImageBrush(IDeviceImage image, in ImageBrushProperties of, in BrushProperties? properties = null) => new OwnBrush(OwnBrush.Kind.Picture, properties, null, Node.Of(image)) { ExtendModeX = of.ExtendModeX, ExtendModeY = of.ExtendModeY, InterpolationMode = of.InterpolationMode, SourceRectangle = of.SourceRectangle };
        protected override ColorContext Colors(DeviceColorSpace space, ReadOnlySpan<byte> bytes, Profile profile) => new(space, bytes.ToArray()) { Profile = profile };
        public IGeometryRealization CreateFilledGeometryRealization(IGeometry geometry, float? fine = null) => new Ready2((Shape)geometry, null, 0, null);
        public IGeometryRealization CreateStrokedGeometryRealization(IGeometry geometry, float width = 1, IStrokeStyle style = null, float? fine = null) => new Ready2((Shape)geometry, this, width, style);
        sealed class Ready2 : Native, IGeometryRealization
        {
            internal readonly Shape It; internal readonly float Width; internal readonly IStrokeStyle Style; internal readonly bool Pen;
            internal Ready2(Shape it, OwnContext pen, float width, IStrokeStyle style) : base(null) { It = it; it.Hold(); Pen = pen != null; Width = width; Style = style; }
            protected override void Free() => It.Let();
            public IDirect2DFactory Factory => Gpu.It.Factory;
        }
        public void DrawGeometryRealization(IGeometryRealization of, IDeviceBrush brush) { var r = (Ready2)of; if (r.Pen) DrawGeometry(r.It, brush, r.Width, r.Style); else FillGeometry(r.It, brush); }

        // ---- laying something on what is there
        Area Free_ { get { var a = Measured != null ? Area.All : _board?.Area ?? Area.None; foreach (var c in _clips) a = a.And(Area.Around(c)); return a; } }
        static bool Whole(EdgesF e) => MathF.Round(e.Left) == e.Left && MathF.Round(e.Top) == e.Top && MathF.Round(e.Right) == e.Right && MathF.Round(e.Bottom) == e.Bottom;
        // ``what``: in the pixels of what is drawn on. (It is let go of here.)
        void Lay(Node what, Area reach, Ink2 ink)
        {
            try
            {
                var all = Free_;
                bool wide = ink is Ink2.Copy or Ink2.In or Ink2.InUnder or Ink2.Out or Ink2.AtopUnder;
                var area = wide ? all : reach.And(all);
                if (Measured is { } m) { Measured = m.Or(wide && ink != Ink2.Copy ? all : reach.And(all)); return; }
                if (area.Empty || _board == null) return;
                // (what was cut off before a layer began is cut off when the layer ends)
                var soft = _clips.Skip(_board.Clips).Where(c => !Whole(c)).ToArray();
                if (soft.Length > 0 && ink is Ink2.Copy or Ink2.In or Ink2.InUnder or Ink2.Out or Ink2.AtopUnder or Ink2.Least or Ink2.Instead)
                {
                    var was = There(area);
                    new Work(NextPass()).Done(w => { w.Onto(what, area, _board.Tex, _board.X, _board.Y, ink); return 0; });
                    Node much = Run.Of(new Programs.Filled(new(1, 1, 1, 1)), -1);
                    foreach (var c in soft) much = Then(much, n => Run.Of(new Programs.Within(new(c.Left, c.Top, c.Right, c.Bottom)), 0, n));
                    var both = Run.Of(new Programs.Swapped(), -1, was, There(area), much); var of = both.In.ToArray(); foreach (var n in of) n.Let();
                    try { new Work(NextPass()).Done(w => { w.Onto(both, area, _board.Tex, _board.X, _board.Y, Ink2.Instead); return 0; }); } finally { both.Let(); }
                    return;
                }
                foreach (var c in soft) what = Then(what, n => Run.Of(new Programs.Within(new(c.Left, c.Top, c.Right, c.Bottom)), 0, n));
                new Work(NextPass()).Done(w => { w.Onto(what, area, _board.Tex, _board.X, _board.Y, ink); return 0; });
            }
            finally { what.Let(); }
        }
        static long NextPass() => Node.NextPass();
        static Node Then(Node of, Func<Node, Node> next) { var made = next(of); of.Let(); return made; }
        static Node Then(Node a, Node b, Func<Node, Node, Node> next) { var made = next(a, b); a.Let(); b.Let(); return made; }
        // What is there now, as a picture.
        Node There(Area a)
        {
            var copy = Card.It.Canvas(a.W, a.H, _board.Tex.F);
            Card.It.Copy(copy, 0, 0, _board.Tex, (int)(a.L - _board.X), (int)(a.T - _board.Y), (int)a.W, (int)a.H);
            return new Sheet(new(copy, a, a.L, a.T));
        }
        static Ink2 Of(CompositeMode m) => m switch
        {
            CompositeMode.DestinationOver => Ink2.Under, CompositeMode.SourceIn => Ink2.In, CompositeMode.DestinationIn => Ink2.InUnder, CompositeMode.SourceOut => Ink2.Out, CompositeMode.DestinationOut => Ink2.OutUnder,
            CompositeMode.SourceAtop => Ink2.Atop, CompositeMode.DestinationAtop => Ink2.AtopUnder, CompositeMode.Xor => Ink2.Xor, CompositeMode.Plus => Ink2.Plus, CompositeMode.SourceCopy or CompositeMode.BoundedSourceCopy => Ink2.Copy, _ => Ink2.Over,
        };

        public void Clear(in ColorRgba128Float? color = null)
        {
            var c = color ?? default;
            if (Taped(on => on.Clear(c))) return;
            if (Measured != null) { Measured = Free_; return; }
            bool ignore = Goal is OwnBitmap { PixelFormat.AlphaMode: AlphaMode.Ignore } && _boards.Count == 0;
            Lay(Run.Of(new Programs.Filled(ignore ? new(c.R, c.G, c.B, 1) : new(c.R * c.A, c.G * c.A, c.B * c.A, c.A)), -1), Area.All, Ink2.Copy);
        }

        // ---- pictures
        // ``of`` where ``m`` puts it: as it is when that is whole pixels, else pixel by pixel and soft at its edges.
        static Node Placed(Node of, in Matrix3x2Float m, InterpolationMode how, out Area reach, EdgesF? part = null)
        {
            Node made;
            if (!m.HasInverse) made = new Cut(of, Area.None);
            else if (m.IsIntegerTranslation)
            {
                if (part is { } p) made = new Cut(of, Area.Around(p)); else { of.Hold(); made = of; }
                var (x, y) = ((long)m.OffsetX, (long)m.OffsetY);
                if (!m.IsIdentity) made = Then(made, n => new Shift(n, x, y));
            }
            else if (of is Tape tape) made = new Replay(tape, m);
            else made = OwnEffects.Moved(of, OwnEffects.Flat(m), 0, how, false);
            reach = new Work(NextPass()).Done(w => w.Box(made));
            return made;
        }
        // The rectangle ``r`` after ``m``: how much of each pixel it covers. (None when nobody wants to see it.)
        Node Frame(RectFloat r, in Matrix3x2Float m, out Area reach)
        {
            bool hard = _s.Anti == AntialiasMode.Aliased;
            if (!m.IsRectilinear)
            {
                var all = new RectShape(r).Loops(m);
                reach = Area.Around(Lines.Bounds(all)).Grow(1, 1).And(Free_);
                return reach.Empty || Measured != null ? null : Lines.Mask(all, false, reach, hard);
            }
            var e = Area.Bounds(r, m);
            if (hard) e = new() { Left = MathF.Ceiling(e.Left - 0.5f), Top = MathF.Ceiling(e.Top - 0.5f), Right = MathF.Ceiling(e.Right - 0.5f), Bottom = MathF.Ceiling(e.Bottom - 0.5f) };
            var a = reach = Area.Around(e);
            return a.Empty || Measured != null ? null : Run.Of(new Programs.Box(new(e.Left, e.Top, e.Right, e.Bottom)), -1).With(reach: _ => a);
        }
        static Node Endless(Node of) => OwnEffects.Edged(of, ExtendMode.Clamp, ExtendMode.Clamp);
        public override void DrawImage(IDeviceImage image, Point2Float? to = null, in RectFloat? part = null, InterpolationMode how = InterpolationMode.Linear, CompositeMode mode = CompositeMode.SourceOver)
        {
            var node = Node.Of(image); var at = to ?? default; var p = part;
            if (node == null) return;
            if (_tape != null) { var t = _tape; t.Keep(node); Taped(on => on.DrawImage(image, at, p, how, mode)); return; }
            var m = Matrix3x2Float.Translation(at.X - (p?.X ?? 0), at.Y - (p?.Y ?? 0)) * Now;
            var made = Seen(node, m, p, how, out var reach);
            if (made == null) { if (Measured is { } far) Measured = far.Or(reach.And(Free_)); return; }
            if (mode == CompositeMode.MaskInvert) { Mix(made, reach, (a, b) => Run.Of(new Programs.Inverted(), -1, a, b)); return; }
            // (bounded by the part, when one is given)
            if (mode == CompositeMode.BoundedSourceCopy && p != null) { reach = reach.And(Free_); if (Measured == null && !reach.Empty) made = new Cut2(made, reach); Lay(made, reach, Ink2.Instead); return; }
            Lay(made, reach, Of(mode));
        }
        // (A part of a picture is a rectangle with sharp edges: what lies beside it in the picture shines through at the edges when it is drawn larger.)
        Node Seen(Node of, in Matrix3x2Float m, RectFloat? part, InterpolationMode how, out Area reach)
        {
            if (part is not { } p || m.IsIntegerTranslation && Whole(new EdgesF(p))) return Placed(of, m, how, out reach, part is { } q ? new EdgesF(q) : null);
            var mask = Frame(p, m, out reach);
            return mask == null ? null : Then(Placed(of, m, how, out _), mask, (c, n) => Run.Of(new Programs.Masked2(0), -1, c, n).With(reach: all => all[1]));
        }
        void Mix(Node what, Area reach, Func<Node, Node, Node> how)
        {
            var a = reach.And(Free_);
            if (Measured != null || a.Empty || _board == null) { Lay(what, reach, Ink2.Over); return; }
            Lay(new Cut2(Then(There(a), what, how), a), a, Ink2.Instead);
        }
        // (a part of a picture that replaces only what it covers itself)
        sealed class Cut2 : Step
        {
            readonly Area _part;
            internal Cut2(Node of, Area part) : base(of) { _part = part; of.Let(); }
            internal override Area Out(Area[] of) => _part;
            internal override void Need(Area want, Area[] of, Area[] need) => need[0] = want;
            internal override Seen Make(Area want, Seen[] from) => from[0].Part(want);
        }
        public void BlendImage(IDeviceImage image, BlendMode mode, Point2Float? to = null, in RectFloat? part = null, InterpolationMode how = InterpolationMode.Linear)
        {
            var node = Node.Of(image); var at = to ?? default; var p = part;
            if (node == null) return;
            if (_tape != null) { _tape.Keep(node); Taped(on => on.BlendImage(image, mode, at, p, how)); return; }
            var m = Matrix3x2Float.Translation(at.X - (p?.X ?? 0), at.Y - (p?.Y ?? 0)) * Now;
            var made = Seen(node, m, p, how, out var reach);
            if (made == null) { if (Measured is { } far) Measured = far.Or(reach.And(Free_)); return; }
            Mix(made, reach, (a, b) => OwnEffects.Blended((int)mode, a, b));
        }
        public void DrawBitmap(IDeviceBitmap bitmap, in RectFloat? to = null, float opacity = 1, InterpolationMode how = InterpolationMode.Linear, in RectFloat? from = null, in Matrix4x4Float? perspective = null)
        {
            var (t, f, v) = (to, from, perspective);
            if (_tape != null) { _tape.Keep(Node.Of(bitmap)); Taped(on => on.DrawBitmap(bitmap, t, opacity, how, f, v)); return; }
            var b = bitmap.Size; var s = f ?? new RectFloat(0, 0, b.Width, b.Height); var d = t ?? new RectFloat(0, 0, s.Width, s.Height);
            // (only what there is of the picture, stretched to the whole place)
            { float l = MathF.Max(s.X, 0), u = MathF.Max(s.Y, 0); s = new(l, u, MathF.Min(s.X + s.Width, b.Width) - l, MathF.Min(s.Y + s.Height, b.Height) - u); }
            if (s.Width <= 0 || s.Height <= 0 || d.Width == 0 || d.Height == 0) return;
            var fit = Matrix3x2Float.Translation(-s.X, -s.Y) * Matrix3x2Float.Scaling(d.Width / s.Width, d.Height / s.Height) * Matrix3x2Float.Translation(d.X, d.Y);
            if (v is { } h)
            {
                var all = (Matrix4x4)h * (Matrix4x4)(Matrix4x4Float)Now;
                all = (Matrix4x4)(Matrix4x4Float)fit * all;
                var ends = new[] { new Vector4(s.X, s.Y, 0, 1), new(s.X + s.Width, s.Y, 0, 1), new(s.X + s.Width, s.Y + s.Height, 0, 1), new(s.X, s.Y + s.Height, 0, 1) }.Select(p => Vector4.Transform(p, all)).ToArray();
                if (ends.Any(p => p.W <= 1e-3f)) { Lay(OwnEffects.Turned(Node.Of(bitmap), all, how, new EdgesF(s), opacity, 2, out var far), far, Ink()); return; }
                var loop = new[] { ends.Select(p => new Vector2(p.X / p.W, p.Y / p.W)).ToArray() };
                var place = Area.Around(Lines.Bounds(loop)).Grow(1, 1).And(Free_);
                if (Measured is { } had) { Measured = had.Or(place); return; }
                if (place.Empty || _board == null) return;
                var seen = OwnEffects.Endless(Node.Of(bitmap), all, how, new EdgesF(new RectFloat(0, 0, b.Width, b.Height)));
                Pour(Lines.Mask(loop, false, place, _s.Anti == AntialiasMode.Aliased), place, opacity == 1 ? seen : Then(seen, n => Run.Of(new Programs.Times(opacity), -1, n)));
                return;
            }
            var m = fit * Now;
            if (!m.HasInverse) return;
            var mask = Frame(s, m, out var reach);
            if (mask == null) { if (Measured is { } w) Measured = w.Or(reach.And(Free_)); return; }
            var whole = Node.Of(bitmap);
            var made = Then(_within ? Then(new Cut(whole, Area.Around(s)), Endless) : Endless(whole), n => Placed(n, m, how, out _));
            if (_tint is { } c) made = Then(made, n => Run.Of(new Programs.Tinted(c), -1, n));
            Pour(mask, reach, opacity == 1 ? made : Then(made, n => Run.Of(new Programs.Times(opacity), -1, n)));
        }
        Ink2 Ink() => _s.Mix switch { PrimitiveBlend.Add => Ink2.Plus, PrimitiveBlend.Min => Ink2.Least, PrimitiveBlend.Max => Ink2.Most, _ => Ink2.Over };

        // ---- shapes
        void Pour(Node mask, Area reach, OwnBrush brush, OwnBrush opacity)
        {
            if (brush.What == OwnBrush.Kind.Solid && opacity == null && _s.Mix is not (PrimitiveBlend.Copy or PrimitiveBlend.Min)) { Lay(Then(mask, m => Run.Of(new Programs.Covered(brush.Full), -1, m)), reach, Ink()); return; }
            var color = brush.Everywhere(Now);
            if (opacity != null) color = Then(color, opacity.Everywhere(Now), (c, m) => Run.Of(new Programs.Masked2(3), -1, c, m).With(reach: all => all[0]));
            Pour(mask, reach, color);
        }
        // (both are let go of here)
        void Pour(Node mask, Area reach, Node color)
        {
            if (_s.Mix == PrimitiveBlend.Copy && Measured == null && _board != null)
            {
                // (replaces as much of what was there as the shape covers)
                var a = reach.And(Free_);
                if (a.Empty) { mask.Let(); color.Let(); return; }
                var was = There(a);
                var both = Run.Of(new Programs.Swapped(), -1, was, color, mask); was.Let(); color.Let(); mask.Let();
                Lay(new Cut2(both, a), a, Ink2.Instead);
                return;
            }
            var made = Then(color, mask, (c, m) => Run.Of(new Programs.Masked2(0), -1, c, m).With(wants: (i, want, all) => want, reach: all => all[1]));
            if (_s.Mix == PrimitiveBlend.Min) made = Then(made, n => Run.Of(new Programs.Lifted(), -1, n));
            Lay(made, reach, Ink());
        }
        void Fill(IReadOnlyList<IReadOnlyList<Vector2>> all, bool winding, OwnBrush brush, OwnBrush opacity = null, bool? hard = null, float strong = 0)
        {
            var box = Area.Around(Lines.Bounds(all)).Grow(1, 1);
            var a = box.And(Free_);
            if (Measured is { } m) { Measured = m.Or(a); return; }
            if (a.Empty || _board == null) return;
            Pour(Lines.Mask(all, winding, a, hard ?? _s.Anti == AntialiasMode.Aliased, strong), a, brush, opacity);
        }
        public void FillRectangle(RectFloat r, IDeviceBrush brush)
        {
            if (_tape != null) { var b = Kept(brush); Taped(on => on.FillRectangle(r, b)); return; }
            var mask = Frame(r, Now, out var reach);
            if (mask != null) Pour(mask, reach, (OwnBrush)brush, null);
            else if (Measured is { } m) Measured = m.Or(reach.And(Free_));
        }
        public void FillGeometry(IGeometry geometry, IDeviceBrush brush, IDeviceBrush opacity = null)
        {
            var g = (Shape)geometry;
            if (_tape != null) { _tape.Keep(g); var (b, o) = (Kept(brush), Kept(opacity)); Taped(on => on.FillGeometry(g, b, o)); return; }
            Fill(g.Loops(Now, Fine), g.Winding, (OwnBrush)brush, (OwnBrush)opacity);
        }
        public void DrawGeometry(IGeometry geometry, IDeviceBrush brush, float width = 1, IStrokeStyle style = null)
        {
            var g = (Shape)geometry;
            if (_tape != null) { _tape.Keep(g); _tape.Keep((Native)style); var b = Kept(brush); Taped(on => on.DrawGeometry(g, b, width, style)); return; }
            Fill(g.Pen(width, style, Now, Fine), true, (OwnBrush)brush);
        }
        // (how far the straight pieces of a curve may be away from it, in pixels)
        const float Fine = 0.03f;
        void Shaped(Shape s, IDeviceBrush brush) { FillGeometry(s, brush); s.Let(); }
        void Shaped(Shape s, IDeviceBrush brush, float width, IStrokeStyle style) { DrawGeometry(s, brush, width, style); s.Let(); }
        public void DrawLine(Point2Float a, Point2Float b, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) => Shaped(new LineShape(a, b), brush, width, style);
        public void DrawRectangle(RectFloat r, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) => Shaped(new RectShape(r), brush, width, style);
        public void DrawRoundedRectangle(in RoundedRect r, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) => Shaped(new RoundShape(r), brush, width, style);
        public void FillRoundedRectangle(in RoundedRect r, IDeviceBrush brush) => Shaped(new RoundShape(r), brush);
        public void DrawEllipse(Ellipse r, IDeviceBrush brush, float width = 1, IStrokeStyle style = null) => Shaped(new DiscShape(r), brush, width, style);
        public void FillEllipse(Ellipse r, IDeviceBrush brush) => Shaped(new DiscShape(r), brush);
        public void FillOpacityMask(IDeviceBitmap mask, IDeviceBrush brush, in RectFloat? to = null, in RectFloat? from = null)
        {
            var (t, f) = (to, from);
            if (_tape != null) { _tape.Keep(Node.Of(mask)); var b = Kept(brush); Taped(on => on.FillOpacityMask(mask, b, t, f)); return; }
            var size = mask.Size; var s = f ?? new RectFloat(0, 0, size.Width, size.Height); var d = t ?? new RectFloat(0, 0, s.Width, s.Height);
            var fit = Matrix3x2Float.Translation(-s.X, -s.Y) * Matrix3x2Float.Scaling(d.Width / s.Width, d.Height / s.Height) * Matrix3x2Float.Translation(d.X, d.Y);
            var much = Frame(s, fit * Now, out var reach);
            if (much == null) { if (Measured is { } w) Measured = w.Or(reach.And(Free_)); return; }
            var world = fit * Now;
            var color = Then(((OwnBrush)brush).Everywhere(Now), Then(Endless(Node.Of(mask)), n => Placed(n, world, InterpolationMode.Linear, out _)), (c, n) => Run.Of(new Programs.Masked2(3), -1, c, n).With(reach: all => Area.All));
            Pour(much, reach, color);
        }

        // ---- text: the outlines of its letters
        public void DrawTextLayout(Point2Float at, ITextLayout layout, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont)
        {
            using var to = new Outliner { NoSnapping = options.HasFlag(DrawTextOptions.NoSnap), Transform = Now };
            ((TextLayout)layout).Draw(to, at.X, at.Y);
            if (options.HasFlag(DrawTextOptions.Clip)) PushAxisAlignedClip(new(at.X, at.Y, layout.MaxWidth, layout.MaxHeight), AntialiasMode.PerPrimitive);
            foreach (var g in to.Found)
            {
                var s = (Shape)g;
                Letters(s, brush);
                s.Let();
            }
            if (options.HasFlag(DrawTextOptions.Clip)) PopAxisAlignedClip();
        }
        // (Windows draws dark letters stronger and bright ones a little thinner than they are)
        void Letters(Shape s, IDeviceBrush brush)
        {
            if (_tape != null) { _tape.Keep(s); var k = Kept(brush); Taped(on => on.Letters(s, k)); return; }
            var b = (OwnBrush)brush;
            float v = b.What == OwnBrush.Kind.Solid ? Math.Clamp((b.Color.R + b.Color.G + b.Color.B) / 3, 0, 1) : 0;
            bool hard = _s.Text == TextAntialiasMode.Aliased;
            Fill(s.Loops(Now, 0.05f), true, b, null, hard, hard ? 0 : 1.65f - 0.55f * v - 1.31f * v * v);
        }
        public void DrawText(string text, ITextFormat format, RectFloat room, IDeviceBrush brush, DrawTextOptions options = DrawTextOptions.EnableColorFont, TextMeasuringMode measuring = 0)
        {
            using var layout = TextFactory.It.CreateTextLayout(text, format, Math.Max(0, room.Width), Math.Max(0, room.Height));
            DrawTextLayout(new(room.X, room.Y), layout, brush, options);
        }

        // ---- only a part, and layers
        public void PushAxisAlignedClip(RectFloat r, AntialiasMode mode)
        {
            if (Taped(on => on.PushAxisAlignedClip(r, mode))) return;
            var e = Area.Bounds(r, Now);
            if (mode == AntialiasMode.Aliased) e = new() { Left = MathF.Round(e.Left), Top = MathF.Round(e.Top), Right = MathF.Round(e.Right), Bottom = MathF.Round(e.Bottom) };
            _clips.Add(e);
        }
        public void PopAxisAlignedClip() { if (Taped(on => on.PopAxisAlignedClip())) return; if (_clips.Count > 0) _clips.RemoveAt(_clips.Count - 1); }
        public void PushLayer(in LayerParameters l, IDeviceLayer layer = null)
        {
            var p = l;
            if (_tape != null) { _tape.Keep((Native)p.GeometricMask); p.OpacityBrush = Kept(p.OpacityBrush); Taped(on => on.PushLayer(p)); return; }
            var e = new EdgesF(p.ContentBounds);
            var reach = !(MathF.Abs(e.Left) < 1e7f && MathF.Abs(e.Right) < 1e7f && MathF.Abs(e.Top) < 1e7f && MathF.Abs(e.Bottom) < 1e7f) ? Area.All : Area.Around(Area.Bounds(p.ContentBounds, Now));
            if (p.MaskTransform == default) p.MaskTransform = Matrix3x2Float.Identity;
            if (p.GeometricMask is Shape s) reach = reach.And(Area.Around(Lines.Bounds(s.Loops(p.MaskTransform * Now))).Grow(1, 1));
            reach = reach.And(Free_);
            var made = new Board { Area = reach, X = reach.L, Y = reach.T, Layer = p, World = Now, Clips = _clips.Count };
            if (Measured == null && !reach.Empty)
            {
                made.Tex = Card.It.Canvas(reach.W, reach.H, Step.Fine(reach));
                if (p.LayerOptions.HasFlag(LayerOptions.InitializeFromBackground)) { _boards.Push(_board); var old = _board; _board = made; Lay(new Sheet(new(old.Tex.Hold(), old.Area, old.X, old.Y)), reach, Ink2.Copy); _board = _boards.Pop(); }
                else Card.It.Clear(made.Tex, default);
            }
            _boards.Push(_board);
            _board = made;
        }
        public void PopLayer()
        {
            if (Taped(on => on.PopLayer())) return;
            if (_boards.Count == 0) return;
            var l = _board;
            _board = _boards.Pop();
            while (_clips.Count > l.Clips) _clips.RemoveAt(_clips.Count - 1);
            if (l.Tex == null) return;
            var p = l.Layer;
            Node made = new Sheet(new(l.Tex, l.Area, l.X, l.Y));
            var (s, u) = (_s, _under);
            _s.World = Matrix3x2Float.Identity; _s.Unit = UnitMode.Pixels; _under = l.World;
            if (p.LayerOptions.HasFlag(LayerOptions.IgnoreAlpha)) made = Then(made, n => Run.Of(new Programs.Full(), 0, n));
            if (p.Opacity != 1) made = Then(made, n => Run.Of(new Programs.Times(p.Opacity), 0, n));
            if (p.GeometricMask is Shape g) made = Then(made, Lines.Mask(g.Loops(p.MaskTransform * l.World, Fine), g.Winding, l.Area, p.MaskAntialiasMode == AntialiasMode.Aliased), (n, m) => Run.Of(new Programs.Masked2(0), -1, n, m));
            // (the edges of the part it is made for cut it off, too)
            var ends = new EdgesF(p.ContentBounds);
            if (MathF.Max(MathF.Max(MathF.Abs(ends.Left), MathF.Abs(ends.Right)), MathF.Max(MathF.Abs(ends.Top), MathF.Abs(ends.Bottom))) < 1e6f)
            {
                _s.Anti = p.MaskAntialiasMode;
                if (Frame(p.ContentBounds, l.World, out _) is { } frame) made = Then(made, frame, (n, m) => Run.Of(new Programs.Masked2(0), -1, n, m));
            }
            if (p.OpacityBrush is OwnBrush b) made = Then(made, b.Everywhere(l.World), (n, m) => Run.Of(new Programs.Masked2(3), -1, n, m).With(reach: all => all[0]));
            _s = s; _under = u;
            Lay(made, l.Area, Ink2.Over);
        }

        internal override RectFloat Bounds(Node image, long pass) => Wide(new Work(pass).Done(w => w.Box(image)));
        // (what has no end, as Direct2D says it)
        static RectFloat Wide(Area a) { if (a.Empty) return default; const float most = 2147483648f; float l = a.L <= -Area.Far ? -most : a.L, t = a.T <= -Area.Far ? -most : a.T; return new(l, t, (a.R >= Area.Far ? most : a.R) - l, (a.B >= Area.Far ? most : a.B) - t); }
        public RectFloat GetImageLocalBounds(IDeviceImage image) => Bounds(Node.Of(image), NextPass());
        public RectFloat GetImageWorldBounds(IDeviceImage image) => Wide(new Work(NextPass()).Done(w => w.Box(Node.Of(image))).Through(Now));
        public void InvalidateEffectInputRectangle(IDeviceEffect effect, int input, RectFloat rect) { }
        public IReadOnlyList<RectFloat> GetEffectInvalidRectangles(IDeviceEffect effect) => Array.Empty<RectFloat>();
    }
}
