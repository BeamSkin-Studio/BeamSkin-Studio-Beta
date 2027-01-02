// What came to the older parts later.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;
using PaintDotNet.ComponentModel;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet
{
    public static class Pair { public static Pair<T, U> Create<T, U>(T first, U second) => new(first, second); }

    sealed class NoGraphics : IDisposable
    {
        readonly Bitmap _none = new(1, 1);
        public Graphics Graphics { get; }
        public NoGraphics() => Graphics = Graphics.FromImage(_none);
        public void Dispose() { Graphics.Dispose(); _none.Dispose(); }
    }

    public enum FitSurfaceOptions { Default = 0, DisableMultiThreadedOptimizations = 1, UseGammaCorrection = 2 }

    public sealed unsafe partial class Surface
    {
        protected override void Dispose(bool disposing)
        {
            if (disposing) { scan0?.Dispose(); scan0 = null; }
            base.Dispose(disposing);
        }
        public Surface(SizeInt32 size) : this(size.Width, size.Height) { }
        ColorBgra* ISurface<ColorBgra>.Scan0 => (ColorBgra*)Scan0.VoidStar;
        public void Render(RegionPtr<ColorBgra> dst, Point2Int32 offset)
        {
            for (int y = 0; y < dst.Height; y++) new Span<ColorBgra>(GetPointAddress(offset.X, offset.Y + y), dst.Width).CopyTo(new Span<ColorBgra>(dst.GetRowPtr(y), dst.Width));
        }
        public RegionPtr<ColorBgra> AsRegionPtr() => new((ColorBgra*)Scan0.VoidStar, Width, Height, Stride);
        public Surface CreateWindow(RectInt32 r) => CreateWindow((Rectangle)r);
        public ColorBgra* GetPointPointer(int x, int y) => GetPointAddress(x, y);
        public ColorBgra* GetPointPointerUnchecked(int x, int y) => GetPointAddressUnchecked(x, y);
        public ColorBgra* GetRowPointer(int y) => GetRowAddress(y);
        public ColorBgra* GetRowPointerUnchecked(int y) => GetRowAddressUnchecked(y);
        public ref ColorBgra GetPointReference(int x, int y) => ref *GetPointAddress(x, y);
        public ref ColorBgra GetPointReferenceUnchecked(int x, int y) => ref *GetPointAddressUnchecked(x, y);
        public ref ColorBgra GetPointReference(Point p) => ref *GetPointAddress(p.X, p.Y);
        public ref ColorBgra GetRowReference(int y) => ref *GetRowAddress(y);
        public ref ColorBgra GetRowReferenceUnchecked(int y) => ref *GetRowAddressUnchecked(y);
        public Bitmap CreateAliasedBitmap(RectInt32 r) => CreateAliasedBitmap((Rectangle)r);
        public Bitmap CreateAliasedBitmap(bool alpha) => CreateAliasedBitmap(Bounds, alpha);
        public IBitmap<ColorBgra32> CreateSharedBitmap() => new Picture<ColorBgra32>(new((ColorBgra32*)Scan0.VoidStar, Width, Height, Stride), this);
        public static Surface CopyFromGdipImage(Image image) { using var plain = new Bitmap(image); return CopyFromBitmap(plain); }
        public static Surface CopyFromGdipImage(Image image, bool detectDishonestAlpha) => CopyFromGdipImage(image);
        static Surface S(ISurface<ColorBgra> s) => (Surface)s;
        public void CopySurface(ISurface<ColorBgra> source) => CopySurface(S(source));
        public void CopySurface(ISurface<ColorBgra> source, Rectangle roi) => CopySurface(S(source), roi);
        public void CopySurface(ISurface<ColorBgra> source, Point dst, Rectangle roi) => CopySurface(S(source), dst, roi);
        public void CopySurface(ISurface<ColorBgra> source, Rectangle[] rois, int start, int length) => CopySurface(S(source), rois, start, length);
        public void CopySurface(Surface source, RectInt32 roi) => CopySurface(source, (Rectangle)roi);
        public void CopySurface(Surface source, Point2Int32 dst) => CopySurface(source, (Point)dst);
        public void CopySurface(Surface source, Point2Int32 dst, RectInt32 roi) => CopySurface(source, (Point)dst, (Rectangle)roi);
        public void CopySurface(Surface source, RectInt32[] rois) { foreach (var r in rois) CopySurface(source, (Rectangle)r); }
        public void CopySurface(Surface source, RectInt32[] rois, int start, int length) { for (int i = start; i < start + length; i++) CopySurface(source, (Rectangle)rois[i]); }
        public void Clear(RectInt32 rect, ColorBgra color) => Clear((Rectangle)rect, color);
        public void Clear(RectInt32[] scans, ColorBgra color) { foreach (var r in scans) Clear((Rectangle)r, color); }
        public void Clear(RectInt32[] scans, int start, int length, ColorBgra color) { for (int i = start; i < start + length; i++) Clear((Rectangle)scans[i], color); }
        public void Fill(ColorBgra color) => Clear(color);
        public void Fill(Rectangle rect, ColorBgra color) => Clear(rect, color);
        public void Fill(RectInt32 rect, ColorBgra color) => Clear((Rectangle)rect, color);
        public void Fill(PdnRegion region, ColorBgra color) => Clear(region, color);
        public void Fill(RectInt32[] scans, ColorBgra color) => Clear(scans, color);
        public void ClearWithCheckerboardPattern() => ClearWithCheckboardPattern();
        public void ClearWithCheckerboardPattern(int dx, int dy)
        {
            for (int y = 0; y < Height; y++)
                for (int x = 0; x < Width; x++) { byte v = (byte)((((x + dx) ^ (y + dy)) & 8) * 8 + 191); *GetPointAddressUnchecked(x, y) = ColorBgra.FromBgra(v, v, v, 255); }
        }
        public void FitSurface(ResamplingAlgorithm algorithm, Surface source, FitSurfaceOptions options) => FitSurface(algorithm, source);
        public void FitSurface(ResamplingAlgorithm algorithm, Surface source, Rectangle roi, FitSurfaceOptions options) => FitSurface(algorithm, source, roi);
    }

    public abstract unsafe partial class PixelOp
    {
        public void Apply(Surface dst, Surface src, RectInt32[] rois, int start, int length) => Apply(dst, src, rois.Select(r => (Rectangle)r).ToArray(), start, length);
        public void Apply(Surface dst, Surface src, IList<RectInt32> rois, int start, int length) => Apply(dst, src, rois.Select(r => (Rectangle)r).ToArray(), start, length);
    }
    public abstract unsafe partial class UnaryPixelOp
    {
        public void Apply(Surface surface, RectInt32 roi) => Apply(surface, (Rectangle)roi);
        public void Apply(Surface surface, RectInt32[] rois) { foreach (var r in rois) Apply(surface, (Rectangle)r); }
        public void Apply(Surface surface, RectInt32[] rois, int start, int length) { for (int i = start; i < start + length; i++) Apply(surface, (Rectangle)rois[i]); }
    }
    public abstract unsafe partial class BinaryPixelOp
    {
        public void Apply(ISurface<ColorBgra> both, ISurface<ColorBgra> rhs) => Apply(both.AsRegionPtr(), rhs.AsRegionPtr());
        public void Apply(ISurface<ColorBgra> dst, ISurface<ColorBgra> lhs, ISurface<ColorBgra> rhs) => Apply(dst.AsRegionPtr(), lhs.AsRegionPtr(), rhs.AsRegionPtr());
        public void Apply(RegionPtr<ColorBgra> both, RegionPtr<ColorBgra> rhs) { for (int y = 0; y < both.Height; y++) Apply(both.GetRowPtr(y), rhs.GetRowPtr(y), both.Width); }
        public void Apply(RegionPtr<ColorBgra> dst, RegionPtr<ColorBgra> lhs, RegionPtr<ColorBgra> rhs) { for (int y = 0; y < dst.Height; y++) Apply(dst.GetRowPtr(y), lhs.GetRowPtr(y), rhs.GetRowPtr(y), dst.Width); }
        public void Apply(Surface dst, Surface lhs, Surface rhs, Rectangle r) => Apply(dst, r.Location, lhs, r.Location, rhs, r.Location, r.Size);
        public void UnsafeApply(SizeInt32 size, ColorBgra* both, int bothStride, ColorBgra* rhs, int rhsStride) => Apply(new RegionPtr<ColorBgra>(both, size, bothStride), new RegionPtr<ColorBgra>(rhs, size, rhsStride));
        public void UnsafeApply(int width, int height, ColorBgra* both, int bothStride, ColorBgra* rhs, int rhsStride) => UnsafeApply(new SizeInt32(width, height), both, bothStride, rhs, rhsStride);
    }

    public sealed partial class PdnRegion : IIsDisposed
    {
        public bool IsDisposed => disposed;
        public PdnRegion(RectInt32 rect) : this((Rectangle)rect) { }
        public RectInt32 GetBoundsRectInt32() => GetBoundsInt();
        public long GetArea64() => GetRegionScansReadOnlyInt().Sum(r => (long)r.Width * r.Height);
        public void Exclude(RectInt32 rect) => Exclude((Rectangle)rect);
        public static PdnRegion FromRectangles(RectInt32[] rects) => FromRectangles((IEnumerable<RectInt32>)rects);
        public static PdnRegion FromRectangles(IEnumerable<RectInt32> rects) { var all = rects.Select(r => (Rectangle)r).ToArray(); return Utility.RectanglesToRegion(all, 0, all.Length); }
    }

    public sealed partial class UserBlendOps
    {
        public static Type FromLayerBlendMode(LayerBlendMode mode) => mode switch
        {
            LayerBlendMode.Multiply => typeof(MultiplyBlendOp), LayerBlendMode.Additive => typeof(AdditiveBlendOp), LayerBlendMode.ColorBurn => typeof(ColorBurnBlendOp),
            LayerBlendMode.ColorDodge => typeof(ColorDodgeBlendOp), LayerBlendMode.Reflect => typeof(ReflectBlendOp), LayerBlendMode.Glow => typeof(GlowBlendOp),
            LayerBlendMode.Overlay => typeof(OverlayBlendOp), LayerBlendMode.Difference => typeof(DifferenceBlendOp), LayerBlendMode.Negation => typeof(NegationBlendOp),
            LayerBlendMode.Lighten => typeof(LightenBlendOp), LayerBlendMode.Darken => typeof(DarkenBlendOp), LayerBlendMode.Screen => typeof(ScreenBlendOp),
            LayerBlendMode.Xor => typeof(XorBlendOp), _ => typeof(NormalBlendOp),
        };
    }

    public sealed partial class Utility
    {
    }

    public sealed class EtchedLine : Control
    {
        public EtchedLine() { SetStyle(ControlStyles.Selectable, false); SetStyle(ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true); TabStop = false; }
        public override Size GetPreferredSize(Size proposed) => new(proposed.Width, 2);
        protected override void OnPaint(PaintEventArgs e) { e.Graphics.DrawLine(SystemPens.ControlDark, 0, Height / 2, Width, Height / 2); base.OnPaint(e); }
    }
}
