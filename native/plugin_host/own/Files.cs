// Pictures with layers, and the classes that plugins for file formats are made of.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.Serialization;
using System.Threading.Tasks;
using System.Windows.Forms;
using PaintDotNet.AppModel;
using PaintDotNet.Imaging;
using PaintDotNet.IndirectUI;
using PaintDotNet.IO;
using PaintDotNet.PropertySystem;
using PaintDotNet.Rendering;
using PixelFormat = System.Drawing.Imaging.PixelFormat;

namespace PaintDotNet.IO
{
    public enum IOOperationType { Read, Write }
    public sealed class IOEventArgs : EventArgs
    {
        public IOEventArgs(IOOperationType ioOperationType, long position, int count) { IOOperationType = ioOperationType; Position = position; Count = count; }
        public IOOperationType IOOperationType { get; }
        public long Position { get; }
        public int Count { get; }
    }
    public delegate void IOEventHandler(object sender, IOEventArgs e);
}

namespace PaintDotNet.Imaging { public enum JpegYCrCbSubsamplingOption { Default, Subsample420, Subsample422, Subsample444, Subsample440 } }

namespace PaintDotNet.Rendering
{
    public static class RendererExtensions
    {
        public static void Render<T>(this IRenderer<T> r, RegionPtr<T> dst) where T : unmanaged => r.Render(dst, default);
        public static void Render<T>(this IRenderer<T> r, ISurface<T> dst) where T : unmanaged => r.Render(dst, default(Point2Int32));
        public static unsafe void Render<T>(this IRenderer<T> r, ISurface<T> dst, Point2Int32 renderOffset) where T : unmanaged => r.Render(new RegionPtr<T>(dst.Scan0, dst.Width, dst.Height, dst.Stride), renderOffset);
        sealed class As<A, B> : IRenderer<B> where A : unmanaged where B : unmanaged
        {
            readonly IRenderer<A> _it;
            public unsafe As(IRenderer<A> it) { if (sizeof(A) != sizeof(B)) throw new ArgumentException("another size"); _it = it; }
            public int Width => _it.Width;
            public int Height => _it.Height;
            public unsafe void Render(RegionPtr<B> dst, Point2Int32 at) => _it.Render(new RegionPtr<A>((A*)dst.Ptr, dst.Width, dst.Height, dst.Stride), at);
        }
        public static IRenderer<B> Reinterpret<A, B>(this IRenderer<A> renderer) where A : unmanaged where B : unmanaged => new As<A, B>(renderer);
        public static ISurface<T> ToSurface<T>(this IRenderer<T> r) where T : unmanaged
        {
            if (typeof(T) != typeof(ColorBgra)) throw new NotSupportedException(typeof(T).Name);
            var made = new Surface(r.Width, r.Height);
            r.Render((ISurface<T>)(object)made);
            return (ISurface<T>)(object)made;
        }
    }
}

namespace PaintDotNet
{
    public interface IPluginSupportInfoProvider { IPluginSupportInfo GetPluginSupportInfo(); }
    public class RectInt32InvalidatedEventArgs : EventArgs { public RectInt32InvalidatedEventArgs(RectInt32 rect) => Rect = rect; public RectInt32 Rect { get; } }
    public sealed class DocumentRendererInvalidatedEventArgs : EventArgs { }

    // ----------------------------------------------------------------------------------- layers
    public abstract class Layer : IDisposable, ICloneable
    {
        string _name = "Layer"; bool _visible = true, _background; byte _opacity = 255; LayerBlendMode _mode; int _quiet;
        internal Layer(int width, int height) { Width = width; Height = height; }
        protected Layer(Layer copyMe) : this(copyMe.Width, copyMe.Height)
        {
            _name = copyMe._name; _visible = copyMe._visible; _background = copyMe._background; _opacity = copyMe._opacity; _mode = copyMe._mode;
            Metadata.ReplaceWithDataFrom(copyMe.Metadata);
        }
        void Put<T>(ref T at, T value, string name)
        {
            if (EqualityComparer<T>.Default.Equals(at, value)) return;
            OnPropertyChanging(name); at = value; OnPropertyChanged(name);
        }
        public bool IsDisposed { get; private set; }
        public bool IsBackground { get => _background; set => Put(ref _background, value, nameof(IsBackground)); }
        public byte Opacity { get => _opacity; set => Put(ref _opacity, value, nameof(Opacity)); }
        public LayerBlendMode BlendMode { get => _mode; set => Put(ref _mode, value, nameof(BlendMode)); }
        public string Name { get => _name; set => Put(ref _name, value, nameof(Name)); }
        public bool Visible { get => _visible; set => Put(ref _visible, value, nameof(Visible)); }
        public int Width { get; }
        public int Height { get; }
        public Size Size => new(Width, Height);
        public Rectangle Bounds => new(0, 0, Width, Height);
        public Metadata Metadata { get; } = new();
        public event EventHandler<PropertyEventArgs> PropertyChanging, PropertyChanged;
        public event EventHandler RendererInvalidated;
        public event EventHandler<RectInt32InvalidatedEventArgs> Invalidated;
        public virtual object SaveProperties() => (_name, _visible, _background, _opacity, _mode);
        public void LoadProperties(object oldState) => LoadProperties(oldState, false);
        public virtual void LoadProperties(object oldState, bool suppressEvents)
        {
            if (suppressEvents) _quiet++;
            (Name, Visible, IsBackground, Opacity, BlendMode) = ((string, bool, bool, byte, LayerBlendMode))oldState;
            if (suppressEvents) _quiet--;
        }
        public void PushSuppressPropertyChanged() => _quiet++;
        public void PopSuppressPropertyChanged() => _quiet--;
        protected virtual void OnPropertyChanging(string propertyName) { if (_quiet == 0) PropertyChanging?.Invoke(this, new PropertyEventArgs(propertyName)); }
        protected virtual void OnPropertyChanged(string propertyName) { if (_quiet == 0) PropertyChanged?.Invoke(this, new PropertyEventArgs(propertyName)); }
        public void PerformPropertyChanged() => OnPropertyChanged("");
        protected void InvalidateRenderer() => OnRendererInvalidated();
        protected void OnRendererInvalidated() => RendererInvalidated?.Invoke(this, EventArgs.Empty);
        protected virtual void OnInvalidated(RectInt32 invalidRect) => Invalidated?.Invoke(this, new(invalidRect));
        public void Invalidate() => OnInvalidated(new RectInt32(0, 0, Width, Height));
        public void Invalidate(Rectangle roi) => OnInvalidated(new RectInt32(roi.X, roi.Y, roi.Width, roi.Height));
        public void Invalidate(RectInt32 roi) => OnInvalidated(roi);
        public void Invalidate(PdnRegion roi) => Invalidate(roi.GetBoundsInt());
        public abstract IRenderer<ColorBgra> CreateRenderer();
        internal abstract Surface Pixels { get; }
        // (onto what is there)
        public unsafe void Render(RenderArgs args, Rectangle roi)
        {
            var op = Document.OpOf(this);
            roi = Rectangle.Intersect(Rectangle.Intersect(roi, Bounds), args.Surface.Bounds);
            for (int y = roi.Top; y < roi.Bottom; y++) op.Apply(args.Surface.GetPointAddressUnchecked(roi.Left, y), args.Surface.GetPointAddressUnchecked(roi.Left, y), Pixels.GetPointAddressUnchecked(roi.Left, y), roi.Width);
        }
        public abstract object Clone();
        public void Dispose() { if (IsDisposed) return; IsDisposed = true; Dispose(true); GC.SuppressFinalize(this); }
        protected virtual void Dispose(bool disposing) { }

