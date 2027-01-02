// What a picture says about itself: Exif, IPTC and XMP, for plugins that open and save files.
using System;
using System.Collections.Generic;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text;
using System.Xml.Linq;
using PaintDotNet.Imaging;

namespace PaintDotNet.Imaging
{
    public enum ExifSection : ushort { Image = 0, Photo = 34665, Interop = 40965, GpsInfo = 34853 }
    public enum ExifValueType : short { Byte = 1, Ascii, Short, Long, Rational, SByte, Undefined, SShort, SLong, SRational, Float, Double, Ifd }

    public readonly record struct ExifPropertyPath(ExifSection Section, ushort TagID) : IComparable<ExifPropertyPath>, IComparable
    {
        public int CompareTo(ExifPropertyPath o) => (Section, TagID).CompareTo((o.Section, o.TagID));
        public int CompareTo(object o) => o is ExifPropertyPath p ? CompareTo(p) : 1;
        public static bool operator <(ExifPropertyPath a, ExifPropertyPath b) => a.CompareTo(b) < 0;
        public static bool operator <=(ExifPropertyPath a, ExifPropertyPath b) => a.CompareTo(b) <= 0;
        public static bool operator >(ExifPropertyPath a, ExifPropertyPath b) => a.CompareTo(b) > 0;
        public static bool operator >=(ExifPropertyPath a, ExifPropertyPath b) => a.CompareTo(b) >= 0;
    }

    public readonly struct ExifPropertyKey : IEquatable<ExifPropertyKey>, IComparable<ExifPropertyKey>, IComparable
    {
        public ExifPropertyKey(string name, ExifPropertyPath path) { Name = name; Path = path; }
        public ExifPropertyKey(string name, ExifSection section, ushort tagID) : this(name, new ExifPropertyPath(section, tagID)) { }
        public ExifPropertyPath Path { get; }
        public string Name { get; }
        public bool Equals(ExifPropertyKey o) => Path == o.Path && Name == o.Name;
        public override bool Equals(object o) => o is ExifPropertyKey k && Equals(k);
        public override int GetHashCode() => Path.GetHashCode();
        public int CompareTo(ExifPropertyKey o) => Path.CompareTo(o.Path) is var c && c != 0 ? c : string.CompareOrdinal(Name, o.Name);
        public int CompareTo(object o) => o is ExifPropertyKey k ? CompareTo(k) : 1;
        public static bool operator ==(ExifPropertyKey a, ExifPropertyKey b) => a.Equals(b);
        public static bool operator !=(ExifPropertyKey a, ExifPropertyKey b) => !a.Equals(b);
        public static bool operator <(ExifPropertyKey a, ExifPropertyKey b) => a.CompareTo(b) < 0;
        public static bool operator <=(ExifPropertyKey a, ExifPropertyKey b) => a.CompareTo(b) <= 0;
        public static bool operator >(ExifPropertyKey a, ExifPropertyKey b) => a.CompareTo(b) > 0;
        public static bool operator >=(ExifPropertyKey a, ExifPropertyKey b) => a.CompareTo(b) >= 0;
        public override string ToString() => $"{Path.Section}.{Name}";
    }

    public sealed class ExifValue : IEquatable<ExifValue>, IComparable<ExifValue>, IComparable
    {
        readonly byte[] _data;
        public ExifValue(ExifValueType type, byte[] data) { Type = type; _data = (byte[])data.Clone(); }
        public ExifValue(ExifValueType type, IEnumerable<byte> data) { Type = type; _data = data.ToArray(); }
        public ExifValue(ExifValueType type, ReadOnlySpan<byte> data) { Type = type; _data = data.ToArray(); }
        public ExifValueType Type { get; }
        public IReadOnlyList<byte> Data => _data;
        internal byte[] Bytes => _data;
        public bool Equals(ExifValue o) => o is not null && Type == o.Type && _data.AsSpan().SequenceEqual(o._data);
        public override bool Equals(object o) => Equals(o as ExifValue);
        public override int GetHashCode() { var h = new HashCode(); h.Add(Type); h.AddBytes(_data); return h.ToHashCode(); }
        public int CompareTo(ExifValue o) => o is null ? 1 : Type != o.Type ? Type.CompareTo(o.Type) : _data.AsSpan().SequenceCompareTo(o._data);
        public int CompareTo(object o) => CompareTo(o as ExifValue);
        public static bool operator ==(ExifValue a, ExifValue b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(ExifValue a, ExifValue b) => !(a == b);
        public static bool operator <(ExifValue a, ExifValue b) => a.CompareTo(b) < 0;
        public static bool operator <=(ExifValue a, ExifValue b) => a.CompareTo(b) <= 0;
        public static bool operator >(ExifValue a, ExifValue b) => a.CompareTo(b) > 0;
        public static bool operator >=(ExifValue a, ExifValue b) => a.CompareTo(b) >= 0;
    }

