/* Horizon Play's own drawing over the game (docs/player.md): the touch pad, the prompts of the button setup and the
 * pictures of the menu (menu.c). Everything is drawn at start into one texture (shapes from distance functions, a 5x7
 * font), then each frame as quads with one small shader. The font's glyphs also sit in the texture one by one, for any
 * uppercase string (overlay_string: key names), and so does the body of a PlayStation controller, drawn with its
 * buttons and a key label beside each (overlay_pad) on the keyboard screens and the button setup. The core keeps its
 * own GL state cached, so every piece of state touched here is put back as it was. MIT, like the rest of Horizon's
 * code.
 */
#include "overlay.h"
#include "controls.h"
#include "menu.h"
#include "lang.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "libretro.h"

#ifdef HORIZON_GLES
#include <SDL_opengles2.h>
#else
#include <SDL_opengl.h>
#endif
#ifndef APIENTRY
#define APIENTRY
#endif
#ifndef GL_VERTEX_ARRAY_BINDING
#define GL_VERTEX_ARRAY_BINDING 0x85B5
#endif

/* ---- the GL calls this file makes ---- */
typedef GLuint(APIENTRY *o_CreateShader)(GLenum);
typedef void(APIENTRY *o_ShaderSource)(GLuint, GLsizei, const GLchar *const *, const GLint *);
typedef void(APIENTRY *o_CompileShader)(GLuint);
typedef void(APIENTRY *o_GetShaderiv)(GLuint, GLenum, GLint *);
typedef void(APIENTRY *o_GetShaderInfoLog)(GLuint, GLsizei, GLsizei *, GLchar *);
typedef GLuint(APIENTRY *o_CreateProgram)(void);
typedef void(APIENTRY *o_AttachShader)(GLuint, GLuint);
typedef void(APIENTRY *o_BindAttribLocation)(GLuint, GLuint, const GLchar *);
typedef void(APIENTRY *o_LinkProgram)(GLuint);
typedef void(APIENTRY *o_GetProgramiv)(GLuint, GLenum, GLint *);
typedef void(APIENTRY *o_UseProgram)(GLuint);
typedef GLint(APIENTRY *o_GetUniformLocation)(GLuint, const GLchar *);
typedef void(APIENTRY *o_Uniform1i)(GLint, GLint);
typedef void(APIENTRY *o_GenVertexArrays)(GLsizei, GLuint *);
typedef void(APIENTRY *o_BindVertexArray)(GLuint);
typedef void(APIENTRY *o_GenBuffers)(GLsizei, GLuint *);
typedef void(APIENTRY *o_BindBuffer)(GLenum, GLuint);
typedef void(APIENTRY *o_BufferData)(GLenum, GLsizeiptr, const void *, GLenum);
typedef void(APIENTRY *o_VertexAttribPointer)(GLuint, GLint, GLenum, GLboolean, GLsizei, const void *);
typedef void(APIENTRY *o_EnableVertexAttribArray)(GLuint);
typedef void(APIENTRY *o_DrawArrays)(GLenum, GLint, GLsizei);
typedef void(APIENTRY *o_Enable)(GLenum);
typedef void(APIENTRY *o_Disable)(GLenum);
typedef GLboolean(APIENTRY *o_IsEnabled)(GLenum);
typedef void(APIENTRY *o_BlendFuncSeparate)(GLenum, GLenum, GLenum, GLenum);
typedef void(APIENTRY *o_BlendEquationSeparate)(GLenum, GLenum);
typedef void(APIENTRY *o_GetIntegerv)(GLenum, GLint *);
typedef void(APIENTRY *o_ActiveTexture)(GLenum);
typedef void(APIENTRY *o_GenTextures)(GLsizei, GLuint *);
typedef void(APIENTRY *o_BindTexture)(GLenum, GLuint);
typedef void(APIENTRY *o_TexImage2D)(GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, const void *);
typedef void(APIENTRY *o_TexSubImage2D)(GLenum, GLint, GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, const void *);
typedef void(APIENTRY *o_TexParameteri)(GLenum, GLenum, GLint);
typedef void(APIENTRY *o_PixelStorei)(GLenum, GLint);
typedef void(APIENTRY *o_ColorMask)(GLboolean, GLboolean, GLboolean, GLboolean);

static struct {
  o_CreateShader CreateShader; o_ShaderSource ShaderSource; o_CompileShader CompileShader; o_GetShaderiv GetShaderiv;
  o_GetShaderInfoLog GetShaderInfoLog; o_CreateProgram CreateProgram; o_AttachShader AttachShader;
  o_BindAttribLocation BindAttribLocation; o_LinkProgram LinkProgram; o_GetProgramiv GetProgramiv;
  o_UseProgram UseProgram; o_GetUniformLocation GetUniformLocation; o_Uniform1i Uniform1i;
  o_GenVertexArrays GenVertexArrays; o_BindVertexArray BindVertexArray; o_GenBuffers GenBuffers;
  o_BindBuffer BindBuffer; o_BufferData BufferData; o_VertexAttribPointer VertexAttribPointer;
  o_EnableVertexAttribArray EnableVertexAttribArray; o_DrawArrays DrawArrays; o_Enable Enable; o_Disable Disable;
  o_IsEnabled IsEnabled; o_BlendFuncSeparate BlendFuncSeparate; o_BlendEquationSeparate BlendEquationSeparate;
  o_GetIntegerv GetIntegerv; o_ActiveTexture ActiveTexture; o_GenTextures GenTextures; o_BindTexture BindTexture;
  o_TexSubImage2D TexSubImage2D; o_TexImage2D TexImage2D; o_TexParameteri TexParameteri; o_PixelStorei PixelStorei; o_ColorMask ColorMask;
} g;

static GLuint program, vao, vbo, atlas;
static bool ready;

/* ---- the atlas: 1024 x 4096, premultiplied RGBA ---- */
#define AW 1024
#define AH 4096
#define THUMB_W 256
#define THUMB_H 192
#define THUMB_Y0 (AH - 2 * THUMB_H)   /* 8 thumbnails: 4 across, 2 down, at the bottom */
static uint8_t *pix;

typedef struct { int x, y, w, h; } Cell;
static Cell cells[I_COUNT] = {
  [I_TRI] = {0, 0, 128, 128}, [I_CIRCLE] = {128, 0, 128, 128}, [I_CROSS] = {256, 0, 128, 128},
  [I_SQUARE] = {384, 0, 128, 128}, [I_UP] = {0, 128, 128, 128}, [I_DOWN] = {128, 128, 128, 128},
  [I_LEFT] = {256, 128, 128, 128}, [I_RIGHT] = {384, 128, 128, 128}, [I_DPAD] = {512, 0, 256, 256},
  [I_L1] = {0, 256, 192, 80}, [I_L2] = {192, 256, 192, 80}, [I_R1] = {384, 256, 192, 80}, [I_R2] = {576, 256, 192, 80},
  [I_SELECT] = {0, 336, 192, 80}, [I_START] = {192, 336, 192, 80}, [I_PANEL] = {768, 0, 64, 64},
  [I_DOT] = {832, 0, 32, 32}, [I_WHITE] = {872, 8, 16, 16}, [I_MENU] = {768, 96, 128, 128},
  /* the menu's pictures, 160 x 160 */
  [I_PLAY] = {0, 416, 160, 160}, [I_GAMEPAD] = {160, 416, 160, 160}, [I_CARD] = {320, 416, 160, 160},
  [I_POWER] = {480, 416, 160, 160}, [I_TOUCH] = {640, 416, 160, 160}, [I_KEYBOARD] = {800, 416, 160, 160},
  [I_CHECK] = {0, 576, 160, 160}, [I_FAIL] = {160, 576, 160, 160}, [I_PENCIL] = {320, 576, 160, 160},
  [I_EXPORT] = {480, 576, 160, 160}, [I_IMPORT] = {640, 576, 160, 160}, [I_BACK] = {800, 576, 160, 160},
  [I_DROP] = {0, 736, 160, 160}, [I_GEAR] = {160, 736, 160, 160}, [I_SCREEN] = {320, 736, 160, 160},
  [I_SAVE] = {608, 736, 160, 160},
  [I_VOLUME] = {0, 896, 128, 128}, [I_CAMERA] = {128, 896, 128, 128}, [I_PAUSE] = {256, 896, 128, 128}, [I_DIAG] = {384, 896, 128, 128},
  [I_STICK] = {768, 256, 160, 160}, [I_KNOB] = {928, 256, 96, 96},   /* the joystick: its base and its knob */
  [I_GLOW] = {480, 736, 128, 128},   /* a soft white glow, fading to nothing at its edge */
  [I_FF] = {512, 896, 128, 128}, [I_TURBO] = {640, 896, 128, 128},   /* 3X fast-forward & Hold-Turbo buttons */
  [I_L2_T] = {384, 336, 108, 80}, [I_R2_T] = {512, 336, 108, 80},    /* narrow same-height L2/R2 pills for touch pad */
  [I_SEL_C] = {768, 896, 128, 128}, [I_STA_C] = {896, 896, 128, 128},/* round SELECT/START matching bottom row */
  [I_DISK] = {896, 96, 128, 128},                                    /* round Disk popout toggle matching bottom row */
  [I_QSAVE] = {768, 736, 128, 128}, [I_QLOAD] = {896, 736, 128, 128},/* popout Quick Save & Quick Load circles */
  /* the characters of the texts (Latin from y = 1024, then Japanese and Chinese), then the controller's body: draw_glyphs */
};

#define I_PAD_BODY (I_COUNT + 128)
#define I_THUMB0 (I_COUNT + 256)   /* + the slot: its thumbnail */
static Cell thumb_cells[OVERLAY_THUMBS];
#define WORD_SCALE 6   /* one font dot is 6 x 6 atlas pixels: letters 42 high */
#define LAT_W 48       /* a Latin character's cell: 5 x 7 dots, room for accents above (3 rows) and a cedilla below (2) */
#define LAT_H 80
#define CJK_DOT 4      /* a Japanese or Chinese character: 12 x 12 dots of 4 atlas pixels */
#define CJK_CELL 52
static Cell latin_cells[256];   /* each Latin character of the texts alone, by code point */
static Cell *cjk_cells;         /* one per lang_cjk entry */
static int *cjk_order;          /* the entries sorted by code point (and class) */
static Cell pad_body;           /* the controller picture's body and grips */

static float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

/* paints colour (r,g,b,a) over the cell wherever the distance function is negative, antialiased */
typedef float (*Sdf)(float x, float y, const float *p);
static void paint(Cell c, Sdf f, const float *p, float r, float gg, float b, float a) {
  for (int y = 0; y < c.h; y++)
    for (int x = 0; x < c.w; x++) {
      float cov = clampf(0.5f - f(x + 0.5f, y + 0.5f, p), 0, 1) * a;
      if (cov <= 0) continue;
      uint8_t *d = pix + ((size_t)(c.y + y) * AW + c.x + x) * 4;
      float k = 1 - cov;
      d[0] = (uint8_t)(r * 255 * cov + d[0] * k); d[1] = (uint8_t)(gg * 255 * cov + d[1] * k);
      d[2] = (uint8_t)(b * 255 * cov + d[2] * k); d[3] = (uint8_t)(255 * cov + d[3] * k);
    }
}

static float seg(float x, float y, float ax, float ay, float bx, float by) {
  float px = x - ax, py = y - ay, dx = bx - ax, dy = by - ay;
  float t = clampf((px * dx + py * dy) / (dx * dx + dy * dy), 0, 1);
  return hypotf(px - dx * t, py - dy * t);
}
/* p: cx cy r */
static float sd_disc(float x, float y, const float *p) { return hypotf(x - p[0], y - p[1]) - p[2]; }
/* p: cx cy r width */
static float sd_ring(float x, float y, const float *p) { return fabsf(hypotf(x - p[0], y - p[1]) - p[2]) - p[3] / 2; }
/* p: cx cy hw hh radius */
static float sd_rbox(float x, float y, const float *p) {
  float qx = fabsf(x - p[0]) - p[2] + p[4], qy = fabsf(y - p[1]) - p[3] + p[4];
  return hypotf(fmaxf(qx, 0), fmaxf(qy, 0)) + fminf(fmaxf(qx, qy), 0) - p[4];
}
/* p: cx cy hw hh radius width: the outline of a rounded box */
static float sd_rbox_line(float x, float y, const float *p) { return fabsf(sd_rbox(x, y, p)) - p[5] / 2; }
/* p: cx cy long short radius: a plus sign made of two rounded boxes */
static float sd_cross(float x, float y, const float *p) {
  float h[] = {p[0], p[1], p[2], p[3], p[4]}, v[] = {p[0], p[1], p[3], p[2], p[4]};
  return fminf(sd_rbox(x, y, h), sd_rbox(x, y, v));
}
/* p: as sd_cross, then the line width */
static float sd_cross_line(float x, float y, const float *p) { return fabsf(sd_cross(x, y, p)) - p[5] / 2; }
/* p: n, then n points (x,y) of a closed polyline, then its width */
static float sd_poly_line(float x, float y, const float *p) {
  int n = (int)p[0]; const float *v = p + 1; float d = 1e9f;
  for (int i = 0; i < n; i++) {
    int j = (i + 1) % n;
    d = fminf(d, seg(x, y, v[2 * i], v[2 * i + 1], v[2 * j], v[2 * j + 1]));
  }
  return d - v[2 * n] / 2;
}
/* p: n, then n points of a convex polygon in clockwise or anticlockwise order: filled */
static float sd_poly_fill(float x, float y, const float *p) {
  int n = (int)p[0]; const float *v = p + 1; float d = -1e9f; float area = 0;
  for (int i = 0; i < n; i++) { int j = (i + 1) % n; area += v[2 * i] * v[2 * j + 1] - v[2 * j] * v[2 * i + 1]; }
  float s = area > 0 ? 1.0f : -1.0f;
  for (int i = 0; i < n; i++) {
    int j = (i + 1) % n;
    float ex = v[2 * j] - v[2 * i], ey = v[2 * j + 1] - v[2 * i + 1], len = hypotf(ex, ey);
    float nd = s * ((x - v[2 * i]) * ey - (y - v[2 * i + 1]) * ex) / len;   /* outward distance */
    d = fmaxf(d, nd);
  }
  return d;
}
/* p: x0 y0 x1 y1 width: one stroke */
static float sd_seg(float x, float y, const float *p) { return seg(x, y, p[0], p[1], p[2], p[3]) - p[4] / 2; }
/* p: cx cy r width, the gap's middle angle and half width (radians): a ring with an opening */
static float sd_arc(float x, float y, const float *p) {
  float d = atan2f(y - p[1], x - p[0]) - p[4];
  while (d > 3.1415927f) d -= 6.2831853f;
  while (d < -3.1415927f) d += 6.2831853f;
  if (fabsf(d) > p[5]) return fabsf(hypotf(x - p[0], y - p[1]) - p[2]) - p[3] / 2;
  float e1 = p[4] + p[5], e2 = p[4] - p[5];
  return fminf(hypotf(x - p[0] - cosf(e1) * p[2], y - p[1] - sinf(e1) * p[2]),
               hypotf(x - p[0] - cosf(e2) * p[2], y - p[1] - sinf(e2) * p[2])) - p[3] / 2;
}
/* p: cx cy: a controller's outline (a body and two grips) */
static float sd_gamepad(float x, float y, const float *p) {
  float body[] = {p[0], p[1], 62, 28, 26}, g1[] = {p[0] - 42, p[1] + 20, 22}, g2[] = {p[0] + 42, p[1] + 20, 22};
  return fabsf(fminf(sd_rbox(x, y, body), fminf(sd_disc(x, y, g1), sd_disc(x, y, g2)))) - 4.5f;
}

