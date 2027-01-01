package br.com.srstudio.solicitacoes;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.text.InputType;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.core.content.FileProvider;

import com.google.zxing.BarcodeFormat;
import com.journeyapps.barcodescanner.BarcodeCallback;
import com.journeyapps.barcodescanner.BarcodeResult;
import com.journeyapps.barcodescanner.DecoratedBarcodeView;
import com.journeyapps.barcodescanner.DefaultDecoderFactory;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.TimeZone;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** A promoção pelo celular: bipar ou fotografar os produtos, pôr preço, aprovar, conferir a gôndola e ver o que trocar. */
public final class ListsActivity extends Activity {
    private static final int CAMERA = 901, GALLERY = 902, ALLOW_SCAN = 903, ALLOW_PHOTO = 904, ALLOW_NOTICES = 905;
    private static final long EVERY = 10_000, SAME = 2_500;
    private static final String LIST = "lista", SHELF = "gondola";
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable again = () -> refresh();
    private SharedPreferences prefs;
    private Shell shell;
    private LinearLayout page, body;
    private TextView counter;
    private DecoratedBarcodeView camera;
    private ListBoard board = new ListBoard(new JSONObject());
    private ListBoard.Promo shown;  // a lista que está na tela, do jeito que foi aberta
    private List<StudioJob> jobs = new ArrayList<>();
    private String screen = "home", mode = LIST, group = "", campaign = "", dates = "", part = "", lastCode = "";
    private long lastAt;
    /** Produto, preço da etiqueta (gôndola), parte da planilha, promoção, Clube, limite e nome: os quatro últimos só nas cervejas da última. */
    private static final int CODE = 0, SEEN = 1, PART = 2, PROMO = 3, CLUB = 4, LIMIT = 5, NAME = 6, SIZE = 7;
    private final List<String[]> scans = new ArrayList<>();
    private final List<EditText[]> fields = new ArrayList<>();
    private boolean busy, visible, answered;
    private String drawn = "";  // o que o início já mostra: resposta igual não refaz a tela
    private int photosSent;
    private volatile int round;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        prefs = getSharedPreferences("sr_lists", MODE_PRIVATE);
        restoreDraft();
        try { board = new ListBoard(new JSONObject(prefs.getString("board", "{}"))); } catch (org.json.JSONException broken) { prefs.edit().remove("board").apply(); }
        showHome();
        if (state != null) { group = state.getString("group", group); campaign = state.getString("campaign", campaign); part = state.getString("part", part); photosSent = state.getInt("photos"); }  // depois do início: a volta da câmera precisa saber a promoção e a parte
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("group", group);
        state.putString("campaign", campaign);
        state.putString("part", part);
        state.putInt("photos", photosSent);
    }

    @Override protected void onResume() {
        super.onResume();
        visible = true;
        if (camera != null) camera.resume();
        if (page != null) refresh();
    }

    @Override protected void onPause() {
        visible = false;
        clock.removeCallbacks(again);
        if (camera != null) camera.pause();
        keepPrices();
        super.onPause();
    }

    @Override protected void onDestroy() {
        round++;
        worker.shutdownNow();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (busy) return;
        if (!"home".equals(screen)) { keepPrices(); showHome(); return; }
        super.onBackPressed();
    }

    // ---- Peças da tela --------------------------------------------------------------------
    private int dp(int value) { return PremiumUi.dp(this, value); }

    private void frame(String name, String heading, String detail, String words) {
        round++;
        screen = name;
        fields.clear();
        if (camera != null) { camera.pause(); camera = null; }
        shell = new Shell(this, heading, detail, "orders", "montador");
        page = shell.page;
        if ("scan".equals(name)) {
            camera = new DecoratedBarcodeView(this);
            camera.getBarcodeView().setDecoderFactory(new DefaultDecoderFactory(Arrays.asList(BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A, BarcodeFormat.UPC_E, BarcodeFormat.CODE_128, BarcodeFormat.ITF)));
            camera.setStatusText("Aponte para o código de barras");
            camera.decodeContinuous(new BarcodeCallback() {
                @Override public void barcodeResult(BarcodeResult result) { scanned(result.getText()); }
            });
            shell.above(camera, Math.min(dp(230), getResources().getDisplayMetrics().heightPixels * 36 / 100));
        }
        shell.tell(words);
        page.setFocusableInTouchMode(true);
        page.requestFocus();
        if (camera != null && visible) camera.resume();
    }

    private void add(LinearLayout place, View view, int top) { Shell.add(place, view, top); }

    private Button action(LinearLayout place, String text, String style, Runnable run, int top) {
        Button button = PremiumUi.button(this, text, style);
        button.setOnClickListener(view -> { if (!busy) run.run(); });
        add(place, button, top);
        return button;
    }

    /** Uma escolha entre várias: o texto do botão é só o nome. */
    private void option(LinearLayout place, String text, String kind, Runnable run) {
        Button button = Shell.choice(this, text, kind, PremiumUi.PRIMARY);
        button.setOnClickListener(view -> { if (!busy) run.run(); });
        add(place, button, 10);
    }

    private void row(String title, String detail, String kind, Runnable run, int top) {
        add(body, PremiumUi.row(this, title, detail, kind, PremiumUi.tone("montador"), view -> { if (!busy) run.run(); }), top);
    }

    private LinearLayout card(LinearLayout place, int top) {
        LinearLayout card = Shell.card(this);
        add(place, card, top);
        return card;
    }

    private EditText input(String hint, String value, boolean money, int length) {
        EditText input = new EditText(this);
        input.setText(value);
        input.setHint(hint);
        input.setTextSize(16);
        PremiumUi.field(input);
        input.setSingleLine(true);
        if (money) PremiumUi.decimal(input);
        else input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        input.setFilters(new android.text.InputFilter[] {new android.text.InputFilter.LengthFilter(length)});
        input.setContentDescription(hint);
        return input;
    }

    /** O campo com o nome pequeno dentro, que continua à vista depois de preenchido. Tocar em qualquer ponto escreve. */
    private View named(EditText input, String name) {
        android.widget.FrameLayout box = new android.widget.FrameLayout(this);
        input.setHint("");
        TextView label = PremiumUi.text(this, name, 12, PremiumUi.MUTED, true);
        label.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        int high = Math.round(16 * getResources().getDisplayMetrics().scaledDensity);
        input.setPadding(dp(10), dp(7) + high, dp(6), dp(7));
        input.setMinHeight(dp(58));
        input.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
        box.addView(input, new android.widget.FrameLayout.LayoutParams(-1, -2));
        android.widget.FrameLayout.LayoutParams place = new android.widget.FrameLayout.LayoutParams(-2, -2);
        place.setMargins(dp(10), dp(6), 0, 0);
        box.addView(label, place);
        return box;
    }

    private void heading(String text) { title(page, text); }

    private void post(int mine, Runnable run) {
        runOnUiThread(() -> { if (mine == round && !isFinishing() && !isDestroyed()) run.run(); });
    }

    private PosterApi api() { return new PosterApi(getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "")); }

    private static String fresh() { return UUID.randomUUID().toString().replace("-", "").substring(0, 12); }

    // ---- Início ------------------------------------------------------------------------------
    private void showHome() {
        if (scans.isEmpty()) group = campaign = part = dates = "";  // nada pendente: a próxima começa escolhendo a promoção
        frame("home", "Montar promoção", "Dos produtos à planilha pronta", "Buscando as listas do PC…");
        body = Shell.column(this);
        add(page, body, 0);
        drawn = "";
        drawHome();
        refresh();
    }

    private void refresh() {
        clock.removeCallbacks(again);
        final int mine = round;
        worker.execute(() -> {
            JSONObject found = null, known = null;
            String problem = "";
            try {
                PosterApi api = api();
                found = api.ask("GET", "/v1/jobs", null);
                known = api.ask("GET", "/v1/jobs/options", null);
            } catch (Exception error) { problem = PosterApi.words(error); }
            final JSONObject answer = found, choices = known;
            final String message = problem;
            post(mine, () -> {
                boolean late = !answered && !board.ready;
                answered = true;
                if (choices != null) {
                    board = new ListBoard(choices);
                    prefs.edit().putString("board", choices.toString()).apply();  // sem sinal, a última lista continua à vista
                    jobs = StudioJob.parse(answer);
                    if ("home".equals(screen)) {
                        String pc = StudioJob.pc(answer.optBoolean("online"), answer.isNull("seen_at") ? "" : LogActivity.moment(answer.optString("seen_at"), TimeZone.getDefault()));
                        if (answer.optBoolean("online")) shell.good(pc); else shell.warn(pc);
                        String now = choices + "|" + answer.opt("jobs");
                        if (!now.equals(drawn)) drawHome();
                        drawn = now;
                    }
                    NoticeJob.remember(this, board, jobs);
                } else if ("home".equals(screen)) {
                    shell.bad(message);
                    if (late) drawHome();
                }
                if (visible && "home".equals(screen)) clock.postDelayed(again, EVERY);
            });
        });
    }

    private void drawHome() {
        body.removeAllViews();
        if (!board.ready && !answered) {
            add(body, Shell.empty(this, "history", "montador", "Buscando as listas do PC…", ""), 2);
            return;
        }
        if (!board.ready) {
            LinearLayout card = Shell.empty(this, "monitor", "montador", "Falta ligar com o PC", "Para usar esta parte, o PC principal precisa do SR Studio Beta 2.0 ou mais novo, aberto e com o celular conectado.");
            action(card, "Tentar de novo", "", () -> { shell.tell("Buscando as listas do PC…"); refresh(); }, 14);
            add(body, card, 2);
            return;
        }
        boolean list = !scans.isEmpty() && LIST.equals(mode), shelf = !scans.isEmpty() && SHELF.equals(mode);
        String left = "Produtos lidos que você ainda não mandou";
        row(list ? "Continuar bipando (" + scans.size() + ")" : "Bipar produtos", list ? left : "Um atrás do outro, sem apertar nada", "scan", () -> openScan(LIST), 2);
        row("Foto do caderno", "O PC lê a folha e monta a lista", "orders", this::showNotebook, 10);
        row(shelf ? "Continuar a gôndola (" + scans.size() + ")" : "Conferir preço na gôndola", shelf ? left : "Compara a etiqueta com o sistema", "tag", () -> openScan(SHELF), 10);

        title(body, "LISTAS NO PC");
        if (board.promos.isEmpty()) add(body, Shell.empty(this, "orders", "montador", "Nenhuma lista aberta", "Bipe os produtos ou mande a foto do caderno para começar uma."), 6);
        for (ListBoard.Promo one : board.promos) {
            LinearLayout card = card(body, 10), line = new LinearLayout(this);
            Shell.tap(card, PremiumUi.PANEL, 16, () -> { if (!busy) showPromo(one.id); });
            TextView name = PremiumUi.text(this, one.title(), 17, PremiumUi.TEXT, true), go = PremiumUi.text(this, "›", 24, PremiumUi.MUTED, false);
            go.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            go.setPadding(dp(8), 0, 0, 0);
            line.setGravity(android.view.Gravity.CENTER_VERTICAL);
            line.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
            line.addView(go);
            card.addView(line);
            card.addView(PremiumUi.text(this, one.items.size() + (one.items.size() == 1 ? " produto" : " produtos") + (one.waiting > 0 ? ", " + one.waiting + " para escolher no PC" : ""), 13, PremiumUi.MUTED, false));
            if (!one.label().isEmpty()) card.addView(state(one));
        }

        int turn = board.swaps.size() + board.ended.size();
        if (turn > 0) {
            title(body, "NA LOJA");
            row("Trocar ou tirar (" + turn + ")", "Cartazes com preço antigo ou oferta vencida", "refresh", this::showSwaps, 6);
        }

        List<StudioJob> mine = new ArrayList<>();
        for (StudioJob job : jobs) if (job.mine && job.title.matches(Shell.LISTS) && mine.size() < 6) mine.add(job);
        if (!mine.isEmpty()) title(body, "O QUE VOCÊ MANDOU");
        for (StudioJob job : mine) {
            LinearLayout card = card(body, 8);
            card.addView(PremiumUi.text(this, job.title, 15, PremiumUi.TEXT, true));
            card.addView(PremiumUi.text(this, LogActivity.moment(job.createdAt, TimeZone.getDefault()), 13, PremiumUi.MUTED, false));
            card.addView(Shell.chip(this, job));
            if (!job.message.isEmpty()) add(card, PremiumUi.text(this, job.message, 14, "failed".equals(job.status) ? PremiumUi.DANGER : PremiumUi.TEXT, false), 8);
        }
        if (!NoticeJob.on(this)) action(body, "Avisar quando chegar lista ou resposta", "", this::askNotices, 22);
        else action(body, "Desligar os avisos", "", () -> { NoticeJob.set(this, false); drawHome(); }, 22);
    }

    /** Em que pé está a lista: o que falta fazer chama mais atenção do que o que já terminou. */
    private TextView state(ListBoard.Promo one) {
        switch (one.state) {
            case "preco": return Shell.chip(this, one.label(), PremiumUi.WARN, PremiumUi.WARN_SOFT);
            case "aprovar": return Shell.chip(this, one.label(), PremiumUi.PRIMARY, PremiumUi.PRIMARY_SOFT);
            default: return Shell.chip(this, "✓ " + one.label(), PremiumUi.OK, PremiumUi.OK_SOFT);
        }
    }

    private void title(LinearLayout place, String text) { add(place, PremiumUi.section(this, text), 20); }

    private void askNotices() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, ALLOW_NOTICES);
            return;
        }
        NoticeJob.set(this, true);
        drawHome();
        shell.good("Avisos ligados. O celular olha mais ou menos a cada 15 minutos.");
    }

    // ---- Bipar ---------------------------------------------------------------------------------
    private void openScan(String wanted) {
        if (!scans.isEmpty() && !wanted.equals(mode)) {
            new AlertDialog.Builder(this).setTitle("Começar outra?").setMessage("Você tem " + scans.size() + " itens lidos que ainda não foram mandados.")
                .setPositiveButton("Apagar e começar", (dialog, which) -> { scans.clear(); group = campaign = part = dates = ""; keepDraft(); openScan(wanted); }).setNegativeButton("Voltar", null).show();
            return;
        }
        mode = wanted;
        if (LIST.equals(mode) && board.parts && board.campaign(campaign) == null) { showChoose(false); return; }
        if (group.isEmpty()) group = fresh();
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.CAMERA}, ALLOW_SCAN);
            return;
        }
        showScan();
    }

    private void showScan() {
        boolean shelf = SHELF.equals(mode);
        frame("scan", shelf ? "Conferir a gôndola" : chosen() == null ? "Bipar produtos" : chosen().name, "", shelf ? "Bipe e escreva o preço da etiqueta. O PC compara com o CISS." : "Bipe um atrás do outro. Não precisa apertar nada.");
        counter = PremiumUi.text(this, "", 19, PremiumUi.TEXT, true);
        if (!shelf) showParts(this::showScan);
        add(page, counter, 12);
        if (!shelf && "cervejas".equals(part) && !board.beers.isEmpty()) {
            action(page, "Usar as da última (" + board.beers.size() + ")", "", this::useBeers, 10);
            add(page, PremiumUi.text(this, "De " + board.beersFrom + (MobileSession.can("prices") ? ", já com os preços." : "."), 13, PremiumUi.MUTED, false), 4);
        }
        action(page, "Escrever um produto", "", this::typeOne, 10);
        action(page, "Terminei", "main", () -> { if (scans.isEmpty()) shell.warn("Bipe pelo menos um produto."); else if (shelf || chosen() != null) sendScans(); else showFinish(); }, 10);
        body = Shell.column(this);
        add(page, body, 6);
        drawScans();
    }

    private void drawScans() {
        count();
        body.removeAllViews();
        for (String[] row : scans) put(row);
    }

    private void count() { counter.setText(scans.size() + (scans.size() == 1 ? " produto lido" : " produtos lidos")); }

    /** O último lido entra em cima, sem refazer as outras linhas. */
    private void put(String[] row) {
        LinearLayout line = new LinearLayout(this);
        line.setGravity(android.view.Gravity.CENTER_VERTICAL);
        line.setPadding(dp(14), dp(4), dp(4), dp(4));
        line.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 12));
        TextView words = PremiumUi.text(this, describe(row), 15, PremiumUi.TEXT, false);
        words.setMinHeight(dp(48));
        words.setGravity(android.view.Gravity.CENTER_VERTICAL);
        line.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        if (SHELF.equals(mode)) words.setOnClickListener(view -> askPrice(row));
        else if (parted() || !row[NAME].isEmpty()) words.setOnClickListener(view -> editRow(row));
        TextView remove = PremiumUi.text(this, "×", 24, PremiumUi.DANGER, false);
        remove.setGravity(android.view.Gravity.CENTER);
        remove.setBackground(PremiumUi.touch(this, PremiumUi.DANGER_SOFT, 10));
        remove.setContentDescription("Tirar " + (row[NAME].isEmpty() ? row[CODE] : row[NAME]));
        remove.setOnClickListener(view -> { scans.remove(row); keepDraft(); drawScans(); });
        line.addView(remove, new LinearLayout.LayoutParams(dp(48), dp(48)));
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.topMargin = dp(7);
        body.addView(line, 0, layout);
    }

    private void scanned(String code) {
        if (busy || code == null || !"scan".equals(screen)) return;
        code = code.trim();
        long now = android.os.SystemClock.elapsedRealtime();
        if (!code.matches("[0-9]{4,14}") || code.equals(lastCode) && now - lastAt < SAME) return;
        lastCode = code;
        lastAt = now;
        page.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS, HapticFeedbackConstants.FLAG_IGNORE_GLOBAL_SETTING);
        for (String[] row : scans) if (row[CODE].equals(code)) {
            shell.warn("Este já está na lista.");
            if (SHELF.equals(mode)) askPrice(row);
            return;
        }
        if (scans.size() >= 200) { shell.bad("São 200 por vez. Mande estes e comece outra leva."); return; }
        String[] row = fresh(code);
        scans.add(row);
        keepDraft();
        count();
        put(row);
        shell.good("Li " + code + (parted() && LIST.equals(mode) ? ", em " + chosen().nameOf(part) : "") + ".");
        if (SHELF.equals(mode)) askPrice(row);
    }

    private void askPrice(String[] row) {
        if (camera != null) camera.pause();
        EditText price = input("Preço na etiqueta", row[1], true, 10);
        LinearLayout box = new LinearLayout(this);
        box.setPadding(dp(20), dp(8), dp(20), 0);
        box.addView(price, new LinearLayout.LayoutParams(-1, -2));
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle(row[0]).setMessage("Sem preço, o PC só diz quanto deveria estar.").setView(box)
            .setPositiveButton("Pronto", null).setNegativeButton("Sem etiqueta", (made, which) -> row[1] = "").create();
        dialog.setOnDismissListener(made -> { keepDraft(); if ("scan".equals(screen)) { drawScans(); lastAt = android.os.SystemClock.elapsedRealtime(); if (camera != null && visible) camera.resume(); } });
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            try { row[1] = ListBoard.price(price.getText().toString()); dialog.dismiss(); }
            catch (IllegalArgumentException wrong) { price.setError(wrong.getMessage()); }
        });
        price.requestFocus();
        if (dialog.getWindow() != null) dialog.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE);
    }

    private void typeOne() {
        EditText name = input("Nome ou código", "", false, 100);
        LinearLayout box = new LinearLayout(this);
        box.setPadding(dp(20), dp(8), dp(20), 0);
        box.addView(name, new LinearLayout.LayoutParams(-1, -2));
        new AlertDialog.Builder(this).setTitle("Escrever um produto").setView(box).setNegativeButton("Cancelar", null).setPositiveButton("Pôr na lista", (dialog, which) -> {
            String value = StudioJob.clean(name.getText().toString(), 100);
            if (value.isEmpty() || !"scan".equals(screen)) return;
            if (SHELF.equals(mode) && !value.matches("[0-9]{4,14}")) { shell.bad("Na gôndola, use o código de barras."); return; }
            String[] row = fresh(value);
            scans.add(row);
            keepDraft();
            count();
            put(row);
        }).show();
    }

    // ---- Promoção e partes: Limpeza, Economia e Cervejas -------------------------------------------
    private ListBoard.Campaign chosen() { return LIST.equals(mode) || "photo".equals(screen) || "choose".equals(screen) ? board.campaign(campaign) : null; }

    private boolean parted() { return chosen() != null && !chosen().parts.isEmpty(); }

    private String[] fresh(String code) {
        String[] row = new String[SIZE];
        Arrays.fill(row, "");
        row[CODE] = code;
        if (LIST.equals(mode) && parted()) row[PART] = part;
        return row;
    }

    private String describe(String[] row) {
        StringBuilder made = new StringBuilder(row[NAME].isEmpty() ? row[CODE] : row[NAME]);
        if (!row[SEEN].isEmpty()) made.append("   R$ ").append(row[SEEN]);
        if (!row[PROMO].isEmpty()) made.append("\nPromoção ").append(row[PROMO]);
        if (!row[CLUB].isEmpty()) made.append(row[PROMO].isEmpty() ? "\nClube " : " · Clube ").append(row[CLUB]);
        if (!row[LIMIT].isEmpty()) made.append(" · ").append(row[LIMIT]);
        if (parted() && !chosen().nameOf(row[PART]).isEmpty()) made.append("\n").append(chosen().nameOf(row[PART]));
        return made.toString();
    }

    /** Antes de bipar ou fotografar: em qual promoção entra, uma nova ou uma lista que já está no PC. */
    private void showChoose(boolean photo) {
        frame("choose", "Qual promoção?", "", photo ? "Depois você escolhe a parte e tira a foto. A data o PC lê do caderno." : "Depois é só bipar.");
        for (ListBoard.Promo one : board.promos) if (!"salva".equals(one.state) && board.campaign(one.campaign) != null)
            option(page, "Juntar em " + one.title(), "orders", () -> begin(photo, one.id, one.campaign, ""));
        heading("LISTA NOVA");
        EditText when = photo ? null : validity();
        for (ListBoard.Campaign one : board.campaigns)
            option(page, one.name, "tag", () -> begin(photo, fresh(), one.id, when == null ? "" : when.getText().toString()));
    }

    private EditText validity() {
        add(page, PremiumUi.text(this, "Validade (opcional)", 13, PremiumUi.MUTED, true), 8);
        EditText when = input("Como 31/12 a 01/01", dates, false, 40);
        when.setContentDescription("Validade, como 31/12 a 01/01, opcional");
        add(page, when, 5);
        return when;
    }

    private void begin(boolean photo, String list, String which, String when) {
        group = list;
        campaign = which;
        dates = when;
        part = board.campaign(which).parts.isEmpty() ? "" : board.campaign(which).parts.get(0).id;
        if (photo) { photosSent = 0; screen = "photo"; showNotebook(); return; }
        keepDraft();
        openScan(LIST);
    }

    /** Os botões das partes; o marcado recebe o que for bipado ou fotografado. */
    private void showParts(Runnable redraw) {
        if (!parted()) return;
        LinearLayout line = new LinearLayout(this);
        for (ListBoard.Part one : chosen().parts) {
            boolean on = one.id.equals(part);
            Button button = PremiumUi.button(this, (on ? "✓ " : "") + one.name, on ? "main" : "");
            button.setTextSize(14);
            button.setSelected(on);
            button.setPadding(dp(4), 0, dp(4), 0);
            button.setContentDescription(one.name + (on ? ", marcada" : ""));
            button.setOnClickListener(view -> { if (!busy && !one.id.equals(part)) { part = one.id; keepDraft(); redraw.run(); } });
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -1, 1);
            layout.leftMargin = line.getChildCount() == 0 ? 0 : dp(8);
            line.addView(button, layout);
        }
        add(page, line, 2);
    }

    private void useBeers() {
        boolean prices = MobileSession.can("prices");
        int added = 0;
        for (ListBoard.Beer beer : board.beers) {
            boolean known = scans.size() >= 200;
            for (String[] row : scans) known |= row[CODE].equals(beer.code);
            if (known) continue;
            scans.add(new String[] {beer.code, "", "cervejas", prices ? beer.promo : "", prices ? beer.club : "", beer.limit, beer.name});
            added++;
        }
        keepDraft();
        drawScans();
        if (added == 0) shell.warn("Estas cervejas já estão na lista. Toque em uma para mudar o preço.");
        else shell.good(added + (added == 1 ? " cerveja entrou." : " cervejas entraram.") + " Toque em uma para mudar o preço.");
    }

    /** Muda a parte do produto e, nas cervejas da última, o preço. */
    private void editRow(String[] row) {
        if (camera != null) camera.pause();
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(8), dp(20), 0);
        android.widget.RadioGroup choices = new android.widget.RadioGroup(this);
        List<ListBoard.Part> parts = parted() ? chosen().parts : new ArrayList<>();
        for (int i = 0; i < parts.size(); i++) {
            android.widget.RadioButton one = new android.widget.RadioButton(this);
            one.setId(View.generateViewId());
            one.setText(parts.get(i).name);
            one.setTextSize(16);
            one.setTextColor(PremiumUi.TEXT);
            one.setMinHeight(dp(48));
            choices.addView(one);
            if (parts.get(i).id.equals(row[PART])) choices.check(one.getId());
        }
        box.addView(choices);
        boolean prices = !row[NAME].isEmpty() && MobileSession.can("prices");
        EditText[] fields = {input("Promoção", row[PROMO], true, 10), input("Clube", row[CLUB], true, 10), input("Limite", row[LIMIT], false, 12)};
        String[] names = {"PROMOÇÃO", "CLUBE", "LIMITE"};
        for (int i = 0; prices && i < 3; i++) add(box, named(fields[i], names[i]), 8);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(box);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle(row[NAME].isEmpty() ? row[CODE] : row[NAME]).setView(scroll).setPositiveButton("Pronto", null).setNegativeButton("Cancelar", null).create();
        dialog.setOnDismissListener(made -> { if ("scan".equals(screen)) { drawScans(); lastAt = android.os.SystemClock.elapsedRealtime(); if (camera != null && visible) camera.resume(); } });
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String[] values = {"", ""};
            for (int i = 0; prices && i < 2; i++) {
                try { values[i] = ListBoard.price(fields[i].getText().toString()); }
                catch (IllegalArgumentException wrong) { fields[i].setError(wrong.getMessage()); return; }
            }
            if (prices) { row[PROMO] = values[0]; row[CLUB] = values[1]; row[LIMIT] = StudioJob.clean(fields[2].getText().toString(), 12); }
            for (int i = 0; i < parts.size(); i++) if (((android.widget.RadioButton) choices.getChildAt(i)).isChecked()) row[PART] = parts.get(i).id;
            keepDraft();
            dialog.dismiss();
        });
    }

    /** Com o PC na Beta 2.0, a promoção ainda é escolhida no fim: uma nova ou uma lista que já está no PC. */
    private void showFinish() {
        frame("finish", "Para qual promoção?", "", scans.size() + (scans.size() == 1 ? " produto lido." : " produtos lidos."));
        for (ListBoard.Promo one : board.promos) if (!"salva".equals(one.state))
            option(page, "Juntar em " + one.title(), "orders", () -> { group = one.id; campaign = dates = ""; sendScans(); });
        heading("LISTA NOVA");
        EditText when = validity();
        for (ListBoard.Campaign one : board.campaigns) {
            option(page, one.name, "tag", () -> { campaign = one.id; dates = when.getText().toString(); if (board.promo(group) != null) group = fresh(); sendScans(); });
        }
    }

    private void sendScans() {
        boolean shelf = SHELF.equals(mode);
        String count = scans.size() + (scans.size() == 1 ? " produto" : " produtos");
        List<String[]> rows = new ArrayList<>();
        for (String[] row : scans) rows.add(shelf ? new String[] {row[CODE], row[SEEN]} : new String[] {row[CODE], row[PART], row[PROMO], row[CLUB], row[LIMIT]});
        send(shelf ? SHELF : LIST, (shelf ? "Gôndola: " : "Lista: ") + count, group, shelf ? "" : campaign, shelf ? "" : dates, rows, () -> {
            scans.clear();
            group = campaign = part = dates = "";
            keepDraft();
        });
    }

    // ---- Caderno ---------------------------------------------------------------------------------
    private void showNotebook() {
        if (!"photo".equals(screen)) {
            photosSent = 0;
            if (board.parts && (scans.isEmpty() || board.campaign(campaign) == null)) { showChoose(true); return; }
            group = scans.isEmpty() ? fresh() : group;
        }
        frame("photo", "Foto do caderno", "", "Uma folha por foto, de cima e com boa luz. O PC lê e monta a lista.");
        if (parted()) {
            showParts(this::showNotebook);
            add(page, PremiumUi.text(this, "A foto entra em " + chosen().nameOf(part) + ". Uma foto para cada parte.", 14, PremiumUi.MUTED, false), 8);
        }
        LinearLayout card = card(page, 12);
        card.setGravity(android.view.Gravity.CENTER_HORIZONTAL);
        card.addView(PremiumUi.badge(this, "orders", PremiumUi.tone("montador"), 56));
        if (photosSent > 0) add(card, Shell.note(this, "✓ " + photosSent + (photosSent == 1 ? " folha mandada." : " folhas mandadas.") + " Todas entram na mesma lista.", PremiumUi.OK, PremiumUi.OK_SOFT), 14);
        action(card, photosSent == 0 ? "Tirar foto" : "Tirar foto de outra folha", "main", this::openCamera, 14);
        action(card, "Escolher da galeria", "", this::openGallery, 10);
        if (photosSent > 0) action(card, "Terminei", "", this::showHome, 10);
    }

    private File shot() {
        File folder = new File(getCacheDir(), "flash");
        folder.mkdirs();
        return new File(folder, "caderno.jpg");
    }

    private void openCamera() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.CAMERA}, ALLOW_PHOTO);
            return;
        }
        shot().delete();
        Uri target = FileProvider.getUriForFile(this, getPackageName() + ".updates", shot());
        Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, target);
        intent.setClipData(ClipData.newRawUri("", target));
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        try { startActivityForResult(intent, CAMERA); }
        catch (ActivityNotFoundException missing) { shell.bad("Este aparelho não tem aplicativo de câmera. Use uma foto da galeria."); }
    }

    private void openGallery() {
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try { startActivityForResult(Intent.createChooser(intent, "Fotos do caderno"), GALLERY); }
        catch (ActivityNotFoundException missing) { shell.bad("Não achei um aplicativo de fotos neste aparelho."); }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        boolean yes = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
        if (request == ALLOW_SCAN) { if (yes) showScan(); else shell.bad("Sem permissão para a câmera não dá para bipar. Libere em Configurações do Android."); }
        else if (request == ALLOW_PHOTO) { if (yes) openCamera(); else shell.bad("Sem permissão para a câmera. Você pode usar uma foto da galeria."); }
        else if (request == ALLOW_NOTICES) { if (yes) askNotices(); else shell.bad("Sem permissão para avisos. Libere em Configurações do Android."); }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result != RESULT_OK) return;
        List<Uri> chosen = new ArrayList<>();
        if (request == CAMERA) chosen.add(FileProvider.getUriForFile(this, getPackageName() + ".updates", shot()));
        else if (request == GALLERY && data != null) {
            ClipData many = data.getClipData();
            for (int i = 0; many != null && i < many.getItemCount() && i < 12; i++) if (many.getItemAt(i).getUri() != null) chosen.add(many.getItemAt(i).getUri());
            if (chosen.isEmpty() && data.getData() != null) chosen.add(data.getData());
        }
        if (!chosen.isEmpty()) sendPhotos(chosen);
    }

    private void sendPhotos(List<Uri> chosen) {
        if (!"photo".equals(screen)) { screen = "photo"; showNotebook(); }
        busy = true;
        final int mine = round, before = photosSent;
        final String list = group, tag = chosen() == null ? "" : chosen().tagOf(part), into = parted() ? " (" + chosen().nameOf(part) + ")" : "";
        shell.dim(true);
        worker.execute(() -> {
            int sent = 0;
            String problem = "";
            for (Uri one : chosen) {
                final int number = sent + 1;
                post(mine, () -> shell.tell("Mandando a folha " + number + " de " + chosen.size() + "…"));
                byte[] data;
                try { data = PhotoFile.shrink(this, one, 2400); }
                catch (Exception | OutOfMemoryError unreadable) { problem = "Não consegui abrir uma das fotos. Tente outra."; break; }
                try { deliver(ListBoard.notebook(UUID.randomUUID().toString(), "Caderno: folha " + (before + number) + into, list, tag, data.length), data); }
                catch (Exception error) { problem = PosterApi.words(error); break; }
                sent++;
            }
            final int done = sent;
            final String message = problem;
            post(mine, () -> {
                busy = false;
                photosSent += done;
                showNotebook();
                if (!message.isEmpty()) shell.bad(message);
            });
        });
    }

    // ---- Preço e aprovação ------------------------------------------------------------------------
    private void showPromo(String id) {
        ListBoard.Promo one = board.promo(id);
        if (one == null) { showHome(); return; }
        shown = one;
        boolean prices = MobileSession.can("prices");
        frame("promo", one.name, one.days, prices ? "Escreva os preços e mande." : "");
        LinearLayout about = card(page, 2);
        about.addView(PremiumUi.text(this, one.items.size() + (one.items.size() == 1 ? " produto" : " produtos") + (one.waiting > 0 ? ", " + one.waiting + " para escolher no PC" : ""), 17, PremiumUi.TEXT, true));
        if (!one.label().isEmpty()) about.addView(state(one));
        TextView filled = PremiumUi.text(this, "", 14, PremiumUi.MUTED, false);
        if (prices) add(about, filled, 8);
        JSONObject typed = drafts().optJSONObject(id);
        String above = "";
        for (ListBoard.Item item : one.items) {
            if (!item.part.isEmpty() && !item.part.equals(above)) heading((above = item.part).toUpperCase(new java.util.Locale("pt", "BR")));
            LinearLayout card = card(page, 10);
            card.addView(PremiumUi.text(this, item.name, 16, PremiumUi.TEXT, true));
            if (!item.about().isEmpty()) card.addView(PremiumUi.text(this, item.about(), 13, PremiumUi.MUTED, false));
            if (!item.note.isEmpty()) add(card, Shell.note(this, "Confira: " + item.note, PremiumUi.DANGER, PremiumUi.DANGER_SOFT), 8);
            if (!prices) {
                String shown = (item.promo.isEmpty() ? "" : "Promoção " + item.promo) + (item.club.isEmpty() ? "" : (item.promo.isEmpty() ? "" : " · ") + "Clube " + item.club);
                add(card, PremiumUi.text(this, shown.isEmpty() ? "Sem preço ainda" : shown, 15, shown.isEmpty() ? PremiumUi.WARN : PremiumUi.PRIMARY, true), 6);
                continue;
            }
            JSONArray kept = typed == null ? null : typed.optJSONArray(item.id);
            EditText[] row = {input("Promoção", kept == null ? item.promo : kept.optString(0), true, 10), input("Clube", kept == null ? item.club : kept.optString(1), true, 10),
                input("Limite", kept == null ? item.limit : kept.optString(2), false, 12)};
            LinearLayout line = new LinearLayout(this);
            String[] names = {"PROMOÇÃO", "CLUBE", "LIMITE"};
            for (int i = 0; i < 3; i++) {
                LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -2, i == 2 ? 5 : 6);
                layout.leftMargin = i == 0 ? 0 : dp(7);
                line.addView(named(row[i], names[i]), layout);
            }
            add(card, line, 10);
            fields.add(row);
        }
        if (prices) {
            tally(filled);
            android.text.TextWatcher watch = new android.text.TextWatcher() {  // só troca o texto da contagem; nenhum campo é refeito
                @Override public void beforeTextChanged(CharSequence text, int start, int count, int after) { }
                @Override public void onTextChanged(CharSequence text, int start, int before, int count) { }
                @Override public void afterTextChanged(android.text.Editable text) { tally(filled); }
            };
            for (EditText[] row : fields) for (int i = 0; i < 2; i++) row[i].addTextChangedListener(watch);
            action(page, "Mandar os preços", "main", () -> sendPrices(one), 18);
        }
        if (MobileSession.can("approve") && "aprovar".equals(one.state)) action(page, "Aprovar esta promoção", prices ? "" : "main", () -> approve(one), 10);
        if (!prices && !MobileSession.can("approve")) add(page, PremiumUi.text(this, "Seu acesso só deixa ver. Quem põe preço ou aprova é definido nas contas da loja.", 13, PremiumUi.MUTED, false), 14);
    }

    private void tally(TextView place) {
        int done = 0;
        for (EditText[] row : fields) if (row[0].length() + row[1].length() > 0) done++;
        place.setText(done + " de " + fields.size() + " com preço");
    }

    private boolean changed(ListBoard.Promo one) {
        for (int i = 0; i < fields.size() && i < one.items.size(); i++) {
            ListBoard.Item item = one.items.get(i);
            EditText[] row = fields.get(i);
            if (!row[0].getText().toString().trim().equals(item.promo) || !row[1].getText().toString().trim().equals(item.club) || !row[2].getText().toString().trim().equals(item.limit)) return true;
        }
        return false;
    }

    private void sendPrices(ListBoard.Promo one) {
        List<String[]> rows = new ArrayList<>();
        boolean any = false;
        for (int i = 0; i < fields.size() && i < one.items.size(); i++) {
            EditText[] row = fields.get(i);
            String[] values = {one.items.get(i).id, "", "", StudioJob.clean(row[2].getText().toString(), 12)};
            for (int k = 0; k < 2; k++) {
                try { values[k + 1] = ListBoard.price(row[k].getText().toString()); }
                catch (IllegalArgumentException wrong) { row[k].setError(wrong.getMessage()); row[k].requestFocus(); shell.bad(wrong.getMessage()); return; }
            }
            any |= !values[1].isEmpty() || !values[2].isEmpty();
            rows.add(values);
        }
        if (!any) { shell.bad("Escreva pelo menos um preço."); return; }
        send("precos", "Preços de " + one.title(), one.id, "", "", rows, () -> forget(one.id));
    }

    private void approve(ListBoard.Promo one) {
        if (changed(one)) { shell.bad("Você mudou preços. Mande os preços primeiro e aprove depois."); return; }
        int doubts = 0;
        for (ListBoard.Item item : one.items) if (!item.note.isEmpty()) doubts++;
        new AlertDialog.Builder(this).setTitle("Aprovar " + one.name + "?").setMessage(one.items.size() + " produtos" + (one.days.isEmpty() ? "" : ", " + one.days) + "." + (doubts > 0 ? " Atenção: " + doubts + " com aviso em vermelho." : ""))
            .setPositiveButton("Aprovar", (dialog, which) -> {
                List<String[]> rows = new ArrayList<>();
                rows.add(new String[] {one.id});
                send("aprovar", "Aprovar " + one.title(), one.id, "", one.mark, rows, () -> { });
            }).setNegativeButton("Voltar", null).show();
    }

    // ---- Trocar e tirar -------------------------------------------------------------------------------
    private void showSwaps() {
        frame("swap", "Trocar ou tirar", "", "Marque o que já fez. A marca fica só neste aparelho; o PC tira da lista quando o cartaz novo é impresso.");
        if (!board.swaps.isEmpty()) heading("PREÇO MUDOU");
        for (ListBoard.Swap one : board.swaps) check(one.name + "\n" + (one.before.isEmpty() ? "" : "Era R$ " + one.before + ", ") + "agora R$ " + one.price, one.name + "|" + one.price);
        if (!board.ended.isEmpty()) heading("OFERTA QUE JÁ TERMINOU: TIRAR O CARTAZ");
        for (String one : board.ended) check(one, "fim|" + one);
    }

    private void check(String words, String key) {
        CheckBox box = new CheckBox(this);
        Shell.check(box);
        box.setText(words);
        String day = java.text.DateFormat.getDateInstance(java.text.DateFormat.SHORT).format(new java.util.Date());
        SharedPreferences done = getSharedPreferences("sr_lists_done", MODE_PRIVATE);
        box.setChecked(day.equals(done.getString(key, "")));
        box.setOnCheckedChangeListener((view, on) -> { if (on) done.edit().putString(key, day).apply(); else done.edit().remove(key).apply(); });
        add(page, box, 8);
    }

    // ---- Rascunhos: ligação ou falta de sinal não apaga o que foi feito -----------------------------------
    private void keepDraft() {
        try {
            JSONArray rows = new JSONArray();
            for (String[] row : scans) rows.put(new JSONArray(Arrays.asList(row)));
            prefs.edit().putString("scans", new JSONObject().put("mode", mode).put("group", group).put("campaign", campaign).put("part", part).put("dates", dates).put("rows", rows).toString()).apply();
        } catch (org.json.JSONException impossible) { shell.bad("Não consegui guardar o rascunho."); }
    }

    private void restoreDraft() {
        try {
            JSONObject kept = new JSONObject(prefs.getString("scans", "{}"));
            JSONArray rows = kept.optJSONArray("rows");
            for (int i = 0; rows != null && i < rows.length(); i++) {
                String[] row = new String[SIZE];
                for (int k = 0; k < SIZE; k++) row[k] = rows.getJSONArray(i).optString(k);  // o rascunho da Beta 14 só tinha os dois primeiros
                scans.add(row);
            }
            if (!scans.isEmpty()) {
                mode = kept.optString("mode", LIST);
                group = kept.optString("group");
                campaign = kept.optString("campaign");
                part = kept.optString("part");
                dates = kept.optString("dates");
            }
        } catch (org.json.JSONException broken) { scans.clear(); }
    }

    private JSONObject drafts() {
        try { return new JSONObject(prefs.getString("prices", "{}")); } catch (org.json.JSONException broken) { return new JSONObject(); }
    }

    private void keepPrices() {
        ListBoard.Promo one = "promo".equals(screen) ? shown : null;
        if (one == null || fields.isEmpty() || !changed(one)) return;
        try {
            JSONObject rows = new JSONObject();
            for (int i = 0; i < fields.size() && i < one.items.size(); i++) {
                JSONArray row = new JSONArray();
                for (EditText field : fields.get(i)) row.put(field.getText().toString().trim());
                rows.put(one.items.get(i).id, row);
            }
            JSONObject all = new JSONObject();
            JSONObject kept = drafts();
            for (ListBoard.Promo other : board.promos) if (kept.has(other.id)) all.put(other.id, kept.get(other.id));  // lista que saiu do PC leva o rascunho junto
            prefs.edit().putString("prices", all.put(one.id, rows).toString()).apply();
        } catch (org.json.JSONException impossible) { shell.bad("Não consegui guardar os preços digitados."); }
    }

    private void forget(String id) {
        JSONObject all = drafts();
        all.remove(id);
        prefs.edit().putString("prices", all.toString()).apply();
        fields.clear();
    }

    // ---- Envio ------------------------------------------------------------------------------------------------
    private void deliver(JSONObject order, byte[] data) throws Exception {
        PosterApi api = api();
        JSONObject answer = api.ask("POST", "/v1/jobs", order);
        if (!"sending".equals(answer.optString("status"))) return;
        api.upload(answer.getString("upload"), order.getJSONObject("file").getString("type"), data, percent -> { });
        api.ask("POST", "/v1/jobs/ready", new JSONObject().put("id", order.getString("id")));
    }

    private void send(String goal, String title, String list, String which, String date, List<String[]> rows, Runnable sent) {
        busy = true;
        shell.tell("Enviando…");
        shell.dim(true);
        final int mine = round;
        worker.execute(() -> {
            String problem = "";
            try {
                byte[] data = ListSheet.write(rows);
                deliver(ListBoard.order(UUID.randomUUID().toString(), goal, title, list, which, date, data.length), data);
            } catch (Exception error) { problem = PosterApi.words(error); }
            final String message = problem;
            post(mine, () -> {
                busy = false;
                shell.dim(false);
                if (message.isEmpty()) { sent.run(); showHome(); return; }
                shell.bad(message);
            });
        });
    }
}
