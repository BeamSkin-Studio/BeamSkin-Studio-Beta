// Made by a small program, not written by hand. (Names, signatures and numbers as Paint.NET's public types have them.)
using System;

namespace PaintDotNet.Direct2D1
{
    public enum AffineTransform2DInterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum AffineTransform2DProperty { InterpolationMode = 0, BorderMode = 1, TransformMatrix = 2, Sharpness = 3 }
    public enum AlphaMode { Unknown = 0, Premultiplied = 1, Straight = 2, Ignore = 3 }
    public enum AntialiasMode { PerPrimitive = 0, Aliased = 1 }
    public enum ArcSize { Small = 0, Large = 1 }
    public enum ArithmeticCompositeProperty { Coefficients = 0, ClampOutput = 1 }
    public enum AtlasProperty { InputRect = 0, InputPaddingRect = 1 }
    [Flags]
    public enum BitmapImageOptions { Default = 0, DoNotCache = 1, UseStraightAlpha = 2, DisableColorSpaceConversion = 4 }
    [Flags]
    public enum BitmapOptions { None = 0, Target = 1, CannotDraw = 2, CpuRead = 4, GdiCompatible = 8 }
    public enum BitmapSourceAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum BitmapSourceInterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, Fant = 6, MipmapLinear = 7 }
    public enum BitmapSourceOrientation { Default = 1, FlipHorizontal = 2, RotateClockwise180 = 3, RotateClockwise180FlipHorizontal = 4, RotateClockwise270FlipHorizontal = 5, RotateClockwise90 = 6, RotateClockwise90FlipHorizontal = 7, RotateClockwise270 = 8 }
    public enum BitmapSourceProperty { BitmapSource = 0, Scale = 1, InterpolationMode = 2, EnableDpiCorrection = 3, AlphaMode = 4, Orientation = 5 }
    public enum BlendMode { Multiply = 0, Screen = 1, Darken = 2, Lighten = 3, Dissolve = 4, ColorBurn = 5, LinearBurn = 6, DarkerColor = 7, LighterColor = 8, ColorDodge = 9, LinearDodge = 10, Overlay = 11, SoftLight = 12, HardLight = 13, VividLight = 14, LinearLight = 15, PinLight = 16, HardMix = 17, Difference = 18, Exclusion = 19, Hue = 20, Saturation = 21, Color = 22, Luminosity = 23, Subtract = 24, Division = 25 }
    public enum BlendOperation { Add = 1, Subtract = 2, ReverseSubtract = 3, Min = 4, Max = 5 }
    public enum BlendOption { Zero = 1, One = 2, SourceColor = 3, InverseSourceColor = 4, SourceAlpha = 5, InverseSourceAlpha = 6, DestinationAlpha = 7, InverseDestinationAlpha = 8, DestinationColor = 9, InverseDestinationColor = 10, SourceAlphaSaturated = 11, BlendFactor = 14, InverseBlendFactor = 15 }
    public enum BlendProperty { Mode = 0 }
    public enum BorderEdgeMode { Clamp = 0, Wrap = 1, Mirror = 2 }
    public enum BorderMode { Soft = 0, Hard = 1 }
    public enum BorderProperty { EdgeModeX = 0, EdgeModeY = 1 }
    public enum BrightnessProperty { WhitePoint = 0, BlackPoint = 1 }
    public enum BufferPrecision { Unknown = 0, UInt8Normalized = 1, UInt8NormalizedSrgb = 2, UInt16Normalized = 3, Float16 = 4, Float32 = 5 }
    public enum CapStyle { Flat = 0, Square = 1, Round = 2, Triangle = 3 }
    public enum ChangeType { None = 0, Properties = 1, Context = 2, Graph = 3 }
    public enum ChannelDepth { Default = 0, One = 1, Four = 4 }
    public enum ChannelSelector { R = 0, G = 1, B = 2, A = 3 }
    public enum ChromaKeyProperty { Color = 0, Tolerance = 1, InvertAlpha = 2, Feather = 3 }
    public enum ColorBitmapGlyphSnapOption { Default = 0, Disable = 1 }
    public enum ColorInterpolationMode { Straight = 0, Premultiplied = 1 }
    public enum ColorManagementAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum ColorManagementProperty { SourceColorContext = 0, SourceRenderingIntent = 1, DestinationColorContext = 2, DestinationRenderingIntent = 3, AlphaMode = 4, Quality = 5 }
    public enum ColorManagementQuality { Proof = 0, Normal = 1, Best = 2 }
    public enum ColorManagementRenderingIntent { Perceptual = 0, RelativeColorimetric = 1, Saturation = 2, AbsoluteColorimetric = 3 }
    public enum ColorMatrixAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum ColorMatrixProperty { ColorMatrix = 0, AlphaMode = 1, ClampOutput = 2 }
    [Flags]
    public enum CompatibleDeviceContextOptions { None = 0, GdiCompatible = 1 }
    public enum CompositeMode { SourceOver = 0, DestinationOver = 1, SourceIn = 2, DestinationIn = 3, SourceOut = 4, DestinationOut = 5, SourceAtop = 6, DestinationAtop = 7, Xor = 8, Plus = 9, SourceCopy = 10, BoundedSourceCopy = 11, MaskInvert = 12 }
    public enum CompositeProperty { Mode = 0 }
    public enum ContrastProperty { Contrast = 0, ClampInput = 1 }
    public enum ConvolveMatrixProperty { KernelUnitLength = 0, ScaleMode = 1, KernelSizeX = 2, KernelSizeY = 3, KernelMatrix = 4, Divisor = 5, Bias = 6, KernelOffset = 7, PreserveAlpha = 8, BorderMode = 9, ClampOutput = 10 }
    public enum ConvolveMatrixScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum CropProperty { Rect = 0, BorderMode = 1 }
    public enum CrossFadeProperty { Weight = 0 }
    public enum DashStyle { Solid = 0, Dash = 1, Dot = 2, DashDot = 3, DashDotDot = 4, Custom = 5 }
    public enum DeviceColorContextType { Icc = 0, Simple = 1, Dxgi = 2 }
    public enum DeviceColorSpace { Custom = 0, Srgb = 1, ScRgb = 2 }
    [Flags]
    public enum DeviceContextOptions { None = 0, EnableMultithreadedOptimizations = 1 }
    public enum DeviceContextType { Default = 0, Software = 1, Hardware = 2 }
    [Flags]
    public enum DeviceContextUsage { None = 0, ForceBitmapRemoting = 1, GdiCompatible = 2 }
    public enum DeviceEffectProperty { ClassID = -2147483648, DisplayName = -2147483647, Author = -2147483646, Category = -2147483645, Description = -2147483644, Inputs = -2147483643, Cached = -2147483642, Precision = -2147483641, MinInputs = -2147483640, MaxInputs = -2147483639, Invalid = -1 }
    public enum DeviceEffectPropertyType { Unknown = 0, String = 1, Boolean = 2, UInt32 = 3, Int32 = 4, Float = 5, Vector2Float = 6, Vector3Float = 7, Vector4Float = 8, Blob = 9, IObjectRef = 10, Enum = 11, Array = 12, ClassID = 13, Matrix3x2Float = 14, Matrix4x3Float = 15, Matrix4x4Float = 16, Matrix5x4Float = 17, ColorContext = 18 }
    public enum DeviceEffectSubProperty { DisplayName = -2147483648, IsReadOnly = -2147483647, Min = -2147483646, Max = -2147483645, Default = -2147483644, Fields = -2147483643, Index = -2147483642 }
    public enum DeviceFeature { Doubles = 0, D3D10XHardwareOptions = 1 }
    public enum DeviceFeatureLevel { Default = 0, Level9 = 37120, Level10 = 40960 }
    public enum Direct2D1Error { WrongState = -2003238911, NotInitialized = -2003238910, UnsupportedOperation = -2003238909, ScannerFailed = -2003238908, ScreenAccessDenied = -2003238907, DisplayStateInvalid = -2003238906, ZeroVector = -2003238905, InternalError = -2003238904, DisplayFormatNotSupported = -2003238903, InvalidCall = -2003238902, NoHardwareDevice = -2003238901, RecreateDeviceContext = -2003238900, TooManyShaderElements = -2003238899, ShaderCompileFailed = -2003238898, MaxTextureSizeExceeded = -2003238897, UnsupportedVersion = -2003238896, BadNumber = -2003238895, WrongFactory = -2003238894, LayerAlreadyInUse = -2003238893, PopCallDidNotMatchPush = -2003238892, WrongResourceDomain = -2003238891, PushPopUnbalanced = -2003238890, DeviceContextHasLayerOrClipRect = -2003238889, IncompatibleBrushTypes = -2003238888, Win32Error = -2003238887, TargetNotGdiCompatible = -2003238886, TextEffectIsWrongType = -2003238885, TextRendererNotReleased = -2003238884, ExceedsMaxBitmapSize = -2003238883, InvalidGraphConfiguration = -2003238882, InvalidInternalGraphConfiguration = -2003238881, CyclicGraph = -2003238880, BitmapCannotDraw = -2003238879, OutstandingBitmapReferences = -2003238878, OriginalTargetNotBound = -2003238877, InvalidTarget = -2003238876, BitmapBoundAsTarget = -2003238875, InsufficientDeviceCapabilities = -2003238874, IntermediateTooLarge = -2003238873, EffectIsNotRegistered = -2003238872, InvalidProperty = -2003238871, NoSubProperties = -2003238870, PrintJobClosed = -2003238869, PrintFormatNotSupported = -2003238868, TooManyTransformInputs = -2003238867, InvalidGlyphImage = -2003238866 }
    public enum DirectionalBlurOptimization { Speed = 0, Balanced = 1, Quality = 2 }
    public enum DirectionalBlurProperty { StandardDeviation = 0, Angle = 1, Optimization = 2, BorderMode = 3 }
    public enum DiscreteTransferProperty { RedTable = 0, RedDisable = 1, GreenTable = 2, GreenDisable = 3, BlueTable = 4, BlueDisable = 5, AlphaTable = 6, AlphaDisable = 7, ClampOutput = 8 }
    public enum DisplacementMapProperty { Scale = 0, XChannelSelect = 1, YChannelSelect = 2 }
    public enum DistantDiffuseProperty { Azimuth = 0, Elevation = 1, DiffuseConstant = 2, SurfaceScale = 3, Color = 4, KernelUnitLength = 5, ScaleMode = 6 }
    public enum DistantDiffuseScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum DistantSpecularProperty { Azimuth = 0, Elevation = 1, SpecularExponent = 2, SpecularConstant = 3, SurfaceScale = 4, Color = 5, KernelUnitLength = 6, ScaleMode = 7 }
    public enum DistantSpecularScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum DpiCompensationInterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum DpiCompensationProperty { InterpolationMode = 0, BorderMode = 1, InputDpi = 2 }
    [Flags]
    public enum DrawTextOptions { None = 0, NoSnap = 1, Clip = 2, EnableColorFont = 4, DiableColorBitmapSnapping = 8 }
    public enum EdgeDetectionMode { Sobel = 0, Prewitt = 1 }
    public enum EdgeDetectionProperty { Strength = 0, BlurRadius = 1, Mode = 2, OverlayEdges = 3, AlphaMode = 4 }
    public enum EffectRegistrationType { Effect = 0, Analysis = 1 }
    public enum EmbossProperty { Height = 0, Direction = 1 }
    public enum ExposureProperty { ExposureValue = 0 }
    public enum ExtendMode { Clamp = 0, Wrap = 1, Mirror = 2 }
    public enum FactoryType { SingleThreaded = 0, Multithreaded = 1 }
    public enum FigureBegin { Filled = 0, Hollow = 1 }
    public enum FigureEnd { Open = 0, Closed = 1 }
    public enum FillMode { Alternate = 0, Winding = 1 }
    public enum FloodProperty { Color = 0 }
    public enum GammaTransferProperty { RedAmplitude = 0, RedExponent = 1, RedOffset = 2, RedDisable = 3, GreenAmplitude = 4, GreenExponent = 5, GreenOffset = 6, GreenDisable = 7, BlueAmplitude = 8, BlueExponent = 9, BlueOffset = 10, BlueDisable = 11, AlphaAmplitude = 12, AlphaExponent = 13, AlphaOffset = 14, AlphaDisable = 15, ClampOutput = 16 }
    public enum GaussianBlurOptimization { Speed = 0, Balanced = 1, Quality = 2 }
    public enum GaussianBlurProperty { StandardDeviation = 0, Optimization = 1, BorderMode = 2 }
    public enum GeometryRelation { Unknown = 0, Disjoint = 1, IsContained = 2, Contains = 3, Overlap = 4 }
    public enum GeometrySimplificationOption { CubicsAndLines = 0, Lines = 1 }
    public enum GradientStopGamma { Srgb = 0, Linear = 1 }
    public enum HdrToneMapDisplayMode { Sdr = 0, Hdr = 1 }
    public enum HdrToneMapProperty { InputMaxLuminance = 0, OutputMaxLuminance = 1, DisplayMode = 2 }
    public enum HighlightsAndShadowsInputGamma { Linear = 0, Srgb = 1 }
    public enum HighlightsAndShadowsProperty { Highlights = 0, Shadows = 1, Clarity = 2, InputGamma = 3, MaskBlurRadius = 4 }
    public enum HistogramProperty { Bins = 0, ChannelSelect = 1, HistogramOutput = 2 }
    public enum HueRotationProperty { Angle = 0 }
    public enum HueToRgbInputColorSpace { HueSaturationValue = 0, HueSaturationLightness = 1 }
    public enum HueToRgbProperty { InputColorSpace = 0 }
    public enum InterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum InterpolationModeDefinition { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5, Fant = 6, MipmapLinear = 7 }
    [Flags]
    public enum LayerOptions { None = 0, InitializeFromBackground = 1, IgnoreAlpha = 2 }
    public enum LinearTransferProperty { RedYIntercept = 0, RedSlope = 1, RedDisable = 2, GreenYIntercept = 3, GreenSlope = 4, GreenDisable = 5, BlueYIntercept = 6, BlueSlope = 7, BlueDisable = 8, AlphaYIntercept = 9, AlphaSlope = 10, AlphaDisable = 11, ClampOutput = 12 }
    public enum LineJoin { Miter = 0, Bevel = 1, Round = 2, MiterOrBevel = 3 }
    public enum LookupTable3DProperty { Table = 0, AlphaMode = 1 }
    [Flags]
    public enum MapOptions { None = 0, Read = 1, Write = 2, Discard = 4 }
    public enum MorphologyMode { Erode = 0, Dilate = 1 }
    public enum MorphologyProperty { Mode = 0, Width = 1, Height = 2 }
    public enum OpacityMetadataProperty { InputOpaqueRect = 0 }
    public enum OpacityProperty { Opacity = 0 }
    public enum PatchEdgeMode { Aliased = 0, Antialiased = 1, AliasedInflated = 2 }
    [Flags]
    public enum PathSegmentOptions { None = 0, ForceUnstroked = 1, ForceRoundLineJoin = 2 }
    public enum PerspectiveTransform3DInterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4 }
    public enum PerspectiveTransform3DProperty { InterpolationMode = 0, BorderMode = 1, Depth = 2, PerspectiveOrigin = 3, LocalOffset = 4, GlobalOffset = 5, RotationOrigin = 6, Rotation = 7 }
    [Flags]
    public enum PixelOptions { None = 0, TrivialSampling = 1 }
    public enum PointDiffuseProperty { LightPosition = 0, DiffuseConstant = 1, SurfaceScale = 2, Color = 3, KernelUnitLength = 4, ScaleMode = 5 }
    public enum PointDiffuseScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum PointSpecularProperty { LightPosition = 0, SpecularExponent = 1, SpecularConstant = 2, SurfaceScale = 3, Color = 4, KernelUnitLength = 5, ScaleMode = 6 }
    public enum PointSpecularScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum PosterizeProperty { RedValueCount = 0, GreenValueCount = 1, BlueValueCount = 2 }
    [Flags]
    public enum PresentOptions { None = 0, RetainContents = 1, Immediately = 2 }
    public enum PrimitiveBlend { SourceOver = 0, Copy = 1, Min = 2, Add = 3, Max = 4 }
    public enum RenderingPriority { Normal = 0, Low = 1 }
    public enum RgbToHueOutputColorSpace { HueSaturationValue = 0, HueSaturationLightness = 1 }
    public enum RgbToHueProperty { OutputColorSpace = 0 }
    public enum SampleMapEdgeMode { Clamp = 0, Wrap = 1, Mirror = 2, Transparent = 3 }
    public enum SampleMapSamplingMode { Point = 0, Linear = 21 }
    public enum SaturationProperty { Saturation = 0 }
    public enum ScaleInterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum ScaleProperty { Scale = 0, CenterPoint = 1, InterpolationMode = 2, BorderMode = 3, Sharpness = 4 }
    public enum SepiaProperty { Intensity = 0, AlphaMode = 1 }
    public enum ShadowOptimization { Speed = 0, Balanced = 1, Quality = 2 }
    public enum ShadowProperty { BlurStandardDeviation = 0, Color = 1, Optimization = 2 }
    public enum SharpenProperty { Sharpness = 0, Threshold = 1 }
    public enum SimpleColorProfileGamma { G22 = 0, G10 = 1, G2084 = 2 }
    public enum SpotDiffuseProperty { LightPosition = 0, PointsAt = 1, Focus = 2, LimitingConeAngle = 3, DiffuseConstant = 4, SurfaceScale = 5, Color = 6, KernelUnitLength = 7, ScaleMode = 8 }
    public enum SpotDiffuseScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum SpotSpecularProperty { LightPosition = 0, PointsAt = 1, Focus = 2, LimitingConeAngle = 3, SpecularExponent = 4, SpecularConstant = 5, SurfaceScale = 6, Color = 7, KernelUnitLength = 8, ScaleMode = 9 }
    public enum SpotSpecularScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    [Flags]
    public enum SpriteOptions { None = 0, ClampToSourceRectangle = 1 }
    public enum StraightenProperty { Angle = 0, MaintainSize = 1, ScaleMode = 2 }
    public enum StraightenScaleMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4 }
    public enum StrokeTransformType { Normal = 0, Fixed = 1, Hairline = 2 }
    public enum SweepDirection { Counterclockwise = 0, Clockwise = 1 }
    public enum TableTransferProperty { RedTable = 0, RedDisable = 1, GreenTable = 2, GreenDisable = 3, BlueTable = 4, BlueDisable = 5, AlphaTable = 6, AlphaDisable = 7, ClampOutput = 8 }
    public enum TemperatureAndTintProperty { Temperature = 0, Tint = 1 }
    public enum TextAntialiasMode { Default = 0, ClearType = 1, Grayscale = 2, Aliased = 3 }
    public enum TextureFilter { MinMagMipPoint = 0, MinMagPointMipLinear = 1, MinPointMagLinearMipPoint = 4, MinPointMagMipLinear = 5, MinLinearMagMipPoint = 16, MinLinearMagPointMipLinear = 17, MinMagLinearMipPoint = 20, MinMagMipLinear = 21, Anisotropic = 85 }
    public enum TileProperty { Rect = 0 }
    public enum TintProperty { Color = 0, ClampOutput = 1 }
    public enum Transform3DInterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4 }
    public enum Transform3DProperty { InterpolationMode = 0, BorderMode = 1, TransformMatrix = 2 }
    public enum TurbulenceNoise { FractalSum = 0, Turbulence = 1 }
    public enum TurbulenceProperty { Offset = 0, Size = 1, BaseFrequency = 2, Octaves = 3, Seed = 4, Noise = 5, Stitchable = 6 }
    public enum UnitMode { Dips = 0, Pixels = 1 }
    public enum VignetteProperty { Color = 0, TransitionSize = 1, Strength = 2 }
    public enum WhiteLevelAdjustmentProperty { InputWhiteLevel = 0, OutputWhiteLevel = 1 }
    public enum WindowState { None = 0, Occluded = 1 }
    public enum YCbCrProperty { ChromaSubsampling = 0, TransformMatrix = 1, InterpolationMode = 2 }
    public partial struct ArcSegment : IEquatable<ArcSegment>
    {
        public global::PaintDotNet.Rendering.Point2Float Point { readonly get; set; }
        public global::PaintDotNet.Rendering.SizeFloat Size { readonly get; set; }
        public float RotationAngle { readonly get; set; }
        public global::PaintDotNet.Direct2D1.SweepDirection SweepDirection { readonly get; set; }
        public global::PaintDotNet.Direct2D1.ArcSize ArcSize { readonly get; set; }
        public ArcSegment(global::PaintDotNet.Rendering.Point2Float point, global::PaintDotNet.Rendering.SizeFloat size, float rotationAngle, global::PaintDotNet.Direct2D1.SweepDirection sweepDirection, global::PaintDotNet.Direct2D1.ArcSize arcSize) { this = default; Point = point; Size = size; RotationAngle = rotationAngle; SweepDirection = sweepDirection; ArcSize = arcSize; }
        public readonly bool Equals(ArcSegment o) => Equals(Point, o.Point) && Equals(Size, o.Size) && Equals(RotationAngle, o.RotationAngle) && Equals(SweepDirection, o.SweepDirection) && Equals(ArcSize, o.ArcSize);
        public override readonly bool Equals(object o) => o is ArcSegment it && Equals(it);
        public static bool operator ==(ArcSegment a, ArcSegment b) => a.Equals(b);
        public static bool operator !=(ArcSegment a, ArcSegment b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Point); h.Add(Size); h.Add(RotationAngle); h.Add(SweepDirection); h.Add(ArcSize); return h.ToHashCode(); }
    }
    public partial struct BezierSegment : IEquatable<BezierSegment>
    {
        public global::PaintDotNet.Rendering.Point2Float Point1 { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float Point2 { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float Point3 { readonly get; set; }
        public BezierSegment(global::PaintDotNet.Rendering.Point2Float point1, global::PaintDotNet.Rendering.Point2Float point2, global::PaintDotNet.Rendering.Point2Float point3) { this = default; Point1 = point1; Point2 = point2; Point3 = point3; }
        public readonly bool Equals(BezierSegment o) => Equals(Point1, o.Point1) && Equals(Point2, o.Point2) && Equals(Point3, o.Point3);
        public override readonly bool Equals(object o) => o is BezierSegment it && Equals(it);
        public static bool operator ==(BezierSegment a, BezierSegment b) => a.Equals(b);
        public static bool operator !=(BezierSegment a, BezierSegment b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Point1); h.Add(Point2); h.Add(Point3); return h.ToHashCode(); }
    }
    public partial struct BitmapBrushProperties : IEquatable<BitmapBrushProperties>
    {
        public global::PaintDotNet.Direct2D1.ExtendMode ExtendModeX { readonly get; set; }
        public global::PaintDotNet.Direct2D1.ExtendMode ExtendModeY { readonly get; set; }
        public global::PaintDotNet.Direct2D1.InterpolationMode InterpolationMode { readonly get; set; }
        public BitmapBrushProperties(global::PaintDotNet.Direct2D1.ExtendMode extendModeX, global::PaintDotNet.Direct2D1.ExtendMode extendModeY, global::PaintDotNet.Direct2D1.InterpolationMode interpolationMode) { this = default; ExtendModeX = extendModeX; ExtendModeY = extendModeY; InterpolationMode = interpolationMode; }
        public readonly bool Equals(BitmapBrushProperties o) => Equals(ExtendModeX, o.ExtendModeX) && Equals(ExtendModeY, o.ExtendModeY) && Equals(InterpolationMode, o.InterpolationMode);
        public override readonly bool Equals(object o) => o is BitmapBrushProperties it && Equals(it);
        public static bool operator ==(BitmapBrushProperties a, BitmapBrushProperties b) => a.Equals(b);
        public static bool operator !=(BitmapBrushProperties a, BitmapBrushProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(ExtendModeX); h.Add(ExtendModeY); h.Add(InterpolationMode); return h.ToHashCode(); }
    }
    public partial struct BitmapProperties : IEquatable<BitmapProperties>
    {
        public global::PaintDotNet.Direct2D1.DevicePixelFormat PixelFormat { readonly get; set; }
        public global::PaintDotNet.Rendering.Vector2Float Dpi { readonly get; set; }
        public global::PaintDotNet.Direct2D1.BitmapOptions Options { readonly get; set; }
        public global::PaintDotNet.Direct2D1.IDeviceColorContext ColorContext { readonly get; set; }
        public BitmapProperties(global::PaintDotNet.Direct2D1.DevicePixelFormat pixelFormat, global::PaintDotNet.Rendering.Vector2Float dpi, global::PaintDotNet.Direct2D1.BitmapOptions options = global::PaintDotNet.Direct2D1.BitmapOptions.None, global::PaintDotNet.Direct2D1.IDeviceColorContext colorContext = null) { this = default; PixelFormat = pixelFormat; Dpi = dpi; Options = options; ColorContext = colorContext; }
        // (by hand: BitmapProperties(global::PaintDotNet.Direct2D1.DevicePixelFormat pixelFormat, float dpiX = 96f, float dpiY = 96f, global::PaintDotNet.Direct2D1.BitmapOptions options = global::PaintDotNet.Direct2D1.BitmapOptions.None, global::PaintDotNet.Direct2D1.IDeviceColorContext colorContext = null))
        // (by hand: BitmapProperties(global::PaintDotNet.Dxgi.DxgiFormat dxgiFormat, global::PaintDotNet.Direct2D1.AlphaMode alphaMode, global::PaintDotNet.Rendering.Vector2Float dpi, global::PaintDotNet.Direct2D1.BitmapOptions options = global::PaintDotNet.Direct2D1.BitmapOptions.None, global::PaintDotNet.Direct2D1.IDeviceColorContext colorContext = null))
        // (by hand: BitmapProperties(global::PaintDotNet.Dxgi.DxgiFormat dxgiFormat, global::PaintDotNet.Direct2D1.AlphaMode alphaMode, float dpiX = 96f, float dpiY = 96f, global::PaintDotNet.Direct2D1.BitmapOptions options = global::PaintDotNet.Direct2D1.BitmapOptions.None, global::PaintDotNet.Direct2D1.IDeviceColorContext colorContext = null))
        public readonly bool Equals(BitmapProperties o) => Equals(PixelFormat, o.PixelFormat) && Equals(Dpi, o.Dpi) && Equals(Options, o.Options) && Equals(ColorContext, o.ColorContext);
        public override readonly bool Equals(object o) => o is BitmapProperties it && Equals(it);
        public static bool operator ==(BitmapProperties a, BitmapProperties b) => a.Equals(b);
        public static bool operator !=(BitmapProperties a, BitmapProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(PixelFormat); h.Add(Dpi); h.Add(Options); h.Add(ColorContext); return h.ToHashCode(); }
    }
    public partial struct BlendDescription : IEquatable<BlendDescription>
    {
        public global::PaintDotNet.Direct2D1.BlendOption SourceBlend { readonly get; set; }
        public global::PaintDotNet.Direct2D1.BlendOption DestinationBlend { readonly get; set; }
        public global::PaintDotNet.Direct2D1.BlendOperation BlendOperation { readonly get; set; }
        public global::PaintDotNet.Direct2D1.BlendOption SourceBlendAlpha { readonly get; set; }
        public global::PaintDotNet.Direct2D1.BlendOption DestinationBlendAlpha { readonly get; set; }
        public global::PaintDotNet.Direct2D1.BlendOperation BlendOperationAlpha { readonly get; set; }
        public global::PaintDotNet.Direct2D1.BlendFactor BlendFactor { readonly get; set; }
        public BlendDescription(global::PaintDotNet.Direct2D1.BlendOption sourceBlend, global::PaintDotNet.Direct2D1.BlendOption destinationBlend, global::PaintDotNet.Direct2D1.BlendOperation blendOperation, global::PaintDotNet.Direct2D1.BlendOption sourceBlendAlpha, global::PaintDotNet.Direct2D1.BlendOption destinationBlendAlpha, global::PaintDotNet.Direct2D1.BlendOperation blendOperationAlpha, global::PaintDotNet.Direct2D1.BlendFactor blendFactor = default) { this = default; SourceBlend = sourceBlend; DestinationBlend = destinationBlend; BlendOperation = blendOperation; SourceBlendAlpha = sourceBlendAlpha; DestinationBlendAlpha = destinationBlendAlpha; BlendOperationAlpha = blendOperationAlpha; BlendFactor = blendFactor; }
        public readonly bool Equals(BlendDescription o) => Equals(SourceBlend, o.SourceBlend) && Equals(DestinationBlend, o.DestinationBlend) && Equals(BlendOperation, o.BlendOperation) && Equals(SourceBlendAlpha, o.SourceBlendAlpha) && Equals(DestinationBlendAlpha, o.DestinationBlendAlpha) && Equals(BlendOperationAlpha, o.BlendOperationAlpha) && Equals(BlendFactor, o.BlendFactor);
        public override readonly bool Equals(object o) => o is BlendDescription it && Equals(it);
        public static bool operator ==(BlendDescription a, BlendDescription b) => a.Equals(b);
        public static bool operator !=(BlendDescription a, BlendDescription b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(SourceBlend); h.Add(DestinationBlend); h.Add(BlendOperation); h.Add(SourceBlendAlpha); h.Add(DestinationBlendAlpha); h.Add(BlendOperationAlpha); h.Add(BlendFactor); return h.ToHashCode(); }
    }
    public partial struct BlendFactor : IEquatable<BlendFactor>
    {
        float _a, _b, _c, _d; public float this[int index] { readonly get => index == 0 ? _a : index == 1 ? _b : index == 2 ? _c : _d; set { if (index == 0) _a = value; else if (index == 1) _b = value; else if (index == 2) _c = value; else _d = value; } } public BlendFactor(float value0, float value1, float value2, float value3) { _a = value0; _b = value1; _c = value2; _d = value3; }
        public readonly int Count => 4;
        // (by hand: BlendFactor(float value0, float value1, float value2, float value3))
        public readonly bool Equals(BlendFactor o) => _a == o._a && _b == o._b && _c == o._c && _d == o._d;
        public override readonly bool Equals(object o) => o is BlendFactor it && Equals(it);
        public static bool operator ==(BlendFactor a, BlendFactor b) => a.Equals(b);
        public static bool operator !=(BlendFactor a, BlendFactor b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Count); return h.ToHashCode(); }
    }
    public partial struct BrushProperties : IEquatable<BrushProperties>
    {
        public float Opacity { readonly get; set; }
        public global::PaintDotNet.Rendering.Matrix3x2Float Transform { readonly get; set; }
        public BrushProperties(float opacity) { this = default; Opacity = opacity; }
        public BrushProperties(float opacity, in global::PaintDotNet.Rendering.Matrix3x2Float transform) { this = default; Opacity = opacity; Transform = transform; }
        public readonly bool Equals(BrushProperties o) => Equals(Opacity, o.Opacity) && Equals(Transform, o.Transform);
        public override readonly bool Equals(object o) => o is BrushProperties it && Equals(it);
        public static bool operator ==(BrushProperties a, BrushProperties b) => a.Equals(b);
        public static bool operator !=(BrushProperties a, BrushProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Opacity); h.Add(Transform); return h.ToHashCode(); }
    }
    public partial struct DeviceContextProperties : IEquatable<DeviceContextProperties>
    {
        public global::PaintDotNet.Direct2D1.DeviceContextType Type { readonly get; set; }
        public global::PaintDotNet.Direct2D1.DevicePixelFormat PixelFormat { readonly get; set; }
        public global::PaintDotNet.Rendering.Vector2Float Dpi { readonly get; set; }
        public global::PaintDotNet.Direct2D1.DeviceContextUsage Usage { readonly get; set; }
        public global::PaintDotNet.Direct2D1.DeviceFeatureLevel MinLevel { readonly get; set; }
        public DeviceContextProperties(global::PaintDotNet.Direct2D1.DeviceContextType type, global::PaintDotNet.Direct2D1.DevicePixelFormat pixelFormat, global::PaintDotNet.Rendering.Vector2Float dpi, global::PaintDotNet.Direct2D1.DeviceContextUsage usage = global::PaintDotNet.Direct2D1.DeviceContextUsage.None, global::PaintDotNet.Direct2D1.DeviceFeatureLevel minLevel = global::PaintDotNet.Direct2D1.DeviceFeatureLevel.Default) { this = default; Type = type; PixelFormat = pixelFormat; Dpi = dpi; Usage = usage; MinLevel = minLevel; }
        // (by hand: DeviceContextProperties(global::PaintDotNet.Direct2D1.DeviceContextType type, global::PaintDotNet.Direct2D1.DevicePixelFormat pixelFormat, float dpiX = 96f, float dpiY = 96f, global::PaintDotNet.Direct2D1.DeviceContextUsage usage = global::PaintDotNet.Direct2D1.DeviceContextUsage.None, global::PaintDotNet.Direct2D1.DeviceFeatureLevel minLevel = global::PaintDotNet.Direct2D1.DeviceFeatureLevel.Default))
        public readonly bool Equals(DeviceContextProperties o) => Equals(Type, o.Type) && Equals(PixelFormat, o.PixelFormat) && Equals(Dpi, o.Dpi) && Equals(Usage, o.Usage) && Equals(MinLevel, o.MinLevel);
        public override readonly bool Equals(object o) => o is DeviceContextProperties it && Equals(it);
        public static bool operator ==(DeviceContextProperties a, DeviceContextProperties b) => a.Equals(b);
        public static bool operator !=(DeviceContextProperties a, DeviceContextProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Type); h.Add(PixelFormat); h.Add(Dpi); h.Add(Usage); h.Add(MinLevel); return h.ToHashCode(); }
    }
    public partial struct DeviceEffectID : IEquatable<DeviceEffectID>
    {
        public global::System.Guid Guid { readonly get; private set; }
        // (by hand: DeviceEffectID(in global::System.Guid classID))
        public readonly bool Equals(DeviceEffectID o) => Equals(Guid, o.Guid);
        public override readonly bool Equals(object o) => o is DeviceEffectID it && Equals(it);
        public static bool operator ==(DeviceEffectID a, DeviceEffectID b) => a.Equals(b);
        public static bool operator !=(DeviceEffectID a, DeviceEffectID b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Guid); return h.ToHashCode(); }
    }
    public partial struct DevicePixelFormat : IEquatable<DevicePixelFormat>
    {
        public global::PaintDotNet.Dxgi.DxgiFormat DxgiFormat { readonly get; set; }
        public global::PaintDotNet.Direct2D1.AlphaMode AlphaMode { readonly get; set; }
        public DevicePixelFormat(global::PaintDotNet.Dxgi.DxgiFormat dxgiFormat, global::PaintDotNet.Direct2D1.AlphaMode alphaMode) { this = default; DxgiFormat = dxgiFormat; AlphaMode = alphaMode; }
        public readonly bool Equals(DevicePixelFormat o) => Equals(DxgiFormat, o.DxgiFormat) && Equals(AlphaMode, o.AlphaMode);
        public override readonly bool Equals(object o) => o is DevicePixelFormat it && Equals(it);
        public static bool operator ==(DevicePixelFormat a, DevicePixelFormat b) => a.Equals(b);
        public static bool operator !=(DevicePixelFormat a, DevicePixelFormat b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(DxgiFormat); h.Add(AlphaMode); return h.ToHashCode(); }
    }
    public partial struct DrawingStateDescription : IEquatable<DrawingStateDescription>
    {
        public global::PaintDotNet.Direct2D1.AntialiasMode AntialiasMode { readonly get; set; }
        public global::PaintDotNet.Direct2D1.TextAntialiasMode TextAntialiasMode { readonly get; set; }
        public ulong Tag1 { readonly get; set; }
        public ulong Tag2 { readonly get; set; }
        public global::PaintDotNet.Rendering.Matrix3x2Float Transform { readonly get; set; }
        public global::PaintDotNet.Direct2D1.PrimitiveBlend PrimitiveBlend { readonly get; set; }
        public global::PaintDotNet.Direct2D1.UnitMode UnitMode { readonly get; set; }
        public DrawingStateDescription(global::PaintDotNet.Direct2D1.AntialiasMode antialiasMode, global::PaintDotNet.Direct2D1.TextAntialiasMode textAntialiasMode, ulong tag1, ulong tag2, in global::PaintDotNet.Rendering.Matrix3x2Float transform, global::PaintDotNet.Direct2D1.PrimitiveBlend primitiveBlend, global::PaintDotNet.Direct2D1.UnitMode unitMode) { this = default; AntialiasMode = antialiasMode; TextAntialiasMode = textAntialiasMode; Tag1 = tag1; Tag2 = tag2; Transform = transform; PrimitiveBlend = primitiveBlend; UnitMode = unitMode; }
        public readonly bool Equals(DrawingStateDescription o) => Equals(AntialiasMode, o.AntialiasMode) && Equals(TextAntialiasMode, o.TextAntialiasMode) && Equals(Tag1, o.Tag1) && Equals(Tag2, o.Tag2) && Equals(Transform, o.Transform) && Equals(PrimitiveBlend, o.PrimitiveBlend) && Equals(UnitMode, o.UnitMode);
        public override readonly bool Equals(object o) => o is DrawingStateDescription it && Equals(it);
        public static bool operator ==(DrawingStateDescription a, DrawingStateDescription b) => a.Equals(b);
        public static bool operator !=(DrawingStateDescription a, DrawingStateDescription b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(AntialiasMode); h.Add(TextAntialiasMode); h.Add(Tag1); h.Add(Tag2); h.Add(Transform); h.Add(PrimitiveBlend); h.Add(UnitMode); return h.ToHashCode(); }
    }
    public partial struct EffectInputDescription : IEquatable<EffectInputDescription>
    {
        public global::PaintDotNet.Direct2D1.IDeviceEffect Effect { readonly get; set; }
        public int InputIndex { readonly get; set; }
        public global::PaintDotNet.Rendering.RectFloat InputRectangle { readonly get; set; }
        public EffectInputDescription(global::PaintDotNet.Direct2D1.IDeviceEffect effect, int inputIndex, global::PaintDotNet.Rendering.RectFloat inputRectangle) { this = default; Effect = effect; InputIndex = inputIndex; InputRectangle = inputRectangle; }
        public readonly bool Equals(EffectInputDescription o) => Equals(Effect, o.Effect) && Equals(InputIndex, o.InputIndex) && Equals(InputRectangle, o.InputRectangle);
        public override readonly bool Equals(object o) => o is EffectInputDescription it && Equals(it);
        public static bool operator ==(EffectInputDescription a, EffectInputDescription b) => a.Equals(b);
        public static bool operator !=(EffectInputDescription a, EffectInputDescription b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Effect); h.Add(InputIndex); h.Add(InputRectangle); return h.ToHashCode(); }
    }
    public partial struct Ellipse : IEquatable<Ellipse>
    {
        public global::PaintDotNet.Rendering.Point2Float Center { readonly get; set; }
        public float RadiusX { readonly get; set; }
        public float RadiusY { readonly get; set; }
        public global::PaintDotNet.Rendering.RectFloat Bounds { readonly get; private set; }
        // (by hand: Ellipse(float x, float y, float radius))
        // (by hand: Ellipse(float x, float y, float radiusX, float radiusY))
        // (by hand: Ellipse(global::PaintDotNet.Rendering.Point2Float center, float radius))
        public Ellipse(global::PaintDotNet.Rendering.Point2Float center, float radiusX, float radiusY) { this = default; Center = center; RadiusX = radiusX; RadiusY = radiusY; }
        public Ellipse(global::PaintDotNet.Rendering.RectFloat bounds) { this = default; Bounds = bounds; }
        public readonly bool Equals(Ellipse o) => Equals(Center, o.Center) && Equals(RadiusX, o.RadiusX) && Equals(RadiusY, o.RadiusY) && Equals(Bounds, o.Bounds);
        public override readonly bool Equals(object o) => o is Ellipse it && Equals(it);
        public static bool operator ==(Ellipse a, Ellipse b) => a.Equals(b);
        public static bool operator !=(Ellipse a, Ellipse b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Center); h.Add(RadiusX); h.Add(RadiusY); h.Add(Bounds); return h.ToHashCode(); }
    }
    public partial struct GradientStop : IEquatable<GradientStop>
    {
        public float Position { readonly get; set; }
        public global::PaintDotNet.Imaging.ColorRgba128Float Color { readonly get; set; }
        public GradientStop(float position, global::PaintDotNet.Imaging.ColorRgba128Float color) { this = default; Position = position; Color = color; }
        public readonly bool Equals(GradientStop o) => Equals(Position, o.Position) && Equals(Color, o.Color);
        public override readonly bool Equals(object o) => o is GradientStop it && Equals(it);
        public static bool operator ==(GradientStop a, GradientStop b) => a.Equals(b);
        public static bool operator !=(GradientStop a, GradientStop b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Position); h.Add(Color); return h.ToHashCode(); }
    }
    public partial struct ImageBrushProperties : IEquatable<ImageBrushProperties>
    {
        public global::PaintDotNet.Rendering.RectFloat SourceRectangle { readonly get; set; }
        public global::PaintDotNet.Direct2D1.ExtendMode ExtendModeX { readonly get; set; }
        public global::PaintDotNet.Direct2D1.ExtendMode ExtendModeY { readonly get; set; }
        public global::PaintDotNet.Direct2D1.InterpolationMode InterpolationMode { readonly get; set; }
        public ImageBrushProperties(global::PaintDotNet.Rendering.RectFloat sourceRectangle, global::PaintDotNet.Direct2D1.ExtendMode extendModeX, global::PaintDotNet.Direct2D1.ExtendMode extendModeY, global::PaintDotNet.Direct2D1.InterpolationMode interpolationMode) { this = default; SourceRectangle = sourceRectangle; ExtendModeX = extendModeX; ExtendModeY = extendModeY; InterpolationMode = interpolationMode; }
        public readonly bool Equals(ImageBrushProperties o) => Equals(SourceRectangle, o.SourceRectangle) && Equals(ExtendModeX, o.ExtendModeX) && Equals(ExtendModeY, o.ExtendModeY) && Equals(InterpolationMode, o.InterpolationMode);
        public override readonly bool Equals(object o) => o is ImageBrushProperties it && Equals(it);
        public static bool operator ==(ImageBrushProperties a, ImageBrushProperties b) => a.Equals(b);
        public static bool operator !=(ImageBrushProperties a, ImageBrushProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(SourceRectangle); h.Add(ExtendModeX); h.Add(ExtendModeY); h.Add(InterpolationMode); return h.ToHashCode(); }
    }
    public partial struct InputDescription : IEquatable<InputDescription>
    {
        public global::PaintDotNet.Direct2D1.TextureFilter Filter { readonly get; set; }
        public int LevelOfDetailCount { readonly get; set; }
        public InputDescription(global::PaintDotNet.Direct2D1.TextureFilter filter, int levelOfDetailCount = 0) { this = default; Filter = filter; LevelOfDetailCount = levelOfDetailCount; }
        public readonly bool Equals(InputDescription o) => Equals(Filter, o.Filter) && Equals(LevelOfDetailCount, o.LevelOfDetailCount);
        public override readonly bool Equals(object o) => o is InputDescription it && Equals(it);
        public static bool operator ==(InputDescription a, InputDescription b) => a.Equals(b);
        public static bool operator !=(InputDescription a, InputDescription b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Filter); h.Add(LevelOfDetailCount); return h.ToHashCode(); }
    }
    public partial struct LayerParameters : IEquatable<LayerParameters>
    {
        public global::PaintDotNet.Rendering.RectFloat ContentBounds { readonly get; set; }
        public global::PaintDotNet.Direct2D1.IGeometry GeometricMask { readonly get; set; }
        public global::PaintDotNet.Direct2D1.AntialiasMode MaskAntialiasMode { readonly get; set; }
        public global::PaintDotNet.Rendering.Matrix3x2Float MaskTransform { readonly get; set; }
        public float Opacity { readonly get; set; }
        public global::PaintDotNet.Direct2D1.IDeviceBrush OpacityBrush { readonly get; set; }
        public global::PaintDotNet.Direct2D1.LayerOptions LayerOptions { readonly get; set; }
        public LayerParameters(in global::PaintDotNet.Rendering.RectFloat? contentBounds, global::PaintDotNet.Direct2D1.IGeometry geometricMask, global::PaintDotNet.Direct2D1.AntialiasMode maskAntialiasMode, in global::PaintDotNet.Rendering.Matrix3x2Float? maskTransform, float opacity, global::PaintDotNet.Direct2D1.IDeviceBrush opacityBrush, global::PaintDotNet.Direct2D1.LayerOptions layerOptions) { this = default; ContentBounds = contentBounds ?? new global::PaintDotNet.Rendering.RectFloat(-8388608, -8388608, 16777216, 16777216); GeometricMask = geometricMask; MaskAntialiasMode = maskAntialiasMode; MaskTransform = maskTransform ?? global::PaintDotNet.Rendering.Matrix3x2Float.Identity; Opacity = opacity; OpacityBrush = opacityBrush; LayerOptions = layerOptions; }
        public readonly bool Equals(LayerParameters o) => Equals(ContentBounds, o.ContentBounds) && Equals(GeometricMask, o.GeometricMask) && Equals(MaskAntialiasMode, o.MaskAntialiasMode) && Equals(MaskTransform, o.MaskTransform) && Equals(Opacity, o.Opacity) && Equals(OpacityBrush, o.OpacityBrush) && Equals(LayerOptions, o.LayerOptions);
        public override readonly bool Equals(object o) => o is LayerParameters it && Equals(it);
        public static bool operator ==(LayerParameters a, LayerParameters b) => a.Equals(b);
        public static bool operator !=(LayerParameters a, LayerParameters b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(ContentBounds); h.Add(GeometricMask); h.Add(MaskAntialiasMode); h.Add(MaskTransform); h.Add(Opacity); h.Add(OpacityBrush); h.Add(LayerOptions); return h.ToHashCode(); }
    }
    public partial struct LinearGradientBrushProperties : IEquatable<LinearGradientBrushProperties>
    {
        public global::PaintDotNet.Rendering.Point2Float StartPoint { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float EndPoint { readonly get; set; }
        public LinearGradientBrushProperties(global::PaintDotNet.Rendering.Point2Float startPoint, global::PaintDotNet.Rendering.Point2Float endPoint) { this = default; StartPoint = startPoint; EndPoint = endPoint; }
        public readonly bool Equals(LinearGradientBrushProperties o) => Equals(StartPoint, o.StartPoint) && Equals(EndPoint, o.EndPoint);
        public override readonly bool Equals(object o) => o is LinearGradientBrushProperties it && Equals(it);
        public static bool operator ==(LinearGradientBrushProperties a, LinearGradientBrushProperties b) => a.Equals(b);
        public static bool operator !=(LinearGradientBrushProperties a, LinearGradientBrushProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(StartPoint); h.Add(EndPoint); return h.ToHashCode(); }
    }
    public partial struct PathPointDescription : IEquatable<PathPointDescription>
    {
        public global::PaintDotNet.Rendering.Point2Float Point { readonly get; private set; }
        public global::PaintDotNet.Rendering.Point2Float UnitTangentVector { readonly get; private set; }
        public int EndSegment { readonly get; private set; }
        public int EndFigure { readonly get; private set; }
        public float LengthToEndSegment { readonly get; private set; }
        public PathPointDescription(global::PaintDotNet.Rendering.Point2Float point, global::PaintDotNet.Rendering.Point2Float unitTangentVector, int endSegment, int endFigure, float lengthToEndSegment) { this = default; Point = point; UnitTangentVector = unitTangentVector; EndSegment = endSegment; EndFigure = endFigure; LengthToEndSegment = lengthToEndSegment; }
        public readonly bool Equals(PathPointDescription o) => Equals(Point, o.Point) && Equals(UnitTangentVector, o.UnitTangentVector) && Equals(EndSegment, o.EndSegment) && Equals(EndFigure, o.EndFigure) && Equals(LengthToEndSegment, o.LengthToEndSegment);
        public override readonly bool Equals(object o) => o is PathPointDescription it && Equals(it);
        public static bool operator ==(PathPointDescription a, PathPointDescription b) => a.Equals(b);
        public static bool operator !=(PathPointDescription a, PathPointDescription b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Point); h.Add(UnitTangentVector); h.Add(EndSegment); h.Add(EndFigure); h.Add(LengthToEndSegment); return h.ToHashCode(); }
    }
    public partial struct QuadraticBezierSegment : IEquatable<QuadraticBezierSegment>
    {
        public global::PaintDotNet.Rendering.Point2Float Point1 { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float Point2 { readonly get; set; }
        public QuadraticBezierSegment(global::PaintDotNet.Rendering.Point2Float point1, global::PaintDotNet.Rendering.Point2Float point2) { this = default; Point1 = point1; Point2 = point2; }
        public readonly bool Equals(QuadraticBezierSegment o) => Equals(Point1, o.Point1) && Equals(Point2, o.Point2);
        public override readonly bool Equals(object o) => o is QuadraticBezierSegment it && Equals(it);
        public static bool operator ==(QuadraticBezierSegment a, QuadraticBezierSegment b) => a.Equals(b);
        public static bool operator !=(QuadraticBezierSegment a, QuadraticBezierSegment b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Point1); h.Add(Point2); return h.ToHashCode(); }
    }
    public partial struct RadialGradientBrushProperties : IEquatable<RadialGradientBrushProperties>
    {
        public global::PaintDotNet.Rendering.Point2Float Center { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float GradientOriginOffset { readonly get; set; }
        public float RadiusX { readonly get; set; }
        public float RadiusY { readonly get; set; }
        public RadialGradientBrushProperties(global::PaintDotNet.Rendering.Point2Float center, global::PaintDotNet.Rendering.Point2Float gradientOriginOffset, float radiusX, float radiusY) { this = default; Center = center; GradientOriginOffset = gradientOriginOffset; RadiusX = radiusX; RadiusY = radiusY; }
        public readonly bool Equals(RadialGradientBrushProperties o) => Equals(Center, o.Center) && Equals(GradientOriginOffset, o.GradientOriginOffset) && Equals(RadiusX, o.RadiusX) && Equals(RadiusY, o.RadiusY);
        public override readonly bool Equals(object o) => o is RadialGradientBrushProperties it && Equals(it);
        public static bool operator ==(RadialGradientBrushProperties a, RadialGradientBrushProperties b) => a.Equals(b);
        public static bool operator !=(RadialGradientBrushProperties a, RadialGradientBrushProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Center); h.Add(GradientOriginOffset); h.Add(RadiusX); h.Add(RadiusY); return h.ToHashCode(); }
    }
    public partial struct RoundedRect : IEquatable<RoundedRect>
    {
        public global::PaintDotNet.Rendering.RectFloat Rect { readonly get; set; }
        public float RadiusX { readonly get; set; }
        public float RadiusY { readonly get; set; }
        // (by hand: RoundedRect(global::PaintDotNet.Rendering.RectFloat rect, float radius))
        // (by hand: RoundedRect(global::PaintDotNet.Rendering.Point2Float location, global::PaintDotNet.Rendering.SizeFloat size, float radius))
        // (by hand: RoundedRect(float x, float y, global::PaintDotNet.Rendering.SizeFloat size, float radius))
        // (by hand: RoundedRect(global::PaintDotNet.Rendering.Point2Float location, float width, float height, float radius))
        // (by hand: RoundedRect(float x, float y, float width, float height, float radius))
        public RoundedRect(global::PaintDotNet.Rendering.RectFloat rect, float radiusX, float radiusY) { this = default; Rect = rect; RadiusX = radiusX; RadiusY = radiusY; }
        // (by hand: RoundedRect(global::PaintDotNet.Rendering.Point2Float location, global::PaintDotNet.Rendering.SizeFloat size, float radiusX, float radiusY))
        // (by hand: RoundedRect(float x, float y, global::PaintDotNet.Rendering.SizeFloat size, float radiusX, float radiusY))
        // (by hand: RoundedRect(global::PaintDotNet.Rendering.Point2Float location, float width, float height, float radiusX, float radiusY))
        // (by hand: RoundedRect(float x, float y, float width, float height, float radiusX, float radiusY))
        public readonly bool Equals(RoundedRect o) => Equals(Rect, o.Rect) && Equals(RadiusX, o.RadiusX) && Equals(RadiusY, o.RadiusY);
        public override readonly bool Equals(object o) => o is RoundedRect it && Equals(it);
        public static bool operator ==(RoundedRect a, RoundedRect b) => a.Equals(b);
        public static bool operator !=(RoundedRect a, RoundedRect b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Rect); h.Add(RadiusX); h.Add(RadiusY); return h.ToHashCode(); }
    }
    public partial struct ShaderID : IEquatable<ShaderID>
    {
        public global::System.Guid Guid { readonly get; private set; }
        public ShaderID(in global::System.Guid guid) { this = default; Guid = guid; }
        public readonly bool Equals(ShaderID o) => Equals(Guid, o.Guid);
        public override readonly bool Equals(object o) => o is ShaderID it && Equals(it);
        public static bool operator ==(ShaderID a, ShaderID b) => a.Equals(b);
        public static bool operator !=(ShaderID a, ShaderID b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Guid); return h.ToHashCode(); }
    }
    public partial struct SharedBitmapProperties : IEquatable<SharedBitmapProperties>
    {
        public global::PaintDotNet.Direct2D1.DevicePixelFormat PixelFormat { readonly get; set; }
        public global::PaintDotNet.Rendering.Vector2Float Dpi { readonly get; set; }
        // (by hand: SharedBitmapProperties(global::PaintDotNet.Dxgi.DxgiFormat dxgiFormat, global::PaintDotNet.Direct2D1.AlphaMode alphaMode, global::PaintDotNet.Rendering.Vector2Float dpi))
        public SharedBitmapProperties(global::PaintDotNet.Direct2D1.DevicePixelFormat pixelFormat, global::PaintDotNet.Rendering.Vector2Float dpi) { this = default; PixelFormat = pixelFormat; Dpi = dpi; }
        // (by hand: SharedBitmapProperties(global::PaintDotNet.Dxgi.DxgiFormat dxgiFormat, global::PaintDotNet.Direct2D1.AlphaMode alphaMode, float dpiX = 96f, float dpiY = 96f))
        // (by hand: SharedBitmapProperties(global::PaintDotNet.Direct2D1.DevicePixelFormat pixelFormat, float dpiX = 96f, float dpiY = 96f))
        public readonly bool Equals(SharedBitmapProperties o) => Equals(PixelFormat, o.PixelFormat) && Equals(Dpi, o.Dpi);
        public override readonly bool Equals(object o) => o is SharedBitmapProperties it && Equals(it);
        public static bool operator ==(SharedBitmapProperties a, SharedBitmapProperties b) => a.Equals(b);
        public static bool operator !=(SharedBitmapProperties a, SharedBitmapProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(PixelFormat); h.Add(Dpi); return h.ToHashCode(); }
    }
    public partial struct SimpleColorProfile : IEquatable<SimpleColorProfile>
    {
        public global::PaintDotNet.Rendering.Point2Float RedPrimary { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float GreenPrimary { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float BluePrimary { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float WhitePointXZ { readonly get; set; }
        public global::PaintDotNet.Direct2D1.SimpleColorProfileGamma Gamma { readonly get; set; }
        public SimpleColorProfile(global::PaintDotNet.Rendering.Point2Float redPrimary, global::PaintDotNet.Rendering.Point2Float greenPrimary, global::PaintDotNet.Rendering.Point2Float bluePrimary, global::PaintDotNet.Rendering.Point2Float whitePointXZ, global::PaintDotNet.Direct2D1.SimpleColorProfileGamma gamma) { this = default; RedPrimary = redPrimary; GreenPrimary = greenPrimary; BluePrimary = bluePrimary; WhitePointXZ = whitePointXZ; Gamma = gamma; }
        public readonly bool Equals(SimpleColorProfile o) => Equals(RedPrimary, o.RedPrimary) && Equals(GreenPrimary, o.GreenPrimary) && Equals(BluePrimary, o.BluePrimary) && Equals(WhitePointXZ, o.WhitePointXZ) && Equals(Gamma, o.Gamma);
        public override readonly bool Equals(object o) => o is SimpleColorProfile it && Equals(it);
        public static bool operator ==(SimpleColorProfile a, SimpleColorProfile b) => a.Equals(b);
        public static bool operator !=(SimpleColorProfile a, SimpleColorProfile b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(RedPrimary); h.Add(GreenPrimary); h.Add(BluePrimary); h.Add(WhitePointXZ); h.Add(Gamma); return h.ToHashCode(); }
    }
    public partial struct StrokeStyleProperties : IEquatable<StrokeStyleProperties>
    {
        public global::PaintDotNet.Direct2D1.CapStyle StartCap { readonly get; set; }
        public global::PaintDotNet.Direct2D1.CapStyle EndCap { readonly get; set; }
        public global::PaintDotNet.Direct2D1.CapStyle DashCap { readonly get; set; }
        public global::PaintDotNet.Direct2D1.LineJoin LineJoin { readonly get; set; }
        public float MiterLimit { readonly get; set; }
        public global::PaintDotNet.Direct2D1.DashStyle DashStyle { readonly get; set; }
        public float DashOffset { readonly get; set; }
        public global::PaintDotNet.Direct2D1.StrokeTransformType TransformType { readonly get; set; }
        public StrokeStyleProperties(global::PaintDotNet.Direct2D1.CapStyle startCap, global::PaintDotNet.Direct2D1.CapStyle endCap, global::PaintDotNet.Direct2D1.CapStyle dashCap, global::PaintDotNet.Direct2D1.LineJoin lineJoin, float miterLimit, global::PaintDotNet.Direct2D1.DashStyle dashStyle, float dashOffset, global::PaintDotNet.Direct2D1.StrokeTransformType transformType) { this = default; StartCap = startCap; EndCap = endCap; DashCap = dashCap; LineJoin = lineJoin; MiterLimit = miterLimit; DashStyle = dashStyle; DashOffset = dashOffset; TransformType = transformType; }
        public readonly bool Equals(StrokeStyleProperties o) => Equals(StartCap, o.StartCap) && Equals(EndCap, o.EndCap) && Equals(DashCap, o.DashCap) && Equals(LineJoin, o.LineJoin) && Equals(MiterLimit, o.MiterLimit) && Equals(DashStyle, o.DashStyle) && Equals(DashOffset, o.DashOffset) && Equals(TransformType, o.TransformType);
        public override readonly bool Equals(object o) => o is StrokeStyleProperties it && Equals(it);
        public static bool operator ==(StrokeStyleProperties a, StrokeStyleProperties b) => a.Equals(b);
        public static bool operator !=(StrokeStyleProperties a, StrokeStyleProperties b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(StartCap); h.Add(EndCap); h.Add(DashCap); h.Add(LineJoin); h.Add(MiterLimit); h.Add(DashStyle); h.Add(DashOffset); h.Add(TransformType); return h.ToHashCode(); }
    }
    public partial struct Triangle : IEquatable<Triangle>
    {
        public global::PaintDotNet.Rendering.Point2Float Point1 { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float Point2 { readonly get; set; }
        public global::PaintDotNet.Rendering.Point2Float Point3 { readonly get; set; }
        public Triangle(global::PaintDotNet.Rendering.Point2Float point1, global::PaintDotNet.Rendering.Point2Float point2, global::PaintDotNet.Rendering.Point2Float point3) { this = default; Point1 = point1; Point2 = point2; Point3 = point3; }
        public readonly bool Equals(Triangle o) => Equals(Point1, o.Point1) && Equals(Point2, o.Point2) && Equals(Point3, o.Point3);
        public override readonly bool Equals(object o) => o is Triangle it && Equals(it);
        public static bool operator ==(Triangle a, Triangle b) => a.Equals(b);
        public static bool operator !=(Triangle a, Triangle b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Point1); h.Add(Point2); h.Add(Point3); return h.ToHashCode(); }
    }
    public unsafe partial interface IBitmapBrush : global::PaintDotNet.Direct2D1.IDeviceBrush
    {
        global::PaintDotNet.Direct2D1.ExtendMode ExtendModeX { get => throw Lack.Of("IBitmapBrush.ExtendModeX"); set => throw Lack.Of("IBitmapBrush.ExtendModeX"); }
        global::PaintDotNet.Direct2D1.ExtendMode ExtendModeY { get => throw Lack.Of("IBitmapBrush.ExtendModeY"); set => throw Lack.Of("IBitmapBrush.ExtendModeY"); }
        global::PaintDotNet.Direct2D1.InterpolationMode InterpolationMode { get => throw Lack.Of("IBitmapBrush.InterpolationMode"); set => throw Lack.Of("IBitmapBrush.InterpolationMode"); }
        global::PaintDotNet.Direct2D1.IDeviceBitmap GetBitmap() => throw Lack.Of("IBitmapBrush.GetBitmap");
        void SetBitmap(global::PaintDotNet.Direct2D1.IDeviceBitmap bitmap) => throw Lack.Of("IBitmapBrush.SetBitmap");
    }
    public unsafe partial interface IBitmapImage : global::PaintDotNet.Direct2D1.IDeviceImage, global::PaintDotNet.Direct2D1.IDeviceImageFormatInfo
    {
    }
    public unsafe partial interface IBufferedImage : global::PaintDotNet.Direct2D1.IDeviceImage
    {
    }
    public unsafe partial interface ICommandList : global::PaintDotNet.Direct2D1.IDeviceImage
    {
        void Close() => throw Lack.Of("ICommandList.Close");
    }
    public unsafe partial interface ICompatibleDeviceContext : global::PaintDotNet.Direct2D1.IDeviceContext
    {
        global::PaintDotNet.Direct2D1.IDeviceBitmap Bitmap { get => throw Lack.Of("ICompatibleDeviceContext.Bitmap"); }
    }
    public unsafe partial interface IDeviceBitmap : global::PaintDotNet.Direct2D1.IDeviceImage
    {
        global::PaintDotNet.Rendering.Vector2Float Dpi { get => throw Lack.Of("IDeviceBitmap.Dpi"); }
        global::PaintDotNet.Direct2D1.DevicePixelFormat PixelFormat { get => throw Lack.Of("IDeviceBitmap.PixelFormat"); }
        global::PaintDotNet.Rendering.SizeInt32 PixelSize { get => throw Lack.Of("IDeviceBitmap.PixelSize"); }
        global::PaintDotNet.Rendering.SizeFloat Size { get => throw Lack.Of("IDeviceBitmap.Size"); }
        global::PaintDotNet.Direct2D1.BitmapOptions Options { get => throw Lack.Of("IDeviceBitmap.Options"); }
        global::PaintDotNet.Direct2D1.IDeviceColorContext ColorContext { get => throw Lack.Of("IDeviceBitmap.ColorContext"); }
        void CopyFromBitmap(global::PaintDotNet.Rendering.Point2Int32? destPoint, global::PaintDotNet.Direct2D1.IDeviceBitmap bitmap, in global::PaintDotNet.Rendering.RectInt32? srcRect = default) => throw Lack.Of("IDeviceBitmap.CopyFromBitmap");
        void CopyFromDeviceContext(global::PaintDotNet.Rendering.Point2Int32? destPoint, global::PaintDotNet.Direct2D1.IDeviceContext deviceContext, in global::PaintDotNet.Rendering.RectInt32? srcRect = default) => throw Lack.Of("IDeviceBitmap.CopyFromDeviceContext");
        void CopyFromMemory(in global::PaintDotNet.Rendering.RectInt32? dstRect, void* pSrcData, int stride) => throw Lack.Of("IDeviceBitmap.CopyFromMemory");
        global::PaintDotNet.Direct2D1.MappedRect Map(global::PaintDotNet.Direct2D1.MapOptions options) => throw Lack.Of("IDeviceBitmap.Map");
        void Unmap() => throw Lack.Of("IDeviceBitmap.Unmap");
    }
    public unsafe partial interface IDeviceBrush : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
        float Opacity { get => throw Lack.Of("IDeviceBrush.Opacity"); set => throw Lack.Of("IDeviceBrush.Opacity"); }
        global::PaintDotNet.Rendering.Matrix3x2Float Transform { get => throw Lack.Of("IDeviceBrush.Transform"); set => throw Lack.Of("IDeviceBrush.Transform"); }
    }
    public unsafe partial interface IDeviceColorContext : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
        global::PaintDotNet.Direct2D1.DeviceColorContextType Type { get => throw Lack.Of("IDeviceColorContext.Type"); }
        global::PaintDotNet.Direct2D1.DeviceColorSpace ColorSpace { get => throw Lack.Of("IDeviceColorContext.ColorSpace"); }
        global::PaintDotNet.Dxgi.DxgiColorSpace DxgiColorSpace { get => throw Lack.Of("IDeviceColorContext.DxgiColorSpace"); }
        global::PaintDotNet.Direct2D1.SimpleColorProfile SimpleColorProfile { get => throw Lack.Of("IDeviceColorContext.SimpleColorProfile"); }
        global::System.ReadOnlyMemory<byte> GetProfileBytes() => throw Lack.Of("IDeviceColorContext.GetProfileBytes");
    }
    public unsafe partial interface IDeviceColorContextFactory : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.Direct2D1.IDeviceColorContext CreateColorContext(global::PaintDotNet.Direct2D1.DeviceColorSpace space) => throw Lack.Of("IDeviceColorContextFactory.CreateColorContext");
        global::PaintDotNet.Direct2D1.IDeviceColorContext CreateColorContext(global::System.ReadOnlySpan<byte> customProfile) => throw Lack.Of("IDeviceColorContextFactory.CreateColorContext");
        global::PaintDotNet.Direct2D1.IDeviceColorContext CreateColorContext(global::PaintDotNet.Imaging.IColorContext colorContext) => throw Lack.Of("IDeviceColorContextFactory.CreateColorContext");
        global::PaintDotNet.Direct2D1.IDeviceColorContext CreateColorContext(global::PaintDotNet.Dxgi.DxgiColorSpace colorSpace) => throw Lack.Of("IDeviceColorContextFactory.CreateColorContext");
        global::PaintDotNet.Direct2D1.IDeviceColorContext CreateColorContext(global::PaintDotNet.Direct2D1.SimpleColorProfile simpleProfile) => throw Lack.Of("IDeviceColorContextFactory.CreateColorContext");
    }
    public unsafe partial interface IDeviceContext : global::PaintDotNet.Direct2D1.IDirect2DResource, global::PaintDotNet.Direct2D1.IDeviceEffectFactory, global::PaintDotNet.Direct2D1.IDeviceColorContextFactory, global::PaintDotNet.Direct2D1.ILookupTable3DFactory
    {
        global::PaintDotNet.Rendering.Vector2Float Dpi { get => throw Lack.Of("IDeviceContext.Dpi"); set => throw Lack.Of("IDeviceContext.Dpi"); }
        int MaximumBitmapSize { get => throw Lack.Of("IDeviceContext.MaximumBitmapSize"); }
        global::PaintDotNet.Direct2D1.DevicePixelFormat PixelFormat { get => throw Lack.Of("IDeviceContext.PixelFormat"); }
        global::PaintDotNet.Rendering.SizeInt32 PixelSize { get => throw Lack.Of("IDeviceContext.PixelSize"); }
        global::PaintDotNet.Rendering.SizeFloat Size { get => throw Lack.Of("IDeviceContext.Size"); }
        global::PaintDotNet.Direct2D1.AntialiasMode AntialiasMode { get => throw Lack.Of("IDeviceContext.AntialiasMode"); set => throw Lack.Of("IDeviceContext.AntialiasMode"); }
        global::PaintDotNet.Direct2D1.TextAntialiasMode TextAntialiasMode { get => throw Lack.Of("IDeviceContext.TextAntialiasMode"); set => throw Lack.Of("IDeviceContext.TextAntialiasMode"); }
        global::PaintDotNet.Rendering.Matrix3x2Float Transform { get => throw Lack.Of("IDeviceContext.Transform"); set => throw Lack.Of("IDeviceContext.Transform"); }
        global::PaintDotNet.Direct2D1.PrimitiveBlend PrimitiveBlend { get => throw Lack.Of("IDeviceContext.PrimitiveBlend"); set => throw Lack.Of("IDeviceContext.PrimitiveBlend"); }
        global::PaintDotNet.Direct2D1.UnitMode UnitMode { get => throw Lack.Of("IDeviceContext.UnitMode"); set => throw Lack.Of("IDeviceContext.UnitMode"); }
        global::PaintDotNet.Rendering.SizeInt32 EffectTileSize { get => throw Lack.Of("IDeviceContext.EffectTileSize"); set => throw Lack.Of("IDeviceContext.EffectTileSize"); }
        global::PaintDotNet.Direct2D1.BufferPrecision EffectBufferPrecision { get => throw Lack.Of("IDeviceContext.EffectBufferPrecision"); set => throw Lack.Of("IDeviceContext.EffectBufferPrecision"); }
        bool IsSupported(in global::PaintDotNet.Direct2D1.DeviceContextProperties deviceContextProperties) => throw Lack.Of("IDeviceContext.IsSupported");
        global::PaintDotNet.Direct2D1.IDeviceImage GetTarget() => throw Lack.Of("IDeviceContext.GetTarget");
        void SetTarget(global::PaintDotNet.Direct2D1.IDeviceImage target) => throw Lack.Of("IDeviceContext.SetTarget");
        bool IsDxgiFormatSupported(global::PaintDotNet.Dxgi.DxgiFormat format) => throw Lack.Of("IDeviceContext.IsDxgiFormatSupported");
        bool IsBufferPrecisionSupported(global::PaintDotNet.Direct2D1.BufferPrecision bufferPrecision) => throw Lack.Of("IDeviceContext.IsBufferPrecisionSupported");
        global::PaintDotNet.DirectWrite.ITextRenderingParameters GetTextRenderingParameters() => throw Lack.Of("IDeviceContext.GetTextRenderingParameters");
        void SetTextRenderingParameters(global::PaintDotNet.DirectWrite.ITextRenderingParameters parameters) => throw Lack.Of("IDeviceContext.SetTextRenderingParameters");
        void SaveDrawingState(global::PaintDotNet.Direct2D1.IDrawingStateBlock drawingStateBlock) => throw Lack.Of("IDeviceContext.SaveDrawingState");
        void RestoreDrawingState(global::PaintDotNet.Direct2D1.IDrawingStateBlock drawingStateBlock) => throw Lack.Of("IDeviceContext.RestoreDrawingState");
        void BeginDraw() => throw Lack.Of("IDeviceContext.BeginDraw");
        void EndDraw() => throw Lack.Of("IDeviceContext.EndDraw");
        void Flush() => throw Lack.Of("IDeviceContext.Flush");
        void PopAxisAlignedClip() => throw Lack.Of("IDeviceContext.PopAxisAlignedClip");
        void PopLayer() => throw Lack.Of("IDeviceContext.PopLayer");
        void PushAxisAlignedClip(global::PaintDotNet.Rendering.RectFloat clipRect, global::PaintDotNet.Direct2D1.AntialiasMode antialiasMode) => throw Lack.Of("IDeviceContext.PushAxisAlignedClip");
        void PushLayer(in global::PaintDotNet.Direct2D1.LayerParameters layerParameters, global::PaintDotNet.Direct2D1.IDeviceLayer layer = null) => throw Lack.Of("IDeviceContext.PushLayer");
        global::PaintDotNet.Direct2D1.IDeviceBitmap CreateBitmap(global::PaintDotNet.Rendering.SizeInt32 size, void* pSrcData, int stride, in global::PaintDotNet.Direct2D1.BitmapProperties bitmapProperties) => throw Lack.Of("IDeviceContext.CreateBitmap");
        global::PaintDotNet.Direct2D1.IDeviceBitmap CreateBitmap(global::PaintDotNet.Imaging.IBitmapSource bitmapSource, in global::PaintDotNet.Direct2D1.BitmapProperties? bitmapProperties = default) => throw Lack.Of("IDeviceContext.CreateBitmap");
        global::PaintDotNet.Direct2D1.IBitmapBrush CreateBitmapBrush(global::PaintDotNet.Direct2D1.IDeviceBitmap bitmap, in global::PaintDotNet.Direct2D1.BitmapBrushProperties? bitmapBrushProperties = default, in global::PaintDotNet.Direct2D1.BrushProperties? brushProperties = default) => throw Lack.Of("IDeviceContext.CreateBitmapBrush");
        global::PaintDotNet.Direct2D1.ICommandList CreateCommandList() => throw Lack.Of("IDeviceContext.CreateCommandList");
        global::PaintDotNet.Direct2D1.ICompatibleDeviceContext CreateCompatibleDeviceContext(global::PaintDotNet.Rendering.SizeFloat? desiredSize = default, global::PaintDotNet.Rendering.SizeInt32? desiredPixelSize = default, global::PaintDotNet.Direct2D1.DevicePixelFormat? desiredPixelFormat = default, global::PaintDotNet.Direct2D1.CompatibleDeviceContextOptions options = global::PaintDotNet.Direct2D1.CompatibleDeviceContextOptions.None) => throw Lack.Of("IDeviceContext.CreateCompatibleDeviceContext");
        global::PaintDotNet.Direct2D1.IGeometryRealization CreateFilledGeometryRealization(global::PaintDotNet.Direct2D1.IGeometry geometry, float? flatteningTolerance = default) => throw Lack.Of("IDeviceContext.CreateFilledGeometryRealization");
        global::PaintDotNet.Direct2D1.IGradientStopCollection CreateGradientStopCollection(global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.GradientStop> gradientStops, global::PaintDotNet.Direct2D1.GradientStopGamma colorInterpolationGamma = global::PaintDotNet.Direct2D1.GradientStopGamma.Srgb, global::PaintDotNet.Direct2D1.ExtendMode extendMode = global::PaintDotNet.Direct2D1.ExtendMode.Clamp) => throw Lack.Of("IDeviceContext.CreateGradientStopCollection");
        global::PaintDotNet.Direct2D1.IGradientStopCollection CreateGradientStopCollection(global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.GradientStop> straightAlphaGradientStops, global::PaintDotNet.Direct2D1.DeviceColorSpace preInterpolationSpace, global::PaintDotNet.Direct2D1.DeviceColorSpace postInterpolationSpace, global::PaintDotNet.Direct2D1.BufferPrecision bufferPrecision = global::PaintDotNet.Direct2D1.BufferPrecision.Float32, global::PaintDotNet.Direct2D1.ExtendMode extendMode = global::PaintDotNet.Direct2D1.ExtendMode.Clamp, global::PaintDotNet.Direct2D1.ColorInterpolationMode colorInterpolationMode = global::PaintDotNet.Direct2D1.ColorInterpolationMode.Premultiplied) => throw Lack.Of("IDeviceContext.CreateGradientStopCollection");
        global::PaintDotNet.Direct2D1.IImageBrush CreateImageBrush(global::PaintDotNet.Direct2D1.IDeviceImage image, in global::PaintDotNet.Direct2D1.ImageBrushProperties imageBrushProperties, in global::PaintDotNet.Direct2D1.BrushProperties? brushProperties = default) => throw Lack.Of("IDeviceContext.CreateImageBrush");
        global::PaintDotNet.Direct2D1.IDeviceLayer CreateLayer(global::PaintDotNet.Rendering.SizeFloat? size = default) => throw Lack.Of("IDeviceContext.CreateLayer");
        global::PaintDotNet.Direct2D1.ILinearGradientBrush CreateLinearGradientBrush(in global::PaintDotNet.Direct2D1.LinearGradientBrushProperties linearGradientBrushProperties, in global::PaintDotNet.Direct2D1.BrushProperties? brushProperties, global::PaintDotNet.Direct2D1.IGradientStopCollection gradientStopCollection) => throw Lack.Of("IDeviceContext.CreateLinearGradientBrush");
        global::PaintDotNet.Direct2D1.IRadialGradientBrush CreateRadialGradientBrush(in global::PaintDotNet.Direct2D1.RadialGradientBrushProperties radialGradientBrushProperties, in global::PaintDotNet.Direct2D1.BrushProperties? brushProperties, global::PaintDotNet.Direct2D1.IGradientStopCollection gradientStopCollection) => throw Lack.Of("IDeviceContext.CreateRadialGradientBrush");
        global::PaintDotNet.Direct2D1.IGeometryRealization CreateStrokedGeometryRealization(global::PaintDotNet.Direct2D1.IGeometry geometry, float strokeWidth = 1f, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null, float? flatteningTolerance = default) => throw Lack.Of("IDeviceContext.CreateStrokedGeometryRealization");
        global::PaintDotNet.Direct2D1.IDeviceBitmap CreateSharedBitmap(global::PaintDotNet.Imaging.IBitmapLock bitmapLock, in global::PaintDotNet.Direct2D1.SharedBitmapProperties? bitmapProperties = default) => throw Lack.Of("IDeviceContext.CreateSharedBitmap");
        global::PaintDotNet.Direct2D1.IDeviceBitmap CreateSharedBitmap(global::PaintDotNet.Direct2D1.IDeviceBitmap bitmap, in global::PaintDotNet.Direct2D1.SharedBitmapProperties? bitmapProperties = default) => throw Lack.Of("IDeviceContext.CreateSharedBitmap");
        global::PaintDotNet.Direct2D1.ISolidColorBrush CreateSolidColorBrush(global::PaintDotNet.Imaging.ColorRgba128Float color, in global::PaintDotNet.Direct2D1.BrushProperties? brushProperties = default) => throw Lack.Of("IDeviceContext.CreateSolidColorBrush");
        void Clear(in global::PaintDotNet.Imaging.ColorRgba128Float? clearColor = default) => throw Lack.Of("IDeviceContext.Clear");
        void BlendImage(global::PaintDotNet.Direct2D1.IDeviceImage image, global::PaintDotNet.Direct2D1.BlendMode blendMode, global::PaintDotNet.Rendering.Point2Float? targetOffset = default, in global::PaintDotNet.Rendering.RectFloat? imageRect = default, global::PaintDotNet.Direct2D1.InterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.InterpolationMode.Linear) => throw Lack.Of("IDeviceContext.BlendImage");
        void DrawBitmap(global::PaintDotNet.Direct2D1.IDeviceBitmap bitmap, in global::PaintDotNet.Rendering.RectFloat? dstRect = default, float opacity = 1f, global::PaintDotNet.Direct2D1.InterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.InterpolationMode.Linear, in global::PaintDotNet.Rendering.RectFloat? srcRect = default, in global::PaintDotNet.Rendering.Matrix4x4Float? perspectiveTransform = default) => throw Lack.Of("IDeviceContext.DrawBitmap");
        void DrawEllipse(global::PaintDotNet.Direct2D1.Ellipse ellipse, global::PaintDotNet.Direct2D1.IDeviceBrush brush, float strokeWidth = 1f, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null) => throw Lack.Of("IDeviceContext.DrawEllipse");
        void DrawGeometry(global::PaintDotNet.Direct2D1.IGeometry geometry, global::PaintDotNet.Direct2D1.IDeviceBrush brush, float strokeWidth = 1f, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null) => throw Lack.Of("IDeviceContext.DrawGeometry");
        void DrawGeometryRealization(global::PaintDotNet.Direct2D1.IGeometryRealization geometryRealization, global::PaintDotNet.Direct2D1.IDeviceBrush brush) => throw Lack.Of("IDeviceContext.DrawGeometryRealization");
        void DrawImage(global::PaintDotNet.Direct2D1.IDeviceImage image, global::PaintDotNet.Rendering.Point2Float? targetOffset = default, in global::PaintDotNet.Rendering.RectFloat? imageRect = default, global::PaintDotNet.Direct2D1.InterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.InterpolationMode.Linear, global::PaintDotNet.Direct2D1.CompositeMode compositeMode = global::PaintDotNet.Direct2D1.CompositeMode.SourceOver) => throw Lack.Of("IDeviceContext.DrawImage");
        void DrawLine(global::PaintDotNet.Rendering.Point2Float point0, global::PaintDotNet.Rendering.Point2Float point1, global::PaintDotNet.Direct2D1.IDeviceBrush brush, float strokeWidth = 1f, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null) => throw Lack.Of("IDeviceContext.DrawLine");
        void DrawRectangle(global::PaintDotNet.Rendering.RectFloat rect, global::PaintDotNet.Direct2D1.IDeviceBrush brush, float strokeWidth = 1f, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null) => throw Lack.Of("IDeviceContext.DrawRectangle");
        void DrawRoundedRectangle(in global::PaintDotNet.Direct2D1.RoundedRect roundedRect, global::PaintDotNet.Direct2D1.IDeviceBrush brush, float strokeWidth = 1f, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null) => throw Lack.Of("IDeviceContext.DrawRoundedRectangle");
        void DrawText(string text, global::PaintDotNet.DirectWrite.ITextFormat textFormat, global::PaintDotNet.Rendering.RectFloat layoutRect, global::PaintDotNet.Direct2D1.IDeviceBrush defaultFillBrush, global::PaintDotNet.Direct2D1.DrawTextOptions options = global::PaintDotNet.Direct2D1.DrawTextOptions.EnableColorFont, global::PaintDotNet.DirectWrite.TextMeasuringMode measuringMode = global::PaintDotNet.DirectWrite.TextMeasuringMode.Natural) => throw Lack.Of("IDeviceContext.DrawText");
        void DrawTextLayout(global::PaintDotNet.Rendering.Point2Float origin, global::PaintDotNet.DirectWrite.ITextLayout textLayout, global::PaintDotNet.Direct2D1.IDeviceBrush defaultFillBrush, global::PaintDotNet.Direct2D1.DrawTextOptions options = global::PaintDotNet.Direct2D1.DrawTextOptions.EnableColorFont) => throw Lack.Of("IDeviceContext.DrawTextLayout");
        void FillEllipse(global::PaintDotNet.Direct2D1.Ellipse ellipse, global::PaintDotNet.Direct2D1.IDeviceBrush brush) => throw Lack.Of("IDeviceContext.FillEllipse");
        void FillGeometry(global::PaintDotNet.Direct2D1.IGeometry geometry, global::PaintDotNet.Direct2D1.IDeviceBrush brush, global::PaintDotNet.Direct2D1.IDeviceBrush opacityBrush = null) => throw Lack.Of("IDeviceContext.FillGeometry");
        void FillOpacityMask(global::PaintDotNet.Direct2D1.IDeviceBitmap opacityMask, global::PaintDotNet.Direct2D1.IDeviceBrush brush, in global::PaintDotNet.Rendering.RectFloat? dstRect = default, in global::PaintDotNet.Rendering.RectFloat? srcRect = default) => throw Lack.Of("IDeviceContext.FillOpacityMask");
        void FillRectangle(global::PaintDotNet.Rendering.RectFloat rect, global::PaintDotNet.Direct2D1.IDeviceBrush brush) => throw Lack.Of("IDeviceContext.FillRectangle");
        void FillRoundedRectangle(in global::PaintDotNet.Direct2D1.RoundedRect roundedRect, global::PaintDotNet.Direct2D1.IDeviceBrush brush) => throw Lack.Of("IDeviceContext.FillRoundedRectangle");
        global::PaintDotNet.Rendering.RectFloat GetImageLocalBounds(global::PaintDotNet.Direct2D1.IDeviceImage image) => throw Lack.Of("IDeviceContext.GetImageLocalBounds");
        global::PaintDotNet.Rendering.RectFloat GetImageWorldBounds(global::PaintDotNet.Direct2D1.IDeviceImage image) => throw Lack.Of("IDeviceContext.GetImageWorldBounds");
        void InvalidateEffectInputRectangle(global::PaintDotNet.Direct2D1.IDeviceEffect effect, int input, global::PaintDotNet.Rendering.RectFloat inputRect) => throw Lack.Of("IDeviceContext.InvalidateEffectInputRectangle");
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Rendering.RectFloat> GetEffectInvalidRectangles(global::PaintDotNet.Direct2D1.IDeviceEffect effect) => throw Lack.Of("IDeviceContext.GetEffectInvalidRectangles");
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Rendering.RectFloat> GetEffectRequiredInputRectangles(global::PaintDotNet.Direct2D1.IDeviceEffect renderEffect, in global::PaintDotNet.Rendering.RectFloat? renderImageRectangle, global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.EffectInputDescription> inputDescriptions) => throw Lack.Of("IDeviceContext.GetEffectRequiredInputRectangles");
    }
    public unsafe partial interface IDeviceEffect : global::PaintDotNet.Direct2D1.IDeviceImage, global::PaintDotNet.Direct2D1.IDeviceEffectProperties
    {
        int InputCount { get => throw Lack.Of("IDeviceEffect.InputCount"); set => throw Lack.Of("IDeviceEffect.InputCount"); }
        bool IsInputSet(int index) => throw Lack.Of("IDeviceEffect.IsInputSet");
        global::PaintDotNet.Direct2D1.IDeviceImage GetInput(int index) => throw Lack.Of("IDeviceEffect.GetInput");
        void SetInput(int index, global::PaintDotNet.Direct2D1.IDeviceImage input, bool invalidate = true) => throw Lack.Of("IDeviceEffect.SetInput");
    }
    public unsafe partial interface IDeviceEffectContext : global::PaintDotNet.Direct2D1.IDeviceEffectFactory, global::PaintDotNet.Direct2D1.IDeviceColorContextFactory, global::PaintDotNet.Direct2D1.ILookupTable3DFactory
    {
        global::PaintDotNet.Rendering.Vector2Float Dpi { get => throw Lack.Of("IDeviceEffectContext.Dpi"); }
        void CheckFeatureSupport(global::PaintDotNet.Direct2D1.DeviceFeature feature, global::System.Span<byte> data) => throw Lack.Of("IDeviceEffectContext.CheckFeatureSupport");
        global::PaintDotNet.Direct2D1.ITransformNode CreateTransformNodeFromEffect(global::PaintDotNet.Direct2D1.IDeviceEffect effect) => throw Lack.Of("IDeviceEffectContext.CreateTransformNodeFromEffect");
        void LoadComputeShader(in global::PaintDotNet.Direct2D1.ShaderID shaderID, global::System.ReadOnlySpan<byte> shaderBuffer) => throw Lack.Of("IDeviceEffectContext.LoadComputeShader");
        void LoadPixelShader(in global::PaintDotNet.Direct2D1.ShaderID shaderID, global::System.ReadOnlySpan<byte> shaderBuffer) => throw Lack.Of("IDeviceEffectContext.LoadPixelShader");
        bool IsShaderLoaded(in global::PaintDotNet.Direct2D1.ShaderID shaderID) => throw Lack.Of("IDeviceEffectContext.IsShaderLoaded");
        bool IsBufferPrecisionSupported(global::PaintDotNet.Direct2D1.BufferPrecision bufferPrecision) => throw Lack.Of("IDeviceEffectContext.IsBufferPrecisionSupported");
    }
    public unsafe partial interface IDeviceEffectFactory : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.Direct2D1.IDeviceEffect CreateEffect(in global::PaintDotNet.Direct2D1.DeviceEffectID effectID) => throw Lack.Of("IDeviceEffectFactory.CreateEffect");
    }
    public unsafe partial interface IDeviceEffectImpl : global::PaintDotNet.ComponentModel.IObjectRef
    {
        void Initialize(global::PaintDotNet.Direct2D1.IDeviceEffectContext effectContext, global::PaintDotNet.Direct2D1.ITransformGraph transformGraph) => throw Lack.Of("IDeviceEffectImpl.Initialize");
        void PrepareForRender(global::PaintDotNet.Direct2D1.ChangeType changeType) => throw Lack.Of("IDeviceEffectImpl.PrepareForRender");
        void SetGraph(global::PaintDotNet.Direct2D1.ITransformGraph transformGraph) => throw Lack.Of("IDeviceEffectImpl.SetGraph");
    }
    public unsafe partial interface IDeviceEffectProperties : global::PaintDotNet.ComponentModel.IObjectRef
    {
        int PropertyCount { get => throw Lack.Of("IDeviceEffectProperties.PropertyCount"); }
        bool TryGetSubProperties(int index, out global::PaintDotNet.Direct2D1.IDeviceEffectProperties subProperties) => throw Lack.Of("IDeviceEffectProperties.TryGetSubProperties");
        bool TryGetPropertyName(int index, out string name) => throw Lack.Of("IDeviceEffectProperties.TryGetPropertyName");
        bool TryGetPropertyIndex(string name, out int index) => throw Lack.Of("IDeviceEffectProperties.TryGetPropertyIndex");
        bool TryGetPropertyType(int index, out global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type) => throw Lack.Of("IDeviceEffectProperties.TryGetPropertyType");
        bool TryGetValueSize(int index, out int size) => throw Lack.Of("IDeviceEffectProperties.TryGetValueSize");
        global::PaintDotNet.ComponentModel.IObjectRef GetValueRef(int index, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::System.Type interfaceType) => throw Lack.Of("IDeviceEffectProperties.GetValueRef");
        global::PaintDotNet.ComponentModel.IObjectRef GetValueRefByName(string name, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::System.Type interfaceType) => throw Lack.Of("IDeviceEffectProperties.GetValueRefByName");
        void GetValue(int index, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::System.Span<byte> data) => throw Lack.Of("IDeviceEffectProperties.GetValue");
        void GetValueByName(string name, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::System.Span<byte> data) => throw Lack.Of("IDeviceEffectProperties.GetValueByName");
        void SetValueRef(int index, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::PaintDotNet.ComponentModel.IObjectRef valueRef) => throw Lack.Of("IDeviceEffectProperties.SetValueRef");
        void SetValueRefByName(string name, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::PaintDotNet.ComponentModel.IObjectRef valueRef) => throw Lack.Of("IDeviceEffectProperties.SetValueRefByName");
        void SetValue(int index, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::System.ReadOnlySpan<byte> data) => throw Lack.Of("IDeviceEffectProperties.SetValue");
        void SetValueByName(string name, global::PaintDotNet.Direct2D1.DeviceEffectPropertyType type, global::System.ReadOnlySpan<byte> data) => throw Lack.Of("IDeviceEffectProperties.SetValueByName");
    }
    public unsafe partial interface IDeviceImage : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
    }
    public unsafe partial interface IDeviceImageFormatInfo
    {
        global::PaintDotNet.Direct2D1.AlphaMode AlphaMode { get => throw Lack.Of("IDeviceImageFormatInfo.AlphaMode"); }
        global::PaintDotNet.Direct2D1.IDeviceColorContext ColorContext { get => throw Lack.Of("IDeviceImageFormatInfo.ColorContext"); }
    }
    public unsafe partial interface IDeviceLayer : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
        global::PaintDotNet.Rendering.SizeFloat Size { get => throw Lack.Of("IDeviceLayer.Size"); }
    }
    public unsafe partial interface IDirect2DFactory : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.Direct2D1.IDeviceContext CreateBitmapDeviceContext(global::PaintDotNet.Imaging.IBitmap target, in global::PaintDotNet.Direct2D1.DeviceContextProperties deviceContextProperties) => throw Lack.Of("IDirect2DFactory.CreateBitmapDeviceContext");
        global::PaintDotNet.Direct2D1.IDrawingStateBlock CreateDrawingStateBlock(in global::PaintDotNet.Direct2D1.DrawingStateDescription? drawingStateDescription = default, global::PaintDotNet.DirectWrite.ITextRenderingParameters textRenderingParameters = null) => throw Lack.Of("IDirect2DFactory.CreateDrawingStateBlock");
        global::PaintDotNet.Direct2D1.IEllipseGeometry CreateEllipseGeometry(global::PaintDotNet.Direct2D1.Ellipse ellipse) => throw Lack.Of("IDirect2DFactory.CreateEllipseGeometry");
        global::PaintDotNet.Direct2D1.IGeometryGroup CreateGeometryGroup(global::PaintDotNet.Direct2D1.FillMode fillMode, global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.IGeometry> geometries) => throw Lack.Of("IDirect2DFactory.CreateGeometryGroup");
        global::PaintDotNet.Direct2D1.IPathGeometry CreatePathGeometry() => throw Lack.Of("IDirect2DFactory.CreatePathGeometry");
        global::PaintDotNet.Direct2D1.IRectangleGeometry CreateRectangleGeometry(global::PaintDotNet.Rendering.RectFloat rectangle) => throw Lack.Of("IDirect2DFactory.CreateRectangleGeometry");
        global::PaintDotNet.Direct2D1.IRoundedRectangleGeometry CreateRoundedRectangleGeometry(in global::PaintDotNet.Direct2D1.RoundedRect roundedRectangle) => throw Lack.Of("IDirect2DFactory.CreateRoundedRectangleGeometry");
        global::PaintDotNet.Direct2D1.IStrokeStyle CreateStrokeStyle(in global::PaintDotNet.Direct2D1.StrokeStyleProperties strokeStyleProperties, global::System.ReadOnlySpan<float> dashes) => throw Lack.Of("IDirect2DFactory.CreateStrokeStyle");
        global::PaintDotNet.Direct2D1.ITransformedGeometry CreateTransformedGeometry(global::PaintDotNet.Direct2D1.IGeometry source, in global::PaintDotNet.Rendering.Matrix3x2Float transform) => throw Lack.Of("IDirect2DFactory.CreateTransformedGeometry");
        global::PaintDotNet.Direct2D1.IDeviceEffectProperties GetEffectProperties(in global::PaintDotNet.Direct2D1.DeviceEffectID effectID) => throw Lack.Of("IDirect2DFactory.GetEffectProperties");
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Direct2D1.DeviceEffectID> GetRegisteredEffects() => throw Lack.Of("IDirect2DFactory.GetRegisteredEffects");
    }
    public unsafe partial interface IDirect2DResource : global::PaintDotNet.ComponentModel.IObjectRef, global::PaintDotNet.Direct2D1.IFactoryProperty
    {
    }
    public unsafe partial interface IDrawingStateBlock : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
        global::PaintDotNet.Direct2D1.DrawingStateDescription Description { get => throw Lack.Of("IDrawingStateBlock.Description"); set => throw Lack.Of("IDrawingStateBlock.Description"); }
        global::PaintDotNet.DirectWrite.ITextRenderingParameters GetTextRenderingParameters() => throw Lack.Of("IDrawingStateBlock.GetTextRenderingParameters");
        void SetTextRenderingParameters(global::PaintDotNet.DirectWrite.ITextRenderingParameters parameters) => throw Lack.Of("IDrawingStateBlock.SetTextRenderingParameters");
    }
    public unsafe partial interface IDynamicEffect : global::PaintDotNet.Direct2D1.IDynamicImage
    {
        string DisplayName { get => throw Lack.Of("IDynamicEffect.DisplayName"); }
        string Author { get => throw Lack.Of("IDynamicEffect.Author"); }
        string Category { get => throw Lack.Of("IDynamicEffect.Category"); }
        string Description { get => throw Lack.Of("IDynamicEffect.Description"); }
    }
    public unsafe partial interface IDynamicImage : global::PaintDotNet.Direct2D1.IDeviceImage
    {
        int InputCount { get => throw Lack.Of("IDynamicImage.InputCount"); set => throw Lack.Of("IDynamicImage.InputCount"); }
        int MaxInputCount { get => throw Lack.Of("IDynamicImage.MaxInputCount"); }
        int MinInputCount { get => throw Lack.Of("IDynamicImage.MinInputCount"); }
        global::PaintDotNet.Direct2D1.BufferPrecision Precision { get => throw Lack.Of("IDynamicImage.Precision"); set => throw Lack.Of("IDynamicImage.Precision"); }
        global::PaintDotNet.Direct2D1.IDeviceImage GetInput(int index) => throw Lack.Of("IDynamicImage.GetInput");
        global::PaintDotNet.Direct2D1.IDynamicImageInputInfo GetInputInfo(int index) => throw Lack.Of("IDynamicImage.GetInputInfo");
        global::PaintDotNet.Direct2D1.IDynamicImagePropertyInfo GetPropertyInfo(string propertyName) => throw Lack.Of("IDynamicImage.GetPropertyInfo");
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Direct2D1.IDynamicImagePropertyInfo> GetPropertyInfos() => throw Lack.Of("IDynamicImage.GetPropertyInfos");
        void GetValue(string propertyName, global::System.Span<byte> value) => throw Lack.Of("IDynamicImage.GetValue");
        object GetValueObject(string propertyName) => throw Lack.Of("IDynamicImage.GetValueObject");
        int GetValueSize(string propertyName) => throw Lack.Of("IDynamicImage.GetValueSize");
        void SetInput(int index, global::PaintDotNet.Direct2D1.IDeviceImage image) => throw Lack.Of("IDynamicImage.SetInput");
        void SetValue(string propertyName, global::System.ReadOnlySpan<byte> value) => throw Lack.Of("IDynamicImage.SetValue");
        void SetValueObject(string propertyName, object value) => throw Lack.Of("IDynamicImage.SetValueObject");
    }
    public unsafe partial interface IDynamicImageObjectPropertyInfo : global::PaintDotNet.Direct2D1.IDynamicImagePropertyInfo
    {
        object DefaultValue { get => throw Lack.Of("IDynamicImageObjectPropertyInfo.DefaultValue"); }
    }
    public unsafe partial interface IDynamicImageObjectPropertyInfo<T> : global::PaintDotNet.Direct2D1.IDynamicImagePropertyInfo<T>, global::PaintDotNet.Direct2D1.IDynamicImageObjectPropertyInfo
    {
        new T DefaultValue { get => throw Lack.Of("IDynamicImageObjectPropertyInfo.DefaultValue"); }
    }
    public unsafe partial interface IDynamicImagePropertyInfo<T> : global::PaintDotNet.Direct2D1.IDynamicImagePropertyInfo
    {
    }
    public unsafe partial interface IDynamicImageValuePropertyInfo : global::PaintDotNet.Direct2D1.IDynamicImagePropertyInfo
    {
        int ValueSize { get => throw Lack.Of("IDynamicImageValuePropertyInfo.ValueSize"); }
        global::System.ReadOnlySpan<byte> DefaultValue { get => throw Lack.Of("IDynamicImageValuePropertyInfo.DefaultValue"); }
        global::System.ReadOnlySpan<byte> MinValue { get => throw Lack.Of("IDynamicImageValuePropertyInfo.MinValue"); }
        global::System.ReadOnlySpan<byte> MaxValue { get => throw Lack.Of("IDynamicImageValuePropertyInfo.MaxValue"); }
    }
    public unsafe partial interface IDynamicImageValuePropertyInfo<T> : global::PaintDotNet.Direct2D1.IDynamicImagePropertyInfo<T>, global::PaintDotNet.Direct2D1.IDynamicImageValuePropertyInfo
    {
        new T DefaultValue { get => throw Lack.Of("IDynamicImageValuePropertyInfo.DefaultValue"); }
        new T? MinValue { get => throw Lack.Of("IDynamicImageValuePropertyInfo.MinValue"); }
        new T? MaxValue { get => throw Lack.Of("IDynamicImageValuePropertyInfo.MaxValue"); }
    }
    public unsafe partial interface IEllipseGeometry : global::PaintDotNet.Direct2D1.IGeometry
    {
        global::PaintDotNet.Direct2D1.Ellipse Ellipse { get => throw Lack.Of("IEllipseGeometry.Ellipse"); }
    }
    public unsafe partial interface IFactoryProperty
    {
        global::PaintDotNet.Direct2D1.IDirect2DFactory Factory { get => throw Lack.Of("IFactoryProperty.Factory"); }
    }
    public unsafe partial interface IGeometry : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
        global::PaintDotNet.Direct2D1.GeometryRelation CompareWithGeometry(global::PaintDotNet.Direct2D1.IGeometry inputGeometry, in global::PaintDotNet.Rendering.Matrix3x2Float? inputGeometryTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.CompareWithGeometry");
        float ComputeArea(in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.ComputeArea");
        float ComputeLength(in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.ComputeLength");
        global::PaintDotNet.Rendering.Point2Float ComputePointAtLength(float length, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform, float? flatteningTolerance, out global::PaintDotNet.Rendering.Vector2Float unitTangentVector) => throw Lack.Of("IGeometry.ComputePointAtLength");
        bool FillContainsPoint(global::PaintDotNet.Rendering.Point2Float point, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.FillContainsPoint");
        global::PaintDotNet.Rendering.RectFloat GetBounds(in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default) => throw Lack.Of("IGeometry.GetBounds");
        global::PaintDotNet.Rendering.RectFloat GetWidenedBounds(float strokeWidth, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.GetWidenedBounds");
        bool StrokeContainsPoint(global::PaintDotNet.Rendering.Point2Float point, float strokeWidth, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.StrokeContainsPoint");
        void CombineWithGeometry(global::PaintDotNet.Direct2D1.ISimplifiedGeometrySink geometrySink, global::PaintDotNet.Direct2D1.IGeometry inputGeometry, global::PaintDotNet.Rendering.GeometryCombineMode combineMode, in global::PaintDotNet.Rendering.Matrix3x2Float? inputGeometryTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.CombineWithGeometry");
        void Outline(global::PaintDotNet.Direct2D1.ISimplifiedGeometrySink geometrySink, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.Outline");
        void Simplify(global::PaintDotNet.Direct2D1.ISimplifiedGeometrySink geometrySink, global::PaintDotNet.Direct2D1.GeometrySimplificationOption simplificationOption = global::PaintDotNet.Direct2D1.GeometrySimplificationOption.Lines, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.Simplify");
        void Widen(global::PaintDotNet.Direct2D1.ISimplifiedGeometrySink geometrySink, float strokeWidth, global::PaintDotNet.Direct2D1.IStrokeStyle strokeStyle = null, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IGeometry.Widen");
    }
    public unsafe partial interface IGeometryGroup : global::PaintDotNet.Direct2D1.IGeometry
    {
        global::PaintDotNet.Direct2D1.FillMode FillMode { get => throw Lack.Of("IGeometryGroup.FillMode"); }
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Direct2D1.IGeometry> SourceGeometries { get => throw Lack.Of("IGeometryGroup.SourceGeometries"); }
    }
    public unsafe partial interface IGeometryRealization : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
    }
    public unsafe partial interface IGeometrySink : global::PaintDotNet.Direct2D1.ISimplifiedGeometrySink
    {
        void AddArc(in global::PaintDotNet.Direct2D1.ArcSegment arc) => throw Lack.Of("IGeometrySink.AddArc");
        void AddBezier(in global::PaintDotNet.Direct2D1.BezierSegment bezier) => throw Lack.Of("IGeometrySink.AddBezier");
        void AddLine(global::PaintDotNet.Rendering.Point2Float point) => throw Lack.Of("IGeometrySink.AddLine");
        void AddQuadraticBezier(global::PaintDotNet.Direct2D1.QuadraticBezierSegment bezier) => throw Lack.Of("IGeometrySink.AddQuadraticBezier");
        void AddQuadraticBeziers(global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.QuadraticBezierSegment> beziers) => throw Lack.Of("IGeometrySink.AddQuadraticBeziers");
    }
    public unsafe partial interface IGradientBrush : global::PaintDotNet.Direct2D1.IDeviceBrush
    {
        global::PaintDotNet.Direct2D1.IGradientStopCollection GradientStopCollection { get => throw Lack.Of("IGradientBrush.GradientStopCollection"); }
    }
    public unsafe partial interface IGradientStopCollection : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
        global::PaintDotNet.Direct2D1.GradientStopGamma ColorInterpolationGamma { get => throw Lack.Of("IGradientStopCollection.ColorInterpolationGamma"); }
        global::PaintDotNet.Direct2D1.ExtendMode ExtendMode { get => throw Lack.Of("IGradientStopCollection.ExtendMode"); }
        global::PaintDotNet.Direct2D1.DeviceColorSpace PreInterpolationSpace { get => throw Lack.Of("IGradientStopCollection.PreInterpolationSpace"); }
        global::PaintDotNet.Direct2D1.DeviceColorSpace PostInterpolationSpace { get => throw Lack.Of("IGradientStopCollection.PostInterpolationSpace"); }
        global::PaintDotNet.Direct2D1.BufferPrecision BufferPrecision { get => throw Lack.Of("IGradientStopCollection.BufferPrecision"); }
        global::PaintDotNet.Direct2D1.ColorInterpolationMode ColorInterpolationMode { get => throw Lack.Of("IGradientStopCollection.ColorInterpolationMode"); }
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Direct2D1.GradientStop> GradientStops { get => throw Lack.Of("IGradientStopCollection.GradientStops"); }
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Direct2D1.GradientStop> GammaTransformedGradientStops { get => throw Lack.Of("IGradientStopCollection.GammaTransformedGradientStops"); }
    }
    public unsafe partial interface IImageBrush : global::PaintDotNet.Direct2D1.IDeviceBrush
    {
        global::PaintDotNet.Direct2D1.ExtendMode ExtendModeX { get => throw Lack.Of("IImageBrush.ExtendModeX"); set => throw Lack.Of("IImageBrush.ExtendModeX"); }
        global::PaintDotNet.Direct2D1.ExtendMode ExtendModeY { get => throw Lack.Of("IImageBrush.ExtendModeY"); set => throw Lack.Of("IImageBrush.ExtendModeY"); }
        global::PaintDotNet.Direct2D1.InterpolationMode InterpolationMode { get => throw Lack.Of("IImageBrush.InterpolationMode"); set => throw Lack.Of("IImageBrush.InterpolationMode"); }
        global::PaintDotNet.Rendering.RectFloat SourceRectangle { get => throw Lack.Of("IImageBrush.SourceRectangle"); set => throw Lack.Of("IImageBrush.SourceRectangle"); }
        global::PaintDotNet.Direct2D1.IDeviceImage GetImage() => throw Lack.Of("IImageBrush.GetImage");
        void SetImage(global::PaintDotNet.Direct2D1.IDeviceImage image) => throw Lack.Of("IImageBrush.SetImage");
    }
    public unsafe partial interface ILinearGradientBrush : global::PaintDotNet.Direct2D1.IGradientBrush
    {
        global::PaintDotNet.Rendering.Point2Float StartPoint { get => throw Lack.Of("ILinearGradientBrush.StartPoint"); set => throw Lack.Of("ILinearGradientBrush.StartPoint"); }
        global::PaintDotNet.Rendering.Point2Float EndPoint { get => throw Lack.Of("ILinearGradientBrush.EndPoint"); set => throw Lack.Of("ILinearGradientBrush.EndPoint"); }
    }
    public unsafe partial interface ILookupTable3D : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
    }
    public unsafe partial interface ILookupTable3DFactory : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.Direct2D1.ILookupTable3D CreateLookupTable3D(global::PaintDotNet.Direct2D1.BufferPrecision precision, int extentX, int extentY, int extentZ, global::PaintDotNet.ExtentPtr<byte> data, uint rowStride, uint planeStride) => throw Lack.Of("ILookupTable3DFactory.CreateLookupTable3D");
    }
    public unsafe partial interface IPathGeometry : global::PaintDotNet.Direct2D1.IGeometry
    {
        int FigureCount { get => throw Lack.Of("IPathGeometry.FigureCount"); }
        int SegmentCount { get => throw Lack.Of("IPathGeometry.SegmentCount"); }
        global::PaintDotNet.Direct2D1.IGeometrySink Open() => throw Lack.Of("IPathGeometry.Open");
        void Stream(global::PaintDotNet.Direct2D1.IGeometrySink geometrySink) => throw Lack.Of("IPathGeometry.Stream");
        global::PaintDotNet.Direct2D1.PathPointDescription ComputePointAndSegmentAtLength(float length, int startSegment, in global::PaintDotNet.Rendering.Matrix3x2Float? worldTransform = default, float? flatteningTolerance = default) => throw Lack.Of("IPathGeometry.ComputePointAndSegmentAtLength");
    }
    public unsafe partial interface IRadialGradientBrush : global::PaintDotNet.Direct2D1.IGradientBrush
    {
        global::PaintDotNet.Rendering.Point2Float Center { get => throw Lack.Of("IRadialGradientBrush.Center"); set => throw Lack.Of("IRadialGradientBrush.Center"); }
        global::PaintDotNet.Rendering.Point2Float GradientOriginOffset { get => throw Lack.Of("IRadialGradientBrush.GradientOriginOffset"); set => throw Lack.Of("IRadialGradientBrush.GradientOriginOffset"); }
        float RadiusX { get => throw Lack.Of("IRadialGradientBrush.RadiusX"); set => throw Lack.Of("IRadialGradientBrush.RadiusX"); }
        float RadiusY { get => throw Lack.Of("IRadialGradientBrush.RadiusY"); set => throw Lack.Of("IRadialGradientBrush.RadiusY"); }
    }
    public unsafe partial interface IRectangleGeometry : global::PaintDotNet.Direct2D1.IGeometry
    {
        global::PaintDotNet.Rendering.RectFloat Rect { get => throw Lack.Of("IRectangleGeometry.Rect"); }
    }
    public unsafe partial interface IRoundedRectangleGeometry : global::PaintDotNet.Direct2D1.IGeometry
    {
        global::PaintDotNet.Direct2D1.RoundedRect RoundedRect { get => throw Lack.Of("IRoundedRectangleGeometry.RoundedRect"); }
    }
    public unsafe partial interface ISimplifiedGeometrySink : global::PaintDotNet.ComponentModel.IObjectRef
    {
        void AddBeziers(global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.BezierSegment> beziers) => throw Lack.Of("ISimplifiedGeometrySink.AddBeziers");
        void AddLines(global::System.ReadOnlySpan<global::PaintDotNet.Rendering.Point2Float> points) => throw Lack.Of("ISimplifiedGeometrySink.AddLines");
        void BeginFigure(global::PaintDotNet.Rendering.Point2Float startPoint, global::PaintDotNet.Direct2D1.FigureBegin figureBegin) => throw Lack.Of("ISimplifiedGeometrySink.BeginFigure");
        void Close() => throw Lack.Of("ISimplifiedGeometrySink.Close");
        void EndFigure(global::PaintDotNet.Direct2D1.FigureEnd figureEnd) => throw Lack.Of("ISimplifiedGeometrySink.EndFigure");
        void SetFillMode(global::PaintDotNet.Direct2D1.FillMode fillMode) => throw Lack.Of("ISimplifiedGeometrySink.SetFillMode");
        void SetSegmentOptions(global::PaintDotNet.Direct2D1.PathSegmentOptions options) => throw Lack.Of("ISimplifiedGeometrySink.SetSegmentOptions");
    }
    public unsafe partial interface ISolidColorBrush : global::PaintDotNet.Direct2D1.IDeviceBrush
    {
        global::PaintDotNet.Imaging.ColorRgba128Float Color { get => throw Lack.Of("ISolidColorBrush.Color"); set => throw Lack.Of("ISolidColorBrush.Color"); }
    }
    public unsafe partial interface IStrokeStyle : global::PaintDotNet.Direct2D1.IDirect2DResource
    {
        global::PaintDotNet.Direct2D1.CapStyle DashCap { get => throw Lack.Of("IStrokeStyle.DashCap"); }
        global::System.Collections.Generic.IReadOnlyList<float> Dashes { get => throw Lack.Of("IStrokeStyle.Dashes"); }
        float DashOffset { get => throw Lack.Of("IStrokeStyle.DashOffset"); }
        global::PaintDotNet.Direct2D1.DashStyle DashStyle { get => throw Lack.Of("IStrokeStyle.DashStyle"); }
        global::PaintDotNet.Direct2D1.CapStyle EndCap { get => throw Lack.Of("IStrokeStyle.EndCap"); }
        global::PaintDotNet.Direct2D1.LineJoin LineJoin { get => throw Lack.Of("IStrokeStyle.LineJoin"); }
        float MiterLimit { get => throw Lack.Of("IStrokeStyle.MiterLimit"); }
        global::PaintDotNet.Direct2D1.CapStyle StartCap { get => throw Lack.Of("IStrokeStyle.StartCap"); }
        global::PaintDotNet.Direct2D1.StrokeTransformType StrokeTransformType { get => throw Lack.Of("IStrokeStyle.StrokeTransformType"); }
    }
    public unsafe partial interface ITransform : global::PaintDotNet.Direct2D1.ITransformNode
    {
        void MapInputRectsToOutputRect(global::System.ReadOnlySpan<global::PaintDotNet.Rendering.RectInt32> inputRects, global::System.ReadOnlySpan<global::PaintDotNet.Rendering.RectInt32> inputOpaqueSubRects, out global::PaintDotNet.Rendering.RectInt32 outputRect, out global::PaintDotNet.Rendering.RectInt32 outputOpaqueSubRect) => throw Lack.Of("ITransform.MapInputRectsToOutputRect");
        void MapInvalidRect(int inputIndex, global::PaintDotNet.Rendering.RectInt32 invalidInputRect, out global::PaintDotNet.Rendering.RectInt32 invalidOutputRect) => throw Lack.Of("ITransform.MapInvalidRect");
        void MapOutputRectToInputRects(global::PaintDotNet.Rendering.RectInt32 outputRect, global::System.Span<global::PaintDotNet.Rendering.RectInt32> inputRects) => throw Lack.Of("ITransform.MapOutputRectToInputRects");
    }
    public unsafe partial interface ITransformedGeometry : global::PaintDotNet.Direct2D1.IGeometry
    {
        global::PaintDotNet.Direct2D1.IGeometry SourceGeometry { get => throw Lack.Of("ITransformedGeometry.SourceGeometry"); }
        global::PaintDotNet.Rendering.Matrix3x2Float Transform { get => throw Lack.Of("ITransformedGeometry.Transform"); }
    }
    public unsafe partial interface ITransformGraph : global::PaintDotNet.ComponentModel.IObjectRef
    {
        int InputCount { get => throw Lack.Of("ITransformGraph.InputCount"); }
        void SetSingleTransformNode(global::PaintDotNet.Direct2D1.ITransformNode node) => throw Lack.Of("ITransformGraph.SetSingleTransformNode");
        void AddNode(global::PaintDotNet.Direct2D1.ITransformNode node) => throw Lack.Of("ITransformGraph.AddNode");
        void RemoveNode(global::PaintDotNet.Direct2D1.ITransformNode node) => throw Lack.Of("ITransformGraph.RemoveNode");
        void SetOutputNode(global::PaintDotNet.Direct2D1.ITransformNode node) => throw Lack.Of("ITransformGraph.SetOutputNode");
        void ConnectNode(global::PaintDotNet.Direct2D1.ITransformNode fromNode, global::PaintDotNet.Direct2D1.ITransformNode toNode, int toNodeInputIndex) => throw Lack.Of("ITransformGraph.ConnectNode");
        void ConnectToEffectInput(int toEffectInputIndex, global::PaintDotNet.Direct2D1.ITransformNode node, int toNodeInputIndex) => throw Lack.Of("ITransformGraph.ConnectToEffectInput");
        void Clear() => throw Lack.Of("ITransformGraph.Clear");
        void SetPassthroughGraph(int effectInputIndex) => throw Lack.Of("ITransformGraph.SetPassthroughGraph");
    }
    public unsafe partial interface ITransformNode : global::PaintDotNet.ComponentModel.IObjectRef
    {
        int InputCount { get => throw Lack.Of("ITransformNode.InputCount"); }
    }
    public static partial class Direct2D1ObjectRefExtensions
    {
        public static global::PaintDotNet.Direct2D1.IBitmapBrush CreateRef(this global::PaintDotNet.Direct2D1.IBitmapBrush it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ICommandList CreateRef(this global::PaintDotNet.Direct2D1.ICommandList it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ICompatibleDeviceContext CreateRef(this global::PaintDotNet.Direct2D1.ICompatibleDeviceContext it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceBitmap CreateRef(this global::PaintDotNet.Direct2D1.IDeviceBitmap it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceBrush CreateRef(this global::PaintDotNet.Direct2D1.IDeviceBrush it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceColorContext CreateRef(this global::PaintDotNet.Direct2D1.IDeviceColorContext it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceColorContextFactory CreateRef(this global::PaintDotNet.Direct2D1.IDeviceColorContextFactory it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceContext CreateRef(this global::PaintDotNet.Direct2D1.IDeviceContext it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceEffect CreateRef(this global::PaintDotNet.Direct2D1.IDeviceEffect it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceEffectContext CreateRef(this global::PaintDotNet.Direct2D1.IDeviceEffectContext it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceEffectFactory CreateRef(this global::PaintDotNet.Direct2D1.IDeviceEffectFactory it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceEffectImpl CreateRef(this global::PaintDotNet.Direct2D1.IDeviceEffectImpl it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceEffectProperties CreateRef(this global::PaintDotNet.Direct2D1.IDeviceEffectProperties it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceImage CreateRef(this global::PaintDotNet.Direct2D1.IDeviceImage it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDeviceLayer CreateRef(this global::PaintDotNet.Direct2D1.IDeviceLayer it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDirect2DFactory CreateRef(this global::PaintDotNet.Direct2D1.IDirect2DFactory it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDirect2DResource CreateRef(this global::PaintDotNet.Direct2D1.IDirect2DResource it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDrawingStateBlock CreateRef(this global::PaintDotNet.Direct2D1.IDrawingStateBlock it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IEllipseGeometry CreateRef(this global::PaintDotNet.Direct2D1.IEllipseGeometry it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IGeometry CreateRef(this global::PaintDotNet.Direct2D1.IGeometry it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IGeometryGroup CreateRef(this global::PaintDotNet.Direct2D1.IGeometryGroup it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IGeometryRealization CreateRef(this global::PaintDotNet.Direct2D1.IGeometryRealization it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IGeometrySink CreateRef(this global::PaintDotNet.Direct2D1.IGeometrySink it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IGradientBrush CreateRef(this global::PaintDotNet.Direct2D1.IGradientBrush it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IGradientStopCollection CreateRef(this global::PaintDotNet.Direct2D1.IGradientStopCollection it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IImageBrush CreateRef(this global::PaintDotNet.Direct2D1.IImageBrush it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ILinearGradientBrush CreateRef(this global::PaintDotNet.Direct2D1.ILinearGradientBrush it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ILookupTable3D CreateRef(this global::PaintDotNet.Direct2D1.ILookupTable3D it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ILookupTable3DFactory CreateRef(this global::PaintDotNet.Direct2D1.ILookupTable3DFactory it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IPathGeometry CreateRef(this global::PaintDotNet.Direct2D1.IPathGeometry it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IRadialGradientBrush CreateRef(this global::PaintDotNet.Direct2D1.IRadialGradientBrush it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IRectangleGeometry CreateRef(this global::PaintDotNet.Direct2D1.IRectangleGeometry it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IRoundedRectangleGeometry CreateRef(this global::PaintDotNet.Direct2D1.IRoundedRectangleGeometry it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ISimplifiedGeometrySink CreateRef(this global::PaintDotNet.Direct2D1.ISimplifiedGeometrySink it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ISolidColorBrush CreateRef(this global::PaintDotNet.Direct2D1.ISolidColorBrush it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IStrokeStyle CreateRef(this global::PaintDotNet.Direct2D1.IStrokeStyle it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ITransform CreateRef(this global::PaintDotNet.Direct2D1.ITransform it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ITransformedGeometry CreateRef(this global::PaintDotNet.Direct2D1.ITransformedGeometry it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ITransformGraph CreateRef(this global::PaintDotNet.Direct2D1.ITransformGraph it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.ITransformNode CreateRef(this global::PaintDotNet.Direct2D1.ITransformNode it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
    }
    public static partial class Direct2D1ObjectRefExtensions
    {
    }
    public static partial class Direct2D1ObjectRefExtensions
    {
        public static global::PaintDotNet.Direct2D1.IBitmapImage CreateRef(this global::PaintDotNet.Direct2D1.IBitmapImage it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IBufferedImage CreateRef(this global::PaintDotNet.Direct2D1.IBufferedImage it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDynamicEffect CreateRef(this global::PaintDotNet.Direct2D1.IDynamicEffect it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Direct2D1.IDynamicImage CreateRef(this global::PaintDotNet.Direct2D1.IDynamicImage it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
    }
    public static partial class Direct2D1ObjectRefExtensions
    {
    }
    public static class DeviceEffectIDs
    {
        public static DeviceEffectID AffineTransform2D { get; } = new(new Guid(0x6AA97485, 0x6354, 0x4cfc, 0x90, 0x8C, 0xE4, 0xA7, 0x4F, 0x62, 0xC9, 0x6C));
        public static DeviceEffectID ArithmeticComposite { get; } = new(new Guid(0xfc151437, 0x049a, 0x4784, 0xa2, 0x4a, 0xf1, 0xc4, 0xda, 0xf2, 0x09, 0x87));
        public static DeviceEffectID Atlas { get; } = new(new Guid(0x913e2be4, 0xfdcf, 0x4fe2, 0xa5, 0xf0, 0x24, 0x54, 0xf1, 0x4f, 0xf4, 0x8));
        public static DeviceEffectID BitmapSource { get; } = new(new Guid(0x5fb6c24d, 0xc6dd, 0x4231, 0x94, 0x4,  0x50, 0xf4, 0xd5, 0xc3, 0x25, 0x2d));
        public static DeviceEffectID Blend { get; } = new(new Guid(0x81c5b77b, 0x13f8, 0x4cdd, 0xad, 0x20, 0xc8, 0x90, 0x54, 0x7a, 0xc6, 0x5d));
        public static DeviceEffectID Border { get; } = new(new Guid(0x2A2D49C0, 0x4ACF, 0x43c7, 0x8C, 0x6A, 0x7C, 0x4A, 0x27, 0x87, 0x4D, 0x27));
        public static DeviceEffectID Brightness { get; } = new(new Guid(0x8cea8d1e, 0x77b0, 0x4986, 0xb3, 0xb9, 0x2f, 0x0c, 0x0e, 0xae, 0x78, 0x87));
        public static DeviceEffectID ColorManagement { get; } = new(new Guid(0x1A28524C, 0xFDD6, 0x4AA4, 0xAE, 0x8F, 0x83, 0x7E, 0xB8, 0x26, 0x7B, 0x37));
        public static DeviceEffectID ColorMatrix { get; } = new(new Guid(0x921F03D6, 0x641C, 0x47DF, 0x85, 0x2D, 0xB4, 0xBB, 0x61, 0x53, 0xAE, 0x11));
        public static DeviceEffectID Composite { get; } = new(new Guid(0x48fc9f51, 0xf6ac, 0x48f1, 0x8b, 0x58, 0x3b, 0x28, 0xac, 0x46, 0xf7, 0x6d));
        public static DeviceEffectID ConvolveMatrix { get; } = new(new Guid(0x407f8c08, 0x5533, 0x4331, 0xa3, 0x41, 0x23, 0xcc, 0x38, 0x77, 0x84, 0x3e));
        public static DeviceEffectID Crop { get; } = new(new Guid(0xE23F7110, 0x0E9A, 0x4324, 0xAF, 0x47, 0x6A, 0x2C, 0x0C, 0x46, 0xF3, 0x5B));
        public static DeviceEffectID DirectionalBlur { get; } = new(new Guid(0x174319a6, 0x58e9, 0x49b2, 0xbb, 0x63, 0xca, 0xf2, 0xc8, 0x11, 0xa3, 0xdb));
        public static DeviceEffectID DiscreteTransfer { get; } = new(new Guid(0x90866fcd, 0x488e, 0x454b, 0xaf, 0x06, 0xe5, 0x04, 0x1b, 0x66, 0xc3, 0x6c));
        public static DeviceEffectID DisplacementMap { get; } = new(new Guid(0xedc48364, 0x417,  0x4111, 0x94, 0x50, 0x43, 0x84, 0x5f, 0xa9, 0xf8, 0x90));
        public static DeviceEffectID DistantDiffuse { get; } = new(new Guid(0x3e7efd62, 0xa32d, 0x46d4, 0xa8, 0x3c, 0x52, 0x78, 0x88, 0x9a, 0xc9, 0x54));
        public static DeviceEffectID DistantSpecular { get; } = new(new Guid(0x428c1ee5, 0x77b8, 0x4450, 0x8a, 0xb5, 0x72, 0x21, 0x9c, 0x21, 0xab, 0xda));
        public static DeviceEffectID DpiCompensation { get; } = new(new Guid(0x6c26c5c7, 0x34e0, 0x46fc, 0x9c, 0xfd, 0xe5, 0x82, 0x37, 0x6,  0xe2, 0x28));
        public static DeviceEffectID Flood { get; } = new(new Guid(0x61c23c20, 0xae69, 0x4d8e, 0x94, 0xcf, 0x50, 0x07, 0x8d, 0xf6, 0x38, 0xf2));
        public static DeviceEffectID GammaTransfer { get; } = new(new Guid(0x409444c4, 0xc419, 0x41a0, 0xb0, 0xc1, 0x8c, 0xd0, 0xc0, 0xa1, 0x8e, 0x42));
        public static DeviceEffectID GaussianBlur { get; } = new(new Guid(0x1feb6d69, 0x2fe6, 0x4ac9, 0x8c, 0x58, 0x1d, 0x7f, 0x93, 0xe7, 0xa6, 0xa5));
        public static DeviceEffectID Histogram { get; } = new(new Guid(0x881db7d0, 0xf7ee, 0x4d4d, 0xa6, 0xd2, 0x46, 0x97, 0xac, 0xc6, 0x6e, 0xe8));
        public static DeviceEffectID HueRotation { get; } = new(new Guid(0x0f4458ec, 0x4b32, 0x491b, 0x9e, 0x85, 0xbd, 0x73, 0xf4, 0x4d, 0x3e, 0xb6));
        public static DeviceEffectID LinearTransfer { get; } = new(new Guid(0xad47c8fd, 0x63ef, 0x4acc, 0x9b, 0x51, 0x67, 0x97, 0x9c, 0x03, 0x6c, 0x06));
        public static DeviceEffectID LuminanceToAlpha { get; } = new(new Guid(0x41251ab7, 0x0beb, 0x46f8, 0x9d, 0xa7, 0x59, 0xe9, 0x3f, 0xcc, 0xe5, 0xde));
        public static DeviceEffectID Morphology { get; } = new(new Guid(0xeae6c40d, 0x626a, 0x4c2d, 0xbf, 0xcb, 0x39, 0x10, 0x01, 0xab, 0xe2, 0x02));
        public static DeviceEffectID OpacityMetadata { get; } = new(new Guid(0x6c53006a, 0x4450, 0x4199, 0xaa, 0x5b, 0xad, 0x16, 0x56, 0xfe, 0xce, 0x5e));
        public static DeviceEffectID PerspectiveTransform3D { get; } = new(new Guid(0xC2844D0B, 0x3D86, 0x46e7, 0x85, 0xBA, 0x52, 0x6C, 0x92, 0x40, 0xF3, 0xFB));
        public static DeviceEffectID PointDiffuse { get; } = new(new Guid(0xb9e303c3, 0xc08c, 0x4f91, 0x8b, 0x7b, 0x38, 0x65, 0x6b, 0xc4, 0x8c, 0x20));
        public static DeviceEffectID PointSpecular { get; } = new(new Guid(0x09c3ca26, 0x3ae2, 0x4f09, 0x9e, 0xbc, 0xed, 0x38, 0x65, 0xd5, 0x3f, 0x22));
        public static DeviceEffectID Premultiply { get; } = new(new Guid(0x06eab419, 0xdeed, 0x4018, 0x80, 0xd2, 0x3e, 0x1d, 0x47, 0x1a, 0xde, 0xb2));
        public static DeviceEffectID Saturation { get; } = new(new Guid(0x5cb2d9cf, 0x327d, 0x459f, 0xa0, 0xce, 0x40, 0xc0, 0xb2, 0x08, 0x6b, 0xf7));
        public static DeviceEffectID Scale { get; } = new(new Guid(0x9daf9369, 0x3846, 0x4d0e, 0xa4, 0x4e, 0xc,  0x60, 0x79, 0x34, 0xa5, 0xd7));
        public static DeviceEffectID Shadow { get; } = new(new Guid(0xC67EA361, 0x1863, 0x4e69, 0x89, 0xDB, 0x69, 0x5D, 0x3E, 0x9A, 0x5B, 0x6B));
        public static DeviceEffectID SpotDiffuse { get; } = new(new Guid(0x818a1105, 0x7932, 0x44f4, 0xaa, 0x86, 0x08, 0xae, 0x7b, 0x2f, 0x2c, 0x93));
        public static DeviceEffectID SpotSpecular { get; } = new(new Guid(0xedae421e, 0x7654, 0x4a37, 0x9d, 0xb8, 0x71, 0xac, 0xc1, 0xbe, 0xb3, 0xc1));
        public static DeviceEffectID TableTransfer { get; } = new(new Guid(0x5bf818c3, 0x5e43, 0x48cb, 0xb6, 0x31, 0x86, 0x83, 0x96, 0xd6, 0xa1, 0xd4));
        public static DeviceEffectID Tile { get; } = new(new Guid(0xB0784138, 0x3B76, 0x4bc5, 0xB1, 0x3B, 0x0F, 0xA2, 0xAD, 0x02, 0x65, 0x9F));
        public static DeviceEffectID Transform3D { get; } = new(new Guid(0xe8467b04, 0xec61, 0x4b8a, 0xb5, 0xde, 0xd4, 0xd7, 0x3d, 0xeb, 0xea, 0x5a));
        public static DeviceEffectID Turbulence { get; } = new(new Guid(0xCF2BB6AE, 0x889A, 0x4ad7, 0xBA, 0x29, 0xA2, 0xFD, 0x73, 0x2C, 0x9F, 0xC9));
        public static DeviceEffectID UnPremultiply { get; } = new(new Guid(0xfb9ac489, 0xad8d, 0x41ed, 0x99, 0x99, 0xbb, 0x63, 0x47, 0xd1, 0x10, 0xf7));
        public static DeviceEffectID YCbCr { get; } = new(new Guid(0x99503cc1, 0x66c7, 0x45c9, 0xa8, 0x75, 0x8a, 0xd8, 0xa7, 0x91, 0x44, 0x01));
        public static DeviceEffectID ChromaKey { get; } = new(new Guid(0x74C01F5B, 0x2A0D, 0x408C, 0x88, 0xE2, 0xC7, 0xA3, 0xC7, 0x19, 0x77, 0x42));
        public static DeviceEffectID Contrast { get; } = new(new Guid(0xb648a78a, 0x0ed5, 0x4f80, 0xa9, 0x4a, 0x8e, 0x82, 0x5a, 0xca, 0x6b, 0x77));
        public static DeviceEffectID EdgeDetection { get; } = new(new Guid(0xEFF583CA, 0xCB07, 0x4AA9, 0xAC, 0x5D, 0x2C, 0xC4, 0x4C, 0x76, 0x46, 0x0F));
        public static DeviceEffectID Emboss { get; } = new(new Guid(0xb1c5eb2b, 0x0348, 0x43f0, 0x81, 0x07, 0x49, 0x57, 0xca, 0xcb, 0xa2, 0xae));
        public static DeviceEffectID Exposure { get; } = new(new Guid(0xb56c8cfa, 0xf634, 0x41ee, 0xbe, 0xe0, 0xff, 0xa6, 0x17, 0x10, 0x60, 0x04));
        public static DeviceEffectID Grayscale { get; } = new(new Guid(0x36DDE0EB, 0x3725, 0x42E0, 0x83, 0x6D, 0x52, 0xFB, 0x20, 0xAE, 0xE6, 0x44));
        public static DeviceEffectID HighlightsAndShadows { get; } = new(new Guid(0xCADC8384, 0x323F, 0x4C7E, 0xA3, 0x61, 0x2E, 0x2B, 0x24, 0xDF, 0x6E, 0xE4));
        public static DeviceEffectID HueToRgb { get; } = new(new Guid(0x7b78a6bd, 0x0141, 0x4def, 0x8a, 0x52, 0x63, 0x56, 0xee, 0x0c, 0xbd, 0xd5));
        public static DeviceEffectID Invert { get; } = new(new Guid(0xe0c3784d, 0xcb39, 0x4e84, 0xb6, 0xfd, 0x6b, 0x72, 0xf0, 0x81, 0x02, 0x63));
        public static DeviceEffectID LookupTable3D { get; } = new(new Guid(0x349E0EDA, 0x0088, 0x4A79, 0x9C, 0xA3, 0xC7, 0xE3, 0x00, 0x20, 0x20, 0x20));
        public static DeviceEffectID Posterize { get; } = new(new Guid(0x2188945e, 0x33a3, 0x4366, 0xb7, 0xbc, 0x08, 0x6b, 0xd0, 0x2d, 0x08, 0x84));
        public static DeviceEffectID RgbToHue { get; } = new(new Guid(0x23f3e5ec, 0x91e8, 0x4d3d, 0xad, 0x0a, 0xaf, 0xad, 0xc1, 0x00, 0x4a, 0xa1));
        public static DeviceEffectID Sepia { get; } = new(new Guid(0x3a1af410, 0x5f1d, 0x4dbe, 0x84, 0xdf, 0x91, 0x5d, 0xa7, 0x9b, 0x71, 0x53));
        public static DeviceEffectID Sharpen { get; } = new(new Guid(0xC9B887CB, 0xC5FF, 0x4DC5, 0x97, 0x79, 0x27, 0x3D, 0xCF, 0x41, 0x7C, 0x7D));
        public static DeviceEffectID Straighten { get; } = new(new Guid(0x4da47b12, 0x79a3, 0x4fb0, 0x82, 0x37, 0xbb, 0xc3, 0xb2, 0xa4, 0xde, 0x08));
        public static DeviceEffectID TemperatureAndTint { get; } = new(new Guid(0x89176087, 0x8AF9, 0x4A08, 0xAE, 0xB1, 0x89, 0x5F, 0x38, 0xDB, 0x17, 0x66));
        public static DeviceEffectID Vignette { get; } = new(new Guid(0xc00c40be, 0x5e67, 0x4ca3, 0x95, 0xb4, 0xf4, 0xb0, 0x2c, 0x11, 0x51, 0x35));
        public static DeviceEffectID AlphaMask { get; } = new(new Guid(0xc80ecff0, 0x3fd5, 0x4f05, 0x83, 0x28, 0xc5, 0xd1, 0x72, 0x4b, 0x4f, 0x0a));
        public static DeviceEffectID CrossFade { get; } = new(new Guid(0x12f575e8, 0x4db1, 0x485f, 0x9a, 0x84, 0x03, 0xa0, 0x7d, 0xd3, 0x82, 0x9f));
        public static DeviceEffectID Opacity { get; } = new(new Guid(0x811d79a4, 0xde28, 0x4454, 0x80, 0x94, 0xc6, 0x46, 0x85, 0xf8, 0xbd, 0x4c));
        public static DeviceEffectID Tint { get; } = new(new Guid(0x36312b17, 0xf7dd, 0x4014, 0x91, 0x5d, 0xff, 0xca, 0x76, 0x8c, 0xf2, 0x11));
        public static DeviceEffectID HdrToneMap { get; } = new(new Guid(0x7b0b748d, 0x4610, 0x4486, 0xa9, 0x0c, 0x99, 0x9d, 0x9a, 0x2e, 0x2b, 0x11));
        public static DeviceEffectID WhiteLevelAdjustment { get; } = new(new Guid(0x44a1cadb, 0x6cdd, 0x4818, 0x8f, 0xf4, 0x26, 0xc1, 0xcf, 0xe9, 0x5b, 0xdb));
    }
}

namespace PaintDotNet.Direct2D1.Effects
{
    public enum AlphaMaskAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum BlendAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum BlendMode2 { Additive = 0, Reflect = 1, Glow = 2, Negation = 3, Min = 4, Max = 5, XorInt8 = 6, XorInt16 = 7 }
    public enum BokehBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum BokehBlurEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum BokehBlurMapAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum BokehBlurMapEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum BorderEdgeMode2 { Clamp = 0, Wrap = 1, Mirror = 2, Transparent = 3 }
    public enum ClampAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum ConvertAlphaMode { Premultiply = 1, UnPremultiply = 2, Passthrough = 3 }
    public enum ConvertGammaAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum ConvertGammaMode { SrgbToLinear = 0, LinearToSrgb = 1, CustomExponent = 2, InverseCustomExponent = 3, Passthrough = 4 }
    public enum CroppedFloodAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum FloodAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum GammaTransferAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum GaussianBlurAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum GaussianBlurMapAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum GaussianBlurMapOptimization { Speed = 0, Balanced = 1, Quality = 2, HighQuality = 3 }
    public enum GaussianBlurOptimization2 { Speed = 0, Balanced = 1, Quality = 2, HighQuality = 3 }
    public enum GrayscaleAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum GrayscaleInputGamma2 { Linear = 0, Srgb = 1 }
    public enum HistogramAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum HlslBinaryFunction { Atan2 = 0, Fmod = 1, Ldexp = 2, Max = 3, Min = 4, Pow = 5, Reflect = 6, Step = 7, Distance = 8, Dot = 9, Cross = 10 }
    public enum HlslBinaryOperator { Add = 0, Subtract = 1, Multiply = 2, Divide = 3, Modulus = 4, AddAsInt = 5, SubtractAsInt = 6, MultiplyAsInt = 7, DivideAsInt = 8, ModulusAsInt = 9, BitwiseAnd = 10, BitwiseOr = 11, BitwiseXor = 12 }
    public enum HlslEffectParameter { Input = 0, Value = 1 }
    public enum HlslTernaryFunction { Clamp = 0, Lerp = 1, SmoothStep = 2, Mad = 3, FaceForward = 4 }
    public enum HlslUnaryFunction { Abs = 0, Acos = 1, Asin = 2, Atan = 3, Ceil = 4, Cos = 5, Cosh = 6, Degrees = 7, DerivativeOfDx = 8, DerivativeOfDxHighPrecision = 9, DerivativeOfDxLowPrecision = 10, DerivativeOfDy = 11, DerivativeOfDyHighPrecision = 12, DerivativeOfDyLowPrecision = 13, Exp = 14, Exp2 = 15, Floor = 16, Frac = 17, Fwidth = 18, Log = 19, Log2 = 20, Log10 = 21, Normalize = 22, Radians = 23, Rcp = 24, Round = 25, Rsqrt = 26, Saturate = 27, Sign = 28, Sin = 29, Sinh = 30, Sqrt = 31, Tan = 32, Tanh = 33, Trunc = 34, Length = 35, FrexpMantissaPortion = 36, FrexpExponentPortion = 37, ModfIntegerPortion = 38, ModfFractionalPortion = 39 }
    public enum HlslUnaryOperator { Negate = 0, NegateAsInt = 1, BitwiseNot = 2, CastFloatToInt = 3, CastFloatToUInt = 4, CastIntToFloat = 5, CastIntToUInt = 6, CastUIntToFloat = 7, CastUIntToInt = 8 }
    public enum InputSwizzleAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum InvertAlphaAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum InvertAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum LinearToSrgbAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum LuminosityTableTransferAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum MedianBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum MedianBlurDynamicRange { Auto = 0, Fast = 1, Accurate = 2 }
    public enum MedianBlurEdgeMode { Clamp = 0, Wrap = 1, Mirror = 2, Transparent = 3 }
    public enum MixAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum MixMode { CompositeSourceOver = 0, CompositeDestinationOver = 1, CompositeSourceIn = 2, CompositeDestinationIn = 3, CompositeSourceOut = 4, CompositeDestinationOut = 5, CompositeSourceAtop = 6, CompositeDestinationAtop = 7, CompositeXor = 8, CompositePlus = 9, CompositeSourceCopy = 10, CompositeBoundedSourceCopy = 11, CompositeMaskInvert = 12, BlendMultiply = 1000, BlendScreen = 1001, BlendDarken = 1002, BlendLighten = 1003, BlendDissolve = 1004, BlendColorBurn = 1005, BlendLinearBurn = 1006, BlendDarkerColor = 1007, BlendLighterColor = 1008, BlendColorDodge = 1009, BlendLinearDodge = 1010, BlendOverlay = 1011, BlendSoftLight = 1012, BlendHardLight = 1013, BlendVividLight = 1014, BlendLinearLight = 1015, BlendPinLight = 1016, BlendHardMix = 1017, BlendDifference = 1018, BlendExclusion = 1019, BlendHue = 1020, BlendSaturation = 1021, BlendColor = 1022, BlendLuminosity = 1023, BlendSubtract = 1024, BlendDivision = 1025, Blend2Additive = 2000, Blend2Reflect = 2001, Blend2Glow = 2002, Blend2Negation = 2003, Blend2Min = 2004, Blend2Max = 2005, Blend2XorInt8 = 2006, Blend2XorInt16 = 2007, AlphaMask = 3000 }
    public enum PackFloat32Mode { Floor = 0, Ceiling = 1 }
    public enum PixelSwizzle { RRRR = 0, XXXX = 0, GRRR = 1, YXXX = 1, BRRR = 2, ZXXX = 2, ARRR = 3, WXXX = 3, RGRR = 4, XYXX = 4, GGRR = 5, YYXX = 5, BGRR = 6, ZYXX = 6, AGRR = 7, WYXX = 7, RBRR = 8, XZXX = 8, GBRR = 9, YZXX = 9, BBRR = 10, ZZXX = 10, ABRR = 11, WZXX = 11, RARR = 12, XWXX = 12, GARR = 13, YWXX = 13, BARR = 14, ZWXX = 14, AARR = 15, WWXX = 15, RRGR = 16, XXYX = 16, GRGR = 17, YXYX = 17, BRGR = 18, ZXYX = 18, ARGR = 19, WXYX = 19, RGGR = 20, XYYX = 20, GGGR = 21, YYYX = 21, BGGR = 22, ZYYX = 22, AGGR = 23, WYYX = 23, RBGR = 24, XZYX = 24, GBGR = 25, YZYX = 25, BBGR = 26, ZZYX = 26, ABGR = 27, WZYX = 27, RAGR = 28, XWYX = 28, GAGR = 29, YWYX = 29, BAGR = 30, ZWYX = 30, AAGR = 31, WWYX = 31, RRBR = 32, XXZX = 32, GRBR = 33, YXZX = 33, BRBR = 34, ZXZX = 34, ARBR = 35, WXZX = 35, RGBR = 36, XYZX = 36, GGBR = 37, YYZX = 37, BGBR = 38, ZYZX = 38, AGBR = 39, WYZX = 39, RBBR = 40, XZZX = 40, GBBR = 41, YZZX = 41, BBBR = 42, ZZZX = 42, ABBR = 43, WZZX = 43, RABR = 44, XWZX = 44, GABR = 45, YWZX = 45, BABR = 46, ZWZX = 46, AABR = 47, WWZX = 47, RRAR = 48, XXWX = 48, GRAR = 49, YXWX = 49, BRAR = 50, ZXWX = 50, ARAR = 51, WXWX = 51, RGAR = 52, XYWX = 52, GGAR = 53, YYWX = 53, BGAR = 54, ZYWX = 54, AGAR = 55, WYWX = 55, RBAR = 56, XZWX = 56, GBAR = 57, YZWX = 57, BBAR = 58, ZZWX = 58, ABAR = 59, WZWX = 59, RAAR = 60, XWWX = 60, GAAR = 61, YWWX = 61, BAAR = 62, ZWWX = 62, AAAR = 63, WWWX = 63, RRRG = 64, XXXY = 64, GRRG = 65, YXXY = 65, BRRG = 66, ZXXY = 66, ARRG = 67, WXXY = 67, RGRG = 68, XYXY = 68, GGRG = 69, YYXY = 69, BGRG = 70, ZYXY = 70, AGRG = 71, WYXY = 71, RBRG = 72, XZXY = 72, GBRG = 73, YZXY = 73, BBRG = 74, ZZXY = 74, ABRG = 75, WZXY = 75, RARG = 76, XWXY = 76, GARG = 77, YWXY = 77, BARG = 78, ZWXY = 78, AARG = 79, WWXY = 79, RRGG = 80, XXYY = 80, GRGG = 81, YXYY = 81, BRGG = 82, ZXYY = 82, ARGG = 83, WXYY = 83, RGGG = 84, XYYY = 84, GGGG = 85, YYYY = 85, BGGG = 86, ZYYY = 86, AGGG = 87, WYYY = 87, RBGG = 88, XZYY = 88, GBGG = 89, YZYY = 89, BBGG = 90, ZZYY = 90, ABGG = 91, WZYY = 91, RAGG = 92, XWYY = 92, GAGG = 93, YWYY = 93, BAGG = 94, ZWYY = 94, AAGG = 95, WWYY = 95, RRBG = 96, XXZY = 96, GRBG = 97, YXZY = 97, BRBG = 98, ZXZY = 98, ARBG = 99, WXZY = 99, RGBG = 100, XYZY = 100, GGBG = 101, YYZY = 101, BGBG = 102, ZYZY = 102, AGBG = 103, WYZY = 103, RBBG = 104, XZZY = 104, GBBG = 105, YZZY = 105, BBBG = 106, ZZZY = 106, ABBG = 107, WZZY = 107, RABG = 108, XWZY = 108, GABG = 109, YWZY = 109, BABG = 110, ZWZY = 110, AABG = 111, WWZY = 111, RRAG = 112, XXWY = 112, GRAG = 113, YXWY = 113, BRAG = 114, ZXWY = 114, ARAG = 115, WXWY = 115, RGAG = 116, XYWY = 116, GGAG = 117, YYWY = 117, BGAG = 118, ZYWY = 118, AGAG = 119, WYWY = 119, RBAG = 120, XZWY = 120, GBAG = 121, YZWY = 121, BBAG = 122, ZZWY = 122, ABAG = 123, WZWY = 123, RAAG = 124, XWWY = 124, GAAG = 125, YWWY = 125, BAAG = 126, ZWWY = 126, AAAG = 127, WWWY = 127, RRRB = 128, XXXZ = 128, GRRB = 129, YXXZ = 129, BRRB = 130, ZXXZ = 130, ARRB = 131, WXXZ = 131, RGRB = 132, XYXZ = 132, GGRB = 133, YYXZ = 133, BGRB = 134, ZYXZ = 134, AGRB = 135, WYXZ = 135, RBRB = 136, XZXZ = 136, GBRB = 137, YZXZ = 137, BBRB = 138, ZZXZ = 138, ABRB = 139, WZXZ = 139, RARB = 140, XWXZ = 140, GARB = 141, YWXZ = 141, BARB = 142, ZWXZ = 142, AARB = 143, WWXZ = 143, RRGB = 144, XXYZ = 144, GRGB = 145, YXYZ = 145, BRGB = 146, ZXYZ = 146, ARGB = 147, WXYZ = 147, RGGB = 148, XYYZ = 148, GGGB = 149, YYYZ = 149, BGGB = 150, ZYYZ = 150, AGGB = 151, WYYZ = 151, RBGB = 152, XZYZ = 152, GBGB = 153, YZYZ = 153, BBGB = 154, ZZYZ = 154, ABGB = 155, WZYZ = 155, RAGB = 156, XWYZ = 156, GAGB = 157, YWYZ = 157, BAGB = 158, ZWYZ = 158, AAGB = 159, WWYZ = 159, RRBB = 160, XXZZ = 160, GRBB = 161, YXZZ = 161, BRBB = 162, ZXZZ = 162, ARBB = 163, WXZZ = 163, RGBB = 164, XYZZ = 164, GGBB = 165, YYZZ = 165, BGBB = 166, ZYZZ = 166, AGBB = 167, WYZZ = 167, RBBB = 168, XZZZ = 168, GBBB = 169, YZZZ = 169, BBBB = 170, ZZZZ = 170, ABBB = 171, WZZZ = 171, RABB = 172, XWZZ = 172, GABB = 173, YWZZ = 173, BABB = 174, ZWZZ = 174, AABB = 175, WWZZ = 175, RRAB = 176, XXWZ = 176, GRAB = 177, YXWZ = 177, BRAB = 178, ZXWZ = 178, ARAB = 179, WXWZ = 179, RGAB = 180, XYWZ = 180, GGAB = 181, YYWZ = 181, BGAB = 182, ZYWZ = 182, AGAB = 183, WYWZ = 183, RBAB = 184, XZWZ = 184, GBAB = 185, YZWZ = 185, BBAB = 186, ZZWZ = 186, ABAB = 187, WZWZ = 187, RAAB = 188, XWWZ = 188, GAAB = 189, YWWZ = 189, BAAB = 190, ZWWZ = 190, AAAB = 191, WWWZ = 191, RRRA = 192, XXXW = 192, GRRA = 193, YXXW = 193, BRRA = 194, ZXXW = 194, ARRA = 195, WXXW = 195, RGRA = 196, XYXW = 196, GGRA = 197, YYXW = 197, BGRA = 198, ZYXW = 198, AGRA = 199, WYXW = 199, RBRA = 200, XZXW = 200, GBRA = 201, YZXW = 201, BBRA = 202, ZZXW = 202, ABRA = 203, WZXW = 203, RARA = 204, XWXW = 204, GARA = 205, YWXW = 205, BARA = 206, ZWXW = 206, AARA = 207, WWXW = 207, RRGA = 208, XXYW = 208, GRGA = 209, YXYW = 209, BRGA = 210, ZXYW = 210, ARGA = 211, WXYW = 211, RGGA = 212, XYYW = 212, GGGA = 213, YYYW = 213, BGGA = 214, ZYYW = 214, AGGA = 215, WYYW = 215, RBGA = 216, XZYW = 216, GBGA = 217, YZYW = 217, BBGA = 218, ZZYW = 218, ABGA = 219, WZYW = 219, RAGA = 220, XWYW = 220, GAGA = 221, YWYW = 221, BAGA = 222, ZWYW = 222, AAGA = 223, WWYW = 223, RRBA = 224, XXZW = 224, GRBA = 225, YXZW = 225, BRBA = 226, ZXZW = 226, ARBA = 227, WXZW = 227, RGBA = 228, XYZW = 228, GGBA = 229, YYZW = 229, BGBA = 230, ZYZW = 230, AGBA = 231, WYZW = 231, RBBA = 232, XZZW = 232, GBBA = 233, YZZW = 233, BBBA = 234, ZZZW = 234, ABBA = 235, WZZW = 235, RABA = 236, XWZW = 236, GABA = 237, YWZW = 237, BABA = 238, ZWZW = 238, AABA = 239, WWZW = 239, RRAA = 240, XXWW = 240, GRAA = 241, YXWW = 241, BRAA = 242, ZXWW = 242, ARAA = 243, WXWW = 243, RGAA = 244, XYWW = 244, GGAA = 245, YYWW = 245, BGAA = 246, ZYWW = 246, AGAA = 247, WYWW = 247, RBAA = 248, XZWW = 248, GBAA = 249, YZWW = 249, BBAA = 250, ZZWW = 250, ABAA = 251, WZWW = 251, RAAA = 252, XWWW = 252, GAAA = 253, YWWW = 253, BAAA = 254, ZWWW = 254, AAAA = 255, WWWW = 255 }
    public enum PixelSwizzleAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PosterizeAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum RandomNoiseAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum ReplaceChannelAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum ScenePositionFormat { XY01 = 0, Raw = 1, XY00 = 2 }
    public enum SepiaAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum SepiaInputGamma2 { Linear = 0, Srgb = 1 }
    public enum ShadowAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum ShadowOptimization2 { Speed = 0, Balanced = 1, Quality = 2, HighQuality = 3 }
    public enum SquareBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum SrgbToLinearAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum TableTransferAlphaMode2 { Premultiplied = 1, Straight = 2 }
    public enum UnpackFloat16Channel { Low = 0, High = 1 }
    public unsafe partial interface IAnalysisEffect : global::PaintDotNet.Direct2D1.IDeviceEffect
    {
    }
    public sealed partial class AffineTransform2DEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.AffineTransform2DEffect.Props>
    {
        public AffineTransform2DEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public AffineTransform2DEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, in global::PaintDotNet.Rendering.Matrix3x2Float transformMatrix, global::PaintDotNet.Direct2D1.AffineTransform2DInterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.AffineTransform2DInterpolationMode.Linear, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft, float sharpness = 0f) : base(factory) { Properties.Input.Set(input); Properties.TransformMatrix.SetValue(transformMatrix); Properties.InterpolationMode.SetValue(interpolationMode); Properties.BorderMode.SetValue(borderMode); Properties.Sharpness.SetValue(sharpness); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.AffineTransform2D;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.AffineTransform2DInterpolationMode> InterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.AffineTransform2DInterpolationMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Matrix3x2Float> TransformMatrix => CreateMatrix3x2FloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Sharpness => CreateFloatPropertyAccessor(3);
        }
    }
    public sealed partial class AlphaMaskEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.AlphaMaskEffect.Props>
    {
        public AlphaMaskEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public AlphaMaskEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage mask) : base(factory) { Properties.Destination.Set(destination); Properties.Mask.Set(mask); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.AlphaMask;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Mask => CreateInputAccessor(1);
        }
    }
    public sealed partial class AlphaMaskEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.AlphaMaskEffect2.Props>
    {
        public AlphaMaskEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public AlphaMaskEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage mask, global::PaintDotNet.Direct2D1.Effects.AlphaMaskAlphaMode2 alphaMode = global::PaintDotNet.Direct2D1.Effects.AlphaMaskAlphaMode2.Premultiplied) : base(factory) { Properties.Destination.Set(destination); Properties.Mask.Set(mask); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new AlphaMaskEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Mask => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.AlphaMaskAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.AlphaMaskAlphaMode2>(0);
        }
    }
    public sealed partial class ArithmeticCompositeEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ArithmeticCompositeEffect.Props>
    {
        public ArithmeticCompositeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ArithmeticCompositeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Rendering.Vector4Float coefficients, bool clampOutput = false) : base(factory) { Properties.Destination.Set(destination); Properties.Source.Set(source); Properties.Coefficients.SetValue(coefficients); Properties.ClampOutput.SetValue(clampOutput); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.ArithmeticComposite;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Source => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Coefficients => CreateVector4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(1);
        }
    }
    public sealed partial class AtlasEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.AtlasEffect.Props>
    {
        public AtlasEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public AtlasEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Rendering.RectFloat inputRect, global::PaintDotNet.Rendering.RectFloat inputPaddingRect) : base(factory) { Properties.Input.Set(input); Properties.InputRect.SetValue(inputRect); Properties.InputPaddingRect.SetValue(inputPaddingRect); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Atlas;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.RectFloat> InputRect => CreateRectFloatAsVector4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.RectFloat> InputPaddingRect => CreateRectFloatAsVector4FloatPropertyAccessor(1);
        }
    }
    public sealed partial class BitmapSourceEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.BitmapSourceEffect.Props>
    {
        public BitmapSourceEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.BitmapSource;
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.IBitmapSource> BitmapSource => CreateObjectRefPropertyAccessor<global::PaintDotNet.Imaging.IBitmapSource>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Scale => CreateVector2FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BitmapSourceInterpolationMode> InterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BitmapSourceInterpolationMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> EnableDpiCorrection => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BitmapSourceAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BitmapSourceAlphaMode>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BitmapSourceOrientation> Orientation => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BitmapSourceOrientation>(5);
        }
    }
    public sealed partial class BlendEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.BlendEffect.Props>
    {
        public BlendEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public BlendEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.BlendMode mode) : base(factory) { Properties.Destination.Set(destination); Properties.Source.Set(source); Properties.Mode.SetValue(mode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Blend;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Source => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendMode> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BlendMode>(0);
        }
    }
    public sealed partial class BlendEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.BlendEffect2.Props>
    {
        public BlendEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public BlendEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.Effects.BlendMode2 mode, global::PaintDotNet.Direct2D1.Effects.BlendAlphaMode2 alphaMode = global::PaintDotNet.Direct2D1.Effects.BlendAlphaMode2.Premultiplied) : base(factory) { Properties.Destination.Set(destination); Properties.Source.Set(source); Properties.Mode.SetValue(mode); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new BlendEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Source => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BlendMode2> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BlendMode2>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BlendAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BlendAlphaMode2>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(2);
        }
    }
    public sealed partial class BokehBlurEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.BokehBlurEffect.Props>
    {
        public BokehBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public BokehBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float radius = 25f, int quality = 3, global::PaintDotNet.Direct2D1.Effects.BokehBlurEdgeMode edgeMode = global::PaintDotNet.Direct2D1.Effects.BokehBlurEdgeMode.Transparent, global::PaintDotNet.Direct2D1.Effects.BokehBlurAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.BokehBlurAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Radius.SetValue(radius); Properties.Quality.SetValue(quality); Properties.EdgeMode.SetValue(edgeMode); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new BokehBlurEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Quality => CreateInt32PropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurEdgeMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurAlphaMode>(3);
        }
    }
    public sealed partial class BokehBlurMapEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.BokehBlurMapEffect.Props>
    {
        public BokehBlurMapEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new BokehBlurMapEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor RadiusMap => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> MaxRadius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> RadiusLevels => CreateInt32PropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> MapIsNormalized => CreateBooleanPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Quality => CreateInt32PropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurMapEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurMapEdgeMode>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurMapAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BokehBlurMapAlphaMode>(5);
        }
    }
    public sealed partial class BorderEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.BorderEffect.Props>
    {
        public BorderEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public BorderEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.BorderEdgeMode edgeModeX, global::PaintDotNet.Direct2D1.BorderEdgeMode edgeModeY) : base(factory) { Properties.Input.Set(input); Properties.EdgeModeX.SetValue(edgeModeX); Properties.EdgeModeY.SetValue(edgeModeY); }
        // (by hand: BorderEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.BorderEdgeMode edgeMode))
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Border;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderEdgeMode> EdgeModeX => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderEdgeMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderEdgeMode> EdgeModeY => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderEdgeMode>(1);
        }
    }
    public sealed partial class BorderEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.BorderEffect2.Props>
    {
        public BorderEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public BorderEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.BorderEdgeMode2 edgeMode) : base(factory) { Properties.Input.Set(input); Properties.EdgeMode.SetValue(edgeMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new BorderEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BorderEdgeMode2> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.BorderEdgeMode2>(0);
        }
    }
    public sealed partial class BrightnessEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.BrightnessEffect.Props>
    {
        public BrightnessEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public BrightnessEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Rendering.Vector2Float whitePoint, global::PaintDotNet.Rendering.Vector2Float blackPoint) : base(factory) { Properties.Input.Set(input); Properties.WhitePoint.SetValue(whitePoint); Properties.BlackPoint.SetValue(blackPoint); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Brightness;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> WhitePoint => CreateVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> BlackPoint => CreateVector2FloatPropertyAccessor(1);
        }
    }
    public sealed partial class ChromaKeyEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ChromaKeyEffect.Props>
    {
        public ChromaKeyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ChromaKeyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Imaging.ColorRgb96Float color, float tolerance = 0.1f, bool invertAlpha = false, bool feather = false) : base(factory) { Properties.Input.Set(input); Properties.Color.SetValue(color); Properties.Tolerance.SetValue(tolerance); Properties.InvertAlpha.SetValue(invertAlpha); Properties.Feather.SetValue(feather); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.ChromaKey;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Color => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Tolerance => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> InvertAlpha => CreateBooleanPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Feather => CreateBooleanPropertyAccessor(3);
        }
    }
    public sealed partial class ClampEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.ClampEffect.Props>
    {
        public ClampEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ClampEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.ClampAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.ClampAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new ClampEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ClampAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ClampAlphaMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Enabled => CreateBooleanPropertyAccessor(1);
        }
    }
    public sealed partial class ColorManagementEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.ColorManagementEffect.Props>
    {
        public ColorManagementEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ColorManagementEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.IDeviceColorContext sourceColorContext = null, global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent sourceRenderingIntent = global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent.Perceptual, global::PaintDotNet.Direct2D1.IDeviceColorContext destinationColorContext = null, global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent destinationRenderingIntent = global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent.Perceptual, global::PaintDotNet.Direct2D1.ColorManagementAlphaMode alphaMode = global::PaintDotNet.Direct2D1.ColorManagementAlphaMode.Premultiplied, global::PaintDotNet.Direct2D1.ColorManagementQuality quality = global::PaintDotNet.Direct2D1.ColorManagementQuality.Best) : base(factory) { Properties.Source.Set(source); if (sourceColorContext != null) Properties.SourceColorContext.SetValue(sourceColorContext); Properties.SourceRenderingIntent.SetValue(sourceRenderingIntent); if (destinationColorContext != null) Properties.DestinationColorContext.SetValue(destinationColorContext); Properties.DestinationRenderingIntent.SetValue(destinationRenderingIntent); Properties.AlphaMode.SetValue(alphaMode); Properties.Quality.SetValue(quality); }
        public ColorManagementEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.IDeviceColorContext sourceColorContext, global::PaintDotNet.Direct2D1.IDeviceColorContext destinationColorContext, global::PaintDotNet.Direct2D1.ColorManagementAlphaMode alphaMode = global::PaintDotNet.Direct2D1.ColorManagementAlphaMode.Premultiplied, global::PaintDotNet.Direct2D1.ColorManagementQuality quality = global::PaintDotNet.Direct2D1.ColorManagementQuality.Best) : base(factory) { Properties.Source.Set(source); Properties.SourceColorContext.SetValue(sourceColorContext); Properties.DestinationColorContext.SetValue(destinationColorContext); Properties.AlphaMode.SetValue(alphaMode); Properties.Quality.SetValue(quality); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new ColorManagementEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Source => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.IDeviceColorContext> SourceColorContext => CreateColorContextPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent> SourceRenderingIntent => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.IDeviceColorContext> DestinationColorContext => CreateColorContextPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent> DestinationRenderingIntent => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementRenderingIntent>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementAlphaMode>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementQuality> Quality => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ColorManagementQuality>(5);
        }
    }
    public sealed partial class ColorMatrixEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ColorMatrixEffect.Props>
    {
        public ColorMatrixEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ColorMatrixEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, in global::PaintDotNet.Rendering.Matrix5x4Float colorMatrix, global::PaintDotNet.Direct2D1.ColorMatrixAlphaMode alphaMode = global::PaintDotNet.Direct2D1.ColorMatrixAlphaMode.Premultiplied, bool clampOutput = false) : base(factory) { Properties.Input.Set(input); Properties.ColorMatrix.SetValue(colorMatrix); Properties.AlphaMode.SetValue(alphaMode); Properties.ClampOutput.SetValue(clampOutput); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.ColorMatrix;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Matrix5x4Float> ColorMatrix => CreateMatrix5x4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ColorMatrixAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ColorMatrixAlphaMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(2);
        }
    }
    public sealed partial class CompositeEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.CompositeEffect.Props>
    {
        public CompositeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        // (by hand: CompositeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.CompositeMode mode = global::PaintDotNet.Direct2D1.CompositeMode.SourceOver))
        public CompositeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.IDeviceImage> sources, global::PaintDotNet.Direct2D1.CompositeMode mode = global::PaintDotNet.Direct2D1.CompositeMode.SourceOver) : base(factory) { Properties.Destination.Set(destination); Properties.Sources.Set(sources); Properties.Mode.SetValue(mode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Composite;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.CompositeEffectSourceInputListAccessor Sources => new(this, 1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.CompositeMode> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.CompositeMode>(0);
        }
    }
    public sealed partial class ContrastEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ContrastEffect.Props>
    {
        public ContrastEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ContrastEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float contrast, bool clampInput = false) : base(factory) { Properties.Input.Set(input); Properties.Contrast.SetValue(contrast); Properties.ClampInput.SetValue(clampInput); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Contrast;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Contrast => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampInput => CreateBooleanPropertyAccessor(1);
        }
    }
    public sealed partial class ConvertAlphaEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.ConvertAlphaEffect.Props>
    {
        public ConvertAlphaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ConvertAlphaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.ConvertAlphaMode mode) : base(factory) { Properties.Input.Set(input); Properties.Mode.SetValue(mode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new ConvertAlphaEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ConvertAlphaMode> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ConvertAlphaMode>(0);
        }
    }
    public sealed partial class ConvertGammaEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.ConvertGammaEffect.Props>
    {
        public ConvertGammaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ConvertGammaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.ConvertGammaMode mode, float customExponent = 1f, global::PaintDotNet.Direct2D1.Effects.ConvertGammaAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.ConvertGammaAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Mode.SetValue(mode); Properties.CustomExponent.SetValue(customExponent); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new ConvertGammaEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ConvertGammaMode> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ConvertGammaMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> CustomExponent => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ConvertGammaAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ConvertGammaAlphaMode>(2);
        }
    }
    public sealed partial class ConvolveMatrixEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ConvolveMatrixEffect.Props>
    {
        public ConvolveMatrixEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.ConvolveMatrix;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelUnitLength => CreateVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ConvolveMatrixScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ConvolveMatrixScaleMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> KernelSizeX => CreateInt32PropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> KernelSizeY => CreateInt32PropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> KernelMatrix => CreateReadOnlyListAsBlobPropertyAccessor<float>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Divisor => CreateFloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Bias => CreateFloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelOffset => CreateVector2FloatPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> PreserveAlpha => CreateBooleanPropertyAccessor(8);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(9);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(10);
        }
    }
    public sealed partial class CropEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.CropEffect.Props>
    {
        public CropEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public CropEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Rendering.RectFloat rect, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft) : base(factory) { Properties.Input.Set(input); Properties.Rect.SetValue(rect); Properties.BorderMode.SetValue(borderMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Crop;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.RectFloat> Rect => CreateRectFloatAsVector4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(1);
        }
    }
    public sealed partial class CroppedFloodEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.CroppedFloodEffect.Props>
    {
        public CroppedFloodEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public CroppedFloodEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Imaging.ColorRgba128Float color, global::PaintDotNet.Rendering.RectFloat rect, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft, global::PaintDotNet.Direct2D1.Effects.CroppedFloodAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.CroppedFloodAlphaMode.Premultiplied) : base(factory) { Properties.Color.SetValue(color); Properties.Rect.SetValue(rect); Properties.BorderMode.SetValue(borderMode); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new CroppedFloodEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.RectFloat> Rect => CreateRectFloatAsVector4FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.CroppedFloodAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.CroppedFloodAlphaMode>(3);
        }
    }
    public sealed partial class CrossFadeEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.CrossFadeEffect.Props>
    {
        public CrossFadeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public CrossFadeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, float sourceWeight) : base(factory) { Properties.Destination.Set(destination); Properties.Source.Set(source); Properties.SourceWeight.SetValue(sourceWeight); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new CrossFadeEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Source => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SourceWeight => CreateFloatPropertyAccessor(0);
        }
    }
    public sealed partial class CrossFadeMaskEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.CrossFadeMaskEffect.Props>
    {
        public CrossFadeMaskEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public CrossFadeMaskEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.IDeviceImage sourceMask) : base(factory) { Properties.Destination.Set(destination); Properties.Source.Set(source); Properties.SourceMask.Set(sourceMask); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new CrossFadeMaskEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Source => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor SourceMask => CreateInputAccessor(2);
        }
    }
    public sealed partial class DirectionalBlurEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.DirectionalBlurEffect.Props>
    {
        public DirectionalBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public DirectionalBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float standardDeviation = 3f, float angle = 0f, global::PaintDotNet.Direct2D1.DirectionalBlurOptimization optimization = global::PaintDotNet.Direct2D1.DirectionalBlurOptimization.Quality, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft) : base(factory) { Properties.Input.Set(input); Properties.StandardDeviation.SetValue(standardDeviation); Properties.Angle.SetValue(angle); Properties.Optimization.SetValue(optimization); Properties.BorderMode.SetValue(borderMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.DirectionalBlur;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> StandardDeviation => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.DirectionalBlurOptimization> Optimization => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.DirectionalBlurOptimization>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(3);
        }
    }
    public sealed partial class DiscreteTransferEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.DiscreteTransferEffect.Props>
    {
        public DiscreteTransferEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.DiscreteTransfer;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> RedTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> RedDisable => CreateBooleanPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> GreenTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> GreenDisable => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> BlueTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> BlueDisable => CreateBooleanPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> AlphaTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> AlphaDisable => CreateBooleanPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(8);
        }
    }
    public sealed partial class DisplacementMapEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.DisplacementMapEffect.Props>
    {
        public DisplacementMapEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public DisplacementMapEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.IDeviceImage displacement, float scale = 0f, global::PaintDotNet.Direct2D1.ChannelSelector xChannelSelect = global::PaintDotNet.Direct2D1.ChannelSelector.A, global::PaintDotNet.Direct2D1.ChannelSelector yChannelSelect = global::PaintDotNet.Direct2D1.ChannelSelector.A) : base(factory) { Properties.Input.Set(input); Properties.Displacement.Set(displacement); Properties.Scale.SetValue(scale); Properties.XChannelSelect.SetValue(xChannelSelect); Properties.YChannelSelect.SetValue(yChannelSelect); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.DisplacementMap;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Displacement => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Scale => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> XChannelSelect => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> YChannelSelect => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(2);
        }
    }
    public sealed partial class DistantDiffuseEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.DistantDiffuseEffect.Props>
    {
        public DistantDiffuseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.DistantDiffuse;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Azimuth => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Elevation => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> DiffuseConstant => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SurfaceScale => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Color => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelUnitLength => CreateVector2FloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.DistantDiffuseScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.DistantDiffuseScaleMode>(6);
        }
    }
    public sealed partial class DistantSpecularEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.DistantSpecularEffect.Props>
    {
        public DistantSpecularEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.DistantSpecular;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Azimuth => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Elevation => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SpecularExponent => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SpecularConstant => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SurfaceScale => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Color => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelUnitLength => CreateVector2FloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.DistantSpecularScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.DistantSpecularScaleMode>(7);
        }
    }
    public sealed partial class DpiCompensationEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.DpiCompensationEffect.Props>
    {
        public DpiCompensationEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public DpiCompensationEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Rendering.Vector2Float inputDpi, global::PaintDotNet.Direct2D1.DpiCompensationInterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.DpiCompensationInterpolationMode.Linear, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft) : base(factory) { Properties.Input.Set(input); Properties.InputDpi.SetValue(inputDpi); Properties.InterpolationMode.SetValue(interpolationMode); Properties.BorderMode.SetValue(borderMode); }
        public DpiCompensationEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float inputDpi = 96f, global::PaintDotNet.Direct2D1.DpiCompensationInterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.DpiCompensationInterpolationMode.Linear, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft) : base(factory) { Properties.Input.Set(input); Properties.InputDpi.SetValue(new(inputDpi, inputDpi)); Properties.InterpolationMode.SetValue(interpolationMode); Properties.BorderMode.SetValue(borderMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.DpiCompensation;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.DpiCompensationInterpolationMode> InterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.DpiCompensationInterpolationMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> InputDpi => CreateVector2FloatPropertyAccessor(2);
        }
    }
    public sealed partial class EdgeDetectionEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.EdgeDetectionEffect.Props>
    {
        public EdgeDetectionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public EdgeDetectionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float strength = 0.5f, float blurRadius = 0f, global::PaintDotNet.Direct2D1.EdgeDetectionMode mode = global::PaintDotNet.Direct2D1.EdgeDetectionMode.Sobel, bool overlayEdges = false, global::PaintDotNet.Direct2D1.AlphaMode alphaMode = global::PaintDotNet.Direct2D1.AlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Strength.SetValue(strength); Properties.BlurRadius.SetValue(blurRadius); Properties.Mode.SetValue(mode); Properties.OverlayEdges.SetValue(overlayEdges); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new EdgeDetectionEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Strength => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlurRadius => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.EdgeDetectionMode> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.EdgeDetectionMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> OverlayEdges => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode>(4);
        }
    }
    public sealed partial class EmbossEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.EmbossEffect.Props>
    {
        public EmbossEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public EmbossEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float height = 1f, float direction = 0f) : base(factory) { Properties.Input.Set(input); Properties.Height.SetValue(height); Properties.Direction.SetValue(direction); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Emboss;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Height => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Direction => CreateFloatPropertyAccessor(1);
        }
    }
    public sealed partial class EmptyEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.EmptyEffect.Props>
    {
        public EmptyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new EmptyEffectGraph();
        }
    }
    public sealed partial class ExposureEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ExposureEffect.Props>
    {
        public ExposureEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ExposureEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float exposureValue) : base(factory) { Properties.Input.Set(input); Properties.ExposureValue.SetValue(exposureValue); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Exposure;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> ExposureValue => CreateFloatPropertyAccessor(0);
        }
    }
    public sealed partial class FloodEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.FloodEffect.Props>
    {
        public FloodEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public FloodEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Rendering.Vector4Float color) : base(factory) { Properties.Color.SetValue(color); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Flood;
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Color => CreateVector4FloatPropertyAccessor(0);
        }
    }
    public sealed partial class FloodEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.FloodEffect2.Props>
    {
        public FloodEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public FloodEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Imaging.ColorRgba128Float color, global::PaintDotNet.Direct2D1.Effects.FloodAlphaMode2 alphaMode = global::PaintDotNet.Direct2D1.Effects.FloodAlphaMode2.Premultiplied) : base(factory) { Properties.Color.SetValue(color); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new FloodEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.FloodAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.FloodAlphaMode2>(1);
        }
    }
    public sealed partial class GammaTransferEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.GammaTransferEffect.Props>
    {
        public GammaTransferEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.GammaTransfer;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedAmplitude => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedExponent => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedOffset => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> RedDisable => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenAmplitude => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenExponent => CreateFloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenOffset => CreateFloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> GreenDisable => CreateBooleanPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueAmplitude => CreateFloatPropertyAccessor(8);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueExponent => CreateFloatPropertyAccessor(9);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueOffset => CreateFloatPropertyAccessor(10);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> BlueDisable => CreateBooleanPropertyAccessor(11);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaAmplitude => CreateFloatPropertyAccessor(12);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaExponent => CreateFloatPropertyAccessor(13);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaOffset => CreateFloatPropertyAccessor(14);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> AlphaDisable => CreateBooleanPropertyAccessor(15);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(16);
        }
    }
    public sealed partial class GammaTransferEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.GammaTransferEffect2.Props>
    {
        public GammaTransferEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new GammaTransferEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedAmplitude => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedExponent => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedOffset => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> RedDisable => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenAmplitude => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenExponent => CreateFloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenOffset => CreateFloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> GreenDisable => CreateBooleanPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueAmplitude => CreateFloatPropertyAccessor(8);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueExponent => CreateFloatPropertyAccessor(9);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueOffset => CreateFloatPropertyAccessor(10);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> BlueDisable => CreateBooleanPropertyAccessor(11);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaAmplitude => CreateFloatPropertyAccessor(12);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaExponent => CreateFloatPropertyAccessor(13);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaOffset => CreateFloatPropertyAccessor(14);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> AlphaDisable => CreateBooleanPropertyAccessor(15);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(16);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GammaTransferAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GammaTransferAlphaMode2>(17);
        }
    }
    public sealed partial class GaussianBlurEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.GaussianBlurEffect.Props>
    {
        public GaussianBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public GaussianBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float standardDeviation = 3f, global::PaintDotNet.Direct2D1.GaussianBlurOptimization optimization = global::PaintDotNet.Direct2D1.GaussianBlurOptimization.Quality, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft) : base(factory) { Properties.Input.Set(input); Properties.StandardDeviation.SetValue(standardDeviation); Properties.Optimization.SetValue(optimization); Properties.BorderMode.SetValue(borderMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.GaussianBlur;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> StandardDeviation => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.GaussianBlurOptimization> Optimization => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.GaussianBlurOptimization>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(2);
        }
    }
    public sealed partial class GaussianBlurEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.GaussianBlurEffect2.Props>
    {
        public GaussianBlurEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public GaussianBlurEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float standardDeviation = 3f, global::PaintDotNet.Direct2D1.Effects.GaussianBlurOptimization2 optimization = global::PaintDotNet.Direct2D1.Effects.GaussianBlurOptimization2.HighQuality, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft, global::PaintDotNet.Direct2D1.Effects.GaussianBlurAlphaMode2 alphaMode = global::PaintDotNet.Direct2D1.Effects.GaussianBlurAlphaMode2.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.StandardDeviation.SetValue(standardDeviation); Properties.Optimization.SetValue(optimization); Properties.BorderMode.SetValue(borderMode); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new GaussianBlurEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> StandardDeviation => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurOptimization2> Optimization => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurOptimization2>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurAlphaMode2>(3);
        }
    }
    public sealed partial class GaussianBlurMapEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.GaussianBlurMapEffect.Props>
    {
        public GaussianBlurMapEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new GaussianBlurMapEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor StandardDeviationMap => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> MaxStandardDeviation => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> StandardDeviationLevels => CreateInt32PropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> MapIsNormalized => CreateBooleanPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurMapOptimization> Optimization => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurMapOptimization>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurMapAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GaussianBlurMapAlphaMode>(5);
        }
    }
    public sealed partial class GrayscaleEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.GrayscaleEffect.Props>
    {
        public GrayscaleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public GrayscaleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Grayscale;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
        }
    }
    public sealed partial class GrayscaleEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.GrayscaleEffect2.Props>
    {
        public GrayscaleEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public GrayscaleEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.GrayscaleAlphaMode2 alphaMode = global::PaintDotNet.Direct2D1.Effects.GrayscaleAlphaMode2.Premultiplied, global::PaintDotNet.Direct2D1.Effects.GrayscaleInputGamma2 inputGamma = global::PaintDotNet.Direct2D1.Effects.GrayscaleInputGamma2.Srgb) : base(factory) { Properties.Input.Set(input); Properties.AlphaMode.SetValue(alphaMode); Properties.InputGamma.SetValue(inputGamma); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new GrayscaleEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GrayscaleAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GrayscaleAlphaMode2>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GrayscaleInputGamma2> InputGamma => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.GrayscaleInputGamma2>(1);
        }
    }
    public sealed partial class HdrToneMapEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.HdrToneMapEffect.Props>
    {
        public HdrToneMapEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HdrToneMapEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float inputMaxLuminance, float outputMaxLuminance, global::PaintDotNet.Direct2D1.HdrToneMapDisplayMode displayMode) : base(factory) { Properties.Input.Set(input); Properties.InputMaxLuminance.SetValue(inputMaxLuminance); Properties.OutputMaxLuminance.SetValue(outputMaxLuminance); Properties.DisplayMode.SetValue(displayMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.HdrToneMap;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> InputMaxLuminance => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> OutputMaxLuminance => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.HdrToneMapDisplayMode> DisplayMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.HdrToneMapDisplayMode>(2);
        }
    }
    public sealed partial class HighlightsAndShadowsEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.HighlightsAndShadowsEffect.Props>
    {
        public HighlightsAndShadowsEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HighlightsAndShadowsEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float highlights = 0f, float shadows = 0f, float clarity = 0f, global::PaintDotNet.Direct2D1.HighlightsAndShadowsInputGamma inputGamma = global::PaintDotNet.Direct2D1.HighlightsAndShadowsInputGamma.Srgb, float maskBlurRadius = 1.25f) : base(factory) { Properties.Input.Set(input); Properties.Highlights.SetValue(highlights); Properties.Shadows.SetValue(shadows); Properties.Clarity.SetValue(clarity); Properties.InputGamma.SetValue(inputGamma); Properties.MaskBlurRadius.SetValue(maskBlurRadius); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.HighlightsAndShadows;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Highlights => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Shadows => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Clarity => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.HighlightsAndShadowsInputGamma> InputGamma => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.HighlightsAndShadowsInputGamma>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> MaskBlurRadius => CreateFloatPropertyAccessor(4);
        }
    }
    public sealed partial class HistogramEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.HistogramEffect.Props>
    {
        public HistogramEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HistogramEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, int bins = 256, global::PaintDotNet.Direct2D1.ChannelSelector channelSelect = global::PaintDotNet.Direct2D1.ChannelSelector.R) : base(factory) { Properties.Input.Set(input); Properties.Bins.SetValue(bins); Properties.ChannelSelect.SetValue(channelSelect); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Histogram;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Bins => CreateInt32PropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> ChannelSelect => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> HistogramOutput => CreateReadOnlyListAsBlobPropertyAccessor<float>(2);
        }
    }
    public sealed partial class HistogramEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.HistogramEffect2.Props>
    {
        public HistogramEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HistogramEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, int bins = 256, global::PaintDotNet.Direct2D1.Effects.HistogramAlphaMode2 inputAlphaMode = global::PaintDotNet.Direct2D1.Effects.HistogramAlphaMode2.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Bins.SetValue(bins); Properties.InputAlphaMode.SetValue(inputAlphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new HistogramEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Bins => CreateInt32PropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HistogramAlphaMode2> InputAlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HistogramAlphaMode2>(1);
            // (not here: HistogramOutput)
        }
    }
    public sealed partial class HlslBinaryFunctionEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunctionEffect.Props>
    {
        public HlslBinaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HlslBinaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunction function) : base(factory) { Properties.Function.SetValue(function); }
        public HlslBinaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunction function, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Direct2D1.IDeviceImage input2) : base(factory) { Properties.Function.SetValue(function); Properties.Input1.Set(input1); Properties.Input2.Set(input2); }
        public HlslBinaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunction function, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Rendering.Vector4Float value2) : base(factory) { Properties.Function.SetValue(function); Properties.Input1.Set(input1); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public HlslBinaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunction function, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Direct2D1.IDeviceImage input2) : base(factory) { Properties.Function.SetValue(function); Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Input2.Set(input2); }
        public HlslBinaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunction function, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Rendering.Vector4Float value2) : base(factory) { Properties.Function.SetValue(function); Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new HlslBinaryFunctionEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input1 => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input2 => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunction> Function => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslBinaryFunction>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter> Parameter1 => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter> Parameter2 => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Value1 => CreateVector4FloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Value2 => CreateVector4FloatPropertyAccessor(4);
        }
    }
    public sealed partial class HlslBinaryOperatorEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperatorEffect.Props>
    {
        public HlslBinaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HlslBinaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperator @operator) : base(factory) { Properties.Operator.SetValue(@operator); }
        public HlslBinaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperator @operator, global::PaintDotNet.Direct2D1.IDeviceImage input2) : base(factory) { Properties.Input1.Set(input1); Properties.Operator.SetValue(@operator); Properties.Input2.Set(input2); }
        public HlslBinaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperator @operator, global::PaintDotNet.Rendering.Vector4Float value2) : base(factory) { Properties.Input1.Set(input1); Properties.Operator.SetValue(@operator); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public HlslBinaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperator @operator, global::PaintDotNet.Direct2D1.IDeviceImage input2) : base(factory) { Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Operator.SetValue(@operator); Properties.Input2.Set(input2); }
        public HlslBinaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperator @operator, global::PaintDotNet.Rendering.Vector4Float value2) : base(factory) { Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Operator.SetValue(@operator); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new HlslBinaryOperatorEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input1 => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input2 => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperator> Operator => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslBinaryOperator>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter> Parameter1 => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter> Parameter2 => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Value1 => CreateVector4FloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Value2 => CreateVector4FloatPropertyAccessor(4);
        }
    }
    public sealed partial class HlslTernaryFunctionEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunctionEffect.Props>
    {
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Direct2D1.IDeviceImage input2, global::PaintDotNet.Direct2D1.IDeviceImage input3) : base(factory) { Properties.Function.SetValue(function); Properties.Input1.Set(input1); Properties.Input2.Set(input2); Properties.Input3.Set(input3); }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Direct2D1.IDeviceImage input2, global::PaintDotNet.Rendering.Vector4Float value3) : base(factory) { Properties.Function.SetValue(function); Properties.Input1.Set(input1); Properties.Input2.Set(input2); Properties.Value3.SetValue(value3); Properties.Parameter3.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Rendering.Vector4Float value2, global::PaintDotNet.Direct2D1.IDeviceImage input3) : base(factory) { Properties.Function.SetValue(function); Properties.Input1.Set(input1); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Input3.Set(input3); }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Direct2D1.IDeviceImage input1, global::PaintDotNet.Rendering.Vector4Float value2, global::PaintDotNet.Rendering.Vector4Float value3) : base(factory) { Properties.Function.SetValue(function); Properties.Input1.Set(input1); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Value3.SetValue(value3); Properties.Parameter3.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Direct2D1.IDeviceImage input2, global::PaintDotNet.Direct2D1.IDeviceImage input3) : base(factory) { Properties.Function.SetValue(function); Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Input2.Set(input2); Properties.Input3.Set(input3); }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Direct2D1.IDeviceImage input2, global::PaintDotNet.Rendering.Vector4Float value3) : base(factory) { Properties.Function.SetValue(function); Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Input2.Set(input2); Properties.Value3.SetValue(value3); Properties.Parameter3.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Rendering.Vector4Float value2, global::PaintDotNet.Direct2D1.IDeviceImage input3) : base(factory) { Properties.Function.SetValue(function); Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Input3.Set(input3); }
        public HlslTernaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction function, global::PaintDotNet.Rendering.Vector4Float value1, global::PaintDotNet.Rendering.Vector4Float value2, global::PaintDotNet.Rendering.Vector4Float value3) : base(factory) { Properties.Function.SetValue(function); Properties.Value1.SetValue(value1); Properties.Parameter1.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Value2.SetValue(value2); Properties.Parameter2.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); Properties.Value3.SetValue(value3); Properties.Parameter3.SetValue(global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter.Value); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new HlslTernaryFunctionEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input1 => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input2 => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input3 => CreateInputAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction> Function => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslTernaryFunction>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter> Parameter1 => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter> Parameter2 => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter> Parameter3 => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslEffectParameter>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Value1 => CreateVector4FloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Value2 => CreateVector4FloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector4Float> Value3 => CreateVector4FloatPropertyAccessor(6);
        }
    }
    public sealed partial class HlslUnaryFunctionEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.HlslUnaryFunctionEffect.Props>
    {
        public HlslUnaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HlslUnaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslUnaryFunction function) : base(factory) { Properties.Function.SetValue(function); }
        public HlslUnaryFunctionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslUnaryFunction function, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Function.SetValue(function); Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new HlslUnaryFunctionEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslUnaryFunction> Function => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslUnaryFunction>(0);
        }
    }
    public sealed partial class HlslUnaryOperatorEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.HlslUnaryOperatorEffect.Props>
    {
        public HlslUnaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HlslUnaryOperatorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.HlslUnaryOperator Operator, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Operator.SetValue(Operator); Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new HlslUnaryOperatorEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslUnaryOperator> Operator => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.HlslUnaryOperator>(0);
        }
    }
    public sealed partial class HueRotationEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.HueRotationEffect.Props>
    {
        public HueRotationEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HueRotationEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float angle) : base(factory) { Properties.Input.Set(input); Properties.Angle.SetValue(angle); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.HueRotation;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(0);
        }
    }
    public sealed partial class HueToRgbEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.HueToRgbEffect.Props>
    {
        public HueToRgbEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public HueToRgbEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.HueToRgbInputColorSpace inputColorSpace = global::PaintDotNet.Direct2D1.HueToRgbInputColorSpace.HueSaturationValue) : base(factory) { Properties.Input.Set(input); Properties.InputColorSpace.SetValue(inputColorSpace); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.HueToRgb;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.HueToRgbInputColorSpace> InputColorSpace => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.HueToRgbInputColorSpace>(0);
        }
    }
    public sealed partial class InputSelectorEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.InputSelectorEffect.Props>
    {
        public InputSelectorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public InputSelectorEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.IDeviceImage> inputs, int index) : base(factory) { Properties.Inputs.Set(inputs); Properties.Index.SetValue(index); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new InputSelectorEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.InputSelectorEffectInputListAccessor Inputs => new(this, 0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Index => CreateInt32PropertyAccessor(0);
        }
    }
    public sealed partial class InputSwizzleEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.InputSwizzleEffect.Props>
    {
        public InputSwizzleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new InputSwizzleEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> RedInputIndex => CreateInt32PropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> RedInputChannel => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> GreenInputIndex => CreateInt32PropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> GreenInputChannel => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> BlueInputIndex => CreateInt32PropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> BlueInputChannel => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> AlphaInputIndex => CreateInt32PropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> AlphaInputChannel => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.InputSwizzleAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.InputSwizzleAlphaMode>(8);
        }
    }
    public sealed partial class InvertAlphaEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.InvertAlphaEffect.Props>
    {
        public InvertAlphaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public InvertAlphaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.InvertAlphaAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.InvertAlphaAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new InvertAlphaEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.InvertAlphaAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.InvertAlphaAlphaMode>(0);
        }
    }
    public sealed partial class InvertEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.InvertEffect.Props>
    {
        public InvertEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public InvertEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Invert;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
        }
    }
    public sealed partial class InvertEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.InvertEffect2.Props>
    {
        public InvertEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public InvertEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.InvertAlphaMode2 alphaMode) : base(factory) { Properties.Input.Set(input); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new InvertEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.InvertAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.InvertAlphaMode2>(0);
        }
    }
    public sealed partial class LinearToSrgbEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.LinearToSrgbEffect.Props>
    {
        public LinearToSrgbEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public LinearToSrgbEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.LinearToSrgbAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.LinearToSrgbAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new LinearToSrgbEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.LinearToSrgbAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.LinearToSrgbAlphaMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Enabled => CreateBooleanPropertyAccessor(1);
        }
    }
    public sealed partial class LinearTransferEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.LinearTransferEffect.Props>
    {
        public LinearTransferEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.LinearTransfer;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedYIntercept => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> RedSlope => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> RedDisable => CreateBooleanPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenYIntercept => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> GreenSlope => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> GreenDisable => CreateBooleanPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueYIntercept => CreateFloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlueSlope => CreateFloatPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> BlueDisable => CreateBooleanPropertyAccessor(8);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaYIntercept => CreateFloatPropertyAccessor(9);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> AlphaSlope => CreateFloatPropertyAccessor(10);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> AlphaDisable => CreateBooleanPropertyAccessor(11);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(12);
        }
    }
    public sealed partial class LookupTable3DEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.LookupTable3DEffect.Props>
    {
        public LookupTable3DEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public LookupTable3DEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.ILookupTable3D table, global::PaintDotNet.Direct2D1.AlphaMode alphaMode = global::PaintDotNet.Direct2D1.AlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Table.SetValue(table); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.LookupTable3D;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ILookupTable3D> Table => CreateObjectRefPropertyAccessor<global::PaintDotNet.Direct2D1.ILookupTable3D>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode>(1);
        }
    }
    public sealed partial class LuminanceToAlphaEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.LuminanceToAlphaEffect.Props>
    {
        public LuminanceToAlphaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public LuminanceToAlphaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.LuminanceToAlpha;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
        }
    }
    public sealed partial class LuminosityTableTransferEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.LuminosityTableTransferEffect.Props>
    {
        public LuminosityTableTransferEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public LuminosityTableTransferEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::System.ReadOnlySpan<float> luminosityTable, global::PaintDotNet.Direct2D1.Effects.LuminosityTableTransferAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.LuminosityTableTransferAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.LuminosityTable.SetValue(luminosityTable); Properties.AlphaMode.SetValue(alphaMode); }
        public LuminosityTableTransferEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::System.Collections.Generic.IReadOnlyList<float> luminosityTable, global::PaintDotNet.Direct2D1.Effects.LuminosityTableTransferAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.LuminosityTableTransferAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.LuminosityTable.SetValue(luminosityTable); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new LuminosityTableTransferEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> LuminosityTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.LuminosityTableTransferAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.LuminosityTableTransferAlphaMode>(1);
        }
    }
    public sealed partial class MakeOpaqueEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.MakeOpaqueEffect.Props>
    {
        public MakeOpaqueEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public MakeOpaqueEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.AlphaMode inputAlphaMode) : base(factory) { Properties.Input.Set(input); Properties.InputAlphaMode.SetValue(inputAlphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new MakeOpaqueEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode> InputAlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode>(0);
        }
    }
    public sealed partial class MedianBlurEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.MedianBlurEffect.Props>
    {
        public MedianBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public MedianBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float radius = 10f, float percentile = 0.5f, int precisionBits = 8, global::PaintDotNet.Direct2D1.Effects.MedianBlurDynamicRange dynamicRange = global::PaintDotNet.Direct2D1.Effects.MedianBlurDynamicRange.Auto, global::PaintDotNet.Direct2D1.Effects.MedianBlurEdgeMode edgeMode = global::PaintDotNet.Direct2D1.Effects.MedianBlurEdgeMode.Transparent, global::PaintDotNet.Direct2D1.Effects.MedianBlurAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.MedianBlurAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Radius.SetValue(radius); Properties.Percentile.SetValue(percentile); Properties.PrecisionBits.SetValue(precisionBits); Properties.DynamicRange.SetValue(dynamicRange); Properties.EdgeMode.SetValue(edgeMode); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new MedianBlurEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Percentile => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> PrecisionBits => CreateInt32PropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MedianBlurDynamicRange> DynamicRange => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MedianBlurDynamicRange>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MedianBlurEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MedianBlurEdgeMode>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MedianBlurAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MedianBlurAlphaMode>(5);
        }
    }
    public sealed partial class MixEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.MixEffect.Props>
    {
        public MixEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public MixEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.Effects.MixMode mode, global::PaintDotNet.Direct2D1.Effects.MixAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.MixAlphaMode.Premultiplied) : base(factory) { Properties.Destination.Set(destination); Properties.Source.Set(source); Properties.Mode.SetValue(mode); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new MixEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Source => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MixMode> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MixMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MixAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.MixAlphaMode>(1);
        }
    }
    public sealed partial class MorphologyEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.MorphologyEffect.Props>
    {
        public MorphologyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public MorphologyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.MorphologyMode mode, int width, int height) : base(factory) { Properties.Input.Set(input); Properties.Mode.SetValue(mode); Properties.Width.SetValue(width); Properties.Height.SetValue(height); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Morphology;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.MorphologyMode> Mode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.MorphologyMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Width => CreateInt32PropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Height => CreateInt32PropertyAccessor(2);
        }
    }
    public sealed partial class OpacityEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.OpacityEffect.Props>
    {
        public OpacityEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public OpacityEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float opacity) : base(factory) { Properties.Input.Set(input); Properties.Opacity.SetValue(opacity); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Opacity;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Opacity => CreateFloatPropertyAccessor(0);
        }
    }
    public sealed partial class OpacityMetadataEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.OpacityMetadataEffect.Props>
    {
        public OpacityMetadataEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public OpacityMetadataEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Rendering.RectFloat inputOpaqueRect) : base(factory) { Properties.Input.Set(input); Properties.InputOpaqueRect.SetValue(inputOpaqueRect); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.OpacityMetadata;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.RectFloat> InputOpaqueRect => CreateRectFloatAsVector4FloatPropertyAccessor(0);
        }
    }
    public sealed partial class PackFloat32Effect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PackFloat32Effect.Props>
    {
        public PackFloat32Effect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public PackFloat32Effect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage inputLow, global::PaintDotNet.Direct2D1.IDeviceImage inputHigh, global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode modeLow = global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode.Floor, global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode modeHigh = global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode.Floor) : base(factory) { Properties.InputLow.Set(inputLow); Properties.InputHigh.Set(inputHigh); Properties.ModeLow.SetValue(modeLow); Properties.ModeHigh.SetValue(modeHigh); }
        public PackFloat32Effect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage inputLow, global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode modeLow, global::PaintDotNet.Direct2D1.IDeviceImage inputHigh, global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode modeHigh) : base(factory) { Properties.InputLow.Set(inputLow); Properties.ModeLow.SetValue(modeLow); Properties.InputHigh.Set(inputHigh); Properties.ModeHigh.SetValue(modeHigh); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PackFloat32EffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor InputLow => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor InputHigh => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode> ModeLow => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode> ModeHigh => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PackFloat32Mode>(1);
        }
    }
    public sealed partial class PassthroughAnalysisEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PassthroughAnalysisEffect.Props>
    {
        public PassthroughAnalysisEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public PassthroughAnalysisEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PassthroughAnalysisEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            // (not here: Output)
        }
    }
    public sealed partial class PassthroughEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PassthroughEffect.Props>
    {
        public PassthroughEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        // (by hand: PassthroughEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, bool cached = false))
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PassthroughEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
        }
    }
    public sealed partial class PerspectiveTransform3DEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.PerspectiveTransform3DEffect.Props>
    {
        public PerspectiveTransform3DEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.PerspectiveTransform3D;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.PerspectiveTransform3DInterpolationMode> InterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.PerspectiveTransform3DInterpolationMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Depth => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Point2Float> PerspectiveOrigin => CreatePoint2FloatAsVector2FloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector3Float> LocalOffset => CreateVector3FloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector3Float> GlobalOffset => CreateVector3FloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Point3Float> RotationOrigin => CreatePoint3FloatAsVector3FloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector3Float> Rotation => CreateVector3FloatPropertyAccessor(7);
        }
    }
    public sealed partial class PixelSwizzleEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PixelSwizzleEffect.Props>
    {
        public PixelSwizzleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public PixelSwizzleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.PixelSwizzle swizzle, global::PaintDotNet.Direct2D1.Effects.PixelSwizzleAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.PixelSwizzleAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Swizzle.SetValue(swizzle); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PixelSwizzleEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PixelSwizzle> Swizzle => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PixelSwizzle>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PixelSwizzleAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PixelSwizzleAlphaMode>(1);
        }
    }
    public sealed partial class PointDiffuseEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.PointDiffuseEffect.Props>
    {
        public PointDiffuseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.PointDiffuse;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector3Float> LightPosition => CreateVector3FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> DiffuseConstant => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SurfaceScale => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Color => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelUnitLength => CreateVector2FloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.PointDiffuseScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.PointDiffuseScaleMode>(5);
        }
    }
    public sealed partial class PointSpecularEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.PointSpecularEffect.Props>
    {
        public PointSpecularEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.PointSpecular;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector3Float> LightPosition => CreateVector3FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SpecularExponent => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SpecularConstant => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SurfaceScale => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Color => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelUnitLength => CreateVector2FloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.PointSpecularScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.PointSpecularScaleMode>(6);
        }
    }
    public sealed partial class PosterizeEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.PosterizeEffect.Props>
    {
        public PosterizeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public PosterizeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, int redValueCount, int greenValueCount, int blueValueCount) : base(factory) { Properties.Input.Set(input); Properties.RedValueCount.SetValue(redValueCount); Properties.GreenValueCount.SetValue(greenValueCount); Properties.BlueValueCount.SetValue(blueValueCount); }
        // (by hand: PosterizeEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, int rgbValueCount))
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Posterize;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> RedValueCount => CreateInt32PropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> GreenValueCount => CreateInt32PropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> BlueValueCount => CreateInt32PropertyAccessor(2);
        }
    }
    public sealed partial class PosterizeEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PosterizeEffect2.Props>
    {
        public PosterizeEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PosterizeEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> RedValueCount => CreateInt32PropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> RedDisable => CreateBooleanPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> GreenValueCount => CreateInt32PropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> GreenDisable => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> BlueValueCount => CreateInt32PropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> BlueDisable => CreateBooleanPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> AlphaValueCount => CreateInt32PropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> AlphaDisable => CreateBooleanPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PosterizeAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.PosterizeAlphaMode2>(8);
        }
    }
    public sealed partial class PrecisionEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PrecisionEffect.Props>
    {
        public PrecisionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        // (by hand: PrecisionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.BufferPrecision precision))
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PrecisionEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
        }
    }
    public sealed partial class PremultiplyEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.PremultiplyEffect.Props>
    {
        public PremultiplyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public PremultiplyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Premultiply;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
        }
    }
    public sealed partial class PremultiplyEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PremultiplyEffect2.Props>
    {
        public PremultiplyEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public PremultiplyEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, bool enabled = true) : base(factory) { Properties.Input.Set(input); Properties.Enabled.SetValue(enabled); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PremultiplyEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Enabled => CreateBooleanPropertyAccessor(0);
        }
    }
    public sealed partial class PrimitiveBlendEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.PrimitiveBlendEffect.Props>
    {
        public PrimitiveBlendEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        // (by hand: PrimitiveBlendEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.IDeviceImage> sources, in global::PaintDotNet.Direct2D1.BlendDescription blendDescription))
        // (by hand: PrimitiveBlendEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, in global::PaintDotNet.Direct2D1.BlendDescription blendDescription))
        public PrimitiveBlendEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::System.ReadOnlySpan<global::PaintDotNet.Direct2D1.IDeviceImage> sources, global::PaintDotNet.Direct2D1.BlendOption sourceBlend = global::PaintDotNet.Direct2D1.BlendOption.One, global::PaintDotNet.Direct2D1.BlendOption destinationBlend = global::PaintDotNet.Direct2D1.BlendOption.InverseSourceAlpha, global::PaintDotNet.Direct2D1.BlendOperation blendOperation = global::PaintDotNet.Direct2D1.BlendOperation.Add, global::PaintDotNet.Direct2D1.BlendOption sourceBlendAlpha = global::PaintDotNet.Direct2D1.BlendOption.One, global::PaintDotNet.Direct2D1.BlendOption destinationBlendAlpha = global::PaintDotNet.Direct2D1.BlendOption.InverseSourceAlpha, global::PaintDotNet.Direct2D1.BlendOperation blendOperationAlpha = global::PaintDotNet.Direct2D1.BlendOperation.Add, in global::PaintDotNet.Direct2D1.BlendFactor blendFactor = default) : base(factory) { Properties.Destination.Set(destination); Properties.Sources.Set(sources); Properties.SourceBlend.SetValue(sourceBlend); Properties.DestinationBlend.SetValue(destinationBlend); Properties.BlendOperation.SetValue(blendOperation); Properties.SourceBlendAlpha.SetValue(sourceBlendAlpha); Properties.DestinationBlendAlpha.SetValue(destinationBlendAlpha); Properties.BlendOperationAlpha.SetValue(blendOperationAlpha); Properties.BlendFactor.SetValue(blendFactor); }
        // (by hand: PrimitiveBlendEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage destination, global::PaintDotNet.Direct2D1.IDeviceImage source, global::PaintDotNet.Direct2D1.BlendOption sourceBlend = global::PaintDotNet.Direct2D1.BlendOption.One, global::PaintDotNet.Direct2D1.BlendOption destinationBlend = global::PaintDotNet.Direct2D1.BlendOption.InverseSourceAlpha, global::PaintDotNet.Direct2D1.BlendOperation blendOperation = global::PaintDotNet.Direct2D1.BlendOperation.Add, global::PaintDotNet.Direct2D1.BlendOption sourceBlendAlpha = global::PaintDotNet.Direct2D1.BlendOption.One, global::PaintDotNet.Direct2D1.BlendOption destinationBlendAlpha = global::PaintDotNet.Direct2D1.BlendOption.InverseSourceAlpha, global::PaintDotNet.Direct2D1.BlendOperation blendOperationAlpha = global::PaintDotNet.Direct2D1.BlendOperation.Add, in global::PaintDotNet.Direct2D1.BlendFactor blendFactor = default))
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PrimitiveBlendEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Destination => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.PrimitiveBlendEffectSourceInputListAccessor Sources => new(this, 1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption> SourceBlend => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption> DestinationBlend => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOperation> BlendOperation => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOperation>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption> SourceBlendAlpha => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption> DestinationBlendAlpha => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOption>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOperation> BlendOperationAlpha => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BlendOperation>(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BlendFactor> BlendFactor => CreateValueAsBlobPropertyAccessor<global::PaintDotNet.Direct2D1.BlendFactor>(6);
        }
    }
    public sealed partial class RandomNoiseEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.RandomNoiseEffect.Props>
    {
        public RandomNoiseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public RandomNoiseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, uint seed) : base(factory) { Properties.Seed.SetValue(seed); }
        public RandomNoiseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, uint seed, global::PaintDotNet.Imaging.ColorRgba128Float minValue, global::PaintDotNet.Imaging.ColorRgba128Float maxValue, global::PaintDotNet.Direct2D1.Effects.RandomNoiseAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.RandomNoiseAlphaMode.Premultiplied) : base(factory) { Properties.Seed.SetValue(seed); Properties.MinValue.SetValue(minValue); Properties.MaxValue.SetValue(maxValue); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new RandomNoiseEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<uint> Seed => CreateUInt32PropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> MinValue => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> MaxValue => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.RandomNoiseAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.RandomNoiseAlphaMode>(3);
        }
    }
    public sealed partial class ReplaceChannelEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.ReplaceChannelEffect.Props>
    {
        public ReplaceChannelEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ReplaceChannelEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.IDeviceImage channelSource, global::PaintDotNet.Direct2D1.ChannelSelector channel, global::PaintDotNet.Direct2D1.Effects.ReplaceChannelAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.ReplaceChannelAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.ChannelSource.Set(channelSource); Properties.Channel.SetValue(channel); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new ReplaceChannelEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor ChannelSource => CreateInputAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector> Channel => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ChannelSelector>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ReplaceChannelAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ReplaceChannelAlphaMode>(1);
        }
    }
    public sealed partial class RgbToHueEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.RgbToHueEffect.Props>
    {
        public RgbToHueEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public RgbToHueEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.RgbToHueOutputColorSpace outputColorSpace = global::PaintDotNet.Direct2D1.RgbToHueOutputColorSpace.HueSaturationValue) : base(factory) { Properties.Input.Set(input); Properties.OutputColorSpace.SetValue(outputColorSpace); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.RgbToHue;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.RgbToHueOutputColorSpace> OutputColorSpace => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.RgbToHueOutputColorSpace>(0);
        }
    }
    public sealed partial class SaturationEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.SaturationEffect.Props>
    {
        public SaturationEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public SaturationEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float saturation) : base(factory) { Properties.Input.Set(input); Properties.Saturation.SetValue(saturation); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Saturation;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Saturation => CreateFloatPropertyAccessor(0);
        }
    }
    public sealed partial class ScaleEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ScaleEffect.Props>
    {
        public ScaleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ScaleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Rendering.Vector2Float scale, global::PaintDotNet.Rendering.Point2Float centerPoint = default, global::PaintDotNet.Direct2D1.ScaleInterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.ScaleInterpolationMode.Linear, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft, float sharpness = 0f) : base(factory) { Properties.Input.Set(input); Properties.Scale.SetValue(scale); Properties.CenterPoint.SetValue(centerPoint); Properties.InterpolationMode.SetValue(interpolationMode); Properties.BorderMode.SetValue(borderMode); Properties.Sharpness.SetValue(sharpness); }
        public ScaleEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float scale, global::PaintDotNet.Rendering.Point2Float centerPoint = default, global::PaintDotNet.Direct2D1.ScaleInterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.ScaleInterpolationMode.Linear, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft, float sharpness = 0f) : base(factory) { Properties.Input.Set(input); Properties.Scale.SetValue(new(scale, scale)); Properties.CenterPoint.SetValue(centerPoint); Properties.InterpolationMode.SetValue(interpolationMode); Properties.BorderMode.SetValue(borderMode); Properties.Sharpness.SetValue(sharpness); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Scale;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Scale => CreateVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Point2Float> CenterPoint => CreatePoint2FloatAsVector2FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ScaleInterpolationMode> InterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ScaleInterpolationMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Sharpness => CreateFloatPropertyAccessor(4);
        }
    }
    public sealed partial class ScenePositionEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.ScenePositionEffect.Props>
    {
        public ScenePositionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ScenePositionEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.Effects.ScenePositionFormat format) : base(factory) { Properties.Format.SetValue(format); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new ScenePositionEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ScenePositionFormat> Format => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ScenePositionFormat>(0);
        }
    }
    public sealed partial class SepiaEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.SepiaEffect.Props>
    {
        public SepiaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public SepiaEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float intensity = 0.5f, global::PaintDotNet.Direct2D1.AlphaMode alphaMode = global::PaintDotNet.Direct2D1.AlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Intensity.SetValue(intensity); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Sepia;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Intensity => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.AlphaMode>(1);
        }
    }
    public sealed partial class SepiaEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.SepiaEffect2.Props>
    {
        public SepiaEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public SepiaEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float intensity = 0.5f, global::PaintDotNet.Direct2D1.Effects.SepiaAlphaMode2 alphaMode = global::PaintDotNet.Direct2D1.Effects.SepiaAlphaMode2.Premultiplied, global::PaintDotNet.Direct2D1.Effects.SepiaInputGamma2 inputGamma = global::PaintDotNet.Direct2D1.Effects.SepiaInputGamma2.Srgb) : base(factory) { Properties.Input.Set(input); Properties.Intensity.SetValue(intensity); Properties.AlphaMode.SetValue(alphaMode); Properties.InputGamma.SetValue(inputGamma); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new SepiaEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Intensity => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SepiaAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SepiaAlphaMode2>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SepiaInputGamma2> InputGamma => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SepiaInputGamma2>(2);
        }
    }
    public sealed partial class ShadowEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.ShadowEffect.Props>
    {
        public ShadowEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ShadowEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float blurStandardDeviation, global::PaintDotNet.Imaging.ColorRgba128Float? color = default, global::PaintDotNet.Direct2D1.ShadowOptimization optimization = global::PaintDotNet.Direct2D1.ShadowOptimization.Quality) : base(factory) { Properties.Input.Set(input); Properties.BlurStandardDeviation.SetValue(blurStandardDeviation); if (color != null) Properties.Color.SetValue(color.Value); Properties.Optimization.SetValue(optimization); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Shadow;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlurStandardDeviation => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.ShadowOptimization> Optimization => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.ShadowOptimization>(2);
        }
    }
    public sealed partial class ShadowEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.ShadowEffect2.Props>
    {
        public ShadowEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public ShadowEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float blurStandardDeviation, global::PaintDotNet.Imaging.ColorRgba128Float? color = default, global::PaintDotNet.Direct2D1.Effects.ShadowOptimization2 optimization = global::PaintDotNet.Direct2D1.Effects.ShadowOptimization2.HighQuality, global::PaintDotNet.Direct2D1.Effects.ShadowAlphaMode2 alphaMode = global::PaintDotNet.Direct2D1.Effects.ShadowAlphaMode2.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.BlurStandardDeviation.SetValue(blurStandardDeviation); if (color != null) Properties.Color.SetValue(color.Value); Properties.Optimization.SetValue(optimization); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new ShadowEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlurStandardDeviation => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ShadowOptimization2> Optimization => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ShadowOptimization2>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ShadowAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.ShadowAlphaMode2>(3);
        }
    }
    public sealed partial class SharpenEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.SharpenEffect.Props>
    {
        public SharpenEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public SharpenEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float sharpness, float threshold = 0f) : base(factory) { Properties.Input.Set(input); Properties.Sharpness.SetValue(sharpness); Properties.Threshold.SetValue(threshold); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Sharpen;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Sharpness => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Threshold => CreateFloatPropertyAccessor(1);
        }
    }
    public sealed partial class SpotDiffuseEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.SpotDiffuseEffect.Props>
    {
        public SpotDiffuseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.SpotDiffuse;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector3Float> LightPosition => CreateVector3FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Point3Float> PointsAt => CreatePoint3FloatAsVector3FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Focus => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> LimitingConeAngle => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> DiffuseConstant => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SurfaceScale => CreateFloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Color => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelUnitLength => CreateVector2FloatPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.SpotDiffuseScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.SpotDiffuseScaleMode>(8);
        }
    }
    public sealed partial class SpotSpecularEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.SpotSpecularEffect.Props>
    {
        public SpotSpecularEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.SpotSpecular;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Point3Float> LightPosition => CreatePoint3FloatAsVector3FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Point3Float> PointsAt => CreatePoint3FloatAsVector3FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Focus => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> LimitingConeAngle => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SpecularExponent => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SpecularConstant => CreateFloatPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SurfaceScale => CreateFloatPropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Color => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> KernelUnitLength => CreateVector2FloatPropertyAccessor(8);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.SpotSpecularScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.SpotSpecularScaleMode>(9);
        }
    }
    public sealed partial class SquareBlurEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.SquareBlurEffect.Props>
    {
        public SquareBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public SquareBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float radius = 9f, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft, global::PaintDotNet.Direct2D1.Effects.SquareBlurAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.SquareBlurAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.Radius.SetValue(radius); Properties.BorderMode.SetValue(borderMode); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new SquareBlurEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SquareBlurAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SquareBlurAlphaMode>(2);
        }
    }
    public sealed partial class SrgbToLinearEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.SrgbToLinearEffect.Props>
    {
        public SrgbToLinearEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public SrgbToLinearEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.SrgbToLinearAlphaMode alphaMode = global::PaintDotNet.Direct2D1.Effects.SrgbToLinearAlphaMode.Premultiplied) : base(factory) { Properties.Input.Set(input); Properties.AlphaMode.SetValue(alphaMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new SrgbToLinearEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SrgbToLinearAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.SrgbToLinearAlphaMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Enabled => CreateBooleanPropertyAccessor(1);
        }
    }
    public sealed partial class StraightenEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.StraightenEffect.Props>
    {
        public StraightenEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public StraightenEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float angle, bool maintainSize = true, global::PaintDotNet.Direct2D1.StraightenScaleMode scaleMode = global::PaintDotNet.Direct2D1.StraightenScaleMode.Linear) : base(factory) { Properties.Input.Set(input); Properties.Angle.SetValue(angle); Properties.MaintainSize.SetValue(maintainSize); Properties.ScaleMode.SetValue(scaleMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Straighten;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> MaintainSize => CreateBooleanPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.StraightenScaleMode> ScaleMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.StraightenScaleMode>(2);
        }
    }
    public sealed partial class TableTransferEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.TableTransferEffect.Props>
    {
        public TableTransferEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.TableTransfer;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> RedTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> RedDisable => CreateBooleanPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> GreenTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> GreenDisable => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> BlueTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> BlueDisable => CreateBooleanPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> AlphaTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> AlphaDisable => CreateBooleanPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(8);
        }
    }
    public sealed partial class TableTransferEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.TableTransferEffect2.Props>
    {
        public TableTransferEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new TableTransferEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> RedTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> RedDisable => CreateBooleanPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> GreenTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> GreenDisable => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> BlueTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> BlueDisable => CreateBooleanPropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::System.Collections.Generic.IReadOnlyList<float>> AlphaTable => CreateReadOnlyListAsBlobPropertyAccessor<float>(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> AlphaDisable => CreateBooleanPropertyAccessor(7);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(8);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.TableTransferAlphaMode2> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.TableTransferAlphaMode2>(9);
        }
    }
    public sealed partial class TemperatureAndTintEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.TemperatureAndTintEffect.Props>
    {
        public TemperatureAndTintEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public TemperatureAndTintEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float temperature, float tint) : base(factory) { Properties.Input.Set(input); Properties.Temperature.SetValue(temperature); Properties.Tint.SetValue(tint); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.TemperatureAndTint;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Temperature => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Tint => CreateFloatPropertyAccessor(1);
        }
    }
    public sealed partial class TileEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.TileEffect.Props>
    {
        public TileEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public TileEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Rendering.RectFloat rect) : base(factory) { Properties.Input.Set(input); Properties.Rect.SetValue(rect); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Tile;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.RectFloat> Rect => CreateRectFloatAsVector4FloatPropertyAccessor(0);
        }
    }
    public sealed partial class TintEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.TintEffect.Props>
    {
        public TintEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public TintEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Imaging.ColorRgba128Float color, bool clampOutput = false) : base(factory) { Properties.Input.Set(input); Properties.Color.SetValue(color); Properties.ClampOutput.SetValue(clampOutput); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Tint;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ClampOutput => CreateBooleanPropertyAccessor(1);
        }
    }
    public sealed partial class Transform3DEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.Transform3DEffect.Props>
    {
        public Transform3DEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public Transform3DEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, in global::PaintDotNet.Rendering.Matrix4x4Float transformMatrix, global::PaintDotNet.Direct2D1.Transform3DInterpolationMode interpolationMode = global::PaintDotNet.Direct2D1.Transform3DInterpolationMode.Linear, global::PaintDotNet.Direct2D1.BorderMode borderMode = global::PaintDotNet.Direct2D1.BorderMode.Soft) : base(factory) { Properties.Input.Set(input); Properties.TransformMatrix.SetValue(transformMatrix); Properties.InterpolationMode.SetValue(interpolationMode); Properties.BorderMode.SetValue(borderMode); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Transform3D;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Transform3DInterpolationMode> InterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Transform3DInterpolationMode>(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Matrix4x4Float> TransformMatrix => CreateMatrix4x4FloatPropertyAccessor(2);
        }
    }
    public sealed partial class TurbulenceEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.TurbulenceEffect.Props>
    {
        public TurbulenceEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Turbulence;
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Offset => CreateVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.SizeFloat> Size => CreateSizeFloatAsVector2FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> BaseFrequency => CreateVector2FloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Octaves => CreateInt32PropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Seed => CreateInt32PropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.TurbulenceNoise> Noise => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.TurbulenceNoise>(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Stitchable => CreateBooleanPropertyAccessor(6);
        }
    }
    public sealed partial class UnpackFloat16Effect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.UnpackFloat16Effect.Props>
    {
        public UnpackFloat16Effect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public UnpackFloat16Effect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Direct2D1.Effects.UnpackFloat16Channel channel) : base(factory) { Properties.Input.Set(input); Properties.Channel.SetValue(channel); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new UnpackFloat16EffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.UnpackFloat16Channel> Channel => CreateEnumPropertyAccessor<global::PaintDotNet.Direct2D1.Effects.UnpackFloat16Channel>(0);
        }
    }
    public sealed partial class UnPremultiplyEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.UnPremultiplyEffect.Props>
    {
        public UnPremultiplyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public UnPremultiplyEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input) : base(factory) { Properties.Input.Set(input); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.UnPremultiply;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
        }
    }
    public sealed partial class UnPremultiplyEffect2 : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Direct2D1.Effects.UnPremultiplyEffect2.Props>
    {
        public UnPremultiplyEffect2(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new UnPremultiplyEffect2Graph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Enabled => CreateBooleanPropertyAccessor(0);
        }
    }
    public sealed partial class VignetteEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.VignetteEffect.Props>
    {
        public VignetteEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public VignetteEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, global::PaintDotNet.Imaging.ColorRgba128Float color, float transitionSize = 0.1f, float strength = 0.5f) : base(factory) { Properties.Input.Set(input); Properties.Color.SetValue(color); Properties.TransitionSize.SetValue(transitionSize); Properties.Strength.SetValue(strength); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.Vignette;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> TransitionSize => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Strength => CreateFloatPropertyAccessor(2);
        }
    }
    public sealed partial class WhiteLevelAdjustmentEffect : global::PaintDotNet.Direct2D1.Effects.DeviceEffect<global::PaintDotNet.Direct2D1.Effects.WhiteLevelAdjustmentEffect.Props>
    {
        public WhiteLevelAdjustmentEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public WhiteLevelAdjustmentEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory, global::PaintDotNet.Direct2D1.IDeviceImage input, float inputWhiteLevel, float outputWhiteLevel) : base(factory) { Properties.Input.Set(input); Properties.InputWhiteLevel.SetValue(inputWhiteLevel); Properties.OutputWhiteLevel.SetValue(outputWhiteLevel); }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.DeviceEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.DeviceEffectID ClassID => global::PaintDotNet.Direct2D1.DeviceEffectIDs.WhiteLevelAdjustment;
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> InputWhiteLevel => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> OutputWhiteLevel => CreateFloatPropertyAccessor(1);
        }
    }
}