/* p: cx cy: a cog, eight teeth round a ring */
static float sd_gear(float x, float y, const float *p) {
  float dx = x - p[0], dy = y - p[1], a = atan2f(dy, dx), r = hypotf(dx, dy);
  float k = fmodf(a + 6.2831853f + 0.3926991f, 0.7853982f) - 0.3926991f;   /* angle from the nearest tooth's middle */
  float tx = cosf(k) * r, ty = sinf(k) * r;                                /* the point turned onto that tooth */
  float tooth[] = {58, 0, 12, 11, 3}, ring[] = {0, 0, 47};
  float body = fminf(sd_disc(tx, ty, ring), sd_rbox(tx, ty, tooth));
  return fmaxf(body, 20 - r);   /* the hole */
}

/* strokes of a picture: n segments (x0 y0 x1 y1), all of one width and colour */
static void strokes(Cell c, const float *v, int n, float w, float r, float gg, float b) {
  for (int i = 0; i < n; i++) {
    float s[] = {v[4 * i], v[4 * i + 1], v[4 * i + 2], v[4 * i + 3], w};
    paint(c, sd_seg, s, r, gg, b, 1);
  }
}

static void draw_menu_pictures(void) {
  const float L = 0.95f;   /* the pictures are near white: the menu tints them */
  { Cell c = cells[I_PLAY]; float t[] = {3, 56, 38, 56, 122, 124, 80}; paint(c, sd_poly_fill, t, L, L, L, 1); }
  { Cell c = cells[I_GAMEPAD]; float o[] = {80, 76}; paint(c, sd_gamepad, o, L, L, L, 1);
    float x[] = {50, 74, 14, 5, 2}; paint(c, sd_cross, x, L, L, L, 1);
    float b[][3] = {{110, 63, 6}, {110, 85, 6}, {99, 74, 6}, {121, 74, 6}};
    for (int i = 0; i < 4; i++) paint(c, sd_disc, b[i], L, L, L, 1); }
  { Cell c = cells[I_CARD]; float o[] = {80, 80, 44, 60, 9, 9}; paint(c, sd_rbox_line, o, L, L, L, 1);
    float lab[] = {80, 62, 26, 20, 4, 5}; paint(c, sd_rbox_line, lab, L, L, L, 1);
    for (int i = 0; i < 5; i++) { float s[] = {58 + i * 11.0f, 108, 58 + i * 11.0f, 124, 5}; paint(c, sd_seg, s, L, L, L, 1); } }
  { Cell c = cells[I_POWER]; float a[] = {80, 88, 42, 11, -1.5707963f, 0.62f}; paint(c, sd_arc, a, L, L, L, 1);
    float s[] = {80, 28, 80, 80, 11}; paint(c, sd_seg, s, L, L, L, 1); }
  { Cell c = cells[I_TOUCH]; float o[] = {80, 80, 38, 64, 11, 9}; paint(c, sd_rbox_line, o, L, L, L, 1);
    float sp[] = {70, 30, 90, 30, 5}; paint(c, sd_seg, sp, L, L, L, 1);
    float d[] = {80, 82, 10}, r[] = {80, 82, 22, 4}; paint(c, sd_disc, d, L, L, L, 1); paint(c, sd_ring, r, L, L, L, 0.7f); }
  { Cell c = cells[I_KEYBOARD]; float o[] = {80, 80, 68, 38, 8, 8}; paint(c, sd_rbox_line, o, L, L, L, 1);
    for (int row = 0; row < 2; row++)
      for (int k = 0; k < 7; k++) { float b[] = {35 + k * 15.0f, 62 + row * 16.0f, 5, 5, 1.5f}; paint(c, sd_rbox, b, L, L, L, 1); }
    float sp[] = {80, 98, 30, 5, 2}; paint(c, sd_rbox, sp, L, L, L, 1); }
  { float v[] = {40, 84, 68, 112, 68, 112, 122, 50}; strokes(cells[I_CHECK], v, 2, 16, 0.45f, 0.95f, 0.55f); }
  { float v[] = {46, 46, 114, 114, 114, 46, 46, 114}; strokes(cells[I_FAIL], v, 2, 16, 1, 0.45f, 0.45f); }
  { Cell c = cells[I_PENCIL]; float s[] = {62, 98, 116, 44, 24}; paint(c, sd_seg, s, L, L, L, 1);
    float t[] = {3, 46.5f, 96.5f, 63.5f, 113.5f, 38, 122}; paint(c, sd_poly_fill, t, L, L, L, 1); }
  { float v[] = {36, 92, 36, 124, 36, 124, 124, 124, 124, 124, 124, 92, 80, 104, 80, 30, 56, 54, 80, 30, 80, 30, 104, 54};
    strokes(cells[I_EXPORT], v, 6, 10, L, L, L); }
  { float v[] = {36, 92, 36, 124, 36, 124, 124, 124, 124, 124, 124, 92, 80, 26, 80, 102, 56, 78, 80, 102, 80, 102, 104, 78};
    strokes(cells[I_IMPORT], v, 6, 10, L, L, L); }
  { float v[] = {120, 80, 42, 80, 70, 52, 42, 80, 42, 80, 70, 108}; strokes(cells[I_BACK], v, 3, 12, L, L, L); }
  { Cell c = cells[I_DROP]; float o[] = {80, 100, 64, 44, 8, 8}; paint(c, sd_rbox_line, o, L, L, L, 1);
    float bar[] = {20, 76, 140, 76, 5}; paint(c, sd_seg, bar, L, L, L, 0.6f);
    float v[] = {80, 14, 80, 110, 60, 90, 80, 110, 80, 110, 100, 90}; strokes(c, v, 3, 10, L, L, L); }
  { Cell c = cells[I_GEAR]; float o[] = {80, 80}; paint(c, sd_gear, o, L, L, L, 1); }
  { Cell c = cells[I_SAVE];   /* a floppy disk */
    float body[] = {80, 80, 54, 54, 9, 9}; paint(c, sd_rbox_line, body, L, L, L, 1);
    float shutter[] = {88, 50, 26, 16, 2}; paint(c, sd_rbox, shutter, L, L, L, 1);
    float label[] = {80, 112, 34, 20, 3, 7}; paint(c, sd_rbox_line, label, L, L, L, 1); }
  { Cell c = cells[I_VOLUME];   /* a loudspeaker with two waves */
    float body[] = {26, 64, 12, 18, 3}; paint(c, sd_rbox, body, L, L, L, 1);
    float cone[] = {4, 34, 46, 70, 22, 70, 106, 34, 82}; paint(c, sd_poly_fill, cone, L, L, L, 1);
    float w1[] = {66, 64, 22, 7, 3.1415927f, 2.19f}, w2[] = {66, 64, 40, 7, 3.1415927f, 2.34f}; paint(c, sd_arc, w1, L, L, L, 1); paint(c, sd_arc, w2, L, L, L, 1); }
  { Cell c = cells[I_CAMERA];
    float body[] = {64, 70, 50, 34, 9, 8}; paint(c, sd_rbox_line, body, L, L, L, 1);
    float top[] = {64, 32, 16, 7, 3}; paint(c, sd_rbox, top, L, L, L, 1);
    float lens[] = {64, 70, 18, 8}; paint(c, sd_ring, lens, L, L, L, 1); }
  { Cell c = cells[I_PAUSE]; float a[] = {42, 64, 15, 40, 5}, b[] = {86, 64, 15, 40, 5}; paint(c, sd_rbox, a, L, L, L, 1); paint(c, sd_rbox, b, L, L, L, 1); }
  { Cell c = cells[I_DIAG];   /* a sheet with lines of text */
    float page[] = {64, 64, 38, 52, 6, 8}; paint(c, sd_rbox_line, page, L, L, L, 1);
    float v[] = {44, 40, 84, 40, 44, 58, 84, 58, 44, 76, 84, 76, 44, 94, 66, 94}; strokes(c, v, 4, 7, L, L, L); }
  { Cell c = cells[I_SCREEN]; float o[] = {80, 70, 64, 44, 8, 9}; paint(c, sd_rbox_line, o, L, L, L, 1);
    float v[] = {80, 114, 80, 132, 52, 134, 108, 134}; strokes(c, v, 2, 9, L, L, L); }
}

/* a round button: dark disc, light rim */
static void button_base(Cell c) {
  float d[] = {c.w / 2.0f, c.h / 2.0f, c.w / 2.0f - 6}, ring[] = {c.w / 2.0f, c.h / 2.0f, c.w / 2.0f - 7, 4};
  paint(c, sd_disc, d, 0.08f, 0.08f, 0.1f, 0.55f);
  paint(c, sd_ring, ring, 1, 1, 1, 0.7f);
}

static void arrow(Cell c, float angle) {
  float cx = c.w / 2.0f, cy = c.h / 2.0f, r = 26, ca = cosf(angle), sa = sinf(angle);
  float pts[] = {3, cx + ca * r, cy + sa * r, cx - ca * r * 0.6f - sa * r, cy - sa * r * 0.6f + ca * r,
                 cx - ca * r * 0.6f + sa * r, cy - sa * r * 0.6f - ca * r};
  paint(c, sd_poly_fill, pts, 0.92f, 0.92f, 0.95f, 0.95f);
}

/* 5x7 font: capitals, digits and a few signs (a key's name can be any of them) */
static const struct { uint16_t ch; uint8_t rows[7]; } font[] = {
  {'A', {0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11}}, {'B', {0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E}},
  {'C', {0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E}}, {'D', {0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E}},
  {'E', {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F}}, {'F', {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10}},
  {'G', {0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F}}, {'H', {0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11}},
  {'I', {0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E}}, {'J', {0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C}},
  {'K', {0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11}}, {'L', {0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F}},
  {'M', {0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11}}, {'N', {0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11}},
  {'O', {0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E}}, {'P', {0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10}},
  {'Q', {0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D}}, {'R', {0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11}},
  {'S', {0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E}}, {'T', {0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04}},
  {'U', {0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E}}, {'V', {0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04}},
  {'W', {0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A}}, {'X', {0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11}},
  {'Y', {0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04}}, {'Z', {0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F}},
  {'0', {0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E}},
  {'1', {0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E}}, {'2', {0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F}},
  {'3', {0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E}}, {'4', {0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02}},
  {'5', {0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E}}, {'6', {0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E}},
  {'7', {0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08}}, {'8', {0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E}},
  {'9', {0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C}},
  {'/', {0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10}}, {'.', {0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C}},
  {'-', {0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00}}, {'+', {0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00}},
  {',', {0x00, 0x00, 0x00, 0x00, 0x0C, 0x04, 0x08}}, {';', {0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x04, 0x08}},
  {'\'', {0x0C, 0x04, 0x08, 0x00, 0x00, 0x00, 0x00}}, {'`', {0x08, 0x04, 0x02, 0x00, 0x00, 0x00, 0x00}},
  {'[', {0x0E, 0x08, 0x08, 0x08, 0x08, 0x08, 0x0E}}, {']', {0x0E, 0x02, 0x02, 0x02, 0x02, 0x02, 0x0E}},
  {'=', {0x00, 0x00, 0x1F, 0x00, 0x1F, 0x00, 0x00}}, {'\\', {0x10, 0x08, 0x08, 0x04, 0x02, 0x02, 0x01}},
  {'?', {0x0E, 0x11, 0x01, 0x02, 0x04, 0x00, 0x04}}, {':', {0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00}},
  {'*', {0x00, 0x04, 0x15, 0x0E, 0x15, 0x04, 0x00}},
  {'%', {0x18, 0x19, 0x02, 0x04, 0x08, 0x13, 0x03}}, {'!', {0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04}},
  {'(', {0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02}}, {')', {0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08}},
  {'"', {0x0A, 0x0A, 0x00, 0x00, 0x00, 0x00, 0x00}}, {'<', {0x02, 0x04, 0x08, 0x10, 0x08, 0x04, 0x02}},
  {'>', {0x08, 0x04, 0x02, 0x01, 0x02, 0x04, 0x08}},
  {0xB7 /* middle dot */, {0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00}},
  {0xBF /* inverted ? */, {0x04, 0x00, 0x04, 0x08, 0x10, 0x11, 0x0E}},
  {0xA1 /* inverted ! */, {0x04, 0x00, 0x04, 0x04, 0x04, 0x04, 0x04}},
  {0xD7 /* times */, {0x00, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x00}},
  {0xDF /* sharp s */, {0x0E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x16}},
  /* the arrow keys, as arrows (controls_key_label) */
  {'\x01', {0x04, 0x0E, 0x15, 0x04, 0x04, 0x04, 0x04}}, {'\x02', {0x04, 0x04, 0x04, 0x04, 0x15, 0x0E, 0x04}},
  {'\x03', {0x00, 0x04, 0x08, 0x1F, 0x08, 0x04, 0x00}}, {'\x04', {0x00, 0x04, 0x02, 0x1F, 0x02, 0x04, 0x00}},
};

/* the accented capitals: a base letter and a mark above (rows -3, -2) or below (rows 7, 8) it */
enum { M_GRAVE, M_ACUTE, M_CIRC, M_TILDE, M_DIAER, M_CEDIL };
static const uint8_t marks[6][4] = {   /* rows -3, -2, 7, 8 */
  [M_GRAVE] = {0x08, 0x04, 0, 0}, [M_ACUTE] = {0x02, 0x04, 0, 0}, [M_CIRC] = {0x04, 0x0A, 0, 0},
  [M_TILDE] = {0x0D, 0x16, 0, 0}, [M_DIAER] = {0x00, 0x0A, 0, 0}, [M_CEDIL] = {0, 0, 0x04, 0x08},
};
static const struct { uint16_t cp; char base; uint8_t mark; } composed[] = {
  {0xC0, 'A', M_GRAVE}, {0xC1, 'A', M_ACUTE}, {0xC2, 'A', M_CIRC}, {0xC3, 'A', M_TILDE}, {0xC4, 'A', M_DIAER},
  {0xC7, 'C', M_CEDIL}, {0xC8, 'E', M_GRAVE}, {0xC9, 'E', M_ACUTE}, {0xCA, 'E', M_CIRC}, {0xCB, 'E', M_DIAER},
  {0xCC, 'I', M_GRAVE}, {0xCD, 'I', M_ACUTE}, {0xCE, 'I', M_CIRC}, {0xCF, 'I', M_DIAER}, {0xD1, 'N', M_TILDE},
  {0xD2, 'O', M_GRAVE}, {0xD3, 'O', M_ACUTE}, {0xD4, 'O', M_CIRC}, {0xD5, 'O', M_TILDE}, {0xD6, 'O', M_DIAER},
  {0xD9, 'U', M_GRAVE}, {0xDA, 'U', M_ACUTE}, {0xDB, 'U', M_CIRC}, {0xDC, 'U', M_DIAER}, {0xDD, 'Y', M_ACUTE},
};

static const uint8_t *glyph(uint32_t ch) {
  for (size_t f = 0; f < sizeof font / sizeof *font; f++) if (font[f].ch == ch) return font[f].rows;
  return NULL;
}

