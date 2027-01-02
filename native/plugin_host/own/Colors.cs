// Colour spaces: what the numbers of a picture mean, and from one to another.
// Written after the public standards: ITU-T H.273 (the code points), ICC.1:2022 (profiles), BT.709, BT.2100 (PQ and HLG) and IEC 61966-2-1 (sRGB).
using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Text;
using PaintDotNet.ComponentModel;
using PaintDotNet.Rendering;

namespace PaintDotNet
{
    // (marks what only Paint.NET itself makes)
    public interface IInternalImpl { }
}

namespace PaintDotNet.Imaging
{
    public enum PixelFormatNumericRepresentation { Unspecified, Indexed, UnsignedInteger, SignedInteger, Fixed, Float }
    public enum KnownColorSpace { Srgb, ScRgb, AdobeRgb, DisplayP3, ProPhotoRgb, Rec2020 }

    public enum CicpColorPrimaries : byte { Bt709 = 1, Unspecified = 2, Bt470M = 4, Bt470Bg = 5, Smpte170M = 6, Smpte240M = 7, GenericFilm = 8, Bt2020 = 9, Smpte428 = 10, Smpte431 = 11, Smpte432 = 12, Ebu3213 = 22 }
    public enum CicpTransferCharacteristics : byte
    {
        Bt709 = 1, Unspecified = 2, Gamma22 = 4, Gamma28 = 5, Bt601 = 6, Smpte240M = 7, Linear = 8, Log100 = 9, Log100Sqrt10 = 10, Iec6196624 = 11, Bt1361 = 12, Srgb = 13, Bt2020TenBit = 14, Bt2020TwelveBit = 15,
        SmpteSt2084PQ = 16, SmpteSt428 = 17, AribStdB67Hlg = 18,
    }
    public enum CicpMatrixCoefficients : byte
    {
        Identity = 0, Bt709 = 1, Unspecified = 2, Fcc = 4, Bt470Bg = 5, Smpte170M = 6, Smpte240M = 7, YCgCo = 8, Bt2020Ncl = 9, Bt2020Cl = 10, SmpteSt2085 = 11, ChromaticityDerivedNcl = 12, ChromaticityDerivedCl = 13, ICtCp = 14,
    }
    public enum CicpVideoFullRangeFlag : byte { Narrow = 0, Full = 1 }

    public readonly struct RgbPrimariesXY : IEquatable<RgbPrimariesXY>
    {
        public RgbPrimariesXY(Point2Double red, Point2Double green, Point2Double blue, Point2Double white) { Red = red; Green = green; Blue = blue; White = white; }
        public Point2Double Red { get; init; }
        public Point2Double Green { get; init; }
        public Point2Double Blue { get; init; }
        public Point2Double White { get; init; }
        public bool Equals(RgbPrimariesXY o) => Equals(in o);
        public bool Equals(in RgbPrimariesXY o) => Red.Equals(o.Red) && Green.Equals(o.Green) && Blue.Equals(o.Blue) && White.Equals(o.White);
        public override bool Equals(object o) => o is RgbPrimariesXY p && Equals(in p);
        public override int GetHashCode() => HashCode.Combine(Red, Green, Blue, White);
        public static bool operator ==(in RgbPrimariesXY a, in RgbPrimariesXY b) => a.Equals(in b);
        public static bool operator !=(in RgbPrimariesXY a, in RgbPrimariesXY b) => !a.Equals(in b);
    }

