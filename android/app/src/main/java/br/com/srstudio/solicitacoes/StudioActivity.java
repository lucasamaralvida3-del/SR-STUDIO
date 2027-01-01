package br.com.srstudio.solicitacoes;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DatePickerDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.core.content.FileProvider;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Pede ao PC da loja: encarte a partir da planilha, ou a foto de um produto com o fundo removido. */
public final class StudioActivity extends Activity {
    private static final int SHEET = 801, CAMERA = 802, GALLERY = 803, ALLOW_CAMERA = 804, ALLOW_NOTICES = 805;
    private static final long EVERY = 10_000;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable again = () -> refresh(false);
    private LinearLayout page, list;
    private TextView status;
    JSONObject options = new JSONObject();  // o teste no aparelho põe as escolhas do PC aqui
    private String screen = "list", campaign = "", city = "", model = "", jobId = "", fileName = "", product = "", code = "", title = "", date = "", tried = "";
    private boolean white = true, busy, visible, bestAlone, byCategory;
    private SheetRows sheet;
    private final Set<Integer> alone = new LinkedHashSet<>(), front = new LinkedHashSet<>();
    private EditText named;
    private byte[] file;
    private Bitmap picture;
    private volatile int round;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        showList();
        if (state != null) return;
        Uri shared = incoming(getIntent());
        if (shared != null) openSheet(shared);
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        Uri shared = incoming(intent);
        if (shared != null && !busy) openSheet(shared);
    }

    /** Planilha que chegou por "Compartilhar" de outro aplicativo, como o WhatsApp. */
    @SuppressWarnings("deprecation")
    private static Uri incoming(Intent intent) {
        if (intent == null || !Intent.ACTION_SEND.equals(intent.getAction())) return null;
        Uri uri = intent.getParcelableExtra(Intent.EXTRA_STREAM);
        return uri != null && "content".equals(uri.getScheme()) ? uri : null;
    }

    @Override protected void onResume() { super.onResume(); visible = true; if ("list".equals(screen) && list != null) refresh(false); }
    @Override protected void onPause() { visible = false; clock.removeCallbacks(again); super.onPause(); }

    @Override protected void onDestroy() {
        round++;
        worker.shutdownNow();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (busy) return;
        if ("themes".equals(screen) || "pick".equals(screen)) { showFlyer(); return; }
        if (!"list".equals(screen)) { showList(); return; }
        super.onBackPressed();
    }

    // ---- Peças da tela ------------------------------------------------------
    private int dp(int value) { return PremiumUi.dp(this, value); }

    private void frame(String name, String heading, String words, Runnable back) {
        round++;
        screen = name;
        named = null;
        clock.removeCallbacks(again);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(PremiumUi.BG);
        if (Build.VERSION.SDK_INT >= 35) scroll.setOnApplyWindowInsetsListener((view, insets) -> {
            android.graphics.Insets bars = insets.getInsets(android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.ime());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return insets;
        });
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(18), dp(16), dp(18), dp(28));
        scroll.addView(page);
        setContentView(scroll);
        action("Voltar", false, back, 0);
        add(PremiumUi.text(this, heading, 25, PremiumUi.TEXT, true), 14);
        status = PremiumUi.text(this, words, 14, PremiumUi.MUTED, false);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        add(status, 4);
        page.setFocusableInTouchMode(true);
        page.requestFocus();
    }

    private void add(View view, int top) {
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.topMargin = dp(top);
        page.addView(view, layout);
    }

    private Button action(String text, boolean primary, Runnable run, int top) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(text);
        button.setTextSize(15);
        button.setTextColor(primary ? PremiumUi.BG : PremiumUi.TEXT);
        button.setMinHeight(dp(50));
        button.setBackground(PremiumUi.touch(this, primary ? PremiumUi.PRIMARY : PremiumUi.PANEL, 14));
        button.setOnClickListener(view -> { if (!busy) run.run(); });
        add(button, top);
        return button;
    }

    private EditText field(String label, String value, String hint, int length) {
        add(PremiumUi.text(this, label, 13, PremiumUi.MUTED, false), 14);
        EditText input = new EditText(this);
        input.setText(value);
        input.setHint(hint);
        input.setTextSize(16);
        input.setTextColor(PremiumUi.TEXT);
        input.setHintTextColor(PremiumUi.MUTED);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        input.setFilters(new android.text.InputFilter[] {new android.text.InputFilter.LengthFilter(length)});
        input.setPadding(dp(14), dp(12), dp(14), dp(12));
        input.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 14));
        input.setContentDescription(label);
        add(input, 5);
        return input;
    }

    private interface Chosen { void run(String id, String name); }

    /** Um botão que mostra a escolha atual e abre a lista. */
    private void choice(String label, String first, String group, String current, Chosen chosen) {
        JSONArray rows = options.optJSONArray(group);
        int count = rows == null ? 0 : rows.length();
        String[] names = new String[count + 1], ids = new String[count + 1];
        names[0] = first;
        ids[0] = "";
        String shown = first;
        for (int i = 0; i < count; i++) {
            JSONObject row = rows.optJSONObject(i);
            ids[i + 1] = row == null ? "" : row.optString("id");
            names[i + 1] = row == null ? "" : row.optString("name");
            if (ids[i + 1].equals(current) && !current.isEmpty()) shown = names[i + 1];
        }
        add(PremiumUi.text(this, label, 13, PremiumUi.MUTED, false), 14);
        Button button = action(shown, false, () -> { }, 5);
        button.setContentDescription(label + ": " + shown);
        button.setOnClickListener(view -> new AlertDialog.Builder(this).setTitle(label).setItems(names, (dialog, at) -> {
            button.setText(names[at]);
            button.setContentDescription(label + ": " + names[at]);
            chosen.run(ids[at], names[at]);
        }).show());
    }

    private void post(int mine, Runnable run) {
        runOnUiThread(() -> { if (mine == round && !isFinishing() && !isDestroyed()) run.run(); });
    }

    private PosterApi api() { return new PosterApi(getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "")); }

    private static String words(Exception error) {
        return (error instanceof IllegalArgumentException || error instanceof IllegalStateException) && error.getMessage() != null
            ? error.getMessage() : "Sem acesso à internet. Confira a conexão e tente de novo.";
    }

    // ---- Lista --------------------------------------------------------------
    private void showList() {
        file = null;
        picture = null;
        jobId = tried = "";
        frame("list", "Pedir ao PC", "Buscando os pedidos…", this::finish);
        action("Criar encarte da planilha", true, this::pickSheet, 14);
        action("Foto do produto", false, this::showPhoto, 10);
        add(PremiumUi.text(this, "PEDIDOS", 12, PremiumUi.PRIMARY, true), 22);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        add(list, 0);
        refresh(true);
    }

    private void refresh(boolean first) {
        clock.removeCallbacks(again);
        final int mine = round;
        worker.execute(() -> {
            JSONObject found = null, known = null;
            String problem = "";
            try {
                PosterApi api = api();
                found = api.ask("GET", "/v1/jobs", null);
                if (first) known = api.ask("GET", "/v1/jobs/options", null);
            } catch (Exception error) { problem = words(error); }
            final JSONObject answer = found, choices = known;
            final String message = problem;
            post(mine, () -> {
                if (choices != null) options = choices;
                if (answer == null) status.setText(message);
                else {
                    status.setText(StudioJob.pc(answer.optBoolean("online"), answer.isNull("seen_at") ? "" : LogActivity.moment(answer.optString("seen_at"), TimeZone.getDefault())));
                    draw(StudioJob.parse(answer));
                }
                if (visible) clock.postDelayed(again, EVERY);
            });
        });
    }

    private void draw(List<StudioJob> jobs) {
        list.removeAllViews();
        if (jobs.isEmpty()) list.addView(PremiumUi.text(this, "Nenhum pedido ainda.", 14, PremiumUi.MUTED, false));
        for (StudioJob job : jobs) {
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setPadding(dp(16), dp(14), dp(16), dp(14));
            card.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 16));
            TextView name = PremiumUi.text(this, job.title, 17, PremiumUi.TEXT, true);
            PremiumUi.icon(this, name, "photo".equals(job.kind) ? "scan" : "flyer", PremiumUi.PRIMARY, 20, false);
            card.addView(name);
            card.addView(PremiumUi.text(this, job.label() + " · " + LogActivity.moment(job.createdAt, TimeZone.getDefault()) + (job.mine ? "" : " · " + job.who), 13,
                "failed".equals(job.status) ? 0xffff9c8f : "done".equals(job.status) ? 0xff6ee7b7 : PremiumUi.MUTED, false));
            if (!job.message.isEmpty()) card.addView(PremiumUi.text(this, job.message, 14, PremiumUi.TEXT, false));
            if (job.mine && job.waiting()) {
                TextView cancel = PremiumUi.text(this, "Cancelar pedido", 14, PremiumUi.PRIMARY, true);
                cancel.setPadding(0, dp(12), dp(20), dp(4));
                cancel.setOnClickListener(view -> new AlertDialog.Builder(this).setTitle("Cancelar este pedido?").setMessage(job.title)
                    .setPositiveButton("Cancelar pedido", (dialog, which) -> cancel(job)).setNegativeButton("Voltar", null).show());
                card.addView(cancel);
            } else if ("flyer".equals(job.kind) && "done".equals(job.status)) {
                card.setOnClickListener(view -> startActivity(new Intent(this, FlyersActivity.class).putExtra(FlyersActivity.OPEN, job.flyerId)));
                card.setBackground(PremiumUi.touch(this, PremiumUi.PANEL, 16));
                TextView see = PremiumUi.text(this, "Ver e compartilhar", 14, PremiumUi.PRIMARY, true);
                see.setPadding(0, dp(10), 0, 0);
                card.addView(see);
            }
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
            layout.topMargin = dp(10);
            list.addView(card, layout);
        }
        if (!NoticeJob.on(this)) {
            TextView bell = PremiumUi.text(this, "Avisar no celular quando ficar pronto", 14, PremiumUi.PRIMARY, true);
            bell.setPadding(0, dp(18), dp(20), dp(10));
            bell.setOnClickListener(view -> askNotices());
            list.addView(bell);
        }
    }

    private void askNotices() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, ALLOW_NOTICES);
            return;
        }
        NoticeJob.set(this, true);
        status.setText("Avisos ligados. O celular olha mais ou menos a cada 15 minutos; com esta tela aberta, aparece na hora.");
        refresh(false);
    }

    private void cancel(StudioJob job) {
        final int mine = round;
        worker.execute(() -> {
            String problem = "";
            try { api().ask("POST", "/v1/jobs/cancel", new JSONObject().put("id", job.id)); }
            catch (Exception error) { problem = words(error); }
            final String message = problem;
            post(mine, () -> { if (message.isEmpty()) refresh(false); else status.setText(message); });
        });
    }

    // ---- Encarte --------------------------------------------------------------
    private void pickSheet() {
        // Planilha vinda do WhatsApp costuma chegar sem o tipo certo; quem confere é o próprio arquivo.
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);
        try { startActivityForResult(intent, SHEET); }
        catch (ActivityNotFoundException missing) { status.setText("Não achei um aplicativo de arquivos neste aparelho."); }
    }

    private void openSheet(Uri source) {
        if (!MobileSession.can("flyers_make")) { status.setText("Seu acesso não inclui criar encarte. Fale com quem cuida das contas da loja."); return; }
        status.setText("Abrindo a planilha…");
        final int mine = round;
        worker.execute(() -> {
            byte[] data = null;
            SheetRows rows = null;
            JSONObject known = null;
            String found = "", problem = "";
            try {
                found = displayName(source);
                data = read(source);
                if (StudioJob.sheetType(found) == null) problem = "Escolha uma planilha do Excel (.xlsx). Se for .xls, salve como .xlsx antes.";
                else if (!StudioJob.looksLikeSheet(data)) problem = "Este arquivo não é uma planilha do Excel, ou está protegido com senha.";
            } catch (IllegalStateException large) { problem = large.getMessage(); }
            catch (Exception error) { problem = "Não consegui abrir este arquivo."; }
            if (problem.isEmpty()) {
                try { rows = SheetRows.read(data); } catch (Exception | StackOverflowError odd) { rows = null; }  // quem decide se ela serve é o PC
                // Planilha que chega direto do WhatsApp abre esta tela antes de a lista de encartes vir do PC.
                if (options.length() == 0) try { known = api().ask("GET", "/v1/jobs/options", null); } catch (Exception offline) { known = null; }
            }
            final SheetRows read = rows;
            final JSONObject choices = known;
            final byte[] opened = data;
            final String name = found, message = problem;
            post(mine, () -> {
                if (!message.isEmpty()) { status.setText(message); return; }
                file = opened;
                fileName = name;
                title = StudioJob.titleFrom(name);
                jobId = UUID.randomUUID().toString();
                campaign = city = model = date = "";
                if (choices != null) options = choices;
                sheet = read == null || read.rows.isEmpty() ? null : read;
                alone.clear();
                front.clear();
                bestAlone = byCategory = false;
                showFlyer();
            });
        });
    }

    private void showFlyer() {
        frame("flyer", "Criar encarte", sheet == null ? fileName : fileName + "\n" + sheet.rows.size() + " produtos", this::showList);
        int blank = sheet == null ? 0 : sheet.blank();
        boolean choices = options.optInt("flyer_choices") >= 1;
        if (blank > 0) add(PremiumUi.text(this, blank == sheet.rows.size() ? "Esta planilha ainda não tem nenhum preço de promoção."
            : blank + (blank == 1 ? " produto está sem preço de promoção e fica" : " produtos estão sem preço de promoção e ficam") + " fora do encarte.", 14, PremiumUi.PRIMARY, true), 10);
        named = field("Nome do encarte", title, "Ex. Terça Verde 15/12", 100);
        theme();
        if (choices && sheet != null) {
            add(PremiumUi.text(this, "Páginas individuais, com um produto só", 13, PremiumUi.MUTED, false), 14);
            action(bestAlone ? "As melhores ofertas" : alone.isEmpty() ? "Nenhuma" : count(alone.size()), false, this::chooseAlone, 5);
            add(PremiumUi.text(this, "Produtos em destaque, no lugar maior da página", 13, PremiumUi.MUTED, false), 14);
            action(front.isEmpty() ? "O PC escolhe as melhores ofertas" : count(front.size()), false, () -> new AlertDialog.Builder(this).setTitle("Produtos em destaque")
                .setItems(new String[] {"O PC escolhe as melhores ofertas", "Eu escolho"}, (dialog, at) -> { if (at == 0) { keepTitle(); front.clear(); showFlyer(); } else showPick(false); }).show(), 5);
        }
        if (choices) {
            CheckBox split = new CheckBox(this);
            split.setText("Dividir por categoria");
            split.setTextColor(PremiumUi.TEXT);
            split.setTextSize(15);
            split.setMinHeight(dp(48));
            split.setChecked(byCategory);
            split.setOnCheckedChangeListener((view, on) -> byCategory = on);
            add(split, 12);
        } else add(PremiumUi.text(this, options.length() == 0 ? "Sem resposta do PC agora. O encarte vai com as escolhas automáticas."
            : "Para escolher individuais, destaques e categorias, atualize o SR Studio do PC para a Beta 2.20.", 13, PremiumUi.MUTED, false), 14);
        choice("Modelo", "O modelo da campanha", "models", model, (id, name) -> model = id);
        choice("Cidade", "A que está na planilha", "cities", city, (id, name) -> city = id);
        add(PremiumUi.text(this, "Validade", 13, PremiumUi.MUTED, false), 14);
        Button day = action(date.isEmpty() ? "A que está na planilha" : date, false, () -> { }, 5);
        day.setOnClickListener(view -> {
            Calendar now = Calendar.getInstance();
            DatePickerDialog picker = new DatePickerDialog(this, (dialog, year, month, of) -> {
                date = String.format(Locale.ROOT, "%02d/%02d/%04d", of, month + 1, year);
                day.setText(date);
            }, now.get(Calendar.YEAR), now.get(Calendar.MONTH), now.get(Calendar.DAY_OF_MONTH));
            picker.setButton(DatePickerDialog.BUTTON_NEUTRAL, "A da planilha", (dialog, which) -> { date = ""; day.setText("A que está na planilha"); });
            picker.show();
        });
        action("Montar encarte", true, () -> {
            keepTitle();
            if (title.isEmpty()) { say("Dê um nome ao encarte."); return; }
            if (sheet != null && blank == sheet.rows.size()) { say("Espere a planilha com os preços: nesta, a coluna de promoção está vazia."); return; }
            JSONObject body;
            try { body = StudioJob.flyer(jobId, title, campaign, city, date, model, note(), fileName, StudioJob.sheetType(fileName), file.length); }
            catch (Exception impossible) { return; }
            send(body);
        }, 22);
        add(PremiumUi.text(this, MobileSession.can("approve") ? "O PC monta sozinho e o encarte aparece aqui, pronto para compartilhar."
            : "Quando ficar pronto, um Gestor aprova antes de aparecer para compartilhar.", 13, PremiumUi.MUTED, false), 10);
    }

    private static String count(int products) { return products == 1 ? "1 produto escolhido" : products + " produtos escolhidos"; }

    /** As escolhas para o PC; vazio quando ele ainda não as entende. */
    String note() { return options.optInt("flyer_choices") >= 1 ? StudioJob.note(byCategory, bestAlone, picked(alone), picked(front)) : ""; }

    private void keepTitle() { if (named != null) title = StudioJob.clean(named.getText().toString(), 100); }

    private void say(String words) {
        status.setText(words);
        page.requestChildFocus(status, status);
    }

    private List<SheetRows.Row> picked(Set<Integer> numbers) {
        List<SheetRows.Row> found = new ArrayList<>();
        if (sheet != null) for (SheetRows.Row row : sheet.rows) if (numbers.contains(row.number)) found.add(row);
        return found;
    }

    private void chooseAlone() {
        new AlertDialog.Builder(this).setTitle("Páginas individuais").setItems(new String[] {"Nenhuma", "As melhores ofertas", "Eu escolho"}, (dialog, at) -> {
            if (at == 2) { showPick(true); return; }
            keepTitle();
            alone.clear();
            bestAlone = at == 1;
            showFlyer();
        }).show();
    }

    // ---- Escolher o encarte pela figura -----------------------------------------
    private JSONObject campaignRow() {
        JSONArray rows = options.optJSONArray("campaigns");
        for (int i = 0; rows != null && i < rows.length(); i++) if (rows.optJSONObject(i) != null && campaign.equals(rows.optJSONObject(i).optString("id"))) return rows.optJSONObject(i);
        return null;
    }

    private Bitmap cover(String id) {
        if (!id.matches("[a-z0-9-]+")) return null;
        try (InputStream input = getAssets().open("encartes/" + id + ".webp")) { return BitmapFactory.decodeStream(input); }
        catch (java.io.IOException newer) { return null; }  // encarte mais novo que o aplicativo: aparece só com o nome
    }

    private void theme() {
        add(PremiumUi.text(this, "Encarte", 13, PremiumUi.MUTED, false), 14);
        JSONObject chosen = campaignRow();
        LinearLayout card = new LinearLayout(this);
        card.setGravity(android.view.Gravity.CENTER_VERTICAL);
        card.setPadding(dp(12), dp(10), dp(12), dp(10));
        card.setMinimumHeight(dp(50));
        card.setBackground(PremiumUi.touch(this, PremiumUi.PANEL, 14));
        Bitmap picture = chosen == null ? null : cover(campaign);
        if (picture != null) {
            ImageView view = new ImageView(this);
            view.setImageBitmap(picture);
            card.addView(view, new LinearLayout.LayoutParams(dp(64), dp(80)));
        }
        TextView words = PremiumUi.text(this, chosen == null ? "Descobrir pela planilha" : chosen.optString("name"), 15, PremiumUi.TEXT, true);
        words.setPadding(picture == null ? 0 : dp(12), 0, 0, 0);
        card.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        card.addView(PremiumUi.text(this, "Trocar", 14, PremiumUi.PRIMARY, true));
        card.setOnClickListener(view -> { if (!busy) showThemes(); });
        add(card, 5);
    }

    private void showThemes() {
        keepTitle();
        frame("themes", "Escolher o encarte", "Toque na figura.", this::showFlyer);
        action("Descobrir pela planilha", false, () -> { campaign = ""; showFlyer(); }, 12);
        Map<String, List<JSONObject>> groups = new LinkedHashMap<>();
        JSONArray rows = options.optJSONArray("campaigns");
        for (int i = 0; rows != null && i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row == null) continue;
            String group = row.optString("group", "Encartes");
            if (!groups.containsKey(group)) groups.put(group, new ArrayList<>());
            groups.get(group).add(row);
        }
        if (groups.isEmpty()) status.setText("O PC ainda não mandou a lista de encartes. Confira se o SR Studio está aberto.");
        int width = (getResources().getDisplayMetrics().widthPixels - dp(36) - dp(20)) / 3;
        for (Map.Entry<String, List<JSONObject>> group : groups.entrySet()) {
            add(PremiumUi.text(this, group.getKey(), 15, PremiumUi.PRIMARY, true), 20);
            LinearLayout line = null;
            for (int i = 0; i < group.getValue().size(); i++) {
                if (i % 3 == 0) { line = new LinearLayout(this); add(line, 10); }
                JSONObject row = group.getValue().get(i);
                String id = row.optString("id");
                LinearLayout card = new LinearLayout(this);
                card.setOrientation(LinearLayout.VERTICAL);
                card.setPadding(dp(3), dp(3), dp(3), dp(6));
                card.setBackground(PremiumUi.touch(this, id.equals(campaign) ? PremiumUi.PRIMARY : PremiumUi.PANEL, 10));
                Bitmap picture = cover(id);
                if (picture != null) {
                    ImageView view = new ImageView(this);
                    view.setImageBitmap(picture);
                    view.setScaleType(ImageView.ScaleType.FIT_CENTER);
                    card.addView(view, new LinearLayout.LayoutParams(-1, (width - dp(6)) * 5 / 4));
                }
                TextView name = PremiumUi.text(this, row.optString("name") + (row.optString("tag").isEmpty() ? "" : "\n" + row.optString("tag")), 11, id.equals(campaign) ? PremiumUi.BG : PremiumUi.TEXT, false);
                name.setGravity(android.view.Gravity.CENTER);
                name.setMaxLines(3);
                card.addView(name);
                card.setContentDescription(row.optString("name") + " " + row.optString("tag"));
                card.setOnClickListener(view -> { campaign = id; showFlyer(); });
                LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(width, -2);
                if (i % 3 > 0) layout.setMarginStart(dp(10));
                line.addView(card, layout);
            }
        }
    }

    // ---- Escolher produtos da planilha ------------------------------------------
    void showPick(boolean single) {
        keepTitle();
        Set<Integer> chosen = single ? alone : front, other = single ? front : alone, now = new LinkedHashSet<>(chosen);
        frame("pick", single ? "Páginas individuais" : "Produtos em destaque", single ? "Cada produto marcado ganha uma página só dele." : "Cabe um destaque em cada página. Os outros ficam no tamanho normal.", this::showFlyer);
        EditText search = field("Procurar", "", "Nome do produto", 60);
        Button done = action("", true, () -> {
            Set<Integer> left = new LinkedHashSet<>(other);
            left.removeAll(now);
            if (StudioJob.note(true, false, picked(now), picked(left)).length() > StudioJob.NOTE) { say("São produtos demais. Desmarque alguns."); return; }
            chosen.clear();
            chosen.addAll(now);
            other.removeAll(now);
            if (single) bestAlone = false;
            showFlyer();
        }, 12);
        Runnable tell = () -> done.setText(now.isEmpty() ? "Usar sem escolher nenhum" : "Usar " + (now.size() == 1 ? "este produto" : "estes " + now.size()));
        tell.run();
        List<CheckBox> boxes = new ArrayList<>();
        for (SheetRows.Row row : sheet.rows) {
            if (sheet.promo && row.price.isEmpty()) continue;
            CheckBox box = new CheckBox(this);
            box.setText(row.price.isEmpty() ? row.name : row.name + "\nR$ " + row.price);
            box.setTextColor(PremiumUi.TEXT);
            box.setTextSize(15);
            box.setMinHeight(dp(52));
            box.setChecked(now.contains(row.number));
            box.setOnCheckedChangeListener((view, on) -> { if (on) now.add(row.number); else now.remove(row.number); tell.run(); });
            boxes.add(box);
            add(box, 2);
        }
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence text, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence text, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                String wanted = SheetRows.search(text.toString());
                for (CheckBox box : boxes) box.setVisibility(SheetRows.search(box.getText().toString()).contains(wanted) ? View.VISIBLE : View.GONE);
            }
        });
    }

    // ---- Foto -------------------------------------------------------------------
    private void showPhoto() {
        if (jobId.isEmpty()) { jobId = UUID.randomUUID().toString(); product = code = ""; white = true; }
        frame("photo", "Foto do produto", "Use um fundo liso e boa luz. O PC recorta o produto e guarda no banco de fotos.", this::showList);
        if (picture != null) {
            ImageView view = new ImageView(this);
            view.setImageBitmap(picture);
            view.setAdjustViewBounds(true);
            view.setMaxHeight(dp(300));
            view.setContentDescription("Foto escolhida");
            add(view, 12);
        }
        EditText[] typed = new EditText[2];
        Runnable keep = () -> {
            if (typed[0] == null) return;
            product = StudioJob.clean(typed[0].getText().toString(), 120);
            code = StudioJob.clean(typed[1].getText().toString(), 30);
        };
        action(picture == null ? "Tirar foto" : "Tirar outra", picture == null, () -> { keep.run(); openCamera(); }, 14);
        action("Escolher da galeria", false, () -> { keep.run(); openGallery(); }, 10);
        if (picture == null) return;
        typed[0] = field("Produto, como está na planilha", product, "Ex. Café torrado 500 g", 120);
        typed[1] = field("Código (opcional, acerta mais)", code, "", 30);
        CheckBox cut = new CheckBox(this);
        cut.setText("Tirar o fundo da foto");
        cut.setTextColor(PremiumUi.TEXT);
        cut.setTextSize(15);
        cut.setChecked(white);
        cut.setOnCheckedChangeListener((view, on) -> white = on);
        add(cut, 12);
        action("Mandar para o PC", true, () -> {
            keep.run();
            if (product.isEmpty()) { status.setText("Diga de qual produto é a foto."); return; }
            JSONObject body;
            try { body = StudioJob.photo(jobId, product, code, white, file.length); }
            catch (Exception impossible) { return; }
            send(body);
        }, 16);
    }

    private File shot() {
        File folder = new File(getCacheDir(), "flash");
        folder.mkdirs();
        return new File(folder, "produto.jpg");
    }

    private void openCamera() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.CAMERA}, ALLOW_CAMERA);
            return;
        }
        shot().delete();
        Uri target = FileProvider.getUriForFile(this, getPackageName() + ".updates", shot());
        Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, target);
        intent.setClipData(ClipData.newRawUri("", target));
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        try { startActivityForResult(intent, CAMERA); }
        catch (ActivityNotFoundException missing) { status.setText("Este aparelho não tem aplicativo de câmera. Use uma foto da galeria."); }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == ALLOW_NOTICES) {
            if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) askNotices();
            else status.setText("Sem permissão para avisar. Dá para ligar nas configurações do Android.");
            return;
        }
        if (request != ALLOW_CAMERA) return;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) openCamera();
        else status.setText("Sem permissão para a câmera. Você pode usar uma foto da galeria.");
    }

    private void openGallery() {
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE);
        try { startActivityForResult(Intent.createChooser(intent, "Foto do produto"), GALLERY); }
        catch (ActivityNotFoundException missing) { status.setText("Não achei um aplicativo de fotos neste aparelho."); }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result != RESULT_OK) return;
        Uri chosen = data == null ? null : data.getData();
        if (request == SHEET && chosen != null) openSheet(chosen);
        else if (request == CAMERA) openPhoto(Uri.fromFile(shot()));
        else if (request == GALLERY && chosen != null) openPhoto(chosen);
    }

    /** Endireita e diminui para 2000 pixels: sobra qualidade para o encarte e o envio fica rápido no 4G. */
    private void openPhoto(Uri source) {
        if (!"photo".equals(screen)) showPhoto();
        status.setText("Abrindo a foto…");
        final int mine = round;
        worker.execute(() -> {
            Bitmap small = null;
            byte[] data = null;
            try {
                File local = "file".equals(source.getScheme()) ? shot() : new File(shot().getParentFile(), "original");
                if (!"file".equals(source.getScheme())) try (OutputStream output = new FileOutputStream(local)) { output.write(read(source)); }
                BitmapFactory.Options sizes = new BitmapFactory.Options();
                sizes.inJustDecodeBounds = true;
                BitmapFactory.decodeFile(local.getPath(), sizes);
                sizes.inSampleSize = 1;
                while (Math.max(sizes.outWidth, sizes.outHeight) / (sizes.inSampleSize * 2) >= 2000) sizes.inSampleSize *= 2;
                sizes.inJustDecodeBounds = false;
                Bitmap bitmap = BitmapFactory.decodeFile(local.getPath(), sizes);
                int turn = new android.media.ExifInterface(local.getPath()).getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION, 1);
                Matrix matrix = new Matrix();
                float scale = Math.min(1f, 2000f / Math.max(bitmap.getWidth(), bitmap.getHeight()));
                matrix.postScale(scale, scale);
                matrix.postRotate(turn == 6 ? 90 : turn == 3 ? 180 : turn == 8 ? 270 : 0);
                small = Bitmap.createBitmap(bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), matrix, true);
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                if (small.compress(Bitmap.CompressFormat.JPEG, 93, output)) data = output.toByteArray();
            } catch (Exception | OutOfMemoryError ignored) { }
            final Bitmap opened = small;
            final byte[] ready = data;
            post(mine, () -> {
                if (ready == null) { status.setText("Não consegui abrir esta foto. Tente outra."); return; }
                picture = opened;
                file = ready;
                jobId = UUID.randomUUID().toString();
                showPhoto();
            });
        });
    }

    // ---- Envio --------------------------------------------------------------------
    private void send(JSONObject body) {
        // Mudou alguma coisa depois de uma tentativa que falhou: é outro pedido, com outro número.
        if (!tried.isEmpty() && !tried.equals(body.toString())) {
            jobId = UUID.randomUUID().toString();
            try { body.put("id", jobId); } catch (org.json.JSONException impossible) { return; }
        }
        tried = body.toString();
        busy = true;
        status.setText("Enviando…");
        page.setAlpha(.6f);
        final int mine = round;
        final byte[] data = file;
        worker.execute(() -> {
            String problem = "";
            try {
                PosterApi api = api();
                JSONObject answer = api.ask("POST", "/v1/jobs", body);
                // Repetir o mesmo pedido depois de uma queda de internet continua de onde parou.
                if ("sending".equals(answer.optString("status"))) {
                    api.upload(answer.getString("upload"), body.getJSONObject("file").getString("type"), data,
                        percent -> post(mine, () -> status.setText("Enviando… " + percent + "%")));
                    api.ask("POST", "/v1/jobs/ready", new JSONObject().put("id", body.getString("id")));
                }
            } catch (Exception error) { problem = words(error); }
            final String message = problem;
            post(mine, () -> {
                busy = false;
                page.setAlpha(1f);
                if (message.isEmpty()) showList();
                else status.setText(message);
                if (!message.isEmpty()) page.requestChildFocus(status, status);
            });
        });
    }

    private String displayName(Uri source) {
        try (Cursor cursor = getContentResolver().query(source, new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst() && cursor.getString(0) != null) return StudioJob.clean(cursor.getString(0), 120);
        }
        return "";
    }

    private byte[] read(Uri source) throws Exception {
        try (InputStream input = getContentResolver().openInputStream(source)) {
            if (input == null) throw new java.io.IOException("Arquivo indisponível.");
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            byte[] buffer = new byte[65536];
            int count;
            while ((count = input.read(buffer)) != -1) {
                if (output.size() + count > StudioJob.MAX_FILE) throw new IllegalStateException("O arquivo passa de 15 MB.");
                output.write(buffer, 0, count);
            }
            return output.toByteArray();
        }
    }
}
