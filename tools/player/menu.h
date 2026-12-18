/* Horizon Play's menu and first-start question (menu.c, docs/player.md). */
#pragma once
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>

/* what the menu asks the program to do */
enum { MENU_NONE, MENU_QUIT, MENU_EXPORT, MENU_IMPORT, MENU_SETUP, MENU_TOUCH, MENU_PAD, MENU_SCALE, MENU_TOUCHPAD, MENU_WEBSITE,
       MENU_UPDATE_START, MENU_UPDATE_CANCEL, MENU_UPDATE_INSTALL, MENU_WIDE,
       MENU_QS_OPEN, MENU_QS_SAVE, MENU_QS_LOAD, MENU_QS_DELETE, MENU_SPEED, MENU_AUTOUPDATE,
       MENU_VOLUME, MENU_FFSOUND, MENU_AUTOPAUSE, MENU_AUTORES, MENU_SCREENSHOT, MENU_DIAG, MENU_LANGUAGE, MENU_EDIT, MENU_GRAPHICS };

extern bool menu_open;
extern int menu_volume;               /* MENU_VOLUME: the sound's level in percent (0 is muted) */
extern int menu_ff_sound;             /* MENU_FFSOUND: smooth resampled sound during fast-forward: 1 yes, 0 muted */
extern int menu_auto_pause;           /* MENU_AUTOPAUSE: pause when the window loses focus (or the app goes away): 1 yes, 0 no */
extern int menu_auto_res;             /* MENU_AUTORES: lower the internal resolution when the game runs slow: 1 yes, 0 no */
extern int menu_pgxp;                /* MENU_GRAPHICS: PGXP geometry correction (steadier 3D): 1 yes, 0 no (default) */
enum { FILTER_OFF, FILTER_JINC2, FILTER_XBR };
extern int menu_filter;              /* MENU_GRAPHICS: the texture filter, FILTER_*: off (default, nearest), JINC2 or xBR */
extern int menu_speed;                /* MENU_SPEED: 1, 2 or 4 core frames per shown frame */
extern int menu_scale;                /* MENU_SCALE: the resolution scale chosen */
/* MENU_TOUCHPAD: overlay_touch_size or overlay_touch_alpha changed (overlay.h) */
void menu_set_scales(const int *scales, int n, int now);   /* the resolution's choices, and the one in use */
/* the picture's shape: WIDE_AUTO (the screen's), WIDE_OFF (4:3, the original) or a fixed ratio; the game reads it at
 * its start, so a new choice is used from the next start (the screen says so) */
enum { WIDE_AUTO, WIDE_OFF, WIDE_16_9, WIDE_16_10, WIDE_18_9, WIDE_20_9, WIDE_CHOICES };
extern int menu_wide;                 /* MENU_WIDE: the shape chosen (kept for the next start) */
void menu_set_wide(int chosen);       /* the shape in settings.txt */
void menu_show_first(bool ask_card);  /* the first start: (a memory card from before?) touch, or controller? */
void menu_show(void);                 /* the menu: continue, controls, memory card, quit */
void menu_show_pad(void);             /* the controller screen: choose a button to set again, nothing lit */
extern int menu_setup_button;         /* MENU_SETUP: that button alone, or -1 for every button in turn */
void menu_show_update(void);          /* a newer release (overlay_set_new_version): update (MENU_UPDATE_START), the website
                                         (MENU_WEBSITE) or later */
extern int menu_auto_update;          /* MENU_AUTOUPDATE: AUTO UPDATE (the update downloads while the game runs) chosen: 1 yes, 0 no */
/* what the background download has done, for the notice and the menu: ready (every file there and checked), or the
 * percent done (-1: nothing is downloading) */
void menu_set_update_state(bool ready, int percent);
void menu_set_updater(bool on);       /* the program can update itself: the UPDATE card and its screens (update.h) */
void menu_update_failed(const char *msg, bool retry);   /* back to the notice with what went wrong */
void menu_back(void);                 /* Back / Escape */
void menu_event(const SDL_Event *e, int ww, int wh);
int menu_frame(uint16_t bits);        /* once a frame while open, with the buttons held: a MENU_ action */
void menu_file_result(bool ok, const char *title, const char *l1, const char *l2, const char *l3);   /* a screenshot or a diagnostics
                                         file was made (or not): this screen says where, until a press */
void menu_card_result(bool ok, const char *title, const char *l1, const char *l2);   /* the import's message */
void menu_result(int r);              /* an export or import ended: 1 done, 0 failed, -1 cancelled */
bool menu_waiting_drop(void);         /* (desktop) waiting for a memory card file dropped on the window */
void menu_draw(int ww, int wh);

/* quick saves (quicksave.h): the QUICK SAVES card is offered while this is on; the slot screen asks the program to
 * refresh its slots (MENU_QS_OPEN), save (MENU_QS_SAVE), load (MENU_QS_LOAD) or delete (MENU_QS_DELETE) menu_qs_slot,
 * and gets the slots again (menu_qs_set) and the outcome (menu_qs_result) back */
enum { QR_SAVED, QR_LOADED, QR_DELETED, QR_SAVE_FAILED, QR_LOAD_FAILED, QR_OLD, QR_BUSY, QR_NOT_NOW };
extern int menu_qs_slot;
void menu_set_quicksaves(bool on);
void menu_qs_set(int slot, int status /* QS_ (quicksave.h) */, long long time, const char *version, bool same_build, bool has_blob);
void menu_qs_result(int qr);
