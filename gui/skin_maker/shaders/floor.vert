#version 440
layout(location = 0) in vec2 aAt;
layout(location = 0) out vec2 vAt;
layout(std140, binding = 0) uniform Floor {
    mat4 uMatrix;
    vec4 uFloor;            // height, how far it goes, half the car's width and length
};
void main() { vAt = aAt * uFloor.y; gl_Position = uMatrix * vec4(vAt.x, uFloor.x, vAt.y, 1.0); }
