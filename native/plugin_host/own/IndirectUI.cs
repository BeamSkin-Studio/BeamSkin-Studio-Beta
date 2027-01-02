// What a plugin says about how its settings are to be asked for. The Skin Maker makes the window.
using System;
using System.Collections.Generic;
using System.Linq;
using PaintDotNet.PropertySystem;

namespace PaintDotNet.IndirectUI
{
    public enum PropertyControlType { AngleChooser, CheckBox, PanAndSlider, Slider, IncrementButton, DropDown, TextBox, RadioButton, ColorWheel, RollBallAndSliders, FileChooser, LinkLabel, FolderChooser, Null, Label }
    public enum SliderControlStyle { Default, Hue, HueCentered, SaturationHue }
    public enum WindowHelpContentType { None, PlainText, CustomViaCallback }

    public enum ControlInfoPropertyNames
    {
        DisplayName = 0, Description = 1, ControlType = 2, ButtonText = 3, UseExponentialScale = 4, DecimalPlaces = 5, SliderSmallChange = 6, SliderSmallChangeX = 7,
        SliderSmallChangeY = 8, SliderLargeChange = 9, SliderLargeChangeX = 10, SliderLargeChangeY = 11, UpDownIncrement = 12, UpDownIncrementX = 13, UpDownIncrementY = 14,
        StaticImageUnderlay = 15, Multiline = 16, ShowResetButton = 17, SliderShowTickMarks = 18, SliderShowTickMarksX = 19, SliderShowTickMarksY = 20, WindowTitle = 21,
        WindowWidthScale = 22, WindowIsSizable = 23, SliderSmallChangeZ = 24, SliderLargeChangeZ = 25, UpDownIncrementZ = 26, SliderShowTickMarksZ = 27, Footnote = 28,
        RangeWraps = 29, ControlStyle = 30, ControlColors = 31, WindowHelpContentType = 32, WindowHelpContent = 33, AllowAllFiles = 34, FileTypes = 35, ShowHeaderLine = 36,
        WindowShowBottomSeparatorLine = 37, ExponentialScale = 38,
    }

    public static class DynamicMethodNames { public const string OnWindowHelpButtonClicked = "OnWindowHelpButtonClicked"; }

    // One wish about a control: it takes what it is given.
    sealed class Wish : Property<object>
    {
        public Wish(object name) : base(name, null, false, ValueValidationFailureResult.Ignore) { }
        Wish(Wish of) : base(of, of) { }
        public override Property Clone() => new Wish(this);
        protected override object OnClampNewValueT(object newValue) => newValue;
    }

    public abstract class ControlInfo : ICloneable
    {
        internal readonly List<ControlInfo> Children = new();
        protected ControlInfo(params ControlInfoPropertyNames[] names) => ControlProperties = new PropertyCollection(names.Select(n => (Property)new Wish(n)));
        protected ControlInfo(ControlInfo of) { ControlProperties = of.ControlProperties.Clone(); Children.AddRange(of.Children.Select(c => c.Clone())); }
        public PropertyCollection ControlProperties { get; protected set; }
        public IReadOnlyList<ControlInfo> ChildControls => Children;
        protected IList<ControlInfo> GetChildControlsCore() => Children;
        public static ControlInfo CreateDefaultConfigUI(IEnumerable<Property> properties)
        {
            var panel = new PanelControlInfo();
            foreach (var property in properties) panel.AddChildControl(PropertyControlInfo.CreateFor(property));
            return panel;
        }
        public PropertyControlInfo FindControlForPropertyName(object propertyName)
        {
            if (this is PropertyControlInfo mine && mine.Property.Name == propertyName.ToString()) return mine;
            foreach (var child in Children) if (child.FindControlForPropertyName(propertyName) is { } found) return found;
            return null;
        }
        public bool SetPropertyControlValue(object propertyName, object controlPropertyName, object propertyValue)
        {
            var wish = FindControlForPropertyName(propertyName)?.ControlProperties[controlPropertyName];
            if (wish == null) return false;
            wish.Value = propertyValue;
            return true;
        }
        public bool SetPropertyControlType(object propertyName, PropertyControlType newControlType)
        {
            var control = FindControlForPropertyName(propertyName);
            if (control == null || !control.ControlType.ValueChoices.Contains(newControlType)) return false;
            control.ControlType.Value = newControlType;
            return true;
        }
        public abstract ControlInfo Clone();
        object ICloneable.Clone() => Clone();
    }

