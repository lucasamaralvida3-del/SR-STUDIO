package br.com.srstudio.solicitacoes;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

public final class LoginActivity extends Activity {
    // Os sete quadradinhos e as palavras coloridas da entrada do PC.
    private static final String[][] TILES = {{"flash", "promocoes"}, {"box", "atacado"}, {"home", "inicio"},
        {"flyer", "encartes"}, {"books", "biblioteca"}, {"pulse", "central"}, {"wand", "oferta"}};
    private static final String[] WORDS = {"os cartazes", "os encartes", "as ofertas"};
    private static final int[] WORD_COLORS = {0xffff6b66, 0xffff9a4d, 0xff2dd4bf};
    private static final int WORD_MS = 2000;
    private SharedPreferences preferences;
    private EditText username;
    private EditText password;
    private TextView feedback;
    private Button enter;
    private boolean working;
    private ImageView[] tiles;
    private Shapes shapes;
    private TextView word;
    private ValueAnimator motion;
    private long started;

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

    static String greeting(int hour) {
        if (hour >= 5 && hour < 12) return "BOM DIA!";
        return hour >= 12 && hour < 18 ? "BOA TARDE!" : "BOA NOITE!";
    }

    private void buildView() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(PremiumUi.NAVY);
        LinearLayout page = ScreenUi.column(this);
        scroll.addView(page);
        page.addView(hero(), new LinearLayout.LayoutParams(-1, -2));

        LinearLayout panel = ScreenUi.column(this);
        panel.setPadding(dp(24), dp(24), dp(24), dp(24));
        GradientDrawable light = new GradientDrawable();
        light.setColor(PremiumUi.BG);
        light.setCornerRadii(new float[]{dp(26), dp(26), dp(26), dp(26), 0, 0, 0, 0});
        panel.setBackground(light);
        page.addView(panel, new LinearLayout.LayoutParams(-1, -2, 1));
        ScreenUi.frame(this, null, scroll, null);

        panel.addView(PremiumUi.text(this, "Entrar", 27, PremiumUi.TEXT, true));
        ScreenUi.add(panel, PremiumUi.text(this, "Use a mesma conta do SR Studio do PC.", 15, PremiumUi.MUTED, false), 2);

        ScreenUi.add(panel, PremiumUi.text(this, "Usuário", 14, PremiumUi.TEXT, true), 18);
        username = new EditText(this);
        username.setId(View.generateViewId());
        username.setSaveEnabled(false);
        username.setSingleLine(true);
        username.setInputType(InputType.TYPE_CLASS_TEXT);
        username.setHint("Seu usuário");
        username.setTextSize(16);
        PremiumUi.field(username);
        ((TextView) panel.getChildAt(panel.getChildCount() - 1)).setLabelFor(username.getId());
        edge(username, username);
        ScreenUi.add(panel, username, 7);

        ScreenUi.add(panel, PremiumUi.text(this, "Senha", 14, PremiumUi.TEXT, true), 14);
        LinearLayout passwordRow = new LinearLayout(this);
        passwordRow.setGravity(Gravity.CENTER_VERTICAL);
        password = new EditText(this);
        password.setId(View.generateViewId());
        password.setSaveEnabled(false);  // a senha nunca fica guardada pelo Android
        password.setSingleLine(true);
        password.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        password.setHint("Sua senha");
        password.setTextSize(16);
        PremiumUi.field(password);
        password.setBackground(null);
        ((TextView) panel.getChildAt(panel.getChildCount() - 1)).setLabelFor(password.getId());
        edge(passwordRow, password);
        passwordRow.addView(password, new LinearLayout.LayoutParams(0, -2, 1));
        TextView visibility = PremiumUi.text(this, "Mostrar", 14, PremiumUi.PRIMARY, true);
        visibility.setGravity(Gravity.CENTER);
        visibility.setMinHeight(dp(50));
        visibility.setPadding(dp(12), 0, dp(16), 0);
        visibility.setContentDescription("Mostrar a senha");
        ScreenUi.asButton(visibility);
        visibility.setOnClickListener(view -> {
            boolean visible = (password.getInputType() & InputType.TYPE_MASK_VARIATION) == InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD;
            password.setInputType(InputType.TYPE_CLASS_TEXT |
                (visible ? InputType.TYPE_TEXT_VARIATION_PASSWORD : InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD));
            password.setSelection(password.length());
            visibility.setText(visible ? "Mostrar" : "Ocultar");
            visibility.setContentDescription(visible ? "Mostrar a senha" : "Ocultar a senha");
        });
        passwordRow.addView(visibility);
        ScreenUi.add(panel, passwordRow, 7);

