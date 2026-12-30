package br.com.srstudio.solicitacoes;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** O que o PC mostra para o celular: as listas abertas, o que trocar e o que tirar da loja. O custo nunca vem. */
final class ListBoard {
    static final String GOAL = "sr:", NOTEBOOK = "SR:CADERNO:";

    static final class Item {
        final String id, name, unit, retail, last, lastClub, note, part;
        String promo, club, limit;

        Item(JSONObject row) {
            id = row.optString("id"); name = row.optString("name"); unit = row.optString("unit", "UN"); retail = row.optString("retail");
            last = row.optString("last"); lastClub = row.optString("last_club"); note = row.optString("note"); part = row.optString("part");
            promo = row.optString("promo"); club = row.optString("club"); limit = row.optString("limit");
        }

        /** "Venda 26,90 · última 24,90 · Clube 23,90" */
        String about() {
            StringBuilder made = new StringBuilder(retail.isEmpty() ? "" : "Venda " + retail + ("KG".equals(unit) ? " o kg" : ""));
            if (!last.isEmpty()) made.append(made.length() > 0 ? " · " : "").append("última ").append(last);
            if (!lastClub.isEmpty()) made.append(made.length() > 0 ? " · " : "").append("Clube ").append(lastClub);
            return made.toString();
        }
    }

    static final class Promo {
        final String id, name, days, state, mark, approved, campaign;
        final int waiting;
        final List<Item> items = new ArrayList<>();

        Promo(JSONObject row) {
            id = row.optString("id"); name = row.optString("name"); days = row.optString("days"); state = row.optString("state");
            mark = row.optString("mark"); approved = row.optString("approved"); campaign = row.optString("campaign"); waiting = row.optInt("waiting");
            JSONArray lines = row.optJSONArray("lines");
            for (int i = 0; lines != null && i < lines.length(); i++) if (lines.optJSONObject(i) != null) items.add(new Item(lines.optJSONObject(i)));
        }

        String title() { return days.isEmpty() ? name : name + " · " + days; }

        String label() {
            switch (state) {
                case "preco": return "Falta colocar preço";
                case "aprovar": return "Esperando aprovação";
                case "aprovada": return "Aprovada por " + approved;
                case "salva": return "Planilha pronta no PC";
                default: return "";
            }
        }
    }

    /** Uma parte da planilha, como Limpeza, Economia e Cervejas. {@code tag}: promoção e parte em duas letras, para o pedido da foto. */
    static final class Part {
        final String id, name, tag;
        Part(JSONObject row) { id = row.optString("id"); name = row.optString("name"); tag = row.optString("tag"); }
    }

    static final class Campaign {
        final String id, name, tag;
        final List<Part> parts = new ArrayList<>();

        Campaign(JSONObject row) {
            id = row.optString("id"); name = row.optString("name"); tag = row.optString("tag");
            JSONArray rows = row.optJSONArray("parts");
            for (int i = 0; rows != null && i < rows.length(); i++) if (rows.optJSONObject(i) != null) parts.add(new Part(rows.optJSONObject(i)));
        }

        String tagOf(String part) {
            for (Part one : parts) if (one.id.equals(part)) return one.tag;
            return tag;
        }

        String nameOf(String part) {
            for (Part one : parts) if (one.id.equals(part)) return one.name;
            return "";
        }
    }

    /** Uma cerveja da última promoção, com o preço que ela teve. */
    static final class Beer {
        final String code, name, promo, club, limit;
        Beer(JSONObject row) { code = row.optString("code"); name = row.optString("name"); promo = row.optString("promo"); club = row.optString("club"); limit = row.optString("limit"); }
    }

    static final class Swap {
        final String name, price, before;
        Swap(JSONObject row) { name = row.optString("name"); price = row.optString("price"); before = row.optString("before"); }
    }

    final boolean ready;  // o SR Studio do PC já sabe trabalhar com listas
    final List<Promo> promos = new ArrayList<>();
    final List<Swap> swaps = new ArrayList<>();
    final List<String> ended = new ArrayList<>();
    final List<Campaign> campaigns = new ArrayList<>();
    final List<Beer> beers = new ArrayList<>();
    final String beersFrom;  // "Fim de Semana, 25/12 a 27/12"
    final boolean parts;  // o PC (Beta 2.01) já entende a parte de cada produto

