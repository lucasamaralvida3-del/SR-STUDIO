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
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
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
    private Shell shell;
    private LinearLayout page;
    private Button share, save;
    List<FlyerFiles.Flyer> flyers = new ArrayList<>();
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

    private void frame(String title, String detail, String words) {
        round++;
        shell = new Shell(this, title, detail, "flyer", "encartes");
        page = shell.page;
        shell.tell(words);
    }

    private void add(View view, int top) { Shell.add(page, view, top); }

    private Button button(String text, String style, Runnable run) {
        Button button = PremiumUi.button(this, text, style);
        button.setOnClickListener(view -> run.run());
        return button;
    }

    // ---- Lista ------------------------------------------------------------
    private void load() {
        open = null;
        frame("Encartes prontos", "Ver, aprovar e compartilhar", "Buscando os encartes da loja…");
        add(Shell.empty(this, "history", "encartes", "Buscando os encartes…", ""), 2);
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
                    offline(message);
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

    private void offline(String message) {
        frame("Encartes prontos", "Ver, aprovar e compartilhar", "");
        shell.bad(message);
        LinearLayout card = Shell.empty(this, "refresh", "ajustes", "Não consegui ver os encartes", "Os encartes continuam guardados na loja.");
        Shell.add(card, button("Tentar de novo", "main", this::load), 14);
        add(card, 2);
    }

    void showList() {
        open = null;
        frame("Encartes prontos", "Ver, aprovar e compartilhar", flyers.isEmpty() ? "" : "Toque em um encarte para ver as páginas e compartilhar.");
        if (flyers.isEmpty()) {
            LinearLayout card = Shell.empty(this, "flyer", "encartes", "Nenhum encarte por aqui", "No PC, abra o estúdio de encartes e escolha Exportar → Compartilhar com o app.");
            Shell.add(card, button("Atualizar lista", "", this::load), 14);
            add(card, 2);
            return;
        }
        List<ImageView> pictures = new ArrayList<>();
        for (FlyerFiles.Flyer flyer : flyers) {
            ImageView picture = new ImageView(this);
            pictures.add(picture);
            add(card(flyer, picture), pictures.size() == 1 ? 0 : 12);
        }
        add(button("Atualizar lista", "", this::load), 16);
        capes(pictures);
    }

    /** Um encarte pronto: a primeira página, o nome, a situação e, embaixo, o que dá para fazer com ele. */
    private LinearLayout card(FlyerFiles.Flyer flyer, ImageView picture) {
        LinearLayout card = Shell.card(this), line = new LinearLayout(this), words = Shell.column(this), actions = new LinearLayout(this);
        Shell.tap(card, PremiumUi.PANEL, 16, () -> show(flyer));
        picture.setImageDrawable(Shell.blank(dp(88), dp(110)));
        picture.setBackground(PremiumUi.card(this, PremiumUi.BG, 8));
        picture.setScaleType(ImageView.ScaleType.FIT_CENTER);
        picture.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        line.addView(picture, new LinearLayout.LayoutParams(dp(88), dp(110)));
        words.setPadding(dp(14), 0, 0, 0);
        words.addView(PremiumUi.text(this, flyer.title, 17, PremiumUi.TEXT, true));
        words.addView(PremiumUi.text(this, count(flyer.pages.size()) + when(flyer.createdAt) + (flyer.author.isEmpty() ? "" : " · " + flyer.author), 13, PremiumUi.MUTED, false));
        words.addView(state(flyer));
        line.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        card.addView(line);
        if ("returned".equals(flyer.status)) Shell.add(card, PremiumUi.text(this, flyer.waiting(), 14, PremiumUi.DANGER, false), 10);
        // A fileira de ações do cartão: cada botão novo divide a largura com os outros.
        actions.addView(button(flyer.approved() ? "Ver e compartilhar" : flyer.canDecide ? "Ver e aprovar" : "Ver as páginas", flyer.canDecide ? "main" : "", () -> show(flyer)), new LinearLayout.LayoutParams(0, -2, 1));
        Shell.add(card, actions, 12);
        return card;
    }

    private TextView state(FlyerFiles.Flyer flyer) {
        if (flyer.approved()) return Shell.chip(this, "✓ Pronto para compartilhar", PremiumUi.OK, PremiumUi.OK_SOFT);
        if ("returned".equals(flyer.status)) return Shell.chip(this, "! Devolvido", PremiumUi.DANGER, PremiumUi.DANGER_SOFT);
        return Shell.chip(this, flyer.waiting(), PremiumUi.WARN, PremiumUi.WARN_SOFT);
    }

    /** As capas: só as que estão à vista são baixadas, uma por vez, e ficam guardadas para quando o encarte abrir. */
    private void capes(List<ImageView> pictures) {
        final int mine = round;
        final ScrollView scroll = shell.scroll;
        final Set<Integer> asked = new HashSet<>();
        Runnable look = () -> {
            android.graphics.Rect seen = new android.graphics.Rect();
            for (int i = 0; mine == round && i < pictures.size(); i++) {
                if (asked.contains(i) || !pictures.get(i).getGlobalVisibleRect(seen)) continue;
                asked.add(i);
                final ImageView picture = pictures.get(i);
                final FlyerFiles.Flyer flyer = flyers.get(i);
                worker.execute(() -> {
                    if (mine != round) return;
                    try {
                        PosterApi.download(flyer.pages.get(0), file(flyer, 0), bytes -> { });
                        Bitmap cover = preview(file(flyer, 0), dp(88));
                        post(mine, () -> picture.setImageBitmap(cover));
                    } catch (Exception | OutOfMemoryError missing) { android.util.Log.i("FlyersActivity", "Capa indisponível; fica o desenho."); }
                });
            }
        };
        scroll.setOnScrollChangeListener((view, x, y, oldX, oldY) -> look.run());
        scroll.addOnLayoutChangeListener((view, l, t, r, b, ol, ot, or, ob) -> scroll.post(look));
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
        frame(flyer.title, count(flyer.pages.size()) + when(flyer.createdAt), "Baixando as páginas…");
        share = save = null;
        if (flyer.approved()) {
            share = button("", "main", () -> send(flyer));
            save = button("Salvar na galeria", "", () -> gallery(flyer));
            save.setVisibility(Build.VERSION.SDK_INT >= 29 ? View.VISIBLE : View.GONE);
            shell.foot(share, save);
        } else {
            boolean back = "returned".equals(flyer.status);
            add(Shell.note(this, flyer.waiting(), back ? PremiumUi.DANGER : PremiumUi.WARN, back ? PremiumUi.DANGER_SOFT : PremiumUi.WARN_SOFT), 0);
            if (flyer.canDecide) shell.foot(button("Devolver com recado", "danger", () -> giveBack(flyer)), button("✓ Aprovar", "main", () -> decide(flyer, "approved", "")));
        }
        final int mine = round;
        final ImageView[] pictures = new ImageView[flyer.pages.size()];
        LinearLayout row = null;
        int width = (getResources().getDisplayMetrics().widthPixels - dp(44)) / 2;
        for (int i = 0; i < flyer.pages.size(); i++) {
            if (i % 2 == 0) { row = new LinearLayout(this); add(row, 12); }
            final int index = i;
            LinearLayout cell = Shell.column(this);
            cell.setPadding(dp(5), dp(5), dp(5), dp(4));
            pictures[i] = new ImageView(this);
            pictures[i].setScaleType(ImageView.ScaleType.FIT_CENTER);
            pictures[i].setBackgroundColor(PremiumUi.BG);
            pictures[i].setImageDrawable(Shell.blank(width, width * 5 / 4));
            pictures[i].setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            cell.addView(pictures[i], new LinearLayout.LayoutParams(-1, width * 5 / 4));
            TextView mark = PremiumUi.text(this, "", 13, PremiumUi.TEXT, true);
            mark.setGravity(Gravity.CENTER);
            mark.setMinHeight(dp(32));
            cell.addView(mark, new LinearLayout.LayoutParams(-1, -2));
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
                        shell.tell("Baixando " + (index + 1) + " de " + flyer.pages.size() + "…");
                    });
                }
                post(mine, () -> { shell.tell(flyer.approved()
                    ? "Toque em uma página para tirar ou incluir. Segure para ampliar." : "Toque em uma página para ampliar."); ready(true); });
            } catch (Exception failure) {
                post(mine, () -> {
                    shell.bad(PosterApi.words(failure));
                    shell.foot(button("Atualizar lista", "main", this::load));
                });
            }
        });
    }

    private void enlarge(FlyerFiles.Flyer flyer, int index) {
        File file = file(flyer, index);
        if (!file.isFile() || file.length() != flyer.pages.get(index).size) return;
        try { ZoomImage.open(this, preview(file, 2000), "Página " + (index + 1) + " de " + flyer.title); }
        catch (Exception | OutOfMemoryError failure) { shell.bad("Não consegui ampliar esta página."); }
    }

    // ---- Aprovação ----------------------------------------------------------
    private void giveBack(FlyerFiles.Flyer flyer) {
        EditText input = new EditText(this);
        PremiumUi.field(input);
        input.setHint("Ex. Trocar a foto do café e conferir o preço do arroz");
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setFilters(new InputFilter[] {new InputFilter.LengthFilter(300)});
        LinearLayout box = Shell.column(this);
        box.setPadding(dp(20), dp(8), dp(20), 0);
        box.addView(input, new LinearLayout.LayoutParams(-1, -2));
        new AlertDialog.Builder(this).setTitle("O que precisa mudar?").setView(box).setNegativeButton("Voltar", null)
            .setPositiveButton("Devolver", (dialog, which) -> {
                String note = StudioJob.clean(input.getText().toString(), 300);
                if (note.isEmpty()) shell.bad("Escreva o que precisa mudar antes de devolver.");
                else decide(flyer, "returned", note);
            }).show();
    }

    private void decide(FlyerFiles.Flyer flyer, String decision, String note) {
        if (busy) { Toast.makeText(this, "Espere as páginas terminarem de baixar.", Toast.LENGTH_SHORT).show(); return; }
        ready(false);
        shell.tell("Enviando a decisão…");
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
                if (!message.isEmpty()) { shell.bad(message); ready(true); return; }
                Toast.makeText(this, "approved".equals(decision) ? "Aprovado. Já dá para compartilhar." : "Devolvido com o recado.", Toast.LENGTH_LONG).show();
                load();
            });
        });
    }

    private void mark(View cell, TextView mark, int index, FlyerFiles.Flyer flyer) {
        String name = "Página " + (index + 1);
        if (!flyer.approved()) {
            mark.setText(name);
            cell.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 12));
            cell.setContentDescription(name + " de " + flyer.pages.size() + ", toque para ampliar");
            return;
        }
        boolean on = chosen.contains(index);
        cell.setBackground(on ? Shell.picked(this, 12) : PremiumUi.card(this, PremiumUi.PANEL, 12));
        ((ViewGroup) cell).getChildAt(0).setAlpha(on ? 1f : .4f);
        mark.setText(on ? "✓ " + name + " vai" : name + " fica fora");
        mark.setTextColor(on ? PremiumUi.PRIMARY : PremiumUi.MUTED);
        cell.setContentDescription(name + " de " + flyer.pages.size() + (on ? ", incluída" : ", fora"));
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
        shell.tell("Salvando na galeria…");
        worker.execute(() -> {
            String message;
            boolean saved = true;
            try {
                for (int index : pages) store(flyer, index);
                message = count(pages.size()) + (pages.size() == 1 ? " salva" : " salvas") + " na galeria, no álbum SR Studio.";
            } catch (Exception failure) {
                message = "Não foi possível salvar na galeria. Confira o espaço do aparelho.";
                saved = false;
            }
            final String text = message;
            final boolean good = saved;
            post(mine, () -> { if (good) shell.good(text); else shell.bad(text); Toast.makeText(this, text, Toast.LENGTH_LONG).show(); ready(true); });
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
