/* Horizon Play: a small libretro host that runs the patched disc in the SwanStation core with fixed settings
 * (8 MB RAM, CPU at 250 %, GPU upscaling, the free OpenBIOS), in a window or full screen, pad, keyboard or touch, no emulator menus.
 * docs/player.md describes the bundle and the controls.
 *
 *   horizon-play [--fullscreen] [--scale N] [--core PATH] [--system DIR] [--saves DIR]
 *                [--online URL [--online-room new|CODE] [--online-arena NAME] [--online-ca FILE] [--online-previews DIR]] DISC.cue
 *
 * SDL2 and OpenGL (desktop 3.3 core, or OpenGL ES 3 on Android). MIT, like the rest of Horizon's code; the core it
 * loads is GPL-3 and ships as its own library next to this program.
 */
#include <SDL.h>
#ifdef __APPLE__
#include <TargetConditionals.h>
#if TARGET_OS_IPHONE
#define HORIZON_IOS 1   /* iPhone and iPad (docs/player.md, "iPhone and iPad") */
#endif
#endif
#if defined(__ANDROID__) || defined(HORIZON_IOS)
#define HORIZON_PHONE 1   /* a touch screen, full screen and landscape, a phone's GPU */
#endif
#ifdef HORIZON_IOS
#include <SDL_syswm.h>
#include <objc/message.h>
#include <objc/runtime.h>
#endif
#ifdef HORIZON_GLES
#include <SDL_opengles2.h>
#ifndef GL_READ_FRAMEBUFFER
#define GL_READ_FRAMEBUFFER 0x8CA8
#define GL_DRAW_FRAMEBUFFER 0x8CA9
#endif
#ifndef GL_DEPTH24_STENCIL8
#define GL_DEPTH24_STENCIL8 0x88F0
#endif
#ifndef GL_RGBA8
#define GL_RGBA8 0x8058
#endif
#else
#include <SDL_opengl.h>
#endif
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "libretro.h"
#include "overlay.h"
#include "controls.h"
#include "menu.h"
#include "quicksave.h"
#include "zipw.h"
#include "diag.h"
#include "update.h"   /* the quick saves use its file helpers on every platform */
#include "online_net.h"
#include "stream_host.h"
#include "online_ws.h"
#include "online_arenas.h"
#include "card_import.h"
#include <time.h>
#ifdef __ANDROID__
#include <jni.h>
#endif
#ifdef _WIN32
#include <windows.h>
#else
#include <sys/statvfs.h>
#include <sys/utsname.h>
#include <unistd.h>
#endif

/* fopen with a UTF-8 path (Windows too) */
static FILE *open_utf8(const char *path, const char *mode) {
#ifdef _WIN32
  wchar_t wp[1300], wm[8];
  if (!MultiByteToWideChar(CP_UTF8, 0, path, -1, wp, 1300) || !MultiByteToWideChar(CP_UTF8, 0, mode, -1, wm, 8)) return NULL;
  return _wfopen(wp, wm);
#else
  return fopen(path, mode);
#endif
}

/* rename over an existing file (UTF-8 paths on Windows too) */
static bool replace_file(const char *from, const char *to) {
#ifdef _WIN32
  wchar_t wf[1300], wt[1300];
  if (!MultiByteToWideChar(CP_UTF8, 0, from, -1, wf, 1300) || !MultiByteToWideChar(CP_UTF8, 0, to, -1, wt, 1300)) return false;
  return MoveFileExW(wf, wt, MOVEFILE_REPLACE_EXISTING) != 0;
#else
  return rename(from, to) == 0;
#endif
}

#ifndef APIENTRY
#define APIENTRY
#endif

/* ---- the GL calls the host itself makes (the core loads its own through get_proc_address) ---- */
typedef void(APIENTRY *p_GenFramebuffers)(GLsizei, GLuint *);
typedef void(APIENTRY *p_DeleteFramebuffers)(GLsizei, const GLuint *);
typedef void(APIENTRY *p_BindFramebuffer)(GLenum, GLuint);
typedef void(APIENTRY *p_FramebufferTexture2D)(GLenum, GLenum, GLenum, GLuint, GLint);
typedef void(APIENTRY *p_GenRenderbuffers)(GLsizei, GLuint *);
typedef void(APIENTRY *p_DeleteRenderbuffers)(GLsizei, const GLuint *);
typedef void(APIENTRY *p_BindRenderbuffer)(GLenum, GLuint);
typedef void(APIENTRY *p_RenderbufferStorage)(GLenum, GLenum, GLsizei, GLsizei);
typedef void(APIENTRY *p_FramebufferRenderbuffer)(GLenum, GLenum, GLenum, GLuint);
typedef void(APIENTRY *p_BlitFramebuffer)(GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLbitfield, GLenum);
typedef void(APIENTRY *p_GenTextures)(GLsizei, GLuint *);
typedef void(APIENTRY *p_DeleteTextures)(GLsizei, const GLuint *);
typedef void(APIENTRY *p_BindTexture)(GLenum, GLuint);
typedef void(APIENTRY *p_TexImage2D)(GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, const void *);
typedef void(APIENTRY *p_TexSubImage2D)(GLenum, GLint, GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, const void *);
typedef void(APIENTRY *p_TexParameteri)(GLenum, GLenum, GLint);
typedef void(APIENTRY *p_PixelStorei)(GLenum, GLint);
typedef void(APIENTRY *p_Viewport)(GLint, GLint, GLsizei, GLsizei);
typedef void(APIENTRY *p_ClearColor)(GLfloat, GLfloat, GLfloat, GLfloat);
typedef void(APIENTRY *p_Clear)(GLbitfield);
typedef void(APIENTRY *p_ReadPixels)(GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, void *);
typedef void(APIENTRY *p_Disable)(GLenum);
typedef void(APIENTRY *p_ColorMask)(GLboolean, GLboolean, GLboolean, GLboolean);
typedef GLenum(APIENTRY *p_GetError)(void);

static struct {
  p_GenFramebuffers GenFramebuffers; p_DeleteFramebuffers DeleteFramebuffers; p_BindFramebuffer BindFramebuffer;
  p_FramebufferTexture2D FramebufferTexture2D; p_GenRenderbuffers GenRenderbuffers;
  p_DeleteRenderbuffers DeleteRenderbuffers; p_BindRenderbuffer BindRenderbuffer;
  p_RenderbufferStorage RenderbufferStorage; p_FramebufferRenderbuffer FramebufferRenderbuffer;
  p_BlitFramebuffer BlitFramebuffer; p_GenTextures GenTextures; p_DeleteTextures DeleteTextures;
  p_BindTexture BindTexture; p_TexImage2D TexImage2D; p_TexSubImage2D TexSubImage2D; p_TexParameteri TexParameteri;
  p_PixelStorei PixelStorei; p_Viewport Viewport; p_ClearColor ClearColor; p_Clear Clear; p_ReadPixels ReadPixels;
  p_Disable Disable; p_ColorMask ColorMask; p_GetError GetError;
} gl;

static bool load_gl(void) {
#define L(n) if (!(gl.n = (p_##n)SDL_GL_GetProcAddress("gl" #n))) { SDL_Log("missing gl%s", #n); return false; }
  L(GenFramebuffers) L(DeleteFramebuffers) L(BindFramebuffer) L(FramebufferTexture2D) L(GenRenderbuffers)
  L(DeleteRenderbuffers) L(BindRenderbuffer) L(RenderbufferStorage) L(FramebufferRenderbuffer) L(BlitFramebuffer)
  L(GenTextures) L(DeleteTextures) L(BindTexture) L(TexImage2D) L(TexSubImage2D) L(TexParameteri) L(PixelStorei)
  L(Viewport) L(ClearColor) L(Clear) L(ReadPixels) L(Disable) L(ColorMask) L(GetError)
#undef L
  return true;
}

/* ---- the core's entry points ---- */
static struct {
  void *lib;
  void (*set_environment)(retro_environment_t);
  void (*set_video_refresh)(retro_video_refresh_t);
  void (*set_audio_sample)(retro_audio_sample_t);
  void (*set_audio_sample_batch)(retro_audio_sample_batch_t);
  void (*set_input_poll)(retro_input_poll_t);
  void (*set_input_state)(retro_input_state_t);
  void (*init)(void);
  void (*deinit)(void);
  void (*get_system_av_info)(struct retro_system_av_info *);
  void (*set_controller_port_device)(unsigned, unsigned);
  bool (*load_game)(const struct retro_game_info *);
  void (*unload_game)(void);
  void (*run)(void);
  void (*reset)(void);
  void *(*get_memory_data)(unsigned);
  size_t (*get_memory_size)(unsigned);
  size_t (*serialize_size)(void);              /* (optional) the snapshot kept when Android sends the app away */
  bool (*serialize)(void *, size_t);
  bool (*unserialize)(const void *, size_t);
} core;

/* ---- host state ---- */
static SDL_Window *window;
static SDL_GLContext glctx;
static SDL_AudioDeviceID audio_dev;
static char system_dir[1100], save_dir[1100];
/* ONLINE BATTLES (docs/player.md, "Online"): a build made with HORIZON_ONLINE_URL (every release) is on, "off" turns it off;
 * any other build only with --online URL or online=URL in options.txt ("default": the server this build was made for).
 * Then the network thread runs and the game's mailbox at
 * 0x80700000 is pumped every console frame (online_net.h). */
static OnNet *online;
static int online_off;   /* online=off was asked */
static int stream_port;   /* --stream PORT / stream=PORT: the viewer effects panel (stream_host.h); 0 off */
static char online_url[512], online_room[16], online_ca[1100], online_arena_name[32];
static int online_arena_pick = -1;   /* --online-arena NAME found in online_arenas.h, else -1 */
static char online_previews[1024];    /* --online-previews DIR: the map menu's pictures (online_preview_draw) */
static int preview_screen = -1;       /* the screen whose picture quick-save thumbnail slot 7 holds now, -1 none */
static void online_log(const char *line) { SDL_Log("%s", line); }   /* (SDL_Log is safe from another thread) */
static void online_option(const char *k, const char *v) {
  if (!strcmp(k, "online")) snprintf(online_url, sizeof online_url, "%s", v);
  else if (!strcmp(k, "online_room")) snprintf(online_room, sizeof online_room, "%s", v);
  else if (!strcmp(k, "online_ca")) snprintf(online_ca, sizeof online_ca, "%s", v);
  else if (!strcmp(k, "online_arena")) snprintf(online_arena_name, sizeof online_arena_name, "%s", v);
  else if (!strcmp(k, "online_previews")) snprintf(online_previews, sizeof online_previews, "%s", v);
}
static struct retro_hw_render_callback hw;
static bool hw_requested;
static unsigned pixel_format = RETRO_PIXEL_FORMAT_0RGB1555;
static struct retro_system_av_info av;
static GLuint fbo, fbo_tex, fbo_depth, fbo_w, fbo_h;   /* the core renders here (hardware) */
static GLuint sw_fbo, sw_tex, sw_w, sw_h;              /* software frames are uploaded here */
static unsigned frame_w, frame_h;                      /* the last frame's size */
static bool frame_is_hw, have_frame;
static uint16_t pad_bits;                              /* libretro joypad bits of port 0 */
static uint16_t pad2_bits;                             /* and of port 1, the second player's */
static bool two_players;                               /* the saves folder has a second memory card */
static bool quit, paused;
/* a setting the game reads only at its start (the picture's shape): the menu says so, then the program starts again by
 * itself (not on Android, where the new choice is used from the next start) */
static bool relaunch_asked;
static Uint32 relaunch_at;
static int started_wide;
static char **saved_argv;
/* AUTO PAUSE: the window lost the focus (menu_auto_pause); kept apart from `paused` (the app sent away: the game is kept
 * for a resume) so that a lost focus never makes a resume snapshot or ends the run */
static bool focus_paused;
static char gl_info[400];        /* the graphics driver, for the diagnostics */
static char diag_disc[1300], diag_here[1100];   /* the disc's file and the program's folder (the diagnostics hide both) */
static const char *shot_ppm;     /* --shot-ppm FILE: the SCREENSHOT card also writes the picture it saved, raw (tests) */
static const char *pause_shot;   /* --pause-shot FILE (tests) */
static Uint32 fps_since; static int fps_frames;   /* the frame rate shown: since when, and how many frames */
static int test_scale_at = -1, test_scale_to;   /* --scale-at FRAME:SCALE: the menu's scale change at that frame (tests) */
static int test_focus_lost_ms = -1, test_focus_gained_ms = -1;   /* --focus-test LOST_MS:GAINED_MS: synthetic focus events (tests) */
static int test_speed;                                 /* --speed: GAME SPEED for a test, not kept */
static char qs_shot[1300];                             /* --qs-script: a screenshot of the next picture shown */
static const char *screenshot_path;                    /* --screenshot: write the last frame and leave */
static int run_frames = -1;                            /* --frames N: leave after N frames (tests) */
static bool fast_start = true;
static bool force_edit;                                 /* --edit-layout: EDIT LAYOUT from the start (tests) */
static bool force_touch;                                /* --touch: the touch pad from the start */
static bool ask_card;
static bool setup_from_menu;                           /* the running button setup came from the menu: it returns there */
static const char *press_script;                       /* --press "frame:button:len,..." (tests) */

#define MAX_OPTIONS 32
static const char *opt_key[MAX_OPTIONS], *opt_val[MAX_OPTIONS];
static int opt_count;
static char scale_text[8];
/* AUTO RESOLUTION: the scale in use may sit below the one the player chose (ar_cap) while the machine is too slow */
static int ar_scales[8], ar_n, ar_cap, ar_now;   /* the steps; indexes of the chosen and of the scale in use */
static Uint32 ar_settle_until, ar_raised_at, ar_up_wait_ms = 30000, ar_up_wait_base = 30000, ar_clean_ms;
static int ar_frames_since;
static Uint32 ar_last;   /* the window's start; 0: begin again (after the menu or a pause) */
static int ar_test_slow_until = 1 << 30;
static int ar_bad, ar_test_ms_per_scale, ar_test_pace;   /* (tests) a delay per frame that grows with the scale; pacing without sound */
static bool options_changed;   /* the core reads its options again (the menu's resolution) */

static void set_option(const char *k, const char *v) {
  for (int i = 0; i < opt_count; i++) if (!strcmp(opt_key[i], k)) { opt_val[i] = v; return; }
  if (opt_count < MAX_OPTIONS) { opt_key[opt_count] = k; opt_val[opt_count++] = v; }
}

/* the texture filter's names: the core's values, and the words in settings.txt ("filter off|jinc2|xbr") */
static const char *const filter_names[3] = {"Nearest", "JINC2", "xBR"};
static const char *const filter_words[3] = {"off", "jinc2", "xbr"};
static const char *filter_name(int f) { return filter_names[f >= FILTER_OFF && f <= FILTER_XBR ? f : FILTER_OFF]; }

/* the menu's PGXP and texture filter choices as the core's options (the core reads them again at once) */
static void graphics_apply(void) {
  set_option("swanstation_GPU_PGXPEnable", menu_pgxp ? "true" : "false");
  set_option("swanstation_GPU_TextureFilter", filter_name(menu_filter));
  options_changed = true;
}

static void ar_apply(int idx) {
  ar_now = idx;
  snprintf(scale_text, sizeof scale_text, "%d", ar_scales[idx]);
  set_option("swanstation_GPU_ResolutionScale", scale_text);
  options_changed = true;
}

static const char *get_option(const char *k) {
  for (int i = 0; i < opt_count; i++) if (!strcmp(opt_key[i], k)) return opt_val[i];
  return NULL;
}

/* the wide picture (docs/player.md): the game asks the core how wide it may draw, at its start, and draws that many
 * square pixels across 240 lines. 0: off, the original 4:3 picture */
static int wide_width;
static char wide_text[8];

/* the width for a shape (menu.h WIDE_), on a screen w x h: round(240 x ratio), even, 320..544; 328 or less is 4:3 */
static int wide_width_for(int choice, int w, int h) {
  double ratio;
  switch (choice) {
  case WIDE_OFF: return 0;
  case WIDE_16_9: ratio = 16.0 / 9; break;
  case WIDE_16_10: ratio = 16.0 / 10; break;
  case WIDE_18_9: ratio = 18.0 / 9; break;
  case WIDE_20_9: ratio = 20.0 / 9; break;
  default: {   /* the screen's own shape, in landscape */
    int lo = w < h ? w : h, hi = w < h ? h : w;
    if (lo <= 0) return 0;
    ratio = (double)hi / lo;
  }
  }
  int width = (int)(240 * ratio / 2 + 0.5) * 2;
  if (width < 320) width = 320;
  if (width > 544) width = 544;
  return width <= 328 ? 0 : width;
}

/* horizon-play.log in the save folder: the last run's log, for reports (the core's notes and this program's) */
static FILE *log_file;

static void core_log(enum retro_log_level level, const char *fmt, ...) {
  va_list a;
  if (level >= RETRO_LOG_INFO) {
    char line[512]; va_start(a, fmt); vsnprintf(line, sizeof line, fmt, a); va_end(a);
    diag_log_add(line);
    if (log_file) { fputs(line, log_file); fflush(log_file); }
  }
  if (level < RETRO_LOG_WARN && !getenv("HORIZON_PLAY_DEBUG")) return;
  va_start(a, fmt); vfprintf(stderr, fmt, a); va_end(a);
}

static SDL_LogOutputFunction sdl_default_log;
static void *sdl_default_log_data;
static void host_log(void *data, int category, SDL_LogPriority priority, const char *msg) {
  (void)data;
  diag_log_add(msg);
  if (log_file) { fprintf(log_file, "%s\n", msg); fflush(log_file); }
  if (sdl_default_log) sdl_default_log(sdl_default_log_data, category, priority, msg);
}

/* the window's picture: framebuffer 0 everywhere but on iOS, where SDL draws into a framebuffer of its own and shows
 * the renderbuffer bound at the swap (SDL's README-ios) */
static GLuint screen_fbo;
#ifdef HORIZON_IOS
static Uint64 shown_sum; static int shown_n;   /* the time present() took: drawing the screen and the swap */
static GLuint screen_rbo;
static id screen_window;
/* what the Dynamic Island (or notch) and the home indicator cover of a portrait screen, in the picture's pixels:
 * UIWindow's safeAreaInsets (UIEdgeInsets: top, left, bottom, right, in points) */
static void screen_insets(int wh) {
  typedef struct { double top, left, bottom, right; } Insets;   /* (CGFloat is a double on arm64) */
  overlay_safe_top = overlay_safe_bottom = 0;
  int pw, ph; SDL_GetWindowSize(window, &pw, &ph);
  if (!screen_window || pw <= 0 || ph <= pw) return;   /* (landscape: nothing moves) */
  Insets in = ((Insets (*)(id, SEL))objc_msgSend)(screen_window, sel_registerName("safeAreaInsets"));
  double scale = (double)wh / ph;
  overlay_safe_top = (float)(in.top * scale); overlay_safe_bottom = (float)(in.bottom * scale);
}
static void screen_find(void) {
  SDL_SysWMinfo wm; SDL_VERSION(&wm.version);
  if (!SDL_GetWindowWMInfo(window, &wm)) { SDL_Log("screen: no window info: %s", SDL_GetError()); return; }
  screen_fbo = wm.info.uikit.framebuffer; screen_rbo = wm.info.uikit.colorbuffer;
  screen_window = (id)wm.info.uikit.window;
  SDL_Log("screen: framebuffer %u, renderbuffer %u", screen_fbo, screen_rbo);
}
#endif

static uintptr_t get_current_framebuffer(void) { return fbo; }
static retro_proc_address_t get_proc_address(const char *sym) { return (retro_proc_address_t)SDL_GL_GetProcAddress(sym); }

static void make_fbo(unsigned w, unsigned h) {
  if (fbo && w <= fbo_w && h <= fbo_h) return;
  if (fbo) { gl.DeleteFramebuffers(1, &fbo); gl.DeleteTextures(1, &fbo_tex); gl.DeleteRenderbuffers(1, &fbo_depth); }
  fbo_w = w; fbo_h = h;
  gl.GenTextures(1, &fbo_tex); gl.BindTexture(GL_TEXTURE_2D, fbo_tex);
  gl.TexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
  gl.TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
  gl.TexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
  gl.GenRenderbuffers(1, &fbo_depth); gl.BindRenderbuffer(GL_RENDERBUFFER, fbo_depth);
  gl.RenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, w, h);
  gl.GenFramebuffers(1, &fbo); gl.BindFramebuffer(GL_FRAMEBUFFER, fbo);
  gl.FramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, fbo_tex, 0);
  gl.FramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, fbo_depth);
  gl.FramebufferRenderbuffer(GL_FRAMEBUFFER, GL_STENCIL_ATTACHMENT, GL_RENDERBUFFER, fbo_depth);
  gl.ClearColor(0, 0, 0, 1); gl.Clear(GL_COLOR_BUFFER_BIT);
  gl.BindFramebuffer(GL_FRAMEBUFFER, screen_fbo);
}

/* A disc inside another file (Android: assets/horizon.bin stored in the APK, docs/player.md). The core reads files
   through libretro's VFS; on Android a path it cannot open locally comes here, and the one path we serve is the track
   named by the cue: it reads the range [embedded_at, embedded_at + embedded_size) of the APK. */
static int64_t embedded_size;   /* 0 without an embedded disc; also ties a resume snapshot to the disc */
#ifndef _WIN32
#include <fcntl.h>
#include <unistd.h>
static char embedded_track[1200];
static const char *embedded_file;
static int64_t embedded_at;
struct retro_vfs_file_handle { int fd; int64_t pos; };
static const char *RETRO_CALLCONV vfs_get_path(struct retro_vfs_file_handle *h) { (void)h; return embedded_track; }
static struct retro_vfs_file_handle *RETRO_CALLCONV vfs_open(const char *path, unsigned mode, unsigned hints) {
  (void)hints;
  if (!embedded_file || strcmp(path, embedded_track) || mode != RETRO_VFS_FILE_ACCESS_READ) return NULL;
  int fd = open(embedded_file, O_RDONLY);
  if (fd < 0) { SDL_Log("embedded disc: cannot open %s", embedded_file); return NULL; }
  struct retro_vfs_file_handle *h = calloc(1, sizeof *h);
  h->fd = fd;
  return h;
}
static int RETRO_CALLCONV vfs_close(struct retro_vfs_file_handle *h) { close(h->fd); free(h); return 0; }
static int64_t RETRO_CALLCONV vfs_size(struct retro_vfs_file_handle *h) { (void)h; return embedded_size; }
static int64_t RETRO_CALLCONV vfs_tell(struct retro_vfs_file_handle *h) { return h->pos; }
static int64_t RETRO_CALLCONV vfs_seek(struct retro_vfs_file_handle *h, int64_t off, int whence) {
  int64_t to = whence == RETRO_VFS_SEEK_POSITION_START ? off : whence == RETRO_VFS_SEEK_POSITION_CURRENT ? h->pos + off
             : embedded_size + off;
  if (to < 0 || to > embedded_size) return -1;
  h->pos = to;
  return 0;   /* like the core's own local files (fseek): rfseek() takes anything else as a failure */
}
static int64_t RETRO_CALLCONV vfs_read(struct retro_vfs_file_handle *h, void *buf, uint64_t len) {
  if (h->pos + (int64_t)len > embedded_size) len = (uint64_t)(embedded_size - h->pos);
  ssize_t n = pread(h->fd, buf, (size_t)len, (off_t)(embedded_at + h->pos));
  if (n < 0) return -1;
  h->pos += n;
  return n;
}
static int64_t RETRO_CALLCONV vfs_write(struct retro_vfs_file_handle *h, const void *b, uint64_t l) { (void)h; (void)b; (void)l; return -1; }
static int RETRO_CALLCONV vfs_flush(struct retro_vfs_file_handle *h) { (void)h; return 0; }
static int RETRO_CALLCONV vfs_remove(const char *p) { (void)p; return -1; }
static int RETRO_CALLCONV vfs_rename(const char *a, const char *b) { (void)a; (void)b; return -1; }
static struct retro_vfs_interface vfs = {vfs_get_path, vfs_open, vfs_close, vfs_size, vfs_tell, vfs_seek, vfs_read,
                                         vfs_write, vfs_flush, vfs_remove, vfs_rename};