    ListBoard(JSONObject options) {
        ready = options.optInt("montador") > 0;
        JSONArray rows = options.optJSONArray("lists");
        for (int i = 0; rows != null && i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row != null && row.optString("id").matches("[0-9a-f]{12}")) promos.add(new Promo(row));
        }
        rows = options.optJSONArray("swap");
        for (int i = 0; rows != null && i < rows.length(); i++) if (rows.optJSONObject(i) != null) swaps.add(new Swap(rows.optJSONObject(i)));
        rows = options.optJSONArray("ended");
        for (int i = 0; rows != null && i < rows.length(); i++) if (!rows.optString(i).isEmpty()) ended.add(rows.optString(i));
        rows = options.optJSONArray("campaigns_list");
        boolean tagged = false;
        for (int i = 0; rows != null && i < rows.length(); i++) if (rows.optJSONObject(i) != null) {
            Campaign one = new Campaign(rows.optJSONObject(i));
            campaigns.add(one);
            tagged |= !one.tag.isEmpty();
        }
        parts = tagged;
        JSONObject last = options.optJSONObject("beers");
        beersFrom = last == null ? "" : last.optString("where");
        rows = last == null ? null : last.optJSONArray("rows");
        for (int i = 0; rows != null && i < rows.length(); i++) if (rows.optJSONObject(i) != null && !rows.optJSONObject(i).optString("code").isEmpty()) beers.add(new Beer(rows.optJSONObject(i)));
    }

    Promo promo(String id) {
        for (Promo one : promos) if (one.id.equals(id)) return one;
        return null;
    }

    Campaign campaign(String id) {
        for (Campaign one : campaigns) if (one.id.equals(id)) return one;
        return null;
    }

    // ---- Pedidos ------------------------------------------------------------------------
    /** {@code goal}: lista, gondola, precos ou aprovar. {@code group}: a lista a que pertence. {@code date}: a validade, ou a marca do que foi aprovado. */
    static JSONObject order(String id, String goal, String title, String group, String campaign, String date, long size) throws Exception {
        JSONObject params = new JSONObject().put("campaign_id", GOAL + goal).put("city", campaign).put("date", StudioJob.clean(date, 60)).put("model", "original").put("note", group);
        return new JSONObject().put("id", id).put("kind", "flyer").put("title", StudioJob.clean(title, 120)).put("params", params)
            .put("file", new JSONObject().put("name", "lista.xlsx").put("type", StudioJob.XLSX).put("size", size));
    }

    /** {@code tag}: em qual promoção e parte a folha entra; vazio quando o PC ainda não separa. */
    static JSONObject notebook(String id, String title, String group, String tag, long size) throws Exception {
        return StudioJob.photo(id, title, NOTEBOOK + group + (tag.isEmpty() ? "" : ":" + tag), false, size);
    }

    /** O preço que a pessoa digitou, do jeito que o PC lê; vazio fica vazio. */
    static String price(String typed) throws IllegalArgumentException {
        if (typed.trim().isEmpty()) return "";
        String plain = FlashOffer.plainPrice(typed);
        if (plain.isEmpty()) throw new IllegalArgumentException("Confira o preço " + typed.trim() + ".");
        return plain;
    }

    // ---- Avisos ----------------------------------------------------------------------------
    /** O que avisar agora, olhando o que já foi visto. {@code seen} é atualizado; na primeira vez só anota, sem avisar. */
    static List<String> news(ListBoard board, List<StudioJob> jobs, JSONObject seen, boolean prices, boolean approve) throws Exception {
        boolean first = !seen.has("jobs");
        JSONObject oldJobs = first ? new JSONObject() : seen.getJSONObject("jobs"), oldLists = seen.optJSONObject("lists") == null ? new JSONObject() : seen.optJSONObject("lists");
        JSONObject nowJobs = new JSONObject(), nowLists = new JSONObject();
        List<String> found = new ArrayList<>();
        for (StudioJob job : jobs) {
            nowJobs.put(job.id, job.status);
            if (!first && job.mine && !job.waiting() && !"canceled".equals(job.status) && !job.status.equals(oldJobs.optString(job.id)))
                found.add(job.title + ": " + (job.message.isEmpty() ? job.label() : job.message));
        }
        for (Promo one : board.promos) {
            nowLists.put(one.id, one.state);
            if (first || one.state.equals(oldLists.optString(one.id))) continue;
            if (prices && "preco".equals(one.state)) found.add(one.title() + ": falta colocar preço.");
            else if (approve && "aprovar".equals(one.state)) found.add(one.title() + ": pronta para aprovar.");
            else if (prices && "aprovada".equals(one.state)) found.add(one.title() + ": " + one.label().toLowerCase(new java.util.Locale("pt", "BR")) + ".");
        }
        seen.put("jobs", nowJobs).put("lists", nowLists);
        return found;
    }
}
