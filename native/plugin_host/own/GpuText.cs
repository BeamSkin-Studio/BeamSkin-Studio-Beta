// Text for effects that draw with the graphics card: Windows' DirectWrite.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing.Text;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using PaintDotNet.ComponentModel;
using PaintDotNet.Direct2D1;
using PaintDotNet.Rendering;

namespace PaintDotNet.DirectWrite
{
    using static Slots;

    [Flags] public enum TextDecorations { None = 0, Underline = 1, Strikethrough = 2 }

    public sealed class FontProperties : IEquatable<FontProperties>
    {
        internal FontProperties(string name, FontWeight weight, FontStretch stretch, FontStyle style, TextDecorations decorations, string shown = null) { FontFamilyName = name; Weight = weight; Stretch = stretch; Style = style; Decorations = decorations; DisplayName = shown ?? name; }
        public string DisplayName { get; }
        public string FontFamilyName { get; }
        public FontWeight Weight { get; }
        public FontStretch Stretch { get; }
        public FontStyle Style { get; }
        public TextDecorations Decorations { get; }
        public bool Equals(FontProperties o) => o is not null && FontFamilyName == o.FontFamilyName && Weight == o.Weight && Stretch == o.Stretch && Style == o.Style && Decorations == o.Decorations;
        public override bool Equals(object o) => Equals(o as FontProperties);
        public static bool operator ==(FontProperties a, FontProperties b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(FontProperties a, FontProperties b) => !(a == b);
        public override int GetHashCode() => HashCode.Combine(FontFamilyName, Weight, Stretch, Style, Decorations);
        public SizedFontProperties WithSize(float dipSize) => new(this, dipSize);
    }

    public sealed class SizedFontProperties : IEquatable<SizedFontProperties>
    {
        readonly FontProperties _of;
        public SizedFontProperties(FontProperties fontProperties, float dipSize) { _of = fontProperties; DipSize = dipSize; }
        public string DisplayName => _of.DisplayName;
        public string FontFamilyName => _of.FontFamilyName;
        public FontWeight Weight => _of.Weight;
        public FontStretch Stretch => _of.Stretch;
        public FontStyle Style => _of.Style;
        public TextDecorations Decorations => _of.Decorations;
        public float DipSize { get; }
        public bool Equals(SizedFontProperties o) => o is not null && _of == o._of && DipSize == o.DipSize;
        public override bool Equals(object o) => Equals(o as SizedFontProperties);
        public static bool operator ==(SizedFontProperties a, SizedFontProperties b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(SizedFontProperties a, SizedFontProperties b) => !(a == b);
        public static implicit operator FontProperties(SizedFontProperties it) => it._of;
        public override int GetHashCode() => HashCode.Combine(_of, DipSize);
    }

    sealed unsafe class TextFactory : Native, IDirectWriteFactory
    {
        [DllImport("dwrite.dll")] static extern int DWriteCreateFactory(int type, Guid* id, void** factory);
        static TextFactory _it;
        internal static TextFactory It => _it ??= new TextFactory();
        static void* Made() { var id = IdDWriteFactory; void* p; Raw.Check(DWriteCreateFactory(0, &id, &p)); return p; }
        TextFactory() : base(Made()) { }

