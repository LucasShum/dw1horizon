/* Horizon Play's menu (docs/player.md). SELECT and START together (or the touch pad's menu button) pause the game
 * and show big pictures, each with a word in English under it:
 *
 *   play            back to the game
 *   controls        controller or keyboard (a tap or a click anywhere shows the touch pad):
 *                     controller  keep the buttons or set them (controls.c)
 *                     keyboard    a PlayStation controller drawn with each button's key, and the layouts RETROARCH,
 *                                 DUCKSTATION, EPSXE (the picture shows the focused one's keys) and CUSTOM: each
 *                                 button in turn asks for its key; a tap, a click or the arrows and confirm on one
 *                                 button set that one alone
 *   memory card     export (a file picker on Android, the save folder opened on a computer) or import (a file
 *                   picker, or a file dropped on the window); the card in use is backed up first
 *   gear            settings: resolution (the core's internal resolution scale, settings.txt) and aspect ratio
 *                   (AUTO, 4:3, 16:9, 16:10, 18:9, 20:9: the game's picture width, used from the next start)
 *   power           quit
 *
 * When a newer release is out, a screen says so once at start (NEW VERSION V0.0.11 AT DW1HORIZON.COM) with two
 * cards: download (the website opens) and later (back to the game).
 *
 * Nothing is asked about the controls before the game. On Android a new install with no memory
 * card first offers to import one (the copy HorizonActivity keeps in Documents) or to start a new game. The pictures
 * are chosen with a tap or the mouse, or with the pad's arrows and Cross, Circle or START; Triangle goes back.
 */
#include "menu.h"
#include "overlay.h"
#include "controls.h"
#include "lang.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "libretro.h"
#include "quicksave.h"
#ifdef HORIZON_UPDATER
#include "update.h"
#endif

bool menu_open;

enum { S_RESTORE, S_MAIN, S_PADCHECK, S_CARD, S_WAIT, S_DROP, S_RESULT, S_SETTINGS, S_SCALE, S_WIDE, S_TSIZE, S_TALPHA, S_UPDATE,
       S_CONTROLS, S_LAYOUT, S_KEYS, S_PADKEYS, S_UPDATING, S_QS, S_QSACT, S_QSASK, S_QSMSG, S_SPEED, S_AUTOUPD, S_VOLUME, S_AUTOPAUSE, S_AUTORES, S_PGXP, S_XBR, S_FILEMSG, S_LANG, S_STICK, S_SEC_DISPLAY, S_SEC_GAME, S_SEC_TOUCH, S_SEC_SYSTEM };
static int screen, focus, result_ok, touched = -3;
static Uint32 result_at;
static bool first;            /* the new install's card question: no way back, the game waits for an answer */
static bool fire, fire_back;  /* a tap or click to act on in the next frame */
static int fire_card;
static int card_screen;   /* where the memory card's screens return to: S_CARD, or S_RESTORE */
static uint16_t prev;
static bool capturing, capture_chain;
static int asked;   /* the button whose key was asked for last */   /* S_KEYS: a key is being asked for (and then the next button's) */

typedef struct { int icon, icon2, action, word; } Card;
enum { A_CONTINUE = 100, A_CONTROLS, A_CARD, A_CHECK, A_NEW, A_SETTINGS, A_RESOLUTION, A_TSIZE, A_TALPHA, A_ASPECT, A_STICK,
       A_CONTROLLER, A_KEYBOARD, A_CUSTOM, A_QS, A_QS_LOAD, A_QS_SAVE, A_QS_DELETE, A_YES, A_NO, A_SPEED, A_AUTOUPD, A_AUTO_YES, A_AUTO_NO, A_VOLUME, A_FFSOUND, A_AUTOPAUSE, A_AUTORES, A_PGXP, A_XBR, A_SHOT, A_DIAG, A_LANGUAGE, A_EDIT, A_SEC_DISPLAY, A_SEC_GAME, A_SEC_TOUCH, A_SEC_SYSTEM, A_PRESET /* + KEYS_ */,
       A_SCALE = 200 /* + N */, A_WIDE = 250 /* + WIDE_ */, A_SIZE = 300 /* + percent */, A_ALPHA = 500 /* + percent */, A_SPEEDX = 700 /* + 1, 2 or 4 */, A_VOLX = 900 /* + percent */, A_YN = 1100 /* + 2 * YN_ setting + 0 yes, 1 no */, A_FILTERX = 1200 /* + FILTER_ */, A_LANGX = 1300 /* + LANG_, or + 99 for AUTO */, A_STICKX = 1400 /* + 0 D-pad, + 1 joystick, + 2 both */ };
enum { YN_PAUSE, YN_RES, YN_PGXP };
static const Card main_cards[] = {{I_PLAY, -1, A_CONTINUE, T_RESUME}, {I_GAMEPAD, I_KEYBOARD, A_CONTROLS, T_CONTROLS},
                                  {I_CARD, -1, A_CARD, T_CARD}, {I_GEAR, -1, A_SETTINGS, T_SETTINGS},
                                  {I_POWER, -1, MENU_QUIT, T_QUIT}};
/* the touch pad's cards only where there is a touch screen */
static const Card settings_cards[] = {{I_SCREEN, -1, A_RESOLUTION, T_RESOLUTION}, {T_R16_9, -1, A_ASPECT, T_ASPECT},
                                      {I_PLAY, -1, A_SPEED, T_GAME_SPEED}, {I_CROSS, -1, A_TSIZE, T_BUTTON_SIZE}, {I_CROSS, -1, A_TALPHA, T_OPACITY},
                                      {I_TOUCH, -1, A_EDIT, T_EDIT_LAYOUT}, {I_DPAD, -1, A_STICK, T_MOVE_PAD}};
static const Card stick_cards[] = {{I_DPAD, -1, A_STICKX + 0, T_DPAD}, {I_STICK, -1, A_STICKX + 1, T_JOYSTICK},
                                   {I_STICK, I_DPAD, A_STICKX + 2, T_BOTH}};
/* the game's speed: how many of the console's frames run for each one shown (the sound plays the last) */
static const Card speed_cards[] = {{T_X1, -1, A_SPEEDX + 1, T_NORMAL}, {T_X2, -1, A_SPEEDX + 2, T_FAST}, {T_X4, -1, A_SPEEDX + 4, T_FASTER}};
int menu_speed = 1;
/* the sound's level: the card shows the percent as a word, the word under it says PERCENT (MUTE for 0) */
static const Card volume_card = {I_VOLUME, -1, A_VOLUME, T_VOLUME};
static const Card volume_cards[] = {{T_V0, -1, A_VOLX + 0, T_MUTE}, {T_V25, -1, A_VOLX + 25, T_PERCENT}, {T_V50, -1, A_VOLX + 50, T_PERCENT},
                                    {T_V75, -1, A_VOLX + 75, T_PERCENT}, {T_V100, -1, A_VOLX + 100, T_PERCENT}};
int menu_volume = 100;
/* AUTO PAUSE: the settings card and its two choices */
static const Card ffsound_card = {I_VOLUME, -1, A_FFSOUND, T_FF_SOUND};
int menu_ff_sound = 1;
static const Card autopause_card = {I_PAUSE, -1, A_AUTOPAUSE, T_AUTO_PAUSE};
static const Card autopause_cards[] = {{I_CHECK, -1, A_YN + 2 * YN_PAUSE, T_YES}, {I_FAIL, -1, A_YN + 2 * YN_PAUSE + 1, T_NO}};
int menu_auto_pause = 1;
static const Card autores_card = {I_SCREEN, -1, A_AUTORES, T_AUTO_RESOLUTION};
static const Card autores_cards[] = {{I_CHECK, -1, A_YN + 2 * YN_RES, T_YES}, {I_FAIL, -1, A_YN + 2 * YN_RES + 1, T_NO}};
int menu_auto_res = 1;
/* PGXP (a graphics option of the emulator DuckStation): off by default, a yes/no; TEXTURE FILTER: off, JINC2 or xBR */
static const Card pgxp_card = {I_SCREEN, -1, A_PGXP, T_PGXP};
static const Card pgxp_cards[] = {{I_CHECK, -1, A_YN + 2 * YN_PGXP, T_YES}, {I_FAIL, -1, A_YN + 2 * YN_PGXP + 1, T_NO}};
int menu_pgxp = 0;
static const Card xbr_card = {I_SCREEN, -1, A_XBR, T_TEXTURE_FILTER};
static const Card xbr_cards[] = {{I_FAIL, -1, A_FILTERX + FILTER_OFF, T_NO}, {I_CHECK, -1, A_FILTERX + FILTER_JINC2, T_JINC2}, {I_CHECK, -1, A_FILTERX + FILTER_XBR, T_XBR}};
int menu_filter = FILTER_OFF;
/* SCREENSHOT and DIAGNOSTICS: one tap does it; the result screen (S_FILEMSG) says where the file went */
static const Card shot_card = {I_CAMERA, -1, A_SHOT, T_SCREENSHOT};
static const Card diag_card = {I_DIAG, -1, A_DIAG, T_DIAGNOSTICS};
/* LANGUAGE: the settings card shows the language in use by its own name; its screen has AUTO and each language by its name */
static Card lang_cards[LANG_COUNT + 1];
static void lang_cards_init(void) {
  lang_cards[0] = (Card){T_AUTO, -1, A_LANGX + 99, -1};
  for (int i = 0; i < LANG_COUNT; i++) lang_cards[i + 1] = (Card){T_LN_EN + i, -1, A_LANGX + i, -1};
}
static bool file_ok;
static bool file_card;   /* the message is the memory card import's */
static void file_done(void);
static char file_title[48], file_line[3][96];
static Uint32 file_at;
static int file_from = A_SHOT;   /* the card it came from */
/* the yes/no settings' value, by YN_ */
static int *yn_value(int which) { return which == YN_PAUSE ? &menu_auto_pause : which == YN_RES ? &menu_auto_res : which == YN_PGXP ? &menu_pgxp : NULL; }
/* the aspect ratio's choices: the ratio as the card, the word under it what it is */
static const Card wide_cards[] = {{T_AUTO, -1, A_WIDE + WIDE_AUTO, T_THIS_SCREEN}, {T_R4_3, -1, A_WIDE + WIDE_OFF, T_ORIGINAL},
                                  {T_R16_9, -1, A_WIDE + WIDE_16_9, T_WIDE}, {T_R16_10, -1, A_WIDE + WIDE_16_10, T_WIDE},
                                  {T_R18_9, -1, A_WIDE + WIDE_18_9, T_WIDE}, {T_R20_9, -1, A_WIDE + WIDE_20_9, T_WIDE}};
