package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.InsetDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Build;
import android.view.Gravity;
import android.view.View;
import android.view.ViewTreeObserver;
import android.view.WindowInsets;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** A moldura das telas de encarte e de lista: faixa do topo e recado sempre à vista, o miolo que rola e o botão principal fixo embaixo. */
final class Shell {
    final ScrollView scroll;
    final LinearLayout page;
    final TextView status;
    private final Activity activity;
    private final LinearLayout top, bottom, buttons;
    private final View edge;  // pedaço azul-marinho atrás dos botões do Android

    Shell(Activity activity, String title, String detail, String kind, String area) {
        this.activity = activity;
        scroll = new ScrollView(activity);
        scroll.setBackgroundColor(PremiumUi.BG);
        page = column(activity);
        page.setPadding(dp(16), dp(14), dp(16), dp(28));
        scroll.addView(page);
        activity.setContentView(scroll, new FrameLayout.LayoutParams(-1, -1));

        top = column(activity);
        top.setBackgroundColor(PremiumUi.NAVY);
        top.addView(PremiumUi.header(activity, title, detail, kind, PremiumUi.tone(area), true));
        status = PremiumUi.text(activity, "", 14, PremiumUi.MUTED, false);
        status.setPadding(dp(18), dp(9), dp(18), dp(10));
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        top.addView(status, new LinearLayout.LayoutParams(-1, -2));
        activity.addContentView(top, new FrameLayout.LayoutParams(-1, -2, Gravity.TOP));

        bottom = column(activity);
        buttons = new LinearLayout(activity);
        buttons.setBackgroundColor(PremiumUi.PANEL);
        buttons.setPadding(dp(16), dp(9), dp(16), dp(9));
        buttons.setVisibility(View.GONE);
        bottom.addView(buttons, new LinearLayout.LayoutParams(-1, -2));
        edge = new View(activity);
        edge.setBackgroundColor(PremiumUi.NAVY);
        bottom.addView(edge, new LinearLayout.LayoutParams(-1, 0));
        activity.addContentView(bottom, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));

