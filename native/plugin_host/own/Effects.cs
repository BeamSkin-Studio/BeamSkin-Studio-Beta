// Effects: what a plugin builds on, in the way of Paint.NET up to 4 (Effect) and of 5 (BitmapEffect).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using PaintDotNet.AppModel;
using PaintDotNet.ComponentModel;
using PaintDotNet.Imaging;
using PaintDotNet.IndirectUI;
using PaintDotNet.PropertySystem;
using PaintDotNet.Rendering;

namespace PaintDotNet.AppModel
{
    public interface IPluginOptions : IInternalImpl { }
    public abstract record PluginOptions : IPluginOptions;
}

namespace PaintDotNet.Effects
{
    public enum EffectCategory { Effect, Adjustment, DoNotDisplay }

    [AttributeUsage(AttributeTargets.Class)]
    public sealed class EffectCategoryAttribute : Attribute
    {
        public EffectCategory Category { get; }
        public EffectCategoryAttribute(EffectCategory category) => Category = category;
    }

    public enum EffectTypeHint { Unary, Fast, Slow }
    [AttributeUsage(AttributeTargets.Class)]
    public sealed class EffectTypeHintAttribute : Attribute { public EffectTypeHint EffectTypeHint { get; } public EffectTypeHintAttribute(EffectTypeHint hint) => EffectTypeHint = hint; }

    [Flags]
    public enum EffectFlags : ulong
    {
        None = 0, Configurable = 1, FirstTileIsNotRenderedWithBarrier = 1152921504606846976, ForceAliasedSelectionQuality = 2305843009213693952, SingleThreaded = 9223372036854775808,
    }

    public enum EffectDirectives { None, SingleThreaded }

    public enum EffectRenderingSchedule
    {
        DefaultTilesForCpuRendering = -2, DefaultTilesForGpuRendering = -1, SmallHorizontalStrips = 0, None = 5, Tiles128x128 = 4103, Tiles256x256 = 4104,
        Tiles512x512 = 4105, Tiles1024x1024 = 4106, Tiles2048x2048 = 4107, Tiles4096x4096 = 4108,
    }

    public static class SubmenuNames
    {
        // (the Skin Maker has a name for each of them in every language)
        public static string Blurs => "Blurs";
        public static string Color => "Color";
        public static string Distort => "Distort";
        public static string Object => "Object";
        public static string Render => "Render";
        public static string Noise => "Noise";
        public static string Photo => "Photo";
        public static string Artistic => "Artistic";
        public static string Stylize => "Stylize";
    }

    public interface IEffectOptions { bool IsConfigurable { get; } }
    public interface IBitmapEffectOptions : IEffectOptions { }

    public record EffectOptions : PluginOptions, IEffectOptions
    {
        public EffectOptions() { }
        public EffectFlags Flags { get; set; }
        public EffectRenderingSchedule RenderingSchedule { get; set; }
        bool IEffectOptions.IsConfigurable => Flags.HasFlag(EffectFlags.Configurable);
    }

    public record EffectOptionsBase : PluginOptions, IEffectOptions
    {
        internal EffectOptionsBase() { }
        public bool IsConfigurable { get; set; }
    }
    public abstract record BitmapEffectOptionsFactory : EffectOptionsBase
    {
        internal BitmapEffectOptionsFactory() { }
        public static BitmapEffectOptions Create() => new();
    }
    public record BitmapEffectOptions : BitmapEffectOptionsFactory, IBitmapEffectOptions { public BitmapEffectOptions() { } }

    [Serializable]
    public abstract class EffectConfigToken : ICloneable
    {
        protected EffectConfigToken() { }
        protected EffectConfigToken(EffectConfigToken copyMe) { }
        public abstract object Clone();
    }

    [Serializable]
    public sealed class PropertyBasedEffectConfigToken : EffectConfigToken
    {
        public PropertyBasedEffectConfigToken(PropertyCollection properties) => Properties = properties.Clone();
        public PropertyCollection Properties { get; }
        public IEnumerable<string> PropertyNames => Properties.PropertyNames;
        public override object Clone() => new PropertyBasedEffectConfigToken(Properties);
        public Property GetProperty(object propertyName) => Properties[propertyName];
        public T GetProperty<T>(object propertyName) where T : Property => (T)Properties[propertyName];
        public bool SetPropertyValue(object propertyName, object newValue)
        {
            var property = Properties[propertyName];
            if (property == null || property.ReadOnly) return false;
            property.Value = newValue;
            return true;
        }
    }