int menu_wide;
static int wide_running;   /* the shape this run started with */
/* the touch pad's choices: each card shows a button at that size or opacity */
static const Card tsize_cards[] = {{I_CROSS, -1, A_SIZE + 75, T_SMALL}, {I_CROSS, -1, A_SIZE + 100, T_MEDIUM},
                                   {I_CROSS, -1, A_SIZE + 115, T_LARGE}, {I_CROSS, -1, A_SIZE + 130, T_HUGE}};
static const Card talpha_cards[] = {{I_CROSS, -1, A_ALPHA + 25, T_FAINT}, {I_CROSS, -1, A_ALPHA + 50, T_LIGHT},
                                    {I_CROSS, -1, A_ALPHA + 75, T_SOLID}, {I_CROSS, -1, A_ALPHA + 100, T_FULL}};
/* the resolution's choices: the card shows the scale (a word), the word under it the picture's height */
static Card scale_cards[8];
static int scale_count, scale_now;
int menu_scale;
/* no TOUCH card: a tap anywhere brings the touch pad up */
static const Card mode_cards[] = {{I_GAMEPAD, -1, A_CONTROLLER, T_CONTROLLER}, {I_KEYBOARD, -1, A_KEYBOARD, T_KEYBOARD}};
/* the keyboard's layouts: the word is the card */
static const Card layout_cards[] = {{T_RETROARCH, -1, A_PRESET + KEYS_RETROARCH, -1},
                                    {T_DUCKSTATION, -1, A_PRESET + KEYS_DUCKSTATION, -1},
                                    {T_EPSXE, -1, A_PRESET + KEYS_EPSXE, -1}, {T_CUSTOM, -1, A_CUSTOM, -1}};
static const Card check_cards[] = {{I_CHECK, -1, A_CHECK, T_KEEP}, {I_PENCIL, -1, MENU_SETUP, T_SET}};
static const Card restore_cards[] = {{I_IMPORT, -1, MENU_IMPORT, T_IMPORT}, {I_PLAY, -1, A_NEW, T_NEW}};
static const Card website_cards[] = {{I_IMPORT, -1, MENU_WEBSITE, T_DOWNLOAD}, {I_PLAY, -1, A_CONTINUE, T_LATER}};
/* with the updater: UPDATE, the website, later (UPDATE is left out when no update can start from this disc) */
static const Card update_cards[] = {{I_IMPORT, -1, MENU_UPDATE_START, T_UPDATE}, {I_SCREEN, -1, MENU_WEBSITE, T_WEBSITE},
                                    {I_PLAY, -1, A_CONTINUE, T_LATER}};
/* AUTO UPDATE: the settings card, and its two choices */
static const Card autoupd_card = {I_IMPORT, -1, A_AUTOUPD, T_AUTO_UPDATE};
static const Card autoupd_cards[] = {{I_CHECK, -1, A_AUTO_YES, T_YES}, {I_FAIL, -1, A_AUTO_NO, T_NO}};
int menu_auto_update = 1;
static bool bg_ready; static int bg_percent = -1;   /* the background download (menu_set_update_state) */
void menu_set_update_state(bool ready, int percent) { bg_ready = ready; bg_percent = percent; }
static const Card cancel_cards[] = {{I_FAIL, -1, MENU_UPDATE_CANCEL, T_CANCEL}};
static bool updater;               /* this program can update itself */
static bool update_retry = true;   /* the UPDATE card is offered */
static char update_banner[160];    /* what went wrong (or was done), shown instead of the new version's line */
static bool want_cancel, install_sent;
static const Card card_cards[] = {{I_EXPORT, -1, MENU_EXPORT, T_EXPORT}, {I_IMPORT, -1, MENU_IMPORT, T_IMPORT}};

/* ---- quick saves ---- */
int menu_qs_slot;
static int menu_qs_cols;   /* the grid's columns as last drawn */
static bool qs_on;                 /* the QUICK SAVES card is offered */
static int qs_ask;                 /* S_QSASK: 0 overwrite, 1 delete */
static int qs_msg;                 /* S_QSMSG: a QR_ */
static Uint32 qs_msg_at;
static struct { int status; long long time; char version[32]; bool same, blob; } qs_view[QS_SLOTS];
static const Card qs_act_cards[] = {{I_IMPORT, -1, A_QS_LOAD, T_LOAD}, {I_SAVE, -1, A_QS_SAVE, T_SAVE}, {I_FAIL, -1, A_QS_DELETE, T_DELETE}};
static const Card qs_ask_cards[] = {{I_CHECK, -1, A_YES, T_YES}, {I_BACK, -1, A_NO, T_NO}};
void menu_set_quicksaves(bool on) { qs_on = on; }
void menu_qs_set(int slot, int status, long long time_, const char *version, bool same, bool blob) {
  if (slot < 0 || slot >= QS_SLOTS) return;
  qs_view[slot].status = status; qs_view[slot].time = time_; qs_view[slot].same = same; qs_view[slot].blob = blob;
  snprintf(qs_view[slot].version, sizeof qs_view[slot].version, "%s", version ? version : "");
}
static bool qs_used(int i) { return i >= 0 && i < QS_SLOTS && qs_view[i].status == QS_OK; }

static const Card *cards(int *n) {
  switch (screen) {
  case S_MAIN: {
    static Card list[12];
    int k = 0;
    for (size_t i = 0; i < sizeof main_cards / sizeof *main_cards; i++) {
      list[k++] = main_cards[i];
      if (qs_on && main_cards[i].action == A_CARD) list[k++] = (Card){I_SAVE, -1, A_QS, T_QUICK_SAVES};
    }
    *n = k; return list;
  }
  case S_QSACT: *n = 3; return qs_act_cards;
  case S_QSASK: *n = 2; return qs_ask_cards;
  case S_CONTROLS: *n = 2; return mode_cards;
  case S_LAYOUT: *n = 4; return layout_cards;
  case S_PADCHECK: *n = 2; return check_cards;
  case S_CARD: *n = 2; return card_cards;
  case S_RESTORE: *n = 2; return restore_cards;
  case S_UPDATE:
    if (!updater) { *n = 2; return website_cards; }
    if (update_retry) {
      static Card uc[3];   /* the first card says so when the update is already downloaded */
      memcpy(uc, update_cards, sizeof uc);
      if (bg_ready) uc[0].word = T_UPDATE_READY;
      *n = 3; return uc;
    }
    *n = 2; return update_cards + 1;
  case S_UPDATING: *n = 1; return cancel_cards;
  case S_SETTINGS: {   /* the sections; each has its own screen of cards */
    static Card sc[4];
    int k = 0;
    sc[k++] = (Card){I_SCREEN, -1, A_SEC_DISPLAY, T_SEC_DISPLAY};
    sc[k++] = (Card){I_VOLUME, -1, A_SEC_GAME, T_SEC_GAME};
    if (SDL_GetNumTouchDevices() > 0 || touch_shown) sc[k++] = (Card){I_TOUCH, -1, A_SEC_TOUCH, T_TOUCH};
    sc[k++] = (Card){I_GEAR, -1, A_SEC_SYSTEM, T_SEC_SYSTEM};
    *n = k; return sc;
  }
  case S_SEC_DISPLAY: {
    static Card sc[5];
    sc[0] = settings_cards[0]; sc[1] = settings_cards[1]; sc[2] = autores_card; sc[3] = pgxp_card; sc[4] = xbr_card;
    *n = 5; return sc;
  }
  case S_SEC_GAME: {
    static Card sc[4];
    sc[0] = settings_cards[2]; sc[1] = volume_card; sc[2] = ffsound_card; sc[3] = autopause_card;
    *n = 4; return sc;
  }
  case S_SEC_TOUCH: {
    static Card sc[4];
    for (int i = 0; i < 4; i++) sc[i] = settings_cards[3 + i];
    *n = 4; return sc;
  }
  case S_SEC_SYSTEM: {
    static Card sc[5];
    int k = 0;
    sc[k++] = (Card){T_LN_EN + lang_current, -1, A_LANGUAGE, T_LANGUAGE};
    if (updater) sc[k++] = autoupd_card;
    sc[k++] = shot_card;
    sc[k++] = diag_card;
    *n = k; return sc;
  }
  case S_LANG: lang_cards_init(); *n = LANG_COUNT + 1; return lang_cards;
  case S_AUTOUPD: *n = 2; return autoupd_cards;
  case S_WIDE: *n = WIDE_CHOICES; return wide_cards;
  case S_SPEED: *n = 3; return speed_cards;
  case S_VOLUME: *n = 5; return volume_cards;
  case S_AUTOPAUSE: *n = 2; return autopause_cards;
  case S_AUTORES: *n = 2; return autores_cards;
  case S_PGXP: *n = 2; return pgxp_cards;
  case S_XBR: *n = 3; return xbr_cards;
  case S_TSIZE: *n = 4; return tsize_cards;
  case S_TALPHA: *n = 4; return talpha_cards;
  case S_STICK: *n = 3; return stick_cards;
  case S_SCALE: *n = scale_count; return scale_cards;
  }
  *n = 0; return NULL;
}

static int header(void) {
  switch (screen) {
  case S_PADCHECK: return I_GAMEPAD;
  case S_CARD: case S_RESTORE: return I_CARD;
  case S_SETTINGS: case S_SEC_SYSTEM: return I_GEAR;
  case S_SEC_DISPLAY: return I_SCREEN;
  case S_SEC_GAME: return I_VOLUME;
  case S_SEC_TOUCH: return I_TOUCH;
  case S_SCALE: case S_WIDE: return I_SCREEN;
  case S_SPEED: return I_PLAY;
  case S_VOLUME: return I_VOLUME;
  case S_AUTOPAUSE: return I_PAUSE;
  case S_AUTORES: case S_PGXP: case S_XBR: return I_SCREEN;
  case S_UPDATING: case S_AUTOUPD: return I_IMPORT;
  case S_TSIZE: case S_TALPHA: case S_STICK: return I_TOUCH;
  }
  return -1;
}

/* ---- list screens: SETTINGS and its sections (and the main menu in a tall window) are rows, each with its icon, its
 * name and the value it has now, instead of a line of small cards; a yes/no row switches at a tap ---- */