static void put_dot(Cell c, int x, int y, int scale) {
  Cell d = {c.x + x - 2, c.y + y - 2, scale + 4, scale + 4};
  float b[] = {scale / 2.0f + 2, scale / 2.0f + 2, scale / 2.0f + 0.3f, scale / 2.0f + 0.3f, scale * 0.2f};
  paint(d, sd_rbox, b, 0.95f, 0.95f, 0.97f, 1);
}

/* the font's dots for s, scale atlas pixels each, from (x0, y0) in c; each dot painted over its own few pixels */
static void dots(Cell c, const char *s, int scale, int x0, int y0) {
  for (int i = 0; s[i]; i++) {
    const uint8_t *g = glyph((unsigned char)s[i]);
    if (!g) continue;
    for (int row = 0; row < 7; row++)
      for (int col = 0; col < 5; col++)
        if (g[row] & (0x10 >> col)) {
          int dx = x0 + (i * 6 + col) * scale, dy = y0 + row * scale;
          Cell d = {c.x + dx - 2, c.y + dy - 2, scale + 4, scale + 4};
          float b[] = {scale / 2.0f + 2, scale / 2.0f + 2, scale / 2.0f + 0.3f, scale / 2.0f + 0.3f, scale * 0.2f};
          paint(d, sd_rbox, b, 0.95f, 0.95f, 0.97f, 1);
        }
  }
}

/* the PlayStation controller's body: a wide rounded body and two grips, dark with a light edge, and the two hollows
 * the pad and the face buttons sit in. In "pad units": the controller picture is drawn from them (overlay_pad). */
static float sd_psx(float x, float y, const float *p) {
  (void)p;
  float body[] = {320, 165, 250, 100, 80};
  return fminf(sd_rbox(x, y, body), fminf(seg(x, y, 150, 210, 112, 300) - 58, seg(x, y, 490, 210, 528, 300) - 58));
}
static float sd_psx_line(float x, float y, const float *p) { return fabsf(sd_psx(x, y, p)) - p[0] / 2; }

static void draw_pad_body(Cell c) {
  float w[] = {6};
  paint(c, sd_psx, w, 0.17f, 0.18f, 0.21f, 0.96f);
  float h1[] = {165, 160, 84}, h2[] = {475, 160, 84}, mid[] = {320, 205, 62, 26, 26};
  paint(c, sd_disc, h1, 0.1f, 0.1f, 0.12f, 1); paint(c, sd_disc, h2, 0.1f, 0.1f, 0.12f, 1);
  paint(c, sd_rbox, mid, 0.1f, 0.1f, 0.12f, 0.8f);
  paint(c, sd_psx_line, w, 0.8f, 0.81f, 0.86f, 1);
}

/* shelf packing from y = 1024, below the pictures */
static struct { int x, y, rowh; } shelf = {0, 1024, 0};
static Cell shelf_alloc(int w, int h) {
  if (shelf.x + w > AW) { shelf.y += shelf.rowh; shelf.x = 0; shelf.rowh = 0; }
  Cell c = {shelf.x, shelf.y, w, h};
  shelf.x += w;
  if (h > shelf.rowh) shelf.rowh = h;
  return c;
}
static void shelf_newrow(void) { if (shelf.x) { shelf.y += shelf.rowh; shelf.x = 0; shelf.rowh = 0; } }

static void latin_dots(Cell c, const uint8_t *rows, int row0) {   /* 5-dot rows from row index row0 (may be negative) */
  for (int r = 0; r < 7; r++)
    for (int col = 0; col < 5; col++)
      if (rows[r] & (0x10 >> col)) put_dot(c, 9 + col * WORD_SCALE, 19 + (row0 + r) * WORD_SCALE, WORD_SCALE);
}

static int cjk_cmp(const void *a, const void *b) {
  const LangGlyph *x = &lang_cjk[*(const int *)a], *y = &lang_cjk[*(const int *)b];
  return x->cp != y->cp ? (x->cp < y->cp ? -1 : 1) : (int)x->cls - (int)y->cls;
}

static void draw_glyphs(void) {
  for (size_t f = 0; f < sizeof font / sizeof *font; f++) {
    if (font[f].ch >= 256) continue;
    Cell c = shelf_alloc(LAT_W, LAT_H);
    latin_cells[font[f].ch] = c;
    latin_dots(c, font[f].rows, 0);
  }
  for (size_t f = 0; f < sizeof composed / sizeof *composed; f++) {
    const uint8_t *base = glyph((unsigned char)composed[f].base);
    if (!base) continue;
    Cell c = shelf_alloc(LAT_W, LAT_H);
    latin_cells[composed[f].cp] = c;
    latin_dots(c, base, 0);
    const uint8_t *m = marks[composed[f].mark];
    latin_dots(c, (uint8_t[7]){m[0], m[1], 0, 0, 0, 0, 0}, -3);
    latin_dots(c, (uint8_t[7]){m[2], m[3], 0, 0, 0, 0, 0}, 7);
  }
  shelf_newrow();
  int n = lang_cjk_count;
  cjk_cells = calloc((size_t)n, sizeof *cjk_cells);
  cjk_order = malloc((size_t)n * sizeof *cjk_order);
  for (int i = 0; cjk_cells && cjk_order && i < n; i++) {
    cjk_order[i] = i;
    Cell c = shelf_alloc(CJK_CELL, CJK_CELL);
    if (c.y + c.h > THUMB_Y0) { SDL_Log("overlay: no room for the character U+%04X", (unsigned)lang_cjk[i].cp); continue; }
    cjk_cells[i] = c;
    for (int r = 0; r < 12; r++)
      for (int col = 0; col < 12; col++)
        if (lang_cjk[i].rows[r] & (0x800 >> col)) put_dot(c, 2 + col * CJK_DOT, 2 + r * CJK_DOT, CJK_DOT);
  }
  if (cjk_order) qsort(cjk_order, (size_t)n, sizeof *cjk_order, cjk_cmp);
  shelf_newrow();
  /* then the controller's body */
  pad_body = (Cell){0, shelf.y, 640, 370};
  if (pad_body.y + pad_body.h > THUMB_Y0) SDL_Log("overlay: no room for the controller");
  else draw_pad_body(pad_body);
  SDL_Log("overlay: atlas rows used up to %d of %d (thumbnails from %d)", pad_body.y + pad_body.h, AH, THUMB_Y0);
}

static void text(Cell c, const char *s) {
  int n = (int)strlen(s), scale = (c.w - 40) / (n * 6);
  if (scale > 6) scale = 6;
  int tw = (n * 6 - 1) * scale;
  dots(c, s, scale, (c.w - tw) / 2, (c.h - 7 * scale) / 2);
}

static void pill(Cell c, const char *label) {
  float b[] = {c.w / 2.0f, c.h / 2.0f, c.w / 2.0f - 6, c.h / 2.0f - 6, c.h / 2.0f - 6},
        line[] = {c.w / 2.0f, c.h / 2.0f, c.w / 2.0f - 7, c.h / 2.0f - 7, c.h / 2.0f - 7, 4};
  paint(c, sd_rbox, b, 0.08f, 0.08f, 0.1f, 0.55f);
  paint(c, sd_rbox_line, line, 1, 1, 1, 0.7f);
  text(c, label);
}

static void draw_atlas(void) {
  pix = calloc((size_t)AW * AH, 4);
  const float W = 7;   /* symbol stroke */
  /* the four face buttons, in the PlayStation's colours */
  for (int i = I_TRI; i <= I_RIGHT; i++) button_base(cells[i]);
  { Cell c = cells[I_TRI]; float t[] = {3, 64, 36, 90, 82, 38, 82, W}; paint(c, sd_poly_line, t, 0.35f, 0.9f, 0.7f, 1); }
  { Cell c = cells[I_CIRCLE]; float r[] = {64, 64, 25, W}; paint(c, sd_ring, r, 1, 0.42f, 0.48f, 1); }
  { Cell c = cells[I_CROSS]; float a[] = {42, 42, 86, 86, W}, b[] = {86, 42, 42, 86, W};
    paint(c, sd_seg, a, 0.5f, 0.68f, 1, 1); paint(c, sd_seg, b, 0.5f, 0.68f, 1, 1); }
  { Cell c = cells[I_SQUARE]; float s[] = {64, 64, 22, 22, 2, W}; paint(c, sd_rbox_line, s, 0.95f, 0.55f, 0.85f, 1); }
  arrow(cells[I_UP], -1.5707963f); arrow(cells[I_DOWN], 1.5707963f);
  arrow(cells[I_LEFT], 3.1415927f); arrow(cells[I_RIGHT], 0);
  /* the pad: a cross with an arrow in each arm */
  { Cell c = cells[I_DPAD];
    float fill[] = {128, 128, 118, 40, 14}, line[] = {128, 128, 117, 39, 13, 4};
    paint(c, sd_cross, fill, 0.08f, 0.08f, 0.1f, 0.55f);
    paint(c, sd_cross_line, line, 1, 1, 1, 0.7f);
    for (int k = 0; k < 4; k++) {
      float a = k * 1.5707963f, ca = cosf(a), sa = sinf(a), cx = 128 + ca * 80, cy = 128 + sa * 80, r = 18;
      float pts[] = {3, cx + ca * r, cy + sa * r, cx - ca * r * 0.6f - sa * r, cy - sa * r * 0.6f + ca * r,
                     cx - ca * r * 0.6f + sa * r, cy - sa * r * 0.6f - ca * r};
      paint(c, sd_poly_fill, pts, 0.92f, 0.92f, 0.95f, 0.9f);
    }
  }
  { Cell c = cells[I_STICK];   /* the joystick's base: a dark disc, a ring, and a faint ring half way */
    float fill[] = {80, 80, 76}, line[] = {80, 80, 75, 4}, mid[] = {80, 80, 36, 2};
    paint(c, sd_disc, fill, 0.08f, 0.08f, 0.1f, 0.55f);
    paint(c, sd_ring, line, 1, 1, 1, 0.7f);
    paint(c, sd_ring, mid, 1, 1, 1, 0.25f); }
  { Cell c = cells[I_KNOB]; float d[] = {48, 48, 44}, r[] = {48, 48, 43, 4};
    paint(c, sd_disc, d, 0.55f, 0.58f, 0.68f, 0.5f);
    paint(c, sd_ring, r, 1, 1, 1, 0.65f); }
  pill(cells[I_L1], "L1"); pill(cells[I_L2], "L2"); pill(cells[I_R1], "R1"); pill(cells[I_R2], "R2");
  pill(cells[I_SELECT], "SELECT"); pill(cells[I_START], "START");
  { Cell c = cells[I_PANEL]; float b[] = {32, 32, 32, 32, 0}; paint(c, sd_rbox, b, 0, 0, 0, 1); }
  { Cell c = cells[I_DOT]; float d[] = {16, 16, 12}; paint(c, sd_disc, d, 1, 1, 1, 1); }
  { Cell c = cells[I_GLOW];   /* smooth all the way out: drawn big, a hard edge shows its steps */
    for (int y = 0; y < c.h; y++)
      for (int x = 0; x < c.w; x++) {
        float dx = (x + 0.5f) / c.w * 2 - 1, dy = (y + 0.5f) / c.h * 2 - 1, t = clampf(1 - hypotf(dx, dy), 0, 1);
        uint8_t v = (uint8_t)(255 * t * t * (3 - 2 * t));
        uint8_t *d = pix + ((size_t)(c.y + y) * AW + c.x + x) * 4;
        d[0] = d[1] = d[2] = d[3] = v;
      } }
  { Cell c = cells[I_WHITE]; float b[] = {8, 8, 8, 8, 0}; paint(c, sd_rbox, b, 1, 1, 1, 1); }
  { Cell c = cells[I_MENU]; button_base(c);
    for (int i = 0; i < 3; i++) { float s[] = {44, 46 + i * 18.0f, 84, 46 + i * 18.0f, 7}; paint(c, sd_seg, s, 0.92f, 0.92f, 0.95f, 0.95f); } }
  { Cell c = cells[I_FF]; button_base(c);
    float t1[] = {3, 34, 40, 34, 88, 66, 64}, t2[] = {3, 62, 40, 62, 88, 94, 64};
    paint(c, sd_poly_fill, t1, 0.98f, 0.84f, 0.32f, 0.96f);
    paint(c, sd_poly_fill, t2, 0.98f, 0.84f, 0.32f, 0.96f); }
  { Cell c = cells[I_TURBO]; button_base(c);
    float b1[] = {3, 72, 26, 42, 68, 66, 68}, b2[] = {3, 56, 102, 86, 60, 62, 60};
    paint(c, sd_poly_fill, b1, 1.0f, 0.45f, 0.62f, 0.98f);
    paint(c, sd_poly_fill, b2, 1.0f, 0.45f, 0.62f, 0.98f); }
  pill(cells[I_L2_T], "L2"); pill(cells[I_R2_T], "R2");
  { Cell c = cells[I_SEL_C]; button_base(c); text(c, "SEL"); }
  { Cell c = cells[I_STA_C]; button_base(c); text(c, "STA"); }
  { Cell c = cells[I_DISK]; button_base(c);
    float body[] = {64, 64, 24, 24, 4, 5}, shut[] = {68, 50, 12, 7, 1.5f}, lab[] = {64, 78, 15, 9, 2, 4};
    paint(c, sd_rbox_line, body, 0.48f, 0.88f, 1.0f, 0.96f);
    paint(c, sd_rbox, shut, 0.48f, 0.88f, 1.0f, 0.96f);
    paint(c, sd_rbox_line, lab, 0.48f, 0.88f, 1.0f, 0.96f); }
  { Cell c = cells[I_QSAVE]; button_base(c);
    float ring[] = {64, 64, 57, 5}; paint(c, sd_ring, ring, 0.35f, 0.92f, 0.58f, 0.95f);
    text(c, "SV"); }
  { Cell c = cells[I_QLOAD]; button_base(c);
    float ring[] = {64, 64, 57, 5}; paint(c, sd_ring, ring, 0.48f, 0.78f, 1.0f, 0.95f);
    text(c, "LD"); }
  draw_menu_pictures();
  draw_glyphs();
}

/* ---- setup ---- */
static GLuint shader(GLenum type, const char *src) {
  GLuint s = g.CreateShader(type);
  g.ShaderSource(s, 1, &src, NULL);
  g.CompileShader(s);
  GLint ok = 0; g.GetShaderiv(s, 0x8B81 /* GL_COMPILE_STATUS */, &ok);
  if (!ok) { char log[512]; g.GetShaderInfoLog(s, sizeof log, NULL, log); SDL_Log("overlay shader: %s", log); }
  return s;
}