        public static BitmapLayer CreateBackgroundLayer(SizeInt32 size) => CreateBackgroundLayer(size.Width, size.Height);
        public static BitmapLayer CreateBackgroundLayer(int width, int height) => CreateBackgroundLayer(width, height, null);
        public static BitmapLayer CreateBackgroundLayer(SizeInt32 size, string name) => CreateBackgroundLayer(size.Width, size.Height, name);
        public static BitmapLayer CreateBackgroundLayer(int width, int height, string name) => new(width, height, ColorBgra.FromBgra(255, 255, 255, 255)) { Name = name ?? "Background", IsBackground = true };
        public static BitmapLayer CreateBackgroundLayer(Surface surface) => CreateBackgroundLayer(surface, false);
        public static BitmapLayer CreateBackgroundLayer(Surface surface, bool takeOwnership) => CreateBackgroundLayer(surface, takeOwnership, null);
        public static BitmapLayer CreateBackgroundLayer(Surface surface, bool takeOwnership, string name) => new(surface, takeOwnership) { Name = name ?? "Background", IsBackground = true };
    }

    public sealed class BitmapLayer : Layer, IDeserializationCallback
    {
        readonly Surface _surface;
        UserBlendOp _op;
        public Surface Surface => _surface;
        internal override Surface Pixels => _surface;
        public BitmapLayer(int width, int height) : this(new Surface(width, height), true) { }
        public BitmapLayer(Size size) : this(size.Width, size.Height) { }
        public BitmapLayer(SizeInt32 size) : this(size.Width, size.Height) { }
        public BitmapLayer(int width, int height, ColorBgra fillColor) : this(width, height) => _surface.Clear(fillColor);
        public BitmapLayer(Size size, ColorBgra fillColor) : this(size.Width, size.Height, fillColor) { }
        public BitmapLayer(SizeInt32 size, ColorBgra fillColor) : this(size.Width, size.Height, fillColor) { }
        public BitmapLayer(Surface surface) : this(surface, false) { }
        public BitmapLayer(Surface surface, bool takeOwnership) : base(surface.Width, surface.Height) => _surface = takeOwnership ? surface : surface.Clone();
        BitmapLayer(BitmapLayer of) : base(of) => _surface = of._surface.Clone();
        public override object Clone() => new BitmapLayer(this);
        protected override void Dispose(bool disposing) { if (disposing) _surface.Dispose(); base.Dispose(disposing); }
        public UserBlendOp BlendOp => _op ??= UserBlendOps.CreateBlendOp(UserBlendOps.FromLayerBlendMode(BlendMode));
        public void SetBlendOp(UserBlendOp blendOp)
        {
            foreach (LayerBlendMode mode in Enum.GetValues(typeof(LayerBlendMode))) if (UserBlendOps.FromLayerBlendMode(mode) == blendOp.GetType()) BlendMode = mode;
            _op = blendOp;
        }
        protected override void OnPropertyChanged(string propertyName) { _op = null; base.OnPropertyChanged(propertyName); }
        public override object SaveProperties() => base.SaveProperties();
        public override void LoadProperties(object oldState, bool suppressEvents) => base.LoadProperties(oldState, suppressEvents);
        public override IRenderer<ColorBgra> CreateRenderer() => _surface;
        void IDeserializationCallback.OnDeserialization(object sender) { }
    }

    public abstract class LayerListBase : ArrayList
    {
        internal LayerListBase() { }
        public event EventHandler Changing, Changed;
        public event IndexEventHandler Inserted, RemovingAt, RemovedAt;
        void Do(Action how) { Changing?.Invoke(this, EventArgs.Empty); how(); Changed?.Invoke(this, EventArgs.Empty); }
        public override object this[int index] { get => base[index]; set => Do(() => base[index] = value); }
        public override int Add(object value) { Insert(Count, value); return Count - 1; }
        public override void AddRange(ICollection c) => InsertRange(Count, c);
        public override void Clear() { while (Count > 0) RemoveAt(Count - 1); }
        public override bool Contains(object item) => base.Contains(item);
        public override void Insert(int index, object value) => Do(() => { base.Insert(index, value); Inserted?.Invoke(this, new IndexEventArgs(index)); });
        public override void InsertRange(int index, ICollection c) { foreach (var one in c) Insert(index++, one); }
        public override void RemoveAt(int index) => Do(() => { RemovingAt?.Invoke(this, new IndexEventArgs(index)); base.RemoveAt(index); RemovedAt?.Invoke(this, new IndexEventArgs(index)); });
        public override void RemoveRange(int index, int count) { while (count-- > 0) RemoveAt(index); }
        public override void Reverse() => Do(() => base.Reverse(0, Count));
        public override void Reverse(int index, int count) => Do(() => base.Reverse(index, count));
        public override void SetRange(int index, ICollection c) => Do(() => base.SetRange(index, c));
        public override void Sort() => throw new NotSupportedException();
        public override void Sort(int index, int count, IComparer comparer) => Do(() => base.Sort(index, count, comparer));
        public override void Sort(IComparer comparer) => Do(() => base.Sort(0, Count, comparer));
        public override void TrimToSize() => base.TrimToSize();
    }

    public sealed class LayerList : LayerListBase, IList<Layer>, IReadOnlyList<Layer>
    {
        readonly Document _of;
        public LayerList(Document parent) => _of = parent;
        void Fits(Layer layer)
        {
            if (layer == null) throw new ArgumentNullException(nameof(layer));
            if (_of != null && (layer.Width != _of.Width || layer.Height != _of.Height)) throw new ArgumentException("The layer has another size than the picture");
        }
        public new Layer this[int index] { get => (Layer)base[index]; set { Fits(value); base[index] = value; } }
        public void Add(Layer item) { Fits(item); base.Add(item); }
        public override int Add(object value) { Fits((Layer)value); return base.Add(value); }
        public void AddRange(IEnumerable<Layer> layers) { foreach (var one in layers) Add(one); }
        public bool Contains(Layer item) => base.Contains(item);
        public void CopyTo(Layer[] array, int arrayIndex) => base.CopyTo(array, arrayIndex);
        public Layer GetAt(int index) => this[index];
        public int IndexOf(Layer layer) => base.IndexOf(layer);
        public void Insert(int index, Layer item) { Fits(item); base.Insert(index, item); }
        public void InsertRange(int index, IEnumerable<Layer> layers) { foreach (var one in layers) Insert(index++, one); }
        public void Move(int oldIndex, int newIndex) { var one = this[oldIndex]; RemoveAt(oldIndex); Insert(newIndex, one); }
        public bool Remove(Layer item) { int at = IndexOf(item); if (at >= 0) RemoveAt(at); return at >= 0; }
        public void SetAt(int index, Layer newValue) => this[index] = newValue;
        public void SwapAt(int a, int b) => (this[a], this[b]) = (this[b], this[a]);
        public new Layer[] ToArray() => base.ToArray().Cast<Layer>().ToArray();
        public new Enumerator GetEnumerator() => new(this);
        IEnumerator<Layer> IEnumerable<Layer>.GetEnumerator() => GetEnumerator();
        public struct Enumerator : IEnumerator<Layer>
        {
            readonly LayerList _of; int _at;
            internal Enumerator(LayerList of) { _of = of; _at = -1; }
            public Layer Current => _of[_at];
            object IEnumerator.Current => Current;
            public bool MoveNext() => ++_at < _of.Count;
            public void Reset() => _at = -1;
            public void Dispose() { }
        }
    }

