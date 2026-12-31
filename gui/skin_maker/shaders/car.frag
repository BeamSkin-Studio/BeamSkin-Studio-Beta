#version 440
layout(location = 0) in vec3 vPos;
layout(location = 1) in vec3 vNormal;
layout(location = 2) in vec4 vUv;
layout(location = 0) out vec4 oColor;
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
    vec4 uColor0, uColor1;      // base colour (linear), opacity
    vec4 uSurface0, uSurface1;  // roughness, metallic, clear coat, its roughness
    vec4 uCutout;               // alpha test, blended, glass, number of the skin's texture
    ivec4 uMaps;                // normal, ao, roughness, metallic: 0 none, 1 on UV set 0, 2 on UV set 1
    ivec4 uLayer;               // what each layer has, see the bits below
};
layout(binding = 2) uniform sampler2D tBase0;
layout(binding = 3) uniform sampler2D tMask0;
layout(binding = 4) uniform sampler2D tPalette0;
layout(binding = 5) uniform sampler2D tBase1;
layout(binding = 6) uniform sampler2D tMask1;
layout(binding = 7) uniform sampler2D tPalette1;
layout(binding = 8) uniform sampler2D tNormal;
layout(binding = 9) uniform sampler2D tAo;
layout(binding = 10) uniform sampler2D tRoughness;
layout(binding = 11) uniform sampler2D tMetallic;
layout(binding = 12) uniform sampler2D tFresh;      // the largest size of each tile of the skin that is up to date (red: colours, green: paint mask)

const int ON = 1, BASE = 2, BASE_UV1 = 4, BASE_SRGB = 8, LIVE = 16, MASK = 32, MASK_UV1 = 64, PALETTE = 128,
          PALETTE_UV1 = 256, LIVE_PALETTE = 512, PAINTED = 1024, SKIN = 2048;

vec3 linear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
vec3 display(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, 0.0), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }

struct Surface { vec3 color; float roughness, metallic, coat, coatRoughness, opacity; };
struct Steps { vec2 x, y; };
Steps first, second;                                // how the two UV sets go on to the next pixel

// Along the longer side of what a pixel covers, several looks at a sharper size. (There is no filter for that in Qt's
// graphics layer.) ``fresh``: the sharpest size that may be used.
vec4 look(sampler2D map, vec2 uv, Steps steps, float fresh, float most) {
    vec2 size = vec2(textureSize(map, 0));
    vec2 dx = steps.x * size, dy = steps.y * size;
    float x = dot(dx, dx), y = dot(dy, dy);
    float far = sqrt(max(x, y)), near = sqrt(min(x, y));
    float times = clamp(ceil(far / max(near, 1.0) - 0.25), 1.0, most);
    float level = max(log2(max(far / times, 1.0)), fresh);
    if (times < 1.5) return textureLod(map, uv, level);
    vec2 way = (x > y ? steps.x : steps.y) / times;
    vec4 sum = vec4(0.0);
    for (float i = 0.5 - 0.5 * times; i < 0.5 * times; i += 1.0) sum += textureLod(map, uv + way * i, level);
    return sum / times;
}
vec4 map(sampler2D what, bool other) { return other ? look(what, vUv.zw, second, 0.0, 4.0) : look(what, vUv.xy, first, 0.0, 4.0); }

// the skin's own textures are the editor's texels: premultiplied
vec4 live(sampler2D what, vec2 uv, Steps steps, int part) {
    ivec2 tiles = textureSize(tFresh, 0);
    vec4 of = texelFetch(tFresh, clamp(ivec2(fract(uv) * vec2(uSizes[int(uCutout.w) * 2], uSizes[int(uCutout.w) * 2 + 1]) / 256.0), ivec2(0), tiles - 1), 0) * 255.0;
    float fresh = part == 0 ? of.r : of.g;
    if (fresh > 20.0) return vec4(0.0);             // nothing of it is there yet
    vec4 t = look(what, uv, steps, fresh, 8.0);
    return t.a > 0.0 ? vec4(t.rgb / t.a, t.a) : vec4(0.0);
}

