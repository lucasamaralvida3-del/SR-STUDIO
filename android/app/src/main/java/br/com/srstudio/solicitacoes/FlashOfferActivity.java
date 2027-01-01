package br.com.srstudio.solicitacoes;

import android.Manifest;
import android.app.Activity;
import android.app.TimePickerDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.RectF;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.Toast;

import androidx.core.content.FileProvider;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Foto, preço e até que horas: a arte sai pronta no próprio celular, sem PC e sem internet. */
public final class FlashOfferActivity extends Activity {
    private static final int CAMERA = 701, GALLERY = 702, ALLOW_CAMERA = 703;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final FlashOffer offer = new FlashOffer();
    private FlashOfferArt art;
    private Bitmap photo;
    private float zoom = 1, panX, panY;
    private int height = FlashOfferArt.STATUS;
    private Shell shell;
    private Preview preview;
    private LinearLayout near;  // a barra de aproximar a foto, com o nome dela
    private Button image, video, save, until, unit, shape;
    private SeekBar closer;
    private volatile boolean stopped;
    private boolean busy;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (MobileSession.token.isEmpty() && !MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        try {
            art = new FlashOfferArt(this);
        } catch (Exception failure) {
            Toast.makeText(this, "Não consegui abrir a arte. Atualize o aplicativo.", Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        Calendar now = Calendar.getInstance();
        offer.date = new SimpleDateFormat("dd/MM/yyyy", Locale.ROOT).format(now.getTime());
        offer.hour = Math.min(22, Math.max(18, now.get(Calendar.HOUR_OF_DAY) + 2));
        if (state != null) {
            offer.hour = state.getInt("hour", offer.hour);
            offer.minute = state.getInt("minute");
            offer.unit = state.getString("unit", offer.unit);
            height = state.getInt("height", height);
        }
        build();
        File kept = picture();
        if (state != null && state.getBoolean("photo") && kept.isFile()) load(Uri.fromFile(kept));
        else ready();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putInt("hour", offer.hour);
        state.putInt("minute", offer.minute);
        state.putString("unit", offer.unit);
        state.putInt("height", height);
        state.putBoolean("photo", photo != null);
    }

    @Override protected void onDestroy() {
        stopped = true;
        worker.shutdownNow();
        super.onDestroy();
    }

    private int dp(int value) { return PremiumUi.dp(this, value); }

    // ---- Tela -------------------------------------------------------------
    private void build() {
        shell = new Shell(this, "Oferta relâmpago", "A arte sai pronta no celular", "flash", "oferta");

        LinearLayout look = Shell.card(this);
        preview = new Preview(this);
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(dp(230), -2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        look.addView(preview, middle);
        near = Shell.column(this);
        near.addView(PremiumUi.text(this, "Aproximar a foto", 13, PremiumUi.MUTED, true));
        closer = new SeekBar(this);
        closer.setMax(150);
        closer.setMinimumHeight(dp(48));
        closer.setContentDescription("Aproximar a foto");
        closer.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int value, boolean user) { zoom = 1 + value / 100f; preview.invalidate(); }
            @Override public void onStartTrackingTouch(SeekBar bar) { }
            @Override public void onStopTrackingTouch(SeekBar bar) { }
        });
        near.addView(closer, new LinearLayout.LayoutParams(-1, dp(48)));
        near.setVisibility(View.GONE);
        Shell.add(look, near, 12);
        LinearLayout source = row(look);
        source.addView(button("Tirar foto", "main", this::openCamera), half(0));
        source.addView(button("Da galeria", "", this::openGallery), half(10));
        shape = button("", "", () -> { height = height == FlashOfferArt.STATUS ? FlashOfferArt.FEED : FlashOfferArt.STATUS; preview.requestLayout(); ready(); });
        Shell.add(look, shape, 10);
        Shell.add(shell.page, look, 2);

        LinearLayout form = Shell.card(this);
        form.addView(PremiumUi.text(this, "Produto e preço", 17, PremiumUi.TEXT, true));
        Shell.add(form, field("Nome do produto", "Ex. Acém bovino", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS, 60, value -> offer.name = value), 12);
        LinearLayout prices = row(form);
        int decimal = InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL;
        prices.addView(field("Preço", "Ex. 19,90", decimal, 9, value -> offer.cents = FlashOffer.parsePrice(value)), half(0));
        prices.addView(field("Antigo (opcional)", "Ex. 24,90", decimal, 9, value -> offer.oldCents = value.trim().isEmpty() ? -1 : FlashOffer.parsePrice(value)), half(10));
        LinearLayout choices = row(form);
        unit = button("", "", this::nextUnit);
        until = button("", "", this::chooseHour);
        choices.addView(unit, half(0));
        choices.addView(until, half(10));
        Shell.add(shell.page, form, 12);

        image = button("Compartilhar imagem", "main", () -> make(false, false));
        video = button("Compartilhar vídeo animado", "", () -> make(true, false));
        shell.foot(image, video);
        save = button("Salvar imagem na galeria", "", () -> make(false, true));
        save.setVisibility(Build.VERSION.SDK_INT >= 29 ? View.VISIBLE : View.GONE);
        Shell.add(shell.page, save, 12);
    }