    // ----------------------------------------------------------------------------------- the picture
    public sealed class Document : IDisposable, ICloneable
    {
        public const double CmPerInch = 2.54, MinimumDpu = 0.01, MaximumDpu = 65536;
        IColorContext _colors;
        public Document(int width, int height) { Width = width; Height = height; Layers = new(this); Layers.Changed += (_, _) => Dirty = true; }
        public Document(Size size) : this(size.Width, size.Height) { }
        public Document(SizeInt32 size) : this(size.Width, size.Height) { }
        public int Width { get; }
        public int Height { get; }
        public Size Size => new(Width, Height);
        public Rectangle Bounds => new(0, 0, Width, Height);
        public LayerList Layers { get; }
        public Metadata Metadata { get; } = new();
        public bool IsDisposed { get; private set; }
        public void Dispose() { if (IsDisposed) return; IsDisposed = true; foreach (var layer in Layers) layer.Dispose(); }
        public string Header => "";
        public string CustomHeaders { get; set; } = "";
        public Version SavedWithVersion => PdnInfo.GetVersion();
        public static byte[] MagicBytes => "PDN3"u8.ToArray();
        bool _dirty;
        public bool Dirty { get => _dirty; set { if (_dirty == value) return; _dirty = value; DirtyChanged?.Invoke(this, EventArgs.Empty); } }
        public event EventHandler DirtyChanged;
        public event EventHandler<DocumentRendererInvalidatedEventArgs> RendererInvalidated;
        public event EventHandler<RectInt32InvalidatedEventArgs> Invalidated;
        public void Invalidate() => Invalidate(new RectInt32(0, 0, Width, Height));
        public void Invalidate(RectInt32 roi) { RendererInvalidated?.Invoke(this, new()); Invalidated?.Invoke(this, new(roi)); }
        public void Invalidate(Rectangle roi) => Invalidate(new RectInt32(roi.X, roi.Y, roi.Width, roi.Height));
        public void Invalidate(Rectangle[] roi) { foreach (var r in roi) Invalidate(r); }
        public void Invalidate(RectangleF roi) => Invalidate(Rectangle.Ceiling(roi));
        public void Invalidate(RectangleF[] roi) { foreach (var r in roi) Invalidate(r); }
        public void Invalidate(PdnRegion roi) => Invalidate(roi.GetBoundsInt());

        // ------------------------------------------------------------------------------- how large it is in reality
        MeasurementUnit _unit = MeasurementUnit.Inch; double _x = 96, _y = 96;
        public static MeasurementUnit DefaultDpuUnit => MeasurementUnit.Inch;
        public static double DefaultDpi => 96;
        public static double DefaultDpcm => 96 / CmPerInch;
        public static Resolution DefaultResolution => new(96, 96, MeasurementUnit.Inch);
        public Resolution Resolution => new(DpuX, DpuY, DpuUnit);
        public MeasurementUnit DpuUnit { get => _unit; set { _unit = value; if (value == MeasurementUnit.Pixel) _x = _y = 1; } }
        public double DpuX { get => _x; set => _x = Math.Clamp(value, MinimumDpu, MaximumDpu); }
        public double DpuY { get => _y; set => _y = Math.Clamp(value, MinimumDpu, MaximumDpu); }
        public double PhysicalWidth => Width / DpuX;
        public double PhysicalHeight => Height / DpuY;
        public static double InchesToCentimeters(double inches) => inches * CmPerInch;
        public static double CentimetersToInches(double centimeters) => centimeters / CmPerInch;
        public static double DotsPerInchToDotsPerCm(double dpi) => dpi / CmPerInch;
        public static double DotsPerCmToDotsPerInch(double dpcm) => dpcm * CmPerInch;
        public static double GetDefaultDpu(MeasurementUnit units) => units switch { MeasurementUnit.Pixel => 1, MeasurementUnit.Centimeter => DefaultDpcm, _ => DefaultDpi };
        public static double PixelToPhysical(double pixel, MeasurementUnit resultUnit, MeasurementUnit dpuUnit, double dpu)
        {
            if (resultUnit == MeasurementUnit.Pixel) return pixel;
            if (dpuUnit == MeasurementUnit.Pixel) return pixel / GetDefaultDpu(resultUnit);
            return resultUnit == dpuUnit ? pixel / dpu : resultUnit == MeasurementUnit.Inch ? CentimetersToInches(pixel / dpu) : InchesToCentimeters(pixel / dpu);
        }
        public double PixelToPhysicalX(double pixel, MeasurementUnit resultUnit) => PixelToPhysical(pixel, resultUnit, DpuUnit, DpuX);
        public double PixelToPhysicalY(double pixel, MeasurementUnit resultUnit) => PixelToPhysical(pixel, resultUnit, DpuUnit, DpuY);
        public static double ConvertMeasurement(double sourceLength, MeasurementUnit sourceUnits, MeasurementUnit basisDpuUnits, double basisDpu, MeasurementUnit resultDpuUnits)
        {
            double pixels = sourceUnits == MeasurementUnit.Pixel ? sourceLength : sourceLength / PixelToPhysical(1, sourceUnits, basisDpuUnits, basisDpu);
            return PixelToPhysical(pixels, resultDpuUnits, basisDpuUnits, basisDpu);
        }
        public double PixelAreaToPhysicalArea(double area, MeasurementUnit resultUnit) => area * PixelToPhysicalX(1, resultUnit) * PixelToPhysicalY(1, resultUnit);

        // ------------------------------------------------------------------------------- what is in it
        public void ReplaceMetadataFrom(Document other)
        {
            Metadata.ReplaceWithDataFrom(other.Metadata);
            (DpuUnit, DpuX, DpuY, CustomHeaders, _colors) = (other.DpuUnit, other.DpuX, other.DpuY, other.CustomHeaders, other._colors);
        }
        public void ClearMetaData() { Metadata.Clear(); CustomHeaders = ""; }
        public IColorContext GetColorContext() => _colors ?? Srgb.It;
        public void SetColorContext(IColorContext colorContext) => _colors = colorContext;
        public Document Clone()
        {
            var made = new Document(Width, Height);
            made.ReplaceMetadataFrom(this);
            foreach (var layer in Layers) made.Layers.Add((Layer)layer.Clone());
            return made;
        }
        object ICloneable.Clone() => Clone();

        internal static UserBlendOp OpOf(Layer layer)
        {
            var op = layer is BitmapLayer b ? b.BlendOp : UserBlendOps.CreateBlendOp(UserBlendOps.FromLayerBlendMode(layer.BlendMode));
            return layer.Opacity == 255 ? op : op.CreateWithOpacity(layer.Opacity);
        }
        unsafe void Make(RegionPtr<ColorBgra> to, Point2Int32 at)
        {
            var seen = Layers.ToArray().Where(l => l.Visible).Select(l => (l.Pixels, OpOf(l))).ToArray();
            Parallel.For(0, to.Height, y =>
            {
                var row = to.GetRowPtr(y);
                new Span<ColorBgra>(row, to.Width).Clear();
                foreach (var (pixels, op) in seen) op.Apply(row, row, pixels.GetPointAddressUnchecked(at.X, at.Y + y), to.Width);
            });
        }
        sealed class All : IRenderer<ColorBgra>
        {
            readonly Document _of;
            public All(Document of) => _of = of;
            public int Width => _of.Width;
            public int Height => _of.Height;
            public void Render(RegionPtr<ColorBgra> dst, Point2Int32 at)
            {
                if (at.X < 0 || at.Y < 0 || at.X + dst.Width > Width || at.Y + dst.Height > Height) throw new ArgumentOutOfRangeException(nameof(at));
                _of.Make(dst, at);
            }
        }
        public IRenderer<ColorBgra> CreateRenderer() => new All(this);
        public void Flatten(Surface dst) { if (dst.Size != Size) throw new ArgumentException("another size"); CreateRenderer().Render(dst); }
        public Document Flatten()
        {
            var made = new Document(Width, Height);
            made.ReplaceMetadataFrom(this);
            var layer = Layer.CreateBackgroundLayer(Width, Height);
            Flatten(layer.Surface);
            made.Layers.Add(layer);
            return made;
        }
        public void Render(RenderArgs args) => Render(args, true);
        public void Render(RenderArgs args, bool clearBackground) => Render(args, new[] { args.Bounds }, 0, 1, clearBackground);
        public void Render(RenderArgs args, Rectangle[] roi, int startIndex, int length, bool clearBackground)
        {
            for (int i = startIndex; i < startIndex + length; i++)
            {
                if (clearBackground) args.Surface.Clear(roi[i], ColorBgra.FromBgra(0, 0, 0, 0));
                foreach (var layer in Layers) if (layer.Visible) layer.Render(args, roi[i]);
            }
        }

