using System; using System.Collections.Generic; using System.Drawing; using System.Threading; using PaintDotNet; using PaintDotNet.Effects; using PaintDotNet.IndirectUI; using PaintDotNet.PropertySystem;
public class All : PropertyBasedEffect {
  public All() : base("Every setting", (Image)null, "Test", new EffectOptions { Flags = EffectFlags.Configurable }) {}
  public enum P { Whole, Number, Angle, Color, Colour2, Button, Point, Two, Ball, List, Radio, Text, Multi, File, On, Link, Locked, Mode }
  public enum Way { Red, Green, Blue }
  protected override PropertyCollection OnCreatePropertyCollection() {
    var p = new List<Property> { new Int32Property(P.Whole, 10, 0, 100), new DoubleProperty(P.Number, 0.5, -1, 1), new DoubleProperty(P.Angle, 45, -180, 180),
      new Int32Property(P.Color, unchecked((int)ColorBgra.ToOpaqueInt32(ColorBgra.Red)), 0, 0xffffff), new Int32Property(P.Colour2, unchecked((int)ColorBgra.Blue.Bgra), int.MinValue, int.MaxValue),
      new Int32Property(P.Button, 0, 0, 255), new DoubleVectorProperty(P.Point, Pair.Create(0.25, -0.5), Pair.Create(-1.0, -1.0), Pair.Create(1.0, 1.0)),
      new DoubleVectorProperty(P.Two, Pair.Create(3.0, 4.0), Pair.Create(0.0, 0.0), Pair.Create(10.0, 20.0)), new DoubleVector3Property(P.Ball, Tuple.Create(0.0, 0.0, 0.0), Tuple.Create(-180.0, -180.0, 0.0), Tuple.Create(180.0, 180.0, 90.0)),
      StaticListChoiceProperty.CreateForEnum<Way>(P.List, Way.Green, false), StaticListChoiceProperty.CreateForEnum<Way>(P.Radio, Way.Blue, false),
      new StringProperty(P.Text, "one line", 40), new StringProperty(P.Multi, "two\r\nlines", 400), new StringProperty(P.File, "", 260), new BooleanProperty(P.On, false), new UriProperty(P.Link, new Uri("https://example.com/")),
      new Int32Property(P.Locked, 5, 0, 10), StaticListChoiceProperty.CreateForEnum(P.Mode, 0 == 1 ? M.Crash : M.Paint, false) };
    return new PropertyCollection(p, new PropertyCollectionRule[] { new ReadOnlyBoundToBooleanRule(P.Locked, P.On, true) });
  }
  public enum M { Paint, Slow, Error, Crash }
  protected override ControlInfo OnCreateConfigUI(PropertyCollection props) {
    var ui = CreateDefaultConfigUI(props);
    ui.SetPropertyControlType(P.Angle, PropertyControlType.AngleChooser); ui.SetPropertyControlType(P.Color, PropertyControlType.ColorWheel); ui.SetPropertyControlType(P.Colour2, PropertyControlType.ColorWheel);
    ui.SetPropertyControlType(P.Button, PropertyControlType.IncrementButton); ui.SetPropertyControlValue(P.Button, ControlInfoPropertyNames.ButtonText, "Again");
    ui.SetPropertyControlType(P.Radio, PropertyControlType.RadioButton); ui.SetPropertyControlValue(P.Multi, ControlInfoPropertyNames.Multiline, true); ui.SetPropertyControlType(P.Two, PropertyControlType.Slider);
    ui.SetPropertyControlType(P.File, PropertyControlType.FileChooser); ui.SetPropertyControlValue(P.File, ControlInfoPropertyNames.FileTypes, new[] { "png", "bmp" }); ui.SetPropertyControlType(P.Ball, PropertyControlType.RollBallAndSliders);
    ui.SetPropertyControlValue(P.On, ControlInfoPropertyNames.DisplayName, ""); ui.SetPropertyControlValue(P.On, ControlInfoPropertyNames.Description, "Unlock the next one"); ui.SetPropertyControlValue(P.Whole, ControlInfoPropertyNames.Footnote, "A footnote.");
    return ui;
  }
  M _m; ColorBgra _c; int _w;
  protected override void OnSetRenderInfo(PropertyBasedEffectConfigToken t, RenderArgs d, RenderArgs s) {
    _m = (M)t.GetProperty<StaticListChoiceProperty>(P.Mode).Value; _c = ColorBgra.FromOpaqueInt32(t.GetProperty<Int32Property>(P.Color).Value); _w = t.GetProperty<Int32Property>(P.Whole).Value;
    base.OnSetRenderInfo(t, d, s); }
  protected override unsafe void OnRender(Rectangle[] rois, int start, int length) {
    if (_m == M.Error) throw new InvalidOperationException("this is what the plugin says");
    if (_m == M.Crash) { var t = new Thread(() => { *(int*)8 = 1; }); t.Start(); t.Join(); }
    for (int i = start; i < start + length; i++) { if (_m == M.Slow) Thread.Sleep(60); for (int y = rois[i].Top; y < rois[i].Bottom; y++) for (int x = rois[i].Left; x < rois[i].Right; x++) DstArgs.Surface[x, y] = x % 100 < _w ? _c : SrcArgs.Surface[x, y]; }
  }
}
