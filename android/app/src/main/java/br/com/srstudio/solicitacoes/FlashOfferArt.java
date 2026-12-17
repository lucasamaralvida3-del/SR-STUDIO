package br.com.srstudio.solicitacoes;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;

import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Desenha a oferta relâmpago com a mesma arte e a mesma letra dos encartes da loja. */
final class FlashOfferArt {
    static final int WIDTH = 1080, FEED = 1350, STATUS = 1920;
    /** Duração do vídeo. O último instante é igual ao primeiro quadro parado. */
    static final float SECONDS = 8f;
    static final float STILL = -1f;
    private static final int ORANGE = 0xFFFF9D00, RED = 0xFFD71920;
    private static final float CAP = .86f, SPACING = -.03f;

    private final Bitmap background, seal;
    private final Typeface anton, data;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.SUBPIXEL_TEXT_FLAG);

    FlashOfferArt(Context context) throws IOException {
        background = read(context, "relampago/fundo.webp");
        seal = read(context, "relampago/selo.webp");
        anton = Typeface.createFromAsset(context.getAssets(), "relampago/anton.ttf");
        data = Typeface.createFromAsset(context.getAssets(), "relampago/data.ttf");
        text.setLetterSpacing(SPACING);
    }

    private static Bitmap read(Context context, String name) throws IOException {
        try (InputStream input = context.getAssets().open(name)) {
            Bitmap found = BitmapFactory.decodeStream(input);
            if (found == null) throw new IOException("Arte não encontrada: " + name);
            return found;
        }
    }

    Bitmap still(FlashOffer offer, Bitmap photo, float zoom, float panX, float panY, int height) {
        Bitmap bitmap = Bitmap.createBitmap(WIDTH, height, Bitmap.Config.ARGB_8888);
        draw(new Canvas(bitmap), offer, photo, zoom, panX, panY, height, STILL);
        return bitmap;
    }

    static RectF photoArea(int height) {
        return height > FEED ? new RectF(84, 830, WIDTH - 84, 1510) : new RectF(84, 742, WIDTH - 84, 1110);
    }

    // ---- Movimento --------------------------------------------------------
    private static float clamp(float value) { return Math.max(0, Math.min(1, value)); }

    private static float out(float value) { float left = 1 - clamp(value); return 1 - left * left * left; }

    /** 0 a 1 entre dois instantes; sempre 1 na imagem parada. */
    private static float step(float t, float start, float length) { return t < 0 ? 1 : clamp((t - start) / length); }

    private static float pulse(float t, float period, float amount) {
        return t < 0 ? 1 : 1 + amount * (float) Math.sin(t * 2 * Math.PI / period);
    }

    // ---- Arte -------------------------------------------------------------
    void draw(Canvas canvas, FlashOffer offer, Bitmap photo, float zoom, float panX, float panY, int height, float t) {
        canvas.drawColor(0xFF000000);
        paint.setShader(null);
        paint.setAlpha(255);
        // O fundo termina em preto: na versão em pé, só a faixa de baixo desce.
        int body = 1290;
        canvas.save();
        canvas.clipRect(0, 0, WIDTH, body);
        canvas.drawBitmap(background, null, new RectF(0, 0, WIDTH, FEED), paint);
        canvas.restore();
        canvas.save();
        canvas.translate(0, height - FEED);
        canvas.clipRect(0, body, WIDTH, FEED);
        canvas.drawBitmap(background, null, new RectF(0, 0, WIDTH, FEED), paint);
        canvas.restore();

        float entered = out(step(t, .1f, .45f));
        float size = (.6f + .4f * entered) * (t > .55f ? pulse(t, 1.6f, .018f) : 1);
        paint.setAlpha(Math.round(255 * entered));
        canvas.save();
        canvas.scale(size, size, 688, 289);
        canvas.drawBitmap(seal, null, new RectF(425.7f, 24, 951.7f, 554), paint);
        canvas.restore();
        paint.setAlpha(255);
        if (!offer.date.isEmpty()) label(canvas, offer.date, 191, 364, 15, 0xFFFFFFFF, data, 255);

        RectF area = photoArea(height);
        name(canvas, offer.name, area.top, step(t, .45f, .35f));
        photo(canvas, photo, zoom, panX, panY, area, step(t, .7f, .45f));
        price(canvas, offer, area, t);
        deadline(canvas, offer, area, height, t);
        label(canvas, "ENQUANTO DURAREM OS ESTOQUES", WIDTH / 2f, height - 28, 30, 0xFFFFFFFF, anton, 255);
        if (t >= 0 && t < .2f) canvas.drawColor(Math.round(255 * (1 - t / .2f)) << 24);
    }

    private void name(Canvas canvas, String value, float bottom, float shown) {
        List<String> lines = fit(value.trim().toUpperCase(new Locale("pt", "BR")), WIDTH - 130, 108);
        // O nome nunca encosta na ponta do raio, que termina em 554.
        float size = Math.min(text.getTextSize(), (bottom - 34 - 562) / (CAP + 1.06f * (lines.size() - 1))), advance = size * 1.06f;
        float first = bottom - 34 - advance * (lines.size() - 1);
        int alpha = Math.round(255 * shown);
        for (int i = 0; i < lines.size(); i++) {
            text.setTextSize(size);
            write(canvas, lines.get(i), WIDTH / 2f, first + advance * i + 40 * (1 - out(shown)), 0xFFFFFFFF, anton, alpha);
        }
    }

    /** Uma ou duas linhas, sempre com a maior letra que cabe. Deixa o tamanho escolhido em {@link #text}. */
    private List<String> fit(String value, float width, float largest) {
        text.setTypeface(anton);
        text.setTextSize(100);
        String[] words = value.split("\\s+");
        List<String> best = new ArrayList<>();
        best.add(value);
        float bestSize = Math.min(largest, width / Math.max(1, text.measureText(value)) * 100);
        for (int cut = 1; cut < words.length; cut++) {
            String top = join(words, 0, cut), low = join(words, cut, words.length);
            float size = Math.min(largest * .86f, width / Math.max(text.measureText(top), text.measureText(low)) * 100);
            if (size > bestSize * 1.05f) {
                best = new ArrayList<>();
                best.add(top);
                best.add(low);
                bestSize = size;
            }
        }
        text.setTextSize(Math.min(bestSize, best.size() == 1 ? largest : largest * .86f));
        return best;
    }

    private static String join(String[] words, int from, int to) {
        StringBuilder found = new StringBuilder();
        for (int i = from; i < to; i++) found.append(i > from ? " " : "").append(words[i]);
        return found.toString();
    }

    private void photo(Canvas canvas, Bitmap photo, float zoom, float panX, float panY, RectF area, float shown) {
        canvas.save();
        float grow = .86f + .14f * out(shown);
        canvas.scale(grow, grow, area.centerX(), area.centerY());
        int alpha = Math.round(255 * clamp(shown * 1.8f));
        paint.setColor(ORANGE);
        paint.setAlpha(alpha);
        canvas.drawRoundRect(area.left - 12, area.top - 12, area.right + 12, area.bottom + 12, 62, 62, paint);
        paint.setColor(0xFFFFFFFF);
        paint.setAlpha(alpha);
        canvas.drawRoundRect(area, 50, 50, paint);
        if (photo != null) {
            BitmapShader shader = new BitmapShader(photo, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
            shader.setLocalMatrix(placement(photo, zoom, panX, panY, area));
            paint.setShader(shader);
            canvas.drawRoundRect(area, 50, 50, paint);
            paint.setShader(null);
        }
        paint.setAlpha(255);
        canvas.restore();
    }

    /** Cobre a moldura; o deslocamento vai de -1 a 1 e nunca deixa borda vazia. */
    static Matrix placement(Bitmap photo, float zoom, float panX, float panY, RectF area) {
        float scale = Math.max(area.width() / photo.getWidth(), area.height() / photo.getHeight()) * Math.max(1, zoom);
        float spareX = photo.getWidth() * scale - area.width(), spareY = photo.getHeight() * scale - area.height();
        Matrix matrix = new Matrix();
        matrix.setScale(scale, scale);
        matrix.postTranslate(area.left - spareX / 2 * (1 - panX), area.top - spareY / 2 * (1 - panY));
        return matrix;
    }

    private void price(Canvas canvas, FlashOffer offer, RectF area, float t) {
        if (offer.cents < 0) return;
        float hit = step(t, 1.3f, .2f);
        if (hit <= 0) return;
        String whole = FlashOffer.whole(offer.cents), cents = FlashOffer.decimals(offer.cents);
        text.setTypeface(anton);
        text.setTextSize(212);
        // Preço de milhar diminui para sobrar lugar para o prazo e o preço antigo.
        float number = Math.min(212, 212 * 300 / text.measureText(whole));
        text.setTextSize(number);
        float wide = text.measureText(whole);
        float plate = Math.max(470, wide + 290), high = 236;
        RectF box = new RectF(WIDTH - 46 - plate, area.bottom - 118, WIDTH - 46, area.bottom - 118 + high);
        canvas.save();
        float scale = t < 0 ? 1 : hit < 1 ? 1.8f - .8f * hit * hit : t > 2.2f ? 1 + .05f * Math.max(0, (float) Math.sin((t - 2.2f) * 2 * Math.PI / 1.45f)) : 1;
        canvas.scale(scale, scale, box.centerX(), box.centerY());
        int alpha = Math.round(255 * clamp(hit * 2.2f));
        paint.setColor(0xFF000000);
        paint.setAlpha(alpha * 70 / 255);
        canvas.drawRoundRect(box.left, box.top + 10, box.right, box.bottom + 10, 78, 78, paint);
        paint.setColor(ORANGE);
        paint.setAlpha(alpha);
        canvas.drawRoundRect(box, 78, 78, paint);
        paint.setAlpha(255);
        float left = box.centerX() - (wide + 214) / 2;
        left(canvas, "R$", left, box.top + 154, 78, alpha);
        left(canvas, whole, left + 78, box.centerY() + number * .425f, number, alpha);
        left(canvas, cents, left + 88 + wide, box.top + 108, 94, alpha);
        left(canvas, offer.unit, left + 100 + wide, box.bottom - 34, 66, alpha);
        canvas.restore();
        if (offer.oldCents > offer.cents) {
            String before = "DE R$ " + FlashOffer.whole(offer.oldCents) + FlashOffer.decimals(offer.oldCents);
            text.setTextSize(52);
            float width = text.measureText(before);
            RectF old = new RectF(area.left + 20, area.bottom - 104, area.left + 60 + width, area.bottom - 22);
            paint.setColor(0xE6000000);
            paint.setAlpha(230 * alpha / 255);
            canvas.drawRoundRect(old, 30, 30, paint);
            left(canvas, before, old.left + 20, old.bottom - 20, 52, alpha);
            float from = old.left + 12 + text.measureText("DE R$ ");
            paint.setColor(RED);
            paint.setAlpha(alpha);
            paint.setStrokeWidth(6);
            canvas.drawLine(from, old.bottom - 26, old.right - 14, old.top + 24, paint);
            paint.setAlpha(255);
        }
    }

    private float priceWidth(FlashOffer offer) {
        if (offer.cents < 0) return 470;
        text.setTypeface(anton);
        float before = text.getTextSize();
        text.setTextSize(212);
        float width = Math.max(470, Math.min(300, text.measureText(FlashOffer.whole(offer.cents))) + 290);
        text.setTextSize(before);
        return width;
    }

    private void deadline(Canvas canvas, FlashOffer offer, RectF area, int height, float t) {
        float shown = step(t, 1.75f, .3f);
        if (shown <= 0) return;
        String until = offer.untilText();
        float top = height > FEED ? area.bottom + 170 : area.bottom + 34, high = height > FEED ? 150 : 108;
        float size = high * .62f;
        text.setTypeface(anton);
        text.setTextSize(size);
        float width = text.measureText(until) + high + 62;
        float room = WIDTH - 46 - priceWidth(offer) - 56 - 14;
        if (height <= FEED && width > room) {
            size *= (room - high - 44) / (width - high - 62);
            text.setTextSize(size);
            width = room;
        }
        float from = height > FEED ? (WIDTH - width) / 2 : 56;
        RectF box = new RectF(from, top, from + width, top + high);
        canvas.save();
        float grow = (.7f + .3f * out(shown)) * (t > 2.1f ? pulse(t, 1.6f, .02f) : 1);
        canvas.scale(grow, grow, box.centerX(), box.centerY());
        int alpha = Math.round(255 * clamp(shown * 2));
        paint.setColor(RED);
        paint.setAlpha(alpha);
        canvas.drawRoundRect(box, high / 2, high / 2, paint);
        // Relógio que se esvazia durante o vídeo.
        float center = box.left + high / 2, radius = high * .31f;
        paint.setColor(0xFFFFFFFF);
        paint.setAlpha(alpha * 90 / 255);
        canvas.drawCircle(center, box.centerY(), radius, paint);
        paint.setAlpha(alpha);
        float left = t < 0 ? .8f : 1 - clamp((t - 2) / (SECONDS - 2.4f));
        canvas.drawArc(center - radius, box.centerY() - radius, center + radius, box.centerY() + radius, -90 + 360 * (1 - left), 360 * left, true, paint);
        paint.setAlpha(255);
        left(canvas, until, box.left + high + 6, box.centerY() + size * CAP / 2, size, alpha);
        canvas.restore();
    }

    // ---- Texto ------------------------------------------------------------
    private void label(Canvas canvas, String value, float x, float baselineCenter, float size, int color, Typeface face, int alpha) {
        text.setTypeface(face);
        text.setTextSize(size);
        write(canvas, value, x, baselineCenter + size * .36f, color, face, alpha);
    }

    private void write(Canvas canvas, String value, float x, float baseline, int color, Typeface face, int alpha) {
        text.setTypeface(face);
        text.setColor(color);
        text.setAlpha(alpha);
        text.setTextAlign(Paint.Align.CENTER);
        canvas.drawText(value, x, baseline, text);
        text.setTextAlign(Paint.Align.LEFT);
    }

    private void left(Canvas canvas, String value, float x, float baseline, float size, int alpha) {
        text.setTypeface(anton);
        text.setTextSize(size);
        text.setColor(0xFFFFFFFF);
        text.setAlpha(alpha);
        text.setTextAlign(Paint.Align.LEFT);
        canvas.drawText(value, x, baseline, text);
    }
}
