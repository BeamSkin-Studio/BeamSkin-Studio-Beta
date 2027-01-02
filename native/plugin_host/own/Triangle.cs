// The blur of Paint.NET's classic effects: the weights fall evenly from the middle to the radius, first along the rows and then down the columns.
// Both are sums that move along with the pixel, so a large radius takes no longer than a small one.
using System;
using System.Drawing;
using PaintDotNet;

static unsafe class Triangle
{
    public static void Blur(Surface from, Surface to, Rectangle part, int r)
    {
        part.Intersect(to.Bounds);
        if (part.Width <= 0 || part.Height <= 0) return;
        int top = Math.Max(0, part.Top - r - 1), rows = Math.Min(from.Height, part.Bottom + r + 1) - top, wide = part.Width * 4;
        // (the sums of a row, each with opacity, blue, green and red; the colours count as much as they are opaque)
        var across = new long[(long)rows * wide];
        fixed (long* sums = across)
        {
            for (int y = 0; y < rows; y++) Row(from.GetRowPointer(top + y), from.Width, part.Left, part.Width, r, sums + (long)y * wide);
            var weights = new long[part.Width];
            for (int x = 0; x < part.Width; x++) weights[x] = Weight(part.Left + x, from.Width, r);
            var now = new long[wide]; var rise = new long[wide]; var fall = new long[wide];
            fixed (long* n = now, up = rise, down = fall)
            {
                // the first row by hand: the whole triangle, what comes in and what goes out
                for (int i = -r; i <= r; i++) Add(n, At(sums, part.Top + i, top, from.Height, wide), r + 1 - Math.Abs(i), wide);
                for (int i = 1; i <= r + 1; i++) Add(up, At(sums, part.Top + i, top, from.Height, wide), 1, wide);
                for (int i = -r; i <= 0; i++) Add(down, At(sums, part.Top + i, top, from.Height, wide), 1, wide);
                for (int y = part.Top; ; y++)
                {
                    long high = Weight(y, from.Height, r);
                    var line = to.GetRowPointer(y) + part.Left;
                    for (int x = 0; x < part.Width; x++)
                    {
                        long a = n[4 * x];
                        long all = high * weights[x];
                        line[x] = a == 0 ? default : ColorBgra.FromBgra((byte)((n[4 * x + 1] + a / 2) / a), (byte)((n[4 * x + 2] + a / 2) / a), (byte)((n[4 * x + 3] + a / 2) / a), (byte)(a / all));
                    }
                    if (y + 1 >= part.Bottom) return;
                    long* first = At(sums, y - r, top, from.Height, wide), middle = At(sums, y + 1, top, from.Height, wide), last = At(sums, y + r + 2, top, from.Height, wide);
                    for (int i = 0; i < wide; i++) n[i] += up[i] - down[i];
                    Add(up, last, 1, wide); Add(up, middle, -1, wide);
                    Add(down, middle, 1, wide); Add(down, first, -1, wide);
                }
            }
        }
    }

    static long* At(long* sums, int y, int top, int height, int wide) => y < 0 || y >= height ? null : sums + (long)(y - top) * wide;

    // How much of the triangle lies inside of the picture
    static long Weight(int at, int size, int r)
    {
        long Side(int inside) { long out_ = Math.Max(0, r - inside); return (long)r * (r + 1) / 2 - out_ * (out_ + 1) / 2; }
        return r + 1 + Side(at) + Side(size - 1 - at);
    }

    static void Add(long* to, long* row, int times, int wide)
    {
        if (row == null) return;
        for (int i = 0; i < wide; i++) to[i] += times * row[i];
    }

    static void Row(ColorBgra* row, int width, int left, int count, int r, long* sums)
    {
        long a = 0, b = 0, g = 0, d = 0, ua = 0, ub = 0, ug = 0, ud = 0, da = 0, db = 0, dg = 0, dd = 0;
        for (int i = -r; i <= r + 1; i++)
        {
            int x = left + i;
            if (x < 0 || x >= width) continue;
            long o = row[x].A, pb = o * row[x].B, pg = o * row[x].G, pr = o * row[x].R; int w = r + 1 - Math.Abs(i);
            a += w * o; b += w * pb; g += w * pg; d += w * pr;
            if (i > 0) { ua += o; ub += pb; ug += pg; ud += pr; } else { da += o; db += pb; dg += pg; dd += pr; }
        }
        for (int x = left; ; x++)
        {
            sums[0] = a; sums[1] = b; sums[2] = g; sums[3] = d; sums += 4;
            if (x + 1 >= left + count) return;
            a += ua - da; b += ub - db; g += ug - dg; d += ud - dd;
            int last = x + r + 2, middle = x + 1, first = x - r;
            if (last < width) { long o = row[last].A; ua += o; ub += o * row[last].B; ug += o * row[last].G; ud += o * row[last].R; }
            { long o = row[middle].A, pb = o * row[middle].B, pg = o * row[middle].G, pr = o * row[middle].R; ua -= o; ub -= pb; ug -= pg; ud -= pr; da += o; db += pb; dg += pg; dd += pr; }
            if (first >= 0) { long o = row[first].A; da -= o; db -= o * row[first].B; dg -= o * row[first].G; dd -= o * row[first].R; }
        }
    }
}
