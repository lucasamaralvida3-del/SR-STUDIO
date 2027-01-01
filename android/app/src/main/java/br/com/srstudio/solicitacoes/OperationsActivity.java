package br.com.srstudio.solicitacoes;

import android.app.*;
import android.content.*;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.math.BigDecimal;

public final class OperationsActivity extends Activity {
    private android.content.SharedPreferences prefs;
    private LinearLayout page;
    private String mode;
    private static final int IMPORT=601, EXPORT=602, RESTORE=603;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        if (MobileSession.token.isEmpty()) {
            startActivity(new android.content.Intent(this, LoginActivity.class));
            finish();
            return;
        }
        prefs=getSharedPreferences("sr_operations",MODE_PRIVATE);
        mode=getIntent().getStringExtra("mode");if(mode==null)mode="tasks";
        render();
    }
    private int dp(int n){return PremiumUi.dp(this,n);}
    private void render(){
        String title="Tarefas da loja",detail="Controle deste aparelho",kind="tasks";int tone=PremiumUi.tone("verduras");
        if(mode.equals("products")){title="Catálogo local";detail="Consulta sem depender do PC";kind="books";tone=PremiumUi.tone("biblioteca");}
        else if(mode.equals("scans")){title="Histórico do leitor";detail="Últimas 100 leituras deste aparelho";kind="scan";tone=PremiumUi.tone("scanntech");}
        else if(mode.equals("backup")){title="Backup local";detail="Guardar e restaurar o que está neste aparelho";kind="save";tone=PremiumUi.tone("montador");}
        LinearLayout header=PremiumUi.header(this,title,detail,kind,tone,true);
        if(ScreenUi.MoreIcon.KINDS.contains(kind))((ImageView)header.getChildAt(1)).setImageDrawable(new ScreenUi.MoreIcon(kind,PremiumUi.ON_PRIMARY));
        page=ScreenUi.page(this);ScreenUi.frame(this,header,ScreenUi.scroll(page),null);
        switch(mode){case "products": products();break;case "scans": scans();break;case "backup": backup();break;default: tasks();}
    }
    private void add(View v){LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(10);page.addView(v,lp);}
    private void text(String s,int size,int color){add(PremiumUi.text(this,s,size,color,size>=20));}
    private void action(String s,String style,Runnable run){Button b=PremiumUi.button(this,s,style);b.setOnClickListener(v->run.run());add(b);}
    private void empty(String s,String detail,String kind,String tone){add(ScreenUi.empty(this,s,detail,kind,PremiumUi.tone(tone)));}
    private JSONArray read(String key){try{return new JSONArray(prefs.getString(key,"[]"));}catch(Exception e){return new JSONArray();}}
    private void save(String key,JSONArray rows){if(!prefs.edit().putString(key,rows.toString()).commit())throw new IllegalStateException("Falha ao salvar");}
    private void tasks(){
        text("Marcar aqui não muda nada no PC nem na impressão.",14,PremiumUi.MUTED);
        action("Nova tarefa","main",()->{
            EditText e=new EditText(this);e.setHint("Ex.: retirar cartaz de café");e.setSingleLine();
            new AlertDialog.Builder(this).setTitle("Nova tarefa").setView(ScreenUi.inDialog(e)).setNegativeButton("Cancelar",null).setPositiveButton("Salvar",(d,w)->{
                String value=e.getText().toString().trim();if(value.isEmpty())return;
                JSONArray a=read("tasks");if(a.length()>=500){message("Limite de 500 tarefas.");return;}
                try{a.put(new JSONObject().put("name",value.substring(0,Math.min(200,value.length()))).put("done",false));save("tasks",a);render();}catch(Exception ex){message("Não foi possível salvar.");}
            }).show();
        });
        JSONArray rows=read("tasks");int done=0;for(int i=0;i<rows.length();i++)if(rows.optJSONObject(i)!=null&&rows.optJSONObject(i).optBoolean("done"))done++;
        if(rows.length()==0){empty("Nenhuma tarefa","Toque em Nova tarefa para anotar a primeira.","tasks","verduras");return;}
        text(done+" de "+rows.length()+" concluídas",15,PremiumUi.PRIMARY);
        for(int i=0;i<rows.length();i++){JSONObject row=rows.optJSONObject(i);if(row==null)continue;final int pos=i;
            LinearLayout line=new LinearLayout(this);line.setGravity(Gravity.CENTER_VERTICAL);line.setBackground(PremiumUi.card(this,PremiumUi.PANEL,14));line.setPadding(dp(8),dp(2),dp(4),dp(2));
            CheckBox c=new CheckBox(this);c.setText(row.optString("name"));c.setTextSize(16);c.setMinHeight(dp(52));c.setTextColor(row.optBoolean("done")?PremiumUi.MUTED:PremiumUi.TEXT);c.setChecked(row.optBoolean("done"));line.addView(c,new LinearLayout.LayoutParams(0,-2,1));
            c.setOnCheckedChangeListener((v,checked)->{try{JSONArray a=read("tasks");a.getJSONObject(pos).put("done",checked);save("tasks",a);render();}catch(Exception ex){message("Não foi possível salvar.");}});
            Button remove=PremiumUi.button(this,"×","danger");remove.setTextSize(22);remove.setPadding(0,0,0,0);remove.setMinWidth(0);remove.setMinimumWidth(0);remove.setBackground(PremiumUi.touch(this,PremiumUi.DANGER_SOFT,12));remove.setContentDescription("Excluir tarefa");remove.setOnClickListener(v->new AlertDialog.Builder(this).setMessage("Excluir esta tarefa?").setNegativeButton("Cancelar",null).setPositiveButton("Excluir",(d,w)->{JSONArray a=read("tasks");a.remove(pos);save("tasks",a);render();}).show());line.addView(remove,new LinearLayout.LayoutParams(dp(48),dp(48)));add(line);
        }
    }
    static void recordScan(Context c,String code){
        android.content.SharedPreferences p=c.getSharedPreferences("sr_operations",MODE_PRIVATE);
        try{JSONArray old=new JSONArray(p.getString("scans","[]")),a=new JSONArray();a.put(new JSONObject().put("code",code).put("time",System.currentTimeMillis()));for(int i=0;i<old.length()&&a.length()<100;i++)a.put(old.get(i));p.edit().putString("scans",a.toString()).apply();}catch(Exception ignored){}
    }
    private void scans(){
        JSONArray a=read("scans");if(a.length()==0){empty("Nenhuma leitura registrada.","Os códigos lidos em Escanear produto ficam guardados aqui.","scan","scanntech");return;}
        text("Toque em uma leitura para usar o código de novo.",14,PremiumUi.MUTED);
        for(int i=0;i<a.length();i++){JSONObject x=a.optJSONObject(i);if(x==null)continue;String code=x.optString("code");add(ScreenUi.row(this,code,java.text.DateFormat.getDateTimeInstance().format(new Date(x.optLong("time"))),"scan",PremiumUi.tone("scanntech"),v->{setResult(RESULT_OK,new Intent().putExtra("scan_code",code));finish();}));}
        action("Limpar histórico","danger",()->new AlertDialog.Builder(this).setMessage("Limpar histórico de leituras?").setNegativeButton("Cancelar",null).setPositiveButton("Limpar",(d,w)->{save("scans",new JSONArray());render();}).show());
    }
    private void products(){
        text("Os preços são os do arquivo importado. Confira no PC se mudaram.",14,PremiumUi.MUTED);
        action("Importar CSV / TXT","main",()->{Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);startActivityForResult(i,IMPORT);});
        text("Formato UTF-8: codigo;descricao;preco (ou CSV com vírgulas e preço decimal com ponto). Cabeçalho obrigatório.",13,PremiumUi.MUTED);
        JSONArray rows=read("products");text(rows.length()+" produtos · "+prefs.getString("imported","nenhuma importação"),13,PremiumUi.PRIMARY);
        EditText search=new EditText(this);search.setSingleLine();search.setHint("Nome ou código de barras");search.setTextSize(16);PremiumUi.field(search);add(search);
        LinearLayout results=new LinearLayout(this);results.setOrientation(LinearLayout.VERTICAL);add(results);
        Runnable refresh=()->{results.removeAllViews();String q=search.getText().toString().toLowerCase(Locale.ROOT).trim();int n=0;
            for(int i=0;i<rows.length()&&n<100;i++){JSONObject r=rows.optJSONObject(i);if(r==null)continue;String code=r.optString("code"),name=r.optString("name");
                if(!(code+" "+name).toLowerCase(Locale.ROOT).contains(q))continue;
                LinearLayout t=ScreenUi.card(this);t.addView(PremiumUi.text(this,name,16,PremiumUi.TEXT,true));t.addView(PremiumUi.text(this,code,13,PremiumUi.MUTED,false));t.addView(PremiumUi.text(this,"R$ "+r.optString("price").replace('.',','),18,PremiumUi.PRIMARY,true));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(7);results.addView(t,lp);n++;}
            if(n==0)results.addView(rows.length()==0?ScreenUi.empty(this,"Catálogo vazio","Importe um arquivo para consultar preços sem o PC.","books",PremiumUi.tone("biblioteca")):ScreenUi.empty(this,"Nenhum resultado.","Confira o nome ou o código digitado.","books",PremiumUi.tone("biblioteca")),new LinearLayout.LayoutParams(-1,-2));};
        search.addTextChangedListener(new android.text.TextWatcher(){public void beforeTextChanged(CharSequence s,int st,int c,int a){}public void onTextChanged(CharSequence s,int st,int b,int c){refresh.run();}public void afterTextChanged(android.text.Editable e){}});
        String initial=getIntent().getStringExtra("query");if(initial!=null)search.setText(initial);refresh.run();
    }
    private static String[] fields(String line,char sep){
        ArrayList<String> out=new ArrayList<>();StringBuilder s=new StringBuilder();boolean quote=false;
        for(int i=0;i<line.length();i++){char c=line.charAt(i);if(c=='"'){if(quote&&i+1<line.length()&&line.charAt(i+1)=='"'){s.append('"');i++;}else quote=!quote;}else if(c==sep&&!quote){out.add(s.toString().trim());s.setLength(0);}else s.append(c);}
        if(quote)throw new IllegalArgumentException("Aspas sem fechamento");out.add(s.toString().trim());return out.toArray(new String[0]);
    }
    private JSONArray parse(InputStream in)throws Exception{
        try(BufferedReader r=new BufferedReader(new InputStreamReader(in,StandardCharsets.UTF_8))){
            String header=r.readLine();if(header==null)throw new IOException("Arquivo vazio");header=header.replace("\ufeff","").trim().toLowerCase(Locale.ROOT);
            char sep=header.contains(";")?';':',';String[] h=fields(header,sep);if(h.length!=3||!h[0].equals("codigo")||!h[1].equals("descricao")||!h[2].equals("preco"))throw new IOException("Cabeçalho esperado: codigo;descricao;preco");
            JSONArray a=new JSONArray();HashSet<String> seen=new HashSet<>();String line;int row=1;
            while((line=r.readLine())!=null){row++;if(line.trim().isEmpty())continue;if(row>20001||line.length()>1000)throw new IOException("Limite: 20 mil linhas de até 1000 caracteres");
                String[] f=fields(line,sep);if(f.length!=3||!f[0].matches("[0-9]{1,30}")||f[1].isEmpty()||f[1].length()>200||!seen.add(f[0]))throw new IOException("Linha inválida ou código duplicado: "+row);
                String price=f[2].replace(',','.');if(!price.matches("[0-9]{1,8}(\\.[0-9]{1,2})?"))throw new IOException("Preço inválido na linha "+row);
                a.put(new JSONObject().put("code",f[0]).put("name",f[1]).put("price",new BigDecimal(price).setScale(2).toPlainString()));}
            if(a.length()==0)throw new IOException("Nenhum produto válido");return a;
        }
    }
    private void backup(){
        text("O arquivo leva as tarefas, as leituras e o catálogo local. Não leva a conexão, as senhas nem os pedidos enviados. Quem tiver o arquivo consegue ler o que está nele.",15,PremiumUi.TEXT);
        action("Exportar dados locais","main",()->startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/json").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"sr-operacoes.json"),EXPORT));
        action("Restaurar dados locais","",()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("application/json").addCategory(Intent.CATEGORY_OPENABLE),RESTORE));
    }
    private JSONObject validateBackup(InputStream input)throws Exception{
        if(input==null)throw new IOException("Arquivo inacessível");
        ByteArrayOutputStream buffer=new ByteArrayOutputStream();
        try(InputStream in=input){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1){if(buffer.size()+n>8*1024*1024)throw new IOException("Backup excede 8 MB");buffer.write(b,0,n);}}
        JSONObject source=new JSONObject(new String(buffer.toByteArray(),StandardCharsets.UTF_8));if(!"SR_LOCAL_1".equals(source.optString("format")))throw new IOException("Formato incompatível");
        JSONArray tasks=source.getJSONArray("tasks"),scans=source.getJSONArray("scans"),products=source.getJSONArray("products");
        if(tasks.length()>500||scans.length()>100||products.length()>20000)throw new IOException("Limites excedidos");
        JSONArray t=new JSONArray(),s=new JSONArray(),p=new JSONArray();HashSet<String> seen=new HashSet<>();
        for(int i=0;i<tasks.length();i++){JSONObject row=tasks.getJSONObject(i);String name=row.getString("name");if(name.trim().isEmpty()||name.length()>200)throw new IOException("Tarefa inválida");t.put(new JSONObject().put("name",name).put("done",row.getBoolean("done")));}
        for(int i=0;i<scans.length();i++){JSONObject row=scans.getJSONObject(i);String code=row.getString("code");if(code.isEmpty()||code.length()>4096)throw new IOException("Leitura inválida");s.put(new JSONObject().put("code",code).put("time",row.getLong("time")));}
        for(int i=0;i<products.length();i++){JSONObject row=products.getJSONObject(i);String code=row.getString("code"),name=row.getString("name"),price=row.getString("price");if(!code.matches("[0-9]{1,30}")||!seen.add(code)||name.trim().isEmpty()||name.length()>200||!price.matches("[0-9]{1,8}\\.[0-9]{2}"))throw new IOException("Produto inválido");p.put(new JSONObject().put("code",code).put("name",name).put("price",price));}
        return new JSONObject().put("tasks",t).put("scans",s).put("products",p);
    }
    @Override protected void onActivityResult(int req,int result,Intent data){super.onActivityResult(req,result,data);if(result!=RESULT_OK||data==null||data.getData()==null)return;
        if(req==IMPORT){android.net.Uri uri=data.getData();new Thread(()->{try{InputStream in=getContentResolver().openInputStream(uri);if(in==null)throw new IOException("Arquivo inacessível");JSONArray a=parse(in);
                runOnUiThread(()->{if(isFinishing()||isDestroyed())return;new AlertDialog.Builder(this).setMessage("Substituir catálogo local por "+a.length()+" produtos?").setNegativeButton("Cancelar",null).setPositiveButton("Importar",(d,w)->{if(prefs.edit().putString("products",a.toString()).putString("imported",java.text.DateFormat.getDateTimeInstance().format(new Date())).commit())render();else message("Falha ao salvar catálogo.");}).show();});
            }catch(Exception e){runOnUiThread(()->message("Importação cancelada: "+e.getMessage()));}},"sr-import").start();}
        else if(req==RESTORE){android.net.Uri uri=data.getData();new Thread(()->{try{JSONObject b=validateBackup(getContentResolver().openInputStream(uri));runOnUiThread(()->{if(isFinishing()||isDestroyed())return;new AlertDialog.Builder(this).setMessage("Substituir tarefas, leituras e catálogo local pelo backup? Nenhum pedido enviado ou credencial será alterado.").setNegativeButton("Cancelar",null).setPositiveButton("Restaurar",(d,w)->{if(prefs.edit().putString("tasks",b.optJSONArray("tasks").toString()).putString("scans",b.optJSONArray("scans").toString()).putString("products",b.optJSONArray("products").toString()).putString("imported","restaurado de backup · data original desconhecida").commit()){message("Dados restaurados.");render();}else message("Falha ao salvar.");}).show();});}catch(Exception e){runOnUiThread(()->message("Backup inválido ou inacessível."));}},"sr-restore").start();}
        else if(req==EXPORT){try(OutputStream out=getContentResolver().openOutputStream(data.getData())){if(out==null)throw new IOException();JSONObject b=new JSONObject().put("format","SR_LOCAL_1").put("tasks",read("tasks")).put("scans",read("scans")).put("products",read("products"));out.write(b.toString().getBytes(StandardCharsets.UTF_8));message("Dados exportados.");}catch(Exception e){message("Falha ao exportar.");}}
    }
    private void message(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
}
