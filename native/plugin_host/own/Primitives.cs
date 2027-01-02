// Points, sizes, rectangles, vectors and pointers to pixels.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Numerics;
using System.Runtime.CompilerServices;
using PaintDotNet.ComponentModel;

namespace PaintDotNet.Rendering
{
    public partial struct Point2Int32 : IEquatable<Point2Int32>
    {
        public int X { get; set; }
        public int Y { get; set; }
        public Point2Int32(int x, int y) { X = x; Y = y; }
        public static Point2Int32 Zero => default;
        public bool IsZero => X == 0 && Y == 0;
        public static implicit operator Point2Int32(Point p) => new(p.X, p.Y);
        public static implicit operator Point(Point2Int32 p) => new(p.X, p.Y);
        public static implicit operator PointF(Point2Int32 p) => new(p.X, p.Y);
        public static explicit operator Point2Int32(Point2Double p) => new((int)p.X, (int)p.Y);
        public static explicit operator Point2Int32(Point2Float p) => new((int)p.X, (int)p.Y);
        public static explicit operator Point2Int32(SizeInt32 s) => new(s.Width, s.Height);
        public static explicit operator Point2Int32(Vector2Int32 v) => new(v.X, v.Y);
        public static Point2Int32 Truncate(Point2Double p) => (Point2Int32)p;
        public static Point2Int32 Floor(Point2Double p) => new((int)Math.Floor(p.X), (int)Math.Floor(p.Y));
        public static Point2Int32 Ceiling(Point2Double p) => new((int)Math.Ceiling(p.X), (int)Math.Ceiling(p.Y));
        public static Point2Int32 Round(Point2Double p, MidpointRounding m) => new((int)Math.Round(p.X, m), (int)Math.Round(p.Y, m));
        public static Point2Int32 Truncate(Point2Float p) => (Point2Int32)p;
        public static Point2Int32 Floor(Point2Float p) => new((int)MathF.Floor(p.X), (int)MathF.Floor(p.Y));
        public static Point2Int32 Ceiling(Point2Float p) => new((int)MathF.Ceiling(p.X), (int)MathF.Ceiling(p.Y));
        public static Point2Int32 Round(Point2Float p, MidpointRounding m) => new((int)MathF.Round(p.X, m), (int)MathF.Round(p.Y, m));
        public static Point2Int32 operator +(Point2Int32 p, Vector2Int32 v) => new(p.X + v.X, p.Y + v.Y);
        public static Point2Int32 operator -(Point2Int32 p, Vector2Int32 v) => new(p.X - v.X, p.Y - v.Y);
        public static Vector2Int32 operator -(Point2Int32 a, Point2Int32 b) => new(a.X - b.X, a.Y - b.Y);
        public static Point2Int32 operator -(Point2Int32 p) => new(-p.X, -p.Y);
        public static Point2Int32 Offset(Point2Int32 p, Vector2Int32 v) => p + v;
        public static Point2Int32 Offset(Point2Int32 p, int dx, int dy) => new(p.X + dx, p.Y + dy);
        public static Point2Int32 Offset(Point2Int32 p, Point2Int32 o) => new(p.X + o.X, p.Y + o.Y);
        public bool Equals(Point2Int32 o) => X == o.X && Y == o.Y;
        public override bool Equals(object o) => o is Point2Int32 p && Equals(p);
        public static bool operator ==(Point2Int32 a, Point2Int32 b) => a.Equals(b);
        public static bool operator !=(Point2Int32 a, Point2Int32 b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y);
        public override string ToString() => $"{X}, {Y}";
    }