        // ------------------------------------------------------------------------------- from Windows' own pictures
        public static Document FromImage(Image image) => FromGdipImage(image, true);
        public static Document FromGdipImage(Image image, bool detectDishonestAlpha = true)
        {
            var made = new Document(image.Width, image.Height);
            var layer = Layer.CreateBackgroundLayer(image.Width, image.Height);
            layer.Surface.Clear(ColorBgra.FromBgra(0, 0, 0, 0));
            // (drawing it would round the colours of what is half see-through: only those made of lines are drawn)
            using (var drawn = image is Bitmap ? null : new Bitmap(image.Width, image.Height, PixelFormat.Format32bppArgb))
            {
                if (drawn != null) using (var g = Graphics.FromImage(drawn)) g.DrawImage(image, new Rectangle(0, 0, image.Width, image.Height));
                using var read = Surface.CopyFromBitmap(drawn ?? (Bitmap)image, detectDishonestAlpha);
                layer.Surface.CopySurface(read);
            }
            made.Layers.Add(layer);
            (made.DpuUnit, made.DpuX, made.DpuY) = (MeasurementUnit.Inch, image.HorizontalResolution > 0 ? image.HorizontalResolution : 96, image.VerticalResolution > 0 ? image.VerticalResolution : 96);
            try { made.Metadata.AddExifValues(image.PropertyItems); } catch { }
            return made;
        }
        public static Document FromStream(Stream stream) => throw new NotSupportedException("The Skin Maker opens .pdn files itself");
        public void SaveToStream(Stream stream) => throw new NotSupportedException("The Skin Maker saves .pdn files itself");
        public void SaveToStream(Stream output, IOEventHandler callback) => SaveToStream(output);
    }
    public static class DocumentExtensions { public static SizeInt32 Size(this Document d) => new(d.Width, d.Height); public static RectInt32 Bounds(this Document d) => new(0, 0, d.Width, d.Height); }

    // ----------------------------------------------------------------------------------- formats
    [Flags] public enum FileTypeFlags : long { None = 0, SupportsLayers = 1, SupportsCustomHeaders = 2, SupportsSaving = 4, SupportsLoading = 8, SavesWithProgress = 16 }

    public sealed record FileTypeOptions : PluginOptions
    {
        static string Dotted(string e) => e.StartsWith('.') ? e : "." + e;
        public FileTypeOptions() { }
        public bool SupportsLayers { get; set; }
        public bool SupportsCancellation { get; set; }
        public IReadOnlyList<string> LoadExtensions { get; set; }
        public bool SupportsLoading => LoadExtensions is { Count: > 0 };
        public IReadOnlyList<string> SaveExtensions { get; set; }
        public bool SupportsSaving => SaveExtensions is { Count: > 0 };
        public string DefaultSaveExtension => SupportsSaving ? Dotted(SaveExtensions[0]) : null;
        public bool CanLoadExtension(string loadExt) => LoadExtensions?.Any(e => Dotted(e).Equals(Dotted(loadExt), StringComparison.OrdinalIgnoreCase)) == true;
        public bool CanSaveExtension(string saveExt) => SaveExtensions?.Any(e => Dotted(e).Equals(Dotted(saveExt), StringComparison.OrdinalIgnoreCase)) == true;
    }

    [Serializable]
    public class SaveConfigToken : ICloneable, IDeserializationCallback
    {
        public SaveConfigToken() { }
        protected SaveConfigToken(SaveConfigToken copyMe) { }
        public virtual object Clone() => new SaveConfigToken(this);
        public virtual void Validate() { }
        void IDeserializationCallback.OnDeserialization(object sender) { }
    }

    public class SaveConfigWidget : UserControl
    {
        protected SaveConfigToken token;
        protected FileType fileType;
        bool _quiet;
        public SaveConfigWidget() { InitFileType(); }
        internal SaveConfigWidget(FileType of) { fileType = of; InitFileType(); }
        public SaveConfigToken Token { get => token; set { token = value; _quiet = true; try { InitWidgetFromToken(token); } finally { _quiet = false; } } }
        public FileType FileType => fileType;
        public event EventHandler TokenChanged;
        protected virtual void OnTokenChanged() => TokenChanged?.Invoke(this, EventArgs.Empty);
        public void UpdateToken() { if (_quiet) return; InitTokenFromWidget(); OnTokenChanged(); }
        internal SaveConfigToken Last() { InitTokenFromWidget(); return token; }
        protected virtual void InitFileType() { }
        protected virtual void InitWidgetFromToken(SaveConfigToken sourceToken) { }
        protected void InitWidgetFromToken() => InitWidgetFromToken(token);
        protected virtual void InitTokenFromWidget() { }
        protected override void Dispose(bool disposing) => base.Dispose(disposing);
        protected override void OnLoad(EventArgs e) => base.OnLoad(e);
    }
    public abstract class SaveConfigWidget<TFileType, TToken> : SaveConfigWidget where TFileType : FileType where TToken : SaveConfigToken
    {
        protected SaveConfigWidget(FileType fileType) : base(fileType) { }
        public new TToken Token { get => (TToken)base.Token; set => base.Token = value; }
        public new TFileType FileType => (TFileType)base.FileType;
        protected override void InitFileType() { }
        protected abstract void InitWidgetFromToken(TToken sourceToken);
        protected sealed override void InitWidgetFromToken(SaveConfigToken sourceToken) => InitWidgetFromToken((TToken)sourceToken);
        protected abstract TToken CreateTokenFromWidget();
        protected sealed override void InitTokenFromWidget() => token = CreateTokenFromWidget();
    }
    public sealed class NoSaveConfigWidget : SaveConfigWidget { public NoSaveConfigWidget() { } protected override void Dispose(bool disposing) => base.Dispose(disposing); }

