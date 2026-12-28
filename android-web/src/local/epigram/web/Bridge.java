package local.epigram.web;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.widget.Toast;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashMap;
import java.util.Map;

/** What the page cannot do itself: keep the list for good, save files to Downloads, ask for new versions. */
class Bridge {
    private static final Uri DOWNLOADS = Uri.parse("content://media/external/downloads");
    // Published releases only: drafts never show here.
    private static final String RELEASES_API = "https://api.github.com/repos/kozakusek/Epigram/releases/latest";
    private static final long HOUR = 60L * 60 * 1000;

    private final Activity activity;
    private final String token;
    private final SharedPreferences prefs;
    private final Map<Integer, Download> open = new HashMap<>();
    private int nextId = 1;
    private boolean asking;
    private long failedAt;

    private static class Download {
        Uri uri;
        OutputStream out;
    }

    Bridge(Activity activity, String token) {
        this.activity = activity;
        this.token = token;
        this.prefs = activity.getSharedPreferences("epigram", Context.MODE_PRIVATE);
    }

    @JavascriptInterface
    public String getList(String key) {
        return token.equals(key) ? prefs.getString("lists", "") : "";
    }

    @JavascriptInterface
    public void setList(String key, String text) {
        if (token.equals(key) && text != null) prefs.edit().putString("lists", text).commit();
    }

    @JavascriptInterface
    public synchronized int saveStart(String key, String name, String mime) {
        if (!token.equals(key)) return 0;
        ContentValues values = new ContentValues();
        String clean = name == null ? "" : name.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
        values.put("_display_name", clean.isEmpty() ? "file" : clean);
        if (mime != null && mime.contains("/")) values.put("mime_type", mime.split(";")[0].trim());
        values.put("is_pending", 1);
        ContentResolver resolver = activity.getContentResolver();
        Download download = new Download();
        try {
            download.uri = resolver.insert(DOWNLOADS, values);
            download.out = download.uri == null ? null : resolver.openOutputStream(download.uri);
        } catch (IOException | RuntimeException e) {
            download.out = null;
        }
        if (download.out == null) {
            if (download.uri != null) resolver.delete(download.uri, null, null);
            return 0;
        }
        open.put(nextId, download);
        return nextId++;
    }

    @JavascriptInterface
    public synchronized boolean saveChunk(String key, int id, String base64) {
        Download download = token.equals(key) ? open.get(id) : null;
        if (download == null) return false;
        try {
            download.out.write(Base64.decode(base64, Base64.DEFAULT));
            return true;
        } catch (IOException | IllegalArgumentException e) {
            return false;
        }
    }

    @JavascriptInterface
    public synchronized void saveEnd(String key, int id, boolean ok) {
        Download download = token.equals(key) ? open.remove(id) : null;
        if (download == null) return;
        try {
            download.out.close();
        } catch (IOException e) {
            ok = false;
        }
        ContentResolver resolver = activity.getContentResolver();
        if (ok) {
            ContentValues values = new ContentValues();
            values.put("is_pending", 0);
            resolver.update(download.uri, values, null, null);
        } else {
            resolver.delete(download.uri, null, null); // leave no partial files behind
        }
    }

    @JavascriptInterface
    public void toast(String key, final String text) {
        if (!token.equals(key)) return;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                Toast.makeText(activity, text, Toast.LENGTH_LONG).show();
            }
        });
    }

    @JavascriptInterface
    public String appVersion(String key) {
        if (!token.equals(key)) return "";
        try {
            return activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "";
        }
    }

    /**
     * The newest published version, such as "1.2.0", or "" if there is none. GitHub is asked at most once a
     * day, on another thread; meanwhile this answers "wait" and the page asks again a little later.
     */
    @JavascriptInterface
    public synchronized String latestVersion(String key) {
        if (!token.equals(key)) return "";
        long now = System.currentTimeMillis();
        String known = prefs.getString("latestVersion", "");
        if (now - prefs.getLong("versionChecked", 0) < 24 * HOUR || now - failedAt < HOUR) return known;
        if (!asking) {
            asking = true;
            new Thread(new Runnable() {
                @Override
                public void run() {
                    askGitHub();
                }
            }).start();
        }
        return "wait";
    }

    private void askGitHub() {
        String version = null;
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(RELEASES_API).openConnection();
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(15000);
            connection.setRequestProperty("Accept", "application/vnd.github+json");
            int code = connection.getResponseCode();
            if (code == 404) {
                version = ""; // nothing is published yet
            } else if (code == 200) {
                ByteArrayOutputStream body = new ByteArrayOutputStream();
                try (InputStream in = connection.getInputStream()) {
                    byte[] buffer = new byte[8192];
                    for (int n; (n = in.read(buffer)) > 0 && body.size() < 1000000; ) body.write(buffer, 0, n);
                }
                version = new JSONObject(body.toString("UTF-8")).optString("tag_name", "").replaceFirst("^v", "");
            }
        } catch (IOException | JSONException e) {
            version = null;
        } finally {
            if (connection != null) connection.disconnect();
        }
        synchronized (this) {
            asking = false;
            if (version == null) {
                failedAt = System.currentTimeMillis(); // offline: try again in an hour
            } else {
                prefs.edit().putString("latestVersion", version).putLong("versionChecked", System.currentTimeMillis()).apply();
            }
        }
    }
}
