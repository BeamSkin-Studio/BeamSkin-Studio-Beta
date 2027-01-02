// Writing a picture into a file or stream, as far as Windows' own drawing library can.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using PaintDotNet.ComponentModel;
using PaintDotNet.Rendering;

namespace PaintDotNet.ComponentModel
{
    public interface IPropertyBag2 : IObjectRef { string GetName(int index); object GetValue(string name); void Set(string name, object value); int Count { get; } }
    sealed class Bag : RefTrackedObject, IPropertyBag2
    {
        readonly List<KeyValuePair<string, object>> _all = new();
        public int Count => _all.Count;
        public string GetName(int index) => _all[index].Key;
        public object GetValue(string name) => _all.Find(p => p.Key == name).Value;
        public void Set(string name, object value) { _all.RemoveAll(p => p.Key == name); _all.Add(new(name, value)); }
    }
}

namespace PaintDotNet.Imaging
{
    [Flags] public enum PremultipliedAdapterOptions { None = 0, PremultiplyOnCreate = 1, UnPremultiplyOnDispose = 2 }

    public readonly struct ContainerFormat : IEquatable<ContainerFormat>
    {
        public Guid Guid { get; }
        public ContainerFormat(in Guid guid) => Guid = guid;
        public static implicit operator Guid(in ContainerFormat f) => f.Guid;
        public static implicit operator ContainerFormat(in Guid g) => new(g);
        public bool Equals(ContainerFormat o) => Guid == o.Guid;
        public override bool Equals(object o) => o is ContainerFormat f && Equals(f);
        public static bool operator ==(in ContainerFormat a, in ContainerFormat b) => a.Guid == b.Guid;
        public static bool operator !=(in ContainerFormat a, in ContainerFormat b) => a.Guid != b.Guid;
        public override int GetHashCode() => Guid.GetHashCode();
    }
    // (the numbers are those of Windows' imaging component)
    public static class ContainerFormats
    {
        public static ContainerFormat Bmp { get; } = new Guid("0af1d87e-fcfe-4188-bdeb-a7906471cbe3");
        public static ContainerFormat Png { get; } = new Guid("1b7cfaf4-713f-473c-bbcd-6137425faeaf");
        public static ContainerFormat Ico { get; } = new Guid("a3a860c4-338f-4c17-919a-fba4b5628f21");
        public static ContainerFormat Jpeg { get; } = new Guid("19e4a5aa-5662-4fc5-a0c0-1758028e1057");
        public static ContainerFormat Tiff { get; } = new Guid("163bcc30-e2e9-4f0b-961d-a3e9fdb788a3");
        public static ContainerFormat Gif { get; } = new Guid("1f8a5601-7d4d-4cbd-9c82-1bc8d4eeb9a5");
    }
    public readonly struct VendorID
    {
        public Guid Guid { get; }
        public VendorID(in Guid guid) => Guid = guid;
        public static implicit operator Guid(in VendorID f) => f.Guid;
        public static implicit operator VendorID(in Guid g) => new(g);
    }

    public interface IBitmapEncoder : IObjectRef
    {
        ContainerFormat ContainerFormat { get; }
        IBitmapFrameEncode CreateNewFrame(out IPropertyBag2 encoderOptions);
        void SetPalette(IPalette palette);
        void SetPreview(IBitmapSource preview);
        void SetThumbnail(IBitmapSource thumbnail);
        void Commit();
    }
    public unsafe interface IBitmapFrameEncode : IObjectRef
    {
        void Initialize(IPropertyBag2 encoderOptions);
        void SetSize(SizeInt32 size);
        void SetResolution(Vector2Double dpi);
        void SetPixelFormat(in PixelFormat requestedPixelFormat, out PixelFormat actualPixelFormat);
        void SetPalette(IPalette palette);
        void SetThumbnail(IBitmapSource thumbnail);
        void WriteSource(IBitmapSource bitmapSource, in RectInt32? sourceRect = null);
        void Commit();
    }
    public static class BitmapFrameEncodeExtensions
    {
        public static PixelFormat SetPixelFormat(this IBitmapFrameEncode frame, in PixelFormat format) { frame.SetPixelFormat(format, out var used); return used; }
        public static void SetResolution(this IBitmapFrameEncode frame, double x, double y) => frame.SetResolution(new(x, y));
        public static void SetSize(this IBitmapFrameEncode frame, int width, int height) => frame.SetSize(new(width, height));
    }

