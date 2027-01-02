// What a plugin for the graphics card builds on: GpuEffect, GpuImageEffect (one picture put together from effects), GpuDrawingEffect (draws).
using System;
using System.Collections.Generic;
using Image = System.Drawing.Image;
using System.Linq;
using System.Threading;
using PaintDotNet.ComponentModel;
using PaintDotNet.Direct2D1;
using PaintDotNet.Direct2D1.Effects;
using PaintDotNet.DirectWrite;
using PaintDotNet.Imaging;
using PaintDotNet.IndirectUI;
using PaintDotNet.PropertySystem;
using PaintDotNet.Rendering;

namespace PaintDotNet.Effects.Gpu
{
    public abstract record GpuEffectOptionsFactory : EffectOptionsBase { internal GpuEffectOptionsFactory() { } public static GpuEffectOptions Create() => new(); }
    public record GpuEffectOptions : GpuEffectOptionsFactory, IGpuEffectOptions { public GpuEffectOptions() { } }
    public abstract record GpuImageEffectOptionsFactory : GpuEffectOptions { internal GpuImageEffectOptionsFactory() { } public new static GpuImageEffectOptions Create() => new(); }
    public record GpuImageEffectOptions : GpuImageEffectOptionsFactory, IGpuImageEffectOptions { public GpuImageEffectOptions() { } }
    public abstract record GpuDrawingEffectOptionsFactory : GpuImageEffectOptions { internal GpuDrawingEffectOptionsFactory() { } public new static GpuDrawingEffectOptions Create() => new(); }
    public record GpuDrawingEffectOptions : GpuDrawingEffectOptionsFactory, IGpuDrawingEffectOptions { public GpuDrawingEffectOptions() { } }

    // In which numbers an effect wants to work: as light (linear), or as they are in the picture.
    public abstract class GpuEffectColorContext
    {
        sealed class Kind : GpuEffectColorContext { internal Kind(bool linear) => Linear = linear; }
        internal bool Linear { get; private protected set; }
        public static GpuEffectColorContext WorkingSpaceLinear { get; } = new Kind(true);
        public static GpuEffectColorContext WorkingSpace { get; } = new Kind(false);
        public static GpuEffectColorContext Srgb { get; } = new Kind(false);
        public static GpuEffectColorContext ScRgb { get; } = new Kind(true);
    }

    sealed class GpuRenderInfo : IGpuDrawingEffectRenderInfo
    {
        public GpuEffectRenderingFlags Flags { get; set; }
        public GpuEffectColorContext ColorContext { get; set; } = GpuEffectColorContext.WorkingSpaceLinear;
        public GpuEffectAlphaMode InputAlphaMode { get; set; } = GpuEffectAlphaMode.Premultiplied;
        public GpuEffectAlphaMode OutputAlphaMode { get; set; } = GpuEffectAlphaMode.Premultiplied;
    }

    // The picture, the selection and the colours, as such a plugin asks for them.
    sealed unsafe class GpuAround : RefTrackedObject, IGpuEffectEnvironment2, IGpuEffectDocumentInfo2, IGpuEffectLayerInfo2, IGpuEffectSelectionInfo2
    {
        readonly EffectEnvironmentParameters _of;
        IEffectEnvironment2 Of => _of;
        internal GpuRenderInfo Info = new();
        internal Context On;
        Node _source, _mask;
        IGeometry _shape;
        internal GpuAround(EffectEnvironmentParameters of) => _of = of;
        internal void Forget() { _source?.Let(); _mask?.Let(); _shape?.Dispose(); _source = _mask = null; _shape = null; }
        protected override void Dispose(bool disposing) { }        // (a plugin may let go of what it was only lent)

