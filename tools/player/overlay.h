/* Horizon Play's own drawing over the game: the touch pad, the button setup, the menu and the
 * drawn PlayStation controller of the keyboard screens (overlay.c, menu.c). */
#pragma once
#include <SDL.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include "lang.h"   /* the texts: T_ keys */

extern bool touch_shown;            /* the touch pad is on screen */
extern bool overlay_menu_tapped;    /* the touch pad's menu button was tapped */
/* EDIT LAYOUT: drag the controls where they suit; the program waits while it is on, and sees overlay_edit_ended when
 * DONE (or Escape) ends it. The choices are kept in settings.txt, one "touch_item" line each */
extern bool overlay_edit, overlay_edit_ended;
void overlay_edit_start(void);
void overlay_edit_stop(void);
void overlay_layout_save(FILE *f);
void overlay_layout_load(const char *line);
extern int overlay_touch_stick;   /* the touch pad's movement control: 0 D-pad, 1 joystick, 2 both */
extern bool overlay_ff_active;    /* true while FF is held or double-tap locked (3X speed) */
extern bool overlay_ff_locked;    /* true while FF is double-tap locked at 3X */
extern uint16_t overlay_turbo_mask;   /* bitmask of libretro joypad buttons locked to Hold-Turbo */
extern uint16_t overlay_turbo_fired;  /* bitmask of turbo-locked buttons currently outputting ON (for glow pulse) */
extern int overlay_turbo_frames;      /* core frames per half-cycle for Turbo (default 3 => ~10 Hz at 1X) */
extern int overlay_qs_action;         /* 0: none, 1: quick save requested, 2: quick load requested */
extern float overlay_safe_top, overlay_safe_bottom;   /* a portrait iPhone: the pixels its island and home bar cover (else 0) */
extern float overlay_pic_bottom;   /* a portrait window: where the game's picture ends, in pixels from the top (0: not known yet) */
extern int overlay_touch_size, overlay_touch_alpha;   /* the touch pad: size and opacity in percent */
extern Uint32 overlay_note_until;   /* AUTO RESOLUTION: until when the RESOLUTION LOWERED line is drawn (SDL ticks) */
extern bool overlay_paused;         /* AUTO PAUSE: the game is paused (a PAUSED line is drawn) */
extern int overlay_fps;
/* a newer release ("V0.0.11"), once known: shown for a while over the game, and in the menu */
void overlay_set_new_version(const char *tag);
void overlay_draw_new_version(float cx, float cy, float glyph_h, float alpha);             /* frames a second, shown small in the top left corner; < 0 hides it */

/* a notice for the player (online: the server refused this version...): up to two lines split by '\n', drawn over the game
 * until the SDL tick `until`, in the font's characters */
void overlay_set_notice(const char *text, Uint32 until);

/* the pictures, drawn at start into one texture */
enum { I_TRI, I_CIRCLE, I_CROSS, I_SQUARE, I_UP, I_DOWN, I_LEFT, I_RIGHT, I_DPAD,
       I_L1, I_L2, I_R1, I_R2, I_SELECT, I_START, I_PANEL, I_DOT, I_WHITE, I_MENU,
       I_PLAY, I_GAMEPAD, I_CARD, I_POWER, I_TOUCH, I_KEYBOARD, I_CHECK, I_FAIL, I_PENCIL, I_EXPORT, I_IMPORT,
       I_BACK, I_DROP, I_GEAR, I_SCREEN, I_SAVE, I_VOLUME, I_CAMERA, I_PAUSE, I_DIAG,
       I_GLOW, I_STICK, I_KNOB, I_FF, I_TURBO, I_L2_T, I_R2_T, I_SEL_C, I_STA_C, I_DISK, I_QSAVE, I_QLOAD, I_COUNT };

bool overlay_init(void);
void overlay_event(const SDL_Event *e, int ww, int wh);
uint16_t overlay_touch_bits(int ww, int wh);
void overlay_draw(int ww, int wh);
/* one picture centred at (cx, cy), w x h pixels, for the menu */
void overlay_quad(int icon, float cx, float cy, float w, float h, float bright, float alpha);
/* one of lang.h's texts (in the language in use) centred at (cx, cy), its letters glyph_h pixels high; wider than max_w it
 * is narrowed (to 0.75), then wrapped into up to three lines. Its width in pixels on one line: overlay_text_width */
float overlay_text_width(int key, float glyph_h);
void overlay_text(int key, float cx, float cy, float glyph_h, float max_w, float bright, float alpha);
/* any text in UTF-8 (shown in capitals), the same way */
float overlay_string_width(const char *s, float glyph_h);
void overlay_string(const char *s, float cx, float cy, float glyph_h, float max_w, float bright, float alpha);
/* a PlayStation controller, centred at (cx, cy), w pixels wide and w * PAD_RATIO high. lit: the button (controls.h's
 * order) shown lit, or -1; labels: up to two lines of text beside each button (NULL or "" for none) */
#define PAD_RATIO 0.533f
void overlay_pad(float cx, float cy, float w, int lit, const char *const labels[][2], float alpha);
int overlay_pad_hit(float cx, float cy, float w, float x, float y);   /* the button (or its label) at (x, y), or -1 */

/* the quick save slots' thumbnails (quicksave.h), kept in their own part of the atlas: slot i (0..OVERLAY_THUMBS-1) is
 * set from w * h RGB bytes (w, h at most 256 x 192), or cleared with w = 0; drawn fitted into the box, centred */
#define OVERLAY_THUMBS 8
void overlay_set_thumb(int i, const uint8_t *rgb, int w, int h);
bool overlay_has_thumb(int i);
void overlay_word(int key, float cx, float cy, float glyph_h, float max_w, float bright, float alpha);   /* one line, narrowed */
bool overlay_can_wrap(int key);   /* has a place to break a line (else it is only narrowed) */
bool overlay_has_glyphs(const char *utf8, int key);   /* the font has every character of it (key: the T_ it belongs to, or -1) */
void overlay_thumb(int i, float cx, float cy, float box_w, float box_h, float bright, float alpha);
