# -*- coding: utf-8 -*-
"""
SOROMA V7.1  -  Panda3D ile blok dunyasi
(ek dosya YOK: dokular, ikonlar, modeller, portallar hep kodla uretilir)

Kurulum : pip install panda3d
Calistir: python soroma.py

Kontroller
  WASD yuru | Shift kos | Space ziplama / yuzme | Fare bak
  Sol tik (basili tut) kir / vur | Sag tik blok koy, masa-ocak ac
  1-9 / tekerlek: slot sec | E envanter+uretim+zirh+gelistirme | F5 3. sahis | R bastan basla
  Q esya at (Shift+Q hepsi) | sandiga sag tik: ganimet
  F (yaratici): ucma | ESC duraklat | X aractan in | F7 shader (Kapali/Normal/Yuksek)
  Araclar: Araba, Ucak, Uzay Mekigi (Ay ve Sirius A icin Roket Yakiti + Uzay Kaski)

Portallar (cerceve MC bicimi: ici bos 2-8 genis, 3-8 yuksek, koseler gerekmez)
  Nether portali : ODUN (kutuk/tahta) cerceve -> Nether  (netherit burada)
  Boliga portali : TAS (tas/kaldirim) cerceve -> Boliga  (groyum burada)
  End portali    : 12 DEMIR CEVHERI, yerde 5x5 halka (koseler yok), ici 3x3 bos -> End (ejder)
  Eve donus      : KOMUR BLOGU cerceve (nether gibi) -> ana dunya (Nether/Boliga/End'de)
  Ejder olunce ortada portal acilir -> End Ulkesi (enderium burada)
Cerceve tamamlaninca portal kendiliginden acilir; icine gir.
"""
import sys, os, math, time, gc, random, pickle, zlib
from array import array
from panda3d.core import loadPrcFileData

loadPrcFileData("", """
window-title Soroma V7.0
win-size 1100 620
sync-video 1
framebuffer-multisample 0
multisamples 0
gl-check-errors 0
audio-library-name null
""")

from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from direct.gui.DirectGui import DirectFrame, DirectButton
from direct.gui import DirectGuiGlobals as DGG
from panda3d.core import (Geom, GeomNode, GeomVertexFormat, GeomVertexArrayFormat,
                          GeomVertexData, GeomVertexWriter, GeomTriangles,
                          InternalName, LineSegs, Fog, WindowProperties, TextNode,
                          KeyboardButton, MouseButton, NodePath, PNMImage, Texture,
                          SamplerState, ClockObject, CardMaker, TextureStage, Shader, Vec2, Vec3,
                          GeomPoints)
try:
    from direct.filter.FilterManager import FilterManager
except Exception:
    FilterManager = None

# ===================================================================== SHADER (GLSL 1.20, dosyasiz)
WORLD_VS = """#version 120
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
attribute vec4 p3d_Vertex;
attribute vec4 p3d_Color;
attribute vec2 p3d_MultiTexCoord0;
varying vec4 vcol;
varying vec2 uv;
varying vec3 wpos;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    vcol = p3d_Color;
    uv = p3d_MultiTexCoord0;
    wpos = (p3d_ModelMatrix * p3d_Vertex).xyz;
}
"""

WORLD_FS = """#version 120
uniform sampler2D p3d_Texture0;
uniform sampler2D nrm;
uniform vec4 p3d_ColorScale;
uniform vec3 sunDir;
uniform vec3 sunCol;
uniform vec3 ambCol;
uniform vec3 camPos;
uniform vec3 fogCol;
uniform vec2 fogRange;
uniform float nightF;
varying vec4 vcol;
varying vec2 uv;
varying vec3 wpos;

mat3 cotangent_frame(vec3 N, vec3 p, vec2 tuv) {
    vec3 dp1 = dFdx(p);
    vec3 dp2 = dFdy(p);
    vec2 duv1 = dFdx(tuv);
    vec2 duv2 = dFdy(tuv);
    vec3 dp2perp = cross(dp2, N);
    vec3 dp1perp = cross(N, dp1);
    vec3 T = dp2perp * duv1.x + dp1perp * duv2.x;
    vec3 B = dp2perp * duv1.y + dp1perp * duv2.y;
    float invmax = inversesqrt(max(max(dot(T, T), dot(B, B)), 0.000001));
    return mat3(T * invmax, B * invmax, N);
}

void main() {
    vec4 tex = texture2D(p3d_Texture0, uv);
    vec3 V = normalize(camPos - wpos);
    vec3 N = normalize(cross(dFdx(wpos), dFdy(wpos)));
    if (dot(N, V) < 0.0) N = -N;
    float tx = floor(uv.x * 8.0);
    float ty = floor((1.0 - uv.y) * 8.0);
    float tile = ty * 8.0 + tx;
    bool emissive = (tile > 20.5 && tile < 22.5);
    vec3 col = tex.rgb * vcol.rgb;
    if (!emissive) {
        mat3 TBN = cotangent_frame(N, wpos, uv);
        vec3 nm = texture2D(nrm, uv).xyz * 2.0 - 1.0;
        vec3 Nb = normalize(TBN * nm);
        vec3 L = normalize(sunDir);
        vec3 lightB = ambCol + sunCol * max(dot(Nb, L), 0.0);
        vec3 lightF = ambCol + sunCol * max(dot(N, L), 0.0);
        float lb = dot(lightB, vec3(0.333));
        float lf = dot(lightF, vec3(0.333));
        float ratio = clamp(lb / max(lf, 0.05), 0.6, 1.4);
        vec3 tint = lightB / max(lb, 0.05);
        col *= ratio * mix(vec3(1.0), tint, 0.35);
        vec2 f = fract(uv * 8.0);
        float edge = min(min(f.x, 1.0 - f.x), min(f.y, 1.0 - f.y));
        col *= 0.88 + 0.12 * smoothstep(0.0, 0.07, edge);
        float lum = dot(tex.rgb, vec3(0.299, 0.587, 0.114));
        float spec = 0.0;
        bool ore = (tile > 17.5 && tile < 19.5) || (tile > 23.5 && tile < 24.5) || (tile > 29.5 && tile < 30.5) || (tile > 39.5 && tile < 40.5) || (tile > 51.5 && tile < 52.5);
        bool metal = (tile > 31.5 && tile < 37.5) || (tile > 52.5 && tile < 53.5) || (tile > 38.5 && tile < 39.5);
        if (ore) spec = smoothstep(0.55, 0.9, lum);
        if (metal) spec = 0.7;
        vec3 H = normalize(L + V);
        float sp = pow(max(dot(Nb, H), 0.0), 36.0) * spec * (1.0 - nightF * 0.6);
        col += sunCol * sp * 0.8;
    } else {
        col *= 1.15;
    }
    col *= p3d_ColorScale.rgb;
    col = mix(col, col * vec3(0.78, 0.88, 1.15), nightF * 0.6);
    float l2 = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(vec3(l2), col, 1.12);
    col = (col - 0.5) * 1.05 + 0.5;
    float fd = length(wpos - camPos);
    float fg = clamp((fd - fogRange.x) / max(fogRange.y - fogRange.x, 0.001), 0.0, 1.0);
    fg = fg * fg * (3.0 - 2.0 * fg);
    col = mix(col, fogCol, fg);
    gl_FragColor = vec4(max(col, vec3(0.0)), vcol.a * tex.a);
}
"""

WATER_FS = """#version 120
uniform vec4 p3d_ColorScale;
uniform float time;
uniform vec3 sunDir;
uniform vec3 sunCol;
uniform vec3 camPos;
uniform vec3 fogCol;
uniform vec2 fogRange;
uniform vec3 skyCol;
uniform float nightF;
varying vec4 vcol;
varying vec2 uv;
varying vec3 wpos;

void main() {
    vec3 p = wpos;
    vec3 Nf = normalize(cross(dFdx(p), dFdy(p)));
    vec3 V = normalize(camPos - p);
    if (dot(Nf, V) < 0.0) Nf = -Nf;
    float a1 = p.x * 1.3 + time * 1.1;
    float a2 = p.y * 1.7 - time * 0.9;
    float a3 = (p.x + p.y) * 0.9 + time * 1.7;
    vec3 n = normalize(vec3(cos(a1) * 0.05 + cos(a3) * 0.04, cos(a2) * 0.05 + cos(a3) * 0.04, 1.0));
    if (abs(Nf.z) < 0.7) n = Nf;
    float w1 = (sin(a1) + sin(a2) + sin(a3)) / 3.0;
    float fres = pow(1.0 - max(dot(V, n), 0.0), 3.0);
    vec3 deep = vec3(0.03, 0.20, 0.40);
    vec3 shallow = vec3(0.10, 0.42, 0.62);
    vec3 base = mix(deep, shallow, 0.5 + 0.5 * w1) * (0.5 + 0.5 * vcol.r);
    vec3 col = mix(base, skyCol, clamp(fres * 0.8, 0.0, 1.0));
    vec3 L = normalize(sunDir);
    vec3 R = reflect(-L, n);
    float sp = pow(max(dot(R, V), 0.0), 90.0) * (1.0 - nightF);
    col += sunCol * sp;
    float foam = smoothstep(0.85, 1.0, w1 * 0.5 + 0.5 + sin(a3 * 3.0) * 0.1);
    col += vec3(foam * 0.12);
    col *= p3d_ColorScale.rgb;
    float fd = length(p - camPos);
    float fg = clamp((fd - fogRange.x) / max(fogRange.y - fogRange.x, 0.001), 0.0, 1.0);
    col = mix(col, fogCol, fg * fg * (3.0 - 2.0 * fg));
    float alpha = clamp(mix(0.55, 0.92, fres) * (vcol.a / 0.62), 0.3, 0.95);
    gl_FragColor = vec4(col, alpha);
}
"""

POST_VS = """#version 120
uniform mat4 p3d_ModelViewProjectionMatrix;
attribute vec4 p3d_Vertex;
attribute vec2 p3d_MultiTexCoord0;
varying vec2 uv;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
}
"""

POST_FS = """#version 120
uniform sampler2D tex;
uniform vec2 texel;
uniform vec2 uvScale;
varying vec2 uv;

float luma(vec3 c) {
    return dot(c, vec3(0.299, 0.587, 0.114));
}

void main() {
    vec2 suv = uv * uvScale;
    vec3 c = texture2D(tex, suv).rgb;
    vec3 cn = texture2D(tex, suv + vec2(0.0, texel.y)).rgb;
    vec3 cs = texture2D(tex, suv - vec2(0.0, texel.y)).rgb;
    vec3 ce = texture2D(tex, suv + vec2(texel.x, 0.0)).rgb;
    vec3 cw = texture2D(tex, suv - vec2(texel.x, 0.0)).rgb;
    float lmin = min(luma(c), min(min(luma(cn), luma(cs)), min(luma(ce), luma(cw))));
    float lmax = max(luma(c), max(max(luma(cn), luma(cs)), max(luma(ce), luma(cw))));
    if (lmax - lmin > 0.10) {
        c = mix(c, (cn + cs + ce + cw + c) * 0.2, 0.55);
    }
    vec3 b = vec3(0.0);
    b += max(texture2D(tex, suv + texel * vec2(4.0, 0.0)).rgb - 0.78, vec3(0.0));
    b += max(texture2D(tex, suv - texel * vec2(4.0, 0.0)).rgb - 0.78, vec3(0.0));
    b += max(texture2D(tex, suv + texel * vec2(0.0, 4.0)).rgb - 0.78, vec3(0.0));
    b += max(texture2D(tex, suv - texel * vec2(0.0, 4.0)).rgb - 0.78, vec3(0.0));
    b += max(texture2D(tex, suv + texel * vec2(8.0, 8.0)).rgb - 0.78, vec3(0.0));
    b += max(texture2D(tex, suv - texel * vec2(8.0, 8.0)).rgb - 0.78, vec3(0.0));
    b += max(texture2D(tex, suv + texel * vec2(8.0, -8.0)).rgb - 0.78, vec3(0.0));
    b += max(texture2D(tex, suv - texel * vec2(8.0, -8.0)).rgb - 0.78, vec3(0.0));
    c += b * 0.06;
    vec2 d = uv - vec2(0.5);
    c *= 1.0 - dot(d, d) * 0.75;
    float l = luma(c);
    c = mix(vec3(l), c, 1.10);
    gl_FragColor = vec4(c, 1.0);
}
"""

WATER_SHADER = None

# ===================================================================== AYARLAR
CFG = {"rd": 6, "fov": 75, "sens": 0.12, "fps": True, "shader": 1,
       "skin": {"skin": 0, "shirt": 0, "pants": 0, "hair": 0}}
H = 48                      # dunya yuksekligi
HS = 16 * H
SKY = (0.53, 0.81, 0.92)
HW, PH, EYE = 0.3, 1.8, 1.62
REACH = 6.0
SEA = 13                    # deniz seviyesi
SAVE_FILE = os.path.join(os.path.expanduser("~"), "soroma_save.dat")
gc.set_threshold(50000, 20, 20)

# ---- karakter (skin) renk paletleri
SKIN_TONES = ((0.87, 0.70, 0.55), (0.96, 0.82, 0.70), (0.78, 0.58, 0.42), (0.62, 0.44, 0.30),
              (0.45, 0.30, 0.20), (0.35, 0.60, 0.30), (0.85, 0.85, 0.80), (0.55, 0.75, 0.90))
SHIRT_COLORS = ((0.20, 0.55, 0.80), (0.80, 0.15, 0.15), (0.20, 0.55, 0.25), (0.90, 0.80, 0.20),
                (0.55, 0.25, 0.75), (0.95, 0.50, 0.10), (0.10, 0.10, 0.12), (0.92, 0.92, 0.92),
                (0.95, 0.50, 0.70), (0.15, 0.65, 0.65), (0.50, 0.50, 0.52), (0.45, 0.30, 0.15))
PANTS_COLORS = ((0.25, 0.25, 0.60), (0.10, 0.10, 0.12), (0.35, 0.25, 0.15), (0.40, 0.40, 0.42),
                (0.70, 0.65, 0.40), (0.60, 0.15, 0.15), (0.20, 0.40, 0.20), (0.90, 0.90, 0.90),
                (0.40, 0.20, 0.50), (0.85, 0.45, 0.10))
HAIR_COLORS = ((0.30, 0.18, 0.10), (0.08, 0.06, 0.05), (0.85, 0.70, 0.30), (0.65, 0.25, 0.12),
               (0.90, 0.90, 0.90), (0.50, 0.50, 0.50), (0.20, 0.40, 0.90), (0.95, 0.50, 0.70),
               (0.20, 0.70, 0.30), (0.50, 0.20, 0.70), None)          # son secenek: sacsiz
SKIN_PALS = {"skin": SKIN_TONES, "shirt": SHIRT_COLORS, "pants": PANTS_COLORS, "hair": HAIR_COLORS}
SKIN_PRESETS = (("Klasik", 0, 0, 0, 0), ("Kirmizi", 2, 1, 1, 1), ("Orman", 1, 2, 2, 2),
                ("Mor", 3, 4, 3, 9), ("Gece", 4, 6, 1, 4), ("Zombi", 5, 3, 2, 10))
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), "soroma_settings.dat")

def save_settings():
    try:
        with open(SETTINGS_FILE, "wb") as f:
            f.write(zlib.compress(pickle.dumps(CFG, 2)))
    except Exception:
        pass

def _load_settings():
    try:
        with open(SETTINGS_FILE, "rb") as f:
            d = pickle.loads(zlib.decompress(f.read()))
        for k in ("rd", "fov", "sens", "fps", "shader"):
            if k in d:
                CFG[k] = d[k]
        if isinstance(d.get("skin"), dict):
            for k in CFG["skin"]:
                if isinstance(d["skin"].get(k), int):
                    CFG["skin"][k] = d["skin"][k]
    except Exception:
        pass

_load_settings()

# ===================================================================== BLOKLAR
(GRASS, DIRT, STONE, SAND, LOG, PLANKS, LEAVES, COBBLE, BRICK, COAL, IRON, BEDROCK,
 CRAFT, FURN, DIAMOND, GOLD, NETHERRACK, LAVA, GLOW, SOULSAND, NGOLD, DEBRIS,
 BSTONE, BSOIL, GROYUM,
 COAL_B, IRON_B, GOLD_B, DIAMOND_B, GROYUM_B, NETH_B, ENDER_B, ENDSTONE, OBSIDIAN,
 ENDERIUM, CHEST, CHEST_E, WATER, CHEST_R,
 MOONDUST, MOONROCK, HARDROCK, SIRIUS_ROCK, SIRIUS_CRYS, SIRIUM, SIRIUM_B) = range(1, 47)
# esyalar
STICK, COAL_I, INGOT, DIAMOND_I, GOLD_I, GROYUM_I, NETH_I, ENDERIUM_I = 100, 101, 102, 103, 104, 105, 106, 107
RAW_MEAT, COOKED_MEAT = 108, 109
ROTTEN, APPLE, FIREWORK, ELYTRA, BONE, GUNPOWDER, EMERALD = 90, 91, 92, 93, 94, 95, 96
RAW_FISH, COOKED_FISH, SIRIUM_I, CAR_I, PLANE_I, SHUTTLE_I, ROCKET_FUEL, SPACE_HELMET = 80, 81, 82, 83, 84, 85, 86, 87

NAMES = {GRASS: "Cimen", DIRT: "Toprak", STONE: "Tas", SAND: "Kum", LOG: "Odun",
         PLANKS: "Tahta", LEAVES: "Yaprak", COBBLE: "Kaldirim", BRICK: "Tugla",
         COAL: "Komur Cevheri", IRON: "Demir Cevheri", BEDROCK: "Ana kaya",
         CRAFT: "Uretim Masasi", FURN: "Ocak", DIAMOND: "Elmas Cevheri",
         GOLD: "Altin Cevheri", NETHERRACK: "Netherrack", LAVA: "Lav", GLOW: "Isik Tasi",
         SOULSAND: "Ruh Kumu", NGOLD: "Nether Altini", DEBRIS: "Antik Kalinti (Netherit)",
         BSTONE: "Boliga Tasi", BSOIL: "Boliga Toprak", GROYUM: "Groyum Cevheri",
         STICK: "Cubuk", COAL_I: "Komur", INGOT: "Demir Kulce", DIAMOND_I: "Elmas",
         GOLD_I: "Altin Kulce", GROYUM_I: "Groyum", NETH_I: "Netherit Kulce"}
NAMES.update({COAL_B: "Komur Blogu", IRON_B: "Demir Blogu", GOLD_B: "Altin Blogu",
              DIAMOND_B: "Elmas Blogu", GROYUM_B: "Groyum Blogu", NETH_B: "Netherit Blogu",
              ENDER_B: "Enderium Blogu", ENDSTONE: "End Tasi", OBSIDIAN: "Obsidyen",
              ENDERIUM: "Enderium Cevheri", CHEST: "Sandik", CHEST_E: "Bos Sandik",
              ENDERIUM_I: "Enderium"})
NAMES.update({WATER: "Su", CHEST_R: "Ganimet Sandigi", RAW_MEAT: "Cig Et", COOKED_MEAT: "Pismis Et",
              ROTTEN: "Curuk Et", APPLE: "Elma", FIREWORK: "Havai Fisek", ELYTRA: "Elitra",
              BONE: "Kemik", GUNPOWDER: "Barut", EMERALD: "Zumrut"})
NAMES.update({MOONDUST: "Ay Tozu", MOONROCK: "Ay Kayasi", HARDROCK: "Sert Kaya",
              SIRIUS_ROCK: "Sirius Kayasi", SIRIUS_CRYS: "Sirius Kristali", SIRIUM: "Sirium Cevheri",
              SIRIUM_B: "Sirium Blogu", RAW_FISH: "Cig Balik", COOKED_FISH: "Pismis Balik",
              SIRIUM_I: "Sirium", CAR_I: "Araba", PLANE_I: "Ucak", SHUTTLE_I: "Uzay Mekigi",
              ROCKET_FUEL: "Roket Yakiti", SPACE_HELMET: "Uzay Kaski"})

# ---- alet kademeleri: ad, malzeme, hiz, seviye, kilic hasari
TIER_DEF = {1: ("Tahta", PLANKS, 2.5, 1, 5.0), 2: ("Tas", COBBLE, 4.0, 2, 6.0),
            3: ("Altin", GOLD_I, 5.5, 1, 5.0), 4: ("Demir", INGOT, 6.0, 3, 7.0),
            5: ("Elmas", DIAMOND_I, 8.0, 4, 8.0), 6: ("Netherit", NETH_I, 10.0, 5, 9.0),
            7: ("Groyum", GROYUM_I, 12.0, 6, 11.0),
            8: ("Enderium", ENDERIUM_I, 14.0, 7, 13.0),
            9: ("Sirium", SIRIUM_I, 16.0, 8, 15.0)}
TIER_SPEED = {t: v[2] for t, v in TIER_DEF.items()}
TIER_LEVEL = {t: v[3] for t, v in TIER_DEF.items()}
TOOLS = {}
_TN = {"pick": "Kazma", "axe": "Balta", "shovel": "Kurek", "sword": "Kilic"}
_tid = 110
for _tier in sorted(TIER_DEF):
    for _kind in ("pick", "axe", "shovel", "sword"):
        TOOLS[_tid] = (_kind, _tier)
        NAMES[_tid] = TIER_DEF[_tier][0] + " " + _TN[_kind]
        _tid += 1

# ---- zirhlar: kademe -> (ad, malzeme, (kask, gogusluk, pantolon, bot) savunma)
ARMOR_TIERS = {1: ("Demir", INGOT, (2, 6, 5, 2)), 2: ("Altin", GOLD_I, (2, 5, 3, 1)),
               3: ("Elmas", DIAMOND_I, (3, 8, 6, 3)), 4: ("Netherit", NETH_I, (4, 9, 7, 4)),
               5: ("Groyum", GROYUM_I, (5, 10, 8, 5)),
               6: ("Enderium", ENDERIUM_I, (6, 11, 9, 6)),
               7: ("Sirium", SIRIUM_I, (7, 12, 10, 7))}
PIECES = ("Kask", "Gogusluk", "Pantolon", "Bot")
PIECE_COST = (5, 8, 7, 4)
ARMOR = {}          # id -> (parca, kademe)
ARMOR_DEF = {}
_aid = 150
for _tier in sorted(ARMOR_TIERS):
    for _p in range(4):
        ARMOR[_aid] = (_p, _tier)
        ARMOR_DEF[_aid] = ARMOR_TIERS[_tier][2][_p]
        NAMES[_aid] = ARMOR_TIERS[_tier][0] + " " + PIECES[_p]
        _aid += 1
ARMOR_COL = {1: (0.85, 0.85, 0.90), 2: (0.97, 0.80, 0.25), 3: (0.35, 0.90, 0.90),
             4: (0.26, 0.23, 0.28), 5: (0.82, 0.38, 0.50), 6: (0.30, 0.65, 0.78), 7: (0.45, 0.80, 1.0)}
ARM_SLOT0 = 36
ARMOR_DEF[SPACE_HELMET] = 2

BASE_ITEMS = (STICK, COAL_I, INGOT, DIAMOND_I, GOLD_I, GROYUM_I, NETH_I, ENDERIUM_I, RAW_MEAT,
              COOKED_MEAT, ROTTEN, APPLE, FIREWORK, ELYTRA, BONE, GUNPOWDER, EMERALD, RAW_FISH,
              COOKED_FISH, SIRIUM_I, CAR_I, PLANE_I, SHUTTLE_I, ROCKET_FUEL, SPACE_HELMET)
ITEM_IDS = BASE_ITEMS + tuple(sorted(TOOLS)) + tuple(sorted(ARMOR))

# (ust, alt, yan) doku numaralari
BTILES = {GRASS: (0, 2, 1), DIRT: (2, 2, 2), STONE: (3, 3, 3), SAND: (4, 4, 4),
          LOG: (6, 6, 5), PLANKS: (7, 7, 7), LEAVES: (8, 8, 8), COBBLE: (9, 9, 9),
          BRICK: (10, 10, 10), COAL: (11, 11, 11), IRON: (12, 12, 12), BEDROCK: (13, 13, 13),
          CRAFT: (14, 7, 15), FURN: (17, 9, 16), DIAMOND: (18, 18, 18), GOLD: (19, 19, 19),
          NETHERRACK: (20, 20, 20), LAVA: (21, 21, 21), GLOW: (22, 22, 22),
          SOULSAND: (23, 23, 23), NGOLD: (24, 24, 24), DEBRIS: (25, 25, 26),
          BSTONE: (27, 27, 27), BSOIL: (28, 27, 29), GROYUM: (30, 30, 30),
          COAL_B: (31, 31, 31), IRON_B: (32, 32, 32), GOLD_B: (33, 33, 33), DIAMOND_B: (34, 34, 34),
          GROYUM_B: (35, 35, 35), NETH_B: (36, 36, 36), ENDER_B: (37, 37, 37), ENDSTONE: (38, 38, 38),
          OBSIDIAN: (39, 39, 39), ENDERIUM: (40, 40, 40), CHEST: (41, 41, 42), CHEST_E: (43, 41, 42),
          WATER: (44, 44, 44), CHEST_R: (45, 45, 46),
          MOONDUST: (47, 48, 47), MOONROCK: (48, 48, 48), HARDROCK: (49, 49, 49),
          SIRIUS_ROCK: (50, 50, 50), SIRIUS_CRYS: (51, 50, 50), SIRIUM: (52, 52, 52),
          SIRIUM_B: (53, 53, 53)}
NTILES = 54

DROPS = {GRASS: DIRT, STONE: COBBLE, LEAVES: None, COAL: COAL_I, DIAMOND: DIAMOND_I,
         NGOLD: GOLD_I}
BREAK_T = {GRASS: 0.45, DIRT: 0.4, SAND: 0.35, LEAVES: 0.2, LOG: 1.0, PLANKS: 0.9,
           STONE: 1.7, COBBLE: 1.7, BRICK: 1.9, COAL: 2.0, IRON: 2.4, CRAFT: 0.9, FURN: 2.0,
           DIAMOND: 3.0, GOLD: 2.6, NETHERRACK: 0.5, GLOW: 0.5, SOULSAND: 0.5, NGOLD: 1.4,
           DEBRIS: 6.0, BSTONE: 1.8, BSOIL: 0.5, GROYUM: 5.0}
BCLASS = {}
for _b in (STONE, COBBLE, BRICK, COAL, IRON, FURN, DIAMOND, GOLD, NETHERRACK, NGOLD, DEBRIS,
           BSTONE, GROYUM, GLOW):
    BCLASS[_b] = "pick"
for _b in (GRASS, DIRT, SAND, SOULSAND, BSOIL):
    BCLASS[_b] = "shovel"
for _b in (LOG, PLANKS, CRAFT):
    BCLASS[_b] = "axe"
# bu bloklarin esya vermesi icin gereken minimum kazma seviyesi
REQ_LEVEL = {STONE: 1, COBBLE: 1, BRICK: 1, FURN: 1, COAL: 1, NETHERRACK: 1, BSTONE: 1,
             NGOLD: 1, IRON: 2, GOLD: 3, DIAMOND: 3, DEBRIS: 4, GROYUM: 5}

BREAK_T.update({COAL_B: 2.5, IRON_B: 3.0, GOLD_B: 3.0, DIAMOND_B: 4.0, GROYUM_B: 6.0, NETH_B: 8.0,
                ENDER_B: 8.0, ENDSTONE: 1.5, OBSIDIAN: 9.0, ENDERIUM: 7.0, CHEST: 0.8, CHEST_E: 0.8, CHEST_R: 1.0})
BCLASS_R = None
for _b in (COAL_B, IRON_B, GOLD_B, DIAMOND_B, GROYUM_B, NETH_B, ENDER_B, ENDSTONE, OBSIDIAN, ENDERIUM):
    BCLASS[_b] = "pick"
for _b in (CHEST, CHEST_E):
    BCLASS[_b] = "axe"
REQ_LEVEL.update({COAL_B: 1, IRON_B: 2, GOLD_B: 3, DIAMOND_B: 3, GROYUM_B: 5, NETH_B: 4, ENDER_B: 6,
                  ENDSTONE: 1, OBSIDIAN: 4, ENDERIUM: 6})

BREAK_T.update({MOONDUST: 0.4, MOONROCK: 1.6, HARDROCK: 12.0, SIRIUS_ROCK: 2.0, SIRIUS_CRYS: 1.0,
                SIRIUM: 8.0, SIRIUM_B: 9.0})
for _b in (MOONROCK, HARDROCK, SIRIUS_ROCK, SIRIUS_CRYS, SIRIUM, SIRIUM_B):
    BCLASS[_b] = "pick"
BCLASS[MOONDUST] = "shovel"
REQ_LEVEL.update({MOONROCK: 1, HARDROCK: 4, SIRIUS_ROCK: 1, SIRIUM: 7, SIRIUM_B: 7})

def stack_max(i):
    return 1 if (i in TOOLS or i in ARMOR or i in (CAR_I, PLANE_I, SHUTTLE_I, SPACE_HELMET)) else 64

def tool_damage(kind, tier):
    if not kind:
        return 2.0
    base = TIER_DEF[tier][4]
    return base + {"sword": 0.0, "axe": -1.0, "pick": -2.0, "shovel": -2.5}[kind]

# ---- uretim tarifleri: (cikti, adet, ((malzeme, adet), ...), istasyon)
RECIPES = []

def _rec(out, n, ins, st):
    RECIPES.append((out, n, tuple(ins), st))
    return len(RECIPES) - 1

_need = {"pick": 3, "axe": 3, "shovel": 1, "sword": 2}
_stk = {"pick": 2, "axe": 2, "shovel": 2, "sword": 1}
TAB_BASIC = [_rec(PLANKS, 4, ((LOG, 1),), None), _rec(STICK, 4, ((PLANKS, 2),), None),
             _rec(CRAFT, 1, ((PLANKS, 4),), None), _rec(FURN, 1, ((COBBLE, 8),), "table"),
             _rec(BRICK, 4, ((STONE, 4),), "table")]
for _i, _b in ((COAL_I, COAL_B), (INGOT, IRON_B), (GOLD_I, GOLD_B), (DIAMOND_I, DIAMOND_B),
               (GROYUM_I, GROYUM_B), (NETH_I, NETH_B), (ENDERIUM_I, ENDER_B)):
    TAB_BASIC.append(_rec(_b, 1, ((_i, 9),), "table"))
    TAB_BASIC.append(_rec(_i, 9, ((_b, 1),), "table"))
TAB_BASIC.append(_rec(FIREWORK, 3, ((GUNPOWDER, 1), (STICK, 1)), None))
TAB_BASIC.append(_rec(SIRIUM_B, 1, ((SIRIUM_I, 9),), "table"))
TAB_BASIC.append(_rec(SIRIUM_I, 9, ((SIRIUM_B, 1),), "table"))
TAB_BASIC.append(_rec(CAR_I, 1, ((INGOT, 8), (COAL_I, 4)), "table"))
TAB_BASIC.append(_rec(PLANE_I, 1, ((INGOT, 12), (PLANKS, 8), (GUNPOWDER, 2)), "table"))
TAB_BASIC.append(_rec(SHUTTLE_I, 1, ((INGOT, 24), (DIAMOND_I, 3), (GOLD_I, 4), (GUNPOWDER, 8)), "table"))
TAB_BASIC.append(_rec(ROCKET_FUEL, 1, ((COAL_I, 6), (GUNPOWDER, 2)), "table"))
TAB_BASIC.append(_rec(SPACE_HELMET, 1, ((INGOT, 5), (GOLD_I, 2)), "table"))
TAB_TOOLS = []
for _id, (_kind, _tier) in sorted(TOOLS.items()):
    TAB_TOOLS.append(_rec(_id, 1, ((TIER_DEF[_tier][1], _need[_kind]), (STICK, _stk[_kind])), "table"))
TAB_ARMOR = []
for _id, (_p, _tier) in sorted(ARMOR.items()):
    TAB_ARMOR.append(_rec(_id, 1, ((ARMOR_TIERS[_tier][1], PIECE_COST[_p]),), "table"))
TAB_SMELT = [_rec(INGOT, 1, ((IRON, 1), (COAL_I, 1)), "furnace"),
             _rec(GOLD_I, 1, ((GOLD, 1), (COAL_I, 1)), "furnace"),
             _rec(GROYUM_I, 1, ((GROYUM, 1), (COAL_I, 1)), "furnace"),
             _rec(NETH_I, 1, ((DEBRIS, 1), (COAL_I, 1)), "furnace"),
             _rec(STONE, 1, ((COBBLE, 1), (COAL_I, 1)), "furnace"),
             _rec(ENDERIUM_I, 1, ((ENDERIUM, 1), (COAL_I, 1)), "furnace"),
             _rec(COOKED_MEAT, 1, ((RAW_MEAT, 1), (COAL_I, 1)), "furnace"),
             _rec(COOKED_FISH, 1, ((RAW_FISH, 1), (COAL_I, 1)), "furnace"),
             _rec(SIRIUM_I, 1, ((SIRIUM, 1), (COAL_I, 1)), "furnace")]
RECIPE_TABS = [TAB_BASIC, TAB_TOOLS, TAB_ARMOR, TAB_SMELT]
STNAME = {"table": "Uretim Masasi", "furnace": "Ocak"}
CREATIVE_TABS = [[b for b in BTILES if b != BEDROCK], list(BASE_ITEMS),
                 sorted(TOOLS), sorted(ARMOR)]

SH = (1.0, 0.5, 0.86, 0.70, 0.80, 0.62)     # yuz golgelendirme: ust, alt, +x, -x, +y, -y
TOP = ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))
BOT = ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0))
PX = ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))
MX = ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0))
PY = ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0))
MY = ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))
QUADS = (TOP, BOT, PX, MX, PY, MY)
UVQ = (((0, 0), (1, 0), (1, 1), (0, 1)),
       ((0, 0), (0, 1), (1, 1), (1, 0)),
       ((0, 0), (1, 0), (1, 1), (0, 1)),
       ((1, 0), (1, 1), (0, 1), (0, 0)),
       ((1, 0), (1, 1), (0, 1), (0, 0)),
       ((0, 0), (1, 0), (1, 1), (0, 1)))


# ===================================================================== V5: gelistirme, ganimet, gece/gunduz
ROMAN = ("", "I", "II", "III")
UP_MAX = 3
ARM_PERK = {1: ("Dikenli", "saldirgana hasar yansitir"), 2: ("Sans", "mob esyasi dusme sansi artar"),
            3: ("Sifa", "can daha hizli yenilenir"), 4: ("Ates Koruma", "lav hasari almazsin"),
            5: ("Groyum Ruhu", "daha hizli kosarsin"), 6: ("Ender Hafifligi", "dusme hasari almazsin"),
            7: ("Yildiz Gucu", "hiz, sifa ve sans hafifce artar")}

def item_level(it):
    return it[2] if (it is not None and len(it) > 2) else 0

def upgradable(it):
    return it is not None and (it[0] in TOOLS or it[0] in ARMOR)

def item_name(it):
    lv = item_level(it)
    return NAMES[it[0]] + ((" " + ROMAN[lv]) if lv else "")

def upgrade_cost(it):
    """(malzeme, adet): kendi kademesinin kulcesi, seviye basina artar."""
    lv = item_level(it)
    if it[0] in ARMOR:
        mat = ARMOR_TIERS[ARMOR[it[0]][1]][1]
    else:
        mat = TIER_DEF[TOOLS[it[0]][1]][1]
    return mat, 2 * (lv + 1)

_IPICK = [i for i, (k, t) in TOOLS.items() if k == "pick" and t == 4][0]
_IARM = [i for i, (p, t) in ARMOR.items() if t == 1]
_DARM = [i for i, (p, t) in ARMOR.items() if t == 3]
LOOT = [(COAL_I, 3, 8, 10), (INGOT, 1, 4, 8), (GOLD_I, 1, 3, 6), (STICK, 2, 6, 8),
        (PLANKS, 4, 10, 8), (COBBLE, 4, 12, 6), (DIAMOND_I, 1, 2, 2), (GROYUM_I, 1, 1, 1),
        (NETH_I, 1, 1, 1), (IRON_B, 1, 1, 1), (_IPICK, 1, 1, 2)] \
    + [(a, 1, 1, 1) for a in _IARM] + [(a, 1, 1, 0.4) for a in _DARM]

