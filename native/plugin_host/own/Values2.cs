// Written by a small script: what the small number classes of Values.cs can do besides.
using System;
using System.Runtime.Intrinsics;

namespace PaintDotNet.Rendering
{
    public partial struct Point3Double : IEquatable<Point3Double>
    {
        public double X { readonly get; set; }
        public double Y { readonly get; set; }
        public double Z { readonly get; set; }
        public Point3Double(double x, double y, double z) { X = x; Y = y; Z = z; }
        public static Point3Double Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public readonly bool Equals(Point3Double o) => X == o.X && Y == o.Y && Z == o.Z;
        public override readonly bool Equals(object o) => o is Point3Double p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z);
        public override readonly string ToString() => string.Join(", ", X, Y, Z);
        public static bool operator ==(Point3Double a, Point3Double b) => a.Equals(b);
        public static bool operator !=(Point3Double a, Point3Double b) => !a.Equals(b);
        public static Point3Double operator +(Point3Double a, Vector3Double b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Point3Double operator -(Point3Double a, Vector3Double b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vector3Double operator -(Point3Double a, Point3Double b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Point3Double operator *(Point3Double a, double s) => new(a.X * s, a.Y * s, a.Z * s);
        public static implicit operator Point3Double(Point3Float v) => new((double)v.X, (double)v.Y, (double)v.Z);
    }
    public partial struct Point3Int32 : IEquatable<Point3Int32>
    {
        public int X { readonly get; set; }
        public int Y { readonly get; set; }
        public int Z { readonly get; set; }
        public Point3Int32(int x, int y, int z) { X = x; Y = y; Z = z; }
        public static Point3Int32 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public readonly bool Equals(Point3Int32 o) => X == o.X && Y == o.Y && Z == o.Z;
        public override readonly bool Equals(object o) => o is Point3Int32 p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z);
        public override readonly string ToString() => string.Join(", ", X, Y, Z);
        public static bool operator ==(Point3Int32 a, Point3Int32 b) => a.Equals(b);
        public static bool operator !=(Point3Int32 a, Point3Int32 b) => !a.Equals(b);
        public static Point3Int32 operator +(Point3Int32 a, Vector3Int32 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Point3Int32 operator -(Point3Int32 a, Vector3Int32 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vector3Int32 operator -(Point3Int32 a, Point3Int32 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static explicit operator Point3Int32(Point3Int64 v) => new((int)v.X, (int)v.Y, (int)v.Z);
    }
    public partial struct Point3Int64 : IEquatable<Point3Int64>
    {
        public long X { readonly get; set; }
        public long Y { readonly get; set; }
        public long Z { readonly get; set; }
        public Point3Int64(long x, long y, long z) { X = x; Y = y; Z = z; }
        public static Point3Int64 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public readonly bool Equals(Point3Int64 o) => X == o.X && Y == o.Y && Z == o.Z;
        public override readonly bool Equals(object o) => o is Point3Int64 p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z);
        public override readonly string ToString() => string.Join(", ", X, Y, Z);
        public static bool operator ==(Point3Int64 a, Point3Int64 b) => a.Equals(b);
        public static bool operator !=(Point3Int64 a, Point3Int64 b) => !a.Equals(b);
        public static Point3Int64 operator +(Point3Int64 a, Vector3Int64 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Point3Int64 operator -(Point3Int64 a, Vector3Int64 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vector3Int64 operator -(Point3Int64 a, Point3Int64 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static implicit operator Point3Int64(Point3Int32 v) => new((long)v.X, (long)v.Y, (long)v.Z);
    }
    public partial struct Vector3Int32 : IEquatable<Vector3Int32>
    {
        public int X { readonly get; set; }
        public int Y { readonly get; set; }
        public int Z { readonly get; set; }
        public Vector3Int32(int x, int y, int z) { X = x; Y = y; Z = z; }
        public static Vector3Int32 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public readonly bool Equals(Vector3Int32 o) => X == o.X && Y == o.Y && Z == o.Z;
        public override readonly bool Equals(object o) => o is Vector3Int32 p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z);
        public override readonly string ToString() => string.Join(", ", X, Y, Z);
        public static bool operator ==(Vector3Int32 a, Vector3Int32 b) => a.Equals(b);
        public static bool operator !=(Vector3Int32 a, Vector3Int32 b) => !a.Equals(b);
        public static Vector3Int32 operator +(Vector3Int32 a, Vector3Int32 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vector3Int32 operator -(Vector3Int32 a, Vector3Int32 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vector3Int32 operator *(Vector3Int32 a, int s) => new(a.X * s, a.Y * s, a.Z * s);
        public static explicit operator Vector3Int32(Vector3Int64 v) => new((int)v.X, (int)v.Y, (int)v.Z);
    }
    public partial struct Vector3Int64 : IEquatable<Vector3Int64>
    {
        public long X { readonly get; set; }
        public long Y { readonly get; set; }
        public long Z { readonly get; set; }
        public Vector3Int64(long x, long y, long z) { X = x; Y = y; Z = z; }
        public static Vector3Int64 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public readonly bool Equals(Vector3Int64 o) => X == o.X && Y == o.Y && Z == o.Z;
        public override readonly bool Equals(object o) => o is Vector3Int64 p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z);
        public override readonly string ToString() => string.Join(", ", X, Y, Z);
        public static bool operator ==(Vector3Int64 a, Vector3Int64 b) => a.Equals(b);
        public static bool operator !=(Vector3Int64 a, Vector3Int64 b) => !a.Equals(b);
        public static Vector3Int64 operator +(Vector3Int64 a, Vector3Int64 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vector3Int64 operator -(Vector3Int64 a, Vector3Int64 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vector3Int64 operator *(Vector3Int64 a, long s) => new(a.X * s, a.Y * s, a.Z * s);
        public static implicit operator Vector3Int64(Vector3Int32 v) => new((long)v.X, (long)v.Y, (long)v.Z);
    }
    public partial struct Vector4Double : IEquatable<Vector4Double>
    {
        public double X { readonly get; set; }
        public double Y { readonly get; set; }
        public double Z { readonly get; set; }
        public double W { readonly get; set; }
        public Vector4Double(double x, double y, double z, double w) { X = x; Y = y; Z = z; W = w; }
        public static Vector4Double Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0 && W == 0;
        public readonly bool Equals(Vector4Double o) => X == o.X && Y == o.Y && Z == o.Z && W == o.W;
        public override readonly bool Equals(object o) => o is Vector4Double p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z, W);
        public override readonly string ToString() => string.Join(", ", X, Y, Z, W);
        public static bool operator ==(Vector4Double a, Vector4Double b) => a.Equals(b);
        public static bool operator !=(Vector4Double a, Vector4Double b) => !a.Equals(b);
        public static Vector4Double operator +(Vector4Double a, Vector4Double b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z, a.W + b.W);
        public static Vector4Double operator -(Vector4Double a, Vector4Double b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z, a.W - b.W);
        public static Vector4Double operator *(Vector4Double a, double s) => new(a.X * s, a.Y * s, a.Z * s, a.W * s);
        public static implicit operator Vector4Double(Vector4Float v) => new((double)v.X, (double)v.Y, (double)v.Z, (double)v.W);
    }
    public partial struct Vector4Int32 : IEquatable<Vector4Int32>
    {
        public int X { readonly get; set; }
        public int Y { readonly get; set; }
        public int Z { readonly get; set; }
        public int W { readonly get; set; }
        public Vector4Int32(int x, int y, int z, int w) { X = x; Y = y; Z = z; W = w; }
        public static Vector4Int32 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0 && W == 0;
        public readonly bool Equals(Vector4Int32 o) => X == o.X && Y == o.Y && Z == o.Z && W == o.W;
        public override readonly bool Equals(object o) => o is Vector4Int32 p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z, W);
        public override readonly string ToString() => string.Join(", ", X, Y, Z, W);
        public static bool operator ==(Vector4Int32 a, Vector4Int32 b) => a.Equals(b);
        public static bool operator !=(Vector4Int32 a, Vector4Int32 b) => !a.Equals(b);
        public static Vector4Int32 operator +(Vector4Int32 a, Vector4Int32 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z, a.W + b.W);
        public static Vector4Int32 operator -(Vector4Int32 a, Vector4Int32 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z, a.W - b.W);
        public static Vector4Int32 operator *(Vector4Int32 a, int s) => new(a.X * s, a.Y * s, a.Z * s, a.W * s);
        public static explicit operator Vector4Int32(Vector4Int64 v) => new((int)v.X, (int)v.Y, (int)v.Z, (int)v.W);
    }
    public partial struct Vector4Int64 : IEquatable<Vector4Int64>
    {
        public long X { readonly get; set; }
        public long Y { readonly get; set; }
        public long Z { readonly get; set; }
        public long W { readonly get; set; }
        public Vector4Int64(long x, long y, long z, long w) { X = x; Y = y; Z = z; W = w; }
        public static Vector4Int64 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0 && W == 0;
        public readonly bool Equals(Vector4Int64 o) => X == o.X && Y == o.Y && Z == o.Z && W == o.W;
        public override readonly bool Equals(object o) => o is Vector4Int64 p && Equals(p);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z, W);
        public override readonly string ToString() => string.Join(", ", X, Y, Z, W);
        public static bool operator ==(Vector4Int64 a, Vector4Int64 b) => a.Equals(b);
        public static bool operator !=(Vector4Int64 a, Vector4Int64 b) => !a.Equals(b);
        public static Vector4Int64 operator +(Vector4Int64 a, Vector4Int64 b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z, a.W + b.W);
        public static Vector4Int64 operator -(Vector4Int64 a, Vector4Int64 b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z, a.W - b.W);
        public static Vector4Int64 operator *(Vector4Int64 a, long s) => new(a.X * s, a.Y * s, a.Z * s, a.W * s);
        public static implicit operator Vector4Int64(Vector4Int32 v) => new((long)v.X, (long)v.Y, (long)v.Z, (long)v.W);
    }
    public partial struct Point2Double
    {
        public static Point2Double PositiveInfinity => new(double.PositiveInfinity, double.PositiveInfinity);
        public static implicit operator Point2Double(Point2Int64 v) => new((double)v.X, (double)v.Y);
        public static explicit operator Point2Double(SizeFloat v) => new((double)v.Width, (double)v.Height);
        public static explicit operator Point2Double(SizeInt64 v) => new((double)v.Width, (double)v.Height);
        public static explicit operator Point2Double(Vector2Float v) => new((double)v.X, (double)v.Y);
        public static explicit operator Point2Double(Vector2Int32 v) => new((double)v.X, (double)v.Y);
        public static explicit operator Point2Double(Vector2Int64 v) => new((double)v.X, (double)v.Y);
        public static Point2Double operator -(Point2Double v) => new(-v.X, -v.Y);
        public static Point2Double Offset(Point2Double p, Point2Double by) => new(p.X + by.X, p.Y + by.Y);
    }
    public partial struct Point2Float
    {
        public static Point2Float PositiveInfinity => new(float.PositiveInfinity, float.PositiveInfinity);
        public static implicit operator Point2Float(Point2Int64 v) => new((float)v.X, (float)v.Y);
        public static explicit operator Point2Float(SizeDouble v) => new((float)v.Width, (float)v.Height);
        public static explicit operator Point2Float(SizeInt64 v) => new((float)v.Width, (float)v.Height);
        public static explicit operator Point2Float(Vector2Int32 v) => new((float)v.X, (float)v.Y);
        public static explicit operator Point2Float(Vector2Int64 v) => new((float)v.X, (float)v.Y);
        public static Point2Float operator *(Point2Float v, in Matrix3x2Float m) => new(v.X * m.M11 + v.Y * m.M21 + m.OffsetX, v.X * m.M12 + v.Y * m.M22 + m.OffsetY);
        public static Point2Float operator -(Point2Float v) => new(-v.X, -v.Y);
        public static Point2Float Offset(Point2Float p, Point2Float by) => new(p.X + by.X, p.Y + by.Y);
        public static bool operator ==(Point2Float a, System.Drawing.PointF b) => (a.X == b.X && a.Y == b.Y);
        public static bool operator !=(Point2Float a, System.Drawing.PointF b) => !(a.X == b.X && a.Y == b.Y);
        public static bool operator ==(System.Drawing.PointF a, Point2Float b) => (a.X == b.X && a.Y == b.Y);
        public static bool operator !=(System.Drawing.PointF a, Point2Float b) => !(a.X == b.X && a.Y == b.Y);
    }
    public partial struct Point2Int32
    {
        public static explicit operator Point2Int32(SizeInt64 v) => new((int)v.Width, (int)v.Height);
        public static explicit operator Point2Int32(System.Drawing.Size v) => new(v.Width, v.Height);
        public static explicit operator Point2Int32(Vector2Int64 v) => new((int)v.X, (int)v.Y);
        public static explicit operator Point2Int32(System.Numerics.Vector2 v) => new((int)v.X, (int)v.Y);
    }
    public partial struct Point2Int64
    {
        public static implicit operator Point2Int64(System.Drawing.Point v) => new((long)v.X, (long)v.Y);
        public static explicit operator System.Drawing.Point(Point2Int64 v) => new((int)v.X, (int)v.Y);
        public static implicit operator System.Drawing.PointF(Point2Int64 v) => new((float)v.X, (float)v.Y);
        public static Point2Int64 Ceiling(Point2Double v) => new((long)Math.Ceiling(v.X), (long)Math.Ceiling(v.Y));
        public static Point2Int64 Floor(Point2Double v) => new((long)Math.Floor(v.X), (long)Math.Floor(v.Y));
        public static Point2Int64 Round(Point2Double v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((long)Math.Round(v.X, mode), (long)Math.Round(v.Y, mode));
        public static Point2Int64 Truncate(Point2Double v) => new((long)Math.Truncate(v.X), (long)Math.Truncate(v.Y));
        public static Point2Int64 Floor(Point2Float v) => new((long)Math.Floor(v.X), (long)Math.Floor(v.Y));
        public static Point2Int64 Ceiling(Point2Float v) => new((long)Math.Ceiling(v.X), (long)Math.Ceiling(v.Y));
        public static Point2Int64 Round(Point2Float v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((long)Math.Round(v.X, mode), (long)Math.Round(v.Y, mode));
        public static Point2Int64 Truncate(Point2Float v) => new((long)Math.Truncate(v.X), (long)Math.Truncate(v.Y));
        public static explicit operator Point2Int64(SizeInt32 v) => new((long)v.Width, (long)v.Height);
        public static explicit operator Point2Int64(System.Drawing.Size v) => new((long)v.Width, (long)v.Height);
        public static explicit operator System.Drawing.Size(Point2Int64 v) => new((int)v.X, (int)v.Y);
        public static explicit operator Point2Int64(Vector2Int32 v) => new((long)v.X, (long)v.Y);
        public static explicit operator Point2Int64(System.Numerics.Vector2 v) => new((long)v.X, (long)v.Y);
        public static explicit operator System.Numerics.Vector2(Point2Int64 v) => new((float)v.X, (float)v.Y);
        public static Point2Int64 operator -(Point2Int64 v) => new(-v.X, -v.Y);
        public static Point2Int64 Offset(Point2Int64 p, Point2Int64 by) => new(p.X + by.X, p.Y + by.Y);
    }
    public partial struct Point3Float
    {
        public static object BoxedZero { get; } = default(Point3Float);
        public static Point3Float PositiveInfinity => new(float.PositiveInfinity, float.PositiveInfinity, float.PositiveInfinity);
        public static Point3Float NaN => new(float.NaN, float.NaN, float.NaN);
        public static Point3Float Zero => default;
        public readonly bool IsFinite => float.IsFinite(X) && float.IsFinite(Y) && float.IsFinite(Z);
        public readonly bool IsInteger => float.IsInteger(X) && float.IsInteger(Y) && float.IsInteger(Z);
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public static explicit operator Point3Float(Point3Double v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static implicit operator Point3Float(Point3Int32 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static implicit operator Point3Float(Point3Int64 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static explicit operator Point3Float(Vector3Double v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static explicit operator Point3Float(Vector3Int32 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static explicit operator Point3Float(Vector3Int64 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static Point3Float operator +(Point3Float a, Vector3Float b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vector3Float operator -(Point3Float a, Point3Float b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Point3Float operator -(Point3Float a, Vector3Float b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Point3Float operator -(Point3Float v) => new(-v.X, -v.Y, -v.Z);
        public static Point3Float Offset(Point3Float p, Vector3Float by) => new(p.X + by.X, p.Y + by.Y, p.Z + by.Z);
        public static Point3Float Offset(Point3Float p, float dx, float dy, float dz) => new(p.X + dx, p.Y + dy, p.Z + dz);
        public static Point3Float Offset(Point3Float p, Point3Float by) => new(p.X + by.X, p.Y + by.Y, p.Z + by.Z);
        public static Point3Float Parse(string source) => Parse(source, null);
        public static Point3Float Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 3) throw new FormatException(); return new(float.Parse(p[0], provider), float.Parse(p[1], provider), float.Parse(p[2], provider)); }
        public static bool TryParse(string s, out Point3Float result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Point3Float result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
    }
    public partial struct SizeDouble
    {
        public static SizeDouble PositiveInfinity => new(double.PositiveInfinity, double.PositiveInfinity);
        public static implicit operator SizeDouble(SizeInt64 v) => new((double)v.Width, (double)v.Height);
        public static explicit operator SizeDouble(Point2Float v) => new((double)v.X, (double)v.Y);
        public static explicit operator SizeDouble(Point2Int32 v) => new((double)v.X, (double)v.Y);
        public static explicit operator SizeDouble(Point2Int64 v) => new((double)v.X, (double)v.Y);
        public static explicit operator SizeDouble(Vector2Float v) => new((double)v.X, (double)v.Y);
        public static explicit operator SizeDouble(Vector2Int32 v) => new((double)v.X, (double)v.Y);
        public static explicit operator SizeDouble(Vector2Int64 v) => new((double)v.X, (double)v.Y);
    }
    public partial struct SizeFloat
    {
        public static SizeFloat PositiveInfinity => new(float.PositiveInfinity, float.PositiveInfinity);
        public static implicit operator SizeFloat(SizeInt64 v) => new((float)v.Width, (float)v.Height);
        public static explicit operator SizeFloat(Point2Double v) => new((float)v.X, (float)v.Y);
        public static explicit operator SizeFloat(Point2Int32 v) => new((float)v.X, (float)v.Y);
        public static explicit operator SizeFloat(Point2Int64 v) => new((float)v.X, (float)v.Y);
        public static explicit operator SizeFloat(Vector2Double v) => new((float)v.X, (float)v.Y);
        public static explicit operator SizeFloat(Vector2Int32 v) => new((float)v.X, (float)v.Y);
        public static explicit operator SizeFloat(Vector2Int64 v) => new((float)v.X, (float)v.Y);
        public static bool operator ==(SizeFloat a, SizeInt32 b) => (a.Width == b.Width && a.Height == b.Height);
        public static bool operator !=(SizeFloat a, SizeInt32 b) => !(a.Width == b.Width && a.Height == b.Height);
        public static bool operator ==(SizeInt32 a, SizeFloat b) => (a.Width == b.Width && a.Height == b.Height);
        public static bool operator !=(SizeInt32 a, SizeFloat b) => !(a.Width == b.Width && a.Height == b.Height);
        public static bool operator ==(SizeFloat a, System.Drawing.SizeF b) => (a.Width == b.Width && a.Height == b.Height);
        public static bool operator !=(SizeFloat a, System.Drawing.SizeF b) => !(a.Width == b.Width && a.Height == b.Height);
        public static bool operator ==(System.Drawing.SizeF a, SizeFloat b) => (a.Width == b.Width && a.Height == b.Height);
        public static bool operator !=(System.Drawing.SizeF a, SizeFloat b) => !(a.Width == b.Width && a.Height == b.Height);
    }
    public partial struct SizeInt32
    {
        public static explicit operator SizeInt32(Point2Int64 v) => new((int)v.X, (int)v.Y);
        public static explicit operator SizeInt32(Vector2Int64 v) => new((int)v.X, (int)v.Y);
    }
    public partial struct SizeInt64
    {
        public static implicit operator System.Drawing.SizeF(SizeInt64 v) => new((float)v.Width, (float)v.Height);
        public static SizeInt64 Ceiling(SizeDouble v) => new((long)Math.Ceiling(v.Width), (long)Math.Ceiling(v.Height));
        public static SizeInt64 Floor(SizeDouble v) => new((long)Math.Floor(v.Width), (long)Math.Floor(v.Height));
        public static SizeInt64 Round(SizeDouble v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((long)Math.Round(v.Width, mode), (long)Math.Round(v.Height, mode));
        public static SizeInt64 Truncate(SizeDouble v) => new((long)Math.Truncate(v.Width), (long)Math.Truncate(v.Height));
        public static SizeInt64 Ceiling(SizeFloat v) => new((long)Math.Ceiling(v.Width), (long)Math.Ceiling(v.Height));
        public static SizeInt64 Floor(SizeFloat v) => new((long)Math.Floor(v.Width), (long)Math.Floor(v.Height));
        public static SizeInt64 Round(SizeFloat v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((long)Math.Round(v.Width, mode), (long)Math.Round(v.Height, mode));
        public static SizeInt64 Truncate(SizeFloat v) => new((long)Math.Truncate(v.Width), (long)Math.Truncate(v.Height));
        public static explicit operator SizeInt64(Point2Int32 v) => new((long)v.X, (long)v.Y);
        public static explicit operator SizeInt64(Vector2Int32 v) => new((long)v.X, (long)v.Y);
        public static explicit operator System.Numerics.Vector2(SizeInt64 v) => new((float)v.Width, (float)v.Height);
        public static explicit operator SizeInt64(System.Numerics.Vector2 v) => new((long)v.X, (long)v.Y);
    }
    public partial struct Vector2Double
    {
        public static implicit operator Vector2Double(Vector2Int64 v) => new((double)v.X, (double)v.Y);
        public static implicit operator Vector2Double(Vector128<double> v) => new(v.GetElement(0), v.GetElement(1));
        public static implicit operator Vector128<double>(Vector2Double v) => Vector128.Create(v.X, v.Y);
        public static explicit operator Vector2Double(Point2Float v) => new((double)v.X, (double)v.Y);
        public static explicit operator Vector2Double(Point2Int64 v) => new((double)v.X, (double)v.Y);
        public static explicit operator Vector2Double(SizeFloat v) => new((double)v.Width, (double)v.Height);
        public static explicit operator Vector2Double(SizeInt64 v) => new((double)v.Width, (double)v.Height);
        public static Point2Double operator +(Vector2Double a, Point2Double b) => new(a.X + b.X, a.Y + b.Y);
        public static Point2Double operator +(Point2Int32 a, Vector2Double b) => new(a.X + b.X, a.Y + b.Y);
    }
    public partial struct Vector2Float
    {
        public float this[int index] { readonly get => index switch { 0 => X, 1 => Y, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: X = value; break; case 1: Y = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        public static implicit operator Vector2Float(Vector2Int64 v) => new((float)v.X, (float)v.Y);
        public static explicit operator Vector2Float(Point2Double v) => new((float)v.X, (float)v.Y);
        public static explicit operator Vector2Float(Point2Int64 v) => new((float)v.X, (float)v.Y);
        public static explicit operator Vector2Float(SizeDouble v) => new((float)v.Width, (float)v.Height);
        public static explicit operator Vector2Float(SizeInt32 v) => new((float)v.Width, (float)v.Height);
        public static explicit operator Vector2Float(SizeInt64 v) => new((float)v.Width, (float)v.Height);
        public static Point2Float operator +(Vector2Float a, Point2Float b) => new(a.X + b.X, a.Y + b.Y);
        public static Point2Float operator +(Point2Int32 a, Vector2Float b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2Float operator *(Vector2Float v, in Matrix3x2Float m) => new(v.X * m.M11 + v.Y * m.M21, v.X * m.M12 + v.Y * m.M22);
    }
    public partial struct Vector2Int32
    {
        public int this[int index] { readonly get => index switch { 0 => X, 1 => Y, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: X = value; break; case 1: Y = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        public static explicit operator Vector2Int32(Point2Int64 v) => new((int)v.X, (int)v.Y);
        public static explicit operator Vector2Int32(System.Drawing.Point v) => new(v.X, v.Y);
        public static explicit operator Vector2Int32(SizeInt64 v) => new((int)v.Width, (int)v.Height);
        public static explicit operator Vector2Int32(System.Numerics.Vector2 v) => new((int)v.X, (int)v.Y);
        public static Point2Int32 operator +(Vector2Int32 a, Point2Int32 b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2Int32 Abs(Vector2Int32 v) => new(Math.Abs(v.X), Math.Abs(v.Y));
    }
    public partial struct Vector2Int64
    {
        public long this[int index] { readonly get => index switch { 0 => X, 1 => Y, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: X = value; break; case 1: Y = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        public static explicit operator Vector2Int64(Point2Int32 v) => new((long)v.X, (long)v.Y);
        public static explicit operator Vector2Int64(System.Drawing.Point v) => new((long)v.X, (long)v.Y);
        public static explicit operator System.Drawing.Point(Vector2Int64 v) => new((int)v.X, (int)v.Y);
        public static explicit operator Vector2Int64(SizeInt32 v) => new((long)v.Width, (long)v.Height);
        public static explicit operator Vector2Int64(System.Drawing.Size v) => new((long)v.Width, (long)v.Height);
        public static explicit operator System.Drawing.Size(Vector2Int64 v) => new((int)v.X, (int)v.Y);
        public static Vector2Int64 Ceiling(Vector2Double v) => new((long)Math.Ceiling(v.X), (long)Math.Ceiling(v.Y));
        public static Vector2Int64 Floor(Vector2Double v) => new((long)Math.Floor(v.X), (long)Math.Floor(v.Y));
        public static Vector2Int64 Round(Vector2Double v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((long)Math.Round(v.X, mode), (long)Math.Round(v.Y, mode));
        public static Vector2Int64 Truncate(Vector2Double v) => new((long)Math.Truncate(v.X), (long)Math.Truncate(v.Y));
        public static Vector2Int64 Ceiling(Vector2Float v) => new((long)Math.Ceiling(v.X), (long)Math.Ceiling(v.Y));
        public static Vector2Int64 Floor(Vector2Float v) => new((long)Math.Floor(v.X), (long)Math.Floor(v.Y));
        public static Vector2Int64 Round(Vector2Float v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((long)Math.Round(v.X, mode), (long)Math.Round(v.Y, mode));
        public static Vector2Int64 Truncate(Vector2Float v) => new((long)Math.Truncate(v.X), (long)Math.Truncate(v.Y));
        public static explicit operator Vector2Int64(System.Numerics.Vector2 v) => new((long)v.X, (long)v.Y);
        public static implicit operator System.Numerics.Vector2(Vector2Int64 v) => new((float)v.X, (float)v.Y);
        public static implicit operator Vector2Int64(Vector128<long> v) => new(v.GetElement(0), v.GetElement(1));
        public static implicit operator Vector128<long>(Vector2Int64 v) => Vector128.Create(v.X, v.Y);
        public static Point2Int64 operator +(Vector2Int64 a, Point2Int64 b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2Int64 operator *(int s, Vector2Int64 v) => new(v.X * s, v.Y * s);
        public static Vector2Int64 operator *(Vector2Int64 v, int s) => new(v.X * s, v.Y * s);
        public static Vector2Int64 Abs(Vector2Int64 v) => new(Math.Abs(v.X), Math.Abs(v.Y));
    }
    public partial struct Vector3Double
    {
        public Vector2Double XZ { readonly get => new(X, Z); set { X = value.X; Z = value.Y; } }
        public Vector2Double YZ { readonly get => new(Y, Z); set { Y = value.X; Z = value.Y; } }
        public readonly bool IsInteger => double.IsInteger(X) && double.IsInteger(Y) && double.IsInteger(Z);
        public static explicit operator Vector3Double(Point3Double v) => new(v.X, v.Y, v.Z);
        public static explicit operator Vector3Double(Point3Float v) => new((double)v.X, (double)v.Y, (double)v.Z);
        public static explicit operator Vector3Double(Point3Int32 v) => new((double)v.X, (double)v.Y, (double)v.Z);
        public static explicit operator Vector3Double(Point3Int64 v) => new((double)v.X, (double)v.Y, (double)v.Z);
        public static implicit operator Vector3Double(Vector3Int32 v) => new((double)v.X, (double)v.Y, (double)v.Z);
        public static implicit operator Vector3Double(Vector3Int64 v) => new((double)v.X, (double)v.Y, (double)v.Z);
        public static Point3Double operator +(Vector3Double a, Point3Double b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Point3Double operator +(Point3Int32 a, Vector3Double b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vector3Double Negate(Vector3Double v) => new(-v.X, -v.Y, -v.Z);
    }
    public partial struct Vector3Float
    {
        public Vector2Float XZ { readonly get => new(X, Z); set { X = value.X; Z = value.Y; } }
        public Vector2Float YZ { readonly get => new(Y, Z); set { Y = value.X; Z = value.Y; } }
        public float this[int index] { readonly get => index switch { 0 => X, 1 => Y, 2 => Z, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: X = value; break; case 1: Y = value; break; case 2: Z = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        public readonly bool IsInteger => float.IsInteger(X) && float.IsInteger(Y) && float.IsInteger(Z);
        public static explicit operator Vector3Float(Point3Float v) => new(v.X, v.Y, v.Z);
        public static explicit operator Vector3Float(Point3Int64 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static explicit operator Vector3Float(Point3Int32 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static implicit operator Vector3Float(Vector3Int32 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static implicit operator Vector3Float(Vector3Int64 v) => new((float)v.X, (float)v.Y, (float)v.Z);
        public static Point3Float operator +(Vector3Float a, Point3Float b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Point3Float operator +(Point3Int32 a, Vector3Float b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vector3Float Negate(Vector3Float v) => new(-v.X, -v.Y, -v.Z);
    }
    public partial struct Vector4Float
    {
        public Vector2Float XZ { readonly get => new(X, Z); set { X = value.X; Z = value.Y; } }
        public Vector2Float XW { readonly get => new(X, W); set { X = value.X; W = value.Y; } }
        public Vector2Float YZ { readonly get => new(Y, Z); set { Y = value.X; Z = value.Y; } }
        public Vector2Float YW { readonly get => new(Y, W); set { Y = value.X; W = value.Y; } }
        public Vector2Float ZW { readonly get => new(Z, W); set { Z = value.X; W = value.Y; } }
        public Vector3Float XYW { readonly get => new(X, Y, W); set { X = value.X; Y = value.Y; W = value.Z; } }
        public Vector3Float XZW { readonly get => new(X, Z, W); set { X = value.X; Z = value.Y; W = value.Z; } }
        public Vector3Float YZW { readonly get => new(Y, Z, W); set { Y = value.X; Z = value.Y; W = value.Z; } }
        public float this[int index] { readonly get => index switch { 0 => X, 1 => Y, 2 => Z, 3 => W, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: X = value; break; case 1: Y = value; break; case 2: Z = value; break; case 3: W = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        public readonly bool IsInteger => float.IsInteger(X) && float.IsInteger(Y) && float.IsInteger(Z) && float.IsInteger(W);
        public static implicit operator Vector4Float(Vector128<float> v) => new(v.GetElement(0), v.GetElement(1), v.GetElement(2), v.GetElement(3));
        public static explicit operator Vector4Float(Vector4Double v) => new((float)v.X, (float)v.Y, (float)v.Z, (float)v.W);
        public static implicit operator Vector4Float(Vector4Int32 v) => new((float)v.X, (float)v.Y, (float)v.Z, (float)v.W);
        public static implicit operator Vector4Float(Vector4Int64 v) => new((float)v.X, (float)v.Y, (float)v.Z, (float)v.W);
        public static Vector4Float Negate(Vector4Float v) => new(-v.X, -v.Y, -v.Z, -v.W);
    }
}