static bool is_list(int ww, int wh) {
  return screen == S_SETTINGS || (screen >= S_SEC_DISPLAY && screen <= S_SEC_SYSTEM) || (screen == S_MAIN && ww < wh);
}
static int list_title(void) {
  switch (screen) {
  case S_SETTINGS: return T_SETTINGS;
  case S_SEC_DISPLAY: return T_SEC_DISPLAY;
  case S_SEC_GAME: return T_SEC_GAME;
  case S_SEC_TOUCH: return T_TOUCH;
  case S_SEC_SYSTEM: return T_SEC_SYSTEM;
  }
  return -1;
}
static bool is_toggle(int action) { return action == A_FFSOUND || action == A_AUTOPAUSE || action == A_AUTORES || action == A_PGXP || action == A_AUTOUPD; }
static int toggle_value(int action) {
  return action == A_FFSOUND ? menu_ff_sound : action == A_AUTOPAUSE ? menu_auto_pause : action == A_AUTORES ? menu_auto_res : action == A_PGXP ? menu_pgxp : menu_auto_update;
}
/* the word that says what a row is set to now (-1: none) */
static int row_value(int action) {
  switch (action) {
  case A_RESOLUTION:
    for (int i = 0; i < scale_count; i++) if (scale_cards[i].action == A_SCALE + scale_now) return scale_cards[i].icon;
    return -1;
  case A_ASPECT: return wide_cards[menu_wide].icon;
  case A_SPEED: return menu_speed == 4 ? T_X4 : menu_speed == 2 ? T_X2 : T_X1;
  case A_VOLUME: return menu_volume <= 0 ? T_MUTE : menu_volume < 38 ? T_V25 : menu_volume < 63 ? T_V50 : menu_volume < 88 ? T_V75 : T_V100;
  case A_FFSOUND: case A_AUTOPAUSE: case A_AUTORES: case A_PGXP: case A_AUTOUPD: return toggle_value(action) ? T_YES : T_NO;
  case A_XBR: return xbr_cards[menu_filter].word;
  case A_TSIZE:
    for (size_t i = 0; i < sizeof tsize_cards / sizeof *tsize_cards; i++) if (tsize_cards[i].action == A_SIZE + overlay_touch_size) return tsize_cards[i].word;
    return -1;
  case A_TALPHA:
    for (size_t i = 0; i < sizeof talpha_cards / sizeof *talpha_cards; i++) if (talpha_cards[i].action == A_ALPHA + overlay_touch_alpha) return talpha_cards[i].word;
    return -1;
  case A_STICK: return overlay_touch_stick == 2 ? T_BOTH : overlay_touch_stick ? T_JOYSTICK : T_DPAD;
  case A_LANGUAGE: return T_LN_EN + lang_current;
  }
  return -1;
}
/* a line under the list about the row in focus (-1: none) */
static int row_hint(int action) {
  switch (action) {
  case A_AUTOPAUSE: return T_PAUSES_FOCUS;
  case A_AUTORES: return T_LOWERS_SIZE;
  case A_PGXP: return T_HINT_PGXP;
  case A_XBR: return T_HINT_FILTER;
  }
  return -1;
}

/* the screens with a line of their own at the top instead of a picture */
static bool has_banner(void) { return screen == S_UPDATE; }

static void go(int s) {
  screen = s; focus = 0; touched = -3;
  if (s == S_UPDATING) install_sent = false;
  if (s == S_RESTORE || s == S_CARD) card_screen = s;
  if (s == S_PADKEYS) focus = -1;
  if (s == S_QS) focus = menu_qs_slot;
  if (s == S_QSASK) focus = 1;   /* NO */
  if (s == S_LAYOUT) { int p = controls_key_preset(); focus = p >= 0 ? p : 3; }
  if (s == S_SCALE) for (int i = 0; i < scale_count; i++) if (scale_cards[i].action == A_SCALE + scale_now) focus = i;
  if (s == S_WIDE) focus = menu_wide;
  if (s == S_AUTOPAUSE) focus = menu_auto_pause ? 0 : 1;
  if (s == S_AUTORES) focus = menu_auto_res ? 0 : 1;
  if (s == S_PGXP) focus = menu_pgxp ? 0 : 1;
  if (s == S_XBR) focus = menu_filter;
  if (s == S_VOLUME) focus = menu_volume / 25 > 4 ? 4 : menu_volume / 25;
  if (s == S_SPEED) focus = menu_speed == 4 ? 2 : menu_speed == 2 ? 1 : 0;
  if (s == S_AUTOUPD) focus = menu_auto_update ? 0 : 1;
  if (s == S_STICK) focus = (overlay_touch_stick >= 0 && overlay_touch_stick <= 2) ? overlay_touch_stick : 2;
  if (s == S_LANG) focus = lang_choice() < 0 ? 0 : lang_choice() + 1;
  for (int i = 0; i < 4; i++) {
    if (s == S_TSIZE && tsize_cards[i].action == A_SIZE + overlay_touch_size) focus = i;
    if (s == S_TALPHA && talpha_cards[i].action == A_ALPHA + overlay_touch_alpha) focus = i;
  }
}

/* a screen, with the focus on the card that opened the screen we come back from */
static void go_focus(int s, int action) {
  go(s);
  int n; const Card *c = cards(&n);
  for (int i = 0; c && i < n; i++) if (c[i].action == action) focus = i;
}

void menu_set_scales(const int *scales, int n, int now) {
  static const struct { int scale, card, word; } names[] = {
    {1, T_1X, T_ORIGINAL}, {2, T_2X, T_480P}, {3, T_3X, T_720P}, {4, T_4X, T_960P}, {6, T_6X, T_1440P}, {8, T_8X, T_1920P}};
  scale_count = 0; scale_now = now;
  for (int i = 0; i < n && scale_count < 8; i++)
    for (size_t j = 0; j < sizeof names / sizeof *names; j++)
      if (names[j].scale == scales[i])
        scale_cards[scale_count++] = (Card){names[j].card, -1, A_SCALE + scales[i], names[j].word};
}

void menu_set_wide(int chosen) { menu_wide = wide_running = chosen; }

static void open_at(int s) { menu_open = true; prev = 0xFFFF; fire = fire_back = false; go(s); }
void menu_show_first(bool ask_card) {
  first = true; open_at(ask_card ? S_RESTORE : S_CONTROLS);
}
/* after the new install's card question: the game */
static void after_restore(void) {
  card_screen = S_CARD;
  menu_open = false; first = false;
}
void menu_show(void) { first = false; card_screen = S_CARD; open_at(S_MAIN); }
int menu_setup_button = -1;
void menu_show_pad(void) { first = false; card_screen = S_CARD; open_at(S_PADKEYS); }
void menu_show_update(void) { first = false; card_screen = S_CARD; update_banner[0] = 0; update_retry = true; open_at(S_UPDATE); }
void menu_set_updater(bool on) { updater = on; }
static bool update_banner_test;   /* the banner says a test run ended, not that the update failed */
static void update_failed(const char *msg, bool retry, bool test) {
  snprintf(update_banner, sizeof update_banner, "%s", msg ? msg : "");
  update_banner_test = test;
  update_retry = retry;
  if (!menu_open) open_at(S_UPDATE); else go(S_UPDATE);
}
void menu_update_failed(const char *msg, bool retry) { update_failed(msg, retry, false); }
static void close_menu(void) { menu_open = false; first = false; }

void menu_back(void) {
  switch (screen) {
  case S_MAIN: case S_UPDATE: close_menu(); break;
  case S_UPDATING: want_cancel = true; break;
  case S_CARD: go_focus(S_MAIN, A_CARD); break;
  case S_SETTINGS: go_focus(S_MAIN, A_SETTINGS); break;
  case S_SEC_DISPLAY: go_focus(S_SETTINGS, A_SEC_DISPLAY); break;
  case S_SEC_GAME: go_focus(S_SETTINGS, A_SEC_GAME); break;
  case S_SEC_TOUCH: go_focus(S_SETTINGS, A_SEC_TOUCH); break;
  case S_SEC_SYSTEM: go_focus(S_SETTINGS, A_SEC_SYSTEM); break;
  case S_SCALE: go_focus(S_SEC_DISPLAY, A_RESOLUTION); break;
  case S_TSIZE: go_focus(S_SEC_TOUCH, A_TSIZE); break;
  case S_TALPHA: go_focus(S_SEC_TOUCH, A_TALPHA); break;
  case S_STICK: go_focus(S_SEC_TOUCH, A_STICK); break;
  case S_WIDE: go_focus(S_SEC_DISPLAY, A_ASPECT); break;
  case S_SPEED: go_focus(S_SEC_GAME, A_SPEED); break;
  case S_AUTOUPD: go_focus(S_SEC_SYSTEM, A_AUTOUPD); break;
  case S_VOLUME: go_focus(S_SEC_GAME, A_VOLUME); break;
  case S_AUTOPAUSE: go_focus(S_SEC_GAME, A_AUTOPAUSE); break;
  case S_AUTORES: go_focus(S_SEC_DISPLAY, A_AUTORES); break;
  case S_PGXP: go_focus(S_SEC_DISPLAY, A_PGXP); break;
  case S_XBR: go_focus(S_SEC_DISPLAY, A_XBR); break;
  case S_LANG: go_focus(S_SEC_SYSTEM, A_LANGUAGE); break;
  case S_CONTROLS: go_focus(S_MAIN, A_CONTROLS); break;
  case S_PADCHECK: case S_LAYOUT: {   /* back to the card that was chosen */
    int card = screen == S_LAYOUT ? 1 : 0;
    go(S_CONTROLS); focus = card;
    break;
  }
  case S_KEYS:   /* a key being asked for: not any more; else back to the layouts */
    if (capturing) { controls_capture_stop(); capturing = false; prev = 0xFFFF; }
    else go(S_LAYOUT);
    break;
  case S_PADKEYS: go(S_PADCHECK); focus = 1; break;
  case S_DROP: go(card_screen); break;
  case S_QS: go_focus(S_MAIN, A_QS); break;
  case S_QSACT: go(S_QS); break;
  case S_QSASK: go(S_QSACT); break;
  case S_QSMSG: qs_msg_at = 0; break;   /* menu_frame goes on from here */
  case S_FILEMSG: file_done(); break;
  }
}

void menu_result(int r) {
  if (r < 0) { go(card_screen); return; }
  result_ok = r > 0; result_at = SDL_GetTicks(); go(S_RESULT);
}

