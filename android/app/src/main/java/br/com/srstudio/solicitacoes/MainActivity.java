package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.view.ViewGroup;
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
import org.json.JSONArray;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

public final class MainActivity extends Activity {
    private static final int NAVY = Color.rgb(248, 250, 252);
    private static final int MUTED = Color.rgb(170, 184, 204);
    private static final int BLUE = PremiumUi.PANEL;
    private static final int YELLOW = PremiumUi.PRIMARY;
    private static final int BG = PremiumUi.BG;
    private static final int INK = Color.rgb(16, 26, 45);
    private static final int PANEL = PremiumUi.PANEL;
    private static final int GREEN = Color.rgb(110, 231, 183);
    private static final int CATALOG_REQUEST = 101;
    private static final String[] KINDS = {"promotion", "club", "wholesale"};
    private static final int TEXT = InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES;
    private static final int DECIMAL = InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL;

    private final Map<String, Field> fields = new LinkedHashMap<>();
    private SharedPreferences preferences;
    private LinearLayout form;
    private Spinner kind;
    private Spinner unit;
    private TextView connectionStatus;
    private TextView feedback;
    private Button connectionButton;
    private Button promotionButton;
    private Button wholesaleButton;
    private Button manualButton;
    private Button clubButton;
    private Button scanButton;
    private TextView receiptSummary;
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

