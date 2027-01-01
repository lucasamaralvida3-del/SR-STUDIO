package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.Dialog;
import android.graphics.Bitmap;
import android.graphics.Matrix;
import android.os.Build;
import android.view.GestureDetector;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.TextView;

/** A página em tela cheia: pinça aproxima, arrastar move, dois toques voltam, um toque fecha. */
final class ZoomImage extends ImageView {
    private final Matrix matrix = new Matrix();
    private final ScaleGestureDetector pinch;
    private final GestureDetector touch;
    private final Bitmap bitmap;
    private float base = 1, zoom = 1, x, y;

    private ZoomImage(Activity activity, Bitmap bitmap, Runnable close) {
        super(activity);
        this.bitmap = bitmap;
        setImageBitmap(bitmap);
        setScaleType(ScaleType.MATRIX);
        setBackgroundColor(0xff000000);
        pinch = new ScaleGestureDetector(activity, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScale(ScaleGestureDetector detector) { zoom(zoom * detector.getScaleFactor(), detector.getFocusX(), detector.getFocusY()); return true; }
        });
        touch = new GestureDetector(activity, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent event) { return true; }
            @Override public boolean onScroll(MotionEvent first, MotionEvent now, float dx, float dy) { x -= dx; y -= dy; place(); return true; }
            @Override public boolean onDoubleTap(MotionEvent event) { zoom(zoom > 1.2f ? 1 : 3, event.getX(), event.getY()); return true; }
            @Override public boolean onSingleTapConfirmed(MotionEvent event) { performClick(); close.run(); return true; }
        });
    }

    static void open(Activity activity, Bitmap bitmap, String description) {
        Dialog dialog = new Dialog(activity, android.R.style.Theme_Black_NoTitleBar_Fullscreen);
        ZoomImage view = new ZoomImage(activity, bitmap, dialog::dismiss);
        view.setContentDescription(description + ". Toque para fechar.");
        FrameLayout whole = new FrameLayout(activity);
        whole.addView(view, new FrameLayout.LayoutParams(-1, -1));
        TextView shut = PremiumUi.text(activity, "Fechar", 15, PremiumUi.NAVY_TEXT, true);
        int side = PremiumUi.dp(activity, 18), edge = PremiumUi.dp(activity, 12);
        shut.setGravity(Gravity.CENTER);
        shut.setPadding(side, 0, side, 0);
        shut.setBackground(PremiumUi.touch(activity, PremiumUi.NAVY, 14));
        shut.setOnClickListener(pressed -> dialog.dismiss());
        FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams(-2, PremiumUi.dp(activity, 48), Gravity.TOP | Gravity.END);
        corner.setMargins(edge, edge, edge, edge);
        whole.addView(shut, corner);
        if (Build.VERSION.SDK_INT >= 35) whole.setOnApplyWindowInsetsListener((host, insets) -> {
            android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            corner.setMargins(edge + bars.left, edge + bars.top, edge + bars.right, edge);
            shut.setLayoutParams(corner);
            return insets;
        });
        dialog.setContentView(whole, new ViewGroup.LayoutParams(-1, -1));
        dialog.show();
    }

    private void zoom(float wanted, float focusX, float focusY) {
        float next = Math.max(1, Math.min(8, wanted)), change = next / zoom;
        x = focusX - (focusX - x) * change;
        y = focusY - (focusY - y) * change;
        zoom = next;
        place();
    }

    private void place() {
        float wide = bitmap.getWidth() * base * zoom, high = bitmap.getHeight() * base * zoom;
        x = wide <= getWidth() ? (getWidth() - wide) / 2 : Math.max(getWidth() - wide, Math.min(0, x));
        y = high <= getHeight() ? (getHeight() - high) / 2 : Math.max(getHeight() - high, Math.min(0, y));
        matrix.setScale(base * zoom, base * zoom);
        matrix.postTranslate(x, y);
        setImageMatrix(matrix);
    }

    @Override protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        super.onSizeChanged(width, height, oldWidth, oldHeight);
        base = Math.min(width / (float) bitmap.getWidth(), height / (float) bitmap.getHeight());
        place();
    }

    @Override public boolean performClick() { return super.performClick(); }

    @android.annotation.SuppressLint("ClickableViewAccessibility")
    @Override public boolean onTouchEvent(MotionEvent event) {
        pinch.onTouchEvent(event);
        if (!pinch.isInProgress()) touch.onTouchEvent(event);
        return true;
    }
}