void menu_file_result(bool ok, const char *title, const char *l1, const char *l2, const char *l3) {
  const char *src[4] = {title, l1, l2, l3};
  for (int i = 0; i < 4; i++) {   /* (the overlay shows everything in capitals) */
    char *d = i ? file_line[i - 1] : file_title; size_t n = i ? sizeof file_line[0] : sizeof file_title, k = 0;
    for (const char *c = src[i]; c && *c && k + 1 < n; c++) d[k++] = *c;
    d[k] = 0;
  }
  file_ok = ok; file_card = false; file_at = SDL_GetTicks();
  go(S_FILEMSG);
}

void menu_card_result(bool ok, const char *title, const char *l1, const char *l2) {
  menu_file_result(ok, title, l1, l2, "");
  file_card = true;
}

/* leaving the message: back where it came from. After an added save the menu closes and the game starts again */
static void file_done(void) {
  if (!file_card) go_focus(S_SEC_SYSTEM, file_from);
  else if (!file_ok) go(card_screen);
  else if (card_screen == S_RESTORE) after_restore();
  else close_menu();
}

void menu_qs_result(int qr) {
  if (qr == QR_LOADED) { close_menu(); return; }
  qs_msg = qr; qs_msg_at = SDL_GetTicks();
  go(S_QSMSG);
}

bool menu_waiting_drop(void) { return menu_open && screen == S_DROP; }

/* ---- layout ---- */
static float S(int ww, int wh) { return ww < wh ? (float)ww : (float)wh; }

/* many cards (the main menu with QUICK SAVES, the settings): rows of as many as keep the cards big, the words under
 * them in the pitch of a row. The columns are kept for the arrows (grid_cols). */
static int grid_cols = 1;
static void grid(int n, int ww, int wh, int *cols, float *size, float *top, float *pitch) {
  float s = S(ww, wh), gap = 0.05f * s, label = 0.1f * s;
  float t = screen == S_MAIN ? 0.12f * s : 0.2f * s;
  float bottom = wh - (screen == S_MAIN ? 0.2f * s : 0.05f * s);
  if (screen == S_MAIN) t = wh * 0.12f;
  int best = 1; float best_size = 0;
  for (int c = 1; c <= n; c++) {
    int rows = (n + c - 1) / c;
    float k = fminf(fminf(0.25f * s, (ww - gap * (c + 1)) / c), (bottom - t) / rows - label - gap * 0.5f);
    if (k > best_size + 1e-3f) { best_size = k; best = c; }
  }
  int rows = (n + best - 1) / best;
  *cols = best; *size = best_size; *pitch = best_size + label + gap * 0.5f;
  *top = t + ((bottom - t) - rows * *pitch) / 2;
}

/* whether n cards go in a grid instead of one row */
static bool use_grid(int n, int ww, int wh) {
  float s = S(ww, wh), gap = 0.05f * s;
  return n >= 6 && fminf(0.36f * s, (ww - gap * (n + 1)) / n) < 0.2f * s && (screen == S_LANG);
}

static void card_rect(int i, int n, int ww, int wh, float *cx, float *cy, float *w, float *h) {
  float s = S(ww, wh), gap = 0.05f * s;
  grid_cols = 1;
  if (screen == S_LAYOUT) {   /* low, wide cards under the controller */
    gap = 0.035f * s;
    *w = fminf(0.28f * s, (ww - gap * (n + 1)) / n); *h = 0.11f * s;
    *cx = ww / 2.0f + (i - (n - 1) / 2.0f) * (*w + gap);
    *cy = wh - 0.11f * s;
    return;
  }
  if (is_list(ww, wh)) {   /* rows under the title */
    float rgap = 0.018f * s, top = 0.3f * s, room = wh - top - 0.12f * s;
    float rh = fminf(0.115f * s, (room - rgap * (n - 1)) / n);
    *w = fminf(ww * 0.92f, 1.3f * s); *h = rh;
    *cx = ww / 2.0f; *cy = top + i * (rh + rgap) + rh / 2;
    return;
  }
  float cs = fminf(0.36f * s, (ww - gap * (n + 1)) / n);
  if (use_grid(n, ww, wh)) {   /* too many for one row: a grid */
    int cols; float gs, top, pitch;
    grid(n, ww, wh, &cols, &gs, &top, &pitch);
    grid_cols = cols;
    *w = *h = gs;
    *cx = ww / 2.0f + (i % cols - (cols - 1) / 2.0f) * (gs + gap);
    *cy = top + (i / cols) * pitch + gs / 2;
    return;
  }
  if (screen == S_QSACT || screen == S_QSASK) {   /* under the slot's picture */
    cs = fminf(0.24f * s, (ww - gap * (n + 1)) / n);
    *w = *h = cs; *cx = ww / 2.0f + (i - (n - 1) / 2.0f) * (cs + gap); *cy = wh * 0.7f;
    return;
  }
  if (screen == S_UPDATING) { *w = *h = 0.2f * s; *cx = ww / 2.0f; *cy = wh * 0.76f; return; }
  *w = *h = cs;
  *cx = ww / 2.0f + (i - (n - 1) / 2.0f) * (cs + gap);
  *cy = header() >= 0 || has_banner() ? wh * 0.6f : wh * 0.5f;
}

/* the slot grid: 4 across and 2 down (2 and 4 on a tall window); each cell a picture with two lines under it */
static void qs_cell(int i, int ww, int wh, float *cx, float *cy, float *w, float *th, float *lh) {
  float s = S(ww, wh), gap = 0.02f * s, top = wh * 0.2f, bottom = wh * 0.97f;
  int cols = ww >= wh ? 4 : 2, rows = QS_SLOTS / cols;
  float cw = (ww * 0.95f - gap * (cols - 1)) / cols;
  float label = 0.085f * s;
  float room = (bottom - top - gap * (rows - 1)) / rows;
  if (cw * 0.75f + label > room) cw = (room - label) / 0.75f;
  float total_w = cols * cw + gap * (cols - 1), total_h = rows * (cw * 0.75f + label) + gap * (rows - 1);
  float x0 = (ww - total_w) / 2, y0 = top + (bottom - top - total_h) / 2;
  *w = cw; *th = cw * 0.75f; *lh = label;
  *cx = x0 + (i % cols) * (cw + gap) + cw / 2;
  *cy = y0 + (i / cols) * (cw * 0.75f + label + gap) + cw * 0.75f / 2;
}

/* the controller picture of the keyboard and Cross screens: as wide as fits above the cards */
static void pad_rect(int ww, int wh, float *cx, float *cy, float *w) {
  float s = S(ww, wh), top = 0.05f * s, bottom = wh - 0.21f * s;
  *w = fminf(ww * 0.92f, 1.2f * s);
  if (*w * PAD_RATIO > bottom - top) *w = (bottom - top) / PAD_RATIO;
  *cx = ww / 2.0f; *cy = (top + bottom) / 2;
}

static void back_rect(int ww, int wh, float *cx, float *cy, float *size) {
  float s = S(ww, wh);
  *size = 0.13f * s; *cx = 0.1f * s; *cy = 0.1f * s;
}

static bool has_back(void) { return screen != S_RESULT && screen != S_WAIT && screen != S_RESTORE; }   /* (S_UPDATING: cancel) */

/* which card is at (x, y): its index, -2 for the back arrow, -1 for none */
static int hit(float x, float y, int ww, int wh) {
  float cx, cy, size;
  if (has_back()) {
    back_rect(ww, wh, &cx, &cy, &size);
    if (fabsf(x - cx) < size * 0.7f && fabsf(y - cy) < size * 0.7f) return -2;
  }
  if (screen == S_KEYS || screen == S_PADKEYS) {   /* a button on the controller */
    float pw; pad_rect(ww, wh, &cx, &cy, &pw);
    return overlay_pad_hit(cx, cy, pw, x, y);
  }
  if (screen == S_QS) {
    for (int i = 0; i < QS_SLOTS; i++) {
      float w, th, lh;
      qs_cell(i, ww, wh, &cx, &cy, &w, &th, &lh);
      if (fabsf(x - cx) < w / 2 && y > cy - th / 2 && y < cy + th / 2 + lh) return i;
    }
    return -1;
  }
  int n; cards(&n);
  for (int i = 0; i < n; i++) {
    float w, h;
    card_rect(i, n, ww, wh, &cx, &cy, &w, &h);
    if (fabsf(x - cx) < w / 2 && fabsf(y - cy) < h / 2) return i;
  }
  return -1;
}

void menu_event(const SDL_Event *e, int ww, int wh) {
  float x, y; bool down;
  switch (e->type) {
  case SDL_FINGERDOWN: case SDL_FINGERUP:
    if (SDL_GetTouchDeviceType(e->tfinger.touchId) == SDL_TOUCH_DEVICE_INDIRECT_RELATIVE) return;   /* (a trackpad) */
    x = e->tfinger.x * ww; y = e->tfinger.y * wh; down = e->type == SDL_FINGERDOWN; break;
  case SDL_MOUSEBUTTONDOWN: case SDL_MOUSEBUTTONUP: {
    if (e->button.which == SDL_TOUCH_MOUSEID || e->button.button != SDL_BUTTON_LEFT) return;
    /* the mouse is in window points; the layout is in drawable pixels */
    int pw, ph; SDL_GetWindowSize(SDL_GetWindowFromID(e->button.windowID), &pw, &ph);
    x = e->button.x * (float)ww / (pw ? pw : 1); y = e->button.y * (float)wh / (ph ? ph : 1);
    down = e->type == SDL_MOUSEBUTTONDOWN; break;
  }
  default: return;
  }
  int h = hit(x, y, ww, wh);
  if (down) { touched = h; if (h >= 0) focus = h; return; }
  if (h != touched || h == -1) { touched = -3; return; }
  touched = -3;
  if (h == -2) fire_back = true;
  else { fire = true; fire_card = h; }
}