DAY_LEN = 240.0              # bir gun (saniye)

def night_factor(tod):
    """0 = gunduz, 1 = gece (gecis yumusak)."""
    if tod < 0.5: return 0.0
    if tod < 0.58: return (tod - 0.5) / 0.08
    if tod < 0.92: return 1.0
    return 1.0 - (tod - 0.92) / 0.08

# ===================================================================== V6: deniz, aclik, elitra, koy, yagmaci
FLUIDS = (LAVA, WATER)
FOOD_VAL = {RAW_MEAT: 3, COOKED_MEAT: 8, ROTTEN: 3, APPLE: 4, RAW_FISH: 2, COOKED_FISH: 6}
FIREWORK_COLORS = ((1.0, 0.25, 0.2), (1.0, 0.85, 0.2), (0.3, 0.8, 1.0), (0.4, 1.0, 0.4),
                   (0.9, 0.4, 1.0), (1.0, 1.0, 1.0))
TRADES = ((EMERALD, 1, COOKED_MEAT, 5), (EMERALD, 2, FIREWORK, 4), (EMERALD, 3, INGOT, 4),
          (EMERALD, 8, DIAMOND_I, 1), (COAL_I, 16, EMERALD, 1), (BONE, 6, EMERALD, 1),
          (ROTTEN, 8, EMERALD, 1))
LOOT += [(COOKED_MEAT, 2, 5, 8), (APPLE, 2, 4, 6), (FIREWORK, 1, 3, 3), (EMERALD, 1, 2, 3)]
OUTPOST_LOOT = [(EMERALD, 1, 3, 6), (FIREWORK, 2, 5, 6), (INGOT, 2, 6, 8), (GOLD_I, 1, 4, 6),
                (DIAMOND_I, 1, 2, 3), (COOKED_MEAT, 3, 6, 6), (COAL_I, 4, 10, 6), (APPLE, 2, 4, 4),
                (GROYUM_I, 1, 1, 0.6)] + [(a, 1, 1, 1) for a in _IARM]
TOWER_LOOT = [(ELYTRA, 1, 1, 3), (FIREWORK, 3, 8, 8), (ENDERIUM_I, 1, 3, 4), (DIAMOND_I, 1, 3, 5),
              (GOLD_I, 2, 6, 5), (EMERALD, 2, 5, 5), (NETH_I, 1, 2, 3)] \
    + [(a, 1, 1, 0.8) for a, (p_, t_) in ARMOR.items() if t_ == 6]
BCLASS[CHEST_R] = "axe"
# ===================================================================== DOKULAR (32x32, kodla uretilir)
_M = 0xFFFFFFFF
SEED = 1
T = 32                       # doku boyutu
ATLAS_N = 8                  # atlas 8x8 doku = 256x256 px
GR_P = (0.62, 0.18, 0.85)    # groyum: mor
GR_O = (1.0, 0.55, 0.10)     # groyum: turuncu

def _rn(x, y, s=0):
    n = ((x + 1) * 374761393 + (y + 1) * 668265263 + s * 1442695041) & _M
    n = ((n ^ (n >> 13)) * 1274126177) & _M
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0

def _c(r, g, b, f=1.0):
    return (max(0.0, min(1.0, r * f)), max(0.0, min(1.0, g * f)), max(0.0, min(1.0, b * f)))

def _mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)

def _sn(x, y, cell, s):
    """Dongusel (dikissiz) yumusak deger gurultusu."""
    n = T // cell
    gx = x / cell; gy = y / cell
    ix = int(gx); iy = int(gy)
    fx = gx - ix; fy = gy - iy
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    i0 = ix % n; j0 = iy % n; i1 = (ix + 1) % n; j1 = (iy + 1) % n
    a = _rn(i0, j0, s); b = _rn(i1, j0, s); c = _rn(i0, j1, s); d = _rn(i1, j1, s)
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy

def _fbm(x, y, s):
    return 0.5 * _sn(x, y, 16, s) + 0.3 * _sn(x, y, 8, s + 1) + 0.2 * _sn(x, y, 4, s + 2)

def _vor(x, y, cell, s):
    """Dongusel Voronoi: (en yakin mesafe, ikinci mesafe, hucre id)."""
    n = T // cell
    gx = x // cell; gy = y // cell
    d1 = d2 = 1e9; bid = 0.0
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            cx = gx + dx; cy = gy + dy
            wx = cx % n; wy = cy % n
            px = (cx + _rn(wx, wy, s)) * cell
            py = (cy + _rn(wx, wy, s + 7)) * cell
            d = (x - px) ** 2 + (y - py) ** 2
            if d < d1:
                d2 = d1; d1 = d; bid = _rn(wx, wy, s + 13)
            elif d < d2:
                d2 = d
    return math.sqrt(d1), math.sqrt(d2), bid

def _oreblob(base, x, y, seed, th, rad0, rad1):
    """Cevher lekesi: (d1, bid, icinde mi)"""
    d1, d2, bid = _vor(x, y, 8, seed)
    return d1, bid, (bid > th and d1 < rad0 + rad1 * bid)

_BLOCK_PAL = {
    32: lambda x, y: (0.86, 0.86, 0.90),
    33: lambda x, y: (1.0, 0.86, 0.28),
    34: lambda x, y: (0.40, 0.95, 0.90),
    35: lambda x, y: _mix(GR_P, GR_O, (x + y) / 64.0),
    36: lambda x, y: (0.25, 0.22, 0.27),
    37: lambda x, y: _mix((0.15, 0.80, 0.70), (0.55, 0.25, 0.90), (x + y) / 64.0),
}

