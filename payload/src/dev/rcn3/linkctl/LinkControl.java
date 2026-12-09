package dev.rcn3.linkctl;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.os.Build;
import android.util.Log;

/**
 * Applies the region write on start and keeps it applied while the host
 * application is alive.
 *
 * A broadcast can switch mode at runtime:
 *   adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode fcc
 *   adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode ce
 *   adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode off
 *   adb shell am broadcast -a dev.rcn3.linkctl.CONTROL --es mode on
 */
public final class LinkControl {

    public static final String ACTION = "dev.rcn3.linkctl.CONTROL";
    public static final String PREFS = "linkctl";
    public static final String PREF_MODE = "mode";

    static final String MODE_FCC = "fcc";
    static final String MODE_CE = "ce";
    static final String MODE_OFF = "off";
    static final String MODE_ON = "on";

    private static final String TAG = "LinkCtl";

    private static final long FIRST_DELAY_MS = 3000;
    private static final long REPEAT_MS = 60000;
    private static final long FRAME_GAP_MS = 30;
    private static final long ROUND_GAP_MS = 200;
    private static final int ROUNDS = 2;

    private static volatile boolean started;
    private static volatile String mode = MODE_FCC;
    private static volatile String status = "starting";

    private LinkControl() {
    }

    public static void start(Context context) {
        if (started) {
            return;
        }
        synchronized (LinkControl.class) {
            if (started) {
                return;
            }
            Context app = context.getApplicationContext();
            if (app == null) {
                app = context;
            }
            currentContext = app;
            mode = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(PREF_MODE, MODE_FCC);
            started = true;
            register(app);
            startOverlay(app);
            Thread worker = new Thread(new Runnable() {
                @Override
                public void run() {
                    loop();
                }
            }, "linkctl");
            worker.setDaemon(true);
            worker.start();
        }
    }

    public static String getMode() {
        return mode;
    }

    public static String getStatus() {
        return status;
    }

    public static void setMode(Context context, String next) {
        if (MODE_OFF.equalsIgnoreCase(next)) {
            next = MODE_OFF;
        } else if (MODE_CE.equalsIgnoreCase(next)) {
            next = MODE_CE;
        } else {
            next = MODE_FCC;
        }
        mode = next;
        try {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .edit().putString(PREF_MODE, next).commit();
        } catch (Throwable ignored) {
        }
        if (!MODE_OFF.equals(next)) {
            new Thread(new Runnable() {
                @Override
                public void run() {
                    apply(MODE_FCC.equals(mode));
                }
            }, "linkctl-apply").start();
        }
    }

    private static void startOverlay(Context context) {
        try {
            if (android.provider.Settings.canDrawOverlays(context)) {
                context.startService(new Intent(context, OverlayService.class));
            }
        } catch (Throwable ignored) {
        }
    }

    private static void register(final Context context) {
        try {
            IntentFilter filter = new IntentFilter(ACTION);
            BroadcastReceiver receiver = new BroadcastReceiver() {
                @Override
                public void onReceive(Context ctx, Intent intent) {
                    String next = intent.getStringExtra("mode");
                    setMode(ctx, next);
                }
            };
            if (Build.VERSION.SDK_INT >= 33) {
                context.registerReceiver(receiver, filter, Context.RECEIVER_EXPORTED);
            } else {
                context.registerReceiver(receiver, filter);
            }
        } catch (Throwable t) {
            Log.w(TAG, "receiver: " + t);
        }
    }

    private static void loop() {
        sleep(FIRST_DELAY_MS);
        while (true) {
            if (!MODE_OFF.equals(mode)) {
                apply(MODE_FCC.equals(mode));
            }
            sleep(REPEAT_MS);
        }
    }

    static void apply(boolean fcc) {
        int hook;
        try {
            hook = HookGlue.INSTANCE.nativeApplyRegion(fcc);
        } catch (Throwable t) {
            hook = -2;
        }
        if (hook == 0) {
            status = (fcc ? "fcc" : "ce") + " armed (native hook)";
            Log.i(TAG, "burst " + status);
            return;
        }
        Log.i(TAG, "native hook unavailable (" + hook + "), using channels");
        java.util.List<Channel> candidates = Channels.candidates(currentContext);
        if (candidates.isEmpty()) {
            status = "no link";
            Log.i(TAG, "no link channel");
            sleep(1500);
            return;
        }
        final byte[] payload = fcc ? Region.FCC : Region.CE;
        int total = ROUNDS * 5;
        for (Channel channel : candidates) {
            try {
                if (channel.wraps()) {
                    for (byte[] frame : Region.bootstrap()) {
                        channel.send(frame);
                        sleep(FRAME_GAP_MS);
                    }
                }
                int sent = 0;
                for (int round = 0; round < ROUNDS; round++) {
                    for (byte[] frame : Region.burst(payload)) {
                        if (channel.send(frame)) {
                            sent++;
                        }
                        sleep(FRAME_GAP_MS);
                    }
                    if (round == 0) {
                        sleep(ROUND_GAP_MS);
                    }
                }
                status = (fcc ? "fcc" : "ce") + " " + sent + "/" + total + " " + channel.name();
                Log.i(TAG, "burst " + status);
                if (sent > 0) {
                    return;
                }
            } finally {
                channel.close();
            }
        }
    }

    private static volatile Context currentContext;

    private static void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
    }
}
