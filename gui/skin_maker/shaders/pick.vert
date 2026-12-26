#version 440
layout(location = 0) in vec3 aPos;
layout(location = 2) in vec4 aUv;
layout(location = 3) in float aPart;
layout(location = 0) out vec3 vPos;
layout(location = 1) out vec4 vUv;
layout(location = 2) flat out float vPart;
layout(std140, binding = 0) uniform Spot { mat4 uMatrix; };
void main() {
    vPos = aPos;
    vUv = vec4(aUv.x, 1.0 - aUv.y, aUv.z, 1.0 - aUv.w);
    vPart = aPart;
    gl_Position = uMatrix * vec4(aPos, 1.0);
}