void layer(int bits, vec4 color, vec4 surface, sampler2D base, sampler2D mask, sampler2D palette, bool lowest, inout Surface s) {
    if ((bits & ON) == 0) return;
    vec3 c = color.rgb;
    vec4 around = surface;
    if ((bits & BASE) != 0) {
        vec4 t = (bits & LIVE) != 0 ? live(base, vUv.zw, second, 0) : map(base, (bits & BASE_UV1) != 0);
        if ((bits & LIVE_PALETTE) != 0) t.rgb = mix(vec3(1.0), t.rgb, t.a);    // on white, as in the mod (core/base_map.py)
        c *= (bits & BASE_SRGB) != 0 ? linear(t.rgb) : t.rgb;
    }
    if ((bits & PALETTE) != 0 && uLook.y > 0.5) {
        vec4 t = (bits & LIVE_PALETTE) != 0 ? live(palette, vUv.zw, second, 1) : map(palette, (bits & PALETTE_UV1) != 0);
        t.rgb = linear(t.rgb);
        vec4 w = vec4(t.rgb / (t.r + t.g + t.b + 1e-10) * t.a, 1.0 - t.a);
        c *= w.x * uPaint[0].rgb + w.y * uPaint[1].rgb + w.z * uPaint[2].rgb + vec3(w.w);
        around *= w.x * uPaintSurface[0] + w.y * uPaintSurface[1] + w.z * uPaintSurface[2] + vec4(w.w);
    } else if ((bits & PAINTED) != 0) {
        c *= uPaint[0].rgb;
    }
    float amount = color.a;
    if ((bits & MASK) != 0) amount *= map(mask, (bits & MASK_UV1) != 0).r;
    if (lowest) { s.opacity = amount; amount = 1.0; }
    else s.opacity = mix(s.opacity, amount, amount);
    s.color = mix(s.color, c, amount);
    s.roughness = mix(s.roughness, around.x, amount);
    s.metallic = mix(s.metallic, around.y, amount);
    s.coat = mix(s.coat, around.z, amount);
    s.coatRoughness = mix(s.coatRoughness, around.w, amount);
}

float box(vec2 p, vec2 size, float soft) {
    vec2 d = abs(p) - size;
    return 1.0 - smoothstep(-soft, soft, max(d.x, d.y));
}

// a studio: bright above, two long lamps at the ceiling and one at each side
vec3 studio(vec3 d, float roughness) {
    float soft = 0.04 + roughness * 0.9;
    // (the horizon stays light: at a flat angle every edge of the car mirrors it)
    vec3 c = mix(vec3(0.40, 0.405, 0.415), vec3(0.62, 0.64, 0.67), smoothstep(-0.05, 0.9, d.y));
    c = mix(c, vec3(0.10), 1.0 - smoothstep(-0.75 - roughness * 0.3, 0.0, d.y));
    if (d.y > 0.02) {
        vec2 p = d.xz / d.y;
        float fade = 1.0 / (1.0 + roughness * 3.0);
        c += vec3(2.6) * fade * (box(p - vec2(0.75, 0.0), vec2(0.16, 2.2), soft) + box(p + vec2(0.75, 0.0), vec2(0.16, 2.2), soft));
    }
    return c;
}

vec3 diffuse(vec3 n) {
    vec3 c = mix(vec3(0.34, 0.335, 0.33), vec3(0.86, 0.87, 0.89), n.y * 0.5 + 0.5);
    c += 0.42 * max(dot(n, normalize(vec3(0.55, 0.75, 0.45))), 0.0);
    c += 0.22 * max(dot(n, normalize(vec3(-0.7, 0.35, -0.5))), 0.0);
    return c;
}

vec3 mirrored(vec3 f0, float roughness, float facing) {        // Karis' fit of the split sum
    vec4 r = roughness * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
    float a = min(r.x * r.x, exp2(-9.28 * facing)) * r.x + r.y;
    vec2 ab = vec2(-1.04, 1.04) * a + r.zw;
    return f0 * ab.x + ab.y;
}

// Khronos' neutral tone mapping: colours stay what they are until they get very bright
vec3 toned(vec3 c) {
    float low = min(c.r, min(c.g, c.b));
    c -= low < 0.08 ? low - 6.25 * low * low : 0.04;
    float peak = max(c.r, max(c.g, c.b));
    const float start = 0.76;
    if (peak < start) return c;
    float d = 1.0 - start;
    float top = 1.0 - d * d / (peak + d - start);
    c *= top / peak;
    return mix(c, vec3(top), 1.0 - 1.0 / (0.15 * (peak - top) + 1.0));
}

