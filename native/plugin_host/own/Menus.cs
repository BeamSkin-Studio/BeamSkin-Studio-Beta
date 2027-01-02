// The menus of the first Windows Forms. .NET has no ContextMenu and MenuItem any more (only empty ones that refuse to work), but plugins that were made before
// still ask for them, and with the option library that many of them share even to open their window. These do the same with the menus of today.
#pragma warning disable CS0436, CS0108, CS0114
using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;

namespace System.Windows.Forms
{
    public abstract class Menu : Component
    {
        internal readonly List<MenuItem> All = new();
        protected Menu(MenuItem[] items) { MenuItems = new MenuItemCollection(this); if (items != null) MenuItems.AddRange(items); }
        public MenuItemCollection MenuItems { get; }
        public virtual bool IsParent => All.Count > 0;
        public string Name { get; set; } = "";
        public object Tag { get; set; }

        internal void Fill(ToolStripItemCollection to, ContextMenu of)
        {
            to.Clear();
            foreach (var one in All.Where(i => i.Visible)) to.Add(one.Made(of));
        }

        public class MenuItemCollection : IList
        {
            readonly Menu _of;
            public MenuItemCollection(Menu owner) => _of = owner;
            public int Count => _of.All.Count;
            public bool IsReadOnly => false;
            public virtual MenuItem this[int index] => _of.All[index];
            public virtual MenuItem this[string key] => _of.All.FirstOrDefault(i => string.Equals(i.Name, key, StringComparison.OrdinalIgnoreCase));
            public virtual int Add(MenuItem item) => Add(Count, item);
            public virtual int Add(int index, MenuItem item) { item.Parent?.MenuItems.Remove(item); item.Parent = _of; _of.All.Insert(Math.Min(index, Count), item); return item.Index; }
            public virtual MenuItem Add(string caption) => Add(caption, null, null);
            public virtual MenuItem Add(string caption, EventHandler onClick) => Add(caption, onClick, null);
            public virtual MenuItem Add(string caption, MenuItem[] items) => Add(caption, null, items);
            MenuItem Add(string caption, EventHandler onClick, MenuItem[] items) { var made = new MenuItem(caption, items); if (onClick != null) made.Click += onClick; Add(made); return made; }
            public virtual void AddRange(MenuItem[] items) { foreach (var one in items) Add(one); }
            public virtual void Clear() { foreach (var one in _of.All) one.Parent = null; _of.All.Clear(); }
            public virtual void Remove(MenuItem item) { if (_of.All.Remove(item)) item.Parent = null; }
            public virtual void RemoveAt(int index) => Remove(_of.All[index]);
            public bool Contains(MenuItem value) => _of.All.Contains(value);
            public int IndexOf(MenuItem value) => _of.All.IndexOf(value);
            public void CopyTo(Array dest, int index) => ((ICollection)_of.All).CopyTo(dest, index);
            public IEnumerator GetEnumerator() => _of.All.GetEnumerator();
            bool IList.IsFixedSize => false;
            object IList.this[int index] { get => this[index]; set { RemoveAt(index); Add(index, (MenuItem)value); } }
            int IList.Add(object value) => Add((MenuItem)value);
            bool IList.Contains(object value) => value is MenuItem item && Contains(item);
            int IList.IndexOf(object value) => value is MenuItem item ? IndexOf(item) : -1;
            void IList.Insert(int index, object value) => Add(index, (MenuItem)value);
            void IList.Remove(object value) { if (value is MenuItem item) Remove(item); }
            bool ICollection.IsSynchronized => false;
            object ICollection.SyncRoot => this;
        }
    }

    public class MenuItem : Menu
    {
        public MenuItem() : base(null) { }
        public MenuItem(string text) : base(null) => Text = text;
        public MenuItem(string text, EventHandler onClick) : this(text) => Click += onClick;
        public MenuItem(string text, EventHandler onClick, Shortcut shortcut) : this(text, onClick) => Shortcut = shortcut;
        public MenuItem(string text, MenuItem[] items) : base(items) => Text = text;
        public Menu Parent { get; internal set; }
        public string Text { get; set; } = "";
        public bool Enabled { get; set; } = true;
        public bool Visible { get; set; } = true;
        public bool Checked { get; set; }
        public bool RadioCheck { get; set; }
        public bool DefaultItem { get; set; }
        public bool BarBreak { get; set; }
        public bool Break { get; set; }
        public bool OwnerDraw { get; set; }
        public int MergeOrder { get; set; }
        public Shortcut Shortcut { get; set; }
        public bool ShowShortcut { get; set; } = true;
        public int Index { get => Parent?.All.IndexOf(this) ?? -1; set { if (Parent is { } menu) { menu.All.Remove(this); menu.All.Insert(Math.Min(value, menu.All.Count), this); } } }
        public event EventHandler Click;
        public event EventHandler Popup;
        public event EventHandler Select;
        protected virtual void OnClick(EventArgs e) => Click?.Invoke(this, e);
        protected virtual void OnPopup(EventArgs e) => Popup?.Invoke(this, e);
        protected virtual void OnSelect(EventArgs e) => Select?.Invoke(this, e);
        public void PerformClick() => OnClick(EventArgs.Empty);

