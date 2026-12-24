package br.com.srstudio.solicitacoes;

import static org.junit.Assert.assertEquals;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.text.InputType;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.junit.Test;
import org.junit.runner.RunWith;

/** O que a pessoa digita chega como ela digitou: vírgula no preço e senha à mostra quando pedida. */
@RunWith(AndroidJUnit4.class)
public final class TypingDeviceTest {
    private final Instrumentation tools = InstrumentationRegistry.getInstrumentation();
    private final Context context = tools.getTargetContext();

    @Test public void commaStaysInThePrice() {
        tools.runOnMainSync(() -> {
            EditText field = new EditText(context);
            field.setSingleLine(true);
            field.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
            PremiumUi.decimal(field);
            field.setFilters(new android.text.InputFilter[] {new android.text.InputFilter.LengthFilter(10)});
            for (String key : "R$ 12,90".split("")) field.append(key);
            assertEquals("12,90", field.getText().toString());
            assertEquals(InputType.TYPE_CLASS_NUMBER, field.getInputType() & InputType.TYPE_MASK_CLASS);
        });
    }

    @Test public void passwordIsShownAndHidden() {
        context.getSharedPreferences("sr_secure_session", Context.MODE_PRIVATE).edit().clear().commit();
        MobileSession.clearActive(context);
        Activity login = tools.startActivitySync(new Intent(context, LoginActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        tools.runOnMainSync(() -> {
            View root = login.getWindow().getDecorView();
            EditText password = (EditText) find(root, "Sua senha");
            find(root, "Mostrar").performClick();
            assertEquals(InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD, password.getInputType() & InputType.TYPE_MASK_VARIATION);
            find(root, "Ocultar").performClick();
            assertEquals(InputType.TYPE_TEXT_VARIATION_PASSWORD, password.getInputType() & InputType.TYPE_MASK_VARIATION);
            login.finish();
        });
    }

    private static TextView find(View view, String words) {
        if (view instanceof TextView) {
            TextView text = (TextView) view;
            if (words.contentEquals(text.getText()) || text.getHint() != null && words.contentEquals(text.getHint())) return text;
        }
        if (view instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) view).getChildCount(); i++) {
            TextView found = find(((ViewGroup) view).getChildAt(i), words);
            if (found != null) return found;
        }
        return null;
    }
}