    public sealed class ExifPropertyItem : IEquatable<ExifPropertyItem>, IComparable<ExifPropertyItem>, IComparable
    {
        public ExifPropertyItem(ExifSection section, ushort tagID, ExifValue value) : this(new ExifPropertyPath(section, tagID), value) { }
        public ExifPropertyItem(ExifPropertyPath path, ExifValue value) { Path = path; Value = value; }
        public ExifPropertyPath Path { get; }
        public ExifValue Value { get; }
        public bool Equals(ExifPropertyItem o) => o is not null && Path == o.Path && Value == o.Value;
        public override bool Equals(object o) => Equals(o as ExifPropertyItem);
        public override int GetHashCode() => HashCode.Combine(Path, Value);
        public int CompareTo(ExifPropertyItem o) => o is null ? 1 : Path.CompareTo(o.Path) is var c && c != 0 ? c : Value.CompareTo(o.Value);
        public int CompareTo(object o) => CompareTo(o as ExifPropertyItem);
        public static bool operator ==(ExifPropertyItem a, ExifPropertyItem b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(ExifPropertyItem a, ExifPropertyItem b) => !(a == b);
        public static bool operator <(ExifPropertyItem a, ExifPropertyItem b) => a.CompareTo(b) < 0;
        public static bool operator <=(ExifPropertyItem a, ExifPropertyItem b) => a.CompareTo(b) <= 0;
        public static bool operator >(ExifPropertyItem a, ExifPropertyItem b) => a.CompareTo(b) > 0;
        public static bool operator >=(ExifPropertyItem a, ExifPropertyItem b) => a.CompareTo(b) >= 0;
    }