        internal ToolStripItem Made(ContextMenu of)
        {
            if (Text == "-") return new ToolStripSeparator();
            var text = (Text ?? "").Split('\t');
            var made = new ToolStripMenuItem(text[0]) { Enabled = Enabled, Checked = Checked };
            if (text.Length > 1) made.ShortcutKeyDisplayString = text[1];
            else if (Shortcut != Shortcut.None && ShowShortcut) made.ShortcutKeyDisplayString = new KeysConverter().ConvertToString((Keys)Shortcut);
            if (DefaultItem) made.Font = new Font(made.Font, FontStyle.Bold);
            made.MouseEnter += (_, _) => OnSelect(EventArgs.Empty);
            if (!IsParent) { made.Click += (_, _) => of.Chosen = this; return made; }
            Fill(made.DropDownItems, of);
            made.DropDownOpening += (_, _) => { OnPopup(EventArgs.Empty); Fill(made.DropDownItems, of); };
            return made;
        }
    }

    public class ContextMenu : Menu
    {
        internal MenuItem Chosen;
        public ContextMenu() : base(null) { }
        public ContextMenu(MenuItem[] menuItems) : base(menuItems) { }
        public Control SourceControl { get; private set; }
        public virtual RightToLeft RightToLeft { get; set; } = RightToLeft.No;
        public event EventHandler Popup;
        public event EventHandler Collapse;
        protected internal virtual void OnPopup(EventArgs e) => Popup?.Invoke(this, e);
        protected internal virtual void OnCollapse(EventArgs e) => Collapse?.Invoke(this, e);
        [DllImport("user32.dll")] static extern IntPtr SendMessageW(IntPtr window, int what, IntPtr w, IntPtr l);

        public void Show(Control control, Point pos) => Show(control, pos, LeftRightAlignment.Right);

        // (as it was then: it comes back when the menu is gone, and the control hears when that is)
        public void Show(Control control, Point pos, LeftRightAlignment alignment)
        {
            SourceControl = control ?? throw new ArgumentNullException(nameof(control));
            Chosen = null;
            OnPopup(EventArgs.Empty);
            using var menu = new ContextMenuStrip { RightToLeft = RightToLeft };
            Fill(menu.Items, this);
            if (menu.Items.Count == 0) return;
            bool open = true;
            menu.Closed += (_, _) => open = false;
            menu.Show(control, pos, alignment == LeftRightAlignment.Left ? ToolStripDropDownDirection.BelowLeft : ToolStripDropDownDirection.BelowRight);
            while (open && !control.IsDisposed) { Application.DoEvents(); Thread.Sleep(5); }
            Application.DoEvents();                     // (what was clicked is told after it has closed)
            if (!control.IsDisposed) SendMessageW(control.Handle, 0x0212, 1, 0);        // WM_EXITMENULOOP
            OnCollapse(EventArgs.Empty);
            Chosen?.PerformClick();
        }
    }
}

// Plugins that ask for those: the same library, but where it says that the menus are in .NET it says that they are in Paint.NET's, which is this one.
static class Older
{
    static readonly HashSet<string> _menus = new() { "Menu", "MenuItem", "ContextMenu" };

    // The file to load: the plugin's own, or a copy with that change in ``folder``.
    public static string Ready(string file, string folder, Func<string, bool> ours)
    {
        try
        {
            var all = File.ReadAllBytes(file);
            if (!Change(all, ours)) return file;
            var key = Convert.ToHexString(SHA256.HashData(all.Concat(System.Text.Encoding.UTF8.GetBytes(file)).ToArray()))[..24];
            folder = Path.Combine(folder, "older", key);
            var made = Path.Combine(folder, Path.GetFileName(file));
            Directory.CreateDirectory(folder);
            // (texts and the like that it looks for beside itself)
            foreach (var beside in Directory.GetFiles(Path.GetDirectoryName(file), Path.GetFileNameWithoutExtension(file) + ".*"))
                if (!beside.Equals(file, StringComparison.OrdinalIgnoreCase)) File.Copy(beside, Path.Combine(folder, Path.GetFileName(beside)), true);
            if (File.Exists(made)) return made;
            var fresh = made + "." + Environment.ProcessId;
            File.WriteAllBytes(fresh, all);
            try { File.Move(fresh, made, true); } catch (IOException) when (File.Exists(made)) { File.Delete(fresh); }
            return made;
        }
        catch (Exception e) when (e is IOException or BadImageFormatException or UnauthorizedAccessException or InvalidOperationException) { Console.Error.WriteLine("menus: " + e.Message); return file; }
    }

    static bool Change(byte[] all, Func<string, bool> ours)
    {
        using var file = new PEReader(new MemoryStream(all, false));
        if (!file.HasMetadata) return false;
        var about = file.GetMetadataReader();
        var those = about.TypeReferences.Where(h => about.GetTypeReference(h) is var t && t.ResolutionScope.Kind == HandleKind.AssemblyReference
            && about.StringComparer.Equals(t.Namespace, "System.Windows.Forms") && _menus.Contains(about.GetString(t.Name))).ToList();
        if (those.Count == 0) return false;
        var here = about.AssemblyReferences.FirstOrDefault(h => ours(about.GetString(about.GetAssemblyReference(h).Name)));
        if (here.IsNil) return false;
        // (a row of the table begins with where the type is: the number of the library, and 2 for "a library" in the last two bits)
        int size = about.GetTableRowSize(TableIndex.TypeRef), first = file.PEHeaders.MetadataStartOffset + about.GetTableMetadataOffset(TableIndex.TypeRef);
        bool wide = size - 2 * (about.GetHeapSize(HeapIndex.String) > ushort.MaxValue ? 4 : 2) == 4;
        int place = MetadataTokens.GetRowNumber(here) << 2 | 2;
        foreach (var one in those)
        {
            int at = first + (MetadataTokens.GetRowNumber(one) - 1) * size;
            if (wide) BitConverter.TryWriteBytes(all.AsSpan(at), place); else BitConverter.TryWriteBytes(all.AsSpan(at), (ushort)place);
        }
        return true;
    }
}