    public abstract class FileType : IEquatable<FileType>
    {
        SaveConfigToken _last;
        protected FileType(string name, FileTypeOptions options) { Name = name; Options = options; }
        protected FileType(string name, FileTypeFlags flags, string[] extensions) : this(name, new FileTypeOptions
        {
            SupportsLayers = flags.HasFlag(FileTypeFlags.SupportsLayers), LoadExtensions = flags.HasFlag(FileTypeFlags.SupportsLoading) ? extensions : Array.Empty<string>(),
            SaveExtensions = flags.HasFlag(FileTypeFlags.SupportsSaving) ? extensions : Array.Empty<string>(),
        }) { _more = flags & (FileTypeFlags.SupportsCustomHeaders | FileTypeFlags.SavesWithProgress); _all = extensions; }
        readonly FileTypeFlags _more; readonly string[] _all;
        public FileTypeOptions Options { get; }
        public string Name { get; }
        public FileTypeFlags Flags => _more | (SupportsLayers ? FileTypeFlags.SupportsLayers : 0) | (SupportsSaving ? FileTypeFlags.SupportsSaving : 0) | (SupportsLoading ? FileTypeFlags.SupportsLoading : 0);
        public string[] Extensions => _all ?? (Options.LoadExtensions ?? Array.Empty<string>()).Concat(Options.SaveExtensions ?? Array.Empty<string>()).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        public string DefaultExtension => Options.DefaultSaveExtension ?? Extensions.FirstOrDefault();
        public bool SupportsConfiguration => CreateDefaultSaveConfigToken().GetType() != typeof(SaveConfigToken);
        public bool SupportsLayers => Options.SupportsLayers;
        public bool SupportsCustomHeaders => _more.HasFlag(FileTypeFlags.SupportsCustomHeaders);
        public bool SupportsSaving => Options.SupportsSaving;
        public bool SupportsLoading => Options.SupportsLoading;
        public bool SavesWithProgress => _more.HasFlag(FileTypeFlags.SavesWithProgress);
        public sealed override bool Equals(object obj) => Equals(obj as FileType);
        public bool Equals(FileType other) => other is not null && GetType() == other.GetType() && Name == other.Name;
        public static bool operator ==(FileType a, FileType b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(FileType a, FileType b) => !(a == b);
        public sealed override int GetHashCode() => HashCode.Combine(GetType(), Name);
        protected Bitmap Quantize(Surface quantizeMe, int ditherLevel, int maxColors, bool enableTransparency, ProgressEventHandler progressCallback) => FewColors.Make(quantizeMe, ditherLevel, maxColors, enableTransparency, p => progressCallback?.Invoke(this, new ProgressEventArgs(p)));
        protected Bitmap Quantize(Surface quantizeMe, int ditherAmount, int maxColors, ProgressEventHandler progressCallback) => Quantize(quantizeMe, ditherAmount, maxColors, true, progressCallback);
        public void Save(Document input, Stream output, SaveConfigToken token, Surface scratchSurface = null, ProgressEventHandler progressCallback = null, bool rememberToken = false)
        {
            if (!SupportsSaving) throw new NotSupportedException("It can only open files");
            token ??= CreateDefaultSaveConfigToken();
            using var mine = scratchSurface == null ? new Surface(input.Width, input.Height) : null;
            OnSave(input, output, token, scratchSurface ?? mine, progressCallback ?? ((_, _) => { }));
            if (rememberToken) _last = (SaveConfigToken)token.Clone();
        }
        protected virtual void OnSave(Document input, Stream output, SaveConfigToken token, Surface scratchSurface, ProgressEventHandler progressCallback) => OnSave(input, output, token, progressCallback);
        protected virtual void OnSave(Document input, Stream output, SaveConfigToken token, ProgressEventHandler progressCallback) => throw new NotSupportedException();
        protected virtual SaveConfigToken GetSaveConfigTokenFromSerializablePortion(object portion) => (SaveConfigToken)portion;
        protected virtual object GetSerializablePortionOfSaveConfigToken(SaveConfigToken token) => token;
        public virtual SaveConfigWidget CreateSaveConfigWidget() => new NoSaveConfigWidget();
        public SaveConfigToken GetLastSaveConfigToken() => (SaveConfigToken)_last?.Clone() ?? CreateDefaultSaveConfigToken();
        public SaveConfigToken CreateDefaultSaveConfigToken() => OnCreateDefaultSaveConfigToken();
        protected virtual SaveConfigToken OnCreateDefaultSaveConfigToken() => new();
        public Document Load(Stream input) => SupportsLoading ? OnLoad(input) : throw new NotSupportedException("It can only save files");
        protected abstract Document OnLoad(Stream input);
        static string Filter(string name, IEnumerable<string> all) { var some = string.Join(";", all.Select(e => "*" + (e.StartsWith('.') ? e : "." + e))); return $"{name} ({some})|{some}"; }
        public string GetOpenDialogFilterText() => Filter(Name, Options.LoadExtensions ?? Array.Empty<string>());
        public string GetSaveDialogFilterText() => Filter(Name, Options.SaveExtensions ?? Array.Empty<string>());
        public virtual bool IsReflexive(SaveConfigToken token) => false;
        public bool SupportsExtension(string ext) => Options.CanLoadExtension(ext) || Options.CanSaveExtension(ext);
        internal object Kept(SaveConfigToken token) => GetSerializablePortionOfSaveConfigToken(token);
    }

    public abstract class FileType<TToken, TWidget> : FileType where TToken : SaveConfigToken where TWidget : SaveConfigWidget
    {
        protected FileType(string name, FileTypeOptions options) : base(name, options) { }
        protected FileType(string name, FileTypeFlags flags, string[] extensions) : base(name, flags, extensions) { }
        protected abstract void OnSaveT(Document input, Stream output, TToken token, Surface scratchSurface, ProgressEventHandler progressCallback);
        protected sealed override void OnSave(Document input, Stream output, SaveConfigToken token, Surface scratchSurface, ProgressEventHandler progressCallback) => OnSaveT(input, output, (TToken)token, scratchSurface, progressCallback);
        public void Save(Document input, Stream output, TToken token, Surface scratchSurface, ProgressEventHandler progressCallback, bool rememberToken) => base.Save(input, output, token, scratchSurface, progressCallback, rememberToken);
        protected abstract TWidget OnCreateSaveConfigWidgetT();
        public sealed override SaveConfigWidget CreateSaveConfigWidget() => OnCreateSaveConfigWidgetT();
        protected abstract TToken OnCreateDefaultSaveConfigTokenT();
        protected sealed override SaveConfigToken OnCreateDefaultSaveConfigToken() => OnCreateDefaultSaveConfigTokenT();
        public new TToken CreateDefaultSaveConfigToken() => (TToken)base.CreateDefaultSaveConfigToken();
        protected virtual TToken GetSaveConfigTokenFromSerializablePortionT(object portion) => (TToken)portion;
        protected sealed override SaveConfigToken GetSaveConfigTokenFromSerializablePortion(object portion) => GetSaveConfigTokenFromSerializablePortionT(portion);
        protected virtual object GetSerializablePortionOfSaveConfigToken(TToken token) => token;
        protected sealed override object GetSerializablePortionOfSaveConfigToken(SaveConfigToken token) => GetSerializablePortionOfSaveConfigToken((TToken)token);
        protected virtual bool IsReflexive(TToken token) => false;
        public sealed override bool IsReflexive(SaveConfigToken token) => IsReflexive((TToken)token);
    }

    [Serializable]
    public sealed class PropertyBasedSaveConfigToken : SaveConfigToken
    {
        public PropertyBasedSaveConfigToken(PropertyCollection props) => Properties = props.Clone();
        public PropertyCollection Properties { get; }
        public IEnumerable<string> PropertyNames => Properties.PropertyNames;
        public Property GetProperty(object propertyName) => Properties[propertyName];
        public T GetProperty<T>(object propertyName) where T : Property => (T)Properties[propertyName];
        public bool SetPropertyValue(object propertyName, object newValue) { var p = Properties[propertyName]; if (p == null || p.ReadOnly) return false; p.Value = newValue; return true; }
        public override object Clone() => new PropertyBasedSaveConfigToken(Properties);
    }
    public sealed class PropertyBasedSaveConfigWidget : SaveConfigWidget<PropertyBasedFileType, PropertyBasedSaveConfigToken>
    {
        PropertyBasedSaveConfigToken _it;
        internal PropertyBasedSaveConfigWidget(FileType of) : base(of) { }
        protected override void InitWidgetFromToken(PropertyBasedSaveConfigToken sourceToken) => _it = sourceToken;
        protected override PropertyBasedSaveConfigToken CreateTokenFromWidget() => _it;
        protected override void OnLayout(LayoutEventArgs e) => base.OnLayout(e);
    }
    public abstract class PropertyBasedFileType : FileType<PropertyBasedSaveConfigToken, PropertyBasedSaveConfigWidget>
    {
        protected PropertyBasedFileType(string name, FileTypeOptions options) : base(name, options) { }
        protected PropertyBasedFileType(string name, FileTypeFlags flags, string[] extensions) : base(name, flags, extensions) { }
        public abstract PropertyCollection OnCreateSavePropertyCollection();
        public PropertyCollection CreateSavePropertyCollection() => OnCreateSavePropertyCollection().Clone();
        public static ControlInfo CreateDefaultSaveConfigUI(PropertyCollection props) => ControlInfo.CreateDefaultConfigUI(props);
        public virtual ControlInfo OnCreateSaveConfigUI(PropertyCollection props) => CreateDefaultSaveConfigUI(props);
        public ControlInfo CreateSaveConfigUI(PropertyCollection props) => OnCreateSaveConfigUI(props.Clone()).Clone();
        protected sealed override PropertyBasedSaveConfigToken OnCreateDefaultSaveConfigTokenT() => new(CreateSavePropertyCollection());
        protected sealed override PropertyBasedSaveConfigWidget OnCreateSaveConfigWidgetT() => new(this);
        protected override PropertyBasedSaveConfigToken GetSaveConfigTokenFromSerializablePortionT(object portion) => (PropertyBasedSaveConfigToken)portion;
        protected override object GetSerializablePortionOfSaveConfigToken(PropertyBasedSaveConfigToken token) => token;
        protected virtual bool ShouldSerializeTokenProperty(Property property) => true;
    }

