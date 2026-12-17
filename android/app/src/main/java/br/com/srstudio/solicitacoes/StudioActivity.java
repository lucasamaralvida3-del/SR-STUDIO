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
import android.text.InputType;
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
import java.util.Calendar;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Pede ao PC da loja: encarte a partir da planilha, ou a foto de um produto com o fundo removido. */
public final class StudioActivity extends Activity {
    private static final int SHEET = 801, CAMERA = 802, GALLERY = 803, ALLOW_CAMERA = 804;
    private static final long EVERY = 10_000;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable again = () -> refresh(false);
    private LinearLayout page, list;
    private TextView status;
    private JSONObject options = new JSONObject();
    private String screen = "list", campaign = "", city = "", model = "", jobId = "", fileName = "", product = "", code = "", title = "", date = "", tried = "";
    private boolean white = true, busy, visible;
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
        if (!"list".equals(screen)) { showList(); return; }
        super.onBackPressed();
    }

    // ---- Peças da tela ------------------------------------------------------
    private int dp(int value) { return PremiumUi.dp(this, value); }

    private void frame(String name, String heading, String words, Runnable back) {
        round++;
        screen = name;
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
        button.setBackground(PremiumUi.touch(this, primary ? PremiumUi.GOLD : PremiumUi.PANEL, 14));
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
        add(PremiumUi.text(this, "PEDIDOS", 12, PremiumUi.GOLD, true), 22);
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
            PremiumUi.icon(this, name, "photo".equals(job.kind) ? "scan" : "flyer", PremiumUi.GOLD, 20, false);
            card.addView(name);
            card.addView(PremiumUi.text(this, job.label() + " · " + LogActivity.moment(job.createdAt, TimeZone.getDefault()) + (job.mine ? "" : " · " + job.who), 13,
                "failed".equals(job.status) ? 0xffff9c8f : "done".equals(job.status) ? 0xff6ee7b7 : PremiumUi.MUTED, false));
            if (!job.message.isEmpty()) card.addView(PremiumUi.text(this, job.message, 14, PremiumUi.TEXT, false));
            if (job.mine && job.waiting()) {
                TextView cancel = PremiumUi.text(this, "Cancelar pedido", 14, PremiumUi.GOLD, true);
                cancel.setPadding(0, dp(12), dp(20), dp(4));
                cancel.setOnClickListener(view -> new AlertDialog.Builder(this).setTitle("Cancelar este pedido?").setMessage(job.title)
                    .setPositiveButton("Cancelar pedido", (dialog, which) -> cancel(job)).setNegativeButton("Voltar", null).show());
                card.addView(cancel);
            } else if ("flyer".equals(job.kind) && "done".equals(job.status)) {
                card.setOnClickListener(view -> startActivity(new Intent(this, FlyersActivity.class)));
                card.setBackground(PremiumUi.touch(this, PremiumUi.PANEL, 16));
                TextView see = PremiumUi.text(this, "Ver em Encartes", 14, PremiumUi.GOLD, true);
                see.setPadding(0, dp(10), 0, 0);
                card.addView(see);
            }
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
            layout.topMargin = dp(10);
            list.addView(card, layout);
        }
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
            String found = "", problem = "";
            try {
                found = displayName(source);
                data = read(source);
                if (StudioJob.sheetType(found) == null) problem = "Escolha uma planilha do Excel (.xlsx). Se for .xls, salve como .xlsx antes.";
                else if (!StudioJob.looksLikeSheet(data)) problem = "Este arquivo não é uma planilha do Excel, ou está protegido com senha.";
            } catch (IllegalStateException large) { problem = large.getMessage(); }
            catch (Exception error) { problem = "Não consegui abrir este arquivo."; }
            final byte[] opened = data;
            final String name = found, message = problem;
            post(mine, () -> {
                if (!message.isEmpty()) { status.setText(message); return; }
                file = opened;
                fileName = name;
                title = StudioJob.titleFrom(name);
                jobId = UUID.randomUUID().toString();
                campaign = city = model = date = "";
                showFlyer();
            });
        });
    }

    private void showFlyer() {
        frame("flyer", "Criar encarte", fileName, this::showList);
        EditText named = field("Nome do encarte", title, "Ex. Terça Verde 15/12", 100);
        choice("Campanha", "Descobrir pela planilha", "campaigns", campaign, (id, name) -> campaign = id);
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
        choice("Modelo", "O modelo da campanha", "models", model, (id, name) -> model = id);
        action("Pedir ao PC", true, () -> {
            title = StudioJob.clean(named.getText().toString(), 100);
            if (title.isEmpty()) { status.setText("Dê um nome ao encarte."); return; }
            JSONObject body;
            try { body = StudioJob.flyer(jobId, title, campaign, city, date, model, fileName, StudioJob.sheetType(fileName), file.length); }
            catch (Exception impossible) { return; }
            send(body);
        }, 22);
        add(PremiumUi.text(this, MobileSession.can("approve") ? "Quando ficar pronto, aparece em Encartes."
            : "Quando ficar pronto, um Gestor aprova antes de aparecer para compartilhar.", 13, PremiumUi.MUTED, false), 10);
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
