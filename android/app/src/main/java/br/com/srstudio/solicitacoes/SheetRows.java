package br.com.srstudio.solicitacoes;

import org.xml.sax.Attributes;
import org.xml.sax.InputSource;
import org.xml.sax.helpers.DefaultHandler;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.StringReader;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

import javax.xml.parsers.SAXParserFactory;

/** Os produtos da planilha, só para a pessoa escolher pelo nome. Quem monta continua sendo o PC, que confere cada linha pelo {@link #mark}. */
final class SheetRows {
    static final class Row {
        final int number, section;
        final String name, price;
        Row(int number, String name, String price, int section) { this.number = number; this.name = name; this.price = price; this.section = section; }
    }

    private static final Set<String> NAMES = new HashSet<>(Arrays.asList("PRODUTO", "PRODUTOS", "ITEM", "DESCRICAO", "NOME", "DESCRICAO PRODUTO", "MERCADORIA", "MERCADORIAS", "DESCRICAO DO PRODUTO", "DESCRICAO DO ITEM", "NOME DO PRODUTO"));
    private static final Set<String> PROMO = new HashSet<>(Arrays.asList("PROMOCAO", "PRECO PROMOCAO", "PRECO PROMO", "PRECO", "OFERTA", "PRECO OFERTA", "PRECO DE OFERTA", "PRECO PROMOCIONAL", "PRECO POR", "POR", "VALOR", "VALOR PROMOCAO", "VALOR OFERTA", "PROMO", "PRECO DA PROMOCAO", "PRECO DA OFERTA", "VALOR PROMOCIONAL"));
    private static final Set<String> CLUB = new HashSet<>(Arrays.asList("APP", "PRECO APP", "CLUBE", "PRECO CLUBE", "CLUBE SR", "PRECO CLUBE SR", "PRECO NO CLUBE"));
    private static final int LARGEST = 40 * 1024 * 1024;

    private static final Set<String> COMMON = new HashSet<>(Arrays.asList("OFERTA", "OFERTAS", "PROMOCAO", "PROMOCOES", "DA", "DAS", "DO", "DOS", "DE", "A", "E", "O", "ATE", "DIA", "SANJU", "SANTA", "JULIANA", "NOVA", "PONTE", "STA", "N", "SR"));

    final List<Row> rows = new ArrayList<>();
    /** Os enunciados que têm produto, pelo número em {@link Row#section}, com o nome curto que o PC também mostra. */
    final TreeMap<Integer, String> sections = new TreeMap<>();
    /** Existe a coluna PROMOÇÃO em toda a planilha; sem ela, o aviso de preço em branco não faz sentido. */
    boolean promo;

    private SheetRows() { }

    int blank() {
        int count = 0;
        for (Row row : rows) if (promo && row.price.isEmpty()) count++;
        return count;
    }

    static String plain(String value) { return Normalizer.normalize(value.toUpperCase(Locale.ROOT), Normalizer.Form.NFD); }

    /** A mesma conta do PC ({@code name_mark}): letras sem acento e números. */
    static char mark(String name) {
        int sum = 0;
        for (char one : plain(name).toCharArray()) if (one >= 'A' && one <= 'Z' || one >= '0' && one <= '9') sum += one;
        return "0123456789abcdefghijklmnopqrstuvwxyz".charAt(sum % 36);
    }

    List<Row> of(int section) {
        List<Row> found = new ArrayList<>();
        for (Row row : rows) if (row.section == section) found.add(row);
        return found;
    }

    /** "OFERTAS DA LIMPEZA SANJU 14 A 15/12/2026" vira "Limpeza", como no PC ({@code section_label}). */
    static String label(String title) {
        StringBuilder made = new StringBuilder();
        for (String word : title.split("[^\\p{L}]+")) if (!word.isEmpty() && !COMMON.contains(header(word)))
            made.append(made.length() == 0 ? "" : " ").append(word.substring(0, 1).toUpperCase(Locale.ROOT)).append(word.substring(1).toLowerCase(Locale.ROOT));
        return made.length() == 0 ? "Ofertas" : made.toString();
    }

    /** Para procurar sem ligar para acento nem maiúscula. */
    static String search(String value) { return header(value); }

    private static String header(String value) {
        StringBuilder made = new StringBuilder();
        for (char one : plain(value).toCharArray()) {
            if (one >= 'A' && one <= 'Z' || one >= '0' && one <= '9') made.append(one);
            else if (Character.getType(one) != Character.NON_SPACING_MARK) made.append(' ');
        }
        return made.toString().trim().replaceAll(" +", " ");
    }

