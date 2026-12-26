#version 440
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec4 aUv;
layout(location = 0) out vec3 vPos;
layout(location = 1) out vec3 vNormal;
layout(location = 2) out vec4 vUv;
layout(std140, binding = 0) uniform Frame {
    mat4 uMatrix;
    vec4 uEye;              // w: -1 where the rows of the target go down
    vec4 uPaint[3];
    vec4 uPaintSurface[3];
    vec4 uCursor;           // where the pointer is on the skin: u, v, radius, 1 + number of the texture (0 = nowhere)
    vec4 uLook;             // the skin without light on it, show the paint, how many texels go by at each one of the target
    vec4 uSizes;            // of the two skins, in texels
};
void main() {
    vPos = aPos;
    vNormal = aNormal;
    vUv = vec4(aUv.x, 1.0 - aUv.y, aUv.z, 1.0 - aUv.w);     // pictures have their first row at the top
    gl_Position = uMatrix * vec4(aPos, 1.0);
}
