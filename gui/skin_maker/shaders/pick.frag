#version 440
layout(location = 0) in vec3 vPos;
layout(location = 1) in vec4 vUv;
layout(location = 2) flat in float vPart;
layout(location = 0) out vec4 oUv;
layout(location = 1) out vec4 oPos;
void main() { oUv = vec4(vUv.zw, vPart, 1.0); oPos = vec4(vPos, 1.0); }