    static SheetRows read(byte[] file) throws Exception {
        Map<String, byte[]> parts = new HashMap<>();
        int total = 0;
        try (ZipInputStream zip = new ZipInputStream(new ByteArrayInputStream(file))) {
            for (ZipEntry entry; (entry = zip.getNextEntry()) != null; ) {
                String name = entry.getName();
                if (!name.equals("xl/workbook.xml") && !name.equals("xl/_rels/workbook.xml.rels") && !name.equals("xl/sharedStrings.xml") && !name.startsWith("xl/worksheets/sheet")) continue;
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                byte[] buffer = new byte[65536];
                for (int count; (count = zip.read(buffer)) != -1; ) {
                    if ((total += count) > LARGEST) throw new IOException("Planilha grande demais.");
                    output.write(buffer, 0, count);
                }
                parts.put(name, output.toByteArray());
            }
        }
        List<String> shared = parts.containsKey("xl/sharedStrings.xml") ? strings(parts.get("xl/sharedStrings.xml")) : new ArrayList<>();
        for (String sheet : sheets(parts)) {
            SheetRows found = pick(cells(parts.get(sheet), shared));
            if (!found.rows.isEmpty()) return found;  // a primeira aba que traz produtos, como no PC
        }
        return new SheetRows();
    }

    /** As abas na ordem em que aparecem no Excel. */
    private static List<String> sheets(Map<String, byte[]> parts) throws Exception {
        List<String> ids = new ArrayList<>(), found = new ArrayList<>();
        Map<String, String> where = new HashMap<>();
        if (parts.containsKey("xl/workbook.xml")) parse(parts.get("xl/workbook.xml"), new DefaultHandler() {
            @Override public void startElement(String space, String local, String name, Attributes given) { if (tag(name).equals("sheet")) ids.add(given.getValue("r:id")); }
        });
        if (parts.containsKey("xl/_rels/workbook.xml.rels")) parse(parts.get("xl/_rels/workbook.xml.rels"), new DefaultHandler() {
            @Override public void startElement(String space, String local, String name, Attributes given) {
                if (!tag(name).equals("Relationship") || given.getValue("Target") == null) return;
                String target = given.getValue("Target");
                where.put(given.getValue("Id"), target.startsWith("/") ? target.substring(1) : "xl/" + target);
            }
        });
        for (String id : ids) if (parts.containsKey(String.valueOf(where.get(id)))) found.add(where.get(id));
        return found;
    }

    private static List<String> strings(byte[] data) throws Exception {
        List<String> found = new ArrayList<>();
        StringBuilder text = new StringBuilder();
        parse(data, new DefaultHandler() {
            boolean in;
            int sound;
            @Override public void startElement(String space, String local, String name, Attributes given) {
                if (tag(name).equals("si")) text.setLength(0);
                else if (tag(name).equals("rPh")) sound++;
                in = tag(name).equals("t") && sound == 0;
            }
            @Override public void characters(char[] data, int start, int length) { if (in) text.append(data, start, length); }
            @Override public void endElement(String space, String local, String name) {
                in = false;
                if (tag(name).equals("rPh")) sound--;
                else if (tag(name).equals("si")) found.add(text.toString());
            }
        });
        return found;
    }

    /** Linha do Excel → coluna → texto da célula. */
    private static TreeMap<Integer, TreeMap<Integer, String>> cells(byte[] data, List<String> shared) throws Exception {
        TreeMap<Integer, TreeMap<Integer, String>> found = new TreeMap<>();
        StringBuilder text = new StringBuilder();
        parse(data, new DefaultHandler() {
            int row, column;
            String type = "";
            boolean in;
            @Override public void startElement(String space, String local, String name, Attributes given) {
                String tag = tag(name);
                if (tag.equals("row")) {
                    row = given.getValue("r") == null ? row + 1 : Integer.parseInt(given.getValue("r"));
                    column = -1;
                } else if (tag.equals("c")) {
                    String at = given.getValue("r");
                    column = at == null ? column + 1 : column(at);
                    type = String.valueOf(given.getValue("t"));
                    text.setLength(0);
                }
                in = tag.equals("v") || tag.equals("t");
            }
            @Override public void characters(char[] data, int start, int length) { if (in) text.append(data, start, length); }
            @Override public void endElement(String space, String local, String name) {
                in = false;
                if (!tag(name).equals("c")) return;
                String value = text.toString().trim();
                if (type.equals("s") && !value.isEmpty()) {
                    int at = Integer.parseInt(value);
                    value = at < shared.size() ? shared.get(at).trim() : "";
                } else if (type.equals("e")) value = "";
                if (value.isEmpty()) return;
                if (!found.containsKey(row)) found.put(row, new TreeMap<>()); // computeIfAbsent só existe do Android 7 em diante
                found.get(row).put(column, value);
            }
        });
        return found;
    }

