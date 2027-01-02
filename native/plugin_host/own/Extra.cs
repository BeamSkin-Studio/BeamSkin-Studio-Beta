// What newer plugins use besides the basic types: helpers for numbers, arrays, streams and texts, matrices, finer colours.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Windows.Forms;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;
using Bits = System.Drawing.Imaging.PixelFormat;

namespace PaintDotNet
{
    public partial struct ColorBgra
    {
        public const int BitsPerPixel = 32;
        public static ColorBgra TransparentBlack => default;
        public readonly ColorBgr24 Bgr24 => new(B, G, R);
        public readonly ColorBgra ConvertToPremultipliedAlpha() { ColorPbgra32 p = ((ColorBgra32)this).ToPremultiplied(); return FromBgra(p.B, p.G, p.R, p.A); }
        public readonly ColorBgra ConvertFromPremultipliedAlpha() => A == 0 ? default : FromBgra(Back(B), Back(G), Back(R), A);
        readonly byte Back(byte v) => (byte)Math.Min(255, (v * 255 + A / 2) / A);
        public readonly bool Equals(ColorBgra other) => Bgra == other.Bgra;
        public static ColorBgra BlendColors4Fast(ColorBgra a, ColorBgra b, ColorBgra c, ColorBgra d) => Blend(new[] { a, b, c, d }, 0, 4);
        public static ColorBgra Blend(ColorBgra[] colors, int startIndex, int length)
        {
            long a = 0, r = 0, g = 0, b = 0;
            for (int i = startIndex; i < startIndex + length; i++) { var c = colors[i]; a += c.A; r += c.R * c.A; g += c.G * c.A; b += c.B * c.A; }
            return a == 0 ? default : FromBgra((byte)((b + a / 2) / a), (byte)((g + a / 2) / a), (byte)((r + a / 2) / a), (byte)((a + length / 2) / length));
        }
        public static ColorBgra Lerp(ColorBgra from, ColorBgra to, byte frac) => Lerp(from, to, frac / 255f);
        public static implicit operator ColorBgra32(ColorBgra c) => new(c.Bgra);
        public static implicit operator ColorBgra(ColorBgra32 c) => FromUInt32(c.Bgra);
        public static implicit operator ColorRgba128Float(ColorBgra c) => new(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f);
        public static implicit operator Color(ColorBgra c) => Color.FromArgb(c.A, c.R, c.G, c.B);
        public static implicit operator ColorBgra(Color c) => FromBgra(c.B, c.G, c.R, c.A);
        public static implicit operator ColorBgra(ColorBgr24 c) => FromBgra(c.B, c.G, c.R, 255);
        public static implicit operator ColorBgra(ColorRgb24 c) => FromBgra(c.B, c.G, c.R, 255);
        public static implicit operator ColorBgra(ColorRgba32 c) => FromBgra(c.B, c.G, c.R, c.A);
        public static implicit operator ColorBgra(SrgbColor c) => (ColorBgra32)(SrgbColorA)c;
        public static implicit operator ColorBgra(SrgbColorA c) => (ColorBgra32)c;
        public static explicit operator SrgbColorA(ColorBgra c) => (SrgbColorA)(ColorBgra32)c;
        public static explicit operator ColorBgra(ColorBgr32 c) => FromBgra(c.B, c.G, c.R, 255);
        public static explicit operator ColorBgra(ColorRgb32 c) => FromBgra(c.B, c.G, c.R, 255);
    }

    // (hue 0 to 360, saturation and value 0 to 100, as in HsvColor)
    public partial struct HsvColorF
    {
        public double Hue { get; set; }
        public double Saturation { get; set; }
        public double Value { get; set; }
        public HsvColorF(double hue, double saturation, double value) { Hue = hue; Saturation = saturation; Value = value; }
        public RgbColorF ToRgbColorF()
        {
            double h = (Hue % 360 + 360) % 360 / 60, s = Saturation / 100, v = Value / 100, f = h - Math.Floor(h), p = v * (1 - s), q = v * (1 - s * f), t = v * (1 - s * (1 - f));
            return (int)h switch { 0 => new(v, t, p), 1 => new(q, v, p), 2 => new(p, v, t), 3 => new(p, q, v), 4 => new(t, p, v), _ => new(v, p, q) };
        }
        public override string ToString() => $"({Hue}, {Saturation}, {Value})";
    }
    public partial struct RgbColorF
    {
        public double Red { get; set; }
        public double Green { get; set; }
        public double Blue { get; set; }
        public RgbColorF(double red, double green, double blue) { Red = red; Green = green; Blue = blue; }
        public HsvColorF ToHsvColorF()
        {
            double max = Math.Max(Red, Math.Max(Green, Blue)), min = Math.Min(Red, Math.Min(Green, Blue)), d = max - min, h = 0;
            if (d > 0) h = ((max == Red ? (Green - Blue) / d : max == Green ? 2 + (Blue - Red) / d : 4 + (Red - Green) / d) * 60 + 360) % 360;
            return new(h, max == 0 ? 0 : d / max * 100, max * 100);
        }
        public override string ToString() => $"({Red}, {Green}, {Blue})";
    }

    public sealed unsafe partial class Surface
    {
        public void CopyFromGdipBitmap(Bitmap bitmap, bool detectDishonestAlpha = true) { using var made = CopyFromBitmap(bitmap, detectDishonestAlpha); CopySurface(made); }
        // (Format32bppRgb says that the fourth byte means nothing. Often it does: a .bmp of WPF is such a picture, with premultiplied colours)
        public static Surface CopyFromBitmap(Bitmap bitmap, bool detectDishonestAlpha)
        {
            bool unsure = bitmap.PixelFormat == Bits.Format32bppRgb;
            var made = new Surface(bitmap.Width, bitmap.Height);
            var from = bitmap.LockBits(made.Bounds, System.Drawing.Imaging.ImageLockMode.ReadOnly, unsure ? Bits.Format32bppRgb : Bits.Format32bppArgb);
            try { for (int y = 0; y < from.Height; y++) Buffer.MemoryCopy((byte*)from.Scan0 + (long)y * from.Stride, made.GetRowPointer(y), 4L * from.Width, 4L * from.Width); }
            finally { bitmap.UnlockBits(from); }
            if (unsure && detectDishonestAlpha) made.DetectAndFixDishonestAlpha();
            return made;
        }
        // Is the fourth byte of the pixels their opacity? It is when no colour is above it, and then the colours are premultiplied. Else all is opaque.
        public void DetectAndFixDishonestAlpha()
        {
            bool honest = true, opaque = true;
            for (int y = 0; y < Height && (honest || opaque); y++)
            {
                var row = GetRowPointer(y);
                for (int x = 0; x < Width; x++) { var c = row[x]; opaque &= c.A == 255; honest &= c.B <= c.A && c.G <= c.A && c.R <= c.A; }
            }
            if (opaque) return;
            for (int y = 0; y < Height; y++)
            {
                var row = GetRowPointer(y);
                for (int x = 0; x < Width; x++)
                {
                    int a = row[x].A;
                    if (!honest) row[x].A = 255;
                    else if (a is > 0 and < 255) row[x] = ColorBgra.FromBgra((byte)(row[x].B * 255 / a), (byte)(row[x].G * 255 / a), (byte)(row[x].R * 255 / a), (byte)a);
                }
            }
        }
        public void CopySurface(ISurface<ColorBgra> source, PdnRegion region) => CopySurface(S(source), region);
        public void CopySurface(ISurface<ColorBgra> source, Point dst) => CopySurface(S(source), dst);
        public void CopySurface(ISurface<ColorBgra> source, Point2Int32 dst) => CopySurface(S(source), (Point)dst);
        public void CopySurface(ISurface<ColorBgra> source, Point2Int32 dst, RectInt32 roi) => CopySurface(S(source), (Point)dst, (Rectangle)roi);
        public void CopySurface(ISurface<ColorBgra> source, RectInt32 roi) => CopySurface(S(source), (Rectangle)roi);
        public void CopySurface(ISurface<ColorBgra> source, RectInt32[] region) => CopySurface(S(source), region);
        public void CopySurface(ISurface<ColorBgra> source, RectInt32[] region, int start, int length) => CopySurface(S(source), region, start, length);
        public void CopySurface(ISurface<ColorBgra> source, Rectangle[] region) { foreach (var r in region) CopySurface(S(source), r); }
        public void Fill(RectInt32[] scans, int start, int length, ColorBgra color) => Clear(scans, start, length, color);
    }