    public partial struct Point2Float : IEquatable<Point2Float>
    {
        public float X { get; set; }
        public float Y { get; set; }
        public Point2Float(float x, float y) { X = x; Y = y; }
        public static Point2Float Zero => default;
        public static implicit operator Point2Float(PointF p) => new(p.X, p.Y);
        public static implicit operator PointF(Point2Float p) => new(p.X, p.Y);
        public static implicit operator Point2Float(Point p) => new(p.X, p.Y);
        public static implicit operator Point2Float(Point2Int32 p) => new(p.X, p.Y);
        public static explicit operator Point2Float(Point2Double p) => new((float)p.X, (float)p.Y);
        public static explicit operator Point2Float(Vector2Float v) => new(v.X, v.Y);
        public static Point2Float operator +(Point2Float p, Vector2Float v) => new(p.X + v.X, p.Y + v.Y);
        public static Point2Float operator -(Point2Float p, Vector2Float v) => new(p.X - v.X, p.Y - v.Y);
        public static Vector2Float operator -(Point2Float a, Point2Float b) => new(a.X - b.X, a.Y - b.Y);
        public static Point2Float Offset(Point2Float p, float dx, float dy) => new(p.X + dx, p.Y + dy);
        public bool Equals(Point2Float o) => X == o.X && Y == o.Y;
        public override bool Equals(object o) => o is Point2Float p && Equals(p);
        public static bool operator ==(Point2Float a, Point2Float b) => a.Equals(b);
        public static bool operator !=(Point2Float a, Point2Float b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y);
        public override string ToString() => $"{X}, {Y}";
    }

    public partial struct Point2Double : IEquatable<Point2Double>
    {
        public double X { get; set; }
        public double Y { get; set; }
        public Point2Double(double x, double y) { X = x; Y = y; }
        public static Point2Double Zero => default;
        public static implicit operator Point2Double(PointF p) => new(p.X, p.Y);
        public static implicit operator Point2Double(Point p) => new(p.X, p.Y);
        public static explicit operator PointF(Point2Double p) => new((float)p.X, (float)p.Y);
        public static implicit operator Point2Double(Point2Int32 p) => new(p.X, p.Y);
        public static implicit operator Point2Double(Point2Float p) => new(p.X, p.Y);
        public static explicit operator Point2Double(Vector2Double v) => new(v.X, v.Y);
        public static Point2Double operator +(Point2Double p, Vector2Double v) => new(p.X + v.X, p.Y + v.Y);
        public static Point2Double operator -(Point2Double p, Vector2Double v) => new(p.X - v.X, p.Y - v.Y);
        public static Vector2Double operator -(Point2Double a, Point2Double b) => new(a.X - b.X, a.Y - b.Y);
        public static Point2Double Offset(Point2Double p, double dx, double dy) => new(p.X + dx, p.Y + dy);
        public bool Equals(Point2Double o) => X == o.X && Y == o.Y;
        public override bool Equals(object o) => o is Point2Double p && Equals(p);
        public static bool operator ==(Point2Double a, Point2Double b) => a.Equals(b);
        public static bool operator !=(Point2Double a, Point2Double b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y);
        public override string ToString() => $"{X}, {Y}";
    }

    public partial struct Vector2Int32 : IEquatable<Vector2Int32>
    {
        public int X { get; set; }
        public int Y { get; set; }
        public Vector2Int32(int x, int y) { X = x; Y = y; }
        public static Vector2Int32 Zero => default;
        public static explicit operator Vector2Int32(Point2Int32 p) => new(p.X, p.Y);
        public static explicit operator Vector2Int32(SizeInt32 s) => new(s.Width, s.Height);
        public static Vector2Int32 operator +(Vector2Int32 a, Vector2Int32 b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2Int32 operator -(Vector2Int32 a, Vector2Int32 b) => new(a.X - b.X, a.Y - b.Y);
        public static Vector2Int32 operator -(Vector2Int32 a) => new(-a.X, -a.Y);
        public bool Equals(Vector2Int32 o) => X == o.X && Y == o.Y;
        public override bool Equals(object o) => o is Vector2Int32 p && Equals(p);
        public static bool operator ==(Vector2Int32 a, Vector2Int32 b) => a.Equals(b);
        public static bool operator !=(Vector2Int32 a, Vector2Int32 b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y);
        public override string ToString() => $"{X}, {Y}";
    }

