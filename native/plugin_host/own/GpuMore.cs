// The rarer things a plugin can draw with: many small pictures at once (sprites), ink, surfaces between colours and nets of triangles.
// What they are made of is kept here. Direct2D draws them where there is one, else GpuOwnDraw.cs does with the lower half of this file.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using PaintDotNet.Dxgi;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    using static Slots;

    public enum InkNibShape { Round = 0, Square = 1 }
    public struct InkPoint : IEquatable<InkPoint>
    {
        public float X { readonly get; set; }
        public float Y { readonly get; set; }
        public float Radius { readonly get; set; }
        public InkPoint(float x, float y, float radius) { X = x; Y = y; Radius = radius; }
        public InkPoint(Point2Float point, float radius) : this(point.X, point.Y, radius) { }
        public readonly bool Equals(InkPoint o) => X == o.X && Y == o.Y && Radius == o.Radius;
        public override readonly bool Equals(object o) => o is InkPoint p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Radius);
        public static bool operator ==(InkPoint a, InkPoint b) => a.Equals(b);
        public static bool operator !=(InkPoint a, InkPoint b) => !a.Equals(b);
        internal readonly Vector3 V => new(X, Y, Radius);
    }
    public struct InkBezierSegment : IEquatable<InkBezierSegment>
    {
        public InkPoint Point1 { readonly get; set; }
        public InkPoint Point2 { readonly get; set; }
        public InkPoint Point3 { readonly get; set; }
        public InkBezierSegment(InkPoint point1, InkPoint point2, InkPoint point3) { Point1 = point1; Point2 = point2; Point3 = point3; }
        public readonly bool Equals(InkBezierSegment o) => Equals(in o);
        public readonly bool Equals(in InkBezierSegment o) => Point1 == o.Point1 && Point2 == o.Point2 && Point3 == o.Point3;
        public override readonly bool Equals(object o) => o is InkBezierSegment s && Equals(in s);
        public override readonly int GetHashCode() => HashCode.Combine(Point1, Point2, Point3);
        public static bool operator ==(in InkBezierSegment a, in InkBezierSegment b) => a.Equals(in b);
        public static bool operator !=(in InkBezierSegment a, in InkBezierSegment b) => !a.Equals(in b);
    }
    public struct InkStyleProperties : IEquatable<InkStyleProperties>
    {
        public InkNibShape NibShape { readonly get; set; }
        public Matrix3x2Float NibTransform { readonly get; set; }
        public InkStyleProperties(InkNibShape nibShape, in Matrix3x2Float nibTransform) { NibShape = nibShape; NibTransform = nibTransform; }
        public readonly bool Equals(InkStyleProperties o) => Equals(in o);
        public readonly bool Equals(in InkStyleProperties o) => NibShape == o.NibShape && NibTransform == o.NibTransform;
        public override readonly bool Equals(object o) => o is InkStyleProperties s && Equals(in s);
        public override readonly int GetHashCode() => HashCode.Combine(NibShape, NibTransform);
        public static bool operator ==(in InkStyleProperties a, in InkStyleProperties b) => a.Equals(in b);
        public static bool operator !=(in InkStyleProperties a, in InkStyleProperties b) => !a.Equals(in b);
    }
    // (laid out as Direct2D reads it)
    public struct GradientMeshPatch : IEquatable<GradientMeshPatch>
    {
        public Point2Float Point00 { readonly get; set; }
        public Point2Float Point01 { readonly get; set; }
        public Point2Float Point02 { readonly get; set; }
        public Point2Float Point03 { readonly get; set; }
        public Point2Float Point10 { readonly get; set; }
        public Point2Float Point11 { readonly get; set; }
        public Point2Float Point12 { readonly get; set; }
        public Point2Float Point13 { readonly get; set; }
        public Point2Float Point20 { readonly get; set; }
        public Point2Float Point21 { readonly get; set; }
        public Point2Float Point22 { readonly get; set; }
        public Point2Float Point23 { readonly get; set; }
        public Point2Float Point30 { readonly get; set; }
        public Point2Float Point31 { readonly get; set; }
        public Point2Float Point32 { readonly get; set; }
        public Point2Float Point33 { readonly get; set; }
        public ColorRgba128Float Color00 { readonly get; set; }
        public ColorRgba128Float Color03 { readonly get; set; }
        public ColorRgba128Float Color30 { readonly get; set; }
        public ColorRgba128Float Color33 { readonly get; set; }
        public PatchEdgeMode TopEdgeMode { readonly get; set; }
        public PatchEdgeMode LeftEdgeMode { readonly get; set; }
        public PatchEdgeMode BottomEdgeMode { readonly get; set; }
        public PatchEdgeMode RightEdgeMode { readonly get; set; }
        public GradientMeshPatch(Point2Float point00, Point2Float point01, Point2Float point02, Point2Float point03, Point2Float point10, Point2Float point11, Point2Float point12, Point2Float point13,
            Point2Float point20, Point2Float point21, Point2Float point22, Point2Float point23, Point2Float point30, Point2Float point31, Point2Float point32, Point2Float point33,
            ColorRgba128Float color00, ColorRgba128Float color03, ColorRgba128Float color30, ColorRgba128Float color33, PatchEdgeMode topEdgeMode, PatchEdgeMode leftEdgeMode, PatchEdgeMode bottomEdgeMode, PatchEdgeMode rightEdgeMode)
        {
            Point00 = point00; Point01 = point01; Point02 = point02; Point03 = point03; Point10 = point10; Point11 = point11; Point12 = point12; Point13 = point13;
            Point20 = point20; Point21 = point21; Point22 = point22; Point23 = point23; Point30 = point30; Point31 = point31; Point32 = point32; Point33 = point33;
            Color00 = color00; Color03 = color03; Color30 = color30; Color33 = color33; TopEdgeMode = topEdgeMode; LeftEdgeMode = leftEdgeMode; BottomEdgeMode = bottomEdgeMode; RightEdgeMode = rightEdgeMode;
        }
        // (from the twelve points around it, clockwise: the four inside follow from them)
        public static GradientMeshPatch FromCoonsPatch(Point2Float point0, Point2Float point1, Point2Float point2, Point2Float point3, Point2Float point4, Point2Float point5, Point2Float point6, Point2Float point7,
            Point2Float point8, Point2Float point9, Point2Float point10, Point2Float point11, ColorRgba128Float color0, ColorRgba128Float color1, ColorRgba128Float color2, ColorRgba128Float color3,
            PatchEdgeMode topEdgeMode, PatchEdgeMode leftEdgeMode, PatchEdgeMode bottomEdgeMode, PatchEdgeMode rightEdgeMode)
        {
            static Point2Float In(Point2Float near, Point2Float a, Point2Float b, Point2Float c, Point2Float d, Point2Float e, Point2Float f, Point2Float far) =>
                new((-4 * near.X + 6 * (a.X + b.X) - 2 * (c.X + d.X) + 3 * (e.X + f.X) - far.X) / 9, (-4 * near.Y + 6 * (a.Y + b.Y) - 2 * (c.Y + d.Y) + 3 * (e.Y + f.Y) - far.Y) / 9);
            var (p00, p01, p02, p03, p13, p23, p33, p32, p31, p30, p20, p10) = (point0, point1, point2, point3, point4, point5, point6, point7, point8, point9, point10, point11);
            return new(p00, p01, p02, p03, p10, In(p00, p01, p10, p03, p30, p31, p13, p33), In(p03, p02, p13, p00, p33, p32, p10, p30), p13,
                p20, In(p30, p31, p20, p33, p00, p01, p23, p03), In(p33, p32, p23, p30, p03, p02, p20, p00), p23, p30, p31, p32, p33, color0, color1, color3, color2, topEdgeMode, leftEdgeMode, bottomEdgeMode, rightEdgeMode);
        }
        static unsafe ReadOnlySpan<byte> Bytes(in GradientMeshPatch p) { fixed (GradientMeshPatch* a = &p) return new(a, sizeof(GradientMeshPatch)); }
        public readonly bool Equals(GradientMeshPatch o) => Equals(in o);
        public readonly bool Equals(in GradientMeshPatch o) => Bytes(in this).SequenceEqual(Bytes(in o));
        public override readonly bool Equals(object o) => o is GradientMeshPatch p && Equals(in p);
        public override readonly int GetHashCode() { var h = new HashCode(); h.AddBytes(Bytes(in this)); return h.ToHashCode(); }
        public static bool operator ==(in GradientMeshPatch a, in GradientMeshPatch b) => a.Equals(in b);
        public static bool operator !=(in GradientMeshPatch a, in GradientMeshPatch b) => !a.Equals(in b);
    }

    public unsafe interface ISpriteBatch : IDirect2DResource
    {
        int SpriteCount { get; }
        void Clear();
        void AddSprites(int spriteCount, ReadOnlySpan<RectFloat> destinationRectangles, ReadOnlySpan<RectInt32> sourceRectangles, ReadOnlySpan<ColorRgba128Float> colors, ReadOnlySpan<Matrix3x2Float> transforms);
        void GetSprites(int startIndex, Span<RectFloat> destinationRectangles, Span<RectInt32> sourceRectangles, Span<ColorRgba128Float> colors, Span<Matrix3x2Float> transforms);
        void SetSprites(int startIndex, int spriteCount, ReadOnlySpan<RectFloat> destinationRectangles, ReadOnlySpan<RectInt32> sourceRectangles, ReadOnlySpan<ColorRgba128Float> colors, ReadOnlySpan<Matrix3x2Float> transforms);
    }
    public interface IDeviceInkStyle : IDirect2DResource
    {
        InkNibShape NibShape { get; set; }
        Matrix3x2Float NibTransform { get; set; }
    }
    public interface IDeviceInk : IDirect2DResource
    {
        InkPoint StartPoint { get; set; }
        int SegmentCount { get; }
        void AddSegments(ReadOnlySpan<InkBezierSegment> segments);
        void RemoveSegmentsAtEnd(int segmentsCount);
        void SetSegments(int startSegment, ReadOnlySpan<InkBezierSegment> segments);
        void SetSegmentAtEnd(in InkBezierSegment segment);
        void GetSegments(int startSegment, Span<InkBezierSegment> segments);
        void StreamAsGeometry(ISimplifiedGeometrySink geometrySink, IDeviceInkStyle inkStyle, in Matrix3x2Float? worldTransform = null, float? flatteningTolerance = null);
        RectFloat GetBounds(IDeviceInkStyle inkStyle, in Matrix3x2Float? worldTransform = null);
    }
    public interface IGradientMesh : IDirect2DResource { IReadOnlyList<GradientMeshPatch> Patches { get; } }
    public interface ITessellationSink : ComponentModel.IObjectRef
    {
        void AddTriangles(ReadOnlySpan<Triangle> triangles);
        void Close();
    }
    public interface IDeviceMesh : IDirect2DResource { ITessellationSink Open(); }
    public partial interface IDeviceContext
    {
        ISpriteBatch CreateSpriteBatch() => new Sprites();
        IDeviceInk CreateInk(InkPoint startPoint) => new InkLine(startPoint);
        IDeviceInkStyle CreateInkStyle(in InkStyleProperties inkStyleProperties) => new InkPen(inkStyleProperties);
        IGradientMesh CreateGradientMesh(ReadOnlySpan<GradientMeshPatch> patches) => new ColorNet(patches.ToArray());
        IDeviceMesh CreateMesh() => new Net();
        void DrawSpriteBatch(ISpriteBatch spriteBatch, int startIndex, int spriteCount, IDeviceBitmap bitmap, InterpolationMode interpolationMode, SpriteOptions spriteOptions) => throw Lack.Of("IDeviceContext.DrawSpriteBatch");
        void DrawInk(IDeviceInk ink, IDeviceBrush brush, IDeviceInkStyle inkStyle) => throw Lack.Of("IDeviceContext.DrawInk");
        void DrawGradientMesh(IGradientMesh gradientMesh) => throw Lack.Of("IDeviceContext.DrawGradientMesh");
        void FillMesh(IDeviceMesh mesh, IDeviceBrush brush) => throw Lack.Of("IDeviceContext.FillMesh");
        RectFloat GetGradientMeshWorldBounds(IGradientMesh gradientMesh) => throw Lack.Of("IDeviceContext.GetGradientMeshWorldBounds");
    }
    public static class SpriteBatchExtensions
    {
        public static void AddSprite(this ISpriteBatch spriteBatch, RectFloat destinationRectangle, in RectInt32? sourceRectangle = null, in ColorRgba128Float? color = null, in Matrix3x2Float? transform = null) =>
            spriteBatch.AddSprites(1, new[] { destinationRectangle }, sourceRectangle is { } s ? new[] { s } : default, color is { } c ? new[] { c } : default, transform is { } t ? new[] { t } : default);
        public static void AddSprites(this ISpriteBatch spriteBatch, ReadOnlySpan<RectFloat> destinationRectangles, ReadOnlySpan<RectInt32> sourceRectangles = default, ReadOnlySpan<ColorRgba128Float> colors = default, ReadOnlySpan<Matrix3x2Float> transforms = default) =>
            spriteBatch.AddSprites(destinationRectangles.Length, destinationRectangles, sourceRectangles, colors, transforms);
    }
    public static class DeviceInkExtensions
    {
        public static IReadOnlyList<InkBezierSegment> GetSegments(this IDeviceInk ink) => GetSegments(ink, 0);
        public static IReadOnlyList<InkBezierSegment> GetSegments(this IDeviceInk ink, int startSegment) { var all = new InkBezierSegment[Math.Max(0, ink.SegmentCount - startSegment)]; ink.GetSegments(startSegment, all); return all; }
    }

    // ------------------------------------------------------------------------------------------------ what they are made of
    abstract unsafe class Kept : Native, IDirect2DResource { protected Kept() : base(null) { } protected override void Free() { } public IDirect2DFactory Factory => Gpu.It.Factory; }

    struct Sprite { public RectFloat To; public RectInt32? From; public ColorRgba128Float Color; public Matrix3x2Float Transform; }
    sealed class Sprites : Kept, ISpriteBatch
    {
        internal readonly List<Sprite> All = new();
        public int SpriteCount => All.Count;
        public void Clear() => All.Clear();
        public void AddSprites(int count, ReadOnlySpan<RectFloat> to, ReadOnlySpan<RectInt32> from, ReadOnlySpan<ColorRgba128Float> colors, ReadOnlySpan<Matrix3x2Float> transforms)
        {
            int first = All.Count;
            for (int i = 0; i < count; i++) All.Add(new() { Color = new(1, 1, 1, 1), Transform = Matrix3x2Float.Identity });
            SetSprites(first, count, to, from, colors, transforms);
        }
        // (one thing for all of them may be given once; what is not given stays)
        static T One<T>(ReadOnlySpan<T> all, int i) => all[all.Length == 1 ? 0 : i];
        public void SetSprites(int start, int count, ReadOnlySpan<RectFloat> to, ReadOnlySpan<RectInt32> from, ReadOnlySpan<ColorRgba128Float> colors, ReadOnlySpan<Matrix3x2Float> transforms)
        {
            for (int i = 0; i < count; i++)
            {
                var s = All[start + i];
                if (!to.IsEmpty) s.To = One(to, i);
                if (!from.IsEmpty) s.From = One(from, i);
                if (!colors.IsEmpty) s.Color = One(colors, i);
                if (!transforms.IsEmpty) s.Transform = One(transforms, i);
                All[start + i] = s;
            }
        }
        public void GetSprites(int start, Span<RectFloat> to, Span<RectInt32> from, Span<ColorRgba128Float> colors, Span<Matrix3x2Float> transforms)
        {
            for (int i = 0; i < to.Length; i++) to[i] = All[start + i].To;
            for (int i = 0; i < from.Length; i++) from[i] = All[start + i].From ?? default;
            for (int i = 0; i < colors.Length; i++) colors[i] = All[start + i].Color;
            for (int i = 0; i < transforms.Length; i++) transforms[i] = All[start + i].Transform;
        }
    }

    sealed class InkPen : Kept, IDeviceInkStyle
    {
        internal InkPen(in InkStyleProperties p) { NibShape = p.NibShape; NibTransform = p.NibTransform; }
        public InkNibShape NibShape { get; set; }
        public Matrix3x2Float NibTransform { get; set; }
        internal InkStyleProperties Props => new(NibShape, NibTransform);
    }
    sealed class InkLine : Kept, IDeviceInk
    {
        internal readonly List<InkBezierSegment> All = new();
        internal InkLine(InkPoint start) => StartPoint = start;
        public InkPoint StartPoint { get; set; }
        public int SegmentCount => All.Count;
        public void AddSegments(ReadOnlySpan<InkBezierSegment> segments) { foreach (var s in segments) All.Add(s); }
        public void RemoveSegmentsAtEnd(int count) => All.RemoveRange(All.Count - count, count);
        public void SetSegments(int start, ReadOnlySpan<InkBezierSegment> segments) { foreach (var s in segments) All[start++] = s; }
        public void SetSegmentAtEnd(in InkBezierSegment segment) => All[^1] = segment;
        public void GetSegments(int start, Span<InkBezierSegment> segments) { for (int i = 0; i < segments.Length; i++) segments[i] = All[start + i]; }
        public RectFloat GetBounds(IDeviceInkStyle style, in Matrix3x2Float? world = null) => Lines.Bounds(Covered((style as InkPen)?.Props, world ?? Matrix3x2Float.Identity, 0.05f)).Rect;
        public void StreamAsGeometry(ISimplifiedGeometrySink to, IDeviceInkStyle style, in Matrix3x2Float? world = null, float? fine = null)
        {
            to.SetFillMode(FillMode.Alternate);
            Shape.Tell(to, Lines.Joined(Covered((style as InkPen)?.Props, world ?? Matrix3x2Float.Identity, fine ?? 0.25f), true, null, false, (a, b) => a));
        }
        // What the nib covers on its way: piece by piece the shape around where it was and where it goes.
        internal List<Vector2[]> Covered(InkStyleProperties? style, in Matrix3x2Float world, float fine)
        {
            var nib = style is { } p ? p.NibTransform : Matrix3x2Float.Identity;
            float scale = MathF.Max(MathF.Sqrt(MathF.Abs(world.Determinant)), 1e-6f), near = fine / scale;
            float most = All.SelectMany(s => new[] { s.Point1.Radius, s.Point2.Radius, s.Point3.Radius }).Append(StartPoint.Radius).Max();
            float wide = most * MathF.Max(new Vector2(nib.M11, nib.M12).Length(), new Vector2(nib.M21, nib.M22).Length());
            int corners = style?.NibShape == InkNibShape.Square ? 4 : Math.Clamp((int)MathF.Ceiling(MathF.PI / MathF.Acos(1 - MathF.Min(near / MathF.Max(wide, near), 0.5f))), 12, 256);
            var around = new Vector2[corners];
            for (int i = 0; i < corners; i++)
            {
                var v = corners == 4 ? new Vector2(i is 0 or 3 ? -1 : 1, i < 2 ? -1 : 1) : new Vector2(MathF.Cos(i * MathF.Tau / corners), MathF.Sin(i * MathF.Tau / corners));
                around[i] = new(v.X * nib.M11 + v.Y * nib.M21, v.X * nib.M12 + v.Y * nib.M22);
            }
            var m = world;
            Vector2[] At(Vector3 p) => around.Select(a => new Vector2(p.X, p.Y) + a * p.Z).Select(a => new Vector2(a.X * m.M11 + a.Y * m.M21 + m.OffsetX, a.X * m.M12 + a.Y * m.M22 + m.OffsetY)).ToArray();
            var made = new List<Vector2[]>();
            var last = StartPoint.V; var was = At(last);
            if (All.Count == 0) made.Add(Lines.Around(was));
            foreach (var s in All)
            {
                var (a, b, c, d) = (last, s.Point1.V, s.Point2.V, s.Point3.V);
                float bend = MathF.Max((a - 2 * b + c).Length(), (b - 2 * c + d).Length());
                int steps = Math.Clamp((int)MathF.Ceiling(MathF.Sqrt(0.75f * bend / near)), 1, 500);
                for (int i = 1; i <= steps; i++)
                {
                    float t = (float)i / steps, u = 1 - t;
                    var now = At(u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d);
                    made.Add(Lines.Around(was.Concat(now)));
                    was = now;
                }
                last = d;
            }
            return made;
        }
    }
    static partial class Lines
    {
        // The smallest shape without dents around some points.
        internal static Vector2[] Around(IEnumerable<Vector2> all)
        {
            var p = all.Distinct().OrderBy(v => v.X).ThenBy(v => v.Y).ToArray();
            if (p.Length < 3) return p;
            static float Turn(Vector2 a, Vector2 b, Vector2 c) => (b.X - a.X) * (c.Y - a.Y) - (b.Y - a.Y) * (c.X - a.X);
            var made = new List<Vector2>(p.Length + 1);
            for (int side = 0; side < 2; side++)
            {
                int first = made.Count;
                foreach (var v in side == 0 ? p : p.Reverse())
                {
                    while (made.Count >= first + 2 && Turn(made[^2], made[^1], v) <= 0) made.RemoveAt(made.Count - 1);
                    made.Add(v);
                }
                made.RemoveAt(made.Count - 1);
            }
            return made.ToArray();
        }
    }

    sealed class Net : Kept, IDeviceMesh, ITessellationSink
    {
        internal readonly List<Triangle> All = new();
        public ITessellationSink Open() { All.Clear(); Hold(); return this; }
        public void AddTriangles(ReadOnlySpan<Triangle> triangles) { foreach (var t in triangles) All.Add(t); }
        public void Close() { }
    }

    sealed class ColorNet : Kept, IGradientMesh
    {
        internal readonly GradientMeshPatch[] All;
        internal ColorNet(GradientMeshPatch[] all) => All = all;
        public IReadOnlyList<GradientMeshPatch> Patches => All;
        internal bool Soft => All.Any(p => p.TopEdgeMode == PatchEdgeMode.Antialiased || p.LeftEdgeMode == PatchEdgeMode.Antialiased || p.BottomEdgeMode == PatchEdgeMode.Antialiased || p.RightEdgeMode == PatchEdgeMode.Antialiased);
        // A patch as small pieces with four corners each, and where in its colours the corners lie.
        internal static (Vector2[] At, int Side) Parts(in GradientMeshPatch of, in Matrix3x2Float m)
        {
            Point2Float[] all = { of.Point00, of.Point01, of.Point02, of.Point03, of.Point10, of.Point11, of.Point12, of.Point13, of.Point20, of.Point21, of.Point22, of.Point23, of.Point30, of.Point31, of.Point32, of.Point33 };
            var p = new Vector2[16];
            for (int i = 0; i < 16; i++) p[i] = new(all[i].X * m.M11 + all[i].Y * m.M21 + m.OffsetX, all[i].X * m.M12 + all[i].Y * m.M22 + m.OffsetY);
            var box = Lines.Bounds(new[] { p });
            int side = (int)Math.Clamp(MathF.Max(box.Right - box.Left, box.Bottom - box.Top) / 6, 8, 160);
            var made = new Vector2[(side + 1) * (side + 1)];
            var by = Enumerable.Range(0, side + 1).Select(i => { float t = (float)i / side, u = 1 - t; return new Vector4(u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t); }).ToArray();
            for (int i = 0; i <= side; i++)
                for (int j = 0; j <= side; j++)
                {
                    Vector2 sum = default;
                    for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++) sum += p[a * 4 + b] * (by[i][a] * by[j][b]);
                    made[i * (side + 1) + j] = sum;
                }
            return (made, side);
        }
        static Vector4 V(ColorRgba128Float c) => new(c.R * c.A, c.G * c.A, c.B * c.A, c.A);
        // Its pixels within ``area``, and how much of each is covered.
        internal unsafe (Vector4[] Colors, byte[] Much) Painted(in Matrix3x2Float world, Area area)
        {
            int w = (int)area.W, h = (int)area.H;
            var colors = new Vector4[w * h]; var there = new bool[w * h]; var shapes = new List<Vector2[]>();
            void Three(Vector2 a, Vector2 b, Vector2 c, Vector4 x, Vector4 y, Vector4 z)
            {
                float all = (b.X - a.X) * (c.Y - a.Y) - (b.Y - a.Y) * (c.X - a.X);
                if (MathF.Abs(all) < 1e-9f) return;
                int l = Math.Max(0, (int)MathF.Floor(MathF.Min(a.X, MathF.Min(b.X, c.X)) - area.L - 1)), r = Math.Min(w, (int)MathF.Ceiling(MathF.Max(a.X, MathF.Max(b.X, c.X)) - area.L + 1));
                int t = Math.Max(0, (int)MathF.Floor(MathF.Min(a.Y, MathF.Min(b.Y, c.Y)) - area.T - 1)), u = Math.Min(h, (int)MathF.Ceiling(MathF.Max(a.Y, MathF.Max(b.Y, c.Y)) - area.T + 1));
                // (pixels a little beside it get the colour, too: those at the edge of everything are covered in part only)
                float near = (MathF.Abs(b.X - a.X) + MathF.Abs(b.Y - a.Y) + MathF.Abs(c.X - a.X) + MathF.Abs(c.Y - a.Y)) * 0.75f / MathF.Abs(all);
                for (int i = t; i < u; i++)
                    for (int k = l; k < r; k++)
                    {
                        var p = new Vector2(k + area.L + 0.5f, i + area.T + 0.5f);
                        float g = ((p.X - a.X) * (c.Y - a.Y) - (p.Y - a.Y) * (c.X - a.X)) / all, e = ((b.X - a.X) * (p.Y - a.Y) - (b.Y - a.Y) * (p.X - a.X)) / all, f = 1 - g - e;
                        bool inside = g >= 0 && e >= 0 && f >= 0;
                        int n = i * w + k;
                        if (!inside && (there[n] || g < -near || e < -near || f < -near)) continue;
                        if (!inside) { g = MathF.Max(g, 0); e = MathF.Max(e, 0); f = MathF.Max(f, 0); float sum = g + e + f; g /= sum; e /= sum; f /= sum; }
                        colors[n] = x * f + y * g + z * e; there[n] = inside;
                    }
            }
            foreach (var patch in All)
            {
                var (at, side) = Parts(patch, world);
                Vector4 a = V(patch.Color00), b = V(patch.Color03), c = V(patch.Color30), d = V(patch.Color33);
                Vector4 Color(int i, int j) { float u = (float)i / side, v = (float)j / side; return Vector4.Lerp(Vector4.Lerp(a, b, v), Vector4.Lerp(c, d, v), u); }
                for (int i = 0; i < side; i++)
                    for (int j = 0; j < side; j++)
                    {
                        int n = i * (side + 1) + j; Vector2 p = at[n], q = at[n + 1], r = at[n + side + 2], s = at[n + side + 1];
                        var (x, y, z, o) = (Color(i, j), Color(i, j + 1), Color(i + 1, j + 1), Color(i + 1, j));
                        Three(p, q, r, x, y, z); Three(p, r, s, x, z, o);
                        foreach (var shape in new[] { new[] { p, q, r }, new[] { p, r, s } })
                        {
                            float turn = (shape[1].X - shape[0].X) * (shape[2].Y - shape[0].Y) - (shape[1].Y - shape[0].Y) * (shape[2].X - shape[0].X);
                            if (turn < 0) Array.Reverse(shape);
                            if (turn != 0) shapes.Add(shape);
                        }
                    }
            }
            return (colors, Lines.Cover(shapes, true, area, !Soft));
        }
    }

    // ------------------------------------------------------------------------------------------------ drawn by Direct2D
    sealed unsafe partial class WindowsContext
    {
        static void Gone(void* p) { if (p != null) ((delegate* unmanaged[Stdcall]<void*, uint>)Raw.F(p, 2))(p); }
        void* Two => Later("394ea6a3-0c34-4321-950b-6ca20f0be6c7");      // (ID2D1DeviceContext2)
        struct Rect4 { public uint L, T, R, B; }
        public void DrawSpriteBatch(ISpriteBatch batch, int start, int count, IDeviceBitmap bitmap, InterpolationMode how, SpriteOptions options)
        {
            var all = ((Sprites)batch).All.GetRange(start, count);
            if (all.Count == 0) return;
            void* three = Later("235a7496-8351-414c-bcd4-6672ab2d8e00"), made = null;      // (ID2D1DeviceContext3)
            var size = bitmap.PixelSize;
            var to = all.Select(s => new EdgesF(s.To)).ToArray();
            var from = all.Select(s => s.From is { } f ? new Rect4 { L = (uint)f.X, T = (uint)f.Y, R = (uint)(f.X + f.Width), B = (uint)(f.Y + f.Height) } : new Rect4 { R = (uint)size.Width, B = (uint)size.Height }).ToArray();
            var colors = all.Select(s => s.Color).ToArray(); var turns = all.Select(s => s.Transform).ToArray();
            // (Direct2D wants hard edges for this)
            var was = AntialiasMode; AntialiasMode = AntialiasMode.Aliased;
            try
            {
                Raw.Check(((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(three, 106))(three, &made));
                fixed (EdgesF* t = to) fixed (Rect4* f = from) fixed (ColorRgba128Float* c = colors) fixed (Matrix3x2Float* m = turns)
                    Raw.Check(((delegate* unmanaged[Stdcall]<void*, uint, EdgesF*, Rect4*, ColorRgba128Float*, Matrix3x2Float*, uint, uint, uint, uint, int>)Raw.F(made, 4))(made, (uint)all.Count, t, f, c, m, 16, 16, 16, 24));
                ((delegate* unmanaged[Stdcall]<void*, void*, uint, uint, void*, int, int, void>)Raw.F(three, 107))(three, made, 0, (uint)all.Count, Of(bitmap), how == InterpolationMode.NearestNeighbor ? 0 : 1, (int)options);
            }
            finally { AntialiasMode = was; Gone(made); Gone(three); }
        }
        public void DrawInk(IDeviceInk ink, IDeviceBrush brush, IDeviceInkStyle style)
        {
            var line = (InkLine)ink; void* two = Two, made = null, pen = null;
            try
            {
                var start = line.StartPoint; var all = line.All.ToArray();
                Raw.Check(((delegate* unmanaged[Stdcall]<void*, InkPoint*, void**, int>)Raw.F(two, D2D1DeviceContext2.CreateInk))(two, &start, &made));
                if (all.Length > 0) fixed (InkBezierSegment* s = all) Raw.Check(((delegate* unmanaged[Stdcall]<void*, InkBezierSegment*, uint, int>)Raw.F(made, 6))(made, s, (uint)all.Length));
                if (style is InkPen p) { var props = p.Props; Raw.Check(((delegate* unmanaged[Stdcall]<void*, InkStyleProperties*, void**, int>)Raw.F(two, D2D1DeviceContext2.CreateInkStyle))(two, &props, &pen)); }
                ((delegate* unmanaged[Stdcall]<void*, void*, void*, void*, void>)Raw.F(two, D2D1DeviceContext2.DrawInk))(two, made, Of(brush), pen);
            }
            finally { Gone(pen); Gone(made); Gone(two); }
        }
        void* Made(void* two, ColorNet of) { void* made; fixed (GradientMeshPatch* p = of.All) Raw.Check(((delegate* unmanaged[Stdcall]<void*, GradientMeshPatch*, uint, void**, int>)Raw.F(two, D2D1DeviceContext2.CreateGradientMesh))(two, p, (uint)of.All.Length, &made)); return made; }
        public void DrawGradientMesh(IGradientMesh mesh)
        {
            void* two = Two, made = null;
            try { made = Made(two, (ColorNet)mesh); ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(two, D2D1DeviceContext2.DrawGradientMesh))(two, made); } finally { Gone(made); Gone(two); }
        }
        public RectFloat GetGradientMeshWorldBounds(IGradientMesh mesh)
        {
            void* two = Two, made = null; EdgesF e;
            try { made = Made(two, (ColorNet)mesh); Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, EdgesF*, int>)Raw.F(two, D2D1DeviceContext2.GetGradientMeshWorldBounds))(two, made, &e)); return e.Rect; } finally { Gone(made); Gone(two); }
        }
        public void FillMesh(IDeviceMesh mesh, IDeviceBrush brush)
        {
            var all = ((Net)mesh).All.ToArray(); void* made, sink = null;
            if (all.Length == 0) return;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(P, D2D1RenderTarget.CreateMesh))(P, &made));
            var was = AntialiasMode; AntialiasMode = AntialiasMode.Aliased;
            try
            {
                Raw.Check(((delegate* unmanaged[Stdcall]<void*, void**, int>)Raw.F(made, 4))(made, &sink));
                fixed (Triangle* t = all) ((delegate* unmanaged[Stdcall]<void*, Triangle*, uint, void>)Raw.F(sink, 3))(sink, t, (uint)all.Length);
                Raw.Check(((delegate* unmanaged[Stdcall]<void*, int>)Raw.F(sink, 4))(sink));
                ((delegate* unmanaged[Stdcall]<void*, void*, void*, void>)Raw.F(P, D2D1RenderTarget.FillMesh))(P, made, Of(brush));
            }
            finally { AntialiasMode = was; Gone(sink); Gone(made); }
        }
    }

    // ------------------------------------------------------------------------------------------------ drawn by us
    sealed unsafe partial class OwnContext
    {
        public void DrawSpriteBatch(ISpriteBatch batch, int start, int count, IDeviceBitmap bitmap, InterpolationMode how, SpriteOptions options)
        {
            var all = ((Sprites)batch).All.GetRange(start, count);
            if (_tape != null) { _tape.Keep(Node.Of(bitmap)); var copy = new Sprites(); copy.All.AddRange(all); Taped(on => on.DrawSpriteBatch(copy, 0, copy.All.Count, bitmap, how, options)); return; }
            var was = _s;
            if (how != InterpolationMode.NearestNeighbor) how = InterpolationMode.Linear;
            _s.Anti = AntialiasMode.Aliased;
            foreach (var s in all)
            {
                _s.World = s.Transform * was.World;
                _tint = new(s.Color.R * s.Color.A, s.Color.G * s.Color.A, s.Color.B * s.Color.A, s.Color.A); _within = options.HasFlag(SpriteOptions.ClampToSourceRectangle);
                try { DrawBitmap(bitmap, s.To, 1, how, s.From is { } f ? new RectFloat(f.X, f.Y, f.Width, f.Height) : null); } finally { _tint = null; _within = false; }
            }
            _s = was;
        }
        public void DrawInk(IDeviceInk ink, IDeviceBrush brush, IDeviceInkStyle style) => Inked((InkLine)ink, (style as InkPen)?.Props, brush);
        void Inked(InkLine line, InkStyleProperties? pen, IDeviceBrush brush)
        {
            if (_tape != null) { var copy = new InkLine(line.StartPoint); copy.All.AddRange(line.All); var b = Kept(brush); Taped(on => on.Inked(copy, pen, b)); return; }
            Fill(line.Covered(pen, Now, Fine), true, (OwnBrush)brush);
        }
        public void FillMesh(IDeviceMesh mesh, IDeviceBrush brush)
        {
            var net = (Net)mesh;
            if (_tape != null) { var copy = new Net(); copy.All.AddRange(net.All); var b = Kept(brush); Taped(on => on.FillMesh(copy, b)); return; }
            var m = Now;
            Vector2 V(Point2Float p) => new(p.X * m.M11 + p.Y * m.M21 + m.OffsetX, p.X * m.M12 + p.Y * m.M22 + m.OffsetY);
            var all = net.All.Select(t => Lines.Around(new[] { V(t.Point1), V(t.Point2), V(t.Point3) })).Where(t => t.Length == 3).ToArray();
            if (all.Length > 0) Fill(all, true, (OwnBrush)brush, null, true);
        }
        static Area Reach(ColorNet of, Matrix3x2Float m) => of.All.Length == 0 ? Area.None : Area.Around(Lines.Bounds(of.All.Select(p => ColorNet.Parts(p, m).At)));
        public RectFloat GetGradientMeshWorldBounds(IGradientMesh mesh) => Reach((ColorNet)mesh, Now).Rect;
        public void DrawGradientMesh(IGradientMesh mesh)
        {
            var of = (ColorNet)mesh;
            if (Taped(on => on.DrawGradientMesh(of))) return;
            var a = Reach(of, Now).Grow(1, 1).And(Free_);
            if (Measured is { } m) { Measured = m.Or(a); return; }
            if (a.Empty || _board == null) return;
            var (colors, much) = of.Painted(Now, a);
            fixed (Vector4* c = colors) fixed (byte* b = much)
                Pour(new Sheet(new(Card.It.Table((int)a.W, (int)a.H, Own.R8, b, (int)a.W), a, a.L, a.T)), a, new Sheet(new(Card.It.Table((int)a.W, (int)a.H, DxgiFormat.R32G32B32A32_Float, c, (int)a.W * 16), a, a.L, a.T)));
        }
    }
}
