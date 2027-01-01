package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.Switch;

import com.google.zxing.integration.android.IntentIntegrator;
import com.google.zxing.integration.android.IntentResult;

/** Ajustes do aplicativo, em grupos como nas Configurações do PC. */
public final class SettingsActivity extends Activity {
    /** A aba do menu que a pessoa tocou aqui; quem abre é o início. */
    static final String TAB = "tab";
    private SharedPreferences preferences;
    private LinearLayout page, connection, favorite, update;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        preferences = getSharedPreferences("poster_requests", MODE_PRIVATE);
        page = ScreenUi.page(this);
        LinearLayout header = PremiumUi.header(this, "Ajustes", "Conta, conexão e preferências deste aparelho", "settings", PremiumUi.tone("ajustes"), true);
        ScreenUi.frame(this, header, ScreenUi.scroll(page), ScreenUi.menu(this, 4, this::leaveTo));

        LinearLayout group = group("CONTA");
        String level = MobileSession.level();
        ScreenUi.join(group, ScreenUi.line(this, MobileSession.displayName,
            level.isEmpty() ? "Usuário " + MobileSession.username : "Usuário " + MobileSession.username + " · " + level,
            "person", PremiumUi.PRIMARY, null));

        group = group("CONEXÃO COM O PC");
        connection = ScreenUi.line(this, "Conexão com a loja", "…", "monitor", PremiumUi.tone("central"), view -> configureConnection());
        ScreenUi.join(group, connection);
        ScreenUi.join(group, ScreenUi.line(this, "Diagnóstico de conexão", "Testa a consulta ao catálogo, sem enviar pedido", "test",
            PremiumUi.tone("biblioteca"), view -> diagnose()));

        group = group("PREFERÊNCIAS");
        favorite = ScreenUi.line(this, "Atalho favorito", "…", "star", PremiumUi.tone("oferta"), view -> chooseFavorite());
        ScreenUi.join(group, favorite);
        ScreenUi.join(group, soundLine());

        group = group("ATUALIZAÇÕES");
        update = ScreenUi.line(this, "Central de atualizações", "…", "refresh", PremiumUi.tone("inicio"),
            view -> startActivity(new Intent(this, UpdateActivity.class)));
        ScreenUi.join(group, update);

        group = group("BACKUP LOCAL");
        ScreenUi.join(group, ScreenUi.line(this, "Exportar dados locais", "Guardar ou restaurar tarefas, leituras e catálogo local", "save",
            PremiumUi.tone("montador"), view -> startActivity(new Intent(this, OperationsActivity.class).putExtra("mode", "backup").putExtra("query", ""))));

        group = group("SOBRE");
        String version = MobileUpdater.shown(this);
        try { version += " · versão " + MobileUpdater.installed(this).versionName; } catch (Exception ignored) { }
        ScreenUi.join(group, ScreenUi.line(this, "SR Studio Mobile", version, "phone", PremiumUi.tone("ajustes"), null));

