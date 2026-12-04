package org.jinquran.phone;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.AtomicFile;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final String INDEX = "file:///android_asset/index.html";
    private static final int PICK_MODEL = 1;

    static { System.loadLibrary("jin_phone"); }

    private static native byte[] generateNative(byte[] path, byte[] system, byte[] prompt, float temperature);
    private static native void cancelNative();

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private WebView web;
    private JSONObject config;
    private File model;
    private AtomicFile chats;
    private volatile boolean importing;
    private volatile boolean generating;
    private volatile String importError;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        try (InputStream input = getAssets().open("config.json")) {
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int read;
            while ((read = input.read(buffer)) != -1) output.write(buffer, 0, read);
            config = new JSONObject(new String(output.toByteArray(), StandardCharsets.UTF_8));
        } catch (Exception error) {
            throw new IllegalStateException("Missing app configuration", error);
        }

        model = new File(getFilesDir(), "jin-phone-model.gguf");
        chats = new AtomicFile(new File(getFilesDir(), "chats.json"));
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        web.getSettings().setBlockNetworkLoads(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !INDEX.equals(request.getUrl().toString());
            }
        });
        web.addJavascriptInterface(new Bridge(), "JinAndroid");
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xff050810);
        root.addView(web, new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(root);
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets edges = insets.getInsets(
                    android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.ime());
                view.setPadding(edges.left, edges.top, edges.right, edges.bottom);
                return insets;
            });
            root.requestApplyInsets();
        }
        web.loadUrl(INDEX);
    }

    private static byte[] utf8(String value) {
        return value.getBytes(StandardCharsets.UTF_8);
    }

    private void reply(int id, Object value, String error) {
        String encodedValue = value instanceof String ? JSONObject.quote((String) value)
            : String.valueOf(value);
        String encodedError = error == null ? "null" : JSONObject.quote(error);
        String result = "window.jinNativeReply(" + id + "," + encodedValue + "," + encodedError + ")";
        runOnUiThread(() -> {
            if (!isDestroyed()) web.evaluateJavascript(result, null);
        });
    }

    private final class Bridge {
        @JavascriptInterface public void request(String raw) {
            int id = 0;
            try {
                JSONObject message = new JSONObject(raw);
                id = message.getInt("id");
                dispatch(id, message);
            } catch (Exception error) {
                reply(id, null, error.getMessage());
            }
        }
    }

    private void dispatch(int id, JSONObject message) throws Exception {
        switch (message.getString("action")) {
            case "status":
                reply(id, new JSONObject().put("ready", model.isFile()).put("busy", importing)
                    .put("error", importError), null);
                break;
            case "download":
            case "import":
                runOnUiThread(() -> {
                    try {
                        if ("download".equals(message.optString("action"))) {
                            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(config.getString("url"))));
                        } else if (!importing && !model.exists()) {
                            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                            intent.addCategory(Intent.CATEGORY_OPENABLE);
                            intent.setType("*/*");
                            startActivityForResult(intent, PICK_MODEL);
                        }
                        reply(id, true, null);
                    } catch (Exception error) {
                        reply(id, null, error.getMessage());
                    }
                });
                break;
            case "cancel":
                cancelNative();
                reply(id, true, null);
                break;
            default:
                worker.execute(() -> runWorkerAction(id, message));
        }
    }

    private void runWorkerAction(int id, JSONObject message) {
        try {
            switch (message.getString("action")) {
                case "readChats":
                    reply(id, chats.getBaseFile().exists()
                        ? new String(chats.readFully(), StandardCharsets.UTF_8) : "", null);
                    break;
                case "writeChats":
                    FileOutputStream handle = chats.startWrite();
                    try {
                        handle.write(utf8(message.getString("content")));
                        chats.finishWrite(handle);
                    } catch (Exception error) {
                        chats.failWrite(handle);
                        throw error;
                    }
                    reply(id, true, null);
                    break;
                case "generate":
                    if (!model.isFile()) throw new IOException("Import the 2B model first.");
                    generating = true;
                    try {
                        byte[] result = generateNative(utf8(model.getAbsolutePath()), utf8(message.getString("system")),
                            utf8(message.getString("prompt")), (float) message.getDouble("temperature"));
                        String text = new String(result, 1, result.length - 1, StandardCharsets.UTF_8);
                        if (result[0] == 1) reply(id, text, null);
                        else reply(id, null, text.isEmpty() ? "Local inference failed." : text);
                    } finally {
                        generating = false;
                    }
                    break;
                default:
                    throw new IOException("Unknown app request.");
            }
        } catch (Exception error) {
            reply(id, null, error.getMessage());
        }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != PICK_MODEL || resultCode != RESULT_OK || data == null || data.getData() == null) return;
        importing = true;
        importError = null;
        Uri source = data.getData();
        worker.execute(() -> importModel(source));
    }

    private void importModel(Uri source) {
        File partial = new File(getFilesDir(), "jin-phone-model.part");
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream input = getContentResolver().openInputStream(source);
                 FileOutputStream output = new FileOutputStream(partial)) {
                if (input == null) throw new IOException("Could not read the selected file.");
                byte[] buffer = new byte[1024 * 1024];
                int read;
                while ((read = input.read(buffer)) != -1) {
                    digest.update(buffer, 0, read);
                    output.write(buffer, 0, read);
                }
            }
            StringBuilder checksum = new StringBuilder();
            for (byte value : digest.digest()) checksum.append(String.format("%02x", value & 0xff));
            if (!config.getString("sha256").contentEquals(checksum)) throw new IOException("This file is not the expected 2B GGUF. Download the linked file and try again.");
            if (!partial.renameTo(model)) throw new IOException("Could not save the verified model.");
        } catch (Exception error) {
            importError = error.getMessage();
        } finally {
            partial.delete();
            importing = false;
        }
    }

    @Override protected void onDestroy() {
        if (generating) cancelNative();
        worker.shutdown();
        web.removeJavascriptInterface("JinAndroid");
        web.destroy();
        super.onDestroy();
    }
}
