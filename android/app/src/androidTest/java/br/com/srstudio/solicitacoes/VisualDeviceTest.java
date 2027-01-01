package br.com.srstudio.solicitacoes;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ScrollView;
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
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** As telas com a cara do PC: abrem, mostram só o que o acesso permite e deixam a foto para conferir. Sem internet. */
@RunWith(AndroidJUnit4.class)
public final class VisualDeviceTest {
    // Um endereço que nunca responde: as telas ficam com o que está guardado no aparelho.
    private static final String CONNECTION = "https://localhost:1/" + repeat('a', 24) + "/" + repeat('b', 43);
    private final Instrumentation tools = InstrumentationRegistry.getInstrumentation();
    private final Context context = tools.getTargetContext();
    private final SharedPreferences requests = context.getSharedPreferences("poster_requests", Context.MODE_PRIVATE);
    private final SharedPreferences updates = context.getSharedPreferences("mobile_updates", Context.MODE_PRIVATE);
    private Activity screen;

    private static String repeat(char letter, int times) { return new String(new char[times]).replace('\0', letter); }

    @Before public void clean() {
        requests.edit().clear().putString("connection", CONNECTION).commit();
        updates.edit().putBoolean("auto", false).commit();
        MobileSession.clearActive(context);
    }

    @After public void leave() {
        close();
        MobileSession.clearActive(context);
        requests.edit().clear().commit();
        updates.edit().clear().commit();
    }

    private void enter(String role, String... permissions) throws Exception {
        JSONObject given = new JSONObject();
        for (String permission : permissions) given.put(permission, true);
        MobileSession.save(context, new JSONObject().put("token", repeat('a', 43)).put("display_name", "Ana").put("username", "ana")
            .put("role", role).put("permissions", given), CONNECTION);
    }