        Button leave = PremiumUi.button(this, "Sair da conta", "danger");
        leave.setOnClickListener(view -> new AlertDialog.Builder(this).setTitle("Sair da conta?")
            .setMessage("Para voltar, será preciso digitar o usuário e a senha. O que está guardado neste aparelho continua aqui.")
            .setNegativeButton("Cancelar", null).setPositiveButton("Sair", (d, w) -> signOut()).show());
        ScreenUi.add(page, leave, 24);
    }

    @Override protected void onResume() {
        super.onResume();
        if (page != null) refresh();
    }

    private LinearLayout group(String title) {
        ScreenUi.add(page, PremiumUi.section(this, title), page.getChildCount() == 0 ? 0 : 20);
        LinearLayout group = ScreenUi.group(this);
        ScreenUi.add(page, group, 6);
        return group;
    }

    private void refresh() {
        String shown = StoreConnection.shown(this);
        ScreenUi.detail(connection, shown.isEmpty() ? "Ainda não configurada. Toque para configurar" : shown);
        ScreenUi.detail(favorite, preferences.getBoolean("show_favorite", false)
            ? "Na tela inicial: " + preferences.getString("favorite_name", "Tarefas") : "Nenhum na tela inicial");
        ScreenUi.detail(update, MobileUpdater.shown(this) + " instalada · canal " + ("stable".equals(MobileUpdater.channel(this)) ? "Estável" : "Beta"));
    }

    private LinearLayout soundLine() {
        boolean on = preferences.getBoolean("scan_beep", false);
        LinearLayout line = ScreenUi.line(this, "Som do leitor", on ? "Ligado" : "Desligado", "sound", PremiumUi.tone("scanntech"), view -> { });
        line.removeViewAt(2);  // no lugar da seta entra a chave
        Switch key = new Switch(this);
        key.setChecked(on);
        key.setClickable(false);
        key.setFocusable(false);
        key.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        line.addView(key);
        line.setOnClickListener(view -> {
            key.toggle();
            preferences.edit().putBoolean("scan_beep", key.isChecked()).apply();
            ScreenUi.detail(line, key.isChecked() ? "Ligado" : "Desligado");
        });
        return line;
    }

    private void chooseFavorite() {
        new AlertDialog.Builder(this).setTitle("Atalho na tela inicial").setItems(new String[]{"Nenhum", "Tarefas", "Catálogo local", "Leitor", "Campanhas"}, (x, i) -> {
            String[] keys = {"", "tasks", "products", "scan", "catalog"};
            String[] names = {"", "Tarefas", "Catálogo local", "Leitor", "Campanhas"};
            preferences.edit().putBoolean("show_favorite", i != 0).putString("favorite", keys[i]).putString("favorite_name", names[i]).apply();
            refresh();
        }).show();
    }

    private void diagnose() {
        PosterApi api;
        try { api = new PosterApi(preferences.getString("connection", "")); }
        catch (IllegalArgumentException missing) { tell("Conexão não configurada."); return; }
        new AlertDialog.Builder(this).setTitle("Diagnóstico")
            .setMessage("Conexão configurada: " + (api.cloud() ? "HTTPS" : "rede local") + "\nO teste consulta o catálogo sem enviar pedidos.")
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Testar", (x, i) -> new Thread(() -> {
                String result;
                try { result = api.diagnose(); }
                catch (Exception error) { result = "Não foi possível consultar o catálogo. Confira conexão e permissões."; }
                String message = result;
                runOnUiThread(() -> { if (!isFinishing() && !isDestroyed()) tell(message); });
            }, "sr-diagnostic").start()).show();
    }

    private void tell(String message) {
        new AlertDialog.Builder(this).setMessage(message).setPositiveButton("OK", null).show();
    }

    private void configureConnection() {
        StoreConnection.ask(this, () -> {
            IntentIntegrator scanner = new IntentIntegrator(this);
            scanner.setDesiredBarcodeFormats(java.util.Collections.singletonList("QR_CODE"));
            scanner.setPrompt("Escaneie a conexão SR Studio");
            scanner.setBeepEnabled(preferences.getBoolean("scan_beep", false));
            scanner.setOrientationLocked(false);
            scanner.initiateScan();
        }, this::saveConnection);
    }

    private void saveConnection(String value) {
        boolean waiting = !preferences.getString("pending", "").isEmpty();
        // O rascunho do pedido manual já foi guardado quando o início saiu da frente.
        if (StoreConnection.save(this, value, waiting, () -> { })) enterAgain(); else refresh();
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent result) {
        super.onActivityResult(requestCode, resultCode, result);
        IntentResult scanned = IntentIntegrator.parseActivityResult(requestCode, resultCode, result);
        if (page == null || scanned == null || scanned.getContents() == null) return;
        try { saveConnection(scanned.getContents().trim()); }
        catch (IllegalArgumentException error) { tell(error.getMessage()); }
    }

    private void signOut() {
        try { MobileSession.signOut(this); }
        catch (Exception error) { tell("Não foi possível registrar a saída. Tente novamente."); return; }
        enterAgain();
    }

    /** Fecha também o início, que ficou embaixo desta tela. */
    private void enterAgain() {
        startActivity(new Intent(this, LoginActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK));
        finish();
    }

    private void leaveTo(int tab) {
        if (tab == 4) { ScreenUi.scroll(page).smoothScrollTo(0, 0); return; }
        setResult(RESULT_OK, new Intent().putExtra(TAB, tab));
        finish();
    }
}
