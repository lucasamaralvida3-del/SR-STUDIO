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
    private static final Pattern HTTPS_CONNECTION = Pattern.compile(
        "(https://[A-Za-z0-9.-]+(?::([0-9]{1,5}))?)(/functions/v1/sr-relay)?/([0-9a-f]{24})/([A-Za-z0-9_-]{43})");
    private final String address;
    private final String code;
    private final String endpoint;
    private final boolean cloud;

    PosterApi(String connection) {
        Matcher remote = HTTPS_CONNECTION.matcher(connection.trim());
        if (remote.matches()) {
            if (remote.group(2) != null) {
                int port = Integer.parseInt(remote.group(2));
                if (port == 0 || port > 65535) {
                    throw new IllegalArgumentException("Porta HTTPS inválida.");
                }
            }
            cloud = true;
            address = remote.group(1);
            endpoint = address.toLowerCase(java.util.Locale.ROOT) + (remote.group(3) == null ? "" : remote.group(3))
                + "/v1/stores/" + remote.group(4);
            code = remote.group(5);
            return;
        }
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
        cloud = false;
        address = match.group(1) + ":" + port;
        endpoint = "http://" + address;
        code = match.group(3);
    }

    String address() {
        return address;
    }

    String destination() {
        return endpoint;
    }

    boolean cloud() {
        return cloud;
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
                return new Result(false, http == 400 || http == 403 || http == 409 || http == 413,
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
            if (http == 403) {
                throw new IllegalArgumentException("Seu acesso não inclui os cartazes. Fale com quem cuida das contas da loja.");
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

    JSONObject login(String username, String password) throws Exception {
        if (!cloud) throw new IllegalArgumentException("O login da loja requer a conexão HTTPS do PC.");
        HttpURLConnection connection = open("/v1/auth/login", false);
        try {
            byte[] payload = new JSONObject().put("username", username).put("password", password).put("persistent", true)
                .toString().getBytes(StandardCharsets.UTF_8);
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            connection.setDoOutput(true);
            connection.setFixedLengthStreamingMode(payload.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(payload);
            }
            int http = connection.getResponseCode();
            try (InputStream input = http == 200 ? connection.getInputStream() : connection.getErrorStream()) {
                JSONObject result = input == null ? new JSONObject() : read(input);
                if (http == 200 && result.optString("token").length() == 43) return result;
                if (http == 401) throw new IllegalArgumentException("Usuário ou senha inválidos.");
                throw new IllegalStateException(result.optString("error", "Login indisponível. Tente novamente."));
            }
        } finally {
            connection.disconnect();
        }
    }

    /** A conta como está agora no servidor, ou nulo se a sessão terminou. */
    JSONObject session() throws Exception {
        HttpURLConnection connection = connect("/v1/auth/session");
        try {
            int status = connection.getResponseCode();
            if (status == 401) return null;
            if (status != 200) throw new IllegalStateException("Não foi possível conferir a sessão.");
            try (InputStream input = connection.getInputStream()) { return read(input); }
        } finally { connection.disconnect(); }
    }

    /** Quem fez o quê, do mais novo para o mais antigo. {@code before} é o último número já visto. */
    org.json.JSONArray log(long before) throws Exception {
        return ask("GET", "/v1/log" + (before > 0 ? "?before=" + before : ""), null).getJSONArray("log");
    }

    /** Pedido com a conta da loja. A recusa vem com as palavras do servidor. */
    JSONObject ask(String method, String path, JSONObject body) throws Exception {
        if (!cloud) throw new IllegalArgumentException("Esta parte precisa da conexão HTTPS da loja.");
        HttpURLConnection connection = connect(path);
        try {
            connection.setReadTimeout(20000);
            connection.setRequestMethod(method);
            if (body != null) {
                byte[] payload = body.toString().getBytes(StandardCharsets.UTF_8);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                connection.setDoOutput(true);
                connection.setFixedLengthStreamingMode(payload.length);
                try (OutputStream output = connection.getOutputStream()) { output.write(payload); }
            }
            int http = connection.getResponseCode();
            boolean good = http >= 200 && http < 300;
            JSONObject answer;
            try (InputStream input = good ? connection.getInputStream() : connection.getErrorStream()) {
                answer = input == null ? new JSONObject() : read(input);
            }
            if (good) return answer;
            if (http == 401) throw new IllegalArgumentException("Sua sessão terminou. Saia e entre de novo na conta.");
            if (http == 404) throw new IllegalStateException("O servidor da loja ainda não tem esta parte.");
            throw new IllegalStateException(answer.optString("error", "Não deu certo agora. Tente de novo."));
        } finally { connection.disconnect(); }
    }

    void logout(String sessionToken) throws Exception {
        HttpURLConnection connection = open("/v1/auth/logout", false);
        try {
            connection.setRequestMethod("POST");
            connection.setRequestProperty("X-SR-Session", sessionToken);
            int status = connection.getResponseCode();
            if (status != 200 && status != 401) throw new IllegalStateException("Saída pendente.");
        } finally { connection.disconnect(); }
    }

    String diagnose() throws Exception {
        catalog(false);
        HttpURLConnection connection = connect("/v1/capabilities");
        try {
            int http = connection.getResponseCode();
            if (http == 404 || http == 501) {
                return "Catálogo disponível. O servidor usa o protocolo básico compatível.";
            }
            if (http == 401) {
                throw new IllegalArgumentException("O código expirou. Copie a conexão atual no SR Studio do PC.");
            }
            if (http != 200) {
                return "Catálogo disponível. Não foi possível consultar as capacidades do servidor.";
            }
            try (InputStream input = connection.getInputStream()) {
                return describeCapabilities(read(input));
            }
        } finally {
            connection.disconnect();
        }
    }

    static String describeCapabilities(JSONObject capabilities) {
        if (capabilities.optInt("protocol") != 1) {
            return "Catálogo disponível. Confira a compatibilidade de versões no SR Studio do PC.";
        }
        return "Catálogo disponível. Protocolo 1 confirmado pelo SR Studio do PC.";
    }

    private HttpURLConnection connect(String path) throws Exception {
        if (MobileSession.token.isEmpty()) {
            throw new IllegalStateException("Entre na sua conta para continuar.");
        }
        return open(path, true);
    }

    /** Manda o arquivo para o endereço assinado que a própria loja devolveu. */
    void upload(String url, String type, byte[] data, Progress progress) throws Exception {
        if (!url.startsWith(address.toLowerCase(java.util.Locale.ROOT) + "/")) throw new IllegalStateException("O servidor mandou um endereço inválido.");
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(10000);
        connection.setReadTimeout(60000);
        connection.setInstanceFollowRedirects(false);
        try {
            connection.setRequestMethod("PUT");
            connection.setRequestProperty("Content-Type", type);
            connection.setDoOutput(true);
            connection.setFixedLengthStreamingMode(data.length);
            try (OutputStream output = connection.getOutputStream()) {
                for (int at = 0; at < data.length; at += 65536) {
                    output.write(data, at, Math.min(65536, data.length - at));
                    progress.update(Math.min(100, (at + 65536L) * 100 / data.length));
                }
            }
            int http = connection.getResponseCode();
            if (http < 200 || http >= 300) throw new IllegalStateException("O arquivo não chegou inteiro. Tente de novo.");
        } finally { connection.disconnect(); }
    }

    /** Encartes da loja, do mais novo para o mais antigo: os aprovados e, para quem fez ou aprova, os que ainda esperam. */
    java.util.List<FlyerFiles.Flyer> flyers() throws Exception {
        java.util.List<FlyerFiles.Flyer> all = flyers("/v1/flyers/all");
        return all != null ? all : flyers("/v1/flyers");
    }

    private java.util.List<FlyerFiles.Flyer> flyers(String path) throws Exception {
        if (!cloud) throw new IllegalArgumentException("Os encartes precisam da conexão HTTPS da loja.");
        HttpURLConnection connection = connect(path);
        try {
            connection.setReadTimeout(20000);
            int http = connection.getResponseCode();
            if (http == 404 && path.endsWith("/all")) return null;  // servidor de antes da aprovação
            if (http == 401) throw new IllegalArgumentException("Sua sessão terminou. Saia e entre de novo na conta.");
            if (http == 403) throw new IllegalArgumentException("Seu acesso não inclui os encartes. Fale com quem cuida das contas da loja.");
            if (http == 404) throw new IllegalStateException("O servidor da loja ainda não tem a área de encartes.");
            if (http != 200) throw new IllegalStateException("Encartes indisponíveis agora. Tente de novo.");
            try (InputStream input = connection.getInputStream()) {
                return FlyerFiles.parse(read(input), address.toLowerCase(java.util.Locale.ROOT));
            }
        } finally { connection.disconnect(); }
    }

    /** O que mostrar quando não deu certo: as nossas palavras, nunca o texto em inglês do Android. */
    static String words(Exception error) {
        String said = error.getMessage();
        boolean ours = error instanceof IllegalArgumentException || error instanceof IllegalStateException
            || error.getClass() == java.io.IOException.class && said != null && said.matches("(?s)\\p{Lu}.*[.]") && !said.matches("(?i).*(unexpected|connection|failed|stream|host).*");
        return ours && said != null ? said : "Sem acesso à internet. Confira a conexão e tente de novo.";
    }

    interface Progress { void update(long bytes); }

    /** Baixa uma página inteira ou nada. O endereço já vem assinado e expira sozinho. */
    static void download(FlyerFiles.Page page, java.io.File target, Progress progress) throws Exception {
        if (target.isFile() && target.length() == page.size) {
            progress.update(page.size);
            return;
        }
        java.io.File part = new java.io.File(target.getPath() + ".part");
        HttpURLConnection connection = (HttpURLConnection) new URL(page.url).openConnection();
        connection.setConnectTimeout(10000);
        connection.setReadTimeout(30000);
        connection.setInstanceFollowRedirects(false);
        boolean complete = false;
        try {
            if (connection.getResponseCode() != 200) throw new java.io.IOException("Não foi possível baixar a página. Atualize a lista.");
            long total = 0;
            try (InputStream input = connection.getInputStream(); OutputStream output = new java.io.FileOutputStream(part)) {
                byte[] buffer = new byte[65536];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    total += count;
                    if (total > page.size) throw new java.io.IOException("A página recebida é maior que o esperado.");
                    output.write(buffer, 0, count);
                    progress.update(total);
                }
            }
            if (total != page.size || !part.renameTo(target)) throw new java.io.IOException("A página chegou incompleta. Tente de novo.");
            complete = true;
        } finally {
            connection.disconnect();
            if (!complete) part.delete();
        }
    }

    private HttpURLConnection open(String path, boolean authenticated) throws Exception {
        URL url = new URL(endpoint + path);
        HttpURLConnection connection = (HttpURLConnection) (
            cloud ? url.openConnection() : url.openConnection(java.net.Proxy.NO_PROXY));
        connection.setConnectTimeout(5000);
        connection.setReadTimeout(10000);
        connection.setInstanceFollowRedirects(false);
        connection.setRequestProperty("Authorization", "Bearer " + code);
        if (authenticated) connection.setRequestProperty("X-SR-Session", MobileSession.token);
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