bool overlay_init(void) {
#define L(n) if (!(g.n = (o_##n)SDL_GL_GetProcAddress("gl" #n))) { SDL_Log("overlay: no gl%s", #n); return false; }
  L(CreateShader) L(ShaderSource) L(CompileShader) L(GetShaderiv) L(GetShaderInfoLog) L(CreateProgram) L(AttachShader)
  L(BindAttribLocation) L(LinkProgram) L(GetProgramiv) L(UseProgram) L(GetUniformLocation) L(Uniform1i)
  L(GenVertexArrays) L(BindVertexArray) L(GenBuffers) L(BindBuffer) L(BufferData) L(VertexAttribPointer)
  L(EnableVertexAttribArray) L(DrawArrays) L(Enable) L(Disable) L(IsEnabled) L(BlendFuncSeparate)
  L(BlendEquationSeparate) L(GetIntegerv) L(ActiveTexture) L(GenTextures) L(BindTexture) L(TexImage2D)
  L(TexParameteri) L(PixelStorei) L(ColorMask) L(TexSubImage2D)
#undef L
#ifdef HORIZON_GLES
  const char *head = "#version 300 es\nprecision mediump float;\n";
#else
  const char *head = "#version 330 core\n";
#endif
  char vs[512], fs[512];
  SDL_snprintf(vs, sizeof vs, "%sin vec2 p; in vec2 t; in vec4 c; out vec2 vt; out vec4 vc;\n"
               "void main() { gl_Position = vec4(p, 0.0, 1.0); vt = t; vc = c; }\n", head);
  SDL_snprintf(fs, sizeof fs, "%sin vec2 vt; in vec4 vc; uniform sampler2D s; out vec4 o;\n"
               "void main() { o = texture(s, vt) * vc; }\n", head);
  program = g.CreateProgram();
  g.AttachShader(program, shader(0x8B31 /* GL_VERTEX_SHADER */, vs));
  g.AttachShader(program, shader(0x8B30 /* GL_FRAGMENT_SHADER */, fs));
  g.BindAttribLocation(program, 0, "p"); g.BindAttribLocation(program, 1, "t"); g.BindAttribLocation(program, 2, "c");
  g.LinkProgram(program);
  GLint ok = 0; g.GetProgramiv(program, 0x8B82 /* GL_LINK_STATUS */, &ok);
  if (!ok) { SDL_Log("overlay: the shader did not link"); return false; }

  GLint old_prog, old_vao, old_buf, old_tex, old_unit;
  g.GetIntegerv(GL_CURRENT_PROGRAM, &old_prog); g.GetIntegerv(GL_VERTEX_ARRAY_BINDING, &old_vao);
  g.GetIntegerv(GL_ARRAY_BUFFER_BINDING, &old_buf); g.GetIntegerv(GL_ACTIVE_TEXTURE, &old_unit);
  g.ActiveTexture(GL_TEXTURE0); g.GetIntegerv(GL_TEXTURE_BINDING_2D, &old_tex);
  g.UseProgram(program); g.Uniform1i(g.GetUniformLocation(program, "s"), 0);
  g.GenVertexArrays(1, &vao); g.BindVertexArray(vao);
  g.GenBuffers(1, &vbo); g.BindBuffer(GL_ARRAY_BUFFER, vbo);
  g.VertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 8 * sizeof(float), (void *)0);
  g.VertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 8 * sizeof(float), (void *)(2 * sizeof(float)));
  g.VertexAttribPointer(2, 4, GL_FLOAT, GL_FALSE, 8 * sizeof(float), (void *)(4 * sizeof(float)));
  g.EnableVertexAttribArray(0); g.EnableVertexAttribArray(1); g.EnableVertexAttribArray(2);
  draw_atlas();
  g.GenTextures(1, &atlas); g.BindTexture(GL_TEXTURE_2D, atlas);
  g.PixelStorei(GL_UNPACK_ALIGNMENT, 4);
  g.TexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, AW, AH, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
  g.TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
  g.TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
  free(pix); pix = NULL;
  g.UseProgram(old_prog); g.BindVertexArray(old_vao); g.BindBuffer(GL_ARRAY_BUFFER, old_buf);
  g.BindTexture(GL_TEXTURE_2D, old_tex); g.ActiveTexture(old_unit);
  ready = true;
  return true;
}

/* ---- the touch pad ---- */
bool touch_shown, overlay_menu_tapped;
static struct { SDL_FingerID id; float x, y; bool down; } fingers[10];
static uint16_t touch_now;

typedef struct { int icon, id; float x, y, w, h; } Control;   /* centre and size, in pixels */
static Control controls[16];
static int ncontrols;
static float dpad_x, dpad_y, dpad_r, stick_x, stick_y, stick_r, unit;

int overlay_touch_size = 100, overlay_touch_alpha = 75;
int overlay_touch_stick = 2;   /* 0 D-pad, 1 joystick, 2 both (settings.txt "stick") */
bool overlay_ff_active, overlay_ff_locked;
uint16_t overlay_turbo_mask, overlay_turbo_fired;
int overlay_turbo_frames = 3;
int overlay_qs_action;
static Control popout[2];
static bool disk_open;
static int stick_finger = -1;   /* the finger that holds the joystick: it keeps it wherever it slides */
static float stick_dx, stick_dy;   /* the knob's place from the base, in fractions of its radius (-1..1) */
static SDL_FingerID ff_finger, turbo_finger;
static bool ff_finger_down, ff_just_locked, ff_consumed_unlock, turbo_finger_down;
static Uint32 ff_down_ms, ff_last_tap_ms;
static uint16_t turbo_assign_prev;
#define TURBO_ELIGIBLE ((1u << RETRO_DEVICE_ID_JOYPAD_X) | (1u << RETRO_DEVICE_ID_JOYPAD_B) | \
                        (1u << RETRO_DEVICE_ID_JOYPAD_Y) | (1u << RETRO_DEVICE_ID_JOYPAD_A) | \
                        (1u << RETRO_DEVICE_ID_JOYPAD_L) | (1u << RETRO_DEVICE_ID_JOYPAD_R) | \
                        (1u << RETRO_DEVICE_ID_JOYPAD_L2) | (1u << RETRO_DEVICE_ID_JOYPAD_R2))

/* the layout the player chose (EDIT LAYOUT): for each shape of window (landscape, portrait) and each control (0..9 the
 * PS1 buttons in controls[] order, 10 the stick / single directional pad, 11 FF, 12 TURBO, 13 lower D-pad in dual mode,
 * 14 MENU, 15 DISK) where it sits (a fraction of the window, once moved), its own size (a multiplier; 0 is 1). */
#define NITEMS 16
typedef struct { bool set; float x, y, scale; } Item;
static Item items[2][NITEMS];
float overlay_pic_bottom, overlay_safe_top, overlay_safe_bottom;
bool overlay_edit, overlay_edit_ended;
static int sel = -1;
static float item_scale(const Item *it) { return it->scale > 0 ? it->scale : 1; }

static void layout(int ww, int wh) {
  const bool portrait = ww < wh;
  const float W = (float)ww, H = (float)wh;
  const float s0 = portrait ? W : H;   /* size by the narrower side */
  unit = s0;
  const float sc = overlay_touch_size / 100.0f;
  const bool dual = overlay_touch_stick == 2;
  float b, off, pw, pw2, ph, util, ff_sz;
  float fx, fy, sh_y, bot_y, l1_x, l2_x, r1_x, r2_x;
  float sel_x, men_x, dsk_x, trb_x, sta_x, ff_x, ff_y;

  if (!portrait) {
    /* Anchor controls to edges in s0 units so thumb reach stays consistent from 4:3 tablets to 21:9 phones,
     * adding a gentle horizontal inset on wide phones to keep clear of punch-hole cameras and the Dynamic Island. */
    float t_wide = clampf((W / s0 - 1.65f) / 0.35f, 0.0f, 1.0f);
    float col_x = (0.195f + 0.056f * t_wide) * s0;
    b = 0.124f * s0 * sc; off = 0.132f * s0 * sc;
    stick_r = 0.150f * s0 * sc; dpad_r = 0.150f * s0 * sc;
    pw = 0.171f * s0 * sc; pw2 = pw * (108.0f / 192.0f); ph = 0.072f * s0 * sc;
    util = 0.068f * s0 * sc; ff_sz = 0.115f * s0 * sc;

    sh_y = clampf(0.078f * s0, ph * 0.65f, 0.11f * s0);
    bot_y = clampf(0.927f * s0, s0 - 0.10f * s0, s0 - util * 0.65f);
    fx = W - col_x; fy = 0.383f * s0;
    if (dual) {
      stick_x = col_x; stick_y = 0.383f * s0;
      dpad_x = col_x; dpad_y = 0.720f * s0;
      float top_edge = sh_y + ph * 0.5f + 0.025f * s0;
      float bot_edge = bot_y - util * 0.5f - 0.025f * s0;
      float min_sep = stick_r + dpad_r + 0.025f * s0;
      if (dpad_y - stick_y < min_sep) {
        float mid = (stick_y + dpad_y) * 0.5f;
        stick_y = mid - min_sep * 0.5f; dpad_y = mid + min_sep * 0.5f;
      }
      if (stick_y - stick_r < top_edge) {
        float sh = top_edge - (stick_y - stick_r);
        stick_y += sh; dpad_y += sh;
      }
      if (dpad_y + dpad_r > bot_edge) {
        float avail = bot_edge - top_edge - 0.025f * s0;
        if (stick_r + dpad_r > avail * 0.5f) {
          float k = clampf(avail / (2.0f * (stick_r + dpad_r)), 0.70f, 1.0f);
          stick_r *= k; dpad_r *= k;
        }
        dpad_y = bot_edge - dpad_r; stick_y = top_edge + stick_r;
      }
    } else {
      dpad_x = col_x; dpad_y = 0.550f * s0;
      stick_x = dpad_x; stick_y = dpad_y;
    }
    ff_x = fx; ff_y = 0.753f * s0;
    float cross_bot = fy + off + b * 0.5f + 0.02f * s0;
    if (ff_y - ff_sz * 0.5f < cross_bot) ff_y = cross_bot + ff_sz * 0.5f;
    if (ff_y + ff_sz * 0.5f > bot_y - util * 0.5f - 0.02f * s0)
      ff_y = bot_y - util * 0.5f - 0.02f * s0 - ff_sz * 0.5f;

    float sh_gap = fmaxf(0.020f * s0, 0.014f * s0 * sc);
    l1_x = fmaxf(col_x - 0.042f * s0, 0.02f * s0 + pw * 0.5f);
    l2_x = l1_x + (pw + pw2) * 0.5f + sh_gap;
    r1_x = W - l1_x; r2_x = W - l2_x;

    float ugap_l = fmaxf(0.118f * s0, util * 1.25f);
    float ugap_r = fmaxf(0.108f * s0, util * 1.25f);
    sel_x = col_x - ugap_l * 0.5f; men_x = col_x + ugap_l * 0.5f;
    trb_x = fx; dsk_x = trb_x - ugap_r; sta_x = trb_x + ugap_r;
    if (sel_x < util * 0.65f) { float sh = util * 0.65f - sel_x; sel_x += sh; men_x += sh; }
    if (sta_x > W - util * 0.65f) { float sh = sta_x - (W - util * 0.65f); dsk_x -= sh; trb_x -= sh; sta_x -= sh; }
    float pad_r = fmaxf(stick_r, dpad_r);
    if (col_x - pad_r < 0.015f * s0) {
      float sh = 0.015f * s0 - (col_x - pad_r);
      stick_x += sh; dpad_x += sh; fx -= sh; ff_x -= sh;
    }
    if (fx + off + b * 0.5f > W - 0.015f * s0) {
      float sh = (fx + off + b * 0.5f) - (W - 0.015f * s0);
      fx -= sh; ff_x -= sh; trb_x -= sh; dsk_x -= sh; sta_x -= sh;
    }
  } else {
    /* Portrait: lay out below the picture (overlay_pic_bottom) and above the home bar (overlay_safe_bottom).
     * Compact proportionally on shorter phones; on ultra-short portrait screens (e.g. 3:4 tablets), cap compaction
     * at 0.68 and gently shift upward over the picture's lower margin so buttons stay tappable and none are hidden. */
    float zone = overlay_pic_bottom > 0 ? overlay_pic_bottom : overlay_safe_top + W * 0.75f;
    float top_lim = zone + 0.03f * W;
    float bot_lim = H - overlay_safe_bottom - 0.03f * W;
    float avail_h = bot_lim - top_lim;
    float ref_h = 1.12f * W;
    float fit = clampf(avail_h / ref_h, 0.68f, 1.0f);
    float block_h = ref_h * fit;
    float block_top;
    if (avail_h > block_h) {
      block_top = top_lim + (avail_h - block_h) * 0.25f;
      block_h += (avail_h - block_h) * 0.45f;
    } else {
      block_top = bot_lim - block_h;
    }
    float ps = W * fit * sc;
    b = 0.124f * ps; off = 0.132f * ps;
    stick_r = 0.134f * ps; dpad_r = 0.155f * ps;
    pw = 0.186f * ps; pw2 = pw * (108.0f / 192.0f); ph = 0.078f * ps;
    util = 0.068f * ps; ff_sz = 0.133f * ps;

    sh_y = block_top + 0.055f * block_h;
    float row_mid = block_top + 0.36f * block_h;
    float row_low = block_top + 0.74f * block_h;
    bot_y = block_top + 0.96f * block_h;

    if (dual) {
      float min_sep = stick_r + dpad_r + 0.02f * W;
      if (row_low - row_mid < min_sep) {
        float k = clampf((bot_y - util * 0.6f - (sh_y + ph * 0.6f) - 0.05f * W) / (2.0f * (stick_r + dpad_r)), 0.72f, 1.0f);
        stick_r *= k; dpad_r *= k;
      }
    }
    float col_l = fmaxf(0.248f * W, fmaxf(stick_r, dpad_r) + 0.015f * W);
    float col_r = fminf(0.752f * W, W - (off + b * 0.5f + 0.015f * W));
    fx = col_r; fy = row_mid;
    if (dual) { stick_x = col_l; stick_y = row_mid; dpad_x = col_l; dpad_y = row_low; }
    else { dpad_x = col_l; dpad_y = row_mid; stick_x = dpad_x; stick_y = dpad_y; }
    ff_x = col_r; ff_y = row_low;

    float sh_gap = fmaxf(0.022f * W, 0.015f * ps);
    l1_x = fmaxf(0.147f * W, 0.02f * W + pw * 0.5f);
    l2_x = l1_x + (pw + pw2) * 0.5f + sh_gap;
    r1_x = W - l1_x; r2_x = W - l2_x;

    float ugap = fmaxf(0.109f * W, util * 1.28f);
    sel_x = col_l - ugap * 0.5f; men_x = col_l + ugap * 0.5f;
    trb_x = col_r; dsk_x = trb_x - ugap; sta_x = trb_x + ugap;
    if (sta_x > W - util * 0.65f) { float sh = sta_x - (W - util * 0.65f); dsk_x -= sh; trb_x -= sh; sta_x -= sh; }
  }

  Control c[] = {
    {I_TRI, RETRO_DEVICE_ID_JOYPAD_X, fx, fy - off, b, b}, {I_CROSS, RETRO_DEVICE_ID_JOYPAD_B, fx, fy + off, b, b},
    {I_SQUARE, RETRO_DEVICE_ID_JOYPAD_Y, fx - off, fy, b, b}, {I_CIRCLE, RETRO_DEVICE_ID_JOYPAD_A, fx + off, fy, b, b},
    {I_L2_T, RETRO_DEVICE_ID_JOYPAD_L2, l2_x, sh_y, pw2, ph},
    {I_L1, RETRO_DEVICE_ID_JOYPAD_L, l1_x, sh_y, pw, ph},
    {I_R2_T, RETRO_DEVICE_ID_JOYPAD_R2, r2_x, sh_y, pw2, ph},
    {I_R1, RETRO_DEVICE_ID_JOYPAD_R, r1_x, sh_y, pw, ph},
    {I_SEL_C, RETRO_DEVICE_ID_JOYPAD_SELECT, sel_x, bot_y, util, util},
    {I_STA_C, RETRO_DEVICE_ID_JOYPAD_START, sta_x, bot_y, util, util},
    {I_FF, -2, ff_x, ff_y, ff_sz, ff_sz},      /* 3X hold / double-tap lock fast-forward */
    {I_TURBO, -3, trb_x, bot_y, util, util},   /* Hold-Turbo modifier */
    {I_DISK, -4, dsk_x, bot_y, util, util},    /* Quick Save/Load popout toggle (item 15) */
    {I_MENU, -1, men_x, bot_y, util, util},    /* Horizon Play's menu: always last in controls[], movable via item 14 */
  };
  ncontrols = (int)(sizeof c / sizeof *c);
  memcpy(controls, c, sizeof c);
  Item *it = items[portrait];
  for (int i = 0; i < 10; i++) {
    float k = item_scale(&it[i]);
    controls[i].w *= k; controls[i].h *= k;
    if (it[i].set) { controls[i].x = it[i].x * ww; controls[i].y = it[i].y * wh; }
  }
  { float k = item_scale(&it[11]); controls[10].w *= k; controls[10].h *= k;
    if (it[11].set) { controls[10].x = it[11].x * ww; controls[10].y = it[11].y * wh; } }
  { float k = item_scale(&it[12]); controls[11].w *= k; controls[11].h *= k;
    if (it[12].set) { controls[11].x = it[12].x * ww; controls[11].y = it[12].y * wh; } }
  { float k = item_scale(&it[15]); controls[12].w *= k; controls[12].h *= k;
    if (it[15].set) { controls[12].x = it[15].x * ww; controls[12].y = it[15].y * wh; } }
  { float k = item_scale(&it[14]); controls[13].w *= k; controls[13].h *= k;
    if (it[14].set) { controls[13].x = it[14].x * ww; controls[13].y = it[14].y * wh; } }
  /* Popout SAVE (up-left) and LOAD (left) anchored to DISK size so spacing holds across aspect ratios */
  { float pw_p = controls[12].w, ph_p = controls[12].h, step = pw_p * 1.38f;
    float sv_x = clampf(controls[12].x - step * 0.45f, pw_p * 0.5f, W - pw_p * 0.5f);
    float sv_y = clampf(controls[12].y - step * 0.95f, ph_p * 0.5f, H - ph_p * 0.5f);
    float ld_x = clampf(controls[12].x - step, pw_p * 0.5f, W - pw_p * 0.5f);
    float ld_y = clampf(controls[12].y, ph_p * 0.5f, H - ph_p * 0.5f);
    popout[0] = (Control){I_QSAVE, -5, sv_x, sv_y, pw_p, ph_p};
    popout[1] = (Control){I_QLOAD, -6, ld_x, ld_y, pw_p, ph_p}; }
  if (dual) {
    stick_r *= item_scale(&it[10]);
    if (it[10].set) { stick_x = it[10].x * ww; stick_y = it[10].y * wh; }
    dpad_r *= item_scale(&it[13]);
    if (it[13].set) { dpad_x = it[13].x * ww; dpad_y = it[13].y * wh; }
  } else {
    dpad_r *= item_scale(&it[10]);
    if (it[10].set) { dpad_x = it[10].x * ww; dpad_y = it[10].y * wh; }
    stick_x = dpad_x; stick_y = dpad_y; stick_r = dpad_r;
  }
}