#endif

static bool environment(unsigned cmd, void *data) {
  switch (cmd) {
#ifndef _WIN32
  case RETRO_ENVIRONMENT_GET_VFS_INTERFACE: {   /* version 1 is all the embedded track needs */
    struct retro_vfs_interface_info *info = data;
    if (!embedded_file || info->required_interface_version > 1) return false;
    info->iface = &vfs;
    return true;
  }
#endif
  case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY: *(const char **)data = system_dir; return true;
  case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char **)data = save_dir; return true;
  case RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY: *(const char **)data = system_dir; return true;
  case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: pixel_format = *(const unsigned *)data; return true;
  case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((struct retro_log_callback *)data)->log = core_log; return true;
  case RETRO_ENVIRONMENT_GET_CAN_DUPE: *(bool *)data = true; return true;
  case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS: return true;
  case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *(unsigned *)data = 0; return true;
  case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool *)data = options_changed; options_changed = false; return true;
  case RETRO_ENVIRONMENT_GET_VARIABLE: {
    struct retro_variable *v = data; v->value = NULL;
    for (int i = 0; i < opt_count; i++) if (!strcmp(opt_key[i], v->key)) { v->value = opt_val[i]; return true; }
    return false;
  }
  case RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER:
#ifdef HORIZON_GLES
    *(unsigned *)data = RETRO_HW_CONTEXT_OPENGLES3;
#else
    *(unsigned *)data = RETRO_HW_CONTEXT_OPENGL_CORE;
#endif
    return true;
  case RETRO_ENVIRONMENT_SET_HW_RENDER: {
    struct retro_hw_render_callback *cb = data;
#ifdef HORIZON_GLES
    if (cb->context_type != RETRO_HW_CONTEXT_OPENGLES3 && cb->context_type != RETRO_HW_CONTEXT_OPENGLES_VERSION) return false;
#else
    if (cb->context_type != RETRO_HW_CONTEXT_OPENGL_CORE) return false;
    if (cb->version_major * 10 + cb->version_minor > 33) return false;
#endif
    cb->get_current_framebuffer = get_current_framebuffer;
    cb->get_proc_address = get_proc_address;
    hw = *cb; hw_requested = true;
    return true;
  }
  case RETRO_ENVIRONMENT_SET_GEOMETRY: {
    const struct retro_game_geometry *g = data;
    av.geometry.base_width = g->base_width; av.geometry.base_height = g->base_height;
    if (g->aspect_ratio != av.geometry.aspect_ratio) SDL_Log("picture: shape %.3f", g->aspect_ratio);
    av.geometry.aspect_ratio = g->aspect_ratio;
    return true;
  }
  case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
  {
    const struct retro_system_av_info *n = data;
    if (n->geometry.aspect_ratio != av.geometry.aspect_ratio) SDL_Log("picture: shape %.3f", n->geometry.aspect_ratio);
    av = *n;
  }
    if (hw_requested && glctx) make_fbo(av.geometry.max_width, av.geometry.max_height);
    return true;
  case RETRO_ENVIRONMENT_SET_MESSAGE: {
    const struct retro_message *m = data;
    if (getenv("HORIZON_PLAY_DEBUG")) fprintf(stderr, "[core] %s\n", m->msg);
    return true;
  }
  case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME: return true;
  default: return false;
  }
}

static void video_refresh(const void *data, unsigned w, unsigned h, size_t pitch) {
  if (!data) return;                       /* duplicate frame: keep the last one */
  frame_w = w; frame_h = h; have_frame = true;
  if (data == RETRO_HW_FRAME_BUFFER_VALID) { frame_is_hw = true; return; }
  frame_is_hw = false;
  if (!sw_tex || w > sw_w || h > sw_h) {
    if (sw_tex) { gl.DeleteFramebuffers(1, &sw_fbo); gl.DeleteTextures(1, &sw_tex); }
    sw_w = w > 1024 ? w : 1024; sw_h = h > 512 ? h : 512;
    gl.GenTextures(1, &sw_tex); gl.BindTexture(GL_TEXTURE_2D, sw_tex);
    gl.TexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, sw_w, sw_h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    gl.GenFramebuffers(1, &sw_fbo); gl.BindFramebuffer(GL_FRAMEBUFFER, sw_fbo);
    gl.FramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, sw_tex, 0);
    gl.BindFramebuffer(GL_FRAMEBUFFER, screen_fbo);
  }
  /* convert to RGBA8 rows (GLES has no BGRA upload) */
  static uint8_t *rgba; static size_t rgba_size;
  if (rgba_size < (size_t)w * h * 4) { rgba_size = (size_t)w * h * 4; rgba = realloc(rgba, rgba_size); }
  for (unsigned y = 0; y < h; y++) {
    const uint8_t *row = (const uint8_t *)data + y * pitch; uint8_t *out = rgba + (size_t)y * w * 4;
    for (unsigned x = 0; x < w; x++, out += 4) {
      if (pixel_format == RETRO_PIXEL_FORMAT_XRGB8888) {
        uint32_t c = ((const uint32_t *)row)[x]; out[0] = c >> 16; out[1] = c >> 8; out[2] = c;
      } else {
        uint16_t c = ((const uint16_t *)row)[x];
        if (pixel_format == RETRO_PIXEL_FORMAT_RGB565) { out[0] = (c >> 11) << 3; out[1] = ((c >> 5) & 63) << 2; out[2] = (c & 31) << 3; }
        else { out[0] = ((c >> 10) & 31) << 3; out[1] = ((c >> 5) & 31) << 3; out[2] = (c & 31) << 3; }
      }
      out[3] = 255;
    }
  }
  gl.BindTexture(GL_TEXTURE_2D, sw_tex);
  gl.PixelStorei(GL_UNPACK_ALIGNMENT, 1);
  gl.TexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
}

/* whether the last picture shows anything: a few rows of it, read back (only while booting) */
static bool picture_lit(void) {
  if (!have_frame || !frame_w || !frame_h) return false;
  static uint8_t row[4096 * 4];
  unsigned w = frame_w > 4096 ? 4096 : frame_w;
  bool lit = false;
  gl.BindFramebuffer(GL_READ_FRAMEBUFFER, frame_is_hw ? fbo : sw_fbo);
  gl.PixelStorei(GL_PACK_ALIGNMENT, 4);
  for (int k = 1; k < 8 && !lit; k++) {
    gl.ReadPixels(0, (GLint)(frame_h * k / 8), (GLsizei)w, 1, GL_RGBA, GL_UNSIGNED_BYTE, row);
    for (unsigned i = 0; i < w * 4; i++) if ((i & 3) != 3 && row[i] > 24) { lit = true; break; }
  }
  gl.BindFramebuffer(GL_READ_FRAMEBUFFER, screen_fbo);
  return lit;
}

static void save_screenshot(const char *path);
static void online_preview_draw(int ww, int wh);
static bool booting;   /* the black start, run as fast as the machine goes: its sound and its pictures are dropped */

static void present(bool last) {
#ifdef HORIZON_IOS
  Uint64 began = SDL_GetPerformanceCounter();
#endif
  int ww, wh; SDL_GL_GetDrawableSize(window, &ww, &wh);
  /* the core leaves its own state behind: scissor and masks clip a clear and a blit */
  gl.Disable(GL_SCISSOR_TEST);
  gl.ColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
  gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER, screen_fbo);
  gl.Viewport(0, 0, ww, wh);
  gl.ClearColor(0, 0, 0, 1); gl.Clear(GL_COLOR_BUFFER_BIT);
  if (have_frame && frame_w && frame_h && !booting) {   /* (the BIOS's own start, its cube, is never shown) */
    float aspect = av.geometry.aspect_ratio > 0 ? av.geometry.aspect_ratio : (float)frame_w / frame_h;
    int sx = 0, sw = (int)frame_w;   /* the part of the frame shown: all of it */
#ifdef HORIZON_PHONE
    if (ww < wh && aspect > 4.0f / 3) {   /* a phone upright: the wide picture's 4:3 middle, so it is not a thin strip */
      sw = (int)(frame_w * (4.0f / 3) / aspect + 0.5f); sx = ((int)frame_w - sw) / 2; aspect = 4.0f / 3;
    }
#endif
    int dw = ww, dh = (int)(ww / aspect + 0.5f);
    if (dh > wh) { dh = wh; dw = (int)(wh * aspect + 0.5f); }
    int dx = (ww - dw) / 2, dy = (wh - dh) / 2;
#ifdef HORIZON_IOS
    screen_insets(wh);
#endif
    if (ww < wh) dy = wh - dh - (int)overlay_safe_top;   /* a portrait window: the picture on top, the controls below it */
    overlay_pic_bottom = ww < wh ? overlay_safe_top + (float)dh : 0;
    gl.BindFramebuffer(GL_READ_FRAMEBUFFER, frame_is_hw ? fbo : sw_fbo);
    if (frame_is_hw && hw.bottom_left_origin)
      gl.BlitFramebuffer(sx, 0, sx + sw, frame_h, dx, dy, dx + dw, dy + dh, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    else   /* top-left origin: flip */
      gl.BlitFramebuffer(sx, 0, sx + sw, frame_h, dx, dy + dh, dx + dw, dy, GL_COLOR_BUFFER_BIT, GL_LINEAR);
    gl.BindFramebuffer(GL_READ_FRAMEBUFFER, screen_fbo);
    static int checked;
    if (!checked++) { GLenum e = gl.GetError(); if (e) SDL_Log("first frame: GL error 0x%x", e); }
  }
  overlay_draw(ww, wh);
  online_preview_draw(ww, wh);
  if (last && screenshot_path) save_screenshot(screenshot_path);
  if (qs_shot[0]) { save_screenshot(qs_shot); qs_shot[0] = 0; }
#ifdef HORIZON_IOS
  gl.BindFramebuffer(GL_FRAMEBUFFER, screen_fbo);
  gl.BindRenderbuffer(GL_RENDERBUFFER, screen_rbo);
#endif
  SDL_GL_SwapWindow(window);
#ifdef HORIZON_IOS
  shown_sum += SDL_GetPerformanceCounter() - began; shown_n++;
#endif
}

static void save_screenshot(const char *path) {
  int ww, wh; SDL_GL_GetDrawableSize(window, &ww, &wh);
  uint8_t *px = malloc((size_t)ww * wh * 4);
  gl.BindFramebuffer(GL_READ_FRAMEBUFFER, screen_fbo);
  gl.ReadPixels(0, 0, ww, wh, GL_RGBA, GL_UNSIGNED_BYTE, px);
  FILE *f = fopen(path, "wb");   /* (tests only) */
  if (f) {
    fprintf(f, "P6 %d %d 255\n", ww, wh);
    for (int y = wh - 1; y >= 0; y--) for (int x = 0; x < ww; x++) fwrite(px + ((size_t)y * ww + x) * 4, 1, 3, f);
    fclose(f);
  }
  free(px);
}

/* ---- the picture as the player sees it, without the menu or any overlay: from the core's own frame (the same one the
 * quick-save thumbnails use), upright, with the shape the screen gives it (the console's pixels are not square).
 * RGB, top row first, malloc'ed (the caller frees it). ---- */
static bool grab_picture(uint8_t **rgb_out, int *w_out, int *h_out) {
  if (!have_frame || !frame_w || !frame_h) return false;
  unsigned fw = frame_w, fh = frame_h;
  uint8_t *px = malloc((size_t)fw * fh * 4);
  if (!px) return false;
  gl.BindFramebuffer(GL_READ_FRAMEBUFFER, frame_is_hw ? fbo : sw_fbo);
  gl.PixelStorei(GL_PACK_ALIGNMENT, 4);
  gl.ReadPixels(0, 0, (GLsizei)fw, (GLsizei)fh, GL_RGBA, GL_UNSIGNED_BYTE, px);
  gl.BindFramebuffer(GL_READ_FRAMEBUFFER, screen_fbo);
  bool flip = frame_is_hw && hw.bottom_left_origin;
  float aspect = av.geometry.aspect_ratio > 0 ? av.geometry.aspect_ratio : (float)fw / fh;
  unsigned ow = (unsigned)(fh * aspect + 0.5f);
  if (ow < fw * 99 / 100 || ow > fw * 101 / 100) { /* a different shape: stretched as the window stretches it */ } else ow = fw;
  uint8_t *rgb = malloc((size_t)ow * fh * 3);
  if (!rgb) { free(px); return false; }
  for (unsigned y = 0; y < fh; y++) {
    const uint8_t *row = px + (size_t)(flip ? fh - 1 - y : y) * fw * 4;
    uint8_t *o = rgb + (size_t)y * ow * 3;
    for (unsigned x = 0; x < ow; x++) {
      if (ow == fw) { o[3 * x] = row[4 * x]; o[3 * x + 1] = row[4 * x + 1]; o[3 * x + 2] = row[4 * x + 2]; continue; }
      float fx = ((float)x + 0.5f) * fw / ow - 0.5f; if (fx < 0) fx = 0;
      unsigned x0 = (unsigned)fx, x1 = x0 + 1 < fw ? x0 + 1 : x0; float t = fx - x0;
      for (int c = 0; c < 3; c++) o[3 * x + c] = (uint8_t)(row[4 * x0 + c] * (1 - t) + row[4 * x1 + c] * t + 0.5f);
    }
  }
  free(px);
  *rgb_out = rgb; *w_out = (int)ow; *h_out = (int)fh;
  return true;
}

/* a file in the data folder's own sub-folder; the folder is made when it is not there */
static bool write_file(const char *path, const void *data, size_t n) {
  FILE *f = open_utf8(path, "wb");
  if (!f) return false;
  bool ok = fwrite(data, 1, n, f) == n;
  return fclose(f) == 0 && ok;
}

/* where a file made for the player is also put outside the app's own folder (Android: Pictures or Documents through the
 * media store; the desktop keeps it in the data folder). true: the extra copy exists. */
static bool export_outside(const char *path, bool picture, const char *name, const char *mime) {
#ifdef __ANDROID__
  JNIEnv *env = (JNIEnv *)SDL_AndroidGetJNIEnv();
  jobject act = (jobject)SDL_AndroidGetActivity();
  jclass cls = (*env)->GetObjectClass(env, act);
  jmethodID m = (*env)->GetMethodID(env, cls, "exportFile", "(Ljava/lang/String;ZLjava/lang/String;Ljava/lang/String;)Z");
  bool ok = false;
  if (m) {
    jstring jp = (*env)->NewStringUTF(env, path), jn = (*env)->NewStringUTF(env, name), jm = (*env)->NewStringUTF(env, mime);
    ok = (*env)->CallBooleanMethod(env, act, m, jp, (jboolean)picture, jn, jm) == JNI_TRUE;
    (*env)->DeleteLocalRef(env, jp); (*env)->DeleteLocalRef(env, jn); (*env)->DeleteLocalRef(env, jm);
  }
  if ((*env)->ExceptionCheck(env)) { (*env)->ExceptionClear(env); ok = false; }
  (*env)->DeleteLocalRef(env, cls); (*env)->DeleteLocalRef(env, act);
  return ok;
#else
  (void)path; (void)picture; (void)name; (void)mime;
  return false;
#endif
}

/* "20261201-101500": the local time, for file names */
static void stamp_now(char *out, size_t n) {
  time_t now = time(NULL); struct tm tmv;
#ifdef _WIN32
  localtime_s(&tmv, &now);
#else
  localtime_r(&now, &tmv);
#endif
  strftime(out, n, "%Y%m%d-%H%M%S", &tmv);
}

/* MENU_SCREENSHOT: the picture as a PNG in the data folder's Screenshots folder (Android: and in Pictures) */
static void do_screenshot(void) {
  uint8_t *rgb = NULL, *png = NULL; int w = 0, h = 0;
  char dir[1300], name[64], path[1500], l1[200], l2[200] = "", l3[200] = "";
  if (!grab_picture(&rgb, &w, &h)) { menu_file_result(false, tr(T_SS_NONE), tr(T_SS_NONE2), "", ""); return; }
  size_t n = zw_png_rgb(rgb, w, h, &png);
  if (shot_ppm) { FILE *f = open_utf8(shot_ppm, "wb"); if (f) { fprintf(f, "P6 %d %d 255\n", w, h); fwrite(rgb, 3, (size_t)w * h, f); fclose(f); } }
  free(rgb);
  char st[32]; stamp_now(st, sizeof st);
  snprintf(dir, sizeof dir, "%s/Screenshots", save_dir);
  snprintf(name, sizeof name, "horizon-%s.png", st);
  snprintf(path, sizeof path, "%s/%s", dir, name);
  bool ok = n && upd_make_dir(dir) == 0 && write_file(path, png, n);
  free(png);
  if (!ok) { SDL_Log("screenshot: cannot write %s", path); menu_file_result(false, tr(T_QR_SAVE_FAILED), tr(T_SS_NOT_WRITTEN), "", ""); return; }
  SDL_Log("screenshot: %s (%dx%d, %u KB)", path, w, h, (unsigned)(n / 1024));
  snprintf(l1, sizeof l1, "%s", tr(T_IN_DATA));
  snprintf(l2, sizeof l2, "Screenshots/%s", name);
  if (export_outside(path, true, name, "image/png")) snprintf(l3, sizeof l3, tr(T_ALSO_IN), "PICTURES/Digimon World Horizon");
#ifdef __ANDROID__
  else snprintf(l3, sizeof l3, tr(T_NOT_COPIED), "PICTURES");
#endif
  menu_file_result(true, tr(T_SS_SAVED), l1, l2, l3);
}

/* The sound follows the screen. With a screen refresh near the console's (60 Hz against 59.82), the loop keeps the
 * screen's pace (vsync) and the sound is stretched by a fraction of a percent, more or less as the queue sits below or
 * above its target (dynamic rate control). Waiting on the sound instead made the loop miss a refresh several times a
 * second. audio_ratio is the output samples per input sample; 1 = not stretched (other refresh rates: the sound sets
 * the pace, see the main loop). */
static double audio_ratio = 1, audio_pos = -1;   /* audio_pos: the read position, -1 = the previous batch's last */
static int16_t audio_last[2];
static bool audio_muted;       /* GAME SPEED x2/x3/x4 when menu_ff_sound == 0 */
static float audio_lp[2];      /* 1-pole low-pass filter state for anti-aliasing fast-forward audio */
static double audio_ds_pos;    /* fractional downsampler phase during fast-forward (step > 1.05) */
static int audio_fade_rem;     /* remaining 64-sample (~1.45 ms) fade-in samples after speed/queue transitions */
static Uint32 audio_max_queue; /* byte cap (~166 ms) used during fast-forward to prevent latency buildup */
static long long core_frames;  /* the console's frames run (a presented frame is 1, 2, 3 or 4 of them) */
static void audio_apply_fade(int16_t *buf, size_t frames) {
  if (audio_fade_rem <= 0) return;
  for (size_t i = 0; i < frames && audio_fade_rem > 0; i++) {
    float g = (64.0f - (float)audio_fade_rem) / 64.0f;
    buf[i * 2] = (int16_t)(buf[i * 2] * g);
    buf[i * 2 + 1] = (int16_t)(buf[i * 2 + 1] * g);
    audio_fade_rem--;
  }
}
static void audio_push_raw(const int16_t *d, size_t frames) {
  if (!audio_dev || booting || !frames || audio_muted) return;
  static int16_t out[2048 * 2];
  double step = audio_ratio > 0.05 ? 1.0 / audio_ratio : 1.0;
  if (step > 1.05) {
    /* Fast-forward anti-aliased downsampler: 1-pole low-pass filter + fractional decimation */
    if (audio_max_queue && SDL_GetQueuedAudioSize(audio_dev) > audio_max_queue) {
      audio_lp[0] = (float)d[frames * 2 - 2]; audio_lp[1] = (float)d[frames * 2 - 1];
      audio_fade_rem = 64;
      return;
    }
    float alpha = (float)(1.0 / (step * 1.1));
    if (alpha > 1.0f) alpha = 1.0f;
    size_t n = 0;
    for (size_t j = 0; j < frames; j++) {
      audio_lp[0] += alpha * ((float)d[j * 2] - audio_lp[0]);
      audio_lp[1] += alpha * ((float)d[j * 2 + 1] - audio_lp[1]);
      if (audio_ds_pos <= 0.0) {
        int l = (int)audio_lp[0], r = (int)audio_lp[1];
        out[n * 2] = (int16_t)(l < -32768 ? -32768 : l > 32767 ? 32767 : l);
        out[n * 2 + 1] = (int16_t)(r < -32768 ? -32768 : r > 32767 ? 32767 : r);
        audio_ds_pos += step;
        if (++n == 2048) { audio_apply_fade(out, n); SDL_QueueAudio(audio_dev, out, (Uint32)(n * 4)); n = 0; }
      }
      audio_ds_pos -= 1.0;
    }
    if (n) { audio_apply_fade(out, n); SDL_QueueAudio(audio_dev, out, (Uint32)(n * 4)); }
    audio_last[0] = d[frames * 2 - 2]; audio_last[1] = d[frames * 2 - 1];
    return;
  }
  audio_lp[0] = (float)d[frames * 2 - 2]; audio_lp[1] = (float)d[frames * 2 - 1];
  audio_ds_pos = 0.0;
  if (audio_ratio == 1 && audio_fade_rem <= 0) { SDL_QueueAudio(audio_dev, d, (Uint32)(frames * 4)); return; }
  if (audio_ratio == 1) {
    while (frames) {
      size_t n = frames > 2048 ? 2048 : frames;
      memcpy(out, d, n * 4);
      audio_apply_fade(out, n);
      SDL_QueueAudio(audio_dev, out, (Uint32)(n * 4));
      d += n * 2; frames -= n;
    }
    return;
  }
  size_t n = 0;
  for (; audio_pos < (double)frames - 1; audio_pos += step) {
    int i = (int)SDL_floor(audio_pos);
    float f = (float)(audio_pos - i);
    const int16_t *a = i < 0 ? audio_last : d + i * 2, *b = d + (i + 1) * 2;
    out[n * 2] = (int16_t)(a[0] + (b[0] - a[0]) * f);
    out[n * 2 + 1] = (int16_t)(a[1] + (b[1] - a[1]) * f);
    if (++n == 2048) { audio_apply_fade(out, n); SDL_QueueAudio(audio_dev, out, (Uint32)(n * 4)); n = 0; }
  }
  if (n) { audio_apply_fade(out, n); SDL_QueueAudio(audio_dev, out, (Uint32)(n * 4)); }
  audio_pos -= (double)frames;
  audio_last[0] = d[frames * 2 - 2]; audio_last[1] = d[frames * 2 - 1];
}
/* VOLUME: every sample is scaled, never dropped (at X1 the loop is paced by the sound queue, so a muted game must still
 * queue its sound, as silence). Linear in amplitude: 50 percent is half the amplitude. 100 passes the core's buffer on. */
