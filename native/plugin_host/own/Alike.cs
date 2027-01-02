// Are the settings of a plugin's own window still those that the picture was made with?
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using System.Runtime.CompilerServices;

static class Alike
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly;

    // Only when that is certain: everything else, such as two pictures in memory, counts as changed.
    public static bool Are(object a, object b)
    {
        int left = 200_000;
        try { return Are(a, b, new HashSet<(int, int)>(), ref left); } catch (Exception e) when (e is not OutOfMemoryException) { return false; }
    }

    static bool Are(object a, object b, HashSet<(int, int)> seen, ref int left)
    {
        // (a copy that shares a list or a picture with the original: who knows what is in it by now)
        if (ReferenceEquals(a, b)) return a is null or string or ValueType or MemberInfo;
        if (a == null || b == null || a.GetType() != b.GetType() || --left < 0) return false;
        var type = a.GetType();
        if (type.IsPrimitive || type.IsEnum || a is string or decimal or DateTime or TimeSpan or Guid) return a.Equals(b);
        if (type.IsPointer || a is IntPtr or UIntPtr or IDisposable or Delegate or MemberInfo) return false;
        if (!type.IsValueType && !seen.Add((RuntimeHelpers.GetHashCode(a), RuntimeHelpers.GetHashCode(b)))) return true;
        if (a is Array or ICollection && type.Namespace?.StartsWith("System.Collections") == true)
        {
            var other = ((IEnumerable)b).GetEnumerator();
            foreach (var one in (IEnumerable)a) if (!other.MoveNext() || !Are(one, other.Current, seen, ref left)) return false;
            return !other.MoveNext();
        }
        for (var of = type; of != null && of != typeof(object); of = of.BaseType)
            foreach (var field in of.GetFields(All))
                if (!Are(field.GetValue(a), field.GetValue(b), seen, ref left)) return false;
        return true;
    }
}
