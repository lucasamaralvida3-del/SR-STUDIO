package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.os.Bundle;
import android.content.SharedPreferences;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Button;
import android.widget.Toast;
import org.json.JSONArray;
import org.json.JSONObject;
import java.text.DateFormat;
import java.util.Date;

public final class HistoryActivity extends Activity {
    private static final int BG = PremiumUi.BG;
    private static final int PANEL = PremiumUi.PANEL;
    private static final int GOLD = PremiumUi.GOLD;
    private static final int TEXT = Color.rgb(248,250,252);
    private static final int MUTED = Color.rgb(170,184,204);
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (MobileSession.token.isEmpty()) {
            startActivity(new android.content.Intent(this, LoginActivity.class));
            finish();
            return;
        }
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BG);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            scroll.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets edges = insets.getInsets(android.view.WindowInsets.Type.systemBars());
                v.setPadding(edges.left,edges.top,edges.right,edges.bottom);
                return insets;
            });
        }
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(20),dp(16),dp(20),dp(24));
        scroll.addView(page);
        setContentView(scroll);
        Button back = PremiumUi.tile(this,"Voltar","home",false);
        back.setText("Voltar"); back.setAllCaps(false); back.setOnClickListener(v -> finish());
        page.addView(back);
        page.addView(label("Meus pedidos",28,TEXT,true));
        page.addView(label("Histórico local de protocolos. O status é o da última confirmação, não o andamento em tempo real.",14,MUTED,false));
        SharedPreferences prefs = getSharedPreferences("poster_requests",MODE_PRIVATE);
        JSONArray rows = ReceiptStore.all(prefs);
        if (rows.length()==0) page.addView(label("Nenhuma solicitação confirmada neste aparelho.",16,MUTED,false));
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.optJSONObject(i);
            if(row==null) continue;
            JSONObject order=row.optJSONObject("order");
            if(order==null) continue;
            LinearLayout card=new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setPadding(dp(16),dp(14),dp(16),dp(14));
            GradientDrawable shape=new GradientDrawable();
            shape.setColor(PANEL); shape.setCornerRadius(dp(18)); card.setBackground(PremiumUi.card(this,PANEL,16));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2); lp.topMargin=dp(12);
            page.addView(card,lp);
            JSONArray items=order.optJSONArray("items");
            int count=0;
            if(items!=null) for(int n=0;n<items.length();n++) {
                JSONObject item=items.optJSONObject(n); if(item!=null) count+=item.optInt("copies",0);
            }
            card.addView(label(items==null?order.optString("name","Pedido manual"):items.length()+" produto(s) · "+count+" cartaz(es)",17,TEXT,true));
            card.addView(label(ReceiptStore.label(row.optString("status")),14,GOLD,true));
            card.addView(label(DateFormat.getDateTimeInstance().format(new Date(row.optLong("time"))),12,MUTED,false));
            String id=row.optString("id");
            TextView protocol=label(id,12,MUTED,false); protocol.setTextIsSelectable(true); card.addView(protocol);
            Button copy=new Button(this); copy.setText("Copiar protocolo"); copy.setAllCaps(false);copy.setTextColor(GOLD);copy.setBackground(PremiumUi.touch(this,PANEL,12));
            copy.setOnClickListener(v -> {
                ClipboardManager clipboard=(ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                if(clipboard!=null) {clipboard.setPrimaryClip(ClipData.newPlainText("Protocolo SR",id)); Toast.makeText(this,"Protocolo copiado",Toast.LENGTH_SHORT).show();}
            });
            card.addView(copy);
        }
    }
    private int dp(int value){return Math.round(value*getResources().getDisplayMetrics().density);}
    private TextView label(String value,int size,int color,boolean bold){
        TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(color);
        if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);t.setPadding(0,dp(4),0,dp(4));return t;
    }
}