    public static class ControlInfoExtensions
    {
        public static bool SetPropertyControlValue(this ControlInfo control, object propertyName, ControlInfoPropertyNames controlPropertyName, object propertyValue)
            => control.SetPropertyControlValue(propertyName, (object)controlPropertyName, propertyValue);
    }

    public sealed class PanelControlInfo : ControlInfo
    {
        public PanelControlInfo() { }
        PanelControlInfo(PanelControlInfo of) : base(of) { }
        public override ControlInfo Clone() => new PanelControlInfo(this);
        public T AddChildControl<T>(T control) where T : ControlInfo { Children.Add(control); return control; }
        public void AddChildControl(ControlInfo control) => Children.Add(control);
        public void RemoveChildControl(ControlInfo control) => Children.Remove(control);
    }

    public sealed class PropertyControlInfo : ControlInfo
    {
        static readonly ControlInfoPropertyNames[] _names = Enum.GetValues<ControlInfoPropertyNames>().Where(n => !n.ToString().StartsWith("Window") && n != ControlInfoPropertyNames.ControlType).ToArray();
        readonly Dictionary<object, string> _names2 = new();
        public Property Property { get; }
        public StaticListChoiceProperty ControlType { get; }

        PropertyControlInfo(Property property, PropertyControlType[] types) : base(_names)
        {
            Property = property;
            ControlType = new StaticListChoiceProperty(ControlInfoPropertyNames.ControlType, types.Cast<object>().ToArray(), 0);
            ControlProperties[ControlInfoPropertyNames.DisplayName].Value = property.Name;
        }
        PropertyControlInfo(PropertyControlInfo of) : base(of)
        {
            Property = of.Property;
            ControlType = (StaticListChoiceProperty)of.ControlType.Clone();
            foreach (var (value, name) in of._names2) _names2[value] = name;
        }
        public override ControlInfo Clone() => new PropertyControlInfo(this);
        public void SetValueDisplayName(object value, string displayName) => _names2[value] = displayName;
        public string GetValueDisplayName(object value) => _names2.TryGetValue(value, out var name) ? name : value?.ToString() ?? "";

        public static PropertyControlInfo CreateFor(Property property) => new(property, property switch
        {
            BooleanProperty => [PropertyControlType.CheckBox, PropertyControlType.Null],
            Int32Property => [PropertyControlType.Slider, PropertyControlType.ColorWheel, PropertyControlType.IncrementButton, PropertyControlType.AngleChooser, PropertyControlType.Null],
            DoubleProperty => [PropertyControlType.Slider, PropertyControlType.AngleChooser, PropertyControlType.Null],
            DoubleVectorProperty => [PropertyControlType.PanAndSlider, PropertyControlType.Slider, PropertyControlType.Null],
            DoubleVector3Property => [PropertyControlType.Slider, PropertyControlType.RollBallAndSliders, PropertyControlType.Null],
            StaticListChoiceProperty => [PropertyControlType.DropDown, PropertyControlType.RadioButton, PropertyControlType.Null],
            StringProperty => [PropertyControlType.TextBox, PropertyControlType.FileChooser, PropertyControlType.FolderChooser, PropertyControlType.Label, PropertyControlType.Null],
            UriProperty => [PropertyControlType.LinkLabel, PropertyControlType.Null],
            _ => [PropertyControlType.Null],
        });
    }

    public sealed class TabContainerState { public int SelectedTabIndex { get; set; } }

    public sealed class TabContainerStateProperty : Property<object>
    {
        public TabContainerStateProperty(object name) : base(name, new TabContainerState(), false, ValueValidationFailureResult.Ignore) { }
        TabContainerStateProperty(TabContainerStateProperty of) : base(of, of) { }
        public override Property Clone() => new TabContainerStateProperty(this);
        protected override object OnClampNewValueT(object newValue) => newValue;
    }

    public sealed class TabPageControlInfo : ControlInfo
    {
        public TabPageControlInfo() { }
        TabPageControlInfo(TabPageControlInfo of) : base(of) { Text = of.Text; ToolTipText = of.ToolTipText; }
        public string Text { get; set; } = "";
        public string ToolTipText { get; set; } = "";
        public override ControlInfo Clone() => new TabPageControlInfo(this);
        public T AddChildControl<T>(T control) where T : ControlInfo { Children.Add(control); return control; }
        public void RemoveChildControl(ControlInfo control) => Children.Remove(control);
    }