    // -------------------------------------------------------------------------------------------- what is around an effect
    public interface IEffectInputBitmap : IBitmapSource { IColorContext ColorContext { get; } IBitmapLock Lock(RectInt32 rect); }
    public interface IEffectInputBitmap<TPixel> : IEffectInputBitmap, IBitmapSource<TPixel> where TPixel : unmanaged { new IBitmapLock<TPixel> Lock(RectInt32 rect); }

    public interface IEffectLayerInfo : IObjectRef
    {
        string Name { get; }
        bool Visible { get; }
        float Opacity { get; }
        LayerBlendMode BlendMode { get; }
        IEffectInputBitmap GetBitmap(in PixelFormat pixelFormat);
    }
    public interface IBitmapEffectLayerInfo : IEffectLayerInfo { }

    public interface IEffectDocumentInfo : IObjectRef
    {
        SizeInt32 Size { get; }
        Resolution Resolution { get; }
        IReadOnlyList<IEffectLayerInfo> Layers { get; }
        PixelFormat PixelFormat { get; }
        IColorContext ColorContext { get; }
        IEffectInputBitmap GetBitmap(in PixelFormat pixelFormat);
    }
    public interface IBitmapEffectDocumentInfo : IEffectDocumentInfo { new IReadOnlyList<IBitmapEffectLayerInfo> Layers { get; } }

    public interface IEffectSelectionInfo : IObjectRef
    {
        RectInt32 RenderBounds { get; }
        IReadOnlyList<RectInt32> RenderScans { get; }
        IEffectInputBitmap<ColorAlpha8> MaskBitmap { get; }
    }
    public interface IBitmapEffectSelectionInfo : IEffectSelectionInfo { }

    public interface IEffectEnvironment : IObjectRef
    {
        IEffectDocumentInfo Document { get; }
        int SourceLayerIndex { get; }
        IEffectSelectionInfo Selection { get; }
        ColorBgra32 PrimaryColor { get; }
        ColorBgra32 SecondaryColor { get; }
        float BrushSize { get; }
    }
    public interface IEffectEnvironment2 : IEffectEnvironment { new ManagedColor PrimaryColor { get; } new ManagedColor SecondaryColor { get; } }
    public interface IBitmapEffectEnvironment : IEffectEnvironment2
    {
        IImagingFactory ImagingFactory { get; }
        new IBitmapEffectDocumentInfo Document { get; }
        new IBitmapEffectSelectionInfo Selection { get; }
    }

    public static partial class EffectEnvironmentExtensions
    {
        public static IEffectInputBitmap GetSourceBitmap(this IEffectEnvironment e, in PixelFormat format) => e.Document.Layers[e.SourceLayerIndex].GetBitmap(format);
        public static IEffectInputBitmap<T> GetSourceBitmap<T>(this IEffectEnvironment e) where T : unmanaged => Pictures.As<T>(e.Document.Layers[e.SourceLayerIndex].GetBitmapBgra32());
        public static IEffectInputBitmap<ColorBgra32> GetSourceBitmapBgra32(this IEffectEnvironment e) => e.Document.Layers[e.SourceLayerIndex].GetBitmapBgra32();
    }
    public static class EffectLayerInfoExtensions
    {
        public static IEffectInputBitmap<T> GetBitmap<T>(this IEffectLayerInfo l) where T : unmanaged => (IEffectInputBitmap<T>)l.GetBitmap(PixelFormats.Of<T>());
        public static IEffectInputBitmap<ColorBgra32> GetBitmapBgra32(this IEffectLayerInfo l) => l.GetBitmap<ColorBgra32>();
    }
    public static class EffectDocumentInfoExtensions
    {
        public static IEffectInputBitmap<T> GetBitmap<T>(this IEffectDocumentInfo d) where T : unmanaged => (IEffectInputBitmap<T>)d.GetBitmap(PixelFormats.Of<T>());
        public static IEffectInputBitmap<ColorBgra32> GetBitmapBgra32(this IEffectDocumentInfo d) => d.GetBitmap<ColorBgra32>();
    }

