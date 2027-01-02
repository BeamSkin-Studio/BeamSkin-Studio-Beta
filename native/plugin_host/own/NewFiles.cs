// Plugins for file formats in the way of newer versions of Paint.NET (PaintDotNet.FileTypes): what they are written against, and a bridge to the older way that the rest of this program speaks.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using PaintDotNet.AppModel;
using PaintDotNet.ComponentModel;
using PaintDotNet.Direct2D1;
using PaintDotNet.DirectWrite;
using PaintDotNet.Imaging;
using PaintDotNet.IndirectUI;
using PaintDotNet.PropertySystem;
using PaintDotNet.Rendering;

namespace PaintDotNet.AppModel
{
    public interface IPluginInfo : IObjectRef, IEquatable<IPluginInfo>, IInternalImpl { string AssemblyLocation { get; } bool IsBuiltIn { get; } string Name { get; } IPluginSupportInfo SupportInfo { get; } }
}

namespace PaintDotNet.Imaging { public enum ColorQuantizationAlgorithm { MedianCut, Octree } }

namespace PaintDotNet.FileTypes
{
    // ----------------------------------------------------------------------------------- what a plugin says about itself
    public interface IFileTypeInfoOptionsCommon1
    {
        bool IsSavingConfigurable { get; }
        IReadOnlyList<string> LoadExtensions { get; }
        IReadOnlyList<string> SaveExtensions { get; }
        bool SupportsCancellationExceptions { get; }
        bool SupportsSavingLayers { get; }
    }
    public interface IFileTypeInfoOptionsCommon : IFileTypeInfoOptionsCommon1 { }
    public interface IFileTypeOptions1 : IPluginOptions, IFileTypeInfoOptionsCommon { }
    public interface IFileTypeOptions : IFileTypeOptions1 { }
    public abstract record FileTypeOptions1 : PluginOptions, IFileTypeOptions1
    {
        internal FileTypeOptions1() { }
        public bool IsSavingConfigurable { get; set; }
        public IReadOnlyList<string> LoadExtensions { get; set; } = Array.Empty<string>();
        public IReadOnlyList<string> SaveExtensions { get; set; } = Array.Empty<string>();
        public bool SupportsCancellationExceptions { get; set; } = true;
        public bool SupportsSavingLayers { get; set; }
        public static FileTypeOptions Create() => new();
    }
    public sealed record FileTypeOptions : FileTypeOptions1, IFileTypeOptions { internal FileTypeOptions() { } }

    public interface IFileTypeInfo1 : IFileTypeInfoOptionsCommon { IFileType CreateInstance(); }
    public interface IFileTypeInfo : IPluginInfo, IFileTypeInfo1, IEquatable<IFileTypeInfo> { }

    public static class FileTypeInfoOptionsCommon1Extensions
    {
        static string Dotted(string e) => e.StartsWith('.') ? e : "." + e;
        static bool In(IReadOnlyList<string> all, string one) => all?.Any(e => Dotted(e).Equals(Dotted(one), StringComparison.OrdinalIgnoreCase)) == true;
        public static bool CanLoadExtension(this IFileTypeInfoOptionsCommon1 self, string loadExt) => In(self.LoadExtensions, loadExt);
        public static bool CanSaveExtension(this IFileTypeInfoOptionsCommon1 self, string saveExt) => In(self.SaveExtensions, saveExt);
        public static string get_DefaultSaveExtension(IFileTypeInfoOptionsCommon1 self) => self.SaveExtensions is { Count: > 0 } all ? Dotted(all[0]) : null;
        public static bool get_SupportsLoading(IFileTypeInfoOptionsCommon1 self) => self.LoadExtensions is { Count: > 0 };
        public static bool get_SupportsSaving(IFileTypeInfoOptionsCommon1 self) => self.SaveExtensions is { Count: > 0 };
    }
    public static class FileTypeInfoExtensions
    {
        static string Filter(string name, IReadOnlyList<string> all) { var some = string.Join(";", (all ?? Array.Empty<string>()).Select(e => "*" + (e.StartsWith('.') ? e : "." + e))); return $"{name} ({some})|{some}"; }
        public static string GetOpenDialogFilterText(this IFileTypeInfo fileTypeInfo) => Filter(fileTypeInfo.Name, fileTypeInfo.LoadExtensions);
        public static string GetSaveDialogFilterText(this IFileTypeInfo fileTypeInfo) => Filter(fileTypeInfo.Name, fileTypeInfo.SaveExtensions);
        static int First(IReadOnlyList<IFileTypeInfo> all, Func<IFileTypeInfo, bool> which) { for (int i = 0; i < all.Count; i++) if (which(all[i])) return i; return -1; }
        public static int IndexOfLoadExtension(this IReadOnlyList<IFileTypeInfo> fileTypeInfos, string findMeExt) => First(fileTypeInfos, i => i.CanLoadExtension(findMeExt));
        public static int IndexOfSaveExtension(this IReadOnlyList<IFileTypeInfo> fileTypeInfos, string findMeExt) => First(fileTypeInfos, i => i.CanSaveExtension(findMeExt));
    }

    public interface IFileTypeServiceProvider1 : IServiceProvider { IDirect2DFactory Direct2DFactory { get; } IDirectWriteFactory DirectWriteFactory { get; } IImagingFactory ImagingFactory { get; } }
    public interface IFileTypeServiceProvider : IFileTypeServiceProvider1, IInternalImpl { }
    public interface IFileTypeHost1 { IFileTypeServiceProvider Services { get; } }
    public interface IFileTypeHost : IFileTypeHost1, IInternalImpl { }
    public interface IFileTypeFactory { IFileType[] CreateFileTypes(IFileTypeHost host); }

    public interface IFileType : IObjectRef, IInternalImpl { IFileTypeInfo Info { get; } IFileTypeLoader CreateLoader(); IFileTypeSaver CreateSaver(); }
    public interface IFileTypeLoader : IObjectRef, IInternalImpl { IFileTypeDocument Load(Stream input); }
    public interface IFileTypeSaver : IObjectRef, IInternalImpl
    {
        IFileTypeSaveOptions CreateDefaultSaveOptions();
        IFileTypeSaveOptionsControl CreateSaveOptionsControl();
        IFileTypeSaveOptions CreateSaveOptionsForDocument(IReadOnlyFileTypeDocument document, IFileTypeSaveOptions proposedOptions, IReadOnlyFileTypePropertyBag metadataFromLoad);
        void Save(Stream output, IReadOnlyFileTypeDocument document, IFileTypeSaveOptions options, ProgressEventHandler progressCallback = null);
    }
    public interface IFileTypeLoadContext1 { IFileTypeDocumentFactory Factory { get; } Stream Input { get; } IFileTypePropertyBag MetadataForSaveOptions { get; } }
    public interface IFileTypeLoadContext : IFileTypeLoadContext1, IInternalImpl { }
    public interface IPropertyBasedFileTypeLoadContext1 : IFileTypeLoadContext1 { }
    public interface IPropertyBasedFileTypeLoadContext : IFileTypeLoadContext, IPropertyBasedFileTypeLoadContext1 { }
    public interface IFileTypeSaveContext1 { IReadOnlyFileTypeDocument Document { get; } IFileTypeSaveOptions Options { get; } Stream Output { get; } ProgressEventHandler ProgressCallback { get; } }
    public interface IFileTypeSaveContext : IFileTypeSaveContext1, IInternalImpl { }
    public interface IPropertyBasedFileTypeSaveContext1 : IFileTypeSaveContext1 { new IPropertyBasedFileTypeSaveOptions Options { get; } }
    public interface IPropertyBasedFileTypeSaveContext : IFileTypeSaveContext, IPropertyBasedFileTypeSaveContext1 { }
    public interface ICreateSaveOptionsForDocumentContext1 { IReadOnlyFileTypeDocument Document { get; } IReadOnlyFileTypePropertyBag MetadataFromLoad { get; } IFileTypeSaveOptions ProposedOptions { get; } }
    public interface ICreateSaveOptionsForDocumentContext : ICreateSaveOptionsForDocumentContext1, IInternalImpl { }
    public interface ICreateSavePropertiesForDocumentContext1 { IReadOnlyFileTypeDocument Document { get; } IReadOnlyFileTypePropertyBag MetadataFromLoad { get; } PropertyCollection ProposedProperties { get; } }
    public interface ICreateSavePropertiesForDocumentContext : ICreateSavePropertiesForDocumentContext1, IInternalImpl { }

    public interface IFileTypeSaveOptions : ICloneable, IInternalImpl { new IFileTypeSaveOptions Clone(); void DeserializeFrom(IReadOnlyFileTypePropertyBag input); void SerializeTo(IFileTypePropertyBag output); }
    public interface IPropertyBasedFileTypeSaveOptions : IFileTypeSaveOptions
    {
        PropertyCollection Properties { get; }
        IEnumerable<string> PropertyNames { get; }
        new IPropertyBasedFileTypeSaveOptions Clone();
        Property GetProperty(object propertyName);
        TProperty GetProperty<TProperty>(object propertyName) where TProperty : Property;
    }
    public interface IFileTypeSaveOptionsControl : PaintDotNet.IIsDisposed, IDisposable { IFileTypeSaveOptions Options { get; set; } event EventHandler OptionsChanged; }

    public interface IFileTypesService1 { IReadOnlyList<IFileTypeInfo> Infos { get; } }
    public interface IFileTypesService : IFileTypesService1, IInternalImpl { }
    public interface IJpegFileTypeSaveOptions : IFileTypeSaveOptions { int Quality { get; set; } JpegYCrCbSubsamplingOption YCrCbSubsampling { get; set; } }
    public interface IJpegFileTypeLoader : IFileTypeLoader { }
    public interface IJpegFileTypeSaver : IFileTypeSaver { new IJpegFileTypeSaveOptions CreateDefaultSaveOptions(); void Save(Stream output, IReadOnlyFileTypeDocument document, IJpegFileTypeSaveOptions options, ProgressEventHandler progressCallback = null); }
    public interface IJpegFileType : IFileType { new IJpegFileTypeLoader CreateLoader(); new IJpegFileTypeSaver CreateSaver(); }
    public enum PngPixelFormat { AutoDetect, Bgra32, Bgr24, Indexed8, Indexed4, Indexed2, Indexed1 }
    public interface IPngFileTypeSaveOptions : IFileTypeSaveOptions { byte AlphaThreshold { get; set; } int DitherLevel { get; set; } bool Interlaced { get; set; } PngPixelFormat PixelFormat { get; set; } ColorQuantizationAlgorithm QuantizationAlgorithm { get; set; } }
    public interface IPngFileTypeLoader : IFileTypeLoader { }
    public interface IPngFileTypeSaver : IFileTypeSaver { new IPngFileTypeSaveOptions CreateDefaultSaveOptions(); void Save(Stream output, IReadOnlyFileTypeDocument document, IPngFileTypeSaveOptions options, ProgressEventHandler progressCallback = null); }
    public interface IPngFileType : IFileType { new IPngFileTypeLoader CreateLoader(); new IPngFileTypeSaver CreateSaver(); }

    // ----------------------------------------------------------------------------------- pictures, layers and documents
    public interface IFileTypeBitmapLock : IBitmapLock, IInternalImpl { }
    public interface IFileTypeBitmapLock<TPixel> : IFileTypeBitmapLock, IBitmapLock<TPixel> where TPixel : unmanaged { }
    public interface IFileTypeBitmapSource : IBitmapSource, IInternalImpl { IColorContext ColorContext { get; } IFileTypeBitmapLock Lock(); }
    public interface IFileTypeBitmapSource<TPixel> : IFileTypeBitmapSource, IBitmapSource<TPixel> where TPixel : unmanaged { new IFileTypeBitmapLock<TPixel> Lock(); }
    public interface IFileTypeBitmapSink : IBitmap, IInternalImpl { new IFileTypeBitmapLock Lock(RectInt32 rect, BitmapLockOptions lockOptions); }
    public interface IFileTypeBitmapSink<TPixel> : IFileTypeBitmapSink, IBitmap<TPixel> where TPixel : unmanaged { new IFileTypeBitmapLock<TPixel> Lock(RectInt32 rect, BitmapLockOptions lockOptions); }
    public interface IFileTypeCompositeBitmap : IFileTypeBitmapSource { }
    public interface IFileTypeCompositeBitmap<TPixel> : IFileTypeCompositeBitmap, IFileTypeBitmapSource<TPixel> where TPixel : unmanaged { }