    public sealed class TabContainerControlInfo : ControlInfo
    {
        public TabContainerControlInfo() { }
        public TabContainerControlInfo(Property state) { }
        public TabContainerControlInfo(TabContainerStateProperty state) { }
        TabContainerControlInfo(TabContainerControlInfo of) : base(of) { }
        public IReadOnlyList<TabPageControlInfo> TabPages => Children.Cast<TabPageControlInfo>().ToArray();
        public override ControlInfo Clone() => new TabContainerControlInfo(this);
        public TabPageControlInfo AddTab(TabPageControlInfo page) { Children.Add(page); return page; }
        public TabPageControlInfo InsertTab(int index, TabPageControlInfo page) { Children.Insert(index, page); return page; }
        public void RemoveTab(TabPageControlInfo page) => Children.Remove(page);
    }
}

namespace PaintDotNet.PropertySystem
{
    using PaintDotNet.Rendering;

    // (older plugins know the two numbers as a pair, newer ones as a vector)
    public abstract class Vector2DoubleAsPairProperty : VectorProperty<double>
    {
        internal Vector2DoubleAsPairProperty(object name, Pair<double, double> value, Pair<double, double> min, Pair<double, double> max, bool readOnly, ValueValidationFailureResult result) : base(name, value, min, max, readOnly, result) { }
        internal Vector2DoubleAsPairProperty(Vector2DoubleAsPairProperty of, Vector2DoubleAsPairProperty same) : base(of, same) { }
        internal static Vector2Double V(Pair<double, double> p) => new(p.First, p.Second);
        internal static Pair<double, double> P(Vector2Double v) => new(v.X, v.Y);
        public new Vector2Double Value { get => V(base.Value); set => base.Value = P(value); }
        public new Vector2Double MinValues => V(base.MinValues);
        public new Vector2Double MaxValues => V(base.MaxValues);
        public Vector2Double ClampPotentialValue(Vector2Double v) => V(base.ClampPotentialValue(P(v)));
        protected override Pair<double, double> OnCoerceValueT(object v) => v switch { Vector2Double d => P(d), Tuple<double, double> t => t, _ => (Pair<double, double>)v };
    }

    public sealed class DoubleVectorProperty : Vector2DoubleAsPairProperty
    {
        static readonly Pair<double, double> Low = new(double.MinValue, double.MinValue), High = new(double.MaxValue, double.MaxValue);
        public DoubleVectorProperty(object name) : this(name, new Pair<double, double>()) { }
        public DoubleVectorProperty(object name, Pair<double, double> value) : this(name, value, Low, High) { }
        public DoubleVectorProperty(object name, Pair<double, double> value, Pair<double, double> min, Pair<double, double> max) : this(name, value, min, max, false) { }
        public DoubleVectorProperty(object name, Pair<double, double> value, Pair<double, double> min, Pair<double, double> max, bool readOnly) : this(name, value, min, max, readOnly, DefaultValueValidationFailureResult) { }
        public DoubleVectorProperty(object name, Pair<double, double> value, Pair<double, double> min, Pair<double, double> max, bool readOnly, ValueValidationFailureResult result) : base(name, value, min, max, readOnly, result) { }
        public DoubleVectorProperty(object name, Vector2Double value) : this(name, P(value)) { }
        public DoubleVectorProperty(object name, Vector2Double value, Vector2Double min, Vector2Double max) : this(name, P(value), P(min), P(max)) { }
        public DoubleVectorProperty(object name, Vector2Double value, Vector2Double min, Vector2Double max, bool readOnly) : this(name, P(value), P(min), P(max), readOnly) { }
        public DoubleVectorProperty(object name, Vector2Double value, Vector2Double min, Vector2Double max, bool readOnly, ValueValidationFailureResult result) : this(name, P(value), P(min), P(max), readOnly, result) { }
        DoubleVectorProperty(DoubleVectorProperty of) : base(of, of) { }
        public override Property Clone() => new DoubleVectorProperty(this);
    }

