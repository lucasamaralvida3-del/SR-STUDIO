package br.com.srstudio.solicitacoes;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;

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
import java.util.Arrays;

/** A tela Montar promoção num Android de verdade, com um quadro inventado e sem servidor. */
@RunWith(AndroidJUnit4.class)
public final class ListsDeviceTest {
    private static final String LIST = "a1b2c3d4e5f6";
    private final Instrumentation tools = InstrumentationRegistry.getInstrumentation();
    private final Context context = tools.getTargetContext();
    private Activity screen;

    private static JSONObject line(String id, String name, String retail, String last, String promo, String note) throws Exception {
        return new JSONObject().put("id", id).put("name", name).put("unit", "UN").put("retail", retail).put("last", last).put("last_club", "").put("promo", promo).put("note", note);
    }

    @Before public void enter() throws Exception {
        JSONObject login = new JSONObject().put("token", new String(new char[43]).replace('\0', 'a')).put("display_name", "Ana").put("username", "ana").put("role", "manager")
            .put("permissions", new JSONObject().put("flyers_make", true).put("prices", true).put("approve", true));
        MobileSession.save(context, login, "");
        JSONObject board = new JSONObject().put("montador", 1).put("campaigns_list", new JSONArray().put(new JSONObject().put("id", "fds").put("name", "Fim de Semana")).put(new JSONObject().put("id", "terca").put("name", "Terça Verde")))
            .put("lists", new JSONArray().put(new JSONObject().put("id", LIST).put("name", "Fim de Semana").put("days", "31/12 a 01/01").put("state", "preco").put("mark", "x").put("waiting", 1).put("lines", new JSONArray()
                .put(line("l1", "CAMPARI 998ML", "59,90", "49,90", "", "")).put(line("l2", "ARROZ VASCONCELOS 5KG TP1", "29,90", "24,90", "19,90", "abaixo do custo")))))
            .put("swap", new JSONArray().put(new JSONObject().put("name", "Tomate maduro").put("price", "7,98").put("before", "6,98"))).put("ended", new JSONArray().put("CAFÉ VASCONCELOS 500G"));
        context.getSharedPreferences("sr_lists", Context.MODE_PRIVATE).edit().clear().putString("board", board.toString()).commit();
        screen = tools.startActivitySync(new Intent(context, ListsActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    @After public void leave() {
        tools.runOnMainSync(screen::finish);
        MobileSession.clearActive(context);
        context.getSharedPreferences("sr_lists", Context.MODE_PRIVATE).edit().clear().commit();
    }

    private void shot(String name) throws Exception {
        tools.waitForIdleSync();
        Thread.sleep(700);
        Bitmap bitmap = tools.getUiAutomation().takeScreenshot();
        if (bitmap == null) return;
        try (FileOutputStream output = new FileOutputStream(new File(context.getExternalFilesDir(null), name + ".jpg"))) { assertTrue(bitmap.compress(Bitmap.CompressFormat.JPEG, 85, output)); }
    }

    private void tap(String words) {
        tools.runOnMainSync(() -> {
            View view = find(screen.getWindow().getDecorView(), words);
            assertNotNull(words, view);
            while (!view.hasOnClickListeners() && view.getParent() instanceof View) view = (View) view.getParent();
            view.performClick();
        });
        tools.waitForIdleSync();
    }

    /** Pelo texto, pela dica ou pelo nome que o leitor de tela fala: é onde ficam o "Voltar" da faixa azul e o nome dos campos de preço. */
    private static TextView find(View view, String words) {
        if (view instanceof TextView && (words.contentEquals(String.valueOf(view.getContentDescription())) || ((TextView) view).getText().toString().contains(words) || String.valueOf(((TextView) view).getHint()).equals(words))) return (TextView) view;
        if (view instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) view).getChildCount(); i++) {
            TextView found = find(((ViewGroup) view).getChildAt(i), words);
            if (found != null) return found;
        }
        return null;
    }

    @Test public void theListOpensAndTheTypedPriceSurvives() throws Exception {
        shot("listas-1-inicio");
        tap("Fim de Semana");
        tools.runOnMainSync(() -> {
            assertNotNull(find(screen.getWindow().getDecorView(), "Venda 59,90"));
            assertNotNull(find(screen.getWindow().getDecorView(), "abaixo do custo"));
            assertNull("sem ter preço em tudo não aprova", find(screen.getWindow().getDecorView(), "Aprovar esta"));
            ((EditText) find(screen.getWindow().getDecorView(), "Promoção")).setText("48,90");
        });
        shot("listas-2-precos");
        tap("Voltar");
        tap("Fim de Semana");
        tools.runOnMainSync(() -> assertEquals("48,90", ((EditText) find(screen.getWindow().getDecorView(), "Promoção")).getText().toString()));
        tap("Voltar");
        tap("Trocar ou tirar (2)");
        shot("listas-3-trocar");
        tools.runOnMainSync(() -> assertNotNull(find(screen.getWindow().getDecorView(), "Era R$ 6,98, agora R$ 7,98")));
    }

    @Test public void theNotebookScreenOpens() throws Exception {
        tap("Foto do caderno");
        shot("listas-4-caderno");
        tools.runOnMainSync(() -> assertNotNull(find(screen.getWindow().getDecorView(), "Tirar foto")));
    }

    @Test public void theContinuousReaderOpens() throws Exception {
        tools.getUiAutomation().executeShellCommand("pm grant " + context.getPackageName() + " android.permission.CAMERA").close();
        Thread.sleep(800);
        tap("Bipar produtos");
        shot("listas-5-bipar");
        tools.runOnMainSync(() -> {
            assertNotNull(find(screen.getWindow().getDecorView(), "0 produtos lidos"));
            find(screen.getWindow().getDecorView(), "Terminei").performClick();
            assertNotNull(find(screen.getWindow().getDecorView(), "Bipe pelo menos um"));
        });
    }

    /** O quadro da Beta 2.01 do PC: a promoção é escolhida antes e cada produto entra em uma parte. */
    private void newBoard() throws Exception {
        JSONArray parts = new JSONArray();
        String[][] names = {{"limpeza", "Limpeza", "00"}, {"economia", "Economia", "01"}, {"cervejas", "Cervejas", "02"}};
        for (String[] one : names) parts.put(new JSONObject().put("id", one[0]).put("name", one[1]).put("tag", one[2]));
        JSONObject board = new JSONObject().put("montador", 1).put("campaigns_list", new JSONArray().put(new JSONObject().put("id", "segunda").put("name", "Segunda da Limpeza").put("tag", "00").put("parts", parts))
                .put(new JSONObject().put("id", "terca").put("name", "Terça Verde").put("tag", "10")))
            .put("lists", new JSONArray().put(new JSONObject().put("id", LIST).put("name", "Segunda da Limpeza").put("campaign", "segunda").put("days", "04/01 a 05/01").put("state", "preco").put("mark", "x").put("lines", new JSONArray()
                .put(line("l1", "AMACIANTE YPE 2L", "12,64", "9,83", "", "").put("part", "Limpeza")).put(line("l2", "ARROZ PATOSUL 5KG", "23,69", "21,87", "", "").put("part", "Economia")))))
            .put("beers", new JSONObject().put("where", "Fim de Semana, 25/12 a 27/12").put("rows", new JSONArray()
                .put(new JSONObject().put("code", "7896045506934").put("name", "CERVEJA AMSTEL 350ML LT").put("promo", "3,58").put("club", "3,58").put("limit", "6CX"))
                .put(new JSONObject().put("code", "7896045523412").put("name", "CERVEJA HEINEKEN 350ML LT").put("promo", "5,89").put("club", "5,89").put("limit", "6CX"))));
        tools.runOnMainSync(screen::finish);
        context.getSharedPreferences("sr_lists", Context.MODE_PRIVATE).edit().clear().putString("board", board.toString()).commit();
        tools.getUiAutomation().executeShellCommand("pm grant " + context.getPackageName() + " android.permission.CAMERA").close();
        Thread.sleep(800);
        screen = tools.startActivitySync(new Intent(context, ListsActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    @Test public void eachProductGoesToAPartAndTheLastBeersComeReady() throws Exception {
        newBoard();
        tap("Bipar produtos");
        tools.runOnMainSync(() -> assertNotNull(find(screen.getWindow().getDecorView(), "Juntar em Segunda da Limpeza · 04/01 a 05/01")));
        shot("listas-6-qual-promocao");
        tools.runOnMainSync(() -> {
            View whole = screen.getWindow().getDecorView();
            TextView join = find(whole, "Juntar em");
            ViewGroup page = (ViewGroup) join.getParent();
            for (int i = page.indexOfChild(join) + 1; i < page.getChildCount(); i++)
                if (page.getChildAt(i) instanceof TextView && "Segunda da Limpeza".contentEquals(((TextView) page.getChildAt(i)).getText())) { page.getChildAt(i).performClick(); return; }
            throw new AssertionError("faltou a promoção");
        });
        tools.waitForIdleSync();
        tools.runOnMainSync(() -> {
            assertTrue(find(screen.getWindow().getDecorView(), "Limpeza").isShown());
            assertNull("as cervejas só aparecem na parte delas", find(screen.getWindow().getDecorView(), "Usar as da última"));
        });
        tap("Cervejas");
        tap("Usar as da última (2)");
        shot("listas-7-cervejas");
        tools.runOnMainSync(() -> {
            assertNotNull(find(screen.getWindow().getDecorView(), "2 produtos lidos"));
            assertNotNull(find(screen.getWindow().getDecorView(), "Promoção 3,58 · Clube 3,58 · 6CX"));
        });
        tap("Usar as da última (2)");
        tools.runOnMainSync(() -> assertNotNull(find(screen.getWindow().getDecorView(), "já estão na lista")));
        tap("CERVEJA AMSTEL 350ML LT");  // muda a parte e o preço
        shot("listas-9-mudar");
        android.view.accessibility.AccessibilityNodeInfo dialog = tools.getUiAutomation().getRootInActiveWindow();
        assertTrue("a janela mostra as partes", !dialog.findAccessibilityNodeInfosByText("Economia").isEmpty() && !dialog.findAccessibilityNodeInfosByText("3,58").isEmpty());
        dialog.findAccessibilityNodeInfosByText("Economia").get(0).performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK);
        dialog.findAccessibilityNodeInfosByText("Pronto").get(0).performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK);
        tools.waitForIdleSync();
        Thread.sleep(600);
        tools.runOnMainSync(() -> assertNotNull(find(screen.getWindow().getDecorView(), "6CX\nEconomia")));
        tap("Voltar");
        tools.runOnMainSync(() -> assertNotNull(find(screen.getWindow().getDecorView(), "Continuar bipando (2)")));
        String kept = context.getSharedPreferences("sr_lists", Context.MODE_PRIVATE).getString("scans", "");
        assertTrue(kept, kept.contains("segunda") && kept.contains("cervejas") && kept.contains("3,58"));
        tap("Segunda da Limpeza · 04/01 a 05/01");
        tools.runOnMainSync(() -> { assertNotNull(find(screen.getWindow().getDecorView(), "LIMPEZA")); assertNotNull(find(screen.getWindow().getDecorView(), "ECONOMIA")); });
    }

    @Test public void theNotebookPhotoAsksThePart() throws Exception {
        newBoard();
        tap("Foto do caderno");
        tools.runOnMainSync(() -> {
            ViewGroup page = (ViewGroup) find(screen.getWindow().getDecorView(), "LISTA NOVA").getParent();
            for (int i = page.indexOfChild(find(page, "LISTA NOVA")) + 1; i < page.getChildCount(); i++)
                if ("Segunda da Limpeza".contentEquals(((TextView) page.getChildAt(i)).getText())) { page.getChildAt(i).performClick(); return; }
        });
        tools.waitForIdleSync();
        tap("Economia");
        shot("listas-8-foto-por-parte");
        tools.runOnMainSync(() -> { assertNotNull(find(screen.getWindow().getDecorView(), "A foto entra em Economia")); assertNotNull(find(screen.getWindow().getDecorView(), "Tirar foto")); });
    }

    @Test public void theNoticeIsShown() throws Exception {
        if (android.os.Build.VERSION.SDK_INT >= 33) tools.getUiAutomation().executeShellCommand("pm grant " + context.getPackageName() + " android.permission.POST_NOTIFICATIONS").close();
        NoticeJob.show(context, Arrays.asList("Fim de Semana: falta colocar preço.", "Lista: 12 produtos no Montador."), ListsActivity.class);
        Thread.sleep(500);
        android.app.NotificationManager manager = (android.app.NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        assertEquals(1, manager.getActiveNotifications().length);
        manager.cancelAll();
        NoticeJob.set(context, true);
        assertTrue(NoticeJob.on(context));
        NoticeJob.set(context, false);
    }
}
