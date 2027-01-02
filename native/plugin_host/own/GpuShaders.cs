// The small programs that run on the graphics card, one pixel at a time. ComputeSharp turns them into HLSL and compiles them while this
// library is built. Colours come and go "premultiplied" (red, green and blue already multiplied by alpha) unless a comment says otherwise.
// What many of them work out is what the same effects in Paint.NET 3.36 (MIT licence) did on the processor.
using ComputeSharp;
using ComputeSharp.D2D1;

// (the compiler's hints about speed are no errors)
[assembly: D2DCompileOptions(D2D1CompileOptions.OptimizationLevel3 | D2D1CompileOptions.PackMatrixRowMajor)]

namespace PaintDotNet.Direct2D1
{
    static class Ink
    {
        public const float Pi = 3.14159265f;
        public static float3 Light(float3 c) { float3 a = Hlsl.Abs(c); return Hlsl.Sign(c) * Hlsl.Lerp(Hlsl.Pow((a + 0.055f) / 1.055f, 2.4f), a / 12.92f, Hlsl.Step(a, new float3(0.04045f, 0.04045f, 0.04045f))); }
        public static float3 Screen(float3 c) { float3 a = Hlsl.Abs(c); return Hlsl.Sign(c) * Hlsl.Lerp(1.055f * Hlsl.Pow(a, 1 / 2.4f) - 0.055f, a * 12.92f, Hlsl.Step(a, new float3(0.0031308f, 0.0031308f, 0.0031308f))); }
        public static float4 Straight(float4 c) { return c.W == 0 ? new float4(0, 0, 0, 0) : new float4(c.XYZ / c.W, c.W); }
        public static float4 Times(float4 c) { return new float4(c.XYZ * c.W, c.W); }
        public static float Grey(float3 c) { return Hlsl.Dot(c, new float3(0.299f, 0.587f, 0.114f)); }
        public static uint Mix(uint x) { uint s = x * 747796405u + 2891336453u; uint w = ((s >> (int)((s >> 28) + 4u)) ^ s) * 277803737u; return (w >> 22) ^ w; }
        public static uint At(float2 p, uint seed) { int2 i = (int2)Hlsl.Floor(p); return Mix((uint)i.X + Mix((uint)i.Y + Mix(seed))); }
        public static float Part(uint h) { return (h >> 8) / 16777216f; }

        // Where a place beyond the edge of a picture lies: 0 its last pixels, 1 from the other side, 2 as in a mirror, 3 nowhere.
        public static float2 Fold(float2 at, float4 box, int edge)
        {
            float2 size = box.ZW - box.XY;
            float2 q = at - box.XY;
            if (edge == 0) return Hlsl.Clamp(at, box.XY + 0.5f, box.ZW - 0.5f);
            if (edge == 1) return q - size * Hlsl.Floor(q / size) + box.XY;
            if (edge == 2) { float2 m = q - 2 * size * Hlsl.Floor(q / (2 * size)); return Hlsl.Min(m, 2 * size - m) + box.XY; }
            return at;
        }
        public static float Inside(float2 at, float4 box, int edge) { return edge != 3 || (at.X >= box.X && at.Y >= box.Y && at.X < box.Z && at.Y < box.W) ? 1f : 0f; }

        public static float3 Hsv(float3 c)
        {
            float most = Hlsl.Max(c.X, Hlsl.Max(c.Y, c.Z)), least = Hlsl.Min(c.X, Hlsl.Min(c.Y, c.Z)), d = most - least, h = 0;
            if (d > 0) { if (c.X == most) h = (c.Y - c.Z) / d; else if (c.Y == most) h = 2 + (c.Z - c.X) / d; else h = 4 + (c.X - c.Y) / d; }
            return new float3(h / 6 - Hlsl.Floor(h / 6), most <= 0 ? 0 : d / most, most);
        }
        public static float3 Rgb(float3 c) { float3 k = Hlsl.Abs(Hlsl.Frac(c.X + new float3(1, 2 / 3f, 1 / 3f)) * 6 - 3); return c.Z * Hlsl.Lerp(new float3(1, 1, 1), Hlsl.Saturate(k - 1), c.Y); }

        static float Slope(uint h, float2 p) { float a = Part(h) * 2 * Pi; return Hlsl.Cos(a) * p.X + Hlsl.Sin(a) * p.Y; }
        // Soft hills and valleys between about -1 and 1 (Ken Perlin's noise).
        public static float Hills(float2 p, uint seed)
        {
            float2 i = Hlsl.Floor(p), f = p - i, s = f * f * f * (f * (f * 6 - 15) + 10);
            float a = Slope(At(i, seed), f), b = Slope(At(i + new float2(1, 0), seed), f - new float2(1, 0));
            float c = Slope(At(i + new float2(0, 1), seed), f - new float2(0, 1)), d = Slope(At(i + new float2(1, 1), seed), f - new float2(1, 1));
            return Hlsl.Lerp(Hlsl.Lerp(a, b, s.X), Hlsl.Lerp(c, d, s.X), s.Y) * 1.414f;
        }
        public static float2 Turned(float2 p, float angle) { float s = Hlsl.Sin(angle), c = Hlsl.Cos(angle); return new float2(p.X * c - p.Y * s, p.X * s + p.Y * c); }
        // The places of a round brush: the n-th of them lies on a spiral that fills the circle evenly, or (for a small one) on the pixels.
        public static float2 Round(int i, int count, float radius, int side) { if (side > 0) return new float2(i % side - side / 2, i / side - side / 2); float r = radius * Hlsl.Sqrt((i + 0.5f) / count), a = i * 2.39996323f; return Hlsl.Round(new float2(r * Hlsl.Cos(a), r * Hlsl.Sin(a))); }
        public static float Counts(float2 o, float radius, int square) { return square == 1 || Hlsl.Dot(o, o) <= (radius + 0.3f) * (radius + 0.3f) ? 1f : 0f; }
    }