static void audio_scale(int16_t *out, const int16_t *in, size_t samples, int percent) {
  if (percent >= 100) { memcpy(out, in, samples * sizeof *in); return; }
  if (percent < 0) percent = 0;
  for (size_t i = 0; i < samples; i++) out[i] = (int16_t)((in[i] * percent) / 100);
}
static void audio_push(const int16_t *d, size_t frames) {
  if (menu_volume >= 100) { audio_push_raw(d, frames); return; }
  static int16_t scaled[1024 * 2];
  while (frames) {
    size_t n = frames > 1024 ? 1024 : frames;
    audio_scale(scaled, d, n * 2, menu_volume);
    audio_push_raw(scaled, n);
    d += n * 2; frames -= n;
  }
}
static void audio_sample(int16_t l, int16_t r) { int16_t s[2] = {l, r}; audio_push(s, 1); }
static size_t audio_batch(const int16_t *d, size_t frames) { audio_push(d, frames); return frames; }

/* ---- input ---- */
static void input_poll(void) {}
static int16_t input_state(unsigned port, unsigned device, unsigned index, unsigned id) {
  (void)index;
  if (port > (two_players ? 1u : 0u)) return 0;
  if (device == RETRO_DEVICE_JOYPAD) {
    uint16_t bits = port ? pad2_bits : pad_bits;
    if (id == RETRO_DEVICE_ID_JOYPAD_MASK) return (int16_t)bits;
    return (bits >> id) & 1;
  }
  return 0;
}

static int scripted_bits(int frame) {
  if (!press_script) return 0;
  int bits = 0; const char *p = press_script;
  while (*p) {
    int f, b, len, n = 0;
    if (sscanf(p, "%d:%d:%d%n", &f, &b, &len, &n) != 3) break;
    if (frame >= f && frame < f + len) bits |= 1 << b;
    p += n; if (*p == ',') p++;
  }
  return bits;
}

/* settings.txt in the saves folder: the menu's settings ("scale N", "wide auto|off|16:9|16:10|18:9|20:9",
 * "touch_size P", "touch_opacity P", "stick 0|1"), kept apart from options.txt (troubleshooting). Each save writes them all. */
static int settings_scale;   /* 0: none chosen, the screen decides */
static int qs_active_slot = 0;   /* touch Save/Load popout slot (0..7; follows last menu slot, default Slot 1) */
static int settings_wide = WIDE_AUTO;
/* "wide_auto N": what AUTO came to on this install's first start (0: 4:3), -1 none yet. A snapshot only fits the width
 * the game was started with, and the screen size an Android or a desktop reports can differ from one start to the next
 * (system bars, rotation, another monitor), so AUTO is measured once and kept until the shape is chosen again. */
static int settings_auto_width = -1;
/* menu_speed (menu.c): "speed 1|2|4" */
static int settings_autoupdate = 1;   /* AUTO UPDATE: a newer release downloads while the game runs (default yes) */
static const char *const wide_names[WIDE_CHOICES] = {"auto", "off", "16:9", "16:10", "18:9", "20:9"};

static void settings_load(void) {
  char path[1200]; snprintf(path, sizeof path, "%s/settings.txt", save_dir);
  int v; char line[128]; bool filter_seen = false;   /* "filter" wins over the old "xbr 0|1" */
  FILE *f = fopen(path, "r");
  if (!f) return;
  while (fgets(line, sizeof line, f)) {
    if (sscanf(line, "scale %d", &v) == 1 && v >= 1 && v <= 8) settings_scale = v;
    char word[16];
    if (sscanf(line, "wide %15s", word) == 1)
      for (int i = 0; i < WIDE_CHOICES; i++) if (!strcmp(word, wide_names[i])) settings_wide = i;
    if (sscanf(line, "wide_auto %d", &v) == 1 && v >= 0 && v <= 544) settings_auto_width = v;
    if (sscanf(line, "speed %d", &v) == 1 && (v == 1 || v == 2 || v == 4)) menu_speed = v;
    if (sscanf(line, "ff_sound %d", &v) == 1 && (v == 0 || v == 1)) menu_ff_sound = v;
    if (sscanf(line, "auto_pause %d", &v) == 1 && (v == 0 || v == 1)) menu_auto_pause = v;
    if (sscanf(line, "auto_res %d", &v) == 1 && (v == 0 || v == 1)) menu_auto_res = v;
    if (sscanf(line, "pgxp %d", &v) == 1 && (v == 0 || v == 1)) menu_pgxp = v;
    if (sscanf(line, "xbr %d", &v) == 1 && (v == 0 || v == 1) && !filter_seen) menu_filter = v ? FILTER_XBR : FILTER_OFF;   /* settings of 0.0.12 and before */
    if (sscanf(line, "filter %15s", word) == 1)
      for (int i = 0; i < 3; i++) if (!strcmp(word, filter_words[i])) { menu_filter = i; filter_seen = true; }
    if (sscanf(line, "volume %d", &v) == 1 && v >= 0 && v <= 100) menu_volume = (v + 12) / 25 * 25;
    if (sscanf(line, "auto_update %d", &v) == 1 && (v == 0 || v == 1)) settings_autoupdate = v;
    if (sscanf(line, "language %15s", word) == 1) lang_set_choice(!strcmp(word, "auto") ? -1 : lang_from_code(word));
    if (sscanf(line, "touch_size %d", &v) == 1 && v >= 50 && v <= 150) overlay_touch_size = v;
    if (sscanf(line, "touch_opacity %d", &v) == 1 && v >= 10 && v <= 100) overlay_touch_alpha = v;
    if (sscanf(line, "stick %d", &v) == 1 && v >= 0 && v <= 2) overlay_touch_stick = v;
    if (sscanf(line, "qs_slot %d", &v) == 1 && v >= 0 && v < QS_SLOTS) qs_active_slot = v;
    overlay_layout_load(line);
  }
  fclose(f);
}

static void settings_save(void) {
  char path[1200]; snprintf(path, sizeof path, "%s/settings.txt", save_dir);
  FILE *f = fopen(path, "w");
  if (!f) return;
  if (settings_scale) fprintf(f, "scale %d\n", settings_scale);
  fprintf(f, "wide %s\n", wide_names[settings_wide]);
  if (settings_auto_width >= 0) fprintf(f, "wide_auto %d\n", settings_auto_width);
  fprintf(f, "speed %d\n", menu_speed);
  fprintf(f, "volume %d\n", menu_volume);
  fprintf(f, "ff_sound %d\n", menu_ff_sound);
  fprintf(f, "auto_pause %d\n", menu_auto_pause);
  fprintf(f, "auto_res %d\n", menu_auto_res);
  fprintf(f, "pgxp %d\nfilter %s\n", menu_pgxp, filter_words[menu_filter >= FILTER_OFF && menu_filter <= FILTER_XBR ? menu_filter : FILTER_OFF]);
  fprintf(f, "touch_size %d\ntouch_opacity %d\nstick %d\nqs_slot %d\n", overlay_touch_size, overlay_touch_alpha, overlay_touch_stick, qs_active_slot);
  overlay_layout_save(f);
  fprintf(f, "auto_update %d\n", settings_autoupdate);
  fprintf(f, "language %s\n", lang_choice() < 0 ? "auto" : lang_code(lang_choice()));
  fclose(f);
}

static void toggle_fullscreen(void) {
  bool full = SDL_GetWindowFlags(window) & SDL_WINDOW_FULLSCREEN;
  SDL_SetWindowFullscreen(window, full ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP);
}

/* --focus-test LOST_MS:GAINED_MS: the window loses and regains the focus as an event, that many milliseconds after the
 * loop starts (tests: the frame counter stops while the game is paused, so time is what counts) */
static void test_focus_events(Uint32 ms) {
  static bool lost, gained;
  SDL_Event e; memset(&e, 0, sizeof e);
  e.type = SDL_WINDOWEVENT; e.window.windowID = SDL_GetWindowID(window);
  if (!lost && (int)ms >= test_focus_lost_ms) { lost = true; e.window.event = SDL_WINDOWEVENT_FOCUS_LOST; SDL_PushEvent(&e); }
  else if (lost && !gained && test_focus_gained_ms >= 0 && (int)ms >= test_focus_gained_ms) {
    gained = true; e.window.event = SDL_WINDOWEVENT_FOCUS_GAINED; SDL_PushEvent(&e);
  }
}

static void card_save(void);
static void card_import(const char *path);
#ifndef __ANDROID__
static void relaunch_self(void) {
  if (!saved_argv) return;
#ifdef _WIN32
  STARTUPINFOW si = {sizeof si}; PROCESS_INFORMATION pi;
  wchar_t *cmd = _wcsdup(GetCommandLineW());
  if (cmd && CreateProcessW(NULL, cmd, NULL, NULL, FALSE, DETACHED_PROCESS, NULL, NULL, &si, &pi)) { CloseHandle(pi.hProcess); CloseHandle(pi.hThread); }
  free(cmd);
#elif defined(__APPLE__)
  char exe[2048]; uint32_t n = sizeof exe;
  extern int _NSGetExecutablePath(char *, uint32_t *);
  if (_NSGetExecutablePath(exe, &n) == 0) execv(exe, saved_argv);
#else
  execv("/proc/self/exe", saved_argv);
#endif
}
#endif
static void resume_save(void);
static void resume_drop(void);

static void handle_events(void) {
  SDL_Event e;
  while (SDL_PollEvent(&e)) {
    int ww, wh; SDL_GL_GetDrawableSize(window, &ww, &wh);
    overlay_event(&e, ww, wh);
    if (menu_open) menu_event(&e, ww, wh);
    controls_event(&e);
    switch (e.type) {
    case SDL_QUIT: quit = true; break;
    case SDL_KEYDOWN:
      if (e.key.keysym.sym == SDLK_F11 || (e.key.keysym.sym == SDLK_RETURN && (e.key.keysym.mod & KMOD_ALT))) toggle_fullscreen();
      else if (e.key.keysym.sym == SDLK_ESCAPE && remap_step >= 0) controls_setup_cancel();
      else if (e.key.keysym.sym == SDLK_ESCAPE && overlay_edit) overlay_edit_stop();
      else if (e.key.keysym.sym == SDLK_ESCAPE && menu_open) menu_back();
      else if (e.key.keysym.sym == SDLK_ESCAPE && remap_step < 0 && !overlay_edit) controls_menu_asked = true;   /* Escape opens the menu */
      break;
    case SDL_MOUSEBUTTONDOWN:   /* so does a right click: a computer always has a way in, whatever its pad */
      if (e.button.button == SDL_BUTTON_RIGHT && !menu_open && remap_step < 0 && !overlay_edit) controls_menu_asked = true;
      break;
    case SDL_DROPFILE:   /* a memory card dropped on the window, while the menu waits for one */
      if (menu_waiting_drop()) card_import(e.drop.file);
      SDL_free(e.drop.file);
      break;
    case SDL_WINDOWEVENT:
      if (e.window.event == SDL_WINDOWEVENT_MINIMIZED) paused = true;
      else if (e.window.event == SDL_WINDOWEVENT_RESTORED || e.window.event == SDL_WINDOWEVENT_SHOWN) paused = false;
      else if (e.window.event == SDL_WINDOWEVENT_FOCUS_LOST && menu_auto_pause) focus_paused = true;   /* AUTO PAUSE */
      else if (e.window.event == SDL_WINDOWEVENT_FOCUS_GAINED) focus_paused = false;
      break;
    case SDL_APP_WILLENTERBACKGROUND: paused = true; card_save(); resume_save(); break;
    case SDL_APP_TERMINATING: card_save(); break;
    case SDL_APP_DIDENTERFOREGROUND: paused = false; resume_drop(); break;   /* still alive: no need for it */
    }
  }
}

/* ---- the memory card: the core's "Libretro" card is a 128 KB buffer this program keeps in the save folder, in the
 * file DuckStation's shared card uses. It is written whenever it changes (checked every second), when the app goes to
 * the background and at exit, so a closed window or an app Android kills keeps the last save. */
static char card_path[1200];
static uint8_t card_written[128 * 1024];
static bool card_existed;   /* the saves folder had a card at start (a new install has none) */
#ifdef __ANDROID__
static void android_backup(const char *card);
/* a card with a save on it: a directory frame (1-15) marks a save's first block in use (0x51) */
static bool card_has_save(const uint8_t *card) {
  for (int i = 1; i < 16; i++) if (card[i * 128] == 0x51) return true;
  return false;
}
#endif

static void card_load(void) {
  uint8_t *data = core.get_memory_data(RETRO_MEMORY_SAVE_RAM);
  size_t size = core.get_memory_size(RETRO_MEMORY_SAVE_RAM);
  if (!data || size != sizeof card_written) return;
  SDL_RWops *f = SDL_RWFromFile(card_path, "rb");
  card_existed = f != NULL;
  if (f) {
    if (SDL_RWread(f, card_written, 1, size) == size) memcpy(data, card_written, size);
    SDL_RWclose(f);
  }
  memcpy(card_written, data, size);
  lang_note_card(card_written, size);
}

static void card_write(bool always) {
  uint8_t *data = core.get_memory_data(RETRO_MEMORY_SAVE_RAM);
  size_t size = core.get_memory_size(RETRO_MEMORY_SAVE_RAM);
  if (!data || size != sizeof card_written || (!always && !memcmp(data, card_written, size))) return;
  /* the whole card in one write to a fresh file, then over the old one: a cut in the middle keeps the old card */
  char tmp[1300]; snprintf(tmp, sizeof tmp, "%s.new", card_path);
  SDL_RWops *f = SDL_RWFromFile(tmp, "wb");
  if (!f) { SDL_Log("cannot write %s", tmp); return; }
  bool ok = SDL_RWwrite(f, data, 1, size) == size;
  ok = SDL_RWclose(f) == 0 && ok;
  if (ok && replace_file(tmp, card_path)) {
    memcpy(card_written, data, size);
    lang_note_card(card_written, size);
#ifdef __ANDROID__
    if (card_has_save(data)) android_backup(card_path);   /* the copy in Documents, which an uninstall leaves */
#endif
  } else SDL_Log("cannot save the memory card %s", card_path);
}

static void card_save(void) { card_write(false); }

/* ---- the menu's memory card export and import ---- */
static bool restart_asked;   /* an imported card: the game starts again to read it */

/* a card or a save from another file (card_import.c: the formats). The card in use is copied next to it first
 * (duckstation_shared_card_1.backup-DATE.mcd), then the game starts again to read the new one. */
static void card_import(const char *path) {
  uint8_t *data = core.get_memory_data(RETRO_MEMORY_SAVE_RAM);
  size_t size = core.get_memory_size(RETRO_MEMORY_SAVE_RAM);
  static uint8_t card[CI_CARD_BYTES];
  if (!data || size != sizeof card_written || size != sizeof card) { menu_result(0); return; }
  uint8_t *in = malloc(CI_FILE_MAX);
  size_t got = 0;
  SDL_RWops *f = in ? SDL_RWFromFile(path, "rb") : NULL;
  if (f) {
    for (size_t r; got < CI_FILE_MAX && (r = SDL_RWread(f, in + got, 1, CI_FILE_MAX - got)) > 0;) got += r;
    SDL_RWclose(f);
  }
  memcpy(card, data, size);
  int kind = card_import_file(in, got, card);
  if (kind != CI_CARD && kind != CI_SAVE) {   /* (a report from a player says what the file was) */
    SDL_Log("import: %s refused (%d): %u bytes, starting %02x %02x %02x %02x", path, kind, (unsigned)got,
            got > 0 ? in[0] : 0, got > 1 ? in[1] : 0, got > 2 ? in[2] : 0, got > 3 ? in[3] : 0);
    free(in);
    if (kind == CI_FULL) menu_card_result(false, tr(T_FAILED), tr(T_CI_FULL), "");
    else if (kind == CI_STATE) menu_card_result(false, tr(T_FAILED), tr(T_CI_STATE), tr(T_CI_STATE2));
    else if (kind == CI_EMPTY) menu_card_result(false, tr(T_FAILED), tr(T_CI_EMPTY), "");
    else menu_card_result(false, tr(T_FAILED), tr(T_CI_UNKNOWN), tr(T_CI_FORMATS));
    return;
  }
  free(in);
  char backup[1300], stamp[32];
  time_t now = time(NULL);
  strftime(stamp, sizeof stamp, "%Y%m%d-%H%M%S", localtime(&now));
  snprintf(backup, sizeof backup, "%s/duckstation_shared_card_1.backup-%s.mcd", save_dir, stamp);
  SDL_RWops *b = SDL_RWFromFile(backup, "wb");
  bool ok = b && SDL_RWwrite(b, data, 1, size) == size;
  if (b) ok = SDL_RWclose(b) == 0 && ok;
  if (!ok) { SDL_Log("import: cannot write the backup %s", backup); menu_result(0); return; }
  memcpy(data, card, size);
  card_save();
  SDL_Log("import: %s is the memory card now; the old one is in %s", path, backup);
  restart_asked = true;
  if (kind == CI_SAVE) menu_card_result(true, tr(T_CI_ADDED), tr(T_CI_ADDED2), "");
  else menu_result(1);
}

/* ---- where the player left off (Android) ----
 * Android may end an app it has sent to the background (another app opened, the screen locked a while) and the
 * game would lose everything since its last save. So when the app goes to the background the whole machine is
 * written to resume.state in the saves folder, and a start that finds it goes on from there. The file only lives
 * while the app is away: it is deleted when the app comes back by itself, as soon as it has been loaded, on QUIT and
 * when a memory card is imported, so an old moment never comes back over a newer save. It is tied to this program
 * and this disc (its header), and the memory card stays the one on file: the snapshot's copy of it is not used. */
#ifndef HORIZON_VERSION
#define HORIZON_VERSION "DEV"
#endif
static bool game_started;
static int suspend_at = -1;   /* --suspend-at N: keep the snapshot at frame N and end, as Android may (tests) */     /* the game is past its start: a snapshot is worth keeping */
static char resume_path[1200];
typedef struct { char magic[8], version[40]; int64_t disc_size, state_size; } ResumeHeader;

static void resume_header(ResumeHeader *h, size_t state_size) {
  memset(h, 0, sizeof *h);
  memcpy(h->magic, "HPRESUME", 8);
  if (wide_width) snprintf(h->version, sizeof h->version, "%s W%d", HORIZON_VERSION, wide_width);   /* another core's state */
  else snprintf(h->version, sizeof h->version, "%s", HORIZON_VERSION);
  h->disc_size = embedded_size; h->state_size = (int64_t)state_size;
}

static void resume_drop(void) { if (resume_path[0]) remove(resume_path); }

static void resume_save(void) {
  if (!core.serialize || !core.serialize_size || !game_started || booting || !resume_path[0]) return;
  size_t n = core.serialize_size();
  void *buf = n ? malloc(n) : NULL;
  if (!buf || !core.serialize(buf, n)) { SDL_Log("resume: no snapshot"); free(buf); return; }
  ResumeHeader h; resume_header(&h, n);
  char tmp[1300]; snprintf(tmp, sizeof tmp, "%s.new", resume_path);
  SDL_RWops *f = SDL_RWFromFile(tmp, "wb");
  bool ok = f && SDL_RWwrite(f, &h, sizeof h, 1) == 1 && SDL_RWwrite(f, buf, 1, n) == n;
  if (f) ok = SDL_RWclose(f) == 0 && ok;
  free(buf);
  if (ok && replace_file(tmp, resume_path)) SDL_Log("resume: the game kept (%u KB)", (unsigned)(n / 1024));
  else { SDL_Log("resume: cannot write %s", resume_path); remove(tmp); }
}

/* the snapshot from when the app was sent away, if there is one for this program and disc: true if loaded */
static bool resume_load(void) {
  if (!core.unserialize || !core.serialize_size) return false;
  SDL_RWops *f = SDL_RWFromFile(resume_path, "rb");
  if (!f) return false;
  ResumeHeader h, want; resume_header(&want, core.serialize_size());
  bool ok = SDL_RWread(f, &h, sizeof h, 1) == 1 && !memcmp(h.magic, want.magic, 8) && !strcmp(h.version, want.version)
            && h.disc_size == want.disc_size && h.state_size > 0 && h.state_size <= 64 << 20;
  void *buf = ok ? malloc((size_t)h.state_size) : NULL;
  ok = buf && SDL_RWread(f, buf, 1, (size_t)h.state_size) == (size_t)h.state_size;
  SDL_RWclose(f);
  resume_drop();
  if (ok) ok = core.unserialize(buf, (size_t)h.state_size);
  free(buf);
  if (!ok) { SDL_Log("resume: %s is not for this game, left out", resume_path); return false; }
  /* the memory card stays the one on file */
  uint8_t *data = core.get_memory_data(RETRO_MEMORY_SAVE_RAM);
  if (data && core.get_memory_size(RETRO_MEMORY_SAVE_RAM) == sizeof card_written && memcmp(data, card_written, sizeof card_written)) {
    SDL_Log("resume: the snapshot's memory card differs from the file; the file's is kept");
    memcpy(data, card_written, sizeof card_written);
  }
  SDL_Log("resume: the game goes on where it was left");
  return true;
}

#ifdef __ANDROID__
/* HorizonActivity.pickCard opens Android's file picker; cardResult is 1 done, 2 failed, 3 cancelled */
static void android_pick(bool export_, const char *card, const char *dest) {
  JNIEnv *env = (JNIEnv *)SDL_AndroidGetJNIEnv();
  jobject act = (jobject)SDL_AndroidGetActivity();
  jclass cls = (*env)->GetObjectClass(env, act);
  jmethodID m = (*env)->GetMethodID(env, cls, "pickCard", "(ZLjava/lang/String;Ljava/lang/String;)V");
  jstring a = (*env)->NewStringUTF(env, card), b = (*env)->NewStringUTF(env, dest);
  if (m) (*env)->CallVoidMethod(env, act, m, (jboolean)export_, a, b);
  (*env)->DeleteLocalRef(env, a); (*env)->DeleteLocalRef(env, b);
  (*env)->DeleteLocalRef(env, cls); (*env)->DeleteLocalRef(env, act);
}

static void android_backup(const char *card) {
  JNIEnv *env = (JNIEnv *)SDL_AndroidGetJNIEnv();
  jobject act = (jobject)SDL_AndroidGetActivity();
  jclass cls = (*env)->GetObjectClass(env, act);
  jmethodID m = (*env)->GetMethodID(env, cls, "backupCard", "(Ljava/lang/String;)V");
  jstring a = (*env)->NewStringUTF(env, card);
  if (m) (*env)->CallVoidMethod(env, act, m, a);
  (*env)->DeleteLocalRef(env, a); (*env)->DeleteLocalRef(env, cls); (*env)->DeleteLocalRef(env, act);
}

