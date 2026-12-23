package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/** Quem fez o quê na loja, para o Gestor e o Dono. */
public final class LogActivity extends Activity {
    private LinearLayout list;
    private TextView status;
    private Button more;
    private long last;
    private boolean working;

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
        page.addView(text("Registro da loja", 28, PremiumUi.TEXT, true, 14));
        page.addView(text("O que foi feito no aplicativo e no PC nos últimos seis meses.", 14, PremiumUi.MUTED, false, 4));
        status = text("Buscando…", 14, PremiumUi.GOLD, false, 12);
        page.addView(status);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        page.addView(list);
        more = PremiumUi.tile(this, "Ver mais antigos", "history", false);
        more.setVisibility(View.GONE);
        more.setOnClickListener(view -> load());
        LinearLayout.LayoutParams space = new LinearLayout.LayoutParams(-1, -2);
        space.topMargin = PremiumUi.dp(this, 14);
        page.addView(more, space);
        load();
    }

    private TextView text(String value, int size, int color, boolean bold, int top) {
        TextView view = PremiumUi.text(this, value, size, color, bold);
        view.setPadding(0, PremiumUi.dp(this, top), 0, 0);
        return view;
    }

    private void load() {
        if (working) return;
        working = true;
        more.setEnabled(false);
        String connection = getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "");
        new Thread(() -> {
            JSONArray found = null;
            String problem = "";
            try { found = new PosterApi(connection).log(last); }
            catch (Exception error) { problem = error.getMessage() == null ? "Sem internet. Tente de novo." : error.getMessage(); }
            JSONArray rows = found;
            String message = problem;
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                working = false;
                more.setEnabled(true);
                if (rows == null) { status.setText(message); status.setVisibility(View.VISIBLE); return; }
                for (int i = 0; i < rows.length(); i++) {
                    JSONObject row = rows.optJSONObject(i);
                    if (row == null) continue;
                    list.addView(card(row), cardSpace());
                    last = row.optLong("id");
                }
                status.setText("Nada anotado ainda.");
                status.setVisibility(list.getChildCount() == 0 ? View.VISIBLE : View.GONE);
                more.setVisibility(rows.length() == 100 ? View.VISIBLE : View.GONE);
            });
        }, "sr-mobile-log").start();
    }

    private LinearLayout.LayoutParams cardSpace() {
        LinearLayout.LayoutParams space = new LinearLayout.LayoutParams(-1, -2);
        space.topMargin = PremiumUi.dp(this, 10);
        return space;
    }

    private View card(JSONObject row) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int side = PremiumUi.dp(this, 14);
        card.setPadding(side, side, side, side);
        card.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 16));
        card.addView(PremiumUi.text(this, action(row.optString("action")), 16, PremiumUi.TEXT, true));
        String detail = row.optString("detail");
        if (!detail.isEmpty()) card.addView(text(detail, 14, PremiumUi.TEXT, false, 3));
        String who = row.optString("display_name");
        card.addView(text((who.isEmpty() ? "Este PC" : who) + " · " + moment(row.optString("at"), TimeZone.getDefault())
            + ("pc".equals(row.optString("source")) ? " · PC" : " · App"), 12, PremiumUi.MUTED, false, 5));
        return card;
    }

    static String action(String code) {
        switch (code) {
            case "login": return "Entrou";
            case "poster_request": return "Pediu cartaz";
            case "poster_approved": return "Aprovou cartaz";
            case "poster_rejected": return "Recusou cartaz";
            case "poster_printed": return "Imprimiu cartaz";
            case "price_changed": return "Mudou preço";
            case "sheet_imported": return "Importou planilha";
            case "flyer_exported": return "Exportou encarte";
            case "flyer_shared": return "Mandou encarte para o app";
            case "flyer_approved": return "Aprovou encarte";
            case "flyer_returned": return "Devolveu encarte";
            case "flyer_requested": return "Pediu encarte";
            case "photo_sent": return "Mandou foto de produto";
            case "user_created": return "Criou conta";
            case "user_changed": return "Mudou conta";
            case "user_disabled": return "Desativou conta";
            case "settings": return "Mudou ajuste";
            case "pin_changed": return "Trocou a própria senha";
            default: return code.replace('_', ' ');
        }
    }

    /** "2026-12-17T20:05:11.123+00:00" vira "17/12 17:05" no horário do aparelho. */
    static String moment(String value, TimeZone zone) {
        try {
            SimpleDateFormat input = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT);
            input.setTimeZone(TimeZone.getTimeZone("UTC"));
            Date date = input.parse(value.substring(0, 19));
            SimpleDateFormat output = new SimpleDateFormat("dd/MM HH:mm", Locale.ROOT);
            output.setTimeZone(zone);
            return output.format(date);
        } catch (Exception unknown) { return value; }
    }
}
