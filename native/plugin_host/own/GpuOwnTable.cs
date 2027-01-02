// Made by a small script, not written by hand. (The effects that Direct2D has: their numbers, how many inputs they take, and the names, kinds and first
// values of their settings, as Windows itself tells them.)
using System;
using System.Collections.Generic;
using System.Linq;
namespace PaintDotNet.Direct2D1
{
    static class Known
    {
        internal sealed class Setting { internal string Name; internal DeviceEffectPropertyType Type; internal byte[] First; }
        internal sealed class Entry { internal string Name; internal int Inputs, Least, Most; internal Setting[] Settings; }
        static readonly string[] _all =
        {
            "2DAffineTransform|6aa97485-6354-4cfc-908c-e4a74f62c96c|1|1|1|InterpolationMode:11:01000000|BorderMode:11:00000000|TransformMatrix:14:0000803f00000000000000000000803f0000000000000000|Sharpness:5:00000000",
            "3DPerspectiveTransform|c2844d0b-3d86-46e7-85ba-526c9240f3fb|1|1|1|InterpolationMode:11:01000000|BorderMode:11:00000000|Depth:5:00007a44|PerspectiveOrigin:6:0000000000000000|LocalOffset:7:000000000000000000000000|GlobalOffset:7:000000000000000000000000|RotationOrigin:7:000000000000000000000000|Rotation:7:000000000000000000000000",
            "3DTransform|e8467b04-ec61-4b8a-b5de-d4d73debea5a|1|1|1|InterpolationMode:11:01000000|BorderMode:11:00000000|TransformMatrix:16:0000803f000000000000000000000000000000000000803f000000000000000000000000000000000000803f000000000000000000000000000000000000803f",
            "ArithmeticComposite|fc151437-049a-4784-a24a-f1c4daf20987|2|2|2|Coefficients:8:0000803f000000000000000000000000|ClampOutput:2:00000000",
            "Atlas|913e2be4-fdcf-4fe2-a5f0-2454f14ff408|1|1|1|InputRect:8:00000000000000000000807f0000807f|InputPaddingRect:8:00000000000000000000807f0000807f",
            "BitmapSource|5fb6c24d-c6dd-4231-9404-50f4d5c3252d|0|0|0|WicBitmapSource:10:0000000000000000|Scale:6:0000803f0000803f|InterpolationMode:11:01000000|EnableDPICorrection:2:00000000|AlphaMode:11:01000000|Orientation:11:01000000",
            "Blend|81c5b77b-13f8-4cdd-ad20-c890547ac65d|2|2|2|Mode:11:00000000",
            "Border|2a2d49c0-4acf-43c7-8c6a-7c4a27874d27|1|1|1|EdgeModeX:11:00000000|EdgeModeY:11:00000000",
            "Brightness|8cea8d1e-77b0-4986-b3b9-2f0c0eae7887|1|1|1|WhitePoint:6:0000803f0000803f|BlackPoint:6:0000000000000000",
            "ColorManagement|1a28524c-fdd6-4aa4-ae8f-837eb8267b37|1|1|1|SourceColorContext:18:0000000000000000|SourceRenderingIntent:11:00000000|DestinationColorContext:18:0000000000000000|DestinationRenderingIntent:11:00000000|AlphaMode:11:01000000|Quality:11:01000000",
            "ColorMatrix|921f03d6-641c-47df-852d-b4bb6153ae11|1|1|1|ColorMatrix:17:0000803f000000000000000000000000000000000000803f000000000000000000000000000000000000803f000000000000000000000000000000000000803f00000000000000000000000000000000|AlphaMode:11:01000000|ClampOutput:2:00000000",
            "Composite|48fc9f51-f6ac-48f1-8b58-3b28ac46f76d|2|1|-1|Mode:11:00000000",
            "ConvolveMatrix|407f8c08-5533-4331-a341-23cc3877843e|1|1|1|KernelUnitLength:6:0000803f0000803f|ScaleMode:11:01000000|KernelSizeX:3:03000000|KernelSizeY:3:03000000|KernelMatrix:9:000000000000000000000000000000000000803f00000000000000000000000000000000|Divisor:5:0000803f|Bias:5:00000000|KernelOffset:6:0000000000000000|PreserveAlpha:2:00000000|BorderMode:11:00000000|ClampOutput:2:00000000",
            "Crop|e23f7110-0e9a-4324-af47-6a2c0c46f35b|1|1|1|Rect:8:000080ff000080ff0000807f0000807f|BorderMode:11:00000000",
            "DirectionalBlur|174319a6-58e9-49b2-bb63-caf2c811a3db|1|1|1|StandardDeviation:5:00004040|Angle:5:00000000|Optimization:11:01000000|BorderMode:11:00000000",
            "DiscreteTransfer|90866fcd-488e-454b-af06-e5041b66c36c|1|1|1|RedTable:9:000000000000803f|RedDisable:2:00000000|GreenTable:9:000000000000803f|GreenDisable:2:00000000|BlueTable:9:000000000000803f|BlueDisable:2:00000000|AlphaTable:9:000000000000803f|AlphaDisable:2:00000000|ClampOutput:2:00000000",
            "DisplacementMap|edc48364-0417-4111-9450-43845fa9f890|2|2|2|Scale:5:00000000|XChannelSelect:11:03000000|YChannelSelect:11:03000000",
            "DistantDiffuse|3e7efd62-a32d-46d4-a83c-5278889ac954|1|1|1|Azimuth:5:00000000|Elevation:5:00000000|DiffuseConstant:5:0000803f|SurfaceScale:5:0000803f|Color:7:0000803f0000803f0000803f|KernelUnitLength:6:0000803f0000803f|ScaleMode:11:01000000",
            "DistantSpecular|428c1ee5-77b8-4450-8ab5-72219c21abda|1|1|1|Azimuth:5:00000000|Elevation:5:00000000|SpecularExponent:5:0000803f|SpecularConstant:5:0000803f|SurfaceScale:5:0000803f|Color:7:0000803f0000803f0000803f|KernelUnitLength:6:0000803f0000803f|ScaleMode:11:01000000",
            "DpiCompensation|6c26c5c7-34e0-46fc-9cfd-e5823706e228|1|1|1|InterpolationMode:11:01000000|BorderMode:11:00000000|InputDpi:6:0000c0420000c042",
            "Flood|61c23c20-ae69-4d8e-94cf-50078df638f2|0|0|0|Color:8:0000000000000000000000000000803f",
            "GammaTransfer|409444c4-c419-41a0-b0c1-8cd0c0a18e42|1|1|1|RedAmplitude:5:0000803f|RedExponent:5:0000803f|RedOffset:5:00000000|RedDisable:2:00000000|GreenAmplitude:5:0000803f|GreenExponent:5:0000803f|GreenOffset:5:00000000|GreenDisable:2:00000000|BlueAmplitude:5:0000803f|BlueExponent:5:0000803f|BlueOffset:5:00000000|BlueDisable:2:00000000|AlphaAmplitude:5:0000803f|AlphaExponent:5:0000803f|AlphaOffset:5:00000000|AlphaDisable:2:00000000|ClampOutput:2:00000000",
            "GaussianBlur|1feb6d69-2fe6-4ac9-8c58-1d7f93e7a6a5|1|1|1|StandardDeviation:5:00004040|Optimization:11:01000000|BorderMode:11:00000000",
            "Scale|9daf9369-3846-4d0e-a44e-0c607934a5d7|1|1|1|Scale:6:0000803f0000803f|CenterPoint:6:0000000000000000|InterpolationMode:11:01000000|BorderMode:11:00000000|Sharpness:5:00000000",
            "Histogram|881db7d0-f7ee-4d4d-a6d2-4697acc66ee8|1|1|1|NumBins:3:00010000|ChannelSelect:11:00000000|HistogramOutput:9:",
            "HueRotation|0f4458ec-4b32-491b-9e85-bd73f44d3eb6|1|1|1|Angle:5:00000000",
            "LinearTransfer|ad47c8fd-63ef-4acc-9b51-67979c036c06|1|1|1|RedYIntercept:5:00000000|RedSlope:5:0000803f|RedDisable:2:00000000|GreenYIntercept:5:00000000|GreenSlope:5:0000803f|GreenDisable:2:00000000|BlueYIntercept:5:00000000|BlueSlope:5:0000803f|BlueDisable:2:00000000|AlphaYIntercept:5:00000000|AlphaSlope:5:0000803f|AlphaDisable:2:00000000|ClampOutput:2:00000000",
            "LuminanceToAlpha|41251ab7-0beb-46f8-9da7-59e93fcce5de|1|1|1",
            "Morphology|eae6c40d-626a-4c2d-bfcb-391001abe202|1|1|1|Mode:11:00000000|Width:3:01000000|Height:3:01000000",
            "OpacityMetadata|6c53006a-4450-4199-aa5b-ad1656fece5e|1|1|1|InputOpaqueRect:8:000080ff000080ff0000807f0000807f",
            "PointDiffuse|b9e303c3-c08c-4f91-8b7b-38656bc48c20|1|1|1|LightPosition:7:000000000000000000000000|DiffuseConstant:5:0000803f|SurfaceScale:5:0000803f|Color:7:0000803f0000803f0000803f|KernelUnitLength:6:0000803f0000803f|ScaleMode:11:01000000",
            "PointSpecular|09c3ca26-3ae2-4f09-9ebc-ed3865d53f22|1|1|1|LightPosition:7:000000000000000000000000|SpecularExponent:5:0000803f|SpecularConstant:5:0000803f|SurfaceScale:5:0000803f|Color:7:0000803f0000803f0000803f|KernelUnitLength:6:0000803f0000803f|ScaleMode:11:01000000",
            "Premultiply|06eab419-deed-4018-80d2-3e1d471adeb2|1|1|1",
            "Saturation|5cb2d9cf-327d-459f-a0ce-40c0b2086bf7|1|1|1|Saturation:5:0000003f",
            "Shadow|c67ea361-1863-4e69-89db-695d3e9a5b6b|1|1|1|BlurStandardDeviation:5:00004040|Color:8:0000000000000000000000000000803f|Optimization:11:01000000",
            "SpotDiffuse|818a1105-7932-44f4-aa86-08ae7b2f2c93|1|1|1|LightPosition:7:000000000000000000000000|PointsAt:7:000000000000000000000000|Focus:5:0000803f|LimitingConeAngle:5:0000b442|DiffuseConstant:5:0000803f|SurfaceScale:5:0000803f|Color:7:0000803f0000803f0000803f|KernelUnitLength:6:0000803f0000803f|ScaleMode:11:01000000",
            "SpotSpecular|edae421e-7654-4a37-9db8-71acc1beb3c1|1|1|1|LightPosition:7:000000000000000000000000|PointsAt:7:000000000000000000000000|Focus:5:0000803f|LimitingConeAngle:5:0000b442|SpecularExponent:5:0000803f|SpecularConstant:5:0000803f|SurfaceScale:5:0000803f|Color:7:0000803f0000803f0000803f|KernelUnitLength:6:0000803f0000803f|ScaleMode:11:01000000",
            "TableTransfer|5bf818c3-5e43-48cb-b631-868396d6a1d4|1|1|1|RedTable:9:000000000000803f|RedDisable:2:00000000|GreenTable:9:000000000000803f|GreenDisable:2:00000000|BlueTable:9:000000000000803f|BlueDisable:2:00000000|AlphaTable:9:000000000000803f|AlphaDisable:2:00000000|ClampOutput:2:00000000",
            "Tile|b0784138-3b76-4bc5-b13b-0fa2ad02659f|1|1|1|Rect:8:00000000000000000000c8420000c842",
            "Turbulence|cf2bb6ae-889a-4ad7-ba29-a2fd732c9fc9|0|0|0|Offset:6:0000000000000000|Size:6:0000004400000044|BaseFrequency:6:0ad7233c0ad7233c|NumOctaves:3:01000000|Seed:4:00000000|Noise:11:00000000|Stitchable:2:00000000",
            "UnPremultiply|fb9ac489-ad8d-41ed-9999-bb6347d110f7|1|1|1",
            "YCbCr|99503cc1-66c7-45c9-a875-8ad8a7914401|2|2|2|ChromaSubsampling:11:00000000|TransformMatrix:14:0000803f00000000000000000000803f0000000000000000|InterpolationMode:11:01000000",
            "Contrast|b648a78a-0ed5-4f80-a94a-8e825aca6b77|1|1|1|Contrast:5:00000000|ClampInput:2:00000000",
            "RgbToHue|23f3e5ec-91e8-4d3d-ad0a-afadc1004aa1|1|1|1|OutputColorSpace:11:00000000",
            "HueToRgb|7b78a6bd-0141-4def-8a52-6356ee0cbdd5|1|1|1|InputColorSpace:11:00000000",
            "ChromaKey|74c01f5b-2a0d-408c-88e2-c7a3c7197742|1|1|1|Color:7:000000000000000000000000|Tolerance:5:cdcccc3d|InvertAlpha:2:00000000|Feather:2:00000000",
            "Emboss|b1c5eb2b-0348-43f0-8107-4957cacba2ae|1|1|1|Height:5:0000803f|Direction:5:00000000",
            "Exposure|b56c8cfa-f634-41ee-bee0-ffa617106004|1|1|1|ExposureValue:5:00000000",
            "Grayscale|36dde0eb-3725-42e0-836d-52fb20aee644|1|1|1",
            "Invert|e0c3784d-cb39-4e84-b6fd-6b72f0810263|1|1|1",
            "Posterize|2188945e-33a3-4366-b7bc-086bd02d0884|1|1|1|RedValueCount:3:04000000|GreenValueCount:3:04000000|BlueValueCount:3:04000000",
            "Sepia|3a1af410-5f1d-4dbe-84df-915da79b7153|1|1|1|Intensity:5:0000003f|AlphaMode:11:01000000",
            "Sharpen|c9b887cb-c5ff-4dc5-9779-273dcf417c7d|1|1|1|Sharpness:5:00000000|Threshold:5:00000000",
            "Straighten|4da47b12-79a3-4fb0-8237-bbc3b2a4de08|1|1|1|Angle:5:00000000|MaintainSize:2:00000000|ScaleMode:11:01000000",
            "TemperatureTint|89176087-8af9-4a08-aeb1-895f38db1766|1|1|1|Temperature:5:00000000|Tint:5:00000000",
            "Vignette|c00c40be-5e67-4ca3-95b4-f4b02c115135|1|1|1|Color:8:0000000000000000000000000000803f|TransitionSize:5:cdcccc3d|Strength:5:0000003f",
            "EdgeDetection|eff583ca-cb07-4aa9-ac5d-2cc44c76460f|1|1|1|Strength:5:0000003f|BlurRadius:5:00000000|Mode:11:00000000|OverlayEdges:2:00000000|AlphaMode:11:01000000",
            "HighlightsShadows|cadc8384-323f-4c7e-a361-2e2b24df6ee4|1|1|1|Highlights:5:00000000|Shadows:5:00000000|Clarity:5:00000000|InputGamma:11:01000000|MaskBlurRadius:5:0000a03f",
            "LookupTable3D|349e0eda-0088-4a79-9ca3-c7e300202020|1|1|1|Lut:10:0000000000000000|AlphaMode:11:01000000",
            "Opacity|811d79a4-de28-4454-8094-c64685f8bd4c|1|1|1|Opacity:5:0000803f",
            "AlphaMask|c80ecff0-3fd5-4f05-8328-c5d1724b4f0a|2|2|2",
            "CrossFade|12f575e8-4db1-485f-9a84-03a07dd3829f|2|2|2|Weight:5:0000003f",
            "Tint|36312b17-f7dd-4014-915d-ffca768cf211|1|1|1|Color:8:0000803f0000803f0000803f0000803f|ClampOutput:2:00000000",
            "WhiteLevelAdjustment|44a1cadb-6cdd-4818-8ff4-26c1cfe95bdb|1|1|1|InputWhiteLevel:5:0000a042|OutputWhiteLevel:5:0000a042",
            "HdrToneMap|7b0b748d-4610-4486-a90c-999d9a2e2b11|1|1|1|InputMaxLuminance:5:00007a45|OutputMaxLuminance:5:00009643|DisplayMode:11:00000000",
        };
        internal static readonly Dictionary<Guid, Entry> All = _all.Select(l => l.Split('|')).ToDictionary(p => new Guid(p[1]), p => new Entry
        {
            Name = p[0], Inputs = int.Parse(p[2]), Least = int.Parse(p[3]), Most = p[4] == "-1" ? int.MaxValue : int.Parse(p[4]),
            Settings = p.Skip(5).Select(s => s.Split(':')).Select(s => new Setting { Name = s[0], Type = (DeviceEffectPropertyType)int.Parse(s[1]), First = Convert.FromHexString(s[2]) }).ToArray(),
        });
    }
}