    // Numbers and words in the bytes of Exif (those of this computer's order).
    public static class ExifConverter
    {
        static T[] Many<T>(IReadOnlyList<byte> d) where T : unmanaged => MemoryMarshal.Cast<byte, T>(d as byte[] ?? d.ToArray()).ToArray();
        static T One<T>(IReadOnlyList<byte> d) where T : unmanaged => MemoryMarshal.Read<T>(d as byte[] ?? d.ToArray());
        static ExifValue As<T>(ExifValueType type, params T[] values) where T : unmanaged => new(type, MemoryMarshal.AsBytes<T>(values));
        static (uint, uint) Parts(ulong v) => ((uint)v, (uint)(v >> 32));
        static ulong Whole(uint n, uint d) => n | (ulong)d << 32;
        public static char[] DecodeAscii(IReadOnlyList<byte> data) => Encoding.ASCII.GetChars(data.TakeWhile(b => b != 0).ToArray());
        public static string DecodeUtf8(IReadOnlyList<byte> data) => Encoding.UTF8.GetString(data.TakeWhile(b => b != 0).ToArray());
        public static ExifValue EncodeAscii(char[] value) => new(ExifValueType.Ascii, Encoding.ASCII.GetBytes(value).Append((byte)0));
        public static ExifValue EncodeUtf8(string value) => new(ExifValueType.Ascii, Encoding.UTF8.GetBytes(value).Append((byte)0));
        public static byte DecodeByte(IReadOnlyList<byte> data) => data[0];
        public static ExifValue EncodeByte(byte value) => As(ExifValueType.Byte, value);
        public static byte[] DecodeByteArray(IReadOnlyList<byte> data) => data.ToArray();
        public static ExifValue EncodeByteArray(IReadOnlyList<byte> value) => new(ExifValueType.Byte, value.ToArray());
        public static ushort DecodeShort(IReadOnlyList<byte> data) => One<ushort>(data);
        public static ExifValue EncodeShort(ushort value) => As(ExifValueType.Short, value);
        public static ushort[] DecodeShortArray(IReadOnlyList<byte> data) => Many<ushort>(data);
        public static ExifValue EncodeShortArray(IReadOnlyList<ushort> values) => As(ExifValueType.Short, values.ToArray());
        public static uint DecodeLong(IReadOnlyList<byte> data) => One<uint>(data);
        public static ExifValue EncodeLong(uint value) => As(ExifValueType.Long, value);
        public static uint[] DecodeLongArray(IReadOnlyList<byte> data) => Many<uint>(data);
        public static ExifValue EncodeLongArray(IReadOnlyList<uint> values) => As(ExifValueType.Long, values.ToArray());
        public static void DecodeRational(IReadOnlyList<byte> data, out uint numerator, out uint denominator) => (numerator, denominator) = Parts(One<ulong>(data));
        public static ulong DecodeRational(IReadOnlyList<byte> data) => One<ulong>(data);
        public static ExifValue EncodeRational(uint numerator, uint denominator) => As(ExifValueType.Rational, numerator, denominator);
        public static ExifValue EncodeRational(ulong value) => As(ExifValueType.Rational, value);
        public static void DecodeRationalArray(IReadOnlyList<byte> data, out uint[] numerators, out uint[] denominators) { var all = Many<ulong>(data).Select(Parts).ToArray(); numerators = all.Select(v => v.Item1).ToArray(); denominators = all.Select(v => v.Item2).ToArray(); }
        public static ulong[] DecodeRationalArray(IReadOnlyList<byte> data) => Many<ulong>(data);
        public static ExifValue EncodeRationalArray(IReadOnlyList<uint> numerators, IReadOnlyList<uint> denominators) => As(ExifValueType.Rational, numerators.Zip(denominators, Whole).ToArray());
        public static ExifValue EncodeRationalArray(IReadOnlyList<ulong> values) => As(ExifValueType.Rational, values.ToArray());
        public static sbyte DecodeSByte(IReadOnlyList<byte> data) => One<sbyte>(data);
        public static ExifValue EncodeSByte(sbyte value) => As(ExifValueType.SByte, value);
        public static sbyte[] DecodeSByteArray(IReadOnlyList<byte> data) => Many<sbyte>(data);
        public static ExifValue EncodeSByteArray(IReadOnlyList<sbyte> value) => As(ExifValueType.SByte, value.ToArray());
        public static short DecodeSShort(IReadOnlyList<byte> data) => One<short>(data);
        public static ExifValue EncodeSShort(short value) => As(ExifValueType.SShort, value);
        public static short[] DecodeSShortArray(IReadOnlyList<byte> data) => Many<short>(data);
        public static ExifValue EncodeSShortArray(IReadOnlyList<short> values) => As(ExifValueType.SShort, values.ToArray());
        public static int DecodeSLong(IReadOnlyList<byte> data) => One<int>(data);
        public static ExifValue EncodeSLong(int value) => As(ExifValueType.SLong, value);
        public static int[] DecodeSLongArray(IReadOnlyList<byte> data) => Many<int>(data);
        public static ExifValue EncodeSLongArray(IReadOnlyList<int> values) => As(ExifValueType.SLong, values.ToArray());
        public static void DecodeSRational(IReadOnlyList<byte> data, out int numerator, out int denominator) { var all = Many<int>(data); numerator = all[0]; denominator = all[1]; }
        public static long DecodeSRational(IReadOnlyList<byte> data) => One<long>(data);
        public static ExifValue EncodeSRational(int numerator, int denominator) => As(ExifValueType.SRational, numerator, denominator);
        public static ExifValue EncodeSRational(long value) => As(ExifValueType.SRational, value);
        public static void DecodeSRationalArray(IReadOnlyList<byte> data, out int[] numerators, out int[] denominators) { var all = Many<int>(data); numerators = all.Where((_, i) => i % 2 == 0).ToArray(); denominators = all.Where((_, i) => i % 2 == 1).ToArray(); }
        public static long[] DecodeSRationalArray(IReadOnlyList<byte> data) => Many<long>(data);
        public static ExifValue EncodeSRationalArray(IReadOnlyList<int> numerators, IReadOnlyList<int> denominators) => As(ExifValueType.SRational, numerators.Zip(denominators, (n, d) => new[] { n, d }).SelectMany(v => v).ToArray());
        public static ExifValue EncodeSRationalArray(IReadOnlyList<long> values) => As(ExifValueType.SRational, values.ToArray());
        public static float DecodeFloat(IReadOnlyList<byte> data) => One<float>(data);
        public static ExifValue EncodeFloat(float value) => As(ExifValueType.Float, value);
        public static float[] DecodeFloatArray(IReadOnlyList<byte> data) => Many<float>(data);
        public static ExifValue EncodeFloatArray(IReadOnlyList<float> values) => As(ExifValueType.Float, values.ToArray());
        public static double DecodeDouble(IReadOnlyList<byte> data) => One<double>(data);
        public static ExifValue EncodeDouble(double value) => As(ExifValueType.Double, value);
        public static double[] DecodeDoubleArray(IReadOnlyList<byte> data) => Many<double>(data);
        public static ExifValue EncodeDoubleArray(IReadOnlyList<double> values) => As(ExifValueType.Double, values.ToArray());
        public static uint DecodeIfd(IReadOnlyList<byte> data) => One<uint>(data);
        public static ExifValue EncodeIfd(uint value) => As(ExifValueType.Ifd, value);
        public static uint[] DecodeIfdArray(IReadOnlyList<byte> data) => Many<uint>(data);
        public static ExifValue EncodeIfdArray(IReadOnlyList<uint> values) => As(ExifValueType.Ifd, values.ToArray());
        public static bool TryEncodeVariant(object variant, out ExifValue exifValue)
        {
            exifValue = variant switch
            {
                byte v => EncodeByte(v), byte[] v => EncodeByteArray(v), string v => EncodeUtf8(v), char[] v => EncodeAscii(v), ushort v => EncodeShort(v), ushort[] v => EncodeShortArray(v), uint v => EncodeLong(v),
                uint[] v => EncodeLongArray(v), ulong v => EncodeRational(v), ulong[] v => EncodeRationalArray(v), sbyte v => EncodeSByte(v), sbyte[] v => EncodeSByteArray(v), short v => EncodeSShort(v),
                short[] v => EncodeSShortArray(v), int v => EncodeSLong(v), int[] v => EncodeSLongArray(v), long v => EncodeSRational(v), long[] v => EncodeSRationalArray(v), float v => EncodeFloat(v),
                float[] v => EncodeFloatArray(v), double v => EncodeDouble(v), double[] v => EncodeDoubleArray(v), _ => null,
            };
            return exifValue != null;
        }
        public static object DecodeToVariant(ExifValue v)
        {
            static object Few<T>(T[] all) => all.Length == 1 ? all[0] : all;
            return v.Type switch
            {
                ExifValueType.Byte => Few(v.Bytes), ExifValueType.Undefined => v.Bytes, ExifValueType.Ascii => DecodeUtf8(v.Bytes), ExifValueType.Short => Few(DecodeShortArray(v.Bytes)),
                ExifValueType.Long or ExifValueType.Ifd => Few(DecodeLongArray(v.Bytes)), ExifValueType.Rational => Few(DecodeRationalArray(v.Bytes)), ExifValueType.SByte => Few(DecodeSByteArray(v.Bytes)),
                ExifValueType.SShort => Few(DecodeSShortArray(v.Bytes)), ExifValueType.SLong => Few(DecodeSLongArray(v.Bytes)), ExifValueType.SRational => Few(DecodeSRationalArray(v.Bytes)),
                ExifValueType.Float => Few(DecodeFloatArray(v.Bytes)), ExifValueType.Double => Few(DecodeDoubleArray(v.Bytes)), _ => throw new ArgumentException("no such kind"),
            };
        }
        public static bool TryDecodeToVariant(ExifValue exifValue, out object value) { try { value = DecodeToVariant(exifValue); return true; } catch { value = null; return false; } }
    }