    public interface IReadOnlyFileTypeLayer : IObjectRef, IInternalImpl
    {
        LayerBlendMode BlendMode { get; }
        IReadOnlyFileTypeLayerMetadata Metadata { get; }
        string Name { get; }
        float Opacity { get; }
        PixelFormat PixelFormat { get; }
        SizeInt32 Size { get; }
        bool Visible { get; }
        IFileTypeBitmapSource GetBitmap();
    }
    public interface IReadOnlyFileTypeLayer<TPixel> : IReadOnlyFileTypeLayer where TPixel : unmanaged { new IFileTypeBitmapSource<TPixel> GetBitmap(); }
    public interface IReadOnlyFileTypeBitmapLayer : IReadOnlyFileTypeLayer { }
    public interface IReadOnlyFileTypeBitmapLayer<TPixel> : IReadOnlyFileTypeLayer<TPixel>, IReadOnlyFileTypeBitmapLayer where TPixel : unmanaged { }
    public interface IFileTypeLayer : IReadOnlyFileTypeLayer
    {
        new LayerBlendMode BlendMode { get; set; }
        new IFileTypeLayerMetadata Metadata { get; }
        new string Name { get; set; }
        new float Opacity { get; set; }
        new bool Visible { get; set; }
    }
    public interface IFileTypeLayer<TPixel> : IFileTypeLayer, IReadOnlyFileTypeLayer<TPixel> where TPixel : unmanaged { }
    public interface IFileTypeBitmapLayer : IFileTypeLayer, IReadOnlyFileTypeBitmapLayer { new IFileTypeBitmapSink GetBitmap(); }
    public interface IFileTypeBitmapLayer<TPixel> : IFileTypeLayer<TPixel>, IFileTypeBitmapLayer, IReadOnlyFileTypeBitmapLayer<TPixel> where TPixel : unmanaged { new IFileTypeBitmapSink<TPixel> GetBitmap(); }

    public interface IFileTypeLayerList : IObjectRef, IList<IFileTypeLayer>, IInternalImpl { }
    public interface IFileTypeLayerList<TPixel> : IObjectRef, IList<IFileTypeLayer<TPixel>>, IInternalImpl where TPixel : unmanaged { }
    public interface IReadOnlyFileTypeLayerList : IObjectRef, IReadOnlyList<IReadOnlyFileTypeLayer>, IInternalImpl { }
    public interface IReadOnlyFileTypeLayerList<TPixel> : IObjectRef, IReadOnlyList<IReadOnlyFileTypeLayer<TPixel>>, IInternalImpl where TPixel : unmanaged { }

    public interface IReadOnlyFileTypeDocument : IObjectRef, IInternalImpl
    {
        IFileTypeDocumentFactory Factory { get; }
        IReadOnlyFileTypeLayerList Layers { get; }
        IReadOnlyFileTypeDocumentMetadata Metadata { get; }
        PixelFormat PixelFormat { get; }
        Resolution Resolution { get; }
        SizeInt32 Size { get; }
        IColorContext GetColorContext();
        IFileTypeCompositeBitmap GetCompositeBitmap(in PixelFormat pixelFormat);
    }
    public interface IReadOnlyFileTypeDocument<TPixel> : IReadOnlyFileTypeDocument where TPixel : unmanaged { new IReadOnlyFileTypeLayerList<TPixel> Layers { get; } }
    public interface IFileTypeDocument : IReadOnlyFileTypeDocument
    {
        new IFileTypeLayerList Layers { get; }
        new IFileTypeDocumentMetadata Metadata { get; }
        new Resolution Resolution { get; set; }
        IFileTypeBitmapLayer CreateBitmapLayer();
        void SetColorContext(IColorContext colorContext);
    }
    public interface IFileTypeDocument<TPixel> : IFileTypeDocument, IReadOnlyFileTypeDocument<TPixel> where TPixel : unmanaged { new IFileTypeLayerList<TPixel> Layers { get; } new IFileTypeBitmapLayer<TPixel> CreateBitmapLayer(); }

    public interface IFileTypeDocumentFactory1
    {
        IReadOnlyList<PixelFormat> NativePixelFormats { get; }
        IReadOnlyList<PixelFormat> SupportedPixelFormats { get; }
        IFileTypeDocument CreateDocument(SizeInt32 size, in PixelFormat pixelFormat);
        IFileTypeDocumentMetadata CreateDocumentMetadata();
        IFileTypeLayerMetadata CreateLayerMetadata();
        IFileTypeMetadataSection CreateMetadataSection(FileTypeMetadataSectionKind sectionKind);
        IFileTypePropertyBag CreatePropertyBag();
    }
    public interface IFileTypeDocumentFactory : IFileTypeDocumentFactory1, IObjectRef, IInternalImpl { }

    // ----------------------------------------------------------------------------------- what a picture says about itself
    public enum FileTypeMetadataSectionKind { Exif, Iptc, Xmp, Hdr, Custom }
    public interface IReadOnlyFileTypeMetadataSection : IObjectRef, IInternalImpl, ICloneable { FileTypeMetadataSectionKind Kind { get; } }
    public interface IFileTypeMetadataSection : IReadOnlyFileTypeMetadataSection { IFileTypeMetadataSectionTransaction CreateTransaction(); }
    public interface IFileTypeMetadataTransaction : IObjectRef, IInternalImpl { void Cancel(); void Commit(); }
    public interface IFileTypeMetadataSectionTransaction : IFileTypeMetadataTransaction { void Clear(); void ReplaceFrom(IReadOnlyFileTypeMetadataSection source); }

    public interface IReadOnlyFileTypePropertyBag : IReadOnlyDictionary<string, string>, IInternalImpl { }
    public interface IFileTypePropertyBag : IReadOnlyFileTypePropertyBag, IDictionary<string, string>
    {
        new int Count { get; }
        new ICollection<string> Keys { get; }
        new ICollection<string> Values { get; }
        new string this[string key] { get; set; }
        new bool ContainsKey(string key);
        new bool TryGetValue(string key, out string value);
    }
    public interface IReadOnlyFileTypeCustomMetadata : IReadOnlyFileTypeMetadataSection, IReadOnlyFileTypePropertyBag { new IFileTypeCustomMetadata Clone(); }
    public interface IFileTypeCustomMetadata : IFileTypeMetadataSection, IReadOnlyFileTypeCustomMetadata { new IFileTypeCustomMetadataTransaction CreateTransaction(); }
    public interface IFileTypeCustomMetadataTransaction : IFileTypeMetadataSectionTransaction, IFileTypePropertyBag { new void Clear(); void ReplaceFrom(IReadOnlyFileTypeCustomMetadata source); }

    public interface IReadOnlyFileTypeExifMetadata : IReadOnlyFileTypeMetadataSection, IEnumerable<KeyValuePair<ExifPropertyPath, IEnumerable<ExifValue>>>
    {
        IEnumerable<ExifPropertyItem> Items { get; }
        ICollection<ExifPropertyPath> Paths { get; }
        new IFileTypeExifMetadata Clone();
        bool ContainsPath(ExifPropertyPath path);
        bool TryGetItems(ExifPropertyPath path, out IEnumerable<ExifPropertyItem> items);
        bool TryGetValues(ExifPropertyPath path, out IEnumerable<ExifValue> values);
    }
    public interface IFileTypeExifMetadata : IFileTypeMetadataSection, IReadOnlyFileTypeExifMetadata { new IFileTypeExifMetadataTransaction CreateTransaction(); }
    public interface IFileTypeExifMetadataTransaction : IFileTypeMetadataSectionTransaction, IReadOnlyFileTypeExifMetadata
    {
        bool Remove(ExifPropertyPath path);
        void RemoveRange(IEnumerable<ExifPropertyPath> paths);
        void ReplaceFrom(IReadOnlyFileTypeExifMetadata source);
        void SetItem(ExifPropertyPath path, ExifValue value);
        void SetItem(ExifPropertyPath path, IEnumerable<ExifValue> values);
        void SetItem(ExifPropertyItem item);
        void SetItems(IEnumerable<KeyValuePair<ExifPropertyPath, ExifValue>> items);
        void SetItems(IEnumerable<KeyValuePair<ExifPropertyPath, IEnumerable<ExifValue>>> items);
        void SetItems(IEnumerable<ExifPropertyItem> items);
    }
    public interface IReadOnlyFileTypeIptcMetadata : IReadOnlyFileTypeMetadataSection, IEnumerable<KeyValuePair<IptcPropertyKey, IEnumerable<IptcValue>>>
    {
        IEnumerable<IptcPropertyItem> Items { get; }
        ICollection<IptcPropertyKey> Keys { get; }
        new IFileTypeIptcMetadata Clone();
        bool ContainsKey(IptcPropertyKey key);
        bool TryGetItems(IptcPropertyKey key, out IEnumerable<IptcPropertyItem> items);
        bool TryGetValues(IptcPropertyKey key, out IEnumerable<IptcValue> values);
    }
    public interface IFileTypeIptcMetadata : IFileTypeMetadataSection, IReadOnlyFileTypeIptcMetadata { new IFileTypeIptcMetadataTransaction CreateTransaction(); }
    public interface IFileTypeIptcMetadataTransaction : IFileTypeMetadataSectionTransaction, IReadOnlyFileTypeIptcMetadata
    {
        bool Remove(IptcPropertyKey key);
        void RemoveRange(IEnumerable<IptcPropertyKey> keys);
        void ReplaceFrom(IReadOnlyFileTypeIptcMetadata source);
        void SetItem(IptcPropertyKey key, IptcValue value);
        void SetItem(IptcPropertyKey key, IEnumerable<IptcValue> values);
        void SetItem(IptcPropertyItem item);
        void SetItems(IEnumerable<KeyValuePair<IptcPropertyKey, IptcValue>> items);
        void SetItems(IEnumerable<KeyValuePair<IptcPropertyKey, IEnumerable<IptcValue>>> items);
        void SetItems(IEnumerable<IptcPropertyItem> items);
    }
    public interface IReadOnlyFileTypeXmpMetadata : IReadOnlyFileTypeMetadataSection { XmpPacket XmpPacket { get; } new IFileTypeXmpMetadata Clone(); }
    public interface IFileTypeXmpMetadata : IFileTypeMetadataSection, IReadOnlyFileTypeXmpMetadata { new IFileTypeXmpMetadataTransaction CreateTransaction(); }
    public interface IFileTypeXmpMetadataTransaction : IFileTypeMetadataSectionTransaction, IReadOnlyFileTypeXmpMetadata { new XmpPacket XmpPacket { get; set; } void ReplaceFrom(IReadOnlyFileTypeXmpMetadata source); }
    public interface IReadOnlyFileTypeHdrMetadata : IReadOnlyFileTypeMetadataSection { float? ContentMaxLuminanceNits { get; } bool IsHdrDocument { get; } float SceneReferredSdrWhiteLevelNits { get; } new IFileTypeHdrMetadata Clone(); }
    public interface IFileTypeHdrMetadata : IFileTypeMetadataSection, IReadOnlyFileTypeHdrMetadata { new IFileTypeHdrMetadataTransaction CreateTransaction(); }
    public interface IFileTypeHdrMetadataTransaction : IFileTypeMetadataSectionTransaction, IReadOnlyFileTypeHdrMetadata
    { new float? ContentMaxLuminanceNits { get; set; } new bool IsHdrDocument { get; set; } new float SceneReferredSdrWhiteLevelNits { get; set; } void ReplaceFrom(IReadOnlyFileTypeHdrMetadata source); }

    public interface IReadOnlyFileTypeMetadata : IObjectRef, IInternalImpl, ICloneable { IReadOnlyList<FileTypeMetadataSectionKind> SectionKinds { get; } new IFileTypeMetadata Clone(); bool TryGetSection(FileTypeMetadataSectionKind sectionKind, out IReadOnlyFileTypeMetadataSection section); }
    public interface IFileTypeMetadata : IReadOnlyFileTypeMetadata { void ReplaceFrom(IReadOnlyFileTypeMetadata source); bool TryGetSection(FileTypeMetadataSectionKind sectionKind, out IFileTypeMetadataSection section); }
    public interface IReadOnlyFileTypeDocumentMetadata : IReadOnlyFileTypeMetadata
    {
        IReadOnlyFileTypeCustomMetadata Custom { get; }
        IReadOnlyFileTypeExifMetadata Exif { get; }
        IReadOnlyFileTypeHdrMetadata Hdr { get; }
        IReadOnlyFileTypeIptcMetadata Iptc { get; }
        IReadOnlyFileTypeXmpMetadata Xmp { get; }
        new IFileTypeDocumentMetadata Clone();
    }
    public interface IFileTypeDocumentMetadata : IReadOnlyFileTypeDocumentMetadata, IFileTypeMetadata
    {
        new IFileTypeCustomMetadata Custom { get; }
        new IFileTypeExifMetadata Exif { get; }
        new IFileTypeHdrMetadata Hdr { get; }
        new IFileTypeIptcMetadata Iptc { get; }
        new IFileTypeXmpMetadata Xmp { get; }
        void ReplaceFrom(IReadOnlyFileTypeDocumentMetadata source);
    }
    public interface IReadOnlyFileTypeLayerMetadata : IReadOnlyFileTypeMetadata { IReadOnlyFileTypeCustomMetadata Custom { get; } new IFileTypeLayerMetadata Clone(); }
    public interface IFileTypeLayerMetadata : IReadOnlyFileTypeLayerMetadata, IFileTypeMetadata { new IFileTypeCustomMetadata Custom { get; } void ReplaceFrom(IReadOnlyFileTypeLayerMetadata source); }