    public readonly struct CicpColorSpace : IEquatable<CicpColorSpace>
    {
        public CicpColorSpace(CicpColorPrimaries colorPrimaries, CicpTransferCharacteristics transferCharacteristics, CicpMatrixCoefficients matrixCoefficients, CicpVideoFullRangeFlag videoFullRangeFlag)
        { ColorPrimaries = colorPrimaries; TransferCharacteristics = transferCharacteristics; MatrixCoefficients = matrixCoefficients; VideoFullRangeFlag = videoFullRangeFlag; }
        public CicpColorPrimaries ColorPrimaries { get; init; }
        public CicpTransferCharacteristics TransferCharacteristics { get; init; }
        public CicpMatrixCoefficients MatrixCoefficients { get; init; }
        public CicpVideoFullRangeFlag VideoFullRangeFlag { get; init; }
        bool Plain => MatrixCoefficients == CicpMatrixCoefficients.Identity && ColorPrimaries.TryGetChromaticities(out _);
        public bool CanCreateColorContext => Plain && VideoFullRangeFlag == CicpVideoFullRangeFlag.Full && Curve.Of(TransferCharacteristics) != null;
        public bool CanColorTransformFrom => Plain && (TransferCharacteristics is CicpTransferCharacteristics.SmpteSt2084PQ or CicpTransferCharacteristics.AribStdB67Hlg || Curve.Of(TransferCharacteristics) != null);
        public bool IsValidForPng => MatrixCoefficients == CicpMatrixCoefficients.Identity && VideoFullRangeFlag == CicpVideoFullRangeFlag.Full;
        public KnownColorSpace RecommendedColorSpace => ColorPrimaries switch
        {
            CicpColorPrimaries.Bt2020 or CicpColorPrimaries.Smpte428 or CicpColorPrimaries.Bt470M or CicpColorPrimaries.GenericFilm => KnownColorSpace.Rec2020,
            CicpColorPrimaries.Smpte431 or CicpColorPrimaries.Smpte432 => KnownColorSpace.DisplayP3, _ => KnownColorSpace.Srgb,
        };
        public bool TryGetKnownColorSpace(out KnownColorSpace knownColorSpace)
        {
            knownColorSpace = default;
            if (!CanCreateColorContext) return false;
            foreach (var one in Enum.GetValues<KnownColorSpace>())
                if (one.TryGetCicpColorSpace(out var its) && its.ColorPrimaries == ColorPrimaries && Curve.Of(its.TransferCharacteristics).Same(Curve.Of(TransferCharacteristics))) { knownColorSpace = one; return true; }
            return false;
        }
        public bool Equals(CicpColorSpace o) => ColorPrimaries == o.ColorPrimaries && TransferCharacteristics == o.TransferCharacteristics && MatrixCoefficients == o.MatrixCoefficients && VideoFullRangeFlag == o.VideoFullRangeFlag;
        public override bool Equals(object o) => o is CicpColorSpace c && Equals(c);
        public override int GetHashCode() => HashCode.Combine(ColorPrimaries, TransferCharacteristics, MatrixCoefficients, VideoFullRangeFlag);
        public override string ToString() => $"{ColorPrimaries}, {TransferCharacteristics}, {MatrixCoefficients}, {VideoFullRangeFlag}";
        public static bool operator ==(CicpColorSpace a, CicpColorSpace b) => a.Equals(b);
        public static bool operator !=(CicpColorSpace a, CicpColorSpace b) => !a.Equals(b);
    }

    public static class CicpColorSpaces
    {
        static CicpColorSpace Of(CicpColorPrimaries p, CicpTransferCharacteristics t) => new(p, t, CicpMatrixCoefficients.Identity, CicpVideoFullRangeFlag.Full);
        public static CicpColorSpace Srgb => Of(CicpColorPrimaries.Bt709, CicpTransferCharacteristics.Srgb);
        public static CicpColorSpace ScRgb => Of(CicpColorPrimaries.Bt709, CicpTransferCharacteristics.Linear);
        public static CicpColorSpace DisplayP3 => Of(CicpColorPrimaries.Smpte432, CicpTransferCharacteristics.Srgb);
        public static CicpColorSpace Rec2020 => Of(CicpColorPrimaries.Bt2020, CicpTransferCharacteristics.Bt2020TenBit);
    }

    public static class CicpColorPrimariesExtensions
    {
        public static CicpMatrixCoefficients GetYCbCrMatrixCoefficients(this CicpColorPrimaries primaries) => primaries switch
        {
            CicpColorPrimaries.Bt470M => CicpMatrixCoefficients.Fcc, CicpColorPrimaries.Bt470Bg => CicpMatrixCoefficients.Bt470Bg, CicpColorPrimaries.Smpte170M => CicpMatrixCoefficients.Smpte170M,
            CicpColorPrimaries.Smpte240M => CicpMatrixCoefficients.Smpte240M, CicpColorPrimaries.Bt2020 => CicpMatrixCoefficients.Bt2020Ncl, _ => CicpMatrixCoefficients.Bt709,
        };
        public static bool TryGetChromaticities(this CicpColorPrimaries primaries, out RgbPrimariesXY result)
        {
            Point2Double d65 = new(0.3127, 0.3290), c = new(0.310, 0.316);
            RgbPrimariesXY? it = primaries switch
            {
                CicpColorPrimaries.Bt709 => new(new(0.640, 0.330), new(0.300, 0.600), new(0.150, 0.060), d65),
                CicpColorPrimaries.Bt470M => new(new(0.67, 0.33), new(0.21, 0.71), new(0.14, 0.08), c),
                CicpColorPrimaries.Bt470Bg => new(new(0.64, 0.33), new(0.29, 0.60), new(0.15, 0.06), d65),
                CicpColorPrimaries.Smpte170M or CicpColorPrimaries.Smpte240M => new(new(0.630, 0.340), new(0.310, 0.595), new(0.155, 0.070), d65),
                CicpColorPrimaries.GenericFilm => new(new(0.681, 0.319), new(0.243, 0.692), new(0.145, 0.049), c),
                CicpColorPrimaries.Bt2020 => new(new(0.708, 0.292), new(0.170, 0.797), new(0.131, 0.046), d65),
                CicpColorPrimaries.Smpte428 => new(new(1, 0), new(0, 1), new(0, 0), new(1 / 3.0, 1 / 3.0)),
                CicpColorPrimaries.Smpte431 => new(new(0.680, 0.320), new(0.265, 0.690), new(0.150, 0.060), new(0.314, 0.351)),
                CicpColorPrimaries.Smpte432 => new(new(0.680, 0.320), new(0.265, 0.690), new(0.150, 0.060), d65),
                CicpColorPrimaries.Ebu3213 => new(new(0.630, 0.340), new(0.295, 0.605), new(0.155, 0.077), d65),
                _ => null,
            };
            result = it ?? default;
            return it != null;
        }
    }