        feedback = ScreenUi.notice(this);
        ScreenUi.add(panel, feedback, 14);
        enter = PremiumUi.button(this, "Entrar", "main");
        enter.setTextSize(17);
        enter.setMinHeight(dp(54));
        enter.setOnClickListener(view -> signIn());
        ScreenUi.add(panel, enter, 18);
        Button configure = PremiumUi.button(this, "Configurar conexão", "");
        configure.setOnClickListener(view -> configureConnection());
        ScreenUi.add(panel, configure, 10);
        ScreenUi.add(panel, PremiumUi.text(this, "Esqueceu a senha? Peça para o administrador no PC, em Contas e acesso.", 13, PremiumUi.MUTED, false), 16);
    }

    /** A parte azul-marinho: logo, saudação da hora e os quadradinhos das áreas. */
    private View hero() {
        android.content.res.Configuration screen = getResources().getConfiguration();
        boolean small = screen.screenHeightDp < 700;
        FrameLayout hero = new FrameLayout(this);
        shapes = new Shapes(this);
        hero.addView(shapes, new FrameLayout.LayoutParams(-1, -1));
        LinearLayout column = ScreenUi.column(this);
        column.setPadding(dp(24), dp(small ? 16 : 26), dp(24), dp(small ? 18 : 26));
        hero.addView(column, new FrameLayout.LayoutParams(-1, -2));

        LinearLayout brand = new LinearLayout(this);
        brand.setGravity(Gravity.CENTER_VERTICAL);
        brand.addView(ScreenUi.logo(this, 48));
        LinearLayout names = ScreenUi.column(this);
        names.setPadding(dp(13), 0, 0, 0);
        names.addView(ScreenUi.poster(this, "SR STUDIO", 22, PremiumUi.NAVY_TEXT));
        names.addView(PremiumUi.text(this, "Supermercado Rodrigues", 13, ScreenUi.BRAND, true));
        brand.addView(names, new LinearLayout.LayoutParams(0, -2, 1));
        column.addView(brand);

        int hour = java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY);
        ScreenUi.add(column, ScreenUi.poster(this, greeting(hour), small ? 34 : 44, PremiumUi.NAVY_TEXT), small ? 14 : 28);
        TextView line = PremiumUi.text(this, "Entre para criar", 17, PremiumUi.NAVY_SOFT, false);
        line.setContentDescription("Entre para criar os cartazes, os encartes e as ofertas");
        ScreenUi.add(column, line, 2);
        word = PremiumUi.text(this, WORDS[0], 19, WORD_COLORS[0], true);
        word.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        ScreenUi.add(column, word, 0);

        LinearLayout row = new LinearLayout(this);
        row.setClipChildren(false);
        row.setPadding(0, dp(8), 0, 0);  // espaço para os quadradinhos subirem
        int size = Math.max(30, Math.min(46, (screen.screenWidthDp - 48 - 6 * 9) / 7));
        tiles = new ImageView[TILES.length];
        for (int i = 0; i < TILES.length; i++) {
            tiles[i] = ScreenUi.badge(this, TILES[i][0], PremiumUi.tone(TILES[i][1]), size);
            if (i > 0) ((LinearLayout.LayoutParams) tiles[i].getLayoutParams()).setMarginStart(dp(9));
            row.addView(tiles[i]);
        }
        ScreenUi.add(column, row, small ? 8 : 16);
        TextView version = PremiumUi.text(this, MobileUpdater.shown(this), 12, PremiumUi.NAVY_SOFT, true);
        ScreenUi.add(column, version, small ? 10 : 16);
        return hero;
    }

    /** Borda do campo; azul forte enquanto a pessoa escreve nele. */
    private void edge(View box, EditText input) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(PremiumUi.PANEL);
        shape.setCornerRadius(dp(12));
        shape.setStroke(dp(1), PremiumUi.FIELD_EDGE);
        box.setBackground(shape);
        input.setOnFocusChangeListener((view, on) -> shape.setStroke(dp(on ? 2 : 1), on ? PremiumUi.PRIMARY : PremiumUi.FIELD_EDGE));
    }

    @Override protected void onResume() {
        super.onResume();
        // Com "remover animações" ligado no Android, a entrada fica parada.
        boolean still = Settings.Global.getFloat(getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f;
        if (tiles == null || still) return;
        started = SystemClock.uptimeMillis();
        motion = ValueAnimator.ofFloat(0f, 1f).setDuration(1000);
        motion.setRepeatCount(ValueAnimator.INFINITE);
        motion.addUpdateListener(tick -> move(SystemClock.uptimeMillis() - started));
        motion.start();
    }

    @Override protected void onPause() {
        if (motion != null) { motion.cancel(); motion = null; }
        super.onPause();
    }

    private void move(long ms) {
        for (int i = 0; i < tiles.length; i++) {
            tiles[i].setTranslationY((float) (-dp(7) * (.5 - .5 * Math.cos(2 * Math.PI * (ms / 2400.0 - i * .05)))));
        }
        int index = (int) (ms / WORD_MS % WORDS.length);
        if (!WORDS[index].contentEquals(word.getText())) {
            word.setText(WORDS[index]);
            word.setTextColor(WORD_COLORS[index]);
        }
        float within = ms % WORD_MS / (float) WORD_MS;
        word.setAlpha(Math.min(1f, Math.min(within, 1 - within) / .12f));
        shapes.move(ms);
    }

    /** As três formas apagadas que passeiam no fundo azul. */
    private static final class Shapes extends View {
        private static final int[] COLORS = {0x292c4bfa, 0x29f97316, 0x29db2777};
        private static final int[] SIZES = {190, 120, 84}, PERIODS = {9000, 11000, 7500}, DELAYS = {0, 3000, 5500};
        private static final float[] ACROSS = {.74f, .04f, .94f}, DOWN = {.36f, .96f, .92f};
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private long ms;

        Shapes(Context context) {
            super(context);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        void move(long now) { ms = now; invalidate(); }

        @Override protected void onDraw(Canvas canvas) {
            float unit = getResources().getDisplayMetrics().density;
            canvas.clipRect(0, 0, getWidth(), getHeight());
            for (int i = 0; i < COLORS.length; i++) {
                float phase = (ms + DELAYS[i]) % (2L * PERIODS[i]) / (float) PERIODS[i];
                float eased = (float) (.5 - .5 * Math.cos(Math.PI * (phase <= 1 ? phase : 2 - phase)));
                float half = SIZES[i] * unit / 2;
                canvas.save();
                canvas.translate(getWidth() * ACROSS[i] + 36 * unit * eased, getHeight() * DOWN[i] - 44 * unit * eased);
                canvas.rotate(-6 + 40 * eased);
                paint.setColor(COLORS[i]);
                canvas.drawRoundRect(-half, -half, half, half, 26 * unit, 26 * unit, paint);
                canvas.restore();
            }
        }
    }

    private void configureConnection() {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setText(preferences.getString("connection", ""));
        new AlertDialog.Builder(this).setTitle("Conexão da loja")
            .setMessage("Cole a conexão HTTPS exibida no SR Studio do PC.")
            .setView(ScreenUi.inDialog(input)).setNegativeButton("Cancelar", null)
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
        if (message.startsWith("Conexão salva")) ScreenUi.say(feedback, message, PremiumUi.OK, PremiumUi.OK_SOFT);
        else if (message.startsWith("Verificando")) ScreenUi.say(feedback, message, PremiumUi.PRIMARY, PremiumUi.PRIMARY_SOFT);
        else ScreenUi.say(feedback, message, PremiumUi.DANGER, PremiumUi.DANGER_SOFT);
        feedback.post(() -> feedback.requestRectangleOnScreen(new android.graphics.Rect(0, 0, feedback.getWidth(), feedback.getHeight()), false));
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
        ScreenUi.enable(enter, false);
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
                ScreenUi.enable(enter, true);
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
