#version 440
// Which tiles of the skin are in sight, and at which size: column, row, size, 1 + number of the texture.
layout(location = 0) in vec3 vPos;
layout(location = 1) in vec3 vNormal;
layout(location = 2) in vec4 vUv;
layout(location = 0) out vec4 oNeed;
layout(std140, binding = 0) uniform Frame {
    mat4 uMatrix;
    vec4 uEye;
    vec4 uPaint[3];
    vec4 uPaintSurface[3];
    vec4 uCursor;
    vec4 uLook;
    vec4 uSizes;
};
layout(std140, binding = 1) uniform Material {
    vec4 uColor0, uColor1;
    vec4 uSurface0, uSurface1;
    vec4 uCutout;
    ivec4 uMaps;
    ivec4 uLayer;
};
void main() {
    int which = int(uCutout.w);
    vec2 size = vec2(uSizes[which * 2], uSizes[which * 2 + 1]);
    vec2 dx = dFdx(vUv.zw) * size / uLook.z, dy = dFdy(vUv.zw) * size / uLook.z;
    float x = dot(dx, dx), y = dot(dy, dy);
    float far = sqrt(max(x, y)), near = sqrt(min(x, y));
    float level = floor(log2(max(far / clamp(ceil(far / max(near, 1.0) - 0.25), 1.0, 8.0), 1.0)));
    vec2 tile = floor(fract(vUv.zw) * size / 256.0);
    bool skin = ((uLayer.x | uLayer.y) & 2048) != 0;
    oNeed = skin ? vec4(tile / 255.0, level / 255.0, float(which + 1) / 255.0) : vec4(0.0);
}