        public IFontCollection GetSystemFontCollection(bool checkForUpdates)
        {
            void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void**, int, int>)Raw.F(P, DWriteFactory.GetSystemFontCollection))(P, &made, checkForUpdates ? 1 : 0));
            return new Fonts(made);
        }
        public ITextFormat CreateTextFormat(string name, IFontCollection fonts, FontWeight weight, FontStyle style, FontStretch stretch, float size, string localeName = null)
        {
            void* made;
            fixed (char* n = name, l = localeName ?? System.Globalization.CultureInfo.CurrentUICulture.Name)
                Raw.Check(((delegate* unmanaged[Stdcall]<void*, char*, void*, int, int, int, float, char*, void**, int>)Raw.F(P, DWriteFactory.CreateTextFormat))(P, n, Of(fonts), (int)weight, (int)style, (int)stretch, size, l, &made));
            return new TextFormat(made);
        }
        public ITextLayout CreateTextLayout(string text, ITextFormat format, float width = 65535, float height = 65535)
        {
            void* made;
            fixed (char* t = text) Raw.Check(((delegate* unmanaged[Stdcall]<void*, char*, int, void*, float, float, void**, int>)Raw.F(P, DWriteFactory.CreateTextLayout))(P, t, text.Length, Of(format), width, height, &made));
            return new TextLayout(made);
        }
        public ITextLayout CreateGdiCompatibleTextLayout(string text, ITextFormat format, float width = 0, float height = 0, float pixelsPerDip = 1, in Matrix3x2Float? transform = null, bool useGdiNatural = false)
        {
            var m = transform ?? default; void* made;
            fixed (char* t = text) Raw.Check(((delegate* unmanaged[Stdcall]<void*, char*, int, void*, float, float, float, Matrix3x2Float*, int, void**, int>)Raw.F(P, DWriteFactory.CreateGdiCompatibleTextLayout))(P, t, text.Length, Of(format), width, height, pixelsPerDip, transform == null ? null : &m, useGdiNatural ? 1 : 0, &made));
            return new TextLayout(made);
        }
        public ITextRenderingParameters CreateTextRenderingParameters() { void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(P, DWriteFactory.CreateRenderingParams))(P, &made)); return new TextParameters(made); }
        public ITextRenderingParameters CreateMonitorTextRenderingParameters(IntPtr monitor) { void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, IntPtr, void**, int>)Raw.F(P, DWriteFactory.CreateMonitorRenderingParams))(P, monitor, &made)); return new TextParameters(made); }
    }

    sealed unsafe class TextParameters : Native, ITextRenderingParameters
    {
        internal TextParameters(void* p) : base(p) { }
        float F(int slot) => ((delegate* unmanaged[Stdcall]<void*, float>)Raw.F(P, slot))(P);
        public float Gamma => F(DWriteRenderingParams.GetGamma);
        public float EnhancedContrast => F(DWriteRenderingParams.GetEnhancedContrast);
        public float ClearTypeLevel => F(DWriteRenderingParams.GetClearTypeLevel);
    }

    sealed unsafe class Fonts : Native, IFontCollection
    {
        internal Fonts(void* p) : base(p) { }
        public int FontFamilyCount => ((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, DWriteFontCollection.GetFontFamilyCount))(P);
        public int IndexOfFamilyName(string name)
        {
            int index, there;
            fixed (char* n = name) Raw.Check(((delegate* unmanaged[Stdcall]<void*, char*, int*, int*, int>)Raw.F(P, DWriteFontCollection.FindFamilyName))(P, n, &index, &there));
            return there != 0 ? index : -1;
        }
        public IFontFamily GetFontFamily(int index) { void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, void**, int>)Raw.F(P, DWriteFontCollection.GetFontFamily))(P, index, &made)); return new Family(made); }
    }
    sealed unsafe class Family : Native, IFontFamily
    {
        internal Family(void* p) : base(p) { }
        public IFont GetFirstMatchingFont(FontWeight weight, FontStretch stretch, FontStyle style) { void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int, int, void**, int>)Raw.F(P, DWriteFontFamily.GetFirstMatchingFont))(P, (int)weight, (int)stretch, (int)style, &made)); return new Font(made); }
    }
    sealed unsafe class Font : Native, IFont
    {
        internal Font(void* p) : base(p) { }
        int I(int slot) => ((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, slot))(P);
        public FontWeight Weight => (FontWeight)I(DWriteFont.GetWeight);
        public FontStretch Stretch => (FontStretch)I(DWriteFont.GetStretch);
        public FontStyle Style => (FontStyle)I(DWriteFont.GetStyle);
        public bool IsSymbolFont => I(DWriteFont.IsSymbolFont) != 0;
        public bool HasCharacter(uint c) { int r; Raw.Check(((delegate* unmanaged[Stdcall]<void*, uint, int*, int>)Raw.F(P, DWriteFont.HasCharacter))(P, c, &r)); return r != 0; }
        public FontMetrics Metrics { get { FontMetrics.Raw20 m; ((delegate* unmanaged[Stdcall]<void*, FontMetrics.Raw20*, void>)Raw.F(P, DWriteFont.GetMetrics))(P, &m); return new(m); } }
        public IFontFamily FontFamily { get { void* made; Raw.Check(((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(P, DWriteFont.GetFontFamily))(P, &made)); return new Family(made); } }
    }

    public partial struct FontMetrics
    {
        internal struct Raw20 { public ushort Em, Ascent, Descent; public short Gap; public ushort Cap, X; public short UnderPos; public ushort UnderThick; public short StrikePos; public ushort StrikeThick; }
        internal FontMetrics(Raw20 m)
        {
            this = default;
            DesignUnitsPerEm = m.Em; Ascent = m.Ascent; Descent = m.Descent; LineGap = m.Gap; CapHeight = m.Cap; XHeight = m.X; UnderlinePosition = m.UnderPos; UnderlineThickness = m.UnderThick; StrikethroughPosition = m.StrikePos; StrikethroughThickness = m.StrikeThick;
        }
    }

    unsafe class TextFormat : Native, ITextFormat
    {
        internal TextFormat(void* p) : base(p) { }
        int Get(int slot) => ((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(P, slot))(P);
        void Set(int slot, int value) => Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, int>)Raw.F(P, slot))(P, value));
        string Name(int length, int get)
        {
            int n = Get(length); var chars = new char[n + 1];
            fixed (char* c = chars) Raw.Check(((delegate* unmanaged[Stdcall]<void*, char*, int, int>)Raw.F(P, get))(P, c, n + 1));
            return new string(chars, 0, n);
        }
        public TextAlignment TextAlignment { get => (TextAlignment)Get(DWriteTextFormat.GetTextAlignment); set => Set(DWriteTextFormat.SetTextAlignment, (int)value); }
        public ParagraphAlignment ParagraphAlignment { get => (ParagraphAlignment)Get(DWriteTextFormat.GetParagraphAlignment); set => Set(DWriteTextFormat.SetParagraphAlignment, (int)value); }
        public WordWrapping WordWrapping { get => (WordWrapping)Get(DWriteTextFormat.GetWordWrapping); set => Set(DWriteTextFormat.SetWordWrapping, (int)value); }
        public ReadingDirection ReadingDirection { get => (ReadingDirection)Get(DWriteTextFormat.GetReadingDirection); set => Set(DWriteTextFormat.SetReadingDirection, (int)value); }
        public FlowDirection FlowDirection { get => (FlowDirection)Get(DWriteTextFormat.GetFlowDirection); set => Set(DWriteTextFormat.SetFlowDirection, (int)value); }
        public float IncrementalTabStop
        {
            get => ((delegate* unmanaged[Stdcall]<void*, float>)Raw.F(P, DWriteTextFormat.GetIncrementalTabStop))(P);
            set => Raw.Check(((delegate* unmanaged[Stdcall]<void*, float, int>)Raw.F(P, DWriteTextFormat.SetIncrementalTabStop))(P, value));
        }
        public LineSpacing LineSpacing
        {
            get { int how; float a, b; Raw.Check(((delegate* unmanaged[Stdcall]<void*, int*, float*, float*, int>)Raw.F(P, DWriteTextFormat.GetLineSpacing))(P, &how, &a, &b)); return LineSpacing.Made((LineSpacingMethod)how, a, b); }
            set => Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, float, float, int>)Raw.F(P, DWriteTextFormat.SetLineSpacing))(P, (int)value.Method, value.Height, value.Baseline));
        }
        public string FontFamilyName => Name(DWriteTextFormat.GetFontFamilyNameLength, DWriteTextFormat.GetFontFamilyName);
        public string LocaleName => Name(DWriteTextFormat.GetLocaleNameLength, DWriteTextFormat.GetLocaleName);
        public FontWeight FontWeight => (FontWeight)Get(DWriteTextFormat.GetFontWeight);
        public FontStyle FontStyle => (FontStyle)Get(DWriteTextFormat.GetFontStyle);
        public FontStretch FontStretch => (FontStretch)Get(DWriteTextFormat.GetFontStretch);
        public float FontSize => ((delegate* unmanaged[Stdcall]<void*, float>)Raw.F(P, DWriteTextFormat.GetFontSize))(P);
    }
    public partial struct LineSpacing { internal static LineSpacing Made(LineSpacingMethod method, float height, float baseline) => new() { Method = method, Height = height, Baseline = baseline }; }

    sealed unsafe class TextLayout : TextFormat, ITextLayout
    {
        internal TextLayout(void* p) : base(p) { }
        float F(int slot) => ((delegate* unmanaged[Stdcall]<void*, float>)Raw.F(P, slot))(P);
        void F(int slot, float v) => Raw.Check(((delegate* unmanaged[Stdcall]<void*, float, int>)Raw.F(P, slot))(P, v));
        public float MaxWidth { get => F(DWriteTextLayout.GetMaxWidth); set => F(DWriteTextLayout.SetMaxWidth, value); }
        public float MaxHeight { get => F(DWriteTextLayout.GetMaxHeight); set => F(DWriteTextLayout.SetMaxHeight, value); }
        public float MinWidth { get { float w; Raw.Check(((delegate* unmanaged[Stdcall]<void*, float*, int>)Raw.F(P, DWriteTextLayout.DetermineMinWidth))(P, &w)); return w; } }
        public TextMetrics Metrics { get { TextMetrics.Raw9 m; Raw.Check(((delegate* unmanaged[Stdcall]<void*, TextMetrics.Raw9*, int>)Raw.F(P, DWriteTextLayout.GetMetrics))(P, &m)); return new(m); } }
        public OverhangMetrics OverhangMetrics { get { OverhangMetrics m; Raw.Check(((delegate* unmanaged[Stdcall]<void*, OverhangMetrics*, int>)Raw.F(P, DWriteTextLayout.GetOverhangMetrics))(P, &m)); return m; } }
        struct Part { public int Start, Length; public Part(TextRange r) { Start = r.StartPosition; Length = r.Length; } public readonly TextRange Range => new(Start, Length); }
        void Set(int slot, int v, TextRange r) => Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, Part, int>)Raw.F(P, slot))(P, v, new(r)));
        void Set(int slot, float v, TextRange r) => Raw.Check(((delegate* unmanaged[Stdcall]<void*, float, Part, int>)Raw.F(P, slot))(P, v, new(r)));
        void Set(int slot, void* v, TextRange r) => Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, Part, int>)Raw.F(P, slot))(P, v, new(r)));
        T Get<T>(int slot, int at, out TextRange r) where T : unmanaged { T v; Part p; Raw.Check(((delegate* unmanaged[Stdcall]<void*, int, T*, Part*, int>)Raw.F(P, slot))(P, at, &v, &p)); r = p.Range; return v; }
        public void SetFontFamilyName(TextRange r, string name) { fixed (char* n = name) Set(DWriteTextLayout.SetFontFamilyName, n, r); }
        public void SetLocaleName(TextRange r, string name) { fixed (char* n = name) Set(DWriteTextLayout.SetLocaleName, n, r); }
        public void SetFontCollection(TextRange r, IFontCollection fonts) => Set(DWriteTextLayout.SetFontCollection, Of(fonts), r);
        public void SetFontSize(TextRange r, float v) => Set(DWriteTextLayout.SetFontSize, v, r);
        public void SetFontWeight(TextRange r, FontWeight v) => Set(DWriteTextLayout.SetFontWeight, (int)v, r);
        public void SetFontStyle(TextRange r, FontStyle v) => Set(DWriteTextLayout.SetFontStyle, (int)v, r);
        public void SetFontStretch(TextRange r, FontStretch v) => Set(DWriteTextLayout.SetFontStretch, (int)v, r);
        public void SetUnderline(TextRange r, bool v) => Set(DWriteTextLayout.SetUnderline, v ? 1 : 0, r);
        public void SetStrikethrough(TextRange r, bool v) => Set(DWriteTextLayout.SetStrikethrough, v ? 1 : 0, r);
        public void SetDrawingEffect(TextRange r, IObjectRef v) => Set(DWriteTextLayout.SetDrawingEffect, Of(v), r);
        public float GetFontSize(int at, out TextRange r) => Get<float>(DWriteTextLayout.GetFontSize, at, out r);
        public FontWeight GetFontWeight(int at, out TextRange r) => Get<FontWeight>(DWriteTextLayout.GetFontWeight, at, out r);
        public FontStyle GetFontStyle(int at, out TextRange r) => Get<FontStyle>(DWriteTextLayout.GetFontStyle, at, out r);
        public FontStretch GetFontStretch(int at, out TextRange r) => Get<FontStretch>(DWriteTextLayout.GetFontStretch, at, out r);
        public bool GetUnderline(int at, out TextRange r) => Get<int>(DWriteTextLayout.GetUnderline, at, out r) != 0;
        public bool GetStrikethrough(int at, out TextRange r) => Get<int>(DWriteTextLayout.GetStrikethrough, at, out r) != 0;
        struct Line { public int Length, Trailing, Newline; public float Height, Baseline; public int Trimmed; }
        public IReadOnlyList<LineMetrics> GetLineMetrics()
        {
            int n; ((delegate* unmanaged[Stdcall]<void*, void*, int, int*, int>)Raw.F(P, DWriteTextLayout.GetLineMetrics))(P, null, 0, &n);
            var all = new Line[n];
            fixed (Line* l = all) Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, int, int*, int>)Raw.F(P, DWriteTextLayout.GetLineMetrics))(P, l, n, &n));
            return all.Select(l => LineMetrics.Made(l.Length, l.Trailing, l.Newline, l.Height, l.Baseline, l.Trimmed != 0)).ToArray();
        }
        internal void Draw(Outliner to, float x, float y) => Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, void*, float, float, int>)Raw.F(P, DWriteTextLayout.Draw))(P, null, to.Pointer, x, y));
    }
    public partial struct LineMetrics { internal static LineMetrics Made(int length, int trailing, int newline, float height, float baseline, bool trimmed) => new() { Length = length, TrailingWhitespaceLength = trailing, NewlineLength = newline, Height = height, Baseline = baseline, IsTrimmed = trimmed }; }

    public partial struct TextMetrics
    {
        internal struct Raw9 { public float Left, Top, Width, WidthAll, Height, LayoutWidth, LayoutHeight; public int Bidi, Lines; }
        internal TextMetrics(Raw9 m) { this = default; Left = m.Left; Top = m.Top; Width = m.Width; WidthIncludingTrailingWhitespace = m.WidthAll; Height = HeightIncludingTrailingWhitespace = m.Height; WidthMax = Math.Max(m.Width, m.WidthAll); HeightMax = m.Height; LayoutWidth = m.LayoutWidth; LayoutHeight = m.LayoutHeight; MaxBidiReorderingDepth = m.Bidi; Size = new(Width, Height); SizeMax = new(WidthMax, HeightMax); LayoutSize = new(LayoutWidth, LayoutHeight); }
    }
    public partial struct TextRange
    {
        public static TextRange All => new(0, int.MaxValue);
        public static implicit operator TextRange(Range r) { int a = r.Start.GetOffset(int.MaxValue), b = r.End.GetOffset(int.MaxValue); return new(a, b - a); }
    }

    // DirectWrite tells this object each run of letters of a text; what it gets are their outlines.
    sealed unsafe class Outliner : IDisposable
    {
        struct Body { public void** Table; public IntPtr Me; }
        static readonly void** _table = Table();
        readonly Body* _body;
        readonly GCHandle _me;
        internal readonly List<IGeometry> Found = new();
        internal float PixelsPerDip = 1;
        internal bool NoSnapping;
        internal Matrix3x2Float Transform = Matrix3x2Float.Identity;
        internal void* Pointer => _body;
        internal Outliner() { _me = GCHandle.Alloc(this); _body = (Body*)NativeMemory.Alloc((nuint)sizeof(Body)); _body->Table = _table; _body->Me = GCHandle.ToIntPtr(_me); }
        public void Dispose() { NativeMemory.Free(_body); _me.Free(); }
        static Outliner Me(void* p) => (Outliner)GCHandle.FromIntPtr(((Body*)p)->Me).Target;

        static void** Table()
        {
            var t = (void**)NativeMemory.Alloc((nuint)(10 * sizeof(void*)));
            t[0] = (delegate* unmanaged[Stdcall]<void*, Guid*, void**, int>)&Ask;
            t[1] = t[2] = (delegate* unmanaged[Stdcall]<void*, uint>)&Count;
            t[3] = (delegate* unmanaged[Stdcall]<void*, void*, int*, int>)&Snapping;
            t[4] = (delegate* unmanaged[Stdcall]<void*, void*, Matrix3x2Float*, int>)&Current;
            t[5] = (delegate* unmanaged[Stdcall]<void*, void*, float*, int>)&Scale;
            t[6] = (delegate* unmanaged[Stdcall]<void*, void*, float, float, int, Run*, void*, void*, int>)&Letters;
            t[7] = (delegate* unmanaged[Stdcall]<void*, void*, float, float, Bar*, void*, int>)&Under;
            t[8] = (delegate* unmanaged[Stdcall]<void*, void*, float, float, Bar*, void*, int>)&Under;
            t[9] = (delegate* unmanaged[Stdcall]<void*, void*, float, float, void*, int, int, void*, int>)&Object;
            return t;
        }
        struct Run { public void* Face; public float Size; public int Count; public ushort* Letters; public float* Advances; public void* Offsets; public int Sideways, Level; }
        struct Bar { public float Width, Thickness, Offset; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Ask(void* me, Guid* id, void** to) { *to = me; return *id == IdDWriteTextRenderer || *id == IdDWritePixelSnapping || *id == new Guid("00000000-0000-0000-C000-000000000046") ? 0 : Nothing(to); }
        static int Nothing(void** to) { *to = null; return unchecked((int)0x80004002); }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static uint Count(void* me) => 1;
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Snapping(void* me, void* with, int* off) { *off = Me(me).NoSnapping ? 1 : 0; return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Current(void* me, void* with, Matrix3x2Float* m) { *m = Me(me).Transform; return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Scale(void* me, void* with, float* scale) { *scale = Me(me).PixelsPerDip; return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })]
        static int Letters(void* me, void* with, float x, float y, int measuring, Run* run, void* about, void* effect)
        {
            try
            {
                var factory = Gpu.It.Factory;
                using var path = factory.CreatePathGeometry();
                using (var sink = path.Open())
                {
                    Raw.Check(((delegate* unmanaged[Stdcall]<void*, float, ushort*, float*, void*, int, int, int, void*, int>)Raw.F(run->Face, DWriteFontFace.GetGlyphRunOutline))(run->Face, run->Size, run->Letters, run->Advances, run->Offsets, run->Count, run->Sideways, run->Level & 1, Native.Of(sink)));
                    sink.Close();
                }
                Me(me).Found.Add(factory.CreateTransformedGeometry(path, Matrix3x2Float.Translation(x, y)));
                return 0;
            }
            catch (Exception e) { return e.HResult < 0 ? e.HResult : -1; }
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })]
        static int Under(void* me, void* with, float x, float y, Bar* bar, void* effect)
        {
            try { Me(me).Found.Add(Gpu.It.Factory.CreateRectangleGeometry(new RectFloat(x, y + bar->Offset, bar->Width, bar->Thickness))); return 0; }
            catch (Exception e) { return e.HResult < 0 ? e.HResult : -1; }
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Object(void* me, void* with, float x, float y, void* it, int sideways, int right, void* effect) => 0;
    }

    public static class DirectWriteFactory { public static IDirectWriteFactory CreateRef() => TextFactory.It; }

    sealed class FontMap : RefTrackedObject, IGdiFontMap
    {
        readonly string[] _names;
        internal FontMap(bool hide) { HideInactiveFonts = hide; using var all = new InstalledFontCollection(); _names = all.Families.Select(f => f.Name).Where(n => n != "").Distinct().ToArray(); }
        public bool HideInactiveFonts { get; }
        public int Count => _names.Length;
        public bool IsReadOnly => true;
        public void Add(string item) => throw new NotSupportedException();
        public void Clear() => throw new NotSupportedException();
        public bool Remove(string item) => throw new NotSupportedException();
        public bool Contains(string item) => _names.Contains(item, StringComparer.OrdinalIgnoreCase);
        public void CopyTo(string[] to, int at) => _names.CopyTo(to, at);
        public IEnumerator<string> GetEnumerator() => ((IEnumerable<string>)_names).GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => _names.GetEnumerator();
        public FontProperties TryGetFontProperties(string name) => Contains(name) ? new(name, FontWeight.Normal, FontStretch.Normal, FontStyle.Normal, TextDecorations.None) : null;
    }
    sealed class WindowFonts : RefTrackedObject, ISystemFonts
    {
        static SizedFontProperties Of(System.Drawing.Font f) => new(new(f.FontFamily.Name, f.Bold ? FontWeight.Bold : FontWeight.Normal, FontStretch.Normal, f.Italic ? FontStyle.Italic : FontStyle.Normal, TextDecorations.None), f.SizeInPoints * 96 / 72);
        public SizedFontProperties Caption => Of(System.Drawing.SystemFonts.CaptionFont);
        public SizedFontProperties SmallCaption => Of(System.Drawing.SystemFonts.SmallCaptionFont);
        public SizedFontProperties Menu => Of(System.Drawing.SystemFonts.MenuFont);
        public SizedFontProperties Status => Of(System.Drawing.SystemFonts.StatusFont);
        public SizedFontProperties Message => Of(System.Drawing.SystemFonts.MessageBoxFont);
    }

    public static class DirectWriteFactoryExtensions
    {
        public static IGdiFontMap GetGdiFontMap(this IDirectWriteFactory factory, bool hideInactiveFonts = true) => new FontMap(hideInactiveFonts);
        public static ISystemFonts GetSystemFonts(this IDirectWriteFactory factory, bool refresh = true) => new WindowFonts();
        public static ITextFormat CreateTextFormat(this IDirectWriteFactory factory, FontProperties p, float dipSize, IFontCollection fontCollection = null, string localeName = null) => factory.CreateTextFormat(p.FontFamilyName, fontCollection, p.Weight, p.Style, p.Stretch, dipSize, localeName);
        public static ITextFormat CreateTextFormat(this IDirectWriteFactory factory, SizedFontProperties p, IFontCollection fontCollection = null, string localeName = null) => factory.CreateTextFormat(p.FontFamilyName, fontCollection, p.Weight, p.Style, p.Stretch, p.DipSize, localeName);
    }

    public readonly struct TextMeasurement : IEquatable<TextMeasurement>
    {
        internal TextMeasurement(TextMetrics m, OverhangMetrics o, float maxWidth, float maxHeight)
        {
            Width = m.WidthMax; Height = m.HeightMax;
            OverhangLeft = o.Left; OverhangTop = o.Top; OverhangRight = maxWidth + o.Right - Width; OverhangBottom = maxHeight + o.Bottom - Height;
        }
        public float Width { get; }
        public float Height { get; }
        public SizeDouble Size => new(Width, Height);
        public float OverhangLeft { get; }
        public float OverhangTop { get; }
        public float OverhangRight { get; }
        public float OverhangBottom { get; }
        public RectFloat BlackBoxBounds => new(-OverhangLeft, -OverhangTop, Width + OverhangLeft + OverhangRight, Height + OverhangTop + OverhangBottom);
        public RectFloat SafeClipBounds { get { float l = Math.Min(0, -OverhangLeft) - 1, t = Math.Min(0, -OverhangTop) - 1; return new(l, t, Width + Math.Max(0, OverhangRight) + 1 - l, Height + Math.Max(0, OverhangBottom) + 1 - t); } }
        public bool Equals(TextMeasurement o) => Width == o.Width && Height == o.Height && OverhangLeft == o.OverhangLeft && OverhangTop == o.OverhangTop && OverhangRight == o.OverhangRight && OverhangBottom == o.OverhangBottom;
        public override bool Equals(object o) => o is TextMeasurement t && Equals(t);
        public static bool operator ==(in TextMeasurement a, in TextMeasurement b) => a.Equals(b);
        public static bool operator !=(in TextMeasurement a, in TextMeasurement b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(Width, Height, OverhangLeft, OverhangTop, OverhangRight, OverhangBottom);
    }

    public static class TextLayoutExtensions
    {
        public static TextMeasurement Measure(this ITextLayout l) => new(l.Metrics, l.OverhangMetrics, l.MaxWidth, l.MaxHeight);
        public static void SetFontProperties(this ITextLayout l, TextRange r, FontProperties p)
        {
            l.SetFontFamilyName(r, p.FontFamilyName); l.SetFontWeight(r, p.Weight); l.SetFontStretch(r, p.Stretch); l.SetFontStyle(r, p.Style);
            l.SetUnderline(r, p.Decorations.HasFlag(TextDecorations.Underline)); l.SetStrikethrough(r, p.Decorations.HasFlag(TextDecorations.Strikethrough));
        }
        public static void SetFontProperties(this ITextLayout l, TextRange r, SizedFontProperties p) { l.SetFontProperties(r, (FontProperties)p); l.SetFontSize(r, p.DipSize); }
        public static float GetFontSize(this ITextLayout l, int at) => l.GetFontSize(at, out _);
        public static FontStretch GetFontStretch(this ITextLayout l, int at) => l.GetFontStretch(at, out _);
        public static FontStyle GetFontStyle(this ITextLayout l, int at) => l.GetFontStyle(at, out _);
        public static FontWeight GetFontWeight(this ITextLayout l, int at) => l.GetFontWeight(at, out _);
        public static bool GetStrikethrough(this ITextLayout l, int at) => l.GetStrikethrough(at, out _);
        public static bool GetUnderline(this ITextLayout l, int at) => l.GetUnderline(at, out _);
    }
}
