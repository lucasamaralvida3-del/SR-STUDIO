package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.widget.*;
import androidx.core.content.FileProvider;
import java.io.File;

public final class UpdateActivity extends Activity {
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
        LinearLayout page=ScreenUi.page(this);
        ScreenUi.frame(this,PremiumUi.header(this,"Central de atualizações","Versão nova do aplicativo deste aparelho","refresh",PremiumUi.tone("inicio"),true),ScreenUi.scroll(page),null);
        LinearLayout card=ScreenUi.card(this);ScreenUi.add(page,card,0);
        String installed="Não identificada";
        try {installed=MobileUpdater.installed(this).versionName;}catch(Exception ignored){}
        card.addView(PremiumUi.text(this,"Versão instalada",14,PremiumUi.MUTED,false));
        card.addView(PremiumUi.text(this,installed,26,PremiumUi.TEXT,true));
        status=ScreenUi.notice(this);status.setTypeface(android.graphics.Typeface.create("sans-serif-medium",android.graphics.Typeface.NORMAL));ScreenUi.add(card,status,12);
        detail=PremiumUi.text(this,"",14,PremiumUi.MUTED,false);ScreenUi.add(card,detail,8);
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(100);progress.setVisibility(android.view.View.GONE);ScreenUi.add(card,progress,10);
        action=PremiumUi.button(this,"Atualizar agora","main");action.setOnClickListener(v->download());ScreenUi.enable(action,false);ScreenUi.add(card,action,14);
        refresh=PremiumUi.button(this,"Verificar atualizações","");refresh.setOnClickListener(v->check());ScreenUi.add(card,refresh,8);
        ScreenUi.add(page,PremiumUi.section(this,"PREFERÊNCIAS"),20);
        LinearLayout options=ScreenUi.card(this);ScreenUi.add(page,options,6);
        options.addView(option("Verificação automática ao abrir","auto"),new LinearLayout.LayoutParams(-1,-2));
        options.addView(option("Baixar somente por Wi-Fi","wifi"),new LinearLayout.LayoutParams(-1,-2));
        TextView channelName=PremiumUi.text(this,"Canal de atualização",15,PremiumUi.TEXT,true);ScreenUi.add(options,channelName,12);
        channel=new Spinner(this);channel.setId(android.view.View.generateViewId());channel.setSaveEnabled(false);channelName.setLabelFor(channel.getId());
        ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,new String[]{"Beta","Estável"});
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);channel.setAdapter(adapter);channel.setSelection("stable".equals(MobileUpdater.channel(this))?1:0);ScreenUi.add(options,ScreenUi.spinner(channel),6);
        channel.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
            public void onItemSelected(AdapterView<?> p,android.view.View v,int pos,long id){
                String next=pos==1?"stable":"beta";
                if(!next.equals(MobileUpdater.channel(UpdateActivity.this))){prefs.edit().putString("channel",next).apply();check();}
            }
            public void onNothingSelected(AdapterView<?> p){}
        });
        ScreenUi.add(page,PremiumUi.text(this,"A atualização só é instalada se o pacote e a assinatura forem compatíveis. O Android pode pedir autorização e confirmação. Não há retorno automático para versões antigas.",13,PremiumUi.MUTED,false),14);
        check();
    }
    private Switch option(String title,String key){
        Switch option=new Switch(this);option.setText(title);option.setTextSize(16);option.setTextColor(PremiumUi.TEXT);option.setMinHeight(PremiumUi.dp(this,52));
        option.setChecked(prefs.getBoolean(key,true));option.setOnCheckedChangeListener((v,c)->prefs.edit().putBoolean(key,c).apply());return option;
    }
    private void setBusy(boolean value){busy=value;ScreenUi.enable(refresh,!value);ScreenUi.enable(channel,!value);ScreenUi.enable(action,!value&&release!=null);}
    /** A situação em cor e palavra: azul enquanto trabalha ou há novidade, verde em dia, vermelho quando falhou. */
    private void tell(String words,int ink,int soft){ScreenUi.say(status,words,ink,soft);}
    private void news(String words){tell(words,PremiumUi.PRIMARY,PremiumUi.PRIMARY_SOFT);}
    private void failed(String words){tell(words,PremiumUi.DANGER,PremiumUi.DANGER_SOFT);}
    private boolean alive(){return !isFinishing()&&!isDestroyed();}
    private void check(){
        if(busy)return;release=null;setBusy(true);progress.setVisibility(android.view.View.GONE);news("Verificando…");detail.setText("");
        String selected=MobileUpdater.channel(this);
        new Thread(()->{
            try{
                MobileUpdater.Release r=MobileUpdater.check(selected);
                long current=MobileUpdater.code(MobileUpdater.installed(this));
                runOnUiThread(()->{if(!alive())return;
                    if(r==null){tell("Canal sem versão publicada",PremiumUi.WARN,PremiumUi.WARN_SOFT);detail.setText("Ainda não há versão para baixar neste canal.");}
                    else if(r.code<=current){tell("Aplicativo atualizado",PremiumUi.OK,PremiumUi.OK_SOFT);detail.setText("Nenhuma versão mais recente neste canal.");}
                    else {release=r;news("Disponível: "+r.version);detail.setText(r.notes);}
                    setBusy(false);
                });
            }catch(Exception e){runOnUiThread(()->{if(!alive())return;failed("Não foi possível verificar");detail.setText(PosterApi.words(e));setBusy(false);});}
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
        MobileUpdater.Release chosen=release;setBusy(true);progress.setProgress(0);progress.setVisibility(android.view.View.VISIBLE);news("Baixando atualização…");
        new Thread(()->{
            try{
                File apk=MobileUpdater.download(getApplicationContext(),chosen,p->runOnUiThread(()->{if(alive())progress.setProgress(p);}));
                runOnUiThread(()->{
                    if(!alive())return;setBusy(false);
                    tell("Atualização baixada e conferida",PremiumUi.OK,PremiumUi.OK_SOFT);detail.setText("Confirme a instalação no Android.");
                    try{
                        Uri uri=FileProvider.getUriForFile(this,getPackageName()+".updates",apk);
                        Intent intent=new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive")
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivity(intent);
                    }catch(Exception e){detail.setText("Não foi possível abrir o instalador do Android.");}
                });
            }catch(Exception e){runOnUiThread(()->{if(!alive())return;failed("Atualização não instalada");detail.setText(PosterApi.words(e));setBusy(false);});}
        },"sr-update-download").start();
    }
}
