package com.nicholastoo.uihelper;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.Bundle;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * Started by android-dev with
 *   am instrument -w -e port N -e idle S -e token T com.nicholastoo.uihelper/.Server
 * It keeps one UiAutomation connection open and answers plain HTTP GETs on 127.0.0.1:N (reached through
 * `adb forward`). Every request must carry ?t=T, so other apps on the phone cannot read the screen.
 * It finishes after S seconds without a request, or on /quit, which frees UiAutomation for tests.
 */
public class Server extends Instrumentation {
    private static final int MAX_NODES = 4000;
    private int port = 7912;
    private long idleMs = 120_000;
    private String token = "";
    private int count;

    @Override
    public void onCreate(Bundle args) {
        super.onCreate(args);
        if (args != null) {
            try { port = Integer.parseInt(args.getString("port", "7912")); } catch (NumberFormatException ignored) { }
            try { idleMs = Long.parseLong(args.getString("idle", "120")) * 1000; } catch (NumberFormatException ignored) { }
            token = args.getString("token", "");
        }
        start();
    }

    @Override
    public void onStart() {
        Bundle result = new Bundle();
        if (token.length() < 16) {
            result.putString("error", "token missing");
            finish(1, result);
            return;
        }
        UiAutomation ua;
        try {
            ua = getUiAutomation(UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES);
            AccessibilityServiceInfo info = ua.getServiceInfo();
            info.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS
                    | AccessibilityServiceInfo.FLAG_INCLUDE_NOT_IMPORTANT_VIEWS
                    | AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
            ua.setServiceInfo(info);
        } catch (Throwable e) {
            result.putString("error", "UiAutomation unavailable: " + e);
            finish(1, result);
            return;
        }
        long last = System.currentTimeMillis();
        try (ServerSocket server = new ServerSocket(port, 8, InetAddress.getByName("127.0.0.1"))) {
            server.setSoTimeout(1000);
            while (System.currentTimeMillis() - last < idleMs) {
                Socket socket;
                try { socket = server.accept(); } catch (SocketTimeoutException e) { continue; }
                boolean keepGoing;
                try { keepGoing = handle(socket, ua); } catch (Throwable e) { keepGoing = true; }
                finally { try { socket.close(); } catch (IOException ignored) { } }
                last = System.currentTimeMillis();
                if (!keepGoing) break;
            }
        } catch (IOException e) {
            result.putString("error", e.toString());
        }
        finish(0, result);
    }

    private boolean handle(Socket socket, UiAutomation ua) throws IOException {
        socket.setSoTimeout(5000);
        BufferedReader in = new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
        String line = in.readLine();
        if (line == null) return true;
        for (String h = in.readLine(); h != null && !h.isEmpty(); h = in.readLine()) { /* skip headers */ }
        String[] parts = line.split(" ");
        String target = parts.length > 1 ? parts[1] : "/";
        String path = target.contains("?") ? target.substring(0, target.indexOf('?')) : target;
        String query = target.contains("?") ? target.substring(target.indexOf('?') + 1) : "";
        if (!token.equals(param(query, "t"))) { reply(socket, 403, "{\"error\":\"bad token\"}"); return true; }
        switch (path) {
            case "/ping": reply(socket, 200, "{\"ok\":true}"); return true;
            case "/quit": reply(socket, 200, "{\"ok\":true}"); return false;
            case "/nodes":
                long idle = 300;
                try { idle = Long.parseLong(param(query, "idle")); } catch (NumberFormatException ignored) { }
                reply(socket, 200, nodes(ua, idle));
                return true;
            default: reply(socket, 404, "{\"error\":\"not found\"}"); return true;
        }
    }

    private static String param(String query, String name) {
        for (String pair : query.split("&")) {
            int eq = pair.indexOf('=');
            if (eq > 0 && pair.substring(0, eq).equals(name)) return pair.substring(eq + 1);
        }
        return "";
    }

    private static void reply(Socket socket, int code, String body) throws IOException {
        byte[] data = body.getBytes(StandardCharsets.UTF_8);
        String head = "HTTP/1.0 " + code + " OK\r\nContent-Type: application/json\r\nContent-Length: " + data.length
                + "\r\nConnection: close\r\n\r\n";
        OutputStream out = socket.getOutputStream();
        out.write(head.getBytes(StandardCharsets.UTF_8));
        out.write(data);
        out.flush();
    }

