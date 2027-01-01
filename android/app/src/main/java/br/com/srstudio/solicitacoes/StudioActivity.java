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
    private final ExecutorService covers = Executors.newSingleThreadExecutor();  // as figuras não esperam a internet
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable again = () -> refresh(false);
    private Shell shell;
    private LinearLayout page, list;
    private String drawn;  // os pedidos que já estão na tela; nulo enquanto não chegou nenhuma resposta
    private int step, at;  // at: onde a pessoa estava na tela dos passos
    JSONObject options = new JSONObject();  // o teste no aparelho põe as escolhas do PC aqui
    private final Map<Integer, String> styles = new java.util.TreeMap<>();  // número do enunciado → encarte
    private String screen = "list", campaign = "", city = "", model = "", jobId = "", fileName = "", product = "", code = "", title = "", date = "", tried = "";
    private boolean white = true, busy, visible, bestAlone, byCategory;
    private SheetRows sheet;
    private final Set<Integer> alone = new LinkedHashSet<>(), front = new LinkedHashSet<>();
    private EditText named;
    private byte[] file;
    private StudioJob fixing;  // o encarte que está recebendo as fotos que faltavam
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
        covers.shutdownNow();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (busy) return;
        if ("themes".equals(screen) || "pick".equals(screen)) { showFlyer(); return; }
        if ("photo".equals(screen) && fixing != null) { showBare(fixing); return; }
        if (!"list".equals(screen)) { showList(); return; }
        super.onBackPressed();
    }

    // ---- Peças da tela ------------------------------------------------------
    private int dp(int value) { return PremiumUi.dp(this, value); }

    private void frame(String name, String heading, String detail, String words) {
        round++;
        screen = name;
        named = null;
        clock.removeCallbacks(again);
        boolean photo = "photo".equals(name);
        shell = new Shell(this, heading, detail, photo ? "scan" : "flyer", photo ? "biblioteca" : "encartes");
        page = shell.page;
        shell.tell(words);
        page.setFocusableInTouchMode(true);
        page.requestFocus();
    }

    private void add(View view, int top) { Shell.add(page, view, top); }

    private Button button(String text, String style, Runnable run) {
        Button button = PremiumUi.button(this, text, style);
        button.setOnClickListener(view -> { if (!busy) run.run(); });
        return button;
    }

    private EditText field(LinearLayout place, String label, String value, String hint, int length) {
        EditText input = new EditText(this);
        Shell.add(place, Shell.label(input, label), 12);
        input.setText(value);
        input.setHint(hint);
        input.setTextSize(16);
        PremiumUi.field(input);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        input.setFilters(new android.text.InputFilter[] {new android.text.InputFilter.LengthFilter(length)});
        Shell.add(place, input, 5);
        return input;
    }

    /** Um passo numerado: o que é, para que serve e, embaixo, a escolha de agora. */
    private LinearLayout step(String title, String words) {
        LinearLayout card = Shell.card(this), line = new LinearLayout(this), texts = Shell.column(this);
        line.setGravity(android.view.Gravity.CENTER_VERTICAL);
        TextView number = PremiumUi.text(this, String.valueOf(++step), 15, PremiumUi.ON_PRIMARY, true);
        number.setGravity(android.view.Gravity.CENTER);
        number.setBackground(PremiumUi.card(this, PremiumUi.PRIMARY, 15));
        number.setContentDescription("Passo " + step);
        line.addView(number, new LinearLayout.LayoutParams(dp(30), dp(30)));
        texts.setPadding(dp(12), 0, 0, 0);
        texts.addView(PremiumUi.text(this, title, 17, PremiumUi.TEXT, true));
        if (!words.isEmpty()) texts.addView(PremiumUi.text(this, words, 13, PremiumUi.MUTED, false));
        line.addView(texts, new LinearLayout.LayoutParams(0, -2, 1));
        card.addView(line);
        add(card, 12);
        return card;
    }

    /** A escolha de agora, por escrito, com o que tocar para mudar. Devolve o texto, para trocar depois. */
    private TextView chosen(LinearLayout card, String label, String value, String act, Runnable run) {
        LinearLayout line = new LinearLayout(this);
        line.setGravity(android.view.Gravity.CENTER_VERTICAL);
        line.setMinimumHeight(dp(52));
        line.setPadding(dp(12), dp(8), dp(12), dp(8));
        Shell.tap(line, PremiumUi.PRIMARY_SOFT, 12, () -> { if (!busy) run.run(); });
        TextView words = PremiumUi.text(this, value, 15, PremiumUi.TEXT, true);
        line.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        TextView go = PremiumUi.text(this, act + " ›", 14, PremiumUi.PRIMARY, true);
        go.setPadding(dp(10), 0, 0, 0);
        line.addView(go);
        line.setContentDescription(label + ": " + value + ". " + act);
        Shell.add(card, line, 10);
        return words;
    }

    private static void change(TextView words, String label, String value) {
        words.setText(value);
        ((View) words.getParent()).setContentDescription(label + ": " + value + ". Trocar");
    }

    private interface Chosen { void run(String id, String name); }

    /** A escolha atual, que abre a lista ao tocar. */
    private void choice(LinearLayout card, String label, String first, String group, String current, Chosen chosen) {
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
        Shell.add(card, PremiumUi.text(this, label, 13, PremiumUi.MUTED, true), 12);
        TextView[] words = new TextView[1];
        words[0] = chosen(card, label, shown, "Trocar", () -> new AlertDialog.Builder(this).setTitle(label).setItems(names, (dialog, at) -> {
            change(words[0], label, names[at]);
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
        fixing = null;
        jobId = tried = "";
        drawn = null;
        frame("list", "Encartes e fotos", "O PC da loja faz para você", "Buscando os pedidos…");

        LinearLayout make = Shell.card(this);
        make.addView(PremiumUi.text(this, "Encarte completo", 19, PremiumUi.TEXT, true));
        make.addView(PremiumUi.text(this, "Escolha a planilha da promoção, o estilo e os destaques. O PC monta tudo sozinho.", 14, PremiumUi.MUTED, false));
        Button sheets = button("Criar encarte da planilha", "main", this::pickSheet);
        sheets.setMinHeight(dp(56));
        Shell.add(make, sheets, 12);
        add(make, 2);

        LinearLayout shots = Shell.card(this);
        shots.addView(PremiumUi.text(this, "Um produto sem imagem boa? Fotografe: o PC tira o fundo e guarda.", 14, PremiumUi.MUTED, false));
        Shell.add(shots, button("Foto do produto", "", this::showPhoto), 10);
        add(shots, 12);

        add(PremiumUi.section(this, "PEDIDOS"), 20);
        list = Shell.column(this);
        add(list, 0);
        Shell.add(list, Shell.empty(this, "history", "ajustes", "Buscando os pedidos…", ""), 6);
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
                if (answer == null) {
                    shell.bad(message);
                    if (drawn == null) offline();
                } else {
                    String pc = StudioJob.pc(answer.optBoolean("online"), answer.isNull("seen_at") ? "" : LogActivity.moment(answer.optString("seen_at"), TimeZone.getDefault()));
                    if (answer.optBoolean("online")) shell.good(pc); else shell.warn(pc);
                    if (!String.valueOf(answer.opt("jobs")).equals(drawn)) draw(StudioJob.parse(answer));
                    drawn = String.valueOf(answer.opt("jobs"));
                }
                if (visible) clock.postDelayed(again, EVERY);
            });
        });
    }

    private void offline() {
        list.removeAllViews();
        LinearLayout card = Shell.empty(this, "refresh", "ajustes", "Não consegui ver os pedidos", "Os seus pedidos continuam guardados.");
        Shell.add(card, button("Tentar de novo", "", () -> refresh(true)), 14);
        Shell.add(list, card, 6);
    }

    void draw(List<StudioJob> jobs) {
        drawn = "";
        list.removeAllViews();
        if (jobs.isEmpty()) Shell.add(list, Shell.empty(this, "flyer", "encartes", "Nenhum pedido ainda", "Mande a planilha da promoção e acompanhe aqui."), 6);
        for (StudioJob job : jobs) Shell.add(list, card(job), 10);
        if (!NoticeJob.on(this)) Shell.add(list, button("Avisar no celular quando ficar pronto", "", this::askNotices), 18);
    }

    /** Um pedido: o que é, a situação em cor e palavra, e o que dá para fazer agora. */
    private LinearLayout card(StudioJob job) {
        LinearLayout card = Shell.card(this), line = new LinearLayout(this), words = Shell.column(this);
        boolean photo = "photo".equals(job.kind);
        line.addView(PremiumUi.badge(this, photo ? "scan" : "flyer", PremiumUi.tone(photo ? "biblioteca" : "encartes"), 42));
        words.setPadding(dp(12), 0, 0, 0);
        words.addView(PremiumUi.text(this, job.title, 16, PremiumUi.TEXT, true));
        words.addView(PremiumUi.text(this, LogActivity.moment(job.createdAt, TimeZone.getDefault()) + (job.mine ? "" : " · " + job.who), 13, PremiumUi.MUTED, false));
        words.addView(Shell.chip(this, job));
        line.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        card.addView(line);
        if (!job.message.isEmpty()) Shell.add(card, PremiumUi.text(this, job.message, 14, "failed".equals(job.status) ? PremiumUi.DANGER : PremiumUi.TEXT, false), 10);
        if (job.mine && job.waiting()) {
            Shell.add(card, button("Cancelar pedido", "danger", () -> new AlertDialog.Builder(this).setTitle("Cancelar este pedido?").setMessage(job.title)
                .setPositiveButton("Cancelar pedido", (dialog, which) -> cancel(job)).setNegativeButton("Voltar", null).show()), 12);
        } else if ("flyer".equals(job.kind) && "done".equals(job.status)) {
            Runnable open = () -> startActivity(new Intent(this, FlyersActivity.class).putExtra(FlyersActivity.OPEN, job.flyerId));
            Shell.tap(card, PremiumUi.PANEL, 16, open);
            if (!job.bare.isEmpty() && job.mine) {
                int count = job.bare.size();
                Shell.add(card, Shell.note(this, count == 1 ? "1 produto saiu sem foto." : count + " produtos saíram sem foto.", PremiumUi.WARN, PremiumUi.WARN_SOFT), 10);
                Shell.add(card, button(count == 1 ? "Colocar a foto" : "Colocar as fotos", "main", () -> showBare(job)), 10);
            }
            Shell.add(card, button("Ver e compartilhar", "", open), 12);
        }
        return card;
    }

    // ---- Fotos que faltaram ------------------------------------------------------
    /** Cada produto sem foto, com a câmera e a galeria ao lado; a foto vai direto para o PC. */
    void showBare(StudioJob job) {
        fixing = job;
        picture = null;
        frame("bare", "Produtos sem foto", job.title, "A foto vai para o PC, que tira o fundo e guarda para os próximos encartes.");
        final int mine = round;
        worker.execute(() -> {
            SentFlyer sent = SentFlyer.open(getFilesDir(), job.id);
            SheetRows rows = null;
            if (sent != null) try { rows = SheetRows.read(sent.sheet); } catch (Exception | StackOverflowError odd) { rows = null; }
            final SheetRows read = rows;
            post(mine, () -> drawBare(job, sent, read));
        });
    }

    private void drawBare(StudioJob job, SentFlyer sent, SheetRows rows) {
        List<String> names = new ArrayList<>();
        if (rows != null) for (SheetRows.Row row : rows.rows) if (job.bare.contains(row.number + "" + SheetRows.mark(row.name))) names.add(row.name);
        if (names.isEmpty()) {
            LinearLayout card = Shell.empty(this, "scan", "biblioteca", "Este pedido não está mais neste aparelho", job.message);
            Shell.add(card, button("Mandar uma foto", "main", () -> { fixing = null; jobId = ""; showPhoto(); }), 14);
            add(card, 12);
            return;
        }
        int ready = 0;
        for (String name : names) {
            boolean done = sent.has(name);
            if (done) ready++;
            LinearLayout card = Shell.card(this);
            card.addView(PremiumUi.text(this, name, 16, PremiumUi.TEXT, true));
            if (done) Shell.add(card, Shell.chip(this, "✓ Foto mandada", PremiumUi.OK, PremiumUi.OK_SOFT), 8);
            LinearLayout line = new LinearLayout(this);
            Button take = button(done ? "Tirar outra" : "Tirar foto", done ? "" : "main", () -> { aim(name); openCamera(); });
            Button pick = button("Da galeria", "", () -> { aim(name); openGallery(); });
            take.setContentDescription(take.getText() + " de " + name);
            pick.setContentDescription("Foto da galeria de " + name);
            line.addView(take, new LinearLayout.LayoutParams(0, -2, 1));
            LinearLayout.LayoutParams beside = new LinearLayout.LayoutParams(0, -2, 1);
            beside.setMarginStart(dp(10));
            line.addView(pick, beside);
            Shell.add(card, line, 12);
            add(card, 12);
        }
        if (job.bare.size() > names.size()) add(PremiumUi.text(this, "Há mais produtos sem foto do que esta lista mostra.", 13, PremiumUi.MUTED, false), 12);
        final int sentNow = ready, all = names.size();
        shell.foot(button("Montar de novo com as fotos", "main", () -> {
            if (sentNow == 0) { shell.bad("Mande a foto de pelo menos um produto antes."); return; }
            if (sentNow == all) { again(sent); return; }
            new AlertDialog.Builder(this).setTitle("Montar de novo?").setMessage((all - sentNow == 1 ? "1 produto ainda está" : (all - sentNow) + " produtos ainda estão") + " sem foto.")
                .setPositiveButton("Montar assim", (dialog, which) -> again(sent)).setNegativeButton("Voltar", null).show();
        }));
    }

    private void aim(String name) {
        jobId = UUID.randomUUID().toString();
        product = name;
        code = "";
        white = true;
    }

    /** A mesma planilha e as mesmas escolhas, em um pedido novo: ele entra na fila depois das fotos. */
    private void again(SentFlyer sent) {
        try {
            JSONObject body = new JSONObject(sent.body.toString());
            jobId = UUID.randomUUID().toString();
            body.put("id", jobId);
            file = sent.sheet;
            fixing = null;
            tried = "";
            send(body);
        } catch (org.json.JSONException impossible) { shell.bad("Não consegui repetir este pedido. Mande a planilha de novo."); }
    }

    private void askNotices() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, ALLOW_NOTICES);
            return;
        }
        NoticeJob.set(this, true);
        drawn = null;
        shell.good("Avisos ligados. O celular olha mais ou menos a cada 15 minutos; com esta tela aberta, aparece na hora.");
        refresh(false);
    }

    private void cancel(StudioJob job) {
        final int mine = round;
        worker.execute(() -> {
            String problem = "";
            try { api().ask("POST", "/v1/jobs/cancel", new JSONObject().put("id", job.id)); }
            catch (Exception error) { problem = words(error); }
            final String message = problem;
            post(mine, () -> { if (message.isEmpty()) refresh(false); else shell.bad(message); });
        });
    }

    // ---- Encarte --------------------------------------------------------------
    private void pickSheet() {
        // Planilha vinda do WhatsApp costuma chegar sem o tipo certo; quem confere é o próprio arquivo.
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);
        try { startActivityForResult(intent, SHEET); }
        catch (ActivityNotFoundException missing) { shell.bad("Não achei um aplicativo de arquivos neste aparelho."); }
    }

    private void openSheet(Uri source) {
        if (!MobileSession.can("flyers_make")) { shell.bad("Seu acesso não inclui criar encarte. Fale com quem cuida das contas da loja."); return; }
        shell.tell("Abrindo a planilha…");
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
                if (!message.isEmpty()) { shell.bad(message); return; }
                file = opened;
                fileName = name;
                title = StudioJob.titleFrom(name);
                jobId = UUID.randomUUID().toString();
                campaign = city = model = date = "";
                styles.clear();
                if (choices != null) options = choices;
                sheet = read == null || read.rows.isEmpty() ? null : read;
                alone.clear();
                front.clear();
                bestAlone = byCategory = false;
                at = 0;
                showFlyer();
            });
        });
    }

    private void showFlyer() {
        frame("flyer", "Criar encarte", "Confira os passos e mande para o PC", "Só o que você quiser mudar. O resto o PC escolhe sozinho.");
        step = 0;
        int blank = sheet == null ? 0 : sheet.blank();
        boolean choices = options.optInt("flyer_choices") >= 1;

        LinearLayout card = step("Planilha", "De onde vêm os produtos e os preços");
        chosen(card, "Planilha", fileName, "Trocar", this::pickSheet);
        Shell.add(card, PremiumUi.text(this, sheet == null ? "Não deu para ler os produtos aqui. O PC lê e confere." : sheet.rows.size() + (sheet.rows.size() == 1 ? " produto" : " produtos"), 14, PremiumUi.MUTED, false), 8);
        if (blank > 0) Shell.add(card, blank == sheet.rows.size()
            ? Shell.note(this, "Esta planilha ainda não tem nenhum preço de promoção.", PremiumUi.DANGER, PremiumUi.DANGER_SOFT)
            : Shell.note(this, blank + (blank == 1 ? " produto está sem preço de promoção e fica" : " produtos estão sem preço de promoção e ficam") + " fora do encarte.", PremiumUi.WARN, PremiumUi.WARN_SOFT), 10);
        named = field(card, "Nome do encarte", title, "Ex. Terça Verde 15/12", 100);

        theme();
        if (choices && sheet != null) {
            card = step("Produtos individuais", "Páginas com um produto só");
            chosen(card, "Produtos individuais", bestAlone ? "As melhores ofertas" : alone.isEmpty() ? "Nenhum" : count(alone.size()), alone.isEmpty() && !bestAlone ? "Escolher" : "Trocar", this::chooseAlone);
            names(card, alone);
            card = step("Destaque", "Produtos no lugar maior da página");
            chosen(card, "Destaque", front.isEmpty() ? "O PC escolhe as melhores ofertas" : count(front.size()), "Trocar", () -> new AlertDialog.Builder(this).setTitle("Produtos em destaque")
                .setItems(new String[] {"O PC escolhe as melhores ofertas", "Eu escolho"}, (dialog, at) -> { if (at == 0) { keepTitle(); front.clear(); showFlyer(); } else showPick(false); }).show());
            names(card, front);
        }
        if (choices) {
            card = step("Dividir por categoria", "Mercearia, limpeza, bebidas, açougue: cada setor nas suas páginas");
            CheckBox split = new CheckBox(this);
            Shell.check(split);
            split.setChecked(byCategory);
            split.setText(byCategory ? "Sim, separar por categoria" : "Não, tudo junto");
            split.setOnCheckedChangeListener((view, on) -> { byCategory = on; split.setText(on ? "Sim, separar por categoria" : "Não, tudo junto"); });
            Shell.add(card, split, 10);
            card.setOnClickListener(view -> { if (!busy) split.toggle(); });
        } else add(Shell.note(this, options.length() == 0 ? "Sem resposta do PC agora. O encarte vai com as escolhas automáticas."
            : "Para escolher individuais, destaques e categorias, atualize o SR Studio do PC para a Beta 2.21.", PremiumUi.WARN, PremiumUi.WARN_SOFT), 12);

        LinearLayout more = Shell.card(this);
        more.addView(PremiumUi.text(this, "Outros detalhes", 17, PremiumUi.TEXT, true));
        more.addView(PremiumUi.text(this, "Já vêm prontos. Mude só se precisar.", 13, PremiumUi.MUTED, false));
        choice(more, "Modelo", "O modelo da campanha", "models", model, (id, name) -> model = id);
        choice(more, "Cidade", "A que está na planilha", "cities", city, (id, name) -> city = id);
        Shell.add(more, PremiumUi.text(this, "Validade", 13, PremiumUi.MUTED, true), 12);
        TextView[] day = new TextView[1];
        day[0] = chosen(more, "Validade", date.isEmpty() ? "A que está na planilha" : date, "Trocar", () -> {
            Calendar now = Calendar.getInstance();
            DatePickerDialog picker = new DatePickerDialog(this, (dialog, year, month, of) -> {
                date = String.format(Locale.ROOT, "%02d/%02d/%04d", of, month + 1, year);
                change(day[0], "Validade", date);
            }, now.get(Calendar.YEAR), now.get(Calendar.MONTH), now.get(Calendar.DAY_OF_MONTH));
            picker.setButton(DatePickerDialog.BUTTON_NEUTRAL, "A da planilha", (dialog, which) -> { date = ""; change(day[0], "Validade", "A que está na planilha"); });
            picker.show();
        });
        add(more, 12);
        add(PremiumUi.text(this, MobileSession.can("approve") ? "O PC monta sozinho e o encarte aparece aqui, pronto para compartilhar."
            : "Quando ficar pronto, um Gestor aprova antes de aparecer para compartilhar.", 13, PremiumUi.MUTED, false), 14);

        shell.foot(button("Montar encarte", "main", () -> {
            keepTitle();
            if (title.isEmpty()) { shell.bad("Dê um nome ao encarte."); named.requestFocus(); return; }
            if (sheet != null && blank == sheet.rows.size()) { shell.bad("Espere a planilha com os preços: nesta, a coluna de promoção está vazia."); return; }
            if (note().length() > StudioJob.NOTE) { shell.bad("São escolhas demais. Tire alguns individuais ou destaques."); return; }
            JSONObject body;
            try { body = StudioJob.flyer(jobId, title, campaign, city, date, model, note(), fileName, StudioJob.sheetType(fileName), file.length); }
            catch (Exception impossible) { return; }
            send(body);
        }));
        final ScrollView scroll = shell.scroll;
        final int kept = at;
        if (kept > 0) scroll.post(() -> scroll.scrollTo(0, kept));
    }

    /** Os primeiros nomes escolhidos, para conferir sem abrir a lista. */
    private void names(LinearLayout card, Set<Integer> numbers) {
        List<SheetRows.Row> rows = picked(numbers);
        if (rows.isEmpty()) return;
        StringBuilder made = new StringBuilder();
        for (int i = 0; i < rows.size() && i < 3; i++) made.append(i == 0 ? "✓ " : "\n✓ ").append(rows.get(i).name);
        if (rows.size() > 3) made.append("\ne mais ").append(rows.size() - 3);
        Shell.add(card, PremiumUi.text(this, made.toString(), 13, PremiumUi.TEXT, false), 8);
    }

    private static String count(int products) { return products == 1 ? "1 produto escolhido" : products + " produtos escolhidos"; }

    /** As escolhas para o PC; vazio quando ele ainda não as entende. */
    String note() { return options.optInt("flyer_choices") >= 1 ? StudioJob.note(byCategory, bestAlone, picked(alone), picked(front), pointed()) : ""; }

    /** O encarte de cada enunciado, apontado pelo primeiro produto dele. */
    private Map<SheetRows.Row, String> pointed() {
        Map<SheetRows.Row, String> made = new LinkedHashMap<>();
        if (headings()) for (Map.Entry<Integer, String> one : styles.entrySet()) made.put(sheet.of(one.getKey()).get(0), one.getValue());
        return made;
    }

    /** A planilha tem mais de um enunciado, o PC entende a escolha de cada um e a pessoa não pediu um encarte só. */
    private boolean headings() { return campaign.isEmpty() && sheet != null && sheet.sections.size() > 1 && options.optInt("flyer_choices") >= 2; }

    private void keepTitle() {
        if ("flyer".equals(screen)) at = shell.scroll.getScrollY();
        if (named != null) title = StudioJob.clean(named.getText().toString(), 100);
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
    private JSONObject campaignRow(String campaign) {
        JSONArray rows = options.optJSONArray("campaigns");
        for (int i = 0; rows != null && i < rows.length(); i++) if (rows.optJSONObject(i) != null && campaign.equals(rows.optJSONObject(i).optString("id"))) return rows.optJSONObject(i);
        return null;
    }

    private Bitmap cover(String id) {
        if (!id.matches("[a-z0-9-]+")) return null;
        try (InputStream input = getAssets().open("encartes/" + id + ".webp")) { return BitmapFactory.decodeStream(input); }
        catch (java.io.IOException newer) { return null; }  // encarte mais novo que o aplicativo: aparece só com o nome
    }

    /** Abre a figura fora da tela e mostra quando ficar pronta; sem figura, fica o desenho de encarte. */
    private void show(ImageView view, String id, int high) {
        view.setImageDrawable(Shell.blank(high * 4 / 5, high));
        view.setBackgroundColor(PremiumUi.BG);
        view.setScaleType(ImageView.ScaleType.FIT_CENTER);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        final int mine = round;
        covers.execute(() -> {
            final Bitmap picture = mine == round ? cover(id) : null;
            if (picture != null) post(mine, () -> view.setImageBitmap(picture));
        });
    }

    private void theme() {
        if (headings()) { themesByHeading(); return; }
        JSONObject now = campaignRow(campaign);
        LinearLayout card = step("Estilo do encarte", "As cores e o desenho das páginas");
        if (!campaign.isEmpty() && sheet != null && sheet.sections.size() > 1 && options.optInt("flyer_choices") >= 2)
            Shell.add(card, button("Usar um encarte para cada enunciado", "", () -> { keepTitle(); campaign = ""; showFlyer(); }), 10);
        TextView words = chosen(card, "Estilo do encarte", now == null ? "Descobrir pela planilha" : now.optString("name"), now == null ? "Escolher" : "Trocar", () -> showThemes(-1));
        picture(words, now == null ? "" : campaign);
    }

    /** Um encarte para cada enunciado da planilha, como no PC. */
    private void themesByHeading() {
        LinearLayout card = step("Estilo do encarte", "Esta planilha tem " + sheet.sections.size() + " enunciados: cada um sai no seu encarte");
        for (Map.Entry<Integer, String> one : sheet.sections.entrySet()) {
            int section = one.getKey(), products = sheet.of(section).size();
            JSONObject now = campaignRow(styles.containsKey(section) ? styles.get(section) : "");
            Shell.add(card, PremiumUi.text(this, one.getValue() + " · " + products + (products == 1 ? " produto" : " produtos"), 14, PremiumUi.TEXT, true), 14);
            TextView words = chosen(card, "Encarte de " + one.getValue(), now == null ? "O PC escolhe" : now.optString("name"), now == null ? "Escolher" : "Trocar", () -> showThemes(section));
            picture(words, now == null ? "" : styles.get(section));
        }
        Shell.add(card, button("Usar um encarte só para tudo", "", () -> showThemes(-1)), 14);
    }

    private void picture(TextView words, String campaign) {
        if (campaign.isEmpty()) return;
        ImageView view = new ImageView(this);
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(dp(64), dp(80));
        layout.setMarginEnd(dp(12));
        ((LinearLayout) words.getParent()).addView(view, 0, layout);
        show(view, campaign, dp(80));
    }

    /** As figuras dos encartes: do encarte inteiro (-1) ou de um enunciado. */
    private void showThemes(int section) {
        keepTitle();
        final String now = section < 0 ? campaign : styles.containsKey(section) ? styles.get(section) : "";
        frame("themes", section < 0 ? "Estilo do encarte" : sheet.sections.get(section), section < 0 ? "" : "Estilo deste enunciado", "Toque na figura do encarte que você quer.");
        Button guess = Shell.choice(this, (now.isEmpty() ? "✓ " : "") + (section < 0 ? "Descobrir pela planilha" : "O PC escolhe"), "flyer", PremiumUi.PRIMARY);
        if (now.isEmpty()) guess.setBackground(Shell.picked(this, 14));
        guess.setOnClickListener(view -> use(section, ""));
        add(guess, 0);
        Map<String, List<JSONObject>> groups = new LinkedHashMap<>();
        JSONArray rows = options.optJSONArray("campaigns");
        for (int i = 0; rows != null && i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row == null) continue;
            String group = row.optString("group", "Encartes");
            if (!groups.containsKey(group)) groups.put(group, new ArrayList<>());
            groups.get(group).add(row);
        }
        if (groups.isEmpty()) add(Shell.empty(this, "monitor", "ajustes", "A lista de estilos ainda não chegou", "Confira se o SR Studio está aberto no PC. Enquanto isso, o PC descobre pela planilha."), 14);
        int high = ((getResources().getDisplayMetrics().widthPixels - dp(32) - dp(20)) / 3 - dp(8)) * 5 / 4;
        for (Map.Entry<String, List<JSONObject>> group : groups.entrySet()) {
            add(PremiumUi.text(this, group.getKey(), 16, PremiumUi.TEXT, true), 20);
            LinearLayout line = null;
            int cells = (group.getValue().size() + 2) / 3 * 3;
            for (int i = 0; i < cells; i++) {
                if (i % 3 == 0) { line = new LinearLayout(this); line.setBaselineAligned(false); add(line, 10); }
                View cell = i < group.getValue().size() ? theme(group.getValue().get(i), high, section, now) : new android.widget.Space(this);
                // O espaço vazio também é -1: com uma altura fixa, a fileira inteira encolhia para ela.
                LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -1, 1);
                if (i % 3 > 0) layout.setMarginStart(dp(10));
                line.addView(cell, layout);
            }
        }
    }

    private void use(int section, String id) {
        if (section < 0) campaign = id;
        else if (id.isEmpty()) styles.remove(section);
        else styles.put(section, id);
        showFlyer();
    }

    private View theme(JSONObject row, int high, int section, String now) {
        String id = row.optString("id"), tag = row.optString("tag");
        boolean on = id.equals(now);
        LinearLayout card = Shell.column(this);
        card.setPadding(dp(4), dp(4), dp(4), dp(8));
        Shell.tap(card, PremiumUi.PANEL, 12, () -> use(section, id));
        if (on) card.setBackground(Shell.picked(this, 12));
        ImageView view = new ImageView(this);
        card.addView(view, new LinearLayout.LayoutParams(-1, high));
        show(view, id, high);
        if (on) card.addView(centered("✓ Escolhido", PremiumUi.PRIMARY, true));
        card.addView(centered(row.optString("name"), PremiumUi.TEXT, on));
        if (!tag.isEmpty()) card.addView(centered(tag, PremiumUi.MUTED, false));
        card.setContentDescription(row.optString("name") + " " + tag + (on ? ", escolhido" : ""));
        return card;
    }

    private TextView centered(String words, int color, boolean bold) {
        TextView made = PremiumUi.text(this, words, 12, color, bold);
        made.setGravity(android.view.Gravity.CENTER);
        made.setPadding(0, dp(3), 0, 0);
        return made;
    }

    // ---- Escolher produtos da planilha ------------------------------------------
    void showPick(boolean single) {
        keepTitle();
        Set<Integer> chosen = single ? alone : front, other = single ? front : alone, now = new LinkedHashSet<>(chosen);
        frame("pick", single ? "Produtos individuais" : "Destaque", "", single ? "Cada produto marcado ganha uma página só dele." : "Cabe um destaque em cada página. Os outros ficam no tamanho normal.");
        EditText search = field(page, "Procurar", "", "Nome do produto", 60);
        Button done = button("", "main", () -> {
            Set<Integer> left = new LinkedHashSet<>(other);
            left.removeAll(now);
            if (StudioJob.note(true, false, picked(now), picked(left), pointed()).length() > StudioJob.NOTE) { shell.bad("São produtos demais. Desmarque alguns."); return; }
            chosen.clear();
            chosen.addAll(now);
            other.removeAll(now);
            if (single) bestAlone = false;
            showFlyer();
        });
        shell.foot(done);
        Runnable tell = () -> done.setText(now.isEmpty() ? "Usar sem escolher nenhum" : "Usar " + (now.size() == 1 ? "este produto" : "estes " + now.size()));
        tell.run();
        TextView none = PremiumUi.text(this, "Nenhum produto com esse nome.", 15, PremiumUi.MUTED, false);
        none.setVisibility(View.GONE);
        add(none, 14);
        List<CheckBox> boxes = new ArrayList<>();
        for (SheetRows.Row row : sheet.rows) {
            if (sheet.promo && row.price.isEmpty()) continue;
            CheckBox box = new CheckBox(this);
            Shell.check(box);
            box.setText((row.price.isEmpty() ? row.name : row.name + "\nR$ " + row.price) + (other.contains(row.number) ? "\n" + (single ? "Hoje está em destaque" : "Hoje está nos individuais") : ""));
            box.setChecked(now.contains(row.number));
            box.setOnCheckedChangeListener((view, on) -> { if (on) now.add(row.number); else now.remove(row.number); tell.run(); });
            box.setTag(SheetRows.search(row.name + " " + row.price));
            boxes.add(box);
            add(box, 8);
        }
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence text, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence text, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                String wanted = SheetRows.search(text.toString());
                boolean any = false;
                for (CheckBox box : boxes) {
                    boolean fits = ((String) box.getTag()).contains(wanted);
                    box.setVisibility(fits ? View.VISIBLE : View.GONE);
                    any |= fits;
                }
                none.setVisibility(any ? View.GONE : View.VISIBLE);
            }
        });
    }

    // ---- Foto -------------------------------------------------------------------
    private void showPhoto() {
        if (jobId.isEmpty()) { jobId = UUID.randomUUID().toString(); product = code = ""; white = true; }
        frame("photo", "Foto do produto", "", "Use um fundo liso e boa luz. O PC recorta o produto e guarda no banco de fotos.");
        LinearLayout card = Shell.card(this);
        if (picture != null) {
            ImageView view = new ImageView(this);
            view.setImageBitmap(picture);
            view.setAdjustViewBounds(true);
            view.setMaxHeight(dp(280));
            view.setContentDescription("Foto escolhida");
            Shell.add(card, view, 0);
        } else {
            card.setGravity(android.view.Gravity.CENTER_HORIZONTAL);
            card.addView(PremiumUi.badge(this, "scan", PremiumUi.tone("biblioteca"), 64));
        }
        EditText[] typed = new EditText[2];
        Runnable keep = () -> {
            if (typed[0] == null) return;
            product = StudioJob.clean(typed[0].getText().toString(), 120);
            code = StudioJob.clean(typed[1].getText().toString(), 30);
        };
        Shell.add(card, button(picture == null ? "Tirar foto" : "Tirar outra", picture == null ? "main" : "", () -> { keep.run(); openCamera(); }), 14);
        Shell.add(card, button("Escolher da galeria", "", () -> { keep.run(); openGallery(); }), 10);
        add(card, 2);
        if (picture == null) return;
        LinearLayout about = Shell.card(this);
        about.addView(PremiumUi.text(this, "De qual produto é?", 17, PremiumUi.TEXT, true));
        typed[0] = field(about, "Produto, como está na planilha", product, "Ex. Café torrado 500 g", 120);
        typed[1] = field(about, "Código (opcional, acerta mais)", code, "", 30);
        CheckBox cut = new CheckBox(this);
        Shell.check(cut);
        cut.setText("Tirar o fundo da foto");
        cut.setChecked(white);
        cut.setOnCheckedChangeListener((view, on) -> white = on);
        Shell.add(about, cut, 14);
        add(about, 12);
        shell.foot(button("Mandar para o PC", "main", () -> {
            keep.run();
            if (product.isEmpty()) { shell.bad("Diga de qual produto é a foto."); typed[0].requestFocus(); return; }
            JSONObject body;
            try { body = StudioJob.photo(jobId, product, code, white, file.length); }
            catch (Exception impossible) { return; }
            send(body);
        }));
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
        catch (ActivityNotFoundException missing) { shell.bad("Este aparelho não tem aplicativo de câmera. Use uma foto da galeria."); }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == ALLOW_NOTICES) {
            if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) askNotices();
            else shell.bad("Sem permissão para avisar. Dá para ligar nas configurações do Android.");
            return;
        }
        if (request != ALLOW_CAMERA) return;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) openCamera();
        else shell.bad("Sem permissão para a câmera. Você pode usar uma foto da galeria.");
    }

    private void openGallery() {
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE);
        try { startActivityForResult(Intent.createChooser(intent, "Foto do produto"), GALLERY); }
        catch (ActivityNotFoundException missing) { shell.bad("Não achei um aplicativo de fotos neste aparelho."); }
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
        shell.tell("Abrindo a foto…");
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
                if (ready == null) { shell.bad("Não consegui abrir esta foto. Tente outra."); return; }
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
        shell.tell("Enviando…");
        shell.dim(true);
        final int mine = round;
        final byte[] data = file;
        final StudioJob repairing = fixing;
        worker.execute(() -> {
            String problem = "";
            try {
                PosterApi api = api();
                JSONObject answer = api.ask("POST", "/v1/jobs", body);
                // Repetir o mesmo pedido depois de uma queda de internet continua de onde parou.
                if ("sending".equals(answer.optString("status"))) {
                    api.upload(answer.getString("upload"), body.getJSONObject("file").getString("type"), data,
                        percent -> post(mine, () -> shell.tell("Enviando… " + percent + "%")));
                    api.ask("POST", "/v1/jobs/ready", new JSONObject().put("id", body.getString("id")));
                }
                if ("flyer".equals(body.optString("kind"))) SentFlyer.keep(getFilesDir(), body, data);
                else if (repairing != null) {
                    SentFlyer sent = SentFlyer.open(getFilesDir(), repairing.id);
                    if (sent != null) sent.sent(body.optString("title"));
                }
            } catch (Exception error) { problem = words(error); }
            final String message = problem;
            post(mine, () -> {
                busy = false;
                shell.dim(false);
                if (message.isEmpty() && fixing != null && "photo".equals(body.optString("kind"))) {
                    jobId = "";
                    showBare(fixing);
                } else if (message.isEmpty()) showList();
                else shell.bad(message);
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
