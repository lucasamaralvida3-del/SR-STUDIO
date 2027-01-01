package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/** Meus pedidos: o que virou cada cartaz pedido, com o motivo quando foi recusado. */
public final class HistoryActivity extends Activity {
    private static final long AGAIN = 20000;
    private static final int GREEN = Color.rgb(110, 214, 140), RED = Color.rgb(255, 138, 128);
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable tick = this::load;
    private LinearLayout list;
    private TextView status;
    private boolean working, visible;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(PremiumUi.BG);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            scroll.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets edges = insets.getInsets(android.view.WindowInsets.Type.systemBars());
                view.setPadding(edges.left, edges.top, edges.right, edges.bottom);
                return insets;
            });
        }
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        int side = PremiumUi.dp(this, 20);
        page.setPadding(side, side, side, side);
        scroll.addView(page);
        setContentView(scroll);
        Button back = PremiumUi.tile(this, "Voltar", "home", false);
        back.setOnClickListener(view -> finish());
        page.addView(back);
        page.addView(text("Meus pedidos", 28, PremiumUi.TEXT, true, 14));
        status = text("Conferindo com a loja…", 14, PremiumUi.MUTED, false, 4);
        page.addView(status);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        page.addView(list);
        show(null);
    }

    @Override protected void onResume() {
        super.onResume();
        visible = true;
        if (list != null) load();
    }

    @Override protected void onPause() {
        visible = false;
        clock.removeCallbacks(tick);
        super.onPause();
    }

    private TextView text(String value, int size, int color, boolean bold, int top) {
        TextView view = PremiumUi.text(this, value, size, color, bold);
        view.setPadding(0, PremiumUi.dp(this, top), 0, 0);
        return view;
    }

    private void load() {
        if (working) return;
        working = true;
        String connection = getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "");
        new Thread(() -> {
            JSONArray found = null;
            String problem = "";
            try { found = new PosterApi(connection).ask("GET", "/v1/poster-requests", null).getJSONArray("orders"); }
            catch (IllegalArgumentException | IllegalStateException refused) { problem = refused.getMessage(); }
            catch (Exception offline) { problem = "Sem internet agora."; }
            JSONArray orders = found;
            String message = problem;
            runOnUiThread(() -> {
                working = false;
                if (isFinishing() || isDestroyed()) return;
                if (orders != null) {
                    show(orders);
                    status.setText("Atualiza sozinho enquanto esta tela está aberta.");
                } else {
                    status.setText(message + " Abaixo, o que este aparelho guardou.");
                }
                clock.removeCallbacks(tick);
                if (visible) clock.postDelayed(tick, AGAIN);
            });
        }, "sr-mobile-orders").start();
    }

    private void show(JSONArray orders) {
        List<PosterOrder> rows = PosterOrder.merge(orders, ReceiptStore.all(getSharedPreferences("poster_requests", MODE_PRIVATE)),
            new PosterOrder.MomentOf() {
                @Override public String server(String value) { return LogActivity.moment(value, TimeZone.getDefault()); }
                @Override public String local(long time) { return new SimpleDateFormat("dd/MM HH:mm", Locale.ROOT).format(new Date(time)); }
            });
        list.removeAllViews();
        if (rows.isEmpty()) list.addView(text("Você ainda não pediu nenhum cartaz.", 16, PremiumUi.MUTED, false, 16));
        for (PosterOrder row : rows) {
            LinearLayout.LayoutParams space = new LinearLayout.LayoutParams(-1, -2);
            space.topMargin = PremiumUi.dp(this, 10);
            list.addView(card(row), space);
        }
    }

    private View card(PosterOrder row) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int side = PremiumUi.dp(this, 14);
        card.setPadding(side, side, side, side);
        card.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 16));
        card.addView(PremiumUi.text(this, row.name, 17, PremiumUi.TEXT, true));
        int mood = row.mood();
        card.addView(text(row.live ? row.label() : ReceiptStore.label(row.status), 15,
            mood == PosterOrder.GOOD ? GREEN : mood == PosterOrder.BAD ? RED : PremiumUi.PRIMARY, true, 4));
        if (!row.note.isEmpty()) card.addView(text("Motivo: " + row.note, 14, PremiumUi.TEXT, false, 3));
        card.addView(text(row.detail, 14, PremiumUi.MUTED, false, 5));
        card.addView(text(row.moment, 12, PremiumUi.MUTED, false, 4));
        card.setContentDescription(row.name + ". " + row.label());
        card.setOnLongClickListener(view -> {
            ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
            if (clipboard != null) {
                clipboard.setPrimaryClip(ClipData.newPlainText("Protocolo SR", row.id));
                Toast.makeText(this, "Protocolo copiado", Toast.LENGTH_SHORT).show();
            }
            return true;
        });
        return card;
    }
}
