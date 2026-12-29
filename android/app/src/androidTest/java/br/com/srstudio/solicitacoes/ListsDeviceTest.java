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

    private static TextView find(View view, String words) {
        if (view instanceof TextView && (((TextView) view).getText().toString().contains(words) || String.valueOf(((TextView) view).getHint()).equals(words))) return (TextView) view;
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

    @Test public void theNoticeIsShown() throws Exception {
        if (android.os.Build.VERSION.SDK_INT >= 33) tools.getUiAutomation().executeShellCommand("pm grant " + context.getPackageName() + " android.permission.POST_NOTIFICATIONS").close();
        NoticeJob.show(context, Arrays.asList("Fim de Semana: falta colocar preço.", "Lista: 12 produtos no Montador."));
        Thread.sleep(500);
        android.app.NotificationManager manager = (android.app.NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        assertEquals(1, manager.getActiveNotifications().length);
        manager.cancelAll();
        NoticeJob.set(context, true);
        assertTrue(NoticeJob.on(context));
        NoticeJob.set(context, false);
    }
}
