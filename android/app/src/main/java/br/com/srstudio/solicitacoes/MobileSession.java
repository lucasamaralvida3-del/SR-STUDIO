package br.com.srstudio.solicitacoes;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.Key;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.spec.GCMParameterSpec;

final class MobileSession {
    private static final String KEY_ALIAS = "srstudio-mobile-session-v1";
    private static final String ACTIVE = "active";
    private static final String PENDING_LOGOUT = "pending_logout";
    static String token = "";
    static String displayName = "";
    static String username = "";
    static String connection = "";
    static String role = "";
    private static JSONObject permissions;
    static long lastValidationMs;

    private MobileSession() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("sr_secure_session", Context.MODE_PRIVATE);
    }

    private static Key key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        Key existing = store.getKey(KEY_ALIAS, null);
        if (existing != null) return existing;
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(new KeyGenParameterSpec.Builder(KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true).build());
        return generator.generateKey();
    }

    private static String seal(JSONObject data) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key());
        byte[] encrypted = cipher.doFinal(data.toString().getBytes(StandardCharsets.UTF_8));
        return Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP) + "."
            + Base64.encodeToString(encrypted, Base64.NO_WRAP);
    }

    private static JSONObject open(String saved) throws Exception {
        String[] parts = saved.split("\\.", -1);
        if (parts.length != 2) throw new IllegalArgumentException("Sessão local inválida.");
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key(),
            new GCMParameterSpec(128, Base64.decode(parts[0], Base64.NO_WRAP)));
        byte[] plain = cipher.doFinal(Base64.decode(parts[1], Base64.NO_WRAP));
        return new JSONObject(new String(plain, StandardCharsets.UTF_8));
    }

    static synchronized void save(Context context, JSONObject login, String storeConnection) throws Exception {
        String savedToken = login.optString("token");
        String savedName = login.optString("display_name");
        String savedUser = login.optString("username");
        if (!savedToken.matches("[A-Za-z0-9_-]{43}") || savedName.isEmpty() || savedUser.isEmpty()) {
            throw new IllegalArgumentException("O servidor não confirmou a sessão.");
        }
        JSONObject data = new JSONObject().put("token", savedToken).put("display_name", savedName)
            .put("username", savedUser).put("connection", storeConnection)
            .put("role", login.optString("role")).put("permissions", login.optJSONObject("permissions"));
        if (!prefs(context).edit().putString(ACTIVE, seal(data)).commit()) {
            throw new IllegalStateException("Não foi possível proteger a sessão neste aparelho.");
        }
        token = savedToken;
        displayName = savedName;
        username = savedUser;
        connection = storeConnection;
        role = login.optString("role");
        permissions = login.optJSONObject("permissions");
        lastValidationMs = 0;
    }

    /** O que o servidor respondeu agora sobre esta conta. Devolve se mudou alguma coisa que aparece na tela. */
    static synchronized boolean refresh(Context context, JSONObject answer) {
        if (token.isEmpty() || !username.equals(answer.optString("username"))) return false;
        JSONObject fresh = answer.optJSONObject("permissions");
        String name = answer.optString("display_name", displayName);
        boolean changed = !name.equals(displayName) || !answer.optString("role").equals(role)
            || !String.valueOf(fresh).equals(String.valueOf(permissions));
        if (!changed) return false;
        try {
            save(context, new JSONObject().put("token", token).put("display_name", name).put("username", username)
                .put("role", answer.optString("role")).put("permissions", fresh), connection);
            return true;
        } catch (Exception ignored) { return false; }
    }

    /** Esconder um botão é só conforto: quem barra de verdade é o servidor. */
    static boolean can(String permission) { return allowed(permissions, permission); }

    static boolean allowed(JSONObject given, String permission) {
        // Servidor antigo não manda as permissões: vale o que o aplicativo já fazia.
        if (given == null) return "posters".equals(permission) || "flyers_view".equals(permission);
        return given.optBoolean(permission, false);
    }

    static String level() {
        switch (role) {
            case "owner": return "Dono";
            case "manager": return "Gestor";
            case "designer": return "Encartes";
            case "publisher": return "Divulgação";
            case "operator": return "Operador";
            default: return "";
        }
    }

    static synchronized boolean restore(Context context) {
        if (!token.isEmpty()) return true;
        String saved = prefs(context).getString(ACTIVE, "");
        if (saved.isEmpty()) return false;
        try {
            JSONObject data = open(saved);
            String activeConnection = context.getSharedPreferences("poster_requests", Context.MODE_PRIVATE)
                .getString("connection", "");
            String candidate = data.getString("token");
            if (!candidate.matches("[A-Za-z0-9_-]{43}") || !activeConnection.equals(data.getString("connection"))) {
                throw new IllegalArgumentException("Conexão da loja alterada.");
            }
            token = candidate;
            displayName = data.getString("display_name");
            username = data.getString("username");
            connection = activeConnection;
            role = data.optString("role");
            permissions = data.optJSONObject("permissions");
            return true;
        } catch (Exception invalid) {
            clearActive(context);
            return false;
        }
    }

    static synchronized void clearActive(Context context) {
        prefs(context).edit().remove(ACTIVE).commit();
        token = "";
        displayName = "";
        username = "";
        connection = "";
        role = "";
        permissions = null;
        lastValidationMs = 0;
    }

    static synchronized void signOut(Context context) throws Exception {
        SentFlyer.forget(context.getFilesDir());  // as planilhas guardadas são de quem estava usando
        if (!token.isEmpty()) {
            JSONObject pending = new JSONObject().put("token", token).put("connection", connection);
            if (!prefs(context).edit().putString(PENDING_LOGOUT, seal(pending)).commit()) {
                throw new IllegalStateException("Não foi possível registrar a saída da conta.");
            }
        }
        clearActive(context);
    }

    static synchronized JSONObject pendingLogout(Context context) {
        String saved = prefs(context).getString(PENDING_LOGOUT, "");
        if (saved.isEmpty()) return null;
        try { return open(saved); }
        catch (Exception ignored) {
            prefs(context).edit().remove(PENDING_LOGOUT).apply();
            return null;
        }
    }

    static synchronized void finishLogout(Context context, String revokedToken) {
        JSONObject pending = pendingLogout(context);
        if (pending != null && revokedToken.equals(pending.optString("token"))) {
            prefs(context).edit().remove(PENDING_LOGOUT).apply();
        }
    }
}