        tell("");
        if (Build.VERSION.SDK_INT >= 35) {
            top.setOnApplyWindowInsetsListener((view, insets) -> { edges(insets); return insets; });
            WindowInsets now = activity.getWindow().getDecorView().getRootWindowInsets();
            if (now != null) edges(now);
        }
        fit();
    }

    private int dp(int value) { return PremiumUi.dp(activity, value); }

    @android.annotation.TargetApi(30)
    private void edges(WindowInsets insets) {
        android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
        top.setPadding(bars.left, bars.top, bars.right, 0);
        page.setPadding(dp(16) + bars.left, dp(14), dp(16) + bars.right, dp(28));
        buttons.setPadding(dp(16) + bars.left, dp(9), dp(16) + bars.right, dp(9));
        if (edge.getLayoutParams().height != bars.bottom) {
            edge.getLayoutParams().height = bars.bottom;
            edge.requestLayout();
        }
    }

    /** Antes de desenhar, o miolo ocupa exatamente o espaço entre a faixa do topo e a de baixo. */
    private void fit() {
        final View whole = activity.getWindow().getDecorView();
        whole.getViewTreeObserver().addOnPreDrawListener(new ViewTreeObserver.OnPreDrawListener() {
            @Override public boolean onPreDraw() {
                if (!scroll.isAttachedToWindow()) { whole.getViewTreeObserver().removeOnPreDrawListener(this); return true; }
                FrameLayout.LayoutParams layout = (FrameLayout.LayoutParams) scroll.getLayoutParams();
                if (layout.topMargin == top.getHeight() && layout.bottomMargin == bottom.getHeight()) return true;
                layout.topMargin = top.getHeight();
                layout.bottomMargin = bottom.getHeight();
                scroll.setLayoutParams(layout);
                return false;
            }
        });
    }

    /** Alguma coisa fixa entre o título e o recado, como a câmera do leitor. */
    void above(View view, int height) { top.addView(view, 1, new LinearLayout.LayoutParams(-1, height)); }

    /** O que fica sempre à mão embaixo; dois botões dividem a largura. */
    void foot(View... views) {
        buttons.removeAllViews();
        for (int i = 0; i < views.length; i++) {
            LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(0, -1, 1);
            if (i > 0) layout.setMarginStart(dp(10));
            buttons.addView(views[i], layout);
        }
        buttons.setVisibility(views.length == 0 ? View.GONE : View.VISIBLE);
    }

    void dim(boolean on) { page.setAlpha(on ? .6f : 1f); buttons.setAlpha(on ? .5f : 1f); }

    // ---- Recado do topo -------------------------------------------------------------------
    void tell(String words) { status(words, PremiumUi.MUTED, PremiumUi.PANEL); }
    void good(String words) { status(words, PremiumUi.OK, PremiumUi.OK_SOFT); }
    void warn(String words) { status(words, PremiumUi.WARN, PremiumUi.WARN_SOFT); }
    void bad(String words) { status(words, PremiumUi.DANGER, PremiumUi.DANGER_SOFT); }

    private void status(String words, int color, int back) {
        status.setTextColor(color);
        status.setBackgroundColor(back);
        status.setText(words);
        status.setVisibility(words.isEmpty() ? View.GONE : View.VISIBLE);
    }

    // ---- Peças ------------------------------------------------------------------------------
    static LinearLayout column(Context c) {
        LinearLayout made = new LinearLayout(c);
        made.setOrientation(LinearLayout.VERTICAL);
        return made;
    }

    static void add(LinearLayout place, View view, int top) {
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.topMargin = PremiumUi.dp(place.getContext(), top);
        place.addView(view, layout);
    }

    /** O nome escrito em cima do campo, que o leitor de tela também fala. */
    static TextView label(EditText input, String words) {
        TextView label = PremiumUi.text(input.getContext(), words, 13, PremiumUi.MUTED, true);
        input.setId(View.generateViewId());
        input.setSaveEnabled(false);  // o número muda a cada abertura: quem guarda o que foi digitado é a própria tela
        label.setLabelFor(input.getId());
        return label;
    }

    static LinearLayout card(Context c) {
        LinearLayout card = column(c);
        int side = PremiumUi.dp(c, 14);
        card.setPadding(side, side, side, side);
        card.setBackground(PremiumUi.card(c, PremiumUi.PANEL, 16));
        return card;
    }

    /** Cartão inteiro de tocar, que o leitor de tela anuncia como botão. */
    static void tap(View view, int color, int radius, Runnable run) {
        view.setBackground(PremiumUi.touch(view.getContext(), color, radius));
        view.setFocusable(true);
        view.setOnClickListener(pressed -> run.run());
        view.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
    }

    /** Etiqueta de situação: cor e palavra juntas. */
    static TextView chip(Context c, String words, int color, int back) {
        TextView chip = PremiumUi.text(c, words, 13, color, true);
        chip.setBackground(PremiumUi.card(c, back, 9));
        chip.setPadding(PremiumUi.dp(c, 10), PremiumUi.dp(c, 4), PremiumUi.dp(c, 10), PremiumUi.dp(c, 5));
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-2, -2);
        layout.topMargin = PremiumUi.dp(c, 7);
        chip.setLayoutParams(layout);
        return chip;
    }

    static TextView chip(Context c, StudioJob job) {
        switch (job.status) {
            case "done": return chip(c, "✓ Pronto", PremiumUi.OK, PremiumUi.OK_SOFT);
            case "failed": return chip(c, "! Deu erro", PremiumUi.DANGER, PremiumUi.DANGER_SOFT);
            case "working": return chip(c, "flyer".equals(job.kind) && !job.title.matches(LISTS) ? "O PC está montando" : "O PC está fazendo", PremiumUi.WARN, PremiumUi.WARN_SOFT);
            case "canceled": return chip(c, job.label(), PremiumUi.MUTED, PremiumUi.BG);
            default: return chip(c, job.label(), PremiumUi.PRIMARY, PremiumUi.PRIMARY_SOFT);
        }
    }

    /** Como começam os pedidos que saem de Montar promoção. */
    static final String LISTS = "(Lista|Caderno|Gôndola|Preços|Aprovar)\\b.*";

    /** Aviso dentro do miolo, em caixa colorida. */
    static TextView note(Context c, String words, int color, int back) {
        TextView note = PremiumUi.text(c, words, 14, color, true);
        int side = PremiumUi.dp(c, 12);
        note.setPadding(side, PremiumUi.dp(c, 9), side, PremiumUi.dp(c, 10));
        note.setBackground(PremiumUi.card(c, back, 12));
        return note;
    }

    /** Tela vazia, carregando ou sem resposta: o que houve e o que fazer agora. */
    static LinearLayout empty(Context c, String kind, String area, String title, String detail) {
        LinearLayout card = card(c);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setPadding(PremiumUi.dp(c, 20), PremiumUi.dp(c, 24), PremiumUi.dp(c, 20), PremiumUi.dp(c, 24));
        card.addView(PremiumUi.badge(c, kind, PremiumUi.tone(area), 52));
        TextView name = PremiumUi.text(c, title, 17, PremiumUi.TEXT, true);
        name.setGravity(Gravity.CENTER);
        add(card, name, 12);
        if (!detail.isEmpty()) {
            TextView words = PremiumUi.text(c, detail, 14, PremiumUi.MUTED, false);
            words.setGravity(Gravity.CENTER);
            add(card, words, 4);
        }
        return card;
    }

    /** Desenho de encarte no meio do espaço da figura, enquanto ela não chega. Sem isto, o desenho esticaria até as bordas. */
    static Drawable blank(int wide, int high) {
        int icon = wide * 2 / 5, side = (wide - icon) / 2, above = (high - icon) / 2;
        return new InsetDrawable(new PremiumUi.LineIcon("flyer", PremiumUi.FIELD_EDGE), side, above, side, above);
    }

    /** Fundo do que está escolhido: borda azul grossa, além da marca escrita. */
    static GradientDrawable picked(Context c, int radius) {
        GradientDrawable made = PremiumUi.card(c, PremiumUi.PRIMARY_SOFT, radius);
        made.setStroke(PremiumUi.dp(c, 2), PremiumUi.PRIMARY);
        return made;
    }

    /** Caixa de marcar em cartão, com a linha toda de tocar. */
    static void check(CheckBox box) {
        Context c = box.getContext();
        StateListDrawable back = new StateListDrawable();
        back.addState(new int[] {android.R.attr.state_checked}, picked(c, 12));
        back.addState(new int[] { }, PremiumUi.card(c, PremiumUi.PANEL, 12));
        box.setBackground(back);
        box.setButtonTintList(new ColorStateList(new int[][] {{android.R.attr.state_checked}, { }}, new int[] {PremiumUi.PRIMARY, PremiumUi.MUTED}));
        box.setTextColor(PremiumUi.TEXT);
        box.setTextSize(15);
        box.setMinHeight(PremiumUi.dp(c, 54));
        box.setPadding(PremiumUi.dp(c, 6), PremiumUi.dp(c, 9), PremiumUi.dp(c, 12), PremiumUi.dp(c, 9));
    }

    /** Botão de escolher numa lista: nome à esquerda e a seta. */
    static Button choice(Context c, String words, String kind, int tint) {
        Button made = PremiumUi.button(c, words, "");
        made.setTextColor(PremiumUi.TEXT);
        made.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        made.setPadding(PremiumUi.dp(c, 16), PremiumUi.dp(c, 10), PremiumUi.dp(c, 14), PremiumUi.dp(c, 10));
        made.setMinHeight(PremiumUi.dp(c, 56));
        PremiumUi.icon(c, made, kind, tint, 22, false);
        made.setCompoundDrawablePadding(PremiumUi.dp(c, 12));
        return made;
    }
}