    public abstract class Vector3Property<T> : Property<Tuple<T, T, T>> where T : struct, IComparable<T>
    {
        internal Vector3Property(object name, Tuple<T, T, T> value, Tuple<T, T, T> min, Tuple<T, T, T> max, bool readOnly, ValueValidationFailureResult result) : base(name, value, readOnly, result) { MinValues = min; MaxValues = max; }
        internal Vector3Property(Vector3Property<T> of, Vector3Property<T> same) : base(of, same) { MinValues = of.MinValues; MaxValues = of.MaxValues; }
        public Tuple<T, T, T> MinValues { get; }
        public Tuple<T, T, T> MaxValues { get; }
        public T MinValueX => MinValues.Item1;
        public T MinValueY => MinValues.Item2;
        public T MinValueZ => MinValues.Item3;
        public T MaxValueX => MaxValues.Item1;
        public T MaxValueY => MaxValues.Item2;
        public T MaxValueZ => MaxValues.Item3;
        public T DefaultValueX => DefaultValue.Item1;
        public T DefaultValueY => DefaultValue.Item2;
        public T DefaultValueZ => DefaultValue.Item3;
        public T ValueX { get => Value.Item1; set => Value = Tuple.Create(value, ValueY, ValueZ); }
        public T ValueY { get => Value.Item2; set => Value = Tuple.Create(ValueX, value, ValueZ); }
        public T ValueZ { get => Value.Item3; set => Value = Tuple.Create(ValueX, ValueY, value); }
        public Tuple<T, T, T> ClampPotentialValue(Tuple<T, T, T> v) => Tuple.Create(ScalarProperty<T>.Clamp(v.Item1, MinValueX, MaxValueX), ScalarProperty<T>.Clamp(v.Item2, MinValueY, MaxValueY), ScalarProperty<T>.Clamp(v.Item3, MinValueZ, MaxValueZ));
        protected override Tuple<T, T, T> OnClampNewValueT(Tuple<T, T, T> v) => ClampPotentialValue(v);
        protected override bool ValidateNewValueT(Tuple<T, T, T> v) => ClampPotentialValue(v).Equals(v);
    }

    public abstract class Vector3DoubleAsTupleProperty : Vector3Property<double>
    {
        internal Vector3DoubleAsTupleProperty(object name, Tuple<double, double, double> value, Tuple<double, double, double> min, Tuple<double, double, double> max, bool readOnly, ValueValidationFailureResult result) : base(name, value, min, max, readOnly, result) { }
        internal Vector3DoubleAsTupleProperty(Vector3DoubleAsTupleProperty of, Vector3DoubleAsTupleProperty same) : base(of, same) { }
        internal static Vector3Double V(Tuple<double, double, double> t) => new(t.Item1, t.Item2, t.Item3);
        internal static Tuple<double, double, double> T(Vector3Double v) => Tuple.Create(v.X, v.Y, v.Z);
        public new Vector3Double Value { get => V(base.Value); set => base.Value = T(value); }
        public new Vector3Double MinValues => V(base.MinValues);
        public new Vector3Double MaxValues => V(base.MaxValues);
        protected override Tuple<double, double, double> OnCoerceValueT(object v) => v is Vector3Double d ? T(d) : (Tuple<double, double, double>)v;
    }

    public sealed class DoubleVector3Property : Vector3DoubleAsTupleProperty
    {
        static readonly Tuple<double, double, double> Low = Tuple.Create(double.MinValue, double.MinValue, double.MinValue), High = Tuple.Create(double.MaxValue, double.MaxValue, double.MaxValue);
        public DoubleVector3Property(object name) : this(name, Tuple.Create(0.0, 0.0, 0.0)) { }
        public DoubleVector3Property(object name, Tuple<double, double, double> value) : this(name, value, Low, High) { }
        public DoubleVector3Property(object name, Tuple<double, double, double> value, Tuple<double, double, double> min, Tuple<double, double, double> max) : this(name, value, min, max, false) { }
        public DoubleVector3Property(object name, Tuple<double, double, double> value, Tuple<double, double, double> min, Tuple<double, double, double> max, bool readOnly) : this(name, value, min, max, readOnly, DefaultValueValidationFailureResult) { }
        public DoubleVector3Property(object name, Tuple<double, double, double> value, Tuple<double, double, double> min, Tuple<double, double, double> max, bool readOnly, ValueValidationFailureResult result) : base(name, value, min, max, readOnly, result) { }
        public DoubleVector3Property(object name, Vector3Double value) : this(name, T(value)) { }
        public DoubleVector3Property(object name, Vector3Double value, Vector3Double min, Vector3Double max) : this(name, T(value), T(min), T(max)) { }
        public DoubleVector3Property(object name, Vector3Double value, Vector3Double min, Vector3Double max, bool readOnly) : this(name, T(value), T(min), T(max), readOnly) { }
        public DoubleVector3Property(object name, Vector3Double value, Vector3Double min, Vector3Double max, bool readOnly, ValueValidationFailureResult vvfResult) : this(name, T(value), T(min), T(max), readOnly, vvfResult) { }
        DoubleVector3Property(DoubleVector3Property of) : base(of, of) { }
        public override Property Clone() => new DoubleVector3Property(this);
    }