    public enum IptcValueType { ByteArray, String, StringArray }
    public readonly record struct IptcPropertyKey
    {
        readonly byte _record, _set;
        public IptcPropertyKey(byte record, byte dataset) { _record = record; _set = dataset; }
        public string ID => $"{_record}:{_set}";
        public override string ToString() => ID;
    }
    public abstract class IptcValue : IEquatable<IptcValue>
    {
        internal IptcValue(IptcValueType type) => Type = type;
        public IptcValueType Type { get; }
        protected abstract bool EqualsCore(IptcValue other);
        public bool Equals(IptcValue o) => o is not null && Type == o.Type && EqualsCore(o);
        public override bool Equals(object o) => Equals(o as IptcValue);
        public override int GetHashCode() => ToString().GetHashCode();
        public abstract override string ToString();
        public static bool operator ==(IptcValue a, IptcValue b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(IptcValue a, IptcValue b) => !(a == b);
    }
    public sealed class IptcByteArrayValue : IptcValue
    {
        readonly byte[] _it;
        public IptcByteArrayValue(byte[] value) : base(IptcValueType.ByteArray) => _it = (byte[])value.Clone();
        public IptcByteArrayValue(IEnumerable<byte> value) : this(value.ToArray()) { }
        public IptcByteArrayValue(ReadOnlySpan<byte> value) : this(value.ToArray()) { }
        public IReadOnlyList<byte> Value => _it;
        protected override bool EqualsCore(IptcValue o) => _it.AsSpan().SequenceEqual(((IptcByteArrayValue)o)._it);
        public override string ToString() => Convert.ToBase64String(_it);
    }
    public sealed class IptcStringValue : IptcValue
    {
        public IptcStringValue(string value) : base(IptcValueType.String) => Value = value;
        public string Value { get; }
        protected override bool EqualsCore(IptcValue o) => Value == ((IptcStringValue)o).Value;
        public override string ToString() => Value;
    }
    public sealed class IptcStringArrayValue : IptcValue
    {
        public IptcStringArrayValue(string[] value) : base(IptcValueType.StringArray) => Value = (string[])value.Clone();
        public IReadOnlyList<string> Value { get; }
        protected override bool EqualsCore(IptcValue o) => Value.SequenceEqual(((IptcStringArrayValue)o).Value);
        public override string ToString() => string.Join("; ", Value);
    }
    public sealed class IptcPropertyItem : IEquatable<IptcPropertyItem>
    {
        public IptcPropertyItem(IptcPropertyKey key, IptcValue value) { Key = key; Value = value; }
        public IptcPropertyKey Key { get; }
        public IptcValue Value { get; }
        public bool Equals(IptcPropertyItem o) => o is not null && Key == o.Key && Value == o.Value;
        public override bool Equals(object o) => Equals(o as IptcPropertyItem);
        public override int GetHashCode() => HashCode.Combine(Key, Value);
        public static bool operator ==(IptcPropertyItem a, IptcPropertyItem b) => a is null ? b is null : a.Equals(b);
        public static bool operator !=(IptcPropertyItem a, IptcPropertyItem b) => !(a == b);
    }