def paint(t, x, y):
    w = _rn(x, y, t * 13 + 1)
    if t == 0:                                   # cimen ustu
        f = 0.74 + 0.5 * _fbm(x, y, 20)
        if _rn(x, y, 500) > 0.80: f *= 1.22
        if _rn(x, y, 501) < 0.09: f *= 0.72
        r, g, b = 0.29, 0.60, 0.17
        if _rn(x, y, 502) > 0.975: r, g, b = 0.55, 0.85, 0.30
        r += (_fbm(x, y, 23) - 0.5) * 0.10
        return _c(r, g, b, f)
    if t == 1:                                   # cimen yani
        depth = 6 + int(_rn(x // 2, 0, 503) * 5)
        if y < depth:
            col = paint(0, x, y)
            return _c(col[0], col[1], col[2], 0.82 if y >= depth - 2 else 1.0)
        return paint(2, x, y)
    if t == 2:                                   # toprak
        f = 0.78 + 0.42 * _fbm(x, y, 30)
        d1, d2, bid = _vor(x, y, 8, 31)
        if bid > 0.72 and d1 < 1.8:
            if d1 < 1.3:
                g = 0.46 + 0.12 * bid
                return _c(g, g * 0.95, g * 0.88, 0.85 + 0.25 * w)
            return _c(0.25, 0.20, 0.15)
        if w > 0.92: f *= 0.78
        elif w < 0.04: f *= 1.25
        return _c(0.45, 0.31, 0.19, f)
    if t == 3:                                   # tas
        f = 0.80 + 0.32 * _fbm(x, y, 40)
        d1, d2, bid = _vor(x, y, 16, 41)
        if d2 - d1 < 0.8: f *= 0.70
        if w > 0.94: f *= 1.15
        elif w < 0.05: f *= 0.82
        return _c(0.50, 0.50, 0.52, f)
    if t == 4:                                   # kum
        f = 0.90 + 0.16 * _sn(x, y, 4, 50) + 0.03 * math.sin((x + y * 0.6) * 0.55)
        if w < 0.06: f *= 0.82
        elif w > 0.95: f *= 1.08
        return _c(0.88, 0.82, 0.58, f)
    if t == 5:                                   # odun yani (kabuk)
        f = 0.62 + 0.6 * _rn(x // 2, 0, 504) + 0.18 * _sn(x, y, 8, 505)
        if _rn(x, y // 4, 506) < 0.18: f *= 0.86
        kd = math.hypot((x - 21) / 3.5, (y - 12) / 2.4)
        if kd < 1.0: f *= 0.55 if kd > 0.55 else 0.75
        return _c(0.40, 0.28, 0.14, f)
    if t == 6:                                   # odun ustu (halkalar)
        d = math.hypot(x - 15.5, y - 15.5)
        if d > 14.5:
            return _c(0.36, 0.25, 0.12, 0.7 + 0.5 * w)
        ring = (d * 0.85 + _sn(x, y, 8, 507) * 1.2) % 2.0
        base = (0.70, 0.54, 0.31) if ring < 1.0 else (0.60, 0.44, 0.24)
        f = 0.92 + 0.14 * w
        if d < 1.6: f *= 0.7
        return _c(base[0], base[1], base[2], f)
    if t == 7:                                   # tahta
        row = y // 8
        f = 0.88 + 0.22 * _rn(row, 0, 510)
        f *= 0.93 + 0.07 * math.sin(x * 0.4 + _rn(row, 1, 511) * 6.0 + 2.5 * _sn(x, y, 4, 512))
        f *= 0.95 + 0.1 * w
        if y % 8 == 7: f *= 0.62
        elif y % 8 == 0: f *= 1.07
        jx = (row * 13 + 5) % 32
        if x == jx: f *= 0.62
        if (x == (jx + 3) % 32 or x == (jx - 3) % 32) and y % 8 == 3: f *= 0.5
        return _c(0.70, 0.54, 0.31, f)
    if t == 8:                                   # yaprak
        if w < 0.07: return _c(0.04, 0.18, 0.03)
        n1 = _fbm(x, y, 520)
        d1, d2, bid = _vor(x, y, 8, 521)
        f = (0.55 + 0.9 * n1) * (0.8 + 0.4 * (1.0 - min(1.0, d1 / 6.0)))
        r, g, b = 0.16, 0.45, 0.10
        if w > 0.95: r, g, b = 0.42, 0.78, 0.26
        if d2 - d1 < 0.7: f *= 0.7
        return _c(r, g, b, f)
    if t == 9:                                   # kaldirim
        d1, d2, bid = _vor(x, y, 8, 530)
        edge = d2 - d1
        if edge < 1.4:
            return _c(0.25, 0.25, 0.27, 0.85 + 0.3 * w)
        g = (0.33 + 0.36 * bid) * (0.88 + 0.22 * w) * (1.08 - 0.05 * d1)
        if edge < 2.4: g *= 0.85
        return _c(g, g, g * 1.03)
    if t == 10:                                  # tugla
        row = y // 8
        off = 8 if row % 2 else 0
        bx = (x + off) % 16
        by = y % 8
        if by == 7 or bx == 15:
            return _c(0.74, 0.73, 0.69, 0.88 + 0.16 * w)
        f = 0.80 + 0.34 * _rn((x + off) // 16, row, 531) + 0.12 * _fbm(x, y, 532)
        if by == 0 or bx == 0: f *= 1.10
        elif by == 6 or bx == 14: f *= 0.84
        if w > 0.96: f *= 1.18
        return _c(0.62, 0.25, 0.18, f)
    if t == 11 or t == 12:                       # komur / demir cevheri
        base = paint(3, x, y)
        d1, bid, ok = _oreblob(base, x, y, 540 + t, 0.55, 1.5, 1.6)
        if ok:
            f = 0.75 + 0.5 * w
            if t == 11:
                col = (0.28, 0.28, 0.30) if (d1 < 1.2 and (x + y) % 3 == 0) else (0.09, 0.09, 0.10)
            else:
                col = (0.72, 0.52, 0.40) if d1 > 1.3 else (0.85, 0.65, 0.52)
            return _c(col[0], col[1], col[2], f)
        return base
    if t == 13:                                  # ana kaya
        d1, d2, bid = _vor(x, y, 8, 550)
        g = 0.12 + 0.22 * bid + 0.12 * w
        if d2 - d1 < 1.0: g *= 0.55
        return _c(g, g, g * 1.06)
    if t == 14:                                  # uretim masasi ustu
        if x < 2 or x > 29 or y < 2 or y > 29:
            return _c(0.36, 0.23, 0.11, 0.8 + 0.3 * w)
        if x in (10, 11, 20, 21) or y in (10, 11, 20, 21):
            return _c(0.42, 0.28, 0.14, 0.85 + 0.2 * w)
        return _c(0.70, 0.54, 0.31, 0.88 + 0.2 * _fbm(x, y, 560) + 0.1 * w)
    if t == 15:                                  # uretim masasi yan (testere + cekic)
        if 5 <= x <= 14 and 11 <= y <= 14: return _c(0.76, 0.76, 0.79, 0.9 + 0.2 * w)
        if 5 <= x <= 14 and y == 15 and x % 2 == 0: return _c(0.6, 0.6, 0.63)
        if 15 <= x <= 17 and 10 <= y <= 15: return _c(0.35, 0.20, 0.10, 0.9 + 0.2 * w)
        if 19 <= x <= 26 and 10 <= y <= 13: return _c(0.56, 0.56, 0.60, 0.9 + 0.2 * w)
        if 22 <= x <= 23 and 14 <= y <= 25: return _c(0.35, 0.20, 0.10, 0.9 + 0.2 * w)
        col = paint(7, x, y)
        return _c(col[0], col[1], col[2], 0.82 if (y < 3 or y > 28) else 1.0)
    if t == 16:                                  # ocak on yuz
        if 8 <= x <= 23 and 14 <= y <= 27:
            if y >= 25:
                return _c(0.55, 0.20, 0.05, 0.5 + w) if w > 0.5 else _c(0.12, 0.06, 0.05)
            return _c(0.07, 0.07, 0.08, 0.8 + 0.4 * w)
        if 8 <= x <= 23 and 5 <= y <= 11 and (y - 5) % 3 != 2:
            return _c(0.10, 0.10, 0.11)
        return paint(9, x, y)
    if t == 17:                                  # ocak ustu
        d = math.hypot(x - 15.5, y - 15.5)
        col = paint(3, x, y)
        if d < 7: return _c(0.08, 0.08, 0.09, 0.8 + 0.4 * w)
        if d < 9: return _c(col[0], col[1], col[2], 0.62)
        return _c(col[0], col[1], col[2], 0.95)
    if t == 18:                                  # elmas cevheri
        base = paint(3, x, y)
        d1, bid, ok = _oreblob(base, x, y, 570, 0.55, 1.4, 1.5)
        if ok:
            if d1 < 1.0: col = (0.82, 1.0, 1.0)
            elif (x + y) % 4 == 0: col = (0.55, 0.98, 0.95)
            else: col = (0.28, 0.82, 0.82)
            return _c(col[0], col[1], col[2], 0.9 + 0.2 * w)
        return base
    if t == 19:                                  # altin cevheri
        base = paint(3, x, y)
        d1, bid, ok = _oreblob(base, x, y, 575, 0.55, 1.4, 1.6)
        if ok:
            col = (1.0, 0.95, 0.5) if d1 < 1.0 else (0.98, 0.80, 0.18)
            return _c(col[0], col[1], col[2], 0.88 + 0.25 * w)
        return base
    if t == 20 or t == 24:                       # netherrack / nether altini
        d1, d2, bid = _vor(x, y, 8, 630)
        f = 0.72 + 0.5 * _fbm(x, y, 631) + 0.12 * w
        if d2 - d1 < 1.0: f *= 0.7
        base = _c(0.62, 0.25, 0.22) if w > 0.96 else _c(0.42, 0.15, 0.15, f)
        if t == 24:
            e1, ebid, ok = _oreblob(base, x, y, 636, 0.55, 1.4, 1.6)
            if ok:
                col = (1.0, 0.95, 0.5) if e1 < 1.0 else (0.98, 0.80, 0.18)
                return _c(col[0], col[1], col[2], 0.88 + 0.25 * w)
        return base
    if t == 21:                                  # lav
        n = _fbm(x, y, 600)
        d1, d2, bid = _vor(x, y, 8, 601)
        k = n * 1.6 - 0.2 + (0.25 if d2 - d1 < 1.0 else 0.0)
        c = _mix((0.75, 0.12, 0.0), (1.0, 0.82, 0.18), k)
        return _c(c[0], c[1], c[2], 0.9 + 0.2 * w)
    if t == 22:                                  # isik tasi
        d1, d2, bid = _vor(x, y, 8, 610)
        f = 0.75 + 0.45 * bid + 0.1 * w
        if d2 - d1 < 0.9: f *= 0.75
        return _c(0.98, 0.80, 0.42, f)
    if t == 23:                                  # ruh kumu
        d1, d2, bid = _vor(x, y, 8, 620)
        if bid > 0.5 and d1 < 1.5: return _c(0.10, 0.07, 0.06, 0.8 + 0.4 * w)
        return _c(0.32, 0.23, 0.18, 0.75 + 0.5 * _fbm(x, y, 621) + 0.1 * w)
    if t == 25 or t == 26:                       # antik kalinti (netherit)
        d1, d2, bid = _vor(x, y, 8, 640)
        if d2 - d1 < 1.0: return _c(0.17, 0.11, 0.12)
        col = (0.30, 0.22, 0.22)
        f = 0.8 + 0.5 * bid
        if t == 26 and y % 8 < 2: col = (0.46, 0.36, 0.30)
        if w > 0.93: col = (0.55, 0.42, 0.36)
        return _c(col[0], col[1], col[2], f)
    if t == 27:                                  # boliga tasi
        f = 0.78 + 0.36 * _fbm(x, y, 650)
        d1, d2, bid = _vor(x, y, 16, 651)
        if d2 - d1 < 0.8: f *= 0.68
        if w > 0.95: return _c(0.55, 0.32, 0.65)
        return _c(0.28, 0.22, 0.38, f)
    if t == 28:                                  # boliga toprak (ust)
        f = 0.74 + 0.5 * _fbm(x, y, 660)
        if _rn(x, y, 661) > 0.93: return _c(0.98, 0.58, 0.16, 0.9 + 0.2 * w)
        if _rn(x, y, 662) > 0.80: f *= 1.2
        return _c(0.42, 0.22, 0.55, f)
    if t == 29:                                  # boliga toprak (yan)
        depth = 6 + int(_rn(x // 2, 0, 663) * 5)
        if y < depth:
            col = paint(28, x, y)
            return _c(col[0], col[1], col[2], 0.82 if y >= depth - 2 else 1.0)
        return paint(27, x, y)
    if t == 30:                                  # groyum cevheri (mor <-> turuncu)
        base = paint(27, x, y)
        d1, bid, ok = _oreblob(base, x, y, 670, 0.40, 1.8, 1.7)
        if ok:
            c = _mix(GR_P, GR_O, _fbm(x, y, 671) * 1.5 - 0.15 + (x + y) / 128.0)
            f = 0.85 + 0.35 * w + (0.25 if d1 < 1.0 else 0.0)
            return _c(c[0], c[1], c[2], f)
        return base
    if 31 <= t <= 37:                            # maden bloklari
        if t == 31:                              # komur blogu
            d1, d2, bid = _vor(x, y, 8, 800)
            f = 0.7 + 0.5 * bid
            if d2 - d1 < 1.0: f *= 1.6
            return _c(0.09, 0.09, 0.10, f * (0.9 + 0.2 * w))
        c = _BLOCK_PAL[t](x, y)
        edge = min(x, y, 31 - x, 31 - y)
        f = 0.92 + 0.16 * w
        if edge < 2: f *= 0.62
        elif edge == 2: f *= 1.18
        elif edge == 5 and 5 <= x <= 26 and 5 <= y <= 26: f *= 0.84
        if (x, y) in ((3, 3), (28, 3), (3, 28), (28, 28)): f *= 1.35
        if t == 34 and (x + y) % 8 == 0: f *= 1.22
        return _c(c[0], c[1], c[2], f)
    if t == 38:                                  # end tasi
        d1, d2, bid = _vor(x, y, 8, 810)
        f = 0.78 + 0.4 * _fbm(x, y, 811) + 0.1 * w
        if d2 - d1 < 0.9: f *= 0.8
        return _c(0.88, 0.87, 0.60, f)
    if t == 39:                                  # obsidyen
        d1, d2, bid = _vor(x, y, 8, 820)
        f = 0.7 + 0.5 * _fbm(x, y, 821)
        if d2 - d1 < 0.8: f *= 0.6
        if w > 0.96: return _c(0.45, 0.25, 0.65)
        return _c(0.10, 0.06, 0.16, f)
    if t == 40:                                  # enderium cevheri
        base = paint(38, x, y)
        d1, bid, ok = _oreblob(base, x, y, 830, 0.40, 1.8, 1.7)
        if ok:
            c = _mix((0.20, 0.85, 0.75), (0.60, 0.30, 0.90), _fbm(x, y, 831) * 1.5 - 0.15 + (x + y) / 128.0)
            return _c(c[0], c[1], c[2], 0.85 + 0.35 * w + (0.25 if d1 < 1.0 else 0.0))
        return base
    if 41 <= t <= 43:                            # sandik: ust / yan / acik ust
        edge = min(x, y, 31 - x, 31 - y)
        f = 0.9 + 0.2 * w
        if t == 43:
            if edge < 3: return _c(0.50, 0.33, 0.15, f)
            return _c(0.10, 0.07, 0.05, 0.8 + 0.4 * w)
        if edge < 2: return _c(0.28, 0.18, 0.09, f)
        if t == 42:
            if 14 <= x <= 17 and 11 <= y <= 16: return _c(0.80, 0.80, 0.84, 0.9 + 0.2 * w)
            if y in (11, 12) and edge >= 2: return _c(0.30, 0.20, 0.10, f)
        return _c(0.58, 0.40, 0.19, f * (0.9 + 0.2 * _sn(x, y, 8, 840)))
    if t == 44:                                  # su
        f = 0.80 + 0.35 * _fbm(x, y, 900)
        if _rn(x, y, 901) > 0.97: f *= 1.3
        return _c(0.18, 0.40, 0.82, f)
    if t == 45 or t == 46:                       # ganimet sandigi (mor + altin): ust / yan
        edge = min(x, y, 31 - x, 31 - y)
        f = 0.9 + 0.2 * w
        if edge < 2: return _c(0.35, 0.25, 0.05, f)
        if edge in (2, 3): return _c(0.95, 0.78, 0.20, f)
        if t == 46 and 13 <= x <= 18 and 10 <= y <= 17: return _c(1.0, 0.9, 0.35, 0.9 + 0.2 * w)
        if t == 46 and y in (11, 12): return _c(0.25, 0.10, 0.30, f)
        return _c(0.48, 0.20, 0.55, f * (0.9 + 0.2 * _sn(x, y, 8, 902)))
    if t == 47:                                  # ay tozu
        f = 0.80 + 0.30 * _fbm(x, y, 1000)
        d1, d2, bid = _vor(x, y, 8, 1001)
        if bid > 0.7 and 1.6 < d1 < 2.4: f *= 0.7           # kucuk krater kenari
        elif bid > 0.7 and d1 <= 1.6: f *= 1.12
        if w > 0.95: f *= 1.2
        return _c(0.62, 0.62, 0.64, f)
    if t == 48:                                  # ay kayasi
        f = 0.78 + 0.34 * _fbm(x, y, 1010)
        d1, d2, bid = _vor(x, y, 16, 1011)
        if d2 - d1 < 0.9: f *= 0.66
        e1, e2, eb = _vor(x, y, 8, 1012)
        if eb > 0.75 and e1 < 1.8: f *= 0.7
        if w > 0.94: f *= 1.15
        return _c(0.45, 0.45, 0.48, f)
    if t == 49:                                  # sert kaya (koyu, keskin yuzeyli)
        d1, d2, bid = _vor(x, y, 16, 1020)
        f = 0.65 + 0.5 * bid
        if d2 - d1 < 1.1: f *= 1.7
        if w > 0.96: return _c(0.45, 0.50, 0.62)
        return _c(0.15, 0.16, 0.20, f * (0.9 + 0.2 * _fbm(x, y, 1021)))
    if t == 50:                                  # sirius kayasi (soluk mavi)
        f = 0.82 + 0.3 * _fbm(x, y, 1030)
        d1, d2, bid = _vor(x, y, 16, 1031)
        if d2 - d1 < 0.8: return _c(0.35, 0.65, 0.85, 0.9 + 0.3 * w)
        if abs(((x + y * 0.5) % 11) - 5.0) < 0.5: f *= 1.1
        return _c(0.70, 0.80, 0.95, f)
    if t == 51:                                  # sirius kristali (ust)
        d1, d2, bid = _vor(x, y, 8, 1040)
        c = _mix((0.35, 0.85, 1.0), (0.85, 0.95, 1.0), bid)
        f = 0.9 + 0.3 * (1.0 - min(1.0, d1 / 5.0))
        if d2 - d1 < 0.8: return _c(0.95, 1.0, 1.0)
        return _c(c[0], c[1], c[2], f * (0.92 + 0.16 * w))
    if t == 52:                                  # sirium cevheri (camgobegi - beyaz parlak)
        base = paint(50, x, y)
        d1, bid, ok = _oreblob(base, x, y, 1050, 0.40, 1.8, 1.7)
        if ok:
            c = _mix((0.0, 0.85, 1.0), (0.85, 0.95, 1.0), _fbm(x, y, 1051) * 1.4 - 0.1 + (x - y) / 100.0)
            return _c(c[0], c[1], c[2], 0.9 + 0.3 * w + (0.3 if d1 < 1.0 else 0.0))
        return base
    if t == 53:                                  # sirium blogu
        c = _mix((0.2, 0.85, 1.0), (0.85, 0.95, 1.0), (x + y) / 64.0)
        edge = min(x, y, 31 - x, 31 - y)
        f = 0.92 + 0.16 * w
        if edge < 2: f *= 0.62
        elif edge == 2: f *= 1.18
        elif edge == 5 and 5 <= x <= 26 and 5 <= y <= 26: f *= 0.84
        if (x, y) in ((3, 3), (28, 3), (3, 28), (28, 28)): f *= 1.35
        if (x + y) % 8 == 0: f *= 1.15
        return _c(c[0], c[1], c[2], f)
    return _c(1, 0, 1)

ATLAS = None
NATLAS = None
ICONS = {}
HEARTS = {}
TILEPIX = []

def make_atlas():
    global NATLAS
    size = ATLAS_N * T
    img = PNMImage(size, size, 3)
    del TILEPIX[:]
    for t in range(NTILES):
        ox, oy = (t % ATLAS_N) * T, (t // ATLAS_N) * T
        rows = []
        for y in range(T):
            row = []
            for x in range(T):
                col = paint(t, x, y)
                row.append(col)
                img.set_xel(ox + x, oy + y, col[0], col[1], col[2])
            rows.append(row)
        TILEPIX.append(rows)
    tex = Texture("atlas")
    tex.load(img)
    tex.set_magfilter(SamplerState.FT_nearest)
    tex.set_minfilter(SamplerState.FT_nearest_mipmap_linear)
    tex.set_anisotropic_degree(4)
    # normal haritasi: dokunun parlakligindan turetilir (shader'da kabartma isigi icin)
    nimg = PNMImage(size, size, 3)
    for t in range(NTILES):
        ox, oy = (t % ATLAS_N) * T, (t // ATLAS_N) * T
        lum = [[0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] for c in row] for row in TILEPIX[t]]
        for y in range(T):
            for x in range(T):
                dxl = (lum[y][(x + 1) % T] - lum[y][(x - 1) % T]) * 0.5
                dyl = (lum[(y + 1) % T][x] - lum[(y - 1) % T][x]) * 0.5
                nx = -dxl * 3.0; ny = dyl * 3.0
                inv = 1.0 / math.sqrt(nx * nx + ny * ny + 1.0)
                nimg.set_xel(ox + x, oy + y, nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, inv * 0.5 + 0.5)
    NATLAS = Texture("natlas")
    NATLAS.load(nimg)
    NATLAS.set_magfilter(SamplerState.FT_nearest)
    NATLAS.set_minfilter(SamplerState.FT_nearest_mipmap_linear)
    return tex

def make_disc_tex(kind):
    """Gokyuzu cisimleri: gunes, ay, dunya, sirius A (dairesel dokular)."""
    S = 64
    img = PNMImage(S, S, 4)
    for y in range(S):
        for x in range(S):
            dx = (x - 31.5) / 32.0; dy = (y - 31.5) / 32.0
            d = math.sqrt(dx * dx + dy * dy)
            if kind in ("sun", "sirius"):
                a = min(1.0, max(0.0, 1.0 - d * 2.2) * 3.0 + max(0.0, 1.0 - d) ** 2 * 0.6)
                col = (1.0, 0.95, 0.7) if kind == "sun" else (0.8, 0.9, 1.0)
            elif kind == "moon":
                a = 1.0 if d < 0.45 else 0.0
                g = 0.8 - 0.25 * _fbm(x // 2, y // 2, 1100)
                col = (g, g, g * 1.02)
            else:                                   # dunya
                a = 1.0 if d < 0.72 else (max(0.0, 1.0 - (d - 0.72) * 6.0) * 0.5)
                n = _fbm(x // 2, y // 2, 1110)
                col = (0.15, 0.45, 0.85) if n < 0.52 else (0.25, 0.65, 0.3)
                if _sn(x // 2 + 7, y // 2, 8, 1111) > 0.62:
                    col = (0.95, 0.95, 1.0)
                if d >= 0.72:
                    col = (0.4, 0.65, 1.0)
            img.set_xel(x, y, col[0], col[1], col[2])
            img.set_alpha(x, y, a)
    tex = Texture("disc_" + kind)
    tex.load(img)
    tex.set_magfilter(SamplerState.FT_linear)
    tex.set_minfilter(SamplerState.FT_linear)
    return tex

def _pix_tex(pix, S, name):
    """{(x,y): (r,g,b)} -> kenarlikli, seffaf arka planli dokuya cevirir."""
    img = PNMImage(S, S, 4)
    img.fill(0, 0, 0)
    img.alpha_fill(0.0)
    for (x, y), c in pix.items():
        img.set_xel(x, y, c[0], c[1], c[2])
        img.set_alpha(x, y, 1.0)
    for y in range(S):
        for x in range(S):
            if (x, y) in pix:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (x + dx, y + dy) in pix:
                    img.set_xel(x, y, 0.04, 0.04, 0.05)
                    img.set_alpha(x, y, 0.9)
                    break
    tex = Texture(name)
    tex.load(img)
    tex.set_magfilter(SamplerState.FT_nearest)
    tex.set_minfilter(SamplerState.FT_nearest)
    return tex

def make_iso_icon(b):
    """Blok ikonu: izometrik kup (atlas dokularindan cizilir)."""
    S = 32
    tt, tb, ts = BTILES[b]
    top, side = TILEPIX[tt], TILEPIX[ts]
    faces = (((16, 2), (14, 7), (-14, 7), top, 1.0),
             ((2, 9), (14, 7), (0, 14), side, 0.80),
             ((16, 16), (14, -7), (0, 14), side, 0.62))
    pix = {}
    for py in range(S):
        for px in range(S):
            r = g = bl = 0.0
            cnt = 0
            for sx, sy in ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)):
                X = px + sx; Y = py + sy
                for (ox, oy), (ax, ay), (bx, by), tile, sh in faces:
                    det = ax * by - ay * bx
                    dx = X - ox; dy = Y - oy
                    u = (dx * by - dy * bx) / det
                    v = (ax * dy - ay * dx) / det
                    if 0 <= u < 1 and 0 <= v < 1:
                        c = tile[min(31, int(v * 32))][min(31, int(u * 32))]
                        r += c[0] * sh; g += c[1] * sh; bl += c[2] * sh
                        cnt += 1
                        break
            if cnt >= 2:
                pix[(px, py)] = (r / cnt, g / cnt, bl / cnt)
    return _pix_tex(pix, S, "icon%d" % b)

def _tier_fn(tier, armor=False):
    """Kademe rengi: f(x, y) -> rgb.  Groyum = mor -> turuncu gecisi."""
    if armor:
        if tier == 5:
            return lambda x, y: _mix(GR_P, GR_O, (x + y) / 26.0)
        if tier == 6:
            return lambda x, y: _mix((0.15, 0.80, 0.70), (0.55, 0.25, 0.90), (x + y) / 26.0)
        if tier == 7:
            return lambda x, y: _mix((0.2, 0.85, 1.0), (0.9, 0.97, 1.0), (x + y) / 26.0)
        c = ARMOR_COL[tier]
        return lambda x, y: c
    cols = {1: (0.70, 0.54, 0.31), 2: (0.58, 0.58, 0.60), 3: (0.97, 0.80, 0.22),
            4: (0.90, 0.90, 0.95), 5: (0.35, 0.90, 0.90), 6: (0.30, 0.27, 0.32)}
    if tier == 7:
        return lambda x, y: _mix(GR_P, GR_O, (x + y) / 26.0)
    if tier == 8:
        return lambda x, y: _mix((0.15, 0.80, 0.70), (0.55, 0.25, 0.90), (x + y) / 26.0)
    if tier == 9:
        return lambda x, y: _mix((0.2, 0.85, 1.0), (0.9, 0.97, 1.0), (x + y) / 26.0)
    c = cols[tier]
    return lambda x, y: c

def make_item_icon(item):
    """Esya ikonu: 16x16 piksel sanati (cubuk, komur, kulce, elmas, alet, zirh)."""
    S = 16
    pix = {}
    HAN = (0.45, 0.30, 0.15)

    def put(x, y, c):
        if 0 <= x < S and 0 <= y < S:
            if callable(c):
                c = c(x, y)
            f = 0.88 + 0.24 * _rn(x, y, 700)
            pix[(x, y)] = (min(1.0, c[0] * f), min(1.0, c[1] * f), min(1.0, c[2] * f))

    def fill(cells, c):
        for (x, y) in cells:
            put(x, y, c)

    if item == STICK:
        for i in range(10):
            put(3 + i, 13 - i, HAN); put(4 + i, 13 - i, HAN)
    elif item == COAL_I:
        for y in range(S):
            for x in range(S):
                d = ((x - 7.5) / 5.5) ** 2 + ((y - 8.0) / 4.6) ** 2
                if d < 1.0:
                    put(x, y, (0.30, 0.30, 0.33) if ((x + y) % 5 == 0 and d < 0.6) else (0.11, 0.11, 0.13))
    elif item == DIAMOND_I:
        for y in range(S):
            for x in range(S):
                d = abs(x - 7.5) / 6.0 + abs(y - 8.0) / 6.0
                if d <= 1.0:
                    c = (0.80, 1.0, 1.0) if (x < 8 and y < 8) else ((0.30, 0.85, 0.85) if d < 0.7 else (0.20, 0.65, 0.70))
                    put(x, y, c)
    elif item in (INGOT, GOLD_I, GROYUM_I, NETH_I, ENDERIUM_I, SIRIUM_I):
        cols = {SIRIUM_I: (lambda x, y: _mix((0.7, 0.95, 1.0), (1.0, 1.0, 1.0), (x - 3) / 10.0),
                           lambda x, y: _mix((0.2, 0.85, 1.0), (0.8, 0.95, 1.0), (x - 3) / 10.0),
                           lambda x, y: _mix((0.1, 0.55, 0.8), (0.5, 0.7, 0.9), (x - 3) / 10.0)),
                INGOT: ((0.96, 0.96, 0.99), (0.78, 0.78, 0.83), (0.58, 0.58, 0.63)),
                GOLD_I: ((1.0, 0.92, 0.45), (0.95, 0.78, 0.20), (0.75, 0.58, 0.12)),
                NETH_I: ((0.46, 0.42, 0.46), (0.30, 0.27, 0.30), (0.20, 0.18, 0.21)),
                ENDERIUM_I: (lambda x, y: _mix((0.4, 0.95, 0.85), (0.7, 0.4, 1.0), (x - 3) / 10.0 + 0.15),
                             lambda x, y: _mix((0.15, 0.80, 0.70), (0.55, 0.25, 0.90), (x - 3) / 10.0),
                             lambda x, y: _mix((0.1, 0.5, 0.45), (0.35, 0.15, 0.6), (x - 3) / 10.0)),
                GROYUM_I: (lambda x, y: _mix(GR_P, GR_O, (x - 3) / 10.0 + 0.15),
                           lambda x, y: _mix(GR_P, GR_O, (x - 3) / 10.0),
                           lambda x, y: _mix((0.4, 0.1, 0.55), (0.75, 0.35, 0.05), (x - 3) / 10.0))}[item]
        for y in range(5, 7):
            for x in range(4, 14): put(x, y, cols[0])
        for y in range(7, 12):
            for x in range(3, 13): put(x, y, cols[1])
        for y in range(6, 11):
            for x in range(13, 15): put(x, y, cols[2])
    elif item in (RAW_MEAT, COOKED_MEAT):
        raw = item == RAW_MEAT
        for y in range(S):
            for x in range(S):
                d = ((x - 7.0) / 6.0) ** 2 + ((y - 8.0) / 4.6) ** 2
                if d < 1.0:
                    if d > 0.72: c = (0.96, 0.88, 0.82) if raw else (0.36, 0.19, 0.09)
                    elif (x + y) % 5 == 0 and d < 0.5: c = (0.95, 0.65, 0.68) if raw else (0.40, 0.22, 0.10)
                    else: c = (0.88, 0.42, 0.48) if raw else (0.62, 0.34, 0.16)
                    put(x, y, c)
        for (x, y) in ((12, 5), (13, 4), (13, 6), (14, 5), (12, 6)):
            put(x, y, (0.95, 0.92, 0.85))
    elif item == ROTTEN:
        for y in range(S):
            for x in range(S):
                d = ((x - 7.5) / 5.5) ** 2 + ((y - 8.0) / 4.5) ** 2
                if d < 1.0 + 0.25 * (_rn(x, y, 710) - 0.5):
                    put(x, y, (0.45, 0.52, 0.28) if _rn(x, y, 711) > 0.35 else (0.35, 0.30, 0.20))
    elif item == APPLE:
        for y in range(S):
            for x in range(S):
                d = ((x - 7.5) / 5.2) ** 2 + ((y - 9.0) / 5.0) ** 2
                if d < 1.0:
                    put(x, y, (0.98, 0.40, 0.40) if (x < 6 and y < 8) else (0.85, 0.10, 0.10))
        put(7, 4, (0.35, 0.22, 0.10)); put(7, 3, (0.35, 0.22, 0.10))
        for (x, y) in ((8, 3), (9, 3), (9, 4)): put(x, y, (0.20, 0.70, 0.20))
    elif item == FIREWORK:
        for y in range(4, 12):
            for x in (6, 7, 8, 9):
                put(x, y, (0.85, 0.15, 0.15) if (y // 2) % 2 == 0 else (0.95, 0.95, 0.95))
        for (x, y) in ((7, 3), (8, 3), (7, 2), (8, 2), (7, 1)): put(x, y, (0.90, 0.20, 0.20))
        for y in range(12, 16):
            put(7, y, (0.50, 0.35, 0.15)); put(8, y, (0.50, 0.35, 0.15))
    elif item == ELYTRA:
        for y in range(3, 14):
            wdt = max(1, int(6 - abs(y - 5) * 0.55))
            for k in range(wdt):
                c = (0.60, 0.58, 0.72) if k % 3 else (0.42, 0.38, 0.58)
                put(7 - k, y, c); put(8 + k, y, c)
            put(7, y, (0.30, 0.27, 0.40)); put(8, y, (0.30, 0.27, 0.40))
    elif item == BONE:
        for i in range(10):
            put(3 + i, 12 - i, (0.95, 0.93, 0.86)); put(4 + i, 12 - i, (0.88, 0.86, 0.80))
        for (x, y) in ((2, 12), (2, 13), (3, 13), (13, 3), (14, 3), (13, 2)):
            put(x, y, (0.95, 0.93, 0.86))
    elif item == GUNPOWDER:
        for y in range(7, 14):
            half = y - 6
            for x in range(8 - half, 8 + half):
                if 0 <= x < S:
                    put(x, y, (0.38, 0.38, 0.41) if _rn(x, y, 720) > 0.3 else (0.20, 0.20, 0.22))
    elif item == EMERALD:
        for y in range(S):
            for x in range(S):
                d = abs(x - 7.5) / 6.0 + abs(y - 8.0) / 6.0
                if d <= 1.0:
                    put(x, y, (0.70, 1.0, 0.75) if (x < 8 and y < 8) else ((0.15, 0.80, 0.35) if d < 0.7 else (0.10, 0.55, 0.25)))
    elif item in (RAW_FISH, COOKED_FISH):
        raw = item == RAW_FISH
        for y in range(S):
            for x in range(S):
                d = ((x - 7.0) / 5.0) ** 2 + ((y - 8.0) / 3.2) ** 2
                if d < 1.0:
                    put(x, y, (0.55, 0.66, 0.78) if raw else (0.78, 0.46, 0.20)) if y < 8 else \
                        put(x, y, (0.85, 0.88, 0.92) if raw else (0.88, 0.60, 0.30))
        for (x, y) in ((11, 7), (12, 6), (12, 8), (13, 5), (13, 9), (13, 7)):
            put(x, y, (0.45, 0.56, 0.68) if raw else (0.62, 0.34, 0.14))
        put(4, 7, (0.05, 0.05, 0.08))
    elif item == CAR_I:
        for y in range(8, 12):
            for x in range(1, 15): put(x, y, (0.85, 0.12, 0.12))
        for y in range(5, 8):
            for x in range(4, 11): put(x, y, (0.55, 0.75, 0.92))
        for (cx_, cy_) in ((4, 12), (11, 12)):
            for dx_ in (-1, 0, 1):
                for dy_ in (-1, 0, 1): put(cx_ + dx_, cy_ + dy_, (0.08, 0.08, 0.1))
        put(14, 9, (1.0, 0.9, 0.3))
    elif item == PLANE_I:
        for y in range(2, 14): put(7, y, (0.95, 0.95, 0.98)); put(8, y, (0.88, 0.88, 0.92))
        for y in range(6, 9):
            for x in range(1, 15): put(x, y, (0.25, 0.45, 0.85))
        for y in range(11, 13):
            for x in range(5, 11): put(x, y, (0.25, 0.45, 0.85))
        put(7, 1, (0.85, 0.15, 0.15)); put(8, 1, (0.85, 0.15, 0.15))
    elif item == SHUTTLE_I:
        for y in range(3, 13):
            for x in (6, 7, 8, 9): put(x, y, (0.95, 0.95, 0.98))
        for (x, y) in ((7, 1), (8, 1), (6, 2), (7, 2), (8, 2), (9, 2)): put(x, y, (0.12, 0.12, 0.15))
        for y in range(6, 13):
            for x in (4, 5, 10, 11): put(x, y, (0.95, 0.5, 0.1))
        for y in range(10, 12):
            for x in range(2, 14): put(x, y, (0.15, 0.15, 0.2))
        for x in (6, 7, 8, 9): put(x, 13, (1.0, 0.7, 0.1))
        put(7, 14, (1.0, 0.5, 0.1)); put(8, 14, (1.0, 0.5, 0.1))
    elif item == ROCKET_FUEL:
        for y in range(4, 14):
            for x in range(5, 11): put(x, y, (0.85, 0.15, 0.15))
        for y in (7, 8, 9):
            for x in range(5, 11): put(x, y, (0.95, 0.95, 0.95))
        for x in (6, 7, 8, 9): put(x, 3, (0.5, 0.5, 0.55))
        put(7, 2, (0.5, 0.5, 0.55)); put(8, 2, (0.5, 0.5, 0.55))
    elif item == SPACE_HELMET:
        for y in range(S):
            for x in range(S):
                d = ((x - 7.5) / 6.5) ** 2 + ((y - 8.0) / 6.5) ** 2
                if d < 1.0:
                    put(x, y, (0.92, 0.94, 0.98) if d < 0.8 else (0.65, 0.7, 0.8))
        for y in range(6, 11):
            for x in range(4, 12):
                if ((x - 7.5) / 4.0) ** 2 + ((y - 8.0) / 2.6) ** 2 < 1.0:
                    put(x, y, (0.95, 0.75, 0.25) if (x < 7 and y < 8) else (0.12, 0.28, 0.5))
    elif item in ARMOR:
        piece, tier = ARMOR[item]
        col = _tier_fn(tier, True)
        cells = set()
        if piece == 0:                           # kask
            for y, x0, x1 in ((3, 5, 10), (4, 4, 11), (5, 3, 12), (6, 3, 12), (7, 3, 12),
                              (8, 3, 12), (9, 3, 5), (9, 10, 12)):
                for x in range(x0, x1 + 1): cells.add((x, y))
            for x in range(6, 10):
                for y in range(7, 10): cells.discard((x, y))
        elif piece == 1:                         # gogusluk
            for y in range(3, 14):
                for x in range(4, 12): cells.add((x, y))
            for y in range(3, 9):
                for x in (2, 3, 12, 13): cells.add((x, y))
            for x in range(6, 10):
                for y in range(3, 5): cells.discard((x, y))
        elif piece == 2:                         # pantolon
            for y in range(2, 6):
                for x in range(3, 13): cells.add((x, y))
            for y in range(6, 14):
                for x in (3, 4, 5, 6, 9, 10, 11, 12): cells.add((x, y))
        else:                                    # bot
            for y in range(8, 11):
                for x in (3, 4, 5, 10, 11, 12): cells.add((x, y))
            for y in range(11, 14):
                for x in (2, 3, 4, 5, 6, 9, 10, 11, 12, 13): cells.add((x, y))
        fill(cells, col)
    else:
        kind, tier = TOOLS[item]
        mat = _tier_fn(tier)
        if kind != "sword":
            for i in range(10):
                put(2 + i, 13 - i, HAN); put(3 + i, 13 - i, HAN)
        if kind == "pick":
            for k in range(-4, 5):
                put(10 + k, 5 + k, mat); put(11 + k, 5 + k, mat)
        elif kind == "axe":
            for y, x0, x1 in ((2, 8, 11), (3, 8, 12), (4, 9, 13), (5, 10, 13), (6, 11, 13)):
                for x in range(x0, x1 + 1): put(x, y, mat)
        elif kind == "shovel":
            for y in range(S):
                for x in range(S):
                    if (x - 11.5) ** 2 + (y - 3.5) ** 2 <= 7.5: put(x, y, mat)
        else:
            for i in range(9):
                put(6 + i, 9 - i, mat); put(7 + i, 9 - i, mat)
            for k in range(-2, 3):
                put(6 + k, 10 + k, (0.35, 0.35, 0.38))
            for i in range(4):
                put(5 - i, 11 + i, HAN)
    return _pix_tex(pix, S, "item%d" % item)

def make_icons():
    icons = {}
    for b in BTILES:
        icons[b] = make_iso_icon(b)
    for it in ITEM_IDS:
        icons[it] = make_item_icon(it)
    return icons

def make_item_sprite(item):
    cm = CardMaker("item")
    cm.set_frame(-0.2, 0.2, -0.2, 0.2)
    np_ = NodePath(cm.generate())
    np_.set_texture(ICONS[item])
    np_.set_transparency(True)
    np_.set_two_sided(True)
    return np_

def make_portal_tex(kind):
    """Portal girdabi: nether mor, boliga mor-turuncu, end koyu yildizli, return gri-yesil."""
    img = PNMImage(T, T, 4)
    for y in range(T):
        for x in range(T):
            n = _fbm(x, y, 700 if kind == "nether" else 710)
            n2 = _sn(x + 5, y + 9, 8, 720)
            t = n * 1.3 - 0.1 + (n2 - 0.5) * 0.4
            a = max(0.4, min(0.9, 0.5 + 0.4 * t))
            if kind == "nether":
                c = _mix((0.30, 0.05, 0.60), (0.82, 0.42, 1.0), t)
            elif kind == "boliga":
                c = _mix(GR_P, GR_O, t)
            elif kind == "end":
                c = _mix((0.02, 0.05, 0.10), (0.15, 0.45, 0.50), t * 0.8)
                if _rn(x, y, 730) > 0.955:
                    c = (0.8, 1.0, 0.95)
                a = 0.92
            else:
                c = _mix((0.10, 0.18, 0.12), (0.45, 0.80, 0.55), t)
            img.set_xel(x, y, c[0], c[1], c[2])
            img.set_alpha(x, y, a)
    tex = Texture("portal_" + kind)
    tex.load(img)
    tex.set_magfilter(SamplerState.FT_linear)
    tex.set_minfilter(SamplerState.FT_linear)
    return tex

HEART = ((0, 1, 1, 0, 0, 0, 1, 1, 0),
         (1, 1, 1, 1, 0, 1, 1, 1, 1),
         (1, 1, 1, 1, 1, 1, 1, 1, 1),
         (1, 1, 1, 1, 1, 1, 1, 1, 1),
         (0, 1, 1, 1, 1, 1, 1, 1, 0),
         (0, 0, 1, 1, 1, 1, 1, 0, 0),
         (0, 0, 0, 1, 1, 1, 0, 0, 0),
         (0, 0, 0, 0, 1, 0, 0, 0, 0))

def make_hearts():
    """Kalp dokulari (dolu / yarim / bos) - kodla cizilir."""
    cells = {(x + 1, y + 1) for y, row in enumerate(HEART) for x, v in enumerate(row) if v}
    out = {(x + dx, y + dy) for (x, y) in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - cells
    res = {}
    for kind in ("full", "half", "empty"):
        img = PNMImage(11, 10, 4)
        img.fill(0, 0, 0)
        img.alpha_fill(0.0)
        for (x, y) in out:
            img.set_xel(x, y, 0.04, 0.0, 0.0)
            img.set_alpha(x, y, 1.0)
        for (x, y) in cells:
            red = kind == "full" or (kind == "half" and x <= 5)
            if red:
                if (x, y) == (2, 2): c = (1.0, 0.65, 0.65)
                elif y >= 6: c = (0.72, 0.06, 0.06)
                else: c = (0.88, 0.12, 0.12)
            else:
                c = (0.24, 0.09, 0.09)
            img.set_xel(x, y, c[0], c[1], c[2])
            img.set_alpha(x, y, 1.0)
        tex = Texture("heart_" + kind)
        tex.load(img)
        tex.set_magfilter(SamplerState.FT_nearest)
        tex.set_minfilter(SamplerState.FT_nearest)
        res[kind] = tex
    return res

def tile_uv(t):
    e = 0.5 / (ATLAS_N * T)
    s = 1.0 / ATLAS_N
    r, c = t // ATLAS_N, t % ATLAS_N
    return (c * s + e, 1 - (r + 1) * s + e, (c + 1) * s - e, 1 - r * s - e)

FACEV = {}
for _b, (_tt, _tb, _ts) in BTILES.items():
    _lst = []
    for _f in range(6):
        _t = _tt if _f == 0 else (_tb if _f == 1 else _ts)
        _u0, _v0, _u1, _v1 = tile_uv(_t)
        _lst.append(tuple((ox, oy, oz, _u1 if cu else _u0, _v1 if cv else _v0)
                          for (ox, oy, oz), (cu, cv) in zip(QUADS[_f], UVQ[_f])))
    FACEV[_b] = _lst


FOOD_PAT = ((0, 0, 0, 0, 1, 1, 1, 0, 0),
            (0, 0, 0, 1, 1, 1, 1, 1, 0),
            (0, 0, 0, 1, 1, 1, 1, 1, 0),
            (0, 0, 0, 0, 1, 1, 1, 0, 0),
            (0, 0, 0, 2, 2, 0, 0, 0, 0),
            (0, 0, 2, 2, 0, 0, 0, 0, 0),
            (0, 2, 2, 0, 0, 0, 0, 0, 0),
            (2, 2, 0, 0, 0, 0, 0, 0, 0))
FOODTEX = {}

def make_food():
    """Aclik cubugu: tavuk but dokulari (dolu / yarim / bos)."""
    cells = {(x + 1, y + 1): v for y, row in enumerate(FOOD_PAT) for x, v in enumerate(row) if v}
    out = {(x + dx, y + dy) for (x, y) in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - set(cells)
    res = {}
    for kind in ("full", "half", "empty"):
        img = PNMImage(11, 10, 4)
        img.fill(0, 0, 0)
        img.alpha_fill(0.0)
        for (x, y) in out:
            img.set_xel(x, y, 0.05, 0.02, 0.0)
            img.set_alpha(x, y, 1.0)
        for (x, y), v in cells.items():
            on = kind == "full" or (kind == "half" and x >= 5)
            if not on:
                c = (0.25, 0.18, 0.12)
            elif v == 2:
                c = (0.95, 0.92, 0.85)
            else:
                c = (0.78, 0.42, 0.18) if y < 3 else (0.62, 0.32, 0.12)
            img.set_xel(x, y, c[0], c[1], c[2])
            img.set_alpha(x, y, 1.0)
        tex = Texture("food_" + kind)
        tex.load(img)
        tex.set_magfilter(SamplerState.FT_nearest)
        tex.set_minfilter(SamplerState.FT_nearest)
        res[kind] = tex
    return res
# ===================================================================== DUNYALAR
class Dim:
    def __init__(self, idx):
        self.idx = idx
        self.data = {}; self.occ = {}; self.edited = set()
        self.nodes = {}; self.mods = {}
        self.portals = []
        self.vehicles = []
        self.root = None

DIMS = [Dim(0), Dim(1), Dim(2), Dim(3), Dim(4), Dim(5), Dim(6)]
DIM = 0
DATA, OCC, EDITED, NODES, MODS = DIMS[0].data, DIMS[0].occ, DIMS[0].edited, DIMS[0].nodes, DIMS[0].mods
ROOT = None
DARK = 0.5
DIM_INFO = {0: dict(sky=SKY, fog=SKY, dark=0.5, fogr=(0.55, 0.95)),
            1: dict(sky=(0.22, 0.05, 0.04), fog=(0.30, 0.07, 0.05), dark=0.82, fogr=(0.10, 0.75)),
            2: dict(sky=(0.50, 0.28, 0.46), fog=(0.50, 0.28, 0.46), dark=0.70, fogr=(0.35, 0.90)),
            3: dict(sky=(0.03, 0.02, 0.07), fog=(0.03, 0.02, 0.07), dark=0.95, fogr=(0.80, 1.50)),
            4: dict(sky=(0.14, 0.08, 0.26), fog=(0.14, 0.08, 0.26), dark=0.75, fogr=(0.35, 0.90)),
            5: dict(sky=(0.01, 0.01, 0.03), fog=(0.01, 0.01, 0.03), dark=0.90, fogr=(3.0, 4.0)),
            6: dict(sky=(0.55, 0.72, 0.95), fog=(0.55, 0.72, 0.95), dark=0.85, fogr=(0.70, 1.30))}
DIM_NAME = {0: "Ana dunya", 1: "Nether", 2: "Boliga", 3: "End", 4: "End Ulkesi", 5: "Ay", 6: "Sirius A"}
DIM_GRAV = {0: 25.0, 1: 25.0, 2: 25.0, 3: 25.0, 4: 25.0, 5: 5.0, 6: 18.0}   # yercekimi
NO_AIR = (5, 6)                                                             # havasiz boyutlar

def set_dim(i):
    global DIM, DATA, OCC, EDITED, NODES, MODS, ROOT, DARK
    DIM = i
    d = DIMS[i]
    DATA, OCC, EDITED, NODES, MODS = d.data, d.occ, d.edited, d.nodes, d.mods
    ROOT = d.root
    DARK = DIM_INFO[i]["dark"]

def clear_world():
    for d in DIMS:
        for nd in d.nodes.values():
            if nd is not None:
                nd.remove_node()
        d.nodes.clear(); d.data.clear(); d.occ.clear(); d.edited.clear(); d.mods.clear()
        for p in d.portals:
            if p.get("node") is not None:
                p["node"].remove_node()
        del d.portals[:]
    set_dim(0)

def reset_world(seed):
    global SEED
    SEED = seed
    VCACHE.clear()
    _CC.clear()
    clear_world()

# ===================================================================== DUNYA URETIMI
def vnoise(x, y, so=0):
    ix = math.floor(x); iy = math.floor(y)
    fx = x - ix; fy = y - iy
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    s = SEED + so
    a = _rn(ix, iy, s); b = _rn(ix + 1, iy, s)
    c = _rn(ix, iy + 1, s); d = _rn(ix + 1, iy + 1, s)
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy

def height(x, y):
    h = int(8 + 14 * vnoise(x / 40.0, y / 40.0) + 6 * vnoise(x / 14.0, y / 14.0)
            + 2 * vnoise(x / 5.0, y / 5.0))
    oc = vnoise(x / 110.0, y / 110.0, 5000)          # denizler: genis cukurluklar
    if oc < 0.44:
        h -= int((0.44 - oc) * 70)
    return max(h, 3)

def _put(d, occ, lx, ly, z, b):
    """occ[0:256] = kati blok maskesi, occ[256:512] = su maskesi."""
    ci = lx * 16 + ly
    d[ci * H + z] = b
    bit = 1 << z
    if b == WATER:
        occ[256 + ci] |= bit
        occ[ci] &= ~bit
    elif b:
        occ[ci] |= bit
        occ[256 + ci] &= ~bit
    else:
        occ[ci] &= ~bit
        occ[256 + ci] &= ~bit

def _carve(d, occ, cx, cy, so=0):
    bx, by = cx * 16, cy * 16
    for ox in range(cx - 3, cx + 4):
        for oy in range(cy - 3, cy + 4):
            r = random.Random((ox * 73856093 ^ oy * 19349663 ^ (SEED + so) * 83492791) & _M)
            if r.random() > 0.45:
                continue
            x = ox * 16 + r.random() * 16
            y = oy * 16 + r.random() * 16
            z = r.uniform(6, 22)
            yaw = r.uniform(0, 6.2832); pit = r.uniform(-0.3, 0.3)
            rad = r.uniform(1.6, 2.8)
            for _ in range(r.randint(10, 18)):
                cp = math.cos(pit)
                x += math.cos(yaw) * cp * 1.8; y += math.sin(yaw) * cp * 1.8
                z += math.sin(pit) * 1.8
                yaw += r.uniform(-0.5, 0.5)
                pit = max(-0.6, min(0.6, pit + r.uniform(-0.25, 0.25)))
                rad = max(1.4, min(3.0, rad + r.uniform(-0.3, 0.3)))
                x0 = max(bx, int(math.floor(x - rad))); x1 = min(bx + 15, int(math.ceil(x + rad)))
                y0 = max(by, int(math.floor(y - rad))); y1 = min(by + 15, int(math.ceil(y + rad)))
                if x0 > x1 or y0 > y1:
                    continue
                z0 = max(2, int(math.floor(z - rad))); z1 = min(H - 2, int(math.ceil(z + rad)))
                r2 = rad * rad
                for wx in range(x0, x1 + 1):
                    for wy in range(y0, y1 + 1):
                        ci = (wx - bx) * 16 + (wy - by)
                        for zz in range(z0, z1 + 1):
                            if (wx - x) ** 2 + (wy - y) ** 2 + (zz - z) ** 2 <= r2:
                                if d[ci * H + zz]:
                                    d[ci * H + zz] = 0
                                    occ[ci] &= ~(1 << zz)

def _veins(d, r, ore, tries, zlo, zhi, size, base):
    """Cevher damarlari: rastgele yuruyerek 'base' bloklarinin icine yerlestirir."""
    for _ in range(tries):
        lx, ly, z = r.randrange(16), r.randrange(16), r.randrange(zlo, zhi)
        for _k in range(size):
            if 0 <= lx < 16 and 0 <= ly < 16 and 1 <= z < H - 1:
                i = (lx * 16 + ly) * H + z
                if d[i] in base:
                    d[i] = ore
            lx += r.randint(-1, 1); ly += r.randint(-1, 1); z += r.randint(-1, 1)

def gen_overworld(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    hm = [0] * 256
    for lx in range(16):
        for ly in range(16):
            h = height(bx + lx, by + ly)
            ci = lx * 16 + ly; col = ci * H
            hm[ci] = h
            s = h - 3
            beach = h <= SEA + 1
            d[col:col + s] = b"\x03" * s
            d[col + s:col + h] = (b"\x04" if beach else b"\x02") * 3
            d[col + h] = SAND if beach else GRASS
            d[col] = BEDROCK
            occ[ci] = (1 << (h + 1)) - 1
    _carve(d, occ, cx, cy, 0)
    r = random.Random((cx * 668265263 ^ cy * 374761393 ^ SEED) & _M)
    _veins(d, r, COAL, 20, 2, 34, 6, (STONE,))
    _veins(d, r, IRON, 14, 2, 26, 4, (STONE,))
    _veins(d, r, GOLD, 5, 2, 16, 3, (STONE,))
    _veins(d, r, DIAMOND, 4, 2, 12, 2, (STONE,))
    # agaclar
    for wx in range(bx - 2, bx + 18):
        for wy in range(by - 2, by + 18):
            if _rn(wx, wy, SEED + 99) > 0.008:
                continue
            h = height(wx, wy)
            if h <= SEA + 2 or h > 26:
                continue
            top = h + 4 + int(_rn(wx, wy, SEED + 7) * 3)
            lx, ly = wx - bx, wy - by
            if 0 <= lx < 16 and 0 <= ly < 16:
                for z in range(h + 1, top + 1):
                    _put(d, occ, lx, ly, z, LOG)
            for dz in (-2, -1, 0, 1):
                rr = 2 if dz < 0 else 1
                for ddx in range(-rr, rr + 1):
                    for ddy in range(-rr, rr + 1):
                        if abs(ddx) == rr and abs(ddy) == rr:
                            continue
                        llx, lly = lx + ddx, ly + ddy
                        if 0 <= llx < 16 and 0 <= lly < 16 and (llx * 16 + lly) * H + top + dz < len(d):
                            if not d[(llx * 16 + lly) * H + top + dz]:
                                _put(d, occ, llx, lly, top + dz, LEAVES)
    # denizler ve goller: deniz seviyesine kadar su
    for ci in range(256):
        h = hm[ci]
        if h < SEA:
            col = ci * H
            m = 0
            for z in range(h + 1, SEA + 1):
                if not d[col + z]:
                    d[col + z] = WATER
                    m |= 1 << z
            occ[256 + ci] = m

LAVA_L = 15

def gen_nether(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    FL = [0] * 256; CE = [0] * 256
    NR = bytes([NETHERRACK])
    for lx in range(16):
        for ly in range(16):
            wx = bx + lx; wy = by + ly
            f = int(11 + 11 * vnoise(wx / 28.0, wy / 28.0, 1000) + 4 * vnoise(wx / 9.0, wy / 9.0, 1001))
            c = int(40 - 7 * vnoise(wx / 24.0 + 50, wy / 24.0 + 50, 1002) - 2 * vnoise(wx / 7.0, wy / 7.0, 1003))
            if c < f + 8: c = f + 8
            if c > H - 3: c = H - 3
            ci = lx * 16 + ly; col = ci * H
            FL[ci] = f; CE[ci] = c
            d[col:col + f + 1] = NR * (f + 1)
            d[col + c:col + H] = NR * (H - c)
            d[col] = BEDROCK; d[col + H - 1] = BEDROCK
            m = ((1 << (f + 1)) - 1) | (((1 << (H - c)) - 1) << c)
            if f < LAVA_L:
                for z in range(f + 1, LAVA_L + 1):
                    d[col + z] = LAVA
                    m |= 1 << z
            elif vnoise(wx / 12.0, wy / 12.0, 1004) > 0.62:
                d[col + f] = SOULSAND
            rr = _rn(wx, wy, SEED + 1010)
            if rr < 0.05:                         # sarkitlar
                for k in range(1, 3 + int(rr * 80) % 4):
                    z = c - k
                    if z > f + 2:
                        d[col + z] = NETHERRACK; m |= 1 << z
            elif rr > 0.965 and f >= LAVA_L:      # dikitler
                for k in range(1, 3 + int((rr - 0.965) * 200) % 4):
                    z = f + k
                    if z < c - 2:
                        d[col + z] = NETHERRACK; m |= 1 << z
            occ[ci] = m
    r = random.Random((cx * 668265263 ^ cy * 374761393 ^ (SEED + 77)) & _M)
    for _ in range(3):                            # isik tasi kumeleri (tavanda)
        lx0, ly0 = r.randrange(16), r.randrange(16)
        cz = CE[lx0 * 16 + ly0]
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                for dz in range(-3, 2):
                    x = lx0 + dx; y = ly0 + dy; z = cz + dz
                    if 0 <= x < 16 and 0 <= y < 16 and dx * dx + dy * dy + dz * dz <= 6 \
                            and r.random() < 0.8:
                        ci = x * 16 + y
                        if FL[ci] + 3 < z < H - 1:
                            d[ci * H + z] = GLOW
                            occ[ci] |= 1 << z
    _veins(d, r, NGOLD, 16, 2, 40, 4, (NETHERRACK,))
    _veins(d, r, DEBRIS, 10, 3, 34, 3, (NETHERRACK,))

def gen_boliga(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    BS = bytes([BSTONE]); BO = bytes([BSOIL])
    for lx in range(16):
        for ly in range(16):
            wx = bx + lx; wy = by + ly
            h = int(14 + 12 * vnoise(wx / 36.0, wy / 36.0, 2000) + 6 * vnoise(wx / 12.0, wy / 12.0, 2001)
                    + 2 * vnoise(wx / 5.0, wy / 5.0, 2002))
            ci = lx * 16 + ly; col = ci * H
            s = h - 2
            d[col:col + s] = BS * s
            d[col + s:col + h + 1] = BO * 3
            d[col] = BEDROCK
            m = (1 << (h + 1)) - 1
            r0 = _rn(wx, wy, SEED + 2010)
            if r0 > 0.993:                        # igne kuleler (tepede groyum)
                L = 6 + int((r0 - 0.993) * 2000) % 9
                zt = min(h + L, H - 3)
                for z in range(h + 1, zt + 1):
                    d[col + z] = BSTONE; m |= 1 << z
                d[col + zt] = GROYUM
            occ[ci] = m
    _carve(d, occ, cx, cy, 2000)
    r = random.Random((cx * 668265263 ^ cy * 374761393 ^ (SEED + 2077)) & _M)
    _veins(d, r, GROYUM, 14, 2, 30, 5, (BSTONE,))
    _veins(d, r, GOLD, 5, 2, 20, 3, (BSTONE,))
    _veins(d, r, DIAMOND, 3, 2, 14, 2, (BSTONE,))

# ---- koyler ---------------------------------------------------------------
VCACHE = {}
VR = 96                      # koy bolgesi (blok)

def village_of(rx, ry):
    key = (SEED, rx, ry)
    v = VCACHE.get(key)
    if v is not None:
        return v
    r = random.Random((rx * 73856093 ^ ry * 19349663 ^ SEED * 83492791 ^ 0x5151) & _M)
    blds = []
    if r.random() < 0.38:
        cx = rx * VR + 28 + int(r.random() * 40)
        cy = ry * VR + 28 + int(r.random() * 40)
        hc = height(cx, cy)
        if SEA + 3 <= hc <= 24:
            for i in range(-2, 3):
                for j in range(-2, 3):
                    if i == 0 and j == 0:
                        blds.append(dict(kind="well", x0=cx - 1, y0=cy - 1, w=3, l=3, fz=hc))
                    elif r.random() < 0.42:
                        w = r.choice((5, 6, 7)); l = r.choice((5, 6, 7))
                        x0 = cx + i * 12 - w // 2 + r.randint(-1, 1)
                        y0 = cy + j * 12 - l // 2 + r.randint(-1, 1)
                        fz = height(x0 + w // 2, y0 + l // 2)
                        if fz < SEA + 3:
                            continue
                        blds.append(dict(kind="house", x0=x0, y0=y0, w=w, l=l, fz=fz,
                                         chest=r.random() < 0.75, extra=r.randrange(3),
                                         door=r.randrange(4)))
    VCACHE[key] = blds
    return blds

def _build_struct(d, occ, bx, by, b):
    x0, y0, w, l, fz = b["x0"], b["y0"], b["w"], b["l"], b["fz"]

    def put(x, y, z, blk):
        lx, ly = x - bx, y - by
        if 0 <= lx < 16 and 0 <= ly < 16 and 1 <= z < H - 1:
            _put(d, occ, lx, ly, z, blk)

    for x in range(x0 - 1, x0 + w + 1):
        for y in range(y0 - 1, y0 + l + 1):
            lx, ly = x - bx, y - by
            if not (0 <= lx < 16 and 0 <= ly < 16):
                continue
            ht = height(x, y)
            inside = x0 <= x < x0 + w and y0 <= y < y0 + l
            for z in range(fz + 1, fz + 9):
                put(x, y, z, 0)
            for z in range(ht + 1, fz):
                put(x, y, z, COBBLE)
            put(x, y, fz, COBBLE if inside else GRASS)
    if b["kind"] == "well":
        for x in range(x0, x0 + 3):
            for y in range(y0, y0 + 3):
                put(x, y, fz + 1, CHEST if (x == x0 + 1 and y == y0 + 1) else COBBLE)
        return
    for x in range(x0, x0 + w):
        for y in range(y0, y0 + l):
            edge = x in (x0, x0 + w - 1) or y in (y0, y0 + l - 1)
            corner = x in (x0, x0 + w - 1) and y in (y0, y0 + l - 1)
            for z in range(fz + 1, fz + 4):
                if corner: put(x, y, z, LOG)
                elif edge: put(x, y, z, PLANKS)
                else: put(x, y, z, 0)
            put(x, y, fz + 4, PLANKS)
    mx, my = x0 + w // 2, y0 + l // 2
    door = [(mx, y0), (mx, y0 + l - 1), (x0, my), (x0 + w - 1, my)][b["door"]]
    for z in (fz + 1, fz + 2):
        put(door[0], door[1], z, 0)
    for (wx_, wy_) in ((x0, y0 + 1), (x0 + w - 1, y0 + l - 2), (x0 + 1, y0), (x0 + w - 2, y0 + l - 1)):
        if (wx_, wy_) != door:
            put(wx_, wy_, fz + 2, 0)
    if b["chest"]:
        put(x0 + 1, y0 + 1, fz + 1, CHEST)
    if b["extra"] == 1:
        put(x0 + w - 2, y0 + 1, fz + 1, CRAFT)
    elif b["extra"] == 2:
        put(x0 + w - 2, y0 + 1, fz + 1, FURN)

def gen_villages(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    for rx in range((bx - 24) // VR, (bx + 40) // VR + 1):
        for ry in range((by - 24) // VR, (by + 40) // VR + 1):
            for b in village_of(rx, ry):
                if b["x0"] + b["w"] < bx - 1 or b["x0"] > bx + 16 or \
                        b["y0"] + b["l"] < by - 1 or b["y0"] > by + 16:
                    continue
                _build_struct(d, occ, bx, by, b)

# ---- end boyutu ve end ulkesi ---------------------------------------------
def gen_end(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    ES = bytes([ENDSTONE])
    pill = []
    for i in range(10):
        a = i * math.pi / 5.0
        pill.append((int(round(math.cos(a) * 22)), int(round(math.sin(a) * 22)), 10 + (i * 5) % 13))
    for lx in range(16):
        for ly in range(16):
            wx = bx + lx; wy = by + ly
            r = math.hypot(wx, wy)
            if r > 35:
                continue
            ci = lx * 16 + ly; col = ci * H
            top = int(24 - max(0.0, r - 26) * 0.7 + vnoise(wx / 6.0, wy / 6.0, 3000) * 1.6)
            bot = max(2, top - int(4 + 9 * (1 - r / 35.0)))
            n = top - bot + 1
            d[col + bot:col + top + 1] = ES * n
            m = ((1 << n) - 1) << bot
            for (px, py, ph) in pill:
                if (wx - px) ** 2 + (wy - py) ** 2 <= 5.3:
                    for z in range(top + 1, min(H - 1, top + 1 + ph)):
                        d[col + z] = OBSIDIAN
                        m |= 1 << z
            occ[ci] = m

def gen_endland(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    ES = bytes([ENDSTONE])
    for lx in range(16):
        for ly in range(16):
            wx = bx + lx; wy = by + ly
            h = endland_height(wx, wy)
            ci = lx * 16 + ly; col = ci * H
            d[col:col + h + 1] = ES * (h + 1)
            d[col] = BEDROCK
            m = (1 << (h + 1)) - 1
            r0 = _rn(wx, wy, SEED + 4010)
            if r0 > 0.994:                            # obsidyen kuleler (tepede enderium)
                L = 6 + int((r0 - 0.994) * 2500) % 10
                zt = min(h + L, H - 3)
                for z in range(h + 1, zt + 1):
                    d[col + z] = OBSIDIAN; m |= 1 << z
                d[col + zt] = ENDERIUM
            occ[ci] = m
    _carve(d, occ, cx, cy, 4000)
    r = random.Random((cx * 668265263 ^ cy * 374761393 ^ (SEED + 4077)) & _M)
    _veins(d, r, ENDERIUM, 12, 2, 30, 5, (ENDSTONE,))
    _veins(d, r, DIAMOND, 4, 2, 14, 2, (ENDSTONE,))
    _veins(d, r, GOLD, 5, 2, 20, 3, (ENDSTONE,))

# ---- yagmaci kuleleri ve end kuleleri -------------------------------------
OR_ = 160                    # yagmaci kulesi bolgesi
ER_ = 112                    # end kulesi bolgesi

def endland_height(x, y):
    return int(14 + 12 * vnoise(x / 34.0, y / 34.0, 4000) + 5 * vnoise(x / 11.0, y / 11.0, 4001)
               + 2 * vnoise(x / 5.0, y / 5.0, 4002))

def outpost_of(rx, ry):
    key = ("o", SEED, rx, ry)
    if key in VCACHE:
        return VCACHE[key]
    r = random.Random((rx * 73856093 ^ ry * 19349663 ^ SEED * 83492791 ^ 0x7777) & _M)
    o = None
    if r.random() < 0.30:
        cx = rx * OR_ + 30 + int(r.random() * 100)
        cy = ry * OR_ + 30 + int(r.random() * 100)
        hc = height(cx, cy)
        if SEA + 3 <= hc <= 24:
            o = dict(kind="outpost", x0=cx - 3, y0=cy - 3, fz=hc, wall=COBBLE, corner=LOG,
                     floor=PLANKS, step=PLANKS, found=COBBLE, ground=GRASS, nchest=2)
    VCACHE[key] = o
    return o

def endtower_of(rx, ry):
    key = ("e", SEED, rx, ry)
    if key in VCACHE:
        return VCACHE[key]
    r = random.Random((rx * 73856093 ^ ry * 19349663 ^ SEED * 83492791 ^ 0x3333) & _M)
    o = None
    if r.random() < 0.35:
        cx = rx * ER_ + 20 + int(r.random() * 70)
        cy = ry * ER_ + 20 + int(r.random() * 70)
        hc = endland_height(cx, cy)
        if 8 <= hc <= 26:
            o = dict(kind="endtower", x0=cx - 3, y0=cy - 3, fz=hc, wall=ENDSTONE, corner=OBSIDIAN,
                     floor=OBSIDIAN, step=ENDSTONE, found=ENDSTONE, ground=ENDSTONE, nchest=3)
    VCACHE[key] = o
    return o

def _build_tower(d, occ, bx, by, b, hfun):
    x0, y0, fz, S = b["x0"], b["y0"], b["fz"], 7

    def put(x, y, z, blk):
        lx, ly = x - bx, y - by
        if 0 <= lx < 16 and 0 <= ly < 16 and 1 <= z < H - 1:
            _put(d, occ, lx, ly, z, blk)

    for x in range(x0 - 2, x0 + S + 2):
        for y in range(y0 - 2, y0 + S + 2):
            if not (bx <= x < bx + 16 and by <= y < by + 16):
                continue
            ht = hfun(x, y)
            inside = x0 <= x < x0 + S and y0 <= y < y0 + S
            for z in range(fz + 1, fz + 18):
                put(x, y, z, 0)
            for z in range(ht + 1, fz):
                put(x, y, z, b["found"])
            put(x, y, fz, b["found"] if inside else b["ground"])
    for x in range(x0, x0 + S):
        for y in range(y0, y0 + S):
            if x in (x0, x0 + S - 1) or y in (y0, y0 + S - 1):
                corner = x in (x0, x0 + S - 1) and y in (y0, y0 + S - 1)
                for z in range(fz + 1, fz + 13):
                    put(x, y, z, b["corner"] if corner else b["wall"])
    ring = [(x0 + 1 + i, y0 + 1) for i in range(5)] + [(x0 + 5, y0 + 1 + i) for i in range(1, 5)] \
        + [(x0 + 5 - i, y0 + 5) for i in range(1, 5)] + [(x0 + 1, y0 + 5 - i) for i in range(1, 4)]
    for i in range(13):                              # sarmal rampa: yukselen sutunlar (ilk hucre zemin)
        sx, sy = ring[i]
        for z in range(fz + 1, fz + 1 + i):
            put(sx, sy, z, b["step"])
    holes = {ring[10], ring[11], ring[12]}
    for x in range(x0, x0 + S):
        for y in range(y0, y0 + S):
            if (x, y) not in holes:
                put(x, y, fz + 13, b["floor"])
            if (x in (x0, x0 + S - 1) or y in (y0, y0 + S - 1)) and (x + y) % 2 == 0:
                put(x, y, fz + 14, b["wall"])
    for z in (fz + 1, fz + 2, fz + 3):               # kapi (guney duvar)
        put(x0 + 1, y0, z, 0)
    spots = [(x0 + 3, y0 + 3), (x0 + 2, y0 + 3), (x0 + 4, y0 + 3)]
    for i in range(b["nchest"]):
        put(spots[i][0], spots[i][1], fz + 14, CHEST_R)

def gen_outposts(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    for rx in range((bx - 20) // OR_, (bx + 36) // OR_ + 1):
        for ry in range((by - 20) // OR_, (by + 36) // OR_ + 1):
            o = outpost_of(rx, ry)
            if o and not (o["x0"] + 9 < bx or o["x0"] - 2 > bx + 16 or o["y0"] + 9 < by or o["y0"] - 2 > by + 16):
                _build_tower(d, occ, bx, by, o, height)

def gen_endtowers(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    for rx in range((bx - 20) // ER_, (bx + 36) // ER_ + 1):
        for ry in range((by - 20) // ER_, (by + 36) // ER_ + 1):
            o = endtower_of(rx, ry)
            if o and not (o["x0"] + 9 < bx or o["x0"] - 2 > bx + 16 or o["y0"] + 9 < by or o["y0"] - 2 > by + 16):
                _build_tower(d, occ, bx, by, o, endland_height)

def structures_near(x, y, rad):
    """Yakindaki koy evleri ve yagmaci kuleleri: (tur, x, y, zemin_z)"""
    out = []
    for rx in range(int((x - rad) // VR), int((x + rad) // VR) + 1):
        for ry in range(int((y - rad) // VR), int((y + rad) // VR) + 1):
            for b in village_of(rx, ry):
                if b["kind"] == "house":
                    hx, hy = b["x0"] + b["w"] // 2, b["y0"] + b["l"] // 2
                    if math.hypot(hx - x, hy - y) < rad:
                        out.append(("village", hx, hy, b["fz"]))
    for rx in range(int((x - rad) // OR_), int((x + rad) // OR_) + 1):
        for ry in range(int((y - rad) // OR_), int((y + rad) // OR_) + 1):
            o = outpost_of(rx, ry)
            if o and math.hypot(o["x0"] + 3 - x, o["y0"] + 3 - y) < rad:
                out.append(("outpost", o["x0"] + 3, o["y0"] + 3, o["fz"]))
    return out

# ---- ay ve sirius A ------------------------------------------------------
_CC = {}

def _crater(cx_, cy_):
    k = (SEED, cx_, cy_)
    c = _CC.get(k)
    if c is None:
        if _rn(cx_, cy_, SEED + 6010) < 0.55:
            c = ((cx_ + _rn(cx_, cy_, SEED + 6011)) * 48.0, (cy_ + _rn(cx_, cy_, SEED + 6012)) * 48.0,
                 6.0 + _rn(cx_, cy_, SEED + 6013) * 14.0)
        else:
            c = ()
        _CC[k] = c
    return c

def moon_height(x, y):
    h = 16 + 6 * vnoise(x / 50.0, y / 50.0, 6000) + 3 * vnoise(x / 15.0, y / 15.0, 6001) \
        + vnoise(x / 5.0, y / 5.0, 6002)
    gx, gy = x // 48, y // 48
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            c = _crater(gx + dx, gy + dy)
            if c:
                dd = math.hypot(x - c[0], y - c[1])
                if dd < c[2]:
                    t = dd / c[2]
                    h -= (1 - t * t) * c[2] * 0.35
                elif dd < c[2] + 3:
                    h += (1 - (dd - c[2]) / 3.0) * 2.5
    return max(5, int(h))

def gen_moon(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    MR = bytes([MOONROCK]); HR = bytes([HARDROCK]); MD = bytes([MOONDUST])
    for lx in range(16):
        for ly in range(16):
            wx = bx + lx; wy = by + ly
            h = moon_height(wx, wy)
            ci = lx * 16 + ly; col = ci * H
            d[col:col + h + 1] = MR * (h + 1)
            d[col + h - 1:col + h + 1] = MD * 2
            hard = min(h - 2, 5 + int(_rn(wx // 4, wy // 4, SEED + 6020) * 4))
            if hard > 1:
                d[col + 1:col + 1 + hard] = HR * hard
            d[col] = BEDROCK
            m = (1 << (h + 1)) - 1
            r0 = _rn(wx, wy, SEED + 6030)
            if r0 > 0.992:                           # sert kaya kayaliklari
                hh = 2 + int((r0 - 0.992) * 400) % 3
                for z in range(h + 1, min(h + 1 + hh, H - 2)):
                    d[col + z] = HARDROCK; m |= 1 << z
            elif r0 > 0.975:                         # yerlere serpilmis tas
                d[col + h + 1] = MOONROCK; m |= 1 << (h + 1)
            occ[ci] = m
    _carve(d, occ, cx, cy, 6000)
    r = random.Random((cx * 668265263 ^ cy * 374761393 ^ (SEED + 6077)) & _M)
    _veins(d, r, COAL, 14, 2, 22, 5, (MOONROCK,))
    _veins(d, r, IRON, 12, 2, 22, 4, (MOONROCK,))

def gen_sirius(d, occ, cx, cy):
    bx, by = cx * 16, cy * 16
    SR = bytes([SIRIUS_ROCK])
    for lx in range(16):
        for ly in range(16):
            wx = bx + lx; wy = by + ly
            h = int(14 + 12 * vnoise(wx / 38.0, wy / 38.0, 7000) + 5 * vnoise(wx / 12.0, wy / 12.0, 7001)
                    + 2 * vnoise(wx / 5.0, wy / 5.0, 7002))
            ci = lx * 16 + ly; col = ci * H
            d[col:col + h] = SR * h
            d[col + h] = SIRIUS_CRYS
            d[col] = BEDROCK
            m = (1 << (h + 1)) - 1
            r0 = _rn(wx, wy, SEED + 7010)
            if r0 > 0.985:                           # kristal sivrileri
                L = 3 + int((r0 - 0.985) * 500) % 7
                zt = min(h + L, H - 3)
                for z in range(h + 1, zt + 1):
                    d[col + z] = SIRIUS_CRYS; m |= 1 << z
                if r0 > 0.997:
                    d[col + zt] = SIRIUM
            occ[ci] = m
    _carve(d, occ, cx, cy, 7000)
    r = random.Random((cx * 668265263 ^ cy * 374761393 ^ (SEED + 7077)) & _M)
    _veins(d, r, SIRIUM, 14, 2, 30, 4, (SIRIUS_ROCK,))
    _veins(d, r, DIAMOND, 4, 2, 14, 2, (SIRIUS_ROCK,))
    _veins(d, r, GOLD, 4, 2, 18, 3, (SIRIUS_ROCK,))

def gen(cx, cy):
    d = bytearray(256 * H)
    occ = [0] * 512
    if DIM == 0:
        gen_overworld(d, occ, cx, cy)
        gen_villages(d, occ, cx, cy)
        gen_outposts(d, occ, cx, cy)
    elif DIM == 1: gen_nether(d, occ, cx, cy)
    elif DIM == 2: gen_boliga(d, occ, cx, cy)
    elif DIM == 3: gen_end(d, occ, cx, cy)
    elif DIM == 4:
        gen_endland(d, occ, cx, cy)
        gen_endtowers(d, occ, cx, cy)
    elif DIM == 5: gen_moon(d, occ, cx, cy)
    else: gen_sirius(d, occ, cx, cy)
    mods = MODS.get((cx, cy))
    if mods:
        for (lx, ly, z), b in mods.items():
            _put(d, occ, lx, ly, z, b)
    DATA[(cx, cy)] = d
    OCC[(cx, cy)] = occ
    return d

def get_data(cx, cy):
    d = DATA.get((cx, cy))
    if d is None:
        d = gen(cx, cy)
    return d

def get_block(x, y, z):
    if z < 0: return BEDROCK
    if z >= H: return 0
    return get_data(x >> 4, y >> 4)[(((x & 15) << 4) | (y & 15)) * H + z]

def surface_z(x, y):
    key = (x >> 4, y >> 4)
    get_data(*key)
    return OCC[key][((x & 15) << 4) | (y & 15)].bit_length() - 1

def find_spawn():
    """Karada (cimen, sudan uzak) bir baslangic noktasi bulur; denizde dogmaz."""
    cand = sorted(((dx * dx + dy * dy, dx, dy) for dx in range(-96, 97, 3) for dy in range(-96, 97, 3)))
    for _, dx, dy in cand:
        x, y = 8 + dx, 8 + dy
        if not (SEA + 3 <= height(x, y) <= 26):
            continue
        if min(height(x + 4, y), height(x - 4, y), height(x, y + 4), height(x, y - 4)) < SEA + 2:
            continue
        z = surface_z(x, y)
        if get_block(x, y, z) == GRASS and not get_block(x, y, z + 1) and not get_block(x, y, z + 2) \
                and not get_block(x, y, z + 3):
            return x + 0.5, y + 0.5, z + 1.0
    return 8.5, 8.5, surface_z(8, 8) + 2.0

def land_near(x, y):
    """(x, y) civarinda deniz olmayan en yakin kara sutunu."""
    for r in range(0, 140, 4):
        for dx in range(-r, r + 1, 4):
            for dy in range(-r, r + 1, 4):
                if max(abs(dx), abs(dy)) != r:
                    continue
                if SEA + 2 <= height(x + dx, y + dy) <= 26:
                    return x + dx, y + dy
    return x, y

def find_floor(x, y, zlo=2):
    """Uzerinde 3 blok bosluk olan, lav olmayan en alt zemini bulur (yoksa None)."""
    for z in range(zlo, H - 5):
        if not get_block(x, y, z) and not get_block(x, y, z + 1) and not get_block(x, y, z + 2):
            below = get_block(x, y, z - 1)
            if below and below not in FLUIDS:
                return z
    return None

def solid_box(px, py, pz, hw=HW, ph=PH):
    fl = math.floor
    for x in range(fl(px - hw), fl(px + hw) + 1):
        for y in range(fl(py - hw), fl(py + hw) + 1):
            for z in range(fl(pz), fl(pz + ph) + 1):
                b = get_block(x, y, z)
                if b and b not in FLUIDS:
                    return True
    return False

# ===================================================================== MESH
_arr = GeomVertexArrayFormat()
_arr.add_column(InternalName.get_vertex(), 3, Geom.NT_float32, Geom.C_point)
_arr.add_column(InternalName.get_texcoord(), 2, Geom.NT_float32, Geom.C_texcoord)
_arr.add_column(InternalName.get_color(), 4, Geom.NT_float32, Geom.C_color)
_fmt = GeomVertexFormat()
_fmt.add_array(_arr)
FMT = GeomVertexFormat.register_format(_fmt)

def _occ(cx, cy):
    get_data(cx, cy)
    return OCC[(cx, cy)]

def _mk_geom(verts, inds, n, name):
    vd = GeomVertexData(name, FMT, Geom.UH_static)
    vd.unclean_set_num_rows(n)
    vd.modify_array(0).modify_handle().copy_data_from(verts.tobytes())
    prim = GeomTriangles(Geom.UH_static)
    prim.set_index_type(Geom.NT_uint32)
    prim.modify_vertices().modify_handle().copy_data_from(inds.tobytes())
    geom = Geom(vd)
    geom.add_primitive(prim)
    node = GeomNode(name)
    node.add_geom(geom)
    return node

def build_mesh(cx, cy):
    data = get_data(cx, cy)
    occ = OCC[(cx, cy)]
    oxp = _occ(cx + 1, cy); oxm = _occ(cx - 1, cy)
    oyp = _occ(cx, cy + 1); oym = _occ(cx, cy - 1)
    verts = array('f'); inds = array('I')
    vext = verts.extend; iext = inds.extend
    wv = array('f'); wi = array('I')
    n = 0
    wn = 0
    dk = DARK

    def face(fv, br, X, Y, Z):
        nonlocal n
        for ox, oy, oz, u, v in fv:
            vext((X + ox, Y + oy, Z + oz, u, v, br, br, br, 1.0))
        iext((n, n + 1, n + 2, n, n + 2, n + 3))
        n += 4

    def wface(fv, br, X, Y, Z, sc):
        nonlocal wn
        for ox, oy, oz, u, v in fv:
            wv.extend((X + ox, Y + oy, Z + oz * sc, u, v, br, br, br, 0.62))
        wi.extend((wn, wn + 1, wn + 2, wn, wn + 2, wn + 3))
        wn += 4

    wfv = FACEV[WATER]
    bx, by = cx * 16, cy * 16
    for lx in range(16):
        for ly in range(16):
            ci = lx * 16 + ly
            s = occ[ci]
            w = occ[256 + ci]
            if not s and not w:
                continue
            A = occ[ci + 16] if lx < 15 else oxp[ly]
            B = occ[ci - 16] if lx > 0 else oxm[240 + ly]
            C = occ[ci + 1] if ly < 15 else oyp[lx * 16]
            D = occ[ci - 1] if ly > 0 else oym[lx * 16 + 15]
            wx = bx + lx; wy = by + ly
            col = ci * H
            if s:
                mt = s & ~(s >> 1)
                mb = s & ~(s << 1) & ~1
                ma = s & ~A; mm = s & ~B; mc = s & ~C; md = s & ~D
                vis = mt | mb | ma | mm | mc | md
                while vis:
                    low = vis & -vis
                    z = low.bit_length() - 1
                    vis ^= low
                    b = data[col + z]
                    fv = FACEV[b]
                    z1 = z + 1
                    if b == LAVA or b == GLOW:        # isik yayan bloklar: sabit parlak
                        if mt & low: face(fv[0], 1.0, wx, wy, z)
                        if mb & low: face(fv[1], 0.9, wx, wy, z)
                        if ma & low: face(fv[2], 1.0, wx, wy, z)
                        if mm & low: face(fv[3], 0.95, wx, wy, z)
                        if mc & low: face(fv[4], 1.0, wx, wy, z)
                        if md & low: face(fv[5], 0.95, wx, wy, z)
                        continue
                    if mt & low: face(fv[0], 1.0 if not (s >> z1) else dk, wx, wy, z)
                    if mb & low: face(fv[1], 0.4 * (dk + 0.5), wx, wy, z)
                    if ma & low: face(fv[2], 0.86 if not (A >> z1) else 0.86 * dk, wx, wy, z)
                    if mm & low: face(fv[3], 0.70 if not (B >> z1) else 0.70 * dk, wx, wy, z)
                    if mc & low: face(fv[4], 0.80 if not (C >> z1) else 0.80 * dk, wx, wy, z)
                    if md & low: face(fv[5], 0.62 if not (D >> z1) else 0.62 * dk, wx, wy, z)
            if w:                                     # su: sadece havaya acik yuzler
                wA = occ[256 + ci + 16] if lx < 15 else oxp[256 + ly]
                wB = occ[256 + ci - 16] if lx > 0 else oxm[256 + 240 + ly]
                wC = occ[256 + ci + 1] if ly < 15 else oyp[256 + lx * 16]
                wD = occ[256 + ci - 1] if ly > 0 else oym[256 + lx * 16 + 15]
                wt = w & ~(w >> 1) & ~(s >> 1)
                wa = w & ~wA & ~A; wm = w & ~wB & ~B; wc = w & ~wC & ~C; wd = w & ~wD & ~D
                wvis = wt | wa | wm | wc | wd
                while wvis:
                    low = wvis & -wvis
                    z = low.bit_length() - 1
                    wvis ^= low
                    sc = 0.88 if not ((w >> (z + 1)) & 1) else 1.0
                    if wt & low: wface(wfv[0], 0.95, wx, wy, z, sc)
                    if wa & low: wface(wfv[2], 0.85, wx, wy, z, sc)
                    if wm & low: wface(wfv[3], 0.75, wx, wy, z, sc)
                    if wc & low: wface(wfv[4], 0.80, wx, wy, z, sc)
                    if wd & low: wface(wfv[5], 0.70, wx, wy, z, sc)
    if n == 0 and wn == 0:
        return None
    par = ROOT.attach_new_node("chunk")
    if n:
        par.attach_new_node(_mk_geom(verts, inds, n, "solid"))
    if wn:
        wnp = par.attach_new_node(_mk_geom(wv, wi, wn, "water"))
        wnp.set_transparency(True)
        wnp.set_depth_write(False)
        if WATER_SHADER is not None:
            wnp.set_shader(WATER_SHADER)
    return par

def rebuild(key):
    if key in NODES:
        old = NODES[key]
        if old is not None:
            old.remove_node()
        NODES[key] = build_mesh(*key)

def set_block(x, y, z, b, rec=True, dirty=None):
    cx, cy = x >> 4, y >> 4
    lx, ly = x & 15, y & 15
    d = get_data(cx, cy)
    _put(d, OCC[(cx, cy)], lx, ly, z, b)
    if rec:
        MODS.setdefault((cx, cy), {})[(lx, ly, z)] = b
    keys = [(cx, cy)]
    if lx == 0: keys.append((cx - 1, cy))
    if lx == 15: keys.append((cx + 1, cy))
    if ly == 0: keys.append((cx, cy - 1))
    if ly == 15: keys.append((cx, cy + 1))
    for k in keys:
        if dirty is not None:
            dirty.add(k)
        else:
            rebuild(k)

# ===================================================================== PORTALLAR (MC bicimi)
WOOD = (LOG, PLANKS)
STONEF = (STONE, COBBLE)

def _flood_portal(sx, sy, sz, axis, mats):
    """Bos hucre sahasini doldurur; kapali dikdortgen cerceve mi bakar.
    axis 0/1: dikey portal (XZ / YZ), axis 2: yatay End portali (3x3)."""
    if axis == 0: fixed = sy; start = (sx, sz)
    elif axis == 1: fixed = sx; start = (sy, sz)
    else: fixed = sz; start = (sx, sy)

    def blk(u, v):
        if axis == 0: return get_block(u, fixed, v)
        if axis == 1: return get_block(fixed, u, v)
        return get_block(u, v, fixed)

    cells = set()
    stack = [start]
    while stack:
        u, v = stack.pop()
        if (u, v) in cells:
            continue
        cells.add((u, v))
        if len(cells) > 64:
            return None
        for du, dv in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nu, nv = u + du, v + dv
            if (nu, nv) in cells:
                continue
            b = blk(nu, nv)
            if b == 0:
                stack.append((nu, nv))
            elif b not in mats:
                return None
    us = [c[0] for c in cells]; vs = [c[1] for c in cells]
    w = max(us) - min(us) + 1; h = max(vs) - min(vs) + 1
    if w * h != len(cells):
        return None
    if axis == 2:
        if w != 3 or h != 3:
            return None
    elif not (2 <= w <= 8) or not (3 <= h <= 8):
        return None
    return dict(axis=axis, fixed=fixed, u0=min(us), z0=min(vs), w=w, h=h)

PMATS = {"nether": WOOD, "boliga": STONEF, "return": (COAL_B,), "end": (IRON,), "endexit": (BEDROCK,), "endout": (NETHERRACK,)}

def detect_portal(x, y, z):
    """Konulan blok cevresinde gecerli bir portal cercevesi tamamlandi mi?
    odun = nether, tas = boliga, komur blogu = eve donus, demir blogu (yatay 5x5 halka) = end."""
    b0 = get_block(x, y, z)
    if b0 in WOOD: kind, axes = "nether", (0, 1)
    elif b0 in STONEF: kind, axes = "boliga", (0, 1)
    elif b0 == COAL_B: kind, axes = "return", (0, 1)
    elif b0 == IRON: kind, axes = "end", (2,)
    elif b0 == NETHERRACK: kind, axes = "endout", (0, 1)
    else: return None
    mats = PMATS[kind]
    for axis in axes:
        for da, db in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if axis == 0: sx, sy, sz = x + da, y, z + db
            elif axis == 1: sx, sy, sz = x, y + da, z + db
            else: sx, sy, sz = x + da, y + db, z
            if get_block(sx, sy, sz) != 0:
                continue
            rect = _flood_portal(sx, sy, sz, axis, mats)
            if rect:
                return kind, rect
    return None

def make_portal_info(kind, axis, fixed, u0, z0, w, h):
    def wc(u, v):
        if axis == 0: return (u, fixed, v)
        if axis == 1: return (fixed, u, v)
        return (u, v, fixed)
    cells = set(); wcells = set()
    for u in range(u0, u0 + w):
        for v in range(z0, z0 + h):
            cells.add((u, v))
            wcells.add(wc(u, v))
    frame = set()
    for (u, v) in cells:
        for du, dv in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nb = (u + du, v + dv)
            if nb not in cells:
                frame.add(wc(nb[0], nb[1]))
    return dict(kind=kind, axis=axis, fixed=fixed, u0=u0, z0=z0, w=w, h=h,
                wcells=wcells, frame=frame, node=None)

def portal_valid(p):
    mats = PMATS[p["kind"]]
    for c in p["frame"]:
        if get_block(*c) not in mats:
            return False
    for c in p["wcells"]:
        if get_block(*c) != 0:
            return False
    return True

def portal_center(p):
    if p["axis"] == 0:
        return p["u0"] + p["w"] / 2.0, p["fixed"] + 0.5, float(p["z0"])
    if p["axis"] == 1:
        return p["fixed"] + 0.5, p["u0"] + p["w"] / 2.0, float(p["z0"])
    return p["u0"] + p["w"] / 2.0, p["z0"] + p["h"] / 2.0, float(p["fixed"])

def build_portal_at(kind, x, y, z):
    """(x..x+1, y, z..z+2) icini bos birakan 4x5 portal cercevesi + zemin kurar."""
    mat = PLANKS if kind == "nether" else STONE
    plat = NETHERRACK if DIM == 1 else COBBLE
    z = max(3, min(z, H - 9))
    dirty = set()
    for xx in range(x - 2, x + 4):
        for yy in range(y - 1, y + 2):
            for zz in range(z, z + 5):
                b = get_block(xx, yy, zz)
                if b and b != BEDROCK:
                    set_block(xx, yy, zz, 0, True, dirty)
            fb = get_block(xx, yy, z - 1)
            if not fb or fb in FLUIDS:
                set_block(xx, yy, z - 1, plat, True, dirty)
    for xx in range(x - 1, x + 3):
        set_block(xx, y, z - 1, mat, True, dirty)
        set_block(xx, y, z + 3, mat, True, dirty)
    for zz in range(z, z + 3):
        set_block(x - 1, y, zz, mat, True, dirty)
        set_block(x + 2, y, zz, mat, True, dirty)
    for k in dirty:
        rebuild(k)
    return make_portal_info(kind, 0, y, x, z, 2, 3)

# ===================================================================== KUTU MODELLER (mob / vucut / el)
def make_box(sx, sy, sz, zlo, col, name="box"):
    vd = GeomVertexData(name, GeomVertexFormat.get_v3c4(), Geom.UH_static)
    vd.set_num_rows(24)
    vw = GeomVertexWriter(vd, "vertex"); cw = GeomVertexWriter(vd, "color")
    prim = GeomTriangles(Geom.UH_static)
    x0, x1 = -sx / 2.0, sx / 2.0
    y0, y1 = -sy / 2.0, sy / 2.0
    z0, z1 = zlo, zlo + sz
    for f in range(6):
        sh = SH[f]
        for ox, oy, oz in QUADS[f]:
            vw.add_data3(x1 if ox else x0, y1 if oy else y0, z1 if oz else z0)
            cw.add_data4(min(1.0, col[0] * sh), min(1.0, col[1] * sh), min(1.0, col[2] * sh), 1.0)
        k = f * 4
        prim.add_vertices(k, k + 1, k + 2)
        prim.add_vertices(k, k + 2, k + 3)
    geom = Geom(vd)
    geom.add_primitive(prim)
    gn = GeomNode(name)
    gn.add_geom(geom)
    return NodePath(gn)

def make_block_cube(b, size):
    vd = GeomVertexData("cube", GeomVertexFormat.get_v3c4t2(), Geom.UH_static)
    vd.set_num_rows(24)
    vw = GeomVertexWriter(vd, "vertex"); cw = GeomVertexWriter(vd, "color")
    tw = GeomVertexWriter(vd, "texcoord")
    prim = GeomTriangles(Geom.UH_static)
    for f in range(6):
        sh = SH[f]
        for ox, oy, oz, u, v in FACEV[b][f]:
            vw.add_data3((ox - 0.5) * size, (oy - 0.5) * size, (oz - 0.5) * size)
            cw.add_data4(sh, sh, sh, 1.0)
            tw.add_data2(u, v)
        k = f * 4
        prim.add_vertices(k, k + 1, k + 2)
        prim.add_vertices(k, k + 2, k + 3)
    geom = Geom(vd)
    geom.add_primitive(prim)
    gn = GeomNode("cube")
    gn.add_geom(geom)
    np_ = NodePath(gn)
    np_.set_texture(ATLAS)
    return np_

def _attach(parent, box, x=0.0, y=0.0, z=0.0):
    box.reparent_to(parent)
    box.set_pos(x, y, z)
    return box

def make_humanoid(skin, shirt, pants, hair=None, eye=(0.05, 0.05, 0.08), snout=None):
    root = NodePath("hum")
    torso = root.attach_new_node("torso")
    _attach(torso, make_box(0.5, 0.25, 0.7, 0.0, shirt), 0, 0, 0.7)
    head = root.attach_new_node("head")
    head.set_pos(0, 0, 1.4)
    _attach(head, make_box(0.42, 0.42, 0.42, 0.0, skin))
    if hair:
        _attach(head, make_box(0.44, 0.44, 0.12, 0.32, hair))
    if snout:
        _attach(head, make_box(0.2, 0.12, 0.14, 0.0, snout), 0, 0.26, 0.10)
    for ex in (-0.1, 0.1):
        _attach(head, make_box(0.08, 0.02, 0.06, 0.0, eye), ex, 0.22, 0.24)
    parts = {"head": head, "torso": torso}
    for name, px in (("armL", -0.36), ("armR", 0.36)):
        p = root.attach_new_node(name)
        p.set_pos(px, 0, 1.4)
        _attach(p, make_box(0.2, 0.25, 0.5, -0.5, shirt))
        _attach(p, make_box(0.2, 0.25, 0.2, -0.7, skin))
        parts[name] = p
    for name, px in (("legL", -0.125), ("legR", 0.125)):
        p = root.attach_new_node(name)
        p.set_pos(px, 0, 0.7)
        _attach(p, make_box(0.24, 0.25, 0.7, -0.7, pants))
        parts[name] = p
    return root, parts

ANIMALS = {
    "pig":   dict(body=(0.95, 0.70, 0.70), head=(0.95, 0.72, 0.72), nose=(0.85, 0.55, 0.55),
                  legc=(0.88, 0.62, 0.62), size=(0.5, 0.9, 0.45), leg=0.3, hp=6, speed=1.2, hw=0.35, ph=0.8),
    "sheep": dict(body=(0.93, 0.93, 0.90), head=(0.30, 0.27, 0.25), nose=(0.25, 0.22, 0.2),
                  legc=(0.30, 0.27, 0.25), size=(0.55, 0.95, 0.5), leg=0.35, hp=6, speed=1.1, hw=0.38, ph=0.95),
    "cow":   dict(body=(0.30, 0.20, 0.13), head=(0.36, 0.25, 0.17), nose=(0.85, 0.75, 0.65),
                  legc=(0.25, 0.17, 0.11), size=(0.6, 1.1, 0.55), leg=0.45, hp=8, speed=1.0, hw=0.4, ph=1.1),
}

# dusmanlar: boyut/hiz/hasar ve (esya, sans) dusurme
HOSTILES = {
    "zombie":   dict(name="Zombi", hp=10, speed=2.3, hw=0.3, ph=1.8, dmg=3, chase=20, scale=1.0,
                     skin=(0.35, 0.60, 0.30), shirt=(0.15, 0.40, 0.50), pants=(0.20, 0.20, 0.50),
                     eye=(0.05, 0.05, 0.08), drop=None),
    "piglin":   dict(name="Piglin", hp=16, speed=2.8, hw=0.3, ph=1.8, dmg=4, chase=22, scale=1.0,
                     skin=(0.88, 0.62, 0.52), shirt=(0.62, 0.40, 0.12), pants=(0.30, 0.20, 0.10),
                     eye=(0.12, 0.05, 0.05), snout=(0.80, 0.50, 0.42), drop=(GOLD_I, 0.6)),
    "guardian": dict(name="Groyum Bekcisi", hp=30, speed=2.1, hw=0.4, ph=2.4, dmg=6, chase=24,
                     scale=1.35, skin=(0.35, 0.12, 0.45), shirt=(0.58, 0.22, 0.50),
                     pants=(0.20, 0.08, 0.30), eye=(1.0, 0.55, 0.1), drop=(GROYUM_I, 0.4)),
}

def make_quadruped(sp):
    sx, sy, sz = sp["size"]; leg = sp["leg"]
    root = NodePath("quad")
    _attach(root, make_box(sx, sy, sz, leg, sp["body"]))
    head = root.attach_new_node("head")
    head.set_pos(0, sy / 2.0, leg + sz * 0.55)
    _attach(head, make_box(0.4, 0.4, 0.38, -0.1, sp["head"]))
    _attach(head, make_box(0.22, 0.1, 0.14, -0.08, sp["nose"]), 0, 0.24, 0)
    for ex in (-0.1, 0.1):
        _attach(head, make_box(0.07, 0.02, 0.06, 0.08, (0.05, 0.05, 0.05)), ex, 0.21, 0)
    parts = {"head": head}
    for name, (kx, ky) in (("fl", (-1, 1)), ("fr", (1, 1)), ("bl", (-1, -1)), ("br", (1, -1))):
        p = root.attach_new_node(name)
        p.set_pos(kx * sx * 0.3, ky * sy * 0.36, leg)
        _attach(p, make_box(0.17, 0.17, leg, -leg, sp["legc"]))
        parts[name] = p
    return root, parts

class Mob:
    def __init__(self, g, kind, x, y, z):
        self.g = g; self.kind = kind
        self.x, self.y, self.z = x, y, z
        self.vz = 0.0; self.on_ground = False
        self.heading = random.uniform(0, 360)
        self.phase = random.uniform(0, 6.28)
        self.dir_t = 0.0; self.moving = False
        self.hurt_t = 0.0; self.atk_cd = 0.0; self.kx = self.ky = 0.0
        self.blink_t = random.uniform(3, 6)
        self.provoked = False
        self.fuse = 0.0; self.no_drop = False
        if kind in HOSTILES:
            sp = HOSTILES[kind]
            self.spec = sp; self.hostile = True
            self.hp = sp["hp"]; self.speed = sp["speed"]; self.hw = sp["hw"]; self.ph = sp["ph"]
            if kind == "creeper":
                self.node, self.parts = make_creeper()
            else:
                self.node, self.parts = make_humanoid(sp["skin"], sp["shirt"], sp["pants"], sp.get("hair"),
                                                      sp["eye"], sp.get("snout"))
            self.node.set_scale(sp["scale"])
        elif kind == "villager":
            sp = VILLAGER
            self.spec = sp; self.hostile = False
            self.hp = sp["hp"]; self.speed = sp["speed"]; self.hw = sp["hw"]; self.ph = sp["ph"]
            self.node, self.parts = make_humanoid(sp["skin"], sp["shirt"], sp["pants"], None,
                                                  sp["eye"], sp["snout"])
        else:
            sp = ANIMALS[kind]
            self.spec = sp; self.hostile = False
            self.hp = sp["hp"]; self.speed = sp["speed"]; self.hw = sp["hw"]; self.ph = sp["ph"]
            self.node, self.parts = make_quadruped(sp)
        self.node.reparent_to(g.ents)
        self.node.set_pos(x, y, z)

    def damage(self, amount, kx, ky):
        self.hp -= amount
        self.provoked = True
        self.hurt_t = 0.25
        self.kx, self.ky = kx, ky
        self.node.set_color_scale(1, 0.45, 0.45, 1)

    def update(self, dt):
        g = self.g
        dx = g.px - self.x; dy = g.py - self.y
        dist = math.hypot(dx, dy)
        self.atk_cd -= dt
        ai = self.spec.get("ai", "melee")
        if self.spec.get("blink") and self.provoked and 5 < dist < 20:
            self.blink_t -= dt
            if self.blink_t <= 0:
                self.blink_t = random.uniform(4, 8)
                self._blink()
        active = self.hostile and (self.provoked or not self.spec.get("neutral")) \
            and dist < self.spec["chase"] and abs(g.pz - self.z) < 10
        if active:
            self.heading = math.degrees(math.atan2(-dx, dy))
            if ai == "archer":
                if dist > 9:
                    self.moving = True
                elif dist < 5:
                    self.moving = True
                    self.heading += 180.0
                else:
                    self.moving = False
                if dist < 18 and self.atk_cd <= 0:
                    self.atk_cd = 2.2
                    g.shoot_arrow(self)
            elif ai == "creeper":
                self.moving = dist > 1.6
            else:
                self.moving = dist > 0.8
        else:
            self.dir_t -= dt
            if self.dir_t <= 0:
                self.dir_t = random.uniform(1.5, 4.5)
                self.moving = random.random() < 0.6
                self.heading = random.uniform(0, 360)
        sp = self.speed if self.moving else 0.0
        h = math.radians(self.heading)
        mx = (-math.sin(h) * sp + self.kx) * dt
        my = (math.cos(h) * sp + self.ky) * dt
        k = max(0.0, 1 - 6 * dt)
        self.kx *= k; self.ky *= k
        blocked = False
        if mx:
            if not solid_box(self.x + mx, self.y, self.z, self.hw, self.ph): self.x += mx
            else: blocked = True
        if my:
            if not solid_box(self.x, self.y + my, self.z, self.hw, self.ph): self.y += my
            else: blocked = True
        if blocked and self.on_ground and sp > 0:
            self.vz = 7.0
        self.vz = max(self.vz - 25.0 * dt, -40.0)
        nz = self.z + self.vz * dt
        if solid_box(self.x, self.y, nz, self.hw, self.ph):
            self.on_ground = self.vz < 0
            self.vz = 0.0
        else:
            self.z = nz
            self.on_ground = False
        if ai == "melee" and self.hostile and dist < 1.1 + (self.hw - 0.3) \
                and abs(g.pz - self.z) < 1.6 and self.atk_cd <= 0:
            self.atk_cd = 1.0
            n = max(dist, 0.01)
            g.hurt_player(self.spec["dmg"], dx / n * 6, dy / n * 6, self)
        if ai == "creeper":
            if active and dist < 3.0 and abs(g.pz - self.z) < 2.5:
                self.fuse += dt
            else:
                self.fuse = max(0.0, self.fuse - dt * 2.0)
            if self.fuse > 0:
                f = 1.0 + 0.8 * abs(math.sin(self.fuse * 14.0))
                self.node.set_color_scale(f, f, f, 1)
            elif self.hurt_t <= 0:
                self.node.clear_color_scale()
            if self.fuse >= 1.5:
                self.no_drop = True
                self.hp = 0
                g.explode(self.x, self.y, self.z + 0.8, 3.2)
        # animasyon
        if self.moving:
            self.phase += sp * dt * 5
        swing = math.sin(self.phase) * 35 if self.moving else 0.0
        p = self.parts
        if "legL" in p:
            p["legL"].set_p(swing); p["legR"].set_p(-swing)
            if self.hostile:
                p["armL"].set_p(80 + swing * 0.2); p["armR"].set_p(80 - swing * 0.2)
            else:
                p["armL"].set_p(-swing); p["armR"].set_p(swing)
        else:
            p["fl"].set_p(swing); p["br"].set_p(swing)
            p["fr"].set_p(-swing); p["bl"].set_p(-swing)
        self.node.set_pos(self.x, self.y, self.z)
        self.node.set_h(self.heading)
        if self.hurt_t > 0:
            self.hurt_t -= dt
            if self.hurt_t <= 0 and ai != "creeper":
                self.node.clear_color_scale()

    def _blink(self):
        g = self.g
        for _ in range(4):
            a = random.uniform(0, 6.283)
            tx = int(math.floor(g.px + math.cos(a) * 4)); ty = int(math.floor(g.py + math.sin(a) * 4))
            for zz in range(int(g.pz) + 3, int(g.pz) - 4, -1):
                if not get_block(tx, ty, zz) and not get_block(tx, ty, zz + 1) and not get_block(tx, ty, zz + 2) \
                        and get_block(tx, ty, zz - 1) not in (0, LAVA, WATER):
                    self.x, self.y, self.z = tx + 0.5, ty + 0.5, float(zz)
                    return

    def remove(self):
        self.node.remove_node()


HOSTILES["enderman"] = dict(name="Enderman", hp=24, speed=3.0, hw=0.3, ph=2.6, dmg=4, chase=20,
                            scale=1.45, skin=(0.07, 0.06, 0.09), shirt=(0.07, 0.06, 0.09),
                            pants=(0.07, 0.06, 0.09), eye=(0.85, 0.30, 1.0), drop=(ENDERIUM_I, 0.05),
                            blink=True, neutral=True)

def make_dragon_model():
    root = NodePath("dragon")
    dark = (0.13, 0.11, 0.16); mid = (0.22, 0.17, 0.27); eye = (0.85, 0.30, 1.0)
    _attach(root, make_box(1.8, 4.0, 1.4, -0.7, dark))
    neck = root.attach_new_node("neck")
    neck.set_pos(0, 2.0, 0.2)
    _attach(neck, make_box(0.9, 1.6, 0.8, -0.4, mid), 0, 0.7, 0)
    head = neck.attach_new_node("head")
    head.set_pos(0, 1.6, 0.1)
    _attach(head, make_box(1.2, 1.5, 0.9, -0.45, dark), 0, 0.6, 0)
    for ex in (-0.4, 0.4):
        _attach(head, make_box(0.2, 0.1, 0.15, 0.0, eye), ex, 1.35, 0.15)
    _attach(root, make_box(1.1, 1.8, 0.9, -0.45, mid), 0, -2.6, -0.05)
    _attach(root, make_box(0.7, 1.6, 0.6, -0.3, dark), 0, -4.0, -0.1)
    _attach(root, make_box(0.4, 1.4, 0.4, -0.2, mid), 0, -5.3, -0.15)
    wings = []
    for side in (-1, 1):
        p = root.attach_new_node("wing")
        p.set_pos(side * 0.8, 0.2, 0.5)
        _attach(p, make_box(4.6, 2.6, 0.15, -0.07, mid), side * 2.3, 0, 0)
        _attach(p, make_box(4.6, 0.35, 0.25, -0.12, dark), side * 2.3, 1.1, 0)
        wings.append(p)
    return root, wings

class ItemEnt:
    """Yere atilmis / dusmus esya."""

    def __init__(self, g, item, x, y, z, vx=0.0, vy=0.0, vz=0.0):
        self.g = g; self.item = item
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.age = 0.0
        bid = item[0]
        if bid in BTILES:
            self.node = make_block_cube(bid, 0.28)
            self.spin = True
        else:
            self.node = make_item_sprite(bid)
            self.node.set_scale(0.8)
            self.node.set_billboard_axis()
            self.spin = False
        self.node.reparent_to(g.ents)

    def update(self, dt):
        self.age += dt
        self.vz = max(self.vz - 22.0 * dt, -30.0)
        nx = self.x + self.vx * dt
        if solid_box(nx, self.y, self.z, 0.14, 0.28): self.vx *= -0.3
        else: self.x = nx
        ny = self.y + self.vy * dt
        if solid_box(self.x, ny, self.z, 0.14, 0.28): self.vy *= -0.3
        else: self.y = ny
        nz = self.z + self.vz * dt
        if solid_box(self.x, self.y, nz, 0.14, 0.28):
            if self.vz < 0:
                k = max(0.0, 1 - 8 * dt)
                self.vx *= k; self.vy *= k
            self.vz = 0.0
        else:
            self.z = nz
        self.node.set_pos(self.x, self.y, self.z + 0.25 + 0.06 * math.sin(self.age * 3.0))
        if self.spin:
            self.node.set_h(self.age * 90.0)

    def remove(self):
        self.node.remove_node()

def make_creeper():
    root = NodePath("creeper")
    g1 = (0.28, 0.66, 0.22); g2 = (0.18, 0.50, 0.15); dk = (0.05, 0.10, 0.05)
    _attach(root, make_box(0.5, 0.3, 0.9, 0.4, g1))
    head = root.attach_new_node("head")
    head.set_pos(0, 0, 1.3)
    _attach(head, make_box(0.5, 0.5, 0.5, 0.0, g1))
    for ex in (-0.12, 0.12):
        _attach(head, make_box(0.12, 0.02, 0.12, 0.0, dk), ex, 0.26, 0.28)
    _attach(head, make_box(0.14, 0.02, 0.2, 0.0, dk), 0, 0.26, 0.06)
    parts = {"head": head}
    for name, (kx, ky) in (("fl", (-1, 1)), ("fr", (1, 1)), ("bl", (-1, -1)), ("br", (1, -1))):
        p = root.attach_new_node(name)
        p.set_pos(kx * 0.13, ky * 0.17, 0.4)
        _attach(p, make_box(0.22, 0.22, 0.4, -0.4, g2))
        parts[name] = p
    return root, parts

HOSTILES["zombie"]["drops"] = [(ROTTEN, 0.5, 1, 1)]
HOSTILES["skeleton"] = dict(name="Iskelet", hp=12, speed=2.2, hw=0.3, ph=1.8, dmg=4, chase=24, scale=1.0,
                            skin=(0.86, 0.86, 0.80), shirt=(0.82, 0.82, 0.78), pants=(0.74, 0.74, 0.70),
                            eye=(0.08, 0.08, 0.08), ai="archer", drops=[(BONE, 0.8, 1, 2)])
HOSTILES["creeper"] = dict(name="Creeper", hp=10, speed=2.4, hw=0.3, ph=1.6, dmg=0, chase=18, scale=1.0,
                           ai="creeper", drops=[(GUNPOWDER, 0.9, 1, 2)])
HOSTILES["pillager"] = dict(name="Yagmaci", hp=18, speed=2.2, hw=0.3, ph=1.8, dmg=5, chase=26, scale=1.0,
                            skin=(0.72, 0.62, 0.55), shirt=(0.33, 0.35, 0.38), pants=(0.25, 0.22, 0.20),
                            eye=(0.20, 0.50, 0.20), snout=(0.60, 0.50, 0.44), ai="archer",
                            drops=[(EMERALD, 0.5, 1, 2), (FIREWORK, 0.2, 1, 2)])
VILLAGER = dict(name="Koylu", hp=10, speed=1.0, hw=0.3, ph=1.8, skin=(0.85, 0.66, 0.52),
                shirt=(0.52, 0.36, 0.20), pants=(0.36, 0.26, 0.16), eye=(0.1, 0.35, 0.1),
                snout=(0.80, 0.60, 0.48))

class Arrow:
    """Iskelet / yagmaci oku."""

    def __init__(self, g, x, y, z, vx, vy, vz, dmg=4):
        self.g = g; self.dmg = dmg
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.age = 0.0
        self.node = make_box(0.07, 0.5, 0.07, -0.25, (0.85, 0.80, 0.62))
        self.node.reparent_to(g.ents)

    def update(self, dt):
        g = self.g
        self.age += dt
        self.vz -= 6.0 * dt
        self.x += self.vx * dt; self.y += self.vy * dt; self.z += self.vz * dt
        b = get_block(int(math.floor(self.x)), int(math.floor(self.y)), int(math.floor(self.z)))
        if b and b not in FLUIDS:
            return False
        if (self.x - g.px) ** 2 + (self.y - g.py) ** 2 < 0.5 and g.pz - 0.2 < self.z < g.pz + 1.9:
            g.hurt_player(self.dmg, self.vx * 0.3, self.vy * 0.3, None)
            return False
        hs = math.hypot(self.vx, self.vy)
        self.node.set_pos(self.x, self.y, self.z)
        self.node.set_hpr(math.degrees(math.atan2(-self.vx, self.vy)),
                          math.degrees(math.atan2(self.vz, max(hs, 0.1))), 0)
        return self.age < 6.0

    def remove(self):
        self.node.remove_node()

class Particle:
    """Havai fisek / patlama parcacigi."""

    def __init__(self, g, x, y, z, vx, vy, vz, col, life):
        self.x, self.y, self.z = x, y, z
        self.vx, self.vy, self.vz = vx, vy, vz
        self.age = 0.0; self.life = life
        self.node = make_box(0.14, 0.14, 0.14, -0.07, col)
        self.node.reparent_to(g.ents)
        self.node.set_light_off()

    def update(self, dt):
        self.age += dt
        self.vz -= 8.0 * dt
        self.x += self.vx * dt; self.y += self.vy * dt; self.z += self.vz * dt
        self.node.set_pos(self.x, self.y, self.z)
        self.node.set_scale(max(0.05, 1.0 - self.age / self.life))
        return self.age < self.life

    def remove(self):
        self.node.remove_node()

class Dragon:
    """Ender Ejderi: adada daire cizer, oyuncuya dalar, periyodik olarak yere inip dinlenir."""
    kind = "dragon"
    hostile = True

    def __init__(self, g):
        self.g = g
        self.spec = dict(name="Ender Ejderi", dmg=8, drop=None)
        self.maxhp = 120.0; self.hp = self.maxhp
        self.hw = 3.0; self.ph = 3.0
        self.x, self.y, self.z = 0.0, 26.0, 40.0
        self.state = "circle"; self.st_t = random.uniform(8, 12)
        self.next = "dive"
        self.perched = False; self.pt = 0.0
        self.atk_cd = 0.0; self.hurt_t = 0.0; self.t = 0.0
        self.heading = 0.0; self.pit = 0.0
        self.node, self.wings = make_dragon_model()
        self.node.reparent_to(g.ents)

    def damage(self, amount, kx, ky):
        self.hp -= amount
        self.hurt_t = 0.25
        self.node.set_color_scale(1, 0.45, 0.45, 1)

    def update(self, dt):
        g = self.g
        self.t += dt; self.atk_cd -= dt; self.st_t -= dt
        px, py, pz = g.px, g.py, g.pz + 1.0
        speed = 13.0
        tx = ty = tz = 0.0
        if self.state == "circle":
            a = math.atan2(self.y, self.x) + 0.45
            tx, ty = math.cos(a) * 26.0, math.sin(a) * 26.0
            tz = 38.0 + 5.0 * math.sin(self.t * 0.7)
            if self.st_t <= 0:
                self.state = self.next
                self.next = "perch" if self.next == "dive" else "dive"
                self.st_t = 5.0 if self.state == "dive" else 16.0
                self.perched = False
        elif self.state == "dive":
            tx, ty, tz = px, py, pz
            speed = 17.0
            near = math.hypot(px - self.x, py - self.y) < 2.5 and abs(pz - (self.z + 1.0)) < 3.0
            if self.st_t <= 0 or near:
                self.state = "circle"; self.st_t = random.uniform(8, 12)
        else:                                          # perch: yere in, vurulabilir ol
            gz = surface_z(0, 0) + 1.0
            tx, ty, tz = 0.0, 0.0, gz
            speed = 11.0
            if not self.perched and math.hypot(self.x, self.y) < 1.5 and abs(self.z - gz) < 0.8:
                self.perched = True
                self.pt = 12.0
            if self.perched:
                self.pt -= dt
                if self.pt <= 0 or self.st_t <= 0:
                    self.state = "circle"; self.st_t = random.uniform(8, 12); self.perched = False
            elif self.st_t <= 0:
                self.state = "circle"; self.st_t = random.uniform(8, 12)
        if self.state == "perch" and self.perched:
            self.x += (0.0 - self.x) * min(1.0, 3 * dt); self.y += (0.0 - self.y) * min(1.0, 3 * dt)
            self.z = gz
            self.heading = math.degrees(math.atan2(-(px - self.x), py - self.y))
            self.pit = 0.0
            if self.atk_cd <= 0 and math.hypot(px - self.x, py - self.y) < 6.5 and abs(pz - (self.z + 1.0)) < 4.0:
                self.atk_cd = 1.5
                n = max(0.01, math.hypot(px - self.x, py - self.y))
                g.hurt_player(10, (px - self.x) / n * 9, (py - self.y) / n * 9, self)
            flap = math.sin(self.t * 2.0) * 10.0
        else:
            dx, dy, dz = tx - self.x, ty - self.y, tz - self.z
            dist = max(0.01, math.sqrt(dx * dx + dy * dy + dz * dz))
            step = min(dist, speed * dt)
            vx, vy, vz = dx / dist * speed, dy / dist * speed, dz / dist * speed
            self.x += dx / dist * step; self.y += dy / dist * step; self.z += dz / dist * step
            hs = math.hypot(vx, vy)
            if hs > 0.5:
                self.heading = math.degrees(math.atan2(-vx, vy))
            self.pit = math.degrees(math.atan2(vz, max(hs, 0.1)))
            if self.atk_cd <= 0 and abs(px - self.x) < 3.2 and abs(py - self.y) < 3.2 \
                    and abs(pz - (self.z + 1.5)) < 3.2:
                self.atk_cd = 1.5
                n = max(0.01, math.hypot(px - self.x, py - self.y))
                g.hurt_player(self.spec["dmg"], (px - self.x) / n * 8, (py - self.y) / n * 8, self)
            flap = math.sin(self.t * 5.0) * 25.0
        self.wings[0].set_r(flap); self.wings[1].set_r(-flap)
        self.node.set_pos(self.x, self.y, self.z + 1.5)
        self.node.set_hpr(self.heading, self.pit, 0)
        if self.hurt_t > 0:
            self.hurt_t -= dt
            if self.hurt_t <= 0:
                self.node.clear_color_scale()

    def remove(self):
        self.node.remove_node()
FISH_COLS = ((0.95, 0.55, 0.15), (0.55, 0.66, 0.78), (0.90, 0.90, 0.95), (0.25, 0.72, 0.55))

class Fish:
    """Sudaki balik: sadece su hucrelerinde yuzer, oyuncudan kacar."""
    kind = "fish"
    hostile = False

    def __init__(self, g, x, y, z):
        self.g = g
        self.x, self.y, self.z = x, y, z
        self.spec = dict(name="Balik", drop=None)
        self.hw = 0.3; self.ph = 0.4
        self.hp = 3.0
        self.heading = random.uniform(0, 360); self.vzt = 0.0
        self.t = random.uniform(0, 6); self.turn_t = 0.0; self.hurt_t = 0.0; self.flee = 0.0
        col = random.choice(FISH_COLS)
        dk = tuple(c * 0.8 for c in col)
        root = NodePath("fish")
        _attach(root, make_box(0.22, 0.5, 0.26, -0.13, col))
        for ex in (-0.12, 0.12):
            _attach(root, make_box(0.03, 0.06, 0.06, 0.0, (0.05, 0.05, 0.08)), ex, 0.18, 0.04)
        self.tail = root.attach_new_node("tail")
        self.tail.set_pos(0, -0.25, 0)
        _attach(self.tail, make_box(0.04, 0.26, 0.32, -0.16, dk), 0, -0.13, 0)
        _attach(root, make_box(0.04, 0.3, 0.16, 0.0, dk), 0, 0.0, 0.18)
        self.node = root
        root.reparent_to(g.ents)
        root.set_pos(x, y, z)

    def damage(self, amount, kx, ky):
        self.hp -= amount
        self.hurt_t = 0.25
        self.flee = 1.5
        self.node.set_color_scale(1, 0.45, 0.45, 1)

    def update(self, dt):
        g = self.g
        self.t += dt
        self.turn_t -= dt
        dx = self.x - g.px; dy = self.y - g.py
        if self.turn_t <= 0:
            self.heading += random.uniform(-80, 80)
            self.vzt = random.uniform(-0.35, 0.35)
            self.turn_t = random.uniform(1.5, 4.0)
        if math.hypot(dx, dy) < 4.0 and abs(self.z - g.pz) < 4.0:
            self.heading = math.degrees(math.atan2(-dx, dy))
            self.flee = 1.0
        sp = 2.8 if self.flee > 0 else 1.2
        self.flee -= dt
        h = math.radians(self.heading)
        nx = self.x - math.sin(h) * sp * dt
        ny = self.y + math.cos(h) * sp * dt
        nz = self.z + self.vzt * dt
        fl = math.floor
        if get_block(fl(nx), fl(ny), fl(nz)) == WATER and get_block(fl(nx), fl(ny), fl(nz + 0.35)) == WATER:
            self.x, self.y, self.z = nx, ny, nz
        else:
            self.heading += random.uniform(120, 240)
            self.vzt = -self.vzt
            self.turn_t = 0.6
        if get_block(fl(self.x), fl(self.y), fl(self.z)) != WATER:
            self.hp -= dt                      # sudan cikmis: yavasca olur
        self.node.set_pos(self.x, self.y, self.z)
        self.node.set_hpr(self.heading, 0, math.sin(self.t * 6.0) * 6.0)
        self.tail.set_h(math.sin(self.t * 9.0) * 28.0)
        if self.hurt_t > 0:
            self.hurt_t -= dt
            if self.hurt_t <= 0:
                self.node.clear_color_scale()

    def remove(self):
        self.node.remove_node()

# ===================================================================== ARACLAR (araba, ucak, uzay mekigi)
def make_car_model():
    root = NodePath("car")
    body = (0.85, 0.12, 0.12); glass = (0.55, 0.75, 0.92); dark = (0.08, 0.08, 0.10)
    _attach(root, make_box(1.7, 3.4, 0.6, 0.4, body))
    _attach(root, make_box(1.5, 1.7, 0.55, 1.0, glass), 0, -0.2, 0)
    _attach(root, make_box(1.72, 0.7, 0.2, 0.55, body), 0, 1.0, 0)
    for sx in (-0.95, 0.95):
        for sy in (-1.1, 1.1):
            _attach(root, make_box(0.3, 0.7, 0.7, 0.0, dark), sx, sy, 0.0)
    for sx in (-0.6, 0.6):
        _attach(root, make_box(0.3, 0.06, 0.2, 0.6, (1.0, 0.95, 0.5)), sx, 1.72, 0.0)
        _attach(root, make_box(0.3, 0.06, 0.2, 0.6, (0.9, 0.1, 0.1)), sx, -1.72, 0.0)
    return root

def make_plane_model():
    root = NodePath("plane")
    white = (0.95, 0.95, 0.97); blue = (0.25, 0.45, 0.85); dark = (0.10, 0.10, 0.12)
    glass = (0.40, 0.60, 0.80); red = (0.85, 0.15, 0.15)
    _attach(root, make_box(0.9, 5.0, 0.9, 0.0, white), 0, 0, 0.3)
    _attach(root, make_box(0.7, 0.7, 0.7, 0.0, red), 0, 2.8, 0.35)
    _attach(root, make_box(0.8, 1.3, 0.5, 0.0, glass), 0, 0.6, 1.1)
    _attach(root, make_box(7.0, 1.3, 0.15, 0.0, blue), 0, 0.3, 0.7)
    _attach(root, make_box(2.8, 0.8, 0.12, 0.0, blue), 0, -2.4, 0.9)
    _attach(root, make_box(0.12, 0.9, 1.1, 0.0, red), 0, -2.3, 1.0)
    for sx in (-0.5, 0.5):
        _attach(root, make_box(0.2, 0.2, 0.4, 0.0, dark), sx, 0.8, 0.0)
    _attach(root, make_box(0.2, 0.2, 0.3, 0.0, dark), 0, -2.2, 0.15)
    prop = root.attach_new_node("prop")
    prop.set_pos(0, 3.2, 0.75)
    _attach(prop, make_box(2.0, 0.06, 0.22, -0.11, dark))
    _attach(prop, make_box(0.22, 0.06, 2.0, -1.0, dark))
    return root, prop

def make_shuttle_model():
    root = NodePath("shuttle")
    white = (0.95, 0.95, 0.98); black = (0.10, 0.10, 0.13); orange = (0.95, 0.50, 0.10)
    red = (0.85, 0.15, 0.15); glass = (0.40, 0.60, 0.85)
    _attach(root, make_box(2.2, 2.2, 6.0, 0.0, white), 0, 0, 0.6)
    _attach(root, make_box(1.8, 1.8, 1.0, 0.0, white), 0, 0, 6.6)
    _attach(root, make_box(1.2, 1.2, 1.0, 0.0, black), 0, 0, 7.6)
    _attach(root, make_box(0.6, 0.6, 0.8, 0.0, red), 0, 0, 8.6)
    for sx in (-1.6, 1.6):
        _attach(root, make_box(0.9, 0.9, 5.0, 0.0, orange), sx, 0, 0.5)
        _attach(root, make_box(0.6, 0.6, 0.8, 0.0, white), sx, 0, 5.5)
    _attach(root, make_box(6.2, 1.6, 0.2, 0.0, black), 0, -0.3, 1.3)
    _attach(root, make_box(0.2, 1.8, 2.2, 0.0, black), 0, -1.2, 1.6)
    for sx in (-0.4, 0.4):
        _attach(root, make_box(0.5, 0.05, 0.5, 0.0, glass), sx, 1.12, 5.0)
    _attach(root, make_box(1.3, 1.3, 0.6, 0.0, black), 0, 0, 0.0)
    return root

class Vehicle:
    """Araba / ucak / uzay mekigi."""

    def __init__(self, g, kind, x, y, z, h=0.0, dim=None):
        self.g = g; self.kind = kind
        self.x, self.y, self.z = x, y, z
        self.h = h; self.pitch = 0.0
        self.speed = 0.0; self.vz = 0.0; self.thr = 0.0; self.prop = None
        if kind == "car":
            self.hw, self.ph = 1.1, 1.5
            self.node = make_car_model()
        elif kind == "plane":
            self.hw, self.ph = 1.2, 1.6
            self.node, self.prop = make_plane_model()
        else:
            self.hw, self.ph = 1.4, 9.0
            self.node = make_shuttle_model()
        self.node.reparent_to(g.vnodes[DIM if dim is None else dim])
        self.sync()

    def sync(self):
        self.node.set_pos(self.x, self.y, self.z)
        self.node.set_hpr(self.h, self.pitch if self.kind == "plane" else 0.0, 0)

    def remove(self):
        self.node.remove_node()

# ===================================================================== OYUN
WHITE = (1, 1, 1, 1)
SLOT_COL = ((0.25, 0.25, 0.28, 1), (0.5, 0.5, 0.2, 1), (0.35, 0.35, 0.4, 1), (0.1, 0.1, 0.1, 1))
SLOT_SEL = ((0.85, 0.75, 0.2, 1), (0.5, 0.5, 0.2, 1), (0.9, 0.8, 0.3, 1), (0.1, 0.1, 0.1, 1))
TABCOL = ((0.20, 0.26, 0.38, 1), (0.35, 0.45, 0.65, 1), (0.30, 0.40, 0.58, 1), (0.1, 0.1, 0.1, 1))
ARM_LABEL = ("Kask", "Gogus", "Pant", "Bot")
TAB_NAMES_C = ("Bloklar", "Esyalar", "Aletler", "Zirh", "Gelistir")
TAB_NAMES_S = ("Temel", "Aletler", "Zirh", "Ocak", "Gelistir")

def _akey(ch):
    try:
        return KeyboardButton.ascii_key(ch)
    except TypeError:
        return KeyboardButton.ascii_key(ch.encode())

class Soroma(ShowBase):
    def __init__(self):
        super().__init__()
        global ATLAS
        self.backdrop = False; self.bd = None
        self.shader_ok = False; self.shader_t = 0.0; self.fm = None; self.post_quad = None
        self.fog_col = (0.5, 0.8, 0.9); self.fog_a = 50.0; self.fog_b = 100.0
        self.disableMouse()
        self.clock = ClockObject.get_global_clock()
        ATLAS = make_atlas()
        ICONS.update(make_icons())
        HEARTS.update(make_hearts())
        FOODTEX.update(make_food())
        _pe = make_portal_tex("end")
        _pr = make_portal_tex("return")
        self.port_tex = {"nether": make_portal_tex("nether"), "boliga": make_portal_tex("boliga"),
                         "end": _pe, "endexit": _pe, "return": _pr, "endout": _pr}
        self.ts = TextureStage.get_default()
        for d in DIMS:
            d.root = self.render.attach_new_node("world%d" % d.idx)
            d.root.set_texture(ATLAS)
        set_dim(0)
        self.ents = self.render.attach_new_node("ents")
        self.vnodes = [self.ents.attach_new_node("veh%d" % i) for i in range(len(DIMS))]
        self.fog = Fog("fog")
        self.render.set_fog(self.fog)
        self.apply_settings()
        DGG.setDefaultClickSound(None)
        DGG.setDefaultRolloverSound(None)

        # oyun durumu
        self.state = "menu"; self.prev = "menu"; self.active = False
        self.mode = "creative"
        self.px = self.py = 8.5; self.pz = 40.0
        self.vz = 0.0; self.on_ground = False; self.fall_top = 0.0
        self.pkx = self.pky = 0.0
        self.heading = 0.0; self.pitch = 0.0; self.skip = 3
        self.hp = 20; self.regen_t = 0.0; self.flash = 0.0; self.lava_t = 0.0
        self.flying = False; self.tp = False
        self.sel = 0; self.inv = [None] * 40; self.held_slot = None; self.tab = 0
        self.mobs = []; self.pc = None; self.queue = []
        self.spawn_t = 0.0; self.brk = None; self.brk_p = 0.0
        self.atk_cd = 0.0; self.place_cd = 0.0; self.swing = 0.0
        self.walk_phase = 0.0; self.held_id = -1; self.hud_dirty = True
        self.msg_t = 0.0; self.near = {}; self.cur_entries = []
        self.portal_t = 0.0; self.portal_lock = False; self.pv_t = 1.0
        self.armor_sig = None; self.armor_nodes = []
        self.items = []; self.tod = 0.15; self.last_n = -1.0
        self.perks = dict(thorns=0, luck=0, regen=0, lava=False, speed=0.0, nofall=False)
        self.dragon_done = False; self.home = (8.5, 8.5, 30.0)
        self.food = 20.0; self.food_i = 20; self.air = 10.0; self.gliding = False; self.glide_v = 0.0
        self.space_prev = False; self.projs = []; self.fx = []; self.eat_cd = 0.0
        self.starve_t = 4.0; self.drown_t = 1.0; self.under = False
        self.vehicle = None; self.launch = None; self.shuttle_ref = None; self.cam_dist = 4.0

        self.keys = {c: _akey(c) for c in "wasdef"}
        self.build_models()
        self.build_hud()
        self.build_menus()
        self.build_inventory_ui()
        self.build_trade_ui()
        self.build_skin_ui()
        self.build_shuttle_ui()

        self.accept("escape", self.on_escape)
        self.accept("e", self.on_e)
        self.accept("r", self.on_r)
        self.accept("f5", self.on_f5)
        self.accept("f", self.on_f)
        self.accept("x", self.on_x)
        self.accept("f7", self.cycle_shader)
        self.accept("q", self.on_q)
        self.accept("shift-q", self.on_q)
        for i in range(9):
            self.accept(str(i + 1), self.select, [i])
        self.accept("wheel_up", self.scroll, [-1])
        self.accept("wheel_down", self.scroll, [1])
        self.taskMgr.add(self.update, "update")
        self.build_sky_objects()
        self.init_shaders()
        self.set_state("menu")

    # ------------------------------------------------------------ ayarlar
    def apply_settings(self):
        rd = CFG["rd"]
        info = DIM_INFO[0 if self.backdrop else DIM]
        self.setBackgroundColor(*info["sky"])
        self.camLens.set_fov(CFG["fov"])
        if self.backdrop:
            self.camLens.set_near_far(0.1, 80)
            self.set_fog(info["fog"], 26, 50)
        else:
            self.camLens.set_near_far(0.1, rd * 16 + 24)
            self.set_fog(info["fog"], rd * 16 * info["fogr"][0], rd * 16 * info["fogr"][1])
        self.set_frame_rate_meter(CFG["fps"])
        self.pc = None
        self.last_n = -1.0
        DIMS[0].root.clear_color_scale()

    def show_world(self, flag):
        for d in DIMS:
            if flag and d.idx == DIM:
                d.root.show()
            else:
                d.root.hide()
        for i, vn in enumerate(self.vnodes):
            if flag and i == DIM:
                vn.show()
            else:
                vn.hide()
        if flag:
            self.ents.show()
        else:
            self.ents.hide()

    # ------------------------------------------------------------ modeller
    def build_models(self):
        self.body = None; self.bparts = {}; self.arm = None
        # birinci sahis el
        self.hand = self.camera.attach_new_node("hand")
        self.hand.set_pos(0.32, 0.45, -0.30)
        self.hand.set_bin("fixed", 40)
        self.hand.set_depth_test(False)
        self.hand.set_depth_write(False)
        self.held = None
        self.apply_skin()
        # secili blok cercevesi
        ls = LineSegs()
        ls.set_thickness(2)
        ls.set_color(0, 0, 0, 1)
        a, b = -0.005, 1.005
        pts = [(a, a, a), (b, a, a), (b, b, a), (a, b, a), (a, a, a),
               (a, a, b), (b, a, b), (b, b, b), (a, b, b), (a, a, b)]
        ls.move_to(*pts[0])
        for p in pts[1:]:
            ls.draw_to(*p)
        for i in (1, 2, 3):
            ls.move_to(*pts[i]); ls.draw_to(*pts[i + 5])
        self.hl = self.render.attach_new_node(ls.create())
        self.hl.hide()

    def set_held(self, bid):
        if bid == self.held_id:
            return
        self.held_id = bid
        if self.held is not None:
            self.held.remove_node()
            self.held = None
        if bid in BTILES:
            self.held = make_block_cube(bid, 0.28)
            self.held.reparent_to(self.hand)
            self.held.set_pos(0.02, 0.1, -0.02)
            self.held.set_hpr(35, 10, 0)
            self.arm.hide()
        elif bid > 0:
            self.held = make_item_sprite(bid)
            self.held.reparent_to(self.hand)
            self.held.set_pos(0.05, 0.12, 0.08)
            self.held.set_hpr(15, 0, -12)
            self.arm.hide()
        else:
            self.arm.show()

    def defense(self):
        tot = 0
        for s in range(ARM_SLOT0, ARM_SLOT0 + 4):
            it = self.inv[s]
            if it and it[0] in ARMOR_DEF:
                tot += ARMOR_DEF[it[0]] + item_level(it)
        return tot

    # ------------------------------------------------------------ HUD
    def build_hud(self):
        self.hud_root = self.aspect2d.attach_new_node("hud")
        self.hud_bot = self.a2dBottomCenter.attach_new_node("hudb")
        self.cross = OnscreenText(text="+", parent=self.hud_root, pos=(0, -0.025), scale=0.08,
                                  fg=WHITE, shadow=(0, 0, 0, 1))
        self.brk_bar = DirectFrame(parent=self.hud_root, frameColor=(1, 1, 1, 0.9),
                                   frameSize=(-0.1, 0.1, -0.012, 0.012), pos=(0, 0, -0.1))
        self.brk_bar.hide()
        self.hot_w = []
        for i in range(9):
            fr = DirectFrame(parent=self.hud_bot, frameColor=(0.2, 0.2, 0.2, 0.8),
                             frameSize=(-0.062, 0.062, -0.062, 0.062), pos=((i - 4) * 0.135, 0, 0.08))
            ic = DirectFrame(parent=fr, frameSize=(-0.048, 0.048, -0.048, 0.048), relief=DGG.FLAT,
                             frameColor=WHITE)
            ic.set_transparency(True)
            ic.hide()
            ct = OnscreenText(parent=fr, text="", pos=(0.055, -0.052), scale=0.042, fg=WHITE,
                              shadow=(0, 0, 0, 1), align=TextNode.ARight)
            self.hot_w.append((fr, ic, ct))
        self.heart_root = self.hud_bot.attach_new_node("hearts")
        self.hearts = []
        for i in range(10):
            hf = DirectFrame(parent=self.heart_root, frameSize=(-0.028, 0.028, -0.026, 0.026),
                             relief=DGG.FLAT, frameColor=WHITE, frameTexture=HEARTS["full"],
                             pos=(-0.575 + i * 0.0585, 0, 0.20))
            hf.set_transparency(True)
            self.hearts.append(hf)
        self.armor_pips = []
        for i in range(10):
            ap = DirectFrame(parent=self.heart_root, frameSize=(-0.024, 0.024, -0.009, 0.009),
                             relief=DGG.FLAT, frameColor=(0.2, 0.2, 0.22, 0.8),
                             pos=(-0.575 + i * 0.0585, 0, 0.238))
            self.armor_pips.append(ap)
        self.name_txt = OnscreenText(parent=self.hud_bot, text="", pos=(0, 0.30), scale=0.05,
                                     fg=WHITE, shadow=(0, 0, 0, 1))
        self.msg_txt = OnscreenText(parent=self.hud_bot, text="", pos=(0, 0.37), scale=0.045,
                                    fg=(1, 0.95, 0.6, 1), shadow=(0, 0, 0, 1))
        self.flash_fr = DirectFrame(parent=self.aspect2d, frameColor=(1, 0, 0, 0),
                                    frameSize=(-3, 3, -1.5, 1.5))
        self.flash_fr.set_transparency(True)
        self.portal_fr = DirectFrame(parent=self.aspect2d, frameColor=(0.5, 0.1, 0.8, 0),
                                     frameSize=(-3, 3, -1.5, 1.5))
        self.portal_fr.set_transparency(True)
        self.food_icons = []
        for i in range(10):
            ff = DirectFrame(parent=self.heart_root, frameSize=(-0.028, 0.028, -0.026, 0.026),
                             relief=DGG.FLAT, frameColor=WHITE, frameTexture=FOODTEX["full"],
                             pos=(0.575 - i * 0.0585, 0, 0.20))
            ff.set_transparency(True)
            self.food_icons.append(ff)
        self.air_txt = OnscreenText(parent=self.hud_bot, text="", pos=(0, 0.45), scale=0.05,
                                    fg=(0.6, 0.85, 1, 1), shadow=(0, 0, 0, 1))
        self.water_fr = DirectFrame(parent=self.aspect2d, frameColor=(0.1, 0.3, 0.6, 0.35),
                                    frameSize=(-3, 3, -1.5, 1.5))
        self.water_fr.set_transparency(True)
        self.water_fr.hide()
        self.boss_root = self.a2dTopCenter.attach_new_node("boss")
        self.boss_bg = DirectFrame(parent=self.boss_root, frameColor=(0.1, 0.0, 0.1, 0.8),
                                   frameSize=(-0.62, 0.62, -0.022, 0.022), pos=(0, 0, -0.10))
        self.boss_fill = DirectFrame(parent=self.boss_root, frameColor=(0.7, 0.2, 0.9, 1),
                                     frameSize=(-0.6, 0.6, -0.016, 0.016), pos=(0, 0, -0.10))
        OnscreenText(parent=self.boss_root, text="Ender Ejderi", pos=(0, -0.075), scale=0.04,
                     fg=(0.9, 0.7, 1, 1), shadow=(0, 0, 0, 1))
        self.boss_root.hide()
        self.hud_nodes = [self.hud_root, self.hud_bot]

    def msg(self, text, secs=2.5):
        self.msg_txt.setText(text)
        self.msg_t = secs

    def refresh_hud(self):
        self.hud_dirty = False
        for i, (fr, ic, ct) in enumerate(self.hot_w):
            fr["frameColor"] = (0.95, 0.85, 0.2, 0.95) if i == self.sel else (0.2, 0.2, 0.2, 0.8)
            self._apply_item((None, ic, ct), self.inv[i])
        it = self.inv[self.sel]
        self.name_txt.setText(item_name(it) if it else "")
        self.set_held(it[0] if it else 0)
        hp = int(math.ceil(self.hp))
        for i, hf in enumerate(self.hearts):
            v = hp - i * 2
            hf["frameTexture"] = HEARTS["full" if v >= 2 else ("half" if v == 1 else "empty")]
        df = self.defense()
        for i, ap in enumerate(self.armor_pips):
            ap["frameColor"] = (0.82, 0.88, 0.95, 1) if df >= (i + 1) * 2 else (0.2, 0.2, 0.22, 0.8)
        fd = int(math.ceil(self.food))
        for i, ff in enumerate(self.food_icons):
            v = fd - i * 2
            ff["frameTexture"] = FOODTEX["full" if v >= 2 else ("half" if v == 1 else "empty")]
        if self.mode == "survival":
            self.heart_root.show()
        else:
            self.heart_root.hide()
        self.compute_perks()
        self.update_armor_visuals()

    def _apply_item(self, w, item):
        _, ic, ct = w
        if item:
            ic["frameTexture"] = ICONS[item[0]]
            ic.show()
            ct.setText(str(item[1]) if (self.mode == "survival" and item[1] > 1) else "")
        else:
            ic.hide()
            ct.setText("")

    # ------------------------------------------------------------ menuler
    def btn(self, parent, text, x, z, cmd, args=(), w=6.0, scale=0.07):
        return DirectButton(parent=parent, text=text, text_fg=WHITE, text_shadow=(0, 0, 0, 1),
                            scale=scale, pos=(x, 0, z), frameSize=(-w, w, -0.45, 1.15),
                            relief=DGG.FLAT, command=cmd, extraArgs=list(args),
                            frameColor=TABCOL, clickSound=None, rolloverSound=None)

    def panel(self, color):
        p = DirectFrame(parent=self.aspect2d, frameColor=color, frameSize=(-3, 3, -1.5, 1.5))
        p.set_transparency(True)
        return p

    def build_menus(self):
        sky = (0.0, 0.0, 0.0, 0.45)
        # ---- ana menu (arkada donen 3D dunya gorunur)
        self.p_main = self.panel((0, 0, 0, 0))
        DirectFrame(parent=self.p_main, frameColor=(0, 0, 0, 0.30), frameSize=(-3, 3, 0.30, 0.80))
        DirectFrame(parent=self.p_main, frameColor=(0, 0, 0, 0.38), frameSize=(-0.62, 0.62, -0.55, 0.27))
        DirectFrame(parent=self.p_main, frameColor=(1, 0.85, 0.3, 0.9),
                    frameSize=(-0.55, 0.55, 0.345, 0.353))
        self.title_np = self.p_main.attach_new_node("title")
        self.title_np.set_pos(0, 0, 0.50)
        OnscreenText(parent=self.title_np, text="SOROMA", pos=(0, 0), scale=0.30,
                     fg=(1, 0.85, 0.3, 1), shadow=(0.25, 0.15, 0, 1))
        OnscreenText(parent=self.p_main, text="Panda3D ile blok dunyasi", pos=(0, 0.40),
                     scale=0.055, fg=WHITE, shadow=(0, 0, 0, 1))
        self.btn(self.p_main, "Yeni Dunya", 0, 0.18, self.set_state, ["mode"])
        self.btn_load = self.btn(self.p_main, "Dunyayi Yukle", 0, 0.03, self.load_game)
        self.btn(self.p_main, "Ayarlar", 0, -0.12, self.open_settings, ["menu"])
        self.btn(self.p_main, "Karakter / Skin", 0, -0.27, self.open_skin, ["menu"])
        self.btn(self.p_main, "Cik", 0, -0.42, sys.exit)
        # ---- mod secimi
        self.p_mode = self.panel(sky)
        OnscreenText(parent=self.p_mode, text="Oyun Modu", pos=(0, 0.55), scale=0.14,
                     fg=(1, 0.85, 0.3, 1), shadow=(0, 0, 0, 1))
        self.btn(self.p_mode, "Yaratici (sinirsiz blok, ucma)", 0, 0.25, self.new_game, ["creative"], w=9)
        self.btn(self.p_mode, "Hayatta Kalma (can, dusmanlar)", 0, 0.08, self.new_game, ["survival"], w=9)
        self.btn(self.p_mode, "Geri", 0, -0.15, self.set_state, ["menu"])
        # ---- ayarlar
        self.p_set = self.panel((0.04, 0.06, 0.10, 0.85))
        OnscreenText(parent=self.p_set, text="Ayarlar", pos=(0, 0.62), scale=0.13, fg=WHITE,
                     shadow=(0, 0, 0, 1))
        self.set_txt = {}
        rows = [("Gorus mesafesi", "rd", 1, 3, 10, "%d"), ("Gorus acisi", "fov", 5, 60, 100, "%d"),
                ("Fare hassasiyeti", "sens", 0.02, 0.04, 0.30, "%.2f")]
        for i, (name, key, step, lo, hi, fmt) in enumerate(rows):
            z = 0.40 - i * 0.17
            OnscreenText(parent=self.p_set, text=name, pos=(-0.85, z), scale=0.06, fg=WHITE,
                         align=TextNode.ALeft)
            self.btn(self.p_set, "-", 0.30, z - 0.015, self.adjust, [key, -step, lo, hi, fmt], w=1.2)
            t = OnscreenText(parent=self.p_set, text="", pos=(0.55, z), scale=0.06, fg=WHITE)
            self.set_txt[key] = t
            self.btn(self.p_set, "+", 0.80, z - 0.015, self.adjust, [key, step, lo, hi, fmt], w=1.2)
            t.setText(fmt % CFG[key])
        self.fps_btn = self.btn(self.p_set, "", 0, -0.14, self.toggle_fps, w=7)
        self.fps_btn["text"] = "FPS gostergesi: " + ("Acik" if CFG["fps"] else "Kapali")
        self.shader_btn = self.btn(self.p_set, "", 0, -0.28, self.cycle_shader, w=9)
        self.btn(self.p_set, "Geri", 0, -0.45, self.close_settings)
        # ---- duraklat
        self.p_pause = self.panel((0, 0, 0, 0.55))
        OnscreenText(parent=self.p_pause, text="Duraklatildi", pos=(0, 0.62), scale=0.12, fg=WHITE,
                     shadow=(0, 0, 0, 1))
        self.btn(self.p_pause, "Devam", 0, 0.38, self.set_state, ["play"])
        self.btn(self.p_pause, "Kaydet", 0, 0.25, self.save_game)
        self.btn(self.p_pause, "Ayarlar", 0, 0.12, self.open_settings, ["pause"])
        self.btn(self.p_pause, "Karakter / Skin", 0, -0.01, self.open_skin, ["pause"])
        self.btn(self.p_pause, "Ana Menu", 0, -0.14, self.to_main)
        self.save_txt = OnscreenText(parent=self.p_pause, text="", pos=(0, -0.26), scale=0.05,
                                     fg=(0.6, 1, 0.6, 1))
        OnscreenText(parent=self.p_pause, scale=0.045, fg=WHITE, pos=(0, -0.40), shadow=(0, 0, 0, 1),
                     text="WASD yuru  Shift kos  Space ziplama/yuzme  E envanter-uretim-zirh-gelistirme\n"
                          "F5 3. sahis  R bastan basla  F ucma (yaratici)  Q esya at (Shift+Q hepsi)\n"
                          "Sol tik kir/vur  Sag tik blok koy / masa-ocak-sandik ac  1-9 slot\n"
                          "Portal: odun = Nether, tas = Boliga, 12 demir cevheri yer halkasi = End\n"
                          "Komur blogu cerceve = eve don | Nether tasi cerceve = End'den cik\n"
                          "Arac: sag tik bin, X in, W/S gaz | Uzay mekigi: Roket Yakiti + Uzay Kaski | F7 shader")
        # ---- olum
        self.p_dead = self.panel((0.4, 0, 0, 0.6))
        OnscreenText(parent=self.p_dead, text="OLDUN", pos=(0, 0.35), scale=0.25, fg=WHITE,
                     shadow=(0, 0, 0, 1))
        self.btn(self.p_dead, "Yeniden Basla (R)", 0, 0.05, self.on_r)
        self.btn(self.p_dead, "Ana Menu", 0, -0.10, self.to_main)
        # ---- yukleniyor
        self.p_load = self.panel((0.08, 0.10, 0.16, 1))
        OnscreenText(parent=self.p_load, text="Yukleniyor...", pos=(0, 0), scale=0.1,
                     fg=WHITE, shadow=(0, 0, 0, 1))
        # ---- surum yazisi (alt kenar, kucuk)
        self.ver = OnscreenText(parent=self.a2dBottomCenter, text="V7.0", pos=(0, 0.03),
                                scale=0.04, fg=(1, 1, 1, 0.75), shadow=(0, 0, 0, 0.8))

    def adjust(self, key, delta, lo, hi, fmt):
        CFG[key] = round(max(lo, min(hi, CFG[key] + delta)), 3)
        if key in ("rd", "fov"):
            CFG[key] = int(CFG[key])
        self.set_txt[key].setText(fmt % CFG[key])
        self.apply_settings()
        save_settings()

    def toggle_fps(self):
        CFG["fps"] = not CFG["fps"]
        self.fps_btn["text"] = "FPS gostergesi: " + ("Acik" if CFG["fps"] else "Kapali")
        self.apply_settings()
        save_settings()

    def open_settings(self, frm):
        self.prev = frm
        self.set_state("settings")

    def close_settings(self):
        self.set_state(self.prev)

    # ------------------------------------------------------------ envanter / uretim / zirh arayuzu
    def build_inventory_ui(self):
        self.p_inv = self.panel((0, 0, 0, 0.65))
        OnscreenText(parent=self.p_inv, text="Envanter", pos=(0, 0.95), scale=0.05, fg=WHITE,
                     shadow=(0, 0, 0, 1))
        self.inv_w = []
        for i in range(40):
            if i < 9:
                x, z = (i - 4) * 0.13, -0.30
            elif i < 36:
                x, z = ((i - 9) % 9 - 4) * 0.13, 0.14 - ((i - 9) // 9) * 0.13
            else:
                x, z = -0.86, 0.14 - (i - 36) * 0.13
            b = DirectButton(parent=self.p_inv, frameSize=(-0.058, 0.058, -0.058, 0.058),
                             relief=DGG.FLAT, pos=(x, 0, z), command=self.inv_click, extraArgs=[i],
                             frameColor=SLOT_COL, clickSound=None, rolloverSound=None)
            ic = DirectFrame(parent=b, frameSize=(-0.048, 0.048, -0.048, 0.048), relief=DGG.FLAT,
                             frameColor=WHITE)
            ic.set_transparency(True)
            ic.hide()
            ct = OnscreenText(parent=b, text="", pos=(0.054, -0.052), scale=0.038, fg=WHITE,
                              shadow=(0, 0, 0, 1), align=TextNode.ARight)
            self.inv_w.append((b, ic, ct))
        OnscreenText(parent=self.p_inv, text="Hizli erisim", pos=(-0.58, -0.205), scale=0.036,
                     fg=(0.8, 0.8, 0.8, 1), align=TextNode.ALeft)
        OnscreenText(parent=self.p_inv, text="Zirh", pos=(-0.86, 0.21), scale=0.036,
                     fg=(0.8, 0.8, 0.8, 1))
        # sekmeler (5. sekme = gelistirme)
        self.tab_btns = []
        for k in range(5):
            tb = self.btn(self.p_inv, "", (k - 2) * 0.28, 0.875, self.set_tab, [k], w=2.2, scale=0.055)
            self.tab_btns.append(tb)
        # 10x4 buton izgarasi: yaraticida esya paleti, hayatta kalmada tarifler
        self.grid_w = []
        for j in range(48):
            x = (j % 12 - 5.5) * 0.118
            z = 0.76 - (j // 12) * 0.11
            gb = DirectButton(parent=self.p_inv, frameSize=(-0.05, 0.05, -0.05, 0.05),
                              relief=DGG.FLAT, pos=(x, 0, z), command=self.grid_click,
                              extraArgs=[j], frameColor=SLOT_COL, clickSound=None, rolloverSound=None)
            gb.bind(DGG.WITHIN, self.grid_hover, [j])
            gi = DirectFrame(parent=gb, frameSize=(-0.041, 0.041, -0.041, 0.041), relief=DGG.FLAT,
                             frameColor=WHITE)
            gi.set_transparency(True)
            gc = OnscreenText(parent=gb, text="", pos=(0.047, -0.047), scale=0.033, fg=WHITE,
                              shadow=(0, 0, 0, 1), align=TextNode.ARight)
            self.grid_w.append((gb, gi, gc))
        self.info1 = OnscreenText(parent=self.p_inv, text="", pos=(0, 0.33), scale=0.042,
                                  fg=WHITE, shadow=(0, 0, 0, 1))
        self.info2 = OnscreenText(parent=self.p_inv, text="", pos=(0, 0.285), scale=0.036,
                                  fg=(0.85, 0.85, 0.6, 1), shadow=(0, 0, 0, 1))
        self.craft_msg = OnscreenText(parent=self.p_inv, text="", pos=(0, 0.24), scale=0.042,
                                      fg=(0.6, 1, 0.6, 1), shadow=(0, 0, 0, 1))
        # gelistirme paneli
        self.up_fr = DirectFrame(parent=self.p_inv, frameColor=(0, 0, 0, 0))
        self.up_name = OnscreenText(parent=self.up_fr, text="", pos=(0, 0.72), scale=0.06,
                                    fg=(1, 0.85, 0.3, 1), shadow=(0, 0, 0, 1))
        self.up_l1 = OnscreenText(parent=self.up_fr, text="", pos=(0, 0.63), scale=0.042,
                                  fg=WHITE, shadow=(0, 0, 0, 1))
        self.up_l2 = OnscreenText(parent=self.up_fr, text="", pos=(0, 0.575), scale=0.04,
                                  fg=(0.85, 0.85, 0.6, 1), shadow=(0, 0, 0, 1))
        self.up_l3 = OnscreenText(parent=self.up_fr, text="", pos=(0, 0.52), scale=0.042,
                                  fg=(0.6, 1, 0.6, 1), shadow=(0, 0, 0, 1))
        self.up_btn = self.btn(self.up_fr, "GELISTIR", 0, 0.41, self.upgrade_selected, w=4.0, scale=0.06)

    def tab_entries(self):
        if self.tab == 4:
            return []
        if self.mode == "creative":
            return [("item", i) for i in CREATIVE_TABS[self.tab]]
        return [("rec", i) for i in RECIPE_TABS[self.tab]]

    def refresh_grid(self):
        ents = self.tab_entries()
        self.cur_entries = ents
        for j, (gb, gi, gc) in enumerate(self.grid_w):
            if j >= len(ents):
                gb.hide()
                continue
            gb.show()
            kind, v = ents[j]
            if kind == "item":
                gi["frameTexture"] = ICONS[v]
                gc.setText("")
                gi.set_color_scale(1, 1, 1, 1)
                gb["frameColor"] = SLOT_COL
            else:
                out, n, ins, st = RECIPES[v]
                gi["frameTexture"] = ICONS[out]
                gc.setText(str(n) if n > 1 else "")
                s = self.recipe_state(v)
                c = ((0.15, 0.45, 0.15, 1), (0.22, 0.22, 0.25, 1), (0.50, 0.20, 0.20, 1))[s]
                hi = tuple(min(1.0, q * 1.4) for q in c[:3]) + (1,)
                md = tuple(min(1.0, q * 1.2) for q in c[:3]) + (1,)
                gb["frameColor"] = (c, hi, md, (0.1, 0.1, 0.1, 1))
                if s == 0:
                    gi.set_color_scale(1, 1, 1, 1)
                else:
                    gi.set_color_scale(0.55, 0.55, 0.55, 1)

    def refresh_inv(self):
        for i, w in enumerate(self.inv_w):
            self._apply_item(w, self.inv[i])
            if i >= ARM_SLOT0 and not self.inv[i]:
                w[2].setText(ARM_LABEL[i - ARM_SLOT0])
            w[0]["frameColor"] = SLOT_SEL if i == self.held_slot else SLOT_COL
        names = TAB_NAMES_C if self.mode == "creative" else TAB_NAMES_S
        for k, tb in enumerate(self.tab_btns):
            tb["text"] = names[k]
            tb["frameColor"] = SLOT_SEL if k == self.tab else TABCOL
        self.near = {"table": self.find_near(CRAFT), "furnace": self.find_near(FURN)}
        self.refresh_grid()
        if self.tab == 4:
            self.up_fr.show()
            self.refresh_up()
        else:
            self.up_fr.hide()

    def inv_click(self, i):
        if self.tab == 4:
            self.held_slot = i if self.inv[i] else None
            self.refresh_inv()
            return
        if self.held_slot is None:
            if self.inv[i]:
                self.held_slot = i
        else:
            j = self.held_slot
            if self.slot_ok(i, self.inv[j]) and self.slot_ok(j, self.inv[i]):
                self.inv[i], self.inv[j] = self.inv[j], self.inv[i]
                self.craft_msg.setText("")
            else:
                self.craft_msg.setText("Bu parca oraya takilmaz")
            self.held_slot = None
        self.refresh_inv()
        self.hud_dirty = True

    # ---- envanter islemleri
    def have(self, item):
        return sum(it[1] for it in self.inv[:36] if it and it[0] == item)

    def remove_items(self, item, c):
        for i in range(35, -1, -1):
            it = self.inv[i]
            if it and it[0] == item:
                take = min(c, it[1])
                it[1] -= take
                c -= take
                if it[1] <= 0:
                    self.inv[i] = None
                if c <= 0:
                    return

    def can_add(self, item, n):
        m = stack_max(item)
        cap = sum(m - it[1] for it in self.inv[:36] if it and it[0] == item and it[1] < m)
        cap += m * sum(1 for it in self.inv[:36] if it is None)
        return cap >= n

    def add_item(self, b):
        m = stack_max(b)
        for it in self.inv[:36]:
            if it and it[0] == b and it[1] < m:
                it[1] += 1
                return True
        for i in range(36):
            if self.inv[i] is None:
                self.inv[i] = [b, 1]
                return True
        return False

    def find_near(self, bid):
        px, py, pz = int(math.floor(self.px)), int(math.floor(self.py)), int(math.floor(self.pz))
        for x in range(px - 4, px + 5):
            for y in range(py - 4, py + 5):
                for z in range(pz - 2, pz + 4):
                    if get_block(x, y, z) == bid:
                        return True
        return False

    def recipe_state(self, i):
        out, n, ins, st = RECIPES[i]
        for it, c in ins:
            if self.have(it) < c:
                return 1
        if st and not self.near.get(st):
            return 2
        return 0

    def set_tab(self, k):
        self.tab = k
        self.info1.setText(""); self.info2.setText(""); self.craft_msg.setText("")
        self.refresh_inv()

    def grid_hover(self, j, *_):
        if j >= len(self.cur_entries):
            return
        kind, v = self.cur_entries[j]
        if kind == "item":
            self.info1.setText(NAMES[v])
            self.info2.setText("")
            return
        out, n, ins, st = RECIPES[v]
        self.info1.setText("%s x%d  <-  %s" % (NAMES[out], n, ", ".join(
            "%s x%d" % (NAMES[a], c) for a, c in ins)))
        if st:
            self.info2.setText("Gerekli: %s (%s)" % (STNAME[st], "yakinda" if self.near.get(st)
                                                       else "yakinda yok"))
        else:
            self.info2.setText("Elle uretilir")

    def grid_click(self, j):
        if j >= len(self.cur_entries):
            return
        kind, v = self.cur_entries[j]
        if kind == "item":
            self.inv[self.sel] = [v, 1 if stack_max(v) == 1 else 64]
            self.refresh_inv()
            self.hud_dirty = True
        else:
            self.craft(v)

    def craft(self, i):
        out, n, ins, st = RECIPES[i]
        s = self.recipe_state(i)
        if s == 1:
            self.craft_msg.setText("Malzeme yetersiz")
            return
        if s == 2:
            self.craft_msg.setText("Yakinda %s olmali" % STNAME[st])
            return
        if not self.can_add(out, n):
            self.craft_msg.setText("Envanter dolu")
            return
        for it, c in ins:
            self.remove_items(it, c)
        for _ in range(n):
            self.add_item(out)
        self.craft_msg.setText("Uretildi: %s x%d" % (NAMES[out], n))
        self.refresh_inv()
        self.hud_dirty = True

    # ------------------------------------------------------------ V5: gelistirme, atma, sandik, gece, ejder
    def compute_perks(self):
        pk = dict(thorns=0, luck=0, regen=0, lava=False, speed=0.0, nofall=False)
        for s in range(ARM_SLOT0, ARM_SLOT0 + 4):
            it = self.inv[s]
            if not it or it[0] not in ARMOR:
                continue
            lv = item_level(it)
            if lv <= 0:
                continue
            tier = ARMOR[it[0]][1]
            if tier == 1: pk["thorns"] += lv
            elif tier == 2: pk["luck"] += lv
            elif tier == 3: pk["regen"] += lv
            elif tier == 4: pk["lava"] = True
            elif tier == 5: pk["speed"] += 0.04 * lv
            elif tier == 6: pk["nofall"] = True
            elif tier == 7:
                pk["speed"] += 0.03 * lv; pk["regen"] += lv; pk["luck"] += lv
        self.perks = pk

    def refresh_up(self):
        it = self.inv[self.held_slot] if self.held_slot is not None else None
        if not it or not upgradable(it):
            self.up_name.setText("Gelistirmek icin bir alet veya zirh sec")
            self.up_l1.setText("Ayni malzemeden kulce ile birlestirilir (masa yakininda)")
            self.up_l2.setText("Ornek: Groyum Gogusluk + Groyum -> Groyum Ruhu ozelligi")
            self.up_l3.setText("")
            self.up_btn.hide()
            return
        lv = item_level(it)
        self.up_name.setText(item_name(it))
        if it[0] in ARMOR:
            perk = ARM_PERK[ARMOR[it[0]][1]]
            self.up_l1.setText("Ozellik: %s - %s" % perk)
            self.up_l2.setText("Seviye basina +1 savunma")
        else:
            kind, tier = TOOLS[it[0]]
            self.up_l1.setText("Seviye basina +25% kazma hizi, +1 hasar")
            self.up_l2.setText("Netherit+ kilic seviye 1'de her vurusta can calar" if kind == "sword"
                               else "")
        if lv >= UP_MAX:
            self.up_l3.setText("En ust seviye!")
            self.up_btn.hide()
            return
        mat, n = upgrade_cost(it)
        have = self.have(mat)
        txt = "Gerekli: %s x%d (sende %d)" % (NAMES[mat], n, have)
        if self.mode == "survival" and not self.near.get("table"):
            txt += "  - yakinda uretim masasi yok"
        self.up_l3.setText(txt)
        self.up_btn.show()

    def upgrade_selected(self):
        it = self.inv[self.held_slot] if self.held_slot is not None else None
        if not it or not upgradable(it) or item_level(it) >= UP_MAX:
            return
        mat, n = upgrade_cost(it)
        if self.mode == "survival":
            if not self.near.get("table"):
                self.craft_msg.setText("Yakinda uretim masasi olmali")
                return
            if self.have(mat) < n:
                self.craft_msg.setText("Kulce yetersiz")
                return
            self.remove_items(mat, n)
        while len(it) < 3:
            it.append(0)
        it[2] += 1
        self.craft_msg.setText("Gelistirildi: " + item_name(it))
        self.refresh_inv()
        self.hud_dirty = True

    def spawn_item(self, item, x, y, z, vx=0.0, vy=0.0, vz=0.0, delay=0.0):
        e = ItemEnt(self, item, x, y, z, vx, vy, vz)
        e.age = -delay
        self.items.append(e)
        if len(self.items) > 80:
            self.items.pop(0).remove()

    def pick_up(self, it):
        """Yerdeki esyayi envantere koyar; hepsi sigdiysa True."""
        m = stack_max(it[0])
        lvl = item_level(it)
        if lvl == 0:
            for s in self.inv[:36]:
                if s and s[0] == it[0] and item_level(s) == 0 and s[1] < m:
                    take = min(m - s[1], it[1])
                    s[1] += take
                    it[1] -= take
                    if it[1] <= 0:
                        return True
        for i in range(36):
            if self.inv[i] is None:
                put = min(it[1], m)
                self.inv[i] = [it[0], put] + ([lvl] if lvl else [])
                it[1] -= put
                if it[1] <= 0:
                    return True
        return it[1] <= 0

    def on_q(self):
        if self.state != "play":
            return
        it = self.inv[self.sel]
        if not it:
            return
        shift = self.mouseWatcherNode.is_button_down(KeyboardButton.shift())
        creative = self.mode == "creative"
        n = it[1] if (shift and not creative) else 1
        lvl = item_level(it)
        drop = [it[0], n] + ([lvl] if lvl else [])
        if not creative:
            it[1] -= n
            if it[1] <= 0:
                self.inv[self.sel] = None
        lx, ly, lz = self.look_vec()
        self.spawn_item(drop, self.px + lx * 0.5, self.py + ly * 0.5, self.pz + 1.3,
                        lx * 5.0, ly * 5.0, lz * 5.0 + 2.0, delay=1.2)
        self.hud_dirty = True

    def is_night(self):
        return night_factor(self.tod) > 0.6

    def update_sky(self, dt):
        self.tod = (self.tod + dt / DAY_LEN) % 1.0
        if DIM != 0:
            return
        n = night_factor(self.tod)
        if abs(n - self.last_n) < 0.01:
            return
        self.last_n = n
        sky = _mix(SKY, (0.03, 0.04, 0.10), n)
        warm = 4.0 * n * (1.0 - n)
        if warm > 0:
            sky = _mix(sky, (0.95, 0.50, 0.22), warm * 0.35)
        b = 1.0 - 0.62 * n
        self.setBackgroundColor(*sky)
        self.set_fog(sky, self.fog_a, self.fog_b)
        DIMS[0].root.set_color_scale(b, b, b, 1)

    def spawn_dragon(self):
        if self.dragon_done or any(m.kind == "dragon" for m in self.mobs):
            return
        self.mobs.append(Dragon(self))
        self.msg("Ender Ejderi uyandi!", 4.0)

    def dragon_defeated(self):
        self.dragon_done = True
        z = surface_z(0, 0) + 1
        dirty = set()
        for xx in range(-2, 3):
            for yy in range(-2, 3):
                if abs(xx) == 2 and abs(yy) == 2:
                    continue
                inner = abs(xx) <= 1 and abs(yy) <= 1
                set_block(xx, yy, z, 0 if inner else BEDROCK, True, dirty)
        for k in dirty:
            rebuild(k)
        self.register_portal(DIM, make_portal_info("endexit", 2, z, -1, -1, 3, 3))
        self.spawn_item([ENDERIUM_I, 2], 0.5, 0.5, z + 2.0, 0, 0, 3.0, 0.5)
        self.msg("Ender Ejderi yenildi! Ortadaki portal End Ulkesi'ne gidiyor.", 7.0)

    # ------------------------------------------------------------ V6: deniz, aclik, elitra, ticaret, patlama
    def add_burst(self, x, y, z, colors, n=24, speed=7.0, life=1.1):
        for _ in range(n):
            a = random.uniform(0, 6.283); e = random.uniform(-1.0, 1.0)
            r = math.sqrt(max(0.0, 1 - e * e))
            sp = random.uniform(speed * 0.5, speed)
            self.fx.append(Particle(self, x, y, z, math.cos(a) * r * sp, math.sin(a) * r * sp, e * sp,
                                    random.choice(colors), life * random.uniform(0.7, 1.2)))
        while len(self.fx) > 140:
            self.fx.pop(0).remove()

    def shoot_arrow(self, m):
        ox, oy, oz = m.x, m.y, m.z + 1.5
        dx, dy, dz = self.px - ox, self.py - oy, self.pz + 1.2 - oz
        d = max(0.5, math.sqrt(dx * dx + dy * dy + dz * dz))
        sp = 16.0
        vx = dx / d * sp + random.uniform(-0.8, 0.8)
        vy = dy / d * sp + random.uniform(-0.8, 0.8)
        vz = dz / d * sp + 0.12 * d
        self.projs.append(Arrow(self, ox, oy, oz, vx, vy, vz, m.spec.get("dmg", 4)))
        while len(self.projs) > 40:
            self.projs.pop(0).remove()

    def explode(self, x, y, z, r=3.2):
        dirty = set()
        R = int(math.ceil(r))
        x0, y0, z0 = int(math.floor(x)), int(math.floor(y)), int(math.floor(z))
        for dx in range(-R, R + 1):
            for dy in range(-R, R + 1):
                for dz in range(-R, R + 1):
                    if dx * dx + dy * dy + dz * dz > r * r:
                        continue
                    xx, yy, zz = x0 + dx, y0 + dy, z0 + dz
                    if not (1 <= zz < H - 1):
                        continue
                    b = get_block(xx, yy, zz)
                    if b and b not in (BEDROCK, OBSIDIAN, WATER, LAVA):
                        set_block(xx, yy, zz, 0, True, dirty)
        for k in dirty:
            rebuild(k)
        d = math.sqrt((self.px - x) ** 2 + (self.py - y) ** 2 + (self.pz + 1.0 - z) ** 2)
        if d < 6.0:
            n = max(0.01, d)
            self.hurt_player(int(16 * (1 - d / 6.0)), (self.px - x) / n * 8, (self.py - y) / n * 8)
        self.add_burst(x, y, z, ((1.0, 0.6, 0.1), (0.45, 0.45, 0.45), (0.9, 0.9, 0.9)), 30, 6.0, 0.9)

    def use_item(self):
        """Elindeki yemegi yer / havai fisegi kullanir. Kullandiysa True."""
        it = self.inv[self.sel]
        if not it:
            return False
        if it[0] in (CAR_I, PLANE_I, SHUTTLE_I):
            return self.place_vehicle(it)
        if it[0] in FOOD_VAL:
            if self.mode != "survival" or self.food >= 20 or self.eat_cd > 0:
                return True
            self.food = min(20.0, self.food + FOOD_VAL[it[0]])
            self.eat_cd = 0.8
            it[1] -= 1
            if it[1] <= 0:
                self.inv[self.sel] = None
            self.hud_dirty = True
            return True
        if it[0] == FIREWORK:
            if self.place_cd > 0:
                return True
            self.place_cd = 0.5
            lx, ly, lz = self.look_vec()
            if self.gliding:
                self.glide_v = min(48.0, self.glide_v + 22.0)
                self.add_burst(self.px, self.py, self.pz + 1.0, FIREWORK_COLORS, 14, 4.0, 0.8)
            else:
                self.add_burst(self.px + lx * 3, self.py + ly * 3, self.pz + 11, FIREWORK_COLORS, 40, 8.0, 1.4)
            if self.mode == "survival":
                it[1] -= 1
                if it[1] <= 0:
                    self.inv[self.sel] = None
                self.hud_dirty = True
            return True
        return False

    def glide_step(self, dt, toggle):
        lx, ly, lz = self.look_vec()
        pr = math.radians(self.pitch)
        self.glide_v += (-math.sin(pr)) * 16.0 * dt - 0.30 * self.glide_v * dt
        self.glide_v = max(5.0, min(48.0, self.glide_v))
        v = self.glide_v
        vx, vy, vz = lx * v, ly * v, lz * v - 1.6
        crash = False
        nx = self.px + vx * dt
        if solid_box(nx, self.py, self.pz): crash = True
        else: self.px = nx
        ny = self.py + vy * dt
        if solid_box(self.px, ny, self.pz): crash = True
        else: self.py = ny
        nz = self.pz + vz * dt
        if solid_box(self.px, self.py, nz): crash = True
        else: self.pz = nz
        self.fall_top = self.pz
        if crash or toggle:
            if crash and v > 14.0:
                self.hurt_player(int((v - 12.0) / 2.0))
            self.gliding = False
            self.vz = 0.0
            self.fall_top = self.pz

    def set_underwater(self, flag):
        self.under = flag
        if flag:
            self.set_fog((0.10, 0.28, 0.50), 0, 22)
            self.setBackgroundColor(0.10, 0.28, 0.50)
            self.water_fr.show()
        else:
            self.water_fr.hide()
            self.apply_settings()

    def build_trade_ui(self):
        self.p_trade = self.panel((0, 0, 0, 0.6))
        OnscreenText(parent=self.p_trade, text="Koylu - Ticaret", pos=(0, 0.75), scale=0.09,
                     fg=(1, 0.85, 0.3, 1), shadow=(0, 0, 0, 1))
        for i, (g_, gn, r_, rn) in enumerate(TRADES):
            self.btn(self.p_trade, "%d %s  ->  %d %s" % (gn, NAMES[g_], rn, NAMES[r_]), 0,
                     0.55 - i * 0.13, self.do_trade, [i], w=9, scale=0.055)
        self.trade_txt = OnscreenText(parent=self.p_trade, text="", pos=(0, -0.45), scale=0.05,
                                      fg=(0.6, 1, 0.6, 1), shadow=(0, 0, 0, 1))
        self.btn(self.p_trade, "Kapat", 0, -0.62, self.set_state, ["play"])

    def open_trade(self):
        self.trade_txt.setText("")
        self.set_state("trade")

    def do_trade(self, i):
        g_, gn, r_, rn = TRADES[i]
        if self.have(g_) < gn:
            self.trade_txt.setText("Yeterli %s yok" % NAMES[g_])
            return
        if not self.can_add(r_, rn):
            self.trade_txt.setText("Envanter dolu")
            return
        self.remove_items(g_, gn)
        for _ in range(rn):
            self.add_item(r_)
        self.trade_txt.setText("Alindi: %s x%d" % (NAMES[r_], rn))
        self.hud_dirty = True

    def spawn_near_struct(self, surv):
        near = structures_near(self.px, self.py, 60)
        if not near:
            return False
        s_ = random.choice(near)
        nv = sum(1 for m in self.mobs if m.kind == "villager")
        npil = sum(1 for m in self.mobs if m.kind == "pillager")
        if s_[0] == "village" and nv < 4:
            kind = "villager"
            x, y, z = s_[1], s_[2], s_[3] + 1
            if get_block(x, y, z) or get_block(x, y, z + 1):
                return False
        elif s_[0] == "outpost" and surv and npil < 4:
            kind = "pillager"
            x = s_[1] + random.randint(-6, 6); y = s_[2] + random.randint(-6, 6)
            z = surface_z(x, y) + 1
            if get_block(x, y, z) or get_block(x, y, z + 1):
                return False
        else:
            return False
        if math.hypot(x - self.px, y - self.py) < 6:
            return False
        self.mobs.append(Mob(self, kind, x + 0.5, y + 0.5, float(z)))
        return True

    def clear_items(self):
        for e in self.items:
            e.remove()
        self.items = []
        for a in self.projs:
            a.remove()
        self.projs = []
        for p in self.fx:
            p.remove()
        self.fx = []

    def slot_ok(self, slot, item):
        """Zirh yuvalarina yalnizca dogru parca girer (gogus yuvasina elitra da)."""
        if slot < ARM_SLOT0 or item is None:
            return True
        if slot == ARM_SLOT0 + 1 and item[0] == ELYTRA:
            return True
        if slot == ARM_SLOT0 and item[0] == SPACE_HELMET:
            return True
        return item[0] in ARMOR and ARMOR[item[0]][0] == slot - ARM_SLOT0

    def update_armor_visuals(self):
        """Ucuncu sahista vucuda zirh / elitra giydirir."""
        sig = tuple(self.inv[s][0] if self.inv[s] else 0 for s in range(ARM_SLOT0, ARM_SLOT0 + 4))
        if sig == self.armor_sig:
            return
        self.armor_sig = sig
        for n in self.armor_nodes:
            n.remove_node()
        self.armor_nodes = []
        P = self.bparts
        add = self.armor_nodes.append
        col = lambda i: ARMOR_COL[ARMOR[i][1]]
        if sig[0]:
            add(_attach(P["head"], make_box(0.46, 0.46, 0.46, -0.02,
                                            (0.70, 0.85, 1.0) if sig[0] == SPACE_HELMET else col(sig[0]))))
        if sig[1] == ELYTRA:
            for side in (-1, 1):
                add(_attach(P["torso"], make_box(0.95, 0.05, 1.0, -0.5, (0.60, 0.58, 0.72)),
                            side * 0.5, -0.18, 1.0))
        elif sig[1]:
            add(_attach(P["torso"], make_box(0.54, 0.29, 0.74, 0.0, col(sig[1])), 0, 0, 0.69))
            for arm in ("armL", "armR"):
                add(_attach(P[arm], make_box(0.24, 0.29, 0.52, -0.5, col(sig[1]))))
        if sig[2]:
            for leg in ("legL", "legR"):
                add(_attach(P[leg], make_box(0.28, 0.29, 0.46, -0.46, col(sig[2]))))
        if sig[3]:
            for leg in ("legL", "legR"):
                add(_attach(P[leg], make_box(0.29, 0.30, 0.22, -0.7, col(sig[3]))))

    def open_chest(self, x, y, z):
        hb = get_block(x, y, z)
        table = LOOT
        if hb == CHEST_R:
            table = TOWER_LOOT if DIM == 4 else OUTPOST_LOOT
        r = random.Random((x * 73856093 ^ y * 19349663 ^ z * 83492791 ^ SEED) & _M)
        got = {}
        for ent in r.choices(table, weights=[e[3] for e in table],
                             k=r.randint(3, 5) if hb == CHEST else r.randint(4, 6)):
            cnt = r.randint(ent[1], ent[2])
            for _ in range(cnt):
                if not self.add_item(ent[0]):
                    self.spawn_item([ent[0], 1], self.px, self.py, self.pz + 1.0, 0, 0, 2.0, 0.5)
            got[ent[0]] = got.get(ent[0], 0) + cnt
        set_block(x, y, z, CHEST_E)
        self.msg("Sandik: " + ", ".join("%s x%d" % (NAMES[k], v) for k, v in got.items()), 5.0)
        self.hud_dirty = True

    def mob_drop(self, m):
        if self.mode != "survival" or getattr(m, "no_drop", False):
            return
        lst = []
        if m.kind in ANIMALS:
            lst = [(RAW_MEAT, 1.0, 1, 2)]
        elif m.kind == "fish":
            lst = [(RAW_FISH, 1.0, 1, 1)]
        elif m.hostile and m.kind != "dragon":
            lst = list(m.spec.get("drops", []))
            dr = m.spec.get("drop")
            if dr:
                lst.append((dr[0], dr[1], 1, 1))
        for item, ch, lo, hi in lst:
            if random.random() < ch + 0.1 * self.perks["luck"]:
                n = random.randint(lo, hi)
                for _ in range(n):
                    if not self.add_item(item):
                        self.spawn_item([item, 1], m.x, m.y, m.z + 0.5, 0, 0, 2.0, 0.5)
                self.hud_dirty = True
                self.msg("+ %s x%d" % (NAMES[item], n), 1.5)

    def spawn_mob(self, force=False):
        surv = self.mode == "survival"
        kinds = [m.kind for m in self.mobs]
        night_h = sum(1 for k in kinds if k in ("zombie", "skeleton", "creeper", "enderman"))
        animals = sum(1 for m in self.mobs if not m.hostile and m.kind not in ("villager", "fish"))
        hostile_n = sum(1 for m in self.mobs if m.hostile and m.kind != "dragon")
        if DIM == 0:
            if not force and random.random() < 0.5 and self.spawn_near_struct(surv):
                return
            if not force and random.random() < 0.4 and self.spawn_fish():
                return
            if surv and self.is_night() and night_h < 7 and not force and random.random() < 0.7:
                r_ = random.random()
                kind = "zombie" if r_ < 0.4 else ("skeleton" if r_ < 0.7 else
                                                  ("creeper" if r_ < 0.97 else "enderman"))
            elif animals < 7 or force:
                kind = random.choice(list(ANIMALS))
            else:
                return
        elif DIM == 1:
            if not surv or hostile_n >= 5:
                return
            kind = "piglin"
        elif DIM == 2:
            if not surv or hostile_n >= 4:
                return
            kind = "guardian"
        elif DIM in (5, 6):
            return
        else:
            if not surv or kinds.count("enderman") >= (4 if DIM == 3 else 5):
                return
            kind = "enderman"
        ang = random.uniform(0, 6.283)
        r = random.uniform(8 if force else 14, 24 if force else 28)
        x = int(math.floor(self.px + math.cos(ang) * r))
        y = int(math.floor(self.py + math.sin(ang) * r))
        if DIM == 0:
            z = surface_z(x, y)
            if kind in ANIMALS and get_block(x, y, z) != GRASS:
                return
            z += 1
            if get_block(x, y, z) or get_block(x, y, z + 1):
                return
        else:
            z = find_floor(x, y)
            if z is None:
                return
        self.mobs.append(Mob(self, kind, x + 0.5, y + 0.5, float(z)))

    def update(self, task):
        dt = min(self.clock.get_dt(), 0.05)
        self.update_shader(dt)
        self.update_sky_objects()
        if self.flash > 0:
            self.flash = max(0.0, self.flash - dt * 1.5)
            self.flash_fr["frameColor"] = (1, 0, 0, min(0.5, self.flash))
        if self.msg_t > 0:
            self.msg_t -= dt
            if self.msg_t <= 0:
                self.msg_txt.setText("")
        if self.state != "play":
            self.boss_root.hide()
            if self.backdrop and not self.active and self.state in ("menu", "mode", "settings", "skin"):
                self.orbit(dt)
            if self.hud_dirty and self.active:
                self.refresh_hud()
            return task.cont
        win = self.win
        mcx, mcy = win.get_x_size() // 2, win.get_y_size() // 2
        md = win.get_pointer(0)
        if self.skip > 0:
            self.skip -= 1
        else:
            s = CFG["sens"]
            self.heading -= (md.get_x() - mcx) * s
            self.pitch = max(-89.0, min(89.0, self.pitch - (md.get_y() - mcy) * s))
        win.move_pointer(0, mcx, mcy)

        self.update_sky(dt)
        self.eat_cd -= dt
        mw = self.mouseWatcherNode
        down = lambda c: mw.is_button_down(self.keys[c])
        fl = math.floor
        h = math.radians(self.heading)
        fx, fy = -math.sin(h), math.cos(h)
        rx, ry = math.cos(h), math.sin(h)
        mx = my = 0.0
        if down("w"): mx += fx; my += fy
        if down("s"): mx -= fx; my -= fy
        if down("d"): mx += rx; my += ry
        if down("a"): mx -= rx; my -= ry
        ln = math.hypot(mx, my)
        shift = mw.is_button_down(KeyboardButton.shift())
        space = mw.is_button_down(KeyboardButton.space())
        sp_edge = space and not self.space_prev
        self.space_prev = space

        # ortam: lav / su / ruh kumu
        ix, iy = fl(self.px), fl(self.py)
        feet_b = get_block(ix, iy, fl(self.pz + 0.2))
        body_b = get_block(ix, iy, fl(self.pz + 1.0))
        head_in = get_block(ix, iy, fl(self.pz + EYE)) == WATER
        in_lava = feet_b == LAVA or body_b == LAVA
        in_water = feet_b == WATER or body_b == WATER
        under = get_block(ix, iy, fl(self.pz - 0.1))

        # elitra ile suzulme
        ch = self.inv[ARM_SLOT0 + 1]
        has_ely = ch is not None and ch[0] == ELYTRA and self.vehicle is None
        started = False
        if self.gliding and (in_lava or in_water or self.flying or not has_ely):
            self.gliding = False
        elif (not self.gliding) and sp_edge and has_ely and not self.on_ground and not in_lava \
                and not in_water and not self.flying:
            self.gliding = True
            self.glide_v = 8.0
            started = True

        if self.flying:
            speed = 9.0
        else:
            speed = 6.0 if shift else 4.3
        speed *= 1.0 + self.perks["speed"]
        if in_lava:
            speed *= 0.4
        elif in_water:
            speed *= 0.6
        elif under == SOULSAND:
            speed *= 0.6
        if ln > 0:
            mx = mx / ln * speed * dt
            my = my / ln * speed * dt
        moved = ln > 0
        mx += self.pkx * dt; my += self.pky * dt
        k = max(0.0, 1 - 6 * dt)
        self.pkx *= k; self.pky *= k

        if self.vehicle is not None:
            self.vehicle_step(dt)
        elif self.gliding:
            self.glide_step(dt, sp_edge and not started)
            self.on_ground = False
        else:
            if mx and not solid_box(self.px + mx, self.py, self.pz):
                self.px += mx
            if my and not solid_box(self.px, self.py + my, self.pz):
                self.py += my

            if self.flying:
                vy = (7.0 if space else 0.0) - (7.0 if shift else 0.0)
                nz = self.pz + vy * dt
                if vy and not solid_box(self.px, self.py, nz):
                    self.pz = nz
                self.vz = 0.0
                self.fall_top = self.pz
            else:
                if in_lava or in_water:
                    if space:
                        self.vz = min(self.vz + 20.0 * dt, 3.5)
                    else:
                        self.vz = max(self.vz - 10.0 * dt, -2.5)
                    self.fall_top = self.pz
                    if in_lava:
                        self.lava_t -= dt
                        if self.lava_t <= 0:
                            self.lava_t = 0.5
                            if not self.perks["lava"]:
                                self.hurt_player(4)
                else:
                    if space and self.on_ground:
                        self.vz = 8.0
                    self.vz = max(self.vz - DIM_GRAV[DIM] * dt, -50.0)
                nz = self.pz + self.vz * dt
                if solid_box(self.px, self.py, nz):
                    if self.vz < 0:
                        dmg = (self.fall_top - self.pz) * (DIM_GRAV[DIM] / 25.0)
                        if dmg > 3.2 and self.mode == "survival" and not self.perks["nofall"]:
                            self.hurt_player(int(dmg - 3))
                        self.fall_top = self.pz
                        self.on_ground = True
                    self.vz = 0.0
                else:
                    self.pz = nz
                    self.on_ground = False
                    self.fall_top = max(self.fall_top, self.pz)
        if self.pz < -10:
            self.px, self.py, self.pz = self.respawn_pos()
            self.vz = 0.0; self.fall_top = self.pz
            self.gliding = False
            if DIM in (3, 4):
                self.hurt_player(6)
        if self.state != "play":
            return task.cont

        # su alti: hava, bogulma, gorunum
        suffocate = DIM in NO_AIR and not self.has_helmet()
        if head_in or suffocate:
            self.air = max(0.0, self.air - dt)
            if self.air <= 0:
                self.drown_t -= dt
                if self.drown_t <= 0:
                    self.drown_t = 1.0
                    self.hurt_player(2)
        else:
            self.air = min(10.0, self.air + dt * 5.0)
        if head_in or suffocate or self.air < 10.0:
            self.air_txt.setText("Hava: %d" % int(math.ceil(self.air)))
        else:
            self.air_txt.setText("")
        if head_in != self.under:
            self.set_underwater(head_in)

        if self.vehicle is None:
            self.interact(dt)
        if self.state != "play":
            return task.cont
        if self.vehicle is None:
            self.check_portals(dt)
        if self.state != "play":
            return task.cont

        # aclik ve can yenilenmesi
        if self.mode == "survival":
            drain = 0.012 + (0.05 if (shift and moved) else 0.0)
            self.food = max(0.0, self.food - drain * dt)
            fi = int(math.ceil(self.food))
            if fi != self.food_i:
                self.food_i = fi
                self.hud_dirty = True
            if self.food <= 0:
                self.starve_t -= dt
                if self.starve_t <= 0:
                    self.starve_t = 4.0
                    if self.hp > 1:
                        self.hurt_player(1)
            if 0 < self.hp < 20 and self.food >= 14:
                self.regen_t -= dt
                if self.regen_t <= -max(1.0, 4.0 - 0.5 * self.perks["regen"]):
                    self.regen_t = 0.0
                    self.hp += 1
                    self.food = max(0.0, self.food - 0.5)
                    self.hud_dirty = True

        # mobler
        self.spawn_t -= dt
        if self.spawn_t <= 0:
            self.spawn_t = 1.5
            self.spawn_mob()
        night = self.is_night()
        drg = None
        for m in self.mobs[:]:
            m.update(dt)
            if m.kind in ("zombie", "skeleton") and DIM == 0 and not night:
                m.hp -= 3.0 * dt
                m.node.set_color_scale(1, 0.6, 0.3, 1)
            if m.kind == "dragon":
                drg = m
            if m.hp <= 0:
                if m.kind == "dragon":
                    self.dragon_defeated()
                    drg = None
                self.mob_drop(m)
                m.remove()
                self.mobs.remove(m)
            elif m.kind != "dragon" and (m.z < -10 or math.hypot(m.x - self.px, m.y - self.py) > 60):
                m.remove()
                self.mobs.remove(m)
        if drg is not None:
            self.boss_root.show()
            frac = max(0.0, drg.hp / drg.maxhp)
            self.boss_fill["frameSize"] = (-0.6, -0.6 + 1.2 * frac, -0.016, 0.016)
        else:
            self.boss_root.hide()

        # oklar ve parcaciklar
        for a in self.projs[:]:
            if not a.update(dt):
                a.remove()
                self.projs.remove(a)
        for p in self.fx[:]:
            if not p.update(dt):
                p.remove()
                self.fx.remove(p)

        # yerdeki esyalar
        pzc = self.pz + 0.6
        for e in self.items[:]:
            e.update(dt)
            if e.age > 0.8 and (e.x - self.px) ** 2 + (e.y - self.py) ** 2 + (e.z - pzc) ** 2 < 2.2:
                if self.pick_up(e.item):
                    e.remove()
                    self.items.remove(e)
                    self.hud_dirty = True
            elif e.age > 300 or e.z < -20:
                e.remove()
                self.items.remove(e)

        # chunk akisi
        pc = (fl(self.px) >> 4, fl(self.py) >> 4)
        if pc != self.pc:
            self.pc = pc
            self.refresh_queue(*pc)
        t0 = time.perf_counter()
        while self.queue:
            kq = self.queue.pop()
            if kq not in NODES:
                NODES[kq] = build_mesh(*kq)
            if time.perf_counter() - t0 > 0.004:
                break

        # kamera, el ve vucut
        ex, ey, ez = self.px, self.py, self.pz + EYE
        if self.vehicle is not None:
            ez += 1.2
        if self.tp or self.vehicle is not None:
            lx, ly, lz = self.look_vec()
            t = 0.3
            while t < self.cam_dist:
                b = get_block(fl(ex - lx * t), fl(ey - ly * t), fl(ez - lz * t))
                if b and b not in FLUIDS:
                    break
                t += 0.2
            dist = max(0.6, min(self.cam_dist, t - 0.3))
            self.camera.set_pos(ex - lx * dist, ey - ly * dist, ez - lz * dist)
        else:
            self.camera.set_pos(ex, ey, ez)
        self.camera.set_hpr(self.heading, self.pitch, 0)
        if self.tp:
            self.body.set_pos(self.px, self.py, self.pz)
            self.body.set_hpr(self.heading, -80 if self.gliding else 0, 0)
            self.bparts["head"].set_p(self.pitch)
            if moved:
                self.walk_phase += dt * 9
            sw = math.sin(self.walk_phase) * 35 if moved else 0.0
            self.bparts["legL"].set_p(sw); self.bparts["legR"].set_p(-sw)
            self.bparts["armL"].set_p(-sw); self.bparts["armR"].set_p(sw)
        else:
            self.hand.set_p(-math.sin(math.pi * (1 - self.swing)) * 35 if self.swing > 0 else 0)

        hit, _, _ = self.raycast()
        if hit:
            self.hl.set_pos(*hit)
            self.hl.show()
        else:
            self.hl.hide()
        if self.hud_dirty:
            self.refresh_hud()
        return task.cont

    # ------------------------------------------------------------ karakter / skin
    def skin_colors(self):
        sk = CFG["skin"]
        return dict(skin=SKIN_TONES[sk["skin"] % len(SKIN_TONES)],
                    shirt=SHIRT_COLORS[sk["shirt"] % len(SHIRT_COLORS)],
                    pants=PANTS_COLORS[sk["pants"] % len(PANTS_COLORS)],
                    hair=HAIR_COLORS[sk["hair"] % len(HAIR_COLORS)])

    def apply_skin(self):
        """Secili skin renklerini 3. sahis vucuduna ve 1. sahis koluna uygular."""
        c = self.skin_colors()
        if self.body is not None:
            self.body.remove_node()
        self.body, self.bparts = make_humanoid(c["skin"], c["shirt"], c["pants"], c["hair"])
        self.body.reparent_to(self.render)
        self.armor_sig = None
        if self.arm is not None:
            self.arm.remove_node()
        self.arm = self.hand.attach_new_node("arm")
        self.arm.set_hpr(10, 70, 0)
        _attach(self.arm, make_box(0.16, 0.16, 0.38, -0.38, c["shirt"]))
        _attach(self.arm, make_box(0.17, 0.17, 0.17, -0.55, c["skin"]))
        if self.held_id > 0:
            self.arm.hide()
        self.apply_view()
        self.hud_dirty = True

    def build_skin_ui(self):
        self.p_skin = self.panel((0.04, 0.06, 0.10, 0.92))
        OnscreenText(parent=self.p_skin, text="Karakter / Skin", pos=(0, 0.85), scale=0.11,
                     fg=(1, 0.85, 0.3, 1), shadow=(0, 0, 0, 1))
        # canli onizleme: renkli dikdortgenlerden 2B figur
        fig = self.p_skin.attach_new_node("fig")
        fig.set_pos(-0.95, 0, 0.18)
        self.sk_prev = {}

        def box(name, x0, x1, z0, z1):
            self.sk_prev[name] = DirectFrame(parent=fig, frameColor=(1, 1, 1, 1),
                                             frameSize=(x0, x1, z0, z1))
        box("legs", -0.13, 0.13, -0.50, -0.10)
        box("torso", -0.14, 0.14, -0.10, 0.28)
        box("armL", -0.27, -0.15, 0.02, 0.28)
        box("armR", 0.15, 0.27, 0.02, 0.28)
        box("handL", -0.27, -0.15, -0.10, 0.02)
        box("handR", 0.15, 0.27, -0.10, 0.02)
        box("head", -0.12, 0.12, 0.28, 0.52)
        box("hair", -0.13, 0.13, 0.46, 0.56)
        for ex in (-0.07, 0.03):
            DirectFrame(parent=fig, frameColor=(0.05, 0.05, 0.08, 1),
                        frameSize=(ex, ex + 0.04, 0.38, 0.43))
        rows = (("Cilt", "skin"), ("Gomlek", "shirt"), ("Pantolon", "pants"), ("Sac", "hair"))
        self.sk_sw = {}
        for i, (name, part) in enumerate(rows):
            z = 0.58 - i * 0.15
            OnscreenText(parent=self.p_skin, text=name, pos=(-0.30, z - 0.02), scale=0.06, fg=WHITE,
                         align=TextNode.ALeft, shadow=(0, 0, 0, 1))
            self.btn(self.p_skin, "<", 0.30, z - 0.025, self.skin_step, [part, -1], w=1.2)
            self.sk_sw[part] = DirectFrame(parent=self.p_skin, frameColor=(1, 1, 1, 1),
                                           frameSize=(-0.07, 0.07, -0.05, 0.05), pos=(0.52, 0, z))
            self.btn(self.p_skin, ">", 0.74, z - 0.025, self.skin_step, [part, 1], w=1.2)
        OnscreenText(parent=self.p_skin, text="Hazir skinler", pos=(0.20, -0.08), scale=0.05,
                     fg=(0.8, 0.8, 0.8, 1))
        for i, pr in enumerate(SKIN_PRESETS):
            x = -0.20 + (i % 3) * 0.40
            z = -0.20 - (i // 3) * 0.14
            self.btn(self.p_skin, pr[0], x + 0.20, z, self.skin_preset, [i], w=3.2, scale=0.05)
        self.btn(self.p_skin, "Geri", 0, -0.62, self.close_skin)
        self.refresh_skin()

    def refresh_skin(self):
        c = self.skin_colors()
        P = self.sk_prev

        def setc(k, col):
            P[k]["frameColor"] = (col[0], col[1], col[2], 1)
        setc("legs", c["pants"]); setc("torso", c["shirt"])
        setc("armL", c["shirt"]); setc("armR", c["shirt"])
        setc("handL", c["skin"]); setc("handR", c["skin"]); setc("head", c["skin"])
        if c["hair"] is None:
            P["hair"].hide()
        else:
            P["hair"].show(); setc("hair", c["hair"])
        for part, fr in self.sk_sw.items():
            col = c[part]
            fr["frameColor"] = (col[0], col[1], col[2], 1) if col else (0.3, 0.3, 0.3, 1)

    def skin_step(self, part, d):
        CFG["skin"][part] = (CFG["skin"][part] + d) % len(SKIN_PALS[part])
        self.apply_skin()
        self.refresh_skin()
        save_settings()

    def skin_preset(self, i):
        _, a, b, c_, d_ = SKIN_PRESETS[i]
        CFG["skin"].update(skin=a, shirt=b, pants=c_, hair=d_)
        self.apply_skin()
        self.refresh_skin()
        save_settings()

    def open_skin(self, frm):
        self.prev = frm
        self.set_state("skin")

    def close_skin(self):
        self.set_state(self.prev)

    def has_helmet(self):
        h = self.inv[ARM_SLOT0]
        return h is not None and h[0] == SPACE_HELMET

    def spawn_fish(self):
        if sum(1 for m in self.mobs if m.kind == "fish") >= 8:
            return False
        ang = random.uniform(0, 6.283)
        r = random.uniform(6, 26)
        x = int(math.floor(self.px + math.cos(ang) * r))
        y = int(math.floor(self.py + math.sin(ang) * r))
        key = (x >> 4, y >> 4)
        get_data(*key)
        w = OCC[key][256 + (((x & 15) << 4) | (y & 15))]
        if not w:
            return False
        zs = [z for z in range(1, H - 1) if (w >> z) & 1 and (w >> (z + 1)) & 1 and (w >> (z - 1)) & 1]
        if not zs:
            return False
        self.mobs.append(Fish(self, x + 0.5, y + 0.5, random.choice(zs) + 0.5))
        return True

    # ------------------------------------------------------------ araclar ve uzay mekigi
    def clear_vehicles(self):
        for d in DIMS:
            for v in d.vehicles:
                v.remove()
            del d.vehicles[:]

    def pick_vehicle(self, maxd):
        o = (self.px, self.py, self.pz + EYE)
        d = self.look_vec()
        best = None; bt = maxd
        for m in DIMS[DIM].vehicles:
            lo = (m.x - m.hw, m.y - m.hw, m.z)
            hi = (m.x + m.hw, m.y + m.hw, m.z + m.ph)
            t0, t1 = 0.0, bt
            ok = True
            for i in range(3):
                if abs(d[i]) < 1e-9:
                    if o[i] < lo[i] or o[i] > hi[i]:
                        ok = False; break
                else:
                    a = (lo[i] - o[i]) / d[i]; b = (hi[i] - o[i]) / d[i]
                    if a > b: a, b = b, a
                    t0 = max(t0, a); t1 = min(t1, b)
                    if t0 > t1:
                        ok = False; break
            if ok and t0 < bt:
                best = m; bt = t0
        return best

    def place_vehicle(self, it):
        hit, prev, _ = self.raycast()
        if not hit:
            return True
        kind = {CAR_I: "car", PLANE_I: "plane", SHUTTLE_I: "shuttle"}[it[0]]
        hw, ph = {"car": (1.1, 1.5), "plane": (1.2, 1.6), "shuttle": (1.4, 9.0)}[kind]
        x, y, z = prev[0] + 0.5, prev[1] + 0.5, float(prev[2])
        if solid_box(x, y, z, hw, ph):
            self.msg("Buraya sigmiyor", 2.0)
            return True
        DIMS[DIM].vehicles.append(Vehicle(self, kind, x, y, z, self.heading))
        self.place_cd = 0.5
        if self.mode == "survival":
            it[1] -= 1
            if it[1] <= 0:
                self.inv[self.sel] = None
            self.hud_dirty = True
        return True

    def enter_vehicle(self, v):
        if v.kind == "shuttle":
            self.shuttle_ref = v
            self.refresh_shuttle()
            self.set_state("shuttle")
            return
        self.vehicle = v
        v.speed = 0.0; v.thr = 0.0
        self.gliding = False; self.flying = False
        self.cam_dist = 8.0 if v.kind == "car" else 11.0
        if v.kind == "plane":
            self.heading = v.h; self.pitch = 0.0
        self.body.hide(); self.hand.hide(); self.hl.hide()
        self.msg("X: aractan in | W/S gaz | " + ("A/D direksiyon" if v.kind == "car" else "fareyle yon ver"), 5.0)

    def exit_vehicle(self):
        v = self.vehicle
        if v is None:
            return
        self.vehicle = None
        self.launch = None
        self.cam_dist = 4.0
        h = math.radians(v.h)
        rx, ry = math.cos(h), math.sin(h)
        placed = False
        for off in (2.2, -2.2, 3.2, -3.2):
            nx, ny = v.x + rx * off, v.y + ry * off
            for dz in (0.0, 1.0, 2.0):
                if not solid_box(nx, ny, v.z + dz):
                    self.px, self.py, self.pz = nx, ny, v.z + dz
                    placed = True
                    break
            if placed:
                break
        if not placed:
            self.px, self.py, self.pz = v.x, v.y, v.z + v.ph + 0.5
        self.vz = 0.0; self.fall_top = self.pz
        self.apply_view()

    def on_x(self):
        if self.state == "play" and self.vehicle is not None and not self.launch:
            self.exit_vehicle()

    def crash_vehicle(self, v):
        self.add_burst(v.x, v.y, v.z + 1.0, ((1.0, 0.6, 0.1), (0.4, 0.4, 0.4), (0.9, 0.9, 0.9)), 40, 8.0, 1.1)
        self.exit_vehicle()
        if v in DIMS[DIM].vehicles:
            DIMS[DIM].vehicles.remove(v)
        v.remove()
        self.msg("Kaza!", 2.5)
        self.hurt_player(8)

    def vehicle_step(self, dt):
        v = self.vehicle
        mw = self.mouseWatcherNode
        down = lambda c: mw.is_button_down(self.keys[c])
        fwd = 1.0 if down("w") else (-1.0 if down("s") else 0.0)
        steer = (1.0 if down("a") else 0.0) - (1.0 if down("d") else 0.0)
        g = DIM_GRAV[DIM]
        if self.launch:
            self.launch_step(dt)
        elif v.kind == "car":
            self.car_step(v, dt, fwd, steer, g)
        elif v.kind == "plane":
            self.plane_step(v, dt, fwd, g)
        if self.vehicle is not v:            # kaza / inis: arac artik oyuncunun degil
            return
        self.px, self.py, self.pz = v.x, v.y, v.z
        self.vz = 0.0; self.fall_top = self.pz; self.on_ground = True
        v.sync()

    def car_step(self, v, dt, fwd, steer, g):
        fl = math.floor
        if fwd > 0:
            v.speed = min(16.0, v.speed + 12.0 * dt)
        elif fwd < 0:
            v.speed = max(-6.0, v.speed - 16.0 * dt)
        else:
            v.speed *= max(0.0, 1.0 - 1.5 * dt)
        if get_block(fl(v.x), fl(v.y), fl(v.z + 0.3)) == WATER:
            v.speed *= max(0.0, 1.0 - 3.0 * dt)
        v.h += steer * 70.0 * dt * min(1.0, abs(v.speed) / 5.0) * (1.0 if v.speed >= 0 else -1.0)
        h = math.radians(v.h)
        dx = -math.sin(h) * v.speed * dt
        dy = math.cos(h) * v.speed * dt
        if not solid_box(v.x + dx, v.y, v.z, v.hw, v.ph):
            v.x += dx
        elif not solid_box(v.x + dx, v.y, v.z + 1.01, v.hw, v.ph):
            v.x += dx; v.z += 1.01
        else:
            v.speed *= 0.3
        if not solid_box(v.x, v.y + dy, v.z, v.hw, v.ph):
            v.y += dy
        elif not solid_box(v.x, v.y + dy, v.z + 1.01, v.hw, v.ph):
            v.y += dy; v.z += 1.01
        else:
            v.speed *= 0.3
        v.vz = max(v.vz - g * dt, -40.0)
        nz = v.z + v.vz * dt
        if solid_box(v.x, v.y, nz, v.hw, v.ph):
            v.vz = 0.0
        else:
            v.z = nz
        self.heading = v.h
        self.pitch = max(-5.0, min(50.0, self.pitch))

    def plane_step(self, v, dt, fwd, g):
        if fwd > 0:
            v.thr = min(1.0, v.thr + 0.6 * dt)
        elif fwd < 0:
            v.thr = max(0.0, v.thr - 0.8 * dt)
        v.speed += (v.thr * 32.0 - v.speed) * min(1.0, 0.8 * dt)
        self.pitch = max(-70.0, min(70.0, self.pitch))
        v.h = self.heading
        v.pitch = self.pitch
        lx, ly, lz = self.look_vec()
        s = v.speed
        grounded = solid_box(v.x, v.y, v.z - 0.1, v.hw, v.ph)
        sink = 0.0 if grounded else max(0.0, 9.0 - s) * 1.3
        vx, vy, vz = lx * s, ly * s, lz * s - sink
        crash = False
        nx = v.x + vx * dt
        if solid_box(nx, v.y, v.z, v.hw, v.ph):
            crash = crash or s > 12.0
        else:
            v.x = nx
        ny = v.y + vy * dt
        if solid_box(v.x, ny, v.z, v.hw, v.ph):
            crash = crash or s > 12.0
        else:
            v.y = ny
        nz = v.z + vz * dt
        if solid_box(v.x, v.y, nz, v.hw, v.ph):
            if vz < -8.0 or (vz < -3.0 and s > 24.0):
                crash = True
        else:
            v.z = nz
        if v.prop is not None:
            v.prop.set_r(v.prop.get_r() + (200.0 + s * 40.0) * dt)
        if crash:
            self.crash_vehicle(v)

    def build_shuttle_ui(self):
        self.p_shuttle = self.panel((0, 0, 0, 0.6))
        OnscreenText(parent=self.p_shuttle, text="Uzay Mekigi - Rota", pos=(0, 0.7), scale=0.09,
                     fg=(1, 0.85, 0.3, 1), shadow=(0, 0, 0, 1))
        self.shuttle_btns = {}
        for i, dest in enumerate((0, 5, 6)):
            self.shuttle_btns[dest] = self.btn(self.p_shuttle, DIM_NAME[dest], 0, 0.40 - i * 0.16,
                                               self.launch_shuttle, [dest], w=8, scale=0.065)
        self.shuttle_txt = OnscreenText(parent=self.p_shuttle, text="", pos=(0, -0.20), scale=0.05,
                                        fg=(0.6, 1, 0.6, 1), shadow=(0, 0, 0, 1))
        self.btn(self.p_shuttle, "Kapat", 0, -0.55, self.set_state, ["play"])

    def refresh_shuttle(self):
        for dest, b in self.shuttle_btns.items():
            if dest == DIM:
                b.hide()
            else:
                b.show()
                b["text"] = "%s  (Roket Yakiti x1)" % DIM_NAME[dest]
        self.shuttle_txt.setText("Roket Yakiti: %d   |   Havasiz yerlerde Uzay Kaski tak" % self.have(ROCKET_FUEL))

    def launch_shuttle(self, dest):
        v = self.shuttle_ref
        if v is None:
            return
        if self.mode == "survival":
            if self.have(ROCKET_FUEL) < 1:
                self.shuttle_txt.setText("Roket yakiti gerekli (uretim: komur + barut)")
                return
            self.remove_items(ROCKET_FUEL, 1)
        self.vehicle = v
        self.launch = dict(t=0.0, dest=dest)
        self.cam_dist = 14.0
        self.body.hide(); self.hand.hide(); self.hl.hide()
        self.set_state("play")
        self.msg("Kalkis!", 2.0)

    def launch_step(self, dt):
        L = self.launch
        v = self.vehicle
        L["t"] += dt
        v.z += (2.0 + 9.0 * L["t"]) * dt
        for _ in range(3):
            self.fx.append(Particle(self, v.x + random.uniform(-0.6, 0.6), v.y + random.uniform(-0.6, 0.6),
                                    v.z, random.uniform(-1, 1), random.uniform(-1, 1),
                                    -random.uniform(6, 11),
                                    random.choice(((1.0, 0.6, 0.1), (1.0, 0.9, 0.3), (0.9, 0.9, 0.9))), 0.6))
        while len(self.fx) > 140:
            self.fx.pop(0).remove()
        if L["t"] >= 4.5:
            self.arrive(L["dest"])

    def arrive(self, dest):
        v = self.vehicle
        if v in DIMS[DIM].vehicles:
            DIMS[DIM].vehicles.remove(v)
        self.launch = None
        self.vehicle = None
        self.cam_dist = 4.0
        self.enter_dim(dest)
        if dest == 0:
            x, y = int(self.home[0]) + 6, int(self.home[1])
        else:
            x, y = 0, 0
        z = surface_z(x, y)
        dirty = set()
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                for zz in range(z + 1, z + 12):
                    if get_block(x + dx, y + dy, zz):
                        set_block(x + dx, y + dy, zz, 0, True, dirty)
                if abs(dx) <= 3 and abs(dy) <= 3:
                    set_block(x + dx, y + dy, z, IRON_B, True, dirty)
        for k in dirty:
            rebuild(k)
        v.node.reparent_to(self.vnodes[dest])
        v.x, v.y, v.z, v.h, v.pitch, v.speed = x + 0.5, y + 0.5, z + 1.0, 0.0, 0.0, 0.0
        DIMS[dest].vehicles.append(v)
        v.sync()
        self.px, self.py, self.pz = x + 3.5, y + 0.5, z + 1.0
        self.vz = 0.0; self.fall_top = self.pz
        self.prebuild(2)
        self.apply_view()
        warn = ""
        if dest in NO_AIR and not self.has_helmet():
            warn = "  HAVA YOK! Uzay Kaski tak (E)"
        self.msg(DIM_NAME[dest] + " - inis tamam" + warn, 6.0)

    # ------------------------------------------------------------ shader ve gokyuzu
    def set_fog(self, col, a, b):
        self.fog.set_color(*col)
        self.fog.set_linear_range(a, b)
        self.fog_col = tuple(col); self.fog_a = a; self.fog_b = b
        self.push_fog_inputs()

    def push_fog_inputs(self):
        if self.shader_ok:
            r = self.render
            r.set_shader_input("fogCol", Vec3(*self.fog_col))
            r.set_shader_input("fogRange", Vec2(self.fog_a, self.fog_b))
            r.set_shader_input("skyCol", Vec3(*self.fog_col))

    def init_shaders(self):
        self.shader_ok = False
        self.post_quad = None
        self.world_sh = self.water_sh = self.post_sh = None
        try:
            gsg = self.win.get_gsg()
            sup = getattr(gsg, "get_supports_glsl", None)
            if gsg is not None and (sup is None or sup()):
                self.world_sh = Shader.make(Shader.SL_GLSL, WORLD_VS, WORLD_FS)
                self.water_sh = Shader.make(Shader.SL_GLSL, WORLD_VS, WATER_FS)
                self.post_sh = Shader.make(Shader.SL_GLSL, POST_VS, POST_FS)
                self.shader_ok = all(sh is not None and not sh.get_error_flag()
                                     for sh in (self.world_sh, self.water_sh, self.post_sh))
        except Exception:
            self.shader_ok = False
        if self.shader_ok:
            self.render.set_shader_input("nrm", NATLAS)
        self.shader_btn["text"] = "Shader: " + ("Kapali", "Normal", "Yuksek")[CFG.get("shader", 1)] \
            + ("" if self.shader_ok else " (desteklenmiyor)")
        self.apply_shader_mode()

    def apply_shader_mode(self):
        global WATER_SHADER
        mode = CFG.get("shader", 1)
        on = self.shader_ok and mode >= 1
        for d in DIMS:
            if on:
                d.root.set_shader(self.world_sh)
            else:
                d.root.clear_shader()
            for n in d.root.find_all_matches("**/water"):
                if on:
                    n.set_shader(self.water_sh)
                else:
                    n.clear_shader()
        WATER_SHADER = self.water_sh if on else None
        if self.fm is not None:
            try:
                self.fm.cleanup()
            except Exception:
                pass
            self.fm = None
            self.post_quad = None
        if on and mode >= 2 and FilterManager is not None:
            try:
                self.post_tex = Texture()
                self.fm = FilterManager(self.win, self.cam)
                quad = self.fm.renderSceneInto(colortex=self.post_tex)
                quad.set_shader(self.post_sh)
                quad.set_shader_input("tex", self.post_tex)
                self.post_quad = quad
            except Exception:
                self.fm = None
                self.post_quad = None
        self.update_shader(0.0)
        self.push_fog_inputs()

    def post_inputs(self):
        """Render dokusu 2'nin katina doldurulduysa (padding) kullanilan bolgeyi hesaplar."""
        wx, wy = max(1, int(self.win.get_x_size())), max(1, int(self.win.get_y_size()))
        try:
            tx = max(1, int(self.post_tex.get_x_size())); ty = max(1, int(self.post_tex.get_y_size()))
            px = int(self.post_tex.get_pad_x_size()); py = int(self.post_tex.get_pad_y_size())
        except Exception:
            tx, ty, px, py = wx, wy, 0, 0
        sx = (tx - px) / float(tx)
        sy = (ty - py) / float(ty)
        if px == 0 and tx > wx:
            sx = wx / float(tx)
        if py == 0 and ty > wy:
            sy = wy / float(ty)
        return Vec2(max(0.01, min(1.0, sx)), max(0.01, min(1.0, sy))), Vec2(1.0 / tx, 1.0 / ty)

    def cycle_shader(self):
        CFG["shader"] = (CFG.get("shader", 1) + 1) % 3
        self.apply_shader_mode()
        self.shader_btn["text"] = "Shader: " + ("Kapali", "Normal", "Yuksek")[CFG["shader"]] \
            + ("" if self.shader_ok else " (desteklenmiyor)")
        save_settings()

    def light_params(self, d):
        if d == 0:
            tod = 0.2 if self.backdrop else self.tod
            n = night_factor(tod)
            a = tod * 6.28318
            el = math.sin(a)
            if el >= 0:
                v = (math.cos(a) * 0.8, 0.3, max(el, 0.12))
            else:
                v = (-math.cos(a) * 0.8, -0.3, max(-el, 0.25))
            ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
            L = (v[0] / ln, v[1] / ln, v[2] / ln)
            sc = _mix((1.0, 0.95, 0.85), (0.30, 0.40, 0.65), n)
            sc = tuple(c * (1.0 - 0.45 * n) for c in sc)
            warm = 4.0 * n * (1.0 - n)
            if warm > 0:
                sc = _mix(sc, (1.0, 0.55, 0.30), min(1.0, warm * 0.7))
            return L, sc, _mix((0.50, 0.56, 0.66), (0.14, 0.17, 0.28), n), n
        tbl = {1: ((0.2, 0.1, 1.0), (1.0, 0.45, 0.20), (0.55, 0.28, 0.22)),
               2: ((0.5, 0.3, 0.8), (1.0, 0.60, 0.80), (0.42, 0.32, 0.48)),
               3: ((0.3, 0.2, 0.9), (0.60, 0.50, 1.00), (0.28, 0.28, 0.42)),
               4: ((0.3, 0.2, 0.9), (0.55, 0.50, 0.95), (0.30, 0.26, 0.45)),
               5: ((0.7, 0.2, 0.65), (1.0, 1.0, 1.0), (0.10, 0.10, 0.13)),
               6: ((0.3, 0.4, 0.8), (0.85, 0.92, 1.0), (0.40, 0.50, 0.70))}
        L, sc, amb = tbl[d]
        ln = math.sqrt(L[0] * L[0] + L[1] * L[1] + L[2] * L[2])
        return (L[0] / ln, L[1] / ln, L[2] / ln), sc, amb, 0.0

    def update_shader(self, dt):
        self.shader_t += dt
        if not self.shader_ok or CFG.get("shader", 1) < 1:
            return
        d = 0 if self.backdrop else DIM
        L, sc, amb, nf = self.light_params(d)
        r = self.render
        r.set_shader_input("time", float(self.shader_t))
        r.set_shader_input("sunDir", Vec3(*L))
        r.set_shader_input("sunCol", Vec3(*sc))
        r.set_shader_input("ambCol", Vec3(*amb))
        r.set_shader_input("nightF", float(nf))
        cp = self.camera.get_pos(self.render)
        r.set_shader_input("camPos", Vec3(cp[0], cp[1], cp[2]))
        if self.post_quad is not None:
            sc, tx = self.post_inputs()
            self.post_quad.set_shader_input("uvScale", sc)
            self.post_quad.set_shader_input("texel", tx)

    def build_sky_objects(self):
        """Yildizlar, gunes, ay, dunya ve Sirius A (kamerayi izleyen gokyuzu)."""
        self.sky_root = self.render.attach_new_node("skyobj")
        self.sky_root.set_light_off()
        self.sky_root.set_shader_off()
        self.sky_root.set_fog_off()
        self.sky_root.set_bin("background", 5)
        self.sky_root.set_depth_write(False)
        self.sky_root.set_depth_test(False)
        self.sky_root.set_transparency(True)
        n = 260
        vd = GeomVertexData("stars", GeomVertexFormat.get_v3c4(), Geom.UH_static)
        vd.set_num_rows(n)
        vw = GeomVertexWriter(vd, "vertex"); cw = GeomVertexWriter(vd, "color")
        prim = GeomPoints(Geom.UH_static)
        rnd = random.Random(12345)
        for i in range(n):
            a = rnd.uniform(0, 6.283)
            e = rnd.uniform(-0.05, 1.0)
            r = math.sqrt(max(0.0, 1 - e * e))
            vw.add_data3(math.cos(a) * r, math.sin(a) * r, e)
            b = rnd.uniform(0.5, 1.0)
            cw.add_data4(b, b, min(1.0, b + 0.1), 1.0)
            prim.add_vertex(i)
        geom = Geom(vd)
        geom.add_primitive(prim)
        gn = GeomNode("stars")
        gn.add_geom(geom)
        self.stars = self.sky_root.attach_new_node(gn)
        self.stars.set_render_mode_thickness(2)
        self.disc = {}
        for k in ("sun", "moon", "earth", "sirius"):
            cm = CardMaker(k)
            cm.set_frame(-1, 1, -1, 1)
            nd = self.sky_root.attach_new_node(cm.generate())
            nd.set_texture(make_disc_tex(k))
            nd.set_billboard_point_eye()
            nd.set_two_sided(True)
            nd.hide()
            self.disc[k] = nd

    def update_sky_objects(self):
        d = 0 if self.backdrop else DIM
        cp = self.camera.get_pos(self.render)
        far = self.camLens.get_far() * 0.85
        self.sky_root.set_pos(cp)
        for nd in self.disc.values():
            nd.hide()

        def put(name, v, size):
            ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
            nd = self.disc[name]
            nd.set_pos(v[0] / ln * far, v[1] / ln * far, v[2] / ln * far)
            nd.set_scale(far * size)
            nd.show()
        stars_a = 0.0
        if d == 0:
            tod = 0.2 if self.backdrop else self.tod
            n = night_factor(tod)
            stars_a = n
            a = tod * 6.28318
            sv = (math.cos(a) * 0.8, 0.3, math.sin(a))
            if sv[2] > -0.12:
                put("sun", sv, 0.07)
            if sv[2] < 0.12:
                put("moon", (-sv[0], -sv[1], -sv[2]), 0.05)
        elif d in (3, 5, 6):
            stars_a = 1.0
        if d == 5:
            put("earth", (0.4, 0.6, 0.55), 0.12)
        if d == 6:
            put("sirius", (0.5, -0.4, 0.6), 0.16)
        if stars_a > 0.02:
            self.stars.show()
            self.stars.set_scale(far)
            self.stars.set_color_scale(1, 1, 1, stars_a)
        else:
            self.stars.hide()

    # ------------------------------------------------------------ durumlar
    def set_state(self, s):
        self.state = s
        panels = {"menu": self.p_main, "mode": self.p_mode, "settings": self.p_set,
                  "pause": self.p_pause, "dead": self.p_dead, "inv": self.p_inv,
                  "loading": self.p_load, "trade": self.p_trade, "skin": self.p_skin,
                  "shuttle": self.p_shuttle}
        for k, p in panels.items():
            if k == s: p.show()
            else: p.hide()
        show_hud = self.active and s in ("play", "pause", "inv", "dead", "trade", "shuttle")
        for w in self.hud_nodes:
            if show_hud: w.show()
            else: w.hide()
        menuish = s in ("menu", "mode") or (s in ("settings", "skin") and self.prev == "menu")
        if menuish and not self.active:
            if not self.backdrop:
                self.show_backdrop()
            self.show_world(True)
            self.ver.show()
        else:
            self.ver.hide()
            self.show_world(self.active and s != "loading")
        self.apply_view()
        props = WindowProperties()
        props.set_cursor_hidden(s == "play")
        self.win.request_properties(props)
        if s == "play":
            self.skip = 3
            self.held_slot = None
            self.hud_dirty = True
        if s == "inv":
            self.craft_msg.setText("")
            self.refresh_inv()
        if s == "skin":
            self.refresh_skin()
        if s == "menu":
            ok = os.path.exists(SAVE_FILE)
            self.btn_load["state"] = DGG.NORMAL if ok else DGG.DISABLED
        self.save_txt.setText("")

    def on_escape(self):
        s = self.state
        if s == "play": self.set_state("pause")
        elif s in ("pause", "inv", "trade", "shuttle"): self.set_state("play")
        elif s == "mode": self.set_state("menu")
        elif s in ("settings", "skin"): self.set_state(self.prev)

    def on_e(self):
        if self.state == "play": self.set_state("inv")
        elif self.state == "inv": self.set_state("play")

    def on_r(self):
        if self.active and self.state in ("play", "pause", "inv", "dead"):
            self.new_game(self.mode)

    def on_f5(self):
        if self.state == "play":
            self.tp = not self.tp
            self.apply_view()

    def on_f(self):
        if self.state == "play" and self.mode == "creative":
            self.flying = not self.flying
            self.vz = 0.0

    def apply_view(self):
        if getattr(self, "vehicle", None) is not None:
            self.body.hide(); self.hand.hide()
            return
        play = self.active and self.state in ("play", "pause", "inv", "dead", "trade", "shuttle")
        if play and self.tp:
            self.body.show(); self.hand.hide()
        elif play:
            self.body.hide(); self.hand.show()
        else:
            self.body.hide(); self.hand.hide()

    def select(self, i):
        if self.state == "play":
            self.sel = i
            self.hud_dirty = True

    def scroll(self, d):
        if self.state == "play":
            self.sel = (self.sel + d) % 9
            self.hud_dirty = True

    def to_main(self):
        self.active = False
        self.backdrop = False
        self.clear_mobs(); self.clear_items(); self.clear_vehicles()
        self.vehicle = None; self.launch = None
        clear_world()
        self.set_state("menu")

    # ------------------------------------------------------------ yeni oyun / kayit
    def clear_mobs(self):
        for m in self.mobs:
            m.remove()
        self.mobs = []

    def prebuild(self, r=2):
        pc = (math.floor(self.px) >> 4, math.floor(self.py) >> 4)
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                k = (pc[0] + dx, pc[1] + dy)
                if k not in NODES:
                    NODES[k] = build_mesh(*k)
        self.pc = None

    def new_game(self, mode, load=None):
        self.set_state("loading")
        self.backdrop = False
        self.graphicsEngine.render_frame()
        self.graphicsEngine.render_frame()
        self.clear_mobs(); self.clear_items(); self.clear_vehicles()
        self.vehicle = None; self.launch = None; self.cam_dist = 4.0
        self.mode = mode
        reset_world(load["seed"] if load else random.randrange(1, 10 ** 6))
        self.tab = 0
        self.armor_sig = None
        self.tod = 0.15
        self.dragon_done = False
        self.food = 20.0; self.food_i = 20; self.air = 10.0; self.gliding = False
        if load:
            mods = load.get("mods")
            if isinstance(mods, list):
                for i in range(min(len(mods), len(DIMS))):
                    DIMS[i].mods.update(mods[i])
            elif mods:
                DIMS[0].mods.update(mods)
            dim0 = load.get("dim", 0)
            self.tod = load.get("tod", 0.15)
            self.dragon_done = load.get("dragon_done", False)
            self.food = load.get("food", 20.0)
            if "home" in load:
                self.home = tuple(load["home"])
            else:
                set_dim(0)
                self.home = find_spawn()
            set_dim(dim0)
            self.px, self.py, self.pz = load["pos"]
            self.heading, self.pitch = load["hpr"]
            self.hp = load["hp"]
            inv = list(load["inv"])
            self.inv = inv + [None] * (40 - len(inv))
            for i, plist in enumerate(load.get("portals", [])):
                if i >= len(DIMS):
                    break
                for (kind, axis, fixed, u0, z0, w, h) in plist:
                    self.register_portal(i, make_portal_info(kind, axis, fixed, u0, z0, w, h))
            for i, vl in enumerate(load.get("vehicles", [])):
                if i >= len(DIMS):
                    break
                for (kd, vx, vy, vz_, vh) in vl:
                    DIMS[i].vehicles.append(Vehicle(self, kd, vx, vy, vz_, vh, i))
        else:
            set_dim(0)
            self.px, self.py, self.pz = find_spawn()
            self.home = (self.px, self.py, self.pz)
            self.heading = self.pitch = 0.0
            self.hp = 20
            self.inv = [None] * 40
            if mode == "creative":
                for i, b in enumerate((GRASS, DIRT, STONE, SAND, LOG, PLANKS, LEAVES, COBBLE, BRICK)):
                    self.inv[i] = [b, 64]
        self.apply_settings()
        self.vz = 0.0; self.fall_top = self.pz; self.flying = False
        self.pkx = self.pky = 0.0; self.sel = 0; self.held_id = -1
        self.brk = None; self.brk_p = 0.0
        self.portal_t = 0.0; self.portal_lock = False
        self.held_slot = None
        self.prebuild(2)
        self.active = True
        if DIM == 3:
            self.spawn_dragon()
        for _ in range(6):
            self.spawn_mob(force=True)
        self.set_state("play")
        if mode == "survival" and not load:
            self.msg("Agaca sol tik basili tut: odun topla. E = uretim, Q = esya at", 6.0)

    def save_game(self):
        if not self.active:
            return
        data = {"v": 70, "vehicles": [[(v.kind, v.x, v.y, v.z, v.h) for v in DIMS[i].vehicles]
                                    for i in range(len(DIMS))], "seed": SEED, "mode": self.mode, "dim": DIM, "tod": self.tod,
                "dragon_done": self.dragon_done, "home": self.home, "food": self.food,
                "pos": (self.px, self.py, self.pz), "hpr": (self.heading, self.pitch),
                "hp": self.hp, "inv": self.inv, "mods": [DIMS[i].mods for i in range(len(DIMS))],
                "portals": [[(p["kind"], p["axis"], p["fixed"], p["u0"], p["z0"], p["w"], p["h"])
                             for p in DIMS[i].portals if p["kind"] != "endexit" or True]
                            for i in range(len(DIMS))]}
        try:
            with open(SAVE_FILE, "wb") as f:
                f.write(zlib.compress(pickle.dumps(data, 2)))
            self.save_txt.setText("Kaydedildi")
        except Exception as e:
            self.save_txt.setText("Kayit hatasi: %s" % e)

    def make_portal_node(self, dim, info):
        cm = CardMaker("portal")
        cm.set_frame(0, info["w"], 0, info["h"])
        n = DIMS[dim].root.attach_new_node(cm.generate())
        n.set_texture(self.port_tex[info["kind"]])
        n.set_tex_scale(self.ts, info["w"], info["h"])
        n.set_transparency(True)
        n.set_two_sided(True)
        n.set_depth_write(False)
        n.set_light_off()
        axis = info["axis"]
        if axis == 0:
            n.set_pos(info["u0"], info["fixed"] + 0.5, info["z0"])
        elif axis == 1:
            n.set_pos(info["fixed"] + 0.5, info["u0"], info["z0"])
            n.set_h(90)
        else:
            n.set_pos(info["u0"], info["z0"], info["fixed"] + 0.75)
            n.set_p(-90)
        return n

    def try_open_portal(self, x, y, z):
        res = detect_portal(x, y, z)
        if not res:
            return
        kind, rect = res
        allowed = {"nether": (0, 1), "boliga": (0, 2), "end": (0,), "return": (1, 2, 3, 4, 5, 6),
                   "endout": (3, 4)}[kind]
        if DIM not in allowed:
            if kind != "endout":
                self.msg("Bu portal burada calismaz", 3.0)
            return
        info = make_portal_info(kind, rect["axis"], rect["fixed"], rect["u0"], rect["z0"],
                                rect["w"], rect["h"])
        n0 = len(DIMS[DIM].portals)
        self.register_portal(DIM, info)
        if len(DIMS[DIM].portals) > n0:
            self.msg({"nether": "Nether portali acildi!", "boliga": "Boliga portali acildi!",
                      "end": "End portali acildi! Uzerine bas.",
                      "return": "Eve donus portali acildi!",
                      "endout": "End cikis portali acildi! (nether tasi)"}[kind], 3.5)

    def travel(self, info):
        kind = info["kind"]
        self.portal_t = 0.0
        if kind in ("nether", "boliga"):
            pair = (0, 1) if kind == "nether" else (0, 2)
            dest = pair[1] if DIM == pair[0] else pair[0]
            f = 1.0
            if kind == "nether":
                f = 0.125 if dest == 1 else 8.0
            tx, ty = self.px * f, self.py * f
            self.enter_dim(dest)
            p = self.find_portal(dest, kind, tx, ty)
            if p is None:
                p = self.create_portal(kind, int(math.floor(tx)), int(math.floor(ty)))
            cx, cy, cz = portal_center(p)
            self.px, self.py, self.pz = cx, cy, cz + 0.02
            self.portal_lock = True
        elif kind == "end":
            dest = 3
            self.enter_dim(3)
            z = surface_z(0, -27) + 1
            self.px, self.py, self.pz = 0.5, -26.5, float(z)
            self.spawn_dragon()
        elif kind == "endexit":
            dest = 4
            self.enter_dim(4)
            z = surface_z(0, 0) + 1
            self.px, self.py, self.pz = 0.5, 0.5, float(z)
        else:                                          # return: eve donus
            dest = 0
            self.enter_dim(0)
            self.px, self.py, self.pz = self.home
        self.vz = 0.0; self.fall_top = self.pz
        self.brk = None; self.brk_p = 0.0
        self.prebuild(2)
        for _ in range(3):
            self.spawn_mob(force=True)
        self.msg(DIM_NAME[dest] + " boyutuna girdin" if dest else "Ana dunyaya dondun", 3.5)

    def hurt_player(self, dmg, kx=0.0, ky=0.0, attacker=None):
        if self.mode != "survival" or self.state != "play":
            return
        red = min(0.8, self.defense() * 0.03)
        dmg = max(1, int(round(dmg * (1.0 - red))))
        self.hp -= dmg
        self.flash = 0.45
        self.regen_t = 6.0
        self.pkx += kx; self.pky += ky
        self.hud_dirty = True
        if attacker is not None and self.perks["thorns"] and attacker.kind != "dragon":
            attacker.damage(2.0 * self.perks["thorns"], 0.0, 0.0)
        if self.hp <= 0:
            self.hp = 0
            self.set_state("dead")

    def respawn_pos(self):
        if DIM == 0:
            return find_spawn()
        if DIM == 3:
            return 0.5, -26.5, surface_z(0, -27) + 1.0
        if DIM in (4, 5, 6):
            return 0.5, 0.5, surface_z(0, 0) + 1.0
        z = find_floor(8, 8)
        return 8.5, 8.5, float(z if z is not None else 20)

    def tool_info(self):
        it = self.inv[self.sel]
        if it and it[0] in TOOLS:
            kind, tier = TOOLS[it[0]]
            return kind, tier, item_level(it)
        return None, 0, 0

    def interact(self, dt):
        mw = self.mouseWatcherNode
        left = mw.is_button_down(MouseButton.one())
        right = mw.is_button_down(MouseButton.three())
        self.atk_cd -= dt; self.place_cd -= dt
        if self.swing > 0:
            self.swing = max(0.0, self.swing - dt * 3.5)
        creative = self.mode == "creative"
        kind, tier, lvl = self.tool_info()
        if left:
            hit, _, dist = self.raycast()
            mob = self.pick_mob(min(dist, 4.0))
            if mob:
                self.brk = None; self.brk_p = 0.0
                if self.atk_cd <= 0:
                    self.atk_cd = 0.4
                    self.swing = 1.0
                    h = math.radians(self.heading)
                    dmg = tool_damage(kind, tier) + lvl
                    if creative:
                        dmg = max(4.0, dmg)
                    mob.damage(dmg, -math.sin(h) * 6, math.cos(h) * 6)
                    if kind == "sword" and tier >= 6 and lvl >= 1 and not creative and self.hp < 20:
                        self.hp += 1
                        self.hud_dirty = True
            elif hit and hit[2] > 0:
                b = get_block(*hit)
                if b != BEDROCK:
                    if self.swing <= 0: self.swing = 1.0
                    if creative:
                        if self.atk_cd <= 0:
                            self.atk_cd = 0.2
                            set_block(*hit, 0)
                    else:
                        if hit != self.brk:
                            self.brk = hit; self.brk_p = 0.0
                        mult = TIER_SPEED[tier] * (1.0 + 0.25 * lvl) if (kind and kind == BCLASS.get(b)) else 1.0
                        self.brk_p += dt * mult / BREAK_T.get(b, 1.0)
                        if self.brk_p >= 1.0:
                            drop = DROPS.get(b, b)
                            req = REQ_LEVEL.get(b, 0)
                            if req and not (kind == "pick" and TIER_LEVEL[tier] >= req):
                                drop = None
                                self.msg("Bunun icin daha iyi kazma gerekli", 2.5)
                            set_block(*hit, 0)
                            if drop:
                                if not self.add_item(drop):
                                    self.spawn_item([drop, 1], hit[0] + 0.5, hit[1] + 0.5, hit[2] + 0.5,
                                                    0, 0, 2.0, 0.4)
                            elif b == LEAVES:
                                r_ = random.random()
                                if r_ < 0.12:
                                    self.add_item(STICK)
                                elif r_ < 0.18:
                                    self.add_item(APPLE)
                            self.brk = None; self.brk_p = 0.0
                            self.hud_dirty = True
            else:
                self.brk = None; self.brk_p = 0.0
        else:
            self.brk = None; self.brk_p = 0.0
        if self.brk_p > 0:
            self.brk_bar["frameSize"] = (-0.1, -0.1 + 0.2 * self.brk_p, -0.012, 0.012)
            self.brk_bar.show()
        else:
            self.brk_bar.hide()
        if right and self.place_cd <= 0:
            mob_t = self.pick_mob(4.0)
            if mob_t is not None and mob_t.kind == "villager":
                self.place_cd = 0.4
                self.open_trade()
                return
            veh = self.pick_vehicle(6.0)
            if veh is not None:
                self.place_cd = 0.5
                self.enter_vehicle(veh)
                return
            if self.use_item():
                return
            hit, prev, _ = self.raycast()
            if not hit:
                return
            shift = mw.is_button_down(KeyboardButton.shift())
            hb = get_block(*hit)
            if hb in (CHEST, CHEST_R) and not shift:
                self.place_cd = 0.4
                self.open_chest(*hit)
                return
            if hb in (CRAFT, FURN) and not creative and not shift:
                self.place_cd = 0.4
                self.set_state("inv")
                return
            it = self.inv[self.sel]
            if it and it[0] in BTILES:
                x, y, z = prev
                if 0 <= z < H and not (
                        x + 1 > self.px - HW and x < self.px + HW and
                        y + 1 > self.py - HW and y < self.py + HW and
                        z + 1 > self.pz and z < self.pz + PH):
                    set_block(x, y, z, it[0])
                    self.place_cd = 0.22
                    self.swing = 1.0
                    if it[0] in (LOG, PLANKS, STONE, COBBLE, COAL_B, IRON, NETHERRACK):
                        self.try_open_portal(x, y, z)
                    if not creative:
                        it[1] -= 1
                        if it[1] <= 0:
                            self.inv[self.sel] = None
                        self.hud_dirty = True

    def load_game(self):
        try:
            with open(SAVE_FILE, "rb") as f:
                data = pickle.loads(zlib.decompress(f.read()))
        except Exception:
            return
        self.new_game(data["mode"], load=data)

    # ------------------------------------------------------------ ana menu arka plani
    def show_backdrop(self):
        self.clear_mobs()
        reset_world(random.randrange(1, 10 ** 6))
        x, y, z = find_spawn()
        self.bd = [x, y, z, random.uniform(0, 360)]
        cx, cy = int(math.floor(x)) >> 4, int(math.floor(y)) >> 4
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                if dx * dx + dy * dy <= 10:
                    NODES[(cx + dx, cy + dy)] = build_mesh(cx + dx, cy + dy)
        self.backdrop = True
        self.apply_settings()

    def orbit(self, dt):
        x, y, z, a = self.bd
        a += dt * 7.0
        self.bd[3] = a
        ca = math.radians(a)
        cxx = x + math.cos(ca) * 20.0
        cyy = y + math.sin(ca) * 20.0
        czz = max(surface_z(int(math.floor(cxx)), int(math.floor(cyy))) + 7, z + 9)
        czz += math.sin(a * 0.05) * 2.0
        self.camera.set_pos(cxx, cyy, czz)
        self.camera.look_at(x, y, z + 2)
        self.title_np.set_scale(1.0 + 0.025 * math.sin(self.clock.get_frame_time() * 2.0))

    # ------------------------------------------------------------ boyutlar ve portallar
    def enter_dim(self, i):
        self.clear_mobs(); self.clear_items()
        set_dim(i)
        self.apply_settings()
        self.show_world(True)

    def register_portal(self, dim, info):
        for p in DIMS[dim].portals:
            if p["kind"] == info["kind"] and p["wcells"] == info["wcells"]:
                return p
        info["dim"] = dim
        info["node"] = self.make_portal_node(dim, info)
        DIMS[dim].portals.append(info)
        return info

    def find_portal(self, dest, kind, tx, ty):
        rad = {0: 96.0, 1: 16.0, 2: 48.0}[dest]
        best = None; bd = rad
        for p in DIMS[dest].portals:
            if p["kind"] != kind:
                continue
            cx, cy, cz = portal_center(p)
            dd = math.hypot(cx - tx, cy - ty)
            if dd <= bd:
                best, bd = p, dd
        return best

    def create_portal(self, kind, x, y):
        if DIM == 1:
            z = find_floor(x, y)
            if z is None:
                z = 20
        else:
            if DIM == 0:
                x, y = land_near(x, y)
            z = surface_z(x, y) + 1
        info = build_portal_at(kind, x, y, z)
        return self.register_portal(DIM, info)

    def check_portals(self, dt):
        ps = DIMS[DIM].portals
        inside = None
        if ps:
            fl = math.floor
            cx, cy = fl(self.px), fl(self.py)
            for p in ps:
                for zz in (fl(self.pz + 0.3), fl(self.pz + 1.2)):
                    if (cx, cy, zz) in p["wcells"]:
                        inside = p
                        break
                if inside:
                    break
            for p in ps:
                tt = self.clock.get_frame_time()
                p["node"].set_tex_offset(self.ts, tt * 0.05, tt * 0.11)
        if inside is None:
            self.portal_lock = False
            self.portal_t = max(0.0, self.portal_t - dt * 2)
        elif not self.portal_lock:
            self.portal_t += dt
            need = 0.2 if self.mode == "creative" else 2.0
            if self.portal_t >= need:
                self.travel(inside)
        a = min(0.75, self.portal_t / 2.0 * 0.75)
        self.portal_fr["frameColor"] = (0.5, 0.1, 0.8, a)
        self.pv_t -= dt
        if self.pv_t <= 0:
            self.pv_t = 1.0
            for p in list(ps):
                if not portal_valid(p):
                    p["node"].remove_node()
                    ps.remove(p)

    # ------------------------------------------------------------ yardimcilar
    def look_vec(self):
        h = math.radians(self.heading); p = math.radians(self.pitch)
        cp = math.cos(p)
        return -math.sin(h) * cp, math.cos(h) * cp, math.sin(p)

    def raycast(self):
        ox, oy, oz = self.px, self.py, self.pz + EYE
        dx, dy, dz = self.look_vec()
        fl = math.floor
        last = (fl(ox), fl(oy), fl(oz))
        for i in range(1, int(REACH / 0.08) + 1):
            t = i * 0.08
            c = (fl(ox + dx * t), fl(oy + dy * t), fl(oz + dz * t))
            if c != last:
                b = get_block(*c)
                if b and b != LAVA:
                    return c, last, t
                last = c
        return None, None, REACH

    def pick_mob(self, maxd):
        o = (self.px, self.py, self.pz + EYE)
        d = self.look_vec()
        best = None; bt = maxd
        for m in self.mobs:
            lo = (m.x - m.hw, m.y - m.hw, m.z)
            hi = (m.x + m.hw, m.y + m.hw, m.z + m.ph)
            t0, t1 = 0.0, bt
            ok = True
            for i in range(3):
                if abs(d[i]) < 1e-9:
                    if o[i] < lo[i] or o[i] > hi[i]:
                        ok = False; break
                else:
                    a = (lo[i] - o[i]) / d[i]; b = (hi[i] - o[i]) / d[i]
                    if a > b: a, b = b, a
                    t0 = max(t0, a); t1 = min(t1, b)
                    if t0 > t1:
                        ok = False; break
            if ok and t0 < bt:
                best = m; bt = t0
        return best

    def refresh_queue(self, pcx, pcy):
        rd = CFG["rd"]
        need = sorted((dx * dx + dy * dy, pcx + dx, pcy + dy)
                      for dx in range(-rd, rd + 1) for dy in range(-rd, rd + 1)
                      if dx * dx + dy * dy <= rd * rd)
        q = [(cx, cy) for _, cx, cy in need if (cx, cy) not in NODES]
        q.reverse()
        self.queue = q
        lim = (rd + 1) ** 2
        for k in [k for k in NODES if (k[0] - pcx) ** 2 + (k[1] - pcy) ** 2 > lim]:
            nd = NODES.pop(k)
            if nd is not None:
                nd.remove_node()

    # ------------------------------------------------------------ etkilesim
    # ------------------------------------------------------------ ana dongu
if __name__ == "__main__":
    Soroma().run()