    public interface IFileTypeFactory { FileType[] GetFileTypeInstances(); }
    public interface IFileTypeFactory2 { FileType[] GetFileTypeInstances(IFileTypeHost host); }
    public interface IFileTypeHost { IServiceProvider Services { get; } }
    public interface IFileTypeSaveToken { }
    public interface IFileType { Document Load(Stream input); void Save(Document input, Stream output, IFileTypeSaveToken token, ProgressEventHandler progressCallback = null); }
    public interface IFileTypeInfo : IEquatable<IFileTypeInfo>
    {
        Type Type { get; }
        string AssemblyLocation { get; }
        string Name { get; }
        FileTypeOptions Options { get; }
        IPluginSupportInfo SupportInfo { get; }
        bool IsBuiltIn { get; }
        FileType GetInstance();
    }
    public interface IFileTypesService { IReadOnlyList<IFileTypeInfo> FileTypes { get; } IFileTypeInfo FindFileTypeForLoadingExtension(string ext); IFileTypeInfo FindFileTypeForSavingExtension(string ext); }
    public interface IJpegFileTypeSaveToken : IFileTypeSaveToken { int Quality { get; set; } JpegYCrCbSubsamplingOption YCrCbSubsampling { get; set; } }
    public interface IJpegFileType : IFileType { IJpegFileTypeSaveToken CreateSaveToken(); }
    public enum PngBitDepth { AutoDetect, Bpp32, Bpp24, Bpp8, Bpp4, Bpp2, Bpp1 }
    public enum PngQuantizationAlgorithm { MedianCut, Octree }
    public interface IPngFileTypeSaveToken : IFileTypeSaveToken { PngBitDepth BitDepth { get; set; } PngQuantizationAlgorithm QuantizationAlgorithm { get; set; } int DitherLevel { get; set; } byte AlphaThreshold { get; set; } bool Interlaced { get; set; } }
    public interface IPngFileType : IFileType { IPngFileTypeSaveToken CreateSaveToken(); }

    public static class FileTypeExtensions
    {
        public static Surface LoadAsSurface(this FileType fileType, Stream input) { using var read = fileType.Load(input); var made = new Surface(read.Width, read.Height); read.Flatten(made); return made; }
        public static IBitmap<ColorBgra32> LoadAsBitmapBgra32(this FileType fileType, Stream input)
        {
            using var read = fileType.LoadAsSurface(input);
            var made = new Picture<ColorBgra32>(read.Width, read.Height);
            unsafe { using var l = ((IBitmap<ColorBgra32>)made).Lock(new RectInt32(0, 0, read.Width, read.Height), BitmapLockOptions.Write); for (int y = 0; y < read.Height; y++) System.Buffer.MemoryCopy(read.GetRowPointer(y), (byte*)l.Buffer + (long)y * l.BufferStride, 4L * read.Width, 4L * read.Width); }
            return made;
        }
    }
    public static class FileTypesServiceExtensions
    {
        public static IFileTypeInfo GetJpegFileType(this IFileTypesService s) => s.FindFileTypeForLoadingExtension(".jpg");
        public static IFileTypeInfo GetPngFileType(this IFileTypesService s) => s.FindFileTypeForLoadingExtension(".png");
        static T Of<T>(IFileTypesService s, string path, Func<FileType, Stream, T> how) { var type = s.FindFileTypeForLoadingExtension(Path.GetExtension(path)) ?? throw new NotSupportedException(path); using var from = File.OpenRead(path); return how(type.GetInstance(), from); }
        static T Or<T>(Func<T> how) where T : class { try { return how(); } catch { return null; } }
        public static Surface LoadFileAsSurface(this IFileTypesService s, string filePath) => Of(s, filePath, (t, f) => t.LoadAsSurface(f));
        public static Surface TryLoadFileAsSurface(this IFileTypesService s, string filePath) => Or(() => s.LoadFileAsSurface(filePath));
        public static IBitmap<ColorBgra32> LoadFileAsBitmapBgra32(this IFileTypesService s, string filePath) => Of(s, filePath, (t, f) => t.LoadAsBitmapBgra32(f));
        public static IBitmap<ColorBgra32> TryLoadFileAsBitmapBgra32(this IFileTypesService s, string filePath) => Or(() => s.LoadFileAsBitmapBgra32(filePath));
    }

    // ----------------------------------------------------------------------------------- what Windows can read and write itself, for plugins that ask for it
    class WindowsFormat : FileType
    {
        readonly ImageFormat _as;
        public WindowsFormat(string name, ImageFormat as_, params string[] extensions) : base(name, FileTypeFlags.SupportsLoading | FileTypeFlags.SupportsSaving, extensions) => _as = as_;
        protected override Document OnLoad(Stream input) { using var image = Image.FromStream(input); return Document.FromImage(image); }
        protected override void OnSave(Document input, Stream output, SaveConfigToken token, Surface scratch, ProgressEventHandler progress) { input.Flatten(scratch); Write(scratch, output, 95); }
        protected void Write(Surface of, Stream output, int quality)
        {
            using var picture = of.CreateAliasedBitmap(of.Bounds, !_as.Equals(ImageFormat.Jpeg));
            using var all = new MemoryStream();         // (GDI+ wants to jump about in it)
            if (_as.Equals(ImageFormat.Jpeg))
            {
                using var how = new EncoderParameters(1) { Param = { [0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, (long)quality) } };
                picture.Save(all, ImageCodecInfo.GetImageEncoders().First(c => c.FormatID == ImageFormat.Jpeg.Guid), how);
            }
            else picture.Save(all, _as);
            all.Position = 0;
            all.CopyTo(output);
        }
    }
    sealed class JpegFormat : WindowsFormat, IJpegFileType
    {
        sealed class Wish : IJpegFileTypeSaveToken { public int Quality { get; set; } = 95; public JpegYCrCbSubsamplingOption YCrCbSubsampling { get; set; } }
        public JpegFormat() : base("JPEG", ImageFormat.Jpeg, ".jpg", ".jpeg", ".jpe", ".jfif") { }
        public IJpegFileTypeSaveToken CreateSaveToken() => new Wish();
        void IFileType.Save(Document input, Stream output, IFileTypeSaveToken token, ProgressEventHandler progress) { using var flat = new Surface(input.Width, input.Height); input.Flatten(flat); Write(flat, output, (token as IJpegFileTypeSaveToken)?.Quality ?? 95); }
    }
    sealed class PngFormat : WindowsFormat, IPngFileType
    {
        sealed class Wish : IPngFileTypeSaveToken { public PngBitDepth BitDepth { get; set; } public PngQuantizationAlgorithm QuantizationAlgorithm { get; set; } public int DitherLevel { get; set; } = 7; public byte AlphaThreshold { get; set; } = 128; public bool Interlaced { get; set; } }
        public PngFormat() : base("PNG", ImageFormat.Png, ".png") { }
        public IPngFileTypeSaveToken CreateSaveToken() => new Wish();
        void IFileType.Save(Document input, Stream output, IFileTypeSaveToken token, ProgressEventHandler progress)
        {
            using var flat = new Surface(input.Width, input.Height);
            input.Flatten(flat);
            if (token is not IPngFileTypeSaveToken { BitDepth: >= PngBitDepth.Bpp8 } few) { Write(flat, output, 0); return; }
            using var made = FewColors.Make(flat, few.DitherLevel, few.BitDepth switch { PngBitDepth.Bpp8 => 256, PngBitDepth.Bpp4 => 16, PngBitDepth.Bpp2 => 4, _ => 2 }, true, null, few.AlphaThreshold);
            using var all = new MemoryStream();
            made.Save(all, ImageFormat.Png);
            all.Position = 0;
            all.CopyTo(output);
        }
    }
    sealed record FormatInfo(FileType It, bool IsBuiltIn) : IFileTypeInfo
    {
        public Type Type => It.GetType();
        public string AssemblyLocation => Type.Assembly.Location;
        public string Name => It.Name;
        public FileTypeOptions Options => It.Options;
        public IPluginSupportInfo SupportInfo => It as IPluginSupportInfo;
        public FileType GetInstance() => It;
        bool IEquatable<IFileTypeInfo>.Equals(IFileTypeInfo o) => o is FormatInfo f && f.It == It;
    }

