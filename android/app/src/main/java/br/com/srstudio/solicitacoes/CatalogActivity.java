package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

public final class CatalogActivity extends Activity {
    /** Largura das colunas de quantidade e de marcar, no título e em cada produto. */
    private static final int COPIES = 64, MARK = 60;
    private static final int MAX_COPIES = 100;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable refreshActive = () -> load(false);
    private final Map<String, Choice> selections = new HashMap<>();
    private final ProductAdapter products = new ProductAdapter();
    private JSONObject catalog;
    private String campaignId = "";
    private boolean wholesale;
    private boolean clubOnly;
    private String initialSearch = "";
    private String cachedKey = "";
    private boolean active;
    private boolean loading;
    private boolean available;
    private TextView title;
    private TextView status;
    private TextView total;
    private EditText search;
    private EditText requester;
    private LinearLayout columns;
    private LinearLayout footer;
    private ListView list;
    private Button request;
    private Button refresh;
    private FrameLayout center;
    private View empty;

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (!MobileSession.restore(this)) {
            startActivity(new android.content.Intent(this, LoginActivity.class));
            finish();
            return;
        }
        wholesale = getIntent().getBooleanExtra("wholesale", false);
        clubOnly = getIntent().getBooleanExtra("club_only", false) && !wholesale;
        initialSearch = getIntent().getStringExtra("initial_search");
        if (initialSearch == null) initialSearch = "";
        try {
            new PosterApi(getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", ""));
            String pairing = getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "");
            cachedKey = "cache_v2_" + java.util.UUID.nameUUIDFromBytes(pairing.getBytes(java.nio.charset.StandardCharsets.UTF_8)) + (wholesale ? "_wholesale" : "_promotion");
            String cached = getSharedPreferences("poster_requests", MODE_PRIVATE).getString(cachedKey, "");
            if (!cached.isEmpty()) catalog = new JSONObject(cached);
        } catch (IllegalArgumentException | JSONException ignored) { }
        if (saved == null) restoreDraft();
        if (saved != null) {
            campaignId = saved.getString("campaign", "");
            Bundle draft = saved.getBundle("selections");
            if (draft != null) {
                for (String id : draft.keySet()) {
                    if (!id.endsWith("-checked")) {
                        Choice choice = new Choice();
                        choice.selected = draft.getBoolean(id + "-checked");
                        choice.copies = draft.getString(id, "1");
                        selections.put(id, choice);
                    }
                }
            }
        }
        buildView();
        requester.setText(MobileSession.displayName);
        requester.setEnabled(false);
        search.setText(saved == null ? initialSearch : saved.getString("search", ""));
        showCatalog();
    }

    @Override protected void onStart() {
        super.onStart();
        active = true;
        getSharedPreferences("poster_requests", MODE_PRIVATE).edit()
            .putBoolean("catalog_resume", true)
            .putString("catalog_resume_user", MobileSession.username)
            .putString("catalog_resume_connection", MobileSession.connection)
            .putBoolean("catalog_resume_wholesale", wholesale)
            .putBoolean("catalog_resume_club", clubOnly).apply();
        load(catalog == null);
        validateSession();
    }

    private void validateSession() {
        String token = MobileSession.token;
        String connection = getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "");
        new Thread(() -> {
            try {
                if (new PosterApi(connection).session() == null) runOnUiThread(() -> {
                    if (!token.equals(MobileSession.token) || isFinishing() || isDestroyed()) return;
                    MobileSession.clearActive(this);
                    startActivity(new Intent(this, LoginActivity.class));
                    finish();
                });
            } catch (Exception ignored) { /* A saved draft remains available for offline review. */ }
        }, "sr-catalog-session-check").start();
    }

    @Override protected void onStop() {
        active = false;
        persistDraft();
        handler.removeCallbacks(refreshActive);
        super.onStop();
    }

    private String draftKey() {
        String pairing = getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "");
        String scope = pairing + "|" + MobileSession.username + "|" + (wholesale ? "atacado" : clubOnly ? "clube" : "promocao");
        return "catalog_draft_" + UUID.nameUUIDFromBytes(scope.getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }

    private void restoreDraft() {
        try {
            String raw = getSharedPreferences("poster_requests", MODE_PRIVATE).getString(draftKey(), "");
            if (raw.isEmpty()) return;
            CatalogDraftState draft = CatalogDraftState.fromJson(raw);
            campaignId = draft.campaign;
            // O código que acabou de ser lido vale mais que a busca de antes.
            if (initialSearch.isEmpty()) initialSearch = draft.search;
            else if (draft.copies.isEmpty()) campaignId = "";
            for (Map.Entry<String, String> row : draft.copies.entrySet()) {
                Choice choice = new Choice();
                choice.selected = true;
                choice.copies = row.getValue();
                selections.put(row.getKey(), choice);
            }
        } catch (JSONException ignored) { /* A damaged draft cannot block the catalog. */ }
    }

    private void persistDraft() {
        if (search == null) return;
        try {
            Map<String, String> choices = new HashMap<>();
            for (Map.Entry<String, Choice> row : selections.entrySet()) {
                if (row.getValue().selected) choices.put(row.getKey(), row.getValue().copies);
            }
            String draft = new CatalogDraftState(campaignId, search.getText().toString(), choices).toJson().toString();
            getSharedPreferences("poster_requests", MODE_PRIVATE).edit().putString(draftKey(), draft).commit();
        } catch (JSONException ignored) { }
    }

    private void clearDraft() {
        selections.clear();
        campaignId = "";
        getSharedPreferences("poster_requests", MODE_PRIVATE).edit()
            .remove(draftKey()).putBoolean("catalog_resume", false).commit();
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putString("campaign", campaignId);
        out.putString("search", search.getText().toString());
        out.putString("requester", requester.getText().toString());
        Bundle draft = new Bundle();
        for (Map.Entry<String, Choice> entry : selections.entrySet()) {
            draft.putString(entry.getKey(), entry.getValue().copies);
            draft.putBoolean(entry.getKey() + "-checked", entry.getValue().selected);
        }
        out.putBundle("selections", draft);
    }

    private void buildView() {
        LinearLayout header = PremiumUi.header(this, "Promoções ativas", wholesale ? "Preço de varejo e de atacado" : clubOnly ? "Ofertas do Clube" : "Cartazes das listas do PC",
            wholesale ? "box" : clubOnly ? "star" : "tag", PremiumUi.tone(wholesale ? "atacado" : clubOnly ? "clube" : "promocoes"), true);
        title = ScreenUi.title(header);
        LinearLayout page = ScreenUi.column(this);
        page.setBackgroundColor(PremiumUi.BG);
        page.setPadding(dp(16), dp(10), dp(16), 0);

        LinearLayout top = new LinearLayout(this);
        top.setGravity(android.view.Gravity.CENTER_VERTICAL);
        status = label(14, PremiumUi.MUTED, false);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        status.setPadding(dp(4), 0, dp(10), 0);
        top.addView(status, new LinearLayout.LayoutParams(0, -2, 1));
        refresh = PremiumUi.button(this, "Atualizar", "");
        refresh.setPadding(dp(16), 0, dp(16), 0);
        refresh.setOnClickListener(view -> load(true));
        top.addView(refresh);
        page.addView(top);

        search = new EditText(this);
        search.setSingleLine(true);
        search.setHint("Buscar produto ou código");
        PremiumUi.field(search);
        PremiumUi.icon(this, search, "scan", PremiumUi.MUTED, 20, false);
        search.setTextSize(16);
        search.setInputType(InputType.TYPE_CLASS_TEXT);
        search.addTextChangedListener(watch(text -> { filter(); persistDraft(); }));
        ScreenUi.add(page, search, 10);

        columns = new LinearLayout(this);
        columns.setPadding(dp(12), dp(8), dp(8), dp(4));
        TextView productHeading = label(13, PremiumUi.MUTED, true);
        productHeading.setText("Produto");
        columns.addView(productHeading, new LinearLayout.LayoutParams(0, -2, 1));
        TextView copyHeading = label(13, PremiumUi.MUTED, true);
        copyHeading.setText("Qtd.");
        copyHeading.setGravity(android.view.Gravity.CENTER);
        columns.addView(copyHeading, new LinearLayout.LayoutParams(dp(COPIES), -2));
        TextView selectHeading = label(13, PremiumUi.MUTED, true);
        selectHeading.setGravity(android.view.Gravity.CENTER);
        selectHeading.setText("Marcar");
        columns.addView(selectHeading, new LinearLayout.LayoutParams(dp(MARK), -2));
        page.addView(columns);

        list = new ListView(this);
        list.setDivider(new android.graphics.drawable.ColorDrawable(PremiumUi.BG));
        list.setDividerHeight(dp(8));
        list.setItemsCanFocus(true);
        list.setClipToPadding(false);
        list.setPadding(0, dp(8), 0, dp(12));
        center = new FrameLayout(this);
        center.addView(list, new FrameLayout.LayoutParams(-1, -1));
        page.addView(center, new LinearLayout.LayoutParams(-1, 0, 1));

        footer = new LinearLayout(this);
        footer.setOrientation(LinearLayout.VERTICAL);
        footer.setBackgroundColor(PremiumUi.PANEL);
        footer.setPadding(dp(16), dp(10), dp(16), dp(12));
        requester = new EditText(this);
        requester.setSingleLine(true);
        requester.setHint("Seu nome");
        requester.setTextSize(16);
        requester.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        requester.setFilters(new InputFilter[]{new InputFilter.LengthFilter(60)});
        requester.setVisibility(View.GONE);  // o nome é sempre o da conta: basta mostrar
        footer.addView(requester);
        TextView owner = label(13, PremiumUi.MUTED, false);
        owner.setText("Pedido em nome de " + MobileSession.displayName);
        footer.addView(owner);
        total = label(15, PremiumUi.TEXT, true);
        footer.addView(total);
        request = PremiumUi.button(this, "Solicitar cartazes", "main");
        request.setOnClickListener(view -> sendSelection());
        ScreenUi.add(footer, request, 8);
        LinearLayout body = ScreenUi.column(this);
        body.addView(page, new LinearLayout.LayoutParams(-1, 0, 1));
        body.addView(footer, new LinearLayout.LayoutParams(-1, -2));
        ScreenUi.frame(this, header, body, null);
        page.setFocusableInTouchMode(true);
        page.requestFocus();
    }

    private void load(boolean interactive) {
        if (loading || !active) {
            return;
        }
        handler.removeCallbacks(refreshActive);
        loading = true;
        ScreenUi.enable(refresh, false);
        if (interactive) {
            ScreenUi.enable(request, false);
            status.setText("Consultando as listas importadas…");
            showEmpty();
        }
        String connection = getSharedPreferences("poster_requests", MODE_PRIVATE).getString("connection", "");
        new Thread(() -> {
            JSONObject result = null;
            String error = null;
            try {
                result = new PosterApi(connection).catalog(wholesale);
            } catch (IllegalArgumentException exc) {
                error = exc.getMessage();
            } catch (Exception exc) {
                error = "Não foi possível consultar as listas. Confira a conexão e toque em Atualizar.";
            }
            JSONObject response = result;
            String problem = error;
            runOnUiThread(() -> finishLoad(response, problem));
        }, "sr-poster-catalog").start();
    }

    private void finishLoad(JSONObject response, String error) {
        if (isDestroyed() || isFinishing()) {
            return;
        }
        loading = false;
        ScreenUi.enable(refresh, true);
        available = response != null;
        if (response == null) {
            status.setText(catalog == null ? error : "Offline · catálogo salvo, somente consulta. Atualize para solicitar.");
            ScreenUi.enable(request, false);
            showEmpty();
        } else {
            boolean changed = catalog == null || !catalog.toString().equals(response.toString());
            catalog = response;
            if (!cachedKey.isEmpty()) getSharedPreferences("poster_requests", MODE_PRIVATE).edit().putString(cachedKey, response.toString()).apply();
            if (changed) {
                boolean expired = !campaignId.isEmpty() && campaign() == null;
                if (expired) {
                    campaignId = "";
                    selections.clear();
                    persistDraft();
                }
                showCatalog();
                if (expired) {
                    status.setText("A campanha selecionada saiu da lista de promoções ativas.");
                }
            } else {
                setListStatus();
                updateTotal();
            }
        }
        if (active) {
            handler.postDelayed(refreshActive, 60_000);
        }
    }

    private JSONObject campaign() {
        if (catalog != null && !campaignId.isEmpty()) {
            for (JSONObject row : records(catalog.optJSONArray("campaigns"))) {
                if (row.optString("id").equals(campaignId)) {
                    return row;
                }
            }
        }
        return null;
    }

    private boolean showingProducts() {
        return wholesale || !campaignId.isEmpty();
    }

    private List<JSONObject> currentItems() {
        JSONObject source = wholesale ? catalog : campaign();
        List<JSONObject> items = records(source == null ? null : source.optJSONArray("items"));
        if (clubOnly) for (java.util.Iterator<JSONObject> it=items.iterator(); it.hasNext();) if (!it.next().optBoolean("club")) it.remove();
        return items;
    }

    private void showCatalog() {
        JSONObject campaign = campaign();
        title.setText(wholesale ? "Cartaz Atacado" : campaign != null ? campaign.optString("name") : clubOnly ? "Clube SR" : "Promoções ativas");
        boolean hasProducts = showingProducts();
        search.setVisibility(hasProducts ? View.VISIBLE : View.GONE);
        columns.setVisibility(hasProducts ? View.VISIBLE : View.GONE);
        footer.setVisibility(hasProducts ? View.VISIBLE : View.GONE);
        if (hasProducts) {
            if (list.getAdapter() != products) {
                list.setAdapter(products);
            }
            filter();
            updateTotal();
        } else {
            List<JSONObject> campaigns = records(catalog == null ? null : catalog.optJSONArray("campaigns"));
            if (clubOnly) for (java.util.Iterator<JSONObject> it=campaigns.iterator(); it.hasNext();) if (!hasClub(it.next())) it.remove();
            if (!initialSearch.isEmpty()) for (java.util.Iterator<JSONObject> it=campaigns.iterator(); it.hasNext();) if (!hasSearch(it.next(), initialSearch)) it.remove();
            list.setAdapter(new CampaignAdapter(campaigns));
        }
        setListStatus();
        showEmpty();
    }

    /** Lista vazia nunca é tela em branco: diz o motivo e o que fazer. */
    private void showEmpty() {
        if (empty != null) center.removeView(empty);
        empty = null;
        if (list.getAdapter() == null || list.getAdapter().getCount() > 0) return;
        String words, help;
        if (catalog == null) {
            words = loading || !active ? "Buscando as listas…" : "As listas não chegaram";
            help = loading || !active ? "Isso leva alguns segundos." : "Confira a internet e toque em Atualizar.";
        } else if (showingProducts() && !search.getText().toString().trim().isEmpty() || !showingProducts() && !initialSearch.isEmpty()) {
            words = "Nenhum produto encontrado";
            help = showingProducts() ? "Confira o nome ou o código digitado." : "O código lido não está nas promoções ativas.";
        } else {
            words = wholesale ? "Nenhum produto de atacado" : clubOnly ? "Nenhuma oferta do Clube" : "Nenhuma promoção ativa";
            help = "Quando o PC importar a lista, ela aparece aqui.";
        }
        empty = ScreenUi.empty(this, words, help, wholesale ? "box" : clubOnly ? "star" : "tag", PremiumUi.tone(wholesale ? "atacado" : clubOnly ? "clube" : "promocoes"));
        FrameLayout.LayoutParams place = new FrameLayout.LayoutParams(-1, -2);
        place.topMargin = dp(8);
        center.addView(empty, place);
    }

    private boolean hasClub(JSONObject row) {
        for (JSONObject item : records(row.optJSONArray("items"))) if (item.optBoolean("club")) return true;
        return false;
    }

    private boolean hasSearch(JSONObject row, String query) {
        for (JSONObject item : records(row.optJSONArray("items"))) {
            if ((!clubOnly || item.optBoolean("club")) && searchable(item).contains(normalized(query))) return true;
        }
        return false;
    }

    private static String searchable(JSONObject item) {
        return normalized(item.optString("name") + " " + item.optString("code") + " " + item.optString("barcodes") + " " + item.optString("member_codes"));
    }

    private void setListStatus() {
        JSONObject campaign = campaign();
        if (catalog != null && !available) {
            status.setText("Catálogo salvo · aguardando conexão para solicitar.");
        } else if (catalog == null) {
            status.setText("Aguardando a lista do SR Studio.");
        } else if (campaign != null) {
            status.setText(campaign.optString("validity") + "  ·  " + currentItems().size() + " produto(s)");
        } else if (wholesale) {
            int count = currentItems().size();
            status.setText(count == 0 ? "Nenhum produto de atacado importado no PC." : count + " produto(s) disponíveis");
        } else {
            int count = records(catalog.optJSONArray("campaigns")).size();
            status.setText(count == 0 ? "Nenhuma promoção ativa nas listas importadas." : "Escolha uma campanha.");
        }
    }

    private void filter() {
        if (search == null || !showingProducts()) {
            return;
        }
        String query = normalized(search.getText().toString().trim());
        products.rows = new ArrayList<>();
        for (JSONObject item : currentItems()) {
            String name = searchable(item);
            if (name.contains(query)) {
                products.rows.add(item);
            }
        }
        products.notifyDataSetChanged();
        showEmpty();
    }

    private void updateTotal() {
        int lines = 0;
        int copies = 0;
        boolean valid = true;
        for (JSONObject item : currentItems()) {
            Choice choice = selections.get(item.optString("id"));
            if (choice != null && choice.selected) {
                int count = choice.count();
                valid &= count >= 1 && count <= MAX_COPIES;
                lines++;
                copies += count;
            }
        }
        if (!valid) {
            total.setText("Informe de 1 a 100 cartazes por produto selecionado.");
        } else {
            total.setText(lines + " produto(s) selecionado(s)  ·  " + copies + " cartaz(es)");
        }
        total.setTextColor(valid ? PremiumUi.TEXT : PremiumUi.DANGER);
        ScreenUi.enable(request, available && !loading && valid && lines > 0);
    }

    private void sendSelection() {
        if (!available || loading) { status.setText("Atualize o catálogo antes de solicitar."); return; }
        String name = requester.getText().toString().trim();
        if (name.isEmpty()) {
            requester.setError("Informe seu nome.");
            requester.requestFocus();
            return;
        }
        try {
            JSONArray items = new JSONArray();
            for (JSONObject item : currentItems()) {
                String id = item.getString("id");
                Choice choice = selections.get(id);
                if (choice != null && choice.selected) {
                    items.put(new JSONObject().put("id", id).put("copies", choice.count()));
                }
            }
            JSONObject order = new JSONObject().put("id", UUID.randomUUID().toString())
                .put("requester", name).put("items", items);
            StringBuilder summary = new StringBuilder();
            for (JSONObject item : currentItems()) {
                Choice choice = selections.get(item.optString("id"));
                if (choice == null || !choice.selected) continue;
                summary.append(choice.count()).append(" × ").append(item.optString("name"))
                    .append("\nR$ ").append(item.optString("price").replace('.', ','));
                if (!item.optString("secondary_price").isEmpty()) summary.append(" / R$ ").append(item.optString("secondary_price").replace('.', ','));
                if (wholesale) summary.append(" · mínimo ").append(item.optString("minimum"));
                summary.append("\n\n");
            }
            new android.app.AlertDialog.Builder(this).setTitle("Conferir solicitação")
                .setMessage(summary.toString().trim())
                .setNegativeButton("Voltar", null)
                .setPositiveButton("Solicitar", (dialog, which) -> {
                    if (!available || loading) { status.setText("Atualize o catálogo antes de solicitar."); return; }
                    setResult(RESULT_OK, new Intent().putExtra("order", order.toString()));
                    clearDraft();
                    finish();
                }).show();
        } catch (JSONException error) {
            status.setText("Atualize a lista e confira a seleção.");
        }
    }

    @Override public void onBackPressed() {
        if (!campaignId.isEmpty()) {
            boolean hasSelection = false;
            for (Choice choice : selections.values()) {
                if (choice.selected) {
                    hasSelection = true;
                    break;
                }
            }
            if (hasSelection) {
                new android.app.AlertDialog.Builder(this).setMessage("Voltar e descartar a seleção desta campanha?")
                    .setPositiveButton("Voltar", (dialog, which) -> showCampaigns())
                    .setNegativeButton("Continuar", null).show();
            } else {
                showCampaigns();
            }
        } else {
            getSharedPreferences("poster_requests", MODE_PRIVATE).edit().putBoolean("catalog_resume", false).apply();
            super.onBackPressed();
        }
    }

    private void showCampaigns() {
        campaignId = "";
        selections.clear();
        initialSearch = "";
        search.setText("");
        showCatalog();
        persistDraft();
    }

    private static List<JSONObject> records(JSONArray array) {
        List<JSONObject> rows = new ArrayList<>();
        if (array != null) {
            for (int i = 0; i < array.length(); i++) {
                JSONObject row = array.optJSONObject(i);
                if (row != null) {
                    rows.add(row);
                }
            }
        }
        return rows;
    }

    private static String normalized(String text) {
        return Normalizer.normalize(text, Normalizer.Form.NFD).replaceAll("\\p{M}", "").toLowerCase(Locale.ROOT);
    }

    private TextView label(int size, int color, boolean bold) { return PremiumUi.text(this, "", size, color, bold); }

    private int dp(int value) {
        return Math.round(getResources().getDisplayMetrics().density * value);
    }

    private interface TextUpdate {
        void accept(String value);
    }

    private static TextWatcher watch(TextUpdate update) {
        return new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence text, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence text, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable value) {
                update.accept(value.toString());
            }
        };
    }

    private static final class Choice {
        boolean selected;
        String copies = "1";

        int count() {
            try { return copies.isEmpty() ? 0 : Integer.parseInt(copies); }
            catch (NumberFormatException invalid) { return 0; }
        }
    }

    private final class CampaignAdapter extends BaseAdapter {
        private final List<JSONObject> rows;

        CampaignAdapter(List<JSONObject> rows) {
            this.rows = rows;
        }

        @Override public int getCount() { return rows.size(); }
        @Override public Object getItem(int position) { return rows.get(position); }
        @Override public long getItemId(int position) { return position; }

        @Override public View getView(int position, View previous, ViewGroup parent) {
            JSONObject campaign = rows.get(position);
            LinearLayout row = ScreenUi.row(CatalogActivity.this, campaign.optString("name"), campaign.optString("validity"), clubOnly ? "star" : "tag",
                PremiumUi.tone(clubOnly ? "clube" : "promocoes"), view -> {
                if (!initialSearch.isEmpty()) search.setText(initialSearch);
                campaignId = campaign.optString("id");
                showCatalog();
                persistDraft();
            });
            return row;
        }
    }

    private final class ProductAdapter extends BaseAdapter {
        private List<JSONObject> rows = new ArrayList<>();

        @Override public int getCount() { return rows.size(); }
        @Override public Object getItem(int position) { return rows.get(position); }
        @Override public long getItemId(int position) { return position; }

        @Override public View getView(int position, View previous, ViewGroup parent) {
            ProductRow row = previous instanceof ProductRow ? (ProductRow) previous : new ProductRow();
            row.bind(rows.get(position));
            return row;
        }
    }

    private final class ProductRow extends LinearLayout {
        private final TextView name;
        private final TextView detail;
        private final TextView priceLabel;
        private final EditText copies;
        private final CheckBox mark;
        private TextWatcher watcher;

        ProductRow() {
            super(CatalogActivity.this);
            setGravity(android.view.Gravity.CENTER_VERTICAL);
            setBackground(PremiumUi.card(CatalogActivity.this, PremiumUi.PANEL, 14));
            setPadding(dp(12), dp(12), dp(8), dp(12));
            LinearLayout text = new LinearLayout(CatalogActivity.this);
            text.setOrientation(LinearLayout.VERTICAL);
            name = label(16, PremiumUi.TEXT, true);
            detail = label(13, PremiumUi.MUTED, false);
            text.addView(name);
            text.addView(detail);
            priceLabel = label(17, PremiumUi.PRIMARY, true);
            text.addView(priceLabel);
            addView(text, new LinearLayout.LayoutParams(0, -2, 1));
            copies = new EditText(CatalogActivity.this);
            copies.setInputType(InputType.TYPE_CLASS_NUMBER);
            copies.setFilters(new InputFilter[]{new InputFilter.LengthFilter(3)});
            PremiumUi.field(copies);
            copies.setPadding(dp(4), 0, dp(4), 0);
            copies.setTextSize(16);
            copies.setSingleLine(true);
            copies.setSelectAllOnFocus(true);
            copies.setGravity(android.view.Gravity.CENTER);
            addView(copies, new LinearLayout.LayoutParams(dp(COPIES), dp(50)));
            mark = new CheckBox(CatalogActivity.this);
            mark.setButtonTintList(ColorStateList.valueOf(PremiumUi.PRIMARY));
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(48), dp(48));
            place.setMarginStart(dp(MARK - 48));
            addView(mark, place);
        }

        void bind(JSONObject item) {
            String id = item.optString("id");
            String productName = item.optString("name");
            name.setText(productName);
            String price = item.optString("price").replace('.', ',');
            String second = item.optString("secondary_price").replace('.', ',');
            String code = item.optString("code");
            String unit = item.optString("unit");
            String information = (code.isEmpty() ? "" : code + " · ") + unit;
            String priceText = "";
            if (!price.isEmpty()) {
                String label = wholesale ? "Varejo R$ " : item.optBoolean("club") ? "Clube R$ " : "R$ ";
                priceText = label + price;
            }
            if (!second.isEmpty()) {
                priceText += "\n" + (wholesale ? "Atacado R$ " : "Clube R$ ") + second;
            }
            if (wholesale && !item.optString("minimum").isEmpty()) {
                information += " · mínimo " + item.optString("minimum");
            }
            detail.setText(information);
            priceLabel.setText(priceText.trim());
            Choice existing = selections.get(id);
            Choice choice = existing == null ? new Choice() : existing;
            if (watcher != null) {
                copies.removeTextChangedListener(watcher);
            }
            copies.setText(choice.copies);
            ScreenUi.enable(copies, choice.selected);
            copies.setContentDescription("Quantidade de cartazes de " + productName);
            watcher = watch(text -> {
                choice.copies = text;
                selections.put(id, choice);
                updateTotal();
                persistDraft();
            });
            copies.addTextChangedListener(watcher);
            mark.setOnCheckedChangeListener(null);
            mark.setChecked(choice.selected);
            mark.setContentDescription("Selecionar " + productName);
            mark.setOnCheckedChangeListener((button, checked) -> {
                choice.selected = checked;
                selections.put(id, choice);
                ScreenUi.enable(copies, checked);
                updateTotal();
                persistDraft();
            });
        }
    }
}
