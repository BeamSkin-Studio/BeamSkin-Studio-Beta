// The small programs for the card that take the place of Direct2D's own effects (GpuOwn.cs, GpuOwnEffects.cs). Colours are premultiplied
// unless a comment says otherwise.
using ComputeSharp;
using ComputeSharp.D2D1;

namespace PaintDotNet.Direct2D1
{
    static partial class Shaders
    {
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Same : ID2D1PixelShader { public float4 Execute() { return D2D.GetInput(0); } }
    }

    static partial class Programs
    {
        // ------------------------------------------------------------------------------------------------ drawing
        [D2DInputCount(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Filled(float4 color) : ID2D1PixelShader { public float4 Execute() { return color; } }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Full : ID2D1PixelShader { public float4 Execute() { return new float4(D2D.GetInput(0).XYZ, 1); } }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Times(float by) : ID2D1PixelShader { public float4 Execute() { return D2D.GetInput(0) * by; } }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Tinted(float4 by) : ID2D1PixelShader { public float4 Execute() { return D2D.GetInput(0) * by; } }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Covered(float4 color) : ID2D1PixelShader { public float4 Execute() { return color * D2D.GetInput(0).X; } }
        // (by the red of the second picture, or by its alpha)
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Masked2(int alpha) : ID2D1PixelShader { public float4 Execute() { float4 m = D2D.GetInput(1); return D2D.GetInput(0) * (alpha == 3 ? m.W : m.X); } }
        [D2DInputCount(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Box(float4 edges) : ID2D1PixelShader
        {
            public float4 Execute() { float2 p = D2D.GetScenePosition().XY, c = Hlsl.Saturate(Hlsl.Min(p + 0.5f, edges.ZW) - Hlsl.Max(p - 0.5f, edges.XY)); float v = c.X * c.Y; return new float4(v, v, v, v); }
        }
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Within(float4 edges) : ID2D1PixelShader
        {
            public float4 Execute() { float2 p = D2D.GetScenePosition().XY, c = Hlsl.Saturate(Hlsl.Min(p + 0.5f, edges.ZW) - Hlsl.Max(p - 0.5f, edges.XY)); return D2D.GetInput(0) * (c.X * c.Y); }
        }
        // (what is there, and a colour that replaces as much of it as its alpha says: the colour was multiplied by what the shape covers)
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Instead : ID2D1PixelShader { public float4 Execute() { float4 c = D2D.GetInput(1); return D2D.GetInput(0) * (1 - c.W) + c; } }
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Inverted : ID2D1PixelShader { public float4 Execute() { float4 d = D2D.GetInput(0), s = D2D.GetInput(1); return new float4((1 - d.XYZ) * s.XYZ + (1 - s.W) * d.XYZ, d.W); } }

        // (what is there, a colour for everything, and how much of each pixel a shape covers by the red of a third picture. Or by the alpha: what it is without something, and with it.)
        [D2DInputCount(3)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DInputSimple(2)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Swapped : ID2D1PixelShader { public float4 Execute() { return Hlsl.Lerp(D2D.GetInput(0), D2D.GetInput(1), D2D.GetInput(2).X); } }
        // (for "the least of both": where a colour lets something through, nothing there gets less)
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Lifted : ID2D1PixelShader { public float4 Execute() { float4 c = D2D.GetInput(0); return c + (1 - c.W); } }

        // Colours between stops: along a line, or from a point to an ellipse.
        // (light: 1 mixed as light though the stops are as screens have them, 2 made light afterwards, 3 made for screens afterwards. steps: some stops lie on each other: that edge is made soft)
        [D2DInputCount(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Gradient(int kind, float3 a, float3 b, float4 ends, float2 size, int count, int edge, int light, int premultiplied, float opacity, int steps) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(0)] readonly D2D1ResourceTexture2D<float4> stops;
            float4 Stop(int i) { float4 c = stops[i, 0]; if (light == 1) c.XYZ = Ink.Light(c.XYZ); if (premultiplied == 1) c.XYZ *= c.W; return c; }
            // (how far along. -9e9: the line to there never meets the ellipse)
            float Far(float2 to)
            {
                float3 at = new float3(to, 1);
                float2 p = new float2(Hlsl.Dot(a, at), Hlsl.Dot(b, at));
                if (kind == 0) { float2 d = ends.ZW - ends.XY; float l = Hlsl.Dot(d, d); return l < 1e-12f ? 0.5f : Hlsl.Dot(p - ends.XY, d) / l; }
                float2 r = Hlsl.Max(size, new float2(1e-6f, 1e-6f)), f = (ends.ZW - ends.XY) / r, e = (p - ends.ZW) / r;
                float ee = Hlsl.Dot(e, e), fe = Hlsl.Dot(f, e), under = fe * fe - ee * (Hlsl.Dot(f, f) - 1);
                if (ee < 1e-12f) return 0;
                float by = -fe + Hlsl.Sqrt(Hlsl.Max(under, 0));
                return under < 0 || by <= 0 ? -9e9f : ee / Hlsl.Max(by, 1e-9f);
            }
            public float4 Execute()
            {
                float2 at = D2D.GetScenePosition().XY;
                float t = Far(at);
                if (steps == 0) return Color(t) * opacity;
                float wide = Hlsl.Min(Hlsl.Abs(Far(at + new float2(0.5f, 0)) - Far(at - new float2(0.5f, 0))) + Hlsl.Abs(Far(at + new float2(0, 0.5f)) - Far(at - new float2(0, 0.5f))), 1);
                float4 sum = new float4(0, 0, 0, 0);
                for (int i = 0; i < 8; i++) sum += Color(t + ((i + 0.5f) / 8 - 0.5f) * wide) / 8;
                return sum * opacity;
            }
            float4 Color(float t)
            {
                if (t < -8e9f) t = 1;
                else if (edge == 1) t -= Hlsl.Floor(t); else if (edge == 2) { t -= 2 * Hlsl.Floor(t / 2); t = t > 1 ? 2 - t : t; } else t = Hlsl.Saturate(t);
                float4 c = Stop(0);
                for (int i = 1; i < count; i++)
                {
                    float from = stops[i - 1, 1].X, to = stops[i, 1].X;
                    if (t >= from) c = t >= to ? Stop(i) : Hlsl.Lerp(Stop(i - 1), Stop(i), (t - from) / Hlsl.Max(to - from, 1e-9f));
                }
                if (premultiplied == 1 && light != 0) c = Ink.Straight(c);
                if (light == 1 || light == 3) c.XYZ = Ink.Screen(c.XYZ); else if (light == 2) c.XYZ = Ink.Light(c.XYZ);
                if (premultiplied == 0 || light != 0) c.XYZ *= c.W;
                return c;
            }
        }

        // ------------------------------------------------------------------------------------------------ one pixel at a time
        // Each colour a part of all four, and something more. straight: reckoned with colours that are not multiplied by alpha.
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Matrix(float4 r, float4 g, float4 b, float4 a, float4 more, int straight, int clamp) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 c = D2D.GetInput(0);
                if (straight == 1) c = Ink.Straight(c);
                c = c.X * r + c.Y * g + c.Z * b + c.W * a + more;
                if (clamp == 1) c = Hlsl.Saturate(c);
                return straight == 1 ? Ink.Times(c) : c;
            }
        }
        // Each colour for itself by a curve. kind: 0 a line, 1 a power, 2 a table with lines between its values, 3 a table in steps.
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Curves(int kind, int4 off, int4 counts, float4 a, float4 b, float4 c, int clamp) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> table;
            float Of(int row, int i) { return table[i, row].X; }
            float One(float v, int row, int count, float p, float q, float s)
            {
                if (kind == 0) return p + v * q;
                if (kind == 1) return p * Hlsl.Pow(Hlsl.Max(v, 0), q) + s;
                if (kind == 2) { float at = Hlsl.Saturate(v) * (count - 1); int i = (int)Hlsl.Min(Hlsl.Floor(at), Hlsl.Max(count - 2, 0)); return Hlsl.Lerp(Of(row, i), Of(row, Hlsl.Min(i + 1, count - 1)), at - i); }
                return Of(row, (int)Hlsl.Min(Hlsl.Floor(Hlsl.Saturate(v) * count), count - 1));
            }
            public float4 Execute()
            {
                float4 v = Ink.Straight(D2D.GetInput(0));
                if (off.X == 0) v.X = One(v.X, 0, counts.X, a.X, b.X, c.X);
                if (off.Y == 0) v.Y = One(v.Y, 1, counts.Y, a.Y, b.Y, c.Y);
                if (off.Z == 0) v.Z = One(v.Z, 2, counts.Z, a.Z, b.Z, c.Z);
                if (off.W == 0) v.W = One(v.W, 3, counts.W, a.W, b.W, c.W);
                if (clamp == 1) v = Hlsl.Saturate(v);
                return Ink.Times(v);
            }
        }
        // (what several small effects do. what: 0 premultiply, 1 the other way, 2 how light it is as alpha, 3 contrast, 4 few steps, 5 hue, saturation and value, 6 with lightness, 7 and 8 back again,
        // 9 one colour away, 10 from the darkest to the brightest along a line)
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Little(int what, float4 a, float4 b) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 c = D2D.GetInput(0);
                if (what == 0) return Ink.Times(c);
                if (what == 1) return Ink.Straight(c);
                if (what == 2) return new float4(0, 0, 0, Hlsl.Dot(Ink.Straight(c).XYZ, new float3(0.2125f, 0.7154f, 0.0721f)));
                c = Ink.Straight(c);
                float4 v = c;
                if (what == 3) { float3 x = a.Y == 1 ? Hlsl.Saturate(c.XYZ) : c.XYZ, m = Hlsl.Lerp(1 - x, x, Hlsl.Step(x, new float3(0.5f, 0.5f, 0.5f))), g = m * (1.5f * m - 0.75f); v.XYZ = x + a.X * Hlsl.Lerp(-g, g, Hlsl.Step(x, new float3(0.5f, 0.5f, 0.5f))); }
                else if (what == 4) v.XYZ = Hlsl.Min(Hlsl.Floor(Hlsl.Saturate(c.XYZ) * a.XYZ), a.XYZ - 1) / Hlsl.Max(a.XYZ - 1, new float3(1, 1, 1));
                else if (what == 5) v.XYZ = Ink.Hsv(c.XYZ);
                else if (what == 6)
                {
                    float most = Hlsl.Max(c.X, Hlsl.Max(c.Y, c.Z)), least = Hlsl.Min(c.X, Hlsl.Min(c.Y, c.Z)), l = (most + least) / 2, d = most - least;
                    v.XYZ = new float3(Ink.Hsv(c.XYZ).X, d <= 0 ? 0 : d / (1 - Hlsl.Abs(2 * l - 1)), l);
                }
                else if (what == 7) v.XYZ = Ink.Rgb(c.XYZ);
                else if (what == 8) { float3 k = Hlsl.Abs(Hlsl.Frac(c.X + new float3(1, 2 / 3f, 1 / 3f)) * 6 - 3); v.XYZ = c.Z + c.Y * (Hlsl.Saturate(k - 1) - 0.5f) * (1 - Hlsl.Abs(2 * c.Z - 1)); }
                else if (what == 9) { float gone = Hlsl.Distance(c.XYZ, a.XYZ) <= a.W + 1e-6f ? 0f : 1f; v.W = c.W * (b.X == 1 ? 1 - gone : gone); }
                else if (what == 10) { float3 x = Hlsl.Saturate(c.XYZ); v.XYZ = a.Y + (x - a.X) * (a.W - a.Y) / Hlsl.Max(a.Z - a.X, 1e-6f); }
                return Ink.Times(v);
            }
        }
        // (the colour that is taken away leaves soft edges: the more of the nine pixels around are gone, the less is left)
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Keyed(float4 color, int other) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            float There(int2 n) { float4 c = pixels[n]; bool near = Hlsl.Distance(Ink.Straight(c).XYZ, color.XYZ) <= color.W + 1e-6f; return near == (other == 1) ? c.W : 0f; }
            public float4 Execute()
            {
                float4 place = D2D.GetInputCoordinate(0);
                int2 n = (int2)Hlsl.Floor(place.XY / place.ZW);
                float all = 0;
                for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) all += There(n + new int2(x, y));
                all = Hlsl.Saturate((all - 5) / 4);
                return new float4(There(n) > 0 ? Ink.Straight(pixels[n]).XYZ * all : new float3(0, 0, 0), all);
            }
        }

        // ------------------------------------------------------------------------------------------------ two pictures into one
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Arithmetic(float4 k, int clamp) : ID2D1PixelShader
        {
            public float4 Execute() { float4 a = D2D.GetInput(0), b = D2D.GetInput(1), c = k.X * a * b + k.Y * a + k.Z * b + k.W; return clamp == 1 ? Hlsl.Saturate(c) : c; }
        }
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Cross(float part) : ID2D1PixelShader { public float4 Execute() { return Hlsl.Lerp(D2D.GetInput(1), D2D.GetInput(0), part); } }
        // (the 13 ways of the effect "Composite"; the first picture lies below)
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Composed(int mode) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 d = D2D.GetInput(0), s = D2D.GetInput(1);
                if (mode == 0) return s + d * (1 - s.W);
                if (mode == 1) return s * (1 - d.W) + d;
                if (mode == 2) return s * d.W;
                if (mode == 3) return d * s.W;
                if (mode == 4) return s * (1 - d.W);
                if (mode == 5) return d * (1 - s.W);
                if (mode == 6) return s * d.W + d * (1 - s.W);
                if (mode == 7) return s * (1 - d.W) + d * s.W;
                if (mode == 8) return s * (1 - d.W) + d * (1 - s.W);
                if (mode == 9) return s + d;
                if (mode == 12) return new float4((1 - d.XYZ) * s.XYZ + (1 - s.W) * d.XYZ, d.W);
                return s;
            }
        }
        // (the second one where it is, the first one where the second one has nothing)
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Where(float4 box) : ID2D1PixelShader { public float4 Execute() { float2 p = D2D.GetScenePosition().XY; return p.X > box.X && p.X < box.Z && p.Y > box.Y && p.Y < box.W ? D2D.GetInput(1) : D2D.GetInput(0); } }
        // (the 26 ways to blend, on straight colours)
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Blended(int mode) : ID2D1PixelShader
        {
            static float Lum(float3 c) { return Hlsl.Dot(c, new float3(0.3f, 0.59f, 0.11f)); }
            static float3 Clip(float3 c)
            {
                float l = Lum(c), n = Hlsl.Min(c.X, Hlsl.Min(c.Y, c.Z)), x = Hlsl.Max(c.X, Hlsl.Max(c.Y, c.Z));
                if (n < 0) c = l + (c - l) * l / Hlsl.Max(l - n, 1e-6f);
                if (x > 1) c = l + (c - l) * (1 - l) / Hlsl.Max(x - l, 1e-6f);
                return c;
            }
            static float3 WithLum(float3 c, float l) { return Clip(c + (l - Lum(c))); }
            static float Sat(float3 c) { return Hlsl.Max(c.X, Hlsl.Max(c.Y, c.Z)) - Hlsl.Min(c.X, Hlsl.Min(c.Y, c.Z)); }
            static float3 WithSat(float3 c, float s) { float n = Hlsl.Min(c.X, Hlsl.Min(c.Y, c.Z)), d = Sat(c); return d <= 0 ? new float3(0, 0, 0) : (c - n) * s / d; }
            static float One(int mode, float b, float f)
            {
                if (mode == 0) return b * f;
                if (mode == 1) return b + f - b * f;
                if (mode == 2) return Hlsl.Min(b, f);
                if (mode == 3) return Hlsl.Max(b, f);
                if (mode == 5) return b >= 1 ? 1 : f <= 0 ? 0 : 1 - Hlsl.Min(1, (1 - b) / f);
                if (mode == 6) return Hlsl.Max(b + f - 1, 0);
                if (mode == 9) return b <= 0 ? 0 : f >= 1 ? 1 : Hlsl.Min(1, b / (1 - f));
                if (mode == 10) return Hlsl.Min(b + f, 1);
                if (mode == 11) return b <= 0.5f ? 2 * b * f : 1 - 2 * (1 - b) * (1 - f);
                if (mode == 12) return f <= 0.5f ? b - (1 - 2 * f) * b * (1 - b) : b + (2 * f - 1) * ((b <= 0.25f ? ((16 * b - 12) * b + 4) * b : Hlsl.Sqrt(b)) - b);
                if (mode == 13) return f <= 0.5f ? 2 * b * f : 1 - 2 * (1 - b) * (1 - f);
                if (mode == 14) return f <= 0.5f ? (f <= 0 ? 0 : Hlsl.Max(0, 1 - (1 - b) / (2 * f))) : (f >= 1 ? 1 : Hlsl.Min(1, b / (2 * (1 - f))));
                if (mode == 15) return Hlsl.Saturate(b + 2 * f - 1);
                if (mode == 16) return f <= 0.5f ? Hlsl.Min(b, 2 * f) : Hlsl.Max(b, 2 * f - 1);
                if (mode == 17) return b + f >= 1 ? 1 : 0;
                if (mode == 18) return Hlsl.Abs(b - f);
                if (mode == 19) return b + f - 2 * b * f;
                if (mode == 24) return Hlsl.Max(b - f, 0);
                return f <= 0 ? 1 : Hlsl.Min(b / f, 1);
            }
            public float4 Execute()
            {
                float4 d = D2D.GetInput(0), s = D2D.GetInput(1);
                float3 b = Ink.Straight(d).XYZ, f = Ink.Straight(s).XYZ, r;
                if (mode == 4) return s.W > Ink.Part(Ink.At(D2D.GetScenePosition().XY, 1u)) ? new float4(f, 1) : d;
                if (mode == 7) r = Lum(f) < Lum(b) ? f : b;
                else if (mode == 8) r = Lum(f) > Lum(b) ? f : b;
                else if (mode == 20) r = WithLum(WithSat(f, Sat(b)), Lum(b));
                else if (mode == 21) r = WithLum(WithSat(b, Sat(f)), Lum(b));
                else if (mode == 22) r = WithLum(f, Lum(b));
                else if (mode == 23) r = WithLum(b, Lum(f));
                else r = new float3(One(mode, b.X, f.X), One(mode, b.Y, f.Y), One(mode, b.Z, f.Z));
                return new float4(d.XYZ * (1 - s.W) + s.XYZ * (1 - d.W) + r * (d.W * s.W), d.W + s.W - d.W * s.W);
            }
        }

        // ------------------------------------------------------------------------------------------------ with the pixels around
        // (edges: 0 the last pixels go on, 1 from the other side, 2 as in a mirror)
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Edge(int edgeX, int edgeY, float4 box) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            public float4 Execute()
            {
                float2 at = D2D.GetScenePosition().XY;
                float4 place = D2D.GetInputCoordinate(0);
                float2 q = new float2(Ink.Fold(at, box, edgeX).X, Ink.Fold(at, box, edgeY).Y);
                return pixels[(int2)Hlsl.Floor(q - Hlsl.Round(at - place.XY / place.ZW))];
            }
        }
        // A soft picture, along one direction: each pixel the mean of those beside it, the nearer the more.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Soft(int2 along, int far, float less) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            public float4 Execute()
            {
                float4 place = D2D.GetInputCoordinate(0), sum = new float4(0, 0, 0, 0);
                int2 at = (int2)Hlsl.Floor(place.XY / place.ZW);
                float all = 0;
                for (int i = -far; i <= far; i++) { float w = Hlsl.Exp(-less * i * i); sum += w * pixels[at + i * along]; all += w; }
                return sum / all;
            }
        }
        // The same in any direction, between the pixels.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct SoftAlong(float2 along, int far, float less) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            float4 Tap(float2 p) { float2 f = p - 0.5f, i = Hlsl.Floor(f); f -= i; int2 n = (int2)i; return Hlsl.Lerp(Hlsl.Lerp(pixels[n], pixels[n + new int2(1, 0)], f.X), Hlsl.Lerp(pixels[n + new int2(0, 1)], pixels[n + new int2(1, 1)], f.X), f.Y); }
            public float4 Execute()
            {
                float4 place = D2D.GetInputCoordinate(0), sum = new float4(0, 0, 0, 0);
                float2 at = place.XY / place.ZW;
                float all = 0;
                for (int i = -far; i <= far; i++) { float w = Hlsl.Exp(-less * i * i); sum += w * Tap(at + i * along); all += w; }
                return sum / all;
            }
        }
        // Each pixel a sum of those around it, by a table. (along: how far from one to the next, where: from which one on)
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Convolved(int2 size, float2 along, float2 where_, float by, float more, int keep, int clamp) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            [D2DResourceTextureIndex(2)] readonly D2D1ResourceTexture2D<float4> table;
            float4 One(int2 n) { float4 c = pixels[n]; if (keep == 1) c = Ink.Straight(c); return c; }
            float4 Tap(float2 p) { float2 f = p - 0.5f, i = Hlsl.Floor(f + 1e-4f); f = Hlsl.Max(f - i, new float2(0, 0)); int2 n = (int2)i; return Hlsl.Lerp(Hlsl.Lerp(One(n), One(n + new int2(1, 0)), f.X), Hlsl.Lerp(One(n + new int2(0, 1)), One(n + new int2(1, 1)), f.X), f.Y); }
            public float4 Execute()
            {
                float4 place = D2D.GetInputCoordinate(0), sum = new float4(0, 0, 0, 0);
                float2 at = place.XY / place.ZW;
                for (int y = 0; y < size.Y; y++) for (int x = 0; x < size.X; x++) sum += table[x + y * size.X, 0].X * Tap(at + where_ - new float2(x, y) * along);
                sum = sum / by + more;
                if (keep == 1) sum.W = pixels[(int2)Hlsl.Floor(at)].W;
                if (clamp == 1) sum = Hlsl.Saturate(sum);
                return keep == 1 ? Ink.Times(sum) : sum;
            }
        }
        // What sets a pixel apart from its surroundings, once more. (least: as far as it hardly counts)
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Sharper(float much, float least) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float4 c = Ink.Straight(D2D.GetInput(0));
                float d = Hlsl.Dot(c.XYZ - Ink.Straight(D2D.GetInput(1)).XYZ, new float3(0.3f, 0.59f, 0.11f));
                if (least > 0) d *= Hlsl.Saturate(Hlsl.Abs(d) / least);
                return Ink.Times(new float4(Hlsl.Saturate(c.XYZ + much * d), c.W));
            }
        }
        // How steep a picture is, at each place. (long way round: 2 for Sobel, 1 for Prewitt)
        [D2DInputCount(2)] [D2DInputComplex(0)] [D2DInputSimple(1)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Steep(float middle, float strong, int over, int straight) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(2)] readonly D2D1ResourceTexture2D<float4> pixels;
            float3 At(int2 n) { return Ink.Straight(pixels[n]).XYZ; }
            public float4 Execute()
            {
                float4 place = D2D.GetInputCoordinate(0), c = D2D.GetInput(1);
                int2 n = (int2)Hlsl.Floor(place.XY / place.ZW);
                float3 a = At(n + new int2(-1, -1)), b = At(n + new int2(0, -1)), d = At(n + new int2(1, -1)), e = At(n + new int2(-1, 0)), f = At(n + new int2(1, 0)), g = At(n + new int2(-1, 1)), h = At(n + new int2(0, 1)), i = At(n + new int2(1, 1));
                float3 x = d + middle * f + i - a - middle * e - g, y = g + middle * h + i - a - middle * b - d, s = Hlsl.Saturate((x * x + y * y) * strong);
                float4 v = Ink.Straight(c);
                return Ink.Times(new float4(over == 1 ? Hlsl.Saturate(v.XYZ - s) : s, v.W));
            }
        }
        // Light on a picture that is as high as its alpha says. (kind: 0 from far away, 1 from a point, 2 from a lamp; shine 0: no reflections; grey 1: as high as it is light)
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Light(int kind, int shine, int grey, float3 from, float3 to, float focus, float cone, float dark, float high, float strong, float sharp, float3 color, float2 unit, float4 box) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            float High(float2 p, float2 first)
            {
                float2 q = Hlsl.Clamp(p, box.XY + 0.5f, box.ZW - 0.5f) - first - 0.5f, i = Hlsl.Floor(q + 1e-4f), f = Hlsl.Max(q - i, new float2(0, 0));
                int2 n = (int2)i;
                return Hlsl.Lerp(Hlsl.Lerp(One(n), One(n + new int2(1, 0)), f.X), Hlsl.Lerp(One(n + new int2(0, 1)), One(n + new int2(1, 1)), f.X), f.Y);
            }
            float One(int2 n) { float4 c = pixels[n]; return grey == 1 ? Hlsl.Dot(Ink.Straight(c).XYZ, new float3(0.3f, 0.59f, 0.11f)) : c.W; }
            public float4 Execute()
            {
                float2 at = D2D.GetScenePosition().XY, x = new float2(unit.X, 0), y = new float2(0, unit.Y);
                float4 place = D2D.GetInputCoordinate(0);
                float2 first = Hlsl.Round(at - place.XY / place.ZW);
                // (at the edges only with what there is, as SVG has it)
                float l = at.X - unit.X > box.X ? 1f : 0f, r = at.X + unit.X < box.Z ? 1f : 0f, t = at.Y - unit.Y > box.Y ? 1f : 0f, u = at.Y + unit.Y < box.W ? 1f : 0f;
                float2 x0 = x * l, x1 = x * r, y0 = y * t, y1 = y * u;
                float a = High(at - x0 - y0, first), b = High(at - y0, first), c = High(at + x1 - y0, first), d = High(at - x0, first), e = High(at + x1, first), f = High(at - x0 + y1, first), g = High(at + y1, first), h = High(at + x1 + y1, first);
                float nx = (t * c + 2 * e + u * h - t * a - 2 * d - u * f) / (t + 2 + u) * 2 / Hlsl.Max(l + r, 1), ny = (l * f + 2 * g + r * h - l * a - 2 * b - r * c) / (l + 2 + r) * 2 / Hlsl.Max(t + u, 1);
                float3 normal = Hlsl.Normalize(new float3(-high * nx, -high * ny, 1));
                float3 here = new float3(at, high * High(at, first)), light = kind == 0 ? from : Hlsl.Normalize(from - here);
                float much = 1;
                if (kind == 2) { float3 s = Hlsl.Normalize(to - from); float m = -Hlsl.Dot(light, s); much = m <= 0 ? 0 : Hlsl.Pow(m, focus) * Hlsl.Saturate((m - dark) / Hlsl.Max(cone - dark, 1e-6f)); }
                float v;
                if (shine == 1) { float3 half = Hlsl.Normalize(light + new float3(0, 0, 1)); v = strong * Hlsl.Pow(Hlsl.Max(Hlsl.Dot(normal, half), 0), sharp); }
                else v = strong * Hlsl.Max(Hlsl.Dot(normal, light), 0);
                float3 k = v * much * color;
                if (shine == 1) { k = Hlsl.Saturate(k); float w = Hlsl.Max(k.X, Hlsl.Max(k.Y, k.Z)); return new float4(k * w, w); }
                return new float4(Hlsl.Saturate(k), 1);
            }
        }
        // Each pixel from as far away as the other picture says. (x and y: which of its colours)
        [D2DInputCount(2)] [D2DInputComplex(0)] [D2DInputSimple(1)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Displaced(float far, int x, int y) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(2)] readonly D2D1ResourceTexture2D<float4> pixels;
            static float Of(float4 c, int n) { return n == 0 ? c.X : n == 1 ? c.Y : n == 2 ? c.Z : c.W; }
            public float4 Execute()
            {
                float4 place = D2D.GetInputCoordinate(0), map = D2D.GetInput(1);
                float2 p = place.XY / place.ZW + far * (new float2(Of(map, x), Of(map, y)) - 0.5f) - 0.5f, i = Hlsl.Floor(p), f = p - i;
                int2 n = (int2)i;
                return Hlsl.Lerp(Hlsl.Lerp(pixels[n], pixels[n + new int2(1, 0)], f.X), Hlsl.Lerp(pixels[n + new int2(0, 1)], pixels[n + new int2(1, 1)], f.X), f.Y);
            }
        }
        // Clouds: the noise of Ken Perlin as SVG describes it. (table: which one comes after which, and below it the four times two slopes)
        [D2DInputCount(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Clouds(float2 often, int layers, int sum, int stitched, float2 size) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(0)] readonly D2D1ResourceTexture2D<float4> table;
            int Next(int i) { return (int)table[i, 0].X; }
            float Slope(int i, int c, float2 r) { return r.X * table[i, 1 + 2 * c].X + r.Y * table[i, 2 + 2 * c].X; }
            float One(int color, float2 at, float2 wrap, float2 last)
            {
                float2 t = at + 4096, b = Hlsl.Floor(t), r0 = t - b, r1 = r0 - 1, b1 = b + 1;
                if (stitched == 1) { b -= Hlsl.Step(last, b) * wrap; b1 -= Hlsl.Step(last, b1) * wrap; }
                int2 n0 = (int2)b & 255, n1 = (int2)b1 & 255;
                int i = Next(n0.X), j = Next(n1.X), b00 = Next(i + n0.Y), b10 = Next(j + n0.Y), b01 = Next(i + n1.Y), b11 = Next(j + n1.Y);
                float2 s = r0 * r0 * (3 - 2 * r0);
                float a = Hlsl.Lerp(Slope(b00, color, r0), Slope(b10, color, new float2(r1.X, r0.Y)), s.X), d = Hlsl.Lerp(Slope(b01, color, new float2(r0.X, r1.Y)), Slope(b11, color, r1), s.X);
                return Hlsl.Lerp(a, d, s.Y);
            }
            public float4 Execute()
            {
                float2 p = (D2D.GetScenePosition().XY - 0.5f) * often, wrap = size * often, last = wrap + 4096;
                float4 v = new float4(0, 0, 0, 0);
                float k = 1;
                for (int i = 0; i < layers; i++)
                {
                    float4 n = new float4(One(0, p, wrap, last), One(1, p, wrap, last), One(2, p, wrap, last), One(3, p, wrap, last));
                    v += (sum == 1 ? n : Hlsl.Abs(n)) / k;
                    p *= 2; k *= 2; wrap *= 2; last = 2 * last - 4096;
                }
                if (sum == 1) v = (v + 1) / 2;
                return Ink.Times(Hlsl.Saturate(v));
            }
        }
        // Brightness and colour from two pictures, as photos have them.
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Photo : ID2D1PixelShader
        {
            public float4 Execute() { float y = D2D.GetInput(0).X; float2 c = D2D.GetInput(1).XY - 0.5f; return Hlsl.Saturate(new float4(y + 1.402f * c.Y, y - 0.344136f * c.X - 0.714136f * c.Y, y + 1.772f * c.X, 1)); }
        }
        // Dark (or of another colour) towards the edges.
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Shaded(float4 color, float wide, float strong, float4 box) : ID2D1PixelShader
        {
            public float4 Execute()
            {
                float2 half = (box.ZW - box.XY) / 2, p = Hlsl.Abs(D2D.GetScenePosition().XY - box.XY - half);
                float w = Hlsl.Max(wide * Hlsl.Min(half.X, half.Y), 1e-3f), u = Hlsl.Saturate(Hlsl.Length(Hlsl.Max(p - half + w, new float2(0, 0))) / w - 0.75f * (1 - strong));
                float4 c = D2D.GetInput(0);
                return Hlsl.Lerp(c, color, u * u * (3 - 2 * u));
            }
        }
        // Colours of one space in another: as light by a curve, mixed, and back by a curve. (by: 1 when the curves are in the table instead: three rows
        // from 0 to 1, and three the other way round by the square root of the light)
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Managed(int by, int straight, float4 a, float3 b, float4 c, float3 d, float3 r, float3 g, float3 blue) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> table;
            float Of(float v, int row, int most) { float at = Hlsl.Saturate(v) * most; int i = (int)Hlsl.Min(Hlsl.Floor(at), most - 1); return Hlsl.Lerp(table[i, row].X, table[i + 1, row].X, at - i); }
            static float Light(float v, float4 a, float3 b) { float x = Hlsl.Abs(v); return Hlsl.Sign(v) * (x >= b.X ? (a.X == 1 ? a.Y * x + a.Z : Hlsl.Pow(Hlsl.Max(a.Y * x + a.Z, 0), a.X)) + b.Y : a.W * x + b.Z); }
            static float Back(float l, float4 a, float3 b) { float x = Hlsl.Abs(l), from = b.X <= 0 ? 0 : a.W * b.X + b.Z; return Hlsl.Sign(l) * (x < from ? (a.W == 0 ? 0 : (x - b.Z) / a.W) : ((a.X == 1 ? x - b.Y : Hlsl.Pow(Hlsl.Max(x - b.Y, 0), 1 / a.X)) - a.Z) / a.Y); }
            public float4 Execute()
            {
                float4 v = D2D.GetInput(0);
                if (straight == 0) v = Ink.Straight(v);
                v.XYZ = Hlsl.Saturate(v.XYZ);       // (as Direct2D does it)
                float3 l = by == 1 ? new float3(Of(v.X, 0, 4095), Of(v.Y, 1, 4095), Of(v.Z, 2, 4095)) : new float3(Light(v.X, a, b), Light(v.Y, a, b), Light(v.Z, a, b));
                float3 m = new float3(Hlsl.Dot(r, l), Hlsl.Dot(g, l), Hlsl.Dot(blue, l)), s = Hlsl.Sqrt(Hlsl.Max(m, new float3(0, 0, 0)));
                v.XYZ = by == 1 ? new float3(Of(s.X, 3, 4095), Of(s.Y, 4, 4095), Of(s.Z, 5, 4095)) : Hlsl.Saturate(new float3(Back(m.X, c, d), Back(m.Y, c, d), Back(m.Z, c, d)));
                return straight == 0 ? Ink.Times(v) : v;
            }
        }
        // Brighter shadows, darker lights: each pixel by how light its surroundings are. (curve: how many times as light a pixel gets, from black to white)
        [D2DInputCount(2)] [D2DInputSimple(0)] [D2DInputSimple(1)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Toned(float clear, int count) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(2)] readonly D2D1ResourceTexture2D<float4> curve;
            public float4 Execute()
            {
                float4 c = Ink.Straight(D2D.GetInput(0));
                float here = Ink.Grey(c.XYZ), around = Ink.Grey(Ink.Straight(D2D.GetInput(1)).XYZ), at = Hlsl.Saturate((here + around) / 2) * (count - 1);
                int i = (int)Hlsl.Min(Hlsl.Floor(at), count - 2);
                c.XYZ = c.XYZ * Hlsl.Lerp(curve[i, 0].X, curve[i + 1, 0].X, at - i) + clear * (here - around);
                return Ink.Times(Hlsl.Saturate(c));
            }
        }
        // HDR pictures on a screen that can't be that bright, after ITU-R BT.2390. (Numbers times 80 are candela per square metre.)
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Dimmed(float most, float may) : ID2D1PixelShader
        {
            static float Pq(float l) { float p = Hlsl.Pow(Hlsl.Saturate(l / 10000), 0.1593017578125f); return Hlsl.Pow((0.8359375f + 18.8515625f * p) / (1 + 18.6875f * p), 78.84375f); }
            static float Nits(float v) { float p = Hlsl.Pow(Hlsl.Saturate(v), 1 / 78.84375f); return 10000 * Hlsl.Pow(Hlsl.Max(p - 0.8359375f, 0) / (18.8515625f - 18.6875f * p), 1 / 0.1593017578125f); }
            public float4 Execute()
            {
                float4 c = Ink.Straight(D2D.GetInput(0));
                float top = Hlsl.Max(Hlsl.Max(c.X, Hlsl.Max(c.Y, c.Z)), 0) * 80;
                if (top <= 0 || may >= most) return Ink.Times(c);
                float all = Pq(most), e = Hlsl.Min(Pq(top) / all, 1), to = Pq(may) / all, knee = 1.5f * to - 0.5f;
                if (e > knee) { float t = (e - knee) / Hlsl.Max(1 - knee, 1e-5f); e = (2 * t * t * t - 3 * t * t + 1) * knee + (t * t * t - 2 * t * t + t) * (1 - knee) + (-2 * t * t * t + 3 * t * t) * to; }
                c.XYZ *= Nits(e * all) / top;
                return Ink.Times(c);
            }
        }
        // Colours from a cube of them.
        [D2DInputCount(1)] [D2DInputSimple(0)] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Cube(float3 size, int straight) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture3D<float4> cube;
            float3 At(float3 p) { int3 i = (int3)p; return cube[i.X, i.Y, i.Z].XYZ; }
            public float4 Execute()
            {
                float4 c = D2D.GetInput(0);
                if (straight == 1) c = Ink.Straight(c);
                // (blue changes fastest in such a table, red slowest)
                float3 p = Hlsl.Saturate(c.ZYX) * (size - 1), i = Hlsl.Min(Hlsl.Floor(p), Hlsl.Max(size - 2, new float3(0, 0, 0))), f = p - i, n = Hlsl.Min(i + 1, size - 1);
                float3 a = Hlsl.Lerp(Hlsl.Lerp(At(i), At(new float3(n.X, i.YZ)), f.X), Hlsl.Lerp(At(new float3(i.X, n.Y, i.Z)), At(new float3(n.XY, i.Z)), f.X), f.Y);
                float3 b = Hlsl.Lerp(Hlsl.Lerp(At(new float3(i.XY, n.Z)), At(new float3(n.X, i.Y, n.Z)), f.X), Hlsl.Lerp(At(new float3(i.X, n.YZ)), At(n), f.X), f.Y);
                c.XYZ = Hlsl.Lerp(a, b, f.Z);
                return straight == 1 ? Ink.Times(c) : c;
            }
        }
        // The least or the most of the pixels beside it.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Extreme(int2 along, int from, int to, int most) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            public float4 Execute()
            {
                float4 place = D2D.GetInputCoordinate(0);
                int2 at = (int2)Hlsl.Floor(place.XY / place.ZW);
                float4 c = pixels[at + from * along];
                for (int i = from + 1; i <= to; i++) { float4 v = pixels[at + i * along]; c = most == 1 ? Hlsl.Max(c, v) : Hlsl.Min(c, v); }
                return c;
            }
        }

        // A picture somewhere else, larger or smaller: what lies at the place that each pixel comes from.
        // how: 0 the nearest pixel, 1 between four, 2 between sixteen, 3 four times between four, 4 several times along the direction in which most falls together, 5 between all that fall together (the sharper, the larger "sharp"), 6 their mean.
        // edges: 0 the last pixels go on, 1 from the other side, 2 as in a mirror, 3 nothing. border: 2 cut off exactly where the box ends, 3 the pixels whose middle is in it.
        [D2DInputCount(1)] [D2DInputComplex(0)] [D2DRequiresScenePosition] [D2DShaderProfile(D2D1ShaderProfile.PixelShader50)] [D2DGeneratedPixelShaderDescriptor]
        internal readonly partial struct Spread(int how, int edgeX, int edgeY, int border, float4 box, float3 a, float3 b, float3 c, float2 shrunk, float opacity, float sharp, float smooth) : ID2D1PixelShader
        {
            [D2DResourceTextureIndex(1)] readonly D2D1ResourceTexture2D<float4> pixels;
            static float One(float q, float from, float to, int edge)
            {
                float size = to - from;
                if (edge == 0) return Hlsl.Clamp(q, from + 0.5f, Hlsl.Max(to - 0.5f, from + 0.5f));
                if (edge == 1) return q - size * Hlsl.Floor((q - from) / size);
                if (edge == 2) { float m = q - from; m -= 2 * size * Hlsl.Floor(m / (2 * size)); return Hlsl.Min(m, 2 * size - m) + from; }
                return q;
            }
            float4 Pick(float2 pixel, float2 first)
            {
                float2 q = new float2(One(pixel.X + 0.5f, box.X, box.Z, edgeX), One(pixel.Y + 0.5f, box.Y, box.W, edgeY));
                float there = (edgeX != 3 || (q.X > box.X && q.X < box.Z)) && (edgeY != 3 || (q.Y > box.Y && q.Y < box.W)) ? 1f : 0f;
                return pixels[(int2)Hlsl.Floor(q - first)] * there;
            }
            float4 Between(float2 p, float2 first)
            {
                float2 i = Hlsl.Floor(p - 0.5f), f = p - 0.5f - i;
                return Hlsl.Lerp(Hlsl.Lerp(Pick(i, first), Pick(i + new float2(1, 0), first), f.X), Hlsl.Lerp(Pick(i + new float2(0, 1), first), Pick(i + new float2(1, 1), first), f.X), f.Y);
            }
            float Weight(float t)
            {
                t = Hlsl.Abs(t);
                if (how == 6) return Hlsl.Max(0, 1 - t);
                float s = smooth, k = sharp;
                if (t < 1) return ((12 - 9 * s - 6 * k) * t * t * t + (-18 + 12 * s + 6 * k) * t * t + (6 - 2 * s)) / 6;
                if (t < 2) return ((-s - 6 * k) * t * t * t + (6 * s + 30 * k) * t * t + (-12 * s - 48 * k) * t + (8 * s + 24 * k)) / 6;
                return 0;
            }
            float3 From(float2 to) { float3 at = new float3(to, 1); float w = Hlsl.Dot(c, at); return new float3(Hlsl.Dot(a, at) / w, Hlsl.Dot(b, at) / w, w); }
            public float4 Execute()
            {
                float2 at = D2D.GetScenePosition().XY;
                float4 place = D2D.GetInputCoordinate(0);
                float2 first = Hlsl.Round(at - place.XY / place.ZW);
                float3 from = From(at);
                float2 p = from.XY;
                if (from.Z <= 0) return new float4(0, 0, 0, 0);
                if (border == 3 && (p.X < box.X || p.X >= box.Z || p.Y < box.Y || p.Y >= box.W)) return new float4(0, 0, 0, 0);
                float4 sum = new float4(0, 0, 0, 0);
                if (how == 0) sum = Pick(Hlsl.Floor(p + 1e-4f), first);
                else if (how == 1) sum = Between(p, first);
                else if (how == 3)
                {
                    for (int i = 0; i < 4; i++)
                    {
                        float2 o = i == 0 ? new float2(-0.125f, -0.375f) : i == 1 ? new float2(0.375f, -0.125f) : i == 2 ? new float2(-0.375f, 0.125f) : new float2(0.125f, 0.375f);
                        sum += Between(From(at + o).XY, first) / 4;
                    }
                }
                else if (how == 4)
                {
                    // (the card can do this itself, but some do it only when they feel like it)
                    float2 dx = From(at + new float2(0.5f, 0)).XY - From(at - new float2(0.5f, 0)).XY, dy = From(at + new float2(0, 0.5f)).XY - From(at - new float2(0, 0.5f)).XY;
                    float x = Hlsl.Length(dx), y = Hlsl.Length(dy);
                    int n = (int)Hlsl.Clamp(Hlsl.Ceil(Hlsl.Max(x, y) / Hlsl.Max(Hlsl.Max(Hlsl.Min(x, y), 1), 1e-6f) - 0.001f), 1, 16);
                    for (int i = 0; i < n; i++) sum += Between(p + ((i + 0.5f) / n - 0.5f) * (x > y ? dx : dy), first) / n;
                }
                else
                {
                    float2 s = how >= 5 ? Hlsl.Clamp(shrunk, 1, 16) : new float2(1, 1);
                    float r = how == 6 ? 1 : 2, all = 0;
                    float2 lo = Hlsl.Floor(p - 0.5f - r * s) + 1, hi = Hlsl.Ceil(p - 0.5f + r * s) - 1;
                    int ny = (int)(hi.Y - lo.Y), nx = (int)(hi.X - lo.X);
                    for (int y = 0; y <= ny; y++)
                    {
                        float v = Weight((lo.Y + y + 0.5f - p.Y) / s.Y);
                        for (int x = 0; x <= nx; x++) { float u = v * Weight((lo.X + x + 0.5f - p.X) / s.X); sum += u * Pick(new float2(lo.X + x, lo.Y + y), first); all += u; }
                    }
                    sum /= Hlsl.Abs(all) < 1e-6f ? 1f : all;
                }
                if (border == 2)
                {
                    float2 half = Hlsl.Max(shrunk, new float2(1e-4f, 1e-4f)) / 2, cover = Hlsl.Saturate((Hlsl.Min(p + half, box.ZW) - Hlsl.Max(p - half, box.XY)) / (2 * half));
                    sum *= cover.X * cover.Y;
                }
                return sum * opacity;
            }
        }
    }
}
