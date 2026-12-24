package br.com.srstudio.solicitacoes;

import java.text.Normalizer;
import java.util.Locale;

/** O que a pessoa digitou na oferta relâmpago. Sem dependência do Android, para poder ser testado. */
final class FlashOffer {
    static final String[] UNITS = {"UN", "KG", "CX", "PCT", "DZ", "L"};

    String name = "", unit = "UN", date = "";
    int cents = -1, oldCents = -1;
    int hour = 18, minute = 0;

    /** "49,9", "49.90", "R$ 1.299,00" ou "5" em centavos; -1 se não for um preço. */
    static int parsePrice(String typed) {
        String text = typed == null ? "" : typed.replaceAll("(?i)r\\$|\\s", "");
        if (text.indexOf(',') >= 0) text = text.replace(".", "").replace(',', '.');
        else if (text.matches("\\d{1,3}(\\.\\d{3})+")) text = text.replace(".", "");
        if (!text.matches("\\d{1,5}(\\.\\d{1,2})?")) return -1;
        String[] parts = text.split("\\.");
        int cents = parts.length == 1 ? 0 : Integer.parseInt(parts[1].length() == 1 ? parts[1] + "0" : parts[1]);
        int value = Integer.parseInt(parts[0]) * 100 + cents;
        return value > 0 ? value : -1;
    }

    /** O preço digitado do jeito que o PC aceita: "R$ 1.299,9" vira "1299,90". Vazio se não for um preço. */
    static String plainPrice(String typed) {
        int cents = parsePrice(typed);
        return cents < 0 ? "" : whole(cents) + decimals(cents);
    }

    static String whole(int cents) { return String.valueOf(cents / 100); }

    static String decimals(int cents) { return String.format(Locale.ROOT, ",%02d", cents % 100); }

    String untilText() { return "SÓ ATÉ " + hour + "H" + (minute == 0 ? "" : String.format(Locale.ROOT, "%02d", minute)); }

    /** O que falta para a arte ficar pronta, ou vazio. */
    String missing(boolean photo) {
        if (!photo) return "Escolha a foto do produto.";
        if (name.trim().isEmpty()) return "Escreva o nome do produto.";
        if (cents < 0) return "Digite o preço da oferta, por exemplo 19,90.";
        if (oldCents >= 0 && oldCents <= cents) return "O preço antigo precisa ser maior que o da oferta.";
        return "";
    }

    int percentOff() { return oldCents > cents && cents > 0 ? Math.round((oldCents - cents) * 100f / oldCents) : 0; }

    String fileName(String extension) {
        String clean = Normalizer.normalize(name, Normalizer.Form.NFC).replaceAll("[^\\p{L}\\p{N} _-]+", " ").replaceAll("\\s+", " ").trim();
        if (clean.length() > 50) clean = clean.substring(0, 50).trim();
        return "Oferta relampago " + (clean.isEmpty() ? "SR" : clean) + extension;
    }
}