    // The layer that is worked on, the selection and the colours. (Of the other layers nothing is known: the layer is the picture.)
    public sealed unsafe partial class EffectEnvironmentParameters : RefTrackedObject, IBitmapEffectEnvironment, IBitmapEffectDocumentInfo, IBitmapEffectLayerInfo, IBitmapEffectSelectionInfo
    {
        readonly PdnRegion _selection;
        Picture<ColorAlpha8> _mask;
        public EffectEnvironmentParameters(ColorBgra primaryColor, ColorBgra secondaryColor, float brushSize, PdnRegion selection, Surface sourceSurface)
        {
            PrimaryColor = primaryColor; SecondaryColor = secondaryColor; BrushWidth = brushSize; SourceSurface = sourceSurface;
            _selection = selection.Clone();
        }
        public EffectEnvironmentParameters(ColorBgra primaryColor, ColorBgra secondaryColor, float brushSize, Resolution resolution, PdnRegion selection, Surface sourceSurface)
            : this(primaryColor, secondaryColor, brushSize, selection, sourceSurface) => DocumentResolution = resolution;

        static EffectEnvironmentParameters _usual;
        public static EffectEnvironmentParameters DefaultParameters
        {
            get
            {
                if (_usual == null) { using var all = new PdnRegion(); all.MakeInfinite(); _usual = new(ColorBgra.FromBgra(0, 0, 0, 255), ColorBgra.FromBgra(255, 255, 255, 255), 2, all, null); }
                return _usual;
            }
        }

        public static EffectEnvironmentParameters CreateFrom(IEffectEnvironment environment)
        {
            if (environment is EffectEnvironmentParameters it) return it;
            throw new NotSupportedException();
        }

        public ColorBgra PrimaryColor { get; }
        public ColorBgra SecondaryColor { get; }
        public ColorBgra ForeColor => PrimaryColor;
        public ColorBgra BackColor => SecondaryColor;
        public float BrushWidth { get; }
        public Resolution DocumentResolution { get; } = new(96, 96, MeasurementUnit.Inch);
        public Surface SourceSurface { get; }
        Rectangle All => SourceSurface?.Bounds ?? new Rectangle(0, 0, 1, 1);
        public Rectangle SelectionBounds => Clipped(All).Item1;
        (Rectangle, PdnRegion) Clipped(Rectangle to) { var r = _selection.Clone(); r.Intersect(to); return (r.GetBoundsInt(), r); }
        public PdnRegion GetSelection(Rectangle bounds) => Clipped(bounds).Item2;
        public PdnRegion GetSelectionAsPdnRegion() => Clipped(All).Item2;
        public IReadOnlyList<Rectangle> GetSelectionAsScans() => Clipped(All).Item2.GetRegionScansReadOnlyInt();
        public EffectEnvironmentParameters CloneWithDifferentSourceSurface(Surface source) => new(PrimaryColor, SecondaryColor, BrushWidth, _selection, source);
        protected override void Dispose(bool disposing) { if (disposing) _selection.Dispose(); }

        ColorBgra32 IEffectEnvironment.PrimaryColor => PrimaryColor;
        ColorBgra32 IEffectEnvironment.SecondaryColor => SecondaryColor;
        ManagedColor IEffectEnvironment2.PrimaryColor => ManagedColor.Create((SrgbColorA)(ColorBgra32)PrimaryColor);
        ManagedColor IEffectEnvironment2.SecondaryColor => ManagedColor.Create((SrgbColorA)(ColorBgra32)SecondaryColor);
        float IEffectEnvironment.BrushSize => BrushWidth;
        int IEffectEnvironment.SourceLayerIndex => 0;
        IImagingFactory IBitmapEffectEnvironment.ImagingFactory => Factory.It;
        IBitmapEffectDocumentInfo IBitmapEffectEnvironment.Document => this;
        IBitmapEffectSelectionInfo IBitmapEffectEnvironment.Selection => this;
        IEffectDocumentInfo IEffectEnvironment.Document => this;
        IEffectSelectionInfo IEffectEnvironment.Selection => this;

        SizeInt32 IEffectDocumentInfo.Size => SourceSurface.Size;
        Resolution IEffectDocumentInfo.Resolution => DocumentResolution;
        PixelFormat IEffectDocumentInfo.PixelFormat => PixelFormats.Bgra32;
        IColorContext IEffectDocumentInfo.ColorContext => Srgb.It;
        IReadOnlyList<IBitmapEffectLayerInfo> IBitmapEffectDocumentInfo.Layers => new[] { this };
        IReadOnlyList<IEffectLayerInfo> IEffectDocumentInfo.Layers => new[] { this };
        string IEffectLayerInfo.Name => "Layer";
        bool IEffectLayerInfo.Visible => true;
        float IEffectLayerInfo.Opacity => 1;
        LayerBlendMode IEffectLayerInfo.BlendMode => LayerBlendMode.Normal;
        Picture<ColorBgra32> Source => new(new((ColorBgra32*)SourceSurface.Scan0.VoidStar, SourceSurface.Width, SourceSurface.Height, SourceSurface.Stride), SourceSurface);
        IEffectInputBitmap Give(in PixelFormat format)
        {
            var source = Source;
            return format == PixelFormats.Bgra32 ? source : (IEffectInputBitmap)Kind.Of(format).As(source);
        }
        IEffectInputBitmap IEffectLayerInfo.GetBitmap(in PixelFormat format) => Give(format);
        IEffectInputBitmap IEffectDocumentInfo.GetBitmap(in PixelFormat format) => Give(format);

