// The effects that Paint.NET has beyond Direct2D's own, each put together here from Direct2D's effects and from GpuShaders.cs.
// How they look follows what Paint.NET 3.36 (MIT licence) did on the processor, and the documentation of the properties.
using System;
using System.Collections.Generic;
using System.Linq;
using ComputeSharp;
using ComputeSharp.D2D1;
using ComputeSharp.D2D1.Interop;
using PaintDotNet.Direct2D1.Effects;
using PaintDotNet.Effects.Gpu;
using PaintDotNet.Imaging;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    static class Parts
    {
        public static float4 F(Vector4Float v) => new(v.X, v.Y, v.Z, v.W);
        public static float4 F(ColorRgba128Float c) => new(c.R, c.G, c.B, c.A);
        public static float4 F(ColorRgb96Float c) => new(c.R, c.G, c.B, 0);
        public static float4 F(float x, float y = 0, float z = 0, float w = 0) => new(x, y, z, w);
        public static float2 F2(Vector2Float v) => new(v.X, v.Y);
        public static float2 F2(Point2Float v) => new(v.X, v.Y);
        public static float Rad(float degrees) => degrees * MathF.PI / 180;
        public static int I(bool b) => b ? 1 : 0;

        // Every pixel needs those this far around it.
        static int Reach(float far) => (int)MathF.Ceiling(far) + 1;

        // ------------------------------------------------------------------------------------------------ alpha
        public static IDeviceImage Free(this Maker m, IDeviceImage of, bool premultiplied) => premultiplied ? m.Run(new Shaders.Turn(1, 0, 0, 0), of) : of;
        public static IDeviceImage Bound(this Maker m, IDeviceImage of, bool straight) => straight ? m.Run(new Shaders.Turn(0, 0, 1, 0), of) : of;
        public static IDeviceImage Back(this Maker m, IDeviceImage of, bool straight) => straight ? m.Run(new Shaders.Turn(1, 0, 0, 0), of) : of;
        public static IDeviceImage Turn(this Maker m, IDeviceImage of, bool premultiplied, int gamma) => gamma == 0 ? of : m.Run(new Shaders.Turn(I(premultiplied), gamma, I(premultiplied), 0), of);
        public static IDeviceImage Tone(this Maker m, IDeviceImage of, Shaders.Kind kind, bool premultiplied, float4 a = default, float4 b = default, float4 c = default, float4 d = default, float4 e = default, int gamma = 0, bool clamp = false) => m.Run(new Shaders.Tone((int)kind, I(premultiplied), gamma, I(clamp), a, b, c, d, e), of);
        public static IDeviceImage Color(this Maker m, float4 color) => m.Run(new Shaders.Fill(color));

        // ------------------------------------------------------------------------------------------------ edges and blurs (premultiplied)
        // (3: nothing beyond the edge)
        public static IDeviceImage Edge(this Maker m, IDeviceImage of, int edge)
        {
            if (edge == 3) return of;
            var b = m.New(new BorderEffect(m.Room));
            b.Properties.Input.Set(of);
            b.Properties.EdgeModeX.SetValue((BorderEdgeMode)edge); b.Properties.EdgeModeY.SetValue((BorderEdgeMode)edge);
            return b;
        }
        // (with any other edge the result is as large as what came in)
        public static IDeviceImage Kept(this Maker m, IDeviceImage made, int edge)
        {
            if (edge == 3) return made;
            var box = m.Box(m.In(0));
            if (!(MathF.Abs(box.X) < 1e6f && box.Width < 1e6f && box.Height < 1e6f)) return made;
            var c = m.New(new CropEffect(m.Room));
            c.Properties.Input.Set(made); c.Properties.Rect.SetValue(box);
            return c;
        }
        public static IDeviceImage Soft(this Maker m, IDeviceImage of, float deviation, BorderMode border = BorderMode.Hard, int fine = 1)
        {
            if (deviation <= 0) return of;
            var b = m.New(new GaussianBlurEffect(m.Room));
            b.Properties.Input.Set(of);
            b.Properties.StandardDeviation.SetValue(Math.Min(deviation, 250));
            b.Properties.Optimization.SetValue((GaussianBlurOptimization)Math.Min(fine, 2));
            b.Properties.BorderMode.SetValue(border);
            return b;
        }
        public static IDeviceImage Line(this Maker m, IDeviceImage of, float2 from, float2 to, int count, int kernel) => m.Run(new Shaders.Line(from, to, Math.Max(count, 1), kernel), Reach(MathF.Max(MathF.Max(MathF.Abs(from.X), MathF.Abs(from.Y)), MathF.Max(MathF.Abs(to.X), MathF.Abs(to.Y)))), new[] { of });
        public static IDeviceImage Square(this Maker m, IDeviceImage of, float radius)
        {
            if (radius <= 0) return of;
            int n = 2 * (int)MathF.Ceiling(radius) + 1;
            return m.Line(m.Line(of, new(-radius, 0), new(radius, 0), n, 0), new(0, -radius), new(0, radius), n, 0);
        }
        public static IDeviceImage Disc(this Maker m, IDeviceImage of, float radius, int quality)
        {
            if (radius < 0.3f) return of;
            float all = MathF.PI * radius * radius;
            int count = (int)Math.Clamp(all, 8, Math.Max(quality, 1) * 90);
            // (with fewer points than pixels, each point first takes in those next to it)
            float apart = MathF.Sqrt(all / count);
            if (apart > 1.2f) of = m.Soft(of, apart * 0.4f);
            return m.Run(new Shaders.Disc(radius, count, 0, 0), Reach(radius), new[] { of });
        }
        // How a brush takes in what is around: all pixels while there are few enough, then some of them spread evenly.
        static (int Count, int Side) Round(float radius, int most) { int side = 2 * (int)MathF.Ceiling(radius) + 1; return side * side <= most ? (side * side, side) : (most, 0); }
        public static IDeviceImage Rank(this Maker m, IDeviceImage of, float radius, float part, int bits)
        {
            if (radius <= 0) return of;
            var (count, side) = Round(radius, 441);
            return m.Run(new Shaders.Rank(MathF.Ceiling(radius), count, side, Math.Clamp(part, 0, 1), Math.Clamp(bits, 1, 16)), Reach(radius + 1), new[] { of });
        }
        public static IDeviceImage Near(this Maker m, IDeviceImage of, float radius, float limit, int kind)
        {
            if (radius <= 0) return of;
            var (count, side) = Round(radius, 1089);
            return m.Run(new Shaders.Near(MathF.Ceiling(radius), count, side, MathF.Max(limit, 1e-4f), kind), Reach(radius + 1), new[] { of });
        }
        public static IDeviceImage Oil(this Maker m, IDeviceImage of, float radius, int bins, bool square)
        {
            if (radius <= 0) return of;
            var (count, side) = Round(radius, 441);
            return m.Run(new Shaders.Oil(MathF.Ceiling(radius), count, side, Math.Clamp(bins, 2, 256), I(square)), Reach(radius + 1), new[] { of });
        }
        public static IDeviceImage Nine(this Maker m, IDeviceImage of, float angle, float middle, bool grey, bool premultiplied)
        {
            float r = Rad(angle), q = MathF.PI / 4;
            return m.Run(new Shaders.Nine(new(MathF.Cos(r + q), MathF.Cos(r + 2 * q), MathF.Cos(r + 3 * q), 0), new(MathF.Cos(r), middle, MathF.Cos(r + 4 * q), 0), new(MathF.Cos(r - q), MathF.Cos(r - 2 * q), MathF.Cos(r - 3 * q), 0), I(grey), I(premultiplied)), Reach(1), new[] { m.Edge(of, 0) });
        }
        public static IDeviceImage Edges(this Maker m, IDeviceImage of, bool premultiplied) => m.Run(new Shaders.Edges(I(premultiplied)), Reach(2), new[] { m.Edge(of, 0) });

        // ------------------------------------------------------------------------------------------------ several into one
        public static IDeviceImage Lay(this Maker m, IDeviceImage under, IDeviceImage over, CompositeMode mode = CompositeMode.SourceOver)
        {
            var c = m.New(new CompositeEffect(m.Room));
            c.Properties.Destination.Set(under);
            c.Properties.Sources.Set(new[] { over });
            c.Properties.Mode.SetValue(mode);
            return c;
        }
        public static IDeviceImage Mix(this Maker m, IDeviceImage under, IDeviceImage over, MixMode mode, bool straight)
        {
            int n = (int)mode;
            if (n >= 2000 && n < 3000) return m.Run(new Shaders.Blend(n - 2000, I(!straight), 0), under, over);
            under = m.Bound(under, straight); over = m.Bound(over, straight);
            IDeviceImage c;
            if (n < 1000) c = m.Lay(under, over, (CompositeMode)n);
            else if (mode == MixMode.AlphaMask) { var a = m.New(new AlphaMaskEffect(m.Room)); a.Properties.Destination.Set(under); a.Properties.Mask.Set(over); c = a; }
            else { var b = m.New(new BlendEffect(m.Room)); b.Properties.Destination.Set(under); b.Properties.Source.Set(over); b.Properties.Mode.SetValue((BlendMode)(n - 1000)); c = b; }
            return m.Back(c, straight);
        }
        public static IDeviceImage Moved(this Maker m, IDeviceImage of, float x, float y)
        {
            var a = m.New(new AffineTransform2DEffect(m.Room));
            a.Properties.Input.Set(of);
            a.Properties.TransformMatrix.SetValue(Matrix3x2Float.Translation(x, y));
            return a;
        }
        public static IDeviceImage Glow(this Maker m, IDeviceImage of, float radius, float brightness, float contrast, bool premultiplied)
        {
            var blurred = m.Back(m.Soft(m.Bound(of, !premultiplied), radius / 3), !premultiplied);
            return m.Run(new Shaders.Blend(10, I(premultiplied), 1), m.Tone(blurred, Shaders.Kind.Contrast, premultiplied, F(brightness, contrast), clamp: true), of);
        }

        public static IDeviceImage Bend(this Maker m, IDeviceImage of, int what, int side, int count, int edge, bool smooth, Point2Float center, float4 a, float4 b = default, int seed = 0, bool straight = false)
        {
            var box = m.Box(of);
            return m.Back(m.Run(new Shaders.Bend(what, side, count, edge, I(smooth), new(box.X, box.Y, box.X + box.Width, box.Y + box.Height), F2(center), seed, a, b), m.Bound(of, straight)), straight);
        }
    }

    // The effects with settings by name: what they start with, and how they are made.
    static class Dynamics
    {
        static readonly Random Any = new();
        internal static int Seed(int a, int b) => unchecked(a * 73856093 ^ b * 19349663);
        internal static int New() { lock (Any) return Any.Next(); }

        public static void Defaults(DynamicImage of)
        {
            if (of is SampleMapRenderer s) { s.InputCount = Math.Max(s.InputCount, 2); s.Properties.EdgeMode.SetValue(SampleMapEdgeMode.Clamp); s.Properties.SamplingMode.SetValue(SampleMapSamplingMode.Linear); return; }
            if (of is PdnDistortionEffect d)
            {
                d.Properties.Quality.SetValue(2);
                d.Properties.SamplingMode.SetValue(PdnDistortionSamplingMode.Linear);
                d.Properties.AlphaMode.SetValue(PdnDistortionAlphaMode.Premultiplied);
                d.Properties.EdgeMode.SetValue(of is PdnTileReflectionEffect or PdnPolarInversionEffect ? PdnDistortionEdgeMode.Wrap : of is PdnRotateZoomEffect ? PdnDistortionEdgeMode.Transparent : of is PdnFrostedGlassEffect or PdnDentsEffect ? PdnDistortionEdgeMode.Mirror : PdnDistortionEdgeMode.Clamp);
            }
            switch (of)
            {
                case PdnBulgeEffect e: e.Properties.Strength.SetValue(0.45f); e.Properties.Center.SetValue(new(500, 500)); e.Properties.Diameter.SetValue(1000); break;
                case PdnCrystalizeEffect e: e.Properties.CellSize.SetValue(8); e.Properties.SeedInstance.SetValue(New()); break;
                case PdnDentsEffect e:
                    e.Properties.Scale.SetValue(1024); e.Properties.NoiseScale.SetValue(25); e.Properties.NoiseRefraction.SetValue(50); e.Properties.NoiseDetail.SetValue(10); e.Properties.NoiseTurbulence.SetValue(10);
                    e.Properties.NoiseCenter.SetValue(new(512, 512)); e.Properties.NoiseAngle.SetValue(137.2f); e.Properties.NoiseSeedInstance.SetValue(New()); break;
                case PdnFrostedGlassEffect e: e.Properties.DiffusionExponent.SetValue(1); e.Properties.Quality.SetValue(2); e.Properties.SeedInstance.SetValue(New()); break;
                case PdnPolarInversionEffect e: e.Properties.Scale.SetValue(1); break;
                case PdnRadialBlurEffect e: e.Properties.Angle.SetValue(2); e.Properties.Quality.SetValue(2); e.Properties.AlphaMode.SetValue(PdnRadialBlurAlphaMode.Premultiplied); break;
                case PdnRotateZoomEffect e: e.Properties.Zoom.SetValue(1); break;
                case PdnTileReflectionEffect e: e.Properties.Angle.SetValue(30); e.Properties.TileSize.SetValue(40); e.Properties.Curvature.SetValue(8); break;
                case PdnTwistEffect e: e.Properties.Amount.SetValue(0.3f); e.Properties.Scale.SetValue(1); break;
                case PdnZoomBlurEffect e: e.Properties.Scale.SetValue(1.05f); e.Properties.AlphaExponent.SetValue(2); e.Properties.Quality.SetValue(2); e.Properties.BorderMode.SetValue(BorderMode.Hard); e.Properties.AlphaMode.SetValue(PdnZoomBlurAlphaMode.Premultiplied); break;
            }
        }

        public static IDeviceImage Make(DynamicImage of, Maker m)
        {
            static float4 F(float x, float y = 0, float z = 0, float w = 0) => new(x, y, z, w);
            if (of is SampleMapRenderer s)
            {
                var box = m.Box(m.In(0));
                int maps = s.Properties.SampleMaps.Count;
                var all = new IDeviceImage[maps];
                for (int i = 0; i < maps; i++) all[i] = m.Run(new Shaders.Mapped((int)s.Properties.EdgeMode.GetValue(), s.Properties.SamplingMode.GetValue() == SampleMapSamplingMode.Linear ? 1 : 0, new(box.X, box.Y, box.X + box.Width, box.Y + box.Height), 1f / maps), m.In(0), m.In(i + 1));
                var sum = all[0];
                for (int i = 1; i < maps; i++) sum = m.Run(new Shaders.TwoOperator(0), sum, all[i]);
                return sum;
            }
            var it = m.In(0);
            switch (of)
            {
                case PdnRadialBlurEffect e: { var p = e.Properties; int n = (int)Math.Clamp(p.Quality.GetValue() * 32, 1, 512); return m.Bend(it, 8, 1, n, 3, true, p.Center.GetValue(), F(Parts.Rad(p.Angle.GetValue())), straight: p.AlphaMode.GetValue() == PdnRadialBlurAlphaMode.Straight); }
                case PdnZoomBlurEffect e: { var p = e.Properties; int n = (int)Math.Clamp(p.Quality.GetValue() * 32, 1, 512); return m.Bend(it, 9, 1, n, p.BorderMode.GetValue() == BorderMode.Hard ? 0 : 3, true, p.Center.GetValue(), F(p.Scale.GetValue(), p.AlphaExponent.GetValue()), straight: p.AlphaMode.GetValue() == PdnZoomBlurAlphaMode.Straight); }
            }
            var d = (PdnDistortionEffect)of;
            int side = Math.Clamp(d.Properties.Quality.GetValue(), 1, 16), edge = (int)d.Properties.EdgeMode.GetValue();
            bool smooth = d.Properties.SamplingMode.GetValue() == PdnDistortionSamplingMode.Linear, straight = d.Properties.AlphaMode.GetValue() == PdnDistortionAlphaMode.Straight;
            IDeviceImage Bend(int what, Point2Float center, float4 a, float4 b = default, int seed = 0) => m.Bend(it, what, side, side * side, edge, smooth, center, a, b, seed, straight);
            switch (d)
            {
                case PdnBulgeEffect e: { var p = e.Properties; return Bend(0, p.Center.GetValue(), F(p.Strength.GetValue(), MathF.Max(p.Diameter.GetValue(), 1) / 2)); }
                case PdnTwistEffect e:
                {
                    var p = e.Properties; var box = m.Box(it);
                    float amount = -p.Amount.GetValue(), half = MathF.Max(MathF.Min(box.Width, box.Height) / 2, 1);
                    return Bend(1, p.Center.GetValue(), F(amount * MathF.Abs(amount) * 100, 1 / (half * MathF.Max(p.Scale.GetValue(), 1e-3f))));
                }
                case PdnPolarInversionEffect e: { var p = e.Properties; var box = m.Box(it); return Bend(2, p.Center.GetValue(), F(p.Scale.GetValue(), MathF.Min(box.Width, box.Height) / 2)); }
                case PdnDentsEffect e:
                {
                    var p = e.Properties;
                    float scale = 800 / MathF.Max(p.Scale.GetValue() * p.NoiseScale.GetValue(), 1e-3f), detail = 1 + p.NoiseDetail.GetValue() / 10, most = MathF.Floor(MathF.Log(scale) / MathF.Log(0.5f));
                    if (detail > most && most >= 1) detail = most;
                    return Bend(3, p.NoiseCenter.GetValue(), F(scale, p.NoiseRefraction.GetValue() / 100 / scale, detail, p.NoiseDetail.GetValue() / 100), F(Parts.Rad(p.NoiseAngle.GetValue()), MathF.PI * 2 * p.NoiseTurbulence.GetValue() / 10), Seed(p.NoiseSeed.GetValue(), p.NoiseSeedInstance.GetValue()));
                }
                case PdnCrystalizeEffect e: { var p = e.Properties; return Bend(4, default, F(MathF.Max(p.CellSize.GetValue(), 1)), seed: Seed(p.Seed.GetValue(), p.SeedInstance.GetValue())); }
                case PdnFrostedGlassEffect e:
                {
                    var p = e.Properties;
                    side = Math.Clamp(p.Quality.GetValue(), 1, 8);
                    return Bend(5, default, F(p.MinScatterRadius.GetValue(), p.MaxScatterRadius.GetValue(), 1 / MathF.Max(p.DiffusionExponent.GetValue(), 1e-3f)), seed: Seed(p.Seed.GetValue(), p.SeedInstance.GetValue()));
                }
                case PdnRotateZoomEffect e:
                {
                    var p = e.Properties; var box = m.Box(it); var o = p.Offset.GetValue();
                    return Bend(6, new(box.X + box.Width / 2, box.Y + box.Height / 2), F(Parts.Rad(-p.RollAngle.GetValue()), Parts.Rad(p.RollDirection.GetValue()), Parts.Rad(p.RollAmount.GetValue()), MathF.Sqrt(box.Width * box.Width + box.Height * box.Height)), F(1 / MathF.Max(p.Zoom.GetValue(), 1e-3f), -o.X * box.Width / 2, -o.Y * box.Height / 2));
                }
                case PdnTileReflectionEffect e:
                {
                    var p = e.Properties; var box = m.Box(it); var o = p.Offset.GetValue();
                    float c = p.Curvature.GetValue();
                    return Bend(7, new(box.X + box.Width / 2, box.Y + box.Height / 2), F(Parts.Rad(p.Angle.GetValue()), MathF.Max(p.TileSize.GetValue(), 1), c * MathF.Abs(c) / 10), F(o.X, o.Y));
                }
            }
            throw Lack.Of(of.GetType().Name);
        }
    }
}