    // A picture with a table of colors (by halving the space of colors where most of them are).
    static unsafe class FewColors
    {
        sealed class Box
        {
            public List<(int Color, int Count)> In;
            public int Wide, Channel;
            public Box(List<(int, int)> of) { In = of; for (int c = 0; c < 24; c += 8) { int low = 255, high = 0; foreach (var (color, _) in of) { int v = color >> c & 255; low = Math.Min(low, v); high = Math.Max(high, v); } if (high - low > Wide) { Wide = high - low; Channel = c; } } }
            public long Weight => In.Sum(v => (long)v.Count);
            public Color Middle { get { long n = Math.Max(1, Weight), r = 0, g = 0, b = 0; foreach (var (color, count) in In) { b += (long)(color & 255) * count; g += (long)(color >> 8 & 255) * count; r += (long)(color >> 16 & 255) * count; } return Color.FromArgb((int)((r + n / 2) / n), (int)((g + n / 2) / n), (int)((b + n / 2) / n)); } }
        }
        public static Bitmap Make(Surface of, int dither, int most, bool clear, Action<double> said, int threshold = 128)
        {
            most = Math.Clamp(most, 2, 256);
            var counts = new Dictionary<int, int>();
            bool holes = false;
            for (int y = 0; y < of.Height; y++)
            {
                var row = of.GetRowPointer(y);
                for (int x = 0; x < of.Width; x++)
                {
                    if (clear && row[x].A < threshold) { holes = true; continue; }
                    int color = (int)(row[x].Bgra & 0xffffff);
                    if (counts.Count > 60000) color = color & 0xf8f8f8 | color >> 5 & 0x070707;
                    counts[color] = counts.GetValueOrDefault(color) + 1;
                }
            }
            said?.Invoke(30);
            var boxes = new List<Box> { new(counts.Select(c => (c.Key, c.Value)).DefaultIfEmpty((0, 1)).ToList()) };
            while (boxes.Count < most - (holes ? 1 : 0))
            {
                var wide = boxes.Where(b => b.Wide > 0).OrderByDescending(b => b.Wide * Math.Sqrt(b.Weight)).FirstOrDefault();
                if (wide == null) break;
                wide.In.Sort((a, b) => (a.Color >> wide.Channel & 255).CompareTo(b.Color >> wide.Channel & 255));
                long half = wide.Weight / 2, seen = 0;
                int at = 0;
                while (at < wide.In.Count - 2 && (seen += wide.In[at].Count) < half) at++;
                boxes.Remove(wide); boxes.Add(new(wide.In.GetRange(0, at + 1))); boxes.Add(new(wide.In.GetRange(at + 1, wide.In.Count - at - 1)));
            }
            var table = boxes.Select(b => b.Middle).ToList();
            int none = -1;
            if (holes) { none = table.Count; table.Add(Color.FromArgb(0, 0, 0, 0)); }
            said?.Invoke(50);
            var made = new Bitmap(of.Width, of.Height, PixelFormat.Format8bppIndexed);
            var palette = made.Palette;
            for (int i = 0; i < palette.Entries.Length; i++) palette.Entries[i] = i < table.Count ? table[i] : Color.Black;
            made.Palette = palette;
            var known = new Dictionary<int, byte>();
            int count = holes ? table.Count - 1 : table.Count;
            byte Nearest(int r, int g, int b)
            {
                int key = b | g << 8 | r << 16;
                if (known.TryGetValue(key, out var it)) return it;
                int best = int.MaxValue;
                for (int i = 0; i < count; i++) { int dr = table[i].R - r, dg = table[i].G - g, db = table[i].B - b, d = 3 * dr * dr + 6 * dg * dg + db * db; if (d < best) { best = d; it = (byte)i; } }
                if (known.Count < 1 << 20) known[key] = it;
                return it;
            }
            var data = made.LockBits(new Rectangle(0, 0, of.Width, of.Height), ImageLockMode.WriteOnly, PixelFormat.Format8bppIndexed);
            try
            {
                double part = Math.Clamp(dither, 0, 8) / 8.0;
                double[,] now = new double[of.Width + 2, 3], next = new double[of.Width + 2, 3];
                for (int y = 0; y < of.Height; y++)
                {
                    var row = of.GetRowPointer(y);
                    var to = (byte*)data.Scan0 + (long)y * data.Stride;
                    Array.Clear(next);
                    for (int x = 0; x < of.Width; x++)
                    {
                        if (none >= 0 && row[x].A < threshold) { to[x] = (byte)none; continue; }
                        int r = (int)Math.Clamp(row[x].R + now[x + 1, 0] + 0.5, 0, 255), g = (int)Math.Clamp(row[x].G + now[x + 1, 1] + 0.5, 0, 255), b = (int)Math.Clamp(row[x].B + now[x + 1, 2] + 0.5, 0, 255);
                        var it = Nearest(r, g, b);
                        to[x] = it;
                        if (part == 0) continue;
                        for (int c = 0; c < 3; c++)
                        {
                            double off = part * (c == 0 ? r - table[it].R : c == 1 ? g - table[it].G : b - table[it].B);
                            now[Math.Min(x + 2, of.Width + 1), c] += off * 7 / 16; next[x, c] += off * 3 / 16; next[x + 1, c] += off * 5 / 16; next[Math.Min(x + 2, of.Width + 1), c] += off / 16;
                        }
                    }
                    (now, next) = (next, now);
                    if (y % 64 == 0) said?.Invoke(50 + 50.0 * y / of.Height);
                }
            }
            finally { made.UnlockBits(data); }
            said?.Invoke(100);
            return made;
        }
    }
}

// The words of some formats that come with Paint.NET (they ask for them, and have English ones of their own).
namespace PaintDotNet.Avif
{
    public enum AvifFileTypeStringNames : long
    {
        Reserved = 0, ChromaSubsampling_420_DisplayName, ChromaSubsampling_422_DisplayName, ChromaSubsampling_444_DisplayName, ChromaSubsampling_DisplayName, EncoderPreset_DisplayName, EncoderPreset_Fast_DisplayName, EncoderPreset_Medium_DisplayName,
        EncoderPreset_Slow_DisplayName, Quality_DisplayName, ForumLink_Description, ForumLink_DisplayName, EncoderPreset_VerySlow_DisplayName, PreserveExistingTileSize_Description, PremultipliedAlpha_Description, LosslessAlphaCompression_Description, Lossless_Description,
    }
    public interface IAvifFileTypeStrings { string TryGetString(AvifFileTypeStringNames name); }
}
namespace PaintDotNet.JpegXL
{
    public enum JpegXLFileTypeStringNames : long { Reserved = 0, Effort_Description, Effort_DisplayName, ForumLink_Description, ForumLink_DisplayName, Lossless_Description, Quality_DisplayName }
    public interface IJpegXLFileTypeStrings { string TryGetString(JpegXLFileTypeStringNames name); }
}
namespace PaintDotNet.WebP
{
    public enum WebPFileTypeStringNames : long
    {
        Preset_Default_DisplayName = 1, Preset_DisplayName, Preset_Drawing_DisplayName, Preset_Icon_DisplayName, Preset_Photo_DisplayName, Preset_Picture_DisplayName, Preset_Text_DisplayName, Quality_DisplayName, ForumLink_Description, ForumLink_DisplayName, Lossless_Description,
    }
    public interface IWebPFileTypeStrings { string TryGetString(WebPFileTypeStringNames name); }
}
namespace PaintDotNet.Dds
{
    public enum DdsFileTypePlusStringName : long
    {
        FileType_Name = 0, DdsFileFormat_BC1, DdsFileFormat_BC1Srgb, DdsFileFormat_BC2, DdsFileFormat_BC2Srgb, DdsFileFormat_BC3, DdsFileFormat_BC3Srgb, DdsFileFormat_BC4Unsigned, DdsFileFormat_BC5Unsigned, DdsFileFormat_BC5Signed, DdsFileFormat_BC6HUnsigned,
        DdsFileFormat_BC7, DdsFileFormat_BC7Srgb, DdsFileFormat_B8G8R8A8, DdsFileFormat_B8G8R8X8, DdsFileFormat_R8G8B8A8, DdsFileFormat_B5G5R5A1, DdsFileFormat_B4G4R4A4, DdsFileFormat_B5G6R5, BC7CompressionSpeed_DisplayName, BC7CompressionSpeed_Fast,
        BC7CompressionSpeed_Medium, BC7CompressionSpeed_Slow, ErrorMetric_DisplayName, ErrorMetric_Perceptual, ErrorMetric_Uniform, CubeMap_Description, GenerateMipMaps_Description, ResamplingAlgorithm_NearestNeighbor, ResamplingAlgorithm_Cubic,
        ResamplingAlgorithm_LinearLowQuality, ResamplingAlgorithm_Fant, ResamplingAlgorithm_AdaptiveHighQuality, ForumLink_DisplayName, ForumLink_Description, DdsFileFormat_B8G8R8, DdsFileFormat_R8G8B8X8, DdsFileFormat_B8G8R8A8Srgb, DdsFileFormat_B8G8R8X8Srgb,
        DdsFileFormat_R8G8B8A8Srgb, DdsFileFormat_R8Unsigned, DdsFileFormat_R8G8Unsigned, DdsFileFormat_R8G8Signed, ResamplingAlgorithm_Linear, ResamplingAlgorithm_Lanczos3, DdsFileFormat_R32Float, ErrorDiffusionDithering_Description, ResamplingAlgorithm_CubicSmooth,
        UseGammaCorrection_Description, DdsFileFormat_BC3Rxgb, DdsFileFormat_BC4ATI1, DdsFileFormat_BC5ATI2,
    }
    public interface IDdsFileTypePlusStrings { string TryGetString(DdsFileTypePlusStringName name); }
}

namespace PaintDotNet.Interop
{
    // An object of Windows that a plugin hands on to a library of its own.
    public class SafeComObject : Microsoft.Win32.SafeHandles.SafeHandleZeroOrMinusOneIsInvalid
    {
        internal SafeComObject(IntPtr it) : base(true) => SetHandle(it);
        protected override bool ReleaseHandle() { System.Runtime.InteropServices.Marshal.Release(handle); return true; }
    }
}

namespace PaintDotNet.Dxgi { public sealed class SafeDxgiAdapter : Interop.SafeComObject { internal SafeDxgiAdapter(IntPtr it) : base(it) { } } }

namespace PaintDotNet.AppModel
{
    public interface IDxgiAdapterService { Interop.SafeComObject GetRenderingAdapter(); }
    public interface IDxgiAdapterService2 : IDxgiAdapterService { new Dxgi.SafeDxgiAdapter GetRenderingAdapter(); }
    sealed partial class Offered : IFileTypesService, IFileTypeHost, IDxgiAdapterService2, Avif.IAvifFileTypeStrings, JpegXL.IJpegXLFileTypeStrings, WebP.IWebPFileTypeStrings, Dds.IDdsFileTypePlusStrings
    {
        static readonly IFileTypeInfo[] _formats =
        {
            new FormatInfo(new PngFormat(), true), new FormatInfo(new JpegFormat(), true), new FormatInfo(new WindowsFormat("BMP", ImageFormat.Bmp, ".bmp", ".dib", ".rle"), true),
            new FormatInfo(new WindowsFormat("GIF", ImageFormat.Gif, ".gif"), true), new FormatInfo(new WindowsFormat("TIFF", ImageFormat.Tiff, ".tif", ".tiff"), true),
        };
        public IReadOnlyList<IFileTypeInfo> FileTypes => _formats;
        public IFileTypeInfo FindFileTypeForLoadingExtension(string ext) => _formats.FirstOrDefault(f => f.Options.CanLoadExtension(ext));
        public IFileTypeInfo FindFileTypeForSavingExtension(string ext) => _formats.FirstOrDefault(f => f.Options.CanSaveExtension(ext));
        IServiceProvider IFileTypeHost.Services => this;
        // (null: the plugin takes its own)
        string Avif.IAvifFileTypeStrings.TryGetString(Avif.AvifFileTypeStringNames name) => null;
        string JpegXL.IJpegXLFileTypeStrings.TryGetString(JpegXL.JpegXLFileTypeStringNames name) => null;
        string WebP.IWebPFileTypeStrings.TryGetString(WebP.WebPFileTypeStringNames name) => null;
        string Dds.IDdsFileTypePlusStrings.TryGetString(Dds.DdsFileTypePlusStringName name) => null;
        [System.Runtime.InteropServices.DllImport("dxgi.dll")] static extern unsafe int CreateDXGIFactory1(Guid* kind, void** made);
        Interop.SafeComObject IDxgiAdapterService.GetRenderingAdapter() => GetRenderingAdapter();
        public unsafe Dxgi.SafeDxgiAdapter GetRenderingAdapter()
        {
            var kind = new Guid("770aae78-f26f-4dba-a829-253c83d1b387");
            void* factory, adapter;
            System.Runtime.InteropServices.Marshal.ThrowExceptionForHR(CreateDXGIFactory1(&kind, &factory));
            int said = ((delegate* unmanaged[Stdcall]<void*, uint, void**, int>)(*(void***)factory)[12])(factory, 0, &adapter);
            System.Runtime.InteropServices.Marshal.Release((IntPtr)factory);
            System.Runtime.InteropServices.Marshal.ThrowExceptionForHR(said);
            return new((IntPtr)adapter);
        }
    }
}