    public partial struct Vector2Float : IEquatable<Vector2Float>
    {
        public float X { get; set; }
        public float Y { get; set; }
        public Vector2Float(float x, float y) { X = x; Y = y; }
        public Vector2Float(float xy) { X = Y = xy; }
        public static Vector2Float Zero => default;
        public static Vector2Float One => new(1, 1);
        public float Length => MathF.Sqrt(LengthSquared);
        public float LengthSquared => X * X + Y * Y;
        public bool IsZero => X == 0 && Y == 0;
        public bool IsFinite => float.IsFinite(X) && float.IsFinite(Y);
        public static explicit operator Vector2Float(Vector2Double v) => new((float)v.X, (float)v.Y);
        public static implicit operator Vector2Float(Vector2Int32 v) => new(v.X, v.Y);
        public static implicit operator Vector2(Vector2Float v) => new(v.X, v.Y);
        public static implicit operator Vector2Float(Vector2 v) => new(v.X, v.Y);
        public static explicit operator Vector2Float(Point2Float p) => new(p.X, p.Y);
        public static explicit operator Vector2Float(Point2Int32 p) => new(p.X, p.Y);
        public static Vector2Float operator +(Vector2Float a, Vector2Float b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2Float operator -(Vector2Float a, Vector2Float b) => new(a.X - b.X, a.Y - b.Y);
        public static Vector2Float operator -(Vector2Float a) => new(-a.X, -a.Y);
        public static Vector2Float operator *(Vector2Float a, Vector2Float b) => new(a.X * b.X, a.Y * b.Y);
        public static Vector2Float operator *(Vector2Float a, float s) => new(a.X * s, a.Y * s);
        public static Vector2Float operator *(float s, Vector2Float a) => new(a.X * s, a.Y * s);
        public static Vector2Float operator /(Vector2Float a, float s) => new(a.X / s, a.Y / s);
        public static float Dot(Vector2Float a, Vector2Float b) => a.X * b.X + a.Y * b.Y;
        public static float CrossProduct(Vector2Float a, Vector2Float b) => a.X * b.Y - a.Y * b.X;
        public static Vector2Float Abs(Vector2Float v) => new(MathF.Abs(v.X), MathF.Abs(v.Y));
        public static Vector2Float Negate(Vector2Float v) => -v;
        public static Vector2Float Normalize(Vector2Float v) => v / v.Length;
        public bool Equals(Vector2Float o) => X == o.X && Y == o.Y;
        public override bool Equals(object o) => o is Vector2Float p && Equals(p);
        public static bool operator ==(Vector2Float a, Vector2Float b) => a.Equals(b);
        public static bool operator !=(Vector2Float a, Vector2Float b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y);
        public override string ToString() => $"{X}, {Y}";
    }

    public partial struct Vector2Double : IEquatable<Vector2Double>
    {
        public double X { get; set; }
        public double Y { get; set; }
        public Vector2Double(double x, double y) { X = x; Y = y; }
        public Vector2Double(double xy) { X = Y = xy; }
        public static Vector2Double Zero => default;
        public static Vector2Double One => new(1, 1);
        public double this[int i] { get => i == 0 ? X : Y; set { if (i == 0) X = value; else Y = value; } }
        public double Length => Math.Sqrt(LengthSquared);
        public double LengthSquared => X * X + Y * Y;
        public bool IsZero => X == 0 && Y == 0;
        public bool IsFinite => double.IsFinite(X) && double.IsFinite(Y);
        public static implicit operator Vector2Double(Vector2Float v) => new(v.X, v.Y);
        public static implicit operator Vector2Double(Vector2Int32 v) => new(v.X, v.Y);
        public static implicit operator Vector2Double(Vector2 v) => new(v.X, v.Y);
        public static explicit operator Vector2(Vector2Double v) => new((float)v.X, (float)v.Y);
        public static explicit operator Vector2Double(Point2Double p) => new(p.X, p.Y);
        public static explicit operator Vector2Double(Point2Int32 p) => new(p.X, p.Y);
        public static explicit operator Vector2Double(SizeInt32 s) => new(s.Width, s.Height);
        public static Vector2Double operator +(Vector2Double a, Vector2Double b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2Double operator -(Vector2Double a, Vector2Double b) => new(a.X - b.X, a.Y - b.Y);
        public static Vector2Double operator -(Vector2Double a) => new(-a.X, -a.Y);
        public static Vector2Double operator *(Vector2Double a, Vector2Double b) => new(a.X * b.X, a.Y * b.Y);
        public static Vector2Double operator *(Vector2Double a, double s) => new(a.X * s, a.Y * s);
        public static Vector2Double operator *(double s, Vector2Double a) => new(a.X * s, a.Y * s);
        public static Vector2Double operator /(Vector2Double a, double s) => new(a.X / s, a.Y / s);
        public static double Dot(Vector2Double a, Vector2Double b) => a.X * b.X + a.Y * b.Y;
        public static double CrossProduct(Vector2Double a, Vector2Double b) => a.X * b.Y - a.Y * b.X;
        public static Vector2Double Abs(Vector2Double v) => new(Math.Abs(v.X), Math.Abs(v.Y));
        public static Vector2Double Negate(Vector2Double v) => -v;
        public static Vector2Double Normalize(Vector2Double v) => v / v.Length;
        public bool Equals(Vector2Double o) => X == o.X && Y == o.Y;
        public override bool Equals(object o) => o is Vector2Double p && Equals(p);
        public static bool operator ==(Vector2Double a, Vector2Double b) => a.Equals(b);
        public static bool operator !=(Vector2Double a, Vector2Double b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y);
        public override string ToString() => $"{X}, {Y}";
    }