    public static class ArrayExtensions { public static T[] CloneT<T>(this T[] array) => (T[])array.Clone(); }
    public static class StringExtensions
    {
        public static string Join(this IEnumerable<string> all, char between) => string.Join(between, all);
        public static string Join(this IEnumerable<string> all, string between) => string.Join(between, all);
        public static bool IsNullOrEmpty(this string s) => string.IsNullOrEmpty(s);
        public static bool IsNullOrWhiteSpace(this string s) => string.IsNullOrWhiteSpace(s);
    }
    public static class DisposableExtensions { }
    public static class ComparableExtensions
    {
        public static T Clamp<T>(this T value, T min, T max) where T : IComparable<T> => value.CompareTo(min) < 0 ? min : value.CompareTo(max) > 0 ? max : value;
        public static bool IsClamped<T>(this T value, T min, T max) where T : IComparable<T> => value.CompareTo(min) >= 0 && value.CompareTo(max) <= 0;
    }
    public static class EventHandlerExtensions
    {
        public static void Raise(this EventHandler to, object sender) => to?.Invoke(sender, EventArgs.Empty);
        public static void Raise(this EventHandler to, object sender, EventArgs e) => to?.Invoke(sender, e);
        public static void Raise<T>(this EventHandler<T> to, object sender, T e) => to?.Invoke(sender, e);
    }
    public static partial class MathUtil
    {
        public const double PIOver2 = Math.PI / 2, Sqrt2 = 1.4142135623730951;
        public static double Gaussian(double x, double a, double b, double c) => a * Math.Exp(-(x - b) * (x - b) / (2 * c * c));
        public static T Max<T>(T a, params ReadOnlySpan<T> more) where T : INumber<T> { foreach (var v in more) a = T.Max(a, v); return a; }
        public static T Min<T>(T a, params ReadOnlySpan<T> more) where T : INumber<T> { foreach (var v in more) a = T.Min(a, v); return a; }
        public static int Min(int v1, int v2) => Math.Min(v1, v2);
        public static int Min(int v1, int v2, int v3) => Math.Min(Math.Min(v1, v2), v3);
        public static int Min(int v1, int v2, int v3, int v4) => Math.Min(Math.Min(Math.Min(v1, v2), v3), v4);
        public static int Min(int v1, int v2, int v3, int v4, int v5) => Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5);
        public static int Min(int v1, int v2, int v3, int v4, int v5, int v6) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6);
        public static int Min(int v1, int v2, int v3, int v4, int v5, int v6, int v7) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6), v7);
        public static int Min(int v1, int v2, int v3, int v4, int v5, int v6, int v7, int v8) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6), v7), v8);
        public static int Max(int v1, int v2) => Math.Max(v1, v2);
        public static int Max(int v1, int v2, int v3) => Math.Max(Math.Max(v1, v2), v3);
        public static int Max(int v1, int v2, int v3, int v4) => Math.Max(Math.Max(Math.Max(v1, v2), v3), v4);
        public static int Max(int v1, int v2, int v3, int v4, int v5) => Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5);
        public static int Max(int v1, int v2, int v3, int v4, int v5, int v6) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6);
        public static int Max(int v1, int v2, int v3, int v4, int v5, int v6, int v7) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6), v7);
        public static int Max(int v1, int v2, int v3, int v4, int v5, int v6, int v7, int v8) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6), v7), v8);
        public static float Min(float v1, float v2) => Math.Min(v1, v2);
        public static float Min(float v1, float v2, float v3) => Math.Min(Math.Min(v1, v2), v3);
        public static float Min(float v1, float v2, float v3, float v4) => Math.Min(Math.Min(Math.Min(v1, v2), v3), v4);
        public static float Min(float v1, float v2, float v3, float v4, float v5) => Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5);
        public static float Min(float v1, float v2, float v3, float v4, float v5, float v6) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6);
        public static float Min(float v1, float v2, float v3, float v4, float v5, float v6, float v7) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6), v7);
        public static float Min(float v1, float v2, float v3, float v4, float v5, float v6, float v7, float v8) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6), v7), v8);
        public static float Max(float v1, float v2) => Math.Max(v1, v2);
        public static float Max(float v1, float v2, float v3) => Math.Max(Math.Max(v1, v2), v3);
        public static float Max(float v1, float v2, float v3, float v4) => Math.Max(Math.Max(Math.Max(v1, v2), v3), v4);
        public static float Max(float v1, float v2, float v3, float v4, float v5) => Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5);
        public static float Max(float v1, float v2, float v3, float v4, float v5, float v6) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6);
        public static float Max(float v1, float v2, float v3, float v4, float v5, float v6, float v7) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6), v7);
        public static float Max(float v1, float v2, float v3, float v4, float v5, float v6, float v7, float v8) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6), v7), v8);
        public static double Min(double v1, double v2) => Math.Min(v1, v2);
        public static double Min(double v1, double v2, double v3) => Math.Min(Math.Min(v1, v2), v3);
        public static double Min(double v1, double v2, double v3, double v4) => Math.Min(Math.Min(Math.Min(v1, v2), v3), v4);
        public static double Min(double v1, double v2, double v3, double v4, double v5) => Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5);
        public static double Min(double v1, double v2, double v3, double v4, double v5, double v6) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6);
        public static double Min(double v1, double v2, double v3, double v4, double v5, double v6, double v7) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6), v7);
        public static double Min(double v1, double v2, double v3, double v4, double v5, double v6, double v7, double v8) => Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(Math.Min(v1, v2), v3), v4), v5), v6), v7), v8);
        public static double Max(double v1, double v2) => Math.Max(v1, v2);
        public static double Max(double v1, double v2, double v3) => Math.Max(Math.Max(v1, v2), v3);
        public static double Max(double v1, double v2, double v3, double v4) => Math.Max(Math.Max(Math.Max(v1, v2), v3), v4);
        public static double Max(double v1, double v2, double v3, double v4, double v5) => Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5);
        public static double Max(double v1, double v2, double v3, double v4, double v5, double v6) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6);
        public static double Max(double v1, double v2, double v3, double v4, double v5, double v6, double v7) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6), v7);
        public static double Max(double v1, double v2, double v3, double v4, double v5, double v6, double v7, double v8) => Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(Math.Max(v1, v2), v3), v4), v5), v6), v7), v8);
    }
    public static partial class HashCodeUtil
    {
        public static int CombineHashCodes(int h1, int h2) => HashCode.Combine(h1, h2);
        public static int CombineHashCodes(int h1, int h2, int h3) => HashCode.Combine(HashCode.Combine(h1, h2), h3);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4) => HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9), h10);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9), h10), h11);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9), h10), h11), h12);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9), h10), h11), h12), h13);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9), h10), h11), h12), h13), h14);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9), h10), h11), h12), h13), h14), h15);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16) => HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(HashCode.Combine(h1, h2), h3), h4), h5), h6), h7), h8), h9), h10), h11), h12), h13), h14), h15), h16);
        public static int CreateHashCode<T>(IEnumerable<T> items) { var h = new HashCode(); foreach (var i in items) h.Add(i); return h.ToHashCode(); }
        public static int CreateHashCode<T>(T[] items) => CreateHashCode((IEnumerable<T>)items);
    }
    public static partial class Int64Util
    {
        public static long Clamp(long x, long min, long max) => x < min ? min : x > max ? max : x;
        public static byte ClampToByte(long x) => (byte)Clamp(x, 0, 255);
        public static int ClampToInt32(long x) => (int)Clamp(x, int.MinValue, int.MaxValue);
        public static bool IsClamped(long x, long min, long max) => x >= min && x <= max;
        public static int Log2(long x) => BitOperations.Log2((ulong)x);
        public static long Max(long a, long b, long c) => Math.Max(a, Math.Max(b, c));
        public static long Min(long a, long b, long c) => Math.Min(a, Math.Min(b, c));
        public static long GreatestCommonDivisor(long a, long b) { while (b != 0) (a, b) = (b, a % b); return Math.Abs(a); }
    }
    public static partial class Int32Util
    {
        public static int Max(int a, params int[] more) => Math.Max(a, more.Length == 0 ? a : more.Max());
        public static int Min(int a, params int[] more) => Math.Min(a, more.Length == 0 ? a : more.Min());
        public static int GreatestCommonDivisor(int a, int b) => (int)Int64Util.GreatestCommonDivisor(a, b);
        public static int Pow2RoundDown(int x) => x <= 0 ? 0 : 1 << System.Numerics.BitOperations.Log2((uint)x);
        public static int Log2RoundUp(int x) => x <= 1 ? 0 : System.Numerics.BitOperations.Log2((uint)(x - 1)) + 1;
        public static int RoundUpN(int x, int n) => (int)(((long)x + n - 1) / n * n);
        public static int RoundDownN(int x, int n) => x / n * n;
        public static int RoundUpLog2N(int x, int log2N) => (x + (1 << log2N) - 1) >> log2N << log2N;
        public static int RoundDownLog2N(int x, int log2N) => x >> log2N << log2N;
        public static int DivLog2RoundUp(int x, int log2N) => (x + (1 << log2N) - 1) >> log2N;
        public static int DivLog2RoundDown(int x, int log2N) => x >> log2N;
        public static int RotateLeft(int x, int count) => (int)System.Numerics.BitOperations.RotateLeft((uint)x, count);
        public static int RotateRight(int x, int count) => (int)System.Numerics.BitOperations.RotateRight((uint)x, count);
        public static bool SafeIsClamped(int x, int a, int b) => IsClamped(x, Math.Min(a, b), Math.Max(a, b));
    }
    public static partial class DoubleUtil
    {
        public static double SafeClamp(double x, double a, double b) => Clamp(x, Math.Min(a, b), Math.Max(a, b));
        public static bool SafeIsClamped(double x, double a, double b) => IsClamped(x, Math.Min(a, b), Math.Max(a, b));
    }
    public static partial class FloatUtil
    {
        public static float SafeClamp(float x, float a, float b) => Clamp(x, Math.Min(a, b), Math.Max(a, b));
        public static bool SafeIsClamped(float x, float a, float b) => IsClamped(x, Math.Min(a, b), Math.Max(a, b));
    }
    public static partial class ByteUtil { public static int Log2(byte x) => BitOperations.Log2(x); public static int HighestBit(byte x) => x == 0 ? 0 : 1 << BitOperations.Log2(x); }

    public static partial class ExceptionUtil
    {
        public static T ThrowArgumentNullException<T>(string name) => throw new ArgumentNullException(name);
        public static T ThrowArgumentException<T>(string message) => throw new ArgumentException(message);
        public static T ThrowInvalidOperationException<T>(string message) => throw new InvalidOperationException(message);
        public static T ThrowInvalidOperationException<T>() => throw new InvalidOperationException();
        public static void ThrowInvalidOperationException() => throw new InvalidOperationException();
        public static T ThrowNotSupportedException<T>() => throw new NotSupportedException();
        public static void ThrowNotSupportedException() => throw new NotSupportedException();
        public static void ThrowNotSupportedException(string message) => throw new NotSupportedException(message);
        public static T ThrowNotImplementedException<T>() => throw new NotImplementedException();
        public static T ThrowArgumentOutOfRangeException<T>(string name) => throw new ArgumentOutOfRangeException(name);
        public static void ThrowArgumentOutOfRangeException() => throw new ArgumentOutOfRangeException();
        public static void ThrowObjectDisposedException(object of) => throw new ObjectDisposedException(of?.GetType().Name);
        public static void ThrowIndexOutOfRangeException() => throw new IndexOutOfRangeException();
        public static void ThrowInternalErrorException() => throw new InternalErrorException();
        public static void ThrowInternalErrorException(string message) => throw new InternalErrorException(message);
    }
    public class InternalErrorException : Exception { public InternalErrorException() { } public InternalErrorException(string message) : base(message) { } public InternalErrorException(string message, Exception inner) : base(message, inner) { } }
    public class NotInitializedException : InvalidOperationException { public NotInitializedException() { } public NotInitializedException(string message) : base(message) { } }
    public class AlreadyInitializedException : InvalidOperationException { public AlreadyInitializedException() { } public AlreadyInitializedException(string message) : base(message) { } }

    public readonly partial struct UIScaleFactor : IEquatable<UIScaleFactor>, IComparable<UIScaleFactor>
    {
        public static UIScaleFactor FromDpi(int dpi) => new(dpi);
        public static UIScaleFactor FromScale(double scale) => new((int)Math.Round(scale * 96));
        public static UIScaleFactor Legacy => Current;
        public static UIScaleFactor Minimum => new(96);
        public static UIScaleFactor Maximum => new(960);
        public int CompareTo(UIScaleFactor o) => Dpi.CompareTo(o.Dpi);
        public bool Equals(UIScaleFactor o) => Dpi == o.Dpi;
        public override bool Equals(object o) => o is UIScaleFactor u && Equals(u);
        public override int GetHashCode() => Dpi;
        public static bool operator ==(UIScaleFactor a, UIScaleFactor b) => a.Dpi == b.Dpi;
        public static bool operator !=(UIScaleFactor a, UIScaleFactor b) => a.Dpi != b.Dpi;
        public static bool operator <(UIScaleFactor a, UIScaleFactor b) => a.Dpi < b.Dpi;
        public static bool operator >(UIScaleFactor a, UIScaleFactor b) => a.Dpi > b.Dpi;
        public static bool operator <=(UIScaleFactor a, UIScaleFactor b) => a.Dpi <= b.Dpi;
        public static bool operator >=(UIScaleFactor a, UIScaleFactor b) => a.Dpi >= b.Dpi;
        public double ConvertDipsToPixels(double v) => v * Scale;
        public float ConvertDipsToPixels(float v) => (float)(v * Scale);
        public SizeFloat ConvertDipsToPixels(SizeFloat v) => new(ConvertDipsToPixels(v.Width), ConvertDipsToPixels(v.Height));
        public SizeDouble ConvertDipsToPixels(SizeDouble v) => new(v.Width * Scale, v.Height * Scale);
        public int ConvertDipsToPixelsInt(int v) => (int)Math.Round(v * Scale);
        public SizeInt32 ConvertDipsToPixelsInt(SizeInt32 v) => new(ConvertDipsToPixelsInt(v.Width), ConvertDipsToPixelsInt(v.Height));
        public SizeInt32 ConvertDipsToPixelsInt(int w, int h) => new(ConvertDipsToPixelsInt(w), ConvertDipsToPixelsInt(h));
        public double ConvertPixelsToDips(double v) => v / Scale;
        public float ConvertPixelsToDips(float v) => (float)(v / Scale);
        public int ConvertPixelsToDipsInt(int v) => (int)Math.Round(v / Scale);
        public SizeInt32 ConvertPixelsToDipsInt(SizeInt32 v) => new(ConvertPixelsToDipsInt(v.Width), ConvertPixelsToDipsInt(v.Height));
        public float ConvertFontPointsToPixels(float v) => (float)(v * Scale * 96 / 72);
        public double ConvertFontPointsToPixels(double v) => v * Scale * 96 / 72;
        public static float ConvertFontPointsToDips(float v) => v * 96 / 72;
        public static double ConvertFontPointsToDips(double v) => v * 96 / 72;
    }

    public partial class PdnBaseForm
    {
        public void RefreshGlass(bool invalidateAndPerformLayout) { }
        public void Flash() { }
        public void RestoreWindow() { if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal; }
        public Rectangle GlassInsetLeftRect => default;
        public Rectangle GlassInsetRightRect => default;
        public Rectangle WindowBoundsToClientBounds(Rectangle r) => new(PointToClient(r.Location), r.Size);
        protected virtual void OnThemeConfigChanged() { }
        protected virtual void OnIsCompositionEnabledChanged() { }
        protected virtual void OnNonClientActivated() { }
        protected virtual void OnNonClientDeactivate() { }
        protected virtual void OnNonClientMouseEnter() { }
        protected virtual void OnNonClientMouseLeave() { }
        protected virtual void OnWindowStateChanged(FormWindowState oldValue, FormWindowState newValue) { }
        protected virtual void OnQueryEndSession(System.ComponentModel.CancelEventArgs e) { }
    }

    public readonly unsafe partial struct RegionPtr<T> : IEquatable<RegionPtr<T>>
    {
        public RegionPtr(object owner, T* ptr, int width, int height, int stride) : this(ptr, width, height, stride) { }
        public RegionPtr(object owner, T* ptr, SizeInt32 size, int stride) : this(ptr, size, stride) { }
        public static RegionPtr<T> Empty => default;
        public int ElementSize => sizeof(T);
        public nint Count => (nint)Width * Height;
        public bool IsContiguous => Stride == Width * sizeof(T);
        public int Margin => Stride - Width * sizeof(T);
        public nint BufferSize => IsEmpty ? 0 : (nint)Stride * (Height - 1) + (nint)Width * sizeof(T);
        public RegionRowPtr<T> Row0 => new(Ptr, Width);
        public RegionPtr<T> SliceColumns(int x, int width) => Slice(new RectInt32(x, 0, width, Height));
        public RegionPtr<T> SliceRows(int y, int height) => Slice(new RectInt32(0, y, Width, height));
        public bool TryCopyTo(RegionPtr<T> to) { if (to.Width < Width || to.Height < Height) return false; CopyTo(to); return true; }
        public bool Equals(RegionPtr<T> o) => Ptr == o.Ptr && Width == o.Width && Height == o.Height && Stride == o.Stride;
        public override bool Equals(object o) => o is RegionPtr<T> r && Equals(r);
        public override int GetHashCode() => HashCode.Combine((nint)Ptr, Width, Height, Stride);
        public static bool operator ==(in RegionPtr<T> a, in RegionPtr<T> b) => a.Equals(b);
        public static bool operator !=(in RegionPtr<T> a, in RegionPtr<T> b) => !a.Equals(b);
    }
    public static unsafe partial class RegionPtrExtensions
    {
        public static bool CheckOffset<T>(this RegionPtr<T> r, int x, int y) where T : unmanaged => (uint)x < (uint)r.Width && (uint)y < (uint)r.Height;
        public static bool CheckOffset<T>(this RegionPtr<T> r, Point2Int32 p) where T : unmanaged => r.CheckOffset(p.X, p.Y);
        public static void VerifyOffset<T>(this RegionPtr<T> r, int x, int y) where T : unmanaged { if (!r.CheckOffset(x, y)) throw new ArgumentOutOfRangeException(); }
        public static void VerifyOffset<T>(this RegionPtr<T> r, Point2Int32 p) where T : unmanaged => r.VerifyOffset(p.X, p.Y);
        public static RegionPtr<T> Slice<T>(this RegionPtr<T> r, Point2Int32 p) where T : unmanaged => r.Slice(new RectInt32(p.X, p.Y, r.Width - p.X, r.Height - p.Y));
        public static RegionPtr<T> Slice<T>(this RegionPtr<T> r, Point2Int32 p, SizeInt32 s) where T : unmanaged => r.Slice(new RectInt32(p, s));
        public static RegionPtr<T> Slice<T>(this RegionPtr<T> r, Point2Int32 p, int width, int height) where T : unmanaged => r.Slice(new RectInt32(p.X, p.Y, width, height));
        public static RegionPtr<T> Slice<T>(this RegionPtr<T> r, SizeInt32 s) where T : unmanaged => r.Slice(new RectInt32(default, s));
        public static RegionPtr<T> Slice<T>(this RegionPtr<T> r, int x, int y, SizeInt32 s) where T : unmanaged => r.Slice(new RectInt32(x, y, s.Width, s.Height));
        public static RegionPtr<T> Slice<T>(this RegionPtr<T> r, int x, int y, int width, int height) where T : unmanaged => r.Slice(new RectInt32(x, y, width, height));
        public static RegionPtrOffsetView<T> OffsetView<T>(this RegionPtr<T> r, Vector2Int32 v) where T : unmanaged => new(r, new(v.X, v.Y));
        public static void CopyToClipped<T>(this RegionPtr<T> r, RegionPtr<T> to) where T : unmanaged { var s = new RectInt32(0, 0, Math.Min(r.Width, to.Width), Math.Min(r.Height, to.Height)); r.Slice(s).CopyTo(to.Slice(s)); }
        public static IBitmap<T> ToBitmap<T>(this RegionPtr<T> r) where T : unmanaged { var made = new Picture<T>(r.Width, r.Height); r.CopyTo(made.All); return made; }
        public static IBitmap<T> ToBitmap<T>(this RegionPtr<T> r, BitmapAllocationOptions options) where T : unmanaged => r.ToBitmap();
    }
}