        public IImagingFactory ImagingFactory => Imaging.Factory.It;
        public IDirect2DFactory Direct2DFactory => Direct2D1.Gpu.It.Factory;
        public IDirectWriteFactory DirectWriteFactory => TextFactory.It;
        int IEffectEnvironment.SourceLayerIndex => 0;
        ColorBgra32 IEffectEnvironment.PrimaryColor => ((IEffectEnvironment)_of).PrimaryColor;
        ColorBgra32 IEffectEnvironment.SecondaryColor => ((IEffectEnvironment)_of).SecondaryColor;
        ManagedColor IEffectEnvironment2.PrimaryColor => Of.PrimaryColor;
        ManagedColor IEffectEnvironment2.SecondaryColor => Of.SecondaryColor;
        float IEffectEnvironment.BrushSize => Of.BrushSize;
        IEffectDocumentInfo IEffectEnvironment.Document => this;
        IEffectSelectionInfo IEffectEnvironment.Selection => this;
        IGpuEffectDocumentInfo IGpuEffectEnvironment.Document => this;
        IGpuEffectSelectionInfo IGpuEffectEnvironment.Selection => this;
        IGpuEffectDocumentInfo2 IGpuEffectEnvironment2.Document => this;
        IGpuEffectSelectionInfo2 IGpuEffectEnvironment2.Selection => this;
        IDeviceImage IGpuEffectEnvironment.SourceImage => Source;
        IGpuEffectInputImage IGpuEffectEnvironment2.SourceImage => Source;

        SizeInt32 IEffectDocumentInfo.Size => Of.Document.Size;
        Resolution IEffectDocumentInfo.Resolution => Of.Document.Resolution;
        PixelFormat IEffectDocumentInfo.PixelFormat => PixelFormats.Bgra32;
        IColorContext IEffectDocumentInfo.ColorContext => Srgb.It;
        IDeviceColorContext IGpuEffectDocumentInfo2.ColorContext => (On ?? throw new InvalidOperationException("There is no device context yet")).CreateColorContext(DeviceColorSpace.Srgb);
        IReadOnlyList<IEffectLayerInfo> IEffectDocumentInfo.Layers => new[] { this };
        IReadOnlyList<IGpuEffectLayerInfo> IGpuEffectDocumentInfo.Layers => new[] { this };
        IReadOnlyList<IGpuEffectLayerInfo2> IGpuEffectDocumentInfo2.Layers => new[] { this };
        IDeviceImage IGpuEffectDocumentInfo.Image => Source;
        IGpuEffectInputImage IGpuEffectDocumentInfo2.Image => Source;
        IDeviceImage IGpuEffectLayerInfo.Image => Source;
        IGpuEffectInputImage IGpuEffectLayerInfo2.Image => Source;
        IEffectInputBitmap IEffectDocumentInfo.GetBitmap(in PixelFormat format) => Of.Document.GetBitmap(format);
        IEffectInputBitmap IEffectLayerInfo.GetBitmap(in PixelFormat format) => Of.Document.GetBitmap(format);
        string IEffectLayerInfo.Name => "Layer";
        bool IEffectLayerInfo.Visible => true;
        float IEffectLayerInfo.Opacity => 1;
        LayerBlendMode IEffectLayerInfo.BlendMode => LayerBlendMode.Normal;

        RectInt32 IEffectSelectionInfo.RenderBounds => Of.Selection.RenderBounds;
        IReadOnlyList<RectInt32> IEffectSelectionInfo.RenderScans => Of.Selection.RenderScans;
        IEffectInputBitmap<ColorAlpha8> IEffectSelectionInfo.MaskBitmap => Of.Selection.MaskBitmap;
        IGeometry IGpuEffectSelectionInfo.Geometry => _shape ??= Shape();
        IDeviceImage IGpuEffectSelectionInfo.MaskImage => Mask;
        IGpuEffectInputImage IGpuEffectSelectionInfo2.MaskImage => Mask;

