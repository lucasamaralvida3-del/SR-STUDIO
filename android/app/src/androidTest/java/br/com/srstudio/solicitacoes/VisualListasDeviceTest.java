package br.com.srstudio.solicitacoes;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Rect;
import android.net.Uri;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.ScrollView;
import android.widget.TextView;

import androidx.core.content.FileProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Fotografa encarte, listas, encartes prontos e oferta relâmpago, e confere que o botão principal e os campos ficam à mão. */
@RunWith(AndroidJUnit4.class)
public final class VisualListasDeviceTest {
    private final Instrumentation tools = InstrumentationRegistry.getInstrumentation();
    private final Context context = tools.getTargetContext();
    private Activity screen;
    private boolean tight;

    @Before public void enter() throws Exception {
        MobileSession.save(context, new JSONObject().put("token", new String(new char[43]).replace('\0', 'a')).put("display_name", "Ana").put("username", "ana").put("role", "manager")
            .put("permissions", new JSONObject().put("flyers_make", true).put("prices", true).put("approve", true)), "");
    }

    @After public void leave() throws Exception {
        if (screen != null) tools.runOnMainSync(screen::finish);
        if (tight) { shell("settings put system font_scale 1.0"); shell("wm density reset"); Thread.sleep(1500); }
        MobileSession.clearActive(context);
        context.getSharedPreferences("sr_lists", Context.MODE_PRIVATE).edit().clear().commit();
        clean(new File(context.getCacheDir(), "flyers"));
    }

    private static void clean(File file) {
        File[] inside = file.listFiles();
        if (inside != null) for (File one : inside) clean(one);
        file.delete();
    }

    private void shell(String command) throws Exception { tools.getUiAutomation().executeShellCommand(command).close(); }

    /** Tela de 360 dp com a letra grande do Android. */
    private void squeeze() throws Exception {
        tight = true;
        shell("settings put system font_scale 1.3");
        shell("wm density " + context.getResources().getDisplayMetrics().widthPixels * 160 / 360);
        Thread.sleep(2000);
    }

