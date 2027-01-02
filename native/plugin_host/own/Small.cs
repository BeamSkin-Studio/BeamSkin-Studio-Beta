using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    public partial struct StrokeStyleProperties
    {
        public const CapStyle DefaultStartCap = CapStyle.Flat, DefaultEndCap = CapStyle.Flat, DefaultDashCap = CapStyle.Flat;
        public const LineJoin DefaultLineJoin = LineJoin.Miter;
        public const float DefaultMiterLimit = 10, DefaultDashOffset = 0;
        public const DashStyle DefaultDashStyle = DashStyle.Solid;
        public const StrokeTransformType DefaultTransformType = StrokeTransformType.Normal;
        public static StrokeStyleProperties Default => new(DefaultStartCap, DefaultEndCap, DefaultDashCap, DefaultLineJoin, DefaultMiterLimit, DefaultDashStyle, DefaultDashOffset, DefaultTransformType);
    }
}

// SVG pictures, which Direct2D draws itself.
namespace PaintDotNet.Direct2D1
{
    public unsafe partial interface ISvgDocument : IDirect2DResource { SizeFloat ViewportSize { get; set; } }
    public unsafe partial interface IDeviceContext
    {
        ISvgDocument CreateSvgDocument(Stream inputXmlStream, SizeFloat viewportSize) => throw Lack.Of("IDeviceContext.CreateSvgDocument");
        void DrawSvgDocument(ISvgDocument svgDocument) => throw Lack.Of("IDeviceContext.DrawSvgDocument");
    }
    sealed unsafe class SvgDocument : Resource, ISvgDocument
    {
        internal SvgDocument(void* p, SizeFloat size) : base(p) => _size = size;
        SizeFloat _size;
        public SizeFloat ViewportSize { get => _size; set { Raw.Check(((delegate* unmanaged[Stdcall]<void*, SizeFloat, int>)Raw.F(P, 4))(P, value)); _size = value; } }
    }
    sealed unsafe partial class WindowsContext
    {
        static readonly Guid Context5 = new("7836d248-68cc-4df6-b9e8-de991bf62eb7");
        const int CreateSvg = 115, DrawSvg = 116;
        [DllImport("shlwapi.dll")] static extern void* SHCreateMemStream(byte* data, uint size);
        public ISvgDocument CreateSvgDocument(Stream input, SizeFloat size)
        {
            byte[] all = null;
            if (input != null) { using var into = new MemoryStream(); input.CopyTo(into); all = into.ToArray(); }
            void* newer = Raw.As(P, Context5), from = null, made;
            if (newer == null) throw new NotSupportedException("This Windows can't draw SVG");
            try
            {
                if (all != null) fixed (byte* data = all) from = SHCreateMemStream(data, (uint)all.Length);
                Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, SizeFloat, void**, int>)Raw.F(newer, CreateSvg))(newer, from, size, &made));
                return new SvgDocument(made, size);
            }
            finally { Raw.Release(from); Raw.Release(newer); }
        }
        public void DrawSvgDocument(ISvgDocument svg)
        {
            var newer = Raw.As(P, Context5);
            try { ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(newer, DrawSvg))(newer, ((SvgDocument)svg).P); } finally { Raw.Release(newer); }
        }
    }
}

namespace PaintDotNet.Rendering
{
    // The blend modes of layers, each as a class of its own.
    public static class CompositionOps
    {
        public interface IBlend { }
        sealed class Weaker : CompositionOp
        {
            readonly UserBlendOp _of, _it;
            public Weaker(UserBlendOp of, int opacity) { _of = of; _it = of.CreateWithOpacity(opacity); }
            public override CompositionOp CreateWithOpacity(int opacity) => new Weaker(_of, opacity);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Additive : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.AdditiveBlendOp();
            public static Additive Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class ColorBurn : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.ColorBurnBlendOp();
            public static ColorBurn Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class ColorDodge : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.ColorDodgeBlendOp();
            public static ColorDodge Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Darken : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.DarkenBlendOp();
            public static Darken Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Difference : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.DifferenceBlendOp();
            public static Difference Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Glow : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.GlowBlendOp();
            public static Glow Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Lighten : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.LightenBlendOp();
            public static Lighten Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Multiply : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.MultiplyBlendOp();
            public static Multiply Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Negation : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.NegationBlendOp();
            public static Negation Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Normal : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.NormalBlendOp();
            public static Normal Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Overlay : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.OverlayBlendOp();
            public static Overlay Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Reflect : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.ReflectBlendOp();
            public static Reflect Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Screen : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.ScreenBlendOp();
            public static Screen Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
        public sealed class Xor : CompositionOp, IBlend
        {
            static readonly UserBlendOp _it = new UserBlendOps.XorBlendOp();
            public static Xor Static { get; } = new();
            public static CompositionOp Create(int opacity) => new Weaker(_it, opacity);
            public override CompositionOp CreateWithOpacity(int opacity) => Create(opacity);
            public static ColorBgra ApplyStatic(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override ColorBgra Apply(ColorBgra dst, ColorBgra src) => _it.Apply(dst, src);
            public override unsafe void Apply(ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(dst, src, length);
            public override unsafe void Apply(ColorBgra* output, ColorBgra* dst, ColorBgra* src, int length) => _it.Apply(output, dst, src, length);
        }
    }
}