    private void buildView() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BG);
        LinearLayout shell = column();
        shell.setBackgroundColor(BG);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            shell.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets bars = insets.getInsets(
                    android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.ime());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return insets;
            });
        }
        LinearLayout page = column();
        page.setPadding(dp(20), dp(20), dp(20), dp(28));
        scroll.addView(page);
        shell.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(shell);

        LinearLayout brandRow = new LinearLayout(this);
        brandRow.setGravity(android.view.Gravity.CENTER_VERTICAL);
        TextView logo = label("SR", 29, YELLOW, true);
        logo.setGravity(android.view.Gravity.CENTER);
        logo.setBackground(PremiumUi.card(this,PANEL,16));
        brandRow.addView(logo,new LinearLayout.LayoutParams(dp(60),dp(60)));
        LinearLayout brandText=column();
        brandText.setPadding(dp(12),0,0,0);
        brandText.addView(label("SR Studio",25,NAVY,true));
        TextView edition=label("MOBILE  ·  MIDNIGHT GOLD",10,YELLOW,true);
        edition.setLetterSpacing(.08f);brandText.addView(edition);
        brandRow.addView(brandText,new LinearLayout.LayoutParams(0,-2,1));
        TextView version=label(MobileUpdater.shown(this),12,YELLOW,true);version.setPadding(dp(9),dp(6),dp(9),dp(6));version.setBackground(PremiumUi.card(this,PANEL,10));brandRow.addView(version);
        page.addView(brandRow);
        LinearLayout header = column();
        header.setPadding(dp(18), dp(18), dp(18), dp(18));
        GradientDrawable hero=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff1c2b40,0xff101925});
        hero.setCornerRadius(dp(20));hero.setStroke(dp(1),0xff3d4654);header.setBackground(hero);
        add(page,header,18);
        TextView eyebrow=label("CENTRAL DE OPERAÇÕES",11,YELLOW,true);eyebrow.setLetterSpacing(.09f);header.addView(eyebrow);
        LinearLayout heroRow=new LinearLayout(this);heroRow.setGravity(android.view.Gravity.CENTER_VERTICAL);
        LinearLayout heroCopy=column();heroCopy.addView(label("Supermercado SR",24,NAVY,true));add(heroCopy,label("Cartazes, catálogo e solicitações em um só lugar.",13,MUTED,false),5);
        String level=MobileSession.level();
        if(!level.isEmpty())add(heroCopy,label(MobileSession.displayName+" · "+level,13,YELLOW,true),6);
        heroRow.addView(heroCopy,new LinearLayout.LayoutParams(0,-2,1));
        android.widget.ImageView cart=new android.widget.ImageView(this);cart.setImageDrawable(new PremiumUi.LineIcon("cart",YELLOW));cart.setPadding(dp(9),dp(9),dp(9),dp(9));cart.setContentDescription("Cartazes do supermercado");heroRow.addView(cart,new LinearLayout.LayoutParams(dp(64),dp(64)));add(header,heroRow,6);

        LinearLayout connection = column();
        connection.setPadding(dp(14), dp(12), dp(14), dp(12));
        connection.setBackground(surface(PANEL, 16));
        add(page, connection, 12);
        connectionStatus = label("", 13, MUTED, false);
        PremiumUi.icon(this,connectionStatus,"monitor",YELLOW,20,false);
        connection.addView(connectionStatus);
        connectionButton = button("Configurar conexão", BLUE, YELLOW);
        connectionButton.setOnClickListener(view -> configureConnection());
        add(connection, connectionButton, 5);

        scanButton=PremiumUi.tile(this,"Escanear produto","scan",true);
        PremiumUi.icon(this,scanButton,"scan",INK,26,false);
        scanButton.setOnClickListener(v -> scan("product"));
        add(page,scanButton,14);
        boolean posters=MobileSession.can("posters"),flyers=MobileSession.can("flyers_view");
        if(flyers)add(page, label("ENCARTES", 12, YELLOW, true), 20);
        Button flyersButton=PremiumUi.tile(this,"Ver e compartilhar encartes","flyer",false);
        PremiumUi.icon(this,flyersButton,"flyer",YELLOW,26,false);
        flyersButton.setOnClickListener(v->startActivity(new Intent(this,FlyersActivity.class)));
        if(flyers)add(page,flyersButton,8);
        Button flashButton=PremiumUi.tile(this,"Criar oferta relâmpago","flash",false);
        PremiumUi.icon(this,flashButton,"flash",YELLOW,26,false);
        flashButton.setOnClickListener(v->startActivity(new Intent(this,FlashOfferActivity.class)));
        if(flyers)add(page,flashButton,8);
        if(MobileSession.can("flyers_make")){
            Button studioButton=PremiumUi.tile(this,"Criar encarte ou mandar foto","flyer",false);
            PremiumUi.icon(this,studioButton,"monitor",YELLOW,26,false);
            studioButton.setOnClickListener(v->startActivity(new Intent(this,StudioActivity.class)));
            add(page,studioButton,8);
        }
        if(MobileSession.can("flyers_make")){
            Button listsButton=PremiumUi.tile(this,"Montar promoção","orders",false);
            PremiumUi.icon(this,listsButton,"orders",YELLOW,26,false);
            listsButton.setOnClickListener(v->startActivity(new Intent(this,ListsActivity.class)));
            add(page,listsButton,8);
        }
        if(MobileSession.can("log")){
            Button logButton=PremiumUi.tile(this,"Registro da loja","history",false);
            PremiumUi.icon(this,logButton,"history",YELLOW,26,false);
            logButton.setOnClickListener(v->startActivity(new Intent(this,LogActivity.class)));
            add(page,logButton,8);
        }
        if(posters)add(page, label("CARTAZES", 12, YELLOW, true), 20);
        LinearLayout cardRow = new LinearLayout(this);
        promotionButton=PremiumUi.tile(this,"Promoções","tag",false);
        promotionButton.setOnClickListener(view -> openCatalog(false));
        wholesaleButton=PremiumUi.tile(this,"Atacado","box",false);
        wholesaleButton.setOnClickListener(view -> openCatalog(true));
        clubButton=PremiumUi.tile(this,"Clube SR","star",false);
        clubButton.setOnClickListener(v -> openCatalog(false, true, ""));
        tileRow(cardRow,promotionButton,wholesaleButton,clubButton);
        if(posters)add(page,cardRow,8);
        add(page, label("OPERAÇÕES", 12, YELLOW, true), 20);
        LinearLayout operations=new LinearLayout(this);
        Button catalogButton=PremiumUi.tile(this,"Catálogo","book",false);
        catalogButton.setOnClickListener(v->chooseCatalog(""));
        Button historyButton=PremiumUi.tile(this,"Solicitações","history",false);
        historyButton.setOnClickListener(v->openHistory());
        manualButton=PremiumUi.tile(this,"Pedido manual","orders",false);
        manualButton.setOnClickListener(v->{manual=!manual;updateState();if(manual)form.post(()->form.requestRectangleOnScreen(new android.graphics.Rect(0,0,form.getWidth(),dp(200)),false));});
        if(posters)tileRow(operations,catalogButton,historyButton,manualButton);else tileRow(operations,historyButton);
        add(page,operations,8);
        LinearLayout smart=new LinearLayout(this);
        Button tasks=PremiumUi.tile(this,"Tarefas","orders",false);tasks.setOnClickListener(v->local("tasks",""));
        Button localCatalog=PremiumUi.tile(this,"Catálogo local","box",false);localCatalog.setOnClickListener(v->local("products",""));
        Button scans=PremiumUi.tile(this,"Leituras","scan",false);scans.setOnClickListener(v->startActivityForResult(new Intent(this,OperationsActivity.class).putExtra("mode","scans"),SCAN_HISTORY));
        tileRow(smart,tasks,localCatalog,scans);add(page,smart,8);
        if(preferences.getBoolean("show_favorite",false)){
            Button favorite=button("Favorito · "+preferences.getString("favorite_name","Tarefas"),YELLOW,INK);
            favorite.setOnClickListener(v->{String f=preferences.getString("favorite","tasks");if("scan".equals(f))scan("product");else if("catalog".equals(f))chooseCatalog("");else local(f,"");});add(page,favorite,8);
        }
        receiptSummary=label("",13,MUTED,false);
        receiptSummary.setPadding(dp(14),dp(12),dp(14),dp(12));receiptSummary.setBackground(surface(PANEL,14));
        receiptSummary.setOnClickListener(v->openHistory());add(page,receiptSummary,10);
        add(page,label("ATUALIZAÇÃO",12,YELLOW,true),20);
        LinearLayout updateCard=column();updateCard.setBackground(surface(PANEL,18));updateCard.setPadding(dp(16),dp(14),dp(16),dp(14));
        String installed="Versão instalada";
        try{installed=MobileUpdater.installed(this).versionName;}catch(Exception ignored){}
        updateCard.addView(label("Versão instalada",12,MUTED,false));
        TextView installedLabel=label(installed,24,NAVY,true);PremiumUi.icon(this,installedLabel,"refresh",YELLOW,25,false);add(updateCard,installedLabel,5);
        TextView channelLabel=label("Canal "+("stable".equals(MobileUpdater.channel(this))?"Stable":"Beta")+" · Consulte novas versões",12,MUTED,false);add(updateCard,channelLabel,6);
        Button update=button("Central de atualizações",YELLOW,INK);update.setOnClickListener(v->startActivity(new Intent(this,UpdateActivity.class)));add(updateCard,update,10);
        add(page,updateCard,8);

        form = column();
        form.setPadding(dp(16), dp(14), dp(16), dp(14));
        form.setBackground(surface(PANEL, 18));
        add(page, form, 13);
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

        draftButton=button("Salvar rascunho offline",PANEL,YELLOW);draftButton.setOnClickListener(v->{persistDraft();showMessage("Rascunho salvo neste aparelho. Envie quando a conexão estiver disponível.",false);});add(page,draftButton,8);
        previewButton=button("Prévia do cartaz",PANEL,YELLOW);previewButton.setOnClickListener(v->preview());add(page,previewButton,6);
        submit = button("Enviar solicitação", YELLOW, INK);
        submit.setOnClickListener(view -> submit());
        add(page, submit, 12);
        discard = button("Descartar tentativa", PANEL, YELLOW);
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
        add(page, discard, 4);
        feedback = label("", 15, MUTED, false);
        feedback.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        feedback.setTextIsSelectable(true);
        feedback.setVisibility(View.GONE);
        add(page, feedback, 12);
        page.setFocusableInTouchMode(true);
        page.requestFocus();
        LinearLayout nav = new LinearLayout(this);
        nav.setBackgroundColor(Color.rgb(8, 15, 30));
        String[] tabs = {"Início", "Catálogo", "Leitor", "Pedidos", "Ajustes"};
        String[] icons = {"home","book","scan","history","settings"};
        for (int i=0; i<tabs.length; i++) {
            final int tab = i;
            Button b = PremiumUi.tile(this,tabs[i],icons[i],i==2);
            b.setTextSize(11);
            if(i!=2){b.setBackground(PremiumUi.touch(this,PremiumUi.BG,12));b.setTextColor(i==0?YELLOW:MUTED);PremiumUi.icon(this,b,icons[i],i==0?YELLOW:MUTED,21,true);}
            b.setOnClickListener(v -> {
                if (tab == 0) scroll.smoothScrollTo(0, 0);
                else if (tab == 1) { if (posters) chooseCatalog(""); else showMessage("Seu acesso não inclui os cartazes.", true); }
                else if (tab == 2) scan("product");
                else if (tab == 3) openHistory();
                else showSettings();
            });
            nav.addView(b, new LinearLayout.LayoutParams(0, dp(64), 1));
        }
        shell.addView(nav);
    }

    private void tileRow(LinearLayout row, Button... buttons) {
        for(int i=0;i<buttons.length;i++){LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(86),1);if(i>0)lp.setMarginStart(dp(8));row.addView(buttons[i],lp);}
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
        PosterApi next = new PosterApi(value);
        if (!next.cloud()) throw new IllegalArgumentException("Use a conexão HTTPS da loja para acessar sua conta.");
        String destination = preferences.getString("pending_destination", "");
        if (pending != null && !destination.isEmpty() && !destination.equals(next.destination())) {
            throw new IllegalArgumentException("Reenvie ou descarte o pedido pendente antes de mudar de destino.");
        }
        String previous = preferences.getString("connection", "");
        if (!previous.equals(value)) {
            persistDraft();
            try { MobileSession.signOut(this); }
            catch (Exception error) { throw new IllegalArgumentException("Não foi possível trocar a conexão com segurança."); }
        }
        preferences.edit().putString("connection", value).commit();
        if (!previous.equals(value)) {
            startActivity(new Intent(this, LoginActivity.class));
            finish();
            return;
        }
        updateState();
    }

    private void local(String mode,String query){startActivity(new Intent(this,OperationsActivity.class).putExtra("mode",mode).putExtra("query",query));}

    private void scanActions(String code){
        new AlertDialog.Builder(this).setTitle(code).setItems(new String[]{"Consultar campanhas do PC","Consultar catálogo local","Ler próximo código","Preencher código no pedido manual"},(d,w)->{
            if(w==0)chooseCatalog(code);else if(w==1)local("products",code);else if(w==2)scan("product");else if(pending==null){manual=true;fields.get("code").input.setText(code);updateState();form.post(()->form.requestRectangleOnScreen(new android.graphics.Rect(0,0,form.getWidth(),dp(200)),false));}
        }).show();
    }
    private void persistDraft(){
        if(pending==null&&manual&&form!=null)preferences.edit().putString("manual_draft",values(true).toString()).putBoolean("manual_draft_open",true).apply();
    }
    @Override protected void onPause(){persistDraft();super.onPause();}
    private void preview(){
        if(!required("name")||!required("price")||!price("price")||!price("secondary_price"))return;
        LinearLayout card=column();card.setPadding(dp(20),dp(18),dp(20),dp(20));card.setBackgroundColor(Color.WHITE);
        TextView title=label(kind.getSelectedItem().toString().toUpperCase(java.util.Locale.ROOT),18,Color.BLACK,true);title.setGravity(android.view.Gravity.CENTER);title.setBackgroundColor(YELLOW);card.addView(title);
        TextView product=label(fields.get("name").input.getText().toString(),24,Color.BLACK,true);product.setGravity(android.view.Gravity.CENTER);add(card,product,14);
        TextView price=label("R$ "+fields.get("price").input.getText(),36,0xffa52222,true);price.setGravity(android.view.Gravity.CENTER);add(card,price,12);
        String secondary=fields.get("secondary_price").input.getText().toString();
        if(!secondary.isEmpty()&&kind.getSelectedItemPosition()!=1){TextView extra=label((kind.getSelectedItemPosition()==2?"Atacado R$ ":"Clube R$ ")+secondary,22,Color.BLACK,true);extra.setGravity(android.view.Gravity.CENTER);add(card,extra,6);}
        add(card,label("Prévia ilustrativa · arte final gerada no PC",12,0xff555555,false),16);
        new AlertDialog.Builder(this).setTitle("Conferir cartaz").setView(card).setPositiveButton("Fechar",null).show();
    }
    private void showSettings() {
        new AlertDialog.Builder(this).setTitle("Ajustes").setItems(new String[]{"Conexão com a loja","Central de atualizações","Atalho favorito","Som do leitor","Exportar dados locais","Diagnóstico de conexão","Sair da conta"},(d,w)->{
            if(w==0)configureConnection();else if(w==1)startActivity(new Intent(this,UpdateActivity.class));
            else if(w==2)new AlertDialog.Builder(this).setTitle("Atalho na tela inicial").setItems(new String[]{"Nenhum","Tarefas","Catálogo local","Leitor","Campanhas"},(x,i)->{
                String[] keys={"","tasks","products","scan","catalog"};String[] names={"","Tarefas","Catálogo local","Leitor","Campanhas"};
                persistDraft();preferences.edit().putBoolean("show_favorite",i!=0).putString("favorite",keys[i]).putString("favorite_name",names[i]).apply();recreate();
            }).show();
            else if(w==3)new AlertDialog.Builder(this).setTitle("Som do leitor").setSingleChoiceItems(new String[]{"Desligado","Ligado"},preferences.getBoolean("scan_beep",false)?1:0,(x,i)->{preferences.edit().putBoolean("scan_beep",i==1).apply();x.dismiss();}).setNegativeButton("Cancelar",null).show();
            else if(w==4)local("backup","");
            else if(w==5) {String connection=preferences.getString("connection","");try{PosterApi api=new PosterApi(connection);new AlertDialog.Builder(this).setTitle("Diagnóstico").setMessage("Conexão configurada: "+(api.cloud()?"HTTPS":"rede local")+"\nO teste consulta o catálogo sem enviar pedidos.").setNegativeButton("Cancelar",null).setPositiveButton("Testar",(x,i)->{new Thread(()->{String result;try{result=api.diagnose();}catch(Exception e){result="Não foi possível consultar o catálogo. Confira conexão e permissões.";}String message=result;runOnUiThread(()->{if(!isFinishing()&&!isDestroyed())new AlertDialog.Builder(this).setMessage(message).setPositiveButton("OK",null).show();});},"sr-diagnostic").start();}).show();}catch(Exception e){new AlertDialog.Builder(this).setMessage("Conexão não configurada.").setPositiveButton("OK",null).show();}}
            else signOut();
        }).show();
    }

    private void signOut() {
        persistDraft();
        try { MobileSession.signOut(this); }
        catch (Exception error) {
            new AlertDialog.Builder(this).setMessage("Não foi possível registrar a saída. Tente novamente.")
                .setPositiveButton("OK", null).show();
            return;
        }
        startActivity(new Intent(this, LoginActivity.class));
        finish();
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
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        input.setHint("Código da fila HTTPS ou da rede local");
        input.setText(preferences.getString("connection", ""));
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(512)});
        LinearLayout content = column();
        content.setPadding(dp(20), 0, dp(20), 0);
        content.addView(input);
        AlertDialog dialog = new AlertDialog.Builder(this)
            .setTitle("Conexão com o PC")
            .setMessage("No SR Studio, abra Solicitações Android e copie a conexão do modo HTTPS ou da rede local.")
            .setView(content)
            .setNegativeButton("Cancelar", null)
            .setNeutralButton("Ler QR", (d, w) -> scan("connection"))
            .setPositiveButton("Salvar", null)
            .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String value = input.getText().toString().trim();
            try {
                saveConnection(value);
                dialog.dismiss();
            } catch (IllegalArgumentException error) {
                input.setError(error.getMessage());
            }
        }));
        dialog.show();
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
        try {
            PosterApi api = new PosterApi(preferences.getString("connection", ""));
            connectionStatus.setText((api.cloud() ? "Fila HTTPS · " : "Rede local configurada · ") + api.address());
            connectionButton.setText("Alterar conexão");
        } catch (IllegalArgumentException error) {
            connectionStatus.setText("PC ainda não configurado");
            connectionButton.setText("Configurar conexão");
        }
        receiptSummary.setText("MEUS PEDIDOS  ·  " + ReceiptStore.count(preferences) + " protocolos neste aparelho\nToque para consultar o histórico");
        connectionButton.setEnabled(!sending);
        clubButton.setEnabled(pending == null);
        scanButton.setEnabled(pending == null);
        promotionButton.setEnabled(pending == null);
        wholesaleButton.setEnabled(pending == null);
        manualButton.setEnabled(pending == null);
        manualButton.setText(manual ? "Fechar pedido manual" : "Pedido manual");
        form.setVisibility(manual ? View.VISIBLE : View.GONE);
        draftButton.setVisibility(manual&&pending==null?View.VISIBLE:View.GONE);
        previewButton.setVisibility(manual?View.VISIBLE:View.GONE);
        submit.setVisibility(manual || pending != null ? View.VISIBLE : View.GONE);
        submit.setEnabled(!sending);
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
        feedback.setText(message);
        feedback.setTextColor(error ? Color.rgb(252, 165, 165) : GREEN);
        feedback.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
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
        input.setMinimumHeight(dp(46));
        TextView label = label(title, 13, NAVY, true);
        label.setLabelFor(input.getId());
        add(form, label, 8);
        form.addView(input);
        return input;
    }

    private void field(String key, String title, String hint, int type, int size) {
        LinearLayout box = column();
        TextView label = label(title, 13, NAVY, true);
        EditText input = new EditText(this);
        input.setId(View.generateViewId());
        input.setSingleLine(true);
        input.setInputType(type);
        if (type == DECIMAL) PremiumUi.decimal(input);
        input.setTextSize(16);
        input.setTextColor(NAVY);
        input.setHint(hint);
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(size)});
        input.setMinHeight(dp(46));
        label.setLabelFor(input.getId());
        box.addView(label);
        box.addView(input);
        add(form, box, 8);
        fields.put(key, new Field(box, label, input));
    }

    private LinearLayout column() {
        LinearLayout group = new LinearLayout(this);
        group.setOrientation(LinearLayout.VERTICAL);
        return group;
    }

    private void add(LinearLayout parent, View child, int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(top);
        parent.addView(child, params);
    }

    private TextView label(String text, int size, int color, boolean bold) {
        TextView label = new TextView(this);
        label.setText(text);
        label.setTextSize(size);
        label.setTextColor(color);
        if (bold) {
            label.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        }
        return label;
    }

    private Button button(String text, int background, int foreground) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextColor(foreground);
        button.setMinHeight(dp(48));
        button.setBackground(PremiumUi.touch(this,background,14));
        button.setPadding(dp(10), dp(10), dp(10), dp(10));
        return button;
    }

    private GradientDrawable surface(int color, int radius) {
        return PremiumUi.card(this,color,radius);
    }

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