        RectInt32 IEffectSelectionInfo.RenderBounds => SelectionBounds;
        IReadOnlyList<RectInt32> IEffectSelectionInfo.RenderScans => GetSelectionAsScans().Select(r => (RectInt32)r).ToArray();
        IEffectInputBitmap<ColorAlpha8> IEffectSelectionInfo.MaskBitmap
        {
            get
            {
                if (_mask != null) return _mask;
                var made = new Picture<ColorAlpha8>(SourceSurface.Width, SourceSurface.Height);
                foreach (var scan in GetSelectionAsScans()) made.All.Slice(scan).Fill(ColorAlpha8.Opaque);
                return _mask = made;
            }
        }
    }

    // -------------------------------------------------------------------------------------------- effects
    public interface IEffectInfo2 : IObjectRef
    {
        string AssemblyLocation { get; }
        EffectCategory Category { get; }
        string Name { get; }
        string SubmenuName { get; }
        IEffectOptions Options { get; }
        IPluginSupportInfo SupportInfo { get; }
        bool IsBuiltIn { get; }
        IBitmapSource GetImage();
    }

    // The other effects, for one that uses them (the older and the newer way to ask).
    public interface IEffectInfo : IEquatable<IEffectInfo>
    {
        string AssemblyLocation { get; }
        EffectCategory Category { get; }
        string Name { get; }
        Image Image { get; }
        bool IsBuiltIn { get; }
        Effect CreateInstance();
    }
    public interface IEffectsService { IReadOnlyList<IEffectInfo> EffectInfos { get; } }
    public interface IEffectsService2 { IReadOnlyList<IEffectInfo2> EffectInfos { get; } }

    sealed class Known : IEffectInfo
    {
        readonly Type _type;
        readonly IEffect _one;
        Known(Type type) { _type = type; _one = (IEffect)Activator.CreateInstance(type); }
        public string AssemblyLocation => _type.Assembly.Location;
        public EffectCategory Category => _one.EffectInfo.Category;
        public string Name => _one.EffectInfo.Name;
        public Image Image => (_one as ClassicEffectBase)?.Picture;
        public bool IsBuiltIn => _type.Assembly == typeof(Known).Assembly;
        public Effect CreateInstance() => (Effect)Activator.CreateInstance(_type);
        public bool Equals(IEffectInfo o) => o is Known k && k._type == _type;
        internal static readonly Lazy<IReadOnlyList<IEffectInfo>> All = new(() => typeof(Known).Assembly.GetTypes()
            .Where(t => t.IsSubclassOf(typeof(Effect)) && !t.IsAbstract && t.IsPublic && t.GetConstructor(Type.EmptyTypes) != null)
            .Select(t => { try { return (IEffectInfo)new Known(t); } catch { return null; } }).Where(k => k != null).ToArray());
    }

    sealed class About : RefTrackedObject, IEffectInfo2
    {
        internal Image Icon;
        public string AssemblyLocation { get; init; }
        public EffectCategory Category { get; init; }
        public string Name { get; init; }
        public string SubmenuName { get; init; }
        public IEffectOptions Options { get; init; }
        public IPluginSupportInfo SupportInfo { get; init; }
        public bool IsBuiltIn => false;
        public IBitmapSource GetImage() => Pictures.From(Icon);
        internal static About Of(object effect, string name, string menu, Image icon, IEffectOptions options)
        {
            var type = effect.GetType();
            var category = EffectCategory.Effect;
            try { category = type.GetCustomAttribute<EffectCategoryAttribute>()?.Category ?? category; } catch { }
            return new About { AssemblyLocation = type.Assembly.Location, Category = category, Name = name, SubmenuName = menu, Options = options, Icon = icon, SupportInfo = PluginSupportInfo.GetPluginSupportInfo(type) };
        }
    }