    // ----------------------------------------------------------------------------------- shorter ways to say things
    public static class FileTypesObjectRefExtensions
    {
        // (nothing here is counted: it lives as long as somebody holds it)
        public static IFileType CreateRef(this IFileType objectRef) => objectRef;
        public static IFileTypeBitmapLayer CreateRef(this IFileTypeBitmapLayer objectRef) => objectRef;
        public static IFileTypeBitmapLock CreateRef(this IFileTypeBitmapLock objectRef) => objectRef;
        public static IFileTypeBitmapSink CreateRef(this IFileTypeBitmapSink objectRef) => objectRef;
        public static IFileTypeBitmapSource CreateRef(this IFileTypeBitmapSource objectRef) => objectRef;
        public static IFileTypeCompositeBitmap CreateRef(this IFileTypeCompositeBitmap objectRef) => objectRef;
        public static IFileTypeCustomMetadata CreateRef(this IFileTypeCustomMetadata objectRef) => objectRef;
        public static IFileTypeCustomMetadataTransaction CreateRef(this IFileTypeCustomMetadataTransaction objectRef) => objectRef;
        public static IFileTypeDocument CreateRef(this IFileTypeDocument objectRef) => objectRef;
        public static IFileTypeDocumentFactory CreateRef(this IFileTypeDocumentFactory objectRef) => objectRef;
        public static IFileTypeDocumentMetadata CreateRef(this IFileTypeDocumentMetadata objectRef) => objectRef;
        public static IFileTypeExifMetadata CreateRef(this IFileTypeExifMetadata objectRef) => objectRef;
        public static IFileTypeExifMetadataTransaction CreateRef(this IFileTypeExifMetadataTransaction objectRef) => objectRef;
        public static IFileTypeHdrMetadata CreateRef(this IFileTypeHdrMetadata objectRef) => objectRef;
        public static IFileTypeHdrMetadataTransaction CreateRef(this IFileTypeHdrMetadataTransaction objectRef) => objectRef;
        public static IFileTypeInfo CreateRef(this IFileTypeInfo objectRef) => objectRef;
        public static IFileTypeIptcMetadata CreateRef(this IFileTypeIptcMetadata objectRef) => objectRef;
        public static IFileTypeIptcMetadataTransaction CreateRef(this IFileTypeIptcMetadataTransaction objectRef) => objectRef;
        public static IFileTypeLayer CreateRef(this IFileTypeLayer objectRef) => objectRef;
        public static IFileTypeLayerList CreateRef(this IFileTypeLayerList objectRef) => objectRef;
        public static IFileTypeLayerMetadata CreateRef(this IFileTypeLayerMetadata objectRef) => objectRef;
        public static IFileTypeLoader CreateRef(this IFileTypeLoader objectRef) => objectRef;
        public static IFileTypeMetadata CreateRef(this IFileTypeMetadata objectRef) => objectRef;
        public static IFileTypeMetadataSection CreateRef(this IFileTypeMetadataSection objectRef) => objectRef;
        public static IFileTypeMetadataSectionTransaction CreateRef(this IFileTypeMetadataSectionTransaction objectRef) => objectRef;
        public static IFileTypeMetadataTransaction CreateRef(this IFileTypeMetadataTransaction objectRef) => objectRef;
        public static IFileTypeSaver CreateRef(this IFileTypeSaver objectRef) => objectRef;
        public static IFileTypeXmpMetadata CreateRef(this IFileTypeXmpMetadata objectRef) => objectRef;
        public static IFileTypeXmpMetadataTransaction CreateRef(this IFileTypeXmpMetadataTransaction objectRef) => objectRef;
        public static IJpegFileType CreateRef(this IJpegFileType objectRef) => objectRef;
        public static IJpegFileTypeLoader CreateRef(this IJpegFileTypeLoader objectRef) => objectRef;
        public static IJpegFileTypeSaver CreateRef(this IJpegFileTypeSaver objectRef) => objectRef;
        public static IPngFileType CreateRef(this IPngFileType objectRef) => objectRef;
        public static IPngFileTypeLoader CreateRef(this IPngFileTypeLoader objectRef) => objectRef;
        public static IPngFileTypeSaver CreateRef(this IPngFileTypeSaver objectRef) => objectRef;
        public static IReadOnlyFileTypeBitmapLayer CreateRef(this IReadOnlyFileTypeBitmapLayer objectRef) => objectRef;
        public static IReadOnlyFileTypeCustomMetadata CreateRef(this IReadOnlyFileTypeCustomMetadata objectRef) => objectRef;
        public static IReadOnlyFileTypeDocument CreateRef(this IReadOnlyFileTypeDocument objectRef) => objectRef;
        public static IReadOnlyFileTypeDocumentMetadata CreateRef(this IReadOnlyFileTypeDocumentMetadata objectRef) => objectRef;
        public static IReadOnlyFileTypeExifMetadata CreateRef(this IReadOnlyFileTypeExifMetadata objectRef) => objectRef;
        public static IReadOnlyFileTypeHdrMetadata CreateRef(this IReadOnlyFileTypeHdrMetadata objectRef) => objectRef;
        public static IReadOnlyFileTypeIptcMetadata CreateRef(this IReadOnlyFileTypeIptcMetadata objectRef) => objectRef;
        public static IReadOnlyFileTypeLayer CreateRef(this IReadOnlyFileTypeLayer objectRef) => objectRef;
        public static IReadOnlyFileTypeLayerList CreateRef(this IReadOnlyFileTypeLayerList objectRef) => objectRef;
        public static IReadOnlyFileTypeLayerMetadata CreateRef(this IReadOnlyFileTypeLayerMetadata objectRef) => objectRef;
        public static IReadOnlyFileTypeMetadata CreateRef(this IReadOnlyFileTypeMetadata objectRef) => objectRef;
        public static IReadOnlyFileTypeMetadataSection CreateRef(this IReadOnlyFileTypeMetadataSection objectRef) => objectRef;
        public static IReadOnlyFileTypeXmpMetadata CreateRef(this IReadOnlyFileTypeXmpMetadata objectRef) => objectRef;
        public static IFileTypeBitmapLayer<TPixel> CreateRefT<TPixel>(this IFileTypeBitmapLayer<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IFileTypeBitmapLock<TPixel> CreateRefT<TPixel>(this IFileTypeBitmapLock<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IFileTypeBitmapSink<TPixel> CreateRefT<TPixel>(this IFileTypeBitmapSink<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IFileTypeBitmapSource<TPixel> CreateRefT<TPixel>(this IFileTypeBitmapSource<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IFileTypeCompositeBitmap<TPixel> CreateRefT<TPixel>(this IFileTypeCompositeBitmap<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IFileTypeDocument<TPixel> CreateRefT<TPixel>(this IFileTypeDocument<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IFileTypeLayerList<TPixel> CreateRefT<TPixel>(this IFileTypeLayerList<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IFileTypeLayer<TPixel> CreateRefT<TPixel>(this IFileTypeLayer<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IReadOnlyFileTypeBitmapLayer<TPixel> CreateRefT<TPixel>(this IReadOnlyFileTypeBitmapLayer<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IReadOnlyFileTypeDocument<TPixel> CreateRefT<TPixel>(this IReadOnlyFileTypeDocument<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IReadOnlyFileTypeLayerList<TPixel> CreateRefT<TPixel>(this IReadOnlyFileTypeLayerList<TPixel> objectRef) where TPixel : unmanaged => objectRef;
        public static IReadOnlyFileTypeLayer<TPixel> CreateRefT<TPixel>(this IReadOnlyFileTypeLayer<TPixel> objectRef) where TPixel : unmanaged => objectRef;
    }

    public static class FileTypeBitmapSinkExtensions
    {
        static RectInt32 All(IBitmapSource s) => new(0, 0, s.Size.Width, s.Size.Height);
        public static IFileTypeBitmapLock Lock(this IFileTypeBitmapSink sink) => sink.Lock(All(sink), BitmapLockOptions.ReadWrite);
        public static IFileTypeBitmapLock Lock(this IFileTypeBitmapSink sink, RectInt32 rect) => sink.Lock(rect, BitmapLockOptions.ReadWrite);
        public static IFileTypeBitmapLock Lock(this IFileTypeBitmapSink sink, BitmapLockOptions lockOptions) => sink.Lock(All(sink), lockOptions);
        public static IFileTypeBitmapLock<TPixel> Lock<TPixel>(this IFileTypeBitmapSink<TPixel> sink) where TPixel : unmanaged => sink.Lock(All(sink), BitmapLockOptions.ReadWrite);
        public static IFileTypeBitmapLock<TPixel> Lock<TPixel>(this IFileTypeBitmapSink<TPixel> sink, RectInt32 rect) where TPixel : unmanaged => sink.Lock(rect, BitmapLockOptions.ReadWrite);
        public static IFileTypeBitmapLock<TPixel> Lock<TPixel>(this IFileTypeBitmapSink<TPixel> sink, BitmapLockOptions lockOptions) where TPixel : unmanaged => sink.Lock(All(sink), lockOptions);
    }

    public static class FileTypeDocumentFactory1Extensions
    {
        public static IFileTypeCustomMetadata CreateCustomMetadata(this IFileTypeDocumentFactory1 factory) => (IFileTypeCustomMetadata)factory.CreateMetadataSection(FileTypeMetadataSectionKind.Custom);
        public static IFileTypeExifMetadata CreateExifMetadata(this IFileTypeDocumentFactory1 factory) => (IFileTypeExifMetadata)factory.CreateMetadataSection(FileTypeMetadataSectionKind.Exif);
        public static IFileTypeHdrMetadata CreateHdrMetadata(this IFileTypeDocumentFactory1 factory) => (IFileTypeHdrMetadata)factory.CreateMetadataSection(FileTypeMetadataSectionKind.Hdr);
        public static IFileTypeIptcMetadata CreateIptcMetadata(this IFileTypeDocumentFactory1 factory) => (IFileTypeIptcMetadata)factory.CreateMetadataSection(FileTypeMetadataSectionKind.Iptc);
        public static IFileTypeXmpMetadata CreateXmpMetadata(this IFileTypeDocumentFactory1 factory) => (IFileTypeXmpMetadata)factory.CreateMetadataSection(FileTypeMetadataSectionKind.Xmp);
        public static IFileTypeDocument CreateDocument(this IFileTypeDocumentFactory1 factory, int width, int height, in PixelFormat pixelFormat) => factory.CreateDocument(new SizeInt32(width, height), pixelFormat);
        public static IFileTypeDocument<TPixel> CreateDocument<TPixel>(this IFileTypeDocumentFactory1 factory, SizeInt32 size) where TPixel : unmanaged => (IFileTypeDocument<TPixel>)factory.CreateDocument(size, PixelFormats.Of<TPixel>());
        public static IFileTypeDocument<TPixel> CreateDocument<TPixel>(this IFileTypeDocumentFactory1 factory, int width, int height) where TPixel : unmanaged => factory.CreateDocument<TPixel>(new SizeInt32(width, height));
        public static IFileTypeDocument<ColorBgra32> CreateDocumentBgra32(this IFileTypeDocumentFactory1 factory, SizeInt32 size) => factory.CreateDocument<ColorBgra32>(size);
        public static IFileTypeDocument<ColorBgra32> CreateDocumentBgra32(this IFileTypeDocumentFactory1 factory, int width, int height) => factory.CreateDocument<ColorBgra32>(new SizeInt32(width, height));
    }

    public static class FileTypeExifMetadataTransactionExtensions
    {
        public static void RemoveRange(this IFileTypeExifMetadataTransaction exifTx, IEnumerable<ExifPropertyKey> keys) => exifTx.RemoveRange(keys.Select(k => k.Path));
        public static void SetItems(this IFileTypeExifMetadataTransaction exifTx, IEnumerable<KeyValuePair<ExifPropertyKey, ExifValue>> items) { foreach (var (key, value) in items) exifTx.SetItem(key.Path, value); }
        public static void SetItems(this IFileTypeExifMetadataTransaction exifTx, IEnumerable<KeyValuePair<ExifPropertyKey, IEnumerable<ExifValue>>> items) { foreach (var (key, values) in items) exifTx.SetItem(key.Path, values); }
    }
    public static class ReadOnlyFileTypeExifMetadataExtensions
    {
        public static IEnumerable<ExifPropertyItem> GetItems(this IReadOnlyFileTypeExifMetadata metadata, ExifPropertyPath path) => metadata.TryGetItems(path, out var all) ? all : throw new KeyNotFoundException(path.ToString());
        public static IEnumerable<ExifValue> GetValues(this IReadOnlyFileTypeExifMetadata metadata, ExifPropertyPath path) => metadata.TryGetValues(path, out var all) ? all : throw new KeyNotFoundException(path.ToString());
    }
    public static class ReadOnlyFileTypeIptcMetadataExtensions
    {
        public static IEnumerable<IptcPropertyItem> GetItems(this IReadOnlyFileTypeIptcMetadata metadata, IptcPropertyKey key) => metadata.TryGetItems(key, out var all) ? all : throw new KeyNotFoundException(key.ToString());
        public static IEnumerable<IptcValue> GetValues(this IReadOnlyFileTypeIptcMetadata metadata, IptcPropertyKey key) => metadata.TryGetValues(key, out var all) ? all : throw new KeyNotFoundException(key.ToString());
    }
    public static class FileTypeMetadataExtensions
    {
        public static IFileTypeMetadataSection GetSection(this IFileTypeMetadata metadata, FileTypeMetadataSectionKind sectionKind) => metadata.TryGetSection(sectionKind, out IFileTypeMetadataSection it) ? it : throw new KeyNotFoundException(sectionKind.ToString());
        public static TSection GetSection<TSection>(this IFileTypeMetadata metadata, FileTypeMetadataSectionKind sectionKind) where TSection : class, IFileTypeMetadataSection => (TSection)metadata.GetSection(sectionKind);
        public static bool TryGetSection<TSection>(this IFileTypeMetadata metadata, FileTypeMetadataSectionKind sectionKind, out TSection section) where TSection : class, IFileTypeMetadataSection { section = metadata.TryGetSection(sectionKind, out IFileTypeMetadataSection it) ? it as TSection : null; return section != null; }
    }
    public static class ReadOnlyFileTypeMetadataExtensions
    {
        public static IReadOnlyFileTypeMetadataSection GetSection(this IReadOnlyFileTypeMetadata metadata, FileTypeMetadataSectionKind sectionKind) => metadata.TryGetSection(sectionKind, out IReadOnlyFileTypeMetadataSection it) ? it : throw new KeyNotFoundException(sectionKind.ToString());
        public static TSection GetSection<TSection>(this IReadOnlyFileTypeMetadata metadata, FileTypeMetadataSectionKind sectionKind) where TSection : class, IReadOnlyFileTypeMetadataSection => (TSection)metadata.GetSection(sectionKind);
        public static bool TryGetSection<TSection>(this IReadOnlyFileTypeMetadata metadata, FileTypeMetadataSectionKind sectionKind, out TSection section) where TSection : class, IReadOnlyFileTypeMetadataSection { section = metadata.TryGetSection(sectionKind, out IReadOnlyFileTypeMetadataSection it) ? it as TSection : null; return section != null; }
    }
    public static class ReadOnlyFileTypeDocumentExtensions
    {
        public static IFileTypeCompositeBitmap<TPixel> GetCompositeBitmap<TPixel>(this IReadOnlyFileTypeDocument document) where TPixel : unmanaged => (IFileTypeCompositeBitmap<TPixel>)document.GetCompositeBitmap(PixelFormats.Of<TPixel>());
        public static IFileTypeCompositeBitmap<ColorBgra32> GetCompositeBitmapBgra32(this IReadOnlyFileTypeDocument document) => document.GetCompositeBitmap<ColorBgra32>();
    }

    public static class FileTypePropertyBagExtensions
    {
        static string Said<T>(T value) => value is IFormattable f ? f.ToString(null, CultureInfo.InvariantCulture) : value?.ToString();
        public static void Add<T>(this IFileTypePropertyBag propertyBag, string key, in T value) where T : IParsable<T> => propertyBag.Add(key, Said(value));
        public static void Add<T>(this IFileTypePropertyBag propertyBag, KeyValuePair<string, T> item) where T : IParsable<T> => propertyBag.Add(item.Key, Said(item.Value));
        public static void SetItem<T>(this IFileTypePropertyBag propertyBag, string key, in T value) where T : IParsable<T> => propertyBag[key] = Said(value);
        public static void SetItem<T>(this IFileTypePropertyBag propertyBag, KeyValuePair<string, T> item) where T : IParsable<T> => propertyBag[item.Key] = Said(item.Value);
        public static void SetItems<T>(this IFileTypePropertyBag propertyBag, IEnumerable<KeyValuePair<string, T>> items) where T : IParsable<T> { foreach (var (key, value) in items) propertyBag[key] = Said(value); }
    }
    public static class FileTypePropertyBagEnumExtensions
    {
        public static void Add<TEnum>(this IFileTypePropertyBag propertyBag, string key, TEnum value) where TEnum : struct, Enum => propertyBag.Add(key, value.ToString());
        public static void Add<TEnum>(this IFileTypePropertyBag propertyBag, KeyValuePair<string, TEnum> item) where TEnum : struct, Enum => propertyBag.Add(item.Key, item.Value.ToString());
        public static void SetItem<TEnum>(this IFileTypePropertyBag propertyBag, string key, TEnum value) where TEnum : struct, Enum => propertyBag[key] = value.ToString();
        public static void SetItem<TEnum>(this IFileTypePropertyBag propertyBag, KeyValuePair<string, TEnum> item) where TEnum : struct, Enum => propertyBag[item.Key] = item.Value.ToString();
        public static void SetItems<TEnum>(this IFileTypePropertyBag propertyBag, IEnumerable<KeyValuePair<string, TEnum>> items) where TEnum : struct, Enum { foreach (var (key, value) in items) propertyBag[key] = value.ToString(); }
    }
    public static class ReadOnlyFileTypePropertyBagExtensions
    {
        static string Of(IReadOnlyFileTypePropertyBag bag, string key) => bag != null && ((IReadOnlyDictionary<string, string>)bag).TryGetValue(key, out var it) ? it : null;
        public static bool TryGetValue<T>(this IReadOnlyFileTypePropertyBag propertyBag, string key, out T value) where T : IParsable<T> => T.TryParse(Of(propertyBag, key), CultureInfo.InvariantCulture, out value);
        public static T GetValue<T>(this IReadOnlyFileTypePropertyBag propertyBag, string key, in T defaultValue) where T : IParsable<T> => T.TryParse(Of(propertyBag, key), CultureInfo.InvariantCulture, out var it) ? it : defaultValue;
    }
    public static class ReadOnlyFileTypePropertyBagEnumExtensions
    {
        public static bool TryGetValue<TEnum>(this IReadOnlyFileTypePropertyBag propertyBag, string key, out TEnum value) where TEnum : struct, Enum { value = default; return propertyBag != null && ((IReadOnlyDictionary<string, string>)propertyBag).TryGetValue(key, out var it) && Enum.TryParse(it, out value); }
        public static TEnum GetValue<TEnum>(this IReadOnlyFileTypePropertyBag propertyBag, string key, TEnum defaultValue) where TEnum : struct, Enum => propertyBag.TryGetValue(key, out TEnum it) ? it : defaultValue;
    }

    public static class FileTypesService1Extensions
    {
        public static IJpegFileType CreateJpegFileType(this IFileTypesService1 service) => new JpegKind();
        public static IPngFileType CreatePngFileType(this IFileTypesService1 service) => new PngKind();
        public static IFileTypeInfo FindFileTypeForLoadingExtension(this IFileTypesService1 service, string ext) => service.Infos.FirstOrDefault(i => i.CanLoadExtension(ext));
        public static IFileTypeInfo FindFileTypeForSavingExtension(this IFileTypesService1 service, string ext) => service.Infos.FirstOrDefault(i => i.CanSaveExtension(ext));
        static T Or<T>(Func<T> how) where T : class { try { return how(); } catch { return null; } }
        public static IFileTypeDocument LoadFileAsDocument(this IFileTypesService1 service, string filePath)
        {
            var type = service.FindFileTypeForLoadingExtension(Path.GetExtension(filePath)) ?? throw new NotSupportedException(filePath);
            using var from = File.OpenRead(filePath);
            return type.CreateInstance().CreateLoader().Load(from);
        }
        public static IFileTypeBitmapSource LoadFileAsBitmap(this IFileTypesService1 service, string filePath) { var it = service.LoadFileAsDocument(filePath); return it.GetCompositeBitmap(it.PixelFormat); }
        public static IFileTypeBitmapSource LoadFileAsBitmap(this IFileTypesService1 service, string filePath, in PixelFormat targetPixelFormat, IColorContext targetColorContext = null) => Kind.Of(targetPixelFormat).Sheet(service.LoadFileAsBitmap(filePath), targetColorContext);
        public static IFileTypeBitmapSource<TPixel> LoadFileAsBitmap<TPixel>(this IFileTypesService1 service, string filePath, IColorContext targetColorContext = null) where TPixel : unmanaged => (IFileTypeBitmapSource<TPixel>)service.LoadFileAsBitmap(filePath, PixelFormats.Of<TPixel>(), targetColorContext);
        public static IFileTypeBitmapSource<ColorBgra32> LoadFileAsBitmapBgra32(this IFileTypesService1 service, string filePath, IColorContext targetColorContext = null) => service.LoadFileAsBitmap<ColorBgra32>(filePath, targetColorContext);
        public static IFileTypeDocument TryLoadFileAsDocument(this IFileTypesService1 service, string filePath) => Or(() => service.LoadFileAsDocument(filePath));
        public static IFileTypeBitmapSource TryLoadFileAsBitmap(this IFileTypesService1 service, string filePath) => Or(() => service.LoadFileAsBitmap(filePath));
        public static IFileTypeBitmapSource TryLoadFileAsBitmap(this IFileTypesService1 service, string filePath, in PixelFormat targetPixelFormat, IColorContext targetColorContext = null) { var format = targetPixelFormat; return Or(() => service.LoadFileAsBitmap(filePath, format, targetColorContext)); }
        public static IFileTypeBitmapSource<TPixel> TryLoadFileAsBitmap<TPixel>(this IFileTypesService1 service, string filePath, IColorContext targetColorContext = null) where TPixel : unmanaged => Or(() => service.LoadFileAsBitmap<TPixel>(filePath, targetColorContext));
        public static IFileTypeBitmapSource<ColorBgra32> TryLoadFileAsBitmapBgra32(this IFileTypesService1 service, string filePath, IColorContext targetColorContext = null) => Or(() => service.LoadFileAsBitmapBgra32(filePath, targetColorContext));
    }

    // ----------------------------------------------------------------------------------- what a plugin builds its format on
    sealed class Info : Kept, IFileTypeInfo
    {
        readonly Func<IFileType> _make;
        readonly IFileTypeInfoOptionsCommon1 _says;
        readonly Type _of;
        public Info(Type of, string name, IFileTypeInfoOptionsCommon1 says, Func<IFileType> make, bool mine = false) { _of = of; Name = name; _says = says; _make = make; IsBuiltIn = mine; }
        public string Name { get; }
        public bool IsBuiltIn { get; }
        public string AssemblyLocation => _of.Assembly.Location;
        public IPluginSupportInfo SupportInfo => PluginSupportInfo.GetPluginSupportInfo(_of);
        public bool IsSavingConfigurable => _says.IsSavingConfigurable;
        public IReadOnlyList<string> LoadExtensions => _says.LoadExtensions ?? Array.Empty<string>();
        public IReadOnlyList<string> SaveExtensions => _says.SaveExtensions ?? Array.Empty<string>();
        public bool SupportsCancellationExceptions => _says.SupportsCancellationExceptions;
        public bool SupportsSavingLayers => _says.SupportsSavingLayers;
        public IFileType CreateInstance() => _make();
        public bool Equals(IFileTypeInfo o) => o is Info i && i._of == _of && i.Name == Name;
        public bool Equals(IPluginInfo o) => Equals(o as IFileTypeInfo);
        public override bool Equals(object o) => Equals(o as IFileTypeInfo);
        public override int GetHashCode() => HashCode.Combine(_of, Name);
    }

    public abstract class FileType : RefTrackedObject, IFileType
    {
        protected FileType(IFileTypeHost host, string name, FileTypeOptions options) { Given = host?.Services; Info = new Info(GetType(), name, options, () => this); }
        internal IFileTypeServiceProvider Given { get; }
        public IFileTypeInfo Info { get; }
        public string Name => Info.Name;
        protected IFileTypeServiceProvider Services => Given;
        public IFileTypeLoader CreateLoader() => OnCreateLoader() ?? throw new NotSupportedException("It can only save files");
        public IFileTypeSaver CreateSaver() => OnCreateSaver() ?? throw new NotSupportedException("It can only open files");
        protected virtual IFileTypeLoader OnCreateLoader() => throw new NotSupportedException("It can only save files");
        protected virtual IFileTypeSaver OnCreateSaver() => throw new NotSupportedException("It can only open files");
        protected override void Dispose(bool disposing) => base.Dispose(disposing);
        public sealed override bool Equals(object obj) => ReferenceEquals(this, obj);
        public sealed override int GetHashCode() => System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(this);
    }
    public abstract class FileTypeLoader : RefTrackedObject, IFileTypeLoader
    {
        readonly IFileType _of;
        protected FileTypeLoader(IFileType fileType) => _of = fileType;
        protected IFileTypeInfo Info => _of.Info;
        protected IFileTypeServiceProvider Services => (_of as FileType)?.Given ?? new Offered();
        protected override void Dispose(bool disposing) => base.Dispose(disposing);
        public IFileTypeDocument Load(Stream input) => OnLoad(new Loading(input));
        protected abstract IFileTypeDocument OnLoad(IFileTypeLoadContext context);
    }
    public abstract class FileTypeSaver : RefTrackedObject, IFileTypeSaver
    {
        readonly IFileType _of;
        protected FileTypeSaver(IFileType fileType) => _of = fileType;
        protected IFileTypeInfo Info => _of.Info;
        protected IFileTypeServiceProvider Services => (_of as FileType)?.Given ?? new Offered();
        protected override void Dispose(bool disposing) => base.Dispose(disposing);
        public IFileTypeSaveOptions CreateDefaultSaveOptions() => OnCreateDefaultSaveOptions();
        public IFileTypeSaveOptionsControl CreateSaveOptionsControl() => OnCreateSaveOptionsControl();
        public IFileTypeSaveOptions CreateSaveOptionsForDocument(IReadOnlyFileTypeDocument document, IFileTypeSaveOptions proposedOptions, IReadOnlyFileTypePropertyBag metadataFromLoad) => OnCreateSaveOptionsForDocument(new Proposal(document, proposedOptions, metadataFromLoad ?? new Bag()));
        public void Save(Stream output, IReadOnlyFileTypeDocument document, IFileTypeSaveOptions options, ProgressEventHandler progressCallback = null) => OnSave(new Writing(output, document, options ?? CreateDefaultSaveOptions(), progressCallback ?? ((_, _) => { })));
        protected virtual IFileTypeSaveOptions OnCreateDefaultSaveOptions() => new NoOptions();
        protected virtual IFileTypeSaveOptionsControl OnCreateSaveOptionsControl() => new FileTypeSaveOptionsControl();
        protected virtual IFileTypeSaveOptions OnCreateSaveOptionsForDocument(ICreateSaveOptionsForDocumentContext context) => context.ProposedOptions.Clone();
        protected abstract void OnSave(IFileTypeSaveContext context);
    }
    public abstract class FileTypeSaveOptions : IFileTypeSaveOptions
    {
        public FileTypeSaveOptions() { }
        protected FileTypeSaveOptions(FileTypeSaveOptions copyMe) { }
        public FileTypeSaveOptions Clone() => OnClone();
        IFileTypeSaveOptions IFileTypeSaveOptions.Clone() => OnClone();
        object ICloneable.Clone() => OnClone();
        public void DeserializeFrom(IReadOnlyFileTypePropertyBag input) => OnDeserializeFrom(input);
        public void SerializeTo(IFileTypePropertyBag output) => OnSerializeTo(output);
        protected abstract FileTypeSaveOptions OnClone();
        protected abstract void OnDeserializeFrom(IReadOnlyFileTypePropertyBag input);
        protected abstract void OnSerializeTo(IFileTypePropertyBag output);
    }
    sealed class NoOptions : FileTypeSaveOptions { protected override FileTypeSaveOptions OnClone() => new NoOptions(); protected override void OnDeserializeFrom(IReadOnlyFileTypePropertyBag input) { } protected override void OnSerializeTo(IFileTypePropertyBag output) { } }

    public class FileTypeSaveOptionsControl : UserControl, IFileTypeSaveOptionsControl
    {
        IFileTypeSaveOptions _it;
        public FileTypeSaveOptionsControl() { }
        public IFileTypeSaveOptions Options { get => _it; set { if (ReferenceEquals(_it, value)) return; _it = value; OnOptionsChanged(); } }
        protected virtual void OnOptionsChanged() => OptionsChanged?.Invoke(this, EventArgs.Empty);
        public event EventHandler OptionsChanged;
    }
    public class FileTypeSaveOptionsControl<TSaveOptions> : FileTypeSaveOptionsControl where TSaveOptions : IFileTypeSaveOptions
    {
        public FileTypeSaveOptionsControl() { }
        public new TSaveOptions Options { get => (TSaveOptions)base.Options; set => base.Options = value; }
    }

    public abstract class PropertyBasedFileType : FileType
    {
        protected PropertyBasedFileType(IFileTypeHost host, string name, FileTypeOptions options) : base(host, name, options) { }
        protected sealed override IFileTypeLoader OnCreateLoader() => OnCreatePropertyBasedLoader();
        protected sealed override IFileTypeSaver OnCreateSaver() => OnCreatePropertyBasedSaver();
        protected virtual PropertyBasedFileTypeLoader OnCreatePropertyBasedLoader() => throw new NotSupportedException("It can only save files");
        protected virtual PropertyBasedFileTypeSaver OnCreatePropertyBasedSaver() => throw new NotSupportedException("It can only open files");
    }
    public abstract class PropertyBasedFileTypeLoader : FileTypeLoader
    {
        protected PropertyBasedFileTypeLoader(PropertyBasedFileType fileType) : base(fileType) { }
        protected sealed override IFileTypeDocument OnLoad(IFileTypeLoadContext context) => OnLoad(context as IPropertyBasedFileTypeLoadContext ?? new Loading(context.Input));
        protected abstract IFileTypeDocument OnLoad(IPropertyBasedFileTypeLoadContext context);
    }
    public abstract class PropertyBasedFileTypeSaver : FileTypeSaver
    {
        protected PropertyBasedFileTypeSaver(PropertyBasedFileType fileType) : base(fileType) { }
        public new IPropertyBasedFileTypeSaveOptions CreateDefaultSaveOptions() => new ByProperties(CreateDefaultSaveProperties());
        protected static ControlInfo CreateDefaultSaveOptionsUI(PropertyCollection properties) => ControlInfo.CreateDefaultConfigUI(properties);
        public PropertyCollection CreateDefaultSaveProperties() => OnCreateDefaultSaveProperties().Clone();
        public ControlInfo CreateSaveOptionsUI(PropertyCollection properties) => OnCreateSaveOptionsUI(properties.Clone()).Clone();
        public PropertyCollection CreateSavePropertiesForDocument(IReadOnlyFileTypeDocument document, PropertyCollection proposedProperties, IReadOnlyFileTypePropertyBag metadataFromLoad) => OnCreateSavePropertiesForDocument(new ProposedProperties(document, proposedProperties.Clone(), metadataFromLoad ?? new Bag()));
        protected sealed override IFileTypeSaveOptions OnCreateDefaultSaveOptions() => CreateDefaultSaveOptions();
        protected abstract PropertyCollection OnCreateDefaultSaveProperties();
        protected sealed override FileTypeSaveOptionsControl OnCreateSaveOptionsControl() => new();
        protected sealed override IFileTypeSaveOptions OnCreateSaveOptionsForDocument(ICreateSaveOptionsForDocumentContext context) => new ByProperties(CreateSavePropertiesForDocument(context.Document, ((IPropertyBasedFileTypeSaveOptions)context.ProposedOptions).Properties, context.MetadataFromLoad));
        protected virtual ControlInfo OnCreateSaveOptionsUI(PropertyCollection properties) => CreateDefaultSaveOptionsUI(properties);
        protected virtual PropertyCollection OnCreateSavePropertiesForDocument(ICreateSavePropertiesForDocumentContext context) => context.ProposedProperties;
        protected sealed override void OnSave(IFileTypeSaveContext context) => OnSave(context as IPropertyBasedFileTypeSaveContext ?? new Writing(context.Output, context.Document, context.Options, context.ProgressCallback));
        protected abstract void OnSave(IPropertyBasedFileTypeSaveContext context);
    }

    // ----------------------------------------------------------------------------------- the host's own side of it
    abstract class Kept : IObjectRef, IInternalImpl { public bool IsDisposed => false; public void Dispose() { } }

    sealed record Loading(Stream Input) : IPropertyBasedFileTypeLoadContext { public IFileTypeDocumentFactory Factory => Workshop.It; public IFileTypePropertyBag MetadataForSaveOptions { get; } = new Bag(); }
    sealed record Writing(Stream Output, IReadOnlyFileTypeDocument Document, IFileTypeSaveOptions Options, ProgressEventHandler ProgressCallback) : IPropertyBasedFileTypeSaveContext { IPropertyBasedFileTypeSaveOptions IPropertyBasedFileTypeSaveContext1.Options => (IPropertyBasedFileTypeSaveOptions)Options; }
    sealed record Proposal(IReadOnlyFileTypeDocument Document, IFileTypeSaveOptions ProposedOptions, IReadOnlyFileTypePropertyBag MetadataFromLoad) : ICreateSaveOptionsForDocumentContext;
    sealed record ProposedProperties(IReadOnlyFileTypeDocument Document, PropertyCollection Proposed, IReadOnlyFileTypePropertyBag MetadataFromLoad) : ICreateSavePropertiesForDocumentContext { PropertyCollection ICreateSavePropertiesForDocumentContext1.ProposedProperties => Proposed; }

    sealed class ByProperties : IPropertyBasedFileTypeSaveOptions
    {
        public ByProperties(PropertyCollection of) => Properties = of.Clone();
        public PropertyCollection Properties { get; }
        public IEnumerable<string> PropertyNames => Properties.PropertyNames;
        public Property GetProperty(object propertyName) => Properties[propertyName];
        public T GetProperty<T>(object propertyName) where T : Property => (T)Properties[propertyName];
        public IPropertyBasedFileTypeSaveOptions Clone() => new ByProperties(Properties);
        IFileTypeSaveOptions IFileTypeSaveOptions.Clone() => Clone();
        object ICloneable.Clone() => Clone();
        public void SerializeTo(IFileTypePropertyBag output) { foreach (var p in Properties) output[p.Name] = Convert.ToString(p.Value, CultureInfo.InvariantCulture); }
        public void DeserializeFrom(IReadOnlyFileTypePropertyBag input)
        {
            foreach (var p in Properties)
                if (!p.ReadOnly && ((IReadOnlyDictionary<string, string>)input).TryGetValue(p.Name, out var said) && p.Value is { } now)
                    try { p.Value = now is Enum ? Enum.Parse(now.GetType(), said) : Convert.ChangeType(said, now.GetType(), CultureInfo.InvariantCulture); } catch (Exception e) when (e is FormatException or ArgumentException or InvalidCastException or OverflowException) { }
        }
    }

    // words by name
    class Bag : IFileTypePropertyBag
    {
        protected Dictionary<string, string> _all;
        public Bag(IEnumerable<KeyValuePair<string, string>> from = null) => _all = from == null ? new() : new(from);
        internal void Take(IEnumerable<KeyValuePair<string, string>> from) => _all = new(from);
        public int Count => _all.Count;
        public ICollection<string> Keys => _all.Keys;
        public ICollection<string> Values => _all.Values;
        public string this[string key] { get => _all[key]; set => _all[key] = value; }
        public bool ContainsKey(string key) => _all.ContainsKey(key);
        public bool TryGetValue(string key, out string value) => _all.TryGetValue(key, out value);
        IEnumerable<string> IReadOnlyDictionary<string, string>.Keys => _all.Keys;
        IEnumerable<string> IReadOnlyDictionary<string, string>.Values => _all.Values;
        string IReadOnlyDictionary<string, string>.this[string key] => _all[key];
        public void Add(string key, string value) => _all.Add(key, value);
        public bool Remove(string key) => _all.Remove(key);
        public void Add(KeyValuePair<string, string> item) => _all.Add(item.Key, item.Value);
        public void Clear() => _all.Clear();
        public bool Contains(KeyValuePair<string, string> item) => _all.Contains(item);
        public void CopyTo(KeyValuePair<string, string>[] to, int at) => ((ICollection<KeyValuePair<string, string>>)_all).CopyTo(to, at);
        public bool Remove(KeyValuePair<string, string> item) => ((ICollection<KeyValuePair<string, string>>)_all).Remove(item);
        bool ICollection<KeyValuePair<string, string>>.IsReadOnly => false;
        public IEnumerator<KeyValuePair<string, string>> GetEnumerator() => _all.GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => _all.GetEnumerator();
    }
    // (read like a bag, changed only by a transaction)
    sealed class CustomPart : Bag, IFileTypeCustomMetadata
    {
        public CustomPart(IEnumerable<KeyValuePair<string, string>> from = null) : base(from) { }
        public bool IsDisposed => false; public void Dispose() { }
        public FileTypeMetadataSectionKind Kind => FileTypeMetadataSectionKind.Custom;
        public IFileTypeCustomMetadata Clone() => new CustomPart(_all);
        object ICloneable.Clone() => Clone();
        public IFileTypeCustomMetadataTransaction CreateTransaction() => new CustomChange(this);
        IFileTypeMetadataSectionTransaction IFileTypeMetadataSection.CreateTransaction() => CreateTransaction();
    }
    sealed class CustomChange : Bag, IFileTypeCustomMetadataTransaction
    {
        CustomPart _of;
        public CustomChange(CustomPart of) : base(of) => _of = of;
        public bool IsDisposed => _of == null;
        public void Cancel() => _of = null;
        public void Commit() { _of?.Take(_all); _of = null; }
        public void Dispose() => Commit();
        public void ReplaceFrom(IReadOnlyFileTypeCustomMetadata source) => Take(source);
        public void ReplaceFrom(IReadOnlyFileTypeMetadataSection source) => Take((IReadOnlyFileTypeCustomMetadata)source);
    }

    sealed class ExifPart : IFileTypeExifMetadata, IFileTypeExifMetadataTransaction
    {
        List<ExifPropertyItem> _all;
        ExifPart _of;
        public ExifPart(IEnumerable<ExifPropertyItem> from = null, ExifPart of = null) { _all = new(from ?? Array.Empty<ExifPropertyItem>()); _of = of; }
        public bool IsDisposed => false;
        public void Dispose() => Commit();
        public void Cancel() => _of = null;
        public void Commit() { if (_of != null) _of._all = new(_all); _of = null; }
        public FileTypeMetadataSectionKind Kind => FileTypeMetadataSectionKind.Exif;
        public IEnumerable<ExifPropertyItem> Items => _all.ToArray();
        public ICollection<ExifPropertyPath> Paths => _all.Select(i => i.Path).Distinct().ToArray();
        public bool ContainsPath(ExifPropertyPath path) => _all.Any(i => i.Path == path);
        public bool TryGetItems(ExifPropertyPath path, out IEnumerable<ExifPropertyItem> items) { var some = _all.Where(i => i.Path == path).ToArray(); items = some; return some.Length > 0; }
        public bool TryGetValues(ExifPropertyPath path, out IEnumerable<ExifValue> values) { var some = _all.Where(i => i.Path == path).Select(i => i.Value).ToArray(); values = some; return some.Length > 0; }
        public IEnumerator<KeyValuePair<ExifPropertyPath, IEnumerable<ExifValue>>> GetEnumerator() => _all.GroupBy(i => i.Path).Select(g => new KeyValuePair<ExifPropertyPath, IEnumerable<ExifValue>>(g.Key, g.Select(i => i.Value).ToArray())).ToList().GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
        public IFileTypeExifMetadata Clone() => new ExifPart(_all);
        object ICloneable.Clone() => Clone();
        public IFileTypeExifMetadataTransaction CreateTransaction() => new ExifPart(_all, this);
        IFileTypeMetadataSectionTransaction IFileTypeMetadataSection.CreateTransaction() => CreateTransaction();
        public void Clear() => _all.Clear();
        public void ReplaceFrom(IReadOnlyFileTypeExifMetadata source) => _all = new(source.Items);
        public void ReplaceFrom(IReadOnlyFileTypeMetadataSection source) => ReplaceFrom((IReadOnlyFileTypeExifMetadata)source);
        public bool Remove(ExifPropertyPath path) => _all.RemoveAll(i => i.Path == path) > 0;
        public void RemoveRange(IEnumerable<ExifPropertyPath> paths) { foreach (var p in paths.ToArray()) Remove(p); }
        public void SetItem(ExifPropertyPath path, ExifValue value) => SetItem(new ExifPropertyItem(path, value));
        public void SetItem(ExifPropertyPath path, IEnumerable<ExifValue> values) { var some = values.Select(v => new ExifPropertyItem(path, v)).ToArray(); Remove(path); _all.AddRange(some); }
        public void SetItem(ExifPropertyItem item) { Remove(item.Path); _all.Add(item); }
        public void SetItems(IEnumerable<KeyValuePair<ExifPropertyPath, ExifValue>> items) { foreach (var (path, value) in items.ToArray()) SetItem(path, value); }
        public void SetItems(IEnumerable<KeyValuePair<ExifPropertyPath, IEnumerable<ExifValue>>> items) { foreach (var (path, values) in items.ToArray()) SetItem(path, values); }
        public void SetItems(IEnumerable<ExifPropertyItem> items) { foreach (var g in items.GroupBy(i => i.Path).ToArray()) SetItem(g.Key, g.Select(i => i.Value)); }
    }

    sealed class IptcPart : IFileTypeIptcMetadata, IFileTypeIptcMetadataTransaction
    {
        List<IptcPropertyItem> _all;
        IptcPart _of;
        public IptcPart(IEnumerable<IptcPropertyItem> from = null, IptcPart of = null) { _all = new(from ?? Array.Empty<IptcPropertyItem>()); _of = of; }
        public bool IsDisposed => false;
        public void Dispose() => Commit();
        public void Cancel() => _of = null;
        public void Commit() { if (_of != null) _of._all = new(_all); _of = null; }
        public FileTypeMetadataSectionKind Kind => FileTypeMetadataSectionKind.Iptc;
        public IEnumerable<IptcPropertyItem> Items => _all.ToArray();
        public ICollection<IptcPropertyKey> Keys => _all.Select(i => i.Key).Distinct().ToArray();
        public bool ContainsKey(IptcPropertyKey key) => _all.Any(i => i.Key == key);
        public bool TryGetItems(IptcPropertyKey key, out IEnumerable<IptcPropertyItem> items) { var some = _all.Where(i => i.Key == key).ToArray(); items = some; return some.Length > 0; }
        public bool TryGetValues(IptcPropertyKey key, out IEnumerable<IptcValue> values) { var some = _all.Where(i => i.Key == key).Select(i => i.Value).ToArray(); values = some; return some.Length > 0; }
        public IEnumerator<KeyValuePair<IptcPropertyKey, IEnumerable<IptcValue>>> GetEnumerator() => _all.GroupBy(i => i.Key).Select(g => new KeyValuePair<IptcPropertyKey, IEnumerable<IptcValue>>(g.Key, g.Select(i => i.Value).ToArray())).ToList().GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
        public IFileTypeIptcMetadata Clone() => new IptcPart(_all);
        object ICloneable.Clone() => Clone();
        public IFileTypeIptcMetadataTransaction CreateTransaction() => new IptcPart(_all, this);
        IFileTypeMetadataSectionTransaction IFileTypeMetadataSection.CreateTransaction() => CreateTransaction();
        public void Clear() => _all.Clear();
        public void ReplaceFrom(IReadOnlyFileTypeIptcMetadata source) => _all = new(source.Items);
        public void ReplaceFrom(IReadOnlyFileTypeMetadataSection source) => ReplaceFrom((IReadOnlyFileTypeIptcMetadata)source);
        public bool Remove(IptcPropertyKey key) => _all.RemoveAll(i => i.Key == key) > 0;
        public void RemoveRange(IEnumerable<IptcPropertyKey> keys) { foreach (var k in keys.ToArray()) Remove(k); }
        public void SetItem(IptcPropertyKey key, IptcValue value) => SetItem(new IptcPropertyItem(key, value));
        public void SetItem(IptcPropertyKey key, IEnumerable<IptcValue> values) { var some = values.Select(v => new IptcPropertyItem(key, v)).ToArray(); Remove(key); _all.AddRange(some); }
        public void SetItem(IptcPropertyItem item) { Remove(item.Key); _all.Add(item); }
        public void SetItems(IEnumerable<KeyValuePair<IptcPropertyKey, IptcValue>> items) { foreach (var (key, value) in items.ToArray()) SetItem(key, value); }
        public void SetItems(IEnumerable<KeyValuePair<IptcPropertyKey, IEnumerable<IptcValue>>> items) { foreach (var (key, values) in items.ToArray()) SetItem(key, values); }
        public void SetItems(IEnumerable<IptcPropertyItem> items) { foreach (var g in items.GroupBy(i => i.Key).ToArray()) SetItem(g.Key, g.Select(i => i.Value)); }
    }

    sealed class XmpPart : IFileTypeXmpMetadata, IFileTypeXmpMetadataTransaction
    {
        XmpPart _of;
        public XmpPart(XmpPacket it = null, XmpPart of = null) { XmpPacket = it; _of = of; }
        public XmpPacket XmpPacket { get; set; }
        public bool IsDisposed => false;
        public void Dispose() => Commit();
        public void Cancel() => _of = null;
        public void Commit() { if (_of != null) _of.XmpPacket = XmpPacket; _of = null; }
        public FileTypeMetadataSectionKind Kind => FileTypeMetadataSectionKind.Xmp;
        public IFileTypeXmpMetadata Clone() => new XmpPart(XmpPacket);
        object ICloneable.Clone() => Clone();
        public IFileTypeXmpMetadataTransaction CreateTransaction() => new XmpPart(XmpPacket, this);
        IFileTypeMetadataSectionTransaction IFileTypeMetadataSection.CreateTransaction() => CreateTransaction();
        public void Clear() => XmpPacket = null;
        public void ReplaceFrom(IReadOnlyFileTypeXmpMetadata source) => XmpPacket = source.XmpPacket;
        public void ReplaceFrom(IReadOnlyFileTypeMetadataSection source) => ReplaceFrom((IReadOnlyFileTypeXmpMetadata)source);
    }

    sealed class HdrPart : IFileTypeHdrMetadata, IFileTypeHdrMetadataTransaction
    {
        HdrPart _of;
        public HdrPart(IReadOnlyFileTypeHdrMetadata from = null, HdrPart of = null) { if (from != null) ReplaceFrom(from); _of = of; }
        public float? ContentMaxLuminanceNits { get; set; }
        public bool IsHdrDocument { get; set; }
        public float SceneReferredSdrWhiteLevelNits { get; set; } = 80;
        public bool IsDisposed => false;
        public void Dispose() => Commit();
        public void Cancel() => _of = null;
        public void Commit() { _of?.ReplaceFrom(this); _of = null; }
        public FileTypeMetadataSectionKind Kind => FileTypeMetadataSectionKind.Hdr;
        public IFileTypeHdrMetadata Clone() => new HdrPart(this);
        object ICloneable.Clone() => Clone();
        public IFileTypeHdrMetadataTransaction CreateTransaction() => new HdrPart(this, this);
        IFileTypeMetadataSectionTransaction IFileTypeMetadataSection.CreateTransaction() => CreateTransaction();
        public void Clear() { ContentMaxLuminanceNits = null; IsHdrDocument = false; SceneReferredSdrWhiteLevelNits = 80; }
        public void ReplaceFrom(IReadOnlyFileTypeHdrMetadata source) { ContentMaxLuminanceNits = source.ContentMaxLuminanceNits; IsHdrDocument = source.IsHdrDocument; SceneReferredSdrWhiteLevelNits = source.SceneReferredSdrWhiteLevelNits; }
        public void ReplaceFrom(IReadOnlyFileTypeMetadataSection source) => ReplaceFrom((IReadOnlyFileTypeHdrMetadata)source);
    }

    sealed class PictureSays : Kept, IFileTypeDocumentMetadata, IFileTypeLayerMetadata
    {
        readonly bool _layer;
        public PictureSays(bool layer = false) => _layer = layer;
        public CustomPart Custom = new(); public ExifPart Exif = new(); public HdrPart Hdr = new(); public IptcPart Iptc = new(); public XmpPart Xmp = new();
        IFileTypeCustomMetadata IFileTypeDocumentMetadata.Custom => Custom; IFileTypeExifMetadata IFileTypeDocumentMetadata.Exif => Exif; IFileTypeHdrMetadata IFileTypeDocumentMetadata.Hdr => Hdr; IFileTypeIptcMetadata IFileTypeDocumentMetadata.Iptc => Iptc; IFileTypeXmpMetadata IFileTypeDocumentMetadata.Xmp => Xmp;
        IReadOnlyFileTypeCustomMetadata IReadOnlyFileTypeDocumentMetadata.Custom => Custom; IReadOnlyFileTypeExifMetadata IReadOnlyFileTypeDocumentMetadata.Exif => Exif; IReadOnlyFileTypeHdrMetadata IReadOnlyFileTypeDocumentMetadata.Hdr => Hdr; IReadOnlyFileTypeIptcMetadata IReadOnlyFileTypeDocumentMetadata.Iptc => Iptc; IReadOnlyFileTypeXmpMetadata IReadOnlyFileTypeDocumentMetadata.Xmp => Xmp;
        IFileTypeCustomMetadata IFileTypeLayerMetadata.Custom => Custom; IReadOnlyFileTypeCustomMetadata IReadOnlyFileTypeLayerMetadata.Custom => Custom;
        public IReadOnlyList<FileTypeMetadataSectionKind> SectionKinds => _layer ? new[] { FileTypeMetadataSectionKind.Custom } : Enum.GetValues<FileTypeMetadataSectionKind>();
        IFileTypeMetadataSection Part(FileTypeMetadataSectionKind kind) => kind == FileTypeMetadataSectionKind.Custom ? Custom : _layer ? null : kind switch { FileTypeMetadataSectionKind.Exif => Exif, FileTypeMetadataSectionKind.Iptc => Iptc, FileTypeMetadataSectionKind.Xmp => Xmp, FileTypeMetadataSectionKind.Hdr => Hdr, _ => null };
        public bool TryGetSection(FileTypeMetadataSectionKind sectionKind, out IFileTypeMetadataSection section) => (section = Part(sectionKind)) != null;
        public bool TryGetSection(FileTypeMetadataSectionKind sectionKind, out IReadOnlyFileTypeMetadataSection section) => (section = Part(sectionKind)) != null;
        public void ReplaceFrom(IReadOnlyFileTypeMetadata source)
        {
            foreach (var kind in SectionKinds)
                if (source.TryGetSection(kind, out IReadOnlyFileTypeMetadataSection from)) { using var change = Part(kind).CreateTransaction(); change.ReplaceFrom(from); }
        }
        public void ReplaceFrom(IReadOnlyFileTypeDocumentMetadata source) => ReplaceFrom((IReadOnlyFileTypeMetadata)source);
        public void ReplaceFrom(IReadOnlyFileTypeLayerMetadata source) => ReplaceFrom((IReadOnlyFileTypeMetadata)source);
        PictureSays Same() { var made = new PictureSays(_layer); made.ReplaceFrom((IReadOnlyFileTypeMetadata)this); return made; }
        IFileTypeMetadata IReadOnlyFileTypeMetadata.Clone() => Same(); IFileTypeDocumentMetadata IReadOnlyFileTypeDocumentMetadata.Clone() => Same(); IFileTypeLayerMetadata IReadOnlyFileTypeLayerMetadata.Clone() => Same(); object ICloneable.Clone() => Same();
    }

    sealed class SheetLock<T> : Lock<T>, IFileTypeBitmapLock<T> where T : unmanaged { public SheetLock(RegionPtr<T> of, object keeps) : base(of, keeps) { } }

    sealed unsafe class Sheet<T> : Picture<T>, IFileTypeBitmapSink<T>, IFileTypeCompositeBitmap<T> where T : unmanaged
    {
        public readonly MemoryBlock Memory;
        readonly Func<IColorContext> _colors;
        public Sheet(SizeInt32 size, Func<IColorContext> colors) : this(new MemoryBlock((long)size.Width * size.Height * sizeof(T)), size, colors) { }
        Sheet(MemoryBlock memory, SizeInt32 size, Func<IColorContext> colors) : base(new RegionPtr<T>((T*)memory.VoidStar, size.Width, size.Height, size.Width * sizeof(T)), memory) { Memory = memory; _colors = colors; }
        public Sheet(RegionPtr<T> of, object keeps, Func<IColorContext> colors) : base(of, keeps) => _colors = colors;
        IColorContext IFileTypeBitmapSource.ColorContext => _colors();
        IFileTypeBitmapLock<T> Whole => new SheetLock<T>(All, this);
        IFileTypeBitmapLock IFileTypeBitmapSource.Lock() => Whole;
        IFileTypeBitmapLock<T> IFileTypeBitmapSource<T>.Lock() => Whole;
        IFileTypeBitmapLock IFileTypeBitmapSink.Lock(RectInt32 rect, BitmapLockOptions lockOptions) => new SheetLock<T>(All.Slice(rect), this);
        IFileTypeBitmapLock<T> IFileTypeBitmapSink<T>.Lock(RectInt32 rect, BitmapLockOptions lockOptions) => new SheetLock<T>(All.Slice(rect), this);
    }

    sealed class SheetLayer<T> : Kept, IFileTypeBitmapLayer<T> where T : unmanaged
    {
        public readonly Sheet<T> Sheet;
        public readonly PictureSays Says = new(true);
        public SheetLayer(Sheet<T> sheet) => Sheet = sheet;
        public LayerBlendMode BlendMode { get; set; }
        public string Name { get; set; } = "";
        public float Opacity { get; set; } = 1;
        public bool Visible { get; set; } = true;
        IFileTypeLayerMetadata IFileTypeLayer.Metadata => Says;
        IReadOnlyFileTypeLayerMetadata IReadOnlyFileTypeLayer.Metadata => Says;
        public PixelFormat PixelFormat => Sheet.PixelFormat;
        public SizeInt32 Size => Sheet.Size;
        IFileTypeBitmapSource IReadOnlyFileTypeLayer.GetBitmap() => Sheet;
        IFileTypeBitmapSource<T> IReadOnlyFileTypeLayer<T>.GetBitmap() => Sheet;
        IFileTypeBitmapSink IFileTypeBitmapLayer.GetBitmap() => Sheet;
        IFileTypeBitmapSink<T> IFileTypeBitmapLayer<T>.GetBitmap() => Sheet;
    }

    // One list of layers, seen as what the plugin asks for.
    class Seen<L, I> : Kept, IList<I>, IReadOnlyList<I> where L : class where I : class
    {
        readonly List<L> _all;
        public Seen(List<L> all) => _all = all;
        static I As(L it) => (I)(object)it;
        static L Mine(I it) => it as L ?? throw new ArgumentException("This layer belongs to a picture of another kind");
        public int Count => _all.Count;
        public bool IsReadOnly => false;
        public I this[int index] { get => As(_all[index]); set => _all[index] = Mine(value); }
        public void Add(I item) => _all.Add(Mine(item));
        public void Insert(int index, I item) => _all.Insert(index, Mine(item));
        public void Clear() => _all.Clear();
        public bool Contains(I item) => _all.Contains(item as L);
        public int IndexOf(I item) => _all.IndexOf(item as L);
        public bool Remove(I item) => _all.Remove(item as L);
        public void RemoveAt(int index) => _all.RemoveAt(index);
        public void CopyTo(I[] to, int at) { foreach (var one in _all) to[at++] = As(one); }
        public IEnumerator<I> GetEnumerator() => _all.Select(As).GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }

    // What the bridge below needs of a document, whatever its pixels are.
    abstract class Sheets : Kept
    {
        public readonly SizeInt32 Extent;
        public readonly PictureSays Says = new();
        public IColorContext Colors = Space.Of(KnownColorSpace.Srgb);
        protected Sheets(SizeInt32 size) => Extent = size;
        static readonly ExifPropertyPath _x = new(ExifSection.Image, 282), _y = new(ExifSection.Image, 283), _unit = new(ExifSection.Image, 296), _space = new(ExifSection.Photo, 40961);
        // (how large it is stands in what the picture says about itself)
        public Resolution Large
        {
            get
            {
                double Of(ExifPropertyPath p) { if (!Says.Exif.TryGetValues(p, out var v) || v.First() is not { Type: ExifValueType.Rational, Data.Count: >= 8 } it) return 0; ExifConverter.DecodeRational(it.Data, out uint n, out uint d); return d == 0 ? 0 : (double)n / d; }
                double x = Of(_x), y = Of(_y);
                if (x <= 0 || y <= 0) return new(96, 96, MeasurementUnit.Inch);
                bool cm = Says.Exif.TryGetValues(_unit, out var u) && u.First() is { Type: ExifValueType.Short } s && ExifConverter.DecodeShort(s.Data) == 3;
                return new(x, y, cm ? MeasurementUnit.Centimeter : MeasurementUnit.Inch);
            }
            set
            {
                if (value.Units == MeasurementUnit.Pixel) throw new ArgumentException("Dots per inch or per centimeter");
                Says.Exif.SetItem(_x, ExifConverter.EncodeRational((uint)Math.Round(value.X * 1000), 1000));
                Says.Exif.SetItem(_y, ExifConverter.EncodeRational((uint)Math.Round(value.Y * 1000), 1000));
                Says.Exif.SetItem(_unit, ExifConverter.EncodeShort((ushort)(value.Units == MeasurementUnit.Centimeter ? 3 : 2)));
            }
        }
        public void Set(IColorContext colors) { Colors = colors ?? throw new ArgumentNullException(nameof(colors)); Says.Exif.SetItem(_space, ExifConverter.EncodeShort((ushort)(colors.ExifColorSpace == ExifColorSpace.Srgb ? 1 : 65535))); }
        public abstract Document AsDocument();
    }

    sealed unsafe class Sheets<T> : Sheets, IFileTypeDocument<T> where T : unmanaged
    {
        sealed class Write : Seen<SheetLayer<T>, IFileTypeLayer>, IFileTypeLayerList { public Write(List<SheetLayer<T>> all) : base(all) { } }
        sealed class WriteT : Seen<SheetLayer<T>, IFileTypeLayer<T>>, IFileTypeLayerList<T> { public WriteT(List<SheetLayer<T>> all) : base(all) { } }
        sealed class Read : Seen<SheetLayer<T>, IReadOnlyFileTypeLayer>, IReadOnlyFileTypeLayerList { public Read(List<SheetLayer<T>> all) : base(all) { } }
        sealed class ReadT : Seen<SheetLayer<T>, IReadOnlyFileTypeLayer<T>>, IReadOnlyFileTypeLayerList<T> { public ReadT(List<SheetLayer<T>> all) : base(all) { } }
        public readonly List<SheetLayer<T>> Layers = new();
        public Sheets(SizeInt32 size) : base(size) { }
        IColorContext Its() => Colors;
        public IFileTypeDocumentFactory Factory => Workshop.It;
        IFileTypeLayerList IFileTypeDocument.Layers => new Write(Layers);
        IFileTypeLayerList<T> IFileTypeDocument<T>.Layers => new WriteT(Layers);
        IReadOnlyFileTypeLayerList IReadOnlyFileTypeDocument.Layers => new Read(Layers);
        IReadOnlyFileTypeLayerList<T> IReadOnlyFileTypeDocument<T>.Layers => new ReadT(Layers);
        IFileTypeDocumentMetadata IFileTypeDocument.Metadata => Says;
        IReadOnlyFileTypeDocumentMetadata IReadOnlyFileTypeDocument.Metadata => Says;
        public PixelFormat PixelFormat => PixelFormats.Of<T>();
        public Resolution Resolution { get => Large; set => Large = value; }
        public SizeInt32 Size => Extent;
        public IColorContext GetColorContext() => Colors;
        public void SetColorContext(IColorContext colorContext) => Set(colorContext);
        IFileTypeBitmapLayer IFileTypeDocument.CreateBitmapLayer() => New();
        IFileTypeBitmapLayer<T> IFileTypeDocument<T>.CreateBitmapLayer() => New();
        SheetLayer<T> New() => new(new Sheet<T>(Extent, Its));
        public void Add(RegionPtr<T> of, object keeps, string name, float opacity, bool visible, LayerBlendMode mode) => Layers.Add(new(new Sheet<T>(of, keeps, Its)) { Name = name, Opacity = opacity, Visible = visible, BlendMode = mode });
        public IFileTypeCompositeBitmap GetCompositeBitmap(in PixelFormat pixelFormat)
        {
            var kind = Kind.Of(pixelFormat);
            if (Layers.Count == 1 && Layers[0] is { Visible: true, Opacity: >= 1, BlendMode: LayerBlendMode.Normal } only) return (IFileTypeCompositeBitmap)kind.Sheet(only.Sheet, null);
            using var all = AsDocument();
            using var flat = new Surface(Extent.Width, Extent.Height);
            all.Flatten(flat);
            var seen = new Sheet<ColorBgra32>(new RegionPtr<ColorBgra32>((ColorBgra32*)flat.GetRowPointer(0), Extent.Width, Extent.Height, flat.Stride), flat, () => Srgb.It);
            return (IFileTypeCompositeBitmap)kind.Sheet(seen, Colors, true);
        }

        // The same as the host's own kind of picture: eight bits, and sRGB.
        public override Document AsDocument()
        {
            var made = new Document(Extent.Width, Extent.Height);
            var large = Large;
            made.DpuUnit = large.Units; made.DpuX = large.X; made.DpuY = large.Y;
            var space = Space.Of(Colors);
            bool same = space.Like(Space.Plain, 0.004);
            foreach (var layer in Layers)
            {
                Picture<ColorBgra32> seen;
                if (Says.Hdr.IsHdrDocument)
                {
                    var light = Pictures.Changed<ColorRgba128Float>(layer.Sheet, space, space.Lit());
                    seen = Pictures.Changed<ColorBgra32>(Bright.Down(light, Says.Hdr.SceneReferredSdrWhiteLevelNits, Says.Hdr.ContentMaxLuminanceNits), space.Lit(), Space.Plain);
                }
                else seen = same ? Pictures.As<ColorBgra32>(layer.Sheet) : Pictures.Changed<ColorBgra32>(layer.Sheet, space, Space.Plain);
                var surface = new Surface(Extent.Width, Extent.Height);
                System.Threading.Tasks.Parallel.For(0, Extent.Height, y => Buffer.MemoryCopy(seen.All.GetRowPtr(y), surface.GetRowPointer(y), 4L * Extent.Width, 4L * Extent.Width));
                made.Layers.Add(new BitmapLayer(surface, true)
                {
                    Name = layer.Name is { Length: > 0 } name ? name : made.Layers.Count == 0 ? "Background" : "Layer " + (made.Layers.Count + 1), Opacity = (byte)Math.Clamp(MathF.Round(layer.Opacity * 255), 0, 255), Visible = layer.Visible,
                    BlendMode = layer.BlendMode, IsBackground = made.Layers.Count == 0,
                });
            }
            return made;
        }
    }

    sealed class Workshop : Kept, IFileTypeDocumentFactory
    {
        public static readonly Workshop It = new();
        public IReadOnlyList<PixelFormat> NativePixelFormats { get; } = new[] { PixelFormats.Bgra32 };
        public IReadOnlyList<PixelFormat> SupportedPixelFormats { get; } = new[]
        {
            PixelFormats.Bgr24, PixelFormats.Bgr32, PixelFormats.Bgr48, PixelFormats.Bgra32, PixelFormats.Bgra64, PixelFormats.Pbgra32, PixelFormats.Pbgra64, PixelFormats.Prgba32, PixelFormats.Prgba64, PixelFormats.Prgba64Half, PixelFormats.Prgba128Float,
            PixelFormats.Rgb24, PixelFormats.Rgb32, PixelFormats.Rgb48, PixelFormats.Rgb48Half, PixelFormats.Rgb64, PixelFormats.Rgb64Half, PixelFormats.Rgb96Float, PixelFormats.Rgb128Float, PixelFormats.Rgba32, PixelFormats.Rgba64, PixelFormats.Rgba64Half,
            PixelFormats.Rgba128Float, PixelFormats.Cmyk32, PixelFormats.Cmyk64,
        };
        public IFileTypeDocument CreateDocument(SizeInt32 size, in PixelFormat pixelFormat) => size.Width <= 0 || size.Height <= 0 ? throw new ArgumentOutOfRangeException(nameof(size)) : Kind.Of(pixelFormat).Sheets(size);
        public IFileTypeDocumentMetadata CreateDocumentMetadata() => new PictureSays();
        public IFileTypeLayerMetadata CreateLayerMetadata() => new PictureSays(true);
        public IFileTypeMetadataSection CreateMetadataSection(FileTypeMetadataSectionKind sectionKind) => sectionKind switch { FileTypeMetadataSectionKind.Exif => new ExifPart(), FileTypeMetadataSectionKind.Iptc => new IptcPart(), FileTypeMetadataSectionKind.Xmp => new XmpPart(), FileTypeMetadataSectionKind.Hdr => new HdrPart(), _ => new CustomPart() };
        public IFileTypePropertyBag CreatePropertyBag() => new Bag();
    }

    // ----------------------------------------------------------------------------------- the bridge: a newer format as the host knows formats, and the host's own as newer ones
    static unsafe class Bridge
    {
        public static PaintDotNet.FileType Of(IFileType it) => it is PropertyBasedFileType with ? new WithProperties(with) : new WithControl(it);
        static PaintDotNet.FileTypeOptions Options(IFileTypeInfo i) => new() { SupportsLayers = i.SupportsSavingLayers, SupportsCancellation = i.SupportsCancellationExceptions, LoadExtensions = i.LoadExtensions, SaveExtensions = i.SaveExtensions };

        public static Document Open(IFileType it, Stream input) => (it.CreateLoader().Load(input) as Sheets ?? throw new InvalidDataException("The plugin read nothing")).AsDocument();

        public static IFileTypeDocument From(Document it, bool layers)
        {
            var size = new SizeInt32(it.Width, it.Height);
            var made = new Sheets<ColorBgra32>(size) { Resolution = it.DpuUnit == MeasurementUnit.Pixel ? new(96, 96, MeasurementUnit.Inch) : it.Resolution };
            made.Set(made.Colors);
            void Add(Surface s, string name, float opacity, bool visible, LayerBlendMode mode) => made.Add(new RegionPtr<ColorBgra32>((ColorBgra32*)s.GetRowPointer(0), it.Width, it.Height, s.Stride), s, name, opacity, visible, mode);
            if (layers || it.Layers.Count == 1 && it.Layers[0] is BitmapLayer { Visible: true, Opacity: 255, BlendMode: LayerBlendMode.Normal }) foreach (var layer in it.Layers) Add(layer.Pixels, layer.Name, layer.Opacity / 255f, layer.Visible, layer.BlendMode);
            else { var flat = new Surface(it.Width, it.Height); it.Flatten(flat); Add(flat, "Background", 1, true, LayerBlendMode.Normal); }
            return made;
        }

        sealed class WithProperties : PaintDotNet.PropertyBasedFileType, IPluginSupportInfoProvider
        {
            readonly PropertyBasedFileType _it;
            public WithProperties(PropertyBasedFileType it) : base(it.Name, Options(it.Info)) => _it = it;
            PropertyBasedFileTypeSaver Saver => (PropertyBasedFileTypeSaver)_it.CreateSaver();
            public IPluginSupportInfo GetPluginSupportInfo() => _it.Info.SupportInfo;
            protected override Document OnLoad(Stream input) => Open(_it, input);
            public override PropertyCollection OnCreateSavePropertyCollection() => Saver.CreateDefaultSaveProperties();
            public override ControlInfo OnCreateSaveConfigUI(PropertyCollection props) => Saver.CreateSaveOptionsUI(props);
            protected override void OnSaveT(Document input, Stream output, PropertyBasedSaveConfigToken token, Surface scratch, ProgressEventHandler progress) => Saver.Save(output, From(input, SupportsLayers), new ByProperties(token.Properties), progress);
        }

        sealed class Wish : SaveConfigToken { public readonly IFileTypeSaveOptions It; public Wish(IFileTypeSaveOptions it) => It = it; public override object Clone() => new Wish(It.Clone()); }
        sealed class WithControl : PaintDotNet.FileType, IPluginSupportInfoProvider
        {
            readonly IFileType _it;
            public WithControl(IFileType it) : base(it.Info.Name, Options(it.Info)) => _it = it;
            public IPluginSupportInfo GetPluginSupportInfo() => _it.Info.SupportInfo;
            protected override Document OnLoad(Stream input) => Open(_it, input);
            protected override SaveConfigToken OnCreateDefaultSaveConfigToken() => _it.Info.IsSavingConfigurable ? new Wish(_it.CreateSaver().CreateDefaultSaveOptions()) : new SaveConfigToken();
            public override SaveConfigWidget CreateSaveConfigWidget() => _it.Info.IsSavingConfigurable && _it.CreateSaver().CreateSaveOptionsControl() is Control c ? new Holder(c) : new NoSaveConfigWidget();
            protected override void OnSave(Document input, Stream output, SaveConfigToken token, Surface scratch, ProgressEventHandler progress) { var saver = _it.CreateSaver(); saver.Save(output, From(input, SupportsLayers), (token as Wish)?.It ?? saver.CreateDefaultSaveOptions(), progress); }
        }
        sealed class Holder : SaveConfigWidget
        {
            readonly Control _it;
            bool _giving;
            IFileTypeSaveOptionsControl Its => (IFileTypeSaveOptionsControl)_it;
            public Holder(Control it)
            {
                _it = it;
                Controls.Add(it);
                Size = it.Size;
                it.SizeChanged += (_, _) => Size = it.Size;
                Its.OptionsChanged += (_, _) => { if (!_giving) UpdateToken(); };
            }
            protected override void InitWidgetFromToken(SaveConfigToken sourceToken) { _giving = true; try { Its.Options = ((Wish)sourceToken).It.Clone(); } finally { _giving = false; } }
            protected override void InitTokenFromWidget() { if (Its.Options is { } now) token = new Wish(now.Clone()); }
        }
    }

    abstract class Wanted<TSelf> : IFileTypeSaveOptions where TSelf : Wanted<TSelf>
    {
        public IFileTypeSaveOptions Clone() => (IFileTypeSaveOptions)MemberwiseClone();
        object ICloneable.Clone() => MemberwiseClone();
        public void SerializeTo(IFileTypePropertyBag output) { foreach (var p in typeof(TSelf).GetProperties()) output[p.Name] = Convert.ToString(p.GetValue(this), CultureInfo.InvariantCulture); }
        public void DeserializeFrom(IReadOnlyFileTypePropertyBag input)
        {
            foreach (var p in typeof(TSelf).GetProperties())
                if (((IReadOnlyDictionary<string, string>)input).TryGetValue(p.Name, out var said)) try { p.SetValue(this, p.PropertyType.IsEnum ? Enum.Parse(p.PropertyType, said) : Convert.ChangeType(said, p.PropertyType, CultureInfo.InvariantCulture)); } catch (Exception e) when (e is FormatException or ArgumentException or OverflowException) { }
        }
    }
    sealed class JpegWanted : Wanted<JpegWanted>, IJpegFileTypeSaveOptions { public int Quality { get; set; } = 95; public JpegYCrCbSubsamplingOption YCrCbSubsampling { get; set; } }
    sealed class PngWanted : Wanted<PngWanted>, IPngFileTypeSaveOptions
    {
        public byte AlphaThreshold { get; set; } = 128; public int DitherLevel { get; set; } = 7; public bool Interlaced { get; set; } public PngPixelFormat PixelFormat { get; set; } public ColorQuantizationAlgorithm QuantizationAlgorithm { get; set; }
    }

    // A format of the host's own.
    class HostKind : Kept, IFileType, IFileTypeLoader, IFileTypeSaver
    {
        protected readonly PaintDotNet.FileType _it;
        public HostKind(PaintDotNet.FileType it)
        {
            _it = it;
            Info = new Info(it.GetType(), it.Name, FileTypeOptions.Create() with { LoadExtensions = it.Options.LoadExtensions, SaveExtensions = it.Options.SaveExtensions, SupportsSavingLayers = it.SupportsLayers }, () => this, true);
        }
        public IFileTypeInfo Info { get; }
        IFileTypeLoader IFileType.CreateLoader() => this;
        IFileTypeSaver IFileType.CreateSaver() => this;
        public IFileTypeDocument Load(Stream input) { using var read = _it.Load(input); return Bridge.From(read, true); }
        IFileTypeSaveOptions IFileTypeSaver.CreateDefaultSaveOptions() => Usual();
        protected virtual IFileTypeSaveOptions Usual() => new NoOptions();
        public IFileTypeSaveOptionsControl CreateSaveOptionsControl() => new FileTypeSaveOptionsControl();
        public IFileTypeSaveOptions CreateSaveOptionsForDocument(IReadOnlyFileTypeDocument document, IFileTypeSaveOptions proposedOptions, IReadOnlyFileTypePropertyBag metadataFromLoad) => proposedOptions.Clone();
        protected virtual PaintDotNet.IFileTypeSaveToken Token(IFileTypeSaveOptions of) => null;
        public void Save(Stream output, IReadOnlyFileTypeDocument document, IFileTypeSaveOptions options, ProgressEventHandler progressCallback = null)
        {
            using var all = ((Sheets)document).AsDocument();
            if (_it is PaintDotNet.IFileType with && Token(options) is { } token) with.Save(all, output, token, progressCallback); else _it.Save(all, output, null, null, progressCallback);
        }
    }
    sealed class JpegKind : HostKind, IJpegFileType, IJpegFileTypeLoader, IJpegFileTypeSaver
    {
        public JpegKind() : base(new JpegFormat()) { }
        IJpegFileTypeLoader IJpegFileType.CreateLoader() => this;
        IJpegFileTypeSaver IJpegFileType.CreateSaver() => this;
        public IJpegFileTypeSaveOptions CreateDefaultSaveOptions() => new JpegWanted();
        protected override IFileTypeSaveOptions Usual() => new JpegWanted();
        protected override PaintDotNet.IFileTypeSaveToken Token(IFileTypeSaveOptions of) { var made = ((JpegFormat)_it).CreateSaveToken(); if (of is IJpegFileTypeSaveOptions o) { made.Quality = o.Quality; made.YCrCbSubsampling = o.YCrCbSubsampling; } return made; }
        public void Save(Stream output, IReadOnlyFileTypeDocument document, IJpegFileTypeSaveOptions options, ProgressEventHandler progressCallback = null) => Save(output, document, (IFileTypeSaveOptions)options, progressCallback);
    }
    sealed class PngKind : HostKind, IPngFileType, IPngFileTypeLoader, IPngFileTypeSaver
    {
        public PngKind() : base(new PngFormat()) { }
        IPngFileTypeLoader IPngFileType.CreateLoader() => this;
        IPngFileTypeSaver IPngFileType.CreateSaver() => this;
        public IPngFileTypeSaveOptions CreateDefaultSaveOptions() => new PngWanted();
        protected override IFileTypeSaveOptions Usual() => new PngWanted();
        protected override PaintDotNet.IFileTypeSaveToken Token(IFileTypeSaveOptions of)
        {
            var made = ((PngFormat)_it).CreateSaveToken();
            if (of is IPngFileTypeSaveOptions o) { made.BitDepth = (PngBitDepth)(int)o.PixelFormat; made.DitherLevel = o.DitherLevel; made.AlphaThreshold = o.AlphaThreshold; made.Interlaced = o.Interlaced; made.QuantizationAlgorithm = (PngQuantizationAlgorithm)(int)o.QuantizationAlgorithm; }
            return made;
        }
        public void Save(Stream output, IReadOnlyFileTypeDocument document, IPngFileTypeSaveOptions options, ProgressEventHandler progressCallback = null) => Save(output, document, (IFileTypeSaveOptions)options, progressCallback);
    }
}

namespace PaintDotNet.AppModel
{
    sealed partial class Offered : FileTypes.IFileTypeHost, FileTypes.IFileTypeServiceProvider, FileTypes.IFileTypesService, FileTypes.Avif.IAvifFileTypeStrings
    {
        static readonly FileTypes.IFileTypeInfo[] _newer = new FileTypes.IFileType[]
        {
            new FileTypes.PngKind(), new FileTypes.JpegKind(), new FileTypes.HostKind(new WindowsFormat("BMP", System.Drawing.Imaging.ImageFormat.Bmp, ".bmp", ".dib", ".rle")), new FileTypes.HostKind(new WindowsFormat("GIF", System.Drawing.Imaging.ImageFormat.Gif, ".gif")),
            new FileTypes.HostKind(new WindowsFormat("TIFF", System.Drawing.Imaging.ImageFormat.Tiff, ".tif", ".tiff")),
        }.Select(t => t.Info).ToArray();
        IReadOnlyList<FileTypes.IFileTypeInfo> FileTypes.IFileTypesService1.Infos => _newer;
        FileTypes.IFileTypeServiceProvider FileTypes.IFileTypeHost1.Services => this;
        IDirect2DFactory FileTypes.IFileTypeServiceProvider1.Direct2DFactory => Direct2D1.Direct2DFactory.Create();
        IDirectWriteFactory FileTypes.IFileTypeServiceProvider1.DirectWriteFactory => DirectWrite.DirectWriteFactory.CreateRef();
        IImagingFactory FileTypes.IFileTypeServiceProvider1.ImagingFactory => Imaging.ImagingFactory.CreateRef();
        string FileTypes.Avif.IAvifFileTypeStrings.TryGetString(FileTypes.Avif.AvifFileTypeStringNames name) => null;
    }
}
namespace PaintDotNet.FileTypes.Avif
{
    // (its own English words are used)
    public enum AvifFileTypeStringNames : long { Reserved = 0 }
    public interface IAvifFileTypeStrings { string TryGetString(AvifFileTypeStringNames name); }
}