        IGeometry Shape()
        {
            var factory = Direct2D1.Gpu.It.Factory;
            var scans = Of.Selection.RenderScans;
            if (scans.Count == 1) return factory.CreateRectangleGeometry(scans[0]);
            // (the outline of all stripes together: a pen would else go around each of them)
            using var all = factory.CreatePathGeometry();
            using (var to = all.Open())
            {
                to.SetFillMode(FillMode.Winding);
                foreach (var s in scans)
                {
                    to.BeginFigure(new(s.X, s.Y), FigureBegin.Filled);
                    to.AddLines(new Point2Float[] { new(s.X + s.Width, s.Y), new(s.X + s.Width, s.Y + s.Height), new(s.X, s.Y + s.Height) });
                    to.EndFigure(FigureEnd.Closed);
                }
                to.Close();
            }
            return all.Outline();
        }
        Shown Here(Node node, AlphaMode alpha) => new(node, alpha, On.Working);
        Shown Source
        {
            get
            {
                if (On == null) throw new InvalidOperationException("There is no device context yet");
                if (_source != null) return (Shown)_source;
                bool keep = Info.InputAlphaMode == GpuEffectAlphaMode.Straight;
                var s = _of.SourceSurface;
                using var raw = (Node)On.CreateBitmap(s.Size, s.Scan0.VoidStar, s.Stride, new BitmapProperties(DevicePixelFormats.Pbgra32));
                var node = keep && !On.Linear ? raw : Pixels.Turned(On, raw, true, On.Linear, keep, false);
                _source = Here(node, keep ? AlphaMode.Straight : AlphaMode.Premultiplied);
                if (node != raw) node.Let();
                return (Shown)_source;
            }
        }
        Shown Mask
        {
            get
            {
                if (_mask != null) return (Shown)_mask;
                using var raw = (Node)On.CreateBitmap(Of.Selection.MaskBitmap, new BitmapProperties(DevicePixelFormats.Alpha8));
                _mask = Here(raw, AlphaMode.Premultiplied);
                return (Shown)_mask;
            }
        }
    }