    public interface IEffect : IObjectRef
    {
        IEffectInfo2 EffectInfo { get; }
        IEffectOptions Options { get; }
        IEffectEnvironment Environment { get; }
        IServiceProvider Services { get; }
        IEffectConfigForm CreateConfigForm();
    }
    public interface IEffect<TToken> : IEffect where TToken : EffectConfigToken { }

    public interface IEffectConfigForm : IDisposable, IIsDisposed
    {
        EffectConfigToken Token { get; set; }
        event EventHandler TokenChanged;
        IEffect GetEffect();
        void SetEffect(IEffect effect);
        DialogResult ShowDialog(IWin32Window owner);
        void Close();
    }

    // (effects whose settings are a list of properties, of either kind)
    interface IWithProperties
    {
        PropertyCollection CreatePropertyCollection();
        ControlInfo CreateConfigUI(PropertyCollection props);
        PropertyCollection WindowProperties();
        void HelpClicked(object owner);
    }

    static class WithProperties
    {
        public static PropertyCollection Window(string title) => new(new Property[]
        {
            new StringProperty(ControlInfoPropertyNames.WindowTitle, title ?? "", 1024), new DoubleProperty(ControlInfoPropertyNames.WindowWidthScale, 1, 1, 2),
            new BooleanProperty(ControlInfoPropertyNames.WindowIsSizable, true), new BooleanProperty(ControlInfoPropertyNames.WindowShowBottomSeparatorLine, true),
            StaticListChoiceProperty.CreateForEnum(typeof(WindowHelpContentType), ControlInfoPropertyNames.WindowHelpContentType, WindowHelpContentType.None, false),
            new StringProperty(ControlInfoPropertyNames.WindowHelpContent, "", StringProperty.MaxMaxLength),
        });

        public static void Help(object effect, object owner) => effect.GetType().GetMethod("OnWindowHelpButtonClicked", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.Invoke(effect, new[] { owner, "" });
    }

    public abstract class ClassicEffectBase : RefTrackedObject, IEffect
    {
        internal ClassicEffectBase(string name, Image image, string submenuName, EffectOptions options) { Name = name; Picture = image; SubMenuName = submenuName; Options = options; }
        internal readonly Image Picture;
        internal EffectEnvironmentParameters Around;
        internal IServiceProvider Offers;
        About _about;
        public string Name { get; }
        public string SubMenuName { get; }
        public EffectOptions Options { get; }
        public EffectCategory Category => ((IEffect)this).EffectInfo.Category;
        IEffectInfo2 IEffect.EffectInfo => _about ??= About.Of(this, Name, SubMenuName, Picture, Options);
        IEffectOptions IEffect.Options => Options;
        IEffectEnvironment IEffect.Environment => Around;
        IServiceProvider IEffect.Services => Offers;
        IEffectConfigForm IEffect.CreateConfigForm() => ((Effect)this).CreateConfigDialog();
        protected sealed override void Dispose(bool disposing) { OnDispose(disposing); base.Dispose(disposing); }
        protected virtual void OnDispose(bool disposing) { }
    }

    public abstract class Effect : ClassicEffectBase
    {
        volatile bool _stop;
        protected Effect(string name, Image image, string submenuName, EffectOptions options) : base(name, image, submenuName, options) => Around = EffectEnvironmentParameters.DefaultParameters;
        protected Effect(string name, IBitmapSource image, string submenuName, EffectOptions options) : this(name, Pictures.ToImage(image), submenuName, options) { }
        protected Effect(string name, string submenuName, EffectOptions options) : this(name, (Image)null, submenuName, options) { }
        protected Effect(string name, Image image, string submenuName, EffectFlags flags) : this(name, image, submenuName, new EffectOptions { Flags = flags }) { }
        protected Effect(string name, Image image, string submenuName, bool isConfigurable) : this(name, image, submenuName, isConfigurable ? EffectFlags.Configurable : EffectFlags.None) { }
        protected Effect(string name, Image image, bool isConfigurable) : this(name, image, null, isConfigurable) { }
        protected Effect(string name, Image image, EffectFlags flags) : this(name, image, null, flags) { }
        protected Effect(string name, Image image, string submenuName) : this(name, image, submenuName, EffectFlags.None) { }
        protected Effect(string name, Image image) : this(name, image, null, EffectFlags.None) { }
        protected Effect(string name, Image image, string submenuName, EffectDirectives directives) : this(name, image, submenuName, directives, false) { }
        protected Effect(string name, Image image, string submenuName, EffectDirectives directives, bool isConfigurable)
            : this(name, image, submenuName, (directives == EffectDirectives.SingleThreaded ? EffectFlags.SingleThreaded : 0) | (isConfigurable ? EffectFlags.Configurable : 0)) { }

