package local.epigram.web;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;

/** Telegram Web in its own window, with the Epigram userscript built in. */
public class MainActivity extends Activity {
    private static final String HOST = "web.telegram.org";
    private static final String START = "https://" + HOST + "/k/";
    private static final int PICK_FILE = 1;
    private static final int ASK_MEDIA = 2;
    private static final List<String> OUTSIDE = Arrays.asList("http", "https", "mailto", "tel", "tg");

    private WebView web;
    private String script;
    private ValueCallback<Uri[]> fileCallback;
    private PermissionRequest mediaRequest;
    private AlertDialog errorDialog;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        // Frames such as bot mini apps can see the bridge too, so every call needs a random token.
        String token = UUID.randomUUID().toString();
        script = readAsset("bridge.js").replace("%TOKEN%", token)
                .replace("/*%SCRIPT%*/", readAsset("epigram.user.js"));

        web = new WebView(this);
        setContentView(web);
        web.setBackgroundColor(0xFF212B36);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setAllowFileAccess(false);
        settings.setTextZoom(100);
        web.addJavascriptInterface(new Bridge(this, token), "EpigramBridge");
        web.setWebViewClient(new Client());
        web.setWebChromeClient(new Chrome());
        web.loadUrl(START);
    }

    private static boolean isTelegram(Uri uri) {
        return uri != null && "https".equals(uri.getScheme()) && HOST.equals(uri.getHost());
    }

    private void openOutside(Uri uri) {
        if (uri.getScheme() == null || !OUTSIDE.contains(uri.getScheme().toLowerCase())) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "No app can open this link", Toast.LENGTH_SHORT).show();
        }
    }

    private String readAsset(String name) {
        try (InputStream in = getAssets().open(name)) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
            return out.toString("UTF-8");
        } catch (IOException e) {
            throw new IllegalStateException("Missing file " + name, e);
        }
    }

    private class Client extends WebViewClient {
        // API 24+: only Telegram Web stays in the window, every other page goes to the browser.
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            // Frames inside the page, such as bot mini apps and video players, load as in a browser.
            if (isTelegram(uri) || !request.isForMainFrame()) return false;
            openOutside(uri);
            return true;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            if (isTelegram(Uri.parse(url))) view.evaluateJavascript(script, null);
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame()) showError(String.valueOf(error.getDescription()));
        }

        // API 26+: if the system kills the page engine to free memory, reopen instead of crashing.
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            recreate();
            return true;
        }
    }

    private void showError(String detail) {
        if (isFinishing() || (errorDialog != null && errorDialog.isShowing())) return;
        errorDialog = new AlertDialog.Builder(this)
                .setTitle("Cannot connect to Telegram Web")
                .setMessage(detail)
                .setCancelable(false)
                .setPositiveButton("Try again", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        web.loadUrl(START);
                    }
                })
                .setNegativeButton("Close", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        finish();
                    }
                })
                .show();
    }

    private class Chrome extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
            finishFilePick(null);
            fileCallback = callback;
            List<String> types = new ArrayList<>();
            for (String type : params.getAcceptTypes()) {
                for (String part : type.split(",")) {
                    if (part.contains("/")) types.add(part.trim());
                    else if (!part.trim().isEmpty()) types.add("*/*"); // extensions such as .jpg: show everything
                }
            }
            Intent intent = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(types.size() == 1 ? types.get(0) : "*/*")
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            if (types.size() > 1 && !types.contains("*/*")) {
                intent.putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]));
            }
            try {
                startActivityForResult(intent, PICK_FILE);
            } catch (ActivityNotFoundException e) {
                finishFilePick(null);
            }
            return true;
        }

        @Override
        public void onPermissionRequest(PermissionRequest request) {
            if (!isTelegram(request.getOrigin())) {
                request.deny();
                return;
            }
            List<String> missing = new ArrayList<>();
            for (String resource : request.getResources()) {
                String permission = permissionFor(resource);
                if (permission != null && checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
                    missing.add(permission);
                }
            }
            if (missing.isEmpty()) {
                grantMedia(request);
                return;
            }
            if (mediaRequest != null) mediaRequest.deny();
            mediaRequest = request;
            requestPermissions(missing.toArray(new String[0]), ASK_MEDIA);
        }

        @Override
        public void onPermissionRequestCanceled(PermissionRequest request) {
            if (request == mediaRequest) mediaRequest = null;
        }
    }

    private static String permissionFor(String resource) {
        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource)) return Manifest.permission.RECORD_AUDIO;
        if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(resource)) return Manifest.permission.CAMERA;
        return null;
    }

    /** Gives the page only the microphone and camera, and only those the user allowed. */
    private void grantMedia(PermissionRequest request) {
        List<String> granted = new ArrayList<>();
        for (String resource : request.getResources()) {
            String permission = permissionFor(resource);
            if (permission != null && checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) {
                granted.add(resource);
            }
        }
        if (granted.isEmpty()) request.deny();
        else request.grant(granted.toArray(new String[0]));
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        if (code != ASK_MEDIA || mediaRequest == null) return;
        PermissionRequest request = mediaRequest;
        mediaRequest = null;
        grantMedia(request);
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        if (code != PICK_FILE) return;
        List<Uri> picked = new ArrayList<>();
        if (result == RESULT_OK && data != null) {
            ClipData clip = data.getClipData();
            for (int i = 0; clip != null && i < clip.getItemCount(); i++) picked.add(clip.getItemAt(i).getUri());
            if (clip == null && data.getData() != null) picked.add(data.getData());
        }
        finishFilePick(picked.isEmpty() ? null : picked.toArray(new Uri[0]));
    }

    private void finishFilePick(Uri[] files) {
        if (fileCallback != null) fileCallback.onReceiveValue(files);
        fileCallback = null;
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else moveTaskToBack(true);
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onPause() {
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (errorDialog != null) errorDialog.dismiss();
        web.destroy();
        super.onDestroy();
    }
}