    public abstract class GpuEffect : EffectBase, IGpuEffect
    {
        protected GpuEffect(string name, Image image, string submenuName, GpuEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuEffect(string name, IBitmapSource image, string submenuName, GpuEffectOptions options) : this(name, Pictures.ToImage(image), submenuName, options) { }
        protected GpuEffect(string name, string submenuName, GpuEffectOptions options) : this(name, (Image)null, submenuName, options) { }
        GpuAround _place;
        internal GpuAround Place => _place ??= new(Around);
        protected new IGpuEffectEnvironment Environment => Place;
        IGpuEffectOptions IGpuEffect.Options => (IGpuEffectOptions)Wishes;
        IGpuEffectEnvironment IGpuEffect.Environment => Place;
        protected override void OnDispose(bool disposing) { if (disposing) { _place?.Forget(); _on?.Let(); _on = null; } base.OnDispose(disposing); }
        protected virtual void OnInitializeRenderInfo(IGpuEffectRenderInfo renderInfo) { }
        protected virtual void OnSetToken(EffectConfigToken newToken) { }
        protected virtual void OnInvalidateDeviceResources() { }
        protected virtual void OnSetDeviceContext(IDeviceContext deviceContext) { }
        protected abstract void OnDraw(IDeviceContext deviceContext, RectInt32 clipRect);

        Context _on;
        bool _told;
        // The picture for these settings, on the card. (The same effect is asked again when a setting changes: most only change a few numbers then.)
        internal abstract Node Picture(Context on, bool first, EffectConfigToken before, EffectConfigToken now, RectInt32 area);
        internal void Lose() { try { OnInvalidateDeviceResources(); } catch (Exception e) { Console.Error.WriteLine("device lost: " + e); } _place?.Forget(); _on?.Let(); _on = null; _told = false; if (_place != null) _place.On = null; }

        internal unsafe void Show(EffectConfigToken token, RectInt32 area, void* to, int stride, Action<System.Drawing.Rectangle> tell)
        {
            bool first = !_told;
            if (first)
            {
                OnInitializeRenderInfo(Place.Info);
                _on = Direct2D1.Gpu.It.Create();
                _on.Use(Place.Info.ColorContext.Linear);
                Place.On = _on;
                OnSetDeviceContext(_on);
            }
            var before = Token;
            var node = Picture(_on, first, before, token, area);
            _told = true;
            bool premultiplied = Place.Info.OutputAlphaMode == GpuEffectAlphaMode.Premultiplied;
            var shown = node;
            try
            {
                using var make = new Maker(EffectRoom.Of(_on), null);
                // (also what an effect leaves beyond 0 and 1 is brought back here)
                shown = make.Run(new Shaders.Turn(premultiplied ? 1 : 0, _on.Linear ? 2 : 0, 0, 1), node);
                Pixels.Read(_on, shown, area, (byte*)to + (long)area.Y * stride + 4L * area.X, stride, DevicePixelFormats.Pbgra32, 4, CancellationToken, tell);
            }
            finally { node.Let(); }
        }
        private protected void Take(EffectConfigToken token) { Token = token; OnSetToken(token); }
        private protected Node Recorded(Context on, Action draw)
        {
            using var list = on.CreateCommandList();
            using (list.UseBeginDraw(on)) { on.Transform = Matrix3x2Float.Identity; draw(); }
            return Refs.Of((Node)list);
        }
    }
    public abstract class GpuEffect2 : GpuEffect, IGpuEffect2
    {
        protected GpuEffect2(string name, Image image, string submenuName, GpuEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuEffect2(string name, IBitmapSource image, string submenuName, GpuEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuEffect2(string name, string submenuName, GpuEffectOptions options) : base(name, submenuName, options) { }
        protected new IGpuEffectEnvironment2 Environment => Place;
        IGpuEffectEnvironment2 IGpuEffect2.Environment => Place;
        internal override Node Picture(Context on, bool first, EffectConfigToken before, EffectConfigToken now, RectInt32 area) { Take(now); return Recorded(on, () => OnDraw(on, area)); }
    }
    public abstract class GpuEffect<TToken> : GpuEffect2, IEffect<TToken> where TToken : EffectConfigToken
    {
        protected GpuEffect(string name, Image image, string submenuName, GpuEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuEffect(string name, IBitmapSource image, string submenuName, GpuEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuEffect(string name, string submenuName, GpuEffectOptions options) : base(name, submenuName, options) { }
        protected new TToken Token => (TToken)base.Token;
        protected sealed override void OnSetToken(EffectConfigToken newToken) { OnSetToken((TToken)newToken); base.OnSetToken(newToken); }
        protected virtual void OnSetToken(TToken newToken) { }
    }

    public abstract class GpuImageEffect : GpuEffect2, IGpuImageEffect
    {
        protected GpuImageEffect(string name, Image image, string submenuName, GpuImageEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuImageEffect(string name, IBitmapSource image, string submenuName, GpuImageEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuImageEffect(string name, string submenuName, GpuImageEffectOptions options) : base(name, submenuName, options) { }
        IGpuImageEffectOptions IGpuImageEffect.Options => (IGpuImageEffectOptions)Wishes;
        protected sealed override void OnInitializeRenderInfo(IGpuEffectRenderInfo renderInfo) { OnInitializeRenderInfo((IGpuImageEffectRenderInfo)renderInfo); base.OnInitializeRenderInfo(renderInfo); }
        protected virtual void OnInitializeRenderInfo(IGpuImageEffectRenderInfo renderInfo) { }
        protected virtual InspectTokenAction OnInspectTokenChanges(EffectConfigToken oldToken, EffectConfigToken newToken) => InspectTokenAction.RecreateOutput;
        protected override void OnInvalidateDeviceResources() => base.OnInvalidateDeviceResources();
        protected abstract IDeviceImage OnCreateOutput(IDeviceContext deviceContext);
        protected virtual void OnUpdateOutput(IDeviceContext deviceContext) { }
        protected sealed override void OnDraw(IDeviceContext deviceContext, RectInt32 clipRect) => deviceContext.DrawImage(_output);

        IDeviceImage _output;
        internal override Node Picture(Context on, bool first, EffectConfigToken before, EffectConfigToken now, RectInt32 area)
        {
            var action = first || _output == null ? InspectTokenAction.RecreateOutput : OnInspectTokenChanges(before, now);
            Take(now);
            if (action == InspectTokenAction.RecreateOutput)
            {
                if (_output != null) { _output = null; OnInvalidateDeviceResources(); }
                _output = OnCreateOutput(on) ?? throw new InvalidOperationException("The effect gave no picture");
            }
            if (action != InspectTokenAction.None) OnUpdateOutput(on);
            return Refs.Of(Node.Of(_output));
        }
    }
    public abstract class GpuImageEffect<TToken> : GpuImageEffect, IEffect<TToken> where TToken : EffectConfigToken
    {
        protected GpuImageEffect(string name, Image image, string submenuName, GpuImageEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuImageEffect(string name, IBitmapSource image, string submenuName, GpuImageEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuImageEffect(string name, string submenuName, GpuImageEffectOptions options) : base(name, submenuName, options) { }
        protected new TToken Token => (TToken)base.Token;
        protected sealed override void OnSetToken(EffectConfigToken newToken) { OnSetToken((TToken)newToken); base.OnSetToken(newToken); }
        protected virtual void OnSetToken(TToken newToken) { }
        protected sealed override InspectTokenAction OnInspectTokenChanges(EffectConfigToken oldToken, EffectConfigToken newToken) => OnInspectTokenChanges((TToken)oldToken, (TToken)newToken);
        protected virtual InspectTokenAction OnInspectTokenChanges(TToken oldToken, TToken newToken) => InspectTokenAction.RecreateOutput;
    }

    public abstract class GpuDrawingEffect : GpuImageEffect, IGpuDrawingEffect
    {
        protected GpuDrawingEffect(string name, Image image, string submenuName, GpuDrawingEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuDrawingEffect(string name, IBitmapSource image, string submenuName, GpuDrawingEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuDrawingEffect(string name, string submenuName, GpuDrawingEffectOptions options) : base(name, submenuName, options) { }
        IGpuDrawingEffectOptions IGpuDrawingEffect.Options => (IGpuDrawingEffectOptions)Wishes;
        protected sealed override void OnInitializeRenderInfo(IGpuImageEffectRenderInfo renderInfo) { OnInitializeRenderInfo((IGpuDrawingEffectRenderInfo)renderInfo); base.OnInitializeRenderInfo(renderInfo); }
        protected virtual void OnInitializeRenderInfo(IGpuDrawingEffectRenderInfo renderInfo) { }
        protected sealed override InspectTokenAction OnInspectTokenChanges(EffectConfigToken oldToken, EffectConfigToken newToken) => InspectTokenAction.RecreateOutput;
        protected sealed override IDeviceImage OnCreateOutput(IDeviceContext deviceContext) => Recorded((Context)deviceContext, () => OnDraw(deviceContext));
        protected abstract void OnDraw(IDeviceContext dc);
        protected sealed override void OnUpdateOutput(IDeviceContext deviceContext) => base.OnUpdateOutput(deviceContext);
    }
    public abstract class GpuDrawingEffect<TToken> : GpuDrawingEffect, IEffect<TToken> where TToken : EffectConfigToken
    {
        protected GpuDrawingEffect(string name, Image image, string submenuName, GpuDrawingEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuDrawingEffect(string name, IBitmapSource image, string submenuName, GpuDrawingEffectOptions options) : base(name, image, submenuName, options) { }
        protected GpuDrawingEffect(string name, string submenuName, GpuDrawingEffectOptions options) : base(name, submenuName, options) { }
        protected new TToken Token => (TToken)base.Token;
        protected sealed override void OnSetToken(EffectConfigToken newToken) { OnSetToken((TToken)newToken); base.OnSetToken(newToken); }
        protected virtual void OnSetToken(TToken newToken) { }
    }

    public abstract class PropertyBasedGpuEffect : GpuEffect<PropertyBasedEffectConfigToken>, IWithProperties
    {
        protected PropertyBasedGpuEffect(string name, Image image, string submenuName, GpuEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedGpuEffect(string name, IBitmapSource image, string submenuName, GpuEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedGpuEffect(string name, string submenuName, GpuEffectOptions options) : base(name, submenuName, options) { }
        public PropertyCollection CreatePropertyCollection() => OnCreatePropertyCollection();
        protected abstract PropertyCollection OnCreatePropertyCollection();
        protected sealed override IEffectConfigForm OnCreateConfigForm() => null;
        public ControlInfo CreateConfigUI(PropertyCollection props) => OnCreateConfigUI(props.Clone()).Clone();
        protected virtual ControlInfo OnCreateConfigUI(PropertyCollection props) => CreateDefaultConfigUI(props);
        public static ControlInfo CreateDefaultConfigUI(IEnumerable<Property> props) => ControlInfo.CreateDefaultConfigUI(props);
        protected virtual void OnCustomizeConfigUIWindowProperties(PropertyCollection props) { }
        PropertyCollection IWithProperties.WindowProperties() { var props = WithProperties.Window(Title); OnCustomizeConfigUIWindowProperties(props); return props; }
        void IWithProperties.HelpClicked(object owner) => WithProperties.Help(this, owner);
    }
    public abstract class PropertyBasedGpuImageEffect : GpuImageEffect<PropertyBasedEffectConfigToken>, IWithProperties
    {
        protected PropertyBasedGpuImageEffect(string name, Image image, string submenuName, GpuImageEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedGpuImageEffect(string name, IBitmapSource image, string submenuName, GpuImageEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedGpuImageEffect(string name, string submenuName, GpuImageEffectOptions options) : base(name, submenuName, options) { }
        public PropertyCollection CreatePropertyCollection() => OnCreatePropertyCollection();
        protected abstract PropertyCollection OnCreatePropertyCollection();
        protected sealed override IEffectConfigForm OnCreateConfigForm() => null;
        public ControlInfo CreateConfigUI(PropertyCollection props) => OnCreateConfigUI(props.Clone()).Clone();
        protected virtual ControlInfo OnCreateConfigUI(PropertyCollection props) => CreateDefaultConfigUI(props);
        public static ControlInfo CreateDefaultConfigUI(IEnumerable<Property> props) => ControlInfo.CreateDefaultConfigUI(props);
        protected virtual void OnCustomizeConfigUIWindowProperties(PropertyCollection props) { }
        PropertyCollection IWithProperties.WindowProperties() { var props = WithProperties.Window(Title); OnCustomizeConfigUIWindowProperties(props); return props; }
        void IWithProperties.HelpClicked(object owner) => WithProperties.Help(this, owner);
    }
    public abstract class PropertyBasedGpuDrawingEffect : GpuDrawingEffect<PropertyBasedEffectConfigToken>, IWithProperties
    {
        protected PropertyBasedGpuDrawingEffect(string name, Image image, string submenuName, GpuDrawingEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedGpuDrawingEffect(string name, IBitmapSource image, string submenuName, GpuDrawingEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedGpuDrawingEffect(string name, string submenuName, GpuDrawingEffectOptions options) : base(name, submenuName, options) { }
        public PropertyCollection CreatePropertyCollection() => OnCreatePropertyCollection();
        protected abstract PropertyCollection OnCreatePropertyCollection();
        protected sealed override IEffectConfigForm OnCreateConfigForm() => null;
        public ControlInfo CreateConfigUI(PropertyCollection props) => OnCreateConfigUI(props.Clone()).Clone();
        protected virtual ControlInfo OnCreateConfigUI(PropertyCollection props) => CreateDefaultConfigUI(props);
        public static ControlInfo CreateDefaultConfigUI(IEnumerable<Property> props) => ControlInfo.CreateDefaultConfigUI(props);
        protected virtual void OnCustomizeConfigUIWindowProperties(PropertyCollection props) { }
        PropertyCollection IWithProperties.WindowProperties() { var props = WithProperties.Window(Title); OnCustomizeConfigUIWindowProperties(props); return props; }
        void IWithProperties.HelpClicked(object owner) => WithProperties.Help(this, owner);
    }

    // The effects that move pixels about: each has a formula in GpuShaders.cs that says where a pixel comes from.
    public abstract class PdnDistortionEffect : DynamicEffect
    {
        internal PdnDistortionEffect(IDeviceContext deviceContext, Props props) : base(deviceContext, props) { }
        public new Props Properties => (Props)base.Properties;
        public new abstract class Props : DynamicEffect.Props
        {
            public override string Author => "BeamSkin Studio";
            public InputAccessor Input => CreateInputAccessor(0, "Input");
            public ValuePropertyAccessor<PdnDistortionEdgeMode> EdgeMode => CreateAccessor<PdnDistortionEdgeMode>("EdgeMode");
            public ValuePropertyAccessor<int> Quality => CreateAccessor<int>("Quality");
            public ValuePropertyAccessor<PdnDistortionSamplingMode> SamplingMode => CreateAccessor<PdnDistortionSamplingMode>("SamplingMode");
            public ValuePropertyAccessor<PdnDistortionAlphaMode> AlphaMode => CreateAccessor<PdnDistortionAlphaMode>("AlphaMode");
        }
    }
}