static int act(int i) {
  int n; const Card *c = cards(&n);
  if (!c || i < 0 || i >= n) return MENU_NONE;
  switch (c[i].action) {
  case A_CONTINUE: close_menu(); return MENU_NONE;
  case A_CONTROLS: go(S_CONTROLS); return MENU_NONE;
  case A_CONTROLLER: go(S_PADCHECK); return MENU_PAD;
  case A_KEYBOARD: go(S_LAYOUT); return MENU_PAD;
  case A_CUSTOM:   /* every button in turn */
    go(S_KEYS); controls_capture_key(0, true); capturing = capture_chain = true; asked = 0; return MENU_NONE;
  case A_CARD: go(S_CARD); return MENU_NONE;
  case A_QS: go(S_QS); return MENU_QS_OPEN;
  case A_QS_LOAD:   /* an older version's slot with a compatible copy asks first */
    if (qs_used(menu_qs_slot) && !qs_view[menu_qs_slot].same && qs_view[menu_qs_slot].blob) { qs_ask = 2; go(S_QSASK); return MENU_NONE; }
    return MENU_QS_LOAD;
  case A_QS_SAVE: qs_ask = 0; go(S_QSASK); return MENU_NONE;
  case A_QS_DELETE: qs_ask = 1; go(S_QSASK); return MENU_NONE;
  case A_NO: go(S_QSACT); return MENU_NONE;
  case A_YES: return qs_ask == 2 ? MENU_QS_LOAD : qs_ask ? MENU_QS_DELETE : MENU_QS_SAVE;
  case A_CHECK: close_menu(); return MENU_NONE;
  case A_NEW: after_restore(); return MENU_NONE;
  case A_SETTINGS: go(S_SETTINGS); return MENU_NONE;
  case A_SEC_DISPLAY: go(S_SEC_DISPLAY); return MENU_NONE;
  case A_SEC_GAME: go(S_SEC_GAME); return MENU_NONE;
  case A_SEC_TOUCH: go(S_SEC_TOUCH); return MENU_NONE;
  case A_SEC_SYSTEM: go(S_SEC_SYSTEM); return MENU_NONE;
  case A_RESOLUTION: go(S_SCALE); return MENU_NONE;
  case A_ASPECT: go(S_WIDE); return MENU_NONE;
  case A_SPEED: go(S_SPEED); return MENU_NONE;
  case A_TSIZE: go(S_TSIZE); return MENU_NONE;
  case A_TALPHA: go(S_TALPHA); return MENU_NONE;
  case A_STICK: go(S_STICK); return MENU_NONE;
  case A_EDIT: close_menu(); return MENU_EDIT;
  case A_AUTOUPD: menu_auto_update = !menu_auto_update; return MENU_AUTOUPDATE;
  case A_VOLUME: go(S_VOLUME); return MENU_NONE;
  case A_FFSOUND: menu_ff_sound = !menu_ff_sound; return MENU_FFSOUND;
  case A_AUTOPAUSE: menu_auto_pause = !menu_auto_pause; return MENU_AUTOPAUSE;   /* a yes/no: it switches where it is */
  case A_AUTORES: menu_auto_res = !menu_auto_res; return MENU_AUTORES;
  case A_PGXP: menu_pgxp = !menu_pgxp; return MENU_GRAPHICS;
  case A_XBR: go(S_XBR); return MENU_NONE;
  case A_LANGUAGE: go(S_LANG); return MENU_NONE;
  case A_SHOT: file_from = A_SHOT; return MENU_SCREENSHOT;
  case A_DIAG: file_from = A_DIAG; return MENU_DIAG;
  case A_AUTO_YES: menu_auto_update = 1; return MENU_AUTOUPDATE;   /* the screen stays, its tick moves */
  case A_AUTO_NO: menu_auto_update = 0; return MENU_AUTOUPDATE;
  case MENU_TOUCH: close_menu(); return MENU_TOUCH;
  case MENU_SETUP: menu_setup_button = -1; close_menu(); return MENU_SETUP;
  case MENU_QUIT: close_menu(); return MENU_QUIT;
  case MENU_WEBSITE: close_menu(); return MENU_WEBSITE;
  case MENU_UPDATE_START:
    update_banner[0] = 0;
#ifndef __ANDROID__
    go(S_UPDATING);   /* (Android: the Java side has its own screen: UpdateActivity) */
#endif
    return MENU_UPDATE_START;
  case MENU_UPDATE_CANCEL: want_cancel = false; return MENU_UPDATE_CANCEL;
  case MENU_EXPORT:
#ifdef __ANDROID__
    go(S_WAIT);
#endif
    return MENU_EXPORT;
  case MENU_IMPORT:
#ifdef __ANDROID__
    go(S_WAIT); return MENU_IMPORT;
#else
    go(S_DROP); return MENU_NONE;
#endif
  }
  if (c[i].action >= A_PRESET && c[i].action < A_PRESET + KEY_PRESETS) {   /* a keyboard layout: in use at once, */
    controls_set_keys(key_presets[c[i].action - A_PRESET]);               /* the screen stays (its tick moves); */
    return MENU_NONE;                                                      /* the back arrow leaves */
  }
  if (c[i].action >= A_STICKX) {   /* the movement control: back to the game, to see it */
    overlay_touch_stick = c[i].action - A_STICKX; touch_shown = true; close_menu(); return MENU_TOUCHPAD;
  }
  if (c[i].action >= A_LANGX) {   /* a language: the screen stays (its tick moves), the choice is kept in settings.txt */
    int v = c[i].action - A_LANGX;
    lang_set_choice(v == 99 ? -1 : v);
    return MENU_LANGUAGE;
  }
  if (c[i].action >= A_FILTERX && c[i].action < A_LANGX) {   /* a texture filter: the screen stays, its tick moves */
    menu_filter = c[i].action - A_FILTERX;
    return MENU_GRAPHICS;
  }
  if (c[i].action >= A_YN) {   /* a yes/no setting: the screen stays, its tick moves */
    int which = (c[i].action - A_YN) / 2, *v = yn_value(which);
    if (v) *v = (c[i].action - A_YN) % 2 == 0;
    return which == YN_PAUSE ? MENU_AUTOPAUSE : which == YN_RES ? MENU_AUTORES : which == YN_PGXP ? MENU_GRAPHICS : MENU_NONE;
  }
  if (c[i].action >= A_VOLX) {   /* a level: back to the game, to hear it */
    menu_volume = c[i].action - A_VOLX; close_menu(); return MENU_VOLUME;
  }
  if (c[i].action >= A_SPEEDX) {   /* a speed: back to the game, to see it */
    menu_speed = c[i].action - A_SPEEDX; close_menu(); return MENU_SPEED;
  }
  if (c[i].action >= A_ALPHA) {   /* the touch pad's look: back to the game, to see it */
    overlay_touch_alpha = c[i].action - A_ALPHA; touch_shown = true; close_menu(); return MENU_TOUCHPAD;
  }
  if (c[i].action >= A_SIZE) {
    overlay_touch_size = c[i].action - A_SIZE; touch_shown = true; close_menu(); return MENU_TOUCHPAD;
  }
  if (c[i].action >= A_WIDE) {   /* a shape: kept for the next start; the screen stays (its tick moves, a line says
                                    * when it is used) and the back arrow leaves */
    menu_wide = c[i].action - A_WIDE; return MENU_WIDE;
  }
  if (c[i].action >= A_SCALE) {   /* a resolution: back to the game, to see it */
    menu_scale = scale_now = c[i].action - A_SCALE; close_menu(); return MENU_SCALE;
  }
  return MENU_NONE;
}

#ifdef HORIZON_UPDATER
/* what went wrong, in the language in use: the exact reason (UK_) or the code's */
static int ue_key(const UpdStatus *st) {
  switch (st->kind) {
  case UK_WORKDIR: return T_UE_WORKDIR;
  case UK_NET_SERVER: return T_UE_NET_SERVER;
  case UK_NOT_START: return T_UE_NOT_START;
  case UK_LATEST: return T_UE_LATEST;
  case UK_NO_SPACE_MB: return T_UE_NO_SPACE_MB;
  case UK_DISCFILE: return T_UE_DISCFILE;
  }
  switch (st->code) {
  case UPD_OK: return T_UE_DONE;
  case UPD_CANCELLED: return T_UE_CANCELLED;
  case UPD_IO: return T_UE_IO;
  case UPD_BAD_HASH: return T_UE_BAD_HASH;
  case UPD_BAD_PATCH: return T_UE_BAD_PATCH;
  case UPD_NO_SPACE: return T_UE_NO_SPACE;
  case UPD_NO_PATH: return T_UE_NO_PATH;
  case UPD_BAD_MANIFEST: return T_UE_BAD_LIST;
  case UPD_NET: return T_UE_NET;
  case UPD_UNSUPPORTED: return T_UE_UNSUPPORTED;
  case UPD_TOO_BIG: return T_UE_TOO_BIG;
  }
  return T_UE_OTHER;
}
static void update_message(const UpdStatus *st, char *out, size_t n) {
  char base[160];
  int key = ue_key(st);
  if (key == T_UE_NO_SPACE_MB) snprintf(base, sizeof base, tr(key), st->n1, st->n2);
  else snprintf(base, sizeof base, "%s", tr(key));
  if (st->prefix == UP_STOPPED) snprintf(out, n, tr(T_UE_STOPPED), st->reached, base);
  else if (st->prefix == UP_DISC_AT) snprintf(out, n, tr(T_UE_DISC_AT), st->reached, base);
  else snprintf(out, n, "%s", base);
}
#endif

/* the CUSTOM keys screen: while a key is asked for the keyboard is not the menu's; otherwise the arrows pick a button
 * and confirm asks for its key */
static int keys_frame(uint16_t edge) {
  if (fire) {   /* a button tapped or clicked: that one alone */
    fire = false; focus = fire_card;
    controls_capture_key(fire_card, false); capturing = true; capture_chain = false; asked = fire_card;
    return MENU_NONE;
  }
  if (capturing) {
    int before = key_capture;
    controls_capture_left();   /* (ten seconds end it) */
    if (key_capture >= 0) { focus = asked = key_capture; prev = 0xFFFF; return MENU_NONE; }
    capturing = false; prev = 0xFFFF;   /* the key just pressed is not a menu press */
    focus = -1;   /* done (or ten seconds without a key): no button stays lit; an arrow lights one again */
    bool timed_out = before >= 0;
    if (!timed_out && capture_chain && asked == CONTROL_COUNT - 1 && first) close_menu();   /* all set: the game */
    return MENU_NONE;
  }
#define E(b) (edge & (1u << RETRO_DEVICE_ID_JOYPAD_##b))
  if (focus < 0) {   /* nothing lit: the first arrow lights the first button, confirm waits for it */
    if (E(LEFT) || E(UP) || E(RIGHT) || E(DOWN)) focus = 0;
    else if (E(X)) menu_back();
    return MENU_NONE;
  }
  if ((E(LEFT) || E(UP)) && focus > 0) focus--;
  if ((E(RIGHT) || E(DOWN)) && focus < CONTROL_COUNT - 1) focus++;
  if (E(B) || E(A) || E(START)) { controls_capture_key(focus, false); capturing = true; capture_chain = false; asked = focus; }
  else if (E(X)) menu_back();
#undef E
  return MENU_NONE;
}

