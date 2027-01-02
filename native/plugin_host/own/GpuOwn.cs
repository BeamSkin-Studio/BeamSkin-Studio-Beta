// Effects for the graphics card without Windows' own Direct2D. Plugins run with Wine on Linux, and Wine has hardly anything of Direct2D's
// effects, its layers or its shapes; what it does have is Direct3D 11. So all of it is done here with that: a picture that is made of others is
// a chain of steps (Step), each of them a small program for the card, and only the part that is asked for is worked out.
// On Windows nothing of this is used, except with SKIN_MAKER_OWN_GPU=1 (to compare both).
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Threading;
using ComputeSharp.D2D1;
using ComputeSharp.D2D1.Descriptors;
using ComputeSharp.D2D1.Interop;
using PaintDotNet.Dxgi;
using PaintDotNet.Rendering;

namespace PaintDotNet.Direct2D1
{
    static unsafe class Own
    {
        [DllImport("ntdll.dll")] static extern byte* wine_get_version();
        static bool Wine() { try { return wine_get_version() != null; } catch (EntryPointNotFoundException) { return false; } }
        // (kinds of pixels that Paint.NET has no names for)
        public const DxgiFormat R32F = (DxgiFormat)41, R16F = (DxgiFormat)54, R16 = (DxgiFormat)56, R8 = (DxgiFormat)61;
        public static readonly bool On = Environment.GetEnvironmentVariable("SKIN_MAKER_OWN_GPU") switch { "1" => true, "0" => false, _ => Wine() };
    }

    // A part of the plane that pictures lie on, in whole pixels. (All: without an end.)
    readonly record struct Area(long L, long T, long R, long B)
    {
        public const long Far = 1L << 30;
        public static readonly Area All = new(-Far, -Far, Far, Far), None = default;
        public bool Empty => R <= L || B <= T;
        public long W => R - L;
        public long H => B - T;
        static long Side(long v) => Math.Clamp(v, -Far, Far);
        public Area And(Area o) { var a = new Area(Math.Max(L, o.L), Math.Max(T, o.T), Math.Min(R, o.R), Math.Min(B, o.B)); return a.Empty ? None : a; }
        public Area Or(Area o) => Empty ? o : o.Empty ? this : new(Math.Min(L, o.L), Math.Min(T, o.T), Math.Max(R, o.R), Math.Max(B, o.B));
        public Area Grow(long x, long y) => Empty ? None : new(L <= -Far ? L : Side(L - x), T <= -Far ? T : Side(T - y), R >= Far ? R : Side(R + x), B >= Far ? B : Side(B + y));
        public Area Moved(long x, long y) => Empty ? None : new(L <= -Far ? L : Side(L + x), T <= -Far ? T : Side(T + y), R >= Far ? R : Side(R + x), B >= Far ? B : Side(B + y));
        public bool Has(Area o) => o.Empty || L <= o.L && T <= o.T && R >= o.R && B >= o.B;
        static long Whole(double v) => double.IsNaN(v) ? 0 : (long)Math.Clamp(v, -Far, Far);
        public static Area Around(double l, double t, double r, double b) { var a = new Area(Whole(Math.Floor(l + 1e-4)), Whole(Math.Floor(t + 1e-4)), Whole(Math.Ceiling(r - 1e-4)), Whole(Math.Ceiling(b - 1e-4))); return a.Empty ? None : a; }
        public static Area Around(EdgesF r) => Around(r.Left, r.Top, r.Right, r.Bottom);
        public static Area Around(RectFloat r) => Around(new EdgesF(r));
        public EdgesF Edges => Empty ? default : new() { Left = L <= -Far ? float.NegativeInfinity : L, Top = T <= -Far ? float.NegativeInfinity : T, Right = R >= Far ? float.PositiveInfinity : R, Bottom = B >= Far ? float.PositiveInfinity : B };
        public RectFloat Rect => Empty ? default : new(L, T, R - L, B - T);
        public float4 Numbers => new(L, T, R, B);
        // what lies around this when it is turned, stretched or moved
        public Area Through(in Matrix3x2Float m)
        {
            if (Empty || L <= -Far || T <= -Far || R >= Far || B >= Far) return Empty ? None : All;
            return Around(Bounds(new RectFloat(L, T, R - L, B - T), m));
        }
        public static EdgesF Bounds(RectFloat r, in Matrix3x2Float m)
        {
            var e = new EdgesF { Left = float.MaxValue, Top = float.MaxValue, Right = float.MinValue, Bottom = float.MinValue };
            for (int i = 0; i < 4; i++)
            {
                float x = r.X + (i & 1) * r.Width, y = r.Y + (i >> 1) * r.Height, u = x * m.M11 + y * m.M21 + m.OffsetX, v = x * m.M12 + y * m.M22 + m.OffsetY;
                e.Left = Math.Min(e.Left, u); e.Right = Math.Max(e.Right, u); e.Top = Math.Min(e.Top, v); e.Bottom = Math.Max(e.Bottom, v);
            }
            return e;
        }
    }