    public sealed class UriProperty : Property<Uri>
    {
        public UriProperty(object name) : this(name, new Uri("about:blank")) { }
        public UriProperty(object name, Uri value) : this(name, value, false) { }
        public UriProperty(object name, Uri value, bool readOnly) : this(name, value, readOnly, DefaultValueValidationFailureResult) { }
        public UriProperty(object name, Uri value, bool readOnly, ValueValidationFailureResult result) : base(name, value, readOnly, result) { }
        UriProperty(UriProperty of) : base(of, of) { }
        public override Property Clone() => new UriProperty(this);
        protected override Uri OnClampNewValueT(Uri newValue) => newValue;
    }

    public sealed class ReadOnlyBoundToNameValuesRule : PropertyCollectionRule
    {
        readonly string _target;
        readonly bool _inverse;
        readonly (string Name, object Value)[] _when;
        public ReadOnlyBoundToNameValuesRule(object target, bool inverse, params Pair<object, object>[] when) : this(target, inverse, when.Select(p => (p.First, p.Second))) { }
        public ReadOnlyBoundToNameValuesRule(object target, bool inverse, params TupleStruct<object, object>[] when) : this(target, inverse, when.Select(p => (p.Item1, p.Item2))) { }
        public ReadOnlyBoundToNameValuesRule(object target, bool inverse, params (object, object)[] when) : this(target, inverse, (IEnumerable<(object, object)>)when) { }
        public ReadOnlyBoundToNameValuesRule(object target, bool inverse, IEnumerable<(object, object)> when) { _target = target.ToString(); _inverse = inverse; _when = when.Select(w => (w.Item1.ToString(), w.Item2)).ToArray(); }
        ReadOnlyBoundToNameValuesRule(ReadOnlyBoundToNameValuesRule of) { _target = of._target; _inverse = of._inverse; _when = of._when; }
        public override PropertyCollectionRule Clone() => new ReadOnlyBoundToNameValuesRule(this);
        protected override void OnInitialized()
        {
            foreach (var name in _when.Select(w => w.Name).Distinct()) Owner[name].ValueChanged += (_, _) => Sync();
            Sync();
        }
        void Sync() => Owner[_target].ReadOnly = _when.Any(w => Equals(Owner[w.Name].Value, w.Value)) ^ _inverse;
    }

    public sealed class SetTargetWhenSourceEqualsAnyValueRule : PropertyCollectionRule
    {
        readonly string _target, _source;
        readonly object _value;
        readonly object[] _when;
        readonly bool _inverse;
        public SetTargetWhenSourceEqualsAnyValueRule(object target, object value, object source, object[] when, bool inverse) { _target = Name(target); _value = value; _source = Name(source); _when = when; _inverse = inverse; }
        public SetTargetWhenSourceEqualsAnyValueRule(object target, object value, object source, object when, bool inverse) : this(target, value, source, new[] { when }, inverse) { }
        public SetTargetWhenSourceEqualsAnyValueRule(Property target, object value, Property source, object[] when, bool inverse) : this((object)target, value, source, when, inverse) { }
        public SetTargetWhenSourceEqualsAnyValueRule(Property target, object value, Property source, object when, bool inverse) : this((object)target, value, source, new[] { when }, inverse) { }
        static string Name(object of) => of is Property p ? p.Name : of.ToString();
        public override PropertyCollectionRule Clone() => new SetTargetWhenSourceEqualsAnyValueRule((object)_target, _value, _source, _when, _inverse);
        protected override void OnInitialized() { Owner[_source].ValueChanged += (_, _) => Sync(); Sync(); }
        void Sync() { if (_when.Contains(Owner[_source].Value) ^ _inverse) Owner[_target].Value = _value; }
    }
}