/* the controller screen (after SET BUTTONS): nothing lit until an arrow; confirm, a click or a tap sets that button
 * alone (the setup, out of the menu, which comes back here) */
static int set_one(int b) { menu_setup_button = b; close_menu(); return MENU_SETUP; }
static int padkeys_frame(uint16_t edge) {
  if (fire) { fire = false; return set_one(fire_card); }
#define E(b) (edge & (1u << RETRO_DEVICE_ID_JOYPAD_##b))
  if (focus < 0) {
    if (E(LEFT) || E(UP) || E(RIGHT) || E(DOWN)) focus = 0;
    else if (E(X)) menu_back();
    return MENU_NONE;
  }
  if ((E(LEFT) || E(UP)) && focus > 0) focus--;
  if ((E(RIGHT) || E(DOWN)) && focus < CONTROL_COUNT - 1) focus++;
  if (E(B) || E(A) || E(START)) return set_one(focus);
  if (E(X)) menu_back();
#undef E
  return MENU_NONE;
}

int menu_frame(uint16_t bits) {
  uint16_t edge = bits & ~prev;
  prev = bits;
  if (screen == S_RESULT) {
    if (SDL_GetTicks() - result_at > 1300) {
      if (!result_ok) go(card_screen);
      else if (card_screen == S_RESTORE) after_restore();
      else close_menu();
    }
    return MENU_NONE;
  }
  if (screen == S_WAIT) return MENU_NONE;
  if (screen == S_FILEMSG) {   /* waits for a press or a tap (the player reads where the file is) */
    Uint32 t = SDL_GetTicks() - file_at;
    if (fire_back) { fire_back = false; if (t > 300) file_done(); }
    if (fire) { fire = false; if (t > 300) file_done(); }
    if (edge && t > 300) file_done();
    return MENU_NONE;
  }
  if (screen == S_QSMSG) {   /* a good outcome shows a moment; a bad one waits for a press or a tap */
    bool bad = qs_msg == QR_NOT_NOW || qs_msg == QR_SAVE_FAILED || qs_msg == QR_LOAD_FAILED || qs_msg == QR_OLD || qs_msg == QR_BUSY;
    Uint32 t = SDL_GetTicks() - qs_msg_at;
    if (fire_back) { fire_back = false; qs_msg_at = 0; }
    if (fire) { fire = false; if (bad && t > 300) qs_msg_at = 0; }
    if (edge && bad && t > 300) qs_msg_at = 0;
    if (qs_msg_at == 0 || (!bad && t > 1000)) { qs_msg_at = 1; go(S_QS); }
    return MENU_NONE;
  }
#ifdef HORIZON_UPDATER
  if (screen == S_UPDATING) {   /* the job runs in its own thread: this follows it */
    UpdStatus st; upd_job_status(&st);
    if (st.state == UJ_READY && !install_sent) {
      if (st.stage_only) { update_failed(tr(T_U_TEST_NOTE), false, true); return MENU_NONE; }
      install_sent = true; return MENU_UPDATE_INSTALL;
    }
    if (st.state == UJ_FAILED) { char msg[200]; update_message(&st, msg, sizeof msg); update_failed(msg, st.code != UPD_NO_PATH, false); return MENU_NONE; }
    if (st.state == UJ_CANCELLED) { menu_update_failed("", true); return MENU_NONE; }
    if (st.state == UJ_READY) return MENU_NONE;   /* installing */
  }
#endif
  if (fire_back) { fire_back = false; menu_back(); if (want_cancel) { want_cancel = false; return MENU_UPDATE_CANCEL; } return MENU_NONE; }
  if (screen == S_KEYS) return keys_frame(edge);
  if (screen == S_PADKEYS) return padkeys_frame(edge);
  if (screen == S_QS) {
#define E(b) (edge & (1u << RETRO_DEVICE_ID_JOYPAD_##b))
    int cols = 4;   /* (the grid's width is the window's: see qs_cell; the arrows follow the wide layout) */
    if (menu_qs_cols) cols = menu_qs_cols;
    int pick = -1;
    if (fire) { fire = false; pick = fire_card; focus = pick; }
    if (E(LEFT) && focus > 0) focus--;
    if (E(RIGHT) && focus < QS_SLOTS - 1) focus++;
    if (E(UP) && focus >= cols) focus -= cols;
    if (E(DOWN) && focus + cols < QS_SLOTS) focus += cols;
    if (E(B) || E(A) || E(START)) pick = focus;
    if (E(X)) menu_back();
    if (pick >= 0) {
      menu_qs_slot = pick;
      if (qs_used(pick)) go(S_QSACT);
      else return MENU_QS_SAVE;
    }
#undef E
    return MENU_NONE;
  }
  if (fire) { fire = false; return act(fire_card); }
  int n; cards(&n);
#define E(b) (edge & (1u << RETRO_DEVICE_ID_JOYPAD_##b))
  if (n) {
    if (grid_cols > 1 && n > grid_cols) {   /* a grid: up and down go by rows */
      if (E(LEFT) && focus > 0) focus--;
      if (E(RIGHT) && focus < n - 1) focus++;
      if (E(UP) && focus >= grid_cols) focus -= grid_cols;
      if (E(DOWN) && focus + grid_cols < n) focus += grid_cols;
    } else {
      if ((E(LEFT) || E(UP)) && focus > 0) focus--;
      if ((E(RIGHT) || E(DOWN)) && focus < n - 1) focus++;
    }
    if (E(B) || E(A) || E(START)) return act(focus);
  }
  if (E(X)) { menu_back(); if (want_cancel) { want_cancel = false; return MENU_UPDATE_CANCEL; } }
#undef E
  return MENU_NONE;
}

/* ---- drawing ---- */
static const char *button_name(int i) {   /* the pad's directions and face buttons in words, the rest as printed on it */
  static const int word[8] = {T_BTN_UP, T_BTN_DOWN, T_BTN_LEFT, T_BTN_RIGHT, T_BTN_CROSS, T_BTN_CIRCLE, T_BTN_SQUARE, T_BTN_TRIANGLE};
  static const char *const printed[CONTROL_COUNT - 8] = {"L1", "R1", "L2", "R2", "SELECT", "START"};
  return i < 8 ? tr(word[i]) : printed[i - 8];
}

static void time_bar(float cx, float y, float w, float left, float s) {
  overlay_quad(I_WHITE, cx, y, w, 0.008f * s, 1, 0.15f);
  overlay_quad(I_WHITE, cx - w / 2 + w * left / 2, y, w * left, 0.008f * s, 1, 0.7f);
}

/* the screens with the PlayStation controller: the keyboard's layouts and its own keys */
static void draw_pad_screen(int ww, int wh) {
  float s = S(ww, wh), cx, cy, pw;
  pad_rect(ww, wh, &cx, &cy, &pw);
  float hy = wh - 0.13f * s, gh = 0.036f * s;   /* the line under it */
  /* the keys: a layout's (the focused card's) or the ones in use */
  SDL_Scancode keys[CONTROL_COUNT][2];
  if (screen == S_LAYOUT && focus < KEY_PRESETS) memcpy(keys, key_presets[focus], sizeof keys);
  else controls_keys(keys);
  static char text[CONTROL_COUNT][2][24];
  const char *labels[CONTROL_COUNT][2];
  for (int i = 0; i < CONTROL_COUNT; i++)
    for (int k = 0; k < 2; k++) { controls_key_label(keys[i][k], text[i][k], sizeof text[i][k]); labels[i][k] = text[i][k]; }
  int lit = screen == S_KEYS ? (capturing && key_capture >= 0 ? key_capture : focus) : screen == S_PADKEYS ? focus : -1;
  overlay_pad(cx, cy, pw, lit, screen == S_PADKEYS ? NULL : labels, 1);   /* (the controller: no keys beside it) */
  if (screen == S_PADKEYS) {
    overlay_text(T_CHOOSE_BUTTON, ww / 2.0f, hy, gh, ww * 0.9f, 1.1f, 1);
    return;
  }
  if (screen != S_KEYS) return;
  char line[160];
  if (capturing && key_capture >= 0) snprintf(line, sizeof line, tr(T_PRESS_KEY_FOR), button_name(key_capture));
  else snprintf(line, sizeof line, "%s", tr(T_CHOOSE_BUTTON_KEY));
  overlay_string(line, ww / 2.0f, hy, gh, ww * 0.9f, 1.1f, 1);
  if (capturing && key_capture >= 0) time_bar(ww / 2.0f, hy + 0.07f * s, 0.6f * s, controls_capture_left(), s);
}

#ifdef HORIZON_UPDATER
/* the progress screen: the step, the bar and the megabytes */
static void draw_updating(int ww, int wh) {
  float s = S(ww, wh);
  UpdStatus st; upd_job_status(&st);
  char line[120];
  snprintf(line, sizeof line, tr(T_STEP_OF), st.step + 1, US_COUNT);
  overlay_string(line, ww / 2.0f, wh * 0.41f, 0.03f * s, ww * 0.9f, 0.8f, 1);
  static const int label[US_COUNT] = {T_U_LOOKING, T_U_CHECKING, T_U_DOWNLOADING, T_U_BUILDING, T_U_PROGRAM};
  if (st.state == UJ_READY) snprintf(line, sizeof line, "%s", tr(T_U_INSTALLING));
  else snprintf(line, sizeof line, tr(label[st.step]), st.edge + 1, st.edges);
  overlay_string(line, ww / 2.0f, wh * 0.48f, 0.04f * s, ww * 0.9f, 1.1f, 1);
  float bw = 0.7f * s, by = wh * 0.57f, bh = 0.02f * s;
  overlay_quad(I_WHITE, ww / 2.0f, by, bw, bh, 1, 0.15f);
  if (st.total > 0) {
    float k = st.done >= st.total ? 1.0f : (float)st.done / (float)st.total;
    overlay_quad(I_WHITE, ww / 2.0f - bw / 2 + bw * k / 2, by, bw * k, bh, 1, 0.8f);
    if (st.total > (1 << 20)) {
      snprintf(line, sizeof line, tr(T_U_MB), st.done >> 20, st.total >> 20);
      overlay_string(line, ww / 2.0f, by + 0.05f * s, 0.028f * s, ww * 0.9f, 0.8f, 1);
    }
  } else {   /* the length is not known: a block goes to and fro */
    float t = (float)(SDL_GetTicks() % 1600) / 800.0f; if (t > 1) t = 2 - t;
    overlay_quad(I_WHITE, ww / 2.0f - bw / 2 + bw * 0.15f + bw * 0.7f * t, by, bw * 0.3f, bh, 1, 0.8f);
  }
}
#endif