static uint16_t bits_at(float x, float y) {
  uint16_t bits = 0;
  float dx = x - dpad_x, dy = y - dpad_y, d = hypotf(dx, dy);
  float reach_d = overlay_touch_stick == 2 ? dpad_r * 1.25f : dpad_r * 1.5f;
  if ((overlay_touch_stick != 1) && d < reach_d && d > dpad_r * 0.15f) {   /* eight ways: 45-degree sectors around each axis */
    float a = atan2f(dy, dx) * 180 / 3.1415927f;
    if (a > -67.5f && a < 67.5f) bits |= 1u << RETRO_DEVICE_ID_JOYPAD_RIGHT;
    if (a > 112.5f || a < -112.5f) bits |= 1u << RETRO_DEVICE_ID_JOYPAD_LEFT;
    if (a > 22.5f && a < 157.5f) bits |= 1u << RETRO_DEVICE_ID_JOYPAD_DOWN;
    if (a < -22.5f && a > -157.5f) bits |= 1u << RETRO_DEVICE_ID_JOYPAD_UP;
    return bits;
  }
  /* the nearest control within reach (face buttons reach a little past their circle) */
  int best = -1; float best_d = 1e9f;
  for (int i = 0; i < ncontrols; i++) {
    Control *c = &controls[i];
    float ex = fmaxf(fabsf(x - c->x) - c->w / 2, 0), ey = fmaxf(fabsf(y - c->y) - c->h / 2, 0), e = hypotf(ex, ey);
    float reach = c->icon <= I_SQUARE ? 0.02f * unit : 0.025f * unit;
    if (e <= reach && hypotf(x - c->x, y - c->y) < best_d) { best = i; best_d = hypotf(x - c->x, y - c->y); }
  }
  if (best >= 0 && controls[best].id >= 0) bits |= 1u << controls[best].id;
  return bits;
}

static Uint32 mouse_at;
static bool mouse_seen, cursor_hidden;
#define MOUSE_SHOW_MS 2000
#define MOUSE_FADE_MS 500

/* how much of the menu button a moved mouse shows (1 for MOUSE_SHOW_MS, then fading out), and the cursor with it */
static float mouse_shown(void) {
  Uint32 idle = mouse_seen ? SDL_GetTicks() - mouse_at : MOUSE_SHOW_MS + MOUSE_FADE_MS;
  bool hide = idle >= MOUSE_SHOW_MS + MOUSE_FADE_MS && !menu_open && remap_step < 0;
  if (hide != cursor_hidden) { cursor_hidden = hide; SDL_ShowCursor(hide ? SDL_DISABLE : SDL_ENABLE); }
  if (idle <= MOUSE_SHOW_MS) return 1;
  return idle >= MOUSE_SHOW_MS + MOUSE_FADE_MS ? 0 : 1 - (float)(idle - MOUSE_SHOW_MS) / MOUSE_FADE_MS;
}

/* ---- EDIT LAYOUT: drag a control to move it; the buttons in the middle change the chosen one ---- */
enum { TB_SMALLER, TB_BIGGER, TB_SPLIT, TB_RESET, TB_DONE, TB_COUNT };
/* controls that move and grow together until SPLIT: the four face buttons, L2 and L1, R2 and R1 */
#define NGROUPS 3
static const int group_first[NGROUPS] = {0, 4, 6}, group_len[NGROUPS] = {4, 2, 2};
static bool split[2][NGROUPS];
static int group_of(int i) { for (int g = 0; g < NGROUPS; g++) if (i >= group_first[g] && i < group_first[g] + group_len[g]) return g; return -1; }
/* the controls an edit of i reaches: its whole group, or only itself (a split group, or one with no group) */
static int members(int i, int o, int out[4]) {
  int g = group_of(i);
  if (g < 0 || split[o][g]) { out[0] = i; return 1; }
  for (int k = 0; k < group_len[g]; k++) out[k] = group_first[g] + k;
  return group_len[g];
}
static bool dragging;
static SDL_FingerID drag_id;
static float drag_dx, drag_dy;

static void toolbar_box(int k, int ww, int wh, float *cx, float *cy, float *w, float *h) {
  *cx = ww / 2.0f + (k - (TB_COUNT - 1) / 2.0f) * 0.175f * unit; *cy = wh * 0.52f; *w = 0.16f * unit; *h = 0.12f * unit;
}

static void item_box(int i, float *x, float *y, float *w, float *h) {   /* item i's centre and size now */
  if (i < 10) { *x = controls[i].x; *y = controls[i].y; *w = controls[i].w; *h = controls[i].h; }
  else if (i == 10) {
    if (overlay_touch_stick == 2) { *x = stick_x; *y = stick_y; *w = *h = stick_r * 2; }
    else { *x = dpad_x; *y = dpad_y; *w = *h = dpad_r * 2; }
  } else if (i == 11) { *x = controls[10].x; *y = controls[10].y; *w = controls[10].w; *h = controls[10].h; }
  else if (i == 12) { *x = controls[11].x; *y = controls[11].y; *w = controls[11].w; *h = controls[11].h; }
  else if (i == 13) { *x = dpad_x; *y = dpad_y; *w = *h = dpad_r * 2; }
  else if (i == 14) { *x = controls[13].x; *y = controls[13].y; *w = controls[13].w; *h = controls[13].h; }
  else { *x = controls[12].x; *y = controls[12].y; *w = controls[12].w; *h = controls[12].h; }
}

/* the control's place is kept from now on (a size change would otherwise move a default place) */
static void pin(int i, int ww, int wh) {
  float x, y, w, h; item_box(i, &x, &y, &w, &h);
  Item *it = &items[ww < wh][i];
  it->set = true; it->x = x / ww; it->y = y / wh;
}

void overlay_edit_start(void) {
  overlay_edit = true; overlay_edit_ended = false; sel = -1; dragging = false;
  ff_finger_down = false; turbo_finger_down = false; turbo_assign_prev = 0; disk_open = false;
  overlay_ff_active = overlay_ff_locked;
  memset(fingers, 0, sizeof fingers);
}
void overlay_edit_stop(void) {
  if (!overlay_edit) return;
  overlay_edit = false; overlay_edit_ended = true; dragging = false;
}

static void edit_event(const SDL_Event *e, int ww, int wh) {
  float x = e->tfinger.x * ww, y = e->tfinger.y * wh;
  layout(ww, wh);
  Item *its = items[ww < wh];
  if (e->type == SDL_FINGERDOWN) {
    for (int k = 0; k < TB_COUNT; k++) {
      float cx, cy, w, h; toolbar_box(k, ww, wh, &cx, &cy, &w, &h);
      if (fabsf(x - cx) > w / 2 || fabsf(y - cy) > h / 2) continue;
      int o = ww < wh, m[4], n = sel >= 0 ? members(sel, o, m) : 0;
      if (k == TB_DONE) overlay_edit_stop();
      else if (k == TB_RESET) { memset(its, 0, sizeof items[0]); memset(split[o], 0, sizeof split[o]); sel = -1; }
      else if (sel >= 0 && k == TB_SPLIT) { int g = group_of(sel); if (g >= 0) split[o][g] = !split[o][g]; }
      else if (sel >= 0 && k <= TB_BIGGER) {   /* smaller, bigger: a group grows around its middle, spacing included */
        float f0 = item_scale(&its[sel]), f1 = fminf(2.0f, fmaxf(0.5f, f0 + (k == TB_BIGGER ? 0.1f : -0.1f))), r = f1 / f0;
        float mx = 0, my = 0, bx[4], by[4], bw, bh;
        for (int j = 0; j < n; j++) { item_box(m[j], &bx[j], &by[j], &bw, &bh); mx += bx[j] / n; my += by[j] / n; }
        for (int j = 0; j < n; j++) {
          its[m[j]].set = true; its[m[j]].x = (mx + (bx[j] - mx) * r) / ww; its[m[j]].y = (my + (by[j] - my) * r) / wh;
          its[m[j]].scale = fminf(2.0f, fmaxf(0.5f, item_scale(&its[m[j]]) * r));
        }
      }
      return;
    }
    int best = -1; float best_d = 1e9f;   /* the control whose centre is nearest, among those the finger is on */
    for (int i = 0; i < NITEMS; i++) {
      if (overlay_touch_stick != 2 && i == 13) continue;
      float cx, cy, w, h; item_box(i, &cx, &cy, &w, &h);
      float m = 0.02f * unit;
      if (fabsf(x - cx) > w / 2 + m || fabsf(y - cy) > h / 2 + m) continue;
      float d = hypotf(x - cx, y - cy);
      if (d < best_d) { best = i; best_d = d; }
    }
    sel = best;
    if (best >= 0) {
      float cx, cy, w, h; item_box(best, &cx, &cy, &w, &h);
      dragging = true; drag_id = e->tfinger.fingerId; drag_dx = cx - x; drag_dy = cy - y;
    }
  } else if (e->type == SDL_FINGERMOTION && dragging && e->tfinger.fingerId == drag_id && sel >= 0) {
    int m[4], n = members(sel, ww < wh, m);
    float cx, cy, w, h; item_box(sel, &cx, &cy, &w, &h);
    float dx = x + drag_dx - cx, dy = y + drag_dy - cy, lx = -1e9f, hx = 1e9f, ly = -1e9f, hy = 1e9f;
    for (int j = 0; j < n; j++) {   /* the whole group stays inside the window */
      float bx, by, bw, bh; item_box(m[j], &bx, &by, &bw, &bh);
      lx = fmaxf(lx, bw / 2 - bx); hx = fminf(hx, ww - bw / 2 - bx); ly = fmaxf(ly, bh / 2 - by); hy = fminf(hy, wh - bh / 2 - by);
    }
    dx = lx <= hx ? fminf(fmaxf(dx, lx), hx) : 0; dy = ly <= hy ? fminf(fmaxf(dy, ly), hy) : 0;
    for (int j = 0; j < n; j++) {
      float bx, by, bw, bh; item_box(m[j], &bx, &by, &bw, &bh);
      its[m[j]].set = true; its[m[j]].x = (bx + dx) / ww; its[m[j]].y = (by + dy) / wh;
    }
  } else if (e->type == SDL_FINGERUP && e->tfinger.fingerId == drag_id) dragging = false;
}

/* settings.txt: one line for each control that was changed */
void overlay_layout_save(FILE *f) {
  for (int o = 0; o < 2; o++)
    for (int i = 0; i < NITEMS; i++) {
      const Item *it = &items[o][i];
      if (!it->set && it->scale <= 0) continue;
      fprintf(f, "touch_item %d %d %d %.4f %.4f %.3f\n", o, i, it->set, it->x, it->y, item_scale(it));
    }
  for (int o = 0; o < 2; o++)
    for (int g = 0; g < NGROUPS; g++) if (split[o][g]) fprintf(f, "touch_split %d %d\n", o, g);
}
void overlay_layout_load(const char *line) {
  int o, i, set; float x, y, k;
  if (sscanf(line, "touch_split %d %d", &o, &i) == 2) { if (o >= 0 && o <= 1 && i >= 0 && i < NGROUPS) split[o][i] = true; return; }
  if (sscanf(line, "touch_item %d %d %d %f %f %f", &o, &i, &set, &x, &y, &k) != 6) return;
  if (o < 0 || o > 1 || i < 0 || i >= NITEMS || x < 0 || x > 1 || y < 0 || y > 1 || k < 0.5f || k > 2.0f) return;
  items[o][i] = (Item){set != 0, x, y, k};
}

#define MOUSE_FINGER ((SDL_FingerID)-0x4d4f5553)   /* the left mouse button, played as one more finger */