    public static class KnownColorSpaceExtensions
    {
        public static bool TryGetCicpColorSpace(this KnownColorSpace colorSpace, out CicpColorSpace cicpColorSpace)
        {
            CicpColorSpace? it = colorSpace switch { KnownColorSpace.Srgb => CicpColorSpaces.Srgb, KnownColorSpace.ScRgb => CicpColorSpaces.ScRgb, KnownColorSpace.DisplayP3 => CicpColorSpaces.DisplayP3, KnownColorSpace.Rec2020 => CicpColorSpaces.Rec2020, _ => null };
            cicpColorSpace = it ?? default;
            return it != null;
        }
    }

    public static class ColorContextExtensions
    {
        public static bool TryGetCicpColorSpace(this IColorContext colorContext, out CicpColorSpace cicpColorSpace) { var it = Space.Of(colorContext).Code(0.004); cicpColorSpace = it ?? default; return it != null; }
        public static bool TryGetCicpColorSpaceExact(this IColorContext colorContext, out CicpColorSpace cicpColorSpace) { var it = Space.Of(colorContext).Code(0.0005); cicpColorSpace = it ?? default; return it != null; }
        public static KnownColorSpace? TryGetKnownColorSpace(this IColorContext colorContext) => Space.Of(colorContext).Known;
        public static bool TryGetKnownColorSpace(this IColorContext colorContext, out KnownColorSpace result) { var it = Space.Of(colorContext).Known; result = it ?? default; return it != null; }
    }

    // From a picture's number to light, and back.
    abstract class Curve
    {
        public abstract double Light(double v);
        public abstract double Back(double light);
        public bool Same(Curve o, double close = 0.002)
        {
            if (ReferenceEquals(this, o)) return true;
            for (int i = 0; i <= 32; i++) if (Math.Abs(Light(i / 32.0) - o.Light(i / 32.0)) > close) return false;
            return true;
        }

        // y = (a x + b)^g + e from d on, and c x + f below it
        public sealed class Power : Curve
        {
            public readonly double G, A, B, C, D, E, F;
            readonly double _from;
            public Power(double g, double a = 1, double b = 0, double c = 0, double d = 0, double e = 0, double f = 0) { G = g; A = a; B = b; C = c; D = d; E = e; F = f; _from = d <= 0 ? 0 : c * d + f; }
            // (beyond black the same the other way round, as in scRGB)
            public override double Light(double v) => v < 0 ? -Light(-v) : v >= D ? (G == 1 ? A * v + B : Math.Pow(A * v + B, G)) + E : C * v + F;
            public override double Back(double l) => l < 0 ? -Back(-l) : l < _from ? (C == 0 ? 0 : (l - F) / C) : ((G == 1 ? l - E : Math.Pow(Math.Max(0, l - E), 1 / G)) - B) / A;
            public bool Straight => G == 1 && A == 1 && B == 0 && D <= 0 && E == 0;
        }
        public sealed class Steps : Curve
        {
            readonly double[] _all;
            public Steps(double[] all) => _all = all;
            public override double Light(double v)
            {
                double at = Math.Clamp(v, 0, 1) * (_all.Length - 1);
                int i = Math.Min((int)at, _all.Length - 2);
                return _all[i] + (_all[i + 1] - _all[i]) * (at - i);
            }
            public override double Back(double l)
            {
                int low = 0, high = _all.Length - 1;
                if (l <= _all[low]) return 0;
                if (l >= _all[high]) return 1;
                while (high - low > 1) { int mid = (low + high) / 2; if (_all[mid] <= l) low = mid; else high = mid; }
                double wide = _all[high] - _all[low];
                return (low + (wide <= 0 ? 0 : (l - _all[low]) / wide)) / (_all.Length - 1);
            }
        }
        // (1 is 80 nits, as in scRGB)
        public sealed class Pq : Curve
        {
            const double M1 = 2610 / 16384.0, M2 = 2523 / 4096.0 * 128, C1 = 3424 / 4096.0, C2 = 2413 / 4096.0 * 32, C3 = 2392 / 4096.0 * 32;
            public override double Light(double v) { double p = Math.Pow(Math.Clamp(v, 0, 1), 1 / M2); return Math.Pow(Math.Max(0, p - C1) / (C2 - C3 * p), 1 / M1) * 125; }
            public override double Back(double l) { double p = Math.Pow(Math.Clamp(l / 125, 0, 1), M1); return Math.Pow((C1 + C2 * p) / (1 + C3 * p), M2); }
        }
        public sealed class Hlg : Curve
        {
            const double A = 0.17883277, B = 1 - 4 * A, C = 0.55991073;
            public override double Light(double v) => v <= 0.5 ? Math.Max(0, v) * Math.Max(0, v) / 3 : (Math.Exp((v - C) / A) + B) / 12;
            public override double Back(double l) => l <= 1 / 12.0 ? Math.Sqrt(3 * Math.Max(0, l)) : A * Math.Log(12 * l - B) + C;
        }