static void frame_box(float cx, float cy, float w, float h, float t, float alpha) {
  overlay_quad(I_WHITE, cx, cy - h / 2, w, t, 1, alpha);
  overlay_quad(I_WHITE, cx, cy + h / 2, w, t, 1, alpha);
  overlay_quad(I_WHITE, cx - w / 2, cy, t, h + t, 1, alpha);
  overlay_quad(I_WHITE, cx + w / 2, cy, t, h + t, 1, alpha);
}

/* ---- quick saves ---- */
static void qs_when(long long t, char *out, size_t n) {
  time_t tt = (time_t)t; struct tm *lt = localtime(&tt);
  if (!lt) { snprintf(out, n, "-"); return; }
  snprintf(out, n, "%04d-%02d-%02d %02d:%02d", lt->tm_year + 1900, lt->tm_mon + 1, lt->tm_mday, lt->tm_hour, lt->tm_min);
}

/* the two lines for a slot: when it was made, and the version (OLD when this program cannot load it as it is) */
static void qs_lines(int i, char *l1, size_t n, char *l2, size_t n2) {
  l1[0] = l2[0] = 0;
  if (qs_view[i].status == QS_BAD) { snprintf(l1, n, "%s", tr(T_QS_DAMAGED)); return; }
  if (qs_view[i].status != QS_OK) { snprintf(l1, n, "%s", tr(T_QS_EMPTY)); return; }
  qs_when(qs_view[i].time, l1, n);
  const char *v = qs_view[i].version;
  snprintf(l2, n2, "%s%s%s%s", v[0] >= '0' && v[0] <= '9' ? "V" : "", v, qs_view[i].same ? "" : " - ", qs_view[i].same ? "" : tr(T_QS_OLDER));
}

static void draw_qs(int ww, int wh) {
  float s = S(ww, wh);
  overlay_text(T_QUICK_SAVES, ww / 2.0f, wh * 0.09f, 0.05f * s, ww * 0.5f, 1.1f, 1);
  menu_qs_cols = ww >= wh ? 4 : 2;
  for (int i = 0; i < QS_SLOTS; i++) {
    float cx, cy, w, th, lh;
    qs_cell(i, ww, wh, &cx, &cy, &w, &th, &lh);
    bool on = i == focus;
    float k = on ? 1.04f : 1;
    overlay_quad(I_PANEL, cx, cy + lh / 2, w * k, (th + lh) * k, 1, on ? 0.8f : 0.5f);
    frame_box(cx, cy + lh / 2, w * k, (th + lh) * k, (on ? 0.008f : 0.004f) * s, on ? 0.95f : 0.35f);
    if (overlay_has_thumb(i)) overlay_thumb(i, cx, cy, w * 0.96f, th * 0.96f, 1, qs_view[i].same ? 1 : 0.55f);
    char l1[64], l2[96];
    qs_lines(i, l1, sizeof l1, l2, sizeof l2);
    if (!qs_used(i)) overlay_string(l1, cx, cy, 0.04f * s, w * 0.8f, on ? 1.1f : 0.7f, 1);
    float gh = fminf(0.028f * s, w * 0.9f / 17 * 7 / 6);
    char tag[4]; snprintf(tag, sizeof tag, "%d", i + 1);
    overlay_quad(I_WHITE, cx - w / 2 + 0.03f * s, cy - th / 2 + 0.03f * s, 0.045f * s, 0.045f * s, 0, 0.6f);
    overlay_string(tag, cx - w / 2 + 0.03f * s, cy - th / 2 + 0.03f * s, 0.03f * s, 0.04f * s, 1.1f, 1);
    if (qs_used(i)) {
      overlay_string(l1, cx, cy + th / 2 + lh * 0.32f, gh, w * 0.94f, on ? 1.1f : 0.85f, 1);
      overlay_string(l2, cx, cy + th / 2 + lh * 0.72f, gh * 0.9f, w * 0.94f, qs_view[i].same ? (on ? 1.0f : 0.7f) : 1.2f, 1);
    }
  }
  float bx, by, bs;
  back_rect(ww, wh, &bx, &by, &bs);
  overlay_quad(I_BACK, bx, by, bs, bs, 1, 0.8f);
}

/* a slot's picture and lines, above the cards of the slot's screens */
static void draw_qs_slot(int ww, int wh) {
  float s = S(ww, wh);
  int i = menu_qs_slot;
  char l1[64], l2[96], title[96];
  snprintf(title, sizeof title, tr(screen == S_QSASK ? (qs_ask == 2 ? T_QS_LOAD_ANYWAY : qs_ask ? T_QS_DELETE_Q : T_QS_OVERWRITE_Q) : T_QS_SLOT), i + 1);
  overlay_string(title, ww / 2.0f, wh * 0.1f, 0.05f * s, ww * 0.9f, 1.1f, 1);
  overlay_thumb(i, ww / 2.0f, wh * 0.31f, 0.4f * s, 0.3f * s, 1, qs_view[i].same ? 1 : 0.55f);
  qs_lines(i, l1, sizeof l1, l2, sizeof l2);
  overlay_string(l1, ww / 2.0f, wh * 0.5f, 0.032f * s, ww * 0.9f, 1, 1);
  overlay_string(l2, ww / 2.0f, wh * 0.5f + 0.045f * s, 0.028f * s, ww * 0.9f, qs_view[i].same ? 0.8f : 1.2f, 1);
}

static void draw_qs_msg(int ww, int wh) {
  float s = S(ww, wh);
  static const struct { int a, b; } key[] = {
    {T_QR_SAVED, 0}, {0, 0}, {T_QR_DELETED, 0}, {T_QR_SAVE_FAILED, T_QR_SAVE_FAILED2},
    {T_QR_LOAD_FAILED, 0}, {T_QR_OLD, T_QR_OLD2}, {T_QR_BUSY, T_QR_BUSY2}, {T_QR_NOT_NOW, T_QR_NOT_NOW2}};
  bool ok = qs_msg == QR_SAVED || qs_msg == QR_DELETED;
  overlay_quad(ok ? I_CHECK : I_FAIL, ww / 2.0f, wh * 0.38f, 0.3f * s, 0.3f * s, 1, 1);
  overlay_string(key[qs_msg].a ? tr(key[qs_msg].a) : "", ww / 2.0f, wh * 0.38f + 0.24f * s, 0.045f * s, ww * 0.94f, 1.1f, 1);
  overlay_string(key[qs_msg].b ? tr(key[qs_msg].b) : "", ww / 2.0f, wh * 0.38f + 0.33f * s, 0.032f * s, ww * 0.94f, 0.9f, 1);
}