/* HorizonActivity.newVersion: a newer release's tag, once its check (a thread at start) found one; "" until then */
static bool android_new_version(char *out, size_t n) {
  JNIEnv *env = (JNIEnv *)SDL_AndroidGetJNIEnv();
  jobject act = (jobject)SDL_AndroidGetActivity();
  jclass cls = (*env)->GetObjectClass(env, act);
  jfieldID f = (*env)->GetStaticFieldID(env, cls, "newVersion", "Ljava/lang/String;");
  bool got = false;
  jstring v = f ? (jstring)(*env)->GetStaticObjectField(env, cls, f) : NULL;
  if (v) {
    const char *c = (*env)->GetStringUTFChars(env, v, NULL);
    if (c) { got = c[0] != 0; snprintf(out, n, "%s", c); (*env)->ReleaseStringUTFChars(env, v, c); }
    (*env)->DeleteLocalRef(env, v);
  }
  if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
  (*env)->DeleteLocalRef(env, cls); (*env)->DeleteLocalRef(env, act);
  return got;
}

/* HorizonActivity.updateReady / updatePercent: what BackgroundUpdate (Java) has downloaded of the newer release */
static void android_bg_state(bool *ready, int *percent) {
  JNIEnv *env = (JNIEnv *)SDL_AndroidGetJNIEnv();
  jobject act = (jobject)SDL_AndroidGetActivity();
  jclass cls = (*env)->GetObjectClass(env, act);
  jfieldID r = (*env)->GetStaticFieldID(env, cls, "updateReady", "Z");
  jfieldID p = (*env)->GetStaticFieldID(env, cls, "updatePercent", "I");
  *ready = r ? (*env)->GetStaticBooleanField(env, cls, r) : false;
  *percent = p ? (int)(*env)->GetStaticIntField(env, cls, p) : -1;
  if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
  (*env)->DeleteLocalRef(env, cls); (*env)->DeleteLocalRef(env, act);
}

/* HorizonActivity.startUpdate: the update screen (UpdateActivity) takes over and this process ends */
static void android_start_update(void) {
  JNIEnv *env = (JNIEnv *)SDL_AndroidGetJNIEnv();
  jobject act = (jobject)SDL_AndroidGetActivity();
  jclass cls = (*env)->GetObjectClass(env, act);
  jmethodID m = (*env)->GetMethodID(env, cls, "startUpdate", "()V");
  if (m) (*env)->CallVoidMethod(env, act, m);
  if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
  (*env)->DeleteLocalRef(env, cls); (*env)->DeleteLocalRef(env, act);
}

static int android_pick_result(void) {
  JNIEnv *env = (JNIEnv *)SDL_AndroidGetJNIEnv();
  jobject act = (jobject)SDL_AndroidGetActivity();
  jclass cls = (*env)->GetObjectClass(env, act);
  jfieldID f = (*env)->GetStaticFieldID(env, cls, "cardResult", "I");
  int r = f ? (*env)->GetStaticIntField(env, cls, f) : 2;
  (*env)->DeleteLocalRef(env, cls); (*env)->DeleteLocalRef(env, act);
  return r;
}
#endif

static int card_waiting;   /* (Android) the picker is open: MENU_EXPORT or MENU_IMPORT */

static void card_action(int action) {
  char import_path[1300];
  snprintf(import_path, sizeof import_path, "%s/import.mcd", save_dir);
  card_write(true);   /* a card never saved to yet has no file to export */
#ifdef __ANDROID__
  android_pick(action == MENU_EXPORT, card_path, import_path);
  card_waiting = action;
#elif defined(HORIZON_IOS)
  /* no file picker or drag and drop here: the card is a file in the app's Documents folder, which the Files app
   * shows. EXPORT has written it there. IMPORT takes an import.mcd the player put in that folder */
  if (action == MENU_EXPORT) { menu_result(1); return; }
  FILE *f = open_utf8(import_path, "rb");
  if (!f) { menu_result(0); return; }
  fclose(f);
  card_import(import_path);
  remove(import_path);
#else
  (void)import_path;
  if (action == MENU_EXPORT) {   /* the save folder, opened in the file manager: the card is the .mcd file there */
    char url[1300];
    snprintf(url, sizeof url, "file:///%s", save_dir[0] == '/' ? save_dir + 1 : save_dir);
    menu_result(SDL_OpenURL(url) == 0 ? 1 : 0);
  }
#endif
}

static void card_poll(void) {
#ifdef __ANDROID__
  if (!card_waiting) return;
  int r = android_pick_result();
  if (!r) return;
  int action = card_waiting;
  card_waiting = 0;
  if (r == 3) { menu_result(-1); return; }
  if (r != 1) {
    if (action == MENU_IMPORT) menu_card_result(false, tr(T_FAILED), tr(T_CI_EMPTY), "");   /* the file could not be read */
    else menu_result(0);
    return;
  }
  if (action == MENU_EXPORT) { menu_result(1); return; }
  char import_path[1300];
  snprintf(import_path, sizeof import_path, "%s/import.mcd", save_dir);
  card_import(import_path);
  remove(import_path);
#endif
}

static bool load_core(const char *path) {
  core.lib = SDL_LoadObject(path);
  if (!core.lib) { SDL_Log("cannot load the core %s: %s", path, SDL_GetError()); return false; }
#define F(n) if (!(*(void **)&core.n = SDL_LoadFunction(core.lib, "retro_" #n))) { SDL_Log("core lacks retro_%s", #n); return false; }
  F(set_environment) F(set_video_refresh) F(set_audio_sample) F(set_audio_sample_batch) F(set_input_poll)
  F(set_input_state) F(init) F(deinit) F(get_system_av_info) F(set_controller_port_device) F(load_game)
  F(unload_game) F(run) F(reset) F(get_memory_data) F(get_memory_size)
#undef F
  *(void **)&core.serialize_size = SDL_LoadFunction(core.lib, "retro_serialize_size");
  *(void **)&core.serialize = SDL_LoadFunction(core.lib, "retro_serialize");
  *(void **)&core.unserialize = SDL_LoadFunction(core.lib, "retro_unserialize");
  return true;
}

/* --lang-selftest: how the language is chosen (the LANGUAGE card, the game's card, the system, English), the locale
 * names, the codes and the card parsing (test_lang.py) */
static int lang_selftest(void) {
  int bad = 0;
#define LCHECK(c) do { if (!(c)) { printf("FAIL %s\n", #c); bad++; } } while (0)
  LCHECK(lang_from_locale("es_ES.UTF-8") == LANG_ES && lang_from_locale("pt-BR") == LANG_PT && lang_from_locale("zh_Hans_CN") == LANG_ZH);
  LCHECK(lang_from_locale("ca@valencia") == LANG_CA && lang_from_locale("ja") == LANG_JA && lang_from_locale("C") == -1 && lang_from_locale("") == -1);
  LCHECK(lang_from_locale("id_ID.UTF-8") == LANG_ID && lang_from_locale("in") == LANG_ID && LANG_ID == 9);   /* MOD_LANG_ID */
  for (int l = 0; l < LANG_COUNT; l++) LCHECK(lang_from_code(lang_code(l)) == l);
  LCHECK(lang_from_code("xx") == -1);
  static uint8_t card[128 * 1024];
  memset(card, 0, sizeof card);
  LCHECK(lang_from_card(card, sizeof card) == -1);
  for (int k = 0; k < 2; k++) {   /* two saves: the higher number says */
    int b = 1 + k;
    card[b * 128] = 0x51; card[(size_t)b * 8192] = 'S'; card[(size_t)b * 8192 + 1] = 'C';
    uint8_t *h = card + (size_t)b * 8192;
    h[0x50] = 'O'; h[0x51] = 8; h[0x52] = (uint8_t)(k ? 7 : 9); h[0x54 + 7] = (uint8_t)(k ? LANG_FR : LANG_DE);
  }
  LCHECK(lang_from_card(card, sizeof card) == LANG_DE);
  card[8192 + 0x52] = 10;   /* now the first save is the newest */
  card[8192 + 0x54 + 7] = LANG_IT;
  LCHECK(lang_from_card(card, sizeof card) == LANG_IT);
  card[8192 + 0x54 + 7] = 77;   /* a wrong language number is no language: the other save says */
  LCHECK(lang_from_card(card, sizeof card) == LANG_FR);
  card[8192 + 0x54 + 7] = LANG_IT;
  lang_set_choice(-1); lang_note_card(NULL, 0);
  LCHECK(lang_current != LANG_COUNT);
  lang_note_card(card, sizeof card);
  LCHECK(lang_current == LANG_IT);        /* the game's language, no choice made */
  lang_set_choice(LANG_JA);
  LCHECK(lang_current == LANG_JA);        /* the LANGUAGE card wins */
  lang_set_choice(-1);
  LCHECK(lang_current == LANG_IT);        /* AUTO again */
  lang_note_card(NULL, 0);
  LCHECK(lang_current >= 0 && lang_current < LANG_COUNT);   /* no card: the system's, else English */
  for (int l = 0; l < LANG_COUNT; l++) for (int k = T__FIRST + 1; k < T_COUNT; k++) {
    const char *t = lang_text(l, k);
    if (!t || !*t) { printf("FAIL empty text: %s key %d\n", lang_code(l), k); bad++; }
  }
  printf("lang-selftest: %d problems\n", bad);
  return bad ? 1 : 0;
}

static void fail(const char *title, const char *msg) {
  SDL_Log("%s: %s", title, msg);
  SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, title, msg, window);
}

/* --unpack SETUP DIR: write the disc appended to the Windows setup (tools/patcher/setup_exe.py) into DIR as
 * "Digimon World Horizon.bin" and ".cue". The trailer: ... BIN | CUE | bin size u64 | cue size u32 | version u32 |
 * "HZSETUP1". Through .new files, renamed at the end. SDL_RWops: 64-bit offsets and UTF-8 paths on every system. */
#define SETUP_NAME "Digimon World Horizon"
static int unpack_fail(const char *what, const char *path) {
  fprintf(stderr, "unpack: %s%s%s\n", what, path ? ": " : "", path ? path : "");
  return 2;
}
static bool unpack_copy(SDL_RWops *in, Sint64 from, Sint64 size, const char *path) {
  SDL_RWops *out = SDL_RWFromFile(path, "wb");
  static char buf[1 << 20];
  if (!out) return false;
  bool ok = SDL_RWseek(in, from, RW_SEEK_SET) == from;
  while (ok && size > 0) {
    size_t n = size < (Sint64)sizeof buf ? (size_t)size : sizeof buf;
    ok = SDL_RWread(in, buf, 1, n) == n && SDL_RWwrite(out, buf, 1, n) == n;
    size -= (Sint64)n;
  }
  return SDL_RWclose(out) == 0 && ok;
}
static bool unpack_rename(const char *from, const char *to) {
#ifdef _WIN32
  wchar_t a[1024], b[1024];
  if (!MultiByteToWideChar(CP_UTF8, 0, from, -1, a, 1024) || !MultiByteToWideChar(CP_UTF8, 0, to, -1, b, 1024)) return false;
  return MoveFileExW(a, b, MOVEFILE_REPLACE_EXISTING) != 0;
#else
  return rename(from, to) == 0;
#endif
}
static int unpack_setup(const char *setup, const char *dir) {
  unsigned char t[24];
  SDL_RWops *in = SDL_RWFromFile(setup, "rb");
  if (!in) return unpack_fail("cannot open", setup);
  Sint64 end = SDL_RWsize(in);
  if (end < (Sint64)sizeof t || SDL_RWseek(in, end - (Sint64)sizeof t, RW_SEEK_SET) < 0 ||
      SDL_RWread(in, t, 1, sizeof t) != sizeof t) { SDL_RWclose(in); return unpack_fail("cannot read the end of", setup); }
  if (memcmp(t + 16, "HZSETUP1", 8)) { SDL_RWclose(in); return unpack_fail("no game inside (not made by the Horizon Patcher)", setup); }
  Sint64 bin = 0; Uint32 cue = 0, ver = 0;
  for (int i = 7; i >= 0; i--) bin = (bin << 8) | t[i];
  for (int i = 11; i >= 8; i--) cue = (cue << 8) | t[i];
  for (int i = 15; i >= 12; i--) ver = (ver << 8) | t[i];
  if (ver != 1) { SDL_RWclose(in); return unpack_fail("a setup of a newer kind: update the Horizon Patcher", setup); }
  if (bin <= 0 || bin + (Sint64)cue + (Sint64)sizeof t > end) { SDL_RWclose(in); return unpack_fail("the setup is damaged (too short)", setup); }
  char binp[1024], cuep[1024], binn[1040], cuen[1040];
  const char sep = (strchr(dir, '\\') || strstr(dir, ":")) ? '\\' : '/';
  snprintf(binp, sizeof binp, "%s%c%s.bin", dir, sep, SETUP_NAME);
  snprintf(cuep, sizeof cuep, "%s%c%s.cue", dir, sep, SETUP_NAME);
  snprintf(binn, sizeof binn, "%s.new", binp);
  snprintf(cuen, sizeof cuen, "%s.new", cuep);
  Sint64 at = end - (Sint64)sizeof t - (Sint64)cue - bin;
  bool ok = unpack_copy(in, at, bin, binn) && unpack_copy(in, at + bin, cue, cuen);
  SDL_RWclose(in);
  if (!ok) { return unpack_fail("cannot write the disc (disk full?)", binn); }
  if (!unpack_rename(binn, binp) || !unpack_rename(cuen, cuep)) return unpack_fail("cannot rename into place", binp);
  return 0;
}

/* ---- a newer release (docs/player.md) ----
 * At start a thread asks GitHub's API which release is the latest (as HorizonActivity.checkVersion does) and,
 * when it is newer than this program, the menu says so once
 * (menu_show_update). Android asks in Java (HorizonActivity.checkVersion). Offline, or with no repository built in,
 * nothing shows. */
static bool updated_unloaded;       /* the update unloaded the game already */
static char update_test_dir[1024];   /* --update-test DIR: the manifest and patches come from a folder; nothing is installed */
#if defined(_WIN32)
#define UPDATE_PLATFORM "windows"
#elif defined(HORIZON_IOS)
#define UPDATE_PLATFORM "ios"
#elif defined(__APPLE__)
#define UPDATE_PLATFORM "macos"
#else
#define UPDATE_PLATFORM "linux"
#endif
static char test_new_version[40];   /* --new-version TAG (tests): as if the check had found it */
#if !defined(__ANDROID__) && defined(HORIZON_REPOSITORY)
#ifdef _WIN32
#include <winhttp.h>
#endif
static char latest_tag[40];
static SDL_atomic_t latest_done;
static SDL_atomic_t latest_busy;   /* a check is running: the next one waits */

static void version_key(const char *v, int k[3]) {
  k[0] = k[1] = k[2] = -1;
  if (v && (*v == 'v' || *v == 'V')) v++;
  if (v) sscanf(v, "%d.%d.%d", &k[0], &k[1], &k[2]);
}

static int latest_thread(void *unused) {
  (void)unused;
  SDL_AtomicSet(&latest_busy, 1);
  char loc[8192] = "";   /* the start of the answer: "tag_name" comes early, before the assets */
  size_t got = 0;
#ifdef _WIN32
  wchar_t path[300]; char p8[300];
  snprintf(p8, sizeof p8, "/repos/%s/releases/latest", HORIZON_REPOSITORY);
  MultiByteToWideChar(CP_UTF8, 0, p8, -1, path, 300);
  HINTERNET ses = WinHttpOpen(L"Horizon Play", WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, WINHTTP_NO_PROXY_NAME,
                              WINHTTP_NO_PROXY_BYPASS, 0);
  HINTERNET con = ses ? WinHttpConnect(ses, L"api.github.com", INTERNET_DEFAULT_HTTPS_PORT, 0) : NULL;
  HINTERNET req = con ? WinHttpOpenRequest(con, L"GET", path, NULL, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                                           WINHTTP_FLAG_SECURE) : NULL;
  if (req) {
    WinHttpSetTimeouts(ses, 10000, 10000, 10000, 10000);
    if (WinHttpSendRequest(req, L"Accept: application/vnd.github+json\r\n", (DWORD)-1L, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)
        && WinHttpReceiveResponse(req, NULL)) {
      DWORD n;
      while (got < sizeof loc - 1 && WinHttpReadData(req, loc + got, (DWORD)(sizeof loc - 1 - got), &n) && n) got += n;
    }
  }
  if (req) WinHttpCloseHandle(req);
  if (con) WinHttpCloseHandle(con);
  if (ses) WinHttpCloseHandle(ses);
#else
  /* curl is part of macOS and of nearly every Linux; without it there is simply no notice */
  char cmd[400];
  snprintf(cmd, sizeof cmd, "curl -s -m 10 -H 'Accept: application/vnd.github+json' "
           "'https://api.github.com/repos/%s/releases/latest' 2>/dev/null", HORIZON_REPOSITORY);
  FILE *p = popen(cmd, "r");
  if (p) {
    size_t n;
    while (got < sizeof loc - 1 && (n = fread(loc + got, 1, sizeof loc - 1 - got, p)) > 0) got += n;
    while (fread(cmd, 1, sizeof cmd, p) > 0) {}   /* the rest, so curl ends by itself */
    pclose(p);
  }
#endif
  loc[got] = 0;
  const char *t = strstr(loc, "\"tag_name\"");
  if (t) t = strchr(t + 10, '"');
  if (t) {
    char tag[40]; int n = 0;
    for (t++; *t && *t != '"' && n < (int)sizeof tag - 1; t++) tag[n++] = *t;
    tag[n] = 0;
    int a[3], b[3]; version_key(tag, a); version_key(HORIZON_VERSION, b);
    bool newer = false;
    if (a[0] >= 0 && b[0] >= 0 && b[2] >= 0)
      for (int i = 0; i < 3; i++) if (a[i] != b[i]) { newer = a[i] > b[i]; break; }
    if (newer) snprintf(latest_tag, sizeof latest_tag, "%s", tag);
    SDL_Log("latest release: %s (this is %s)", tag, HORIZON_VERSION);
  }
  SDL_AtomicSet(&latest_done, 1);
  SDL_AtomicSet(&latest_busy, 0);
  return 0;
}
#endif

static int check_every = 21600;   /* seconds between the release checks while the program runs (--check-every, tests) */

/* re-reads the test folder's manifest: its `latest` is the release a later check finds (--update-test) */
static void test_manifest_check(void) {
#ifdef HORIZON_UPDATER
  char mp[1200]; snprintf(mp, sizeof mp, "%s/horizon-update.txt", update_test_dir);
  FILE *mf = fopen(mp, "rb");
  if (mf) { char l[200]; while (fgets(l, sizeof l, mf)) { char v[38]; if (sscanf(l, "latest %37s", v) == 1) snprintf(test_new_version, sizeof test_new_version, "v%s", v); } fclose(mf); }
#endif
}

static void new_version_check(void) {
#if !defined(__ANDROID__) && defined(HORIZON_REPOSITORY)
  if (SDL_AtomicGet(&latest_busy)) return;
  SDL_AtomicSet(&latest_busy, 1);
  SDL_Thread *t = SDL_CreateThread(latest_thread, "latest", NULL);
  if (t) SDL_DetachThread(t); else SDL_AtomicSet(&latest_busy, 0);
#endif
}

/* a newer release's tag, once the check found one */
static bool new_version_found(char *out, size_t n) {
  if (test_new_version[0]) { snprintf(out, n, "%s", test_new_version); return true; }
  if (strstr(HORIZON_VERSION, "-dev")) return false;   /* a test build (not a release): its number is no guide */
#ifdef __ANDROID__
  return android_new_version(out, n);
#elif defined(HORIZON_REPOSITORY)
  if (!SDL_AtomicGet(&latest_done) || !latest_tag[0]) return false;
  snprintf(out, n, "%s", latest_tag); return true;
#else
  (void)out; (void)n; return false;
#endif
}

/* The newer-release popup. The check repeats every check_every seconds (6 hours) for a program that is never closed;
 * a found version is said once, and again after 24 hours of running if it is still the newest (LATER does not nag
 * at every check). `safe` is the moment the game allows a screen: started, nothing else open. */
typedef struct { char told_tag[40]; Uint32 told_at, check_at; bool told_any; } Newver;
static Newver newver;

static bool newver_poll(Newver *nv, Uint32 now, bool started, bool safe, char *tag, size_t n) {
  if (!nv->check_at) nv->check_at = now;
  if (started && now - nv->check_at >= (Uint32)check_every * 1000u) {
    nv->check_at = now;
    if (update_test_dir[0]) test_manifest_check();
#ifdef HORIZON_UPDATER
    UpdStatus ust; upd_job_status(&ust);
    if (ust.state != UJ_RUNNING)
#endif
      new_version_check();
  }
  if (!started || !safe || !new_version_found(tag, n)) return false;
  if (nv->told_any && !strcmp(tag, nv->told_tag) && now - nv->told_at < 24u * 3600u * 1000u) return false;
  nv->told_any = true; nv->told_at = now; snprintf(nv->told_tag, sizeof nv->told_tag, "%s", tag);
  return true;
}

/* ---- quick saves (docs/player.md, quicksave.h) ----
 * The menu's QUICK SAVES: the whole machine as the core serialises it, kept in slot files beside the memory card.
 * A slot loads as it is only on the disc and core build it was made with (their identity is worked out in a thread
 * after the start: the disc's SHA-1 is cached in the saves folder by size and time, so a start costs nothing once it
 * has been read). The memory card is never part of a load: the card in the machine stays as it is. */
static char qs_disc[48], qs_core_hash[24];
static SDL_atomic_t qs_ready;
static const char *qs_disc_override;       /* --qs-disc-id (tests) */
static char qs_script_buf[1024];           /* --qs-script "frame:save:N,frame:load:N,frame:delete:N,frame:dump:FILE,frame:shot:FILE" */
static const char *qs_script;
static struct { char cue[1300], core[1300], saves[1300]; } qs_ident_in;

static int qs_ident_thread(void *unused) {
  (void)unused;
  char hex[41];
  if (upd_sha1_file(qs_ident_in.core, 0, -1, hex, NULL, NULL) == 0) { memcpy(qs_core_hash, hex, 16); qs_core_hash[16] = 0; }
  else snprintf(qs_core_hash, sizeof qs_core_hash, "V%.20s", HORIZON_VERSION);   /* (Android: the core is inside the app) */
  if (qs_disc_override) { snprintf(qs_disc, sizeof qs_disc, "%s", qs_disc_override); SDL_AtomicSet(&qs_ready, 1); return 0; }
  const char *file = NULL; long long off = 0, size = -1; char bin[1300];
#ifndef _WIN32
  if (embedded_file) { file = embedded_file; off = embedded_at; size = embedded_size; }
#endif
  if (!file && qs_ident_in.cue[0] && upd_cue_bin(qs_ident_in.cue, bin, sizeof bin) == 0) file = bin;
  if (file) {
    char cache[1400], key[160], line[240]; hex[0] = 0;
    snprintf(cache, sizeof cache, "%s/quicksaves", qs_ident_in.saves); upd_make_dir(cache);
    snprintf(cache, sizeof cache, "%s/quicksaves/disc-id.txt", qs_ident_in.saves);
    snprintf(key, sizeof key, "%lld %lld %lld %lld", upd_file_size(file), upd_file_mtime(file), off, size);
    FILE *f = fopen(cache, "r");
    if (f) {
      if (fgets(line, sizeof line, f) && !strncmp(line, key, strlen(key)) && line[strlen(key)] == ' ' && strlen(line + strlen(key) + 1) >= 40)
        { memcpy(hex, line + strlen(key) + 1, 40); hex[40] = 0; }
      fclose(f);
    }
    if (!hex[0] && upd_sha1_file(file, off, size, hex, NULL, NULL) == 0) {
      f = fopen(cache, "w");
      if (f) { fprintf(f, "%s %s\n", key, hex); fclose(f); }
    }
    if (hex[0]) snprintf(qs_disc, sizeof qs_disc, "%s", hex);
  }
  SDL_AtomicSet(&qs_ready, 1);
  return 0;
}

