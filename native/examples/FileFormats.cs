using System; using System.Collections.Generic; using System.Drawing; using System.IO; using System.Linq; using System.Windows.Forms;
using PaintDotNet; using PaintDotNet.IndirectUI; using PaintDotNet.PropertySystem; using PaintDotNet.Rendering; using PaintDotNet.Imaging; using PaintDotNet.Direct2D1; using PaintDotNet.Effects.Gpu;
namespace Fmt {
public sealed class Factory2 : IFileTypeFactory2 { public FileType[] GetFileTypeInstances(IFileTypeHost host) => new FileType[] { new Layered(host), new Svg(host) }; }
[Obsolete] public sealed class Factory : IFileTypeFactory { public FileType[] GetFileTypeInstances() => new FileType[] { new Widgety(), new Plain(), new Breaks() }; }
// layers, settings with a rule, progress
public sealed class Layered : PropertyBasedFileType {
  enum P { Quality, Lossless, Kind, Note }
  enum Kind { Small, Large }
  readonly IFileTypesService _files;
  public Layered(IFileTypeHost host) : base("Layered test", new FileTypeOptions { LoadExtensions = new[] { ".lay" }, SaveExtensions = new[] { ".lay", ".lay2" }, SupportsLayers = true, SupportsCancellation = true }) { _files = (IFileTypesService)host.Services.GetService(typeof(IFileTypesService)); if (_files == null) throw new Exception("no service"); }
  public override PropertyCollection OnCreateSavePropertyCollection() => new(new Property[] { new Int32Property(P.Quality, 90, 0, 100), new BooleanProperty(P.Lossless, false), StaticListChoiceProperty.CreateForEnum<Kind>(P.Kind, Kind.Small, false), new StringProperty(P.Note, "hello") }, new PropertyCollectionRule[] { new ReadOnlyBoundToBooleanRule(P.Quality, P.Lossless, false) });
  public override ControlInfo OnCreateSaveConfigUI(PropertyCollection props) { var i = CreateDefaultSaveConfigUI(props); i.SetPropertyControlValue(P.Quality, ControlInfoPropertyNames.DisplayName, "How good"); i.SetPropertyControlType(P.Kind, PropertyControlType.RadioButton); return i; }
  protected override void OnSaveT(Document input, Stream output, PropertyBasedSaveConfigToken token, Surface scratch, ProgressEventHandler progress) {
    using var w = new BinaryWriter(output, System.Text.Encoding.UTF8, true);
    input.Metadata.SetUserValue("a", "b");
    w.Write(input.Width); w.Write(input.Height); w.Write(input.Layers.Count); w.Write(token.GetProperty<Int32Property>(P.Quality).Value); w.Write(token.GetProperty<BooleanProperty>(P.Lossless).Value); w.Write((int)(Kind)token.GetProperty(P.Kind).Value); w.Write(token.GetProperty<StringProperty>(P.Note).Value); w.Write(input.DpuX);
    int n = 0;
    foreach (BitmapLayer l in input.Layers) { w.Write(l.Name); w.Write(l.Opacity); w.Write(l.Visible); w.Write((int)l.BlendMode); for (int y = 0; y < l.Height; y++) for (int x = 0; x < l.Width; x++) w.Write(l.Surface[x, y].Bgra); progress(this, new ProgressEventArgs(100.0 * ++n / input.Layers.Count, true)); }
  }
  protected override Document OnLoad(Stream input) {
    using var r = new BinaryReader(input); var d = new Document(r.ReadInt32(), r.ReadInt32()); int n = r.ReadInt32(); int q = r.ReadInt32(); bool less = r.ReadBoolean(); int kind = r.ReadInt32(); string note = r.ReadString(); d.DpuUnit = MeasurementUnit.Inch; d.DpuX = d.DpuY = r.ReadDouble();
    for (int i = 0; i < n; i++) { var l = new BitmapLayer(d.Width, d.Height); l.Name = r.ReadString() + $" q{q} {less} {kind} {note}"; l.Opacity = r.ReadByte(); l.Visible = r.ReadBoolean(); l.BlendMode = (LayerBlendMode)r.ReadInt32(); for (int y = 0; y < d.Height; y++) for (int x = 0; x < d.Width; x++) l.Surface[x, y] = ColorBgra.FromUInt32(r.ReadUInt32()); d.Layers.Add(l); }
    return d; }
}
// the older kind: a token and a window part of its own
[Serializable] public sealed class WToken : SaveConfigToken { public int Level = 3; public WToken() { } WToken(WToken o) : base(o) { Level = o.Level; } public override object Clone() => new WToken(this); }
[Obsolete] public sealed class WWidget : SaveConfigWidget { readonly TrackBar _t = new() { Minimum = 0, Maximum = 8, Dock = DockStyle.Top }; public WWidget() { Width = 200; Height = 50; Controls.Add(_t); _t.ValueChanged += (_, _) => UpdateToken(); } protected override void InitFileType() { fileType = new Widgety(); } protected override void InitTokenFromWidget() => ((WToken)Token).Level = _t.Value; protected override void InitWidgetFromToken(SaveConfigToken t) => _t.Value = ((WToken)t).Level; }
[Obsolete] public sealed class Widgety : FileType {
  public Widgety() : base("Own window", FileTypeFlags.SupportsLoading | FileTypeFlags.SupportsSaving, new[] { ".own" }) { }
  public override SaveConfigWidget CreateSaveConfigWidget() => new WWidget();
  protected override SaveConfigToken OnCreateDefaultSaveConfigToken() => new WToken();
  protected override void OnSave(Document input, Stream output, SaveConfigToken token, Surface scratch, ProgressEventHandler progress) { using (var a = new RenderArgs(scratch)) input.Render(a, true); using var b = Quantize(scratch, ((WToken)token).Level, 16, true, progress); using var m = new MemoryStream(); b.Save(m, System.Drawing.Imaging.ImageFormat.Png); m.WriteTo(output); }
  protected override Document OnLoad(Stream input) { using var i = Image.FromStream(input); return Document.FromImage(i); }
}
// no settings, only saves the picture flat, with the renderer
public sealed class Plain : PropertyBasedFileType {
  public Plain() : base("Plain", new FileTypeOptions { LoadExtensions = Array.Empty<string>(), SaveExtensions = new[] { ".plain" } }) { }
  public override PropertyCollection OnCreateSavePropertyCollection() => PropertyCollection.CreateEmpty();
  protected override void OnSaveT(Document input, Stream output, PropertyBasedSaveConfigToken token, Surface scratch, ProgressEventHandler progress) { input.CreateRenderer().Render(scratch); for (int y = 0; y < input.Height; y++) for (int x = 0; x < input.Width; x++) { uint c = scratch[x, y].Bgra; output.Write(BitConverter.GetBytes(c)); } }
  protected override Document OnLoad(Stream input) => throw new NotSupportedException();
}
// opens only, drawn by Direct2D
public sealed class Svg : FileType {
  readonly IFileTypeHost _h; public Svg(IFileTypeHost h) : base("Svg test", new FileTypeOptions { LoadExtensions = new[] { ".svg" }, SaveExtensions = Array.Empty<string>() }) { _h = h; }
  protected override Document OnLoad(Stream input) {
    using var factory = (IDirect2DFactory)_h.Services.GetService(typeof(IDirect2DFactory))!;
    var d = new Document(200, 100); var l = Layer.CreateBackgroundLayer(200, 100);
    using (var imaging = ImagingFactory.CreateRef()) using (var bitmap = imaging.CreateBitmap<ColorPbgra32>(200, 100)) {
      using (var c = factory.CreateBitmapDeviceContext(bitmap)) { using (c.UseBeginDraw()) { c.Clear(); using var s = c.CreateSvgDocument(input, new SizeFloat(200, 100)); c.DrawSvgDocument(s); } }
      using var k = bitmap.Lock(BitmapLockOptions.Read);
      unsafe { for (int y = 0; y < 100; y++) for (int x = 0; x < 200; x++) l.Surface[x, y] = ColorBgra.FromUInt32(((uint*)((byte*)k.Buffer + y * k.BufferStride))[x]).ConvertFromPremultipliedAlpha(); }
    }
    d.Layers.Add(l); return d; }
}
[Obsolete] public sealed class Breaks : FileType { public Breaks() : base("Breaks", FileTypeFlags.SupportsLoading, new[] { ".brk" }) { } protected override Document OnLoad(Stream input) => throw new FormatException("This file is no good"); }
}
