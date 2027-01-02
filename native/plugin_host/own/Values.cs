// Written by a small script: what points, sizes, rectangles, vectors and colours can do.
using System;
using System.Drawing;
using System.Numerics;
using System.Runtime.InteropServices;
using System.Runtime.Intrinsics;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Rendering
{
    public partial struct Point2Int32
    {
        public static object BoxedZero { get; } = default(Point2Int32);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Point2Int32 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Point2Int32 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Point2Int32 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Point2Int32 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(int.Parse(p[0], provider), int.Parse(p[1], provider)); }
        public readonly void Deconstruct(out int x, out int y) { x = X; y = Y; }
        public static explicit operator Point2Int32(Point2Int64 v) => new((int)v.X, (int)v.Y);
        public void Offset(int dx, int dy) { X += dx; Y += dy; }
        public void Offset(Vector2Int32 v) { X += v.X; Y += v.Y; }
        public static Point2Int32 Add(Point2Int32 p, Vector2Int32 v) => p + v;
        public static Point2Int32 Subtract(Point2Int32 p, Vector2Int32 v) => p - v;
        public static Vector2Int32 Subtract(Point2Int32 a, Point2Int32 b) => a - b;
        public static Point2Int32 operator *(Point2Int32 p, int s) => new(p.X * s, p.Y * s);
        public static Point2Int32 operator *(int s, Point2Int32 p) => new(p.X * s, p.Y * s);
        public static Point2Int32 operator /(Point2Int32 p, int s) => new(p.X / s, p.Y / s);
        public static Point2Int32 operator *(Point2Int32 p, Vector2Int32 s) => new(p.X * s.X, p.Y * s.Y);
        public static Point2Int32 Scale(Point2Int32 p, int s) => new(p.X * s, p.Y * s);
        public static Point2Int32 Scale(Point2Int32 p, int x, int y) => new(p.X * x, p.Y * y);
        public static Point2Int32 Min(Point2Int32 a, Point2Int32 b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y));
        public static Point2Int32 Max(Point2Int32 a, Point2Int32 b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y));
        public static explicit operator Vector2(Point2Int32 p) => new(p.X, p.Y);
        public static bool operator ==(Point2Int32 a, Point b) => a.X == b.X && a.Y == b.Y;
        public static bool operator !=(Point2Int32 a, Point b) => !(a == b);
        public static bool operator ==(Point a, Point2Int32 b) => b == a;
        public static bool operator !=(Point a, Point2Int32 b) => !(b == a);
    }
    public partial struct Vector2Int32
    {
        public static object BoxedZero { get; } = default(Vector2Int32);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Vector2Int32 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Vector2Int32 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Vector2Int32 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Vector2Int32 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(int.Parse(p[0], provider), int.Parse(p[1], provider)); }
        public readonly bool IsZero => X == 0 && Y == 0;
        public readonly void Deconstruct(out int x, out int y) { x = X; y = Y; }
        public static Vector2Int32 Ceiling(Vector2Float v) => new((int)Math.Ceiling((double)v.X), (int)Math.Ceiling((double)v.Y));
        public static Vector2Int32 Floor(Vector2Float v) => new((int)Math.Floor((double)v.X), (int)Math.Floor((double)v.Y));
        public static Vector2Int32 Truncate(Vector2Float v) => new((int)Math.Truncate((double)v.X), (int)Math.Truncate((double)v.Y));
        public static Vector2Int32 Round(Vector2Float v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((int)Math.Round((double)v.X, mode), (int)Math.Round((double)v.Y, mode));
        public static Vector2Int32 Ceiling(Vector2Double v) => new((int)Math.Ceiling((double)v.X), (int)Math.Ceiling((double)v.Y));
        public static Vector2Int32 Floor(Vector2Double v) => new((int)Math.Floor((double)v.X), (int)Math.Floor((double)v.Y));
        public static Vector2Int32 Truncate(Vector2Double v) => new((int)Math.Truncate((double)v.X), (int)Math.Truncate((double)v.Y));
        public static Vector2Int32 Round(Vector2Double v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((int)Math.Round((double)v.X, mode), (int)Math.Round((double)v.Y, mode));
        public static explicit operator Vector2Int32(Vector2Float v) => new((int)v.X, (int)v.Y);
        public static explicit operator Vector2Int32(Vector2Double v) => new((int)v.X, (int)v.Y);
        public static explicit operator Vector2Int32(Vector2Int64 v) => new((int)v.X, (int)v.Y);
        public Vector2Int32(int xy) { X = Y = xy; }
        public static Vector2Int32 One => new(1, 1);
        public static Vector2Int32 UnitX => new(1, 0);
        public static Vector2Int32 UnitY => new(0, 1);
        public static Vector2Int32 operator *(Vector2Int32 a, Vector2Int32 b) => new(a.X * b.X, a.Y * b.Y);
        public static Vector2Int32 operator /(Vector2Int32 a, Vector2Int32 b) => new(a.X / b.X, a.Y / b.Y);
        public static Vector2Int32 operator *(Vector2Int32 a, int s) => new(a.X * s, a.Y * s);
        public static Vector2Int32 operator *(int s, Vector2Int32 a) => new(a.X * s, a.Y * s);
        public static Vector2Int32 operator /(Vector2Int32 a, int s) => new(a.X / s, a.Y / s);
        public static Vector2Int32 Add(Vector2Int32 a, Vector2Int32 b) => a + b;
        public static Vector2Int32 Subtract(Vector2Int32 a, Vector2Int32 b) => a - b;
        public static Vector2Int32 Multiply(Vector2Int32 a, int s) => a * s;
        public static Vector2Int32 Multiply(int s, Vector2Int32 a) => a * s;
        public static Vector2Int32 Multiply(Vector2Int32 a, Vector2Int32 b) => a * b;
        public static Vector2Int32 Divide(Vector2Int32 a, int s) => a / s;
        public static Vector2Int32 Negate(Vector2Int32 a) => -a;
        public void Negate() { X = -X; Y = -Y; }
        public static Vector2Int32 Scale(Vector2Int32 a, int s) => a * s;
        public static Vector2Int32 Scale(Vector2Int32 a, int x, int y) => new(a.X * x, a.Y * y);
        public static int Dot(Vector2Int32 a, Vector2Int32 b) => a.X * b.X + a.Y * b.Y;
        public static int CrossProduct(Vector2Int32 a, Vector2Int32 b) => a.X * b.Y - a.Y * b.X;
        public static int Determinant(Vector2Int32 a, Vector2Int32 b) => a.X * b.Y - a.Y * b.X;
        public static Vector2Int32 Min(Vector2Int32 a, Vector2Int32 b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y));
        public static Vector2Int32 Max(Vector2Int32 a, Vector2Int32 b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y));
        public readonly double Length => Math.Sqrt((double)X * X + (double)Y * Y);
        public readonly long LengthSquared => (long)X * X + (long)Y * Y;
        public static implicit operator Vector2(Vector2Int32 p) => new(p.X, p.Y);
        public static explicit operator Vector2Int32(Size s) => new(s.Width, s.Height);
    }
    public partial struct SizeInt32
    {
        public static object BoxedZero { get; } = default(SizeInt32);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", Width.ToString(format, provider), Height.ToString(format, provider));
        public static SizeInt32 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out SizeInt32 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out SizeInt32 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static SizeInt32 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(int.Parse(p[0], provider), int.Parse(p[1], provider)); }
        public readonly void Deconstruct(out int width, out int height) { width = Width; height = Height; }
        public static explicit operator SizeInt32(SizeFloat s) => new((int)s.Width, (int)s.Height);
        public static explicit operator SizeInt32(SizeDouble s) => new((int)s.Width, (int)s.Height);
        public static explicit operator SizeInt32(SizeInt64 s) => new((int)s.Width, (int)s.Height);
        public static SizeInt32 operator *(int s, SizeInt32 a) => new(a.Width * s, a.Height * s);
        public static SizeInt32 operator /(SizeInt32 a, int s) => new(a.Width / s, a.Height / s);
        public static SizeInt32 operator *(SizeInt32 a, Vector2Int32 s) => new(a.Width * s.X, a.Height * s.Y);
        public static SizeInt32 Max(SizeInt32 a, SizeInt32 b) => new(Math.Max(a.Width, b.Width), Math.Max(a.Height, b.Height));
        public static SizeInt32 Scale(SizeInt32 a, int s) => a * s;
        public static SizeInt32 Scale(SizeInt32 a, int x, int y) => new(a.Width * x, a.Height * y);
        public static SizeInt32 MaxValue => new(int.MaxValue, int.MaxValue);
        public static explicit operator Vector2(SizeInt32 s) => new(s.Width, s.Height);
        public static explicit operator SizeInt32(Vector2 s) => new((int)s.X, (int)s.Y);
        public static explicit operator SizeInt32(SizeF s) => new((int)s.Width, (int)s.Height);
        public static bool operator ==(SizeInt32 a, Size b) => a.Width == b.Width && a.Height == b.Height;
        public static bool operator !=(SizeInt32 a, Size b) => !(a == b);
        public static bool operator ==(Size a, SizeInt32 b) => b == a;
        public static bool operator !=(Size a, SizeInt32 b) => !(b == a);
        public static SizeInt32 Ceiling(SizeFloat v) => new((int)Math.Ceiling((double)v.Width), (int)Math.Ceiling((double)v.Height));
        public static SizeInt32 Floor(SizeFloat v) => new((int)Math.Floor((double)v.Width), (int)Math.Floor((double)v.Height));
        public static SizeInt32 Truncate(SizeFloat v) => new((int)Math.Truncate((double)v.Width), (int)Math.Truncate((double)v.Height));
        public static SizeInt32 Round(SizeFloat v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((int)Math.Round((double)v.Width, mode), (int)Math.Round((double)v.Height, mode));
        public static SizeInt32 Ceiling(SizeDouble v) => new((int)Math.Ceiling((double)v.Width), (int)Math.Ceiling((double)v.Height));
        public static SizeInt32 Floor(SizeDouble v) => new((int)Math.Floor((double)v.Width), (int)Math.Floor((double)v.Height));
        public static SizeInt32 Truncate(SizeDouble v) => new((int)Math.Truncate((double)v.Width), (int)Math.Truncate((double)v.Height));
        public static SizeInt32 Round(SizeDouble v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((int)Math.Round((double)v.Width, mode), (int)Math.Round((double)v.Height, mode));
    }
    public partial struct RectInt32
    {
        public static object BoxedZero { get; } = default(RectInt32);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider), Width.ToString(format, provider), Height.ToString(format, provider));
        public static RectInt32 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out RectInt32 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out RectInt32 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static RectInt32 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 4) throw new FormatException(); return new(int.Parse(p[0], provider), int.Parse(p[1], provider), int.Parse(p[2], provider), int.Parse(p[3], provider)); }
        public static RectInt32 Scale(RectInt32 r, int s) => Scale(r, s, s);
        public static RectInt32 Scale(RectInt32 r, int x, int y) => new(r.X * x, r.Y * y, r.Width * x, r.Height * y);
        public void Scale(int x, int y) => this = Scale(this, x, y);
        public static explicit operator RectInt32(RectFloat r) => new((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height);
        public static explicit operator RectInt32(RectDouble r) => new((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height);
        public static explicit operator RectInt32(RectInt64 r) => new((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height);
        public static RectInt32 Ceiling(RectFloat v) => new((int)Math.Ceiling((double)v.X), (int)Math.Ceiling((double)v.Y), (int)Math.Ceiling((double)v.Width), (int)Math.Ceiling((double)v.Height));
        public static RectInt32 Floor(RectFloat v) => new((int)Math.Floor((double)v.X), (int)Math.Floor((double)v.Y), (int)Math.Floor((double)v.Width), (int)Math.Floor((double)v.Height));
        public static RectInt32 Truncate(RectFloat v) => new((int)Math.Truncate((double)v.X), (int)Math.Truncate((double)v.Y), (int)Math.Truncate((double)v.Width), (int)Math.Truncate((double)v.Height));
        public static RectInt32 Round(RectFloat v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((int)Math.Round((double)v.X, mode), (int)Math.Round((double)v.Y, mode), (int)Math.Round((double)v.Width, mode), (int)Math.Round((double)v.Height, mode));
        public static RectInt32 Ceiling(RectDouble v) => new((int)Math.Ceiling((double)v.X), (int)Math.Ceiling((double)v.Y), (int)Math.Ceiling((double)v.Width), (int)Math.Ceiling((double)v.Height));
        public static RectInt32 Floor(RectDouble v) => new((int)Math.Floor((double)v.X), (int)Math.Floor((double)v.Y), (int)Math.Floor((double)v.Width), (int)Math.Floor((double)v.Height));
        public static RectInt32 Truncate(RectDouble v) => new((int)Math.Truncate((double)v.X), (int)Math.Truncate((double)v.Y), (int)Math.Truncate((double)v.Width), (int)Math.Truncate((double)v.Height));
        public static RectInt32 Round(RectDouble v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((int)Math.Round((double)v.X, mode), (int)Math.Round((double)v.Y, mode), (int)Math.Round((double)v.Width, mode), (int)Math.Round((double)v.Height, mode));
        public static RectInt32 LogicallyInfinite => new(int.MinValue / 2, int.MinValue / 2, int.MaxValue, int.MaxValue);
        public readonly bool IsLogicallyInfinite => this == LogicallyInfinite;
        public readonly bool Contains(RectDouble r) => ((RectDouble)this).Contains(r);
        public static bool operator ==(RectInt32 a, Rectangle b) => a == (RectInt32)b;
        public static bool operator !=(RectInt32 a, Rectangle b) => !(a == b);
        public static bool operator ==(Rectangle a, RectInt32 b) => b == a;
        public static bool operator !=(Rectangle a, RectInt32 b) => !(b == a);
    }
    public partial struct Point2Int64
    {
        public long X { readonly get; set; }
        public long Y { readonly get; set; }
        public Point2Int64(long x, long y) { X = x; Y = y; }
        public static object BoxedZero { get; } = default(Point2Int64);
        public readonly bool Equals(Point2Int64 o) => X == o.X && Y == o.Y;
        public override readonly bool Equals(object o) => o is Point2Int64 p && Equals(p);
        public static bool operator ==(Point2Int64 a, Point2Int64 b) => a.Equals(b);
        public static bool operator !=(Point2Int64 a, Point2Int64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Point2Int64 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Point2Int64 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Point2Int64 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Point2Int64 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(long.Parse(p[0], provider), long.Parse(p[1], provider)); }
        public static Point2Int64 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0;
        public readonly void Deconstruct(out long x, out long y) { x = X; y = Y; }
        public static implicit operator Point2Int64(Point2Int32 v) => new(v.X, v.Y);
        public static explicit operator Point2Int64(Point2Float v) => new((long)v.X, (long)v.Y);
        public static explicit operator Point2Int64(Point2Double v) => new((long)v.X, (long)v.Y);
        public static explicit operator Point2Int64(SizeInt64 s) => new(s.Width, s.Height);
        public static explicit operator Point2Int64(Vector2Int64 v) => new(v.X, v.Y);
        public static Point2Int64 operator +(Point2Int64 p, Vector2Int64 v) => new(p.X + v.X, p.Y + v.Y);
        public static Point2Int64 operator -(Point2Int64 p, Vector2Int64 v) => new(p.X - v.X, p.Y - v.Y);
        public static Vector2Int64 operator -(Point2Int64 a, Point2Int64 b) => new(a.X - b.X, a.Y - b.Y);
        public static Point2Int64 Offset(Point2Int64 p, long dx, long dy) => new(p.X + dx, p.Y + dy);
        public static Point2Int64 Offset(Point2Int64 p, Vector2Int64 v) => new(p.X + v.X, p.Y + v.Y);
        public void Offset(long dx, long dy) { X += dx; Y += dy; }
        public void Offset(Vector2Int64 v) { X += v.X; Y += v.Y; }
        public static Point2Int64 Add(Point2Int64 p, Vector2Int64 v) => p + v;
        public static Point2Int64 Subtract(Point2Int64 p, Vector2Int64 v) => p - v;
        public static Vector2Int64 Subtract(Point2Int64 a, Point2Int64 b) => a - b;
        public static Point2Int64 operator *(Point2Int64 p, long s) => new(p.X * s, p.Y * s);
        public static Point2Int64 operator *(long s, Point2Int64 p) => new(p.X * s, p.Y * s);
        public static Point2Int64 operator /(Point2Int64 p, long s) => new(p.X / s, p.Y / s);
        public static Point2Int64 operator *(Point2Int64 p, Vector2Int64 s) => new(p.X * s.X, p.Y * s.Y);
        public static Point2Int64 Scale(Point2Int64 p, long s) => new(p.X * s, p.Y * s);
        public static Point2Int64 Scale(Point2Int64 p, long x, long y) => new(p.X * x, p.Y * y);
        public static Point2Int64 Min(Point2Int64 a, Point2Int64 b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y));
        public static Point2Int64 Max(Point2Int64 a, Point2Int64 b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y));
    }
    public partial struct Vector2Int64
    {
        public long X { readonly get; set; }
        public long Y { readonly get; set; }
        public Vector2Int64(long x, long y) { X = x; Y = y; }
        public static object BoxedZero { get; } = default(Vector2Int64);
        public readonly bool Equals(Vector2Int64 o) => X == o.X && Y == o.Y;
        public override readonly bool Equals(object o) => o is Vector2Int64 p && Equals(p);
        public static bool operator ==(Vector2Int64 a, Vector2Int64 b) => a.Equals(b);
        public static bool operator !=(Vector2Int64 a, Vector2Int64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Vector2Int64 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Vector2Int64 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Vector2Int64 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Vector2Int64 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(long.Parse(p[0], provider), long.Parse(p[1], provider)); }
        public static Vector2Int64 Zero => default;
        public readonly bool IsZero => X == 0 && Y == 0;
        public readonly void Deconstruct(out long x, out long y) { x = X; y = Y; }
        public static implicit operator Vector2Int64(Vector2Int32 v) => new(v.X, v.Y);
        public static explicit operator Vector2Int64(Vector2Float v) => new((long)v.X, (long)v.Y);
        public static explicit operator Vector2Int64(Vector2Double v) => new((long)v.X, (long)v.Y);
        public static explicit operator Vector2Int64(SizeInt64 s) => new(s.Width, s.Height);
        public Vector2Int64(long xy) { X = Y = xy; }
        public static Vector2Int64 One => new(1, 1);
        public static Vector2Int64 UnitX => new(1, 0);
        public static Vector2Int64 UnitY => new(0, 1);
        public static explicit operator Vector2Int64(Point2Int64 p) => new(p.X, p.Y);
        public static Vector2Int64 operator +(Vector2Int64 a, Vector2Int64 b) => new(a.X + b.X, a.Y + b.Y);
        public static Vector2Int64 operator -(Vector2Int64 a, Vector2Int64 b) => new(a.X - b.X, a.Y - b.Y);
        public static Vector2Int64 operator -(Vector2Int64 a) => new(-a.X, -a.Y);
        public static Vector2Int64 operator *(Vector2Int64 a, Vector2Int64 b) => new(a.X * b.X, a.Y * b.Y);
        public static Vector2Int64 operator /(Vector2Int64 a, Vector2Int64 b) => new(a.X / b.X, a.Y / b.Y);
        public static Vector2Int64 operator *(Vector2Int64 a, long s) => new(a.X * s, a.Y * s);
        public static Vector2Int64 operator *(long s, Vector2Int64 a) => new(a.X * s, a.Y * s);
        public static Vector2Int64 operator /(Vector2Int64 a, long s) => new(a.X / s, a.Y / s);
        public static Vector2Int64 Add(Vector2Int64 a, Vector2Int64 b) => a + b;
        public static Vector2Int64 Subtract(Vector2Int64 a, Vector2Int64 b) => a - b;
        public static Vector2Int64 Multiply(Vector2Int64 a, long s) => a * s;
        public static Vector2Int64 Multiply(long s, Vector2Int64 a) => a * s;
        public static Vector2Int64 Multiply(Vector2Int64 a, Vector2Int64 b) => a * b;
        public static Vector2Int64 Divide(Vector2Int64 a, long s) => a / s;
        public static Vector2Int64 Negate(Vector2Int64 a) => -a;
        public void Negate() { X = -X; Y = -Y; }
        public static Vector2Int64 Scale(Vector2Int64 a, long s) => a * s;
        public static Vector2Int64 Scale(Vector2Int64 a, long x, long y) => new(a.X * x, a.Y * y);
        public static long Dot(Vector2Int64 a, Vector2Int64 b) => a.X * b.X + a.Y * b.Y;
        public static long CrossProduct(Vector2Int64 a, Vector2Int64 b) => a.X * b.Y - a.Y * b.X;
        public static long Determinant(Vector2Int64 a, Vector2Int64 b) => a.X * b.Y - a.Y * b.X;
        public static Vector2Int64 Min(Vector2Int64 a, Vector2Int64 b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y));
        public static Vector2Int64 Max(Vector2Int64 a, Vector2Int64 b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y));
    }
    public partial struct SizeInt64
    {
        public long Width { readonly get; set; }
        public long Height { readonly get; set; }
        public SizeInt64(long width, long height) { Width = width; Height = height; }
        public static object BoxedZero { get; } = default(SizeInt64);
        public readonly bool Equals(SizeInt64 o) => Width == o.Width && Height == o.Height;
        public override readonly bool Equals(object o) => o is SizeInt64 p && Equals(p);
        public static bool operator ==(SizeInt64 a, SizeInt64 b) => a.Equals(b);
        public static bool operator !=(SizeInt64 a, SizeInt64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(Width, Height);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", Width.ToString(format, provider), Height.ToString(format, provider));
        public static SizeInt64 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out SizeInt64 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out SizeInt64 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static SizeInt64 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(long.Parse(p[0], provider), long.Parse(p[1], provider)); }
        public static SizeInt64 Zero => default;
        public static SizeInt64 Empty => default;
        public readonly bool IsZero => Width == 0 && Height == 0;
        public readonly bool IsEmpty => Width == 0 || Height == 0;
        public readonly bool HasArea => Width > 0 && Height > 0;
        public readonly void Deconstruct(out long width, out long height) { width = Width; height = Height; }
        public readonly Int128 Area => (Int128)Width * Height;
        public static implicit operator SizeInt64(SizeInt32 s) => new(s.Width, s.Height);
        public static explicit operator SizeInt64(SizeFloat s) => new((long)s.Width, (long)s.Height);
        public static explicit operator SizeInt64(SizeDouble s) => new((long)s.Width, (long)s.Height);
        public static SizeInt64 operator +(SizeInt64 a, SizeInt64 b) => new(a.Width + b.Width, a.Height + b.Height);
        public static SizeInt64 operator -(SizeInt64 a, SizeInt64 b) => new(a.Width - b.Width, a.Height - b.Height);
        public static SizeInt64 operator *(SizeInt64 a, long s) => new(a.Width * s, a.Height * s);
        public static SizeInt64 operator *(long s, SizeInt64 a) => new(a.Width * s, a.Height * s);
        public static SizeInt64 operator /(SizeInt64 a, long s) => new(a.Width / s, a.Height / s);
        public static SizeInt64 operator *(SizeInt64 a, Vector2Int64 s) => new(a.Width * s.X, a.Height * s.Y);
        public static SizeInt64 Min(SizeInt64 a, SizeInt64 b) => new(Math.Min(a.Width, b.Width), Math.Min(a.Height, b.Height));
        public static SizeInt64 Max(SizeInt64 a, SizeInt64 b) => new(Math.Max(a.Width, b.Width), Math.Max(a.Height, b.Height));
        public static SizeInt64 Scale(SizeInt64 a, long s) => a * s;
        public static SizeInt64 Scale(SizeInt64 a, long x, long y) => new(a.Width * x, a.Height * y);
        public static explicit operator SizeInt64(Vector2Int64 v) => new(v.X, v.Y);
        public static explicit operator SizeInt64(Point2Int64 v) => new(v.X, v.Y);
    }
    public partial struct RectInt64
    {
        public long X { readonly get; set; }
        public long Y { readonly get; set; }
        public long Width { readonly get; set; }
        public long Height { readonly get; set; }
        public RectInt64(long x, long y, long width, long height) { X = x; Y = y; Width = width; Height = height; }
        public RectInt64(Point2Int64 location, SizeInt64 size) : this(location.X, location.Y, size.Width, size.Height) { }
        public RectInt64(Point2Int64 location, long width, long height) : this(location.X, location.Y, width, height) { }
        public RectInt64(long x, long y, SizeInt64 size) : this(x, y, size.Width, size.Height) { }
        public static object BoxedZero { get; } = default(RectInt64);
        public static RectInt64 LogicallyInfinite { get; } = new(long.MinValue / 2, long.MinValue / 2, long.MaxValue, long.MaxValue);
        public readonly bool IsLogicallyInfinite => Equals(LogicallyInfinite);
        public static implicit operator RectInt64(System.Drawing.Rectangle r) => new(r.X, r.Y, r.Width, r.Height);
        public static explicit operator System.Drawing.Rectangle(RectInt64 r) => new(checked((int)r.X), checked((int)r.Y), checked((int)r.Width), checked((int)r.Height));
        static RectInt64 Edges(double l, double t, double r, double b) => new((long)l, (long)t, (long)r - (long)l, (long)b - (long)t);
        public static RectInt64 Ceiling(RectDouble r) => Edges(Math.Ceiling(r.X), Math.Ceiling(r.Y), Math.Ceiling(r.X + r.Width), Math.Ceiling(r.Y + r.Height));
        public static RectInt64 Floor(RectDouble r) => Edges(Math.Floor(r.X), Math.Floor(r.Y), Math.Floor(r.X + r.Width), Math.Floor(r.Y + r.Height));
        public static RectInt64 Round(RectDouble r, MidpointRounding mode = MidpointRounding.AwayFromZero) => Edges(Math.Round(r.X, mode), Math.Round(r.Y, mode), Math.Round(r.X + r.Width, mode), Math.Round(r.Y + r.Height, mode));
        public static RectInt64 Truncate(RectDouble r) => Edges(Math.Truncate(r.X), Math.Truncate(r.Y), Math.Truncate(r.X + r.Width), Math.Truncate(r.Y + r.Height));
        public static RectInt64 Ceiling(RectFloat r) => Ceiling((RectDouble)r);
        public static RectInt64 Floor(RectFloat r) => Floor((RectDouble)r);
        public static RectInt64 Round(RectFloat r, MidpointRounding mode = MidpointRounding.AwayFromZero) => Round((RectDouble)r, mode);
        public static RectInt64 Truncate(RectFloat r) => Truncate((RectDouble)r);
        public readonly bool Equals(RectInt64 o) => X == o.X && Y == o.Y && Width == o.Width && Height == o.Height;
        public override readonly bool Equals(object o) => o is RectInt64 p && Equals(p);
        public static bool operator ==(RectInt64 a, RectInt64 b) => a.Equals(b);
        public static bool operator !=(RectInt64 a, RectInt64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Width, Height);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider), Width.ToString(format, provider), Height.ToString(format, provider));
        public static RectInt64 Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out RectInt64 result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out RectInt64 result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static RectInt64 Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 4) throw new FormatException(); return new(long.Parse(p[0], provider), long.Parse(p[1], provider), long.Parse(p[2], provider), long.Parse(p[3], provider)); }
        public static RectInt64 Zero => default;
        public readonly long Left => X;
        public readonly long Top => Y;
        public readonly long Right => X + Width;
        public readonly long Bottom => Y + Height;
        public readonly Int128 Area => (Int128)Width * Height;
        public readonly Point2Int64 TopLeft => new(X, Y);
        public readonly Point2Int64 TopRight => new(Right, Y);
        public readonly Point2Int64 BottomLeft => new(X, Bottom);
        public readonly Point2Int64 BottomRight => new(Right, Bottom);
        public Point2Int64 Location { readonly get => new(X, Y); set { X = value.X; Y = value.Y; } }
        public SizeInt64 Size { readonly get => new(Width, Height); set { Width = value.Width; Height = value.Height; } }
        public readonly bool HasArea => Width > 0 && Height > 0;
        public readonly bool IsZero => X == 0 && Y == 0 && Width == 0 && Height == 0;
        public readonly bool Contains(long x, long y) => x >= X && y >= Y && x < Right && y < Bottom;
        public readonly bool Contains(Point2Int64 p) => Contains(p.X, p.Y);
        public readonly bool Contains(RectInt64 r) => X <= r.X && Y <= r.Y && r.Right <= Right && r.Bottom <= Bottom;
        public readonly bool IntersectsWith(RectInt64 r) => r.X < Right && X < r.Right && r.Y < Bottom && Y < r.Bottom;
        public static RectInt64 FromEdges(long a, long b, long c, long d) => new(Math.Min(a, c), Math.Min(b, d), Math.Abs(c - a), Math.Abs(d - b));
        public static RectInt64 FromCorners(Point2Int64 a, Point2Int64 b) => FromEdges(a.X, a.Y, b.X, b.Y);
        public static RectInt64 Inflate(RectInt64 r, long dx, long dy) => new(r.X - dx, r.Y - dy, r.Width + 2 * dx, r.Height + 2 * dy);
        public static RectInt64 Inflate(RectInt64 r, long left, long top, long right, long bottom) => new(r.X - left, r.Y - top, r.Width + left + right, r.Height + top + bottom);
        public void Inflate(long dx, long dy) => this = Inflate(this, dx, dy);
        public static RectInt64 Offset(RectInt64 r, long dx, long dy) => new(r.X + dx, r.Y + dy, r.Width, r.Height);
        public static RectInt64 Offset(RectInt64 r, Point2Int64 d) => Offset(r, d.X, d.Y);
        public static RectInt64 Offset(RectInt64 r, Vector2Int64 d) => Offset(r, d.X, d.Y);
        public void Offset(long dx, long dy) { X += dx; Y += dy; }
        public void Offset(Point2Int64 d) => Offset(d.X, d.Y);
        public static RectInt64 Scale(RectInt64 r, long s) => Scale(r, s, s);
        public static RectInt64 Scale(RectInt64 r, long x, long y) => new(r.X * x, r.Y * y, r.Width * x, r.Height * y);
        public void Scale(long x, long y) => this = Scale(this, x, y);
        public void Intersect(RectInt64 r) => this = Intersect(this, r);
        public void Union(RectInt64 r) => this = Union(this, r);
        public static RectInt64 Empty => default;
        public readonly bool IsEmpty => Width == 0 || Height == 0;
        public static RectInt64 Union(RectInt64 a, RectInt64 b) { var x = Math.Min(a.X, b.X); var y = Math.Min(a.Y, b.Y); return new(x, y, Math.Max(a.Right, b.Right) - x, Math.Max(a.Bottom, b.Bottom) - y); }
        public static RectInt64 Intersect(RectInt64 a, RectInt64 b) { var x = Math.Max(a.X, b.X); var y = Math.Max(a.Y, b.Y); var r = Math.Min(a.Right, b.Right); var t = Math.Min(a.Bottom, b.Bottom); return r < x || t < y ? default : new(x, y, r - x, t - y); }
        public static implicit operator RectInt64(RectInt32 r) => new(r.X, r.Y, r.Width, r.Height);
        public static explicit operator RectInt64(RectFloat r) => new((long)r.X, (long)r.Y, (long)r.Width, (long)r.Height);
        public static explicit operator RectInt64(RectDouble r) => new((long)r.X, (long)r.Y, (long)r.Width, (long)r.Height);
    }
    public partial struct Point2Float
    {
        public static object BoxedZero { get; } = default(Point2Float);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Point2Float Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Point2Float result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Point2Float result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Point2Float Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(float.Parse(p[0], provider), float.Parse(p[1], provider)); }
        public readonly bool IsZero => X == 0 && Y == 0;
        public readonly void Deconstruct(out float x, out float y) { x = X; y = Y; }
        public readonly bool IsFinite => float.IsFinite(X) && float.IsFinite(Y);
        public readonly bool IsInteger => MathF.Floor(X) == X && MathF.Floor(Y) == Y;
        public static Point2Float NaN => new(float.NaN, float.NaN);
        public static Point2Float Abs(Point2Float v) => new(MathF.Abs(v.X), MathF.Abs(v.Y));
        public static Point2Float Round(Point2Float v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new(MathF.Round(v.X, mode), MathF.Round(v.Y, mode));
        public static Point2Float Ceiling(Point2Float v) => new(MathF.Ceiling(v.X), MathF.Ceiling(v.Y));
        public static Point2Float Floor(Point2Float v) => new(MathF.Floor(v.X), MathF.Floor(v.Y));
        public static Point2Float Truncate(Point2Float v) => new(MathF.Truncate(v.X), MathF.Truncate(v.Y));
        public static explicit operator Point2Float(SizeFloat s) => new(s.Width, s.Height);
        public static Point2Float Offset(Point2Float p, Vector2Float v) => new(p.X + v.X, p.Y + v.Y);
        public void Offset(float dx, float dy) { X += dx; Y += dy; }
        public void Offset(Vector2Float v) { X += v.X; Y += v.Y; }
        public static Point2Float Add(Point2Float p, Vector2Float v) => p + v;
        public static Point2Float Subtract(Point2Float p, Vector2Float v) => p - v;
        public static Vector2Float Subtract(Point2Float a, Point2Float b) => a - b;
        public static Point2Float operator *(Point2Float p, float s) => new(p.X * s, p.Y * s);
        public static Point2Float operator *(float s, Point2Float p) => new(p.X * s, p.Y * s);
        public static Point2Float operator /(Point2Float p, float s) => new(p.X / s, p.Y / s);
        public static Point2Float operator *(Point2Float p, Vector2Float s) => new(p.X * s.X, p.Y * s.Y);
        public static Point2Float Scale(Point2Float p, float s) => new(p.X * s, p.Y * s);
        public static Point2Float Scale(Point2Float p, float x, float y) => new(p.X * x, p.Y * y);
        public static Point2Float Min(Point2Float a, Point2Float b) => new(MathF.Min(a.X, b.X), MathF.Min(a.Y, b.Y));
        public static Point2Float Max(Point2Float a, Point2Float b) => new(MathF.Max(a.X, b.X), MathF.Max(a.Y, b.Y));
        public static float Distance(Point2Float a, Point2Float b) => (b - a).Length;
        public static Point2Float Lerp(Point2Float a, Point2Float b, float t) => new(a.X + (b.X - a.X) * t, a.Y + (b.Y - a.Y) * t);
        public static Point2Float Average(Point2Float a, Point2Float b) => new((a.X + b.X) / 2, (a.Y + b.Y) / 2);
        public static explicit operator Vector2(Point2Float p) => new(p.X, p.Y);
        public static explicit operator Point2Float(Vector2 p) => new(p.X, p.Y);
        public static explicit operator Point2Float(Vector2Double p) => new((float)p.X, (float)p.Y);
        public static explicit operator Point(Point2Float p) => new((int)p.X, (int)p.Y);
        public static explicit operator Point2Float(SizeInt32 p) => new(p.Width, p.Height);
    }
    public partial struct Vector2Float
    {
        public static object BoxedZero { get; } = default(Vector2Float);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Vector2Float Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Vector2Float result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Vector2Float result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Vector2Float Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(float.Parse(p[0], provider), float.Parse(p[1], provider)); }
        public readonly void Deconstruct(out float x, out float y) { x = X; y = Y; }
        public readonly bool IsInteger => MathF.Floor(X) == X && MathF.Floor(Y) == Y;
        public static Vector2Float NaN => new(float.NaN, float.NaN);
        public static Vector2Float Round(Vector2Float v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new(MathF.Round(v.X, mode), MathF.Round(v.Y, mode));
        public static Vector2Float Ceiling(Vector2Float v) => new(MathF.Ceiling(v.X), MathF.Ceiling(v.Y));
        public static Vector2Float Floor(Vector2Float v) => new(MathF.Floor(v.X), MathF.Floor(v.Y));
        public static Vector2Float Truncate(Vector2Float v) => new(MathF.Truncate(v.X), MathF.Truncate(v.Y));
        public static explicit operator Vector2Float(SizeFloat s) => new(s.Width, s.Height);
        public static Vector2Float UnitX => new(1, 0);
        public static Vector2Float UnitY => new(0, 1);
        public static Vector2Float operator /(Vector2Float a, Vector2Float b) => new(a.X / b.X, a.Y / b.Y);
        public static Vector2Float Add(Vector2Float a, Vector2Float b) => a + b;
        public static Vector2Float Subtract(Vector2Float a, Vector2Float b) => a - b;
        public static Vector2Float Multiply(Vector2Float a, float s) => a * s;
        public static Vector2Float Multiply(float s, Vector2Float a) => a * s;
        public static Vector2Float Multiply(Vector2Float a, Vector2Float b) => a * b;
        public static Vector2Float Divide(Vector2Float a, float s) => a / s;
        public void Negate() { X = -X; Y = -Y; }
        public static Vector2Float Scale(Vector2Float a, float s) => a * s;
        public static Vector2Float Scale(Vector2Float a, float x, float y) => new(a.X * x, a.Y * y);
        public static float Determinant(Vector2Float a, Vector2Float b) => a.X * b.Y - a.Y * b.X;
        public static Vector2Float Min(Vector2Float a, Vector2Float b) => new(MathF.Min(a.X, b.X), MathF.Min(a.Y, b.Y));
        public static Vector2Float Max(Vector2Float a, Vector2Float b) => new(MathF.Max(a.X, b.X), MathF.Max(a.Y, b.Y));
        public void Normalize() => this /= Length;
        public static Vector2Float NormalizeOrZeroCopy(Vector2Float v) => v.LengthSquared == 0 ? default : v / v.Length;
        public static Vector2Float Lerp(Vector2Float a, Vector2Float b, float t) => a + (b - a) * t;
        public static Vector2Float Reciprocal(Vector2Float v) => new(1 / v.X, 1 / v.Y);
        public static Vector2Float Rotate(Vector2Float v, float angle) { var r = angle * MathF.PI / 180; var (s, c) = MathF.SinCos(r); return new(v.X * c - v.Y * s, v.X * s + v.Y * c); }
        public static double AngleBetween(Vector2Float a, Vector2Float b) => Math.Atan2(CrossProduct(a, b), Dot(a, b)) * 180 / Math.PI;
    }
    public partial struct SizeFloat
    {
        public static object BoxedZero { get; } = default(SizeFloat);
        public readonly bool Equals(SizeFloat o) => Width == o.Width && Height == o.Height;
        public override readonly bool Equals(object o) => o is SizeFloat p && Equals(p);
        public static bool operator ==(SizeFloat a, SizeFloat b) => a.Equals(b);
        public static bool operator !=(SizeFloat a, SizeFloat b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(Width, Height);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", Width.ToString(format, provider), Height.ToString(format, provider));
        public static SizeFloat Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out SizeFloat result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out SizeFloat result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static SizeFloat Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(float.Parse(p[0], provider), float.Parse(p[1], provider)); }
        public static SizeFloat Zero => default;
        public static SizeFloat Empty => default;
        public readonly bool IsZero => Width == 0 && Height == 0;
        public readonly bool IsEmpty => Width == 0 || Height == 0;
        public readonly bool HasArea => Width > 0 && Height > 0;
        public readonly void Deconstruct(out float width, out float height) { width = Width; height = Height; }
        public readonly float Area => Width * Height;
        public readonly bool IsFinite => float.IsFinite(Width) && float.IsFinite(Height);
        public readonly bool IsInteger => MathF.Floor(Width) == Width && MathF.Floor(Height) == Height;
        public static explicit operator SizeFloat(SizeDouble s) => new((float)s.Width, (float)s.Height);
        public static SizeFloat operator +(SizeFloat a, SizeFloat b) => new(a.Width + b.Width, a.Height + b.Height);
        public static SizeFloat operator -(SizeFloat a, SizeFloat b) => new(a.Width - b.Width, a.Height - b.Height);
        public static SizeFloat operator *(SizeFloat a, float s) => new(a.Width * s, a.Height * s);
        public static SizeFloat operator *(float s, SizeFloat a) => new(a.Width * s, a.Height * s);
        public static SizeFloat operator /(SizeFloat a, float s) => new(a.Width / s, a.Height / s);
        public static SizeFloat operator *(SizeFloat a, Vector2Float s) => new(a.Width * s.X, a.Height * s.Y);
        public static SizeFloat Min(SizeFloat a, SizeFloat b) => new(MathF.Min(a.Width, b.Width), MathF.Min(a.Height, b.Height));
        public static SizeFloat Max(SizeFloat a, SizeFloat b) => new(MathF.Max(a.Width, b.Width), MathF.Max(a.Height, b.Height));
        public static SizeFloat Scale(SizeFloat a, float s) => a * s;
        public static SizeFloat Scale(SizeFloat a, float x, float y) => new(a.Width * x, a.Height * y);
        public static explicit operator SizeFloat(Vector2Float v) => new(v.X, v.Y);
        public static explicit operator SizeFloat(Point2Float v) => new(v.X, v.Y);
        public static SizeFloat Round(SizeFloat v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new(MathF.Round(v.Width, mode), MathF.Round(v.Height, mode));
        public static SizeFloat Ceiling(SizeFloat v) => new(MathF.Ceiling(v.Width), MathF.Ceiling(v.Height));
        public static SizeFloat Floor(SizeFloat v) => new(MathF.Floor(v.Width), MathF.Floor(v.Height));
        public static SizeFloat Truncate(SizeFloat v) => new(MathF.Truncate(v.Width), MathF.Truncate(v.Height));
        public static SizeFloat Infinite => new(float.PositiveInfinity, float.PositiveInfinity);
        public static SizeFloat NaN => new(float.NaN, float.NaN);
        public static implicit operator SizeFloat(Size s) => new(s.Width, s.Height);
        public static explicit operator Vector2(SizeFloat s) => new(s.Width, s.Height);
        public static explicit operator SizeFloat(Vector2 s) => new(s.X, s.Y);
        public static explicit operator Size(SizeFloat s) => new((int)s.Width, (int)s.Height);
    }
    public partial struct RectFloat
    {
        public RectFloat(Point2Float location, SizeFloat size) : this(location.X, location.Y, size.Width, size.Height) { }
        public RectFloat(Point2Float location, float width, float height) : this(location.X, location.Y, width, height) { }
        public RectFloat(float x, float y, SizeFloat size) : this(x, y, size.Width, size.Height) { }
        public static object BoxedZero { get; } = default(RectFloat);
        public static bool operator ==(RectFloat a, RectFloat b) => a.Equals(b);
        public static bool operator !=(RectFloat a, RectFloat b) => !a.Equals(b);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider), Width.ToString(format, provider), Height.ToString(format, provider));
        public static RectFloat Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out RectFloat result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out RectFloat result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static RectFloat Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 4) throw new FormatException(); return new(float.Parse(p[0], provider), float.Parse(p[1], provider), float.Parse(p[2], provider), float.Parse(p[3], provider)); }
        public static RectFloat Zero => default;
        public readonly float Area => Width * Height;
        public readonly Point2Float TopLeft => new(X, Y);
        public readonly Point2Float TopRight => new(Right, Y);
        public readonly Point2Float BottomLeft => new(X, Bottom);
        public readonly Point2Float BottomRight => new(Right, Bottom);
        public Point2Float Location { readonly get => new(X, Y); set { X = value.X; Y = value.Y; } }
        public SizeFloat Size { readonly get => new(Width, Height); set { Width = value.Width; Height = value.Height; } }
        public readonly bool HasArea => Width > 0 && Height > 0;
        public readonly bool IsZero => X == 0 && Y == 0 && Width == 0 && Height == 0;
        public readonly bool Contains(float x, float y) => x >= X && y >= Y && x < Right && y < Bottom;
        public readonly bool Contains(Point2Float p) => Contains(p.X, p.Y);
        public readonly bool Contains(RectFloat r) => X <= r.X && Y <= r.Y && r.Right <= Right && r.Bottom <= Bottom;
        public readonly bool IntersectsWith(RectFloat r) => r.X < Right && X < r.Right && r.Y < Bottom && Y < r.Bottom;
        public static RectFloat FromEdges(float a, float b, float c, float d) => new(MathF.Min(a, c), MathF.Min(b, d), MathF.Abs(c - a), MathF.Abs(d - b));
        public static RectFloat FromCorners(Point2Float a, Point2Float b) => FromEdges(a.X, a.Y, b.X, b.Y);
        public static RectFloat Inflate(RectFloat r, float dx, float dy) => new(r.X - dx, r.Y - dy, r.Width + 2 * dx, r.Height + 2 * dy);
        public static RectFloat Inflate(RectFloat r, float left, float top, float right, float bottom) => new(r.X - left, r.Y - top, r.Width + left + right, r.Height + top + bottom);
        public void Inflate(float dx, float dy) => this = Inflate(this, dx, dy);
        public static RectFloat Offset(RectFloat r, float dx, float dy) => new(r.X + dx, r.Y + dy, r.Width, r.Height);
        public static RectFloat Offset(RectFloat r, Point2Float d) => Offset(r, d.X, d.Y);
        public static RectFloat Offset(RectFloat r, Vector2Float d) => Offset(r, d.X, d.Y);
        public void Offset(float dx, float dy) { X += dx; Y += dy; }
        public void Offset(Point2Float d) => Offset(d.X, d.Y);
        public static RectFloat Scale(RectFloat r, float s) => Scale(r, s, s);
        public static RectFloat Scale(RectFloat r, float x, float y) => new(r.X * x, r.Y * y, r.Width * x, r.Height * y);
        public void Scale(float x, float y) => this = Scale(this, x, y);
        public void Intersect(RectFloat r) => this = Intersect(this, r);
        public void Union(RectFloat r) => this = Union(this, r);
        public static RectFloat Empty => new(float.PositiveInfinity, float.PositiveInfinity, float.NegativeInfinity, float.NegativeInfinity);
        public readonly bool IsEmpty => Width < 0;
        public static RectFloat Infinite => new(float.NegativeInfinity, float.NegativeInfinity, float.PositiveInfinity, float.PositiveInfinity);
        public readonly bool IsInfinite => this == Infinite;
        public readonly bool IsFinite => float.IsFinite(X) && float.IsFinite(Y) && float.IsFinite(Width) && float.IsFinite(Height);
        public readonly bool IsInteger => MathF.Floor(X) == X && MathF.Floor(Y) == Y && MathF.Floor(Width) == Width && MathF.Floor(Height) == Height;
        public readonly Point2Float Center => new(X + Width / 2, Y + Height / 2);
        public static RectFloat FromCenter(float x, float y, float width, float height) => new(x - width / 2, y - height / 2, width, height);
        public static RectFloat FromCenter(Point2Float c, float width, float height) => FromCenter(c.X, c.Y, width, height);
        public static RectFloat FromCenter(Point2Float c, SizeFloat size) => FromCenter(c.X, c.Y, size.Width, size.Height);
        public static RectFloat FromCenter(Point2Float c, float edge) => FromCenter(c.X, c.Y, edge, edge);
        public static RectFloat FromCenter(float x, float y, float edge) => FromCenter(x, y, edge, edge);
        public readonly RectInt32 Int32Bound => GetInt32Bound(0);
        public readonly RectInt32 GetFiniteInt32Bound(float epsilon) => GetInt32Bound(epsilon);
        public readonly RectInt32 GetInt32Bound(float epsilon) { if (IsEmpty) return default; static int To(double v) => v <= int.MinValue / 2 ? int.MinValue / 2 : v >= int.MaxValue / 2 ? int.MaxValue / 2 : (int)v; int l = To(Math.Floor((double)X + epsilon)), t = To(Math.Floor((double)Y + epsilon)), r = To(Math.Ceiling((double)(X + Width) - epsilon)), b = To(Math.Ceiling((double)(Y + Height) - epsilon)); if (float.IsInfinity((float)Width)) r = To(double.MaxValue); if (float.IsInfinity((float)Height)) b = To(double.MaxValue); return new(l, t, Math.Max(0, r - l), Math.Max(0, b - t)); }
        public static RectFloat Union(RectFloat a, RectFloat b) { if (a.IsEmpty) return b; if (b.IsEmpty) return a; var x = MathF.Min(a.X, b.X); var y = MathF.Min(a.Y, b.Y); return new(x, y, MathF.Max(a.Right, b.Right) - x, MathF.Max(a.Bottom, b.Bottom) - y); }
        public static RectFloat Intersect(RectFloat a, RectFloat b) { if (a.IsInfinite) return b; if (b.IsInfinite) return a; var x = MathF.Max(a.X, b.X); var y = MathF.Max(a.Y, b.Y); var r = MathF.Min(a.Right, b.Right); var t = MathF.Min(a.Bottom, b.Bottom); return r < x || t < y ? Empty : new(x, y, r - x, t - y); }
        public static explicit operator RectFloat(RectDouble r) => new((float)r.X, (float)r.Y, (float)r.Width, (float)r.Height);
        public static bool operator ==(RectFloat a, RectangleF b) => a == (RectFloat)b;
        public static bool operator !=(RectFloat a, RectangleF b) => !(a == b);
        public static bool operator ==(RectangleF a, RectFloat b) => b == a;
        public static bool operator !=(RectangleF a, RectFloat b) => !(b == a);
    }
    public partial struct Point2Double
    {
        public static object BoxedZero { get; } = default(Point2Double);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Point2Double Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Point2Double result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Point2Double result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Point2Double Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(double.Parse(p[0], provider), double.Parse(p[1], provider)); }
        public readonly bool IsZero => X == 0 && Y == 0;
        public readonly void Deconstruct(out double x, out double y) { x = X; y = Y; }
        public readonly bool IsFinite => double.IsFinite(X) && double.IsFinite(Y);
        public readonly bool IsInteger => Math.Floor(X) == X && Math.Floor(Y) == Y;
        public static Point2Double NaN => new(double.NaN, double.NaN);
        public static Point2Double Abs(Point2Double v) => new(Math.Abs(v.X), Math.Abs(v.Y));
        public static Point2Double Round(Point2Double v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new(Math.Round(v.X, mode), Math.Round(v.Y, mode));
        public static Point2Double Ceiling(Point2Double v) => new(Math.Ceiling(v.X), Math.Ceiling(v.Y));
        public static Point2Double Floor(Point2Double v) => new(Math.Floor(v.X), Math.Floor(v.Y));
        public static Point2Double Truncate(Point2Double v) => new(Math.Truncate(v.X), Math.Truncate(v.Y));
        public static explicit operator Point2Double(SizeDouble s) => new(s.Width, s.Height);
        public static Point2Double Offset(Point2Double p, Vector2Double v) => new(p.X + v.X, p.Y + v.Y);
        public void Offset(double dx, double dy) { X += dx; Y += dy; }
        public void Offset(Vector2Double v) { X += v.X; Y += v.Y; }
        public static Point2Double Add(Point2Double p, Vector2Double v) => p + v;
        public static Point2Double Subtract(Point2Double p, Vector2Double v) => p - v;
        public static Vector2Double Subtract(Point2Double a, Point2Double b) => a - b;
        public static Point2Double operator *(Point2Double p, double s) => new(p.X * s, p.Y * s);
        public static Point2Double operator *(double s, Point2Double p) => new(p.X * s, p.Y * s);
        public static Point2Double operator /(Point2Double p, double s) => new(p.X / s, p.Y / s);
        public static Point2Double operator *(Point2Double p, Vector2Double s) => new(p.X * s.X, p.Y * s.Y);
        public static Point2Double Scale(Point2Double p, double s) => new(p.X * s, p.Y * s);
        public static Point2Double Scale(Point2Double p, double x, double y) => new(p.X * x, p.Y * y);
        public static Point2Double Min(Point2Double a, Point2Double b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y));
        public static Point2Double Max(Point2Double a, Point2Double b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y));
        public static double Distance(Point2Double a, Point2Double b) => (b - a).Length;
        public static Point2Double Lerp(Point2Double a, Point2Double b, double t) => new(a.X + (b.X - a.X) * t, a.Y + (b.Y - a.Y) * t);
        public static Point2Double Average(Point2Double a, Point2Double b) => new((a.X + b.X) / 2, (a.Y + b.Y) / 2);
        public static explicit operator Vector2(Point2Double p) => new((float)p.X, (float)p.Y);
        public static explicit operator Point2Double(Vector2 p) => new(p.X, p.Y);
        public static explicit operator Point2Double(SizeInt32 p) => new(p.Width, p.Height);
    }
    public partial struct Vector2Double
    {
        public static object BoxedZero { get; } = default(Vector2Double);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider));
        public static Vector2Double Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Vector2Double result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Vector2Double result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Vector2Double Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(double.Parse(p[0], provider), double.Parse(p[1], provider)); }
        public readonly void Deconstruct(out double x, out double y) { x = X; y = Y; }
        public readonly bool IsInteger => Math.Floor(X) == X && Math.Floor(Y) == Y;
        public static Vector2Double NaN => new(double.NaN, double.NaN);
        public static Vector2Double Round(Vector2Double v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new(Math.Round(v.X, mode), Math.Round(v.Y, mode));
        public static Vector2Double Ceiling(Vector2Double v) => new(Math.Ceiling(v.X), Math.Ceiling(v.Y));
        public static Vector2Double Floor(Vector2Double v) => new(Math.Floor(v.X), Math.Floor(v.Y));
        public static Vector2Double Truncate(Vector2Double v) => new(Math.Truncate(v.X), Math.Truncate(v.Y));
        public static explicit operator Vector2Double(SizeDouble s) => new(s.Width, s.Height);
        public static Vector2Double UnitX => new(1, 0);
        public static Vector2Double UnitY => new(0, 1);
        public static Vector2Double operator /(Vector2Double a, Vector2Double b) => new(a.X / b.X, a.Y / b.Y);
        public static Vector2Double Add(Vector2Double a, Vector2Double b) => a + b;
        public static Vector2Double Subtract(Vector2Double a, Vector2Double b) => a - b;
        public static Vector2Double Multiply(Vector2Double a, double s) => a * s;
        public static Vector2Double Multiply(double s, Vector2Double a) => a * s;
        public static Vector2Double Multiply(Vector2Double a, Vector2Double b) => a * b;
        public static Vector2Double Divide(Vector2Double a, double s) => a / s;
        public void Negate() { X = -X; Y = -Y; }
        public static Vector2Double Scale(Vector2Double a, double s) => a * s;
        public static Vector2Double Scale(Vector2Double a, double x, double y) => new(a.X * x, a.Y * y);
        public static double Determinant(Vector2Double a, Vector2Double b) => a.X * b.Y - a.Y * b.X;
        public static Vector2Double Min(Vector2Double a, Vector2Double b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y));
        public static Vector2Double Max(Vector2Double a, Vector2Double b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y));
        public void Normalize() => this /= Length;
        public static Vector2Double NormalizeOrZeroCopy(Vector2Double v) => v.LengthSquared == 0 ? default : v / v.Length;
        public static Vector2Double Lerp(Vector2Double a, Vector2Double b, double t) => a + (b - a) * t;
        public static Vector2Double Reciprocal(Vector2Double v) => new(1 / v.X, 1 / v.Y);
        public static Vector2Double Rotate(Vector2Double v, double angle) { var r = angle * Math.PI / 180; var (s, c) = Math.SinCos(r); return new(v.X * c - v.Y * s, v.X * s + v.Y * c); }
        public static double AngleBetween(Vector2Double a, Vector2Double b) => Math.Atan2(CrossProduct(a, b), Dot(a, b)) * 180 / Math.PI;
    }
    public partial struct SizeDouble
    {
        public static object BoxedZero { get; } = default(SizeDouble);
        public readonly bool Equals(SizeDouble o) => Width == o.Width && Height == o.Height;
        public override readonly bool Equals(object o) => o is SizeDouble p && Equals(p);
        public static bool operator ==(SizeDouble a, SizeDouble b) => a.Equals(b);
        public static bool operator !=(SizeDouble a, SizeDouble b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(Width, Height);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", Width.ToString(format, provider), Height.ToString(format, provider));
        public static SizeDouble Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out SizeDouble result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out SizeDouble result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static SizeDouble Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 2) throw new FormatException(); return new(double.Parse(p[0], provider), double.Parse(p[1], provider)); }
        public static SizeDouble Zero => default;
        public static SizeDouble Empty => default;
        public readonly bool IsZero => Width == 0 && Height == 0;
        public readonly bool IsEmpty => Width == 0 || Height == 0;
        public readonly bool HasArea => Width > 0 && Height > 0;
        public readonly void Deconstruct(out double width, out double height) { width = Width; height = Height; }
        public readonly double Area => Width * Height;
        public readonly bool IsFinite => double.IsFinite(Width) && double.IsFinite(Height);
        public readonly bool IsInteger => Math.Floor(Width) == Width && Math.Floor(Height) == Height;
        public static implicit operator SizeDouble(SizeFloat s) => new(s.Width, s.Height);
        public static SizeDouble operator +(SizeDouble a, SizeDouble b) => new(a.Width + b.Width, a.Height + b.Height);
        public static SizeDouble operator -(SizeDouble a, SizeDouble b) => new(a.Width - b.Width, a.Height - b.Height);
        public static SizeDouble operator *(SizeDouble a, double s) => new(a.Width * s, a.Height * s);
        public static SizeDouble operator *(double s, SizeDouble a) => new(a.Width * s, a.Height * s);
        public static SizeDouble operator /(SizeDouble a, double s) => new(a.Width / s, a.Height / s);
        public static SizeDouble operator *(SizeDouble a, Vector2Double s) => new(a.Width * s.X, a.Height * s.Y);
        public static SizeDouble Min(SizeDouble a, SizeDouble b) => new(Math.Min(a.Width, b.Width), Math.Min(a.Height, b.Height));
        public static SizeDouble Max(SizeDouble a, SizeDouble b) => new(Math.Max(a.Width, b.Width), Math.Max(a.Height, b.Height));
        public static SizeDouble Scale(SizeDouble a, double s) => a * s;
        public static SizeDouble Scale(SizeDouble a, double x, double y) => new(a.Width * x, a.Height * y);
        public static explicit operator SizeDouble(Vector2Double v) => new(v.X, v.Y);
        public static explicit operator SizeDouble(Point2Double v) => new(v.X, v.Y);
        public static SizeDouble Round(SizeDouble v, MidpointRounding mode = MidpointRounding.AwayFromZero) => new(Math.Round(v.Width, mode), Math.Round(v.Height, mode));
        public static SizeDouble Ceiling(SizeDouble v) => new(Math.Ceiling(v.Width), Math.Ceiling(v.Height));
        public static SizeDouble Floor(SizeDouble v) => new(Math.Floor(v.Width), Math.Floor(v.Height));
        public static SizeDouble Truncate(SizeDouble v) => new(Math.Truncate(v.Width), Math.Truncate(v.Height));
        public static SizeDouble Infinite => new(double.PositiveInfinity, double.PositiveInfinity);
        public static SizeDouble NaN => new(double.NaN, double.NaN);
        public static implicit operator SizeDouble(Size s) => new(s.Width, s.Height);
        public static implicit operator SizeDouble(SizeF s) => new(s.Width, s.Height);
        public static explicit operator Size(SizeDouble s) => new((int)s.Width, (int)s.Height);
        public static explicit operator SizeF(SizeDouble s) => new((float)s.Width, (float)s.Height);
    }
    public partial struct RectDouble
    {
        public RectDouble(Point2Double location, SizeDouble size) : this(location.X, location.Y, size.Width, size.Height) { }
        public RectDouble(Point2Double location, double width, double height) : this(location.X, location.Y, width, height) { }
        public RectDouble(double x, double y, SizeDouble size) : this(x, y, size.Width, size.Height) { }
        public static object BoxedZero { get; } = default(RectDouble);
        public static bool operator ==(RectDouble a, RectDouble b) => a.Equals(b);
        public static bool operator !=(RectDouble a, RectDouble b) => !a.Equals(b);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider), Width.ToString(format, provider), Height.ToString(format, provider));
        public static RectDouble Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out RectDouble result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out RectDouble result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static RectDouble Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 4) throw new FormatException(); return new(double.Parse(p[0], provider), double.Parse(p[1], provider), double.Parse(p[2], provider), double.Parse(p[3], provider)); }
        public static RectDouble Zero => default;
        public readonly double Area => Width * Height;
        public readonly Point2Double TopLeft => new(X, Y);
        public readonly Point2Double TopRight => new(Right, Y);
        public readonly Point2Double BottomLeft => new(X, Bottom);
        public readonly Point2Double BottomRight => new(Right, Bottom);
        public Point2Double Location { readonly get => new(X, Y); set { X = value.X; Y = value.Y; } }
        public SizeDouble Size { readonly get => new(Width, Height); set { Width = value.Width; Height = value.Height; } }
        public readonly bool HasArea => Width > 0 && Height > 0;
        public readonly bool IsZero => X == 0 && Y == 0 && Width == 0 && Height == 0;
        public readonly bool Contains(double x, double y) => x >= X && y >= Y && x < Right && y < Bottom;
        public readonly bool Contains(Point2Double p) => Contains(p.X, p.Y);
        public readonly bool Contains(RectDouble r) => X <= r.X && Y <= r.Y && r.Right <= Right && r.Bottom <= Bottom;
        public readonly bool IntersectsWith(RectDouble r) => r.X < Right && X < r.Right && r.Y < Bottom && Y < r.Bottom;
        public static RectDouble FromEdges(double a, double b, double c, double d) => new(Math.Min(a, c), Math.Min(b, d), Math.Abs(c - a), Math.Abs(d - b));
        public static RectDouble FromCorners(Point2Double a, Point2Double b) => FromEdges(a.X, a.Y, b.X, b.Y);
        public static RectDouble Inflate(RectDouble r, double dx, double dy) => new(r.X - dx, r.Y - dy, r.Width + 2 * dx, r.Height + 2 * dy);
        public static RectDouble Inflate(RectDouble r, double left, double top, double right, double bottom) => new(r.X - left, r.Y - top, r.Width + left + right, r.Height + top + bottom);
        public void Inflate(double dx, double dy) => this = Inflate(this, dx, dy);
        public static RectDouble Offset(RectDouble r, double dx, double dy) => new(r.X + dx, r.Y + dy, r.Width, r.Height);
        public static RectDouble Offset(RectDouble r, Point2Double d) => Offset(r, d.X, d.Y);
        public static RectDouble Offset(RectDouble r, Vector2Double d) => Offset(r, d.X, d.Y);
        public void Offset(double dx, double dy) { X += dx; Y += dy; }
        public void Offset(Point2Double d) => Offset(d.X, d.Y);
        public static RectDouble Scale(RectDouble r, double s) => Scale(r, s, s);
        public static RectDouble Scale(RectDouble r, double x, double y) => new(r.X * x, r.Y * y, r.Width * x, r.Height * y);
        public void Scale(double x, double y) => this = Scale(this, x, y);
        public void Intersect(RectDouble r) => this = Intersect(this, r);
        public void Union(RectDouble r) => this = Union(this, r);
        public static RectDouble Empty => new(double.PositiveInfinity, double.PositiveInfinity, double.NegativeInfinity, double.NegativeInfinity);
        public readonly bool IsEmpty => Width < 0;
        public static RectDouble Infinite => new(double.NegativeInfinity, double.NegativeInfinity, double.PositiveInfinity, double.PositiveInfinity);
        public readonly bool IsInfinite => this == Infinite;
        public readonly bool IsFinite => double.IsFinite(X) && double.IsFinite(Y) && double.IsFinite(Width) && double.IsFinite(Height);
        public readonly bool IsInteger => Math.Floor(X) == X && Math.Floor(Y) == Y && Math.Floor(Width) == Width && Math.Floor(Height) == Height;
        public readonly Point2Double Center => new(X + Width / 2, Y + Height / 2);
        public static RectDouble FromCenter(double x, double y, double width, double height) => new(x - width / 2, y - height / 2, width, height);
        public static RectDouble FromCenter(Point2Double c, double width, double height) => FromCenter(c.X, c.Y, width, height);
        public static RectDouble FromCenter(Point2Double c, SizeDouble size) => FromCenter(c.X, c.Y, size.Width, size.Height);
        public static RectDouble FromCenter(Point2Double c, double edge) => FromCenter(c.X, c.Y, edge, edge);
        public static RectDouble FromCenter(double x, double y, double edge) => FromCenter(x, y, edge, edge);
        public readonly RectInt32 Int32Bound => GetInt32Bound(0);
        public readonly RectInt32 GetFiniteInt32Bound(double epsilon) => GetInt32Bound(epsilon);
        public readonly RectInt32 GetInt32Bound(double epsilon) { if (IsEmpty) return default; static int To(double v) => v <= int.MinValue / 2 ? int.MinValue / 2 : v >= int.MaxValue / 2 ? int.MaxValue / 2 : (int)v; int l = To(Math.Floor((double)X + epsilon)), t = To(Math.Floor((double)Y + epsilon)), r = To(Math.Ceiling((double)(X + Width) - epsilon)), b = To(Math.Ceiling((double)(Y + Height) - epsilon)); if (float.IsInfinity((float)Width)) r = To(double.MaxValue); if (float.IsInfinity((float)Height)) b = To(double.MaxValue); return new(l, t, Math.Max(0, r - l), Math.Max(0, b - t)); }
        public static RectDouble Union(RectDouble a, RectDouble b) { if (a.IsEmpty) return b; if (b.IsEmpty) return a; var x = Math.Min(a.X, b.X); var y = Math.Min(a.Y, b.Y); return new(x, y, Math.Max(a.Right, b.Right) - x, Math.Max(a.Bottom, b.Bottom) - y); }
        public static RectDouble Intersect(RectDouble a, RectDouble b) { if (a.IsInfinite) return b; if (b.IsInfinite) return a; var x = Math.Max(a.X, b.X); var y = Math.Max(a.Y, b.Y); var r = Math.Min(a.Right, b.Right); var t = Math.Min(a.Bottom, b.Bottom); return r < x || t < y ? Empty : new(x, y, r - x, t - y); }
        public static implicit operator RectDouble(RectFloat r) => new(r.X, r.Y, r.Width, r.Height);
    }
    public partial struct Vector3Float
    {
        public float X { readonly get; set; }
        public float Y { readonly get; set; }
        public float Z { readonly get; set; }
        public Vector3Float(float x, float y, float z) { X = x; Y = y; Z = z; }
        public Vector3Float(float all) { X = all; Y = all; Z = all; }
        public static object BoxedZero { get; } = default(Vector3Float);
        public readonly bool Equals(Vector3Float o) => X == o.X && Y == o.Y && Z == o.Z;
        public override readonly bool Equals(object o) => o is Vector3Float p && Equals(p);
        public static bool operator ==(Vector3Float a, Vector3Float b) => a.Equals(b);
        public static bool operator !=(Vector3Float a, Vector3Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider), Z.ToString(format, provider));
        public static Vector3Float Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Vector3Float result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Vector3Float result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Vector3Float Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 3) throw new FormatException(); return new(float.Parse(p[0], provider), float.Parse(p[1], provider), float.Parse(p[2], provider)); }
        public static Vector3Float Zero => default;
        public static Vector3Float One => new(1);
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public readonly bool IsFinite => float.IsFinite(X) && float.IsFinite(Y) && float.IsFinite(Z);
        public readonly float LengthSquared => X * X + Y * Y + Z * Z;
        public readonly float Length => MathF.Sqrt(LengthSquared);
        public static Vector3Float operator +(Vector3Float a, Vector3Float b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static Vector3Float operator -(Vector3Float a, Vector3Float b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static Vector3Float operator *(Vector3Float a, Vector3Float b) => new(a.X * b.X, a.Y * b.Y, a.Z * b.Z);
        public static Vector3Float operator /(Vector3Float a, Vector3Float b) => new(a.X / b.X, a.Y / b.Y, a.Z / b.Z);
        public static Vector3Float operator -(Vector3Float a) => new(-a.X, -a.Y, -a.Z);
        public static Vector3Float operator *(Vector3Float a, float s) => new(a.X * s, a.Y * s, a.Z * s);
        public static Vector3Float operator *(float s, Vector3Float a) => a * s;
        public static Vector3Float operator /(Vector3Float a, float s) => new(a.X / s, a.Y / s, a.Z / s);
        public static float Dot(Vector3Float a, Vector3Float b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;
        public static Vector3Float Normalize(Vector3Float v) => v / v.Length;
        public static Vector3Float Abs(Vector3Float v) => new(MathF.Abs(v.X), MathF.Abs(v.Y), MathF.Abs(v.Z));
        public static Vector3Float Lerp(Vector3Float a, Vector3Float b, float t) => a + (b - a) * t;
        public static Vector3Float Min(Vector3Float a, Vector3Float b) => new(MathF.Min(a.X, b.X), MathF.Min(a.Y, b.Y), MathF.Min(a.Z, b.Z));
        public static Vector3Float Max(Vector3Float a, Vector3Float b) => new(MathF.Max(a.X, b.X), MathF.Max(a.Y, b.Y), MathF.Max(a.Z, b.Z));
        public static Vector3Float CrossProduct(Vector3Float a, Vector3Float b) => new(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X);
        public Vector3Float(Vector2Float xy, float z) : this(xy.X, xy.Y, z) { }
        public readonly Vector2Float XY => new(X, Y);
        public static implicit operator Vector3(Vector3Float v) => new(v.X, v.Y, v.Z);
        public static implicit operator Vector3Float(Vector3 v) => new(v.X, v.Y, v.Z);
        public static explicit operator Vector3Float(Vector3Double v) => new((float)v.X, (float)v.Y, (float)v.Z);
    }
    public partial struct Vector4Float
    {
        public float X { readonly get; set; }
        public float Y { readonly get; set; }
        public float Z { readonly get; set; }
        public float W { readonly get; set; }
        public Vector4Float(float x, float y, float z, float w) { X = x; Y = y; Z = z; W = w; }
        public Vector4Float(Vector2Float xy, float z, float w) : this(xy.X, xy.Y, z, w) { }
        public Vector4Float(float all) { X = all; Y = all; Z = all; W = all; }
        public static object BoxedZero { get; } = default(Vector4Float);
        public readonly bool Equals(Vector4Float o) => X == o.X && Y == o.Y && Z == o.Z && W == o.W;
        public override readonly bool Equals(object o) => o is Vector4Float p && Equals(p);
        public static bool operator ==(Vector4Float a, Vector4Float b) => a.Equals(b);
        public static bool operator !=(Vector4Float a, Vector4Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(X, Y, Z, W);
        public override readonly string ToString() => ToString(null, null);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider), Z.ToString(format, provider), W.ToString(format, provider));
        public static Vector4Float Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Vector4Float result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Vector4Float result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Vector4Float Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 4) throw new FormatException(); return new(float.Parse(p[0], provider), float.Parse(p[1], provider), float.Parse(p[2], provider), float.Parse(p[3], provider)); }
        public static Vector4Float Zero => default;
        public static Vector4Float One => new(1);
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0 && W == 0;
        public readonly bool IsFinite => float.IsFinite(X) && float.IsFinite(Y) && float.IsFinite(Z) && float.IsFinite(W);
        public readonly float LengthSquared => X * X + Y * Y + Z * Z + W * W;
        public readonly float Length => MathF.Sqrt(LengthSquared);
        public static Vector4Float operator +(Vector4Float a, Vector4Float b) => new(a.X + b.X, a.Y + b.Y, a.Z + b.Z, a.W + b.W);
        public static Vector4Float operator -(Vector4Float a, Vector4Float b) => new(a.X - b.X, a.Y - b.Y, a.Z - b.Z, a.W - b.W);
        public static Vector4Float operator *(Vector4Float a, Vector4Float b) => new(a.X * b.X, a.Y * b.Y, a.Z * b.Z, a.W * b.W);
        public static Vector4Float operator /(Vector4Float a, Vector4Float b) => new(a.X / b.X, a.Y / b.Y, a.Z / b.Z, a.W / b.W);
        public static Vector4Float operator -(Vector4Float a) => new(-a.X, -a.Y, -a.Z, -a.W);
        public static Vector4Float operator *(Vector4Float a, float s) => new(a.X * s, a.Y * s, a.Z * s, a.W * s);
        public static Vector4Float operator *(float s, Vector4Float a) => a * s;
        public static Vector4Float operator /(Vector4Float a, float s) => new(a.X / s, a.Y / s, a.Z / s, a.W / s);
        public static float Dot(Vector4Float a, Vector4Float b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z + a.W * b.W;
        public static Vector4Float Normalize(Vector4Float v) => v / v.Length;
        public static Vector4Float Abs(Vector4Float v) => new(MathF.Abs(v.X), MathF.Abs(v.Y), MathF.Abs(v.Z), MathF.Abs(v.W));
        public static Vector4Float Lerp(Vector4Float a, Vector4Float b, float t) => a + (b - a) * t;
        public static Vector4Float Min(Vector4Float a, Vector4Float b) => new(MathF.Min(a.X, b.X), MathF.Min(a.Y, b.Y), MathF.Min(a.Z, b.Z), MathF.Min(a.W, b.W));
        public static Vector4Float Max(Vector4Float a, Vector4Float b) => new(MathF.Max(a.X, b.X), MathF.Max(a.Y, b.Y), MathF.Max(a.Z, b.Z), MathF.Max(a.W, b.W));
        public Vector4Float(Vector2Float xy, Vector2Float zw) : this(xy.X, xy.Y, zw.X, zw.Y) { }
        public Vector4Float(Vector3Float xyz, float w) : this(xyz.X, xyz.Y, xyz.Z, w) { }
        public readonly Vector2Float XY => new(X, Y);
        public readonly Vector3Float XYZ => new(X, Y, Z);
        public static implicit operator Vector4(Vector4Float v) => new(v.X, v.Y, v.Z, v.W);
        public static implicit operator Vector4Float(Vector4 v) => new(v.X, v.Y, v.Z, v.W);
    }
    public partial struct Vector3Double
    {
        public static object BoxedZero { get; } = default(Vector3Double);
        public readonly string ToString(IFormatProvider provider) => ToString(null, provider);
        public readonly string ToString(string format, IFormatProvider provider) => string.Join(", ", X.ToString(format, provider), Y.ToString(format, provider), Z.ToString(format, provider));
        public static Vector3Double Parse(string source) => Parse(source, null);
        public static bool TryParse(string s, out Vector3Double result) => TryParse(s, null, out result);
        public static bool TryParse(string s, IFormatProvider provider, out Vector3Double result) { try { result = Parse(s, provider); return true; } catch { result = default; return false; } }
        public static Vector3Double Parse(string source, IFormatProvider provider) { var p = source.Split(',', StringSplitOptions.TrimEntries); if (p.Length != 3) throw new FormatException(); return new(double.Parse(p[0], provider), double.Parse(p[1], provider), double.Parse(p[2], provider)); }
        public readonly bool IsZero => X == 0 && Y == 0 && Z == 0;
        public readonly bool IsFinite => double.IsFinite(X) && double.IsFinite(Y) && double.IsFinite(Z);
        public static Vector3Double operator *(Vector3Double a, Vector3Double b) => new(a.X * b.X, a.Y * b.Y, a.Z * b.Z);
        public static Vector3Double operator /(Vector3Double a, Vector3Double b) => new(a.X / b.X, a.Y / b.Y, a.Z / b.Z);
        public static Vector3Double Abs(Vector3Double v) => new(Math.Abs(v.X), Math.Abs(v.Y), Math.Abs(v.Z));
        public static Vector3Double Lerp(Vector3Double a, Vector3Double b, double t) => a + (b - a) * t;
        public static Vector3Double Min(Vector3Double a, Vector3Double b) => new(Math.Min(a.X, b.X), Math.Min(a.Y, b.Y), Math.Min(a.Z, b.Z));
        public static Vector3Double Max(Vector3Double a, Vector3Double b) => new(Math.Max(a.X, b.X), Math.Max(a.Y, b.Y), Math.Max(a.Z, b.Z));
        public static Vector3Double CrossProduct(Vector3Double a, Vector3Double b) => new(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X);
        public static implicit operator Vector3Double(Vector3Float v) => new(v.X, v.Y, v.Z);
    }
}