        public IServiceProvider Services { get => Offers; set => Offers = value; }
        public EffectEnvironmentParameters EnvironmentParameters { get => Around; set => Around = value; }
        public Image Image => Picture;
        public bool IsCancelRequested => _stop;
        public void SignalCancelRequest() => _stop = true;
        internal void ResetCancelRequest() => _stop = false;
        public EffectFlags EffectFlags => Options.Flags;
        public EffectDirectives EffectDirectives => EffectFlags.HasFlag(EffectFlags.SingleThreaded) ? EffectDirectives.SingleThreaded : EffectDirectives.None;
        public bool CheckForEffectFlags(EffectFlags flags) => (EffectFlags & flags) == flags;
        public bool IsConfigurable => CheckForEffectFlags(EffectFlags.Configurable);

        public void SetRenderInfo(EffectConfigToken newToken, RenderArgs dstArgs, RenderArgs srcArgs) => OnSetRenderInfo(newToken, dstArgs, srcArgs);
        protected virtual void OnSetRenderInfo(EffectConfigToken newToken, RenderArgs dstArgs, RenderArgs srcArgs) { }
        public abstract void Render(EffectConfigToken token, RenderArgs dstArgs, RenderArgs srcArgs, Rectangle[] rois, int startIndex, int length);
        public void Render(EffectConfigToken token, RenderArgs dstArgs, RenderArgs srcArgs, Rectangle[] rois) => Render(token, dstArgs, srcArgs, rois, 0, rois.Length);
        public void Render(EffectConfigToken token, RenderArgs dstArgs, RenderArgs srcArgs, PdnRegion roi) => Render(token, dstArgs, srcArgs, roi.GetRegionScansReadOnlyInt());
        public void RenderInPlace(RenderArgs both, PdnRegion roi)
        {
            using var made = new Surface(both.Surface.Size);
            using var args = new RenderArgs(made);
            Render(null, args, both, roi);
            both.Surface.CopySurface(made, roi);
        }
        public void RenderInPlace(RenderArgs both, Rectangle roi) { using var region = new PdnRegion(roi); RenderInPlace(both, region); }
        public virtual EffectConfigDialog CreateConfigDialog() => null;
    }

    public abstract class Effect<TToken> : Effect, IEffect<TToken> where TToken : EffectConfigToken
    {
        bool _told;
        protected Effect(string name, IBitmapSource image, string submenuName, EffectOptions options) : base(name, image, submenuName, options) { }
        protected Effect(string name, Image image, string submenuName, EffectOptions options) : base(name, image, submenuName, options) { }
        protected Effect(string name, string submenuName, EffectOptions options) : base(name, submenuName, options) { }
        protected Effect(string name, Image image) : base(name, image) { }
        protected Effect(string name, Image image, string submenuName) : base(name, image, submenuName) { }
        protected Effect(string name, Image image, string submenuName, EffectFlags flags) : base(name, image, submenuName, flags) { }
        protected TToken Token { get; private set; }
        protected RenderArgs DstArgs { get; private set; }
        protected RenderArgs SrcArgs { get; private set; }
        protected abstract void OnRender(Rectangle[] renderRects, int startIndex, int length);
        public void Render(Rectangle[] renderRects, int startIndex, int length)
        {
            if (!_told) throw new InvalidOperationException("SetRenderInfo() must be called first");
            OnRender(renderRects, startIndex, length);
        }
        public sealed override void Render(EffectConfigToken token, RenderArgs dstArgs, RenderArgs srcArgs, Rectangle[] rois, int startIndex, int length)
        {
            if (!_told) SetRenderInfo(token, dstArgs, srcArgs);
            Render(rois, startIndex, length);
        }
        protected sealed override void OnSetRenderInfo(EffectConfigToken newToken, RenderArgs dstArgs, RenderArgs srcArgs)
        {
            Token = (TToken)newToken; DstArgs = dstArgs; SrcArgs = srcArgs;
            OnSetRenderInfo((TToken)newToken, dstArgs, srcArgs);
            base.OnSetRenderInfo(newToken, dstArgs, srcArgs);
            _told = true;
        }
        protected virtual void OnSetRenderInfo(TToken newToken, RenderArgs dstArgs, RenderArgs srcArgs) { }
    }