    public enum XmpPacketWrapperType { None, ReadOnly, Writable }
    public sealed class XmpPacket
    {
        readonly XDocument _it;
        XmpPacket(XDocument it) => _it = it;
        static readonly byte[] _start = Encoding.ASCII.GetBytes("http://ns.adobe.com/xap/1.0/\0");
        static T Or<T>(Func<T> make) where T : class { try { return make(); } catch { return null; } }
        public override string ToString() => ToString(XmpPacketWrapperType.None);
        public string ToString(XmpPacketWrapperType w) => ToString(w, SaveOptions.None);
        public string ToString(XmpPacketWrapperType w, SaveOptions how) => w == XmpPacketWrapperType.None ? _it.Root.ToString(how)
            : $"<?xpacket begin=\"\uFEFF\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>\n{_it.Root.ToString(how)}\n{(w == XmpPacketWrapperType.Writable ? new string('\n', 2048) : "")}<?xpacket end=\"{(w == XmpPacketWrapperType.Writable ? "w" : "r")}\"?>";
        public XDocument ToXDocument() => new(_it);
        public XDocument ToXDocument(XmpPacketWrapperType w) => w == XmpPacketWrapperType.None ? new(_it) : XDocument.Parse(ToString(w));
        public static XmpPacket Load(XDocument document) => document.Root == null ? throw new FormatException("empty") : new(new XDocument(new XElement(document.Root)));
        public static XmpPacket TryLoad(XDocument document) => Or(() => Load(document));
        public static XmpPacket Parse(string xml) => Parse(xml, LoadOptions.None);
        public static XmpPacket Parse(string xml, LoadOptions how) => Load(XDocument.Parse(xml.Trim('\0', '\uFEFF', ' ', '\r', '\n', '\t'), how));
        public static XmpPacket TryParse(string xml) => Or(() => Parse(xml));
        public static XmpPacket TryParse(string xml, LoadOptions how) => Or(() => Parse(xml, how));
        public static XmpPacket TryParse(byte[] xmlUtf) => TryParse(xmlUtf, LoadOptions.None);
        public static XmpPacket TryParse(byte[] xmlUtf, LoadOptions how) => TryParse(xmlUtf, 0, xmlUtf.Length, how);
        public static XmpPacket TryParse(byte[] xmlUtf, int startIndex, int length) => TryParse(xmlUtf, startIndex, length, LoadOptions.None);
        public static XmpPacket TryParse(byte[] xmlUtf, int startIndex, int length, LoadOptions how) => Or(() => TryParse(new MemoryStream(xmlUtf, startIndex, length), how));
        public static XmpPacket TryParse(Stream stream) => TryParse(stream, LoadOptions.None);
        public static XmpPacket TryParse(Stream stream, LoadOptions how) => Or(() => { using var reader = new StreamReader(stream, Encoding.UTF8, true, 4096, true); return Parse(reader.ReadToEnd(), how); });
        public static XmpPacket LoadFromApp1Block(byte[] b) => LoadFromApp1Block(b, 0, b.Length, LoadOptions.None);
        public static XmpPacket LoadFromApp1Block(byte[] b, LoadOptions how) => LoadFromApp1Block(b, 0, b.Length, how);
        public static XmpPacket LoadFromApp1Block(byte[] b, int startIndex, int length) => LoadFromApp1Block(b, startIndex, length, LoadOptions.None);
        public static XmpPacket LoadFromApp1Block(byte[] b, int startIndex, int length, LoadOptions how) => b.AsSpan(startIndex, length).StartsWith(_start)
            ? TryParse(b, startIndex + _start.Length, length - _start.Length, how) ?? throw new FormatException("no XMP") : throw new FormatException("no XMP");
        public static XmpPacket TryLoadFromApp1Block(byte[] b) => Or(() => LoadFromApp1Block(b));
        public static XmpPacket TryLoadFromApp1Block(byte[] b, LoadOptions how) => Or(() => LoadFromApp1Block(b, how));
        public static XmpPacket TryLoadFromApp1Block(byte[] b, int startIndex, int length) => Or(() => LoadFromApp1Block(b, startIndex, length));
        public static XmpPacket TryLoadFromApp1Block(byte[] b, int startIndex, int length, LoadOptions how) => Or(() => LoadFromApp1Block(b, startIndex, length, how));
    }
}

namespace PaintDotNet
{
    public enum ExifTagType : ushort { Byte = 1, Ascii = 2, Short = 3, Long = 4, Rational = 5, Undefined = 7, SLong = 9, SRational = 10 }
    public enum ExifTagID : short
    {
        ImageWidth = 256, ImageLength = 257, BitsPerSample = 258, Compression = 259, PhotometricInterpretation = 262, Orientation = 274, SamplesPerPixel = 277, PlanarConfiguration = 284, YCbCrSubSampling = 530,
        YCbCrPositioning = 531, XResolution = 282, YResolution = 283, ResolutionUnit = 296, StripOffsets = 273, RowsPerStrip = 278, StripByteCounts = 279, JPEGInterchangeFormat = 513, JPEGInterchangeFormatLength = 514,
        TransferFunction = 301, WhitePoint = 318, PrimaryChromaticities = 319, YCbCrCoefficients = 529, ReferenceBlackWhite = 532, ThumbnailOffset = 513, ThumbnailLength = 514, DateTime = 306, ImageDescription = 270,
        Make = 271, Model = 272, Software = 305, Artist = 315, ThumbnailData = 20507, IccProfileData = -30861, Copyright = -32104,
    }