    static partial class Shaders
    {
        // From one kind of numbers to another: gamma 1 makes light of what is in a picture, 2 the other way round.
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Turn(int isPremultiplied, int gamma, int premultiplyOutput, int clamp) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 c = D2D.GetInput(0);
                if (isPremultiplied == 1) c = Ink.Straight(c);
                if (clamp == 1) c = Hlsl.Saturate(c);
                if (gamma == 1) c.XYZ = Ink.Light(c.XYZ); else if (gamma == 2) c.XYZ = Ink.Screen(c.XYZ);
                if (clamp == 1) c = Hlsl.Saturate(c);
                if (premultiplyOutput == 1) c = Ink.Times(c);
                return c;
            }
        }

        // What changes each pixel by itself, on straight colours. gamma 1: light comes in, 2: what is in a picture comes in and light is wanted.
        internal enum Kind { Same, Invert, Grey, Sepia, Curve, Steps, Contrast, Hue, Levels, InvertAlpha, Exponent, Opaque, Scale, Ink, Lumen }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Tone(int kind, int premultiplied, int gamma, int clamp, float4 a, float4 b, float4 c, float4 d, float4 e) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 v = D2D.GetInput(0);
                if (premultiplied == 1) v = Ink.Straight(v);
                if (gamma == 1) v.XYZ = Ink.Screen(v.XYZ); else if (gamma == 2) v.XYZ = Ink.Light(v.XYZ);
                float i = Ink.Grey(v.XYZ);
                if (kind == 1) v.XYZ = 1 - v.XYZ;
                else if (kind == 2) { float g = Hlsl.Dot(v.XYZ, a.XYZ); v.XYZ = new float3(g, g, g); }
                else if (kind == 3) v.XYZ = Hlsl.Lerp(v.XYZ, new float3(Hlsl.Dot(v.XYZ, new float3(0.393f, 0.769f, 0.189f)), Hlsl.Dot(v.XYZ, new float3(0.349f, 0.686f, 0.168f)), Hlsl.Dot(v.XYZ, new float3(0.272f, 0.534f, 0.131f))), a.X);
                else if (kind == 4) v = Hlsl.Lerp(a * Hlsl.Pow(Hlsl.Abs(v), b) + c, v, d);
                else if (kind == 5) v = Hlsl.Lerp(Hlsl.Min(Hlsl.Floor(Hlsl.Saturate(v) * a), a - 1) / Hlsl.Max(a - 1, new float4(1, 1, 1, 1)), v, b);
                else if (kind == 6)
                {
                    float k = a.Y, l = a.X * 0.392157f, mid = 0.498f;
                    if (k >= 1) { float to = i + l >= mid ? 1 : 0; v.XYZ = new float3(to, to, to); }
                    else if (k > 0) v.XYZ += (i - mid + l) / (1 - k) + mid - i;
                    else v.XYZ += (i - mid) * (1 + k) + mid - i + l;
                }
                else if (kind == 7)
                {
                    float3 h = Ink.Hsv(Hlsl.Saturate(i + (v.XYZ - i) * a.Y));
                    h.X = Hlsl.Frac(h.X + a.X / 360);
                    v.XYZ = Ink.Rgb(h);
                    v.XYZ = a.Z > 0 ? Hlsl.Lerp(v.XYZ, new float3(1, 1, 1), a.Z) : v.XYZ * (1 + a.Z);
                }
                else if (kind == 8) v.XYZ = Hlsl.Lerp(d.XYZ, e.XYZ, Hlsl.Pow(Hlsl.Saturate((v.XYZ - a.XYZ) / Hlsl.Max(b.XYZ - a.XYZ, new float3(1e-5f, 1e-5f, 1e-5f))), c.XYZ));
                else if (kind == 9) v.W = 1 - v.W;
                else if (kind == 10) v.XYZ = Hlsl.Pow(Hlsl.Abs(v.XYZ), a.X);
                else if (kind == 11) v.W = 1;
                else if (kind == 12) v = v * a + b;
                else if (kind == 13) { float to = i > a.X ? 1 : 0; v.XYZ = new float3(to, to, to); }
                else if (kind == 14) v.XYZ = i * a.XYZ;
                if (clamp == 1) v = Hlsl.Saturate(v);
                if (gamma == 1) v.XYZ = Ink.Light(v.XYZ); else if (gamma == 2) v.XYZ = Ink.Screen(v.XYZ);
                if (premultiplied == 1) v = Ink.Times(v);
                return v;
            }
        }

        // One colour everywhere.
        [D2DInputCount(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Fill(float4 color) : ID2D1PixelShader { public float4 Execute() { return color; } }

        [D2DInputCount(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Place(int kind) : ID2D1PixelShader { public float4 Execute() { float4 p = D2D.GetScenePosition(); return kind == 0 ? new float4(p.XY, 0, 1) : kind == 2 ? new float4(p.XY, 0, 0) : p; } }

        [D2DInputCount(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Sand(int seed, float4 least, float4 most, int premultiply) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                uint h = Ink.At(D2D.GetScenePosition().XY, (uint)seed), g = Ink.Mix(h + 1), f = Ink.Mix(g + 1), e = Ink.Mix(f + 1);
                float4 c = Hlsl.Lerp(least, most, new float4(Ink.Part(h), Ink.Part(g), Ink.Part(f), Ink.Part(e)));
                return premultiply == 1 ? Ink.Times(c) : c;
            }
        }

        // ---------------------------------------------------------------------------------------------- HLSL's own functions
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct One(int what) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 v = D2D.GetInput(0);
                float4 x = Hlsl.DerivativeOfDx(v), xf = Hlsl.DerivativeOfDxHighPrecision(v), xc = Hlsl.DerivativeOfDxLowPrecision(v), y = Hlsl.DerivativeOfDy(v), yf = Hlsl.DerivativeOfDyHighPrecision(v), yc = Hlsl.DerivativeOfDyLowPrecision(v), w = Hlsl.Fwidth(v);
                if (what == 0) return Hlsl.Abs(v);
                if (what == 1) return Hlsl.Acos(v);
                if (what == 2) return Hlsl.Asin(v);
                if (what == 3) return Hlsl.Atan(v);
                if (what == 4) return Hlsl.Ceil(v);
                if (what == 5) return Hlsl.Cos(v);
                if (what == 6) return Hlsl.Cosh(v);
                if (what == 7) return v * (180 / Ink.Pi);
                if (what == 8) return x;
                if (what == 9) return xf;
                if (what == 10) return xc;
                if (what == 11) return y;
                if (what == 12) return yf;
                if (what == 13) return yc;
                if (what == 14) return Hlsl.Exp(v);
                if (what == 15) return Hlsl.Exp2(v);
                if (what == 16) return Hlsl.Floor(v);
                if (what == 17) return v - Hlsl.Floor(v);
                if (what == 18) return w;
                if (what == 19) return Hlsl.Log(v);
                if (what == 20) return Hlsl.Log2(v);
                if (what == 21) return Hlsl.Log10(v);
                if (what == 22) return v / Hlsl.Length(v);
                if (what == 23) return v * (Ink.Pi / 180);
                if (what == 24) return 1 / v;
                if (what == 25) return Hlsl.Round(v);
                if (what == 26) return Hlsl.Rsqrt(v);
                if (what == 27) return Hlsl.Saturate(v);
                if (what == 28) return Hlsl.Sign(v);
                if (what == 29) return Hlsl.Sin(v);
                if (what == 30) return Hlsl.Sinh(v);
                if (what == 31) return Hlsl.Sqrt(v);
                if (what == 32) return Hlsl.Tan(v);
                if (what == 33) return Hlsl.Tanh(v);
                if (what == 34) return Hlsl.Trunc(v);
                if (what == 35) { float l = Hlsl.Length(v); return new float4(l, l, l, l); }
                float4 e = Hlsl.Floor(Hlsl.Log2(Hlsl.Max(Hlsl.Abs(v), new float4(1e-38f, 1e-38f, 1e-38f, 1e-38f)))) + 1;
                e = e * Hlsl.Abs(Hlsl.Sign(v));
                if (what == 36) return v / Hlsl.Exp2(e);
                if (what == 37) return e;
                if (what == 38) return Hlsl.Trunc(v);
                return v - Hlsl.Trunc(v);
            }
        }
        // (whole numbers lie in the bits of the colour's numbers)
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct OneOperator(int what) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 v = D2D.GetInput(0);
                if (what == 0) return -v;
                if (what == 1) return Hlsl.AsFloat(-Hlsl.AsInt(v));
                if (what == 2) return Hlsl.AsFloat(~Hlsl.AsInt(v));
                if (what == 3) return Hlsl.AsFloat((int4)v);
                if (what == 4) return Hlsl.AsFloat((uint4)v);
                if (what == 5) return (float4)Hlsl.AsInt(v);
                if (what == 7) return (float4)Hlsl.AsUInt(v);
                return v;
            }
        }
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Two(int what) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 a = D2D.GetInput(0), b = D2D.GetInput(1);
                if (what == 0) return Hlsl.Atan2(a, b);
                if (what == 1) return a - b * Hlsl.Trunc(a / b);
                if (what == 2) return a * Hlsl.Exp2(b);
                if (what == 3) return Hlsl.Max(a, b);
                if (what == 4) return Hlsl.Min(a, b);
                if (what == 5) return Hlsl.Pow(Hlsl.Abs(a), b);
                if (what == 6) return a - 2 * Hlsl.Dot(a, b) * b;
                if (what == 7) return Hlsl.Step(a, b);
                if (what == 8) { float l = Hlsl.Length(a - b); return new float4(l, l, l, l); }
                if (what == 9) { float l = Hlsl.Dot(a, b); return new float4(l, l, l, l); }
                return new float4(Hlsl.Cross(a.XYZ, b.XYZ), 0);
            }
        }
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct TwoOperator(int what) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 a = D2D.GetInput(0), b = D2D.GetInput(1);
                if (what == 0) return a + b;
                if (what == 1) return a - b;
                if (what == 2) return a * b;
                if (what == 3) return a / b;
                if (what == 4) return a - b * Hlsl.Trunc(a / b);
                int4 i = Hlsl.AsInt(a), j = Hlsl.AsInt(b);
                if (what == 5) return Hlsl.AsFloat(i + j);
                if (what == 6) return Hlsl.AsFloat(i - j);
                if (what == 7) return Hlsl.AsFloat(i * j);
                if (what == 8) return Hlsl.AsFloat(i / j);
                if (what == 9) return Hlsl.AsFloat(i % j);
                if (what == 10) return Hlsl.AsFloat(i & j);
                if (what == 11) return Hlsl.AsFloat(i | j);
                return Hlsl.AsFloat(i ^ j);
            }
        }
        [D2DInputCount(3)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DInputSimple(2)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Three(int what) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 a = D2D.GetInput(0), b = D2D.GetInput(1), c = D2D.GetInput(2);
                if (what == 0) return Hlsl.Clamp(a, b, c);
                if (what == 1) return Hlsl.Lerp(a, b, c);
                if (what == 2) return Hlsl.SmoothStep(a, b, c);
                if (what == 3) return a * b + c;
                if (what == 4) return -a * Hlsl.Sign(Hlsl.Dot(b, c));
                return a + (c - b);
            }
        }

        // ---------------------------------------------------------------------------------------------- several pictures into one
        // Ways to mix that Direct2D doesn't have (or has in another way), on straight colours: Additive, Reflect, Glow, Negation, Min, Max, Xor of 8 and 16 bits; then ColorDodge, Overlay, Screen, Darken.
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Blend(int mode, int premultiplied, int clamp) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 under = D2D.GetInput(0), over = D2D.GetInput(1);
                if (premultiplied == 1) { under = Ink.Straight(under); over = Ink.Straight(over); }
                float3 a = under.XYZ, b = over.XYZ, one = new float3(1, 1, 1), f = b, small = new float3(1e-5f, 1e-5f, 1e-5f);
                if (mode == 0) f = a + b;
                else if (mode == 1) f = Hlsl.Min(a * a / Hlsl.Max(1 - b, small), one);
                else if (mode == 2) f = Hlsl.Min(b * b / Hlsl.Max(1 - a, small), one);
                else if (mode == 3) f = 1 - Hlsl.Abs(1 - a - b);
                else if (mode == 4) f = Hlsl.Min(a, b);
                else if (mode == 5) f = Hlsl.Max(a, b);
                else if (mode == 6) f = (float3)((int3)(Hlsl.Saturate(a) * 255 + 0.5f) ^ (int3)(Hlsl.Saturate(b) * 255 + 0.5f)) / 255;
                else if (mode == 7) f = (float3)((int3)(Hlsl.Saturate(a) * 65535 + 0.5f) ^ (int3)(Hlsl.Saturate(b) * 65535 + 0.5f)) / 65535;
                else if (mode == 8) f = Hlsl.Min(a / Hlsl.Max(1 - b, small), one);
                else if (mode == 9) f = Hlsl.Lerp(1 - 2 * (1 - a) * (1 - b), 2 * a * b, Hlsl.Step(a, new float3(0.5f, 0.5f, 0.5f)));
                else if (mode == 10) f = a + b - a * b;
                else if (mode == 11) f = Hlsl.Min(a, b);
                float all = under.W + over.W - under.W * over.W;
                float4 c = new float4(under.W * (1 - over.W) * a + over.W * (1 - under.W) * b + under.W * over.W * f, all);
                if (premultiplied == 0) c = Ink.Straight(c);
                return clamp == 1 ? Hlsl.Saturate(c) : c;
            }
        }
        [D2DInputCount(3)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DInputSimple(2)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Masked : ID2D1PixelShader { public float4 Execute() { return Hlsl.Lerp(D2D.GetInput(0), D2D.GetInput(1), D2D.GetInput(2).W); } }
        // (the one that is one step more blurred comes in as far as the map says)
        [D2DInputCount(3)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DInputSimple(2)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Nearer(float from, float to) : ID2D1PixelShader { public float4 Execute() { return Hlsl.Lerp(D2D.GetInput(0), D2D.GetInput(1), Hlsl.Saturate((D2D.GetInput(2).W - from) / (to - from))); } }

        [D2DInputCount(4)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DInputSimple(2)] [D2DInputSimple(3)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Woven(int red, int green, int blue, int alpha) : ID2D1PixelShader
        {
            static float Of(float4 c, int n) { return n == 0 ? c.X : n == 1 ? c.Y : n == 2 ? c.Z : c.W; }
            public float4 Execute() { return new float4(Of(D2D.GetInput(0), red), Of(D2D.GetInput(1), green), Of(D2D.GetInput(2), blue), Of(D2D.GetInput(3), alpha)); }
        }

        // What the card itself does when it lays one picture on another, with its own factors.
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Factors(int from, int to, int how, int fromAlpha, int toAlpha, int howAlpha, float4 factor) : ID2D1PixelShader
        {
            static float4 Of(int what, float4 s, float4 d, float4 f)
            {
                if (what == 2) return new float4(1, 1, 1, 1);
                if (what == 3) return s;
                if (what == 4) return 1 - s;
                if (what == 5) return s.WWWW;
                if (what == 6) return 1 - s.WWWW;
                if (what == 7) return d.WWWW;
                if (what == 8) return 1 - d.WWWW;
                if (what == 9) return d;
                if (what == 10) return 1 - d;
                if (what == 11) { float m = Hlsl.Min(s.W, 1 - d.W); return new float4(m, m, m, 1); }
                if (what == 14) return f;
                if (what == 15) return 1 - f;
                return new float4(0, 0, 0, 0);
            }
            static float4 Do(int how, float4 s, float4 d, float4 sf, float4 df) { return how == 2 ? s * sf - d * df : how == 3 ? d * df - s * sf : how == 4 ? Hlsl.Min(s, d) : how == 5 ? Hlsl.Max(s, d) : s * sf + d * df; }
            public float4 Execute()
            {
                float4 d = D2D.GetInput(0), s = D2D.GetInput(1);
                return new float4(Do(how, s, d, Of(from, s, d, factor), Of(to, s, d, factor)).XYZ, Do(howAlpha, s, d, Of(fromAlpha, s, d, factor), Of(toAlpha, s, d, factor)).W);
            }
        }

        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Pack(int upLow, int upHigh) : ID2D1PixelShader
        {
            static uint One(float v, int up) { uint h = Hlsl.Float32ToFloat16(v); float is_ = Hlsl.Float16ToFloat32(h); if (up == 0 && is_ > v) h = v <= 0 ? (h == 0 ? 0x8001u : h + 1) : h - 1; if (up == 1 && is_ < v) h = v >= 0 ? h + 1 : h - 1; return h; }
            public float4 Execute()
            {
                float4 a = D2D.GetInput(0), b = D2D.GetInput(1);
                return Hlsl.AsFloat(new uint4(One(a.X, upLow) | One(b.X, upHigh) << 16, One(a.Y, upLow) | One(b.Y, upHigh) << 16, One(a.Z, upLow) | One(b.Z, upHigh) << 16, One(a.W, upLow) | One(b.W, upHigh) << 16));
            }
        }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Unpack(int high) : ID2D1PixelShader
        {
            public float4 Execute() { uint4 v = Hlsl.AsUInt(D2D.GetInput(0)); if (high == 1) v = v >> 16; return new float4(Hlsl.Float16ToFloat32(v.X & 65535u), Hlsl.Float16ToFloat32(v.Y & 65535u), Hlsl.Float16ToFloat32(v.Z & 65535u), Hlsl.Float16ToFloat32(v.W & 65535u)); }
        }

        // ---------------------------------------------------------------------------------------------- pixels from elsewhere
        // Each pixel comes from where the second picture says.
        [D2DInputCount(2)] [D2DInputComplex(0)] [D2DInputSimple(1)] [D2DInputDescription(0, D2D1Filter.MinMagMipPoint)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Mapped(int edge, int smooth, float4 box, float part) : ID2D1PixelShader
        {
            float4 Tap(float2 at) { return D2D.SampleInputAtPosition(0, Ink.Fold(at, box, edge)) * Ink.Inside(at, box, edge); }
            public float4 Execute()
            {
                float4 map = D2D.GetInput(1);
                float2 f = map.XY - 0.5f, i = Hlsl.Floor(f) + 0.5f, w = f - Hlsl.Floor(f);
                float2 near = Hlsl.Floor(map.XY) + 0.5f;
                if (smooth == 0) { i = near; w = new float2(0, 0); }
                float4 c = Hlsl.Lerp(Hlsl.Lerp(Tap(i), Tap(i + new float2(1, 0)), w.X), Hlsl.Lerp(Tap(i + new float2(0, 1)), Tap(i + new float2(1, 1)), w.X), w.Y);
                return c * (map.W * part);
            }
        }

        // The ways to bend a picture: what = 0 Bulge, 1 Twist, 2 Polar inversion, 3 Dents, 4 Crystals, 5 Frosted glass, 6 Rotate and zoom, 7 Tiles, 8 Radial blur, 9 Zoom blur.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipPoint)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Bend(int what, int side, int count, int edge, int smooth, float4 box, float2 center, int seed, float4 a, float4 b) : ID2D1PixelShader
        {
            float4 Tap(float2 at) { return D2D.SampleInputAtPosition(0, Ink.Fold(at, box, edge)) * Ink.Inside(at, box, edge); }
            float4 Take(float2 at)
            {
                float2 f = at - 0.5f, i = Hlsl.Floor(f) + 0.5f, w = f - Hlsl.Floor(f);
                if (smooth == 0) { i = Hlsl.Floor(at) + 0.5f; w = new float2(0, 0); }
                return Hlsl.Lerp(Hlsl.Lerp(Tap(i), Tap(i + new float2(1, 0)), w.X), Hlsl.Lerp(Tap(i + new float2(0, 1)), Tap(i + new float2(1, 1)), w.X), w.Y);
            }
            float2 From(float2 here, int n)
            {
                float2 p = here - center;
                float r = Hlsl.Length(p);
                if (what == 0) { float s = Hlsl.Max(1 - r / a.Y, 0); return center + p * (1 - a.X * s * s); }
                if (what == 1) { float t = Hlsl.Max(1 - r * a.Y, 0); return center + Ink.Turned(p, t * t * t * a.X); }
                if (what == 2) return center + p * Hlsl.Lerp(1, a.Y * a.Y / Hlsl.Max(r * r, 1e-6f), a.X);
                if (what == 3)
                {
                    float total = 0, strong = 1, often = 1, left = a.Z;
                    float2 at = Ink.Turned(p, b.X) * a.X;
                    int octaves = (int)Hlsl.Ceil(a.Z);
                    for (int i = 0; i < octaves; i++) { total += Ink.Hills(at * often, (uint)(seed + i)) * strong * Hlsl.Min(left, 1); strong *= a.W; often += often; left -= 1; }
                    float turn = b.Y * total;
                    return here + a.Y * new float2(-Hlsl.Sin(turn), Hlsl.Cos(turn));
                }
                if (what == 4)
                {
                    float2 cell = Hlsl.Floor(here / a.X), best = here;
                    float least = 1e30f;
                    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++)
                    {
                        float2 c = cell + new float2(x, y);
                        uint h = Ink.At(c, (uint)seed);
                        float2 to = (c + new float2(Ink.Part(h), Ink.Part(Ink.Mix(h)))) * a.X;
                        float d = Hlsl.Dot(to - here, to - here);
                        if (d < least) { least = d; best = to; }
                    }
                    return best;
                }
                if (what == 5)
                {
                    uint h = Ink.Mix(Ink.At(here, (uint)seed) + (uint)n);
                    float turn = Ink.Part(h) * 2 * Ink.Pi, far = Hlsl.Lerp(a.X, a.Y, Hlsl.Pow(Ink.Part(Ink.Mix(h)), a.Z));
                    return here + far * new float2(Hlsl.Cos(turn), Hlsl.Sin(turn));
                }
                if (what == 6)
                {
                    // (a flat picture, turned in space about an axis and seen from a distance)
                    float2 q = Ink.Turned(p, -a.Y);
                    float depth = a.W, tilt = a.Z;
                    float y = q.Y * depth / Hlsl.Max(depth * Hlsl.Cos(tilt) - q.Y * Hlsl.Sin(tilt), 1e-3f), k = (depth + y * Hlsl.Sin(tilt)) / depth;
                    q = Ink.Turned(new float2(q.X * k, y), a.Y);
                    return center + Ink.Turned(q, -a.X) * b.X + b.YZ;
                }
                if (what == 7)
                {
                    float2 s = Ink.Turned(p, a.X);
                    s += a.Z * Hlsl.Tan(s * (Ink.Pi / a.Y));
                    return center + Ink.Turned(s, -a.X) + b.XY;
                }
                float way = (n + 0.5f) / count;
                if (what == 8) return center + Ink.Turned(p, (way - 0.5f) * a.X);
                return center + p * Hlsl.Lerp(1, 1 / a.X, way);
            }
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float4 sum = new float4(0, 0, 0, 0);
                float all = 0;
                for (int n = 0; n < count; n++)
                {
                    float2 at = side > 1 ? here + (new float2(n % side, n / side) + 0.5f) / side - 0.5f : here;
                    float w = what == 9 ? Hlsl.Pow(Hlsl.Max(1 - (float)n / count, 1e-4f), a.Y) : 1;
                    sum += Take(From(at, n)) * w;
                    all += w;
                }
                return sum / all;
            }
        }

        // The mean along a line. (kernel 1: less the farther away)
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipLinear)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Line(float2 from, float2 to, int count, int kernel) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float4 sum = new float4(0, 0, 0, 0);
                float all = 0, far = Hlsl.Max(Hlsl.Length(from), Hlsl.Length(to));
                for (int n = 0; n < count; n++)
                {
                    float2 o = count == 1 ? new float2(0, 0) : Hlsl.Lerp(from, to, (float)n / (count - 1));
                    float d = Hlsl.Length(o) / Hlsl.Max(far, 1e-3f), w = kernel == 1 ? Hlsl.Exp(-4.5f * d * d) : 1;
                    sum += D2D.SampleInputAtPosition(0, here + o) * w;
                    all += w;
                }
                return sum / all;
            }
        }
        // The mean in a circle, or of points on one (kind 1).
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipLinear)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Disc(float radius, int count, int kind, float angle) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float4 sum = new float4(0, 0, 0, 0);
                for (int n = 0; n < count; n++)
                {
                    float r = kind == 1 ? radius : radius * Hlsl.Sqrt((n + 0.5f) / count), t = kind == 1 ? angle + n * 2 * Ink.Pi / count : n * 2.39996323f;
                    sum += D2D.SampleInputAtPosition(0, here + r * new float2(Hlsl.Cos(t), Hlsl.Sin(t)));
                }
                return sum / count;
            }
        }
        // Three times three pixels with a weight each. (grey: what stands out, around a middle grey; else the colours, and their alpha stays)
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipPoint)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Nine(float4 top, float4 middle, float4 bottom, int grey, int premultiplied) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float3 sum = new float3(0, 0, 0);
                float alpha = 0;
                for (int n = 0; n < 9; n++)
                {
                    int x = n % 3, y = n / 3;
                    float4 row = y == 0 ? top : y == 1 ? middle : bottom;
                    float w = x == 0 ? row.X : x == 1 ? row.Y : row.Z;
                    float4 c = D2D.SampleInputAtPosition(0, here + new float2(x - 1, y - 1));
                    if (premultiplied == 1) c = Ink.Straight(c);
                    sum += c.XYZ * w;
                    if (n == 4) alpha = c.W;
                }
                if (grey == 1) { float g = Hlsl.Saturate(Ink.Grey(sum) + 0.5f); return new float4(g, g, g, 1); }
                float4 v = new float4(Hlsl.Saturate(sum), alpha);
                return premultiplied == 1 ? Ink.Times(v) : v;
            }
        }
        // What differs from the five times five pixels around it: the outlines of Ink sketch.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipPoint)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Edges(int premultiplied) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float3 sum = new float3(0, 0, 0);
                float alpha = 0;
                for (int n = 0; n < 25; n++)
                {
                    float4 c = D2D.SampleInputAtPosition(0, here + new float2(n % 5 - 2, n / 5 - 2));
                    if (premultiplied == 1) c = Ink.Straight(c);
                    sum += c.XYZ * (n == 12 ? 30 : n == 22 ? -5 : -1);
                    if (n == 12) alpha = c.W;
                }
                return new float4(Hlsl.Saturate(sum), alpha);
            }
        }

        // ---------------------------------------------------------------------------------------------- what looks at all pixels around
        // The value that a given part of them lies below (0.5: the median), for each channel, found by halving what it can be.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipPoint)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Rank(float radius, int count, int side, float part, int bits) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float4 low = new float4(1e30f, 1e30f, 1e30f, 1e30f), high = -low;
                float all = 0;
                for (int n = 0; n < count; n++)
                {
                    float2 o = Ink.Round(n, count, radius, side);
                    float w = Ink.Counts(o, radius, 0);
                    float4 c = D2D.SampleInputAtPosition(0, here + o);
                    if (w > 0) { low = Hlsl.Min(low, c); high = Hlsl.Max(high, c); }
                    all += w;
                }
                for (int b = 0; b < bits; b++)
                {
                    float4 mid = (low + high) * 0.5f, below = new float4(0, 0, 0, 0);
                    for (int m = 0; m < count; m++) { float2 o = Ink.Round(m, count, radius, side); below += Hlsl.Step(D2D.SampleInputAtPosition(0, here + o), mid) * Ink.Counts(o, radius, 0); }
                    float4 enough = Hlsl.Step(new float4(1, 1, 1, 1) * (part * all), below);
                    high = Hlsl.Lerp(high, mid, enough);
                    low = Hlsl.Lerp(mid, low, enough);
                }
                return part >= 0.5f ? high : low;
            }
        }
        // Like a blur that stops at edges: only what is near in colour counts. (kind 1: how many of them are darker, for Reduce noise)
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipPoint)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Near(float radius, int count, int side, float limit, int kind) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float4 at = D2D.SampleInputAtPosition(0, here), sum = new float4(0, 0, 0, 0), all = new float4(0, 0, 0, 0);
                for (int n = 0; n < count; n++)
                {
                    float2 o = Ink.Round(n, count, radius, side);
                    float w = Ink.Counts(o, radius, 0);
                    float4 c = D2D.SampleInputAtPosition(0, here + o);
                    float4 k = kind == 1 ? new float4(1, 1, 1, 1) * w : Hlsl.Saturate(1 - Hlsl.Abs(c - at) * (0.96f / limit)) * w;
                    sum += kind == 1 ? (1 - Hlsl.Step(at, c)) * w : c * k;
                    all += k;
                }
                sum = sum / Hlsl.Max(all, new float4(1e-6f, 1e-6f, 1e-6f, 1e-6f));
                if (kind == 1) return new float4(Hlsl.Lerp(at.XYZ, sum.XYZ * at.W, -0.2f * limit * (1 - 0.75f * Ink.Grey(Ink.Straight(at).XYZ))), at.W);
                return sum;
            }
        }
        // Of all brightnesses around, the one that there is most of; and the mean colour of those pixels.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DInputDescription(0, D2D1Filter.MinMagMipPoint)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Oil(float radius, int count, int side, int bins, int square) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY;
                float best = -1, most = 0;
                for (int b = 0; b < bins; b += 4)
                {
                    float4 there = new float4(b, b + 1, b + 2, b + 3), has = new float4(0, 0, 0, 0);
                    for (int n = 0; n < count; n++)
                    {
                        float2 o = Ink.Round(n, count, radius, side);
                        float i = Hlsl.Floor(Hlsl.Saturate(Ink.Grey(Ink.Straight(D2D.SampleInputAtPosition(0, here + o)).XYZ)) * (bins - 1) + 0.5f);
                        has += (1 - Hlsl.Saturate(Hlsl.Abs(there - i))) * Ink.Counts(o, radius, square);
                    }
                    if (has.X > most) { most = has.X; best = there.X; }
                    if (has.Y > most) { most = has.Y; best = there.Y; }
                    if (has.Z > most) { most = has.Z; best = there.Z; }
                    if (has.W > most) { most = has.W; best = there.W; }
                }
                float4 sum = new float4(0, 0, 0, 0);
                for (int m = 0; m < count; m++)
                {
                    float2 o = Ink.Round(m, count, radius, side);
                    float4 c = D2D.SampleInputAtPosition(0, here + o);
                    float i = Hlsl.Floor(Hlsl.Saturate(Ink.Grey(Ink.Straight(c).XYZ)) * (bins - 1) + 0.5f);
                    sum += c * (1 - Hlsl.Saturate(Hlsl.Abs(best - i))) * Ink.Counts(o, radius, square);
                }
                return sum / Hlsl.Max(most, 1);
            }
        }

        // ---------------------------------------------------------------------------------------------- pictures from nothing, and what depends on the place
        [D2DInputCount(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Clouds(float2 size, float scale, float power, int seed, float4 one, float4 two, int premultiply) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 p = 2 * D2D.GetScenePosition().XY - size;
                float value = 0, strong = 1, wide = scale;
                for (int i = 0; i < 12; i++) { if (strong > 0.03f && wide > 0.5f) value += Ink.Hills(p / wide + 65536, (uint)(seed + i)) * strong; wide /= 2; strong *= power; }
                float4 c = Hlsl.Lerp(one, two, Hlsl.Saturate((value + 1) / 2));
                return premultiply == 1 ? Ink.Times(c) : c;
            }
        }
        [D2DInputCount(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Fractal(int julia, float2 size, float2 offset, float factor, float zoom, float angle, int quality, int premultiply) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 here = D2D.GetScenePosition().XY - 0.5f;
                float4 sum = new float4(0, 0, 0, 0);
                int count = quality * quality + 1;
                float aspect = size.Y / size.X;
                for (int i = 0; i < count; i++)
                {
                    float2 p = Ink.Turned((2 * here - size + new float2((float)i / count, Hlsl.Frac((float)i / quality))) / size.Y, angle);
                    float c;
                    if (julia == 1)
                    {
                        float2 z = new float2(p.X - p.Y * aspect, p.Y + p.X * aspect) / zoom + offset;
                        int n = 0;
                        for (; n < 256; n++) { if (Hlsl.Dot(z, z) >= 10000) break; z = new float2(z.X * z.X - z.Y * z.Y + 0.3125f, 2 * z.X * z.Y + 0.03f); }
                        c = factor * (n - 2 + 2 * 13.2877f / Hlsl.Max(Hlsl.Log(Hlsl.Dot(z, z)), 1e-3f));
                        sum += Hlsl.Saturate((c - new float4(256, 512, 768, 0)) / 255);
                    }
                    else
                    {
                        float2 k = p / zoom + offset, z = new float2(0, 0);
                        int n = 0;
                        for (; n < 1024; n++) { if (n * factor >= 1024 || Hlsl.Dot(z, z) >= 100000) break; z = new float2(z.X * z.X - z.Y * z.Y + k.X, 2 * z.X * z.Y + k.Y); }
                        c = 64 + factor * (n - Hlsl.Log(Hlsl.Max(Hlsl.Dot(z, z), 1e-20f)) / 11.5129f);
                        sum += Hlsl.Saturate((c - new float4(768, 512, 256, 0)) / 255);
                    }
                }
                sum /= count;
                return premultiply == 1 ? Ink.Times(sum) : sum;
            }
        }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Vignette(float2 center, float radius, float strength, int premultiplied, int gamma) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 v = D2D.GetInput(0);
                if (premultiplied == 1) v = Ink.Straight(v);
                if (gamma == 1) v.XYZ = Ink.Light(v.XYZ);
                float2 o = D2D.GetScenePosition().XY - 0.5f - center;
                float d = Hlsl.Dot(o, o) * Ink.Pi / (8 * radius * radius), f = d > Ink.Pi ? 0 : Hlsl.Max(Hlsl.Cos(d), 0);
                f = f * f;
                v.XYZ *= 1 - strength + strength * f * f;
                if (gamma == 1) v.XYZ = Ink.Screen(v.XYZ);
                return premultiplied == 1 ? Ink.Times(v) : v;
            }
        }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Grain(float strength, float colorful, float coverage, int seed, int premultiplied) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 v = D2D.GetInput(0);
                if (premultiplied == 1) v = Ink.Straight(v);
                uint h = Ink.At(D2D.GetScenePosition().XY, (uint)seed), g = Ink.Mix(h + 1), f = Ink.Mix(g + 1), e = Ink.Mix(f + 1), d = Ink.Mix(e + 1);
                float a = Hlsl.Sqrt(-2 * Hlsl.Log(Hlsl.Max(Ink.Part(h), 1e-7f))), b = Hlsl.Sqrt(-2 * Hlsl.Log(Hlsl.Max(Ink.Part(g), 1e-7f))), t = Ink.Part(f) * 2 * Ink.Pi, u = Ink.Part(e) * 2 * Ink.Pi;
                float3 n = new float3(a * Hlsl.Cos(t), a * Hlsl.Sin(t), b * Hlsl.Cos(u));
                float i = Ink.Grey(n);
                if (Ink.Part(d) < coverage) v.XYZ = Hlsl.Saturate(v.XYZ + (i + (n - i) * colorful) * strength);
                return premultiplied == 1 ? Ink.Times(v) : v;
            }
        }
    }
}