        public static readonly Power Linear = new(1), Srgb = new(2.4, 1 / 1.055, 0.055 / 1.055, 1 / 12.92, 0.04045), Bt709 = new(1 / 0.45, 1 / 1.099, 0.099 / 1.099, 1 / 4.5, 0.081);
        static readonly Power _22 = new(2.2), _28 = new(2.8), _240 = new(1 / 0.45, 1 / 1.1115, 0.1115 / 1.1115, 0.25, 0.0913), _428 = new(2.6, Math.Pow(52.37 / 48, 1 / 2.6));
        // (null: no profile can say it)
        public static Curve Of(CicpTransferCharacteristics t) => t switch
        {
            CicpTransferCharacteristics.Bt709 or CicpTransferCharacteristics.Bt601 or CicpTransferCharacteristics.Bt2020TenBit or CicpTransferCharacteristics.Bt2020TwelveBit or CicpTransferCharacteristics.Iec6196624 or CicpTransferCharacteristics.Bt1361 => Bt709,
            CicpTransferCharacteristics.Gamma22 => _22, CicpTransferCharacteristics.Gamma28 => _28, CicpTransferCharacteristics.Smpte240M => _240, CicpTransferCharacteristics.Linear => Linear,
            CicpTransferCharacteristics.Srgb => Srgb, CicpTransferCharacteristics.SmpteSt428 => _428, _ => null,
        };
    }

    // A colour space that the host can count with. (The Skin Maker's own pictures are all sRGB.)
    sealed class Space : IColorContext, IInternalImpl
    {
        readonly double[] _toXyz;      // (nine numbers by rows, to XYZ under D50)
        readonly Curve[] _curves;
        byte[] _profile;
        CicpColorSpace? _code;
        bool _hlg, _narrow, _grey;
        readonly ColorContextType _type;

        Space(double[] toXyz, Curve[] curves, CicpColorSpace? code = null, byte[] profile = null, ColorContextType type = ColorContextType.Profile) { _toXyz = toXyz; _curves = curves; _code = code; _profile = profile; _type = type; }