    public partial struct Vector3Double : IEquatable<Vector3Double>
    {
        public double X { get; set; }
        public double Y { get; set; }
        public double Z { get; set; }
        public Vector3Double(double x, double y, double z) { X = x; Y = y; Z = z; }
        public Vector3Double(double xyz) { X = Y = Z = xyz; }
        public Vector3Double(Vector2Double xy, double z) { X = xy.X; Y = xy.Y; Z = z; }
        public static Vector3Double Zero => default;
        public static Vector3Double One => new(1, 1, 1);
        public Vector2Double XY { get => new(X, Y); set { X = value.X; Y = value.Y; } }
        public double this[int i] { get => i == 0 ? X : i == 1 ? Y : Z; set { if (i == 0) X = value; else if (i == 1) Y = value; else Z = value; } }
        public double Length => Math.Sqrt(LengthSquared);
        public double LengthSquared => X * X + Y * Y + Z * Z;
        public static explicit operator Vector3(Vector3Double v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static implicit operator Vector3Double(Vector3 v) => new(v.X, v.Y, v.Z);
        public static Vector3Double operator +(Vector3Double a, Vector3Double b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vector3Double operator -(Vector3Double a, Vector3Double b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vector3Double operator -(Vector3Double a) => new(-a.X, -a.Y, -a.Z);
        public static Vector3Double operator *(Vector3Double a, double s) => new(a.X * s, a.Y * s, a.Z * s);
        public static Vector3Double operator *(double s, Vector3Double a) => a * s;
        public static Vector3Double operator /(Vector3Double a, double s) => new(a.X / s, a.Y / s, a.Z / s);
        public static double Dot(Vector3Double a, Vector3Double b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;
        public static Vector3Double Normalize(Vector3Double v) => v / v.Length;
        public bool Equals(Vector3Double o) => X == o.X && Y == o.Y && Z == o.Z;
        public override bool Equals(object o) => o is Vector3Double p && Equals(p);
        public static bool operator ==(Vector3Double a, Vector3Double b) => a.Equals(b);
        public static bool operator !=(Vector3Double a, Vector3Double b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y, Z);
        public override string ToString() => $"{X}, {Y}, {Z}";
    }

    public partial struct SizeInt32 : IEquatable<SizeInt32>
    {
        public int Width { get; set; }
        public int Height { get; set; }
        public SizeInt32(int width, int height) { Width = width; Height = height; }
        public static SizeInt32 Empty => default;
        public static SizeInt32 Zero => default;
        public long Area => (long)Width * Height;
        public bool HasArea => Width > 0 && Height > 0;
        public bool IsEmpty => Width == 0 || Height == 0;
        public bool IsZero => Width == 0 && Height == 0;
        public static implicit operator SizeInt32(Size s) => new(s.Width, s.Height);
        public static implicit operator Size(SizeInt32 s) => new(s.Width, s.Height);
        public static implicit operator SizeF(SizeInt32 s) => new(s.Width, s.Height);
        public static explicit operator SizeInt32(Vector2Int32 v) => new(v.X, v.Y);
        public static explicit operator SizeInt32(Point2Int32 v) => new(v.X, v.Y);
        public static SizeInt32 operator +(SizeInt32 a, SizeInt32 b) => new(a.Width + b.Width, a.Height + b.Height);
        public static SizeInt32 operator -(SizeInt32 a, SizeInt32 b) => new(a.Width - b.Width, a.Height - b.Height);
        public static SizeInt32 operator *(SizeInt32 a, int s) => new(a.Width * s, a.Height * s);
        public static SizeInt32 Min(SizeInt32 a, SizeInt32 b) => new(Math.Min(a.Width, b.Width), Math.Min(a.Height, b.Height));
        public bool Equals(SizeInt32 o) => Width == o.Width && Height == o.Height;
        public override bool Equals(object o) => o is SizeInt32 p && Equals(p);
        public static bool operator ==(SizeInt32 a, SizeInt32 b) => a.Equals(b);
        public static bool operator !=(SizeInt32 a, SizeInt32 b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(Width, Height);
        public override string ToString() => $"{Width}, {Height}";
    }

    public partial struct SizeFloat
    {
        public float Width { get; set; }
        public float Height { get; set; }
        public SizeFloat(float width, float height) { Width = width; Height = height; }
        public static implicit operator SizeFloat(SizeInt32 s) => new(s.Width, s.Height);
        public static implicit operator SizeFloat(SizeF s) => new(s.Width, s.Height);
        public static implicit operator SizeF(SizeFloat s) => new(s.Width, s.Height);
    }

    public partial struct SizeDouble
    {
        public double Width { get; set; }
        public double Height { get; set; }
        public SizeDouble(double width, double height) { Width = width; Height = height; }
        public static implicit operator SizeDouble(SizeInt32 s) => new(s.Width, s.Height);
    }

    public partial struct RectInt32 : IEquatable<RectInt32>
    {
        public int X { get; set; }
        public int Y { get; set; }
        public int Width { get; set; }
        public int Height { get; set; }
        public RectInt32(int x, int y, int width, int height) { X = x; Y = y; Width = width; Height = height; }
        public RectInt32(Point2Int32 at, int width, int height) : this(at.X, at.Y, width, height) { }
        public RectInt32(int x, int y, SizeInt32 size) : this(x, y, size.Width, size.Height) { }
        public RectInt32(Point2Int32 at, SizeInt32 size) : this(at.X, at.Y, size.Width, size.Height) { }
        public static RectInt32 Empty => default;
        public static RectInt32 Zero => default;
        public int Left => X;
        public int Top => Y;
        public int Right => X + Width;
        public int Bottom => Y + Height;
        public Point2Int32 TopLeft => new(Left, Top);
        public Point2Int32 TopRight => new(Right, Top);
        public Point2Int32 BottomLeft => new(Left, Bottom);
        public Point2Int32 BottomRight => new(Right, Bottom);
        public Point2Int32 Location { get => new(X, Y); set { X = value.X; Y = value.Y; } }
        public SizeInt32 Size { get => new(Width, Height); set { Width = value.Width; Height = value.Height; } }
        public bool IsEmpty => Width <= 0 || Height <= 0;
        public bool IsZero => X == 0 && Y == 0 && Width == 0 && Height == 0;
        public bool HasArea => Width > 0 && Height > 0;
        public long Area => (long)Width * Height;
        public static implicit operator RectInt32(Rectangle r) => new(r.X, r.Y, r.Width, r.Height);
        public static implicit operator Rectangle(RectInt32 r) => new(r.X, r.Y, r.Width, r.Height);
        public static implicit operator RectangleF(RectInt32 r) => new(r.X, r.Y, r.Width, r.Height);
        public static RectInt32 FromCorners(Point2Int32 a, Point2Int32 b) => FromEdges(a.X, a.Y, b.X, b.Y);
        public static RectInt32 FromEdges(int a, int b, int c, int d) => new(Math.Min(a, c), Math.Min(b, d), Math.Abs(c - a), Math.Abs(d - b));
        public static RectInt32 Inflate(RectInt32 r, int dx, int dy) => new(r.X - dx, r.Y - dy, r.Width + 2 * dx, r.Height + 2 * dy);
        public static RectInt32 Inflate(RectInt32 r, int left, int top, int right, int bottom) => new(r.X - left, r.Y - top, r.Width + left + right, r.Height + top + bottom);
        public static RectInt32 Intersect(RectInt32 a, RectInt32 b) => Rectangle.Intersect(a, b);
        public static RectInt32 Union(RectInt32 a, RectInt32 b) => Rectangle.Union(a, b);
        public static RectInt32 Offset(RectInt32 r, int dx, int dy) => new(r.X + dx, r.Y + dy, r.Width, r.Height);
        public static RectInt32 Offset(RectInt32 r, Point2Int32 o) => new(r.X + o.X, r.Y + o.Y, r.Width, r.Height);
        public static RectInt32 Offset(RectInt32 r, Vector2Int32 o) => new(r.X + o.X, r.Y + o.Y, r.Width, r.Height);
        public bool Contains(int x, int y) => x >= X && y >= Y && x < Right && y < Bottom;
        public bool Contains(Point2Int32 p) => Contains(p.X, p.Y);
        public bool Contains(RectInt32 r) => ((Rectangle)this).Contains(r);
        public bool IntersectsWith(RectInt32 r) => ((Rectangle)this).IntersectsWith(r);
        public void Inflate(int dx, int dy) => this = Inflate(this, dx, dy);
        public void Intersect(RectInt32 r) => this = Intersect(this, r);
        public void Union(RectInt32 r) => this = Union(this, r);
        public void Offset(int dx, int dy) { X += dx; Y += dy; }
        public void Offset(Point2Int32 o) { X += o.X; Y += o.Y; }
        public bool Equals(RectInt32 o) => X == o.X && Y == o.Y && Width == o.Width && Height == o.Height;
        public override bool Equals(object o) => o is RectInt32 p && Equals(p);
        public static bool operator ==(RectInt32 a, RectInt32 b) => a.Equals(b);
        public static bool operator !=(RectInt32 a, RectInt32 b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(X, Y, Width, Height);
        public override string ToString() => $"{X}, {Y}, {Width}, {Height}";
    }

    public partial struct RectFloat : IEquatable<RectFloat>
    {
        public float X { get; set; }
        public float Y { get; set; }
        public float Width { get; set; }
        public float Height { get; set; }
        public RectFloat(float x, float y, float width, float height) { X = x; Y = y; Width = width; Height = height; }
        public float Left => X;
        public float Top => Y;
        public float Right => X + Width;
        public float Bottom => Y + Height;
        public static implicit operator RectFloat(RectInt32 r) => new(r.X, r.Y, r.Width, r.Height);
        public static implicit operator RectFloat(Rectangle r) => new(r.X, r.Y, r.Width, r.Height);
        public static implicit operator RectFloat(RectangleF r) => new(r.X, r.Y, r.Width, r.Height);
        public static implicit operator RectangleF(RectFloat r) => new(r.X, r.Y, r.Width, r.Height);
        public bool Equals(RectFloat o) => X == o.X && Y == o.Y && Width == o.Width && Height == o.Height;
        public override bool Equals(object o) => o is RectFloat p && Equals(p);
        public override int GetHashCode() => HashCode.Combine(X, Y, Width, Height);
    }

    public partial struct RectDouble : IEquatable<RectDouble>
    {
        public double X { get; set; }
        public double Y { get; set; }
        public double Width { get; set; }
        public double Height { get; set; }
        public RectDouble(double x, double y, double width, double height) { X = x; Y = y; Width = width; Height = height; }
        public double Left => X;
        public double Top => Y;
        public double Right => X + Width;
        public double Bottom => Y + Height;
        public static implicit operator RectDouble(RectInt32 r) => new(r.X, r.Y, r.Width, r.Height);
        public static implicit operator RectDouble(Rectangle r) => new(r.X, r.Y, r.Width, r.Height);
        public static implicit operator RectDouble(RectangleF r) => new(r.X, r.Y, r.Width, r.Height);
        public static explicit operator RectangleF(RectDouble r) => new((float)r.X, (float)r.Y, (float)r.Width, (float)r.Height);
        public bool Equals(RectDouble o) => X == o.X && Y == o.Y && Width == o.Width && Height == o.Height;
        public override bool Equals(object o) => o is RectDouble p && Equals(p);
        public override int GetHashCode() => HashCode.Combine(X, Y, Width, Height);
    }

    public interface IRenderer<TPixel> where TPixel : unmanaged
    {
        int Width { get; }
        int Height { get; }
        void Render(RegionPtr<TPixel> dst, Point2Int32 renderOffset);
    }

    public unsafe interface ISurface<TPixel> : IRenderer<TPixel>, IDisposable, IIsDisposed where TPixel : unmanaged
    {
        int Stride { get; }
        TPixel* Scan0 { get; }
    }

    public interface ISurfaceRef<TPixel> : ISurface<TPixel>, IObjectRef where TPixel : unmanaged { }

    public static unsafe partial class SurfaceExtensions2
    {
        public static T* GetPointPointer<T>(this ISurface<T> s, int x, int y) where T : unmanaged => (T*)((byte*)s.Scan0 + (long)y * s.Stride) + x;
        public static T* GetRowPointer<T>(this ISurface<T> s, int y) where T : unmanaged => (T*)((byte*)s.Scan0 + (long)y * s.Stride);
        public static RectInt32 Bounds<T>(this ISurface<T> s) where T : unmanaged => new(0, 0, s.Width, s.Height);
        public static SizeInt32 Size<T>(this ISurface<T> s) where T : unmanaged => new(s.Width, s.Height);
    }

    public static partial class SurfaceBgraExtensions
    {
        public static ColorBgra GetBilinearSample(this ISurface<ColorBgra> s, float x, float y) => ((Surface)(object)s).GetBilinearSample(x, y);
        public static ColorBgra GetBilinearSampleClamped(this ISurface<ColorBgra> s, float x, float y) => ((Surface)(object)s).GetBilinearSampleClamped(x, y);
        public static ColorBgra GetBilinearSampleWrapped(this ISurface<ColorBgra> s, float x, float y) => ((Surface)(object)s).GetBilinearSampleWrapped(x, y);
    }
}

namespace PaintDotNet
{
    using PaintDotNet.Rendering;

    public readonly unsafe partial struct RegionPtr<T> where T : unmanaged
    {
        public T* Ptr { get; }
        public int Width { get; }
        public int Height { get; }
        public int Stride { get; }
        public RegionPtr(T* ptr, int width, int height, int stride) { Ptr = ptr; Width = width; Height = height; Stride = stride; }
        public RegionPtr(T* ptr, SizeInt32 size, int stride) : this(ptr, size.Width, size.Height, stride) { }
        public SizeInt32 Size => new(Width, Height);
        public RectInt32 Bounds => new(0, 0, Width, Height);
        public bool IsEmpty => Width == 0 || Height == 0;
        public ref T this[int x, int y]
        {
            get
            {
                if ((uint)x >= (uint)Width || (uint)y >= (uint)Height) throw new ArgumentOutOfRangeException();
                return ref ((T*)((byte*)Ptr + (long)y * Stride))[x];
            }
        }
        public ref T this[Point2Int32 p] => ref this[p.X, p.Y];
        public RegionRowPtrCollection<T> Rows => new(this);
        public T* GetRowPtr(int y) => (T*)((byte*)Ptr + (long)y * Stride);
        public RegionPtr<T> Slice(RectInt32 r)
        {
            if (r.Left < 0 || r.Top < 0 || r.Right > Width || r.Bottom > Height) throw new ArgumentOutOfRangeException(nameof(r));
            return new(GetRowPtr(r.Y) + r.X, r.Width, r.Height, Stride);
        }
        public RegionPtr<T> Slice(int x, int y, int width, int height) => Slice(new RectInt32(x, y, width, height));
        public RegionPtr<U> Cast<U>() where U : unmanaged => new((U*)Ptr, Width, Height, Stride);
        public void Clear() { for (int y = 0; y < Height; y++) new Span<T>(GetRowPtr(y), Width).Clear(); }
        public void Fill(T value) { for (int y = 0; y < Height; y++) new Span<T>(GetRowPtr(y), Width).Fill(value); }
        public void CopyTo(RegionPtr<T> to)
        {
            for (int y = 0; y < Height; y++) new Span<T>(GetRowPtr(y), Width).CopyTo(new Span<T>(to.GetRowPtr(y), to.Width));
        }
    }

    public readonly unsafe partial struct RegionRowPtr<T> where T : unmanaged
    {
        public T* Ptr { get; }
        public int Length { get; }
        public RegionRowPtr(T* ptr, int length) { Ptr = ptr; Length = length; }
        public T* EndPtr => Ptr + Length;
        public ref T this[int x] => ref Ptr[x];
        public Enumerator GetEnumerator() => new(this);
        public Span<T> AsSpan() => new(Ptr, Length);

        public struct Enumerator
        {
            readonly T* _first;
            readonly int _length;
            int _at;
            internal Enumerator(RegionRowPtr<T> row) { _first = row.Ptr; _length = row.Length; _at = -1; }
            public bool MoveNext() => ++_at < _length;
            public ref T Current => ref _first[_at];
        }
    }

    public readonly unsafe struct RegionRowPtrCollection<T> where T : unmanaged
    {
        readonly RegionPtr<T> _of;
        internal RegionRowPtrCollection(RegionPtr<T> of) => _of = of;
        public int Count => _of.Height;
        public RegionRowPtr<T> this[int y] => (uint)y < (uint)_of.Height ? new(_of.GetRowPtr(y), _of.Width) : throw new ArgumentOutOfRangeException(nameof(y));
        public RegionRowPtrEnumerator<T> GetEnumerator() => new(_of);
    }

    public unsafe partial struct RegionRowPtrEnumerator<T> where T : unmanaged
    {
        readonly RegionPtr<T> _of;
        int _at;
        internal RegionRowPtrEnumerator(RegionPtr<T> of) { _of = of; _at = -1; }
        public bool MoveNext() => ++_at < _of.Height;
        public RegionRowPtr<T> Current => new(_of.GetRowPtr(_at), _of.Width);
    }

    public readonly unsafe partial struct RegionPtrOffsetView<T> where T : unmanaged
    {
        readonly RegionPtr<T> _of;
        readonly int _x, _y;
        public RegionPtrOffsetView(RegionPtr<T> of, Point2Int32 offset) { _of = of; _x = offset.X; _y = offset.Y; }
        public ref T this[int x, int y] => ref _of[x + _x, y + _y];
        public ref T this[Point2Int32 p] => ref _of[p.X + _x, p.Y + _y];
    }

    public static unsafe partial class RegionPtrExtensions
    {
        public static RegionPtrOffsetView<T> OffsetView<T>(this RegionPtr<T> region, Point2Int32 offset) where T : unmanaged => new(region, offset);
        public static RegionPtrOffsetView<T> OffsetView<T>(this RegionPtr<T> region, int x, int y) where T : unmanaged => new(region, new(x, y));
    }
}

namespace PaintDotNet.Drawing
{
    using PaintDotNet.Rendering;

    public static class RectangleExtensions
    {
        public static RectInt32 ToRectInt32(this Rectangle r) => r;
        public static RectFloat ToRectFloat(this RectangleF r) => r;
        public static RectDouble ToRectDouble(this RectangleF r) => r;
    }

    public static class PointExtensions { public static Point2Int32 ToPoint2Int32(this Point p) => p; }
    public static class SizeExtensions { public static SizeInt32 ToSizeInt32(this Size s) => s; }
}