namespace PaintDotNet.PropertySystem
{
    public partial class StaticListChoiceProperty
    {
        public static StaticListChoiceProperty CreateForEnum<TEnum>(object name, TEnum defaultValue) where TEnum : struct => CreateForEnum(typeof(TEnum), name, defaultValue, false);
        public static StaticListChoiceProperty CreateForEnum(Type enumType, object name, object defaultValue) => CreateForEnum(enumType, name, defaultValue, false);
    }
    public sealed partial class PropertyCollection
    {
        public bool TryGetProperty(object propertyName, out Property property) { property = this[propertyName]; return property != null; }
    }
    public enum ManagedColorPropertyAlphaMode { SupportsAlpha = 2, OpaqueOnly = 3 }
    public sealed class ManagedColorProperty : Property<ManagedColor>
    {
        public ManagedColorPropertyAlphaMode AlphaMode { get; }
        public ManagedColorProperty(object name, ManagedColor defaultValue) : this(name, defaultValue, ManagedColorPropertyAlphaMode.SupportsAlpha) { }
        public ManagedColorProperty(object name, ManagedColor defaultValue, ManagedColorPropertyAlphaMode alphaMode) : this(name, defaultValue, alphaMode, false) { }
        public ManagedColorProperty(object name, ManagedColor defaultValue, ManagedColorPropertyAlphaMode alphaMode, bool readOnly) : this(name, defaultValue, alphaMode, readOnly, ValueValidationFailureResult.Ignore) { }
        public ManagedColorProperty(object name, ManagedColor defaultValue, ManagedColorPropertyAlphaMode alphaMode, bool readOnly, ValueValidationFailureResult result) : base(name, defaultValue, readOnly, result) => AlphaMode = alphaMode;
        ManagedColorProperty(ManagedColorProperty of, ManagedColorProperty _) : base(of, of) => AlphaMode = of.AlphaMode;
        public override Property Clone() => new ManagedColorProperty(this, this);
        protected override bool ValidateNewValueT(ManagedColor newValue) => newValue is not null;
        protected override ManagedColor OnClampNewValueT(ManagedColor newValue) => newValue ?? DefaultValue;
    }
}