    private String nodes(UiAutomation ua, long idleMs) {
        // Best effort: an animating screen (a moving map) never goes idle, so this only waits a little.
        if (idleMs > 0) try { ua.waitForIdle(100, idleMs); } catch (Exception ignored) { }
        count = 0;
        StringBuilder sb = new StringBuilder("{\"windows\":[");
        boolean first = true;
        List<AccessibilityWindowInfo> windows = null;
        try { windows = ua.getWindows(); } catch (Exception ignored) { }
        if (windows != null) {
            for (AccessibilityWindowInfo w : windows) {
                AccessibilityNodeInfo root = w.getRoot();
                if (root == null) continue;
                if (!first) sb.append(',');
                first = false;
                sb.append("{\"type\":").append(w.getType()).append(",\"layer\":").append(w.getLayer())
                        .append(",\"active\":").append(w.isActive()).append(",\"focused\":").append(w.isFocused())
                        .append(",\"pkg\":").append(str(root.getPackageName())).append(",\"nodes\":[");
                walk(root, 0, sb, new boolean[]{true});
                sb.append("]}");
            }
        }
        if (first) {
            AccessibilityNodeInfo root = ua.getRootInActiveWindow();
            if (root != null) {
                sb.append("{\"type\":1,\"layer\":0,\"active\":true,\"focused\":true,\"pkg\":")
                        .append(str(root.getPackageName())).append(",\"nodes\":[");
                walk(root, 0, sb, new boolean[]{true});
                sb.append("]}");
            }
        }
        sb.append("],\"truncated\":").append(count >= MAX_NODES).append('}');
        return sb.toString();
    }

    private void walk(AccessibilityNodeInfo node, int depth, StringBuilder sb, boolean[] first) {
        if (node == null || count >= MAX_NODES) return;
        if (!node.isVisibleToUser()) return;
        count++;
        Rect r = new Rect();
        node.getBoundsInScreen(r);
        if (!first[0]) sb.append(',');
        first[0] = false;
        sb.append("{\"d\":").append(depth)
                .append(",\"b\":[").append(r.left).append(',').append(r.top).append(',').append(r.right).append(',').append(r.bottom).append(']');
        CharSequence cls = node.getClassName();
        if (cls != null) {
            String c = cls.toString();
            sb.append(",\"c\":").append(str(c.substring(c.lastIndexOf('.') + 1)));
        }
        if (node.getText() != null && node.getText().length() > 0) sb.append(",\"t\":").append(str(node.getText()));
        if (node.getContentDescription() != null && node.getContentDescription().length() > 0)
            sb.append(",\"s\":").append(str(node.getContentDescription()));
        CharSequence hint = node.getHintText();
        if (hint != null && hint.length() > 0) sb.append(",\"h\":").append(str(hint));
        String id = node.getViewIdResourceName();
        if (id != null && !id.isEmpty()) sb.append(",\"i\":").append(str(id));
        if (node.isClickable() || node.isLongClickable()) sb.append(",\"k\":1");
        if (!node.isEnabled()) sb.append(",\"off\":1");
        if (node.isEditable()) sb.append(",\"ed\":1");
        if (node.isScrollable()) sb.append(",\"sc\":1");
        if (node.isCheckable()) sb.append(",\"ck\":").append(node.isChecked() ? 1 : 0);
        if (node.isSelected()) sb.append(",\"sel\":1");
        if (node.isFocused()) sb.append(",\"f\":1");
        if (node.isPassword()) sb.append(",\"pw\":1");
        sb.append('}');
        int n = node.getChildCount();
        for (int i = 0; i < n; i++) walk(node.getChild(i), depth + 1, sb, first);
    }

    private static String str(CharSequence value) {
        if (value == null) return "null";
        StringBuilder sb = new StringBuilder("\"");
        String s = value.toString();
        if (s.length() > 500) s = s.substring(0, 500) + "\u2026";
        for (int i = 0; i < s.length(); i++) {
            char ch = s.charAt(i);
            switch (ch) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (ch < 0x20) sb.append(String.format("\\u%04x", (int) ch)); else sb.append(ch);
            }
        }
        return sb.append('"').toString();
    }
}
