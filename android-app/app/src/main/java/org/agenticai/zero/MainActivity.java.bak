package org.agenticai.zero;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.agenticai.zero.data.LocalIpcSnapshotDataSource;
import org.agenticai.zero.data.MockSnapshotDataSource;
import org.agenticai.zero.data.RuntimeSnapshot;
import org.agenticai.zero.data.RuntimeSnapshotRepository;
import org.agenticai.zero.data.SnapshotDataSource;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Read-only Android dashboard for authenticated AAZ Runtime snapshots. */
public final class MainActivity extends Activity {
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService ioExecutor = Executors.newSingleThreadExecutor();
    private RuntimeSnapshotRepository repository;
    private LinearLayout content;
    private Button refreshButton;
    private TextView connectionLabel;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        repository = new RuntimeSnapshotRepository(
                new LocalIpcSnapshotDataSource(
                        BuildConfig.AAZ_RUNTIME_SOCKET_NAME,
                        BuildConfig.AAZ_RUNTIME_PEER_UID),
                new MockSnapshotDataSource("IPC_UNAVAILABLE"));
        buildScreen();
        refreshSnapshot();
    }

    @Override
    protected void onDestroy() {
        ioExecutor.shutdownNow();
        super.onDestroy();
    }

    private void buildScreen() {
        int pageColor = color(R.color.aaz_page);
        getWindow().setStatusBarColor(pageColor);
        getWindow().setNavigationBarColor(pageColor);
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                        | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(pageColor);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(20), dp(20), dp(20), dp(28));
        scroll.addView(content);
        scroll.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 35) {
                content.setPadding(
                        dp(20),
                        dp(20) + insets.getSystemWindowInsetTop(),
                        dp(20),
                        dp(28) + insets.getSystemWindowInsetBottom());
            }
            return insets;
        });

        TextView eyebrow = text("AAZ  /  PANEL LOKAL", 12, R.color.aaz_muted, true);
        eyebrow.setLetterSpacing(0.1f);
        content.addView(eyebrow);
        content.addView(text(
                getString(R.string.dashboard_title), 28, R.color.aaz_ink, true),
                margins(-1, -2, 0, 4, 0, 2));
        content.addView(text(
                getString(R.string.dashboard_subtitle), 15, R.color.aaz_muted, false),
                margins(-1, -2, 0, 0, 0, 18));

        LinearLayout connectionCard = card();
        LinearLayout statusRow = horizontal();
        connectionLabel = text(
                getString(R.string.runtime_not_connected),
                14, R.color.aaz_amber_fg, true);
        statusRow.addView(connectionLabel, new LinearLayout.LayoutParams(0, -2, 1));
        statusRow.addView(badge(getString(R.string.read_only_badge),
                R.color.aaz_green_bg, R.color.aaz_green_fg));
        connectionCard.addView(statusRow);
        content.addView(connectionCard);

        refreshButton = new Button(this);
        refreshButton.setText(R.string.refresh);
        refreshButton.setContentDescription(getString(R.string.refresh));
        refreshButton.setOnClickListener(view -> refreshSnapshot());
        content.addView(refreshButton, margins(-1, -2, 0, 8, 0, 12));
        setContentView(scroll);
    }

    private void refreshSnapshot() {
        if (refreshButton != null) {
            refreshButton.setEnabled(false);
            refreshButton.setText("Memuat…");
        }
        ioExecutor.execute(() -> {
            RuntimeSnapshot snapshot = repository.refresh();
            mainHandler.post(() -> {
                if (isFinishing() || isDestroyed()) {
                    return;
                }
                renderSnapshot(snapshot);
                refreshButton.setEnabled(true);
                refreshButton.setText(R.string.refresh);
            });
        });
    }

    private void renderSnapshot(RuntimeSnapshot snapshot) {
        if (content == null) {
            return;
        }
        while (content.getChildCount() > 5) {
            content.removeViewAt(content.getChildCount() - 1);
        }

        boolean connected = "RUNTIME".equals(snapshot.source);
        connectionLabel.setText(connected
                ? getString(R.string.source_runtime)
                : getString(R.string.source_mock));
        connectionLabel.setTextColor(color(
                connected ? R.color.aaz_green_fg : R.color.aaz_amber_fg));

        addSectionTitle("RUNTIME");
        addInfoCard("Koneksi", connected ? "Terhubung" : "Tidak terhubung",
                snapshot.connectionMessage);
        addInfoCard("Status Runtime", snapshot.runtimeState,
                "Waktu snapshot: " + snapshot.timestamp);

        addSectionTitle("AKTIVITAS");
        addInfoCard("Task aktif", String.valueOf(snapshot.activeTasks.size()),
                "Jumlah task terdaftar: " + snapshot.totalTaskCount);
        if (snapshot.activeTasks.isEmpty()) {
            addInfoCard("Task", getString(R.string.no_active_tasks),
                    connected ? "Tidak ada task berjalan." : "Data mock; belum ada koneksi.");
        } else {
            for (RuntimeSnapshot.TaskSummary task : snapshot.activeTasks) {
                addInfoCard(task.id, task.status, "Diperbarui: " + task.updatedAt);
            }
        }

        addSectionTitle("KESEHATAN PROVIDER");
        if (snapshot.providerStatus.isEmpty()) {
            addInfoCard("Provider", "UNKNOWN",
                    "Belum ada health status yang diterbitkan Runtime.");
        } else {
            for (String providerId : snapshot.providerStatus.keySet()) {
                RuntimeSnapshot.ProviderHealth provider =
                        snapshot.providerStatus.get(providerId);
                String updatedAt = provider.updatedAt == null
                        ? "Waktu pemeriksaan tidak tersedia."
                        : "Diperbarui: " + provider.updatedAt;
                addInfoCard(providerId, provider.status, updatedAt);
            }
        }

        addSectionTitle("ERROR STATE");
        if (snapshot.errorState == null) {
            addInfoCard("Runtime", "Tidak ada error terlapor.", "");
        } else {
            addInfoCard("Kode error", snapshot.errorState.code,
                    "Detail pesan internal tidak ditampilkan.");
        }

        TextView footer = text(
                "READ-ONLY · UI tidak menyediakan task, approval, atau write API.",
                12, R.color.aaz_muted, false);
        footer.setGravity(Gravity.CENTER);
        footer.setPadding(dp(8), dp(18), dp(8), dp(4));
        content.addView(footer);
    }

    private void addSectionTitle(String title) {
        TextView heading = text(title, 12, R.color.aaz_muted, true);
        heading.setLetterSpacing(0.09f);
        content.addView(heading, margins(-1, -2, 0, 17, 0, 8));
    }

    private void addInfoCard(String title, String value, String detail) {
        LinearLayout card = card();
        card.addView(text(title, 12, R.color.aaz_muted, true));
        card.addView(text(value, 16, R.color.aaz_ink, true),
                margins(-1, -2, 0, 5, 0, 0));
        if (detail != null && !detail.isEmpty()) {
            card.addView(text(detail, 13, R.color.aaz_muted, false),
                    margins(-1, -2, 0, 4, 0, 0));
        }
        content.addView(card);
    }

    private LinearLayout card() {
        LinearLayout result = new LinearLayout(this);
        result.setOrientation(LinearLayout.VERTICAL);
        result.setPadding(dp(15), dp(14), dp(15), dp(14));
        result.setBackground(shape(color(R.color.aaz_surface),
                Color.rgb(225, 231, 238), 15));
        result.setElevation(dp(1));
        result.setLayoutParams(margins(-1, -2, 0, 0, 0, 8));
        return result;
    }

    private LinearLayout horizontal() {
        LinearLayout result = new LinearLayout(this);
        result.setOrientation(LinearLayout.HORIZONTAL);
        result.setGravity(Gravity.CENTER_VERTICAL);
        return result;
    }

    private TextView badge(String value, int background, int foreground) {
        TextView result = text(value, 11, foreground, true);
        result.setGravity(Gravity.CENTER);
        result.setPadding(dp(10), dp(8), dp(10), dp(8));
        result.setBackground(shape(color(background), color(background), 20));
        result.setContentDescription(value);
        return result;
    }

    private TextView text(String value, int sizeSp, int colorResource, boolean bold) {
        TextView result = new TextView(this);
        result.setText(value);
        result.setTextSize(sizeSp);
        result.setTextColor(color(colorResource));
        result.setTypeface(Typeface.DEFAULT, bold ? Typeface.BOLD : Typeface.NORMAL);
        result.setLineSpacing(dp(2), 1.0f);
        return result;
    }

    private GradientDrawable shape(int fill, int stroke, int radiusDp) {
        GradientDrawable result = new GradientDrawable();
        result.setColor(fill);
        result.setCornerRadius(dp(radiusDp));
        result.setStroke(dp(1), stroke);
        return result;
    }

    private LinearLayout.LayoutParams margins(
            int width, int height, int left, int top, int right, int bottom) {
        LinearLayout.LayoutParams result = new LinearLayout.LayoutParams(width, height);
        result.setMargins(dp(left), dp(top), dp(right), dp(bottom));
        return result;
    }

    private int color(int resource) {
        return getResources().getColor(resource, getTheme());
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
