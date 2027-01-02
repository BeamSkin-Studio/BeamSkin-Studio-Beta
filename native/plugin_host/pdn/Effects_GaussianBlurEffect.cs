/////////////////////////////////////////////////////////////////////////////////
// Paint.NET                                                                   //
// Copyright (C) dotPDN LLC, Rick Brewster, Tom Jackson, and contributors.     //
// Portions Copyright (C) Microsoft Corporation. All Rights Reserved.          //
// See src/Resources/Files/License.txt for full licensing and attribution      //
// details.                                                                    //
// .                                                                           //
/////////////////////////////////////////////////////////////////////////////////

using PaintDotNet.IndirectUI;
using PaintDotNet.PropertySystem;
using PaintDotNet.SystemLayer;
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;

namespace PaintDotNet.Effects
{
    public sealed class GaussianBlurEffect
        : InternalPropertyBasedEffect
    {
        public enum PropertyNames
        {
            Radius = 0
        }

        public static string StaticName
        {
            get
            {
                return PdnResources.GetString("BlurEffect.Name");
            }
        }

        public static Image StaticImage
        {
            get
            {
                return PdnResources.GetImageResource("Icons.BlurEffect.png").Reference;
            }
        }


        public GaussianBlurEffect()
            : base(StaticName,
                   StaticImage,
                   SubmenuNames.Blurs,
                   EffectFlags.Configurable)
        {
        }

        protected override PropertyCollection OnCreatePropertyCollection()
        {
            List<Property> props = new List<Property>();

            props.Add(new Int32Property(PropertyNames.Radius, 2, 0, 200));

            return new PropertyCollection(props);
        }

        protected override ControlInfo OnCreateConfigUI(PropertyCollection props)
        {
            ControlInfo configUI = CreateDefaultConfigUI(props);

            // TODO: add units text property to slider?
            configUI.SetPropertyControlValue(PropertyNames.Radius, ControlInfoPropertyNames.DisplayName, PdnResources.GetString("BlurEffect.ConfigDialog.SliderLabel"));
            //aecg.SliderUnitsName = PdnResources.GetString("BlurEffect.ConfigDialog.SliderUnitsName");

            return configUI;
        }

        public static int[] CreateGaussianBlurRow(int amount)
        {
            int size = 1 + (amount * 2);
            int[] weights = new int[size];

            for (int i = 0; i <= amount; ++i)
            {
                // 1 + aa - aa + 2ai - ii
                weights[i] = 16 * (i + 1);
                weights[weights.Length - i - 1] = weights[i];
            }

            return weights;
        }

        [Obsolete("Do not use this method. It will be removed in a future release.")]
        public static int[][] CreateGaussianBlurMatrix(int amount)
        {
            int size = 1 + (amount * 2);
            int center = size / 2;
            int[][] weights = new int[size][];

            for (int i = 0; i < size; ++i)
            {
                weights[i] = new int[size];

                for (int j = 0; j < size; ++j)
                {
                    weights[i][j] = (int)(16 * Math.Sqrt(((j - center) * (j - center)) + ((i - center) * (i - center))));
                }
            }

            int max = 0;
            for (int i = 0; i < size; ++i)
            {
                for (int j = 0; j < size; ++j)
                {
                    if (weights[i][j] > max)
                    {
                        max = weights[i][j];
                    }
                }
            }

            for (int i = 0; i < size; ++i)
            {
                for (int j = 0; j < size; ++j)
                {
                    weights[i][j] = max - weights[i][j];
                }
            }

            return weights;
        }

        private int radius;

        protected override void OnSetRenderInfo(PropertyBasedEffectConfigToken newToken, RenderArgs dstArgs, RenderArgs srcArgs)
        {
            this.radius = newToken.GetProperty<Int32Property>(PropertyNames.Radius).Value;
            base.OnSetRenderInfo(newToken, dstArgs, srcArgs);
        }

        protected override unsafe void OnRender(Rectangle[] rois, int startIndex, int length)
        {
            if (this.radius == 0)
            {
                for (int ri = startIndex; ri < startIndex + length; ++ri)
                {
                    DstArgs.Surface.CopySurface(SrcArgs.Surface, rois[ri].Location, rois[ri]);
                }

                return;
            }

            for (int ri = startIndex; ri < startIndex + length; ++ri)
            {
                // (changed for BeamSkin Studio: rounded like Paint.NET does it today, opacity counted once, and as fast with every radius)
                Triangle.Blur(SrcArgs.Surface, DstArgs.Surface, rois[ri], this.radius);
            }
        }
    }
}
