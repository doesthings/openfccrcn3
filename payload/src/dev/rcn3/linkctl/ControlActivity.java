package dev.rcn3.linkctl;

import android.app.Activity;
import android.content.Context;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Small control screen: current mode, last burst result, and three
 * actions (weekly region, automatic mode off).
 *
 * Weekly mode re-applies automatically while the application runs.
 */
public final class ControlActivity extends Activity {

    private TextView status;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        LinkControl.start(this);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        root.setPadding(pad, pad, pad, pad);

        TextView title = new TextView(this);
        title.setText("RC link control");
        title.setTextSize(20);
        root.addView(title);

        status = new TextView(this);
        status.setPadding(0, pad, 0, pad);
        root.addView(status);

        root.addView(button("Weekly / FCC region", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                LinkControl.setMode(ControlActivity.this, LinkControl.MODE_FCC);
                refreshSoon();
            }
        }));
        root.addView(button("Europe / CE region", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                LinkControl.setMode(ControlActivity.this, LinkControl.MODE_CE);
                refreshSoon();
            }
        }));
        root.addView(button("Automatic off", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                LinkControl.setMode(ControlActivity.this, LinkControl.MODE_OFF);
                refreshSoon();
            }
        }));

        TextView note = new TextView(this);
        note.setPadding(0, pad, 0, 0);
        note.setText("Weekly mode is applied at flight-app start and "
                + "checked every minute while it runs. Use Europe to restore.");
        root.addView(note);

        setContentView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        refresh();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refresh();
    }

    private Button button(String label, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(label);
        button.setOnClickListener(listener);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        int margin = (int) (6 * getResources().getDisplayMetrics().density);
        params.setMargins(0, margin, 0, margin);
        button.setLayoutParams(params);
        return button;
    }

    private void refresh() {
        status.setText("Mode: " + LinkControl.getMode() + "\nStatus: " + LinkControl.getStatus());
    }

    private void refreshSoon() {
        new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
            @Override
            public void run() {
                refresh();
            }
        }, 800);
    }
}