void overlay_event(const SDL_Event *e, int ww, int wh) {
  SDL_Event as_touch;
  if ((e->type == SDL_MOUSEBUTTONDOWN || e->type == SDL_MOUSEBUTTONUP || e->type == SDL_MOUSEMOTION)
      && e->button.which != SDL_TOUCH_MOUSEID) {
    /* a computer: a left click shows the touch pad and presses what is under the cursor, its menu button included */
    int x, y, held;
    if (e->type == SDL_MOUSEMOTION) { x = e->motion.x; y = e->motion.y; held = e->motion.state & SDL_BUTTON_LMASK; }
    else { x = e->button.x; y = e->button.y; held = e->button.button == SDL_BUTTON_LEFT; }
    mouse_at = SDL_GetTicks(); mouse_seen = true;   /* a moved mouse shows the cursor and the menu button a moment */
    if (!held) return;
    int lw, lh; SDL_Window *w = SDL_GetWindowFromID(e->type == SDL_MOUSEMOTION ? e->motion.windowID : e->button.windowID);
    if (!w) return;
    SDL_GetWindowSize(w, &lw, &lh);   /* mouse positions are in window points, the pad in drawable pixels */
    memset(&as_touch, 0, sizeof as_touch);
    as_touch.type = e->type == SDL_MOUSEBUTTONDOWN ? SDL_FINGERDOWN : e->type == SDL_MOUSEBUTTONUP ? SDL_FINGERUP
                  : SDL_FINGERMOTION;
    as_touch.tfinger.fingerId = MOUSE_FINGER;
    as_touch.tfinger.x = lw > 0 ? (float)x / lw : 0; as_touch.tfinger.y = lh > 0 ? (float)y / lh : 0;
    e = &as_touch;
  }
  switch (e->type) {
  case SDL_FINGERDOWN: case SDL_FINGERMOTION: case SDL_FINGERUP: {
    /* a Mac trackpad's fingers are where they sit on the trackpad, not on the screen: its clicks come as the mouse */
    if (e != &as_touch && SDL_GetTouchDeviceType(e->tfinger.touchId) == SDL_TOUCH_DEVICE_INDIRECT_RELATIVE) break;
    if (overlay_edit) { edit_event(e, ww, wh); break; }
    if (e->type == SDL_FINGERUP && ff_finger_down && e->tfinger.fingerId == ff_finger) {
      Uint32 now = SDL_GetTicks();
      ff_finger_down = false;
      if (!overlay_ff_locked && !ff_consumed_unlock && !ff_just_locked && now - ff_down_ms < 280)
        ff_last_tap_ms = now;
      else
        ff_last_tap_ms = 0;
      ff_just_locked = false; ff_consumed_unlock = false;
      overlay_ff_active = overlay_ff_locked;
      break;
    }
    if (e->type == SDL_FINGERUP && turbo_finger_down && e->tfinger.fingerId == turbo_finger) {
      turbo_finger_down = false; turbo_assign_prev = 0;
      break;
    }
    if (e->type == SDL_FINGERMOTION && ((ff_finger_down && e->tfinger.fingerId == ff_finger)
                                        || (turbo_finger_down && e->tfinger.fingerId == turbo_finger))) break;
    if (!menu_open && remap_step < 0) touch_shown = true;
    if (e->type == SDL_FINGERDOWN && !menu_open && remap_step < 0 && touch_shown) {
      layout(ww, wh);
      float px = e->tfinger.x * ww, py = e->tfinger.y * wh;
      Control *m = &controls[ncontrols - 1];
      if (fabsf(px - m->x) < m->w * 0.7f && fabsf(py - m->y) < m->h * 0.7f) {
        disk_open = false; overlay_menu_tapped = true; break;
      }
      if (disk_open) {
        if (fabsf(px - popout[0].x) < popout[0].w * 0.7f && fabsf(py - popout[0].y) < popout[0].h * 0.7f) {
          overlay_qs_action = 1; disk_open = false; break;
        }
        if (fabsf(px - popout[1].x) < popout[1].w * 0.7f && fabsf(py - popout[1].y) < popout[1].h * 0.7f) {
          overlay_qs_action = 2; disk_open = false; break;
        }
      }
      Control *dk = &controls[12];
      if (fabsf(px - dk->x) < dk->w * 0.7f && fabsf(py - dk->y) < dk->h * 0.7f) {
        disk_open = !disk_open; break;
      }
      Control *ff = &controls[10];
      if (!ff_finger_down && fabsf(px - ff->x) < ff->w * 0.7f && fabsf(py - ff->y) < ff->h * 0.7f) {
        Uint32 now = SDL_GetTicks();
        ff_finger_down = true; ff_finger = e->tfinger.fingerId; ff_down_ms = now;
        ff_just_locked = false; ff_consumed_unlock = false;
        if (overlay_ff_locked) {
          overlay_ff_locked = false; ff_consumed_unlock = true; ff_last_tap_ms = 0;
        } else if (ff_last_tap_ms && now - ff_last_tap_ms <= 350) {
          overlay_ff_locked = true; ff_just_locked = true; ff_last_tap_ms = 0;
        }
        overlay_ff_active = overlay_ff_locked || (!ff_consumed_unlock && ff_finger_down);
        break;
      }
      Control *tb = &controls[11];
      if (!turbo_finger_down && fabsf(px - tb->x) < tb->w * 0.7f && fabsf(py - tb->y) < tb->h * 0.7f) {
        turbo_finger_down = true; turbo_finger = e->tfinger.fingerId; turbo_assign_prev = 0;
        break;
      }
    }
    int free_slot = -1, slot = -1;
    for (int i = 0; i < 10; i++) {
      if (fingers[i].down && fingers[i].id == e->tfinger.fingerId) slot = i;
      if (!fingers[i].down && free_slot < 0) free_slot = i;
    }
    if (slot < 0 && e->type == SDL_FINGERDOWN) slot = free_slot;
    if (slot < 0) break;
    if (e->type == SDL_FINGERDOWN && remap_step >= 0) {   /* the setup's back arrow: nothing changes */
      float s = ww < wh ? (float)ww : (float)wh, bx = 0.1f * s, by = 0.1f * s, bs = 0.13f * s;
      if (fabsf(e->tfinger.x * ww - bx) < bs * 0.7f && fabsf(e->tfinger.y * wh - by) < bs * 0.7f) controls_setup_cancel();
      break;
    }
    if (e->type == SDL_FINGERDOWN && menu_open) break;   /* the menu has its own touch */
    fingers[slot].id = e->tfinger.fingerId;
    fingers[slot].x = e->tfinger.x * ww; fingers[slot].y = e->tfinger.y * wh;
    fingers[slot].down = e->type != SDL_FINGERUP;
    break;
  }
  case SDL_CONTROLLERBUTTONDOWN: case SDL_JOYBUTTONDOWN: case SDL_KEYDOWN:   /* a pad or keyboard in use: the touch pad steps aside */
    if (e->type == SDL_KEYDOWN)   /* a phone's own keys are not a keyboard */
      switch (e->key.keysym.scancode) {
      case SDL_SCANCODE_AC_BACK: case SDL_SCANCODE_VOLUMEUP: case SDL_SCANCODE_VOLUMEDOWN: case SDL_SCANCODE_MUTE:
      case SDL_SCANCODE_AUDIOMUTE: return;
      default: break;
      }
    touch_shown = false;
    ff_finger_down = false; turbo_finger_down = false; turbo_assign_prev = 0; disk_open = false;
    overlay_ff_active = overlay_ff_locked;
    memset(fingers, 0, sizeof fingers);
    break;
  }
}

uint16_t overlay_touch_bits(int ww, int wh) {
  layout(ww, wh);
  touch_now = 0;
  const bool dual = overlay_touch_stick == 2, use_stick = overlay_touch_stick != 0;
  if (stick_finger >= 0 && (!touch_shown || !use_stick || !fingers[stick_finger].down)) stick_finger = -1;
  if (stick_finger < 0) stick_dx = stick_dy = 0;
  if (touch_shown)
    for (int i = 0; i < 10; i++) {
      if (!fingers[i].down) continue;
      if (use_stick && stick_finger < 0 && !overlay_edit) {
        float ds = hypotf(fingers[i].x - stick_x, fingers[i].y - stick_y);
        float dd = hypotf(fingers[i].x - dpad_x, fingers[i].y - dpad_y);
        float lim = dual ? stick_r * 1.25f : stick_r * 1.5f;
        if (ds < lim && (!dual || ds <= dd)) stick_finger = i;
      }
      if (i == stick_finger) {   /* the joystick: the knob follows the finger, up to the base's edge; a push past 0.35 is a direction */
        float dx = (fingers[i].x - stick_x) / stick_r, dy = (fingers[i].y - stick_y) / stick_r, d = hypotf(dx, dy);
        if (d > 1) { dx /= d; dy /= d; }
        stick_dx = dx; stick_dy = dy;
        if (dx > 0.35f) touch_now |= 1u << RETRO_DEVICE_ID_JOYPAD_RIGHT;
        if (dx < -0.35f) touch_now |= 1u << RETRO_DEVICE_ID_JOYPAD_LEFT;
        if (dy > 0.35f) touch_now |= 1u << RETRO_DEVICE_ID_JOYPAD_DOWN;
        if (dy < -0.35f) touch_now |= 1u << RETRO_DEVICE_ID_JOYPAD_UP;
      } else touch_now |= bits_at(fingers[i].x, fingers[i].y);
    }
  if (turbo_finger_down && !overlay_edit) {
    uint16_t assign = touch_now & TURBO_ELIGIBLE;
    uint16_t newly = assign & ~turbo_assign_prev;
    if (newly) overlay_turbo_mask ^= newly;
    turbo_assign_prev = assign;
    touch_now &= ~TURBO_ELIGIBLE;
  } else {
    turbo_assign_prev = 0;
  }
  return touch_now;
}

/* ---- drawing ---- */
#define MAX_QUADS 4000
static float verts[MAX_QUADS * 6 * 8];
static int nverts, cur_w = 1, cur_h = 1;

static void quad_cell(Cell c, float cx, float cy, float w, float h, float bright, float alpha, int ww, int wh) {
  if (nverts + 6 > MAX_QUADS * 6) return;
  if (c.w <= 0) return;
  float x0 = (cx - w / 2) / ww * 2 - 1, x1 = (cx + w / 2) / ww * 2 - 1;
  float y0 = 1 - (cy - h / 2) / wh * 2, y1 = 1 - (cy + h / 2) / wh * 2;
  float u0 = (c.x + 0.5f) / AW, u1 = (c.x + c.w - 0.5f) / AW, v0 = (c.y + 0.5f) / AH, v1 = (c.y + c.h - 0.5f) / AH;
  float k = bright * alpha;
  float q[6][4] = {{x0, y0, u0, v0}, {x1, y0, u1, v0}, {x1, y1, u1, v1}, {x0, y0, u0, v0}, {x1, y1, u1, v1}, {x0, y1, u0, v1}};
  for (int i = 0; i < 6; i++) {
    float *v = verts + nverts++ * 8;
    v[0] = q[i][0]; v[1] = q[i][1]; v[2] = q[i][2]; v[3] = q[i][3]; v[4] = k; v[5] = k; v[6] = k; v[7] = alpha;
  }
}

static void quad(int icon, float cx, float cy, float w, float h, float bright, float alpha, int ww, int wh) {
  /* past the pictures: the controller's body or a thumbnail */
  Cell c = icon >= I_THUMB0 ? thumb_cells[(icon - I_THUMB0) % OVERLAY_THUMBS] : icon == I_PAD_BODY ? pad_body : cells[icon];
  quad_cell(c, cx, cy, w, h, bright, alpha, ww, wh);
}