    // ------------------------------------------------------------------------------------------------ the card
    // A texture, and the two ways to look at it: to read from it, and to draw on it.
    sealed unsafe class Tex
    {
        internal void* T, S, R;
        internal int W, H;
        internal DxgiFormat F;
        internal Card Of;
        int _uses = 1;
        internal Tex Hold() { Interlocked.Increment(ref _uses); return this; }
        internal void Let() { if (Interlocked.Decrement(ref _uses) == 0) Of.Back(this); }
        internal long Bytes => (long)W * H * Card.Size(F);
        internal void Free() { var (s, r, t) = ((IntPtr)S, (IntPtr)R, (IntPtr)T); S = R = T = null; Raw.Release((void*)s); Raw.Release((void*)r); Raw.Release((void*)t); }
    }

    // A texture with what it shows: which part of the plane, and where its first pixel lies there.
    sealed class Seen
    {
        internal readonly Tex Tex;
        internal readonly Area Area;
        internal readonly long X, Y;
        internal Seen(Tex tex, Area area, long x, long y) { Tex = tex; Area = area; X = x; Y = y; }
        internal Seen Moved(long x, long y) => new(Tex.Hold(), Area.Moved(x, y), X + x, Y + y);
        internal Seen Part(Area part) => new(Tex.Hold(), Area.And(part), X, Y);
        internal void Let() => Tex.Let();
    }

    // How something is laid on what is there. (Copy replaces everything, Instead only as far as it reaches.)
    enum Ink2 { Over, Copy, Under, In, InUnder, Out, OutUnder, Atop, AtopUnder, Xor, Plus, Least, Most, Instead }

    sealed unsafe class Card
    {
        static Card _it;
        static readonly object _lock = new();
        // (one at a time: the card's list of orders is one for all)
        internal static readonly object Gate = new();
        public static Card It { get { lock (_lock) return _it ??= new Card(); } }
        public static void Lost() { lock (_lock) _it = null; }

        [DllImport("d3d11.dll")] static extern int D3D11CreateDevice(void* adapter, int type, void* software, uint flags, int* levels, uint count, uint sdk, void** device, int* level, void** context);
        public readonly bool Real;
        readonly void* _d, _c, _corners, _flat, _places;
        readonly Dictionary<object, IntPtr> _programs = new();
        readonly Dictionary<int, IntPtr> _samplers = new();
        readonly Dictionary<Ink2, IntPtr> _inks = new();

        static class Device { public const int Buffer = 3, Texture1D = 4, Texture2D = 5, Texture3D = 6, Reader = 7, Painter = 9, Corners = 12, Pixels = 15, Blend = 20, Raster = 22, Sampler = 23, Context = 40; }
        static class Orders { public const int CornerNumbers = 7, Textures = 8, Pixels = 9, Samplers = 10, Corners = 11, Draw = 13, Map = 14, Unmap = 15, Numbers = 16, Layout = 17, Geometry = 23, Shape = 24, Targets = 33, Blend = 35, Depth = 36, Raster = 43, View = 44, Copy = 46, Update = 48, Clear = 50, Flush = 111; }