    // The same for the items of GDI+.
    public static class Exif
    {
        static byte[] Raw<T>(params T[] v) where T : unmanaged => MemoryMarshal.AsBytes<T>(v).ToArray();
        static T First<T>(PropertyItem pi) where T : unmanaged => MemoryMarshal.Read<T>(pi.Value);
        public static PropertyItem CreatePropertyItem(ExifTagID id, ExifTagType type, byte[] data) => CreatePropertyItem((short)id, type, data);
        public static PropertyItem CreatePropertyItem(short id, ExifTagType type, byte[] data)
        {
            var made = (PropertyItem)RuntimeHelpers.GetUninitializedObject(typeof(PropertyItem));
            made.Id = unchecked((ushort)id); made.Type = (short)type; made.Len = data.Length; made.Value = (byte[])data.Clone();
            return made;
        }
        public static string DecodeAsciiValue(PropertyItem pi) => Encoding.ASCII.GetString(pi.Value).TrimEnd('\0');
        public static byte[] EncodeAsciiValue(string value) => Encoding.ASCII.GetBytes(value + "\0");
        public static byte DecodeByteValue(PropertyItem pi) => pi.Value[0];
        public static byte[] EncodeByteValue(byte value) => new[] { value };
        public static ushort DecodeShortValue(PropertyItem pi) => First<ushort>(pi);
        public static byte[] EncodeShortValue(ushort value) => Raw(value);
        public static byte[] EncodeShortArray(ushort[] values) => Raw(values);
        public static uint DecodeLongValue(PropertyItem pi) => First<uint>(pi);
        public static byte[] EncodeLongValue(uint value) => Raw(value);
        public static byte[] EncodeLongArray(uint[] values) => Raw(values);
        public static void DecodeRationalValue(PropertyItem pi, out uint numerator, out uint denominator) { numerator = BitConverter.ToUInt32(pi.Value, 0); denominator = BitConverter.ToUInt32(pi.Value, 4); }
        public static byte[] EncodeRationalValue(uint numerator, uint denominator) => Raw(numerator, denominator);
        public static byte[] EncodeRationalArray(IReadOnlyList<uint> n, IReadOnlyList<uint> d) => Raw(n.Zip(d, (a, b) => new[] { a, b }).SelectMany(v => v).ToArray());
        public static byte DecodeUndefinedValue(PropertyItem pi) => pi.Value[0];
        public static byte[] EncodeUndefinedValue(byte value) => new[] { value };
        public static int DecodeSLongValue(PropertyItem pi) => First<int>(pi);
        public static byte[] EncodeSLongValue(int value) => Raw(value);
        public static byte[] EncodeSLongArray(int[] values) => Raw(values);
        public static void DecodeRationalValue(PropertyItem pi, out int numerator, out int denominator) { numerator = BitConverter.ToInt32(pi.Value, 0); denominator = BitConverter.ToInt32(pi.Value, 4); }
        public static byte[] EncodeSRationalValue(int numerator, int denominator) => Raw(numerator, denominator);
        public static byte[] EncodeSRationalArray(IReadOnlyList<int> n, IReadOnlyList<int> d) => Raw(n.Zip(d, (a, b) => new[] { a, b }).SelectMany(v => v).ToArray());
        public static PropertyItem CreateAscii(ExifTagID id, string value) => CreateAscii((short)id, value);
        public static PropertyItem CreateAscii(short id, string value) => CreatePropertyItem(id, ExifTagType.Ascii, EncodeAsciiValue(value));
        public static PropertyItem CreateByte(ExifTagID id, byte value) => CreateByte((short)id, value);
        public static PropertyItem CreateByte(short id, byte value) => CreatePropertyItem(id, ExifTagType.Byte, EncodeByteValue(value));
        public static PropertyItem CreateShort(ExifTagID id, ushort value) => CreateShort((short)id, value);
        public static PropertyItem CreateShort(short id, ushort value) => CreatePropertyItem(id, ExifTagType.Short, EncodeShortValue(value));
        public static PropertyItem CreateLong(ExifTagID id, uint value) => CreateLong((short)id, value);
        public static PropertyItem CreateLong(short id, uint value) => CreatePropertyItem(id, ExifTagType.Long, EncodeLongValue(value));
        public static PropertyItem CreateRational(ExifTagID id, uint numerator, uint denominator) => CreateRational((short)id, numerator, denominator);
        public static PropertyItem CreateRational(short id, uint numerator, uint denominator) => CreatePropertyItem(id, ExifTagType.Rational, EncodeRationalValue(numerator, denominator));
        public static PropertyItem CreateUndefined(ExifTagID id, byte value) => CreateUndefined((short)id, value);
        public static PropertyItem CreateUndefined(short id, byte value) => CreatePropertyItem(id, ExifTagType.Undefined, EncodeUndefinedValue(value));
        public static PropertyItem CreateSLong(ExifTagID id, int value) => CreateSLong((short)id, value);
        public static PropertyItem CreateSLong(short id, int value) => CreatePropertyItem(id, ExifTagType.SLong, EncodeSLongValue(value));
        public static PropertyItem CreateSRational(ExifTagID id, int numerator, int denominator) => CreateSRational((short)id, numerator, denominator);
        public static PropertyItem CreateSRational(short id, int numerator, int denominator) => CreatePropertyItem(id, ExifTagType.SRational, EncodeSRationalValue(numerator, denominator));
    }

