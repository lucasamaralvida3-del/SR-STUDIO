package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

public final class LoginActivity extends Activity {
    private static final int NAVY = 0xff090f19;
    private static final int PANEL = 0xff141e2c;
    private static final int GOLD = 0xffe8b95e;
    private static final int MUTED = 0xffa7b2c3;
    private SharedPreferences preferences;
    private EditText username;
    private EditText password;
    private TextView feedback;
    private Button enter;
    private boolean working;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        preferences = getSharedPreferences("poster_requests", MODE_PRIVATE);
        flushPendingLogout();
        if (MobileSession.restore(this)) {
            startActivity(new Intent(this, MainActivity.class));
            finish();
            return;
        }
        buildView();
    }

    private void flushPendingLogout() {
        JSONObject pending = MobileSession.pendingLogout(this);
        if (pending == null) return;
        new Thread(() -> {
            try {
                new PosterApi(pending.getString("connection")).logout(pending.getString("token"));
                MobileSession.finishLogout(this, pending.getString("token"));
            } catch (Exception ignored) { /* Try again on the next launch. */ }
        }, "sr-mobile-logout").start();
    }

    private int dp(int value) {
        return Math.round(getResources().getDisplayMetrics().density * value);
    }

    private TextView label(String value, int size, int color, boolean bold) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(size);
        text.setTextColor(color);
        text.setTypeface(Typeface.create("sans-serif", bold ? Typeface.BOLD : Typeface.NORMAL));
        return text;
    }

    private GradientDrawable shape(int fill, int stroke, int radius) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(fill);
        drawable.setCornerRadius(dp(radius));
        if (stroke != 0) drawable.setStroke(dp(1), stroke);
        return drawable;
    }

    private void buildView() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(NAVY);
        if (android.os.Build.VERSION.SDK_INT >= 35) root.setOnApplyWindowInsetsListener((view, insets) -> {
            // A foto pode ficar atrás da barra de cima; os campos não podem ficar atrás do teclado.
            android.graphics.Insets bars = insets.getInsets(android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.ime());
            view.setPadding(bars.left, 0, bars.right, bars.bottom);
            return insets;
        });
        setContentView(root);

        ImageView warehouse = new ImageView(this);
        warehouse.setImageResource(R.drawable.login_warehouse);
        warehouse.setScaleType(ImageView.ScaleType.CENTER_CROP);
        warehouse.setContentDescription("Corredor do depósito SR Studio");
        root.addView(warehouse, new LinearLayout.LayoutParams(-1,
            Math.round(getResources().getDisplayMetrics().heightPixels * 0.34f)));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(28), dp(25), dp(28), dp(26));
        panel.setBackground(shape(PANEL, 0, 26));
        scroll.addView(panel);

        TextView brand = label("SR STUDIO", 14, GOLD, true);
        brand.setLetterSpacing(.16f);
        panel.addView(brand);
        TextView title = label("Acesse sua loja", 27, Color.WHITE, true);
        title.setPadding(0, dp(5), 0, 0);
        panel.addView(title);
        TextView subtitle = label("Entre com a conta criada no SR Studio do PC.", 14, MUTED, false);
        subtitle.setPadding(0, dp(5), 0, dp(17));
        panel.addView(subtitle);

        panel.addView(label("Usuário", 14, Color.WHITE, true));
        username = new EditText(this);
        username.setSingleLine(true);
        username.setInputType(InputType.TYPE_CLASS_TEXT);
        username.setTextColor(Color.WHITE);
        username.setHintTextColor(MUTED);
        username.setHint("Seu usuário");
        username.setTextSize(16);
        username.setPadding(dp(16), 0, dp(16), 0);
        username.setBackground(shape(NAVY, 0xff425064, 14));
        LinearLayout.LayoutParams field = new LinearLayout.LayoutParams(-1, dp(54));
        field.topMargin = dp(7);
        field.bottomMargin = dp(16);
        panel.addView(username, field);

        panel.addView(label("Senha", 14, Color.WHITE, true));
        LinearLayout passwordRow = new LinearLayout(this);
        passwordRow.setGravity(Gravity.CENTER_VERTICAL);
        passwordRow.setBackground(shape(NAVY, 0xff425064, 14));
        password = new EditText(this);
        password.setSingleLine(true);
        password.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        password.setTextColor(Color.WHITE);
        password.setHintTextColor(MUTED);
        password.setHint("Sua senha");
        password.setTextSize(16);
        password.setPadding(dp(16), 0, 0, 0);
        password.setBackgroundColor(Color.TRANSPARENT);
        passwordRow.addView(password, new LinearLayout.LayoutParams(0, dp(54), 1));
        TextView visibility = label("Mostrar", 13, GOLD, true);
        visibility.setPadding(dp(12), 0, dp(16), 0);
        visibility.setOnClickListener(view -> {
            boolean visible = (password.getInputType() & InputType.TYPE_MASK_VARIATION) == InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD;
            password.setInputType(InputType.TYPE_CLASS_TEXT |
                (visible ? InputType.TYPE_TEXT_VARIATION_PASSWORD : InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD));
            password.setSelection(password.length());
            visibility.setText(visible ? "Mostrar" : "Ocultar");
        });
        passwordRow.addView(visibility);
        LinearLayout.LayoutParams passwordParams = new LinearLayout.LayoutParams(-1, dp(54));
        passwordParams.topMargin = dp(7);
        panel.addView(passwordRow, passwordParams);

        feedback = label("", 13, 0xffffad92, false);
        feedback.setPadding(0, dp(10), 0, 0);
        feedback.setVisibility(View.GONE);
        panel.addView(feedback);
        enter = new Button(this);
        enter.setText("Entrar");
        enter.setAllCaps(false);
        enter.setTextColor(NAVY);
        enter.setTextSize(16);
        enter.setTypeface(Typeface.DEFAULT_BOLD);
        enter.setBackground(shape(GOLD, 0, 14));
        enter.setOnClickListener(view -> signIn());
        LinearLayout.LayoutParams enterParams = new LinearLayout.LayoutParams(-1, dp(54));
        enterParams.topMargin = dp(20);
        panel.addView(enter, enterParams);

        Button configure = new Button(this);
        configure.setText("Configurar conexão");
        configure.setAllCaps(false);
        configure.setTextColor(GOLD);
        configure.setTextSize(15);
        configure.setBackground(shape(PANEL, GOLD, 14));
        configure.setOnClickListener(view -> configureConnection());
        LinearLayout.LayoutParams configureParams = new LinearLayout.LayoutParams(-1, dp(54));
        configureParams.topMargin = dp(13);
        panel.addView(configure, configureParams);
        TextView version = label("SR Studio Mobile " + MobileUpdater.shown(this), 12, MUTED, false);
        version.setGravity(Gravity.CENTER);
        version.setPadding(0, dp(17), 0, 0);
        panel.addView(version);
    }

    private void configureConnection() {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setText(preferences.getString("connection", ""));
        new AlertDialog.Builder(this).setTitle("Conexão da loja")
            .setMessage("Cole a conexão HTTPS exibida no SR Studio do PC.")
            .setView(input).setNegativeButton("Cancelar", null)
            .setPositiveButton("Salvar", (dialog, which) -> {
                try {
                    PosterApi api = new PosterApi(input.getText().toString());
                    if (!api.cloud()) throw new IllegalArgumentException("Use a conexão HTTPS para entrar na conta.");
                    preferences.edit().putString("connection", input.getText().toString().trim()).apply();
                    showFeedback("Conexão salva. Entre com sua conta.");
                } catch (IllegalArgumentException error) {
                    showFeedback(error.getMessage());
                }
            }).show();
    }

    private void showFeedback(String message) {
        feedback.setText(message);
        feedback.setTextColor(message.startsWith("Conexão salva") || message.startsWith("Verificando")
            ? GOLD : 0xffffad92);
        feedback.setVisibility(View.VISIBLE);
    }

    private void signIn() {
        if (working) return;
        String user = username.getText().toString().trim().toLowerCase(java.util.Locale.ROOT);
        String secret = password.getText().toString();
        if (user.isEmpty() || secret.isEmpty()) {
            showFeedback("Informe usuário e senha.");
            return;
        }
        PosterApi api;
        try {
            api = new PosterApi(preferences.getString("connection", ""));
        } catch (IllegalArgumentException error) {
            showFeedback("Configure a conexão HTTPS da loja.");
            return;
        }
        working = true;
        enter.setEnabled(false);
        showFeedback("Verificando acesso…");
        new Thread(() -> {
            JSONObject result = null;
            String error = "";
            try {
                result = api.login(user, secret);
            } catch (Exception failure) {
                error = PosterApi.words(failure);
            }
            JSONObject response = result;
            String message = error;
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                working = false;
                enter.setEnabled(true);
                password.setText("");
                if (response == null) {
                    showFeedback(message);
                    return;
                }
                try {
                    MobileSession.save(this, response, preferences.getString("connection", ""));
                } catch (Exception failure) {
                    showFeedback("Não foi possível proteger a sessão neste aparelho.");
                    return;
                }
                startActivity(new Intent(this, MainActivity.class));
                finish();
            });
        }, "sr-mobile-login").start();
    }
}
