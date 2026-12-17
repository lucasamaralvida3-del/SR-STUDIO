package br.com.srstudio.solicitacoes;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.Build;
import org.json.JSONObject;
import java.io.*;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

final class MobileUpdater {
    static final String REPO = "lucasamaralvida3-del/SR-STUDIO";
    static final String PACKAGE = "br.com.srstudio.mobile";
    private static final long MAX_APK = 150L * 1024 * 1024;
    static SharedPreferences settings(Context c) { return c.getSharedPreferences("mobile_updates", Context.MODE_PRIVATE); }
    static String channel(Context c) { return "stable".equals(settings(c).getString("channel","beta")) ? "stable" : "beta"; }
    static long code(PackageInfo p) { return Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode; }
    /** "2.0-beta10" aparece como "Beta 10". */
    static String shown(Context c) {
        try { return "Beta " + installed(c).versionName.replaceAll(".*beta", ""); } catch (Exception unknown) { return "Beta"; }
    }
    static PackageInfo installed(Context c) throws Exception { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0); }
    static final class Release {
        final long code, size; final String version, url, sha, notes;
        Release(JSONObject data, String channel) throws Exception {
            if (!"SR_MOBILE_UPDATE_1".equals(data.getString("format")) || !PACKAGE.equals(data.getString("package")) || !channel.equals(data.getString("channel"))) throw new IOException("Manifesto incompatível.");
            code=data.getLong("versionCode"); size=data.getLong("size"); version=data.getString("versionName"); url=data.getString("url"); sha=data.getString("sha256").toLowerCase(java.util.Locale.ROOT); notes=data.optString("notes","");
            if(code<=0 || size<=0 || size>MAX_APK || !sha.matches("[0-9a-f]{64}") || !url.matches("https://github\\.com/"+REPO+"/releases/download/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+\\.apk")) throw new IOException("Manifesto inválido.");
        }
    }
    private static HttpsURLConnection connect(String address) throws Exception {
        HttpsURLConnection c=(HttpsURLConnection)new URL(address).openConnection();
        c.setConnectTimeout(12000); c.setReadTimeout(20000); c.setUseCaches(false);
        c.setRequestProperty("User-Agent","SR-Studio-Mobile-Updater/2");
        return c;
    }
    static Release check(String channel) throws Exception {
        HttpsURLConnection c=connect("https://raw.githubusercontent.com/"+REPO+"/main/android-updates/mobile/"+channel+".json");
        try {
            int status=c.getResponseCode();
            if(status==404) return null;
            if(status!=200) throw new IOException("Servidor de atualizações indisponível.");
            try(InputStream in=c.getInputStream(); ByteArrayOutputStream out=new ByteArrayOutputStream()) {
                byte[] b=new byte[4096]; int n;
                while((n=in.read(b))!=-1) { if(out.size()+n>65536) throw new IOException("Manifesto excede o limite."); out.write(b,0,n); }
                return new Release(new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8)),channel);
            }
        } finally { c.disconnect(); }
    }
    interface Progress { void update(int value); }
    static boolean wifi(Context c) {
        ConnectivityManager cm=(ConnectivityManager)c.getSystemService(Context.CONNECTIVITY_SERVICE);
        NetworkCapabilities caps=cm==null?null:cm.getNetworkCapabilities(cm.getActiveNetwork());
        return caps!=null && caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI);
    }
    private static Set<Signature> signatures(PackageInfo p) {
        Signature[] values=Build.VERSION.SDK_INT>=28 && p.signingInfo!=null ? p.signingInfo.getApkContentsSigners() : p.signatures;
        return values==null?new HashSet<>():new HashSet<>(Arrays.asList(values));
    }
    private static void validate(Context c,File file,Release r) throws Exception {
        if(file.length()!=r.size) throw new IOException("Tamanho do arquivo incorreto.");
        MessageDigest md=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)md.update(b,0,n);}
        StringBuilder hex=new StringBuilder();for(byte b:md.digest())hex.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
        if(!r.sha.equals(hex.toString())) throw new IOException("Integridade do APK inválida.");
        int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
        PackageManager pm=c.getPackageManager();
        PackageInfo incoming=pm.getPackageArchiveInfo(file.getAbsolutePath(),flags);
        PackageInfo current=pm.getPackageInfo(c.getPackageName(),flags);
        if(incoming==null || !PACKAGE.equals(incoming.packageName) || code(incoming)!=r.code || r.code<=code(current))throw new IOException("Pacote ou versão incompatível.");
        Set<Signature> signer=signatures(current);
        if(signer.isEmpty() || !signer.equals(signatures(incoming))) throw new IOException("Assinatura diferente. Atualização bloqueada para preservar os dados.");
    }
    static synchronized File download(Context c,Release r,Progress progress) throws Exception {
        if(settings(c).getBoolean("wifi",true)&&!wifi(c))throw new IOException("Conecte-se ao Wi-Fi para baixar.");
        File dir=new File(c.getCacheDir(),"updates"); if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Cache indisponível.");
        File target=new File(dir,"update-"+r.code+".apk"), part=new File(dir,"update-part.apk");
        if(target.isFile()){try{validate(c,target,r);progress.update(100);return target;}catch(Exception e){target.delete();}}
        HttpsURLConnection http=connect(r.url);
        boolean completed=false;
        try {
            if(http.getResponseCode()!=200)throw new IOException("APK indisponível.");
            try(InputStream in=http.getInputStream(); OutputStream out=new FileOutputStream(part)){
                byte[] b=new byte[65536];int n;long total=0;int previous=-1;
                while((n=in.read(b))!=-1){
                    if(settings(c).getBoolean("wifi",true)&&!wifi(c))throw new IOException("Wi-Fi desconectado. Tente novamente.");
                    total+=n;if(total>r.size)throw new IOException("Download excede o tamanho esperado.");
                    out.write(b,0,n);int percent=(int)(100*total/r.size);if(percent!=previous){progress.update(percent);previous=percent;}
                }
            }
            validate(c,part,r);
            if(!part.renameTo(target))throw new IOException("Não foi possível concluir o arquivo.");
            completed=true;
            File[] files=dir.listFiles();if(files!=null)for(File f:files)if(!f.equals(target)&&f.getName().endsWith(".apk"))f.delete();
            return target;
        } finally {http.disconnect();if(!completed)part.delete();}
    }
    static void checkOnLaunch(Activity a) {
        if(!settings(a).getBoolean("auto",true))return;
        String channel=channel(a);
        new Thread(()->{
            try {
                Release r=check(channel);
                if(r==null||r.code<=code(installed(a)))return;
                a.runOnUiThread(()->{
                    if(a.isFinishing()||a.isDestroyed()||!channel.equals(channel(a)))return;
                    new AlertDialog.Builder(a).setTitle("Atualização disponível")
                        .setMessage("SR Studio Mobile "+r.version)
                        .setPositiveButton("Ver atualização",(d,w)->a.startActivity(new Intent(a,UpdateActivity.class)))
                        .setNegativeButton("Depois",null).show();
                });
            } catch(Exception ignored){}
        },"sr-update-check").start();
    }
}
