package br.com.srstudio.solicitacoes;

final class MobileSession {
    static String token = "";
    static String displayName = "";
    private MobileSession() { }
    static void clear() {
        token = "";
        displayName = "";
    }
}
