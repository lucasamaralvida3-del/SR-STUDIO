package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.text.InputFilter;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.core.content.FileProvider;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.DateFormat;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Encartes prontos que o PC compartilhou: ver, mandar para outro app ou salvar na galeria. */
public final class FlyersActivity extends Activity {
    /** O encarte para abrir direto, quando a tela veio de um pedido que ficou pronto. */
    static final String OPEN = "encarte";
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Set<Integer> chosen = new HashSet<>();
    private LinearLayout page;
    private TextView status;
    private Button share, save;
    private List<FlyerFiles.Flyer> flyers = new ArrayList<>();
    private FlyerFiles.Flyer open;
    private boolean busy;
    private volatile int round;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        load();
    }

    @Override protected void onDestroy() {
        round++;
        worker.shutdownNow();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (open != null) { showList(); return; }
        super.onBackPressed();
    }

    private int dp(int value) { return PremiumUi.dp(this, value); }

    private void frame(String title, String subtitle, Runnable back) {
        round++;
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(PremiumUi.BG);
        if (Build.VERSION.SDK_INT >= 35) scroll.setOnApplyWindowInsetsListener((view, insets) -> {
            android.graphics.Insets bars = insets.getInsets(android.view.WindowInsets.Type.systemBars());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return insets;
        });
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(18), dp(16), dp(18), dp(26));
        scroll.addView(page);
        setContentView(scroll);
        action("Voltar", false, back);
        add(PremiumUi.text(this, title, 25, PremiumUi.TEXT, true), 14);
        status = PremiumUi.text(this, subtitle, 14, PremiumUi.MUTED, false);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        add(status, 4);
    }

    private void add(View view, int top) {
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.topMargin = dp(top);
        page.addView(view, layout);
    }

    private Button action(String text, boolean primary, Runnable run) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(text);
        button.setTextSize(15);
        button.setTextColor(primary ? PremiumUi.BG : PremiumUi.TEXT);
        button.setMinHeight(dp(50));
        button.setBackground(PremiumUi.touch(this, primary ? PremiumUi.PRIMARY : PremiumUi.PANEL, 14));
        button.setOnClickListener(view -> run.run());
        add(button, 10);
        return button;
    }

    // ---- Lista ------------------------------------------------------------
    private void load() {
        open = null;
        frame("Encartes", "Buscando os encartes da loja…", this::finish);
        final int mine = round;
        worker.execute(() -> {
            List<FlyerFiles.Flyer> found = null;
            String error = "";
            try {
                found = new PosterApi(getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "")).flyers();
                forgetOld(found);
            } catch (Exception failure) {
                error = failure instanceof IllegalArgumentException || failure instanceof IllegalStateException
                    ? failure.getMessage() : "Sem acesso à internet. Confira a conexão e tente de novo.";
            }
            final List<FlyerFiles.Flyer> result = found;
            final String message = error;
            post(mine, () -> {
                if (result == null) {
                    status.setText(message);
                    action("Tentar de novo", true, this::load);
                    return;
                }
                flyers = result;
                showList();
                String wanted = getIntent().getStringExtra(OPEN);
                getIntent().removeExtra(OPEN);
                for (FlyerFiles.Flyer flyer : flyers) if (flyer.id.equals(wanted)) { show(flyer); break; }
            });
        });
    }

    private void showList() {
        open = null;
        frame("Encartes", flyers.isEmpty()
            ? "Nenhum encarte por aqui. No PC, abra o estúdio de encartes e escolha Exportar → Compartilhar com o app."
            : "Toque em um encarte para ver as páginas e compartilhar.", this::finish);
        for (FlyerFiles.Flyer flyer : flyers) {
            LinearLayout card = new LinearLayout(this);
            card.setGravity(Gravity.CENTER_VERTICAL);
            card.setPadding(dp(16), dp(15), dp(16), dp(15));
            card.setBackground(PremiumUi.touch(this, PremiumUi.PANEL, 16));
            ImageView icon = new ImageView(this);
            icon.setImageDrawable(new PremiumUi.LineIcon("flyer", PremiumUi.PRIMARY));
            card.addView(icon, new LinearLayout.LayoutParams(dp(34), dp(34)));
            LinearLayout words = new LinearLayout(this);
            words.setOrientation(LinearLayout.VERTICAL);
            words.setPadding(dp(14), 0, 0, 0);
            words.addView(PremiumUi.text(this, flyer.title, 17, PremiumUi.TEXT, true));
            words.addView(PremiumUi.text(this, count(flyer.pages.size()) + when(flyer.createdAt) + (flyer.author.isEmpty() ? "" : " · " + flyer.author), 13, PremiumUi.MUTED, false));
            if (!flyer.approved()) words.addView(PremiumUi.text(this, flyer.waiting(), 13, "returned".equals(flyer.status) ? 0xffff9c8f : PremiumUi.PRIMARY, true));
            card.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
            card.setOnClickListener(view -> show(flyer));
            add(card, 11);
        }
        action("Atualizar lista", false, this::load);
    }

    private static String count(int pages) { return pages == 1 ? "1 página" : pages + " páginas"; }

    private static String when(String iso) {
        try {
            SimpleDateFormat format = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT);
            format.setTimeZone(TimeZone.getTimeZone("UTC"));
            return " · " + DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(format.parse(iso.substring(0, 19)));
        } catch (Exception ignored) { return ""; }
    }

    // ---- Páginas ----------------------------------------------------------
    private void show(FlyerFiles.Flyer flyer) {
        open = flyer;
        chosen.clear();
        for (int i = 0; i < flyer.pages.size(); i++) chosen.add(i);
        frame(flyer.title, "Baixando as páginas…", this::showList);
        share = save = null;
        if (flyer.approved()) {
            share = action("", true, () -> send(flyer));
            save = action("Salvar na galeria", false, () -> gallery(flyer));
            save.setVisibility(Build.VERSION.SDK_INT >= 29 ? View.VISIBLE : View.GONE);
        } else {
            add(PremiumUi.text(this, flyer.waiting(), 15, "returned".equals(flyer.status) ? 0xffff9c8f : PremiumUi.PRIMARY, true), 10);
            if (flyer.canDecide) {
                action("Aprovar", true, () -> decide(flyer, "approved", ""));
                action("Devolver com recado", false, () -> giveBack(flyer));
            }
        }
        final int mine = round;
        final ImageView[] pictures = new ImageView[flyer.pages.size()];
        LinearLayout row = null;
        int width = (getResources().getDisplayMetrics().widthPixels - dp(48)) / 2;
        for (int i = 0; i < flyer.pages.size(); i++) {
            if (i % 2 == 0) { row = new LinearLayout(this); add(row, 12); }
            final int index = i;
            FrameLayout cell = new FrameLayout(this);
            cell.setPadding(dp(3), dp(3), dp(3), dp(3));
            pictures[i] = new ImageView(this);
            pictures[i].setScaleType(ImageView.ScaleType.FIT_CENTER);
            pictures[i].setBackgroundColor(PremiumUi.PANEL);
            cell.addView(pictures[i], new FrameLayout.LayoutParams(-1, width * 5 / 4));
            TextView mark = PremiumUi.text(this, "", 15, PremiumUi.BG, true);
            mark.setGravity(Gravity.CENTER);
            FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams(dp(30), dp(30), Gravity.TOP | Gravity.END);
            corner.setMargins(0, dp(7), dp(7), 0);
            cell.addView(mark, corner);
            mark(cell, mark, index, flyer);
            cell.setOnLongClickListener(view -> { enlarge(flyer, index); return true; });
            cell.setOnClickListener(view -> {
                if (!flyer.approved()) { enlarge(flyer, index); return; }
                if (busy) return;
                if (!chosen.remove(index)) chosen.add(index);
                mark(cell, mark, index, flyer);
                label();
            });
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -2, 1);
            if (i % 2 == 1) layout.setMarginStart(dp(12));
            row.addView(cell, layout);
        }
        if (flyer.pages.size() % 2 == 1 && row != null) {
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, 1, 1);
            layout.setMarginStart(dp(12));
            row.addView(new View(this), layout);
        }
        label();
        ready(false);
        worker.execute(() -> {
            try {
                for (int i = 0; i < flyer.pages.size() && mine == round; i++) {
                    final int index = i;
                    File file = file(flyer, i);
                    PosterApi.download(flyer.pages.get(i), file, bytes -> { });
                    Bitmap preview = preview(file, width);
                    post(mine, () -> {
                        pictures[index].setImageBitmap(preview);
                        pictures[index].setContentDescription(flyer.pages.get(index).name);
                        status.setText("Baixando " + (index + 1) + " de " + flyer.pages.size() + "…");
                    });
                }
                post(mine, () -> { status.setText(flyer.approved()
                    ? "Toque em uma página para tirar ou incluir. Segure para ampliar." : "Toque em uma página para ampliar."); ready(true); });
            } catch (Exception failure) {
                post(mine, () -> {
                    status.setText(PosterApi.words(failure));
                    action("Atualizar lista", true, this::load);
                });
            }
        });
    }

    private void enlarge(FlyerFiles.Flyer flyer, int index) {
        File file = file(flyer, index);
        if (!file.isFile() || file.length() != flyer.pages.get(index).size) return;
        try { ZoomImage.open(this, preview(file, 2000), "Página " + (index + 1) + " de " + flyer.title); }
        catch (Exception | OutOfMemoryError failure) { status.setText("Não consegui ampliar esta página."); }
    }

    // ---- Aprovação ----------------------------------------------------------
    private void giveBack(FlyerFiles.Flyer flyer) {
        EditText input = new EditText(this);
        input.setHint("Ex. Trocar a foto do café e conferir o preço do arroz");
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setFilters(new InputFilter[] {new InputFilter.LengthFilter(300)});
        new AlertDialog.Builder(this).setTitle("O que precisa mudar?").setView(input).setNegativeButton("Voltar", null)
            .setPositiveButton("Devolver", (dialog, which) -> {
                String note = StudioJob.clean(input.getText().toString(), 300);
                if (note.isEmpty()) status.setText("Escreva o que precisa mudar antes de devolver.");
                else decide(flyer, "returned", note);
            }).show();
    }

    private void decide(FlyerFiles.Flyer flyer, String decision, String note) {
        if (busy) { Toast.makeText(this, "Espere as páginas terminarem de baixar.", Toast.LENGTH_SHORT).show(); return; }
        ready(false);
        status.setText("Enviando a decisão…");
        final int mine = round;
        worker.execute(() -> {
            String problem = "";
            try {
                new PosterApi(getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", ""))
                    .ask("POST", "/v1/flyers/decide", new JSONObject().put("id", flyer.id).put("decision", decision).put("note", note));
            } catch (Exception failure) {
                problem = failure instanceof IllegalArgumentException || failure instanceof IllegalStateException
                    ? failure.getMessage() : "Sem acesso à internet. Confira a conexão e tente de novo.";
            }
            final String message = problem;
            post(mine, () -> {
                if (!message.isEmpty()) { status.setText(message); ready(true); return; }
                Toast.makeText(this, "approved".equals(decision) ? "Aprovado. Já dá para compartilhar." : "Devolvido com o recado.", Toast.LENGTH_LONG).show();
                load();
            });
        });
    }

    private void mark(View cell, TextView mark, int index, FlyerFiles.Flyer flyer) {
        if (!flyer.approved()) {
            mark.setVisibility(View.GONE);
            cell.setBackground(PremiumUi.card(this, PremiumUi.BORDER, 6));
            cell.setContentDescription("Página " + (index + 1) + " de " + flyer.pages.size() + ", toque para ampliar");
            return;
        }
        boolean on = chosen.contains(index);
        cell.setBackground(PremiumUi.card(this, on ? PremiumUi.PRIMARY : PremiumUi.BORDER, 6));
        cell.setAlpha(on ? 1f : .5f);
        mark.setText(on ? "✓" : "");
        mark.setBackground(PremiumUi.card(this, on ? PremiumUi.PRIMARY : 0x66000000, 15));
        cell.setContentDescription("Página " + (index + 1) + " de " + flyer.pages.size() + (on ? ", incluída" : ", fora"));
    }

    private void label() {
        if (share == null) return;
        share.setText(chosen.isEmpty() ? "Escolha as páginas" : "Compartilhar " + count(chosen.size()));
        share.setEnabled(!busy && !chosen.isEmpty());
        save.setEnabled(!busy && !chosen.isEmpty());
        share.setAlpha(share.isEnabled() ? 1f : .5f);
        save.setAlpha(save.isEnabled() ? 1f : .5f);
    }

    private void ready(boolean value) { busy = !value; label(); }

    private static Bitmap preview(File file, int width) throws Exception {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(file.getPath(), options);
        int sample = 1;
        while (options.outWidth / (sample * 2) >= width) sample *= 2;
        options.inJustDecodeBounds = false;
        options.inSampleSize = sample;
        options.inPreferredConfig = Bitmap.Config.RGB_565;
        Bitmap bitmap = BitmapFactory.decodeFile(file.getPath(), options);
        if (bitmap == null) throw new java.io.IOException("Uma página chegou com erro. Atualize a lista.");
        return bitmap;
    }

    // ---- Sair do app ------------------------------------------------------
    private void send(FlyerFiles.Flyer flyer) {
        ArrayList<Uri> files = new ArrayList<>();
        boolean jpeg = true;
        for (int i = 0; i < flyer.pages.size(); i++) {
            if (!chosen.contains(i)) continue;
            files.add(FileProvider.getUriForFile(this, getPackageName() + ".updates", file(flyer, i)));
            jpeg &= "image/jpeg".equals(flyer.pages.get(i).type);
        }
        if (files.isEmpty()) return;
        Intent intent = new Intent(files.size() == 1 ? Intent.ACTION_SEND : Intent.ACTION_SEND_MULTIPLE);
        intent.setType(jpeg ? "image/jpeg" : "image/*");
        if (files.size() == 1) intent.putExtra(Intent.EXTRA_STREAM, files.get(0));
        else intent.putParcelableArrayListExtra(Intent.EXTRA_STREAM, files);
        ClipData clip = ClipData.newUri(getContentResolver(), flyer.title, files.get(0));
        for (int i = 1; i < files.size(); i++) clip.addItem(new ClipData.Item(files.get(i)));
        intent.setClipData(clip);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivity(Intent.createChooser(intent, "Compartilhar encarte"));
    }

    private void gallery(FlyerFiles.Flyer flyer) {
        if (Build.VERSION.SDK_INT < 29) return;
        final int mine = round;
        final List<Integer> pages = new ArrayList<>(chosen);
        java.util.Collections.sort(pages);
        ready(false);
        status.setText("Salvando na galeria…");
        worker.execute(() -> {
            String message;
            try {
                for (int index : pages) store(flyer, index);
                message = count(pages.size()) + (pages.size() == 1 ? " salva" : " salvas") + " na galeria, no álbum SR Studio.";
            } catch (Exception failure) {
                message = "Não foi possível salvar na galeria. Confira o espaço do aparelho.";
            }
            final String text = message;
            post(mine, () -> { status.setText(text); Toast.makeText(this, text, Toast.LENGTH_LONG).show(); ready(true); });
        });
    }

    @android.annotation.TargetApi(29)
    private void store(FlyerFiles.Flyer flyer, int index) throws Exception {
        ContentValues values = new ContentValues();
        values.put(MediaStore.Images.Media.DISPLAY_NAME, flyer.pages.get(index).name);
        values.put(MediaStore.Images.Media.MIME_TYPE, flyer.pages.get(index).type);
        values.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/SR Studio");
        values.put(MediaStore.Images.Media.IS_PENDING, 1);
        Uri target = getContentResolver().insert(MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), values);
        if (target == null) throw new java.io.IOException("Galeria indisponível.");
        boolean done = false;
        try {
            try (InputStream input = new FileInputStream(file(flyer, index)); OutputStream output = getContentResolver().openOutputStream(target)) {
                if (output == null) throw new java.io.IOException("Galeria indisponível.");
                byte[] buffer = new byte[65536];
                int count;
                while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            }
            values.clear();
            values.put(MediaStore.Images.Media.IS_PENDING, 0);
            getContentResolver().update(target, values, null, null);
            done = true;
        } finally {
            if (!done) getContentResolver().delete(target, null, null);
        }
    }

    // ---- Arquivos ---------------------------------------------------------
    private File folder() { return new File(getCacheDir(), "flyers"); }

    private File file(FlyerFiles.Flyer flyer, int index) {
        File folder = new File(folder(), flyer.id);
        folder.mkdirs();
        return new File(folder, flyer.pages.get(index).name);
    }

    private void forgetOld(List<FlyerFiles.Flyer> current) {
        Set<String> known = new HashSet<>();
        for (FlyerFiles.Flyer flyer : current) known.add(flyer.id);
        File[] folders = folder().listFiles();
        if (folders == null) return;
        for (File old : folders) {
            if (known.contains(old.getName())) continue;
            File[] files = old.listFiles();
            if (files != null) for (File file : files) file.delete();
            old.delete();
        }
    }

    private void post(int mine, Runnable run) {
        runOnUiThread(() -> { if (mine == round && !isFinishing() && !isDestroyed()) run.run(); });
    }
}