static void flush(int ww, int wh) {
  if (!nverts) return;
  GLint prog, va, buf, unit_, tex, src_rgb, dst_rgb, src_a, dst_a, eq_rgb, eq_a, vp[4];
  g.GetIntegerv(GL_CURRENT_PROGRAM, &prog); g.GetIntegerv(GL_VERTEX_ARRAY_BINDING, &va);
  g.GetIntegerv(GL_ARRAY_BUFFER_BINDING, &buf); g.GetIntegerv(GL_ACTIVE_TEXTURE, &unit_);
  g.ActiveTexture(GL_TEXTURE0); g.GetIntegerv(GL_TEXTURE_BINDING_2D, &tex);
  g.GetIntegerv(GL_BLEND_SRC_RGB, &src_rgb); g.GetIntegerv(GL_BLEND_DST_RGB, &dst_rgb);
  g.GetIntegerv(GL_BLEND_SRC_ALPHA, &src_a); g.GetIntegerv(GL_BLEND_DST_ALPHA, &dst_a);
  g.GetIntegerv(GL_BLEND_EQUATION_RGB, &eq_rgb); g.GetIntegerv(GL_BLEND_EQUATION_ALPHA, &eq_a);
  g.GetIntegerv(GL_VIEWPORT, vp);
  GLboolean blend = g.IsEnabled(GL_BLEND), depth = g.IsEnabled(GL_DEPTH_TEST), cull = g.IsEnabled(GL_CULL_FACE),
            stencil = g.IsEnabled(GL_STENCIL_TEST), scissor = g.IsEnabled(GL_SCISSOR_TEST);
  (void)vp;

  g.Enable(GL_BLEND); g.Disable(GL_DEPTH_TEST); g.Disable(GL_CULL_FACE); g.Disable(GL_STENCIL_TEST);
  g.Disable(GL_SCISSOR_TEST);
  g.BlendFuncSeparate(GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
  g.BlendEquationSeparate(GL_FUNC_ADD, GL_FUNC_ADD);
  g.UseProgram(program); g.BindVertexArray(vao); g.BindBuffer(GL_ARRAY_BUFFER, vbo);
  g.BindTexture(GL_TEXTURE_2D, atlas);
  g.BufferData(GL_ARRAY_BUFFER, (GLsizeiptr)(nverts * 8 * sizeof(float)), verts, GL_STREAM_DRAW);
  g.DrawArrays(GL_TRIANGLES, 0, nverts);
  nverts = 0;
  (void)ww; (void)wh;

  g.BindTexture(GL_TEXTURE_2D, tex); g.ActiveTexture(unit_);
  g.BindBuffer(GL_ARRAY_BUFFER, buf); g.BindVertexArray(va); g.UseProgram(prog);
  g.BlendFuncSeparate(src_rgb, dst_rgb, src_a, dst_a); g.BlendEquationSeparate(eq_rgb, eq_a);
  if (!blend) g.Disable(GL_BLEND);
  if (depth) g.Enable(GL_DEPTH_TEST);
  if (cull) g.Enable(GL_CULL_FACE);
  if (stencil) g.Enable(GL_STENCIL_TEST);
  if (scissor) g.Enable(GL_SCISSOR_TEST);
}

/* the setup: the PlayStation button to press now, big, the steps as dots, and the time left as a bar */
static void draw_setup(int ww, int wh) {
  static const int icon[CONTROL_COUNT] = {I_UP, I_DOWN, I_LEFT, I_RIGHT, I_CROSS, I_CIRCLE, I_SQUARE, I_TRI,
                                          I_L1, I_R1, I_L2, I_R2, I_SELECT, I_START};
  float s = ww < wh ? (float)ww : (float)wh, cx = ww / 2.0f;
  quad(I_PANEL, cx, wh / 2.0f, (float)ww, (float)wh, 1, 0.8f, ww, wh);
  /* the controller, with the button asked for lit, and that button big beside it */
  float pw = fminf(ww * 0.9f, s * 1.15f);
  overlay_pad(cx, wh * 0.36f, pw, remap_step, NULL, 1);
  int ic = icon[remap_step];
  float w = ic >= I_L1 ? 0.24f * s : 0.13f * s, h = ic >= I_L1 ? 0.1f * s : 0.13f * s;
  quad(ic, cx, wh * 0.36f + pw * PAD_RATIO / 2 + 0.06f * s, w, h, 1.2f, 1, ww, wh);
  float gap = 0.05f * s, x0 = cx - gap * (CONTROL_COUNT - 1) / 2;
  for (int i = 0; i < CONTROL_COUNT && !remap_one; i++) {   /* (one button alone: no steps) */
    float d = i == remap_step ? 0.035f * s : 0.022f * s;
    quad(I_DOT, x0 + i * gap, wh * 0.8f, d, d, 1, i < remap_step ? 0.9f : i == remap_step ? 1 : 0.3f, ww, wh);
  }
  quad(I_BACK, 0.1f * s, 0.1f * s, 0.13f * s, 0.13f * s, 1, 0.8f, ww, wh);   /* as the menu's: leaves it all as it was */
  float bw = gap * (CONTROL_COUNT - 1);
  quad(I_WHITE, cx, wh * 0.87f, bw, 0.008f * s, 1, 0.15f, ww, wh);
  quad(I_WHITE, cx - bw / 2 + bw * remap_time_left / 2, wh * 0.87f, bw * remap_time_left, 0.008f * s, 1, 0.7f, ww, wh);
}

void overlay_set_thumb(int i, const uint8_t *rgb, int w, int h) {
  if (!ready || i < 0 || i >= OVERLAY_THUMBS) return;
  if (!rgb || w <= 0 || h <= 0 || w > THUMB_W || h > THUMB_H) { thumb_cells[i] = (Cell){0, 0, 0, 0}; return; }
  Cell c = {(i % 4) * THUMB_W, THUMB_Y0 + (i / 4) * THUMB_H, w, h};
  uint8_t *rgba = malloc((size_t)w * h * 4);
  if (!rgba) return;
  for (int k = 0; k < w * h; k++) { rgba[k * 4] = rgb[k * 3]; rgba[k * 4 + 1] = rgb[k * 3 + 1]; rgba[k * 4 + 2] = rgb[k * 3 + 2]; rgba[k * 4 + 3] = 255; }
  GLint old_tex, old_unit;
  g.GetIntegerv(GL_ACTIVE_TEXTURE, &old_unit); g.ActiveTexture(GL_TEXTURE0); g.GetIntegerv(GL_TEXTURE_BINDING_2D, &old_tex);
  g.BindTexture(GL_TEXTURE_2D, atlas);
  g.PixelStorei(GL_UNPACK_ALIGNMENT, 4);
  g.TexSubImage2D(GL_TEXTURE_2D, 0, c.x, c.y, w, h, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
  g.BindTexture(GL_TEXTURE_2D, old_tex); g.ActiveTexture(old_unit);
  free(rgba);
  thumb_cells[i] = c;
}

bool overlay_has_thumb(int i) { return i >= 0 && i < OVERLAY_THUMBS && thumb_cells[i].w > 0; }

void overlay_thumb(int i, float cx, float cy, float box_w, float box_h, float bright, float alpha) {
  if (!overlay_has_thumb(i)) return;
  Cell c = thumb_cells[i];
  float k = fminf(box_w / c.w, box_h / c.h);
  quad(I_THUMB0 + i, cx, cy, c.w * k, c.h * k, bright, alpha, cur_w, cur_h);
}

void overlay_quad(int icon, float cx, float cy, float w, float h, float bright, float alpha) {
  quad(icon, cx, cy, w, h, bright, alpha, cur_w, cur_h);
}

/* ---- text: UTF-8 in any of the ten languages ----
 * A Latin character is 5 x 7 dots, advancing 6; a Japanese or Chinese one 12 x 12 dots, em 1.25 and advance 1.3 letter
 * heights (glyph_h is the Latin letters' height). Lower case is shown as capitals. A text too wide for its room is
 * narrowed down to 0.75, then wrapped into two or three lines, narrowed only as far as needed. */
#define RUN_MAX 256
typedef struct { Cell c[RUN_MAX]; uint32_t cp[RUN_MAX]; uint8_t wide[RUN_MAX]; int n; } Run;
#define CJK_EM 1.25f
#define CJK_ADV 1.3f

static const LangGlyph *cjk_find(uint32_t cp, int want, int *index) {
  int lo = 0, hi = lang_cjk_count;
  if (!cjk_order) return NULL;
  while (lo < hi) { int mid = (lo + hi) / 2; if (lang_cjk[cjk_order[mid]].cp < cp) lo = mid + 1; else hi = mid; }
  const LangGlyph *any = NULL;
  for (int i = lo; i < lang_cjk_count && lang_cjk[cjk_order[i]].cp == cp; i++) {
    const LangGlyph *l = &lang_cjk[cjk_order[i]];
    if (l->cls & want) { *index = cjk_order[i]; return l; }
    if (!any) { any = l; *index = cjk_order[i]; }
  }
  return any;
}

static bool run_glyph(Run *r, uint32_t cp, int want) {
  if (r->n >= RUN_MAX) return false;
  Cell c = {0, 0, 0, 0};
  bool wide = false;
  if (cp == ' ') { /* advance only */ }
  else if (cp < 256 && latin_cells[cp].w) c = latin_cells[cp];
  else if (cp > 0x24F) {
    int idx = 0;
    if (cjk_find(cp, want, &idx) && cjk_cells[idx].w) { c = cjk_cells[idx]; wide = true; }
    else c = latin_cells['?'];
  } else c = latin_cells['?'];
  r->c[r->n] = c; r->cp[r->n] = cp; r->wide[r->n] = wide; r->n++;
  return true;
}

static void run_make(Run *r, const char *s, int want) {
  r->n = 0;
  while (*s) {
    uint32_t cp = lang_utf8_next(&s);
    if (cp == 0xFFFD || cp == '\n' || cp == '\t') cp = cp == 0xFFFD ? '?' : ' ';
    if (cp == 0x2019) cp = '\'';
    if (!run_glyph(r, lang_upper(cp), want)) break;
  }
}

static float run_adv(const Run *r, int i, float gh) { return r->wide[i] ? CJK_ADV * gh : gh * 6 / 7; }

static float run_width(const Run *r, int a, int b, float gh) {   /* characters a..b-1 on one line */
  float w = 0;
  for (int i = a; i < b; i++) w += run_adv(r, i, gh);
  if (b > a) w -= r->wide[b - 1] ? (CJK_ADV - CJK_EM) * gh : gh / 7;
  return w;
}

static int want_for(int key) {
  return key == T_LN_JA ? 1 : key == T_LN_ZH ? 2 : lang_current == LANG_ZH ? 2 : 1;
}

/* a line may break before character i: after a space, or between two wide characters (not before closing punctuation) */
static bool can_break(const Run *r, int i) {
  if (i <= 0 || i >= r->n) return false;
  if (r->cp[i - 1] == ' ') return true;
  if (r->cp[i - 1] == '-' && i >= 2 && r->cp[i - 2] != ' ' && r->cp[i] != ' ') return true;   /* AUTO-PAUSE: after the hyphen */
  if (r->wide[i] && r->wide[i - 1]) {
    uint32_t c = r->cp[i], p = r->cp[i - 1];
    switch (c) {
    case 0x3001: case 0x3002: case 0xFF0C: case 0xFF01: case 0xFF1F: case 0x300D: case 0xFF09: case 0x30FC: case 0x30FB:
    case 0xFF1A: case 0xFF1B: return false;
    }
    return p != 0x300C && p != 0xFF08;
  }
  return false;
}

/* greedy lines of at most max_w at letter height gh: line starts into starts[0..], returns the number of lines
 * (maxlines + 1 when the text needs more) and the widest line */
static int wrap_lines(const Run *r, float gh, float max_w, int *starts, int maxlines, float *widest) {
  int nl = 0, a = 0;
  *widest = 0;
  while (a < r->n) {
    while (a < r->n && r->cp[a] == ' ' && nl > 0) a++;   /* no space opens a wrapped line */
    if (a >= r->n) break;
    if (nl >= maxlines) return maxlines + 1;
    starts[nl++] = a;
    int b, best = -1;
    for (b = a + 1; b <= r->n; b++) {
      int e = b;
      while (e > a && r->cp[e - 1] == ' ') e--;
      if (e > a && run_width(r, a, e, gh) > max_w) break;   /* a..b no longer fits */
      if (b == r->n || can_break(r, b)) best = b;
    }
    int end = best;
    if (end <= a) {   /* no place to break that fits: the whole word on its own line (it is narrowed afterwards) */
      end = a + 1;
      while (end < r->n && !can_break(r, end)) end++;
    }
    int e = end;
    while (e > a && r->cp[e - 1] == ' ') e--;
    if (run_width(r, a, e, gh) > *widest) *widest = run_width(r, a, e, gh);
    a = end;
  }
  return nl;
}

static void run_line(const Run *r, int a, int b, float cx, float cy, float gh, float bright, float alpha) {
  float tw = run_width(r, a, b, gh), x = cx - tw / 2;
  for (int i = a; i < b; i++) {
    float adv = run_adv(r, i, gh);
    if (r->c[i].w > 0) {
      if (r->wide[i]) {
        float k = CJK_EM * gh / (12 * CJK_DOT);
        quad_cell(r->c[i], x + CJK_EM * gh / 2, cy, r->c[i].w * k, r->c[i].h * k, bright, alpha, cur_w, cur_h);
      } else {
        float k = gh / (7.0f * WORD_SCALE);
        quad_cell(r->c[i], x + 2.5f * gh / 7, cy, r->c[i].w * k, r->c[i].h * k, bright, alpha, cur_w, cur_h);
      }
    }
    x += adv;
  }
}

/* is there any place to break a line? (a single word is narrowed instead) */
static bool run_can_wrap(const Run *r) {
  for (int i = 1; i < r->n; i++) if (can_break(r, i)) return true;
  return false;
}

static float text_width(const char *s, float gh, int want) {
  Run *r = malloc(sizeof *r);
  if (!r) return 0;
  run_make(r, s, want);
  float w = run_width(r, 0, r->n, gh);
  free(r);
  return w;
}

static bool one_line;   /* overlay_word: never wrap, only narrow */
static void text_draw(const char *s, float cx, float cy, float gh, float max_w, float bright, float alpha, int want) {
  Run *r = malloc(sizeof *r);
  if (!r) return;
  run_make(r, s, want);
  float w = run_width(r, 0, r->n, gh);
  if (r->n && w > 0) {
    if (w <= max_w) run_line(r, 0, r->n, cx, cy, gh, bright, alpha);
    else if (max_w / w >= 0.75f || one_line || !run_can_wrap(r)) run_line(r, 0, r->n, cx, cy, gh * max_w / w, bright, alpha);
    else {
      int starts[4];
      bool done = false;
      float scale[2] = {0.8f, 0.7f};
      for (int nl = 2; nl <= 3 && !done; nl++) {
        float g2 = gh * scale[nl - 2], widest;
        int got = wrap_lines(r, g2, max_w, starts, nl, &widest);
        if (got > nl || widest > max_w * 1.001f) continue;
        for (int j = 0; j < got; j++)
          run_line(r, starts[j], j + 1 < got ? starts[j + 1] : r->n, cx, cy + (j - (got - 1) / 2.0f) * g2 * 1.55f, g2, bright, alpha);
        done = true;
      }
      if (!done) {   /* even three lines at 0.7: narrow them to fit */
        float g2 = gh * 0.7f, widest;
        int got = wrap_lines(r, g2, max_w, starts, 3, &widest);
        for (int pass = 0; pass < 4 && got > 3; pass++) { g2 *= 0.85f; got = wrap_lines(r, g2, max_w, starts, 3, &widest); }
        if (got > 3) got = 3;
        if (widest > max_w && widest > 0) g2 *= max_w / widest;
        for (int j = 0; j < got; j++)
          run_line(r, starts[j], j + 1 < got ? starts[j + 1] : r->n, cx, cy + (j - (got - 1) / 2.0f) * g2 * 1.55f, g2, bright, alpha);
      }
    }
  }
  free(r);
}

/* a text of the language in use (a lang.h key), its letters glyph_h pixels high, centred at (cx, cy) */
float overlay_text_width(int key, float glyph_h) { return text_width(tr(key), glyph_h, want_for(key)); }
void overlay_text(int key, float cx, float cy, float glyph_h, float max_w, float bright, float alpha) {
  text_draw(tr(key), cx, cy, glyph_h, max_w, bright, alpha, want_for(key));
}
/* a word as a card's picture: one line, narrowed to fit */
void overlay_word(int key, float cx, float cy, float glyph_h, float max_w, float bright, float alpha) {
  one_line = true;
  overlay_text(key, cx, cy, glyph_h, max_w, bright, alpha);
  one_line = false;
}
/* can this text break into lines (a space, or Japanese and Chinese characters)? A single word can only be narrowed. */
bool overlay_can_wrap(int key) {
  Run *r = malloc(sizeof *r);
  if (!r) return false;
  run_make(r, tr(key), want_for(key));
  bool can = run_can_wrap(r);
  free(r);
  return can;
}
float overlay_string_width(const char *str, float glyph_h) { return text_width(str, glyph_h, want_for(-1)); }
void overlay_string(const char *str, float cx, float cy, float glyph_h, float max_w, float bright, float alpha) {
  text_draw(str, cx, cy, glyph_h, max_w, bright, alpha, want_for(-1));
}
/* does the font have every character of s (the self test)? */
bool overlay_has_glyphs(const char *s, int key) {
  int want = want_for(key);
  if (!latin_cells['?'].w) return false;
  while (*s) {
    uint32_t cp = lang_upper(lang_utf8_next(&s));
    if (cp == ' ' || cp == '\n') continue;
    if (cp == 0x2019) cp = '\'';
    if (cp < 256) { if (!latin_cells[cp].w) return false; }
    else if (cp > 0x24F) { int idx; if (!cjk_find(cp, want, &idx) || !cjk_cells[idx].w || !((lang_cjk[idx].cls & want))) return false; }
    else return false;
  }
  return true;
}

/* ---- the PlayStation controller picture ----
 * In pad units: the body (pad_body) spans x 0..640, y 0..370; the picture with the labels spans x -60..700,
 * y -62..343 (760 x 405: PAD_RATIO). Each button: its place and size, and where its label goes (al: -1 ends at lx,
 * 0 centred on it, 1 starts at it) and how wide it may be. */
static const struct { int icon; float x, y, w, h, lx, ly; int al, av; float lw; } pad_parts[CONTROL_COUNT] = {
  {I_UP, 165, 114, 46, 46, 165, 87, 0, -1, 120},     {I_DOWN, 165, 206, 46, 46, 165, 234, 0, 1, 120},
  {I_LEFT, 119, 160, 46, 46, 90, 160, -1, 0, 200},   {I_RIGHT, 211, 160, 46, 46, 240, 160, 1, 0, 76},
  {I_CROSS, 475, 212, 60, 60, 475, 246, 0, 1, 120},  {I_CIRCLE, 527, 160, 60, 60, 564, 160, 1, 0, 200},
  {I_SQUARE, 423, 160, 60, 60, 386, 160, -1, 0, 76}, {I_TRI, 475, 108, 60, 60, 475, 75, 0, -1, 120},
  {I_L1, 165, 12, 110, 46, 104, 12, -1, 0, 220},     {I_R1, 475, 12, 110, 46, 536, 12, 1, 0, 220},
  {I_L2, 165, -38, 110, 46, 104, -38, -1, 0, 220},   {I_R2, 475, -38, 110, 46, 536, -38, 1, 0, 220},
  {I_SELECT, 278, 205, 70, 29, 262, 272, 0, 1, 130}, {I_START, 362, 205, 70, 29, 378, 272, 0, 1, 130},
};
#define PAD_W 760.0f
#define PAD_GH 15.0f   /* the labels' letters, in pad units */

static void label_box(const char *const lines[2], float lx, float ly, int al, int av, float lw, float k,
                      float *bx, float *by, float *bw, float *bh, int *n) {
  float gh = PAD_GH * k, w = 0;
  *n = 0;
  for (int j = 0; j < 2; j++)
    if (lines[j] && lines[j][0]) { (*n)++; w = fmaxf(w, overlay_string_width(lines[j], gh)); }
  w = fminf(w, lw * k) + gh * 0.9f;
  *bw = w; *bh = *n * gh * 1.6f + gh * 0.4f;
  *bx = lx + al * w / 2; *by = ly + av * *bh / 2;
}

void overlay_pad(float cx, float cy, float w, int lit, const char *const labels[][2], float alpha) {
  if (!pad_body.w) return;
  float k = w / PAD_W;
#define PX(u) (cx + ((u) - 320) * k)
#define PY(v) (cy + ((v) - 140.5f) * k)
  quad(I_PAD_BODY, PX(320), PY(185), 640 * k, 370 * k, 1, alpha, cur_w, cur_h);
  if (lit >= 0 && lit < CONTROL_COUNT) {   /* a glow under the lit button */
    float gw = fmaxf(pad_parts[lit].w, pad_parts[lit].h) * 1.9f * k;
    quad(I_GLOW, PX(pad_parts[lit].x), PY(pad_parts[lit].y), gw * 1.3f, (lit >= 8 ? gw * 0.7f : gw) * 1.3f, 1, alpha, cur_w, cur_h);
  }
  quad(I_DPAD, PX(165), PY(160), 150 * k, 150 * k, 1, alpha, cur_w, cur_h);
  for (int i = 4; i < CONTROL_COUNT; i++)
    quad(pad_parts[i].icon, PX(pad_parts[i].x), PY(pad_parts[i].y), pad_parts[i].w * k, pad_parts[i].h * k,
         i == lit ? 1.5f : 1, alpha, cur_w, cur_h);
  /* SELECT and START: a line down to their labels, between the grips */
  for (int i = 12; i < 14 && labels; i++) {
    float top = pad_parts[i].y + pad_parts[i].h / 2, bottom = pad_parts[i].ly;
    float x = (pad_parts[i].x + pad_parts[i].lx) / 2;
    quad(I_WHITE, PX(x), PY((top + bottom) / 2), 2.5f * k, (bottom - top) * k, 1, 0.45f * alpha, cur_w, cur_h);
  }
  if (!labels) return;
  float gh = PAD_GH * k;
  for (int i = 0; i < CONTROL_COUNT; i++) {
    float bx, by, bw, bh; int n;
    label_box(labels[i], PX(pad_parts[i].lx), PY(pad_parts[i].ly), pad_parts[i].al, pad_parts[i].av, pad_parts[i].lw, k, &bx, &by, &bw, &bh, &n);
    if (!n) continue;
    bool on = i == lit;
    quad(I_WHITE, bx, by, bw, bh, on ? 0.35f : 0, (on ? 0.95f : 0.7f) * alpha, cur_w, cur_h);
    float t = fmaxf(1.5f, 2.2f * k);
    float fa = (on ? 1 : 0.35f) * alpha;
    quad(I_WHITE, bx, by - bh / 2, bw, t, 1, fa, cur_w, cur_h); quad(I_WHITE, bx, by + bh / 2, bw, t, 1, fa, cur_w, cur_h);
    quad(I_WHITE, bx - bw / 2, by, t, bh + t, 1, fa, cur_w, cur_h); quad(I_WHITE, bx + bw / 2, by, t, bh + t, 1, fa, cur_w, cur_h);
    int line = 0;
    for (int j = 0; j < 2; j++)
      if (labels[i][j] && labels[i][j][0]) {
        float ly = by + (line - (n - 1) / 2.0f) * gh * 1.6f;
        overlay_string(labels[i][j], bx, ly, gh, bw - gh * 0.9f, on ? 1.25f : 1, alpha);
        line++;
      }
  }
#undef PX
#undef PY
}

int overlay_pad_hit(float cx, float cy, float w, float x, float y) {
  float k = w / PAD_W, u = (x - cx) / k + 320, v = (y - cy) / k + 140.5f;
  int best = -1; float best_d = 1e9f;
  for (int i = 0; i < CONTROL_COUNT; i++) {
    float hw = pad_parts[i].w / 2 + 8, hh = pad_parts[i].h / 2 + 8, dx = fabsf(u - pad_parts[i].x), dy = fabsf(v - pad_parts[i].y);
    if (dx < hw && dy < hh && dx + dy < best_d) { best = i; best_d = dx + dy; }
  }
  if (best >= 0) return best;
  for (int i = 0; i < CONTROL_COUNT; i++) {   /* or its label's place */
    float lx = pad_parts[i].lx + pad_parts[i].al * 40;
    float ly = pad_parts[i].ly + pad_parts[i].av * 18;
    if (fabsf(u - lx) < 45 && fabsf(v - ly) < 20) return i;
  }
  return -1;
}

static char notice[160];
static Uint32 notice_until;
void overlay_set_notice(const char *text, Uint32 until) { snprintf(notice, sizeof notice, "%s", text ? text : ""); notice_until = until; }

int overlay_fps = -1;
bool overlay_paused;
Uint32 overlay_note_until;

/* the frame rate, small, in the top left corner: "60 FPS" */
static void draw_fps(int ww, int wh) {
  if (overlay_fps < 0) return;
  char buf[32];
  snprintf(buf, sizeof buf, "%d %s", overlay_fps > 999 ? 999 : overlay_fps, tr(T_FPS));
  float gh = (ww < wh ? ww : wh) * 0.022f;
  if (gh < 8) gh = 8;
  float pad = gh * 0.5f, x = pad * 1.5f, y = pad * 1.5f + gh / 2, tw = overlay_string_width(buf, gh);
  quad(I_WHITE, x + tw / 2, y, tw + pad * 2, gh + pad * 1.4f, 0, 0.45f, ww, wh);   /* a dark backing */
  overlay_string(buf, x + tw / 2, y, gh, tw * 1.01f, 1, 0.95f);
}

static char new_version[16];   /* "V0.0.11" */

void overlay_set_new_version(const char *tag) {
  int n = 0;
  for (const char *p = tag; *p && n < (int)sizeof new_version - 1; p++)
    if ((*p >= '0' && *p <= '9') || *p == '.' || *p == 'v' || *p == 'V') new_version[n++] = (char)SDL_toupper((unsigned char)*p);
  new_version[n] = 0;
}

/* "NEW VERSION V0.0.11 AT DW1HORIZON.COM", centred on (cx, cy), on a dark backing */
void overlay_draw_new_version(float cx, float cy, float gh, float alpha) {
  if (!new_version[0]) return;
  char line[160];
  snprintf(line, sizeof line, tr(T_NEW_VERSION_LINE), new_version);
  float tw = overlay_string_width(line, gh), pad = gh * 0.5f;
  quad(I_WHITE, cx, cy, tw + pad * 2, gh + pad * 1.4f, 0, 0.55f * alpha, cur_w, cur_h);
  overlay_string(line, cx, cy, gh, tw * 1.01f, 1.2f, alpha);
}

void overlay_draw(int ww, int wh) {
  if (!ready) return;
  cur_w = ww; cur_h = wh;
  if (remap_step >= 0) draw_setup(ww, wh);
  else if (menu_open) menu_draw(ww, wh);
  else if (touch_shown || overlay_edit) {
    layout(ww, wh);
    if (overlay_edit) quad(I_WHITE, ww / 2.0f, wh / 2.0f, (float)ww, (float)wh, 0, 0.4f, ww, wh);
    const float a = overlay_edit ? fmaxf(overlay_touch_alpha / 100.0f, 0.8f) : overlay_touch_alpha / 100.0f;
    uint16_t on = overlay_edit ? 0 : touch_now;
    float d = dpad_r * 2, sd = stick_r * 2;
    static const int dirs[4] = {RETRO_DEVICE_ID_JOYPAD_RIGHT, RETRO_DEVICE_ID_JOYPAD_DOWN, RETRO_DEVICE_ID_JOYPAD_LEFT,
                                RETRO_DEVICE_ID_JOYPAD_UP};
    if (overlay_edit && sel >= 0) {   /* the chosen control: a glow behind it */
      int m[4], n = members(sel, ww < wh, m);
      for (int j = 0; j < n; j++) {
        float x, y, w, h; item_box(m[j], &x, &y, &w, &h);
        quad(I_GLOW, x, y, w * 1.7f, h * 1.7f, 1, 0.7f, ww, wh);
      }
    }
    if (overlay_touch_stick != 0) {   /* the joystick: its base, and the knob where the finger holds it */
      quad(I_STICK, stick_x, stick_y, sd, sd, 1, a, ww, wh);
      quad(I_KNOB, stick_x + stick_dx * stick_r * 0.6f, stick_y + stick_dy * stick_r * 0.6f, sd * 0.42f, sd * 0.42f,
           (stick_dx || stick_dy) ? 1.4f : 1, (stick_dx || stick_dy) ? 1 : a, ww, wh);
    }
    if (overlay_touch_stick != 1) {
      for (int k = 0; k < 4; k++)   /* a lit dot on a pressed arm */
        if (on & (1u << dirs[k])) {
          float ang = k * 1.5707963f;
          quad(I_DOT, dpad_x + cosf(ang) * d * 0.31f, dpad_y + sinf(ang) * d * 0.31f, d * 0.3f, d * 0.3f, 1, 0.6f, ww, wh);
        }
      quad(I_DPAD, dpad_x, dpad_y, d, d, 1, a, ww, wh);   /* over the lit arms */
    }
    for (int i = 0; i < ncontrols; i++) {
      Control *c = &controls[i];
      bool pressed = c->id >= 0 && (on & (1u << c->id));
      bool turbo_on = !overlay_edit && c->id >= 0 && (overlay_turbo_mask & (1u << c->id));
      if (c->icon == I_FF) pressed = !overlay_edit && overlay_ff_active;
      else if (c->icon == I_TURBO) pressed = !overlay_edit && turbo_finger_down;
      else if (c->icon == I_DISK) pressed = !overlay_edit && disk_open;
      if (turbo_on) {
        float ga = pressed ? ((overlay_turbo_fired & (1u << c->id)) ? 0.85f : 0.28f) : 0.50f;
        quad(I_GLOW, c->x, c->y, c->w * 1.45f, c->h * 1.45f, 1, ga, ww, wh);
      }
      else if (c->icon == I_FF && pressed) quad(I_GLOW, c->x, c->y, c->w * 1.55f, c->h * 1.55f, 1, 0.7f, ww, wh);
      else if (c->icon == I_DISK && pressed) quad(I_GLOW, c->x, c->y, c->w * 1.55f, c->h * 1.55f, 1, 0.7f, ww, wh);
      else if (c->icon == I_TURBO && !overlay_edit && (turbo_finger_down || overlay_turbo_mask))
        quad(I_GLOW, c->x, c->y, c->w * 1.5f, c->h * 1.5f, 1, turbo_finger_down ? 0.75f : 0.4f, ww, wh);
      float grow = pressed ? 0.92f : 1;
      quad(c->icon, c->x, c->y, c->w * grow, c->h * grow, pressed ? 1.6f : 1, pressed ? 1 : a, ww, wh);
      if (c->icon == I_FF && !overlay_edit && overlay_ff_locked)
        overlay_string("3X", c->x, c->y - c->h * 0.72f, c->h * 0.34f, c->w * 1.4f, 1.2f, 1);
    }
    if ((disk_open && !overlay_edit) || (overlay_edit && sel == 15)) {
      for (int p = 0; p < 2; p++) {
        Control *pc = &popout[p];
        quad(I_GLOW, pc->x, pc->y, pc->w * 1.45f, pc->h * 1.45f, 1, 0.45f, ww, wh);
        quad(pc->icon, pc->x, pc->y, pc->w, pc->h, 1.15f, fmaxf(a, 0.85f), ww, wh);
      }
    }
    if (overlay_edit) {
      float x0, y0, w0, h0;
      toolbar_box(TB_BIGGER, ww, wh, &x0, &y0, &w0, &h0);
      overlay_text(T_EDIT_HINT, ww / 2.0f, y0 - 0.13f * unit, 0.03f * unit, ww * 0.9f, 1.1f, 1);
      for (int k = 0; k < TB_COUNT; k++) {
        float cx, cy, w, h; toolbar_box(k, ww, wh, &cx, &cy, &w, &h);
        bool off = (sel < 0 && k <= TB_SPLIT) || (k == TB_SPLIT && group_of(sel) < 0);
        quad(I_PANEL, cx, cy, w, h, 1, off ? 0.35f : 0.9f, ww, wh);
        float al = off ? 0.4f : 1;
        if (k == TB_SMALLER) overlay_string("-", cx, cy, 0.06f * unit, w, 1.2f, al);
        else if (k == TB_BIGGER) overlay_string("+", cx, cy, 0.06f * unit, w, 1.2f, al);
        else overlay_text(k == TB_SPLIT ? (sel >= 0 && group_of(sel) >= 0 && split[ww < wh][group_of(sel)] ? T_JOIN : T_SPLIT)
                          : k == TB_RESET ? T_RESET : T_DONE,
                          cx, cy, 0.03f * unit, w * 0.92f, 1.1f, al);
      }
    }
  }
  float shown = mouse_shown();
  if (remap_step < 0 && !menu_open && !overlay_edit && !touch_shown && shown > 0) {   /* the menu button alone, where the touch pad has it */
    layout(ww, wh);
    Control *m = &controls[ncontrols - 1];
    quad(m->icon, m->x, m->y, m->w, m->h, 1, overlay_touch_alpha / 100.0f * shown, ww, wh);
  }
  if (remap_step < 0 && !menu_open && !overlay_edit) {
    draw_fps(ww, wh);
  }
  if (overlay_paused && !menu_open) {   /* AUTO PAUSE: the picture dimmed, and the word */
    float s = (float)(ww < wh ? ww : wh);
    quad(I_WHITE, ww / 2.0f, wh / 2.0f, (float)ww, (float)wh, 0, 0.45f, ww, wh);
    overlay_text(T_PAUSED, ww / 2.0f, wh / 2.0f, 0.09f * s, ww * 0.9f, 1.2f, 1);
  }
  if (overlay_note_until && SDL_GetTicks() < overlay_note_until && !menu_open)   /* AUTO RESOLUTION: a short line */
    overlay_text(T_RES_LOWERED, ww / 2.0f, wh * 0.08f, 0.035f * (float)(ww < wh ? ww : wh), ww * 0.9f, 1.1f, 1);
  if (notice[0] && SDL_GetTicks() < notice_until) {   /* a message for the player: a dim band, one or two lines */
    float s = (float)(ww < wh ? ww : wh), gh = 0.035f * s, y = wh * 0.14f;
    int lines = 1; for (const char *c = notice; *c; c++) lines += *c == '\n';
    quad(I_WHITE, ww / 2.0f, y + (lines - 1) * gh * 0.8f, (float)ww, gh * (1.6f * (float)lines + 0.8f), 0, 0.7f, ww, wh);
    char line[160]; const char *p = notice; int i = 0;
    while (*p) {
      size_t l = 0; while (p[l] && p[l] != '\n' && l < sizeof line - 1) l++;
      memcpy(line, p, l); line[l] = 0;
      overlay_string(line, ww / 2.0f, y + i * gh * 1.6f, gh, ww * 0.94f, 1.2f, 1);
      p += l; if (*p == '\n') p++;
      i++;
    }
  }
  flush(ww, wh);
}