    private void open(Class<? extends Activity> target) {
        close();
        screen = tools.startActivitySync(new Intent(context, target).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        tools.waitForIdleSync();
    }

    private void close() {
        if (screen == null) return;
        Activity old = screen;
        screen = null;
        tools.runOnMainSync(old::finish);
        tools.waitForIdleSync();
    }

    private View view(View at, String words) {
        if (at.getVisibility() != View.VISIBLE) return null;
        if (at instanceof TextView && ((TextView) at).getText().toString().equals(words)) return at;
        if (at instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) at).getChildCount(); i++) {
            View found = view(((ViewGroup) at).getChildAt(i), words);
            if (found != null) return found;
        }
        return null;
    }

    private View find(String words) {
        View[] found = new View[1];
        tools.runOnMainSync(() -> found[0] = view(screen.getWindow().getDecorView(), words));
        return found[0];
    }

    private void tap(String words) {
        View found = find(words);
        assertNotNull(words, found);
        tools.runOnMainSync(() -> {
            View view = found;
            while (!view.hasOnClickListeners() && view.getParent() instanceof View) view = (View) view.getParent();
            view.performClick();
        });
        tools.waitForIdleSync();
    }

    private static ScrollView scroll(View at) {
        if (at instanceof ScrollView) return (ScrollView) at;
        if (at instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) at).getChildCount(); i++) {
            ScrollView found = scroll(((ViewGroup) at).getChildAt(i));
            if (found != null) return found;
        }
        return null;
    }

    private void shot(String name, boolean end) throws Exception {
        tools.runOnMainSync(() -> {
            ScrollView page = scroll(screen.getWindow().getDecorView());
            if (page != null) page.scrollTo(0, end ? page.getChildAt(0).getHeight() : 0);
        });
        tools.waitForIdleSync();
        Thread.sleep(700);
        Bitmap bitmap = tools.getUiAutomation().takeScreenshot();
        if (bitmap == null) return;
        try (FileOutputStream output = new FileOutputStream(new File(context.getExternalFilesDir(null), name + ".jpg"))) { assertTrue(bitmap.compress(Bitmap.CompressFormat.JPEG, 85, output)); }
    }

    @Test public void entrance() throws Exception {
        assertEquals("BOM DIA!", LoginActivity.greeting(5));
        assertEquals("BOA TARDE!", LoginActivity.greeting(12));
        assertEquals("BOA NOITE!", LoginActivity.greeting(18));
        assertEquals("BOA NOITE!", LoginActivity.greeting(4));
        open(LoginActivity.class);
        shot("visual-a-1-entrada", false);
        tap("Mostrar");
        assertNotNull(find("Ocultar"));
        // "Entrar" é o título e também o botão, que vem logo antes de "Configurar conexão".
        View configure = find("Configurar conexão");
        tools.runOnMainSync(() -> {
            ViewGroup form = (ViewGroup) configure.getParent();
            form.getChildAt(form.indexOfChild(configure) - 1).performClick();
        });
        tools.waitForIdleSync();
        assertNotNull(find("Informe usuário e senha."));
        shot("visual-a-1b-entrada-aviso", true);
    }

    @Test public void homeWithEverything() throws Exception {
        enter("owner", "posters", "flyers_view", "flyers_make", "log");
        open(MainActivity.class);
        for (String work : new String[] {"Escanear produto", "Criar encarte completo", "Encartes prontos", "Oferta relâmpago", "Montar promoção", "Promoções", "Atacado",
            "Clube SR", "Pedido manual", "Pedidos", "Tarefas", "Catálogo local", "Leituras", "Registro da loja", "Meus pedidos", "Ajustes"}) assertNotNull(work, find(work));
        shot("visual-a-2-inicio", false);
        shot("visual-a-2b-inicio-fim", true);
        tap("Pedido manual");
        assertNotNull(find("Fechar pedido manual"));
        assertNotNull(find("Enviar solicitação"));
        shot("visual-a-2c-pedido-manual", false);
        tap("Fechar pedido manual");
        assertNull(find("Enviar solicitação"));
    }

    @Test public void aWaitingOrderBlocksAnother() throws Exception {
        requests.edit().putString("pending", new JSONObject().put("id", "1").put("kind", "promotion").put("items", new JSONArray()).toString()).commit();
        enter("operator", "posters");
        open(MainActivity.class);
        assertNotNull(find("Reenviar solicitação"));
        assertNotNull(find("Descartar tentativa"));
        View work = find("Promoções");
        tools.runOnMainSync(() -> assertFalse(((View) work.getParent()).isEnabled()));
        shot("visual-a-3b-inicio-pendente", false);
    }

    @Test public void homeWithTheLeast() throws Exception {
        enter("operator");
        open(MainActivity.class);
        for (String hidden : new String[] {"Criar encarte completo", "Encartes prontos", "Oferta relâmpago", "Montar promoção", "Promoções", "Atacado", "Clube SR", "Pedido manual", "Registro da loja"}) assertNull(hidden, find(hidden));
        for (String shown : new String[] {"Escanear produto", "Tarefas", "Catálogo local", "Leituras", "Meus pedidos"}) assertNotNull(shown, find(shown));
        shot("visual-a-3-inicio-minimo", false);
    }

    @Test public void settings() throws Exception {
        enter("manager", "posters");
        open(SettingsActivity.class);
        for (String option : new String[] {"Conexão com a loja", "Diagnóstico de conexão", "Atalho favorito", "Som do leitor", "Central de atualizações", "Exportar dados locais", "Sair da conta"}) assertNotNull(option, find(option));
        shot("visual-a-4-ajustes", false);
        tap("Som do leitor");
        assertTrue(requests.getBoolean("scan_beep", false));
        assertNotNull(find("Ligado"));
        shot("visual-a-4b-ajustes-fim", true);
    }

    @Test public void orders() throws Exception {
        enter("operator", "posters");
        String[] states = {"sent", "rejected", "delivered"};
        for (int i = 0; i < states.length; i++) ReceiptStore.record(requests, "", new JSONObject().put("id", UUID.randomUUID().toString())
            .put("kind", "promotion").put("name", "Café torrado 500 g").put("unit", "UN").put("price", "12,90"), states[i]);
        open(HistoryActivity.class);
        Thread.sleep(1500);
        assertNotNull(find("Meus pedidos"));
        shot("visual-a-5-pedidos", false);
    }

    @Test public void catalog() throws Exception {
        JSONArray items = new JSONArray();
        String[] names = {"Alho nacional", "Banana prata", "Café torrado e moído tradicional 500 g", "Tomate"};
        for (int i = 0; i < names.length; i++) items.put(new JSONObject().put("id", "p" + i).put("name", names[i]).put("code", "789000" + i).put("unit", i == 2 ? "UN" : "KG")
            .put("price", "12.90").put("secondary_price", i == 2 ? "10.90" : ""));
        JSONObject saved = new JSONObject().put("campaigns", new JSONArray().put(new JSONObject().put("id", "c1").put("name", "Terça Verde").put("validity", "Válido em 05/01").put("items", items)));
        requests.edit().putString("cache_v2_" + UUID.nameUUIDFromBytes(CONNECTION.getBytes(StandardCharsets.UTF_8)) + "_promotion", saved.toString()).commit();
        enter("operator", "posters");
        open(CatalogActivity.class);
        assertNotNull(find("Promoções ativas"));
        shot("visual-a-6-catalogo", false);
        tap("Terça Verde");
        assertNotNull(find("Banana prata"));
        assertNotNull(find("Solicitar cartazes"));
        shot("visual-a-6b-catalogo-produtos", false);
    }

    @Test public void updatesAndTheRest() throws Exception {
        enter("owner", "log");
        open(UpdateActivity.class);
        assertNotNull(find("Central de atualizações"));
        assertNotNull(find("Baixar somente por Wi-Fi"));
        shot("visual-a-7-atualizacoes", false);
        open(OperationsActivity.class);
        assertNotNull(find("Tarefas da loja"));
        shot("visual-a-8-tarefas", false);
        open(LogActivity.class);
        for (int i = 0; i < 25 && find("Tentar de novo") == null; i++) Thread.sleep(200);
        assertNotNull(find("Tentar de novo"));
        shot("visual-a-9-registro", false);
    }
}