namespace PaintDotNet.Direct2D1.Effects
{
    using static PaintDotNet.Direct2D1.Parts;
    using Kind = PaintDotNet.Direct2D1.Shaders.Kind;

    public sealed partial class BorderEffect
    {
        public BorderEffect(IDeviceEffectFactory factory, IDeviceImage input, BorderEdgeMode edgeMode) : this(factory, input, edgeMode, edgeMode) { }
    }
    public sealed partial class CompositeEffect
    {
        public CompositeEffect(IDeviceEffectFactory factory, IDeviceImage destination, IDeviceImage source, CompositeMode mode = CompositeMode.SourceOver) : this(factory) { Properties.Destination.Set(destination); Properties.Sources.Set(new[] { source }); Properties.Mode.SetValue(mode); }
    }
    public sealed partial class PassthroughEffect
    {
        public PassthroughEffect(IDeviceEffectFactory factory, IDeviceImage input, bool cached) : this(factory) { Properties.Input.Set(input); Properties.Cached.SetValue(cached); }
    }
    public sealed partial class PosterizeEffect
    {
        public PosterizeEffect(IDeviceEffectFactory factory, IDeviceImage input, int rgbValueCount) : this(factory) { Properties.Input.Set(input); Properties.RedValueCount.SetValue(rgbValueCount); Properties.GreenValueCount.SetValue(rgbValueCount); Properties.BlueValueCount.SetValue(rgbValueCount); }
    }
    public sealed partial class PrecisionEffect
    {
        public PrecisionEffect(IDeviceEffectFactory factory, IDeviceImage input, BufferPrecision precision) : this(factory) { Properties.Input.Set(input); Properties.Precision.SetValue(precision); }
    }

