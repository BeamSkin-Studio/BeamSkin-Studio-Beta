/////////////////////////////////////////////////////////////////////////////////
// Paint.NET                                                                   //
// Copyright (C) dotPDN LLC, Rick Brewster, Tom Jackson, and contributors.     //
// Portions Copyright (C) Microsoft Corporation. All Rights Reserved.          //
// See src/Resources/Files/License.txt for full licensing and attribution      //
// details.                                                                    //
// .                                                                           //
/////////////////////////////////////////////////////////////////////////////////

using System;

namespace PaintDotNet
{
    public enum ResamplingAlgorithm
    {
        NearestNeighbor = 0, Bilinear = 1, LinearLowQuality = 1, Bicubic = 2, Cubic = 2, SuperSampling = 3, AdaptiveBestQuality = 3, Fant = 4, Linear = 5, AdaptiveFast = 6, AdaptiveBestPerformance = 6, Lanczos3 = 7,
        CubicSmooth = 8, AdaptiveHighQuality = 9
    }
}
