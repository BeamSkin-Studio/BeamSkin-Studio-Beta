// Made by a small script, not written by hand. (The places of the functions in the tables of Direct2D's and DirectWrite's objects, from the Windows SDK.)
using System;
namespace PaintDotNet.Direct2D1
{
    static class Slots
    {
        public static class D2D1Factory { public const int ReloadSystemMetrics = 3, GetDesktopDpi = 4, CreateRectangleGeometry = 5, CreateRoundedRectangleGeometry = 6, CreateEllipseGeometry = 7, CreateGeometryGroup = 8, CreateTransformedGeometry = 9, CreatePathGeometry = 10, CreateStrokeStyle = 11, CreateDrawingStateBlock = 12, CreateWicBitmapRenderTarget = 13, CreateHwndRenderTarget = 14, CreateDxgiSurfaceRenderTarget = 15, CreateDCRenderTarget = 16; }
        public static readonly Guid IdD2D1Factory = new("06152247-6f50-465a-9245-118bfd3b6007");
        public static class D2D1Factory1 { public const int CreateDevice = 17, CreateStrokeStyle = 18, CreatePathGeometry = 19, CreateDrawingStateBlock = 20, CreateGdiMetafile = 21, RegisterEffectFromStream = 22, RegisterEffectFromString = 23, UnregisterEffect = 24, GetRegisteredEffects = 25, GetEffectProperties = 26; }
        public static readonly Guid IdD2D1Factory1 = new("bb12d362-daee-4b9a-aa1d-14ba401cfa1f");
        public static class D2D1Device { public const int CreateDeviceContext = 4, CreatePrintControl = 5, SetMaximumTextureMemory = 6, GetMaximumTextureMemory = 7, ClearResources = 8; }
        public static readonly Guid IdD2D1Device = new("47dd575d-ac05-4cdd-8049-9b02cd16f44c");
        public static class D2D1DeviceContext { public const int CreateBitmap = 57, CreateBitmapFromWicBitmap = 58, CreateColorContext = 59, CreateColorContextFromFilename = 60, CreateColorContextFromWicColorContext = 61, CreateBitmapFromDxgiSurface = 62, CreateEffect = 63, CreateGradientStopCollection = 64, CreateImageBrush = 65, CreateBitmapBrush = 66, CreateCommandList = 67, IsDxgiFormatSupported = 68, IsBufferPrecisionSupported = 69, GetImageLocalBounds = 70, GetImageWorldBounds = 71, GetGlyphRunWorldBounds = 72, GetDevice = 73, SetTarget = 74, GetTarget = 75, SetRenderingControls = 76, GetRenderingControls = 77, SetPrimitiveBlend = 78, GetPrimitiveBlend = 79, SetUnitMode = 80, GetUnitMode = 81, DrawGlyphRun = 82, DrawImage = 83, DrawGdiMetafile = 84, DrawBitmap = 85, PushLayer = 86, InvalidateEffectInputRectangle = 87, GetEffectInvalidRectangleCount = 88, GetEffectInvalidRectangles = 89, GetEffectRequiredInputRectangles = 90, FillOpacityMask = 91; }
        public static readonly Guid IdD2D1DeviceContext = new("e8f7fe7a-191c-466d-ad95-975678bda998");
        public static class D2D1RenderTarget { public const int CreateBitmap = 4, CreateBitmapFromWicBitmap = 5, CreateSharedBitmap = 6, CreateBitmapBrush = 7, CreateSolidColorBrush = 8, CreateGradientStopCollection = 9, CreateLinearGradientBrush = 10, CreateRadialGradientBrush = 11, CreateCompatibleRenderTarget = 12, CreateLayer = 13, CreateMesh = 14, DrawLine = 15, DrawRectangle = 16, FillRectangle = 17, DrawRoundedRectangle = 18, FillRoundedRectangle = 19, DrawEllipse = 20, FillEllipse = 21, DrawGeometry = 22, FillGeometry = 23, FillMesh = 24, FillOpacityMask = 25, DrawBitmap = 26, DrawText = 27, DrawTextLayout = 28, DrawGlyphRun = 29, SetTransform = 30, GetTransform = 31, SetAntialiasMode = 32, GetAntialiasMode = 33, SetTextAntialiasMode = 34, GetTextAntialiasMode = 35, SetTextRenderingParams = 36, GetTextRenderingParams = 37, SetTags = 38, GetTags = 39, PushLayer = 40, PopLayer = 41, Flush = 42, SaveDrawingState = 43, RestoreDrawingState = 44, PushAxisAlignedClip = 45, PopAxisAlignedClip = 46, Clear = 47, BeginDraw = 48, EndDraw = 49, GetPixelFormat = 50, SetDpi = 51, GetDpi = 52, GetSize = 53, GetPixelSize = 54, GetMaximumBitmapSize = 55, IsSupported = 56; }
        public static readonly Guid IdD2D1RenderTarget = new("2cd90694-12e2-11dc-9fed-001143a055f9");
        public static class D2D1Bitmap { public const int GetSize = 4, GetPixelSize = 5, GetPixelFormat = 6, GetDpi = 7, CopyFromBitmap = 8, CopyFromRenderTarget = 9, CopyFromMemory = 10; }
        public static readonly Guid IdD2D1Bitmap = new("a2296057-ea42-4099-983b-539fb6505426");
        public static class D2D1Bitmap1 { public const int GetColorContext = 11, GetOptions = 12, GetSurface = 13, Map = 14, Unmap = 15; }
        public static readonly Guid IdD2D1Bitmap1 = new("a898a84c-3873-4588-b08b-ebbf978df041");
        public static class D2D1Brush { public const int SetOpacity = 4, SetTransform = 5, GetOpacity = 6, GetTransform = 7; }
        public static readonly Guid IdD2D1Brush = new("2cd906a8-12e2-11dc-9fed-001143a055f9");
        public static class D2D1SolidColorBrush { public const int SetColor = 8, GetColor = 9; }
        public static readonly Guid IdD2D1SolidColorBrush = new("2cd906a9-12e2-11dc-9fed-001143a055f9");
        public static class D2D1LinearGradientBrush { public const int SetStartPoint = 8, SetEndPoint = 9, GetStartPoint = 10, GetEndPoint = 11, GetGradientStopCollection = 12; }
        public static readonly Guid IdD2D1LinearGradientBrush = new("2cd906ab-12e2-11dc-9fed-001143a055f9");
        public static class D2D1RadialGradientBrush { public const int SetCenter = 8, SetGradientOriginOffset = 9, SetRadiusX = 10, SetRadiusY = 11, GetCenter = 12, GetGradientOriginOffset = 13, GetRadiusX = 14, GetRadiusY = 15, GetGradientStopCollection = 16; }
        public static readonly Guid IdD2D1RadialGradientBrush = new("2cd906ac-12e2-11dc-9fed-001143a055f9");
        public static class D2D1BitmapBrush1 { public const int SetInterpolationMode1 = 16, GetInterpolationMode1 = 17; }
        public static readonly Guid IdD2D1BitmapBrush1 = new("41343a53-e41a-49a2-91cd-21793bbb62e5");
        public static class D2D1BitmapBrush { public const int SetExtendModeX = 8, SetExtendModeY = 9, SetInterpolationMode = 10, SetBitmap = 11, GetExtendModeX = 12, GetExtendModeY = 13, GetInterpolationMode = 14, GetBitmap = 15; }
        public static readonly Guid IdD2D1BitmapBrush = new("2cd906aa-12e2-11dc-9fed-001143a055f9");
        public static class D2D1ImageBrush { public const int SetImage = 8, SetExtendModeX = 9, SetExtendModeY = 10, SetInterpolationMode = 11, SetSourceRectangle = 12, GetImage = 13, GetExtendModeX = 14, GetExtendModeY = 15, GetInterpolationMode = 16, GetSourceRectangle = 17; }
        public static readonly Guid IdD2D1ImageBrush = new("fe9e984d-3f95-407c-b5db-cb94d4e8f87c");
        public static class D2D1Geometry { public const int GetBounds = 4, GetWidenedBounds = 5, StrokeContainsPoint = 6, FillContainsPoint = 7, CompareWithGeometry = 8, Simplify = 9, Tessellate = 10, CombineWithGeometry = 11, Outline = 12, ComputeArea = 13, ComputeLength = 14, ComputePointAtLength = 15, Widen = 16; }
        public static readonly Guid IdD2D1Geometry = new("2cd906a1-12e2-11dc-9fed-001143a055f9");
        public static class D2D1PathGeometry { public const int Open = 17, Stream = 18, GetSegmentCount = 19, GetFigureCount = 20; }
        public static readonly Guid IdD2D1PathGeometry = new("2cd906a5-12e2-11dc-9fed-001143a055f9");
        public static class D2D1GeometrySink { public const int AddLine = 10, AddBezier = 11, AddQuadraticBezier = 12, AddQuadraticBeziers = 13, AddArc = 14; }
        public static readonly Guid IdD2D1GeometrySink = new("2cd9069f-12e2-11dc-9fed-001143a055f9");
        public static class D2D1SimplifiedGeometrySink { public const int SetFillMode = 3, SetSegmentFlags = 4, BeginFigure = 5, AddLines = 6, AddBeziers = 7, EndFigure = 8, Close = 9; }
        public static readonly Guid IdD2D1SimplifiedGeometrySink = new("2cd9069e-12e2-11dc-9fed-001143a055f9");
        public static class D2D1TransformedGeometry { public const int GetSourceGeometry = 17, GetTransform = 18; }
        public static readonly Guid IdD2D1TransformedGeometry = new("2cd906bb-12e2-11dc-9fed-001143a055f9");
        public static class D2D1RectangleGeometry { public const int GetRect = 17; }
        public static readonly Guid IdD2D1RectangleGeometry = new("2cd906a2-12e2-11dc-9fed-001143a055f9");
        public static class D2D1CommandList { public const int Stream = 4, Close = 5; }
        public static readonly Guid IdD2D1CommandList = new("b4f34a19-2383-4d76-94f6-ec343657c3dc");
        public static class D2D1Effect { public const int SetInput = 14, SetInputCount = 15, GetInput = 16, GetInputCount = 17, GetOutput = 18; }
        public static readonly Guid IdD2D1Effect = new("28211a43-7d89-476f-8181-2d6159b220ad");
        public static class D2D1Properties { public const int GetPropertyCount = 3, GetPropertyName = 4, GetPropertyNameLength = 5, GetType = 6, GetPropertyIndex = 7, SetValueByName = 8, SetValue = 9, GetValueByName = 10, GetValue = 11, GetValueSize = 12, GetSubProperties = 13; }
        public static readonly Guid IdD2D1Properties = new("483473d7-cd46-4f9d-9d3a-3112aa80159d");
        public static class D2D1ColorContext { public const int GetColorSpace = 4, GetProfileSize = 5, GetProfile = 6; }
        public static readonly Guid IdD2D1ColorContext = new("1c4820bb-5771-4518-a581-2fe4dd0ec657");
        public static class D2D1Layer { public const int GetSize = 4; }
        public static readonly Guid IdD2D1Layer = new("2cd9069b-12e2-11dc-9fed-001143a055f9");
        public static class D2D1StrokeStyle { public const int GetStartCap = 4, GetEndCap = 5, GetDashCap = 6, GetMiterLimit = 7, GetLineJoin = 8, GetDashOffset = 9, GetDashStyle = 10, GetDashesCount = 11, GetDashes = 12; }
        public static readonly Guid IdD2D1StrokeStyle = new("2cd9069d-12e2-11dc-9fed-001143a055f9");
        public static class D2D1GradientStopCollection { public const int GetGradientStopCount = 4, GetGradientStops = 5, GetColorInterpolationGamma = 6, GetExtendMode = 7; }
        public static readonly Guid IdD2D1GradientStopCollection = new("2cd906a7-12e2-11dc-9fed-001143a055f9");
        public static class D2D1DrawingStateBlock { public const int GetDescription = 4, SetDescription = 5, SetTextRenderingParams = 6, GetTextRenderingParams = 7; }
        public static readonly Guid IdD2D1DrawingStateBlock = new("28506e39-ebf6-46a1-bb47-fd85565ab957");
        public static class D2D1DeviceContext1 { public const int CreateFilledGeometryRealization = 92, CreateStrokedGeometryRealization = 93, DrawGeometryRealization = 94; }
        public static readonly Guid IdD2D1DeviceContext1 = new("d37f57e4-6908-459f-a199-e72f24f79987");
        public static class D2D1DeviceContext2 { public const int CreateInk = 95, CreateInkStyle = 96, CreateGradientMesh = 97, CreateImageSourceFromWic = 98, CreateLookupTable3D = 99, CreateImageSourceFromDxgi = 100, GetGradientMeshWorldBounds = 101, DrawInk = 102, DrawGradientMesh = 103, DrawGdiMetafile = 104, CreateTransformedImageSource = 105; }
        public static readonly Guid IdD2D1DeviceContext2 = new("394ea6a3-0c34-4321-950b-6ca20f0be6c7");
        public static readonly Guid IdD2D1LookupTable3D = new("53dd9855-a3b0-4d5b-82e1-26e25c5e5797");
        public static class DWriteFactory { public const int GetSystemFontCollection = 3, CreateCustomFontCollection = 4, RegisterFontCollectionLoader = 5, UnregisterFontCollectionLoader = 6, CreateFontFileReference = 7, CreateCustomFontFileReference = 8, CreateFontFace = 9, CreateRenderingParams = 10, CreateMonitorRenderingParams = 11, CreateCustomRenderingParams = 12, RegisterFontFileLoader = 13, UnregisterFontFileLoader = 14, CreateTextFormat = 15, CreateTypography = 16, GetGdiInterop = 17, CreateTextLayout = 18, CreateGdiCompatibleTextLayout = 19, CreateEllipsisTrimmingSign = 20, CreateTextAnalyzer = 21, CreateNumberSubstitution = 22, CreateGlyphRunAnalysis = 23; }
        public static readonly Guid IdDWriteFactory = new("b859ee5a-d838-4b5b-a2e8-1adc7d93db48");
        public static class DWriteTextFormat { public const int SetTextAlignment = 3, SetParagraphAlignment = 4, SetWordWrapping = 5, SetReadingDirection = 6, SetFlowDirection = 7, SetIncrementalTabStop = 8, SetTrimming = 9, SetLineSpacing = 10, GetTextAlignment = 11, GetParagraphAlignment = 12, GetWordWrapping = 13, GetReadingDirection = 14, GetFlowDirection = 15, GetIncrementalTabStop = 16, GetTrimming = 17, GetLineSpacing = 18, GetFontCollection = 19, GetFontFamilyNameLength = 20, GetFontFamilyName = 21, GetFontWeight = 22, GetFontStyle = 23, GetFontStretch = 24, GetFontSize = 25, GetLocaleNameLength = 26, GetLocaleName = 27; }
        public static readonly Guid IdDWriteTextFormat = new("9c906818-31d7-4fd3-a151-7c5e225db55a");
        public static class DWriteTextLayout { public const int SetMaxWidth = 28, SetMaxHeight = 29, SetFontCollection = 30, SetFontFamilyName = 31, SetFontWeight = 32, SetFontStyle = 33, SetFontStretch = 34, SetFontSize = 35, SetUnderline = 36, SetStrikethrough = 37, SetDrawingEffect = 38, SetInlineObject = 39, SetTypography = 40, SetLocaleName = 41, GetMaxWidth = 42, GetMaxHeight = 43, GetFontCollection = 44, GetFontFamilyNameLength = 45, GetFontFamilyName = 46, GetFontWeight = 47, GetFontStyle = 48, GetFontStretch = 49, GetFontSize = 50, GetUnderline = 51, GetStrikethrough = 52, GetDrawingEffect = 53, GetInlineObject = 54, GetTypography = 55, GetLocaleNameLength = 56, GetLocaleName = 57, Draw = 58, GetLineMetrics = 59, GetMetrics = 60, GetOverhangMetrics = 61, GetClusterMetrics = 62, DetermineMinWidth = 63, HitTestPoint = 64, HitTestTextPosition = 65, HitTestTextRange = 66; }
        public static readonly Guid IdDWriteTextLayout = new("53737037-6d14-410b-9bfe-0b182bb70961");
        public static class DWriteFontCollection { public const int GetFontFamilyCount = 3, GetFontFamily = 4, FindFamilyName = 5, GetFontFromFontFace = 6; }
        public static readonly Guid IdDWriteFontCollection = new("a84cee02-3eea-4eee-a827-87c1a02a0fcc");
        public static class DWriteFontFamily { public const int GetFamilyNames = 6, GetFirstMatchingFont = 7, GetMatchingFonts = 8; }
        public static readonly Guid IdDWriteFontFamily = new("da20d8ef-812a-4c43-9802-62ec4abd7add");
        public static class DWriteFontList { public const int GetFontCollection = 3, GetFontCount = 4, GetFont = 5; }
        public static readonly Guid IdDWriteFontList = new("1a0d8438-1d97-4ec1-aef9-a2fb86ed6acb");
        public static class DWriteFont { public const int GetFontFamily = 3, GetWeight = 4, GetStretch = 5, GetStyle = 6, IsSymbolFont = 7, GetFaceNames = 8, GetInformationalStrings = 9, GetSimulations = 10, GetMetrics = 11, HasCharacter = 12, CreateFontFace = 13; }
        public static readonly Guid IdDWriteFont = new("acd16696-8c14-4f5d-877e-fe3fc1d32737");
        public static class DWriteFontFace { public const int GetType = 3, GetFiles = 4, GetIndex = 5, GetSimulations = 6, IsSymbolFont = 7, GetMetrics = 8, GetGlyphCount = 9, GetDesignGlyphMetrics = 10, GetGlyphIndices = 11, TryGetFontTable = 12, ReleaseFontTable = 13, GetGlyphRunOutline = 14, GetRecommendedRenderingMode = 15, GetGdiCompatibleMetrics = 16, GetGdiCompatibleGlyphMetrics = 17; }
        public static readonly Guid IdDWriteFontFace = new("5f49804d-7024-4d43-bfa9-d25984f53849");
        public static class DWriteGdiInterop { public const int CreateFontFromLOGFONT = 3, ConvertFontToLOGFONT = 4, ConvertFontFaceToLOGFONT = 5, CreateFontFaceFromHdc = 6, CreateBitmapRenderTarget = 7; }
        public static readonly Guid IdDWriteGdiInterop = new("1edd9491-9853-4299-898f-6432983b6f3a");
        public static class DWriteLocalizedStrings { public const int GetCount = 3, FindLocaleName = 4, GetLocaleNameLength = 5, GetLocaleName = 6, GetStringLength = 7, GetString = 8; }
        public static readonly Guid IdDWriteLocalizedStrings = new("08256209-099a-4b34-b86d-c22b110e7771");
        public static class DWriteTextRenderer { public const int DrawGlyphRun = 6, DrawUnderline = 7, DrawStrikethrough = 8, DrawInlineObject = 9; }
        public static readonly Guid IdDWriteTextRenderer = new("ef8a8135-5cc6-45fe-8825-c5a0724eb819");
        public static class DWritePixelSnapping { public const int IsPixelSnappingDisabled = 3, GetCurrentTransform = 4, GetPixelsPerDip = 5; }
        public static readonly Guid IdDWritePixelSnapping = new("eaf3a2da-ecf4-4d24-b644-b34f6842024b");
        public static class DWriteRenderingParams { public const int GetGamma = 3, GetEnhancedContrast = 4, GetClearTypeLevel = 5, GetPixelGeometry = 6, GetRenderingMode = 7; }
        public static readonly Guid IdDWriteRenderingParams = new("2f0da53a-2add-47cd-82ee-d9ec34688e75");
    }
}
