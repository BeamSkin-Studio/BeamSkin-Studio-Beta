// Shapes without Windows' own Direct2D (see GpuOwn.cs): lines and curves, what a pen makes of them, several shapes as one, and which part of each
// pixel a shape covers.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using PaintDotNet.Dxgi;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    // ------------------------------------------------------------------------------------------------ what shapes are made of
    struct Piece { public Vector2 A, B, C; public bool Curve; public PathSegmentOptions How; }        // (a line to C, or a curve by way of A and B)
    sealed class Figure { public Vector2 At; public List<Piece> Pieces = new(); public bool Closed, Filled = true; }

    // A figure as short straight lines.
    sealed class Flat2
    {
        public List<Vector2> P = new();
        public List<byte> How = new();        // (of the line that begins there: 1 no pen, 2 round corner before it, 4 goes on in the same curve)
        public bool Closed, Filled;
        public int Lines => Closed ? P.Count : P.Count - 1;
    }

    sealed unsafe class StrokeLook : Native, IStrokeStyle
    {
        static readonly float[][] _known = { Array.Empty<float>(), new float[] { 2, 2 }, new float[] { 0, 2 }, new float[] { 2, 2, 0, 2 }, new float[] { 2, 2, 0, 2, 0, 2 } };
        internal StrokeLook(in StrokeStyleProperties p, ReadOnlySpan<float> dashes) : base(null)
        {
            StartCap = p.StartCap; EndCap = p.EndCap; DashCap = p.DashCap; LineJoin = p.LineJoin; MiterLimit = Math.Max(1, p.MiterLimit); DashStyle = p.DashStyle; DashOffset = p.DashOffset; StrokeTransformType = p.TransformType;
            Dashes = p.DashStyle == DashStyle.Custom ? dashes.ToArray() : _known[(int)p.DashStyle];
        }
        internal static readonly StrokeLook Usual = new(new StrokeStyleProperties { MiterLimit = 10 }, default);
        protected override void Free() { }
        public IDirect2DFactory Factory => Gpu.It.Factory;
        public CapStyle StartCap { get; }
        public CapStyle EndCap { get; }
        public CapStyle DashCap { get; }
        public LineJoin LineJoin { get; }
        public float MiterLimit { get; }
        public DashStyle DashStyle { get; }
        public float DashOffset { get; }
        public IReadOnlyList<float> Dashes { get; }
        public StrokeTransformType StrokeTransformType { get; }
    }

    static partial class Lines
    {
        static Vector2 V(Point2Float p) => new(p.X, p.Y);
        const float K = 0.5522847498f;

        internal static void Curve(Flat2 to, Vector2 a, Vector2 b, Vector2 c, Vector2 d, byte how, float fine)
        {
            float bend = MathF.Max((a - 2 * b + c).Length(), (b - 2 * c + d).Length());
            int n = (int)Math.Clamp(MathF.Ceiling(MathF.Sqrt(bend * 0.75f / MathF.Max(fine, 1e-4f))), 1, 400);
            for (int i = 1; i <= n; i++)
            {
                float t = (float)i / n, s = 1 - t;
                to.How[^1] = (byte)(how | (i > 1 ? 4 : 0));
                to.P.Add(i == n ? d : s * s * s * a + 3 * s * s * t * b + 3 * s * t * t * c + t * t * t * d); to.How.Add(0);
            }
        }
        internal static List<Flat2> Flat(IEnumerable<Figure> all, in Matrix3x2Float m, float fine)
        {
            Matrix3x2 by = new(m.M11, m.M12, m.M21, m.M22, m.OffsetX, m.OffsetY);
            var made = new List<Flat2>();
            foreach (var f in all)
            {
                var l = new Flat2 { Closed = f.Closed, Filled = f.Filled };
                var at = Vector2.Transform(f.At, by);
                l.P.Add(at); l.How.Add(0);
                foreach (var p in f.Pieces)
                {
                    byte how = (byte)((p.How.HasFlag(PathSegmentOptions.ForceUnstroked) ? 1 : 0) | (p.How.HasFlag(PathSegmentOptions.ForceRoundLineJoin) ? 2 : 0));
                    var to = Vector2.Transform(p.C, by);
                    if (p.Curve) Curve(l, at, Vector2.Transform(p.A, by), Vector2.Transform(p.B, by), to, how, fine);
                    else { l.How[^1] = how; l.P.Add(to); l.How.Add(0); }
                    at = to;
                }
                if (l.Closed && l.P.Count > 1 && l.P[^1] == l.P[0]) { l.P.RemoveAt(l.P.Count - 1); l.How.RemoveAt(l.How.Count - 1); }
                made.Add(l);
            }
            return made;
        }

        internal static Figure Box(float l, float t, float r, float b) => new() { At = new(l, t), Closed = true, Pieces = { new() { C = new(r, t) }, new() { C = new(r, b) }, new() { C = new(l, b) } } };
        internal static Figure Round(RectFloat r, float x, float y)
        {
            x = MathF.Min(MathF.Abs(x), r.Width / 2); y = MathF.Min(MathF.Abs(y), r.Height / 2);
            float L = r.X, T = r.Y, R = L + r.Width, B = T + r.Height, u = x * (1 - K), v = y * (1 - K);
            var f = new Figure { At = new(L + x, T), Closed = true };
            void To(float a, float b) { if (f.Pieces.Count == 0 ? f.At != new Vector2(a, b) : f.Pieces[^1].C != new Vector2(a, b)) f.Pieces.Add(new() { C = new(a, b) }); }
            void By(float a, float b, float c, float d, float e, float g) => f.Pieces.Add(new() { Curve = true, A = new(a, b), B = new(c, d), C = new(e, g) });
            To(R - x, T); By(R - u, T, R, T + v, R, T + y); To(R, B - y); By(R, B - v, R - u, B, R - x, B); To(L + x, B); By(L + u, B, L, B - v, L, B - y); To(L, T + y); By(L, T + v, L + u, T, L + x, T);
            return f;
        }
        internal static Figure Disc(Ellipse e)
        {
            float x = e.Center.X, y = e.Center.Y, a = e.RadiusX, b = e.RadiusY, u = a * K, v = b * K;
            var f = new Figure { At = new(x + a, y), Closed = true };
            void By(float p, float q, float r, float s, float t, float w) => f.Pieces.Add(new() { Curve = true, A = new(p, q), B = new(r, s), C = new(t, w) });
            By(x + a, y + v, x + u, y + b, x, y + b); By(x - u, y + b, x - a, y + v, x - a, y); By(x - a, y - v, x - u, y - b, x, y - b); By(x + u, y - b, x + a, y - v, x + a, y);
            return f;
        }
        // A part of an ellipse between two points, as curves. (As in SVG: from both ends to the middle.)
        internal static IEnumerable<Piece> Arc(Vector2 from, ArcSegment s, PathSegmentOptions how)
        {
            var to = V(s.Point);
            float rx = MathF.Abs(s.Size.Width), ry = MathF.Abs(s.Size.Height), turn = s.RotationAngle * MathF.PI / 180;
            if (from == to) yield break;
            if (rx < 1e-6f || ry < 1e-6f) { yield return new() { C = to, How = how }; yield break; }
            float cos = MathF.Cos(turn), sin = MathF.Sin(turn);
            var h = (from - to) / 2;
            float x = cos * h.X + sin * h.Y, y = -sin * h.X + cos * h.Y, over = x * x / (rx * rx) + y * y / (ry * ry);
            if (over > 1) { rx *= MathF.Sqrt(over); ry *= MathF.Sqrt(over); }
            float part = MathF.Max(0, (rx * rx * ry * ry - rx * rx * y * y - ry * ry * x * x) / (rx * rx * y * y + ry * ry * x * x));
            bool right = s.SweepDirection == SweepDirection.Clockwise;
            float k = MathF.Sqrt(part) * (s.ArcSize == ArcSize.Large == right ? -1 : 1), cx = k * rx * y / ry, cy = -k * ry * x / rx;
            var mid = new Vector2(cos * cx - sin * cy, sin * cx + cos * cy) + (from + to) / 2;
            float a = MathF.Atan2((y - cy) / ry, (x - cx) / rx), b = MathF.Atan2((-y - cy) / ry, (-x - cx) / rx), all = b - a;
            if (right && all < 0) all += 2 * MathF.PI; else if (!right && all > 0) all -= 2 * MathF.PI;
            int n = Math.Max(1, (int)MathF.Ceiling(MathF.Abs(all) / (MathF.PI / 2) - 1e-3f));
            float one = all / n, c = 4 / 3f * MathF.Tan(one / 4);
            Vector2 On(float u, float v) => mid + new Vector2(cos * rx * u - sin * ry * v, sin * rx * u + cos * ry * v);
            for (int i = 0; i < n; i++)
            {
                float p = a + i * one, q = p + one;
                yield return new() { Curve = true, How = how, A = On(MathF.Cos(p) - c * MathF.Sin(p), MathF.Sin(p) + c * MathF.Cos(p)), B = On(MathF.Cos(q) + c * MathF.Sin(q), MathF.Sin(q) - c * MathF.Cos(q)), C = i == n - 1 ? to : On(MathF.Cos(q), MathF.Sin(q)) };
            }
        }

        // ---- the pen: what it covers, as many small shapes that all run the same way round
        // (``sharp``: how far tips may reach at most, whatever the style says)
        internal static List<Vector2[]> Widen(List<Flat2> all, float width, StrokeLook look, float fine, float sharp = float.MaxValue)
        {
            var made = new List<Vector2[]>();
            float h = width / 2, limit = MathF.Min(look.MiterLimit, sharp);
            if (!(h > 0)) return made;
            void Add(params Vector2[] p)
            {
                float area = 0;
                for (int i = 0; i < p.Length; i++) { var (a, b) = (p[i], p[(i + 1) % p.Length]); area += a.X * b.Y - b.X * a.Y; }
                if (area < 0) Array.Reverse(p);
                if (area != 0) made.Add(p);
            }
            int parts = (int)Math.Clamp(MathF.Ceiling(MathF.PI / MathF.Acos(MathF.Max(0.3f, 1 - MathF.Max(fine, 1e-3f) / 2 / MathF.Max(h, 1e-3f)))), 8, 256);
            void Ball(Vector2 at) { var p = new Vector2[parts]; for (int i = 0; i < parts; i++) { float a = 2 * MathF.PI * i / parts; p[i] = at + h * new Vector2(MathF.Cos(a), MathF.Sin(a)); } Add(p); }
            static Vector2 Left(Vector2 d) => new(-d.Y, d.X);
            void Cap(Vector2 at, Vector2 away, CapStyle cap)
            {
                var n = Left(away) * h;
                if (cap == CapStyle.Round) Ball(at);
                else if (cap == CapStyle.Square) Add(at + n, at - n, at - n + away * h, at + n + away * h);
                else if (cap == CapStyle.Triangle) Add(at + n, at - n, at + away * h);
            }
            void Corner(Vector2 at, Vector2 d0, Vector2 d1, byte how)
            {
                float cross = d0.X * d1.Y - d0.Y * d1.X, dot = Vector2.Dot(d0, d1);
                if (MathF.Abs(cross) < 1e-5f && dot > 0) return;
                if ((how & 2) != 0 || look.LineJoin == LineJoin.Round && (how & 4) == 0) { Ball(at); return; }
                float side = cross > 0 ? -1 : 1;
                Vector2 a = at + Left(d0) * h * side, b = at + Left(d1) * h * side;
                Add(at, a, b);
                if (look.LineJoin == LineJoin.Bevel && (how & 4) == 0) return;
                float half = MathF.Sqrt(MathF.Max(0, (1 + dot) / 2));        // (the cosine of half the turn: the tip lies 1 / half times as far out as the edge)
                var mid = Left(d0) + Left(d1);
                if (half < 1e-4f || mid.LengthSquared() < 1e-8f) { if (look.LineJoin == LineJoin.Miter && (how & 4) == 0) Add(a, b, b - d1 * h * limit, a + d0 * h * limit); return; }
                mid = Vector2.Normalize(mid) * side;
                float far = 1 / half;
                if (far <= limit || (how & 4) != 0) { Add(a, at + mid * h * far, b); return; }
                if (look.LineJoin != LineJoin.Miter) return;
                // (cut off where the limit is)
                float cut = limit, near = half, t = (cut - near) / (far - near);
                if (t > 0) { var tip = at + mid * h * far; Add(a, a + (tip - a) * t, b + (tip - b) * t, b); }
            }
            void Pen(List<Vector2> p, List<byte> how, bool closed, CapStyle first, CapStyle last, Vector2? along = null)
            {
                // (points that lie on each other have no direction)
                var q = new List<Vector2>(); var w = new List<byte>();
                for (int i = 0; i < p.Count; i++) if (q.Count == 0 || Vector2.DistanceSquared(q[^1], p[i]) > 1e-10f) { q.Add(p[i]); w.Add(how[i]); } else w[^1] = how[i];
                if (closed && q.Count > 1 && Vector2.DistanceSquared(q[^1], q[0]) <= 1e-10f) { q.RemoveAt(q.Count - 1); w.RemoveAt(w.Count - 1); }
                if (q.Count == 0) return;
                if (q.Count == 1) { var way = along is { } u && u.LengthSquared() > 1e-12f ? Vector2.Normalize(u) : new(1, 0); Cap(q[0], way, last); Cap(q[0], -way, first); return; }
                int n = closed && q.Count > 2 ? q.Count : q.Count - 1;
                closed &= q.Count > 2;
                var d = new Vector2[n];
                for (int i = 0; i < n; i++) d[i] = Vector2.Normalize(q[(i + 1) % q.Count] - q[i]);
                for (int i = 0; i < n; i++)
                {
                    bool off = (w[i] & 1) != 0;
                    var (a, b) = (q[i], q[(i + 1) % q.Count]); var side = Left(d[i]) * h;
                    if (!off) Add(a + side, b + side, b - side, a - side);
                    int before = i > 0 ? i - 1 : closed ? n - 1 : -1;
                    bool gap = before < 0 || (w[before] & 1) != 0;
                    if (!off && !gap) Corner(a, d[before], d[i], w[i]);
                    else if (!off) Cap(a, -d[i], first);
                    int after = i + 1 < n ? i + 1 : closed ? 0 : -1;
                    if (!off && (after < 0 || (w[after] & 1) != 0)) Cap(b, d[i], last);
                }
            }
            foreach (var l in all)
            {
                if (look.Dashes.Count == 0) { Pen(l.P, l.How, l.Closed, look.StartCap, look.EndCap); continue; }
                float sum = look.Dashes.Sum() * (look.Dashes.Count % 2 == 1 ? 2 : 1) * width;
                if (!(sum > 1e-6f)) { Pen(l.P, l.How, l.Closed, look.StartCap, look.EndCap); continue; }
                int at = 0; float left = look.DashOffset * width % sum;
                if (left < 0) left += sum;
                while (left > 0 && (at % 2 == 0 ? left > look.Dashes[at % look.Dashes.Count] * width : left >= look.Dashes[at % look.Dashes.Count] * width)) { left -= look.Dashes[at % look.Dashes.Count] * width; at++; }
                left = look.Dashes[at % look.Dashes.Count] * width - left;
                var now = new List<Vector2>(); var ways = new List<byte>(); bool start = true;
                if (at % 2 == 0) { now.Add(l.P[0]); ways.Add(l.How[0]); }
                int lines = l.Lines, guard = 0;
                for (int i = 0; i < lines; i++)
                {
                    var (a, b) = (l.P[i], l.P[(i + 1) % l.P.Count]);
                    float length = Vector2.Distance(a, b), done = 0;
                    while (length - done > left && guard++ < 1000000)
                    {
                        done += left;
                        var p = Vector2.Lerp(a, b, done / length);
                        if (at % 2 == 0) { now.Add(p); ways.Add(0); Pen(now, ways, false, start && !l.Closed ? look.StartCap : look.DashCap, look.DashCap, b - a); now.Clear(); ways.Clear(); start = false; }
                        else { now.Add(p); ways.Add(l.How[i]); start = false; }
                        at++; left = look.Dashes[at % look.Dashes.Count] * width;
                    }
                    left -= length - done;
                    if (at % 2 == 0) { now.Add(b); ways.Add(i + 1 < l.How.Count ? l.How[i + 1] : (byte)0); }
                }
                if (at % 2 == 0 && now.Count > 1) Pen(now, ways, false, start && !l.Closed ? look.StartCap : look.DashCap, l.Closed ? look.DashCap : look.EndCap);
            }
            return made;
        }

        internal static EdgesF Bounds(IEnumerable<IReadOnlyList<Vector2>> all)
        {
            var e = new EdgesF { Left = float.MaxValue, Top = float.MaxValue, Right = float.MinValue, Bottom = float.MinValue };
            foreach (var p in all) foreach (var v in p) { e.Left = MathF.Min(e.Left, v.X); e.Top = MathF.Min(e.Top, v.Y); e.Right = MathF.Max(e.Right, v.X); e.Bottom = MathF.Max(e.Bottom, v.Y); }
            return e.Left > e.Right ? default : e;
        }
        internal static int Turns(IEnumerable<IReadOnlyList<Vector2>> all, Vector2 at)
        {
            int n = 0;
            foreach (var p in all)
                for (int i = 0; i < p.Count; i++)
                {
                    var (a, b) = (p[i], p[i + 1 < p.Count ? i + 1 : 0]);
                    if (a.Y <= at.Y == b.Y <= at.Y) continue;
                    if (a.X + (at.Y - a.Y) / (b.Y - a.Y) * (b.X - a.X) > at.X) n += a.Y < b.Y ? 1 : -1;
                }
            return n;
        }

        // ---- which part of each pixel is covered
        struct Cross { public float X; public int Way; }
        internal static unsafe byte[] Cover(IReadOnlyList<IReadOnlyList<Vector2>> all, bool winding, Area a, bool hard)
        {
            int w = (int)a.W, h = (int)a.H, s = hard ? 1 : 16, rows = h * s;
            var made = new byte[w * h];
            var starts = new int[rows + 2];
            static int Row(double y, int s) => (int)Math.Ceiling(Math.Clamp(y * s - 0.5, -1e6, 1e9));
            void Each(Action<int, int, double, double, int> tell)
            {
                foreach (var p in all)
                    for (int i = 0; i < p.Count; i++)
                    {
                        var (u, v) = (p[i], p[i + 1 < p.Count ? i + 1 : 0]);
                        if (u.Y == v.Y || !float.IsFinite(u.X + u.Y + v.X + v.Y)) continue;
                        int way = 1;
                        if (u.Y > v.Y) { (u, v) = (v, u); way = -1; }
                        int from = Math.Clamp(Row(u.Y - a.T, s), 0, rows), to = Math.Clamp(Row(v.Y - a.T, s), 0, rows);
                        if (from >= to) continue;
                        double step = (double)(v.X - u.X) / ((double)v.Y - u.Y);
                        tell(from, to, u.X - a.L + ((from + 0.5) / s + a.T - u.Y) * step, step / s, way);
                    }
            }
            Each((from, to, x, step, way) => { starts[from]++; starts[to]--; });
            long sum = 0; int now = 0;
            for (int i = 0; i <= rows; i++) { now += starts[i]; starts[i] = (int)sum; sum += now; if (sum > int.MaxValue) throw new OutOfMemoryException("The shape has too many lines"); }
            var cross = new Cross[sum]; var next = new int[rows]; Array.Copy(starts, next, rows);
            Each((from, to, x, step, way) => { for (int r = from; r < to; r++, x += step) cross[next[r]++] = new() { X = (float)x, Way = way }; });
            Parallel.For(0, h, () => (new float[w + 2], new float[w + 2]), (y, _, both) =>
            {
                var (part, run) = both;
                Array.Clear(part); Array.Clear(run);
                bool any = false;
                for (int r = y * s; r < (y + 1) * s; r++)
                {
                    var c = cross.AsSpan(starts[r], (r + 1 < rows ? starts[r + 1] : (int)sum) - starts[r]);
                    if (c.Length < 2) continue;
                    if (c.Length < 24) { for (int i = 1; i < c.Length; i++) { var t = c[i]; int k = i - 1; while (k >= 0 && c[k].X > t.X) { c[k + 1] = c[k]; k--; } c[k + 1] = t; } }
                    else c.Sort(static (p, q) => p.X.CompareTo(q.X));
                    int turns = 0; float begin = 0;
                    for (int i = 0; i < c.Length; i++)
                    {
                        bool was = winding ? turns != 0 : (turns & 1) != 0;
                        turns += winding ? c[i].Way : 1;
                        bool is_ = winding ? turns != 0 : (turns & 1) != 0;
                        if (!was && is_) { begin = c[i].X; continue; }
                        if (!was || is_) continue;
                        float l = Math.Clamp(begin, 0, w), e = Math.Clamp(c[i].X, 0, w);
                        if (hard) { l = MathF.Ceiling(l - 0.5f); e = MathF.Ceiling(e - 0.5f); }
                        if (e <= l) continue;
                        any = true;
                        int lo = (int)l, hi = (int)e;
                        if (lo == hi) { part[lo] += e - l; continue; }
                        part[lo] += lo + 1 - l; part[hi] += e - hi; run[lo + 1] += 1; run[hi] -= 1;
                    }
                }
                if (any) { float full = 0, by = 255f / s; for (int x = 0; x < w; x++) { full += run[x]; made[y * w + x] = (byte)Math.Clamp((full + part[x]) * by + 0.5f, 0, 255); } }
                return both;
            }, _ => { });
            return made;
        }
        // (``strong``: pixels that are covered in part count for more, as letters need it)
        internal static unsafe Sheet Mask(IReadOnlyList<IReadOnlyList<Vector2>> all, bool winding, Area a, bool hard, float strong = 0)
        {
            var bytes = Cover(all, winding, a, hard);
            if (strong != 0)
            {
                var curve = new byte[256];
                for (int i = 0; i < 256; i++) { float v = i / 255f; curve[i] = (byte)(v * (strong + 1) / (v * strong + 1) * 255 + 0.5f); }
                for (int i = 0; i < bytes.Length; i++) bytes[i] = curve[bytes[i]];
            }
            fixed (byte* b = bytes) return new(new(Card.It.Table((int)a.W, (int)a.H, Own.R8, b, (int)a.W), a, a.L, a.T));
        }

        // ---- two shapes as one: every line is cut where others cross it, and those with the result on one side only are its outline
        internal static List<List<Vector2>> Joined(IReadOnlyList<IReadOnlyList<Vector2>> a, bool windingA, IReadOnlyList<IReadOnlyList<Vector2>> b, bool windingB, Func<bool, bool, bool> wanted)
        {
            const double Grid = 4096;
            static (long, long) Snap(double x, double y) => ((long)Math.Round(x * Grid), (long)Math.Round(y * Grid));
            var lines = new List<((long X, long Y) A, (long X, long Y) B, int Of)>();
            foreach (var (shape, of) in new[] { (a, 0), (b, 1) })
                if (shape != null)
                    foreach (var p in shape)
                        for (int i = 0; i < p.Count; i++)
                        {
                            var (u, v) = (Snap(p[i].X, p[i].Y), Snap(p[(i + 1) % p.Count].X, p[(i + 1) % p.Count].Y));
                            if (u != v) lines.Add((u, v, of));
                        }
            // where they cross
            var cuts = new List<(long X, long Y)>[lines.Count];
            var order = Enumerable.Range(0, lines.Count).OrderBy(i => Math.Min(lines[i].A.X, lines[i].B.X)).ToArray();
            var open = new List<int>();
            foreach (int i in order)
            {
                var (p, q, _) = lines[i];
                long l = Math.Min(p.X, q.X), t = Math.Min(p.Y, q.Y), d = Math.Max(p.Y, q.Y);
                open.RemoveAll(k => Math.Max(lines[k].A.X, lines[k].B.X) < l);
                foreach (int k in open)
                {
                    var (r, s, _) = lines[k];
                    if (Math.Max(r.Y, s.Y) < t || Math.Min(r.Y, s.Y) > d) continue;
                    double ux = q.X - p.X, uy = q.Y - p.Y, vx = s.X - r.X, vy = s.Y - r.Y, cross = ux * vy - uy * vx, wx = r.X - p.X, wy = r.Y - p.Y;
                    void At((long X, long Y) c) { if (c != p && c != q) (cuts[i] ??= new()).Add(c); if (c != r && c != s) (cuts[k] ??= new()).Add(c); }
                    if (cross == 0)
                    {
                        if (wx * uy - wy * ux != 0) continue;
                        bool On((long X, long Y) c, (long X, long Y) e, (long X, long Y) f) => c.X >= Math.Min(e.X, f.X) && c.X <= Math.Max(e.X, f.X) && c.Y >= Math.Min(e.Y, f.Y) && c.Y <= Math.Max(e.Y, f.Y);
                        if (On(r, p, q)) At(r); if (On(s, p, q)) At(s); if (On(p, r, s)) At(p); if (On(q, r, s)) At(q);
                        continue;
                    }
                    double m = (wx * vy - wy * vx) / cross, n = (wx * uy - wy * ux) / cross;
                    if (m < 0 || m > 1 || n < 0 || n > 1) continue;
                    At(((long)Math.Round(p.X + m * ux), (long)Math.Round(p.Y + m * uy)));
                }
                open.Add(i);
            }
            // each bit of line once, with how often (and which way) each of the two goes along it
            var bits = new Dictionary<((long X, long Y) A, (long X, long Y) B), (int A, int B, int AnyA, int AnyB)>();
            for (int i = 0; i < lines.Count; i++)
            {
                var (p, q, of) = lines[i];
                var points = new List<(long X, long Y)> { p };
                if (cuts[i] != null) points.AddRange(cuts[i].Distinct().OrderBy(c => Math.Abs((double)c.X - p.X) + Math.Abs((double)c.Y - p.Y)));
                points.Add(q);
                for (int k = 0; k + 1 < points.Count; k++)
                {
                    var (u, v) = (points[k], points[k + 1]);
                    if (u == v) continue;
                    int way = 1;
                    if (u.CompareTo(v) > 0) { (u, v) = (v, u); way = -1; }
                    bits.TryGetValue((u, v), out var n);
                    bits[(u, v)] = of == 0 ? (n.A + way, n.B, n.AnyA + 1, n.AnyB) : (n.A, n.B + way, n.AnyA, n.AnyB + 1);
                }
            }
            var every = bits.ToArray();
            // the sides of each: how often the shapes go around a place close to it
            var keep = new ((long X, long Y) A, (long X, long Y) B)?[every.Length];
            Parallel.For(0, every.Length, i =>
            {
                var ((u, v), own) = (every[i].Key, every[i].Value);
                bool flat = Math.Abs(v.Y - u.Y) < Math.Abs(v.X - u.X);
                double x = (u.X + v.X) / 2.0, y = (u.Y + v.Y) / 2.0; int a0 = 0, b0 = 0, a1 = 0, b1 = 0;
                foreach (var (key, n) in every)
                {
                    var (p, q) = key;
                    if (key == (u, v)) continue;
                    if (flat)
                    {   // (looking down)
                        if (p.X <= x == q.X <= x) continue;
                        if (p.Y + (x - p.X) / (q.X - p.X) * (q.Y - p.Y) < y) continue;
                        int way = p.X < q.X ? 1 : -1; a0 += way * n.A; b0 += way * n.B; a1 += n.AnyA; b1 += n.AnyB;
                    }
                    else
                    {   // (looking right)
                        if (p.Y <= y == q.Y <= y) continue;
                        if (p.X + (y - p.Y) / (q.Y - p.Y) * (q.X - p.X) < x) continue;
                        int way = p.Y < q.Y ? -1 : 1; a0 += way * n.A; b0 += way * n.B; a1 += n.AnyA; b1 += n.AnyB;
                    }
                }
                int along = flat ? (u.X < v.X ? 1 : -1) : (u.Y < v.Y ? -1 : 1);
                bool In(int turns, int count, bool winding) => winding ? turns != 0 : (count & 1) != 0;
                bool here = wanted(In(a0, a1, windingA), In(b0, b1, windingB)), there = wanted(In(a0 + along * own.A, a1 + own.AnyA, windingA), In(b0 + along * own.B, b1 + own.AnyB, windingB));
                // (here: below it, or right of it. What is wanted shall lie to the same side of every line.)
                if (here == there) return;
                bool forth = flat ? u.X < v.X : u.Y > v.Y;
                keep[i] = here == forth ? (u, v) : (v, u);
            });
            var from = new Dictionary<(long X, long Y), List<(long X, long Y)>>();
            foreach (var k in keep) if (k is { } e) { if (!from.TryGetValue(e.A, out var l)) from[e.A] = l = new(); l.Add(e.B); }
            var made = new List<List<Vector2>>();
            foreach (var start in from.Keys.ToArray())
                while (from[start].Count > 0)
                {
                    var loop = new List<(long X, long Y)>(); var at = start; (long X, long Y) came = (long.MinValue, 0);
                    while (from.TryGetValue(at, out var ways) && ways.Count > 0)
                    {
                        int best = 0;
                        if (ways.Count > 1 && came.X != long.MinValue)
                        {
                            double back = Math.Atan2(came.Y - at.Y, came.X - at.X), least = double.MaxValue;
                            for (int k = 0; k < ways.Count; k++) { double turn = back - Math.Atan2(ways[k].Y - at.Y, ways[k].X - at.X); if (turn <= 1e-12) turn += 2 * Math.PI; if (turn < least) { least = turn; best = k; } }
                        }
                        loop.Add(at); came = at; at = ways[best]; ways.RemoveAt(best);
                        if (at == start) break;
                    }
                    // (points in the middle of a straight line say nothing)
                    var clean = new List<(long X, long Y)>();
                    for (int i = 0; i < loop.Count; i++) { var (p, q, r) = (loop[(i + loop.Count - 1) % loop.Count], loop[i], loop[(i + 1) % loop.Count]); if (((double)q.X - p.X) * ((double)r.Y - q.Y) != ((double)q.Y - p.Y) * ((double)r.X - q.X)) clean.Add(q); }
                    if (clean.Count > 2) made.Add(clean.Select(c => new Vector2((float)(c.X / Grid), (float)(c.Y / Grid))).ToList());
                }
            return made;
        }
    }

    // ------------------------------------------------------------------------------------------------ shapes
    abstract unsafe class Shape : Native, IGeometry
    {
        protected Shape() : base(null) { }
        protected override void Free() { }
        public IDirect2DFactory Factory => Gpu.It.Factory;
        internal virtual bool Winding => false;
        internal abstract IEnumerable<Figure> Figures { get; }
        const float Usual = 0.25f;
        static float Scale(in Matrix3x2Float? m) => m is { } a ? MathF.Sqrt(MathF.Abs(a.Determinant)) : 1;
        internal List<Flat2> Flat(in Matrix3x2Float? world = null, float? fine = null) => Lines.Flat(Figures, world ?? Matrix3x2Float.Identity, fine ?? Usual);
        internal List<Vector2>[] Loops(in Matrix3x2Float? world = null, float? fine = null) => Flat(world, fine).Where(f => f.Filled).Select(f => f.P).ToArray();
        // What a pen covers. (It is as wide as it is here, not as it is after ``world``, unless the style says so.)
        internal Vector2[][] Pen(float width, IStrokeStyle style, in Matrix3x2Float? world = null, float? fine = null)
        {
            var look = style as StrokeLook ?? StrokeLook.Usual;
            // (Lines of one pixel and less have short tips, as Direct2D draws them.)
            static float Sharp(float w) => w <= 1.02f ? 3 / MathF.Max(w, 1e-3f) : float.MaxValue;
            if (look.StrokeTransformType != StrokeTransformType.Normal && world != null) { float w = look.StrokeTransformType == StrokeTransformType.Hairline ? 1 : width; return Lines.Widen(Flat(world, fine), w, look, fine ?? Usual, Sharp(w)).ToArray(); }
            float s = MathF.Max(Scale(world), 1e-6f), near = (fine ?? Usual) / s;
            var all = Lines.Widen(Flat(null, near), width, look, near, Sharp(width * s)).ToArray();
            if (world is { IsIdentity: false } m)
                foreach (var p in all)
                {
                    for (int i = 0; i < p.Length; i++) p[i] = new(p[i].X * m.M11 + p[i].Y * m.M21 + m.OffsetX, p[i].X * m.M12 + p[i].Y * m.M22 + m.OffsetY);
                    if (m.Determinant < 0) Array.Reverse(p);
                }
            return all;
        }
        static RectFloat Of(EdgesF e) => e.Rect;
        public RectFloat GetBounds(in Matrix3x2Float? world = null) => Of(Lines.Bounds(Flat(world, 0.05f).Select(f => f.P)));
        public RectFloat GetWidenedBounds(float width, IStrokeStyle style = null, in Matrix3x2Float? world = null, float? fine = null) => Of(Lines.Bounds(Pen(width, style, world, fine)));
        public bool FillContainsPoint(Point2Float at, in Matrix3x2Float? world = null, float? fine = null) { int n = Lines.Turns(Loops(world, fine), new(at.X, at.Y)); return Winding ? n != 0 : (n & 1) != 0; }
        public bool StrokeContainsPoint(Point2Float at, float width, IStrokeStyle style = null, in Matrix3x2Float? world = null, float? fine = null) => Lines.Turns(Pen(width, style, world, fine), new(at.X, at.Y)) != 0;
        static double Size(IEnumerable<IReadOnlyList<Vector2>> all) { double sum = 0; foreach (var p in all) for (int i = 0; i < p.Count; i++) { var (a, b) = (p[i], p[(i + 1) % p.Count]); sum += (double)a.X * b.Y - (double)b.X * a.Y; } return Math.Abs(sum / 2); }
        static Shape Is(IGeometry g) => g as Shape ?? throw Lack.Of(g?.GetType().Name ?? "no shape");
        List<List<Vector2>> With(IGeometry other, in Matrix3x2Float? its, float? fine, Func<bool, bool, bool> wanted) { var o = other == null ? null : Is(other); return Lines.Joined(Loops(null, fine), Winding, o?.Loops(its, fine), o?.Winding ?? false, wanted); }
        public GeometryRelation CompareWithGeometry(IGeometry other, in Matrix3x2Float? its = null, float? fine = null)
        {
            double both = Size(With(other, its, fine, (a, b) => a && b)), mine = Size(With(other, its, fine, (a, b) => a && !b)), that = Size(With(other, its, fine, (a, b) => b && !a)), none = 1e-3;
            return both <= none ? GeometryRelation.Disjoint : mine <= none ? GeometryRelation.IsContained : that <= none ? GeometryRelation.Contains : GeometryRelation.Overlap;
        }
        public float ComputeArea(in Matrix3x2Float? world = null, float? fine = null) => (float)Size(Lines.Joined(Loops(world, fine), Winding, null, false, (a, b) => a));
        public float ComputeLength(in Matrix3x2Float? world = null, float? fine = null) { double sum = 0; foreach (var f in Flat(world, fine)) for (int i = 0; i < f.Lines; i++) sum += Vector2.Distance(f.P[i], f.P[(i + 1) % f.P.Count]); return (float)sum; }
        public Point2Float ComputePointAtLength(float length, in Matrix3x2Float? world, float? fine, out Vector2Float along)
        {
            Vector2 at = default, way = new(1, 0); double left = Math.Max(0, length);
            foreach (var f in Flat(world, fine))
                for (int i = 0; i < f.Lines; i++)
                {
                    var (a, b) = (f.P[i], f.P[(i + 1) % f.P.Count]); float l = Vector2.Distance(a, b);
                    if (l <= 0) continue;
                    way = (b - a) / l; at = b;
                    if (left <= l) { at = a + way * (float)left; goto found; }
                    left -= l;
                }
            found:
            along = new(way.X, way.Y);
            return new(at.X, at.Y);
        }
        internal static void Tell(ISimplifiedGeometrySink to, IEnumerable<IReadOnlyList<Vector2>> all)
        {
            foreach (var p in all)
            {
                to.BeginFigure(new(p[0].X, p[0].Y), FigureBegin.Filled);
                to.AddLines(p.Skip(1).Select(v => new Point2Float(v.X, v.Y)).ToArray());
                to.EndFigure(FigureEnd.Closed);
            }
        }
        public void CombineWithGeometry(ISimplifiedGeometrySink to, IGeometry other, GeometryCombineMode mode, in Matrix3x2Float? its = null, float? fine = null)
        {
            Is(other);
            to.SetFillMode(FillMode.Alternate);
            Tell(to, With(other, its, fine, mode switch { GeometryCombineMode.Union => (a, b) => a || b, GeometryCombineMode.Intersect => (a, b) => a && b, GeometryCombineMode.Xor => (a, b) => a != b, _ => (a, b) => a && !b }));
        }
        public void Outline(ISimplifiedGeometrySink to, in Matrix3x2Float? world = null, float? fine = null) { to.SetFillMode(FillMode.Alternate); Tell(to, Lines.Joined(Loops(world, fine), Winding, null, false, (a, b) => a)); }
        public void Widen(ISimplifiedGeometrySink to, float width, IStrokeStyle style = null, in Matrix3x2Float? world = null, float? fine = null) { to.SetFillMode(FillMode.Winding); Tell(to, Pen(width, style, world, fine)); }
        public void Simplify(ISimplifiedGeometrySink to, GeometrySimplificationOption option = GeometrySimplificationOption.Lines, in Matrix3x2Float? world = null, float? fine = null)
        {
            to.SetFillMode(Winding ? FillMode.Winding : FillMode.Alternate);
            if (option == GeometrySimplificationOption.Lines) foreach (var f in Flat(world, fine)) Write(to, new() { At = f.P[0], Closed = f.Closed, Filled = f.Filled, Pieces = f.P.Skip(1).Select((p, i) => new Piece { C = p, How = (PathSegmentOptions)(f.How[i] & 3) }).ToList() });
            else foreach (var f in Figures) Write(to, Turned(f, world ?? Matrix3x2Float.Identity));
        }
        internal static Figure Turned(Figure f, in Matrix3x2Float m)
        {
            if (m.IsIdentity) return f;
            var by = new Matrix3x2(m.M11, m.M12, m.M21, m.M22, m.OffsetX, m.OffsetY);
            return new() { At = Vector2.Transform(f.At, by), Closed = f.Closed, Filled = f.Filled, Pieces = f.Pieces.Select(p => new Piece { A = Vector2.Transform(p.A, by), B = Vector2.Transform(p.B, by), C = Vector2.Transform(p.C, by), Curve = p.Curve, How = p.How }).ToList() };
        }
        protected static void Write(ISimplifiedGeometrySink to, Figure f)
        {
            static Point2Float P(Vector2 v) => new(v.X, v.Y);
            to.BeginFigure(P(f.At), f.Filled ? FigureBegin.Filled : FigureBegin.Hollow);
            foreach (var p in f.Pieces)
            {
                to.SetSegmentOptions(p.How);
                if (p.Curve) to.AddBeziers(new[] { new BezierSegment(P(p.A), P(p.B), P(p.C)) }); else to.AddLines(new[] { P(p.C) });
            }
            to.EndFigure(f.Closed ? FigureEnd.Closed : FigureEnd.Open);
        }
    }

    sealed class PathShape : Shape, IPathGeometry
    {
        internal List<Figure> All;
        internal bool Wound;
        internal override bool Winding => Wound;
        internal override IEnumerable<Figure> Figures => All ?? throw new Direct2D1Exception("The shape was not closed yet", unchecked((int)0x88990001));
        public int FigureCount => Figures.Count();
        public int SegmentCount => Figures.Sum(f => f.Pieces.Count);
        public IGeometrySink Open() => new PathSink(this);
        public void Stream(IGeometrySink to) { to.SetFillMode(Wound ? FillMode.Winding : FillMode.Alternate); foreach (var f in Figures) Write(to, f); }
    }
    sealed class RectShape : Shape, IRectangleGeometry { public RectFloat Rect { get; } internal RectShape(RectFloat r) => Rect = r; internal override IEnumerable<Figure> Figures => new[] { Lines.Box(Rect.X, Rect.Y, Rect.X + Rect.Width, Rect.Y + Rect.Height) }; }
    sealed class RoundShape : Shape, IRoundedRectangleGeometry { public RoundedRect RoundedRect { get; } internal RoundShape(in RoundedRect r) => RoundedRect = r; internal override IEnumerable<Figure> Figures => new[] { Lines.Round(RoundedRect.Rect, RoundedRect.RadiusX, RoundedRect.RadiusY) }; }
    sealed class DiscShape : Shape, IEllipseGeometry { public Ellipse Ellipse { get; } internal DiscShape(Ellipse e) => Ellipse = e; internal override IEnumerable<Figure> Figures => new[] { Lines.Disc(Ellipse) }; }
    sealed class LineShape : Shape { readonly Point2Float _a, _b; internal LineShape(Point2Float a, Point2Float b) { _a = a; _b = b; } internal override IEnumerable<Figure> Figures => new[] { new Figure { At = new(_a.X, _a.Y), Filled = false, Pieces = { new() { C = new(_b.X, _b.Y) } } } }; }
    sealed class GroupShape : Shape, IGeometryGroup
    {
        readonly Shape[] _all;
        internal GroupShape(FillMode mode, IEnumerable<IGeometry> all) { FillMode = mode; _all = all.Cast<Shape>().ToArray(); foreach (var s in _all) s.Hold(); }
        protected override void Free() { foreach (var s in _all) s.Let(); }
        public FillMode FillMode { get; }
        public IReadOnlyList<IGeometry> SourceGeometries => _all.Select(Refs.Of<IGeometry>).ToArray();
        internal override bool Winding => FillMode == FillMode.Winding;
        internal override IEnumerable<Figure> Figures => _all.SelectMany(s => s.Figures);
    }
    sealed class TurnedShape : Shape, ITransformedGeometry
    {
        readonly Shape _of;
        internal TurnedShape(IGeometry of, in Matrix3x2Float by) { _of = (Shape)of; _of.Hold(); Transform = by; }
        protected override void Free() => _of.Let();
        public IGeometry SourceGeometry => Refs.Of((IGeometry)_of);
        public Matrix3x2Float Transform { get; }
        internal override bool Winding => _of.Winding;
        internal override IEnumerable<Figure> Figures => _of.Figures.Select(f => Turned(f, Transform));
    }

    // Takes a shape piece by piece. (DirectWrite tells the outlines of letters to it, too: for that it looks like one of Direct2D's from outside.)
    sealed unsafe class PathSink : Native, IGeometrySink
    {
        struct Body { public void** Table; public IntPtr Me; }
        static readonly void** _table = Table();
        readonly PathShape _to;
        readonly List<Figure> _all = new();
        readonly GCHandle _me;
        Figure _now;
        Vector2 _at;
        PathSegmentOptions _how;
        internal PathSink(PathShape to) : base(NativeMemory.Alloc((nuint)sizeof(Body))) { _to = to; to.Hold(); _me = GCHandle.Alloc(this, GCHandleType.Weak); *(Body*)P = new() { Table = _table, Me = GCHandle.ToIntPtr(_me) }; }
        protected override void Free() { NativeMemory.Free(P); P = null; _me.Free(); _to.Let(); }
        static Vector2 V(Point2Float p) => new(p.X, p.Y);
        public void SetFillMode(FillMode mode) => _to.Wound = mode == FillMode.Winding;
        public void SetSegmentOptions(PathSegmentOptions options) => _how = options;
        public void BeginFigure(Point2Float at, FigureBegin how) { _now = new() { At = V(at), Filled = how == FigureBegin.Filled }; _at = V(at); }
        void Add(Piece p) { p.How = _how; _now.Pieces.Add(p); _at = p.C; }
        public void AddLine(Point2Float to) => Add(new() { C = V(to) });
        public void AddLines(ReadOnlySpan<Point2Float> all) { foreach (var p in all) AddLine(p); }
        public void AddBezier(in BezierSegment b) => Add(new() { Curve = true, A = V(b.Point1), B = V(b.Point2), C = V(b.Point3) });
        public void AddBeziers(ReadOnlySpan<BezierSegment> all) { foreach (var b in all) AddBezier(b); }
        public void AddQuadraticBezier(QuadraticBezierSegment b) { var (m, e) = (V(b.Point1), V(b.Point2)); Add(new() { Curve = true, A = _at + (m - _at) * 2 / 3, B = e + (m - e) * 2 / 3, C = e }); }
        public void AddQuadraticBeziers(ReadOnlySpan<QuadraticBezierSegment> all) { foreach (var b in all) AddQuadraticBezier(b); }
        public void AddArc(in ArcSegment arc) { foreach (var p in Lines.Arc(_at, arc, _how).ToArray()) Add(p); }
        public void EndFigure(FigureEnd how) { _now.Closed = how == FigureEnd.Closed; _all.Add(_now); _now = null; }
        public void Close() => _to.All = _all;

        static PathSink Me(void* p) => (PathSink)GCHandle.FromIntPtr(((Body*)p)->Me).Target;
        static void** Table()
        {
            var t = (void**)NativeMemory.Alloc((nuint)(10 * sizeof(void*)));
            t[0] = (delegate* unmanaged[Stdcall]<void*, Guid*, void**, int>)&Ask;
            t[1] = t[2] = (delegate* unmanaged[Stdcall]<void*, uint>)&Count;
            t[3] = (delegate* unmanaged[Stdcall]<void*, int, void>)&Mode;
            t[4] = (delegate* unmanaged[Stdcall]<void*, int, void>)&How;
            t[5] = (delegate* unmanaged[Stdcall]<void*, Point2Float, int, void>)&Begin;
            t[6] = (delegate* unmanaged[Stdcall]<void*, Point2Float*, uint, void>)&Straight;
            t[7] = (delegate* unmanaged[Stdcall]<void*, BezierSegment*, uint, void>)&Bent;
            t[8] = (delegate* unmanaged[Stdcall]<void*, int, void>)&End;
            t[9] = (delegate* unmanaged[Stdcall]<void*, int>)&Done;
            return t;
        }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Ask(void* me, Guid* id, void** to) { *to = me; return 0; }
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static uint Count(void* me) => 1;
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Mode(void* me, int mode) => Me(me).SetFillMode((FillMode)mode);
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void How(void* me, int how) => Me(me).SetSegmentOptions((PathSegmentOptions)how);
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Begin(void* me, Point2Float at, int how) => Me(me).BeginFigure(at, (FigureBegin)how);
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Straight(void* me, Point2Float* all, uint count) => Me(me).AddLines(new(all, (int)count));
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void Bent(void* me, BezierSegment* all, uint count) => Me(me).AddBeziers(new(all, (int)count));
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static void End(void* me, int how) => Me(me).EndFigure((FigureEnd)how);
        [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvStdcall) })] static int Done(void* me) { Me(me).Close(); return 0; }
    }
}