namespace PaintDotNet.IO
{
    public static unsafe partial class StreamExtensions
    {
        public static int ProperRead(this Stream s, byte[] buffer, int offset, int count) => s.ReadAtLeast(buffer.AsSpan(offset, count), count, false);
        public static void CopyTo(this Stream s, Stream to, byte[] buffer) { int n; while ((n = s.Read(buffer, 0, buffer.Length)) > 0) to.Write(buffer, 0, n); }
        public static byte? TryReadByte(this Stream s) => s.TryReadValue<byte>(out var v) ? v : null;
        public static bool? TryReadBoolean(this Stream s) => s.TryReadValue<byte>(out var v) ? v != 0 : null;
        public static short? TryReadInt16(this Stream s) => s.TryReadValue<short>(out var v) ? v : null;
        public static ushort? TryReadUInt16(this Stream s) => s.TryReadValue<ushort>(out var v) ? v : null;
        public static int? TryReadInt32(this Stream s) => s.TryReadValue<int>(out var v) ? v : null;
        public static uint? TryReadUInt32(this Stream s) => s.TryReadValue<uint>(out var v) ? v : null;
        public static bool TryReadValue<T>(this Stream s, out T value) where T : unmanaged { fixed (T* p = &value) { var span = new Span<byte>(p, sizeof(T)); span.Clear(); return s.ReadAtLeast(span, span.Length, false) == span.Length; } }
        public static T? TryReadValue<T>(this Stream s) where T : unmanaged => s.TryReadValue(out T v) ? v : null;
        public static void WriteValue<T>(this Stream s, T value) where T : unmanaged => s.Write(new ReadOnlySpan<byte>(&value, sizeof(T)));
        public static void WriteInt16(this Stream s, short v) => s.WriteValue(v);
        public static void WriteUInt16(this Stream s, ushort v) => s.WriteValue(v);
        public static void WriteInt32(this Stream s, int v) => s.WriteValue(v);
        public static void WriteUInt32(this Stream s, uint v) => s.WriteValue(v);
        public static void WriteBoolean(this Stream s, bool v) => s.WriteByte(v ? (byte)1 : (byte)0);
    }
}