    public sealed class Metadata : ICloneable
    {
        public const string ExifSectionName = "$exif", IptcSectionName = "$iptc", UserSectionName = "$user", XmpSectionName = "$xmp", SectionSeparator = ".";
        readonly Dictionary<string, Dictionary<string, string>> _words = new();
        readonly List<ExifPropertyItem> _exif = new();
        readonly List<IptcPropertyItem> _iptc = new();
        XmpPacket _xmp;
        internal Metadata() { }
        public event EventHandler Changing;
        public event EventHandler Changed;
        void Change(Action how) { Changing?.Invoke(this, EventArgs.Empty); how(); Changed?.Invoke(this, EventArgs.Empty); }
        public void Clear() => Change(() => { _words.Clear(); _exif.Clear(); _iptc.Clear(); _xmp = null; });
        public Metadata Clone() { var made = new Metadata(); made.Take(this); return made; }
        object ICloneable.Clone() => Clone();
        void Take(Metadata from)
        {
            _words.Clear(); foreach (var (section, all) in from._words) _words[section] = new(all);
            _exif.Clear(); _exif.AddRange(from._exif); _iptc.Clear(); _iptc.AddRange(from._iptc); _xmp = from._xmp;
        }
        public void ReplaceWithDataFrom(Metadata source) => Change(() => Take(source));
        public string[] GetSections() => _words.Keys.Concat(_exif.Count > 0 ? new[] { ExifSectionName } : Array.Empty<string>()).Concat(_iptc.Count > 0 ? new[] { IptcSectionName } : Array.Empty<string>()).Distinct().ToArray();
        public string[] GetNames(string section) => _words.TryGetValue(section, out var all) ? all.Keys.ToArray() : Array.Empty<string>();
        public string[] GetKeys(string section) => GetNames(section);
        public string GetValue(string section, string name) => _words.TryGetValue(section, out var all) && all.TryGetValue(name, out var it) ? it : null;
        public void SetValue(string section, string name, string value) => Change(() => { if (!_words.TryGetValue(section, out var all)) _words[section] = all = new(); all[name] = value; });
        public void RemoveValue(string section, string name) => Change(() => { if (_words.TryGetValue(section, out var all) && all.Remove(name) && all.Count == 0) _words.Remove(section); });
        public string GetUserValue(string name) => GetValue(UserSectionName, name);
        public void SetUserValue(string name, string value) => SetValue(UserSectionName, name, value);
        public void RemoveUserValue(string name) => RemoveValue(UserSectionName, name);

        public ExifPropertyPath[] GetExifPropertyPaths() => _exif.Select(i => i.Path).Distinct().ToArray();
        public ExifPropertyItem[] GetExifPropertyItems() => _exif.ToArray();
        public ExifPropertyItem[] GetExifPropertyItems(ExifSection section, ushort tagID) => _exif.Where(i => i.Path == new ExifPropertyPath(section, tagID)).ToArray();
        public void AddExifPropertyItem(ExifSection section, ushort tagID, ExifValue value) => Change(() => _exif.Add(new(section, tagID, value)));
        public void AddExifPropertyItems(ExifSection section, ushort tagID, IEnumerable<ExifValue> values) => Change(() => _exif.AddRange(values.Select(v => new ExifPropertyItem(section, tagID, v))));
        public void ReplaceExifPropertyItems(ExifSection section, ushort tagID, ExifValue value) => ReplaceExifPropertyItems(section, tagID, new[] { value });
        public void ReplaceExifPropertyItems(ExifSection section, ushort tagID, IEnumerable<ExifValue> values) => Change(() => { var new_ = values.ToArray(); _exif.RemoveAll(i => i.Path == new ExifPropertyPath(section, tagID)); _exif.AddRange(new_.Select(v => new ExifPropertyItem(section, tagID, v))); });
        public bool RemoveExifPropertyItems(ExifSection section, ushort tagID) { int n = 0; Change(() => n = _exif.RemoveAll(i => i.Path == new ExifPropertyPath(section, tagID))); return n > 0; }