        // (first, because the spaces below are made with them)
        static readonly double[] _d50 = { 0.9642, 1.0, 0.8249 };
        static readonly double[] _bradford = { 0.8951, 0.2664, -0.1614, -0.7502, 1.7135, 0.0367, 0.0389, -0.0685, 1.0296 };
        static readonly Dictionary<KnownColorSpace, Space> _known = new();
        public static Space Of(KnownColorSpace which)
        {
            lock (_known)
            {
                if (_known.TryGetValue(which, out var it)) return it;
                Point2Double d65 = new(0.3127, 0.3290);
                return _known[which] = which switch
                {
                    KnownColorSpace.AdobeRgb => Of(new(new(0.64, 0.33), new(0.21, 0.71), new(0.15, 0.06), d65), new Curve.Power(563 / 256.0)),
                    KnownColorSpace.ProPhotoRgb => Of(new(new(0.7347, 0.2653), new(0.1596, 0.8404), new(0.0366, 0.0001), new(0.3457, 0.3585)), new Curve.Power(1.8)),
                    _ => which.TryGetCicpColorSpace(out var code) ? Of(code) : throw new ArgumentOutOfRangeException(nameof(which)),
                };
            }
        }
        public static readonly Space Plain = new(Of(KnownColorSpace.Srgb)._toXyz, Of(KnownColorSpace.Srgb)._curves, CicpColorSpaces.Srgb, null, ColorContextType.ExifColorSpace);
        static readonly Space PlainAdobe = new(Of(KnownColorSpace.AdobeRgb)._toXyz, Of(KnownColorSpace.AdobeRgb)._curves, null, null, ColorContextType.ExifColorSpace);
        public static Space Of(ExifColorSpace which) => which == ExifColorSpace.AdobeRgb ? PlainAdobe : Plain;
        static Space Of(RgbPrimariesXY of, Curve curve, CicpColorSpace? code = null) => new(Matrix(of), new[] { curve, curve, curve }, code);
        public static Space Of(CicpColorSpace code)
        {
            if (code.MatrixCoefficients != CicpMatrixCoefficients.Identity) throw new NotSupportedException("Colors as " + code.MatrixCoefficients + " have to be RGB first");
            if (!code.ColorPrimaries.TryGetChromaticities(out var its)) throw new NotSupportedException("The basic colors " + code.ColorPrimaries);
            bool hlg = code.TransferCharacteristics == CicpTransferCharacteristics.AribStdB67Hlg;
            var curve = code.TransferCharacteristics == CicpTransferCharacteristics.SmpteSt2084PQ ? new Curve.Pq() : hlg ? new Curve.Hlg() : Curve.Of(code.TransferCharacteristics) ?? throw new NotSupportedException("The curve " + code.TransferCharacteristics);
            var made = Of(its, curve, code);
            made._hlg = hlg;
            made._narrow = code.VideoFullRangeFlag == CicpVideoFullRangeFlag.Narrow;
            return made;
        }
        public static Space Of(Dxgi.DxgiColorSpace of)
        {
            bool full = of.ToString().StartsWith("RgbFull"), wide = of.ToString().EndsWith("P2020");
            if (!of.ToString().StartsWith("Rgb")) throw new NotSupportedException("Colors as " + of + " have to be RGB first");
            var curve = of.ToString() is var name && name.Contains("Gamma2084") ? CicpTransferCharacteristics.SmpteSt2084PQ : name.Contains("Gamma10") ? CicpTransferCharacteristics.Linear : name.Contains("Gamma24") ? CicpTransferCharacteristics.Bt709 : wide ? CicpTransferCharacteristics.Bt2020TenBit : CicpTransferCharacteristics.Srgb;
            return Of(new CicpColorSpace(wide ? CicpColorPrimaries.Bt2020 : CicpColorPrimaries.Bt709, curve, CicpMatrixCoefficients.Identity, full ? CicpVideoFullRangeFlag.Full : CicpVideoFullRangeFlag.Narrow));
        }
        public static Space Of(Direct2D1.SimpleColorProfile of)
        {
            static Point2Double At(Point2Float p) => new(p.X, p.Y);
            double x = of.WhitePointXZ.X, z = of.WhitePointXZ.Y, all = x + 1 + z;
            return Of(new RgbPrimariesXY(At(of.RedPrimary), At(of.GreenPrimary), At(of.BluePrimary), new(x / all, 1 / all)), of.Gamma switch { Direct2D1.SimpleColorProfileGamma.G10 => Curve.Linear, Direct2D1.SimpleColorProfileGamma.G2084 => new Curve.Pq(), _ => Curve.Srgb });
        }
        public static Space Of(IColorContext of) => of as Space ?? Of(of == null ? default : of.GetProfileBytes().Span);

        // The same colours as plain light.
        public Space Lit() => _curves.All(c => c is Curve.Power { Straight: true }) ? this : new(_toXyz, new Curve[] { Curve.Linear, Curve.Linear, Curve.Linear }) { _grey = _grey };

        public KnownColorSpace? Known { get { foreach (var one in Enum.GetValues<KnownColorSpace>()) if (Like(Of(one), 0.004)) return one; return null; } }
        public CicpColorSpace? Code(double close)
        {
            if (_code != null) return _code;
            if (_grey) return null;
            foreach (var p in Enum.GetValues<CicpColorPrimaries>())
            {
                if (!p.TryGetChromaticities(out var its)) continue;
                var at = Matrix(its);
                if (at.Zip(_toXyz, (a, b) => Math.Abs(a - b)).Max() > close) continue;
                foreach (var t in new[] { CicpTransferCharacteristics.Srgb, CicpTransferCharacteristics.Linear, CicpTransferCharacteristics.Bt709, CicpTransferCharacteristics.Gamma22, CicpTransferCharacteristics.Gamma28, CicpTransferCharacteristics.Smpte240M, CicpTransferCharacteristics.SmpteSt428 })
                    if (_curves.All(c => c.Same(Curve.Of(t), close))) return new(p, t, CicpMatrixCoefficients.Identity, CicpVideoFullRangeFlag.Full);
            }
            return null;
        }
        public bool Like(Space o, double close = 0.0005) => ReferenceEquals(this, o) || _hlg == o._hlg && _narrow == o._narrow && _grey == o._grey && _toXyz.Zip(o._toXyz, (a, b) => Math.Abs(a - b)).Max() <= close && _curves.Zip(o._curves, (a, b) => a.Same(b, close)).All(s => s);

        public ColorContextType Type => _type;
        public ExifColorSpace ExifColorSpace => Known switch { KnownColorSpace.Srgb => ExifColorSpace.Srgb, KnownColorSpace.AdobeRgb => ExifColorSpace.AdobeRgb, _ => ExifColorSpace.Uncalibrated };
        public ReadOnlyMemory<byte> GetProfileBytes() => _profile ??= Write();
        public bool Equals(IColorContext o) => o != null && (ReferenceEquals(this, o) || Like(Of(o)));
        public override bool Equals(object o) => o is IColorContext c && Equals(c);
        public override int GetHashCode() => Math.Round(_toXyz[0], 2).GetHashCode();
        public bool IsDisposed => false;
        public void Dispose() { }

