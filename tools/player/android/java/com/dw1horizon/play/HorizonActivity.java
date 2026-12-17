package com.dw1horizon.play;

import android.Manifest;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.DocumentsContract;
import android.provider.MediaStore;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Scanner;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.io.OutputStream;
import org.libsdl.app.SDLActivity;

/** The game: SDL runs horizon_play.c (libmain.so) on the disc LauncherActivity copied (docs/player.md). */
public class HorizonActivity extends SDLActivity {
    @Override
    protected String[] getLibraries() {
        return new String[] {"SDL2", "main"};
    }

    // The screen's orientation: the phone's window is full screen, not resizable, so SDL would fix the orientation
    // from the screen's shape when the window is made: a game opened with the phone upright stayed upright for good
    // (0.0.14), whatever the phone's auto-rotate. This replaces SDL's choice. With auto-rotate off the game is sideways (either way up, as before portrait play existed);
    // with it on, it follows how the phone is held (upright: the picture on top, the controls below).
    @Override
    public void setOrientationBis(int w, int h, boolean resizable, String hint) {
        boolean autoRotate = true;
        try {
            autoRotate = android.provider.Settings.System.getInt(getContentResolver(),
                                                                 android.provider.Settings.System.ACCELEROMETER_ROTATION) != 0;
        } catch (Exception e) {
            // no such setting: follow the sensor
        }
        setRequestedOrientation(autoRotate ? android.content.pm.ActivityInfo.SCREEN_ORIENTATION_FULL_USER
                                           : android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
    }

    @Override
    protected String[] getArguments() {
        File d = LauncherActivity.dataDir(this);
        long[] e = LauncherActivity.embedded(this);
        if (e != null)
            return new String[] {"--system", new File(d, "system").getPath(), "--saves", new File(d, "saves").getPath(),
                                 "--embedded", getApplicationInfo().sourceDir, Long.toString(e[0]), Long.toString(e[1]),
                                 LauncherActivity.embeddedCue(this).getPath()};
        return new String[] {"--system", new File(d, "system").getPath(), "--saves", new File(d, "saves").getPath(),
                             LauncherActivity.cue(this).getPath()};
    }

    // ---- the memory card's copy outside the app (docs/player.md): Android deletes the app's own folder when the app
    // is uninstalled, and an APK signed with another key has to be installed that way. horizon_play.c calls backupCard
    // after each write of the card; a new install offers to import it, the file picker opened at its folder. ----
    static final String BACKUP_DIR = "Digimon World Horizon", BACKUP_NAME = "Digimon World Horizon.mcd";
    private static final Object backupLock = new Object();

    // ---- a newer release (docs/player.md): the latest release's tag on GitHub, when it is newer than this app; the
    // menu shows it (horizon_play.c reads this field). The repository is assets/releases.txt, written by build_apk.py.
    static volatile String newVersion = "";
    // AUTO UPDATE (BackgroundUpdate): the newer release is downloaded and ready to apply, and how far a download is
    // (percent, -1 when none runs); horizon_play.c reads both for the menu
    static volatile boolean updateReady;
    static volatile int updatePercent = -1;

    static int[] versionKey(String v) {
        Matcher m = Pattern.compile("^v?(\\d+)\\.(\\d+)\\.(\\d+)").matcher(v == null ? "" : v);
        if (!m.find()) return null;
        return new int[] {Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)), Integer.parseInt(m.group(3))};
    }

    // the check runs at every start and again every 6 hours while the app stays open (the game says so on its next
    // safe moment); one at a time, and a failure is silent
    private static final long CHECK_EVERY_MS = 6L * 3600 * 1000;
    private final Handler checkTimer = new Handler(Looper.getMainLooper());
    private final java.util.concurrent.atomic.AtomicBoolean checking = new java.util.concurrent.atomic.AtomicBoolean();
    private final Runnable checkAgain = new Runnable() {
        public void run() {
            checkVersion();
            checkTimer.postDelayed(this, CHECK_EVERY_MS);
        }
    };

    private void checkVersion() {
        final String mine;
        try {
            mine = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception e) {
            return;
        }
        if (!checking.compareAndSet(false, true)) return;
        new Thread(new Runnable() {
            public void run() {
                try {
                    String testBase = null;   // test builds only (assets/update-base.txt): the newest release is the manifest's `latest`
                    try (Scanner s = new Scanner(getAssets().open("update-base.txt"), "UTF-8")) {
                        testBase = s.hasNextLine() ? s.nextLine().trim() : null;
                    } catch (Exception e) {
                        // a release build has none
                    }
                    if (testBase != null && !testBase.isEmpty()) {
                        HttpURLConnection c = (HttpURLConnection) new URL(testBase + (testBase.endsWith("/") ? "" : "/")
                            + "horizon-update.txt").openConnection();
                        c.setConnectTimeout(10000); c.setReadTimeout(10000);
                        if (c.getResponseCode() != 200) return;
                        String text;
                        try (Scanner s = new Scanner(c.getInputStream(), "UTF-8")) {
                            text = s.useDelimiter("\\A").hasNext() ? s.next() : "";
                        }
                        Matcher lm = Pattern.compile("(?m)^latest\\s+(\\S+)").matcher(text);
                        if (lm.find()) {
                            int[] a = versionKey(lm.group(1)), b = versionKey(mine);
                            if (a != null && b != null && (a[0] != b[0] ? a[0] > b[0] : a[1] != b[1] ? a[1] > b[1] : a[2] > b[2]))
                                newVersion = "v" + lm.group(1);
                        }
                        return;
                    }
                    String repo;
                    try (Scanner s = new Scanner(getAssets().open("releases.txt"), "UTF-8")) {
                        repo = s.hasNextLine() ? s.nextLine().trim() : "";
                    }
                    if (repo.isEmpty()) return;
                    HttpURLConnection c = (HttpURLConnection) new URL(
                        "https://api.github.com/repos/" + repo + "/releases/latest").openConnection();
                    c.setConnectTimeout(10000); c.setReadTimeout(10000);
                    c.setRequestProperty("Accept", "application/vnd.github+json");
                    if (c.getResponseCode() != 200) return;
                    String body;
                    try (Scanner s = new Scanner(c.getInputStream(), "UTF-8")) {
                        body = s.useDelimiter("\\A").hasNext() ? s.next() : "";
                    }
                    Matcher m = Pattern.compile("\"tag_name\"\\s*:\\s*\"([^\"]+)\"").matcher(body);
                    if (!m.find()) return;
                    int[] a = versionKey(m.group(1)), b = versionKey(mine);
                    if (a == null || b == null) return;
                    for (int i = 0; i < 3; i++) {
                        if (a[i] != b[i]) {
                            if (a[i] > b[i]) newVersion = m.group(1);
                            return;
                        }
                    }
                } catch (Exception e) {
                    // offline, or GitHub refused: no notice
                } finally {
                    checking.set(false);
                }
            }
        }).start();
    }

    /** The NEW VERSION notice's UPDATE card (horizon_play.c calls it, after the memory card is saved): the update
     *  screen takes over and this process ends, so the disc is not in use while it is replaced. */
    public void startUpdate() {
        BackgroundUpdate.suspend();   // the update screen goes on from what is downloaded
        runOnUiThread(new Runnable() {
            public void run() {
                startActivity(new Intent(HorizonActivity.this, UpdateActivity.class));
                finish();
            }
        });
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        checkTimer.post(checkAgain);
        BackgroundUpdate.start(this);
        // before Android 10 a file outside the app needs the storage permission: asked once
        if (Build.VERSION.SDK_INT < 29
            && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            SharedPreferences p = getSharedPreferences("horizon", MODE_PRIVATE);
            if (!p.getBoolean("askedStorage", false)) {
                p.edit().putBoolean("askedStorage", true).apply();
                requestPermissions(new String[] {Manifest.permission.WRITE_EXTERNAL_STORAGE}, 43);
            }
        }
    }

    public void backupCard(final String card) {
        new Thread(new Runnable() {
            public void run() {
                synchronized (backupLock) {
                    try {
                        writeBackup(card);
                    } catch (Exception e) {
                        android.util.Log.w("HorizonPlay", "memory card copy: " + e);
                    }
                }
            }
        }).start();
    }

    private void writeBackup(String card) throws java.io.IOException {
        if (Build.VERSION.SDK_INT < 29) {
            if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) return;
            File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS), BACKUP_DIR);
            dir.mkdirs();
            File target = new File(dir, BACKUP_NAME);
            SharedPreferences own = getSharedPreferences("horizon", MODE_PRIVATE);
            if (!own.getBoolean("backupOwned", false)) {   // another install's copy: kept aside, not overwritten
                if (target.exists())
                    target.renameTo(new File(dir, "Digimon World Horizon " + System.currentTimeMillis() / 1000 + ".mcd"));
                own.edit().putBoolean("backupOwned", true).apply();
            }
            File tmp = new File(dir, BACKUP_NAME + ".new");
            try (InputStream in = new FileInputStream(card); OutputStream out = new FileOutputStream(tmp)) {
                copy(in, out);
            }
            if (!tmp.renameTo(target)) throw new java.io.IOException("rename");
            return;
        }
        // Android 10 and later: the app's own entry in Documents, kept by its address; a new install makes a new one
        // (Android names it "... (1).mcd" next to the old one)
        SharedPreferences p = getSharedPreferences("horizon", MODE_PRIVATE);
        String known = p.getString("backupUri", null);
        if (known != null) {
            try (InputStream in = new FileInputStream(card);
                 OutputStream out = getContentResolver().openOutputStream(Uri.parse(known), "wt")) {
                copy(in, out);
                return;
            } catch (Exception gone) {
                // deleted by the player: a new one
            }
        }
        ContentValues v = new ContentValues();
        v.put(MediaStore.MediaColumns.DISPLAY_NAME, BACKUP_NAME);
        v.put(MediaStore.MediaColumns.MIME_TYPE, "application/octet-stream");
        v.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOCUMENTS + "/" + BACKUP_DIR);
        Uri uri = getContentResolver().insert(MediaStore.Files.getContentUri("external"), v);
        if (uri == null) throw new java.io.IOException("no entry in Documents");
        try (InputStream in = new FileInputStream(card); OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
            copy(in, out);
        }
        p.edit().putString("backupUri", uri.toString()).apply();
    }

    // ---- the menu's memory card export and import (horizon_play.c calls pickCard and reads cardResult) ----
    private static final int EXPORT = 41, IMPORT = 42;
    static volatile int cardResult;   // 0 waiting, 1 done, 2 failed, 3 cancelled
    private String cardFile, importFile;

    public void pickCard(final boolean export, String card, String importTo) {
        cardFile = card;
        importFile = importTo;
        cardResult = 0;
        runOnUiThread(new Runnable() {
            public void run() {
                Intent i = new Intent(export ? Intent.ACTION_CREATE_DOCUMENT : Intent.ACTION_OPEN_DOCUMENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType(export ? "application/octet-stream" : "*/*");
                if (export) i.putExtra(Intent.EXTRA_TITLE, BACKUP_NAME);
                if (Build.VERSION.SDK_INT >= 26)   // the picker opens where the copy is kept (a hint: it may not)
                    i.putExtra(DocumentsContract.EXTRA_INITIAL_URI, DocumentsContract.buildDocumentUri(
                        "com.android.externalstorage.documents", "primary:" + Environment.DIRECTORY_DOCUMENTS + "/" + BACKUP_DIR));
                try {
                    startActivityForResult(i, export ? EXPORT : IMPORT);
                } catch (Exception e) {
                    cardResult = 2;
                }
            }
        });
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != EXPORT && request != IMPORT) return;
        if (result != RESULT_OK || data == null || data.getData() == null) {
            cardResult = 3;
            return;
        }
        final Uri uri = data.getData();
        final boolean export = request == EXPORT;
        new Thread(new Runnable() {
            public void run() {
                try {
                    if (export) {
                        try (InputStream in = new FileInputStream(cardFile);
                             OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                            copy(in, out);
                        }
                    } else {
                        File tmp = new File(importFile + ".new");
                        try (InputStream in = getContentResolver().openInputStream(uri);
                             OutputStream out = new FileOutputStream(tmp)) {
                            copy(in, out);
                        }
                        if (!tmp.renameTo(new File(importFile))) throw new java.io.IOException("rename");
                    }
                    cardResult = 1;
                } catch (Exception e) {
                    cardResult = 2;
                }
            }
        }).start();
    }

    // ---- a screenshot or a diagnostics file for the player: copied into Pictures or Documents (horizon_play.c calls
    // exportFile; true when it is there). Android 10 and later need no permission; before that the storage one. ----
    public boolean exportFile(String path, boolean picture, String name, String mime) {
        try {
            String base = picture ? Environment.DIRECTORY_PICTURES : Environment.DIRECTORY_DOCUMENTS;
            if (Build.VERSION.SDK_INT < 29) {
                if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) return false;
                File dir = new File(Environment.getExternalStoragePublicDirectory(base), BACKUP_DIR);
                dir.mkdirs();
                File target = new File(dir, name);
                try (InputStream in = new FileInputStream(path); OutputStream out = new FileOutputStream(target)) {
                    copyAll(in, out);
                }
                android.media.MediaScannerConnection.scanFile(this, new String[] {target.getPath()}, new String[] {mime}, null);
                return true;
            }
            ContentValues v = new ContentValues();
            v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
            v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
            v.put(MediaStore.MediaColumns.RELATIVE_PATH, base + "/" + BACKUP_DIR);
            Uri uri = getContentResolver().insert(
                picture ? MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                        : MediaStore.Files.getContentUri("external"), v);
            if (uri == null) return false;
            try (InputStream in = new FileInputStream(path); OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                copyAll(in, out);
            }
            return true;
        } catch (Exception e) {
            android.util.Log.w("HorizonPlay", "export " + name + ": " + e);
            return false;
        }
    }

    private static void copyAll(InputStream in, OutputStream out) throws java.io.IOException {
        if (in == null || out == null) throw new java.io.IOException("no stream");
        byte[] b = new byte[65536];
        int n;
        while ((n = in.read(b)) > 0) out.write(b, 0, n);
    }

    private static void copy(InputStream in, OutputStream out) throws java.io.IOException {
        if (in == null || out == null) throw new java.io.IOException("no stream");
        byte[] b = new byte[65536];
        int n, total = 0;
        while ((n = in.read(b)) > 0 && total < (1 << 20)) {   // a memory card is 128 KB: a huge file is not one
            out.write(b, 0, n);
            total += n;
        }
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        checkTimer.removeCallbacks(checkAgain);
        // this activity has its own process: end it, so the next game starts the native side afresh
        android.os.Process.killProcess(android.os.Process.myPid());
    }
}