    private interface Typed { void set(String value); }

    /** Nome em cima e campo embaixo. */
    private LinearLayout field(String label, String hint, int type, int limit, Typed typed) {
        LinearLayout box = Shell.column(this);
        EditText field = new EditText(this);
        box.addView(Shell.label(field, label));
        field.setHint(hint);
        field.setTextSize(16);
        PremiumUi.field(field);
        field.setSingleLine();
        field.setInputType(type);
        if ((type & InputType.TYPE_MASK_CLASS) == InputType.TYPE_CLASS_NUMBER) PremiumUi.decimal(field);
        field.setFilters(new InputFilter[] {new InputFilter.LengthFilter(limit)});
        Shell.add(box, field, 5);
        field.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable value) { typed.set(value.toString()); ready(); }
        });
        return box;
    }

    private LinearLayout row(LinearLayout place) {
        LinearLayout row = new LinearLayout(this);
        Shell.add(place, row, 12);
        return row;
    }

    private LinearLayout.LayoutParams half(int start) {
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -1, 1);
        layout.setMarginStart(dp(start));
        return layout;
    }

    private Button button(String text, String style, Runnable run) {
        Button button = PremiumUi.button(this, text, style);
        button.setOnClickListener(view -> run.run());
        return button;
    }

    private void ready() {
        if (image == null) return;
        unit.setText("Vendido por " + offer.unit);
        until.setText(offer.untilText().substring(0, 1) + offer.untilText().substring(1).toLowerCase(new Locale("pt", "BR")));
        shape.setText(height == FlashOfferArt.STATUS ? "Formato: em pé, para Status" : "Formato: feed e grupos");
        String missing = offer.missing(photo != null);
        if (!busy && missing.isEmpty()) shell.good("Pronto. Arraste a foto para ajustar.");
        else if (!busy) shell.tell(missing);
        for (Button button : new Button[] {image, video, save}) {
            button.setEnabled(!busy && missing.isEmpty());
            button.setAlpha(button.isEnabled() ? 1f : .5f);
        }
        preview.invalidate();
    }

    private void nextUnit() {
        int index = java.util.Arrays.asList(FlashOffer.UNITS).indexOf(offer.unit);
        offer.unit = FlashOffer.UNITS[(index + 1) % FlashOffer.UNITS.length];
        ready();
    }

    private void chooseHour() {
        new TimePickerDialog(this, (view, hour, minute) -> { offer.hour = hour; offer.minute = minute; ready(); }, offer.hour, offer.minute, true).show();
    }

    /** A arte desenhada direto na tela: o que aparece aqui é o que sai. */
    private final class Preview extends View {
        private float lastX, lastY;

        Preview(Context context) {
            super(context);
            setContentDescription("Prévia da oferta");
        }

        @Override protected void onMeasure(int wide, int high) {
            int width = MeasureSpec.getSize(wide);
            setMeasuredDimension(width, Math.round(width * height / (float) FlashOfferArt.WIDTH));
        }

        @Override protected void onDraw(Canvas canvas) {
            float scale = getWidth() / (float) FlashOfferArt.WIDTH;
            canvas.save();
            canvas.scale(scale, scale);
            art.draw(canvas, offer, photo, zoom, panX, panY, height, FlashOfferArt.STILL);
            canvas.restore();
        }

        @Override public boolean onTouchEvent(MotionEvent event) {
            if (photo == null || busy) return false;
            if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
                RectF area = FlashOfferArt.photoArea(height);
                float scale = FlashOfferArt.WIDTH / (float) getWidth();
                if (!area.contains(event.getX() * scale, event.getY() * scale)) return false;
                getParent().requestDisallowInterceptTouchEvent(true);
            } else if (event.getActionMasked() == MotionEvent.ACTION_MOVE) {
                RectF area = FlashOfferArt.photoArea(height);
                float[] values = new float[9];
                FlashOfferArt.placement(photo, zoom, 0, 0, area).getValues(values);
                float spareX = photo.getWidth() * values[Matrix.MSCALE_X] - area.width(), spareY = photo.getHeight() * values[Matrix.MSCALE_Y] - area.height();
                float scale = 2f * FlashOfferArt.WIDTH / getWidth();
                if (spareX > 1) panX = Math.max(-1, Math.min(1, panX + (event.getX() - lastX) * scale / spareX));
                if (spareY > 1) panY = Math.max(-1, Math.min(1, panY + (event.getY() - lastY) * scale / spareY));
                invalidate();
            } else if (event.getActionMasked() == MotionEvent.ACTION_UP) performClick();
            lastX = event.getX();
            lastY = event.getY();
            return true;
        }

        @Override public boolean performClick() { return super.performClick(); }
    }

    // ---- Foto -------------------------------------------------------------
    private File folder() {
        File folder = new File(getCacheDir(), "flash");
        folder.mkdirs();
        return folder;
    }

    private File picture() { return new File(folder(), "foto.jpg"); }

    private Uri shared(File file) { return FileProvider.getUriForFile(this, getPackageName() + ".updates", file); }

    private void openCamera() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.CAMERA}, ALLOW_CAMERA);
            return;
        }
        picture().delete();
        Uri target = shared(picture());
        Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, target);
        intent.setClipData(ClipData.newRawUri("", target));
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        try {
            startActivityForResult(intent, CAMERA);
        } catch (ActivityNotFoundException missing) {
            shell.bad("Este aparelho não tem aplicativo de câmera. Use uma foto da galeria.");
        }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request != ALLOW_CAMERA) return;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) openCamera();
        else shell.bad("Sem permissão para a câmera. Você pode usar uma foto da galeria.");
    }

    private void openGallery() {
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE);
        try {
            startActivityForResult(Intent.createChooser(intent, "Foto do produto"), GALLERY);
        } catch (ActivityNotFoundException missing) {
            shell.bad("Não achei um aplicativo de fotos neste aparelho.");
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result != RESULT_OK) return;
        if (request == CAMERA) load(Uri.fromFile(picture()));
        else if (request == GALLERY && data != null && data.getData() != null) load(data.getData());
    }

    private void load(Uri source) {
        busy = true;
        shell.tell("Abrindo a foto…");
        ready();
        worker.execute(() -> {
            Bitmap found = null;
            try {
                found = read(source);
            } catch (Exception | OutOfMemoryError ignored) { }
            final Bitmap opened = found;
            post(() -> {
                busy = false;
                if (opened != null) {
                    photo = opened;
                    zoom = 1;
                    panX = panY = 0;
                    closer.setProgress(0);
                    near.setVisibility(View.VISIBLE);
                }
                ready();
                if (opened == null) shell.bad("Não consegui abrir esta foto. Tente outra.");
            });
        });
    }

    /** Diminui ao abrir e endireita a foto tirada com o celular deitado. */
    private Bitmap read(Uri source) throws Exception {
        File local = new File(folder(), "original");
        if (!"file".equals(source.getScheme())) {
            try (InputStream input = getContentResolver().openInputStream(source); OutputStream output = new FileOutputStream(local)) {
                copy(input, output);
            }
        } else local = new File(source.getPath());
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(local.getPath(), options);
        options.inSampleSize = 1;
        while (Math.min(options.outWidth, options.outHeight) / (options.inSampleSize * 2) >= 1000) options.inSampleSize *= 2;
        options.inJustDecodeBounds = false;
        Bitmap bitmap = BitmapFactory.decodeFile(local.getPath(), options);
        if (bitmap == null) return null;
        int turn = new android.media.ExifInterface(local.getPath()).getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION, 1);
        int degrees = turn == 6 ? 90 : turn == 3 ? 180 : turn == 8 ? 270 : 0;
        if (degrees == 0) return bitmap;
        Matrix matrix = new Matrix();
        matrix.postRotate(degrees);
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), matrix, true);
    }

    private static void copy(InputStream input, OutputStream output) throws Exception {
        if (input == null || output == null) throw new java.io.IOException("Arquivo indisponível.");
        byte[] buffer = new byte[65536];
        int count;
        while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
    }

    // ---- Saída ------------------------------------------------------------
    private void make(boolean animated, boolean gallery) {
        busy = true;
        ready();
        shell.tell(animated ? "Gerando o vídeo…" : "Gerando a imagem…");
        final File target = new File(folder(), offer.fileName(animated ? ".mp4" : ".jpg"));
        final Bitmap picture = photo;
        final float z = zoom, x = panX, y = panY;
        final int high = height;
        worker.execute(() -> {
            String message = "";
            try {
                File[] old = folder().listFiles((dir, name) -> name.startsWith("Oferta relampago"));
                if (old != null) for (File file : old) file.delete();
                if (animated) FlashVideo.write(target, FlashOfferArt.WIDTH, high, FlashOfferArt.SECONDS,
                    (canvas, seconds) -> art.draw(canvas, offer, picture, z, x, y, high, seconds),
                    percent -> {
                        if (percent % 5 == 0) post(() -> shell.tell("Gerando o vídeo… " + percent + "%"));
                        return !stopped;
                    });
                else {
                    Bitmap still = art.still(offer, picture, z, x, y, high);
                    try (OutputStream output = new FileOutputStream(target)) {
                        if (!still.compress(Bitmap.CompressFormat.JPEG, 95, output)) throw new java.io.IOException("Sem espaço.");
                    }
                    still.recycle();
                }
                if (gallery) store(target);
            } catch (Exception | OutOfMemoryError failure) {
                message = animated ? "Este aparelho não conseguiu gerar o vídeo. Use a imagem." : "Não consegui gerar a imagem. Confira o espaço do aparelho.";
            }
            final String error = message;
            post(() -> {
                busy = false;
                ready();
                if (!error.isEmpty()) shell.bad(error);
                else if (gallery) shell.good("Imagem salva na galeria, no álbum SR Studio.");
                else send(target, animated ? "video/mp4" : "image/jpeg");
            });
        });
    }

    private void send(File file, String type) {
        Uri uri = shared(file);
        Intent intent = new Intent(Intent.ACTION_SEND).setType(type).putExtra(Intent.EXTRA_STREAM, uri);
        intent.setClipData(ClipData.newUri(getContentResolver(), file.getName(), uri));
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivity(Intent.createChooser(intent, "Compartilhar oferta"));
    }

    @android.annotation.TargetApi(29)
    private void store(File file) throws Exception {
        ContentValues values = new ContentValues();
        values.put(MediaStore.Images.Media.DISPLAY_NAME, file.getName());
        values.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
        values.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/SR Studio");
        values.put(MediaStore.Images.Media.IS_PENDING, 1);
        Uri target = getContentResolver().insert(MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), values);
        if (target == null) throw new java.io.IOException("Galeria indisponível.");
        boolean done = false;
        try {
            try (InputStream input = new FileInputStream(file); OutputStream output = getContentResolver().openOutputStream(target)) { copy(input, output); }
            values.clear();
            values.put(MediaStore.Images.Media.IS_PENDING, 0);
            getContentResolver().update(target, values, null, null);
            done = true;
        } finally {
            if (!done) getContentResolver().delete(target, null, null);
        }
    }

    private void post(Runnable run) {
        runOnUiThread(() -> { if (!isFinishing() && !isDestroyed()) run.run(); });
    }
}