        // ------------------------------------------------------------------------------- from one to the other
        public Curve[] Curves => _curves;
        // (what red, green and blue as light become in another space, by rows)
        public double[] To(Space other) => Times(Turned(other._toXyz), _toXyz);
        public sealed class Way
        {
            readonly Space _from, _to;
            readonly double[] _by;
            public bool Same { get; }
            public Way(Space from, Space to) { _from = from; _to = to; Same = from.Like(to); _by = Times(Turned(to._toXyz), from._toXyz); }
            public Turn Of(Turn t)
            {
                double r = t.R, g = t.G, b = t.B;
                if (_from._narrow) { r = (r * 255 - 16) / 219; g = (g * 255 - 16) / 219; b = (b * 255 - 16) / 219; }
                r = _from._curves[0].Light(r); g = _from._curves[1].Light(g); b = _from._curves[2].Light(b);
                if (_from._hlg)
                {
                    // (as a screen of 1000 nits shows it)
                    double y = 0.2627 * r + 0.6780 * g + 0.0593 * b, by = y <= 0 ? 0 : Math.Pow(y, 0.2) * 12.5;
                    r *= by; g *= by; b *= by;
                }
                double x_ = _by[0] * r + _by[1] * g + _by[2] * b, y_ = _by[3] * r + _by[4] * g + _by[5] * b, z_ = _by[6] * r + _by[7] * g + _by[8] * b;
                return new((float)_to._curves[0].Back(x_), (float)_to._curves[1].Back(y_), (float)_to._curves[2].Back(z_), t.A);
            }
        }

        static double[] Times(double[] a, double[] b) { var to = new double[9]; for (int y = 0; y < 3; y++) for (int x = 0; x < 3; x++) to[3 * y + x] = a[3 * y] * b[x] + a[3 * y + 1] * b[3 + x] + a[3 * y + 2] * b[6 + x]; return to; }
        static double[] Times3(double[] a, double[] v) => new[] { a[0] * v[0] + a[1] * v[1] + a[2] * v[2], a[3] * v[0] + a[4] * v[1] + a[5] * v[2], a[6] * v[0] + a[7] * v[1] + a[8] * v[2] };
        static double[] Turned(double[] m)
        {
            double a = m[4] * m[8] - m[5] * m[7], b = m[5] * m[6] - m[3] * m[8], c = m[3] * m[7] - m[4] * m[6], all = m[0] * a + m[1] * b + m[2] * c;
            if (Math.Abs(all) < 1e-12) return new double[] { 1, 0, 0, 0, 1, 0, 0, 0, 1 };
            return new[] { a / all, (m[2] * m[7] - m[1] * m[8]) / all, (m[1] * m[5] - m[2] * m[4]) / all, b / all, (m[0] * m[8] - m[2] * m[6]) / all, (m[2] * m[3] - m[0] * m[5]) / all, c / all, (m[1] * m[6] - m[0] * m[7]) / all, (m[0] * m[4] - m[1] * m[3]) / all };
        }
        static double[] Adapt(double[] white)
        {
            var from = Times3(_bradford, white);
            var to = Times3(_bradford, _d50);
            return Times(Turned(_bradford), Times(new[] { to[0] / from[0], 0, 0, 0, to[1] / from[1], 0, 0, 0, to[2] / from[2] }, _bradford));
        }
        static double[] Xyz(Point2Double p) => new[] { p.X / p.Y, 1, (1 - p.X - p.Y) / p.Y };
        static double[] Matrix(RgbPrimariesXY of)
        {
            var all = new[] { of.Red.X, of.Green.X, of.Blue.X, of.Red.Y, of.Green.Y, of.Blue.Y, 1 - of.Red.X - of.Red.Y, 1 - of.Green.X - of.Green.Y, 1 - of.Blue.X - of.Blue.Y };
            var white = Xyz(of.White);
            var by = Times3(Turned(all), white);
            return Times(Adapt(white), Times(all, new[] { by[0], 0, 0, 0, by[1], 0, 0, 0, by[2] }));
        }