namespace PaintDotNet.SystemLayer
{
    public enum VisualStyleClass { Classic, Aero, Other }
    public static class UI
    {
        public static VisualStyleClass VisualStyleClass => VisualStyleClass.Other;
        public static float GetXScaleFactor() => (float)UIScaleFactor.Current.Scale;
        public static float GetYScaleFactor() => (float)UIScaleFactor.Current.Scale;
        public static int ScaleWidth(int width) => (int)Math.Round(width * GetXScaleFactor());
        public static int ScaleHeight(int height) => (int)Math.Round(height * GetYScaleFactor());
        public static float ScaleWidth(float width) => width * GetXScaleFactor();
        public static float ScaleHeight(float height) => height * GetYScaleFactor();
        public static Size ScaleSize(Size size) => new(ScaleWidth(size.Width), ScaleHeight(size.Height));
        public static Size ScaleSize(int width, int height) => new(ScaleWidth(width), ScaleHeight(height));
        public static bool IsScrollBarSmoothScrollingEnabled => true;
        public static void SuspendControlPainting(Control c) { }
        public static void ResumeControlPainting(Control c) { }
        public static void EnableShield(Button button, bool enableShield) { }
        public static void FlashForm(Form form) { }
    }
}

namespace PaintDotNet.Rendering
{
    public enum GeometryCombineMode { Union = 0, Intersect = 1, Xor = 2, Exclude = 3 }
    // Rows times columns; a point is a row in front of it.
    public partial struct Matrix3x2Float : IEquatable<Matrix3x2Float>
    {
        Matrix3x2 _m;
        Matrix3x2Float(Matrix3x2 m) => _m = m;
        public Matrix3x2Float(float m11, float m12, float m21, float m22, float offsetX, float offsetY) => _m = new(m11, m12, m21, m22, offsetX, offsetY);
        public float M11 { readonly get => _m.M11; set => _m.M11 = value; }
        public float M12 { readonly get => _m.M12; set => _m.M12 = value; }
        public float M21 { readonly get => _m.M21; set => _m.M21 = value; }
        public float M22 { readonly get => _m.M22; set => _m.M22 = value; }
        public float OffsetX { readonly get => _m.M31; set => _m.M31 = value; }
        public float OffsetY { readonly get => _m.M32; set => _m.M32 = value; }
        public Vector2Float Offset { readonly get => new(OffsetX, OffsetY); set { OffsetX = value.X; OffsetY = value.Y; } }
        public float this[int row, int column] { readonly get => _m[row, column]; set => _m[row, column] = value; }
        public static object BoxedIdentity { get; } = Identity;
        public static Matrix3x2Float Identity => new(Matrix3x2.Identity);
        public static Matrix3x2Float NaN => new(float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN);
        public readonly bool IsIdentity => _m.IsIdentity;
        public readonly bool IsTranslation => M11 == 1 && M12 == 0 && M21 == 0 && M22 == 1;
        public readonly bool IsIntegerTranslation => IsTranslation && MathF.Floor(OffsetX) == OffsetX && MathF.Floor(OffsetY) == OffsetY;
        public readonly bool IsRectilinear => M12 == 0 && M21 == 0 || M11 == 0 && M22 == 0;
        public readonly bool IsFinite => float.IsFinite(M11 + M12 + M21 + M22 + OffsetX + OffsetY);
        public readonly float Determinant => _m.GetDeterminant();
        public readonly bool HasInverse => Determinant != 0;
        public readonly Matrix3x2Float Inverse => Matrix3x2.Invert(_m, out var i) ? new(i) : throw new InvalidOperationException();
        public void Invert() => this = Inverse;
        static float Rad(float a) => a * MathF.PI / 180;
        static Vector2 V(float x, float y) => new(x, y);
        public static Matrix3x2Float Multiply(in Matrix3x2Float a, in Matrix3x2Float b) => new(a._m * b._m);
        public static Matrix3x2Float operator *(in Matrix3x2Float a, in Matrix3x2Float b) => new(a._m * b._m);
        public void Append(in Matrix3x2Float m) => _m *= m._m;
        public void Prepend(in Matrix3x2Float m) => _m = m._m * _m;
        public static Matrix3x2Float Translation(float dx, float dy) => new(Matrix3x2.CreateTranslation(dx, dy));
        public static Matrix3x2Float Translation(Vector2Float o) => Translation(o.X, o.Y);
        public static Matrix3x2Float Translation(Point2Float o) => Translation(o.X, o.Y);
        public static Matrix3x2Float Scaling(float s) => new(Matrix3x2.CreateScale(s));
        public static Matrix3x2Float Scaling(float x, float y) => new(Matrix3x2.CreateScale(x, y));
        public static Matrix3x2Float Scaling(Vector2Float s) => Scaling(s.X, s.Y);
        public static Matrix3x2Float ScalingAt(float x, float y, float cx, float cy) => new(Matrix3x2.CreateScale(x, y, V(cx, cy)));
        public static Matrix3x2Float ScalingAt(float s, float cx, float cy) => ScalingAt(s, s, cx, cy);
        public static Matrix3x2Float ScalingAt(float s, Point2Float c) => ScalingAt(s, s, c.X, c.Y);
        public static Matrix3x2Float ScalingAt(float x, float y, Point2Float c) => ScalingAt(x, y, c.X, c.Y);
        public static Matrix3x2Float ScalingAt(Vector2Float s, Point2Float c) => ScalingAt(s.X, s.Y, c.X, c.Y);
        public static Matrix3x2Float ScalingAt(Vector2Float s, float cx, float cy) => ScalingAt(s.X, s.Y, cx, cy);
        public static Matrix3x2Float RotationByRadians(float r) => new(Matrix3x2.CreateRotation(r));
        public static Matrix3x2Float RotationAtByRadians(float r, float cx, float cy) => new(Matrix3x2.CreateRotation(r, V(cx, cy)));
        public static Matrix3x2Float RotationAtByRadians(float r, Point2Float c) => RotationAtByRadians(r, c.X, c.Y);
        public static Matrix3x2Float Rotation(float a) => RotationByRadians(Rad(a));
        public static Matrix3x2Float RotationAt(float a, float cx, float cy) => RotationAtByRadians(Rad(a), cx, cy);
        public static Matrix3x2Float RotationAt(float a, Point2Float c) => RotationAt(a, c.X, c.Y);
        public static Matrix3x2Float SkewingByRadians(float x, float y) => new(Matrix3x2.CreateSkew(x, y));
        public static Matrix3x2Float SkewingAtByRadians(float x, float y, float cx, float cy) => new(Matrix3x2.CreateSkew(x, y, V(cx, cy)));
        public static Matrix3x2Float SkewingAtByRadians(float x, float y, Point2Float c) => SkewingAtByRadians(x, y, c.X, c.Y);
        public static Matrix3x2Float Skewing(float x, float y) => SkewingByRadians(Rad(x), Rad(y));
        public static Matrix3x2Float SkewingAt(float x, float y, float cx, float cy) => SkewingAtByRadians(Rad(x), Rad(y), cx, cy);
        public static Matrix3x2Float SkewingAt(float x, float y, Point2Float c) => SkewingAt(x, y, c.X, c.Y);
        public void Translate(float dx, float dy) => Append(Translation(dx, dy));
        public void TranslatePrepend(float dx, float dy) => Prepend(Translation(dx, dy));
        public void Translate(Vector2Float o) => Append(Translation(o));
        public void TranslatePrepend(Vector2Float o) => Prepend(Translation(o));
        public void Translate(Point2Float o) => Append(Translation(o));
        public void TranslatePrepend(Point2Float o) => Prepend(Translation(o));
        public void Scale(float s) => Append(Scaling(s));
        public void ScalePrepend(float s) => Prepend(Scaling(s));
        public void Scale(float x, float y) => Append(Scaling(x, y));
        public void ScalePrepend(float x, float y) => Prepend(Scaling(x, y));
        public void Scale(Vector2Float s) => Append(Scaling(s));
        public void ScalePrepend(Vector2Float s) => Prepend(Scaling(s));
        public void ScaleAt(float x, float y, float cx, float cy) => Append(ScalingAt(x, y, cx, cy));
        public void ScaleAtPrepend(float x, float y, float cx, float cy) => Prepend(ScalingAt(x, y, cx, cy));
        public void ScaleAt(float s, float cx, float cy) => Append(ScalingAt(s, cx, cy));
        public void ScaleAtPrepend(float s, float cx, float cy) => Prepend(ScalingAt(s, cx, cy));
        public void ScaleAt(float s, Point2Float c) => Append(ScalingAt(s, c));
        public void ScaleAtPrepend(float s, Point2Float c) => Prepend(ScalingAt(s, c));
        public void ScaleAt(float x, float y, Point2Float c) => Append(ScalingAt(x, y, c));
        public void ScaleAtPrepend(float x, float y, Point2Float c) => Prepend(ScalingAt(x, y, c));
        public void ScaleAt(Vector2Float s, Point2Float c) => Append(ScalingAt(s, c));
        public void ScaleAtPrepend(Vector2Float s, Point2Float c) => Prepend(ScalingAt(s, c));
        public void ScaleAt(Vector2Float s, float cx, float cy) => Append(ScalingAt(s, cx, cy));
        public void ScaleAtPrepend(Vector2Float s, float cx, float cy) => Prepend(ScalingAt(s, cx, cy));
        public void Rotate(float a) => Append(Rotation(a));
        public void RotatePrepend(float a) => Prepend(Rotation(a));
        public void RotateAt(float a, float cx, float cy) => Append(RotationAt(a, cx, cy));
        public void RotateAtPrepend(float a, float cx, float cy) => Prepend(RotationAt(a, cx, cy));
        public void RotateAt(float a, Point2Float c) => Append(RotationAt(a, c));
        public void RotateAtPrepend(float a, Point2Float c) => Prepend(RotationAt(a, c));
        public void RotateByRadians(float a) => Append(RotationByRadians(a));
        public void RotateByRadiansPrepend(float a) => Prepend(RotationByRadians(a));
        public void RotateAtByRadians(float a, float cx, float cy) => Append(RotationAtByRadians(a, cx, cy));
        public void RotateAtByRadiansPrepend(float a, float cx, float cy) => Prepend(RotationAtByRadians(a, cx, cy));
        public void RotateAtByRadians(float a, Point2Float c) => Append(RotationAtByRadians(a, c));
        public void RotateAtByRadiansPrepend(float a, Point2Float c) => Prepend(RotationAtByRadians(a, c));
        public void Skew(float x, float y) => Append(Skewing(x, y));
        public void SkewPrepend(float x, float y) => Prepend(Skewing(x, y));
        public void SkewAt(float x, float y, float cx, float cy) => Append(SkewingAt(x, y, cx, cy));
        public void SkewAtPrepend(float x, float y, float cx, float cy) => Prepend(SkewingAt(x, y, cx, cy));
        public void SkewAt(float x, float y, Point2Float c) => Append(SkewingAt(x, y, c));
        public void SkewAtPrepend(float x, float y, Point2Float c) => Prepend(SkewingAt(x, y, c));
        public void SkewByRadians(float x, float y) => Append(SkewingByRadians(x, y));
        public void SkewByRadiansPrepend(float x, float y) => Prepend(SkewingByRadians(x, y));
        public void SkewAtByRadians(float x, float y, float cx, float cy) => Append(SkewingAtByRadians(x, y, cx, cy));
        public void SkewAtByRadiansPrepend(float x, float y, float cx, float cy) => Prepend(SkewingAtByRadians(x, y, cx, cy));
        public void SkewAtByRadians(float x, float y, Point2Float c) => Append(SkewingAtByRadians(x, y, c));
        public void SkewAtByRadiansPrepend(float x, float y, Point2Float c) => Prepend(SkewingAtByRadians(x, y, c));
        public readonly Point2Float Transform(Point2Float p) => new(p.X * M11 + p.Y * M21 + OffsetX, p.X * M12 + p.Y * M22 + OffsetY);
        public readonly Point2Float Transform(float x, float y) => Transform(new Point2Float(x, y));
        public readonly Vector2Float Transform(Vector2Float v) => new(v.X * M11 + v.Y * M21, v.X * M12 + v.Y * M22);
        public readonly RectFloat Transform(RectFloat r)
        {
            Point2Float a = Transform(r.X, r.Y), b = Transform(r.Right, r.Y), c = Transform(r.X, r.Bottom), d = Transform(r.Right, r.Bottom);
            float x = Math.Min(Math.Min(a.X, b.X), Math.Min(c.X, d.X)), y = Math.Min(Math.Min(a.Y, b.Y), Math.Min(c.Y, d.Y));
            return new(x, y, Math.Max(Math.Max(a.X, b.X), Math.Max(c.X, d.X)) - x, Math.Max(Math.Max(a.Y, b.Y), Math.Max(c.Y, d.Y)) - y);
        }
        public static implicit operator Matrix3x2(in Matrix3x2Float m) => m._m;
        public static implicit operator Matrix3x2Float(in Matrix3x2 m) => new(m);
        public static explicit operator Matrix(in Matrix3x2Float m) => new(m.M11, m.M12, m.M21, m.M22, m.OffsetX, m.OffsetY);
        public readonly bool Equals(Matrix3x2Float o) => _m == o._m;
        public override readonly bool Equals(object o) => o is Matrix3x2Float m && Equals(m);
        public override readonly int GetHashCode() => _m.GetHashCode();
        public static bool operator ==(in Matrix3x2Float a, in Matrix3x2Float b) => a._m == b._m;
        public static bool operator !=(in Matrix3x2Float a, in Matrix3x2Float b) => a._m != b._m;
        public override readonly string ToString() => _m.ToString();
    }

