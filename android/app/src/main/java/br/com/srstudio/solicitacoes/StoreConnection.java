package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.text.InputFilter;
import android.text.InputType;
import android.widget.EditText;

/** A ligação deste aparelho com o PC da loja: a mesma no início e nos ajustes. */
final class StoreConnection {
    interface Save { void accept(String value); }

    private StoreConnection() { }

    static void ask(Activity screen, Runnable readQr, Save save) {
        EditText input = new EditText(screen);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        input.setHint("Código da conexão");
        input.setText(preferences(screen).getString("connection", ""));
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(512)});
        AlertDialog dialog = new AlertDialog.Builder(screen)
            .setTitle("Conexão com o PC")
            .setMessage("No SR Studio do PC, abra Solicitações Android e copie a conexão HTTPS da loja.")
            .setView(ScreenUi.inDialog(input))
            .setNegativeButton("Cancelar", null)
            .setNeutralButton("Ler QR", (d, w) -> readQr.run())
            .setPositiveButton("Salvar", null)
            .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            try {
                save.accept(input.getText().toString().trim());
                dialog.dismiss();
            } catch (IllegalArgumentException error) {
                input.setError(error.getMessage());
            }
        }));
        dialog.show();
    }

    /** Guarda a conexão. Devolve verdadeiro quando ela mudou: a conta sai e a pessoa entra de novo. */
    static boolean save(Context context, String value, boolean waiting, Runnable keepDraft) {
        SharedPreferences preferences = preferences(context);
        PosterApi next = new PosterApi(value);
        if (!next.cloud()) throw new IllegalArgumentException("Use a conexão HTTPS da loja para acessar sua conta.");
        String destination = preferences.getString("pending_destination", "");
        if (waiting && !destination.isEmpty() && !destination.equals(next.destination())) {
            throw new IllegalArgumentException("Reenvie ou descarte o pedido pendente antes de mudar de destino.");
        }
        boolean changed = !preferences.getString("connection", "").equals(value);
        if (changed) {
            keepDraft.run();
            try { MobileSession.signOut(context); }
            catch (Exception error) { throw new IllegalArgumentException("Não foi possível trocar a conexão com segurança."); }
        }
        preferences.edit().putString("connection", value).commit();
        return changed;
    }

    /** Como a conexão aparece na tela; vazio quando ainda não foi configurada. */
    static String shown(Context context) {
        try {
            PosterApi api = new PosterApi(preferences(context).getString("connection", ""));
            return (api.cloud() ? "Pela internet · " : "Pela rede da loja · ") + api.address();
        } catch (IllegalArgumentException missing) { return ""; }
    }

    private static SharedPreferences preferences(Context context) {
        return context.getSharedPreferences("poster_requests", Context.MODE_PRIVATE);
    }
}