        Card()
        {
            void* d = null, c = null;
            int* levels = stackalloc int[] { 0xb100, 0xb000 };
            int level;
            Real = Environment.GetEnvironmentVariable("SKIN_MAKER_NO_GPU") != "1" && D3D11CreateDevice(null, 1, null, 0x20, levels, 2, 7, &d, &level, &c) >= 0;
            if (!Real && D3D11CreateDevice(null, 5, null, 0x20, levels, 2, 7, &d, &level, &c) < 0) throw new DllNotFoundException("d3d11.dll");        // (hosts.py knows it by this name)
            _d = d; _c = c;
            using (var s = typeof(Card).Assembly.GetManifestResourceStream("Corners"))
            {
                var code = new byte[s.Length]; s.ReadExactly(code);
                void* made;
                fixed (byte* b = code) Raw.Check(((delegate* unmanaged[Stdcall]<void*, byte*, nuint, void*, void**, int>)Raw.F(_d, Device.Corners))(_d, b, (nuint)code.Length, null, &made));
                _corners = made;
            }
            var how = stackalloc int[10] { 3, 1, 0, 0, 0, 0, 1, 0, 0, 0 };        // (filled, both sides, clipped in depth)
            void* flat;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, int*, void**, int>)Raw.F(_d, Device.Raster))(_d, how, &flat));
            _flat = flat;
            _places = Numbers(null, 9 * 16);
        }

        internal static int Size(DxgiFormat f) => f switch
        {
            DxgiFormat.R32G32B32A32_Float => 16, DxgiFormat.R16G16B16A16_Float or DxgiFormat.R16G16B16A16_UNorm => 8,
            DxgiFormat.B8G8R8A8_UNorm or DxgiFormat.R8G8B8A8_UNorm or DxgiFormat.B8G8R8X8_UNorm or DxgiFormat.R8G8B8A8_UNorm_Srgb or DxgiFormat.B8G8R8A8_UNorm_Srgb or DxgiFormat.B8G8R8X8_UNorm_Srgb or DxgiFormat.R10G10B10A2_UNorm or Own.R32F => 4, Own.R16 or Own.R16F => 2,
            DxgiFormat.A8_UNorm or Own.R8 => 1, _ => throw Lack.Of("pictures of the kind " + f),
        };

        struct Flat { public int W, H, Levels, Count; public int Format, Samples, Quality, Usage, Bind, Cpu, More; }
        struct First { public void* Data; public int Row, Slice; }
        // (usage 3 with cpu: pixels that are read back)
        Tex New(int w, int h, DxgiFormat f, int bind, int usage, int cpu, void* data, int row)
        {
            var d = new Flat { W = w, H = h, Levels = 1, Count = 1, Format = (int)f, Samples = 1, Usage = usage, Bind = bind, Cpu = cpu };
            var first = new First { Data = data, Row = row };
            void* t, s = null, r = null;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Flat*, First*, void**, int>)Raw.F(_d, Device.Texture2D))(_d, &d, data == null ? null : &first, &t));
            try
            {
                if ((bind & 8) != 0) Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, void*, void**, int>)Raw.F(_d, Device.Reader))(_d, t, null, &s));
                if ((bind & 32) != 0) Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, void*, void**, int>)Raw.F(_d, Device.Painter))(_d, t, null, &r));
            }
            catch { Raw.Release(s); Raw.Release(t); throw; }
            return new Tex { T = t, S = s, R = r, W = w, H = h, F = f, Of = this };
        }

        // ---- textures that were used before are taken again: the parts of a picture are all equally large
        readonly Dictionary<(int, int, DxgiFormat), Stack<Tex>> _free = new();
        long _idle;
        const long Most = 768L << 20;
        internal Tex Canvas(long w, long h, DxgiFormat f)
        {
            if (w > 16384 || h > 16384) throw new Direct2D1Exception($"{w} x {h} pixels are more than a graphics card can take at once.", unchecked((int)0x8007000E));
            lock (_free) if (_free.TryGetValue(((int)w, (int)h, f), out var all) && all.Count > 0) { var t = all.Pop(); _idle -= t.Bytes; return t.Hold(); }
            try { return New((int)w, (int)h, f, 8 | 32, 0, 0, null, 0); }
            catch (Direct2D1Exception) when (_idle > 0) { Empty(); return New((int)w, (int)h, f, 8 | 32, 0, 0, null, 0); }
        }
        internal void Back(Tex t)
        {
            lock (_free)
                if (t.R != null && _idle + t.Bytes <= Most && t.Bytes > 0)
                {
                    if (!_free.TryGetValue((t.W, t.H, t.F), out var all)) _free[(t.W, t.H, t.F)] = all = new();
                    all.Push(t); _idle += t.Bytes;
                    return;
                }
            t.Free();
        }
        void Empty() { lock (_free) { foreach (var all in _free.Values) foreach (var t in all) t.Free(); _free.Clear(); _idle = 0; } }

        // What a program looks things up in.
        internal Tex Table(int w, int h, DxgiFormat f, void* data, int row) => New(w, h, f, 8, 0, 0, data, row);
        struct Line { public int W, Levels, Count, Format, Usage, Bind, Cpu, More; }
        struct Block { public int W, H, D, Levels, Format, Usage, Bind, Cpu, More; }
        internal Tex Table(int dimensions, int w, int h, int d, DxgiFormat f, void* data, int row, int slice)
        {
            if (dimensions == 2) return Table(w, h, f, data, row);
            var first = new First { Data = data, Row = row, Slice = slice };
            void* t, s;
            if (dimensions == 1) { var q = new Line { W = w, Levels = 1, Count = 1, Format = (int)f, Bind = 8 }; Raw.Check(((delegate* unmanaged[Stdcall]<void*, Line*, First*, void**, int>)Raw.F(_d, Device.Texture1D))(_d, &q, data == null ? null : &first, &t)); }
            else { var q = new Block { W = w, H = h, D = d, Levels = 1, Format = (int)f, Bind = 8 }; Raw.Check(((delegate* unmanaged[Stdcall]<void*, Block*, First*, void**, int>)Raw.F(_d, Device.Texture3D))(_d, &q, data == null ? null : &first, &t)); }
            int result = ((delegate* unmanaged[Stdcall]<void*, void*, void*, void**, int>)Raw.F(_d, Device.Reader))(_d, t, null, &s);
            if (result < 0) { Raw.Release(t); Raw.Check(result); }
            return new Tex { T = t, S = s, W = w, H = dimensions == 1 ? 1 : h, F = f, Of = this };
        }

        void* Numbers(byte[] values, int size)
        {
            size = (size + 15) / 16 * 16;
            var d = stackalloc int[6] { size, 0, 4, 0, 0, 0 };
            void* made;
            var all = stackalloc byte[values == null ? 1 : size];
            if (values != null) { new Span<byte>(all, size).Clear(); values.AsSpan().CopyTo(new Span<byte>(all, size)); }
            var first = new First { Data = all };
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, int*, First*, void**, int>)Raw.F(_d, Device.Buffer))(_d, d, values == null ? null : &first, &made));
            return made;
        }

        internal void* Program(object name, Func<ReadOnlyMemory<byte>> code)
        {
            lock (_programs)
            {
                if (_programs.TryGetValue(name, out var p)) return (void*)p;
                var all = code();
                void* made;
                fixed (byte* b = all.Span) Raw.Check(((delegate* unmanaged[Stdcall]<void*, byte*, nuint, void*, void**, int>)Raw.F(_d, Device.Pixels))(_d, b, (nuint)all.Length, null, &made));
                _programs[name] = (IntPtr)made;
                return made;
            }
        }

        // How a texture is read: between its pixels (as Direct3D numbers it), and beyond its edge (1 from the other side, 2 as in a mirror, 3 the last pixels, 4 nothing).
        struct Sampler { public int Filter, X, Y, Z; public float Bias; public int Most, Compare; public float R, G, B, A, From, To; }
        void* Way(int filter, int x, int y, int z)
        {
            int key = filter * 1000 + x * 100 + y * 10 + z;
            if (_samplers.TryGetValue(key, out var p)) return (void*)p;
            var s = new Sampler { Filter = filter, X = x, Y = y, Z = z, Most = 16, Compare = 1, To = float.MaxValue };
            void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Sampler*, void**, int>)Raw.F(_d, Device.Sampler))(_d, &s, &made));
            _samplers[key] = (IntPtr)made;
            return made;
        }

        // How what is drawn and what was there come together. (1 nothing of it, 2 all, 5 and 6 by the new one's alpha or what is left, 7 and 8 by the old one's)
        struct Inks { public int Coverage, Apart, On, Src, Dst, Op, SrcA, DstA, OpA; public byte Mask; public fixed byte More[8 * 32]; }
        void* Blend(Ink2 ink)
        {
            if (ink is Ink2.Copy or Ink2.Instead) return null;
            if (_inks.TryGetValue(ink, out var p)) return (void*)p;
            var (s, d, op) = ink switch
            {
                Ink2.Over => (2, 6, 1), Ink2.Under => (8, 2, 1), Ink2.In => (7, 1, 1), Ink2.InUnder => (1, 5, 1), Ink2.Out => (8, 1, 1), Ink2.OutUnder => (1, 6, 1),
                Ink2.Atop => (7, 6, 1), Ink2.AtopUnder => (8, 5, 1), Ink2.Xor => (8, 6, 1), Ink2.Plus => (2, 2, 1), Ink2.Least => (2, 2, 4), _ => (2, 2, 5),
            };
            var b = new Inks { On = 1, Src = s, Dst = d, Op = op, SrcA = s, DstA = d, OpA = op, Mask = 15 };
            void* made;
            Raw.Check(((delegate* unmanaged[Stdcall]<void*, Inks*, void**, int>)Raw.F(_d, Device.Blend))(_d, &b, &made));
            _inks[ink] = (IntPtr)made;
            return made;
        }

        struct View { public float X, Y, W, H, Near, Far; }
        struct Box { public int L, T, F, R, B, K; }

        // Works out ``area`` with a program, onto a texture whose first pixel lies at ``x``, ``y``.
        internal void Draw(Tex to, long x, long y, Area area, void* program, byte[] numbers, Seen[] from, int[] filters, (Tex Tex, int Filter, int X, int Y, int Z)[] tables, Ink2 ink, bool twice = false)
        {
            if (area.Empty) return;
            lock (Gate)
            {
                var places = stackalloc float[36];
                places[0] = area.L; places[1] = area.T; places[2] = area.W; places[3] = area.H;
                int first = twice ? 2 * from.Length : from.Length, count = Math.Max(1, first + (tables?.Length ?? 0));
                var textures = stackalloc void*[16]; var ways = stackalloc void*[16];
                for (int i = 0; i < 16; i++) textures[i] = ways[i] = null;
                for (int i = 0; i < from.Length; i++)
                {
                    var f = from[i];
                    textures[i] = f.Tex.S; int way = filters?[i] ?? 0x15, beyond = way >> 8 == 0 ? 4 : way >> 8; ways[i] = Way(way & 255, beyond, beyond, beyond);
                    if (twice) { textures[from.Length + i] = f.Tex.S; ways[from.Length + i] = ways[i]; }
                    places[4 * i + 4] = f.X; places[4 * i + 5] = f.Y; places[4 * i + 6] = 1f / f.Tex.W; places[4 * i + 7] = 1f / f.Tex.H;
                }
                if (tables != null)
                    for (int i = 0; i < tables.Length; i++) if (tables[i].Tex != null) { int at = first + i; textures[at] = tables[i].Tex.S; ways[at] = Way(tables[i].Filter, tables[i].X, tables[i].Y, tables[i].Z); }
                ((delegate* unmanaged[Stdcall]<void*, void*, uint, Box*, void*, uint, uint, void>)Raw.F(_c, Orders.Update))(_c, _places, 0, null, places, 0, 0);
                void* given = numbers == null || numbers.Length == 0 ? null : Numbers(numbers, numbers.Length), shown = _places, target = to.R;
                var view = new View { X = area.L - x, Y = area.T - y, W = area.W, H = area.H, Far = 1 };
                ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(_c, Orders.Layout))(_c, null);
                ((delegate* unmanaged[Stdcall]<void*, int, void>)Raw.F(_c, Orders.Shape))(_c, 4);
                ((delegate* unmanaged[Stdcall]<void*, void*, void*, uint, void>)Raw.F(_c, Orders.Corners))(_c, _corners, null, 0);
                ((delegate* unmanaged[Stdcall]<void*, uint, uint, void**, void>)Raw.F(_c, Orders.CornerNumbers))(_c, 0, 1, &shown);
                ((delegate* unmanaged[Stdcall]<void*, void*, void*, uint, void>)Raw.F(_c, Orders.Geometry))(_c, null, null, 0);
                ((delegate* unmanaged[Stdcall]<void*, void*, void>)Raw.F(_c, Orders.Raster))(_c, _flat);
                ((delegate* unmanaged[Stdcall]<void*, uint, View*, void>)Raw.F(_c, Orders.View))(_c, 1, &view);
                ((delegate* unmanaged[Stdcall]<void*, uint, void**, void*, void>)Raw.F(_c, Orders.Targets))(_c, 1, &target, null);
                ((delegate* unmanaged[Stdcall]<void*, void*, float*, uint, void>)Raw.F(_c, Orders.Blend))(_c, Blend(ink), null, 0xffffffff);
                ((delegate* unmanaged[Stdcall]<void*, void*, uint, void>)Raw.F(_c, Orders.Depth))(_c, null, 0);
                ((delegate* unmanaged[Stdcall]<void*, void*, void*, uint, void>)Raw.F(_c, Orders.Pixels))(_c, program, null, 0);
                ((delegate* unmanaged[Stdcall]<void*, uint, uint, void**, void>)Raw.F(_c, Orders.Numbers))(_c, 0, 1, &given);
                ((delegate* unmanaged[Stdcall]<void*, uint, uint, void**, void>)Raw.F(_c, Orders.Textures))(_c, 0, (uint)count, textures);
                ((delegate* unmanaged[Stdcall]<void*, uint, uint, void**, void>)Raw.F(_c, Orders.Samplers))(_c, 0, (uint)count, ways);
                ((delegate* unmanaged[Stdcall]<void*, uint, uint, void>)Raw.F(_c, Orders.Draw))(_c, 3, 0);
                target = null;
                for (int i = 0; i < count; i++) textures[i] = null;
                ((delegate* unmanaged[Stdcall]<void*, uint, void**, void*, void>)Raw.F(_c, Orders.Targets))(_c, 1, &target, null);
                ((delegate* unmanaged[Stdcall]<void*, uint, uint, void**, void>)Raw.F(_c, Orders.Textures))(_c, 0, (uint)count, textures);
                Raw.Release(given);
            }
        }
        internal void Clear(Tex t, float4 color) { lock (Gate) ((delegate* unmanaged[Stdcall]<void*, void*, float4*, void>)Raw.F(_c, Orders.Clear))(_c, t.R, &color); }
        internal void Copy(Tex to, int x, int y, Tex from, int fx, int fy, int w, int h)
        {
            if (w <= 0 || h <= 0) return;
            var part = new Box { L = fx, T = fy, R = fx + w, B = fy + h, K = 1 };
            lock (Gate) ((delegate* unmanaged[Stdcall]<void*, void*, uint, uint, uint, uint, void*, uint, Box*, void>)Raw.F(_c, Orders.Copy))(_c, to.T, 0, (uint)x, (uint)y, 0, from.T, 0, &part);
        }
        internal void Write(Tex to, int x, int y, int w, int h, void* data, int row) => Write(to, x, y, 0, x + w, y + h, 1, data, row, 0);
        internal void Write(Tex to, int l, int t, int f, int r, int b, int k, void* data, int row, int slice)
        {
            if (r <= l || b <= t || k <= f) return;
            var part = new Box { L = l, T = t, F = f, R = r, B = b, K = k };
            lock (Gate) ((delegate* unmanaged[Stdcall]<void*, void*, uint, Box*, void*, uint, uint, void>)Raw.F(_c, Orders.Update))(_c, to.T, 0, &part, data, (uint)row, (uint)slice);
        }
        internal Tex Desk(int w, int h, DxgiFormat f) => New(w, h, f, 0, 3, 0x20000, null, 0);
        internal MappedRect Open(Tex desk)
        {
            First m;
            lock (Gate) Raw.Check(((delegate* unmanaged[Stdcall]<void*, void*, uint, int, uint, First*, int>)Raw.F(_c, Orders.Map))(_c, desk.T, 0, 1, 0, &m));
            return new(m.Data, m.Row);
        }
        internal void Close(Tex desk) { lock (Gate) ((delegate* unmanaged[Stdcall]<void*, void*, uint, void>)Raw.F(_c, Orders.Unmap))(_c, desk.T, 0); }
        internal void Go() { lock (Gate) ((delegate* unmanaged[Stdcall]<void*, void>)Raw.F(_c, Orders.Flush))(_c); }
    }

    // ------------------------------------------------------------------------------------------------ steps
    // Something that is there already: a picture, or what was drawn.
    interface ILeaf { Seen See(); Area Whole { get; } long Stamp { get; } }

    // One step: what it makes of other pictures.
    abstract unsafe class Step : Node
    {
        static long _last;
        internal static long Mark() => Interlocked.Increment(ref _last);
        internal readonly Node[] In;
        // (changes when the same step would make something else)
        internal long Stamp = Mark();
        // What it made for its whole picture stays for the next part that is asked for.
        internal Seen Kept;
        internal long KeptFor;
        internal static long KeptBytes;
        protected Step(params Node[] of) : base(null) { In = of; foreach (var n in of) n?.Hold(); }
        internal void Forget() { var k = Interlocked.Exchange(ref Kept, null); if (k != null) { Interlocked.Add(ref KeptBytes, -k.Tex.Bytes); k.Let(); } }
        protected override void Free() { Forget(); foreach (var n in In) n?.Let(); }
        internal virtual void Before() { }
        internal abstract Area Out(Area[] of);
        internal abstract void Need(Area want, Area[] of, Area[] need);
        internal abstract Seen Make(Area want, Seen[] from);
        // (straight onto what is drawn on, without a texture between them)
        internal virtual bool Onto(Area want, Seen[] from, Tex to, long x, long y, Ink2 ink) => false;
        internal static DxgiFormat Fine(Area a) => a.W * a.H > 1 << 26 ? DxgiFormat.R16G16B16A16_Float : DxgiFormat.R32G32B32A32_Float;
    }

    // A program of ComputeSharp.
    sealed unsafe class Run : Step
    {
        internal object Name;
        internal Func<ReadOnlyMemory<byte>> Code;
        internal byte[] Numbers;
        internal int[] Filters;
        internal (Tex Tex, int Filter, int X, int Y, int Z)[] Tables;
        // (the inputs once more, as tables: a program can read pixels of a table by their number, those of an input only by their place)
        internal bool Twice;
        internal Func<Area[], Area> Reach;
        internal Func<int, Area, Area[], Area> Wants;
        // (what it is told, when that depends on how large the pictures are)
        internal Func<Area[], byte[]> Told;
        internal Run(Node[] of) : base(of) { }
        protected override void Free() { base.Free(); if (Tables != null) foreach (var t in Tables) t.Tex?.Let(); }
        internal override Area Out(Area[] of)
        {
            if (Told != null && Told(of) is { } now && !now.AsSpan().SequenceEqual(Numbers)) { Numbers = now; Stamp = Mark(); }
            return Reach(of);
        }
        internal override void Need(Area want, Area[] of, Area[] need) { for (int i = 0; i < need.Length; i++) need[i] = Wants(i, want, of); }
        internal override Seen Make(Area want, Seen[] from)
        {
            var to = Card.It.Canvas(want.W, want.H, Fine(want));
            Onto(want, from, to, want.L, want.T, Ink2.Copy);
            return new(to, want, want.L, want.T);
        }
        internal override bool Onto(Area want, Seen[] from, Tex to, long x, long y, Ink2 ink) { Card.It.Draw(to, x, y, want, Card.It.Program(Name, Code), Numbers, from, Filters, Tables, ink, Twice); return true; }

        // ``far``: how many pixels around its own a pixel needs. (-1: what the program says itself, 0 for a simple input, all of it for others)
        internal static Run Of<T>(in T shader, int far, params Node[] of) where T : unmanaged, ID2D1PixelShader, ID2D1PixelShaderDescriptor<T> => Of(shader, far, null, of);
        internal static Run Of<T>(in T shader, int far, (Tex, int, int, int, int)[] tables, params Node[] of) where T : unmanaged, ID2D1PixelShader, ID2D1PixelShaderDescriptor<T>
        {
            var simple = Simple<T>.It;
            return new Run(of)
            {
                Name = typeof(T), Code = static () => D2D1PixelShader.LoadBytecode<T>(), Numbers = D2D1PixelShader.GetConstantBuffer(shader).ToArray(), Filters = Simple<T>.Filters, Tables = tables,
                Reach = far >= 0 ? all => Together(all, null).Grow(far, far) : all => simple.Any(s => s) ? Together(all, simple) : Area.All,
                Wants = far >= 0 ? (i, want, all) => want.Grow(far, far) : (i, want, all) => simple[i] ? want : Area.All,
            };
        }
        internal static Run Late<T>(Func<Area[], T> shader, int far, params Node[] of) where T : unmanaged, ID2D1PixelShader, ID2D1PixelShaderDescriptor<T>
        {
            var made = Of(default(T), far, of);
            made.Told = all => D2D1PixelShader.GetConstantBuffer(shader(all)).ToArray();
            return made;
        }
        static class Simple<T> where T : unmanaged, ID2D1PixelShader, ID2D1PixelShaderDescriptor<T>
        {
            internal static readonly bool[] It = T.InputTypes.ToArray().Select(t => t == D2D1PixelShaderInputType.Simple).ToArray();
            internal static readonly int[] Filters = Made();
            static int[] Made() { var all = Enumerable.Repeat(0x15, It.Length).ToArray(); foreach (var d in T.InputDescriptions.Span) all[d.Index] = (int)d.Filter; return all; }
        }
        internal static Area Together(Area[] all, bool[] which) { var sum = Area.None; for (int i = 0; i < all.Length; i++) if (which == null || which[i]) sum = sum.Or(all[i]); return sum; }
        internal Run With(Func<Area[], Area> reach = null, Func<int, Area, Area[], Area> wants = null) { Reach = reach ?? Reach; Wants = wants ?? Wants; return this; }
        internal Run ByNumber() { Twice = true; return this; }
        // (``beyond``: what lies outside, as Way() has it)
        internal Run Sampled(int filter, int beyond = 4) { Filters = Enumerable.Repeat(filter | beyond << 8, In.Length).ToArray(); return this; }
    }

    // The same picture, a whole number of pixels further.
    sealed class Shift : Step
    {
        readonly long _x, _y;
        internal Shift(Node of, long x, long y) : base(of) { _x = x; _y = y; }
        internal override Area Out(Area[] of) => of[0].Moved(_x, _y);
        internal override void Need(Area want, Area[] of, Area[] need) => need[0] = want.Moved(-_x, -_y);
        internal override Seen Make(Area want, Seen[] from) => from[0].Moved(_x, _y);
    }
    // A part of a picture, or a larger one with nothing around it.
    sealed class Cut : Step
    {
        readonly Area _part;
        internal Cut(Node of, Area part) : base(of) => _part = part;
        internal override Area Out(Area[] of) => of[0].And(_part);
        internal override void Need(Area want, Area[] of, Area[] need) => need[0] = want.And(_part);
        internal override Seen Make(Area want, Seen[] from)
        {
            var f = from[0];
            // (the texture may hold more than it may show: then only the rest is copied)
            if (want.Has(f.Area) && f.Tex.W == f.Area.W && f.Tex.H == f.Area.H) return f.Part(want);
            var a = f.Area.And(want);
            if (a.Empty) return f.Part(Area.None);
            var to = Card.It.Canvas(a.W, a.H, f.Tex.F);
            Card.It.Copy(to, 0, 0, f.Tex, (int)(a.L - f.X), (int)(a.T - f.Y), (int)a.W, (int)a.H);
            return new(to, a, a.L, a.T);
        }
    }

    // A picture only as far as another one reaches.
    sealed class Like : Step
    {
        internal Like(Node of, Node other) : base(of, other) { }
        internal override Area Out(Area[] of) => of[0].And(of[1]);
        internal override void Need(Area want, Area[] of, Area[] need) => need[0] = want;
        internal override Seen Make(Area want, Seen[] from) => from[0].Part(want);
    }

    // A texture as a picture.
    sealed unsafe class Sheet : Node, ILeaf
    {
        readonly Seen _it;
        internal Sheet(Seen it) : base(null) { _it = it; Stamp = Step.Mark(); }
        public long Stamp { get; }
        public Area Whole => _it.Area;
        public Seen See() => _it.Part(_it.Area);
        protected override void Free() => _it.Let();
    }

    // ------------------------------------------------------------------------------------------------ working a picture out
    // All steps behind a picture are looked at once: how far each reaches, then what of each is needed, and then each is done once.
    sealed class Work
    {
        sealed class Job { internal Node Of; internal Job[] In; internal Area Box, Want; internal Area[] Boxes; internal int Left; internal Seen Made; internal long Mark; internal bool Done; }
        readonly long _pass;
        readonly Dictionary<Node, Job> _jobs = new(ReferenceEqualityComparer.Instance);
        readonly List<Job> _order = new();
        // (drawing something else in between may make effects anew: these stay until this is done)
        readonly List<Node> _held = new();
        internal Work(long pass) => _pass = pass;
        internal T Done<T>(Func<Work, T> what) { try { lock (Card.Gate) return what(this); } finally { foreach (var n in _held) n.Let(); _held.Clear(); } }

        Job Plan(Node of)
        {
            var node = of?.Core(_pass);
            if (node == null) return null;
            if (_jobs.TryGetValue(node, out var job)) return job ?? throw new InvalidOperationException("An effect has itself as its input");
            _jobs[node] = null;
            node.Hold();
            _held.Add(node);
            job = new() { Of = node };
            if (node is ILeaf leaf) { job.In = Array.Empty<Job>(); job.Box = leaf.Whole; job.Mark = leaf.Stamp; }
            else if (node is Step step)
            {
                step.Before();
                job.In = new Job[step.In.Length];
                job.Boxes = new Area[step.In.Length];
                for (int i = 0; i < job.In.Length; i++) { job.In[i] = Plan(step.In[i]); job.Boxes[i] = job.In[i]?.Box ?? Area.None; }
                job.Box = step.Out(job.Boxes);
                // (what it is told may depend on how large the others are, so only now it is known what it makes)
                long mark = step.Stamp;
                foreach (var i in job.In) mark = unchecked(mark * 1000003 + (i?.Mark ?? 7));
                job.Mark = mark;
            }
            else throw Lack.Of(node.GetType().Name + " as a picture");
            _jobs[node] = job;
            _order.Add(job);
            return job;
        }

        internal Area Box(Node of) => Plan(of)?.Box ?? Area.None;

        static Tex _nothing;
        static Seen Nothing() { var n = _nothing; if (n == null || n.Of != Card.It) { n = Card.It.Canvas(1, 1, DxgiFormat.R8G8B8A8_UNorm); Card.It.Clear(n, default); _nothing = n; } return new(n.Hold(), Area.None, 0, 0); }

        // The part ``want`` of a picture. (Let go of it afterwards.)
        internal Seen Paint(Node of, Area want)
        {
            var job = Plan(of);
            if (job == null || (want = want.And(job.Box)).Empty) return Nothing();
            Prepare(job, want);
            try { All(job); return Made(job, false); }
            finally { End(); }
        }
        // Draws it at once onto a texture whose first pixel lies at x, y.
        internal void Onto(Node of, Area want, Tex to, long x, long y, Ink2 ink)
        {
            var job = Plan(of);
            var inside = job == null ? Area.None : want.And(job.Box);
            if (job != null && !inside.Empty) Prepare(job, inside);
            try
            {
                if (job == null || inside.Empty) { if (ink is not (Ink2.Over or Ink2.Under or Ink2.Plus or Ink2.Atop or Ink2.OutUnder or Ink2.Xor or Ink2.Instead)) Copy(Nothing(), want, to, x, y, ink); return; }
                if (inside == want && job.Of is Step step && !Again(job))
                {
                    All(job, job);
                    var from = job.In.Select(i => Made(i, true)).ToArray();
                    bool ok = false;
                    try { ok = step.Onto(want, from, to, x, y, ink); if (!ok) job.Made = step.Make(want, from); }
                    finally { foreach (var f in from) f.Let(); }
                    if (ok) return;
                    job.Done = true;
                }
                else All(job);
                Copy(Made(job, false), want, to, x, y, ink);
            }
            finally { End(); }
        }
        static unsafe void Copy(Seen from, Area want, Tex to, long x, long y, Ink2 ink)
        {
            try { Card.It.Draw(to, x, y, want, Card.It.Program(typeof(Shaders.Same), static () => D2D1PixelShader.LoadBytecode<Shaders.Same>()), null, new[] { from }, new[] { 0 }, null, ink); }
            finally { from.Let(); }
        }

        static bool Again(Job j) => j.Of is Step s && s.Kept is { } k && s.KeptFor == j.Mark && k.Tex.Of == Card.It && k.Area.Has(j.Want);

        void Prepare(Job last, Area want)
        {
            foreach (var j in _order) { j.Want = Area.None; j.Left = 0; j.Done = false; }
            last.Want = want;
            last.Left = 1;
            for (int i = _order.Count - 1; i >= 0; i--)
            {
                var j = _order[i];
                if (j.Want.Empty || j.Of is not Step step || Again(j)) continue;
                var need = new Area[j.In.Length];
                step.Need(j.Want, j.Boxes, need);
                for (int k = 0; k < need.Length; k++) if (j.In[k] != null) { j.In[k].Want = j.In[k].Want.Or(need[k].And(j.Boxes[k])); j.In[k].Left++; }
            }
        }
        void All(Job last, Job except = null)
        {
            foreach (var j in _order)
            {
                if (j.Left == 0 || j.Want.Empty || j.Done || j == except) continue;
                Do(j);
                if (j == last) break;
            }
        }
        void Do(Job j)
        {
            j.Done = true;
            if (j.Of is ILeaf leaf) { j.Made = leaf.See(); return; }
            var step = (Step)j.Of;
            if (Again(j)) { j.Made = step.Kept.Part(step.Kept.Area); return; }
            var from = j.In.Select(i => Made(i, true)).ToArray();
            try { j.Made = step.Make(j.Want, from); }
            finally { foreach (var f in from) f.Let(); }
            if (step is Run && j.Want == j.Box && Step.KeptBytes < 512L << 20 && j.Made.Tex.Bytes < 256L << 20)
            {
                step.Forget();
                step.KeptFor = j.Mark;
                Interlocked.Add(ref Step.KeptBytes, j.Made.Tex.Bytes);
                step.Kept = j.Made.Part(j.Made.Area);
            }
        }
        // (the last one that needs it gets it, then it is gone)
        static Seen Made(Job j, bool input)
        {
            if (j == null || j.Made == null) return Nothing();
            if (--j.Left > 0) return j.Made.Part(j.Made.Area);
            var made = j.Made; j.Made = null;
            return made;
        }
        void End() { foreach (var j in _order) { j.Made?.Let(); j.Made = null; } }
    }
}
