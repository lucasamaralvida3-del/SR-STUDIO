package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.LinearLayout;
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
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable tick = this::load;
    private LinearLayout list;
    private TextView status;
    private boolean working, visible, answered;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        LinearLayout page = ScreenUi.page(this);
        ScreenUi.frame(this, PremiumUi.header(this, "Meus pedidos", "O que virou cada cartaz pedido", "history", PremiumUi.tone("central"), true),
            ScreenUi.scroll(page), null);
        status = ScreenUi.notice(this);
        status.setTextSize(14);
        page.addView(status, new LinearLayout.LayoutParams(-1, -2));
        say("Conferindo com a loja…", true);
        list = ScreenUi.column(this);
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

    private void say(String message, boolean well) {
        if (!message.contentEquals(status.getText())) ScreenUi.say(status, message, well ? PremiumUi.PRIMARY : PremiumUi.WARN, well ? PremiumUi.PRIMARY_SOFT : PremiumUi.WARN_SOFT);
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
                boolean first = !answered;
                answered = true;
                if (orders != null) {
                    show(orders);
                    say("Atualiza sozinho enquanto esta tela está aberta.", true);
                } else {
                    if (first) show(null);
                    say(message + " Abaixo, o que este aparelho guardou.", false);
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
        if (rows.isEmpty()) {
            // Antes da resposta da loja, não dá para dizer que não há pedido.
            if (answered) ScreenUi.add(list, ScreenUi.empty(this, "Você ainda não pediu nenhum cartaz.", "Os pedidos feitos pelo aplicativo aparecem aqui.", "history", PremiumUi.tone("central")), 12);
            return;
        }
        for (PosterOrder row : rows) {
            LinearLayout.LayoutParams space = new LinearLayout.LayoutParams(-1, -2);
            space.topMargin = PremiumUi.dp(this, 10);
            list.addView(card(row), space);
        }
        ScreenUi.add(list, text("Segure o dedo em um pedido para copiar o protocolo.", 13, PremiumUi.MUTED, false, 0), 14);
    }

    private View card(PosterOrder row) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int side = PremiumUi.dp(this, 14);
        card.setPadding(side, side, side, side);
        card.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 16));
        card.addView(PremiumUi.text(this, row.name, 17, PremiumUi.TEXT, true));
        int mood = row.mood();
        LinearLayout.LayoutParams tag = new LinearLayout.LayoutParams(-2, -2);
        tag.topMargin = PremiumUi.dp(this, 7);
        tag.bottomMargin = PremiumUi.dp(this, 2);
        card.addView(ScreenUi.pill(this, row.live ? row.label() : ReceiptStore.label(row.status),
            mood == PosterOrder.GOOD ? PremiumUi.OK : mood == PosterOrder.BAD ? PremiumUi.DANGER : PremiumUi.PRIMARY,
            mood == PosterOrder.GOOD ? PremiumUi.OK_SOFT : mood == PosterOrder.BAD ? PremiumUi.DANGER_SOFT : PremiumUi.PRIMARY_SOFT), tag);
        if (!row.note.isEmpty()) card.addView(text("Motivo: " + row.note, 14, PremiumUi.TEXT, false, 3));
        card.addView(text(row.detail, 14, PremiumUi.MUTED, false, 5));
        card.addView(text(row.moment, 13, PremiumUi.MUTED, false, 4));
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