static void qs_start_ident(const char *cue_path, const char *core_file) {
  snprintf(qs_ident_in.cue, sizeof qs_ident_in.cue, "%.*s", (int)sizeof qs_ident_in.cue - 1, cue_path ? cue_path : "");
  snprintf(qs_ident_in.core, sizeof qs_ident_in.core, "%s", core_file);
  snprintf(qs_ident_in.saves, sizeof qs_ident_in.saves, "%s", save_dir);
  SDL_Thread *t = SDL_CreateThread(qs_ident_thread, "quick-save-id", NULL);
  if (t) SDL_DetachThread(t);
}

/* the core build and the picture it was set up for: a snapshot only fits the same */
static void qs_core_id(char *out, size_t n) {
  snprintf(out, n, "%s-W%d-S%u", qs_core_hash, wide_width, core.serialize_size ? (unsigned)core.serialize_size() : 0u);
}

/* the game says an online fight is running: no quick saves or loads then (a state from the middle of a lockstep fight
 * cannot be played on, and loading one would put the mailbox back in time) */
static bool online_in_fight(void) {
  if (!online) return false;
  OnlineMailbox *mb = oq_at(core.get_memory_data(RETRO_MEMORY_SYSTEM_RAM), core.get_memory_size(RETRO_MEMORY_SYSTEM_RAM));
  return mb && oq_header_ok(mb) && (mb->flags & OQ_GAME_ONLINE);
}
/* after a reset or a state load the mailbox in RAM is stale: a fresh header (only with online on: the RAM is the
 * game's otherwise) */
static void online_mailbox_reset(void) {
  sh_reset();   /* (the viewer effects look for the game's table again) */
  if (online) on_mailbox_reset(core.get_memory_data(RETRO_MEMORY_SYSTEM_RAM), core.get_memory_size(RETRO_MEMORY_SYSTEM_RAM));
}

static bool qs_allowed(void) {
  return core.serialize && core.serialize_size && core.unserialize && game_started && !booting && !restart_asked
         && !updated_unloaded && !online_in_fight();
}

/* the picture the core last drew, shrunk to a thumbnail in its shape (RGB); false when there is none */
static bool qs_capture(uint8_t *rgb, int *tw, int *th) {
  if (!have_frame || !frame_w || !frame_h) return false;
  unsigned fw = frame_w, fh = frame_h;
  uint8_t *px = malloc((size_t)fw * fh * 4);
  if (!px) return false;
  gl.BindFramebuffer(GL_READ_FRAMEBUFFER, frame_is_hw ? fbo : sw_fbo);
  gl.PixelStorei(GL_PACK_ALIGNMENT, 4);
  gl.ReadPixels(0, 0, (GLsizei)fw, (GLsizei)fh, GL_RGBA, GL_UNSIGNED_BYTE, px);
  gl.BindFramebuffer(GL_READ_FRAMEBUFFER, screen_fbo);
  bool flip = frame_is_hw && hw.bottom_left_origin;   /* (GL's rows start at the bottom) */
  float aspect = av.geometry.aspect_ratio > 0 ? av.geometry.aspect_ratio : (float)fw / fh;
  int w = QS_THUMB_MAX_W, h = (int)(w / aspect + 0.5f);
  if (h > QS_THUMB_MAX_H) { h = QS_THUMB_MAX_H; w = (int)(h * aspect + 0.5f); }
  if (w < 1) w = 1;
  if (h < 1) h = 1;
  for (int y = 0; y < h; y++) {
    unsigned y0 = (unsigned)((unsigned long long)y * fh / h), y1 = (unsigned)((unsigned long long)(y + 1) * fh / h);
    if (y1 <= y0) y1 = y0 + 1;
    for (int x = 0; x < w; x++) {
      unsigned x0 = (unsigned)((unsigned long long)x * fw / w), x1 = (unsigned)((unsigned long long)(x + 1) * fw / w);
      if (x1 <= x0) x1 = x0 + 1;
      unsigned long long sum[3] = {0, 0, 0}; unsigned cnt = 0;
      for (unsigned sy = y0; sy < y1; sy++) {
        unsigned row = flip ? fh - 1 - sy : sy;
        const uint8_t *p = px + ((size_t)row * fw + x0) * 4;
        for (unsigned sx = x0; sx < x1; sx++, p += 4) { sum[0] += p[0]; sum[1] += p[1]; sum[2] += p[2]; cnt++; }
      }
      uint8_t *o = rgb + ((size_t)y * w + x) * 3;
      o[0] = (uint8_t)(sum[0] / cnt); o[1] = (uint8_t)(sum[1] / cnt); o[2] = (uint8_t)(sum[2] / cnt);
    }
  }
  free(px);
  *tw = w; *th = h;
  return true;
}

/* the slots as the menu and the thumbnails show them */
static void qs_refresh_menu(void) {
  static uint8_t rgb[QS_THUMB_MAX_W * QS_THUMB_MAX_H * 3];
  preview_screen = -1;   /* slot 7 is the quick save's again */
  char cid[64]; qs_core_id(cid, sizeof cid);
  for (int i = 0; i < QS_SLOTS; i++) {
    QsInfo in; qs_info(i, &in);
    /* (until the disc's identity is worked out nothing is known: a slot is not called old for that) */
    bool same = !SDL_AtomicGet(&qs_ready) || qs_same_build(&in, qs_disc, cid);
    if (!same && in.status == QS_OK)
      SDL_Log("quick save: slot %d differs: made on disc %.12s core %s, now disc %.12s core %s", i + 1, in.disc, in.core, qs_disc, cid);
    menu_qs_set(i, in.status, in.time, in.version, same, in.compat_size > 0);
    if (in.status == QS_OK && qs_read_thumb(i, rgb, sizeof rgb) == QS_OK) overlay_set_thumb(i, rgb, (int)in.thumb_w, (int)in.thumb_h);
    else overlay_set_thumb(i, NULL, 0, 0);
  }
}

/* ---- the game's own copy of a save (the compatible blob) ----
 * The game keeps a mailbox in its RAM ("HZQS", a request word, a result word and the address of its save image). The host
 * writes request 1 (build the save image now) or 2 (load the image in RAM), and the game answers from its field loop
 * when it is standing still (not in a battle, a dialogue or a menu): result 1 done, 2 not now, 3 failed. */
#define QS_BLOB_BYTES 0x2000u
#define QS_MB_MAGIC 0x53515A48u
static uint8_t qs_last_blob[QS_BLOB_BYTES];   /* the last one taken while the game stood still */
static bool qs_last_blob_ok;
static uint32_t qs_mb_off = (uint32_t)-1;     /* the mailbox's place in RAM, once found */
static uint32_t qs_roll_wait, qs_roll_since;  /* the rolling request: frames to wait, frames pending (0: none pending) */
static bool qs_roll_pending;

static uint8_t *qs_ram_ptr(size_t *n) {
  *n = core.get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
  return core.get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
}

/* ---- DIAGNOSTICS: one zip with what a bug report needs, and nothing personal ----
 * report.txt (versions, the machine, the settings, the disc's checksum, where the game stands, the last log lines), the
 * whole log, the console's main memory and video memory, the picture, and the memory card files. Every text goes through
 * diag_scrub: the data and program folders, the disc's folder, the home folder, the user and computer names and network
 * addresses are replaced by labels, so paths read relative to the data folder. */
static void diag_scrub_setup(void) {
  diag_scrub_reset();
  diag_scrub_add(save_dir, "<data>");
  diag_scrub_add(diag_here, "<program>");
  diag_scrub_add(system_dir, "<system>");
  diag_scrub_add(diag_disc, "<disc>");
  char d[1300]; snprintf(d, sizeof d, "%s", diag_disc);
  for (char *p = d + strlen(d); p > d; p--) if (*p == '/' || *p == '\\') { *p = 0; break; }
  if (d[0] && strcmp(d, diag_disc)) diag_scrub_add(d, "<disc folder>");
  const char *vars[] = {"HOME", "USERPROFILE", "USER", "USERNAME", "LOGNAME"};
  for (int i = 0; i < 5; i++) {
    const char *v = getenv(vars[i]);
    if (!v || strlen(v) < 3) continue;
    diag_scrub_add(v, i < 2 ? "<home>" : "<user>");
    const char *slash = strrchr(v, '/'); if (!slash) slash = strrchr(v, '\\');
    if (slash && i < 2 && strlen(slash + 1) >= 3) diag_scrub_add(slash + 1, "<user>");   /* (the account's folder name) */
  }
  char host[256] = "";
#ifdef _WIN32
  DWORD hn = sizeof host; GetComputerNameA(host, &hn);
#else
  gethostname(host, sizeof host - 1);
#endif
  diag_scrub_add(host, "<host>");
  const char *hs = getenv("HOSTNAME"); if (hs) diag_scrub_add(hs, "<host>");
  const char *cn = getenv("COMPUTERNAME"); if (cn) diag_scrub_add(cn, "<host>");
}

static size_t read_whole(const char *path, uint8_t **out, size_t max) {
  FILE *f = open_utf8(path, "rb");
  if (!f) return 0;
  fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
  size_t skip = 0;
  if (n < 0) { fclose(f); return 0; }
  if ((size_t)n > max) { skip = (size_t)n - max; fseek(f, (long)skip, SEEK_SET); n = (long)max; }   /* the end of a long file */
  *out = malloc((size_t)n + 1);
  size_t got = *out ? fread(*out, 1, (size_t)n, f) : 0;
  fclose(f);
  return got;
}

static void report_cpu(char *out, size_t n) {
  out[0] = 0;
  FILE *f = fopen("/proc/cpuinfo", "r");
  char line[256];
  while (f && fgets(line, sizeof line, f)) {
    if (!strncmp(line, "model name", 10) || !strncmp(line, "Hardware", 8)) {
      char *c = strchr(line, ':');
      if (c) { c++; while (*c == ' ') c++; c[strcspn(c, "\r\n")] = 0; snprintf(out, n, "%s", c); break; }
    }
  }
  if (f) fclose(f);
}

static long long free_disk_mb(void) {
#ifdef _WIN32
  ULARGE_INTEGER avail, total, free_;
  if (GetDiskFreeSpaceExA(save_dir, &avail, &total, &free_)) return (long long)(avail.QuadPart >> 20);
  return -1;
#else
  struct statvfs sv;
  if (statvfs(save_dir, &sv) == 0) return (long long)((unsigned long long)sv.f_bavail * sv.f_frsize >> 20);
  return -1;
#endif
}

static void do_diagnostics(void) {
  char *rep = malloc(400 * 1024);
  if (!rep) { menu_file_result(false, tr(T_QR_SAVE_FAILED), tr(T_NO_MEMORY), "", ""); return; }
  size_t o = 0;
#define R(...) do { if (o < 380 * 1024) o += (size_t)snprintf(rep + o, 400 * 1024 - o, __VA_ARGS__); } while (0)
  char st[32]; stamp_now(st, sizeof st);
  R("Horizon Play diagnostics\n");
  R("made: %s (local time of this computer)\ndata folder: %s (every path in this report is shown relative to it)\n\n", st, save_dir);
  R("[versions]\nplayer: %s\n", HORIZON_VERSION);
#ifdef HORIZON_UPDATER
  { UpdBgStatus bs; upd_bg_status(&bs);
#if !defined(__ANDROID__) && defined(HORIZON_REPOSITORY)
    const char *known = latest_tag[0] ? latest_tag : "none newer";
#else
    const char *known = "not checked";
#endif
    R("latest release known: %s\n", known);
    R("update download: state %d, %lld of %lld bytes, release %s\n", (int)bs.state, (long long)bs.done, (long long)bs.total, bs.tag[0] ? bs.tag : "-"); }
#elif defined(__ANDROID__)
  { bool ready; int percent; android_bg_state(&ready, &percent); R("update download: ready %d, percent %d\n", ready, percent); }
#endif
  R("runtime build: %s\n", qs_core_hash[0] ? qs_core_hash : "not known yet");
  R("\n[machine]\nplatform: %s\n", SDL_GetPlatform());
#ifndef _WIN32
  { struct utsname u; if (uname(&u) == 0) R("system: %s %s %s\n", u.sysname, u.release, u.machine); }   /* (no node name) */
#endif
#ifdef __ANDROID__
  R("android api level: %d\n", SDL_GetAndroidSDKVersion());
#endif
  { char cpu[160]; report_cpu(cpu, sizeof cpu); R("cpu: %s (%d threads)\n", cpu[0] ? cpu : "not known", SDL_GetCPUCount()); }
  R("memory: %d MB\n", SDL_GetSystemRAM());
  R("graphics: %s\n", gl_info[0] ? gl_info : "not known");
  R("free disk space in the data folder: %lld MB\n", free_disk_mb());
  int ww, wh; SDL_GL_GetDrawableSize(window, &ww, &wh);
  R("window: %dx%d, picture %ux%u, game frames %lld\n", ww, wh, frame_w, frame_h, core_frames);
  R("\n[disc]\n");
  { int64_t sz = embedded_size;
    if (!sz && diag_disc[0]) { char bin[1300]; if (upd_cue_bin(diag_disc, bin, sizeof bin) == 0) sz = upd_file_size(bin); }
    R("sha-1: %s\nsize: %lld bytes\n", SDL_AtomicGet(&qs_ready) && qs_disc[0] ? qs_disc : "not computed yet", (long long)sz); }
  R("\n[game state] (read at the American disc's addresses; another disc may show other numbers)\n");
  { size_t rn; uint8_t *ram = game_started ? qs_ram_ptr(&rn) : NULL;
    if (ram && rn > 0x1557AC) {
      R("screen: %u\npartner species: %u\nplay time: %u:%02u\n", ram[0x134DA8], (unsigned)(ram[0x1557A8] | ram[0x1557A9] << 8),
        (unsigned)(ram[0x134EFE] | ram[0x134EFF] << 8), (unsigned)(ram[0x134EFC] | ram[0x134EFD] << 8));
    } else R("the game has not started\n"); }
  R("\n[settings.txt]\n");
  { char sp[1300]; snprintf(sp, sizeof sp, "%s/settings.txt", save_dir); uint8_t *b = NULL; size_t n = read_whole(sp, &b, 4096);
    if (n) { b[n] = 0; R("%s", (char *)b); } else R("(none: the defaults)\n"); free(b); }
  R("\n[in use]\nresolution scale %d, game speed %d, volume %d, auto pause %d, auto resolution %d (scale in use %d), auto update %d\n", menu_scale, menu_speed, menu_volume, menu_auto_pause, menu_auto_res, ar_scales[ar_now], menu_auto_update);
  R("\n[last log lines]\n");
  { char *tail = malloc(160 * 1024); if (tail) { diag_log_tail(tail, 160 * 1024, 400); R("%s", tail); free(tail); } }
#undef R
  diag_scrub_setup();
  size_t rep_n; char *rep_s = diag_scrub(rep, o, &rep_n);
  free(rep);
  char dir[1300], name[96], path[1500];
  snprintf(dir, sizeof dir, "%s/Diagnostics", save_dir);
  snprintf(name, sizeof name, "horizon-diagnostics-%s.zip", st);
  snprintf(path, sizeof path, "%s/%s", dir, name);
  bool ok = rep_s && upd_make_dir(dir) == 0;
  ZipW *z = ok ? zw_open(path) : NULL;
  ok = z != NULL;
  long long when = (long long)time(NULL);
  if (ok) {
    zw_add(z, "report.txt", rep_s, rep_n, 1, when);
    char lp[1300]; snprintf(lp, sizeof lp, "%s/horizon-play.log", save_dir);
    uint8_t *lb = NULL; size_t ln = read_whole(lp, &lb, 2u << 20);
    if (ln) { size_t sn; char *ls = diag_scrub((char *)lb, ln, &sn); if (ls) { zw_add(z, "log.txt", ls, sn, 1, when); free(ls); } }
    free(lb);
    size_t rn = 0; uint8_t *ram = qs_ram_ptr(&rn);
    if (ram && rn) zw_add(z, "main-ram.bin", ram, rn, 1, when);   /* (the console's own memory: no host strings) */
    size_t vn = core.get_memory_size ? core.get_memory_size(RETRO_MEMORY_VIDEO_RAM) : 0;
    uint8_t *vram = vn ? core.get_memory_data(RETRO_MEMORY_VIDEO_RAM) : NULL;
    if (vram && vn) zw_add(z, "video-ram.bin", vram, vn, 1, when);
    else if (core.serialize && core.serialize_size) {   /* no direct view of the video memory: the whole snapshot holds it */
      size_t sn = core.serialize_size(); void *sb = sn ? malloc(sn) : NULL;
      if (sb && core.serialize(sb, sn)) { diag_scrub_binary(sb, sn); zw_add(z, "state.bin", sb, sn, 1, when); }
      free(sb);
    }
    uint8_t *prgb = NULL, *png = NULL; int pw = 0, ph = 0;
    if (grab_picture(&prgb, &pw, &ph)) { size_t pn = zw_png_rgb(prgb, pw, ph, &png); if (pn) zw_add(z, "screenshot.png", png, pn, 0, when); free(png); free(prgb); }
    card_write(true);
    for (int c = 1; c <= 2; c++) {
      char cp[1300], en[96]; snprintf(cp, sizeof cp, "%s/duckstation_shared_card_%d.mcd", save_dir, c);
      uint8_t *cb = NULL; size_t cn = read_whole(cp, &cb, 1u << 20);
      if (cn) { snprintf(en, sizeof en, "memory-card-%d.mcd", c); zw_add(z, en, cb, cn, 1, when); }
      free(cb);
    }
    ok = zw_close(z) == 0;
  }
  free(rep_s);
  if (!ok) { remove(path); SDL_Log("diagnostics: cannot write %s", path); menu_file_result(false, tr(T_QR_SAVE_FAILED), tr(T_DG_NOT_WRITTEN), "", ""); return; }
  SDL_Log("diagnostics: %s (%lld KB)", path, (long long)upd_file_size(path) / 1024);
  char l2[200], l3[200] = "";
  snprintf(l2, sizeof l2, "Diagnostics/%s", name);
  if (export_outside(path, false, name, "application/zip")) snprintf(l3, sizeof l3, tr(T_ALSO_IN), "DOCUMENTS/Digimon World Horizon");
#ifdef __ANDROID__
  else snprintf(l3, sizeof l3, tr(T_NOT_COPIED), "DOCUMENTS");
#endif
  menu_file_result(true, tr(T_DG_SAVED), tr(T_DG_SEND), l2, l3);
}


/* the mailbox's words, or NULL when this game has none (an older disc) */
static uint32_t *qs_mailbox(void) {
  size_t n; uint8_t *ram = qs_ram_ptr(&n);
  if (!ram || n < 0x200000) return NULL;
  if (qs_mb_off != (uint32_t)-1) { uint32_t *w = (uint32_t *)(ram + qs_mb_off); if (w[0] == QS_MB_MAGIC) return w; qs_mb_off = (uint32_t)-1; }
  for (uint32_t o = 0x10000; o + 16 <= 0x200000; o += 4) {
    uint32_t *w = (uint32_t *)(ram + o);
    if (w[0] == QS_MB_MAGIC && w[1] <= 2 && w[2] <= 3 && w[3] >= 0x80010000u && w[3] + QS_BLOB_BYTES <= 0x80200000u) { qs_mb_off = o; return w; }
  }
  return NULL;
}
static uint8_t *qs_mb_image(uint32_t *mb) { size_t n; uint8_t *ram = qs_ram_ptr(&n); return ram ? ram + (mb[3] & 0x1FFFFF) : NULL; }

/* (tests) a value written into RAM before every frame: --qs-script hold:ADDR=VALUE (a game state forced), poke: once */
static int qs_hold_n; static unsigned qs_hold_a, qs_hold_v;
static void qs_apply_hold(void) {
  size_t rn; uint8_t *r = qs_hold_n ? qs_ram_ptr(&rn) : NULL;
  if (r && (qs_hold_a & 0x1FFFFF) + qs_hold_n <= rn) memcpy(r + (qs_hold_a & 0x1FFFFF), &qs_hold_v, (size_t)qs_hold_n);
}

/* one console frame, with no buttons and no sound (the request's frames pass unseen) */
static void qs_quiet_frame(void) {
  uint16_t a = pad_bits, b = pad2_bits; bool m = audio_muted;
  pad_bits = pad2_bits = 0; audio_muted = true;
  qs_apply_hold();
  core.run(); core_frames++;
  pad_bits = a; pad2_bits = b; audio_muted = m;
}

/* a request and its answer: true when the game answered within max frames (res: 1 done, 2 not now, 3 failed) */
static bool qs_service(uint32_t *mb, uint32_t req, int max, uint32_t *res) {
  mb[2] = 0; mb[1] = req;
  for (int i = 0; i < max; i++) {
    qs_quiet_frame();
    if (mb[1] == 0) { *res = mb[2]; SDL_Log("quick save: the game answered request %u with %u after %d frames", req, *res, i + 1); return true; }
  }
  mb[1] = 0;
  return false;
}

/* the rolling copy: while the game is played with no menu open, ask now and then (not blocking: the game answers when
 * it can); a "not now" asks again soon, a long silence (a battle) is cancelled and tried later */
static void qs_roll_tick(void) {
  if (!SDL_AtomicGet(&qs_ready) || booting || !game_started) return;
  uint32_t *mb = qs_mailbox();
  if (!mb) return;
  if (menu_open) { if (qs_roll_pending) { mb[1] = 0; qs_roll_pending = false; } return; }
  if (qs_roll_pending) {
    if (mb[1] == 0) {
      qs_roll_pending = false;
      if (mb[2] == 1) { uint8_t *im = qs_mb_image(mb); if (im) { memcpy(qs_last_blob, im, QS_BLOB_BYTES); qs_last_blob_ok = true; SDL_Log("quick save: rolling copy taken"); } qs_roll_wait = 7200; }
      else qs_roll_wait = 120;
    } else if (++qs_roll_since > 300) { mb[1] = 0; qs_roll_pending = false; qs_roll_wait = 600; }
    return;
  }
  if (qs_roll_wait > 0) { qs_roll_wait--; return; }
  mb[2] = 0; mb[1] = 1; qs_roll_pending = true; qs_roll_since = 0;
}

/* the fight the game's room menu starts: --online-arena's, else the arena on the room's map (the lobby block's map;
 * none: the Native Forest, screen 0), else the first. Its fighters' species and stats are only places: the server puts
 * each player's own partner (the TFighter the game sends with its room commands) into them. */
static const uint8_t *lobby_arena(uint8_t *r, size_t rn) {
  if (online_arena_pick >= 0) return online_arenas[online_arena_pick].bytes;
  OnlineMailbox *mb = oq_at(r, rn);
  const OnlineLobby *l = mb ? oq_lobby(mb) : NULL;
  int ok = l && l->magic == OQ_LOBBY_MAGIC;
  int screen = ok && l->map ? l->map - 1 : 0;   /* the room's map (the game's map menu), else the Native Forest */
  for (int i = 0; i < ONLINE_ARENAS; i++) {
    const uint8_t *b = online_arenas[i].bytes;
    if ((b[0] << 8 | b[1]) == screen) return b;
  }
  return online_arenas[0].bytes;
}