    sealed class AlphaMaskEffect2Graph : Graph<AlphaMaskEffect2.Props>
    {
        protected override void Start() => P.AlphaMode.SetValue(AlphaMaskAlphaMode2.Premultiplied);
        protected override IDeviceImage Make(Maker m) => m.Mix(m.In(0), m.In(1), MixMode.AlphaMask, P.AlphaMode.GetValue() == AlphaMaskAlphaMode2.Straight);
    }
    sealed class BlendEffect2Graph : Graph<BlendEffect2.Props>
    {
        protected override void Start() { P.AlphaMode.SetValue(BlendAlphaMode2.Premultiplied); P.ClampOutput.SetValue(true); }
        protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Blend((int)P.Mode.GetValue(), I(P.AlphaMode.GetValue() != BlendAlphaMode2.Straight), I(P.ClampOutput.GetValue())), m.In(0), m.In(1));
    }
    sealed class BokehBlurEffectGraph : Graph<BokehBlurEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(25); P.Quality.SetValue(3); P.EdgeMode.SetValue(BokehBlurEdgeMode.Transparent); P.AlphaMode.SetValue(BokehBlurAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == BokehBlurAlphaMode.Straight; return m.Kept(m.Back(m.Disc(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), P.Radius.GetValue(), P.Quality.GetValue()), s), (int)P.EdgeMode.GetValue()); }
    }
    sealed class BokehBlurMapEffectGraph : Graph<BokehBlurMapEffect.Props>
    {
        protected override void Start() { P.MaxRadius.SetValue(30); P.RadiusLevels.SetValue(10); P.MapIsNormalized.SetValue(true); P.Quality.SetValue(3); P.EdgeMode.SetValue(BokehBlurMapEdgeMode.Transparent); P.AlphaMode.SetValue(BokehBlurMapAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool s = P.AlphaMode.GetValue() == BokehBlurMapAlphaMode.Straight;
            var of = m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()); var made = of;
            int levels = Math.Clamp(P.RadiusLevels.GetValue(), 1, 12);
            float most = P.MaxRadius.GetValue(), all = P.MapIsNormalized.GetValue() ? 1 : most, before = 0;
            if (most <= 0) return m.In(0);
            for (int i = 1; i <= levels; i++) { float part = MathF.Pow(2, i - levels); made = m.Run(new Shaders.Nearer(before * all, part * all), made, m.Disc(of, part * most, P.Quality.GetValue()), m.In(1)); before = part; }
            return m.Kept(m.Back(made, s), (int)P.EdgeMode.GetValue());
        }
    }
    sealed class BorderEffect2Graph : Graph<BorderEffect2.Props> { protected override IDeviceImage Make(Maker m) => m.Edge(m.In(0), (int)P.EdgeMode.GetValue()); }
    sealed class ClampEffectGraph : Graph<ClampEffect.Props>
    {
        protected override void Start() { P.AlphaMode.SetValue(ClampAlphaMode.Premultiplied); P.Enabled.SetValue(true); }
        protected override IDeviceImage Make(Maker m) => P.Enabled.GetValue() ? m.Tone(m.In(0), Kind.Same, P.AlphaMode.GetValue() != ClampAlphaMode.Straight, clamp: true) : m.In(0);
    }
    sealed class ColorManagementEffectGraph : Graph<ColorManagementEffect.Props>
    {
        protected override void Start() { P.SourceRenderingIntent.SetValue(ColorManagementRenderingIntent.Perceptual); P.DestinationRenderingIntent.SetValue(ColorManagementRenderingIntent.Perceptual); P.AlphaMode.SetValue(ColorManagementAlphaMode.Premultiplied); P.Quality.SetValue((ColorManagementQuality)2); }
        protected override IDeviceImage Make(Maker m)
        {
            var c = m.Of(DeviceEffectIDs.ColorManagement, m.In(0)).Set(1, (int)P.SourceRenderingIntent.GetValue()).Set(3, (int)P.DestinationRenderingIntent.GetValue()).Set(4, (int)P.AlphaMode.GetValue()).Set(5, (int)P.Quality.GetValue());
            using var from = P.SourceColorContext.GetValue(); using var to = P.DestinationColorContext.GetValue();
            if (from != null) c.SetValueRef(0, DeviceEffectPropertyType.ColorContext, from);
            if (to != null) c.SetValueRef(2, DeviceEffectPropertyType.ColorContext, to);
            return c;
        }
    }
    sealed class ConvertAlphaEffectGraph : Graph<ConvertAlphaEffect.Props>
    {
        protected override void Start() => P.Mode.SetValue(ConvertAlphaMode.Passthrough);
        protected override IDeviceImage Make(Maker m) => P.Mode.GetValue() switch { ConvertAlphaMode.Premultiply => m.Bound(m.In(0), true), ConvertAlphaMode.UnPremultiply => m.Free(m.In(0), true), _ => m.In(0) };
    }
    sealed class PremultiplyEffect2Graph : Graph<PremultiplyEffect2.Props> { protected override void Start() => P.Enabled.SetValue(true); protected override IDeviceImage Make(Maker m) => m.Bound(m.In(0), P.Enabled.GetValue()); }
    sealed class UnPremultiplyEffect2Graph : Graph<UnPremultiplyEffect2.Props> { protected override void Start() => P.Enabled.SetValue(true); protected override IDeviceImage Make(Maker m) => m.Free(m.In(0), P.Enabled.GetValue()); }
    sealed class ConvertGammaEffectGraph : Graph<ConvertGammaEffect.Props>
    {
        protected override void Start() { P.Mode.SetValue(ConvertGammaMode.Passthrough); P.CustomExponent.SetValue(1); P.AlphaMode.SetValue(ConvertGammaAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != ConvertGammaAlphaMode.Straight; float e = P.CustomExponent.GetValue();
            return P.Mode.GetValue() switch { ConvertGammaMode.SrgbToLinear => m.Turn(m.In(0), p, 1), ConvertGammaMode.LinearToSrgb => m.Turn(m.In(0), p, 2), ConvertGammaMode.CustomExponent => m.Tone(m.In(0), Kind.Exponent, p, F(e)), ConvertGammaMode.InverseCustomExponent => m.Tone(m.In(0), Kind.Exponent, p, F(1 / e)), _ => m.In(0) };
        }
    }
    sealed class SrgbToLinearEffectGraph : Graph<SrgbToLinearEffect.Props> { protected override void Start() { P.Enabled.SetValue(true); P.AlphaMode.SetValue(SrgbToLinearAlphaMode.Premultiplied); } protected override IDeviceImage Make(Maker m) => m.Turn(m.In(0), P.AlphaMode.GetValue() != SrgbToLinearAlphaMode.Straight, I(P.Enabled.GetValue())); }
    sealed class LinearToSrgbEffectGraph : Graph<LinearToSrgbEffect.Props> { protected override void Start() { P.Enabled.SetValue(true); P.AlphaMode.SetValue(LinearToSrgbAlphaMode.Premultiplied); } protected override IDeviceImage Make(Maker m) => m.Turn(m.In(0), P.AlphaMode.GetValue() != LinearToSrgbAlphaMode.Straight, 2 * I(P.Enabled.GetValue())); }
    sealed class CroppedFloodEffectGraph : Graph<CroppedFloodEffect.Props>
    {
        protected override void Start() { P.Color.SetValue(new(0, 0, 0, 1)); P.BorderMode.SetValue(BorderMode.Hard); P.AlphaMode.SetValue(CroppedFloodAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            var c = m.New(new CropEffect(m.Room));
            c.Properties.Input.Set(m.Color(F(P.Color.GetValue()))); c.Properties.Rect.SetValue(P.Rect.GetValue()); c.Properties.BorderMode.SetValue(P.BorderMode.GetValue());
            return c;
        }
    }
    sealed class FloodEffect2Graph : Graph<FloodEffect2.Props> { protected override void Start() { P.Color.SetValue(new(0, 0, 0, 1)); P.AlphaMode.SetValue(FloodAlphaMode2.Premultiplied); } protected override IDeviceImage Make(Maker m) => m.Color(F(P.Color.GetValue())); }
    sealed class EmptyEffectGraph : Graph<EmptyEffect.Props> { protected override IDeviceImage Make(Maker m) { var c = m.New(new CropEffect(m.Room)); c.Properties.Input.Set(m.Color(default)); c.Properties.Rect.SetValue(new(0, 0, 0, 0)); return c; } }
    sealed class CrossFadeEffectGraph : Graph<CrossFadeEffect.Props> { protected override void Start() => P.SourceWeight.SetValue(0.5f); protected override IDeviceImage Make(Maker m) { float w = P.SourceWeight.GetValue(); return m.Run(new Shaders.Three(1), m.In(0), m.In(1), m.Color(F(w, w, w, w))); } }
    sealed class CrossFadeMaskEffectGraph : Graph<CrossFadeMaskEffect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Masked(), m.In(0), m.In(1), m.In(2)); }
    sealed class EdgeDetectionEffectGraph : Graph<EdgeDetectionEffect.Props>
    {
        protected override void Start() { P.Strength.SetValue(0.5f); P.AlphaMode.SetValue(AlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) => m.Of(DeviceEffectIDs.EdgeDetection, m.In(0)).Set(0, P.Strength.GetValue()).Set(1, P.BlurRadius.GetValue()).Set(2, (int)P.Mode.GetValue()).Set(3, P.OverlayEdges.GetValue()).Set(4, (int)P.AlphaMode.GetValue());
    }
    sealed class GammaTransferEffect2Graph : Graph<GammaTransferEffect2.Props>
    {
        protected override void Start()
        {
            P.RedAmplitude.SetValue(1); P.GreenAmplitude.SetValue(1); P.BlueAmplitude.SetValue(1); P.AlphaAmplitude.SetValue(1);
            P.RedExponent.SetValue(1); P.GreenExponent.SetValue(1); P.BlueExponent.SetValue(1); P.AlphaExponent.SetValue(1); P.AlphaMode.SetValue(GammaTransferAlphaMode2.Premultiplied);
        }
        protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Curve, P.AlphaMode.GetValue() != GammaTransferAlphaMode2.Straight, F(P.RedAmplitude.GetValue(), P.GreenAmplitude.GetValue(), P.BlueAmplitude.GetValue(), P.AlphaAmplitude.GetValue()),
            F(P.RedExponent.GetValue(), P.GreenExponent.GetValue(), P.BlueExponent.GetValue(), P.AlphaExponent.GetValue()), F(P.RedOffset.GetValue(), P.GreenOffset.GetValue(), P.BlueOffset.GetValue(), P.AlphaOffset.GetValue()),
            F(I(P.RedDisable.GetValue()), I(P.GreenDisable.GetValue()), I(P.BlueDisable.GetValue()), I(P.AlphaDisable.GetValue())), clamp: P.ClampOutput.GetValue());
    }
    sealed class GaussianBlurEffect2Graph : Graph<GaussianBlurEffect2.Props>
    {
        protected override void Start() { P.StandardDeviation.SetValue(3); P.Optimization.SetValue(GaussianBlurOptimization2.HighQuality); P.AlphaMode.SetValue(GaussianBlurAlphaMode2.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == GaussianBlurAlphaMode2.Straight; return m.Back(m.Soft(m.Bound(m.In(0), s), P.StandardDeviation.GetValue(), P.BorderMode.GetValue(), (int)P.Optimization.GetValue()), s); }
    }
    sealed class GaussianBlurMapEffectGraph : Graph<GaussianBlurMapEffect.Props>
    {
        protected override void Start() { P.MaxStandardDeviation.SetValue(10); P.StandardDeviationLevels.SetValue(10); P.MapIsNormalized.SetValue(true); P.Optimization.SetValue(GaussianBlurMapOptimization.Quality); P.AlphaMode.SetValue(GaussianBlurMapAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool s = P.AlphaMode.GetValue() == GaussianBlurMapAlphaMode.Straight;
            var of = m.Bound(m.In(0), s); var made = of;
            int levels = Math.Clamp(P.StandardDeviationLevels.GetValue(), 1, 24);
            float most = P.MaxStandardDeviation.GetValue(), all = P.MapIsNormalized.GetValue() ? 1 : most, before = 0;
            if (most <= 0) return m.In(0);
            for (int i = 1; i <= levels; i++) { float part = MathF.Pow((float)i / levels, 1.5f); made = m.Run(new Shaders.Nearer(before * all, part * all), made, m.Soft(of, part * most, P.BorderMode.GetValue(), (int)P.Optimization.GetValue()), m.In(1)); before = part; }
            return m.Back(made, s);
        }
    }
    sealed class GrayscaleEffect2Graph : Graph<GrayscaleEffect2.Props>
    {
        protected override void Start() { P.AlphaMode.SetValue(GrayscaleAlphaMode2.Premultiplied); P.InputGamma.SetValue(GrayscaleInputGamma2.Srgb); }
        protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Grey, P.AlphaMode.GetValue() != GrayscaleAlphaMode2.Straight, P.InputGamma.GetValue() == GrayscaleInputGamma2.Linear ? F(0.2126f, 0.7152f, 0.0722f) : F(0.299f, 0.587f, 0.114f));
    }
    sealed class HistogramEffect2Graph : Graph<HistogramEffect2.Props> { protected override void Start() { P.Bins.SetValue(256); P.InputAlphaMode.SetValue(HistogramAlphaMode2.Premultiplied); } protected override IDeviceImage Make(Maker m) => m.In(0); }
    sealed class PassthroughAnalysisEffectGraph : Graph<PassthroughAnalysisEffect.Props> { protected override IDeviceImage Make(Maker m) => m.In(0); }
    sealed class PassthroughEffectGraph : Graph<PassthroughEffect.Props> { protected override IDeviceImage Make(Maker m) => m.In(0); }
    sealed class PrecisionEffectGraph : Graph<PrecisionEffect.Props> { protected override IDeviceImage Make(Maker m) => m.In(0); }

    sealed class HlslBinaryFunctionEffectGraph : Graph<HlslBinaryFunctionEffect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Two((int)P.Function.GetValue()), P.Parameter1.GetValue() == HlslEffectParameter.Value ? m.Color(F(P.Value1.GetValue())) : m.In(0), P.Parameter2.GetValue() == HlslEffectParameter.Value ? m.Color(F(P.Value2.GetValue())) : m.In(1)); }
    sealed class HlslBinaryOperatorEffectGraph : Graph<HlslBinaryOperatorEffect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.TwoOperator((int)P.Operator.GetValue()), P.Parameter1.GetValue() == HlslEffectParameter.Value ? m.Color(F(P.Value1.GetValue())) : m.In(0), P.Parameter2.GetValue() == HlslEffectParameter.Value ? m.Color(F(P.Value2.GetValue())) : m.In(1)); }
    sealed class HlslTernaryFunctionEffectGraph : Graph<HlslTernaryFunctionEffect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Three((int)P.Function.GetValue()), P.Parameter1.GetValue() == HlslEffectParameter.Value ? m.Color(F(P.Value1.GetValue())) : m.In(0), P.Parameter2.GetValue() == HlslEffectParameter.Value ? m.Color(F(P.Value2.GetValue())) : m.In(1), P.Parameter3.GetValue() == HlslEffectParameter.Value ? m.Color(F(P.Value3.GetValue())) : m.In(2)); }
    sealed class HlslUnaryFunctionEffectGraph : Graph<HlslUnaryFunctionEffect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.One((int)P.Function.GetValue()), m.In(0)); }
    sealed class HlslUnaryOperatorEffectGraph : Graph<HlslUnaryOperatorEffect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.OneOperator((int)P.Operator.GetValue()), m.In(0)); }
    sealed class InputSelectorEffectGraph : Graph<InputSelectorEffect.Props> { protected override IDeviceImage Make(Maker m) => m.In(Math.Clamp(P.Index.GetValue(), 0, Math.Max(m.Inputs - 1, 0))); }
    sealed class InputSwizzleEffectGraph : Graph<InputSwizzleEffect.Props>
    {
        protected override void Start() { P.GreenInputChannel.SetValue((ChannelSelector)1); P.BlueInputChannel.SetValue((ChannelSelector)2); P.AlphaInputChannel.SetValue((ChannelSelector)3); P.AlphaMode.SetValue(InputSwizzleAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != InputSwizzleAlphaMode.Straight;
            IDeviceImage In(int i) => m.Free(m.In(i), p);
            return m.Bound(m.Run(new Shaders.Woven((int)P.RedInputChannel.GetValue(), (int)P.GreenInputChannel.GetValue(), (int)P.BlueInputChannel.GetValue(), (int)P.AlphaInputChannel.GetValue()), In(P.RedInputIndex.GetValue()), In(P.GreenInputIndex.GetValue()), In(P.BlueInputIndex.GetValue()), In(P.AlphaInputIndex.GetValue())), p);
        }
    }
    sealed class InvertAlphaEffectGraph : Graph<InvertAlphaEffect.Props> { protected override void Start() => P.AlphaMode.SetValue(InvertAlphaAlphaMode.Premultiplied); protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.InvertAlpha, P.AlphaMode.GetValue() != InvertAlphaAlphaMode.Straight); }
    sealed class InvertEffect2Graph : Graph<InvertEffect2.Props> { protected override void Start() => P.AlphaMode.SetValue(InvertAlphaMode2.Premultiplied); protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Invert, P.AlphaMode.GetValue() != InvertAlphaMode2.Straight); }
    sealed class LuminosityTableTransferEffectGraph : Graph<LuminosityTableTransferEffect.Props>
    {
        protected override void Start() { P.LuminosityTable.SetValue(new float[] { 0, 1 }); P.AlphaMode.SetValue(LuminosityTableTransferAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != LuminosityTableTransferAlphaMode.Straight;
            var of = m.Free(m.In(0), p); var grey = m.Tone(of, Kind.Grey, false, F(0.299f, 0.587f, 0.114f));
            var table = P.LuminosityTable.GetValue().ToArray();
            // (Direct2D's table takes premultiplied colours: these are all opaque meanwhile)
            var t = m.Of(DeviceEffectIDs.TableTransfer, m.Tone(grey, Kind.Opaque, false)).Set(0, table).Set(2, table).Set(4, table);
            return m.Bound(m.Run(new Shaders.Three(5), of, m.Tone(grey, Kind.Scale, false, F(1, 1, 1, 0)), m.Tone(t, Kind.Scale, false, F(1, 1, 1, 0))), p);
        }
    }
    sealed class MakeOpaqueEffectGraph : Graph<MakeOpaqueEffect.Props> { protected override void Start() => P.InputAlphaMode.SetValue(AlphaMode.Ignore); protected override IDeviceImage Make(Maker m) => m.Tone(m.Free(m.In(0), P.InputAlphaMode.GetValue() == AlphaMode.Premultiplied), Kind.Opaque, false); }
    sealed class MedianBlurEffectGraph : Graph<MedianBlurEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(10); P.Percentile.SetValue(0.5f); P.PrecisionBits.SetValue(8); P.EdgeMode.SetValue(MedianBlurEdgeMode.Transparent); P.AlphaMode.SetValue(MedianBlurAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == MedianBlurAlphaMode.Straight; return m.Kept(m.Back(m.Rank(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), P.Radius.GetValue(), P.Percentile.GetValue(), P.PrecisionBits.GetValue()), s), (int)P.EdgeMode.GetValue()); }
    }
    sealed class MixEffectGraph : Graph<MixEffect.Props> { protected override void Start() => P.AlphaMode.SetValue(MixAlphaMode.Premultiplied); protected override IDeviceImage Make(Maker m) => m.Mix(m.In(0), m.In(1), P.Mode.GetValue(), P.AlphaMode.GetValue() == MixAlphaMode.Straight); }
    sealed class PackFloat32EffectGraph : Graph<PackFloat32Effect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Pack((int)P.ModeLow.GetValue(), (int)P.ModeHigh.GetValue()), m.In(0), m.In(1)); }
    sealed class UnpackFloat16EffectGraph : Graph<UnpackFloat16Effect.Props> { protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Unpack((int)P.Channel.GetValue()), m.In(0)); }
    sealed class PixelSwizzleEffectGraph : Graph<PixelSwizzleEffect.Props>
    {
        protected override void Start() { P.Swizzle.SetValue(PixelSwizzle.RGBA); P.AlphaMode.SetValue(PixelSwizzleAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != PixelSwizzleAlphaMode.Straight; var of = m.Free(m.In(0), p); int n = (int)P.Swizzle.GetValue();
            return m.Bound(m.Run(new Shaders.Woven(n & 3, n >> 2 & 3, n >> 4 & 3, n >> 6 & 3), of, of, of, of), p);
        }
    }
    sealed class PosterizeEffect2Graph : Graph<PosterizeEffect2.Props>
    {
        protected override void Start() { P.RedValueCount.SetValue(4); P.GreenValueCount.SetValue(4); P.BlueValueCount.SetValue(4); P.AlphaValueCount.SetValue(4); P.AlphaMode.SetValue(PosterizeAlphaMode2.Premultiplied); }
        protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Steps, P.AlphaMode.GetValue() != PosterizeAlphaMode2.Straight, F(P.RedValueCount.GetValue(), P.GreenValueCount.GetValue(), P.BlueValueCount.GetValue(), P.AlphaValueCount.GetValue()), F(I(P.RedDisable.GetValue()), I(P.GreenDisable.GetValue()), I(P.BlueDisable.GetValue()), I(P.AlphaDisable.GetValue())));
    }
    sealed class PrimitiveBlendEffectGraph : Graph<PrimitiveBlendEffect.Props>
    {
        protected override void Start() { P.SourceBlend.SetValue(BlendOption.One); P.DestinationBlend.SetValue(BlendOption.InverseSourceAlpha); P.BlendOperation.SetValue(BlendOperation.Add); P.SourceBlendAlpha.SetValue(BlendOption.One); P.DestinationBlendAlpha.SetValue(BlendOption.InverseSourceAlpha); P.BlendOperationAlpha.SetValue(BlendOperation.Add); }
        protected override IDeviceImage Make(Maker m)
        {
            IDeviceImage made = m.In(0); var f = P.BlendFactor.GetValue();
            for (int i = 1; i < m.Inputs; i++) if (m.Has(i)) made = m.Run(new Shaders.Factors((int)P.SourceBlend.GetValue(), (int)P.DestinationBlend.GetValue(), (int)P.BlendOperation.GetValue(), (int)P.SourceBlendAlpha.GetValue(), (int)P.DestinationBlendAlpha.GetValue(), (int)P.BlendOperationAlpha.GetValue(), F(f[0], f[1], f[2], f[3])), made, m.In(i));
            return made;
        }
    }
    sealed class RandomNoiseEffectGraph : Graph<RandomNoiseEffect.Props>
    {
        protected override void Start() { P.MaxValue.SetValue(new(1, 1, 1, 1)); P.AlphaMode.SetValue(RandomNoiseAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Sand(unchecked((int)P.Seed.GetValue()), F(P.MinValue.GetValue()), F(P.MaxValue.GetValue()), I(P.AlphaMode.GetValue() != RandomNoiseAlphaMode.Straight)));
    }
    sealed class ReplaceChannelEffectGraph : Graph<ReplaceChannelEffect.Props>
    {
        protected override void Start() { P.Channel.SetValue(ChannelSelector.A); P.AlphaMode.SetValue(ReplaceChannelAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != ReplaceChannelAlphaMode.Straight; int c = (int)P.Channel.GetValue();
            var a = m.Free(m.In(0), p); var b = m.Free(m.In(1), p);
            return m.Bound(m.Run(new Shaders.Woven(0, 1, 2, 3), c == 0 ? b : a, c == 1 ? b : a, c == 2 ? b : a, c == 3 ? b : a), p);
        }
    }
    sealed class ScenePositionEffectGraph : Graph<ScenePositionEffect.Props> { protected override void Start() => P.Format.SetValue(ScenePositionFormat.XY00); protected override IDeviceImage Make(Maker m) => m.Run(new Shaders.Place((int)P.Format.GetValue())); }
    sealed class SepiaEffect2Graph : Graph<SepiaEffect2.Props>
    {
        protected override void Start() { P.Intensity.SetValue(0.5f); P.AlphaMode.SetValue(SepiaAlphaMode2.Premultiplied); P.InputGamma.SetValue(SepiaInputGamma2.Srgb); }
        protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Sepia, P.AlphaMode.GetValue() != SepiaAlphaMode2.Straight, F(P.Intensity.GetValue()), gamma: P.InputGamma.GetValue() == SepiaInputGamma2.Linear ? 1 : 0);
    }
    sealed class ShadowEffect2Graph : Graph<ShadowEffect2.Props>
    {
        protected override void Start() { P.BlurStandardDeviation.SetValue(3); P.Color.SetValue(new(0, 0, 0, 1)); P.Optimization.SetValue(ShadowOptimization2.HighQuality); P.AlphaMode.SetValue(ShadowAlphaMode2.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            var c = P.Color.GetValue();
            // (only how much there is at a place counts: that takes the colour, and is blurred)
            var flat = m.Of(DeviceEffectIDs.ColorMatrix, m.Tone(m.In(0), Kind.Scale, false, F(0, 0, 0, 1))).Set(0, new float[] { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, c.R, c.G, c.B, c.A, 0, 0, 0, 0 }).Set(1, 2);
            var soft = m.Soft(m.Bound(flat, true), P.BlurStandardDeviation.GetValue(), BorderMode.Soft, (int)P.Optimization.GetValue());
            return m.Back(soft, P.AlphaMode.GetValue() == ShadowAlphaMode2.Straight);
        }
    }
    sealed class SquareBlurEffectGraph : Graph<SquareBlurEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(9); P.AlphaMode.SetValue(SquareBlurAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == SquareBlurAlphaMode.Straight; return m.Kept(m.Back(m.Square(m.Edge(m.Bound(m.In(0), s), P.BorderMode.GetValue() == BorderMode.Hard ? 0 : 3), P.Radius.GetValue()), s), P.BorderMode.GetValue() == BorderMode.Hard ? 0 : 3); }
    }
    sealed class TableTransferEffect2Graph : Graph<TableTransferEffect2.Props>
    {
        protected override void Start() { var t = new float[] { 0, 1 }; P.RedTable.SetValue(t); P.GreenTable.SetValue(t); P.BlueTable.SetValue(t); P.AlphaTable.SetValue(t); P.AlphaMode.SetValue(TableTransferAlphaMode2.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool s = P.AlphaMode.GetValue() == TableTransferAlphaMode2.Straight;
            static float[] Of(EffectPropertyAccessor<IReadOnlyList<float>> t) { var all = t.GetValue().ToArray(); return all.Length > 1 ? all : new float[] { 0, 1 }; }
            return m.Back(m.Of(DeviceEffectIDs.TableTransfer, m.Bound(m.In(0), s)).Set(0, Of(P.RedTable)).Set(1, P.RedDisable.GetValue()).Set(2, Of(P.GreenTable)).Set(3, P.GreenDisable.GetValue()).Set(4, Of(P.BlueTable)).Set(5, P.BlueDisable.GetValue()).Set(6, Of(P.AlphaTable)).Set(7, P.AlphaDisable.GetValue()).Set(8, P.ClampOutput.GetValue()), s);
        }
    }
}

namespace PaintDotNet.Effects.Gpu
{
    using static PaintDotNet.Direct2D1.Parts;
    using PaintDotNet.Direct2D1;
    using Kind = PaintDotNet.Direct2D1.Shaders.Kind;

    public sealed partial class PdnBokehEffect { public static int MinQuality => 1; public static int MaxQuality => 10; }
    public sealed partial class PdnRotateZoomEffect
    {
        public sealed partial class Props { public Vector3Float Roll { get => new(RollAngle.GetValue(), RollDirection.GetValue(), RollAmount.GetValue()); set { RollAngle.SetValue(value.X); RollDirection.SetValue(value.Y); RollAmount.SetValue(value.Z); } } }
    }

    sealed class PdnAddNoiseEffectGraph : Graph<PdnAddNoiseEffect.Props>
    {
        protected override void Start() { P.Intensity.SetValue(0.64f); P.Saturation.SetValue(1); P.Coverage.SetValue(1); P.SeedInstance.SetValue(Dynamics.New()); P.AlphaMode.SetValue(PdnAddNoiseAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { float i = P.Intensity.GetValue(); return m.Run(new Shaders.Grain(i * i * 0.6127f, P.Saturation.GetValue(), P.Coverage.GetValue(), Dynamics.Seed(P.Seed.GetValue(), P.SeedInstance.GetValue()), I(P.AlphaMode.GetValue() != PdnAddNoiseAlphaMode.Straight)), m.In(0)); }
    }
    sealed class PdnBokehEffectGraph : Graph<PdnBokehEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(25); P.Quality.SetValue(3); P.EdgeMode.SetValue(PdnBokehEdgeMode.Mirror); P.AlphaMode.SetValue(PdnBokehAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == PdnBokehAlphaMode.Straight; return m.Kept(m.Back(m.Disc(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), P.Radius.GetValue(), P.Quality.GetValue()), s), (int)P.EdgeMode.GetValue()); }
    }
    sealed class PdnBrightnessContrastEffectGraph : Graph<PdnBrightnessContrastEffect.Props>
    {
        protected override void Start() { P.AlphaMode.SetValue(PdnBrightnessContrastAlphaMode.Premultiplied); P.InputGamma.SetValue(PdnBrightnessContrastInputGamma.Srgb); }
        protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Contrast, P.AlphaMode.GetValue() != PdnBrightnessContrastAlphaMode.Straight, F(P.Brightness.GetValue(), P.Contrast.GetValue()), gamma: P.InputGamma.GetValue() == PdnBrightnessContrastInputGamma.Linear ? 1 : 0, clamp: true);
    }
    sealed class PdnCloudsEffectGraph : Graph<PdnCloudsEffect.Props>
    {
        protected override void Start() { P.Size.SetValue(new(1000, 1000)); P.Color1.SetValue(new(0, 0, 0, 1)); P.Color2.SetValue(new(1, 1, 1, 1)); P.Scale.SetValue(250); P.Power.SetValue(0.5f); P.SeedInstance.SetValue(Dynamics.New()); P.AlphaMode.SetValue(PdnCloudsAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { var s = P.Size.GetValue(); return m.Run(new Shaders.Clouds(new(s.Width, s.Height), P.Scale.GetValue(), P.Power.GetValue(), Dynamics.Seed(P.Seed.GetValue(), P.SeedInstance.GetValue()), F(P.Color1.GetValue()), F(P.Color2.GetValue()), I(P.AlphaMode.GetValue() != PdnCloudsAlphaMode.Straight))); }
    }
    sealed class PdnDropShadowEffectGraph : Graph<PdnDropShadowEffect.Props>
    {
        protected override void Start() { P.BlurRadius.SetValue(10); P.Distance.SetValue(10); P.Angle.SetValue(-45); P.Color.SetValue(new(0, 0, 0, 0.75f)); P.Optimization.SetValue(PdnDropShadowOptimization.Quality); P.AlphaMode.SetValue(PdnDropShadowAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool s = P.AlphaMode.GetValue() == PdnDropShadowAlphaMode.Straight; var of = m.Bound(m.In(0), s);
            var d = m.New(new ShadowEffect2(m.Room));
            d.Properties.Input.Set(of); d.Properties.BlurStandardDeviation.SetValue(P.BlurRadius.GetValue() / 3); d.Properties.Color.SetValue(P.Color.GetValue()); d.Properties.Optimization.SetValue((ShadowOptimization2)P.Optimization.GetValue());
            float a = Rad(P.Angle.GetValue()), far = P.Distance.GetValue();
            var under = m.Moved(d, MathF.Cos(a) * far, -MathF.Sin(a) * far);
            return m.Back(P.ShadowOnly.GetValue() ? under : m.Lay(under, of), s);
        }
    }
    sealed class PdnEmbossEffectGraph : Graph<PdnEmbossEffect.Props> { protected override void Start() => P.AlphaMode.SetValue(PdnEmbossAlphaMode.Premultiplied); protected override IDeviceImage Make(Maker m) => m.Nine(m.In(0), P.Angle.GetValue(), 0, true, P.AlphaMode.GetValue() != PdnEmbossAlphaMode.Straight); }
    sealed class PdnReliefEffectGraph : Graph<PdnReliefEffect.Props> { protected override void Start() { P.Angle.SetValue(45); P.AlphaMode.SetValue(PdnReliefAlphaMode.Premultiplied); } protected override IDeviceImage Make(Maker m) => m.Nine(m.In(0), P.Angle.GetValue(), 1, false, P.AlphaMode.GetValue() != PdnReliefAlphaMode.Straight); }
    sealed class PdnFragmentEffectGraph : Graph<PdnFragmentEffect.Props>
    {
        protected override void Start() { P.Fragments.SetValue(4); P.Distance.SetValue(8); P.AlphaMode.SetValue(PdnFragmentAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool s = P.AlphaMode.GetValue() == PdnFragmentAlphaMode.Straight; float r = P.Distance.GetValue();
            return m.Back(m.Run(new Shaders.Disc(r, Math.Clamp(P.Fragments.GetValue(), 1, 400), 1, Rad(P.Angle.GetValue() - 90)), (int)MathF.Ceiling(r) + 1, new[] { m.Edge(m.Bound(m.In(0), s), 0) }), s);
        }
    }
    sealed class PdnGlowEffectGraph : Graph<PdnGlowEffect.Props> { protected override void Start() { P.Glow.SetValue(6); P.Brightness.SetValue(0.1f); P.Contrast.SetValue(0.1f); P.AlphaMode.SetValue(PdnGlowAlphaMode.Premultiplied); } protected override IDeviceImage Make(Maker m) => m.Glow(m.In(0), P.Glow.GetValue(), P.Brightness.GetValue(), P.Contrast.GetValue(), P.AlphaMode.GetValue() != PdnGlowAlphaMode.Straight); }
    sealed class PdnHueSaturationLightnessEffectGraph : Graph<PdnHueSaturationLightnessEffect.Props> { protected override void Start() { P.SaturationFactor.SetValue(1); P.AlphaMode.SetValue(PdnHueSaturationLightnessAlphaMode.Premultiplied); } protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Hue, P.AlphaMode.GetValue() != PdnHueSaturationLightnessAlphaMode.Straight, F(P.HueAngleDelta.GetValue(), P.SaturationFactor.GetValue(), P.LightnessDelta.GetValue())); }
    sealed class PdnInkSketchEffectGraph : Graph<PdnInkSketchEffect.Props>
    {
        protected override void Start() { P.InkOutline.SetValue(0.5f); P.Coloring.SetValue(0.5f); P.AlphaMode.SetValue(PdnInkSketchAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != PdnInkSketchAlphaMode.Straight; float c = (0.5f - P.Coloring.GetValue()) * 2;
            var ink = m.Tone(m.Edges(m.In(0), p), Kind.Ink, false, F(P.InkOutline.GetValue()));
            return m.Run(new Shaders.Blend(11, I(p), 1), m.Bound(ink, p), m.Glow(m.In(0), 6, c, c, p));
        }
    }
    sealed class PdnJuliaFractalEffectGraph : Graph<PdnJuliaFractalEffect.Props>
    {
        protected override void Start() { P.Size.SetValue(new(1000, 1000)); P.Factor.SetValue(4); P.Zoom.SetValue(1); P.Quality.SetValue(2); P.AlphaMode.SetValue(PdnJuliaFractalAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { var s = P.Size.GetValue(); return m.Run(new Shaders.Fractal(1, new(s.Width, s.Height), F2(P.Offset.GetValue()), P.Factor.GetValue(), P.Zoom.GetValue(), Rad(P.Angle.GetValue()), Math.Clamp(P.Quality.GetValue(), 1, 8), I(P.AlphaMode.GetValue() != PdnJuliaFractalAlphaMode.Straight))); }
    }
    sealed class PdnMandelbrotFractalEffectGraph : Graph<PdnMandelbrotFractalEffect.Props>
    {
        protected override void Start() { P.Size.SetValue(new(1000, 1000)); P.Offset.SetValue(new(-0.7f, -0.29f)); P.Factor.SetValue(1); P.Zoom.SetValue(10); P.Quality.SetValue(2); P.AlphaMode.SetValue(PdnMandelbrotFractalAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { var s = P.Size.GetValue(); return m.Run(new Shaders.Fractal(0, new(s.Width, s.Height), F2(P.Offset.GetValue()), P.Factor.GetValue(), P.Zoom.GetValue() / 20, Rad(P.Angle.GetValue()), Math.Clamp(P.Quality.GetValue(), 1, 8), I(P.AlphaMode.GetValue() != PdnMandelbrotFractalAlphaMode.Straight))); }
    }
    sealed class PdnLevelsEffectGraph : Graph<PdnLevelsEffect.Props>
    {
        protected override void Start() { P.InputWhitePoint.SetValue(new(1, 1, 1)); P.Gamma.SetValue(new(1, 1, 1)); P.OutputWhitePoint.SetValue(new(1, 1, 1)); P.AlphaMode.SetValue(PdnLevelsAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) => m.Tone(m.In(0), Kind.Levels, P.AlphaMode.GetValue() != PdnLevelsAlphaMode.Straight, F(P.InputBlackPoint.GetValue()), F(P.InputWhitePoint.GetValue()), F(P.Gamma.GetValue()), F(P.OutputBlackPoint.GetValue()), F(P.OutputWhitePoint.GetValue()));
    }
    sealed class PdnMotionBlurEffectGraph : Graph<PdnMotionBlurEffect.Props>
    {
        protected override void Start() { P.Distance.SetValue(10); P.Centered.SetValue(true); P.KernelType.SetValue(PdnMotionBlurKernelType.Gaussian); P.AlphaMode.SetValue(PdnMotionBlurAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool s = P.AlphaMode.GetValue() == PdnMotionBlurAlphaMode.Straight; float a = P.Angle.GetValue(), far = P.Distance.GetValue();
            float x = MathF.Cos(a) * far, y = -MathF.Sin(a) * far;   // (numbers, because a shader's float2 can't be added up outside a shader)
            bool middle = P.Centered.GetValue();
            return m.Kept(m.Back(m.Line(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), middle ? new(-x / 2, -y / 2) : new(0, 0), middle ? new(x / 2, y / 2) : new(x, y), (int)Math.Clamp(far * 1.5f + 1, 1, 750), (int)P.KernelType.GetValue()), s), (int)P.EdgeMode.GetValue());
        }
    }
    sealed class PdnOilPaintingEffectGraph : Graph<PdnOilPaintingEffect.Props>
    {
        protected override void Start() { P.BrushSize.SetValue(10); P.Granularity.SetValue(51); P.EdgeMode.SetValue(PdnOilPaintingEdgeMode.Clamp); P.AlphaMode.SetValue(PdnOilPaintingAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == PdnOilPaintingAlphaMode.Straight; return m.Kept(m.Back(m.Oil(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), P.BrushSize.GetValue(), P.Granularity.GetValue(), P.KernelShape.GetValue() == PdnOilPaintingKernelShape.Square), s), (int)P.EdgeMode.GetValue()); }
    }
    sealed class PdnOutlineEffectGraph : Graph<PdnOutlineEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(3); P.Intensity.SetValue(0.5f); P.PrecisionBits.SetValue(8); P.EdgeMode.SetValue(PdnOutlineEdgeMode.Transparent); P.AlphaMode.SetValue(PdnOutlineAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != PdnOutlineAlphaMode.Straight; float i = P.Intensity.GetValue();
            var of = m.Edge(m.Free(m.In(0), p), (int)P.EdgeMode.GetValue());
            var low = m.Rank(of, P.Radius.GetValue(), (1 - i) / 2, P.PrecisionBits.GetValue()); var high = m.Rank(of, P.Radius.GetValue(), (1 + i) / 2, P.PrecisionBits.GetValue());
            // (white where all around is alike; the alpha is that of the higher one)
            var apart = m.Tone(m.Run(new Shaders.TwoOperator(1), low, high), Kind.Scale, false, F(1, 1, 1, 0), F(1, 1, 1, 0));
            return m.Bound(m.Run(new Shaders.Woven(0, 1, 2, 3), apart, apart, apart, high), p);
        }
    }
    sealed class PdnPencilSketchEffectGraph : Graph<PdnPencilSketchEffect.Props>
    {
        protected override void Start() { P.PencilTipSize.SetValue(2); P.AlphaMode.SetValue(PdnPencilSketchAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != PdnPencilSketchAlphaMode.Straight; float c = P.ColorRange.GetValue(); var grey = F(0.299f, 0.587f, 0.114f);
            var soft = m.Back(m.Soft(m.Bound(m.In(0), !p), P.PencilTipSize.GetValue() / 3), !p);
            var over = m.Tone(m.Tone(m.Tone(soft, Kind.Contrast, p, F(c, -c), clamp: true), Kind.Invert, p), Kind.Grey, p, grey);
            return m.Run(new Shaders.Blend(8, I(p), 1), m.Tone(m.In(0), Kind.Grey, p, grey), over);
        }
    }
    sealed class PdnPixelateEffectGraph : Graph<PdnPixelateEffect.Props>
    {
        protected override void Start() { P.CellSize.SetValue(2); P.ScaleDownInterpolationMode.SetValue(PdnPixelateInterpolationMode.MultisampleLinear); P.AlphaMode.SetValue(PdnPixelateAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool s = P.AlphaMode.GetValue() == PdnPixelateAlphaMode.Straight; float n = MathF.Max(P.CellSize.GetValue(), 1); var at = P.Center.GetValue();
            IDeviceImage Scaled(IDeviceImage of, float by, PdnPixelateInterpolationMode how)
            {
                var e = m.New(new ScaleEffect(m.Room)); var q = e.Properties;
                q.Input.Set(of); q.Scale.SetValue(new(by, by)); q.CenterPoint.SetValue(at); q.BorderMode.SetValue(BorderMode.Hard); q.InterpolationMode.SetValue((ScaleInterpolationMode)how);
                return e;
            }
            return m.Back(Scaled(m.Edge(Scaled(m.Bound(m.In(0), s), 1 / n, P.ScaleDownInterpolationMode.GetValue()), 0), n, P.ScaleUpInterpolationMode.GetValue()), s);
        }
    }
    sealed class PdnReduceNoiseEffectGraph : Graph<PdnReduceNoiseEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(6); P.Strength.SetValue(0.4f); P.EdgeMode.SetValue(PdnReduceNoiseEdgeMode.Mirror); P.AlphaMode.SetValue(PdnReduceNoiseAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == PdnReduceNoiseAlphaMode.Straight; return m.Kept(m.Back(m.Near(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), P.Radius.GetValue(), P.Strength.GetValue(), 1), s), (int)P.EdgeMode.GetValue()); }
    }
    sealed class PdnSketchBlurEffectGraph : Graph<PdnSketchBlurEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(25); P.Percentile.SetValue(0.5f); P.Smoothness.SetValue(3); P.EdgeMode.SetValue(PdnSketchBlurEdgeMode.Mirror); P.AlphaMode.SetValue(PdnSketchBlurAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == PdnSketchBlurAlphaMode.Straight; return m.Kept(m.Back(m.Rank(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), P.Radius.GetValue(), P.Percentile.GetValue(), P.Smoothness.GetValue() + 2), s), (int)P.EdgeMode.GetValue()); }
    }
    sealed class PdnSoftenPortraitEffectGraph : Graph<PdnSoftenPortraitEffect.Props>
    {
        protected override void Start() { P.Softness.SetValue(5); P.Warmth.SetValue(0.1f); P.AlphaMode.SetValue(PdnSoftenPortraitAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m)
        {
            bool p = P.AlphaMode.GetValue() != PdnSoftenPortraitAlphaMode.Straight; float light = P.Lighting.GetValue(), warm = P.Warmth.GetValue();
            var soft = m.Tone(m.Back(m.Soft(m.Bound(m.In(0), !p), P.Softness.GetValue()), !p), Kind.Contrast, p, F(light, -light / 2), clamp: true);
            return m.Run(new Shaders.Blend(9, I(p), 1), m.Tone(m.In(0), Kind.Lumen, p, F(1 + warm, 1, 1 - warm), clamp: true), soft);
        }
    }
    sealed class PdnSurfaceBlurEffectGraph : Graph<PdnSurfaceBlurEffect.Props>
    {
        protected override void Start() { P.Radius.SetValue(6); P.Threshold.SetValue(0.15f); P.EdgeMode.SetValue(PdnSurfaceBlurEdgeMode.Mirror); P.AlphaMode.SetValue(PdnSurfaceBlurAlphaMode.Premultiplied); }
        protected override IDeviceImage Make(Maker m) { bool s = P.AlphaMode.GetValue() == PdnSurfaceBlurAlphaMode.Straight; return m.Kept(m.Back(m.Near(m.Edge(m.Bound(m.In(0), s), (int)P.EdgeMode.GetValue()), P.Radius.GetValue(), P.Threshold.GetValue(), 0), s), (int)P.EdgeMode.GetValue()); }
    }
    sealed class PdnVignetteEffectGraph : Graph<PdnVignetteEffect.Props>
    {
        protected override void Start() { P.Strength.SetValue(1); P.Radius.SetValue(0.5f); P.AlphaMode.SetValue(PdnVignetteAlphaMode.Premultiplied); P.InputGamma.SetValue(PdnVignetteInputGamma.Srgb); }
        protected override IDeviceImage Make(Maker m)
        {
            var box = m.Box(m.In(0)); var o = P.Offset.GetValue(); float r = MathF.Max(MathF.Max(box.Width, box.Height) * 0.5f * P.Radius.GetValue(), 1e-3f);
            return m.Run(new Shaders.Vignette(new(box.X + box.Width * (1 + o.X) * 0.5f, box.Y + box.Height * (1 + o.Y) * 0.5f), r, P.Strength.GetValue(), I(P.AlphaMode.GetValue() != PdnVignetteAlphaMode.Straight), I(P.InputGamma.GetValue() == PdnVignetteInputGamma.Srgb)), m.In(0));
        }
    }
}