void menu_draw(int ww, int wh) {
  float s = S(ww, wh);
  bool solid = screen == S_LAYOUT || screen == S_KEYS || screen == S_PADKEYS;
  overlay_quad(I_PANEL, ww / 2.0f, wh / 2.0f, (float)ww, (float)wh, 1, solid ? 0.92f : 0.75f);
  if (screen == S_RESULT) {
    overlay_quad(result_ok ? I_CHECK : I_FAIL, ww / 2.0f, wh * 0.45f, 0.4f * s, 0.4f * s, 1, 1);
    overlay_text(result_ok ? T_DONE : T_FAILED, ww / 2.0f, wh * 0.45f + 0.27f * s, 0.05f * s, ww * 0.9f, 1, 1);
    return;
  }
  if (screen == S_WAIT) return;
  if (screen == S_QS) { draw_qs(ww, wh); return; }
  if (screen == S_QSMSG) { draw_qs_msg(ww, wh); return; }
  if (screen == S_FILEMSG) {
    overlay_quad(file_ok ? I_CHECK : I_FAIL, ww / 2.0f, wh * 0.3f, 0.28f * s, 0.28f * s, 1, 1);
    overlay_string(file_title, ww / 2.0f, wh * 0.3f + 0.22f * s, 0.045f * s, ww * 0.94f, 1.1f, 1);
    for (int i = 0; i < 3; i++)
      overlay_string(file_line[i], ww / 2.0f, wh * 0.3f + (0.31f + 0.06f * i) * s, 0.03f * s, ww * 0.94f, 0.9f, 1);
    return;
  }
  if (screen == S_QSACT || screen == S_QSASK) draw_qs_slot(ww, wh);
  if (screen == S_DROP) {   /* drop the memory card file on the window */
    overlay_quad(I_CARD, ww / 2.0f - 0.16f * s, wh * 0.5f, 0.3f * s, 0.3f * s, 1, 0.9f);
    overlay_quad(I_DROP, ww / 2.0f + 0.16f * s, wh * 0.5f, 0.36f * s, 0.36f * s, 1, 1);
    overlay_text(T_DROP, ww / 2.0f, wh * 0.5f + 0.27f * s, 0.04f * s, ww * 0.9f, 1, 0.95f);
  }
  if (screen == S_LAYOUT || screen == S_KEYS || screen == S_PADKEYS) draw_pad_screen(ww, wh);
#ifdef HORIZON_UPDATER
  if (screen == S_UPDATING) draw_updating(ww, wh);
  if (screen == S_UPDATE && update_banner[0]) {   /* what went wrong, in place of the new version's line */
    overlay_text(update_banner_test ? T_U_TEST_DONE : T_U_NOT_DONE, ww / 2.0f, wh * 0.2f, 0.045f * s, ww * 0.9f, 1.2f, 1);
    overlay_string(update_banner, ww / 2.0f, wh * 0.29f, 0.03f * s, ww * 0.94f, 1, 1);
  } else
#endif
  if (has_banner()) overlay_draw_new_version(ww / 2.0f, wh * 0.24f, fminf(0.04f * s, ww * 0.9f / 33), 1);
  if (screen == S_SPEED) overlay_text(T_GAME_SPEED, ww / 2.0f, wh * 0.09f, 0.05f * s, ww * 0.6f, 1.1f, 1);
  if (screen == S_VOLUME) overlay_text(T_VOLUME, ww / 2.0f, wh * 0.09f, 0.05f * s, ww * 0.6f, 1.1f, 1);
  if (screen == S_AUTOPAUSE) {
    overlay_text(T_AUTO_PAUSE, ww / 2.0f, wh * 0.09f, 0.05f * s, ww * 0.6f, 1.1f, 1);
    overlay_text(T_PAUSES_FOCUS, ww / 2.0f, wh - 0.1f * s, 0.03f * s, ww * 0.94f, 0.9f, 1);
  }
  if (screen == S_PGXP) overlay_text(T_PGXP, ww / 2.0f, wh * 0.09f, 0.05f * s, ww * 0.6f, 1.1f, 1);
  if (screen == S_XBR) overlay_text(T_TEXTURE_FILTER, ww / 2.0f, wh * 0.09f, 0.05f * s, ww * 0.6f, 1.1f, 1);
  if (screen == S_AUTORES) {
    overlay_text(T_AUTO_RESOLUTION, ww / 2.0f, wh * 0.09f, 0.05f * s, ww * 0.6f, 1.1f, 1);
    overlay_text(T_LOWERS_SIZE, ww / 2.0f, wh - 0.1f * s, 0.03f * s, ww * 0.94f, 0.9f, 1);
  }
  int n; const Card *c = cards(&n);
  if (is_list(ww, wh)) {
    if (header() >= 0) overlay_quad(header(), ww / 2.0f, 0.11f * s, 0.13f * s, 0.13f * s, 1, 0.85f);
    if (list_title() >= 0) overlay_text(list_title(), ww / 2.0f, 0.215f * s, 0.045f * s, ww * 0.8f, 1.1f, 1);
    float gh = 0.036f * s;
    for (int i = 0; i < n; i++) {
      float cx, cy, w, h;
      card_rect(i, n, ww, wh, &cx, &cy, &w, &h);
      bool on = i == focus;
      overlay_quad(I_PANEL, cx, cy, w, h, 1, on ? 0.8f : 0.5f);
      frame_box(cx, cy, w, h, (on ? 0.012f : 0.006f) * s, on ? 0.95f : 0.35f);
      float bright = on ? 1.1f : 0.8f, left = cx - w / 2 + h * 0.2f, right = cx + w / 2 - h * 0.3f;
      float isz = h * 0.7f, ix = left + isz / 2;
      bool has_icon = c[i].action != A_LANGUAGE;   /* (the language's card is its own name: the value says it) */
      if (!has_icon) {}
      else if (c[i].icon > T__FIRST) overlay_word(c[i].icon, ix, cy, isz * 0.34f, isz, bright, 1);
      else if (c[i].icon >= 0) overlay_quad(c[i].icon, ix, cy, isz, isz, bright, 1);
      float lx = left + (has_icon ? isz + h * 0.25f : 0), vw = 0;
      int v = row_value(c[i].action);
      float vgh = gh * 0.95f;
      if (v >= 0) {
        vw = overlay_text_width(v, vgh);
        if (vw > w * 0.4f) vw = w * 0.4f;
        float vb = is_toggle(c[i].action) && !toggle_value(c[i].action) ? 0.7f : bright;
        overlay_text(v, right - vw / 2, cy, vgh, w * 0.4f, vb, 1);
      } else if (c[i].action >= A_SEC_DISPLAY && c[i].action <= A_SEC_SYSTEM)
        overlay_quad(I_RIGHT, right - h * 0.15f, cy, h * 0.4f, h * 0.4f, bright, 0.8f);   /* opens a screen */
      float room_w = right - vw - h * 0.3f - lx;
      float lw = fminf(overlay_text_width(c[i].word, gh), room_w);
      overlay_text(c[i].word, lx + lw / 2, cy, gh, room_w, bright, 1);
    }
    int hint = n && focus >= 0 && focus < n ? row_hint(c[focus].action) : -1;
    if (hint >= 0) overlay_text(hint, ww / 2.0f, wh - 0.07f * s, 0.028f * s, ww * 0.94f, 0.9f, 1);
  }
  int nd = is_list(ww, wh) ? 0 : n;   /* (the cards below are not drawn on a list screen) */
  if (!is_list(ww, wh) && header() >= 0 && !use_grid(n, ww, wh)) overlay_quad(header(), ww / 2.0f, wh * 0.24f, 0.22f * s, 0.22f * s, 1, 0.85f);
  /* the words under the cards: one size for all, the largest that keeps each within its card's width */
  float gh = 0.036f * s, label_w = use_grid(n, ww, wh) ? 1.08f : 0.95f, shrink = 1;   /* (a longer word narrows to 0.75, then wraps) */
  for (int i = 0; i < nd; i++) {
    float cx, cy, size, h, w;
    card_rect(i, n, ww, wh, &cx, &cy, &size, &h);
    w = overlay_text_width(c[i].word, gh);
    float ratio = size * label_w / w;   /* words that can wrap do it under 0.75 without shrinking the others; a single long word narrows them all, to 0.62 at most (it narrows more by itself) */
    if (w <= size * label_w || (ratio < 0.75f && overlay_can_wrap(c[i].word))) continue;
    if (ratio < 0.62f) ratio = 0.62f;
    if (ratio < shrink) shrink = ratio;
  }
  gh *= shrink;
  for (int i = 0; i < nd; i++) {
    float cx, cy, size, h;
    card_rect(i, n, ww, wh, &cx, &cy, &size, &h);
    bool on = i == focus;
    float k = on ? 1.06f : 1, z = size * k, zh = h * k;
    overlay_quad(I_PANEL, cx, cy, z, zh, 1, on ? 0.8f : 0.5f);
    frame_box(cx, cy, z, zh, (on ? 0.012f : 0.006f) * s, on ? 0.95f : 0.35f);
    float bright = on ? 1.1f : 0.8f;
    if (screen == S_LAYOUT) {   /* a layout's name as the card (one size for all), a tick on the one in use */
      float lh = h * 0.3f;
      for (int j = 0; j < n; j++) lh = fminf(lh, size * 0.84f * lh / fmaxf(overlay_text_width(c[j].icon, lh), 1));
      overlay_text(c[i].icon, cx, cy, lh * k, z * 0.9f, bright, 1);
      if (c[i].action == A_PRESET + controls_key_preset())
        overlay_quad(I_CHECK, cx + z * 0.5f - zh * 0.05f, cy - zh * 0.5f + zh * 0.05f, zh * 0.9f, zh * 0.9f, 1, 1);   /* big, on the corner */
      continue;
    }
    if (c[i].icon > T__FIRST) overlay_word(c[i].icon, cx, cy, z * 0.3f, z * 0.8f, bright, 1);   /* a word as the picture */
    else if (c[i].action >= A_ALPHA && c[i].action < A_SPEEDX) overlay_quad(c[i].icon, cx, cy, z * 0.5f, z * 0.5f, 1, (c[i].action - A_ALPHA) / 100.0f);
    else if (c[i].action >= A_SIZE && c[i].action < A_ALPHA) {
      float k = z * 0.5f * (c[i].action - A_SIZE) / 100.0f;
      overlay_quad(c[i].icon, cx, cy, k, k, bright, overlay_touch_alpha / 100.0f);
    }
    else if (c[i].action == A_TALPHA) overlay_quad(c[i].icon, cx, cy, z * 0.6f, z * 0.6f, 1, 0.35f);
    else if (c[i].icon2 < 0) overlay_quad(c[i].icon, cx, cy, z * 0.7f, z * 0.7f, bright, 1);
    else {
      overlay_quad(c[i].icon, cx, cy - z * 0.17f, z * 0.58f, z * 0.58f, bright, 1);
      overlay_quad(c[i].icon2, cx, cy + z * 0.24f, z * 0.46f, z * 0.46f, bright, 1);
    }
    if (c[i].action == A_SCALE + scale_now || c[i].action == A_WIDE + menu_wide || c[i].action == A_SIZE + overlay_touch_size
        || c[i].action == A_ALPHA + overlay_touch_alpha || c[i].action == A_SPEEDX + menu_speed || c[i].action == A_VOLX + menu_volume
        || (c[i].action >= A_YN && yn_value((c[i].action - A_YN) / 2) && *yn_value((c[i].action - A_YN) / 2) == ((c[i].action - A_YN) % 2 == 0))
        || (c[i].action == A_AUTO_YES && menu_auto_update) || (c[i].action == A_AUTO_NO && !menu_auto_update)
        || (c[i].action >= A_STICKX && c[i].action - A_STICKX == overlay_touch_stick)
        || (c[i].action >= A_LANGX && c[i].action < A_STICKX && c[i].action - A_LANGX == (lang_choice() < 0 ? 99 : lang_choice())))   /* the choice in use */
      overlay_quad(I_CHECK, cx + z * 0.36f, cy - z * 0.36f, z * 0.3f, z * 0.3f, 1, 1);
    /* the word under the card */
    overlay_text(c[i].word, cx, cy + size * 0.53f + 0.03f * s + gh / 2, gh, size * label_w, on ? 1.1f : 0.8f, 1);
  }
  if (screen == S_WIDE && menu_wide != wide_running)   /* the game reads its width at its start */
    overlay_text(
#ifdef __ANDROID__
      T_NEXT_START
#else
      T_RESTARTING
#endif
      , ww / 2.0f, wh - 0.08f * s, 0.04f * s, ww * 0.9f, 1.1f, 1);
  if (screen == S_MAIN) {   /* the version, small, at the bottom, and a newer release above it */
    overlay_text(T_VERSION, ww / 2.0f, wh - 0.04f * s, 0.022f * s, ww * 0.9f, 0.7f, 0.8f);
    overlay_draw_new_version(ww / 2.0f, wh - 0.1f * s, 0.026f * s, 1);
  }
  if ((screen == S_UPDATE || screen == S_MAIN) && !bg_ready && bg_percent >= 0) {   /* a small line, nothing intrusive */
    char line[96]; snprintf(line, sizeof line, tr(T_DL_PERCENT), bg_percent);
    overlay_string(line, ww / 2.0f, screen == S_MAIN ? wh - 0.15f * s : wh - 0.08f * s, 0.026f * s, ww * 0.9f, 0.8f, 0.9f);
  }
  if (has_back()) {
    float cx, cy, size;
    back_rect(ww, wh, &cx, &cy, &size);
    overlay_quad(I_BACK, cx, cy, size, size, 1, 0.8f);
  }
}
