package br.com.srstudio.solicitacoes;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.net.Uri;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CheckBox;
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
import java.util.List;

/** A planilha chega por Compartilhar, e a pessoa escolhe o encarte, os individuais, os destaques e as categorias. */
@RunWith(AndroidJUnit4.class)
public final class StudioDeviceTest {
    private final Instrumentation tools = InstrumentationRegistry.getInstrumentation();
    private final Context context = tools.getTargetContext();
    private StudioActivity screen;

    private static JSONObject flyer(String id, String name, String group, String tag) throws Exception { return new JSONObject().put("id", id).put("name", name).put("group", group).put("tag", tag); }

    @Before public void enter() throws Exception {
        JSONObject login = new JSONObject().put("token", new String(new char[43]).replace('\0', 'a')).put("display_name", "Ana").put("username", "ana").put("role", "manager")
            .put("permissions", new JSONObject().put("flyers_make", true).put("approve", true));
        MobileSession.save(context, login, "");
        screen = (StudioActivity) tools.startActivitySync(new Intent(context, StudioActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        JSONObject options = new JSONObject().put("flyer_choices", 1).put("cities", new JSONArray()).put("models", new JSONArray()).put("campaigns", new JSONArray()
            .put(flyer("terca-verde", "Terça Verde", "Terça Verde", "Novo")).put(flyer("ofertas-hortifruti", "Ofertas do Hortifruti", "Terça Verde", "Novo"))
            .put(flyer("quinta-file", "Quinta Filé", "Quinta Filé", "Novo")).put(flyer("encarte-do-futuro", "Encarte que o aplicativo não conhece", "Quinta Filé", "")));
        tools.runOnMainSync(() -> screen.options = options);
    }

    @After public void leave() {
        tools.runOnMainSync(screen::finish);
        MobileSession.clearActive(context);
    }

    private void share(List<String[]> rows) throws Exception {
        File folder = new File(context.getCacheDir(), "flash");
        folder.mkdirs();
        File file = new File(folder, "TERCA VERDE.xlsx");
        try (FileOutputStream output = new FileOutputStream(file)) { output.write(ListSheet.write(rows)); }
        Uri uri = FileProvider.getUriForFile(context, context.getPackageName() + ".updates", file);
        tools.runOnMainSync(() -> screen.onNewIntent(new Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, uri)));
        for (int i = 0; i < 50 && find("Criar encarte", false) == null || find("Nome do encarte", false) == null; i++) Thread.sleep(200);
        tools.waitForIdleSync();
    }

    private static List<String[]> rows(boolean priced) {
        List<String[]> rows = new ArrayList<>();
        rows.add(new String[] {"OFERTA TERÇA VERDE 05/01/2027"});
        rows.add(new String[] {"CÓDIGO", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO"});
        String[] names = {"ALHO NACIONAL", "ABÓBORA CABOTIÁ", "BANANA PRATA", "TOMATE", "PITAYA", "COCO VERDE", "KIWI", "MANGA"};
        for (int i = 0; i < names.length; i++) rows.add(new String[] {String.valueOf(i + 1), "KG", names[i], "9.9", !priced || i == 7 ? "" : "4.9"});
        return rows;
    }

    private View view(View at, String words, boolean exact) {
        if (at.getVisibility() != View.VISIBLE) return null;
        if (at instanceof TextView) { String text = ((TextView) at).getText().toString(); if (exact ? text.equals(words) : text.contains(words)) return at; }
        if (at.getContentDescription() != null && at.getContentDescription().toString().trim().equals(words)) return at;
        if (at instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) at).getChildCount(); i++) {
            View found = view(((ViewGroup) at).getChildAt(i), words, exact);
            if (found != null) return found;
        }
        return null;
    }

    private View find(String words, boolean exact) {
        View[] found = new View[1];
        tools.runOnMainSync(() -> found[0] = view(screen.getWindow().getDecorView(), words, exact));
        return found[0];
    }

    private void tap(String words) {
        View found = find(words, false);
        assertNotNull(words, found);
        tools.runOnMainSync(() -> {
            View view = found;
            while (!view.hasOnClickListeners() && !(view instanceof CheckBox) && view.getParent() instanceof View) view = (View) view.getParent();
            view.performClick();
        });
        tools.waitForIdleSync();
    }

    private void shot(String name, int down) throws Exception {
        tools.runOnMainSync(() -> {
            View view = screen.findViewById(android.R.id.content);
            ((ScrollView) ((ViewGroup) view).getChildAt(0)).scrollTo(0, down);
        });
        tools.waitForIdleSync();
        Thread.sleep(700);
        Bitmap bitmap = tools.getUiAutomation().takeScreenshot();
        if (bitmap == null) return;
        try (FileOutputStream output = new FileOutputStream(new File(context.getExternalFilesDir(null), name + ".jpg"))) { assertTrue(bitmap.compress(Bitmap.CompressFormat.JPEG, 85, output)); }
    }

    @Test public void everythingIsChosenBeforeThePcStarts() throws Exception {
        share(rows(true));
        assertNotNull(find("8 produtos", false));
        assertNotNull(find("1 produto está sem preço de promoção", false));
        tap("Descobrir pela planilha");
        assertNotNull(find("Encarte que o aplicativo não conhece", false));
        shot("encarte-1-figuras", 0);
        View name = find("Ofertas do Hortifruti", true);
        android.graphics.Rect seen = new android.graphics.Rect();
        assertTrue("o estilo tem de aparecer inteiro na tela", name.getGlobalVisibleRect(seen) && seen.height() == name.getHeight() && ((View) name.getParent()).getHeight() > 200);
        tap("Terça Verde Novo");
        assertNotNull(find("Terça Verde", true));
        tools.runOnMainSync(() -> screen.showPick(true));
        assertNull("sem preço não aparece", find("MANGA", false));
        tools.runOnMainSync(() -> ((EditText) search(screen.getWindow().getDecorView())).setText("abobora"));
        assertNull(find("TOMATE", false));
        tap("ABÓBORA CABOTIÁ");
        tools.runOnMainSync(() -> ((EditText) search(screen.getWindow().getDecorView())).setText(""));
        tap("PITAYA");
        shot("encarte-2-produtos", 0);
        tap("Usar estes 2");
        assertNotNull(find("2 produtos escolhidos", false));
        tools.runOnMainSync(() -> screen.showPick(false));
        tap("PITAYA");  // passa dos individuais para os destaques: não pode estar nos dois
        tap("Usar este produto");
        tap("Dividir por categoria");
        shot("encarte-3-pronto", 0);
        assertEquals("v1;c1;i=4t;d=7" + SheetRows.mark("PITAYA"), screen.note());
    }

    private static View search(View at) {
        if (at instanceof EditText) return at;
        if (at instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) at).getChildCount(); i++) {
            View found = search(((ViewGroup) at).getChildAt(i));
            if (found != null) return found;
        }
        return null;
    }

    @Test public void aSheetStillWithoutPricesDoesNotGo() throws Exception {
        share(rows(false));
        assertNotNull(find("ainda não tem nenhum preço", false));
        tap("Montar encarte");
        assertNotNull(find("Espere a planilha com os preços", false));
    }
}
