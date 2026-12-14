package br.com.srstudio.solicitacoes;

import org.json.JSONObject;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Scanner;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class PosterApi {
    private static final Pattern CONNECTION = Pattern.compile(
        "([0-9]{1,3}(?:\\.[0-9]{1,3}){3}):([0-9]{1,5})/([A-Za-z0-9_-]{24})");
    private final String address;
    private final String code;

    PosterApi(String connection) {
        Matcher match = CONNECTION.matcher(connection.trim());
        if (!match.matches()) {
            throw new IllegalArgumentException("Cole a conexão exibida no SR Studio do PC.");
        }
        String[] ip = match.group(1).split("\\.");
        for (String part : ip) {
            int value = Integer.parseInt(part);
            if (value > 255 || !part.equals(String.valueOf(value))) {
                throw new IllegalArgumentException("Endereço IPv4 do PC inválido.");
            }
        }
        int network = Integer.parseInt(ip[0]);
        int subnet = Integer.parseInt(ip[1]);
        int port = Integer.parseInt(match.group(2));
        boolean privateNetwork = network == 10 || (network == 172 && subnet >= 16 && subnet <= 31)
            || (network == 192 && subnet == 168);
        if (!privateNetwork || port == 0 || port > 65535) {
            throw new IllegalArgumentException("Use o endereço do PC na rede local.");
        }
        address = match.group(1) + ":" + port;
        code = match.group(3);
    }

    String address() {
        return address;
    }

    Result submit(JSONObject order) throws Exception {
        HttpURLConnection connection = connect("/v1/poster-requests");
        try {
            byte[] payload = order.toString().getBytes(StandardCharsets.UTF_8);
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            connection.setDoOutput(true);
            connection.setFixedLengthStreamingMode(payload.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(payload);
            }
            int http = connection.getResponseCode();
            boolean success = http == 200 || http == 201;
            try (InputStream input = success ? connection.getInputStream() : connection.getErrorStream()) {
                if (input == null) {
                    return new Result(false, false, "O PC devolveu uma resposta inesperada.");
                }
                JSONObject response = read(input);
                if (success && order.getString("id").equals(response.optString("id"))
                    && !response.optString("status").isEmpty()) {
                    return new Result(true, false, response.getString("status"));
                }
                return new Result(false, http == 400 || http == 409 || http == 413,
                    response.optString("error", "O PC devolveu uma resposta inesperada."));
            }
        } finally {
            connection.disconnect();
        }
    }

    JSONObject catalog(boolean wholesale) throws Exception {
        HttpURLConnection connection = connect(wholesale ? "/v1/poster-catalog/wholesale" : "/v1/poster-catalog/promotions");
        try {
            int http = connection.getResponseCode();
            if (http == 404 || http == 501) {
                throw new IllegalArgumentException("Atualize o SR Studio do PC para usar as listas importadas.");
            }
            if (http == 401) {
                throw new IllegalArgumentException("O código expirou. Copie a conexão atual no SR Studio do PC.");
            }
            if (http != 200) {
                throw new IllegalStateException("Catálogo indisponível.");
            }
            try (InputStream input = connection.getInputStream()) {
                return read(input);
            }
        } finally {
            connection.disconnect();
        }
    }

    private HttpURLConnection connect(String path) throws Exception {
        URL endpoint = new URL("http://" + address + path);
        HttpURLConnection connection = (HttpURLConnection) endpoint.openConnection(java.net.Proxy.NO_PROXY);
        connection.setConnectTimeout(5000);
        connection.setReadTimeout(10000);
        connection.setInstanceFollowRedirects(false);
        connection.setRequestProperty("Authorization", "Bearer " + code);
        return connection;
    }

    private JSONObject read(InputStream input) throws Exception {
        try (Scanner scanner = new Scanner(input, StandardCharsets.UTF_8.name())) {
            scanner.useDelimiter("\\A");
            return new JSONObject(scanner.hasNext() ? scanner.next() : "{}");
        }
    }

    static final class Result {
        final boolean received;
        final boolean correctForm;
        final String message;

        Result(boolean received, boolean correctForm, String message) {
            this.received = received;
            this.correctForm = correctForm;
            this.message = message;
        }
    }
}