        // ------------------------------------------------------------------------------- ICC profiles
        public static Space Of(ReadOnlySpan<byte> profile)
        {
            try { return Read(profile) ?? Plain; } catch (Exception e) when (e is ArgumentException or IndexOutOfRangeException or OverflowException) { return Plain; }
        }
        static Space Read(ReadOnlySpan<byte> all)
        {
            if (all.Length < 132 || !all.Slice(36, 4).SequenceEqual("acsp"u8)) return null;
            bool grey = all.Slice(16, 4).SequenceEqual("GRAY"u8);
            if (!grey && !all.Slice(16, 4).SequenceEqual("RGB "u8)) return null;
            var parts = new Dictionary<string, (int, int)>();
            int count = BinaryPrimitives.ReadInt32BigEndian(all[128..]);
            for (int i = 0; i < count && 144 + 12 * i <= all.Length; i++) { var at = all.Slice(132 + 12 * i, 12); parts[Encoding.ASCII.GetString(at[..4])] = (BinaryPrimitives.ReadInt32BigEndian(at[4..]), BinaryPrimitives.ReadInt32BigEndian(at[8..])); }
            var bytes = all.ToArray();
            ReadOnlySpan<byte> Part(string name) => parts.TryGetValue(name, out var at) ? bytes.AsSpan(at.Item1, at.Item2) : default;
            static double Number(ReadOnlySpan<byte> at) => BinaryPrimitives.ReadInt32BigEndian(at) / 65536.0;
            static Curve Line(ReadOnlySpan<byte> at)
            {
                if (at.Length < 12) return null;
                if (at[..4].SequenceEqual("curv"u8))
                {
                    int n = BinaryPrimitives.ReadInt32BigEndian(at[8..]);
                    if (n == 0) return Curve.Linear;
                    if (n == 1) return new Curve.Power(BinaryPrimitives.ReadUInt16BigEndian(at[12..]) / 256.0);
                    var steps = new double[n];
                    for (int i = 0; i < n; i++) steps[i] = BinaryPrimitives.ReadUInt16BigEndian(at[(12 + 2 * i)..]) / 65535.0;
                    return new Curve.Steps(steps);
                }
                if (!at[..4].SequenceEqual("para"u8)) return null;
                int kind = BinaryPrimitives.ReadUInt16BigEndian(at[8..]);
                var v = new double[7];
                for (int i = 0; i < kind switch { 0 => 1, 1 => 3, 2 => 4, 3 => 5, _ => 7 }; i++) v[i] = Number(at[(12 + 4 * i)..]);
                return kind switch
                {
                    0 => new Curve.Power(v[0]), 1 => new Curve.Power(v[0], v[1], v[2], 0, -v[2] / v[1]), 2 => new Curve.Power(v[0], v[1], v[2], 0, -v[2] / v[1], v[3], v[3]),
                    3 => new Curve.Power(v[0], v[1], v[2], v[3], v[4]), _ => new Curve.Power(v[0], v[1], v[2], v[3], v[4], v[5], v[6]),
                };
            }
            if (grey)
            {
                var one = Line(Part("kTRC"));
                return one == null ? null : new(Of(KnownColorSpace.Srgb)._toXyz, new[] { one, one, one }, null, bytes) { _grey = true };
            }
            Curve r = Line(Part("rTRC")), g = Line(Part("gTRC")), b = Line(Part("bTRC"));
            if (r == null || g == null || b == null) return null;
            var m = new double[9];
            for (int x = 0; x < 3; x++) { var at = Part(x == 0 ? "rXYZ" : x == 1 ? "gXYZ" : "bXYZ"); if (at.Length < 20) return null; for (int y = 0; y < 3; y++) m[3 * y + x] = Number(at[(8 + 4 * y)..]); }
            CicpColorSpace? code = null;
            if (Part("cicp") is { Length: >= 12 } said) code = new((CicpColorPrimaries)said[8], (CicpTransferCharacteristics)said[9], (CicpMatrixCoefficients)said[10], (CicpVideoFullRangeFlag)said[11]);
            return new(m, new[] { r, g, b }, code, bytes);
        }

