package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import com.google.zxing.integration.android.IntentIntegrator;
import com.google.zxing.integration.android.IntentResult;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public final class MainActivity extends Activity {
    private static final int CATALOG_REQUEST = 101, SETTINGS = 103;
    private static final String[] KINDS = {"promotion", "club", "wholesale"};
    private static final int TEXT = InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES;
    private static final int DECIMAL = InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL;

    private final Map<String, Field> fields = new LinkedHashMap<>();
    private SharedPreferences preferences;
    private LinearLayout form;
    private Spinner kind;
    private Spinner unit;
    private LinearLayout page;
    private TextView connectionStatus, connectionPill;
    private TextView feedback;
    private Button connectionButton;
    private View scanButton;
    private final Map<String, View> works = new HashMap<>();
    private LinearLayout favorite, receiptSummary;
    private String scanMode = "product";
    private Button submit;
    private Button discard;
    private Button draftButton, previewButton;
    private static final int SCAN_HISTORY=102;
    private JSONObject pending;
    private boolean sending;
    private boolean manual;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!MobileSession.restore(this)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        preferences = getSharedPreferences("poster_requests", MODE_PRIVATE);
        pending = readJson(preferences.getString("pending", ""));
        manual = pending != null ? !pending.has("items") : state != null ? state.getBoolean("manual") : preferences.getBoolean("manual_draft_open",false);
        if (state != null) scanMode = state.getString("scan_mode", "product");
        buildView();
        if (state == null) MobileUpdater.checkOnLaunch(this);
        boolean resumingCatalog = state == null && pending == null && preferences.getBoolean("catalog_resume", false)
            && MobileSession.username.equals(preferences.getString("catalog_resume_user", ""))
            && MobileSession.connection.equals(preferences.getString("catalog_resume_connection", ""));
        if (resumingCatalog) {
            Intent resume = new Intent(this, CatalogActivity.class);
            resume.putExtra("wholesale", preferences.getBoolean("catalog_resume_wholesale", false));
            resume.putExtra("club_only", preferences.getBoolean("catalog_resume_club", false));
            startActivityForResult(resume, CATALOG_REQUEST);
        }
        if (!resumingCatalog) validateSession();
        JSONObject draft = pending != null && !pending.has("items")
            ? pending : readJson(state == null ? preferences.getString("manual_draft","") : state.getString("draft"));
        if (draft != null) {
            restore(draft);
        } else {
            fields.get("requester").input.setText(MobileSession.displayName);
        }
        if (pending != null) {
            showMessage("Pedido aguardando confirmação. Reenvie para obter o protocolo do PC.", false);
        }
        fields.get("requester").input.setText(MobileSession.displayName);
        fields.get("requester").input.setEnabled(false);
        updateKind();
        updateState();
    }

    /** Uma função do início: o grupo, o nome, a cor da área e a permissão que a mostra ("" é para todos). */
    private static final class Work {
        final String group, title, detail, kind, tone, permission;
        final Runnable open;

        Work(String group, String title, String detail, String kind, String tone, String permission, Runnable open) {
            this.group = group;
            this.title = title;
            this.detail = detail;
            this.kind = kind;
            this.tone = tone;
            this.permission = permission;
            this.open = open;
        }
    }

    /** Tudo que o início abre, na ordem da tela. Com explicação vira linha; sem explicação, quadradinho. */
    private List<Work> works() {
        return Arrays.asList(
            new Work("ENCARTES", "Criar encarte completo", "Mande a planilha ou uma foto e o PC monta", "flyer", "encartes", "flyers_make", () -> open(StudioActivity.class)),
            new Work("ENCARTES", "Encartes prontos", "Ver e compartilhar", "share", "biblioteca", "flyers_view", () -> open(FlyersActivity.class)),
            new Work("ENCARTES", "Oferta relâmpago", "Arte e vídeo na hora, pelo celular", "flash", "oferta", "flyers_view", () -> open(FlashOfferActivity.class)),
            new Work("PROMOÇÃO", "Montar promoção", "Da foto do caderno à planilha", "orders", "montador", "flyers_make", () -> open(ListsActivity.class)),
            new Work("CARTAZES", "Promoções", "", "tag", "promocoes", "posters", () -> openCatalog(false)),
            new Work("CARTAZES", "Atacado", "", "box", "atacado", "posters", () -> openCatalog(true)),
            new Work("CARTAZES", "Clube SR", "", "star", "clube", "posters", () -> openCatalog(false, true, "")),
            new Work("CARTAZES", "Pedido manual", "", "orders", "manual", "posters", this::toggleManual),
            new Work("LOJA", "Catálogo", "", "book", "inicio", "posters", () -> chooseCatalog("")),
            new Work("LOJA", "Pedidos", "", "history", "central", "", this::openHistory),
            new Work("LOJA", "Tarefas", "", "tasks", "verduras", "", () -> local("tasks", "")),
            new Work("LOJA", "Catálogo local", "", "books", "biblioteca", "", () -> local("products", "")),
            new Work("LOJA", "Leituras", "", "scan", "scanntech", "", () -> startActivityForResult(new Intent(this, OperationsActivity.class).putExtra("mode", "scans"), SCAN_HISTORY)),
            new Work("LOJA", "Registro da loja", "", "person", "ajustes", "log", () -> open(LogActivity.class)));
    }

    private void open(Class<?> screen) { startActivity(new Intent(this, screen)); }

    private void toggleManual() {
        manual = !manual;
        updateState();
        if (manual) showForm();
    }

    private void showForm() {
        form.post(() -> form.requestRectangleOnScreen(new android.graphics.Rect(0, 0, form.getWidth(), dp(200)), false));
    }

    private void buildView() {
        page = ScreenUi.page(this);
        ScreenUi.frame(this, header(), ScreenUi.scroll(page), ScreenUi.menu(this, 0, this::tab));
        addConnection();

        scanButton = scanButton();
        add(page, scanButton, 12);
        favorite = column();
        page.addView(favorite);
        drawFavorite();
        buildForm();
        addWorks();

        receiptSummary = ScreenUi.row(this, "Meus pedidos", "…", "history", PremiumUi.tone("central"), v -> openHistory());
        add(page, PremiumUi.section(this, "HISTÓRICO"), 20);
        add(page, receiptSummary, 6);
        page.setFocusableInTouchMode(true);
        page.requestFocus();
    }

    private View header() {
        LinearLayout top = new LinearLayout(this);
        top.setGravity(android.view.Gravity.CENTER_VERTICAL);
        top.setBackgroundColor(PremiumUi.NAVY);
        top.setPadding(dp(16), dp(10), dp(12), dp(12));
        top.addView(ScreenUi.logo(this, 46));
        LinearLayout names = column();
        names.setPadding(dp(12), 0, dp(8), 0);
        names.addView(ScreenUi.poster(this, "SR STUDIO", 21, PremiumUi.NAVY_TEXT));
        String level = MobileSession.level();
        names.addView(label(level.isEmpty() ? MobileSession.displayName : MobileSession.displayName + " · " + level, 14, PremiumUi.NAVY_SOFT, false));
        top.addView(names, new LinearLayout.LayoutParams(0, -2, 1));
        TextView version = label(MobileUpdater.shown(this), 13, PremiumUi.NAVY_TEXT, true);
        version.setGravity(android.view.Gravity.CENTER);
        version.setMinHeight(dp(48));
        version.setMinWidth(dp(48));
        version.setPadding(dp(12), 0, dp(12), 0);
        version.setBackground(PremiumUi.touch(this, PremiumUi.NAVY_ACTIVE, 12));
        version.setContentDescription(MobileUpdater.shown(this) + ". Abrir atualizações");
        ScreenUi.asButton(version);
        version.setOnClickListener(v -> open(UpdateActivity.class));
        top.addView(version);
        return top;
    }

    private void addConnection() {
        LinearLayout card = new LinearLayout(this);
        card.setGravity(android.view.Gravity.CENTER_VERTICAL);
        card.setPadding(dp(14), dp(10), dp(10), dp(10));
        card.setBackground(PremiumUi.card(this, PremiumUi.PANEL, 16));
        card.addView(ScreenUi.badge(this, "monitor", PremiumUi.tone("central"), 36));
        LinearLayout words = column();
        words.setPadding(dp(12), 0, dp(8), 0);
        connectionPill = ScreenUi.pill(this, "", PremiumUi.OK, PremiumUi.OK_SOFT);
        words.addView(connectionPill, new LinearLayout.LayoutParams(-2, -2));
        connectionStatus = label("", 13, PremiumUi.MUTED, false);
        add(words, connectionStatus, 4);
        card.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        connectionButton = PremiumUi.button(this, "", "");
        connectionButton.setMinWidth(0);
        connectionButton.setMinimumWidth(0);
        connectionButton.setPadding(dp(14), dp(8), dp(14), dp(8));
        connectionButton.setOnClickListener(view -> configureConnection());
        card.addView(connectionButton, new LinearLayout.LayoutParams(-2, -2));
        page.addView(card, new LinearLayout.LayoutParams(-1, -2));
    }

    /** A ação principal do aparelho na loja: ocupa a largura toda. */
    private View scanButton() {
        LinearLayout button = new LinearLayout(this);
        button.setGravity(android.view.Gravity.CENTER_VERTICAL);
        button.setMinimumHeight(dp(76));
        button.setPadding(dp(18), dp(14), dp(18), dp(14));
        button.setBackground(PremiumUi.touch(this, PremiumUi.PRIMARY, 16));
        android.widget.ImageView icon = new android.widget.ImageView(this);
        icon.setImageDrawable(new PremiumUi.LineIcon("scan", PremiumUi.ON_PRIMARY));
        button.addView(icon, new LinearLayout.LayoutParams(dp(36), dp(36)));
        LinearLayout words = column();
        words.setPadding(dp(16), 0, 0, 0);
        words.addView(label("Escanear produto", 19, PremiumUi.ON_PRIMARY, true));
        words.addView(label("Aponte para o código de barras", 14, PremiumUi.ON_PRIMARY, false));
        button.addView(words, new LinearLayout.LayoutParams(0, -2, 1));
        button.setContentDescription("Escanear produto");
        ScreenUi.asButton(button);
        button.setOnClickListener(v -> scan("product"));
        return button;
    }

    private void drawFavorite() {
        favorite.removeAllViews();
        if (!preferences.getBoolean("show_favorite", false)) return;
        add(favorite, ScreenUi.row(this, "Favorito · " + preferences.getString("favorite_name", "Tarefas"), "", "star", PremiumUi.tone("oferta"), v -> {
            String f = preferences.getString("favorite", "tasks");
            if ("scan".equals(f)) scan("product");
            else if ("catalog".equals(f)) chooseCatalog("");
            else local(f, "");
        }), 10);
    }

    private void addWorks() {
        String group = "";
        LinearLayout pair = null;
        for (Work work : works()) {
            if (!work.permission.isEmpty() && !MobileSession.can(work.permission)) continue;
            boolean first = !work.group.equals(group);
            if (first) {
                group = work.group;
                pair = null;
                add(page, PremiumUi.section(this, group), 20);
            }
            View view;
            if (!work.detail.isEmpty()) {
                view = ScreenUi.row(this, work.title, work.detail, work.kind, PremiumUi.tone(work.tone), v -> work.open.run());
                add(page, view, first ? 6 : 8);
            } else {
                view = tile(work);
                LinearLayout.LayoutParams half = new LinearLayout.LayoutParams(0, -1, 1);
                if (pair == null) {
                    pair = new LinearLayout(this);
                    pair.setBaselineAligned(false);
                    add(page, pair, first ? 6 : 8);
                    pair.addView(view, half);
                } else {
                    half.setMarginStart(dp(8));
                    pair.addView(view, half);
                    pair = null;
                }
            }
            works.put(work.title, view);
        }
    }

    private View tile(Work work) {
        LinearLayout tile = column();
        tile.setMinimumHeight(dp(88));
        tile.setPadding(dp(14), dp(12), dp(12), dp(12));
        tile.setBackground(PremiumUi.touch(this, PremiumUi.PANEL, 16));
        tile.addView(ScreenUi.badge(this, work.kind, PremiumUi.tone(work.tone), 38));
        TextView name = label(work.title, 15, PremiumUi.TEXT, true);
        add(tile, name, 8);
        tile.setTag(name);
        ScreenUi.asButton(tile);
        tile.setOnClickListener(v -> work.open.run());
        return tile;
    }

    private void buildForm() {
        form = ScreenUi.card(this);
        add(page, form, 12);
        form.addView(label("Pedido manual", 18, PremiumUi.TEXT, true));
        form.addView(label("Preencha e mande para o PC imprimir.", 14, PremiumUi.MUTED, false));
        kind = selection("Tipo de cartaz", new String[]{"Promoção", "Clube Exclusivo", "Atacado"});
        field("requester", "Seu nome", "", TEXT, 60);
        field("name", "Produto", "Ex. Café torrado 500 g", TEXT, 120);
        field("code", "Código do produto (opcional)", "", InputType.TYPE_CLASS_TEXT, 30);
        unit = selection("Unidade", new String[]{"UN", "KG"});
        field("price", "Preço promocional (R$)", "0,00", DECIMAL, 10);
        field("secondary_price", "Preço Clube (opcional)", "0,00", DECIMAL, 10);
        field("quantity", "Quantidade mínima", "", DECIMAL, 6);
        field("campaign", "Campanha (opcional)", "", TEXT, 60);
        field("validity", "Validade (opcional)", "", TEXT, 60);
        field("limit", "Limite por CPF (opcional)", "", TEXT, 30);
        kind.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                updateKind();
            }

            @Override public void onNothingSelected(AdapterView<?> parent) {}
        });

        feedback = ScreenUi.notice(this);
        feedback.setTextIsSelectable(true);
        add(page, feedback, 12);
        submit = PremiumUi.button(this, "Enviar solicitação", "main");
        submit.setOnClickListener(view -> submit());
        add(page, submit, 10);
        previewButton = PremiumUi.button(this, "Prévia do cartaz", "");
        previewButton.setOnClickListener(v -> preview());
        add(page, previewButton, 8);
        draftButton = PremiumUi.button(this, "Salvar rascunho offline", "");
        draftButton.setOnClickListener(v -> {
            persistDraft();
            showMessage("Rascunho salvo neste aparelho. Envie quando a conexão estiver disponível.", false);
        });
        add(page, draftButton, 8);
        discard = PremiumUi.button(this, "Descartar tentativa", "danger");
        discard.setOnClickListener(view -> new AlertDialog.Builder(this)
            .setTitle("Descartar tentativa?")
            .setMessage("Se o PC já recebeu o pedido, ele continuará na fila. Confira com o operador antes de criar outro.")
            .setPositiveButton("Descartar", (dialog, action) -> {
                clearPending();
                showMessage("", false);
                updateState();
            })
            .setNegativeButton("Voltar", null)
            .show());
        add(page, discard, 8);
    }

    /** As abas do menu de baixo, tocadas aqui ou nos ajustes. */
    private void tab(int index) {
        if (index == 0) ScreenUi.scroll(page).smoothScrollTo(0, 0);
        else if (index == 1) { if (MobileSession.can("posters")) chooseCatalog(""); else showMessage("Seu acesso não inclui os cartazes.", true); }
        else if (index == 2) scan("product");
        else if (index == 3) openHistory();
        else startActivityForResult(new Intent(this, SettingsActivity.class), SETTINGS);
    }

    @Override protected void onResume() {
        super.onResume();
        if (favorite != null) drawFavorite();  // o atalho pode ter mudado nos ajustes
    }

    private void openHistory() {
        startActivity(new Intent(this, HistoryActivity.class));
    }

    private void chooseCatalog(String query) {
        if (pending != null) {
            showMessage("Resolva a solicitação pendente antes de iniciar outra.", true);
            return;
        }
        new AlertDialog.Builder(this).setTitle("Consultar produto")
            .setItems(new String[]{"Promoções", "Atacado", "Clube SR"}, (d, which) ->
                openCatalog(which == 1, which == 2, query)).show();
    }

    private void scan(String mode) {
        if (pending != null && "product".equals(mode)) return;
        scanMode = mode;
        IntentIntegrator scanner = new IntentIntegrator(this);
        scanner.setDesiredBarcodeFormats("connection".equals(mode)
            ? java.util.Collections.singletonList("QR_CODE") : IntentIntegrator.ALL_CODE_TYPES);
        scanner.setPrompt("connection".equals(mode) ? "Escaneie a conexão SR Studio" : "Escaneie o código do produto");
        scanner.setBeepEnabled(preferences.getBoolean("scan_beep",false));
        scanner.setOrientationLocked(false);
        scanner.initiateScan();
    }

    private void openCatalog(boolean wholesale) {
        openCatalog(wholesale, false, "");
    }

    private void openCatalog(boolean wholesale, boolean club, String query) {
        if (pending != null) return;
        try {
            new PosterApi(preferences.getString("connection", ""));
        } catch (IllegalArgumentException error) {
            configureConnection();
            return;
        }
        Intent intent = new Intent(this, CatalogActivity.class).putExtra("wholesale", wholesale).putExtra("club_only", club).putExtra("initial_search", query);
        startActivityForResult(intent, CATALOG_REQUEST);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent result) {
        super.onActivityResult(requestCode, resultCode, result);
        if (form == null) return;
        if (requestCode == SETTINGS) {
            if (resultCode == RESULT_OK && result != null) tab(result.getIntExtra(SettingsActivity.TAB, 0));
            return;
        }
        IntentResult scanned = IntentIntegrator.parseActivityResult(requestCode, resultCode, result);
        if (scanned != null) {
            String value = scanned.getContents();
            if (value != null) {
                if ("connection".equals(scanMode)) {
                    try { saveConnection(value.trim()); } catch (IllegalArgumentException e) { showMessage(e.getMessage(), true); }
                } else { OperationsActivity.recordScan(this,value); getWindow().getDecorView().performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS); scanActions(value); }
            }
            return;
        }
        if(requestCode==SCAN_HISTORY && resultCode==RESULT_OK && result!=null){String code=result.getStringExtra("scan_code");if(code!=null)scanActions(code);return;}
        if (requestCode == CATALOG_REQUEST && resultCode == RESULT_OK && result != null && pending == null) {
            pending = readJson(result.getStringExtra("order"));
            if (pending != null) {
                manual = false;
                updateState();
                submit();
            }
        }
    }

    private void saveConnection(String value) {
        if (StoreConnection.save(this, value, pending != null, this::persistDraft)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        updateState();
    }

    private void local(String mode,String query){startActivity(new Intent(this,OperationsActivity.class).putExtra("mode",mode).putExtra("query",query));}

    private void scanActions(String code){
        new AlertDialog.Builder(this).setTitle(code).setItems(new String[]{"Consultar campanhas do PC","Consultar catálogo local","Ler próximo código","Preencher código no pedido manual"},(d,w)->{
            if(w==0)chooseCatalog(code);else if(w==1)local("products",code);else if(w==2)scan("product");else if(pending==null){manual=true;fields.get("code").input.setText(code);updateState();showForm();}
        }).show();
    }
    private void persistDraft(){
        if(pending==null&&manual&&form!=null)preferences.edit().putString("manual_draft",values(true).toString()).putBoolean("manual_draft_open",true).apply();
    }
    @Override protected void onPause(){persistDraft();super.onPause();}
    private void preview(){
        if(!required("name")||!required("price")||!price("price")||!price("secondary_price"))return;
        LinearLayout card=column();card.setPadding(dp(20),dp(18),dp(20),dp(20));card.setBackgroundColor(Color.WHITE);
        TextView title=label(kind.getSelectedItem().toString().toUpperCase(java.util.Locale.ROOT),20,Color.WHITE,true);title.setGravity(android.view.Gravity.CENTER);title.setPadding(dp(8),dp(8),dp(8),dp(8));title.setBackgroundColor(new int[]{PremiumUi.DANGER,PremiumUi.tone("clube"),PremiumUi.tone("atacado")}[kind.getSelectedItemPosition()]);card.addView(title);
        TextView product=label(fields.get("name").input.getText().toString(),24,Color.BLACK,true);product.setGravity(android.view.Gravity.CENTER);add(card,product,14);
        TextView price=label("R$ "+fields.get("price").input.getText(),36,0xffa52222,true);price.setGravity(android.view.Gravity.CENTER);add(card,price,12);
        String secondary=fields.get("secondary_price").input.getText().toString();
        if(!secondary.isEmpty()&&kind.getSelectedItemPosition()!=1){TextView extra=label((kind.getSelectedItemPosition()==2?"Atacado R$ ":"Clube R$ ")+secondary,22,Color.BLACK,true);extra.setGravity(android.view.Gravity.CENTER);add(card,extra,6);}
        add(card,label("Prévia ilustrativa · arte final gerada no PC",12,0xff555555,false),16);
        ScrollView sheet=new ScrollView(this);sheet.addView(card);
        new AlertDialog.Builder(this).setTitle("Conferir cartaz").setView(sheet).setPositiveButton("Fechar",null).show();
    }
    private void validateSession() {
        if (MobileSession.token.isEmpty()) return;
        String token = MobileSession.token;
        String connection = preferences.getString("connection", "");
        new Thread(() -> {
            try {
                JSONObject account = new PosterApi(connection).session();
                runOnUiThread(() -> {
                    if (!token.equals(MobileSession.token) || isFinishing() || isDestroyed()) return;
                    if (account == null) {
                        MobileSession.clearActive(this);
                        startActivity(new Intent(this, LoginActivity.class));
                        finish();
                    } else if (MobileSession.refresh(this, account)) {
                        persistDraft();
                        recreate();  // o nível mudou no PC: a tela mostra só o que vale agora
                    }
                });
            } catch (Exception ignored) { /* Keep local session while offline. */ }
        }, "sr-mobile-session-check").start();
    }

    private void configureConnection() {
        StoreConnection.ask(this, () -> scan("connection"), this::saveConnection);
    }

    private void submit() {
        if (sending) {
            return;
        }
        PosterApi api;
        try {
            api = new PosterApi(preferences.getString("connection", ""));
        } catch (IllegalArgumentException error) {
            configureConnection();
            return;
        }
        if (pending == null) {
            if (!required("requester") || !required("name") || !required("price")) {
                return;
            }
            if (kind.getSelectedItemPosition() == 2 && (!required("secondary_price") || !required("quantity"))) {
                return;
            }
            if (!price("price") || !price("secondary_price")) return;
            persistDraft();
            pending = values(false);
            put(pending, "id", UUID.randomUUID().toString());
        }
        JSONObject order = pending;
        if (!preferences.edit().putString("pending", order.toString())
            .putString("pending_destination", api.destination())
            .putString("requester", order.optString("requester")).commit()) {
            showMessage("Não foi possível salvar a tentativa no celular. Tente novamente.", true);
            return;
        }
        sending = true;
        showMessage(api.cloud() ? "Enviando à fila HTTPS…" : "Enviando ao PC…", false);
        updateState();
        new Thread(() -> {
            PosterApi.Result result;
            try {
                result = api.submit(order);
            } catch (Exception error) {
                String message = api.cloud()
                    ? "Sem confirmação da fila HTTPS. Confira a internet e reenvie o mesmo pedido."
                    : "Sem confirmação do PC. Confira o Wi-Fi e o recebimento no SR Studio. Você pode reenviar o mesmo pedido.";
                result = new PosterApi.Result(false, false, message);
            }
            PosterApi.Result response = result;
            if (response.received) ReceiptStore.record(preferences, api.destination(), order, response.message);
            if ((response.received || response.correctForm)
                && order.toString().equals(preferences.getString("pending", ""))) {
                preferences.edit().remove("pending").remove("pending_destination").apply();
            }
            runOnUiThread(() -> complete(order, response, api.cloud()));
        }, "sr-poster-submit").start();
    }

    private void complete(JSONObject order, PosterApi.Result response, boolean cloud) {
        if (isDestroyed() || isFinishing()) {
            return;
        }
        sending = false;
        if (response.received) {
            pending = null;
            if(!order.has("items")) {preferences.edit().remove("manual_draft").remove("manual_draft_open").apply();manual=false;}
            for (Map.Entry<String, Field> entry : fields.entrySet()) {
                if (!"requester".equals(entry.getKey())) {
                    entry.getValue().input.setText("");
                }
            }
            String status = switch (response.message) {
                case "approved" -> "Pedido recebido e aprovado.";
                case "rejected" -> "Pedido recebido e recusado.";
                case "sent" -> "Pedido recebido e enviado à impressão.";
                case "printing" -> "Pedido recebido. Envio à impressão em andamento.";
                case "delivered" -> "Pedido entregue ao PC. A aprovação é feita no SR Studio.";
                default -> cloud
                    ? "Pedido salvo na fila. O PC vai buscar o pedido quando estiver conectado."
                    : "Pedido recebido. Aguardando aprovação no PC.";
            };
            showMessage(status + "\nProtocolo " + order.optString("id"), false);
        } else {
            if (response.correctForm) {
                pending = null;
            }
            showMessage(response.message, true);
        }
        updateState();
    }

    private void clearPending() {
        pending = null;
        preferences.edit().remove("pending").remove("pending_destination").apply();
    }

    private void updateState() {
        String shown = StoreConnection.shown(this);
        boolean linked = !shown.isEmpty();
        connectionPill.setText(linked ? "PC configurado" : "Falta configurar o PC");
        connectionPill.setTextColor(linked ? PremiumUi.OK : PremiumUi.WARN);
        connectionPill.setBackground(PremiumUi.card(this, linked ? PremiumUi.OK_SOFT : PremiumUi.WARN_SOFT, 9));
        connectionStatus.setText(linked ? shown : "Sem a conexão, os pedidos não chegam ao PC.");
        connectionButton.setText(linked ? "Alterar" : "Configurar");
        connectionButton.setContentDescription(linked ? "Alterar conexão" : "Configurar conexão");
        int receipts = ReceiptStore.count(preferences);
        ScreenUi.detail(receiptSummary, receipts == 1 ? "1 protocolo neste aparelho" : receipts + " protocolos neste aparelho");
        ScreenUi.enable(connectionButton, !sending);
        ScreenUi.enable(scanButton, pending == null);
        // Com um pedido sem resposta, não se começa outro.
        for (String name : new String[]{"Promoções", "Atacado", "Clube SR", "Pedido manual"}) {
            if (works.containsKey(name)) ScreenUi.enable(works.get(name), pending == null);
        }
        if (works.containsKey("Pedido manual")) ((TextView) works.get("Pedido manual").getTag()).setText(manual ? "Fechar pedido manual" : "Pedido manual");
        form.setVisibility(manual ? View.VISIBLE : View.GONE);
        draftButton.setVisibility(manual&&pending==null?View.VISIBLE:View.GONE);
        previewButton.setVisibility(manual?View.VISIBLE:View.GONE);
        submit.setVisibility(manual || pending != null ? View.VISIBLE : View.GONE);
        ScreenUi.enable(submit, !sending);
        submit.setText(sending ? "Enviando…" : pending == null ? "Enviar solicitação" : "Reenviar solicitação");
        discard.setVisibility(!sending && pending != null ? View.VISIBLE : View.GONE);
        kind.setEnabled(pending == null);
        unit.setEnabled(pending == null);
        for (Field field : fields.values()) {
            field.input.setEnabled(pending == null);
        }
    }

    private void updateKind() {
        int type = kind.getSelectedItemPosition();
        boolean wholesale = type == 2;
        fields.get("price").label.setText(wholesale ? "Preço de varejo (R$)" : type == 1 ? "Preço Clube (R$)" : "Preço promocional (R$)");
        fields.get("secondary_price").label.setText(wholesale ? "Preço de atacado (R$)" : "Preço Clube (R$, opcional)");
        fields.get("secondary_price").box.setVisibility(type == 1 ? View.GONE : View.VISIBLE);
        fields.get("quantity").box.setVisibility(wholesale ? View.VISIBLE : View.GONE);
        for (String key : new String[]{"campaign", "validity", "limit"}) {
            fields.get(key).box.setVisibility(wholesale ? View.GONE : View.VISIBLE);
        }
    }

    private boolean required(String key) {
        EditText input = fields.get(key).input;
        if (!input.getText().toString().trim().isEmpty()) {
            return true;
        }
        input.setError("Preencha este campo.");
        input.requestFocus();
        return false;
    }

    /** Preço que não dá para entender não vai para a fila; o que dá segue sem "R$" nem ponto de milhar. */
    private boolean price(String key) {
        Field field = fields.get(key);
        String typed = field.input.getText().toString().trim();
        if (field.box.getVisibility() != View.VISIBLE || typed.isEmpty()) return true;
        String plain = FlashOffer.plainPrice(typed);
        if (plain.isEmpty()) {
            field.input.setError("Digite o preço assim: 12,90");
            field.input.requestFocus();
            return false;
        }
        if (!plain.equals(typed)) field.input.setText(plain);
        return true;
    }

    private void showMessage(String message, boolean error) {
        if (error) ScreenUi.say(feedback, message, PremiumUi.DANGER, PremiumUi.DANGER_SOFT);
        else if (pending != null) ScreenUi.say(feedback, message, PremiumUi.PRIMARY, PremiumUi.PRIMARY_SOFT);
        else ScreenUi.say(feedback, message, PremiumUi.OK, PremiumUi.OK_SOFT);
        if (!message.isEmpty()) {
            feedback.post(() -> feedback.requestRectangleOnScreen(new android.graphics.Rect(
                0, 0, feedback.getWidth(), feedback.getHeight()), false));
        }
    }

    private JSONObject values(boolean includeHidden) {
        JSONObject data = new JSONObject();
        put(data, "kind", KINDS[kind.getSelectedItemPosition()]);
        put(data, "unit", unit.getSelectedItem().toString());
        for (Map.Entry<String, Field> entry : fields.entrySet()) {
            Field field = entry.getValue();
            if (includeHidden || field.box.getVisibility() == View.VISIBLE) {
                put(data, entry.getKey(), field.input.getText().toString().trim());
            }
        }
        return data;
    }

    private void restore(JSONObject draft) {
        for (int index = 0; index < KINDS.length; index++) {
            if (KINDS[index].equals(draft.optString("kind"))) {
                kind.setSelection(index);
            }
        }
        unit.setSelection("KG".equals(draft.optString("unit")) ? 1 : 0);
        for (Map.Entry<String, Field> entry : fields.entrySet()) {
            entry.getValue().input.setText(draft.optString(entry.getKey()));
        }
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("scan_mode", scanMode);
        state.putBoolean("manual", manual);
        state.putString("draft", values(true).toString());
    }

    private Spinner selection(String title, String[] options) {
        Spinner input = new Spinner(this);
        input.setId(View.generateViewId());
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, options);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        input.setAdapter(adapter);
        TextView label = label(title, 14, PremiumUi.TEXT, true);
        label.setLabelFor(input.getId());
        add(form, label, 14);
        add(form, ScreenUi.spinner(input), 6);
        return input;
    }

    private void field(String key, String title, String hint, int type, int size) {
        LinearLayout box = column();
        TextView label = label(title, 14, PremiumUi.TEXT, true);
        EditText input = new EditText(this);
        input.setId(View.generateViewId());
        input.setSingleLine(true);
        input.setInputType(type);
        if (type == DECIMAL) PremiumUi.decimal(input);
        input.setTextSize(16);
        input.setHint(hint);
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(size)});
        PremiumUi.field(input);
        label.setLabelFor(input.getId());
        box.addView(label);
        add(box, input, 6);
        add(form, box, 14);
        fields.put(key, new Field(box, label, input));
    }

    private LinearLayout column() { return ScreenUi.column(this); }

    private void add(LinearLayout parent, View child, int top) { ScreenUi.add(parent, child, top); }

    private TextView label(String text, int size, int color, boolean bold) { return PremiumUi.text(this, text, size, color, bold); }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }

    private static void put(JSONObject json, String key, String value) {
        try {
            json.put(key, value);
        } catch (JSONException impossible) {
            throw new IllegalArgumentException(impossible);
        }
    }

    private static JSONObject readJson(String value) {
        try {
            return value == null || value.isEmpty() ? null : new JSONObject(value);
        } catch (JSONException error) {
            return null;
        }
    }

    private static final class Field {
        final LinearLayout box;
        final TextView label;
        final EditText input;

        Field(LinearLayout box, TextView label, EditText input) {
            this.box = box;
            this.label = label;
            this.input = input;
        }
    }
}
