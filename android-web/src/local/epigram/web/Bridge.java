package local.epigram.web;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.widget.Toast;

import java.io.IOException;
import java.io.OutputStream;
import java.util.HashMap;
import java.util.Map;

/** What the page cannot do itself: keep the list for good and save files to Downloads. */
class Bridge {
    private static final Uri DOWNLOADS = Uri.parse("content://media/external/downloads");

    private final Activity activity;
    private final String token;
    private final SharedPreferences prefs;
    private final Map<Integer, Download> open = new HashMap<>();
    private int nextId = 1;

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
}