namespace PaintDotNet.DirectWrite
{
    public enum BreakCondition { Neutral = 0, CanBreak = 1, MayNotBreak = 2, MustBreak = 3 }
    public enum DirectWriteError { FileFormat = -2003283968, Unexpected = -2003283967, NoFont = -2003283966, NoColor = -2003283956, FileNotFound = -2003283965, FileAccess = -2003283964, FontCollectionObsolete = -2003283963, AlreadyRegistered = -2003283962, RemoteFont = -2003283955, FontCacheFormat = -2003283961, FontCacheVersion = -2003283960, FontDownloadFailed = -2003283953, TooManyFontDownloads = -2003283952, FontDownloadCancelled = -2003283954, UnsupportedOperation = -2003283959, FlowDirectionConflicts = -2003283957, TextRendererIncompatible = -2003283958 }
    public enum DirectWriteFactoryType { Shared = 0, Isolated = 1 }
    public enum FlowDirection { TopToBottom = 0, BottomToTop = 1, LeftToRight = 2, RightToLeft = 3 }
    public enum FontFaceType { Cff = 0, TrueType = 1, OpenTypeCollection = 2, Type1 = 3, Vector = 4, Bitmap = 5, Unknown = 6, RawCff = 7, TrueTypeCollection = 2 }
    public enum FontFeatureTag : uint { AlternativeFractions = 1668441697, PetiteCapitalsFromCapitals = 1668297315, SmallCapitalsFromCapitals = 1668493923, ContextualAlternates = 1953259875, CaseSensitiveForms = 1702060387, GlyphCompositionDecomposition = 1886217059, ContextualLigatures = 1734962275, CapitalSpacing = 1886613603, ContextualSwash = 1752658787, CursivePositioning = 1936880995, Default = 1953261156, DiscretionaryLigatures = 1734962276, ExpertForms = 1953527909, Fractions = 1667330662, FullWidth = 1684633446, HalfForms = 1718378856, HalantForms = 1852596584, AlternateHalfWidth = 1953259880, HistoricalForms = 1953720680, HorizontalKanaAlternates = 1634626408, HistoricalLigatures = 1734962280, HalfWidth = 1684633448, HojoKanjiForms = 1869246312, Jis04Forms = 875589738, Jis78Forms = 943157354, Jis83Forms = 859336810, Jis90Forms = 809070698, Kerning = 1852990827, StandardLigatures = 1634167148, LiningFigures = 1836412524, LocalizedForms = 1818455916, MarkPositioning = 1802658157, MathematicalGreek = 1802659693, MarkToMarkPositioning = 1802333037, AlternateAnnotationForms = 1953259886, NlcKanjiForms = 1801677934, OldStyleFigures = 1836412527, Ordinals = 1852076655, ProportionalAlternateWidth = 1953259888, PetiteCapitals = 1885430640, ProportionalFigures = 1836412528, ProportionalWidths = 1684633456, QuarterWidths = 1684633457, RequiredLigatures = 1734962290, RubyNotationForms = 2036495730, StylisticAlternates = 1953259891, ScientificInferiors = 1718511987, SmallCapitals = 1885564275, SimplifiedForms = 1819307379, StylisticSet1 = 825258867, StylisticSet2 = 842036083, StylisticSet3 = 858813299, StylisticSet4 = 875590515, StylisticSet5 = 892367731, StylisticSet6 = 909144947, StylisticSet7 = 925922163, StylisticSet8 = 942699379, StylisticSet9 = 959476595, StylisticSet10 = 808547187, StylisticSet11 = 825324403, StylisticSet12 = 842101619, StylisticSet13 = 858878835, StylisticSet14 = 875656051, StylisticSet15 = 892433267, StylisticSet16 = 909210483, StylisticSet17 = 925987699, StylisticSet18 = 942764915, StylisticSet19 = 959542131, StylisticSet20 = 808612723, Subscript = 1935832435, Superscript = 1936749939, Swash = 1752397683, Titling = 1819568500, TraditionalNameForms = 1835101812, TabularFigures = 1836412532, TraditionalForms = 1684107892, ThirdWidths = 1684633460, Unicase = 1667853941, VerticalWriting = 1953654134, VerticalAlternatesAndRotation = 846492278, SlashedZero = 1869768058 }
    public enum FontLineGapUsage { Default = 0, Disabled = 1, Enabled = 2 }
    [Flags]
    public enum FontSimulations { None = 0, Bold = 1, Oblique = 2 }
    public enum FontStretch { Undefined = 0, UltraCondensed = 1, ExtraCondensed = 2, Condensed = 3, SemiCondensed = 4, Normal = 5, Medium = 5, SemiExpanded = 6, Expanded = 7, ExtraExpanded = 8, UltraExpanded = 9 }
    public enum FontStyle { Normal = 0, Oblique = 1, Italic = 2 }
    public enum FontWeight { Thin = 100, ExtraLight = 200, UltraLight = 200, Light = 300, Normal = 400, Regular = 400, Medium = 500, DemiBold = 600, SemiBold = 600, Bold = 700, ExtraBold = 800, UltraBold = 800, Black = 900, Heavy = 900, ExtraBlack = 950, UltraBlack = 950 }
    [Flags]
    public enum GlyphImageFormats { None = 0, TrueType = 1, Cff = 2, Colr = 4, Svg = 8, Png = 16, Jpeg = 32, Tiff = 64, PremultipliedBgra32 = 128 }
    public enum GlyphOrientationAngle { Degrees0 = 0, Degrees90 = 1, Degrees180 = 2, Degrees270 = 3 }
    public enum GridFitMode { Default = 0, Disabled = 1, Enabled = 2 }
    public enum InformationalStringID { None = 0, CopyrightNotice = 1, VersionStrings = 2, Trademark = 3, Manufacturer = 4, Designer = 5, DesignerUrl = 6, Description = 7, FontVendorUrl = 8, LicenseDescription = 9, LicenseInfoUrl = 10, Win32FamilyNames = 11, Win32SubfamilyNames = 12, TypographicFamilyNames = 13, TypographicSubfamilyNames = 14, SampleText = 15, FullName = 16, PostscriptName = 17, PostscriptCidName = 18, WeightStretchStyleFamilyName = 19, DesignScriptLanguageTag = 20, SupportedScriptLanguageTag = 21, PreferredFamilyNames = 13, PreferredSubfamilyNames = 14, WwsFamilyName = 19 }
    public enum LineSpacingMethod { Default = 0, Uniform = 1, Proportional = 2 }
    public enum OpticalAlignment { None = 0, NoSideBearings = 1 }
    public enum ParagraphAlignment { Near = 0, Far = 1, Center = 2 }
    public enum PixelGeometry { Flat = 0, Rgb = 1, Bgr = 2 }
    public enum ReadingDirection { LeftToRight = 0, RightToLeft = 1, TopToBottom = 2, BottomToTop = 3 }
    public enum TextAlignment { Leading = 0, Trailing = 1, Center = 2, Justified = 3 }
    public enum TextMeasuringMode { Natural = 0, GdiClassic = 1, GdiNatural = 2 }
    public enum TextRenderingMode { Default = 0, Aliased = 1, GdiClassic = 2, GdiNatural = 3, Natural = 4, NaturalSymmetric = 5, Outline = 6, NaturalSymmetricDownsampled = 7 }
    public enum TrimmingGranularity { None = 0, Character = 1, Word = 2 }
    public enum VerticalGlyphOrientation { Default = 0, Stacked = 1 }
    public enum WordWrapping { Wrap = 0, NoWrap = 1, EmergencyBreak = 2, WholeWord = 3, Character = 4 }
    public partial struct CharacterSpacing : IEquatable<CharacterSpacing>
    {
        public float LeadingSpacing { readonly get; set; }
        public float TrailingSpacing { readonly get; set; }
        public float MinimumAdvanceWidth { readonly get; set; }
        public CharacterSpacing(float leadingSpacing, float trailingSpacing, float minimumAdvanceWidth) { this = default; LeadingSpacing = leadingSpacing; TrailingSpacing = trailingSpacing; MinimumAdvanceWidth = minimumAdvanceWidth; }
        public readonly bool Equals(CharacterSpacing o) => Equals(LeadingSpacing, o.LeadingSpacing) && Equals(TrailingSpacing, o.TrailingSpacing) && Equals(MinimumAdvanceWidth, o.MinimumAdvanceWidth);
        public override readonly bool Equals(object o) => o is CharacterSpacing it && Equals(it);
        public static bool operator ==(CharacterSpacing a, CharacterSpacing b) => a.Equals(b);
        public static bool operator !=(CharacterSpacing a, CharacterSpacing b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(LeadingSpacing); h.Add(TrailingSpacing); h.Add(MinimumAdvanceWidth); return h.ToHashCode(); }
    }
    public partial struct ClusterMetrics : IEquatable<ClusterMetrics>
    {
        public float Width { readonly get; private set; }
        public short Length { readonly get; private set; }
        public bool CanWrapLineAfter { readonly get; private set; }
        public bool IsWhitespace { readonly get; private set; }
        public bool IsNewline { readonly get; private set; }
        public bool IsSoftHyphen { readonly get; private set; }
        public bool IsRightToLeft { readonly get; private set; }
        public readonly bool Equals(ClusterMetrics o) => Equals(Width, o.Width) && Equals(Length, o.Length) && Equals(CanWrapLineAfter, o.CanWrapLineAfter) && Equals(IsWhitespace, o.IsWhitespace) && Equals(IsNewline, o.IsNewline) && Equals(IsSoftHyphen, o.IsSoftHyphen) && Equals(IsRightToLeft, o.IsRightToLeft);
        public override readonly bool Equals(object o) => o is ClusterMetrics it && Equals(it);
        public static bool operator ==(ClusterMetrics a, ClusterMetrics b) => a.Equals(b);
        public static bool operator !=(ClusterMetrics a, ClusterMetrics b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Width); h.Add(Length); h.Add(CanWrapLineAfter); h.Add(IsWhitespace); h.Add(IsNewline); h.Add(IsSoftHyphen); h.Add(IsRightToLeft); return h.ToHashCode(); }
    }
    public partial struct FontFeature : IEquatable<FontFeature>
    {
        public global::PaintDotNet.DirectWrite.FontFeatureTag NameTag { readonly get; set; }
        public uint Parameter { readonly get; set; }
        public FontFeature(global::PaintDotNet.DirectWrite.FontFeatureTag nameTag, uint parameter) { this = default; NameTag = nameTag; Parameter = parameter; }
        public readonly bool Equals(FontFeature o) => Equals(NameTag, o.NameTag) && Equals(Parameter, o.Parameter);
        public override readonly bool Equals(object o) => o is FontFeature it && Equals(it);
        public static bool operator ==(FontFeature a, FontFeature b) => a.Equals(b);
        public static bool operator !=(FontFeature a, FontFeature b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(NameTag); h.Add(Parameter); return h.ToHashCode(); }
    }
    public partial struct FontMetrics : IEquatable<FontMetrics>
    {
        public ushort DesignUnitsPerEm { readonly get; private set; }
        public ushort Ascent { readonly get; private set; }
        public ushort Descent { readonly get; private set; }
        public short LineGap { readonly get; private set; }
        public ushort CapHeight { readonly get; private set; }
        public ushort XHeight { readonly get; private set; }
        public short UnderlinePosition { readonly get; private set; }
        public ushort UnderlineThickness { readonly get; private set; }
        public short StrikethroughPosition { readonly get; private set; }
        public ushort StrikethroughThickness { readonly get; private set; }
        public short GlyphBoxLeft { readonly get; private set; }
        public short GlyphBoxTop { readonly get; private set; }
        public short GlyphBoxRight { readonly get; private set; }
        public short GlyphBoxBottom { readonly get; private set; }
        public short SubscriptPositionX { readonly get; private set; }
        public short SubscriptPositionY { readonly get; private set; }
        public short SubscriptSizeX { readonly get; private set; }
        public short SubscriptSizeY { readonly get; private set; }
        public short SuperscriptPositionX { readonly get; private set; }
        public short SuperscriptPositionY { readonly get; private set; }
        public short SuperscriptSizeX { readonly get; private set; }
        public short SuperscriptSizeY { readonly get; private set; }
        public bool HasTypographicMetrics { readonly get; private set; }
        public global::PaintDotNet.Rendering.RectInt32 GlyphBox { readonly get; private set; }
        public global::PaintDotNet.Rendering.Point2Int32 SubscriptPosition { readonly get; private set; }
        public global::PaintDotNet.Rendering.SizeInt32 SubscriptSize { readonly get; private set; }
        public global::PaintDotNet.Rendering.Point2Int32 SuperscriptPosition { readonly get; private set; }
        public global::PaintDotNet.Rendering.SizeInt32 SuperscriptSize { readonly get; private set; }
        public FontMetrics(ushort designUnitsPerEm, ushort ascent, ushort descent, short lineGap, ushort capHeight, ushort xHeight, short underlinePosition, ushort underlineThickness, short strikethroughPosition, ushort strikethroughThickness, short glyphBoxLeft, short glyphBoxTop, short glyphBoxRight, short glyphBoxBottom, short subscriptPositionX, short subscriptPositionY, short subscriptSizeX, short subscriptSizeY, short superscriptPositionX, short superscriptPositionY, short superscriptSizeX, short superscriptSizeY, bool hasTypographicMetrics) { this = default; DesignUnitsPerEm = designUnitsPerEm; Ascent = ascent; Descent = descent; LineGap = lineGap; CapHeight = capHeight; XHeight = xHeight; UnderlinePosition = underlinePosition; UnderlineThickness = underlineThickness; StrikethroughPosition = strikethroughPosition; StrikethroughThickness = strikethroughThickness; GlyphBoxLeft = glyphBoxLeft; GlyphBoxTop = glyphBoxTop; GlyphBoxRight = glyphBoxRight; GlyphBoxBottom = glyphBoxBottom; SubscriptPositionX = subscriptPositionX; SubscriptPositionY = subscriptPositionY; SubscriptSizeX = subscriptSizeX; SubscriptSizeY = subscriptSizeY; SuperscriptPositionX = superscriptPositionX; SuperscriptPositionY = superscriptPositionY; SuperscriptSizeX = superscriptSizeX; SuperscriptSizeY = superscriptSizeY; HasTypographicMetrics = hasTypographicMetrics; }
        public readonly bool Equals(FontMetrics o) => Equals(DesignUnitsPerEm, o.DesignUnitsPerEm) && Equals(Ascent, o.Ascent) && Equals(Descent, o.Descent) && Equals(LineGap, o.LineGap) && Equals(CapHeight, o.CapHeight) && Equals(XHeight, o.XHeight) && Equals(UnderlinePosition, o.UnderlinePosition) && Equals(UnderlineThickness, o.UnderlineThickness) && Equals(StrikethroughPosition, o.StrikethroughPosition) && Equals(StrikethroughThickness, o.StrikethroughThickness) && Equals(GlyphBoxLeft, o.GlyphBoxLeft) && Equals(GlyphBoxTop, o.GlyphBoxTop) && Equals(GlyphBoxRight, o.GlyphBoxRight) && Equals(GlyphBoxBottom, o.GlyphBoxBottom) && Equals(SubscriptPositionX, o.SubscriptPositionX) && Equals(SubscriptPositionY, o.SubscriptPositionY) && Equals(SubscriptSizeX, o.SubscriptSizeX) && Equals(SubscriptSizeY, o.SubscriptSizeY) && Equals(SuperscriptPositionX, o.SuperscriptPositionX) && Equals(SuperscriptPositionY, o.SuperscriptPositionY) && Equals(SuperscriptSizeX, o.SuperscriptSizeX) && Equals(SuperscriptSizeY, o.SuperscriptSizeY) && Equals(HasTypographicMetrics, o.HasTypographicMetrics) && Equals(GlyphBox, o.GlyphBox) && Equals(SubscriptPosition, o.SubscriptPosition) && Equals(SubscriptSize, o.SubscriptSize) && Equals(SuperscriptPosition, o.SuperscriptPosition) && Equals(SuperscriptSize, o.SuperscriptSize);
        public override readonly bool Equals(object o) => o is FontMetrics it && Equals(it);
        public static bool operator ==(FontMetrics a, FontMetrics b) => a.Equals(b);
        public static bool operator !=(FontMetrics a, FontMetrics b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(DesignUnitsPerEm); h.Add(Ascent); h.Add(Descent); h.Add(LineGap); h.Add(CapHeight); h.Add(XHeight); h.Add(UnderlinePosition); h.Add(UnderlineThickness); h.Add(StrikethroughPosition); h.Add(StrikethroughThickness); h.Add(GlyphBoxLeft); h.Add(GlyphBoxTop); h.Add(GlyphBoxRight); h.Add(GlyphBoxBottom); h.Add(SubscriptPositionX); h.Add(SubscriptPositionY); h.Add(SubscriptSizeX); h.Add(SubscriptSizeY); h.Add(SuperscriptPositionX); h.Add(SuperscriptPositionY); h.Add(SuperscriptSizeX); h.Add(SuperscriptSizeY); h.Add(HasTypographicMetrics); h.Add(GlyphBox); h.Add(SubscriptPosition); h.Add(SubscriptSize); h.Add(SuperscriptPosition); h.Add(SuperscriptSize); return h.ToHashCode(); }
    }
    public partial struct GlyphOffset : IEquatable<GlyphOffset>
    {
        public float AdvanceOffset { readonly get; private set; }
        public float AscenderOffset { readonly get; private set; }
        public GlyphOffset(float advanceOffset, float ascenderOffset) { this = default; AdvanceOffset = advanceOffset; AscenderOffset = ascenderOffset; }
        public readonly bool Equals(GlyphOffset o) => Equals(AdvanceOffset, o.AdvanceOffset) && Equals(AscenderOffset, o.AscenderOffset);
        public override readonly bool Equals(object o) => o is GlyphOffset it && Equals(it);
        public static bool operator ==(GlyphOffset a, GlyphOffset b) => a.Equals(b);
        public static bool operator !=(GlyphOffset a, GlyphOffset b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(AdvanceOffset); h.Add(AscenderOffset); return h.ToHashCode(); }
    }
    public partial struct HitTestMetrics : IEquatable<HitTestMetrics>
    {
        public int TextPosition { readonly get; private set; }
        public int Length { readonly get; private set; }
        public float Left { readonly get; private set; }
        public float Top { readonly get; private set; }
        public float Width { readonly get; private set; }
        public float Height { readonly get; private set; }
        public int BidiLevel { readonly get; private set; }
        public bool IsText { readonly get; private set; }
        public bool IsTrimmed { readonly get; private set; }
        public readonly bool Equals(HitTestMetrics o) => Equals(TextPosition, o.TextPosition) && Equals(Length, o.Length) && Equals(Left, o.Left) && Equals(Top, o.Top) && Equals(Width, o.Width) && Equals(Height, o.Height) && Equals(BidiLevel, o.BidiLevel) && Equals(IsText, o.IsText) && Equals(IsTrimmed, o.IsTrimmed);
        public override readonly bool Equals(object o) => o is HitTestMetrics it && Equals(it);
        public static bool operator ==(HitTestMetrics a, HitTestMetrics b) => a.Equals(b);
        public static bool operator !=(HitTestMetrics a, HitTestMetrics b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(TextPosition); h.Add(Length); h.Add(Left); h.Add(Top); h.Add(Width); h.Add(Height); h.Add(BidiLevel); h.Add(IsText); h.Add(IsTrimmed); return h.ToHashCode(); }
    }
    public partial struct HitTestPointResult : IEquatable<HitTestPointResult>
    {
        public bool IsTrailingHit { readonly get; private set; }
        public bool IsInside { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.HitTestMetrics Metrics { readonly get; private set; }
        public readonly bool Equals(HitTestPointResult o) => Equals(IsTrailingHit, o.IsTrailingHit) && Equals(IsInside, o.IsInside) && Equals(Metrics, o.Metrics);
        public override readonly bool Equals(object o) => o is HitTestPointResult it && Equals(it);
        public static bool operator ==(HitTestPointResult a, HitTestPointResult b) => a.Equals(b);
        public static bool operator !=(HitTestPointResult a, HitTestPointResult b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(IsTrailingHit); h.Add(IsInside); h.Add(Metrics); return h.ToHashCode(); }
    }
    public partial struct HitTestTextPositionResult : IEquatable<HitTestTextPositionResult>
    {
        public global::PaintDotNet.Rendering.Point2Float Point { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.HitTestMetrics Metrics { readonly get; private set; }
        public readonly bool Equals(HitTestTextPositionResult o) => Equals(Point, o.Point) && Equals(Metrics, o.Metrics);
        public override readonly bool Equals(object o) => o is HitTestTextPositionResult it && Equals(it);
        public static bool operator ==(HitTestTextPositionResult a, HitTestTextPositionResult b) => a.Equals(b);
        public static bool operator !=(HitTestTextPositionResult a, HitTestTextPositionResult b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Point); h.Add(Metrics); return h.ToHashCode(); }
    }
    public partial struct LineMetrics : IEquatable<LineMetrics>
    {
        public int Length { readonly get; private set; }
        public int TrailingWhitespaceLength { readonly get; private set; }
        public int NewlineLength { readonly get; private set; }
        public float Height { readonly get; private set; }
        public float Baseline { readonly get; private set; }
        public bool IsTrimmed { readonly get; private set; }
        public float LeadingBefore { readonly get; private set; }
        public float LeadingAfter { readonly get; private set; }
        public readonly bool Equals(LineMetrics o) => Equals(Length, o.Length) && Equals(TrailingWhitespaceLength, o.TrailingWhitespaceLength) && Equals(NewlineLength, o.NewlineLength) && Equals(Height, o.Height) && Equals(Baseline, o.Baseline) && Equals(IsTrimmed, o.IsTrimmed) && Equals(LeadingBefore, o.LeadingBefore) && Equals(LeadingAfter, o.LeadingAfter);
        public override readonly bool Equals(object o) => o is LineMetrics it && Equals(it);
        public static bool operator ==(LineMetrics a, LineMetrics b) => a.Equals(b);
        public static bool operator !=(LineMetrics a, LineMetrics b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Length); h.Add(TrailingWhitespaceLength); h.Add(NewlineLength); h.Add(Height); h.Add(Baseline); h.Add(IsTrimmed); h.Add(LeadingBefore); h.Add(LeadingAfter); return h.ToHashCode(); }
    }
    public partial struct LineSpacing : IEquatable<LineSpacing>
    {
        public global::PaintDotNet.DirectWrite.LineSpacingMethod Method { readonly get; set; }
        public float Height { readonly get; set; }
        public float Baseline { readonly get; set; }
        public float LeadingBefore { readonly get; set; }
        public global::PaintDotNet.DirectWrite.FontLineGapUsage FontLineGapUsage { readonly get; set; }
        public LineSpacing(global::PaintDotNet.DirectWrite.LineSpacingMethod method, float height, float baseline, float leadingBefore, global::PaintDotNet.DirectWrite.FontLineGapUsage fontLineGapUsage) { this = default; Method = method; Height = height; Baseline = baseline; LeadingBefore = leadingBefore; FontLineGapUsage = fontLineGapUsage; }
        public readonly bool Equals(LineSpacing o) => Equals(Method, o.Method) && Equals(Height, o.Height) && Equals(Baseline, o.Baseline) && Equals(LeadingBefore, o.LeadingBefore) && Equals(FontLineGapUsage, o.FontLineGapUsage);
        public override readonly bool Equals(object o) => o is LineSpacing it && Equals(it);
        public static bool operator ==(LineSpacing a, LineSpacing b) => a.Equals(b);
        public static bool operator !=(LineSpacing a, LineSpacing b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Method); h.Add(Height); h.Add(Baseline); h.Add(LeadingBefore); h.Add(FontLineGapUsage); return h.ToHashCode(); }
    }
    public partial struct OverhangMetrics : IEquatable<OverhangMetrics>
    {
        public float Left { readonly get; private set; }
        public float Top { readonly get; private set; }
        public float Right { readonly get; private set; }
        public float Bottom { readonly get; private set; }
        public readonly bool Equals(OverhangMetrics o) => Equals(Left, o.Left) && Equals(Top, o.Top) && Equals(Right, o.Right) && Equals(Bottom, o.Bottom);
        public override readonly bool Equals(object o) => o is OverhangMetrics it && Equals(it);
        public static bool operator ==(OverhangMetrics a, OverhangMetrics b) => a.Equals(b);
        public static bool operator !=(OverhangMetrics a, OverhangMetrics b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Left); h.Add(Top); h.Add(Right); h.Add(Bottom); return h.ToHashCode(); }
    }
    public partial struct TextMetrics : IEquatable<TextMetrics>
    {
        public float Left { readonly get; private set; }
        public float Top { readonly get; private set; }
        public float Width { readonly get; private set; }
        public float WidthIncludingTrailingWhitespace { readonly get; private set; }
        public float Height { readonly get; private set; }
        public float LayoutWidth { readonly get; private set; }
        public float LayoutHeight { readonly get; private set; }
        public int MaxBidiReorderingDepth { readonly get; private set; }
        public float HeightIncludingTrailingWhitespace { readonly get; private set; }
        public float WidthMax { readonly get; private set; }
        public float HeightMax { readonly get; private set; }
        public global::PaintDotNet.Rendering.SizeFloat Size { readonly get; private set; }
        public global::PaintDotNet.Rendering.SizeFloat SizeMax { readonly get; private set; }
        public global::PaintDotNet.Rendering.SizeFloat LayoutSize { readonly get; private set; }
        public readonly bool Equals(TextMetrics o) => Equals(Left, o.Left) && Equals(Top, o.Top) && Equals(Width, o.Width) && Equals(WidthIncludingTrailingWhitespace, o.WidthIncludingTrailingWhitespace) && Equals(Height, o.Height) && Equals(LayoutWidth, o.LayoutWidth) && Equals(LayoutHeight, o.LayoutHeight) && Equals(MaxBidiReorderingDepth, o.MaxBidiReorderingDepth) && Equals(HeightIncludingTrailingWhitespace, o.HeightIncludingTrailingWhitespace) && Equals(WidthMax, o.WidthMax) && Equals(HeightMax, o.HeightMax) && Equals(Size, o.Size) && Equals(SizeMax, o.SizeMax) && Equals(LayoutSize, o.LayoutSize);
        public override readonly bool Equals(object o) => o is TextMetrics it && Equals(it);
        public static bool operator ==(TextMetrics a, TextMetrics b) => a.Equals(b);
        public static bool operator !=(TextMetrics a, TextMetrics b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Left); h.Add(Top); h.Add(Width); h.Add(WidthIncludingTrailingWhitespace); h.Add(Height); h.Add(LayoutWidth); h.Add(LayoutHeight); h.Add(MaxBidiReorderingDepth); h.Add(HeightIncludingTrailingWhitespace); h.Add(WidthMax); h.Add(HeightMax); h.Add(Size); h.Add(SizeMax); h.Add(LayoutSize); return h.ToHashCode(); }
    }
    public partial struct TextRange : IEquatable<TextRange>
    {
        public int StartPosition { readonly get; set; }
        public int Length { readonly get; set; }
        public TextRange(int startPosition, int length) { this = default; StartPosition = startPosition; Length = length; }
        public readonly bool Equals(TextRange o) => Equals(StartPosition, o.StartPosition) && Equals(Length, o.Length);
        public override readonly bool Equals(object o) => o is TextRange it && Equals(it);
        public static bool operator ==(TextRange a, TextRange b) => a.Equals(b);
        public static bool operator !=(TextRange a, TextRange b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(StartPosition); h.Add(Length); return h.ToHashCode(); }
    }
    public ref partial struct TextStrikethrough
    {
        public float Width { readonly get; private set; }
        public float Thickness { readonly get; private set; }
        public float Offset { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.ReadingDirection ReadingDirection { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.FlowDirection FlowDirection { readonly get; private set; }
        public global::System.ReadOnlySpan<char> LocaleName { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.TextMeasuringMode MeasuringMode { readonly get; private set; }
    }
    public ref partial struct TextUnderline
    {
        public float Width { readonly get; private set; }
        public float Thickness { readonly get; private set; }
        public float Offset { readonly get; private set; }
        public float RunHeight { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.ReadingDirection ReadingDirection { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.FlowDirection FlowDirection { readonly get; private set; }
        public global::System.ReadOnlySpan<char> LocaleName { readonly get; private set; }
        public global::PaintDotNet.DirectWrite.TextMeasuringMode MeasuringMode { readonly get; private set; }
    }
    public partial struct TrimmingParameters : IEquatable<TrimmingParameters>
    {
        public global::PaintDotNet.DirectWrite.TrimmingGranularity Granularity { readonly get; set; }
        public uint Delimiter { readonly get; set; }
        public int DelimiterCount { readonly get; set; }
        public TrimmingParameters(global::PaintDotNet.DirectWrite.TrimmingGranularity granularity, uint delimiter, int delimiterCount) { this = default; Granularity = granularity; Delimiter = delimiter; DelimiterCount = delimiterCount; }
        public readonly bool Equals(TrimmingParameters o) => Equals(Granularity, o.Granularity) && Equals(Delimiter, o.Delimiter) && Equals(DelimiterCount, o.DelimiterCount);
        public override readonly bool Equals(object o) => o is TrimmingParameters it && Equals(it);
        public static bool operator ==(TrimmingParameters a, TrimmingParameters b) => a.Equals(b);
        public static bool operator !=(TrimmingParameters a, TrimmingParameters b) => !a.Equals(b);
        public override readonly int GetHashCode() { var h = new HashCode(); h.Add(Granularity); h.Add(Delimiter); h.Add(DelimiterCount); return h.ToHashCode(); }
    }
    public unsafe partial interface IDirectWriteFactory : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.DirectWrite.ITextRenderingParameters CreateCustomTextRenderingParameters(float gamma = 1.8f, float enhancedContrast = 0.5f, float grayscaleEnhancedContrast = 1f, float clearTypeLevel = 0.5f, global::PaintDotNet.DirectWrite.PixelGeometry pixelGeometry = global::PaintDotNet.DirectWrite.PixelGeometry.Rgb, global::PaintDotNet.DirectWrite.TextRenderingMode renderingMode = global::PaintDotNet.DirectWrite.TextRenderingMode.Default, global::PaintDotNet.DirectWrite.GridFitMode gridFitMode = global::PaintDotNet.DirectWrite.GridFitMode.Default) => throw Lack.Of("IDirectWriteFactory.CreateCustomTextRenderingParameters");
        global::PaintDotNet.DirectWrite.ITextLayout CreateGdiCompatibleTextLayout(string text, global::PaintDotNet.DirectWrite.ITextFormat textFormat, float layoutWidth = 0f, float layoutHeight = 0f, float pixelsPerDip = 1f, in global::PaintDotNet.Rendering.Matrix3x2Float? transform = default, bool useGdiNatural = false) => throw Lack.Of("IDirectWriteFactory.CreateGdiCompatibleTextLayout");
        global::PaintDotNet.DirectWrite.ITextRenderingParameters CreateMonitorTextRenderingParameters(global::System.IntPtr hMonitor) => throw Lack.Of("IDirectWriteFactory.CreateMonitorTextRenderingParameters");
        global::PaintDotNet.DirectWrite.ITextFormat CreateTextFormat(string fontFamilyName, global::PaintDotNet.DirectWrite.IFontCollection fontCollection, global::PaintDotNet.DirectWrite.FontWeight fontWeight, global::PaintDotNet.DirectWrite.FontStyle fontStyle, global::PaintDotNet.DirectWrite.FontStretch fontStretch, float fontSize, string localeName = null) => throw Lack.Of("IDirectWriteFactory.CreateTextFormat");
        global::PaintDotNet.DirectWrite.ITextLayout CreateTextLayout(string text, global::PaintDotNet.DirectWrite.ITextFormat textFormat, float maxWidth = 65535f, float maxHeight = 65535f) => throw Lack.Of("IDirectWriteFactory.CreateTextLayout");
        global::PaintDotNet.DirectWrite.ITextRenderingParameters CreateTextRenderingParameters() => throw Lack.Of("IDirectWriteFactory.CreateTextRenderingParameters");
        global::PaintDotNet.DirectWrite.IFontCollection GetSystemFontCollection(bool checkForUpdates) => throw Lack.Of("IDirectWriteFactory.GetSystemFontCollection");
    }
    public unsafe partial interface IFont : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.DirectWrite.IFontFamily FontFamily { get => throw Lack.Of("IFont.FontFamily"); }
        global::PaintDotNet.DirectWrite.FontMetrics Metrics { get => throw Lack.Of("IFont.Metrics"); }
        global::PaintDotNet.DirectWrite.FontSimulations Simulations { get => throw Lack.Of("IFont.Simulations"); }
        global::PaintDotNet.DirectWrite.FontStretch Stretch { get => throw Lack.Of("IFont.Stretch"); }
        global::PaintDotNet.DirectWrite.FontStyle Style { get => throw Lack.Of("IFont.Style"); }
        global::PaintDotNet.DirectWrite.FontWeight Weight { get => throw Lack.Of("IFont.Weight"); }
        bool IsSymbolFont { get => throw Lack.Of("IFont.IsSymbolFont"); }
        bool IsMonospacedFont { get => throw Lack.Of("IFont.IsMonospacedFont"); }
        bool IsColorFont { get => throw Lack.Of("IFont.IsColorFont"); }
        bool HasCharacter(uint ucs4Value) => throw Lack.Of("IFont.HasCharacter");
    }
    public unsafe partial interface IFontCollection : global::PaintDotNet.ComponentModel.IObjectRef
    {
        int FontFamilyCount { get => throw Lack.Of("IFontCollection.FontFamilyCount"); }
        int IndexOfFamilyName(string familyName) => throw Lack.Of("IFontCollection.IndexOfFamilyName");
        global::PaintDotNet.DirectWrite.IFontFamily GetFontFamily(int index) => throw Lack.Of("IFontCollection.GetFontFamily");
    }
    public unsafe partial interface IFontFamily : global::PaintDotNet.DirectWrite.IFontList
    {
        global::PaintDotNet.DirectWrite.IFont GetFirstMatchingFont(global::PaintDotNet.DirectWrite.FontWeight weight, global::PaintDotNet.DirectWrite.FontStretch stretch, global::PaintDotNet.DirectWrite.FontStyle style) => throw Lack.Of("IFontFamily.GetFirstMatchingFont");
        global::PaintDotNet.DirectWrite.IFontList GetMatchingFonts(global::PaintDotNet.DirectWrite.FontWeight weight, global::PaintDotNet.DirectWrite.FontStretch stretch, global::PaintDotNet.DirectWrite.FontStyle style) => throw Lack.Of("IFontFamily.GetMatchingFonts");
    }
    public unsafe partial interface IFontList : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.DirectWrite.IFontCollection FontCollection { get => throw Lack.Of("IFontList.FontCollection"); }
        int FontCount { get => throw Lack.Of("IFontList.FontCount"); }
        global::PaintDotNet.DirectWrite.IFont GetFont(int index) => throw Lack.Of("IFontList.GetFont");
    }
    public unsafe partial interface IFontMap : global::PaintDotNet.ComponentModel.IObjectRef, global::System.Collections.Generic.ICollection<string>
    {
        global::PaintDotNet.DirectWrite.FontProperties TryGetFontProperties(string name) => throw Lack.Of("IFontMap.TryGetFontProperties");
    }
    public unsafe partial interface IGdiFontMap : global::PaintDotNet.DirectWrite.IFontMap
    {
        bool HideInactiveFonts { get => throw Lack.Of("IGdiFontMap.HideInactiveFonts"); }
    }
    public unsafe partial interface ISystemFonts : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.DirectWrite.SizedFontProperties Caption { get => throw Lack.Of("ISystemFonts.Caption"); }
        global::PaintDotNet.DirectWrite.SizedFontProperties SmallCaption { get => throw Lack.Of("ISystemFonts.SmallCaption"); }
        global::PaintDotNet.DirectWrite.SizedFontProperties Menu { get => throw Lack.Of("ISystemFonts.Menu"); }
        global::PaintDotNet.DirectWrite.SizedFontProperties Status { get => throw Lack.Of("ISystemFonts.Status"); }
        global::PaintDotNet.DirectWrite.SizedFontProperties Message { get => throw Lack.Of("ISystemFonts.Message"); }
    }
    public unsafe partial interface ITextFormat : global::PaintDotNet.ComponentModel.IObjectRef
    {
        global::PaintDotNet.DirectWrite.FlowDirection FlowDirection { get => throw Lack.Of("ITextFormat.FlowDirection"); set => throw Lack.Of("ITextFormat.FlowDirection"); }
        global::PaintDotNet.DirectWrite.IFontCollection FontCollection { get => throw Lack.Of("ITextFormat.FontCollection"); }
        string FontFamilyName { get => throw Lack.Of("ITextFormat.FontFamilyName"); }
        float FontSize { get => throw Lack.Of("ITextFormat.FontSize"); }
        global::PaintDotNet.DirectWrite.FontStretch FontStretch { get => throw Lack.Of("ITextFormat.FontStretch"); }
        global::PaintDotNet.DirectWrite.FontStyle FontStyle { get => throw Lack.Of("ITextFormat.FontStyle"); }
        global::PaintDotNet.DirectWrite.FontWeight FontWeight { get => throw Lack.Of("ITextFormat.FontWeight"); }
        float IncrementalTabStop { get => throw Lack.Of("ITextFormat.IncrementalTabStop"); set => throw Lack.Of("ITextFormat.IncrementalTabStop"); }
        bool LastLineWrapping { get => throw Lack.Of("ITextFormat.LastLineWrapping"); set => throw Lack.Of("ITextFormat.LastLineWrapping"); }
        global::PaintDotNet.DirectWrite.LineSpacing LineSpacing { get => throw Lack.Of("ITextFormat.LineSpacing"); set => throw Lack.Of("ITextFormat.LineSpacing"); }
        string LocaleName { get => throw Lack.Of("ITextFormat.LocaleName"); }
        global::PaintDotNet.DirectWrite.OpticalAlignment OpticalAlignment { get => throw Lack.Of("ITextFormat.OpticalAlignment"); set => throw Lack.Of("ITextFormat.OpticalAlignment"); }
        global::PaintDotNet.DirectWrite.ParagraphAlignment ParagraphAlignment { get => throw Lack.Of("ITextFormat.ParagraphAlignment"); set => throw Lack.Of("ITextFormat.ParagraphAlignment"); }
        global::PaintDotNet.DirectWrite.ReadingDirection ReadingDirection { get => throw Lack.Of("ITextFormat.ReadingDirection"); set => throw Lack.Of("ITextFormat.ReadingDirection"); }
        global::PaintDotNet.DirectWrite.TextAlignment TextAlignment { get => throw Lack.Of("ITextFormat.TextAlignment"); set => throw Lack.Of("ITextFormat.TextAlignment"); }
        global::PaintDotNet.DirectWrite.TrimmingParameters Trimming { get => throw Lack.Of("ITextFormat.Trimming"); set => throw Lack.Of("ITextFormat.Trimming"); }
        global::PaintDotNet.DirectWrite.VerticalGlyphOrientation VerticalGlyphOrientation { get => throw Lack.Of("ITextFormat.VerticalGlyphOrientation"); set => throw Lack.Of("ITextFormat.VerticalGlyphOrientation"); }
        global::PaintDotNet.DirectWrite.WordWrapping WordWrapping { get => throw Lack.Of("ITextFormat.WordWrapping"); set => throw Lack.Of("ITextFormat.WordWrapping"); }
    }
    public unsafe partial interface ITextLayout : global::PaintDotNet.DirectWrite.ITextFormat
    {
        float MinWidth { get => throw Lack.Of("ITextLayout.MinWidth"); }
        float MaxHeight { get => throw Lack.Of("ITextLayout.MaxHeight"); set => throw Lack.Of("ITextLayout.MaxHeight"); }
        float MaxWidth { get => throw Lack.Of("ITextLayout.MaxWidth"); set => throw Lack.Of("ITextLayout.MaxWidth"); }
        global::PaintDotNet.DirectWrite.TextMetrics Metrics { get => throw Lack.Of("ITextLayout.Metrics"); }
        global::PaintDotNet.DirectWrite.OverhangMetrics OverhangMetrics { get => throw Lack.Of("ITextLayout.OverhangMetrics"); }
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.DirectWrite.ClusterMetrics> GetClusterMetrics() => throw Lack.Of("ITextLayout.GetClusterMetrics");
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.DirectWrite.LineMetrics> GetLineMetrics() => throw Lack.Of("ITextLayout.GetLineMetrics");
        global::PaintDotNet.DirectWrite.HitTestPointResult HitTestPoint(global::PaintDotNet.Rendering.Point2Float point) => throw Lack.Of("ITextLayout.HitTestPoint");
        global::PaintDotNet.DirectWrite.HitTestTextPositionResult HitTestTextPosition(int textPosition, bool isTrailingHit) => throw Lack.Of("ITextLayout.HitTestTextPosition");
        global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.DirectWrite.HitTestMetrics> HitTestTextRange(global::PaintDotNet.DirectWrite.TextRange textRange, global::PaintDotNet.Rendering.Point2Float originPoint) => throw Lack.Of("ITextLayout.HitTestTextRange");
        void InvalidateLayout() => throw Lack.Of("ITextLayout.InvalidateLayout");
        global::PaintDotNet.DirectWrite.CharacterSpacing GetCharacterSpacing(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetCharacterSpacing");
        void SetCharacterSpacing(global::PaintDotNet.DirectWrite.TextRange textRange, global::PaintDotNet.DirectWrite.CharacterSpacing characterSpacing) => throw Lack.Of("ITextLayout.SetCharacterSpacing");
        global::PaintDotNet.ComponentModel.IObjectRef GetDrawingEffect(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetDrawingEffect");
        void SetDrawingEffect(global::PaintDotNet.DirectWrite.TextRange textRange, global::PaintDotNet.ComponentModel.IObjectRef drawingEffect) => throw Lack.Of("ITextLayout.SetDrawingEffect");
        global::PaintDotNet.DirectWrite.IFontCollection GetFontCollection(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetFontCollection");
        void SetFontCollection(global::PaintDotNet.DirectWrite.TextRange textRange, global::PaintDotNet.DirectWrite.IFontCollection fontCollection) => throw Lack.Of("ITextLayout.SetFontCollection");
        string GetFontFamilyName(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetFontFamilyName");
        void SetFontFamilyName(global::PaintDotNet.DirectWrite.TextRange textRange, string fontFamilyName) => throw Lack.Of("ITextLayout.SetFontFamilyName");
        float GetFontSize(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetFontSize");
        void SetFontSize(global::PaintDotNet.DirectWrite.TextRange textRange, float fontSize) => throw Lack.Of("ITextLayout.SetFontSize");
        global::PaintDotNet.DirectWrite.FontStretch GetFontStretch(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetFontStretch");
        void SetFontStretch(global::PaintDotNet.DirectWrite.TextRange textRange, global::PaintDotNet.DirectWrite.FontStretch fontStretch) => throw Lack.Of("ITextLayout.SetFontStretch");
        global::PaintDotNet.DirectWrite.FontStyle GetFontStyle(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetFontStyle");
        void SetFontStyle(global::PaintDotNet.DirectWrite.TextRange textRange, global::PaintDotNet.DirectWrite.FontStyle fontStyle) => throw Lack.Of("ITextLayout.SetFontStyle");
        global::PaintDotNet.DirectWrite.FontWeight GetFontWeight(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetFontWeight");
        void SetFontWeight(global::PaintDotNet.DirectWrite.TextRange textRange, global::PaintDotNet.DirectWrite.FontWeight fontWeight) => throw Lack.Of("ITextLayout.SetFontWeight");
        string GetLocaleName(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetLocaleName");
        void SetLocaleName(global::PaintDotNet.DirectWrite.TextRange textRange, string localeName) => throw Lack.Of("ITextLayout.SetLocaleName");
        bool GetPairKerning(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetPairKerning");
        void SetPairKerning(global::PaintDotNet.DirectWrite.TextRange textRange, bool isPairKerningEnabled) => throw Lack.Of("ITextLayout.SetPairKerning");
        bool GetStrikethrough(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetStrikethrough");
        void SetStrikethrough(global::PaintDotNet.DirectWrite.TextRange textRange, bool hasStrikethrough) => throw Lack.Of("ITextLayout.SetStrikethrough");
        bool GetUnderline(int currentPosition, out global::PaintDotNet.DirectWrite.TextRange textRange) => throw Lack.Of("ITextLayout.GetUnderline");
        void SetUnderline(global::PaintDotNet.DirectWrite.TextRange textRange, bool hasUnderline) => throw Lack.Of("ITextLayout.SetUnderline");
    }
    public unsafe partial interface ITextRenderingParameters : global::PaintDotNet.ComponentModel.IObjectRef
    {
        float Gamma { get => throw Lack.Of("ITextRenderingParameters.Gamma"); }
        float EnhancedContrast { get => throw Lack.Of("ITextRenderingParameters.EnhancedContrast"); }
        float GrayscaleEnhancedContrast { get => throw Lack.Of("ITextRenderingParameters.GrayscaleEnhancedContrast"); }
        float ClearTypeLevel { get => throw Lack.Of("ITextRenderingParameters.ClearTypeLevel"); }
        global::PaintDotNet.DirectWrite.PixelGeometry PixelGeometry { get => throw Lack.Of("ITextRenderingParameters.PixelGeometry"); }
        global::PaintDotNet.DirectWrite.TextRenderingMode RenderingMode { get => throw Lack.Of("ITextRenderingParameters.RenderingMode"); }
        global::PaintDotNet.DirectWrite.GridFitMode GridFitMode { get => throw Lack.Of("ITextRenderingParameters.GridFitMode"); }
    }
    public static partial class DirectWriteObjectRefExtensions
    {
        public static global::PaintDotNet.DirectWrite.IDirectWriteFactory CreateRef(this global::PaintDotNet.DirectWrite.IDirectWriteFactory it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.IFont CreateRef(this global::PaintDotNet.DirectWrite.IFont it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.IFontCollection CreateRef(this global::PaintDotNet.DirectWrite.IFontCollection it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.IFontFamily CreateRef(this global::PaintDotNet.DirectWrite.IFontFamily it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.IFontList CreateRef(this global::PaintDotNet.DirectWrite.IFontList it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.ITextFormat CreateRef(this global::PaintDotNet.DirectWrite.ITextFormat it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.ITextLayout CreateRef(this global::PaintDotNet.DirectWrite.ITextLayout it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.ITextRenderingParameters CreateRef(this global::PaintDotNet.DirectWrite.ITextRenderingParameters it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
    }
    public static partial class DirectWriteObjectRefExtensions
    {
        public static global::PaintDotNet.DirectWrite.IFontMap CreateRef(this global::PaintDotNet.DirectWrite.IFontMap it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.IGdiFontMap CreateRef(this global::PaintDotNet.DirectWrite.IGdiFontMap it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.DirectWrite.ISystemFonts CreateRef(this global::PaintDotNet.DirectWrite.ISystemFonts it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
    }
}

namespace PaintDotNet.Dxgi
{
    public enum DxgiColorSpace { RgbFullGamma22NoneP709 = 0, RgbFullGamma10NoneP709 = 1, RgbStudioGamma22NoneP709 = 2, RgbStudioGamma22NoneP2020 = 3, Reserved = 4, YCbCrFullGamma22NoneP709X601 = 5, YCbCrStudioGamma22LeftP601 = 6, YCbCrFullGamma22LeftP601 = 7, YCbCrStudioG22LeftP709 = 8, YCbCrFullGamma22LeftP709 = 9, YCbCrStudioGamma22LeftP2020 = 10, YCbCrFullGamma22LeftP2020 = 11, RgbFullGamma2084NoneP2020 = 12, YCbCrStudioGamma2084LeftP2020 = 13, RgbStudioGamma2084NoneP2020 = 14, YCbCrStudioGamma22TopLeftP2020 = 15, YCbCrStudioGamma2084TopLeftP2020 = 16, RgbFullGamma22NoneP2020 = 17, YCbCrStudioGammaHlgTopLeftP2020 = 18, YCbCrFullGammaHlgTopLeftP2020 = 19, RgbStudioGamma24NoneP709 = 20, RgbStudioGamma24NoneP2020 = 21, YCbCrStudioGamma24LeftP709 = 22, YCbCrStudioGamma24LeftP2020 = 23, YCbCrStudioGamma24TopLeft2020 = 24, Custom = -1 }
    public enum DxgiFormat { Unknown = 0, R32G32B32A32_Float = 2, R32G32B32_Float = 6, R16G16B16A16_Float = 10, R16G16B16A16_UNorm = 11, R10G10B10A2_UNorm = 24, R8G8B8A8_UNorm = 28, R8G8B8A8_UNorm_Srgb = 29, A8_UNorm = 65, B8G8R8A8_UNorm = 87, B8G8R8X8_UNorm = 88, B8G8R8A8_UNorm_Srgb = 91, B8G8R8X8_UNorm_Srgb = 93 }
    public enum DxgiGpuPreference { Unspecified = 0, MinimumPower = 1, HighPerformance = 2 }
    public static partial class DxgiObjectRefExtensions
    {
    }
    public static partial class DxgiObjectRefExtensions
    {
    }
}

namespace PaintDotNet.Effects.Gpu
{
    public enum GpuEffectAlphaMode { Premultiplied = 1, Straight = 2 }
    [Flags]
    public enum GpuEffectRenderingFlags : ulong { None = 0, DisableSelectionClipping = 2, ForceAliasedSelectionQuality = 4 }
    public enum InspectTokenAction { None = 0, RecreateOutput = 1, UpdateOutput = 2 }
    public enum PdnAddNoiseAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnBokehAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnBokehEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum PdnBrightnessContrastAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnBrightnessContrastInputGamma { Linear = 0, Srgb = 1 }
    public enum PdnCloudsAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnDistortionAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnDistortionEdgeMode { Clamp = 0, Wrap = 1, Mirror = 2, Transparent = 3 }
    public enum PdnDistortionSamplingMode { Point = 0, Linear = 21 }
    public enum PdnDropShadowAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnDropShadowOptimization { Speed = 0, Balanced = 1, Quality = 2, HighQuality = 3 }
    public enum PdnEmbossAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnFragmentAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnGlowAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnHueSaturationLightnessAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnInkSketchAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnJuliaFractalAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnLevelsAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnMandelbrotFractalAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnMotionBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnMotionBlurEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum PdnMotionBlurKernelType { Constant = 0, Gaussian = 1 }
    public enum PdnOilPaintingAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnOilPaintingEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum PdnOilPaintingKernelShape { Circle = 0, Square = 1 }
    public enum PdnOutlineAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnOutlineEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum PdnPencilSketchAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnPixelateAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnPixelateInterpolationMode { NearestNeighbor = 0, Linear = 1, Cubic = 2, MultisampleLinear = 3, Anisotropic = 4, HighQualityCubic = 5 }
    public enum PdnRadialBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnReduceNoiseAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnReduceNoiseEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum PdnReliefAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnSketchBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnSketchBlurEdgeMode { Clamp = 0, Wrap = 1, Mirror = 2, Transparent = 3 }
    public enum PdnSoftenPortraitAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnSurfaceBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnSurfaceBlurEdgeMode { Clamp = 0, Mirror = 2, Wrap = 1, Transparent = 3 }
    public enum PdnVignetteAlphaMode { Premultiplied = 1, Straight = 2 }
    public enum PdnVignetteInputGamma { Linear = 0, Srgb = 1 }
    public enum PdnZoomBlurAlphaMode { Premultiplied = 1, Straight = 2 }
    public unsafe partial interface IGpuDrawingEffect : global::PaintDotNet.Effects.Gpu.IGpuImageEffect
    {
        new global::PaintDotNet.Effects.Gpu.IGpuDrawingEffectOptions Options { get => throw Lack.Of("IGpuDrawingEffect.Options"); }
    }
    public unsafe partial interface IGpuDrawingEffectOptions : global::PaintDotNet.Effects.Gpu.IGpuImageEffectOptions
    {
    }
    public unsafe partial interface IGpuDrawingEffectRenderInfo : global::PaintDotNet.Effects.Gpu.IGpuImageEffectRenderInfo
    {
    }
    public unsafe partial interface IGpuEffect : global::PaintDotNet.Effects.IEffect
    {
        new global::PaintDotNet.Effects.Gpu.IGpuEffectOptions Options { get => throw Lack.Of("IGpuEffect.Options"); }
        new global::PaintDotNet.Effects.Gpu.IGpuEffectEnvironment Environment { get => throw Lack.Of("IGpuEffect.Environment"); }
    }
    public unsafe partial interface IGpuEffect2 : global::PaintDotNet.Effects.Gpu.IGpuEffect
    {
        new global::PaintDotNet.Effects.Gpu.IGpuEffectEnvironment2 Environment { get => throw Lack.Of("IGpuEffect2.Environment"); }
    }
    public unsafe partial interface IGpuEffectDocumentInfo : global::PaintDotNet.Effects.IEffectDocumentInfo
    {
        new global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Effects.Gpu.IGpuEffectLayerInfo> Layers { get => throw Lack.Of("IGpuEffectDocumentInfo.Layers"); }
        global::PaintDotNet.Direct2D1.IDeviceImage Image { get => throw Lack.Of("IGpuEffectDocumentInfo.Image"); }
    }
    public unsafe partial interface IGpuEffectDocumentInfo2 : global::PaintDotNet.Effects.Gpu.IGpuEffectDocumentInfo
    {
        new global::System.Collections.Generic.IReadOnlyList<global::PaintDotNet.Effects.Gpu.IGpuEffectLayerInfo2> Layers { get => throw Lack.Of("IGpuEffectDocumentInfo2.Layers"); }
        new global::PaintDotNet.Effects.Gpu.IGpuEffectInputImage Image { get => throw Lack.Of("IGpuEffectDocumentInfo2.Image"); }
        new global::PaintDotNet.Direct2D1.IDeviceColorContext ColorContext { get => throw Lack.Of("IGpuEffectDocumentInfo2.ColorContext"); }
    }
    public unsafe partial interface IGpuEffectEnvironment : global::PaintDotNet.Effects.IEffectEnvironment2
    {
        global::PaintDotNet.Imaging.IImagingFactory ImagingFactory { get => throw Lack.Of("IGpuEffectEnvironment.ImagingFactory"); }
        global::PaintDotNet.Direct2D1.IDirect2DFactory Direct2DFactory { get => throw Lack.Of("IGpuEffectEnvironment.Direct2DFactory"); }
        global::PaintDotNet.DirectWrite.IDirectWriteFactory DirectWriteFactory { get => throw Lack.Of("IGpuEffectEnvironment.DirectWriteFactory"); }
        new global::PaintDotNet.Effects.Gpu.IGpuEffectSelectionInfo Selection { get => throw Lack.Of("IGpuEffectEnvironment.Selection"); }
        new global::PaintDotNet.Effects.Gpu.IGpuEffectDocumentInfo Document { get => throw Lack.Of("IGpuEffectEnvironment.Document"); }
        global::PaintDotNet.Direct2D1.IDeviceImage SourceImage { get => throw Lack.Of("IGpuEffectEnvironment.SourceImage"); }
    }
    public unsafe partial interface IGpuEffectEnvironment2 : global::PaintDotNet.Effects.Gpu.IGpuEffectEnvironment
    {
        new global::PaintDotNet.Effects.Gpu.IGpuEffectSelectionInfo2 Selection { get => throw Lack.Of("IGpuEffectEnvironment2.Selection"); }
        new global::PaintDotNet.Effects.Gpu.IGpuEffectDocumentInfo2 Document { get => throw Lack.Of("IGpuEffectEnvironment2.Document"); }
        new global::PaintDotNet.Effects.Gpu.IGpuEffectInputImage SourceImage { get => throw Lack.Of("IGpuEffectEnvironment2.SourceImage"); }
    }
    public unsafe partial interface IGpuEffectImage : global::PaintDotNet.Direct2D1.IDeviceImage, global::PaintDotNet.Direct2D1.IDeviceImageFormatInfo
    {
    }
    public unsafe partial interface IGpuEffectInputImage : global::PaintDotNet.Effects.Gpu.IGpuEffectImage
    {
    }
    public unsafe partial interface IGpuEffectLayerInfo : global::PaintDotNet.Effects.IEffectLayerInfo
    {
        global::PaintDotNet.Direct2D1.IDeviceImage Image { get => throw Lack.Of("IGpuEffectLayerInfo.Image"); }
    }
    public unsafe partial interface IGpuEffectLayerInfo2 : global::PaintDotNet.Effects.Gpu.IGpuEffectLayerInfo
    {
        new global::PaintDotNet.Effects.Gpu.IGpuEffectInputImage Image { get => throw Lack.Of("IGpuEffectLayerInfo2.Image"); }
    }
    public unsafe partial interface IGpuEffectOptions : global::PaintDotNet.Effects.IEffectOptions
    {
        global::PaintDotNet.Effects.Gpu.GpuEffectColorContext DefaultColorContext { get => throw Lack.Of("IGpuEffectOptions.DefaultColorContext"); }
    }
    public unsafe partial interface IGpuEffectRenderInfo
    {
        new global::PaintDotNet.Effects.Gpu.GpuEffectRenderingFlags Flags { get => throw Lack.Of("IGpuEffectRenderInfo.Flags"); set => throw Lack.Of("IGpuEffectRenderInfo.Flags"); }
        new global::PaintDotNet.Effects.Gpu.GpuEffectColorContext ColorContext { get => throw Lack.Of("IGpuEffectRenderInfo.ColorContext"); set => throw Lack.Of("IGpuEffectRenderInfo.ColorContext"); }
        bool EnableInputImageCaching { get => throw Lack.Of("IGpuEffectRenderInfo.EnableInputImageCaching"); set => throw Lack.Of("IGpuEffectRenderInfo.EnableInputImageCaching"); }
        new global::PaintDotNet.Effects.Gpu.GpuEffectAlphaMode InputAlphaMode { get => throw Lack.Of("IGpuEffectRenderInfo.InputAlphaMode"); set => throw Lack.Of("IGpuEffectRenderInfo.InputAlphaMode"); }
        new global::PaintDotNet.Effects.Gpu.GpuEffectAlphaMode OutputAlphaMode { get => throw Lack.Of("IGpuEffectRenderInfo.OutputAlphaMode"); set => throw Lack.Of("IGpuEffectRenderInfo.OutputAlphaMode"); }
        global::PaintDotNet.Direct2D1.BufferPrecision? EffectBufferPrecision { get => throw Lack.Of("IGpuEffectRenderInfo.EffectBufferPrecision"); set => throw Lack.Of("IGpuEffectRenderInfo.EffectBufferPrecision"); }
        global::PaintDotNet.Direct2D1.BufferPrecision InputBufferPrecision { get => throw Lack.Of("IGpuEffectRenderInfo.InputBufferPrecision"); set => throw Lack.Of("IGpuEffectRenderInfo.InputBufferPrecision"); }
    }
    public unsafe partial interface IGpuEffectSelectionInfo : global::PaintDotNet.Effects.IEffectSelectionInfo
    {
        global::PaintDotNet.Direct2D1.IGeometry Geometry { get => throw Lack.Of("IGpuEffectSelectionInfo.Geometry"); }
        global::PaintDotNet.Direct2D1.IDeviceImage MaskImage { get => throw Lack.Of("IGpuEffectSelectionInfo.MaskImage"); }
    }
    public unsafe partial interface IGpuEffectSelectionInfo2 : global::PaintDotNet.Effects.Gpu.IGpuEffectSelectionInfo
    {
        new global::PaintDotNet.Effects.Gpu.IGpuEffectInputImage MaskImage { get => throw Lack.Of("IGpuEffectSelectionInfo2.MaskImage"); }
    }
    public unsafe partial interface IGpuImageEffect : global::PaintDotNet.Effects.Gpu.IGpuEffect2
    {
        new global::PaintDotNet.Effects.Gpu.IGpuImageEffectOptions Options { get => throw Lack.Of("IGpuImageEffect.Options"); }
    }
    public unsafe partial interface IGpuImageEffectOptions : global::PaintDotNet.Effects.Gpu.IGpuEffectOptions
    {
    }
    public unsafe partial interface IGpuImageEffectRenderInfo : global::PaintDotNet.Effects.Gpu.IGpuEffectRenderInfo
    {
    }
    public sealed partial class PdnAddNoiseEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnAddNoiseEffect.Props>
    {
        public PdnAddNoiseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnAddNoiseEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Intensity => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Saturation => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Coverage => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Seed => CreateInt32PropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> SeedInstance => CreateInt32PropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnAddNoiseAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnAddNoiseAlphaMode>(5);
        }
    }
    public sealed partial class PdnBokehEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnBokehEffect.Props>
    {
        public PdnBokehEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        // (by hand: static int MinQuality)
        // (by hand: static int MaxQuality)
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnBokehEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Quality => CreateInt32PropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBokehEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBokehEdgeMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBokehAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBokehAlphaMode>(3);
        }
    }
    public sealed partial class PdnBrightnessContrastEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnBrightnessContrastEffect.Props>
    {
        public PdnBrightnessContrastEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnBrightnessContrastEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Brightness => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Contrast => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBrightnessContrastAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBrightnessContrastAlphaMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBrightnessContrastInputGamma> InputGamma => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnBrightnessContrastInputGamma>(3);
        }
    }
    public sealed partial class PdnBulgeEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnBulgeEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Bulge";
            public override string Category => "Effects";
            public override string Description => "Bulge";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Strength => CreateAccessor<float>("Strength");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Point2Float> Center => CreateAccessor<global::PaintDotNet.Rendering.Point2Float>("Center");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Diameter => CreateAccessor<float>("Diameter");
        }
    }
    public sealed partial class PdnCloudsEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnCloudsEffect.Props>
    {
        public PdnCloudsEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnCloudsEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.SizeFloat> Size => CreateSizeFloatAsVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color1 => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color2 => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Scale => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Power => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Seed => CreateInt32PropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> SeedInstance => CreateInt32PropertyAccessor(6);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnCloudsAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnCloudsAlphaMode>(7);
        }
    }
    public sealed partial class PdnCrystalizeEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnCrystalizeEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Crystalize";
            public override string Category => "Effects";
            public override string Description => "Crystalize";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> CellSize => CreateAccessor<float>("CellSize");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<int> Seed => CreateAccessor<int>("Seed");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<int> SeedInstance => CreateAccessor<int>("SeedInstance");
        }
    }
    public sealed partial class PdnDentsEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnDentsEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Dents";
            public override string Category => "Effects";
            public override string Description => "Dents";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Scale => CreateAccessor<float>("Scale");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> NoiseScale => CreateAccessor<float>("NoiseScale");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> NoiseRefraction => CreateAccessor<float>("NoiseRefraction");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> NoiseDetail => CreateAccessor<float>("NoiseDetail");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> NoiseTurbulence => CreateAccessor<float>("NoiseTurbulence");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Point2Float> NoiseCenter => CreateAccessor<global::PaintDotNet.Rendering.Point2Float>("NoiseCenter");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> NoiseAngle => CreateAccessor<float>("NoiseAngle");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<int> NoiseSeed => CreateAccessor<int>("NoiseSeed");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<int> NoiseSeedInstance => CreateAccessor<int>("NoiseSeedInstance");
        }
    }
    public sealed partial class PdnDropShadowEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnDropShadowEffect.Props>
    {
        public PdnDropShadowEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnDropShadowEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BlurRadius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Distance => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgba128Float> Color => CreateColorRgba128FloatAsVector4FloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> ShadowOnly => CreateBooleanPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnDropShadowOptimization> Optimization => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnDropShadowOptimization>(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnDropShadowAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnDropShadowAlphaMode>(6);
        }
    }
    public sealed partial class PdnEmbossEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnEmbossEffect.Props>
    {
        public PdnEmbossEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnEmbossEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnEmbossAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnEmbossAlphaMode>(1);
        }
    }
    public sealed partial class PdnFragmentEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnFragmentEffect.Props>
    {
        public PdnFragmentEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnFragmentEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Fragments => CreateInt32PropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Distance => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnFragmentAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnFragmentAlphaMode>(3);
        }
    }
    public sealed partial class PdnFrostedGlassEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnFrostedGlassEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Frosted Glass";
            public override string Category => "Effects";
            public override string Description => "Frosted Glass";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> MinScatterRadius => CreateAccessor<float>("MinScatterRadius");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> MaxScatterRadius => CreateAccessor<float>("MaxScatterRadius");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> DiffusionExponent => CreateAccessor<float>("DiffusionExponent");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<int> Quality => CreateAccessor<int>("Quality");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<int> Seed => CreateAccessor<int>("Seed");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<int> SeedInstance => CreateAccessor<int>("SeedInstance");
        }
    }
    public sealed partial class PdnGlowEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnGlowEffect.Props>
    {
        public PdnGlowEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnGlowEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Glow => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Brightness => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Contrast => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnGlowAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnGlowAlphaMode>(3);
        }
    }
    public sealed partial class PdnHueSaturationLightnessEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnHueSaturationLightnessEffect.Props>
    {
        public PdnHueSaturationLightnessEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnHueSaturationLightnessEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> HueAngleDelta => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> SaturationFactor => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> LightnessDelta => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnHueSaturationLightnessAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnHueSaturationLightnessAlphaMode>(3);
        }
    }
    public sealed partial class PdnInkSketchEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnInkSketchEffect.Props>
    {
        public PdnInkSketchEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnInkSketchEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> InkOutline => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Coloring => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnInkSketchAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnInkSketchAlphaMode>(2);
        }
    }
    public sealed partial class PdnJuliaFractalEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnJuliaFractalEffect.Props>
    {
        public PdnJuliaFractalEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnJuliaFractalEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.SizeFloat> Size => CreateSizeFloatAsVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Offset => CreateVector2FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Factor => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Zoom => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Quality => CreateInt32PropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnJuliaFractalAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnJuliaFractalAlphaMode>(6);
        }
    }
    public sealed partial class PdnLevelsEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnLevelsEffect.Props>
    {
        public PdnLevelsEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnLevelsEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> InputBlackPoint => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> InputWhitePoint => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> Gamma => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> OutputBlackPoint => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Imaging.ColorRgb96Float> OutputWhitePoint => CreateColorRgb96FloatAsVector3FloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnLevelsAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnLevelsAlphaMode>(5);
        }
    }
    public sealed partial class PdnMandelbrotFractalEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnMandelbrotFractalEffect.Props>
    {
        public PdnMandelbrotFractalEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnMandelbrotFractalEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.SizeFloat> Size => CreateSizeFloatAsVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Offset => CreateVector2FloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Factor => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Zoom => CreateFloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Quality => CreateInt32PropertyAccessor(5);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMandelbrotFractalAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMandelbrotFractalAlphaMode>(6);
        }
    }
    public sealed partial class PdnMotionBlurEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnMotionBlurEffect.Props>
    {
        public PdnMotionBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnMotionBlurEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Distance => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMotionBlurKernelType> KernelType => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMotionBlurKernelType>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<bool> Centered => CreateBooleanPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMotionBlurEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMotionBlurEdgeMode>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMotionBlurAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnMotionBlurAlphaMode>(5);
        }
    }
    public sealed partial class PdnOilPaintingEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnOilPaintingEffect.Props>
    {
        public PdnOilPaintingEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnOilPaintingEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> BrushSize => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Granularity => CreateInt32PropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOilPaintingKernelShape> KernelShape => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOilPaintingKernelShape>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOilPaintingEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOilPaintingEdgeMode>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOilPaintingAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOilPaintingAlphaMode>(4);
        }
    }
    public sealed partial class PdnOutlineEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnOutlineEffect.Props>
    {
        public PdnOutlineEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnOutlineEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Intensity => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> PrecisionBits => CreateInt32PropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOutlineEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOutlineEdgeMode>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOutlineAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnOutlineAlphaMode>(4);
        }
    }
    public sealed partial class PdnPencilSketchEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnPencilSketchEffect.Props>
    {
        public PdnPencilSketchEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnPencilSketchEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> PencilTipSize => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> ColorRange => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPencilSketchAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPencilSketchAlphaMode>(2);
        }
    }
    public sealed partial class PdnPixelateEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnPixelateEffect.Props>
    {
        public PdnPixelateEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnPixelateEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> CellSize => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPixelateInterpolationMode> ScaleDownInterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPixelateInterpolationMode>(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPixelateInterpolationMode> ScaleUpInterpolationMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPixelateInterpolationMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Point2Float> Center => CreatePoint2FloatAsVector2FloatPropertyAccessor(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPixelateAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnPixelateAlphaMode>(4);
        }
    }
    public sealed partial class PdnPolarInversionEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnPolarInversionEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Polar Inversion";
            public override string Category => "Effects";
            public override string Description => "Polar Inversion";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Scale => CreateAccessor<float>("Scale");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Point2Float> Center => CreateAccessor<global::PaintDotNet.Rendering.Point2Float>("Center");
        }
    }
    public sealed partial class PdnRadialBlurEffect : global::PaintDotNet.Direct2D1.DynamicEffect
    {
        public PdnRadialBlurEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Direct2D1.DynamicEffect.Props
        {
            public override string DisplayName => "Radial Blur";
            public override string Author => "BeamSkin Studio";
            public override string Category => "Effects";
            public override string Description => "Radial Blur";
            public global::PaintDotNet.Direct2D1.DynamicImage.InputAccessor Input => CreateInputAccessor(0, "Input");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Point2Float> Center => CreateAccessor<global::PaintDotNet.Rendering.Point2Float>("Center");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Angle => CreateAccessor<float>("Angle");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Quality => CreateAccessor<float>("Quality");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnRadialBlurAlphaMode> AlphaMode => CreateAccessor<global::PaintDotNet.Effects.Gpu.PdnRadialBlurAlphaMode>("AlphaMode");
        }
    }
    public sealed partial class PdnReduceNoiseEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnReduceNoiseEffect.Props>
    {
        public PdnReduceNoiseEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnReduceNoiseEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Strength => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnReduceNoiseEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnReduceNoiseEdgeMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnReduceNoiseAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnReduceNoiseAlphaMode>(3);
        }
    }
    public sealed partial class PdnReliefEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnReliefEffect.Props>
    {
        public PdnReliefEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnReliefEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Angle => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnReliefAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnReliefAlphaMode>(1);
        }
    }
    public sealed partial class PdnRotateZoomEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnRotateZoomEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Rotate Zoom";
            public override string Category => "Effects";
            public override string Description => "Rotate Zoom";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> RollAngle => CreateAccessor<float>("RollAngle");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> RollDirection => CreateAccessor<float>("RollDirection");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> RollAmount => CreateAccessor<float>("RollAmount");
            // (not here: Roll)
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Offset => CreateAccessor<global::PaintDotNet.Rendering.Vector2Float>("Offset");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Zoom => CreateAccessor<float>("Zoom");
        }
    }
    public sealed partial class PdnSketchBlurEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnSketchBlurEffect.Props>
    {
        public PdnSketchBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnSketchBlurEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Percentile => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<int> Smoothness => CreateInt32PropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSketchBlurEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSketchBlurEdgeMode>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSketchBlurAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSketchBlurAlphaMode>(4);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Direct2D1.IDeviceColorContext> InputColorContext => CreateColorContextPropertyAccessor(5);
        }
    }
    public sealed partial class PdnSoftenPortraitEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnSoftenPortraitEffect.Props>
    {
        public PdnSoftenPortraitEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnSoftenPortraitEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Softness => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Lighting => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Warmth => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSoftenPortraitAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSoftenPortraitAlphaMode>(3);
        }
    }
    public sealed partial class PdnSurfaceBlurEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnSurfaceBlurEffect.Props>
    {
        public PdnSurfaceBlurEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnSurfaceBlurEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Threshold => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSurfaceBlurEdgeMode> EdgeMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSurfaceBlurEdgeMode>(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSurfaceBlurAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnSurfaceBlurAlphaMode>(3);
        }
    }
    public sealed partial class PdnTileReflectionEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnTileReflectionEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Tile Reflection";
            public override string Category => "Effects";
            public override string Description => "Tile Reflection";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Angle => CreateAccessor<float>("Angle");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> TileSize => CreateAccessor<float>("TileSize");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Curvature => CreateAccessor<float>("Curvature");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Offset => CreateAccessor<global::PaintDotNet.Rendering.Vector2Float>("Offset");
        }
    }
    public sealed partial class PdnTwistEffect : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect
    {
        public PdnTwistEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Effects.Gpu.PdnDistortionEffect.Props
        {
            public override string DisplayName => "Twist";
            public override string Category => "Effects";
            public override string Description => "Twist";
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Amount => CreateAccessor<float>("Amount");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Scale => CreateAccessor<float>("Scale");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Point2Float> Center => CreateAccessor<global::PaintDotNet.Rendering.Point2Float>("Center");
        }
    }
    public sealed partial class PdnVignetteEffect : global::PaintDotNet.Direct2D1.Effects.CustomEffect<global::PaintDotNet.Effects.Gpu.PdnVignetteEffect.Props>
    {
        public PdnVignetteEffect(global::PaintDotNet.Direct2D1.IDeviceEffectFactory factory) : base(factory) { }
        public sealed partial class Props : global::PaintDotNet.Direct2D1.Effects.CustomEffectProperties
        {
            protected override global::PaintDotNet.Direct2D1.Effects.CustomEffectImpl CreateImpl() => new PdnVignetteEffectGraph();
            public global::PaintDotNet.Direct2D1.Effects.EffectInputAccessor Input => CreateInputAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Rendering.Vector2Float> Offset => CreateVector2FloatPropertyAccessor(0);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Strength => CreateFloatPropertyAccessor(1);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<float> Radius => CreateFloatPropertyAccessor(2);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnVignetteAlphaMode> AlphaMode => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnVignetteAlphaMode>(3);
            public global::PaintDotNet.Direct2D1.Effects.EffectPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnVignetteInputGamma> InputGamma => CreateEnumPropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnVignetteInputGamma>(4);
        }
    }
    public sealed partial class PdnZoomBlurEffect : global::PaintDotNet.Direct2D1.DynamicEffect
    {
        public PdnZoomBlurEffect(global::PaintDotNet.Direct2D1.IDeviceContext deviceContext) : base(deviceContext, new Props()) { }
        public new Props Properties => (Props)base.Properties;
        public sealed partial class Props : global::PaintDotNet.Direct2D1.DynamicEffect.Props
        {
            public override string DisplayName => "Zoom Blur";
            public override string Author => "BeamSkin Studio";
            public override string Category => "Effects";
            public override string Description => "Zoom Blur";
            public global::PaintDotNet.Direct2D1.DynamicImage.InputAccessor Input => CreateInputAccessor(0, "Input");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Rendering.Point2Float> Center => CreateAccessor<global::PaintDotNet.Rendering.Point2Float>("Center");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Scale => CreateAccessor<float>("Scale");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> AlphaExponent => CreateAccessor<float>("AlphaExponent");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<float> Quality => CreateAccessor<float>("Quality");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Direct2D1.BorderMode> BorderMode => CreateAccessor<global::PaintDotNet.Direct2D1.BorderMode>("BorderMode");
            public global::PaintDotNet.Direct2D1.DynamicImage.ValuePropertyAccessor<global::PaintDotNet.Effects.Gpu.PdnZoomBlurAlphaMode> AlphaMode => CreateAccessor<global::PaintDotNet.Effects.Gpu.PdnZoomBlurAlphaMode>("AlphaMode");
        }
    }
    public static partial class GpuObjectRefExtensions
    {
        public static global::PaintDotNet.Effects.Gpu.IGpuDrawingEffect CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuDrawingEffect it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffect CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffect it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffect2 CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffect2 it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectDocumentInfo CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectDocumentInfo it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectDocumentInfo2 CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectDocumentInfo2 it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectEnvironment CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectEnvironment it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectEnvironment2 CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectEnvironment2 it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectImage CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectImage it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectInputImage CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectInputImage it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectLayerInfo CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectLayerInfo it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectLayerInfo2 CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectLayerInfo2 it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectSelectionInfo CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectSelectionInfo it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuEffectSelectionInfo2 CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuEffectSelectionInfo2 it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
        public static global::PaintDotNet.Effects.Gpu.IGpuImageEffect CreateRef(this global::PaintDotNet.Effects.Gpu.IGpuImageEffect it) => global::PaintDotNet.Direct2D1.Refs.Of(it);
    }
}