namespace PaintDotNet.Imaging
{
    // Between the kinds of colours: numbers from 0 to 1, not premultiplied unless said.
    readonly struct Turn
    {
        public readonly float R, G, B, A;
        public Turn(float r, float g, float b, float a) { R = r; G = g; B = b; A = a; }
        public static byte B8(float v) => (byte)(Math.Clamp(float.IsNaN(v) ? 0 : v, 0, 1) * 255 + 0.5f);
        public static ushort S(float v) => (ushort)(Math.Clamp(float.IsNaN(v) ? 0 : v, 0, 1) * 65535 + 0.5f);
        public Turn Pre() => new(R * A, G * A, B * A, A);
        public Turn Plain() => A <= 0 ? default : new(R / A, G / A, B / A, A);
        public static float Lin(float v) => v <= 0 ? v / 12.92f : v <= 0.04045f ? v / 12.92f : MathF.Pow((v + 0.055f) / 1.055f, 2.4f);
        public static float Gam(float v) => v <= 0.0031308f ? v * 12.92f : 1.055f * MathF.Pow(v, 1 / 2.4f) - 0.055f;
        public Turn Linear() => new(Lin(R), Lin(G), Lin(B), A);
        public Turn Srgb() => new(Gam(R), Gam(G), Gam(B), A);
        public float Grey => R * 0.299f + G * 0.587f + B * 0.114f;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorBgra32 : INaturalPixelInfo<ColorBgra32>
    {
        [FieldOffset(0)] byte _b;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _r;
        [FieldOffset(3)] byte _a;
        [FieldOffset(0)] uint _whole;
        public ColorBgra32(byte b, byte g, byte r, byte a) : this() { _b = b; _g = g; _r = r; _a = a; }
        public ColorBgra32(uint bgra) : this() => _whole = bgra;
        public uint Bgra { readonly get => _whole; set => _whole = value; }
        public static explicit operator uint(ColorBgra32 color) => color._whole;
        public static explicit operator ColorBgra32(uint v) => new(v);
        public static ColorBgra32 FromUInt32(uint v) => new(v);
        public byte B { readonly get => _b; set => _b = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte R { readonly get => _r; set => _r = value; }
        public byte A { readonly get => _a; set => _a = value; }
        public byte this[int index] { readonly get => index switch { 0 => _b, 1 => _g, 2 => _r, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _b = value; break; case 1: _g = value; break; case 2: _r = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, _a / 255f); }
        internal static ColorBgra32 Of(Turn t) => new(Turn.B8(t.B), Turn.B8(t.G), Turn.B8(t.R), Turn.B8(t.A));
        public static ColorBgra32 Ceiling(ColorRgba128Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorBgra32 Floor(ColorRgba128Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorBgra32 Round(ColorRgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 255, mode), 0, 255));
        public readonly ColorPbgra32 ToPremultiplied() => ColorPbgra32.Of(T().Pre());
        public static ColorBgra32 Truncate(ColorRgba128Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static explicit operator ColorBgra32(ColorBgr32 c) => new(c.B, c.G, c.R, 255);
        public static explicit operator ColorBgra32(ColorRgb32 c) => new(c.B, c.G, c.R, 255);
        public static implicit operator ColorBgra32(ColorBgr24 c) => new(c.B, c.G, c.R, 255);
        public static implicit operator Color(ColorBgra32 c) => Color.FromArgb(Turn.B8(c.T().A), Turn.B8(c.T().R), Turn.B8(c.T().G), Turn.B8(c.T().B));
        public static implicit operator ColorBgra32(ColorGray8 c) => ColorBgra32.Of(c.T());
        public static implicit operator ColorBgra32(ColorRgb24 c) => new(c.B, c.G, c.R, 255);
        public static implicit operator ColorBgra32(ColorRgba32 c) => new(c.B, c.G, c.R, c.A);
        public static implicit operator ColorBgra32(Color c) => ColorBgra32.Of(new Turn(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f));
        public readonly byte Intensity => (byte)((19595 * _r + 38470 * _g + 7471 * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public ColorBgr24 Bgr { readonly get => new(_b, _g, _r); set { _b = value.B; _g = value.G; _r = value.R; } }
        public ColorBgra32(ColorBgr24 bgr, byte a) : this(bgr.B, bgr.G, bgr.R, a) { }
        public ColorBgra32(ColorBgr24 bgr, ColorAlpha8 a) : this(bgr.B, bgr.G, bgr.R, a.A) { }
        public static ColorBgra32 Transparent => default;
        public static ColorBgra32 FromBgra(byte b, byte g, byte r, byte a) => new(b, g, r, a);
        public static ColorBgra32 FromBgr(byte b, byte g, byte r) => new(b, g, r, 255);
        public readonly bool Equals(ColorBgra32 o) => _b == o._b && _g == o._g && _r == o._r && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorBgra32 c && Equals(c);
        public static bool operator ==(ColorBgra32 a, ColorBgra32 b) => a.Equals(b);
        public static bool operator !=(ColorBgra32 a, ColorBgra32 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_b, _g, _r, _a);
        public override readonly string ToString() => $"B: {_b}, G: {_g}, R: {_r}, A: {_a}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc90f"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorPbgra32 : INaturalPixelInfo<ColorPbgra32>
    {
        [FieldOffset(0)] byte _b;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _r;
        [FieldOffset(3)] byte _a;
        [FieldOffset(0)] uint _whole;
        public ColorPbgra32(byte b, byte g, byte r, byte a) : this() { _b = b; _g = g; _r = r; _a = a; }
        public ColorPbgra32(uint bgra) : this() => _whole = bgra;
        public uint Bgra { readonly get => _whole; set => _whole = value; }
        public static explicit operator uint(ColorPbgra32 color) => color._whole;
        public static explicit operator ColorPbgra32(uint v) => new(v);
        public static ColorPbgra32 FromUInt32(uint v) => new(v);
        public byte B { readonly get => _b; set => _b = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte R { readonly get => _r; set => _r = value; }
        public byte A { readonly get => _a; set => _a = value; }
        public byte this[int index] { readonly get => index switch { 0 => _b, 1 => _g, 2 => _r, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _b = value; break; case 1: _g = value; break; case 2: _r = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, _a / 255f); }
        internal static ColorPbgra32 Of(Turn t) => new(Turn.B8(t.B), Turn.B8(t.G), Turn.B8(t.R), Turn.B8(t.A));
        public static ColorPbgra32 Ceiling(ColorPrgba128Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorPbgra32 Floor(ColorPrgba128Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorPbgra32 Round(ColorPrgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 255, mode), 0, 255));
        public readonly ColorBgra32 ToUnpremultiplied() => ColorBgra32.Of(T().Plain());
        public static ColorPbgra32 Truncate(ColorPrgba128Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static implicit operator ColorPbgra32(ColorBgr24 c) => ColorPbgra32.Of(c.T().Pre());
        public static implicit operator ColorPbgra32(ColorGray8 c) => ColorPbgra32.Of(c.T().Pre());
        public static implicit operator ColorPbgra32(ColorPrgba32 c) => new(c.B, c.G, c.R, c.A);
        public static implicit operator ColorPbgra32(ColorRgb24 c) => ColorPbgra32.Of(c.T().Pre());
        public static ColorPbgra32 Transparent => default;
        public static ColorPbgra32 FromBgra(byte b, byte g, byte r, byte a) => new(b, g, r, a);
        public readonly bool Equals(ColorPbgra32 o) => _b == o._b && _g == o._g && _r == o._r && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorPbgra32 c && Equals(c);
        public static bool operator ==(ColorPbgra32 a, ColorPbgra32 b) => a.Equals(b);
        public static bool operator !=(ColorPbgra32 a, ColorPbgra32 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_b, _g, _r, _a);
        public override readonly string ToString() => $"B: {_b}, G: {_g}, R: {_r}, A: {_a}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc910"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorBgr32 : INaturalPixelInfo<ColorBgr32>
    {
        [FieldOffset(0)] byte _b;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _r;
        [FieldOffset(3)] byte _x;
        [FieldOffset(0)] uint _whole;
        public ColorBgr32(byte b, byte g, byte r, byte x) : this() { _b = b; _g = g; _r = r; _x = x; }
        public ColorBgr32(byte b, byte g, byte r) : this() { _b = b; _g = g; _r = r; _x = 255; }
        public ColorBgr32(uint bgrx) : this() => _whole = bgrx;
        public uint Bgrx { readonly get => _whole; set => _whole = value; }
        public static explicit operator uint(ColorBgr32 color) => color._whole;
        public static explicit operator ColorBgr32(uint v) => new(v);
        public static ColorBgr32 FromUInt32(uint v) => new(v);
        public byte B { readonly get => _b; set => _b = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte R { readonly get => _r; set => _r = value; }
        public byte X { readonly get => _x; set => _x = value; }
        public byte this[int index] { readonly get => index switch { 0 => _b, 1 => _g, 2 => _r, 3 => _x, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _b = value; break; case 1: _g = value; break; case 2: _r = value; break; case 3: _x = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, 1); }
        internal static ColorBgr32 Of(Turn t) => new(Turn.B8(t.B), Turn.B8(t.G), Turn.B8(t.R));
        public static ColorBgr32 Ceiling(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255));
        public static ColorBgr32 Floor(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255));
        public static ColorBgr32 Round(ColorRgb96Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255));
        public static ColorBgr32 Truncate(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255));
        public static explicit operator Color(ColorBgr32 c) => Color.FromArgb(Turn.B8(c.T().A), Turn.B8(c.T().R), Turn.B8(c.T().G), Turn.B8(c.T().B));
        public static explicit operator ColorBgr32(ColorBgra32 c) => new(c.B, c.G, c.R);
        public static explicit operator ColorBgr32(ColorRgba32 c) => new(c.B, c.G, c.R);
        public static implicit operator ColorBgr32(ColorBgr24 c) => new(c.B, c.G, c.R);
        public static implicit operator ColorBgr32(ColorGray8 c) => ColorBgr32.Of(c.T());
        public static implicit operator ColorBgr32(ColorRgb24 c) => new(c.B, c.G, c.R);
        public static implicit operator ColorBgr32(ColorRgb32 c) => new(c.B, c.G, c.R);
        public readonly byte Intensity => (byte)((19595 * _r + 38470 * _g + 7471 * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public ColorBgr24 Bgr { readonly get => new(_b, _g, _r); set { _b = value.B; _g = value.G; _r = value.R; } }
        public ColorBgr32(ColorBgr24 bgr, byte x) : this(bgr.B, bgr.G, bgr.R, x) { }
        public ColorBgr32(ColorBgr24 bgr) : this(bgr.B, bgr.G, bgr.R) { }
        public readonly bool Equals(ColorBgr32 o) => _b == o._b && _g == o._g && _r == o._r && _x == o._x;
        public override readonly bool Equals(object o) => o is ColorBgr32 c && Equals(c);
        public static bool operator ==(ColorBgr32 a, ColorBgr32 b) => a.Equals(b);
        public static bool operator !=(ColorBgr32 a, ColorBgr32 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_b, _g, _r, _x);
        public override readonly string ToString() => $"B: {_b}, G: {_g}, R: {_r}, X: {_x}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc90e"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 3)]
    public partial struct ColorBgr24 : INaturalPixelInfo<ColorBgr24>
    {
        [FieldOffset(0)] byte _b;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _r;
        public ColorBgr24(byte b, byte g, byte r) : this() { _b = b; _g = g; _r = r; }
        public byte B { readonly get => _b; set => _b = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte R { readonly get => _r; set => _r = value; }
        public byte this[int index] { readonly get => index switch { 0 => _b, 1 => _g, 2 => _r, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _b = value; break; case 1: _g = value; break; case 2: _r = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, 1); }
        internal static ColorBgr24 Of(Turn t) => new(Turn.B8(t.B), Turn.B8(t.G), Turn.B8(t.R));
        public static ColorBgr24 Ceiling(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255));
        public static ColorBgr24 Floor(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255));
        public static ColorBgr24 Round(ColorRgb96Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255));
        public static ColorBgr24 Truncate(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255));
        public static explicit operator ColorBgr24(ColorBgr32 c) => new(c.B, c.G, c.R);
        public static explicit operator ColorBgr24(ColorRgb32 c) => new(c.B, c.G, c.R);
        public static implicit operator Color(ColorBgr24 c) => Color.FromArgb(Turn.B8(c.T().A), Turn.B8(c.T().R), Turn.B8(c.T().G), Turn.B8(c.T().B));
        public static implicit operator ColorBgr24(ColorGray8 c) => ColorBgr24.Of(c.T());
        public static implicit operator ColorBgr24(ColorRgb24 c) => new(c.B, c.G, c.R);
        public readonly byte Intensity => (byte)((19595 * _r + 38470 * _g + 7471 * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public static ColorBgr24 FromBgr(byte b, byte g, byte r) => new(b, g, r);
        public static ColorBgr24 FromInt24(int v) => new((byte)v, (byte)(v >> 8), (byte)(v >> 16));
        public readonly bool Equals(ColorBgr24 o) => _b == o._b && _g == o._g && _r == o._r;
        public override readonly bool Equals(object o) => o is ColorBgr24 c && Equals(c);
        public static bool operator ==(ColorBgr24 a, ColorBgr24 b) => a.Equals(b);
        public static bool operator !=(ColorBgr24 a, ColorBgr24 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_b, _g, _r);
        public override readonly string ToString() => $"B: {_b}, G: {_g}, R: {_r}";
        public readonly int BitsPerPixel => 24;
        public readonly int BytesPerPixel => 3;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc90c"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 3)]
    public partial struct ColorRgb24 : INaturalPixelInfo<ColorRgb24>
    {
        [FieldOffset(0)] byte _r;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _b;
        public ColorRgb24(byte r, byte g, byte b) : this() { _r = r; _g = g; _b = b; }
        public byte R { readonly get => _r; set => _r = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte B { readonly get => _b; set => _b = value; }
        public byte this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, 1); }
        internal static ColorRgb24 Of(Turn t) => new(Turn.B8(t.R), Turn.B8(t.G), Turn.B8(t.B));
        public static ColorRgb24 Ceiling(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255));
        public static ColorRgb24 Floor(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255));
        public static ColorRgb24 Round(ColorRgb96Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255));
        public static ColorRgb24 Truncate(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255));
        public static explicit operator ColorRgb24(ColorBgr32 c) => new(c.R, c.G, c.B);
        public static explicit operator ColorRgb24(ColorRgb32 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb24(ColorBgr24 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb24(ColorGray8 c) => ColorRgb24.Of(c.T());
        public readonly byte Intensity => (byte)((19595 * _r + 38470 * _g + 7471 * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public readonly bool Equals(ColorRgb24 o) => _r == o._r && _g == o._g && _b == o._b;
        public override readonly bool Equals(object o) => o is ColorRgb24 c && Equals(c);
        public static bool operator ==(ColorRgb24 a, ColorRgb24 b) => a.Equals(b);
        public static bool operator !=(ColorRgb24 a, ColorRgb24 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}";
        public readonly int BitsPerPixel => 24;
        public readonly int BytesPerPixel => 3;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc90d"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorRgb32 : INaturalPixelInfo<ColorRgb32>
    {
        [FieldOffset(0)] byte _r;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _b;
        [FieldOffset(3)] byte _x;
        [FieldOffset(0)] uint _whole;
        public ColorRgb32(byte r, byte g, byte b, byte x) : this() { _r = r; _g = g; _b = b; _x = x; }
        public ColorRgb32(byte r, byte g, byte b) : this() { _r = r; _g = g; _b = b; _x = 255; }
        public ColorRgb32(uint rgbx) : this() => _whole = rgbx;
        public uint Rgbx { readonly get => _whole; set => _whole = value; }
        public static explicit operator uint(ColorRgb32 color) => color._whole;
        public static explicit operator ColorRgb32(uint v) => new(v);
        public static ColorRgb32 FromUInt32(uint v) => new(v);
        public byte R { readonly get => _r; set => _r = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte B { readonly get => _b; set => _b = value; }
        public byte X { readonly get => _x; set => _x = value; }
        public byte this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _x, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _x = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, 1); }
        internal static ColorRgb32 Of(Turn t) => new(Turn.B8(t.R), Turn.B8(t.G), Turn.B8(t.B));
        public static ColorRgb32 Ceiling(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255));
        public static ColorRgb32 Floor(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255));
        public static ColorRgb32 Round(ColorRgb96Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255));
        public static ColorRgb32 Truncate(ColorRgb96Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255));
        public static explicit operator ColorRgb32(ColorBgra32 c) => new(c.R, c.G, c.B);
        public static explicit operator ColorRgb32(ColorRgba32 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb32(ColorBgr24 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb32(ColorBgr32 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb32(ColorGray8 c) => ColorRgb32.Of(c.T());
        public static implicit operator ColorRgb32(ColorRgb24 c) => new(c.R, c.G, c.B);
        public readonly byte Intensity => (byte)((19595 * _r + 38470 * _g + 7471 * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public ColorRgb24 Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgb32(ColorRgb24 rgb, byte x) : this(rgb.R, rgb.G, rgb.B, x) { }
        public ColorRgb32(ColorRgb24 rgb) : this(rgb.R, rgb.G, rgb.B) { }
        public readonly bool Equals(ColorRgb32 o) => _r == o._r && _g == o._g && _b == o._b && _x == o._x;
        public override readonly bool Equals(object o) => o is ColorRgb32 c && Equals(c);
        public static bool operator ==(ColorRgb32 a, ColorRgb32 b) => a.Equals(b);
        public static bool operator !=(ColorRgb32 a, ColorRgb32 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _x);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, X: {_x}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("d98c6b95-3efe-47d6-bb25-eb1748ab0cf1"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorRgba32 : INaturalPixelInfo<ColorRgba32>
    {
        [FieldOffset(0)] byte _r;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _b;
        [FieldOffset(3)] byte _a;
        [FieldOffset(0)] uint _whole;
        public ColorRgba32(byte r, byte g, byte b, byte a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public ColorRgba32(uint rgba) : this() => _whole = rgba;
        public uint Rgba { readonly get => _whole; set => _whole = value; }
        public static explicit operator uint(ColorRgba32 color) => color._whole;
        public static explicit operator ColorRgba32(uint v) => new(v);
        public static ColorRgba32 FromUInt32(uint v) => new(v);
        public byte R { readonly get => _r; set => _r = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte B { readonly get => _b; set => _b = value; }
        public byte A { readonly get => _a; set => _a = value; }
        public byte this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, _a / 255f); }
        internal static ColorRgba32 Of(Turn t) => new(Turn.B8(t.R), Turn.B8(t.G), Turn.B8(t.B), Turn.B8(t.A));
        public static ColorRgba32 Ceiling(ColorRgba128Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorRgba32 Floor(ColorRgba128Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorRgba32 Round(ColorRgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 255, mode), 0, 255));
        public readonly ColorPrgba32 ToPremultiplied() => ColorPrgba32.Of(T().Pre());
        public static ColorRgba32 Truncate(ColorRgba128Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static explicit operator ColorRgba32(ColorBgr32 c) => new(c.R, c.G, c.B, 255);
        public static explicit operator ColorRgba32(ColorRgb32 c) => new(c.R, c.G, c.B, 255);
        public static implicit operator ColorRgba32(ColorBgr24 c) => new(c.R, c.G, c.B, 255);
        public static implicit operator ColorRgba32(ColorBgra32 c) => new(c.R, c.G, c.B, c.A);
        public static implicit operator ColorRgba32(ColorGray8 c) => ColorRgba32.Of(c.T());
        public static implicit operator ColorRgba32(ColorRgb24 c) => new(c.R, c.G, c.B, 255);
        public static implicit operator ColorRgba32(Color c) => ColorRgba32.Of(new Turn(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f));
        public readonly byte Intensity => (byte)((19595 * _r + 38470 * _g + 7471 * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public ColorRgb24 Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgba32(ColorRgb24 rgb, byte a) : this(rgb.R, rgb.G, rgb.B, a) { }
        public ColorRgba32(ColorRgb24 rgb, ColorAlpha8 a) : this(rgb.R, rgb.G, rgb.B, a.A) { }
        public static ColorRgba32 Transparent => default;
        public readonly bool Equals(ColorRgba32 o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorRgba32 c && Equals(c);
        public static bool operator ==(ColorRgba32 a, ColorRgba32 b) => a.Equals(b);
        public static bool operator !=(ColorRgba32 a, ColorRgba32 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("f5c7ad2d-6a8d-43dd-a7a8-a29935261ae9"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorPrgba32 : INaturalPixelInfo<ColorPrgba32>
    {
        [FieldOffset(0)] byte _r;
        [FieldOffset(1)] byte _g;
        [FieldOffset(2)] byte _b;
        [FieldOffset(3)] byte _a;
        [FieldOffset(0)] uint _whole;
        public ColorPrgba32(byte r, byte g, byte b, byte a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public ColorPrgba32(uint rgba) : this() => _whole = rgba;
        public uint Rgba { readonly get => _whole; set => _whole = value; }
        public static explicit operator uint(ColorPrgba32 color) => color._whole;
        public static explicit operator ColorPrgba32(uint v) => new(v);
        public static ColorPrgba32 FromUInt32(uint v) => new(v);
        public byte R { readonly get => _r; set => _r = value; }
        public byte G { readonly get => _g; set => _g = value; }
        public byte B { readonly get => _b; set => _b = value; }
        public byte A { readonly get => _a; set => _a = value; }
        public byte this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 255f, _g / 255f, _b / 255f, _a / 255f); }
        internal static ColorPrgba32 Of(Turn t) => new(Turn.B8(t.R), Turn.B8(t.G), Turn.B8(t.B), Turn.B8(t.A));
        public static ColorPrgba32 Ceiling(ColorPrgba128Float color) => new((byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorPrgba32 Floor(ColorPrgba128Float color) => new((byte)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static ColorPrgba32 Round(ColorPrgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((byte)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 255, mode), 0, 255), (byte)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 255, mode), 0, 255));
        public readonly ColorRgba32 ToUnpremultiplied() => ColorRgba32.Of(T().Plain());
        public static ColorPrgba32 Truncate(ColorPrgba128Float color) => new((byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 255), 0, 255), (byte)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 255), 0, 255));
        public static implicit operator ColorPrgba32(ColorBgr24 c) => ColorPrgba32.Of(c.T().Pre());
        public static implicit operator ColorPrgba32(ColorGray8 c) => ColorPrgba32.Of(c.T().Pre());
        public static implicit operator ColorPrgba32(ColorPbgra32 c) => new(c.R, c.G, c.B, c.A);
        public static implicit operator ColorPrgba32(ColorRgb24 c) => ColorPrgba32.Of(c.T().Pre());
        public static ColorPrgba32 Transparent => default;
        public readonly bool Equals(ColorPrgba32 o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorPrgba32 c && Equals(c);
        public static bool operator ==(ColorPrgba32 a, ColorPrgba32 b) => a.Equals(b);
        public static bool operator !=(ColorPrgba32 a, ColorPrgba32 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("3cc4a650-a527-4d37-a916-3142c7ebedba"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 1)]
    public partial struct ColorAlpha8 : INaturalPixelInfo<ColorAlpha8>
    {
        [FieldOffset(0)] byte _a;
        public ColorAlpha8(byte a) : this() { _a = a; }
        public byte A { readonly get => _a; set => _a = value; }
        internal readonly Turn T() { return new(0, 0, 0, _a / 255f); }
        internal static ColorAlpha8 Of(Turn t) => new(Turn.B8(t.A));
        public static ColorAlpha8 Opaque => new(255);
        public static ColorAlpha8 Transparent => default;
        public static explicit operator ColorAlpha8(byte v) => new(v);
        public static explicit operator byte(ColorAlpha8 v) => v._a;
        public readonly bool Equals(ColorAlpha8 o) => _a == o._a;
        public override readonly bool Equals(object o) => o is ColorAlpha8 c && Equals(c);
        public static bool operator ==(ColorAlpha8 a, ColorAlpha8 b) => a.Equals(b);
        public static bool operator !=(ColorAlpha8 a, ColorAlpha8 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_a);
        public override readonly string ToString() => $"A: {_a}";
        public readonly int BitsPerPixel => 8;
        public readonly int BytesPerPixel => 1;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("e6cd0116-eeba-4161-aa85-27dd9fb3a895"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 1)]
    public partial struct ColorGray8 : INaturalPixelInfo<ColorGray8>
    {
        [FieldOffset(0)] byte _intensity;
        public ColorGray8(byte intensity) : this() { _intensity = intensity; }
        public byte Intensity { readonly get => _intensity; set => _intensity = value; }
        internal readonly Turn T() { var v = _intensity / 255f; return new(v, v, v, 1); }
        internal static ColorGray8 Of(Turn t) => new(Turn.B8(t.Grey));
        public static implicit operator Color(ColorGray8 c) => Color.FromArgb(Turn.B8(c.T().A), Turn.B8(c.T().R), Turn.B8(c.T().G), Turn.B8(c.T().B));
        public static ColorGray8 White => new(255);
        public static ColorGray8 Black => default;
        public static explicit operator ColorGray8(byte v) => new(v);
        public static explicit operator byte(ColorGray8 v) => v._intensity;
        public readonly bool Equals(ColorGray8 o) => _intensity == o._intensity;
        public override readonly bool Equals(object o) => o is ColorGray8 c && Equals(c);
        public static bool operator ==(ColorGray8 a, ColorGray8 b) => a.Equals(b);
        public static bool operator !=(ColorGray8 a, ColorGray8 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_intensity);
        public override readonly string ToString() => $"Intensity: {_intensity}";
        public readonly int BitsPerPixel => 8;
        public readonly int BytesPerPixel => 1;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc908"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 2)]
    public partial struct ColorGray16 : INaturalPixelInfo<ColorGray16>
    {
        [FieldOffset(0)] ushort _intensity;
        public ColorGray16(ushort intensity) : this() { _intensity = intensity; }
        public ushort Intensity { readonly get => _intensity; set => _intensity = value; }
        internal readonly Turn T() { var v = _intensity / 65535f; return new(v, v, v, 1); }
        internal static ColorGray16 Of(Turn t) => new(Turn.S(t.Grey));
        public static implicit operator ColorGray16(ColorGray8 c) => ColorGray16.Of(c.T());
        public static ColorGray16 White => new(65535);
        public static ColorGray16 Black => default;
        public static explicit operator ColorGray16(ushort v) => new(v);
        public static explicit operator ushort(ColorGray16 v) => v._intensity;
        public readonly bool Equals(ColorGray16 o) => _intensity == o._intensity;
        public override readonly bool Equals(object o) => o is ColorGray16 c && Equals(c);
        public static bool operator ==(ColorGray16 a, ColorGray16 b) => a.Equals(b);
        public static bool operator !=(ColorGray16 a, ColorGray16 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_intensity);
        public override readonly string ToString() => $"Intensity: {_intensity}";
        public readonly int BitsPerPixel => 16;
        public readonly int BytesPerPixel => 2;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc90b"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 2)]
    public partial struct ColorGray16Half : INaturalPixelInfo<ColorGray16Half>
    {
        [FieldOffset(0)] Half _intensity;
        public ColorGray16Half(Half intensity) : this() { _intensity = intensity; }
        public Half Intensity { readonly get => _intensity; set => _intensity = value; }
        internal readonly Turn T() { var v = (float)_intensity; return new(v, v, v, 1); }
        internal static ColorGray16Half Of(Turn t) => new((Half)(t.Grey));
        public static explicit operator ColorGray16Half(ColorGray16 c) => ColorGray16Half.Of(c.T());
        public static explicit operator ColorGray16Half(ColorGray32Float c) => ColorGray16Half.Of(c.T());
        public static implicit operator ColorGray16Half(ColorGray8 c) => ColorGray16Half.Of(c.T());
        public static ColorGray16Half White => new(Half.One);
        public static ColorGray16Half Black => default;
        public static explicit operator ColorGray16Half(Half v) => new(v);
        public static explicit operator Half(ColorGray16Half v) => v._intensity;
        public readonly bool Equals(ColorGray16Half o) => _intensity == o._intensity;
        public override readonly bool Equals(object o) => o is ColorGray16Half c && Equals(c);
        public static bool operator ==(ColorGray16Half a, ColorGray16Half b) => a.Equals(b);
        public static bool operator !=(ColorGray16Half a, ColorGray16Half b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_intensity);
        public override readonly string ToString() => $"Intensity: {_intensity}";
        public readonly int BitsPerPixel => 16;
        public readonly int BytesPerPixel => 2;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc93e"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorGray32Float : INaturalPixelInfo<ColorGray32Float>
    {
        [FieldOffset(0)] float _intensity;
        public ColorGray32Float(float intensity) : this() { _intensity = intensity; }
        public float Intensity { readonly get => _intensity; set => _intensity = value; }
        internal readonly Turn T() { var v = _intensity; return new(v, v, v, 1); }
        internal static ColorGray32Float Of(Turn t) => new(t.Grey);
        public static implicit operator ColorGray32Float(ColorGray16 c) => ColorGray32Float.Of(c.T());
        public static implicit operator ColorGray32Float(ColorGray16Half c) => ColorGray32Float.Of(c.T());
        public static implicit operator ColorGray32Float(ColorGray8 c) => ColorGray32Float.Of(c.T());
        public static ColorGray32Float White => new(1);
        public static ColorGray32Float Black => default;
        public static explicit operator ColorGray32Float(float v) => new(v);
        public static explicit operator float(ColorGray32Float v) => v._intensity;
        public readonly bool Equals(ColorGray32Float o) => _intensity == o._intensity;
        public override readonly bool Equals(object o) => o is ColorGray32Float c && Equals(c);
        public static bool operator ==(ColorGray32Float a, ColorGray32Float b) => a.Equals(b);
        public static bool operator !=(ColorGray32Float a, ColorGray32Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_intensity);
        public override readonly string ToString() => $"Intensity: {_intensity}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc911"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 6)]
    public partial struct ColorBgr48 : INaturalPixelInfo<ColorBgr48>
    {
        [FieldOffset(0)] ushort _b;
        [FieldOffset(2)] ushort _g;
        [FieldOffset(4)] ushort _r;
        public ColorBgr48(ushort b, ushort g, ushort r) : this() { _b = b; _g = g; _r = r; }
        public ushort B { readonly get => _b; set => _b = value; }
        public ushort G { readonly get => _g; set => _g = value; }
        public ushort R { readonly get => _r; set => _r = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _b, 1 => _g, 2 => _r, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _b = value; break; case 1: _g = value; break; case 2: _r = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 65535f, _g / 65535f, _b / 65535f, 1); }
        internal static ColorBgr48 Of(Turn t) => new(Turn.S(t.B), Turn.S(t.G), Turn.S(t.R));
        public static ColorBgr48 Ceiling(ColorRgb96Float color) => new((ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535));
        public static ColorBgr48 Floor(ColorRgb96Float color) => new((ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535));
        public static ColorBgr48 Round(ColorRgb96Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((ushort)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 65535, mode), 0, 65535));
        public static ColorBgr48 Truncate(ColorRgb96Float color) => new((ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535));
        public static explicit operator ColorBgr48(ColorBgr32 c) => ColorBgr48.Of(c.T());
        public static explicit operator ColorBgr48(ColorRgb32 c) => ColorBgr48.Of(c.T());
        public static implicit operator ColorBgr48(ColorBgr24 c) => ColorBgr48.Of(c.T());
        public static implicit operator ColorBgr48(ColorGray16 c) => ColorBgr48.Of(c.T());
        public static implicit operator ColorBgr48(ColorGray8 c) => ColorBgr48.Of(c.T());
        public static implicit operator ColorBgr48(ColorRgb24 c) => ColorBgr48.Of(c.T());
        public static implicit operator ColorBgr48(ColorRgb48 c) => new(c.B, c.G, c.R);
        public readonly ushort Intensity => (ushort)((19595L * _r + 38470L * _g + 7471L * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public readonly bool Equals(ColorBgr48 o) => _b == o._b && _g == o._g && _r == o._r;
        public override readonly bool Equals(object o) => o is ColorBgr48 c && Equals(c);
        public static bool operator ==(ColorBgr48 a, ColorBgr48 b) => a.Equals(b);
        public static bool operator !=(ColorBgr48 a, ColorBgr48 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_b, _g, _r);
        public override readonly string ToString() => $"B: {_b}, G: {_g}, R: {_r}";
        public readonly int BitsPerPixel => 48;
        public readonly int BytesPerPixel => 6;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("e605a384-b468-46ce-bb2e-36f180e64313"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 6)]
    public partial struct ColorRgb48 : INaturalPixelInfo<ColorRgb48>
    {
        [FieldOffset(0)] ushort _r;
        [FieldOffset(2)] ushort _g;
        [FieldOffset(4)] ushort _b;
        public ColorRgb48(ushort r, ushort g, ushort b) : this() { _r = r; _g = g; _b = b; }
        public ushort R { readonly get => _r; set => _r = value; }
        public ushort G { readonly get => _g; set => _g = value; }
        public ushort B { readonly get => _b; set => _b = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 65535f, _g / 65535f, _b / 65535f, 1); }
        internal static ColorRgb48 Of(Turn t) => new(Turn.S(t.R), Turn.S(t.G), Turn.S(t.B));
        public static ColorRgb48 Ceiling(ColorRgb96Float color) => new((ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535));
        public static ColorRgb48 Floor(ColorRgb96Float color) => new((ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535));
        public static ColorRgb48 Round(ColorRgb96Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((ushort)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 65535, mode), 0, 65535));
        public static ColorRgb48 Truncate(ColorRgb96Float color) => new((ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535));
        public static explicit operator ColorRgb48(ColorBgr32 c) => ColorRgb48.Of(c.T());
        public static explicit operator ColorRgb48(ColorRgb32 c) => ColorRgb48.Of(c.T());
        public static explicit operator ColorRgb48(ColorRgb64 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb48(ColorBgr24 c) => ColorRgb48.Of(c.T());
        public static implicit operator ColorRgb48(ColorBgr48 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb48(ColorGray16 c) => ColorRgb48.Of(c.T());
        public static implicit operator ColorRgb48(ColorGray8 c) => ColorRgb48.Of(c.T());
        public static implicit operator ColorRgb48(ColorRgb24 c) => ColorRgb48.Of(c.T());
        public readonly ushort Intensity => (ushort)((19595L * _r + 38470L * _g + 7471L * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public readonly bool Equals(ColorRgb48 o) => _r == o._r && _g == o._g && _b == o._b;
        public override readonly bool Equals(object o) => o is ColorRgb48 c && Equals(c);
        public static bool operator ==(ColorRgb48 a, ColorRgb48 b) => a.Equals(b);
        public static bool operator !=(ColorRgb48 a, ColorRgb48 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}";
        public readonly int BitsPerPixel => 48;
        public readonly int BytesPerPixel => 6;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc915"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 6)]
    public partial struct ColorRgb48Half : INaturalPixelInfo<ColorRgb48Half>
    {
        [FieldOffset(0)] Half _r;
        [FieldOffset(2)] Half _g;
        [FieldOffset(4)] Half _b;
        public ColorRgb48Half(Half r, Half g, Half b) : this() { _r = r; _g = g; _b = b; }
        public Half R { readonly get => _r; set => _r = value; }
        public Half G { readonly get => _g; set => _g = value; }
        public Half B { readonly get => _b; set => _b = value; }
        public Half this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new((float)_r, (float)_g, (float)_b, 1); }
        internal static ColorRgb48Half Of(Turn t) => new((Half)(t.R), (Half)(t.G), (Half)(t.B));
        public static explicit operator ColorRgb48Half(ColorBgr32 c) => ColorRgb48Half.Of(c.T());
        public static explicit operator ColorRgb48Half(ColorBgr48 c) => ColorRgb48Half.Of(c.T());
        public static explicit operator ColorRgb48Half(ColorGray16 c) => ColorRgb48Half.Of(c.T());
        public static explicit operator ColorRgb48Half(ColorGray32Float c) => ColorRgb48Half.Of(c.T());
        public static explicit operator ColorRgb48Half(ColorRgb128Float c) => ColorRgb48Half.Of(c.T());
        public static explicit operator ColorRgb48Half(ColorRgb32 c) => ColorRgb48Half.Of(c.T());
        public static explicit operator ColorRgb48Half(ColorRgb48 c) => ColorRgb48Half.Of(c.T());
        public static explicit operator ColorRgb48Half(ColorRgb64Half c) => new(c.R, c.G, c.B);
        public static explicit operator ColorRgb48Half(ColorRgb96Float c) => ColorRgb48Half.Of(c.T());
        public static implicit operator ColorRgb48Half(ColorBgr24 c) => ColorRgb48Half.Of(c.T());
        public static implicit operator ColorRgb48Half(ColorGray16Half c) => ColorRgb48Half.Of(c.T());
        public static implicit operator ColorRgb48Half(ColorGray8 c) => ColorRgb48Half.Of(c.T());
        public static implicit operator ColorRgb48Half(ColorRgb24 c) => ColorRgb48Half.Of(c.T());
        public readonly Half Intensity => (Half)T().Grey;
        public readonly bool Equals(ColorRgb48Half o) => _r == o._r && _g == o._g && _b == o._b;
        public override readonly bool Equals(object o) => o is ColorRgb48Half c && Equals(c);
        public static bool operator ==(ColorRgb48Half a, ColorRgb48Half b) => a.Equals(b);
        public static bool operator !=(ColorRgb48Half a, ColorRgb48Half b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}";
        public readonly int BitsPerPixel => 48;
        public readonly int BytesPerPixel => 6;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc93b"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorRgb64 : INaturalPixelInfo<ColorRgb64>
    {
        [FieldOffset(0)] ushort _r;
        [FieldOffset(2)] ushort _g;
        [FieldOffset(4)] ushort _b;
        [FieldOffset(6)] ushort _x;
        [FieldOffset(0)] ulong _whole;
        public ColorRgb64(ushort r, ushort g, ushort b, ushort x) : this() { _r = r; _g = g; _b = b; _x = x; }
        public ColorRgb64(ushort r, ushort g, ushort b) : this() { _r = r; _g = g; _b = b; _x = 65535; }
        public ColorRgb64(ulong rgbx) : this() => _whole = rgbx;
        public ulong Rgbx { readonly get => _whole; set => _whole = value; }
        public static explicit operator ulong(ColorRgb64 color) => color._whole;
        public static explicit operator ColorRgb64(ulong v) => new(v);
        public ushort R { readonly get => _r; set => _r = value; }
        public ushort G { readonly get => _g; set => _g = value; }
        public ushort B { readonly get => _b; set => _b = value; }
        public ushort X { readonly get => _x; set => _x = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _x, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _x = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 65535f, _g / 65535f, _b / 65535f, 1); }
        internal static ColorRgb64 Of(Turn t) => new(Turn.S(t.R), Turn.S(t.G), Turn.S(t.B));
        public static explicit operator ColorRgb64(ColorBgr32 c) => ColorRgb64.Of(c.T());
        public static explicit operator ColorRgb64(ColorBgra64 c) => new(c.R, c.G, c.B);
        public static explicit operator ColorRgb64(ColorRgb32 c) => ColorRgb64.Of(c.T());
        public static explicit operator ColorRgb64(ColorRgba64 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb64(ColorBgr24 c) => ColorRgb64.Of(c.T());
        public static implicit operator ColorRgb64(ColorBgr48 c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb64(ColorGray16 c) => ColorRgb64.Of(c.T());
        public static implicit operator ColorRgb64(ColorGray8 c) => ColorRgb64.Of(c.T());
        public static implicit operator ColorRgb64(ColorRgb24 c) => ColorRgb64.Of(c.T());
        public static implicit operator ColorRgb64(ColorRgb48 c) => new(c.R, c.G, c.B);
        public readonly ushort Intensity => (ushort)((19595L * _r + 38470L * _g + 7471L * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public ColorRgb48 Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgb64(ColorRgb48 rgb, ushort x) : this(rgb.R, rgb.G, rgb.B, x) { }
        public ColorRgb64(ColorRgb48 rgb) : this(rgb.R, rgb.G, rgb.B) { }
        public readonly bool Equals(ColorRgb64 o) => _r == o._r && _g == o._g && _b == o._b && _x == o._x;
        public override readonly bool Equals(object o) => o is ColorRgb64 c && Equals(c);
        public static bool operator ==(ColorRgb64 a, ColorRgb64 b) => a.Equals(b);
        public static bool operator !=(ColorRgb64 a, ColorRgb64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _x);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, X: {_x}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("a1182111-186d-4d42-bc6a-9c8303a8dff9"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorRgb64Half : INaturalPixelInfo<ColorRgb64Half>
    {
        [FieldOffset(0)] Half _r;
        [FieldOffset(2)] Half _g;
        [FieldOffset(4)] Half _b;
        [FieldOffset(6)] Half _x;
        public ColorRgb64Half(Half r, Half g, Half b, Half x) : this() { _r = r; _g = g; _b = b; _x = x; }
        public ColorRgb64Half(Half r, Half g, Half b) : this() { _r = r; _g = g; _b = b; _x = Half.One; }
        public Half R { readonly get => _r; set => _r = value; }
        public Half G { readonly get => _g; set => _g = value; }
        public Half B { readonly get => _b; set => _b = value; }
        public Half X { readonly get => _x; set => _x = value; }
        public Half this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _x, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _x = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new((float)_r, (float)_g, (float)_b, 1); }
        internal static ColorRgb64Half Of(Turn t) => new((Half)(t.R), (Half)(t.G), (Half)(t.B));
        public static explicit operator ColorRgb64Half(ColorBgr32 c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorBgr48 c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorGray16 c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorGray32Float c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorRgb128Float c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorRgb32 c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorRgb48 c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorRgb96Float c) => ColorRgb64Half.Of(c.T());
        public static explicit operator ColorRgb64Half(ColorRgba64Half c) => new(c.R, c.G, c.B);
        public static implicit operator ColorRgb64Half(ColorBgr24 c) => ColorRgb64Half.Of(c.T());
        public static implicit operator ColorRgb64Half(ColorGray16Half c) => ColorRgb64Half.Of(c.T());
        public static implicit operator ColorRgb64Half(ColorGray8 c) => ColorRgb64Half.Of(c.T());
        public static implicit operator ColorRgb64Half(ColorRgb24 c) => ColorRgb64Half.Of(c.T());
        public static implicit operator ColorRgb64Half(ColorRgb48Half c) => new(c.R, c.G, c.B);
        public readonly Half Intensity => (Half)T().Grey;
        public ColorRgb48Half Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgb64Half(ColorRgb48Half rgb, Half x) : this(rgb.R, rgb.G, rgb.B, x) { }
        public ColorRgb64Half(ColorRgb48Half rgb) : this(rgb.R, rgb.G, rgb.B) { }
        public readonly bool Equals(ColorRgb64Half o) => _r == o._r && _g == o._g && _b == o._b && _x == o._x;
        public override readonly bool Equals(object o) => o is ColorRgb64Half c && Equals(c);
        public static bool operator ==(ColorRgb64Half a, ColorRgb64Half b) => a.Equals(b);
        public static bool operator !=(ColorRgb64Half a, ColorRgb64Half b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _x);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, X: {_x}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc942"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorRgba64 : INaturalPixelInfo<ColorRgba64>
    {
        [FieldOffset(0)] ushort _r;
        [FieldOffset(2)] ushort _g;
        [FieldOffset(4)] ushort _b;
        [FieldOffset(6)] ushort _a;
        [FieldOffset(0)] ulong _whole;
        public ColorRgba64(ushort r, ushort g, ushort b, ushort a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public ColorRgba64(ulong rgba) : this() => _whole = rgba;
        public ulong Rgba { readonly get => _whole; set => _whole = value; }
        public static explicit operator ulong(ColorRgba64 color) => color._whole;
        public static explicit operator ColorRgba64(ulong v) => new(v);
        public ushort R { readonly get => _r; set => _r = value; }
        public ushort G { readonly get => _g; set => _g = value; }
        public ushort B { readonly get => _b; set => _b = value; }
        public ushort A { readonly get => _a; set => _a = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 65535f, _g / 65535f, _b / 65535f, _a / 65535f); }
        internal static ColorRgba64 Of(Turn t) => new(Turn.S(t.R), Turn.S(t.G), Turn.S(t.B), Turn.S(t.A));
        public static ColorRgba64 Ceiling(ColorRgba128Float color) => new((ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorRgba64 Floor(ColorRgba128Float color) => new((ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorRgba64 Round(ColorRgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((ushort)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 65535, mode), 0, 65535));
        public readonly ColorPrgba64 ToPremultiplied() => ColorPrgba64.Of(T().Pre());
        public static ColorRgba64 Truncate(ColorRgba128Float color) => new((ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static explicit operator ColorRgba64(ColorBgr32 c) => ColorRgba64.Of(c.T());
        public static explicit operator ColorRgba64(ColorRgb32 c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64(ColorBgr24 c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64(ColorBgr48 c) => new(c.R, c.G, c.B, 65535);
        public static implicit operator ColorRgba64(ColorBgra32 c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64(ColorBgra64 c) => new(c.R, c.G, c.B, c.A);
        public static implicit operator ColorRgba64(ColorGray16 c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64(ColorGray8 c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64(ColorRgb24 c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64(ColorRgb48 c) => new(c.R, c.G, c.B, 65535);
        public static implicit operator ColorRgba64(ColorRgb64 c) => new(c.R, c.G, c.B, 65535);
        public static implicit operator ColorRgba64(ColorRgba32 c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64(Color c) => ColorRgba64.Of(new Turn(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f));
        public readonly ushort Intensity => (ushort)((19595L * _r + 38470L * _g + 7471L * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public ColorRgb48 Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgba64(ColorRgb48 rgb, ushort a) : this(rgb.R, rgb.G, rgb.B, a) { }
        public static ColorRgba64 Transparent => default;
        public readonly bool Equals(ColorRgba64 o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorRgba64 c && Equals(c);
        public static bool operator ==(ColorRgba64 a, ColorRgba64 b) => a.Equals(b);
        public static bool operator !=(ColorRgba64 a, ColorRgba64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc916"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorPrgba64 : INaturalPixelInfo<ColorPrgba64>
    {
        [FieldOffset(0)] ushort _r;
        [FieldOffset(2)] ushort _g;
        [FieldOffset(4)] ushort _b;
        [FieldOffset(6)] ushort _a;
        [FieldOffset(0)] ulong _whole;
        public ColorPrgba64(ushort r, ushort g, ushort b, ushort a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public ColorPrgba64(ulong rgba) : this() => _whole = rgba;
        public ulong Rgba { readonly get => _whole; set => _whole = value; }
        public static explicit operator ulong(ColorPrgba64 color) => color._whole;
        public static explicit operator ColorPrgba64(ulong v) => new(v);
        public ushort R { readonly get => _r; set => _r = value; }
        public ushort G { readonly get => _g; set => _g = value; }
        public ushort B { readonly get => _b; set => _b = value; }
        public ushort A { readonly get => _a; set => _a = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 65535f, _g / 65535f, _b / 65535f, _a / 65535f); }
        internal static ColorPrgba64 Of(Turn t) => new(Turn.S(t.R), Turn.S(t.G), Turn.S(t.B), Turn.S(t.A));
        public static ColorPrgba64 Ceiling(ColorPrgba128Float color) => new((ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorPrgba64 Floor(ColorPrgba128Float color) => new((ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorPrgba64 Round(ColorPrgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((ushort)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 65535, mode), 0, 65535));
        public readonly ColorRgba64 ToUnpremultiplied() => ColorRgba64.Of(T().Plain());
        public static ColorPrgba64 Truncate(ColorPrgba128Float color) => new((ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static implicit operator ColorPrgba64(ColorBgr24 c) => ColorPrgba64.Of(c.T().Pre());
        public static implicit operator ColorPrgba64(ColorBgr48 c) => ColorPrgba64.Of(c.T().Pre());
        public static implicit operator ColorPrgba64(ColorGray16 c) => ColorPrgba64.Of(c.T().Pre());
        public static implicit operator ColorPrgba64(ColorGray8 c) => ColorPrgba64.Of(c.T().Pre());
        public static implicit operator ColorPrgba64(ColorPbgra32 c) => ColorPrgba64.Of(c.T());
        public static implicit operator ColorPrgba64(ColorPbgra64 c) => new(c.R, c.G, c.B, c.A);
        public static implicit operator ColorPrgba64(ColorPrgba32 c) => ColorPrgba64.Of(c.T());
        public static implicit operator ColorPrgba64(ColorRgb24 c) => ColorPrgba64.Of(c.T().Pre());
        public static implicit operator ColorPrgba64(ColorRgb48 c) => ColorPrgba64.Of(c.T().Pre());
        public static ColorPrgba64 Transparent => default;
        public readonly bool Equals(ColorPrgba64 o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorPrgba64 c && Equals(c);
        public static bool operator ==(ColorPrgba64 a, ColorPrgba64 b) => a.Equals(b);
        public static bool operator !=(ColorPrgba64 a, ColorPrgba64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc917"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorBgra64 : INaturalPixelInfo<ColorBgra64>
    {
        [FieldOffset(0)] ushort _b;
        [FieldOffset(2)] ushort _g;
        [FieldOffset(4)] ushort _r;
        [FieldOffset(6)] ushort _a;
        [FieldOffset(0)] ulong _whole;
        public ColorBgra64(ushort b, ushort g, ushort r, ushort a) : this() { _b = b; _g = g; _r = r; _a = a; }
        public ColorBgra64(ulong bgra) : this() => _whole = bgra;
        public ulong Bgra { readonly get => _whole; set => _whole = value; }
        public static explicit operator ulong(ColorBgra64 color) => color._whole;
        public static explicit operator ColorBgra64(ulong v) => new(v);
        public ushort B { readonly get => _b; set => _b = value; }
        public ushort G { readonly get => _g; set => _g = value; }
        public ushort R { readonly get => _r; set => _r = value; }
        public ushort A { readonly get => _a; set => _a = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _b, 1 => _g, 2 => _r, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _b = value; break; case 1: _g = value; break; case 2: _r = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 65535f, _g / 65535f, _b / 65535f, _a / 65535f); }
        internal static ColorBgra64 Of(Turn t) => new(Turn.S(t.B), Turn.S(t.G), Turn.S(t.R), Turn.S(t.A));
        public static ColorBgra64 Ceiling(ColorRgba128Float color) => new((ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorBgra64 Floor(ColorRgba128Float color) => new((ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorBgra64 Round(ColorRgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((ushort)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 65535, mode), 0, 65535));
        public readonly ColorPbgra64 ToPremultiplied() => ColorPbgra64.Of(T().Pre());
        public static ColorBgra64 Truncate(ColorRgba128Float color) => new((ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static explicit operator ColorBgra64(ColorBgr32 c) => ColorBgra64.Of(c.T());
        public static explicit operator ColorBgra64(ColorRgb32 c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorBgra64(ColorBgr24 c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorBgra64(ColorBgr48 c) => new(c.B, c.G, c.R, 65535);
        public static implicit operator ColorBgra64(ColorBgra32 c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorBgra64(ColorGray16 c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorBgra64(ColorGray8 c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorBgra64(ColorRgb24 c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorBgra64(ColorRgb48 c) => new(c.B, c.G, c.R, 65535);
        public static implicit operator ColorBgra64(ColorRgba32 c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorBgra64(ColorRgba64 c) => new(c.B, c.G, c.R, c.A);
        public static implicit operator ColorBgra64(Color c) => ColorBgra64.Of(new Turn(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f));
        public readonly ushort Intensity => (ushort)((19595L * _r + 38470L * _g + 7471L * _b) >> 16);
        public readonly float IntensityFloat => T().Grey;
        public ColorBgr48 Bgr { readonly get => new(_b, _g, _r); set { _b = value.B; _g = value.G; _r = value.R; } }
        public ColorBgra64(ColorBgr48 bgr, ushort a) : this(bgr.B, bgr.G, bgr.R, a) { }
        public static ColorBgra64 Transparent => default;
        public readonly bool Equals(ColorBgra64 o) => _b == o._b && _g == o._g && _r == o._r && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorBgra64 c && Equals(c);
        public static bool operator ==(ColorBgra64 a, ColorBgra64 b) => a.Equals(b);
        public static bool operator !=(ColorBgra64 a, ColorBgra64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_b, _g, _r, _a);
        public override readonly string ToString() => $"B: {_b}, G: {_g}, R: {_r}, A: {_a}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("1562ff7c-d352-46f9-979e-42976b792246"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorPbgra64 : INaturalPixelInfo<ColorPbgra64>
    {
        [FieldOffset(0)] ushort _b;
        [FieldOffset(2)] ushort _g;
        [FieldOffset(4)] ushort _r;
        [FieldOffset(6)] ushort _a;
        [FieldOffset(0)] ulong _whole;
        public ColorPbgra64(ushort b, ushort g, ushort r, ushort a) : this() { _b = b; _g = g; _r = r; _a = a; }
        public ColorPbgra64(ulong bgra) : this() => _whole = bgra;
        public ulong Bgra { readonly get => _whole; set => _whole = value; }
        public static explicit operator ulong(ColorPbgra64 color) => color._whole;
        public static explicit operator ColorPbgra64(ulong v) => new(v);
        public ushort B { readonly get => _b; set => _b = value; }
        public ushort G { readonly get => _g; set => _g = value; }
        public ushort R { readonly get => _r; set => _r = value; }
        public ushort A { readonly get => _a; set => _a = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _b, 1 => _g, 2 => _r, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _b = value; break; case 1: _g = value; break; case 2: _r = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r / 65535f, _g / 65535f, _b / 65535f, _a / 65535f); }
        internal static ColorPbgra64 Of(Turn t) => new(Turn.S(t.B), Turn.S(t.G), Turn.S(t.R), Turn.S(t.A));
        public static ColorPbgra64 Ceiling(ColorPrgba128Float color) => new((ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Ceiling((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorPbgra64 Floor(ColorPrgba128Float color) => new((ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Floor((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static ColorPbgra64 Round(ColorPrgba128Float color, MidpointRounding mode = MidpointRounding.AwayFromZero) => new((ushort)Math.Clamp(MathF.Round((float.IsNaN(color.B) ? 0 : color.B) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.G) ? 0 : color.G) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.R) ? 0 : color.R) * 65535, mode), 0, 65535), (ushort)Math.Clamp(MathF.Round((float.IsNaN(color.A) ? 0 : color.A) * 65535, mode), 0, 65535));
        public readonly ColorBgra64 ToUnpremultiplied() => ColorBgra64.Of(T().Plain());
        public static ColorPbgra64 Truncate(ColorPrgba128Float color) => new((ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.B) ? 0 : color.B) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.G) ? 0 : color.G) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.R) ? 0 : color.R) * 65535), 0, 65535), (ushort)Math.Clamp(MathF.Truncate((float.IsNaN(color.A) ? 0 : color.A) * 65535), 0, 65535));
        public static implicit operator ColorPbgra64(ColorBgr24 c) => ColorPbgra64.Of(c.T().Pre());
        public static implicit operator ColorPbgra64(ColorBgr48 c) => ColorPbgra64.Of(c.T().Pre());
        public static implicit operator ColorPbgra64(ColorGray16 c) => ColorPbgra64.Of(c.T().Pre());
        public static implicit operator ColorPbgra64(ColorGray8 c) => ColorPbgra64.Of(c.T().Pre());
        public static implicit operator ColorPbgra64(ColorPbgra32 c) => ColorPbgra64.Of(c.T());
        public static implicit operator ColorPbgra64(ColorPrgba32 c) => ColorPbgra64.Of(c.T());
        public static implicit operator ColorPbgra64(ColorPrgba64 c) => new(c.B, c.G, c.R, c.A);
        public static implicit operator ColorPbgra64(ColorRgb24 c) => ColorPbgra64.Of(c.T().Pre());
        public static implicit operator ColorPbgra64(ColorRgb48 c) => ColorPbgra64.Of(c.T().Pre());
        public static ColorPbgra64 Transparent => default;
        public readonly bool Equals(ColorPbgra64 o) => _b == o._b && _g == o._g && _r == o._r && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorPbgra64 c && Equals(c);
        public static bool operator ==(ColorPbgra64 a, ColorPbgra64 b) => a.Equals(b);
        public static bool operator !=(ColorPbgra64 a, ColorPbgra64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_b, _g, _r, _a);
        public override readonly string ToString() => $"B: {_b}, G: {_g}, R: {_r}, A: {_a}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("8c518e8e-a4ec-468b-ae70-c9a35a9c5530"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorRgba64Half : INaturalPixelInfo<ColorRgba64Half>
    {
        [FieldOffset(0)] Half _r;
        [FieldOffset(2)] Half _g;
        [FieldOffset(4)] Half _b;
        [FieldOffset(6)] Half _a;
        public ColorRgba64Half(Half r, Half g, Half b, Half a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public Half R { readonly get => _r; set => _r = value; }
        public Half G { readonly get => _g; set => _g = value; }
        public Half B { readonly get => _b; set => _b = value; }
        public Half A { readonly get => _a; set => _a = value; }
        public Half this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new((float)_r, (float)_g, (float)_b, (float)_a); }
        internal static ColorRgba64Half Of(Turn t) => new((Half)(t.R), (Half)(t.G), (Half)(t.B), (Half)(t.A));
        public readonly ColorPrgba64Half ToPremultiplied() => ColorPrgba64Half.Of(T().Pre());
        public static explicit operator ColorRgba64Half(ColorBgr32 c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorBgr48 c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorBgra64 c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorGray16 c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorGray32Float c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorRgb32 c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorRgb48 c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorRgba128Float c) => ColorRgba64Half.Of(c.T());
        public static explicit operator ColorRgba64Half(ColorRgba64 c) => ColorRgba64Half.Of(c.T());
        public static implicit operator ColorRgba64Half(ColorBgr24 c) => ColorRgba64Half.Of(c.T());
        public static implicit operator ColorRgba64Half(ColorBgra32 c) => ColorRgba64Half.Of(c.T());
        public static implicit operator ColorRgba64Half(ColorGray16Half c) => ColorRgba64Half.Of(c.T());
        public static implicit operator ColorRgba64Half(ColorGray8 c) => ColorRgba64Half.Of(c.T());
        public static implicit operator ColorRgba64Half(ColorRgb24 c) => ColorRgba64Half.Of(c.T());
        public static implicit operator ColorRgba64Half(ColorRgb48Half c) => new(c.R, c.G, c.B, Half.One);
        public static implicit operator ColorRgba64Half(ColorRgb64Half c) => new(c.R, c.G, c.B, Half.One);
        public static implicit operator ColorRgba64Half(ColorRgba32 c) => ColorRgba64Half.Of(c.T());
        public static implicit operator ColorRgba64Half(Color c) => ColorRgba64Half.Of(new Turn(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f));
        public readonly Half Intensity => (Half)T().Grey;
        public ColorRgb48Half Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgba64Half(ColorRgb48Half rgb, Half a) : this(rgb.R, rgb.G, rgb.B, a) { }
        public static ColorRgba64Half Transparent => default;
        public readonly bool Equals(ColorRgba64Half o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorRgba64Half c && Equals(c);
        public static bool operator ==(ColorRgba64Half a, ColorRgba64Half b) => a.Equals(b);
        public static bool operator !=(ColorRgba64Half a, ColorRgba64Half b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc93a"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorPrgba64Half : INaturalPixelInfo<ColorPrgba64Half>
    {
        [FieldOffset(0)] Half _r;
        [FieldOffset(2)] Half _g;
        [FieldOffset(4)] Half _b;
        [FieldOffset(6)] Half _a;
        public ColorPrgba64Half(Half r, Half g, Half b, Half a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public Half R { readonly get => _r; set => _r = value; }
        public Half G { readonly get => _g; set => _g = value; }
        public Half B { readonly get => _b; set => _b = value; }
        public Half A { readonly get => _a; set => _a = value; }
        public Half this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new((float)_r, (float)_g, (float)_b, (float)_a); }
        internal static ColorPrgba64Half Of(Turn t) => new((Half)(t.R), (Half)(t.G), (Half)(t.B), (Half)(t.A));
        public readonly ColorRgba64Half ToUnpremultiplied() => ColorRgba64Half.Of(T().Plain());
        public static explicit operator ColorPrgba64Half(ColorBgr48 c) => ColorPrgba64Half.Of(c.T().Pre());
        public static explicit operator ColorPrgba64Half(ColorGray16 c) => ColorPrgba64Half.Of(c.T().Pre());
        public static explicit operator ColorPrgba64Half(ColorGray32Float c) => ColorPrgba64Half.Of(c.T().Pre());
        public static explicit operator ColorPrgba64Half(ColorPbgra64 c) => ColorPrgba64Half.Of(c.T());
        public static explicit operator ColorPrgba64Half(ColorPrgba128Float c) => ColorPrgba64Half.Of(c.T());
        public static explicit operator ColorPrgba64Half(ColorPrgba64 c) => ColorPrgba64Half.Of(c.T());
        public static explicit operator ColorPrgba64Half(ColorRgb48 c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(ColorBgr24 c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(ColorGray16Half c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(ColorGray8 c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(ColorPbgra32 c) => ColorPrgba64Half.Of(c.T());
        public static implicit operator ColorPrgba64Half(ColorPrgba32 c) => ColorPrgba64Half.Of(c.T());
        public static implicit operator ColorPrgba64Half(ColorRgb24 c) => ColorPrgba64Half.Of(c.T().Pre());
        public static ColorPrgba64Half Transparent => default;
        public readonly bool Equals(ColorPrgba64Half o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorPrgba64Half c && Equals(c);
        public static bool operator ==(ColorPrgba64Half a, ColorPrgba64Half b) => a.Equals(b);
        public static bool operator !=(ColorPrgba64Half a, ColorPrgba64Half b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("58ad26c2-c623-4d9d-b320-387e49f8c442"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 12)]
    public partial struct ColorRgb96Float : INaturalPixelInfo<ColorRgb96Float>
    {
        [FieldOffset(0)] float _r;
        [FieldOffset(4)] float _g;
        [FieldOffset(8)] float _b;
        public ColorRgb96Float(float r, float g, float b) : this() { _r = r; _g = g; _b = b; }
        public float R { readonly get => _r; set => _r = value; }
        public float G { readonly get => _g; set => _g = value; }
        public float B { readonly get => _b; set => _b = value; }
        public float this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r, _g, _b, 1); }
        internal static ColorRgb96Float Of(Turn t) => new(t.R, t.G, t.B);
        public static explicit operator ColorRgb96Float(ColorBgr32 c) => ColorRgb96Float.Of(c.T());
        public static explicit operator ColorRgb96Float(ColorRgb128Float c) => new(c.R, c.G, c.B);
        public static explicit operator ColorRgb96Float(ColorRgb32 c) => ColorRgb96Float.Of(c.T());
        public static explicit operator ColorRgb96Float(ColorRgb64Half c) => ColorRgb96Float.Of(c.T());
        public static explicit operator Vector3Float(ColorRgb96Float c) => new(c.R, c.G, c.B);
        public static explicit operator Vector3(ColorRgb96Float c) => new(c.R, c.G, c.B);
        public static explicit operator ColorRgb96Float(Vector3Float c) => new(c.X, c.Y, c.Z);
        public static explicit operator ColorRgb96Float(Vector3 c) => new(c.X, c.Y, c.Z);
        public static implicit operator ColorRgb96Float(ColorBgr24 c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorBgr48 c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorGray16 c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorGray16Half c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorGray32Float c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorGray8 c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorRgb24 c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorRgb48 c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgb96Float(ColorRgb48Half c) => ColorRgb96Float.Of(c.T());
        public readonly float Intensity => T().Grey;
        public static ColorRgb96Float FromHsv(ColorHsv96Float c) => c.ToRgb();
        public readonly ColorHsv96Float ToHsv() => ColorHsv96Float.FromRgb(this);
        public readonly bool Equals(ColorRgb96Float o) => _r == o._r && _g == o._g && _b == o._b;
        public override readonly bool Equals(object o) => o is ColorRgb96Float c && Equals(c);
        public static bool operator ==(ColorRgb96Float a, ColorRgb96Float b) => a.Equals(b);
        public static bool operator !=(ColorRgb96Float a, ColorRgb96Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}";
        public readonly int BitsPerPixel => 96;
        public readonly int BytesPerPixel => 12;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("e3fed78f-e8db-4acf-84c1-e97f6136b327"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 16)]
    public partial struct ColorRgb128Float : INaturalPixelInfo<ColorRgb128Float>
    {
        [FieldOffset(0)] float _r;
        [FieldOffset(4)] float _g;
        [FieldOffset(8)] float _b;
        [FieldOffset(12)] float _x;
        public ColorRgb128Float(float r, float g, float b, float x) : this() { _r = r; _g = g; _b = b; _x = x; }
        public ColorRgb128Float(float r, float g, float b) : this() { _r = r; _g = g; _b = b; _x = 1; }
        public float R { readonly get => _r; set => _r = value; }
        public float G { readonly get => _g; set => _g = value; }
        public float B { readonly get => _b; set => _b = value; }
        public float X { readonly get => _x; set => _x = value; }
        public float this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _x, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _x = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r, _g, _b, 1); }
        internal static ColorRgb128Float Of(Turn t) => new(t.R, t.G, t.B);
        public static explicit operator ColorRgb128Float(ColorBgr32 c) => ColorRgb128Float.Of(c.T());
        public static explicit operator Vector4Float(ColorRgb128Float c) => new(c.R, c.G, c.B, c.X);
        public static explicit operator Vector4(ColorRgb128Float c) => new(c.R, c.G, c.B, c.X);
        public static explicit operator ColorRgb128Float(ColorRgb32 c) => ColorRgb128Float.Of(c.T());
        public static explicit operator ColorRgb128Float(ColorRgba128Float c) => new(c.R, c.G, c.B);
        public static explicit operator ColorRgb128Float(Vector4Float c) => new(c.X, c.Y, c.Z, c.W);
        public static explicit operator ColorRgb128Float(Vector4 c) => new(c.X, c.Y, c.Z, c.W);
        public static implicit operator ColorRgb128Float(ColorBgr24 c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorBgr48 c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorGray16 c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorGray16Half c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorGray32Float c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorGray8 c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorRgb24 c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorRgb48 c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorRgb48Half c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorRgb64 c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorRgb64Half c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb128Float(ColorRgb96Float c) => new(c.R, c.G, c.B);
        public readonly float Intensity => T().Grey;
        public ColorRgb96Float Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgb128Float(ColorRgb96Float rgb, float x) : this(rgb.R, rgb.G, rgb.B, x) { }
        public ColorRgb128Float(ColorRgb96Float rgb) : this(rgb.R, rgb.G, rgb.B) { }
        public readonly bool Equals(ColorRgb128Float o) => _r == o._r && _g == o._g && _b == o._b && _x == o._x;
        public override readonly bool Equals(object o) => o is ColorRgb128Float c && Equals(c);
        public static bool operator ==(ColorRgb128Float a, ColorRgb128Float b) => a.Equals(b);
        public static bool operator !=(ColorRgb128Float a, ColorRgb128Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _x);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, X: {_x}";
        public readonly int BitsPerPixel => 128;
        public readonly int BytesPerPixel => 16;
        public readonly int ChannelCount => 3;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc91b"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 16)]
    public partial struct ColorRgba128Float : INaturalPixelInfo<ColorRgba128Float>
    {
        [FieldOffset(0)] float _r;
        [FieldOffset(4)] float _g;
        [FieldOffset(8)] float _b;
        [FieldOffset(12)] float _a;
        public ColorRgba128Float(float r, float g, float b, float a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public float R { readonly get => _r; set => _r = value; }
        public float G { readonly get => _g; set => _g = value; }
        public float B { readonly get => _b; set => _b = value; }
        public float A { readonly get => _a; set => _a = value; }
        public float this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r, _g, _b, _a); }
        internal static ColorRgba128Float Of(Turn t) => new(t.R, t.G, t.B, t.A);
        public readonly ColorPrgba128Float ToPremultiplied() => ColorPrgba128Float.Of(T().Pre());
        public static explicit operator ColorRgba128Float(ColorBgr32 c) => ColorRgba128Float.Of(c.T());
        public static explicit operator ColorRgba128Float(ColorRgb32 c) => ColorRgba128Float.Of(c.T());
        public static explicit operator Vector4Float(ColorRgba128Float c) => new(c.R, c.G, c.B, c.A);
        public static explicit operator Vector4(ColorRgba128Float c) => new(c.R, c.G, c.B, c.A);
        public static explicit operator Vector128<float>(ColorRgba128Float c) => Vector128.Create(c.R, c.G, c.B, c.A);
        public static explicit operator ColorRgba128Float(Vector4Float c) => new(c.X, c.Y, c.Z, c.W);
        public static explicit operator ColorRgba128Float(Vector4 c) => new(c.X, c.Y, c.Z, c.W);
        public static explicit operator ColorRgba128Float(Vector128<float> c) => new(c.GetElement(0), c.GetElement(1), c.GetElement(2), c.GetElement(3));
        public static implicit operator ColorRgba128Float(ColorBgr24 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorBgr48 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorBgra32 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorBgra64 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorGray16 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorGray16Half c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorGray32Float c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorGray8 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorRgb128Float c) => new(c.R, c.G, c.B, 1);
        public static implicit operator ColorRgba128Float(ColorRgb24 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorRgb48 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorRgb48Half c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorRgb96Float c) => new(c.R, c.G, c.B, 1);
        public static implicit operator ColorRgba128Float(ColorRgba32 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorRgba64 c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(ColorRgba64Half c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba128Float(Color c) => ColorRgba128Float.Of(new Turn(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f));
        public readonly float Intensity => T().Grey;
        public ColorRgb96Float Rgb { readonly get => new(_r, _g, _b); set { _r = value.R; _g = value.G; _b = value.B; } }
        public ColorRgba128Float(ColorRgb96Float rgb, float a) : this(rgb.R, rgb.G, rgb.B, a) { }
        public static ColorRgba128Float Transparent => default;
        public readonly bool Equals(ColorRgba128Float o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorRgba128Float c && Equals(c);
        public static bool operator ==(ColorRgba128Float a, ColorRgba128Float b) => a.Equals(b);
        public static bool operator !=(ColorRgba128Float a, ColorRgba128Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 128;
        public readonly int BytesPerPixel => 16;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc919"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 16)]
    public partial struct ColorPrgba128Float : INaturalPixelInfo<ColorPrgba128Float>
    {
        [FieldOffset(0)] float _r;
        [FieldOffset(4)] float _g;
        [FieldOffset(8)] float _b;
        [FieldOffset(12)] float _a;
        public ColorPrgba128Float(float r, float g, float b, float a) : this() { _r = r; _g = g; _b = b; _a = a; }
        public float R { readonly get => _r; set => _r = value; }
        public float G { readonly get => _g; set => _g = value; }
        public float B { readonly get => _b; set => _b = value; }
        public float A { readonly get => _a; set => _a = value; }
        public float this[int index] { readonly get => index switch { 0 => _r, 1 => _g, 2 => _b, 3 => _a, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _r = value; break; case 1: _g = value; break; case 2: _b = value; break; case 3: _a = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal readonly Turn T() { return new(_r, _g, _b, _a); }
        internal static ColorPrgba128Float Of(Turn t) => new(t.R, t.G, t.B, t.A);
        public readonly ColorRgba128Float ToUnpremultiplied() => ColorRgba128Float.Of(T().Plain());
        public static explicit operator Vector4Float(ColorPrgba128Float c) => new(c.R, c.G, c.B, c.A);
        public static explicit operator Vector4(ColorPrgba128Float c) => new(c.R, c.G, c.B, c.A);
        public static explicit operator Vector128<float>(ColorPrgba128Float c) => Vector128.Create(c.R, c.G, c.B, c.A);
        public static explicit operator ColorPrgba128Float(Vector4Float c) => new(c.X, c.Y, c.Z, c.W);
        public static explicit operator ColorPrgba128Float(Vector4 c) => new(c.X, c.Y, c.Z, c.W);
        public static explicit operator ColorPrgba128Float(Vector128<float> c) => new(c.GetElement(0), c.GetElement(1), c.GetElement(2), c.GetElement(3));
        public static implicit operator ColorPrgba128Float(ColorBgr24 c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorBgr48 c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorGray16 c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorGray16Half c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorGray32Float c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorGray8 c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorPbgra32 c) => ColorPrgba128Float.Of(c.T());
        public static implicit operator ColorPrgba128Float(ColorPbgra64 c) => ColorPrgba128Float.Of(c.T());
        public static implicit operator ColorPrgba128Float(ColorPrgba32 c) => ColorPrgba128Float.Of(c.T());
        public static implicit operator ColorPrgba128Float(ColorPrgba64 c) => ColorPrgba128Float.Of(c.T());
        public static implicit operator ColorPrgba128Float(ColorPrgba64Half c) => ColorPrgba128Float.Of(c.T());
        public static implicit operator ColorPrgba128Float(ColorRgb24 c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorRgb48 c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(ColorRgb48Half c) => ColorPrgba128Float.Of(c.T().Pre());
        public static ColorPrgba128Float Transparent => default;
        public readonly bool Equals(ColorPrgba128Float o) => _r == o._r && _g == o._g && _b == o._b && _a == o._a;
        public override readonly bool Equals(object o) => o is ColorPrgba128Float c && Equals(c);
        public static bool operator ==(ColorPrgba128Float a, ColorPrgba128Float b) => a.Equals(b);
        public static bool operator !=(ColorPrgba128Float a, ColorPrgba128Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_r, _g, _b, _a);
        public override readonly string ToString() => $"R: {_r}, G: {_g}, B: {_b}, A: {_a}";
        public readonly int BitsPerPixel => 128;
        public readonly int BytesPerPixel => 16;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc91a"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 2)]
    public partial struct ColorAlpha16 : INaturalPixelInfo<ColorAlpha16>
    {
        [FieldOffset(0)] ushort _a;
        public ColorAlpha16(ushort a) : this() { _a = a; }
        public ushort A { readonly get => _a; set => _a = value; }
        internal readonly Turn T() { return new(0, 0, 0, _a / 65535f); }
        internal static ColorAlpha16 Of(Turn t) => new(Turn.S(t.A));
        public static implicit operator ColorAlpha16(ColorAlpha8 c) => ColorAlpha16.Of(c.T());
        public static ColorAlpha16 Opaque => new(65535);
        public static ColorAlpha16 Transparent => default;
        public static explicit operator ColorAlpha16(ushort v) => new(v);
        public static explicit operator ushort(ColorAlpha16 v) => v._a;
        public readonly bool Equals(ColorAlpha16 o) => _a == o._a;
        public override readonly bool Equals(object o) => o is ColorAlpha16 c && Equals(c);
        public static bool operator ==(ColorAlpha16 a, ColorAlpha16 b) => a.Equals(b);
        public static bool operator !=(ColorAlpha16 a, ColorAlpha16 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_a);
        public override readonly string ToString() => $"A: {_a}";
        public readonly int BitsPerPixel => 16;
        public readonly int BytesPerPixel => 2;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("00000000-0000-0000-0000-0000000a0010"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 2)]
    public partial struct ColorAlpha16Half : INaturalPixelInfo<ColorAlpha16Half>
    {
        [FieldOffset(0)] Half _a;
        public ColorAlpha16Half(Half a) : this() { _a = a; }
        public Half A { readonly get => _a; set => _a = value; }
        internal readonly Turn T() { return new(0, 0, 0, (float)_a); }
        internal static ColorAlpha16Half Of(Turn t) => new((Half)(t.A));
        public static explicit operator ColorAlpha16Half(ColorAlpha16 c) => ColorAlpha16Half.Of(c.T());
        public static implicit operator ColorAlpha16Half(ColorAlpha8 c) => ColorAlpha16Half.Of(c.T());
        public static ColorAlpha16Half Opaque => new(Half.One);
        public static ColorAlpha16Half Transparent => default;
        public static explicit operator ColorAlpha16Half(Half v) => new(v);
        public static explicit operator Half(ColorAlpha16Half v) => v._a;
        public readonly bool Equals(ColorAlpha16Half o) => _a == o._a;
        public override readonly bool Equals(object o) => o is ColorAlpha16Half c && Equals(c);
        public static bool operator ==(ColorAlpha16Half a, ColorAlpha16Half b) => a.Equals(b);
        public static bool operator !=(ColorAlpha16Half a, ColorAlpha16Half b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_a);
        public override readonly string ToString() => $"A: {_a}";
        public readonly int BitsPerPixel => 16;
        public readonly int BytesPerPixel => 2;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("00000000-0000-0000-0000-0000000a0011"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorAlpha32Float : INaturalPixelInfo<ColorAlpha32Float>
    {
        [FieldOffset(0)] float _a;
        public ColorAlpha32Float(float a) : this() { _a = a; }
        public float A { readonly get => _a; set => _a = value; }
        internal readonly Turn T() { return new(0, 0, 0, _a); }
        internal static ColorAlpha32Float Of(Turn t) => new(t.A);
        public static implicit operator ColorAlpha32Float(ColorAlpha16 c) => ColorAlpha32Float.Of(c.T());
        public static implicit operator ColorAlpha32Float(ColorAlpha16Half c) => ColorAlpha32Float.Of(c.T());
        public static implicit operator ColorAlpha32Float(ColorAlpha8 c) => ColorAlpha32Float.Of(c.T());
        public static ColorAlpha32Float Opaque => new(1);
        public static ColorAlpha32Float Transparent => default;
        public static explicit operator ColorAlpha32Float(float v) => new(v);
        public static explicit operator float(ColorAlpha32Float v) => v._a;
        public readonly bool Equals(ColorAlpha32Float o) => _a == o._a;
        public override readonly bool Equals(object o) => o is ColorAlpha32Float c && Equals(c);
        public static bool operator ==(ColorAlpha32Float a, ColorAlpha32Float b) => a.Equals(b);
        public static bool operator !=(ColorAlpha32Float a, ColorAlpha32Float b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_a);
        public override readonly string ToString() => $"A: {_a}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 1;
        public readonly PixelFormat PixelFormat => new(new Guid("00000000-0000-0000-0000-0000000a0020"));
        public readonly bool SupportsTransparency => true;
    }
    [StructLayout(LayoutKind.Explicit, Size = 4)]
    public partial struct ColorCmyk32 : INaturalPixelInfo<ColorCmyk32>
    {
        [FieldOffset(0)] byte _c;
        [FieldOffset(1)] byte _m;
        [FieldOffset(2)] byte _y;
        [FieldOffset(3)] byte _k;
        [FieldOffset(0)] uint _whole;
        public ColorCmyk32(byte c, byte m, byte y, byte k) : this() { _c = c; _m = m; _y = y; _k = k; }
        public ColorCmyk32(uint cmyk) : this() => _whole = cmyk;
        public uint Cmyk { readonly get => _whole; set => _whole = value; }
        public static explicit operator uint(ColorCmyk32 color) => color._whole;
        public static explicit operator ColorCmyk32(uint v) => new(v);
        public static ColorCmyk32 FromUInt32(uint v) => new(v);
        public byte C { readonly get => _c; set => _c = value; }
        public byte M { readonly get => _m; set => _m = value; }
        public byte Y { readonly get => _y; set => _y = value; }
        public byte K { readonly get => _k; set => _k = value; }
        public byte this[int index] { readonly get => index switch { 0 => _c, 1 => _m, 2 => _y, 3 => _k, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _c = value; break; case 1: _m = value; break; case 2: _y = value; break; case 3: _k = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        internal static ColorCmyk32 Of(Turn t) { float k = 1 - MathF.Max(t.R, MathF.Max(t.G, t.B)), by = k >= 1 ? 0 : 1 / (1 - k); return new(Turn.B8((1 - t.R - k) * by), Turn.B8((1 - t.G - k) * by), Turn.B8((1 - t.B - k) * by), Turn.B8(k)); }
        internal readonly Turn T() { var k = 1 - _k / 255f; return new((1 - _c / 255f) * k, (1 - _m / 255f) * k, (1 - _y / 255f) * k, 1); }
        public readonly bool Equals(ColorCmyk32 o) => _c == o._c && _m == o._m && _y == o._y && _k == o._k;
        public override readonly bool Equals(object o) => o is ColorCmyk32 c && Equals(c);
        public static bool operator ==(ColorCmyk32 a, ColorCmyk32 b) => a.Equals(b);
        public static bool operator !=(ColorCmyk32 a, ColorCmyk32 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_c, _m, _y, _k);
        public override readonly string ToString() => $"C: {_c}, M: {_m}, Y: {_y}, K: {_k}";
        public readonly int BitsPerPixel => 32;
        public readonly int BytesPerPixel => 4;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc91c"));
        public readonly bool SupportsTransparency => false;
    }
    [StructLayout(LayoutKind.Explicit, Size = 8)]
    public partial struct ColorCmyk64 : INaturalPixelInfo<ColorCmyk64>
    {
        [FieldOffset(0)] ushort _c;
        [FieldOffset(2)] ushort _m;
        [FieldOffset(4)] ushort _y;
        [FieldOffset(6)] ushort _k;
        [FieldOffset(0)] ulong _whole;
        public ColorCmyk64(ushort c, ushort m, ushort y, ushort k) : this() { _c = c; _m = m; _y = y; _k = k; }
        public ColorCmyk64(ulong cmyk) : this() => _whole = cmyk;
        public ulong Cmyk { readonly get => _whole; set => _whole = value; }
        public static explicit operator ulong(ColorCmyk64 color) => color._whole;
        public static explicit operator ColorCmyk64(ulong v) => new(v);
        public static ColorCmyk64 FromUInt64(ulong v) => new(v);
        public ushort C { readonly get => _c; set => _c = value; }
        public ushort M { readonly get => _m; set => _m = value; }
        public ushort Y { readonly get => _y; set => _y = value; }
        public ushort K { readonly get => _k; set => _k = value; }
        public ushort this[int index] { readonly get => index switch { 0 => _c, 1 => _m, 2 => _y, 3 => _k, _ => throw new ArgumentOutOfRangeException(nameof(index)) }; set { switch (index) { case 0: _c = value; break; case 1: _m = value; break; case 2: _y = value; break; case 3: _k = value; break; default: throw new ArgumentOutOfRangeException(nameof(index)); } } }
        public static ColorCmyk64 FromCmyk(ushort c, ushort m, ushort y, ushort k) => new(c, m, y, k);
        public static implicit operator ColorCmyk64(ColorCmyk32 c) => new((ushort)(c.C * 257), (ushort)(c.M * 257), (ushort)(c.Y * 257), (ushort)(c.K * 257));
        internal static ColorCmyk64 Of(Turn t) { float k = 1 - MathF.Max(t.R, MathF.Max(t.G, t.B)), by = k >= 1 ? 0 : 1 / (1 - k); return new(Turn.S((1 - t.R - k) * by), Turn.S((1 - t.G - k) * by), Turn.S((1 - t.B - k) * by), Turn.S(k)); }
        internal readonly Turn T() { var k = 1 - _k / 65535f; return new((1 - _c / 65535f) * k, (1 - _m / 65535f) * k, (1 - _y / 65535f) * k, 1); }
        public readonly bool Equals(ColorCmyk64 o) => _c == o._c && _m == o._m && _y == o._y && _k == o._k;
        public override readonly bool Equals(object o) => o is ColorCmyk64 c && Equals(c);
        public static bool operator ==(ColorCmyk64 a, ColorCmyk64 b) => a.Equals(b);
        public static bool operator !=(ColorCmyk64 a, ColorCmyk64 b) => !a.Equals(b);
        public override readonly int GetHashCode() => HashCode.Combine(_c, _m, _y, _k);
        public override readonly string ToString() => $"C: {_c}, M: {_m}, Y: {_y}, K: {_k}";
        public readonly int BitsPerPixel => 64;
        public readonly int BytesPerPixel => 8;
        public readonly int ChannelCount => 4;
        public readonly PixelFormat PixelFormat => new(new Guid("6fddc324-4e03-4bfe-b185-3d77768dc91f"));
        public readonly bool SupportsTransparency => false;
    }
    public readonly partial struct SrgbColor : IEquatable<SrgbColor>
    {
        internal readonly Turn _t;
        internal SrgbColor(Turn t) => _t = t;
        internal Turn T() => _t;
        internal static SrgbColor Of(Turn t) => new(new Turn(t.R, t.G, t.B, 1));
        public LinearColor ToLinear() => new(_t.Linear());
        public static explicit operator SrgbColor(ColorBgr24 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorBgr32 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorBgr48 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorGray16 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorGray16Half c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorGray32Float c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorGray8 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb128Float c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb24 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb32 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb48 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb48Half c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb64 c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb64Half c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(ColorRgb96Float c) => SrgbColor.Of(c.T());
        public static explicit operator SrgbColor(LinearColor c) => c.ToSrgb();
        public static implicit operator ColorBgr24(SrgbColor c) => ColorBgr24.Of(c.T());
        public static implicit operator ColorBgr32(SrgbColor c) => ColorBgr32.Of(c.T());
        public static implicit operator ColorBgr48(SrgbColor c) => ColorBgr48.Of(c.T());
        public static implicit operator ColorBgra32(SrgbColor c) => ColorBgra32.Of(c.T());
        public static implicit operator ColorBgra64(SrgbColor c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorPbgra32(SrgbColor c) => ColorPbgra32.Of(c.T().Pre());
        public static implicit operator ColorPbgra64(SrgbColor c) => ColorPbgra64.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(SrgbColor c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba32(SrgbColor c) => ColorPrgba32.Of(c.T().Pre());
        public static implicit operator ColorPrgba64(SrgbColor c) => ColorPrgba64.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(SrgbColor c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorRgb128Float(SrgbColor c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb24(SrgbColor c) => ColorRgb24.Of(c.T());
        public static implicit operator ColorRgb32(SrgbColor c) => ColorRgb32.Of(c.T());
        public static implicit operator ColorRgb48(SrgbColor c) => ColorRgb48.Of(c.T());
        public static implicit operator ColorRgb48Half(SrgbColor c) => ColorRgb48Half.Of(c.T());
        public static implicit operator ColorRgb64(SrgbColor c) => ColorRgb64.Of(c.T());
        public static implicit operator ColorRgb64Half(SrgbColor c) => ColorRgb64Half.Of(c.T());
        public static implicit operator ColorRgb96Float(SrgbColor c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgba128Float(SrgbColor c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba32(SrgbColor c) => ColorRgba32.Of(c.T());
        public static implicit operator ColorRgba64(SrgbColor c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64Half(SrgbColor c) => ColorRgba64Half.Of(c.T());
        public static implicit operator Color(SrgbColor c) => Color.FromArgb(Turn.B8(c.T().A), Turn.B8(c.T().R), Turn.B8(c.T().G), Turn.B8(c.T().B));
        public bool Equals(SrgbColor o) => _t.R == o._t.R && _t.G == o._t.G && _t.B == o._t.B && _t.A == o._t.A;
        public override bool Equals(object o) => o is SrgbColor c && Equals(c);
        public static bool operator ==(SrgbColor a, SrgbColor b) => a.Equals(b);
        public static bool operator !=(SrgbColor a, SrgbColor b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(_t.R, _t.G, _t.B, _t.A);
    }
    public readonly partial struct SrgbColorA : IEquatable<SrgbColorA>
    {
        internal readonly Turn _t;
        internal SrgbColorA(Turn t) => _t = t;
        internal Turn T() => _t;
        internal static SrgbColorA Of(Turn t) => new(t);
        public LinearColorA ToLinear() => new(_t.Linear());
        public static implicit operator SrgbColorA(SrgbColor c) => new(c._t);
        public static explicit operator SrgbColorA(ColorBgr24 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorBgr32 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorBgr48 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorBgra32 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorBgra64 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorGray16 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorGray16Half c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorGray32Float c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorGray8 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorPbgra32 c) => SrgbColorA.Of(c.T().Plain());
        public static explicit operator SrgbColorA(ColorPbgra64 c) => SrgbColorA.Of(c.T().Plain());
        public static explicit operator SrgbColorA(ColorPrgba128Float c) => SrgbColorA.Of(c.T().Plain());
        public static explicit operator SrgbColorA(ColorPrgba32 c) => SrgbColorA.Of(c.T().Plain());
        public static explicit operator SrgbColorA(ColorPrgba64 c) => SrgbColorA.Of(c.T().Plain());
        public static explicit operator SrgbColorA(ColorPrgba64Half c) => SrgbColorA.Of(c.T().Plain());
        public static explicit operator SrgbColorA(ColorRgb128Float c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgb24 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgb32 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgb48 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgb48Half c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgb64 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgb64Half c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgb96Float c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgba128Float c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgba32 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgba64 c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(ColorRgba64Half c) => SrgbColorA.Of(c.T());
        public static explicit operator SrgbColorA(LinearColorA c) => c.ToSrgb();
        public static explicit operator SrgbColorA(Color c) => SrgbColorA.Of(new Turn(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f));
        public static implicit operator ColorBgra32(SrgbColorA c) => ColorBgra32.Of(c.T());
        public static implicit operator ColorBgra64(SrgbColorA c) => ColorBgra64.Of(c.T());
        public static implicit operator ColorPbgra32(SrgbColorA c) => ColorPbgra32.Of(c.T().Pre());
        public static implicit operator ColorPbgra64(SrgbColorA c) => ColorPbgra64.Of(c.T().Pre());
        public static implicit operator ColorPrgba128Float(SrgbColorA c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba32(SrgbColorA c) => ColorPrgba32.Of(c.T().Pre());
        public static implicit operator ColorPrgba64(SrgbColorA c) => ColorPrgba64.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(SrgbColorA c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorRgba128Float(SrgbColorA c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba32(SrgbColorA c) => ColorRgba32.Of(c.T());
        public static implicit operator ColorRgba64(SrgbColorA c) => ColorRgba64.Of(c.T());
        public static implicit operator ColorRgba64Half(SrgbColorA c) => ColorRgba64Half.Of(c.T());
        public static implicit operator Color(SrgbColorA c) => Color.FromArgb(Turn.B8(c.T().A), Turn.B8(c.T().R), Turn.B8(c.T().G), Turn.B8(c.T().B));
        public bool Equals(SrgbColorA o) => _t.R == o._t.R && _t.G == o._t.G && _t.B == o._t.B && _t.A == o._t.A;
        public override bool Equals(object o) => o is SrgbColorA c && Equals(c);
        public static bool operator ==(SrgbColorA a, SrgbColorA b) => a.Equals(b);
        public static bool operator !=(SrgbColorA a, SrgbColorA b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(_t.R, _t.G, _t.B, _t.A);
    }
    public readonly partial struct LinearColor : IEquatable<LinearColor>
    {
        internal readonly Turn _t;
        internal LinearColor(Turn t) => _t = t;
        internal Turn T() => _t;
        internal static LinearColor Of(Turn t) => new(new Turn(t.R, t.G, t.B, 1));
        public SrgbColor ToSrgb() => new(_t.Srgb());
        public static explicit operator LinearColor(ColorGray16Half c) => LinearColor.Of(c.T());
        public static explicit operator LinearColor(ColorGray32Float c) => LinearColor.Of(c.T());
        public static explicit operator LinearColor(ColorRgb128Float c) => LinearColor.Of(c.T());
        public static explicit operator LinearColor(ColorRgb48Half c) => LinearColor.Of(c.T());
        public static explicit operator LinearColor(ColorRgb64Half c) => LinearColor.Of(c.T());
        public static explicit operator LinearColor(ColorRgb96Float c) => LinearColor.Of(c.T());
        public static explicit operator LinearColor(SrgbColor c) => c.ToLinear();
        public static implicit operator ColorPrgba128Float(LinearColor c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(LinearColor c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorRgb128Float(LinearColor c) => ColorRgb128Float.Of(c.T());
        public static implicit operator ColorRgb48Half(LinearColor c) => ColorRgb48Half.Of(c.T());
        public static implicit operator ColorRgb64Half(LinearColor c) => ColorRgb64Half.Of(c.T());
        public static implicit operator ColorRgb96Float(LinearColor c) => ColorRgb96Float.Of(c.T());
        public static implicit operator ColorRgba128Float(LinearColor c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba64Half(LinearColor c) => ColorRgba64Half.Of(c.T());
        public bool Equals(LinearColor o) => _t.R == o._t.R && _t.G == o._t.G && _t.B == o._t.B && _t.A == o._t.A;
        public override bool Equals(object o) => o is LinearColor c && Equals(c);
        public static bool operator ==(LinearColor a, LinearColor b) => a.Equals(b);
        public static bool operator !=(LinearColor a, LinearColor b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(_t.R, _t.G, _t.B, _t.A);
    }
    public readonly partial struct LinearColorA : IEquatable<LinearColorA>
    {
        internal readonly Turn _t;
        internal LinearColorA(Turn t) => _t = t;
        internal Turn T() => _t;
        internal static LinearColorA Of(Turn t) => new(t);
        public SrgbColorA ToSrgb() => new(_t.Srgb());
        public static implicit operator LinearColorA(LinearColor c) => new(c._t);
        public static explicit operator LinearColorA(ColorGray16Half c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(ColorGray32Float c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(ColorPrgba128Float c) => LinearColorA.Of(c.T().Plain());
        public static explicit operator LinearColorA(ColorPrgba64Half c) => LinearColorA.Of(c.T().Plain());
        public static explicit operator LinearColorA(ColorRgb128Float c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(ColorRgb48Half c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(ColorRgb64Half c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(ColorRgb96Float c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(ColorRgba128Float c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(ColorRgba64Half c) => LinearColorA.Of(c.T());
        public static explicit operator LinearColorA(SrgbColorA c) => c.ToLinear();
        public static implicit operator ColorPrgba128Float(LinearColorA c) => ColorPrgba128Float.Of(c.T().Pre());
        public static implicit operator ColorPrgba64Half(LinearColorA c) => ColorPrgba64Half.Of(c.T().Pre());
        public static implicit operator ColorRgba128Float(LinearColorA c) => ColorRgba128Float.Of(c.T());
        public static implicit operator ColorRgba64Half(LinearColorA c) => ColorRgba64Half.Of(c.T());
        public bool Equals(LinearColorA o) => _t.R == o._t.R && _t.G == o._t.G && _t.B == o._t.B && _t.A == o._t.A;
        public override bool Equals(object o) => o is LinearColorA c && Equals(c);
        public static bool operator ==(LinearColorA a, LinearColorA b) => a.Equals(b);
        public static bool operator !=(LinearColorA a, LinearColorA b) => !a.Equals(b);
        public override int GetHashCode() => HashCode.Combine(_t.R, _t.G, _t.B, _t.A);
    }
    public static partial class SrgbColors
    {
        public static SrgbColor AliceBlue => new SrgbColor(new Turn(240 / 255f, 248 / 255f, 255 / 255f, 1));
        public static SrgbColor AntiqueWhite => new SrgbColor(new Turn(250 / 255f, 235 / 255f, 215 / 255f, 1));
        public static SrgbColor Aqua => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 255 / 255f, 1));
        public static SrgbColor Aquamarine => new SrgbColor(new Turn(127 / 255f, 255 / 255f, 212 / 255f, 1));
        public static SrgbColor Azure => new SrgbColor(new Turn(240 / 255f, 255 / 255f, 255 / 255f, 1));
        public static SrgbColor Beige => new SrgbColor(new Turn(245 / 255f, 245 / 255f, 220 / 255f, 1));
        public static SrgbColor Bisque => new SrgbColor(new Turn(255 / 255f, 228 / 255f, 196 / 255f, 1));
        public static SrgbColor Black => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 0 / 255f, 1));
        public static SrgbColor BlanchedAlmond => new SrgbColor(new Turn(255 / 255f, 235 / 255f, 205 / 255f, 1));
        public static SrgbColor Blue => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 255 / 255f, 1));
        public static SrgbColor BlueViolet => new SrgbColor(new Turn(138 / 255f, 43 / 255f, 226 / 255f, 1));
        public static SrgbColor Brown => new SrgbColor(new Turn(165 / 255f, 42 / 255f, 42 / 255f, 1));
        public static SrgbColor BurlyWood => new SrgbColor(new Turn(222 / 255f, 184 / 255f, 135 / 255f, 1));
        public static SrgbColor CadetBlue => new SrgbColor(new Turn(95 / 255f, 158 / 255f, 160 / 255f, 1));
        public static SrgbColor Chartreuse => new SrgbColor(new Turn(127 / 255f, 255 / 255f, 0 / 255f, 1));
        public static SrgbColor Chocolate => new SrgbColor(new Turn(210 / 255f, 105 / 255f, 30 / 255f, 1));
        public static SrgbColor Coral => new SrgbColor(new Turn(255 / 255f, 127 / 255f, 80 / 255f, 1));
        public static SrgbColor CornflowerBlue => new SrgbColor(new Turn(100 / 255f, 149 / 255f, 237 / 255f, 1));
        public static SrgbColor Cornsilk => new SrgbColor(new Turn(255 / 255f, 248 / 255f, 220 / 255f, 1));
        public static SrgbColor Crimson => new SrgbColor(new Turn(220 / 255f, 20 / 255f, 60 / 255f, 1));
        public static SrgbColor Cyan => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 255 / 255f, 1));
        public static SrgbColor DarkBlue => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 139 / 255f, 1));
        public static SrgbColor DarkCyan => new SrgbColor(new Turn(0 / 255f, 139 / 255f, 139 / 255f, 1));
        public static SrgbColor DarkGoldenrod => new SrgbColor(new Turn(184 / 255f, 134 / 255f, 11 / 255f, 1));
        public static SrgbColor DarkGray => new SrgbColor(new Turn(169 / 255f, 169 / 255f, 169 / 255f, 1));
        public static SrgbColor DarkGreen => new SrgbColor(new Turn(0 / 255f, 100 / 255f, 0 / 255f, 1));
        public static SrgbColor DarkKhaki => new SrgbColor(new Turn(189 / 255f, 183 / 255f, 107 / 255f, 1));
        public static SrgbColor DarkMagenta => new SrgbColor(new Turn(139 / 255f, 0 / 255f, 139 / 255f, 1));
        public static SrgbColor DarkOliveGreen => new SrgbColor(new Turn(85 / 255f, 107 / 255f, 47 / 255f, 1));
        public static SrgbColor DarkOrange => new SrgbColor(new Turn(255 / 255f, 140 / 255f, 0 / 255f, 1));
        public static SrgbColor DarkOrchid => new SrgbColor(new Turn(153 / 255f, 50 / 255f, 204 / 255f, 1));
        public static SrgbColor DarkRed => new SrgbColor(new Turn(139 / 255f, 0 / 255f, 0 / 255f, 1));
        public static SrgbColor DarkSalmon => new SrgbColor(new Turn(233 / 255f, 150 / 255f, 122 / 255f, 1));
        public static SrgbColor DarkSeaGreen => new SrgbColor(new Turn(143 / 255f, 188 / 255f, 143 / 255f, 1));
        public static SrgbColor DarkSlateBlue => new SrgbColor(new Turn(72 / 255f, 61 / 255f, 139 / 255f, 1));
        public static SrgbColor DarkSlateGray => new SrgbColor(new Turn(47 / 255f, 79 / 255f, 79 / 255f, 1));
        public static SrgbColor DarkTurquoise => new SrgbColor(new Turn(0 / 255f, 206 / 255f, 209 / 255f, 1));
        public static SrgbColor DarkViolet => new SrgbColor(new Turn(148 / 255f, 0 / 255f, 211 / 255f, 1));
        public static SrgbColor DeepPink => new SrgbColor(new Turn(255 / 255f, 20 / 255f, 147 / 255f, 1));
        public static SrgbColor DeepSkyBlue => new SrgbColor(new Turn(0 / 255f, 191 / 255f, 255 / 255f, 1));
        public static SrgbColor DimGray => new SrgbColor(new Turn(105 / 255f, 105 / 255f, 105 / 255f, 1));
        public static SrgbColor DodgerBlue => new SrgbColor(new Turn(30 / 255f, 144 / 255f, 255 / 255f, 1));
        public static SrgbColor Firebrick => new SrgbColor(new Turn(178 / 255f, 34 / 255f, 34 / 255f, 1));
        public static SrgbColor FloralWhite => new SrgbColor(new Turn(255 / 255f, 250 / 255f, 240 / 255f, 1));
        public static SrgbColor ForestGreen => new SrgbColor(new Turn(34 / 255f, 139 / 255f, 34 / 255f, 1));
        public static SrgbColor Fuchsia => new SrgbColor(new Turn(255 / 255f, 0 / 255f, 255 / 255f, 1));
        public static SrgbColor Gainsboro => new SrgbColor(new Turn(220 / 255f, 220 / 255f, 220 / 255f, 1));
        public static SrgbColor GhostWhite => new SrgbColor(new Turn(248 / 255f, 248 / 255f, 255 / 255f, 1));
        public static SrgbColor Gold => new SrgbColor(new Turn(255 / 255f, 215 / 255f, 0 / 255f, 1));
        public static SrgbColor Goldenrod => new SrgbColor(new Turn(218 / 255f, 165 / 255f, 32 / 255f, 1));
        public static SrgbColor Gray => new SrgbColor(new Turn(128 / 255f, 128 / 255f, 128 / 255f, 1));
        public static SrgbColor Green => new SrgbColor(new Turn(0 / 255f, 128 / 255f, 0 / 255f, 1));
        public static SrgbColor GreenYellow => new SrgbColor(new Turn(173 / 255f, 255 / 255f, 47 / 255f, 1));
        public static SrgbColor Honeydew => new SrgbColor(new Turn(240 / 255f, 255 / 255f, 240 / 255f, 1));
        public static SrgbColor HotPink => new SrgbColor(new Turn(255 / 255f, 105 / 255f, 180 / 255f, 1));
        public static SrgbColor IndianRed => new SrgbColor(new Turn(205 / 255f, 92 / 255f, 92 / 255f, 1));
        public static SrgbColor Indigo => new SrgbColor(new Turn(75 / 255f, 0 / 255f, 130 / 255f, 1));
        public static SrgbColor Ivory => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 240 / 255f, 1));
        public static SrgbColor Khaki => new SrgbColor(new Turn(240 / 255f, 230 / 255f, 140 / 255f, 1));
        public static SrgbColor Lavender => new SrgbColor(new Turn(230 / 255f, 230 / 255f, 250 / 255f, 1));
        public static SrgbColor LavenderBlush => new SrgbColor(new Turn(255 / 255f, 240 / 255f, 245 / 255f, 1));
        public static SrgbColor LawnGreen => new SrgbColor(new Turn(124 / 255f, 252 / 255f, 0 / 255f, 1));
        public static SrgbColor LemonChiffon => new SrgbColor(new Turn(255 / 255f, 250 / 255f, 205 / 255f, 1));
        public static SrgbColor LightBlue => new SrgbColor(new Turn(173 / 255f, 216 / 255f, 230 / 255f, 1));
        public static SrgbColor LightCoral => new SrgbColor(new Turn(240 / 255f, 128 / 255f, 128 / 255f, 1));
        public static SrgbColor LightCyan => new SrgbColor(new Turn(224 / 255f, 255 / 255f, 255 / 255f, 1));
        public static SrgbColor LightGoldenrodYellow => new SrgbColor(new Turn(250 / 255f, 250 / 255f, 210 / 255f, 1));
        public static SrgbColor LightGray => new SrgbColor(new Turn(211 / 255f, 211 / 255f, 211 / 255f, 1));
        public static SrgbColor LightGreen => new SrgbColor(new Turn(144 / 255f, 238 / 255f, 144 / 255f, 1));
        public static SrgbColor LightPink => new SrgbColor(new Turn(255 / 255f, 182 / 255f, 193 / 255f, 1));
        public static SrgbColor LightSalmon => new SrgbColor(new Turn(255 / 255f, 160 / 255f, 122 / 255f, 1));
        public static SrgbColor LightSeaGreen => new SrgbColor(new Turn(32 / 255f, 178 / 255f, 170 / 255f, 1));
        public static SrgbColor LightSkyBlue => new SrgbColor(new Turn(135 / 255f, 206 / 255f, 250 / 255f, 1));
        public static SrgbColor LightSlateGray => new SrgbColor(new Turn(119 / 255f, 136 / 255f, 153 / 255f, 1));
        public static SrgbColor LightSteelBlue => new SrgbColor(new Turn(176 / 255f, 196 / 255f, 222 / 255f, 1));
        public static SrgbColor LightYellow => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 224 / 255f, 1));
        public static SrgbColor Lime => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 0 / 255f, 1));
        public static SrgbColor LimeGreen => new SrgbColor(new Turn(50 / 255f, 205 / 255f, 50 / 255f, 1));
        public static SrgbColor Linen => new SrgbColor(new Turn(250 / 255f, 240 / 255f, 230 / 255f, 1));
        public static SrgbColor Magenta => new SrgbColor(new Turn(255 / 255f, 0 / 255f, 255 / 255f, 1));
        public static SrgbColor Maroon => new SrgbColor(new Turn(128 / 255f, 0 / 255f, 0 / 255f, 1));
        public static SrgbColor MediumAquamarine => new SrgbColor(new Turn(102 / 255f, 205 / 255f, 170 / 255f, 1));
        public static SrgbColor MediumBlue => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 205 / 255f, 1));
        public static SrgbColor MediumOrchid => new SrgbColor(new Turn(186 / 255f, 85 / 255f, 211 / 255f, 1));
        public static SrgbColor MediumPurple => new SrgbColor(new Turn(147 / 255f, 112 / 255f, 219 / 255f, 1));
        public static SrgbColor MediumSeaGreen => new SrgbColor(new Turn(60 / 255f, 179 / 255f, 113 / 255f, 1));
        public static SrgbColor MediumSlateBlue => new SrgbColor(new Turn(123 / 255f, 104 / 255f, 238 / 255f, 1));
        public static SrgbColor MediumSpringGreen => new SrgbColor(new Turn(0 / 255f, 250 / 255f, 154 / 255f, 1));
        public static SrgbColor MediumTurquoise => new SrgbColor(new Turn(72 / 255f, 209 / 255f, 204 / 255f, 1));
        public static SrgbColor MediumVioletRed => new SrgbColor(new Turn(199 / 255f, 21 / 255f, 133 / 255f, 1));
        public static SrgbColor MidnightBlue => new SrgbColor(new Turn(25 / 255f, 25 / 255f, 112 / 255f, 1));
        public static SrgbColor MintCream => new SrgbColor(new Turn(245 / 255f, 255 / 255f, 250 / 255f, 1));
        public static SrgbColor MistyRose => new SrgbColor(new Turn(255 / 255f, 228 / 255f, 225 / 255f, 1));
        public static SrgbColor Moccasin => new SrgbColor(new Turn(255 / 255f, 228 / 255f, 181 / 255f, 1));
        public static SrgbColor NavajoWhite => new SrgbColor(new Turn(255 / 255f, 222 / 255f, 173 / 255f, 1));
        public static SrgbColor Navy => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 128 / 255f, 1));
        public static SrgbColor OldLace => new SrgbColor(new Turn(253 / 255f, 245 / 255f, 230 / 255f, 1));
        public static SrgbColor Olive => new SrgbColor(new Turn(128 / 255f, 128 / 255f, 0 / 255f, 1));
        public static SrgbColor OliveDrab => new SrgbColor(new Turn(107 / 255f, 142 / 255f, 35 / 255f, 1));
        public static SrgbColor Orange => new SrgbColor(new Turn(255 / 255f, 165 / 255f, 0 / 255f, 1));
        public static SrgbColor OrangeRed => new SrgbColor(new Turn(255 / 255f, 69 / 255f, 0 / 255f, 1));
        public static SrgbColor Orchid => new SrgbColor(new Turn(218 / 255f, 112 / 255f, 214 / 255f, 1));
        public static SrgbColor PaleGoldenrod => new SrgbColor(new Turn(238 / 255f, 232 / 255f, 170 / 255f, 1));
        public static SrgbColor PaleGreen => new SrgbColor(new Turn(152 / 255f, 251 / 255f, 152 / 255f, 1));
        public static SrgbColor PaleTurquoise => new SrgbColor(new Turn(175 / 255f, 238 / 255f, 238 / 255f, 1));
        public static SrgbColor PaleVioletRed => new SrgbColor(new Turn(219 / 255f, 112 / 255f, 147 / 255f, 1));
        public static SrgbColor PapayaWhip => new SrgbColor(new Turn(255 / 255f, 239 / 255f, 213 / 255f, 1));
        public static SrgbColor PeachPuff => new SrgbColor(new Turn(255 / 255f, 218 / 255f, 185 / 255f, 1));
        public static SrgbColor Peru => new SrgbColor(new Turn(205 / 255f, 133 / 255f, 63 / 255f, 1));
        public static SrgbColor Pink => new SrgbColor(new Turn(255 / 255f, 192 / 255f, 203 / 255f, 1));
        public static SrgbColor Plum => new SrgbColor(new Turn(221 / 255f, 160 / 255f, 221 / 255f, 1));
        public static SrgbColor PowderBlue => new SrgbColor(new Turn(176 / 255f, 224 / 255f, 230 / 255f, 1));
        public static SrgbColor Purple => new SrgbColor(new Turn(128 / 255f, 0 / 255f, 128 / 255f, 1));
        public static SrgbColor Red => new SrgbColor(new Turn(255 / 255f, 0 / 255f, 0 / 255f, 1));
        public static SrgbColor RosyBrown => new SrgbColor(new Turn(188 / 255f, 143 / 255f, 143 / 255f, 1));
        public static SrgbColor RoyalBlue => new SrgbColor(new Turn(65 / 255f, 105 / 255f, 225 / 255f, 1));
        public static SrgbColor SaddleBrown => new SrgbColor(new Turn(139 / 255f, 69 / 255f, 19 / 255f, 1));
        public static SrgbColor Salmon => new SrgbColor(new Turn(250 / 255f, 128 / 255f, 114 / 255f, 1));
        public static SrgbColor SandyBrown => new SrgbColor(new Turn(244 / 255f, 164 / 255f, 96 / 255f, 1));
        public static SrgbColor SeaGreen => new SrgbColor(new Turn(46 / 255f, 139 / 255f, 87 / 255f, 1));
        public static SrgbColor SeaShell => new SrgbColor(new Turn(255 / 255f, 245 / 255f, 238 / 255f, 1));
        public static SrgbColor Sienna => new SrgbColor(new Turn(160 / 255f, 82 / 255f, 45 / 255f, 1));
        public static SrgbColor Silver => new SrgbColor(new Turn(192 / 255f, 192 / 255f, 192 / 255f, 1));
        public static SrgbColor SkyBlue => new SrgbColor(new Turn(135 / 255f, 206 / 255f, 235 / 255f, 1));
        public static SrgbColor SlateBlue => new SrgbColor(new Turn(106 / 255f, 90 / 255f, 205 / 255f, 1));
        public static SrgbColor SlateGray => new SrgbColor(new Turn(112 / 255f, 128 / 255f, 144 / 255f, 1));
        public static SrgbColor Snow => new SrgbColor(new Turn(255 / 255f, 250 / 255f, 250 / 255f, 1));
        public static SrgbColor SpringGreen => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 127 / 255f, 1));
        public static SrgbColor SteelBlue => new SrgbColor(new Turn(70 / 255f, 130 / 255f, 180 / 255f, 1));
        public static SrgbColor Tan => new SrgbColor(new Turn(210 / 255f, 180 / 255f, 140 / 255f, 1));
        public static SrgbColor Teal => new SrgbColor(new Turn(0 / 255f, 128 / 255f, 128 / 255f, 1));
        public static SrgbColor Thistle => new SrgbColor(new Turn(216 / 255f, 191 / 255f, 216 / 255f, 1));
        public static SrgbColor Tomato => new SrgbColor(new Turn(255 / 255f, 99 / 255f, 71 / 255f, 1));
        public static SrgbColorA Transparent => new SrgbColorA(new Turn(255 / 255f, 255 / 255f, 255 / 255f, 0));
        public static SrgbColor Turquoise => new SrgbColor(new Turn(64 / 255f, 224 / 255f, 208 / 255f, 1));
        public static SrgbColor Violet => new SrgbColor(new Turn(238 / 255f, 130 / 255f, 238 / 255f, 1));
        public static SrgbColor Wheat => new SrgbColor(new Turn(245 / 255f, 222 / 255f, 179 / 255f, 1));
        public static SrgbColor White => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 255 / 255f, 1));
        public static SrgbColor WhiteSmoke => new SrgbColor(new Turn(245 / 255f, 245 / 255f, 245 / 255f, 1));
        public static SrgbColor Yellow => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 0 / 255f, 1));
        public static SrgbColor YellowGreen => new SrgbColor(new Turn(154 / 255f, 205 / 255f, 50 / 255f, 1));
    }
    public static partial class LinearColors
    {
        public static LinearColor AliceBlue => new SrgbColor(new Turn(240 / 255f, 248 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor AntiqueWhite => new SrgbColor(new Turn(250 / 255f, 235 / 255f, 215 / 255f, 1)).ToLinear();
        public static LinearColor Aqua => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor Aquamarine => new SrgbColor(new Turn(127 / 255f, 255 / 255f, 212 / 255f, 1)).ToLinear();
        public static LinearColor Azure => new SrgbColor(new Turn(240 / 255f, 255 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor Beige => new SrgbColor(new Turn(245 / 255f, 245 / 255f, 220 / 255f, 1)).ToLinear();
        public static LinearColor Bisque => new SrgbColor(new Turn(255 / 255f, 228 / 255f, 196 / 255f, 1)).ToLinear();
        public static LinearColor Black => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor BlanchedAlmond => new SrgbColor(new Turn(255 / 255f, 235 / 255f, 205 / 255f, 1)).ToLinear();
        public static LinearColor Blue => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor BlueViolet => new SrgbColor(new Turn(138 / 255f, 43 / 255f, 226 / 255f, 1)).ToLinear();
        public static LinearColor Brown => new SrgbColor(new Turn(165 / 255f, 42 / 255f, 42 / 255f, 1)).ToLinear();
        public static LinearColor BurlyWood => new SrgbColor(new Turn(222 / 255f, 184 / 255f, 135 / 255f, 1)).ToLinear();
        public static LinearColor CadetBlue => new SrgbColor(new Turn(95 / 255f, 158 / 255f, 160 / 255f, 1)).ToLinear();
        public static LinearColor Chartreuse => new SrgbColor(new Turn(127 / 255f, 255 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor Chocolate => new SrgbColor(new Turn(210 / 255f, 105 / 255f, 30 / 255f, 1)).ToLinear();
        public static LinearColor Coral => new SrgbColor(new Turn(255 / 255f, 127 / 255f, 80 / 255f, 1)).ToLinear();
        public static LinearColor CornflowerBlue => new SrgbColor(new Turn(100 / 255f, 149 / 255f, 237 / 255f, 1)).ToLinear();
        public static LinearColor Cornsilk => new SrgbColor(new Turn(255 / 255f, 248 / 255f, 220 / 255f, 1)).ToLinear();
        public static LinearColor Crimson => new SrgbColor(new Turn(220 / 255f, 20 / 255f, 60 / 255f, 1)).ToLinear();
        public static LinearColor Cyan => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor DarkBlue => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 139 / 255f, 1)).ToLinear();
        public static LinearColor DarkCyan => new SrgbColor(new Turn(0 / 255f, 139 / 255f, 139 / 255f, 1)).ToLinear();
        public static LinearColor DarkGoldenrod => new SrgbColor(new Turn(184 / 255f, 134 / 255f, 11 / 255f, 1)).ToLinear();
        public static LinearColor DarkGray => new SrgbColor(new Turn(169 / 255f, 169 / 255f, 169 / 255f, 1)).ToLinear();
        public static LinearColor DarkGreen => new SrgbColor(new Turn(0 / 255f, 100 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor DarkKhaki => new SrgbColor(new Turn(189 / 255f, 183 / 255f, 107 / 255f, 1)).ToLinear();
        public static LinearColor DarkMagenta => new SrgbColor(new Turn(139 / 255f, 0 / 255f, 139 / 255f, 1)).ToLinear();
        public static LinearColor DarkOliveGreen => new SrgbColor(new Turn(85 / 255f, 107 / 255f, 47 / 255f, 1)).ToLinear();
        public static LinearColor DarkOrange => new SrgbColor(new Turn(255 / 255f, 140 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor DarkOrchid => new SrgbColor(new Turn(153 / 255f, 50 / 255f, 204 / 255f, 1)).ToLinear();
        public static LinearColor DarkRed => new SrgbColor(new Turn(139 / 255f, 0 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor DarkSalmon => new SrgbColor(new Turn(233 / 255f, 150 / 255f, 122 / 255f, 1)).ToLinear();
        public static LinearColor DarkSeaGreen => new SrgbColor(new Turn(143 / 255f, 188 / 255f, 143 / 255f, 1)).ToLinear();
        public static LinearColor DarkSlateBlue => new SrgbColor(new Turn(72 / 255f, 61 / 255f, 139 / 255f, 1)).ToLinear();
        public static LinearColor DarkSlateGray => new SrgbColor(new Turn(47 / 255f, 79 / 255f, 79 / 255f, 1)).ToLinear();
        public static LinearColor DarkTurquoise => new SrgbColor(new Turn(0 / 255f, 206 / 255f, 209 / 255f, 1)).ToLinear();
        public static LinearColor DarkViolet => new SrgbColor(new Turn(148 / 255f, 0 / 255f, 211 / 255f, 1)).ToLinear();
        public static LinearColor DeepPink => new SrgbColor(new Turn(255 / 255f, 20 / 255f, 147 / 255f, 1)).ToLinear();
        public static LinearColor DeepSkyBlue => new SrgbColor(new Turn(0 / 255f, 191 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor DimGray => new SrgbColor(new Turn(105 / 255f, 105 / 255f, 105 / 255f, 1)).ToLinear();
        public static LinearColor DodgerBlue => new SrgbColor(new Turn(30 / 255f, 144 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor Firebrick => new SrgbColor(new Turn(178 / 255f, 34 / 255f, 34 / 255f, 1)).ToLinear();
        public static LinearColor FloralWhite => new SrgbColor(new Turn(255 / 255f, 250 / 255f, 240 / 255f, 1)).ToLinear();
        public static LinearColor ForestGreen => new SrgbColor(new Turn(34 / 255f, 139 / 255f, 34 / 255f, 1)).ToLinear();
        public static LinearColor Fuchsia => new SrgbColor(new Turn(255 / 255f, 0 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor Gainsboro => new SrgbColor(new Turn(220 / 255f, 220 / 255f, 220 / 255f, 1)).ToLinear();
        public static LinearColor GhostWhite => new SrgbColor(new Turn(248 / 255f, 248 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor Gold => new SrgbColor(new Turn(255 / 255f, 215 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor Goldenrod => new SrgbColor(new Turn(218 / 255f, 165 / 255f, 32 / 255f, 1)).ToLinear();
        public static LinearColor Gray => new SrgbColor(new Turn(128 / 255f, 128 / 255f, 128 / 255f, 1)).ToLinear();
        public static LinearColor Green => new SrgbColor(new Turn(0 / 255f, 128 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor GreenYellow => new SrgbColor(new Turn(173 / 255f, 255 / 255f, 47 / 255f, 1)).ToLinear();
        public static LinearColor Honeydew => new SrgbColor(new Turn(240 / 255f, 255 / 255f, 240 / 255f, 1)).ToLinear();
        public static LinearColor HotPink => new SrgbColor(new Turn(255 / 255f, 105 / 255f, 180 / 255f, 1)).ToLinear();
        public static LinearColor IndianRed => new SrgbColor(new Turn(205 / 255f, 92 / 255f, 92 / 255f, 1)).ToLinear();
        public static LinearColor Indigo => new SrgbColor(new Turn(75 / 255f, 0 / 255f, 130 / 255f, 1)).ToLinear();
        public static LinearColor Ivory => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 240 / 255f, 1)).ToLinear();
        public static LinearColor Khaki => new SrgbColor(new Turn(240 / 255f, 230 / 255f, 140 / 255f, 1)).ToLinear();
        public static LinearColor Lavender => new SrgbColor(new Turn(230 / 255f, 230 / 255f, 250 / 255f, 1)).ToLinear();
        public static LinearColor LavenderBlush => new SrgbColor(new Turn(255 / 255f, 240 / 255f, 245 / 255f, 1)).ToLinear();
        public static LinearColor LawnGreen => new SrgbColor(new Turn(124 / 255f, 252 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor LemonChiffon => new SrgbColor(new Turn(255 / 255f, 250 / 255f, 205 / 255f, 1)).ToLinear();
        public static LinearColor LightBlue => new SrgbColor(new Turn(173 / 255f, 216 / 255f, 230 / 255f, 1)).ToLinear();
        public static LinearColor LightCoral => new SrgbColor(new Turn(240 / 255f, 128 / 255f, 128 / 255f, 1)).ToLinear();
        public static LinearColor LightCyan => new SrgbColor(new Turn(224 / 255f, 255 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor LightGoldenrodYellow => new SrgbColor(new Turn(250 / 255f, 250 / 255f, 210 / 255f, 1)).ToLinear();
        public static LinearColor LightGray => new SrgbColor(new Turn(211 / 255f, 211 / 255f, 211 / 255f, 1)).ToLinear();
        public static LinearColor LightGreen => new SrgbColor(new Turn(144 / 255f, 238 / 255f, 144 / 255f, 1)).ToLinear();
        public static LinearColor LightPink => new SrgbColor(new Turn(255 / 255f, 182 / 255f, 193 / 255f, 1)).ToLinear();
        public static LinearColor LightSalmon => new SrgbColor(new Turn(255 / 255f, 160 / 255f, 122 / 255f, 1)).ToLinear();
        public static LinearColor LightSeaGreen => new SrgbColor(new Turn(32 / 255f, 178 / 255f, 170 / 255f, 1)).ToLinear();
        public static LinearColor LightSkyBlue => new SrgbColor(new Turn(135 / 255f, 206 / 255f, 250 / 255f, 1)).ToLinear();
        public static LinearColor LightSlateGray => new SrgbColor(new Turn(119 / 255f, 136 / 255f, 153 / 255f, 1)).ToLinear();
        public static LinearColor LightSteelBlue => new SrgbColor(new Turn(176 / 255f, 196 / 255f, 222 / 255f, 1)).ToLinear();
        public static LinearColor LightYellow => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 224 / 255f, 1)).ToLinear();
        public static LinearColor Lime => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor LimeGreen => new SrgbColor(new Turn(50 / 255f, 205 / 255f, 50 / 255f, 1)).ToLinear();
        public static LinearColor Linen => new SrgbColor(new Turn(250 / 255f, 240 / 255f, 230 / 255f, 1)).ToLinear();
        public static LinearColor Magenta => new SrgbColor(new Turn(255 / 255f, 0 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor Maroon => new SrgbColor(new Turn(128 / 255f, 0 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor MediumAquamarine => new SrgbColor(new Turn(102 / 255f, 205 / 255f, 170 / 255f, 1)).ToLinear();
        public static LinearColor MediumBlue => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 205 / 255f, 1)).ToLinear();
        public static LinearColor MediumOrchid => new SrgbColor(new Turn(186 / 255f, 85 / 255f, 211 / 255f, 1)).ToLinear();
        public static LinearColor MediumPurple => new SrgbColor(new Turn(147 / 255f, 112 / 255f, 219 / 255f, 1)).ToLinear();
        public static LinearColor MediumSeaGreen => new SrgbColor(new Turn(60 / 255f, 179 / 255f, 113 / 255f, 1)).ToLinear();
        public static LinearColor MediumSlateBlue => new SrgbColor(new Turn(123 / 255f, 104 / 255f, 238 / 255f, 1)).ToLinear();
        public static LinearColor MediumSpringGreen => new SrgbColor(new Turn(0 / 255f, 250 / 255f, 154 / 255f, 1)).ToLinear();
        public static LinearColor MediumTurquoise => new SrgbColor(new Turn(72 / 255f, 209 / 255f, 204 / 255f, 1)).ToLinear();
        public static LinearColor MediumVioletRed => new SrgbColor(new Turn(199 / 255f, 21 / 255f, 133 / 255f, 1)).ToLinear();
        public static LinearColor MidnightBlue => new SrgbColor(new Turn(25 / 255f, 25 / 255f, 112 / 255f, 1)).ToLinear();
        public static LinearColor MintCream => new SrgbColor(new Turn(245 / 255f, 255 / 255f, 250 / 255f, 1)).ToLinear();
        public static LinearColor MistyRose => new SrgbColor(new Turn(255 / 255f, 228 / 255f, 225 / 255f, 1)).ToLinear();
        public static LinearColor Moccasin => new SrgbColor(new Turn(255 / 255f, 228 / 255f, 181 / 255f, 1)).ToLinear();
        public static LinearColor NavajoWhite => new SrgbColor(new Turn(255 / 255f, 222 / 255f, 173 / 255f, 1)).ToLinear();
        public static LinearColor Navy => new SrgbColor(new Turn(0 / 255f, 0 / 255f, 128 / 255f, 1)).ToLinear();
        public static LinearColor OldLace => new SrgbColor(new Turn(253 / 255f, 245 / 255f, 230 / 255f, 1)).ToLinear();
        public static LinearColor Olive => new SrgbColor(new Turn(128 / 255f, 128 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor OliveDrab => new SrgbColor(new Turn(107 / 255f, 142 / 255f, 35 / 255f, 1)).ToLinear();
        public static LinearColor Orange => new SrgbColor(new Turn(255 / 255f, 165 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor OrangeRed => new SrgbColor(new Turn(255 / 255f, 69 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor Orchid => new SrgbColor(new Turn(218 / 255f, 112 / 255f, 214 / 255f, 1)).ToLinear();
        public static LinearColor PaleGoldenrod => new SrgbColor(new Turn(238 / 255f, 232 / 255f, 170 / 255f, 1)).ToLinear();
        public static LinearColor PaleGreen => new SrgbColor(new Turn(152 / 255f, 251 / 255f, 152 / 255f, 1)).ToLinear();
        public static LinearColor PaleTurquoise => new SrgbColor(new Turn(175 / 255f, 238 / 255f, 238 / 255f, 1)).ToLinear();
        public static LinearColor PaleVioletRed => new SrgbColor(new Turn(219 / 255f, 112 / 255f, 147 / 255f, 1)).ToLinear();
        public static LinearColor PapayaWhip => new SrgbColor(new Turn(255 / 255f, 239 / 255f, 213 / 255f, 1)).ToLinear();
        public static LinearColor PeachPuff => new SrgbColor(new Turn(255 / 255f, 218 / 255f, 185 / 255f, 1)).ToLinear();
        public static LinearColor Peru => new SrgbColor(new Turn(205 / 255f, 133 / 255f, 63 / 255f, 1)).ToLinear();
        public static LinearColor Pink => new SrgbColor(new Turn(255 / 255f, 192 / 255f, 203 / 255f, 1)).ToLinear();
        public static LinearColor Plum => new SrgbColor(new Turn(221 / 255f, 160 / 255f, 221 / 255f, 1)).ToLinear();
        public static LinearColor PowderBlue => new SrgbColor(new Turn(176 / 255f, 224 / 255f, 230 / 255f, 1)).ToLinear();
        public static LinearColor Purple => new SrgbColor(new Turn(128 / 255f, 0 / 255f, 128 / 255f, 1)).ToLinear();
        public static LinearColor Red => new SrgbColor(new Turn(255 / 255f, 0 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor RosyBrown => new SrgbColor(new Turn(188 / 255f, 143 / 255f, 143 / 255f, 1)).ToLinear();
        public static LinearColor RoyalBlue => new SrgbColor(new Turn(65 / 255f, 105 / 255f, 225 / 255f, 1)).ToLinear();
        public static LinearColor SaddleBrown => new SrgbColor(new Turn(139 / 255f, 69 / 255f, 19 / 255f, 1)).ToLinear();
        public static LinearColor Salmon => new SrgbColor(new Turn(250 / 255f, 128 / 255f, 114 / 255f, 1)).ToLinear();
        public static LinearColor SandyBrown => new SrgbColor(new Turn(244 / 255f, 164 / 255f, 96 / 255f, 1)).ToLinear();
        public static LinearColor SeaGreen => new SrgbColor(new Turn(46 / 255f, 139 / 255f, 87 / 255f, 1)).ToLinear();
        public static LinearColor SeaShell => new SrgbColor(new Turn(255 / 255f, 245 / 255f, 238 / 255f, 1)).ToLinear();
        public static LinearColor Sienna => new SrgbColor(new Turn(160 / 255f, 82 / 255f, 45 / 255f, 1)).ToLinear();
        public static LinearColor Silver => new SrgbColor(new Turn(192 / 255f, 192 / 255f, 192 / 255f, 1)).ToLinear();
        public static LinearColor SkyBlue => new SrgbColor(new Turn(135 / 255f, 206 / 255f, 235 / 255f, 1)).ToLinear();
        public static LinearColor SlateBlue => new SrgbColor(new Turn(106 / 255f, 90 / 255f, 205 / 255f, 1)).ToLinear();
        public static LinearColor SlateGray => new SrgbColor(new Turn(112 / 255f, 128 / 255f, 144 / 255f, 1)).ToLinear();
        public static LinearColor Snow => new SrgbColor(new Turn(255 / 255f, 250 / 255f, 250 / 255f, 1)).ToLinear();
        public static LinearColor SpringGreen => new SrgbColor(new Turn(0 / 255f, 255 / 255f, 127 / 255f, 1)).ToLinear();
        public static LinearColor SteelBlue => new SrgbColor(new Turn(70 / 255f, 130 / 255f, 180 / 255f, 1)).ToLinear();
        public static LinearColor Tan => new SrgbColor(new Turn(210 / 255f, 180 / 255f, 140 / 255f, 1)).ToLinear();
        public static LinearColor Teal => new SrgbColor(new Turn(0 / 255f, 128 / 255f, 128 / 255f, 1)).ToLinear();
        public static LinearColor Thistle => new SrgbColor(new Turn(216 / 255f, 191 / 255f, 216 / 255f, 1)).ToLinear();
        public static LinearColor Tomato => new SrgbColor(new Turn(255 / 255f, 99 / 255f, 71 / 255f, 1)).ToLinear();
        public static LinearColorA Transparent => new SrgbColorA(new Turn(255 / 255f, 255 / 255f, 255 / 255f, 0)).ToLinear();
        public static LinearColor Turquoise => new SrgbColor(new Turn(64 / 255f, 224 / 255f, 208 / 255f, 1)).ToLinear();
        public static LinearColor Violet => new SrgbColor(new Turn(238 / 255f, 130 / 255f, 238 / 255f, 1)).ToLinear();
        public static LinearColor Wheat => new SrgbColor(new Turn(245 / 255f, 222 / 255f, 179 / 255f, 1)).ToLinear();
        public static LinearColor White => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 255 / 255f, 1)).ToLinear();
        public static LinearColor WhiteSmoke => new SrgbColor(new Turn(245 / 255f, 245 / 255f, 245 / 255f, 1)).ToLinear();
        public static LinearColor Yellow => new SrgbColor(new Turn(255 / 255f, 255 / 255f, 0 / 255f, 1)).ToLinear();
        public static LinearColor YellowGreen => new SrgbColor(new Turn(154 / 255f, 205 / 255f, 50 / 255f, 1)).ToLinear();
    }
    public static partial class Colors
    {
        public static ColorBgra32 AliceBlue => new(255, 248, 240, 255);
        public static ColorBgra32 AntiqueWhite => new(215, 235, 250, 255);
        public static ColorBgra32 Aqua => new(255, 255, 0, 255);
        public static ColorBgra32 Aquamarine => new(212, 255, 127, 255);
        public static ColorBgra32 Azure => new(255, 255, 240, 255);
        public static ColorBgra32 Beige => new(220, 245, 245, 255);
        public static ColorBgra32 Bisque => new(196, 228, 255, 255);
        public static ColorBgra32 Black => new(0, 0, 0, 255);
        public static ColorBgra32 BlanchedAlmond => new(205, 235, 255, 255);
        public static ColorBgra32 Blue => new(255, 0, 0, 255);
        public static ColorBgra32 BlueViolet => new(226, 43, 138, 255);
        public static ColorBgra32 Brown => new(42, 42, 165, 255);
        public static ColorBgra32 BurlyWood => new(135, 184, 222, 255);
        public static ColorBgra32 CadetBlue => new(160, 158, 95, 255);
        public static ColorBgra32 Chartreuse => new(0, 255, 127, 255);
        public static ColorBgra32 Chocolate => new(30, 105, 210, 255);
        public static ColorBgra32 Coral => new(80, 127, 255, 255);
        public static ColorBgra32 CornflowerBlue => new(237, 149, 100, 255);
        public static ColorBgra32 Cornsilk => new(220, 248, 255, 255);
        public static ColorBgra32 Crimson => new(60, 20, 220, 255);
        public static ColorBgra32 Cyan => new(255, 255, 0, 255);
        public static ColorBgra32 DarkBlue => new(139, 0, 0, 255);
        public static ColorBgra32 DarkCyan => new(139, 139, 0, 255);
        public static ColorBgra32 DarkGoldenrod => new(11, 134, 184, 255);
        public static ColorBgra32 DarkGray => new(169, 169, 169, 255);
        public static ColorBgra32 DarkGreen => new(0, 100, 0, 255);
        public static ColorBgra32 DarkKhaki => new(107, 183, 189, 255);
        public static ColorBgra32 DarkMagenta => new(139, 0, 139, 255);
        public static ColorBgra32 DarkOliveGreen => new(47, 107, 85, 255);
        public static ColorBgra32 DarkOrange => new(0, 140, 255, 255);
        public static ColorBgra32 DarkOrchid => new(204, 50, 153, 255);
        public static ColorBgra32 DarkRed => new(0, 0, 139, 255);
        public static ColorBgra32 DarkSalmon => new(122, 150, 233, 255);
        public static ColorBgra32 DarkSeaGreen => new(143, 188, 143, 255);
        public static ColorBgra32 DarkSlateBlue => new(139, 61, 72, 255);
        public static ColorBgra32 DarkSlateGray => new(79, 79, 47, 255);
        public static ColorBgra32 DarkTurquoise => new(209, 206, 0, 255);
        public static ColorBgra32 DarkViolet => new(211, 0, 148, 255);
        public static ColorBgra32 DeepPink => new(147, 20, 255, 255);
        public static ColorBgra32 DeepSkyBlue => new(255, 191, 0, 255);
        public static ColorBgra32 DimGray => new(105, 105, 105, 255);
        public static ColorBgra32 DodgerBlue => new(255, 144, 30, 255);
        public static ColorBgra32 Firebrick => new(34, 34, 178, 255);
        public static ColorBgra32 FloralWhite => new(240, 250, 255, 255);
        public static ColorBgra32 ForestGreen => new(34, 139, 34, 255);
        public static ColorBgra32 Fuchsia => new(255, 0, 255, 255);
        public static ColorBgra32 Gainsboro => new(220, 220, 220, 255);
        public static ColorBgra32 GhostWhite => new(255, 248, 248, 255);
        public static ColorBgra32 Gold => new(0, 215, 255, 255);
        public static ColorBgra32 Goldenrod => new(32, 165, 218, 255);
        public static ColorBgra32 Gray => new(128, 128, 128, 255);
        public static ColorBgra32 Green => new(0, 128, 0, 255);
        public static ColorBgra32 GreenYellow => new(47, 255, 173, 255);
        public static ColorBgra32 Honeydew => new(240, 255, 240, 255);
        public static ColorBgra32 HotPink => new(180, 105, 255, 255);
        public static ColorBgra32 IndianRed => new(92, 92, 205, 255);
        public static ColorBgra32 Indigo => new(130, 0, 75, 255);
        public static ColorBgra32 Ivory => new(240, 255, 255, 255);
        public static ColorBgra32 Khaki => new(140, 230, 240, 255);
        public static ColorBgra32 Lavender => new(250, 230, 230, 255);
        public static ColorBgra32 LavenderBlush => new(245, 240, 255, 255);
        public static ColorBgra32 LawnGreen => new(0, 252, 124, 255);
        public static ColorBgra32 LemonChiffon => new(205, 250, 255, 255);
        public static ColorBgra32 LightBlue => new(230, 216, 173, 255);
        public static ColorBgra32 LightCoral => new(128, 128, 240, 255);
        public static ColorBgra32 LightCyan => new(255, 255, 224, 255);
        public static ColorBgra32 LightGoldenrodYellow => new(210, 250, 250, 255);
        public static ColorBgra32 LightGray => new(211, 211, 211, 255);
        public static ColorBgra32 LightGreen => new(144, 238, 144, 255);
        public static ColorBgra32 LightPink => new(193, 182, 255, 255);
        public static ColorBgra32 LightSalmon => new(122, 160, 255, 255);
        public static ColorBgra32 LightSeaGreen => new(170, 178, 32, 255);
        public static ColorBgra32 LightSkyBlue => new(250, 206, 135, 255);
        public static ColorBgra32 LightSlateGray => new(153, 136, 119, 255);
        public static ColorBgra32 LightSteelBlue => new(222, 196, 176, 255);
        public static ColorBgra32 LightYellow => new(224, 255, 255, 255);
        public static ColorBgra32 Lime => new(0, 255, 0, 255);
        public static ColorBgra32 LimeGreen => new(50, 205, 50, 255);
        public static ColorBgra32 Linen => new(230, 240, 250, 255);
        public static ColorBgra32 Magenta => new(255, 0, 255, 255);
        public static ColorBgra32 Maroon => new(0, 0, 128, 255);
        public static ColorBgra32 MediumAquamarine => new(170, 205, 102, 255);
        public static ColorBgra32 MediumBlue => new(205, 0, 0, 255);
        public static ColorBgra32 MediumOrchid => new(211, 85, 186, 255);
        public static ColorBgra32 MediumPurple => new(219, 112, 147, 255);
        public static ColorBgra32 MediumSeaGreen => new(113, 179, 60, 255);
        public static ColorBgra32 MediumSlateBlue => new(238, 104, 123, 255);
        public static ColorBgra32 MediumSpringGreen => new(154, 250, 0, 255);
        public static ColorBgra32 MediumTurquoise => new(204, 209, 72, 255);
        public static ColorBgra32 MediumVioletRed => new(133, 21, 199, 255);
        public static ColorBgra32 MidnightBlue => new(112, 25, 25, 255);
        public static ColorBgra32 MintCream => new(250, 255, 245, 255);
        public static ColorBgra32 MistyRose => new(225, 228, 255, 255);
        public static ColorBgra32 Moccasin => new(181, 228, 255, 255);
        public static ColorBgra32 NavajoWhite => new(173, 222, 255, 255);
        public static ColorBgra32 Navy => new(128, 0, 0, 255);
        public static ColorBgra32 OldLace => new(230, 245, 253, 255);
        public static ColorBgra32 Olive => new(0, 128, 128, 255);
        public static ColorBgra32 OliveDrab => new(35, 142, 107, 255);
        public static ColorBgra32 Orange => new(0, 165, 255, 255);
        public static ColorBgra32 OrangeRed => new(0, 69, 255, 255);
        public static ColorBgra32 Orchid => new(214, 112, 218, 255);
        public static ColorBgra32 PaleGoldenrod => new(170, 232, 238, 255);
        public static ColorBgra32 PaleGreen => new(152, 251, 152, 255);
        public static ColorBgra32 PaleTurquoise => new(238, 238, 175, 255);
        public static ColorBgra32 PaleVioletRed => new(147, 112, 219, 255);
        public static ColorBgra32 PapayaWhip => new(213, 239, 255, 255);
        public static ColorBgra32 PeachPuff => new(185, 218, 255, 255);
        public static ColorBgra32 Peru => new(63, 133, 205, 255);
        public static ColorBgra32 Pink => new(203, 192, 255, 255);
        public static ColorBgra32 Plum => new(221, 160, 221, 255);
        public static ColorBgra32 PowderBlue => new(230, 224, 176, 255);
        public static ColorBgra32 Purple => new(128, 0, 128, 255);
        public static ColorBgra32 Red => new(0, 0, 255, 255);
        public static ColorBgra32 RosyBrown => new(143, 143, 188, 255);
        public static ColorBgra32 RoyalBlue => new(225, 105, 65, 255);
        public static ColorBgra32 SaddleBrown => new(19, 69, 139, 255);
        public static ColorBgra32 Salmon => new(114, 128, 250, 255);
        public static ColorBgra32 SandyBrown => new(96, 164, 244, 255);
        public static ColorBgra32 SeaGreen => new(87, 139, 46, 255);
        public static ColorBgra32 SeaShell => new(238, 245, 255, 255);
        public static ColorBgra32 Sienna => new(45, 82, 160, 255);
        public static ColorBgra32 Silver => new(192, 192, 192, 255);
        public static ColorBgra32 SkyBlue => new(235, 206, 135, 255);
        public static ColorBgra32 SlateBlue => new(205, 90, 106, 255);
        public static ColorBgra32 SlateGray => new(144, 128, 112, 255);
        public static ColorBgra32 Snow => new(250, 250, 255, 255);
        public static ColorBgra32 SpringGreen => new(127, 255, 0, 255);
        public static ColorBgra32 SteelBlue => new(180, 130, 70, 255);
        public static ColorBgra32 Tan => new(140, 180, 210, 255);
        public static ColorBgra32 Teal => new(128, 128, 0, 255);
        public static ColorBgra32 Thistle => new(216, 191, 216, 255);
        public static ColorBgra32 Tomato => new(71, 99, 255, 255);
        public static ColorBgra32 Transparent => new(255, 255, 255, 0);
        public static ColorBgra32 Turquoise => new(208, 224, 64, 255);
        public static ColorBgra32 Violet => new(238, 130, 238, 255);
        public static ColorBgra32 Wheat => new(179, 222, 245, 255);
        public static ColorBgra32 White => new(255, 255, 255, 255);
        public static ColorBgra32 WhiteSmoke => new(245, 245, 245, 255);
        public static ColorBgra32 Yellow => new(0, 255, 255, 255);
        public static ColorBgra32 YellowGreen => new(50, 205, 154, 255);
    }
    // From any kind of pixel to any other.
    static class Kinds
    {
        public static Turn From<T>(T c) where T : unmanaged
        {
            if (typeof(T) == typeof(ColorBgra32)) return (((ColorBgra32)(object)c).T());
            if (typeof(T) == typeof(ColorPbgra32)) return (((ColorPbgra32)(object)c).T()).Plain();
            if (typeof(T) == typeof(ColorBgr32)) return (((ColorBgr32)(object)c).T());
            if (typeof(T) == typeof(ColorBgr24)) return (((ColorBgr24)(object)c).T());
            if (typeof(T) == typeof(ColorRgb24)) return (((ColorRgb24)(object)c).T());
            if (typeof(T) == typeof(ColorRgb32)) return (((ColorRgb32)(object)c).T());
            if (typeof(T) == typeof(ColorRgba32)) return (((ColorRgba32)(object)c).T());
            if (typeof(T) == typeof(ColorPrgba32)) return (((ColorPrgba32)(object)c).T()).Plain();
            if (typeof(T) == typeof(ColorAlpha8)) return (((ColorAlpha8)(object)c).T());
            if (typeof(T) == typeof(ColorGray8)) return (((ColorGray8)(object)c).T());
            if (typeof(T) == typeof(ColorGray16)) return (((ColorGray16)(object)c).T());
            if (typeof(T) == typeof(ColorGray16Half)) return (((ColorGray16Half)(object)c).T());
            if (typeof(T) == typeof(ColorGray32Float)) return (((ColorGray32Float)(object)c).T());
            if (typeof(T) == typeof(ColorBgr48)) return (((ColorBgr48)(object)c).T());
            if (typeof(T) == typeof(ColorRgb48)) return (((ColorRgb48)(object)c).T());
            if (typeof(T) == typeof(ColorRgb48Half)) return (((ColorRgb48Half)(object)c).T());
            if (typeof(T) == typeof(ColorRgb64)) return (((ColorRgb64)(object)c).T());
            if (typeof(T) == typeof(ColorRgb64Half)) return (((ColorRgb64Half)(object)c).T());
            if (typeof(T) == typeof(ColorRgba64)) return (((ColorRgba64)(object)c).T());
            if (typeof(T) == typeof(ColorPrgba64)) return (((ColorPrgba64)(object)c).T()).Plain();
            if (typeof(T) == typeof(ColorBgra64)) return (((ColorBgra64)(object)c).T());
            if (typeof(T) == typeof(ColorPbgra64)) return (((ColorPbgra64)(object)c).T()).Plain();
            if (typeof(T) == typeof(ColorRgba64Half)) return (((ColorRgba64Half)(object)c).T());
            if (typeof(T) == typeof(ColorPrgba64Half)) return (((ColorPrgba64Half)(object)c).T()).Plain();
            if (typeof(T) == typeof(ColorRgb96Float)) return (((ColorRgb96Float)(object)c).T());
            if (typeof(T) == typeof(ColorRgb128Float)) return (((ColorRgb128Float)(object)c).T());
            if (typeof(T) == typeof(ColorRgba128Float)) return (((ColorRgba128Float)(object)c).T());
            if (typeof(T) == typeof(ColorPrgba128Float)) return (((ColorPrgba128Float)(object)c).T()).Plain();
            if (typeof(T) == typeof(ColorAlpha16)) return (((ColorAlpha16)(object)c).T());
            if (typeof(T) == typeof(ColorAlpha16Half)) return (((ColorAlpha16Half)(object)c).T());
            if (typeof(T) == typeof(ColorAlpha32Float)) return (((ColorAlpha32Float)(object)c).T());
            if (typeof(T) == typeof(ColorCmyk32)) return (((ColorCmyk32)(object)c).T());
            if (typeof(T) == typeof(ColorCmyk64)) return (((ColorCmyk64)(object)c).T());
            if (typeof(T) == typeof(ColorBgra)) return ((ColorBgra32)(ColorBgra)(object)c).T();
            throw new NotSupportedException("Pixels of the kind " + typeof(T).Name);
        }
        public static T To<T>(Turn t) where T : unmanaged
        {
            if (typeof(T) == typeof(ColorBgra32)) return (T)(object)ColorBgra32.Of(t);
            if (typeof(T) == typeof(ColorPbgra32)) return (T)(object)ColorPbgra32.Of(t.Pre());
            if (typeof(T) == typeof(ColorBgr32)) return (T)(object)ColorBgr32.Of(t);
            if (typeof(T) == typeof(ColorBgr24)) return (T)(object)ColorBgr24.Of(t);
            if (typeof(T) == typeof(ColorRgb24)) return (T)(object)ColorRgb24.Of(t);
            if (typeof(T) == typeof(ColorRgb32)) return (T)(object)ColorRgb32.Of(t);
            if (typeof(T) == typeof(ColorRgba32)) return (T)(object)ColorRgba32.Of(t);
            if (typeof(T) == typeof(ColorPrgba32)) return (T)(object)ColorPrgba32.Of(t.Pre());
            if (typeof(T) == typeof(ColorAlpha8)) return (T)(object)ColorAlpha8.Of(t);
            if (typeof(T) == typeof(ColorGray8)) return (T)(object)ColorGray8.Of(t);
            if (typeof(T) == typeof(ColorGray16)) return (T)(object)ColorGray16.Of(t);
            if (typeof(T) == typeof(ColorGray16Half)) return (T)(object)ColorGray16Half.Of(t);
            if (typeof(T) == typeof(ColorGray32Float)) return (T)(object)ColorGray32Float.Of(t);
            if (typeof(T) == typeof(ColorBgr48)) return (T)(object)ColorBgr48.Of(t);
            if (typeof(T) == typeof(ColorRgb48)) return (T)(object)ColorRgb48.Of(t);
            if (typeof(T) == typeof(ColorRgb48Half)) return (T)(object)ColorRgb48Half.Of(t);
            if (typeof(T) == typeof(ColorRgb64)) return (T)(object)ColorRgb64.Of(t);
            if (typeof(T) == typeof(ColorRgb64Half)) return (T)(object)ColorRgb64Half.Of(t);
            if (typeof(T) == typeof(ColorRgba64)) return (T)(object)ColorRgba64.Of(t);
            if (typeof(T) == typeof(ColorPrgba64)) return (T)(object)ColorPrgba64.Of(t.Pre());
            if (typeof(T) == typeof(ColorBgra64)) return (T)(object)ColorBgra64.Of(t);
            if (typeof(T) == typeof(ColorPbgra64)) return (T)(object)ColorPbgra64.Of(t.Pre());
            if (typeof(T) == typeof(ColorRgba64Half)) return (T)(object)ColorRgba64Half.Of(t);
            if (typeof(T) == typeof(ColorPrgba64Half)) return (T)(object)ColorPrgba64Half.Of(t.Pre());
            if (typeof(T) == typeof(ColorRgb96Float)) return (T)(object)ColorRgb96Float.Of(t);
            if (typeof(T) == typeof(ColorRgb128Float)) return (T)(object)ColorRgb128Float.Of(t);
            if (typeof(T) == typeof(ColorRgba128Float)) return (T)(object)ColorRgba128Float.Of(t);
            if (typeof(T) == typeof(ColorPrgba128Float)) return (T)(object)ColorPrgba128Float.Of(t.Pre());
            if (typeof(T) == typeof(ColorAlpha16)) return (T)(object)ColorAlpha16.Of(t);
            if (typeof(T) == typeof(ColorAlpha16Half)) return (T)(object)ColorAlpha16Half.Of(t);
            if (typeof(T) == typeof(ColorAlpha32Float)) return (T)(object)ColorAlpha32Float.Of(t);
            if (typeof(T) == typeof(ColorCmyk32)) return (T)(object)ColorCmyk32.Of(t);
            if (typeof(T) == typeof(ColorCmyk64)) return (T)(object)ColorCmyk64.Of(t);
            if (typeof(T) == typeof(ColorBgra)) return (T)(object)(ColorBgra)ColorBgra32.Of(t);
            throw new NotSupportedException("Pixels of the kind " + typeof(T).Name);
        }
        public static PixelFormat Format<T>() where T : unmanaged
        {
            if (typeof(T) == typeof(ColorBgra32)) return new ColorBgra32().PixelFormat;
            if (typeof(T) == typeof(ColorCmyk64)) return new ColorCmyk64().PixelFormat;
            if (typeof(T) == typeof(ColorPbgra32)) return new ColorPbgra32().PixelFormat;
            if (typeof(T) == typeof(ColorBgr32)) return new ColorBgr32().PixelFormat;
            if (typeof(T) == typeof(ColorBgr24)) return new ColorBgr24().PixelFormat;
            if (typeof(T) == typeof(ColorRgb24)) return new ColorRgb24().PixelFormat;
            if (typeof(T) == typeof(ColorRgb32)) return new ColorRgb32().PixelFormat;
            if (typeof(T) == typeof(ColorRgba32)) return new ColorRgba32().PixelFormat;
            if (typeof(T) == typeof(ColorPrgba32)) return new ColorPrgba32().PixelFormat;
            if (typeof(T) == typeof(ColorAlpha8)) return new ColorAlpha8().PixelFormat;
            if (typeof(T) == typeof(ColorGray8)) return new ColorGray8().PixelFormat;
            if (typeof(T) == typeof(ColorGray16)) return new ColorGray16().PixelFormat;
            if (typeof(T) == typeof(ColorGray16Half)) return new ColorGray16Half().PixelFormat;
            if (typeof(T) == typeof(ColorGray32Float)) return new ColorGray32Float().PixelFormat;
            if (typeof(T) == typeof(ColorBgr48)) return new ColorBgr48().PixelFormat;
            if (typeof(T) == typeof(ColorRgb48)) return new ColorRgb48().PixelFormat;
            if (typeof(T) == typeof(ColorRgb48Half)) return new ColorRgb48Half().PixelFormat;
            if (typeof(T) == typeof(ColorRgb64)) return new ColorRgb64().PixelFormat;
            if (typeof(T) == typeof(ColorRgb64Half)) return new ColorRgb64Half().PixelFormat;
            if (typeof(T) == typeof(ColorRgba64)) return new ColorRgba64().PixelFormat;
            if (typeof(T) == typeof(ColorPrgba64)) return new ColorPrgba64().PixelFormat;
            if (typeof(T) == typeof(ColorBgra64)) return new ColorBgra64().PixelFormat;
            if (typeof(T) == typeof(ColorPbgra64)) return new ColorPbgra64().PixelFormat;
            if (typeof(T) == typeof(ColorRgba64Half)) return new ColorRgba64Half().PixelFormat;
            if (typeof(T) == typeof(ColorPrgba64Half)) return new ColorPrgba64Half().PixelFormat;
            if (typeof(T) == typeof(ColorRgb96Float)) return new ColorRgb96Float().PixelFormat;
            if (typeof(T) == typeof(ColorRgb128Float)) return new ColorRgb128Float().PixelFormat;
            if (typeof(T) == typeof(ColorRgba128Float)) return new ColorRgba128Float().PixelFormat;
            if (typeof(T) == typeof(ColorPrgba128Float)) return new ColorPrgba128Float().PixelFormat;
            if (typeof(T) == typeof(ColorAlpha16)) return new ColorAlpha16().PixelFormat;
            if (typeof(T) == typeof(ColorAlpha16Half)) return new ColorAlpha16Half().PixelFormat;
            if (typeof(T) == typeof(ColorAlpha32Float)) return new ColorAlpha32Float().PixelFormat;
            if (typeof(T) == typeof(ColorCmyk32)) return new ColorCmyk32().PixelFormat;
            if (typeof(T) == typeof(ColorBgra)) return PixelFormats.Bgra32;
            throw new NotSupportedException("Pixels of the kind " + typeof(T).Name);
        }
    }
    public static partial class ManagedColors
    {
        public static ManagedColor AliceBlue => ManagedColor.Create(SrgbColors.AliceBlue);
        public static ManagedColor AntiqueWhite => ManagedColor.Create(SrgbColors.AntiqueWhite);
        public static ManagedColor Aqua => ManagedColor.Create(SrgbColors.Aqua);
        public static ManagedColor Aquamarine => ManagedColor.Create(SrgbColors.Aquamarine);
        public static ManagedColor Azure => ManagedColor.Create(SrgbColors.Azure);
        public static ManagedColor Beige => ManagedColor.Create(SrgbColors.Beige);
        public static ManagedColor Bisque => ManagedColor.Create(SrgbColors.Bisque);
        public static ManagedColor Black => ManagedColor.Create(SrgbColors.Black);
        public static ManagedColor BlanchedAlmond => ManagedColor.Create(SrgbColors.BlanchedAlmond);
        public static ManagedColor Blue => ManagedColor.Create(SrgbColors.Blue);
        public static ManagedColor BlueViolet => ManagedColor.Create(SrgbColors.BlueViolet);
        public static ManagedColor Brown => ManagedColor.Create(SrgbColors.Brown);
        public static ManagedColor BurlyWood => ManagedColor.Create(SrgbColors.BurlyWood);
        public static ManagedColor CadetBlue => ManagedColor.Create(SrgbColors.CadetBlue);
        public static ManagedColor Chartreuse => ManagedColor.Create(SrgbColors.Chartreuse);
        public static ManagedColor Chocolate => ManagedColor.Create(SrgbColors.Chocolate);
        public static ManagedColor Coral => ManagedColor.Create(SrgbColors.Coral);
        public static ManagedColor CornflowerBlue => ManagedColor.Create(SrgbColors.CornflowerBlue);
        public static ManagedColor Cornsilk => ManagedColor.Create(SrgbColors.Cornsilk);
        public static ManagedColor Crimson => ManagedColor.Create(SrgbColors.Crimson);
        public static ManagedColor Cyan => ManagedColor.Create(SrgbColors.Cyan);
        public static ManagedColor DarkBlue => ManagedColor.Create(SrgbColors.DarkBlue);
        public static ManagedColor DarkCyan => ManagedColor.Create(SrgbColors.DarkCyan);
        public static ManagedColor DarkGoldenrod => ManagedColor.Create(SrgbColors.DarkGoldenrod);
        public static ManagedColor DarkGray => ManagedColor.Create(SrgbColors.DarkGray);
        public static ManagedColor DarkGreen => ManagedColor.Create(SrgbColors.DarkGreen);
        public static ManagedColor DarkKhaki => ManagedColor.Create(SrgbColors.DarkKhaki);
        public static ManagedColor DarkMagenta => ManagedColor.Create(SrgbColors.DarkMagenta);
        public static ManagedColor DarkOliveGreen => ManagedColor.Create(SrgbColors.DarkOliveGreen);
        public static ManagedColor DarkOrange => ManagedColor.Create(SrgbColors.DarkOrange);
        public static ManagedColor DarkOrchid => ManagedColor.Create(SrgbColors.DarkOrchid);
        public static ManagedColor DarkRed => ManagedColor.Create(SrgbColors.DarkRed);
        public static ManagedColor DarkSalmon => ManagedColor.Create(SrgbColors.DarkSalmon);
        public static ManagedColor DarkSeaGreen => ManagedColor.Create(SrgbColors.DarkSeaGreen);
        public static ManagedColor DarkSlateBlue => ManagedColor.Create(SrgbColors.DarkSlateBlue);
        public static ManagedColor DarkSlateGray => ManagedColor.Create(SrgbColors.DarkSlateGray);
        public static ManagedColor DarkTurquoise => ManagedColor.Create(SrgbColors.DarkTurquoise);
        public static ManagedColor DarkViolet => ManagedColor.Create(SrgbColors.DarkViolet);
        public static ManagedColor DeepPink => ManagedColor.Create(SrgbColors.DeepPink);
        public static ManagedColor DeepSkyBlue => ManagedColor.Create(SrgbColors.DeepSkyBlue);
        public static ManagedColor DimGray => ManagedColor.Create(SrgbColors.DimGray);
        public static ManagedColor DodgerBlue => ManagedColor.Create(SrgbColors.DodgerBlue);
        public static ManagedColor Firebrick => ManagedColor.Create(SrgbColors.Firebrick);
        public static ManagedColor FloralWhite => ManagedColor.Create(SrgbColors.FloralWhite);
        public static ManagedColor ForestGreen => ManagedColor.Create(SrgbColors.ForestGreen);
        public static ManagedColor Fuchsia => ManagedColor.Create(SrgbColors.Fuchsia);
        public static ManagedColor Gainsboro => ManagedColor.Create(SrgbColors.Gainsboro);
        public static ManagedColor GhostWhite => ManagedColor.Create(SrgbColors.GhostWhite);
        public static ManagedColor Gold => ManagedColor.Create(SrgbColors.Gold);
        public static ManagedColor Goldenrod => ManagedColor.Create(SrgbColors.Goldenrod);
        public static ManagedColor Gray => ManagedColor.Create(SrgbColors.Gray);
        public static ManagedColor Green => ManagedColor.Create(SrgbColors.Green);
        public static ManagedColor GreenYellow => ManagedColor.Create(SrgbColors.GreenYellow);
        public static ManagedColor Honeydew => ManagedColor.Create(SrgbColors.Honeydew);
        public static ManagedColor HotPink => ManagedColor.Create(SrgbColors.HotPink);
        public static ManagedColor IndianRed => ManagedColor.Create(SrgbColors.IndianRed);
        public static ManagedColor Indigo => ManagedColor.Create(SrgbColors.Indigo);
        public static ManagedColor Ivory => ManagedColor.Create(SrgbColors.Ivory);
        public static ManagedColor Khaki => ManagedColor.Create(SrgbColors.Khaki);
        public static ManagedColor Lavender => ManagedColor.Create(SrgbColors.Lavender);
        public static ManagedColor LavenderBlush => ManagedColor.Create(SrgbColors.LavenderBlush);
        public static ManagedColor LawnGreen => ManagedColor.Create(SrgbColors.LawnGreen);
        public static ManagedColor LemonChiffon => ManagedColor.Create(SrgbColors.LemonChiffon);
        public static ManagedColor LightBlue => ManagedColor.Create(SrgbColors.LightBlue);
        public static ManagedColor LightCoral => ManagedColor.Create(SrgbColors.LightCoral);
        public static ManagedColor LightCyan => ManagedColor.Create(SrgbColors.LightCyan);
        public static ManagedColor LightGoldenrodYellow => ManagedColor.Create(SrgbColors.LightGoldenrodYellow);
        public static ManagedColor LightGray => ManagedColor.Create(SrgbColors.LightGray);
        public static ManagedColor LightGreen => ManagedColor.Create(SrgbColors.LightGreen);
        public static ManagedColor LightPink => ManagedColor.Create(SrgbColors.LightPink);
        public static ManagedColor LightSalmon => ManagedColor.Create(SrgbColors.LightSalmon);
        public static ManagedColor LightSeaGreen => ManagedColor.Create(SrgbColors.LightSeaGreen);
        public static ManagedColor LightSkyBlue => ManagedColor.Create(SrgbColors.LightSkyBlue);
        public static ManagedColor LightSlateGray => ManagedColor.Create(SrgbColors.LightSlateGray);
        public static ManagedColor LightSteelBlue => ManagedColor.Create(SrgbColors.LightSteelBlue);
        public static ManagedColor LightYellow => ManagedColor.Create(SrgbColors.LightYellow);
        public static ManagedColor Lime => ManagedColor.Create(SrgbColors.Lime);
        public static ManagedColor LimeGreen => ManagedColor.Create(SrgbColors.LimeGreen);
        public static ManagedColor Linen => ManagedColor.Create(SrgbColors.Linen);
        public static ManagedColor Magenta => ManagedColor.Create(SrgbColors.Magenta);
        public static ManagedColor Maroon => ManagedColor.Create(SrgbColors.Maroon);
        public static ManagedColor MediumAquamarine => ManagedColor.Create(SrgbColors.MediumAquamarine);
        public static ManagedColor MediumBlue => ManagedColor.Create(SrgbColors.MediumBlue);
        public static ManagedColor MediumOrchid => ManagedColor.Create(SrgbColors.MediumOrchid);
        public static ManagedColor MediumPurple => ManagedColor.Create(SrgbColors.MediumPurple);
        public static ManagedColor MediumSeaGreen => ManagedColor.Create(SrgbColors.MediumSeaGreen);
        public static ManagedColor MediumSlateBlue => ManagedColor.Create(SrgbColors.MediumSlateBlue);
        public static ManagedColor MediumSpringGreen => ManagedColor.Create(SrgbColors.MediumSpringGreen);
        public static ManagedColor MediumTurquoise => ManagedColor.Create(SrgbColors.MediumTurquoise);
        public static ManagedColor MediumVioletRed => ManagedColor.Create(SrgbColors.MediumVioletRed);
        public static ManagedColor MidnightBlue => ManagedColor.Create(SrgbColors.MidnightBlue);
        public static ManagedColor MintCream => ManagedColor.Create(SrgbColors.MintCream);
        public static ManagedColor MistyRose => ManagedColor.Create(SrgbColors.MistyRose);
        public static ManagedColor Moccasin => ManagedColor.Create(SrgbColors.Moccasin);
        public static ManagedColor NavajoWhite => ManagedColor.Create(SrgbColors.NavajoWhite);
        public static ManagedColor Navy => ManagedColor.Create(SrgbColors.Navy);
        public static ManagedColor OldLace => ManagedColor.Create(SrgbColors.OldLace);
        public static ManagedColor Olive => ManagedColor.Create(SrgbColors.Olive);
        public static ManagedColor OliveDrab => ManagedColor.Create(SrgbColors.OliveDrab);
        public static ManagedColor Orange => ManagedColor.Create(SrgbColors.Orange);
        public static ManagedColor OrangeRed => ManagedColor.Create(SrgbColors.OrangeRed);
        public static ManagedColor Orchid => ManagedColor.Create(SrgbColors.Orchid);
        public static ManagedColor PaleGoldenrod => ManagedColor.Create(SrgbColors.PaleGoldenrod);
        public static ManagedColor PaleGreen => ManagedColor.Create(SrgbColors.PaleGreen);
        public static ManagedColor PaleTurquoise => ManagedColor.Create(SrgbColors.PaleTurquoise);
        public static ManagedColor PaleVioletRed => ManagedColor.Create(SrgbColors.PaleVioletRed);
        public static ManagedColor PapayaWhip => ManagedColor.Create(SrgbColors.PapayaWhip);
        public static ManagedColor PeachPuff => ManagedColor.Create(SrgbColors.PeachPuff);
        public static ManagedColor Peru => ManagedColor.Create(SrgbColors.Peru);
        public static ManagedColor Pink => ManagedColor.Create(SrgbColors.Pink);
        public static ManagedColor Plum => ManagedColor.Create(SrgbColors.Plum);
        public static ManagedColor PowderBlue => ManagedColor.Create(SrgbColors.PowderBlue);
        public static ManagedColor Purple => ManagedColor.Create(SrgbColors.Purple);
        public static ManagedColor Red => ManagedColor.Create(SrgbColors.Red);
        public static ManagedColor RosyBrown => ManagedColor.Create(SrgbColors.RosyBrown);
        public static ManagedColor RoyalBlue => ManagedColor.Create(SrgbColors.RoyalBlue);
        public static ManagedColor SaddleBrown => ManagedColor.Create(SrgbColors.SaddleBrown);
        public static ManagedColor Salmon => ManagedColor.Create(SrgbColors.Salmon);
        public static ManagedColor SandyBrown => ManagedColor.Create(SrgbColors.SandyBrown);
        public static ManagedColor SeaGreen => ManagedColor.Create(SrgbColors.SeaGreen);
        public static ManagedColor SeaShell => ManagedColor.Create(SrgbColors.SeaShell);
        public static ManagedColor Sienna => ManagedColor.Create(SrgbColors.Sienna);
        public static ManagedColor Silver => ManagedColor.Create(SrgbColors.Silver);
        public static ManagedColor SkyBlue => ManagedColor.Create(SrgbColors.SkyBlue);
        public static ManagedColor SlateBlue => ManagedColor.Create(SrgbColors.SlateBlue);
        public static ManagedColor SlateGray => ManagedColor.Create(SrgbColors.SlateGray);
        public static ManagedColor Snow => ManagedColor.Create(SrgbColors.Snow);
        public static ManagedColor SpringGreen => ManagedColor.Create(SrgbColors.SpringGreen);
        public static ManagedColor SteelBlue => ManagedColor.Create(SrgbColors.SteelBlue);
        public static ManagedColor Tan => ManagedColor.Create(SrgbColors.Tan);
        public static ManagedColor Teal => ManagedColor.Create(SrgbColors.Teal);
        public static ManagedColor Thistle => ManagedColor.Create(SrgbColors.Thistle);
        public static ManagedColor Tomato => ManagedColor.Create(SrgbColors.Tomato);
        public static ManagedColor Transparent => ManagedColor.Create(SrgbColors.Transparent);
        public static ManagedColor Turquoise => ManagedColor.Create(SrgbColors.Turquoise);
        public static ManagedColor Violet => ManagedColor.Create(SrgbColors.Violet);
        public static ManagedColor Wheat => ManagedColor.Create(SrgbColors.Wheat);
        public static ManagedColor White => ManagedColor.Create(SrgbColors.White);
        public static ManagedColor WhiteSmoke => ManagedColor.Create(SrgbColors.WhiteSmoke);
        public static ManagedColor Yellow => ManagedColor.Create(SrgbColors.Yellow);
        public static ManagedColor YellowGreen => ManagedColor.Create(SrgbColors.YellowGreen);
    }
}