    private static int column(String at) {
        int made = 0;
        for (char one : at.toCharArray()) if (one >= 'A' && one <= 'Z') made = made * 26 + one - 'A' + 1;
        return made - 1;
    }

    private static SheetRows pick(TreeMap<Integer, TreeMap<Integer, String>> cells) {
        SheetRows made = new SheetRows();
        int name = -1, price = -1, club = -1, section = 0;
        String heading = "";
        List<Map.Entry<Integer, TreeMap<Integer, String>>> lines = new ArrayList<>(cells.entrySet());
        for (int at = 0; at < lines.size(); at++) {
            Map.Entry<Integer, TreeMap<Integer, String>> line = lines.get(at);
            int[] here = columns(line.getValue());
            if (here[0] >= 0 && line.getValue().size() >= 2) {  // cada parte da planilha repete o cabeçalho, às vezes com outras colunas
                name = here[0];
                price = here[1];
                club = here[2];
                made.promo = here[1] >= 0;
                continue;
            }
            if (name < 0) {  // acima do primeiro cabeçalho, vale a última linha escrita
                for (String cell : line.getValue().values()) if (!number(cell)) { heading = cell; break; }
                continue;
            }
            if (line.getValue().size() == 1 && heading(line, at + 1 < lines.size() ? lines.get(at + 1) : null, name)) {
                heading = line.getValue().firstEntry().getValue();
                section++;
                continue;
            }
            String text = line.getValue().get(name);
            if (text == null || line.getValue().size() < 2 || header(text).startsWith("TOTAL")) continue;  // sozinho na linha é título
            String value = line.getValue().get(price) != null ? line.getValue().get(price) : line.getValue().get(club);  // só no Clube também é preço
            made.rows.add(new Row(line.getKey(), text.replaceAll("\\s+", " "), value == null ? "" : money(value), section));
            if (!made.sections.containsKey(section)) made.sections.put(section, heading.isEmpty() ? "Outras ofertas" : label(heading));
        }
        return made;
    }

    /** Onde estão o nome, a promoção e o Clube, se esta linha for um cabeçalho. */
    private static int[] columns(TreeMap<Integer, String> line) {
        int[] found = {-1, -1, -1};
        for (Map.Entry<Integer, String> cell : line.entrySet()) {
            String title = header(cell.getValue());
            if (found[0] < 0 && NAMES.contains(title)) found[0] = cell.getKey();
            else if (found[1] < 0 && PROMO.contains(title)) found[1] = cell.getKey();
            else if (found[2] < 0 && CLUB.contains(title)) found[2] = cell.getKey();
        }
        return found;
    }

    /** Texto sozinho na linha que abre outro enunciado: a mesma regra do leitor do PC ({@code _block_title}). */
    private static boolean heading(Map.Entry<Integer, TreeMap<Integer, String>> line, Map.Entry<Integer, TreeMap<Integer, String>> next, int name) {
        String text = line.getValue().firstEntry().getValue();
        if (number(text)) return false;
        if (next != null && next.getKey() - line.getKey() <= 3 && next.getValue().size() >= 2 && columns(next.getValue())[0] >= 0) return true;
        return header(text).matches("(OFERTAS?|PROMOCAO|PROMOCOES|CAMPANHA)\\b.*") && (line.getValue().firstKey() != name || text.matches(".*\\d{1,2}/\\d{1,2}.*"));
    }

    private static boolean number(String value) { return value.matches("[-+]?\\d+([.,]\\d+)?([eE][-+]?\\d+)?"); }

    static String money(String value) {
        try { return String.format(new Locale("pt", "BR"), "%.2f", Double.parseDouble(value.replace("R$", "").trim().replace(",", "."))); }
        catch (NumberFormatException words) { return value.trim(); }
    }

    private static String tag(String name) { return name.substring(name.indexOf(':') + 1); }

    private static void parse(byte[] data, DefaultHandler handler) throws Exception {
        SAXParserFactory.newInstance().newSAXParser().parse(new InputSource(new ByteArrayInputStream(data)), new DefaultHandler() {
            @Override public InputSource resolveEntity(String open, String address) { return new InputSource(new StringReader("")); }  // nada de fora do arquivo
            @Override public void startElement(String space, String local, String name, Attributes given) throws org.xml.sax.SAXException { handler.startElement(space, local, name.isEmpty() ? local : name, given); }
            @Override public void characters(char[] text, int start, int length) throws org.xml.sax.SAXException { handler.characters(text, start, length); }
            @Override public void endElement(String space, String local, String name) throws org.xml.sax.SAXException { handler.endElement(space, local, name.isEmpty() ? local : name); }
        });
    }
}
