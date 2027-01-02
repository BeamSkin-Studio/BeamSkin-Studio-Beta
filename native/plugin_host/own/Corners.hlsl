// The only vertex program of GpuOwn.cs: one large triangle that covers the whole area, with everything that a pixel program made for
// Direct2D expects to be told: where its pixel lies in the picture, and where that is in each of the textures it reads from.
cbuffer Places : register(b0)
{
    float4 area;            // x, y, width, height in the picture
    float4 from[8];         // x and y of the first pixel of a texture in the picture, 1 / its width, 1 / its height
};
struct Corner
{
    float4 at : SV_POSITION;
    float4 scene : SCENE_POSITION;
    float4 uv[8] : TEXCOORD0;
};
Corner main(uint number : SV_VertexID)
{
    Corner c;
    float2 p = float2(number == 1 ? 2 : 0, number == 2 ? 2 : 0);
    c.at = float4(p.x * 2 - 1, 1 - p.y * 2, 0, 1);
    float2 scene = area.xy + p * area.zw;
    c.scene = float4(scene, 0, 1);
    [unroll] for (int i = 0; i < 8; i++) c.uv[i] = float4((scene - from[i].xy) * from[i].zw, from[i].zw);
    return c;
}