    private <T extends Activity> T open(Class<T> which) {
        T made = which.cast(tools.startActivitySync(new Intent(context, which).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)));
        screen = made;
        return made;
    }

    private void shot(String name) throws Exception {
        tools.waitForIdleSync();
        Thread.sleep(700);
        Bitmap bitmap = tools.getUiAutomation().takeScreenshot();
        if (bitmap == null) return;
        try (FileOutputStream output = new FileOutputStream(new File(context.getExternalFilesDir(null), name + ".jpg"))) { assertTrue(bitmap.compress(Bitmap.CompressFormat.JPEG, 85, output)); }
    }

    private void scroll(boolean end) {
        tools.runOnMainSync(() -> {
            ScrollView scroll = (ScrollView) ((ViewGroup) screen.findViewById(android.R.id.content)).getChildAt(0);
            scroll.scrollTo(0, end ? scroll.getChildAt(0).getHeight() : 0);
        });
        tools.waitForIdleSync();
    }

    private static TextView find(View at, String words) {
        if (at.getVisibility() != View.VISIBLE) return null;
        if (at instanceof TextView && (((TextView) at).getText().toString().contains(words) || words.contentEquals(String.valueOf(at.getContentDescription())))) return (TextView) at;
        if (at instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) at).getChildCount(); i++) {
            TextView found = find(((ViewGroup) at).getChildAt(i), words);
            if (found != null) return found;
        }
        return null;
    }

    private TextView find(String words) {
        TextView[] found = new TextView[1];
        tools.runOnMainSync(() -> found[0] = find(screen.getWindow().getDecorView(), words));
        assertNotNull(words, found[0]);
        return found[0];
    }

    private void tap(String words) {
        TextView found = find(words);
        tools.runOnMainSync(() -> {
            View view = found;
            while (!view.hasOnClickListeners() && !(view instanceof android.widget.CheckBox) && view.getParent() instanceof View) view = (View) view.getParent();
            view.performClick();
        });
        tools.waitForIdleSync();
    }

    /** O botão aparece inteiro e tem altura de dedo. */
    private void handy(String words) {
        TextView button = find(words);
        tools.runOnMainSync(() -> {
            Rect seen = new Rect();
            assertTrue(words, button.getGlobalVisibleRect(seen));
            assertEquals(words + " cortado", button.getHeight(), seen.height());
            assertTrue(words + " baixo demais", button.getHeight() >= PremiumUi.dp(screen, 48));
        });
    }

    // ---- Encarte ------------------------------------------------------------------------------
    private static JSONObject job(int number, String kind, String title, String status, String message) throws Exception {
        return new JSONObject().put("id", "00000000-0000-4000-8000-00000000000" + number).put("kind", kind).put("title", title).put("status", status).put("message", message)
            .put("display_name", "Ana").put("created_at", "2027-01-01T11:3" + number + ":00Z").put("mine", true).put("flyer_id", "");
    }

    @Test public void theJobListSaysEachState() throws Exception {
        StudioActivity studio = open(StudioActivity.class);
        Thread.sleep(1000);
        tools.runOnMainSync(() -> studio.draw(new ArrayList<>()));
        find("Nenhum pedido ainda");
        handy("Criar encarte da planilha");
        shot("visual-b-1-encarte-vazio");
        JSONObject jobs = new JSONObject().put("jobs", new JSONArray()
            .put(job(1, "flyer", "Terça Verde 05/01", "queued", "")).put(job(2, "flyer", "Quinta Filé 07/01", "working", ""))
            .put(job(3, "flyer", "Fim de Semana 31/12 a 01/01", "done", "12 páginas prontas.")).put(job(4, "flyer", "Segunda da Limpeza", "failed", "A planilha não tem a coluna de promoção."))
            .put(job(5, "photo", "Café Vasconcelos 500 g", "done", "Foto guardada no banco.")));
        tools.runOnMainSync(() -> studio.draw(StudioJob.parse(jobs)));
        for (String words : new String[] {"Na fila", "O PC está montando", "Pronto", "Deu erro", "Ver e compartilhar"}) find(words);
        shot("visual-b-2-pedidos");
        scroll(true);
        shot("visual-b-3-pedidos-fim");
    }

    private static JSONObject style(String id, String name, String group, String tag) throws Exception { return new JSONObject().put("id", id).put("name", name).put("group", group).put("tag", tag); }

    private StudioActivity sheet() throws Exception {
        StudioActivity studio = open(StudioActivity.class);
        JSONObject options = new JSONObject().put("flyer_choices", 1).put("cities", new JSONArray()).put("models", new JSONArray()).put("campaigns", new JSONArray()
            .put(style("terca-verde", "Terça Verde", "Terça Verde", "Novo")).put(style("ofertas-hortifruti", "Ofertas do Hortifruti", "Terça Verde", "Novo")).put(style("quinta-file", "Quinta Filé", "Quinta Filé", "")));
        List<String[]> rows = new ArrayList<>();
        rows.add(new String[] {"OFERTA TERÇA VERDE 05/01/2027"});
        rows.add(new String[] {"CÓDIGO", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO"});
        String[] names = {"ALHO NACIONAL", "ABÓBORA CABOTIÁ", "BANANA PRATA", "TOMATE", "PITAYA", "COCO VERDE", "KIWI", "MANGA"};
        for (int i = 0; i < names.length; i++) rows.add(new String[] {String.valueOf(i + 1), "KG", names[i], "9.9", i == 7 ? "" : "4.9"});
        File file = new File(context.getCacheDir(), "flash/TERCA VERDE.xlsx");
        file.getParentFile().mkdirs();
        try (FileOutputStream output = new FileOutputStream(file)) { output.write(ListSheet.write(rows)); }
        Uri uri = FileProvider.getUriForFile(context, context.getPackageName() + ".updates", file);
        tools.runOnMainSync(() -> { studio.options = options; studio.onNewIntent(new Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, uri)); });
        for (int i = 0; i < 50; i++) {
            boolean[] ready = new boolean[1];
            tools.runOnMainSync(() -> ready[0] = find(screen.getWindow().getDecorView(), "Montar encarte") != null);
            if (ready[0]) break;
            Thread.sleep(200);
        }
        return studio;
    }

    @Test public void theFlyerIsReadyToSend() throws Exception {
        StudioActivity studio = sheet();
        handy("Montar encarte");
        shot("visual-b-4-passos");
        tap("Descobrir pela planilha");
        tap("Ofertas do Hortifruti");
        tools.runOnMainSync(() -> studio.showPick(true));
        tap("BANANA PRATA");
        shot("visual-b-5-individuais");
        tap("Usar este produto");
        tap("Dividir por categoria");
        find("Sim, separar por categoria");
        scroll(false);
        shot("visual-b-6-pronto-inicio");
        scroll(true);
        handy("Montar encarte");
        shot("visual-b-7-pronto-fim");
        tap("Ofertas do Hortifruti");
        find("Escolhido");
        shot("visual-b-8-estilo-escolhido");
    }

    @Test public void theStepsFitASmallScreenWithBigLetters() throws Exception {
        squeeze();
        sheet();
        handy("Montar encarte");
        shot("visual-b-9-passos-letra-grande");
        scroll(true);
        handy("Montar encarte");
        shot("visual-b-10-passos-letra-grande-fim");
    }

    // ---- Montar promoção ------------------------------------------------------------------------
    private static JSONObject line(String id, String name, String promo, String note, String part) throws Exception {
        return new JSONObject().put("id", id).put("name", name).put("unit", "UN").put("retail", "29,90").put("last", "24,90").put("last_club", "23,90").put("promo", promo).put("note", note).put("part", part);
    }

    private void lists() throws Exception {
        JSONObject board = new JSONObject().put("montador", 1).put("campaigns_list", new JSONArray().put(new JSONObject().put("id", "fds").put("name", "Fim de Semana"))).put("lists", new JSONArray()
            .put(new JSONObject().put("id", "a1b2c3d4e5f6").put("name", "Fim de Semana").put("days", "31/12 a 01/01").put("state", "preco").put("waiting", 1).put("lines", new JSONArray()
                .put(line("l1", "CAMPARI 998ML", "", "", "Mercearia")).put(line("l2", "ARROZ VASCONCELOS 5KG TP1", "19,90", "abaixo do custo", "Mercearia")).put(line("l3", "CERVEJA AMSTEL 350ML LT", "3,58", "", "Cervejas"))))
            .put(new JSONObject().put("id", "b1b2c3d4e5f6").put("name", "Terça Verde").put("days", "05/01").put("state", "aprovar").put("lines", new JSONArray().put(line("l1", "TOMATE", "4,98", "", ""))))
            .put(new JSONObject().put("id", "c1b2c3d4e5f6").put("name", "Quinta Filé").put("days", "07/01").put("state", "salva").put("lines", new JSONArray())));
        context.getSharedPreferences("sr_lists", Context.MODE_PRIVATE).edit().clear().putString("board", board.toString()).commit();
        open(ListsActivity.class);
    }

    @Test public void typingAPriceKeepsTheFieldAndCounts() throws Exception {
        lists();
        shot("visual-b-11-listas");
        tap("Fim de Semana · 31/12 a 01/01");
        find("2 de 3 com preço");
        TextView field = find("Promoção");
        tools.runOnMainSync(() -> {
            assertTrue("campo baixo demais", field.getHeight() >= PremiumUi.dp(screen, 48));
            ((EditText) field).setText("48,90");
        });
        find("3 de 3 com preço");
        assertSame("o campo não é refeito enquanto se digita", field, find("Promoção"));
        shot("visual-b-12-lista-com-produtos");
        scroll(true);
        shot("visual-b-13-lista-fim");
    }

    @Test public void thePricesFitASmallScreenWithBigLetters() throws Exception {
        squeeze();
        lists();
        tap("Fim de Semana · 31/12 a 01/01");
        shot("visual-b-14-precos-letra-grande");
    }

    // ---- Encartes prontos --------------------------------------------------------------------------
    private FlyerFiles.Flyer flyer(int number, String title, String status, int pages) throws Exception {
        String id = "00000000-0000-4000-8000-00000000000" + number;
        List<FlyerFiles.Page> made = new ArrayList<>();
        for (int i = 1; i <= pages; i++) {
            Bitmap art = Bitmap.createBitmap(400, 500, Bitmap.Config.ARGB_8888);
            new Canvas(art).drawColor(number == 1 ? 0xff16a34a : number == 2 ? 0xffe5322d : 0xfff97316);
            File file = new File(context.getCacheDir(), "flyers/" + id + "/0" + i + ".jpg");
            file.getParentFile().mkdirs();
            try (FileOutputStream output = new FileOutputStream(file)) { art.compress(Bitmap.CompressFormat.JPEG, 80, output); }
            made.add(new FlyerFiles.Page(file.getName(), "image/jpeg", "https://exemplo.invalid/" + i, file.length()));
        }
        FlyerFiles.Flyer flyer = new FlyerFiles.Flyer(id, title, "2027-01-01T11:30:00Z", made);
        flyer.status = status;
        flyer.author = "Ana";
        return flyer;
    }

    @Test public void theFinishedFlyersShowTheirState() throws Exception {
        FlyersActivity flyers = open(FlyersActivity.class);
        Thread.sleep(1500);
        shot("visual-b-15-encartes-sem-resposta");
        tools.runOnMainSync(() -> { flyers.flyers = new ArrayList<>(); flyers.showList(); });
        find("Nenhum encarte por aqui");
        shot("visual-b-16-encartes-vazio");
        FlyerFiles.Flyer ready = flyer(1, "Terça Verde 05/01", "approved", 3), waiting = flyer(2, "Fim de Semana 31/12 a 01/01", "pending", 2), back = flyer(3, "Quinta Filé 07/01", "returned", 1);
        waiting.canDecide = true;
        back.decidedBy = "Ana";
        back.note = "trocar a foto do café";
        tools.runOnMainSync(() -> { flyers.flyers = Arrays.asList(ready, waiting, back); flyers.showList(); });
        for (String words : new String[] {"Pronto para compartilhar", "Esperando a sua aprovação", "Devolvido por Ana: trocar a foto do café"}) find(words);
        shot("visual-b-17-encartes");
        tap("Terça Verde 05/01");
        Thread.sleep(1000);
        find("Compartilhar 3 páginas");
        tap("Página 2");
        handy("Compartilhar 2 páginas");
        find("Página 2 fica fora");
        shot("visual-b-18-encarte-aberto");
        tap("Voltar");
        tap("Fim de Semana 31/12 a 01/01");
        Thread.sleep(700);
        handy("Aprovar");
        shot("visual-b-19-encarte-aprovar");
    }

    // ---- Oferta relâmpago ------------------------------------------------------------------------------
    @Test public void theFlashOfferOpens() throws Exception {
        open(FlashOfferActivity.class);
        Thread.sleep(800);
        handy("Compartilhar imagem");
        shot("visual-b-20-oferta");
        scroll(true);
        shot("visual-b-21-oferta-fim");
    }
}