/* the online map menu's preview: while the game's map list is open (the lobby block's view: the cursor's screen + 1), the
 * picture DIR/screen-NNN.bmp of --online-previews DIR (tools/online/previews.py makes them from the disc at build time)
 * is drawn in the top right corner, through quick-save thumbnail slot 7 (qs_refresh_menu sets every slot again when the
 * quick-save menu opens). The game itself draws only the names: a picture would not fit its memory. */
static void online_preview_draw(int ww, int wh) {
  if (!online || !online_previews[0] || menu_open) return;
  size_t rn; uint8_t *r = qs_ram_ptr(&rn);
  OnlineMailbox *mb = r ? oq_at(r, rn) : NULL;
  const OnlineLobby *l = mb && oq_header_ok(mb) ? oq_lobby(mb) : NULL;
  int view = l && l->magic == OQ_LOBBY_MAGIC ? l->view : 0;
  if (view <= 0 || view > 256) return;
  if (view - 1 != preview_screen) {
    static uint8_t rgb[256 * 192 * 3];
    char p[1100]; snprintf(p, sizeof p, "%s/screen-%03d.bmp", online_previews, view - 1);
    SDL_Surface *s = SDL_LoadBMP(p), *c = s ? SDL_ConvertSurfaceFormat(s, SDL_PIXELFORMAT_RGB24, 0) : NULL;
    preview_screen = view - 1;
    if (c && c->w <= 256 && c->h <= 192 && !SDL_LockSurface(c)) {
      for (int y = 0; y < c->h; y++) memcpy(rgb + (size_t)y * c->w * 3, (const uint8_t *)c->pixels + (size_t)y * c->pitch, (size_t)c->w * 3);
      SDL_UnlockSurface(c);
      overlay_set_thumb(7, rgb, c->w, c->h);
    } else {
      SDL_Log("online: no map preview %s", p);
      overlay_set_thumb(7, NULL, 0, 0);
    }
    SDL_FreeSurface(c); SDL_FreeSurface(s);
  }
  if (!overlay_has_thumb(7)) return;
  float bw = ww * 0.3f, bh = bw * 0.75f, cx = ww - bw / 2 - ww * 0.03f, cy = wh * 0.05f + bh / 2;
  overlay_quad(I_WHITE, cx, cy, bw + 6, bh + 6, 0, 0.7f);   /* a dark frame */
  overlay_thumb(7, cx, cy, bw, bh, 1, 1);
}

#ifdef HORIZON_IOS
/* the speed, in the log every 600 frames: the interpreter's cost on this device (a frame has 16.7 ms), to choose the
 * CPU option (options.txt in Documents overrides it with no new build) */
static void speed_note(Uint64 spent) {
  static Uint64 sum, worst; static Uint32 since; static int n;
  sum += spent; if (spent > worst) worst = spent;
  if (!since) since = SDL_GetTicks();
  if (++n < 600) return;
  Uint32 now = SDL_GetTicks(); double ms = 1000.0 / SDL_GetPerformanceFrequency();
  const char *cpu = get_option("swanstation_CPU_Overclock");
  SDL_Log("speed: %.1f fps, core %.1f ms a frame (worst %.1f), screen %.1f ms a draw (%d), CPU %s%%, scale %s",
          n * 1000.0 / (now - since ? now - since : 1), sum * ms / n, worst * ms,
          shown_n ? shown_sum * ms / shown_n : 0.0, shown_n, cpu ? cpu : "?", scale_text);
  sum = worst = shown_sum = 0; n = shown_n = 0; since = now;
}
#endif

static uint16_t apply_turbo(uint16_t raw) {
  static int turbo_hold[16];
  uint16_t tb = raw & overlay_turbo_mask;
  if (!tb) {
    memset(turbo_hold, 0, sizeof turbo_hold);
    overlay_turbo_fired = 0;
    return raw;
  }
  int p = overlay_turbo_frames > 0 ? overlay_turbo_frames : 3;
  uint16_t out = (uint16_t)(raw & ~tb);
  uint16_t fired = 0;
  for (int i = 0; i < 16; i++) {
    uint16_t bit = (uint16_t)(1u << i);
    if (tb & bit) {
      if ((turbo_hold[i] / p) % 2 == 0) { out |= bit; fired |= bit; }
      turbo_hold[i]++;
    } else {
      turbo_hold[i] = 0;
    }
  }
  overlay_turbo_fired = fired;
  return out;
}

static void core_step(void) {
#ifdef HORIZON_IOS
  Uint64 began = SDL_GetPerformanceCounter();
  qs_apply_hold(); core.run(); core_frames++; speed_note(SDL_GetPerformanceCounter() - began); qs_roll_tick();
#else
  qs_apply_hold(); core.run(); core_frames++; qs_roll_tick();
#endif
  if (sh_running()) {
    size_t rn; uint8_t *r = qs_ram_ptr(&rn);
    sh_tick(r, rn, menu_open || qs_roll_pending || booting || online_in_fight());
  }
  if (online) {
    size_t rn; uint8_t *r = qs_ram_ptr(&rn);
    on_frame(online, r, rn);
    on_lobby(online, r, rn, lobby_arena(r, rn));
  }
}

/* the snapshot back in the machine, the memory card left as it is now */
static bool qs_restore(const void *buf, size_t n) {
  uint8_t *data = core.get_memory_data(RETRO_MEMORY_SAVE_RAM);
  size_t cn = core.get_memory_size(RETRO_MEMORY_SAVE_RAM);
  uint8_t *card = data && cn ? malloc(cn) : NULL;
  if (card) memcpy(card, data, cn);
  bool ok = core.unserialize(buf, n);
  data = core.get_memory_data(RETRO_MEMORY_SAVE_RAM);
  if (card && data) memcpy(data, card, cn);
  free(card);
  if (audio_dev) SDL_ClearQueuedAudio(audio_dev);
  return ok;
}

static int qs_do_save(int slot) {
  if (!qs_allowed()) return QR_SAVE_FAILED;
  if (!SDL_AtomicGet(&qs_ready) || !qs_disc[0]) return SDL_AtomicGet(&qs_ready) ? QR_SAVE_FAILED : QR_BUSY;
  static uint8_t rgb[QS_THUMB_MAX_W * QS_THUMB_MAX_H * 3];
  int tw = 0, th = 0;
  if (!qs_capture(rgb, &tw, &th)) return QR_SAVE_FAILED;
  size_t n = core.serialize_size();
  void *buf = n ? malloc(n) : NULL;
  if (!buf || !core.serialize(buf, n)) { free(buf); SDL_Log("quick save: no snapshot"); return QR_SAVE_FAILED; }
  /* the game's own copy: a fresh one if it is standing still, else the last one taken then. The snapshot comes first: asking
   * runs a few frames, and the slot keeps the moment it was saved at */
  const uint8_t *blob = NULL; const char *src = "none";
  uint32_t *mb = qs_mailbox(), res = 0;
  static uint8_t fresh[QS_BLOB_BYTES];
  if (mb && qs_service(mb, 1, 150, &res) && res == 1) {
    uint8_t *im = qs_mb_image(mb);
    if (im) { memcpy(fresh, im, QS_BLOB_BYTES); blob = fresh; src = "fresh"; }
    if (!qs_restore(buf, n)) { free(buf); return QR_SAVE_FAILED; }
  } else if (mb) {
    if (!qs_restore(buf, n)) { free(buf); return QR_SAVE_FAILED; }
  }
  if (!blob && qs_last_blob_ok) { blob = qs_last_blob; src = "last stable"; }
  char cid[64]; qs_core_id(cid, sizeof cid);
  int rc = qs_write(slot, (long long)time(NULL), qs_disc, cid, HORIZON_VERSION, rgb, (uint32_t)tw, (uint32_t)th, buf, n, blob, blob ? QS_BLOB_BYTES : 0);
  free(buf);
  qs_roll_pending = false;
  SDL_Log("quick save: slot %d, %u KB, game copy: %s, %s", slot + 1, (unsigned)(n / 1024), src, rc == QS_OK ? "written" : "NOT written");
  return rc == QS_OK ? QR_SAVED : QR_SAVE_FAILED;
}

static int qs_do_load(int slot) {
  QsInfo in;
  if (!qs_allowed()) return QR_LOAD_FAILED;
  if (qs_info(slot, &in) != QS_OK) return QR_LOAD_FAILED;
  if (!SDL_AtomicGet(&qs_ready)) return QR_BUSY;
  char cid[64]; qs_core_id(cid, sizeof cid);
  if (!qs_same_build(&in, qs_disc, cid)) {
    /* another version: the snapshot cannot be used, the game's own copy is loaded as best this version can */
    void *blob = NULL; size_t bn = 0;
    uint32_t *mb = qs_mailbox(), res = 0;
    SDL_Log("quick save: slot %d is from another version: made on disc %.12s core %s, now disc %.12s core %s", slot + 1, in.disc, in.core, qs_disc, cid);
    SDL_Log("quick save: slot %d is from another version%s", slot + 1, in.compat_size ? "" : ", with no game copy");
    if (!in.compat_size || !mb || qs_read_compat(slot, &blob, &bn) != QS_OK) return QR_OLD;
    uint8_t *im = qs_mb_image(mb);
    if (!im || bn != QS_BLOB_BYTES) { free(blob); return QR_LOAD_FAILED; }
    memcpy(im, blob, bn); free(blob);
    bool got = qs_service(mb, 2, 150, &res);
    if (audio_dev) SDL_ClearQueuedAudio(audio_dev);
    SDL_Log("quick save: slot %d through the game copy: %s", slot + 1, !got ? "not now" : res == 1 ? "loading" : res == 2 ? "not now" : "FAILED");
    return !got || res == 2 ? QR_NOT_NOW : res == 1 ? QR_LOADED : QR_LOAD_FAILED;
  }
  void *buf = NULL; size_t n = 0;
  if (qs_read_state(slot, &buf, &n) != QS_OK) return QR_LOAD_FAILED;
  bool ok = qs_restore(buf, n);
  free(buf);
  if (ok) online_mailbox_reset();
  qs_roll_pending = false;
  SDL_Log("quick save: slot %d %s", slot + 1, ok ? "loaded" : "FAILED to load");
  return ok ? QR_LOADED : QR_LOAD_FAILED;
}

static void qs_ram_dump(const char *path) {
  uint8_t *ram = core.get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
  size_t n = core.get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
  FILE *f = ram && n ? fopen(path, "wb") : NULL;   /* (tests) */
  if (f) { fwrite(ram, 1, n, f); fclose(f); SDL_Log("ram dump: %zu bytes to %s", n, path); }
  else SDL_Log("ram dump: failed");
}

/* --qs-script: the actions of the menu, and a RAM dump and a screenshot, at chosen frames (tests) */
static void qs_script_tick(int frame) {
  static int last = -1;
  if (!qs_script || frame == last) return;
  last = frame;
  const char *p = qs_script;
  while (*p) {
    int f, n = 0; char op[16], arg[1100];
    if (sscanf(p, "%d:%15[a-z]:%1099[^,]%n", &f, op, arg, &n) != 3) break;
    p += n; if (*p == ',') p++;
    if (f != frame) continue;
    int slot = atoi(arg) - 1;
    if (!strcmp(op, "save")) SDL_Log("script: save %d -> %d", slot + 1, qs_do_save(slot));
    else if (!strcmp(op, "load")) SDL_Log("script: load %d -> %d", slot + 1, qs_do_load(slot));
    else if (!strcmp(op, "delete")) SDL_Log("script: delete %d -> %d", slot + 1, qs_delete(slot));
    else if (!strcmp(op, "dump")) qs_ram_dump(arg);
    else if (!strcmp(op, "poke") || !strcmp(op, "hold")) {   /* ADDR=VALUE: 2 digits a byte, 4 a half word, 8 a word; hold: again before every frame */
      unsigned a, v; char vs[16];
      if (sscanf(arg, "%x=%15s", &a, vs) == 2 && sscanf(vs, "%x", &v) == 1) {
        qs_hold_n = (int)strlen(vs) <= 2 ? 1 : (int)strlen(vs) <= 4 ? 2 : 4; qs_hold_a = a; qs_hold_v = v;
        qs_apply_hold();
        if (op[0] == 'p') qs_hold_n = 0;
      } else qs_hold_n = 0;
    }
    else if (!strcmp(op, "mailbox")) { uint32_t *mb = qs_mailbox(); SDL_Log("script: mailbox %s at %08x save image %08x, rolling copy %s, words %u %u, pending %d wait %u since %u", mb ? "found" : "NOT found", mb ? 0x80000000u + qs_mb_off : 0, mb ? mb[3] : 0, qs_last_blob_ok ? "yes" : "no", mb ? mb[1] : 0, mb ? mb[2] : 0, qs_roll_pending, qs_roll_wait, qs_roll_since); }
    else if (!strcmp(op, "stream")) SDL_Log("script: stream %s -> %s", arg, sh_request("script", "tester", arg, 0));   /* an effect by its id */
    else if (!strcmp(op, "shot")) snprintf(qs_shot, sizeof qs_shot, "%s", arg);
    else if (!strcmp(op, "until") && online) {   /* members=N, phase=N (ON_), results=N or code: waits (60 s at most) */
      char key[16] = ""; int want = 0; sscanf(arg, "%15[a-z]=%d", key, &want);
      Uint32 t0 = SDL_GetTicks(); OnStatus st;
      for (;;) {
        on_status(online, &st);
        int have = !strcmp(key, "members") ? st.members : !strcmp(key, "phase") ? st.phase : !strcmp(key, "results") ? st.results : -1;
        if (!strcmp(key, "code") ? st.code[0] != 0 : have >= want) break;
        if (SDL_GetTicks() - t0 > 60000) { SDL_Log("script: until %s: not reached", arg); break; }
        SDL_Delay(20);
      }
      SDL_Log("script: until %s after %u ms", arg, SDL_GetTicks() - t0);
    }
    else if (!strcmp(op, "sleep")) SDL_Delay((Uint32)atoi(arg));   /* (tests: lets another player's script go on) */
  }
}

#ifdef HORIZON_UPDATER
static char update_test_url[160];   /* --update-test-url URL (tests): the files come from a server like http://127.0.0.1:8000 */
static char update_disc[1100];      /* the disc the program runs (its .cue) */

/* where the update's files come from, and the release found (src.tag, empty when none is newer) */
static void update_source(UpdSource *src) {
  memset(src, 0, sizeof *src);
  if (update_test_url[0]) { snprintf(src->base, sizeof src->base, "%s", update_test_url); snprintf(src->repository, sizeof src->repository, "test/test"); }
  else if (update_test_dir[0]) snprintf(src->folder, sizeof src->folder, "%s", update_test_dir);
#ifdef HORIZON_REPOSITORY
  else snprintf(src->repository, sizeof src->repository, "%s", HORIZON_REPOSITORY);
#endif
  if (!new_version_found(src->tag, sizeof src->tag)) src->tag[0] = 0;
}

/* AUTO UPDATE: with a newer release found, the update downloads in the background (update_desktop.c); a newer one
 * than the plan's starts again. Called from the game loop now and then; a failed download is tried again later. */
static void bg_poll(bool started) {
  static Uint32 retry_at; static int last_state = -1;
  if (!started || updated_unloaded || !update_disc[0]) return;
  UpdStatus ust; upd_job_status(&ust);
  if (ust.state != UJ_IDLE) return;   /* an update is under way: it does its own downloading */
  UpdBgStatus st; upd_bg_status(&st);
  if (st.state != last_state) { last_state = st.state; SDL_Log("update: background state %d, %lld of %lld bytes, %d requests", st.state, st.done, st.total, st.requests); }
  if (!settings_autoupdate) { if (st.state == UB_RUNNING) upd_bg_stop(); return; }
  UpdSource src; update_source(&src);
  if (!src.tag[0]) return;
  bool same = !strcmp(src.tag, st.tag);
  if (same && (st.state == UB_RUNNING || st.state == UB_READY)) return;
  Uint32 now = SDL_GetTicks();
  if (same && st.state == UB_FAILED && now - retry_at < (Uint32)(check_every < 1800 ? check_every : 1800) * 1000u) return;
  retry_at = now;
  if (upd_bg_start(&src, update_disc, UPDATE_PLATFORM) == 0) SDL_Log("update: background download of %s starts", src.tag);
}
#endif

/* the background download's state for the menu (READY, the percent): started it here (desktop) or by BackgroundUpdate (Java) */
static void bg_ui(bool started) {
#ifdef HORIZON_UPDATER
  bg_poll(started); UpdBgStatus bs; upd_bg_status(&bs);
  menu_set_update_state(bs.state == UB_READY, bs.state == UB_RUNNING && bs.total > 0 ? (int)(bs.done * 100 / bs.total) : -1);
#elif defined(__ANDROID__)
  (void)started; bool ready; int percent;
  android_bg_state(&ready, &percent);
  menu_set_update_state(ready, percent);
#else
  (void)started;
#endif
}

/* --newver-selftest DIR SECONDS CHECK_EVERY: runs the popup logic as the main loop does for SECONDS, printing each popup;
 * a test rewrites DIR/horizon-update.txt meanwhile, to show a later check pops the screen again */
static int newver_selftest(const char *dir, int seconds, int every) {
  snprintf(update_test_dir, sizeof update_test_dir, "%s", dir); check_every = every; test_manifest_check();
  Newver nv = {{0}}; Uint32 t0 = SDL_GetTicks(); char tag[40];
  while (SDL_GetTicks() - t0 < (Uint32)seconds * 1000u) {
    if (newver_poll(&nv, SDL_GetTicks(), true, true, tag, sizeof tag)) { printf("popup %s\n", tag); fflush(stdout); }
    SDL_Delay(50);
  }
  return 0;
}

/* --audio-selftest: the volume's scaling, exactly (tools/player/test_settings_pack.py) */
static int audio_selftest(void) {
  int16_t in[8] = {0, 1000, -1000, 32767, -32768, 12345, -12345, 1}, out[8];
  int fail = 0;
  static const int levels[] = {0, 25, 50, 75, 100};
  for (size_t k = 0; k < sizeof levels / sizeof *levels; k++) {
    audio_scale(out, in, 8, levels[k]);
    for (int i = 0; i < 8; i++) {
      int want = levels[k] >= 100 ? in[i] : (in[i] * levels[k]) / 100;
      if (out[i] != want) { printf("FAIL level %d sample %d: %d, wanted %d\n", levels[k], i, out[i], want); fail++; }
    }
    printf("level %d: %d %d %d %d\n", levels[k], out[1], out[2], out[3], out[4]);
  }
  printf(fail ? "audio-selftest: FAILED\n" : "audio-selftest: all ok\n");
  return fail != 0;
}

int main(int argc, char **argv) {
  saved_argv = argv;
  if (argc == 2 && !strcmp(argv[1], "--audio-selftest")) return audio_selftest();
  if (argc == 2 && !strcmp(argv[1], "--diag-selftest")) return diag_selftest();
  if (argc == 2 && !strcmp(argv[1], "--lang-selftest")) return lang_selftest();
  if (argc == 3 && !strcmp(argv[1], "--quicksave-selftest")) return qs_selftest(argv[2]);
  if (argc == 4 && !strcmp(argv[1], "--unpack")) return unpack_setup(argv[2], argv[3]);
#ifdef HORIZON_UPDATER
  /* the updater's tests, no network and no window (tools/player/test_update.sh) */
  if (argc == 6 && !strcmp(argv[1], "--update-selftest")) return upd_selftest(argv[2], argv[3], argv[4], argv[5]);
  if (argc == 5 && !strcmp(argv[1], "--update-selftest-commit")) return upd_selftest_commit(argv[2], argv[3], argv[4]);
#ifdef HORIZON_UPDATER
  if (argc == 5 && !strcmp(argv[1], "--newver-selftest")) return newver_selftest(argv[2], atoi(argv[3]), atoi(argv[4]));
#endif
  if (argc == 3 && !strcmp(argv[1], "--update-cleanup-selftest")) { upd_cleanup_old(argv[2]); return 0; }
  if (argc == 6 && !strcmp(argv[1], "--update-swap-selftest")) return upd_swap_selftest(argv[2], argv[3], argv[4], argv[5]);
#endif
  const char *disc = NULL, *core_path = NULL, *sys = NULL, *saves = NULL;
  bool windowed = true, no_disc = false; int scale = 0, force_w = 0, force_h = 0;
  for (int i = 1; i < argc; i++) {
    if (!strcmp(argv[i], "--windowed")) windowed = true;                  /* (the default: a window) */
    else if (!strcmp(argv[i], "--fullscreen")) windowed = false;
    else if (!strcmp(argv[i], "--window") && i + 1 < argc) {   /* --window WxH: a window of that size (tests) */
      if (sscanf(argv[++i], "%dx%d", &force_w, &force_h) != 2) force_w = force_h = 0;
    }
    else if (!strcmp(argv[i], "--no-disc")) no_disc = true;               /* the BIOS alone (a smoke test) */
    else if (!strcmp(argv[i], "--edit-layout")) force_edit = true;
    else if (!strcmp(argv[i], "--touch")) force_touch = true;            /* the touch pad from the start */
    else if (!strcmp(argv[i], "--ask-card")) ask_card = true;           /* (tests) the new install's card question */
    else if (!strcmp(argv[i], "--new-version") && i + 1 < argc)   /* (tests) */
      snprintf(test_new_version, sizeof test_new_version, "%s", argv[++i]);
#ifdef HORIZON_UPDATER
    else if (!strcmp(argv[i], "--update-test") && i + 1 < argc) {   /* (tests) update from a folder, stop when staged */
      snprintf(update_test_dir, sizeof update_test_dir, "%s", argv[++i]);
      test_manifest_check();
    }
    else if (!strcmp(argv[i], "--update-test-url") && i + 1 < argc) snprintf(update_test_url, sizeof update_test_url, "%s", argv[++i]);   /* (tests) with --update-test: the files come from this server */
    else if (!strcmp(argv[i], "--update-test-slow") && i + 1 < argc) upd_test_delay_ms = atoi(argv[++i]);   /* (tests) */
#endif
    else if (!strcmp(argv[i], "--check-every") && i + 1 < argc) check_every = atoi(argv[++i]) > 0 ? atoi(argv[i]) : 21600;   /* (tests) */
    else if (!strcmp(argv[i], "--suspend-at") && i + 1 < argc) suspend_at = atoi(argv[++i]);   /* (tests) */
    else if (!strcmp(argv[i], "--no-fast-start")) fast_start = false;     /* the start at the console's own pace */
    else if (!strcmp(argv[i], "--scale") && i + 1 < argc) scale = atoi(argv[++i]);
    else if (!strcmp(argv[i], "--core") && i + 1 < argc) core_path = argv[++i];
    else if (!strcmp(argv[i], "--system") && i + 1 < argc) sys = argv[++i];
    else if (!strcmp(argv[i], "--saves") && i + 1 < argc) saves = argv[++i];
    else if (!strcmp(argv[i], "--stream") && i + 1 < argc) stream_port = atoi(argv[++i]);
    else if (!strcmp(argv[i], "--online") && i + 1 < argc) online_option("online", argv[++i]);
    else if (!strcmp(argv[i], "--online-room") && i + 1 < argc) online_option("online_room", argv[++i]);
    else if (!strcmp(argv[i], "--online-ca") && i + 1 < argc) online_option("online_ca", argv[++i]);
    else if (!strcmp(argv[i], "--online-arena") && i + 1 < argc) online_option("online_arena", argv[++i]);
    else if (!strcmp(argv[i], "--online-previews") && i + 1 < argc) online_option("online_previews", argv[++i]);
    else if (!strcmp(argv[i], "--screenshot") && i + 1 < argc) screenshot_path = argv[++i];
    else if (!strcmp(argv[i], "--frames") && i + 1 < argc) run_frames = atoi(argv[++i]);
    else if (!strcmp(argv[i], "--press") && i + 1 < argc) press_script = argv[++i];
    else if (!strcmp(argv[i], "--synth-slow") && i + 1 < argc) { int u = -1; if (sscanf(argv[++i], "%d:%d", &ar_test_ms_per_scale, &u) >= 1 && u > 0) ar_test_slow_until = u; }   /* (tests) MS[:UNTIL_FRAME] */
    else if (!strcmp(argv[i], "--ar-wait") && i + 1 < argc) ar_up_wait_ms = ar_up_wait_base = (Uint32)atoi(argv[++i]);   /* (tests) the clean stretch before a step up */
    else if (!strcmp(argv[i], "--pace-test")) ar_test_pace = 1;   /* (tests) a --frames run keeps the console's pace */
    else if (!strcmp(argv[i], "--scale-at") && i + 1 < argc) { if (sscanf(argv[++i], "%d:%d", &test_scale_at, &test_scale_to) != 2) test_scale_at = -1; }   /* (tests) */
    else if (!strcmp(argv[i], "--focus-test") && i + 1 < argc) { if (sscanf(argv[++i], "%d:%d", &test_focus_lost_ms, &test_focus_gained_ms) < 1) test_focus_lost_ms = -1; }   /* (tests) */
    else if (!strcmp(argv[i], "--shot-ppm") && i + 1 < argc) shot_ppm = argv[++i];   /* (tests) */
    else if (!strcmp(argv[i], "--pause-shot") && i + 1 < argc) pause_shot = argv[++i];   /* (tests) */
    else if (!strcmp(argv[i], "--speed") && i + 1 < argc) test_speed = atoi(argv[++i]);          /* (tests) */
    else if (!strcmp(argv[i], "--qs-script") && i + 1 < argc) qs_script = argv[++i];        /* (tests) */
    else if (!strcmp(argv[i], "--qs-disc-id") && i + 1 < argc) qs_disc_override = argv[++i];   /* (tests) */
    else if (!strcmp(argv[i], "--set") && i + 1 < argc) {   /* --set KEY=VALUE: override a core option */
      char *kv = argv[++i], *eq = strchr(kv, '='); if (eq) { *eq = 0; set_option(kv, eq + 1); }
    }
#ifndef _WIN32
    /* --embedded FILE OFFSET SIZE: the cue's track lies inside FILE (the APK) at OFFSET */
    else if (!strcmp(argv[i], "--embedded") && i + 3 < argc) {
      embedded_file = argv[++i]; embedded_at = strtoll(argv[++i], NULL, 10); embedded_size = strtoll(argv[++i], NULL, 10);
    }
#endif
    else disc = argv[i];
  }
#ifndef _WIN32
  if (embedded_file && disc) {   /* the cue names its track "embedded.bin", beside it */
    const char *slash = strrchr(disc, '/');
    snprintf(embedded_track, sizeof embedded_track, "%.*s/embedded.bin", slash ? (int)(slash - disc) : 1, slash ? disc : ".");
    SDL_Log("embedded disc: %s at %lld, %lld bytes, as %s", embedded_file, (long long)embedded_at,
            (long long)embedded_size, embedded_track);
  }
#endif

  SDL_SetHint(SDL_HINT_ANDROID_TRAP_BACK_BUTTON, "1");   /* a pad's B must not close the game */
  SDL_SetHint(SDL_HINT_ORIENTATIONS, "LandscapeLeft LandscapeRight Portrait");   /* turned upright: the picture on top, the controls below */
  SDL_SetHint(SDL_HINT_ACCELEROMETER_AS_JOYSTICK, "0");   /* a phone's tilt would move the menu and the game */
  SDL_SetHint(SDL_HINT_GAMECONTROLLER_USE_BUTTON_LABELS, "0");   /* buttons by position: the bottom one is Cross on a Nintendo-layout pad too */
  if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_GAMECONTROLLER) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 1; }
  char *base = SDL_GetBasePath();
  char here[1024]; snprintf(here, sizeof here, "%s", base ? base : "./"); SDL_free(base);


  char core_default[1200];