        public void AddIptcPropertyItem(IptcPropertyItem propertyItem) => Change(() => _iptc.Add(propertyItem));
        public void AddIptcPropertyItems(IEnumerable<IptcPropertyItem> propertyItems) => Change(() => _iptc.AddRange(propertyItems));
        public void RemoveIptcPropertyItems(IptcPropertyItem propertyItem) => Change(() => _iptc.RemoveAll(i => i == propertyItem));
        public bool RemoveIptcPropertyItems(IptcPropertyKey key) { int n = 0; Change(() => n = _iptc.RemoveAll(i => i.Key == key)); return n > 0; }
        public IptcPropertyItem[] GetIptcPropertyItems() => _iptc.ToArray();
        public XmpPacket TryGetXmpPacket() => _xmp;
        public void SetXmpPacket(XmpPacket packet) => Change(() => _xmp = packet);
        public void RemoveXmpPacket() => Change(() => _xmp = null);

        // (the older way: items of GDI+, which know no sections)
        static ExifSection Where(int id) => id is > 0 and < 32 ? ExifSection.GpsInfo : id is 33434 or 33437 or 34850 or 34852 or 34855 or 34856 or >= 36864 and < 42240 ? ExifSection.Photo : ExifSection.Image;
        static PropertyItem Old(ExifPropertyItem i) => Exif.CreatePropertyItem(unchecked((short)i.Path.TagID), (ExifTagType)(ushort)i.Value.Type, i.Value.Bytes);
        static ExifPropertyItem New(PropertyItem i) => new(Where(i.Id & 0xffff), (ushort)i.Id, new ExifValue((ExifValueType)i.Type, i.Value ?? Array.Empty<byte>()));
        public PropertyItem[] GetExifValues(ExifTagID id) => GetExifValues((short)id);
        public PropertyItem[] GetExifValues(short id) => _exif.Where(i => i.Path.TagID == unchecked((ushort)id)).Select(Old).ToArray();
        public void AddExifValues(PropertyItem[] items) => Change(() => _exif.AddRange(items.Select(New)));
        public void RemoveExifValues(ExifTagID id) => RemoveExifValues((short)id);
        public void RemoveExifValues(short id) => Change(() => _exif.RemoveAll(i => i.Path.TagID == unchecked((ushort)id)));
        public void ReplaceExifValues(ExifTagID id, PropertyItem[] items) => ReplaceExifValues((short)id, items);
        public void ReplaceExifValues(short id, PropertyItem[] items) { RemoveExifValues(id); AddExifValues(items); }
    }

    public static class MetadataExtensions
    {
        public static void AddExifPropertyItem(this Metadata m, ExifPropertyItem i) => m.AddExifPropertyItem(i.Path.Section, i.Path.TagID, i.Value);
        public static void AddExifPropertyItems(this Metadata m, IEnumerable<ExifPropertyItem> all) { foreach (var i in all) m.AddExifPropertyItem(i); }
        public static ExifPropertyItem[] GetExifPropertyItems(this Metadata m, ExifPropertyKey key) => m.GetExifPropertyItems(key.Path);
        public static ExifPropertyItem[] GetExifPropertyItems(this Metadata m, ExifPropertyPath path) => m.GetExifPropertyItems(path.Section, path.TagID);
        public static void ReplaceExifPropertyItems(this Metadata m, ExifPropertyKey key, ExifValue value) => m.ReplaceExifPropertyItems(key.Path, value);
        public static void ReplaceExifPropertyItems(this Metadata m, ExifPropertyPath path, ExifValue value) => m.ReplaceExifPropertyItems(path.Section, path.TagID, value);
        public static void ReplaceExifPropertyItems(this Metadata m, ExifPropertyItem i) => m.ReplaceExifPropertyItems(i.Path, i.Value);
        public static void ReplaceExifPropertyItems(this Metadata m, ExifPropertyKey key, IEnumerable<ExifValue> values) => m.ReplaceExifPropertyItems(key.Path, values);
        public static void ReplaceExifPropertyItems(this Metadata m, ExifPropertyPath path, IEnumerable<ExifValue> values) => m.ReplaceExifPropertyItems(path.Section, path.TagID, values);
        public static bool RemoveExifPropertyItems(this Metadata m, ExifPropertyKey key) => m.RemoveExifPropertyItems(key.Path);
        public static bool RemoveExifPropertyItems(this Metadata m, ExifPropertyPath path) => m.RemoveExifPropertyItems(path.Section, path.TagID);
    }
}
