# Horizon Play, the host program (docs/player.md). SDL2 is fetched at a pinned release and linked statically, so
# the bundle is the program, the core library and the BIOS. The core is built by build.py from its own source.
cmake_minimum_required(VERSION 3.16)
project(horizon_play C)

option(HORIZON_GLES "Use OpenGL ES 3 (Android)" OFF)

include(FetchContent)
if(ANDROID)
  # Android: SDL's Java side loads libSDL2.so and libmain.so (this program as a library)
  set(SDL_SHARED ON CACHE BOOL "" FORCE)
  set(SDL_STATIC OFF CACHE BOOL "" FORCE)
  set(HORIZON_GLES ON CACHE BOOL "" FORCE)
elseif(IOS)
  # iPhone and iPad: a signed-by-the-player app (tools/player/ios), SDL linked statically, GLES 3 like Android
  set(SDL_SHARED OFF CACHE BOOL "" FORCE)
  set(SDL_STATIC ON CACHE BOOL "" FORCE)
  set(HORIZON_GLES ON CACHE BOOL "" FORCE)
else()
  set(SDL_SHARED OFF CACHE BOOL "" FORCE)
  set(SDL_STATIC ON CACHE BOOL "" FORCE)
endif()
set(SDL_TEST OFF CACHE BOOL "" FORCE)
set(SDL2_DISABLE_INSTALL ON CACHE BOOL "" FORCE)
FetchContent_Declare(SDL2
  URL https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-2.32.10.tar.gz
  URL_HASH SHA256=5f5993c530f084535c65a6879e9b26ad441169b3e25d789d83287040a9ca5165)
FetchContent_MakeAvailable(SDL2)

# zstd (BSD licence): the decoder, for the updater's patches made with `zstd --patch-from` (update.c), and the encoder,
# for the quick saves. Its own CMake project is not used; lib/common, lib/decompress and lib/compress are compiled here. ZSTD_DISABLE_ASM keeps it plain C.
FetchContent_Declare(zstd
  URL https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz
  URL_HASH SHA256=eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3)
FetchContent_MakeAvailable(zstd)
set(ZSTD_LIB ${zstd_SOURCE_DIR}/lib)
add_library(horizon_zstd STATIC
  ${ZSTD_LIB}/common/entropy_common.c ${ZSTD_LIB}/common/error_private.c ${ZSTD_LIB}/common/fse_decompress.c
  ${ZSTD_LIB}/common/xxhash.c ${ZSTD_LIB}/common/zstd_common.c ${ZSTD_LIB}/common/debug.c
  ${ZSTD_LIB}/decompress/huf_decompress.c ${ZSTD_LIB}/decompress/zstd_ddict.c
  ${ZSTD_LIB}/decompress/zstd_decompress.c ${ZSTD_LIB}/decompress/zstd_decompress_block.c
  # and its encoder, for the quick saves (quicksave.c); single thread
  ${ZSTD_LIB}/common/pool.c ${ZSTD_LIB}/common/threading.c
  ${ZSTD_LIB}/compress/fse_compress.c ${ZSTD_LIB}/compress/hist.c ${ZSTD_LIB}/compress/huf_compress.c
  ${ZSTD_LIB}/compress/zstd_compress.c ${ZSTD_LIB}/compress/zstd_compress_literals.c
  ${ZSTD_LIB}/compress/zstd_compress_sequences.c ${ZSTD_LIB}/compress/zstd_compress_superblock.c
  ${ZSTD_LIB}/compress/zstd_double_fast.c ${ZSTD_LIB}/compress/zstd_fast.c ${ZSTD_LIB}/compress/zstd_lazy.c
  ${ZSTD_LIB}/compress/zstd_ldm.c ${ZSTD_LIB}/compress/zstd_opt.c ${ZSTD_LIB}/compress/zstd_preSplit.c)
target_include_directories(horizon_zstd PUBLIC ${ZSTD_LIB})
target_compile_definitions(horizon_zstd PRIVATE ZSTD_DISABLE_ASM=1)
set_target_properties(horizon_zstd PROPERTIES POSITION_INDEPENDENT_CODE ON)

# Online battles (docs/player.md, "Online"): a WebSocket client of our own (online_ws.c) over the system's sockets, and
# mbedTLS (Apache-2.0) for wss://, fetched at a pinned release and linked statically. Without it only ws:// works.
option(HORIZON_ONLINE_TLS "wss:// for the online battles (mbedTLS)" ON)
set(HORIZON_ONLINE_URL "" CACHE STRING "The online battles server (wss://HOST/ws); empty: online only with --online")
set(HORIZON_ONLINE_SOURCES online_queue.c online_ws.c online_net.c stream.c stream_queue.c stream_host.c stream_yt.c stream_yt_chat.c stream_twitch.c stream_twitch_irc.c stream_twitch_es.c stream_twitch_es_parse.c sjson.c)
if(HORIZON_ONLINE_TLS)
  set(ENABLE_PROGRAMS OFF CACHE BOOL "" FORCE)
  set(ENABLE_TESTING OFF CACHE BOOL "" FORCE)
  set(GEN_FILES OFF CACHE BOOL "" FORCE)
  set(MBEDTLS_FATAL_WARNINGS OFF CACHE BOOL "" FORCE)
  set(USE_SHARED_MBEDTLS_LIBRARY OFF CACHE BOOL "" FORCE)
  set(USE_STATIC_MBEDTLS_LIBRARY ON CACHE BOOL "" FORCE)
  set(DISABLE_PACKAGE_CONFIG_AND_INSTALL ON CACHE BOOL "" FORCE)
  FetchContent_Declare(mbedtls
    URL https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-3.6.8/mbedtls-3.6.8.tar.bz2
    URL_HASH SHA256=bc54b818e87f49c0b3281dd85d24adaede0e63b4e822e3fbd49c005a38b9595b)
  FetchContent_MakeAvailable(mbedtls)
  set_target_properties(mbedtls mbedx509 mbedcrypto PROPERTIES POSITION_INDEPENDENT_CODE ON)