    public partial struct Matrix5x4Float : IEquatable<Matrix5x4Float>
    {
        public float M11 { readonly get; set; }
        public float M12 { readonly get; set; }
        public float M13 { readonly get; set; }
        public float M14 { readonly get; set; }
        public float M21 { readonly get; set; }
        public float M22 { readonly get; set; }
        public float M23 { readonly get; set; }
        public float M24 { readonly get; set; }
        public float M31 { readonly get; set; }
        public float M32 { readonly get; set; }
        public float M33 { readonly get; set; }
        public float M34 { readonly get; set; }
        public float M41 { readonly get; set; }
        public float M42 { readonly get; set; }
        public float M43 { readonly get; set; }
        public float M44 { readonly get; set; }
        public float M51 { readonly get; set; }
        public float M52 { readonly get; set; }
        public float M53 { readonly get; set; }
        public float M54 { readonly get; set; }
        public Matrix5x4Float(float m11, float m12, float m13, float m14, float m21, float m22, float m23, float m24, float m31, float m32, float m33, float m34, float m41, float m42, float m43, float m44, float m51, float m52, float m53, float m54) { M11 = m11; M12 = m12; M13 = m13; M14 = m14; M21 = m21; M22 = m22; M23 = m23; M24 = m24; M31 = m31; M32 = m32; M33 = m33; M34 = m34; M41 = m41; M42 = m42; M43 = m43; M44 = m44; M51 = m51; M52 = m52; M53 = m53; M54 = m54; }
        public static Matrix5x4Float Identity => new(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0);
        public static object BoxedIdentity { get; } = Identity;
        public readonly bool IsIdentity => Equals(Identity);
        public readonly bool IsFinite => float.IsFinite(M11 + M12 + M13 + M14 + M21 + M22 + M23 + M24 + M31 + M32 + M33 + M34 + M41 + M42 + M43 + M44 + M51 + M52 + M53 + M54);
        public static Matrix5x4Float NaN => new(float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN);
        public float this[int row, int column] { readonly get => (row * 4 + column) switch { 0 => M11, 1 => M12, 2 => M13, 3 => M14, 4 => M21, 5 => M22, 6 => M23, 7 => M24, 8 => M31, 9 => M32, 10 => M33, 11 => M34, 12 => M41, 13 => M42, 14 => M43, 15 => M44, 16 => M51, 17 => M52, 18 => M53, 19 => M54, _ => throw new ArgumentOutOfRangeException() }; set { switch (row * 4 + column) { case 0: M11 = value; break; case 1: M12 = value; break; case 2: M13 = value; break; case 3: M14 = value; break; case 4: M21 = value; break; case 5: M22 = value; break; case 6: M23 = value; break; case 7: M24 = value; break; case 8: M31 = value; break; case 9: M32 = value; break; case 10: M33 = value; break; case 11: M34 = value; break; case 12: M41 = value; break; case 13: M42 = value; break; case 14: M43 = value; break; case 15: M44 = value; break; case 16: M51 = value; break; case 17: M52 = value; break; case 18: M53 = value; break; case 19: M54 = value; break; default: throw new ArgumentOutOfRangeException(); } } }
        internal readonly float[] All => new[] { M11, M12, M13, M14, M21, M22, M23, M24, M31, M32, M33, M34, M41, M42, M43, M44, M51, M52, M53, M54 };
        public readonly bool Equals(Matrix5x4Float o) => M11 == o.M11 && M12 == o.M12 && M13 == o.M13 && M14 == o.M14 && M21 == o.M21 && M22 == o.M22 && M23 == o.M23 && M24 == o.M24 && M31 == o.M31 && M32 == o.M32 && M33 == o.M33 && M34 == o.M34 && M41 == o.M41 && M42 == o.M42 && M43 == o.M43 && M44 == o.M44 && M51 == o.M51 && M52 == o.M52 && M53 == o.M53 && M54 == o.M54;
        public override readonly bool Equals(object o) => o is Matrix5x4Float m && Equals(m);
        public override readonly int GetHashCode() => HashCode.Combine(M11, M12, M21, M22, M33, M31, M32, M23);
        public static bool operator ==(in Matrix5x4Float a, in Matrix5x4Float b) => a.Equals(b);
        public static bool operator !=(in Matrix5x4Float a, in Matrix5x4Float b) => !a.Equals(b);
        public override readonly string ToString() => string.Join(", ", All);
        public Matrix5x4Float(in Matrix4x4Float m) : this(m.M11, m.M12, m.M13, m.M14, m.M21, m.M22, m.M23, m.M24, m.M31, m.M32, m.M33, m.M34, m.M41, m.M42, m.M43, m.M44, 0, 0, 0, 0) { }
    }
    public partial struct Matrix4x4Float : IEquatable<Matrix4x4Float>
    {
        public float M11 { readonly get; set; }
        public float M12 { readonly get; set; }
        public float M13 { readonly get; set; }
        public float M14 { readonly get; set; }
        public float M21 { readonly get; set; }
        public float M22 { readonly get; set; }
        public float M23 { readonly get; set; }
        public float M24 { readonly get; set; }
        public float M31 { readonly get; set; }
        public float M32 { readonly get; set; }
        public float M33 { readonly get; set; }
        public float M34 { readonly get; set; }
        public float M41 { readonly get; set; }
        public float M42 { readonly get; set; }
        public float M43 { readonly get; set; }
        public float M44 { readonly get; set; }
        public Matrix4x4Float(float m11, float m12, float m13, float m14, float m21, float m22, float m23, float m24, float m31, float m32, float m33, float m34, float m41, float m42, float m43, float m44) { M11 = m11; M12 = m12; M13 = m13; M14 = m14; M21 = m21; M22 = m22; M23 = m23; M24 = m24; M31 = m31; M32 = m32; M33 = m33; M34 = m34; M41 = m41; M42 = m42; M43 = m43; M44 = m44; }
        public static Matrix4x4Float Identity => new(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1);
        public static object BoxedIdentity { get; } = Identity;
        public readonly bool IsIdentity => Equals(Identity);
        public readonly bool IsFinite => float.IsFinite(M11 + M12 + M13 + M14 + M21 + M22 + M23 + M24 + M31 + M32 + M33 + M34 + M41 + M42 + M43 + M44);
        public static Matrix4x4Float NaN => new(float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN);
        public float this[int row, int column] { readonly get => (row * 4 + column) switch { 0 => M11, 1 => M12, 2 => M13, 3 => M14, 4 => M21, 5 => M22, 6 => M23, 7 => M24, 8 => M31, 9 => M32, 10 => M33, 11 => M34, 12 => M41, 13 => M42, 14 => M43, 15 => M44, _ => throw new ArgumentOutOfRangeException() }; set { switch (row * 4 + column) { case 0: M11 = value; break; case 1: M12 = value; break; case 2: M13 = value; break; case 3: M14 = value; break; case 4: M21 = value; break; case 5: M22 = value; break; case 6: M23 = value; break; case 7: M24 = value; break; case 8: M31 = value; break; case 9: M32 = value; break; case 10: M33 = value; break; case 11: M34 = value; break; case 12: M41 = value; break; case 13: M42 = value; break; case 14: M43 = value; break; case 15: M44 = value; break; default: throw new ArgumentOutOfRangeException(); } } }
        internal readonly float[] All => new[] { M11, M12, M13, M14, M21, M22, M23, M24, M31, M32, M33, M34, M41, M42, M43, M44 };
        public readonly bool Equals(Matrix4x4Float o) => M11 == o.M11 && M12 == o.M12 && M13 == o.M13 && M14 == o.M14 && M21 == o.M21 && M22 == o.M22 && M23 == o.M23 && M24 == o.M24 && M31 == o.M31 && M32 == o.M32 && M33 == o.M33 && M34 == o.M34 && M41 == o.M41 && M42 == o.M42 && M43 == o.M43 && M44 == o.M44;
        public override readonly bool Equals(object o) => o is Matrix4x4Float m && Equals(m);
        public override readonly int GetHashCode() => HashCode.Combine(M11, M12, M21, M22, M33, M31, M32, M23);
        public static bool operator ==(in Matrix4x4Float a, in Matrix4x4Float b) => a.Equals(b);
        public static bool operator !=(in Matrix4x4Float a, in Matrix4x4Float b) => !a.Equals(b);
        public override readonly string ToString() => string.Join(", ", All);
        public static Matrix4x4Float Multiply(in Matrix4x4Float a, in Matrix4x4Float b) => (Matrix4x4)a * (Matrix4x4)b;
        public static Matrix4x4Float operator *(in Matrix4x4Float a, in Matrix4x4Float b) => (Matrix4x4)a * (Matrix4x4)b;
        public void Append(in Matrix4x4Float m) => this *= m;
        public void Prepend(in Matrix4x4Float m) => this = m * this;
        public static implicit operator Matrix4x4(in Matrix4x4Float m) => new(m.M11, m.M12, m.M13, m.M14, m.M21, m.M22, m.M23, m.M24, m.M31, m.M32, m.M33, m.M34, m.M41, m.M42, m.M43, m.M44);
        public static implicit operator Matrix4x4Float(in Matrix4x4 m) => new(m.M11, m.M12, m.M13, m.M14, m.M21, m.M22, m.M23, m.M24, m.M31, m.M32, m.M33, m.M34, m.M41, m.M42, m.M43, m.M44);
        public readonly bool HasInverse => Matrix4x4.Invert(this, out _);
        public readonly Matrix4x4Float Inverse => Matrix4x4.Invert(this, out var i) ? i : throw new InvalidOperationException();
        public static explicit operator Matrix4x4Float(in Matrix3x2Float m) => new Matrix4x4((Matrix3x2)m);
        static float Rad(float a) => a * MathF.PI / 180;
        public static Matrix4x4Float Translation(float dx, float dy, float dz) => Matrix4x4.CreateTranslation(dx, dy, dz);
        public static Matrix4x4Float Scaling(float x, float y, float z) => Matrix4x4.CreateScale(x, y, z);
        public static Matrix4x4Float Perspective(float depth) => new(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, depth == 0 ? 0 : -1 / depth, 0, 0, 0, 1);
        public static Matrix4x4Float RotationArbitraryAxisByRadians(float x, float y, float z, float r) => Matrix4x4.CreateFromAxisAngle(Vector3.Normalize(new(x, y, z)), r);
        public static Matrix4x4Float RotationArbitraryAxis(float x, float y, float z, float a) => RotationArbitraryAxisByRadians(x, y, z, Rad(a));
        public static Matrix4x4Float RotationXByRadians(float r) => Matrix4x4.CreateRotationX(r);
        public static Matrix4x4Float RotationX(float a) => Matrix4x4.CreateRotationX(Rad(a));
        public static Matrix4x4Float RotationYByRadians(float r) => Matrix4x4.CreateRotationY(r);
        public static Matrix4x4Float RotationY(float a) => Matrix4x4.CreateRotationY(Rad(a));
        public static Matrix4x4Float RotationZByRadians(float r) => Matrix4x4.CreateRotationZ(r);
        public static Matrix4x4Float RotationZ(float a) => Matrix4x4.CreateRotationZ(Rad(a));
        public void Translate(float x, float y, float z) => Append(Translation(x, y, z));
        public void TranslatePrepend(float x, float y, float z) => Prepend(Translation(x, y, z));
        public void Scale(float x, float y, float z) => Append(Scaling(x, y, z));
        public void ScalePrepend(float x, float y, float z) => Prepend(Scaling(x, y, z));
        public void Rotate(float x, float y, float z, float a) => Append(RotationArbitraryAxis(x, y, z, a));
        public void RotatePrepend(float x, float y, float z, float a) => Prepend(RotationArbitraryAxis(x, y, z, a));
        public void RotateByRadians(float x, float y, float z, float a) => Append(RotationArbitraryAxisByRadians(x, y, z, a));
        public void RotateByRadiansPrepend(float x, float y, float z, float a) => Prepend(RotationArbitraryAxisByRadians(x, y, z, a));
        public void RotateX(float a) => Append(RotationX(a));
        public void RotateXPrepend(float a) => Prepend(RotationX(a));
        public void RotateXByRadians(float a) => Append(RotationXByRadians(a));
        public void RotateXByRadiansPrepend(float a) => Prepend(RotationXByRadians(a));
        public void RotateY(float a) => Append(RotationY(a));
        public void RotateYPrepend(float a) => Prepend(RotationY(a));
        public void RotateYByRadians(float a) => Append(RotationYByRadians(a));
        public void RotateYByRadiansPrepend(float a) => Prepend(RotationYByRadians(a));
        public void RotateZ(float a) => Append(RotationZ(a));
        public void RotateZPrepend(float a) => Prepend(RotationZ(a));
        public void RotateZByRadians(float a) => Append(RotationZByRadians(a));
        public void RotateZByRadiansPrepend(float a) => Prepend(RotationZByRadians(a));
    }
    public partial struct Matrix4x3Float : IEquatable<Matrix4x3Float>
    {
        public float M11 { readonly get; set; }
        public float M12 { readonly get; set; }
        public float M13 { readonly get; set; }
        public float M21 { readonly get; set; }
        public float M22 { readonly get; set; }
        public float M23 { readonly get; set; }
        public float M31 { readonly get; set; }
        public float M32 { readonly get; set; }
        public float M33 { readonly get; set; }
        public float M41 { readonly get; set; }
        public float M42 { readonly get; set; }
        public float M43 { readonly get; set; }
        public Matrix4x3Float(float m11, float m12, float m13, float m21, float m22, float m23, float m31, float m32, float m33, float m41, float m42, float m43) { M11 = m11; M12 = m12; M13 = m13; M21 = m21; M22 = m22; M23 = m23; M31 = m31; M32 = m32; M33 = m33; M41 = m41; M42 = m42; M43 = m43; }
        public static Matrix4x3Float Identity => new(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0);
        public static object BoxedIdentity { get; } = Identity;
        public readonly bool IsIdentity => Equals(Identity);
        public readonly bool IsFinite => float.IsFinite(M11 + M12 + M13 + M21 + M22 + M23 + M31 + M32 + M33 + M41 + M42 + M43);
        public static Matrix4x3Float NaN => new(float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN, float.NaN);
        public float this[int row, int column] { readonly get => (row * 3 + column) switch { 0 => M11, 1 => M12, 2 => M13, 3 => M21, 4 => M22, 5 => M23, 6 => M31, 7 => M32, 8 => M33, 9 => M41, 10 => M42, 11 => M43, _ => throw new ArgumentOutOfRangeException() }; set { switch (row * 3 + column) { case 0: M11 = value; break; case 1: M12 = value; break; case 2: M13 = value; break; case 3: M21 = value; break; case 4: M22 = value; break; case 5: M23 = value; break; case 6: M31 = value; break; case 7: M32 = value; break; case 8: M33 = value; break; case 9: M41 = value; break; case 10: M42 = value; break; case 11: M43 = value; break; default: throw new ArgumentOutOfRangeException(); } } }
        internal readonly float[] All => new[] { M11, M12, M13, M21, M22, M23, M31, M32, M33, M41, M42, M43 };
        public readonly bool Equals(Matrix4x3Float o) => M11 == o.M11 && M12 == o.M12 && M13 == o.M13 && M21 == o.M21 && M22 == o.M22 && M23 == o.M23 && M31 == o.M31 && M32 == o.M32 && M33 == o.M33 && M41 == o.M41 && M42 == o.M42 && M43 == o.M43;
        public override readonly bool Equals(object o) => o is Matrix4x3Float m && Equals(m);
        public override readonly int GetHashCode() => HashCode.Combine(M11, M12, M21, M22, M33, M31, M32, M23);
        public static bool operator ==(in Matrix4x3Float a, in Matrix4x3Float b) => a.Equals(b);
        public static bool operator !=(in Matrix4x3Float a, in Matrix4x3Float b) => !a.Equals(b);
        public override readonly string ToString() => string.Join(", ", All);
    }
    public enum MatrixMultiplyOrder { Prepend, Append, Replace }

    public static unsafe partial class PixelKernels
    {
        public static void ExtractChannel(RegionPtr<byte> to, RegionPtr<ColorBgra32> from, int channel) { for (int y = 0; y < to.Height; y++) { var t = to.GetRowPtr(y); var f = (byte*)from.GetRowPtr(y) + channel; for (int x = 0; x < to.Width; x++) t[x] = f[4 * x]; } }
        public static void ReplaceChannel(RegionPtr<ColorBgra32> to, RegionPtr<byte> from, int channel) { for (int y = 0; y < to.Height; y++) { var t = (byte*)to.GetRowPtr(y) + channel; var f = from.GetRowPtr(y); for (int x = 0; x < to.Width; x++) t[4 * x] = f[x]; } }
        public static void SetAlphaChannel(RegionPtr<ColorBgra32> to, ColorAlpha8 a) { for (int y = 0; y < to.Height; y++) { var t = to.GetRowPtr(y); for (int x = 0; x < to.Width; x++) t[x].A = a.A; } }
    }
}
