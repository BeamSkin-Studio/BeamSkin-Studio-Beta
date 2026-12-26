#version 440
layout(location = 0) in vec2 vAt;
layout(location = 0) out vec4 oColor;
layout(std140, binding = 0) uniform Floor {
    mat4 uMatrix;
    vec4 uFloor;
};
void main() {
    vec2 d = abs(vAt) - uFloor.zw * 0.82;
    float away = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
    float shadow = 0.62 * (1.0 - smoothstep(-0.55, 0.75, away));
    float edge = 1.0 - smoothstep(uFloor.y * 0.25, uFloor.y, length(vAt));
    oColor = vec4(mix(vec3(0.205, 0.215, 0.235), vec3(0.03), shadow), edge * mix(0.75, 1.0, shadow));
}