        byte[] Write()
        {
            static byte[] Big(params int[] all) { var to = new byte[4 * all.Length]; for (int i = 0; i < all.Length; i++) BinaryPrimitives.WriteInt32BigEndian(to.AsSpan(4 * i), all[i]); return to; }
            static byte[] Numbers(string kind, params double[] all) => Encoding.ASCII.GetBytes(kind).Concat(new byte[4]).Concat(Big(all.Select(v => (int)Math.Round(v * 65536)).ToArray())).ToArray();
            static byte[] Words(string text) => Encoding.ASCII.GetBytes("mluc").Concat(new byte[4]).Concat(Big(1, 12)).Concat(Encoding.ASCII.GetBytes("enUS")).Concat(Big(2 * text.Length, 28)).Concat(Encoding.BigEndianUnicode.GetBytes(text)).ToArray();
            static byte[] Line(Curve c)
            {
                if (c is Curve.Power p)
                {
                    bool plain = p.A == 1 && p.B == 0 && p.D <= 0 && p.E == 0;
                    var v = plain ? new[] { p.G } : p.E == 0 && p.F == 0 ? new[] { p.G, p.A, p.B, p.C, p.D } : new[] { p.G, p.A, p.B, p.C, p.D, p.E, p.F };
                    return Encoding.ASCII.GetBytes("para").Concat(new byte[] { 0, 0, 0, 0, 0, (byte)(v.Length == 1 ? 0 : v.Length == 5 ? 3 : 4), 0, 0 }).Concat(Big(v.Select(n => (int)Math.Round(n * 65536)).ToArray())).ToArray();
                }
                var to = Encoding.ASCII.GetBytes("curv").Concat(new byte[4]).Concat(Big(1024)).ToList();
                double top = Math.Max(1e-9, c.Light(1));
                for (int i = 0; i < 1024; i++) { int at = (int)Math.Round(Math.Clamp(c.Light(i / 1023.0) / top, 0, 1) * 65535); to.Add((byte)(at >> 8)); to.Add((byte)at); }
                return to.ToArray();
            }
            var parts = new List<(string, byte[])>
            {
                ("desc", Words(Known is { } k ? k switch { KnownColorSpace.Srgb => "sRGB", KnownColorSpace.ScRgb => "sRGB, linear", KnownColorSpace.AdobeRgb => "Compatible with Adobe RGB (1998)", KnownColorSpace.DisplayP3 => "Display P3", KnownColorSpace.ProPhotoRgb => "ROMM RGB", _ => "Rec. 2020" } : "RGB")),
                ("cprt", Words("No copyright, use freely")), ("wtpt", Numbers("XYZ ", _d50)),
                ("rXYZ", Numbers("XYZ ", _toXyz[0], _toXyz[3], _toXyz[6])), ("gXYZ", Numbers("XYZ ", _toXyz[1], _toXyz[4], _toXyz[7])), ("bXYZ", Numbers("XYZ ", _toXyz[2], _toXyz[5], _toXyz[8])),
                ("rTRC", Line(_curves[0])), ("gTRC", Line(_curves[1])), ("bTRC", Line(_curves[2])),
            };
            if (_curves[0] == _curves[1] && _curves[1] == _curves[2]) parts.RemoveRange(7, 2);
            var table = new List<byte>(); var data = new List<byte>();
            bool one = parts.Count == 7;
            int start = 132 + 12 * (one ? 9 : parts.Count), line = 0;
            table.AddRange(Big(one ? 9 : parts.Count));
            void Put(string name, int at, int length) { table.AddRange(Encoding.ASCII.GetBytes(name)); table.AddRange(Big(at, length)); }
            foreach (var (name, what) in parts)
            {
                if (name == "rTRC") line = start + data.Count;
                Put(name, start + data.Count, what.Length);
                data.AddRange(what);
                while (data.Count % 4 != 0) data.Add(0);
                if (name == "rTRC" && one) { Put("gTRC", line, what.Length); Put("bTRC", line, what.Length); }
            }
            var head = new byte[128];
            BinaryPrimitives.WriteInt32BigEndian(head, start + data.Count);
            head[8] = 4; head[9] = 0x30;
            "mntrRGB XYZ "u8.CopyTo(head.AsSpan(12));
            foreach (var (at, v) in new[] { (24, 2027), (26, 1), (28, 1) }) BinaryPrimitives.WriteInt16BigEndian(head.AsSpan(at), (short)v);
            "acsp"u8.CopyTo(head.AsSpan(36));
            Numbers("XYZ ", _d50).AsSpan(8).CopyTo(head.AsSpan(68));
            return head.Concat(table).Concat(data).ToArray();
        }
    }

    static class Srgb { public static readonly Space It = Space.Plain; }

    // Bright pictures (HDR) on a screen that isn't: what is brighter than white rolls off towards it, and the hue stays.
    static class Bright
    {
        public static unsafe Picture<ColorRgba128Float> Down(Picture<ColorRgba128Float> light, float oneIsNits, float? mostNits)
        {
            const float white = 203, knee = 0.75f;      // (white paper in a bright picture, BT.2408)
            int w = light.Size.Width, h = light.Size.Height;
            float most = (mostNits ?? 0) / white;
            if (most <= 0)
            {
                var rows = new float[h];
                System.Threading.Tasks.Parallel.For(0, h, y => { var p = light.All.GetRowPtr(y); float top = 0; for (int x = 0; x < w; x++) top = MathF.Max(top, MathF.Max(p[x].R, MathF.Max(p[x].G, p[x].B))); rows[y] = top; });
                most = rows.Max() * oneIsNits / white;
            }
            var made = new Picture<ColorRgba128Float>(w, h) { Resolution = light.Resolution };
            float by = oneIsNits / white, steep = MathF.Max(1, (most - knee) / (1 - knee));
            System.Threading.Tasks.Parallel.For(0, h, y =>
            {
                ColorRgba128Float* p = light.All.GetRowPtr(y), to = made.All.GetRowPtr(y);
                for (int x = 0; x < w; x++)
                {
                    float r = p[x].R * by, g = p[x].G * by, b = p[x].B * by, top = MathF.Max(r, MathF.Max(g, b));
                    if (most > 1 && top > knee)
                    {
                        float t = MathF.Min(1, (top - knee) / (most - knee)), now = knee + (1 - knee) * t * steep / (1 + (steep - 1) * t);
                        r *= now / top; g *= now / top; b *= now / top;
                    }
                    to[x] = new(r, g, b, p[x].A);
                }
            });
            return made;
        }
    }
}