#if defined(_WIN32)
  snprintf(core_default, sizeof core_default, "%sswanstation_libretro.dll", here);
#elif defined(HORIZON_IOS)
  snprintf(core_default, sizeof core_default, "%sFrameworks/swanstation_libretro.dylib", here);   /* (a signed app keeps its libraries there) */
#elif defined(__APPLE__)
  snprintf(core_default, sizeof core_default, "%sswanstation_libretro.dylib", here);
#elif defined(__ANDROID__)
  snprintf(core_default, sizeof core_default, "libswanstation_libretro_android.so");
#else
  snprintf(core_default, sizeof core_default, "%sswanstation_libretro.so", here);
#endif
  if (!core_path) core_path = core_default;
  if (sys) snprintf(system_dir, sizeof system_dir, "%s", sys);
  else snprintf(system_dir, sizeof system_dir, "%ssystem", here);
  if (saves) snprintf(save_dir, sizeof save_dir, "%s", saves);
#ifdef HORIZON_IOS
  /* the app's Documents folder: the Files app shows it (UIFileSharingEnabled), so the memory card can be copied out and in */
  else if (getenv("HOME")) snprintf(save_dir, sizeof save_dir, "%s/Documents", getenv("HOME"));
#endif
  else { char *p = SDL_GetPrefPath("Horizon", "Horizon"); snprintf(save_dir, sizeof save_dir, "%s", p ? p : here); SDL_free(p); }
  size_t sl = strlen(save_dir); if (sl && (save_dir[sl - 1] == '/' || save_dir[sl - 1] == '\\')) save_dir[sl - 1] = 0;
  { char lp[1300]; snprintf(lp, sizeof lp, "%s/horizon-play.log", save_dir); log_file = open_utf8(lp, "w"); }
  { /* options.txt in the save folder: KEY=VALUE lines that override core options (troubleshooting) */
    char op[1300]; snprintf(op, sizeof op, "%s/options.txt", save_dir);
    FILE *f = open_utf8(op, "r"); char line[512];
    while (f && fgets(line, sizeof line, f)) {
      line[strcspn(line, "\r\n")] = 0;
      char *eq = strchr(line, '=');
      if (eq && line[0] != '#') {
        *eq = 0;
        if (!strcmp(line, "stream")) { if (!stream_port) stream_port = atoi(eq + 1); }
        else if (!strcmp(line, "turbo_frames")) { int tf = atoi(eq + 1); if (tf >= 1 && tf <= 30) overlay_turbo_frames = tf; }
        else if (!strncmp(line, "online", 6)) { if (strcmp(line, "online") || !online_url[0]) online_option(line, eq + 1); }   /* (--online wins) */
        else set_option(SDL_strdup(line), SDL_strdup(eq + 1));
      }
    }
    if (f) fclose(f);
  }
  SDL_LogGetOutputFunction(&sdl_default_log, &sdl_default_log_data);
  diag_init();
  SDL_LogSetOutputFunction(host_log, NULL);

  /* the disc: the one given (and remembered), else the one played last time */
  static char last_disc[2048];
  char last_file[1200]; snprintf(last_file, sizeof last_file, "%s/last-disc.txt", save_dir);
  /* (SDL_RWops: UTF-8 paths on Windows too) */
  if (disc) {
    SDL_RWops *f = SDL_RWFromFile(last_file, "wb"); if (f) { SDL_RWwrite(f, disc, 1, strlen(disc)); SDL_RWclose(f); }
  } else if (!no_disc) {
    /* a disc put inside the app (tools/patcher/mac_app.py, linux_run.py) or beside the program: play it first */
    static char beside[1300]; snprintf(beside, sizeof beside, "%s%s.cue", here, SETUP_NAME);
    SDL_RWops *b = SDL_RWFromFile(beside, "rb");
    if (b) { SDL_RWclose(b); disc = beside; SDL_Log("disc beside the program: %s", beside); }
#ifdef HORIZON_IOS
    /* no disc inside the app: the one the player copied into the app's folder with the Files app (or Finder, or
     * AirDrop to this app): "Digimon World Horizon.cue" and ".bin" side by side */
    static char shared[1400]; snprintf(shared, sizeof shared, "%s/%s.cue", save_dir, SETUP_NAME);
    if (!disc) { SDL_RWops *b2 = SDL_RWFromFile(shared, "rb"); if (b2) { SDL_RWclose(b2); disc = shared; SDL_Log("disc in the app's folder: %s", shared); } }
#endif
    SDL_RWops *f = disc ? NULL : SDL_RWFromFile(last_file, "rb");
    if (f) {
      size_t n = SDL_RWread(f, last_disc, 1, sizeof last_disc - 1); SDL_RWclose(f); last_disc[n] = 0;
      SDL_RWops *t = n ? SDL_RWFromFile(last_disc, "rb") : NULL;
      if (t) { SDL_RWclose(t); disc = last_disc; }
    }
    if (!disc) {
      fail(tr(MB_TITLE), tr(MB_NO_DISC));
      return 2;
    }
  }

  /* a resizable window (F11 or Alt+Enter: full screen), or the whole screen with --fullscreen; the cursor stays */
  SDL_DisplayMode dm = {0, 1440, 1080, 0, NULL}; int disp_h = 1080;
  if (SDL_GetDesktopDisplayMode(0, &dm) == 0) disp_h = dm.h < dm.w ? dm.h : dm.w;   /* a phone may report portrait */
#ifdef HORIZON_GLES
  SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
  SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
  SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
#else
  SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
  SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
  SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
#ifdef __APPLE__
  SDL_GL_SetAttribute(SDL_GL_CONTEXT_FLAGS, SDL_GL_CONTEXT_FORWARD_COMPATIBLE_FLAG);
#endif
#endif
  SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
  settings_load();
  if (test_speed == 1 || test_speed == 2 || test_speed == 4) menu_speed = test_speed;
  { /* the wide picture: the menu's shape (AUTO: this screen's, or the window asked for), unless options.txt or --set
     * gives the core's options themselves */
    int sw = dm.w, sh = dm.h;
#ifndef HORIZON_PHONE
    if (force_w > 0 && force_h > 0) { sw = force_w; sh = force_h; }
#endif
    wide_width = wide_width_for(settings_wide, sw, sh);
    if (settings_wide == WIDE_AUTO) {
      if (settings_auto_width >= 0) wide_width = settings_auto_width;
      else { settings_auto_width = wide_width; settings_save(); }
    }
    const char *on = get_option("swanstation_GPU_HorizonWide"), *width = get_option("swanstation_GPU_HorizonWideWidth");
    if (!on) set_option("swanstation_GPU_HorizonWide", wide_width ? "true" : "false");
    else if (strcmp(on, "true")) wide_width = 0;
    else if (width) wide_width = atoi(width);
    else if (!wide_width) wide_width = 426;
    snprintf(wide_text, sizeof wide_text, "%d", wide_width);
    if (!width && wide_width) set_option("swanstation_GPU_HorizonWideWidth", wide_text);
    menu_set_wide(settings_wide); started_wide = settings_wide;
    menu_auto_update = settings_autoupdate;
    SDL_Log("picture: %s, %s", wide_names[settings_wide], wide_width ? wide_text : "4:3");
  }
  int win_h = disp_h * 3 / 4, win_w = wide_width ? win_h * wide_width / 240 : win_h * 4 / 3;
  Uint32 flags = SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI;
#ifdef HORIZON_PHONE
  flags = SDL_WINDOW_OPENGL | SDL_WINDOW_FULLSCREEN | SDL_WINDOW_ALLOW_HIGHDPI;   /* the whole screen, landscape */
  win_w = dm.w > dm.h ? dm.w : dm.h; win_h = dm.w > dm.h ? dm.h : dm.w;
#else
  if (!windowed) flags |= SDL_WINDOW_FULLSCREEN_DESKTOP;
  if (force_w > 0 && force_h > 0) { win_w = force_w; win_h = force_h; }
#endif
  window = SDL_CreateWindow("Digimon World: Horizon", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED, win_w, win_h, flags);
  if (!window) { fail(tr(MB_TITLE), SDL_GetError()); return 1; }
  glctx = SDL_GL_CreateContext(window);
  if (!glctx || !load_gl()) { SDL_Log("no OpenGL context: %s", SDL_GetError()); fail(tr(MB_TITLE), tr(MB_NO_GL)); return 1; }
#ifdef HORIZON_IOS
  screen_find();
#endif
  if (!overlay_init()) SDL_Log("no touch pad: its drawing could not be set up");
  SDL_GL_SetSwapInterval(1);
  { typedef const GLubyte *(APIENTRY *p_GetString)(GLenum); p_GetString gs = (p_GetString)SDL_GL_GetProcAddress("glGetString");
    if (gs) {
      snprintf(gl_info, sizeof gl_info, "%s / %s / %s", (const char *)gs(GL_VENDOR), (const char *)gs(GL_RENDERER), (const char *)gs(GL_VERSION));
      SDL_Log("OpenGL: %s / %s", (const char *)gs(GL_VERSION), (const char *)gs(GL_RENDERER));
    } }

  /* fixed settings: the reason this program exists */
#ifdef HORIZON_PHONE
  /* phone and handheld GPUs: 4x is too much for some while the game loads (a handheld tested drops to 41 fps there,
   * 3x keeps 59), so a sharper picture is only the menu's choice */
  const int max_scale = 3;
#else
  const int max_scale = 8;
#endif
  int scale_cap = 8;   /* the wide picture's video memory is 1024 x 1024 times the scale: what the GPU can hold */
  if (wide_width) {
    typedef void (APIENTRY *p_GetIntegerv)(GLenum, GLint *);
    p_GetIntegerv gi = (p_GetIntegerv)SDL_GL_GetProcAddress("glGetIntegerv");
    GLint max_tex = 0; if (gi) gi(GL_MAX_TEXTURE_SIZE, &max_tex);
    if (max_tex >= 1024) scale_cap = max_tex / 1024;
    SDL_Log("picture: largest texture %d, scale up to %d", (int)max_tex, scale_cap);
  }
  if (!scale) scale = settings_scale;   /* the menu's choice */
  if (!scale) { scale = (disp_h + 239) / 240; if (scale < 2) scale = 2; if (scale > max_scale) scale = max_scale; }
  if (scale > scale_cap) scale = scale_cap;
  snprintf(scale_text, sizeof scale_text, "%d", scale);
  static const char *fixed[][2] = {
    {"swanstation_BIOS_PathNTSCU", "openbios.bin"}, {"swanstation_BIOS_PathNTSCJ", "openbios.bin"},
    {"swanstation_BIOS_PathPAL", "openbios.bin"}, {"swanstation_BIOS_PatchFastBoot", "false"},
    {"swanstation_Console_Enable8MBRAM", "true"}, {"swanstation_CPU_Overclock", "250"},
    {"swanstation_GPU_Renderer", "OpenGL"}, {"swanstation_GPU_TrueColor", "false"},
    {"swanstation_MemoryCards_Card1Type", "Libretro"}, {"swanstation_MemoryCards_Card2Type", "None"},
    {"swanstation_Display_AspectRatio", "4:3"},
#ifdef HORIZON_IOS
    /* iOS lets a program run no code it wrote itself (no JIT): the core's cached interpreter, with no fast memory */
    {"swanstation_CPU_ExecutionMode", "CachedInterpreter"}, {"swanstation_CPU_FastmemMode", "Disabled"},
#endif
    /* the CD at its fastest, 20x reads and instant seeks: the shortest loads (the core keeps music and movie sound at 1x) */
    {"swanstation_CDROM_ReadSpeedup", "10"}, {"swanstation_CDROM_SeekSpeedup", "0"},
  };
  /* a second memory card in the saves folder is the second player's (the two-player card battle asks for it in slot
   * 2): the core reads it by that name, and the second controller connected becomes the second player's */
  { char c2[1300]; snprintf(c2, sizeof c2, "%s/duckstation_shared_card_2.mcd", save_dir);
    FILE *f = open_utf8(c2, "rb"); if (f) { fclose(f); two_players = true; } }
  if (two_players) { set_option("swanstation_MemoryCards_Card2Type", "Shared"); controls_two_players(); SDL_Log("two players: a second memory card"); }
  /* PGXP and the texture filter from settings.txt (options.txt, read before, wins) */
  if (!get_option("swanstation_GPU_PGXPEnable")) set_option("swanstation_GPU_PGXPEnable", menu_pgxp ? "true" : "false");
  if (!get_option("swanstation_GPU_TextureFilter")) set_option("swanstation_GPU_TextureFilter", filter_name(menu_filter));
  for (int i = (int)(sizeof fixed / sizeof *fixed) - 1; i >= 0; i--) {
    bool overridden = false;
    for (int j = 0; j < opt_count; j++) if (!strcmp(opt_key[j], fixed[i][0])) overridden = true;
    if (!overridden) set_option(fixed[i][0], fixed[i][1]);
  }
  {
#ifdef HORIZON_PHONE
    static const int scales[] = {1, 2, 3, 4};
#else
    static const int scales[] = {1, 2, 3, 4, 6, 8};
#endif
#ifdef HORIZON_UPDATER
    menu_set_updater(true);
    upd_cleanup_old(here);
#elif defined(__ANDROID__)
    menu_set_updater(true);   /* the UPDATE card starts UpdateActivity (Java) */
#endif
    int n = 0; while (n < (int)(sizeof scales / sizeof *scales) && scales[n] <= scale_cap) n++;
    menu_set_scales(scales, n, scale);
    ar_n = n; for (int j = 0; j < n; j++) { ar_scales[j] = scales[j]; if (scales[j] <= scale) ar_cap = j; }
    ar_now = ar_cap;
  }
  bool scale_set = false;
  for (int j = 0; j < opt_count; j++) if (!strcmp(opt_key[j], "swanstation_GPU_ResolutionScale")) scale_set = true;
  if (!scale_set) set_option("swanstation_GPU_ResolutionScale", scale_text);

  qs_set_dir(save_dir);
  if (!load_core(core_path)) { fail(tr(MB_TITLE), tr(MB_NO_LIB)); return 1; }
  qs_start_ident(disc, core_path);
  snprintf(diag_disc, sizeof diag_disc, "%s", disc ? disc : "");
  snprintf(diag_here, sizeof diag_here, "%s", here);
  core.set_environment(environment);
  core.init();
  core.set_video_refresh(video_refresh);
  core.set_audio_sample(audio_sample);
  core.set_audio_sample_batch(audio_batch);
  core.set_input_poll(input_poll);
  core.set_input_state(input_state);

#ifdef HORIZON_UPDATER
  if (disc) snprintf(update_disc, sizeof update_disc, "%s", disc);
#endif
  struct retro_game_info game = {disc, NULL, 0, NULL};
  if (!core.load_game(disc ? &game : NULL)) { fail(tr(MB_TITLE), tr(MB_NO_START)); return 1; }
  core.get_system_av_info(&av);
  core.set_controller_port_device(0, RETRO_DEVICE_JOYPAD);
  if (two_players) core.set_controller_port_device(1, RETRO_DEVICE_JOYPAD);
  snprintf(card_path, sizeof card_path, "%s/duckstation_shared_card_1.mcd", save_dir);
  card_load();
  controls_load(save_dir);
  if (hw_requested) {
    make_fbo(av.geometry.max_width, av.geometry.max_height);
    if (hw.context_reset) hw.context_reset();
  }
  snprintf(resume_path, sizeof resume_path, "%s/resume.state", save_dir);
  bool resumed = resume_load();   /* (after the context: the snapshot's video memory goes into it) */
  if (!strcmp(online_url, "off")) { online_url[0] = 0; online_off = 1; }   /* (online=off / --online off: the player's own choice) */
#ifdef HORIZON_ONLINE_URL
  if (!online_url[0] && !online_off) snprintf(online_url, sizeof online_url, "default");   /* a release build is made for a server: on unless asked off */
#endif
  if (!strcmp(online_url, "default")) {
#ifdef HORIZON_ONLINE_URL
    snprintf(online_url, sizeof online_url, "%s", HORIZON_ONLINE_URL);
#else
    SDL_Log("online: this build has no server of its own; give one with --online URL");
    online_url[0] = 0;
#endif
  }
  if (online_url[0]) {
    OnConfig oc = {0};
    oc.url = online_url; oc.version = HORIZON_VERSION; oc.ca_file = online_ca[0] ? online_ca : NULL;
    oc.room = online_room[0] ? online_room : NULL; oc.log = online_log;
    if (online_arena_name[0]) {
      online_arena_pick = online_arena_find(online_arena_name);
      if (online_arena_pick < 0) SDL_Log("online: no arena %s; the forest arena of the partner is used", online_arena_name);
    }
    oc.arena = online_arena_pick >= 0 ? online_arenas[online_arena_pick].bytes : NULL;   /* --online-room new starts this fight */
    if (on_load_key(save_dir, oc.key)) SDL_Log("online: the install key could not be kept in the data folder; online is off");
    else if (!strncmp(online_url, "wss:", 4) && !ows_has_tls()) SDL_Log("online: this build has no TLS for %s; online is off", online_url);
    else {
      online = on_start(&oc);
      SDL_Log("online: %s (room: %s)", online ? online_url : "the network thread could not start", online_room[0] ? online_room : "none");
    }
    memset(oc.key, 0, sizeof oc.key);
    online_mailbox_reset();   /* (a resumed snapshot brought back an old one) */
  }
  if (stream_port > 0) {
    char kf[1300]; snprintf(kf, sizeof kf, "%s/stream-key.txt", save_dir);
    if (sh_start(stream_port, kf, online_log)) SDL_Log("stream: the effects panel could not start");
  }

  SDL_AudioSpec want = {0}, got = {0};
  want.freq = av.timing.sample_rate > 0 ? (int)av.timing.sample_rate : 44100;
  want.format = AUDIO_S16SYS; want.channels = 2; want.samples = 1024;
  audio_dev = SDL_OpenAudioDevice(NULL, 0, &want, &got, 0);
  if (audio_dev) SDL_PauseAudioDevice(audio_dev, 0);
  else SDL_Log("sound: no device: %s", SDL_GetError());

  controls_open_all();
  if (run_frames < 0 && !press_script) new_version_check();   /* (not in tests: no network) */
  /* a new install on Android has no card: it may have a copy from before (HorizonActivity.backupCard) to import */
#ifdef __ANDROID__
  if (!card_existed && !resumed && run_frames < 0 && !press_script) ask_card = true;
#endif
  if (ask_card) menu_show_first(true);
  /* no question about the controls: the keyboard, every controller and the touch pad all work at once. The touch pad
   * shows from the start on Android when no controller is connected; anywhere else a tap or a click shows it */
  touch_shown = force_touch || controls_mode == MODE_TOUCH;
  if (force_edit) overlay_edit_start();
#ifdef HORIZON_PHONE
  if (controls_mode == MODE_UNSET && SDL_NumJoysticks() == 0) touch_shown = true;