    public abstract class PropertyBasedEffect : Effect<PropertyBasedEffectConfigToken>, IWithProperties
    {
        protected PropertyBasedEffect(string name, IBitmapSource image, string submenuName, EffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedEffect(string name, Image image, string submenuName, EffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedEffect(string name, string submenuName, EffectOptions options) : base(name, submenuName, options) { }
        protected PropertyBasedEffect(string name, Image image, string submenuName, EffectFlags flags) : base(name, image, submenuName, flags) { }
        public PropertyCollection CreatePropertyCollection() => OnCreatePropertyCollection();
        protected abstract PropertyCollection OnCreatePropertyCollection();
        public ControlInfo CreateConfigUI(PropertyCollection props) => OnCreateConfigUI(props.Clone()).Clone();
        protected virtual ControlInfo OnCreateConfigUI(PropertyCollection props) => CreateDefaultConfigUI(props);
        public static ControlInfo CreateDefaultConfigUI(IEnumerable<Property> props) => ControlInfo.CreateDefaultConfigUI(props);
        protected virtual void OnCustomizeConfigUIWindowProperties(PropertyCollection props) { }
        public sealed override EffectConfigDialog CreateConfigDialog() => null;
        PropertyCollection IWithProperties.WindowProperties() { var props = WithProperties.Window(Name); OnCustomizeConfigUIWindowProperties(props); return props; }
        void IWithProperties.HelpClicked(object owner) => WithProperties.Help(this, owner);
    }

    public abstract class InternalPropertyBasedEffect : PropertyBasedEffect
    {
        internal InternalPropertyBasedEffect(string name, Image image, string submenuName, EffectFlags flags) : base(name, image, submenuName, flags) { }
    }

    // -------------------------------------------------------------------------------------------- newer effects
    [Flags] public enum BitmapEffectRenderingFlags { None = 0, SingleThreaded = 1, DisableSelectionClipping = 2, ForceAliasedSelectionQuality = 4, FirstTileIsRenderedWithBarrier = 8, UninitializedOutputBuffer = 16 }
    public enum BitmapEffectRenderingSchedule { None, HorizontalStrips, SquareTiles }

    public interface IReadOnlyBitmapEffectRenderInfo { BitmapEffectRenderingFlags Flags { get; } BitmapEffectRenderingSchedule Schedule { get; } PixelFormat OutputPixelFormat { get; } }
    public interface IBitmapEffectRenderInfo : IReadOnlyBitmapEffectRenderInfo
    {
        new BitmapEffectRenderingFlags Flags { get; set; }
        new BitmapEffectRenderingSchedule Schedule { get; set; }
        new PixelFormat OutputPixelFormat { get; set; }
    }
    sealed class RenderInfo : IBitmapEffectRenderInfo
    {
        public BitmapEffectRenderingFlags Flags { get; set; }
        public BitmapEffectRenderingSchedule Schedule { get; set; } = BitmapEffectRenderingSchedule.SquareTiles;
        public PixelFormat OutputPixelFormat { get; set; } = PixelFormats.Bgra32;
    }

    public interface IBitmapEffectOutput { RectInt32 Bounds { get; } PixelFormat PixelFormat { get; } IBitmapLock Lock(in PixelFormat pixelFormat); }
    public static class BitmapEffectOutputExtensions
    {
        public static IBitmapLock<T> Lock<T>(this IBitmapEffectOutput o) where T : unmanaged => (IBitmapLock<T>)o.Lock(PixelFormats.Of<T>());
        public static IBitmapLock<ColorBgra32> LockBgra32(this IBitmapEffectOutput o) => o.Lock<ColorBgra32>();
    }

    unsafe sealed class Output : IBitmapEffectOutput
    {
        readonly RegionPtr<ColorBgra32> _to;
        IBitmap _other;
        public RectInt32 Bounds { get; }
        public Output(RegionPtr<ColorBgra32> to, RectInt32 bounds, PixelFormat format) { _to = to; Bounds = bounds; PixelFormat = format; }
        public PixelFormat PixelFormat { get; }
        public IBitmapLock Lock(in PixelFormat format)
        {
            if (format == PixelFormats.Bgra32) return new Lock<ColorBgra32>(_to, this);
            if (_other == null || _other.PixelFormat != format) { Done(); _other = Kind.Of(format).New(Bounds.Width, Bounds.Height); }
            return _other.Lock(BitmapLockOptions.ReadWrite);
        }
        // What was written with other pixels gets into the skin.
        public void Done()
        {
            if (_other == null) return;
            Pictures.As<ColorBgra32>(_other).All.CopyTo(_to);
            _other.Dispose();
            _other = null;
        }
    }

    public abstract class EffectBase : RefTrackedObject, IEffect
    {
        internal EffectBase(string name, Image image, string submenuName, IEffectOptions options) { _name = name; _image = image; _menu = submenuName; Wishes = options; }
        readonly string _name, _menu;
        readonly Image _image;
        internal readonly IEffectOptions Wishes;
        internal EffectEnvironmentParameters Around;
        internal IServiceProvider Offers;
        CancellationTokenSource _stop = new();
        About _about;
        internal string Title => _name;
        internal Image Icon => _image;
        internal void SignalCancelRequest() => _stop.Cancel();
        internal void ResetCancelRequest() { if (_stop.IsCancellationRequested) _stop = new(); }
        IEffectInfo2 IEffect.EffectInfo => _about ??= About.Of(this, _name, _menu, _image, Wishes);
        IEffectOptions IEffect.Options => Wishes;
        IEffectEnvironment IEffect.Environment => Around;
        IServiceProvider IEffect.Services => Offers;
        IEffectConfigForm IEffect.CreateConfigForm() => OnCreateConfigForm();
        protected IServiceProvider Services => Offers;
        protected bool IsCancelRequested => _stop.IsCancellationRequested;
        protected CancellationToken CancellationToken => _stop.Token;
        protected EffectConfigToken Token { get; private protected set; }
        protected sealed override void Dispose(bool disposing) { OnDispose(disposing); base.Dispose(disposing); }
        protected virtual void OnDispose(bool disposing) { }
        protected virtual IEffectConfigForm OnCreateConfigForm() => null;
    }

    public interface IBitmapEffect : IEffect { }

    public abstract class BitmapEffect : EffectBase, IBitmapEffect
    {
        protected BitmapEffect(string name, Image image, string submenuName, BitmapEffectOptions options) : base(name, image, submenuName, options) { }
        protected BitmapEffect(string name, IBitmapSource image, string submenuName, BitmapEffectOptions options) : this(name, Pictures.ToImage(image), submenuName, options) { }
        protected BitmapEffect(string name, string submenuName, BitmapEffectOptions options) : this(name, (Image)null, submenuName, options) { }
        protected new IBitmapEffectEnvironment Environment => Around;
        protected override void OnDispose(bool disposing) => base.OnDispose(disposing);
        protected virtual void OnSetToken(EffectConfigToken newToken) { }
        protected virtual void OnInitializeRenderInfo(IBitmapEffectRenderInfo renderInfo) { }
        protected abstract void OnRender(IBitmapEffectOutput output);
        PixelFormat _format = PixelFormats.Bgra32;
        internal RenderInfo Begin() { var info = new RenderInfo(); OnInitializeRenderInfo(info); _format = info.OutputPixelFormat; return info; }
        internal void Take(EffectConfigToken token) { Token = token; OnSetToken(token); }
        internal unsafe void Render(RegionPtr<ColorBgra32> to, RectInt32 bounds) { var output = new Output(to, bounds, _format); OnRender(output); output.Done(); }
    }

    public abstract class BitmapEffect<TToken> : BitmapEffect, IEffect<TToken> where TToken : EffectConfigToken
    {
        protected BitmapEffect(string name, Image image, string submenuName, BitmapEffectOptions options) : base(name, image, submenuName, options) { }
        protected BitmapEffect(string name, IBitmapSource image, string submenuName, BitmapEffectOptions options) : base(name, image, submenuName, options) { }
        protected BitmapEffect(string name, string submenuName, BitmapEffectOptions options) : base(name, submenuName, options) { }
        protected new TToken Token => (TToken)base.Token;
        protected sealed override void OnSetToken(EffectConfigToken newToken) => OnSetToken((TToken)newToken);
        protected virtual void OnSetToken(TToken newToken) { }
    }

    public abstract class PropertyBasedBitmapEffect : BitmapEffect<PropertyBasedEffectConfigToken>, IWithProperties
    {
        protected PropertyBasedBitmapEffect(string name, Image image, string submenuName, BitmapEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedBitmapEffect(string name, IBitmapSource image, string submenuName, BitmapEffectOptions options) : base(name, image, submenuName, options) { }
        protected PropertyBasedBitmapEffect(string name, string submenuName, BitmapEffectOptions options) : base(name, submenuName, options) { }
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
}
