package dev.rcn3.linkctl;

import android.app.Service;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.os.IBinder;
import android.provider.Settings;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.TextView;

/**
 * Small floating toggle on the flight screen.
 *
 * Shows the current region; a tap cycles worldwide (FCC) and Europe (CE).
 * Requires the overlay permission the host application already declares;
 * without it the service simply exits.
 */
public final class OverlayService extends Service {

    private WindowManager windowManager;
    private TextView view;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        if (!Settings.canDrawOverlays(this)) {
            stopSelf();
            return;
        }
        windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);
        view = new TextView(this);
        view.setText(label());
        view.setTextColor(0xFFFFFFFF);
        view.setBackgroundColor(0xAA000000);
        int pad = (int) (10 * getResources().getDisplayMetrics().density);
        view.setPadding(pad, pad / 2, pad, pad / 2);

        final WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.TOP | Gravity.START;
        params.x = pad;
        params.y = pad * 4;

        view.setOnTouchListener(new View.OnTouchListener() {
            private int startX;
            private int startY;
            private float touchX;
            private float touchY;

            @Override
            public boolean onTouch(View v, MotionEvent event) {
                switch (event.getAction()) {
                    case MotionEvent.ACTION_DOWN:
                        startX = params.x;
                        startY = params.y;
                        touchX = event.getRawX();
                        touchY = event.getRawY();
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        params.x = startX + (int) (event.getRawX() - touchX);
                        params.y = startY + (int) (event.getRawY() - touchY);
                        windowManager.updateViewLayout(view, params);
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (Math.abs(event.getRawX() - touchX) < 12
                                && Math.abs(event.getRawY() - touchY) < 12) {
                            cycle();
                        }
                        return true;
                    default:
                        return false;
                }
            }
        });

        try {
            windowManager.addView(view, params);
        } catch (Throwable ignored) {
            stopSelf();
        }
    }

    private String label() {
        return "ce".equals(LinkControl.getMode()) ? "CE" : "FCC";
    }

    private void cycle() {
        String next = "ce".equals(LinkControl.getMode())
                ? LinkControl.MODE_FCC : LinkControl.MODE_CE;
        LinkControl.setMode(this, next);
        view.setText(label());
    }

    @Override
    public void onDestroy() {
        if (view != null && windowManager != null) {
            try {
                windowManager.removeView(view);
            } catch (Throwable ignored) {
            }
        }
        super.onDestroy();
    }
}