    sealed class Encoder : RefTrackedObject, IBitmapEncoder, IBitmapFrameEncode
    {
        readonly Stream _to;
        Bitmap _picture;
        Vector2Double _dpi = new(96, 96);
        public Encoder(Stream to, ContainerFormat format) { _to = to; ContainerFormat = format; }
        public ContainerFormat ContainerFormat { get; }
        public IBitmapFrameEncode CreateNewFrame(out IPropertyBag2 options) { options = new Bag(); return this; }
        public void SetPalette(IPalette palette) { }
        public void SetPreview(IBitmapSource preview) { }
        public void SetThumbnail(IBitmapSource thumbnail) { }
        public void Initialize(IPropertyBag2 options) { }
        public void SetSize(SizeInt32 size) { }
        public void SetResolution(Vector2Double dpi) => _dpi = dpi;
        public void SetPixelFormat(in PixelFormat wanted, out PixelFormat used) => used = wanted;
        public void WriteSource(IBitmapSource source, in RectInt32? part)
        {
            var whole = Pictures.ToImage(source);
            _picture = part is { } p && p != whole.Size.All() ? whole.Clone((Rectangle)p, whole.PixelFormat) : whole;
            _picture.SetResolution((float)_dpi.X, (float)_dpi.Y);
        }
        void IBitmapFrameEncode.Commit() { }
        public void Commit()
        {
            if (_picture == null) throw new InvalidOperationException();
            var kind = ContainerFormat == ContainerFormats.Png ? System.Drawing.Imaging.ImageFormat.Png : ContainerFormat == ContainerFormats.Jpeg ? System.Drawing.Imaging.ImageFormat.Jpeg
                : ContainerFormat == ContainerFormats.Bmp ? System.Drawing.Imaging.ImageFormat.Bmp : ContainerFormat == ContainerFormats.Tiff ? System.Drawing.Imaging.ImageFormat.Tiff
                : ContainerFormat == ContainerFormats.Gif ? System.Drawing.Imaging.ImageFormat.Gif : throw new NotSupportedException("Files of the kind " + ContainerFormat.Guid);
            using var memory = new MemoryStream();      // (it wants to go back in what it writes)
            _picture.Save(memory, kind);
            memory.WriteTo(_to);
        }
    }
    static class SizeAll { public static RectInt32 All(this Size s) => new(0, 0, s.Width, s.Height); }

    sealed unsafe class Premultiplied : RefTrackedObject, IBitmap<ColorPbgra32>
    {   // a picture seen as premultiplied one; it is turned back when it is not needed any more
        readonly IBitmap<ColorBgra32> _of;
        readonly bool _back;
        internal Premultiplied(IBitmap<ColorBgra32> of, PremultipliedAdapterOptions how)
        {
            _of = of; _back = how.HasFlag(PremultipliedAdapterOptions.UnPremultiplyOnDispose);
            if (how.HasFlag(PremultipliedAdapterOptions.PremultiplyOnCreate)) Turn(c => { var p = c.ToPremultiplied(); return new ColorBgra32(p.Bgra); });
        }
        void Turn(Func<ColorBgra32, ColorBgra32> how)
        {
            using var held = _of.Lock(BitmapLockOptions.ReadWrite);
            var all = held.AsRegionPtr();
            System.Threading.Tasks.Parallel.For(0, all.Height, y => { var row = all.GetRowPtr(y); for (int x = 0; x < all.Width; x++) row[x] = how(row[x]); });
        }
        public SizeInt32 Size => _of.Size;
        public PixelFormat PixelFormat => PixelFormats.Pbgra32;
        public Vector2Double Resolution { get => ((IBitmap)_of).Resolution; set => ((IBitmap)_of).Resolution = value; }
        public IPalette GetPalette() => null;
        public void SetPalette(IPalette palette) { }
        public void CopyPixels(void* to, int stride, uint size, in RectInt32? part) => _of.CopyPixels(to, stride, size, part);
        public IBitmapLock<ColorPbgra32> Lock(RectInt32 rect, BitmapLockOptions options) { var held = _of.Lock(rect, options); return new Lock<ColorPbgra32>(held.AsRegionPtr().Cast<ColorPbgra32>(), held); }
        IBitmapLock IBitmap.Lock(RectInt32 rect, BitmapLockOptions options) => Lock(rect, options);
        protected override void Dispose(bool disposing) { if (disposing && _back) Turn(c => new ColorPbgra32(c.Bgra).ToUnpremultiplied()); }
    }
}
