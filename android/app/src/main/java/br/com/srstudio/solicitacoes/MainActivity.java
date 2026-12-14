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

import org.json.JSONException;
import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

public final class MainActivity extends Activity {
    private static final int NAVY = Color.rgb(16, 42, 77);
    private static final int MUTED = Color.rgb(64, 86, 112);
    private static final int BLUE = Color.rgb(24, 87, 165);
    private static final int YELLOW = Color.rgb(255, 218, 66);
    private static final int BG = Color.rgb(240, 244, 249);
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
    private Button submit;
    private Button discard;
    private JSONObject pending;
    private boolean sending;
    private boolean manual;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        preferences = getSharedPreferences("poster_requests", MODE_PRIVATE);
        pending = readJson(preferences.getString("pending", ""));
        manual = pending != null ? !pending.has("items") : state != null && state.getBoolean("manual");
        buildView();
        JSONObject draft = pending != null && !pending.has("items")
            ? pending : readJson(state == null ? "" : state.getString("draft"));
        if (draft != null) {
            restore(draft);
        } else {
            fields.get("requester").input.setText(preferences.getString("requester", ""));
        }
        if (pending != null) {
            showMessage("Pedido aguardando confirmação. Reenvie para obter o protocolo do PC.", false);
        }
        updateKind();
        updateState();
    }

    private void buildView() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BG);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            scroll.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets bars = insets.getInsets(android.view.WindowInsets.Type.systemBars());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return insets;
            });
        }
        LinearLayout page = column();
        page.setPadding(dp(20), dp(20), dp(20), dp(28));
        scroll.addView(page);
        setContentView(scroll);

        LinearLayout header = column();
        header.setPadding(dp(20), dp(20), dp(20), dp(19));
        header.setBackground(surface(NAVY, 18));
        page.addView(header);
        TextView brand = label("SR STUDIO", 12, YELLOW, true);
        brand.setLetterSpacing(.12f);
        header.addView(brand);
        TextView title = label("Solicitar cartaz", 30, Color.WHITE, true);
        add(header, title, 6);
        TextView subtitle = label("Envie os dados para aprovação e impressão no PC.", 15, Color.rgb(220, 232, 249), false);
        add(header, subtitle, 5);

        LinearLayout connection = column();
        connection.setPadding(dp(16), dp(12), dp(16), dp(8));
        connection.setBackground(surface(Color.WHITE, 14));
        add(page, connection, 13);
        connectionStatus = label("", 14, MUTED, false);
        connection.addView(connectionStatus);
        connectionButton = button("Configurar conexão", BLUE, Color.WHITE);
        connectionButton.setOnClickListener(view -> configureConnection());
        add(connection, connectionButton, 5);

        promotionButton = button("Cartaz Promoção", YELLOW, NAVY);
        promotionButton.setOnClickListener(view -> openCatalog(false));
        add(page, promotionButton, 12);
        wholesaleButton = button("Cartaz Atacado", NAVY, Color.WHITE);
        wholesaleButton.setOnClickListener(view -> openCatalog(true));
        add(page, wholesaleButton, 6);
        manualButton = button("Pedido manual", BG, BLUE);
        manualButton.setOnClickListener(view -> {
            manual = !manual;
            updateState();
        });
        add(page, manualButton, 8);

        form = column();
        form.setPadding(dp(16), dp(14), dp(16), dp(14));
        form.setBackground(surface(Color.WHITE, 14));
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

        submit = button("Enviar solicitação", YELLOW, NAVY);
        submit.setOnClickListener(view -> submit());
        add(page, submit, 12);
        discard = button("Descartar tentativa", BG, BLUE);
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
    }

    private void openCatalog(boolean wholesale) {
        try {
            new PosterApi(preferences.getString("connection", ""));
        } catch (IllegalArgumentException error) {
            configureConnection();
            return;
        }
        Intent intent = new Intent(this, CatalogActivity.class).putExtra("wholesale", wholesale);
        startActivityForResult(intent, CATALOG_REQUEST);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent result) {
        super.onActivityResult(requestCode, resultCode, result);
        if (requestCode == CATALOG_REQUEST && resultCode == RESULT_OK && result != null && pending == null) {
            pending = readJson(result.getStringExtra("order"));
            if (pending != null) {
                manual = false;
                updateState();
                submit();
            }
        }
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
            .setPositiveButton("Salvar", null)
            .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String value = input.getText().toString().trim();
            try {
                PosterApi next = new PosterApi(value);
                String destination = preferences.getString("pending_destination", "");
                if (pending != null && !destination.isEmpty() && !destination.equals(next.destination())) {
                    throw new IllegalArgumentException("Reenvie ou descarte o pedido pendente antes de mudar de destino.");
                }
                preferences.edit().putString("connection", value).apply();
                dialog.dismiss();
                updateState();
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
            connectionStatus.setText((api.cloud() ? "Fila HTTPS · " : "PC configurado · ") + api.address());
            connectionButton.setText("Alterar conexão");
        } catch (IllegalArgumentException error) {
            connectionStatus.setText("PC ainda não configurado");
            connectionButton.setText("Configurar conexão");
        }
        connectionButton.setEnabled(!sending);
        promotionButton.setEnabled(pending == null);
        wholesaleButton.setEnabled(pending == null);
        manualButton.setEnabled(pending == null);
        manualButton.setText(manual ? "Fechar pedido manual" : "Pedido manual");
        form.setVisibility(manual ? View.VISIBLE : View.GONE);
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

    private void showMessage(String message, boolean error) {
        feedback.setText(message);
        feedback.setTextColor(error ? Color.rgb(145, 34, 34) : BLUE);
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
        button.setBackgroundTintList(ColorStateList.valueOf(background));
        return button;
    }

    private GradientDrawable surface(int color, int radius) {
        GradientDrawable background = new GradientDrawable();
        background.setColor(color);
        background.setCornerRadius(dp(radius));
        return background;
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
