package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;

/** Peças da entrada, do início, dos ajustes e das telas da loja que a base (PremiumUi) não tem. */
final class ScreenUi {
    /** A cor de "Supermercado Rodrigues" no menu do PC. */
    static final int BRAND = 0xff6b86ff;
    static final String[] TABS = {"Início", "Catálogo", "Leitor", "Pedidos", "Ajustes"};
    private static final String[] TAB_ICONS = {"home", "book", "scan", "history", "settings"};
    private static final String[] TAB_TONES = {"inicio", "encartes", "scanntech", "central", "ajustes"};

    private ScreenUi() { }

    interface Tab { void open(int tab); }

    static LinearLayout column(Context c) {
        LinearLayout group = new LinearLayout(c);
        group.setOrientation(LinearLayout.VERTICAL);
        return group;
    }

    static void add(LinearLayout parent, View child, int top) {
        LinearLayout.LayoutParams space = new LinearLayout.LayoutParams(-1, -2);
        space.topMargin = PremiumUi.dp(parent.getContext(), top);
        parent.addView(child, space);
    }

    /** Topo azul-marinho, miolo claro e, se houver, o menu. O azul passa por trás das barras do Android. */
    static void frame(Activity a, View top, View body, View bottom) {
        LinearLayout root = column(a);
        root.setBackgroundColor(PremiumUi.NAVY);
        if (top != null) root.addView(top, new LinearLayout.LayoutParams(-1, -2));
        root.addView(body, new LinearLayout.LayoutParams(-1, 0, 1));
        if (bottom != null) root.addView(bottom, new LinearLayout.LayoutParams(-1, -2));
        if (Build.VERSION.SDK_INT >= 29) a.getWindow().setNavigationBarContrastEnforced(false);
        if (Build.VERSION.SDK_INT >= 35) root.setOnApplyWindowInsetsListener((view, insets) -> {
            android.graphics.Insets edges = insets.getInsets(WindowInsets.Type.systemBars()
                | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            view.setPadding(edges.left, edges.top, edges.right, edges.bottom);
            // Com o teclado aberto, o menu só tiraria espaço do que a pessoa está escrevendo.
            if (bottom != null) bottom.setVisibility(insets.isVisible(WindowInsets.Type.ime()) ? View.GONE : View.VISIBLE);
            return insets;
        });
        a.setContentView(root);
    }

    /** Miolo que rola; devolve a coluna onde entram as partes. */
    static LinearLayout page(Activity a) {
        ScrollView scroll = new ScrollView(a);
        scroll.setBackgroundColor(PremiumUi.BG);
        scroll.setFillViewport(true);
        LinearLayout page = column(a);
        int side = PremiumUi.dp(a, 16);
        page.setPadding(side, side, side, PremiumUi.dp(a, 28));
        scroll.addView(page);
        return page;
    }

    static ScrollView scroll(LinearLayout page) { return (ScrollView) page.getParent(); }

    /** O quadrado azul "SR", desenhado como no menu do PC. */
    static TextView logo(Context c, int size) {
        TextView logo = PremiumUi.text(c, "SR", 20, PremiumUi.ON_PRIMARY, true);
        logo.setTextSize(android.util.TypedValue.COMPLEX_UNIT_DIP, size * .46f);
        logo.setTypeface(Typeface.DEFAULT_BOLD);
        logo.setGravity(Gravity.CENTER);
        logo.setIncludeFontPadding(false);
        logo.setBackground(PremiumUi.card(c, PremiumUi.PRIMARY, Math.round(size * .17f)));
        logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        logo.setLayoutParams(new LinearLayout.LayoutParams(PremiumUi.dp(c, size), PremiumUi.dp(c, size)));
        return logo;
    }

    /** Letra alta e estreita dos títulos do PC. */
    static TextView poster(Context c, String value, int size, int color) {
        TextView text = PremiumUi.text(c, value, size, color, false);
        text.setTypeface(Typeface.create("sans-serif-condensed", Typeface.BOLD));
        return text;
    }

    static ImageView badge(Context c, String kind, int tone, int size) {
        ImageView badge = PremiumUi.badge(c, kind, tone, size);
        if (MoreIcon.KINDS.contains(kind)) badge.setImageDrawable(new MoreIcon(kind, PremiumUi.ON_PRIMARY));
        return badge;
    }

    /** O título escrito numa faixa do PremiumUi.header, para quando ele muda. */
    static TextView title(LinearLayout header) {
        LinearLayout words = (LinearLayout) header.getChildAt(header.getChildCount() - 1);
        return (TextView) words.getChildAt(0);
    }

    static LinearLayout row(Context c, String title, String detail, String kind, int tone, View.OnClickListener tap) {
        LinearLayout row = PremiumUi.row(c, title, detail, kind, tone, tap);
        if (MoreIcon.KINDS.contains(kind)) ((ImageView) row.getChildAt(0)).setImageDrawable(new MoreIcon(kind, PremiumUi.ON_PRIMARY));
        return row;
    }

    /** A mesma linha, para dentro de um cartão: sem borda própria. Sem toque, vira só informação. */
    static LinearLayout line(Context c, String title, String detail, String kind, int tone, View.OnClickListener tap) {
        LinearLayout line = row(c, title, detail, kind, tone, tap);
        if (tap == null) {
            line.setBackground(null);
            line.setClickable(false);
            line.setFocusable(false);
            line.setAccessibilityDelegate(null);
            line.removeViewAt(2);
        } else {
            line.setBackground(new RippleDrawable(ColorStateList.valueOf(0x1f2c4bfa), null, new ColorDrawable(0xffffffff)));
        }
        return line;
    }

    /** Troca a explicação de uma linha já na tela. */
    static void detail(LinearLayout row, String value) {
        LinearLayout words = (LinearLayout) row.getChildAt(1);
        ((TextView) words.getChildAt(1)).setText(value);
        row.setContentDescription(((TextView) words.getChildAt(0)).getText() + ". " + value);
    }

    /** Cartão branco que junta linhas, com um risco entre elas. */
    static LinearLayout group(Context c) {
        LinearLayout card = column(c);
        int edge = PremiumUi.dp(c, 1);
        card.setPadding(edge, edge, edge, edge);
        card.setBackground(PremiumUi.card(c, PremiumUi.PANEL, 16));
        card.setClipToOutline(true);
        return card;
    }

    static void join(LinearLayout group, View line) {
        if (group.getChildCount() > 0) {
            View rule = new View(group.getContext());
            rule.setBackgroundColor(PremiumUi.BORDER);
            LinearLayout.LayoutParams thin = new LinearLayout.LayoutParams(-1, Math.max(1, PremiumUi.dp(group.getContext(), 1)));
            thin.setMarginStart(PremiumUi.dp(group.getContext(), 69));
            group.addView(rule, thin);
        }
        group.addView(line, new LinearLayout.LayoutParams(-1, -2));
    }

    /** Cartão branco comum, com respiro por dentro. */
    static LinearLayout card(Context c) {
        LinearLayout card = column(c);
        int side = PremiumUi.dp(c, 16);
        card.setPadding(side, PremiumUi.dp(c, 14), side, side);
        card.setBackground(PremiumUi.card(c, PremiumUi.PANEL, 16));
        return card;
    }

    /** Etiqueta pequena de situação: cor e palavra juntas. */
    static TextView pill(Context c, String value, int ink, int soft) {
        TextView pill = PremiumUi.text(c, value, 13, ink, true);
        pill.setPadding(PremiumUi.dp(c, 10), PremiumUi.dp(c, 4), PremiumUi.dp(c, 10), PremiumUi.dp(c, 4));
        pill.setBackground(PremiumUi.card(c, soft, 9));
        return pill;
    }

    /** Aviso em caixa colorida; some quando não há o que dizer. */
    static TextView notice(Context c) {
        TextView notice = PremiumUi.text(c, "", 15, PremiumUi.TEXT, false);
        notice.setPadding(PremiumUi.dp(c, 14), PremiumUi.dp(c, 12), PremiumUi.dp(c, 14), PremiumUi.dp(c, 12));
        notice.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        notice.setVisibility(View.GONE);
        return notice;
    }

    static void say(TextView notice, String message, int ink, int soft) {
        notice.setText(message);
        notice.setTextColor(ink);
        notice.setBackground(PremiumUi.card(notice.getContext(), soft, 12));
        notice.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
    }

    /** Cartão de lista vazia: o que falta e o que fazer. */
    static LinearLayout empty(Context c, String title, String detail, String kind, int tone) {
        LinearLayout card = card(c);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        int tall = PremiumUi.dp(c, 24);
        card.setPadding(PremiumUi.dp(c, 20), tall, PremiumUi.dp(c, 20), tall);
        card.addView(badge(c, kind, tone, 48));
        TextView name = PremiumUi.text(c, title, 17, PremiumUi.TEXT, true);
        name.setGravity(Gravity.CENTER);
        add(card, name, 12);
        TextView words = PremiumUi.text(c, detail, 14, PremiumUi.MUTED, false);
        words.setGravity(Gravity.CENTER);
        add(card, words, 4);
        if (detail.isEmpty()) words.setVisibility(View.GONE);
        return card;
    }

    /** Lista de escolher com a mesma borda dos campos; a setinha do Android continua. */
    static LinearLayout spinner(Spinner input) {
        Context c = input.getContext();
        LinearLayout box = new LinearLayout(c);
        GradientDrawable edge = new GradientDrawable();
        edge.setColor(PremiumUi.PANEL);
        edge.setCornerRadius(PremiumUi.dp(c, 12));
        edge.setStroke(PremiumUi.dp(c, 1), PremiumUi.FIELD_EDGE);
        box.setBackground(edge);
        box.setPadding(PremiumUi.dp(c, 4), 0, PremiumUi.dp(c, 2), 0);
        input.setMinimumHeight(PremiumUi.dp(c, 50));
        box.addView(input, new LinearLayout.LayoutParams(-1, -2));
        return box;
    }

    /** Campo dentro de um aviso do Android, com a margem dos textos do aviso. */
    static LinearLayout inDialog(EditText input) {
        PremiumUi.field(input);
        LinearLayout box = column(input.getContext());
        int side = PremiumUi.dp(input.getContext(), 20);
        box.setPadding(side, PremiumUi.dp(input.getContext(), 10), side, 0);
        box.addView(input, new LinearLayout.LayoutParams(-1, -2));
        return box;
    }

    /** O menu de baixo, com os quadradinhos coloridos do menu do PC. */
    static LinearLayout menu(Context c, int active, Tab tab) {
        LinearLayout menu = new LinearLayout(c);
        menu.setBackgroundColor(PremiumUi.NAVY);
        int gap = PremiumUi.dp(c, 4);
        menu.setPadding(gap, gap, gap, gap);
        for (int i = 0; i < TABS.length; i++) {
            final int index = i;
            boolean on = i == active;
            LinearLayout item = column(c);
            item.setGravity(Gravity.CENTER_HORIZONTAL);
            item.setMinimumHeight(PremiumUi.dp(c, 58));
            item.setPadding(0, 0, 0, gap);
            item.setBackground(PremiumUi.touch(c, on ? PremiumUi.NAVY_ACTIVE : PremiumUi.NAVY, 12));
            View mark = new View(c);
            mark.setBackground(PremiumUi.card(c, on ? BRAND : 0x00000000, 2));
            LinearLayout.LayoutParams thin = new LinearLayout.LayoutParams(PremiumUi.dp(c, 30), PremiumUi.dp(c, 3));
            thin.bottomMargin = PremiumUi.dp(c, 5);
            item.addView(mark, thin);
            item.addView(badge(c, TAB_ICONS[i], PremiumUi.tone(TAB_TONES[i]), 28));
            TextView name = PremiumUi.text(c, TABS[i], 12, on ? PremiumUi.NAVY_TEXT : PremiumUi.NAVY_SOFT, on);
            name.setGravity(Gravity.CENTER);
            name.setPadding(0, PremiumUi.dp(c, 3), 0, 0);
            item.addView(name, new LinearLayout.LayoutParams(-1, -2));
            item.setSelected(on);
            item.setContentDescription(on ? TABS[i] + ", tela aberta" : TABS[i]);
            asButton(item);
            item.setOnClickListener(view -> tab.open(index));
            menu.addView(item, new LinearLayout.LayoutParams(0, -1, 1));
        }
        return menu;
    }

    /** Para o leitor de tela, o conjunto inteiro é um botão. */
    static void asButton(View view) {
        view.setFocusable(true);
        view.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
    }

    /** Ligado ou apagado, de um jeito que se vê. */
    static void enable(View view, boolean on) {
        view.setEnabled(on);
        view.setAlpha(on ? 1f : .5f);
    }

    /** Ícones que só estas telas usam, no mesmo traço do PremiumUi.LineIcon. */
    static final class MoreIcon extends Drawable {
        static final java.util.List<String> KINDS = java.util.Arrays.asList(
            "person", "books", "pulse", "wand", "tasks", "sound", "save", "test", "phone");
        private final String kind;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);

        MoreIcon(String kind, int color) {
            this.kind = kind;
            p.setColor(color);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(1.7f);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
        }

        private void line(Canvas c, float... v) {
            Path path = new Path();
            path.moveTo(v[0], v[1]);
            for (int i = 2; i < v.length; i += 2) path.lineTo(v[i], v[i + 1]);
            c.drawPath(path, p);
        }

        @Override public void draw(Canvas c) {
            c.save();
            c.translate(getBounds().left, getBounds().top);
            c.scale(getBounds().width() / 24f, getBounds().height() / 24f);
            switch (kind) {
                case "person": c.drawCircle(12, 8, 4, p); c.drawArc(4, 14, 20, 30, 180, 180, false, p); line(c, 4, 21.5f, 20, 21.5f); break;
                case "books": c.drawRoundRect(3, 4, 8, 20, 1, 1, p); c.drawRoundRect(8, 4, 13, 20, 1, 1, p); line(c, 15, 5.5f, 18.5f, 4.5f, 22, 19, 18.5f, 20, 15, 5.5f); break;
                case "pulse": line(c, 2, 12, 7, 12, 10, 4, 14, 20, 17, 12, 22, 12); break;
                case "wand": line(c, 4, 20, 14, 10); line(c, 17, 3, 17, 9); line(c, 14, 6, 20, 6); line(c, 8, 3, 8, 6); line(c, 6.5f, 4.5f, 9.5f, 4.5f); line(c, 20, 13, 20, 16); line(c, 18.5f, 14.5f, 21.5f, 14.5f); break;
                case "tasks": line(c, 3, 6, 5, 8, 8.5f, 4); line(c, 3, 16, 5, 18, 8.5f, 14); line(c, 12, 6, 21, 6); line(c, 12, 16, 21, 16); break;
                case "sound": line(c, 3, 9, 7, 9, 12, 4.5f, 12, 19.5f, 7, 15, 3, 15, 3, 9); c.drawArc(12, 8, 18, 16, -60, 120, false, p); c.drawArc(11, 4.5f, 22, 19.5f, -60, 120, false, p); break;
                case "save": line(c, 12, 3, 12, 15); line(c, 7, 10.5f, 12, 15.5f, 17, 10.5f); line(c, 4, 16, 4, 21, 20, 21, 20, 16); break;
                case "test": c.drawCircle(12, 12, 9, p); line(c, 7.5f, 12.5f, 11, 16, 16.5f, 8.5f); break;
                default: c.drawRoundRect(6, 2, 18, 22, 2, 2, p); line(c, 11, 18.5f, 13, 18.5f);
            }
            c.restore();
        }

        @Override public void setAlpha(int alpha) { p.setAlpha(alpha); }
        @Override public void setColorFilter(ColorFilter filter) { p.setColorFilter(filter); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }
}