endif()

if(ANDROID)
  add_library(horizon-play SHARED horizon_play.c overlay.c controls.c menu.c quicksave.c zipw.c card_import.c diag.c lang.c lang_glyphs.c update.c
    ${HORIZON_ONLINE_SOURCES})
  set_target_properties(horizon-play PROPERTIES OUTPUT_NAME main)
  target_link_libraries(horizon-play PRIVATE SDL2::SDL2main SDL2::SDL2 horizon_zstd GLESv3 log)
  # 16 KB pages (Android 15+ devices)
  target_link_options(horizon-play PRIVATE "-Wl,-z,max-page-size=16384")
  # the in-place update's native part (update_android.c): the app's main process loads it for Updater.java, the game
  # (libmain.so) runs in another process and does not link it
  add_library(horizonupd SHARED update.c update_android.c)
  target_link_libraries(horizonupd PRIVATE horizon_zstd)
  target_link_options(horizonupd PRIVATE "-Wl,-z,max-page-size=16384")
elseif(IOS)
  add_executable(horizon-play MACOSX_BUNDLE horizon_play.c overlay.c controls.c menu.c quicksave.c zipw.c card_import.c diag.c lang.c lang_glyphs.c update.c
    ${HORIZON_ONLINE_SOURCES})
  target_link_libraries(horizon-play PRIVATE SDL2::SDL2main SDL2::SDL2-static horizon_zstd)
  set_target_properties(horizon-play PROPERTIES MACOSX_BUNDLE_INFO_PLIST ${CMAKE_CURRENT_SOURCE_DIR}/ios/Info.plist.in)
else()
  add_executable(horizon-play WIN32 MACOSX_BUNDLE horizon_play.c overlay.c controls.c menu.c quicksave.c zipw.c card_import.c diag.c lang.c lang_glyphs.c update.c
    update_desktop.c ${HORIZON_ONLINE_SOURCES})
  target_link_libraries(horizon-play PRIVATE SDL2::SDL2main SDL2::SDL2-static horizon_zstd)
  target_compile_definitions(horizon-play PRIVATE HORIZON_UPDATER)   # the in-program update (Android does its own)
endif()
if(HORIZON_GLES)
  target_compile_definitions(horizon-play PRIVATE HORIZON_GLES)
endif()
set(HORIZON_VERSION "0.0.0" CACHE STRING "The version shown in the menu (tools/version.py)")
set(HORIZON_BUNDLE_VERSION "0.0.0" CACHE STRING "The version in Info.plist (iOS: digits and dots only)")
if(HORIZON_VERSION)
  target_compile_definitions(horizon-play PRIVATE "HORIZON_VERSION=\"${HORIZON_VERSION}\"")
endif()
set(HORIZON_REPOSITORY "" CACHE STRING "OWNER/NAME whose GitHub releases the program checks for a newer version")
if(HORIZON_REPOSITORY)
  target_compile_definitions(horizon-play PRIVATE "HORIZON_REPOSITORY=\"${HORIZON_REPOSITORY}\"")
endif()
if(HORIZON_ONLINE_TLS)
  target_compile_definitions(horizon-play PRIVATE HORIZON_ONLINE_TLS)
  target_link_libraries(horizon-play PRIVATE mbedtls mbedx509 mbedcrypto)
endif()
if(HORIZON_ONLINE_URL)
  target_compile_definitions(horizon-play PRIVATE "HORIZON_ONLINE_URL=\"${HORIZON_ONLINE_URL}\"")
endif()
if(WIN32)
  target_link_libraries(horizon-play PRIVATE winhttp ws2_32 bcrypt)
elseif(NOT ANDROID)
  find_package(Threads REQUIRED)
  target_link_libraries(horizon-play PRIVATE Threads::Threads)
endif()
if(MSVC)
  target_compile_definitions(horizon-play PRIVATE _CRT_SECURE_NO_WARNINGS)
endif()
set_target_properties(horizon-play PROPERTIES
  MACOSX_BUNDLE_BUNDLE_NAME "Horizon Play"
  MACOSX_BUNDLE_GUI_IDENTIFIER "com.dw1horizon.play"
  MACOSX_BUNDLE_SHORT_VERSION_STRING "${HORIZON_BUNDLE_VERSION}"
  MACOSX_BUNDLE_BUNDLE_VERSION "${HORIZON_BUNDLE_VERSION}")
