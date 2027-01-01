package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.*;
import androidx.core.content.FileProvider;
import java.io.File;

public final class UpdateActivity extends Activity {
    private static final int BG=PremiumUi.BG, PANEL=PremiumUi.PANEL, GOLD=PremiumUi.PRIMARY, TEXT=Color.rgb(248,250,252), MUTED=Color.rgb(170,184,204);
    private TextView status, detail;
    private Button action, refresh;
    private Spinner channel;
    private ProgressBar progress;
    private MobileUpdater.Release release;
    private boolean busy;
    private SharedPreferences prefs;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (MobileSession.token.isEmpty()) {
            startActivity(new android.content.Intent(this, LoginActivity.class));
            finish();
            return;
        }
        prefs=MobileUpdater.settings(this);
        ScrollView scroll=new ScrollView(this);scroll.setBackgroundColor(BG);
        if(Build.VERSION.SDK_INT>=35)scroll.setOnApplyWindowInsetsListener((v,i)->{
            android.graphics.Insets e=i.getInsets(android.view.WindowInsets.Type.systemBars());
            v.setPadding(e.left,e.top,e.right,e.bottom);return i;
        });
        LinearLayout page=column();page.setPadding(dp(20),dp(16),dp(20),dp(24));scroll.addView(page);setContentView(scroll);
        Button back=button("Voltar",PANEL,TEXT);back.setOnClickListener(v->finish());page.addView(back);
        TextView brand=label("SR STUDIO  /  MOBILE",13,GOLD,true);PremiumUi.icon(this,brand,"refresh",GOLD,22,false);page.addView(brand);
        page.addView(label("Central de atualizações",27,TEXT,true));
        LinearLayout card=panel(page);
        String installed="Versão instalada";
        try {installed+=" · "+MobileUpdater.installed(this).versionName;}catch(Exception ignored){}
        card.addView(label("VERSÃO INSTALADA",12,MUTED,true));
        card.addView(label(installed.replace("Versão instalada · ",""),26,TEXT,true));
        status=label("Consultando canal…",21,TEXT,true);card.addView(status);
        detail=label("",14,MUTED,false);card.addView(detail);
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(100);progress.setVisibility(android.view.View.GONE);card.addView(progress);
        action=button("Atualizar agora",GOLD,BG);action.setEnabled(false);action.setOnClickListener(v->download());card.addView(action);
        refresh=button("Verificar atualizações",PANEL,GOLD);refresh.setOnClickListener(v->check());page.addView(refresh);
        LinearLayout options=panel(page);
        Switch auto=new Switch(this);auto.setText("Verificação automática ao abrir");auto.setChecked(prefs.getBoolean("auto",true));auto.setOnCheckedChangeListener((v,c)->prefs.edit().putBoolean("auto",c).apply());options.addView(auto);
        Switch wifi=new Switch(this);wifi.setText("Baixar somente por Wi-Fi");wifi.setChecked(prefs.getBoolean("wifi",true));wifi.setOnCheckedChangeListener((v,c)->prefs.edit().putBoolean("wifi",c).apply());options.addView(wifi);
        options.addView(label("Canal de atualização",14,GOLD,true));
        channel=new Spinner(this);
        ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,new String[]{"Beta","Stable"});
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);channel.setAdapter(adapter);channel.setSelection("stable".equals(MobileUpdater.channel(this))?1:0);options.addView(channel);
        channel.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
            public void onItemSelected(AdapterView<?> p,android.view.View v,int pos,long id){
                String next=pos==1?"stable":"beta";
                if(!next.equals(MobileUpdater.channel(UpdateActivity.this))){prefs.edit().putString("channel",next).apply();check();}
            }
            public void onNothingSelected(AdapterView<?> p){}
        });
        page.addView(label("A atualização só é instalada se o pacote e a assinatura forem compatíveis. O Android pode pedir autorização e confirmação. Não há retorno automático para versões antigas.",13,MUTED,false));
        check();
    }
    private void setBusy(boolean value){busy=value;refresh.setEnabled(!value);channel.setEnabled(!value);action.setEnabled(!value&&release!=null);}
    private boolean alive(){return !isFinishing()&&!isDestroyed();}
    private void check(){
        if(busy)return;release=null;setBusy(true);progress.setVisibility(android.view.View.GONE);status.setText("Verificando…");detail.setText("");
        String selected=MobileUpdater.channel(this);
        new Thread(()->{
            try{
                MobileUpdater.Release r=MobileUpdater.check(selected);
                long current=MobileUpdater.code(MobileUpdater.installed(this));
                runOnUiThread(()->{if(!alive())return;
                    if(r==null){status.setText("Canal sem versão publicada");detail.setText("Não há um manifesto disponível neste canal.");}
                    else if(r.code<=current){status.setText("Aplicativo atualizado");detail.setText("Nenhuma versão mais recente neste canal.");}
                    else {release=r;status.setText("Disponível: "+r.version);detail.setText(r.notes);}
                    setBusy(false);
                });
            }catch(Exception e){runOnUiThread(()->{if(!alive())return;status.setText("Não foi possível verificar");detail.setText(PosterApi.words(e));setBusy(false);});}
        },"sr-update-manifest").start();
    }
    private void download(){
        if(busy||release==null)return;
        if(Build.VERSION.SDK_INT>=26&&!getPackageManager().canRequestPackageInstalls()){
            new android.app.AlertDialog.Builder(this).setTitle("Permissão de instalação")
                .setMessage("Autorize o SR Studio Mobile a instalar suas atualizações e volte para tocar em Atualizar agora.")
                .setPositiveButton("Abrir configurações",(d,w)->{
                    try{startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+getPackageName())));}
                    catch(Exception e){detail.setText("Abra as configurações de instalação de apps desconhecidos do Android.");}
                }).setNegativeButton("Cancelar",null).show();return;
        }
        MobileUpdater.Release chosen=release;setBusy(true);progress.setProgress(0);progress.setVisibility(android.view.View.VISIBLE);status.setText("Baixando atualização…");
        new Thread(()->{
            try{
                File apk=MobileUpdater.download(getApplicationContext(),chosen,p->runOnUiThread(()->{if(alive())progress.setProgress(p);}));
                runOnUiThread(()->{
                    if(!alive())return;setBusy(false);
                    status.setText("APK verificado");detail.setText("Confirme a instalação no Android.");
                    try{
                        Uri uri=FileProvider.getUriForFile(this,getPackageName()+".updates",apk);
                        Intent intent=new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive")
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivity(intent);
                    }catch(Exception e){detail.setText("Não foi possível abrir o instalador do Android.");}
                });
            }catch(Exception e){runOnUiThread(()->{if(!alive())return;status.setText("Atualização não instalada");detail.setText(PosterApi.words(e));setBusy(false);});}
        },"sr-update-download").start();
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private LinearLayout column(){LinearLayout p=new LinearLayout(this);p.setOrientation(LinearLayout.VERTICAL);return p;}
    private LinearLayout panel(LinearLayout parent){LinearLayout p=column();p.setPadding(dp(16),dp(16),dp(16),dp(16));GradientDrawable d=new GradientDrawable();d.setColor(PANEL);d.setCornerRadius(dp(20));p.setBackground(PremiumUi.card(this,PANEL,18));LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(12);parent.addView(p,lp);return p;}
    private TextView label(String s,int size,int color,boolean bold){TextView t=new TextView(this);t.setText(s);t.setTextSize(size);t.setTextColor(color);if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);t.setPadding(0,dp(6),0,dp(6));return t;}
    private Button button(String s,int bg,int fg){Button b=new Button(this);b.setText(s);b.setAllCaps(false);b.setTextColor(fg);b.setMinHeight(dp(48));GradientDrawable d=new GradientDrawable();d.setColor(bg);d.setCornerRadius(dp(14));b.setBackground(PremiumUi.touch(this,bg,14));return b;}
}