void main() {
    first = Steps(dFdx(vUv.xy), dFdy(vUv.xy));
    second = Steps(dFdx(vUv.zw), dFdy(vUv.zw));
    vec3 px = dFdx(vPos), py = dFdy(vPos) * uEye.w;
    vec2 away = (vUv.zw - uCursor.xy) * vec2(uSizes[int(uCutout.w) * 2] / max(uSizes[int(uCutout.w) * 2 + 1], 1.0), 1.0);
    float far = length(away), width = max(fwidth(far) * 1.3, 1e-6);

    Surface s = Surface(vec3(0.0), 0.5, 0.0, 0.0, 0.05, 1.0);
    layer(uLayer.x, uColor0, uSurface0, tBase0, tMask0, tPalette0, true, s);
    layer(uLayer.y, uColor1, uSurface1, tBase1, tMask1, tPalette1, false, s);
    if (uCutout.x > 0.0 && s.opacity < uCutout.x) discard;
    if (uCutout.y > 0.5 && uCutout.z < 0.5 && s.opacity <= 0.004) discard;

    vec3 v = normalize(uEye.xyz - vPos);
    vec3 n = normalize(vNormal);
    if (dot(n, v) < 0.0 && !gl_FrontFacing) n = -n;
    if (dot(n, v) < 0.0) n = normalize(n - 1.02 * dot(n, v) * v);
    vec3 flatNormal = n;
    if (uMaps.x != 0) {
        bool other = uMaps.x == 2;
        vec2 t = map(tNormal, other).xy * 2.0 - 1.0;
        vec2 ux = other ? second.x : first.x, uy = (other ? second.y : first.y) * uEye.w;
        vec3 pyn = cross(py, n), nxp = cross(n, px);
        vec3 tangent = pyn * ux.x + nxp * uy.x, across = pyn * ux.y + nxp * uy.y;
        float size = inversesqrt(max(max(dot(tangent, tangent), dot(across, across)), 1e-20));
        n = normalize(tangent * size * t.x - across * size * t.y + n * sqrt(max(0.0, 1.0 - dot(t, t))));
    }
    float ao = uMaps.y != 0 ? map(tAo, uMaps.y == 2).r : 1.0;
    if (uMaps.z != 0) s.roughness *= map(tRoughness, uMaps.z == 2).r;
    if (uMaps.w != 0) s.metallic *= map(tMetallic, uMaps.w == 2).r;
    s.roughness = clamp(s.roughness, 0.03, 1.0);

    float facing = clamp(dot(n, v), 0.0, 1.0);
    float shade = ao * mix(0.55, 1.0, smoothstep(0.0, 0.45, vPos.y));
    vec3 light = s.color * (1.0 - s.metallic) * diffuse(n) * shade;
    light += studio(reflect(-v, n), s.roughness) * mirrored(mix(vec3(0.04), s.color, s.metallic), s.roughness, facing) * shade;
    if (s.coat > 0.0) {
        float f = 0.04 + 0.96 * pow(1.0 - clamp(dot(flatNormal, v), 0.0, 1.0), 5.0);
        f *= s.coat;
        light = light * (1.0 - f) + studio(reflect(-v, flatNormal), s.coatRoughness) * f * shade;
    }
    float alpha = 1.0;
    if (uCutout.z > 0.5) {                                      // glass
        float f = 0.05 + 0.95 * pow(1.0 - facing, 5.0);
        light = studio(reflect(-v, n), 0.05) * f + vec3(0.012);
        alpha = clamp(0.42 + f, 0.0, 1.0);
    } else if (uCutout.y > 0.5) {
        alpha = s.opacity;
    }
    vec3 shown = display(toned(light * 0.86));
    bool skin = ((uLayer.x | uLayer.y) & SKIN) != 0;
    if (uLook.x > 0.5 && skin) shown = display(s.color);
    if (uCursor.w > 0.5 && skin && int(uCursor.w) == int(uCutout.w) + 1) {
        float radius = max(uCursor.z, width * 5.0);
        float ring = 1.0 - smoothstep(0.0, width * 1.2, abs(far - radius));
        float outer = 1.0 - smoothstep(0.0, width * 1.2, abs(far - radius - width * 1.6));
        shown = mix(mix(shown, vec3(0.0), outer * 0.8), vec3(1.0), ring);
    }
    oColor = vec4(shown, alpha);
}
