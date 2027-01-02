// Written by a small script: functions that there are for two, three, four ... values.
using System;
using System.Collections.Generic;

namespace PaintDotNet
{
    public static partial class MathUtil
    {
        public static T Min<T>(T v1, T v2) where T : IComparable<T> { if (v2.CompareTo(v1) < 0) v1 = v2; return v1; }
        public static T Min<T>(T v1, T v2, T v3) where T : IComparable<T> { if (v2.CompareTo(v1) < 0) v1 = v2; if (v3.CompareTo(v1) < 0) v1 = v3; return v1; }
        public static T Min<T>(T v1, T v2, T v3, T v4) where T : IComparable<T> { if (v2.CompareTo(v1) < 0) v1 = v2; if (v3.CompareTo(v1) < 0) v1 = v3; if (v4.CompareTo(v1) < 0) v1 = v4; return v1; }
        public static T Min<T>(T v1, T v2, T v3, T v4, T v5) where T : IComparable<T> { if (v2.CompareTo(v1) < 0) v1 = v2; if (v3.CompareTo(v1) < 0) v1 = v3; if (v4.CompareTo(v1) < 0) v1 = v4; if (v5.CompareTo(v1) < 0) v1 = v5; return v1; }
        public static T Min<T>(T v1, T v2, T v3, T v4, T v5, T v6) where T : IComparable<T> { if (v2.CompareTo(v1) < 0) v1 = v2; if (v3.CompareTo(v1) < 0) v1 = v3; if (v4.CompareTo(v1) < 0) v1 = v4; if (v5.CompareTo(v1) < 0) v1 = v5; if (v6.CompareTo(v1) < 0) v1 = v6; return v1; }
        public static T Min<T>(T v1, T v2, T v3, T v4, T v5, T v6, T v7) where T : IComparable<T> { if (v2.CompareTo(v1) < 0) v1 = v2; if (v3.CompareTo(v1) < 0) v1 = v3; if (v4.CompareTo(v1) < 0) v1 = v4; if (v5.CompareTo(v1) < 0) v1 = v5; if (v6.CompareTo(v1) < 0) v1 = v6; if (v7.CompareTo(v1) < 0) v1 = v7; return v1; }
        public static T Min<T>(T v1, T v2, T v3, T v4, T v5, T v6, T v7, T v8) where T : IComparable<T> { if (v2.CompareTo(v1) < 0) v1 = v2; if (v3.CompareTo(v1) < 0) v1 = v3; if (v4.CompareTo(v1) < 0) v1 = v4; if (v5.CompareTo(v1) < 0) v1 = v5; if (v6.CompareTo(v1) < 0) v1 = v6; if (v7.CompareTo(v1) < 0) v1 = v7; if (v8.CompareTo(v1) < 0) v1 = v8; return v1; }
        public static T Max<T>(T v1, T v2) where T : IComparable<T> { if (v2.CompareTo(v1) > 0) v1 = v2; return v1; }
        public static T Max<T>(T v1, T v2, T v3) where T : IComparable<T> { if (v2.CompareTo(v1) > 0) v1 = v2; if (v3.CompareTo(v1) > 0) v1 = v3; return v1; }
        public static T Max<T>(T v1, T v2, T v3, T v4) where T : IComparable<T> { if (v2.CompareTo(v1) > 0) v1 = v2; if (v3.CompareTo(v1) > 0) v1 = v3; if (v4.CompareTo(v1) > 0) v1 = v4; return v1; }
        public static T Max<T>(T v1, T v2, T v3, T v4, T v5) where T : IComparable<T> { if (v2.CompareTo(v1) > 0) v1 = v2; if (v3.CompareTo(v1) > 0) v1 = v3; if (v4.CompareTo(v1) > 0) v1 = v4; if (v5.CompareTo(v1) > 0) v1 = v5; return v1; }
        public static T Max<T>(T v1, T v2, T v3, T v4, T v5, T v6) where T : IComparable<T> { if (v2.CompareTo(v1) > 0) v1 = v2; if (v3.CompareTo(v1) > 0) v1 = v3; if (v4.CompareTo(v1) > 0) v1 = v4; if (v5.CompareTo(v1) > 0) v1 = v5; if (v6.CompareTo(v1) > 0) v1 = v6; return v1; }
        public static T Max<T>(T v1, T v2, T v3, T v4, T v5, T v6, T v7) where T : IComparable<T> { if (v2.CompareTo(v1) > 0) v1 = v2; if (v3.CompareTo(v1) > 0) v1 = v3; if (v4.CompareTo(v1) > 0) v1 = v4; if (v5.CompareTo(v1) > 0) v1 = v5; if (v6.CompareTo(v1) > 0) v1 = v6; if (v7.CompareTo(v1) > 0) v1 = v7; return v1; }
        public static T Max<T>(T v1, T v2, T v3, T v4, T v5, T v6, T v7, T v8) where T : IComparable<T> { if (v2.CompareTo(v1) > 0) v1 = v2; if (v3.CompareTo(v1) > 0) v1 = v3; if (v4.CompareTo(v1) > 0) v1 = v4; if (v5.CompareTo(v1) > 0) v1 = v5; if (v6.CompareTo(v1) > 0) v1 = v6; if (v7.CompareTo(v1) > 0) v1 = v7; if (v8.CompareTo(v1) > 0) v1 = v8; return v1; }
    }
    public static partial class HashCodeUtil
    {
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17, int h18) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17, h18);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17, int h18, int h19) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17, h18, h19);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17, int h18, int h19, int h20) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17, h18, h19, h20);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17, int h18, int h19, int h20, int h21) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17, h18, h19, h20, h21);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17, int h18, int h19, int h20, int h21, int h22) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17, h18, h19, h20, h21, h22);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17, int h18, int h19, int h20, int h21, int h22, int h23) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17, h18, h19, h20, h21, h22, h23);
        public static int CombineHashCodes(int h1, int h2, int h3, int h4, int h5, int h6, int h7, int h8, int h9, int h10, int h11, int h12, int h13, int h14, int h15, int h16, int h17, int h18, int h19, int h20, int h21, int h22, int h23, int h24) => CombineHashCodes(CombineHashCodes(h1, h2, h3, h4, h5, h6, h7, h8, h9, h10, h11, h12, h13, h14, h15, h16), h17, h18, h19, h20, h21, h22, h23, h24);
    }
    public static partial class TupleStruct
    {
        public static TupleStruct<T1, T2, T3> Create<T1, T2, T3>(T1 item1, T2 item2, T3 item3) => new(item1, item2, item3);
        public static TupleStruct<T1, T2, T3, T4> Create<T1, T2, T3, T4>(T1 item1, T2 item2, T3 item3, T4 item4) => new(item1, item2, item3, item4);
        public static TupleStruct<T1, T2, T3, T4, T5> Create<T1, T2, T3, T4, T5>(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5) => new(item1, item2, item3, item4, item5);
        public static TupleStruct<T1, T2, T3, T4, T5, T6> Create<T1, T2, T3, T4, T5, T6>(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5, T6 item6) => new(item1, item2, item3, item4, item5, item6);
        public static TupleStruct<T1, T2, T3, T4, T5, T6, T7> Create<T1, T2, T3, T4, T5, T6, T7>(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5, T6 item6, T7 item7) => new(item1, item2, item3, item4, item5, item6, item7);
        public static TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> Create<T1, T2, T3, T4, T5, T6, T7, T8>(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5, T6 item6, T7 item7, T8 item8) => new(item1, item2, item3, item4, item5, item6, item7, item8);
    }
    public partial struct TupleStruct<T1, T2> : IEquatable<TupleStruct<T1, T2>>
    {
        public void Deconstruct(out T1 item1, out T2 item2) { item1 = Item1; item2 = Item2; }
        public bool Equals(TupleStruct<T1, T2> o) => EqualityComparer<T1>.Default.Equals(Item1, o.Item1) && EqualityComparer<T2>.Default.Equals(Item2, o.Item2);
        public override bool Equals(object o) => o is TupleStruct<T1, T2> it && Equals(it);
        public override int GetHashCode() => (Item1, Item2).GetHashCode();
        public static bool operator ==(TupleStruct<T1, T2> a, TupleStruct<T1, T2> b) => a.Equals(b);
        public static bool operator !=(TupleStruct<T1, T2> a, TupleStruct<T1, T2> b) => !a.Equals(b);
    }
    public partial struct TupleStruct<T1, T2, T3> : IEquatable<TupleStruct<T1, T2, T3>>
    {
        public T1 Item1 { get; }
        public T2 Item2 { get; }
        public T3 Item3 { get; }
        public TupleStruct(T1 item1, T2 item2, T3 item3) { Item1 = item1; Item2 = item2; Item3 = item3; }
        public static implicit operator TupleStruct<T1, T2, T3>((T1, T2, T3) from) => new(from.Item1, from.Item2, from.Item3);
        public static implicit operator TupleStruct<T1, T2, T3>(Tuple<T1, T2, T3> from) => new(from.Item1, from.Item2, from.Item3);
        public static implicit operator Tuple<T1, T2, T3>(TupleStruct<T1, T2, T3> from) => new(from.Item1, from.Item2, from.Item3);
        public void Deconstruct(out T1 item1, out T2 item2, out T3 item3) { item1 = Item1; item2 = Item2; item3 = Item3; }
        public bool Equals(TupleStruct<T1, T2, T3> o) => EqualityComparer<T1>.Default.Equals(Item1, o.Item1) && EqualityComparer<T2>.Default.Equals(Item2, o.Item2) && EqualityComparer<T3>.Default.Equals(Item3, o.Item3);
        public override bool Equals(object o) => o is TupleStruct<T1, T2, T3> it && Equals(it);
        public override int GetHashCode() => (Item1, Item2, Item3).GetHashCode();
        public static bool operator ==(TupleStruct<T1, T2, T3> a, TupleStruct<T1, T2, T3> b) => a.Equals(b);
        public static bool operator !=(TupleStruct<T1, T2, T3> a, TupleStruct<T1, T2, T3> b) => !a.Equals(b);
    }
    public partial struct TupleStruct<T1, T2, T3, T4> : IEquatable<TupleStruct<T1, T2, T3, T4>>
    {
        public T1 Item1 { get; }
        public T2 Item2 { get; }
        public T3 Item3 { get; }
        public T4 Item4 { get; }
        public TupleStruct(T1 item1, T2 item2, T3 item3, T4 item4) { Item1 = item1; Item2 = item2; Item3 = item3; Item4 = item4; }
        public static implicit operator TupleStruct<T1, T2, T3, T4>((T1, T2, T3, T4) from) => new(from.Item1, from.Item2, from.Item3, from.Item4);
        public static implicit operator TupleStruct<T1, T2, T3, T4>(Tuple<T1, T2, T3, T4> from) => new(from.Item1, from.Item2, from.Item3, from.Item4);
        public static implicit operator Tuple<T1, T2, T3, T4>(TupleStruct<T1, T2, T3, T4> from) => new(from.Item1, from.Item2, from.Item3, from.Item4);
        public void Deconstruct(out T1 item1, out T2 item2, out T3 item3, out T4 item4) { item1 = Item1; item2 = Item2; item3 = Item3; item4 = Item4; }
        public bool Equals(TupleStruct<T1, T2, T3, T4> o) => EqualityComparer<T1>.Default.Equals(Item1, o.Item1) && EqualityComparer<T2>.Default.Equals(Item2, o.Item2) && EqualityComparer<T3>.Default.Equals(Item3, o.Item3) && EqualityComparer<T4>.Default.Equals(Item4, o.Item4);
        public override bool Equals(object o) => o is TupleStruct<T1, T2, T3, T4> it && Equals(it);
        public override int GetHashCode() => (Item1, Item2, Item3, Item4).GetHashCode();
        public static bool operator ==(TupleStruct<T1, T2, T3, T4> a, TupleStruct<T1, T2, T3, T4> b) => a.Equals(b);
        public static bool operator !=(TupleStruct<T1, T2, T3, T4> a, TupleStruct<T1, T2, T3, T4> b) => !a.Equals(b);
    }
    public partial struct TupleStruct<T1, T2, T3, T4, T5> : IEquatable<TupleStruct<T1, T2, T3, T4, T5>>
    {
        public T1 Item1 { get; }
        public T2 Item2 { get; }
        public T3 Item3 { get; }
        public T4 Item4 { get; }
        public T5 Item5 { get; }
        public TupleStruct(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5) { Item1 = item1; Item2 = item2; Item3 = item3; Item4 = item4; Item5 = item5; }
        public static implicit operator TupleStruct<T1, T2, T3, T4, T5>((T1, T2, T3, T4, T5) from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5);
        public static implicit operator TupleStruct<T1, T2, T3, T4, T5>(Tuple<T1, T2, T3, T4, T5> from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5);
        public static implicit operator Tuple<T1, T2, T3, T4, T5>(TupleStruct<T1, T2, T3, T4, T5> from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5);
        public void Deconstruct(out T1 item1, out T2 item2, out T3 item3, out T4 item4, out T5 item5) { item1 = Item1; item2 = Item2; item3 = Item3; item4 = Item4; item5 = Item5; }
        public bool Equals(TupleStruct<T1, T2, T3, T4, T5> o) => EqualityComparer<T1>.Default.Equals(Item1, o.Item1) && EqualityComparer<T2>.Default.Equals(Item2, o.Item2) && EqualityComparer<T3>.Default.Equals(Item3, o.Item3) && EqualityComparer<T4>.Default.Equals(Item4, o.Item4) && EqualityComparer<T5>.Default.Equals(Item5, o.Item5);
        public override bool Equals(object o) => o is TupleStruct<T1, T2, T3, T4, T5> it && Equals(it);
        public override int GetHashCode() => (Item1, Item2, Item3, Item4, Item5).GetHashCode();
        public static bool operator ==(TupleStruct<T1, T2, T3, T4, T5> a, TupleStruct<T1, T2, T3, T4, T5> b) => a.Equals(b);
        public static bool operator !=(TupleStruct<T1, T2, T3, T4, T5> a, TupleStruct<T1, T2, T3, T4, T5> b) => !a.Equals(b);
    }
    public partial struct TupleStruct<T1, T2, T3, T4, T5, T6> : IEquatable<TupleStruct<T1, T2, T3, T4, T5, T6>>
    {
        public T1 Item1 { get; }
        public T2 Item2 { get; }
        public T3 Item3 { get; }
        public T4 Item4 { get; }
        public T5 Item5 { get; }
        public T6 Item6 { get; }
        public TupleStruct(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5, T6 item6) { Item1 = item1; Item2 = item2; Item3 = item3; Item4 = item4; Item5 = item5; Item6 = item6; }
        public static implicit operator TupleStruct<T1, T2, T3, T4, T5, T6>((T1, T2, T3, T4, T5, T6) from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5, from.Item6);
        public static implicit operator TupleStruct<T1, T2, T3, T4, T5, T6>(Tuple<T1, T2, T3, T4, T5, T6> from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5, from.Item6);
        public static implicit operator Tuple<T1, T2, T3, T4, T5, T6>(TupleStruct<T1, T2, T3, T4, T5, T6> from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5, from.Item6);
        public void Deconstruct(out T1 item1, out T2 item2, out T3 item3, out T4 item4, out T5 item5, out T6 item6) { item1 = Item1; item2 = Item2; item3 = Item3; item4 = Item4; item5 = Item5; item6 = Item6; }
        public bool Equals(TupleStruct<T1, T2, T3, T4, T5, T6> o) => EqualityComparer<T1>.Default.Equals(Item1, o.Item1) && EqualityComparer<T2>.Default.Equals(Item2, o.Item2) && EqualityComparer<T3>.Default.Equals(Item3, o.Item3) && EqualityComparer<T4>.Default.Equals(Item4, o.Item4) && EqualityComparer<T5>.Default.Equals(Item5, o.Item5) && EqualityComparer<T6>.Default.Equals(Item6, o.Item6);
        public override bool Equals(object o) => o is TupleStruct<T1, T2, T3, T4, T5, T6> it && Equals(it);
        public override int GetHashCode() => (Item1, Item2, Item3, Item4, Item5, Item6).GetHashCode();
        public static bool operator ==(TupleStruct<T1, T2, T3, T4, T5, T6> a, TupleStruct<T1, T2, T3, T4, T5, T6> b) => a.Equals(b);
        public static bool operator !=(TupleStruct<T1, T2, T3, T4, T5, T6> a, TupleStruct<T1, T2, T3, T4, T5, T6> b) => !a.Equals(b);
    }
    public partial struct TupleStruct<T1, T2, T3, T4, T5, T6, T7> : IEquatable<TupleStruct<T1, T2, T3, T4, T5, T6, T7>>
    {
        public T1 Item1 { get; }
        public T2 Item2 { get; }
        public T3 Item3 { get; }
        public T4 Item4 { get; }
        public T5 Item5 { get; }
        public T6 Item6 { get; }
        public T7 Item7 { get; }
        public TupleStruct(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5, T6 item6, T7 item7) { Item1 = item1; Item2 = item2; Item3 = item3; Item4 = item4; Item5 = item5; Item6 = item6; Item7 = item7; }
        public static implicit operator TupleStruct<T1, T2, T3, T4, T5, T6, T7>((T1, T2, T3, T4, T5, T6, T7) from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5, from.Item6, from.Item7);
        public static implicit operator TupleStruct<T1, T2, T3, T4, T5, T6, T7>(Tuple<T1, T2, T3, T4, T5, T6, T7> from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5, from.Item6, from.Item7);
        public static implicit operator Tuple<T1, T2, T3, T4, T5, T6, T7>(TupleStruct<T1, T2, T3, T4, T5, T6, T7> from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5, from.Item6, from.Item7);
        public void Deconstruct(out T1 item1, out T2 item2, out T3 item3, out T4 item4, out T5 item5, out T6 item6, out T7 item7) { item1 = Item1; item2 = Item2; item3 = Item3; item4 = Item4; item5 = Item5; item6 = Item6; item7 = Item7; }
        public bool Equals(TupleStruct<T1, T2, T3, T4, T5, T6, T7> o) => EqualityComparer<T1>.Default.Equals(Item1, o.Item1) && EqualityComparer<T2>.Default.Equals(Item2, o.Item2) && EqualityComparer<T3>.Default.Equals(Item3, o.Item3) && EqualityComparer<T4>.Default.Equals(Item4, o.Item4) && EqualityComparer<T5>.Default.Equals(Item5, o.Item5) && EqualityComparer<T6>.Default.Equals(Item6, o.Item6) && EqualityComparer<T7>.Default.Equals(Item7, o.Item7);
        public override bool Equals(object o) => o is TupleStruct<T1, T2, T3, T4, T5, T6, T7> it && Equals(it);
        public override int GetHashCode() => (Item1, Item2, Item3, Item4, Item5, Item6, Item7).GetHashCode();
        public static bool operator ==(TupleStruct<T1, T2, T3, T4, T5, T6, T7> a, TupleStruct<T1, T2, T3, T4, T5, T6, T7> b) => a.Equals(b);
        public static bool operator !=(TupleStruct<T1, T2, T3, T4, T5, T6, T7> a, TupleStruct<T1, T2, T3, T4, T5, T6, T7> b) => !a.Equals(b);
    }
    public partial struct TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> : IEquatable<TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8>>
    {
        public T1 Item1 { get; }
        public T2 Item2 { get; }
        public T3 Item3 { get; }
        public T4 Item4 { get; }
        public T5 Item5 { get; }
        public T6 Item6 { get; }
        public T7 Item7 { get; }
        public T8 Item8 { get; }
        public TupleStruct(T1 item1, T2 item2, T3 item3, T4 item4, T5 item5, T6 item6, T7 item7, T8 item8) { Item1 = item1; Item2 = item2; Item3 = item3; Item4 = item4; Item5 = item5; Item6 = item6; Item7 = item7; Item8 = item8; }
        public static implicit operator TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8>((T1, T2, T3, T4, T5, T6, T7, T8) from) => new(from.Item1, from.Item2, from.Item3, from.Item4, from.Item5, from.Item6, from.Item7, from.Item8);
        public void Deconstruct(out T1 item1, out T2 item2, out T3 item3, out T4 item4, out T5 item5, out T6 item6, out T7 item7, out T8 item8) { item1 = Item1; item2 = Item2; item3 = Item3; item4 = Item4; item5 = Item5; item6 = Item6; item7 = Item7; item8 = Item8; }
        public bool Equals(TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> o) => EqualityComparer<T1>.Default.Equals(Item1, o.Item1) && EqualityComparer<T2>.Default.Equals(Item2, o.Item2) && EqualityComparer<T3>.Default.Equals(Item3, o.Item3) && EqualityComparer<T4>.Default.Equals(Item4, o.Item4) && EqualityComparer<T5>.Default.Equals(Item5, o.Item5) && EqualityComparer<T6>.Default.Equals(Item6, o.Item6) && EqualityComparer<T7>.Default.Equals(Item7, o.Item7) && EqualityComparer<T8>.Default.Equals(Item8, o.Item8);
        public override bool Equals(object o) => o is TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> it && Equals(it);
        public override int GetHashCode() => (Item1, Item2, Item3, Item4, Item5, Item6, Item7, Item8).GetHashCode();
        public static bool operator ==(TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> a, TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> b) => a.Equals(b);
        public static bool operator !=(TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> a, TupleStruct<T1, T2, T3, T4, T5, T6, T7, T8> b) => !a.Equals(b);
    }
    public static unsafe class RegionPtr
    {
        public static void VerifyEqualHeights<T1, T2>(RegionPtr<T1> region1, RegionPtr<T2> region2) where T1 : unmanaged where T2 : unmanaged { if (region1.Height != region2.Height) throw new ArgumentException("The pictures have different sizes"); }
        public static void AssertEqualHeights<T1, T2>(RegionPtr<T1> region1, RegionPtr<T2> region2) where T1 : unmanaged where T2 : unmanaged { if (region1.Height != region2.Height) throw new ArgumentException("The pictures have different sizes"); }
        public static void VerifyEqualSizes<T1, T2>(RegionPtr<T1> region1, RegionPtr<T2> region2) where T1 : unmanaged where T2 : unmanaged { if (region1.Size != region2.Size) throw new ArgumentException("The pictures have different sizes"); }
        public static void AssertEqualSizes<T1, T2>(RegionPtr<T1> region1, RegionPtr<T2> region2) where T1 : unmanaged where T2 : unmanaged { if (region1.Size != region2.Size) throw new ArgumentException("The pictures have different sizes"); }
        public static RegionRowPtrEnumerator<T1, T2> EnumerateRowsMultiple<T1, T2>(RegionPtr<T1> region1, RegionPtr<T2> region2) where T1 : unmanaged where T2 : unmanaged { VerifyEqualHeights(region1, region2); return new(region1, region2); }
        public static bool AreSameSizeContiguousMatches<T>(RegionPtr<T> region1, RegionPtr<T> region2) where T : unmanaged => region2.Size == region1.Size && region1.Stride == region1.Width * sizeof(T) && region2.Stride == region2.Width * sizeof(T);
        public static void VerifyEqualHeights<T1, T2, T3>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged { if (region1.Height != region2.Height || region1.Height != region3.Height) throw new ArgumentException("The pictures have different sizes"); }
        public static void AssertEqualHeights<T1, T2, T3>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged { if (region1.Height != region2.Height || region1.Height != region3.Height) throw new ArgumentException("The pictures have different sizes"); }
        public static void VerifyEqualSizes<T1, T2, T3>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged { if (region1.Size != region2.Size || region1.Size != region3.Size) throw new ArgumentException("The pictures have different sizes"); }
        public static void AssertEqualSizes<T1, T2, T3>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged { if (region1.Size != region2.Size || region1.Size != region3.Size) throw new ArgumentException("The pictures have different sizes"); }
        public static RegionRowPtrEnumerator<T1, T2, T3> EnumerateRowsMultiple<T1, T2, T3>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged { VerifyEqualHeights(region1, region2, region3); return new(region1, region2, region3); }
        public static bool AreSameSizeContiguousMatches<T>(RegionPtr<T> region1, RegionPtr<T> region2, RegionPtr<T> region3) where T : unmanaged => region2.Size == region1.Size && region3.Size == region1.Size && region1.Stride == region1.Width * sizeof(T) && region2.Stride == region2.Width * sizeof(T) && region3.Stride == region3.Width * sizeof(T);
        public static void VerifyEqualHeights<T1, T2, T3, T4>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3, RegionPtr<T4> region4) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged where T4 : unmanaged { if (region1.Height != region2.Height || region1.Height != region3.Height || region1.Height != region4.Height) throw new ArgumentException("The pictures have different sizes"); }
        public static void AssertEqualHeights<T1, T2, T3, T4>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3, RegionPtr<T4> region4) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged where T4 : unmanaged { if (region1.Height != region2.Height || region1.Height != region3.Height || region1.Height != region4.Height) throw new ArgumentException("The pictures have different sizes"); }
        public static void VerifyEqualSizes<T1, T2, T3, T4>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3, RegionPtr<T4> region4) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged where T4 : unmanaged { if (region1.Size != region2.Size || region1.Size != region3.Size || region1.Size != region4.Size) throw new ArgumentException("The pictures have different sizes"); }
        public static void AssertEqualSizes<T1, T2, T3, T4>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3, RegionPtr<T4> region4) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged where T4 : unmanaged { if (region1.Size != region2.Size || region1.Size != region3.Size || region1.Size != region4.Size) throw new ArgumentException("The pictures have different sizes"); }
        public static RegionRowPtrEnumerator<T1, T2, T3, T4> EnumerateRowsMultiple<T1, T2, T3, T4>(RegionPtr<T1> region1, RegionPtr<T2> region2, RegionPtr<T3> region3, RegionPtr<T4> region4) where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged where T4 : unmanaged { VerifyEqualHeights(region1, region2, region3, region4); return new(region1, region2, region3, region4); }
    }
    public unsafe struct RegionRowPtrEnumerator<T1, T2> where T1 : unmanaged where T2 : unmanaged
    {
        readonly RegionPtr<T1> _1;
        readonly RegionPtr<T2> _2;
        int _y;
        internal RegionRowPtrEnumerator(RegionPtr<T1> r1, RegionPtr<T2> r2) { _1 = r1; _2 = r2; _y = -1; }
        public bool MoveNext() => ++_y < _1.Height;
        public RegionRowPtrEnumerator<T1, T2> GetEnumerator() => this;
        public (RegionRowPtr<T1>, RegionRowPtr<T2>) Current => (_1.Rows[_y], _2.Rows[_y]);
    }
    public unsafe struct RegionRowPtrEnumerator<T1, T2, T3> where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged
    {
        readonly RegionPtr<T1> _1;
        readonly RegionPtr<T2> _2;
        readonly RegionPtr<T3> _3;
        int _y;
        internal RegionRowPtrEnumerator(RegionPtr<T1> r1, RegionPtr<T2> r2, RegionPtr<T3> r3) { _1 = r1; _2 = r2; _3 = r3; _y = -1; }
        public bool MoveNext() => ++_y < _1.Height;
        public RegionRowPtrEnumerator<T1, T2, T3> GetEnumerator() => this;
        public (RegionRowPtr<T1>, RegionRowPtr<T2>, RegionRowPtr<T3>) Current => (_1.Rows[_y], _2.Rows[_y], _3.Rows[_y]);
    }
    public unsafe struct RegionRowPtrEnumerator<T1, T2, T3, T4> where T1 : unmanaged where T2 : unmanaged where T3 : unmanaged where T4 : unmanaged
    {
        readonly RegionPtr<T1> _1;
        readonly RegionPtr<T2> _2;
        readonly RegionPtr<T3> _3;
        readonly RegionPtr<T4> _4;
        int _y;
        internal RegionRowPtrEnumerator(RegionPtr<T1> r1, RegionPtr<T2> r2, RegionPtr<T3> r3, RegionPtr<T4> r4) { _1 = r1; _2 = r2; _3 = r3; _4 = r4; _y = -1; }
        public bool MoveNext() => ++_y < _1.Height;
        public RegionRowPtrEnumerator<T1, T2, T3, T4> GetEnumerator() => this;
        public (RegionRowPtr<T1>, RegionRowPtr<T2>, RegionRowPtr<T3>, RegionRowPtr<T4>) Current => (_1.Rows[_y], _2.Rows[_y], _3.Rows[_y], _4.Rows[_y]);
    }
}
