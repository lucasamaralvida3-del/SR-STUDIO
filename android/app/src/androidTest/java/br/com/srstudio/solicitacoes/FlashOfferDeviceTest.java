package br.com.srstudio.solicitacoes;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.media.MediaExtractor;
import android.media.MediaFormat;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;

/** Desenha a arte e grava o vídeo num Android de verdade; a CI baixa os arquivos para conferência. */
@RunWith(AndroidJUnit4.class)
public final class FlashOfferDeviceTest {
    private final Instrumentation tools = InstrumentationRegistry.getInstrumentation();
    private final Context context = tools.getTargetContext();
    private final File out = context.getExternalFilesDir(null);

    private Bitmap photo() throws Exception {
        try (InputStream input = tools.getContext().getAssets().open("foto.webp")) { return BitmapFactory.decodeStream(input); }
    }

    private static FlashOffer offer(String name, String price, String old, String unit, int hour, int minute) {
        FlashOffer offer = new FlashOffer();
        offer.name = name; offer.cents = FlashOffer.parsePrice(price); offer.oldCents = old.isEmpty() ? -1 : FlashOffer.parsePrice(old);
        offer.unit = unit; offer.hour = hour; offer.minute = minute; offer.date = "17/12/2026";
        return offer;
    }

    private void save(Bitmap bitmap, String name) throws Exception {
        try (FileOutputStream output = new FileOutputStream(new File(out, name))) { assertTrue(bitmap.compress(Bitmap.CompressFormat.JPEG, 90, output)); }
    }

    @Test public void drawsBothShapes() throws Exception {
        FlashOfferArt art = new FlashOfferArt(context);
        save(art.still(offer("Acém bovino", "29,90", "38,90", "KG", 18, 0), photo(), 1, 0, 0, FlashOfferArt.STATUS), "arte-status.jpg");
        save(art.still(offer("Refrigerante Coca Cola Original 2 litros", "8,99", "", "UN", 19, 30), photo(), 1.4f, .5f, 0, FlashOfferArt.FEED), "arte-feed.jpg");
        save(art.still(offer("Máquina de lavar", "1299,00", "1599,90", "UN", 19, 30), photo(), 1, 0, 0, FlashOfferArt.FEED), "arte-preco-grande.jpg");
        for (float t : new float[] {.3f, .9f, 1.38f, 2.0f, 5f})
            save(frame(art, t), "quadro-" + Math.round(t * 100) + ".jpg");
    }

    private Bitmap frame(FlashOfferArt art, float t) throws Exception {
        Bitmap bitmap = Bitmap.createBitmap(FlashOfferArt.WIDTH, FlashOfferArt.STATUS, Bitmap.Config.ARGB_8888);
        art.draw(new android.graphics.Canvas(bitmap), offer("Acém bovino", "29,90", "38,90", "KG", 18, 0), photo(), 1, 0, 0, FlashOfferArt.STATUS, t);
        return bitmap;
    }

    @Test public void writesAVideoAnyPhoneOpens() throws Exception {
        FlashOfferArt art = new FlashOfferArt(context);
        FlashOffer offer = offer("Acém bovino", "29,90", "38,90", "KG", 18, 0);
        Bitmap photo = photo();
        File file = new File(out, "oferta.mp4");
        FlashVideo.write(file, FlashOfferArt.WIDTH, FlashOfferArt.STATUS, 3f,
            (canvas, seconds) -> art.draw(canvas, offer, photo, 1, 0, 0, FlashOfferArt.STATUS, seconds), percent -> true);
        MediaExtractor reader = new MediaExtractor();
        reader.setDataSource(file.getPath());
        MediaFormat format = reader.getTrackFormat(0);
        assertEquals("video/avc", format.getString(MediaFormat.KEY_MIME));
        assertEquals(1080, format.getInteger(MediaFormat.KEY_WIDTH));
        assertTrue(Math.abs(format.getLong(MediaFormat.KEY_DURATION) - 3_000_000L) < 400_000L);
        reader.release();
    }

    @Test public void studioScreensOpen() throws Exception {
        MobileSession.token = "teste";
        Activity activity = tools.startActivitySync(new Intent(context, StudioActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        show(activity, "Foto do produto", "pedir.jpg", "foto-produto.jpg");
        activity.finish();
    }

    /** Guarda a tela, toca no botão e guarda a seguinte. */
    private void show(Activity activity, String button, String before, String after) throws Exception {
        Thread.sleep(1500);
        save(tools.getUiAutomation().takeScreenshot().copy(Bitmap.Config.ARGB_8888, false), before);
        java.util.ArrayList<android.view.View> found = new java.util.ArrayList<>();
        activity.getWindow().getDecorView().findViewsWithText(found, button, android.view.View.FIND_VIEWS_WITH_TEXT);
        assertEquals(1, found.size());
        tools.runOnMainSync(() -> found.get(0).performClick());
        Thread.sleep(1000);
        save(tools.getUiAutomation().takeScreenshot().copy(Bitmap.Config.ARGB_8888, false), after);
    }

    @Test public void screenOpens() throws Exception {
        MobileSession.token = "teste";
        Activity activity = tools.startActivitySync(new Intent(context, FlashOfferActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        tools.waitForIdleSync();
        Thread.sleep(1500);
        save(tools.getUiAutomation().takeScreenshot().copy(Bitmap.Config.ARGB_8888, false), "tela.jpg");
        activity.finish();
    }
}