#endif

  const Uint32 bytes_per_sec = (Uint32)want.freq * 4;
  audio_max_queue = bytes_per_sec / 6;   /* ~166 ms cap for smooth fast-forward audio */
  /* the screen's refresh near the console's: the sound is stretched to it (audio_push) */
  double audio_base = 0;
  { SDL_DisplayMode m; double fps = av.timing.fps > 0 ? av.timing.fps : 59.82;
    if (audio_dev && SDL_GetWindowDisplayMode(window, &m) == 0 && m.refresh_rate > 0 && SDL_fabs(m.refresh_rate - fps) < 1.5)
      audio_base = fps / m.refresh_rate;
    SDL_Log("sound: %d Hz, %d-sample buffer, %s; screen %d Hz, %s", got.freq, got.samples, SDL_GetCurrentAudioDriver(),
            SDL_GetWindowDisplayMode(window, &m) == 0 ? m.refresh_rate : 0, audio_base ? "stretched to the screen" : "paced by the sound"); }
  int frame = 0;
  /* the start is black for about 15 seconds (OpenBIOS and the game loading): it runs unpaced and unseen until the
   * game's first picture after OpenBIOS's own screen, so it takes as long as the machine needs, not the console */
  booting = fast_start && run_frames < 0 && !resumed;
  game_started = resumed;
  Uint32 boot_ms = SDL_GetTicks();
  if (booting) SDL_GL_SetSwapInterval(0);
  int boot_frame = 0;
  Uint32 loop_start_ms = SDL_GetTicks();
  while (!quit) {
#ifndef __ANDROID__
    if (relaunch_at && SDL_GetTicks() >= relaunch_at) { relaunch_asked = true; quit = true; break; }
#endif
    Uint32 loop_ms = SDL_GetTicks();
    if (test_focus_lost_ms >= 0) test_focus_events(SDL_GetTicks() - loop_start_ms);
    handle_events();
    if (focus_paused && !paused) {
      /* AUTO PAUSE: no game frames, no sound, a PAUSED line; the update's thread goes on by itself */
      static Uint32 last_draw, last_ui;
      Uint32 now = SDL_GetTicks();
      if (!overlay_paused) {
        overlay_paused = true; last_draw = 0;
        if (audio_dev) { SDL_ClearQueuedAudio(audio_dev); SDL_PauseAudioDevice(audio_dev, 1); }
        SDL_Log("auto pause: paused at game frame %lld, %u bytes of sound queued, sound %s", core_frames,
                audio_dev ? SDL_GetQueuedAudioSize(audio_dev) : 0, audio_dev && SDL_GetAudioDeviceStatus(audio_dev) == SDL_AUDIO_PAUSED ? "stopped" : "playing");
      }
      if (now - last_draw >= 100) {
        last_draw = now;
        if (pause_shot) snprintf(qs_shot, sizeof qs_shot, "%s", pause_shot);   /* (tests) the PAUSED picture, once */
        present(false);
        pause_shot = NULL;
      }
      if (now - last_ui >= 2000) { last_ui = now; bg_ui(!booting); }
      SDL_Delay(20);
      continue;
    }
    if (overlay_paused) {   /* the focus is back */
      overlay_paused = false;
      if (audio_dev) { SDL_ClearQueuedAudio(audio_dev); SDL_PauseAudioDevice(audio_dev, 0); }
      fps_since = 0; fps_frames = 0; overlay_fps = -1; ar_last = 0;
      SDL_Log("auto pause: resumed at game frame %lld", core_frames);
    }
    if (paused) { SDL_Delay(50); continue; }
    uint16_t bits = controls_bits() | (uint16_t)scripted_bits(frame);
    uint16_t bits2 = controls_bits2() | (uint16_t)(scripted_bits(frame) >> 16);   /* (tests: buttons 16-31) */
    bits = controls_frame(bits);
    if (controls_setup_ended) {   /* a setup from the menu ends on the controller screen, nothing lit */
      controls_setup_ended = false;
      if (setup_from_menu && remap_step < 0) { setup_from_menu = false; menu_show_pad(); }
    }
    if (overlay_edit_ended) { overlay_edit_ended = false; settings_save(); menu_set_quicksaves(qs_allowed()); menu_show(); }
    if ((controls_menu_asked || overlay_menu_tapped) && !menu_open && remap_step < 0 && !overlay_edit) { menu_set_quicksaves(qs_allowed()); menu_show(); }
    /* a joystick SDL does not know, not set up before: its buttons are asked for at once (after the first start's
     * question), since its SELECT and START may not be where the menu expects them */
    if (controls_setup_wanted && !menu_open && remap_step < 0 && run_frames < 0 && !press_script) {
      controls_setup_wanted = false; controls_setup_start();
    }
    controls_menu_asked = overlay_menu_tapped = false;
#ifdef HORIZON_UPDATER
    if (updated_unloaded && !menu_open && !quit) {   /* LATER after an update: the program starts again on the disc it has now */
      if (upd_restart(disc ? disc : "") != 0) fail(tr(MB_TITLE), tr(MB_RESTART));
      quit = true; break;
    }
#endif
    if (menu_open || remap_step >= 0 || overlay_edit) {   /* the game waits under the menu and the button setup */
      if (menu_open) {
        /* Enter and the arrows work in the menu whatever the keyboard layout (ePSXe's START is V, DuckStation's
         * D-pad is WASD) */
        const Uint8 *k = SDL_GetKeyboardState(NULL);
        uint16_t menu_bits = bits;
        if (k[SDL_SCANCODE_RETURN] || k[SDL_SCANCODE_KP_ENTER]) menu_bits |= 1u << RETRO_DEVICE_ID_JOYPAD_START;
        if (k[SDL_SCANCODE_UP]) menu_bits |= 1u << RETRO_DEVICE_ID_JOYPAD_UP;
        if (k[SDL_SCANCODE_DOWN]) menu_bits |= 1u << RETRO_DEVICE_ID_JOYPAD_DOWN;
        if (k[SDL_SCANCODE_LEFT]) menu_bits |= 1u << RETRO_DEVICE_ID_JOYPAD_LEFT;
        if (k[SDL_SCANCODE_RIGHT]) menu_bits |= 1u << RETRO_DEVICE_ID_JOYPAD_RIGHT;
        if (frame % 30 == 0) bg_ui(!booting);
        int a = menu_frame(menu_bits);
        if (a != MENU_NONE) SDL_Log("menu: action %d", a);
        if (a == MENU_QUIT) quit = true;
        else if (a == MENU_TOUCH) { controls_set_mode(MODE_TOUCH); touch_shown = true; }
        else if (a == MENU_PAD) { controls_set_mode(MODE_PAD); touch_shown = false; }
        else if (a == MENU_SETUP) {
          setup_from_menu = true;
          if (menu_setup_button >= 0) controls_setup_one(menu_setup_button); else controls_setup_start();
        }
        else if (a == MENU_SCALE) {   /* the core changes its resolution at once */
          for (int j = 0; j < ar_n; j++) if (ar_scales[j] <= menu_scale) ar_cap = j;
          ar_apply(ar_cap);
          ar_settle_until = SDL_GetTicks() + 6000; ar_bad = 0; ar_clean_ms = 0;
          settings_scale = menu_scale; settings_save();
        }
        else if (a == MENU_SCREENSHOT) do_screenshot();
        else if (a == MENU_DIAG) do_diagnostics();
        else if (a == MENU_TOUCHPAD || a == MENU_SPEED || a == MENU_VOLUME || a == MENU_FFSOUND || a == MENU_AUTOPAUSE || a == MENU_AUTORES) {
          if (a == MENU_SPEED) { overlay_ff_locked = false; overlay_ff_active = false; }
          if (a == MENU_AUTORES && !menu_auto_res && ar_now != ar_cap) ar_apply(ar_cap);   /* NO: back to the chosen scale */
          settings_save();
        }
        else if (a == MENU_GRAPHICS) { graphics_apply(); settings_save(); }
        else if (a == MENU_LANGUAGE) settings_save();
        else if (a == MENU_EDIT) overlay_edit_start();
        else if (a == MENU_WIDE) {
          settings_wide = menu_wide; settings_auto_width = -1; settings_save();
#ifndef __ANDROID__
          /* the game reads its width at its start: the menu says so for a moment, then the program starts again */
          relaunch_at = settings_wide != started_wide ? SDL_GetTicks() + 2500 : 0;
#endif
        }
        else if (a == MENU_AUTOUPDATE) {
          settings_autoupdate = menu_auto_update; settings_save();
#ifdef HORIZON_UPDATER
          if (!settings_autoupdate) upd_bg_stop();
#endif
        }
        else if (a == MENU_EXPORT || a == MENU_IMPORT) card_action(a);
        else if (a == MENU_QS_OPEN) qs_refresh_menu();
        else if (a == MENU_QS_SAVE) { qs_active_slot = menu_qs_slot; settings_save(); int r = qs_do_save(menu_qs_slot); qs_refresh_menu(); menu_qs_result(r); }
        else if (a == MENU_QS_LOAD) { qs_active_slot = menu_qs_slot; settings_save(); int r = qs_do_load(menu_qs_slot); qs_refresh_menu(); menu_qs_result(r); }
        else if (a == MENU_QS_DELETE) { qs_delete(menu_qs_slot); qs_refresh_menu(); menu_qs_result(QR_DELETED); }
#ifdef __ANDROID__
        else if (a == MENU_UPDATE_START) {   /* the game is put away, the update screen starts, this process ends */
          card_save(); resume_drop();
          android_start_update();
          quit = true;
        }
#endif
#ifdef HORIZON_UPDATER
        else if (a == MENU_UPDATE_START) {
          UpdSource src; update_source(&src);
          /* each patched disc replaces the current one as it is verified, and a disc cannot be replaced while the
           * emulator holds it: the game is saved and put away first. Afterwards (done, failed or LATER) the program
           * starts again on whichever disc the update reached. */
          if (!updated_unloaded) { card_save(); resume_drop(); core.unload_game(); updated_unloaded = true; }
          if (upd_job_start(&src, disc ? disc : "", here, UPDATE_PLATFORM, update_test_dir[0] != 0) != 0) SDL_Log("update: could not start");
        }
        else if (a == MENU_UPDATE_CANCEL) upd_job_cancel();
        else if (a == MENU_UPDATE_INSTALL) {   /* the game is put away, the files swapped, the new program started */
          char msg[200] = "";
          int rc = upd_install(msg, sizeof msg);
          if (rc == 0 && upd_restart(disc ? disc : "") == 0) { quit = true; }
          else { fail(tr(MB_TITLE), msg[0] ? msg : tr(MB_INSTALL_FAIL)); quit = true; }
        }
#endif
        else if (a == MENU_WEBSITE) {   /* the website, where the patcher makes the new version from the player's disc */
          if (SDL_GetWindowFlags(window) & SDL_WINDOW_FULLSCREEN) SDL_MinimizeWindow(window);
          SDL_OpenURL("https://dw1horizon.com/");
        }
        card_poll();
      }
      pad_bits = pad2_bits = 0;
      if (run_frames >= 0) { frame++; qs_script_tick(frame); }   /* (tests: the scripted presses go on) */
      present(run_frames >= 0 && frame >= run_frames);
      if (run_frames >= 0 && frame >= run_frames) break;
      if (booting) SDL_Delay(15);   /* (no vsync while booting) */
      boot_ms += SDL_GetTicks() - loop_ms;   /* the start's time leaves out the time in the menu */
      continue;
    }
    if (overlay_qs_action && !menu_open && remap_step < 0 && !overlay_edit) {
      int act = overlay_qs_action;
      overlay_qs_action = 0;
      char slot_buf[32], msg[96];
      snprintf(slot_buf, sizeof slot_buf, tr(T_QS_SLOT), qs_active_slot + 1);
      if (act == 1) {
        int r = qs_do_save(qs_active_slot);
        if (r == QR_SAVED) snprintf(msg, sizeof msg, "%s - %s", tr(T_QR_SAVED), slot_buf);
        else snprintf(msg, sizeof msg, "%s", tr(r == QR_BUSY ? T_QR_BUSY : r == QR_NOT_NOW ? T_QR_NOT_NOW : T_QR_SAVE_FAILED));
      } else {
        int r = qs_do_load(qs_active_slot);
        if (r == QR_LOADED) {
          if (audio_dev) SDL_ClearQueuedAudio(audio_dev);
          snprintf(msg, sizeof msg, "%s - %s", tr(T_LOAD), slot_buf);
        } else if (r == QR_OLD) snprintf(msg, sizeof msg, "%s", tr(T_QR_OLD));
        else if (r == QR_NOT_NOW) snprintf(msg, sizeof msg, "%s", tr(T_QR_NOT_NOW));
        else if (r == QR_BUSY) snprintf(msg, sizeof msg, "%s", tr(T_QR_BUSY));
        else snprintf(msg, sizeof msg, "%s - %s", tr(T_QS_EMPTY), slot_buf);
      }
      overlay_set_notice(msg, SDL_GetTicks() + 1500);
    }
    if (restart_asked) {   /* a new memory card: the game starts again, fast, to read it */
      restart_asked = false;
      resume_drop();
      core.reset();
      online_mailbox_reset();
      booting = fast_start; boot_frame = frame; boot_ms = SDL_GetTicks();
      if (booting) SDL_GL_SetSwapInterval(0);
    }
    { int ww, wh; SDL_GL_GetDrawableSize(window, &ww, &wh); bits |= overlay_touch_bits(ww, wh); }
    pad2_bits = bits2;
    /* GAME SPEED: x2, x4 or the touch 3X FF button run that many of the console's frames for each one shown.
     * Hold-Turbo modulates locked buttons per core frame so 1X and 3X produce identical clean pulse widths. */
    int eff_speed = overlay_ff_active ? 3 : menu_speed;
    { int extra = !booting && game_started && eff_speed > 1 ? eff_speed - 1 : 0;
      static int was_speed = 1;
      int cur_speed = extra + 1;
      if (cur_speed != was_speed) {
        was_speed = cur_speed;
        audio_fade_rem = 64;
        audio_ds_pos = 0.0;
        audio_pos = 0.0;
        if (audio_dev && (!menu_ff_sound || SDL_GetQueuedAudioSize(audio_dev) > bytes_per_sec / 7))
          SDL_ClearQueuedAudio(audio_dev);
        if (cur_speed == 1) audio_ratio = audio_base ? audio_base : 1.0;
      }
      audio_muted = extra > 0 && !menu_ff_sound;
      if (extra > 0 && menu_ff_sound && audio_dev) {
        double base_r = 1.0 / (double)cur_speed;
        double target = (double)bytes_per_sec * 6 / 100;
        double err = (target - (double)SDL_GetQueuedAudioSize(audio_dev)) / target;
        if (err > 1.0) err = 1.0; else if (err < -1.0) err = -1.0;
        audio_ratio = base_r * (1.0 + 0.08 * err);
      }
      for (int i = 0; i < extra; i++) { pad_bits = apply_turbo(bits); core_step(); }
    }
    if (ar_test_ms_per_scale > 0 && frame < ar_test_slow_until) SDL_Delay((Uint32)(ar_test_ms_per_scale * ar_scales[ar_now]));   /* (tests) a slow machine */
    pad_bits = apply_turbo(bits);
    core_step();
    frame++;
    qs_script_tick(frame);
    if (!booting) game_started = true;
    if (frame % 120 == 7) bg_ui(!booting);
    {   /* a newer release: see newver_poll */
      char tag[40];
      if (newver_poll(&newver, SDL_GetTicks(), !booting, !menu_open && remap_step < 0 && frame % 120 == 0, tag, sizeof tag)) {
        overlay_set_new_version(tag); SDL_Log("a newer release: %s", tag); menu_show_update();
      }
    }
    if (online && frame % 20 == 3) {   /* online: tell the player what the server's answers mean (version, closed, unreachable) */
      static int shown_kind, shown_key; OnStatus ost; char nt[160]; int nkey;
      on_status(online, &ost);
      int nk = on_notice(&ost, nt, sizeof nt, &nkey);
      if (nk && (nk != shown_kind || nkey != shown_key)) {
        overlay_set_notice(nt, SDL_GetTicks() + 15000); SDL_Log("online notice: %s", nt);
      }
      if (!nk && shown_kind) overlay_set_notice("", 0);
      shown_kind = nk; shown_key = nkey;
    }
    if (frame == suspend_at) { resume_save(); paused = true; break; }   /* (tests: as if Android ended the app in the background) */
    if (frame % 60 == 0) card_save();
    {   /* the frame rate in the corner: the game's frames in the last second */
      Uint32 now = SDL_GetTicks();
      if (!fps_since) fps_since = now;
      fps_frames++;
      if (now - fps_since >= 1000) { overlay_fps = (int)(fps_frames * 1000.0 / (now - fps_since) + 0.5); fps_since = now; fps_frames = 0; }
    }
    {   /* AUTO RESOLUTION: judged once a second, from the frames the game made in it */
      Uint32 now = SDL_GetTicks();
      if (!ar_last) { ar_last = now; ar_frames_since = 0; }
      if (!ar_settle_until) ar_settle_until = now + 8000;   /* the start: loading is not judged */
      if (test_scale_at >= 0 && frame == test_scale_at) {
        for (int j = 0; j < ar_n; j++) if (ar_scales[j] <= test_scale_to) ar_cap = j;
        ar_apply(ar_cap); SDL_Log("test: scale %d at frame %d", ar_scales[ar_cap], frame);
      }
      if (now - ar_last > 1600) { ar_last = now; ar_frames_since = 0; ar_bad = 0; ar_clean_ms = 0; }   /* a window with the menu or a pause in it is not judged */
      else if (now - ar_last >= 1000) {
        double fps = ar_frames_since * 1000.0 / (now - ar_last);
        double want = av.timing.fps > 0 ? av.timing.fps : 59.82;
        bool active = menu_auto_res && !booting && game_started && eff_speed == 1 && !menu_open && !paused && !overlay_paused
                      && now >= ar_settle_until && ar_n > 1;
        if (!active) { ar_bad = 0; ar_clean_ms = 0; }
        else if (fps < want * 0.88) { ar_bad++; ar_clean_ms = 0; }
        else {
          ar_bad = 0; if (fps >= want * 0.97) ar_clean_ms += now - ar_last;
          if (ar_raised_at && now - ar_raised_at > 60000) { ar_raised_at = 0; ar_up_wait_ms = ar_up_wait_base; }   /* it held */
        }
        if (active && ar_bad >= 3 && ar_now > 0) {   /* three slow seconds: one step down */
          if (ar_raised_at && now - ar_raised_at < 30000 && ar_up_wait_ms < 600000) ar_up_wait_ms *= 2;   /* the step up did not hold: wait longer */
          ar_apply(ar_now - 1);
          ar_settle_until = now + 5000; ar_bad = 0; ar_clean_ms = 0; ar_raised_at = 0;
          overlay_note_until = now + 3000;
          SDL_Log("auto resolution: lowered to %d at frame %d (%.1f fps)", ar_scales[ar_now], frame, fps);
        } else if (active && ar_now < ar_cap && ar_clean_ms >= ar_up_wait_ms) {   /* a long clean stretch: one step up */
          ar_apply(ar_now + 1);
          ar_settle_until = now + 5000; ar_clean_ms = 0; ar_raised_at = now;
          SDL_Log("auto resolution: raised to %d at frame %d", ar_scales[ar_now], frame);
        }
        ar_last = now; ar_frames_since = 0;
      }
      ar_frames_since++;
    }
    if (run_frames >= 0) {   /* (tests) the pace in windows of 120 frames: the time and the slowest frame, to see a download's cost */
      static Uint32 last, since, worst;
      Uint32 now = SDL_GetTicks();
      if (last && now - last > worst) worst = now - last;
      last = now;
      if (!since) since = now;
      if (frame % 120 == 0) { SDL_Log("pace: frame %d, 120 frames in %u ms, slowest %u ms", frame, now - since, worst); since = now; worst = 0; }
    }
    if (frame % 1800 == 0) {   /* the log notes the speed: a slow device shows here */
      static Uint32 since; Uint32 now = SDL_GetTicks(); int dw, dh; SDL_GL_GetDrawableSize(window, &dw, &dh);
      SDL_Log("frame %d: %.1f fps, picture %ux%u %s, screen %dx%d, scale %s", frame, since ? 1800000.0 / (now - since) : 0.0,
              frame_w, frame_h, !have_frame ? "none" : frame_is_hw ? "hw" : "sw", dw, dh, scale_text);
      since = now;
    }
    if (booting) {
      int f = frame - boot_frame;
      if ((f >= 400 && f % 4 == 0 && picture_lit()) || f >= 3000) {
        booting = false;
        SDL_GL_SetSwapInterval(1);
        SDL_Log("started: the first picture at frame %d, after %u ms", f, SDL_GetTicks() - boot_ms);
      } else {
        if (f % 20 == 0) present(false);   /* the window stays alive (and the touch pad drawn) */
        continue;
      }
    }
    /* Catching up. A slow frame (the game busy while it loads) costs a screen refresh and leaves the sound queue short
     * by a frame; then the next frame runs without being shown, so the game and its music keep their pace and the
     * screen holds its picture one refresh longer. The queue counts at its highest over the last three frames: the
     * sound device takes it in bites of about 23 ms, so a single reading swings that much. */
    if (audio_dev && run_frames < 0 && eff_speed == 1) {
      static Uint32 q_seen[3]; static int q_at; static bool skipped;
      q_seen[q_at++ % 3] = SDL_GetQueuedAudioSize(audio_dev);
      Uint32 top = SDL_max(q_seen[0], SDL_max(q_seen[1], q_seen[2]));
      if (!skipped && top < bytes_per_sec * 3 / 100) { skipped = true; continue; }
      skipped = false;
    }
    present(run_frames >= 0 && frame >= run_frames);
    if (run_frames >= 0 && frame >= run_frames) break;
    if (ar_test_pace && run_frames >= 0) {   /* (tests) the console's pace without the sound */
      static Uint32 t0; static int f0;
      if (!t0) { t0 = SDL_GetTicks(); f0 = frame; }
      Sint64 due = (Sint64)((frame - f0) * 1000.0 / 59.82) - (Sint64)(SDL_GetTicks() - t0);
      if (due > 0) SDL_Delay((Uint32)due);
    }
    if (audio_dev && run_frames < 0 && eff_speed == 1) {
      if (audio_base) {   /* stretched: the queue steered towards 60 ms, at most 0.5 % either way */
        double target = (double)bytes_per_sec * 6 / 100, err = (target - (double)SDL_GetQueuedAudioSize(audio_dev)) / target;
        audio_ratio = audio_base * (1 + 0.005 * (err > 1 ? 1 : err < -1 ? -1 : err));
      }
      /* paced by the sound: never more than about 80 ms queued (stretched: only a guard, 200 ms) */
      while (SDL_GetQueuedAudioSize(audio_dev) > (audio_base ? bytes_per_sec / 5 : bytes_per_sec / 12) && !quit) SDL_Delay(1);
    }
  }

  SDL_Log("core frames: %lld for %d shown, %u ms", core_frames, frame, SDL_GetTicks() - loop_start_ms);
  if (!updated_unloaded) {
    card_save();
    if (!paused) resume_drop();   /* QUIT; an end while in the background (Android closing the app) keeps it */
    core.unload_game();
  }
  on_stop(online); online = NULL;
  sh_stop();
  core.deinit();
  if (audio_dev) SDL_CloseAudioDevice(audio_dev);
  SDL_GL_DeleteContext(glctx);
  SDL_DestroyWindow(window);
  SDL_Quit();
#ifndef __ANDROID__
  if (relaunch_asked) relaunch_self();
#endif
  return 0;
}
