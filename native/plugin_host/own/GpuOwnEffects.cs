// The effects that Direct2D has itself, without it (see GpuOwn.cs): for each its settings by number, and the steps that it is made of.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Runtime.InteropServices;
using PaintDotNet.ComponentModel;
using PaintDotNet.Dxgi;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    sealed class OwnEffect : EffectNode, IDeviceEffect
    {
        internal readonly Direct2D1.Known.Entry It;
        readonly Guid _id;
        readonly byte[][] _values;
        readonly object[] _objects;
        Node _last;
        internal static OwnEffect Of(in DeviceEffectID id) => Direct2D1.Known.All.TryGetValue(id.Guid, out var it) ? new(id.Guid, it) : null;
        OwnEffect(Guid id, Direct2D1.Known.Entry it) { _id = id; It = it; _values = it.Settings.Select(s => s.First).ToArray(); _objects = new object[_values.Length]; base.InputCount = it.Inputs; }
        protected override void Free() { base.Free(); _last?.Let(); _last = null; foreach (var o in _objects) (o as IDisposable)?.Dispose(); }
        public override int InputCount { get => base.InputCount; set { if (value < It.Least || value > It.Most) throw new ArgumentException($"{It.Name} can't have {value} inputs"); base.InputCount = value; } }
        protected override Node Build() { var made = OwnEffects.Make(this); _last?.Let(); return _last = made; }

        // (what every effect says about itself has numbers from 0x80000000 on: id, name, author, category, description, -, kept, precision, least and most inputs)
        const int Top = unchecked((int)0x80000000);
        readonly byte[][] _about = new byte[10][];
        byte[] About(int i) => _about[i] ?? i switch { 0 => _id.ToByteArray(), 1 => MemoryMarshal.AsBytes((It.Name + "\0").AsSpan()).ToArray(), 8 => BitConverter.GetBytes(It.Least), 9 => BitConverter.GetBytes(It.Most), >= 2 and <= 5 => new byte[2], _ => new byte[4] };
        bool There(int i) => i >= 0 ? i < _values.Length : i - Top < 10;
        public override int PropertyCount => _values.Length;
        public override bool TryGetPropertyName(int index, out string name) { name = index >= 0 && There(index) ? It.Settings[index].Name : null; return name != null; }
        public override bool TryGetPropertyIndex(string name, out int index) { index = Array.FindIndex(It.Settings, s => s.Name == name); return index >= 0; }
        public override bool TryGetPropertyType(int index, out DeviceEffectPropertyType type) { type = index >= 0 && There(index) ? It.Settings[index].Type : 0; return type != 0; }
        public override bool TryGetValueSize(int index, out int size) { size = !There(index) ? 0 : index < 0 ? About(index - Top).Length : _values[index].Length; return There(index); }
        public override void GetValue(int index, DeviceEffectPropertyType type, Span<byte> data)
        {
            if (!There(index)) throw new ArgumentException($"{It.Name} has no setting {index}");
            data.Clear();
            var v = index < 0 ? About(index - Top) : _values[index];
            v.AsSpan(0, Math.Min(v.Length, data.Length)).CopyTo(data);
        }
        public override void SetValue(int index, DeviceEffectPropertyType type, ReadOnlySpan<byte> data)
        {
            if (!There(index)) throw new ArgumentException($"{It.Name} has no setting {index}");
            if (index < 0) { _about[index - Top] = data.ToArray(); return; }
            if (It.Settings[index].Name.EndsWith("Table") && data.Length < 8) throw new ArgumentException("A table needs two values at least");
            if (data.SequenceEqual(_values[index])) return;
            _values[index] = data.ToArray();
            Changed();
        }
        public override void SetValueRef(int index, DeviceEffectPropertyType type, IObjectRef value) { (_objects[index] as IDisposable)?.Dispose(); _objects[index] = Refs.Of(value); Changed(); }
        public override IObjectRef GetValueRef(int index, DeviceEffectPropertyType type, Type interfaceType) => Refs.Of(_objects[index] as IObjectRef);

        int N(string name) { int i = Array.FindIndex(It.Settings, s => s.Name == name); return i >= 0 ? i : throw new ArgumentException(name); }
        internal T Get<T>(string name) where T : unmanaged { T v = default; GetValue(N(name), 0, MemoryMarshal.AsBytes(new Span<T>(ref v))); return v; }
        internal float F(string name) => Get<float>(name);
        internal int I(string name) => Get<int>(name);
        internal bool B(string name) => Get<int>(name) != 0;
        internal float2 F2(string name) => Get<float2>(name);
        internal float3 F3(string name) => Get<float3>(name);
        internal float4 F4(string name) => Get<float4>(name);
        internal float[] Row(string name) => MemoryMarshal.Cast<byte, float>(_values[N(name)]).ToArray();
        internal object Object(string name) => _objects[N(name)];
        // (what the effect "Histogram" found)
        internal void Counted(float[] all) => _values[N("HistogramOutput")] = MemoryMarshal.AsBytes(all.AsSpan()).ToArray();
    }

    static class OwnEffects
    {
        // ------------------------------------------------------------------------------------------------ a picture somewhere else
        // ``a``, ``b``, ``c``: from a place in the result to one in the picture (x = a . (px, py, 1) / c . (px, py, 1), y with b). ``box``: the part of the picture that is taken.
        // ``border``: 2 and 3 as the program says. ``mean``: simply what all the pixels that fall together have in the middle.
        internal static Run Spread(Node of, float3 a, float3 b, float3 c, InterpolationMode how, ExtendMode x, ExtendMode y, EdgesF box, float opacity, int border, float sharp = 0, bool mean = false, float smooth = 0)
        {
            float2 shrunk = new(MathF.Sqrt(a.X * a.X + a.Y * a.Y), MathF.Sqrt(b.X * b.X + b.Y * b.Y));
            bool straight = c.X == 0 && c.Y == 0, endless = (int)x != 3 || (int)y != 3;
            float most = Math.Clamp(MathF.Max(shrunk.X, shrunk.Y), 1, 16);
            float far = mean ? most : how switch { InterpolationMode.NearestNeighbor => 0, InterpolationMode.Cubic => 2, InterpolationMode.HighQualityCubic => 2 * most, InterpolationMode.Linear => 1, _ => 1 + most };
            Area whole = Area.Around(box), reach = Area.All;
            if (!endless && straight && !whole.Empty && whole.L > -Area.Far && whole.R < Area.Far && whole.T > -Area.Far && whole.B < Area.Far)
            {
                var back = new Matrix3x2Float(a.X, b.X, a.Y, b.Y, a.Z, b.Z);
                if (back.HasInverse) reach = Area.Around(Area.Bounds(new RectFloat(box.Left - far, box.Top - far, box.Right - box.Left + 2 * far, box.Bottom - box.Top + 2 * far), back.Inverse));
            }
            else if (!endless && whole.Empty) reach = Area.None;
            Area Wanted(int i, Area want, Area[] all)
            {
                if (!straight) return all[0];
                var q = want.Through(new Matrix3x2Float(a.X, b.X, a.Y, b.Y, a.Z, b.Z)).Grow((long)far + 1, (long)far + 1);
                if (!endless || whole.Has(q)) return q;
                var ((l, r), (t, d)) = (Side(q.L, q.R, whole.L, whole.R, x), Side(q.T, q.B, whole.T, whole.B, y));
                return new(l, t, r, d);
            }
            var edges = new float4(box.Left, box.Top, box.Right, box.Bottom);
            return Run.Of(new Programs.Spread(mean ? 6 : (int)how, (int)x, (int)y, border, edges, a, b, c, shrunk, opacity, how == InterpolationMode.HighQualityCubic ? 0.5f + 1.5f * sharp : sharp == 0 ? 0.5f : sharp, smooth), -1, of).With(_ => reach, Wanted).ByNumber();
        }
        // (what is needed of a picture from ``from`` to ``to`` that goes on beyond its edges)
        static (long, long) Side(long l, long r, long from, long to, ExtendMode e) => l >= from && r <= to ? (l, r) : e == ExtendMode.Clamp ? (Math.Clamp(l, from, Math.Max(from, to - 1)), Math.Clamp(r, Math.Min(from + 1, to), to)) : (from, to);

        // The same by a matrix for three dimensions. ``cut``: 0 soft at the edges, 2 and 3 as above.
        internal static Run Turned(Node of, Matrix4x4 m, InterpolationMode how, EdgesF box, float opacity, int cut, out Area reach, float sharp = 0)
        {
            var flat = new Matrix4x4(m.M11, m.M12, m.M14, 0, m.M21, m.M22, m.M24, 0, m.M41, m.M42, m.M44, 0, 0, 0, 0, 1);
            reach = Area.None;
            if (!Matrix4x4.Invert(flat, out var i)) return Run.Of(new Programs.Times(0), 0, of);
            var e = new EdgesF { Left = float.MaxValue, Top = float.MaxValue, Right = float.MinValue, Bottom = float.MinValue };
            bool behind = false, large = how is InterpolationMode.HighQualityCubic or InterpolationMode.MultisampleLinear or InterpolationMode.Anisotropic;
            // (how far beyond its edges a soft picture goes: half a pixel of its own, or as far as what it is made of reaches)
            float Out(float x, float y) => cut != 0 ? 0 : how switch { InterpolationMode.NearestNeighbor => 0, InterpolationMode.Linear => .5f, InterpolationMode.Cubic => 1.5f, InterpolationMode.HighQualityCubic => MathF.Max(1.5f, 2 * MathF.Sqrt(x * x + y * y) - .5f), _ => .5f + .75f * MathF.Max(1, MathF.Sqrt(x * x + y * y)) };
            float mx = Out(i.M11, i.M21), my = Out(i.M12, i.M22);
            for (int k = 0; k < 4; k++)
            {
                var v = Vector4.Transform(new Vector4((k & 1) == 0 ? box.Left - mx : box.Right + mx, (k & 2) == 0 ? box.Top - my : box.Bottom + my, 0, 1), m);
                if (v.W <= 1e-4f) { behind = true; continue; }
                e.Left = MathF.Min(e.Left, v.X / v.W); e.Right = MathF.Max(e.Right, v.X / v.W); e.Top = MathF.Min(e.Top, v.Y / v.W); e.Bottom = MathF.Max(e.Bottom, v.Y / v.W);
            }
            reach = behind ? Area.All : cut == 2 ? Area.Around(e) : Nearest(new(e.Left, e.Top, e.Right, e.Bottom));
            var r = reach;
            var edge = cut == 3 ? ExtendMode.Clamp : (ExtendMode)3;
            return Spread(of, new(i.M11, i.M21, i.M31), new(i.M12, i.M22, i.M32), new(i.M13, i.M23, i.M33), how, edge, edge, box, opacity, cut, sharp).With(_ => r);
        }

        // ------------------------------------------------------------------------------------------------ parts of several of them
        static Run Each(Node of, float4 r, float4 g, float4 b, float4 a, float4 more = default, bool straight = false, bool clamp = false) => Run.Of(new Programs.Matrix(r, g, b, a, more, straight ? 1 : 0, clamp ? 1 : 0), -1, of);
        // (rows of three: what red, green and blue become, of red, green and blue)
        static Run Mixed(Node of, float[] m, bool straight = false, bool clamp = false) => Each(of, new(m[0], m[3], m[6], 0), new(m[1], m[4], m[7], 0), new(m[2], m[5], m[8], 0), new(0, 0, 0, 1), default, straight, clamp);
        internal static Node Blended(int mode, Node under, Node over) => Run.Of(new Programs.Blended(mode), -1, under, over);

        // A picture that goes on beyond its edges.
        internal static Run Edged(Node of, ExtendMode x, ExtendMode y)
        {
            return Run.Late(all => new Programs.Edge((int)x, (int)y, all[0].Numbers), -1, of).With(all => all[0].Empty ? Area.None : Area.All, (i, want, all) => { var b = all[0]; var ((l, r), (t, d)) = (Side(want.L, want.R, b.L, b.R, x), Side(want.T, want.B, b.T, b.B, y)); return new(l, t, r, d); }).ByNumber();
        }
        // (with the edge "hard" nothing comes in from outside, and nothing goes out)
        static Node Within(Node of, bool hard, Func<Node, Node> how, ExtendMode beyond = ExtendMode.Clamp) => !hard ? how(of) : Then(Then(Edged(of, beyond, beyond), how), n => new Like(n, of));

        internal static Node Soft(Node of, float much)
        {
            if (much <= 0) return of;
            int less = 1;
            while (much / less > 24) less *= 2;
            if (less > 1)
            {
                var end = new EdgesF { Left = float.NegativeInfinity, Top = float.NegativeInfinity, Right = float.PositiveInfinity, Bottom = float.PositiveInfinity };
                var small = Spread(of, new(less, 0, 0), new(0, less, 0), new(0, 0, 1), InterpolationMode.Linear, (ExtendMode)3, (ExtendMode)3, end, 1, 0, 0, true).With(all => Smaller(all[0], less), (_, want, _) => new Area(want.L * less, want.T * less, want.R * less, want.B * less).Grow(2 * less, 2 * less));
                float left = MathF.Sqrt(MathF.Max(much * much - less * less / 6f - less * less / 6f, 1)) / less;
                int reach = (int)MathF.Ceiling(much * 3);
                return Spread(Soft(small, left), new(1f / less, 0, 0), new(0, 1f / less, 0), new(0, 0, 1), InterpolationMode.Cubic, (ExtendMode)3, (ExtendMode)3, end, 1, 0, 1e-9f, false, 1).With(all => new Area(all[0].L * less, all[0].T * less, all[0].R * less, all[0].B * less), (_, want, _) => Smaller(want, less).Grow(2, 2));
            }
            int far = (int)MathF.Ceiling(much * 3);
            float k = 1 / (2 * much * much);
            var flat = Run.Of(new Programs.Soft(new(1, 0), far, k), -1, of).With(all => all[0].Grow(far, 0), (_, want, _) => want.Grow(far, 0)).ByNumber();
            return Run.Of(new Programs.Soft(new(0, 1), far, k), -1, flat).With(all => all[0].Grow(0, far), (_, want, _) => want.Grow(0, far)).ByNumber();
        }
        static Area Smaller(Area a, int by) { if (a.Empty) return a; static long Down(long v, int by) => (long)Math.Floor((double)v / by); return new(a.L <= -Area.Far ? a.L : Down(a.L, by) - 1, a.T <= -Area.Far ? a.T : Down(a.T, by) - 1, a.R >= Area.Far ? a.R : -Down(-a.R, by) + 1, a.B >= Area.Far ? a.B : -Down(-a.B, by) + 1); }

        static Node Moved(OwnEffect e, Node of, Matrix4x4 m, float sharp = 0, string how = "InterpolationMode", string border = "BorderMode") => Moved(of, m, sharp, (InterpolationMode)e.I(how), border != null && e.I(border) == 1);
        internal static Node Moved(Node of, Matrix4x4 m, float sharp, InterpolationMode way, bool hard)
        {
            if (way == InterpolationMode.HighQualityCubic && m.M14 == 0 && m.M24 == 0 && m.M44 == 1)
            {
                // (made smaller first, then moved or turned)
                float x = MathF.Min(1, MathF.Sqrt(m.M11 * m.M11 + m.M12 * m.M12)), y = MathF.Min(1, MathF.Sqrt(m.M21 * m.M21 + m.M22 * m.M22));
                if ((x < 1 || y < 1) && x > 1e-4f && y > 1e-4f)
                {
                    var rest = Matrix4x4.CreateScale(1 / x, 1 / y, 1) * m;
                    var small = new Later(of, all => Ended(all[0]) ? Turned(of, Matrix4x4.CreateScale(x, y, 1), way, all[0].Edges, 1, hard ? 3 : 0, out _, sharp) : Endless(of, Matrix4x4.CreateScale(x, y, 1), way));
                    if (rest.IsIdentity) return small;
                    return Then(small, n => new Later(n, all => Ended(all[0]) ? Turned(n, rest, InterpolationMode.Cubic, all[0].Edges, 1, hard ? 3 : 0, out _) : Endless(n, rest, InterpolationMode.Cubic)));
                }
            }
            return new Later(of, all => Ended(all[0]) ? Turned(of, m, way, all[0].Edges, 1, hard ? 3 : 0, out _, sharp) : Endless(of, m, way));
        }
        static bool Ended(Area a) => a.L > -Area.Far && a.R < Area.Far && a.T > -Area.Far && a.B < Area.Far;
        static Node Endless(Node of, Matrix4x4 m, InterpolationMode how) => Endless(of, m, how, new EdgesF { Left = -1e9f, Top = -1e9f, Right = 1e9f, Bottom = 1e9f });
        internal static Node Endless(Node of, Matrix4x4 m, InterpolationMode how, EdgesF box)
        {
            var flat = new Matrix4x4(m.M11, m.M12, m.M14, 0, m.M21, m.M22, m.M24, 0, m.M41, m.M42, m.M44, 0, 0, 0, 0, 1);
            if (!Matrix4x4.Invert(flat, out var i)) return new Cut(of, Area.None);
            return Spread(of, new(i.M11, i.M21, i.M31), new(i.M12, i.M22, i.M32), new(i.M13, i.M23, i.M33), how, ExtendMode.Clamp, ExtendMode.Clamp, box, 1, 0);
        }
        internal static Matrix4x4 Flat(Matrix3x2Float m) => new(m.M11, m.M12, 0, 0, m.M21, m.M22, 0, 0, 0, 0, 1, 0, m.OffsetX, m.OffsetY, 0, 1);
        static Matrix4x4 Larger(Vector2 by, Vector2 about) => Flat(new Matrix3x2Float(by.X, 0, 0, by.Y, about.X * (1 - by.X), about.Y * (1 - by.Y)));

        static Node Curved(OwnEffect e, int kind, string a, string b, string c)
        {
            string[] names = { "Red", "Green", "Blue", "Alpha" };
            float4 Four(string s) => s == null ? default : new(e.F(names[0] + s), e.F(names[1] + s), e.F(names[2] + s), e.F(names[3] + s));
            int4 off = new(e.I("RedDisable"), e.I("GreenDisable"), e.I("BlueDisable"), e.I("AlphaDisable")), counts = default;
            (Tex, int, int, int, int)[] tables = null;
            if (kind >= 2)
            {
                var rows = names.Select(n => e.Row(n + "Table")).ToArray();
                if (rows.Any(r => r.Length == 0)) throw new ArgumentException("an empty table");
                counts = new(rows[0].Length, rows[1].Length, rows[2].Length, rows[3].Length);
                tables = new[] { Table(rows) };
            }
            return Run.Of(new Programs.Curves(kind, off, counts, Four(a), Four(b), Four(c), e.I("ClampOutput")), -1, tables, e.Input(0));
        }
        // (numbers that a program looks up: a row for each, as the red of a texture)
        static unsafe (Tex, int, int, int, int) Table(params float[][] rows)
        {
            int w = rows.Max(r => r.Length);
            var all = new float[w * rows.Length];
            for (int y = 0; y < rows.Length; y++) rows[y].CopyTo(all, y * w);
            fixed (float* f = all) return (Card.It.Table(w, rows.Length, Own.R32F, f, w * 4), 0, 3, 3, 3);
        }

        // ------------------------------------------------------------------------------------------------ the effects
        internal static Node Make(OwnEffect e)
        {
            Node In(int i) => e.Input(i);
            switch (e.It.Name)
            {
                // ---- colours
                case "Flood": { var c = e.F4("Color"); return Run.Of(new Programs.Filled(c), -1).With(_ => Area.All); }
                case "ColorMatrix": { var m = e.Row("ColorMatrix"); float4 Line(int i) => new(m[4 * i], m[4 * i + 1], m[4 * i + 2], m[4 * i + 3]); return Each(In(0), Line(0), Line(1), Line(2), Line(3), Line(4), e.I("AlphaMode") == 1, e.B("ClampOutput")); }
                case "Opacity": return Run.Of(new Programs.Times(e.F("Opacity")), -1, In(0));
                case "Premultiply": return Run.Of(new Programs.Little(0, default, default), -1, In(0));
                case "UnPremultiply": return Run.Of(new Programs.Little(1, default, default), -1, In(0));
                case "LuminanceToAlpha": return Run.Of(new Programs.Little(2, default, default), -1, In(0));
                case "Grayscale": return Mixed(In(0), new[] { .299f, .587f, .114f, .299f, .587f, .114f, .299f, .587f, .114f });
                case "Invert": return Each(In(0), new(-1, 0, 0, 0), new(0, -1, 0, 0), new(0, 0, -1, 0), new(1, 1, 1, 1));
                case "Saturation": { float s = e.F("Saturation"), r = .2126f * (1 - s), g = .7152f * (1 - s), b = .0722f * (1 - s); return Mixed(In(0), new[] { r + s, g, b, r, g + s, b, r, g, b + s }); }
                case "HueRotation":
                {
                    float a = e.F("Angle") * MathF.PI / 180, c = MathF.Cos(a), s = MathF.Sin(a);
                    return Mixed(In(0), new[] { .213f + c * .787f - s * .213f, .715f - c * .715f - s * .715f, .072f - c * .072f + s * .928f, .213f - c * .213f + s * .143f, .715f + c * .285f + s * .14f, .072f - c * .072f - s * .283f, .213f - c * .213f - s * .787f, .715f - c * .715f + s * .715f, .072f + c * .928f + s * .072f });
                }
                case "LinearTransfer": return Curved(e, 0, "YIntercept", "Slope", null);
                case "GammaTransfer": return Curved(e, 1, "Amplitude", "Exponent", "Offset");
                case "TableTransfer": return Curved(e, 2, null, null, null);
                case "DiscreteTransfer": return Curved(e, 3, null, null, null);

                // ---- several pictures
                case "AlphaMask": return Run.Of(new Programs.Masked2(3), -1, In(0), In(1)).With(all => all[0].And(all[1]));
                case "CrossFade": return Run.Of(new Programs.Cross(e.F("Weight")), -1, In(0), In(1));
                case "ArithmeticComposite": return Run.Of(new Programs.Arithmetic(e.F4("Coefficients"), e.I("ClampOutput")), -1, In(0), In(1));
                case "Blend": return Blended(e.I("Mode"), In(0), In(1));
                case "Composite":
                {
                    int mode = e.I("Mode");
                    var all = In(0);
                    for (int i = 1; i < e.InputCount; i++) all = mode == 11 ? Run.Late(a => new Programs.Where(a[1].Numbers), -1, all, In(i)) : Run.Of(new Programs.Composed(mode), -1, all, In(i)).With(mode is 2 or 3 ? a => a[0].And(a[1]) : mode is 5 or 6 or 12 ? a => a[0] : mode is 4 or 7 or 10 ? a => a[1] : null);
                    return all;
                }

                // ---- places
                case "OpacityMetadata": return new Cut(In(0), Area.All);
                case "Border": return Edged(In(0), (ExtendMode)e.I("EdgeModeX"), (ExtendMode)e.I("EdgeModeY"));
                case "Crop": { var r = e.F4("Rect"); var a = Nearest(r); return Whole(r) || e.I("BorderMode") == 1 ? new Cut(In(0), a) : Run.Of(new Programs.Within(r), -1, In(0)).With(all => all[0].And(a)); }
                case "Atlas": { var a = Nearest(e.F4("InputRect")); return Then(new Cut(In(0), a), n => new Shift(n, -a.L, -a.T)); }
                case "2DAffineTransform": return Moved(e, In(0), Flat(e.Get<Matrix3x2Float>("TransformMatrix")), e.F("Sharpness"));
                case "3DTransform": return Moved(e, In(0), e.Get<Matrix4x4>("TransformMatrix"));
                case "3DPerspectiveTransform":
                {
                    float depth = e.F("Depth"), turn = MathF.PI / 180; Vector2 eye = e.Get<Vector2>("PerspectiveOrigin"); Vector3 near = e.Get<Vector3>("LocalOffset"), all = e.Get<Vector3>("GlobalOffset"), about = e.Get<Vector3>("RotationOrigin"), by = e.Get<Vector3>("Rotation") * turn;
                    var m = Matrix4x4.CreateTranslation(near - about) * Matrix4x4.CreateRotationX(by.X) * Matrix4x4.CreateRotationY(by.Y) * Matrix4x4.CreateRotationZ(by.Z) * Matrix4x4.CreateTranslation(about + all - new Vector3(eye, 0));
                    var far = Matrix4x4.Identity; if (depth > 0) far.M34 = -1 / depth;
                    return Moved(e, In(0), m * far * Matrix4x4.CreateTranslation(new Vector3(eye, 0)));
                }
                case "Scale": return Moved(e, In(0), Larger(e.Get<Vector2>("Scale"), e.Get<Vector2>("CenterPoint")), e.F("Sharpness"));
                case "DpiCompensation": return Moved(e, In(0), Larger(new Vector2(96) / e.Get<Vector2>("InputDpi"), default));
                case "GaussianBlur": return Within(In(0), e.I("BorderMode") == 1, n => Soft(n, e.F("StandardDeviation")), ExtendMode.Mirror);
                case "Shadow": { var c = e.F4("Color"); return Soft(Each(In(0), default, default, default, new(c.X * c.W, c.Y * c.W, c.Z * c.W, c.W)), e.F("BlurStandardDeviation")); }
                case "Morphology":
                {
                    int most = e.I("Mode"), w = e.I("Width"), h = e.I("Height");
                    Node One(Node of, int2 along, int size)
                    {
                        if (size <= 1) return of;
                        int from = -(size / 2), to = from + size - 1;
                        Area Out(Area a) => a.Empty ? a : most == 1 ? (along.X == 1 ? new(a.L - to, a.T, a.R - from, a.B) : new(a.L, a.T - to, a.R, a.B - from)) : along.X == 1 ? new(a.L - from, a.T, a.R - to, a.B) : new(a.L, a.T - from, a.R, a.B - to);
                        Area Back(Area a) => along.X == 1 ? new(a.L + from, a.T, a.R + to, a.B) : new(a.L, a.T + from, a.R, a.B + to);
                        return Run.Of(new Programs.Extreme(along, from, to, most), -1, of).With(all => Out(all[0]), (_, want, _) => Back(want)).ByNumber();
                    }
                    return One(One(In(0), new(1, 0), w), new(0, 1), h);
                }

                // ---- more colours
                case "Contrast": return Run.Of(new Programs.Little(3, new(e.F("Contrast"), e.I("ClampInput"), 0, 0), default), -1, In(0));
                case "Exposure": { float k = MathF.Pow(2, e.F("ExposureValue")); return Each(In(0), new(k, 0, 0, 0), new(0, k, 0, 0), new(0, 0, k, 0), new(0, 0, 0, 1)); }
                case "Posterize": return Run.Of(new Programs.Little(4, new(e.I("RedValueCount"), e.I("GreenValueCount"), e.I("BlueValueCount"), 0), default), -1, In(0));
                case "RgbToHue": return Run.Of(new Programs.Little(5 + e.I("OutputColorSpace"), default, default), -1, In(0));
                case "HueToRgb": return Run.Of(new Programs.Little(7 + e.I("InputColorSpace"), default, default), -1, In(0));
                case "Brightness": { var w = e.F2("WhitePoint"); var b = e.F2("BlackPoint"); return Run.Of(new Programs.Little(10, new(b.X, b.Y, w.X, w.Y), default), -1, In(0)); }
                case "Sepia": { float k = e.F("Intensity"); bool straight = e.I("AlphaMode") == 2; return Each(In(0), new(.3f, .3f, .3f, 0), new(.52f, .52f, .52f, 0), new(.12f, .12f, .12f, 0), straight ? new(0, 0, 0, 1) : new(.12f + .08f * k, .05f * k, -.1f - .05f * k, 1), straight ? new(.12f + .08f * k, .05f * k, -.1f - .05f * k, 0) : default); }
                case "Tint": { var c = e.F4("Color"); return Each(In(0), new(c.X * c.W, 0, 0, 0), new(0, c.Y * c.W, 0, 0), new(0, 0, c.Z * c.W, 0), new(0, 0, 0, c.W), default, false, e.B("ClampOutput")); }
                case "WhiteLevelAdjustment": { float k = e.F("InputWhiteLevel") / MathF.Max(e.F("OutputWhiteLevel"), 1e-6f); return Each(In(0), new(k, 0, 0, 0), new(0, k, 0, 0), new(0, 0, k, 0), new(0, 0, 0, 1)); }
                case "HdrToneMap": return Run.Of(new Programs.Dimmed(e.F("InputMaxLuminance"), e.F("OutputMaxLuminance")), -1, In(0));
                case "TemperatureTint": { var (r, b) = Warm(e.F("Temperature"), e.F("Tint")); return Each(In(0), new(r, 0, 0, 0), new(0, 1, 0, 0), new(0, 0, b, 0), new(0, 0, 0, 1)); }
                case "ChromaKey":
                {
                    var c = e.F3("Color"); float4 k = new(c.X, c.Y, c.Z, e.F("Tolerance")); int other = e.I("InvertAlpha");
                    return e.B("Feather") ? Then(Edged(In(0), ExtendMode.Clamp, ExtendMode.Clamp), n => Then(Run.Of(new Programs.Keyed(k, other), 1, n).ByNumber(), v => new Like(v, In(0)))) : Run.Of(new Programs.Little(9, k, new(other, 0, 0, 0)), -1, In(0));
                }
                case "Vignette": { float size = e.F("TransitionSize"), strong = e.F("Strength"); var c = e.F4("Color"); return Run.Late(all => new Programs.Shaded(c, size, strong, all[0].Numbers), -1, In(0)); }
                case "HighlightsShadows":
                {
                    float most = e.F("Highlights"), least = e.F("Shadows");
                    var tones = Tones(most, least, e.I("InputGamma")); float clear = e.F("Clarity"); clear *= clear > 0 ? .75f : .42f;
                    return Then(Then(Edged(In(0), ExtendMode.Clamp, ExtendMode.Clamp), n => Soft(n, e.F("MaskBlurRadius"))), mask => Run.Of(new Programs.Toned(clear, tones.Length), -1, new[] { Table(tones) }, In(0), mask).With(all => all[0]));
                }
                case "LookupTable3D":
                {
                    if (e.Object("Lut") is not CubeTable t) return new Cut(In(0), Area.All);
                    return Run.Of(new Programs.Cube(new(t.X, t.Y, t.Z), e.I("AlphaMode") == 2 ? 0 : 1), -1, new[] { (t.Of.Hold(), 0, 3, 3, 3) }, In(0));
                }
                case "ColorManagement": return Managed(In(0), e.Object("SourceColorContext") as IDeviceColorContext, e.Object("DestinationColorContext") as IDeviceColorContext, e.I("AlphaMode") == 2);
                case "YCbCr":
                {
                    // (the colours have often half as many pixels as the brightness)
                    int less = e.I("ChromaSubsampling");
                    var wide = new Fitted(In(1), In(0), less is 1 or 2 ? 2 : less == 0 ? 0 : 1, less is 1 or 4 ? 2 : less == 0 ? 0 : 1);
                    var both = Then(wide, n => Run.Of(new Programs.Photo(), -1, In(0), n).With(all => all[0]));
                    var m = e.Get<Matrix3x2Float>("TransformMatrix");
                    return m.IsIdentity ? both : Then(both, n => Moved(n, Flat(m), 0, (InterpolationMode)e.I("InterpolationMode"), true));
                }

                // ---- with the pixels around
                case "DirectionalBlur":
                {
                    float much = e.F("StandardDeviation"), a = e.F("Angle") * MathF.PI / 180; int far = (int)MathF.Ceiling(3 * much);
                    if (much <= 0) return new Cut(In(0), Area.All);
                    float x = MathF.Cos(a), y = -MathF.Sin(a); int wx = (int)MathF.Ceiling(MathF.Abs(x) * far - 1e-3f), wy = (int)MathF.Ceiling(MathF.Abs(y) * far - 1e-3f);
                    return Within(In(0), e.I("BorderMode") == 1, n => Run.Of(new Programs.SoftAlong(new(x, y), far, 1 / (2 * much * much)), -1, n).With(all => all[0].Grow(wx, wy), (_, want, _) => want.Grow(wx + 1, wy + 1)).ByNumber());
                }
                case "ConvolveMatrix":
                {
                    int w = e.I("KernelSizeX"), h = e.I("KernelSizeY"); var table = e.Row("KernelMatrix"); var unit = e.F2("KernelUnitLength"); var off = e.F2("KernelOffset");
                    if (w < 1 || h < 1 || table.Length != w * h) throw new ArgumentException($"{w} x {h} numbers are needed, not {table.Length}");
                    float by = e.F("Divisor"); float2 first = new((w - 1) / 2f * unit.X + off.X, (h - 1) / 2f * unit.Y + off.Y);
                    if (unit.X != 1 || unit.Y != 1)
                    {
                        // (larger pixels: the picture is made smaller, and larger again afterwards)
                        if (!(unit.X > 0 && unit.Y > 0)) throw new ArgumentException("KernelUnitLength has to be more than 0");
                        var small = Moved(In(0), Flat(new Matrix3x2Float(1 / unit.X, 0, 0, 1 / unit.Y, 0, 0)), 0, (InterpolationMode)e.I("ScaleMode"), false);
                        return Then(Then(small, n => One(n, new(1, 1), new((w - 1) / 2f + off.X, (h - 1) / 2f + off.Y))), n => Moved(n, Flat(new Matrix3x2Float(unit.X, 0, 0, unit.Y, 0, 0)), 0, (InterpolationMode)e.I("ScaleMode"), false));
                    }
                    return One(In(0), unit, first);
                    (long, long) Ends(float from, float size) => ((long)MathF.Floor(from - size), (long)MathF.Ceiling(from));
                    Node One(Node of, float2 unit, float2 first)
                    {
                    var (l, r) = Ends(first.X, (w - 1) * unit.X); var (t, b) = Ends(first.Y, (h - 1) * unit.Y);
                    return Within(of, e.I("BorderMode") == 1, n => Run.Of(new Programs.Convolved(new(w, h), unit, first, by == 0 ? 1 : by, e.F("Bias"), e.I("PreserveAlpha"), e.I("ClampOutput")), -1, new[] { Table(table) }, n).With(all => all[0].Empty ? Area.None : new(all[0].L - r, all[0].T - b, all[0].R - l, all[0].B - t), (_, want, _) => new Area(want.L + Math.Min(l, 0), want.T + Math.Min(t, 0), want.R + Math.Max(r, 0), want.B + Math.Max(b, 0)).Grow(1, 1)).ByNumber());
                    }
                }
                case "Sharpen": return Then(Edged(In(0), ExtendMode.Clamp, ExtendMode.Clamp), n => Then(Soft(n, .6625f), soft => Run.Of(new Programs.Sharper(e.F("Sharpness"), e.F("Threshold")), -1, In(0), soft).With(all => all[0])));
                case "EdgeDetection":
                {
                    float much = e.F("BlurRadius");
                    return Then(Edged(In(0), ExtendMode.Clamp, ExtendMode.Clamp), n => Then(much > 0 ? Soft(n, much) : new Cut(n, Area.All), soft => Run.Of(new Programs.Steep(e.I("Mode") == 0 ? 2 : 1, e.F("Strength"), e.I("OverlayEdges"), 0), 1, soft, In(0)).With(all => all[1]).ByNumber()));
                }
                case "Emboss": return Lit(In(0), 0, 0, 1, Direction(e.F("Direction"), 50), default, 0, 180, e.F("Height"), 1, 1, new(1, 1, 1), new(1, 1), true);
                case "DistantDiffuse": case "DistantSpecular": case "PointDiffuse": case "PointSpecular": case "SpotDiffuse": case "SpotSpecular":
                {
                    string name = e.It.Name; bool shine = name.EndsWith("Specular"); int kind = name[0] == 'D' ? 0 : name[0] == 'P' ? 1 : 2;
                    return Lit(In(0), kind, shine ? 1 : 0, 0, kind == 0 ? Direction(e.F("Azimuth"), e.F("Elevation")) : e.F3("LightPosition"), kind == 2 ? e.F3("PointsAt") : default, kind == 2 ? e.F("Focus") : 1, kind == 2 ? e.F("LimitingConeAngle") : 180, e.F("SurfaceScale"), e.F(shine ? "SpecularConstant" : "DiffuseConstant"), shine ? e.F("SpecularExponent") : 1, e.F3("Color"), e.F2("KernelUnitLength"), false);
                }
                case "DisplacementMap": { float much = e.F("Scale"); int far = (int)MathF.Ceiling(MathF.Abs(much) / 2); return Run.Of(new Programs.Displaced(much, e.I("XChannelSelect"), e.I("YChannelSelect")), -1, In(0), In(1)).With(all => all[0].Grow(far, far), (i, want, _) => i == 0 ? want.Grow(far + 1, far + 1) : want).ByNumber(); }
                case "Turbulence":
                {
                    var from = e.F2("Offset"); var size = e.F2("Size"); var often = e.F2("BaseFrequency"); bool whole = e.B("Stitchable");
                    if (whole) { float Fit(float f, float s) { if (f <= 0 || s <= 0) return f; float a = MathF.Floor(s * f) / s, b = MathF.Ceiling(s * f) / s; return a > 0 && f / a < b / f ? a : b; } often = new(Fit(often.X, size.X), Fit(often.Y, size.Y)); }
                    var run = Run.Of(new Programs.Clouds(often, e.I("NumOctaves"), e.I("Noise") == 0 ? 1 : 0, whole ? 1 : 0, size), -1, new[] { Table(Noise((int)e.Get<uint>("Seed"))) });
                    return run.With(_ => Area.Around(new EdgesF { Left = from.X, Top = from.Y, Right = from.X + size.X, Bottom = from.Y + size.Y }));
                }

                // ---- places
                case "Tile":
                {
                    var r = Nearest(e.F4("Rect"));
                    if (r.Empty) return new Cut(In(0), Area.None);
                    return Run.Of(new Programs.Edge(1, 1, r.Numbers), -1, In(0)).With(_ => Area.All, (_, want, _) => { var ((l, r2), (t, b)) = (Side(want.L, want.R, r.L, r.R, ExtendMode.Wrap), Side(want.T, want.B, r.T, r.B, ExtendMode.Wrap)); return new(l, t, r2, b); }).ByNumber();
                }
                case "Straighten":
                {
                    float a = e.F("Angle") * MathF.PI / 180; bool keep = e.B("MaintainSize"); var way = (InterpolationMode)e.I("ScaleMode");
                    return new Later(In(0), all =>
                    {
                        var b = all[0]; float w = b.W, h = b.H, x = b.L + w / 2, y = b.T + h / 2, k = keep && w > 0 && h > 0 ? MathF.Cos(a) + MathF.Max(w / h, h / w) * MathF.Abs(MathF.Sin(a)) : 1;
                        var made = Turned(In(0), Matrix4x4.CreateTranslation(-x, -y, 0) * Matrix4x4.CreateScale(k, k, 1) * Matrix4x4.CreateRotationZ(a) * Matrix4x4.CreateTranslation(x, y, 0), way, b.Edges, 1, keep ? 3 : 0, out _);
                        return keep ? made.With(_ => b) : made;
                    });
                }
                case "BitmapSource":
                {
                    if (e.Object("WicBitmapSource") is not PaintDotNet.Imaging.IBitmapSource from) return new Cut(null, Area.None);
                    using var on = Gpu.It.Create();
                    var made = (Node)on.CreateBitmap(from);
                    // (multiplied by its alpha or not, whatever it was)
                    bool times = from.PixelFormat.GetName().StartsWith('P'), want = e.I("AlphaMode") != 2;
                    if (times != want) made = Then(made, n => Run.Of(new Programs.Little(want ? 0 : 1, default, default), -1, n));
                    int turn = e.I("Orientation"); float w = from.Size.Width, h = from.Size.Height; var by = e.Get<Vector2>("Scale");
                    var m = turn switch
                    {
                        2 => new Matrix3x2Float(-1, 0, 0, 1, w, 0), 3 => new Matrix3x2Float(-1, 0, 0, -1, w, h), 4 => new Matrix3x2Float(1, 0, 0, -1, 0, h), 5 => new Matrix3x2Float(0, -1, -1, 0, h, w),
                        6 => new Matrix3x2Float(0, 1, -1, 0, h, 0), 7 => new Matrix3x2Float(0, 1, 1, 0, 0, 0), 8 => new Matrix3x2Float(0, -1, 1, 0, 0, w), _ => Matrix3x2Float.Identity,
                    } * new Matrix3x2Float(by.X, 0, 0, by.Y, 0, 0);
                    if (m.IsIdentity) return made;
                    int how = e.I("InterpolationMode");
                    return Then(made, n => Moved(n, Flat(m), 0, how switch { 0 => InterpolationMode.NearestNeighbor, 1 => InterpolationMode.Linear, 2 => InterpolationMode.Cubic, _ => InterpolationMode.HighQualityCubic }, true));
                }
                case "Histogram": return new Counted(e, In(0), e.I("NumBins"), e.I("ChannelSelect"));
            }
            throw Lack.Of("the effect " + e.It.Name);
        }
        static float3 Direction(float azimuth, float elevation) { float a = azimuth * MathF.PI / 180, b = elevation * MathF.PI / 180; return new(MathF.Cos(a) * MathF.Cos(b), MathF.Sin(a) * MathF.Cos(b), MathF.Sin(b)); }
        static Node Lit(Node of, int kind, int shine, int grey, float3 from, float3 to, float focus, float cone, float high, float strong, float sharp, float3 color, float2 unit, bool keep)
        {
            int x = (int)MathF.Ceiling(unit.X) + 1, y = (int)MathF.Ceiling(unit.Y) + 1;
            var lit = Run.Late(all => new Programs.Light(kind, shine, grey, from, to, focus, MathF.Cos(MathF.Min(cone, 180) * MathF.PI / 180), MathF.Cos(MathF.Min(cone + 1, 180) * MathF.PI / 180), high, strong, sharp, color, unit, all[0].Numbers), -1, of).With(all => all[0], (_, want, _) => want.Grow(x, y)).ByNumber();
            return keep ? Then(lit, n => Run.Of(new Programs.Masked2(3), -1, n, of)) : lit;
        }

        // The table of the noise, as SVG's specification makes it: numbers from a seed, each once in a random order, and four times two slopes for each.
        static float[][] Noise(int seed)
        {
            static long Next(long s) { s = 16807 * (s % 127773) - 2836 * (s / 127773); return s <= 0 ? s + 2147483647 : s; }
            long s = seed <= 0 ? -(long)(seed % 2147483646) + 1 : seed > 2147483646 ? 2147483646 : seed;
            var order = new int[514]; var slopes = new float[4, 514, 2];
            for (int k = 0; k < 4; k++) for (int i = 0; i < 256; i++)
            {
                order[i] = i;
                for (int j = 0; j < 2; j++) slopes[k, i, j] = ((s = Next(s)) % 512 - 256) / 256f;
                float l = MathF.Sqrt(slopes[k, i, 0] * slopes[k, i, 0] + slopes[k, i, 1] * slopes[k, i, 1]);
                slopes[k, i, 0] /= l; slopes[k, i, 1] /= l;
            }
            for (int i = 255; i > 0; i--) { int j = (int)((s = Next(s)) % 256); (order[i], order[j]) = (order[j], order[i]); }
            for (int i = 0; i < 258; i++) { order[256 + i] = order[i]; for (int k = 0; k < 4; k++) for (int j = 0; j < 2; j++) slopes[k, 256 + i, j] = slopes[k, i, j]; }
            var all = new float[9][];
            all[0] = order.Select(v => (float)v).ToArray();
            for (int k = 0; k < 4; k++) for (int j = 0; j < 2; j++) all[1 + 2 * k + j] = Enumerable.Range(0, 514).Select(i => slopes[k, i, j]).ToArray();
            return all;
        }

        // How much red and blue there is more or less, by temperature (down) and tint (across), each from -1 to 1 in steps of a quarter: as Windows' own effect does it.
        static readonly float[] _reds = { .68426f, .63652f, .59092f, .54732f, .50559f, .46561f, .42727f, .39048f, .35514f, .79155f, .73961f, .69001f, .64259f, .59721f, .55374f, .51207f, .47207f, .43366f, .9196f, .86301f, .80897f, .75732f, .70789f, .66055f, .61518f, .57164f, .52983f, 1.07263f, 1.01084f, .95186f, .89549f, .84157f, .78994f, .74045f, .69298f, .6474f, 1.25208f, 1.18466f, 1.12031f, 1.05882f, 1f, .94369f, .88972f, .83796f, .78828f, 1.33564f, 1.26975f, 1.20687f, 1.14679f, 1.08933f, 1.03433f, .98163f, .93109f, .88258f, 1.43015f, 1.36554f, 1.30389f, 1.245f, 1.18869f, 1.13479f, 1.08314f, 1.03362f, .98609f, 1.53407f, 1.47054f, 1.40993f, 1.35203f, 1.29666f, 1.24367f, 1.1929f, 1.14422f, 1.09749f, 1.64747f, 1.58479f, 1.52499f, 1.46786f, 1.41323f, 1.36094f, 1.31084f, 1.2628f, 1.21669f }, _blues = { 3.52101f, 3.39922f, 3.28289f, 3.17165f, 3.06518f, 2.96318f, 2.86537f, 2.7715f, 2.68133f, 2.67517f, 2.5754f, 2.48011f, 2.38902f, 2.30184f, 2.21833f, 2.13826f, 2.06143f, 1.98764f, 2.04701f, 1.96413f, 1.88499f, 1.80934f, 1.73696f, 1.66763f, 1.60118f, 1.53742f, 1.47619f, 1.57698f, 1.5073f, 1.44078f, 1.37721f, 1.31639f, 1.25815f, 1.20234f, 1.14879f, 1.09739f, 1.22085f, 1.16179f, 1.1054f, 1.05153f, 1f, .95066f, .90338f, .85804f, .8145f, 1.09393f, 1.03429f, .97737f, .923f, .871f, .82122f, .77352f, .72778f, .68387f, .98288f, .92241f, .86472f, .8096f, .7569f, .70645f, .65812f, .61177f, .56729f, .88447f, .82308f, .76451f, .70856f, .65506f, .60385f, .55479f, .50774f, .4626f, .79692f, .73457f, .67506f, .61822f, .56387f, .51184f, .46199f, .4142f, .36832f };
        static (float, float) Warm(float temperature, float tint)
        {
            float y = Math.Clamp(temperature, -1, 1) * 4 + 4, x = Math.Clamp(tint, -1, 1) * 4 + 4; int i = Math.Min((int)y, 7), j = Math.Min((int)x, 7); y -= i; x -= j;
            float Of(float[] t) => MathF.Exp((1 - y) * ((1 - x) * MathF.Log(t[9 * i + j]) + x * MathF.Log(t[9 * i + j + 1])) + y * ((1 - x) * MathF.Log(t[9 * i + j + 9]) + x * MathF.Log(t[9 * i + j + 10])));
            return (Of(_reds), Of(_blues));
        }
        // How many times as light a grey of 0.02, 0.05, 0.1, 0.2 … 1 gets by the effect "HighlightsShadows" of Windows, each for -1, -0.5, 0.5 and 1:
        // the lights and the shadows of a picture in light, then both of one as screens have it.
        static readonly float[][][] _tones = new[]
        {
            ".9997 .9978 .9914 .9661 .9253 .8708 .8056 .7347 .6681 .6267 .6665 1 | .9997 .9984 .9938 .9762 .9495 .9163 .8806 .8479 .8264 .8286 .8748 1 | 1.001 1.006 1.021 1.06 1.099 1.131 1.15 1.154 1.142 1.113 1.066 1 | 1.005 1.02 1.054 1.12 1.172 1.206 1.221 1.216 1.192 1.148 1.084 1",
            ".1271 .1821 .2697 .43 .5703 .6906 .791 .8715 .9322 .9732 .995 1 | .3309 .3772 .4505 .5826 .6956 .7896 .8651 .9226 .9628 .9872 .9981 1 | 1.835 1.741 1.604 1.392 1.244 1.143 1.078 1.038 1.015 1.004 1 1 | 3.346 2.989 2.515 1.881 1.504 1.277 1.142 1.065 1.025 1.007 1.001 1",
            ".9472 .8828 .7911 .6436 .5311 .4473 .3898 .3593 .3619 .4156 .5723 1 | .9625 .9187 .8587 .7687 .7073 .6692 .653 .659 .6897 .7503 .8493 1 | 1.107 1.191 1.275 1.353 1.372 1.358 1.322 1.272 1.212 1.145 1.074 1 | 1.235 1.363 1.47 1.547 1.545 1.504 1.441 1.364 1.278 1.187 1.094 1",
            ".1206 .2286 .3673 .5686 .7102 .8125 .8859 .937 .9705 .9899 .9984 1 | .2616 .3856 .5248 .7035 .816 .8902 .9387 .9694 .9872 .9962 .9995 1 | 2.265 1.787 1.459 1.204 1.1 1.05 1.024 1.01 1.004 1.001 1 1 | 4.817 2.992 2.009 1.391 1.18 1.085 1.04 1.017 1.006 1.002 1 1",
        }.Select(l => l.Split('|').Select(r => r.Split(' ', StringSplitOptions.RemoveEmptyEntries).Select(v => float.Parse(v, System.Globalization.CultureInfo.InvariantCulture)).ToArray()).ToArray()).ToArray();
        static readonly float[] _greys = { .02f, .05f, .1f, .2f, .3f, .4f, .5f, .6f, .7f, .8f, .9f, 1 };
        static float[] Tones(float lights, float shadows, int kind)
        {
            const int Count = 101;
            static float One(float[][] all, float much, float v)
            {
                float Row(float[] r) { int i = 0; while (i < 10 && v > _greys[i + 1]) i++; float t = Math.Clamp((v - _greys[i]) / (_greys[i + 1] - _greys[i]), 0, 1); return MathF.Log(r[i] + (r[i + 1] - r[i]) * t); }
                // (a parabola through 0 and the two that are known on this side)
                float m = Math.Clamp(much, -1, 1), x = MathF.Abs(m), half = Row(all[m < 0 ? 1 : 2]), full = Row(all[m < 0 ? 0 : 3]);
                return MathF.Exp(x * (4 * half - full) + x * x * (2 * full - 4 * half));
            }
            return Enumerable.Range(0, Count).Select(i => One(_tones[2 * kind], lights, i / (Count - 1f)) * One(_tones[2 * kind + 1], shadows, i / (Count - 1f))).ToArray();
        }

        // Colours of one space in another.
        static Space Meant(IDeviceColorContext c) => c == null ? Space.Plain : c.ColorSpace switch { DeviceColorSpace.ScRgb => Space.Of(KnownColorSpace.ScRgb), DeviceColorSpace.Custom => Space.Of(c.GetProfileBytes().Span), _ => Space.Plain };
        static Node Managed(Node of, IDeviceColorContext from, IDeviceColorContext to, bool straight)
        {
            Space a = Meant(from), b = Meant(to);
            if (a.Like(b)) return new Cut(of, Area.All);
            var m = a.To(b).Select(v => (float)v).ToArray();
            float3 r = new(m[0], m[1], m[2]), g = new(m[3], m[4], m[5]), u = new(m[6], m[7], m[8]);
            static bool One(Space s, out float4 p, out float3 q)
            {
                (p, q) = (default, default);
                if (s.Curves[0] is not Curve.Power c || !s.Curves.All(o => ReferenceEquals(o, c) || o.Same(c, 1e-6))) return false;
                (p, q) = (new((float)c.G, (float)c.A, (float)c.B, (float)c.C), new((float)c.D, (float)c.E, (float)c.F));
                return true;
            }
            if (One(a, out var p, out var q) & One(b, out var p2, out var q2)) return Run.Of(new Programs.Managed(0, straight ? 1 : 0, p, q, p2, q2, r, g, u), -1, new[] { ((Tex)null, 0, 3, 3, 3) }, of);
            var rows = new float[6][];
            for (int k = 0; k < 3; k++) { int n = k; rows[n] = Enumerable.Range(0, 4096).Select(i => (float)a.Curves[n].Light(i / 4095.0)).ToArray(); rows[3 + n] = Enumerable.Range(0, 4096).Select(i => (float)b.Curves[n].Back(i / 4095.0 * (i / 4095.0))).ToArray(); }
            return Run.Of(new Programs.Managed(1, straight ? 1 : 0, default, default, default, default, r, g, u), -1, new[] { Table(rows) }, of);
        }
        internal static Node Then(Node of, Func<Node, Node> next) { var made = next(of); of.Let(); return made; }
        internal static Area Nearest(float4 r) { static long One(float v) => (long)Math.Clamp(Math.Floor(v + 0.5), -Area.Far, Area.Far); var a = new Area(One(r.X), One(r.Y), One(r.Z), One(r.W)); return a.Empty ? Area.None : a; }
        static bool Whole(float4 r) => MathF.Abs(r.X - MathF.Round(r.X)) < 1e-4f && MathF.Abs(r.Y - MathF.Round(r.Y)) < 1e-4f && MathF.Abs(r.Z - MathF.Round(r.Z)) < 1e-4f && MathF.Abs(r.W - MathF.Round(r.W)) < 1e-4f || float.IsInfinity(r.X) && float.IsInfinity(r.Z);
    }

    // A step that can only be chosen when it is known how large its picture is.
    sealed class Later : Step
    {
        readonly Func<Area[], Node> _how;
        Area _for = new(1, 1, 0, 0);
        Node _it;
        internal Later(Node of, Func<Area[], Node> how) : base(of) => _how = how;
        protected override void Free() { _it?.Let(); _it = null; base.Free(); }
        Step It(Area[] of)
        {
            if (_it == null || of[0] != _for) { _it?.Let(); _it = _how(of); _for = of[0]; Stamp = Mark(); }
            return (Step)_it;
        }
        internal override Area Out(Area[] of) => It(of).Out(of);
        internal override void Need(Area want, Area[] of, Area[] need) => It(of).Need(want, of, need);
        internal override Seen Make(Area want, Seen[] from) => ((Step)_it).Make(want, from);
        internal override bool Onto(Area want, Seen[] from, Tex to, long x, long y, Ink2 ink) => ((Step)_it).Onto(want, from, to, x, y, ink);
    }

    // A picture as large as another one, when it has fewer pixels. (0: as many fewer as it looks like)
    sealed class Fitted : Step
    {
        readonly int _x, _y;
        Run _it; Area _for, _as;
        internal Fitted(Node of, Node other, int x, int y) : base(of, other) { _x = x; _y = y; }
        protected override void Free() { _it?.Let(); _it = null; base.Free(); }
        internal override Area Out(Area[] of)
        {
            if (_it == null || of[0] != _for || of[1] != _as)
            {
                static int Less(long large, long small) => small > 0 && large > 1.5 * small ? 2 : 1;
                float x = _x > 0 ? _x : Less(of[1].W, of[0].W), y = _y > 0 ? _y : Less(of[1].H, of[0].H);
                _it?.Let(); (_for, _as, Stamp) = (of[0], of[1], Mark());
                _it = OwnEffects.Turned(In[0], Matrix4x4.CreateScale(x, y, 1), InterpolationMode.Linear, of[0].Edges, 1, 3, out _);
            }
            return _it.Out(of);
        }
        internal override void Need(Area want, Area[] of, Area[] need) { _it.Need(want, of[..1], need.Length > 1 ? _one : need); need[0] = _one[0]; }
        readonly Area[] _one = new Area[1];
        internal override Seen Make(Area want, Seen[] from) => _it.Make(want, from[..1]);
    }

    // A cube of colours.
    sealed class CubeTable : Resource, ILookupTable3D
    {
        internal readonly Tex Of;
        internal readonly int X, Y, Z;
        internal unsafe CubeTable(BufferPrecision precision, int x, int y, int z, byte* data, uint row, uint slice) : base(null)
        {
            (X, Y, Z) = (x, y, z);
            var f = precision switch { BufferPrecision.UInt8Normalized => DxgiFormat.R8G8B8A8_UNorm, BufferPrecision.UInt8NormalizedSrgb => DxgiFormat.R8G8B8A8_UNorm_Srgb, BufferPrecision.UInt16Normalized => DxgiFormat.R16G16B16A16_UNorm, BufferPrecision.Float16 => DxgiFormat.R16G16B16A16_Float, _ => DxgiFormat.R32G32B32A32_Float };
            Of = Card.It.Table(3, x, y, z, f, data, (int)row, (int)slice);
        }
        protected override void Free() { Of.Let(); base.Free(); }
    }

    // How often each brightness is there: counted when it is drawn, asked for afterwards.
    sealed class Counted : Step
    {
        readonly OwnEffect _for;
        readonly int _bins, _channel;
        internal Counted(OwnEffect of, Node input, int bins, int channel) : base(input) { _for = of; _bins = Math.Clamp(bins, 2, 1024); _channel = channel; }
        internal override Area Out(Area[] of) => of[0];
        internal override void Need(Area want, Area[] of, Area[] need) => need[0] = want;
        internal override unsafe Seen Make(Area want, Seen[] from)
        {
            var f = from[0]; var a = f.Area.And(want); var all = new long[_bins]; long sum = 0;
            if (!a.Empty)
            {
                var flat = Card.It.Canvas(a.W, a.H, DxgiFormat.R32G32B32A32_Float); var desk = Card.It.Desk((int)a.W, (int)a.H, DxgiFormat.R32G32B32A32_Float);
                try
                {
                    Card.It.Draw(flat, a.L, a.T, a, Card.It.Program(typeof(Shaders.Same), static () => ComputeSharp.D2D1.Interop.D2D1PixelShader.LoadBytecode<Shaders.Same>()), null, new[] { f }, new[] { 0 }, null, Ink2.Copy);
                    Card.It.Copy(desk, 0, 0, flat, 0, 0, (int)a.W, (int)a.H);
                    var m = Card.It.Open(desk);
                    for (int y = 0; y < a.H; y++) { var row = (float*)((byte*)m.Buffer + (long)y * m.Stride) + _channel; for (int x = 0; x < a.W; x++) { float v = row[4 * x]; if (_channel != 3) { float k = row[4 * x + 3 - _channel]; if (k > 0) v /= k; } all[(int)(Math.Clamp(v, 0, 1) * (_bins - 1) + .5f)]++; sum++; } }
                    Card.It.Close(desk);
                }
                finally { flat.Let(); desk.Let(); }
            }
            _for.Counted(all.Select(n => sum == 0 ? 0 : (float)n / sum).ToArray());
            return f.Part(want);
        }
    }
}
